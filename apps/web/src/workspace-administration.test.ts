import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import {
  RESOURCE_DICTIONARY_API_VERSION,
  type ResourceDictionaryEntry,
} from "./resource-dictionary.js";
import {
  ACTIVITY_DURATION_UNITS,
  ADMIN_API_VERSION,
  ADMIN_DATA_LIMIT_FIELDS,
  ADMIN_ID_LENGTH_FIELDS,
  ADMIN_TIME_PERIOD_ABBREVIATION_MAX,
  ADMIN_TIME_PERIOD_ABBREVIATIONS,
  ADMIN_TIME_PERIOD_FIELDS,
  CENTRAL_AUDIT_API_VERSION,
  CONSENT_STATUS_NOT_RESPONDED,
  CONSENT_TYPE_LABELS,
  CONSENT_TYPES,
  ONLINE_HELP_DEFAULT_URL,
  PERIOD_API_VERSION,
  PERIOD_CALENDAR_API_VERSION,
  EARNED_VALUE_DEFAULT,
  EV_CALCULATION_MODES,
  EV_ETC_TECHNIQUES,
  EV_PERFORMANCE_TECHNIQUES,
  RECOMMENDED_INVALID_DOCUMENT_TYPES,
  SUMMARIZE_PERIODS_DEFAULT,
  WEEK_START_DAYS,
  activityDurationDefault,
  assignFinancialPeriodCalendar,
  autoSelectedPrivileges,
  assignUserProfile,
  calendarFailure,
  consentFailure,
  consentStatusText,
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
  deleteFinancialPeriodCalendar,
  deleteFinancialPeriods,
  deleteUser,
  deleteSecurityProfile,
  emailConsentNoticeAudience,
  forgetAllConsentAcceptance,
  forgetConsentAnswer,
  loadAdminCategoryGrid,
  loadCategoryTabs,
  loadConsentAcceptance,
  loadConsentNotices,
  loadConsentStatus,
  loadCurrencies,
  loadDictionaries,
  loadExceptionSites,
  loadFinancialPeriodCalendars,
  loadFinancialPeriods,
  loadPermissionMatrix,
  loadApplicationPreferences,
  loadPreferences,
  loadPrivilegeCatalogue,
  loadProjectAudit,
  loadSecurityProfiles,
  loadSiteLaunchability,
  loadUdfDefinitions,
  loadUsers,
  loadUserProjectAccess,
  parseUserProjectAccess,
  toggleResourceNode,
  lastPeriodEndDate,
  loginNameError,
  missingPrivilegePrerequisites,
  mountWorkspaceAdministrationPage,
  moveCategoryEntry,
  nextPeriodDraft,
  parseCategoryGrid,
  parseCategoryTabs,
  parseConsentAcceptanceView,
  parseConsentNoticeList,
  parseCurrency,
  parseDictionaryEntry,
  parseDictionaryList,
  parseDirectoryUser,
  parseEarnedValueDefaults,
  parseExceptionSiteList,
  parseFinancialPeriodCalendar,
  parseFinancialPeriodList,
  parsePermissionMatrix,
  parsePreferences,
  parsePrivilegeCatalogue,
  parseSecurityPrivilege,
  parseSecurityProfile,
  parseSecurityProfilesView,
  parseSiteDecisions,
  parseSummarizePeriods,
  parseUdfDefinitionList,
  parseUsersView,
  projectAccessPath,
  projectAccessSummary,
  resourceModeOf,
  resourceNodeTree,
  passwordRuleError,
  passwordsMatch,
  periodBatchProblem,
  periodFailure,
  renameWbsCategory,
  recordConsentAnswer,
  saveConsentNotice,
  saveDictionary,
  saveExceptionSites,
  saveCurrency,
  saveFinancialPeriodCalendar,
  saveApplicationPreferences,
  savePreferences,
  saveUdfDefinition,
  securityFailure,
  securityProfilesPath,
  siteFailure,
  splitActivityDuration,
  splitInvalidDocumentTypes,
  setUserModules,
  setUserPassword,
  updateUser,
  updateSecurityProfile,
  usersFailure,
  usersListPath,
  usersPath,
  UDF_API_VERSION,
  UDF_REGISTRY_VERSION,
  unassignFinancialPeriodCalendar,
  type DictionaryDraft,
  type ExceptionSiteRow,
  type FinancialPeriodDraft,
  type SecurityProfileDraft,
  type SecurityPrivilege,
  type UdfDraft,
  type UserDraft,
} from "./workspace-administration.js";
// ADM-004b coherence: the Online Help notice names the shell that reads the pair, so the test pins
// the constant both modules share rather than trusting the sentence on its own.
import { ONLINE_HELP_ORACLE_URL } from "./workspace-desktop-shell.js";

const context: ProjectContext = { tenant_id: "T-1", project_id: "P-1", revision: 3 };
const BASE = "/api/projects/P-1/administration";
const PERIOD_BASE = "/api/projects/P-1/p6/financial-periods";
/** p.21: the organization's register, and Ch.14's assignment for this project. */
const CALENDAR_BASE = "/api/projects/P-1/p6/financial-period-calendars";
const CALENDAR_IN_FORCE = "/api/projects/P-1/p6/financial-period-calendar";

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

/** p.21: one row of Admin, Financial Period Calendars as the versioned contract returns it. */
function calendarDto(row: { calendar_id: string; name: string; is_default: boolean }) {
  return {
    contract_version: PERIOD_CALENDAR_API_VERSION,
    kind: "p6_financial_period_calendar",
    tenant_id: "T-1",
    financial_period_calendar: { ...row },
  };
}

function calendarRegisterFixture(
  rows: Array<{ calendar_id: string; name: string; is_default: boolean }> = [
    { calendar_id: "FY-2026", name: "Fiscal 2026", is_default: true },
    { calendar_id: "Q-2026", name: "Quarterly 2026", is_default: false },
  ],
) {
  return {
    contract_version: PERIOD_CALENDAR_API_VERSION,
    kind: "p6_financial_period_calendar_list",
    tenant_id: "T-1",
    financial_period_calendars: rows.map(calendarDto),
    default_calendar_id: rows.find((row) => row.is_default)?.calendar_id ?? null,
  };
}

function calendarAssignmentFixture(calendar_id: string | null) {
  return {
    contract_version: PERIOD_CALENDAR_API_VERSION,
    kind: "p6_financial_period_calendar_assignment",
    tenant_id: "T-1",
    project_id: "P-1",
    calendar_id,
    assigned: calendar_id !== null,
  };
}

function calendarEffectiveFixture(calendar_id: string | null, assigned: boolean) {
  return {
    contract_version: PERIOD_CALENDAR_API_VERSION,
    kind: "p6_financial_period_calendar_effective",
    tenant_id: "T-1",
    project_id: "P-1",
    calendar_id,
    assigned,
  };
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
  /** Resource rows behind the picker; null stands in for no dictionary at all. */
  resources?: Array<Record<string, unknown>> | null;
  /** Project-scope profiles the Assign select lists. */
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

test("the period delete command reads its acknowledgement and fails closed", async () => {
  const stub = transport((call) => {
    assert.equal(call.method, "DELETE");
    assert.equal(call.path, `${PERIOD_BASE}/2026-01`);
    assert.deepEqual(call.body, {});
    return {
      ok: true,
      data: {
        contract_version: PERIOD_API_VERSION,
        kind: "p6_financial_period_delete",
        scope: { tenant_id: "T-1", project_id: "P-1", project_revision: 3 },
        period_id: "2026-01",
        deleted: true,
      },
    };
  });

  const removed = await deleteFinancialPeriod(stub.transport, context, "2026-01");
  assert.equal(removed.ok, true);
  if (removed.ok) assert.deepEqual(removed.data, { deleted: true, periodId: "2026-01" });

  // p.24 is the server's decision, so a period object instead of the delete
  // acknowledgement is refused rather than reported as a success.
  const wrong = transport(() => ({ ok: true, data: periodList.financial_periods[0] }));
  const rejected = await deleteFinancialPeriod(wrong.transport, context, "2026-01");
  assert.equal(rejected.ok, false);
  if (!rejected.ok) assert.equal(rejected.error.code, "INVALID_FINANCIAL_PERIOD_DELETE");
});

test("the period window says the printed rule for every documented refusal", () => {
  const say = (en: string): string => en;
  assert.match(
    periodFailure(say, "FINANCIAL_PERIOD_HAS_PERIOD_ACTUALS"),
    /contains past period actual data cannot be deleted \(p\. 24\)/,
  );
  assert.match(
    periodFailure(say, "P6_FINANCIAL_PERIOD_REQUEST_INVALID"),
    /cannot overlap an existing period/,
  );
  assert.match(periodFailure(say, "REVISION_CONFLICT"), /another project revision/);
  assert.match(periodFailure(say, "P6_FINANCIAL_PERIOD_NOT_FOUND"), /is stored in this project/);
  assert.match(periodFailure(say, "AUTHORIZATION_PERMISSION_DENIED"), /write privilege/);
  assert.match(
    periodFailure(say, "OVERLAPPING_FINANCIAL_PERIOD"),
    /cannot overlap existing financial period dates, so none of the batch/,
  );
  assert.match(
    periodFailure(say, "P6_FINANCIAL_PERIOD_BATCH_REQUEST_INVALID"),
    /periods at least one week long/,
  );
  assert.equal(periodFailure(say, "SOMETHING_ELSE"), "(SOMETHING_ELSE)");
});

test("the batch window checks the p.23 fields before asking the server", () => {
  const say = (en: string): string => en;
  const weekly = {
    startDate: "2026-02-02",
    endDate: "2026-02-27",
    unit: "WEEK" as const,
    interval: "1",
    endsOn: "Friday",
  };
  assert.equal(periodBatchProblem(say, weekly), null);
  assert.match(periodBatchProblem(say, { ...weekly, startDate: "" }) ?? "", /Batch Start Date/);
  assert.match(
    periodBatchProblem(say, { ...weekly, endDate: "2026-01-01" }) ?? "",
    /cannot precede the Batch Start Date/,
  );
  // "the financial periods must be at least one week in duration" (p.23).
  assert.match(
    periodBatchProblem(say, { ...weekly, endDate: "2026-02-06" }) ?? "",
    /at least one week in duration \(p\. 23\)/,
  );
  assert.match(periodBatchProblem(say, { ...weekly, interval: "0" }) ?? "", /how many weeks/);
  assert.match(periodBatchProblem(say, { ...weekly, endsOn: "Mondayx" }) ?? "", /weekday/);
  assert.equal(periodBatchProblem(say, { ...weekly, endsOn: "Monday" }), null);
  // A yearly batch is one year long and ends on a month, not a weekday.
  const yearly = { ...weekly, startDate: "2026-07-01", endDate: "2028-06-30", unit: "YEAR" as const };
  assert.equal(periodBatchProblem(say, { ...yearly, endsOn: "June" }), null);
  assert.match(
    periodBatchProblem(say, { ...yearly, endsOn: "Friday" }) ?? "",
    /the month you want the financial period batch to end on|Choose the month/,
  );
  assert.match(
    periodBatchProblem(say, { ...yearly, interval: "2" }) ?? "",
    /one year long \(p\. 23\)/,
  );
  // Every n Months disables Period Ends On.
  assert.equal(
    periodBatchProblem(say, { ...weekly, endDate: "2026-12-31", unit: "MONTH", endsOn: "" }),
    null,
  );
  assert.match(
    periodBatchProblem(say, { ...weekly, endDate: "2026-12-31", unit: "MONTH", endsOn: "Friday" }) ??
      "",
    /ends on the last day of the month/,
  );
});

test("batch create posts the p.23 fields and reads back the periods it stored", async () => {
  const stub = mountTransport();
  const result = await createFinancialPeriodBatch(stub.transport, context, {
    startDate: "2026-02-02",
    endDate: "2026-02-27",
    unit: "WEEK",
    interval: "1",
    endsOn: "Friday",
  });

  assert.ok(result.ok, JSON.stringify(result));
  if (result.ok) {
    assert.equal(result.data.created, 3);
    assert.deepEqual(
      result.data.periods.map((period) => [period.periodId, period.startDate, period.endDate]),
      [
        ["2026-02-07", "2026-02-07", "2026-02-13"],
        ["2026-02-14", "2026-02-14", "2026-02-20"],
        ["2026-02-21", "2026-02-21", "2026-02-27"],
      ],
    );
  }
  const call = stub.calls.find((item) => item.path === `${PERIOD_BASE}/batch`);
  assert.ok(call);
  assert.equal(call?.method, "POST");
  assert.deepEqual(call?.body, {
    start_date: "2026-02-02",
    end_date: "2026-02-27",
    unit: "WEEK",
    interval: 1,
    period_ends_on: "Friday",
  });

  // Every n Months has no Period Ends On, so the field goes out empty.
  stub.calls.length = 0;
  const monthly = await createFinancialPeriodBatch(stub.transport, context, {
    startDate: "2026-01-01",
    endDate: "2026-12-31",
    unit: "MONTH",
    interval: "3",
    endsOn: "",
  });
  assert.ok(monthly.ok);
  assert.deepEqual(stub.calls[0]?.body, {
    start_date: "2026-01-01",
    end_date: "2026-12-31",
    unit: "MONTH",
    interval: 3,
    period_ends_on: null,
  });
});

test("a batch answer that is not the contract's batch shape fails closed", async () => {
  // The single-period envelope is a valid period response but not a batch one.
  const single = transport(() => ({ ok: true, data: periodList.financial_periods[0] }));
  const rejected = await createFinancialPeriodBatch(single.transport, context, {
    startDate: "2026-02-02",
    endDate: "2026-02-27",
    unit: "WEEK",
    interval: "1",
    endsOn: "Friday",
  });
  assert.equal(rejected.ok, false);
  if (!rejected.ok) assert.equal(rejected.error.code, "INVALID_FINANCIAL_PERIOD_BATCH");

  // created must count the periods the response actually carries.
  const miscounted = transport(() => ({
    ok: true,
    data: {
      contract_version: PERIOD_API_VERSION,
      kind: "p6_financial_period_batch",
      scope: { tenant_id: "T-1", project_id: "P-1", project_revision: 3 },
      batch: {
        start_date: "2026-02-02",
        end_date: "2026-02-27",
        unit: "WEEK",
        interval: 1,
        periods_end_on: "Friday",
      },
      created: 9,
      financial_periods: periodList.financial_periods,
    },
  }));
  const wrongCount = await createFinancialPeriodBatch(miscounted.transport, context, {
    startDate: "2026-02-02",
    endDate: "2026-02-27",
    unit: "WEEK",
    interval: "1",
    endsOn: "Friday",
  });
  assert.equal(wrongCount.ok, false);
  if (!wrongCount.ok) assert.equal(wrongCount.error.code, "INVALID_FINANCIAL_PERIOD_BATCH");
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
      // The same rule covers the General tab (G57535-02 ch.12 printed p.5): the
      // rename carries the three values back as they were read, so a WBS rename
      // cannot clear the separator, the week start or the default duration. The
      // fixture row has none of them, so they go out unset. The Options-tab list
      // (ch.12 printed p.3) travels by the same rule.
      code_separator: "",
      week_start_day: "",
      default_activity_duration: "",
      invalid_document_types: "",
      // The summarization section travels by the same rule (ch. 11 printed p. 9): a write
      // that touches another part of the row resends the four controls as they were read,
      // so a WBS rename cannot clear the marks the administrator made.
      summarize_periods: {
        by_calendar: true,
        by_financial_period: false,
        wbs_interval: "month",
        resource_interval: "month",
      },
      // The Earned Value tab (ch. 12 printed p. 7 of 49, ch. 14 printed p. 57 of 187) rides
      // the same row by the same rule: a rename resends the three stored answers, so
      // touching the WBS tab cannot clear the defaults an administrator set for earned
      // value. The fixture row has none, so they go out as the values CUBI measured with
      // before the tab existed - which is also what an unset tab stores.
      earned_value: {
        performance_technique: "ACTIVITY_PERCENT_COMPLETE",
        etc_technique: "REMAINING_COST",
        performance_factor: null,
        calculation_mode: "PLANNED_VALUES_PLANNED_DATES",
      },
      // The Industry choice (ch. 12 printed p. 9, D-612) follows the same whole-row rule:
      // a rename resends the stored key as it was read, so touching the WBS tab cannot
      // clear it. The fixture row has none, so it goes out unset.
      industry_type: "",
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
  periodDelete: ApiResult<unknown> | null = null,
  periodBatch: ApiResult<unknown> | null = null,
  periodsFixture: Record<string, unknown> = periodList,
  periodDeleteBatch: ApiResult<unknown> | null = null,
  /** p.21 rows the register starts with; null takes the Fiscal/Quarterly pair. */
  calendars: Array<{ calendar_id: string; name: string; is_default: boolean }> | null = null,
  /** A canned answer for every calendar write, used to prove a refusal is shown. */
  calendarWrite: ApiResult<unknown> | null = null,
  /** A canned answer for the two calendar reads, used to prove the tab fails closed. */
  calendarRead: ApiResult<unknown> | null = null,
): { transport: ApiTransport; calls: Call[] } {
  // The register the fake holds behaves like the server's: rows sorted by ID and one
  // Default, so a test that marks a second calendar default sees the flag move.
  let calendarRows = (
    calendars ?? [
      { calendar_id: "FY-2026", name: "Fiscal 2026", is_default: true },
      { calendar_id: "Q-2026", name: "Quarterly 2026", is_default: false },
    ]
  ).map((row) => ({ ...row }));
  let calendarAssigned: string | null = null;
  const upsertCalendar = (row: {
    calendar_id: string;
    name: string;
    is_default: boolean;
  }): ReturnType<typeof calendarDto> => {
    const known = calendarRows.some((item) => item.calendar_id === row.calendar_id);
    calendarRows = calendarRows
      .map((item) =>
        item.calendar_id === row.calendar_id
          ? row
          : // p.21 step 4: one default for the organization, so the flag moves.
            row.is_default
            ? { ...item, is_default: false }
            : item,
      )
      .concat(known ? [] : [row])
      .sort((left, right) => left.calendar_id.localeCompare(right.calendar_id));
    return calendarDto(row);
  };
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
    if (call.path.includes("/p6/udfs/")) return { ok: true, data: udfList };
    if (call.path === CALENDAR_BASE && call.method === "GET") {
      if (calendarRead) return calendarRead;
      return { ok: true, data: calendarRegisterFixture(calendarRows) };
    }
    if (call.path === CALENDAR_IN_FORCE && call.method === "GET") {
      if (calendarRead) return calendarRead;
      // Ch.14: an unassigned project reads through the default calendar of p.21 step 4.
      const forced =
        calendarAssigned ?? calendarRows.find((row) => row.is_default)?.calendar_id ?? null;
      return { ok: true, data: calendarEffectiveFixture(forced, calendarAssigned !== null) };
    }
    if (call.path === CALENDAR_BASE && call.method === "POST") {
      if (calendarWrite) return calendarWrite;
      const sent = (call.body ?? {}) as Record<string, unknown>;
      return {
        ok: true,
        data: upsertCalendar({
          calendar_id: String(sent.calendar_id ?? ""),
          name: String(sent.name ?? ""),
          is_default: sent.is_default === true,
        }),
      };
    }
    if (call.path.startsWith(`${CALENDAR_BASE}/`) && call.method === "PUT") {
      if (calendarWrite) return calendarWrite;
      const sent = (call.body ?? {}) as Record<string, unknown>;
      const calendar_id = decodeURIComponent(call.path.slice(CALENDAR_BASE.length + 1));
      const stored = calendarRows.find((row) => row.calendar_id === calendar_id);
      if (!stored) return httpError("P6_FINANCIAL_PERIOD_CALENDAR_NOT_FOUND");
      // p.22 step 2 modifies the selected calendar; a Modify that only marcs Default
      // carries no name, and the row keeps the one it has.
      return {
        ok: true,
        data: upsertCalendar({
          calendar_id,
          name: String(sent.name ?? stored.name),
          is_default: sent.is_default === true,
        }),
      };
    }
    if (call.path.startsWith(`${CALENDAR_BASE}/`) && call.method === "DELETE") {
      if (calendarWrite) return calendarWrite;
      const calendar_id = decodeURIComponent(call.path.slice(CALENDAR_BASE.length + 1));
      if (calendarAssigned === calendar_id) {
        return httpError("FINANCIAL_PERIOD_CALENDAR_IN_USE");
      }
      calendarRows = calendarRows.filter((row) => row.calendar_id !== calendar_id);
      return {
        ok: true,
        data: {
          contract_version: PERIOD_CALENDAR_API_VERSION,
          kind: "p6_financial_period_calendar_delete",
          tenant_id: "T-1",
          calendar_id,
          deleted: true,
        },
      };
    }
    if (call.path === CALENDAR_IN_FORCE && call.method === "PUT") {
      if (calendarWrite) return calendarWrite;
      const sent = (call.body ?? {}) as Record<string, unknown>;
      const calendar_id = String(sent.calendar_id ?? "");
      if (!calendarRows.some((row) => row.calendar_id === calendar_id)) {
        return httpError("P6_FINANCIAL_PERIOD_CALENDAR_NOT_FOUND");
      }
      calendarAssigned = calendar_id;
      return { ok: true, data: calendarAssignmentFixture(calendar_id) };
    }
    if (call.path === CALENDAR_IN_FORCE && call.method === "DELETE") {
      if (calendarWrite) return calendarWrite;
      calendarAssigned = null;
      return { ok: true, data: calendarAssignmentFixture(null) };
    }
    if (call.path === PERIOD_BASE && call.method === "POST") {
      const sent = (call.body ?? {}) as Record<string, unknown>;
      return {
        ok: true,
        data: {
          contract_version: PERIOD_API_VERSION,
          kind: "p6_financial_period",
          scope: { tenant_id: "T-1", project_id: "P-1", project_revision: 3 },
          financial_period: {
            period_id: String(sent.period_id ?? ""),
            name: String(sent.name ?? ""),
            start_date: String(sent.start_date ?? ""),
            end_date: String(sent.end_date ?? ""),
            status: String(sent.status ?? "OPEN"),
          },
        },
      };
    }
    if (call.path === `${PERIOD_BASE}/batch` && call.method === "POST") {
      if (periodBatch) return periodBatch;
      const sent = (call.body ?? {}) as Record<string, unknown>;
      // The weeks a Monday-start, Friday-end, one-week batch covers Feb 2-27.
      const weeks: Array<[string, string]> = [
        ["2026-02-07", "2026-02-13"],
        ["2026-02-14", "2026-02-20"],
        ["2026-02-21", "2026-02-27"],
      ];
      return {
        ok: true,
        data: {
          contract_version: PERIOD_API_VERSION,
          kind: "p6_financial_period_batch",
          scope: { tenant_id: "T-1", project_id: "P-1", project_revision: 3 },
          batch: {
            start_date: String(sent.start_date ?? ""),
            end_date: String(sent.end_date ?? ""),
            unit: String(sent.unit ?? ""),
            interval: sent.interval ?? null,
            periods_end_on: sent.period_ends_on ?? null,
          },
          created: weeks.length,
          financial_periods: weeks.map(([start, end]) => ({
            contract_version: PERIOD_API_VERSION,
            kind: "p6_financial_period",
            scope: { tenant_id: "T-1", project_id: "P-1", project_revision: 3 },
            financial_period: {
              period_id: start,
              name: start,
              start_date: start,
              end_date: end,
              status: "OPEN",
            },
          })),
        },
      };
    }
    if (call.path === PERIOD_BASE && call.method === "DELETE") {
      // p. 24: the collection answers the whole selection, naming what it removed.
      if (periodDeleteBatch) return periodDeleteBatch;
      const sent = (call.body ?? {}) as Record<string, unknown>;
      const wanted = Array.isArray(sent.period_ids) ? sent.period_ids.map(String) : [];
      return {
        ok: true,
        data: {
          contract_version: PERIOD_API_VERSION,
          kind: "p6_financial_period_delete_batch",
          scope: { tenant_id: "T-1", project_id: "P-1", project_revision: 3 },
          period_ids: wanted,
          deleted: true,
        },
      };
    }
    if (call.path.startsWith(`${PERIOD_BASE}/`) && call.method === "DELETE") {
      if (periodDelete) return periodDelete;
      return {
        ok: true,
        data: {
          contract_version: PERIOD_API_VERSION,
          kind: "p6_financial_period_delete",
          scope: { tenant_id: "T-1", project_id: "P-1", project_revision: 3 },
          period_id: decodeURIComponent(call.path.slice(PERIOD_BASE.length + 1)),
          deleted: true,
        },
      };
    }
    return { ok: true, data: periodsFixture };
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
  assert.doesNotMatch(host.innerHTML, /data-admin-period-delete/);
  assert.match(host.innerHTML, /<button type="button" data-admin-period-edit="2026-01" disabled/);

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

/**
 * ADM-004n gave the panel's own host element a `data-admin-tab` mirror (workspace-administration.ts:7500)
 * so the shell's tab carrier can answer on a repaint that paints no body at all. That mirror is an
 * ancestor of every control in the panel, and the click handler resolved `closest("[data-admin-tab]")`
 * before anything else - so from that commit every click inside the panel was read as a request to
 * open the tab it was already on: the branch cleared the notice and the pending delete, repainted, and
 * returned. Row 96's Chromium walk measured the two victims on the served page - the Categories Add
 * issued no POST and its Delete issued no DELETE - and this file could not see it because its fake host
 * carries no mirror, which is exactly what the node below supplies.
 */
test("a body control's click still answers while the host mirrors the open tab", async () => {
  const stub = categoryStub();
  const { host, click, fire, element } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
  });
  await settled();
  click("categories");
  await settled();

  // The served host answers the mirror itself (the shipped render writes host.dataset.adminTab at
  // :7500), so the delete button walks up to `host`; a fake whose closest only ever returns itself
  // cannot reproduce the swallow.
  assert.equal(host.dataset.adminTab, "categories", "the shipped render no longer mirrors the tab on the host");
  const deleteButton = {
    dataset: { adminCatDelete: "KG" },
    closest: (selector: string) =>
      selector === "[data-admin-cat-delete]" ? deleteButton : selector === "[data-admin-tab]" ? host : null,
  };
  fire("click", deleteButton);
  await settled();
  assert.match(
    host.innerHTML,
    /Kilogram is still in use/,
    "the host's own tab mirror swallowed a click on a body control",
  );
  // The inline Yes is a second body control, and it is the one that actually writes. If the
  // mirror still owns the click, no DELETE ever leaves this panel.
  const confirmYes = {
    dataset: { adminCatConfirm: "yes" },
    closest: (selector: string) =>
      selector === "[data-admin-cat-confirm]" ? confirmYes : selector === "[data-admin-tab]" ? host : null,
  };
  fire("click", confirmYes);
  await settled();
  const deleted = stub.calls.find((call) => call.method === "DELETE");
  assert.ok(deleted, "the Yes under a mirroring host issued no delete at all");
  assert.deepEqual(deleted?.body, {
    expected_revision: 2,
    cascade_children: false,
    confirm_in_use: true,
  });
  // And the strip keeps its own meaning: a click on a tab button is still a tab request, which is
  // what stops this fix from being a blanket "ignore data-admin-tab" instead of a scoping.
  fire("click", element(["[data-admin-tab]"], { dataset: { adminTab: "users" } }));
  await settled();
  assert.match(host.innerHTML, /data-admin-tab="users" aria-selected="true"/);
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
  // Help v26 p. 43 spends one sentence on both halves of this tab, and the page used to
  // paint only the first: the grid arrived and every write control quietly did not. Row 96's
  // witness (e2e/admin-privilege-v26.mjs, scenario 08) reads the served DOM; this pins the
  // same sentence where a missing notice is cheap to catch.
  assert.match(
    host.innerHTML,
    /data-admin-category-readonly[^>]*>[^<]*سطح‌اختیار سراسری Add\/Edit\/Delete Categories/,
  );
  assert.match(host.innerHTML, /همهٔ کاربران می‌توانند این تنظیم‌ها را ببینند/);
});

test("the writer's Categories tab states no privilege, because it has one", async () => {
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
  assert.match(host.innerHTML, /data-admin-cat-form/);
  // The notice belongs to the identity that lost the controls; painting it for a writer would
  // tell the operator their own box is empty when the payload says it is full.
  assert.doesNotMatch(host.innerHTML, /data-admin-category-readonly/);
});

test("a second Add survives the first Add's reload answering last", async () => {
  // Row 96's witness met this on the served page (e2e/admin-privilege-v26.mjs, scenario 04).
  // The save handler paints "Category value saved." and releases `busy` *before* it reloads the
  // grid, so an Add typed immediately after paints its value, and the earlier read then answers
  // last with the grid as it stood before that value existed - and repaints the tab without it.
  // A value the operator stored and saw is gone from the page with a successful save behind it.
  const oneRow = {
    ...unitGridFixture,
    rows: [categoryRow({ entry_id: "KG", label: "Kilogram", revision: 1 })],
  };
  const threeRows = {
    ...unitGridFixture,
    rows: [
      categoryRow({ entry_id: "KG", label: "Kilogram", revision: 1 }),
      categoryRow({ entry_id: "TON", label: "Tonne", revision: 1, sequence: 2 }),
      categoryRow({ entry_id: "LTR", label: "Litre", revision: 1, sequence: 3 }),
    ],
  };
  let saves = 0;
  // A property rather than a bare variable: the resolver is assigned inside a Promise executor,
  // and `let` narrows that to `never` by the time the test wants to call it.
  const stale = { answer: null as ((answer: ApiResult<unknown>) => void) | null };
  const api = {
    get: async (path: string): Promise<ApiResult<unknown>> => {
      if (path.endsWith("/categories")) return { ok: true, data: categoryTabsFixture };
      if (path.includes("/categories/")) {
        if (saves === 1 && !stale.answer) {
          // The reload the FIRST save starts is held open across the second save,
          // which is the arrival order the walk measured.
          return new Promise<ApiResult<unknown>>((resolve) => {
            stale.answer = resolve;
          });
        }
        return { ok: true, data: saves >= 2 ? threeRows : oneRow };
      }
      if (path.endsWith("/preferences")) return { ok: true, data: preferences() };
      if (path.endsWith("/permission-matrix")) return { ok: true, data: matrix };
      if (path.includes("/dictionaries")) return { ok: true, data: dictionaryList };
      if (path.includes("/audit")) return { ok: true, data: auditList };
      if (path.includes("/p6/udfs/")) return { ok: true, data: udfList };
      return { ok: true, data: periodList };
    },
    post: async (): Promise<ApiResult<unknown>> => {
      saves += 1;
      return {
        ok: true,
        data:
          saves === 1
            ? categoryRow({ entry_id: "TON", label: "Tonne", revision: 1, sequence: 2 })
            : categoryRow({ entry_id: "LTR", label: "Litre", revision: 1, sequence: 3 }),
      };
    },
    patch: async (): Promise<ApiResult<unknown>> => ({ ok: true, data: {} }),
    put: async (): Promise<ApiResult<unknown>> => ({ ok: true, data: {} }),
    delete: async (): Promise<ApiResult<unknown>> => ({ ok: true, data: {} }),
  } as unknown as ApiTransport;
  const { host, click, fire, element, submit } = mountHost();
  const type = (name: string, value: string): void => {
    fire("input", element([`[name="${name}"]`], { name, value }));
  };
  mountWorkspaceAdministrationPage(host, { transport: api, context, locale: "en", canAdmin: true });
  await settled();
  click("categories");
  await settled();
  assert.match(host.innerHTML, /data-entry="KG"/);
  assert.doesNotMatch(host.innerHTML, /data-entry="TON"/);
  type("admin-cat-entry-id", "TON");
  type("admin-cat-label", "Tonne");
  submit("[data-admin-cat-form]");
  await settled();
  type("admin-cat-entry-id", "LTR");
  type("admin-cat-label", "Litre");
  submit("[data-admin-cat-form]");
  await settled();
  assert.match(host.innerHTML, /data-entry="TON"/);
  assert.match(host.innerHTML, /data-entry="LTR"/);
  assert.match(host.innerHTML, /data-admin-cat-count[^>]*>3 values/);
  // Now the older read lands, carrying the grid as it stood before the second create was stored.
  const held = stale.answer;
  assert.ok(held, "the first Add never issued its own reload, so no arrival order is being tested");
  held?.({ ok: true, data: oneRow });
  await settled();
  assert.match(host.innerHTML, /data-entry="TON"/);
  assert.match(host.innerHTML, /data-entry="LTR"/);
  assert.match(host.innerHTML, /data-admin-cat-count[^>]*>3 values/);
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

test("a stored period opens for its name only, and the rename posts the untouched dates", async () => {
  const stub = mountTransport();
  const { host, clickAttr, submit, element, fire } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
    initialTab: "periods",
  });
  await settled();
  assert.match(host.innerHTML, /data-admin-period-edit="2026-01"/);

  clickAttr("[data-admin-period-edit]", { adminPeriodEdit: "2026-01" });
  await settled();

  // p.22: clicking the Period Name column opens the row for its name only.
  assert.match(host.innerHTML, /<input name="admin-period-id"[^>]*disabled/);
  assert.match(host.innerHTML, /<input name="admin-period-start"[^>]*disabled/);
  assert.match(host.innerHTML, /<input name="admin-period-end"[^>]*disabled/);
  assert.doesNotMatch(host.innerHTML, /<input name="admin-period-name"[^>]*disabled/);
  assert.match(host.innerHTML, /Save period name/);
  assert.match(
    host.innerHTML,
    /the start and end dates of a period cannot change after it is created \(p\. 22\)/,
  );

  stub.calls.length = 0;
  // The period fields live on the typed-input path, like the other drafts.
  fire("input", element([], { name: "admin-period-name", value: "January" }));
  submit("[data-admin-period-form]");
  await settled();

  const posted = stub.calls.find((call) => call.method === "POST");
  assert.ok(posted);
  assert.equal(posted?.path, PERIOD_BASE);
  assert.deepEqual(posted?.body, {
    period_id: "2026-01",
    name: "January",
    start_date: "2026-01-01",
    end_date: "2026-01-31",
    status: "OPEN",
  });
  assert.match(host.innerHTML, /Financial period name saved\. 2026-01/);
  await settled();
  // After the save the form is a create form again, not still bound to the row.
  assert.doesNotMatch(host.innerHTML, /Save period name/);
});

test("the periods tab deletes a stored period through the versioned contract", async () => {
  const stub = mountTransport();
  const { host, clickAttr } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
    initialTab: "periods",
  });
  await settled();
  assert.match(host.innerHTML, /data-admin-period-delete="2026-01"/);
  stub.calls.length = 0;

  clickAttr("[data-admin-period-delete]", { adminPeriodDelete: "2026-01" });
  await settled();

  const del = stub.calls.find((call) => call.method === "DELETE");
  assert.ok(del);
  assert.equal(del?.path, `${PERIOD_BASE}/2026-01`);
  assert.match(host.innerHTML, /Financial period deleted\. 2026-01/);
});

