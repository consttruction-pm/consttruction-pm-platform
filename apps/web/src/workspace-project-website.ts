/**
 * The Project Web Site Publisher window (Help v26 Ch.10, printed pp.1-5 of 5).
 *
 * The window is the operator surface over `p6-project-website.v1` (project-website-api.ts). It
 * paints only what the server answered: the vocabulary, the tenant's schemes, the project's
 * published sites, and each refusal with its own sentence.
 *
 * Help procedures represented here:
 *   - "Publish projects as Web sites" (printed pp.2-3 of 5): General (Web Site Name, Web Site
 *     Description, Publish Directory, scheme select), Topics checkboxes with Help's rule that
 *     clearing every box auto-selects General activity information, the Automatically Launch Web
 *     Site Preview tip, and Publish with the "older Web site files ... will be deleted" warning
 *     modelled as the Overwrite confirmation.
 *   - "Customize a Project Website" / Save As (printed p.4 of 5): the scheme's splash text,
 *     accent and background colours and font family; saving under an existing scheme name replaces
 *     it and a new name creates another scheme.
 *   - "Delete a Project Website scheme" (printed p.5 of 5): Delete on a stored scheme; the built-in
 *     Default scheme is refused by the server so a publish always has a template.
 *
 *   - "Publish projects as Web site" Graphics tab (printed p. 3 of 5, with the checkbox of printed
 *     p. 85 of 187): "Include in project web site" plus the activity and tracking layouts to assign.
 *     The list is read from the publisher's own ``graphics`` route, so a layout the caller cannot see
 *     is not offered and cannot be smuggled into a publish.
 *   - "Publish projects as Web site" Reports tab (printed p. 3 of 5 step 10, with the controls of
 *     printed p. 129 of 187): "Include in project web site" plus the report names to assign. The list
 *     comes from the publisher's own ``reports`` route, so a report the caller cannot list is not
 *     offered; each entry also carries whether the project has a stored run for it, because a report
 *     publishes its latest stored result rather than a freshly computed one.
 *   - "Web Site Display Properties dialog box" (printed p.186 of 187, ``pages.txt:37550-37559``) with the
 *     fields of its two tabs (Splash at printed p.167 of 187 ``pages.txt:36582-36589``, Main Form at printed
 *     p.97 of 187 ``pages.txt:33041-33049``): the Item select, the sample area that answers a click, and the
 *     eight lines the dialog prints for the selected item. The inventory, the tab each item is filed under and
 *     the accepted ranges all come from the publisher's own listing, because the publisher is what paints the
 *     page: an item it cannot show is never offered as a control here. The sample area paints each item through
 *     ``websiteElementDeclarations``, the client's copy of the rule the renderer emits, so the two Color lines
 *     preview as the published page applies them - the first as the item's background, the second as its text.
 *
 * Disclosed limits, stated on the panel instead of painted as dead controls: Help's Location line is
 * "Specify the location of a graphical element to add to the splash page" (printed p.167 of 187,
 * `pages.txt:36584`), which is the vendor's drag-and-drop canvas; this panel keeps Help's eight lines and
 * applies them to the item's own box, so a Location offsets that box instead of adding a graphic to a
 * canvas the published page does not have. The Publish Directory is a CUBI-managed site
 * name retrieved from this
 * workspace's own route, not an external web server folder.
 */
import type { ApiResult, ApiTransport, ClientError, ProjectContext } from "./client.js";
import {
  PROJECT_WEBSITE_API_VERSION,
  WEBSITE_BLANK_DRAFT,
  WEBSITE_DEFAULT_SCHEME_DRAFT,
  WEBSITE_ELEMENT_FIELDS,
  blankWebsiteElementDraft,
  effectiveWebsiteTopics,
  deleteProjectWebsite,
  deleteProjectWebsiteScheme,
  listProjectWebsites,
  publishProjectWebsite,
  saveProjectWebsiteScheme,
  updateProjectWebsite,
  websiteDirectoryProblem,
  websiteElementDeclarations,
  websiteElementDraft,
  websiteFileUrl,
  graphicsSelection,
  websiteRefusalText,
} from "./project-website-api.js";
import type {
  WebsiteDraft,
  WebsiteElementDraft,
  WebsiteElementField,
  WebsiteElementLimits,
  WebsiteElementStyle,
  WebsiteGraphics,
  WebsiteListing,
  WebsiteReportOption,
  WebsiteReports,
  WebsiteScheme,
  WebsiteSchemeDraft,
  WebsiteSchemeElementOption,
  WebsiteSummary,
  WebsiteTopicOption,
} from "./project-website-api.js";

