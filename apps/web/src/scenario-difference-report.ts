/**
 * SC-11 — the reflection difference report the *Display* menu prints, plus the band
 * model the on-screen grid and that report share.
 *
 * Help G57535-02, printed p.20 of 61 ("Printing a reflection difference report") and
 * p.113 of 187 ("Display: Reflection Differences: Displays a menu that permits you to
 * perform the following operations: copy, select all, find, find next, print preview,
 * expand all, and collapse all"). Step 4 of p.20 is the rule that gives this module its
 * shape: "Expand or collapse the nodes as you would like the information to be displayed
 * in the printout." Collapse is therefore state carried by the *band*, not a CSS class,
 * and the report renderer omits a collapsed band's detail rows instead of printing them
 * hidden. The paper carries what the user chose to see.
 *
 * The banding primitives (`groupRows`, `carriesCheckBox`) live here and
 * scenario-merge-dialog.ts re-exports them, so a band cannot be built one way on screen
 * and another way on paper: the grid body and the report both come from `buildDifferenceReport`.
 *
 * The page contract is not re-invented. `pageSetupCss` from workspace-page-setup.ts owns
 * `@page { size … ; margin … }` — the only page rule a browser honours — and p.20 step 6
 * points at exactly that (paper size and orientation). The report is rendered as a
 * standalone document precisely so that rule applies to the printed sheet rather than to
 * the dialog behind it.
 *
 * DOCUMENTED DIVERGENCE (p.114, "Print Preview dialog box"): the reference surface also
 * has first/previous/next/last *page* buttons. CUBI has no page breaker of its own — the
 * browser paginates at print time — so a paging control here would move nothing. The
 * preview therefore offers the controls that do have an effect on this code base (print,
 * output to an HTML file, zoom, close) and the continuous sheet they act on. The gap is
 * recorded in docs/audit/fix-log-scenario.md rather than papered over with dead buttons.
 */
import type { ScenarioManualDeletionRecord, ScenarioMergeGridRow, ScenarioMergeResponse } from "./scenario-api.js";
import {
  DEFAULT_PAGE_SETUP,
  PAGE_SETUP_PERCENT_LIMITS,
  PAGE_SETUP_PRINT_TARGETS,
  PAGE_SETUP_STYLE_MARKER,
  pageSetupCss,
  REPORT_PRINT_TARGET,
  type PageSetup,
} from "./workspace-page-setup.js";
import { getWorkspaceLocaleDirection, translateWorkspaceUiText } from "./workspace-localization.js";
import {
  manualDeletionHeading,
  manualDeletionRecordKey,
  manualDeletionRecordLabels,
  notAppliedReasonText,
} from "./scenario-reasons.js";
import type { WorkspaceLocale } from "./workspace-model.js";
import type { ScenarioMergeDraft, ScenarioMergeGroupBy } from "./scenario-merge-dialog.js";

export const DIFFERENCE_REPORT_CONTRACT = "cubi-scenario-difference-report.v1";

function t(locale: string, en: string, persian: string): string {
  return translateWorkspaceUiText(locale as WorkspaceLocale, en, persian);
}

