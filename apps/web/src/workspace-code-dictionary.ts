/**
 * CB-36 — the state behind Help's three enterprise dictionary windows.
 *
 * Help v26 gives the Dictionaries toolbar both rows and describes what each one
 * opens (engineering-v26 pages.txt:3535-3543 "Resource Codes … Opens the
 * Resource Codes dialog box … to create, edit, and delete resource codes" and
 * :3564-3575 "Project Codes … Opens the Project Codes dialog box … to create,
 * edit, and delete global and project codes and values"), and the user guide
 * gives the procedure both windows follow (user-guide-v26 pages.txt:3641-3650
 * "Create project codes", :3662-3668 "Create project code values", and the
 * matching resource rows at :3706-3720).
 *
 * ADM-004p adds the third window, the one Help pp.145-148 documents under
 * Enterprise > Activity Codes as "Create global activity codes" and "Create global
 * activity code values" (G57530-01 p.63 gives it Add/Edit/Delete Global Activity
 * Codes). It is a different record, not a caption: since D-731 a body that says
 * `scope_kind: "GLOBAL"` is filed on the tenant catalogue
 * (`GLOBAL_CATALOGUE_PROJECT_ID` at p6_code_repository.py:24) instead of on the
 * opened project, so one write reaches every project in the tenant, and the read
 * merges the catalogue back in (`P6CodeAPI.definitions`, p6_code_api.py:193-218).
 * The activity window lists that catalogue's rows only; the two dictionaries above
 * keep listing their subject area at every scope, which is what they did before.
 *
 * All three addresses are the same stored table: `p6_code_definition` carries a free
 * `subject_area` column (`subject_area: str` at p6_code_repository.py:136, stored
 * NOT NULL at :219, indexed at :223-224) and the deployed POST /p6/codes forwards whatever
 * area the client names (project_lifecycle_routes.py:11092, :11147). ADM-004q added the second verb
 * this family needed: PUT /p6/codes/<code_id> edits a stored row - its name, its values and each
 * value's colour - while the identity columns still refuse by name (IMMUTABLE_CODE_IDENTITY at
 * p6_code_repository.py:413-417). What stays absent is a delete: no route answers it, and Help's
 * Shift Up/Down and Max Length have no column behind them either.
 * This module therefore models one create form and one edit form over a filtered read, and the
 * dialog says which of Help's controls the contract cannot persist instead of
 * rendering controls that would silently do nothing.
 */
import {
  codeHierarchy, codeValueColour, P6_CODE_VALUE_COLOUR_DEFAULT,
  filterCodesBySubjectArea,
  type P6CodeDefinitionRecord,
} from "./workspace-codes.js";

/** The three windows this unit owns; activity codes on the Details tab stay separate. */
export const CODE_DICTIONARY_DIALOGS = ["resource-codes", "project-codes", "global-codes"] as const;
export type CodeDictionaryDialogName = (typeof CODE_DICTIONARY_DIALOGS)[number];

/** The `subject_area` value each window reads and writes. */
export const CODE_DICTIONARY_SUBJECT_AREAS: Record<CodeDictionaryDialogName, string> = {
  "resource-codes": "RESOURCE",
  "project-codes": "PROJECT",
  // Help pp.145-148 put the Global window in the activity-code family, and the ceiling
  // that binds it is the activity one (`_activity_code_count` folds subject_area
  // "activity", p6_code_api.py:185-191), so the area is named the same way the service reads it.
  "global-codes": "ACTIVITY",
};

/**
 * The `scope_kind` a window's list is limited to, or null when it lists every scope.
 *
 * Only the Global window limits: its rows are the tenant's, and a project-scope activity code
 * shown there would be a row the window cannot create and the Codes tab already owns
 * (Help pp.143-144, register rows 124-126).
 */
export const CODE_DICTIONARY_SCOPE_FILTERS: Record<CodeDictionaryDialogName, string | null> = {
  "resource-codes": null,
  "project-codes": null,
  "global-codes": "GLOBAL",
};

/** Scope Help's "Enterprise" menus imply: all three dictionaries are enterprise-level. */
export const CODE_DICTIONARY_SCOPE_KIND = "GLOBAL" as const;

/**
 * The words each window uses for itself, in the order Help prints them.
 *
 * `title` is the window caption (engineering-v26 pages.txt:3535, :3564 and the Enterprise >
 * Activity Codes row the pp.145-148 procedures open); `kind` is the lowercase noun the body
 * sentences fold into ("No resource codes are stored…"); `store` names where a row goes, which
 * is the one sentence the third window cannot share - a global code is not in the project's
 * dictionary, it is on the tenant's catalogue (`GLOBAL_CATALOGUE_PROJECT_ID`); `absent` is the
 * standing admission of which of Help's controls this deployment cannot persist, because the
 * window draws no control it cannot honour.
 */
