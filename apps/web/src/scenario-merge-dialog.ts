/**
 * The *Preview Changes to Project* dialog (Help G57535-02, printed p.21-22 of 61
 * and p.112-114 of 187) — Line 2 scenario wiring.
 *
 * The reference dialog shows the difference grid (Status / Field / Value before
 * merging / Value after merging / Merge), groups changes by Activity (default) or
 * Subject Area, marks every activity check box by default (p.21: "By default, if
 * there are any activities with changes, all activity check boxes will be
 * marked"), offers the Prior to merging baseline copy, the After merging radio
 * group and the Merge Changes button.
 *
 * Two reference boxes are rendered disabled with their reasons instead of being
 * hidden, because the service refuses them by name (DEC-003/DEC-004): the .xer
 * backup file (no export surface) and Delete/Replace reflection (no
 * project-delete path). A reader sees why the box cannot be used rather than a
 * command that silently does nothing — the same rule the register context menus
 * follow.
 *
 * The state functions are pure so the selection rules can be unit tested without
 * a DOM; the mount wires them to a `<dialog>` and drives the merge through the
 * ScenarioClient.
 */
import type { ProjectContext } from "./client.js";
import type { ScenarioClient, ScenarioMergeResponse } from "./scenario-api.js";
import { translateWorkspaceUiText } from "./workspace-localization.js";

export type ScenarioMergeGroupBy = "activity" | "subject_area";

export type ScenarioMergeDraft = {
  group_by: ScenarioMergeGroupBy;
  /** activity_id -> marked; only selectable activities appear here. */
  marked: Readonly<Record<string, boolean>>;
  baseline_copy: boolean;
  /** Empty means the capture reads the currency from the source's cost rows. */
  baseline_currency: string;
  after_merging: "keep";
};

export type ScenarioMergeDialogOptions = {
  response: ScenarioMergeResponse;
  locale: string;
  /** Merging needs the project superuser; false keeps Merge Changes disabled. */
  canWrite: boolean;
  client: ScenarioClient;
  context: ProjectContext;
  onMerged?: (response: ScenarioMergeResponse) => void;
  onClosed?: () => void;
};

function t(locale: string, en: string, persian: string): string {
  return translateWorkspaceUiText(locale, en, persian);
}

