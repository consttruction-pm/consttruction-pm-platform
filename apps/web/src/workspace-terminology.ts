/**
 * Industry terminology on the painted surfaces.
 *
 * ch. 12 printed p. 9 (Administration Guide G57530-01, "Set the Industry Type") prints one table with
 * three columns - Industry Type, "Industry Terminology Examples", "Default startup window in P6
 * Professional" - and the engineering guide repeats both the procedure and that table at ch. 14 printed
 * p. 91 ("Industry tab - Admin Preferences dialog box"). The middle column is the whole terminology
 * mandate: two industries read "Budgeted Units Budgeted Cost Original Duration", two read "Planned
 * Units Planned Cost Planned Duration". Before this module CUBI stored the choice and printed a neutral
 * caption instead, so the row's own open reason was that "the defaults the row ties to the choice do
 * not move with it".
 *
 * The module is the single home for that vocabulary. `INDUSTRY_TERMINOLOGY_LABELS` is the server's
 * `INDUSTRY_TERMINOLOGY_LABELS` (`src/construction_pm/administration_persistence.py`) read back through
 * the preferences DTO, so a page never re-derives the rule from a string, and
 * `industryColumnText` changes only the captions the printed page spells - a title the operator retyped
 * in the Columns dialog stays exactly as that operator wrote it (D-615).
 */

import type { WorkspaceMenuKey } from "./workspace-model.js";

export type IndustryTerminology = "budgeted" | "planned";
export type IndustryStartupWindow = "activities" | "projects";

/** The four captions ch. 12 printed p. 9 spells, plus the shared first word of a units-or-cost column. */
export type IndustryLabelKey = "units" | "cost" | "duration" | "budget";

export type IndustryLabel = { en: string; fa: string };

/**
 * The printed column's own spellings, per terminology.
 *
 * "Original Duration" is what p. 9 prints for the budgeted industries and "Planned Duration" for the
 * planned ones; the Persian wording is the one this tree already ships for each reading (one budget at
 * `workspace-assignments.ts`, the duration pair at `workspace-administration.ts`'s own industry notice)
 * so switching the industry changes the terminology and not the translation register.
 */
export const INDUSTRY_TERMINOLOGY_LABELS: Record<
  IndustryTerminology,
  Record<IndustryLabelKey, IndustryLabel>
> = {
  budgeted: {
    units: { en: "Budgeted Units", fa: "واحد بودجه" },
    cost: { en: "Budgeted Cost", fa: "هزینهٔ بودجه‌ای" },
    duration: { en: "Original Duration", fa: "مدت اصلی" },
    budget: { en: "Budgeted", fa: "بودجه‌ای" },
  },
  planned: {
    units: { en: "Planned Units", fa: "واحدهای برنامه‌ای" },
    cost: { en: "Planned Cost", fa: "هزینه برنامه‌ای" },
    duration: { en: "Planned Duration", fa: "مدت برنامه‌ریزی‌شده" },
    budget: { en: "Planned", fa: "برنامه‌ای" },
  },
};

/**
 * Every caption this tree prints for one of the four printed spellings.
 *
 * Keys are English because that is what the column model and the hand-written `say`/`t` calls carry;
 * the locale catalog then translates the result like any other label. The neutral "Budgeted or
 * Planned" pair is included because it is what the pages printed before this module existed, and two
 * of them stand for a column that shows units in one view and cost in another, so they map to the
 * shared first word rather than guessing which of the two the reader means.
 */
const CANONICAL_INDUSTRY_CAPTIONS: Record<string, IndustryLabelKey> = {
  "Budgeted Units": "units",
  "Planned Units": "units",
  "Budgeted or Planned Units": "units",
  "Budgeted Cost": "cost",
  "Planned Cost": "cost",
  "Budgeted or Planned Cost": "cost",
  "Original Duration": "duration",
  "Planned Duration": "duration",
  "Budgeted or Planned Duration": "duration",
  "Budgeted or Planned": "budget",
};

export function industryLabelKeyOf(caption: string): IndustryLabelKey | null {
  return CANONICAL_INDUSTRY_CAPTIONS[caption] ?? null;
}

export function industryLabel(
  terminology: IndustryTerminology | null,
  key: IndustryLabelKey,
): IndustryLabel | null {
  if (!terminology) return null;
  return INDUSTRY_TERMINOLOGY_LABELS[terminology][key] ?? null;
}

/**
 * The English caption a page should print for `english` under `terminology`.
 *
 * A caption the printed page never spells comes back untouched, which is what keeps an operator's
 * retyped column title and every unrelated label out of this sweep.
 */
export function industryColumnLabel(
  terminology: IndustryTerminology | null,
  english: string,
): string {
  const key = industryLabelKeyOf(english);
  return key ? industryLabel(terminology, key)?.en ?? english : english;
}

