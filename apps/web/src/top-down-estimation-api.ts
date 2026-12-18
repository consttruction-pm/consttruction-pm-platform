/**
 * Typed client for the Top Down Estimation family (`p6-top-down-estimation.v1`).
 *
 * Namespace: `/api/projects/<project>/p6/top-down-estimation`, served by
 * `src/construction_pm/http/top_down_estimation_routes.py` over
 * `src/construction_pm/top_down_estimation_application.py`. The arithmetic lives in
 * `src/construction_pm/top_down_estimation.py`; this file is the browser's reading of the answers
 * that engine gives, never a second opinion about them. A document the server did not send stops
 * here as `INVALID_TOP_DOWN_ESTIMATION_RESPONSE` instead of rendering as a blank cell, and no
 * number in this file is computed: the Estimated Units, Adjusted Units, UFP, TDI, VAF and every
 * distributed figure arrive from the server and are displayed as they arrived.
 *
 * Help basis (Oracle Primavera P6 Professional Help v26, G57535-02):
 *   - Ch.11 "Performing Top-down Estimation (P6 Professional Only)", printed "Page 27 of 31" — the
 *     two guarantees the receipt states: "Completed activities, that is activities with remaining
 *     units equal to zero, are not affected by top-down estimation" and "Top-down estimations do not
 *     affect project expenses".
 *   - Ch.11, printed "Page 28 of 31" — the prior-experience procedure (labor/nonlabor, the WBS
 *     browse, the resource browse, Estimated Units, the Apply adjustment checkbox, Save As, Apply
 *     with its Yes click) and the function-point procedure with its two sub-dialogs.
 *   - Ch.11, printed "Page 29 of 31" — "P6 Professional also maintains a history of saved top-down
 *     estimations", and the one privilege box: "Add/Edit Activities Except Relationships".
 *   - Ch.14 "Top Down Estimation dialog box", printed "Page 176 of 187" — the three groups
 *     (Resource Units to Estimate, Activities to Estimate, Estimation Method) and the four buttons
 *     (Close, Apply, Save As, History).
 *   - Ch.14 "Function Point Estimation dialog box", printed "Page 70 of 187" — UFP, TDI,
 *     "VAF =0.65 + (0.01 * Total Degree of Influence (TDI))", Average Productivity, and Estimated
 *     Units as the product of the last two; plus the Data and Transactions and System
 *     Characteristics dialog references (printed "Page 69 of 187" and "Page 70 of 187").
 *   - Ch.14 Estimation History dialog box, General and Detail tabs — the six columns the history
 *     list shows and the Details section that "is blank for estimates that use the Prior
 *     Experience method".
 *
 * Four wire facts the window depends on, stated so the UI cannot drift:
 *
 * 1. A plan is an answer, not arithmetic done here: `POST /plan` returns the same allocation
 *    document `POST /apply` writes, with the exclusions named and `cost_written: false`. The dialog
 *    can only Apply the estimate the controls still describe, which is what
 *    :func:`topDownPlanIsCurrent` measures.
 * 2. Apply needs the Yes click on the wire: the body carries `confirm: "yes"`, and without it the
 *    router answers 409 `TOP_DOWN_CONFIRMATION_REQUIRED`. That is why the confirmation is two
 *    clicks in this window and not a `window.confirm`.
 * 3. A saved record is flat: the Save As answer, the History row and the opened record all carry
 *    the same :type:`TopDownEstimateRecord` fields, and an applied record adds `applied_at` and
 *    `apply_count`. The Detail tab's figures are `details`, which is `{}` for Prior Experience.
 * 4. History ▸ Apply re-plans: the receipt answers with the live `rows` and keeps the stored
 *    distribution beside them as `stored_plan`, because Help applies "a previously saved
 *    top-down estimate" to the project as it stands, not to the numbers recorded at save time.
 */
import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";

export const TOP_DOWN_ESTIMATION_API_VERSION = "p6-top-down-estimation.v1" as const;

export const TOP_DOWN_LIST_LIMIT_DEFAULT = 50;
export const TOP_DOWN_LIST_LIMIT_MAX = 200;

export type TopDownResourceClass = "labor" | "nonlabor" | "material";
export type TopDownMethod = "prior_experience" | "function_point";
export type TopDownWeightScopeKind = "wbs" | "activity";
export type TopDownElement = "ILF" | "EIF" | "EI" | "EO" | "EQ";
export type TopDownComplexity = "low" | "average" | "high";
export type TopDownValueSource = "calculated" | "entered";

/** Every code this family can put on the wire, transport refusals included. */
export type TopDownEstimationErrorCode =
  // the engine's own vocabulary
  | "ALLOCATION_TOTAL_MISMATCH"
  | "ESTIMATE_NAME_REQUIRED"
  | "ESTIMATE_NAME_TOO_LONG"
  | "ESTIMATION_WEIGHT_MISSING"
  | "FUNCTION_POINT_NOT_USED_BY_METHOD"
  | "FUNCTION_POINT_VALUES_REQUIRED"
  | "MATERIAL_RESOURCE_REQUIRED"
  | "NO_ACTIVITIES_IN_SCOPE"
  | "SYSTEM_CHARACTERISTICS_INCOMPLETE"
  | "WEIGHT_TOTAL_ZERO"
  // The engine's field validators raise ``INVALID_<FIELD>`` for whatever they were handed, so that
  // family is a shape rather than a list: INVALID_WEIGHT for an empty Estimated Weight row,
  // INVALID_ESTIMATE_FIELD for a name the estimate does not have, INVALID_TDI for a non-number.
  | `INVALID_${string}`
  // the boundary's own refusals
  | "TOP_DOWN_BODY_INVALID"
  | "TOP_DOWN_FIELD_UNKNOWN"
  | "TOP_DOWN_LIMIT_INVALID"
  | "TOP_DOWN_WEIGHT_ROW_INVALID"
  | "TOP_DOWN_WEIGHT_SCOPE_KIND_INVALID"
  | "TOP_DOWN_WEIGHTS_EMPTY"
  | "TOP_DOWN_UFP_MISSING"
  | "TOP_DOWN_TDI_MISSING"
  | "TOP_DOWN_ESTIMATE_NOT_FOUND"
  | "TOP_DOWN_RESOURCE_NOT_FOUND"
  | "TOP_DOWN_WBS_NOT_FOUND"
  | "TOP_DOWN_WEIGHT_TARGET_UNKNOWN"
  | "TOP_DOWN_CONFIRMATION_REQUIRED"
  | "TOP_DOWN_COST_COLUMN_MOVED"
  | "TOP_DOWN_APPLY_WRITE_FAILED"
  | "TOP_DOWN_NO_ELIGIBLE_ACTIVITIES"
  | "TOP_DOWN_WRITE_NOT_AUTHORIZED"
  | "INVALID_TOP_DOWN_ESTIMATION_RESPONSE"
  | "SESSION_REQUIRED"
  | "AUTHORIZATION_DENIED"
  | "PRIVILEGE_DENIED"
  | "MODULE_ACCESS_DENIED"
  | "CROSS_SCOPE_ACCESS"
  | "METHOD_NOT_ALLOWED"
  | "REQUEST_BODY_INVALID";

