/**
 * The sentence a merge plan gives for a row it will not apply.
 *
 * The service computes one for every such row and ships it in `not_applied_reason`, and the client
 * already parsed it into the model. What was missing was the reader: both surfaces printed the
 * marker "(not applied)" and threw the sentence away, so an operator learned that a record needs
 * hand work without ever being told which kinds of record, or by whom. This module is the single
 * place that turns a server reason into interface text.
 *
 * Two rules keep it honest. A reason this table names is read in the interface language, because
 * the service writes English and the screen may be Persian. A reason it does not name is printed
 * exactly as the service wrote it: an unfamiliar sentence on screen is information, while a dropped
 * one is silence, and silence is the bug this file exists to close.
 *
 * The same clause has a second half. The sheet's sentence names kinds of element; the plan names
 * the records it refused, in `manual_deletion_required`. `manualDeletionRecordLabels` is the one
 * place a record of that list becomes interface text, so no surface invents its own wording for the
 * same fact and the Persian screen and the printed report name a record identically.
 */

import type { ScenarioManualDeletionRecord } from "./scenario-api.js";
import { translateWorkspaceUiText } from "./workspace-localization.js";

function t(locale: string, en: string, persian: string): string {
  return translateWorkspaceUiText(locale, en, persian);
}

type ServerReason = {
  /** A phrase stable enough to identify the constant the service put in the row. */
  marker: string;
  en: string;
  fa: string;
};

/**
 * The three reasons the service builds from a Help sentence rather than from its own state. The
 * English text keeps the sheet's list of element kinds, which is the part an operator has to act
 * on; the Persian text says the same thing in the interface language.
 */
const SERVER_REASONS: readonly ServerReason[] = Object.freeze([
  Object.freeze({
    marker: "deleted from the source by hand",
    en: "Merging does not necessarily remove what was deleted from the reflection: Activities, "
      + "Resource Assignments, WBS elements, Work Products and Documents, Project Expenses and "
      + "Project Issues have to be deleted from the source project by hand.",
    fa: "ادغام لزوماً آنچه را در بازتاب حذف شده از بین نمی‌برد؛ فعالیت‌ها، تخصیص منابع، عناصر WBS، "
      + "محصولات و اسناد کاری، هزینه‌های پروژه و مسائل پروژه باید دستی از پروژهٔ مبدأ حذف شوند.",
  }),
  Object.freeze({
    marker: "not resolved automatically by a merge",
    en: "A Duplicate Record is not resolved automatically by a merge, so the collision stays in the "
      + "source until it is decided by hand.",
    fa: "ضبط تکراری به‌صورت خودکار با ادغام تعیین تکلیف نمی‌شود، بنابراین این تداخل تا تصمیم دستی در "
      + "پروژهٔ مبدأ باقی می‌ماند.",
  }),
  Object.freeze({
    marker: "displayed but not merged",
    en: "The Merge column marks activity rows only, so this project, WBS or milestone change is "
      + "displayed but not merged.",
    fa: "ستون Merge فقط ردیف‌های فعالیت را علامت می‌زند، بنابراین تغییر پروژه، WBS یا نقطهٔ عطف تنها "
      + "نمایش داده می‌شود و ادغام نمی‌شود.",
  }),
]);

/**
 * Interface text for one row's `not_applied_reason`. Empty stays empty: a row the merge will apply
 * has no reason, and rendering an empty string would put a stray separator on the paper.
 */
export function notAppliedReasonText(locale: string, reason: string): string {
  const text = typeof reason === "string" ? reason.trim() : "";
  if (!text) return "";
  for (const entry of SERVER_REASONS) {
    if (text.includes(entry.marker)) return t(locale, entry.en, entry.fa);
  }
  return text;
}

/**
 * Whether a reason is the sheet's manual-deletion instruction. The dialog prints one notice for it
 * under the grid, so a plan that removes several records tells the operator once, in the interface
 * language, which kinds are left behind.
 */
