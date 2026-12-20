/**
 * Activity Network layout options, user-positioned boxes, the Auto-Reorganization hold and the
 * Activity Box Template tab.
 *
 * Help v26 authority (engineering-v26/pages.txt):
 * - Ch.7 "Customize the Activity Network layout" (:18850-18873, printed page 22 of 48): the
 *   Activity Network Layout tab carries Organization Options (Organize Along the Top / Organize
 *   Centered, :18855-18857), Adjust to Show All Relationships (:18858-18861), Always Zoom to Best
 *   Fit After Reorganize (:18862-18863), Show Progress (:18864), vertical and horizontal spacing
 *   factors (:18865-18866), and the Network Order Options (Longest on Top / Shortest on Top,
 *   :18867-18870). "To preview your changes, click Apply." (:18871)
 * - Ch.7 "Reorganize the Activity Network layout" (:18883-18895, printed page 22 of 48): right-click
 *   in the layout, Reorganize moves every box the operator has not positioned; Reorganize All moves
 *   every box including the positioned ones.
 * - Ch.7 "Customize the activity box layout" (:18901-18924, printed page 23 of 48) and "Change
 *   activity box fonts and colors" (:18926-18939) and "Select the activity box layout"
 *   (:18941-18948): the Activity Box Template tab selects a predefined box layout, edits the box
 *   fields (Field Name, Width, Height, move up/down, Delete), sets the Total Width, Font, Back
 *   Color and Box Color, and previews with Apply.
 * - Ch.14 "Activity Box Template tab - Activity Network Options dialog box" (:28144-28156) and
 *   "Activity Network Options dialog box" (:28323-28335): tabs, Apply, Copy From.
 * - Ch.11 "Reorganizing window data automatically" (:24285-24303, printed page 26 of 31) and
 *   "Enable or disable auto-reorganization" (:24317-24339): while Tools > Disable
 *   Auto-Reorganization is on for the active window, data changes hold the window's order still,
 *   and changing views, applying a filter, cut, copy, paste or refresh reorganizes regardless.
 *
 * The option set, the positioned boxes and the held positions are presentation-only and persist
 * per tenant/project/window in browser storage, the same pattern the network zoom and the top
 * layout already use. Help's "Save Network Positions" / "Open Network Positions" ANP interchange
 * file and Copy From another layout are not reproduced here; those remaining gaps are named on the
 * matrix row.
 */
import type { WorkspaceIconName } from "./workspace-icons.js";

export type NetworkOrganize = "top" | "centered";
export type NetworkOrder = "longest-top" | "shortest-top";

export type NetworkBoxFieldId =
  | "id"
  | "code"
  | "name"
  | "progress"
  | "start"
  | "finish"
  | "duration"
  | "total_float"
  | "critical";

export type NetworkBoxField = {
  field: NetworkBoxFieldId;
  width: number;
  height: number;
};

export type NetworkBoxPreset = "default" | "compact" | "custom";

export type NetworkBoxTemplate = {
  preset: NetworkBoxPreset;
  fields: NetworkBoxField[];
  totalWidth: number;
  fontFamily: string;
  backColor: string | null;
  boxColor: string | null;
};

export type ActivityNetworkOptions = {
  organize: NetworkOrganize;
  adjustToShowAllRelationships: boolean;
  alwaysZoomToBestFit: boolean;
  showProgress: boolean;
  verticalSpacing: number;
  horizontalSpacing: number;
  order: NetworkOrder;
  boxTemplate: NetworkBoxTemplate;
};

export type ActivityNetworkPosition = { x: number; y: number };

export type NetworkMenuScope = {
  tenant_id?: string | null;
  project_id: string;
};

export const NETWORK_BOX_FIELDS: ReadonlyArray<{ id: NetworkBoxFieldId; en: string; fa: string }> = Object.freeze([
  { id: "id", en: "Activity ID", fa: "شناسه فعالیت" },
  { id: "code", en: "Activity Code", fa: "کد فعالیت" },
  { id: "name", en: "Activity Name", fa: "نام فعالیت" },
  { id: "progress", en: "Progress %", fa: "درصد پیشرفت" },
  { id: "start", en: "Start", fa: "شروع" },
  { id: "finish", en: "Finish", fa: "پایان" },
  { id: "duration", en: "Duration", fa: "مدت" },
  { id: "total_float", en: "Total Float", fa: "شناوری کل" },
  { id: "critical", en: "Critical", fa: "بحرانی" },
]);