function esc(value: unknown): string {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function say(locale: string, en: string, fa: string): string {
  return String(locale).toLowerCase().startsWith("fa") ? fa : en;
}

export type ProjectWebsitePageOptions = {
  transport: ApiTransport;
  context: ProjectContext;
  locale: string;
  /** project.publish_project_website: a profile without it sees the registers but no write control. */
  canPublish: boolean;
  /** Opens a published file; the host passes window.open, tests capture the URL. */
  openWebsite?: (url: string) => void;
  onChanged?: () => void;
};

type Notice = { kind: "ok" | "error"; text: string };

type Editing = { website: WebsiteSummary; baseRevision: number };

type State = {
  loaded: boolean;
  loading: boolean;
  busy: boolean;
  error: ClientError | null;
  websites: readonly WebsiteSummary[];
  schemes: readonly WebsiteScheme[];
  topics: readonly WebsiteTopicOption[];
  fonts: readonly string[];
  graphics: WebsiteGraphics | null;
  reports: WebsiteReports | null;
  /** The two tabs Help files the dialog under, as the publisher's listing named them. */
  schemeTabs: readonly { value: string; label: string }[];
  /** Every Item the dialog can name. Empty until a read answers the inventory. */
  schemeElements: readonly WebsiteSchemeElementOption[];
  elementLimits: WebsiteElementLimits | null;
  /** Which Item the eight lines currently describe. */
  selectedElement: string;
  draft: WebsiteDraft;
  schemeDraft: WebsiteSchemeDraft;
  editing: Editing | null;
  notice: Notice | null;
};

function initialDraft(scheme: WebsiteScheme | undefined): WebsiteDraft {
  return {
    ...WEBSITE_BLANK_DRAFT,
    topics: Object.freeze(["general"]),
    scheme_id: scheme?.scheme_id ?? "default",
  };
}

function schemeDraftOf(scheme: WebsiteScheme | undefined): WebsiteSchemeDraft {
  if (scheme === undefined) return { ...WEBSITE_DEFAULT_SCHEME_DRAFT };
  return {
    name: scheme.name,
    splash_text: scheme.splash_text,
    accent_color: scheme.accent_color,
    background_color: scheme.background_color,
    font_family: scheme.font_family,
    // Carried element for element, not only the one on screen: a scheme holds the whole dialog's settings, so
    // loading one into the panel and saving it again must not quietly blank an item the operator never opened.
    elements: Object.freeze(
      Object.fromEntries(
        Object.entries(scheme.elements ?? {}).map(([element, style]) => [
          element,
          websiteElementDraft(style),
        ]),
      ),
    ),
  };
}

/** Help's own guards, applied to the sample only: the dialog prints eight lines, the server validates them,
 * and a preview that pasted raw input into a style attribute would be a page the product never publishes. */
const ELEMENT_COLOUR = /^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$/;
const ELEMENT_INT = /^-?\d{1,5}$/;
function sampleColour(value: string): string | null {
  return ELEMENT_COLOUR.test(value.trim()) ? value.trim() : null;
}

function sampleNumber(value: string, min: number, max: number): number | null {
  const text = value.trim();
  if (!ELEMENT_INT.test(text)) return null;
  const parsed = Number(text);
  return parsed >= min && parsed <= max ? parsed : null;
}

/** The element the eight lines describe. A selection a newer read no longer offers falls back to the first
 * item the server does offer rather than painting an empty dialog. */
function paintedElement(state: State): string {
  return state.schemeElements.some((element) => element.value === state.selectedElement)
    ? state.selectedElement
    : state.schemeElements[0]?.value ?? "";
}

/** One element's eight lines as the panel holds them. A stored draft may omit a line the operator never
 * typed, which reads back as blank — the same answer the server gives for a line it stores as null. */
function elementStyleOf(state: State, element: string): WebsiteElementDraft {
  const stored = state.schemeDraft.elements[element];
  const blank = blankWebsiteElementDraft();
  if (stored === undefined) return blank;
  return {
    color: stored.color ?? blank.color,
    format_color: stored.format_color ?? blank.format_color,
    x: stored.x ?? blank.x,
    y: stored.y ?? blank.y,
    font: stored.font ?? blank.font,
    size: stored.size ?? blank.size,
    bold: stored.bold ?? blank.bold,
    italic: stored.italic ?? blank.italic,
  };
}

function defaultOpen(url: string): void {
  if (typeof window !== "undefined" && typeof window.open === "function") {
    window.open(url, "_blank", "noopener");
  }
}

function topicLabel(topics: readonly WebsiteTopicOption[], key: string): string {
  return topics.find((topic) => topic.value === key)?.label ?? key;
}

function actionButton(action: string, label: string, disabled = false): string {
  return `<button type="button" data-pw-action="${esc(action)}"${disabled ? " disabled" : ""}>${esc(label)}</button>`;
}

export function projectWebsiteMarkup(state: State, options: ProjectWebsitePageOptions): string {
  const { locale, canPublish } = options;
  if (!state.loaded && state.loading) {
    return `<div class="cp-admin-body" data-pw-root><p class="cp-register-notice" data-pw-loading>${esc(
      say(locale, "Reading the publisher…", "در حال خواندن سامانهٔ انتشار…"),
    )}</p></div>`;
  }
  if (!state.loaded && state.error !== null) {
    return `<div class="cp-admin-body" data-pw-root>
      <p class="cp-dialog-error" data-pw-error="${esc(state.error.code)}">${esc(
        websiteRefusalText(locale, state.error),
      )}</p>
      ${actionButton("reload", say(locale, "Retry", "تلاش دوباره"))}
    </div>`;
  }

  const editing = state.editing;
  const draft = state.draft;
  const schemeDraft = state.schemeDraft;
  const schemeOptions = state.schemes
    .map(
      (scheme) =>
        `<option value="${esc(scheme.scheme_id)}"${scheme.scheme_id === draft.scheme_id ? " selected" : ""}>${esc(
          scheme.name,
        )}${scheme.is_default ? ` (${esc(say(locale, "default", "پیش‌فرض"))})` : ""}</option>`,
    )
    .join("");
  const topicBoxes = state.topics
    .map((topic) => {
      const checked = draft.topics.includes(topic.value);
      return `<label data-pw-topic-label="${esc(topic.value)}"><input type="checkbox" data-pw-topic="${esc(
        topic.value,
      )}"${checked ? " checked" : ""}/> ${esc(topic.label)}</label>`;
    })
    .join(" ");
  const graphicsBoxes = (family: "activity" | "tracking"): string => {
    const pool = state.graphics?.[family] ?? [];
    const chosen = family === "activity" ? draft.activity_layouts : draft.tracking_layouts;
    if (pool.length === 0) {
      return `<p class="cp-register-notice" data-pw-graphics-empty="${family}">${esc(
        say(locale, `No ${family} layout is available to publish as a graphic.`, `هیچ چیدمان ${family} برای انتشار به‌عنوان نمودار در دسترس نیست.`),
      )}</p>`;
    }
    return pool
      .map(
        (layout) =>
          `<label data-pw-layout-label="${esc(layout.layout_id)}"><input type="checkbox" data-pw-layout="${esc(
            layout.layout_id,
          )}"${chosen.includes(layout.layout_id) ? " checked" : ""}${
            draft.include_graphics ? "" : " disabled"
          }/> ${esc(layout.name)} <span class="cp-register-notice">(${layout.columns.length})</span></label>`,
      )
      .join(" ");
  };
  const reportStamp = (report: WebsiteReportOption): string =>
    report.run_id.length === 0
      ? say(locale, "never run", "هرگز اجرا نشده")
      : say(locale, `${report.stored_row_count} row(s)`, `${report.stored_row_count} ردیف`);
  const reportBoxes = (): string => {
    const pool = state.reports?.reports ?? [];
    if (pool.length === 0) {
      return `<p class="cp-register-notice" data-pw-reports-empty>${esc(
        say(locale, "No report is available to publish on the site.", "هیچ گزارشی برای انتشار روی وب‌سایت در دسترس نیست."),
      )}</p>`;
    }
    return pool
      .map(
        (report) =>
          `<label data-pw-report-label="${esc(report.report_id)}"><input type="checkbox" data-pw-report="${esc(
            report.report_id,
          )}"${draft.report_ids.includes(report.report_id) ? " checked" : ""}${
            draft.include_reports ? "" : " disabled"
          }/> ${esc(report.name)} <span class="cp-register-notice">(${esc(reportStamp(report))})</span></label>`,
      )
      .join(" ");
  };
  const fontOptionsFor = (chosen: string): string =>
    state.fonts
      .map(
        (font) =>
          `<option value="${esc(font)}"${font === chosen ? " selected" : ""}>${esc(font)}</option>`,
      )
      .join("");
  const fontOptions = fontOptionsFor(schemeDraft.font_family);

  // The dialog's element half, Help's order: Item, then the eight lines of the selected item, then the
  // sample area that Help says answers a click ("Item: Select the item you want to customize, or click the
  // item in the sample area", printed p.167 of 187 ``pages.txt:36582``).
  const elementPanel = (): string => {
    if (state.schemeElements.length === 0) {
      return `<fieldset data-pw-elements data-state="absent">
        <legend>${esc(say(locale, "Display Properties", "ویژگی‌های نمایش"))}</legend>
        <p class="cp-register-notice" data-pw-elements-unavailable>${esc(
          say(
            locale,
            "This publisher does not answer the element inventory, so per-element settings cannot be edited from here.",
            "این سامانهٔ انتشار فهرست عناصر را پاسخ نمی‌دهد؛ تنظیمات عنصربه‌عنصر از اینجا ویرایش‌شدنی نیست.",
          ),
        )}</p>
      </fieldset>`;
    }
    const selected = paintedElement(state);
    const style = elementStyleOf(state, selected);
    const limits = state.elementLimits;
    const sizeRange = limits === null ? "" : `${limits.size_min}–${limits.size_max}`;
    const offsetRange =
      limits === null ? "" : `${limits.x_min}–${limits.x_max} / ${limits.y_min}–${limits.y_max}`;
    const selectedEntry = state.schemeElements.find((element) => element.value === selected);
    const sampleRows = state.schemeElements.filter((element) => element.tab === selectedEntry?.tab);
    const optionFor = (element: WebsiteSchemeElementOption): string =>
      `<option value="${esc(element.value)}"${element.value === selected ? " selected" : ""}>${esc(
        element.label,
      )}</option>`;
    // Help's Font line ("Specify a font for the selected item", printed p.167 of 187 ``pages.txt:36585``) is
    // three-state per element: blank means the item keeps the scheme's font, which is what the limits sentence
    // says in the panel's own words. A select holding only the three families would paint "sans" — the first
    // option, which is what a select falls back to — for an item whose stored font is unset, i.e. a value the
    // scheme does not hold and that the operator would save without ever touching the line.
    const elementFontOptions = (chosen: string): string =>
      `<option value=""${chosen.trim().length === 0 ? " selected" : ""}>${esc(
        say(locale, "(the scheme's font)", "(قلمِ طرح)"),
      )}</option>${fontOptionsFor(chosen)}`;
    const seen = new Set<string>();
    const groups: string[] = [];
    for (const tab of state.schemeTabs) {
      const rows = state.schemeElements.filter((element) => element.tab === tab.value);
      rows.forEach((element) => seen.add(element.value));
      if (rows.length === 0) continue;
      groups.push(
        `<optgroup label="${esc(tab.label)}">${rows.map(optionFor).join("")}</optgroup>`,
      );
    }
    const rest = state.schemeElements.filter((element) => !seen.has(element.value));
    if (rest.length > 0) {
      groups.push(
        `<optgroup label="${esc(say(locale, "Other", "دیگر"))}">${rest.map(optionFor).join(
          "",
        )}</optgroup>`,
      );
    }
    // What the sample shows is the declaration list the published page would carry for this element, built by
    // the client's own copy of that rule: no invented baseline, so an item nobody customized previews as an
    // ordinary item and a line the server would refuse paints nothing rather than a state no page can hold.
    const sampleStyle = (element: WebsiteSchemeElementOption): string => {
      const row = elementStyleOf(state, element.value);
      const paintable: WebsiteElementStyle = {
        color: sampleColour(row.color),
        format_color: sampleColour(row.format_color),
        x: sampleNumber(row.x, limits?.x_min ?? Number.MIN_SAFE_INTEGER, limits?.x_max ?? Number.MAX_SAFE_INTEGER),
        y: sampleNumber(row.y, limits?.y_min ?? Number.MIN_SAFE_INTEGER, limits?.y_max ?? Number.MAX_SAFE_INTEGER),
        font: row.font.trim().length === 0 ? null : row.font.trim(),
        size: sampleNumber(row.size, limits?.size_min ?? Number.MIN_SAFE_INTEGER, limits?.size_max ?? Number.MAX_SAFE_INTEGER),
        bold: row.bold,
        italic: row.italic,
      };
      return websiteElementDeclarations(paintable);
    };
    const textLine = (field: WebsiteElementField, label: string, hint: string, value: string): string =>
      `<label data-pw-element-line="${field}">${esc(label)}${
        hint.length === 0 ? "" : ` <span class="cp-register-notice">(${esc(hint)})</span>`
      }<input type="text" data-pw-element-field="${esc(
        field,
      )}" value="${esc(value)}"${disabledAttr}/></label>`;
    const flagLine = (field: "bold" | "italic", label: string, hint: string, checked: boolean | null): string =>
      `<label data-pw-element-line="${field}"><input type="checkbox" data-pw-element-field="${esc(
        field,
      )}"${checked === true ? " checked" : ""}${disabledAttr}/> ${esc(label)} <span class="cp-register-notice">(${esc(
        hint,
      )})</span></label>`;
    return `<fieldset data-pw-elements data-state="ready" data-pw-selected-element="${esc(selected)}">
        <legend>${esc(say(locale, "Display Properties", "ویژگی‌های نمایش"))}</legend>
        <label data-pw-element-line="item">${esc(say(locale, "Item", "عنصر"))}
          <select data-pw-element-item${disabledAttr}>${groups.join("")}</select></label>
        <p class="cp-register-notice" data-pw-element-limits>${esc(
          say(
            locale,
            `The publisher accepts Size ${sizeRange || "?"} and Location X/Y ${offsetRange || "?"}. A line left blank keeps the scheme's own value.`,
            `این سامانه Size در بازهٔ ${sizeRange || "?"} و Location ایکس/وای ${offsetRange || "?"} را می‌پذیرد. خطِ خالی همان مقدار طرح را نگه می‌دارد.`,
          ),
        )}</p>
        <div data-pw-element-fields>
          ${textLine(
            "color",
            say(locale, "Color", "رنگ"),
            say(locale, "for the selected item", "برای عنصر انتخابی"),
            style.color,
          )}
          <span data-pw-element-line="location">${esc(say(locale, "Location", "موقعیت"))}
            <label>X<input type="text" data-pw-element-field="x" value="${esc(style.x)}"${disabledAttr}/></label>
            <label>Y<input type="text" data-pw-element-field="y" value="${esc(style.y)}"${disabledAttr}/></label>
          </span>
          <label data-pw-element-line="font">${esc(say(locale, "Font", "قلم"))}
            <select data-pw-element-field="font"${disabledAttr}>${elementFontOptions(style.font)}</select></label>
          ${textLine(
            "size",
            say(locale, "Size", "اندازه"),
            say(locale, "for the selected item", "برای عنصر انتخابی"),
            style.size,
          )}
          ${textLine(
            "format_color",
            say(locale, "Color", "رنگ"),
            say(locale, "format the selected item", "قالب‌بندی عنصر انتخابی"),
            style.format_color,
          )}
          ${flagLine(
            "bold",
            say(locale, "B", "پررنگ"),
            say(locale, "bold", "پررنگ"),
            style.bold,
          )}
          ${flagLine(
            "italic",
            say(locale, "I", "کج"),
            say(locale, "italic", "کج"),
            style.italic,
          )}
        </div>
        <p class="cp-register-notice" data-pw-element-rule>${esc(
          say(
            locale,
            "Help prints the two Color lines in this order, Color then Color, on both tabs; Location moves the item's own box, it does not add a graphic to a canvas.",
            "راهنما دو خط Color را به همین ترتیب در هر دو زبانه چاپ می‌کند؛ Location جعبهٔ خودِ عنصر را جابه‌جا می‌کند و شکل تازه‌ای به بوم افزوده نیست.",
          ),
        )}</p>
        <div class="cp-website-sample" data-pw-sample data-tab="${esc(selectedEntry?.tab ?? "")}">
          <p class="cp-register-notice">${esc(
            say(locale, "Sample area — click an item to edit it.", "ناحیهٔ نمونه — برای ویرایش روی یک عنصر کلیک کنید."),
          )}</p>
          ${sampleRows
            .map(
              (element) =>
                `<button type="button" class="cp-website-sample-item${
                  element.value === selected ? " is-selected" : ""
                }"${disabledAttr} data-pw-sample-item="${esc(element.value)}" style="${esc(
                  sampleStyle(element),
                )}">${esc(element.label)}</button>`,
            )
            .join("")}
        </div>
      </fieldset>`;
  };

  const disabledAttr = !canPublish || state.busy ? " disabled" : "";
  const editNote = editing
    ? `<p class="cp-register-notice" data-pw-editing="${esc(editing.website.website_id)}">${esc(
        say(
          locale,
          `Editing “${editing.website.name}” at revision ${editing.baseRevision}. Directory: ${editing.website.directory}.`,
          `در حال ویرایش «${editing.website.name}» در بازنگری ${editing.baseRevision}. پوشه: ${editing.website.directory}.`,
        ),
      )} ${actionButton("cancel-edit", say(locale, "Cancel edit", "لغو ویرایش"), state.busy)}</p>`
    : "";

  const siteRows = state.websites
    .map((site) => {
      const url = websiteFileUrl(options.context, site.website_id, site.entry_path || "index.html");
      const topics = site.topics.map((topic) => topicLabel(state.topics, topic)).join(", ");
      return `<tr data-pw-site-row="${esc(site.website_id)}">
        <td>${esc(site.name)}</td>
        <td>${esc(site.directory)}</td>
        <td>${esc(site.scheme_name)}</td>
        <td>${esc(topics)}</td>
        <td>${esc(site.published_at)}</td>
        <td>${esc(site.page_count)}</td>
        <td>
          <a data-pw-open="${esc(site.website_id)}" href="${esc(url)}" target="_blank" rel="noopener">${esc(
            say(locale, "Open", "باز کردن"),
          )}</a>
          <button type="button" data-pw-edit-site="${esc(site.website_id)}"${disabledAttr}>${esc(
            say(locale, "Edit", "ویرایش"),
          )}</button>
          <button type="button" data-pw-delete-site="${esc(site.website_id)}"${disabledAttr}>${esc(
            say(locale, "Delete", "حذف"),
          )}</button>
        </td>
      </tr>`;
    })
    .join("");
  const sitesTable = state.websites.length === 0
    ? `<p class="cp-calendar-empty" data-pw-empty>${esc(
        say(locale, "No project web site has been published yet.", "هنوز هیچ وب‌سایت پروژه‌ای منتشر نشده است."),
      )}</p>`
    : `<table class="cp-admin-table" data-pw-sites><thead><tr>
        <th>${esc(say(locale, "Web Site Name", "نام وب‌سایت"))}</th>
        <th>${esc(say(locale, "Publish Directory", "پوشهٔ انتشار"))}</th>
        <th>${esc(say(locale, "Scheme", "طرح"))}</th>
        <th>${esc(say(locale, "Topics", "موضوع‌ها"))}</th>
        <th>${esc(say(locale, "Published", "زمان انتشار"))}</th>
        <th>${esc(say(locale, "Pages", "صفحه‌ها"))}</th>
        <th>${esc(say(locale, "Actions", "کنش‌ها"))}</th>
      </tr></thead><tbody>${siteRows}</tbody></table>`;

  const schemeRows = state.schemes
    .map(
      (scheme) => `<tr data-pw-scheme-row="${esc(scheme.scheme_id)}">
        <td>${esc(scheme.name)}</td>
        <td>${esc(scheme.splash_text)}</td>
        <td>${esc(scheme.accent_color)}</td>
        <td>${esc(scheme.background_color)}</td>
        <td>${esc(scheme.font_family)}</td>
        <td>
          <button type="button" data-pw-edit-scheme="${esc(scheme.scheme_id)}"${disabledAttr}>${esc(
            say(locale, "Load", "بارگذاری"),
          )}</button>
          <button type="button" data-pw-delete-scheme="${esc(scheme.scheme_id)}"${
            scheme.is_default ? " disabled" : disabledAttr
          }>${esc(say(locale, "Delete", "حذف"))}</button>
        </td>
      </tr>`,
    )
    .join("");
  const schemesTable = `<table class="cp-admin-table" data-pw-schemes><thead><tr>
      <th>${esc(say(locale, "Scheme", "طرح"))}</th>
      <th>${esc(say(locale, "Splash", "صفحهٔ آغازین"))}</th>
      <th>${esc(say(locale, "Accent", "رنگ اصلی"))}</th>
      <th>${esc(say(locale, "Background", "رنگ زمینه"))}</th>
      <th>${esc(say(locale, "Font", "قلم"))}</th>
      <th>${esc(say(locale, "Actions", "کنش‌ها"))}</th>
    </tr></thead><tbody>${schemeRows}</tbody></table>`;

  const readOnlyNote = canPublish
    ? ""
    : `<p class="cp-register-notice" data-pw-read-only>${esc(
        say(
          locale,
          "Your profile does not hold the Publish Project Web site privilege: the publisher is read-only here.",
          "پروفایل شما مجوز «انتشار وب‌سایت پروژه» را ندارد: سامانهٔ انتشار اینجا فقط‌خواندنی است.",
        ),
      )}</p>`;

  const notice = state.notice
    ? `<p class="${state.notice.kind === "error" ? "cp-dialog-error" : "cp-calendar-notice"}" data-pw-notice data-state="${
        state.notice.kind
      }" role="status">${esc(state.notice.text)}</p>`
    : "";

  const overwriteBox = editing
    ? ""
    : `<label data-pw-flag-label="overwrite"><input type="checkbox" data-pw-flag="overwrite"${
        draft.overwrite ? " checked" : ""
      }/> ${esc(
        say(
          locale,
          "Overwrite older files in this directory when publishing (the Yes answer to Help's warning)",
          "بازنویسی پرونده‌های قدیمی این پوشه هنگام انتشار (پاسخ بله به هشدار راهنما)",
        ),
      )}</label>`;

  return `<div class="cp-admin-body" data-pw-root data-pw-editing="${editing ? esc(editing.website.website_id) : ""}">
    <div class="cp-desktop-toolbar" data-pw-toolbar>
      ${actionButton("reload", say(locale, "Refresh", "نوسازی"), state.busy)}
      ${actionButton("new-scheme", say(locale, "New Scheme", "طرح تازه"), state.busy || !canPublish)}
      <span data-pw-privilege>${esc(PROJECT_WEBSITE_API_VERSION)} · project.publish_project_website</span>
    </div>
    ${readOnlyNote}
    ${notice}
    <p class="cp-register-notice" data-pw-divergence>${esc(
      say(
        locale,
        "Published sites are static HTML snapshots stored by this workspace and opened from their own link. The Graphics tab publishes the assigned activity and tracking layouts as report pages and the Reports tab publishes the assigned reports with their latest stored run; the Display Properties section edits a scheme element by element, and its Location moves that element's own box rather than dropping a graphic onto a canvas.",
        "وب‌سایت‌های منتشرشده عکس‌های فوری HTML ایستا هستند که در همین محیط نگه‌داری و از پیوند خودشان باز می‌شوند. زبانهٔ Graphics چیدمان‌های فعالیت و رهگیریِ انتخاب‌شده و زبانهٔ Reports گزارش‌های انتخاب‌شده با آخرین اجرای ذخیره‌شده را منتشر می‌کند؛ بخش Display Properties هر عنصر طرح را جدا ویرایش می‌کند و Location همان جعبهٔ عنصر را جابه‌جا می‌کند، نه اینکه شکلی روی بوم رها کند.",
      ),
    )}</p>
    <section data-pw-form>
      <h3>${esc(
        editing
          ? say(locale, "Edit published site", "ویرایش وب‌سایت منتشرشده")
          : say(locale, "Publish a project web site", "انتشار وب‌سایت پروژه"),
      )}</h3>
      ${editNote}
      <fieldset data-pw-general>
        <legend>${esc(say(locale, "General", "عمومی"))}</legend>
        <label>${esc(say(locale, "Web Site Name", "نام وب‌سایت"))}
          <input type="text" data-pw-field="name" value="${esc(draft.name)}"${disabledAttr}/></label>
        <label>${esc(say(locale, "Web Site Description", "توضیح وب‌سایت"))}
          <input type="text" data-pw-field="description" value="${esc(draft.description)}"${disabledAttr}/></label>
        <label>${esc(say(locale, "Publish Directory", "پوشهٔ انتشار"))}
          <input type="text" data-pw-field="directory" value="${esc(editing ? editing.website.directory : draft.directory)}"${
            editing ? " disabled" : disabledAttr
          }/></label>
        <label>${esc(say(locale, "Scheme", "طرح"))}
          <select data-pw-field="scheme_id"${disabledAttr}>${schemeOptions}</select></label>
        <label><input type="checkbox" data-pw-flag="auto_launch_preview"${
          draft.auto_launch_preview ? " checked" : ""
        }${disabledAttr}/> ${esc(
          say(
            locale,
            "Automatically Launch Web Site Preview After Publishing",
            "اجرای خودکار پیش‌نمایش وب‌سایت پس از انتشار",
          ),
        )}</label>
        ${overwriteBox}
      </fieldset>
      <fieldset data-pw-topics>
        <legend>${esc(say(locale, "Topics", "موضوع‌ها"))}</legend>
        ${topicBoxes}
        <p class="cp-register-notice" data-pw-topics-note>${esc(
          say(
            locale,
            "If you clear all checkboxes, General Activity Information is selected automatically.",
            "اگر همهٔ کادرها را خالی کنید، «اطلاعات عمومی فعالیت» به‌طور خودکار انتخاب می‌شود.",
          ),
        )}</p>
      </fieldset>
      <fieldset data-pw-graphics>
        <legend>${esc(say(locale, "Graphics", "نمودارها"))}</legend>
        <label><input type="checkbox" data-pw-flag="include_graphics"${
          draft.include_graphics ? " checked" : ""
        }${disabledAttr}/> ${esc(
          say(locale, "Include in project web site", "شمول در وب‌سایت پروژه"),
        )}</label>
        <div data-pw-graphics-activity>${graphicsBoxes("activity")}</div>
        <div data-pw-graphics-tracking>${graphicsBoxes("tracking")}</div>
        <p class="cp-register-notice" data-pw-graphics-note>${esc(
          say(
            locale,
            "Each assigned layout publishes as its own graphical report on the site.",
            "هر چیدمان انتخاب‌شده به‌صورت یک گزارش نموداری مستقل روی وب‌سایت منتشر می‌شود.",
          ),
        )}</p>
      </fieldset>
      <fieldset data-pw-reports>
        <legend>${esc(say(locale, "Reports", "گزارش‌ها"))}</legend>
        <label><input type="checkbox" data-pw-flag="include_reports"${
          draft.include_reports ? " checked" : ""
        }${disabledAttr}/> ${esc(
          say(locale, "Include in project web site", "شمول در وب‌سایت پروژه"),
        )}</label>
        <div data-pw-reports-list>${reportBoxes()}</div>
        <p class="cp-register-notice" data-pw-reports-note>${esc(
          say(
            locale,
            "Each assigned report publishes with the rows of its latest stored run; a report that has never been run publishes with its columns and no rows.",
            "هر گزارش انتخاب‌شده با ردیف‌های آخرین اجرای ذخیره‌شدهٔ آن منتشر می‌شود؛ گزارشی که هرگز اجرا نشده با ستون‌هایش و بدون ردیف منتشر می‌شود.",
          ),
        )}</p>
      </fieldset>
      <div class="cp-dialog-buttons">
        ${editing
          ? actionButton("save-edit", say(locale, "Save changes and republish", "ذخیره و انتشار دوباره"), !canPublish || state.busy)
          : actionButton("publish", say(locale, "Publish", "انتشار"), !canPublish || state.busy)}
      </div>
    </section>
    <section data-pw-scheme-editor>
      <h3>${esc(say(locale, "Edit Scheme (Save As)", "ویرایش طرح (ذخیره با نام)"))}</h3>
      <label>${esc(say(locale, "Scheme name", "نام طرح"))}
        <input type="text" data-pw-scheme-field="name" value="${esc(schemeDraft.name)}"${disabledAttr}/></label>
      <label>${esc(say(locale, "Splash text", "متن صفحهٔ آغازین"))}
        <input type="text" data-pw-scheme-field="splash_text" value="${esc(schemeDraft.splash_text)}"${disabledAttr}/></label>
      <label>${esc(say(locale, "Accent colour", "رنگ اصلی"))}
        <input type="text" data-pw-scheme-field="accent_color" value="${esc(schemeDraft.accent_color)}"${disabledAttr}/></label>
      <label>${esc(say(locale, "Background colour", "رنگ زمینه"))}
        <input type="text" data-pw-scheme-field="background_color" value="${esc(schemeDraft.background_color)}"${disabledAttr}/></label>
      <label>${esc(say(locale, "Font", "قلم"))}
        <select data-pw-scheme-field="font_family"${disabledAttr}>${fontOptions}</select></label>
      ${elementPanel()}
      <div class="cp-dialog-buttons">
        ${actionButton("save-scheme", say(locale, "Save Scheme", "ذخیرهٔ طرح"), !canPublish || state.busy)}
      </div>
      <p class="cp-register-notice" data-pw-scheme-rule>${esc(
        say(
          locale,
          "Saving under an existing scheme name replaces that scheme; a new name saves a separate scheme. The built-in Default scheme cannot be deleted.",
          "ذخیره با نام طرح موجود همان طرح را جایگزین می‌کند؛ نام تازه یک طرح جدا می‌سازد. طرح پیش‌فرض داخلی حذف‌شدنی نیست.",
        ),
      )}</p>
    </section>
    <section data-pw-sites-section>
      <h3>${esc(say(locale, "Published project web sites", "وب‌سایت‌های منتشرشدهٔ پروژه"))}</h3>
      ${sitesTable}
    </section>
    <section data-pw-schemes-section>
      <h3>${esc(say(locale, "Schemes", "طرح‌ها"))}</h3>
      ${schemesTable}
    </section>
  </div>`;
}

