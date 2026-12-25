/**
 * The part of the Global Change contract this browser *sends*, plus the code
 * vocabulary the two routers answer with.
 *
 * `global-change-api.ts` owns the read side (parsers and calls) and re-exports
 * everything here, so a caller still imports one module. Splitting the sent
 * document from the parsed one keeps each file small enough to audit against the
 * Python routers it mirrors: `global_change_definition.py` for the register's
 * allowed keys, `global_change_api.py` for the engine's plan body.
 */
export const GLOBAL_CHANGE_DEFINITIONS_API_VERSION = "p6-global-change-definitions.v1";
export const GLOBAL_CHANGE_ENGINE_API_VERSION = "p6-global-change-api.v1";

/** The only subject the shipped engine evaluates; the register stores others' names. */
export const GLOBAL_CHANGE_SUPPORTED_SUBJECT = "activities" as const;
export type GlobalChangeSubject =
  | "activities"
  | "activity-resource-assignments"
  | "project-expenses";
export type GlobalChangeAudience = "current-user" | "all-users" | "another-user";
export type GlobalChangeMatchMode = "all" | "any";
export type GlobalChangeFieldKind = "text" | "enum" | "decimal" | "integer" | "date" | "boolean";
export type GlobalChangeFilterOperator =
  | "equals" | "not_equals" | "in" | "not_in"
  | "less_than" | "less_or_equal" | "greater_than" | "greater_or_equal"
  | "before" | "on_or_before" | "after" | "on_or_after"
  | "is_true" | "is_false"
  // Text only: the substring pair Edit > Replace needs, because Help replaces the text a search
  // found (pages.txt:3030-3032) and equality cannot name a partial hit.
  | "contains" | "not_contains";
export type GlobalChangeAssignmentOperator =
  | "set" | "add" | "subtract" | "add_days" | "subtract_days" | "replace_text";

export type GlobalChangeScalar = string | number | boolean;
/**
 * The pair `replace_text` carries: the text to find and the text to put in its place. It is the
 * only assignment operand that is not a value in the field's own domain, which is why it travels
 * as an object and why the server keeps it out of the field serializer.
 */
export type GlobalChangeReplacement = Readonly<{ find: string; replace: string }>;
/** `in` / `not_in` carry a list; `is_true` / `is_false` carry nothing. */
export type GlobalChangeConditionValue = GlobalChangeScalar | readonly GlobalChangeScalar[] | null;
/**
 * `replace_text` is the one assignment whose operand is not a value in the field's own domain. The
 * engine reads the `{find, replace}` pair as that operand (src/construction_pm/global_change_api.py:352-363,
 * reached from :532-534), so the pair belongs on `value` in anything that is posted. `replacement`
 * is only how the client models a statement it read back (apps/web/src/workspace-global-changes.ts:538-548);
 * it is not a wire field, and the served preview refuses a body that sends it as one.
 */
export type GlobalChangeAssignmentValue = GlobalChangeScalar | GlobalChangeReplacement | null;

export type GlobalChangeCondition = Readonly<{
  field: string;
  operator: GlobalChangeFilterOperator;
  value: GlobalChangeConditionValue;
}>;

export type GlobalChangeAssignment = Readonly<{
  field: string;
  operator: GlobalChangeAssignmentOperator;
  value: GlobalChangeAssignmentValue;
  /** Only `replace_text` carries this; every other operator keeps its operand in `value`. */
  replacement?: GlobalChangeReplacement;
}>;

/** One stored If/Then statement. `position` is the run order, not cosmetics. */
/**
 * The editable shape the window holds. Drafts are mutable on purpose: the Change
 * area rewrites them row by row, and only `definitionDocument` turns them back
 * into the wire form the register validates.
 */

/** The register's `kind` discriminators, one per document the client sends. */
const DEFINITION_KINDS = {
  document: "global_change_definition_document",
  copy: "global_change_definition_copy",
  availability: "global_change_definition_availability",
  runPlan: "global_change_definition_run_plan",
  runRecord: "global_change_definition_run_record",
} as const;

