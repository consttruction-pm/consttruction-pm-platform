/**
 * Tools > Publish > Activity Layouts / Tracking Layouts (Help v26, ENG-KEY-K104 /
 * ENG-KEY-K105).
 *
 * Authority, every sentence quoted from the corpus rather than remembered:
 * - Keys (printed p.16 of 187, `docs/reference/help/engineering-v26/pages.txt:2194-2195`):
 *   `Alt-T, P, A -> Activity Layouts`, `Alt-T, P, T -> Tracking Layouts`.
 * - Action table (pages.txt:3899, 3906): "Publish > Activity Layouts  Opens the Select Activity
 *   Layouts to Publish dialog box"; same for Tracking (pages.txt:5498-5505 names the menu path).
 * - Dialogs (pages.txt:35611-35618, printed p.147 of 187; pages.txt:36279-36286, printed p.161
 *   of 187): the Activity register has one column, "Activity View Name: Lists the activity
 *   layouts available to publish", plus "Select: Click to add the selected activity layouts to
 *   the project Web site". The Tracking register has "Tracking Layout" and "Display Type: Lists
 *   each tracking layout's display type. To sort the display, click the Display Type column
 *   label", plus its own Select.
 * - The Display Type column exists only for tracking layouts (pages.txt:33543-33544: "This field
 *   displays only for tracking layouts"), which is why `activityPublishRows` leaves it null.
 * - Procedure (pages.txt:22913-22918 and 22922-22927): choose the menu path, "Select the layouts
 *   you want to publish", "Click the Select button", "Specify a location for the new files and
 *   type a filename (with no extension)", "Click Open".
 * - Content contract (pages.txt:22794-22800): "Published layouts are a snapshot of your project;
 *   they are not interactive", "The columns displayed in the Web pages are defined by the layout
 *   you select", "Header and footer information saved for a layout is included in the published
 *   layout", "Regardless of the view settings, layouts are published with all project elements
 *   expanded."
 *
 * What CUBI can honestly do with that contract, and what it cannot:
 * - The rows are read from the two stored registers (`/p6/layouts/{scope}/activity` for the
 *   activity half through `loadLayoutCatalog`, `/p6/tracking-layouts` for the tracking half), so
 *   a layout that is not stored is never offered, exactly as `workspace-layout-selector.ts`
 *   states for the layout chooser.
 * - The "location + filename" step cannot exist in a browser module: no page chooses a directory
 *   on the user's disk. Select writes one snapshot document per chosen layout through the
 *   browser's own download, which is the same path `saveWorkbookDownload` and the layout export
 *   at `main.ts:4908` already use. That substitution is recorded as a proposed DOCUMENTED
 *   DIVERGENCE for K104/K105; it is not a flip of either row.
 * - The snapshot is not interactive and carries the layout's own columns. Its rows are the
 *   project's full read-model population rather than the filtered/collapsed grid, because Help
 *   publishes "regardless of the view settings" with "all project elements expanded".
 * - CUBI stores no author-defined header/footer text on a layout (the layout document carries
 *   `layoutName`, `presentation` and `presentationUpdatedAt` only), so the snapshot states the
 *   layout identity it actually holds instead of inventing page furniture. The published site
 *   itself — the EPPM web tier that hosts it — remains the K103 announcement's subject.
 */
import { layoutKindLabel, layoutPaneLabel } from "./workspace-tracking-layouts.js";
import type { TrackingLayoutDocument, TrackingLayoutEntry } from "./tracking-layout-api.js";
import { layoutCatalogEntries, layoutDisplayName, type LayoutCatalog } from "./workspace-layout-selector.js";
import type { LayoutDefinition } from "./p6-field-layout-foundation.js";
import { activityCellValue } from "./workspace-activity-scope.js";
import type { WorkspaceActivityRow } from "./workspace-model.js";
import { translateWorkspaceUiText } from "./workspace-localization.js";

export const PUBLISH_LAYOUT_KINDS = ["activity", "tracking"] as const;
export type PublishLayoutKind = (typeof PUBLISH_LAYOUT_KINDS)[number];

export const PUBLISH_LAYOUT_SORTS = ["none", "asc", "desc"] as const;
export type PublishLayoutSort = (typeof PUBLISH_LAYOUT_SORTS)[number];

