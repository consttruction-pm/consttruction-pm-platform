/**
 * Viewport-level context menus.
 *
 * A desktop context menu must appear next to the pointer that opened it. The
 * workspace panes are transformed and clipped containers, so a menu rendered
 * inside them inherits those transforms and is cut off at the pane edge. This
 * module renders one menu at a time into `document.body`, positions it in
 * viewport coordinates, flips it at the right and bottom edges, and keeps it
 * inside the viewport. It never scrolls the document: menus open after any
 * navigation has completed, and an asynchronous scroll event must not dismiss
 * a menu that is already visible.
 */
import { workspaceIcon, type WorkspaceIconName } from "./workspace-icons.js";

export type ContextMenuItem = {
  command: string;
  label: string;
  icon?: WorkspaceIconName;
  shortcut?: string;
  disabled?: boolean;
  /** Localized reason shown as the native tooltip for a disabled command. */
  reason?: string;
  checked?: boolean;
  /** Draw a separator above this item. */
  separatorBefore?: boolean;
  /**
   * Help v26 renders part of a shortcut menu as a flyout: Edit ▸ Assign on the
   * activity row carries Resources, Roles, Activity Codes, Predecessors and
   * Successors (Ch.2 "Working with Toolbars and Menus", printed p.48-49). A row
   * with children opens a second menu surface instead of running a command.
   */
  children?: readonly ContextMenuItem[];
};

export type ContextMenuRequest = {
  x: number;
  y: number;
  label: string;
  kind: string;
  items: readonly ContextMenuItem[];
  onCommand: (command: string) => void;
  /** Element focus returns to when Escape closes the menu. */
  anchor?: HTMLElement | null;
  direction?: "ltr" | "rtl";
  /**
   * Focus the first command when the menu opens. Pointer invocation leaves the
   * focus where it was, like the desktop reference; keyboard invocation uses
   * the menu as a real focus stop.
   */
  focusFirst?: boolean;
};

type ActiveMenu = {
  element: HTMLElement;
  anchor: HTMLElement | null;
  x: number;
  y: number;
  /** Parent row -> flyout element, for the rows that carry children. */
  parents: Map<string, HTMLElement>;
};

const VIEWPORT_MARGIN = 4;
let active: ActiveMenu | null = null;
let documentBound = false;

function escapeHtml(value: string): string {
  return value.replace(/[&<>"']/g, (character) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[character]!);
}

function clamp(value: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, value));
}

function viewportSize(): { width: number; height: number } {
  const element = typeof document !== "undefined" ? document.documentElement : null;
  return {
    width: (typeof window !== "undefined" && window.innerWidth) || element?.clientWidth || 1024,
    height: (typeof window !== "undefined" && window.innerHeight) || element?.clientHeight || 768,
  };
}

/** Place the menu at the pointer, flipping at the right/bottom viewport edges. */
function positionMenu(menu: HTMLElement, x: number, y: number): void {
  if (typeof menu.getBoundingClientRect !== "function") return;
  const viewport = viewportSize();
  const margin = VIEWPORT_MARGIN;
  menu.style.maxHeight = `${Math.max(120, viewport.height - margin * 2)}px`;
  // Measure from the viewport origin so a flip uses the real menu box.
  menu.style.left = "0px";
  menu.style.top = "0px";
  const bounds = menu.getBoundingClientRect();
  const width = Math.max(1, bounds.width || 244);
  const height = Math.min(Math.max(1, bounds.height || 200), viewport.height - margin * 2);
  let left = x + 2;
  let top = y + 2;
  // Flip only when the flipped box still fits. A tall menu that fits neither
  // above nor below must clamp at the near viewport edge, keeping its edge
  // adjacent to the pointer instead of jumping to the opposite corner.
  if (left + width > viewport.width - margin) {
    const flipped = x - width - 2;
    if (flipped >= margin) left = flipped;
  }
  if (top + height > viewport.height - margin) {
    const flipped = y - height - 2;
    if (flipped >= margin) top = flipped;
  }
  left = clamp(left, margin, Math.max(margin, viewport.width - width - margin));
  top = clamp(top, margin, Math.max(margin, viewport.height - height - margin));
  menu.style.left = `${Math.round(left)}px`;
  menu.style.top = `${Math.round(top)}px`;
}