/** What a drive reports per statement position through `/run-record`. */
/**
 * The three words the register's fold recognises. `_summarise_results` counts
 * anything else as failed, which is the safe direction: a malformed report can
 * inflate the failed column but never the applied one.
 */
export type GlobalChangeRunOutcome = "applied" | "skipped" | "failed";

export type GlobalChangeRunRecordItem = Readonly<{
  position: number;
  /** One of `GlobalChangeRunOutcome`, or a refusal code the drive wants preserved verbatim. */
  status: string;
  run_id: string | null;
}>;

export type GlobalChangeStatementDraft = {
  match: GlobalChangeMatchMode;
  conditions: GlobalChangeCondition[];
  assignments: GlobalChangeAssignment[];
};

export type GlobalChangeDefinitionInput = {
  name: string;
  subject: string;
  available_to: GlobalChangeAudience;
  shared_with?: string | null;
  statements: readonly GlobalChangeStatementDraft[];
};

/** Every code the two routers can answer with, so the window can localize each. */
export type GlobalChangeErrorCode =
  | "SESSION_REQUIRED"
  | "AUTHORIZATION_DENIED"
  | "CROSS_SCOPE_ACCESS"
  | "METHOD_NOT_ALLOWED"
  | "REQUEST_BODY_INVALID"
  | "PRIVILEGE_DENIED"
  | "MODULE_DENIED"
  | "TRANSPORT_UNAVAILABLE"
  | "INVALID_GLOBAL_CHANGE_RESPONSE"
  | "GLOBAL_CHANGE_DEFINITION_WRITE_NOT_AUTHORIZED"
  | "GLOBAL_CHANGE_DEFINITION_CONTRACT_VERSION_UNSUPPORTED"
  | "GLOBAL_CHANGE_DEFINITION_KIND_REQUIRED"
  | "GLOBAL_CHANGE_DEFINITION_NAME_REQUIRED"
  | "GLOBAL_CHANGE_VALUE_INVALID"
  | "GLOBAL_CHANGE_DEFINITION_UNKNOWN_FIELD"
  | "GLOBAL_CHANGE_DEFINITION_REVISION_REQUIRED"
  | "GLOBAL_CHANGE_DEFINITION_ID_MISMATCH"
  | "GLOBAL_CHANGE_DEFINITION_NOT_FOUND"
  | "GLOBAL_CHANGE_DEFINITION_NOT_OWNED"
  | "GLOBAL_CHANGE_DEFINITION_NAME_TAKEN"
  | "GLOBAL_CHANGE_DEFINITION_REVISION_CONFLICT"
  | "GLOBAL_CHANGE_DEFINITION_GLOBAL_NOT_AUTHORIZED"
  | "GLOBAL_CHANGE_DEFINITION_SHARED_WITH_REQUIRED"
  | "GLOBAL_CHANGE_DEFINITION_STATEMENTS_REQUIRED"
  | "GLOBAL_CHANGE_DEFINITION_TOO_MANY_STATEMENTS"
  | "GLOBAL_CHANGE_DEFINITION_STATEMENT_UNKNOWN_FIELD"
  | "GLOBAL_CHANGE_DEFINITION_STATEMENT_INVALID"
  | "GLOBAL_CHANGE_DEFINITION_DIGEST_MISMATCH"
  | "GLOBAL_CHANGE_DEFINITION_PLAN_ID_REQUIRED"
  | "GLOBAL_CHANGE_DEFINITION_AVAILABILITY_UNSUPPORTED"
  | "GLOBAL_CHANGE_DEFINITION_NAME_TOO_LONG"
  | "GLOBAL_CHANGE_DEFINITION_NAME_INVALID"
  | "GLOBAL_CHANGE_DEFINITION_SHARED_WITH_UNEXPECTED"
  | "GLOBAL_CHANGE_DEFINITION_RUN_RECORD_UNSUPPORTED"
  | "GLOBAL_CHANGE_PLAN_REQUIRED"
  | "GLOBAL_CHANGE_SUBJECT_UNSUPPORTED"
  | "GLOBAL_CHANGE_FILTER_REQUIRED"
  | "GLOBAL_CHANGE_FIELDS_REQUIRED"
  | "GLOBAL_CHANGE_CONDITION_INVALID"
  | "GLOBAL_CHANGE_ASSIGNMENT_INVALID"
  | "GLOBAL_CHANGE_FIELD_UNSUPPORTED"
  | "GLOBAL_CHANGE_OPERATOR_UNSUPPORTED"
  | "GLOBAL_CHANGE_TYPE_MISMATCH"
  | "GLOBAL_CHANGE_ASSIGNMENT_FIELD_READ_ONLY"
  | "GLOBAL_CHANGE_EXPRESSION_UNSUPPORTED"
  | "GLOBAL_CHANGE_CONTRACT_VERSION_UNSUPPORTED"
  | "GLOBAL_CHANGE_NO_MATCHES"
  | "GLOBAL_CHANGE_REVISION_CONFLICT"
  | "GLOBAL_CHANGE_PREVIEW_REQUIRED"
  | "GLOBAL_CHANGE_PREVIEW_NOT_FOUND"
  | "GLOBAL_CHANGE_PREVIEW_EXPIRED"
  | "GLOBAL_CHANGE_PREVIEW_STALE"
  | "GLOBAL_CHANGE_PREVIEW_CONSUMED"
  | "GLOBAL_CHANGE_PREVIEW_FORBIDDEN"
  | "GLOBAL_CHANGE_IDEMPOTENCY_KEY_REUSE"
  | "GLOBAL_CHANGE_SELECTION_EMPTY"
  | "GLOBAL_CHANGE_SELECTION_UNKNOWN"
  | "GLOBAL_CHANGE_APPLY_FAILED"
  | "GLOBAL_CHANGE_RUN_NOT_FOUND"
  | "GLOBAL_CHANGE_RUN_IMMUTABLE";

