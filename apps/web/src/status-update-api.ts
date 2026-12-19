/**
 * Typed client for the Status Updates family (`p6-status-update.v1`).
 *
 * Namespace: `/api/projects/<project>/p6/status-update`, served by
 * `src/construction_pm/http/status_update_routes.py` over
 * `src/construction_pm/status_update.py`. The state machine, the counts and the review rules live
 * in that engine; this file is the browser's reading of the answers it gives and never a second
 * opinion about them. A document the server did not send stops here as
 * `INVALID_STATUS_UPDATE_RESPONSE` rather than rendering as a blank card, and no number is computed
 * here: the Pending/Held/Rejected counts beside each project, the group counts, the Old and New
 * columns and the drifted fields all arrive from the server and are displayed as they arrived.
 *
 * Help basis (Oracle Primavera P6 Professional Help v26, G57535-02):
 *   - Ch.11 "Approvals (P6 EPPM Only)", printed "Page 6 of 31" to "Page 8 of 31" — updates are
 *     applied only after review; "Reviewers can approve, reject, hold, remove hold from, or
 *     override a status update and can communicate with the submitting user by email or in a
 *     Discussion thread saved with the status update"; and the three refusals that come before any
 *     action ("You cannot review status updates for projects that are checked out, projects that
 *     are opened exclusively by another user, or if you are working in offline mode").
 *   - Ch.11's Override procedure — "In the New column, modify the values for the fields you need to
 *     change for each card you are overriding", optionally "mark the Notify Team Member by Email
 *     checkbox", "Click Override", then "After you have changed the data entered for the update,
 *     you can later approve the update." An Override therefore rewrites the New column and leaves
 *     the card awaiting approval; it is not a decision.
 *   - Ch.14 "Status Updates dialog box (P6 EPPM only)", printed "Page 169 of 187" — Search, Group By
 *     (Projects, Resources, Review type), the Project List which "shows the number of pending, held,
 *     and rejected updates for each project", the Pending/Held/Rejected filters, Refresh, Approve
 *     ("Applies the data from the selected status updates to the associated activities"), Reject,
 *     "Hold: … This button is only available in Pending view", "Remove Hold: … only available in
 *     Held view", Override, Select All, Clear All, and a second Search over the card list. The cards
 *     carry Activity ID and Name, Send Email, Discussions, Reviewers, More…, Project, WBS, Submitted
 *     User, Changed Field Name, Old and New.
 *   - Ch.14 Status Cards on the printed page following "Page 169 of 187", plus More… ("Page 170 of
 *     187"): Submitted/Held/Rejected Date, "Activity codes and their values, and UDFs and their
 *     values".
 *   - Ch.14 "Override Status Updates dialog box" (printed "Page 110 of 187") and "Reject Status
 *     Updates dialog box" (printed "Page 123 of 187") — the two sub-dialogs the buttons open, the
 *     second adding "Reason for Rejection: Enter the reason you are rejecting the update against the
 *     relevant fields" and Comments.
 *
 * Six wire facts the window depends on, stated so the UI cannot drift:
 *
 * 1. Every action is a batch. Ch.11 selects "one or more status update cards", so a write takes
 *    `update_ids` and answers one receipt per card in the order the dialog held them. A refusal that
 *    belongs to one card — its state, its reviewer list, its activity's revision — is that
 *    receipt's own `error`, and `selected`/`applied`/`refused` count the batch. A partially
 *    processable selection therefore never answers a single flat failure, and the client must not
 *    report "the approve failed" for a batch of which four cards were applied.
 * 2. A receipt is the stored row, not a card. `as_row` fields arrive without the live read the
 *    Status Cards list adds (`outdated`, `drifted_fields`, `approved_by`, `pending_reviewers`), and
 *    only an Approve receipt carries `applied`, `write` and `awaiting_reviewer_ids`. A Hold, Reject
 *    or Override receipt is the row alone. That is why :type:`StatusUpdateRow` and
 *    :type:`StatusUpdateCard` are separate types here and neither is optional-cast into the other.
 * 3. There is no Applied view on the wire. `state` accepts `pending`, `held` and `rejected` only;
 *    `approved` exists in the vocabulary the window read prints because Ch.11's Reviewers card
 *    speaks of an update that "must be approved by all assigned reviewers", and an applied card
 *    leaves the three filtered views. So the client renders Approve's effect from the receipts, and
 *    a Refresh after Approve legitimately shows fewer cards.
 * 4. Override keeps the card pending. The service rewrites the change set's proposed values and
 *    stamps `overridden_at`, leaving `state` where it was, which is what the receipt shows. The
 *    dialog must not close the card or switch views after an Override.
 * 5. The three refusals arrive as 409s on the write, not as a disabled window: `PROJECT_CHECKED_OUT`,
 *    `PROJECT_OPENED_EXCLUSIVELY` and `OFFLINE_MODE`. The window read states them up front in
 *    `review_possible` with `refusal`, so the dialog can say why before a click; the write repeats
 *    them because the state can change between the read and the click.
 * 6. The Project List row's name is the id unless the deployment supplies a label source. The
 *    composition root wires no session-scoped project name into this family (every name it holds is
 *    per-session), so `project_name` is the empty string or the id, and the shell's own project
 *    title is what the window prints — the same division Update Progress uses.
 */
import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";

export const STATUS_UPDATE_API_VERSION = "p6-status-update.v1" as const;

/** Help's three views (Ch.14's radio filters). `approved` is vocabulary, not a view. */
export type StatusUpdateFilter = "pending" | "held" | "rejected";
export type StatusUpdateState = StatusUpdateFilter | "approved";
export type StatusUpdateGroup = "project" | "resource" | "review";
export type StatusUpdateAction = "approve" | "reject" | "hold" | "remove_hold" | "override";
export type StatusUpdateApprovalRule = "any" | "all";
export type StatusUpdateDiscussionFilter = "all" | "sent" | "received";
export type StatusUpdateDiscussionSort = "newest" | "oldest";

export const STATUS_UPDATE_FILTERS: readonly StatusUpdateFilter[] = Object.freeze([
  "pending",
  "held",
  "rejected",
]);

/** The dialog's buttons, in Help's left-to-right order on the printed Status Cards page. */
export const STATUS_UPDATE_ACTIONS: readonly StatusUpdateAction[] = Object.freeze([
  "approve",
  "reject",
  "hold",
  "remove_hold",
  "override",
]);

