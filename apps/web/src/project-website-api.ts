/**
 * Typed client for Tools ▸ Publish ▸ Project Web Site (`p6-project-website.v1`).
 *
 * Namespace: `/api/projects/<project>/p6/project-websites`, served by
 * `src/construction_pm/http/project_website_routes.py` over `src/construction_pm/project_website.py`.
 * The publisher renders the project's stored records into a static HTML site; this module is the
 * browser's reading of those answers and never invents a row or a rendered page.
 *
 * Help basis (G57535-02 Ch.10 "Publishing Project Web sites", printed pp.1-5 of 5):
 *   - "Project Web Site Publisher": publish project plans in HTML format; "You can use the default
 *     Web site template, or 'scheme,' to build your project Web site." (p.1 of 5)
 *   - "Publish projects as Web sites" (p.2-3 of 5): General (Web Site Name, Web Site Description,
 *     Publish Directory, Edit Scheme), Topics ("the checkboxes determine what Activity Details are
 *     available"; clearing all auto-selects General activity information), Publish with the warning
 *     that older Web site files in the folder will be deleted on Yes.
 *   - "Customize a Project Website" / Save As (p.4 of 5): the existing scheme name replaces the old
 *     scheme, a new name saves a separate scheme; "Delete a Project Website scheme" (p.5 of 5).
 */
import type { ApiResult, ApiTransport, ClientError, ProjectContext } from "./client.js";

export const PROJECT_WEBSITE_API_VERSION = "p6-project-website.v1" as const;
export const PROJECT_WEBSITE_NAMESPACE = "project-websites" as const;
export const WEBSITE_PRIVILEGE = "project.publish_project_website" as const;

export const WEBSITE_TOPIC_KEYS = ["general", "status", "dates", "codes", "resources"] as const;
export type WebsiteTopic = (typeof WEBSITE_TOPIC_KEYS)[number];
export const WEBSITE_FONTS = ["sans", "serif", "monospace"] as const;
export type WebsiteFont = (typeof WEBSITE_FONTS)[number];

/** The Web Site Display Properties dialog's tabs, in the order Help prints them: "The Web Site Display
 * Properties dialog box contains two tabs: . Splash tab … . Main Form tab …" (printed p.186 of 187). */
export const WEBSITE_SCHEME_TABS = ["splash", "main"] as const;
export type WebsiteSchemeTab = (typeof WEBSITE_SCHEME_TABS)[number];

/** One element's dialog lines, in Help's printed order: Item, Color, Location, Font, Size, Color, B, I
 * (Splash tab printed p.167 of 187, Main Form tab printed p.97 of 187). `color` is Help's first Color line
 * ("Specify a color for the selected item") and `format_color` its second ("Format the selected item"). */
export const WEBSITE_ELEMENT_FIELDS = [
  "color",
  "format_color",
  "x",
  "y",
  "font",
  "size",
  "bold",
  "italic",
] as const;
export type WebsiteElementField = (typeof WEBSITE_ELEMENT_FIELDS)[number];

/** What a stored scheme holds for one element. `null` means the line was never touched, which is what lets
 * the element inherit the scheme instead of being restyled to nothing. */
export type WebsiteElementStyle = {
  color: string | null;
  format_color: string | null;
  x: number | null;
  y: number | null;
  font: string | null;
  size: number | null;
  bold: boolean | null;
  italic: boolean | null;
};

/** The same eight lines as the panel holds them: text inputs, so a number arrives as what the operator typed.
 * The two flags keep `null` for a line nobody toggled, because a scheme that never set bold is not a scheme
 * that set it off, and a reload that flattened null to false would restyle the page on a mere save. */
export type WebsiteElementDraft = {
  color: string;
  format_color: string;
  x: string;
  y: string;
  font: string;
  size: string;
  bold: boolean | null;
  italic: boolean | null;
};

/** One element the Item field can name, as the publisher's own catalogue answers it. The inventory comes
 * from the server because the server is what paints the page: an item it cannot style is not offered. */
export type WebsiteSchemeElementOption = {
  value: string;
  tab: string;
  label: string;
  fields: readonly WebsiteElementField[];
  selectors: readonly string[];
};

export type WebsiteElementLimits = {
  size_min: number;
  size_max: number;
  x_min: number;
  x_max: number;
  y_min: number;
  y_max: number;
};

export type WebsiteScheme = {
  contract_version: string;
  scheme_id: string;
  name: string;
  splash_text: string;
  accent_color: string;
  background_color: string;
  font_family: string;
  /** Absent on a deployment that predates migration step 74; empty means nobody customized an element. */
  elements?: Readonly<Record<string, WebsiteElementStyle>>;
  is_default: boolean;
  revision: number;
  created_at: string | null;
  updated_at: string | null;
};

export type WebsiteSummary = {
  contract_version: string;
  website_id: string;
  directory: string;
  name: string;
  description: string;
  scheme_id: string;
  scheme_name: string;
  topics: readonly string[];
  auto_launch_preview: boolean;
  /** Graphics tab (Help printed p. 3 of 5, printed p. 85 of 187): the assignment the site was rendered with. */
  include_graphics?: boolean;
  activity_layouts?: readonly string[];
  tracking_layouts?: readonly string[];
  /** Reports tab (Help printed p. 3 of 5 step 10, printed p. 129 of 187): the assignment the site was published with. */
  include_reports?: boolean;
  report_ids?: readonly string[];
  revision: number;
  page_count: number;
  published_by: string;
  published_at: string;
  created_at: string | null;
  updated_at: string | null;
  entry_path: string;
  file_count: number;
};

export type WebsiteDetail = WebsiteSummary & { files: readonly string[] };
export type WebsiteTopicOption = { value: string; label: string };
export type WebsiteLimits = {
  name_max: number;
  description_max: number;
  scheme_name_max: number;
  splash_text_max: number;
  directory_max: number;
};
/** One layout the Graphics tab may assign, as the publisher's read answers it. */
export type WebsiteLayoutOption = {
  layout_id: string;
  name: string;
  family: string;
  columns: readonly { field_id: string; header: string }[];
};

