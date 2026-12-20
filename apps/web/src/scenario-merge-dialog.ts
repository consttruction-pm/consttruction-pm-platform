/**
 * The *Preview Changes to Project* dialog (Help G57535-02, printed p.21-22 of 61, “There
 * are two ways the changes can be viewed, or grouped, in the Preview Changes to Project
 * dialog box: by subject area or by activity.”, and p.112-114 of 187, “Use the Preview
 * Changes to Project dialog box to choose which changes made to a reflection should be
 * merged into the source project.”) — Line 2 scenario wiring.
 *
 * The reference dialog shows the difference grid (Status / Field / Value before
 * merging / Value after merging / Merge), groups changes by Activity (default) or
 * Subject Area, marks every activity check box by default (p.22 of 61: "By
 * default, if there are any activities with changes, all activity check boxes
 * will be marked"; corpus 15508-15509 under the `Page 22 of 61` footer at 15554),
 * offers the Prior to merging baseline copy, the After merging radio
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
import type { ScenarioClient, ScenarioManualDeletionRecord, ScenarioMergeResponse } from "./scenario-api.js";
import { translateWorkspaceUiText } from "./workspace-localization.js";
import {
  isManualDeletionReason,
  manualDeletionHeading,
  manualDeletionNotice,
  manualDeletionRecordLabels,
  notAppliedReasonText,
} from "./scenario-reasons.js";
import {
  bandKeys,
  buildDifferenceReport,
  carriesCheckBox,
  collapseAllBands,
  differenceReportTsv,
  expandAllBands,
  EXPANDED_BANDS,
  findInReport,
  groupRows,
  nextFinding,
  pageSetupFromDocument,
  renderPreviewSurface,
  renderReportHtml,
  reportFileName,
  reportLabels,
  stepZoom,
  toggleBandCollapsed,
  type CollapsedBands,
  type DifferenceReport,
  type GridGroup,
  type ReportFinding,
} from "./scenario-difference-report.js";

export type ScenarioMergeGroupBy = "activity" | "subject_area";

export type ScenarioMergeDraft = {
  group_by: ScenarioMergeGroupBy;
  /** activity_id -> marked; only selectable activities appear here. */
  marked: Readonly<Record<string, boolean>>;
  baseline_copy: boolean;
  /** Empty means the capture reads the currency from the source's cost rows. */
  baseline_currency: string;
  after_merging: "keep" | "replace";
  xer_backup: boolean;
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

/** p.22 of 61 (corpus 15508-15509): by default every mergeable activity row is marked. */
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
    xer_backup: false,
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

