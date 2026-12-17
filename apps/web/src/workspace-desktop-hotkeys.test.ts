import assert from "node:assert/strict";
import test from "node:test";
import {
  getDesktopMenus,
  renderDesktopShell,
  type DesktopMenuItem,
  type DesktopShellCapabilities,
  type DesktopShellState,
} from "./workspace-desktop-shell.js";

/**
 * Hot-key (Alt cascade) coverage for the desktop menu bar.
 *
 * The letters asserted here are the ones Oracle P6 Professional Help
 * G57535-02 prints in chapter 2, "Using Hot Keys" (PDF pp.42-45 / printed
 * pp.13-16). They are the keyboard half of the V26 keyboard-parity matrix, so
 * a change to this table has to be a change to the matrix as well.
 */

const capable: DesktopShellCapabilities = {
  canUndoLayout: true,
  canRedoLayout: true,
  hasWbs: true,
  hasSelectedActivity: true,
  hasMultiSelection: true,
  hasActivities: true,
  hasRelationships: true,
  hasAssignmentPeriods: true,
  hasMultipleWindows: true,
  canOpenFieldChooser: true,
  hasLayout: true,
  groupByWbs: true,
  canWrite: true,
  hasClipboard: true,
  canAdminister: true,
};

function shellState(patch: Partial<DesktopShellCapabilities> = {}, locale = "en"): DesktopShellState {
  return {
    locale,
    activeWindow: "schedule",
    openWindows: ["project", "schedule"],
    capabilities: { ...capable, ...patch },
  };
}

/** One letter per documented row, keyed by the menu item id the matrix cites. */
const HELP_HOT_KEYS: Record<string, string> = {
  "file.new": "n",
  "file.open": "o",
  // Help p.43 binds Alt+F, J to File > Recent Projects.
  "file.recent": "j",
  "file.interchange": "i",
  "file.print": "p",
  // Help p.43 and p.66 bind Alt+F, U to File > Page Setup.
  "file.page-setup": "u",
  // Help p.43 and p.66 bind Alt+F, S to File > Print Setup. The letter used to be
  // spent on CUBI's own Save Layout row; Save Layout now answers to Y.
  "file.print-setup": "s",
  "file.refresh": "r",
  "workspace.close-all": "c",
  "file.exit": "x",
  "edit.cut": "t",
  "edit.copy": "c",
  "edit.paste": "p",
  "edit.delete": "l",
  "edit.find": "f",
  "edit.link": "k",
  "edit.unlink": "v",
  "edit.fill-down": "w",
  "edit.dissolve": "o",
  "view.fields": "o",
  "view.filters": "f",
  "view.group-sort": "g",
  "view.timescale": "m",
  "view.font-row": "n",
  "view.status-bar": "s",
  "view.expand-all": "e",
  "view.collapse-all": "c",
  "view.zoom-in": "z",
  "view.top-table": "w",
  "view.bottom-details": "h",
  "project.activities": "a",
  // Help p.44 puts five project windows on the Project menu. CUBI ships all of
  // them, so each documented letter has to open its window.
  "project.assignments-window": "s",
  "project.expenses-window": "e",
  "project.documents-window": "d",
  "project.issues-window": "i",
  "project.risks-window": "r",
  // Help p.44 prints Alt+P, P for Project > Set Default Project. The letter had been
  // given to CUBI's own Properties row while the command did not exist; Properties
  // now answers to J.
  "project.set-default": "p",
  "tools.reports": "p",
  "tools.generate-report": "w",
  // Help p.45 binds Alt+T, O to Tools > Store Period Performance.
  "tools.period-performance": "o",
  "admin.users": "u",
  "admin.security": "s",
  "admin.preferences": "p",
  "admin.categories": "c",
  "admin.periods": "f",
  "help.about": "a",
  // Help p.44 documents Alt+H, O for Online Help; the letter had been recorded as a
  // divergence while no row carried it.
  "help.online": "o",
};

function rowsOf(items: readonly DesktopMenuItem[]): DesktopMenuItem[] {
  return [...items, ...items.flatMap((item) => item.submenu ? rowsOf(item.submenu) : [])];
}