/** What one Apply writes, stated per assignment so a row can be pointed at its own number. */
export type TopDownPlanRow = Readonly<{
  activity_id: string;
  assignment_id: string;
  assignment_split_basis: string;
  cost_written: boolean;
  cost_columns_unchanged: boolean | null;
  estimated_weight: string | null;
  // The router states a cost column as null when the assignment carries no cost, which is the
  // normal state of an assignment created without expenses. Ch.11's holding is that top-down
  // estimation leaves both columns where they were, so the client has to be able to read "none".
  planned_cost: string | null;
  remaining_cost: string | null;
  remaining_units_after: string;
  remaining_units_before: string;
  remaining_units_source: string;
  remaining_units_stored: string | null;
  resource_class: string;
  resource_id: string;
  status: string;
  unit: string | null;
  wbs_estimated_weight: string | null;
  wbs_id: string;
}>;

/** One activity's total across its assignments in the chosen scope (the Detail tab's table). */
export type TopDownActivityTotal = Readonly<{
  activity_id: string;
  estimated_weight: string | null;
  remaining_units_after: string;
  remaining_units_before: string;
  wbs_id: string;
}>;

/** An assignment Help's exclusion rule kept out of the estimate, with the sentence behind it. */
export type TopDownExclusion = Readonly<{
  activity_id: string;
  help: string;
  reason: string;
  remaining_units: string;
  status: string;
  wbs_id: string;
}>;

export type TopDownPlan = Readonly<{
  activities: number;
  activity_totals: readonly TopDownActivityTotal[];
  contract_version: string;
  cost_written: boolean;
  excluded: readonly TopDownExclusion[];
  rows: readonly TopDownPlanRow[];
  total_units: string;
}>;

/** The estimate the server read off the request, as the dialog's own fields. */
export type TopDownEstimateEcho = Readonly<{
  adjusted_units: string;
  adjustment_percent: string | null;
  apply_adjustment: boolean;
  function_points: TopDownFunctionPointRow | null;
  method: TopDownMethod;
  resource_class: TopDownResourceClass;
  resource_id: string | null;
  units: string;
  wbs_id: string;
}>;

/** The six figures the Function Point Estimation dialog box displays. */
export type TopDownFunctionPointRow = Readonly<{
  // Ch.11 types the productivity at step 11, after the two Calculate buttons have answered, so
  // both figures the product needs it for are stated as null until it is entered.
  average_productivity: string | null;
  estimated_units: string | null;
  final_adjusted_function_points: string;
  tdi: number;
  ufp: string;
  value_adjustment_factor: string;
  // Only the POST /function-points answer says how each figure arrived.
  characteristics_counted: number | null;
  tdi_source: TopDownValueSource | null;
  ufp_source: TopDownValueSource | null;
}>;

export type TopDownElementCounts = Readonly<{
  counts: Readonly<Record<TopDownComplexity, number>>;
  element_type: TopDownElement;
  label: string;
  points: string;
  weights: Readonly<Record<TopDownComplexity, string>>;
}>;

export type TopDownCharacteristicScore = Readonly<{
  characteristic: string;
  value: number;
  value_description: string;
}>;

/** The answer to either Calculate button. */
export type TopDownFunctionPoints = Readonly<{
  contract_version: string;
  data_and_transactions: readonly TopDownElementCounts[];
  function_points: TopDownFunctionPointRow;
  system_characteristics: readonly TopDownCharacteristicScore[];
}>;

/** One General-tab row, and the document Save As / the opened record answer with. */
export type TopDownEstimateRecord = Readonly<{
  adjusted_units: string;
  adjustment: string | null;
  applied_at: string | null;
  apply_count: number;
  assumptions: string;
  cost_written: boolean | null;
  date: string;
  details: Readonly<Record<string, string | number>>;
  estimation_id: string;
  method: TopDownMethod;
  method_label: string;
  name: string;
  notes: string;
  plan: TopDownPlan | null;
  resource_class: TopDownResourceClass;
  resource_id: string | null;
  total_activities: number;
  units: string;
  wbs_id: string;
}>;

/** What one Apply wrote. `stored_plan` is only on a History ▸ Apply receipt. */
export type TopDownReceipt = Readonly<{
  activities_updated: number;
  activity_totals: readonly TopDownActivityTotal[];
  applied: boolean;
  applied_at: string | null;
  apply_count: number;
  assignments_updated: number;
  contract_version: string;
  cost_help: string;
  cost_written: boolean;
  estimate: TopDownEstimateEcho;
  estimation_id: string;
  excluded: readonly TopDownExclusion[];
  from_history: boolean;
  name: string;
  rows: readonly TopDownPlanRow[];
  stored_plan: TopDownPlan | null;
  total_units: string;
}>;

export type TopDownWbsOption = Readonly<{
  activities: number;
  code: string;
  is_root: boolean;
  name: string;
  parent_wbs_id: string | null;
  sequence_number: number;
  wbs_id: string;
  weight: string | null;
}>;

export type TopDownResourceOption = Readonly<{
  name: string;
  resource_id: string;
  resource_type: string;
  unit_of_measure: string | null;
}>;

/** The dialog's own row: what is selected, how much is there, and which box governs the write. */
export type TopDownRow = Readonly<{
  contract_version: string;
  current_units: string;
  eligible_activities: number;
  methods: readonly string[];
  privilege: TopDownPrivilege;
  resource: TopDownResourceOption | null;
  resource_classes: readonly string[];
  resource_options: readonly TopDownResourceOption[];
  selected_wbs: Readonly<{
    code: string;
    elements_in_scope: number;
    name: string;
    total_activities: number;
    wbs_id: string;
  }>;
  units_by_class: Readonly<Record<string, string>>;
  wbs_options: readonly TopDownWbsOption[];
  weights_recorded: Readonly<{ activity: number; wbs: number }>;
}>;

export type TopDownPrivilege = Readonly<{ help: string; key: string }>;

/** The estimation weights the project carries, which Ch.11 makes a precondition. */
export type TopDownWeightRow = Readonly<{
  scope_id: string;
  scope_kind: TopDownWeightScopeKind;
  scope_kind_label_en: string;
  scope_kind_label_fa: string;
  updated_at: string;
  weight: string;
}>;

export type TopDownWeights = Readonly<{
  contract_version: string;
  help: string;
  scope_kinds: readonly string[];
  weights: readonly TopDownWeightRow[];
}>;

export type TopDownWeightWrite = Readonly<{
  contract_version: string;
  updated: number;
  weights: readonly TopDownWeightRow[];
  deleted?: undefined;
}>;

export type TopDownWeightDelete = Readonly<{
  contract_version: string;
  deleted: boolean;
  scope_id: string;
  scope_kind: TopDownWeightScopeKind;
  updated?: undefined;
}>;