/**
 * Localized reading of each code. The server's `message_key` is a lookup string,
 * not user copy, so the window shows this text and keeps the code beside it for
 * support — never the raw JSON envelope.
 */
export const GLOBAL_CHANGE_ERROR_MESSAGES: Readonly<
  Record<GlobalChangeErrorCode, Readonly<{ en: string; fa: string }>>
> = Object.freeze({
  SESSION_REQUIRED: { en: "Your session expired; sign in again before the register is readable.", fa: "نشست شما پایان یافته؛ پیش از خواندن فهرست دوباره وارد شوید." },
  AUTHORIZATION_DENIED: { en: "This project is not open to you, so its specifications are not listed.", fa: "این پروژه برای شما باز نیست، بنابراین مشخصات آن نمایش داده نمی‌شود." },
  CROSS_SCOPE_ACCESS: { en: "The request named a tenant or project outside the open session.", fa: "درخواست، مشتری یا پروژه‌ای بیرون از نشست باز را نام برده است." },
  METHOD_NOT_ALLOWED: { en: "That address does not accept this verb; the register's routes are fixed.", fa: "این نشانی این روش را نمی‌پذیرد؛ مسیرهای فهرست ثابت است." },
  REQUEST_BODY_INVALID: { en: "The request body was not a readable JSON document.", fa: "بدنهٔ درخواست یک سند JSON خوانا نبود." },
  PRIVILEGE_DENIED: { en: "The security profile refuses this route for your user.", fa: "پروفایل امنیتی این مسیر را برای کاربر شما رد می‌کند." },
  MODULE_DENIED: { en: "The module gate has this administration surface closed.", fa: "دروازهٔ ماژول این سطح مدیریتی را بسته است." },
  TRANSPORT_UNAVAILABLE: { en: "This browser build cannot issue that verb; the register needs PUT or DELETE.", fa: "این نسخهٔ مرورگر این روش را نمی‌تواند بفرستد؛ فهرست به PUT یا DELETE نیاز دارد." },
  INVALID_GLOBAL_CHANGE_RESPONSE: { en: "The register answered with a document this build cannot read; nothing was assumed.", fa: "فهرست سندی فرستاد که این نسخه نمی‌تواند بخواند؛ چیزی فرض نشد." },
  GLOBAL_CHANGE_DEFINITION_WRITE_NOT_AUTHORIZED: { en: "Saving a specification is not authorized for this session.", fa: "ذخیرهٔ مشخصه برای این نشست مجاز نیست." },
  GLOBAL_CHANGE_DEFINITION_CONTRACT_VERSION_UNSUPPORTED: { en: "The register serves a different definitions contract version.", fa: "فهرست نسخهٔ قرارداد دیگری برای مشخصات ارائه می‌دهد." },
  GLOBAL_CHANGE_DEFINITION_KIND_REQUIRED: { en: "The document was sent without the kind the route expects.", fa: "سند بدون نوع مورد انتظار مسیر فرستاده شد." },
  GLOBAL_CHANGE_DEFINITION_NAME_REQUIRED: { en: "A specification needs a name.", fa: "یک مشخصه به نام نیاز دارد." },
  GLOBAL_CHANGE_VALUE_INVALID: { en: "A value in the document is not valid for its field.", fa: "یکی از مقادیر سند برای فیلد خود معتبر نیست." },
  GLOBAL_CHANGE_DEFINITION_UNKNOWN_FIELD: { en: "The document carries a field the register does not accept.", fa: "سند فیلدی دارد که فهرست آن را نمی‌پذیرد." },
  GLOBAL_CHANGE_DEFINITION_REVISION_REQUIRED: { en: "The request must carry the revision it was looking at.", fa: "درخواست باید شمارهٔ ویرایشی را که دیده حمل کند." },
  GLOBAL_CHANGE_DEFINITION_ID_MISMATCH: { en: "The document names a different specification than the address.", fa: "سند مشخصهٔ دیگری را نسبت به نشانی نام می‌برد." },
  GLOBAL_CHANGE_DEFINITION_NOT_FOUND: { en: "That specification is not in this project's register.", fa: "این مشخصه در فهرست این پروژه نیست." },
  GLOBAL_CHANGE_DEFINITION_NOT_OWNED: { en: "This specification belongs to another user; only its owner edits it.", fa: "این مشخصه به کاربر دیگری تعلق دارد؛ تنها مالک آن را ویرایش می‌کند." },
  GLOBAL_CHANGE_DEFINITION_NAME_TAKEN: { en: "Another specification in this register already has that name.", fa: "مشخصهٔ دیگری در همین فهرست این نام را دارد." },
  GLOBAL_CHANGE_DEFINITION_REVISION_CONFLICT: { en: "The specification changed since this window read it; re-read before editing.", fa: "این مشخصه پس از خواندن پنجره تغییر کرده؛ پیش از ویرایش دوباره بخوانید." },
  GLOBAL_CHANGE_DEFINITION_GLOBAL_NOT_AUTHORIZED: { en: "Making a specification available to all users needs the global-change administration privilege, which this profile does not hold.", fa: "در دسترس همهٔ کاربران گذاشتن مشخصه به دسترسی مدیریتی تغییر سراسری نیاز دارد که این پروفایل ندارد." },
  GLOBAL_CHANGE_DEFINITION_SHARED_WITH_REQUIRED: { en: "Sharing with another user needs that user name.", fa: "اشتراک با کاربر دیگر به نام همان کاربر نیاز دارد." },
  GLOBAL_CHANGE_DEFINITION_STATEMENTS_REQUIRED: { en: "A specification needs at least one If/Then statement.", fa: "یک مشخصه به دستکم یک گزارهٔ اگر/آنگاه نیاز دارد." },
  GLOBAL_CHANGE_DEFINITION_TOO_MANY_STATEMENTS: { en: "The register stores no more than twenty statements per specification.", fa: "فهرست بیش از بیست گزاره برای هر مشخصه ذخیره نمی‌کند." },
  GLOBAL_CHANGE_DEFINITION_STATEMENT_UNKNOWN_FIELD: { en: "A statement carries a block the register does not accept.", fa: "یکی از گزاره‌ها بلوکی دارد که فهرست آن را نمی‌پذیرد." },
  GLOBAL_CHANGE_DEFINITION_STATEMENT_INVALID: { en: "A statement is incomplete: check its If conditions and Then assignments.", fa: "یکی از گزاره‌ها کامل نیست؛ شرایط اگر و انتساب‌های آنگاه را بررسی کنید." },
  GLOBAL_CHANGE_DEFINITION_DIGEST_MISMATCH: { en: "A statement's digest no longer matches its content; re-read the specification.", fa: "اثر انگار یکی از گزاره‌ها با محتوایش نمی‌خواند؛ مشخصه را دوباره بخوانید." },
  GLOBAL_CHANGE_DEFINITION_PLAN_ID_REQUIRED: { en: "The run report must carry the plan id the register issued.", fa: "گزارش اجرا باید شناسهٔ طرحی را که فهرست صادر کرده حمل کند." },
  GLOBAL_CHANGE_DEFINITION_AVAILABILITY_UNSUPPORTED: { en: "That availability choice is not in the register's vocabulary.", fa: "انتخاب دسترس‌پذیری در واژه‌نامهٔ فهرست نیست." },
  GLOBAL_CHANGE_DEFINITION_NAME_TOO_LONG: { en: "The specification name is longer than the register allows.", fa: "نام مشخصه از حد مجاز فهرست بلندتر است." },
  GLOBAL_CHANGE_DEFINITION_NAME_INVALID: { en: "The specification name has characters the register refuses.", fa: "نام مشخصه کاراکترهایی دارد که فهرست رد می‌کند." },
  GLOBAL_CHANGE_DEFINITION_SHARED_WITH_UNEXPECTED: { en: "A shared-with user was given for an audience that does not use one.", fa: "برای مخاطبی که کاربر اشتراکی ندارد، نام کاربر اشتراک داده شده است." },
  GLOBAL_CHANGE_DEFINITION_RUN_RECORD_UNSUPPORTED: { en: "This build does not report run results back to the register.", fa: "این نسخه نتایج اجرا را به فهرست گزارش نمی‌کند." },
  GLOBAL_CHANGE_PLAN_REQUIRED: { en: "The preview request was not a plan document.", fa: "درخواست پیش‌نمایش سند طرح نبود." },
  GLOBAL_CHANGE_SUBJECT_UNSUPPORTED: { en: "The engine evaluates only activities in this build; resource assignments and project expenses have no evaluator.", fa: "موتور در این نسخه فقط فعالیت‌ها را ارزیابی می‌کند؛ تخصیص منابع و هزینه‌های پروژه ارزیاب ندارند." },
  GLOBAL_CHANGE_FILTER_REQUIRED: { en: "The engine refuses an unfiltered bulk change; add at least one If condition.", fa: "موتور تغییر دسته‌ای بدون فیلتر را رد می‌کند؛ دستکم یک شرط اگر بیفزایید." },
  GLOBAL_CHANGE_FIELDS_REQUIRED: { en: "The statement has no Then assignment to make.", fa: "گزاره هیچ انتساب آنگاه برای اجرا ندارد." },
  GLOBAL_CHANGE_CONDITION_INVALID: { en: "An If condition is not a well-formed field/operator/value triple.", fa: "شرط اگر، سه‌گانهٔ فیلد/عملگر/مقدار صحیح نیست." },
  GLOBAL_CHANGE_ASSIGNMENT_INVALID: { en: "A Then assignment is not a well-formed field/operator/value triple.", fa: "انتساب آنگاه، سه‌گانهٔ فیلد/عملگر/مقدار صحیح نیست." },
  GLOBAL_CHANGE_FIELD_UNSUPPORTED: { en: "That field is not in the engine's filterable list.", fa: "این فیلد در فهرست فیلترپذیر موتور نیست." },
  GLOBAL_CHANGE_OPERATOR_UNSUPPORTED: { en: "That operator is not defined for the field's type.", fa: "این عملگر برای نوع فیلد تعریف نشده است." },
  GLOBAL_CHANGE_TYPE_MISMATCH: { en: "The value's type does not match the field.", fa: "نوع مقدار با فیلد نمی‌خواند." },
  GLOBAL_CHANGE_ASSIGNMENT_FIELD_READ_ONLY: { en: "This field can be tested but not written; the engine reads it from the activity master.", fa: "این فیلد قابل آزمودن است اما نوشتنی نیست؛ موتور آن را از رکورد اصلی فعالیت می‌خواند." },
  GLOBAL_CHANGE_EXPRESSION_UNSUPPORTED: { en: "The engine accepts a plain value only: no formula, concatenation or function.", fa: "موتور فقط مقدار ساده را می‌پذیرد: بدون فرمول، الحاق متن یا تابع." },
  GLOBAL_CHANGE_CONTRACT_VERSION_UNSUPPORTED: { en: "The engine serves a different global-change contract version.", fa: "موتور نسخهٔ قرارداد دیگری از تغییر سراسری ارائه می‌دهد." },
  GLOBAL_CHANGE_NO_MATCHES: { en: "No activity matched the If conditions, so nothing was changed.", fa: "هیچ فعالیتی با شرایط اگر نخواند، بنابراین چیزی تغییر نکرد." },
  GLOBAL_CHANGE_REVISION_CONFLICT: { en: "The project moved to another revision since this window read it.", fa: "پروژه پس از خواندن این پنجره به ویرایش دیگری رفته است." },
  GLOBAL_CHANGE_PREVIEW_REQUIRED: { en: "Applying needs the preview token the preview returned.", fa: "اعمال به توکن پیش‌نمایشی نیاز دارد که پیش‌نمایش بازگردانده است." },
  GLOBAL_CHANGE_PREVIEW_NOT_FOUND: { en: "That preview token is unknown to the engine.", fa: "این توکن پیش‌نمایش برای موتور ناشناخته است." },
  GLOBAL_CHANGE_PREVIEW_EXPIRED: { en: "The preview expired; run Preview again before applying.", fa: "پیش‌نمایش منقضی شد؛ پیش از اعمال دوباره پیش‌نمایش بگیرید." },
  GLOBAL_CHANGE_PREVIEW_STALE: { en: "A record changed after the preview, so the engine refused to write values you never saw.", fa: "رکوردی پس از پیش‌نمایش تغییر کرده، بنابراین موتور مقادیری را که ندیده‌اید نمی‌نویسد." },
  GLOBAL_CHANGE_PREVIEW_CONSUMED: { en: "That preview was already applied; take a new one.", fa: "این پیش‌نمایش قبلاً اعمال شده؛ پیش‌نمایش تازه بگیرید." },
  GLOBAL_CHANGE_PREVIEW_FORBIDDEN: { en: "The preview token belongs to another actor or scope.", fa: "توکن پیش‌نمایش به کاربر یا محدودهٔ دیگری تعلق دارد." },
  GLOBAL_CHANGE_IDEMPOTENCY_KEY_REUSE: { en: "That idempotency key already ran a different plan.", fa: "این کلید یکنواختی قبلاً طرح دیگری را اجرا کرده است." },
  GLOBAL_CHANGE_SELECTION_EMPTY: { en: "No row of the report is selected, so there is nothing to commit.", fa: "هیچ ردیفی از گزارش انتخاب نشده است، بنابراین چیزی برای تأیید وجود ندارد." },
  GLOBAL_CHANGE_SELECTION_UNKNOWN: { en: "The selection names a row this preview never showed, so nothing was written.", fa: "انتخاب، ردیفی را نام می‌برد که این پیش‌نمایش هرگز نمایش نداده است، بنابراین چیزی نوشته نشد." },
  GLOBAL_CHANGE_APPLY_FAILED: { en: "The apply pass failed; the run row records what it reached.", fa: "اجرای تغییر ناموفق بود؛ رکورد اجرا آنچه انجام شده را ثبت می‌کند." },
  GLOBAL_CHANGE_RUN_NOT_FOUND: { en: "That run is not in this project's history.", fa: "این اجرا در تاریخچهٔ این پروژه نیست." },
  GLOBAL_CHANGE_RUN_IMMUTABLE: { en: "A stored run is an audit record; it cannot be written to.", fa: "اجرای ذخیره‌شده یک سابقهٔ ممیزی است و نوشتنی نیست." },
});