export const CODE_DICTIONARY_WINDOW_WORDS: Record<
  CodeDictionaryDialogName,
  {
    title: [string, string];
    kind: [string, string];
    store: [string, string];
    absent: [string, string];
    scopeNote: [string, string] | null;
  }
> = {
  "resource-codes": {
    title: ["Resource Codes", "کدهای منابع"],
    kind: ["resource", "منبع"],
    store: ["this project's dictionary", "فرهنگ واژگان این پروژه"],
    absent: [
      "Help's Project Code Definitions and Resource Code Definitions dialogs also carry Max Length, Shift Up/Down and Delete. This deployment stores a code as id, name, subject area, scope and values, edits that row through the canonical PUT /p6/codes/<code_id>, and removes or orders none, so those three controls are not drawn here: a dictionary row is created, edited and read back, never deleted.",
      "گفتگوهای Project Code Definitions و Resource Code Definitions در Help فیلدهای Max Length و دکمه‌های Shift Up/Down و Delete را هم دارند. این استقرار کد را با شناسه، نام، حوزهٔ موضوعی، دامنه و مقادیر ذخیره می‌کند، سطر ذخیره‌شده را از راه PUT /p6/codes/<code_id> ویرایش می‌کند، ولی هیچ سطری را حذف یا جابه‌جا نمی‌کند، پس آن سه کنترل اینجا کشیده نشده‌اند: سطر فرهنگ واژگان ساخته، ویرایش و دوباره خوانده می‌شود، هرگز حذف نمی‌شود.",
    ],
    scopeNote: null,
  },
  "project-codes": {
    title: ["Project Codes", "کدهای پروژه"],
    kind: ["project", "پروژه"],
    store: ["this project's dictionary", "فرهنگ واژگان این پروژه"],
    absent: [
      "Help's Project Code Definitions and Resource Code Definitions dialogs also carry Max Length, Shift Up/Down and Delete. This deployment stores a code as id, name, subject area, scope and values, edits that row through the canonical PUT /p6/codes/<code_id>, and removes or orders none, so those three controls are not drawn here: a dictionary row is created, edited and read back, never deleted.",
      "گفتگوهای Project Code Definitions و Resource Code Definitions در Help فیلدهای Max Length و دکمه‌های Shift Up/Down و Delete را هم دارند. این استقرار کد را با شناسه، نام، حوزهٔ موضوعی، دامنه و مقادیر ذخیره می‌کند، سطر ذخیره‌شده را از راه PUT /p6/codes/<code_id> ویرایش می‌کند، ولی هیچ سطری را حذف یا جابه‌جا نمی‌کند، پس آن سه کنترل اینجا کشیده نشده‌اند: سطر فرهنگ واژگان ساخته، ویرایش و دوباره خوانده می‌شود، هرگز حذف نمی‌شود.",
    ],
    scopeNote: null,
  },
  "global-codes": {
    title: ["Global Activity Codes", "کدهای فعالیت سراسری"],
    kind: ["global activity", "فعالیت سراسری"],
    store: ["this tenant's global catalogue", "کتابخانهٔ سراسری این مشتری"],
    absent: [
      "Help's Activity Code Definitions dialog also carries a Scope picker with EPS, a Max Length field and Shift Up/Down. ADM-004q put a stored colour behind the Colour column and a served verb behind the Modify step, so this window creates a tenant-wide activity code through POST /p6/codes, edits its name, its values and each value's colour through PUT /p6/codes/<code_id>, and draws no control it cannot honour. EPS-scope activity codes, Max Length and the two delete procedures still have no route, which is why the delete rows of that section stay open in the parity register.",
      "گفتگوی Activity Code Definitions در Help انتخابگر دامنه با EPS، فیلد Max Length و دکمه‌های Shift Up/Down را هم دارد. واحد ADM-004q پشت ستون Colour یک رنگ ذخیره‌شده و پشت گام Modify یک مسیر سرویس‌شده گذاشت، پس این پنجره کد فعالیت سراسری را از راه POST /p6/codes می‌سازد و نام، مقادیر و رنگ هر مقدار را از راه PUT /p6/codes/<code_id> ویرایش می‌کند، و هیچ کنترلی را که نتواند اجرایی کند نمی‌کشد. کدهای فعالیت EPS، فیلد Max Length و دو رویهٔ حذف هنوز مسیر سرویس‌شده‌ای ندارند، به همان دلیل ردیف‌های حذف این بخش در دفتر برابری باز می‌مانند.",
    ],
    scopeNote: [
      "A global activity code is stored once for the tenant, not once per project: the row this window writes is read back by every project in the tenant that this session can open, and a project that owns the same code id keeps its own row in the Codes tab. The stored row's project is the catalogue's sentinel, not the project the write was sent from (p6_code_repository.py:24; p6_code_api.py:220-260).",
      "یک کد فعالیت سراسری یک بار برای کل مشتری ذخیره می‌شود، نه یک بار برای هر پروژه: سطری که این پنجره می‌نویسد در هر پروژه‌ای از همان مشتری که این نشست می‌تواند باز کند خوانده می‌شود، و پروژه‌ای که همان شناسهٔ کد را دارد سطر خودش را در برگهٔ Codes نگه می‌دارد. پروژهٔ سطر ذخیره‌شده همان نشانگر کتابخانهٔ سراسری است، نه پروژه‌ای که نوشتار از آن فرستاده شده (p6_code_repository.py:24؛ p6_code_api.py:220-260).",
    ],
  },
};

