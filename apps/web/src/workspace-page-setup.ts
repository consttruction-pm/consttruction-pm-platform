import { readStoredValue, writeStoredValue, type PreferenceStorage } from "./workspace-preferences.js";

/**
 * Help v26 (p.66 and the Print toolbar) treats Page Setup as the surface that
 * decides how the printed page is laid out before the browser's print dialog is
 * reached. CUBI prints through `window.print()`, and the only page contract a
 * browser honours is the `@page` rule, so this module owns exactly that: paper
 * size, orientation and the four margins, persisted per user and per project and
 * injected as a style element the print pass reads.
 *
 * Help's dialog also carries Header and Footer tabs. Those are not modelled
 * here because no browser prints `@page` margin-box content authored from a web
 * page, so a field that changes nothing on paper would be decoration rather than
 * behaviour. The gap is recorded in docs/audit/fix-log-commandbar.md.
 */

export const WORKSPACE_PAGE_SETUP_STORAGE_PREFIX = "cubi:workspace-page-setup:v1";

/** The names a browser accepts in `@page { size: <name> <direction> }`. */
export const PAGE_SETUP_SIZES = ["A3", "A4", "A5", "Letter", "Legal", "Tabloid"] as const;
export type PageSetupSize = (typeof PAGE_SETUP_SIZES)[number];

export const PAGE_SETUP_ORIENTATIONS = ["portrait", "landscape"] as const;
export type PageSetupOrientation = (typeof PAGE_SETUP_ORIENTATIONS)[number];

/** Same limits the shipped stylesheet uses: A4 landscape with a 10 mm edge. */
export const PAGE_SETUP_MARGIN_LIMITS = { min: 0, max: 60 } as const;

export type PageSetup = {
  size: PageSetupSize;
  orientation: PageSetupOrientation;
  margins: { top: number; right: number; bottom: number; left: number };
};

export const DEFAULT_PAGE_SETUP: PageSetup = {
  size: "A4",
  orientation: "landscape",
  margins: { top: 10, right: 10, bottom: 10, left: 10 },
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
  return { size: size as PageSetupSize, orientation: orientation as PageSetupOrientation, margins: { top, right, bottom, left } };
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

/**
 * The rules the print pass reads. `@page` is written later in the document than
 * the linked stylesheet, so an equal-specificity rule wins for the print pass,
 * and the fixed header keeps the active window named on the paper.
 */
export function pageSetupCss(setup: PageSetup): string {
  const { top, right, bottom, left } = setup.margins;
  return [
    "@media print {",
    `  @page { size: ${setup.size} ${setup.orientation}; margin: ${top}mm ${right}mm ${bottom}mm ${left}mm; }`,
    "}",
  ].join("\n");
}

/** Upserts the print rules into the document; a null document (tests, SSR) is a no-op. */
export function applyPageSetup(
  setup: PageSetup,
  doc: Document | null = typeof document === "undefined" ? null : document,
): string {
  const css = pageSetupCss(setup);
  if (!doc?.head) return css;
  const existing = doc.head.querySelector<HTMLStyleElement>(`style[data-${PAGE_SETUP_STYLE_MARKER}]`);
  if (existing) {
    existing.textContent = css;
    return css;
  }
  const style = doc.createElement("style");
  style.setAttribute(`data-${PAGE_SETUP_STYLE_MARKER}`, "true");
  style.textContent = css;
  doc.head.appendChild(style);
  return css;
}

const MM_SUFFIX = "mm";

function marginField(value: FormDataEntryValue | null, fallback: number): number {
  const parsed = wholeMargin(value);
  return parsed === null ? fallback : parsed;
}

/**
 * Reads the Page Setup form. Unknown paper names or orientations keep the current
 * value instead of writing a rule the browser would drop, so the dialog can never
 * put the document into a state where printing silently reverts.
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
  return {
    size,
    orientation,
    margins: {
      top: marginField(data.get("pageSetupMarginTop"), previous.margins.top),
      right: marginField(data.get("pageSetupMarginRight"), previous.margins.right),
      bottom: marginField(data.get("pageSetupMarginBottom"), previous.margins.bottom),
      left: marginField(data.get("pageSetupMarginLeft"), previous.margins.left),
    },
  };
}

/** Label helper shared by the dialog and the tooltip so both say the same thing. */
export function formatPageSetupLabel(setup: PageSetup): string {
  const { top, right, bottom, left } = setup.margins;
  return `${setup.size} ${setup.orientation} · ${top}/${right}/${bottom}/${left} ${MM_SUFFIX}`;
}