export function globalChangeErrorText(
  code: string,
  say: (en: string, fa: string) => string,
): string {
  const entry = GLOBAL_CHANGE_ERROR_MESSAGES[code as GlobalChangeErrorCode];
  return entry
    ? say(entry.en, entry.fa)
    : say("The server refused this request.", "سرور این درخواست را رد کرد.");
}

export const GLOBAL_CHANGE_LIST_LIMIT_DEFAULT = 50;
export const GLOBAL_CHANGE_LIST_LIMIT_MAX = 200;
export const GLOBAL_CHANGE_PREVIEW_LIMIT_MAX = 100;
export const GLOBAL_CHANGE_MAX_STATEMENTS = 20;
export const GLOBAL_CHANGE_MAX_NAME_CHARS = 64;

export type GlobalChangePreviewRequest = Readonly<{
  contract_version: string;
  subject: string;
  filter: Readonly<{ match: string; conditions: readonly GlobalChangeCondition[] }>;
  action: Readonly<{ kind: string; assignments: readonly GlobalChangeAssignment[] }>;
  expected_revision: number;
  preview_limit: number;
}>;

export type GlobalChangeApplyRequest = Readonly<{
  contract_version: string;
  kind: "global_change_apply";
  preview_token: string;
  idempotency_key?: string;
  /**
   * Help Ch.11 printed p.19 step 5, "Select the rows to apply to your data", carried into
   * step 7's Commit Changes. Absent means every row the preview showed; an empty array is a
   * selection that names no row and the engine refuses it, so the two are never conflated.
   */
  selected_activity_ids?: readonly string[];
}>;

