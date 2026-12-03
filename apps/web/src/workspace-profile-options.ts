/**
 * Profile Options for the Activity Usage and Resource Usage profiles.
 *
 * Help v26 opens the same dialog from a right-click inside the profile:
 * p.350 "right-click in the profile and choose Activity Usage Profile Options",
 * p.359 "right-click in the profile and choose Resource Usage Profile Options",
 * and p.396 "Change a profile's background lines" / "Show or hide a profile
 * legend" name the Graph tab options (Show Legend, 3D Bars, Background Color).
 *
 * Only options this read-only projection can honour are rendered. The Graph
 * tab also lists vertical and horizontal background lines, but those need a
 * numerical timescale axis this bar-per-period chart does not have, so they
 * are not offered instead of printing a control that changes nothing. The Data
 * tab's "Display Actual and Earned Value using Financial Period data" (p.350)
 * reads the stored financial periods, their period actual cost and the shared
 * EVM core's current snapshot; it never fabricates a historical per-period
 * Earned Value the stored facts do not carry.
 */
import type { ContextMenuItem } from "./workspace-context-menu.js";

export type ProfileSurface = "activity-usage" | "resource-usage";
export type ProfileMetric = "units" | "cost";

export type ProfileOptions = {
  showLegend: boolean;
  threeDBars: boolean;
  /** Validated `#rrggbb`, or null for the stylesheet default. */
  backgroundColor: string | null;
  /** Data tab: plot the financial-period Earned Value series (Help p.350). */
  financialPeriods: boolean;
};

export const PROFILE_OPTIONS_DEFAULTS: ProfileOptions = Object.freeze({
  showLegend: false,
  threeDBars: false,
  backgroundColor: null,
  financialPeriods: false,
});

export const PROFILE_OPTIONS_STORAGE_PREFIX = "cubi:workspace:usage-profile-options:v1";

/** The chart's stylesheet background, shown in the colour input while the default applies. */
const DEFAULT_CHART_COLOR = "#fbfcfe";

function text(locale: string, en: string, fa: string): string {
  return locale.split("-")[0] === "fa" ? fa : en;
}