export type NewCodeDraft = {
  codeId: string;
  name: string;
  valueId: string;
  value: string;
  description: string; colour: string;
};

export type CodeDictionaryDialogState = {
  subjectArea: string;
  /** Every definition read from /p6/codes; the window filters, validation does not. */
  dictionary: readonly P6CodeDefinitionRecord[];
  /** True once a read has returned, so "no codes yet" differs from "not read yet". */
  read: boolean;
  draft: NewCodeDraft;
  /** ADM-004q: the row the edit block is open on, or null while it is closed. */
  edit?: CodeEditDraft | null;
  /**
   * ADM-004q: set once the served matrix refused one of this window's writes. Help disables the
   * colour on that fact rather than on a privilege read - "The Color column is disabled in both
   * boxes if you do not have the 'Edit Global Activity Codes' global privilege" (G57535-02
   * pp. 146-147, engineering-v26 pages.txt:8093-8094, :8154-8155) - and no served endpoint answers
   * what this session holds, so a refusal is the only thing the window can learn it from.
   */
  editBlocked?: boolean;
  /** Field-level refusal from `validateNewCode`, kept so the form can point at it. */
  refusal: { field: keyof NewCodeDraft | "form"; code: string } | null;
  /** A stored code id, set after a successful create so the list shows it as new. */
  storedCodeId: string | null;
  /**
   * ADM-004d: the General tab's Code Separator the window measures levels with, "" when
   * the tab is unset. Read from GET /administration/preferences, never typed here.
   */
  separator?: string;
  /** The Data Limits ceiling for this subject area, or null when the tab names none. */
  levelCeiling?: number | null;
  /**
   * ADM-004p: the `scope_kind` this window's list is limited to, from
   * `CODE_DICTIONARY_SCOPE_FILTERS`. Null on the two CB-36 windows, which list their subject
   * area whatever its scope; "GLOBAL" on the tenant catalogue, whose rows are the tenant's.
   */
  scopeFilter?: string | null;
  busy: boolean;
  error: string | null;
};

export function defaultNewCodeDraft(): NewCodeDraft {
  return { codeId: "", name: "", valueId: "", value: "", description: "", colour: "" };
}

export function defaultCodeDictionaryState(name: CodeDictionaryDialogName): CodeDictionaryDialogState {
  return {
    subjectArea: CODE_DICTIONARY_SUBJECT_AREAS[name],
    dictionary: [],
    read: false,
    draft: defaultNewCodeDraft(), edit: null, editBlocked: false,
    refusal: null,
    storedCodeId: null,
    separator: "",
    levelCeiling: null,
    scopeFilter: CODE_DICTIONARY_SCOPE_FILTERS[name],
    busy: false,
    error: null,
  };
}

export function isCodeDictionaryDialog(value: string | null | undefined): value is CodeDictionaryDialogName {
  return value === "resource-codes" || value === "project-codes" || value === "global-codes";
}

/**
 * The state a dictionary *read* leaves behind - opening the window or pressing Reload.
 *
 * A read replaces the outcome of the previous one. The stored notice and the refusal
 * are one-shot sentences about the submit that produced them, and the refused draft is
 * text the dictionary has already rejected, so carrying any of them across a read would
 * show the operator a confirmation for a code they stored in an earlier visit and leave
 * a refused id in the form. The error half differs: a failed read has to say what the
 * service answered, while keeping the rows the last successful read returned.
 */
export function dictionaryReadResult(
  name: CodeDictionaryDialogName,
  previous: CodeDictionaryDialogState | undefined,
  outcome: { ok: true; dictionary: readonly P6CodeDefinitionRecord[] } | { ok: false; error: string },
): CodeDictionaryDialogState {
  const base = previous ?? defaultCodeDictionaryState(name);
  const cleared = {
    ...base,
    subjectArea: CODE_DICTIONARY_SUBJECT_AREAS[name],
    scopeFilter: CODE_DICTIONARY_SCOPE_FILTERS[name],
    busy: false,
    refusal: null,
    storedCodeId: null,
    draft: defaultNewCodeDraft(), edit: null,
  };
  return outcome.ok
    ? { ...cleared, dictionary: outcome.dictionary, read: true, error: null }
    : { ...cleared, error: outcome.error };
}

function field(form: FormData | URLSearchParams, key: string): string {
  const raw = form.get(key);
  return typeof raw === "string" ? raw.trim() : "";
}