function letterMap(state: DesktopShellState): Map<string, string | undefined> {
  const letters = new Map<string, string | undefined>();
  for (const menu of getDesktopMenus(state)) {
    for (const row of rowsOf(menu.items)) letters.set(row.id, row.accessKey);
  }
  return letters;
}

test("every row Help documents answers to the letter Help prints", () => {
  const letters = letterMap(shellState());
  for (const [id, letter] of Object.entries(HELP_HOT_KEYS)) {
    assert.ok(letters.has(id), `${id} left the menu model`);
    assert.equal(letters.get(id), letter, `${id} must run on the documented hot key`);
  }
});

test("one letter never runs two rows of the same popup", () => {
  for (const locale of ["en", "fa"]) {
    for (const menu of getDesktopMenus(shellState({}, locale))) {
      const levels: DesktopMenuItem[][] = [
        menu.items,
        ...menu.items.filter((row) => row.submenu?.length).map((row) => [...row.submenu!]),
      ];
      for (const level of levels) {
        const seen = new Map<string, string>();
        for (const row of level) {
          if (!row.accessKey) continue;
          assert.match(row.accessKey, /^[a-z]$/, `${row.id} advertises an unusable hot key`);
          const clash = seen.get(row.accessKey);
          assert.equal(clash, undefined, `${menu.id}: ${row.id} and ${clash} both answer to "${row.accessKey}"`);
          seen.set(row.accessKey, row.id);
        }
      }
      assert.ok(
        rowsOf(menu.items).some((row) => row.accessKey),
        `${menu.id} exposes no usable hot key`,
      );
    }
  }
});

test("hot-key letters do not move when the language, the selection or a re-render changes", () => {
  const english = [...letterMap(shellState({}, "en")).entries()];
  assert.deepEqual([...letterMap(shellState({}, "fa")).entries()], english,
    "a Persian menu cannot reassign a letter the user learned in English");
  assert.deepEqual([...letterMap(shellState({ hasSelectedActivity: false })).entries()], english,
    "a command becoming enabled must not move the letters around it");
  assert.deepEqual([...letterMap(shellState()).entries()], english, "the model is deterministic per render");
});

test("the menu markup publishes the row's hot key so the handler and the DOM agree", () => {
  const keydown: Array<(event: Event) => void> = [];
  const host = {
    innerHTML: "",
    addEventListener: (type: string, listener: (event: Event) => void) => {
      if (type === "keydown") keydown.push(listener);
    },
    querySelector: () => null,
    querySelectorAll: () => [],
    contains: () => true,
  };
  renderDesktopShell(host as unknown as HTMLElement, shellState(), {
    onWindowOpen: () => {},
    onWindowClose: () => {},
    onCommand: () => {},
  });
  assert.match(host.innerHTML, /data-desktop-item="edit\.copy"[^>]*data-desktop-item-access="c"/);
  assert.match(host.innerHTML, /data-desktop-item="view\.filters"[^>]*data-desktop-item-access="f"/);
  assert.match(host.innerHTML, /data-desktop-item="admin\.periods"[^>]*data-desktop-item-access="f"/);
});

type RowSpec = {
  id: string;
  label: string;
  access?: string;
  command?: string;
  window?: string;
  disabled?: boolean;
};

type FakeRow = RowSpec & { clicked: number; focused: number };

/**
 * A popup that behaves like the rendered one: it lists its enabled rows to the
 * keyboard handler, and a row's `click()` travels through the host's click
 * listener, so a test of the hot key exercises the same command route as a
 * pointer click instead of a second implementation of it.
 */