test("a period that holds past period actuals stays and the window repeats p. 24", async () => {
  const stub = mountTransport({}, {}, httpError("FINANCIAL_PERIOD_HAS_PERIOD_ACTUALS"));
  const { host, clickAttr } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
    initialTab: "periods",
  });
  await settled();
  stub.calls.length = 0;

  clickAttr("[data-admin-period-delete]", { adminPeriodDelete: "2026-01" });
  await settled();

  assert.match(
    host.innerHTML,
    /Financial period was not deleted — A financial period that contains past period actual data cannot be deleted \(p\. 24\)\./,
  );
  // The register is read back from the server, so the surviving period stays visible.
  assert.equal(
    stub.calls.some((call) => call.method === "GET" && call.path === PERIOD_BASE),
    true,
  );
  assert.match(host.innerHTML, /data-admin-period-row/);
});

test("the periods tab creates a weekly batch through the versioned contract", async () => {
  const stub = mountTransport();
  const { host, submit, element, fire } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
    initialTab: "periods",
  });
  await settled();

  // p.23 names the section and its four fields.
  assert.match(host.innerHTML, /data-admin-period-batch-form/);
  assert.match(host.innerHTML, /Batch Start Date/);
  assert.match(host.innerHTML, /Batch End Date/);
  assert.match(host.innerHTML, /<select name="admin-period-batch-unit"/);
  assert.match(host.innerHTML, /<select name="admin-period-batch-ends-on"/);
  assert.match(host.innerHTML, /<option value="Friday" selected>Friday<\/option>/);
  assert.doesNotMatch(host.innerHTML, /Period Ends On stays disabled/);

  stub.calls.length = 0;
  fire("input", element([], { name: "admin-period-batch-start", value: "2026-02-02" }));
  fire("input", element([], { name: "admin-period-batch-end", value: "2026-02-27" }));
  submit("[data-admin-period-batch-form]");
  await settled();

  const posted = stub.calls.find((call) => call.method === "POST");
  assert.ok(posted);
  assert.equal(posted?.path, `${PERIOD_BASE}/batch`);
  assert.deepEqual(posted?.body, {
    start_date: "2026-02-02",
    end_date: "2026-02-27",
    unit: "WEEK",
    interval: 1,
    period_ends_on: "Friday",
  });
  assert.match(host.innerHTML, /Financial periods created in this batch\. 3/);
  // The register is re-read, so the batch shows the stored rows rather than the echo.
  assert.equal(
    stub.calls.some((call) => call.method === "GET" && call.path === PERIOD_BASE),
    true,
  );
  assert.match(host.innerHTML, /data-admin-period-row/);
});

test("a batch window shorter than one week never reaches the network", async () => {
  const stub = mountTransport();
  const { host, submit, element, fire } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
    initialTab: "periods",
  });
  await settled();
  stub.calls.length = 0;

  fire("input", element([], { name: "admin-period-batch-start", value: "2026-02-02" }));
  fire("input", element([], { name: "admin-period-batch-end", value: "2026-02-06" }));
  submit("[data-admin-period-batch-form]");
  await settled();

  assert.equal(
    stub.calls.some((call) => call.method === "POST"),
    false,
  );
  assert.match(
    host.innerHTML,
    /Financial periods created in a batch must be at least one week in duration \(p\. 23\)\./,
  );
});

test("an overlapping batch repeats the printed rule and keeps the stored register", async () => {
  const stub = mountTransport({}, {}, null, httpError("OVERLAPPING_FINANCIAL_PERIOD"));
  const { host, submit, element, fire } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
    initialTab: "periods",
  });
  await settled();

  fire("input", element([], { name: "admin-period-batch-start", value: "2026-01-05" }));
  fire("input", element([], { name: "admin-period-batch-end", value: "2026-02-01" }));
  submit("[data-admin-period-batch-form]");
  await settled();

  assert.match(
    host.innerHTML,
    /The batch was not created — The start and end dates of a financial period cannot overlap existing financial period dates, so none of the batch was created \(pp\. 22-23\)\./,
  );
  assert.match(host.innerHTML, /data-admin-period-row/);
});

test("the batch duration choice moves Period Ends On the way the dialog does", async () => {
  const stub = mountTransport();
  const { host, fire, element } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
    initialTab: "periods",
  });
  await settled();

  // Every n Months: "this field is disabled because each financial period will
  // end on the last day of the month".
  fire("change", element([], { name: "admin-period-batch-unit", value: "MONTH" }));
  await settled();
  assert.match(host.innerHTML, /<select name="admin-period-batch-ends-on"[^>]*disabled/);
  assert.match(host.innerHTML, /Period Ends On stays disabled/);

  // Every Year is one year long, so the count is fixed and the field lists months.
  fire("change", element([], { name: "admin-period-batch-unit", value: "YEAR" }));
  await settled();
  assert.match(host.innerHTML, /<input name="admin-period-batch-interval"[^>]*disabled/);
  assert.match(host.innerHTML, /<option value="June"[^>]*>June<\/option>/);
  assert.doesNotMatch(host.innerHTML, /<option value="Friday"[^>]*>Friday<\/option>/);
});

test("a viewer reads the batch section without a way to write it", async () => {
  const stub = mountTransport();
  const { host } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: false,
    initialTab: "periods",
  });
  await settled();

  assert.match(host.innerHTML, /data-admin-period-batch-form/);
  assert.match(host.innerHTML, /<input name="admin-period-batch-start"[^>]*disabled/);
  assert.match(host.innerHTML, /<input name="admin-period-batch-end"[^>]*disabled/);
  assert.match(host.innerHTML, /<select name="admin-period-batch-unit"[^>]*disabled/);
  assert.doesNotMatch(host.innerHTML, /data-admin-period-batch-create/);
});

type StoredPeriod = ReturnType<typeof parseFinancialPeriodList>[number];

function storedPeriod(periodId: string, startDate: string, endDate: string): StoredPeriod {
  return { periodId, name: periodId, startDate, endDate, status: "OPEN" } as StoredPeriod;
}

test("the calendar's last period end date is read from the register and Add continues from it", () => {
  assert.equal(lastPeriodEndDate([]), null);
  // "Displays the latest period end date contained in the calendar" — the newest
  // end date, whatever order the rows arrive in.
  assert.equal(
    lastPeriodEndDate([
      storedPeriod("2026-03", "2026-03-01", "2026-03-31"),
      storedPeriod("2026-01", "2026-01-01", "2026-01-31"),
      storedPeriod("2026-02", "2026-02-01", "2026-02-28"),
    ]),
    "2026-03-31",
  );

  // With no previous period there is nothing to continue from.
  assert.deepEqual(nextPeriodDraft([]), {
    periodId: "",
    name: "",
    startDate: "",
    endDate: "",
    status: "OPEN",
  });

  // "the default start date is the day after the previous period's end date; the
  // default end date is seven days later", named by the start date (Ch.14, p. 22).
  assert.deepEqual(
    nextPeriodDraft([storedPeriod("2026-01", "2026-01-01", "2026-01-31")]),
    {
      periodId: "2026-02-01",
      name: "2026-02-01",
      startDate: "2026-02-01",
      endDate: "2026-02-07",
      status: "OPEN",
    },
  );

  // The seven default days do not break across a month or a year boundary.
  assert.deepEqual(nextPeriodDraft([storedPeriod("2026-12", "2026-12-01", "2026-12-31")]), {
    periodId: "2027-01-01",
    name: "2027-01-01",
    startDate: "2027-01-01",
    endDate: "2027-01-07",
    status: "OPEN",
  });
});

test("the periods tab shows the read-only Last Period End Date and opens Add on the next week", async () => {
  const stub = mountTransport();
  const { host, clickAttr, fire, element } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
    initialTab: "periods",
  });
  await settled();

  assert.match(
    host.innerHTML,
    /<input name="admin-period-last-end"[^>]*value="2026-01-31"[^>]*readonly/,
  );
  assert.match(host.innerHTML, /<input name="admin-period-last-end"[^>]*disabled/);

  // Ch.14 opens the timescale form on the week after the calendar's last period.
  assert.match(host.innerHTML, /<input name="admin-period-id" value="2026-02-01"/);
  assert.match(host.innerHTML, /<input name="admin-period-name" value="2026-02-01"/);
  assert.match(host.innerHTML, /<input name="admin-period-start" type="date" value="2026-02-01"/);
  assert.match(host.innerHTML, /<input name="admin-period-end" type="date" value="2026-02-07"/);
  assert.match(host.innerHTML, /Add opens on the day after the last period end date/);

  // Read-only means read-only: typing into the field changes neither the register
  // nor what the window would send.
  stub.calls.length = 0;
  fire("input", element([], { name: "admin-period-last-end", value: "1999-01-01" }));
  await settled();
  assert.equal(stub.calls.length, 0);
  assert.match(
    host.innerHTML,
    /<input name="admin-period-last-end"[^>]*value="2026-01-31"/,
  );

  // Opening a stored period keeps its own dates; cancelling returns to the defaults.
  clickAttr("[data-admin-period-edit]", { adminPeriodEdit: "2026-01" });
  await settled();
  assert.match(host.innerHTML, /<input name="admin-period-start" type="date" value="2026-01-01"/);
  assert.doesNotMatch(host.innerHTML, /Add opens on the day after the last period end date/);
  clickAttr("[data-admin-action]", { adminAction: "cancel-period" });
  await settled();
  assert.match(host.innerHTML, /<input name="admin-period-start" type="date" value="2026-02-01"/);
});

test("a calendar with no stored periods has no stop date and leaves Add blank", async () => {
  const stub = mountTransport({}, {}, null, null, {
    contract_version: PERIOD_API_VERSION,
    financial_periods: [],
  });
  const { host } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
    initialTab: "periods",
  });
  await settled();

  assert.match(host.innerHTML, /data-admin-period-empty/);
  assert.match(host.innerHTML, /<input name="admin-period-last-end"[^>]*value=""/);
  assert.match(host.innerHTML, /No periods yet/);
  assert.match(host.innerHTML, /<input name="admin-period-start" type="date" value=""/);
  assert.doesNotMatch(host.innerHTML, /Add opens on the day after the last period end date/);
});

// ------------------------------------------------------------------ p. 24 delete
// Help G57535-02 printed p. 24: "If you attempt to delete multiple financial periods
// at the same time, none of the financial periods will be deleted if any period
// contains past period actual data." The window therefore selects rows and sends one
// command for the whole selection.

function periodRows(rows: Array<[string, string, string]>): Record<string, unknown> {
  return {
    contract_version: PERIOD_API_VERSION,
    financial_periods: rows.map(([period_id, start_date, end_date]) => ({
      contract_version: PERIOD_API_VERSION,
      kind: "p6_financial_period",
      scope: { tenant_id: "T-1", project_id: "P-1", project_revision: 3 },
      financial_period: { period_id, name: period_id, start_date, end_date, status: "OPEN" },
    })),
  };
}

const threePeriods = periodRows([
  ["2026-01", "2026-01-01", "2026-01-31"],
  ["2026-02", "2026-02-01", "2026-02-28"],
  ["2026-03", "2026-03-01", "2026-03-31"],
]);

test("the batch delete command sends the selection and only reports what came back", async () => {
  const stub = transport((call) => {
    assert.equal(call.method, "DELETE");
    assert.equal(call.path, PERIOD_BASE);
    assert.deepEqual(call.body, { period_ids: ["2026-01", "2026-03"] });
    return {
      ok: true,
      data: {
        contract_version: PERIOD_API_VERSION,
        kind: "p6_financial_period_delete_batch",
        scope: { tenant_id: "T-1", project_id: "P-1", project_revision: 3 },
        period_ids: ["2026-01", "2026-03"],
        deleted: true,
      },
    };
  });

  const removed = await deleteFinancialPeriods(stub.transport, context, ["2026-01", "2026-03"]);
  assert.equal(removed.ok, true);
  if (removed.ok) assert.deepEqual(removed.data, { deleted: true, periodIds: ["2026-01", "2026-03"] });

  // An empty selection is never a request: p. 24 deletes nothing, so nothing is asked.
  const silent = transport(() => ({ ok: true, data: {} }));
  const none = await deleteFinancialPeriods(silent.transport, context, []);
  assert.equal(none.ok, false);
  if (!none.ok) assert.equal(none.error.code, "FINANCIAL_PERIOD_DELETE_SELECTION_EMPTY");
  assert.equal(silent.calls.length, 0);

  // An answer that drops a selected period is refused instead of reported as deleted.
  const partial = transport(() => ({
    ok: true,
    data: {
      contract_version: PERIOD_API_VERSION,
      kind: "p6_financial_period_delete_batch",
      scope: { tenant_id: "T-1", project_id: "P-1", project_revision: 3 },
      period_ids: ["2026-01"],
      deleted: true,
    },
  }));
  const rejected = await deleteFinancialPeriods(partial.transport, context, ["2026-01", "2026-03"]);
  assert.equal(rejected.ok, false);
  if (!rejected.ok) assert.equal(rejected.error.code, "INVALID_FINANCIAL_PERIOD_DELETE_BATCH");
});

test("the periods list multi-selects rows and one Delete command answers the selection", async () => {
  const stub = mountTransport({}, {}, null, null, threePeriods);
  const { host, clickAttr, fire, element } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
    initialTab: "periods",
  });
  await settled();

  for (const periodId of ["2026-01", "2026-02", "2026-03"]) {
    assert.match(
      host.innerHTML,
      new RegExp(`<input type="checkbox" name="admin-period-select" data-admin-period-select="${periodId}`),
    );
  }
  assert.match(host.innerHTML, /data-admin-period-delete-selected disabled/);
  assert.match(host.innerHTML, /Delete selected \(0\)/);

  // With nothing selected the window refuses on its own instead of asking the server
  // to delete an empty selection.
  stub.calls.length = 0;
  clickAttr("[data-admin-period-delete-selected]", {});
  await settled();
  assert.equal(
    stub.calls.filter((call) => call.method === "DELETE").length,
    0,
    "an empty selection is never sent",
  );
  assert.match(
    host.innerHTML,
    /Nothing was deleted — Select the financial periods you want to delete \(p\. 24\)\./,
  );

  const pick = (periodId: string, checked: boolean): void => {
    fire(
      "change",
      element([], {
        name: "admin-period-select",
        dataset: { adminPeriodSelect: periodId },
        checked,
      }),
    );
  };
  pick("2026-01", true);
  pick("2026-02", true);
  pick("2026-02", true);
  await settled();
  assert.match(host.innerHTML, /data-admin-period-select="2026-01" checked/);
  assert.match(host.innerHTML, /data-admin-period-select="2026-02" checked/);
  assert.doesNotMatch(host.innerHTML, /data-admin-period-select="2026-03" checked/);
  assert.match(host.innerHTML, /Delete selected \(2\)/);
  assert.doesNotMatch(host.innerHTML, /data-admin-period-delete-selected disabled/);

  pick("2026-02", false);
  pick("2026-03", true);
  await settled();
  assert.doesNotMatch(host.innerHTML, /data-admin-period-select="2026-02" checked/);

  stub.calls.length = 0;
  clickAttr("[data-admin-period-delete-selected]", {});
  await settled();
  const sent = stub.calls.find((call) => call.method === "DELETE");
  assert.ok(sent, "the selection is deleted through one command");
  assert.equal(sent?.path, PERIOD_BASE);
  assert.deepEqual(sent?.body, { period_ids: ["2026-01", "2026-03"] });
  assert.match(host.innerHTML, /Financial periods deleted\. 2/);
  assert.equal(
    stub.calls.some((call) => call.method === "GET" && call.path === PERIOD_BASE),
    true,
    "the register is read back from the server",
  );
  // A answered selection starts empty again, whatever the reload brought back.
  assert.doesNotMatch(host.innerHTML, /data-admin-period-select="2026-01" checked/);
  assert.match(host.innerHTML, /Delete selected \(0\)/);
});

test("a selected period with past period actuals keeps every period of the selection", async () => {
  const stub = mountTransport(
    {},
    {},
    null,
    null,
    threePeriods,
    httpError("FINANCIAL_PERIOD_HAS_PERIOD_ACTUALS"),
  );
  const { host, clickAttr, fire, element } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
    initialTab: "periods",
  });
  await settled();
  fire(
    "change",
    element([], {
      name: "admin-period-select",
      dataset: { adminPeriodSelect: "2026-01" },
      checked: true,
    }),
  );
  fire(
    "change",
    element([], {
      name: "admin-period-select",
      dataset: { adminPeriodSelect: "2026-02" },
      checked: true,
    }),
  );
  await settled();
  stub.calls.length = 0;

  clickAttr("[data-admin-period-delete-selected]", {});
  await settled();

  assert.match(
    host.innerHTML,
    /Financial periods were not deleted — A financial period that contains past period actual data cannot be deleted \(p\. 24\)\. When several periods are selected, none of them are deleted\./,
  );
  // p. 24 keeps the whole selection, so the window shows the server's register again.
  assert.equal(
    stub.calls.filter((call) => call.method === "GET" && call.path === PERIOD_BASE).length,
    1,
  );
  assert.match(host.innerHTML, /data-admin-period-row/);
});

test("a viewer sees no selection and no multi-period delete command", async () => {
  const stub = mountTransport({}, {}, null, null, threePeriods);
  const { host } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: false,
    initialTab: "periods",
  });
  await settled();

  assert.doesNotMatch(host.innerHTML, /data-admin-period-select/);
  assert.doesNotMatch(host.innerHTML, /data-admin-period-delete-selected/);
  assert.doesNotMatch(host.innerHTML, /<th>Select/);
  assert.match(host.innerHTML, /data-admin-period-row/);
  assert.equal(stub.calls.some((call) => call.method === "DELETE"), false);
});

// ---------------------------------------------------------------- p. 21, the register
// Help G57535-02 printed p. 21: "Choose Admin, Financial Period Calendars … Click Add …
// In the Financial Period Calendar Name field, type the name for the new calendar … If you
// want this calendar to be the default financial period calendar to be assigned to new
// projects and projects imported without a financial period calendar, mar the Default
// option." Chapter 14 and its Assign Financial Period Calendars dialog decide which one a
// project uses, and p. 22 is the Modify that renames the selected row.

test("the calendar register reads its rows and the calendar this project uses", async () => {
  const stub = mountTransport();
  const loaded = await loadFinancialPeriodCalendars(stub.transport, context);
  assert.equal(loaded.ok, true);
  if (!loaded.ok) return;
  assert.deepEqual(loaded.data.calendars, [
    { calendarId: "FY-2026", name: "Fiscal 2026", isDefault: true },
    { calendarId: "Q-2026", name: "Quarterly 2026", isDefault: false },
  ]);
  assert.equal(loaded.data.defaultCalendarId, "FY-2026");
  // Nothing is assigned, so the project reads through the default of p. 21 step 4.
  assert.equal(loaded.data.assigned, false);
  assert.equal(loaded.data.inForceCalendarId, "FY-2026");
  assert.deepEqual(
    stub.calls.map((call) => [call.method, call.path]),
    [
      ["GET", CALENDAR_BASE],
      ["GET", CALENDAR_IN_FORCE],
    ],
  );
});

test("a register that shows two defaults is refused instead of guessed at", async () => {
  const doubled = calendarRegisterFixture([
    { calendar_id: "a", name: "A", is_default: true },
    { calendar_id: "b", name: "B", is_default: true },
  ]);
  const stub = transport(() => ({ ok: true, data: doubled }));
  const loaded = await loadFinancialPeriodCalendars(stub.transport, context);
  assert.equal(loaded.ok, false);
  if (loaded.ok) return;
  assert.equal(loaded.error.code, "INVALID_FINANCIAL_PERIOD_CALENDAR_LIST");
  // It stops at the register, so the project is never read a second time.
  assert.equal(stub.calls.length, 1);

  // The same rows with one default are accepted, so the refusal is about the flag.
  const singleRows = [
    { calendar_id: "a", name: "A", is_default: true },
    { calendar_id: "b", name: "B", is_default: false },
  ];
  const single = transport((call) =>
    call.path === CALENDAR_IN_FORCE
      ? { ok: true, data: calendarEffectiveFixture("a", false) }
      : { ok: true, data: calendarRegisterFixture(singleRows) },
  );
  const accepted = await loadFinancialPeriodCalendars(single.transport, context);
  assert.equal(accepted.ok, true);

  // And a stated default the rows disagree with is the same contradiction.
  const mismatch = transport(() => ({
    ok: true,
    data: { ...calendarRegisterFixture(), default_calendar_id: "Q-2026" },
  }));
  const refused = await loadFinancialPeriodCalendars(mismatch.transport, context);
  assert.equal(refused.ok, false);
  if (refused.ok) return;
  assert.equal(refused.error.code, "INVALID_FINANCIAL_PERIOD_CALENDAR_LIST");
});

test("Add posts the p. 21 answers and Modify puts them to the selected calendar", async () => {
  const stub = mountTransport();
  const added = await saveFinancialPeriodCalendar(stub.transport, context, {
    calendarId: " FY-2027 ",
    name: "Fiscal 2027",
    isDefault: false,
    stored: false,
  });
  assert.equal(added.ok, true);
  if (!added.ok) return;
  assert.deepEqual(added.data, { calendarId: "FY-2027", name: "Fiscal 2027", isDefault: false });
  const post = stub.calls.find((call) => call.method === "POST");
  assert.equal(post?.path, CALENDAR_BASE);
  assert.deepEqual(post?.body, { calendar_id: "FY-2027", name: "Fiscal 2027", is_default: false });

  stub.calls.length = 0;
  const renamed = await saveFinancialPeriodCalendar(stub.transport, context, {
    calendarId: "FY-2026",
    name: "Corporate FY",
    isDefault: true,
    stored: true,
  });
  assert.equal(renamed.ok, true);
  if (!renamed.ok) return;
  const put = stub.calls.find((call) => call.method === "PUT");
  assert.equal(put?.path, `${CALENDAR_BASE}/FY-2026`);
  assert.deepEqual(put?.body, { calendar_id: "FY-2026", name: "Corporate FY", is_default: true });
  assert.equal(renamed.data.isDefault, true);
});

test("assigning answers Ch. 14 and taking it back leaves the project on the default", async () => {
  const stub = mountTransport();
  const assigned = await assignFinancialPeriodCalendar(stub.transport, context, "Q-2026");
  assert.equal(assigned.ok, true);
  if (!assigned.ok) return;
  assert.deepEqual(assigned.data, { assigned: true, calendarId: "Q-2026" });
  const put = stub.calls.find((call) => call.method === "PUT");
  assert.equal(put?.path, CALENDAR_IN_FORCE);
  assert.deepEqual(put?.body, { calendar_id: "Q-2026" });

  // The window reads the answer back instead of trusting the command it sent.
  const forced = await loadFinancialPeriodCalendars(stub.transport, context);
  assert.equal(forced.ok, true);
  if (!forced.ok) return;
  assert.equal(forced.data.assigned, true);
  assert.equal(forced.data.inForceCalendarId, "Q-2026");

  stub.calls.length = 0;
  const removed = await unassignFinancialPeriodCalendar(stub.transport, context);
  assert.equal(removed.ok, true);
  if (!removed.ok) return;
  assert.deepEqual(removed.data, { assigned: false, calendarId: null });
  assert.equal(
    stub.calls.some((call) => call.method === "DELETE" && call.path === CALENDAR_IN_FORCE),
    true,
  );
  const after = await loadFinancialPeriodCalendars(stub.transport, context);
  assert.equal(after.ok && after.data.inForceCalendarId, "FY-2026");
  assert.equal(after.ok && after.data.assigned, false);
});

test("an unknown calendar is refused and an answer that names none fails closed", async () => {
  const stub = mountTransport();
  const missing = await assignFinancialPeriodCalendar(stub.transport, context, "nope");
  assert.equal(missing.ok, false);
  if (missing.ok) return;
  assert.equal(missing.error.code, "P6_FINANCIAL_PERIOD_CALENDAR_NOT_FOUND");
  // The refusal changes nothing: the project still reads through the default.
  const forced = await loadFinancialPeriodCalendars(stub.transport, context);
  assert.equal(forced.ok && forced.data.assigned, false);
  assert.equal(forced.ok && forced.data.inForceCalendarId, "FY-2026");

  const lying = transport(() => ({
    ok: true,
    data: {
      contract_version: PERIOD_CALENDAR_API_VERSION,
      kind: "p6_financial_period_calendar_assignment",
      tenant_id: "T-1",
      project_id: "P-1",
      calendar_id: null,
      assigned: true,
    },
  }));
  const claimed = await assignFinancialPeriodCalendar(lying.transport, context, "FY-2026");
  assert.equal(claimed.ok, false);
  if (claimed.ok) return;
  assert.equal(claimed.error.code, "INVALID_FINANCIAL_PERIOD_CALENDAR_ASSIGN");
});

test("calendarFailure repeats the guide where the register gives only a code", () => {
  const say = (en: string): string => en;
  assert.match(calendarFailure(say, "AUTHORIZATION_PERMISSION_DENIED"), /p\. 24/);
  assert.match(calendarFailure(say, "FINANCIAL_PERIOD_CALENDAR_IN_USE"), /Ch\. 14/);
  assert.match(calendarFailure(say, "FINANCIAL_PERIOD_CALENDAR_HAS_PERIODS"), /p\. 24/);
  assert.match(calendarFailure(say, "INVALID_CALENDAR_ID"), /p\. 21/);
  assert.equal(calendarFailure(say, "SOMETHING_ELSE"), "(SOMETHING_ELSE)");
});