/** Actions the two registers offer; each maps to a control Help names. */
export const PUBLISH_LAYOUTS_ACTIONS = ["reload", "toggle", "sort", "select"] as const;
export type PublishLayoutsAction = (typeof PUBLISH_LAYOUTS_ACTIONS)[number];

/** One published column: the field the cell is read from and the label over it. */
export type PublishLayoutColumn = { id: string; label: string };

export type PublishLayoutRow = {
  /** `project` / `user` for the activity half, the stored id for the tracking half. */
  id: string;
  /** Help's `Activity View Name` / `Tracking Layout` cell. */
  name: string;
  /** Help's `Display Type`; null because it "displays only for tracking layouts". */
  displayType: string | null;
  /** Columns the stored layout defines, in its own order. Empty when the register row does not carry them. */
  columns: readonly PublishLayoutColumn[];
};

export type PublishLayoutWritten = {
  layoutId: string;
  layoutName: string;
  fileName: string;
  byteSize: number;
  rowCount: number;
  columnCount: number;
};

export type PublishLayoutsDraft = {
  selected: readonly string[];
  sort: PublishLayoutSort;
};

export type PublishLayoutsDialogState = {
  kind: PublishLayoutKind;
  rows: readonly PublishLayoutRow[];
  draft: PublishLayoutsDraft;
  busy: boolean;
  error: string | null;
  /** Files this session wrote through Select, newest last. */
  written: readonly PublishLayoutWritten[];
};

export function defaultPublishLayoutsDraft(): PublishLayoutsDraft {
  return { selected: [], sort: "none" };
}

/**
 * The state a *read* of one layout register leaves behind.
 *
 * This family is the case where "clear everything on open" would be wrong. `written` is the
 * list of snapshot documents the dialog itself produced in this session (the type comment:
 * "newest last") - it is the record Help's publish procedure ends with, so a re-read of the
 * register does not erase it. The picks are not cleared either: they are the checkbox state the
 * operator is working through, and rows the register no longer holds are dropped instead, so
 * Select can never name a layout the server does not have. `error` is set from the read itself
 * because one kind's register can answer while the other's does not.
 */
export function publishLayoutsReadResult(
  previous: PublishLayoutsDialogState,
  outcome: { rows: readonly PublishLayoutRow[]; error: string | null },
): PublishLayoutsDialogState {
  return {
    ...previous,
    rows: [...outcome.rows],
    draft: {
      ...previous.draft,
      selected: previous.draft.selected.filter((id) => outcome.rows.some((row) => row.id === id)),
    },
    busy: false,
    error: outcome.error,
  };
}

export function isPublishLayoutKind(value: unknown): value is PublishLayoutKind {
  return value === "activity" || value === "tracking";
}

export function isPublishLayoutsAction(value: unknown): value is PublishLayoutsAction {
  return typeof value === "string" && (PUBLISH_LAYOUTS_ACTIONS as readonly string[]).includes(value);
}

export function isPublishLayoutSort(value: unknown): value is PublishLayoutSort {
  return typeof value === "string" && (PUBLISH_LAYOUT_SORTS as readonly string[]).includes(value);
}

/**
 * The stored column as either register carries it. The activity layout document stores
 * `ColumnPresentation` (label optional) and a tracking pane stores `LayoutColumnDraft`
 * (label nullable); both give the snapshot the three fields it actually reads, so the
 * helpers take the structural minimum rather than one register's shape.
 */
export type PublishableColumn = { field_id: string; visible: boolean; order: number; label?: string | null };

/**
 * The layout's own columns, in the order the definition stores them, hidden columns left
 * out. A column with no stored label is headed by its field id rather than a prettified
 * guess, because `layoutDisplayName` follows the same rule; the field id is kept beside it
 * because the snapshot reads each cell through it.
 */
export function layoutColumnEntries(columns: readonly PublishableColumn[]): readonly PublishLayoutColumn[] {
  return [...columns]
    .filter((column) => column.visible)
    .sort((left, right) => left.order - right.order)
    .map((column) => ({ id: column.field_id, label: column.label?.trim() || column.field_id }));
}

/** Labels only, for a line that names the columns rather than rendering them. */
export function layoutColumnLabels(columns: readonly PublishableColumn[]): readonly string[] {
  return layoutColumnEntries(columns).map((column) => column.label);
}