function openMenuPopup(rows: RowSpec[]) {
  const keydown: Array<(event: Event) => void> = [];
  const click: Array<(event: Event) => void> = [];
  const elements = new Map<string, Record<string, unknown>>();
  const fakeRows: FakeRow[] = rows.map((row) => ({ ...row, clicked: 0, focused: 0 }));
  const popup: Record<string, unknown> = { hidden: false, dataset: { desktopPopup: "edit" } };
  popup.hasAttribute = (name: string) => name === "data-desktop-submenu-popup";
  popup.closest = () => null;
  popup.querySelector = () => null;
  for (const row of fakeRows) {
    const element: Record<string, unknown> = {
      dataset: {
        desktopItem: row.id,
        ...(row.access ? { desktopItemAccess: row.access } : {}),
        ...(row.command ? { desktopCommand: row.command } : {}),
        ...(row.window ? { desktopWindow: row.window } : {}),
      },
      disabled: Boolean(row.disabled),
      hasAttribute: (name: string) => name === "disabled" && Boolean(row.disabled),
      setAttribute: () => {},
      focus: () => { row.focused += 1; },
      click: () => {
        row.clicked += 1;
        for (const listener of click) {
          listener({ target: element, preventDefault: () => {}, stopPropagation: () => {} } as unknown as Event);
        }
      },
      querySelector: () => ({ textContent: row.label }),
      closest: (selector: string) => {
        if (selector.includes("data-desktop-popup")) return popup;
        if (selector.includes("data-desktop-command") || selector.includes("data-desktop-window")) return element;
        if (selector === "button") return element;
        return null;
      },
    };
    elements.set(row.id, element);
  }
  popup.querySelectorAll = (selector: string) =>
    selector === "button:not([disabled])"
      ? fakeRows.filter((row) => !row.disabled).map((row) => elements.get(row.id))
      : [];
  const trigger = {
    dataset: { desktopMenu: "edit" },
    focused: 0,
    focus() { this.focused += 1; },
    getAttribute: (name: string) => (name === "aria-expanded" ? "true" : null),
    setAttribute: () => {},
    hasAttribute: () => false,
    closest: (selector: string) => (selector.includes("data-desktop-menu") ? trigger : null),
  };
  const host = {
    innerHTML: "",
    addEventListener: (type: string, listener: (event: Event) => void) => {
      if (type === "keydown") keydown.push(listener);
      if (type === "click") click.push(listener);
    },
    querySelector: (selector: string) => {
      if (selector.includes("dialog[open]")) return null;
      if (selector.includes("data-desktop-menu][aria-expanded")) return trigger;
      // The rendered trigger is <button … data-desktop-menu="edit"> (shell.ts:1911), which is how
      // triggerFor() finds it again. Left out of the fake, openMenu() closed the popup in closeMenus()
      // and then returned at its trigger guard, so the menu the fixture claims is open went hidden.
      if (selector.startsWith('[data-desktop-menu="')) return trigger;
      if (selector.startsWith("[data-desktop-popup=")) return popup;
      return null;
    },
    querySelectorAll: (selector: string) => (selector === "[data-desktop-menu]" ? [trigger] : []),
    contains: () => true,
  };
  const row = (id: string) => fakeRows.find((item) => item.id === id)!;
  return {
    host: host as unknown as HTMLElement,
    popup,
    trigger,
    row,
    press(event: Record<string, unknown>) {
      const raw: Record<string, unknown> = {
        target: elements.get(rows[0].id),
        defaultPrevented: false,
        preventDefault(this: Record<string, unknown>) { this.defaultPrevented = true; },
        stopPropagation: () => {},
        ...event,
      };
      for (const listener of keydown) listener(raw as unknown as Event);
      return raw;
    },
  };
}

const EDIT_ROWS: RowSpec[] = [
  { id: "edit.copy", label: "Copy", access: "c", command: "edit.copy" },
  { id: "edit.paste", label: "Paste", access: "p", command: "edit.paste" },
  { id: "edit.delete", label: "Delete Activity", access: "l", command: "edit.delete" },
  { id: "edit.redo", label: "Redo layout change", access: "r", command: "edit.redo", disabled: true },
];

