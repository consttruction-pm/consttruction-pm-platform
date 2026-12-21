import { readStoredValue, writeStoredValue, type PreferenceStorage } from "./workspace-preferences.js";

/**
 * Help v26 (p.111, "Page Setup dialog box", `pages.txt:33747-33756`) makes Page Setup the
 * surface that decides how the printed page is laid out before the browser's print dialog is
 * reached, and its Page tab (`:33757-33786`) lists three groups: Orientation ("Portrait: Choose
 * to apply a vertical layout", "Landscape: … horizontal"), Scaling ("Adjust to % normal size",
 * "Fit to Pages) wide by tall", "Fit timescale to page(s) wide: (option not available for
 * Reports)") and Paper Size ("Paper size: Select the size of the paper …", "Width: Displays the
 * width of the selected paper size", "Height: Displays the height of the selected paper size").
 * The Margins tab (`:33101-33109`) owns Top/Left/Right/Bottom - "Top: The distance between the top
 * edge of the paper and the top edge of the printed layout or report text, not including the header"
 * (`:33103-33104`) - plus the two distances that place the bands, "Header: The distance between the
 * top edge of the paper and the top edge of the printed layout or report header" (`:33105-33106`)
 * and "Footer: The distance between the bottom edge of the paper and the bottom edge of the printed
 * layout or report footer" (`:33124-33125`), and a "Sample: Shows how the selected margins will
 * appear on the printed page" (`:33109`). The Header tab (`:32468-32474`) and the Footer tab
 * (`:31594-31600`) then author what goes between those distances; the two tabs carry the same five
 * controls, and Help's Footer entry even says "dividers between each section of the header"
 * (`:31600`), so what separates the sides is the edge they hang from and the pages they may name, not
 * what they hold. The dialog's own buttons are
 * "Default: Click to use the default values" and "Apply: Click to see your selections without
 * closing this dialog box" (`:33753-33754`).
 *
 * CUBI prints through `window.print()`, and the page contract a browser honours is the `@page`
 * rule plus whatever the printed subtree is zoomed to, so this module owns the paper, orientation,
 * the four margins, the scaling and the two bands. Nothing here is a field without an effect.
 *
 * What a band can and cannot be on a web page, which decides the options this module offers:
 * `position: fixed` in the print pass repeats an element on every sheet (Help's page header, "the
 * page header appears at the top of every page", `:38569-38571`), and an in-flow element at the
 * head or tail of the printed content lands on one sheet only (Help's report header, "appears
 * before the report's details and on the first page of the report only", and report footer, "after
 * the report's details and on the last page of the report only", `:38702-38704`). Both readings are
 * offered as `includeOn`. Two things Help's dialog can do and this surface cannot are honoured by
 * leaving them out rather than by a control that changes nothing: content that varies by odd/even
 * sheet has no CSS selector a print pass obeys, and a page number can only be written into an
 * `@page` margin box, which Chrome does not implement - so `PAGE_SETUP_BAND_SUBJECTS` carries no
 * page-number entry. Both limits are recorded in docs/audit/fix-log-commandbar.md.
 */

export const WORKSPACE_PAGE_SETUP_STORAGE_PREFIX = "cubi:workspace-page-setup:v1";

/** The names a browser accepts in `@page { size: <name> <direction> }`. */
export const PAGE_SETUP_SIZES = ["A3", "A4", "A5", "Letter", "Legal", "Tabloid"] as const;
export type PageSetupSize = (typeof PAGE_SETUP_SIZES)[number];

export const PAGE_SETUP_ORIENTATIONS = ["portrait", "landscape"] as const;
export type PageSetupOrientation = (typeof PAGE_SETUP_ORIENTATIONS)[number];

/**
 * The paper each name measures in millimetres, held portrait-native (short side first) so the
 * Width/Height read-outs the Help Page tab asks for are derived from one table rather than
 * guessed. These are the ISO 216 and US sizes the six `@page` names stand for.
 */
export const PAGE_SETUP_PAPER_MM: Record<PageSetupSize, { width: number; height: number }> = {
  A3: { width: 297, height: 420 },
  A4: { width: 210, height: 297 },
  A5: { width: 148, height: 210 },
  Letter: { width: 215.9, height: 279.4 },
  Legal: { width: 215.9, height: 355.6 },
  Tabloid: { width: 279.4, height: 431.8 },
};

/** The page a print pass lays out on: the selected size turned the selected way. */
export function paperSizeDimensions(
  size: PageSetupSize,
  orientation: PageSetupOrientation,
): { widthMm: number; heightMm: number } | null {
  const box = PAGE_SETUP_PAPER_MM[size];
  if (!box) return null;
  return orientation === "landscape"
    ? { widthMm: box.height, heightMm: box.width }
    : { widthMm: box.width, heightMm: box.height };
}

/** Help's Scaling group: one mode is active at a time, each with its own fields. */
export const PAGE_SETUP_SCALING_MODES = ["percent", "fit-pages", "fit-timescale"] as const;
export type PageSetupScalingMode = (typeof PAGE_SETUP_SCALING_MODES)[number];

export type PageSetupScaling =
  | { mode: "percent"; percent: number }
  | { mode: "fit-pages"; wide: number; tall: number }
  | { mode: "fit-timescale"; wide: number };

/** Same limits the shipped stylesheet uses: A4 landscape with a 10 mm edge. */
export const PAGE_SETUP_MARGIN_LIMITS = { min: 0, max: 60 } as const;

/** "Type a percentage or click the arrows" - the arrows only ever span a sane print zoom. */
export const PAGE_SETUP_PERCENT_LIMITS = { min: 10, max: 400 } as const;

/** "Type or click the arrows to select a new number of pages wide and tall." */
export const PAGE_SETUP_PAGE_LIMITS = { min: 1, max: 20 } as const;

/** The element the print pass lays out, and therefore the element a zoom applies to. */
export const PAGE_SETUP_PRINT_TARGET = ".cp-p6 #workspace";

/**
 * The same role in the standalone report document (`scenario-difference-report.ts` renders
 * `<body class="cp-difference-report"><main>`), which has no workspace element to zoom. Scaling
 * is only real on the surface it is written for, so the report gets the rule on its own root
 * instead of a selector that matches nothing there.
 */
export const REPORT_PRINT_TARGET = "body.cp-difference-report main";

/** Every selector `pageSetupCss` may name, so a reader can check what it is looking at. */
export const PAGE_SETUP_PRINT_TARGETS = [PAGE_SETUP_PRINT_TARGET, REPORT_PRINT_TARGET] as const;

/** One CSS pixel is 1/96 inch, and one millimetre is 1/25.4 inch; the print pass works in px. */
export const PAGE_SETUP_MM_TO_PX = 96 / 25.4;

/** Help states the band height in inches (`:32472`, `:31598`); the margins are millimetres. */
export const PAGE_SETUP_IN_TO_MM = 25.4;

/**
 * Help `:32470` / `:31596`: "Divide into section(s): Select the number of sections to divide the
 * header into." Help never states a range, so the count is CUBI's own - the three columns a page
 * band can hold side by side without a second line, which is also what "Show Section Divider Lines"
 * ("dividers between each section", `:32474`) implies. Recorded as an inference, not as Help's number.
 */
export const PAGE_SETUP_SECTION_COUNTS = [1, 2, 3] as const;
export type PageSetupSectionCount = (typeof PAGE_SETUP_SECTION_COUNTS)[number];

/**
 * Help `:32471` / `:31597`: "Include on: Select which pages to apply the header." Help gives the
 * field but never lists its values anywhere in the corpus (the only two occurrences of "Include on"
 * in a page-setup sense are these lines), so the list is read off Help's own two band definitions:
 * the page band, which repeats ("appears at the top of every page", `:38569-38571`), and the report
 * band, which does not ("on the first page of the report only" / "on the last page", `:38702-38704`).
 * A header has no reason to appear on a last sheet alone and a footer not on a first sheet alone, so
 * each side carries the two readings that mean something, and odd/even sheets are absent because no
 * print-pass selector can express them.
 */
