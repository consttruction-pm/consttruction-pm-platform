import { readStoredValue, writeStoredValue, type PreferenceStorage } from "./workspace-preferences.js";

/**
 * Help v26 (p.111, "Page Setup dialog box", `pages.txt:33745-33755`) makes Page Setup the
 * surface that decides how the printed page is laid out before the browser's print dialog is
 * reached, and its Page tab (`:33757-33786`) lists three groups: Orientation ("Portrait: Choose
 * to apply a vertical layout", "Landscape: … horizontal"), Scaling ("Adjust to % normal size",
 * "Fit to Pages) wide by tall", "Fit timescale to page(s) wide: (option not available for
 * Reports)") and Paper Size ("Paper size: Select the size of the paper …", "Width: Displays the
 * width of the selected paper size", "Height: Displays the height of the selected paper size").
 * The Margins tab (`:33101-33110`) owns Top/Left/Right/Bottom and a "Sample: Shows how the
 * selected margins will appear on the printed page", and the dialog's own buttons are "Default:
 * Click to use the default values" and "Apply: Click to see your selections without closing this
 * dialog box" (`:33753-33754`).
 *
 * CUBI prints through `window.print()`, and the page contract a browser honours is the `@page`
 * rule plus whatever the printed subtree is zoomed to, so this module owns exactly those two:
 * paper size, orientation, the four margins and the scaling. Nothing here is a field without an
 * effect - which is also why the Header/Footer tabs (`:32468`, `:31594`) are not modelled yet:
 * they author per-page content ("Include on: Select which pages to apply the header") and a web
 * page cannot vary printed content per page. That gap is recorded in
 * docs/audit/fix-log-commandbar.md, not papered over with a control that changes nothing.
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

export type PageSetup = {
  size: PageSetupSize;
  orientation: PageSetupOrientation;
  margins: { top: number; right: number; bottom: number; left: number };
  scaling: PageSetupScaling;
};

/** The tabs Help's dialog has that this surface implements; the rest are open gaps. */
export const PAGE_SETUP_TABS = ["page", "margins"] as const;
export type PageSetupTab = (typeof PAGE_SETUP_TABS)[number];

export function isPageSetupTab(value: unknown): value is PageSetupTab {
  return typeof value === "string" && (PAGE_SETUP_TABS as readonly string[]).includes(value);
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
  return {
    size: size as PageSetupSize,
    orientation: orientation as PageSetupOrientation,
    margins: { top, right, bottom, left },
    scaling: scaling === "absent" ? { ...DEFAULT_PAGE_SETUP_SCALING } : scaling,
  };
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

/**
 * The rules the print pass reads. `@page` is written later in the document than the linked
 * stylesheet, so an equal-specificity rule wins for the print pass, and the fixed header keeps the
 * active window named on the paper. Scaling is a second rule because `zoom` is not an `@page`
 * property: it resizes the printed subtree inside the page the `@page` rule declares. A caller that
 * has resolved a fit mode against measured content passes that number; a caller writing the rule for
 * a document it cannot measure (the downloaded report) leaves it out and gets the declared percent.
 * A zoom of 100 writes nothing, so the untouched contract stays the byte-identical rule the report
 * reader (`scenario-difference-report.ts`'s `parsePageSetupCss`) already parses.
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
 * Upserts the print rules into the document; a null document (tests, SSR) is a no-op. The resolved
 * zoom travels on the element as data attributes because it is a decision the page made from a
 * measurement, and a witness has to read both the number and the reason for it rather than
 * re-deriving one from a stylesheet string.
 */
export function applyPageSetup(
  setup: PageSetup,
  doc: Document | null = typeof document === "undefined" ? null : document,
  content?: PrintContentSize | null,
): string {
  const measured = content === undefined ? measurePrintSurface(doc) : content;
  const zoom = resolvePrintZoom(setup, measured);
  const css = pageSetupCss(setup, zoom.percent);
  if (!doc?.head) return css;
  const stamp = (element: HTMLStyleElement) => {
    element.dataset.cubiPageSetupZoom = String(zoom.percent);
    element.dataset.cubiPageSetupBasis = zoom.basis;
    element.dataset.cubiPageSetupMode = setup.scaling.mode;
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

/**
 * Reads the Page Setup form. Unknown paper names, orientations or scaling values keep the current
 * value instead of writing a rule the browser would drop, so the dialog can never put the document
 * into a state where printing silently reverts. Each mode carries its own field, so switching the
 * radio cannot let the values of the modes that are not selected overwrite the one that is.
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
  return {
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