export const NETWORK_BOX_FONTS: ReadonlyArray<{ id: string; css: string; en: string; fa: string }> = Object.freeze([
  { id: "ui-monospace", css: "ui-monospace, SFMono-Regular, Menlo, monospace", en: "Monospace", fa: "تک‌فاصله" },
  { id: "system-ui", css: "system-ui, -apple-system, 'Segoe UI', sans-serif", en: "System UI", fa: "قلم سیستم" },
  { id: "Arial", css: "Arial, sans-serif", en: "Arial", fa: "Arial" },
  { id: "Tahoma", css: "Tahoma, sans-serif", en: "Tahoma", fa: "Tahoma" },
  { id: "Courier New", css: "'Courier New', monospace", en: "Courier New", fa: "Courier New" },
]);

export const NETWORK_BOX_MIN_WIDTH = 120;
export const NETWORK_BOX_MAX_WIDTH = 480;
export const NETWORK_BOX_MIN_HEIGHT = 62;
export const NETWORK_BOX_FIELD_MIN_WIDTH = 20;
export const NETWORK_BOX_FIELD_MAX_WIDTH = 480;
export const NETWORK_BOX_FIELD_MIN_HEIGHT = 12;
export const NETWORK_BOX_FIELD_MAX_HEIGHT = 120;
export const NETWORK_BOX_MAX_FIELDS = 12;
export const NETWORK_BOX_PADDING_X = 12;
export const NETWORK_BOX_PADDING_Y = 10;
export const NETWORK_BOX_DEFAULT_BACK_COLOR = "#f7f9fb";
export const NETWORK_BOX_DEFAULT_BOX_COLOR = "#ffffff";

export const NETWORK_SPACING_MIN = 0.5;
export const NETWORK_SPACING_MAX = 4;
export const NETWORK_OPTIONS_STORAGE_PREFIX = "cubi:workspace:network-options:v1";
export const NETWORK_POSITIONS_STORAGE_PREFIX = "cubi:workspace:network-positions:v1";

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