/** The pair a hand-written `say(en, fa)` site needs, so both languages move together. */
export function industryColumnText(
  terminology: IndustryTerminology | null,
  english: string,
  persian: string,
): IndustryLabel {
  const key = industryLabelKeyOf(english);
  const label = key ? industryLabel(terminology, key) : null;
  return label ?? { en: english, fa: persian };
}

export type IndustryTerminologySnapshot = {
  projectId: string;
  terminology: IndustryTerminology | null;
  startupWindow: IndustryStartupWindow | null;
  /**
   * The English spellings the server derived from the same printed column.
   *
   * The client table below is a fallback and the Persian half of the pair, not a second authority:
   * when the read carries "Budgeted Units" the page prints exactly that, so a wording change lands in
   * one place (`INDUSTRY_TERMINOLOGY_LABELS` in `administration_persistence.py`).
   */
  labels: Partial<Record<IndustryLabelKey, string>> | null;
};

function serverLabelsOf(raw: unknown): Partial<Record<IndustryLabelKey, string>> | null {
  if (typeof raw !== "object" || raw === null) return null;
  const source = raw as Record<string, unknown>;
  const out: Partial<Record<IndustryLabelKey, string>> = {};
  for (const key of ["units", "cost", "duration"] as const) {
    const value = source[key];
    if (typeof value === "string" && value.trim()) out[key] = value.trim();
  }
  return Object.keys(out).length > 0 ? out : null;
}

/**
 * Read the pair out of one preferences DTO.
 *
 * Absence is the unset industry, not a failed read: a runtime without migration step 42 carries no
 * `industry_type` column, and ch. 12 printed p. 9 prints no starting industry, so both derived values
 * are null and every caption stays as the page wrote it.
 */
export function industrySnapshotFromPreferences(
  projectId: string,
  data: Record<string, unknown> | null | undefined,
): IndustryTerminologySnapshot | null {
  if (!data) return null;
  const terminology = data.industryTerminology;
  const startupWindow = data.industryStartupWindow;
  return {
    projectId,
    terminology: terminology === "budgeted" || terminology === "planned" ? terminology : null,
    startupWindow:
      startupWindow === "activities" || startupWindow === "projects" ? startupWindow : null,
    labels: serverLabelsOf(data.industryLabels),
  };
}

let snapshot: IndustryTerminologySnapshot | null = null;

export function setIndustryTerminologySnapshot(
  next: IndustryTerminologySnapshot | null,
): void {
  snapshot = next;
}

export function clearIndustryTerminologySnapshot(): void {
  snapshot = null;
}

export function readIndustryTerminologySnapshot(
  projectId?: string,
): IndustryTerminologySnapshot | null {
  if (!snapshot) return null;
  if (projectId !== undefined && snapshot.projectId !== projectId) return null;
  return snapshot;
}

export function activeIndustryTerminology(projectId?: string): IndustryTerminology | null {
  return readIndustryTerminologySnapshot(projectId)?.terminology ?? null;
}

/** The caption pair a paint site prints, resolved against the snapshot the shell read. */
export function activeIndustryText(
  english: string,
  persian: string,
  projectId?: string,
): IndustryLabel {
  const current = readIndustryTerminologySnapshot(projectId);
  const key = current ? industryLabelKeyOf(english) : null;
  if (!current || !key) return { en: english, fa: persian };
  const pair = industryLabel(current.terminology, key);
  if (!pair) return { en: english, fa: persian };
  // Where the read spells the caption, that spelling is printed as-is; the Persian half always comes
  // from the same terminology row of this table, because the printed page gives no other wording for
  // it. The shared "Budgeted or Planned" pair has no server spelling at all - p. 9 prints no such
  // caption - so it falls back to this table's first word of the pair.
  return { en: current.labels?.[key] ?? pair.en, fa: pair.fa };
}

/** English only, for the sites that hand a label into the locale catalog themselves. */
export function activeIndustryLabel(english: string, projectId?: string): string {
  const current = readIndustryTerminologySnapshot(projectId);
  const key = current ? industryLabelKeyOf(english) : null;
  if (!current || !key) return english;
  return current.labels?.[key] ?? industryLabel(current.terminology, key)?.en ?? english;
}

/**
 * The window ch. 12 printed p. 9 names for the stored industry, in this shell's menu keys.
 *
 * "Activities window" is the activity table (`schedule`) and "Projects window" is the project table
 * (`project`). An unset industry names no window, so the caller keeps its own default rather than
 * this module inventing one (D-612).
 */
export function industryStartupMenu(
  override?: IndustryTerminologySnapshot | null,
): WorkspaceMenuKey | null {
  const named = (override ?? readIndustryTerminologySnapshot())?.startupWindow;
  if (named === "activities") return "schedule";
  if (named === "projects") return "project";
  return null;
}