/**
 * Reads the create form over the previous draft. Field names are the dialog's
 * own; anything absent keeps the previous value so an unrelated submit (Close,
 * Reload) cannot wipe what the operator typed.
 */
export function readCodeDraft(
  form: FormData | URLSearchParams,
  previous: NewCodeDraft = defaultNewCodeDraft(),
): NewCodeDraft {
  const has = (key: string) => form.get(key) !== null && form.get(key) !== undefined;
  return {
    codeId: has("codeId") ? field(form, "codeId") : previous.codeId,
    name: has("name") ? field(form, "name") : previous.name,
    valueId: has("valueId") ? field(form, "valueId") : previous.valueId,
    value: has("value") ? field(form, "value") : previous.value,
    description: has("description") ? field(form, "description") : previous.description,
    colour: has("colour") ? field(form, "colour").toUpperCase() : previous.colour,
  };
}

/** This window's rows, in the order the service returned them. */
export function dictionaryRowsForRender(
  state: Pick<CodeDictionaryDialogState, "dictionary" | "subjectArea" | "scopeFilter">,
): readonly P6CodeDefinitionRecord[] {
  const area = state.subjectArea.trim().toLowerCase();
  const rows = state.dictionary.filter((record) => record.subjectArea.trim().toLowerCase() === area);
  if (!state.scopeFilter) return rows;
  // ADM-004p: the read merges the tenant catalogue into every project's list
  // (P6CodeAPI.definitions, p6_code_api.py:209-218), so a window that owns one scope has to
  // name it. The comparison folds case the way the service's own tenancy check does
  // (`scope_kind.strip().upper()`, project_lifecycle_routes.py:11079), because a stored row
  // keeps whatever label the write carried.
  const scope = state.scopeFilter.trim().toUpperCase();
  return rows.filter((record) => record.scopeKind.trim().toUpperCase() === scope);
}

export type NewCodeValidation =
  | { ok: true; payload: { codeId: string; name: string; subjectArea: string; values: readonly { valueId: string; value: string; description: string; colour: string }[] } }
  | { ok: false; field: keyof NewCodeDraft | "form"; code: string };

/**
 * The separator and the tree ceiling the level refusal is measured against, plus the
 * account fact that decides whether the ceiling bites at all: `for_actor` in
 * src/construction_pm/p6_data_limits.py:413-429 exempts the platform owner from every
 * ceiling, so a client that refused for that session would contradict the server.
 */
export type CodeHierarchyLimits = {
  separator: string;
  ceiling: number | null;
  ownerExempt?: boolean;
};

/**
 * Refuses the input the dictionary contract would reject anyway, and refuses a
 * code id the dictionary already carries under any subject area: the primary key
 * is (tenant, project, revision, code_id), so a repeated id is not a second
 * dictionary entry but a collision the service answers with
 * P6_CODE_REQUEST_INVALID / DUPLICATE_CODE_VALUE.
 *
 * `limits` is the ADM-004d pair read from Admin Preferences. Passing it lets the form
 * name the refused level before the round trip; it is optional because the server
 * stays the authority, so a caller that has not read the row simply gets the 400.
 */
export function validateNewCode(
  draft: NewCodeDraft,
  dictionary: readonly P6CodeDefinitionRecord[],
  subjectArea: string,
  limits?: CodeHierarchyLimits,
): NewCodeValidation {
  const missing = (["codeId", "name", "valueId", "value"] as const).find((key) => draft[key].trim() === "");
  if (missing) return { ok: false, field: missing, code: "FIELD_REQUIRED" };
  const taken = dictionary.find(
    (record) => record.codeId.trim().toUpperCase() === draft.codeId.trim().toUpperCase(),
  );
  if (taken) {
    return taken.subjectArea.trim().toLowerCase() === subjectArea.trim().toLowerCase()
      ? { ok: false, field: "codeId", code: "CODE_ID_TAKEN_IN_AREA" }
      : { ok: false, field: "codeId", code: "CODE_ID_TAKEN_IN_OTHER_AREA" };
  }
  if (draft.valueId.trim().toUpperCase() === draft.value.trim().toUpperCase() && draft.valueId.trim() !== draft.value.trim()) {
    // The service keys values by value_id and prints `value` (falling back to the
    // id), so an id that only differs by case from its own value is stored as two
    // spellings of one thing. Refused rather than silently normalised.
    return { ok: false, field: "valueId", code: "CODE_VALUE_ID_MATCHES_VALUE" };
  }
  if (
    limits
    && !limits.ownerExempt
    && limits.separator
    && limits.ceiling !== null
    && limits.ceiling !== undefined
  ) {
    // p. 38 with pp. 44-45: the separator gives the value its levels and the stored
    // ceiling bounds them, which is exactly what p6_code_api.py:142-148 refuses with
    // *_CODE_LEVEL_LIMIT_REACHED. Same measurement, so the form cannot contradict it.
    const depth = codeHierarchy(draft.value, limits.separator).depth;
    if (depth > limits.ceiling) return { ok: false, field: "value", code: "CODE_VALUE_LEVEL_LIMIT_REACHED" };
  }
  return {
    ok: true,
    payload: {
      codeId: draft.codeId.trim(),
      name: draft.name.trim(),
      subjectArea,
      values: [
        {
          valueId: draft.valueId.trim(),
          value: draft.value.trim(),
          description: draft.description.trim(), colour: draft.colour.trim().toUpperCase(),
        },
      ],
    },
  };
}