test("the calendars tab shows the register, its one Default and the calendar in force", async () => {
  const stub = mountTransport();
  const { host } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
    initialTab: "calendars",
  });
  await settled();

  assert.match(host.innerHTML, /<th>Financial Period Calendar Name<\/th>/);
  assert.match(host.innerHTML, /<th>Default<\/th>/);
  assert.match(host.innerHTML, /data-admin-calendar-edit="FY-2026"/);
  assert.match(
    host.innerHTML,
    /<input type="radio" name="admin-calendar-default" data-admin-calendar-default="FY-2026" checked/,
  );
  assert.doesNotMatch(host.innerHTML, /data-admin-calendar-default="Q-2026"[^>]*checked/);
  assert.match(host.innerHTML, /data-admin-calendar-in-force/);
  assert.match(
    host.innerHTML,
    /cut along Fiscal 2026, the default calendar, because this project has none assigned/,
  );
  // p. 21 steps 2-4 are exactly the three fields the Add form offers.
  assert.match(host.innerHTML, /<input name="admin-calendar-id"/);
  assert.match(host.innerHTML, /<input name="admin-calendar-name"/);
  assert.match(host.innerHTML, /<input name="admin-calendar-is-default" type="checkbox"/);
  assert.match(host.innerHTML, /Add calendar/);
  assert.doesNotMatch(host.innerHTML, /data-admin-calendar-error/);
});

test("a viewer reads the calendar register without a single write control", async () => {
  const stub = mountTransport();
  const { host } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: false,
    initialTab: "calendars",
  });
  await settled();

  assert.match(host.innerHTML, /data-admin-calendar-row/);
  assert.doesNotMatch(host.innerHTML, /Add calendar/);
  assert.doesNotMatch(host.innerHTML, /data-admin-calendar-delete/);
  assert.doesNotMatch(host.innerHTML, /data-admin-calendar-assign/);
  assert.match(host.innerHTML, /<input name="admin-calendar-name"[^>]*disabled/);
  assert.match(host.innerHTML, /<input type="radio" name="admin-calendar-default"[^>]*disabled/);
  assert.equal(
    stub.calls.some((call) => call.method !== "GET"),
    false,
  );
});

test("the calendars tab adds a calendar and the register shows the moved Default", async () => {
  const stub = mountTransport();
  const { host, element, fire, submit } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
    initialTab: "calendars",
  });
  await settled();
  stub.calls.length = 0;

  fire("input", element([], { name: "admin-calendar-id", value: "fy-2027" }));
  fire("input", element([], { name: "admin-calendar-name", value: "Fiscal 2027" }));
  fire("change", element([], { name: "admin-calendar-is-default", checked: true }));
  submit("[data-admin-calendar-form]");
  await settled();

  const post = stub.calls.find((call) => call.method === "POST");
  assert.equal(post?.path, CALENDAR_BASE);
  assert.deepEqual(post?.body, { calendar_id: "fy-2027", name: "Fiscal 2027", is_default: true });
  assert.match(host.innerHTML, /Financial period calendar added\. Fiscal 2027/);
  // p. 21 step 4: one default for the organization, so the other row lost the flag.
  assert.match(
    host.innerHTML,
    /<input type="radio" name="admin-calendar-default" data-admin-calendar-default="fy-2027" checked/,
  );
  assert.doesNotMatch(host.innerHTML, /data-admin-calendar-default="FY-2026"[^>]*checked/);
  // An unassigned project now reads through the calendar it just gained.
  assert.match(host.innerHTML, /cut along Fiscal 2027, the default calendar/);
  // The form is an Add form again, not still bound to the row it stored.
  assert.doesNotMatch(host.innerHTML, /Save calendar/);
});

test("Modify keeps the calendar ID and only renames the selected row (p. 22)", async () => {
  const stub = mountTransport();
  const { host, clickAttr, element, fire, submit } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
    initialTab: "calendars",
  });
  await settled();

  clickAttr("[data-admin-calendar-edit]", { adminCalendarEdit: "Q-2026" });
  await settled();
  assert.match(host.innerHTML, /<input name="admin-calendar-id"[^>]*disabled/);
  assert.match(host.innerHTML, /<input name="admin-calendar-name" value="Quarterly 2026"/);
  assert.match(host.innerHTML, /Save calendar/);
  assert.match(host.innerHTML, /data-admin-action="cancel-calendar"/);
  assert.match(
    host.innerHTML,
    /Modify renames the selected calendar and keeps its identity \(p\. 22\)/,
  );

  stub.calls.length = 0;
  fire("input", element([], { name: "admin-calendar-name", value: "Quarterly" }));
  submit("[data-admin-calendar-form]");
  await settled();

  const put = stub.calls.find((call) => call.method === "PUT");
  assert.equal(put?.path, `${CALENDAR_BASE}/Q-2026`);
  assert.deepEqual(put?.body, { calendar_id: "Q-2026", name: "Quarterly", is_default: false });
  assert.match(host.innerHTML, /Financial period calendar saved\. Quarterly/);
  // Leaving the Default box alone must not clear the flag the other row holds.
  assert.match(host.innerHTML, /data-admin-calendar-default="FY-2026"[^>]*checked/);
});

test("the Cancel of a calendar Modify returns the form to Add", async () => {
  const { host, clickAttr } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: mountTransport().transport,
    context,
    locale: "en",
    canAdmin: true,
    initialTab: "calendars",
  });
  await settled();
  clickAttr("[data-admin-calendar-edit]", { adminCalendarEdit: "Q-2026" });
  await settled();
  assert.match(host.innerHTML, /Save calendar/);

  clickAttr("[data-admin-action]", { adminAction: "cancel-calendar" });
  await settled();
  assert.doesNotMatch(host.innerHTML, /Save calendar/);
  assert.match(host.innerHTML, /Add calendar/);
  assert.match(host.innerHTML, /<input name="admin-calendar-name" value=""/);
});

test("marrying the Default box of another row moves the flag the way p. 21 does", async () => {
  const stub = mountTransport();
  const { host, change, element } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
    initialTab: "calendars",
  });
  await settled();
  stub.calls.length = 0;

  change(
    element([], {
      name: "admin-calendar-default",
      checked: true,
      dataset: { adminCalendarDefault: "Q-2026" },
    }),
  );
  await settled();

  const put = stub.calls.find((call) => call.method === "PUT");
  assert.equal(put?.path, `${CALENDAR_BASE}/Q-2026`);
  assert.deepEqual(put?.body, {
    calendar_id: "Q-2026",
    name: "Quarterly 2026",
    is_default: true,
  });
  assert.match(host.innerHTML, /Default financial period calendar: Quarterly 2026/);
  assert.match(host.innerHTML, /data-admin-calendar-default="Q-2026"[^>]*checked/);
  assert.doesNotMatch(host.innerHTML, /data-admin-calendar-default="FY-2026"[^>]*checked/);
  // Ch. 14: with no assignment of its own the project follows the default it just moved.
  assert.match(host.innerHTML, /cut along Quarterly 2026, the default calendar/);
});

test("the Ch. 14 assign command needs a picked row and can be taken back", async () => {
  const stub = mountTransport();
  const { host, change, clickAttr, element } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
    initialTab: "calendars",
  });
  await settled();

  // The dialog assigns a selection, so with none picked neither command is offered.
  assert.match(host.innerHTML, /<button type="button" data-admin-calendar-assign disabled/);
  assert.match(host.innerHTML, /<button type="button" data-admin-calendar-unassign disabled/);
  stub.calls.length = 0;

  change(
    element([], {
      name: "admin-calendar-pick",
      checked: true,
      dataset: { adminCalendarPick: "Q-2026" },
    }),
  );
  await settled();
  assert.match(
    host.innerHTML,
    /data-admin-calendar-row data-calendar-id="Q-2026" data-selected="1"/,
  );
  assert.match(host.innerHTML, /<button type="button" data-admin-calendar-assign /);

  clickAttr("[data-admin-calendar-assign]", {});
  await settled();
  const put = stub.calls.find((call) => call.method === "PUT");
  assert.equal(put?.path, CALENDAR_IN_FORCE);
  assert.deepEqual(put?.body, { calendar_id: "Q-2026" });
  // Ch. 14 names the calendar by its Name column, so the confirmation does too.
  assert.match(
    host.innerHTML,
    /Assigned to this project: Quarterly 2026/,
  );
  assert.match(
    host.innerHTML,
    /the calendar assigned to it in the Assign Financial Period Calendars dialog/,
  );

  stub.calls.length = 0;
  clickAttr("[data-admin-calendar-unassign]", {});
  await settled();
  assert.equal(
    stub.calls.some((call) => call.method === "DELETE" && call.path === CALENDAR_IN_FORCE),
    true,
  );
  assert.match(
    host.innerHTML,
    /Assignment removed; this project reads through the default calendar again: Fiscal 2026/,
  );
  // The unassigned project is back on the default row in the table too (p. 21 step 4).
  assert.match(
    host.innerHTML,
    /cut along Fiscal 2026, the default calendar, because this project has none assigned/,
  );
});

test("a calendar this project uses stays, and the window repeats Ch. 14", async () => {
  const stub = mountTransport();
  const { host, change, clickAttr, element } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
    initialTab: "calendars",
  });
  await settled();
  change(
    element([], {
      name: "admin-calendar-pick",
      checked: true,
      dataset: { adminCalendarPick: "Q-2026" },
    }),
  );
  await settled();
  clickAttr("[data-admin-calendar-assign]", {});
  await settled();
  stub.calls.length = 0;

  clickAttr("[data-admin-calendar-delete]", { adminCalendarDelete: "Q-2026" });
  await settled();

  assert.equal(
    stub.calls.some(
      (call) => call.method === "DELETE" && call.path === `${CALENDAR_BASE}/Q-2026`,
    ),
    true,
  );
  assert.match(
    host.innerHTML,
    /Financial period calendar was not deleted — This project uses that calendar, so removing it would leave its periods without one\. Assign another calendar first \(Ch\. 14\)\./,
  );
  // The register is read back, so the surviving row is still on the screen.
  assert.match(host.innerHTML, /data-admin-calendar-edit="Q-2026"/);
});

test("a calendar nobody uses deletes and leaves the register", async () => {
  const stub = mountTransport();
  const { host, clickAttr } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
    initialTab: "calendars",
  });
  await settled();
  stub.calls.length = 0;

  clickAttr("[data-admin-calendar-delete]", { adminCalendarDelete: "Q-2026" });
  await settled();

  assert.match(host.innerHTML, /Financial period calendar deleted\. Q-2026/);
  assert.doesNotMatch(host.innerHTML, /data-admin-calendar-edit="Q-2026"/);
  assert.match(host.innerHTML, /data-admin-calendar-edit="FY-2026"/);
});

test("the Add/Edit/Delete Financial Period Calendars privilege is the gate (p. 24)", async () => {
  const stub = mountTransport(
    {},
    {},
    null,
    null,
    periodList,
    null,
    null,
    httpError("AUTHORIZATION_PERMISSION_DENIED"),
  );
  const { host, clickAttr } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
    initialTab: "calendars",
  });
  await settled();
  stub.calls.length = 0;

  clickAttr("[data-admin-calendar-delete]", { adminCalendarDelete: "Q-2026" });
  await settled();

  assert.match(
    host.innerHTML,
    /You must have the Add\/Edit\/Delete Financial Period Calendars global privilege to add or edit data in the Financial Periods dialog box \(p\. 24\)\./,
  );
  // The row stays, because the window never claims a write it did not get.
  assert.match(host.innerHTML, /data-admin-calendar-edit="Q-2026"/);
});

test("an organization with no calendar says so and lets the first row be added", async () => {
  const stub = mountTransport({}, {}, null, null, periodList, null, []);
  const { host, element, fire, submit } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
    initialTab: "calendars",
  });
  await settled();

  assert.match(host.innerHTML, /data-admin-calendar-empty/);
  assert.match(host.innerHTML, /No financial period calendars are defined for this organization/);
  assert.match(host.innerHTML, /This project has no financial period calendar in force/);
  assert.match(host.innerHTML, /<button type="button" data-admin-calendar-assign disabled/);

  fire("input", element([], { name: "admin-calendar-id", value: "FY" }));
  fire("input", element([], { name: "admin-calendar-name", value: "Fiscal Year" }));
  fire("change", element([], { name: "admin-calendar-is-default", checked: true }));
  submit("[data-admin-calendar-form]");
  await settled();

  assert.match(host.innerHTML, /Financial period calendar added\. Fiscal Year/);
  assert.doesNotMatch(host.innerHTML, /data-admin-calendar-empty/);
  assert.match(host.innerHTML, /cut along Fiscal Year, the default calendar/);
});

test("a register the server will not answer shows its own refusal, not an empty table", async () => {
  const stub = mountTransport(
    {},
    {},
    null,
    null,
    periodList,
    null,
    null,
    null,
    httpError("HTTP_503"),
  );
  const { host } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
    initialTab: "calendars",
  });
  await settled();

  assert.match(host.innerHTML, /data-admin-calendar-error/);
  assert.match(
    host.innerHTML,
    /The financial period calendar register could not be read — \(HTTP_503\)/,
  );
  assert.doesNotMatch(host.innerHTML, /data-admin-calendar-row/);
  // Reading the register failed, so no row may be offered for a write.
  assert.doesNotMatch(host.innerHTML, /data-admin-calendar-delete/);
});

// ---------------------------------------------------------------- consent notices
// G57535-02 ch.12 printed pp.2-3 (Configuring and Auditing Consent Notices) and
// ch.14 printed pp.38, 112, 168 (the tabs themselves). These tests cover the
// client half of that unit: the payloads the windows send, the contract they
// refuse, and the two tabs a project administrator opens.

const CONSENT_BASE = `${BASE}/consent`;

/** One row of the Consent Type list, exactly as ConsentNotice.as_dict() returns it. */
function consentNoticeDto(overrides: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    consent_type: "login_page",
    label: "Login page",
    message: "P6 records your personal information.",
    text_hash: "a".repeat(32),
    is_enabled: true,
    revision: 1,
    updated_at: "2026-12-06T12:00:00+00:00",
    updated_by: "preview-admin",
    ...overrides,
  };
}

/** The five printed types, the unconfigured ones as the revision 0 drafts they are. */
function consentNoticesDto(): Record<string, unknown> {
  return {
    contract_version: ADMIN_API_VERSION,
    notices: CONSENT_TYPES.map((type) =>
      consentNoticeDto({
        consent_type: type,
        label: CONSENT_TYPE_LABELS[type],
        message: "",
        text_hash: "",
        is_enabled: false,
        revision: 0,
        updated_at: null,
        updated_by: null,
      }),
    ),
  };
}

function consentAcceptanceDto(overrides: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    contract_version: ADMIN_API_VERSION,
    consent_type: "download_data",
    rows: [
      {
        user_id: "U-1",
        personal_name: "Site Engineer",
        status: "rejected",
        responded_at: "2026-12-06T12:00:00+00:00",
        email: "engineer@site.example",
        office_phone: "+98 21 8800 1234",
      },
      {
        user_id: "U-2",
        personal_name: "Planner",
        status: CONSENT_STATUS_NOT_RESPONDED,
        responded_at: "",
        email: "planner@site.example",
        office_phone: "",
      },
    ],
    counts: { accepted: 0, rejected: 1, [CONSENT_STATUS_NOT_RESPONDED]: 1 },
    directory_available: true,
    ...overrides,
  };
}

test("the Consent Type list is read in the order p.38 prints it", async () => {
  const payload = consentNoticesDto();
  const stub = transport(() => ({ ok: true, data: payload }));
  const loaded = await loadConsentNotices(stub.transport, context);
  assert.equal(loaded.ok, true);
  if (!loaded.ok) return;
  assert.deepEqual(stub.calls[0], {
    method: "GET",
    path: `${CONSENT_BASE}/notices`,
    body: context,
    idempotencyKey: undefined,
  });
  assert.deepEqual(
    loaded.data.map((row) => row.consentType),
    [...CONSENT_TYPES],
  );
  // p.2 step 4 edits the message and the box of the selected type, so both belong
  // to the row the tab holds, and an unconfigured type is a disabled draft.
  assert.deepEqual(
    loaded.data.map((row) => [row.label, row.isEnabled, row.revision]),
    CONSENT_TYPES.map((type) => [CONSENT_TYPE_LABELS[type], false, 0]),
  );
});

test("a list missing one of the five printed types is refused", async () => {
  const rows = (consentNoticesDto().notices as Record<string, unknown>[]).slice(0, 4);
  // The dialog prints a line for every type, so a short list is a broken reply, not
  // a shorter list.
  assert.throws(
    () => parseConsentNoticeList({ contract_version: ADMIN_API_VERSION, notices: rows }),
    /INVALID_ADMIN_CONSENT_LIST/,
  );
  const stub = transport(() => ({
    ok: true,
    data: { contract_version: ADMIN_API_VERSION, notices: rows },
  }));
  const loaded = await loadConsentNotices(stub.transport, context);
  assert.equal(loaded.ok, false);
  if (loaded.ok) return;
  assert.equal(loaded.error.code, "INVALID_ADMIN_CONSENT_LIST");
});

test("saving a notice writes the message and the enable box of one type (p. 2)", async () => {
  const stub = transport(() => ({
    ok: true,
    data: consentNoticeDto({ message: "Accept before you export.", revision: 2 }),
  }));
  const saved = await saveConsentNotice(
    stub.transport,
    context,
    { consentType: "download_data", message: "Accept before you export.", isEnabled: true },
    { expectedRevision: 1 },
  );
  assert.equal(saved.ok, true);
  assert.deepEqual(stub.calls[0], {
    method: "PUT",
    path: `${CONSENT_BASE}/download_data`,
    body: {
      message: "Accept before you export.",
      is_enabled: true,
      expected_revision: 1,
    },
    idempotencyKey: undefined,
  });
  if (saved.ok) assert.equal(saved.data.revision, 2);
});

test("the acceptance grid carries the identity columns of p. 168", async () => {
  const stub = transport(() => ({ ok: true, data: consentAcceptanceDto() }));
  const loaded = await loadConsentAcceptance(stub.transport, context, "download_data");
  assert.equal(loaded.ok, true);
  if (!loaded.ok) return;
  assert.equal(stub.calls[0].path, `${CONSENT_BASE}/acceptance?consent_type=download_data`);
  assert.deepEqual(loaded.data.rows[0], {
    userId: "U-1",
    personalName: "Site Engineer",
    status: "rejected",
    respondedAt: "2026-12-06T12:00:00+00:00",
    email: "engineer@site.example",
    officePhone: "+98 21 8800 1234",
  });
  // The three states are counted, because the Email button addresses two of them.
  assert.deepEqual(loaded.data.counts, {
    accepted: 0,
    rejected: 1,
    [CONSENT_STATUS_NOT_RESPONDED]: 1,
  });
  assert.equal(loaded.data.directoryAvailable, true);
  assert.equal(consentStatusText((en: string) => en, CONSENT_STATUS_NOT_RESPONDED), "Not Responded");
});

test("a status the guide does not print is refused, not counted nowhere", async () => {
  const broken = consentAcceptanceDto({
    rows: [
      {
        user_id: "U-9",
        personal_name: "Unknown",
        status: "maybe",
        responded_at: "",
        email: "",
        office_phone: "",
      },
    ],
  });
  const stub = transport(() => ({ ok: true, data: broken }));
  // A status outside Accepted / Rejected / Not Responded would be counted under no
  // column of the tab, so the whole reply is refused.
  assert.throws(() => parseConsentAcceptanceView(broken), /INVALID_ADMIN_CONSENT_STATUS_LIST/);
  const loaded = await loadConsentAcceptance(stub.transport, context, "download_data");
  assert.equal(loaded.ok, false);
  if (loaded.ok) return;
  assert.equal(loaded.error.code, "INVALID_ADMIN_CONSENT_STATUS_LIST");
});

test("Forget All names the type it resets (p. 168)", async () => {
  const stub = transport(() => ({
    ok: true,
    data: {
      contract_version: ADMIN_API_VERSION,
      forgotten: true,
      consent_type: "add_users",
      reset_users: 3,
    },
  }));
  const result = await forgetAllConsentAcceptance(stub.transport, context, "add_users", "k-1");
  assert.equal(result.ok, true);
  if (!result.ok) return;
  assert.equal(stub.calls[0].path, `${CONSENT_BASE}/forget-all`);
  assert.deepEqual(stub.calls[0].body, { consent_type: "add_users" });
  assert.deepEqual(result.data, { consentType: "add_users", resetUsers: 3 });
});

test("the user gate reads, answers and withdraws the way p. 112 words it", async () => {
  const stub = transport((call) => {
    if (call.method === "GET") {
      return {
        ok: true,
        data: {
          contract_version: ADMIN_API_VERSION,
          consent_type: "visualizer_login",
          label: "Visualizer login",
          required: true,
          status: CONSENT_STATUS_NOT_RESPONDED,
          accepted: false,
          message: "Accept before you log into P6 Visualizer.",
          revision: 1,
          text_hash: "b".repeat(32),
        },
      };
    }
    if (call.path === `${CONSENT_BASE}/forget`) {
      return {
        ok: true,
        data: {
          contract_version: ADMIN_API_VERSION,
          withdrawn: true,
          consent_types: ["visualizer_login", "login_page"],
          scope: "all",
        },
      };
    }
    return {
      ok: true,
      data: {
        contract_version: ADMIN_API_VERSION,
        consent_type: "visualizer_login",
        user_id: "U-1",
        decision: "accepted",
        responded_at: "2026-12-06T12:00:00+00:00",
        responded_by: "U-1",
        accepted_text_hash: "b".repeat(32),
      },
    };
  });

  const gate = await loadConsentStatus(stub.transport, context, "visualizer_login");
  assert.equal(gate.ok, true);
  if (!gate.ok) return;
  assert.equal(gate.data.required, true);
  assert.equal(gate.data.status, CONSENT_STATUS_NOT_RESPONDED);

  const answer = await recordConsentAnswer(stub.transport, context, "visualizer_login", "accepted");
  assert.equal(answer.ok, true);
  if (!answer.ok) return;
  assert.deepEqual(answer.data, {
    decision: "accepted",
    acceptedTextHash: "b".repeat(32),
    respondedAt: "2026-12-06T12:00:00+00:00",
  });

  // "withdraw your previous agreements to consent notices" is plural: no type is
  // named, so the whole set is withdrawn.
  const withdrawal = await forgetConsentAnswer(stub.transport, context);
  assert.equal(withdrawal.ok, true);
  if (!withdrawal.ok) return;
  assert.deepEqual(stub.calls.at(-1)?.body, {});
  assert.deepEqual(withdrawal.data.consentTypes, ["visualizer_login", "login_page"]);
  assert.equal(withdrawal.data.scope, "all");
});

test("the refusal messages repeat the printed rule", () => {
  const say = (en: string): string => en;
  assert.match(
    consentFailure(say, "ADMIN_CONSENT_NOTICE_DISABLED"),
    /Users will not see the consent notices of a type that is not enabled/,
  );
  assert.match(
    consentFailure(say, "ADMIN_CONSENT_MESSAGE_REQUIRED"),
    /Enable Consent Notice needs a Consent Message/,
  );
  assert.match(
    consentFailure(say, "INVALID_ADMIN_CONSENT_TYPE"),
    /Add resources, Add users, Download data, Login page and Visualizer login/,
  );
});

/** The Administration mount, with a consent register that behaves like the store. */
function consentMount(
  options: { consentRead?: ApiResult<unknown>; enabled?: Record<string, string> } = {},
): {
  transport: ApiTransport;
  calls: Call[];
} {
  const base = mountTransport();
  const calls: Call[] = [];
  let notices: Record<string, unknown>[] = (
    consentNoticesDto().notices as Record<string, unknown>[]
  ).map((row) => {
    const type = String(row.consent_type);
    const message = options.enabled?.[type];
    // A configured notice is the revision 1 row the store returns, not a draft.
    return message === undefined
      ? { ...row }
      : {
          ...row,
          message,
          is_enabled: true,
          text_hash: "d".repeat(32),
          revision: 1,
          updated_at: "2026-12-06T12:00:00+00:00",
          updated_by: "preview-admin",
        };
  });
  let acceptance = consentAcceptanceDto() as Record<string, unknown>;
  // The logged-in user's own answers, the same two states the store keeps (D-502).
  const myAnswers: Record<string, string> = {};
  const noticeOf = (type: string): Record<string, unknown> | undefined =>
    notices.find((item) => item.consent_type === type);
  const baseTransport = base.transport as unknown as Record<
    string,
    (path: string, body?: unknown, ctx?: ProjectContext, key?: string) => Promise<ApiResult<unknown>>
  >;
  const send = (method: string) =>
    async (path: string, body?: unknown, ctx?: ProjectContext, idempotencyKey?: string) => {
      calls.push({ method: method.toUpperCase(), path, body, idempotencyKey });
      if (!path.startsWith(CONSENT_BASE)) {
        return baseTransport[method](path, body, ctx, idempotencyKey);
      }
      if (options.consentRead && method === "get") return options.consentRead;
      if (method === "get" && path.startsWith(`${CONSENT_BASE}/notices`)) {
        return { ok: true, data: { contract_version: ADMIN_API_VERSION, notices } };
      }
      if (method === "get" && path.startsWith(`${CONSENT_BASE}/acceptance`)) {
        return { ok: true, data: acceptance };
      }
      if (method === "get" && path.startsWith(`${CONSENT_BASE}/status`)) {
        const type = new URLSearchParams(path.slice(path.indexOf("?") + 1)).get("consent_type");
        const row = type ? noticeOf(type) : undefined;
        if (!row) return httpError("INVALID_ADMIN_CONSENT_TYPE");
        return {
          ok: true,
          data: {
            contract_version: ADMIN_API_VERSION,
            consent_type: row.consent_type,
            label: row.label,
            required: row.is_enabled === true,
            status: myAnswers[String(row.consent_type)] ?? CONSENT_STATUS_NOT_RESPONDED,
            accepted: myAnswers[String(row.consent_type)] === "accepted",
            message: row.message,
            revision: row.revision,
            text_hash: row.text_hash,
          },
        };
      }
      if (method === "post" && path === `${CONSENT_BASE}/answer`) {
        const payload = (body ?? {}) as Record<string, unknown>;
        const type = String(payload.consent_type ?? "");
        const row = noticeOf(type);
        if (!row) return httpError("INVALID_ADMIN_CONSENT_TYPE");
        // p.38: only an enabled notice is shown, so a disabled type has no answer.
        if (row.is_enabled !== true) return httpError("ADMIN_CONSENT_NOTICE_DISABLED");
        myAnswers[type] = String(payload.decision ?? "");
        return {
          ok: true,
          data: {
            contract_version: ADMIN_API_VERSION,
            consent_type: type,
            user_id: "U-1",
            decision: payload.decision,
            responded_at: "2026-12-06T12:00:00+00:00",
            responded_by: "U-1",
            accepted_text_hash: row.text_hash,
          },
        };
      }
      if (method === "post" && path === `${CONSENT_BASE}/forget`) {
        const types = Object.keys(myAnswers);
        for (const type of types) delete myAnswers[type];
        return {
          ok: true,
          data: {
            contract_version: ADMIN_API_VERSION,
            withdrawn: true,
            consent_types: types,
            scope: "all",
          },
        };
      }
      if (method === "put") {
        const type = path.slice(`${CONSENT_BASE}/`.length);
        const payload = (body ?? {}) as Record<string, unknown>;
        const row = noticeOf(type);
        if (!row) return httpError("INVALID_ADMIN_CONSENT_TYPE");
        const stored = {
          ...row,
          message: String(payload.message ?? ""),
          is_enabled: payload.is_enabled === true,
          text_hash: "c".repeat(32),
          revision: Number(row.revision) + 1,
          updated_at: "2026-12-06T12:00:00+00:00",
          updated_by: "preview-admin",
        };
        notices = notices.map((item) => (item.consent_type === type ? stored : item));
        acceptance = { ...consentAcceptanceDto(), consent_type: type };
        // Editing the text is what makes an earlier answer lapse (p. 38).
        if (String(row.message) !== String(stored.message)) delete myAnswers[type];
        return { ok: true, data: { contract_version: ADMIN_API_VERSION, ...stored } };
      }
      if (method === "post" && path === `${CONSENT_BASE}/email`) {
        const payload = (body ?? {}) as Record<string, unknown>;
        // The audience is the server's, from the same rows the tab paints:
        // everyone who is not Accepted (ch.12 printed p.3).
        const audience = (
          consentAcceptanceDto().rows as Record<string, unknown>[]
        ).filter((row) => row.status !== "accepted");
        return {
          ok: true,
          data: {
            contract_version: ADMIN_API_VERSION,
            emailed: false,
            delivered: false,
            transport: "none",
            consent_type: String(payload.consent_type ?? ""),
            recipients: audience.length,
            recipient_ids: audience.map((row) => String(row.user_id)),
            rejected: 1,
            not_responded: 1,
            directory_available: true,
          },
        };
      }
      if (method === "post" && path === `${CONSENT_BASE}/forget-all`) {
        const payload = (body ?? {}) as Record<string, unknown>;
        acceptance = {
          ...consentAcceptanceDto(),
          consent_type: String(payload.consent_type ?? ""),
          rows: (consentAcceptanceDto().rows as Record<string, unknown>[]).map((row) => ({
            ...row,
            status: CONSENT_STATUS_NOT_RESPONDED,
            responded_at: "",
          })),
          counts: { accepted: 0, rejected: 0, [CONSENT_STATUS_NOT_RESPONDED]: 2 },
        };
        return {
          ok: true,
          data: {
            contract_version: ADMIN_API_VERSION,
            forgotten: true,
            consent_type: String(payload.consent_type ?? ""),
            reset_users: 2,
          },
        };
      }
      return httpError("ADMIN_REQUEST_INVALID");
    };
  return {
    calls,
    transport: {
      get: send("get"),
      post: send("post"),
      patch: send("patch"),
      put: send("put"),
      delete: send("delete"),
    } as unknown as ApiTransport,
  };
}