/** ``GET /p6/project-websites/graphics``: the assignable layouts in Help's two families. */
export type WebsiteGraphics = {
  contract_version: string;
  privilege: string;
  families: readonly string[];
  activity: readonly WebsiteLayoutOption[];
  tracking: readonly WebsiteLayoutOption[];
};

/** One report the Reports tab may assign, as the publisher's read answers it.
 *
 * ``columns`` is the definition's own order, ``run_id``/``generated_at`` name the stored run the site
 * publishes and ``stored_row_count`` how many rows that run holds — zero for a report that has never
 * been run, which is why the tab shows the assignment rather than a table.
 */
export type WebsiteReportOption = {
  report_id: string;
  name: string;
  subject: string;
  columns: readonly { field_id: string; header: string }[];
  run_id: string;
  generated_at: string;
  stored_row_count: number;
};

/** ``GET /p6/project-websites/reports``: the assignable reports, grouped by Help's report subjects. */
export type WebsiteReports = {
  contract_version: string;
  privilege: string;
  subjects: readonly WebsiteTopicOption[];
  reports: readonly WebsiteReportOption[];
};

export type WebsiteListing = {
  contract_version: string;
  privilege: string;
  websites: readonly WebsiteSummary[];
  schemes: readonly WebsiteScheme[];
  topics: readonly WebsiteTopicOption[];
  fonts: readonly string[];
  limits: WebsiteLimits;
  /** The Edit Scheme section's element vocabulary; absent on a deployment that predates PUB-001d. */
  scheme_tabs?: readonly WebsiteTopicOption[];
  scheme_elements?: readonly WebsiteSchemeElementOption[];
  element_limits?: WebsiteElementLimits;
  /** Absent when the deployment mounts no layout register, which the tab paints as an empty group. */
  graphics?: WebsiteGraphics;
  /** Absent when the deployment mounts no report store; the Reports tab paints an empty list. */
  reports?: WebsiteReports;
};
export type WebsiteCatalogue = {
  contract_version: string;
  privilege: string;
  topics: readonly WebsiteTopicOption[];
  fonts: readonly string[];
  schemes: readonly WebsiteScheme[];
  limits: WebsiteLimits;
  scheme_tabs?: readonly WebsiteTopicOption[];
  scheme_elements?: readonly WebsiteSchemeElementOption[];
  element_limits?: WebsiteElementLimits;
};
export type WebsitePublishResult = { contract_version: string; replaced: boolean; website: WebsiteSummary };
export type WebsiteUpdateResult = { contract_version: string; website: WebsiteSummary };
export type WebsiteSchemeSaveResult = { contract_version: string; created: boolean; scheme: WebsiteScheme };
export type WebsiteDeleteResult = { contract_version: string; deleted: string };

export type WebsiteDraft = {
  name: string;
  description: string;
  directory: string;
  scheme_id: string;
  topics: readonly string[];
  include_graphics: boolean;
  activity_layouts: readonly string[];
  tracking_layouts: readonly string[];
  include_reports: boolean;
  report_ids: readonly string[];
  auto_launch_preview: boolean;
  overwrite: boolean;
};

export type WebsiteSchemeDraft = {
  name: string;
  splash_text: string;
  accent_color: string;
  background_color: string;
  font_family: string;
  /** Only the elements the operator opened: an absent key is an element left alone. */
  elements: Readonly<Record<string, Partial<WebsiteElementDraft>>>;
};

export const WEBSITE_BLANK_DRAFT: WebsiteDraft = Object.freeze({
  name: "",
  description: "",
  directory: "",
  scheme_id: "default",
  topics: Object.freeze(["general"]),
  include_graphics: false,
  activity_layouts: Object.freeze([]),
  tracking_layouts: Object.freeze([]),
  include_reports: false,
  report_ids: Object.freeze([]),
  auto_launch_preview: false,
  overwrite: false,
});

/** An element line nobody typed: every field blank, both flags unset, which is what a freshly opened element
 * looks like. The blank strings and the unset flags become `null` on the way out, so the element inherits. */
export function blankWebsiteElementDraft(): WebsiteElementDraft {
  return { color: "", format_color: "", x: "", y: "", font: "", size: "", bold: null, italic: null };
}

const NO_ELEMENTS: Readonly<Record<string, Partial<WebsiteElementDraft>>> = Object.freeze({});

export const WEBSITE_DEFAULT_SCHEME_DRAFT: WebsiteSchemeDraft = Object.freeze({
  name: "Default",
  splash_text: "Project Web Site",
  accent_color: "#1f5f8b",
  background_color: "#ffffff",
  font_family: "sans",
  elements: NO_ELEMENTS,
});

export type WebsiteErrorCode =
  | "WEBSITE_BODY_INVALID"
  | "WEBSITE_CHANGES_REQUIRED"
  | "WEBSITE_NO_CHANGES"
  | "WEBSITE_FIELD_UNKNOWN"
  | "WEBSITE_DIRECTORY_NOT_EMPTY"
  | "WEBSITE_STALE_REVISION"
  | "WEBSITE_SCHEME_DEFAULT_REQUIRED"
  | "WEBSITE_NOT_FOUND"
  | "WEBSITE_FILE_NOT_FOUND"
  | "WEBSITE_SCHEME_NOT_FOUND"
  | "WEBSITE_LAYOUT_NOT_FOUND"
  | "INVALID_WEBSITE_NAME"
  | "INVALID_WEBSITE_DESCRIPTION"
  | "INVALID_WEBSITE_DIRECTORY"
  | "INVALID_WEBSITE_TOPIC"
  | "INVALID_WEBSITE_TOPICS"
  | "INVALID_WEBSITE_REVISION"
  | "INVALID_WEBSITE_AUTO_LAUNCH"
  | "INVALID_WEBSITE_OVERWRITE"
  | "INVALID_WEBSITE_INCLUDE_GRAPHICS"
  | "INVALID_WEBSITE_ACTIVITY_LAYOUTS"
  | "INVALID_WEBSITE_TRACKING_LAYOUTS"
  | "INVALID_WEBSITE_INCLUDE_REPORTS"
  | "INVALID_WEBSITE_REPORT_IDS"
  | "WEBSITE_REPORT_NOT_FOUND"
  | "INVALID_WEBSITE_SCHEME_NAME"
  | "INVALID_WEBSITE_SPLASH_TEXT"
  | "INVALID_WEBSITE_COLOR"
  | "INVALID_WEBSITE_FONT"
  | "INVALID_WEBSITE_SCHEME_ELEMENTS"
  | "INVALID_WEBSITE_SCHEME_ELEMENT"
  | "INVALID_WEBSITE_ELEMENT_FIELD"
  | "INVALID_WEBSITE_ELEMENT_FLAG"
  | "INVALID_WEBSITE_LOCATION"
  | "INVALID_WEBSITE_SIZE"
  | "WEBSITE_WRITE_REFUSED";