/** The stable error codes the deployed route answers, spelled for the form. */
export const CODE_DICTIONARY_ERROR_CODES: Record<string, [string, string]> = {
  FIELD_REQUIRED: ["Fill every required field before storing the code.", "همهٔ فیلدهای لازم را پیش از ذخیرهٔ کد پر کنید."],
  CODE_ID_TAKEN_IN_AREA: [
    "This dictionary already stores a code with that id. Choose another id or edit the existing row's values in the database owner's tool.",
    "این فرهنگ واژگان همین شناسهٔ کد را ذخیره کرده است. شناسهٔ دیگری انتخاب کنید.",
  ],
  CODE_ID_TAKEN_IN_OTHER_AREA: [
    "That code id belongs to another subject area of the same dictionary; ids are unique across the project's codes, not per area.",
    "این شناسهٔ کد در حوزهٔ موضوعی دیگری از همین فرهنگ ذخیره شده است؛ شناسه‌ها در میان همهٔ کدها یکتا هستند.",
  ],
  CODE_VALUE_ID_MATCHES_VALUE: [
    "The value id and the value differ only by letter case. The dictionary stores one value per spelling, so give them distinct text.",
    "شناسهٔ مقدار و مقدار تنها در بزرگی/کوچکی حرف فرق دارند؛ متن متمایزی بدهید.",
  ],
  CODE_VALUE_LEVEL_LIMIT_REACHED: [
    "This value's code separator segments pass the level the Data Limits tab allows this code tree. Shorten the value or raise the ceiling in Admin Preferences.",
    "بخش‌های این مقدار که جداکنندهٔ کد می‌سازد از سقف سطحِ جدول Data Limits برای این درخت کد بیشترند. مقدار را کوتاه‌تر کنید یا سقف را در Admin Preferences بالا ببرید.",
  ],
  // The project service refuses the same write with its own printed code
  // (DATA_LIMIT_DEPTH_ERROR_CODES, src/construction_pm/p6_data_limits.py:153-164).
  ACTIVITY_CODE_LEVEL_LIMIT_REACHED: [
    "Admin Preferences bounds how many levels an activity code tree may reach, and this value's separator segments pass that ceiling.",
    "Admin Preferences تعداد سطوح مجاز درخت کد فعالیت را محدود می‌کند و بخش‌های این مقدار از آن سقف می‌گذرند.",
  ],
  RESOURCE_CODE_LEVEL_LIMIT_REACHED: [
    "Admin Preferences bounds how many levels a resource code tree may reach, and this value's separator segments pass that ceiling.",
    "Admin Preferences تعداد سطوح مجاز درخت کد منبع را محدود می‌کند و بخش‌های این مقدار از آن سقف می‌گذرند.",
  ],
  PROJECT_CODE_LEVEL_LIMIT_REACHED: [
    "Admin Preferences bounds how many levels a project code tree may reach, and this value's separator segments pass that ceiling.",
    "Admin Preferences تعداد سطوح مجاز درخت کد پروژه را محدود می‌کند و بخش‌های این مقدار از آن سقف می‌گذرند.",
  ],
  ASSIGNMENT_CODE_LEVEL_LIMIT_REACHED: [
    "Admin Preferences bounds how many levels an assignment code tree may reach, and this value's separator segments pass that ceiling.",
    "Admin Preferences تعداد سطوح مجاز درخت کد انتساب را محدود می‌کند و بخش‌های این مقدار از آن سقف می‌گذرند.",
  ],
  ROLE_CODE_LEVEL_LIMIT_REACHED: [
    "Admin Preferences bounds how many levels a role code tree may reach, and this value's separator segments pass that ceiling.",
    "Admin Preferences تعداد سطوح مجاز درخت کد نقش را محدود می‌کند و بخش‌های این مقدار از آن سقف می‌گذرند.",
  ],
  DUPLICATE_CODE_VALUE: [
    "The dictionary refused the pair: a value id or a value is already stored on this code.",
    "فرهنگ واژگان این جفت را رد کرد: شناسهٔ مقدار یا مقدار پیش‌تر روی همین کد ذخیره شده است.",
  ],
  P6_CODE_DEFINITION_FIELDS_REQUIRED: [
    "The code needs its id, its name, and at least one value.",
    "کد به شناسه، نام و دست‌کم یک مقدار نیاز دارد.",
  ],
  P6_CODE_REQUEST_INVALID: [
    "The project service rejected the request body; the dictionary was not changed.",
    "سرویس پروژه بدنهٔ درخواست را رد کرد؛ فرهنگ واژگان تغییر نکرد.",
  ],
  // ADM-004q: the create path and the edit path answer this differently, and the sentence has to
  // hold for both - a row that moved under the window is re-read, never guessed at.
  REVISION_CONFLICT: [
    "Another session advanced the revision this row was read at. Reload the dictionary, check the row, and send the change again.",
    "نشست دیگری ویرایش پروژه را جلو برد. فرهنگ را دوباره بخوانید و کد را ذخیره کنید.",
  ],
  // The create path's refusal: the same definition arriving twice. ADM-004q gave the edit its own
  // verb, so this code no longer means "values cannot change" - it means "this row is already here".
  IMMUTABLE_CODE_DEFINITION: [
    "This dictionary already stores a code with that definition. Edit the stored row instead of creating it again.",
    "این فرهنگ همین تعریف کد را ذخیره کرده است. به‌جای ساختن دوباره، سطر ذخیره‌شده را ویرایش کنید.",
  ],
  // ADM-004q: the three answers a PUT earns. Each names one thing the operator can act on, because
  // a single "invalid request" for all three would send them to the wrong field.
  IMMUTABLE_CODE_IDENTITY: [
    "A stored code cannot move between subject areas or scopes: the row keeps its area and its scope, and only its name, its values and each value's colour can change. Reload the dictionary to see which window owns this code.",
    "یک کد ذخیره‌شده نمی‌تواند میان حوزهٔ موضوعی یا دامنه جابه‌جا شود: سطر حوزه و دامنهٔ خودش را نگه می‌دارد و تنها نام، مقادیر و رنگ هر مقدار تغییر می‌کند. فرهنگ را دوباره بار کنید تا ببینید کدام پنجره مالک این کد است.",
  ],
  P6_CODE_NOT_FOUND: [
    "The dictionary no longer stores that code row. Reload the dictionary; the edit you typed was measured against a row that has since gone.",
    "فرهنگ واژگان دیگر آن سطر کد را ذخیره نمی‌کند. فرهنگ را دوباره بار کنید؛ ویرایشی که نوشتید روی سطری سنجیده شده که از میان رفته است.",
  ],
  INVALID_CODE_VALUE_COLOUR: [
    "A value colour has to be a hex triplet like #0000FF. The colour picker writes one; white (#FFFFFF) is how Help removes a value's colour.",
    "رنگ یک مقدار باید یک سه‌تایی شش‌رقمی هگز مانند #0000FF باشد. انتخابگر رنگ همان را می‌نویسد؛ سفید (#FFFFFF) راه Help برای برداشتن رنگ یک مقدار است.",
  ],
  TRANSPORT_PUT_UNSUPPORTED: [
    "This runtime cannot send the edit verb the dictionary write needs. Reload the workspace; nothing was changed.",
    "این اجراکننده فعل ویرایشی را که نوشتن فرهنگ لازم دارد نمی‌تواند بفرستد. فضای کاری را دوباره بار کنید؛ چیزی تغییر نکرد.",
  ],
  AUTHORIZATION_DENIED: [
    "This session's role may read the dictionary but not write it.",
    "نقش این نشست می‌تواند فرهنگ را بخواند اما نمی‌تواند در آن بنویسد.",
  ],
  // ADM-004p: the route now asks a Chapter 8 box for a Global write, and answers 403 with the
  // box it asked (project_lifecycle_routes.py:835-848). The sentence names where the box lives
  // instead of leaving the operator with a code.
  PRIVILEGE_DENIED: [
    "The security profile this session holds does not carry the box this write needs. For a global activity code that is Add Global Activity Codes on page 63 of the privilege matrix, which also selects Edit; tick it on the profile, or reload after the change.",
    "پروفایل امنیتی این نشست جعبه‌ای را که این نوشتار لازم دارد ندارد. برای کد فعالیت سراسری آن جعبه «Add Global Activity Codes» در صفحهٔ ۶۳ ماتریس دسترسی‌هاست که «Edit Global Activity Codes» را هم انتخاب می‌کند؛ آن را در پروفایل علامت بزنید یا پس از تغییر، فرهنگ را دوباره بار کنید.",
  ],
  // The ceiling is the opened project's (D-731 §5, p6_code_api.py:256-259), so the sentence says
  // which project's number bound the tenant-wide row.
  ACTIVITY_CODE_COUNT_LIMIT_REACHED: [
    "Admin Preferences bounds how many activity codes one project may carry, and a global code counts inside that number because it appears in the project's picker. This write passed the ceiling of the project it was sent from; the limit is on the General and Data Limits tabs of Admin Preferences.",
    "برگهٔ Data Limits تعداد کدهای فعالیتی را که یک پروژه می‌تواند داشته باشد محدود می‌کند، و کد سراسری هم در این عدد شمرده می‌شود چون در انتخابگر همان پروژه ظاهر می‌شود. این نوشتار از سقف همان پروژهٔ فرستنده گذشت؛ عدد در برگه‌های General و Data Limits of Admin Preferences تعیین می‌شود.",
  ],
  CROSS_SCOPE_ACCESS: [
    "The catalogue refused the write because the session and the row belong to different tenants. A global activity code is shared inside one tenant only.",
    "کتابخانهٔ سراسری این نوشتار را رد کرد چون نشست و سطر به دو مشتری متفاوت تعلق دارند. کد فعالیت سراسری تنها درون یک مشتری مشترک است.",
  ],
};