/** Every code this family can put on the wire, transport refusals included. */
export type StatusUpdateErrorCode =
  // the engine's own vocabulary, which the boundary passes through unchanged
  | "ACTIVITY_NOT_FOUND"
  | "ACTIVITY_REVISION_STALE"
  | "ACTIVITY_WRITE_REFUSED"
  | "ALREADY_APPROVED_BY_REVIEWER"
  | "AUTHENTICATION_REQUIRED"
  | "EMPTY_DISCUSSION_ENTRY"
  | "EMPTY_PROGRESS_CHANGE"
  | "NO_CARDS_SELECTED"
  | "NO_CHANGES_SUBMITTED"
  | "NO_REVIEWERS_ASSIGNED"
  | "NOT_A_ASSIGNED_REVIEWER"
  | "OFFLINE_MODE"
  | "OVERRIDE_FIELD_NOT_IN_UPDATE"
  | "PROJECT_CHECKED_OUT"
  | "PROJECT_OPENED_EXCLUSIVELY"
  | "PROGRESS_WRITE_FORBIDDEN"
  | "PROGRESS_WRITE_UNAVAILABLE"
  | "STATE_NOT_ALLOWED"
  | "UNKNOWN_ACTION"
  | "UNKNOWN_PROGRESS_FIELD"
  | "UNKNOWN_UPDATE"
  // the field validators name whatever they were handed, so this is a family not a list
  | `INVALID_${string}`
  // the boundary's own refusals
  | "STATUS_UPDATE_FIELD_UNKNOWN"
  | "STATUS_UPDATE_IDS_REQUIRED"
  | "STATUS_UPDATE_WRITE_NOT_AUTHORIZED"
  | "DUPLICATE_PROGRESS_FIELD"
  | "INVALID_DESCRIPTION"
  | "SESSION_REQUIRED"
  | "AUTHORIZATION_DENIED"
  | "PRIVILEGE_DENIED"
  | "MODULE_ACCESS_DENIED"
  | "CROSS_SCOPE_ACCESS"
  | "METHOD_NOT_ALLOWED"
  | "REQUEST_BODY_INVALID"
  | "INVALID_STATUS_UPDATE_RESPONSE";

/** One row of a card's change set, in Help's "Changed Field Name / Old / New" columns. */
export type StatusUpdateChange = Readonly<{
  field: string;
  label: string;
  old: string | null;
  new: string | null;
  /** The value an Override typed. `proposed` is this when set, and `new` when it is not. */
  override: string | null;
  proposed: string | null;
  rejection_reason: string;
}>;

/** The stored update, as `as_row` prints it: what a read of the register holds. */
export type StatusUpdateRow = Readonly<{
  update_id: string;
  project_id: string;
  activity_id: string;
  activity_name: string;
  wbs_id: string;
  resource_id: string;
  submitted_user: string;
  submitted_at: string;
  state: StatusUpdateState;
  approval_rule: StatusUpdateApprovalRule;
  reviewer_ids: readonly string[];
  required_reviewer_ids: readonly string[];
  changes: readonly StatusUpdateChange[];
  held_at: string;
  rejected_at: string;
  applied_at: string;
  overridden_at: string;
  applied_revision: number | null;
  hold_reason: string;
  rejection_comments: string;
  notify_submitter: boolean;
  contract_version: string;
}>;

/** A card in the Status Cards list: the stored row plus the live activity read. */
export type StatusUpdateCard = StatusUpdateRow &
  Readonly<{
    activity_exists: boolean;
    activity_status: string | null;
    /** Help's Out-of-Date mark: the activity moved away from the value this card was written on. */
    outdated: boolean;
    drifted_fields: readonly string[];
    approved_by: readonly string[];
    pending_reviewers: readonly string[];
  }>;

/** The three numbers Ch.14 prints beside each project in the Project List. */
export type StatusUpdateCounts = Readonly<{
  pending: number;
  held: number;
  rejected: number;
}>;

export type StatusUpdateGroupBlock = Readonly<{
  key: string;
  label: string;
  count: number;
  cards: readonly StatusUpdateCard[];
}>;

export type StatusUpdateCardList = Readonly<{
  contract_version: string;
  state: StatusUpdateFilter | null;
  group_by: StatusUpdateGroup;
  counts: StatusUpdateCounts;
  total: number;
  groups: readonly StatusUpdateGroupBlock[];
}>;

export type StatusUpdateRefusal = Readonly<{
  code: string;
  message_key: string;
  detail: Readonly<Record<string, string>>;
}>;

/** The window read: the dialog's own vocabulary, so no list in this file is hand-copied. */
export type StatusUpdateWindow = Readonly<{
  contract_version: string;
  privilege: string;
  states: readonly StatusUpdateState[];
  filters: readonly StatusUpdateFilter[];
  groups: readonly StatusUpdateGroup[];
  actions: readonly StatusUpdateAction[];
  approval_rules: readonly StatusUpdateApprovalRule[];
  discussion_filters: readonly StatusUpdateDiscussionFilter[];
  discussion_sorts: readonly StatusUpdateDiscussionSort[];
  fields: ReadonlyArray<{ field: string; label: string }>;
  review_possible: boolean;
  refusal: StatusUpdateRefusal | null;
  button_rules: Readonly<Record<string, string>>;
}>;

export type StatusUpdateProjectRow = StatusUpdateCounts &
  Readonly<{
    project_id: string;
    project_name: string;
    searchable: string;
    total: number;
  }>;

export type StatusUpdateProjectList = Readonly<{
  contract_version: string;
  projects: readonly StatusUpdateProjectRow[];
}>;

/** More…: the dates Ch.14 prints, then the two registers the dialog reads. */
export type StatusUpdateDetails = Readonly<{
  contract_version: string;
  update_id: string;
  submitted_date: string;
  held_date: string;
  rejected_date: string;
  applied_date: string;
  overridden_date: string;
  held_date_available: boolean;
  rejected_date_available: boolean;
  activity_id: string;
  activity_name: string;
  project: string;
  wbs: string;
  submitted_user: string;
  activity_codes: ReadonlyArray<{ code_type: string; code_id: string; value: string }>;
  /** Which register the codes came from, or the fallback it had to use. */
  codes_from: string;
  udf_values: ReadonlyArray<{ field: string; value: string }>;
  udfs_from: string;
  outdated: boolean;
  drifted_fields: readonly string[];
}>;

/** The Reviewers card: "any one of the assigned reviewers, or … all assigned reviewers". */
export type StatusUpdateReviewers = Readonly<{
  contract_version: string;
  update_id: string;
  approval_rule: StatusUpdateApprovalRule;
  rule_label: string;
  assigned_reviewer_ids: readonly string[];
  required_reviewer_ids: readonly string[];
  approved_by: readonly string[];
  pending_reviewer_ids: readonly string[];
  reviews: ReadonlyArray<{
    update_id: string;
    reviewer_id: string;
    action: string;
    acted_at: string;
    detail: Readonly<Record<string, unknown>>;
  }>;
}>;

export type StatusUpdateDiscussionEntry = Readonly<{
  entry_id: string;
  author: string;
  body: string;
  posted_at: string;
}>;