export function websitesPath(context: ProjectContext, tail = ""): string {
  const base = `/api/projects/${encodeURIComponent(context.project_id)}/p6/${PROJECT_WEBSITE_NAMESPACE}`;
  return tail.length > 0 ? `${base}/${tail}` : base;
}

export function websiteFileUrl(
  context: ProjectContext,
  websiteId: string,
  path = "index.html",
): string {
  const cleaned = path.split("/").filter((part) => part.length > 0).map((part) => encodeURIComponent(part)).join("/");
  return websitesPath(context, `${encodeURIComponent(websiteId)}/files/${cleaned || "index.html"}`);
}

/** The Publish body's Graphics keys (Help printed p. 3 of 5: the tab assigns the layouts).
 *
 * Selecting a layout implies the "Include in project web site" tick, and clearing the tick drops the
 * assignment rather than sending a combination the server refuses: the body can never ask for graphics
 * the operator did not include. With nothing ticked and nothing assigned the three keys say so plainly.
 */
export function graphicsSelection(draft: WebsiteDraft): {
  include_graphics: boolean;
  activity_layouts: readonly string[];
  tracking_layouts: readonly string[];
} {
  const included =
    draft.include_graphics || draft.activity_layouts.length > 0 || draft.tracking_layouts.length > 0;
  if (!included) return { include_graphics: false, activity_layouts: [], tracking_layouts: [] };
  return {
    include_graphics: true,
    activity_layouts: draft.activity_layouts,
    tracking_layouts: draft.tracking_layouts,
  };
}

/** ``GET /p6/project-websites/graphics`` — the assignable layouts, read under the caller's visibility. */
export function websiteGraphicsPath(context: ProjectContext): string {
  return websitesPath(context, "graphics");
}

/** The Publish body's Reports keys (Help printed p. 3 of 5 step 10: the tab assigns the reports).
 *
 * Same rule the Graphics tab got from printed p. 85: assigning a report implies the "Include in project
 * web site" tick, and clearing the tick drops the assignment rather than sending the combination the
 * server refuses, so the body can never ask for reports the operator did not include.
 */
export function reportsSelection(draft: WebsiteDraft): {
  include_reports: boolean;
  report_ids: readonly string[];
} {
  if (!draft.include_reports && draft.report_ids.length === 0) return { include_reports: false, report_ids: [] };
  return { include_reports: true, report_ids: draft.report_ids };
}

/** ``GET /p6/project-websites/reports`` — the assignable reports, read under the caller's visibility. */
export function websiteReportsPath(context: ProjectContext): string {
  return websitesPath(context, "reports");
}

/** Clearing every Topics checkbox auto-selects General activity information (Help p.3 of 5). */
export function effectiveWebsiteTopics(selected: readonly string[]): readonly string[] {
  const ordered = WEBSITE_TOPIC_KEYS.filter((key) => selected.includes(key));
  return ordered.length > 0 ? ordered : ["general"];
}

/** The Publish body: Help's General fields, Topics, auto-launch and the overwrite Yes answer. */
export function websitePublishBody(draft: WebsiteDraft): Record<string, unknown> {
  return {
    name: draft.name.trim(),
    description: draft.description.trim(),
    directory: draft.directory.trim(),
    scheme_id: draft.scheme_id.trim() || "default",
    topics: effectiveWebsiteTopics(draft.topics),
    ...graphicsSelection(draft),
    ...reportsSelection(draft),
    auto_launch_preview: draft.auto_launch_preview,
    overwrite: draft.overwrite,
  };
}

export function websiteUpdateBody(draft: WebsiteDraft, revision: number): Record<string, unknown> {
  return {
    name: draft.name.trim(),
    description: draft.description.trim(),
    scheme_id: draft.scheme_id.trim() || "default",
    topics: effectiveWebsiteTopics(draft.topics),
    ...graphicsSelection(draft),
    ...reportsSelection(draft),
    auto_launch_preview: draft.auto_launch_preview,
    revision,
  };
}

/** The Save As body's element map (Help printed p.167 of 187: the dialog edits one element at a time, then
 * "Click Save As to save the modified scheme", printed p.4 of 5).
 *
 * A line left blank is sent as ``null``, which is what the server reads as untouched: sending "" or 0 would
 * restyle the element to nothing. A Location or Size box holding something unparseable is sent as typed so
 * the server's own range rule refuses it by name instead of the panel quietly dropping the edit. An element
 * the operator never opened is not in the map at all, because a scheme stores no styles for it.
 */
export function schemeElementsSelection(draft: WebsiteSchemeDraft): {
  elements: Record<string, Record<string, unknown>>;
} {
  const elements: Record<string, Record<string, unknown>> = {};
  for (const [element, style] of Object.entries(draft.elements)) {
    const entry: Record<string, unknown> = {};
    for (const field of WEBSITE_ELEMENT_FIELDS) {
      const value = style[field];
      if (value === undefined) continue;
      if (field === "bold" || field === "italic") {
        entry[field] = value === null ? null : value === true;
        continue;
      }
      const text = String(value).trim();
      if (text.length === 0) {
        entry[field] = null;
        continue;
      }
      if (field === "x" || field === "y" || field === "size") {
        const parsed = Number(text);
        entry[field] = Number.isInteger(parsed) ? parsed : text;
        continue;
      }
      entry[field] = text;
    }
    elements[element] = entry;
  }
  return { elements };
}