export type TopDownHistory = Readonly<{
  contract_version: string;
  estimates: readonly TopDownEstimateRecord[];
  limit: number;
  max_limit: number;
}>;

/** The vocabularies the window is built from, and the basis for anything Help omits. */
export type TopDownCatalogue = Readonly<{
  characteristics_basis: string;
  complexity_levels: readonly TopDownComplexity[];
  contract_version: string;
  function_point_element_types: readonly {
    key: TopDownElement;
    label: string;
    weights: Readonly<Record<TopDownComplexity, string>>;
  }[];
  locale: string;
  methods: readonly {
    carries_details: boolean;
    key: TopDownMethod;
    label_en: string;
    label_fa: string;
  }[];
  resource_classes: readonly {
    key: TopDownResourceClass;
    label_en: string;
    label_fa: string;
    resource_required: boolean;
  }[];
  rules: Readonly<Record<string, string>>;
  system_characteristics: readonly {
    characteristic: string;
    values: readonly { description: string; value: number }[];
  }[];
}>;

export type TopDownEstimateBody = Readonly<{
  adjustment_percent?: string | number | null;
  function_points?: Readonly<{
    average_productivity: string | number;
    tdi: string | number;
    ufp: string | number;
  }> | null;
  method: TopDownMethod;
  resource_class: TopDownResourceClass;
  resource_id?: string | null;
  units?: string | number | null;
  wbs_id: string;
}>;

/** A write body: the estimate plus the fields that belong to the button, not the estimate. */
export type TopDownActionBody = TopDownEstimateBody & Readonly<{
  assumptions?: string;
  confirm?: string;
  name?: string;
  notes?: string;
}>;

/** ``POST /plan`` answers the estimate and the distribution together; the window keeps them paired. */
export type TopDownPlanAnswer = Readonly<{
  estimate: TopDownEstimateEcho;
  plan: TopDownPlan;
}>;