export function isManualDeletionReason(reason: string): boolean {
  return typeof reason === "string" && reason.includes("deleted from the source by hand");
}

/**
 * The notice itself, for a surface that has the fact but not the row: the manual-deletion sentence
 * is the same sentence whether it arrives in a row or is read out under the grid.
 */
export function manualDeletionNotice(locale: string): string {
  const entry = SERVER_REASONS[0];
  return t(locale, entry.en, entry.fa);
}

/**
 * The kinds this engine can leave behind, in the words the interface uses for them.
 *
 * The sheet names six kinds; the difference model reads four tables, so only these four can
 * arrive in a record list. A domain outside this table is not silenced: its own name is printed,
 * which is the same rule this module applies to an unfamiliar sentence.
 */
const MANUAL_DELETION_KINDS: Readonly<Record<string, Readonly<{ en: string; fa: string }>>> = Object.freeze({
  activities: Object.freeze({ en: "Activities", fa: "فعالیت‌ها" }),
  wbs: Object.freeze({ en: "WBS element", fa: "عنصر WBS" }),
  wbs_milestones: Object.freeze({ en: "WBS milestone", fa: "نقطهٔ عطف WBS" }),
  project: Object.freeze({ en: "Project", fa: "پروژه" }),
});

/**
 * One record of the plan's manual-deletion list, written the way an operator looks it up: the
 * kind, the name the difference carries, and the id to search the source project by.
 */
export function manualDeletionRecordLabel(locale: string, record: ScenarioManualDeletionRecord): string {
  const known = MANUAL_DELETION_KINDS[record.domain];
  const kind = known ? t(locale, known.en, known.fa) : record.domain;
  const name = String(record.title ?? "").trim();
  const entity = String(record.entity_id ?? "").trim();
  const activity = String(record.activity_id ?? "").trim();
  const ref = activity && activity !== entity ? activity : entity;
  const shown = name && ref && name !== ref ? `${name} (${ref})` : name || ref;
  return shown ? `${kind} — ${shown}` : kind;
}

/**
 * The identity of one refused record: the same in every language, so a surface that counts the work
 * and a surface that prints it cannot disagree about how many records there are.
 */
export function manualDeletionRecordKey(record: ScenarioManualDeletionRecord): string {
  const entity = String(record.entity_id ?? "").trim();
  const activity = String(record.activity_id ?? "").trim();
  return `${record.domain}|${entity}|${activity && activity !== entity ? activity : ""}`;
}

/**
 * The whole list, in the plan's own order, with duplicates of one record folded into one line.
 * The plan can refuse the same entity under two bands; naming it twice is not more information.
 */
export function manualDeletionRecordLabels(
  locale: string,
  records: readonly ScenarioManualDeletionRecord[],
): readonly string[] {
  const seen = new Set<string>();
  const labels: string[] = [];
  for (const record of records) {
    const key = manualDeletionRecordKey(record);
    if (seen.has(key)) continue;
    seen.add(key);
    labels.push(manualDeletionRecordLabel(locale, record));
  }
  return labels;
}

/**
 * The line that introduces the list. It counts the records, because the number is what tells the
 * operator whether the grid they can see is the whole of the work: a collapsed band hides rows,
 * and this line is the one thing under the grid that no band can hide.
 */
export function manualDeletionHeading(locale: string, count: number): string {
  return count === 1
    ? t(
        locale,
        "The merge leaves this record in the source project; delete it by hand:",
        "ادغام این رکورد را در پروژهٔ مبدأ باقی می‌گذارد؛ آن را دستی حذف کنید:",
      )
    : t(
        locale,
        `The merge leaves these ${count} records in the source project; delete them by hand:`,
        `ادغام ${count} رکورد را در پروژهٔ مبدأ باقی می‌گذارد؛ آن‌ها را دستی حذف کنید:`,
      );
}