function esc(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

/** The activities whose Merge check box the dialog may mark (p.112-113). */
export function selectableActivities(response: ScenarioMergeResponse): readonly string[] {
  const seen = new Set<string>();
  const ordered: string[] = [];
  for (const row of response.grid) {
    if (!row.merge_selectable || !row.activity_id) continue;
    if (seen.has(row.activity_id)) continue;
    seen.add(row.activity_id);
    ordered.push(row.activity_id);
  }
  return ordered;
}

/** p.21: by default every mergeable activity check box is marked. */
export function createScenarioMergeDraft(response: ScenarioMergeResponse): ScenarioMergeDraft {
  const marked: Record<string, boolean> = {};
  for (const activityId of selectableActivities(response)) {
    marked[activityId] = true;
  }
  return {
    group_by: "activity",
    marked,
    baseline_copy: false,
    baseline_currency: "",
    after_merging: "keep",
  };
}

export function setGroupBy(draft: ScenarioMergeDraft, groupBy: ScenarioMergeGroupBy): ScenarioMergeDraft {
  return { ...draft, group_by: groupBy };
}

export function toggleActivityMark(
  response: ScenarioMergeResponse,
  draft: ScenarioMergeDraft,
  activityId: string,
): ScenarioMergeDraft {
  if (!selectableActivities(response).includes(activityId)) return draft;
  return { ...draft, marked: { ...draft.marked, [activityId]: !draft.marked[activityId] } };
}

export function selectAllActivities(
  response: ScenarioMergeResponse,
  draft: ScenarioMergeDraft,
): ScenarioMergeDraft {
  const marked: Record<string, boolean> = {};
  for (const activityId of selectableActivities(response)) {
    marked[activityId] = true;
  }
  return { ...draft, marked };
}

export function clearAllActivities(draft: ScenarioMergeDraft): ScenarioMergeDraft {
  return { ...draft, marked: {} };
}

export function setBaselineCopy(draft: ScenarioMergeDraft, value: boolean): ScenarioMergeDraft {
  return { ...draft, baseline_copy: value };
}

/**
 * DEC-012: the capture reads the currency from the project's cost rows; the
 * dialog only passes an explicit ISO override. Anything that is not an empty
 * string or three capital letters is a request the server would refuse.
 */
export function setBaselineCurrency(draft: ScenarioMergeDraft, currency: string): ScenarioMergeDraft {
  const value = currency.trim();
  if (value && !/^[A-Z]{3}$/.test(value)) throw new Error("BASELINE_CURRENCY_INVALID");
  return { ...draft, baseline_currency: value };
}

/**
 * The After merging radio group: Keep is the only reachable answer. Delete and
 * Replace need a project-delete path this repository does not have (DEC-003),
 * so the state function refuses them instead of pretending to remember a box
 * the service would refuse.
 */
export function setAfterMerging(
  draft: ScenarioMergeDraft,
  value: "keep" | "delete" | "replace",
): ScenarioMergeDraft {
  if (value !== "keep") throw new Error("AFTER_MERGING_UNAVAILABLE");
  return { ...draft, after_merging: "keep" };
}

/** The activities the marked check boxes actually select for the merge. */
export function markedActivities(
  response: ScenarioMergeResponse,
  draft: ScenarioMergeDraft,
): readonly string[] {
  return selectableActivities(response).filter((activityId) => draft.marked[activityId]);
}

/** Merge Changes stays disabled while nothing is marked (the server refuses that). */
export function canMerge(response: ScenarioMergeResponse, draft: ScenarioMergeDraft): boolean {
  return markedActivities(response, draft).length > 0;
}

/**
 * The merge request the dialog sends. When every selectable activity is marked
 * the selection is omitted, so the server answers with its own default (the
 * same rule that marked the boxes in the first place); a partially cleared grid
 * sends exactly the marked ids. run_id pins the grid the user actually saw.
 */
export function mergeRequest(
  response: ScenarioMergeResponse,
  draft: ScenarioMergeDraft,
): {
  selection?: { activity_ids?: readonly string[] };
  options: { baseline_copy: boolean; baseline_currency?: string };
  run_id: string;
} {
  const selectable = selectableActivities(response);
  const marked = markedActivities(response, draft);
  const selection = marked.length === selectable.length && marked.length > 0
    ? undefined
    : { activity_ids: marked };
  const options = draft.baseline_currency
    ? { baseline_copy: draft.baseline_copy, baseline_currency: draft.baseline_currency }
    : { baseline_copy: draft.baseline_copy };
  return { selection, options, run_id: response.run_id };
}

/** DEC-004: the .xer backup box is disabled with its real reason. */
export function xerBackupReason(locale: string): string {
  return t(
    locale,
    "This repository has no Primavera .xer export surface, so the dialog cannot create a backup file. The baseline copy above is available.",
    "این مخزن سطح خروجی Primavera .xer ندارد، بنابراین دیالوگ نمی‌تواند فایل پشتیبان بسازد. رونوشت مبنا در بالا در دسترس است.",
  );
}

/** DEC-003: Delete/Replace reflection are disabled with their real reason. */
export function afterMergingUnavailableReason(locale: string): string {
  return t(
    locale,
    "Delete and Replace need a project-delete path this repository does not have; after merging, the reflection is always kept.",
    "حذف و جایگزینی به مسیر حذف پروژه‌ای نیاز دارند که این مخزن ندارد؛ پس از ادغام، بازتاب همیشه نگه داشته می‌شود.",
  );
}

/** The merge column is refused for the same reason the server refuses the write. */
export function readonlyReason(locale: string): string {
  return t(
    locale,
    "Merging needs the project superuser; you can inspect the differences but cannot apply them.",
    "ادغام به کاربر ارشد پروژه نیاز دارد؛ می‌توانید تفاوت‌ها را ببینید اما نمی‌توانید اعمال کنید.",
  );
}

/**
 * DEC-008: a reflection merges once. The service refuses the second merge with
 * `SCENARIO_ALREADY_MERGED` and the detail pair `status`/`merged_at`/`merged_by`,
 * and `ClientError` (apps/web/src/client.ts) carries no `message` field, so the
 * sentence the server writes never reaches the screen. Without this table the
 * dialog shows the bare code.
 */
export function alreadyMergedReason(locale: string): string {
  return t(
    locale,
    "This reflection has already been merged into its source project. A reflection merges once; create a new reflection to merge further changes.",
    "این بازتاب پیش‌تر در پروژهٔ مبدأ ادغام شده است. هر بازتاب یک بار ادغام می‌شود؛ برای ادغام تغییرات بعدی بازتاب تازه‌ای بسازید.",
  );
}

/** DEC-008/DEC-005: the diff engine answers an identical reflection with this code. */
export function nothingToMergeReason(locale: string): string {
  return t(
    locale,
    "This reflection holds no change against the source project, so there is nothing to merge.",
    "این بازتاب در برابر پروژهٔ مبدأ تغییری ندارد، بنابراین چیزی برای ادغام نیست.",
  );
}

/**
 * DEC-006: the checkout gate. The sentence names the lease, because this repository
 * models an open project only as a checkout lease and cannot see P6's Exclusive mode.
 */
export function sourceCheckedOutReason(locale: string): string {
  return t(
    locale,
    "The source project is checked out, so the merge is refused until it is put back.",
    "پروژهٔ مبدأ وارسی (checkout) شده است، بنابراین ادغام تا بازگرداندن آن رد می‌شود.",
  );
}

/** DEC-005: the marked set contains no merge-selectable row. */
export function emptySelectionReason(locale: string): string {
  return t(
    locale,
    "None of the changes in this set can be merged, so nothing was marked as mergeable.",
    "هیچ‌یک از تغییرات این مجموعه قابل ادغام نیست، بنابراین چیزی برای ادغام علامت‌گذاری نشده است.",
  );
}

/**
 * p.25's failure answer begins with "The system responds with a message that the merge
 * process failed". An apply that began and rolled back therefore has to arrive as a
 * sentence, not as the code alone — the code is what the journal and the tests name, but
 * the operator is promised words.
 */
export function mergeFailedReason(locale: string): string {
  return t(
    locale,
    "The merge process failed. Nothing was written to the source project.",
    "فرآیند ادغام ناموفق بود. هیچ چیزی در پروژهٔ مبدأ نوشته نشد.",
  );
}

/** The composition refused before any write, so the message must not read as a rolled-back merge. */
export function mergeTransactionUnavailableReason(locale: string): string {
  return t(
    locale,
    "This deployment cannot open one transaction over the source project, so the merge was not attempted.",
    "این استقرار نمی‌تواند یک تراکنش روی پروژهٔ مبدأ باز کند، بنابراین ادغام آغاز نشد.",
  );
}

const refusalReasons: Readonly<Record<string, (locale: string) => string>> = Object.freeze({
  SCENARIO_ALREADY_MERGED: alreadyMergedReason,
  SCENARIO_NOTHING_TO_MERGE: nothingToMergeReason,
  SCENARIO_SOURCE_CHECKED_OUT: sourceCheckedOutReason,
  SCENARIO_SELECTION_EMPTY: emptySelectionReason,
  SCENARIO_MERGE_APPLY_FAILED: mergeFailedReason,
  SCENARIO_MERGE_TRANSACTION_UNAVAILABLE: mergeTransactionUnavailableReason,
});

/**
 * The notice line for a refused preview or apply: the stable code first (it is what
 * the tests, the audit event and the log carry) and the reason second. A code this
 * table names is read in the interface language; any other code falls back to the
 * `reason` the service put in its detail, and only a refusal with neither is shown
 * as the bare code.
 */
export function refusalNotice(locale: string, error: { code: string; details?: unknown }): string {
  const localized = refusalReasons[error.code]?.(locale);
  const detail = error.details;
  const serverReason =
    typeof detail === "object" && detail !== null && "reason" in detail
      ? String((detail as Record<string, unknown>).reason)
      : "";
  const reason = localized ?? (serverReason || "");
  const base = reason ? `${error.code}: ${reason}` : error.code;
  // p.25 does not let a failed merge end as a bare sentence: the notification carries the
  // log file too, and the service put that file's location in the same detail object.
  const log = failureLogNotice(locale, detail);
  return log ? `${base} ${log}` : base;
}

/**
 * p.25: "If the merge fails, P6 displays a message and writes prmReflectionMerge.log in
 * the temporary directory, notifying of the log file's location." The service returns the
 * descriptor its own write produced (`details.failure_log`), so this sentence names the
 * path the operator is meant to open — and says plainly when nothing was written, because
 * a notification that invents a path is worse than no notification at all.
 */
export function failureLogNotice(locale: string, details: unknown): string {
  const log = (details as { failure_log?: unknown } | null | undefined)?.failure_log;
  if (typeof log !== "object" || log === null) return "";
  const row = log as Record<string, unknown>;
  const name = typeof row.name === "string" && row.name ? row.name : "prmReflectionMerge.log";
  const path = typeof row.path === "string" ? row.path : "";
  if (row.written === false) {
    const why = typeof row.reason === "string" && row.reason ? ` (${row.reason})` : "";
    return t(
      locale,
      `The failure log ${name} could not be written in the temporary directory${why}.`,
      `ژورنال خطا ${name} در پوشهٔ موقت نوشته نشد${why}.`,
    );
  }
  if (!path) return "";
  return t(
    locale,
    `The failure is written to ${path}.`,
    `جزئیات این خطا در ${path} نوشته شده است.`,
  );
}

/**
 * The sentence a disabled register menu item carries (Help v26 p.25: the entry is
 * *disabled* when the source is checked out, when a side is opened by another user, or
 * when the account lacks the privilege). One table for both surfaces on purpose: the
 * menu and the dialog must never tell the user two different things about the same rule,
 * and the code itself is what the service refused with (DEC-010).
 */
export function menuEntryReason(locale: string, code: string): string {
  switch (code) {
    case "SCENARIO_SUPERUSER_REQUIRED":
      return t(
        locale,
        "Merging needs the project superuser on both the source project and the reflection.",
        "ادغام به کاربر ارشد پروژه هم روی پروژهٔ مبدأ و هم روی بازتاب نیاز دارد.",
      );
    case "SCENARIO_SOURCE_CHECKED_OUT":
      return sourceCheckedOutReason(locale);
    case "SCENARIO_ALREADY_MERGED":
      return alreadyMergedReason(locale);
    case "SCENARIO_CROSS_TENANT_LINK":
      return t(
        locale,
        "The source project belongs to another tenant, so this reflection cannot be merged here.",
        "پروژهٔ مبدأ به مستأجر دیگری تعلق دارد، بنابراین این بازتاب در این جا ادغام نمی‌شود.",
      );
    case "SCENARIO_NOT_FOUND_OR_NOT_AUTHORIZED":
    case "PROJECT_NOT_FOUND":
      return t(
        locale,
        "The source project is no longer readable, so the reflection has nothing to merge into.",
        "پروژهٔ مبدأ دیگر خوانده نمی‌شود، بنابراین بازتاب چیزی برای ادغام ندارد.",
      );
    case "MENU_CREATE_DENIED_ACCOUNT":
      return t(
        locale,
        "This account cannot create projects, so it cannot create a reflection either.",
        "این حساب اجازهٔ ساختن پروژه ندارد، بنابراین بازتاب هم نمی‌تواند بسازد.",
      );
    case "MENU_CREATE_DENIED_PRIVILEGE":
      return t(
        locale,
        "You do not have access to create projects in this tenant.",
        "شما دسترسی به ساختن پروژه در این مستأجر ندارید.",
      );
    default:
      return "";
  }
}

type DialogUi = {
  dialogTitle: string;
  sourceLabel: string;
  reflectionLabel: string;
  groupBy: string;
  groupByActivity: string;
  groupBySubjectArea: string;
  statusColumn: string;
  fieldColumn: string;
  valueBefore: string;
  valueAfter: string;
  mergeColumn: string;
  selectAll: string;
  clearAll: string;
  gridEmpty: string;
  priorToMerging: string;
  baselineCopy: string;
  baselineCopyNote: string;
  xerBackup: string;
  afterMerging: string;
  afterMergingKeep: string;
  afterMergingDelete: string;
  afterMergingReplace: string;
  afterMergingNote: string;
  display: string;
  displayReflectionDifferences: string;
  mergeChanges: string;
  merging: string;
  mergeFailed: string;
  cancel: string;
  notApplied: string;
  schedulingNote: string;
};

function labels(locale: string): DialogUi {
  return {
    dialogTitle: t(locale, "Preview Changes to Project", "پیش‌نمایش تغییرات پروژه"),
    sourceLabel: t(locale, "Source project", "پروژهٔ مبدأ"),
    reflectionLabel: t(locale, "Reflection", "بازتاب"),
    groupBy: t(locale, "Group Changes by", "گروه‌بندی تغییرات بر اساس"),
    groupByActivity: t(locale, "Activity", "فعالیت"),
    groupBySubjectArea: t(locale, "Subject Area", "حوزهٔ موضوعی"),
    statusColumn: t(locale, "Status", "وضعیت"),
    fieldColumn: t(locale, "Field", "فیلد"),
    valueBefore: t(locale, "Value before merging", "مقدار پیش از ادغام"),
    valueAfter: t(locale, "Value after merging", "مقدار پس از ادغام"),
    mergeColumn: t(locale, "Merge", "ادغام"),
    selectAll: t(locale, "Select All", "انتخاب همه"),
    clearAll: t(locale, "Clear All", "پاک‌کردن همه"),
    gridEmpty: t(locale, "No differences between the reflection and the source.", "هیچ تفاوتی بین بازتاب و مبدأ نیست."),
    priorToMerging: t(locale, "Prior to merging", "پیش از ادغام"),
    baselineCopy: t(locale, "Create a copy of the source project as a baseline", "ساختن رونوشت پروژهٔ مبدأ به‌عنوان مبنا"),
    baselineCopyNote: t(locale, "The baseline is named with the next available -B number.", "نام مبنا با نخستین شمارهٔ -B در دسترس ساخته می‌شود."),
    xerBackup: t(locale, "Create a backup file (.xer)", "ساختن فایل پشتیبان (.xer)"),
    afterMerging: t(locale, "After merging", "پس از ادغام"),
    afterMergingKeep: t(locale, "Keep the current reflection project", "نگه‌داشتن پروژهٔ بازتاب کنونی"),
    afterMergingDelete: t(locale, "Delete the current reflection project", "حذف پروژهٔ بازتاب کنونی"),
    afterMergingReplace: t(locale, "Replace the current reflection project with the source project", "جایگزینی پروژهٔ بازتاب کنونی با پروژهٔ مبدأ"),
    afterMergingNote: afterMergingUnavailableReason(locale),
    display: t(locale, "Display", "نمایش"),
    displayReflectionDifferences: t(locale, "Reflection Differences", "تفاوت‌های بازتاب"),
    mergeChanges: t(locale, "Merge Changes", "ادغام تغییرات"),
    merging: t(locale, "Merging changes…", "در حال ادغام تغییرات…"),
    mergeFailed: t(
      locale,
      "The merge could not be applied; the source project is unchanged.",
      "ادغام اعمال نشد؛ پروژهٔ مبدأ تغییری نکرده است.",
    ),
    cancel: t(locale, "Cancel", "لغو"),
    notApplied: t(locale, "not applied", "اعمال نشد"),
    schedulingNote: t(
      locale,
      "Scheduling related date fields are not shown here but may be updated upon merging changes.",
      "فیلدهای تاریخِ زمان‌بندی اینجا نشان داده نمی‌شوند اما ممکن است هنگام ادغام تغییرات به‌روزرسانی شوند.",
    ),
  };
}

type GridGroup = {
  key: string;
  title: string;
  activityId: string;
  selectable: boolean;
  rows: readonly ScenarioMergeResponse["grid"][number][];
};

function groupRows(
  response: ScenarioMergeResponse,
  groupBy: ScenarioMergeGroupBy,
): readonly GridGroup[] {
  const groups = new Map<string, GridGroup>();
  for (const row of response.grid) {
    const key = groupBy === "activity" ? row.activity_id : row.subject_area || row.domain;
    const title = groupBy === "activity"
      ? `${row.band || row.activity_id}${row.activity_id ? ` — ${row.activity_id}` : ""}`
      : row.subject_area || row.domain;
    const existing = groups.get(key);
    if (existing) {
      groups.set(key, { ...existing, rows: [...existing.rows, row] });
      continue;
    }
    groups.set(key, {
      key,
      title,
      activityId: row.activity_id,
      selectable: row.merge_selectable,
      rows: [row],
    });
  }
  return [...groups.values()];
}

/**
 * Whether this grid row is the one that carries its band's Merge check box (p.20, p.24).
 *
 * `boxed` holds the activities that already have a box in the group being rendered, so the
 * answer is yes for the first selectable row of each activity and no for the rest. A row the
 * plan cannot write (a Duplicate Record, or a project/WBS band the Merge column refuses) never
 * takes the box, which is the point: it is still displayed, with its own refusal sentence.
 */
export function carriesCheckBox(
  row: ScenarioMergeResponse["grid"][number],
  boxed: ReadonlySet<string>,
): boolean {
  return row.merge_selectable && Boolean(row.activity_id) && !boxed.has(row.activity_id);
}

function renderGridBody(
  response: ScenarioMergeResponse,
  draft: ScenarioMergeDraft,
  ui: DialogUi,
): string {
  if (!response.grid.length) {
    return `<tr><td colspan="5" class="cp-scenario-grid-empty">${esc(ui.gridEmpty)}</td></tr>`;
  }
  const parts: string[] = [];
  for (const group of groupRows(response, draft.group_by)) {
    // The Merge column marks a band, not a row, so the box belongs to one row per activity
    // inside the group: that activity's first merge-selectable row. Anchoring it to index 0 let
    // a whole-record row the user cannot mark -- a Duplicate Record, p.24 -- swallow the box of a
    // record the merge can apply, and subject-area grouping left every activity after the first
    // one in the group without a box at all. mergeRequest sends explicit ids the moment a box is
    // cleared, so an unmarkable row is a silently dropped record.
    const boxed = new Set<string>();
    group.rows.forEach((row) => {
      const showCheckbox = carriesCheckBox(row, boxed);
      if (showCheckbox) boxed.add(row.activity_id);
      const checked = Boolean(draft.marked[row.activity_id]);
      parts.push(`<tr data-scenario-row="${esc(group.key)}">
        <td>${esc(row.status)}${row.will_apply ? "" : ` <small class="cp-scenario-not-applied">(${esc(ui.notApplied)})</small>`}</td>
        <td>${esc(row.label || row.field)}</td>
        <td>${esc(row.value_before_merging)}</td>
        <td>${esc(row.value_after_merging)}</td>
        <td class="cp-scenario-merge-cell">${
          showCheckbox
            ? `<input type="checkbox" data-scenario-mark="${esc(row.activity_id)}" aria-label="${esc(ui.mergeColumn)}: ${esc(group.title)}"${checked ? " checked" : ""}${row.merge_selectable ? "" : " disabled"}>`
            : ""
        }</td>
      </tr>`);
    });
  }
  return parts.join("");
}

function renderDialogBody(
  response: ScenarioMergeResponse,
  draft: ScenarioMergeDraft,
  ui: DialogUi,
  options: ScenarioMergeDialogOptions,
): string {
  const mergeEnabled = options.canWrite && canMerge(response, draft);
  const groupRadio = (value: ScenarioMergeGroupBy, label: string): string =>
    `<label class="cp-scenario-group-option">
      <input type="radio" name="group-by" value="${value}"${draft.group_by === value ? " checked" : ""}>
      <span>${esc(label)}</span>
    </label>`;
  const afterRadio = (value: "keep" | "delete" | "replace", label: string, disabled: boolean): string =>
    `<label class="cp-scenario-after-option${disabled ? " is-disabled" : ""}">
      <input type="radio" name="after-merging" value="${value}"${draft.after_merging === value ? " checked" : ""}${disabled ? " disabled" : ""}>
      <span>${esc(label)}</span>
    </label>`;
  return `<form method="dialog" data-scenario-form>
    <h2 id="cp-scenario-heading">${esc(ui.dialogTitle)}</h2>
    <p class="cp-scenario-parties">
      <span>${esc(ui.reflectionLabel)}: <strong>${esc(response.reflection.project_id)}</strong></span>
      <span>${esc(ui.sourceLabel)}: <strong>${esc(response.source.project_id)}</strong></span>
    </p>
    ${options.canWrite ? "" : `<p class="cp-scenario-readonly" role="status" data-scenario-readonly>${esc(readonlyReason(options.locale))}</p>`}
    <fieldset class="cp-scenario-group">
      <legend>${esc(ui.groupBy)}</legend>
      ${groupRadio("activity", ui.groupByActivity)}
      ${groupRadio("subject_area", ui.groupBySubjectArea)}
    </fieldset>
    <div class="cp-scenario-grid-wrap">
      <table class="cp-scenario-grid">
        <thead>
          <tr>
            <th scope="col">${esc(ui.statusColumn)}</th>
            <th scope="col">${esc(ui.fieldColumn)}</th>
            <th scope="col">${esc(ui.valueBefore)}</th>
            <th scope="col">${esc(ui.valueAfter)}</th>
            <th scope="col">${esc(ui.mergeColumn)}</th>
          </tr>
        </thead>
        <tbody data-scenario-grid>${renderGridBody(response, draft, ui)}</tbody>
      </table>
    </div>
    <div class="cp-scenario-grid-actions">
      <button type="button" data-scenario-action="select-all" ${selectableActivities(response).length ? "" : "disabled"}>${esc(ui.selectAll)}</button>
      <button type="button" data-scenario-action="clear-all" ${selectableActivities(response).length ? "" : "disabled"}>${esc(ui.clearAll)}</button>
    </div>
    ${response.scheduling_fields_applied.length
      ? `<p class="cp-scenario-scheduling" role="note">${esc(ui.schedulingNote)} <code>${esc(response.scheduling_fields_applied.join(", "))}</code></p>`
      : ""}
    <fieldset class="cp-scenario-prior">
      <legend>${esc(ui.priorToMerging)}</legend>
      <label class="cp-scenario-prior-option">
        <input type="checkbox" data-scenario-baseline-copy${draft.baseline_copy ? " checked" : ""}>
        <span>${esc(ui.baselineCopy)}</span>
        <small>${esc(response.baseline.name ? `${ui.baselineCopyNote} (${esc(response.baseline.name)})` : ui.baselineCopyNote)}</small>
      </label>
      <label class="cp-scenario-prior-option is-disabled" title="${esc(xerBackupReason(options.locale))}">
        <input type="checkbox" disabled>
        <span>${esc(ui.xerBackup)}</span>
        <small>${esc(xerBackupReason(options.locale))}</small>
      </label>
    </fieldset>
    <fieldset class="cp-scenario-after">
      <legend>${esc(ui.afterMerging)}</legend>
      ${afterRadio("keep", ui.afterMergingKeep, false)}
      ${afterRadio("delete", ui.afterMergingDelete, true)}
      ${afterRadio("replace", ui.afterMergingReplace, true)}
      <p class="cp-dialog-note">${esc(ui.afterMergingNote)}</p>
    </fieldset>
    <div class="cp-scenario-display">
      <span>${esc(ui.display)}:</span>
      <select data-scenario-display aria-label="${esc(ui.display)}">
        <option selected>${esc(ui.displayReflectionDifferences)}</option>
      </select>
    </div>
    <span class="cp-scenario-notice" role="status" aria-live="polite" data-scenario-notice></span>
    <div class="cp-dialog-buttons">
      <button type="button" data-scenario-action="merge" class="cp-dialog-primary" data-scenario-merge ${mergeEnabled ? "" : "disabled"}>${esc(ui.mergeChanges)}</button>
      <button type="button" data-scenario-action="cancel" data-scenario-cancel>${esc(ui.cancel)}</button>
    </div>
  </form>`;
}

/**
 * Mount the modal dialog. The merge call goes through the same ScenarioClient
 * the caller previewed with, so run_id pins the grid this dialog displayed.
 */
export function mountScenarioMergeDialog(options: ScenarioMergeDialogOptions): void {
  document.querySelectorAll<HTMLElement>("[data-scenario-merge-dialog]").forEach((element) => element.remove());
  const ui = labels(options.locale);
  let draft = createScenarioMergeDraft(options.response);
  let busy = false;

  const dialog = document.createElement("dialog");
  dialog.className = "cp-desktop-dialog cp-scenario-dialog";
  dialog.dataset.scenarioMergeDialog = "";
  dialog.setAttribute("aria-labelledby", "cp-scenario-heading");
  document.body.append(dialog);

  const notice = (message: string, isError = false): void => {
    const element = dialog.querySelector<HTMLElement>("[data-scenario-notice]");
    if (!element) return;
    element.textContent = message;
    element.dataset.state = isError ? "error" : "ok";
  };

  const close = (): void => {
    if (typeof dialog.close === "function" && dialog.open) {
      dialog.close();
      return;
    }
    dialog.remove();
    options.onClosed?.();
  };

  const render = (): void => {
    dialog.innerHTML = renderDialogBody(options.response, draft, ui, options);
  };

  const merge = async (): Promise<void> => {
    if (busy || !options.canWrite || !canMerge(options.response, draft)) return;
    busy = true;
    notice(ui.merging);
    try {
      const result = await options.client.merge(
        options.context,
        options.response.reflection.project_id,
        mergeRequest(options.response, draft),
      );
      busy = false;
      if (!result.ok) {
        notice(refusalNotice(options.locale, result.error), true);
        return;
      }
      if (typeof dialog.close === "function" && dialog.open) dialog.close();
      else dialog.remove();
      options.onMerged?.(result.data);
    } catch (error) {
      busy = false;
      console.error("Scenario merge failed", error);
      notice(ui.mergeFailed, true);
    }
  };

  dialog.addEventListener("click", (event) => {
    const target = event.target as HTMLElement | null;
    if (!target) return;
    const action = target.closest<HTMLElement>("[data-scenario-action]")?.dataset.scenarioAction;
    if (action === "select-all") {
      draft = selectAllActivities(options.response, draft);
      render();
      return;
    }
    if (action === "clear-all") {
      draft = clearAllActivities(draft);
      render();
      return;
    }
    if (action === "merge") {
      void merge();
      return;
    }
    if (action === "cancel") close();
  });

  dialog.addEventListener("change", (event) => {
    const target = event.target as HTMLInputElement | null;
    if (!target) return;
    const mark = target.closest<HTMLInputElement>("[data-scenario-mark]");
    if (mark?.dataset.scenarioMark) {
      draft = toggleActivityMark(options.response, draft, mark.dataset.scenarioMark);
      render();
      return;
    }
    if (target.matches("[data-scenario-baseline-copy]")) {
      draft = setBaselineCopy(draft, target.checked);
      render();
      return;
    }
    if (target.name === "group-by") {
      draft = setGroupBy(draft, target.value === "subject_area" ? "subject_area" : "activity");
      render();
      return;
    }
    if (target.name === "after-merging") {
      try {
        draft = setAfterMerging(draft, target.value as "keep" | "delete" | "replace");
        render();
      } catch (error) {
        if (error instanceof Error && error.message === "AFTER_MERGING_UNAVAILABLE") {
          notice(ui.afterMergingNote, true);
          render();
        }
      }
    }
  });

  dialog.addEventListener("close", () => {
    dialog.remove();
    options.onClosed?.();
  });

  render();
  if (typeof dialog.showModal === "function") dialog.showModal();
  else dialog.setAttribute("open", "");
}