export function topDownEstimationPath(context: ProjectContext, tail = ""): string {
  const base = `/api/projects/${encodeURIComponent(context.project_id)}/p6/top-down-estimation`;
  return tail.length > 0 ? `${base}/${tail}` : base;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function fail<T>(code: TopDownEstimationErrorCode, detail?: unknown): ApiResult<T> {
  return {
    ok: false,
    error: {
      code,
      retryable: false,
      message_key: `error.top_down_estimation.${code.toLowerCase()}`,
      available_actions: [],
      ...(detail === undefined ? {} : { details: detail }),
    },
  };
}

function text(value: unknown): string | null {
  return typeof value === "string" ? value : null;
}

function requiredText(value: unknown): string | null {
  if (typeof value !== "string") return null;
  return value.trim().length > 0 ? value : null;
}

function integer(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function boolean(value: unknown): boolean | null {
  return typeof value === "boolean" ? value : null;
}

function nullableText(value: unknown): string | null {
  if (value === null || value === undefined || value === "") return null;
  return typeof value === "string" ? value : String(value);
}

function numericText(value: unknown): string | null {
  if (typeof value === "number" && Number.isFinite(value)) return String(value);
  if (typeof value === "string" && value.trim().length > 0) return value;
  return null;
}

function stringList(value: unknown): readonly string[] | null {
  if (!Array.isArray(value)) return null;
  const out: string[] = [];
  for (const item of value) {
    const text_ = requiredText(item);
    if (text_ === null) return null;
    out.push(text_);
  }
  return out;
}

function recordOfText(value: unknown): Readonly<Record<string, string>> | null {
  if (!isRecord(value)) return null;
  const out: Record<string, string> = {};
  for (const [key, item] of Object.entries(value)) {
    const text_ = numericText(item);
    if (text_ === null) return null;
    out[key] = text_;
  }
  return out;
}

function topDownResourceClass(value: unknown): TopDownResourceClass | null {
  return value === "labor" || value === "nonlabor" || value === "material" ? value : null;
}

function topDownMethod(value: unknown): TopDownMethod | null {
  return value === "prior_experience" || value === "function_point" ? value : null;
}

function topDownWeightScopeKindInternal(value: unknown): TopDownWeightScopeKind | null {
  return value === "wbs" || value === "activity" ? value : null;
}

function parsePrivilege(value: unknown): TopDownPrivilege | null {
  if (!isRecord(value)) return null;
  const key = requiredText(value.key);
  const help = text(value.help);
  if (key === null || help === null) return null;
  return Object.freeze({ key, help });
}

function parseResourceOption(value: unknown): TopDownResourceOption | null {
  if (!isRecord(value)) return null;
  const resourceId = requiredText(value.resource_id);
  const name = text(value.name);
  const resourceType = requiredText(value.resource_type);
  if (resourceId === null || name === null || resourceType === null) return null;
  if (value.unit_of_measure !== null && text(value.unit_of_measure) === null) return null;
  return Object.freeze({
    resource_id: resourceId,
    name,
    resource_type: resourceType,
    unit_of_measure: value.unit_of_measure === null ? null : text(value.unit_of_measure),
  });
}

function parseWbsOption(value: unknown): TopDownWbsOption | null {
  if (!isRecord(value)) return null;
  const wbsId = requiredText(value.wbs_id);
  const code = text(value.code);
  const name = text(value.name);
  const activities = integer(value.activities);
  const isRoot = boolean(value.is_root);
  const sequence = integer(value.sequence_number);
  if (
    wbsId === null
    || code === null
    || name === null
    || activities === null
    || isRoot === null
    || sequence === null
  ) {
    return null;
  }
  if (value.parent_wbs_id !== null && text(value.parent_wbs_id) === null) return null;
  return Object.freeze({
    wbs_id: wbsId,
    code,
    name,
    activities,
    is_root: isRoot,
    parent_wbs_id: value.parent_wbs_id === null ? null : text(value.parent_wbs_id),
    sequence_number: sequence,
    weight: nullableText(value.weight),
  });
}

export function parseTopDownRow(value: unknown): TopDownRow | null {
  if (!isRecord(value)) return null;
  const privilege = parsePrivilege(value.privilege);
  const selected = isRecord(value.selected_wbs) ? value.selected_wbs : null;
  const selectedWbsId = selected === null ? null : requiredText(selected.wbs_id);
  const selectedCode = selected === null ? null : text(selected.code);
  const selectedName = selected === null ? null : text(selected.name);
  const selectedActivities = selected === null ? null : integer(selected.total_activities);
  const selectedElements = selected === null ? null : integer(selected.elements_in_scope);
  const unitsByClass = recordOfText(value.units_by_class);
  const weightsRecorded = isRecord(value.weights_recorded) ? value.weights_recorded : null;
  const wbsActivity = weightsRecorded === null ? null : integer(weightsRecorded.activity);
  const wbsWeight = weightsRecorded === null ? null : integer(weightsRecorded.wbs);
  if (
    requiredText(value.contract_version) === null
    || privilege === null
    || selectedWbsId === null
    || selectedCode === null
    || selectedName === null
    || selectedActivities === null
    || selectedElements === null
    || unitsByClass === null
    || wbsActivity === null
    || wbsWeight === null
    || numericText(value.current_units) === null
    || integer(value.eligible_activities) === null
    || stringList(value.methods) === null
    || stringList(value.resource_classes) === null
  ) {
    return null;
  }
  if (value.resource !== null && parseResourceOption(value.resource) === null) return null;
  const resourceOptions = parseList(value.resource_options, parseResourceOption);
  const wbsOptions = parseList(value.wbs_options, parseWbsOption);
  if (resourceOptions === null || wbsOptions === null) return null;
  return Object.freeze({
    contract_version: String(value.contract_version),
    current_units: String(numericText(value.current_units)),
    eligible_activities: Number(value.eligible_activities),
    methods: stringList(value.methods) as readonly string[],
    privilege,
    resource: value.resource === null ? null : parseResourceOption(value.resource),
    resource_classes: stringList(value.resource_classes) as readonly string[],
    resource_options: resourceOptions,
    selected_wbs: Object.freeze({
      wbs_id: selectedWbsId,
      code: selectedCode,
      name: selectedName,
      total_activities: selectedActivities,
      elements_in_scope: selectedElements,
    }),
    units_by_class: unitsByClass,
    wbs_options: wbsOptions,
    weights_recorded: Object.freeze({ activity: wbsActivity, wbs: wbsWeight }),
  });
}

/** A list of parsed items, or ``null`` the moment one member is not the shape the router sends. */
function parseList<T>(
  value: unknown,
  parse: (item: unknown) => T | null,
  allowMissing = false,
): readonly T[] | null {
  if (allowMissing && (value === undefined || value === null)) return [];
  if (!Array.isArray(value)) return null;
  const out: T[] = [];
  for (const item of value) {
    const parsed = parse(item);
    if (parsed === null) return null;
    out.push(parsed);
  }
  return out;
}

function parsePlanRow(value: unknown): TopDownPlanRow | null {
  if (!isRecord(value)) return null;
  const activityId = requiredText(value.activity_id);
  const assignmentId = requiredText(value.assignment_id);
  const resourceId = requiredText(value.resource_id);
  const wbsId = requiredText(value.wbs_id);
  const before = numericText(value.remaining_units_before);
  const after = numericText(value.remaining_units_after);
  // A cost column the assignment does not carry arrives as null, which is a value the service
  // states rather than a field it forgot; a cost of any other non-numeric shape is still a
  // document the router would never answer with, so the row is refused rather than flattened.
  const plannedCost = numericText(value.planned_cost);
  const remainingCost = numericText(value.remaining_cost);
  const costUnset = (field: unknown) => field === null || field === undefined;
  if (
    activityId === null
    || assignmentId === null
    || resourceId === null
    || wbsId === null
    || before === null
    || after === null
    || (!costUnset(value.planned_cost) && plannedCost === null)
    || (!costUnset(value.remaining_cost) && remainingCost === null)
    || requiredText(value.resource_class) === null
    || requiredText(value.status) === null
    || requiredText(value.remaining_units_source) === null
    || requiredText(value.assignment_split_basis) === null
    || boolean(value.cost_written) === null
  ) {
    return null;
  }
  const unchanged = value.cost_columns_unchanged === undefined
    ? null
    : boolean(value.cost_columns_unchanged);
  if (value.cost_columns_unchanged !== undefined && unchanged === null) return null;
  return Object.freeze({
    activity_id: activityId,
    assignment_id: assignmentId,
    assignment_split_basis: String(value.assignment_split_basis),
    cost_written: Boolean(value.cost_written),
    cost_columns_unchanged: unchanged,
    estimated_weight: nullableText(value.estimated_weight),
    planned_cost: plannedCost,
    remaining_cost: remainingCost,
    remaining_units_after: after,
    remaining_units_before: before,
    remaining_units_source: String(value.remaining_units_source),
    remaining_units_stored: nullableText(value.remaining_units_stored),
    resource_class: String(value.resource_class),
    resource_id: resourceId,
    status: String(value.status),
    unit: nullableText(value.unit),
    wbs_estimated_weight: nullableText(value.wbs_estimated_weight),
    wbs_id: wbsId,
  });
}

function parseActivityTotal(value: unknown): TopDownActivityTotal | null {
  if (!isRecord(value)) return null;
  const activityId = requiredText(value.activity_id);
  const before = numericText(value.remaining_units_before);
  const after = numericText(value.remaining_units_after);
  const wbsId = requiredText(value.wbs_id);
  if (activityId === null || before === null || after === null || wbsId === null) return null;
  return Object.freeze({
    activity_id: activityId,
    estimated_weight: nullableText(value.estimated_weight),
    remaining_units_after: after,
    remaining_units_before: before,
    wbs_id: wbsId,
  });
}

// The reasons the service states in plan.excluded, in the order its scan decides them: Ch.11's
// "not started or in progress" screen, then the assignment screen, then Help's zero-remaining
// exclusion. A list a client can switch on has to name what the router can actually answer.
const TOP_DOWN_EXCLUSION_REASONS = [
  "completed",
  "status_not_in_scope",
  "no_assignments",
  "no_assignments_in_class",
  "zero_remaining_units",
] as const;

function exclusionReason(value: unknown): string | null {
  return typeof value === "string" && value.trim().length > 0 ? value : null;
}

function parseExclusion(value: unknown): TopDownExclusion | null {
  if (!isRecord(value)) return null;
  const activityId = requiredText(value.activity_id);
  const reason = exclusionReason(value.reason);
  const help = text(value.help);
  const wbsId = requiredText(value.wbs_id);
  if (activityId === null || reason === null || help === null || wbsId === null) return null;
  return Object.freeze({
    activity_id: activityId,
    help,
    reason,
    remaining_units: String(numericText(value.remaining_units) ?? ""),
    status: text(value.status) ?? "",
    wbs_id: wbsId,
  });
}

export function topDownExclusionReasons(): readonly string[] {
  return TOP_DOWN_EXCLUSION_REASONS;
}

function parsePlan(value: unknown): TopDownPlan | null {
  if (!isRecord(value)) return null;
  const activities = integer(value.activities);
  const totalUnits = numericText(value.total_units);
  const costWritten = boolean(value.cost_written);
  if (requiredText(value.contract_version) === null
    || activities === null
    || totalUnits === null
    || costWritten === null) {
    return null;
  }
  const rows = parseList(value.rows, parsePlanRow);
  const totals = parseList(value.activity_totals, parseActivityTotal);
  const excluded = parseList(value.excluded, parseExclusion);
  if (rows === null || totals === null || excluded === null) return null;
  return Object.freeze({
    activities,
    activity_totals: totals,
    contract_version: String(value.contract_version),
    cost_written: costWritten,
    excluded,
    rows,
    total_units: totalUnits,
  });
}

function parseFunctionPointRow(value: unknown): TopDownFunctionPointRow | null {
  if (!isRecord(value)) return null;
  const ufp = numericText(value.ufp);
  const tdi = integer(value.tdi);
  const vaf = numericText(value.value_adjustment_factor);
  const final = numericText(value.final_adjusted_function_points);
  const productivity = numericText(value.average_productivity);
  const units = numericText(value.estimated_units);
  // A stated null is the dialog before Ch.11 step 11; a value that is neither numeric nor null is
  // a document the router would never answer with, so the row is refused rather than flattened.
  const figureUnset = (field: unknown) => field === null || field === undefined;
  if (ufp === null || tdi === null || vaf === null || final === null
    || (!figureUnset(value.average_productivity) && productivity === null)
    || (!figureUnset(value.estimated_units) && units === null)) {
    return null;
  }
  const counted = value.characteristics_counted === undefined
    ? null
    : integer(value.characteristics_counted);
  if (value.characteristics_counted !== undefined && counted === null) return null;
  const source = (key: unknown): TopDownValueSource | null => {
    if (key === undefined || key === null) return null;
    return key === "calculated" || key === "entered" ? key : null;
  };
  const ufpSource = source(value.ufp_source);
  const tdiSource = source(value.tdi_source);
  if (value.ufp_source !== undefined && value.ufp_source !== null && ufpSource === null) return null;
  if (value.tdi_source !== undefined && value.tdi_source !== null && tdiSource === null) return null;
  return Object.freeze({
    average_productivity: productivity,
    estimated_units: units,
    final_adjusted_function_points: final,
    tdi,
    ufp,
    value_adjustment_factor: vaf,
    characteristics_counted: counted,
    tdi_source: tdiSource,
    ufp_source: ufpSource,
  });
}

function parseCountsBlock(value: unknown): Record<TopDownComplexity, number> | null {
  if (!isRecord(value)) return null;
  const out: Record<string, number> = {};
  for (const level of ["low", "average", "high"] as TopDownComplexity[]) {
    const count = integer(value[level]);
    if (count === null || count < 0) return null;
    out[level] = count;
  }
  return out as Record<TopDownComplexity, number>;
}

function parseElementCounts(value: unknown): TopDownElementCounts | null {
  if (!isRecord(value)) return null;
  const elementType = value.element_type;
  if (elementType !== "ILF" && elementType !== "EIF" && elementType !== "EI"
    && elementType !== "EO" && elementType !== "EQ") {
    return null;
  }
  const label = text(value.label);
  const points = numericText(value.points);
  const counts = parseCountsBlock(value.counts);
  const weights = recordOfText(value.weights);
  if (label === null || points === null || counts === null || weights === null) return null;
  if (weights.low === undefined || weights.average === undefined || weights.high === undefined) {
    return null;
  }
  return Object.freeze({
    counts,
    element_type: elementType,
    label,
    points,
    weights: Object.freeze({
      low: weights.low,
      average: weights.average,
      high: weights.high,
    }) as Readonly<Record<TopDownComplexity, string>>,
  });
}

function parseCharacteristicScore(value: unknown): TopDownCharacteristicScore | null {
  if (!isRecord(value)) return null;
  const characteristic = requiredText(value.characteristic);
  const score = integer(value.value);
  const description = text(value.value_description);
  if (characteristic === null || score === null || description === null) return null;
  return Object.freeze({
    characteristic,
    value: score,
    value_description: description,
  });
}

function parseFunctionPoints(value: unknown): TopDownFunctionPoints | null {
  if (!isRecord(value)) return null;
  const points = parseFunctionPointRow(value.function_points);
  const table = parseList(value.data_and_transactions, parseElementCounts);
  const characteristics = parseList(value.system_characteristics, parseCharacteristicScore);
  if (requiredText(value.contract_version) === null
    || points === null
    || table === null
    || characteristics === null) {
    return null;
  }
  return Object.freeze({
    contract_version: String(value.contract_version),
    data_and_transactions: table,
    function_points: points,
    system_characteristics: characteristics,
  });
}

function parseEstimateEcho(value: unknown): TopDownEstimateEcho | null {
  if (!isRecord(value)) return null;
  const method = topDownMethod(value.method);
  const resourceClass = topDownResourceClass(value.resource_class);
  const wbsId = requiredText(value.wbs_id);
  const units = numericText(value.units);
  const adjusted = numericText(value.adjusted_units);
  const applyAdjustment = boolean(value.apply_adjustment);
  if (method === null || resourceClass === null || wbsId === null || units === null
    || adjusted === null || applyAdjustment === null) {
    return null;
  }
  if (value.resource_id !== null && requiredText(value.resource_id) === null) return null;
  if (value.adjustment_percent !== null && numericText(value.adjustment_percent) === null) {
    return null;
  }
  if (value.function_points !== null && parseFunctionPointRow(value.function_points) === null) {
    return null;
  }
  return Object.freeze({
    adjusted_units: adjusted,
    adjustment_percent: value.adjustment_percent === null
      ? null
      : String(numericText(value.adjustment_percent)),
    apply_adjustment: applyAdjustment,
    function_points: value.function_points === null
      ? null
      : parseFunctionPointRow(value.function_points),
    method,
    resource_class: resourceClass,
    resource_id: value.resource_id === null ? null : String(value.resource_id),
    units,
    wbs_id: wbsId,
  });
}

function parseRecord(value: unknown): TopDownEstimateRecord | null {
  if (!isRecord(value)) return null;
  const estimationId = requiredText(value.estimation_id);
  const name = requiredText(value.name);
  const method = topDownMethod(value.method);
  const methodLabel = text(value.method_label);
  const wbsId = requiredText(value.wbs_id);
  const resourceClass = topDownResourceClass(value.resource_class);
  const date = requiredText(value.date);
  const totalActivities = integer(value.total_activities);
  const units = numericText(value.units);
  const adjusted = numericText(value.adjusted_units);
  const applyCount = integer(value.apply_count);
  const assumptions = text(value.assumptions);
  const notes = text(value.notes);
  const details = isRecord(value.details) ? value.details : null;
  if (estimationId === null || name === null || method === null || methodLabel === null
    || wbsId === null || resourceClass === null || date === null || totalActivities === null
    || units === null || adjusted === null || applyCount === null || assumptions === null
    || notes === null || details === null) {
    return null;
  }
  if (value.resource_id !== null && requiredText(value.resource_id) === null) return null;
  if (value.applied_at !== null && text(value.applied_at) === null) return null;
  if (value.adjustment !== null && numericText(value.adjustment) === null) return null;
  if (value.cost_written !== undefined && boolean(value.cost_written) === null) return null;
  if (value.plan !== undefined && value.plan !== null && parsePlan(value.plan) === null) {
    return null;
  }
  return Object.freeze({
    adjusted_units: adjusted,
    adjustment: value.adjustment === null ? null : String(numericText(value.adjustment)),
    applied_at: value.applied_at === null ? null : text(value.applied_at),
    apply_count: applyCount,
    assumptions,
    cost_written: value.cost_written === undefined ? null : boolean(value.cost_written),
    date,
    details: Object.freeze({ ...details }) as Readonly<Record<string, string | number>>,
    estimation_id: estimationId,
    method,
    method_label: methodLabel,
    name,
    notes,
    plan: value.plan === undefined || value.plan === null ? null : parsePlan(value.plan),
    resource_class: resourceClass,
    resource_id: value.resource_id === null ? null : String(value.resource_id),
    total_activities: totalActivities,
    units,
    wbs_id: wbsId,
  });
}

function parseReceipt(value: unknown): TopDownReceipt | null {
  if (!isRecord(value)) return null;
  const estimationId = requiredText(value.estimation_id);
  const estimate = parseEstimateEcho(value.estimate);
  const rows = parseList(value.rows, parsePlanRow);
  const totals = parseList(value.activity_totals, parseActivityTotal);
  const excluded = parseList(value.excluded, parseExclusion);
  const totalUnits = numericText(value.total_units);
  if (estimationId === null || estimate === null || rows === null || totals === null
    || excluded === null || totalUnits === null
    || requiredText(value.contract_version) === null
    || requiredText(value.cost_help) === null
    || boolean(value.cost_written) === null
    || boolean(value.applied) === null
    || integer(value.assignments_updated) === null
    || integer(value.activities_updated) === null
    || integer(value.apply_count) === null
    || boolean(value.from_history) === null
    || requiredText(value.name) === null) {
    return null;
  }
  if (value.applied_at !== null && text(value.applied_at) === null) return null;
  if (value.stored_plan !== undefined && value.stored_plan !== null
    && parsePlan(value.stored_plan) === null) {
    return null;
  }
  return Object.freeze({
    activities_updated: Number(value.activities_updated),
    activity_totals: totals,
    applied: Boolean(value.applied),
    applied_at: value.applied_at === null ? null : text(value.applied_at),
    apply_count: Number(value.apply_count),
    assignments_updated: Number(value.assignments_updated),
    contract_version: String(value.contract_version),
    cost_help: String(value.cost_help),
    cost_written: Boolean(value.cost_written),
    estimate,
    estimation_id: estimationId,
    excluded,
    from_history: Boolean(value.from_history),
    name: String(value.name),
    rows,
    stored_plan: value.stored_plan === undefined || value.stored_plan === null
      ? null
      : parsePlan(value.stored_plan),
    total_units: totalUnits,
  });
}

function parseWeightRow(value: unknown): TopDownWeightRow | null {
  if (!isRecord(value)) return null;
  const scopeKind = topDownWeightScopeKind(value.scope_kind);
  const scopeId = requiredText(value.scope_id);
  const weight = numericText(value.weight);
  const updatedAt = requiredText(value.updated_at);
  const labelEn = text(value.scope_kind_label_en);
  const labelFa = text(value.scope_kind_label_fa);
  if (scopeKind === null || scopeId === null || weight === null || updatedAt === null
    || labelEn === null || labelFa === null) {
    return null;
  }
  return Object.freeze({
    scope_id: scopeId,
    scope_kind: scopeKind,
    scope_kind_label_en: labelEn,
    scope_kind_label_fa: labelFa,
    updated_at: updatedAt,
    weight,
  });
}

function parseWeights(value: unknown): TopDownWeights | null {
  if (!isRecord(value)) return null;
  const help = text(value.help);
  const kinds = stringList(value.scope_kinds);
  const weights = parseList(value.weights, parseWeightRow);
  if (requiredText(value.contract_version) === null || help === null || kinds === null
    || weights === null) {
    return null;
  }
  return Object.freeze({
    contract_version: String(value.contract_version),
    help,
    scope_kinds: kinds,
    weights,
  });
}

function parseWeightWrite(value: unknown): TopDownWeightWrite | null {
  if (!isRecord(value)) return null;
  const updated = integer(value.updated);
  const weights = parseList(value.weights, parseWeightRow);
  if (requiredText(value.contract_version) === null || updated === null || weights === null) {
    return null;
  }
  return Object.freeze({
    contract_version: String(value.contract_version),
    updated,
    weights,
  });
}

function parseWeightDelete(value: unknown): TopDownWeightDelete | null {
  if (!isRecord(value)) return null;
  const scopeKind = topDownWeightScopeKind(value.scope_kind);
  const scopeId = requiredText(value.scope_id);
  const deleted = boolean(value.deleted);
  if (requiredText(value.contract_version) === null || scopeKind === null || scopeId === null
    || deleted === null) {
    return null;
  }
  return Object.freeze({
    contract_version: String(value.contract_version),
    deleted,
    scope_id: scopeId,
    scope_kind: scopeKind,
  });
}

function parseHistory(value: unknown): TopDownHistory | null {
  if (!isRecord(value)) return null;
  const estimates = parseList(value.estimates, parseRecord);
  const limit = integer(value.limit);
  const maxLimit = integer(value.max_limit);
  if (requiredText(value.contract_version) === null || estimates === null || limit === null
    || maxLimit === null) {
    return null;
  }
  return Object.freeze({
    contract_version: String(value.contract_version),
    estimates,
    limit,
    max_limit: maxLimit,
  });
}

function parseCatalogue(value: unknown): TopDownCatalogue | null {
  if (!isRecord(value)) return null;
  const levels = stringList(value.complexity_levels);
  const elements = parseList(value.function_point_element_types, (item) => {
    if (!isRecord(item)) return null;
    const key = item.key;
    if (key !== "ILF" && key !== "EIF" && key !== "EI" && key !== "EO" && key !== "EQ") {
      return null;
    }
    const label = text(item.label);
    const weights = recordOfText(item.weights);
    if (label === null || weights === null) return null;
    return Object.freeze({
      key,
      label,
      weights: Object.freeze({
        low: weights.low ?? "",
        average: weights.average ?? "",
        high: weights.high ?? "",
      }) as Readonly<Record<TopDownComplexity, string>>,
    });
  });
  const methods = parseList(value.methods, (item) => {
    if (!isRecord(item)) return null;
    const key = topDownMethod(item.key);
    const labelEn = text(item.label_en);
    const labelFa = text(item.label_fa);
    const carries = boolean(item.carries_details);
    if (key === null || labelEn === null || labelFa === null || carries === null) return null;
    return Object.freeze({
      carries_details: carries,
      key,
      label_en: labelEn,
      label_fa: labelFa,
    });
  });
  const classes = parseList(value.resource_classes, (item) => {
    if (!isRecord(item)) return null;
    const key = topDownResourceClass(item.key);
    const labelEn = text(item.label_en);
    const labelFa = text(item.label_fa);
    const required = boolean(item.resource_required);
    if (key === null || labelEn === null || labelFa === null || required === null) return null;
    return Object.freeze({
      key,
      label_en: labelEn,
      label_fa: labelFa,
      resource_required: required,
    });
  });
  const characteristics = parseList(value.system_characteristics, (item) => {
    if (!isRecord(item)) return null;
    const characteristic = requiredText(item.characteristic);
    const values = parseList(item.values, (entry) => {
      if (!isRecord(entry)) return null;
      const description = text(entry.description);
      const score = integer(entry.value);
      if (description === null || score === null || score < 0 || score > 5) return null;
      return Object.freeze({ description, value: score });
    });
    if (characteristic === null || values === null) return null;
    return Object.freeze({ characteristic, values });
  });
  const rules = recordOfText(value.rules);
  if (requiredText(value.contract_version) === null
    || requiredText(value.characteristics_basis) === null
    || levels === null
    || elements === null
    || methods === null
    || classes === null
    || characteristics === null
    || rules === null
    || text(value.locale) === null) {
    return null;
  }
  return Object.freeze({
    characteristics_basis: String(value.characteristics_basis),
    complexity_levels: levels as readonly TopDownComplexity[],
    contract_version: String(value.contract_version),
    function_point_element_types: elements,
    locale: String(value.locale),
    methods,
    resource_classes: classes,
    rules,
    system_characteristics: characteristics,
  });
}

/** Every read and write lands here, so a document the server did not send stops now. */
function load<T>(
  result: ApiResult<unknown>,
  parse: (value: unknown) => T | null,
): ApiResult<T> {
  if (!result.ok) return { ok: false, error: result.error };
  const parsed = parse(result.data);
  return parsed === null
    ? fail<T>("INVALID_TOP_DOWN_ESTIMATION_RESPONSE")
    : { ok: true, data: parsed };
}

/** Clamp to the router's own bound: `_limit` answers 400 outside 1…200, so never send that. */
export function topDownListLimit(limit: number | undefined): number {
  if (typeof limit !== "number" || !Number.isInteger(limit) || limit < 1) {
    return TOP_DOWN_LIST_LIMIT_DEFAULT;
  }
  return Math.min(limit, TOP_DOWN_LIST_LIMIT_MAX);
}

export function topDownResourceClassValue(value: unknown): TopDownResourceClass | null {
  return topDownResourceClass(value);
}

export function topDownMethodValue(value: unknown): TopDownMethod | null {
  return topDownMethod(value);
}

export function topDownWeightScopeKind(value: unknown): TopDownWeightScopeKind | null {
  return topDownWeightScopeKindInternal(value);
}

/**
 * The dialog's estimate as one body, sent unchanged to plan, Save As and Apply.
 *
 * `units` is dropped for the Function Point method because Help makes Estimated Units the result
 * of the function-point figures rather than an input; `function_points` is sent only for that
 * method, which is what stops the server answering FUNCTION_POINT_NOT_USED_BY_METHOD on a
 * Prior Experience estimate. `adjustment_percent` is omitted unless the checkbox is marked, which
 * is how the reference product's Adjusted Units field equals Estimated Units.
 *
 * Each number is trimmed on the way out because the router parses `Decimal(text.strip())` and
 * echoes the stripped value back, while ``topDownPlanIsCurrent`` compares the dialog's body with
 * that echo. A body carrying " 50 " would therefore be judged stale against its own plan, and
 * Apply would stay blocked until the figure was retyped.
 */
export function topDownEstimateBody(state: {
  method: TopDownMethod;
  resourceClass: TopDownResourceClass;
  wbsId: string;
  resourceId: string | null;
  units: string;
  applyAdjustment: boolean;
  adjustmentPercent: string;
  functionPoints: { ufp: string; tdi: string; averageProductivity: string } | null;
}): TopDownEstimateBody {
  const body: Record<string, unknown> = {
    method: state.method,
    resource_class: state.resourceClass,
    wbs_id: state.wbsId,
  };
  if (state.resourceId !== null && state.resourceId.length > 0) {
    body.resource_id = state.resourceId;
  }
  if (state.method === "prior_experience") body.units = state.units.trim();
  if (state.applyAdjustment && state.adjustmentPercent.trim().length > 0) {
    body.adjustment_percent = state.adjustmentPercent.trim();
  }
  const points = state.functionPoints;
  if (state.method === "function_point" && points !== null) {
    body.function_points = {
      ufp: points.ufp.trim(),
      tdi: points.tdi.trim(),
      average_productivity: points.averageProductivity.trim(),
    };
  }
  return Object.freeze(body as TopDownEstimateBody);
}

/**
 * Is this preview still the answer to the controls as they now stand?
 *
 * Apply writes the distribution the server promised, so a WBS, resource, method, units or
 * adjustment moved after the preview means Apply has to wait for a fresh plan.
 */
export function topDownPlanIsCurrent(
  plan: { estimate: TopDownEstimateEcho; plan: TopDownPlan } | null,
  body: TopDownEstimateBody | null,
): boolean {
  if (plan === null || body === null) return false;
  const echo = plan.estimate;
  const sameAdjustment = body.adjustment_percent === undefined
    ? echo.adjustment_percent === null
    : echo.adjustment_percent !== null
      && String(body.adjustment_percent) === echo.adjustment_percent;
  if (echo.method !== body.method) return false;
  if (echo.resource_class !== body.resource_class) return false;
  if (echo.wbs_id !== body.wbs_id) return false;
  if ((echo.resource_id ?? "") !== (body.resource_id ?? "")) return false;
  if (!sameAdjustment) return false;
  if (body.method === "prior_experience" && String(body.units ?? "") !== echo.units) return false;
  if (body.method === "function_point") {
    const points = body.function_points;
    if (points === undefined || points === null || echo.function_points === null) return false;
    if (String(points.ufp) !== echo.function_points.ufp) return false;
    if (String(points.tdi) !== String(echo.function_points.tdi)) return false;
    if (String(points.average_productivity) !== echo.function_points.average_productivity) {
      return false;
    }
  }
  return true;
}

/** The weight rows the dialog edits, as the PUT body the router reads. */
export function topDownWeightsBody(
  rows: readonly { scopeKind: TopDownWeightScopeKind; scopeId: string; weight: string }[],
): Readonly<{ weights: readonly { scope_id: string; scope_kind: string; weight: string }[] }> {
  return Object.freeze({
    weights: rows
      .filter((row) => row.scopeId.trim().length > 0)
      .map((row) => Object.freeze({
        scope_kind: row.scopeKind,
        scope_id: row.scopeId.trim(),
        weight: row.weight.trim(),
      })),
  });
}

/** Which rows an Apply actually moved, so a receipt can be counted rather than asserted. */
export function topDownWrittenIds(receipt: TopDownReceipt | null): string[] {
  if (receipt === null) return [];
  return receipt.rows.map((row) => row.assignment_id);
}

/** Does the estimate still need a number the dialog has not been given? Names the field. */
export function topDownMissingField(state: {
  wbsId: string;
  resourceClass: TopDownResourceClass;
  resourceId: string | null;
  method: TopDownMethod;
  units: string;
  functionPoints: { ufp: string; tdi: string; averageProductivity: string } | null;
}): string | null {
  if (state.wbsId.trim().length === 0) return "wbs_id";
  if (state.resourceClass === "material" && (state.resourceId ?? "").length === 0) {
    return "resource_id";
  }
  if (state.method === "prior_experience" && state.units.trim().length === 0) return "units";
  if (state.method === "function_point") {
    const points = state.functionPoints;
    if (points === null) return "function_points";
    if (points.ufp.trim().length === 0) return "ufp";
    if (points.tdi.trim().length === 0) return "tdi";
    if (points.averageProductivity.trim().length === 0) return "average_productivity";
  }
  return null;
}

export async function loadTopDownRow(
  transport: ApiTransport,
  context: ProjectContext,
  filters: { wbsId?: string | null; resourceId?: string | null } = {},
): Promise<ApiResult<TopDownRow>> {
  const pairs: string[] = [];
  if (filters.wbsId) pairs.push(`wbs_id=${encodeURIComponent(filters.wbsId)}`);
  if (filters.resourceId) pairs.push(`resource_id=${encodeURIComponent(filters.resourceId)}`);
  const query = pairs.length > 0 ? `?${pairs.join("&")}` : "";
  return load(
    await transport.get<unknown>(`${topDownEstimationPath(context)}${query}`, context),
    parseTopDownRow,
  );
}

export async function loadTopDownCatalogue(
  transport: ApiTransport,
  context: ProjectContext,
): Promise<ApiResult<TopDownCatalogue>> {
  return load(
    await transport.get<unknown>(topDownEstimationPath(context, "catalogue"), context),
    parseCatalogue,
  );
}

export async function loadTopDownWeights(
  transport: ApiTransport,
  context: ProjectContext,
): Promise<ApiResult<TopDownWeights>> {
  return load(
    await transport.get<unknown>(topDownEstimationPath(context, "weights"), context),
    parseWeights,
  );
}

/**
 * Store the dialog's weights.
 *
 * The transport's ``put`` is optional in the interface, so a transport without it is reported as
 * a refusal rather than silently falling back to a POST the router answers 405 for.
 */
export async function putTopDownWeights(
  transport: ApiTransport,
  context: ProjectContext,
  rows: Parameters<typeof topDownWeightsBody>[0],
): Promise<ApiResult<TopDownWeightWrite>> {
  if (typeof transport.put !== "function") {
    return fail<TopDownWeightWrite>("METHOD_NOT_ALLOWED", { method: "PUT" });
  }
  return load(
    await transport.put<ReturnType<typeof topDownWeightsBody>, unknown>(
      topDownEstimationPath(context, "weights"),
      topDownWeightsBody(rows),
      context,
    ),
    parseWeightWrite,
  );
}

export async function deleteTopDownWeight(
  transport: ApiTransport,
  context: ProjectContext,
  target: { scopeKind: TopDownWeightScopeKind; scopeId: string },
): Promise<ApiResult<TopDownWeightDelete>> {
  if (typeof transport.delete !== "function") {
    return fail<TopDownWeightDelete>("METHOD_NOT_ALLOWED", { method: "DELETE" });
  }
  const query = `?scope_kind=${encodeURIComponent(target.scopeKind)}`
    + `&scope_id=${encodeURIComponent(target.scopeId)}`;
  return load(
    await transport.delete<Record<string, never>, unknown>(
      `${topDownEstimationPath(context, "weights")}${query}`,
      {},
      context,
    ),
    parseWeightDelete,
  );
}

/** Either Calculate button in the Function Point Estimation dialog box. */
export async function calculateTopDownFunctionPoints(
  transport: ApiTransport,
  context: ProjectContext,
  payload: Readonly<Record<string, unknown>>,
): Promise<ApiResult<TopDownFunctionPoints>> {
  return load(
    await transport.post<Record<string, unknown>, unknown>(
      topDownEstimationPath(context, "function-points"),
      payload,
      context,
    ),
    parseFunctionPoints,
  );
}

export async function planTopDownEstimate(
  transport: ApiTransport,
  context: ProjectContext,
  body: TopDownEstimateBody,
): Promise<ApiResult<TopDownPlanAnswer>> {
  const result = await transport.post<TopDownEstimateBody, unknown>(
    topDownEstimationPath(context, "plan"),
    body,
    context,
  );
  if (!result.ok) return { ok: false, error: result.error };
  const value = result.data;
  if (!isRecord(value)) return fail("INVALID_TOP_DOWN_ESTIMATION_RESPONSE");
  const estimate = parseEstimateEcho(value.estimate);
  const plan = parsePlan(value.plan);
  if (estimate === null || plan === null) return fail("INVALID_TOP_DOWN_ESTIMATION_RESPONSE");
  return { ok: true, data: Object.freeze({ estimate, plan }) };
}

export async function saveTopDownEstimate(
  transport: ApiTransport,
  context: ProjectContext,
  body: TopDownActionBody,
): Promise<ApiResult<TopDownEstimateRecord>> {
  return load(
    await transport.post<TopDownActionBody, unknown>(
      topDownEstimationPath(context, "save"),
      body,
      context,
    ),
    parseRecord,
  );
}

export async function applyTopDownEstimate(
  transport: ApiTransport,
  context: ProjectContext,
  body: TopDownActionBody,
): Promise<ApiResult<TopDownReceipt>> {
  return load(
    await transport.post<TopDownActionBody, unknown>(
      topDownEstimationPath(context, "apply"),
      body,
      context,
    ),
    parseReceipt,
  );
}

export async function listTopDownHistory(
  transport: ApiTransport,
  context: ProjectContext,
  filters: { wbsId?: string | null; method?: string | null; limit?: number } = {},
): Promise<ApiResult<TopDownHistory>> {
  const pairs = [`limit=${topDownListLimit(filters.limit)}`];
  if (filters.wbsId) pairs.push(`wbs_id=${encodeURIComponent(filters.wbsId)}`);
  if (filters.method) pairs.push(`method=${encodeURIComponent(filters.method)}`);
  return load(
    await transport.get<unknown>(
      `${topDownEstimationPath(context, "history")}?${pairs.join("&")}`,
      context,
    ),
    parseHistory,
  );
}

export async function openTopDownEstimate(
  transport: ApiTransport,
  context: ProjectContext,
  estimationId: string,
): Promise<ApiResult<TopDownEstimateRecord>> {
  if (estimationId.trim().length === 0) {
    return fail<TopDownEstimateRecord>("TOP_DOWN_BODY_INVALID", { field: "estimation_id" });
  }
  return load(
    await transport.get<unknown>(
      topDownEstimationPath(context, encodeURIComponent(estimationId)),
      context,
    ),
    parseRecord,
  );
}

/** History ▸ Apply: the stored estimate replayed against the project as it now stands. */
export async function applySavedTopDownEstimate(
  transport: ApiTransport,
  context: ProjectContext,
  estimationId: string,
): Promise<ApiResult<TopDownReceipt>> {
  if (estimationId.trim().length === 0) {
    return fail<TopDownReceipt>("TOP_DOWN_BODY_INVALID", { field: "estimation_id" });
  }
  return load(
    await transport.post<Readonly<{ confirm: string }>, unknown>(
      topDownEstimationPath(context, `history/${encodeURIComponent(estimationId)}/apply`),
      Object.freeze({ confirm: "yes" }),
      context,
    ),
    parseReceipt,
  );
}