export type StatusUpdateDiscussion = Readonly<{
  contract_version: string;
  update_id: string;
  show: StatusUpdateDiscussionFilter;
  order: StatusUpdateDiscussionSort;
  viewer: string;
  entries: readonly StatusUpdateDiscussionEntry[];
}>;

/**
 * One card's answer in a batch.
 *
 * `processed` carries the stored row plus, for an Approve only, the write the progress API
 * reported and the reviewers still owed. `refused` is this card's own reason, which says nothing
 * about the cards around it.
 */
export type StatusUpdateReceipt =
  | Readonly<{
      kind: "processed";
      update_id: string;
      row: StatusUpdateRow;
      applied: boolean;
      write: Readonly<Record<string, string | number | boolean | null>> | null;
      awaiting_reviewer_ids: readonly string[];
    }>
  | Readonly<{
      kind: "refused";
      update_id: string;
      error: string;
      detail: Readonly<Record<string, unknown>>;
    }>;

export type StatusUpdateBatch = Readonly<{
  contract_version: string;
  result: StatusUpdateAction;
  action: StatusUpdateAction;
  selected: number;
  applied: number;
  refused: number;
  receipts: readonly StatusUpdateReceipt[];
}>;

export type StatusUpdateSubmitResult = Readonly<{
  contract_version: string;
  result: "submitted";
  update: StatusUpdateRow;
}>;

export type StatusUpdateDiscussionPost = Readonly<{
  contract_version: string;
  result: "posted";
  entry: StatusUpdateDiscussionEntry;
}>;

/** Send Email records the request against the card; the answer says no transport was claimed. */
export type StatusUpdateEmailReceipt = Readonly<{
  contract_version: string;
  result: "recorded";
  delivered: boolean;
  update_id: string;
  recipients: readonly string[];
}>;

export type StatusUpdateCatalogue = Readonly<{
  contract_version: string;
  locale: string;
  title: string;
  states: ReadonlyArray<{ id: StatusUpdateState; label: string }>;
  filters: ReadonlyArray<{ id: StatusUpdateFilter; label: string }>;
  groups: ReadonlyArray<{ id: StatusUpdateGroup; label: string }>;
  actions: ReadonlyArray<{ id: StatusUpdateAction; label: string }>;
  fields: ReadonlyArray<{ field: string; label: string }>;
}>;

/** The body Ch.14's card list is read with. */
export type StatusUpdateCardFilters = Readonly<{
  state?: StatusUpdateFilter | null;
  groupBy?: StatusUpdateGroup;
  search?: string;
  resourceId?: string | null;
  newestFirst?: boolean;
}>;