function truncate(value: string, max: number): string {
  return value.length > max ? `${value.slice(0, Math.max(0, max - 1))}…` : value;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function clampInteger(value: unknown, min: number, max: number, fallback: number): number {
  const numeric = typeof value === "number" ? value : Number(value);
  if (!Number.isFinite(numeric)) return fallback;
  return Math.min(max, Math.max(min, Math.round(numeric)));
}

function normalizeHexColor(value: unknown): string | null {
  return typeof value === "string" && /^#[0-9a-f]{6}$/i.test(value) ? value.toLowerCase() : null;
}

function defaultBoxTemplate(): NetworkBoxTemplate {
  return {
    preset: "default",
    fields: [
      { field: "id", width: 150, height: 18 },
      { field: "name", width: 170, height: 18 },
    ],
    totalWidth: 190,
    fontFamily: "ui-monospace",
    backColor: null,
    boxColor: null,
  };
}

function compactBoxTemplate(): NetworkBoxTemplate {
  return {
    preset: "compact",
    fields: [{ field: "id", width: 140, height: 18 }],
    totalWidth: 170,
    fontFamily: "ui-monospace",
    backColor: null,
    boxColor: null,
  };
}

/** The predefined Activity Box Template choices Help names (:18941-18948). */
export function networkBoxPreset(preset: "default" | "compact"): NetworkBoxTemplate {
  return preset === "compact" ? compactBoxTemplate() : defaultBoxTemplate();
}

export function normalizeNetworkBoxFieldId(value: unknown): NetworkBoxFieldId | null {
  return NETWORK_BOX_FIELDS.some((entry) => entry.id === value) ? (value as NetworkBoxFieldId) : null;
}

export function normalizeNetworkBoxTemplate(input: unknown): NetworkBoxTemplate {
  if (!isRecord(input)) return defaultBoxTemplate();
  const rawFields = Array.isArray(input.fields) ? input.fields : [];
  const fields: NetworkBoxField[] = [];
  for (const raw of rawFields.slice(0, NETWORK_BOX_MAX_FIELDS)) {
    if (!isRecord(raw)) continue;
    const field = normalizeNetworkBoxFieldId(raw.field);
    if (!field) continue;
    fields.push({
      field,
      width: clampInteger(raw.width, NETWORK_BOX_FIELD_MIN_WIDTH, NETWORK_BOX_FIELD_MAX_WIDTH, 150),
      height: clampInteger(raw.height, NETWORK_BOX_FIELD_MIN_HEIGHT, NETWORK_BOX_FIELD_MAX_HEIGHT, 18),
    });
  }
  const preset: NetworkBoxPreset = input.preset === "default" || input.preset === "compact" ? input.preset : "custom";
  const fontFamily = NETWORK_BOX_FONTS.some((entry) => entry.id === input.fontFamily) ? (input.fontFamily as string) : "ui-monospace";
  return {
    preset,
    fields: fields.length ? fields : defaultBoxTemplate().fields,
    totalWidth: clampInteger(input.totalWidth, NETWORK_BOX_MIN_WIDTH, NETWORK_BOX_MAX_WIDTH, 190),
    fontFamily,
    backColor: normalizeHexColor(input.backColor),
    boxColor: normalizeHexColor(input.boxColor),
  };
}

export function networkBoxFontCss(fontFamily: string): string {
  return NETWORK_BOX_FONTS.find((entry) => entry.id === fontFamily)?.css ?? NETWORK_BOX_FONTS[0]!.css;
}

/** Box width and height: Total Width plus the stacked field heights, never smaller than default 190×62. */
export function networkBoxSize(rawTemplate: unknown): { width: number; height: number } {
  const template = normalizeNetworkBoxTemplate(rawTemplate);
  const contentHeight = template.fields.reduce((sum, entry) => sum + entry.height, 0);
  return {
    width: template.totalWidth,
    height: Math.max(NETWORK_BOX_MIN_HEIGHT, Math.round(NETWORK_BOX_PADDING_Y * 2 + contentHeight)),
  };
}

export const NETWORK_OPTIONS_DEFAULTS: ActivityNetworkOptions = Object.freeze({
  organize: "top",
  adjustToShowAllRelationships: false,
  alwaysZoomToBestFit: false,
  showProgress: true,
  verticalSpacing: 1,
  horizontalSpacing: 1,
  order: "longest-top",
  boxTemplate: defaultBoxTemplate(),
});

export function clampNetworkSpacing(value: unknown): number {
  const numeric = typeof value === "number" ? value : Number(value);
  if (!Number.isFinite(numeric)) return 1;
  return Math.min(NETWORK_SPACING_MAX, Math.max(NETWORK_SPACING_MIN, Math.round(numeric * 4) / 4));
}

export function normalizeNetworkOptions(input: unknown): ActivityNetworkOptions {
  if (!isRecord(input)) {
    return { ...NETWORK_OPTIONS_DEFAULTS, boxTemplate: defaultBoxTemplate() };
  }
  return {
    organize: input.organize === "centered" ? "centered" : "top",
    adjustToShowAllRelationships: input.adjustToShowAllRelationships === true,
    alwaysZoomToBestFit: input.alwaysZoomToBestFit === true,
    showProgress: input.showProgress !== false,
    verticalSpacing: clampNetworkSpacing(input.verticalSpacing),
    horizontalSpacing: clampNetworkSpacing(input.horizontalSpacing),
    order: input.order === "shortest-top" ? "shortest-top" : "longest-top",
    boxTemplate: normalizeNetworkBoxTemplate(input.boxTemplate),
  };
}

function normalizePosition(value: unknown): ActivityNetworkPosition | null {
  if (!isRecord(value)) return null;
  const x = Number(value.x);
  const y = Number(value.y);
  if (!Number.isFinite(x) || !Number.isFinite(y)) return null;
  return { x: Math.max(0, Math.round(x)), y: Math.max(0, Math.round(y)) };
}

export function normalizeNetworkPositions(input: unknown): Record<string, ActivityNetworkPosition> {
  if (!isRecord(input)) return {};
  const positions: Record<string, ActivityNetworkPosition> = {};
  for (const [id, raw] of Object.entries(input)) {
    if (!id) continue;
    const position = normalizePosition(raw);
    if (position) positions[id] = position;
  }
  return positions;
}

export function networkOptionsStorageKey(scope: NetworkMenuScope, windowKey = "schedule"): string {
  return [
    NETWORK_OPTIONS_STORAGE_PREFIX,
    encodeURIComponent(scope.tenant_id ?? ""),
    encodeURIComponent(scope.project_id),
    windowKey,
  ].join(":");
}

export function networkPositionsStorageKey(scope: NetworkMenuScope, windowKey = "schedule"): string {
  return [
    NETWORK_POSITIONS_STORAGE_PREFIX,
    encodeURIComponent(scope.tenant_id ?? ""),
    encodeURIComponent(scope.project_id),
    windowKey,
  ].join(":");
}

type ReadStorage = Pick<Storage, "getItem"> | null | undefined;
type WriteStorage = Pick<Storage, "setItem"> | null | undefined;

export function readNetworkOptions(
  storage: ReadStorage,
  scope: NetworkMenuScope,
  windowKey = "schedule",
): ActivityNetworkOptions {
  if (!storage) return normalizeNetworkOptions(null);
  try {
    const raw = storage.getItem(networkOptionsStorageKey(scope, windowKey));
    if (!raw) return normalizeNetworkOptions(null);
    return normalizeNetworkOptions(JSON.parse(raw) as unknown);
  } catch {
    return normalizeNetworkOptions(null);
  }
}

export function storeNetworkOptions(
  storage: WriteStorage,
  scope: NetworkMenuScope,
  windowKey: string,
  options: unknown,
): ActivityNetworkOptions {
  const normalized = normalizeNetworkOptions(options);
  if (!storage) return normalized;
  try {
    storage.setItem(networkOptionsStorageKey(scope, windowKey), JSON.stringify(normalized));
  } catch {
    // Blocked storage must not break the network view.
  }
  return normalized;
}

export function readNetworkPositions(
  storage: ReadStorage,
  scope: NetworkMenuScope,
  windowKey = "schedule",
): Record<string, ActivityNetworkPosition> {
  if (!storage) return {};
  try {
    const raw = storage.getItem(networkPositionsStorageKey(scope, windowKey));
    if (!raw) return {};
    return normalizeNetworkPositions(JSON.parse(raw) as unknown);
  } catch {
    return {};
  }
}

export function storeNetworkPositions(
  storage: WriteStorage,
  scope: NetworkMenuScope,
  windowKey: string,
  positions: unknown,
): Record<string, ActivityNetworkPosition> {
  const normalized = normalizeNetworkPositions(positions);
  if (!storage) return normalized;
  try {
    storage.setItem(networkPositionsStorageKey(scope, windowKey), JSON.stringify(normalized));
  } catch {
    // Blocked storage must not break the drag itself.
  }
  return normalized;
}

type HeldEntry = {
  epoch: number;
  positions: Record<string, ActivityNetworkPosition>;
};

/**
 * Held positions live per controller instance, so two workspace hosts (or two tests) never read
 * each other's Auto-Reorganization snapshot. The map is keyed by project/window.
 */
const heldByController = new WeakMap<object, Map<string, HeldEntry>>();

/**
 * Resolves the coordinates the network paints with the Auto-Reorganization switch applied.
 *
 * Help Ch.11: while Disable Auto-Reorganization is on for the active window, adding or removing
 * data must not reorganize the boxes that are already on screen. The first render after the switch
 * is turned off snapshots the organized positions; later renders keep those coordinates for every
 * node that existed and slot a new node at the position the layout calculator chose, then keep
 * that place too. `reorganize()` in the controller advances its epoch, which releases the snapshot
 * so the next render organizes again while the switch itself stays off. User-positioned boxes
 * always win over both.
 */
export function resolveNetworkPositions(input: {
  computed: Record<string, ActivityNetworkPosition>;
  user: Readonly<Record<string, ActivityNetworkPosition>>;
  disabled: boolean;
  controller?: object;
  key: string;
  epoch: number;
}): Record<string, ActivityNetworkPosition> {
  const effective: Record<string, ActivityNetworkPosition> = { ...input.computed };
  if (input.disabled && input.controller) {
    let map = heldByController.get(input.controller);
    if (!map) {
      map = new Map();
      heldByController.set(input.controller, map);
    }
    let entry = map.get(input.key);
    if (!entry || entry.epoch !== input.epoch) {
      entry = { epoch: input.epoch, positions: { ...input.computed } };
      map.set(input.key, entry);
    } else {
      const next: Record<string, ActivityNetworkPosition> = {};
      for (const id of Object.keys(input.computed)) {
        const held = entry.positions[id];
        next[id] = held ? { ...held } : { ...input.computed[id] };
      }
      entry.positions = next;
    }
    for (const id of Object.keys(input.computed)) {
      const held = entry.positions[id];
      if (held) effective[id] = { ...held };
    }
  }
  for (const [id, position] of Object.entries(input.user)) {
    if (id in effective) effective[id] = { ...position };
  }
  return effective;
}

/** Drops the held snapshot so the next render reorganizes while the switch stays off. */
export function releaseNetworkHold(controller: object | undefined, key: string): void {
  if (!controller) return;
  const map = heldByController.get(controller);
  if (!map) return;
  map.delete(key);
}

/** Converts a pointer drag in rendered pixels into the unscaled viewBox coordinate of the box. */
export function movedNetworkPosition(
  start: ActivityNetworkPosition,
  deltaX: number,
  deltaY: number,
  scale: number,
): ActivityNetworkPosition {
  const factor = Number.isFinite(scale) && scale > 0 ? scale : 1;
  return {
    x: Math.max(0, Math.round(start.x + deltaX / factor)),
    y: Math.max(0, Math.round(start.y + deltaY / factor)),
  };
}

export function networkOptionsMenuItems(locale: string): { command: string; label: string; icon: WorkspaceIconName }[] {
  return [
    {
      command: "network-options",
      label: text(locale, "Activity Network Options…", "گزینه‌های شبکهٔ فعالیت‌ها…"),
      icon: "settings",
    },
  ];
}

const BOX_SAMPLE_VALUES: Record<NetworkBoxFieldId, string> = {
  id: "A100",
  code: "A100",
  name: "Sample activity",
  progress: "50%",
  start: "2026-01-05",
  finish: "2026-01-12",
  duration: "5d",
  total_float: "0d",
  critical: "No",
};

export function renderNetworkBoxPreview(rawTemplate: unknown, locale: string): string {
  const template = normalizeNetworkBoxTemplate(rawTemplate);
  const size = networkBoxSize(template);
  const fontCss = networkBoxFontCss(template.fontFamily);
  let cursor = NETWORK_BOX_PADDING_Y;
  const texts = template.fields.map((entry) => {
    const baseline = cursor + entry.height - 4;
    const capacity = Math.max(4, Math.floor((entry.width - 4) / 7));
    const value = truncate(BOX_SAMPLE_VALUES[entry.field], capacity);
    cursor += entry.height;
    return `<text class="cp-network-box-preview-text" x="${NETWORK_BOX_PADDING_X}" y="${baseline}" data-network-box-sample-field="${entry.field}" style="font-family:${esc(fontCss)}">${esc(value)}</text>`;
  }).join("");
  const backColor = template.backColor ?? NETWORK_BOX_DEFAULT_BACK_COLOR;
  const boxColor = template.boxColor ?? NETWORK_BOX_DEFAULT_BOX_COLOR;
  return `<svg class="cp-network-box-preview-svg" width="${size.width}" height="${size.height}" viewBox="0 0 ${size.width} ${size.height}" data-network-box-sample role="img" aria-label="${esc(text(locale, "Activity box sample", "نمونهٔ کادر فعالیت"))}" style="background-color:${esc(backColor)}"><rect x="0" y="0" width="${size.width}" height="${size.height}" rx="8" style="fill:${esc(boxColor)};stroke:#9db4cc" />${texts}</svg>`;
}

export type NetworkOptionsTab = "box-template" | "layout";

function renderBoxTemplatePanel(locale: string, options: ActivityNetworkOptions, template: NetworkBoxTemplate): string {
  const label = (en: string, fa: string): string => esc(text(locale, en, fa));
  const fontOptions = NETWORK_BOX_FONTS
    .map((entry) => `<option value="${esc(entry.id)}"${template.fontFamily === entry.id ? " selected" : ""}>${esc(text(locale, entry.en, entry.fa))}</option>`)
    .join("");
  const rows = template.fields.map((entry, index) => {
    const fieldOptions = NETWORK_BOX_FIELDS
      .map((field) => `<option value="${field.id}"${entry.field === field.id ? " selected" : ""}>${esc(text(locale, field.en, field.fa))}</option>`)
      .join("");
    return `<li class="cp-network-box-field-row" data-network-box-field-row data-index="${index}">
      <select data-network-box-field data-index="${index}" aria-label="${label("Field Name", "نام فیلد")}">${fieldOptions}</select>
      <input type="number" data-network-box-field-width data-index="${index}" min="${NETWORK_BOX_FIELD_MIN_WIDTH}" max="${NETWORK_BOX_FIELD_MAX_WIDTH}" step="1" value="${entry.width}" aria-label="${label("Width", "عرض")}">
      <input type="number" data-network-box-field-height data-index="${index}" min="${NETWORK_BOX_FIELD_MIN_HEIGHT}" max="${NETWORK_BOX_FIELD_MAX_HEIGHT}" step="1" value="${entry.height}" aria-label="${label("Height", "ارتفاع")}">
      <button type="button" data-network-box-move="up" data-index="${index}" title="${label("Move Field Up", "انتقال فیلد به بالا")}" aria-label="${label("Move Field Up", "انتقال فیلد به بالا")}"${index === 0 ? " disabled" : ""}>↑</button>
      <button type="button" data-network-box-move="down" data-index="${index}" title="${label("Move Field Down", "انتقال فیلد به پایین")}" aria-label="${label("Move Field Down", "انتقال فیلد به پایین")}"${index === template.fields.length - 1 ? " disabled" : ""}>↓</button>
      <button type="button" data-network-box-delete data-index="${index}" title="${label("Delete Field", "حذف فیلد")}" aria-label="${label("Delete Field", "حذف فیلد")}"${template.fields.length <= 1 ? " disabled" : ""}>×</button>
    </li>`;
  }).join("");
  return `<section data-network-options-panel="box-template" role="tabpanel">
      <fieldset><legend>${label("Activity Box Template", "الگوی کادر فعالیت")}</legend>
        <label>${label("Box Template", "الگوی کادر")}
          <select data-network-box-preset>
            <option value="default"${template.preset === "default" ? " selected" : ""}>${label("Default (ID and Name)", "پیش‌فرض (شناسه و نام)")}</option>
            <option value="compact"${template.preset === "compact" ? " selected" : ""}>${label("Compact (ID)", "فشرده (شناسه)")}</option>
            <option value="custom"${template.preset === "custom" ? " selected" : ""}>${label("Custom", "سفارشی")}</option>
          </select>
        </label>
        <div class="cp-network-box-preview" data-network-box-preview>${renderNetworkBoxPreview(template, locale)}</div>
        <ul class="cp-network-box-fields" data-network-box-fields>${rows}</ul>
        <button type="button" data-network-box-add${template.fields.length >= NETWORK_BOX_MAX_FIELDS ? " disabled" : ""}>${label("Add", "افزودن")}</button>
        <label>${label("Total Width", "عرض کل")}
          <input type="number" data-network-box-total-width min="${NETWORK_BOX_MIN_WIDTH}" max="${NETWORK_BOX_MAX_WIDTH}" step="1" value="${template.totalWidth}">
        </label>
      </fieldset>
      <fieldset><legend>${label("Font & Colors", "قلم و رنگ‌ها")}</legend>
        <label>${label("Font", "قلم")} <select data-network-box-font>${fontOptions}</select></label>
        <label>${label("Back Color", "رنگ پس‌زمینه")} <input type="color" data-network-box-back value="${esc(template.backColor ?? NETWORK_BOX_DEFAULT_BACK_COLOR)}"></label>
        <label>${label("Box Color", "رنگ کادر")} <input type="color" data-network-box-box value="${esc(template.boxColor ?? NETWORK_BOX_DEFAULT_BOX_COLOR)}"></label>
      </fieldset>
    </section>`;
}

export function renderNetworkOptionsBody(
  locale: string,
  rawOptions: unknown,
  activeTab: NetworkOptionsTab = "layout",
): string {
  const options = normalizeNetworkOptions(rawOptions);
  const label = (en: string, fa: string): string => esc(text(locale, en, fa));
  const tabs = `<div class="cp-network-options-tabs" role="tablist">
      <button type="button" role="tab" data-network-options-tab="box-template" aria-selected="${activeTab === "box-template" ? "true" : "false"}">${label("Activity Box Template", "الگوی کادر فعالیت")}</button>
      <button type="button" role="tab" data-network-options-tab="layout" aria-selected="${activeTab === "layout" ? "true" : "false"}">${label("Activity Network Layout", "چیدمان شبکهٔ فعالیت‌ها")}</button>
    </div>`;
  const boxPanel = renderBoxTemplatePanel(locale, options, options.boxTemplate);
  const layoutHidden = activeTab === "layout" ? "" : " hidden";
  const boxHidden = activeTab === "box-template" ? "" : " hidden";
  const boxPanelWithVisibility = boxPanel.replace('<section data-network-options-panel="box-template" role="tabpanel">', `<section data-network-options-panel="box-template" role="tabpanel"${boxHidden}>`);
  return `${tabs}${boxPanelWithVisibility}<section data-network-options-panel="layout" role="tabpanel"${layoutHidden}>
      <fieldset><legend>${label("Organization Options", "گزینه‌های سازمان‌دهی")}</legend>
        <label><input type="radio" name="network-organize" data-network-option="organize" value="top"${options.organize === "top" ? " checked" : ""}> ${label("Organize Along the Top", "سازمان‌دهی در بالای صفحه")}</label>
        <label><input type="radio" name="network-organize" data-network-option="organize" value="centered"${options.organize === "centered" ? " checked" : ""}> ${label("Organize Centered", "سازمان‌دهی در مرکز")}</label>
        <label><input type="checkbox" data-network-option="adjustToShowAllRelationships"${options.adjustToShowAllRelationships ? " checked" : ""}> ${label("Adjust to Show All Relationships", "تنظیم برای نمایش همهٔ روابط")}</label>
        <label><input type="checkbox" data-network-option="alwaysZoomToBestFit"${options.alwaysZoomToBestFit ? " checked" : ""}> ${label("Always Zoom to Best Fit After Reorganize", "همیشه پس از سازمان‌دهی برای بهترین جاگیری بزرگ‌نمایی کن")}</label>
        <label><input type="checkbox" data-network-option="showProgress"${options.showProgress ? " checked" : ""}> ${label("Show Progress", "نمایش پیشرفت")}</label>
        <label>${label("Vertical spacing factor", "ضریب فاصلهٔ عمودی")}
          <input type="number" data-network-option="verticalSpacing" min="${NETWORK_SPACING_MIN}" max="${NETWORK_SPACING_MAX}" step="0.25" value="${options.verticalSpacing}">
        </label>
        <label>${label("Horizontal spacing factor", "ضریب فاصلهٔ افقی")}
          <input type="number" data-network-option="horizontalSpacing" min="${NETWORK_SPACING_MIN}" max="${NETWORK_SPACING_MAX}" step="0.25" value="${options.horizontalSpacing}">
        </label>
      </fieldset>
      <fieldset><legend>${label("Network Order Options", "گزینه‌های ترتیب شبکه")}</legend>
        <label><input type="radio" name="network-order" data-network-option="order" value="longest-top"${options.order === "longest-top" ? " checked" : ""}> ${label("Longest on Top", "بلندترین در بالا")}</label>
        <label><input type="radio" name="network-order" data-network-option="order" value="shortest-top"${options.order === "shortest-top" ? " checked" : ""}> ${label("Shortest on Top", "کوتاه‌ترین در بالا")}</label>
      </fieldset>
      <p class="cp-network-options-note">${label(
        "Changes apply to the Activity Network layout only and never alter schedule data. Use Apply to preview them.",
        "تغییرات فقط روی چیدمان شبکهٔ فعالیت‌ها اعمال می‌شوند و هرگز دادهٔ زمان‌بندی را تغییر نمی‌دهند. برای پیش‌نمایش از اعمال استفاده کنید.",
      )}</p>
    </section>
    <footer class="cp-network-options-foot">
      <button type="button" data-network-options-cancel>${label("Cancel", "انصراف")}</button>
      <button type="button" data-network-options-apply>${label("Apply", "اعمال")}</button>
      <button type="button" data-network-options-ok>${label("OK", "تأیید")}</button>
    </footer>`;
}

export function renderNetworkOptionsDialog(locale: string, rawOptions: unknown): string {
  const title = esc(text(locale, "Activity Network Options", "گزینه‌های شبکهٔ فعالیت‌ها"));
  return `<dialog class="cp-network-options-dialog" data-network-options-dialog aria-label="${title}">
    <header class="cp-network-options-head"><strong>${title}</strong>
      <button type="button" class="cp-network-options-close" data-network-options-cancel aria-label="${esc(text(locale, "Close", "بستن"))}">×</button>
    </header>
    <div data-network-options-body>${renderNetworkOptionsBody(locale, rawOptions)}</div>
  </dialog>`;
}

type NetworkOptionsDraft = ActivityNetworkOptions;

/**
 * Opens Help's Activity Network Options dialog. Apply persists and repaints while the dialog stays
 * open for the next preview; OK applies and closes; Cancel closes leaving the stored options
 * untouched. The dialog is mounted on the document body so a workspace repaint does not tear it
 * down mid-preview.
 */
export function openNetworkOptionsDialog(input: {
  host: HTMLElement;
  locale: string;
  options: ActivityNetworkOptions;
  onApply: (options: ActivityNetworkOptions) => void;
  onClose?: () => void;
}): void {
  const doc = input.host.ownerDocument ?? (typeof document !== "undefined" ? document : null);
  const body = doc?.body ?? input.host;
  doc?.querySelectorAll?.("[data-network-options-dialog]").forEach((element) => element.remove());
  const template = doc?.createElement?.("template") ?? null;
  let dialog: HTMLDialogElement | null = null;
  if (template) {
    template.innerHTML = renderNetworkOptionsDialog(input.locale, input.options).trim();
    dialog = template.content.firstElementChild as HTMLDialogElement | null;
    if (dialog) body.appendChild(dialog);
  }
  if (!dialog) return;
  const mount = dialog.querySelector<HTMLElement>("[data-network-options-body]");
  let draft: NetworkOptionsDraft = normalizeNetworkOptions(input.options);
  let activeTab: NetworkOptionsTab = "layout";
  const renderBody = (): void => {
    if (!mount) return;
    mount.innerHTML = renderNetworkOptionsBody(input.locale, draft, activeTab);
  };
  const readDraft = (): NetworkOptionsDraft => {
    if (!mount) return normalizeNetworkOptions(draft);
    const next: Record<string, unknown> = { ...draft };
    mount.querySelectorAll<HTMLInputElement>("[data-network-option]").forEach((field) => {
      const key = field.dataset.networkOption;
      if (!key) return;
      if (field.type === "checkbox") next[key] = field.checked;
      else if (field.type === "radio") {
        if (field.checked) next[key] = field.value;
      } else if (field.type === "number") next[key] = field.value;
    });
    const rows = Array.from(mount.querySelectorAll<HTMLElement>("[data-network-box-field-row]"));
    const fields = rows.map((row) => ({
      field: row.querySelector<HTMLSelectElement>("[data-network-box-field]")?.value ?? "",
      width: row.querySelector<HTMLInputElement>("[data-network-box-field-width]")?.value ?? "",
      height: row.querySelector<HTMLInputElement>("[data-network-box-field-height]")?.value ?? "",
    }));
    next.boxTemplate = {
      preset: mount.querySelector<HTMLSelectElement>("[data-network-box-preset]")?.value ?? draft.boxTemplate.preset,
      fields,
      totalWidth: mount.querySelector<HTMLInputElement>("[data-network-box-total-width]")?.value ?? draft.boxTemplate.totalWidth,
      fontFamily: mount.querySelector<HTMLSelectElement>("[data-network-box-font]")?.value ?? draft.boxTemplate.fontFamily,
      backColor: mount.querySelector<HTMLInputElement>("[data-network-box-back]")?.value ?? draft.boxTemplate.backColor,
      boxColor: mount.querySelector<HTMLInputElement>("[data-network-box-box]")?.value ?? draft.boxTemplate.boxColor,
    };
    return normalizeNetworkOptions(next);
  };
  const renderPreview = (): void => {
    // The sample box is the dialog's live preview: a text, width, height, font or colour edit
    // must repaint it without rebuilding the whole body (which would drop input focus).
    const preview = mount?.querySelector<HTMLElement>("[data-network-box-preview]");
    if (preview) preview.innerHTML = renderNetworkBoxPreview(draft.boxTemplate, input.locale);
  };
  const close = (): void => {
    const native = dialog as HTMLDialogElement | null;
    if (native && typeof native.close === "function") {
      try { native.close(); } catch { native.removeAttribute("open"); }
    }
    dialog?.remove();
    input.onClose?.();
  };
  const apply = (): void => {
    draft = readDraft();
    renderPreview();
    input.onApply(draft);
  };
  mount?.addEventListener("input", () => { draft = readDraft(); renderPreview(); });
  mount?.addEventListener("change", (event) => {
    const target = event.target as HTMLInputElement | null;
    // `data-network-box-preset` is a boolean attribute, so its dataset value is the empty
    // string: a truthiness test skipped the preset branch and the dropdown changed without
    // repainting the field rows or the sample. presence is the test.
    if (target?.dataset?.networkBoxPreset !== undefined) {
      draft = readDraft();
      const preset = target.value;
      if (preset === "default" || preset === "compact") {
        draft = { ...draft, boxTemplate: networkBoxPreset(preset) };
        renderBody();
      }
      return;
    }
    draft = readDraft();
    renderPreview();
  });
  mount?.addEventListener("click", (event) => {
    const target = event.target as HTMLElement | null;
    if (!target || typeof target.closest !== "function") return;
    const button = target.closest<HTMLElement>("button,[data-network-options-tab]");
    if (!button) return;
    if (button.dataset.networkOptionsTab === "box-template" || button.dataset.networkOptionsTab === "layout") {
      activeTab = button.dataset.networkOptionsTab;
      mount.querySelectorAll<HTMLElement>("[data-network-options-tab]").forEach((tab) => {
        tab.setAttribute("aria-selected", String(tab.dataset.networkOptionsTab === activeTab));
      });
      mount.querySelectorAll<HTMLElement>("[data-network-options-panel]").forEach((panel) => {
        panel.hidden = panel.dataset.networkOptionsPanel !== activeTab;
      });
      return;
    }
    if (button.dataset.networkOptionsCancel !== undefined) {
      close();
      return;
    }
    if (button.dataset.networkOptionsApply !== undefined) {
      apply();
      return;
    }
    if (button.dataset.networkOptionsOk !== undefined) {
      apply();
      close();
      return;
    }
    if (button.dataset.networkBoxAdd !== undefined) {
      draft = readDraft();
      if (draft.boxTemplate.fields.length >= NETWORK_BOX_MAX_FIELDS) return;
      const used = new Set(draft.boxTemplate.fields.map((entry) => entry.field));
      const nextField = NETWORK_BOX_FIELDS.find((entry) => !used.has(entry.id))?.id ?? "name";
      draft = {
        ...draft,
        boxTemplate: {
          ...draft.boxTemplate,
          preset: "custom",
          fields: [...draft.boxTemplate.fields, { field: nextField, width: 150, height: 18 }],
        },
      };
      renderBody();
      return;
    }
    const index = Number(button.dataset.index ?? Number.NaN);
    if (button.dataset.networkBoxDelete !== undefined) {
      draft = readDraft();
      const fields = [...draft.boxTemplate.fields];
      if (fields.length <= 1 || !Number.isInteger(index) || index < 0 || index >= fields.length) return;
      fields.splice(index, 1);
      draft = { ...draft, boxTemplate: { ...draft.boxTemplate, preset: "custom", fields } };
      renderBody();
      return;
    }
    if (button.dataset.networkBoxMove === "up" || button.dataset.networkBoxMove === "down") {
      draft = readDraft();
      const fields = [...draft.boxTemplate.fields];
      const targetIndex = index + (button.dataset.networkBoxMove === "up" ? -1 : 1);
      if (!Number.isInteger(index) || targetIndex < 0 || targetIndex >= fields.length) return;
      [fields[index], fields[targetIndex]] = [fields[targetIndex]!, fields[index]!];
      draft = { ...draft, boxTemplate: { ...draft.boxTemplate, preset: "custom", fields } };
      renderBody();
    }
  });
  dialog.querySelector(".cp-network-options-head [data-network-options-cancel]")?.addEventListener("click", close);
  dialog.addEventListener("close", () => { dialog?.remove(); });
  if (typeof dialog.showModal === "function") {
    try { dialog.showModal(); } catch { dialog.setAttribute("open", ""); }
  } else {
    dialog.setAttribute("open", "");
  }
}