test("the menu letter runs the row's command, not just its highlight", () => {
  const fixture = openMenuPopup(EDIT_ROWS);
  const dispatched: string[] = [];
  const opened: string[] = [];
  renderDesktopShell(fixture.host, shellState(), {
    onWindowOpen: (key) => { opened.push(key); },
    onWindowClose: () => {},
    onCommand: (command) => { dispatched.push(command); },
  });
  const event = fixture.press({ key: "l" });
  assert.equal(fixture.row("edit.delete").clicked, 1, "the Delete row must be activated");
  assert.deepEqual(dispatched, ["edit.delete"], "the letter reaches the same command as the click");
  assert.deepEqual(opened, []);
  assert.equal(event.defaultPrevented, true, "the shell owns the sequence once it acts");
  assert.equal(fixture.row("edit.copy").clicked, 0);
  assert.equal(fixture.row("edit.paste").clicked, 0);
});

test("a window row opens its window on the hot key", () => {
  const fixture = openMenuPopup([
    { id: "window.schedule", label: "Activities", access: "a", window: "schedule" },
    { id: "window.wbs", label: "WBS", access: "w", window: "wbs" },
  ]);
  const opened: string[] = [];
  renderDesktopShell(fixture.host, shellState(), {
    onWindowOpen: (key) => { opened.push(String(key)); },
    onWindowClose: () => {},
    onCommand: () => {},
  });
  fixture.press({ key: "w" });
  assert.deepEqual(opened, ["wbs"]);
});

test("a greyed row keeps its letter and stays unreachable from the keyboard", () => {
  const fixture = openMenuPopup(EDIT_ROWS);
  const dispatched: string[] = [];
  renderDesktopShell(fixture.host, shellState(), {
    onWindowOpen: () => {},
    onWindowClose: () => {},
    onCommand: (command) => { dispatched.push(command); },
  });
  const event = fixture.press({ key: "r" });
  assert.equal(fixture.row("edit.redo").clicked, 0, "Alt+E, R must not run Redo while it is disabled");
  assert.deepEqual(dispatched, []);
  assert.equal(event.defaultPrevented, false, "an unusable letter is not swallowed by the menu");
});

test("an unlettered key still moves the highlight and a modifier chord is left to the catalogue", () => {
  const fixture = openMenuPopup(EDIT_ROWS);
  const dispatched: string[] = [];
  renderDesktopShell(fixture.host, shellState(), {
    onWindowOpen: () => {},
    onWindowClose: () => {},
    onCommand: (command) => { dispatched.push(command); },
  });
  fixture.press({ key: "d" });
  assert.equal(fixture.row("edit.delete").focused, 1, "type-ahead still highlights a matching row");
  assert.equal(fixture.row("edit.delete").clicked, 0);
  fixture.press({ key: "c", ctrlKey: true });
  assert.equal(fixture.row("edit.copy").clicked, 0, "Ctrl+C is a shortcut chord, not a menu letter");
});

test("a menu letter is honoured when focus stays on the menu bar", () => {
  const fixture = openMenuPopup(EDIT_ROWS);
  const dispatched: string[] = [];
  renderDesktopShell(fixture.host, shellState(), {
    onWindowOpen: () => {},
    onWindowClose: () => {},
    onCommand: (command) => { dispatched.push(command); },
  });
  fixture.press({ key: "p", target: fixture.trigger });
  assert.deepEqual(dispatched, ["edit.paste"], "Alt+menu with focus on the bar is a valid cascade");
});

/**
 * A menu bar whose View popup owns a submenu flyout, built the way
 * `renderSubmenuItem` renders it: the trigger carries
 * `data-desktop-submenu-trigger`, the flyout carries `data-desktop-submenu-popup`
 * and starts hidden, and every row has its own access key.
 */