export function statusUpdatePath(context: ProjectContext, tail = ""): string {
  const base = `/api/projects/${encodeURIComponent(context.project_id)}/p6/status-update`;
  return tail.length > 0 ? `${base}/${tail}` : base;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function fail<T>(code: StatusUpdateErrorCode, detail?: unknown): ApiResult<T> {
  return {
    ok: false,
    error: {
      code,
      retryable: false,
      message_key: `error.status_update.${code.toLowerCase()}`,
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

function stringOrEmpty(value: unknown): string | null {
  if (value === null || value === undefined) return "";
  return typeof value === "string" ? value : String(value);
}

function nullableString(value: unknown): string | null {
  if (value === null || value === undefined) return null;
  return typeof value === "string" ? value : String(value);
}

function integer(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? Math.trunc(value) : null;
}

function boolean(value: unknown): boolean | null {
  return typeof value === "boolean" ? value : null;
}

function integerOrNull(value: unknown): number | null {
  if (value === null || value === undefined || value === "") return null;
  return integer(value);
}

function stringList(value: unknown): readonly string[] | null {
  if (value === null || value === undefined) return [];
  if (!Array.isArray(value)) return null;
  const out: string[] = [];
  for (const item of value) {
    if (item === null || item === undefined) continue;
    out.push(typeof item === "string" ? item : String(item));
  }
  return out;
}

function recordOfValues(value: unknown): Readonly<Record<string, unknown>> | null {
  return isRecord(value) ? value : null;
}

function recordOfStrings(value: unknown): Readonly<Record<string, string>> | null {
  if (!isRecord(value)) return null;
  const out: Record<string, string> = {};
  for (const [key, item] of Object.entries(value)) {
    if (item === null || item === undefined) continue;
    out[key] = typeof item === "string" ? item : String(item);
  }
  return out;
}

function recordOfScalars(value: unknown): Readonly<Record<string, string | number | boolean | null>> | null {
  if (!isRecord(value)) return null;
  const out: Record<string, string | number | boolean | null> = {};
  for (const [key, item] of Object.entries(value)) {
    if (item === null) {
      out[key] = null;
    } else if (typeof item === "string" || typeof item === "number" || typeof item === "boolean") {
      out[key] = item;
    }
    // A nested value is the write's own business; the dialog only reads the scalars it prints.
  }
  return out;
}

function parseList<T>(
  value: unknown,
  parse: (item: unknown) => T | null,
): readonly T[] | null {
  if (value === null || value === undefined) return null;
  if (!Array.isArray(value)) return null;
  const out: T[] = [];
  for (const item of value) {
    const parsed = parse(item);
    if (parsed === null) return null;
    out.push(parsed);
  }
  return out;
}

function statusUpdateState(value: unknown): StatusUpdateState | null {
  return value === "pending" || value === "held" || value === "rejected" || value === "approved"
    ? value
    : null;
}

function statusUpdateFilterState(value: unknown): StatusUpdateFilter | null {
  return value === "pending" || value === "held" || value === "rejected" ? value : null;
}

function statusUpdateGroup(value: unknown): StatusUpdateGroup | null {
  return value === "project" || value === "resource" || value === "review" ? value : null;
}

function statusUpdateAction(value: unknown): StatusUpdateAction | null {
  return value === "approve"
    || value === "reject"
    || value === "hold"
    || value === "remove_hold"
    || value === "override"
    ? value
    : null;
}

function statusUpdateApprovalRule(value: unknown): StatusUpdateApprovalRule | null {
  return value === "any" || value === "all" ? value : null;
}

function statusUpdateContract(value: unknown): string | null {
  // One contract version is a hard read: a document from another version has different receipts,
  // and rendering it as if it matched is exactly the drift this family's parity rows exist to catch.
  return text(value) === STATUS_UPDATE_API_VERSION ? STATUS_UPDATE_API_VERSION : null;
}

export function statusUpdateField(value: unknown): string | null {
  return requiredText(value);
}

function parseChange(value: unknown): StatusUpdateChange | null {
  if (!isRecord(value)) return null;
  const field = requiredText(value.field);
  if (field === null) return null;
  return Object.freeze({
    field,
    label: stringOrEmpty(value.label) ?? "",
    old: nullableString(value.old),
    new: nullableString(value.new),
    override: nullableString(value.override),
    proposed: nullableString(value.proposed),
    rejection_reason: stringOrEmpty(value.rejection_reason) ?? "",
  });
}

/** The stored row. Shared by the card list, the submit answer and every batch receipt. */
function parseRow(value: unknown): StatusUpdateRow | null {
  if (!isRecord(value)) return null;
  const updateId = requiredText(value.update_id);
  const activityId = requiredText(value.activity_id);
  const state = statusUpdateState(value.state);
  const approvalRule = statusUpdateApprovalRule(value.approval_rule);
  if (updateId === null || activityId === null || state === null || approvalRule === null) {
    return null;
  }
  const changes = parseList(value.changes, parseChange);
  const reviewerIds = stringList(value.reviewer_ids);
  const requiredIds = stringList(value.required_reviewer_ids);
  if (changes === null || reviewerIds === null || requiredIds === null) return null;
  return Object.freeze({
    update_id: updateId,
    project_id: stringOrEmpty(value.project_id) ?? "",
    activity_id: activityId,
    activity_name: stringOrEmpty(value.activity_name) ?? "",
    wbs_id: stringOrEmpty(value.wbs_id) ?? "",
    resource_id: stringOrEmpty(value.resource_id) ?? "",
    submitted_user: stringOrEmpty(value.submitted_user) ?? "",
    submitted_at: stringOrEmpty(value.submitted_at) ?? "",
    state,
    approval_rule: approvalRule,
    reviewer_ids: reviewerIds,
    required_reviewer_ids: requiredIds,
    changes,
    held_at: stringOrEmpty(value.held_at) ?? "",
    rejected_at: stringOrEmpty(value.rejected_at) ?? "",
    applied_at: stringOrEmpty(value.applied_at) ?? "",
    overridden_at: stringOrEmpty(value.overridden_at) ?? "",
    applied_revision: integerOrNull(value.applied_revision),
    hold_reason: stringOrEmpty(value.hold_reason) ?? "",
    rejection_comments: stringOrEmpty(value.rejection_comments) ?? "",
    notify_submitter: boolean(value.notify_submitter) ?? false,
    contract_version: stringOrEmpty(value.contract_version) ?? "",
  });
}

function parseCard(value: unknown): StatusUpdateCard | null {
  const row = parseRow(value);
  if (row === null || !isRecord(value)) return null;
  const activityExists = boolean(value.activity_exists);
  const outdated = boolean(value.outdated);
  const drifted = stringList(value.drifted_fields);
  const approvedBy = stringList(value.approved_by);
  const pendingReviewers = stringList(value.pending_reviewers);
  if (
    activityExists === null
    || outdated === null
    || drifted === null
    || approvedBy === null
    || pendingReviewers === null
  ) {
    return null;
  }
  return Object.freeze({
    ...row,
    activity_exists: activityExists,
    activity_status: nullableString(value.activity_status),
    outdated,
    drifted_fields: drifted,
    approved_by: approvedBy,
    pending_reviewers: pendingReviewers,
  });
}

function parseCounts(value: unknown): StatusUpdateCounts | null {
  if (!isRecord(value)) return null;
  const pending = integer(value.pending);
  const held = integer(value.held);
  const rejected = integer(value.rejected);
  if (pending === null || held === null || rejected === null) return null;
  return Object.freeze({ pending, held, rejected });
}

function parseGroupBlock(value: unknown): StatusUpdateGroupBlock | null {
  if (!isRecord(value)) return null;
  const key = stringOrEmpty(value.key) ?? "";
  const count = integer(value.count);
  const cards = parseList(value.cards, parseCard);
  if (count === null || cards === null) return null;
  return Object.freeze({
    key,
    label: stringOrEmpty(value.label) ?? key,
    count,
    cards,
  });
}

function parseWindow(value: unknown): StatusUpdateWindow | null {
  if (!isRecord(value)) return null;
  const contract = statusUpdateContract(value.contract_version);
  const states = parseList(value.states, statusUpdateState);
  const filters = parseList(value.filters, statusUpdateFilterState);
  const groups = parseList(value.groups, statusUpdateGroup);
  const actions = parseList(value.actions, statusUpdateAction);
  const rules = parseList(value.approval_rules, statusUpdateApprovalRule);
  const discussionFilters = parseList(value.discussion_filters, (item) =>
    item === "all" || item === "sent" || item === "received" ? item : null);
  const discussionSorts = parseList(value.discussion_sorts, (item) =>
    item === "newest" || item === "oldest" ? item : null);
  const fields = parseList(value.fields, (item) => {
    if (!isRecord(item)) return null;
    const field = requiredText(item.field);
    return field === null ? null : Object.freeze({ field, label: stringOrEmpty(item.label) ?? field });
  });
  const reviewPossible = boolean(value.review_possible);
  const buttonRules = recordOfStrings(value.button_rules);
  if (
    contract === null
    || states === null
    || filters === null
    || groups === null
    || actions === null
    || rules === null
    || discussionFilters === null
    || discussionSorts === null
    || fields === null
    || reviewPossible === null
    || buttonRules === null
  ) {
    return null;
  }
  let refusal: StatusUpdateRefusal | null = null;
  if (value.refusal !== null && value.refusal !== undefined && isRecord(value.refusal)) {
    const code = requiredText(value.refusal.code);
    if (code === null) return null;
    refusal = Object.freeze({
      code,
      message_key: stringOrEmpty(value.refusal.message_key) ?? "",
      detail: recordOfStrings(value.refusal.detail) ?? {},
    });
  }
  return Object.freeze({
    contract_version: contract,
    privilege: stringOrEmpty(value.privilege) ?? "",
    states,
    filters,
    groups,
    actions,
    approval_rules: rules,
    discussion_filters: discussionFilters,
    discussion_sorts: discussionSorts,
    fields,
    review_possible: reviewPossible,
    refusal,
    button_rules: buttonRules,
  });
}

function parseCardList(value: unknown): StatusUpdateCardList | null {
  if (!isRecord(value)) return null;
  const contract = statusUpdateContract(value.contract_version);
  const counts = parseCounts(value.counts);
  const total = integer(value.total);
  const groups = parseList(value.groups, parseGroupBlock);
  if (contract === null || counts === null || total === null || groups === null) return null;
  // `state` is null when no filter is applied, which is the "show me everything awaiting review"
  // read the dialog makes before the user picks one of Help's three views.
  if (value.state !== null && statusUpdateFilterState(value.state) === null) return null;
  // An answer without the group vocabulary is a document from another contract version: rendering
  // it as "project" would silently regroup cards the server grouped some other way.
  const groupBy = statusUpdateGroup(value.group_by);
  if (groupBy === null) return null;
  return Object.freeze({
    contract_version: contract,
    state: value.state === null ? null : statusUpdateFilterState(value.state),
    group_by: groupBy,
    counts,
    total,
    groups,
  });
}

function parseProjectRow(value: unknown): StatusUpdateProjectRow | null {
  if (!isRecord(value)) return null;
  const projectId = requiredText(value.project_id);
  const counts = parseCounts(value);
  const total = integer(value.total);
  if (projectId === null || counts === null || total === null) return null;
  return Object.freeze({
    project_id: projectId,
    project_name: stringOrEmpty(value.project_name) ?? "",
    searchable: stringOrEmpty(value.searchable) ?? projectId.toLowerCase(),
    ...counts,
    total,
  });
}

function parseProjectList(value: unknown): StatusUpdateProjectList | null {
  if (!isRecord(value)) return null;
  const contract = statusUpdateContract(value.contract_version);
  const projects = parseList(value.projects, parseProjectRow);
  if (contract === null || projects === null) return null;
  return Object.freeze({ contract_version: contract, projects });
}

function parseCodeRow(value: unknown): { code_type: string; code_id: string; value: string } | null {
  if (!isRecord(value)) return null;
  return Object.freeze({
    code_type: stringOrEmpty(value.code_type) ?? "",
    code_id: stringOrEmpty(value.code_id) ?? "",
    value: stringOrEmpty(value.value) ?? "",
  });
}

function parseUdfRow(value: unknown): { field: string; value: string } | null {
  if (!isRecord(value)) return null;
  return Object.freeze({
    field: stringOrEmpty(value.field) ?? "",
    value: stringOrEmpty(value.value) ?? "",
  });
}

function parseDetails(value: unknown): StatusUpdateDetails | null {
  if (!isRecord(value)) return null;
  const contract = statusUpdateContract(value.contract_version);
  const updateId = requiredText(value.update_id);
  const activityId = stringOrEmpty(value.activity_id);
  const outdated = boolean(value.outdated);
  const drifted = stringList(value.drifted_fields);
  const codes = parseList(value.activity_codes, parseCodeRow);
  const udfs = parseList(value.udf_values, parseUdfRow);
  if (
    contract === null
    || updateId === null
    || activityId === null
    || outdated === null
    || drifted === null
    || codes === null
    || udfs === null
  ) {
    return null;
  }
  return Object.freeze({
    contract_version: contract,
    update_id: updateId,
    submitted_date: stringOrEmpty(value.submitted_date) ?? "",
    held_date: stringOrEmpty(value.held_date) ?? "",
    rejected_date: stringOrEmpty(value.rejected_date) ?? "",
    applied_date: stringOrEmpty(value.applied_date) ?? "",
    overridden_date: stringOrEmpty(value.overridden_date) ?? "",
    held_date_available: boolean(value.held_date_available) ?? false,
    rejected_date_available: boolean(value.rejected_date_available) ?? false,
    activity_id: activityId,
    activity_name: stringOrEmpty(value.activity_name) ?? "",
    project: stringOrEmpty(value.project) ?? "",
    wbs: stringOrEmpty(value.wbs) ?? "",
    submitted_user: stringOrEmpty(value.submitted_user) ?? "",
    activity_codes: codes,
    codes_from: stringOrEmpty(value.codes_from) ?? "",
    udf_values: udfs,
    udfs_from: stringOrEmpty(value.udfs_from) ?? "",
    outdated,
    drifted_fields: drifted,
  });
}

function parseReviewRow(value: unknown): StatusUpdateReviewers["reviews"][number] | null {
  if (!isRecord(value)) return null;
  const reviewerId = stringOrEmpty(value.reviewer_id);
  const action = requiredText(value.action);
  if (reviewerId === null || action === null) return null;
  return Object.freeze({
    update_id: stringOrEmpty(value.update_id) ?? "",
    reviewer_id: reviewerId,
    action,
    acted_at: stringOrEmpty(value.acted_at) ?? "",
    detail: recordOfValues(value.detail) ?? {},
  });
}

function parseReviewers(value: unknown): StatusUpdateReviewers | null {
  if (!isRecord(value)) return null;
  const contract = statusUpdateContract(value.contract_version);
  const updateId = requiredText(value.update_id);
  const rule = statusUpdateApprovalRule(value.approval_rule);
  const assigned = stringList(value.assigned_reviewer_ids);
  const required = stringList(value.required_reviewer_ids);
  const approved = stringList(value.approved_by);
  const pending = stringList(value.pending_reviewer_ids);
  const reviews = parseList(value.reviews, parseReviewRow);
  if (
    contract === null
    || updateId === null
    || rule === null
    || assigned === null
    || required === null
    || approved === null
    || pending === null
    || reviews === null
  ) {
    return null;
  }
  return Object.freeze({
    contract_version: contract,
    update_id: updateId,
    approval_rule: rule,
    rule_label: stringOrEmpty(value.rule_label) ?? "",
    assigned_reviewer_ids: assigned,
    required_reviewer_ids: required,
    approved_by: approved,
    pending_reviewer_ids: pending,
    reviews,
  });
}

function parseDiscussionEntry(value: unknown): StatusUpdateDiscussionEntry | null {
  if (!isRecord(value)) return null;
  const entryId = stringOrEmpty(value.entry_id);
  const author = stringOrEmpty(value.author);
  const body = text(value.body);
  if (entryId === null || author === null || body === null) return null;
  return Object.freeze({
    entry_id: entryId,
    author,
    body,
    posted_at: stringOrEmpty(value.posted_at) ?? "",
  });
}

function parseDiscussion(value: unknown): StatusUpdateDiscussion | null {
  if (!isRecord(value)) return null;
  const contract = statusUpdateContract(value.contract_version);
  const updateId = requiredText(value.update_id);
  const show = value.show === "all" || value.show === "sent" || value.show === "received"
    ? value.show
    : null;
  const order = value.order === "newest" || value.order === "oldest" ? value.order : null;
  const entries = parseList(value.entries, parseDiscussionEntry);
  if (contract === null || updateId === null || show === null || order === null || entries === null) {
    return null;
  }
  return Object.freeze({
    contract_version: contract,
    update_id: updateId,
    show,
    order,
    viewer: stringOrEmpty(value.viewer) ?? "",
    entries,
  });
}

function parseReceipt(value: unknown): StatusUpdateReceipt | null {
  if (!isRecord(value)) return null;
  const updateId = stringOrEmpty(value.update_id) ?? "";
  if (value.result === "refused") {
    const error = requiredText(value.error);
    if (error === null) return null;
    return Object.freeze({
      kind: "refused",
      update_id: updateId,
      error,
      detail: recordOfValues(value.detail) ?? {},
    });
  }
  const row = parseRow(value);
  if (row === null) return null;
  // Only Approve carries the write; Hold, Reject and Override answer with the stored row alone.
  const hasWrite = isRecord(value.write);
  return Object.freeze({
    kind: "processed",
    update_id: row.update_id,
    row,
    applied: boolean(value.applied) ?? false,
    write: hasWrite ? recordOfScalars(value.write) : null,
    awaiting_reviewer_ids: stringList(value.awaiting_reviewer_ids) ?? [],
  });
}

function parseBatch(value: unknown): StatusUpdateBatch | null {
  if (!isRecord(value)) return null;
  const contract = statusUpdateContract(value.contract_version);
  const action = statusUpdateAction(value.action) ?? statusUpdateAction(value.result);
  const selected = integer(value.selected);
  const applied = integer(value.applied);
  const refused = integer(value.refused);
  const receipts = parseList(value.receipts, parseReceipt);
  if (
    contract === null
    || action === null
    || selected === null
    || applied === null
    || refused === null
    || receipts === null
  ) {
    return null;
  }
  if (receipts.length !== selected) return null;
  return Object.freeze({
    contract_version: contract,
    result: action,
    action,
    selected,
    applied,
    refused,
    receipts,
  });
}

function parseSubmitResult(value: unknown): StatusUpdateSubmitResult | null {
  if (!isRecord(value)) return null;
  const contract = statusUpdateContract(value.contract_version);
  const row = parseRow(value.update);
  if (contract === null || row === null || value.result !== "submitted") return null;
  return Object.freeze({ contract_version: contract, result: "submitted", update: row });
}

function parseDiscussionPost(value: unknown): StatusUpdateDiscussionPost | null {
  if (!isRecord(value)) return null;
  const contract = statusUpdateContract(value.contract_version);
  const entry = parseDiscussionEntry(value.entry);
  if (contract === null || entry === null || value.result !== "posted") return null;
  return Object.freeze({ contract_version: contract, result: "posted", entry });
}

function parseEmailReceipt(value: unknown): StatusUpdateEmailReceipt | null {
  if (!isRecord(value)) return null;
  const contract = statusUpdateContract(value.contract_version);
  const updateId = requiredText(value.update_id);
  const delivered = boolean(value.delivered);
  const recipients = stringList(value.recipients);
  if (contract === null || updateId === null || delivered === null || recipients === null) {
    return null;
  }
  return Object.freeze({
    contract_version: contract,
    result: "recorded",
    delivered,
    update_id: updateId,
    recipients,
  });
}

function parseCatalogueBlock(
  value: unknown,
  idOf: (item: unknown) => string | null,
): ReadonlyArray<{ id: string; label: string }> | null {
  return parseList(value, (item) => {
    if (!isRecord(item)) return null;
    const id = idOf(item.id);
    if (id === null) return null;
    return Object.freeze({ id, label: stringOrEmpty(item.label) ?? id });
  });
}

function parseCatalogue(value: unknown): StatusUpdateCatalogue | null {
  if (!isRecord(value)) return null;
  const contract = statusUpdateContract(value.contract_version);
  const locale = requiredText(value.locale);
  const title = requiredText(value.title);
  const states = parseCatalogueBlock(value.states, statusUpdateState);
  const filters = parseCatalogueBlock(value.filters, statusUpdateFilterState);
  const groups = parseCatalogueBlock(value.groups, statusUpdateGroup);
  const actions = parseCatalogueBlock(value.actions, statusUpdateAction);
  const fields = parseList(value.fields, (item) => {
    if (!isRecord(item)) return null;
    const field = requiredText(item.field);
    return field === null ? null : Object.freeze({ field, label: stringOrEmpty(item.label) ?? field });
  });
  if (
    contract === null
    || locale === null
    || title === null
    || states === null
    || filters === null
    || groups === null
    || actions === null
    || fields === null
  ) {
    return null;
  }
  return Object.freeze({
    contract_version: contract,
    locale,
    title,
    states: states as ReadonlyArray<{ id: StatusUpdateState; label: string }>,
    filters: filters as ReadonlyArray<{ id: StatusUpdateFilter; label: string }>,
    groups: groups as ReadonlyArray<{ id: StatusUpdateGroup; label: string }>,
    actions: actions as ReadonlyArray<{ id: StatusUpdateAction; label: string }>,
    fields,
  });
}

/** Every read and write lands here, so a document the server did not send stops now. */
function load<T>(
  result: ApiResult<unknown>,
  parse: (value: unknown) => T | null,
): ApiResult<T> {
  if (!result.ok) return { ok: false, error: result.error };
  const parsed = parse(result.data);
  return parsed === null ? fail<T>("INVALID_STATUS_UPDATE_RESPONSE") : { ok: true, data: parsed };
}

function queryPairs(pairs: ReadonlyArray<readonly [string, string | null | undefined]>): string {
  const kept = pairs.filter(([, value]) => value !== null && value !== undefined && value !== "");
  return kept.length === 0 ? "" : `?${kept.map(([key, value]) =>
    `${key}=${encodeURIComponent(String(value))}`).join("&")}`;
}

export function statusUpdateCardsQuery(filters: StatusUpdateCardFilters): string {
  return queryPairs([
    ["state", filters.state ?? null],
    ["group_by", filters.groupBy ?? null],
    ["search", filters.search?.trim() ?? ""],
    ["resource_id", filters.resourceId ?? null],
    // The router's default is newest-first, so "no" is the only way to ask for the other order.
    ["newest", filters.newestFirst === false ? "no" : null],
  ]);
}

export function statusUpdateDiscussionQuery(
  filters: { viewer?: string; show?: StatusUpdateDiscussionFilter; order?: StatusUpdateDiscussionSort },
): string {
  return queryPairs([
    ["viewer", filters.viewer ?? ""],
    ["show", filters.show ?? null],
    ["order", filters.order ?? null],
  ]);
}

// --------------------------------------------------------------------------- reads

/** Tools ▸ Approvals ▸ Status Updates: the dialog's vocabulary and whether review is possible now. */
export async function readStatusUpdateWindow(
  transport: ApiTransport,
  context: ProjectContext,
): Promise<ApiResult<StatusUpdateWindow>> {
  return load(await transport.get<unknown>(statusUpdatePath(context), context), parseWindow);
}

/** Field, state, action and group labels for the shell's language (Help's RTL/LTR surfaces read it). */
export async function readStatusUpdateCatalogue(
  transport: ApiTransport,
  context: ProjectContext,
  locale = "en",
): Promise<ApiResult<StatusUpdateCatalogue>> {
  const query = locale === "en" ? "" : `?locale=${encodeURIComponent(locale)}`;
  return load(
    await transport.get<unknown>(`${statusUpdatePath(context, "catalogue")}${query}`, context),
    parseCatalogue,
  );
}

/** The Status Cards, grouped and counted as Ch.14 presents them. */
export async function listStatusUpdateCards(
  transport: ApiTransport,
  context: ProjectContext,
  filters: StatusUpdateCardFilters = {},
): Promise<ApiResult<StatusUpdateCardList>> {
  return load(
    await transport.get<unknown>(
      `${statusUpdatePath(context, "cards")}${statusUpdateCardsQuery(filters)}`,
      context,
    ),
    parseCardList,
  );
}

/** The Project List with the three counts Ch.14 prints beside each project. */
export async function listStatusUpdateProjects(
  transport: ApiTransport,
  context: ProjectContext,
  search = "",
): Promise<ApiResult<StatusUpdateProjectList>> {
  const query = search.trim().length > 0 ? `?search=${encodeURIComponent(search.trim())}` : "";
  return load(
    await transport.get<unknown>(`${statusUpdatePath(context, "projects")}${query}`, context),
    parseProjectList,
  );
}

/** More…: the dates, the activity codes and the UDFs, and which register each came from. */
export async function readStatusUpdateDetails(
  transport: ApiTransport,
  context: ProjectContext,
  updateId: string,
): Promise<ApiResult<StatusUpdateDetails>> {
  if (updateId.trim().length === 0) {
    return fail<StatusUpdateDetails>("STATUS_UPDATE_FIELD_UNKNOWN", { field: "update_id" });
  }
  return load(
    await transport.get<unknown>(
      statusUpdatePath(context, encodeURIComponent(updateId.trim())),
      context,
    ),
    parseDetails,
  );
}

export async function readStatusUpdateReviewers(
  transport: ApiTransport,
  context: ProjectContext,
  updateId: string,
): Promise<ApiResult<StatusUpdateReviewers>> {
  if (updateId.trim().length === 0) {
    return fail<StatusUpdateReviewers>("STATUS_UPDATE_FIELD_UNKNOWN", { field: "update_id" });
  }
  return load(
    await transport.get<unknown>(
      statusUpdatePath(context, `${encodeURIComponent(updateId.trim())}/reviewers`),
      context,
    ),
    parseReviewers,
  );
}

export async function readStatusUpdateDiscussion(
  transport: ApiTransport,
  context: ProjectContext,
  updateId: string,
  filters: {
    viewer?: string;
    show?: StatusUpdateDiscussionFilter;
    order?: StatusUpdateDiscussionSort;
  } = {},
): Promise<ApiResult<StatusUpdateDiscussion>> {
  if (updateId.trim().length === 0) {
    return fail<StatusUpdateDiscussion>("STATUS_UPDATE_FIELD_UNKNOWN", { field: "update_id" });
  }
  return load(
    await transport.get<unknown>(
      statusUpdatePath(context, `${encodeURIComponent(updateId.trim())}/discussion`)
        + statusUpdateDiscussionQuery(filters),
      context,
    ),
    parseDiscussion,
  );
}

// --------------------------------------------------------------------------- writes

/**
 * The submission surface, which stands in for P6 Team Member Web in this preview.
 *
 * `proposed` is Help's New column as a {field: value} map, and the server computes the Old column
 * from the stored activity; `expected_revision` is that record's revision, so a submission made
 * against a moved activity is refused rather than queued against a number nobody holds any more.
 */
export async function submitStatusUpdate(
  transport: ApiTransport,
  context: ProjectContext,
  body: Readonly<{
    activity_id: string;
    expected_revision: number;
    proposed?: Readonly<Record<string, string | number | null>>;
    changes?: readonly Readonly<{ field: string; old?: string | null; new?: string | null }>[];
    update_id?: string;
    reviewer_ids?: readonly string[];
    required_reviewer_ids?: readonly string[];
    approval_rule?: StatusUpdateApprovalRule;
    submitted_user?: string;
  }>,
): Promise<ApiResult<StatusUpdateSubmitResult>> {
  if (body.activity_id.trim().length === 0) {
    return fail<StatusUpdateSubmitResult>("STATUS_UPDATE_FIELD_UNKNOWN", { field: "activity_id" });
  }
  if (body.proposed === undefined && body.changes === undefined) {
    return fail<StatusUpdateSubmitResult>("NO_CHANGES_SUBMITTED");
  }
  const payload: Record<string, unknown> = { ...body };
  if (body.proposed !== undefined) {
    payload.proposed = trimProposed(body.proposed);
  }
  return load(
    await transport.post<Record<string, unknown>, unknown>(
      statusUpdatePath(context, "submit"),
      payload,
      context,
    ),
    parseSubmitResult,
  );
}

/**
 * Values are sent stripped because the router echoes what it stored, and the dialog compares its
 * own fields against that echo: " 55 " would otherwise read as a card that no longer matches.
 */
export function trimProposed(
  values: Readonly<Record<string, string | number | null>>,
): Readonly<Record<string, string | number | null>> {
  const out: Record<string, string | number | null> = {};
  for (const [field, value] of Object.entries(values)) {
    out[field] = typeof value === "string" ? value.trim() : value;
  }
  return Object.freeze(out);
}

/** Override's retype, keyed by field for one card or by update id for a batch of cards. */
export function overrideValuesBody(
  values: Readonly<Record<string, string | null>> | Readonly<Record<string, Readonly<Record<string, string | null>>>>,
): Readonly<Record<string, unknown>> {
  const out: Record<string, unknown> = {};
  for (const [key, value] of Object.entries(values)) {
    out[key] = typeof value === "object" && value !== null
      ? trimProposed(value as Readonly<Record<string, string | number | null>>)
      : value === null
        ? null
        : String(value).trim();
  }
  return Object.freeze(out);
}

function idsBody(updateIds: readonly string[]): Readonly<{ update_ids: readonly string[] }> {
  return Object.freeze({
    update_ids: Object.freeze(updateIds.map((id) => id.trim()).filter((id) => id.length > 0)),
  });
}

export async function approveStatusUpdates(
  transport: ApiTransport,
  context: ProjectContext,
  updateIds: readonly string[],
): Promise<ApiResult<StatusUpdateBatch>> {
  return load(
    await transport.post<Readonly<{ update_ids: readonly string[] }>, unknown>(
      statusUpdatePath(context, "approve"),
      idsBody(updateIds),
      context,
    ),
    parseBatch,
  );
}

/** Reject dialog box: per-field reasons, Comments, and the notify checkbox. */
export async function rejectStatusUpdates(
  transport: ApiTransport,
  context: ProjectContext,
  updateIds: readonly string[],
  options: { comments?: string; reasons?: Readonly<Record<string, string>>; notify?: boolean } = {},
): Promise<ApiResult<StatusUpdateBatch>> {
  const body: Record<string, unknown> = { ...idsBody(updateIds) };
  if (options.comments !== undefined && options.comments.trim().length > 0) {
    body.comments = options.comments.trim();
  }
  if (options.reasons !== undefined) {
    body.reasons = trimProposed(options.reasons);
  }
  if (options.notify !== undefined) body.notify = options.notify;
  return load(
    await transport.post<Record<string, unknown>, unknown>(
      statusUpdatePath(context, "reject"),
      body,
      context,
    ),
    parseBatch,
  );
}

/** Hold, printed only in Pending view. */
export async function holdStatusUpdates(
  transport: ApiTransport,
  context: ProjectContext,
  updateIds: readonly string[],
  reason = "",
): Promise<ApiResult<StatusUpdateBatch>> {
  const body: Record<string, unknown> = { ...idsBody(updateIds) };
  if (reason.trim().length > 0) body.reason = reason.trim();
  return load(
    await transport.post<Record<string, unknown>, unknown>(
      statusUpdatePath(context, "hold"),
      body,
      context,
    ),
    parseBatch,
  );
}

/** Remove Hold, printed only in Held view. */
export async function removeStatusUpdateHold(
  transport: ApiTransport,
  context: ProjectContext,
  updateIds: readonly string[],
): Promise<ApiResult<StatusUpdateBatch>> {
  return load(
    await transport.post<Readonly<{ update_ids: readonly string[] }>, unknown>(
      statusUpdatePath(context, "remove-hold"),
      idsBody(updateIds),
      context,
    ),
    parseBatch,
  );
}

/** Override dialog box: retype the New column, and the card stays where it was awaiting approval. */
export async function overrideStatusUpdates(
  transport: ApiTransport,
  context: ProjectContext,
  updateIds: readonly string[],
  values: Readonly<Record<string, unknown>>,
  notify = false,
): Promise<ApiResult<StatusUpdateBatch>> {
  const body: Record<string, unknown> = { ...idsBody(updateIds), values };
  if (notify) body.notify = true;
  return load(
    await transport.post<Record<string, unknown>, unknown>(
      statusUpdatePath(context, "override"),
      body,
      context,
    ),
    parseBatch,
  );
}

/** Discussion ▸ Post: "Type your comments … then click Post". */
export async function postStatusUpdateDiscussion(
  transport: ApiTransport,
  context: ProjectContext,
  updateId: string,
  body: string,
): Promise<ApiResult<StatusUpdateDiscussionPost>> {
  if (updateId.trim().length === 0) {
    return fail<StatusUpdateDiscussionPost>("STATUS_UPDATE_FIELD_UNKNOWN", { field: "update_id" });
  }
  if (body.trim().length === 0) return fail<StatusUpdateDiscussionPost>("EMPTY_DISCUSSION_ENTRY");
  return load(
    await transport.post<Readonly<{ body: string }>, unknown>(
      statusUpdatePath(context, `${encodeURIComponent(updateId.trim())}/discussion`),
      Object.freeze({ body }),
      context,
    ),
    parseDiscussionPost,
  );
}

/** Send Email on one card. The receipt says what was recorded and that nothing was delivered. */
export async function sendStatusUpdateEmail(
  transport: ApiTransport,
  context: ProjectContext,
  updateId: string,
  options: { note?: string; recipients?: readonly string[] } = {},
): Promise<ApiResult<StatusUpdateEmailReceipt>> {
  if (updateId.trim().length === 0) {
    return fail<StatusUpdateEmailReceipt>("STATUS_UPDATE_FIELD_UNKNOWN", { field: "update_id" });
  }
  return load(
    await transport.post<Readonly<{ note?: string; recipients?: readonly string[] }>, unknown>(
      statusUpdatePath(context, `${encodeURIComponent(updateId.trim())}/email`),
      Object.freeze({
        ...(options.note === undefined ? {} : { note: options.note }),
        recipients: Object.freeze([...(options.recipients ?? [])]),
      }),
      context,
    ),
    parseEmailReceipt,
  );
}

// --------------------------------------------------------------------------- dialog rules

/**
 * Which view a button belongs to, straight from Ch.14: "Hold … is only available in Pending view"
 * and "Remove Hold … only available in Held view". Nothing else is printed, so nothing else is
 * restricted here — the engine's own state machine refuses what Help does not allow, and the
 * refusal reaches the dialog as `STATE_NOT_ALLOWED` on that card's receipt.
 */
export function statusUpdateButtonViewRule(
  action: StatusUpdateAction,
): { readonly view: StatusUpdateFilter | null; readonly help: string } {
  if (action === "hold") {
    return Object.freeze({
      view: "pending" as StatusUpdateFilter,
      help: "Hold: Places the status update on hold. This button is only available in Pending view.",
    });
  }
  if (action === "remove_hold") {
    return Object.freeze({
      view: "held" as StatusUpdateFilter,
      help: "Remove Hold: Removes any holds on status updates; only available in Held view.",
    });
  }
  return Object.freeze({ view: null, help: "" });
}

/** Whether a button may be offered for the cards the dialog currently shows. */
export function statusUpdateActionIsAvailable(
  action: StatusUpdateAction,
  view: StatusUpdateFilter | null,
  selectedCount: number,
): boolean {
  if (selectedCount <= 0) return false;
  const rule = statusUpdateButtonViewRule(action);
  return rule.view === null || rule.view === view;
}

/** Every card id in a card list, in the groups' own order: what Select All selects. */
export function statusUpdateAllCardIds(list: StatusUpdateCardList): readonly string[] {
  const ids: string[] = [];
  for (const group of list.groups) {
    for (const card of group.cards) ids.push(card.update_id);
  }
  return Object.freeze(ids);
}

/** The fields a card's change set proposes, in Help's row order — Override's editable column. */
export function statusUpdateChangeFields(card: StatusUpdateRow): readonly string[] {
  return Object.freeze(card.changes.map((change) => change.field));
}

/** The value the New column currently states, which is the override when there is one. */
export function statusUpdateProposedValue(change: StatusUpdateChange): string | null {
  return change.proposed ?? change.override ?? change.new;
}

/** How many of a batch's receipts were refused, which is what decides the dialog's notice. */
export function statusUpdateBatchOutcome(batch: StatusUpdateBatch): {
  readonly kind: "applied" | "partial" | "refused";
  readonly message: string;
} {
  if (batch.refused === 0) {
    return Object.freeze({
      kind: "applied" as const,
      message: `${batch.applied} of ${batch.selected} status updates processed.`,
    });
  }
  if (batch.applied > 0) {
    return Object.freeze({
      kind: "partial" as const,
      message: `${batch.applied} of ${batch.selected} status updates processed; ${batch.refused} refused.`,
    });
  }
  return Object.freeze({
    kind: "refused" as const,
    message: `None of the ${batch.selected} selected status updates were processed.`,
  });
}