/**
 * What `statementsToDrafts` needs from a row the register already holds: the order,
 * the filter block, the assignment block. The read side declares the full statement
 * with its `subject` and `digest`, and it satisfies this shape, so the contract can
 * rewrite a row without importing that side.
 */
export type GlobalChangeStatementSource = Readonly<{
  position: number;
  match: GlobalChangeMatchMode;
  conditions: readonly GlobalChangeCondition[];
  assignments: readonly GlobalChangeAssignment[];
}>;

/** Names the register holds, so the same helper can rewrite a row on save. */
export function statementsToDrafts(
  statements: readonly GlobalChangeStatementSource[],
): GlobalChangeStatementDraft[] {
  return [...statements]
    .sort((left, right) => left.position - right.position)
    .map((statement) => ({
      match: statement.match,
      conditions: statement.conditions.map((condition) => ({ ...condition })),
      assignments: statement.assignments.map((assignment) => ({ ...assignment })),
    }));
}

export function conditionDocument(condition: GlobalChangeCondition): Record<string, unknown> {
  const needsValue = condition.operator !== "is_true" && condition.operator !== "is_false";
  return {
    field: condition.field,
    operator: condition.operator,
    ...(needsValue ? { value: condition.value ?? "" } : {}),
  };
}

export function assignmentDocument(assignment: GlobalChangeAssignment): Record<string, unknown> {
  // `replace_text` puts the find/replace pair on the wire where the engine reads its operand, so
  // the pair never has to masquerade as a value in the field's own domain.
  if (assignment.operator === "replace_text") {
    return {
      field: assignment.field,
      operator: assignment.operator,
      value: assignment.replacement ?? { find: "", replace: "" },
    };
  }
  return { field: assignment.field, operator: assignment.operator, value: assignment.value ?? "" };
}