/** One stored element style as the panel's inputs hold it, so a reload shows what the server kept. */
export function websiteElementDraft(style: WebsiteElementStyle | undefined): WebsiteElementDraft {
  if (style === undefined) return blankWebsiteElementDraft();
  return {
    color: style.color ?? "",
    format_color: style.format_color ?? "",
    x: style.x === null ? "" : String(style.x),
    y: style.y === null ? "" : String(style.y),
    font: style.font ?? "",
    size: style.size === null ? "" : String(style.size),
    bold: style.bold,
    italic: style.italic,
  };
}

/** The stacks the published page writes for the dialog's Font line, taken from the renderer's own
 * ``_FONT_STACKS`` (``src/construction_pm/project_website.py:913-917``), and the declaration list below is
 * ``SchemeElementStyle.css()`` (``:501-518``) as ``_scheme_element_rules`` (``:924-941`` writes it into the
 * page's style block, one rule per customized element, marked with the element id).
 *
 * The dialog's sample area paints through this function instead of through a preview of its own, because Help's
 * two Color lines are not two text colours: the first ("Specify a color for the selected item",
 * ``pages.txt:36583``) is the item's background in the published page and the second ("Format the selected
 * item", ``:36587``) is its text. A preview that painted the first as letters would show the operator a change
 * the site never makes. A line the server would refuse - an unknown Font, an out-of-range Size - contributes
 * nothing here rather than a state no page can hold, and the save is still what refuses it by name.
 */
export const WEBSITE_ELEMENT_FONT_STACKS: Readonly<Record<string, string>> = Object.freeze({
  sans: "'Segoe UI', Tahoma, Arial, sans-serif",
  serif: "Georgia, 'Times New Roman', serif",
  monospace: "'Cascadia Mono', Consolas, 'Courier New', monospace",
});

export function websiteElementDeclarations(style: Partial<WebsiteElementStyle>): string {
  const rules: string[] = [];
  const background = style.color ?? null;
  const text = style.format_color ?? null;
  if (background !== null) rules.push(`background:${background}`);
  if (text !== null) rules.push(`color:${text}`);
  const x = style.x ?? null;
  const y = style.y ?? null;
  if (x !== null || y !== null) rules.push(`position:relative;left:${x || 0}px;top:${y || 0}px`);
  const font = style.font ?? null;
  const stack = font === null ? undefined : WEBSITE_ELEMENT_FONT_STACKS[font];
  if (stack !== undefined) rules.push(`font-family:${stack}`);
  const size = style.size ?? null;
  if (size !== null) rules.push(`font-size:${size}px`);
  if (style.bold) rules.push("font-weight:700");
  if (style.italic) rules.push("font-style:italic");
  return rules.join(";");
}

/** The Save As body: Help's scheme fields plus the per-element settings the dialog carries. */
export function websiteSchemeBody(draft: WebsiteSchemeDraft): Record<string, unknown> {
  return {
    name: draft.name.trim(),
    splash_text: draft.splash_text.trim(),
    accent_color: draft.accent_color.trim(),
    background_color: draft.background_color.trim(),
    font_family: draft.font_family,
    ...schemeElementsSelection(draft),
  };
}

export function websiteDirectoryProblem(directory: string): string | null {
  const value = directory.trim();
  if (value.length === 0) return "Enter a Publish Directory (a short folder name for the site).";
  if (!/^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/.test(value)) {
    return "The Publish Directory may hold letters, digits, dots, dashes and underscores only, and cannot be a path.";
  }
  return null;
}