/** Rows for the Select Activity Layouts to Publish register (Help p.147). */
export function activityPublishRows(catalog: LayoutCatalog, locale: string): PublishLayoutRow[] {
  return layoutCatalogEntries(catalog, locale).map((entry) => ({
    id: entry.scope,
    name: layoutDisplayName(entry.layout, locale),
    displayType: null,
    columns: layoutColumnEntries(entry.layout.columns ?? []),
  }));
}

/**
 * Rows for the Select Tracking Layouts to Publish register (Help p.161). The list
 * payload is the register's own row shape (`as_entry`), which carries `kind` and no
 * panes, so `columns` stays empty until the layout document is read at Select time.
 */
export function trackingPublishRows(entries: readonly TrackingLayoutEntry[], locale: string): PublishLayoutRow[] {
  return entries.map((entry) => ({
    id: entry.layout_id,
    name: entry.name,
    displayType: layoutKindLabel(entry.kind, locale),
    columns: [],
  }));
}

/**
 * Help sorts this register by clicking the Display Type column label, so the order is
 * decided by that column only and ties keep the server's order — a sort must not
 * rewrite the register, which the witness asserts by re-reading the stored list.
 */
export function sortPublishRows(rows: readonly PublishLayoutRow[], sort: PublishLayoutSort): PublishLayoutRow[] {
  if (sort === "none") return [...rows];
  const decorated = rows.map((row, index) => ({ row, index }));
  decorated.sort((left, right) => {
    const a = left.row.displayType ?? "";
    const b = right.row.displayType ?? "";
    const byLabel = a.localeCompare(b);
    if (byLabel !== 0) return sort === "asc" ? byLabel : -byLabel;
    return left.index - right.index;
  });
  return decorated.map((item) => item.row);
}

/** Next direction for the column-label click: unset, ascending, descending, unset. */
export function nextPublishLayoutSort(current: PublishLayoutSort): PublishLayoutSort {
  return current === "none" ? "asc" : current === "asc" ? "desc" : "none";
}

export function togglePublishLayoutSelection(
  draft: PublishLayoutsDraft,
  rowId: string,
  picked: boolean,
): PublishLayoutsDraft {
  const known = draft.selected.filter((id) => id !== rowId);
  return { ...draft, selected: picked ? [...known, rowId] : known };
}

/**
 * The form read for either register. Unchecked boxes are absent from FormData by
 * definition, so the picked list is whatever the live form carries; the sort survives
 * because Help's column-label click reorders this display without leaving the dialog.
 */
export function readPublishLayoutsForm(
  data: FormData,
  previous: PublishLayoutsDraft,
): PublishLayoutsDraft {
  return {
    selected: data.getAll("publishLayoutPick").map((value) => String(value)),
    sort: previous.sort,
  };
}

/** The panes a tracking layout document publishes, in Help's top-then-bottom order. */
export function trackingLayoutSections(
  layout: TrackingLayoutDocument,
  locale: string,
): { title: string; columns: readonly PublishLayoutColumn[] }[] {
  return [layout.top, layout.bottom]
    .filter((pane) => pane.visible && (pane.columns ?? []).length > 0)
    .map((pane) => ({
      title: layoutPaneLabel(pane.pane, locale),
      columns: layoutColumnEntries(pane.columns ?? []),
    }));
}

/** `filename (with no extension)` becomes a slug the browser can name a file with. */
export function publishFileName(layoutName: string): string {
  const slug = layoutName
    .trim()
    .replace(/[^\w.-]+/g, "-")
    .replace(/^-+|-+$/g, "");
  return `${slug || "layout"}.publish.html`;
}