export const PAGE_SETUP_HEADER_INCLUDE_ON = ["all-pages", "first-page"] as const;
export const PAGE_SETUP_FOOTER_INCLUDE_ON = ["all-pages", "last-page"] as const;
export const PAGE_SETUP_INCLUDE_ON = ["all-pages", "first-page", "last-page"] as const;
export type PageSetupIncludeOn = (typeof PAGE_SETUP_INCLUDE_ON)[number];

/**
 * Help `:32473` / `:31599`: "Define Header: Select the subject area for each header section." The
 * subject areas are not enumerated anywhere in Help v26, so this is CUBI's own list, and it is
 * deliberately limited to what the application can actually resolve at print time from data it
 * already shows: the project the workspace is open on, its id, the layout being printed, the project
 * Data Date, the active baseline, the signed-in user and the date the page is printed. There is no
 * page-number entry: a web print pass can only write one into an `@page` margin box, which Chrome
 * does not implement, so offering it would be a control that prints nothing.
 */
export const PAGE_SETUP_BAND_SUBJECTS = [
  "none",
  "project-name",
  "project-id",
  "layout-name",
  "data-date",
  "baseline-name",
  "user-name",
  "printed-date",
] as const;
export type PageSetupBandSubject = (typeof PAGE_SETUP_BAND_SUBJECTS)[number];

/** "Height: Select the height of the header, in inches" - a select, on quarter-inch steps. */
export const PAGE_SETUP_BAND_HEIGHT_LIMITS = { min: 0.25, max: 2 } as const;
export const PAGE_SETUP_BAND_HEIGHT_STEP_IN = 0.25;

/**
 * The Margins tab's two band distances, `:33105-33106` and `:33124-33125`, are "Type or click the
 * arrows", so they are whole millimetres inside the same `PAGE_SETUP_MARGIN_LIMITS` band as the four
 * page edges they sit beside; `wholeMargin` is the one validator for all six.
 */

/** The two bands the dialog authors, in the order Help lists the tabs. */
export const PAGE_SETUP_BANDS = ["header", "footer"] as const;
export type PageSetupBandKind = (typeof PAGE_SETUP_BANDS)[number];

/**
 * One band: what it prints (a subject area per section), where it prints (`includeOn`), how tall the
 * strip is (`heightIn`, Help's inches) and how far from the paper edge it starts (`offsetMm`, the
 * Margins tab's "Header:"/"Footer:" distance). `dividerLines` is Help's "Show Section Divider Lines".
 */
export type PageSetupBand = {
  sections: PageSetupSectionCount;
  includeOn: PageSetupIncludeOn;
  heightIn: number;
  subjects: PageSetupBandSubject[];
  dividerLines: boolean;
  offsetMm: number;
};

export type PageSetup = {
  size: PageSetupSize;
  orientation: PageSetupOrientation;
  margins: { top: number; right: number; bottom: number; left: number };
  scaling: PageSetupScaling;
  /** Absent means the surface prints with no band, which is the contract before this tab existed. */
  header?: PageSetupBand;
  footer?: PageSetupBand;
  /** Absent means the Options tab has never been written, so the print keeps the shipped defaults. */
  options?: PageSetupOptions;
};

/**
 * Help's Options tab (`pages.txt:33649-33682`), the fifth tab (`:33748-33753`, "not available for
 * Reports"). It names three groups: a date range ("specify date range, content, and pagination
 * options when you print window data or layouts"), the seven Print checkboxes and the Page Settings
 * pagination field.
 *
 * DOCUMENTED DIVERGENCE - the date types. Help says only "select the type of date or a custom date"
 * (`:33654-33658`) and never enumerates the types anywhere in the corpus (`:18183-18184` says "a
 * standard date or a custom date"; the Timescale dialog at `:36956-36957` is silent on types too).
 * The types offered here are the dates the corpus does name for a project - Project Start
 * (`:29029`, `:29034`), Project Finish (`:29031`) and the Data Date that runs through the whole
 * document - plus the "custom date" Help itself names.
 *
 * DOCUMENTED DIVERGENCE - the shipped marks. Help says "Mark to include …" for every Print checkbox
 * and never says which ones ship marked. The static defaults below are "print what you see": every
 * pane that is in the layout is included unless the user clears it, and "All Columns" - the one
 * choice that is NOT what the screen shows - ships cleared.
 */
export const PAGE_SETUP_OPTIONS_DATE_KINDS = ["project-start", "project-finish", "data-date", "custom"] as const;
export type PageSetupOptionsDateKind = (typeof PAGE_SETUP_OPTIONS_DATE_KINDS)[number];

/** One Timescale bound: a type of date, or the custom date Help names. */
export type PageSetupOptionsDate = {
  kind: PageSetupOptionsDateKind;
  /** The day the user picked; present exactly when `kind` is "custom". */
  date?: string;
};

/** The seven Print checkboxes, in the order Help lists them (`:33660-33677`). */
export const PAGE_SETUP_PRINT_KEYS = [
  "activityTable",
  "allColumns",
  "gridLines",
  "ganttChart",
  "profile",
  "spreadsheet",
  "traceLogic",
] as const;
export type PageSetupPrintKey = (typeof PAGE_SETUP_PRINT_KEYS)[number];

export type PageSetupOptions = {
  /** Null means the printed data runs from the start of the printed timescale. */
  timescaleStart?: PageSetupOptionsDate | null;
  /** Null means the printed data runs to the end of the printed timescale. */
  timescaleFinish?: PageSetupOptionsDate | null;
  /** Only the keys the user has moved are stored; the rest resolve to PAGE_SETUP_PRINT_DEFAULTS. */
  print?: Partial<Record<PageSetupPrintKey, boolean>>;
  /** Help's "Break Page Every Group" (`:33679-33682`). Absent means off. */
  breakPageEveryGroup?: boolean;
};

/** The shipped marks: what prints when the user has never touched the tab. */
export const PAGE_SETUP_PRINT_DEFAULTS: Record<PageSetupPrintKey, boolean> = {
  activityTable: true,
  allColumns: false,
  gridLines: true,
  ganttChart: true,
  profile: true,
  spreadsheet: true,
  traceLogic: true,
};

/** The layouts the pane model offers, named here so this module stays free of view imports. */
export type PageSetupTopLayout = "table-only" | "table-gantt" | "activity-network" | "activity-usage-spreadsheet";
export type PageSetupBottomLayout = "details" | "trace-logic" | "usage-profile" | "usage-spreadsheet" | "none";

/**
 * Which Print checkboxes the current view makes available - "The available options on this tab vary
 * according to the current view displayed when you select the Page Setup option" (`:33651-33652`).
 * Help states three of the seven explicitly: Profile "available when displaying the profile in the
 * current layout" (`:33665-33666`), Spreadsheet "when the Resource Usage Spreadsheet or the Activity
 * Usage Spreadsheet is visible in the bottom view AND the Gantt Chart is visible in the top view"
 * (`:33667-33670`) and Trace Logic "when displaying Trace Logic in the bottom view of the Activity
 * Network" (`:33674-33675`). The first four follow the same rule against the panes the top view
 * carries: the table trio needs the Activity Table, the Gantt checkbox needs the Gantt Chart.
 *
 * DIVERGENCE (documented, not silent): the Spreadsheet rule reads "visible in the bottom view AND the
 * Gantt Chart is visible in the top view", because v26's Ch.7 also puts the Activity Usage Spreadsheet
 * in the *top* layout (`:19680`, printed p.37 of 48) - a layout version 26's Print tab text predates.
 * CUBI keeps the stated rule for the bottom half and additionally offers the mark when the spreadsheet
 * owns the top pane: the renderer gates that pane on this very mark (`workspace-view.ts`), so without
 * the extension the top spreadsheet would print with no way to take it off the sheet.
 */