function openSubmenuFixture() {
  const keydown: Array<(event: Event) => void> = [];
  const click: Array<(event: Event) => void> = [];
  const makeClosest = (node: Record<string, unknown>, ancestors: Record<string, unknown>[]) => (selector: string) => {
    const keys = selector.split(",").map((part) => part.trim()
      .replace(/^\[data-([a-z-]+)\]$/, "$1")
      .replace(/-([a-z])/g, (_, letter: string) => letter.toUpperCase()));
    for (const candidate of [node, ...ancestors]) {
      const dataset = (candidate as { dataset?: Record<string, unknown> }).dataset ?? {};
      if (keys.some((key) => key in dataset)) return candidate;
    }
    return null;
  };
  const mkRow = (dataset: Record<string, unknown>, ancestors: Record<string, unknown>[], label: string) => {
    const element: Record<string, unknown> = {
      dataset,
      disabled: false,
      hasAttribute: (name: string) => name === "disabled" && dataset.disabled === true,
      setAttribute: () => {},
      getAttribute: () => null,
      focus: () => {},
      querySelector: () => ({ textContent: label }),
    };
    element.closest = makeClosest(element, ancestors);
    element.clicks = 0;
    element.click = () => {
      element.clicks = (element.clicks as number) + 1;
      for (const listener of click) {
        listener({ target: element, preventDefault: () => {}, stopPropagation: () => {} } as unknown as Event);
      }
    };
    return element;
  };

  const popup: Record<string, unknown> = { hidden: false, dataset: { desktopPopup: "view" } };
  const flyout: Record<string, unknown> = { hidden: true, dataset: { desktopSubmenuPopup: "view.windows" } };
  const triggerRow = mkRow({ desktopSubmenu: "view.windows", desktopSubmenuTrigger: "view.windows", desktopItemAccess: "w" }, [popup], "Windows");
  const filtersRow = mkRow({ desktopItem: "view.filters", desktopItemAccess: "f", desktopCommand: "view.filters" }, [popup], "Filters");
  const reportsRow = mkRow({ desktopItem: "window.reports", desktopItemAccess: "r", desktopWindow: "reports" }, [flyout], "Reports");
  const backupRow = mkRow({ desktopItem: "window.backup", desktopItemAccess: "b", desktopWindow: "backup" }, [flyout], "Backup");
  popup.closest = makeClosest(popup, []);
  popup.hasAttribute = (name: string) => name === "data-desktop-submenu-popup";
  popup.querySelector = (selector: string) => (selector === "button:not([disabled])" ? triggerRow : null);
  flyout.closest = makeClosest(flyout, [popup]);
  flyout.hasAttribute = (name: string) => name === "data-desktop-submenu-popup";
  flyout.querySelector = (selector: string) => (selector === "button:not([disabled])" ? reportsRow : null);
  popup.querySelectorAll = (selector: string) => {
    if (selector === "button:not([disabled])") return [triggerRow, filtersRow];
    if (selector === "[data-desktop-submenu-popup]") return [flyout];
    return [];
  };
  flyout.querySelectorAll = (selector: string) => (selector === "button:not([disabled])" ? [reportsRow, backupRow] : []);

  const menuTrigger: Record<string, unknown> = {
    dataset: { desktopMenu: "view" },
    focused: 0,
    focus() {},
    getAttribute: (name: string) => (name === "aria-expanded" ? "true" : null),
    setAttribute: () => {},
    hasAttribute: () => false,
  };
  menuTrigger.closest = makeClosest(menuTrigger, []);

  const host = {
    innerHTML: "",
    addEventListener: (type: string, listener: (event: Event) => void) => {
      if (type === "keydown") keydown.push(listener);
      if (type === "click") click.push(listener);
    },
    querySelector: (selector: string) => {
      if (selector.includes("dialog[open]")) return null;
      if (selector.includes("data-desktop-menu][aria-expanded")) return menuTrigger;
      if (selector.includes('data-desktop-submenu-trigger="view.windows"')) return triggerRow;
      if (selector.includes('data-desktop-submenu-popup="view.windows"')) return flyout;
      // Same trigger shape as the rendered menubar (shell.ts:1911); without it openMenu() bails at its
      // guard after closeMenus() has already hidden the popup and the flyout.
      if (selector.startsWith('[data-desktop-menu="')) return menuTrigger;
      if (selector.startsWith("[data-desktop-popup=")) return popup;
      return null;
    },
    querySelectorAll: (selector: string) => {
      if (selector === "[data-desktop-menu]") return [menuTrigger];
      if (selector === "[data-desktop-popup]") return [popup];
      if (selector === "[data-desktop-submenu-popup]") return [flyout];
      if (selector === "[data-desktop-submenu-trigger]") return [triggerRow];
      return [];
    },
    contains: () => true,
  };
  return {
    host: host as unknown as HTMLElement,
    popup,
    flyout,
    menuTrigger,
    rows: { triggerRow, filtersRow, reportsRow, backupRow },
    press(event: Record<string, unknown>) {
      const raw: Record<string, unknown> = {
        target: menuTrigger,
        defaultPrevented: false,
        preventDefault(this: Record<string, unknown>) { this.defaultPrevented = true; },
        stopPropagation: () => {},
        ...event,
      };
      for (const listener of keydown) listener(raw as unknown as Event);
      return raw;
    },
  };
}

