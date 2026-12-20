/**
 * Tools > Disable Auto-Reorganization (Help v26 Ch.11 "Reorganizing window data automatically",
 * engineering pages.txt:24287-24303, printed page 26 of 31; "Enable or disable auto-reorganization" at
 * :24317-24360, printed page 27 of 31, which names both entrances - the Tools menu row at :24321 and the
 * Tools toolbar button at :24323, with the button row in the Tools toolbar table at :5823-5841; the chord
 * <Shift>+<F12> from the Tools menu key table at :2263).
 *
 * Help's sentence: "By default, when you add, edit, or remove data in a window (for example, the
 * Activities or Projects window), the module automatically reorganizes data in the active window
 * according to the group and sort criteria specified for the window. You can disable this feature
 * temporarily per view (Tools, Disable Auto-Reorganization)… If you close the project you are working
 * on or log out…, Auto-Reorganization will automatically be switched on again. However, if you are
 * working on one project with Auto-Reorganization turned off and open another project (without closing
 * the first), Auto-Reorganization will stay switched off."
 *
 * CUBI organizes rows at render time (`filterAndSortActivities` for the Activities window,
 * `sortProjectRows` for the Projects window), so "automatically reorganizes … according to the group
 * and sort criteria" is exactly what those calls do on every repaint. This controller is the switch
 * that holds the painted order still: while a window is switched off, the order first shown after the
 * switch is remembered, and each later repaint re-applies that order instead of following the new
 * group/sort position of the edited rows. Rows added while the switch is off join the end of the
 * remembered order and stay there, so the operator's view does not move underneath them.
 *
 * The two Note bullets at :24299-24303 are implemented here too:
 * - changing views, applying a filter, cutting, copying, pasting or refreshing calls `reorganize()`,
 *   which drops the remembered order so the next repaint is organized again while the switch stays off;
 * - the setting is keyed per main window (`activeWindow` only, :24302-24303 and :24338-24339) and is
 *   deliberately not persisted, so closing the project or logging out (`resetAll()`) switches
 *   auto-reorganization back on (:24292-24293).
 */

/** Main windows whose rows CUBI organizes, so the switch has something to hold still. */
export const AUTO_REORG_WINDOWS = ["schedule", "project"] as const;

export type AutoReorgWindow = (typeof AUTO_REORG_WINDOWS)[number];

export function isAutoReorgWindow(value: string | undefined): value is AutoReorgWindow {
  return value !== undefined && (AUTO_REORG_WINDOWS as readonly string[]).includes(value);
}

type WindowSwitch = {
  /** True while Tools > Disable Auto-Reorganization is on for this window. */
  off: boolean;
  /** The row ids in the order the window last showed them; null until the next repaint records one. */
  frozen: string[] | null;
};

/**
 * Renderer-side entry point: the same order when no controller is wired (tests, the startup shell),
 * otherwise the order the switch is holding for that window.
 */
export function applyAutoReorg<T>(
  controller: AutoReorgController | undefined,
  window: AutoReorgWindow,
  rows: readonly T[],
  idOf: (row: T) => string,
): readonly T[] {
  return controller ? controller.order(window, rows, idOf) : rows;
}

export class AutoReorgController {
  private readonly switches = new Map<AutoReorgWindow, WindowSwitch>();
  private revision = 0;

  /**
   * Monotonic counter advanced whenever the held order is released or the switch flips. The
   * Activity Network holds its own box coordinates beside this controller and reads the epoch to
   * know when Help's always-reorganize actions released that snapshot too.
   */
  get epoch(): number {
    return this.revision;
  }

  /** Help's default: auto-reorganization is enabled until the operator switches it off. */
  isEnabled(window: AutoReorgWindow): boolean {
    return !this.switches.get(window)?.off;
  }

  /** The window keys currently switched off, for the shell's menu check and toolbar indicator. */
  disabledWindows(): readonly AutoReorgWindow[] {
    return [...this.switches.entries()].filter(([, state]) => state.off).map(([key]) => key);
  }

  /**
   * Help's "Tools, Disable Auto-Reorganization" row and its <Shift>+<F12> chord: one call flips the
   * active window only. Turning the switch back on reorganizes immediately, so the remembered order
   * is dropped rather than kept for a later window.
   */
  toggle(window: AutoReorgWindow): boolean {
    const state = this.switches.get(window) ?? { off: false, frozen: null };
    state.off = !state.off;
    state.frozen = null;
    this.switches.set(window, state);
    this.revision += 1;
    return state.off;
  }

  /**
   * One of Help's always-reorganize actions (view change, filter apply, cut, copy, paste, refresh).
   * The switch itself stays as it is; only the held order is released, so the next repaint follows the
   * group and sort criteria again and becomes the new held order.
   */
  reorganize(window?: string): void {
    if (window === undefined) {
      for (const state of this.switches.values()) state.frozen = null;
      this.revision += 1;
      return;
    }
    if (!isAutoReorgWindow(window)) return;
    const state = this.switches.get(window);
    if (state) state.frozen = null;
    this.revision += 1;
  }

  /** Closing the project or logging out switches auto-reorganization back on everywhere. */
  resetAll(): void {
    this.switches.clear();
    this.revision += 1;
  }

  /** The order currently held for a window, or null when the window organizes on every repaint. */
  heldOrder(window: AutoReorgWindow): readonly string[] | null {
    return this.switches.get(window)?.frozen ?? null;
  }

  /**
   * Applies the switch to an organized row list. Called by the renderers, so the freeze point is the
   * first repaint after the switch (or after an always-reorganize action), which is the order the
   * operator was shown when they pressed it.
   */
  order<T>(window: AutoReorgWindow, rows: readonly T[], idOf: (row: T) => string): readonly T[] {
    const state = this.switches.get(window);
    if (!state?.off) return rows;
    if (!state.frozen) {
      state.frozen = rows.map(idOf);
      return rows;
    }
    const rank = new Map(state.frozen.map((id, index) => [id, index] as const));
    const held: T[] = [];
    const added: T[] = [];
    for (const row of rows) {
      if (rank.has(idOf(row))) held.push(row);
      else added.push(row);
    }
    held.sort((a, b) => rank.get(idOf(a))! - rank.get(idOf(b))!);
    const ordered = [...held, ...added];
    // The remembered order is the order the window just showed: rows the operator deleted leave it, and
    // rows created while the switch is off join the end so they keep that place on the next repaint.
    state.frozen = ordered.map(idOf);
    return ordered;
  }
}