export function pageSetupPrintAvailability(
  top: PageSetupTopLayout | null,
  bottom: PageSetupBottomLayout,
): Record<PageSetupPrintKey, boolean> {
  const table = top !== null && top !== "activity-network";
  return {
    activityTable: table,
    allColumns: table,
    gridLines: table,
    ganttChart: top === "table-gantt",
    profile: bottom === "usage-profile" && top !== null,
    spreadsheet: top === "activity-usage-spreadsheet" || (bottom === "usage-spreadsheet" && top === "table-gantt"),
    traceLogic: bottom === "trace-logic" && top === "activity-network",
  };
}

/**
 * The marks a checkbox resolves to, before availability gates them: stored choice or shipped mark.
 * The effect layer reads these and the view decides what exists to print on.
 */
export function resolvePageSetupPrint(options: PageSetupOptions | undefined): Record<PageSetupPrintKey, boolean> {
  const stored = options?.print ?? {};
  const resolved = { ...PAGE_SETUP_PRINT_DEFAULTS };
  for (const key of PAGE_SETUP_PRINT_KEYS) {
    const value = stored[key];
    if (typeof value === "boolean") resolved[key] = value;
  }
  return resolved;
}

/**
 * The timescale window, resolved to instants. A bound is a DAY (Help: "the type of date or a custom
 * date"), so a Start bound is the first millisecond of that day and a Finish bound the last - a
 * Finish of "2026-01-05" includes the data of January 5. The named kinds resolve against the project
 * data the caller holds; a kind whose data is missing resolves to null (unbounded) rather than to a
 * guess.
 */
export type PageSetupTimescaleBound = {
  ms: number;
  basis: PageSetupOptionsDateKind;
  /** The day the bound stands for, as "YYYY-MM-DD", the same string the read-out shows. */
  date: string;
};
export type PageSetupTimescaleWindow = {
  start: PageSetupTimescaleBound | null;
  finish: PageSetupTimescaleBound | null;
};
export type PageSetupTimescaleContext = {
  projectStartMs?: number | null;
  projectFinishMs?: number | null;
  dataDateMs?: number | null;
};

/** A day string this module accepts as a custom date: a real calendar day in ISO form. */
export function isPageSetupIsoDay(value: unknown): value is string {
  if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const [year, month, day] = value.split("-").map(Number);
  const date = new Date(year, month - 1, day);
  return date.getFullYear() === year && date.getMonth() === month - 1 && date.getDate() === day;
}