test("the Consent Notice tab lists the five types and edits only after Modify", async () => {
  const stub = consentMount();
  const { host, clickAttr, change, submit } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
    initialTab: "consent",
  });
  await settled();

  // p.2 step 3 selects from the list; the five printed names are all there.
  for (const type of CONSENT_TYPES) {
    assert.match(host.innerHTML, new RegExp(`data-admin-consent-type="${type}"`));
  }
  // The stored text is read-only until the administrator asks to modify it.
  assert.match(host.innerHTML, /name="admin-consent-message"[^>]*readonly/);
  assert.doesNotMatch(host.innerHTML, /data-admin-action="cancel-consent"/);

  clickAttr("[data-admin-action]", { adminAction: "modify-consent" });
  await settled();
  assert.doesNotMatch(host.innerHTML, /readonly/);

  change({ name: "admin-consent-message", value: "Accept before you log in." });
  change({ name: "admin-consent-enabled", checked: true });
  stub.calls.length = 0;
  submit("[data-admin-consent-form]");
  await settled();

  const put = stub.calls.find((call) => call.method === "PUT");
  assert.ok(put, `no consent save in ${JSON.stringify(stub.calls)}`);
  assert.equal(put?.path, `${CONSENT_BASE}/add_resources`);
  // The revision the read reported goes back with the write, so a form built on a
  // superseded row cannot overwrite the newer one.
  assert.deepEqual(put?.body, {
    message: "Accept before you log in.",
    is_enabled: true,
    expected_revision: 0,
  });
  assert.match(host.innerHTML, /Consent notice saved as revision 1/);
  // The tab goes back to browse mode, showing the text the register now holds.
  assert.match(host.innerHTML, /name="admin-consent-message"[^>]*readonly/);
  assert.match(host.innerHTML, /name="admin-consent-enabled"[^>]*checked/);
  assert.match(host.innerHTML, /data-admin-consent-type="add_resources"[^>]*checked/);
  assert.match(host.innerHTML, /Revision 1 · preview-admin/);
});

test("Status of User Acceptance lists the three states and resets one type", async () => {
  const stub = consentMount();
  const { host, clickAttr } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
    initialTab: "consent-status",
  });
  await settled();

  assert.match(host.innerHTML, /data-user-id="U-1"/);
  assert.match(host.innerHTML, /Site Engineer/);
  assert.match(host.innerHTML, /Rejected/);
  assert.match(host.innerHTML, /Not Responded/);
  assert.match(host.innerHTML, /engineer@site\.example/);
  // The three printed states are counted, because the Email button addresses two of them.
  assert.match(host.innerHTML, /Accepted: 0/);
  assert.match(host.innerHTML, /Rejected: 1/);
  assert.match(host.innerHTML, /Not Responded: 1/);
  stub.calls.length = 0;

  clickAttr("[data-admin-consent-forget-all]", { adminConsentForgetAll: "download_data" });
  await settled();

  assert.deepEqual(
    stub.calls
      .filter((call) => call.method === "POST")
      .map((call) => [call.path, call.body]),
    [[`${CONSENT_BASE}/forget-all`, { consent_type: "download_data" }]],
  );
  assert.match(host.innerHTML, /Acceptance forgotten for 2 user\(s\)/);
  // The grid is read back after the reset, so the tab shows the new states.
  assert.equal(
    stub.calls.some(
      (call) => call.method === "GET" && call.path.startsWith(`${CONSENT_BASE}/acceptance`),
    ),
    true,
  );
  assert.match(host.innerHTML, /Not Responded: 2/);
  assert.match(host.innerHTML, /Rejected: 0/);
});

test("a member sees the consent tabs without the write controls", async () => {
  const stub = consentMount();
  const { host, click } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: false,
    initialTab: "consent",
  });
  await settled();
  assert.doesNotMatch(host.innerHTML, /data-admin-action="modify-consent"/);
  click("consent-status");
  await settled();
  assert.doesNotMatch(host.innerHTML, /data-admin-consent-forget-all/);
});

test("Email on the acceptance tab records the audience without claiming a send", async () => {
  const stub = consentMount();
  const { host, click, clickAttr } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
    initialTab: "consent",
  });
  await settled();
  click("consent-status");
  await settled();

  // ch.12 printed p.3 puts the button on this tab, for the type it is showing.
  assert.match(host.innerHTML, /data-admin-consent-email="download_data"/);
  stub.calls.length = 0;
  clickAttr("[data-admin-consent-email]", { adminConsentEmail: "download_data" });
  await settled();

  assert.deepEqual(
    stub.calls
      .filter((call) => call.method === "POST")
      .map((call) => [call.path, call.body]),
    [[`${CONSENT_BASE}/email`, { consent_type: "download_data" }]],
  );
  // Two rows on the tab are not Accepted, and the notice counts them in the
  // server's own words rather than the client's guess.
  assert.match(host.innerHTML, /E-mail request recorded for 2 user\(s\)/);
  assert.match(host.innerHTML, /nothing was sent/);
});

test("the e-mail receipt carries the audience count and the refusal to deliver", async () => {
  const stub = consentMount();
  const result = await emailConsentNoticeAudience(
    stub.transport,
    context,
    "download_data",
  );
  assert.equal(result.ok, true);
  if (!result.ok) return;
  assert.deepEqual(result.data, {
    consentType: "download_data",
    recipients: 2,
    rejected: 1,
    notResponded: 1,
    delivered: false,
    transport: "none",
  });
});

test("a member gets Print on the acceptance tab but not the write commands", async () => {
  const stub = consentMount();
  const { host, click, clickAttr } = mountHost();
  let printed = 0;
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: false,
    initialTab: "consent",
    print: () => {
      printed += 1;
    },
  });
  await settled();
  click("consent-status");
  await settled();

  // Email is a write; printing the list the tab already shows is not.
  assert.doesNotMatch(host.innerHTML, /data-admin-consent-email/);
  assert.match(host.innerHTML, /data-admin-consent-print="download_data"/);
  clickAttr("[data-admin-consent-print]", { adminConsentPrint: "download_data" });
  await settled();
  assert.equal(printed, 1);
  assert.match(host.innerHTML, /handed to the print dialog/);
  assert.equal(
    stub.calls.filter((call) => call.method === "POST").length,
    0,
    "Print reached the server, but it is a local action",
  );
});

test("a window that cannot print says so instead of looking idle", async () => {
  const { host, click, clickAttr } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: consentMount().transport,
    context,
    locale: "en",
    canAdmin: true,
    initialTab: "consent",
  });
  await settled();
  click("consent-status");
  await settled();

  // No seam and no window in this runtime, so the button reports the refusal.
  clickAttr("[data-admin-consent-print]", { adminConsentPrint: "download_data" });
  await settled();
  assert.match(host.innerHTML, /This window cannot open a print dialog\./);
});

test("a database without the consent register says so and keeps Administration open", async () => {
  const stub = consentMount({ consentRead: httpError("ADMIN_REQUEST_INVALID") });
  const { host } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
    initialTab: "consent",
  });
  await settled();

  assert.match(host.innerHTML, /data-admin-consent-error/);
  assert.match(
    host.innerHTML,
    /The consent notice register could not be read — \(ADMIN_REQUEST_INVALID\)/,
  );
  // An optional read: the rest of the window is still usable.
  assert.match(host.innerHTML, /data-admin-tab="preferences"/);
});

test("an enabled notice is the one the user is asked about (p. 38, p. 112)", async () => {
  const { host, clickAttr, change, submit } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: consentMount().transport,
    context,
    locale: "en",
    canAdmin: true,
    initialTab: "consent",
  });
  await settled();

  // Nothing is configured yet, so the panel says the user is not asked and offers no
  // answer button — p.38 only shows a notice of an enabled type.
  assert.match(host.innerHTML, /data-admin-consent-mine/);
  assert.match(host.innerHTML, /you are not asked for this type/);
  assert.doesNotMatch(host.innerHTML, /data-admin-consent-answer/);

  clickAttr("[data-admin-action]", { adminAction: "modify-consent" });
  await settled();
  change({ name: "admin-consent-message", value: "Accept before you add a resource." });
  change({ name: "admin-consent-enabled", checked: true });
  submit("[data-admin-consent-form]");
  await settled();

  // Preview (D-507): the panel repeats the stored text, which is what the user sees.
  assert.match(host.innerHTML, /data-admin-consent-preview/);
  assert.match(host.innerHTML, /Accept before you add a resource\./);
  assert.match(host.innerHTML, /data-admin-consent-answer="add_resources"/);
  assert.match(host.innerHTML, /data-admin-consent-decision="rejected"/);
});

test("the user's own answer is recorded, and withdrawn across the types (p. 112)", async () => {
  const stub = consentMount({ enabled: { add_resources: "Accept before you add a resource." } });
  const { host, clickAttr } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
    initialTab: "consent",
  });
  await settled();
  assert.match(host.innerHTML, /Your status: Not Responded/);

  clickAttr("[data-admin-consent-answer]", {
    adminConsentAnswer: "add_resources",
    adminConsentDecision: "accepted",
  });
  await settled();

  const answer = stub.calls.find((call) => call.path === `${CONSENT_BASE}/answer`);
  assert.deepEqual(answer?.body, { consent_type: "add_resources", decision: "accepted" });
  assert.match(host.innerHTML, /You accepted this consent notice/);
  assert.match(host.innerHTML, /Your status: Accepted/);

  stub.calls.length = 0;
  clickAttr("[data-admin-action]", { adminAction: "forget-my-consent" });
  await settled();

  // p.112 withdraws "your previous agreements to consent notices", so no type is sent.
  assert.deepEqual(
    stub.calls
      .filter((call) => call.method === "POST")
      .map((call) => [call.path, call.body]),
    [[`${CONSENT_BASE}/forget`, {}]],
  );
  assert.match(host.innerHTML, /withdrawn for 1 consent notice type\(s\)/);
  assert.match(host.innerHTML, /Your status: Not Responded/);
  // The panel is read back, so what it shows is the register's answer and not the
  // click's hope: the withdrawal left the user with no current answer.
  assert.ok(stub.calls.some((call) => call.path.startsWith(`${CONSENT_BASE}/status`)));
});

test("a member answers their own notice without any administrator control", async () => {
  const stub = consentMount({ enabled: { login_page: "Accept before you log in." } });
  const { host, clickAttr, change, element } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: false,
    initialTab: "consent",
  });
  await settled();

  assert.doesNotMatch(host.innerHTML, /data-admin-action="modify-consent"/);
  // p.2 step 3 selects the type; the user's own answer follows that selection.
  change(
    element(["[data-admin-consent-type]"], {
      name: "admin-consent-type",
      dataset: { adminConsentType: "login_page" },
      checked: true,
    }),
  );
  await settled();
  assert.match(host.innerHTML, /data-admin-consent-answer="login_page"/);
  assert.doesNotMatch(host.innerHTML, /data-admin-consent-answer="add_resources"/);

  clickAttr("[data-admin-consent-answer]", {
    adminConsentAnswer: "login_page",
    adminConsentDecision: "rejected",
  });
  await settled();

  const answer = stub.calls.find((call) => call.path === `${CONSENT_BASE}/answer`);
  assert.deepEqual(answer?.body, { consent_type: "login_page", decision: "rejected" });
  assert.match(host.innerHTML, /You declined this consent notice/);
  assert.match(host.innerHTML, /Your status: Rejected/);
});

// -- Options > General tab (ch.12 printed p.5, ch.14 printed p.71) ----------

test("the General tab offers only the days and units the guide prints", () => {
  assert.deepEqual(
    [...WEEK_START_DAYS],
    [
      "sunday",
      "monday",
      "tuesday",
      "wednesday",
      "thursday",
      "friday",
      "saturday",
    ],
  );
  // p.5 types the duration "in minutes, hours, days, weeks, months, or years".
  assert.deepEqual(
    ACTIVITY_DURATION_UNITS.map((unit) => unit.value),
    ["m", "h", "d", "w", "mo", "y"],
  );
  assert.deepEqual(splitActivityDuration("5d"), { count: "5", unit: "d" });
  assert.deepEqual(splitActivityDuration("12mo"), { count: "12", unit: "mo" });
  // An unset duration still shows a unit so the next typed count keeps the choice.
  assert.deepEqual(splitActivityDuration(""), { count: "", unit: "d" });
});

test("only the minutes/hours/days the activity contract can hold become a default", () => {
  // ch. 12 printed p. 5 offers six units, but src/construction_pm/scheduling/
  // time_duration.py admits only working-day and working-hour for an activity.
  assert.deepEqual(activityDurationDefault("5d"), { count: "5", unit: "working-day" });
  assert.deepEqual(activityDurationDefault("6h"), { count: "6", unit: "working-hour" });
  assert.deepEqual(activityDurationDefault(" 7D "), { count: "7", unit: "working-day" });
  // Weeks, months and years need the Time Periods hours-per-period factors, which
  // the product has not implemented yet, so nothing is adopted for them.
  assert.equal(activityDurationDefault("2w"), null);
  assert.equal(activityDurationDefault("1mo"), null);
  assert.equal(activityDurationDefault("1y"), null);
  assert.equal(activityDurationDefault("45m"), null);
  // Unset or malformed values leave the form default alone instead of guessing.
  assert.equal(activityDurationDefault(""), null);
  assert.equal(activityDurationDefault("d"), null);
  assert.equal(activityDurationDefault("5days"), null);
});

test("the General and Options tabs parse from the row and read unset without their columns", () => {
  const stored = parsePreferences(
    preferences({
      code_separator: "/",
      week_start_day: "Saturday",
      default_activity_duration: "5D",
      invalid_document_types: ".exe, .msi",
    }),
  );
  assert.equal(stored.codeSeparator, "/");
  assert.equal(stored.weekStartDay, "saturday");
  assert.equal(stored.defaultActivityDuration, "5d");
  assert.equal(stored.invalidDocumentTypes, ".exe, .msi");

  const legacy = parsePreferences(preferences());
  assert.equal(legacy.codeSeparator, "");
  assert.equal(legacy.weekStartDay, "");
  assert.equal(legacy.defaultActivityDuration, "");
  assert.equal(legacy.invalidDocumentTypes, "");
});

test("saving preferences sends the General keys and omits them for a caller without them", async () => {
  const withGeneral = transport((call) => {
    if (call.method === "PUT") {
      assert.deepEqual(call.body, {
        currency: "USD",
        unit_of_measure: "day",
        date_display: "gregorian",
        decimal_places: 2,
        fiscal_year_start_month: 1,
        wbs_category_name: "Project Phase",
        password_policy_enabled: false,
        code_separator: "-",
        week_start_day: "sunday",
        default_activity_duration: "12mo",
        invalid_document_types: ".exe, .js",
        expected_revision: 7,
      });
      return { ok: true, data: preferences({ revision: 8 }) };
    }
    return { ok: true, data: preferences() };
  });
  const saved = await savePreferences(
    withGeneral.transport,
    context,
    {
      currency: "USD",
      unitOfMeasure: "day",
      dateDisplay: "gregorian",
      decimalPlaces: 2,
      fiscalYearStartMonth: 1,
      wbsCategoryName: "Project Phase",
      passwordPolicyEnabled: false,
      codeSeparator: "-",
      weekStartDay: "sunday",
      defaultActivityDuration: "12mo",
      invalidDocumentTypes: ".exe, .js",
    },
    7,
  );
  assert.equal(saved.ok, true);

  // A body that never mentions the General tab is what the route reads as
  // "unchanged", so the client must not invent empty values for it.
  const withoutGeneral = transport((call) => {
    if (call.method === "PUT") {
      const body = call.body as Record<string, unknown>;
      assert.equal("code_separator" in body, false);
      assert.equal("week_start_day" in body, false);
      assert.equal("default_activity_duration" in body, false);
      assert.equal("invalid_document_types" in body, false);
      return { ok: true, data: preferences({ revision: 8 }) };
    }
    return { ok: true, data: preferences() };
  });
  const legacy = await savePreferences(
    withoutGeneral.transport,
    context,
    {
      currency: "USD",
      unitOfMeasure: "day",
      dateDisplay: "gregorian",
      decimalPlaces: 2,
      fiscalYearStartMonth: 1,
      wbsCategoryName: "Project Phase",
      passwordPolicyEnabled: false,
    },
    7,
  );
  assert.equal(legacy.ok, true);
});

function generalMount(
  overrides: Record<string, unknown> = {},
  write: ApiResult<unknown> | null = null,
  onSaved?: Parameters<typeof mountWorkspaceAdministrationPage>[1]["onPreferencesSaved"],
  locale: "en" | "fa" = "en",
  /**
   * The organization's row of the same dialog (ADM-004n): canned answers for its read and its write, so a
   * leg can show a 404 from an older runtime or a refusal from the route. Absent means the row exists and
   * both verbs succeed.
   */
  app: { read?: ApiResult<unknown>; write?: ApiResult<unknown> } | null = null,
  canAdmin = true,
): {
  host: HTMLElement;
  calls: Call[];
  click: (tab: string) => void;
  fire: (type: string, target: Record<string, unknown>) => void;
  element: (selectors: string[], props?: Record<string, unknown>) => Record<string, unknown>;
  submit: (selector: string) => void;
} {
  const stub = transport((call) => {
    // Checked before the project branch because `/application-preferences` ends in `/preferences` too, and
    // the two rows are different answers of the same shape - the distinction this unit exists to hold.
    if (call.path.endsWith("/application-preferences")) {
      if (call.method === "GET" && app?.read) return app.read;
      if (call.method === "PUT") {
        if (app?.write) return app.write;
        const sent = (call.body ?? {}) as Record<string, unknown>;
        // 4 -> 5: the row's own counter moves, not the project row's (which reads 1), so a leg that
        // watched the wrong guard cannot mistake one revision for the other.
        return { ok: true, data: { ...applicationPreferences(), ...sent, revision: 5 } };
      }
      return { ok: true, data: applicationPreferences() };
    }
    if (call.path.endsWith("/preferences")) {
      if (call.method === "PUT") {
        if (write) return write;
        // The server answers with the row it stored, so a test can read the
        // saved General values back out of the rendered dialog.
        const sent = (call.body ?? {}) as Record<string, unknown>;
        return { ok: true, data: { ...preferences(overrides), ...sent, revision: 2 } };
      }
      return { ok: true, data: preferences(overrides) };
    }
    if (call.path.endsWith("/permission-matrix")) return { ok: true, data: matrix };
    if (call.path.includes("/privileges")) return { ok: true, data: cataloguePayload };
    if (call.path.includes("/security-profiles")) {
      return { ok: true, data: securityViewPayload({}) };
    }
    if (call.path.includes("/categories")) return { ok: true, data: categoryTabsFixture };
    if (call.path.includes("/dictionaries")) return { ok: true, data: dictionaryList };
    if (call.path.endsWith("/currencies")) {
      return { ok: true, data: currencyList([currencyBase(), currencyRow()]) };
    }
    if (call.path.includes("/audit")) return { ok: true, data: auditList };
    if (call.path.includes("/p6/udfs/")) return { ok: true, data: udfList };
    if (call.path.includes("/consent")) return { ok: true, data: consentNoticesDto() };
    return { ok: true, data: periodList };
  });
  const { host, click, fire, element, submit } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale,
    canAdmin,
    initialTab: "preferences",
    onPreferencesSaved: onSaved,
  });
  return { host, calls: stub.calls, click, fire, element, submit };
}

test("the Preferences tab shows the three General fields filled from the stored row", async () => {
  const mounted = generalMount({
    code_separator: "/",
    week_start_day: "saturday",
    default_activity_duration: "5d",
  });
  await settled();

  assert.match(
    mounted.host.innerHTML,
    /<input name="admin-code-separator" maxlength="1" size="3" value="\/"/,
  );
  assert.match(
    mounted.host.innerHTML,
    /<select name="admin-week-start" ><option value="">Not set<\/option>/,
  );
  assert.match(mounted.host.innerHTML, /<option value="saturday" selected>Saturday<\/option>/);
  assert.match(
    mounted.host.innerHTML,
    /<input name="admin-activity-duration" type="text" inputmode="numeric" maxlength="5" size="5" value="5"/,
  );
  assert.match(
    mounted.host.innerHTML,
    /<option value="d" selected>Day<\/option>/,
  );
  // ch.14 p.71 and ch.12 p.5 are quoted where the administrator reads them.
  assert.match(mounted.host.innerHTML, /data-admin-general-hint/);
  assert.match(mounted.host.innerHTML, /applies to all global, project, and resource calendars/);
  assert.match(
    mounted.host.innerHTML,
    /the default only for activities added after the change/,
  );
});

test("the General hint names every surface the stored week anchors", async () => {
  const mounted = generalMount({
    code_separator: "/",
    week_start_day: "saturday",
    default_activity_duration: "5d",
  });
  await settled();

  // ch. 12 printed p. 5 says the setting "applies to all global, project, and resource
  // calendars", so the notice names the week each shipped surface carries and states the
  // boundary the Note does not reach: a calendar keeps its own working-day set.
  const hint = hintOf(mounted.host.innerHTML);
  assert.match(hint, /the week the calendar window labels/);
  assert.match(hint, /the tracking bar chart, the activity profile and the Resource Explorer/);
  assert.match(hint, /working days stay its own weekday set, which rotating a label cannot change/);
});

test("the same hint reaches a Persian administrator with the same three claims", async () => {
  const mounted = generalMount(
    {
      code_separator: "/",
      week_start_day: "saturday",
      default_activity_duration: "5d",
    },
    null,
    undefined,
    "fa",
  );
  await settled();

  const hint = hintOf(mounted.host.innerHTML);
  assert.match(hint, /پنجرهٔ تقویم برچسب می‌زند/);
  assert.match(hint, /نمودار میله‌ای ردیابی، نمای فعالیت و بازه‌های دورهٔ ذخیره‌شدهٔ کاوشگر منبع/);
  assert.match(hint, /چرخاندن یک برچسب آن را تغییر نمی‌دهد/);
  // A Persian tab that fell back to the English string would pass the length check
  // above, so the English claim has to be absent from the rendered notice.
  assert.doesNotMatch(hint, /the week the calendar window labels/);
});

function hintOf(html: string): string {
  return html.match(/data-admin-general-hint[^>]*>([^<]*)</)?.[1] ?? "";
}

/** The note under the Earned Value tab, read the way the dialog shows it. */
function evHintOf(html: string): string {
  return html.match(/data-admin-earned-value-hint[^>]*>([^<]*)</)?.[1] ?? "";
}

/** A row that has been written: all three sections answered, in the server's own keys. */
function evBody(overrides: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    performance_technique: "WBS_MILESTONE",
    etc_technique: "USER_PF",
    performance_factor: "1.25",
    calculation_mode: "PLANNED_VALUES_CURRENT_DATES",
    ...overrides,
  };
}

test("the General fields compose one duration and save with the row", async () => {
  const mounted = generalMount({
    code_separator: "/",
    week_start_day: "saturday",
    default_activity_duration: "5d",
  });
  await settled();

  // p.5 step 2 types a single character, so an overtyped value is cut to one.
  mounted.fire(
    "input",
    mounted.element([], { name: "admin-code-separator", value: "--" }),
  );
  // p.5 step 3 types the count beside the unit the select holds.
  mounted.fire(
    "input",
    mounted.element([], { name: "admin-activity-duration", value: "12" }),
  );
  mounted.fire(
    "change",
    mounted.element([], { name: "admin-activity-duration-unit", value: "mo" }),
  );
  mounted.fire(
    "change",
    mounted.element([], { name: "admin-week-start", value: "sunday" }),
  );
  await settled();

  mounted.submit("[data-admin-preferences-form]");
  await settled();

  const put = mounted.calls.find((call) => call.method === "PUT");
  assert.equal(put?.path, `${BASE}/preferences`);
  assert.deepEqual(
    {
      code_separator: (put?.body as Record<string, unknown>).code_separator,
      week_start_day: (put?.body as Record<string, unknown>).week_start_day,
      default_activity_duration: (
        put?.body as Record<string, unknown>
      ).default_activity_duration,
      expected_revision: (put?.body as Record<string, unknown>).expected_revision,
    },
    {
      code_separator: "-",
      week_start_day: "sunday",
      default_activity_duration: "12mo",
      expected_revision: 1,
    },
  );
  assert.match(mounted.host.innerHTML, /Preferences saved\./);
  // The saved row comes back into the same controls, so the dialog shows what
  // the server kept rather than what was typed.
  assert.match(mounted.host.innerHTML, /value="-"/);
  assert.match(mounted.host.innerHTML, /<option value="sunday" selected>Sunday<\/option>/);
  assert.match(
    mounted.host.innerHTML,
    /<input name="admin-activity-duration" type="text" inputmode="numeric" maxlength="5" size="5" value="12"/,
  );
  assert.match(mounted.host.innerHTML, /<option value="mo" selected>Month<\/option>/);
});

test("a refused General save says which rule the value broke", async () => {
  const mounted = generalMount({}, httpError("INVALID_ADMIN_ACTIVITY_DURATION"));
  await settled();

  mounted.fire(
    "input",
    mounted.element([], { name: "admin-activity-duration", value: "3" }),
  );
  mounted.submit("[data-admin-preferences-form]");
  await settled();

  assert.match(
    mounted.host.innerHTML,
    /Preferences were not saved \(INVALID_ADMIN_ACTIVITY_DURATION\)/,
  );
  // The dialog keeps the typed value so the administrator can correct it.
  assert.match(mounted.host.innerHTML, /name="admin-activity-duration"[^>]*value="3"/);
});

test("the shell learns about a saved General tab and nothing about a refused one", async () => {
  // ch. 12 printed p. 5 makes the stored values the starting point for the rest of
  // the workspace, so the only writer of the row has to say when it changed.
  const saved: Array<{ weekStartDay: string; defaultActivityDuration: string }> = [];
  const mounted = generalMount(
    { code_separator: "/", week_start_day: "saturday", default_activity_duration: "5d" },
    null,
    (preferences) =>
      saved.push({
        weekStartDay: preferences.weekStartDay,
        defaultActivityDuration: preferences.defaultActivityDuration,
      }),
  );
  await settled();

  mounted.fire(
    "change",
    mounted.element([], { name: "admin-week-start", value: "sunday" }),
  );
  mounted.fire(
    "input",
    mounted.element([], { name: "admin-activity-duration", value: "3" }),
  );
  mounted.submit("[data-admin-preferences-form]");
  await settled();

  assert.deepEqual(saved, [{ weekStartDay: "sunday", defaultActivityDuration: "3d" }]);

  // A save the server refused changed nothing, so the shell keeps its old copy.
  const refused: Array<{ weekStartDay: string }> = [];
  const failing = generalMount({}, httpError("INVALID_ADMIN_ACTIVITY_DURATION"), (prefs) =>
    refused.push({ weekStartDay: prefs.weekStartDay }),
  );
  await settled();
  failing.fire(
    "input",
    failing.element([], { name: "admin-activity-duration", value: "3" }),
  );
  failing.submit("[data-admin-preferences-form]");
  await settled();
  assert.equal(failing.calls.filter((call) => call.method === "PUT").length, 1);
  assert.deepEqual(refused, []);
});

test("the Options field prints the recommendation without pre-filling it", async () => {
  // ch. 12 printed p. 3 recommends the seven types as what "should be entered in this
  // field"; no printed page makes them the stored value, so an unset tab shows them as
  // the recommendation and blocks nothing (D-601, D-606).
  const mounted = generalMount({});
  await settled();

  assert.match(
    mounted.host.innerHTML,
    /<input name="admin-invalid-document-types" size="28" placeholder="\.exe, \.com, \.bat, \.cmd, \.vbs, \.js, \.msi" value=""/,
  );
  assert.match(mounted.host.innerHTML, /data-admin-document-types-hint/);
  assert.match(
    mounted.host.innerHTML,
    /no file type is listed, so the Options tab blocks no upload/,
  );
  assert.match(mounted.host.innerHTML, /it is not a replacement for virus checking/);
});

test("a stored list comes back into the field and names itself in the note", async () => {
  const mounted = generalMount({ invalid_document_types: ".csv, .txt" });
  await settled();

  assert.match(
    mounted.host.innerHTML,
    /name="admin-invalid-document-types"[^>]*value="\.csv, \.txt"/,
  );
  // The note states the effect the route has: an upload of a listed type is refused.
  assert.match(mounted.host.innerHTML, /uploads of \.csv, \.txt are refused \(p\. 3, p\. 108\)/);
});

test("the recommended button types the list and the save sends it", async () => {
  const mounted = generalMount({});
  await settled();

  mounted.fire(
    "click",
    mounted.element(["[data-admin-action]"], {
      dataset: { adminAction: "use-recommended-types" },
    }),
  );
  await settled();
  assert.match(
    mounted.host.innerHTML,
    /name="admin-invalid-document-types"[^>]*value="\.exe, \.com, \.bat, \.cmd, \.vbs, \.js, \.msi"/,
  );
  // Accepting the recommendation is still a keystroke, not a write.
  assert.equal(mounted.calls.filter((call) => call.method === "PUT").length, 0);
  assert.match(
    mounted.host.innerHTML,
    /uploads of \.exe, \.com, \.bat, \.cmd, \.vbs, \.js, \.msi are refused/,
  );

  mounted.submit("[data-admin-preferences-form]");
  await settled();
  const put = mounted.calls.find((call) => call.method === "PUT");
  assert.equal(
    (put?.body as Record<string, unknown>).invalid_document_types,
    ".exe, .com, .bat, .cmd, .vbs, .js, .msi",
  );
});

test("typing a type into the list does not write the row", async () => {
  const mounted = generalMount({ invalid_document_types: ".csv" });
  await settled();

  mounted.fire(
    "input",
    mounted.element([], { name: "admin-invalid-document-types", value: ".csv, .bak" }),
  );
  await settled();
  assert.equal(mounted.calls.filter((call) => call.method === "PUT").length, 0);

  mounted.submit("[data-admin-preferences-form]");
  await settled();
  const put = mounted.calls.find((call) => call.method === "PUT");
  assert.equal((put?.body as Record<string, unknown>).invalid_document_types, ".csv, .bak");
});