export function describeCodeDictionaryError(code: string): [string, string] {
  return CODE_DICTIONARY_ERROR_CODES[code] ?? [
    `The dictionary read or write failed: ${code}`,
    `خواندن یا نوشتن فرهنگ واژگان ناموفق بود: ${code}`,
  ];
}

/**
 * ADM-004q: the row the edit block holds, and the rules that decide whether it may be sent.
 *
 * "edit" opens the block over a row the read already returned - it sends nothing - and "update" is
 * the PUT itself. Help's own procedures are the reason for the pair: "Edit global activity codes"
 * and "Edit global activity code values" (G57535-02 p. 147, engineering-v26 pages.txt:8102-8113,
 * :8117-8128) select a stored code before they change one, so a window that jumped from a click
 * straight to a write would be editing a row it has not read.
 */
export type CodeDictionaryAction = "create" | "reload" | "edit" | "update";

/** One stored value as the edit grid holds it while the window is open. */
export type CodeEditValue = { valueId: string; value: string; description: string; colour: string };

/**
 * The row being edited: the code's own name, every value the read returned, and the value the Add
 * row would append. `pending` is kept apart from `values` because P6's grid prints stored values and
 * the Add row is a separate control - folding a typed-but-unstored row into the grid would show a
 * value the dictionary does not hold.
 */