function isoDayOf(ms: number): string {
  const date = new Date(ms);
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

function dayFloorMs(year: number, month: number, day: number): number {
  return new Date(year, month - 1, day).getTime();
}

function dayCeilMs(year: number, month: number, day: number): number {
  // The last millisecond of the day, reached through the next day's floor so a
  // DST-shortened or -lengthened day cannot land the bound inside the day or
  // reach past it - a fixed 24h does both.
  return new Date(year, month - 1, day + 1).getTime() - 1;
}

function resolvePageSetupBound(
  bound: PageSetupOptionsDate | null | undefined,
  side: "start" | "finish",
  context: PageSetupTimescaleContext,
): PageSetupTimescaleBound | null {
  if (!bound) return null;
  const fromMs = (ms: number): PageSetupTimescaleBound | null => {
    if (!Number.isFinite(ms)) return null;
    const date = new Date(ms);
    return {
      ms: side === "start"
        ? dayFloorMs(date.getFullYear(), date.getMonth() + 1, date.getDate())
        : dayCeilMs(date.getFullYear(), date.getMonth() + 1, date.getDate()),
      basis: bound.kind,
      date: isoDayOf(ms),
    };
  };
  if (bound.kind === "custom") {
    if (!isPageSetupIsoDay(bound.date)) return null;
    const [year, month, day] = (bound.date as string).split("-").map(Number);
    return {
      ms: side === "start" ? dayFloorMs(year, month, day) : dayCeilMs(year, month, day),
      basis: "custom",
      date: bound.date as string,
    };
  }
  if (bound.kind === "project-start") return fromMs(context.projectStartMs ?? Number.NaN);
  if (bound.kind === "project-finish") return fromMs(context.projectFinishMs ?? Number.NaN);
  return fromMs(context.dataDateMs ?? Number.NaN);
}

/**
 * The window the Options tab's Timescale Start and Finish resolve to, or null when the record has
 * neither bound. A bound whose kind cannot resolve against the project data (for example a Data
 * Date before the first is read) stays unbounded rather than inventing an edge. The two sides are
 * independent: setting only a Start prints from that day to the end of the printed timescale.
 */
export function resolvePageSetupTimescaleWindow(
  options: PageSetupOptions | undefined,
  context: PageSetupTimescaleContext = {},
): PageSetupTimescaleWindow | null {
  if (!options) return null;
  const start = resolvePageSetupBound(options.timescaleStart, "start", context);
  const finish = resolvePageSetupBound(options.timescaleFinish, "finish", context);
  if (!start && !finish) return null;
  return { start, finish };
}

/** Where a band starts from the paper edge when the user has not moved it (mm). */
export const DEFAULT_PAGE_SETUP_MARGIN_BAND_OFFSET = 5;

/**
 * The band the dialog starts from when no band is stored: one section with nothing in it, so the
 * tab opens on the state that prints nothing. The side only matters for the option list
 * (`PAGE_SETUP_HEADER_INCLUDE_ON` versus `PAGE_SETUP_FOOTER_INCLUDE_ON`), not for these values.
 */
export function defaultPageSetupBand(): PageSetupBand {
  return {
    sections: 1,
    includeOn: "all-pages",
    heightIn: 0.5,
    subjects: ["none"],
    dividerLines: false,
    offsetMm: DEFAULT_PAGE_SETUP_MARGIN_BAND_OFFSET,
  };
}

/** The attributes the print pass keys its band rules on, shared with the stylesheet and the witness. */
export const PAGE_SETUP_BAND_ATTRIBUTE = "data-cubi-print-band";
export const PAGE_SETUP_BAND_FLOW_ATTRIBUTE = "data-cubi-print-flow";
export const PAGE_SETUP_BAND_SELECTOR = `[${PAGE_SETUP_BAND_ATTRIBUTE}]`;
export const PAGE_SETUP_BAND_CLASS = "cp-print-band";

/** The selector one band answers to, in the stylesheet, the injected rule and the witness alike. */
export function pageSetupBandSelector(kind: PageSetupBandKind): string {
  return `[${PAGE_SETUP_BAND_ATTRIBUTE}="${kind}"]`;
}

/**
 * A band only belongs on the paper if at least one of its sections says something. This is the one
 * test every consumer uses - the CSS writer, the node builder and the dialog's read-out - so a band
 * that cannot change the printed page cannot quietly become a control that looks like it does.
 */
export function pageSetupBandHasContent(band: PageSetupBand | undefined): boolean {
  if (!band) return false;
  return band.subjects.some((subject) => subject !== "none");
}

/** Which pages a band appears on, in the words the dialog and the witness both read. */
export function formatPageSetupBandLabel(band: PageSetupBand | undefined, kind: PageSetupBandKind): string {
  if (!pageSetupBandHasContent(band)) return "none";
  const named = (band as PageSetupBand).subjects.filter((subject) => subject !== "none").length;
  const pages = band?.includeOn === "first-page" ? "first page" : band?.includeOn === "last-page" ? "last page" : "every page";
  return `${kind === "header" ? "header" : "footer"} · ${band?.sections} section${band?.sections === 1 ? "" : "s"} · ${named} printed · ${pages} · ${band?.heightIn}"`;
}

/** The heights the Height select offers: Help's inches, in the steps the dialog lists. */
export function pageSetupBandHeightOptions(): number[] {
  const steps: number[] = [];
  for (let value = PAGE_SETUP_BAND_HEIGHT_LIMITS.min; value <= PAGE_SETUP_BAND_HEIGHT_LIMITS.max + 1e-9; value += PAGE_SETUP_BAND_HEIGHT_STEP_IN) {
    steps.push(Math.round(value * 100) / 100);
  }
  return steps;
}

/**
 * Where a band actually sits on the sheet, in millimetres from the paper edge, next to the edge the
 * printed text starts at. Help keeps these two numbers apart on purpose ("Top: … not including the
 * header", `:33103-33104`), so a user can set a header that reaches into the text area; the geometry
 * is reported rather than silently repaired, and the dialog says so on the tab that set it.
 */
export function pageSetupBandGeometry(
  kind: PageSetupBandKind,
  band: PageSetupBand | undefined,
  margins: PageSetup["margins"],
): { startMm: number; endMm: number; textEdgeMm: number; overlaps: boolean } | null {
  if (!band) return null;
  const heightMm = band.heightIn * PAGE_SETUP_IN_TO_MM;
  const endMm = band.offsetMm + heightMm;
  const textEdgeMm = kind === "header" ? margins.top : margins.bottom;
  return {
    startMm: Math.round(band.offsetMm * 10) / 10,
    endMm: Math.round(endMm * 10) / 10,
    textEdgeMm,
    overlaps: endMm > textEdgeMm,
  };
}

/**
 * The line that says what the band will do, on the tab that authors it. Every number in it is one the
 * model holds, and a band with nothing chosen in it is named as printing nothing rather than left out.
 */
export function formatPageSetupBandReadout(
  kind: PageSetupBandKind,
  band: PageSetupBand | undefined,
  margins: PageSetup["margins"],
): string {
  if (!pageSetupBandHasContent(band)) return "prints nothing";
  const geometry = pageSetupBandGeometry(kind, band, margins);
  const span = geometry ? ` · ${geometry.startMm}–${geometry.endMm} mm from the ${kind === "header" ? "top" : "bottom"} edge` : "";
  const clash = geometry?.overlaps ? ` · crosses the ${kind === "header" ? "top" : "bottom"} margin at ${geometry.textEdgeMm} mm` : "";
  return `${formatPageSetupBandLabel(band, kind)}${span}${clash}`;
}

/**
 * The tabs Help's dialog has. Help p.111 lists five (`:33748-33753`): Page, Margins, Header, Footer
 * and "Options tab - Page Setup dialog box (not available for Reports)". Every control on all five
 * has a print effect; the Options tab is absent from the dialog when the surface being printed is a
 * Report, which is the one availability rule Help states for a whole tab.
 */
export const PAGE_SETUP_TABS = ["page", "margins", "header", "footer", "options"] as const;
export type PageSetupTab = (typeof PAGE_SETUP_TABS)[number];

export function isPageSetupTab(value: unknown): value is PageSetupTab {
  return typeof value === "string" && (PAGE_SETUP_TABS as readonly string[]).includes(value);
}

/** Which of the two band tabs a name belongs to, or null when it is not a band tab. */
export function pageSetupBandKindOf(tab: PageSetupTab): PageSetupBandKind | null {
  return tab === "header" || tab === "footer" ? tab : null;
}

/** The page choices the Header tab offers, and the ones the Footer tab offers (`:32471`, `:31597`). */
export function pageSetupIncludeOnOptions(kind: PageSetupBandKind): readonly PageSetupIncludeOn[] {
  return kind === "header" ? PAGE_SETUP_HEADER_INCLUDE_ON : PAGE_SETUP_FOOTER_INCLUDE_ON;
}

/**
 * The shipped scaling, held as the percent branch rather than as the union: normal size is the
 * one mode that has a number a reader can name without narrowing, and the dialog and the form
 * reader both fall back to it.
 */
export const DEFAULT_PAGE_SETUP_SCALING: Extract<PageSetupScaling, { mode: "percent" }> = {
  mode: "percent",
  percent: 100,
};

export const DEFAULT_PAGE_SETUP: PageSetup = {
  size: "A4",
  orientation: "landscape",
  margins: { top: 10, right: 10, bottom: 10, left: 10 },
  scaling: DEFAULT_PAGE_SETUP_SCALING,
};

/** The marker the injected element carries, so re-applying replaces it. */
export const PAGE_SETUP_STYLE_MARKER = "cubi-page-setup";

export function pageSetupStorageKey(userId: string, projectId: string): string {
  return `${WORKSPACE_PAGE_SETUP_STORAGE_PREFIX}:${userId || "anon"}:${projectId || "none"}`;
}

function wholeMargin(value: unknown): number | null {
  const numeric = typeof value === "number" ? value : Number(typeof value === "string" ? value.trim() : Number.NaN);
  if (!Number.isInteger(numeric)) return null;
  if (numeric < PAGE_SETUP_MARGIN_LIMITS.min || numeric > PAGE_SETUP_MARGIN_LIMITS.max) return null;
  return numeric;
}

function wholeInRange(value: unknown, limits: { min: number; max: number }): number | null {
  const numeric = typeof value === "number" ? value : Number(typeof value === "string" ? value.trim() : Number.NaN);
  if (!Number.isInteger(numeric)) return null;
  if (numeric < limits.min || numeric > limits.max) return null;
  return numeric;
}

/**
 * A scaling block that is simply absent is the v1 record this module shipped before Help's Scaling
 * group was built, and that record meant "print at normal size" - so it reads back as exactly that
 * instead of throwing away the paper and margins the user did set. A block that is present but
 * malformed fails the whole record closed, the same way an edge does.
 */
function parseScaling(raw: unknown): PageSetupScaling | "absent" | null {
  if (raw === undefined || raw === null) return "absent";
  if (typeof raw !== "object") return null;
  const scaling = raw as Record<string, unknown>;
  if (scaling.mode === "percent") {
    const percent = wholeInRange(scaling.percent, PAGE_SETUP_PERCENT_LIMITS);
    return percent === null ? null : { mode: "percent", percent };
  }
  if (scaling.mode === "fit-pages") {
    const wide = wholeInRange(scaling.wide, PAGE_SETUP_PAGE_LIMITS);
    const tall = wholeInRange(scaling.tall, PAGE_SETUP_PAGE_LIMITS);
    if (wide === null || tall === null) return null;
    return { mode: "fit-pages", wide, tall };
  }
  if (scaling.mode === "fit-timescale") {
    const wide = wholeInRange(scaling.wide, PAGE_SETUP_PAGE_LIMITS);
    return wide === null ? null : { mode: "fit-timescale", wide };
  }
  return null;
}

/** Help's height is a selection of inch values, so a number off the steps is not a height. */
function bandHeightIn(value: unknown): number | null {
  const numeric = typeof value === "number" ? value : Number(typeof value === "string" ? value.trim() : Number.NaN);
  if (!Number.isFinite(numeric)) return null;
  if (numeric < PAGE_SETUP_BAND_HEIGHT_LIMITS.min || numeric > PAGE_SETUP_BAND_HEIGHT_LIMITS.max) return null;
  const steps = numeric / PAGE_SETUP_BAND_HEIGHT_STEP_IN;
  if (Math.abs(steps - Math.round(steps)) > 1e-9) return null;
  return Math.round(numeric * 100) / 100;
}

/**
 * One band, read the same fail-closed way as the rest of the record: a section count that does not
 * match the number of subjects, a page choice the side does not offer, or a height off the inch
 * steps rejects the whole stored setup rather than printing a half-parsed band. An absent block is
 * not a defect - it is a record written before this tab existed, and it means no band.
 */
function parseBand(raw: unknown, kind: PageSetupBandKind): PageSetupBand | "absent" | null {
  if (raw === undefined || raw === null) return "absent";
  if (typeof raw !== "object") return null;
  const band = raw as Record<string, unknown>;
  const sections = (PAGE_SETUP_SECTION_COUNTS as readonly number[]).includes(Number(band.sections))
    ? (Number(band.sections) as PageSetupSectionCount)
    : null;
  if (sections === null) return null;
  const allowed = pageSetupIncludeOnOptions(kind);
  if (typeof band.includeOn !== "string" || !(allowed as readonly string[]).includes(band.includeOn)) return null;
  const heightIn = bandHeightIn(band.heightIn);
  if (heightIn === null) return null;
  if (!Array.isArray(band.subjects) || band.subjects.length !== sections) return null;
  const subjects: PageSetupBandSubject[] = [];
  for (const subject of band.subjects) {
    if (typeof subject !== "string" || !(PAGE_SETUP_BAND_SUBJECTS as readonly string[]).includes(subject)) return null;
    subjects.push(subject as PageSetupBandSubject);
  }
  if (typeof band.dividerLines !== "boolean") return null;
  const offsetMm = wholeMargin(band.offsetMm);
  if (offsetMm === null) return null;
  return { sections, includeOn: band.includeOn as PageSetupIncludeOn, heightIn, subjects, dividerLines: band.dividerLines, offsetMm };
}

/** One Options tab bound, read fail-closed: a kind that is not one of Help's, or a custom kind with no real day, is not a bound. */
function parseOptionsDate(raw: unknown): PageSetupOptionsDate | "absent" | null {
  if (raw === undefined || raw === null) return "absent";
  if (typeof raw !== "object") return null;
  const bound = raw as Record<string, unknown>;
  if (typeof bound.kind !== "string" || !(PAGE_SETUP_OPTIONS_DATE_KINDS as readonly string[]).includes(bound.kind)) return null;
  const kind = bound.kind as PageSetupOptionsDateKind;
  if (kind === "custom") {
    return isPageSetupIsoDay(bound.date) ? { kind, date: bound.date } : null;
  }
  // A named kind carries no day of its own; a drifted record that stores one is not this contract.
  if (bound.date !== undefined && bound.date !== null) return null;
  return { kind };
}

/**
 * The Options block, read the same fail-closed way as the bands: a drifted key or a value that is
 * not one of the contract's rejects the whole stored setup rather than printing half a record. An
 * absent block is a record written before this tab existed and means the shipped defaults. The
 * print block is a partial record by design - only the keys the user moved are stored - so a missing
 * key is a shipped mark, not a defect.
 */
function parseOptions(raw: unknown): PageSetupOptions | "absent" | null {
  if (raw === undefined || raw === null) return "absent";
  if (typeof raw !== "object") return null;
  const options = raw as Record<string, unknown>;
  const start = parseOptionsDate(options.timescaleStart);
  if (start === null) return null;
  const finish = parseOptionsDate(options.timescaleFinish);
  if (finish === null) return null;
  const print: Partial<Record<PageSetupPrintKey, boolean>> = {};
  if (options.print !== undefined && options.print !== null) {
    if (typeof options.print !== "object") return null;
    const stored = options.print as Record<string, unknown>;
    for (const [key, value] of Object.entries(stored)) {
      if (!(PAGE_SETUP_PRINT_KEYS as readonly string[]).includes(key)) return null;
      if (typeof value !== "boolean") return null;
      print[key as PageSetupPrintKey] = value;
    }
  }
  if (options.breakPageEveryGroup !== undefined && options.breakPageEveryGroup !== null && typeof options.breakPageEveryGroup !== "boolean") {
    return null;
  }
  const parsed: PageSetupOptions = {};
  if (start !== "absent") parsed.timescaleStart = start;
  if (finish !== "absent") parsed.timescaleFinish = finish;
  if (Object.keys(print).length) parsed.print = print;
  if (typeof options.breakPageEveryGroup === "boolean") parsed.breakPageEveryGroup = options.breakPageEveryGroup;
  return parsed;
}

/** Fail closed: a malformed or drifted stored value yields null, never a guess. */
export function parsePageSetup(value: unknown): PageSetup | null {
  if (typeof value !== "object" || value === null) return null;
  const raw = value as Record<string, unknown>;
  const size = raw.size;
  const orientation = raw.orientation;
  if (typeof size !== "string" || !PAGE_SETUP_SIZES.includes(size as PageSetupSize)) return null;
  if (typeof orientation !== "string" || !PAGE_SETUP_ORIENTATIONS.includes(orientation as PageSetupOrientation)) {
    return null;
  }
  const margins = raw.margins;
  if (typeof margins !== "object" || margins === null) return null;
  const edges = margins as Record<string, unknown>;
  const top = wholeMargin(edges.top);
  const right = wholeMargin(edges.right);
  const bottom = wholeMargin(edges.bottom);
  const left = wholeMargin(edges.left);
  if (top === null || right === null || bottom === null || left === null) return null;
  const scaling = parseScaling(raw.scaling);
  if (scaling === null) return null;
  const header = parseBand(raw.header, "header");
  if (header === null) return null;
  const footer = parseBand(raw.footer, "footer");
  if (footer === null) return null;
  const options = parseOptions(raw.options);
  if (options === null) return null;
  const setup: PageSetup = {
    size: size as PageSetupSize,
    orientation: orientation as PageSetupOrientation,
    margins: { top, right, bottom, left },
    scaling: scaling === "absent" ? { ...DEFAULT_PAGE_SETUP_SCALING } : scaling,
  };
  // A record written before the Header/Footer tabs existed reads back as the same record, keys and
  // all: an absent band stays absent rather than becoming an empty object the storage then grows.
  if (header !== "absent") setup.header = header;
  if (footer !== "absent") setup.footer = footer;
  if (options !== "absent") setup.options = options;
  return setup;
}

export function readPageSetup(
  userId: string,
  projectId: string,
  storage?: PreferenceStorage | null,
): PageSetup {
  const raw = readStoredValue(pageSetupStorageKey(userId, projectId), storage);
  if (!raw) return DEFAULT_PAGE_SETUP;
  try {
    return parsePageSetup(JSON.parse(raw)) ?? DEFAULT_PAGE_SETUP;
  } catch {
    return DEFAULT_PAGE_SETUP;
  }
}

export function writePageSetup(
  userId: string,
  projectId: string,
  setup: PageSetup,
  storage?: PreferenceStorage | null,
): void {
  writeStoredValue(pageSetupStorageKey(userId, projectId), JSON.stringify(setup), storage);
}

/** A zoom the print pass can actually use, or null when the number is not one. */
function usableZoom(value: unknown): number | null {
  const numeric = typeof value === "number" ? value : Number(typeof value === "string" ? value : Number.NaN);
  if (!Number.isFinite(numeric) || numeric <= 0) return null;
  return Math.round(numeric * 100) / 100;
}

/** Trims a length to the precision CSS needs, so a rule says 0.5in and not 0.5000000000000001in. */
function cssNumber(value: number): string {
  return String(Math.round(value * 100) / 100);
}

/** How a band is placed: repeated on every sheet, or in the flow so it lands on one sheet. */
export type PageSetupBandFlow = "fixed" | "flow";

export function pageSetupBandFlow(band: PageSetupBand): PageSetupBandFlow {
  return band.includeOn === "all-pages" ? "fixed" : "flow";
}

/**
 * The rules one band writes, or nothing when it has no content to print. Both placements honour the
 * two numbers Help gives: the height is the strip's own (`:32472`, `:31598`, in inches), and the
 * distance from the paper edge is the Margins tab's "Header:"/"Footer:" value (`:33105`, `:33124`).
 * A repeated band is `position: fixed`, which the print pass paints on every sheet, so its distance
 * is measured from the page edge directly. A single-sheet band is in the flow instead - it has to be,
 * because a fixed element repeats and Help's report band appears on one page only - and the same
 * distance is reached by pulling it through the page margin: `margin-top: offset - top`, which is
 * negative when the band sits closer to the edge than the content does. Side to side the band keeps
 * the printed column's own width, so a header never runs past the text under it.
 */
export function pageSetupBandCss(
  kind: PageSetupBandKind,
  band: PageSetupBand | undefined,
  margins: PageSetup["margins"],
): string[] {
  if (!pageSetupBandHasContent(band)) return [];
  const active = band as PageSetupBand;
  const selector = pageSetupBandSelector(kind);
  const height = `height: ${cssNumber(active.heightIn)}in;`;
  if (pageSetupBandFlow(active) === "fixed") {
    const edge = kind === "header" ? "top" : "bottom";
    return [
      `  ${selector} { display: flex; position: fixed; ${edge}: ${cssNumber(active.offsetMm)}mm; left: ${cssNumber(margins.left)}mm; right: ${cssNumber(margins.right)}mm; ${height} }`,
    ];
  }
  const through = kind === "header"
    ? active.offsetMm - margins.top
    : active.offsetMm - margins.bottom;
  const edge = kind === "header" ? "margin-top" : "margin-bottom";
  return [
    `  ${selector} { display: flex; position: static; ${edge}: ${cssNumber(through)}mm; ${height} }`,
  ];
}

/**
 * The rules the print pass reads. `@page` is written later in the document than the linked
 * stylesheet, so an equal-specificity rule wins for the print pass, and the fixed header keeps the
 * active window named on the paper. Scaling is a second rule because `zoom` is not an `@page`
 * property: it resizes the printed subtree inside the page the `@page` rule declares. A caller that
 * has resolved a fit mode against measured content passes that number; a caller writing the rule for
 * a document it cannot measure (the downloaded report) leaves it out and gets the declared percent.
 * A zoom of 100 writes nothing, so the untouched contract stays the byte-identical rule the report
 * reader (`scenario-difference-report.ts`'s `parsePageSetupCss`) already parses. The band rules ride
 * after the zoom rule and, like it, are only written when the user has actually asked for something:
 * a setup with no band content produces the same bytes as before the Header and Footer tabs existed,
 * and a band deliberately sits outside the zoomed subtree so scaling the layout never resizes it.
 */
export function pageSetupCss(
  setup: PageSetup,
  zoomPercent?: number | null,
  zoomTarget: string = PAGE_SETUP_PRINT_TARGET,
): string {
  const { top, right, bottom, left } = setup.margins;
  const lines = [
    "@media print {",
    `  @page { size: ${setup.size} ${setup.orientation}; margin: ${top}mm ${right}mm ${bottom}mm ${left}mm; }`,
  ];
  const declared = setup.scaling.mode === "percent" ? setup.scaling.percent : null;
  const zoom = usableZoom(zoomPercent) ?? usableZoom(declared);
  if (zoom !== null && zoom !== 100) {
    lines.push(`  ${zoomTarget} { zoom: ${zoom}%; }`);
  }
  for (const kind of PAGE_SETUP_BANDS) {
    lines.push(...pageSetupBandCss(kind, setup[kind], setup.margins));
  }
  lines.push("}");
  return lines.join("\n");
}

/** The size the printed subtree occupies before the page breaks it up. */
export type PrintContentSize = { widthPx: number; heightPx: number };

export type ResolvedPrintZoom = { percent: number; basis: string };

function clampPercent(value: number): number {
  const bounded = Math.min(PAGE_SETUP_PERCENT_LIMITS.max, Math.max(PAGE_SETUP_PERCENT_LIMITS.min, value));
  return Math.round(bounded * 100) / 100;
}

/**
 * Help's Scaling group turned into one number. "Adjust to % normal size" is the declared value.
 * "Fit to Pages) wide by tall" and "Fit timescale to page(s) wide" are page counts, so they are
 * resolved against what fits on the paper: the content box is the selected sheet minus the selected
 * margins, and the zoom is what makes the measured content span that many boxes. A fit mode with
 * nothing measured yet resolves to normal size and says so rather than inventing a percentage, and
 * `fit-timescale` resolves to normal size for a report because Help marks that option "not
 * available for Reports" (`pages.txt:33775`).
 */
export function resolvePrintZoom(
  setup: PageSetup,
  content: PrintContentSize | null,
  surface: "layout" | "report" = "layout",
): ResolvedPrintZoom {
  const scaling = setup.scaling;
  if (scaling.mode === "percent") {
    return { percent: scaling.percent, basis: "declared" };
  }
  if (scaling.mode === "fit-timescale" && surface === "report") {
    return { percent: 100, basis: "help:fit-timescale-not-for-reports" };
  }
  const page = paperSizeDimensions(setup.size, setup.orientation);
  const widthPx = content?.widthPx ?? 0;
  const heightPx = content?.heightPx ?? 0;
  if (!page || widthPx <= 0) return { percent: 100, basis: "unmeasured" };
  const boxWidthPx = (page.widthMm - setup.margins.left - setup.margins.right) * PAGE_SETUP_MM_TO_PX;
  const boxHeightPx = (page.heightMm - setup.margins.top - setup.margins.bottom) * PAGE_SETUP_MM_TO_PX;
  if (boxWidthPx <= 0 || boxHeightPx <= 0) return { percent: 100, basis: "page-box-closed" };
  if (scaling.mode === "fit-pages") {
    if (heightPx <= 0) return { percent: 100, basis: "unmeasured" };
    const percent = Math.min((boxWidthPx * scaling.wide) / widthPx, (boxHeightPx * scaling.tall) / heightPx) * 100;
    return {
      percent: clampPercent(percent),
      basis: `fit ${scaling.wide}x${scaling.tall} over ${Math.round(widthPx)}x${Math.round(heightPx)}px`,
    };
  }
  const percent = ((boxWidthPx * scaling.wide) / widthPx) * 100;
  return { percent: clampPercent(percent), basis: `fit timescale ${scaling.wide} wide over ${Math.round(widthPx)}px` };
}

/**
 * What the print surface currently measures. A node that has not been laid out (a test, a
 * detached document) yields null so the fit modes report "unmeasured" instead of a number.
 */
export function measurePrintSurface(doc: Document | null): PrintContentSize | null {
  if (!doc?.querySelector) return null;
  const surface = doc.querySelector<HTMLElement>(PAGE_SETUP_PRINT_TARGET);
  if (!surface) return null;
  const widthPx = surface.scrollWidth || surface.offsetWidth || 0;
  const heightPx = surface.scrollHeight || surface.offsetHeight || 0;
  if (widthPx <= 0 || heightPx <= 0) return null;
  return { widthPx, heightPx };
}

/**
 * The text each subject area resolves to, supplied by the caller that owns the state. A subject with
 * no value prints as an empty section rather than as an invented one, so the module never claims a
 * project name or a Data Date the application has not read yet.
 */
export type PageSetupBandValues = Partial<Record<PageSetupBandSubject, string>>;

/**
 * The band element for one side, or null when there is nothing to print. The sections are real nodes
 * because Help's band is a row of them with rules between ("Show Section Divider Lines", `:32474`),
 * and a rule between two pieces of text is not something a generated string can draw. The text goes
 * in through `textContent`, so a project name containing markup cannot become markup in the printed
 * page.
 */
export function pageSetupBandMarkup(
  doc: Pick<Document, "createElement">,
  kind: PageSetupBandKind,
  band: PageSetupBand | undefined,
  values: PageSetupBandValues,
): HTMLElement | null {
  if (!pageSetupBandHasContent(band) || typeof doc.createElement !== "function") return null;
  const active = band as PageSetupBand;
  const node = doc.createElement("div");
  node.className = `${PAGE_SETUP_BAND_CLASS} cp-print-band-${kind}`;
  node.setAttribute(PAGE_SETUP_BAND_ATTRIBUTE, kind);
  node.setAttribute(PAGE_SETUP_BAND_FLOW_ATTRIBUTE, pageSetupBandFlow(active));
  node.setAttribute("data-cubi-print-sections", String(active.sections));
  node.setAttribute("data-cubi-print-dividers", active.dividerLines ? "on" : "off");
  node.setAttribute("data-cubi-print-height-in", String(active.heightIn));
  node.setAttribute("data-cubi-print-offset-mm", String(active.offsetMm));
  for (let index = 0; index < active.sections; index += 1) {
    const section = doc.createElement("span");
    section.className = "cp-print-band-section";
    section.setAttribute("data-cubi-print-section", String(index + 1));
    const subject = active.subjects[index] ?? "none";
    section.setAttribute("data-cubi-print-subject", subject);
    section.textContent = subject === "none" ? "" : values[subject] ?? "";
    node.appendChild(section);
  }
  return node;
}

/**
 * Puts the two bands where the print pass can find them: in `document.body`, outside the shell host.
 * That placement is deliberate. The desktop shell rewrites its own host on every layout repaint, and
 * CB-29 had to fix exactly that class of defect for the Page Setup dialog - a node the shell rebuilds
 * is a node that can vanish between the press and the print. Bands in the body survive the repaint,
 * and a band the user cleared is taken out here so the next print cannot still carry it.
 */
export function applyPageSetupBands(
  setup: PageSetup,
  doc: Document | null,
  values: PageSetupBandValues = {},
): { header: boolean; footer: boolean } {
  const result = { header: false, footer: false };
  const body = doc?.body;
  if (!body || typeof body.querySelector !== "function" || typeof doc.createElement !== "function") return result;
  const direction = doc.documentElement?.getAttribute?.("dir") ?? null;
  for (const kind of PAGE_SETUP_BANDS) {
    const selector = pageSetupBandSelector(kind);
    const node = pageSetupBandMarkup(doc, kind, setup[kind], values);
    body.querySelector(selector)?.remove();
    if (!node) continue;
    if (direction) node.setAttribute("dir", direction);
    result[kind] = true;
    if (kind === "header") body.insertBefore(node, body.firstChild);
    else body.appendChild(node);
  }
  return result;
}

/**
 * Upserts the print rules into the document; a null document (tests, SSR) is a no-op. The resolved
 * zoom travels on the element as data attributes because it is a decision the page made from a
 * measurement, and a witness has to read both the number and the reason for it rather than
 * re-deriving one from a stylesheet string. Passing `bandValues` also writes the Header/Footer bands
 * themselves (`:32468`, `:31594`); leaving it out keeps the older call sites - the downloaded report,
 * a unit run - on the page contract alone.
 */
export function applyPageSetup(
  setup: PageSetup,
  doc: Document | null = typeof document === "undefined" ? null : document,
  content?: PrintContentSize | null,
  bandValues?: PageSetupBandValues,
): string {
  const measured = content === undefined ? measurePrintSurface(doc) : content;
  const zoom = resolvePrintZoom(setup, measured);
  const css = pageSetupCss(setup, zoom.percent);
  if (!doc?.head) return css;
  if (bandValues) applyPageSetupBands(setup, doc, bandValues);
  const stamp = (element: HTMLStyleElement) => {
    element.dataset.cubiPageSetupZoom = String(zoom.percent);
    element.dataset.cubiPageSetupBasis = zoom.basis;
    element.dataset.cubiPageSetupMode = setup.scaling.mode;
    element.dataset.cubiPageSetupHeader = pageSetupBandHasContent(setup.header) ? "on" : "off";
    element.dataset.cubiPageSetupFooter = pageSetupBandHasContent(setup.footer) ? "on" : "off";
  };
  const existing = doc.head.querySelector<HTMLStyleElement>(`style[data-${PAGE_SETUP_STYLE_MARKER}]`);
  if (existing) {
    existing.textContent = css;
    stamp(existing);
    return css;
  }
  const style = doc.createElement("style");
  style.setAttribute(`data-${PAGE_SETUP_STYLE_MARKER}`, "true");
  style.textContent = css;
  stamp(style);
  doc.head.appendChild(style);
  return css;
}

const MM_SUFFIX = "mm";

function marginField(value: FormDataEntryValue | null, fallback: number): number {
  const parsed = wholeMargin(value);
  return parsed === null ? fallback : parsed;
}

function numberField(value: FormDataEntryValue | null, limits: { min: number; max: number }, fallback: number): number {
  const parsed = wholeInRange(value, limits);
  return parsed === null ? fallback : parsed;
}

/** A band that says nothing and changes nothing is not stored, so an untouched dialog keeps its record. */
export function isDefaultPageSetupBand(band: PageSetupBand): boolean {
  const fallback = defaultPageSetupBand();
  return band.sections === fallback.sections
    && band.includeOn === fallback.includeOn
    && band.heightIn === fallback.heightIn
    && band.dividerLines === fallback.dividerLines
    && band.offsetMm === fallback.offsetMm
    && band.subjects.every((subject) => subject === "none");
}

/**
 * Options that move nothing are not stored either. A key that is present but holds its shipped mark
 * counts as untouched, and a bound that is null or absent is the unbounded range - so a dialog whose
 * every control sits at the shipped position cannot grow the record by a single key.
 */
export function isDefaultPageSetupOptions(options: PageSetupOptions): boolean {
  if (options.timescaleStart !== undefined && options.timescaleStart !== null) return false;
  if (options.timescaleFinish !== undefined && options.timescaleFinish !== null) return false;
  if (options.breakPageEveryGroup) return false;
  for (const key of PAGE_SETUP_PRINT_KEYS) {
    const value = options.print?.[key];
    if (typeof value === "boolean" && value !== PAGE_SETUP_PRINT_DEFAULTS[key]) return false;
  }
  return true;
}

/** The form field names the Options tab submits, named the way the rest of the dialog names its fields. */
function optionsFieldName(field: string): string {
  return `pageSetup${field}`;
}

/**
 * One Options tab read back. The tri-state rule the rest of the dialog follows carries here with one
 * extra wrinkle: a control the current view does not make available is rendered disabled, submits
 * nothing, and therefore KEEPS its stored value - clearing the Gantt in a Gantt layout and then
 * switching to a table-only layout must not silently write the choice away. A bound that is explicitly
 * cleared submits the empty type and stores null; a custom type with no real day keeps the stored
 * bound, because a half-filled date is not a choice.
 */
function readOptionsForm(
  data: FormData,
  previous: PageSetupOptions | undefined,
): PageSetupOptions {
  const base = previous ?? {};
  const readBound = (side: "Start" | "Finish"): PageSetupOptionsDate | null | undefined => {
    const raw = data.get(optionsFieldName(`Timescale${side}Kind`));
    if (raw === null) return undefined;
    const value = typeof raw === "string" ? raw.trim() : "";
    if (value === "") return null;
    if (!(PAGE_SETUP_OPTIONS_DATE_KINDS as readonly string[]).includes(value)) return undefined;
    const kind = value as PageSetupOptionsDateKind;
    if (kind !== "custom") return { kind };
    const dateRaw = data.get(optionsFieldName(`Timescale${side}Date`));
    const date = typeof dateRaw === "string" ? dateRaw.trim() : "";
    return isPageSetupIsoDay(date) ? { kind, date } : undefined;
  };
  const result: PageSetupOptions = {};
  const start = readBound("Start");
  if (start !== undefined) result.timescaleStart = start;
  else if (base.timescaleStart !== undefined) result.timescaleStart = base.timescaleStart;
  const finish = readBound("Finish");
  if (finish !== undefined) result.timescaleFinish = finish;
  else if (base.timescaleFinish !== undefined) result.timescaleFinish = base.timescaleFinish;
  const print: Partial<Record<PageSetupPrintKey, boolean>> = { ...(base.print ?? {}) };
  let printMoved = Object.keys(print).length > 0;
  for (const key of PAGE_SETUP_PRINT_KEYS) {
    // The dialog pairs every checkbox with the hidden "off" input an unticked box needs to submit
    // anything (the CB-30 reader lesson), so a ticked box puts ["off", "on"] on the field and only
    // `getAll` can tell it from an unticked one. An empty answer is the disabled control that
    // submits nothing and must leave the stored value alone.
    const values = data
      .getAll(optionsFieldName(`Print${key[0].toUpperCase()}${key.slice(1)}`))
      .filter((value): value is string => typeof value === "string");
    if (!values.length) continue;
    print[key] = values.some((value) => value.trim() === "on");
    printMoved = true;
  }
  if (printMoved) result.print = print;
  const breakValues = data
    .getAll(optionsFieldName("BreakPageEveryGroup"))
    .filter((value): value is string => typeof value === "string");
  if (breakValues.length) {
    result.breakPageEveryGroup = breakValues.some((value) => value.trim() === "on");
  } else if (base.breakPageEveryGroup !== undefined) {
    result.breakPageEveryGroup = base.breakPageEveryGroup;
  }
  return result;
}

/** The form field a band control submits, named the way the rest of the dialog names its fields. */
function bandFieldName(kind: PageSetupBandKind, field: string): string {
  const side = kind === "header" ? "Header" : "Footer";
  return `pageSetup${side}${field}`;
}

/**
 * One band tab read back. Every field keeps the stored value when the submitted one is not a choice
 * the dialog offers - the same rule the paper and the scaling follow, so a tampered or half-filled
 * form cannot write a band the print pass would drop. The subject areas past the section count the
 * user selected are not read at all: the dialog disables them for exactly that reason.
 */
function readBandForm(
  data: FormData,
  kind: PageSetupBandKind,
  previous: PageSetupBand | undefined,
): PageSetupBand {
  const base = previous ?? defaultPageSetupBand();
  const text = (field: string): string | null => {
    const value = data.get(bandFieldName(kind, field));
    return typeof value === "string" && value.trim() ? value.trim() : null;
  };
  const oneOf = <T extends string>(field: string, allowed: readonly T[], fallback: T): T => {
    const value = text(field);
    return value && (allowed as readonly string[]).includes(value) ? (value as T) : fallback;
  };
  const rawSections = Number(text("Sections"));
  const sections = (PAGE_SETUP_SECTION_COUNTS as readonly number[]).includes(rawSections)
    ? (rawSections as PageSetupSectionCount)
    : base.sections;
  const subjects: PageSetupBandSubject[] = [];
  for (let index = 1; index <= sections; index += 1) {
    subjects.push(oneOf(`Subject${index}`, PAGE_SETUP_BAND_SUBJECTS, base.subjects[index - 1] ?? "none"));
  }
  // Help's "Show Section Divider Lines" (`pages.txt:32474`, `:31600`) is a checkbox, and the dialog
  // gives it the hidden-input pair a checkbox needs to submit anything when unticked. Both carry the
  // same name, so a ticked box puts TWO values on the field: the hidden "off" first, because that is
  // the markup order, and the checkbox "on" after. `data.get()` answers the first of them, which means
  // the box could be ticked forever and the band would still print `data-cubi-print-dividers="off"` -
  // a control whose tab preview moves and whose printed sheet never does. `getAll` is the only reading
  // that tells the two states apart, and it is what the other multi-value dialog fields already use.
  const dividerValues = data
    .getAll(bandFieldName(kind, "Dividers"))
    .filter((value): value is string => typeof value === "string");
  return {
    sections,
    includeOn: oneOf("IncludeOn", pageSetupIncludeOnOptions(kind), base.includeOn),
    heightIn: bandHeightIn(text("HeightIn")) ?? base.heightIn,
    subjects,
    dividerLines: dividerValues.length
      ? dividerValues.some((value) => value.trim() === "on")
      : base.dividerLines,
    offsetMm: wholeMargin(text("OffsetMm")) ?? base.offsetMm,
  };
}

/**
 * Reads the Page Setup form. Unknown paper names, orientations or scaling values keep the current
 * value instead of writing a rule the browser would drop, so the dialog can never put the document
 * into a state where printing silently reverts. Each mode carries its own field, so switching the
 * radio cannot let the values of the modes that are not selected overwrite the one that is. The two
 * band tabs are read by the same rule (`readBandForm`), because a Header tab that half-parses would
 * print a strip the user never chose.
 */
export function readPageSetupForm(data: FormData, previous: PageSetup = DEFAULT_PAGE_SETUP): PageSetup {
  const sizeRaw = String(data.get("pageSetupSize") ?? previous.size);
  const orientationRaw = String(data.get("pageSetupOrientation") ?? previous.orientation);
  const size = (PAGE_SETUP_SIZES as readonly string[]).includes(sizeRaw)
    ? (sizeRaw as PageSetupSize)
    : previous.size;
  const orientation = (PAGE_SETUP_ORIENTATIONS as readonly string[]).includes(orientationRaw)
    ? (orientationRaw as PageSetupOrientation)
    : previous.orientation;
  const modeRaw = String(data.get("pageSetupScalingMode") ?? previous.scaling.mode);
  const mode = (PAGE_SETUP_SCALING_MODES as readonly string[]).includes(modeRaw)
    ? (modeRaw as PageSetupScalingMode)
    : previous.scaling.mode;
  const keep = <K extends PageSetupScaling["mode"]>(active: K) =>
    previous.scaling.mode === active ? (previous.scaling as Extract<PageSetupScaling, { mode: K }>) : null;
  let scaling: PageSetupScaling;
  if (mode === "fit-pages") {
    const before = keep("fit-pages");
    scaling = {
      mode,
      wide: numberField(data.get("pageSetupFitWide"), PAGE_SETUP_PAGE_LIMITS, before ? before.wide : PAGE_SETUP_PAGE_LIMITS.min),
      tall: numberField(data.get("pageSetupFitTall"), PAGE_SETUP_PAGE_LIMITS, before ? before.tall : PAGE_SETUP_PAGE_LIMITS.min),
    };
  } else if (mode === "fit-timescale") {
    const before = keep("fit-timescale");
    scaling = {
      mode,
      wide: numberField(data.get("pageSetupFitTimescaleWide"), PAGE_SETUP_PAGE_LIMITS, before ? before.wide : PAGE_SETUP_PAGE_LIMITS.min),
    };
  } else {
    const before = keep("percent");
    scaling = {
      mode: "percent",
      percent: numberField(
        data.get("pageSetupScalingPercent"),
        PAGE_SETUP_PERCENT_LIMITS,
        before ? before.percent : DEFAULT_PAGE_SETUP_SCALING.percent,
      ),
    };
  }
  const setup: PageSetup = {
    size,
    orientation,
    scaling,
    margins: {
      top: marginField(data.get("pageSetupMarginTop"), previous.margins.top),
      right: marginField(data.get("pageSetupMarginRight"), previous.margins.right),
      bottom: marginField(data.get("pageSetupMarginBottom"), previous.margins.bottom),
      left: marginField(data.get("pageSetupMarginLeft"), previous.margins.left),
    },
  };
  for (const kind of PAGE_SETUP_BANDS) {
    const band = readBandForm(data, kind, previous[kind]);
    // An untouched band tab leaves the stored record exactly as it was, so opening the dialog and
    // pressing OK on a setup that never asked for a header cannot grow the record by two keys.
    if (!isDefaultPageSetupBand(band)) setup[kind] = band;
  }
  const options = readOptionsForm(data, previous.options);
  if (!isDefaultPageSetupOptions(options)) setup.options = options;
  return setup;
}

/** The one-line description of the scaling, shared by the label helper and the dialog note. */
export function formatPageSetupScalingLabel(scaling: PageSetupScaling): string {
  if (scaling.mode === "percent") return `${scaling.percent}%`;
  if (scaling.mode === "fit-pages") return `fit ${scaling.wide}x${scaling.tall}`;
  return `fit timescale ${scaling.wide}`;
}

/** Label helper shared by the button and the tooltip so both say the same thing. */
export function formatPageSetupLabel(setup: PageSetup): string {
  const { top, right, bottom, left } = setup.margins;
  const scaling = formatPageSetupScalingLabel(setup.scaling);
  return `${setup.size} ${setup.orientation} · ${top}/${right}/${bottom}/${left} ${MM_SUFFIX} · ${scaling}`;
}