test("the summarization section reads the marks on the row, else the printed default", () => {
  // ch. 14 printed p. 108 prints the starting state of the four controls, so a row that
  // predates migration step 56 reads as that state rather than as an unreadable dialog.
  assert.deepEqual(parseSummarizePeriods(undefined), {
    byCalendar: true,
    byFinancialPeriod: false,
    wbsInterval: "month",
    resourceInterval: "month",
  });
  assert.deepEqual(parseSummarizePeriods({}), SUMMARIZE_PERIODS_DEFAULT);
  assert.equal(
    parsePreferences(preferences()).summarizePeriods.byCalendar,
    SUMMARIZE_PERIODS_DEFAULT.byCalendar,
  );
  // Stored values arrive in the server's own keys and casing.
  assert.deepEqual(
    parseSummarizePeriods({
      by_calendar: false,
      by_financial_period: true,
      wbs_interval: " Week ",
      resource_interval: "DAY",
    }),
    {
      byCalendar: false,
      byFinancialPeriod: true,
      wbsInterval: "week",
      resourceInterval: "day",
    },
  );
  // A mark that is not a mark, and a width that is not a width, fall back: the two boxes
  // are checkboxes and the printed four intervals are the only widths the page names.
  assert.deepEqual(
    parseSummarizePeriods({
      by_calendar: "false",
      by_financial_period: 1,
      wbs_interval: "  ",
      resource_interval: null,
    }),
    SUMMARIZE_PERIODS_DEFAULT,
  );
  // A deployment that stored something else keeps it rather than silently rewriting it.
  assert.equal(parseSummarizePeriods({ wbs_interval: "fortnight" }).wbsInterval, "fortnight");
});

test("the save sends the section it was given and no section it was not", async () => {
  // The route merges field by field, so an input that never opened the Options tab must
  // not send the key at all; sending it is what makes the four controls a write.
  const untouched = transport((call) => {
    assert.deepEqual(call.body, {
      currency: "EUR",
      unit_of_measure: "hour",
      date_display: "jalali",
      decimal_places: 3,
      fiscal_year_start_month: 4,
      wbs_category_name: "Project Phase",
      password_policy_enabled: false,
      expected_revision: 4,
    });
    return { ok: true, data: preferences({ currency: "EUR", revision: 5 }) };
  });
  const plain = await savePreferences(
    untouched.transport,
    context,
    {
      currency: "EUR",
      unitOfMeasure: "hour",
      dateDisplay: "jalali",
      decimalPlaces: 3,
      fiscalYearStartMonth: 4,
      wbsCategoryName: "Project Phase",
      passwordPolicyEnabled: false,
    },
    4,
  );
  assert.equal(plain.ok, true);

  const stated = transport((call) => {
    assert.deepEqual((call.body as Record<string, unknown>).summarize_periods, {
      by_calendar: false,
      by_financial_period: true,
      wbs_interval: "week",
      resource_interval: "day",
    });
    return {
      ok: true,
      data: preferences({
        currency: "EUR",
        revision: 5,
        summarize_periods: {
          by_calendar: false,
          by_financial_period: true,
          wbs_interval: "week",
          resource_interval: "day",
        },
      }),
    };
  });
  const withSection = await savePreferences(
    stated.transport,
    context,
    {
      currency: "EUR",
      unitOfMeasure: "hour",
      dateDisplay: "jalali",
      decimalPlaces: 3,
      fiscalYearStartMonth: 4,
      wbsCategoryName: "Project Phase",
      passwordPolicyEnabled: false,
      summarizePeriods: {
        byCalendar: false,
        byFinancialPeriod: true,
        wbsInterval: "week",
        resourceInterval: "day",
      },
    },
    4,
  );
  assert.equal(withSection.ok, true);
  assert.equal(stated.calls.length, 1);
});

test("the Options tab paints the stored marks and the run they describe", async () => {
  // ch. 11 printed p. 9 names the two interval fields; the note under the tab has to say
  // which widths the next Tools, Summarize run will store, from the row, not from defaults.
  const mounted = generalMount({
    summarize_periods: {
      by_calendar: true,
      by_financial_period: false,
      wbs_interval: "week",
      resource_interval: "day",
    },
  });
  await settled();

  assert.match(mounted.host.innerHTML, /data-admin-summarize-section/);
  assert.match(
    mounted.host.innerHTML,
    /<input type="checkbox" name="admin-summarize-by-calendar" data-admin-summarize-by-calendar checked/,
  );
  assert.ok(
    !/<input type="checkbox" name="admin-summarize-by-financial"[^>]*checked/.test(
      mounted.host.innerHTML,
    ),
    mounted.host.innerHTML,
  );
  assert.match(
    mounted.host.innerHTML,
    /name="admin-summarize-wbs-interval"[^>]*>[\s\S]*?<option value="week" selected>/,
  );
  assert.match(
    mounted.host.innerHTML,
    /name="admin-summarize-resource-interval"[^>]*>[\s\S]*?<option value="day" selected>/,
  );
  assert.match(
    mounted.host.innerHTML,
    /two widths — WBS Level week, Resource\/Role Assignment Level day \(ch\. 11 p\. 9\)/,
  );
  // ch. 11 printed p. 10: the spreads survive a cleared box, so the tab says so here
  // rather than implying the next run tidies them up.
  assert.match(mounted.host.innerHTML, /leaves these spreads standing; they must be removed manually/);
});

test("the two marked boxes print the printed warning about the job", async () => {
  const mounted = generalMount({
    summarize_periods: {
      by_calendar: true,
      by_financial_period: true,
      wbs_interval: "month",
      resource_interval: "month",
    },
  });
  await settled();
  assert.match(
    mounted.host.innerHTML,
    /&quot;the runtime of summarizer jobs will increase&quot;/,
  );

  // With only the financial box marked the page's third note applies: the option stays
  // selectable and the dictionary decides, so the tab says that instead (p. 10, p. 108).
  const onlyFinancial = generalMount({
    summarize_periods: {
      by_calendar: false,
      by_financial_period: true,
      wbs_interval: "month",
      resource_interval: "month",
    },
  });
  await settled();
  assert.match(
    onlyFinancial.host.innerHTML,
    /data is not summarized by financial period \(ch\. 11 p\. 10\)/,
  );
  assert.match(
    onlyFinancial.host.innerHTML,
    /the periods of the Financial Periods dictionary \(ch\. 14 p\. 108\)/,
  );
});

test("clearing a box restates the run at once and writes nothing until Save", async () => {
  const mounted = generalMount({});
  await settled();
  assert.match(mounted.host.innerHTML, /By calendar stores summarized activity data/);

  mounted.fire(
    "change",
    mounted.element([], {
      name: "admin-summarize-by-calendar",
      type: "checkbox",
      checked: false,
    }),
  );
  await settled();
  assert.match(
    mounted.host.innerHTML,
    /Neither box is marked, so a summarize run stores no resource spreads at all/,
  );
  assert.equal(mounted.calls.filter((call) => call.method === "PUT").length, 0);

  mounted.submit("[data-admin-preferences-form]");
  await settled();
  const put = mounted.calls.find((call) => call.method === "PUT");
  assert.deepEqual((put?.body as Record<string, unknown>).summarize_periods, {
    by_calendar: false,
    by_financial_period: false,
    wbs_interval: "month",
    resource_interval: "month",
  });
});

test("choosing both widths on the tab reaches the summarizer's own row", async () => {
  const mounted = generalMount({});
  await settled();

  mounted.fire(
    "change",
    mounted.element([], {
      name: "admin-summarize-resource-interval",
      type: "select-one",
      value: "week",
    }),
  );
  await settled();
  mounted.fire(
    "change",
    mounted.element([], {
      name: "admin-summarize-by-financial",
      type: "checkbox",
      checked: true,
    }),
  );
  await settled();
  assert.match(
    mounted.host.innerHTML,
    /Resource\/Role Assignment Level week/,
  );
  assert.match(mounted.host.innerHTML, /one run stores the spreads twice over/);

  mounted.submit("[data-admin-preferences-form]");
  await settled();
  const put = mounted.calls.find((call) => call.method === "PUT");
  assert.deepEqual((put?.body as Record<string, unknown>).summarize_periods, {
    by_calendar: true,
    by_financial_period: true,
    wbs_interval: "month",
    resource_interval: "week",
  });
});

test("a width outside the printed four is offered and left standing", async () => {
  // Same rule the General tab's starting day of week follows: the dialog shows what the
  // row holds, so saving this tab cannot quietly rename a stored value.
  const mounted = generalMount({
    summarize_periods: {
      by_calendar: true,
      by_financial_period: false,
      wbs_interval: "fortnight",
      resource_interval: "month",
    },
  });
  await settled();
  assert.match(
    mounted.host.innerHTML,
    /name="admin-summarize-wbs-interval"[^>]*>[\s\S]*?<option value="fortnight" selected>/,
  );
  assert.match(mounted.host.innerHTML, /WBS Level fortnight/);

  mounted.submit("[data-admin-preferences-form]");
  await settled();
  const put = mounted.calls.find((call) => call.method === "PUT");
  assert.equal(
    ((put?.body as Record<string, unknown>).summarize_periods as Record<string, unknown>)
      .wbs_interval,
    "fortnight",
  );
});

test("the Earned Value tab reads the three answers, else what CUBI measured with", () => {
  // ch. 14 printed p. 57 prints no starting choice for any of the three sections, unlike the
  // summarization section beside it. An absent cell is therefore read as the values CUBI
  // measured with before the tab existed, which is also what the server stores for a tab
  // nobody opened - not as a blank dialog that changes the next measurement.
  assert.deepEqual(parseEarnedValueDefaults(undefined), EARNED_VALUE_DEFAULT);
  assert.deepEqual(parseEarnedValueDefaults({}), EARNED_VALUE_DEFAULT);
  assert.deepEqual(parseEarnedValueDefaults("earned value"), EARNED_VALUE_DEFAULT);
  assert.equal(
    parsePreferences(preferences()).earnedValue.calculationMode,
    EARNED_VALUE_DEFAULT.calculationMode,
  );

  // A written row arrives in the server's own keys, with the factor as the text Decimal prints.
  assert.deepEqual(parseEarnedValueDefaults(evBody()), {
    performanceTechnique: "WBS_MILESTONE",
    etcTechnique: "USER_PF",
    performanceFactor: "1.25",
    calculationMode: "PLANNED_VALUES_CURRENT_DATES",
  });
  assert.deepEqual(
    parsePreferences(preferences({ earned_value: evBody() })).earnedValue,
    {
      performanceTechnique: "WBS_MILESTONE",
      etcTechnique: "USER_PF",
      performanceFactor: "1.25",
      calculationMode: "PLANNED_VALUES_CURRENT_DATES",
    },
  );

  // Trimming and casing follow the intervals' tolerant read; a number is the field's text, and
  // a null is the cleared field rather than a zero factor.
  assert.equal(parseEarnedValueDefaults({ etc_technique: " user_pf " }).etcTechnique, "USER_PF");
  assert.equal(parseEarnedValueDefaults({ performance_factor: 2 }).performanceFactor, "2");
  assert.equal(parseEarnedValueDefaults({ performance_factor: null }).performanceFactor, "");
  // A value that is not a value falls back; a value the page does not print stays standing,
  // because silently rewriting an administrator's row is the one thing this read may not do.
  assert.equal(
    parseEarnedValueDefaults({ calculation_mode: 7 }).calculationMode,
    EARNED_VALUE_DEFAULT.calculationMode,
  );
  assert.equal(
    parseEarnedValueDefaults({ performance_technique: "RESOURCE_CURVE" }).performanceTechnique,
    "RESOURCE_CURVE",
  );
  // The three vocabularies are the printed fifteen choices, and no more.
  assert.equal(EV_PERFORMANCE_TECHNIQUES.length, 5);
  assert.equal(EV_ETC_TECHNIQUES.length, 5);
  assert.equal(EV_CALCULATION_MODES.length, 3);
});

test("the save sends the earned value group whole, and only when the caller opened the tab", async () => {
  // The route merges field by field, so a caller that never showed the tab leaves the key out;
  // sending it is what makes the three controls a write.
  const untouched = transport((call) => {
    assert.equal((call.body as Record<string, unknown>).earned_value, undefined);
    return { ok: true, data: preferences({ currency: "EUR", revision: 5 }) };
  });
  const plain = await savePreferences(
    untouched.transport,
    context,
    {
      currency: "EUR",
      unitOfMeasure: "day",
      dateDisplay: "gregorian",
      decimalPlaces: 2,
      fiscalYearStartMonth: 1,
      wbsCategoryName: "Project Phase",
      passwordPolicyEnabled: false,
    },
    4,
  );
  assert.equal(plain.ok, true);
  assert.equal(untouched.calls.length, 1);

  const stated = transport((call) => {
    assert.deepEqual((call.body as Record<string, unknown>).earned_value, {
      performance_technique: "FIFTY_FIFTY",
      etc_technique: "PF_CPI",
      // A blank box is the field p. 57 leaves untyped, not a string the route must strip.
      performance_factor: null,
      calculation_mode: "BASELINE_AT_COMPLETION_CURRENT_DATES",
    });
    return { ok: true, data: preferences({ revision: 5 }) };
  });
  const withTab = await savePreferences(
    stated.transport,
    context,
    {
      currency: "EUR",
      unitOfMeasure: "day",
      dateDisplay: "gregorian",
      decimalPlaces: 2,
      fiscalYearStartMonth: 1,
      wbsCategoryName: "Project Phase",
      passwordPolicyEnabled: false,
      earnedValue: {
        performanceTechnique: "FIFTY_FIFTY",
        etcTechnique: "PF_CPI",
        performanceFactor: "  ",
        calculationMode: "BASELINE_AT_COMPLETION_CURRENT_DATES",
      },
    },
    4,
  );
  assert.equal(withTab.ok, true);
  assert.equal(stated.calls.length, 1);
});

test("the tab paints p. 57's choices and the answers the row holds", async () => {
  const mounted = generalMount({ earned_value: evBody() });
  await settled();

  assert.match(mounted.host.innerHTML, /data-admin-earned-value-section/);
  // The five methods the page prints under the first heading, then the five under the second,
  // then the three answers to the calculation question - all offered, none paraphrased.
  for (const printed of [
    "Activity % Complete",
    "Use WBS Milestones",
    "0/100 % Complete",
    "50/50% Complete",
    "Custom% Complete",
    "ETC = remaining cost for activity",
    "PF = 1/Cost Performance Index",
    "PF = 1/ (Cost Performance Index * Schedule Performance Index)",
    "Budgeted or planned values with planned dates",
    "Budgeted or planned values with current dates",
  ]) {
    assert.ok(mounted.host.innerHTML.includes(printed), `missing printed choice: ${printed}`);
  }
  assert.match(
    mounted.host.innerHTML,
    /name="admin-ev-performance-technique"[^>]*>[\s\S]*?<option value="WBS_MILESTONE" selected>/,
  );
  assert.match(
    mounted.host.innerHTML,
    /name="admin-ev-etc-technique"[^>]*>[\s\S]*?<option value="USER_PF" selected>/,
  );
  assert.match(
    mounted.host.innerHTML,
    /name="admin-ev-calculation-mode"[^>]*>[\s\S]*?<option value="PLANNED_VALUES_CURRENT_DATES" selected>/,
  );
  assert.match(
    mounted.host.innerHTML,
    /<input name="admin-ev-performance-factor"[^>]*value="1\.25"/,
  );
  // The section headings are the printed ones, and the note quotes the page the tab comes from.
  assert.match(
    mounted.host.innerHTML,
    /Technique for computing performance percent complete/,
  );
  assert.match(mounted.host.innerHTML, /When calculating earned value from a baseline use/);
  assert.match(evHintOf(mounted.host.innerHTML), /\(ch\. 14 p\. 57, G57530-01 p\. 5\)/);
});

test("PF = with no factor says the write will be refused, and typing one fixes it", async () => {
  const mounted = generalMount({});
  await settled();
  assert.doesNotMatch(evHintOf(mounted.host.innerHTML), /saving this tab is refused/);

  mounted.fire(
    "change",
    mounted.element([], { name: "admin-ev-etc-technique", value: "USER_PF" }),
  );
  await settled();
  // p. 57: "If you choose this option, type a factor in the PF field." The panel says so before
  // the administrator spends a click on Save, and writes nothing in the meantime.
  assert.match(evHintOf(mounted.host.innerHTML), /PF = is chosen with no factor typed/);
  assert.match(evHintOf(mounted.host.innerHTML), /so saving this tab is refused/);
  assert.equal(mounted.calls.filter((call) => call.method === "PUT").length, 0);

  mounted.fire(
    "input",
    mounted.element([], { name: "admin-ev-performance-factor", value: "1.25" }),
  );
  mounted.submit("[data-admin-preferences-form]");
  await settled();
  const put = mounted.calls.find((call) => call.method === "PUT");
  assert.deepEqual((put?.body as Record<string, unknown>).earned_value, {
    performance_technique: "ACTIVITY_PERCENT_COMPLETE",
    etc_technique: "USER_PF",
    performance_factor: "1.25",
    calculation_mode: "PLANNED_VALUES_PLANNED_DATES",
  });
  assert.doesNotMatch(evHintOf(mounted.host.innerHTML), /saving this tab is refused/);
});

test("switching away from PF = clears the factor the row would refuse", async () => {
  const mounted = generalMount({ earned_value: evBody() });
  await settled();
  assert.match(
    mounted.host.innerHTML,
    /<input name="admin-ev-performance-factor"[^>]*value="1\.25"/,
  );

  mounted.fire(
    "change",
    mounted.element([], { name: "admin-ev-etc-technique", value: "PF_CPI" }),
  );
  await settled();
  // The field belongs to one method alone, so carrying a typed factor under another would be a
  // write the route refuses; the box empties with the choice instead.
  assert.match(
    mounted.host.innerHTML,
    /<input name="admin-ev-performance-factor"[^>]*value=""/,
  );
  assert.doesNotMatch(evHintOf(mounted.host.innerHTML), /saving this tab is refused/);

  mounted.submit("[data-admin-preferences-form]");
  await settled();
  const put = mounted.calls.find((call) => call.method === "PUT");
  assert.deepEqual((put?.body as Record<string, unknown>).earned_value, {
    performance_technique: "WBS_MILESTONE",
    etc_technique: "PF_CPI",
    performance_factor: null,
    calculation_mode: "PLANNED_VALUES_CURRENT_DATES",
  });
});

test("the third section says which window the next measurement spreads planned value on", async () => {
  // G57530-01 printed p. 5: "The current dates options use the Start/Finish dates for an
  // activity or resource assignment." The note states that difference rather than leaving the
  // administrator to guess which of the three answers changes a number.
  const atCompletion = generalMount({
    earned_value: evBody({ calculation_mode: "BASELINE_AT_COMPLETION_CURRENT_DATES" }),
  });
  await settled();
  assert.match(atCompletion.host.innerHTML, /The baseline&#39;s At Completion values and current dates/);
  assert.match(evHintOf(atCompletion.host.innerHTML), /spread across its own current dates/);
  assert.match(evHintOf(atCompletion.host.innerHTML), /is not read as the planned series here/);
  assert.match(
    evHintOf(atCompletion.host.innerHTML),
    /still measured on its baseline window \(p\. 57\)/,
  );

  const planned = generalMount({});
  await settled();
  assert.match(evHintOf(planned.host.innerHTML), /keeps the row&#39;s own buckets or curve/);
});

test("a choice outside the printed vocabulary stays selectable and standing", async () => {
  // Same rule the summarization widths follow: the dialog shows what the row holds, so saving
  // this tab cannot quietly rename a value the printed page does not offer.
  const mounted = generalMount({
    earned_value: evBody({ performance_technique: "RESOURCE_CURVE" }),
  });
  await settled();
  assert.match(
    mounted.host.innerHTML,
    /name="admin-ev-performance-technique"[^>]*>[\s\S]*?<option value="RESOURCE_CURVE" selected>/,
  );

  mounted.submit("[data-admin-preferences-form]");
  await settled();
  const put = mounted.calls.find((call) => call.method === "PUT");
  const sent = (put?.body as Record<string, unknown>).earned_value as Record<string, unknown>;
  assert.equal(sent.performance_technique, "RESOURCE_CURVE");
});

test("the tab reaches a Persian administrator with the printed wording", async () => {
  const mounted = generalMount({ earned_value: evBody() }, null, undefined, "fa");
  await settled();
  assert.match(mounted.host.innerHTML, /تکنیک محاسبهٔ درصد تکمیل عملکرد/);
  assert.match(mounted.host.innerHTML, /انتخاب سنگ‌های Milestone|استفاده از سنگ‌های Milestone در WBS/);
  assert.match(evHintOf(mounted.host.innerHTML), /ص ۵۷/);
  // English-only strings would mean the tab paraphrased the guide for half the administrators.
  assert.doesNotMatch(evHintOf(mounted.host.innerHTML), /planned value keeps the row/);
});

test("the field splits the list the way the server stores it", () => {
  assert.deepEqual(splitInvalidDocumentTypes(".EXE, .js"), [".exe", ".js"]);
  assert.deepEqual(splitInvalidDocumentTypes(" , ,, "), []);
  assert.deepEqual(splitInvalidDocumentTypes(""), []);
  assert.deepEqual(
    splitInvalidDocumentTypes(RECOMMENDED_INVALID_DOCUMENT_TYPES.join(", ")),
    [...RECOMMENDED_INVALID_DOCUMENT_TYPES],
  );
});

test("a viewer reads the General tab but cannot edit it", async () => {
  const stub = transport((call) => {
    if (call.path.endsWith("/preferences")) {
      return {
        ok: true,
        data: preferences({
          code_separator: ":",
          week_start_day: "tuesday",
          default_activity_duration: "8h",
        }),
      };
    }
    if (call.path.endsWith("/permission-matrix")) return { ok: true, data: matrix };
    if (call.path.includes("/privileges")) return { ok: true, data: cataloguePayload };
    if (call.path.includes("/security-profiles")) {
      return { ok: true, data: securityViewPayload({}) };
    }
    if (call.path.includes("/categories")) return { ok: true, data: categoryTabsFixture };
    if (call.path.includes("/dictionaries")) return { ok: true, data: dictionaryList };
    if (call.path.endsWith("/currencies")) {
      return { ok: true, data: currencyList([currencyBase(), currencyRow()]) };
    }
    if (call.path.includes("/audit")) return { ok: true, data: auditList };
    if (call.path.includes("/p6/udfs/")) return { ok: true, data: udfList };
    if (call.path.includes("/consent")) return { ok: true, data: consentNoticesDto() };
    return { ok: true, data: periodList };
  });
  const { host } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: false,
    initialTab: "preferences",
  });
  await settled();

  // ch.12 printed p.3: all users can view the preferences.
  assert.match(host.innerHTML, /value=":"/);
  assert.match(host.innerHTML, /<option value="tuesday" selected>Tuesday<\/option>/);
  assert.match(host.innerHTML, /<option value="h" selected>Hour<\/option>/);
  // …and only the security privilege edits them.
  assert.doesNotMatch(host.innerHTML, /Save preferences/);
  assert.match(host.innerHTML, /<select name="admin-week-start" disabled>/);
  assert.match(
    host.innerHTML,
    /<input name="admin-code-separator" maxlength="1" size="3" value=":" disabled>/,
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

// ---------------------------------------------------------------- ADM-005 leg 2
//
// The Exception Site List tab of Admin Preferences. Help G57535-02 ch. 12 printed p. 4 and
// ch. 14 printed p. 62 give this window one list, one checkbox per row, Add, Delete, and
// double-click to edit a row; the tests below hold the client to exactly that. The printed
// matching rule is not re-proved here - it lives in construction_pm.exception_sites and is
// verified against the served routes in tests/test_adm005_exception_sites_v26.py, so a
// second copy of it in this file would be a rule that can drift from the product.

const SITES_BASE = `${BASE}/preferences/exception-sites`;
const SITE_SCHEMES = ["https://", "http://", "ftps://", "ftp://", "mailto:", "telnet:"];

/** The Administration mount, with a site register that shares the preferences revision. */
function sitesMount(
  options: {
    rows?: Array<Record<string, unknown>>;
    /** A canned answer for the whole-list write, used to prove a refusal is shown. */
    write?: ApiResult<unknown>;
    /** A canned answer for the launchability read. */
    decisions?: ApiResult<unknown>;
    /** A canned answer for the preferences body, used to move the shared revision. */
    preferencesWrite?: ApiResult<unknown>;
    /** Answers the tab's own routes the way a runtime that predates them does. */
    routesMissing?: boolean;
  } = {},
): {
  transport: ApiTransport;
  calls: Call[];
  /** The rows the fake store holds right now, so a test can see what survived a write. */
  stored: () => Array<Record<string, unknown>>;
  /** The revision the fake store guards on, which is the preferences row's own. */
  revision: () => number;
} {
  const base = mountTransport();
  const calls: Call[] = [];
  let rows = (
    options.rows ?? [
      { template: "https://www.magnacorp.com/document", is_launchable: true },
      { template: "https://apps.magnacorp.com/development", is_launchable: false },
    ]
  ).map((row) => ({ ...row }));
  // Both tabs of the dialog write the one preferences row, so the fake keeps one counter
  // for the pair: the printed tab cannot have two guards that disagree.
  let revision = 1;
  const payload = (): Record<string, unknown> => ({
    contract_version: ADMIN_API_VERSION,
    sites: rows.map((row) => ({ ...row })),
    site_schemes: [...SITE_SCHEMES],
    revision,
  });
  const baseTransport = base.transport as unknown as Record<
    string,
    (path: string, body?: unknown, ctx?: ProjectContext, key?: string) => Promise<ApiResult<unknown>>
  >;
  const send = (method: string) =>
    async (path: string, body?: unknown, ctx?: ProjectContext, idempotencyKey?: string) => {
      calls.push({ method: method.toUpperCase(), path, body, idempotencyKey });
      if (path === `${BASE}/preferences` && method === "put") {
        if (options.preferencesWrite) return options.preferencesWrite;
        revision += 1;
        return { ok: true, data: preferences({ revision }) };
      }
      if (!path.startsWith(SITES_BASE)) {
        return baseTransport[method](path, body, ctx, idempotencyKey);
      }
      if (options.routesMissing) return httpError("HTTP_404");
      if (path === `${SITES_BASE}/launchable`) {
        if (options.decisions) return options.decisions;
        // An echo, not a rule: the batch answer is shaped like the server's and every
        // verdict is false, so no test here can mistake the stub for the printed matching.
        const sent = (body ?? {}) as Record<string, unknown>;
        const urls = Array.isArray(sent.urls) ? (sent.urls as unknown[]).map(String) : [];
        return {
          ok: true,
          data: {
            contract_version: ADMIN_API_VERSION,
            decisions: urls.map((url) => ({
              url,
              launchable: false,
              decided_by: null,
              override_of: null,
            })),
          },
        };
      }
      if (method === "put") {
        if (options.write) return options.write;
        const sent = (body ?? {}) as Record<string, unknown>;
        if (Number(sent.expected_revision) !== revision) {
          return httpError("ADMIN_PREFERENCES_REVISION_CONFLICT");
        }
        const sites = Array.isArray(sent.sites)
          ? (sent.sites as Record<string, unknown>[])
          : [];
        rows = sites.map((row) => ({
          template: String(row.template ?? ""),
          is_launchable: row.is_launchable === true,
        }));
        revision += 1;
        return { ok: true, data: payload() };
      }
      return { ok: true, data: payload() };
    };
  return {
    calls,
    stored: () => rows.map((row) => ({ ...row })),
    revision: () => revision,
    transport: {
      get: send("get"),
      post: send("post"),
      patch: send("patch"),
      put: send("put"),
      delete: send("delete"),
    } as unknown as ApiTransport,
  };
}

const siteDto = (
  rows: Array<Record<string, unknown>>,
  overrides: Record<string, unknown> = {},
): Record<string, unknown> => ({
  contract_version: ADMIN_API_VERSION,
  sites: rows,
  site_schemes: [...SITE_SCHEMES],
  revision: 4,
  ...overrides,
});

const siteRowsShown = (html: string): number[] =>
  [...html.matchAll(/data-admin-site-row="(\d+)"/g)].map((match) => Number(match[1]));

test("the site list parser pins the tab's served contract and fails closed", () => {
  const parsed = parseExceptionSiteList(
    siteDto([
      { template: "https://www.magnacorp.com/document", is_launchable: true },
      { template: "https://*.magnacorp.com", is_launchable: false },
    ]),
  );
  assert.deepEqual(parsed.sites, [
    { template: "https://www.magnacorp.com/document", isLaunchable: true },
    { template: "https://*.magnacorp.com", isLaunchable: false },
  ]);
  assert.deepEqual(parsed.schemes, SITE_SCHEMES);
  assert.equal(parsed.revision, 4);

  // The stored template keeps the %20 the printed page requires in place of a space.
  const encoded = parseExceptionSiteList(
    siteDto([{ template: "https://www.magnacorp.com/a%20b", is_launchable: true }]),
  );
  assert.equal(encoded.sites[0]?.template, "https://www.magnacorp.com/a%20b");

  // A row that is not marked is listed, which the parser must not turn into a verdict.
  const unmarked = parseExceptionSiteList(
    siteDto([{ template: "https://www.magnacorp.com/document", is_launchable: false }]),
  );
  assert.equal(unmarked.sites[0]?.isLaunchable, false);

  // A runtime that serves no scheme list still yields its rows.
  const noSchemes = parseExceptionSiteList(
    siteDto([{ template: "https://x.test", is_launchable: true }], {
      site_schemes: undefined,
    }),
  );
  assert.deepEqual(noSchemes.schemes, []);

  // An empty list is a state, not a failure: the tab then launches nothing.
  assert.deepEqual(parseExceptionSiteList(siteDto([])).sites, []);

  const refusals: unknown[] = [
    { ...siteDto([]), contract_version: "p6-administration-api.v2" },
    { ...siteDto([]), sites: undefined },
    // A row that is only a string is not the pair the tab reads, so it is refused rather
    // than guessed at.
    siteDto(["https://www.magnacorp.com/document" as unknown as Record<string, unknown>]),
    siteDto([{ template: "https://x.test" }]),
    siteDto([{ template: "", is_launchable: true }]),
    siteDto([{ template: "   ", is_launchable: false }]),
    siteDto([{ template: "https://x.test", is_launchable: "yes" }]),
    siteDto([{ template: "https://x.test", is_launchable: 1 }]),
    siteDto([], { revision: "4" }),
    { contract_version: ADMIN_API_VERSION, sites: {}, revision: 1 },
    null,
    [],
  ];
  for (const payload of refusals) {
    assert.throws(() => parseExceptionSiteList(payload), /INVALID_ADMIN_SITE_LIST/);
  }
});

test("the launchability parser keeps the deciding row and the override", () => {
  const decisions = parseSiteDecisions({
    contract_version: ADMIN_API_VERSION,
    decisions: [
      {
        url: "https://apps.magnacorp.com/development/projectnano",
        launchable: true,
        decided_by: "https://*.magnacorp.com",
        override_of: "https://apps.magnacorp.com",
      },
      {
        url: "https://www.magnacorp.com/other",
        launchable: false,
        decided_by: null,
        override_of: null,
      },
      { url: "https://unlisted.test", launchable: false },
    ],
  });
  assert.deepEqual(decisions, [
    {
      url: "https://apps.magnacorp.com/development/projectnano",
      launchable: true,
      decidedBy: "https://*.magnacorp.com",
      overrideOf: "https://apps.magnacorp.com",
    },
    {
      url: "https://www.magnacorp.com/other",
      launchable: false,
      decidedBy: null,
      overrideOf: null,
    },
    { url: "https://unlisted.test", launchable: false, decidedBy: null, overrideOf: null },
  ]);
  assert.throws(
    () => parseSiteDecisions({ contract_version: "other.v1", decisions: [] }),
    /INVALID_SITE_LAUNCHABILITY/,
  );
  assert.throws(
    () =>
      parseSiteDecisions({ contract_version: ADMIN_API_VERSION, decisions: [{ url: "x" }] }),
    /INVALID_SITE_LAUNCHABILITY/,
  );
  assert.throws(() => parseSiteDecisions([]), /INVALID_SITE_LAUNCHABILITY/);
});

test("the site list reads and writes its own route under the preferences revision", async () => {
  const stub = sitesMount();
  const read = await loadExceptionSites(stub.transport, context);
  assert.equal(read.ok, true);
  if (read.ok) {
    assert.equal(read.data.revision, 1);
    assert.equal(read.data.sites.length, 2);
  }
  assert.equal(stub.calls.at(-1)?.path, SITES_BASE);
  assert.equal(stub.calls.at(-1)?.method, "GET");

  const rows: ExceptionSiteRow[] = [
    { template: "https://www.magnacorp.com/document", isLaunchable: true },
    { template: "https://www.magnacorp.com/a%20b", isLaunchable: false },
  ];
  const saved = await saveExceptionSites(stub.transport, context, rows, 1);
  assert.equal(saved.ok, true);
  if (saved.ok) assert.equal(saved.data.revision, 2);
  const put = stub.calls.at(-1);
  assert.equal(put?.method, "PUT");
  assert.equal(put?.path, SITES_BASE);
  assert.deepEqual(put?.body, {
    sites: [
      { template: "https://www.magnacorp.com/document", is_launchable: true },
      // The %20 is sent as the administrator typed it: decoding it here would hand the
      // server a path that ch. 12 printed p. 4 can never match.
      { template: "https://www.magnacorp.com/a%20b", is_launchable: false },
    ],
    expected_revision: 1,
  });

  // A stale guard is the server's refusal, forwarded with its code.
  const stale = await saveExceptionSites(stub.transport, context, rows, 1);
  assert.equal(stale.ok, false);
  if (!stale.ok) assert.equal(stale.error.code, "ADMIN_PREFERENCES_REVISION_CONFLICT");

  // A runtime without a PUT cannot write the tab, and says so instead of faking success.
  const readOnly = transport(() => ({ ok: true, data: siteDto([]) }));
  const noPut = {
    get: readOnly.transport.get,
    post: readOnly.transport.post,
  } as unknown as ApiTransport;
  const blocked = await saveExceptionSites(noPut, context, rows, 1);
  assert.equal(blocked.ok, false);
  if (!blocked.ok) assert.equal(blocked.error.code, "TRANSPORT_UNAVAILABLE");
});

test("the launchability batch asks the server and answers in the order it was asked", async () => {
  const urls = [
    "https://apps.magnacorp.com/development/projectnano",
    "https://www.magnacorp.com/projectnano/document",
    "https://www.magnacorp.com/a%20b",
  ];
  const stub = transport((call) => {
    assert.equal(call.method, "POST");
    assert.equal(call.path, `${SITES_BASE}/launchable`);
    return {
      ok: true,
      data: {
        contract_version: ADMIN_API_VERSION,
        decisions: ((call.body as { urls: string[] }).urls ?? []).map(
          (url: string, index: number) => ({
            url,
            launchable: index === 0,
            decided_by: index === 0 ? "https://*.magnacorp.com" : null,
            override_of: index === 0 ? "https://apps.magnacorp.com" : null,
          }),
        ),
      },
    };
  });
  const result = await loadSiteLaunchability(stub.transport, context, urls);
  assert.equal(result.ok, true);
  if (!result.ok) return;
  assert.deepEqual(
    result.data.map((decision) => decision.url),
    urls,
  );
  assert.deepEqual(result.data[0], {
    url: "https://apps.magnacorp.com/development/projectnano",
    launchable: true,
    decidedBy: "https://*.magnacorp.com",
    overrideOf: "https://apps.magnacorp.com",
  });
  // The encoded path reaches the server as JSON text, not as a query string that decoded
  // it into a space the printed rule refuses.
  assert.deepEqual((stub.calls[0]?.body as { urls: string[] }).urls, urls);
  // An empty batch is an empty answer, not a request the client skips or invents.
  const none = await loadSiteLaunchability(stub.transport, context, []);
  assert.equal(none.ok, true);
  if (none.ok) assert.deepEqual(none.data, []);
});

test("the Exception Site List tab shows the printed controls beside Preferences", async () => {
  const stub = sitesMount();
  const mounted = mountHost();
  mountWorkspaceAdministrationPage(mounted.host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
  });
  await tick();

  assert.match(mounted.host.innerHTML, /data-admin-tab="preferences"/);
  assert.match(mounted.host.innerHTML, /data-admin-tab="exception-sites"/);
  // The default tab is still Preferences: the new tab is a tab of the same dialog, not a
  // replacement for it.
  assert.match(mounted.host.innerHTML, /data-admin-preferences-form/);
  assert.match(mounted.host.innerHTML, /data-admin-active-tab="preferences"/);

  mounted.click("exception-sites");
  // The list rode in with the page load, so opening the tab asks the server nothing more.
  assert.equal(
    stub.calls.filter((call) => call.path === SITES_BASE && call.method === "GET").length,
    1,
  );
  // The controls ch. 14 printed p. 62 names, and no others.
  assert.match(mounted.host.innerHTML, /data-admin-action="add-site"/);
  assert.match(mounted.host.innerHTML, /data-admin-action="delete-site"/);
  assert.match(mounted.host.innerHTML, /data-admin-action="sort-sites"/);
  assert.match(mounted.host.innerHTML, /data-admin-action="save-sites"/);
  assert.match(mounted.host.innerHTML, /data-admin-sites/);
  assert.deepEqual(siteRowsShown(mounted.host.innerHTML), [0, 1]);
  assert.match(
    mounted.host.innerHTML,
    /<input type="checkbox" name="admin-site-mark" data-admin-site-mark="0" checked/,
  );
  assert.match(
    mounted.host.innerHTML,
    /<input type="checkbox" name="admin-site-mark" data-admin-site-mark="1" /,
  );
  // The two printed states of a row: a marked one is launchable, an unmarked one is only
  // listed, and the tab has to be able to say which is which.
  assert.match(mounted.host.innerHTML, /Launchable/);
  assert.match(mounted.host.innerHTML, /Listed, not launchable/);
  assert.match(mounted.host.innerHTML, /https:\/\/www\.magnacorp\.com\/document/);
  assert.match(mounted.host.innerHTML, /https:\/\/apps\.magnacorp\.com\/development/);
  // The hint quotes the served schemes, and the meta line the served revision.
  assert.match(mounted.host.innerHTML, /ftps:\/\/ ftp:\/\/ mailto: telnet:/);
  assert.match(mounted.host.innerHTML, /data-admin-sites-meta>Revision 1</);
  // Nothing invented: the printed tab has no search box, no filter and no launch button.
  assert.doesNotMatch(mounted.host.innerHTML, /name="admin-site-search"/);
  assert.doesNotMatch(mounted.host.innerHTML, /data-admin-action="launch-site"/);
  assert.doesNotMatch(mounted.host.innerHTML, /data-admin-action="check-site"/);
});

test("an empty register is the state that launches nothing, and says so", async () => {
  const stub = sitesMount({ rows: [] });
  const mounted = mountHost();
  mountWorkspaceAdministrationPage(mounted.host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
    initialTab: "exception-sites",
  });
  await tick();

  assert.deepEqual(siteRowsShown(mounted.host.innerHTML), []);
  assert.match(mounted.host.innerHTML, /No website is listed\. Click Add and enter the website/);
  assert.match(mounted.host.innerHTML, /data-admin-action="delete-site"[^>]*disabled/);
});

test("a viewer reads the printed list without the write controls", async () => {
  const stub = sitesMount();
  const mounted = mountHost();
  mountWorkspaceAdministrationPage(mounted.host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: false,
    initialTab: "exception-sites",
  });
  await tick();

  assert.deepEqual(siteRowsShown(mounted.host.innerHTML), [0, 1]);
  assert.doesNotMatch(mounted.host.innerHTML, /data-admin-action="add-site"/);
  assert.doesNotMatch(mounted.host.innerHTML, /data-admin-action="delete-site"/);
  assert.doesNotMatch(mounted.host.innerHTML, /data-admin-action="save-sites"/);
  assert.match(mounted.host.innerHTML, /<input type="checkbox"[^>]*disabled/);
  // Reading is not writing: a viewer's visit leaves the register untouched.
  assert.equal(stub.calls.some((call) => call.method === "PUT"), false);
  assert.equal(stub.stored().length, 2);
});