export function mountWorkspaceProjectWebsitePage(
  host: HTMLElement,
  options: ProjectWebsitePageOptions,
): void {
  const locale = options.locale;
  const openWebsite = options.openWebsite ?? defaultOpen;
  const state: State = {
    loaded: false,
    loading: false,
    busy: false,
    error: null,
    websites: [],
    schemes: [],
    topics: [],
    fonts: [],
    graphics: null,
    reports: null,
    schemeTabs: [],
    schemeElements: [],
    elementLimits: null,
    selectedElement: "",
    draft: { ...WEBSITE_BLANK_DRAFT, topics: Object.freeze(["general"]) },
    schemeDraft: { ...WEBSITE_DEFAULT_SCHEME_DRAFT },
    editing: null,
    notice: null,
  };

  const render = (): void => {
    host.innerHTML = projectWebsiteMarkup(state, options);
  };

  const applyListing = (listing: WebsiteListing): void => {
    state.websites = listing.websites;
    state.schemes = listing.schemes;
    state.topics = listing.topics;
    state.fonts = listing.fonts;
    state.graphics = listing.graphics ?? null;
    state.reports = listing.reports ?? null;
    state.schemeTabs = listing.scheme_tabs ?? [];
    state.schemeElements = listing.scheme_elements ?? [];
    state.elementLimits = listing.element_limits ?? null;
    if (!state.schemeElements.some((element) => element.value === state.selectedElement)) {
      state.selectedElement = state.schemeElements[0]?.value ?? "";
    }
    const defaultScheme = listing.schemes.find((scheme) => scheme.scheme_id === "default") ?? listing.schemes[0];
    if (!listing.schemes.some((scheme) => scheme.scheme_id === state.draft.scheme_id)) {
      state.draft = { ...state.draft, scheme_id: defaultScheme?.scheme_id ?? "default" };
    }
    // Help opens the dialog on the named scheme with that scheme's own settings showing ("Scheme: Lists the
    // project Web site schemes you defined", printed p.186 of 187), so the first read seeds the editor from
    // the server rather than from a blank draft. A later refresh keeps whatever the operator has typed.
    if (!state.loaded) state.schemeDraft = schemeDraftOf(defaultScheme);
    state.loaded = true;
    state.error = null;
  };

  const load = async (notice?: Notice | null): Promise<void> => {
    state.loading = true;
    if (notice !== undefined) state.notice = notice;
    render();
    const result = await listProjectWebsites(options.transport, options.context);
    state.loading = false;
    if (result.ok) {
      applyListing(result.data);
    } else {
      state.error = result.error;
      state.notice = { kind: "error", text: websiteRefusalText(locale, result.error) };
    }
    render();
  };

  const errorNotice = (error: ClientError): Notice => ({
    kind: "error",
    text: websiteRefusalText(locale, error),
  });

  const publish = async (): Promise<void> => {
    const problem = websiteDirectoryProblem(state.draft.directory);
    if (problem !== null) {
      state.notice = { kind: "error", text: problem };
      render();
      return;
    }
    if (state.draft.name.trim().length === 0) {
      state.notice = { kind: "error", text: say(locale, "Enter the Web Site Name.", "نام وب‌سایت را وارد کنید.") };
      render();
      return;
    }
    state.busy = true;
    state.notice = null;
    render();
    const result = await publishProjectWebsite(options.transport, options.context, state.draft);
    state.busy = false;
    if (!result.ok) {
      state.notice = errorNotice(result.error);
      render();
      return;
    }
    const website = result.data.website;
    state.draft = { ...initialDraft(state.schemes.find((scheme) => scheme.scheme_id === state.draft.scheme_id)) };
    state.notice = {
      kind: "ok",
      text: say(
        locale,
        result.data.replaced
          ? `Published “${website.name}” again: its older files were replaced (revision ${website.revision}).`
          : `Published “${website.name}” to ${website.directory} (${website.page_count} pages).`,
        result.data.replaced
          ? `«${website.name}» دوباره منتشر شد: پرونده‌های قدیمی جایگزین شدند (بازنگری ${website.revision}).`
          : `«${website.name}» در ${website.directory} منتشر شد (${website.page_count} صفحه).`,
      ),
    };
    await load(state.notice);
    if (website.auto_launch_preview) {
      openWebsite(websiteFileUrl(options.context, website.website_id, website.entry_path || "index.html"));
    }
    options.onChanged?.();
  };

  const saveEdit = async (): Promise<void> => {
    const editing = state.editing;
    if (editing === null) return;
    if (state.draft.name.trim().length === 0) {
      state.notice = { kind: "error", text: say(locale, "Enter the Web Site Name.", "نام وب‌سایت را وارد کنید.") };
      render();
      return;
    }
    state.busy = true;
    state.notice = null;
    render();
    const result = await updateProjectWebsite(
      options.transport,
      options.context,
      editing.website.website_id,
      state.draft,
      editing.baseRevision,
    );
    state.busy = false;
    if (!result.ok) {
      state.notice = errorNotice(result.error);
      render();
      return;
    }
    const website = result.data.website;
    state.editing = null;
    state.notice = {
      kind: "ok",
      text: say(
        locale,
        `Saved “${website.name}” and re-rendered its files (revision ${website.revision}).`,
        `«${website.name}» ذخیره و پرونده‌هایش دوباره تولید شدند (بازنگری ${website.revision}).`,
      ),
    };
    await load(state.notice);
    options.onChanged?.();
  };

  const saveScheme = async (): Promise<void> => {
    if (state.schemeDraft.name.trim().length === 0) {
      state.notice = { kind: "error", text: say(locale, "Enter the scheme name.", "نام طرح را وارد کنید.") };
      render();
      return;
    }
    state.busy = true;
    state.notice = null;
    render();
    const result = await saveProjectWebsiteScheme(options.transport, options.context, state.schemeDraft);
    state.busy = false;
    if (!result.ok) {
      state.notice = errorNotice(result.error);
      render();
      return;
    }
    const scheme = result.data.scheme;
    state.draft = { ...state.draft, scheme_id: scheme.scheme_id };
    state.schemeDraft = schemeDraftOf(scheme);
    state.notice = {
      kind: "ok",
      text: say(
        locale,
        result.data.created
          ? `Saved scheme “${scheme.name}”.`
          : `Replaced scheme “${scheme.name}” (revision ${scheme.revision}).`,
        result.data.created ? `طرح «${scheme.name}» ذخیره شد.` : `طرح «${scheme.name}» جایگزین شد (بازنگری ${scheme.revision}).`,
      ),
    };
    await load(state.notice);
    options.onChanged?.();
  };

  const deleteSite = async (websiteId: string): Promise<void> => {
    const site = state.websites.find((row) => row.website_id === websiteId);
    if (site === undefined) return;
    state.busy = true;
    state.notice = null;
    render();
    const result = await deleteProjectWebsite(options.transport, options.context, websiteId, site.revision);
    state.busy = false;
    if (!result.ok) {
      state.notice = errorNotice(result.error);
      render();
      return;
    }
    if (state.editing?.website.website_id === websiteId) state.editing = null;
    state.notice = {
      kind: "ok",
      text: say(locale, `Deleted “${site.name}” and only its files.`, `«${site.name}» و فقط پرونده‌هایش حذف شد.`),
    };
    await load(state.notice);
    options.onChanged?.();
  };

  const deleteScheme = async (schemeId: string): Promise<void> => {
    state.busy = true;
    state.notice = null;
    render();
    const result = await deleteProjectWebsiteScheme(options.transport, options.context, schemeId);
    state.busy = false;
    if (!result.ok) {
      state.notice = errorNotice(result.error);
      render();
      return;
    }
    if (state.draft.scheme_id === schemeId) state.draft = { ...state.draft, scheme_id: "default" };
    state.notice = { kind: "ok", text: say(locale, `Deleted scheme “${schemeId}”.`, `طرح «${schemeId}» حذف شد.`) };
    await load(state.notice);
    options.onChanged?.();
  };

  host.addEventListener("click", (event: Event) => {
    const target = event.target as HTMLElement | null;
    if (target === null || typeof target.closest !== "function") return;
    const action = target.closest<HTMLElement>("[data-pw-action]")?.dataset.pwAction;
    if (action !== undefined) {
      if (action === "reload") void load();
      else if (action === "publish") void publish();
      else if (action === "save-edit") void saveEdit();
      else if (action === "save-scheme") void saveScheme();
      else if (action === "cancel-edit") {
        state.editing = null;
        state.draft = { ...initialDraft(state.schemes.find((scheme) => scheme.scheme_id === "default")) };
        state.notice = null;
        render();
      } else if (action === "new-scheme") {
        state.schemeDraft = { ...WEBSITE_DEFAULT_SCHEME_DRAFT, name: "", splash_text: "" };
        state.notice = null;
        render();
      }
      return;
    }
    const editSite = target.closest<HTMLElement>("[data-pw-edit-site]")?.dataset.pwEditSite;
    if (editSite !== undefined) {
      const site = state.websites.find((row) => row.website_id === editSite);
      if (site !== undefined) {
        state.editing = { website: site, baseRevision: site.revision };
        state.draft = {
          name: site.name,
          description: site.description,
          directory: site.directory,
          scheme_id: site.scheme_id,
          topics: Object.freeze([...site.topics]),
          include_graphics: site.include_graphics ?? false,
          activity_layouts: Object.freeze([...(site.activity_layouts ?? [])]),
          tracking_layouts: Object.freeze([...(site.tracking_layouts ?? [])]),
          include_reports: site.include_reports ?? false,
          report_ids: Object.freeze([...(site.report_ids ?? [])]),
          auto_launch_preview: site.auto_launch_preview,
          overwrite: false,
        };
        state.schemeDraft = schemeDraftOf(state.schemes.find((scheme) => scheme.scheme_id === site.scheme_id));
        state.notice = null;
        render();
      }
      return;
    }
    const deleteSiteId = target.closest<HTMLElement>("[data-pw-delete-site]")?.dataset.pwDeleteSite;
    if (deleteSiteId !== undefined) {
      void deleteSite(deleteSiteId);
      return;
    }
    const editScheme = target.closest<HTMLElement>("[data-pw-edit-scheme]")?.dataset.pwEditScheme;
    if (editScheme !== undefined) {
      const scheme = state.schemes.find((row) => row.scheme_id === editScheme);
      if (scheme !== undefined) {
        state.draft = { ...state.draft, scheme_id: scheme.scheme_id };
        state.schemeDraft = schemeDraftOf(scheme);
        state.notice = null;
        render();
      }
      return;
    }
    const sampleItem = target.closest<HTMLElement>("[data-pw-sample-item]")?.dataset.pwSampleItem;
    if (sampleItem !== undefined) {
      // Help's second way to choose the Item: "or click the item in the sample area". Only an item the
      // publisher offered is selectable; the sample never holds a control the server would refuse.
      if (!state.schemeElements.some((element) => element.value === sampleItem)) return;
      state.selectedElement = sampleItem;
      state.notice = null;
      render();
      return;
    }
    const deleteSchemeId = target.closest<HTMLElement>("[data-pw-delete-scheme]")?.dataset.pwDeleteScheme;
    if (deleteSchemeId !== undefined) {
      void deleteScheme(deleteSchemeId);
    }
  });

  host.addEventListener("change", (event: Event) => {
    const target = event.target as HTMLInputElement | null;
    if (target === null || typeof target.closest !== "function") return;
    const dataset = (target.dataset ?? {}) as Record<string, string | undefined>;
    if (dataset.pwField !== undefined) {
      const field = dataset.pwField as keyof WebsiteDraft;
      if (field === "topics" || field === "auto_launch_preview" || field === "overwrite") return;
      const value = String(target.value ?? "");
      if (field === "scheme_id") {
        state.draft = { ...state.draft, scheme_id: value };
        state.schemeDraft = schemeDraftOf(state.schemes.find((scheme) => scheme.scheme_id === value));
      } else {
        state.draft = { ...state.draft, [field]: value };
      }
      render();
      return;
    }
    if (dataset.pwTopic !== undefined) {
      const key = dataset.pwTopic;
      const current = new Set(state.draft.topics);
      if (target.checked) current.add(key);
      else current.delete(key);
      state.draft = { ...state.draft, topics: Object.freeze(effectiveWebsiteTopics([...current])) };
      render();
      return;
    }
    const assignLayout = dataset.pwLayout;
    if (assignLayout !== undefined) {
      const family = state.graphics?.activity.some((layout) => layout.layout_id === assignLayout)
        ? "activity"
        : state.graphics?.tracking.some((layout) => layout.layout_id === assignLayout)
          ? "tracking"
          : null;
      if (family === null) {
        // A box the read did not offer is not assignable; the click is ignored rather than sent.
        return;
      }
      const key = family === "activity" ? "activity_layouts" : "tracking_layouts";
      const current = new Set(state.draft[key]);
      if (target.checked) current.add(assignLayout);
      else current.delete(assignLayout);
      state.draft = { ...state.draft, [key]: Object.freeze([...current]) };
      render();
      return;
    }
    const assignReport = dataset.pwReport;
    if (assignReport !== undefined) {
      // A box the read did not offer is not assignable; the click is ignored rather than sent.
      if (!state.reports?.reports.some((report) => report.report_id === assignReport)) return;
      const current = new Set(state.draft.report_ids);
      if (target.checked) current.add(assignReport);
      else current.delete(assignReport);
      state.draft = { ...state.draft, report_ids: Object.freeze([...current]) };
      render();
      return;
    }
    if (dataset.pwFlag !== undefined) {
      const flag = dataset.pwFlag;
      if (flag === "auto_launch_preview") state.draft = { ...state.draft, auto_launch_preview: Boolean(target.checked) };
      else if (flag === "overwrite") state.draft = { ...state.draft, overwrite: Boolean(target.checked) };
      else if (flag === "include_graphics") {
        const include = Boolean(target.checked);
        state.draft = {
          ...state.draft,
          include_graphics: include,
          // Clearing the tick drops the assignment, so the body never sends the combination the
          // publisher refuses (layouts named while the tab is off).
          activity_layouts: include ? state.draft.activity_layouts : Object.freeze([]),
          tracking_layouts: include ? state.draft.tracking_layouts : Object.freeze([]),
        };
      } else if (flag === "include_reports") {
        const include = Boolean(target.checked);
        state.draft = {
          ...state.draft,
          include_reports: include,
          // Clearing the tick drops the assignment, exactly as the Graphics tab does, so the body
          // never sends the combination the publisher refuses (reports named while the tab is off).
          report_ids: include ? state.draft.report_ids : Object.freeze([]),
        };
      }
      render();
      return;
    }
    if (dataset.pwElementItem !== undefined) {
      const item = String(target.value ?? "");
      if (state.schemeElements.some((element) => element.value === item)) {
        state.selectedElement = item;
        render();
      }
      return;
    }
    const elementField = dataset.pwElementField as WebsiteElementField | undefined;
    if (elementField !== undefined) {
      if (!WEBSITE_ELEMENT_FIELDS.includes(elementField)) return;
      const element = paintedElement(state);
      if (element.length === 0) return;
      const current = elementStyleOf(state, element);
      const next: WebsiteElementDraft = { ...current };
      if (elementField === "bold" || elementField === "italic") next[elementField] = Boolean(target.checked);
      else next[elementField] = String(target.value ?? "");
      state.schemeDraft = {
        ...state.schemeDraft,
        elements: Object.freeze({ ...state.schemeDraft.elements, [element]: next }),
      };
      render();
      return;
    }
    if (dataset.pwSchemeField !== undefined) {
      const field = dataset.pwSchemeField as keyof WebsiteSchemeDraft;
      state.schemeDraft = { ...state.schemeDraft, [field]: String(target.value ?? "") };
      render();
    }
  });

  render();
  void load();
}