function escapeHtml(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function cellText(value: string | number | boolean | null): string {
  if (value === null || value === undefined) return "";
  if (typeof value === "boolean") return value ? "true" : "false";
  return String(value);
}

export type PublishSnapshotInput = {
  kind: PublishLayoutKind;
  row: PublishLayoutRow;
  /** Sections to write; one for an activity layout, one per visible tracking pane. */
  sections: readonly { title: string; columns: readonly PublishLayoutColumn[] }[];
  activities: readonly WorkspaceActivityRow[];
  projectLabel: string;
  locale: string;
  /** Layout scope/audience line, straight from the stored row. */
  scopeLabel?: string | null;
};

/**
 * The published snapshot document. The header names the layout and the columns it
 * defines — Help's "columns displayed in the Web pages are defined by the layout you
 * select" — and every table body is the project's own rows read through those columns
 * with the grid's cell accessor, so the bytes carry values the server sent rather than
 * a re-derivation.
 */
export function publishSnapshotDocument(input: PublishSnapshotInput): string {
  const { kind, row, sections, activities, projectLabel, locale } = input;
  const heading =
    kind === "activity"
      ? translateWorkspaceUiText(locale, "Activity Layout", "چیدمان فعالیت")
      : translateWorkspaceUiText(locale, "Tracking Layout", "چیدمان رهگیری");
  const displayLine = row.displayType
    ? `<p class="publish-display-type">${escapeHtml(translateWorkspaceUiText(locale, "Display Type", "نوع نمایش"))}: ${escapeHtml(row.displayType)}</p>`
    : "";
  const scopeLine = input.scopeLabel
    ? `<p class="publish-scope">${escapeHtml(input.scopeLabel)}</p>`
    : "";
  const columnSummary = sections
    .map((section) => `<li>${escapeHtml(section.title)}: ${section.columns.map((column) => escapeHtml(column.label)).join(", ") || "—"}</li>`)
    .join("");
  const tables = sections
    .map((section) => {
      const head = section.columns.map((column) => `<th>${escapeHtml(column.label)}</th>`).join("");
      const body = activities
        .map(
          (activity) =>
            `<tr>${section.columns
              .map((column) => `<td>${escapeHtml(cellText(activityCellValue(activity, column.id)))}</td>`)
              .join("")}</tr>`,
        )
        .join("");
      return `<section class="publish-pane"><h2>${escapeHtml(section.title)}</h2><table><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></section>`;
    })
    .join("");
  return [
    "<!doctype html>",
    `<html lang="${escapeHtml(locale)}" dir="${locale.startsWith("fa") ? "rtl" : "ltr"}">`,
    "<head><meta charset=\"utf-8\">",
    `<title>${escapeHtml(row.name)} — ${escapeHtml(heading)}</title>`,
    "<style>body{font:13px/1.6 system-ui,sans-serif;margin:24px}table{border-collapse:collapse;width:100%}th,td{border:1px solid #b9c0c8;padding:4px 8px;text-align:start}th{background:#eef1f5}.publish-note{color:#4a5361}</style>",
    "</head><body>",
    `<h1>${escapeHtml(row.name)}</h1>`,
    `<p class="publish-note">${escapeHtml(heading)} · ${escapeHtml(projectLabel)}</p>`,
    scopeLine,
    displayLine,
    `<p class="publish-note">${escapeHtml(
      translateWorkspaceUiText(
        locale,
        "This page is a snapshot of the project taken when it was published; it is not interactive and does not change as the schedule changes.",
        "این صفحه عکس فوری پروژه در لحظهٔ انتشار است؛ تعاملی نیست و با تغییر زمان‌بندی به‌روز نمی‌شود.",
      ),
    )}</p>`,
    `<div class="publish-header"><h2>${escapeHtml(translateWorkspaceUiText(locale, "Columns defined by the layout", "ستون‌های تعریف‌شدهٔ چیدمان"))}</h2><ul>${columnSummary}</ul></div>`,
    tables,
    `<footer class="publish-footer"><p>${escapeHtml(
      translateWorkspaceUiText(
        locale,
        `Published from the open project by the CUBI workspace. Layout: ${row.name}.`,
        `منتشرشده از پروژهٔ باز توسط محیط CUBI. چیدمان: ${row.name}.`,
      ),
    )}</p></footer>`,
    "</body></html>",
    "",
  ].join("\n");
}

/** Byte size of a snapshot in the same unit the download reports. */
export function publishSnapshotByteSize(text: string): number {
  return typeof TextEncoder !== "undefined" ? new TextEncoder().encode(text).byteLength : text.length;
}

/**
 * Offers the snapshot as a browser download. Guarded like `saveWorkbookDownload`
 * because the unit tests run without a DOM.
 */
export function offerPublishDownload(fileName: string, text: string): void {
  if (typeof document === "undefined" || typeof URL?.createObjectURL !== "function") return;
  const url = URL.createObjectURL(new Blob([text], { type: "text/html" }));
  try {
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = fileName;
    anchor.rel = "noopener";
    document.body.append(anchor);
    anchor.click();
    anchor.remove();
  } finally {
    setTimeout(() => URL.revokeObjectURL(url), 0);
  }
}

/** Re-exported so the host can name the fallback it reads the catalog through. */
export type { LayoutDefinition };