test("Add, mark and save write the whole list once under the read revision", async () => {
  const stub = sitesMount();
  const mounted = mountHost();
  mountWorkspaceAdministrationPage(mounted.host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
    initialTab: "exception-sites",
  });
  await tick();

  // ch. 12 printed p. 4: "Click Add and enter the website" - one control does both.
  mounted.clickAttr("[data-admin-action]", { adminAction: "add-site" });
  assert.deepEqual(siteRowsShown(mounted.host.innerHTML), [0, 1, 2]);
  assert.match(mounted.host.innerHTML, /name="admin-site-template" data-admin-site-template="2"/);
  // The new row is typed verbatim, spaces left as the administrator wrote them so the
  // server's refusal, not a client repair, decides what a template means.
  mounted.fire(
    "input",
    mounted.element([], {
      name: "admin-site-template",
      dataset: { adminSiteTemplate: "2" },
      value: "https://server.magnacorp.com/user/942374/my-drive",
    }),
  );
  // "Mark the checkbox next to a website to make it clickable by users" (p. 4), here on the
  // row that arrived unmarked.
  mounted.fire(
    "change",
    mounted.element([], {
      name: "admin-site-mark",
      dataset: { adminSiteMark: "1" },
      checked: true,
    }),
  );

  mounted.clickAttr("[data-admin-action]", { adminAction: "save-sites" });
  await settled();

  const puts = stub.calls.filter((call) => call.method === "PUT" && call.path === SITES_BASE);
  assert.equal(puts.length, 1);
  assert.deepEqual(puts[0]?.body, {
    sites: [
      { template: "https://www.magnacorp.com/document", is_launchable: true },
      { template: "https://apps.magnacorp.com/development", is_launchable: true },
      { template: "https://server.magnacorp.com/user/942374/my-drive", is_launchable: false },
    ],
    expected_revision: 1,
  });
  // The tab shows what the server answered, with the revision it moved to.
  assert.match(mounted.host.innerHTML, /data-admin-sites-meta>Revision 2</);
  assert.match(
    mounted.host.innerHTML,
    /Site list saved as revision 2: 2 of 3 website\(s\) are launchable/,
  );
  assert.deepEqual(stub.stored(), [
    { template: "https://www.magnacorp.com/document", is_launchable: true },
    { template: "https://apps.magnacorp.com/development", is_launchable: true },
    { template: "https://server.magnacorp.com/user/942374/my-drive", is_launchable: false },
  ]);
});

test("an unfinished row is reported before it can be sent to be refused", async () => {
  const stub = sitesMount();
  const mounted = mountHost();
  mountWorkspaceAdministrationPage(mounted.host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
    initialTab: "exception-sites",
  });
  await tick();

  mounted.clickAttr("[data-admin-action]", { adminAction: "add-site" });
  // Typed, then wiped: a blank row is not a template the printed rules can judge.
  mounted.fire(
    "input",
    mounted.element([], {
      name: "admin-site-template",
      dataset: { adminSiteTemplate: "2" },
      value: "   ",
    }),
  );
  mounted.clickAttr("[data-admin-action]", { adminAction: "save-sites" });
  await settled();

  assert.equal(
    stub.calls.filter((call) => call.method === "PUT" && call.path === SITES_BASE).length,
    0,
  );
  assert.match(
    mounted.host.innerHTML,
    /A listed row has no website yet\. Enter it, or delete the row, before saving/,
  );
  assert.equal(stub.stored().length, 2);
});

test("Delete answers the selection, and the store waits for the save", async () => {
  const stub = sitesMount();
  const mounted = mountHost();
  mountWorkspaceAdministrationPage(mounted.host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
    initialTab: "exception-sites",
  });
  await tick();

  // "Delete: Removes the selected website" (p. 62): with nothing selected the tab asks for
  // a selection instead of guessing one.
  mounted.clickAttr("[data-admin-action]", { adminAction: "delete-site" });
  assert.match(
    mounted.host.innerHTML,
    /Select a website in the list, then choose Delete/,
  );
  assert.deepEqual(siteRowsShown(mounted.host.innerHTML), [0, 1]);

  mounted.fire(
    "click",
    mounted.element(["[data-admin-site-row]"], { dataset: { adminSiteRow: "0" } }),
  );
  assert.match(mounted.host.innerHTML, /data-admin-site-row="0" data-admin-site-selected="true"/);
  mounted.clickAttr("[data-admin-action]", { adminAction: "delete-site" });
  // Only the list being edited changed; the stored register is still the one it read.
  assert.deepEqual(siteRowsShown(mounted.host.innerHTML), [0]);
  assert.match(mounted.host.innerHTML, /https:\/\/apps\.magnacorp\.com\/development/);
  assert.doesNotMatch(mounted.host.innerHTML, /https:\/\/www\.magnacorp\.com\/document/);
  assert.equal(
    stub.calls.filter((call) => call.method === "PUT" && call.path === SITES_BASE).length,
    0,
  );
  assert.equal(stub.stored().length, 2);

  mounted.clickAttr("[data-admin-action]", { adminAction: "save-sites" });
  await settled();
  assert.equal(stub.stored().length, 1);
  assert.deepEqual(stub.stored()[0], {
    template: "https://apps.magnacorp.com/development",
    is_launchable: false,
  });
});

test("sorting the list is a view and the save still writes the list order", async () => {
  const stub = sitesMount({
    rows: [
      { template: "https://www.magnacorp.com/document", is_launchable: true },
      { template: "https://apps.magnacorp.com/development", is_launchable: false },
      { template: "https://server.magnacorp.com/user/942374/my-drive", is_launchable: false },
    ],
  });
  const mounted = mountHost();
  mountWorkspaceAdministrationPage(mounted.host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
    initialTab: "exception-sites",
  });
  await tick();

  // The served order is the list order (ch. 12 printed p. 4 shows the rows as typed).
  assert.deepEqual(siteRowsShown(mounted.host.innerHTML), [0, 1, 2]);
  // "Site list: Displays a sortable list of sites" (p. 62) - sorting changes the view.
  mounted.clickAttr("[data-admin-action]", { adminAction: "sort-sites" });
  // Ascending on the typed text: apps before server before www; descending reverses it.
  assert.deepEqual(siteRowsShown(mounted.host.innerHTML), [1, 2, 0]);
  mounted.clickAttr("[data-admin-action]", { adminAction: "sort-sites" });
  assert.deepEqual(siteRowsShown(mounted.host.innerHTML), [0, 2, 1]);
  mounted.clickAttr("[data-admin-action]", { adminAction: "sort-sites" });
  assert.deepEqual(siteRowsShown(mounted.host.innerHTML), [0, 1, 2]);

  // No printed page says a sort rewrites the list, so the write keeps the stored order.
  mounted.clickAttr("[data-admin-action]", { adminAction: "sort-sites" });
  mounted.clickAttr("[data-admin-action]", { adminAction: "save-sites" });
  await settled();
  const put = stub.calls.find((call) => call.method === "PUT");
  assert.deepEqual(
    ((put?.body as { sites: Array<{ template: string }> }).sites ?? []).map(
      (row) => row.template,
    ),
    [
      "https://www.magnacorp.com/document",
      "https://apps.magnacorp.com/development",
      "https://server.magnacorp.com/user/942374/my-drive",
    ],
  );
});

test("double-click edits the row in place, as the printed page says", async () => {
  const stub = sitesMount();
  const mounted = mountHost();
  mountWorkspaceAdministrationPage(mounted.host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
    initialTab: "exception-sites",
  });
  await tick();

  // "You can edit a website in this list by double clicking on it" (p. 62).
  assert.match(mounted.host.innerHTML, /data-admin-site-template-text="0"/);
  mounted.fire(
    "dblclick",
    mounted.element(["[data-admin-site-row]"], { dataset: { adminSiteRow: "0" } }),
  );
  assert.match(mounted.host.innerHTML, /name="admin-site-template" data-admin-site-template="0"/);
  mounted.fire(
    "input",
    mounted.element([], {
      name: "admin-site-template",
      dataset: { adminSiteTemplate: "0" },
      value: "https://www.magnacorp.com/document/RiceB/1MCSbdcXKQ",
    }),
  );
  // A viewer's read stays untouched by the editor of an administrator.
  assert.equal(
    stub.calls.filter((call) => call.method === "PUT" && call.path === SITES_BASE).length,
    0,
  );
  // Leaving the row closes the in-place editor; the tab has no printed Cancel button.
  mounted.fire(
    "click",
    mounted.element(["[data-admin-site-row]"], { dataset: { adminSiteRow: "0" } }),
  );
  assert.doesNotMatch(mounted.host.innerHTML, /name="admin-site-template"/);
  assert.match(
    mounted.host.innerHTML,
    /https:\/\/www\.magnacorp\.com\/document\/RiceB\/1MCSbdcXKQ/,
  );

  mounted.clickAttr("[data-admin-action]", { adminAction: "save-sites" });
  await settled();
  assert.deepEqual(stub.stored()[0], {
    template: "https://www.magnacorp.com/document/RiceB/1MCSbdcXKQ",
    is_launchable: true,
  });
});

test("a refused template is said in the page's own terms and the stored rows come back", async () => {
  const stub = sitesMount({ write: httpError("INVALID_ADMIN_SITE_TEMPLATE") });
  const mounted = mountHost();
  mountWorkspaceAdministrationPage(mounted.host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
    initialTab: "exception-sites",
  });
  await tick();

  mounted.clickAttr("[data-admin-action]", { adminAction: "add-site" });
  mounted.fire(
    "input",
    mounted.element([], {
      name: "admin-site-template",
      dataset: { adminSiteTemplate: "2" },
      // Named without a scheme: p. 4 accepts only the six, so the server refuses the list.
      value: "www.magnacorp.com/document",
    }),
  );
  mounted.clickAttr("[data-admin-action]", { adminAction: "save-sites" });
  await settled();

  assert.match(
    mounted.host.innerHTML,
    /The site list was not saved — One template was refused: a site must begin with https:\/\//,
  );
  assert.match(mounted.host.innerHTML, /use %20 for one \(p\. 4\)\. No row of the list was changed\./);
  // The tab re-reads the register, so what shows is the list that survived - three edited
  // rows would be a list nobody stored.
  assert.deepEqual(siteRowsShown(mounted.host.innerHTML), [0, 1]);
  assert.equal(
    stub.calls.filter((call) => call.path === SITES_BASE && call.method === "GET").length,
    2,
  );
  assert.equal(stub.revision(), 1);
  assert.match(mounted.host.innerHTML, /data-admin-sites-meta>Revision 1</);
});

test("a superseded revision re-reads the list instead of writing over the newer one", async () => {
  const stub = sitesMount({ write: httpError("ADMIN_PREFERENCES_REVISION_CONFLICT") });
  const mounted = mountHost();
  mountWorkspaceAdministrationPage(mounted.host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
    initialTab: "exception-sites",
  });
  await tick();

  mounted.clickAttr("[data-admin-action]", { adminAction: "save-sites" });
  await settled();
  assert.match(
    mounted.host.innerHTML,
    /The site list was not saved — The preferences changed after this list was read/,
  );
  const put = stub.calls.find((call) => call.method === "PUT");
  assert.deepEqual((put?.body as { expected_revision: number }).expected_revision, 1);
  assert.equal(
    stub.calls.filter((call) => call.path === SITES_BASE && call.method === "GET").length,
    2,
  );
  // Nothing was written, so the draft is dropped in favour of the stored rows (p. 4).
  assert.equal(stub.revision(), 1);
  assert.deepEqual(siteRowsShown(mounted.host.innerHTML), [0, 1]);
});

test("saving the other tab moves the guard this tab writes under", async () => {
  const stub = sitesMount();
  const mounted = mountHost();
  mountWorkspaceAdministrationPage(mounted.host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
  });
  await tick();

  // The General and Options fields of the same dialog write the same row the list does.
  mounted.submit("[data-admin-preferences-form]");
  await settled();
  assert.equal(stub.revision(), 2);

  mounted.click("exception-sites");
  await tick();
  assert.match(mounted.host.innerHTML, /data-admin-sites-meta>Revision 2</);
  mounted.clickAttr("[data-admin-action]", { adminAction: "save-sites" });
  await settled();

  // The tab wrote under the moved guard rather than meeting a conflict of its own making.
  assert.equal(
    stub.calls.filter((call) => call.method === "PUT" && call.path === SITES_BASE).length,
    1,
  );
  assert.equal(stub.revision(), 3);
  assert.match(mounted.host.innerHTML, /Site list saved as revision 3/);
});

test("a runtime without the site route leaves the rest of Administration open", async () => {
  // The same window, answering only its tab's routes the way a runtime that predates them
  // does.
  const stub = sitesMount({ routesMissing: true });
  const mounted = mountHost();
  mountWorkspaceAdministrationPage(mounted.host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
  });
  await tick();

  // Preferences still works: the failure belongs to one tab, not to the window.
  assert.match(mounted.host.innerHTML, /data-admin-preferences-form/);
  mounted.click("exception-sites");
  await tick();
  assert.match(
    mounted.host.innerHTML,
    /The Exception Site List could not be read \(HTTP_404\)/,
  );
  assert.doesNotMatch(mounted.host.innerHTML, /data-admin-action="save-sites"/);
});

test("the site refusals repeat the printed rules", () => {
  const say = (en: string): string => en;
  assert.match(
    siteFailure(say, "INVALID_ADMIN_SITE_TEMPLATE"),
    /https:\/\/, http:\/\/, ftps:\/\/, ftp:\/\/, mailto: or telnet:/,
  );
  assert.match(siteFailure(say, "INVALID_ADMIN_SITE_TEMPLATE"), /%20/);
  assert.match(
    siteFailure(say, "ADMIN_PREFERENCES_REVISION_CONFLICT"),
    /changed after this list was read/,
  );
  assert.match(
    siteFailure(say, "ADMIN_PERMISSION_DENIED"),
    /Edit Admin Preferences privilege/,
  );
  assert.match(siteFailure(say, "ADMIN_REQUEST_INVALID"), /named no site list/);
  assert.match(siteFailure(say, "SOMETHING_NEW"), /\(SOMETHING_NEW\)/);
});

/**
 * The two effect columns of ch. 12 printed p. 9, keyed by the tuple
 * `administration_persistence.INDUSTRY_TYPES` validates. The fake below answers with them the
 * way `AdministrationPreferences.as_dict()` does - derived, never stored - so the Industry tab
 * is tested against the server's rule rather than against a copy of the client's own guess.
 */
const INDUSTRY_PRINTED_EFFECTS: Record<string, [string, string]> = {
  engineering_construction: ["budgeted", "activities"],
  government_aerospace_defense: ["planned", "projects"],
  high_technology_manufacturing_others: ["planned", "projects"],
  utilities_oil_gas: ["budgeted", "projects"],
};

function industryMount(
  options: {
    /** The key the preferences row holds when the dialog opens; "" is the unset state. */
    stored?: string;
    /** A canned answer for the write, used to prove a refusal is shown. */
    write?: ApiResult<unknown> | null;
    canAdmin?: boolean;
  } = {},
): {
  host: HTMLElement;
  calls: Call[];
  click: (tab: string) => void;
  fire: (type: string, target: Record<string, unknown>) => void;
  element: (selectors: string[], props?: Record<string, unknown>) => Record<string, unknown>;
  submit: (selector: string) => void;
  /** The key the fake store kept after the last write. */
  stored: () => string;
  /** The revision the fake guards on, which is the same row the other tabs write. */
  revision: () => number;
} {
  let stored = options.stored ?? "";
  let revision = 1;
  const stub = transport((call) => {
    if (call.path.endsWith("/preferences")) {
      // The pair is derived inside the reader, so a write that changes the key changes the
      // effects the same answer reports - the way as_dict() reads the row it was given.
      const row = (): Record<string, unknown> => {
        const effects = INDUSTRY_PRINTED_EFFECTS[stored] ?? null;
        return preferences({
          industry_type: stored,
          industry_terminology: effects ? effects[0] : null,
          industry_startup_window: effects ? effects[1] : null,
          revision,
        });
      };
      if (call.method !== "PUT") return { ok: true, data: row() };
      if (options.write) return options.write;
      const sent = (call.body ?? {}) as Record<string, unknown>;
      if (Number(sent.expected_revision) !== revision) {
        return httpError("ADMIN_PREFERENCES_REVISION_CONFLICT");
      }
      // The server validates the key against its own tuple before it stores anything, so a
      // value outside the printed four leaves the row exactly as it was read.
      const next = typeof sent.industry_type === "string" ? sent.industry_type.trim() : stored;
      if (next !== "" && INDUSTRY_PRINTED_EFFECTS[next] === undefined) {
        return httpError("INVALID_ADMIN_INDUSTRY_TYPE");
      }
      stored = next;
      revision += 1;
      return { ok: true, data: row() };
    }
    if (call.path.endsWith("/permission-matrix")) return { ok: true, data: matrix };
    if (call.path.includes("/privileges")) return { ok: true, data: cataloguePayload };
    if (call.path.includes("/security-profiles")) {
      return { ok: true, data: securityViewPayload({}) };
    }
    if (call.path.includes("/categories")) return { ok: true, data: categoryTabsFixture };
    if (call.path.includes("/dictionaries")) return { ok: true, data: dictionaryList };
    if (call.path.endsWith("/currencies")) {
      return { ok: true, data: currencyList([currencyBase(), currencyRow()]) };
    }
    if (call.path.includes("/audit")) return { ok: true, data: auditList };
    if (call.path.includes("/p6/udfs/")) return { ok: true, data: udfList };
    if (call.path.includes("/consent")) return { ok: true, data: consentNoticesDto() };
    return { ok: true, data: periodList };
  });
  const { host, click, fire, element, submit } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: options.canAdmin ?? true,
    initialTab: "industry",
  });
  return {
    host,
    calls: stub.calls,
    click,
    fire,
    element,
    submit,
    stored: () => stored,
    revision: () => revision,
  };
}

/** The values the Industry select offers, in the order it prints them. */
function industryOptionValues(html: string): string[] {
  const select = /<select name="admin-industry-type"[^>]*>([\s\S]*?)<\/select>/.exec(html);
  return select
    ? [...select[1].matchAll(/<option value="([^"]*)"/g)].map((match) => match[1])
    : [];
}