/** A short English/Persian explanation for a refusal the boundary answered. */
export function websiteRefusalText(locale: string, error: ClientError): string {
  const fa = String(locale).toLowerCase().startsWith("fa");
  const byCode: Record<string, [string, string]> = {
    WEBSITE_DIRECTORY_NOT_EMPTY: [
      "This publish directory already holds an older site. Tick Overwrite to replace its files, or choose another directory.",
      "این پوشهٔ انتشار از قبل یک وب‌سایت قدیمی دارد. برای جایگزینی پرونده‌ها گزینهٔ بازنویسی را بزنید یا پوشهٔ دیگری انتخاب کنید.",
    ],
    WEBSITE_STALE_REVISION: [
      "The site was changed elsewhere; reload before saving again.",
      "این وب‌سایت جای دیگری تغییر کرده است؛ پیش از ذخیرهٔ دوباره بازخوانی کنید.",
    ],
    WEBSITE_SCHEME_DEFAULT_REQUIRED: [
      "The built-in Default scheme cannot be deleted; Save As under another name to replace or extend it.",
      "طرح پیش‌فرض داخلی حذف‌شدنی نیست؛ برای جایگزینی یا افزودن، با نامی دیگر ذخیره کنید.",
    ],
    WEBSITE_NOT_FOUND: ["That published site no longer exists.", "آن وب‌سایت منتشرشده دیگر وجود ندارد."],
    WEBSITE_SCHEME_NOT_FOUND: ["That scheme no longer exists.", "آن طرح دیگر وجود ندارد."],
    WEBSITE_LAYOUT_NOT_FOUND: [
      "That layout is no longer offered to you; reload the dialog and choose from the layouts it lists.",
      "این چیدمان دیگر به شما پیشنهاد نمی‌شود؛ پنجره را بازخوانی کنید و از چیدمان‌های فهرست‌شده انتخاب کنید.",
    ],
    INVALID_WEBSITE_INCLUDE_GRAPHICS: [
      "Tick Include in project web site on its own, or choose layouts while it is ticked.",
      "یا تنها گزینهٔ «شمول در وب‌سایت پروژه» را بزنید، یا هنگام روشن بودن آن چیدمان انتخاب کنید.",
    ],
    INVALID_WEBSITE_ACTIVITY_LAYOUTS: [
      "The activity layouts must be a list of the layouts the Graphics tab shows.",
      "چیدمان‌های فعالیت باید فهرستی از چیدمان‌های نشان‌داده‌شده در زبانهٔ Graphics باشند.",
    ],
    INVALID_WEBSITE_TRACKING_LAYOUTS: [
      "The tracking layouts must be a list of the layouts the Graphics tab shows.",
      "چیدمان‌های رهگیری باید فهرستی از چیدمان‌های نشان‌داده‌شده در زبانهٔ Graphics باشند.",
    ],
    INVALID_WEBSITE_INCLUDE_REPORTS: [
      "Tick Include in project web site on its own, or choose reports while it is ticked.",
      "یا تنها گزینهٔ «شمول در وب‌سایت پروژه» را بزنید، یا هنگام روشن بودن آن گزارش انتخاب کنید.",
    ],
    INVALID_WEBSITE_REPORT_IDS: [
      "The report ids must be a list of the reports the Reports tab shows.",
      "شناسهٔ گزارش‌ها باید فهرستی از گزارش‌های نشان‌داده‌شده در زبانهٔ Reports باشند.",
    ],
    WEBSITE_REPORT_NOT_FOUND: [
      "That report is no longer offered to you; reload the dialog and choose from the reports it lists.",
      "این گزارش دیگر به شما پیشنهاد نمی‌شود؛ پنجره را بازخوانی کنید و از گزارش‌های فهرست‌شده انتخاب کنید.",
    ],
    INVALID_WEBSITE_DIRECTORY: [
      "Enter a short relative directory name (letters, digits, dot, dash, underscore).",
      "نام کوتاه و نسبی پوشه را وارد کنید (حرف، رقم، نقطه، خط تیره، زیرخط).",
    ],
    INVALID_WEBSITE_NAME: ["Enter the Web Site Name.", "نام وب‌سایت را وارد کنید."],
    INVALID_WEBSITE_SCHEME_NAME: ["Enter the scheme name.", "نام طرح را وارد کنید."],
    INVALID_WEBSITE_COLOR: ["Enter colours as #RRGGBB.", "رنگ‌ها را به شکل #RRGGBB وارد کنید."],
    INVALID_WEBSITE_FONT: ["Choose one of the offered fonts.", "یکی از قلم‌های پیشنهادی را انتخاب کنید."],
    INVALID_WEBSITE_SCHEME_ELEMENTS: [
      "The element settings must be one entry per element, as the Edit Scheme section sends them.",
      "تنظیمات عناصر باید یک ورودی برای هر عنصر باشد، همان‌طور که بخش ویرایش طرح می‌فرستد.",
    ],
    INVALID_WEBSITE_SCHEME_ELEMENT: [
      "That element is not one the published page paints; choose an item the Item field offers.",
      "این عنصر در صفحهٔ منتشرشده نمایش داده نمی‌شود؛ یکی از گزینه‌های همان فهرست Item را انتخاب کنید.",
    ],
    INVALID_WEBSITE_ELEMENT_FIELD: [
      "The dialog has eight lines per element — Color, Location, Font, Size, Color, B, I. Nothing else can be set.",
      "پنجره برای هر عنصر هشت خط دارد — رنگ، جایگاه، قلم، اندازه، رنگ، B، I؛ چیز دیگری قابل تنظیم نیست.",
    ],
    INVALID_WEBSITE_ELEMENT_FLAG: [
      "B and I are ticks, not text.",
      "گزینه‌های B و I تیک هستند، نه متن.",
    ],
    INVALID_WEBSITE_LOCATION: [
      "Location is a whole-number offset in pixels, within the limits the dialog states.",
      "جایگاه یک جابه‌جایی عدد صحیح بر حسب پیکسل است، در بازه‌ای که خود پنجره اعلام می‌کند.",
    ],
    INVALID_WEBSITE_SIZE: [
      "Size is a whole-number point size within the limits the dialog states.",
      "اندازه یک عدد صحیح به پوینت است، در بازه‌ای که خود پنجره اعلام می‌کند.",
    ],
    WEBSITE_WRITE_REFUSED: [
      "Your profile does not hold the Publish Project Web site privilege.",
      "پروفایل شما مجوز «انتشار وب‌سایت پروژه» را ندارد.",
    ],
    PRIVILEGE_DENIED: [
      "Your profile does not hold the Publish Project Web site privilege.",
      "پروفایل شما مجوز «انتشار وب‌سایت پروژه» را ندارد.",
    ],
  };
  const pair = byCode[error.code];
  if (pair) return fa ? pair[1] : pair[0];
  return fa ? `درخواست رد شد (${error.code}).` : `The request was refused (${error.code}).`;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function str(value: unknown): string | null {
  return typeof value === "string" ? value : null;
}

function num(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function bool(value: unknown): boolean | null {
  return typeof value === "boolean" ? value : null;
}

function fail<T>(code: WebsiteErrorCode, details?: unknown): ApiResult<T> {
  return {
    ok: false,
    error: {
      code,
      retryable: false,
      message_key: `error.project_website.${code.toLowerCase()}`,
      available_actions: [],
      ...(details === undefined ? {} : { details }),
    },
  };
}

/** The type each dialog line answers with. A line the operator never touched arrives as ``null``, which is
 * why a blank text box cannot be sent as "": the server reads "" as a colour, not as untouched. */
const WEBSITE_ELEMENT_FIELD_TYPES: Record<WebsiteElementField, "string" | "number" | "boolean"> = {
  color: "string",
  format_color: "string",
  x: "number",
  y: "number",
  font: "string",
  size: "number",
  bold: "boolean",
  italic: "boolean",
};

function parseElementStyle(value: unknown): WebsiteElementStyle | null {
  if (!isRecord(value)) return null;
  const style: Record<string, string | number | boolean | null> = {};
  for (const field of WEBSITE_ELEMENT_FIELDS) {
    const entry = value[field];
    if (entry === null || entry === undefined) {
      style[field] = null;
      continue;
    }
    if (typeof entry !== WEBSITE_ELEMENT_FIELD_TYPES[field]) return null;
    if (typeof entry === "number" && !Number.isFinite(entry)) return null;
    style[field] = entry as string | number | boolean;
  }
  return style as unknown as WebsiteElementStyle;
}

/** The element map a stored scheme carries. Absent means the deployment predates migration step 74, so the
 * panel offers no element at all rather than inventing an inventory. */
function parseElementStyles(value: unknown): Readonly<Record<string, WebsiteElementStyle>> | null | undefined {
  if (value === undefined || value === null) return undefined;
  if (!isRecord(value)) return null;
  const styles: Record<string, WebsiteElementStyle> = {};
  for (const [element, raw] of Object.entries(value)) {
    if (element.length === 0) return null;
    const parsed = parseElementStyle(raw);
    if (parsed === null) return null;
    styles[element] = parsed;
  }
  return Object.freeze(styles);
}

function parseScheme(value: unknown): WebsiteScheme | null {
  if (!isRecord(value)) return null;
  const scheme_id = str(value.scheme_id);
  const name = str(value.name);
  const splash_text = str(value.splash_text);
  const accent_color = str(value.accent_color);
  const background_color = str(value.background_color);
  const font_family = str(value.font_family);
  const is_default = bool(value.is_default);
  const revision = num(value.revision);
  const elements = parseElementStyles(value.elements);
  if (
    scheme_id === null ||
    name === null ||
    splash_text === null ||
    accent_color === null ||
    background_color === null ||
    font_family === null ||
    is_default === null ||
    revision === null ||
    elements === null
  ) {
    return null;
  }
  return {
    contract_version: str(value.contract_version) ?? PROJECT_WEBSITE_API_VERSION,
    scheme_id,
    name,
    splash_text,
    accent_color,
    background_color,
    font_family,
    ...(elements === undefined ? {} : { elements }),
    is_default,
    revision,
    created_at: str(value.created_at),
    updated_at: str(value.updated_at),
  };
}

function parseWebsite(value: unknown): WebsiteSummary | null {
  if (!isRecord(value)) return null;
  const website_id = str(value.website_id);
  const directory = str(value.directory);
  const name = str(value.name);
  const description = str(value.description);
  const scheme_id = str(value.scheme_id);
  const scheme_name = str(value.scheme_name);
  const topics = Array.isArray(value.topics) ? value.topics.filter((entry): entry is string => typeof entry === "string") : null;
  const auto_launch_preview = bool(value.auto_launch_preview);
  const revision = num(value.revision);
  const page_count = num(value.page_count);
  const published_by = str(value.published_by);
  const published_at = str(value.published_at);
  const entry_path = str(value.entry_path);
  const file_count = num(value.file_count);
  /**
   * The Graphics assignment travels with the row (migration step 71). A record written before that step
   * answers nothing for these keys, which is an unassigned tab rather than a malformed site, so absent
   * stays absent; a key that is present but the wrong shape fails the read like any other field.
   */
  const include_graphics = value.include_graphics === undefined ? undefined : bool(value.include_graphics);
  const activity_layouts = value.activity_layouts === undefined ? undefined : parseStringList(value.activity_layouts);
  const tracking_layouts = value.tracking_layouts === undefined ? undefined : parseStringList(value.tracking_layouts);
  /** The Reports assignment travels with the same row through migration step 72, under the same rule. */
  const include_reports = value.include_reports === undefined ? undefined : bool(value.include_reports);
  const report_ids = value.report_ids === undefined ? undefined : parseStringList(value.report_ids);
  if (
    website_id === null ||
    directory === null ||
    name === null ||
    description === null ||
    scheme_id === null ||
    scheme_name === null ||
    topics === null ||
    auto_launch_preview === null ||
    revision === null ||
    page_count === null ||
    published_by === null ||
    published_at === null ||
    entry_path === null ||
    file_count === null ||
    include_graphics === null ||
    activity_layouts === null ||
    tracking_layouts === null ||
    include_reports === null ||
    report_ids === null
  ) {
    return null;
  }
  return {
    contract_version: str(value.contract_version) ?? PROJECT_WEBSITE_API_VERSION,
    website_id,
    directory,
    name,
    description,
    scheme_id,
    scheme_name,
    topics: Object.freeze(topics),
    auto_launch_preview,
    ...(include_graphics === undefined ? {} : { include_graphics }),
    ...(activity_layouts === undefined ? {} : { activity_layouts }),
    ...(tracking_layouts === undefined ? {} : { tracking_layouts }),
    ...(include_reports === undefined ? {} : { include_reports }),
    ...(report_ids === undefined ? {} : { report_ids }),
    revision,
    page_count,
    published_by,
    published_at,
    created_at: str(value.created_at),
    updated_at: str(value.updated_at),
    entry_path,
    file_count,
  };
}

function parseTopics(value: unknown): readonly WebsiteTopicOption[] | null {
  if (!Array.isArray(value)) return null;
  const out: WebsiteTopicOption[] = [];
  for (const entry of value) {
    if (!isRecord(entry)) return null;
    const v = str(entry.value);
    const l = str(entry.label);
    if (v === null || l === null) return null;
    out.push(Object.freeze({ value: v, label: l }));
  }
  return Object.freeze(out);
}

function parseLimits(value: unknown): WebsiteLimits | null {
  if (!isRecord(value)) return null;
  const name_max = num(value.name_max);
  const description_max = num(value.description_max);
  const scheme_name_max = num(value.scheme_name_max);
  const splash_text_max = num(value.splash_text_max);
  const directory_max = num(value.directory_max);
  if (
    name_max === null ||
    description_max === null ||
    scheme_name_max === null ||
    splash_text_max === null ||
    directory_max === null
  ) {
    return null;
  }
  return { name_max, description_max, scheme_name_max, splash_text_max, directory_max };
}

function parseStringList(value: unknown): readonly string[] | null {
  if (!Array.isArray(value)) return null;
  return Object.freeze(value.filter((entry): entry is string => typeof entry === "string"));
}

/** One layout the Graphics tab may assign, exactly as the publisher's read answers it. */
function parseLayoutOption(value: unknown): WebsiteLayoutOption | null {
  if (!isRecord(value)) return null;
  const layout_id = str(value.layout_id);
  const name = str(value.name);
  const family = str(value.family);
  if (layout_id === null || name === null || family === null || !Array.isArray(value.columns)) return null;
  const columns: { field_id: string; header: string }[] = [];
  for (const column of value.columns) {
    if (!isRecord(column)) return null;
    const field_id = str(column.field_id);
    const header = str(column.header);
    if (field_id === null || header === null) return null;
    columns.push(Object.freeze({ field_id, header }));
  }
  return Object.freeze({ layout_id, name, family, columns: Object.freeze(columns) });
}

/**
 * ``listing.graphics``. Absent means the deployment mounts no layout register, which the tab paints as an
 * empty group; present-but-wrong is refused so the operator is never offered a layout the site could not
 * publish (Help printed p.3 of 5 assigns only what the dialog shows).
 */
function parseReports(value: unknown): WebsiteReports | null | undefined {
  if (value === undefined || value === null) return undefined;
  if (!isRecord(value)) return null;
  const contract = str(value.contract_version);
  const privilege = str(value.privilege);
  const subjects = parseTopics(value.subjects);
  if (contract === null || privilege === null || subjects === null) return null;
  if (!Array.isArray(value.reports)) return null;
  const reports: WebsiteReportOption[] = [];
  for (const entry of value.reports) {
    const parsed = parseReportOption(entry);
    if (parsed === null) return null;
    reports.push(parsed);
  }
  return Object.freeze({ contract_version: contract, privilege, subjects, reports: Object.freeze(reports) });
}

/** One report the Reports tab may assign, exactly as the publisher's read answers it. */
function parseReportOption(value: unknown): WebsiteReportOption | null {
  if (!isRecord(value)) return null;
  const report_id = str(value.report_id);
  const name = str(value.name);
  const subject = str(value.subject);
  const run_id = str(value.run_id);
  const generated_at = str(value.generated_at);
  const stored_row_count = num(value.stored_row_count);
  if (
    report_id === null ||
    name === null ||
    subject === null ||
    run_id === null ||
    generated_at === null ||
    stored_row_count === null ||
    !Array.isArray(value.columns)
  ) {
    return null;
  }
  const columns: { field_id: string; header: string }[] = [];
  for (const column of value.columns) {
    if (!isRecord(column)) return null;
    const field_id = str(column.field_id);
    const header = str(column.header);
    if (field_id === null || header === null) return null;
    columns.push(Object.freeze({ field_id, header }));
  }
  return Object.freeze({
    report_id,
    name,
    subject,
    columns: Object.freeze(columns),
    run_id,
    generated_at,
    stored_row_count,
  });
}

function parseGraphics(value: unknown): WebsiteGraphics | null | undefined {
  if (value === undefined || value === null) return undefined;
  if (!isRecord(value)) return null;
  const contract = str(value.contract_version);
  const privilege = str(value.privilege);
  const families = parseStringList(value.families);
  if (contract === null || privilege === null || families === null) return null;
  if (!Array.isArray(value.activity) || !Array.isArray(value.tracking)) return null;
  const painted = (rows: readonly unknown[]): readonly WebsiteLayoutOption[] | null => {
    const out: WebsiteLayoutOption[] = [];
    for (const row of rows) {
      const parsed = parseLayoutOption(row);
      if (parsed === null) return null;
      out.push(parsed);
    }
    return Object.freeze(out);
  };
  const activity = painted(value.activity);
  const tracking = painted(value.tracking);
  if (activity === null || tracking === null) return null;
  return Object.freeze({ contract_version: contract, privilege, families, activity, tracking });
}

/** The Edit Scheme section's vocabulary: the dialog's two tabs, the elements its Item field can name, and the
 * limits its number boxes state (Help printed p.186 of 187 for the tabs, p.167 of 187 and p.97 of 187 for the
 * lines). The three arrive together or not at all: a deployment that predates PUB-001d answers none, and the
 * panel then shows no element editor rather than an inventory it guessed. */
function parseElementVocabulary(
  value: Record<string, unknown>,
): Partial<WebsiteListing> | null | undefined {
  if (value.scheme_tabs === undefined && value.scheme_elements === undefined && value.element_limits === undefined) {
    return undefined;
  }
  const tabs = parseTopics(value.scheme_tabs);
  const limits = parseElementLimits(value.element_limits);
  if (tabs === null || limits === null || !Array.isArray(value.scheme_elements)) return null;
  const elements: WebsiteSchemeElementOption[] = [];
  for (const entry of value.scheme_elements) {
    if (!isRecord(entry)) return null;
    const element = str(entry.value);
    const tab = str(entry.tab);
    const label = str(entry.label);
    if (element === null || element.length === 0 || tab === null || label === null) return null;
    if (!Array.isArray(entry.fields) || !Array.isArray(entry.selectors)) return null;
    const fields: WebsiteElementField[] = [];
    for (const field of entry.fields) {
      if (typeof field !== "string" || !(WEBSITE_ELEMENT_FIELDS as readonly string[]).includes(field)) return null;
      fields.push(field as WebsiteElementField);
    }
    const selectors = parseStringList(entry.selectors);
    if (selectors === null || selectors.length === 0) return null;
    elements.push(Object.freeze({ value: element, tab, label, fields: Object.freeze(fields), selectors }));
  }
  if (elements.length === 0) return null;
  return { scheme_tabs: tabs, scheme_elements: Object.freeze(elements), element_limits: limits };
}

function parseElementLimits(value: unknown): WebsiteElementLimits | null {
  if (!isRecord(value)) return null;
  const keys = ["size_min", "size_max", "x_min", "x_max", "y_min", "y_max"] as const;
  const limits: Record<string, number> = {};
  for (const key of keys) {
    const parsed = num(value[key]);
    if (parsed === null) return null;
    limits[key] = parsed;
  }
  return Object.freeze(limits) as unknown as WebsiteElementLimits;
}

function parseListing(value: unknown): WebsiteListing | null {
  if (!isRecord(value)) return null;
  const contract = str(value.contract_version);
  if (contract !== PROJECT_WEBSITE_API_VERSION) return null;
  const privilege = str(value.privilege);
  const topics = parseTopics(value.topics);
  const fonts = parseStringList(value.fonts);
  const limits = parseLimits(value.limits);
  const graphics = parseGraphics(value.graphics);
  if (graphics === null) return null;
  const reports = parseReports(value.reports);
  if (reports === null) return null;
  const vocabulary = parseElementVocabulary(value);
  if (vocabulary === null) return null;
  if (privilege === null || topics === null || fonts === null || limits === null) return null;
  if (!Array.isArray(value.websites) || !Array.isArray(value.schemes)) return null;
  const websites: WebsiteSummary[] = [];
  for (const entry of value.websites) {
    const parsed = parseWebsite(entry);
    if (parsed === null) return null;
    websites.push(parsed);
  }
  const schemes: WebsiteScheme[] = [];
  for (const entry of value.schemes) {
    const parsed = parseScheme(entry);
    if (parsed === null) return null;
    schemes.push(parsed);
  }
  return {
    contract_version: contract,
    privilege,
    websites: Object.freeze(websites),
    schemes: Object.freeze(schemes),
    topics,
    fonts,
    limits,
    ...(vocabulary === undefined ? {} : vocabulary),
    ...(graphics === undefined ? {} : { graphics }),
    ...(reports === undefined ? {} : { reports }),
  };
}

async function load<T>(promise: Promise<ApiResult<unknown>>, parse: (value: unknown) => T | null): Promise<ApiResult<T>> {
  const result = await promise;
  if (!result.ok) return result;
  const parsed = parse(result.data);
  if (parsed === null) return fail<T>("WEBSITE_BODY_INVALID", { reason: "invalid_response" });
  return { ok: true, data: parsed };
}

export async function listProjectWebsites(
  transport: ApiTransport,
  context: ProjectContext,
): Promise<ApiResult<WebsiteListing>> {
  return load(transport.get<unknown>(websitesPath(context), context), parseListing);
}

export async function readProjectWebsite(
  transport: ApiTransport,
  context: ProjectContext,
  websiteId: string,
): Promise<ApiResult<WebsiteDetail>> {
  return load(transport.get<unknown>(websitesPath(context, encodeURIComponent(websiteId)), context), (value) => {
    const summary = parseWebsite(value);
    if (summary === null) return null;
    const raw = isRecord(value) ? value : {};
    const files = parseStringList(raw.files);
    return files === null ? null : Object.freeze({ ...summary, files });
  });
}

function parsePublishResult(value: unknown): WebsitePublishResult | null {
  if (!isRecord(value)) return null;
  const contract = str(value.contract_version);
  const replaced = bool(value.replaced);
  const website = parseWebsite(value.website);
  if (contract !== PROJECT_WEBSITE_API_VERSION || replaced === null || website === null) return null;
  return { contract_version: contract, replaced, website };
}

export async function publishProjectWebsite(
  transport: ApiTransport,
  context: ProjectContext,
  draft: WebsiteDraft,
): Promise<ApiResult<WebsitePublishResult>> {
  return load(
    transport.post<Record<string, unknown>, unknown>(websitesPath(context), websitePublishBody(draft), context),
    parsePublishResult,
  );
}

export async function updateProjectWebsite(
  transport: ApiTransport,
  context: ProjectContext,
  websiteId: string,
  draft: WebsiteDraft,
  revision: number,
): Promise<ApiResult<WebsiteUpdateResult>> {
  if (typeof transport.patch !== "function") return fail("WEBSITE_WRITE_REFUSED");
  return load(
    transport.patch<Record<string, unknown>, unknown>(
      websitesPath(context, encodeURIComponent(websiteId)),
      websiteUpdateBody(draft, revision),
      context,
    ),
    (value) => {
      if (!isRecord(value) || str(value.contract_version) !== PROJECT_WEBSITE_API_VERSION) return null;
      const website = parseWebsite(value.website);
      return website === null ? null : { contract_version: PROJECT_WEBSITE_API_VERSION, website };
    },
  );
}

export async function deleteProjectWebsite(
  transport: ApiTransport,
  context: ProjectContext,
  websiteId: string,
  revision?: number,
): Promise<ApiResult<WebsiteDeleteResult>> {
  if (typeof transport.delete !== "function") return fail("WEBSITE_WRITE_REFUSED");
  return load(
    transport.delete<Record<string, unknown>, unknown>(
      websitesPath(context, encodeURIComponent(websiteId)),
      revision === undefined ? {} : { revision },
      context,
    ),
    (value) => {
      if (!isRecord(value) || str(value.contract_version) !== PROJECT_WEBSITE_API_VERSION) return null;
      const deleted = str(value.deleted);
      return deleted === null ? null : { contract_version: PROJECT_WEBSITE_API_VERSION, deleted };
    },
  );
}

export async function saveProjectWebsiteScheme(
  transport: ApiTransport,
  context: ProjectContext,
  draft: WebsiteSchemeDraft,
): Promise<ApiResult<WebsiteSchemeSaveResult>> {
  return load(
    transport.post<Record<string, unknown>, unknown>(
      websitesPath(context, "schemes"),
      websiteSchemeBody(draft),
      context,
    ),
    (value) => {
      if (!isRecord(value) || str(value.contract_version) !== PROJECT_WEBSITE_API_VERSION) return null;
      const created = bool(value.created);
      const scheme = parseScheme(value.scheme);
      if (created === null || scheme === null) return null;
      return { contract_version: PROJECT_WEBSITE_API_VERSION, created, scheme };
    },
  );
}

export async function deleteProjectWebsiteScheme(
  transport: ApiTransport,
  context: ProjectContext,
  schemeId: string,
): Promise<ApiResult<WebsiteDeleteResult>> {
  if (typeof transport.delete !== "function") return fail("WEBSITE_WRITE_REFUSED");
  return load(
    transport.delete<Record<string, never>, unknown>(
      websitesPath(context, `schemes/${encodeURIComponent(schemeId)}`),
      {},
      context,
    ),
    (value) => {
      if (!isRecord(value) || str(value.contract_version) !== PROJECT_WEBSITE_API_VERSION) return null;
      const deleted = str(value.deleted);
      return deleted === null ? null : { contract_version: PROJECT_WEBSITE_API_VERSION, deleted };
    },
  );
}
