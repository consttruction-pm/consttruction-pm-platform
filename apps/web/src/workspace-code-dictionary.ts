/**
 * CB-36 — the state behind Help's two enterprise dictionary windows.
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
 * Both addresses are the same stored table: `p6_code_definition` carries a free
 * `subject_area` column (`subject_area: str` at p6_code_repository.py:33, stored
 * NOT NULL at :78, indexed at :83) and the deployed POST /p6/codes forwards whatever
 * area the client names
 * (project_lifecycle_routes.py:9825). What the deployment does *not* offer is an
 * edit or a delete of a stored definition: the repository raises
 * IMMUTABLE_CODE_DEFINITION for any change to an existing row
 * (p6_code_repository.py:99-100) and there is no DELETE route for a definition.
 * This module therefore models one create form over a filtered read, and the
 * dialog says which of Help's controls the contract cannot persist instead of
 * rendering controls that would silently do nothing.
 */
import {
  codeHierarchy,
  filterCodesBySubjectArea,
  type P6CodeDefinitionRecord,
} from "./workspace-codes.js";

/** The two windows this unit owns; activity codes stay on the Details tab. */
export const CODE_DICTIONARY_DIALOGS = ["resource-codes", "project-codes"] as const;
export type CodeDictionaryDialogName = (typeof CODE_DICTIONARY_DIALOGS)[number];

/** The `subject_area` value each window reads and writes. */
export const CODE_DICTIONARY_SUBJECT_AREAS: Record<CodeDictionaryDialogName, string> = {
  "resource-codes": "RESOURCE",
  "project-codes": "PROJECT",
};

/** Scope Help's "Enterprise" menus imply: both dictionaries are enterprise-level. */
export const CODE_DICTIONARY_SCOPE_KIND = "GLOBAL" as const;

export type NewCodeDraft = {
  codeId: string;
  name: string;
  valueId: string;
  value: string;
  description: string;
};

export type CodeDictionaryDialogState = {
  subjectArea: string;
  /** Every definition read from /p6/codes; the window filters, validation does not. */
  dictionary: readonly P6CodeDefinitionRecord[];
  /** True once a read has returned, so "no codes yet" differs from "not read yet". */
  read: boolean;
  draft: NewCodeDraft;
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
  busy: boolean;
  error: string | null;
};

export function defaultNewCodeDraft(): NewCodeDraft {
  return { codeId: "", name: "", valueId: "", value: "", description: "" };
}

export function defaultCodeDictionaryState(name: CodeDictionaryDialogName): CodeDictionaryDialogState {
  return {
    subjectArea: CODE_DICTIONARY_SUBJECT_AREAS[name],
    dictionary: [],
    read: false,
    draft: defaultNewCodeDraft(),
    refusal: null,
    storedCodeId: null,
    separator: "",
    levelCeiling: null,
    busy: false,
    error: null,
  };
}

export function isCodeDictionaryDialog(value: string | null | undefined): value is CodeDictionaryDialogName {
  return value === "resource-codes" || value === "project-codes";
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
    busy: false,
    refusal: null,
    storedCodeId: null,
    draft: defaultNewCodeDraft(),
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
  };
}

/** This window's rows, in the order the service returned them. */
export function dictionaryRowsForRender(
  state: Pick<CodeDictionaryDialogState, "dictionary" | "subjectArea">,
): readonly P6CodeDefinitionRecord[] {
  return state.dictionary.filter(
    (record) => record.subjectArea.trim().toLowerCase() === state.subjectArea.trim().toLowerCase(),
  );
}

export type NewCodeValidation =
  | { ok: true; payload: { codeId: string; name: string; subjectArea: string; values: readonly { valueId: string; value: string; description: string }[] } }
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
          description: draft.description.trim(),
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
  REVISION_CONFLICT: [
    "Another session advanced this project's revision. Reload the dictionary and store the code again.",
    "نشست دیگری ویرایش پروژه را جلو برد. فرهنگ را دوباره بخوانید و کد را ذخیره کنید.",
  ],
  IMMUTABLE_CODE_DEFINITION: [
    "The deployed contract stores a code definition as written; its values cannot be changed after it exists.",
    "قرارداد مستقر تعریف کد را آن‌گونه که ذخیره شده نگه می‌دارد؛ مقادیرش پس از ساخت تغییر نمی‌کنند.",
  ],
  AUTHORIZATION_DENIED: [
    "This session's role may read the dictionary but not write it.",
    "نقش این نشست می‌تواند فرهنگ را بخواند اما نمی‌تواند در آن بنویسد.",
  ],
};

export function describeCodeDictionaryError(code: string): [string, string] {
  return CODE_DICTIONARY_ERROR_CODES[code] ?? [
    `The dictionary read or write failed: ${code}`,
    `خواندن یا نوشتن فرهنگ واژگان ناموفق بود: ${code}`,
  ];
}