test("the Industry tab shows the four printed choices beside Preferences", async () => {
  const mounted = generalMount();
  await settled();

  // ch. 12 printed p. 9 step 3 opens the tab from the dialog Preferences already is, so the
  // window still starts on Preferences and the new tab is one more tab of it.
  assert.match(mounted.host.innerHTML, /data-admin-tab="preferences"/);
  assert.match(mounted.host.innerHTML, /data-admin-tab="industry"/);
  assert.match(mounted.host.innerHTML, /data-admin-preferences-form/);
  assert.match(mounted.host.innerHTML, /data-admin-active-tab="preferences"/);
  // Opening it is a read of the row the dialog already has: no extra request.
  mounted.click("industry");
  await tick();
  assert.match(mounted.host.innerHTML, /data-admin-active-tab="industry"/);

  // The one field the printed tab has, and the four choices of ch. 14 printed p. 91 in the
  // order ch. 12 printed p. 9 prints them.
  assert.match(mounted.host.innerHTML, /<label[^>]*><span>Industry Type<\/span><select/);
  assert.match(
    mounted.host.innerHTML,
    /<select name="admin-industry-type" data-admin-industry-type >/,
  );
  assert.deepEqual(industryOptionValues(mounted.host.innerHTML), [
    "",
    "engineering_construction",
    "government_aerospace_defense",
    "high_technology_manufacturing_others",
    "utilities_oil_gas",
  ]);
  assert.match(mounted.host.innerHTML, /<option value="">Not set<\/option>/);
  assert.match(
    mounted.host.innerHTML,
    /<option value="engineering_construction" >Engineering and Construction<\/option>/,
  );
  assert.match(
    mounted.host.innerHTML,
    /<option value="government_aerospace_defense" >Government, Aerospace and Defense<\/option>/,
  );
  assert.match(
    mounted.host.innerHTML,
    /<option value="high_technology_manufacturing_others" >High-Technology, Manufacturing and Others<\/option>/,
  );
  assert.match(
    mounted.host.innerHTML,
    /<option value="utilities_oil_gas" >Utilities, Oil and Gas<\/option>/,
  );
  // An unset row is the state neither printed page gives a starting value for (D-612), and the
  // tab says so instead of showing an empty box that reads as a bug.
  assert.match(
    mounted.host.innerHTML,
    /data-admin-industry-current>Stored industry: not set · terminology none derived · startup window none derived</,
  );
  assert.match(mounted.host.innerHTML, /No industry is set, so the server derives no terminology/);
  assert.match(mounted.host.innerHTML, /data-admin-preferences-meta>Revision 1 · preview-admin</);
  // Nothing invented: the printed tab names one select and no add, delete or search control.
  assert.doesNotMatch(mounted.host.innerHTML, /name="admin-industry-terminology"/);
  assert.doesNotMatch(mounted.host.innerHTML, /name="admin-industry-startup-window"/);
  assert.doesNotMatch(mounted.host.innerHTML, /data-admin-action="add-industry"/);
});

test("each printed choice restates its own two effects and nothing else", async () => {
  const mounted = industryMount();
  await settled();

  const choose = (value: string): void => {
    mounted.fire("change", mounted.element([], { name: "admin-industry-type", value }));
  };

  choose("engineering_construction");
  assert.match(
    mounted.host.innerHTML,
    /terminology Budgeted Units, Budgeted Cost, Original Duration, default startup window Activities window\./,
  );
  choose("government_aerospace_defense");
  assert.match(
    mounted.host.innerHTML,
    /terminology Planned Units, Planned Cost, Planned Duration, default startup window Projects window\./,
  );
  choose("utilities_oil_gas");
  assert.match(
    mounted.host.innerHTML,
    /terminology Budgeted Units, Budgeted Cost, Original Duration, default startup window Projects window\./,
  );
  // The Note of the same printed page is carried with the choice, not left for a release note.
  assert.match(
    mounted.host.innerHTML,
    /Changing it later is &quot;immediately effective for new users&quot; but not for users already logged in/,
  );
  // A third effect is not implied: the notice says out loud that p. 9 prints exactly two.
  assert.match(
    mounted.host.innerHTML,
    /data-admin-industry-hint>p\. 9 ties this choice to exactly two effects: terminology /,
  );
  // Selecting is not saving: the draft stays on screen until the administrator writes it.
  assert.equal(mounted.calls.some((call) => call.method === "PUT"), false);
  assert.equal(mounted.stored(), "");
});

test("saving the Industry tab writes industry_type once under the read revision", async () => {
  const mounted = industryMount();
  await settled();

  mounted.fire(
    "change",
    mounted.element([], { name: "admin-industry-type", value: "utilities_oil_gas" }),
  );
  mounted.submit("[data-admin-preferences-form]");
  await settled();

  const puts = mounted.calls.filter(
    (call) => call.method === "PUT" && call.path === `${BASE}/preferences`,
  );
  assert.equal(puts.length, 1);
  const body = puts[0]?.body as Record<string, unknown>;
  assert.equal(body.industry_type, "utilities_oil_gas");
  assert.equal(body.expected_revision, 1);
  // The whole-row write carries the General fields back as they were read, so choosing an
  // industry cannot clear the separator, the week start or the summarization marks.
  assert.deepEqual(body.summarize_periods, {
    by_calendar: true,
    by_financial_period: false,
    wbs_interval: "month",
    resource_interval: "month",
  });
  // and the Earned Value tab beside it, so choosing an industry cannot reset the method
  // the next earned value calculation is measured with (ch. 14 printed p. 57).
  assert.deepEqual(body.earned_value, {
    performance_technique: "ACTIVITY_PERCENT_COMPLETE",
    etc_technique: "REMAINING_COST",
    performance_factor: null,
    calculation_mode: "PLANNED_VALUES_PLANNED_DATES",
  });
  assert.equal(mounted.stored(), "utilities_oil_gas");
  assert.match(mounted.host.innerHTML, /Preferences saved\./);
  // What the dialog shows afterwards is the server's answer: the stored key selected, the
  // derived pair from `as_dict()`, and the moved guard.
  assert.match(
    mounted.host.innerHTML,
    /<option value="utilities_oil_gas" selected>Utilities, Oil and Gas<\/option>/,
  );
  assert.match(
    mounted.host.innerHTML,
    /data-admin-industry-current>Stored industry: utilities_oil_gas · terminology budgeted · startup window projects</,
  );
  assert.match(mounted.host.innerHTML, /data-admin-preferences-meta>Revision 2 · preview-admin</);
});

test("an industry outside the printed four stays selectable rather than being rewritten", async () => {
  // A row written by a build whose keys differ from the printed four, or by an integration that
  // stored its own value: the tab must show it instead of silently saving over it.
  const mounted = industryMount({ stored: "mining_and_metals" });
  await settled();

  assert.deepEqual(industryOptionValues(mounted.host.innerHTML), [
    "",
    "engineering_construction",
    "government_aerospace_defense",
    "high_technology_manufacturing_others",
    "utilities_oil_gas",
    "mining_and_metals",
  ]);
  assert.match(mounted.host.innerHTML, /<option value="mining_and_metals" selected>/);
  assert.match(
    mounted.host.innerHTML,
    /data-admin-industry-current>Stored industry: mining_and_metals · terminology none derived · startup window none derived</,
  );
});

test("a refused industry write keeps the stored choice and names the rule", async () => {
  const mounted = industryMount({
    stored: "engineering_construction",
    write: httpError("INVALID_ADMIN_INDUSTRY_TYPE"),
  });
  await settled();

  mounted.fire(
    "change",
    mounted.element([], { name: "admin-industry-type", value: "government_aerospace_defense" }),
  );
  mounted.submit("[data-admin-preferences-form]");
  await settled();

  assert.match(
    mounted.host.innerHTML,
    /Preferences were not saved \(INVALID_ADMIN_INDUSTRY_TYPE\)/,
  );
  // The refusal is not a success dressed up: the row, its derived pair and its guard all stay
  // where the read left them.
  assert.equal(mounted.stored(), "engineering_construction");
  assert.match(
    mounted.host.innerHTML,
    /data-admin-industry-current>Stored industry: engineering_construction · terminology budgeted · startup window activities</,
  );
  assert.match(mounted.host.innerHTML, /data-admin-preferences-meta>Revision 1 · preview-admin</);
});

test("a viewer reads the stored industry without a control that could change it", async () => {
  const mounted = industryMount({ stored: "government_aerospace_defense", canAdmin: false });
  await settled();

  assert.match(
    mounted.host.innerHTML,
    /<select name="admin-industry-type" data-admin-industry-type disabled>/,
  );
  assert.match(
    mounted.host.innerHTML,
    /<option value="government_aerospace_defense" selected>Government, Aerospace and Defense<\/option>/,
  );
  assert.doesNotMatch(mounted.host.innerHTML, /<button type="submit"/);
  assert.match(
    mounted.host.innerHTML,
    /data-admin-industry-current>Stored industry: government_aerospace_defense · terminology planned · startup window projects</,
  );
  // Reading is not writing: the visit leaves the preferences row untouched.
  assert.equal(mounted.calls.some((call) => call.method === "PUT"), false);
  assert.equal(mounted.revision(), 1);
});

/**
 * The three Professional-only groups of ch. 12 printed pp. 6-7, in the shape `as_dict()` answers:
 * six ID lengths (p. 87), thirteen ceilings (pp. 44-45), and the Time Periods section (pp. 86, 173),
 * plus the Options-tab Online Help pair (p. 108). `baselines_per_project` is null because p. 45
 * leaves that one field unbounded.
 */
function preferenceGroups(overrides: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    id_lengths: {
      project_id: 30,
      wbs_code: 20,
      resource_id: 15,
      activity_id: 10,
      cost_account_id: 12,
      role_id: 8,
    },
    data_limits: {
      eps_wbs_levels: 8,
      obs_levels: 5,
      resource_levels: 4,
      role_levels: 3,
      cost_account_levels: 6,
      activity_code_levels: 2,
      resource_code_levels: 2,
      project_code_levels: 3,
      assignment_code_levels: 1,
      role_code_levels: 1,
      activity_codes_per_project: 100,
      baselines_per_project: null,
      baselines_copied_with_project: 5,
    },
    time_periods: {
      hours_per_day: 8,
      hours_per_week: 40,
      hours_per_month: 160,
      hours_per_year: 2080,
      use_assigned_calendar_hours: true,
      abbreviation_hour: "h",
      abbreviation_day: "d",
      abbreviation_week: "",
      abbreviation_month: "",
      abbreviation_year: "",
    },
    online_help_url: ONLINE_HELP_DEFAULT_URL,
    online_help_f1_enabled: false,
    online_help_enabled: true,
    ...overrides,
  };
}

/**
 * The Admin Preferences dialog over a row that stores the groups, with the route's own rules in the
 * fake: a whole group replaces the stored one, an unmentioned key keeps it, and `validate()` refuses
 * a number outside the printed range naming its field, or the F1 mark with a blank URL.
 */
function limitsMount(
  options: {
    groups?: Record<string, unknown> | null;
    initialTab?: string;
    canAdmin?: boolean;
    write?: ApiResult<unknown> | null;
    locale?: "en" | "fa";
  } = {},
): {
  host: HTMLElement;
  calls: Call[];
  click: (tab: string) => void;
  fire: (type: string, target: Record<string, unknown>) => void;
  element: (selectors: string[], props?: Record<string, unknown>) => Record<string, unknown>;
  submit: (selector: string) => void;
  /** The row the fake store holds, so a refusal can be shown not to have written. */
  row: () => Record<string, unknown>;
  revision: () => number;
} {
  let stored: Record<string, unknown> = options.groups === null ? {} : preferenceGroups(options.groups ?? {});
  let revision = 1;
  /** The bounds ch. 14 prints, applied by the fake the way validate() applies them. */
  const outOfRange = (
    group: Record<string, unknown>,
    fields: readonly { api: string; min: number; max: number | null }[],
  ): ApiResult<unknown> | null => {
    for (const field of fields) {
      const value = group[field.api];
      if (value === null && field.max === null) continue;
      if (typeof value !== "number") {
        return {
          ok: false,
          error: {
            code: "INVALID_ADMIN_LIMIT",
            retryable: false,
            message_key: "error.request.invalid",
            available_actions: [],
            details: { kind: field.api },
          },
        };
      }
      if (value < field.min || (field.max !== null && value > field.max)) {
        return {
          ok: false,
          error: {
            code: "ADMIN_LIMIT_OUT_OF_RANGE",
            retryable: false,
            message_key: "error.request.invalid",
            available_actions: [],
            details: { kind: field.api, limit: field.max, value },
          },
        };
      }
    }
    return null;
  };
  const stub = transport((call) => {
    if (call.path.endsWith("/preferences")) {
      const row = (): Record<string, unknown> =>
        preferences({
          ...stored,
          revision,
          online_help_enabled: String(stored.online_help_url ?? "").trim() !== "",
        });
      if (call.method !== "PUT") return { ok: true, data: row() };
      if (options.write) return options.write;
      const sent = (call.body ?? {}) as Record<string, unknown>;
      if (Number(sent.expected_revision) !== revision) {
        return httpError("ADMIN_PREFERENCES_REVISION_CONFLICT");
      }
      // The route merges a group it was not sent over the stored one, and merges a group it *was*
      // sent over the module defaults - so a payload naming one field would reset the others, which
      // is exactly the hazard the tabs send whole groups to avoid.
      const next: Record<string, unknown> = { ...stored };
      for (const key of ["id_lengths", "data_limits", "time_periods"]) {
        if (sent[key] !== undefined) next[key] = sent[key];
      }
      for (const key of ["online_help_url", "online_help_f1_enabled"]) {
        if (sent[key] !== undefined) next[key] = sent[key];
      }
      for (const key of ["code_separator", "week_start_day", "default_activity_duration"]) {
        if (typeof sent[key] === "string") next[key] = sent[key];
      }
      const refused =
        outOfRange((next.id_lengths ?? {}) as Record<string, unknown>, ADMIN_ID_LENGTH_FIELDS) ??
        outOfRange((next.data_limits ?? {}) as Record<string, unknown>, ADMIN_DATA_LIMIT_FIELDS) ??
        outOfRange((next.time_periods ?? {}) as Record<string, unknown>, ADMIN_TIME_PERIOD_FIELDS);
      if (refused) return refused;
      if (next.online_help_f1_enabled === true && String(next.online_help_url ?? "").trim() === "") {
        return httpError("INVALID_ADMIN_ONLINE_HELP");
      }
      stored = next;
      revision += 1;
      return { ok: true, data: row() };
    }
    if (call.path.endsWith("/permission-matrix")) return { ok: true, data: matrix };
    if (call.path.includes("/privileges")) return { ok: true, data: cataloguePayload };
    if (call.path.includes("/security-profiles")) {
      return { ok: true, data: securityViewPayload({}) };
    }
    if (call.path.includes("/categories")) return { ok: true, data: categoryTabsFixture };
    if (call.path.includes("/dictionaries")) return { ok: true, data: dictionaryList };
    if (call.path.endsWith("/currencies")) {
      return { ok: true, data: currencyList([currencyBase(), currencyRow()]) };
    }
    if (call.path.includes("/audit")) return { ok: true, data: auditList };
    if (call.path.includes("/p6/udfs/")) return { ok: true, data: udfList };
    if (call.path.includes("/consent")) return { ok: true, data: consentNoticesDto() };
    return { ok: true, data: periodList };
  });
  const { host, click, fire, element, submit } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: options.locale ?? "en",
    canAdmin: options.canAdmin ?? true,
    initialTab: (options.initialTab ?? "preferences") as Parameters<
      typeof mountWorkspaceAdministrationPage
    >[1]["initialTab"],
  });
  return {
    host,
    calls: stub.calls,
    click,
    fire,
    element,
    submit,
    row: () => stored,
    revision: () => revision,
  };
}

/** The `name` attributes of the inputs a rendered group tab prints, in document order. */
function limitFieldNames(html: string, group: string): string[] {
  return [...html.matchAll(/<input name="(admin-[a-z-]+-[a-zA-Z]+)"[^>]*data-admin-limit="([^"]+)"/g)]
    .filter((match) => match[2] === group)
    .map((match) => match[1]);
}

/** The placeholder of the field whose name is `name`, which is where the printed range surfaces. */
function limitPlaceholder(html: string, name: string): string {
  const field = new RegExp(`<input name="${name}"[^>]*>`).exec(html);
  return field ? (/placeholder="([^"]*)"/.exec(field[0]) ?? ["", ""])[1] : "";
}

function sentBody(mounted: { calls: Call[] }): Record<string, unknown> {
  const call = [...mounted.calls].reverse().find((entry) => entry.method === "PUT");
  return (call?.body ?? {}) as Record<string, unknown>;
}

test("the dialog carries the three tabs ch. 12 printed pp. 6-7 documents", async () => {
  const mounted = limitsMount();
  await settled();

  // One tab per printed tab, beside the Preferences tab they share the dialog with.
  for (const tab of ["data-limits", "id-lengths", "time-periods"]) {
    assert.match(mounted.host.innerHTML, new RegExp(`data-admin-tab="${tab}"`));
  }
  mounted.click("data-limits");
  await tick();
  assert.match(mounted.host.innerHTML, /data-admin-active-tab="data-limits"/);
  // pp. 44-45 print thirteen fields, in the order the tab lists them.
  assert.equal(ADMIN_DATA_LIMIT_FIELDS.length, 13);
  assert.deepEqual(
    limitFieldNames(mounted.host.innerHTML, "data-limits").length,
    13,
  );
  // Each ceiling carries the range its own printed sentence gives it, and p. 45's unbounded field
  // says "no limit" rather than borrowing a number from its neighbour.
  assert.equal(limitPlaceholder(mounted.host.innerHTML, "admin-data-limits-epsWbsLevels"), "1-50");
  assert.equal(limitPlaceholder(mounted.host.innerHTML, "admin-data-limits-obsLevels"), "1-25");
  assert.equal(
    limitPlaceholder(mounted.host.innerHTML, "admin-data-limits-activityCodesPerProject"),
    "0-500",
  );
  assert.equal(
    limitPlaceholder(mounted.host.innerHTML, "admin-data-limits-baselinesPerProject"),
    "no limit",
  );
  // The stored values arrive as stored, not as the defaults of the module.
  assert.match(
    mounted.host.innerHTML,
    /<input name="admin-data-limits-epsWbsLevels"[^>]*value="8"/,
  );
  assert.match(
    mounted.host.innerHTML,
    /<input name="admin-data-limits-baselinesPerProject"[^>]*value=""/,
  );
  // p. 45's "no limit" is a state the tab states, not a blank a save would turn into a number.
  assert.match(mounted.host.innerHTML, /an empty ceiling there means the printed &quot;no limit&quot;/);
});

test("ID Lengths prints the six fields p. 87 lists, each bounded 1-40", async () => {
  const mounted = limitsMount();
  await settled();
  mounted.click("id-lengths");
  await tick();

  const names = limitFieldNames(mounted.host.innerHTML, "id-lengths");
  assert.deepEqual(
    names,
    ADMIN_ID_LENGTH_FIELDS.map((field) => `admin-id-lengths-${field.key}`),
  );
  // "The ID Lengths tab enables you to specify the maximum number of characters for codes, from 1 to 40."
  for (const name of names) {
    assert.equal(limitPlaceholder(mounted.host.innerHTML, name), "1-40");
  }
  assert.match(
    mounted.host.innerHTML,
    /<input name="admin-id-lengths-activityId"[^>]*value="10"/,
  );
  // p. 6's Note is the limit of the rule, and the tab says so instead of implying more.
  assert.match(
    mounted.host.innerHTML,
    /the maxima apply only when you add new elements or edit existing ones/,
  );
});

test("a stored ceiling outside the printed range is shown rather than rewritten", async () => {
  const mounted = limitsMount({
    groups: { data_limits: { ...(preferenceGroups().data_limits as Record<string, unknown>), eps_wbs_levels: 99 } },
    initialTab: "data-limits",
  });
  await settled();

  // The row was accepted by the server's own validate(), so the client marks the number instead of
  // editing the tab behind the administrator's back.
  assert.match(
    mounted.host.innerHTML,
    /<input name="admin-data-limits-epsWbsLevels"[^>]*value="99"[^>]*data-admin-limit-outside="true"/,
  );
  assert.doesNotMatch(
    mounted.host.innerHTML,
    /<input name="admin-data-limits-obsLevels"[^>]*data-admin-limit-outside/,
  );
});

test("one typed ceiling is sent with its whole group, because the route merges over defaults", async () => {
  const mounted = limitsMount({ initialTab: "data-limits" });
  await settled();

  mounted.fire(
    "input",
    mounted.element([], {
      name: "admin-data-limits-obsLevels",
      dataset: { adminLimit: "data-limits", adminLimitKey: "obsLevels" },
      value: "12",
    }),
  );
  mounted.submit("[data-admin-preferences-form]");
  await settled();

  const body = sentBody(mounted);
  // IdLengths.merged(IdLengths.defaults(), ...) is what the route does with the key it is sent, so a
  // payload naming one field would reset the other twelve. The tab sends all thirteen.
  assert.deepEqual(body.data_limits, {
    eps_wbs_levels: 8,
    obs_levels: 12,
    resource_levels: 4,
    role_levels: 3,
    cost_account_levels: 6,
    activity_code_levels: 2,
    resource_code_levels: 2,
    project_code_levels: 3,
    assignment_code_levels: 1,
    role_code_levels: 1,
    activity_codes_per_project: 100,
    baselines_per_project: null,
    baselines_copied_with_project: 5,
  });
  // The other two tabs of the same row ride along untouched (ch. 12 printed p. 5's dialog is one row).
  assert.deepEqual(body.id_lengths, preferenceGroups().id_lengths);
  assert.deepEqual(body.time_periods, preferenceGroups().time_periods);
  assert.equal(body.online_help_url, ONLINE_HELP_DEFAULT_URL);
  assert.equal(body.online_help_f1_enabled, false);
  assert.equal(mounted.revision(), 2);
  await tick();
  assert.match(
    mounted.host.innerHTML,
    /<input name="admin-data-limits-obsLevels"[^>]*value="12"/,
  );
  assert.match(mounted.host.innerHTML, /Preferences saved\./);
});

test("Time Periods prints the checkbox in p. 173's words and p. 86's four ranges", async () => {
  const mounted = limitsMount({ initialTab: "time-periods" });
  await settled();

  // The label is the page's own, verbatim, not a paraphrase of it.
  assert.match(
    mounted.host.innerHTML,
    /<input type="checkbox" name="admin-use-assigned-calendar" data-admin-use-assigned-calendar checked > Use assigned calendar to specify the number of work hours for each time period</,
  );
  assert.match(
    mounted.host.innerHTML,
    /<input type="checkbox" name="admin-use-assigned-calendar" data-admin-use-assigned-calendar checked/,
  );
  assert.deepEqual(
    limitFieldNames(mounted.host.innerHTML, "time-periods"),
    ADMIN_TIME_PERIOD_FIELDS.map((field) => `admin-time-periods-${field.key}`),
  );
  assert.equal(limitPlaceholder(mounted.host.innerHTML, "admin-time-periods-hoursPerDay"), "1-24");
  assert.equal(limitPlaceholder(mounted.host.innerHTML, "admin-time-periods-hoursPerWeek"), "1-168");
  assert.equal(
    limitPlaceholder(mounted.host.innerHTML, "admin-time-periods-hoursPerMonth"),
    "1-744",
  );
  assert.equal(limitPlaceholder(mounted.host.innerHTML, "admin-time-periods-hoursPerYear"), "1-8784");
  // Marked is p. 173's recommended state, so the note says the calendar answers, not this tab.
  assert.match(mounted.host.innerHTML, /with the box marked, the Hours per Time Period settings of each/);
  assert.match(
    mounted.host.innerHTML,
    /the schedule input composer, the persisted resource leveling resolver/,
  );

  // Clearing the box is a statement about the next conversion, so the note follows without a write.
  mounted.fire(
    "change",
    mounted.element([], {
      name: "admin-use-assigned-calendar",
      type: "checkbox",
      checked: false,
    }),
  );
  await tick();
  assert.match(mounted.host.innerHTML, /with the box clear, the four factors typed here always convert/);
  assert.equal(mounted.revision(), 1);
});

test("an abbreviation is capped at CUBI's own guard and the tab says it is CUBI's", async () => {
  const mounted = limitsMount({ initialTab: "time-periods" });
  await settled();

  assert.equal(ADMIN_TIME_PERIOD_ABBREVIATIONS.length, 5);
  assert.match(
    mounted.host.innerHTML,
    /the twelve-character guard on these five fields is CUBI&#39;s own storage limit/,
  );
  mounted.fire(
    "input",
    mounted.element([], {
      name: "admin-abbreviation-abbreviationDay",
      dataset: { adminAbbreviation: "abbreviationDay" },
      value: "daysdaysdaysd",
    }),
  );
  mounted.submit("[data-admin-preferences-form]");
  await settled();

  const sent = sentBody(mounted).time_periods as Record<string, unknown>;
  assert.equal((sent.abbreviation_day as string).length, ADMIN_TIME_PERIOD_ABBREVIATION_MAX);
  assert.equal(sent.abbreviation_day, "daysdaysdaysd".slice(0, 12));
  // ADM-004c: the stored abbreviations drive the workspace duration/unit labels; the tab says so.
  assert.match(mounted.host.innerHTML, /label time-unit values in the workspace/);
});

test("the F1 mark is unreachable while the Online Help URL is blank", async () => {
  const mounted = limitsMount({
    groups: { online_help_url: "", online_help_f1_enabled: false },
  });
  await settled();

  // ch. 14 printed p. 108: "If the P6 Professional Online Help URL field is blank, this option is
  // disabled and local help will always launch."
  assert.match(
    mounted.host.innerHTML,
    /<input type="checkbox" name="admin-online-help-f1" data-admin-online-help-f1\s+disabled\s*>/,
  );
  assert.match(mounted.host.innerHTML, /The URL is blank, which p\. 8 makes the way to/);

  // The fake hands the handler a checked box even though the rendered one is disabled, so the
  // protection has to live in the model rather than only in the markup: an F1 mark arriving while
  // the URL is blank is dropped, and the write never gives the route a reason to refuse.
  mounted.fire(
    "change",
    mounted.element([], { name: "admin-online-help-f1", type: "checkbox", checked: true }),
  );
  await tick();
  mounted.submit("[data-admin-preferences-form]");
  await settled();
  assert.equal(sentBody(mounted).online_help_f1_enabled, false);
  assert.equal(mounted.row().online_help_f1_enabled, false);
  assert.doesNotMatch(mounted.host.innerHTML, /Preferences were not saved/);
  assert.match(mounted.host.innerHTML, /Preferences saved/);
  // Still disabled, because nothing was stored to enable it.
  assert.match(
    mounted.host.innerHTML,
    /name="admin-online-help-f1"[^>]*\sdisabled\s*>/,
  );

  // With a URL stored, the mark is reachable and rides on the write as the pair the row holds.
  mounted.fire(
    "input",
    mounted.element([], {
      name: "admin-online-help-url",
      dataset: { adminOnlineHelpUrl: "true" },
      value: "https://help.example.test/v26/",
    }),
  );
  await tick();
  mounted.fire(
    "change",
    mounted.element([], { name: "admin-online-help-f1", type: "checkbox", checked: true }),
  );
  await tick();
  mounted.submit("[data-admin-preferences-form]");
  await settled();

  const body = sentBody(mounted);
  assert.equal(body.online_help_url, "https://help.example.test/v26/");
  assert.equal(body.online_help_f1_enabled, true);
  assert.equal(mounted.row().online_help_f1_enabled, true);
  assert.match(mounted.host.innerHTML, /the server returns online_help_enabled true/);
});

test("a ceiling refusal that names its field is shown with that field's label", async () => {
  const mounted = limitsMount({
    initialTab: "time-periods",
    write: {
      ok: false,
      error: {
        code: "ADMIN_TIME_PERIOD_HOURS_OUT_OF_RANGE",
        retryable: false,
        message_key: "error.request.invalid",
        available_actions: [],
        details: { kind: "hours_per_day", limit: 24, value: 99 },
      },
    },
  });
  await settled();

  mounted.fire(
    "input",
    mounted.element([], {
      name: "admin-time-periods-hoursPerDay",
      dataset: { adminLimit: "time-periods", adminLimitKey: "hoursPerDay" },
      value: "99",
    }),
  );
  mounted.submit("[data-admin-preferences-form]");
  await settled();

  // The route carries the refused field in details.kind, so the dialog marks a box rather than a form.
  assert.match(
    mounted.host.innerHTML,
    /Preferences were not saved \(ADMIN_TIME_PERIOD_HOURS_OUT_OF_RANGE · Hours\/Day\)/,
  );
  // A refusal is not a success dressed up: the stored row and the revision guard stay where the
  // read left them, and the refused number remains visible with its out-of-range mark, which is how
  // the tab says "this ceiling was refused" instead of silently rewriting what was typed.
  assert.equal(mounted.revision(), 1);
  assert.equal((mounted.row().time_periods as Record<string, unknown>).hours_per_day, 8);
  assert.match(
    mounted.host.innerHTML,
    /<input name="admin-time-periods-hoursPerDay"[^>]*data-admin-limit-outside="true"/,
  );
});

test("a runtime that stores no group says so instead of writing zeroes", async () => {
  const mounted = limitsMount({ groups: null });
  await settled();
  mounted.click("id-lengths");
  await tick();

  assert.match(
    mounted.host.innerHTML,
    /ID Lengths are not stored by this runtime, so the tab writes nothing\./,
  );
  assert.doesNotMatch(mounted.host.innerHTML, /data-admin-limit="id-lengths"/);
  assert.equal(mounted.calls.some((call) => call.method === "PUT"), false);

  // An unrelated write of the same row leaves the absent keys out, which the route reads as
  // "unchanged", rather than inventing a ceiling p. 44 never printed.
  mounted.click("preferences");
  await tick();
  mounted.submit("[data-admin-preferences-form]");
  await settled();
  const body = sentBody(mounted);
  assert.equal(body.id_lengths, undefined);
  assert.equal(body.data_limits, undefined);
  assert.equal(body.time_periods, undefined);
  assert.equal(body.online_help_url, undefined);
});

test("a viewer reads the three tabs without a control that could change them", async () => {
  const mounted = limitsMount({ canAdmin: false });
  await settled();

  // One field each tab is defined by, so the loop proves each panel renders its own group read-only.
  for (const [tab, field] of [
    ["id-lengths", "admin-id-lengths-projectId"],
    ["data-limits", "admin-data-limits-epsWbsLevels"],
    ["time-periods", "admin-time-periods-hoursPerDay"],
  ]) {
    mounted.click(tab);
    await tick();
    assert.match(mounted.host.innerHTML, new RegExp(`data-admin-active-tab="${tab}"`));
    assert.match(
      mounted.host.innerHTML,
      new RegExp(`<input name="${field}"[^>]*disabled`),
    );
    assert.doesNotMatch(mounted.host.innerHTML, /<button type="submit"/);
  }
  assert.equal(mounted.calls.some((call) => call.method === "PUT"), false);
  assert.equal(mounted.revision(), 1);
});