/** One statement as the register reads it: position comes from array order only. */
export function statementDocument(draft: GlobalChangeStatementDraft): Record<string, unknown> {
  return {
    filter: {
      match: draft.match,
      conditions: draft.conditions.map(conditionDocument),
    },
    action: {
      kind: "assign",
      assignments: draft.assignments.map(assignmentDocument),
    },
  };
}

/** The create/update document. `shared_with` is sent only when the audience uses one. */
export function definitionDocument(
  input: GlobalChangeDefinitionInput,
  options: { definitionId?: string; revision?: number } = {},
): Record<string, unknown> {
  const body: Record<string, unknown> = {
    contract_version: GLOBAL_CHANGE_DEFINITIONS_API_VERSION,
    kind: DEFINITION_KINDS.document,
    name: input.name,
    subject: input.subject,
    available_to: input.available_to,
    statements: input.statements.map(statementDocument),
  };
  if (input.available_to === "another-user" || input.shared_with) body.shared_with = input.shared_with ?? null;
  // The path id is authoritative, but a body that names the same id is the
  // register's own guard against a stale tab (`GLOBAL_CHANGE_DEFINITION_ID_MISMATCH`).
  if (options.definitionId) body.definition_id = options.definitionId;
  if (options.revision !== undefined) body.revision = options.revision;
  return body;
}