/**
 * Open the publisher as a modal, the same frame Tool windows use (`cp-modal-register`),
 * appended to `document.body` so the shared dialog rules apply.
 */
export function mountWorkspaceProjectWebsiteDialog(
  options: ProjectWebsitePageOptions & { onClosed?: () => void },
): void {
  document
    .querySelectorAll<HTMLElement>("[data-project-website-dialog]")
    .forEach((element) => element.remove());
  const dialog = document.createElement("dialog");
  dialog.className = "cp-desktop-dialog cp-project-website-dialog cp-modal-register";
  dialog.dataset.projectWebsiteDialog = "";
  dialog.setAttribute("aria-labelledby", "cp-project-website-heading");
  const heading = document.createElement("h2");
  heading.id = "cp-project-website-heading";
  heading.dataset.projectWebsiteHeading = "";
  heading.textContent = say(options.locale, "Project Web Site Publisher", "سامانهٔ انتشار وب‌سایت پروژه");
  const body = document.createElement("div");
  body.dataset.projectWebsiteHost = "";
  const footer = document.createElement("div");
  footer.className = "cp-dialog-buttons";
  footer.innerHTML = `<button type="button" data-pw-action="close-dialog">${esc(
    say(options.locale, "Close", "بستن"),
  )}</button>`;
  dialog.append(heading, body, footer);
  document.body.append(dialog);

  let closed = false;
  const finish = (): void => {
    if (closed) return;
    closed = true;
    dialog.remove();
    options.onClosed?.();
  };
  const close = (): void => {
    if (typeof dialog.close === "function" && dialog.open) {
      dialog.close();
      return;
    }
    finish();
  };
  dialog.addEventListener("click", (event) => {
    if ((event.target as HTMLElement).closest("[data-pw-action='close-dialog']")) close();
  });
  dialog.addEventListener("close", finish);
  mountWorkspaceProjectWebsitePage(body, options);
  if (typeof dialog.showModal === "function") dialog.showModal();
}