test("the Online Help notice says the pair is read, and never that it is ignored", async () => {
  // Witness row 83 (e2e/help-online-preference-v26.mjs) watched the served shell launch the stored
  // URL, so the Administration notice may no longer claim the opposite. The sentence and the shared
  // constant are pinned together; the behaviour itself belongs to the shell's ADM-004b test.
  assert.equal(ONLINE_HELP_DEFAULT_URL, ONLINE_HELP_ORACLE_URL);

  const mounted = limitsMount();
  await settled();
  const hint = /data-admin-online-help-hint[^>]*>([^<]*)</.exec(mounted.host.innerHTML);
  assert.ok(hint, "the preferences tab paints an Online Help notice");
  assert.match(hint[1], /The stored URL is http:\/\/docs\.oracle\.com\/cd\/E63417_01_01\/client_help\//);
  assert.match(hint[1], /The row is read, not merely stored/);
  assert.match(hint[1], /Ctrl\+Alt\+F1 chord launch this URL/);
  assert.match(hint[1], /the shipped Oracle default opens that manual&#39;s topic for the window in focus/);
  assert.match(hint[1], /F1 and Ctrl\+F1 stay inside this workspace unless the switch above is on/);
  assert.match(hint[1], /ADM-004b: workspace-desktop-shell\.ts takes the pair from onlineHelp/);
  // The retired denial, in both of its old spellings, must not come back.
  assert.doesNotMatch(hint[1], /no menu reads it/);
  assert.doesNotMatch(hint[1], /rather than an obeyed preference/);

  // A blank URL swaps the state sentence and keeps the read-path sentence: disabling the row is one
  // of the two effects the sentence claims, so it travels with the blank case, not only the stored one.
  const blank = limitsMount({ groups: { online_help_url: "" } });
  await settled();
  const blankHint = /data-admin-online-help-hint[^>]*>([^<]*)</.exec(blank.host.innerHTML);
  assert.ok(blankHint);
  assert.match(blankHint[1], /The URL is blank, which p\. 8 makes the way to/);
  assert.match(blankHint[1], /the server returns online_help_enabled false/);
  assert.match(blankHint[1], /The row is read, not merely stored/);
  assert.match(blankHint[1], /a blank URL disables the item with a printed reason/);
  assert.doesNotMatch(blankHint[1], /no menu reads it/);
  assert.match(
    blank.host.innerHTML,
    /<input type="checkbox" name="admin-online-help-f1" data-admin-online-help-f1[^>]*disabled/,
  );

  // The Persian half carries the same claim, because the notice is read in that workspace too.
  const persian = limitsMount({ locale: "fa" });
  await settled();
  const faHint = /data-admin-online-help-hint[^>]*>([^<]*)</.exec(persian.host.innerHTML);
  assert.ok(faHint);
  assert.match(faHint[1], /این ردیف خوانده می‌شود، نه فقط ذخیره/);
  assert.match(faHint[1], /کلید Ctrl\+Alt\+F1 همین نشانی را باز می‌کنند/);
  assert.match(faHint[1], / نشانی خالی، گزینه را با دلیلِ چاپ‌شده از کار می‌اندازد/);
  assert.doesNotMatch(faHint[1], /هیچ منویی آن‌ها را نمی‌خواند/);
});

/**
 * ADM-004n: the Admin Preferences dialog's application-wide row.
 *
 * ch. 12 printed p. 3 of 49 (G57535-02) says "Your organization can define a series of application-wide
 * parameters and values that apply to all projects" and "Application administrators use the Admin Preferences
 * dialog box to establish default settings", and G57530-01 §4 printed p. 1 of 7 says the same dialog is open
 * to every user for reading. CUBI stores that row as one more row of `project_administration_preferences`
 * under the reserved `__application__` id (`src/construction_pm/administration_scope.py`), so the client's
 * job - which is what these legs pin - is to reach the second row without ever mistaking it for the first:
 * a distinct form marker, a distinct field-name prefix, a distinct draft, the tier the server named, and the
 * gate the route spends on the write.
 */

/**
 * The organization's row of the same DTO.
 *
 * Every value differs from `preferences()` on purpose - JPY against USD, three decimals against two,
 * a "." separator against none, month 7 against month 1, Sunday against the unset week, 3d against 5d,
 * revision 4 against revision 1 - so a leg can tell which row answered by reading the number off the
 * screen, and a Save that took the wrong guard is visible in `expected_revision` alone.
 */
function applicationPreferences(overrides: Record<string, unknown> = {}): Record<string, unknown> {
  return preferences({
    scope: "application",
    currency: "JPY",
    decimal_places: 3,
    fiscal_year_start_month: 7,
    code_separator: ".",
    week_start_day: "sunday",
    default_activity_duration: "3d",
    revision: 4,
    ...overrides,
  });
}

/** The refusal shape the administration routes answer with (`error.admin.*` on the wire). */
function refused(code: string, details: Record<string, unknown> = {}): ApiResult<unknown> {
  return {
    ok: false,
    error: {
      code,
      retryable: false,
      message_key: "error.admin.conflict",
      available_actions: [],
      details,
    },
  } as unknown as ApiResult<unknown>;
}

test("the preferences DTO carries the tier that answered and refuses a fourth one", () => {
  // ADM-004m's `_preferences_dto(..., scope=...)`: the tier is the server's answer, and the client repeats it.
  assert.equal(parsePreferences(preferences()).scope, "project");
  assert.equal(parsePreferences(preferences({ scope: "project" })).scope, "project");
  assert.equal(parsePreferences(preferences({ scope: "application" })).scope, "application");
  assert.equal(parsePreferences(preferences({ scope: "defaults" })).scope, "defaults");
  // Absent stays project rather than throwing, so a response from before the tier landed still opens the
  // dialog - and a tier that is neither of the three is not a tier the client may invent.
  assert.equal("scope" in parsePreferences(preferences()), true);
  assert.throws(() => parsePreferences(preferences({ scope: "organization" })));
  assert.throws(() => parsePreferences(preferences({ scope: "" })));
});

test("the application-wide read and write travel the reserved path under their own guard", async () => {
  const stub = transport((call) => {
    if (call.method === "GET") {
      assert.equal(call.path, `${BASE}/application-preferences`);
      return { ok: true, data: applicationPreferences() };
    }
    assert.equal(call.method, "PUT");
    assert.equal(call.path, `${BASE}/application-preferences`);
    // One payload builder for both rows (`preferencesBody`), so the shape is the project body's and the
    // path is the only thing that differs - which is exactly what the reserved-row design promises.
    assert.equal((call.body as Record<string, unknown>).currency, "EUR");
    assert.equal((call.body as Record<string, unknown>).expected_revision, 4);
    assert.equal("scope" in (call.body as Record<string, unknown>), false);
    return { ok: true, data: applicationPreferences({ revision: 5 }) };
  });

  const read = await loadApplicationPreferences(stub.transport, context);
  assert.equal(read.ok, true);
  assert.equal(read.data.scope, "application");
  assert.equal(read.data.currency, "JPY");
  assert.equal(read.data.decimalPlaces, 3);

  const saved = await saveApplicationPreferences(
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
    read.data.revision,
  );
  assert.equal(saved.ok, true);
  assert.equal(saved.data.revision, 5);
  assert.equal(stub.calls.length, 2);
});

test("the organization's Save drops the one key its row cannot carry", async () => {
  // The two writes share `preferencesBody` on purpose, and the shared shape is a problem: a parsed record
  // always holds a *string* in `viewCurrency` (an absent §6 column reads as `""`), the builder names the key
  // for any string, and `REFUSED_APPLICATION_FIELDS` (src/construction_pm/administration_api.py:168-170)
  // refuses that key by name on the reserved route - Admin, Currencies is keyed on (tenant, project), so an
  // application-wide row has no list a selection could belong to. Measured on a fresh preview
  // (D:/Temp/adm004n/view_currency_probe.py): the dialog's body answered 400, the same body without the key
  // answered 200 at revision 1, and the project route accepted the identical body at 200. The client legs
  // above could not see this because a fake transport echoes the body it is handed instead of applying the
  // route's rule, which is what the served witness is for.
  const mounted = generalMount({}, null, undefined, "en");
  await settled();
  // Both forms of the same dialog are submitted, because the claim is about the two bodies: the draft the
  // organization's Save sends is the one `inputFrom` built from the read row, which is exactly where the
  // `""` view currency comes from.
  mounted.submit("[data-admin-preferences-form]");
  await settled();
  mounted.click("application-preferences");
  await settled();
  mounted.submit("[data-admin-application-preferences-form]");
  await settled();

  const put = mounted.calls.filter((call) => call.method === "PUT");
  const project = put.find((call) => call.path === `${BASE}/preferences`)?.body as
    | Record<string, unknown>
    | undefined;
  const application = put.find((call) => call.path.endsWith("/application-preferences"))?.body as
    | Record<string, unknown>
    | undefined;
  assert.ok(
    project && application,
    `the two rows were not both written: ${JSON.stringify(put.map((call) => call.path))}`,
  );
  // The project write still names it: clearing a project's view currency is an edit that route understands.
  assert.equal("view_currency" in project, true);
  assert.equal("view_currency" in application, false);
  // Dropping that one key is the only difference between the payloads, so this is not the organization's
  // write quietly becoming a smaller request: same guard, no invented tier, the row's own General values.
  assert.equal(
    JSON.stringify(Object.keys(project).filter((key) => key !== "view_currency").sort()),
    JSON.stringify(Object.keys(application).sort()),
  );
  assert.equal(application.expected_revision, 4);
  assert.equal(project.expected_revision, 1);
  assert.equal("scope" in application, false);
  assert.equal(application.currency, "JPY");
  assert.equal(application.decimal_places, 3);
});

test("the organization's row is its own tab in the Admin Preferences dialog", async () => {
  for (const locale of ["en", "fa"] as const) {
    const mounted = generalMount({}, null, undefined, locale);
    await settled();
    // One button per printed tab (ch. 12 printed p. 3), next to the project's own Preferences tab.
    assert.match(mounted.host.innerHTML, /data-admin-tab="preferences"/);
    assert.match(mounted.host.innerHTML, /data-admin-tab="application-preferences"/);
    assert.match(
      mounted.host.innerHTML,
      locale === "en" ? /Application-Wide Defaults/ : /تنظیمات سراسری سازمان/,
    );
  }
});

test("the Application-Wide Defaults tab paints the organization's row, not the project's", async () => {
  const mounted = generalMount({}, null, undefined, "en");
  await settled();
  // The read is lazy: opening the dialog on the project tab costs no application-wide request.
  assert.equal(
    mounted.calls.some((call) => call.path.endsWith("/application-preferences")),
    false,
  );

  mounted.click("application-preferences");
  await settled();
  const html = mounted.host.innerHTML;
  assert.equal(
    mounted.calls.some((call) => call.method === "GET" && call.path.endsWith("/application-preferences")),
    true,
  );
  assert.match(html, /<form data-admin-application-preferences-form/);
  assert.doesNotMatch(html, /data-admin-preferences-form/);
  // The dialog's eight General settings - nine inputs - wearing the organization's numbers.
  assert.match(html, /<input name="admin-app-currency" maxlength="3" value="JPY"/);
  assert.match(html, /<option value="3" selected>3<\/option>/);
  assert.match(html, /<option value="7" selected>Month 7<\/option>/);
  assert.match(html, /<input name="admin-app-code-separator" maxlength="1" size="3" value="\."/);
  assert.match(html, /<option value="sunday" selected>Sunday<\/option>/);
  assert.match(html, /<input name="admin-app-activity-duration"[^>]*value="3"/);
  // The controls only the project row has stay on the project tab.
  assert.doesNotMatch(html, /name="admin-password-policy"/);
  assert.doesNotMatch(html, /name="admin-invalid-document-types"/);
  assert.doesNotMatch(html, /data-admin-summarize-section/);
  // Its own guard, from its own row: the project's revision is 1, the organization's is 4.
  assert.match(html, /data-admin-application-preferences-meta[^]*Revision 4/);
  assert.match(html, /data-admin-application-scope[^]*These are the organization&#39;s application-wide row/);
  // The banner speaks as the organization's own tab, not as the project looking up. The sentence the project
  // tab uses for the same tier is a true statement *there* and a wrong one here, and the served walk is what
  // caught the dialog borrowing it (adm004n scenario 04): the tab that had just been written introduced itself
  // as a project that had never been written.
  assert.doesNotMatch(html, /This project has no Admin Preferences row of its own/);
  assert.match(html, /data-admin-application-hint[^]*administration_scope.py/);
});

test("the organization's banner names the tier its own row answered", async () => {
  // The project tab's `scopeNotice` answers a question a project asks ("is this mine or the
  // organization's?"). The organization tab has no such question, so it needs its own three sentences -
  // and the served walk is what caught the tab borrowing the wrong set.
  const noRow = generalMount({}, null, undefined, "en", {
    read: { ok: true, data: applicationPreferences({ scope: "defaults", revision: 0 }) },
  });
  await settled();
  noRow.click("application-preferences");
  await settled();
  const fresh = noRow.host.innerHTML;
  assert.match(fresh, /data-admin-application-scope[^]*The organization has no application-wide row yet/);
  assert.doesNotMatch(fresh, /These are the organization&#39;s application-wide row/);

  const namedRow = generalMount({}, null, undefined, "en", {
    read: { ok: true, data: applicationPreferences({ scope: "application" }) },
  });
  await settled();
  namedRow.click("application-preferences");
  await settled();
  assert.match(
    namedRow.host.innerHTML,
    /data-admin-application-scope[^]*These are the organization&#39;s application-wide row/,
  );

  // An older runtime answers the reserved route without a tier at all. The tab must then say what it is
  // holding rather than claim the organization has no row, which is the one thing a `defaults`-less read
  // cannot prove.
  const untyped = applicationPreferences();
  delete untyped.scope;
  const legacy = generalMount({}, null, undefined, "en", { read: { ok: true, data: untyped } });
  await settled();
  legacy.click("application-preferences");
  await settled();
  const legacyHtml = legacy.host.innerHTML;
  assert.match(legacyHtml, /data-admin-application-scope[^]*without naming its tier/);
  assert.doesNotMatch(legacyHtml, /has no application-wide row yet/);

  const persian = generalMount({}, null, undefined, "fa", {
    read: { ok: true, data: applicationPreferences({ scope: "defaults", revision: 0 }) },
  });
  await settled();
  persian.click("application-preferences");
  await settled();
  assert.match(persian.host.innerHTML, /data-admin-application-scope[^]*سازمان هنوز ردیف سراسری ندارد/);
});

test("saving the organization tab writes that row and never the project row", async () => {
  const mounted = generalMount({}, null, undefined, "en");
  await settled();
  mounted.click("application-preferences");
  await settled();
  mounted.submit("[data-admin-application-preferences-form]");
  await settled();

  const put = mounted.calls.filter(
    (call) => call.method === "PUT" && call.path.endsWith("/application-preferences"),
  );
  assert.equal(put.length, 1);
  const body = put[0].body as Record<string, unknown>;
  assert.equal(body.expected_revision, 4);
  assert.equal(body.currency, "JPY");
  // The project row is not written by this Save, whatever its own guard currently reads.
  assert.equal(
    mounted.calls.filter((call) => call.method === "PUT" && call.path === `${BASE}/preferences`).length,
    0,
  );
  // The reply is the stored row, so the dialog shows the revision it just created (4 -> 5) and the tier.
  assert.match(mounted.host.innerHTML, /Revision 5/);
  assert.match(mounted.host.innerHTML, /Application-wide defaults saved/);
  // The organization row is what a project without a row resolves to, so the project tab is re-read,
  // and the resolver - not the client - decides what it now says.
  assert.equal(
    mounted.calls.filter((call) => call.method === "GET" && call.path === `${BASE}/preferences`).length,
    2,
  );
});

test("each form drafts its own row, so a keystroke cannot cross between them", async () => {
  const mounted = generalMount({}, null, undefined, "en");
  await settled();
  mounted.click("application-preferences");
  await settled();

  // Typed into the application form: the pipe belongs to the organization's draft. The name is read out of
  // the markup the product wrote rather than invented here, because the whole cross-talk guard rests on the
  // two forms naming the same eight controls differently - a leg that typed a name the page never rendered
  // would pass even if the prefix had quietly been dropped.
  const appName = /<input name="(admin-app-[a-z-]+)"/.exec(mounted.host.innerHTML)?.[1];
  assert.ok(appName, "the organization form names its controls apart from the project form's");
  assert.notEqual(appName, "admin-code-separator");
  mounted.fire("input", mounted.element([], { name: "admin-app-code-separator", value: "|" }));
  mounted.submit("[data-admin-application-preferences-form]");
  await settled();
  const appPut = mounted.calls.find(
    (call) => call.method === "PUT" && call.path.endsWith("/application-preferences"),
  );
  assert.ok(appPut);
  assert.equal((appPut.body as Record<string, unknown>).code_separator, "|");
  // The currency it travels beside is the organization's, so the payload is one row through and through.
  assert.equal((appPut.body as Record<string, unknown>).currency, "JPY");

  // Typed into the project form: the slash belongs to the project's draft, and the organization stays put.
  mounted.click("preferences");
  await settled();
  mounted.fire("input", mounted.element([], { name: "admin-code-separator", value: "/" }));
  mounted.submit("[data-admin-preferences-form]");
  await settled();
  const projectPuts = mounted.calls.filter(
    (call) => call.method === "PUT" && call.path === `${BASE}/preferences`,
  );
  assert.equal(projectPuts.length, 1);
  assert.equal((projectPuts[0].body as Record<string, unknown>).code_separator, "/");
  assert.equal((projectPuts[0].body as Record<string, unknown>).currency, "USD");
  assert.equal(
    mounted.calls.filter((call) => call.method === "PUT" && call.path.endsWith("/application-preferences"))
      .length,
    1,
  );
});

test("the Preferences tab says when its numbers come from the organization", async () => {
  const inherited = generalMount({ scope: "application" }, null, undefined, "en");
  await settled();
  assert.match(inherited.host.innerHTML, /data-admin-preferences-scope/);
  assert.match(
    inherited.host.innerHTML,
    /no Admin Preferences row of its own, so the values shown come from the organization/,
  );
  // The shipped project sentence is still there when the project answers for itself.
  const own = generalMount({}, null, undefined, "en");
  await settled();
  assert.match(own.host.innerHTML, /data-admin-preferences-scope/);
  assert.match(own.host.innerHTML, /come from this project/);
  assert.doesNotMatch(own.host.innerHTML, /no Admin Preferences row of its own/);
});

test("an organization row nobody wrote yet reads as CUBI ships it", async () => {
  // A fresh installation has no `__application__` row: `administration_scope.py` answers
  // `scope: "defaults"`, which is the printed page's "check the defaults that have been defined"
  // (ch. 12 printed p. 3) rather than an error.
  const mounted = generalMount({}, null, undefined, "en", {
    read: { ok: true, data: applicationPreferences({ scope: "defaults", revision: 0 }) },
  });
  await settled();
  mounted.click("application-preferences");
  await settled();
  assert.match(mounted.host.innerHTML, /<form data-admin-application-preferences-form/);
  assert.match(mounted.host.innerHTML, /the defaults CUBI ships/);
  assert.match(mounted.host.innerHTML, /Revision 0/);
  // The guard the write carries is that same tier's revision, so the first Save creates the row.
  mounted.submit("[data-admin-application-preferences-form]");
  await settled();
  const put = mounted.calls.find(
    (call) => call.method === "PUT" && call.path.endsWith("/application-preferences"),
  );
  assert.ok(put);
  assert.equal((put.body as Record<string, unknown>).expected_revision, 0);
});

test("a viewer reads the organization row with no control that could change it", async () => {
  const mounted = generalMount({}, null, undefined, "en", null, false);
  await settled();
  mounted.click("application-preferences");
  await settled();
  const html = mounted.host.innerHTML;
  // G57530-01 §4 printed p. 1 of 7: the settings are open to be seen, the edit is the named privilege.
  assert.match(html, /<form data-admin-application-preferences-form/);
  assert.match(html, /<input name="admin-app-currency" maxlength="3" value="JPY" disabled/);
  assert.match(html, /<select name="admin-app-decimals" disabled/);
  assert.doesNotMatch(html, /Save application-wide defaults/);
  assert.doesNotMatch(html, /ذخیرهٔ تنظیمات سراسری/);
  // Even a submit that reaches the page writes nothing: the gate is the route's, and the form obeys it.
  mounted.submit("[data-admin-application-preferences-form]");
  await settled();
  assert.equal(
    mounted.calls.filter((call) => call.method === "PUT").length,
    0,
  );
});

test("a runtime without the application-wide route says so and keeps the dialog open", async () => {
  const mounted = generalMount({}, null, undefined, "en", {
    read: refused("ADMIN_APPLICATION_PREFERENCES_UNAVAILABLE"),
  });
  await settled();
  mounted.click("application-preferences");
  await settled();
  assert.match(mounted.host.innerHTML, /data-admin-application-error/);
  assert.match(mounted.host.innerHTML, /ADMIN_APPLICATION_PREFERENCES_UNAVAILABLE/);
  assert.match(mounted.host.innerHTML, /data-admin-action="reload-application-preferences"/);
  // The other tabs are unaffected: the read is lazy precisely so an older runtime cannot blank them.
  mounted.click("preferences");
  await settled();
  assert.match(mounted.host.innerHTML, /<form data-admin-preferences-form/);
  assert.doesNotMatch(mounted.host.innerHTML, /data-admin-application-error/);
  // The retry button re-asks, so the tab recovers without reopening the dialog.
  mounted.fire(
    "click",
    mounted.element(["[data-admin-action]"], {
      dataset: { adminAction: "reload-application-preferences" },
    }),
  );
  await settled();
  assert.equal(
    mounted.calls.filter((call) => call.path.endsWith("/application-preferences")).length,
    2,
  );
});

test("a refused application-wide write names the refusal and keeps the row it read", async () => {
  const mounted = generalMount({}, null, undefined, "en", {
    write: refused("ADMIN_PERMISSION_DENIED"),
  });
  await settled();
  mounted.click("application-preferences");
  await settled();
  mounted.fire("input", mounted.element([], { name: "admin-app-code-separator", value: "|" }));
  mounted.submit("[data-admin-application-preferences-form]");
  await settled();
  assert.match(mounted.host.innerHTML, /data-admin-notice[^]*Application-wide defaults were not saved/);
  assert.match(mounted.host.innerHTML, /ADMIN_PERMISSION_DENIED/);
  // The stored row stands, so the guard the dialog will send next is still the one the server holds.
  assert.match(mounted.host.innerHTML, /data-admin-application-preferences-meta[^]*Revision 4/);
  // A plain refusal is not a revision conflict, so it does not spend a reload.
  assert.equal(
    mounted.calls.filter((call) => call.path.endsWith("/application-preferences")).length,
    2,
  );
});

test("a stale revision on the organization row reloads that row", async () => {
  const mounted = generalMount({}, null, undefined, "en", {
    write: refused("ADMIN_PREFERENCES_REVISION_CONFLICT"),
  });
  await settled();
  mounted.click("application-preferences");
  await settled();
  mounted.submit("[data-admin-application-preferences-form]");
  await settled();
  assert.match(mounted.host.innerHTML, /ADMIN_PREFERENCES_REVISION_CONFLICT/);
  // The conflict is answered the way the project tab answers it: re-read the row that refused, and the
  // next Save carries the revision that came back instead of failing twice for the same stale guard.
  const appReads = mounted.calls.filter(
    (call) => call.method === "GET" && call.path.endsWith("/application-preferences"),
  );
  assert.equal(appReads.length, 2);
  assert.match(mounted.host.innerHTML, /data-admin-application-preferences-meta[^]*Revision 4/);
});

test("the dialog dispatches its two preferences forms by two distinct markers", () => {
  // The unit's own guardrail, pinned as a source census rather than an HTML match: the submit handler picks
  // the row by `form.matches(...)`, so if the organization's form ever carried the project's marker its Save
  // would run through `savePreferences` and write the project row while the dialog said the organization's
  // defaults were saved. A rendered-HTML leg cannot catch that on its own here, because the fake host answers
  // `matches` from the selector the leg handed it, not from the markup the product wrote - so the two
  // selectors the dispatch reads are compared directly.
  const source = readFileSync(new URL("./workspace-administration.ts", import.meta.url), "utf8");
  const marks = [...source.matchAll(/form\.matches\("\[(data-admin-[a-z-]*preferences-form)\]"\)/g)].map(
    (row) => row[1],
  );
  assert.equal(marks.length, 2, `the preferences dispatch reads ${marks.length} markers: ${marks}`);
  assert.deepEqual([...new Set(marks)].sort(), [
    "data-admin-application-preferences-form",
    "data-admin-preferences-form",
  ]);
  // And the payload builder is still one function, not a second preferences engine.
  const bodies = [...source.matchAll(/^function preferencesBody\(/gm)];
  assert.equal(bodies.length, 1);
  assert.equal(
    [...source.matchAll(/preferencesBody\(input, expectedRevision\)/g)].length,
    2,
    "both rows must build their body from the one builder",
  );
});

test("every tab the dialog paints is one the shell can carry across a rebuild", () => {
  // Saving either preferences row runs `onPreferencesSaved`, and main.ts rebuilds the window to re-read the
  // cached default-duration and Online Help reads. It hands the dialog back the tab the administrator stood
  // on, but only if that tab is in `ADMIN_TAB_KEYS` (main.ts:866-895) - a key outside the set silently drops
  // them to Preferences, which is how the organization's row would have been lost here. The census reads the
  // two files as the shell does, so the next tab added to one side has to be named on the other.
  const main = readFileSync(new URL("./main.ts", import.meta.url), "utf8");
  const block = /const ADMIN_TAB_KEYS = new Set<string>\(\[([\s\S]*?)\]\);/.exec(main);
  assert.ok(block, "main.ts must keep the tab-carry set the rebuild reads");
  const carried = new Set((block[1].match(/"([^"]+)"/g) ?? []).map((name) => name.slice(1, -1)));

  const product = readFileSync(new URL("./workspace-administration.ts", import.meta.url), "utf8");
  const strip = /const tabs: Array<\[AdminTab, string, string\]> = \[([\s\S]*?)\n    \];/.exec(product);
  assert.ok(strip, "the dialog must build its tab strip from one list");
  const painted = new Set(
    [...strip[1].matchAll(/^\s*\["([^"]+)",/gm)].map((row) => row[1]),
  );
  assert.ok(painted.size >= 19, `the dialog painted only ${painted.size} tabs`);
  for (const tab of painted) {
    assert.equal(carried.has(tab), true, `the shell drops the ${tab} tab on a rebuild`);
  }
  assert.deepEqual([...carried].filter((key) => !painted.has(key)), []);
});

test("the repaint that rebuilds the window recaptures the tab it is about to lose", () => {
  // The census above proves the shell is willing to carry the organization's tab. It cannot prove the carry
  // survives two rebuilds: `renderApp` builds a fresh empty host for the window on every render
  // (workspace-view.ts:5763), the mount spends `pendingAdminTab` and clears it (main.ts:8268), and a
  // preferences write queues two independent background reads (main.ts:8248, :8262) that each repaint the
  // workspace through `renderAppPreservingDrafts`. Measured in the served browser, the first repaint reopened
  // the window on the administrator's tab and the second dropped them to Preferences with their confirmation
  // line gone (apps/web/e2e/adm004n-application-wide-prefs-v26.mjs scenario 02, run 18, bodies
  // ["application-preferences", "preferences"]). No fake-host leg can watch two rebuilds: the dialog is
  // mounted once per call in this file, which is exactly the blind spot the served walk exists to close.
  //
  // #2748 landed the carrier that answers this on main while ADM-004n was in review, and it re-answers the
  // question on every repaint instead of once, so this unit's own duplicate DOM read was dropped in its
  // favour. What this leg therefore pins is the seam between the two units rather than a second implementation:
  // the carrier has to be asked from the repaint path before the node is replaced, it has to be able to name
  // this tab, and the tab has to stay readable off the window node for the witness that proves it survived.
  const main = readFileSync(new URL("./main.ts", import.meta.url), "utf8");
  const repaint = /function renderAppPreservingDrafts\([\s\S]*?\n\}/.exec(main);
  assert.ok(repaint, "main.ts must keep the repaint that preserves what the administrator was looking at");
  const body = repaint[0];
  assert.match(
    body,
    /preserveAdminTabAcrossRender\(container\);/,
    "every repaint must ask which tab is open, not only the write path",
  );
  assert.ok(
    body.indexOf("preserveAdminTabAcrossRender(container);") < body.indexOf("renderApp(container, state,"),
    "the tab must be read before renderApp replaces the window it is standing in",
  );
  assert.doesNotMatch(
    body,
    /\?\.dataset\?\.adminTab/,
    "one carrier answers the question, so the repaint must not keep a second read of its own",
  );
  const carrier = /function openAdminTabOf\([\s\S]*?\n\}/.exec(main);
  assert.ok(carrier, "main.ts must keep one place that answers which administration tab is open");
  assert.match(carrier[0], /ADMIN_TAB_KEYS\.has\(tab\)/, "the carrier must carry only tabs the dialog paints");
  // ADM-004n's own half, kept on purpose: a served sampler can read a DOM fact and cannot read this module's
  // memory, so the window node carries the tab the dialog is on - loading gap included, which is the stretch
  // where a body-only read comes back empty and the administrator would otherwise look at Preferences.
  const product = readFileSync(new URL("./workspace-administration.ts", import.meta.url), "utf8");
  const render = /function render\(\): void \{([\s\S]*?)\n  \}/.exec(product);
  assert.ok(render, "the dialog must keep one render function");
  const painted = render[1].indexOf("host.dataset.adminTab = state.tab;");
  assert.ok(painted >= 0, "the window node must carry the tab the dialog is on");
  assert.ok(
    painted < render[1].indexOf('if (state.status === "loading")'),
    "the window node must carry the tab before the loading branch returns, or the gap this fixes is back",
  );
  // The one-shot clear stays: the carrier re-answers it on the next repaint, and a tab that outlived the
  // window would be forced onto a mount the administrator asks for afresh.
  assert.match(main, /mountWorkspaceAdministrationPage\(administrationPage,[\s\S]*?\n    pendingAdminTab = null;/,
    "the mount must still spend the carried tab it was handed");
});
