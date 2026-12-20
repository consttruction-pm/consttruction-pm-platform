/**
 * Activity Network layout options, user-positioned boxes and the Auto-Reorganization hold.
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
 * - Ch.11 "Reorganizing window data automatically" (:24285-24303, printed page 26 of 31) and
 *   "Enable or disable auto-reorganization" (:24317-24339): while Tools > Disable
 *   Auto-Reorganization is on for the active window, data changes hold the window's order still,
 *   and changing views, applying a filter, cut, copy, paste or refresh reorganizes regardless.
 *
 * The option set, the positioned boxes and the held positions are presentation-only and persist
 * per tenant/project/window in browser storage, the same pattern the network zoom and the top
 * layout already use. Help's "Save Network Positions" / "Open Network Positions" ANP interchange
 * file is not reproduced here; that remaining gap is named on the matrix row.
 */
import type { WorkspaceIconName } from "./workspace-icons.js";

export type NetworkOrganize = "top" | "centered";
export type NetworkOrder = "longest-top" | "shortest-top";

export type ActivityNetworkOptions = {
  organize: NetworkOrganize;
  adjustToShowAllRelationships: boolean;
  alwaysZoomToBestFit: boolean;
  showProgress: boolean;
  verticalSpacing: number;
  horizontalSpacing: number;
  order: NetworkOrder;
};

export type ActivityNetworkPosition = { x: number; y: number };

export type NetworkMenuScope = {
  tenant_id?: string | null;
  project_id: string;
};

export const NETWORK_OPTIONS_DEFAULTS: ActivityNetworkOptions = Object.freeze({
  organize: "top",
  adjustToShowAllRelationships: false,
  alwaysZoomToBestFit: false,
  showProgress: true,
  verticalSpacing: 1,
  horizontalSpacing: 1,
  order: "longest-top",
});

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

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

export function clampNetworkSpacing(value: unknown): number {
  const numeric = typeof value === "number" ? value : Number(value);
  if (!Number.isFinite(numeric)) return 1;
  return Math.min(NETWORK_SPACING_MAX, Math.max(NETWORK_SPACING_MIN, Math.round(numeric * 4) / 4));
}

export function normalizeNetworkOptions(input: unknown): ActivityNetworkOptions {
  if (!isRecord(input)) return { ...NETWORK_OPTIONS_DEFAULTS };
  return {
    organize: input.organize === "centered" ? "centered" : "top",
    adjustToShowAllRelationships: input.adjustToShowAllRelationships === true,
    alwaysZoomToBestFit: input.alwaysZoomToBestFit === true,
    showProgress: input.showProgress !== false,
    verticalSpacing: clampNetworkSpacing(input.verticalSpacing),
    horizontalSpacing: clampNetworkSpacing(input.horizontalSpacing),
    order: input.order === "shortest-top" ? "shortest-top" : "longest-top",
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
  if (!storage) return { ...NETWORK_OPTIONS_DEFAULTS };
  try {
    const raw = storage.getItem(networkOptionsStorageKey(scope, windowKey));
    if (!raw) return { ...NETWORK_OPTIONS_DEFAULTS };
    return normalizeNetworkOptions(JSON.parse(raw) as unknown);
  } catch {
    return { ...NETWORK_OPTIONS_DEFAULTS };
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

export function renderNetworkOptionsBody(locale: string, rawOptions: unknown): string {
  const options = normalizeNetworkOptions(rawOptions);
  const label = (en: string, fa: string): string => esc(text(locale, en, fa));
  return `<section data-network-options-panel="layout">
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
  const readDraft = (): NetworkOptionsDraft => {
    const next: Record<string, unknown> = { ...draft };
    mount?.querySelectorAll<HTMLInputElement>("[data-network-option]").forEach((field) => {
      const key = field.dataset.networkOption;
      if (!key) return;
      if (field.type === "checkbox") next[key] = field.checked;
      else if (field.type === "radio") {
        if (field.checked) next[key] = field.value;
      } else if (field.type === "number") next[key] = field.value;
    });
    return normalizeNetworkOptions(next);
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
    input.onApply(draft);
  };
  mount?.addEventListener("input", () => { draft = readDraft(); });
  mount?.querySelectorAll("[data-network-options-cancel]").forEach((button) => button.addEventListener("click", close));
  dialog.querySelectorAll("[data-network-options-cancel]").forEach((button) => button.addEventListener("click", close));
  dialog.addEventListener("close", () => { dialog?.remove(); });
  mount?.querySelector("[data-network-options-apply]")?.addEventListener("click", apply);
  dialog.querySelector("[data-network-options-ok]")?.addEventListener("click", () => {
    apply();
    close();
  });
  if (typeof dialog.showModal === "function") {
    try { dialog.showModal(); } catch { dialog.setAttribute("open", ""); }
  } else {
    dialog.setAttribute("open", "");
  }
}