test("a three-key hot key runs inside the submenu Help documents it in", () => {
  const fixture = openSubmenuFixture();
  const opened: string[] = [];
  renderDesktopShell(fixture.host, shellState(), {
    onWindowOpen: (key) => { opened.push(String(key)); },
    onWindowClose: () => {},
    onCommand: () => {},
  });
  // Alt+V opened the menu; the first letter belongs to the menu level and opens
  // the flyout, the second letter belongs to the flyout.
  fixture.press({ key: "w" });
  assert.equal(fixture.flyout.hidden, false, "Alt+V, W must open the Windows submenu");
  assert.deepEqual(opened, [], "opening a submenu must not activate a window");
  const third = fixture.press({ key: "r" });
  assert.deepEqual(opened, ["reports"], "the third letter runs the row inside the flyout");
  assert.equal(third.defaultPrevented, true, "the shell owns the sequence once the flyout row runs");
  assert.equal(fixture.rows.filtersRow.clicks, 0, "the flyout letter must not run a parent row");
  assert.equal(fixture.rows.backupRow.clicks, 0);
});

test("a submenu letter cannot be answered by the menu that owns the flyout", () => {
  const fixture = openSubmenuFixture();
  const opened: string[] = [];
  renderDesktopShell(fixture.host, shellState(), {
    onWindowOpen: (key) => { opened.push(String(key)); },
    onWindowClose: () => {},
    onCommand: () => {},
  });
  fixture.press({ key: "w" });
  assert.equal(fixture.flyout.hidden, false);
  // "f" is View ▸ Filters, a row of the parent menu. While the flyout is open the
  // flyout owns the letter space, so an unbound letter must not silently fall
  // back and run a parent row the user can no longer see as the active level.
  const event = fixture.press({ key: "f" });
  assert.deepEqual(opened, [], "an unbound letter in the open flyout runs nothing");
  assert.equal(event.defaultPrevented, false, "the letter is left to the rest of the shell");
});

/**
 * Help p.16 prints Tools > Publish on Alt-T, P with the registers on A and T. CUBI cannot carry
 * that: P is Tools > Reports on the same page (the collision is recorded on ENG-KEY-K102), and U
 * belongs to Tools > Update Progress, which Help itself binds at Alt+T, U. The row therefore keeps
 * the next free letter of its own label, and this test is what stops the letter from drifting
 * without anyone noticing: the keyboard path to both registers is the one CB-27 witnesses.
 */
test("Tools > Publish keeps a letter of its own and Help's letters inside its flyout", () => {
  for (const locale of ["en", "fa"]) {
    const tools = getDesktopMenus(shellState({}, locale)).find((menu) => menu.id === "tools");
    assert.ok(tools, "the Tools menu left the shell");
    const publish = tools.items.find((row) => row.id === "tools.publish");
    assert.ok(publish, "Tools lost its Publish row");
    assert.equal(publish.accessKey, "b", `Publish answers to "${publish.accessKey}", not the letter the shell declares`);
    const letters = new Map(tools.items.filter((row) => row.accessKey).map((row) => [row.accessKey!, row.id]));
    // The two rows that hold Help's letters are the reason Publish cannot have either of them.
    assert.equal(letters.get("p"), "tools.reports");
    assert.equal(letters.get("u"), "tools.update-progress");
    assert.deepEqual(
      (publish.submenu ?? []).map((row) => `${row.id}=${row.accessKey}`),
      ["tools.publish.site=p", "tools.publish.activity-layouts=a", "tools.publish.tracking-layouts=t"],
      "Help p.147/p.161 give the Publish flyout the letters P, A and T",
    );
  }
});