export type CodeEditDraft = { codeId: string; name: string; values: readonly CodeEditValue[]; pending: CodeEditValue | null };

/** The blank edit draft - the state a read, a cancel or a closed window falls back to. */
export function defaultCodeEditDraft(): CodeEditDraft {
  return { codeId: "", name: "", values: [], pending: null };
}

/**
 * The draft the Edit button opens, taken from the dictionary rather than from the operator.
 *
 * The identity columns are not editable, so seeding from the stored record is what makes an
 * impossible submit unrepresentable: the write sends back the area and the scope this window read,
 * and only a row that moved underneath the window can answer IMMUTABLE_CODE_IDENTITY
 * (p6_code_repository.py:413-417). A value with no stored colour arrives as Help's blue, because
 * `_values_from_json` at :176-189 reads a legacy row that way and the grid has to show what the
 * row means rather than an empty swatch.
 */
export function codeEditDraftFromRecord(record: P6CodeDefinitionRecord): CodeEditDraft {
  return {
    codeId: record.codeId,
    name: record.name,
    values: record.values.map((value) => ({
      valueId: value.valueId,
      value: value.value,
      description: value.description,
      colour: codeValueColour(value.colour),
    })),
    pending: null,
  };
}

/**
 * Reads the edit form over the previous draft, in the order the grid printed its rows.
 *
 * The hidden `editRow` fields carry the order: a form is a bag of names and a code value is a row,
 * so the markup names the sequence instead of leaving `getAll` to guess it. Value ids ride
 * percent-encoded in the field names, which is why the decode is here and not at the call site.
 * The Add row comes back as `pending`, which is how a refused edit keeps what was typed in it.
 */
export function readCodeEditForm(
  form: FormData | URLSearchParams,
  previous: CodeEditDraft | null = null,
): CodeEditDraft | null {
  const rowIds = form.getAll("editRow").filter((id): id is string => typeof id === "string" && id !== "");
  const codeId = field(form, "editCodeId");
  if (!codeId) return previous && previous.codeId ? previous : null;
  const keep = (name: string, fallback: string) => {
    const raw = form.get(name);
    return typeof raw === "string" ? raw.trim() : fallback;
  };
  const stored = (valueId: string) => previous?.values.find((item) => item.valueId === valueId);
  const values = rowIds.map((encoded) => {
    const valueId = decodeURIComponent(encoded);
    const before = stored(valueId);
    return {
      valueId,
      value: keep(`editValue__${encoded}`, before?.value ?? ""),
      description: keep(`editDesc__${encoded}`, before?.description ?? ""),
      colour: (keep(`editColour__${encoded}`, before?.colour ?? "") || P6_CODE_VALUE_COLOUR_DEFAULT).toUpperCase(),
    };
  });
  const pending = readCodeEditNewValue(form);
  if (!values.length) return { codeId, name: keep("editName", previous?.name ?? ""), values: previous?.values ?? [], pending };
  return { codeId, name: keep("editName", previous?.name ?? ""), values, pending };
}