export function copyDefinitionDocument(name: string): Record<string, unknown> {
  return {
    contract_version: GLOBAL_CHANGE_DEFINITIONS_API_VERSION,
    kind: DEFINITION_KINDS.copy,
    name,
  };
}

export function availabilityDocument(input: {
  available_to: GlobalChangeAudience;
  shared_with?: string | null;
  revision: number;
}): Record<string, unknown> {
  const body: Record<string, unknown> = {
    contract_version: GLOBAL_CHANGE_DEFINITIONS_API_VERSION,
    kind: DEFINITION_KINDS.availability,
    available_to: input.available_to,
    revision: input.revision,
  };
  if (input.available_to === "another-user" || input.shared_with) body.shared_with = input.shared_with ?? null;
  return body;
}

/**
 * `revision` here is the **project** revision (see header note 2); the register
 * copies it into every plan body as `expected_revision`.
 */
export function runPlanDocument(projectRevision: number, previewLimit?: number): Record<string, unknown> {
  const body: Record<string, unknown> = {
    contract_version: GLOBAL_CHANGE_DEFINITIONS_API_VERSION,
    kind: DEFINITION_KINDS.runPlan,
    revision: projectRevision,
  };
  if (previewLimit !== undefined) body.preview_limit = previewLimit;
  return body;
}