function esc(value: string): string {
  return String(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

/**
 * One band of the difference grid: everything grouped under an Activity ID (p.113, corpus 33851-33852:
 * "The Activity ID appears as a band") or under a subject area (p.113, corpus 33849: "Shows all changes
 * made to the project by table"). Keyed by the same rule the dialog has always used so the two views of
 * the same merge cannot disagree.
 */
export type GridGroup = {
  key: string;
  title: string;
  activityId: string;
  selectable: boolean;
  rows: readonly ScenarioMergeGridRow[];
};

export function groupRows(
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
 * Whether this row is the one that carries the band's Merge check box. The Merge column
 * marks an activity, not a field, so exactly one row per activity takes the box, and a row
 * the plan cannot write (a Duplicate Record, or a project/WBS band the Merge column refuses)
 * never takes it.
 */
export function carriesCheckBox(
  row: ScenarioMergeGridRow,
  boxed: ReadonlySet<string>,
): boolean {
  return row.merge_selectable && Boolean(row.activity_id) && !boxed.has(row.activity_id);
}

/** The band keys whose node is collapsed. Empty set means every node is expanded. */
export type CollapsedBands = ReadonlySet<string>;
export const EXPANDED_BANDS: CollapsedBands = new Set<string>();

export function toggleBandCollapsed(collapsed: CollapsedBands, key: string): CollapsedBands {
  const next = new Set(collapsed);
  if (next.has(key)) next.delete(key);
  else next.add(key);
  return next;
}

/** p.113 "collapse all": every band node in the current grouping. */
export function collapseAllBands(keys: Iterable<string>): CollapsedBands {
  return new Set(keys);
}

/** p.113 "expand all". */
export function expandAllBands(): CollapsedBands {
  return EXPANDED_BANDS;
}

export function isBandCollapsed(collapsed: CollapsedBands, key: string): boolean {
  return collapsed.has(key);
}

export type ReportRow = {
  /** Position in the flattened report, which is what Find and Find Next step over. */
  rowId: number;
  bandKey: string;
  bandTitle: string;
  activityId: string;
  status: string;
  field: string;
  label: string;
  before: string;
  after: string;
  /** This row is the one that carries the band's Merge check box. */
  carriesBox: boolean;
  /** The activity's Merge box is marked, so the merge will write these values. */
  mergeMarked: boolean;
  /** p.112-113: the row is listed but the plan will not apply it. */
  notApplied: boolean;
  notAppliedReason: string;
  /** False under a collapsed node — and therefore absent from the printout and the copy. */
  visible: boolean;
};

export type ReportBand = {
  key: string;
  title: string;
  collapsed: boolean;
  rows: readonly ReportRow[];
  differenceCount: number;
  /** Distinct mergeable activities in the band whose box is marked. */
  markedCount: number;
  notAppliedCount: number;
};

export type DifferenceReport = {
  contract: typeof DIFFERENCE_REPORT_CONTRACT;
  capturedAt: string;
  runId: string;
  mergeId: string;
  groupBy: ScenarioMergeGroupBy;
  reflectionProjectId: string;
  sourceProjectId: string;
  schedulingFieldsApplied: readonly string[];
  /** The records the merge leaves in the source, in the plan's own order. Bands can be collapsed;
   *  this list cannot, which is what makes it the complete statement of the hand work. */
  manualDeletions: readonly ScenarioManualDeletionRecord[];
  bands: readonly ReportBand[];
  /** Every row in document order, collapsed bands included, so a count never lies. */
  rows: readonly ReportRow[];
  counts: {
    differences: number;
    bands: number;
    visibleDifferences: number;
    markedActivities: number;
    notApplied: number;
    manualDeletions: number;
    byStatus: Readonly<Record<string, number>>;
  };
};

/**
 * The report model: the grid the dialog shows, banded by the Group Changes By choice,
 * with the node state from p.20 step 4 applied. Nothing here knows about HTML or the
 * clipboard, which is what lets the same model drive both.
 */
export function buildDifferenceReport(
  response: ScenarioMergeResponse,
  draft: ScenarioMergeDraft,
  collapsed: CollapsedBands = EXPANDED_BANDS,
  capturedAt: string = new Date().toISOString(),
): DifferenceReport {
  const rows: ReportRow[] = [];
  const bands: ReportBand[] = [];
  for (const group of groupRows(response, draft.group_by)) {
    const collapsedBand = collapsed.has(group.key);
    const boxed = new Set<string>();
    const markedActivities = new Set<string>();
    const bandRows: ReportRow[] = [];
    for (const row of group.rows) {
      const carriesBox = carriesCheckBox(row, boxed);
      if (carriesBox) boxed.add(row.activity_id);
      const mergeMarked = Boolean(row.activity_id) && draft.marked[row.activity_id] === true;
      if (row.merge_selectable && row.activity_id && mergeMarked) markedActivities.add(row.activity_id);
      bandRows.push({
        rowId: 0,
        bandKey: group.key,
        bandTitle: group.title,
        activityId: row.activity_id,
        status: row.status,
        field: row.field,
        label: row.label,
        before: row.value_before_merging,
        after: row.value_after_merging,
        carriesBox,
        mergeMarked,
        notApplied: !row.will_apply,
        notAppliedReason: row.not_applied_reason,
        visible: !collapsedBand,
      });
    }
    for (const bandRow of bandRows) {
      bandRow.rowId = rows.length;
      rows.push(bandRow);
    }
    bands.push({
      key: group.key,
      title: group.title,
      collapsed: collapsedBand,
      rows: Object.freeze(bandRows),
      differenceCount: bandRows.length,
      markedCount: markedActivities.size,
      notAppliedCount: bandRows.filter((row) => row.notApplied).length,
    });
  }
  const byStatus: Record<string, number> = {};
  for (const row of rows) byStatus[row.status] = (byStatus[row.status] ?? 0) + 1;
  return Object.freeze({
    contract: DIFFERENCE_REPORT_CONTRACT,
    capturedAt,
    runId: response.run_id,
    mergeId: response.merge_id,
    groupBy: draft.group_by,
    reflectionProjectId: response.reflection.project_id,
    sourceProjectId: response.source.project_id,
    schedulingFieldsApplied: response.scheduling_fields_applied,
    manualDeletions: Object.freeze([...response.manual_deletion_required]),
    bands: Object.freeze(bands),
    rows: Object.freeze(rows),
    counts: Object.freeze({
      differences: rows.length,
      bands: bands.length,
      visibleDifferences: rows.filter((row) => row.visible).length,
      markedActivities: new Set(
        rows.filter((row) => row.mergeMarked && row.carriesBox).map((row) => row.activityId),
      ).size,
      notApplied: rows.filter((row) => row.notApplied).length,
      manualDeletions: new Set(response.manual_deletion_required.map(manualDeletionRecordKey)).size,
      byStatus: Object.freeze(byStatus),
    }),
  });
}

export function visibleRows(report: DifferenceReport): readonly ReportRow[] {
  return report.rows.filter((row) => row.visible);
}

export function bandKeys(report: DifferenceReport): readonly string[] {
  return report.bands.map((band) => band.key);
}

/** A grid cell pasted into another application must not carry a cell break. */
function cellText(value: string): string {
  return String(value).replace(/[\t\r\n]+/g, " ").trim();
}

/**
 * p.113 "copy": the tab-delimited text the grid puts on the clipboard. The leading Group
 * column is here because the grid is banded: a pasted difference with no band says nothing
 * about which activity it belongs to, and in subject-area grouping an Activity ID repeats
 * across bands (p.113 "Activity IDs will appear several times under the appropriate subject
 * area band"). Collapsed nodes are absent for the same reason they are absent from the
 * printout — the clipboard and the paper agree with the screen.
 */
export function differenceReportTsv(report: DifferenceReport, ui: ReportUi): string {
  const header = [
    ui.groupColumn,
    ui.statusColumn,
    ui.fieldColumn,
    ui.valueBefore,
    ui.valueAfter,
    ui.mergeColumn,
  ].join("\t");
  const lines = report.rows
    .filter((row) => row.visible)
    .map((row) =>
      [
        cellText(row.bandTitle),
        cellText(row.notApplied
          ? `${row.status} (${ui.notAppliedLabel}${ui.reasonText(row.notAppliedReason) ? `: ${ui.reasonText(row.notAppliedReason)}` : ""})`
          : row.status),
        cellText(row.label || row.field),
        cellText(row.before),
        cellText(row.after),
        row.mergeMarked ? ui.mergeMark : "",
      ].join("\t"),
    );
  return [header, ...lines].join("\n");
}

export type ReportFinding = {
  rowId: number;
  bandKey: string;
  bandTitle: string;
  column: "group" | "status" | "field" | "before" | "after";
  text: string;
};

const FIND_COLUMNS: readonly ReportFinding["column"][] = ["group", "status", "field", "before", "after"];

function findingText(row: ReportRow, column: ReportFinding["column"]): string {
  if (column === "group") return row.bandTitle;
  if (column === "status") return row.status;
  if (column === "field") return row.label || row.field;
  if (column === "before") return row.before;
  return row.after;
}

/**
 * p.113 "find": every visible cell that contains the needle, in document order,
 * case-insensitively. Blank input is not a search — it would match every cell.
 */
export function findInReport(report: DifferenceReport, needle: string): readonly ReportFinding[] {
  const term = needle.trim().toLowerCase();
  if (!term) return [];
  const findings: ReportFinding[] = [];
  for (const row of report.rows) {
    if (!row.visible) continue;
    for (const column of FIND_COLUMNS) {
      const text = findingText(row, column);
      if (text.toLowerCase().includes(term)) {
        findings.push({ rowId: row.rowId, bandKey: row.bandKey, bandTitle: row.bandTitle, column, text });
      }
    }
  }
  return findings;
}

/**
 * p.113 "find next": advance one match, wrapping at the end so the control keeps working
 * after the last hit. `null` cursor is the first press after a search.
 */
export function nextFinding(
  findings: readonly ReportFinding[],
  cursor: number | null,
): { index: number; finding: ReportFinding } | null {
  if (!findings.length) return null;
  const index = cursor === null ? 0 : (cursor + 1) % findings.length;
  return { index, finding: findings[index] };
}

export function previousFinding(
  findings: readonly ReportFinding[],
  cursor: number | null,
): { index: number; finding: ReportFinding } | null {
  if (!findings.length) return null;
  const index = cursor === null ? findings.length - 1 : (cursor - 1 + findings.length) % findings.length;
  return { index, finding: findings[index] };
}

export type ReportUi = {
  reportTitle: string;
  sourceLabel: string;
  reflectionLabel: string;
  groupByLabel: string;
  groupByActivity: string;
  groupBySubjectArea: string;
  groupColumn: string;
  statusColumn: string;
  fieldColumn: string;
  valueBefore: string;
  valueAfter: string;
  mergeColumn: string;
  mergeMark: string;
  capturedLabel: string;
  runLabel: string;
  notAppliedLabel: string;
  /** The service's sentence for a row it will not apply, read in the interface language. */
  reasonText: (reason: string) => string;
  /** The line above the printed work order; it counts the plan's list, which no band can hide. */
  manualDeletionHeading: (count: number) => string;
  /** Each record the merge leaves in the source, named the way the operator has to look it up. */
  manualDeletionRecords: (records: readonly ScenarioManualDeletionRecord[]) => readonly string[];
  /** p.112-113: the scheduling fields the merge may still move, though they are not listed. */
  schedulingNote: string;
  emptyReport: string;
  printButton: string;
  saveHtmlButton: string;
  zoomInButton: string;
  zoomOutButton: string;
  closeButton: string;
  previewTitle: string;
  /** The named gap from p.114, said on the surface it applies to rather than hidden in code. */
  previewNote: string;
  groupValue: (groupBy: ScenarioMergeGroupBy) => string;
  /** Header line: what the report contains, whether or not every node is open. */
  differencesPhrase: (differences: number, bands: number) => string;
  markedPhrase: (marked: number) => string;
  notAppliedPhrase: (count: number) => string;
  /** The node line of a collapsed band, which is all the printout shows for it. */
  collapsedPhrase: (differences: number, marked: number) => string;
};

export function reportLabels(locale: string): ReportUi {
  const differenceWord = (count: number): string =>
    count === 1 ? t(locale, "difference", "تفاوت") : t(locale, "differences", "تفاوت");
  return {
    reportTitle: t(locale, "Reflection Difference Report", "گزارش تفاوت‌های بازتاب"),
    sourceLabel: t(locale, "Source project", "پروژهٔ مبدأ"),
    reflectionLabel: t(locale, "Reflection", "بازتاب"),
    groupByLabel: t(locale, "Group changes by", "گروه‌بندی تغییرات بر اساس"),
    groupByActivity: t(locale, "Activity", "فعالیت"),
    groupBySubjectArea: t(locale, "Subject Area", "حوزهٔ موضوعی"),
    groupColumn: t(locale, "Group", "گروه"),
    statusColumn: t(locale, "Status", "وضعیت"),
    fieldColumn: t(locale, "Field", "فیلد"),
    valueBefore: t(locale, "Value before merging", "مقدار پیش از ادغام"),
    valueAfter: t(locale, "Value after merging", "مقدار پس از ادغام"),
    mergeColumn: t(locale, "Merge", "ادغام"),
    mergeMark: "X",
    capturedLabel: t(locale, "Report generated", "زمان تولید گزارش"),
    runLabel: t(locale, "Preview run", "اجرای پیش‌نمایش"),
    notAppliedLabel: t(locale, "not applied", "اعمال نشد"),
    reasonText: (reason) => notAppliedReasonText(locale, reason),
    manualDeletionHeading: (count) => manualDeletionHeading(locale, count),
    manualDeletionRecords: (records) => manualDeletionRecordLabels(locale, records),
    schedulingNote: t(
      locale,
      "Scheduling date fields are not listed here but may be updated when the changes are merged.",
      "فیلدهای تاریخِ زمان‌بندی اینجا فهرست نمی‌شوند اما ممکن است هنگام ادغام به‌روزرسانی شوند.",
    ),
    emptyReport: t(
      locale,
      "No differences are listed in the current view.",
      "هیچ تفاوتی در نمای کنونی فهرست نشده است.",
    ),
    printButton: t(locale, "Print", "چاپ"),
    saveHtmlButton: t(locale, "Save as HTML", "ذخیره به‌صورت HTML"),
    zoomInButton: t(locale, "Zoom in", "بزرگ‌نمایی"),
    zoomOutButton: t(locale, "Zoom out", "کوچک‌نمایی"),
    closeButton: t(locale, "Close", "بستن"),
    previewTitle: t(locale, "Print Preview", "پیش‌نمایش چاپ"),
    previewNote: t(
      locale,
      "The sheet below is continuous: the browser breaks it into pages in its own print dialog, and the paper is the one Page Setup sets. The reference dialog's page-by-page buttons belong to a pager this application does not have, so they are not offered here.",
      "برگهٔ زیر پیوسته است: مرورگر آن را در پنجرهٔ چاپ خود صفحه‌بندی می‌کند و کاغذ همان است که Page Setup تعیین می‌کند. دکمه‌های صفحه‌به‌صفحهٔ مرجع مربوط به صفحه‌شکنی است که این برنامه ندارد، بنابراین اینجا ارائه نمی‌شوند.",
    ),
    groupValue: (groupBy) =>
      groupBy === "subject_area" ? t(locale, "Subject Area", "حوزهٔ موضوعی") : t(locale, "Activity", "فعالیت"),
    differencesPhrase: (differences, bands) =>
      t(
        locale,
        `${differences} ${differenceWord(differences)} across ${bands} ${bands === 1 ? "band" : "bands"}`,
        `${differences} ${differenceWord(differences)} در ${bands} گروه`,
      ),
    markedPhrase: (marked) =>
      t(locale, `${marked} marked for merge`, `${marked} برای ادغام علامت خورده است`),
    notAppliedPhrase: (count) =>
      t(locale, `${count} not applied`, `${count} اعمال نمی‌شود`),
    collapsedPhrase: (differences, marked) =>
      t(
        locale,
        `Collapsed node: ${differences} ${differenceWord(differences)} (${marked} marked for merge) are not printed.`,
        `گره بسته: ${differences} تفاوت (${marked} علامت‌خورده برای ادغام) چاپ نمی‌شود.`,
      ),
  };
}

/**
 * The print rules the report document carries: the page-setup contract, not a copy of it. The
 * scaling rule names the report's own root, because a downloaded document has no `.cp-p6
 * #workspace` element to zoom - the same number, applied to the surface that exists there.
 */
export function reportPageCss(setup: PageSetup = DEFAULT_PAGE_SETUP): string {
  return pageSetupCss(setup, null, REPORT_PRINT_TARGET);
}

const PAGE_RULE = /@page\s*\{\s*size:\s*([A-Za-z0-9]+)\s+(portrait|landscape)\s*;\s*margin:\s*([\d.]+)mm\s+([\d.]+)mm\s+([\d.]+)mm\s+([\d.]+)mm\s*;?\s*\}/;

/**
 * The scaling rule that rides next to the page rule. The selector is matched through the list the
 * writer owns rather than being spelled out again here: this module has to read the rule for
 * whichever surface it was written for - the live workspace or the downloaded report - and a
 * reader that hard-coded one would silently print the other at normal size. A block that is not a
 * bare zoom declaration is not matched at all, so an unrelated `zoom` cannot be mistaken for the
 * page contract.
 */
const ZOOM_RULE = new RegExp(
  `(?:${PAGE_SETUP_PRINT_TARGETS.map((selector) => selector.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|")})\\s*\\{\\s*zoom:\\s*([^;}]+?)\\s*;?\\s*\\}`,
);

/** A CSS percentage, which is the only unit `pageSetupCss` writes for a zoom. */
const PERCENT_LITERAL = /^(\d+(?:\.\d+)?)%$/;

/** The order `pageSetupCss` writes the four edges in, kept next to the reader that undoes it. */
const PAGE_RULE_SOURCE_ORDER = ["top", "right", "bottom", "left"] as const;

/**
 * The zoom the print rules ask for. A document that carries no scaling rule prints at normal
 * size, which is exactly the promise `pageSetupCss` makes when nothing changes, so the caller
 * reads absence as 100 and a rule it cannot parse as null.
 */
export function declaredPrintPercent(css: string): number | null {
  const found = ZOOM_RULE.exec(css || "");
  if (!found) return null;
  const percent = Number(PERCENT_LITERAL.exec(found[1])?.[1]);
  if (!Number.isFinite(percent) || percent < PAGE_SETUP_PERCENT_LIMITS.min || percent > PAGE_SETUP_PERCENT_LIMITS.max) {
    return null;
  }
  return percent;
}

/**
 * Reads back the rule workspace-page-setup.ts wrote. The report has to print on the paper the
 * application is already using (p.20 step 6 points at one page-setup contract, not two), and
 * `@page` is the only place that contract is kept in a form a browser honours, so the rule is
 * parsed rather than a second default being invented. A rule the module did not write yields
 * null, which sends the caller back to DEFAULT_PAGE_SETUP instead of guessing.
 *
 * Scaling rides in the second rule the writer emits on the print surface, because `zoom` is not
 * an `@page` property. A resolved fit mode therefore arrives here as the number it measured out
 * to, which is the only thing the downloaded document can act on: it has no laid-out surface to
 * re-measure. A document written at normal size carries no zoom rule at all, exactly as
 * `pageSetupCss` promises, so the absent rule reads back as 100% rather than as a lost choice.
 */
export function parsePageSetupCss(css: string): PageSetup | null {
  const source = css || "";
  const found = PAGE_RULE.exec(source);
  if (!found) return null;
  const size = found[1];
  const orientation = found[2];
  if (size !== "A3" && size !== "A4" && size !== "A5" && size !== "Letter" && size !== "Legal" && size !== "Tabloid") {
    return null;
  }
  if (orientation !== "portrait" && orientation !== "landscape") return null;
  const margins = PAGE_RULE_SOURCE_ORDER.map((edge, index) => [edge, Number(found[3 + index])] as const);
  const parsed: Record<string, number> = {};
  for (const [edge, value] of margins) {
    if (!Number.isFinite(value)) return null;
    parsed[edge] = value;
  }
  const percent = declaredPrintPercent(source);
  // A scaling rule that this module cannot read is not treated as normal size: the same
  // fail-closed rule as the page applies, so the caller falls back to the shipped contract rather
  // than printing on the right paper at a guessed scale.
  if (ZOOM_RULE.test(source) && percent === null) return null;
  return {
    size: size as PageSetup["size"],
    orientation: orientation as PageSetup["orientation"],
    margins: parsed as unknown as PageSetup["margins"],
    scaling: { mode: "percent", percent: percent ?? 100 },
  };
}

/**
 * The paper the running application is set to: the injected `@page` element
 * (workspace-page-setup.ts's `PAGE_SETUP_STYLE_MARKER`) is read, and a document without one —
 * a test, a page that never opened Page Setup — falls back to the same default the rest of the
 * application uses.
 */
export function pageSetupFromDocument(doc: Document | null): PageSetup {
  if (!doc?.head) return DEFAULT_PAGE_SETUP;
  const injected = doc.head.querySelector<HTMLStyleElement>(`style[data-${PAGE_SETUP_STYLE_MARKER}]`);
  return parsePageSetupCss(injected?.textContent ?? "") ?? DEFAULT_PAGE_SETUP;
}

export function reportDirection(locale: string): "ltr" | "rtl" {
  return getWorkspaceLocaleDirection(locale as WorkspaceLocale);
}

/** p.114 "Outputs the report to an HTML file and location you specify". */
export function reportFileName(report: DifferenceReport): string {
  const safe = (value: string): string => value.replace(/[^A-Za-z0-9._-]+/g, "-").replace(/^-+|-+$/g, "") || "unknown";
  return `difference-report-${safe(report.reflectionProjectId)}-${safe(report.runId)}.html`;
}

const REPORT_STYLES = [
  "body{font:12px/1.45 'Segoe UI',Tahoma,Arial,sans-serif;color:#111;margin:14px;}",
  "h1{font-size:16px;margin:0 0 6px;}",
  "h2{font-size:13px;margin:14px 0 4px;}",
  "dl{display:flex;flex-wrap:wrap;gap:4px 18px;margin:0 0 6px;font-size:11px;}",
  "dt{font-weight:600;}dd{margin:0;}",
  "table{border-collapse:collapse;width:100%;font-size:11px;}",
  "th,td{border:1px solid #9a9a9a;padding:3px 5px;text-align:start;vertical-align:top;}",
  "thead th{background:#e9e9e9;}",
  "tbody tr{page-break-inside:avoid;}",
  ".cp-report-collapsed{font-size:11px;font-style:italic;color:#444;margin:2px 0;}",
  ".cp-report-not-applied{color:#7a0000;}",
  ".cp-report-not-applied-reason{display:block;color:#7a0000;font-size:10px;margin-top:2px;}",
  ".cp-report-manual-deletion{margin-top:12px;}",
  ".cp-report-manual-deletion ul{margin:2px 0 0;padding-inline-start:18px;font-size:11px;}",
  ".cp-report-manual-deletion li{page-break-inside:avoid;}",
  ".cp-report-merge{text-align:center;width:3em;}",
  "footer{margin-top:14px;font-size:10px;color:#444;}",
].join("\n");

/**
 * The printed work order: the records a merge leaves in the source, listed outside the bands.
 *
 * Every band can be collapsed, and the sheet asks the operator to do that before printing; a
 * collapsed band puts one italic line where its rows were. A refused record whose only carrier is
 * such a row would vanish from the paper the operator carries back to the source project, so the
 * plan's own list is printed once after the bands, whatever their state. It is deliberately not in
 * the tab-delimited copy: that one is the grid, and a header row of six columns cannot take a list.
 */
function manualDeletionSection(report: DifferenceReport, ui: ReportUi): string {
  const labels = ui.manualDeletionRecords(report.manualDeletions);
  if (!labels.length) return "";
  return `<section class="cp-report-manual-deletion" data-report-manual-deletion>
    <h2>${esc(ui.manualDeletionHeading(labels.length))}</h2>
    <ul>${labels.map((label) => `<li data-report-manual-deletion-record>${esc(label)}</li>`).join("")}</ul>
  </section>`;
}

/**
 * The printable document. It is a whole HTML document because the preview surface feeds it
 * to an iframe and prints *that* document — `@page` only governs the document being printed,
 * so putting the rule in the dialog's own page would set the paper for the whole application
 * window instead of for the report.
 */
export function renderReportHtml(
  report: DifferenceReport,
  ui: ReportUi,
  setup: PageSetup = DEFAULT_PAGE_SETUP,
  locale: string = "en",
): string {
  const direction = reportDirection(locale);
  const head = [
    "<dl>",
    `<dt>${esc(ui.reflectionLabel)}</dt><dd>${esc(report.reflectionProjectId)}</dd>`,
    `<dt>${esc(ui.sourceLabel)}</dt><dd>${esc(report.sourceProjectId)}</dd>`,
    `<dt>${esc(ui.groupByLabel)}</dt><dd>${esc(ui.groupValue(report.groupBy))}</dd>`,
    `<dt>${esc(ui.capturedLabel)}</dt><dd>${esc(report.capturedAt)}</dd>`,
    `<dt>${esc(ui.runLabel)}</dt><dd>${esc(report.runId)}</dd>`,
    "</dl>",
  ].join("");
  const summary = [
    esc(ui.differencesPhrase(report.counts.differences, report.counts.bands)),
    esc(ui.markedPhrase(report.counts.markedActivities)),
    report.counts.notApplied ? esc(ui.notAppliedPhrase(report.counts.notApplied)) : "",
  ].filter(Boolean).join(" · ");
  const body = report.bands.length
    ? report.bands
        .map((band) => {
          const heading = `<h2>${esc(band.title)}</h2>`;
          if (band.collapsed) {
            return `<section class="cp-report-band" data-band="${esc(band.key)}" data-collapsed="true">${heading}<p class="cp-report-collapsed">${esc(ui.collapsedPhrase(band.differenceCount, band.markedCount))}</p></section>`;
          }
          const rows = band.rows.map((row) => {
            const notApplied = row.notApplied
              ? ` <span class="cp-report-not-applied">(${esc(ui.notAppliedLabel)})</span>${
                  ui.reasonText(row.notAppliedReason)
                    ? `<span class="cp-report-not-applied-reason">${esc(ui.reasonText(row.notAppliedReason))}</span>`
                    : ""
                }`
              : "";
            return `<tr data-scenario-row="${esc(row.bandKey)}">
              <td>${esc(row.status)}${notApplied}</td>
              <td>${esc(row.label || row.field)}</td>
              <td>${esc(row.before)}</td>
              <td>${esc(row.after)}</td>
              <td class="cp-report-merge">${row.mergeMarked ? esc(ui.mergeMark) : ""}</td>
            </tr>`;
          }).join("");
          return `<section class="cp-report-band" data-band="${esc(band.key)}" data-collapsed="false">${heading}
            <table>
              <thead><tr>
                <th scope="col">${esc(ui.statusColumn)}</th>
                <th scope="col">${esc(ui.fieldColumn)}</th>
                <th scope="col">${esc(ui.valueBefore)}</th>
                <th scope="col">${esc(ui.valueAfter)}</th>
                <th scope="col">${esc(ui.mergeColumn)}</th>
              </tr></thead>
              <tbody>${rows}</tbody>
            </table></section>`;
        })
        .join("\n")
    : `<p class="cp-report-collapsed">${esc(ui.emptyReport)}</p>`;
  return `<!doctype html>
<html lang="${esc(locale)}" dir="${direction}">
<head>
<meta charset="utf-8">
<title>${esc(ui.reportTitle)} — ${esc(report.reflectionProjectId)}</title>
<style>
${reportPageCss(setup)}
${REPORT_STYLES}
</style>
</head>
<body class="cp-difference-report" data-report-contract="${esc(report.contract)}" data-group-by="${esc(report.groupBy)}">
<header>
<h1>${esc(ui.reportTitle)}</h1>
${head}
<p class="cp-report-summary">${summary}</p>
${report.schedulingFieldsApplied.length
    ? `<p class="cp-report-scheduling">${esc(ui.schedulingNote)} <code>${esc(report.schedulingFieldsApplied.join(", "))}</code></p>`
    : ""}
</header>
<main>
${body}
${manualDeletionSection(report, ui)}
</main>
<footer>${esc(report.contract)} · run ${esc(report.runId)}</footer>
</body>
</html>`;
}

export const REPORT_ZOOM_LIMITS = { min: 0.5, max: 2, step: 0.1 } as const;

/**
 * p.114 magnify/reduce. The preview scales the sheet it shows; clamped so a run of clicks
 * cannot shrink the report into nothing or blow it past the frame.
 */
export function stepZoom(scale: number, direction: "in" | "out"): number {
  const base = Number.isFinite(scale) ? scale : 1;
  const next = base + (direction === "in" ? 1 : -1) * REPORT_ZOOM_LIMITS.step;
  const clamped = Math.min(REPORT_ZOOM_LIMITS.max, Math.max(REPORT_ZOOM_LIMITS.min, next));
  return Math.round(clamped * 100) / 100;
}

/**
 * The Print Preview surface (p.114: "Use the Print Preview dialog box to preview the selected
 * report before printing or saving the report"). The report document is carried in an iframe's
 * `srcdoc` — the same pattern the shipped report preview uses in workspace-forms.ts — because the
 * `@page` rule belongs to the document being printed; the controls are the four that change
 * anything on this code base: print, output to an HTML file, magnify/reduce, close.
 */
export function renderPreviewSurface(
  report: DifferenceReport,
  reportHtml: string,
  ui: ReportUi,
  scale: number = 1,
): string {
  const shown = Math.round((Number.isFinite(scale) ? scale : 1) * 100);
  return `<div class="cp-scenario-preview" data-scenario-preview role="dialog" aria-modal="true" aria-label="${esc(ui.previewTitle)}" data-report-file="${esc(reportFileName(report))}">
  <div class="cp-scenario-preview-bar">
    <button type="button" data-scenario-preview-action="print">${esc(ui.printButton)}</button>
    <button type="button" data-scenario-preview-action="save">${esc(ui.saveHtmlButton)}</button>
    <button type="button" data-scenario-preview-action="zoom-in" aria-label="${esc(ui.zoomInButton)}">+</button>
    <button type="button" data-scenario-preview-action="zoom-out" aria-label="${esc(ui.zoomOutButton)}">-</button>
    <span data-scenario-preview-scale>${shown}%</span>
    <span class="cp-scenario-preview-count">${esc(ui.differencesPhrase(report.counts.differences, report.counts.bands))}</span>
    <button type="button" data-scenario-preview-action="close">${esc(ui.closeButton)}</button>
  </div>
  <p class="cp-scenario-preview-note">${esc(ui.previewNote)}</p>
  <iframe class="cp-scenario-preview-frame" data-scenario-preview-frame title="${esc(ui.previewTitle)}" srcdoc="${esc(reportHtml)}" style="transform: scale(${shown / 100}); transform-origin: 0 0;"></iframe>
</div>`;
}