function esc(value: string): string {
  return value
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function normalizeColor(value: unknown): string | null {
  return typeof value === "string" && /^#[0-9a-f]{6}$/i.test(value) ? value.toLowerCase() : null;
}

export function normalizeProfileOptions(input: unknown): ProfileOptions {
  if (!isRecord(input)) return { ...PROFILE_OPTIONS_DEFAULTS };
  return {
    showLegend: input.showLegend === true,
    threeDBars: input.threeDBars === true,
    backgroundColor: normalizeColor(input.backgroundColor),
    financialPeriods: input.financialPeriods === true,
  };
}

export function profileOptionsStorageKey(
  context: { tenant_id?: string | null; project_id: string },
  surface: ProfileSurface,
): string {
  return [
    PROFILE_OPTIONS_STORAGE_PREFIX,
    encodeURIComponent(context.tenant_id ?? ""),
    encodeURIComponent(context.project_id),
    surface,
  ].join(":");
}

export function readProfileOptions(
  storage: Pick<Storage, "getItem"> | null,
  context: { tenant_id?: string | null; project_id: string },
  surface: ProfileSurface,
): ProfileOptions {
  if (!storage) return { ...PROFILE_OPTIONS_DEFAULTS };
  try {
    const raw = storage.getItem(profileOptionsStorageKey(context, surface));
    if (!raw) return { ...PROFILE_OPTIONS_DEFAULTS };
    return normalizeProfileOptions(JSON.parse(raw) as unknown);
  } catch {
    return { ...PROFILE_OPTIONS_DEFAULTS };
  }
}

export function storeProfileOptions(
  storage: Pick<Storage, "setItem"> | null,
  context: { tenant_id?: string | null; project_id: string },
  surface: ProfileSurface,
  options: ProfileOptions,
): ProfileOptions {
  const normalized = normalizeProfileOptions(options);
  if (!storage) return normalized;
  try {
    storage.setItem(profileOptionsStorageKey(context, surface), JSON.stringify(normalized));
  } catch {
    // A blocked storage quota must not break the profile.
  }
  return normalized;
}

export function profileOptionsMenuItems(surface: ProfileSurface, locale: string): ContextMenuItem[] {
  const activity = surface === "activity-usage";
  return [{
    command: activity ? "activity-usage-profile-options" : "resource-usage-profile-options",
    label: activity
      ? text(locale, "Activity Usage Profile Options…", "تنظیمات نیم‌رخ مصرف فعالیت…")
      : text(locale, "Resource Usage Profile Options…", "تنظیمات نیم‌رخ مصرف منابع…"),
    icon: "settings",
  }];
}

export function profileChartClassName(base: string, options: ProfileOptions): string {
  return options.threeDBars ? `${base} is-3d` : base;
}

export function profileChartBackground(options: ProfileOptions): string | null {
  return options.backgroundColor ? `background-color:${options.backgroundColor}` : null;
}

/** Legend of the plotted series; shown only when the Graph tab turns it on. */
export function renderProfileLegend(
  surface: ProfileSurface,
  locale: string,
  metric: ProfileMetric = "units",
): string {
  if (surface === "resource-usage") {
    return `<ul class="cp-usage-chart-legend" data-resource-usage-legend>
      <li data-usage-legend-series="within"><i class="cp-usage-legend-swatch" aria-hidden="true"></i>${esc(text(locale, "Within availability", "در محدودهٔ دسترس‌پذیری"))}</li>
      <li data-usage-legend-series="overallocated"><i class="cp-usage-legend-swatch is-overallocated" aria-hidden="true"></i>${esc(text(locale, "Overallocated", "اضافه‌تخصیص"))}</li>
    </ul>`;
  }
  const metricLabel = metric === "cost" ? text(locale, "Cost", "هزینه") : text(locale, "Units", "واحدها");
  return `<ul class="cp-usage-profile-legend" data-usage-profile-legend>
    <li data-usage-legend-series="value"><i class="cp-usage-legend-swatch" aria-hidden="true"></i>${esc(text(
      locale,
      `${metricLabel} per stored period`,
      `${metricLabel} در هر دورهٔ ذخیره‌شده`,
    ))}</li>
  </ul>`;
}

export type ProfileOptionsBodyInput = {
  surface: ProfileSurface;
  locale: string;
  options: ProfileOptions;
  metric?: ProfileMetric;
};

export function renderProfileOptionsBody(input: ProfileOptionsBodyInput): string {
  const { surface, locale, options } = input;
  const title = surface === "activity-usage"
    ? text(locale, "Activity Usage Profile Options", "تنظیمات نیم‌رخ مصرف فعالیت")
    : text(locale, "Resource Usage Profile Options", "تنظیمات نیم‌رخ مصرف منابع");
  const metric = input.metric ?? "units";
  const dataPanel = surface === "activity-usage"
    ? `<section data-profile-options-panel="data" role="tabpanel">
        <fieldset><legend>${esc(text(locale, "Show", "نمایش"))}</legend>
          <label><input type="radio" name="profile-metric" data-profile-option="metric" value="units"${metric === "units" ? " checked" : ""}> ${esc(text(locale, "Units", "واحدها"))}</label>
          <label><input type="radio" name="profile-metric" data-profile-option="metric" value="cost"${metric === "cost" ? " checked" : ""}> ${esc(text(locale, "Cost", "هزینه"))}</label>
        </fieldset>
        <fieldset><legend>${esc(text(locale, "Earned Value", "مقدار کسب‌شده"))}</legend>
          <label><input type="checkbox" data-profile-option="financialPeriods"${options.financialPeriods ? " checked" : ""}> ${esc(text(
            locale,
            "Display Actual and Earned Value using Financial Period data",
            "نمایش مقدار واقعی و کسب‌شده با استفاده از داده‌های دورهٔ مالی",
          ))}</label>
          <p class="cp-profile-options-state">${esc(text(
            locale,
            "Planned and actual cost per stored financial period, plus the current Earned Value snapshot at the Data Date.",
            "هزینهٔ برنامه‌ای و واقعی هر دورهٔ مالی ذخیره‌شده، به‌همراه وضعیت فعلی مقدار کسب‌شده در تاریخ داده.",
          ))}</p>
        </fieldset>
      </section>`
    : "";
  const tabs = surface === "activity-usage"
    ? `<div class="cp-profile-options-tabs" role="tablist">
        <button type="button" role="tab" data-profile-options-tab="data" aria-selected="true">${esc(text(locale, "Data", "داده"))}</button>
        <button type="button" role="tab" data-profile-options-tab="graph" aria-selected="false">${esc(text(locale, "Graph", "نمودار"))}</button>
      </div>`
    : "";
  const graphHidden = surface === "activity-usage" ? " hidden" : "";
  return `<header class="cp-profile-options-head"><strong>${esc(title)}</strong>
      <button type="button" class="cp-profile-options-close" data-profile-options-cancel aria-label="${esc(text(locale, "Close", "بستن"))}">×</button>
    </header>
    ${tabs}
    ${dataPanel}
    <section data-profile-options-panel="graph" role="tabpanel"${graphHidden}>
      <fieldset><legend>${esc(text(locale, "Graph", "نمودار"))}</legend>
        <label><input type="checkbox" data-profile-option="showLegend"${options.showLegend ? " checked" : ""}> ${esc(text(locale, "Show Legend", "نمایش راهنما"))}</label>
        <label><input type="checkbox" data-profile-option="threeDBars"${options.threeDBars ? " checked" : ""}> ${esc(text(locale, "3D Bars", "میله‌های سه‌بعدی"))}</label>
        <label>${esc(text(locale, "Background Color", "رنگ پس‌زمینه"))}
          <input type="color" data-profile-option="backgroundColor" value="${esc(options.backgroundColor ?? DEFAULT_CHART_COLOR)}">
          <button type="button" data-profile-options-reset-color>${esc(text(locale, "Default", "پیش‌فرض"))}</button>
        </label>
        <p class="cp-profile-options-state" data-profile-background-state>${esc(options.backgroundColor === null
          ? text(locale, "Background: default", "پس‌زمینه: پیش‌فرض")
          : text(locale, "Background: custom colour", "پس‌زمینه: رنگ سفارشی"))}</p>
      </fieldset>
    </section>
    <footer class="cp-profile-options-foot">
      <button type="button" data-profile-options-default>${esc(text(locale, "Default", "پیش‌فرض"))}</button>
      <button type="button" data-profile-options-cancel>${esc(text(locale, "Cancel", "انصراف"))}</button>
      <button type="button" data-profile-options-ok>${esc(text(locale, "OK", "تأیید"))}</button>
    </footer>`;
}

export function renderProfileOptionsDialog(input: ProfileOptionsBodyInput): string {
  return `<dialog class="cp-profile-options" data-profile-options-dialog data-profile-surface="${input.surface}" aria-label="${esc(
    input.surface === "activity-usage"
      ? text(input.locale, "Activity Usage Profile Options", "تنظیمات نیم‌رخ مصرف فعالیت")
      : text(input.locale, "Resource Usage Profile Options", "تنظیمات نیم‌رخ مصرف منابع"),
  )}">
    <div data-profile-options-body>${renderProfileOptionsBody(input)}</div>
  </dialog>`;
}

export type ProfileOptionsApply = {
  options: ProfileOptions;
  metric: ProfileMetric | null;
};

/**
 * Opens the modal options dialog over the profile surface. The draft is local,
 * so Cancel leaves the stored options untouched; OK hands the draft to
 * `onApply`, which persists it and repaints the surface.
 */
export function openProfileOptionsDialog(input: {
  host: HTMLElement;
  surface: ProfileSurface;
  locale: string;
  options: ProfileOptions;
  metric?: ProfileMetric;
  onApply: (result: ProfileOptionsApply) => void;
}): void {
  input.host.querySelectorAll<HTMLElement>("[data-profile-options-dialog]").forEach((element) => element.remove());
  const template = document.createElement("template");
  template.innerHTML = renderProfileOptionsDialog({
    surface: input.surface,
    locale: input.locale,
    options: input.options,
    metric: input.metric,
  }).trim();
  const dialog = template.content.firstElementChild as HTMLDialogElement | null;
  if (!dialog) return;
  input.host.appendChild(dialog);
  const body = dialog.querySelector<HTMLElement>("[data-profile-options-body]");
  let draft: ProfileOptions = { ...input.options };
  let metric: ProfileMetric | null = input.metric ?? null;

  const close = (): void => {
    dialog.remove();
  };

  const mount = (): void => {
    if (!body) return;
    body.innerHTML = renderProfileOptionsBody({
      surface: input.surface,
      locale: input.locale,
      options: draft,
      metric: input.metric,
    });
    body.querySelectorAll<HTMLElement>("[data-profile-options-tab]").forEach((button) => {
      button.addEventListener("click", () => {
        const tab = button.dataset.profileOptionsTab;
        body.querySelectorAll<HTMLElement>("[data-profile-options-tab]").forEach((other) => {
          other.setAttribute("aria-selected", String(other === button));
        });
        body.querySelectorAll<HTMLElement>("[data-profile-options-panel]").forEach((panel) => {
          panel.hidden = panel.dataset.profileOptionsPanel !== tab;
        });
      });
    });
    body.querySelectorAll<HTMLInputElement>("[data-profile-option]").forEach((field) => {
      field.addEventListener("change", () => {
        const name = field.dataset.profileOption;
        if (name === "metric") {
          metric = field.value === "cost" ? "cost" : "units";
        } else if (name === "showLegend" || name === "threeDBars" || name === "financialPeriods") {
          draft = { ...draft, [name]: field.checked };
        } else if (name === "backgroundColor") {
          draft = { ...draft, backgroundColor: normalizeColor(field.value) };
          const state = body.querySelector<HTMLElement>("[data-profile-background-state]");
          if (state) {
            state.textContent = draft.backgroundColor === null
              ? text(input.locale, "Background: default", "پس‌زمینه: پیش‌فرض")
              : text(input.locale, "Background: custom colour", "پس‌زمینه: رنگ سفارشی");
          }
        }
      });
    });
    body.querySelector("[data-profile-options-reset-color]")?.addEventListener("click", () => {
      draft = { ...draft, backgroundColor: null };
      mount();
    });
    body.querySelector("[data-profile-options-default]")?.addEventListener("click", () => {
      draft = { ...PROFILE_OPTIONS_DEFAULTS };
      metric = input.metric ?? null;
      mount();
    });
    body.querySelectorAll("[data-profile-options-cancel]").forEach((button) => {
      button.addEventListener("click", close);
    });
    body.querySelector("[data-profile-options-ok]")?.addEventListener("click", () => {
      const result: ProfileOptionsApply = { options: normalizeProfileOptions(draft), metric };
      close();
      input.onApply(result);
    });
  };

  mount();
  dialog.addEventListener("close", () => dialog.remove());
  dialog.addEventListener("cancel", () => dialog.remove());
  dialog.showModal();
}