/**
 * The `/run-record` body. The register owns no run table of its own, so this is a
 * claim the caller makes about a drive it just performed: `plan_id` is the plan the
 * register issued, and each result carries the step's own position, what happened to
 * it, and the v1 run id if an apply produced one.
 */
export function runRecordDocument(input: {
  planId: string;
  statementCount: number;
  results: readonly GlobalChangeRunRecordItem[];
}): Record<string, unknown> {
  return {
    contract_version: GLOBAL_CHANGE_DEFINITIONS_API_VERSION,
    kind: DEFINITION_KINDS.runRecord,
    plan_id: input.planId,
    statement_count: input.statementCount,
    results: input.results.map((item) => ({
      position: item.position,
      status: item.status,
      run_id: item.run_id,
    })),
  };
}

/** The v1 preview body the register's own plan steps carry. */
export function previewRequestBody(
  draft: GlobalChangeStatementDraft,
  options: { subject?: string; expectedRevision: number; previewLimit?: number },
): GlobalChangePreviewRequest {
  return Object.freeze({
    contract_version: GLOBAL_CHANGE_ENGINE_API_VERSION,
    subject: options.subject ?? GLOBAL_CHANGE_SUPPORTED_SUBJECT,
    filter: Object.freeze({
      match: draft.match,
      conditions: Object.freeze(draft.conditions.map((condition) => Object.freeze({ ...condition }))),
    }),
    action: Object.freeze({
      kind: "assign",
      assignments: Object.freeze(draft.assignments.map((assignment) => Object.freeze({ ...assignment }))),
    }),
    expected_revision: options.expectedRevision,
    preview_limit: Math.min(options.previewLimit ?? GLOBAL_CHANGE_PREVIEW_LIMIT_MAX, GLOBAL_CHANGE_PREVIEW_LIMIT_MAX),
  });
}

export function applyRequestBody(
  previewToken: string,
  idempotencyKey?: string,
  selectedActivityIds?: readonly string[],
): GlobalChangeApplyRequest {
  return Object.freeze({
    contract_version: GLOBAL_CHANGE_ENGINE_API_VERSION,
    kind: "global_change_apply" as const,
    preview_token: previewToken,
    ...(idempotencyKey ? { idempotency_key: idempotencyKey } : {}),
    // An explicit selection - even an empty one - is sent as the array the caller gave, so
    // "nothing ticked" cannot be flattened into "the key is absent" and applied as everything.
    ...(selectedActivityIds ? { selected_activity_ids: Object.freeze([...selectedActivityIds]) } : {}),
  });
}