/** The value the "Add value" row would append, or null when the operator left both halves empty. */
export function readCodeEditNewValue(form: FormData | URLSearchParams): CodeEditValue | null {
  const valueId = field(form, "newValueId");
  const value = field(form, "newValue");
  if (!valueId && !value) return null;
  return {
    valueId,
    value,
    description: field(form, "newDescription"),
    colour: (field(form, "newColour") || P6_CODE_VALUE_COLOUR_DEFAULT).toUpperCase(),
  };
}

/** What a valid edit costs: the row it was measured against, and the body to send for it. */
export type CodeEditValidation =
  | { ok: true; record: P6CodeDefinitionRecord; payload: {
      codeId: string;
      name: string;
      subjectArea: string;
      scopeKind: "GLOBAL" | "PROJECT" | "EPS";
      scopeKey: string;
      values: readonly CodeEditValue[];
    } }
  | { ok: false; field: "codeId" | "name" | "valueId" | "value" | "form"; code: string };

/**
 * Refuses the edit the route would refuse, and refuses only what the window can actually persist.
 *
 * Each check mirrors a server rule this unit measured, so the two cannot answer differently: the
 * row has to exist (`CODE_DEFINITION_NOT_FOUND`, p6_code_repository.py:395-419), a value needs its
 * id and its text (`INVALID_VALUE_ID` / `INVALID_VALUE` at :99-106), a pair repeated inside one
 * code is refused (`DUPLICATE_CODE_VALUE` at :153-160), a colour has to be a hex triplet
 * (`normalise_value_colour` at :109-128), and a value whose separator segments pass the stored
 * ceiling is refused on the same measurement the create form uses (`_bound_value_depth` at
 * p6_code_api.py:376-398). The subject area, scope kind and scope key come from the record and
 * never from the form, which is why no client bug can move a row between windows.
 */
export function validateCodeEdit(
  draft: CodeEditDraft,
  dictionary: readonly P6CodeDefinitionRecord[],
  extra: CodeEditValue | null,
  limits?: CodeHierarchyLimits,
): CodeEditValidation {
  const codeId = draft.codeId.trim();
  if (!codeId) return { ok: false, field: "form", code: "P6_CODE_NOT_FOUND" };
  const record = dictionary.find((item) => item.codeId.trim().toUpperCase() === codeId.toUpperCase());
  if (!record) return { ok: false, field: "codeId", code: "P6_CODE_NOT_FOUND" };
  const name = draft.name.trim();
  if (!name) return { ok: false, field: "name", code: "FIELD_REQUIRED" };
  const rows = [...draft.values, ...(extra ? [extra] : [])].map((item) => ({
    valueId: item.valueId.trim(),
    value: item.value.trim(),
    description: item.description.trim(),
    colour: (item.colour || "").trim().toUpperCase(),
  }));
  // A half-filled row is a refusal, never a dropped row. The PUT replaces the value list whole, so
  // discarding one deletes a stored value the operator meant to keep, and sending a row without an
  // id costs a round trip that answers INVALID_VALUE_ID (p6_code_repository.py:99-106). Only a row
  // with neither half filled is nothing typed, which is the untouched Add row.
  if (rows.some((item) => !item.valueId && item.value !== "")) {
    return { ok: false, field: "valueId", code: "FIELD_REQUIRED" };
  }
  if (rows.some((item) => item.valueId && !item.value)) return { ok: false, field: "value", code: "FIELD_REQUIRED" };
  const values = rows.filter((item) => item.valueId || item.value);
  if (!values.length) return { ok: false, field: "value", code: "P6_CODE_DEFINITION_FIELDS_REQUIRED" };
  const seenIds = new Set<string>();
  const seenValues = new Set<string>();
  for (const item of values) {
    if (seenIds.has(item.valueId) || seenValues.has(item.value)) {
      return { ok: false, field: "value", code: "DUPLICATE_CODE_VALUE" };
    }
    seenIds.add(item.valueId);
    seenValues.add(item.value);
    if (item.colour && !/^#[0-9A-F]{6}$/.test(item.colour)) {
      return { ok: false, field: "value", code: "INVALID_CODE_VALUE_COLOUR" };
    }
  }
  if (limits && !limits.ownerExempt && limits.separator && limits.ceiling !== null && limits.ceiling !== undefined) {
    for (const item of values) {
      if (codeHierarchy(item.value, limits.separator).depth > limits.ceiling) {
        return { ok: false, field: "value", code: "CODE_VALUE_LEVEL_LIMIT_REACHED" };
      }
    }
  }
  const scope = record.scopeKind.trim().toUpperCase();
  return {
    ok: true,
    record,
    payload: {
      codeId: record.codeId,
      name,
      subjectArea: record.subjectArea,
      scopeKind: scope === "EPS" ? "EPS" : scope === "GLOBAL" ? "GLOBAL" : "PROJECT",
      scopeKey: record.scopeKey,
      values,
    },
  };
}