function focusableItems(menu: HTMLElement): HTMLElement[] {
  return Array.from(menu.querySelectorAll<HTMLElement>("[data-activity-menu-command]:not(:disabled)"));
}

function escapeSelector(value: string): string {
  if (typeof CSS !== "undefined" && typeof CSS.escape === "function") return CSS.escape(value);
  return value.replace(/["\\]/g, "\\$&");
}

/**
 * Selection re-renders replace the row that opened a menu, so the element the
 * menu was anchored to can be detached before Escape is pressed. Look the same
 * logical object up again by its stable identity attributes so focus returns to
 * the object the user was working on, not to the document body.
 */
function anchorCandidates(anchor: HTMLElement): string[] {
  const candidates: string[] = [];
  if (anchor.id) candidates.push(`#${escapeSelector(anchor.id)}`);
  for (const name of [
    "data-activity-id",
    "data-gantt-activity-id",
    "data-column-id",
    "data-wbs-row",
    "data-gantt-wbs-id",
    // Register rows re-render on selection, so the same resolution applies to
    // the record registers that share this menu engine.
    "data-risk-id",
    "data-threshold-id",
    "data-expense-id",
    "data-cost-account-id",
    "data-report-id",
    "data-document-id",
  ]) {
    const value = anchor.getAttribute(name);
    if (value) candidates.push(`[${name}="${escapeSelector(value)}"]`);
  }
  return candidates;
}

function resolveAnchor(anchor: HTMLElement | null): HTMLElement | null {
  if (!anchor) return null;
  if (typeof anchor.isConnected !== "boolean" || anchor.isConnected) return anchor;
  const scope = anchor.ownerDocument;
  if (!scope) return null;
  for (const selector of anchorCandidates(anchor)) {
    const match = scope.querySelector<HTMLElement>(selector);
    if (match) return match;
  }
  return null;
}

function close(restoreFocus: boolean): void {
  const previous = active;
  active = null;
  if (!previous) return;
  for (const flyout of previous.parents.values()) flyout.remove();
  previous.element.remove();
  if (restoreFocus) {
    const anchor = resolveAnchor(previous.anchor);
    if (anchor && typeof anchor.isConnected === "boolean" && anchor.isConnected && typeof anchor.focus === "function") {
      anchor.focus({ preventScroll: true });
    }
  }
}

/** Every menu surface the open invocation rendered, root first. */
function menuSurfaces(): HTMLElement[] {
  if (!active) return [];
  return [active.element, ...active.parents.values()];
}

/**
 * Hides the flyouts, optionally keeping one open. The parent row reports the
 * state through aria-expanded so a screen reader and the audit probe read the
 * same thing a user sees.
 */
function closeFlyouts(keepKey?: string): void {
  if (!active) return;
  for (const [key, flyout] of active.parents) {
    if (key === keepKey) continue;
    flyout.hidden = true;
    const row = active.element.querySelector<HTMLElement>(`[data-context-parent="${escapeSelector(key)}"]`);
    row?.setAttribute("aria-expanded", "false");
  }
}

function openFlyout(key: string): HTMLElement | null {
  if (!active) return null;
  const flyout = active.parents.get(key);
  if (!flyout) return null;
  closeFlyouts(key);
  const row = active.element.querySelector<HTMLElement>(`[data-context-parent="${escapeSelector(key)}"]`);
  if (!row) return null;
  flyout.hidden = false;
  positionFlyout(flyout, row, flyout.getAttribute("dir") === "rtl");
  row.setAttribute("aria-expanded", "true");
  return flyout;
}

/** A flyout sits beside its parent row and flips to the side that fits. */
function positionFlyout(flyout: HTMLElement, row: HTMLElement, rtl: boolean): void {
  if (typeof row.getBoundingClientRect !== "function") return;
  const viewport = viewportSize();
  const bounds = row.getBoundingClientRect();
  flyout.style.left = "0px";
  flyout.style.top = "0px";
  const size = flyout.getBoundingClientRect();
  const width = Math.max(1, size.width || 220);
  const height = Math.max(1, size.height || 120);
  let left = rtl ? bounds.left - width : bounds.right;
  if (rtl && left < VIEWPORT_MARGIN) left = bounds.right;
  if (!rtl && left + width > viewport.width - VIEWPORT_MARGIN) {
    const flipped = bounds.left - width;
    if (flipped >= VIEWPORT_MARGIN) left = flipped;
  }
  let top = bounds.top - 2;
  if (top + height > viewport.height - VIEWPORT_MARGIN) {
    top = Math.max(VIEWPORT_MARGIN, viewport.height - height - VIEWPORT_MARGIN);
  }
  flyout.style.left = `${Math.round(clamp(left, VIEWPORT_MARGIN, Math.max(VIEWPORT_MARGIN, viewport.width - width - VIEWPORT_MARGIN)))}px`;
  flyout.style.top = `${Math.round(top)}px`;
}

export function closeContextMenu(restoreFocus = false): void {
  close(restoreFocus);
}

export function isContextMenuOpen(): boolean {
  return active !== null;
}

/**
 * Repaint the rows of the menu that is already open, without closing it or moving it.
 *
 * A right-click asks the service for the row's current state (workspace-view.ts, the
 * pp.24-25 probe) and that read can answer after the menu is on screen. The rows then
 * have to show the answer instead of waiting for the user to open the menu a second
 * time. Position, the command handler and keyboard focus all stay where they are; only
 * the rows are rebuilt from the fresh projection, and a row that lost its permission
 * loses its click the way the next opening would have.
 *
 * A menu that carries flyouts is left alone: its submenu surfaces were built with the
 * old rows. Returns false when no such menu is open, so the caller can ignore the event.
 */
export function refreshContextMenuItems(kind: string, items: readonly ContextMenuItem[]): boolean {
  if (!active || !items.length || typeof document === "undefined") return false;
  const menu = active.element;
  if (menu.dataset.contextMenuKind !== kind || active.parents.size) return false;
  const focused = document.activeElement as HTMLElement | null;
  const hadFocus = Boolean(focused) && menu.contains(focused);
  const focusedCommand = hadFocus
    ? focused?.closest?.("[data-activity-menu-command]")?.getAttribute("data-activity-menu-command") ?? null
    : null;
  menu.innerHTML = items.map((item) => renderRow(item)).join("");
  if (!hadFocus) return true;
  const next = (focusedCommand
    ? menu.querySelector<HTMLElement>(`[data-activity-menu-command="${escapeSelector(focusedCommand)}"]:not(:disabled)`)
    : null) ?? focusableItems(menu)[0] ?? null;
  next?.focus({ preventScroll: true });
  return true;
}

function bindDocumentEvents(): void {
  if (documentBound || typeof document === "undefined") return;
  documentBound = true;
  document.addEventListener("pointerdown", (event) => {
    if (!active) return;
    const target = event.target as Node | null;
    if (!target) return;
    // A flyout is its own body-level surface, so a click inside it is inside the menu.
    if (active.element.contains(target) || menuSurfaces().some((surface) => surface.contains(target))) return;
    close(false);
  }, true);
  document.addEventListener("keydown", (event) => {
    if (!active) return;
    const focused = document.activeElement as HTMLElement | null;
    // Navigation follows the surface the caret is in, so an open flyout gets its
    // own ArrowUp/ArrowDown run instead of jumping back to the root menu.
    const menu = (focused?.closest?.("[data-activity-context-menu]") as HTMLElement | null) ?? active.element;
    if (event.key === "Escape") {
      // Escape steps back out of the flyout before it closes the whole menu,
      // which is how the desktop reference behaves for a submenu.
      const parentKey = menu.dataset.contextSubmenuFor ?? "";
      if (menu !== active.element && parentKey) {
        event.preventDefault();
        event.stopPropagation();
        closeFlyouts();
        active.element.querySelector<HTMLElement>(`[data-context-parent="${escapeSelector(parentKey)}"]`)?.focus({ preventScroll: true });
        return;
      }
      event.preventDefault();
      event.stopPropagation();
      close(true);
      return;
    }
    if (event.key === "Tab") {
      // A shortcut menu is modal to keyboard focus until dismissed.
      close(true);
      return;
    }
    if (event.key === "ArrowRight" || event.key === "Enter" || event.key === " ") {
      const row = focused?.closest?.("[data-context-parent]") as HTMLElement | null;
      if (row && menu === active.element) {
        const command = row.dataset.activityMenuCommand ?? "";
        if (active.parents.get(command)?.hidden === true) {
          event.preventDefault();
          closeFlyouts();
          const flyout = openFlyout(command);
          flyout?.querySelector<HTMLElement>("[data-activity-menu-command]:not(:disabled)")?.focus({ preventScroll: true });
          return;
        }
      }
    }
    if (event.key === "ArrowLeft" && menu !== active.element) {
      event.preventDefault();
      const parentKey = menu.dataset.contextSubmenuFor ?? "";
      closeFlyouts();
      active.element.querySelector<HTMLElement>(`[data-context-parent="${escapeSelector(parentKey)}"]`)?.focus({ preventScroll: true });
      return;
    }
    if (event.key === "ArrowDown" || event.key === "ArrowUp" || event.key === "Home" || event.key === "End") {
      const items = focusableItems(menu);
      if (!items.length) return;
      const index = focused ? items.indexOf(focused) : -1;
      event.preventDefault();
      if (event.key === "Home") {
        items[0].focus({ preventScroll: true });
      } else if (event.key === "End") {
        items[items.length - 1].focus({ preventScroll: true });
      } else {
        const step = event.key === "ArrowDown" ? 1 : -1;
        const next = index < 0 ? (step > 0 ? 0 : items.length - 1) : (index + step + items.length) % items.length;
        items[next].focus({ preventScroll: true });
      }
    }
  }, true);
  window.addEventListener("resize", () => {
    if (!active) return;
    positionMenu(active.element, active.x, active.y);
    for (const [key, flyout] of active.parents) {
      if (flyout.hidden) continue;
      const row = active.element.querySelector<HTMLElement>(`[data-context-parent="${escapeSelector(key)}"]`);
      if (row) positionFlyout(flyout, row, flyout.getAttribute("dir") === "rtl");
    }
  });
}

/**
 * Open a menu at viewport coordinates. Returns the menu element, or null when
 * there is nothing to show.
 */
export function openContextMenu(request: ContextMenuRequest): HTMLElement | null {
  if (typeof document === "undefined" || !document.body) return null;
  if (!request.items.length) return null;
  close(false);
  bindDocumentEvents();
  const direction = request.direction
    ?? (typeof active?.anchor?.closest === "function" ? active.anchor.closest("[dir]")?.getAttribute("dir") ?? "ltr" : "ltr");
  const menu = document.createElement("div");
  menu.className = "cp-context-menu cp-context-menu-portal";
  menu.dataset.activityContextMenu = "";
  menu.dataset.contextMenuKind = request.kind;
  menu.dataset.contextMenuDepth = "0";
  menu.setAttribute("role", "menu");
  menu.setAttribute("aria-label", request.label);
  menu.setAttribute("dir", direction);
  menu.tabIndex = -1;
  menu.innerHTML = request.items.map((item) => renderRow(item)).join("");
  menu.style.visibility = "hidden";
  document.body.append(menu);
  const x = Number.isFinite(request.x) ? request.x : VIEWPORT_MARGIN;
  const y = Number.isFinite(request.y) ? request.y : VIEWPORT_MARGIN;
  menu.dataset.contextMenuX = String(Math.round(x));
  menu.dataset.contextMenuY = String(Math.round(y));
  active = { element: menu, anchor: request.anchor ?? null, x, y, parents: new Map() };
  positionMenu(menu, x, y);
  menu.style.visibility = "";
  /* A row with children is a flyout parent, not a command: Help's activity menu
     opens Edit ▸ Assign from the right-click exactly as the menu bar does, and the
     parent row itself has nothing to run. */
  for (const item of request.items) {
    if (!item.children?.length) continue;
    const flyout = document.createElement("div");
    flyout.className = "cp-context-menu cp-context-submenu";
    flyout.dataset.activityContextMenu = "";
    flyout.dataset.contextMenuKind = request.kind;
    flyout.dataset.contextMenuDepth = "1";
    flyout.dataset.contextSubmenuFor = item.command;
    flyout.setAttribute("role", "menu");
    flyout.setAttribute("aria-label", item.label);
    flyout.setAttribute("dir", direction);
    flyout.tabIndex = -1;
    flyout.hidden = true;
    flyout.innerHTML = item.children.map((child) => renderRow(child)).join("");
    document.body.append(flyout);
    flyout.addEventListener("click", (event) => {
      const row = (event.target as HTMLElement | null)?.closest?.<HTMLElement>("[data-activity-menu-command]");
      const command = row?.dataset.activityMenuCommand;
      if (!command || row?.hasAttribute("disabled")) return;
      close(false);
      request.onCommand(command);
    });
    active.parents.set(item.command, flyout);
  }
  menu.addEventListener("click", (event) => {
    const target = event.target as HTMLElement | null;
    const button = target && typeof target.closest === "function" ? target.closest<HTMLElement>("[data-activity-menu-command]") : null;
    const command = button?.dataset.activityMenuCommand;
    if (!command || (button as HTMLButtonElement | null)?.disabled) return;
    if (button?.hasAttribute("data-context-parent")) {
      const open = active?.parents.get(command)?.hidden !== false;
      closeFlyouts();
      if (open) {
        const flyout = openFlyout(command);
        flyout?.querySelector<HTMLElement>("[data-activity-menu-command]:not(:disabled)")?.focus({ preventScroll: true });
      } else {
        button.setAttribute("aria-expanded", "false");
      }
      return;
    }
    close(false);
    request.onCommand(command);
  });
  menu.addEventListener("pointerover", (event) => {
    const button = (event.target as HTMLElement | null)?.closest?.<HTMLElement>("[data-context-parent]");
    if (!button) return;
    const command = button.dataset.activityMenuCommand ?? "";
    if (active?.parents.get(command)?.hidden !== false) {
      closeFlyouts();
      openFlyout(command);
    }
  });
  const first = request.focusFirst === false ? null : focusableItems(menu)[0];
  if (first && typeof first.focus === "function") first.focus({ preventScroll: true });
  return menu;
}

/** One menu row. A parent row shows an arrow instead of a shortcut column. */
function renderRow(item: ContextMenuItem): string {
  const separator = item.separatorBefore ? `<div class="cp-context-separator" role="separator"></div>` : "";
  const shortcut = item.shortcut ?? "";
  const reason = item.reason ? ` title="${escapeHtml(item.reason)}"` : "";
  const disabled = item.disabled ? ` disabled aria-disabled="true"` : "";
  const checked = item.checked ? ` aria-checked="true"` : "";
  /* The value is the parent command: closeFlyouts() and openFlyout() look the row back up
     with [data-context-parent="<command>"], so a valueless attribute would leave the flyout
     unreachable and every submenu parent inert. */
  const parent = item.children?.length
    ? ` data-context-parent="${escapeHtml(item.command)}" aria-haspopup="true" aria-expanded="false"`
    : "";
  const tail = item.children?.length
    ? `<span class="cp-context-arrow" aria-hidden="true">&#9656;</span>`
    : `<span class="cp-context-shortcut">${escapeHtml(shortcut)}</span>`;
  return `${separator}<button type="button" role="menuitem" data-activity-menu-command="${escapeHtml(item.command)}"${checked}${disabled}${reason}${parent}><span class="cp-context-icon">${workspaceIcon(item.checked ? "check" : item.icon ?? "activity")}</span><span class="cp-context-text">${escapeHtml(item.label)}</span>${tail}</button>`;
}

/** Keyboard invocation anchors the menu to the focused control, not the cursor. */
export function anchorPoint(anchor: HTMLElement | null | undefined): { x: number; y: number } {
  if (!anchor || typeof anchor.getBoundingClientRect !== "function") return { x: VIEWPORT_MARGIN * 3, y: VIEWPORT_MARGIN * 3 };
  const bounds = anchor.getBoundingClientRect();
  return {
    x: Math.round(bounds.left + Math.min(24, Math.max(0, bounds.width / 3))),
    y: Math.round(bounds.bottom - Math.min(18, Math.max(0, bounds.height / 3))),
  };
}