/** The Prior to merging .xer backup check box (DEC-022). */
export function setXerBackup(draft: ScenarioMergeDraft, value: boolean): ScenarioMergeDraft {
  return { ...draft, xer_backup: value };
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
 * The After merging radio group: Keep and Replace are reachable. Replace refreshes
 * the reflection from the source project's data after the merge. Delete needs a
 * project-delete path this repository does not have
 * (DEC-003), so the state function refuses it instead of pretending to remember a
 * box the service would refuse.
 */
export function setAfterMerging(
  draft: ScenarioMergeDraft,
  value: "keep" | "delete" | "replace",
): ScenarioMergeDraft {
  if (value === "delete") throw new Error("AFTER_MERGING_UNAVAILABLE");
  return { ...draft, after_merging: value };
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
  options: {
    baseline_copy: boolean;
    baseline_currency?: string;
    after_merging: "keep" | "replace";
    xer_backup: boolean;
  };
  run_id: string;
} {
  const selectable = selectableActivities(response);
  const marked = markedActivities(response, draft);
  const selection = marked.length === selectable.length && marked.length > 0
    ? undefined
    : { activity_ids: marked };
  const options = draft.baseline_currency
    ? {
        baseline_copy: draft.baseline_copy,
        baseline_currency: draft.baseline_currency,
        after_merging: draft.after_merging,
        xer_backup: draft.xer_backup,
      }
    : {
        baseline_copy: draft.baseline_copy,
        after_merging: draft.after_merging,
        xer_backup: draft.xer_backup,
      };
  return { selection, options, run_id: response.run_id };
}

/** DEC-022: the .xer backup is generated before the merge and downloaded when it completes. */
export function xerBackupNote(locale: string): string {
  return t(
    locale,
    "The source project is saved as an .xer file before the merge and downloaded when the merge completes.",
    "پروژهٔ مبدأ پیش از ادغام در فایل .xer ذخیره و پس از تکمیل ادغام بارگیری می‌شود.",
  );
}

/** The downloadable backup carried by an applied merge answer, or null. */
export function xerBackupPayload(
  response: ScenarioMergeResponse,
): { name: string; content: string } | null {
  const backup = response.xer_backup;
  if (!backup || !backup.created || !backup.name || !backup.content) return null;
  return { name: backup.name, content: backup.content };
}

function downloadXerBackupFile(name: string, content: string): void {
  try {
    if (
      typeof document === "undefined" ||
      typeof URL === "undefined" ||
      typeof URL.createObjectURL !== "function"
    ) {
      return;
    }
    const blob = new Blob([content], { type: "application/xer;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = name;
    anchor.style.display = "none";
    document.body?.appendChild(anchor);
    anchor.click();
    anchor.remove();
    URL.revokeObjectURL(url);
  } catch {
    // A browser that refuses the download must not turn a completed merge into a failure.
  }
}

/** DEC-003: Delete (not Replace) needs a project-delete path this repository does not have. */
export function afterMergingUnavailableReason(locale: string): string {
  return t(
    locale,
    "Delete needs a project-delete path this repository does not have; choose Keep or Replace.",
    "حذف به مسیر حذف پروژه‌ای نیاز دارد که این مخزن ندارد؛ «نگه‌داشتن» یا «جایگزینی» را انتخاب کنید.",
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

/**
 * p.88's Note, in the page's own words: the reflection exists, but it never became
 * What-If, so it cannot be merged from this session. Named apart from a write failure
 * because the user's next step differs: one needs an access grant, the other a retry.
 */
export function statusWriteDeniedReason(locale: string): string {
  return t(
    locale,
    "The reflection project was created, but it could not be marked What-If. Changing a project's status requires the appropriate access rights, so this reflection cannot be merged from this session.",
    "پروژهٔ بازتاب ساخته شد، اما نتوانست وضعیت فرضی بگیرد؛ تغییر وضعیت یک پروژه به دسترسی مناسب نیاز دارد، بنابراین این بازتاب از این نشست ادغام نخواهد شد.",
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
  SCENARIO_STATUS_WRITE_DENIED: statusWriteDeniedReason,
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
 * The instructions a merge answer carries, keyed by the id the service sends.
 *
 * G57535-02 printed p.23 of 61 states the first one under "Merge the changes" — "We
 * suggest opening and scheduling the source project after merging changes into it"
 * (corpus 15576-15577, sheet footer `Page 23 of 61` at 15610) — and printed p.113 of
 * 187 the second, for the records a merge leaves behind. The wording is here so a
 * Persian operator reads the advice instead of the journal's English; the service
 * stays the author of *whether* an instruction applies, which is what DEC-014 means
 * by the interface carrying the service's own answer.
 */
const nextActionSentences: Record<string, (locale: string) => string> = {
  open_and_schedule_source: (locale) =>
    t(
      locale,
      "We suggest opening and scheduling the source project after merging changes into it.",
      "توصیه می‌شود پس از ادغام تغییرات در پروژهٔ مبدأ، آن پروژه را باز کنید و زمان‌بندی‌اش را اجرا کنید.",
    ),
  delete_listed_records_manually: (locale) =>
    t(
      locale,
      "Delete the listed records from the source project by hand; a merge leaves them in place.",
      "رکوردهای فهرست‌شده را به‌صورت دستی از پروژهٔ مبدأ حذف کنید؛ ادغام آن‌ها را از بین نمی‌برد.",
    ),
};

/**
 * The instruction lines of one merge answer, in the service's own order.
 *
 * An id this table does not know keeps the sentence the service paired with it: an
 * instruction the product decided to give is never dropped because the interface has
 * not caught up with it. A payload that predates the ids falls back to the sentences
 * wholesale, and the two lists are pinned to equal length on the service side.
 */
export function postMergeInstructions(
  locale: string,
  response: Pick<ScenarioMergeResponse, "next_actions" | "next_action_keys">,
): string[] {
  const sentences = response.next_actions ?? [];
  const keys = response.next_action_keys ?? [];
  if (!keys.length) return [...sentences];
  const lines: string[] = [];
  keys.forEach((key, index) => {
    const line = nextActionSentences[key]?.(locale) ?? sentences[index] ?? "";
    if (line) lines.push(line);
  });
  return lines;
}

/**
 * The notice the register shows when a merge is applied.
 *
 * The dialog closes on success and nothing else said so, so the first sentence is the
 * applied answer itself — what was written and where — and the rest is p.23's
 * instruction. Both come from the response, not from a client-side guess.
 */
export function postMergeNotice(
  locale: string,
  response: ScenarioMergeResponse,
): string {
  const operations = response.counts.operations ?? 0;
  const head = t(
    locale,
    `Merge applied: ${operations} record operations written to ${response.source.project_id}.`,
    `ادغام اعمال شد: ${operations} عملیات روی رکوردها در پروژهٔ ${response.source.project_id} نوشته شد.`,
  );
  return [head, ...postMergeInstructions(locale, response)].join(" ");
}

/**
 * The warnings a merge answer carries, keyed by the id the service sends.
 *
 * Four notes exist because four things are true of a merge and of nothing else. Each page address
 * sits on the same line as the corpus band that proves it: the checker pairs a cite with the band on
 * its own line, and a band wrapped to the next line is read against the neighbouring sentence.
 *
 * - DEC-001's indistinguishable relationship removal, answered by the dialog the merge opens:
 *   p.21 of 61, corpus 15486-15487, sheet footer `Page 21 of 61` at 15501;
 * - the records a merge leaves behind in the source project, p.113 of 187, corpus 33852-33854;
 * - the baseline copy that makes the merge reversible, p.22 of 61, corpus 15534-15536, sheet footer
 *   `Page 22 of 61` at 15554;
 * - the scheduling dates the preview never shows, p.25 of 61, corpus 15698-15699, sheet footer
 *   `Page 25 of 61` at 15718.
 *
 * The English half is the service's own sentence, returned untouched: the journal, the refusal and
 * the screen must not describe one rule in two vocabularies (DEC-014). Only the Persian half is
 * written here, and it is written against that sentence, so the count, the tense and the field list
 * the service alone knows survive the translation instead of being guessed at.
 */
const warningSentences: Record<string, (locale: string, sentence: string) => string> = {
  relationship_removal_needs_baseline: (locale, sentence) => {
    const count = /^(\d+) source relationship\(s\)/.exec(sentence)?.[1] ?? "";
    const preview = sentence.includes("would be removed");
    if (!count) return sentence;
    return t(
      locale,
      sentence,
      `${count} رابطه از پروژهٔ مبدأ با این ادغام ${preview ? "حذف خواهد شد" : "حذف شد"}. ` +
        "موتور نمی‌تواند حذفِ رکورد در بازتاب را از افزوده‌شدنِ همان رابطه به مبدأ پس از ساختِ " +
        "بازتاب تشخیص دهد (DEC-001)؛ برای برگشت‌پذیر شدن این حذف، جعبهٔ baselineِ «پیش از ادغام» را علامت بزنید.",
    );
  },
  manual_deletion_required: (locale, sentence) =>
    t(
      locale,
      sentence,
      "رکوردهایی که زیرِ manual_deletion_required فهرست شده‌اند هنوز در پروژهٔ مبدأ وجود دارند؛ " +
        "ادغام آن‌ها را حذف نمی‌کند (G57535-02 ص ۱۱۳).",
    ),
  no_prior_merge_baseline: (locale, sentence) => {
    const preview = sentence.includes("is marked");
    return t(
      locale,
      sentence,
      "هیچ baselineِ پیش از ادغام علامت نخورده است، پس این ادغام نسخهٔ بازگشتی‌ای در پروژهٔ مبدأ " +
        `${preview ? "نخواهد داشت" : "ندارد"} (G57535-02 ص ۲۲).`,
    );
  },
  scheduling_fields_updated: (locale, sentence) => {
    const at = sentence.indexOf("): ");
    const fields = at < 0 ? "" : sentence.slice(at + 3);
    const preview = sentence.includes("would be updated");
    if (!fields) return sentence;
    return t(
      locale,
      sentence,
      "فیلدهای تاریخِ مربوط به زمان‌بندی در پیش‌نمایش نشان داده نمی‌شوند، اما ادغام آن‌ها را " +
        `${preview ? "به‌روزرسانی خواهد کرد" : "به‌روزرسانی کرد"} (G57535-02 ص ۲۵): ${fields}`,
    );
  },
};

/**
 * The warning lines of one merge answer, in the service's own order, one per warning.
 *
 * The loop walks the sentences, not the ids: a note the service emitted without a key of its
 * own is still a note the operator has to see, so it is printed in the English the service
 * journalled rather than dropped for the interface not knowing it yet. An answer that predates
 * the ids takes the same path for every line.
 */
export function mergeWarningLines(
  locale: string,
  response: Pick<ScenarioMergeResponse, "warnings" | "warning_keys">,
): string[] {
  const sentences = response.warnings ?? [];
  const keys = response.warning_keys ?? [];
  const lines: string[] = [];
  sentences.forEach((sentence, index) => {
    const key = keys[index];
    const line = (key && warningSentences[key]?.(locale, sentence)) || sentence;
    if (line) lines.push(line);
  });
  return lines;
}

/**
 * The sentence a disabled register menu item carries (Help v26 p.25: the entry is
 * *disabled* when the source is checked out, when a side is opened by another user, or
 * when the account lacks the privilege). One table for both surfaces on purpose: the
 * menu and the dialog must never tell the user two different things about the same rule,
 * and the code itself is what the service refused with (DEC-014).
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
    case "SCENARIO_STATUS_WRITE_DENIED":
      return statusWriteDeniedReason(locale);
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

export type DialogUi = {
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
  /** p.113 Display menu items, and the reason a disabled one is disabled. */
  displayMenu: string;
  copyItem: string;
  findItem: string;
  findNextItem: string;
  printPreviewItem: string;
  expandAllItem: string;
  collapseAllItem: string;
  findPlaceholder: string;
  copyEmpty: string;
  nothingToPrint: string;
  nothingSelectable: string;
  searchFirst: string;
  noMatch: string;
  alreadyExpanded: string;
  alreadyCollapsed: string;
  copyDone: (lines: number) => string;
  copyFailed: string;
  findCount: (index: number, total: number) => string;
  bandSummary: (differences: number, marked: number) => string;
  collapsedHidden: (count: number) => string;
  printPassUnavailable: string;
  mergeChanges: string;
  merging: string;
  mergeFailed: string;
  cancel: string;
  notApplied: string;
  /** The service's own sentence for a row it will not apply, read in the interface language. */
  reasonText: (reason: string) => string;
  /** The manual-deletion instruction, said once for a plan that needs hand work. */
  manualDeletionNotice: string;
  /** The line above the record list: it counts the plan's own list, not the rows on screen. */
  manualDeletionHeading: (count: number) => string;
  /** Each record the merge leaves in the source, named the way the operator has to look it up. */
  manualDeletionRecords: (records: readonly ScenarioManualDeletionRecord[]) => readonly string[];
  schedulingNote: string;
  warningsTitle: string;
};

/** The dialog's label table, open to callers that need the same sentences the dialog shows. */
export function scenarioDialogLabels(locale: string): DialogUi {
  return labels(locale);
}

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
    displayMenu: t(locale, "Display", "نمایش"),
    copyItem: t(locale, "Copy", "کپی"),
    findItem: t(locale, "Find", "جستجو"),
    findNextItem: t(locale, "Find Next", "یافتن بعدی"),
    printPreviewItem: t(locale, "Print Preview", "پیش‌نمایش چاپ"),
    expandAllItem: t(locale, "Expand All", "بازکردن همه"),
    collapseAllItem: t(locale, "Collapse All", "بستن همه"),
    findPlaceholder: t(locale, "Find in the difference grid", "جستجو در گرید تفاوت‌ها"),
    copyEmpty: t(
      locale,
      "Nothing is visible to copy: the grid is empty or every node is collapsed.",
      "چیزی برای کپی دیده نمی‌شود: گرید خالی است یا همهٔ گره‌ها بسته‌اند.",
    ),
    nothingToPrint: t(
      locale,
      "There are no differences to print, so there is no report to preview.",
      "تفاوتی برای چاپ نیست، بنابراین گزارشی برای پیش‌نمایش وجود ندارد.",
    ),
    nothingSelectable: emptySelectionReason(locale),
    searchFirst: t(locale, "Enter something to find first.", "ابتدا چیزی را برای یافتن وارد کنید."),
    noMatch: t(locale, "Nothing in the visible grid matches.", "هیچ مورد دیده‌شدنی مطابق نیست."),
    alreadyExpanded: t(locale, "Every node is already expanded.", "همهٔ گره‌ها از پیش باز هستند."),
    alreadyCollapsed: t(locale, "Every node is already collapsed.", "همهٔ گره‌ها از پیش بسته هستند."),
    copyDone: (lines) =>
      t(locale, `${lines} row${lines === 1 ? "" : "s"} copied.`, `${lines} سطر کپی شد.`),
    copyFailed: t(
      locale,
      "The browser refused clipboard access; select the rows and copy them yourself.",
      "مرورگر دسترسی به کلیپ‌بورد را رد کرد؛ سطرها را خودتان انتخاب و کپی کنید.",
    ),
    findCount: (index, total) =>
      t(locale, `${index} of ${total}`, `${index} از ${total}`),
    bandSummary: (differences, marked) =>
      t(
        locale,
        `${differences} differences · ${marked} marked`,
        `${differences} تفاوت · ${marked} علامت‌خورده`,
      ),
    collapsedHidden: (count) =>
      t(locale, `${count} hidden by this collapsed node`, `${count} با این گرهٔ بسته پنهان است`),
    printPassUnavailable: t(
      locale,
      "This surface has no print pass; the preview and its HTML output are still available.",
      "این سطح مرحلهٔ چاپ ندارد؛ پیش‌نمایش و خروجی HTML در دسترس‌اند.",
    ),
    mergeChanges: t(locale, "Merge Changes", "ادغام تغییرات"),
    merging: t(locale, "Merging changes…", "در حال ادغام تغییرات…"),
    mergeFailed: t(
      locale,
      "The merge could not be applied; the source project is unchanged.",
      "ادغام اعمال نشد؛ پروژهٔ مبدأ تغییری نکرده است.",
    ),
    cancel: t(locale, "Cancel", "لغو"),
    notApplied: t(locale, "not applied", "اعمال نشد"),
    reasonText: (reason) => notAppliedReasonText(locale, reason),
    manualDeletionNotice: manualDeletionNotice(locale),
    manualDeletionHeading: (count) => manualDeletionHeading(locale, count),
    manualDeletionRecords: (records) => manualDeletionRecordLabels(locale, records),
    schedulingNote: t(
      locale,
      "Scheduling related date fields are not shown here but may be updated upon merging changes.",
      "فیلدهای تاریخِ زمان‌بندی اینجا نشان داده نمی‌شوند اما ممکن است هنگام ادغام تغییرات به‌روزرسانی شوند.",
    ),
    // The same word the interchange panel uses for the same idea, so one vocabulary (DEC-014).
    warningsTitle: t(locale, "Warnings", "هشدارها"),
  };
}

/**
 * The banding the grid and the printed difference report share. `groupRows` and
 * `carriesCheckBox` moved to scenario-difference-report.ts with SC-11 so the paper cannot
 * build a band one way and the screen another; they stay exported from here because that is
 * where every consumer already imports them from.
 */
export { carriesCheckBox, groupRows, type GridGroup } from "./scenario-difference-report.js";


/**
 * The hand-work block under the grid: the sheet's sentence, then every record it speaks about.
 *
 * The previous unit put that sentence on the refused rows and once below the grid. The rows are a
 * poor carrier for the *records*: the Display menu's collapse step hides a band, and a collapsed
 * band takes its rows out of the grid — so the work order an operator has to carry out afterwards
 * can be reduced to a sentence about records they cannot currently see. The plan answers with its
 * own record list, so this block reads the list and stays complete whatever the grid is showing.
 *
 * A payload older than the list still gets the sentence: `manual_deletion_required` is additive,
 * and the rows are all such an answer has.
 */
function manualDeletionBlock(response: ScenarioMergeResponse, ui: DialogUi): string {
  const labels = ui.manualDeletionRecords(response.manual_deletion_required);
  const namedByRow = response.grid.some((row) => isManualDeletionReason(row.not_applied_reason));
  if (!labels.length && !namedByRow) return "";
  const list = labels.length
    ? `<p class="cp-scenario-manual-deletion-count" data-scenario-manual-deletion-count>${esc(ui.manualDeletionHeading(labels.length))}</p>
      <ul class="cp-scenario-manual-deletion-list" data-scenario-manual-deletion-list>
        ${labels.map((label) => `<li data-scenario-manual-deletion-record>${esc(label)}</li>`).join("\n        ")}
      </ul>`
    : "";
  return `<div class="cp-scenario-manual-deletion" role="note" data-scenario-manual-deletion>
      <p>${esc(ui.manualDeletionNotice)}</p>
      ${list}
    </div>`;
}

function renderGridBody(
  response: ScenarioMergeResponse,
  draft: ScenarioMergeDraft,
  ui: DialogUi,
  collapsed: CollapsedBands,
  findings: readonly ReportFinding[],
  activeFinding: number | null,
): string {
  if (!response.grid.length) {
    return `<tr><td colspan="5" class="cp-scenario-grid-empty">${esc(ui.gridEmpty)}</td></tr>`;
  }
  const active = activeFinding === null ? null : findings[activeFinding] ?? null;
  const parts: string[] = [];
  let rowId = 0;
  for (const group of groupRows(response, draft.group_by)) {
    const isCollapsed = collapsed.has(group.key);
    // p.20 step 4: "Expand or collapse the nodes as you would like the information to be
    // displayed in the printout." The node is a row of the grid, and its state is the same
    // `collapsed` set the report is built from, so the node clicked here is the node that is
    // open or closed on paper.
    const markedCount = selectableActivities(response)
      .filter((activityId) => group.rows.some((row) => row.activity_id === activityId) && draft.marked[activityId])
      .length;
    parts.push(`<tr class="cp-scenario-band-node" data-scenario-band-node="${esc(group.key)}" role="row" tabindex="0" aria-expanded="${isCollapsed ? "false" : "true"}">
        <th colspan="5" scope="colgroup" class="cp-scenario-band-head">
          <button type="button" data-scenario-action="toggle-band" data-scenario-band="${esc(group.key)}" aria-expanded="${isCollapsed ? "false" : "true"}" aria-label="${esc(group.title)}">
            <span aria-hidden="true">${isCollapsed ? "▸" : "▾"}</span> ${esc(group.title)}
          </button>
          <small class="cp-scenario-band-count">${esc(ui.bandSummary(group.rows.length, markedCount))}</small>
          ${isCollapsed ? `<small class="cp-scenario-band-hidden">${esc(ui.collapsedHidden(group.rows.length))}</small>` : ""}
        </th>
      </tr>`);
    // The Merge column marks a band, not a row, so the box belongs to one row per activity
    // inside the group: that activity's first merge-selectable row. Anchoring it to index 0 let
    // a whole-record row the user cannot mark -- a Duplicate Record (p.25 at 15689-15691) -- swallow
    // the box of a record the merge can apply, and subject-area grouping left every activity after the first
    // one in the group without a box at all. mergeRequest sends explicit ids the moment a box is
    // cleared, so an unmarkable row is a silently dropped record.
    const boxed = new Set<string>();
    group.rows.forEach((row) => {
      const showCheckbox = carriesCheckBox(row, boxed);
      if (showCheckbox) boxed.add(row.activity_id);
      const checked = Boolean(draft.marked[row.activity_id]);
      const thisRowId = rowId;
      rowId += 1;
      const isTarget = active !== null && active.rowId === thisRowId;
      parts.push(`<tr data-scenario-row="${esc(group.key)}" data-scenario-band="${esc(group.key)}" data-scenario-row-id="${thisRowId}"${isTarget ? ' data-scenario-find="active"' : ""}${isCollapsed ? " hidden" : ""}>
        <td>${esc(row.status)}${row.will_apply ? "" : ` <small class="cp-scenario-not-applied"${row.not_applied_reason ? ` title="${esc(ui.reasonText(row.not_applied_reason))}"` : ""}>(${esc(ui.notApplied)})</small>`}</td>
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

/**
 * What the grid is showing right now: the node state from p.20 step 4, whether the p.113
 * Display menu is open (and where it was opened from, since the reference path is a right-click
 * inside the grid), and the current find. It is one object because every one of these changes
 * re-renders the whole body.
 */
export type ScenarioDisplayState = {
  collapsed: CollapsedBands;
  menuOpen: boolean;
  menuAnchor: { x: number; y: number } | null;
  findOpen: boolean;
  findNeedle: string;
  findings: readonly ReportFinding[];
  findCursor: number | null;
  hasRows: boolean;
  hasSelectable: boolean;
  visibleRows: number;
};

export const EMPTY_DISPLAY_STATE: ScenarioDisplayState = Object.freeze({
  collapsed: EXPANDED_BANDS,
  menuOpen: false,
  menuAnchor: null,
  findOpen: false,
  findNeedle: "",
  findings: Object.freeze([] as readonly ReportFinding[]),
  findCursor: null,
  hasRows: false,
  hasSelectable: false,
  visibleRows: 0,
});

export type ScenarioDisplayCommand =
  | "copy"
  | "select-all"
  | "find"
  | "find-next"
  | "print-preview"
  | "expand-all"
  | "collapse-all";

export type ScenarioDisplayMenuItem = {
  command: ScenarioDisplayCommand;
  label: string;
  enabled: boolean;
  reason: string;
};

/**
 * p.113's Display menu, in the order the reference names it: copy, select all, find, find next,
 * print preview, expand all, collapse all. An item that cannot act is returned disabled with the
 * sentence that says why, which is the rule every other menu in this application follows — a
 * command that silently does nothing is worse than one that admits it is idle.
 */
export function displayMenuItems(ui: DialogUi, state: ScenarioDisplayState): readonly ScenarioDisplayMenuItem[] {
  const allCollapsed = state.hasRows && state.visibleRows === 0;
  const anyCollapsed = state.collapsed.size > 0;
  const hasFindings = state.findings.length > 0;
  const item = (
    command: ScenarioDisplayCommand,
    label: string,
    enabled: boolean,
    reason: string,
  ): ScenarioDisplayMenuItem => ({ command, label, enabled, reason });
  return [
    item("copy", ui.copyItem, state.visibleRows > 0, state.visibleRows ? "" : ui.copyEmpty),
    item("select-all", ui.selectAll, state.hasSelectable, state.hasSelectable ? "" : ui.nothingSelectable),
    item("find", ui.findItem, state.hasRows, state.hasRows ? "" : ui.copyEmpty),
    item(
      "find-next",
      ui.findNextItem,
      hasFindings,
      hasFindings ? "" : state.findNeedle.trim() ? ui.noMatch : ui.searchFirst,
    ),
    item(
      "print-preview",
      ui.printPreviewItem,
      state.hasRows,
      state.hasRows ? "" : ui.nothingToPrint,
    ),
    item("expand-all", ui.expandAllItem, anyCollapsed, anyCollapsed ? "" : ui.alreadyExpanded),
    item(
      "collapse-all",
      ui.collapseAllItem,
      state.hasRows && !allCollapsed,
      state.hasRows ? (allCollapsed ? ui.alreadyCollapsed : "") : ui.nothingToPrint,
    ),
  ];
}

/** The menu markup. Anchored coordinates come from the right-click; the button path stays in flow. */
export function renderDisplayMenu(ui: DialogUi, state: ScenarioDisplayState): string {
  if (!state.menuOpen) return "";
  const position = state.menuAnchor
    ? `position:absolute;left:${Math.max(0, Math.round(state.menuAnchor.x))}px;top:${Math.max(0, Math.round(state.menuAnchor.y))}px;z-index:5;`
    : "margin-top:4px;";
  const style = `${position}border:1px solid #7f9db9;background:#f0f0f0;padding:4px;display:flex;flex-direction:column;gap:2px;min-width:14ex;`;
  const items = displayMenuItems(ui, state)
    .map(
      (menuItem) =>
        `<button type="button" role="menuitem" data-scenario-display-item="${menuItem.command}"${
          menuItem.enabled ? "" : " disabled"
        }${menuItem.reason ? ` title="${esc(menuItem.reason)}"` : ""}>${esc(menuItem.label)}</button>`,
    )
    .join("");
  return `<div class="cp-scenario-display-menu" role="menu" aria-label="${esc(ui.display)}" data-scenario-display-menu style="${style}">${items}</div>`;
}

function renderDisplayBlock(ui: DialogUi, state: ScenarioDisplayState): string {
  const countText = state.findings.length
    ? ui.findCount((state.findCursor ?? 0) + 1, state.findings.length)
    : state.findNeedle.trim()
      ? ui.noMatch
      : "";
  return `<div class="cp-scenario-display">
      <span>${esc(ui.display)}:</span>
      <select data-scenario-display aria-label="${esc(ui.display)}">
        <option selected>${esc(ui.displayReflectionDifferences)}</option>
      </select>
      <button type="button" data-scenario-action="display-menu" aria-haspopup="true" aria-expanded="${state.menuOpen ? "true" : "false"}">${esc(ui.displayMenu)}</button>
    </div>
    ${renderDisplayMenu(ui, state)}
    <div class="cp-scenario-find" data-scenario-find${state.findOpen ? "" : " hidden"}>
      <input type="search" data-scenario-find-input value="${esc(state.findNeedle)}" placeholder="${esc(ui.findPlaceholder)}" aria-label="${esc(ui.findItem)}">
      <button type="button" data-scenario-action="find-go">${esc(ui.findItem)}</button>
      <button type="button" data-scenario-action="find-next"${state.findings.length ? "" : " disabled"}>${esc(ui.findNextItem)}</button>
      <span class="cp-scenario-find-count" role="status" aria-live="polite" data-scenario-find-count>${esc(countText)}</span>
    </div>`;
}

function renderDialogBody(
  response: ScenarioMergeResponse,
  draft: ScenarioMergeDraft,
  ui: DialogUi,
  options: ScenarioMergeDialogOptions,
  display: ScenarioDisplayState,
): string {
  const mergeEnabled = options.canWrite && canMerge(response, draft);
  // Read once, because the block the operator sees has to be the block the probe counts.
  const warningLines = mergeWarningLines(options.locale, response);
  // The id rides along on the item so a witness can prove the line came from the pairing and not
  // from a string match; an answer that carries no ids leaves the attribute empty rather than
  // guessing which note is which.
  const warningKeys = response.warning_keys ?? [];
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
        <tbody data-scenario-grid>${renderGridBody(response, draft, ui, display.collapsed, display.findings, display.findCursor)}</tbody>
      </table>
    </div>
    <div class="cp-scenario-grid-actions">
      <button type="button" data-scenario-action="select-all" ${selectableActivities(response).length ? "" : "disabled"}>${esc(ui.selectAll)}</button>
      <button type="button" data-scenario-action="clear-all" ${selectableActivities(response).length ? "" : "disabled"}>${esc(ui.clearAll)}</button>
    </div>
    ${response.scheduling_fields_applied.length
      ? `<p class="cp-scenario-scheduling" role="note">${esc(ui.schedulingNote)} <code>${esc(response.scheduling_fields_applied.join(", "))}</code></p>`
      : ""}
    ${warningLines.length
      ? `<ul class="cp-scenario-warnings" role="note" aria-label="${esc(ui.warningsTitle)}" data-scenario-warnings>${warningLines
          .map((line, index) => `<li class="cp-scenario-warning" data-scenario-warning="${esc(warningKeys[index] ?? "")}">${esc(line)}</li>`)
          .join("")}</ul>`
      : ""}
    ${manualDeletionBlock(response, ui)}
    <fieldset class="cp-scenario-prior">
      <legend>${esc(ui.priorToMerging)}</legend>
      <label class="cp-scenario-prior-option">
        <input type="checkbox" data-scenario-baseline-copy${draft.baseline_copy ? " checked" : ""}>
        <span>${esc(ui.baselineCopy)}</span>
        <small>${esc(response.baseline.name ? `${ui.baselineCopyNote} (${esc(response.baseline.name)})` : ui.baselineCopyNote)}</small>
      </label>
      <label class="cp-scenario-prior-option">
        <input type="checkbox" data-scenario-xer-backup${draft.xer_backup ? " checked" : ""}>
        <span>${esc(ui.xerBackup)}</span>
        <small>${esc(xerBackupNote(options.locale))}</small>
      </label>
    </fieldset>
    <fieldset class="cp-scenario-after">
      <legend>${esc(ui.afterMerging)}</legend>
      ${afterRadio("keep", ui.afterMergingKeep, false)}
      ${afterRadio("delete", ui.afterMergingDelete, true)}
      ${afterRadio("replace", ui.afterMergingReplace, false)}
      <p class="cp-dialog-note">${esc(ui.afterMergingNote)}</p>
    </fieldset>
    ${renderDisplayBlock(ui, display)}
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
  /** The p.113 Display state: which nodes are collapsed, whether the menu is open, what find is running. */
  let display: ScenarioDisplayState = {
    ...EMPTY_DISPLAY_STATE,
    hasRows: options.response.grid.length > 0,
    hasSelectable: selectableActivities(options.response).length > 0,
  };
  let previewScale = 1;
  let previewHost: HTMLElement | null = null;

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

  /**
   * The report of what is on screen right now. The grid body and the report come from the same
   * call, so a node collapsed in the grid is a node collapsed in the printout, and the flat row
   * ids Find steps over are the rows the user can actually see.
   */
  const currentReport = (): DifferenceReport =>
    buildDifferenceReport(options.response, draft, display.collapsed);

  const recomputeFind = (): void => {
    display = {
      ...display,
      findings: findInReport(currentReport(), display.findNeedle),
      findCursor: null,
    };
  };

  const render = (): void => {
    const visible = currentReport().counts.visibleDifferences;
    display = { ...display, visibleRows: visible };
    dialog.innerHTML = renderDialogBody(options.response, draft, ui, options, display);
    const target = display.findings[display.findCursor ?? -1];
    if (target) {
      dialog
        .querySelector<HTMLElement>('[data-scenario-find="active"]')
        ?.scrollIntoView({ block: "center", inline: "nearest" });
    }
  };

  const closePreview = (): void => {
    previewHost?.remove();
    previewHost = null;
  };

  const previewHtml = (): string => {
    const report = currentReport();
    return renderPreviewSurface(
      report,
      renderReportHtml(report, reportLabels(options.locale), pageSetupFromDocument(document), options.locale),
      reportLabels(options.locale),
      previewScale,
    );
  };

  const renderPreview = (): void => {
    if (!previewHost) return;
    previewHost.innerHTML = previewHtml();
  };

  /** p.20 step 5-7: the report is previewed as its own document, and that document is what prints. */
  const openPreview = (): void => {
    if (!options.response.grid.length) {
      notice(ui.nothingToPrint, true);
      return;
    }
    closePreview();
    display = { ...display, menuOpen: false };
    render();
    const host = document.createElement("div");
    host.innerHTML = previewHtml();
    previewHost = host.firstElementChild as HTMLElement | null;
    if (!previewHost) return;
    previewHost.addEventListener("click", onPreviewClick);
    document.body.append(previewHost);
  };

  const printPreviewSheet = (): void => {
    const frame = previewHost?.querySelector<HTMLIFrameElement>("[data-scenario-preview-frame]");
    const view = frame?.contentWindow;
    if (!view || typeof view.print !== "function") {
      notice(ui.printPassUnavailable, true);
      return;
    }
    view.focus();
    view.print();
  };

  /** p.114 "Outputs the report to an HTML file and location you specify". */
  const savePreviewHtml = (): void => {
    const frame = previewHost?.querySelector<HTMLIFrameElement>("[data-scenario-preview-frame]");
    const html = frame?.getAttribute("srcdoc") ?? "";
    if (!html) return;
    try {
      const url = URL.createObjectURL(new Blob([html], { type: "text/html" }));
      const link = document.createElement("a");
      link.href = url;
      link.download = reportFileName(currentReport());
      document.body.append(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 5000);
    } catch {
      notice(ui.printPassUnavailable, true);
    }
  };

  const copyVisibleRows = async (): Promise<void> => {
    const text = differenceReportTsv(currentReport(), reportLabels(options.locale));
    const lines = text.split("\n").length - 1;
    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(text);
      } else {
        const field = document.createElement("textarea");
        field.value = text;
        document.body.append(field);
        field.select();
        const ok = document.execCommand ? document.execCommand("copy") : false;
        field.remove();
        if (!ok) throw new Error("CLIPBOARD_UNAVAILABLE");
      }
      notice(ui.copyDone(lines));
    } catch {
      notice(ui.copyFailed, true);
    }
  };

  const runDisplayCommand = async (command: ScenarioDisplayCommand): Promise<void> => {
    switch (command) {
      case "copy":
        await copyVisibleRows();
        return;
      case "select-all":
        draft = selectAllActivities(options.response, draft);
        display = { ...display, menuOpen: false };
        render();
        return;
      case "find":
        display = { ...display, menuOpen: false, findOpen: true };
        render();
        dialog.querySelector<HTMLInputElement>("[data-scenario-find-input]")?.focus();
        return;
      case "find-next":
        if (!display.findings.length) {
          display = { ...display, menuOpen: false, findOpen: true };
          render();
          notice(ui.noMatch, true);
          return;
        }
        {
          const step = nextFinding(display.findings, display.findCursor);
          display = { ...display, menuOpen: false, findOpen: true, findCursor: step?.index ?? null };
          render();
        }
        return;
      case "print-preview":
        openPreview();
        return;
      case "expand-all":
        display = { ...display, menuOpen: false, collapsed: expandAllBands() };
        recomputeFind();
        render();
        return;
      case "collapse-all":
        display = {
          ...display,
          menuOpen: false,
          collapsed: collapseAllBands(bandKeys(currentReport())),
        };
        recomputeFind();
        render();
        return;
    }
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
      const backup = xerBackupPayload(result.data);
      if (backup) downloadXerBackupFile(backup.name, backup.content);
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
    const menuItem = target.closest<HTMLElement>("[data-scenario-display-item]");
    if (menuItem?.dataset.scenarioDisplayItem) {
      if (!menuItem.hasAttribute("disabled")) {
        void runDisplayCommand(menuItem.dataset.scenarioDisplayItem as ScenarioDisplayCommand);
      }
      return;
    }
    const bandNode = target.closest<HTMLElement>("[data-scenario-action='toggle-band']");
    if (bandNode?.dataset.scenarioBand) {
      // p.20 step 4, and the same set feeds the report: this click is the printout's layout.
      display = { ...display, collapsed: toggleBandCollapsed(display.collapsed, bandNode.dataset.scenarioBand) };
      recomputeFind();
      render();
      return;
    }
    const action = target.closest<HTMLElement>("[data-scenario-action]")?.dataset.scenarioAction;
    if (action === "display-menu") {
      display = { ...display, menuOpen: !display.menuOpen, menuAnchor: null };
      render();
      return;
    }
    if (action === "find-go") {
      const field = dialog.querySelector<HTMLInputElement>("[data-scenario-find-input]");
      display = { ...display, findOpen: true, findNeedle: field?.value ?? display.findNeedle };
      recomputeFind();
      const step = nextFinding(display.findings, null);
      display = { ...display, findCursor: step?.index ?? null };
      render();
      if (!display.findings.length && display.findNeedle.trim()) notice(ui.noMatch, true);
      return;
    }
    if (action === "find-next") {
      void runDisplayCommand("find-next");
      return;
    }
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
    if (target.matches("[data-scenario-xer-backup]")) {
      draft = setXerBackup(draft, target.checked);
      render();
      return;
    }
    if (target.name === "group-by") {
      // Re-banding changes the nodes themselves, so the collapsed set cannot survive it; p.20
      // asks the user to expand the nodes they want in the printout for *this* grouping.
      draft = setGroupBy(draft, target.value === "subject_area" ? "subject_area" : "activity");
      display = { ...display, collapsed: expandAllBands() };
      recomputeFind();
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
    closePreview();
    document.removeEventListener("click", dismissMenu);
    dialog.remove();
    options.onClosed?.();
  });

  /** p.114's controls, as they act on this code base: print, HTML output, magnify/reduce, close. */
  function onPreviewClick(event: Event): void {
    const target = (event.target as HTMLElement | null)?.closest<HTMLElement>("[data-scenario-preview-action]");
    const action = target?.dataset.scenarioPreviewAction;
    if (!action) return;
    if (action === "print") printPreviewSheet();
    else if (action === "save") savePreviewHtml();
    else if (action === "zoom-in") {
      previewScale = stepZoom(previewScale, "in");
      renderPreview();
    } else if (action === "zoom-out") {
      previewScale = stepZoom(previewScale, "out");
      renderPreview();
    } else if (action === "close") closePreview();
  }

  // p.20 step 5: "Right click anywhere inside the grid and choose Print Preview from the context
  // menu." The menu is the same one the Display button opens, so the two paths cannot drift.
  dialog.addEventListener("contextmenu", (event) => {
    const grid = (event.target as HTMLElement | null)?.closest<HTMLElement>(".cp-scenario-grid");
    if (!grid) return;
    event.preventDefault();
    const box = dialog.getBoundingClientRect();
    display = {
      ...display,
      menuOpen: true,
      menuAnchor: { x: event.clientX - box.left, y: event.clientY - box.top },
    };
    render();
  });

  dialog.addEventListener("keydown", (event) => {
    const key = event.key;
    const target = event.target as HTMLElement | null;
    if (key === "Escape" && display.menuOpen) {
      display = { ...display, menuOpen: false };
      render();
      return;
    }
    if ((key === "Enter" || key === " ") && target?.dataset.scenarioBandNode) {
      event.preventDefault();
      display = { ...display, collapsed: toggleBandCollapsed(display.collapsed, target.dataset.scenarioBandNode) };
      recomputeFind();
      render();
      return;
    }
    if (key === "Enter" && target?.matches("[data-scenario-find-input]")) {
      event.preventDefault();
      const field = target as HTMLInputElement;
      display = { ...display, findOpen: true, findNeedle: field.value };
      recomputeFind();
      display = { ...display, findCursor: nextFinding(display.findings, null)?.index ?? null };
      render();
      if (!display.findings.length && display.findNeedle.trim()) notice(ui.noMatch, true);
    }
  });

  // Typing in the find box searches as it goes; the count line is the answer, so a stale match
  // list can never be stepped through with Find Next.
  dialog.addEventListener("input", (event) => {
    const field = event.target as HTMLInputElement | null;
    if (!field?.matches("[data-scenario-find-input]")) return;
    display = { ...display, findOpen: true, findNeedle: field.value };
    recomputeFind();
    display = { ...display, findCursor: nextFinding(display.findings, null)?.index ?? null };
    render();
    dialog.querySelector<HTMLElement>("[data-scenario-find-input]")?.focus();
  });

  // A click anywhere else dismisses the menu, the way the reference menu does when it is open.
  const dismissMenu = (event: MouseEvent): void => {
    if (!display.menuOpen) return;
    const node = event.target as HTMLElement | null;
    if (node?.closest("[data-scenario-display-menu]") || node?.closest('[data-scenario-action="display-menu"]')) return;
    if (!dialog.contains(node)) return;
    display = { ...display, menuOpen: false };
    render();
  };
  document.addEventListener("click", dismissMenu);

  render();
  if (typeof dialog.showModal === "function") dialog.showModal();
  else dialog.setAttribute("open", "");
}
