import assert from "node:assert/strict";
import test from "node:test";
import {
  WINDOW_TITLES,
  getDesktopMenus,
  getDesktopShortcuts,
  getDesktopToolbar,
  getDesktopToolbarGroups,
  contextHelpTopic,
  contextHelpDestination,
  onlineHelpTarget,
  ONLINE_HELP_ORACLE_URL,
  clearShortcutSearch,
  matchDesktopShortcut,
  normalizeShortcutSearchText,
  openDesktopDialog,
  recordShortcutSearch,
  renderDesktopShell,
  shortcutConflicts,
  shortcutSearchText,
  shortcutUnavailableReason,
  type DesktopShellCapabilities,
  type DesktopMenuItem,
  type DesktopRailToolbarRow,
  type DesktopShortcut,
  type DesktopShellState,
} from "./workspace-desktop-shell.js";
import { DEFAULT_PRESENTATION, type WorkspacePresentation } from "./workspace-presentation.js";
// WS-011: the shell's Tab Groups rows and its strip both read the arrangement, so the test builds real ones.
import type { WorkspaceMenuKey } from "./workspace-model.js";
import {
  createTabGroupArrangement,
  tileHorizontally,
  type TabGroupArrangement,
} from "./workspace-tab-groups.js";
// WS-010: the View menu is the shipped theme picker, so it is tested against the registry it must mirror.
import { WORKSPACE_THEME_IDS, type WorkspaceTheme } from "./workspace-theme.js";
import { workspaceIcon } from "./workspace-icons.js";
import { WORKSPACE_TOOLBAR_GROUPS, type WorkspaceToolbarGroup } from "./workspace-toolbars.js";
// CB-64: View > Toolbars renders the rail document, so the test feeds the rows the product feeds it, mapped by the
// same function main.ts calls, instead of hand-keeping a second list of families.
import { defaultToolbarConfig, familyDefinitionLabel, toolbarFamilyRows } from "./workspace-toolbar-config.js";
import { TOOLBAR_FAMILIES } from "./workspace-toolbar-registry.js";
// TOOLS-003: the Tools rows come from the dictionary read, so the shell test feeds served rows.
import {
  NO_OPEN_PROJECT_REASON,
  type ExternalApplicationMenuRow,
} from "./workspace-external-applications.js";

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

// CB-64: the rows the shipped workspace paints on first run, i.e. the registry's families with the CB-62b
// default visibility. The shell is storage-free, so this is exactly what main.ts hands it.
const RAIL_ROWS: readonly DesktopRailToolbarRow[] = toolbarFamilyRows(defaultToolbarConfig());

function shellState(
  patch: Partial<DesktopShellCapabilities> = {},
  locale = "en",
  presentation?: WorkspacePresentation,
  hiddenToolbarGroups: readonly WorkspaceToolbarGroup[] = [],
  railToolbars: readonly DesktopRailToolbarRow[] = RAIL_ROWS,
): DesktopShellState {
  return {
    locale,
    activeWindow: "schedule",
    openWindows: ["project", "schedule"],
    capabilities: { ...capable, ...patch },
    presentation,
    hiddenToolbarGroups,
    railToolbars,
  };
}

const DEFAULT_PRESENTATION_FOR_TEST: WorkspacePresentation = {
  ...DEFAULT_PRESENTATION,
  table: { ...DEFAULT_PRESENTATION.table, lineNumbers: true },
};

test("desktop chrome owns exactly one persisted window tab strip and dispatches close", () => {
  const listeners = new Map<string, (event: Event) => void>();
  const closed: string[] = [];
  const host = {
    innerHTML: "",
    addEventListener: (type: string, listener: (event: Event) => void) => listeners.set(type, listener),
    querySelectorAll: () => [],
    querySelector: () => null,
    contains: () => true,
  };
  renderDesktopShell(host as unknown as HTMLElement, shellState(), {
    onWindowOpen: () => {},
    onWindowClose: (window) => closed.push(window),
    onCommand: () => {},
  });
  assert.equal((host.innerHTML.match(/class="cp-window-tabs"/g) ?? []).length, 1);
  assert.match(host.innerHTML, /data-window-tab="project"/);
  assert.match(host.innerHTML, /data-window-tab="schedule"/);
  assert.match(host.innerHTML, /data-window-close="project"/);
  const target = {
    dataset: { windowClose: "project" },
    closest: (selector: string) => selector === "[data-window-close]" ? target : null,
  };
  listeners.get("click")?.({ target, stopPropagation: () => {} } as unknown as Event);
  assert.deepEqual(closed, ["project"]);
});

test("project tabs render above the window tabs and dispatch open and close", () => {
  const listeners = new Map<string, (event: Event) => void>();
  const opened: string[] = [];
  const closed: string[] = [];
  const host = {
    innerHTML: "",
    addEventListener: (type: string, listener: (event: Event) => void) => listeners.set(type, listener),
    querySelectorAll: () => [],
    querySelector: () => null,
    contains: () => true,
  };
  renderDesktopShell(
    host as unknown as HTMLElement,
    {
      ...shellState(),
      projectTabs: [
        { id: "p1", name: "Alpha", active: true },
        { id: "p2", name: "Beta", active: false },
      ],
    },
    {
      onWindowOpen: () => {},
      onWindowClose: () => {},
      onProjectTabOpen: (projectId) => opened.push(projectId),
      onProjectTabClose: (projectId) => closed.push(projectId),
      onCommand: () => {},
    },
  );
  assert.equal((host.innerHTML.match(/class="cp-project-tabs"/g) ?? []).length, 1);
  assert.match(host.innerHTML, /role="tab" aria-selected="true" data-project-tab="p1"/);
  assert.match(host.innerHTML, /aria-selected="false" data-project-tab="p2"/);
  assert.match(host.innerHTML, /data-project-tab-open="p2"[^>]*>Beta</);
  assert.match(host.innerHTML, /data-project-tab-close="p1"/);

  const openTarget = {
    dataset: { projectTabOpen: "p2" },
    closest: (selector: string) => selector === "[data-project-tab-open]" ? openTarget : null,
  };
  listeners.get("click")?.({ target: openTarget, stopPropagation: () => {} } as unknown as Event);
  const closeTarget = {
    dataset: { projectTabClose: "p1" },
    closest: (selector: string) => selector === "[data-project-tab-close]" ? closeTarget : null,
  };
  listeners.get("click")?.({ target: closeTarget, stopPropagation: () => {} } as unknown as Event);
  assert.deepEqual(opened, ["p2"]);
  assert.deepEqual(closed, ["p1"]);
});

test("File > Recent Projects lists the recents and opens one through the canonical tab switch", () => {
  const opened: string[] = [];
  const state: DesktopShellState = {
    ...shellState(),
    projectTabs: [
      { id: "p1", name: "Alpha", active: true },
      { id: "p2", name: "Beta", active: false },
    ],
    recentProjects: [
      { id: "p2", name: "Beta" },
      { id: "p1", name: "Alpha" },
    ],
  };
  const fileMenu = getDesktopMenus(state).find((menu) => menu.id === "workspace")!;
  const recent = fileMenu.items.find((item) => item.id === "file.recent")!;
  // Help v26 (PDF p.43) spells this row Alt+F, J.
  assert.equal(recent.accessKey, "j");
  assert.equal(recent.command, undefined, "the flyout itself must not run a command");
  assert.deepEqual(
    (recent.submenu ?? []).map((row) => [row.id, row.projectId, row.checked]),
    [["file.recent.p2", "p2", false], ["file.recent.p1", "p1", true]],
  );

  const listeners = new Map<string, (event: Event) => void>();
  const host = {
    innerHTML: "",
    addEventListener: (type: string, listener: (event: Event) => void) => listeners.set(type, listener),
    querySelectorAll: () => [],
    querySelector: () => null,
    contains: () => true,
  };
  renderDesktopShell(host as unknown as HTMLElement, state, {
    onWindowOpen: () => {},
    onWindowClose: () => {},
    onProjectTabOpen: (projectId) => opened.push(projectId),
    onCommand: () => {},
  });
  assert.match(host.innerHTML, /data-desktop-project="p2"[^>]*>.*?Beta/s);
  const row = {
    dataset: { desktopProject: "p2" },
    hasAttribute: () => false,
    closest: (selector: string) => selector === "[data-desktop-project]" ? row : null,
  };
  listeners.get("click")?.({ target: row, stopPropagation: () => {} } as unknown as Event);
  assert.deepEqual(opened, ["p2"]);
  // A row the shell renders as disabled must stay inert, exactly like a disabled
  // menu command.
  const blocked = {
    dataset: { desktopProject: "p1" },
    hasAttribute: (name: string) => name === "disabled",
    closest: (selector: string) => selector === "[data-desktop-project]" ? blocked : null,
  };
  listeners.get("click")?.({ target: blocked, stopPropagation: () => {} } as unknown as Event);
  assert.deepEqual(opened, ["p2"]);
});

test("an empty Recent Projects list states why instead of rendering a dead flyout", () => {
  const fileMenu = getDesktopMenus(shellState()).find((menu) => menu.id === "workspace")!;
  const recent = fileMenu.items.find((item) => item.id === "file.recent")!;
  assert.equal(recent.submenu, undefined);
  assert.equal(recent.accessKey, "j");
  assert.match(recent.disabledReason?.en ?? "", /No other project/i);
});

test("a single project tab has no close control", () => {
  const host = {
    innerHTML: "",
    addEventListener: () => {},
    querySelectorAll: () => [],
    querySelector: () => null,
    contains: () => true,
  };
  renderDesktopShell(
    host as unknown as HTMLElement,
    { ...shellState(), projectTabs: [{ id: "p1", name: "Alpha", active: true }] },
    { onWindowOpen: () => {}, onWindowClose: () => {}, onCommand: () => {} },
  );
  assert.match(host.innerHTML, /data-project-tab="p1"/);
  assert.doesNotMatch(host.innerHTML, /data-project-tab-close/);
});

test("layout commands from the global menu open their owning desktop dialog", () => {
  const listeners = new Map<string, (event: Event) => void>();
  let opened = false;
  let dispatched = "";
  const dialog = { showModal: () => { opened = true; }, setAttribute: () => {} };
  const host = {
    innerHTML: "",
    addEventListener: (type: string, listener: (event: Event) => void) => listeners.set(type, listener),
    querySelectorAll: () => [],
    querySelector: (selector: string) => selector === '[data-desktop-dialog="timescale"]' ? dialog : null,
    contains: () => true,
  };
  renderDesktopShell(host as unknown as HTMLElement, shellState(), {
    onWindowOpen: () => {},
    onWindowClose: () => {},
    onCommand: (command) => { dispatched = command; },
  });
  const target = {
    dataset: { shellCommand: "Timescale" },
    hasAttribute: () => false,
    closest: (selector: string) => selector === "[data-shell-command]" ? target : null,
  };
  listeners.get("click")?.({ target, stopPropagation: () => {} } as unknown as Event);
  assert.equal(opened, true);
  assert.equal(dispatched, "");
});

test("Ctrl+Numpad plus and minus dispatch the documented expand and collapse commands", () => {
  const keydown: Array<(event: Event) => void> = [];
  const dispatched: string[] = [];
  const host = {
    innerHTML: "",
    addEventListener: (type: string, listener: (event: Event) => void) => {
      if (type === "keydown") keydown.push(listener);
    },
    querySelectorAll: () => [],
    querySelector: () => null,
    contains: () => true,
  };
  renderDesktopShell(host as unknown as HTMLElement, shellState(), {
    onWindowOpen: () => {},
    onWindowClose: () => {},
    onCommand: (command) => { dispatched.push(command); },
  });
  const press = (code: string) => {
    for (const listener of keydown) {
      listener({
        ctrlKey: true,
        key: code === "NumpadAdd" ? "+" : "-",
        code,
        target: null,
        preventDefault: () => {},
      } as unknown as Event);
    }
  };
  press("NumpadAdd");
  press("NumpadSubtract");
  press("Equal");
  assert.deepEqual(dispatched, ["view.expand-all", "view.collapse-all"]);
});

test("Ctrl+Numpad expand and collapse stay inert without a WBS grouping", () => {
  const keydown: Array<(event: Event) => void> = [];
  const dispatched: string[] = [];
  const host = {
    innerHTML: "",
    addEventListener: (type: string, listener: (event: Event) => void) => {
      if (type === "keydown") keydown.push(listener);
    },
    querySelectorAll: () => [],
    querySelector: () => null,
    contains: () => true,
  };
  renderDesktopShell(host as unknown as HTMLElement, shellState({ hasWbs: false, groupByWbs: false }), {
    onWindowOpen: () => {},
    onWindowClose: () => {},
    onCommand: (command) => { dispatched.push(command); },
  });
  for (const listener of keydown) {
    listener({
      ctrlKey: true,
      key: "+",
      code: "NumpadAdd",
      target: null,
      preventDefault: () => {},
    } as unknown as Event);
  }
  assert.deepEqual(dispatched, []);
});

test("File > Page Setup opens the dialog that writes the printed page", () => {
  const fileMenu = getDesktopMenus(shellState()).find((menu) => menu.id === "workspace")!;
  const row = fileMenu.items.find((item) => item.id === "file.page-setup");
  assert.ok(row, "the File menu lost its Page Setup row");
  assert.equal(row.command, "dialog.page-setup");
  assert.equal(row.accessKey, "u", "Help prints Alt+F, U for Page Setup");
  assert.equal(row.disabledReason, undefined, "the row runs a shipped dialog, so it must not be disabled");

  const host = {
    innerHTML: "",
    addEventListener: () => {},
    querySelectorAll: () => [],
    querySelector: () => null,
    contains: () => true,
  };
  renderDesktopShell(host as unknown as HTMLElement, shellState(), {
    onWindowOpen: () => {},
    onWindowClose: () => {},
    onCommand: () => {},
  });
  assert.match(host.innerHTML, /data-desktop-dialog="page-setup"/);
  assert.match(host.innerHTML, /name="pageSetupSize"/);
  assert.match(host.innerHTML, /name="pageSetupOrientation"/);
  for (const edge of ["Top", "Right", "Bottom", "Left"]) {
    assert.match(host.innerHTML, new RegExp(`name="pageSetupMargin${edge}"`));
  }
  // The dialog is prefilled from the stored contract, not from a guess.
  assert.match(host.innerHTML, /name="pageSetupSize"[\s\S]*?<option value="A4" selected>/);
  // Help's dialog is a tabbed box (pages.txt:33747-33756), and the open tab is part of the
  // submitted form so the Apply/OK pass can report which one the user was looking at.
  assert.match(host.innerHTML, /<input type="hidden" name="pageSetupTab" value="page" data-page-setup-tab-field>/);
  assert.match(host.innerHTML, /role="tablist"[\s\S]*?data-page-setup-tab="page" aria-selected="true"/);
  assert.match(host.innerHTML, /data-page-setup-tab="margins" aria-selected="false"/);
  assert.match(host.innerHTML, /<div data-page-setup-panel="page">/);
  assert.match(host.innerHTML, /<div data-page-setup-panel="margins" hidden>/);
  // "Width: Displays the width of the selected paper size" (:33782-33783): A4 landscape reads the
  // long side as width, so the display comes from the paper table turned by the orientation.
  assert.match(host.innerHTML, /<output data-page-setup-paper-width>297 mm<\/output>/);
  assert.match(host.innerHTML, /<output data-page-setup-paper-height>210 mm<\/output>/);
  assert.match(host.innerHTML, /<output data-page-setup-scaling-value>100%<\/output>/);
  // The dialog states the whole contract in one line, so the read-out and the form cannot disagree
  // about which page printing would use.
  assert.match(host.innerHTML, /<output data-page-setup-contract>A4 landscape · 10\/10\/10\/10 mm · 100%<\/output>/);
  // "Sample: Shows how the selected margins will appear on the printed page" (:33101-33109).
  assert.match(host.innerHTML, /--cp-page-sample-ratio:297\/210;/);
  assert.match(host.innerHTML, /data-page-setup-sample-text style="top:4\.76%;/);
  assert.match(host.innerHTML, /<output data-page-setup-sample-label>297 mm × 210 mm · 277 mm × 190 mm<\/output>/);
  // "Apply: Click to see your selections without closing this dialog box" (:33754).
  assert.match(host.innerHTML, /<button type="submit" data-dialog-apply data-page-setup-apply>/);
  // CB-30: Help's box also has a Header and a Footer tab, each with the same five controls
  // (pages.txt:32468-32474, :31594-31600), and the Margins tab owns the two band distances
  // (:33105-33106, :33124-33125). Every one of them is rendered, and every one is prefilled.
  assert.match(host.innerHTML, /data-page-setup-tab="header" aria-selected="false"/);
  assert.match(host.innerHTML, /data-page-setup-tab="footer" aria-selected="false"/);
  assert.match(host.innerHTML, /<div data-page-setup-panel="header" hidden>/);
  assert.match(host.innerHTML, /<div data-page-setup-panel="footer" hidden>/);
  for (const side of ["Header", "Footer"]) {
    for (const control of ["Sections", "IncludeOn", "HeightIn", "Subject1", "Dividers", "OffsetMm"]) {
      assert.match(host.innerHTML, new RegExp(`name="pageSetup${side}${control}"`), `the ${side.toLowerCase()} tab lost ${control}`);
    }
  }
  // A one-section band renders the other subject selects hidden and disabled, so raising the count
  // reveals a control that exists rather than rebuilding the form under the user's hands.
  assert.match(host.innerHTML, /data-page-setup-band-section="2" hidden/);
  assert.match(host.innerHTML, /name="pageSetupHeaderSubject2"[\s\S]{0,200}?disabled aria-disabled="true"/);
  // The unchecking path needs a submitted value, so the checkbox is preceded by a hidden "off".
  assert.match(host.innerHTML, /<input type="hidden" name="pageSetupHeaderDividers" value="off"/);
  // "Header: The distance between the top edge of the paper and the top edge of the printed layout"
  // sits among the four edges, in the same millimetre range.
  assert.match(host.innerHTML, /name="pageSetupHeaderOffsetMm" min="0" max="60" step="1" value="5"/);
  // Nothing selected means nothing printed, and the sample says so by drawing no strip.
  assert.match(host.innerHTML, /<output data-page-setup-band-readout="header">prints nothing<\/output>/);
  assert.match(host.innerHTML, /data-page-setup-sample-band="header" hidden>/);
  assert.match(host.innerHTML, /data-page-setup-sample-band="footer" hidden>/);
  // The tabs carry Help's names - in this state's language, English; the same table renders the
  // Persian pair when the shell is in fa.
  assert.match(host.innerHTML, /data-page-setup-tab="header"[\s\S]*?>Header<\/button>/);
  assert.match(host.innerHTML, /data-page-setup-tab="footer"[\s\S]*?>Footer<\/button>/);
});

test("View > Chart Box Template answers Help's letter and opens the sized box dialog", () => {
  const viewMenu = getDesktopMenus(shellState()).find((menu) => menu.id === "view")!;
  const row = viewMenu.items.find((item) => item.id === "view.chart-box");
  assert.ok(row, "the View menu lost its Chart Box Template row");
  assert.equal(row.command, "dialog.chart-box-template");
  assert.equal(row.accessKey, "x", "Help's Using Hot Keys prints Alt-V, X for Chart Box Template");
  assert.equal(row.disabledReason, undefined, "the row opens a dialog that really paints the box");
  // The row sits with the other chart-format rows, after Table Font and Row.
  const order = viewMenu.items.map((item) => item.id);
  assert.ok(order.indexOf("view.font-row") < order.indexOf("view.chart-box"));

  // Help p.63's Top Layout Toolbar row owns the same command in the window that paints the chart
  // box, and carries the icon registered for it.
  const toolbar = getDesktopToolbar({ ...shellState(), activeWindow: "wbs" });
  const rail = toolbar.find((item) => item.id === "toolbar.chart-box");
  assert.ok(rail, "the layout rail lost its Chart Box Template button");
  assert.equal(rail.command, "dialog.chart-box-template");
  assert.equal(rail.icon, "chartBox");
  assert.equal(rail.group, "layout");
  assert.deepEqual(rail.windows, ["wbs"]);
  assert.ok(
    getDesktopToolbar(shellState()).every((item) => item.id !== "toolbar.chart-box"),
    "the button belongs to the window that paints the chart box",
  );

  const host = {
    innerHTML: "",
    addEventListener: () => {},
    querySelectorAll: () => [],
    querySelector: () => null,
    contains: () => true,
  };
  const wbsState = { ...shellState({}, "en", DEFAULT_PRESENTATION_FOR_TEST), activeWindow: "wbs" as const };
  renderDesktopShell(host as unknown as HTMLElement, wbsState, {
    onWindowOpen: () => {},
    onWindowClose: () => {},
    onCommand: () => {},
  });
  // The dialog is rendered with its documented controls, not a stub.
  assert.match(host.innerHTML, /data-desktop-dialog="chart-box-template"/);
  assert.match(host.innerHTML, /data-chart-box-grid/);
  assert.match(host.innerHTML, /data-chart-box-total="428"/);
  assert.match(host.innerHTML, /data-chart-box-add-field/);
  assert.match(host.innerHTML, /data-chart-box-sample/);
  // The letter Help prints is on the rendered row, and the row owns the chart-box glyph, so
  // Alt+V, X walks to the same command the rail button fires.
  const rowMarkup = /<button[^>]*data-desktop-item="view\.chart-box"[^>]*>[\s\S]*?<\/button>/.exec(host.innerHTML);
  assert.ok(rowMarkup, "the View row must be rendered so Alt+V, X has a target");
  assert.match(rowMarkup[0], /data-desktop-command="dialog\.chart-box-template"/);
  assert.match(rowMarkup[0], /data-desktop-item-access="x"/);
  assert.match(rowMarkup[0], /data-cp-icon="chartBox"/);
});

test("File > Print Setup takes Help's letter and opens the printer sheet", () => {
  const fileMenu = getDesktopMenus(shellState()).find((menu) => menu.id === "workspace")!;
  const byId = new Map(fileMenu.items.map((item) => [item.id, item]));

  const row = byId.get("file.print-setup");
  assert.ok(row, "the File menu lost its Print Setup row");
  assert.equal(row.command, "file.print", "the browser's print sheet is P6's printer dialog");
  assert.equal(row.accessKey, "s", "Help p.66 prints Alt+F, S for Print Setup");
  assert.equal(row.shortcut, "Alt+F, S");
  assert.equal(row.disabledReason, undefined, "the row runs a shipped command, so it must not be disabled");

  // Help's letter moved from CUBI's own row, which keeps its Ctrl+S chord and now
  // answers to the next free letter of its own label.
  const save = byId.get("file.save-layout");
  assert.equal(save?.command, "layout.save");
  assert.equal(save?.shortcut, "Ctrl+S", "Save Layout keeps the chord CUBI bound to it");
  assert.equal(save?.accessKey, "y");
});

test("the canonical workspace exposes no alternate visual-demo menu entry", () => {
  const menus = getDesktopMenus(shellState());
  const items = menus.flatMap((menu) => menu.items);
  assert.doesNotMatch(JSON.stringify(items), /visual-demo|Visual workspace demo|نمایش بصری محیط کار/);
  const help = menus.find((menu) => menu.id === "help");
  assert.ok(help?.items.some((item) => item.id === "help.shortcuts"));
  assert.ok(help?.items.some((item) => item.id === "help.about"));
});

test("the Engineering workspace keeps organizational data in a project-scoped menu", () => {
  const menus = getDesktopMenus(shellState());
  // The Organization menu owns project-scoped organizational data. It is not
  // the Enterprise environment selector that the Engineering workspace removed.
  const organization = menus.find((menu) => menu.id === "organization");
  assert.ok(organization, "Organization must be a first-class menu");
  assert.equal(organization.label.en, "Organization");
  assert.equal(organization.label.fa, "سازمان");
  const ids = flattenMenuItems(organization.items).map((item) => item.id);
  assert.deepEqual(ids, ["org.resources", "org.roles", "org.calendars", "org.dictionaries", "org.sep1", "org.obs"]);
  const byId = new Map(organization.items.map((item) => [item.id, item]));
  assert.equal(byId.get("org.resources")?.window, "resources");
  assert.equal(byId.get("org.roles")?.window, "roles");
  assert.equal(byId.get("org.calendars")?.window, "calendars");
  assert.equal(byId.get("org.dictionaries")?.command, "admin.dictionaries");
  assert.equal(byId.get("org.obs")?.command, "project.settings", "OBS opens the responsibility-structure surface, not a no-contract claim");
  // No menu may present the Enterprise environment entry itself.
  for (const menu of menus) {
    assert.doesNotMatch(menu.label.en, /^enterprise$/i, `${menu.id} must not be labelled Enterprise`);
    assert.ok(
      !flattenMenuItems(menu.items).some((item) => item.id.startsWith("enterprise.")),
      `${menu.id} must not carry Enterprise environment commands`,
    );
  }
  // Removing that entry must not orphan project data windows.
  const itemIds = menus.flatMap((menu) => flattenMenuItems(menu.items)).map((item) => item.id);
  for (const id of ["window.resources", "window.assignments"]) {
    assert.ok(itemIds.includes(id), `${id} stays reachable from View → Windows`);
  }
  const refused = getDesktopMenus(shellState({ canAdminister: false }));
  const refusedDictionaries = refused
    .find((menu) => menu.id === "organization")?.items.find((item) => item.id === "org.dictionaries");
  assert.ok(refusedDictionaries?.disabledReason?.en, "non-administrators see why Dictionaries is unavailable");
  assert.ok(refusedDictionaries?.disabledReason?.fa);
});

test("the menu bar mirrors the eight professional workspace menus in order", () => {
  const menus = getDesktopMenus(shellState());
  assert.deepEqual(
    menus.map((menu) => menu.id),
    ["workspace", "edit", "view", "project", "organization", "tools", "administration", "help"],
  );
  assert.deepEqual(
    menus.map((menu) => menu.accessKey),
    ["f", "e", "v", "p", "o", "t", "a", "h"],
  );
  for (const menu of menus) {
    assert.ok(menu.items.length > 0, `${menu.id} must not be empty`);
  }
  const refused = getDesktopMenus(shellState({ canAdminister: false }));
  assert.ok(!refused.some((menu) => menu.id === "administration"), "non-administrators keep the role-gated menu out");
  // A capability that is not explicitly true cannot open administration.
  const implicit = getDesktopMenus({ ...shellState(), capabilities: { ...capable, canAdminister: undefined as unknown as boolean } });
  assert.ok(!implicit.some((menu) => menu.id === "administration"));
});

function flattenMenuItems(items: readonly DesktopMenuItem[]): DesktopMenuItem[] {
  return items.flatMap((item) => [item, ...(item.submenu ? flattenMenuItems(item.submenu) : [])]);
}

function menusById(): Map<string, DesktopMenuItem> {
  return new Map(
    getDesktopMenus(shellState()).flatMap((menu) => flattenMenuItems(menu.items).map((item) => [item.id, item])),
  );
}

test("the View menu lists the toolbar families as real toggles and exposes a Windows flyout", () => {
  const view = getDesktopMenus(shellState({}, "en", undefined, ["edit"]))
    .find((menu) => menu.id === "view");
  assert.ok(view);
  const toggles = view.items.filter((item) => item.command?.startsWith("view.toolbar-"));
  assert.deepEqual(
    toggles.map((item) => item.command),
    ["view.toolbar-workspace", "view.toolbar-edit", "view.toolbar-layout", "view.toolbar-view", "view.toolbar-project", "view.toolbar-activities", "view.toolbar-wbs", "view.toolbar-gantt", "view.toolbar-resources", "view.toolbar-reports", "view.toolbar-tools"],
  );
  assert.equal(toggles.find((item) => item.command === "view.toolbar-wbs")?.checked, true);
  assert.equal(toggles.find((item) => item.command === "view.toolbar-edit")?.checked, false, "a hidden family stays listed so it can be restored");
  const windows = view.items.find((item) => item.id === "view.windows");
  assert.ok(windows?.submenu, "View keeps its window list in a Windows flyout");
  assert.deepEqual(
    windows.submenu.map((item) => item.id),
    ["window.schedule", "window.project", "window.wbs", "window.resources", "window.assignments", "window.reports", "window.tracking"],
  );
  assert.equal(windows.submenu.find((item) => item.id === "window.schedule")?.checked, true, "the active window carries the checkmark");
  assert.equal(windows.submenu.find((item) => item.id === "window.project")?.checked, false);
  assert.equal(windows.submenu.find((item) => item.id === "window.wbs")?.shortcut, undefined, "a closed window has no Alt chord");
  assert.deepEqual(
    windows.submenu.filter((item) => item.shortcut).map((item) => item.shortcut),
    ["Alt+2", "Alt+1"],
  );
  assert.match(view.items.map((item) => `${item.label.en} ${item.label.fa}`).join(" "), /CUBI قطبی/);
});

/**
 * CB-64. Help's "Show or hide toolbars" is a flyout whose rows are the toolbars themselves, with a checkmark for
 * the ones on screen ("choose View, then point to Toolbars… Select the toolbar you want to show or hide. A
 * checkmark next to the toolbar name indicates that it is currently displayed… the menu closes", pages.txt:2341-2345),
 * and its multi-toolbar procedure ends in the Customize dialog (pages.txt:2347-2348). In CUBI the toolbars an
 * operator shows or hides are the rail families of `cubi:workspace-toolbars:v2`, so the flyout has to read that
 * document. These legs pin the flyout to the rows it is handed and to nothing else.
 */
function railFlyout(state: DesktopShellState): readonly DesktopMenuItem[] {
  const view = getDesktopMenus(state).find((menu) => menu.id === "view");
  const flyout = view?.items.find((item) => item.id === "view.toolbars");
  assert.ok(flyout?.submenu, 'Help\'s procedure is "choose View, then point to Toolbars", so the row must be a flyout');
  return flyout.submenu;
}

test("CB-64: View > Toolbars lists exactly the rail families, in rail order, one command each", () => {
  const rows = railFlyout(shellState()).filter((item) => item.id.startsWith("view.rail-toolbar-"));
  assert.deepEqual(
    rows.map((item) => item.id),
    TOOLBAR_FAMILIES.map((family) => `view.rail-toolbar-${family.id}`),
    "the flyout must offer every toolbar the workspace can paint, in the registry's order, no more and no fewer",
  );
  for (const row of rows) {
    assert.equal(row.command, row.id, `${row.id} must toggle its own family, not another toolbar's`);
    assert.equal(row.window, undefined, "a visibility row cannot also be a window link");
    assert.equal(row.disabledReason, undefined, "every family can be shown or hidden, including one that is hidden now");
    assert.equal(row.shortcut, undefined, "Help prints no chord for a toolbar row");
  }
});

test("CB-64: each flyout checkmark is the document's own visible flag, including CB-62b's hidden five", () => {
  const rows = railFlyout(shellState()).filter((item) => item.id.startsWith("view.rail-toolbar-"));
  assert.deepEqual(
    rows.map((item) => item.checked),
    RAIL_ROWS.map((family) => family.visible),
    "the tick must come from the same flag the rails paint, so the menu cannot report a state the toolbars lack",
  );
  assert.deepEqual(
    rows.filter((item) => !item.checked).map((item) => item.id),
    [
      "view.rail-toolbar-administrator",
      "view.rail-toolbar-find",
      "view.rail-toolbar-dictionaries",
      "view.rail-toolbar-publish",
      "view.rail-toolbar-standard-reports",
    ],
    "the toolbars Help says are not displayed by default are the only unticked rows, and they stay listed so they can be shown",
  );
  // A row for a toolbar the operator hid must read unchecked rather than vanish: Help restores it by the same click.
  const hidden = railFlyout({
    ...shellState(),
    railToolbars: RAIL_ROWS.map((family) => ({ ...family, visible: false })),
  }).filter((item) => item.id.startsWith("view.rail-toolbar-"));
  assert.equal(hidden.length, RAIL_ROWS.length, "hiding every toolbar cannot empty the flyout");
  assert.ok(hidden.every((item) => item.checked === false), "with nothing on screen nothing may read as displayed");
});

test("CB-64: the flyout names each row after the toolbar itself, in both interface languages", () => {
  for (const locale of ["en", "fa"] as const) {
    const rows = railFlyout(shellState({}, locale)).filter((item) => item.id.startsWith("view.rail-toolbar-"));
    assert.deepEqual(
      rows.map((item) => item.label[locale]),
      TOOLBAR_FAMILIES.map((family) => familyDefinitionLabel(family.id)[locale]),
      `${locale}: a row must read as the toolbar it toggles, not as a translated guess`,
    );
    assert.ok(rows.every((item) => item.label[locale].trim().length > 0), `${locale}: every toolbar row needs a printed name`);
  }
  // A custom toolbar carries the operator's own name in both slots (the rail module's rule, not a translation).
  const named = railFlyout({
    ...shellState(),
    railToolbars: [{ id: "custom:mine", en: "My Checks", fa: "My Checks", visible: true, rail: "floating", custom: true }],
  }).filter((item) => item.id.startsWith("view.rail-toolbar-"));
  assert.deepEqual(
    named.map((item) => [item.label.en, item.label.fa]),
    [["My Checks", "My Checks"]],
    "a renamed custom toolbar must appear under the name its owner gave it",
  );
});

test("CB-64: Help's Customize entrance sits after the families, and Reset All Toolbars is its own row", () => {
  const view = getDesktopMenus(shellState()).find((menu) => menu.id === "view");
  assert.ok(view);
  const flyout = railFlyout(shellState());
  const tail = flyout.filter((item) => !item.id.startsWith("view.rail-toolbar-"));
  assert.deepEqual(
    tail.map((item) => item.id),
    ["view.sep-toolbar-customize", "view.toolbars-customize"],
    'Help lists Customize after the toolbar names ("Choose View, Toolbars, Customize", pages.txt:2347-2348)',
  );
  assert.equal(tail[0].separator, true, "the entrance is set apart from the toggles");
  assert.equal(tail[1].command, "view.toolbars-customize", "the row runs the dialog the rail menu also opens");
  assert.equal(tail[1].checked, undefined, "Customize is an action, so it never carries a checkmark");
  assert.equal(tail[1].label.en, "Customize…");
  assert.equal(tail[1].label.fa, "سفارشی‌سازی…");
  const reset = view.items.find((item) => item.id === "view.reset-all-toolbars");
  assert.ok(reset, 'Help p.47\'s "choose View, Reset All Toolbars" (pages.txt:2296) belongs on the View menu itself');
  assert.equal(reset.command, "view.reset-all-toolbars");
  assert.equal(reset.checked, undefined, "a command row cannot report a state");
  assert.equal(reset.label.en, "Reset All Toolbars");
  assert.equal(reset.label.fa, "بازنشانی همهٔ نوارهای ابزار");
  // The order Help's procedures imply: families + Customize flyout, then the whole-area reset, then the lock.
  const order = view.items.map((item) => item.id);
  assert.ok(
    order.indexOf("view.toolbars") < order.indexOf("view.reset-all-toolbars")
      && order.indexOf("view.reset-all-toolbars") < order.indexOf("view.lock-all-toolbars"),
    "the toolbar rows must stay together in the order the procedures read",
  );
});

test("CB-64: CUBI's own command-strip rows keep their commands and say which surface they govern", () => {
  const view = getDesktopMenus(shellState({}, "en", undefined, ["edit"])).find((menu) => menu.id === "view");
  assert.ok(view);
  const legacy = view.items.filter((item) => item.command?.startsWith("view.toolbar-"));
  assert.deepEqual(
    legacy.map((item) => item.command),
    WORKSPACE_TOOLBAR_GROUPS.map((group) => `view.toolbar-${group}`),
    "the strip rows are an existing capability; CB-64 adds the rail flyout beside them instead of replacing it",
  );
  for (const item of legacy) {
    assert.match(item.label.en, /^Main Toolbar: /, `${item.id} must name the band it hides`);
    assert.match(item.label.fa, /^نوار ابزار اصلی: /);
  }
  assert.equal(legacy.find((item) => item.command === "view.toolbar-edit")?.checked, false);
  assert.equal(legacy.find((item) => item.command === "view.toolbar-wbs")?.checked, true);
  const railRows = railFlyout(shellState()).filter((item) => item.id.startsWith("view.rail-toolbar-"));
  assert.ok(!railRows.some((item) => legacy.some((strip) => strip.command === item.command)),
    "one surface's rows cannot govern the other: the two lists must stay disjoint");
});

test("CB-64: the flyout rows carry no View letter and still resolve one icon each", async () => {
  const { desktopMenuIcon } = await import("./workspace-command-icons.js");
  const flyout = railFlyout(shellState());
  for (const item of flyout) {
    if (item.separator) continue;
    assert.equal(item.accessKey, undefined,
      `${item.id} would take a letter Help never assigns; the View alphabet belongs to the documented rows`);
    assert.ok(desktopMenuIcon(item.id), `${item.id} must carry an icon, like every other menu row`);
  }
  assert.equal(desktopMenuIcon("view.rail-toolbar-edit"), "workspace", "a family row is a surface toggle");
  assert.equal(desktopMenuIcon("view.toolbars-customize"), "settings", "Customize is the dialog the rail button opens");
  assert.equal(desktopMenuIcon("view.reset-all-toolbars"), "undo", "the row restores the factory toolbars");
});

test("CB-64: the rendered View popup carries the rail rows and ticks only the displayed families", () => {
  const recorded = recordHost();
  renderDesktopShell(recorded.host, shellState(), {
    onWindowOpen: () => {},
    onWindowClose: () => {},
    onCommand: () => {},
  });
  const html = recorded.html();
  assert.match(html, /data-desktop-submenu-popup="view\.toolbars"/, "the flyout must be in the DOM for a hover to open it");
  const tags = [...html.matchAll(/<button[^>]*data-desktop-item="view\.rail-toolbar-[a-z-]+"[^>]*>/g)].map((match) => match[0]);
  assert.equal(tags.length, RAIL_ROWS.length, "all 24 toolbars must be clickable, not just the visible ones");
  const marked = tags.filter((tag) => tag.includes('aria-checked="true"'));
  assert.equal(marked.length, RAIL_ROWS.filter((family) => family.visible).length,
    "exactly the displayed families may read as ticked in the markup");
  for (const family of RAIL_ROWS) {
    const tag = tags.find((candidate) => candidate.includes(`data-desktop-item="view.rail-toolbar-${family.id}"`));
    assert.ok(tag, `${family.id} must be rendered`);
    assert.equal(tag.includes('aria-checked="true"'), family.visible, `${family.id}: the tick must match the document`);
    assert.ok(tag.includes(`data-desktop-command="view.rail-toolbar-${family.id}"`), `${family.id}: a click must run its own command`);
  }
  assert.match(html, /data-desktop-command="view\.toolbars-customize"/);
  assert.match(html, /data-desktop-command="view\.reset-all-toolbars"/);
});

test("the Project menu opens the Activities window before any other project command", () => {
  const project = getDesktopMenus(shellState()).find((menu) => menu.id === "project");
  assert.ok(project);
  assert.equal(project.items[0]?.id, "project.activities");
  assert.equal(project.items[0]?.window, "schedule");
  assert.equal(project.items[0]?.label.en, "Activities");
});

test("Project > Set Default Project runs the browser-local default and marks itself", () => {
  // Help p.68 lists the row on the Project menu. It writes the user's own browser
  // register (the platform has no server field for a session default), so it must
  // be an enabled command, and it states its result by checking itself only when
  // the active project tab already is that default.
  const tabs = [
    { id: "p-1", name: "Alpha", active: true },
    { id: "p-2", name: "Beta", active: false },
  ];
  const row = (defaultProjectId: string | null) => getDesktopMenus({
    ...shellState(),
    projectTabs: tabs,
    defaultProjectId,
  }).find((menu) => menu.id === "project")!.items.find((item) => item.id === "project.set-default");

  const unset = row(null);
  assert.ok(unset, "the Project menu has no Set Default Project row");
  assert.equal(unset.command, "project.set-default");
  assert.equal(unset.disabledReason, undefined, "the row writes a preference that works");
  assert.equal(unset.checked, false);
  assert.match(`${unset.label.en} ${unset.label.fa}`, /Default Project|پیش‌فرض/);

  // Help p.44 prints Alt+P, P for this row. The letter used to be spent on CUBI's
  // own Properties row, which keeps its command and answers to J instead.
  assert.equal(unset.accessKey, "p", "Help p.44 prints Alt+P, P for Set Default Project");
  assert.equal(unset.shortcut, "Alt+P, P");
  const properties = getDesktopMenus(shellState())
    .find((menu) => menu.id === "project")!
    .items.find((item) => item.id === "project.settings");
  assert.equal(properties?.command, "project.settings", "Properties keeps its command");
  assert.equal(properties?.accessKey, "j", "Properties gives Help's P back");

  assert.equal(row("p-1")?.checked, true, "the row must show the open project as the default");
  assert.equal(row("p-2")?.checked, false, "an inactive tab is not the open project");
});

test("Project menu Baselines and Update progress open the pages that ship the behaviour", () => {
  // Chapter 2 audit: both rows were disabled with "not available in this workspace
  // yet" while the surfaces exist - the Cost page carries the stored baselines and the
  // capture form, the Progress window is the progress-entry page. A row that opens a
  // real page must not advertise a missing service.
  const byId = new Map(getDesktopMenus(shellState()).flatMap((menu) => menu.items.map((item) => [item.id, item])));
  for (const id of ["project.baseline", "project.progress"]) {
    const item = byId.get(id);
    assert.ok(item, `${id} is missing from the menu model`);
    assert.equal(item.disabledReason, undefined, `${id} is disabled while its page ships`);
    assert.ok(item.window, `${id} does not open a window`);
  }
  assert.equal(byId.get("project.baseline")?.window, "cost");
  assert.equal(byId.get("project.progress")?.window, "progress");
  // The comparison dialog stays an honest gap: no comparison API is claimed
  // (docs/workspace/architecture/workspace-dialog-inventory.md, CMP-01).
  assert.ok(byId.get("project.compare")?.disabledReason, "project.compare must state its missing contract");
});

test("window shortcuts only advertise the Alt+1…9 keys the keydown handler claims", () => {
  const byId = menusById();
  assert.equal(byId.get("window.project")?.shortcut, "Alt+1");
  assert.equal(byId.get("window.schedule")?.shortcut, "Alt+2");
  // More windows can be open, but only nine single-digit Alt chords
  // exist; later windows must not show a shortcut that would do nothing.
  for (const [id, item] of byId) {
    if (!id.startsWith("window.")) continue;
    if (item.shortcut === undefined) continue;
    assert.match(item.shortcut, /^Alt\+[1-9]$/, `${id} advertises ${item.shortcut}`);
  }
});

test("the consolidated menus keep every scheduling, resource and report command", () => {
  const byId = new Map(getDesktopMenus(shellState()).flatMap((menu) => menu.items.map((item) => [item.id, item])));
  for (const id of [
    "file.open-layout",
    "file.save-layout",
    "file.save-layout-as",
    "view.bars",
    "view.font-row",
    "view.preferences",
    "view.line-numbers",
    "project.schedule",
    "project.schedule-options",
    "project.formula",
    "project.assign-resources",
    "project.predecessors",
    "project.relationships",
    "tools.import-export",
    "tools.reports",
    "file.print-preview",
    "tools.generate-report",
  ]) {
    assert.ok(byId.has(id), `${id} must survive the menu consolidation`);
  }
  const save = byId.get("file.save-layout");
  assert.equal(save?.command, "layout.save");
});

test("every menu entry opens a window, runs a command, or states why it is unavailable", () => {
  const check = (menuId: string, items: readonly DesktopMenuItem[], locale: string): void => {
    for (const item of items) {
      if (item.separator) continue;
      if (item.submenu) {
        assert.ok(item.submenu.length > 0, `${menuId}/${item.id} is an empty flyout`);
        assert.ok(item.label[locale === "fa" ? "fa" : "en"].trim().length > 0);
        check(menuId, item.submenu, locale);
        continue;
      }
      assert.ok(
        Boolean(item.window) || Boolean(item.command) || Boolean(item.disabledReason),
        `${menuId}/${item.id} has no effect`,
      );
      assert.ok(
        !item.disabledReason || !item.window,
        `${menuId}/${item.id} must not advertise a window it cannot open`,
      );
      assert.ok(item.label[locale === "fa" ? "fa" : "en"].trim().length > 0);
    }
  };
  for (const locale of ["en", "fa"]) {
    for (const menu of getDesktopMenus(shellState({}, locale))) {
      check(menu.id, menu.items, locale);
    }
  }
});

test("the canonical menu bar reaches the reports, administration, exchange and backup windows", () => {
  for (const locale of ["en", "fa"]) {
    // Help p.16 renders Tools > Reports as a flyout, so the reachable rows are
    // walked through their parents; the reports window must still be one click
    // away from the Tools menu either way.
    const byId = new Map(
      getDesktopMenus(shellState({}, locale)).flatMap((menu) => flattenMenuItems(menu.items).map((item) => [item.id, item])),
    );
    const expected: Record<string, string> = {
      "tools.reports.window": "reports",
      "tools.import-export": "exchange",
      "tools.backup": "backup",
      "admin.recovery": "backup",
      // The four Help-named administration surfaces run commands instead of
      // pointing at a bare window: each command selects its own tab, so the
      // menu row, the toolbar icon and the hot key cannot drift apart.
      "admin.permissions": "administration:matrix",
      // G57530-01 pp. 73-76 give Users its own Admin window (the Add User dialog
      // and its General / Global Access / Module Access tabs); CUBI ships it as
      // the users tab of the same Administration page.
      "admin.users": "administration:users",
      // G57530-01 pp. 76-78 give Security Profiles its own Admin window; CUBI
      // ships it as the security tab of the same Administration page.
      "admin.security": "administration:security",
      "admin.categories": "administration:dictionaries",
      // G57530-01 §6 pp. 52-53 give Currencies its own Admin window and menu row.
      "admin.currencies": "administration:currencies",
      "admin.periods": "administration:periods",
      "admin.preferences": "administration:preferences",
      "admin.audit": "administration:audit",
    };
    for (const [id, destination] of Object.entries(expected)) {
      const [window, tab] = destination.split(":");
      const item = byId.get(id);
      assert.ok(item, `${id} must exist in the ${locale} menu bar`);
      if (tab) {
        assert.equal(item?.command, id, `${id} must run its own command`);
        assert.equal(item?.window, undefined, `${id} selects a tab, so it cannot also be a bare window link`);
      } else {
        assert.equal(item?.window, window, `${id} must open the ${window} window`);
      }
      assert.equal(item?.disabledReason, undefined, `${id} must be enabled now that ${window} ships`);
      assert.ok(item?.label[locale === "fa" ? "fa" : "en"].trim().length > 0);
    }
  }
  // Non-administrators keep the same workspace but never see the role-gated menu.
  const limited = new Set(getDesktopMenus(shellState({ canAdminister: false })).flatMap((menu) => menu.items.map((item) => item.id)));
  assert.ok(!limited.has("admin.permissions"), "non-administrators must not see administration commands");
  assert.ok(limited.has("tools.import-export") && limited.has("tools.backup"), "project-level surfaces stay available");
});

test("window titles cover every navigation surface and avoid third-party product names", () => {
  const titles = Object.keys(WINDOW_TITLES);
  assert.deepEqual(titles, [
    "project",
    "wbs",
    "schedule",
    "progress",
    "resources",
    "assignments",
    "roles",
    "calendars",
    "cost",
    "expenses",
    "documents",
    "reports",
    "tracking",
    "issues",
    "risks",
    "thresholds",
    "control",
    "settings",
    "administration",
    "exchange",
    "backup",
  ]);
  const text = getDesktopMenus(shellState())
    .flatMap((menu) => [menu.label.en, ...menu.items.flatMap((item) => [item.label.en, item.shortcut ?? ""])])
    .join(" ");
  assert.ok(!/oracle|primavera/i.test(text), "user-facing chrome must use CUBI names only");
  // Distinct windows must be distinguishable in the tab strip; two menus named
  // "Tracking" would make the progress and tracking windows indistinguishable.
  for (const language of ["en", "fa"] as const) {
    const labels = Object.values(WINDOW_TITLES).map((title) => title[language]);
    assert.equal(new Set(labels).size, labels.length, `${language} window titles must be unique`);
  }
});

test("File > Close All, Ctrl+W and the Standard close button run one close-all command", () => {
  const menus = getDesktopMenus(shellState());
  const file = menus.find((menu) => menu.id === "workspace");
  const row = file?.items.find((item) => item.id === "workspace.close-all");
  assert.ok(row, "the File menu must publish Help's Close All row");
  assert.equal(row.command, "project.close-all");
  assert.equal(row.shortcut, "Ctrl+W");
  assert.equal(row.accessKey, "c", "Help binds Alt+F, C to Close All");
  assert.equal(row.disabledReason, undefined, "Close All is available whenever a project is open");

  const toolbar = getDesktopToolbar(shellState({ hasMultipleWindows: false }));
  const button = toolbar.find((item) => item.id === "toolbar.close-window");
  assert.equal(button?.command, "project.close-all", "the Standard toolbar close icon is Help's Close All");
  assert.equal(button?.label.en, "Close All");
  assert.equal(button?.disabledReason, undefined, "Close All stays reachable with a single window");

  const shortcut = getDesktopShortcuts([]).find((item) => item.id === "shortcut.close-window");
  assert.equal(shortcut?.command, "project.close-all");
  assert.equal(shortcut?.label.en, "Close All");
  assert.equal(shortcut?.requires, undefined);
});

test("disabled commands explain the missing precondition instead of failing silently", () => {
  const menus = getDesktopMenus(shellState({
    canUndoLayout: false,
    canRedoLayout: false,
    hasWbs: false,
    hasSelectedActivity: false,
    hasMultipleWindows: false,
    canOpenFieldChooser: false,
  }));
  const byId = new Map(menus.flatMap((menu) => menu.items.map((item) => [item.id, item])));
  for (const id of [
    "edit.undo",
    "edit.redo",
    "project.add-activity",
    "project.edit-activity",
    "workspace.close",
    "view.fields",
  ]) {
    const item = byId.get(id);
    assert.ok(item?.disabledReason?.en, `${id} must explain why it is disabled`);
  }
  assert.equal(byId.get("edit.group-wbs")?.checked, true, "WBS grouping is the default activity view");
});

test("toolbar commands are real and track layout history and selection", () => {
  const toolbar = getDesktopToolbar(shellState());
  assert.ok(toolbar.length >= 8);
  assert.ok(toolbar.every((item) => item.command || item.window || item.fullscreen || item.disabledReason));
  // Clipboard commands are real now; only a command without a server contract
  // stays disabled, and it says so.
  for (const id of ["toolbar.cut", "toolbar.copy", "toolbar.paste"]) {
    assert.equal(toolbar.find((item) => item.id === id)?.disabledReason, undefined, `${id} runs a real command`);
  }
  // Chapter 2 audit: Baselines is not a missing service. The Cost page holds the
  // stored baselines and the capture form, so the strip button opens that window and
  // carries no disabled reason.
  assert.equal(toolbar.find((item) => item.id === "toolbar.baseline")?.disabledReason, undefined, "toolbar.baseline is reachable");
  assert.equal(toolbar.find((item) => item.id === "toolbar.baseline")?.window, "cost", "toolbar.baseline targets the canonical baseline surface");
  assert.ok(toolbar.filter((item) => !item.disabledReason).length > 8);
  const group = toolbar.find((item) => item.id === "toolbar.group-wbs");
  assert.equal(group?.active, true);
  assert.ok(toolbar.some((item) => item.id === "toolbar.bars" && item.command === "dialog.bars"));
  assert.ok(toolbar.some((item) => item.id === "toolbar.font-row" && item.command === "dialog.font-row"));
  assert.ok(toolbar.some((item) => item.id === "toolbar.line-numbers" && item.command === "view.line-numbers"));
  assert.ok(toolbar.some((item) => item.id === "toolbar.preferences" && item.command === "dialog.user-preferences"));

  const withNumbers = getDesktopToolbar(shellState({}, "en", DEFAULT_PRESENTATION_FOR_TEST));
  assert.equal(withNumbers.find((item) => item.id === "toolbar.line-numbers")?.active, true);

  const limited = getDesktopToolbar(shellState({ canUndoLayout: false, hasSelectedActivity: false }));
  assert.ok(limited.find((item) => item.id === "toolbar.undo")?.disabledReason);
  assert.ok(limited.find((item) => item.id === "toolbar.edit-activity")?.disabledReason);
});

test("Persian labels are provided for menus, items and window titles", () => {
  const menus = getDesktopMenus(shellState({}, "fa"));
  assert.equal(menus[0]?.label.fa, "فایل");
  assert.equal(menus[0]?.label.en, "File");
  assert.equal(menus[4]?.label.en, "Organization");
  assert.equal(menus[4]?.label.fa, "سازمان");
  assert.equal(menus[5]?.label.en, "Tools");
  assert.equal(menus[6]?.label.en, "Admin");
  assert.ok(menus.every((menu) => menu.items.every((item) => item.label.fa.trim().length > 0)));
  assert.equal(WINDOW_TITLES.schedule.fa, "فعالیت‌ها");
});

test("the desktop shell renders one tab strip and dispatches close for the selected window", () => {
  const listeners = new Map<string, (event: Event) => void>();
  const host = {
    innerHTML: "",
    querySelectorAll: () => [] as HTMLElement[],
    querySelector: () => null,
    addEventListener: (type: string, listener: (event: Event) => void) => listeners.set(type, listener),
  };
  const closed: string[] = [];
  renderDesktopShell(host as unknown as HTMLElement, shellState(), {
    onWindowOpen: () => {},
    onWindowClose: (window) => closed.push(window),
    onCommand: () => {},
  });
  assert.match(host.innerHTML, /class="cp-window-tabs"/);
  assert.match(host.innerHTML, /role="tab" aria-selected="true" data-window-tab="schedule"/);
  assert.match(host.innerHTML, /data-window-tab="project"/);
  assert.match(host.innerHTML, /data-window-close="project"/);
  assert.equal((host.innerHTML.match(/class="cp-window-tabs"/g) ?? []).length, 1);
  const target = {
    dataset: { windowClose: "project" },
    closest: (selector: string) => (selector === "[data-window-close]" ? target : null),
  };
  listeners.get("click")?.({ target, stopPropagation: () => {} } as unknown as Event);
  assert.deepEqual(closed, ["project"]);
});

function recordHost(): { host: HTMLElement; keydown: Array<(event: Event) => void>; html: () => string } {
  const keydown: Array<(event: Event) => void> = [];
  const host = {
    innerHTML: "",
    addEventListener: (type: string, listener: (event: Event) => void) => {
      if (type === "keydown") keydown.push(listener);
    },
    querySelectorAll: () => [],
    querySelector: () => null,
    contains: () => true,
  };
  return {
    host: host as unknown as HTMLElement,
    keydown,
    html: () => host.innerHTML,
  };
}

test("every shortcut in the catalog is documented, unique and executable or explicitly unavailable", () => {
  const shortcuts = getDesktopShortcuts(["project", "schedule"]);
  assert.equal(new Set(shortcuts.map((item) => item.id)).size, shortcuts.length);
  assert.equal(new Set(shortcuts.map((item) => item.keys)).size, shortcuts.length, "two commands must not advertise the same keys");
  for (const shortcut of shortcuts) {
    assert.ok(shortcut.label.en.trim() && shortcut.label.fa.trim(), `${shortcut.id} needs both labels`);
    assert.ok(shortcut.keys.trim(), `${shortcut.id} needs a key chord`);
    assert.ok(
      Boolean(shortcut.command) || Boolean(shortcut.window) || Boolean(shortcut.unavailable),
      `${shortcut.id} must run, open, or say why it cannot`,
    );
  }
  assert.deepEqual(
    shortcuts.slice(-2).map((item) => [item.id, item.keys, item.window]),
    [["shortcut.window.project", "Alt+1", "project"], ["shortcut.window.schedule", "Alt+2", "schedule"]],
  );
  assert.deepEqual(getDesktopShortcuts([]).filter((item) => item.id.startsWith("shortcut.window.")), []);
});

test("the shortcut catalogue is conflict-free and conflicts are reported", () => {
  assert.deepEqual(shortcutConflicts(getDesktopShortcuts(["project", "schedule", "wbs"])), []);
  const clash: DesktopShortcut[] = [
    { id: "shortcut.test-a", label: { en: "A", fa: "الف" }, keys: "Ctrl+K", chord: { key: "k", ctrlOrMeta: true } },
    { id: "shortcut.test-b", label: { en: "B", fa: "ب" }, keys: "Ctrl+K", chord: { key: "k", ctrlOrMeta: true } },
  ];
  assert.deepEqual(shortcutConflicts(clash), [{ keys: "ctrl+k", ids: ["shortcut.test-a", "shortcut.test-b"] }]);
});

test("the shortcuts dialog is searchable and explains conflicts", () => {
  const recorded = recordHost();
  renderDesktopShell(recorded.host, shellState(), {
    onWindowOpen: () => {},
    onWindowClose: () => {},
    onCommand: () => {},
  });
  const html = recorded.html();
  assert.match(html, /data-desktop-dialog="shortcuts"/);
  assert.match(html, /data-shortcut-search/);
  assert.match(html, /data-shortcut-row data-shortcut-text="new project پروژهٔ جدید window project ctrl\+n"/);
  assert.match(html, /data-shortcut-empty hidden/);
  assert.doesNotMatch(html, /cp-shortcut-conflicts/);
});

test("a repaint restores the typed shortcut search rather than an empty box over a filtered table", () => {
  // The shell decides what to restore by reading the open dialog out of the DOM before it writes, so
  // the fake host has to answer that one selector for the render to look like a background repaint.
  const dialogs: Record<string, { open: boolean; dataset: { desktopDialog: string } }> = {
    'dialog[data-desktop-dialog][open]': { open: true, dataset: { desktopDialog: "shortcuts" } },
  };
  const host = {
    innerHTML: "",
    addEventListener: () => {},
    querySelectorAll: () => [],
    querySelector: (selector: string) => (dialogs[selector] as unknown as HTMLDialogElement) ?? null,
    contains: () => true,
  };
  const shell = host as unknown as HTMLElement;
  const handlers = { onWindowOpen: () => {}, onWindowClose: () => {}, onCommand: () => {} };
  const render = () => renderDesktopShell(shell, shellState(), handlers);
  const rows = (markup: string) => [...markup.matchAll(/<tr data-shortcut-row( hidden)? data-shortcut-text="([^"]*)"/g)];

  render();
  assert.match(host.innerHTML, /data-shortcut-search[^>]*value=""/);
  assert.doesNotMatch(host.innerHTML, /<tr data-shortcut-row hidden/);
  assert.ok(rows(host.innerHTML).length > 20, "the whole catalogue is on screen before anything is typed");

  recordShortcutSearch(shell, "layout");
  render();
  assert.match(host.innerHTML, /data-shortcut-search[^>]*value="layout"/, "the field keeps what was typed");
  for (const row of rows(host.innerHTML)) {
    assert.equal(
      row[1] === " hidden",
      !row[2].includes("layout"),
      `row "${row[2]}" hidden=${row[1] === " hidden"} against the restored query`,
    );
  }
  assert.match(host.innerHTML, /data-shortcut-empty hidden/, "rows matched, so the no-match note stays away");

  // A query that matches nothing has to show its own emptiness rather than a table that looks intact.
  recordShortcutSearch(shell, "zzz");
  render();
  assert.match(host.innerHTML, /data-shortcut-search[^>]*value="zzz"/);
  assert.equal(rows(host.innerHTML).filter((row) => row[1] !== " hidden").length, 0, "nothing matches");
  assert.doesNotMatch(host.innerHTML, /data-shortcut-empty hidden/, "the no-match note is visible");

  // A close that does reach the shell arrives as a render with no open dialog. The query goes with it:
  // reopening must not come up filtered by a search nobody can see any more.
  delete dialogs["dialog[data-desktop-dialog][open]"];
  render();
  assert.match(host.innerHTML, /data-shortcut-search[^>]*value=""/, "the retired query is not restored");
  assert.doesNotMatch(host.innerHTML, /<tr data-shortcut-row hidden/, "the whole catalogue is back");
  assert.match(host.innerHTML, /data-shortcut-empty hidden/);
});

test("closing the catalogue without a render retires the search on the node too", () => {
  // The dismissal the shell never sees: form method="dialog" and Escape hide this very node in place, so
  // the close listener has to reset it. The fake dialog answers only the selectors that listener touches;
  // each assertion below fails if the reset skips that half, which is what the witness caught.
  const rows = [{ hidden: true }, { hidden: true }, { hidden: false }];
  const field = { value: "layout" };
  const emptyNote = { hidden: false };
  const dialog = {
    querySelector: (selector: string) =>
      selector === "[data-shortcut-search]" ? field : selector === "[data-shortcut-empty]" ? emptyNote : null,
    querySelectorAll: (selector: string) => (selector === "[data-shortcut-row]" ? rows : []),
  };
  // The fake still reports the catalogue open, which isolates the recorded half of the reset from the
  // render-time rule: without the delete this render restores "layout" however the node was left.
  const dialogs: Record<string, { open: boolean; dataset: { desktopDialog: string } }> = {
    'dialog[data-desktop-dialog][open]': { open: true, dataset: { desktopDialog: "shortcuts" } },
  };
  const host = {
    innerHTML: "",
    addEventListener: () => {},
    querySelectorAll: () => [],
    querySelector: (selector: string) => (dialogs[selector] as unknown as HTMLDialogElement) ?? null,
    contains: () => true,
  };
  const shell = host as unknown as HTMLElement;
  const handlers = { onWindowOpen: () => {}, onWindowClose: () => {}, onCommand: () => {} };

  recordShortcutSearch(shell, "layout");
  clearShortcutSearch(shell, dialog as unknown as HTMLElement);
  assert.equal(field.value, "", "the box is empty for whoever opens it next");
  assert.deepEqual(rows.map((row) => row.hidden), [false, false, false], "every row is on screen again");
  assert.equal(emptyNote.hidden, true, "the no-match note is put away with the query");
  renderDesktopShell(shell, shellState(), handlers);
  assert.match(host.innerHTML, /data-shortcut-search[^>]*value=""/, "the recorded query is gone as well");
  assert.doesNotMatch(host.innerHTML, /<tr data-shortcut-row hidden/, "the reopened catalogue is whole");

  // Restoring a value means writing it into an attribute, so the quotes and angle brackets a person can
  // type have to leave the markup as text rather than as markup of their own.
  recordShortcutSearch(shell, 'a"<b>');
  renderDesktopShell(shell, shellState(), handlers);
  assert.match(host.innerHTML, /data-shortcut-search[^>]*value="a&quot;&lt;b&gt;"/);
  assert.doesNotMatch(host.innerHTML, /value="a"<b>/, "a typed quote cannot close the attribute");
});

test("the shortcut search finds a row in either language and by id or chord", () => {
  const shortcuts = getDesktopShortcuts(["schedule"]);
  const byId = (id: string) => shortcuts.find((item) => item.id === id)!;
  const search = (id: string, locale: string, query: string) =>
    shortcutSearchText(byId(id), locale).includes(normalizeShortcutSearchText(query));

  // The Persian dialog used to hold only Persian text, so the English name of the
  // same command matched nothing (and the reverse). Both directions have to work.
  assert.ok(search("shortcut.save-layout", "fa", "layout"), "English name in the Persian dialog");
  assert.ok(search("shortcut.save-layout", "fa", "Save layout"));
  assert.ok(search("shortcut.save-layout", "en", "چیدمان"), "Persian name in the English dialog");
  assert.ok(search("shortcut.new", "en", "پروژهٔ جدید"));
  // Command id and chord are part of the same index, so a user who knows either
  // finds the row.
  assert.ok(search("shortcut.save-layout", "fa", "layout.save"));
  assert.ok(search("shortcut.schedule", "en", "f9"));
  assert.ok(search("shortcut.delete", "fa", "delete activity"));
  // The Persian label carries a zero-width non-joiner and the Persian ی. A query
  // typed without either, or with the Arabic yeh an Arabic keyboard produces, is
  // the same word and must still match.
  assert.ok(search("shortcut.schedule", "fa", "زمانبندی"), "the word typed without the non-joiner");
  assert.ok(search("shortcut.schedule", "fa", "زمانبندي"), "the word typed on an Arabic keyboard");
  assert.ok(!search("shortcut.save-layout", "en", "printing"), "an unrelated word stays filtered out");
});

test("the shortcut matcher honours every modifier and the availability gate", () => {
  const shortcuts = getDesktopShortcuts(["schedule"]);
  const match = (event: { key: string; ctrlKey?: boolean; shiftKey?: boolean; altKey?: boolean; code?: string }) =>
    matchDesktopShortcut(event, shortcuts)?.id;
  assert.equal(match({ key: "n", ctrlKey: true }), "shortcut.new");
  assert.equal(match({ key: "n" }), undefined, "an unmodified letter is typing, not a command");
  assert.equal(match({ key: "n", ctrlKey: true, shiftKey: true }), undefined);
  assert.equal(match({ key: "F9", shiftKey: true }), "shortcut.leveling");
  assert.equal(match({ key: "1", altKey: true }), "shortcut.window.schedule");
  assert.equal(match({ key: "NumpadAdd", code: "NumpadAdd", ctrlKey: true }), "shortcut.expand-all");

  // Help's F1 family (PDF p.46): plain F1 is this window's topic, Ctrl+F1 is Local
  // Help, Ctrl+Alt+F1 is Online Help. The three chords must not shadow each other,
  // and a bare Alt+F1 stays unclaimed so the browser keeps whatever it does with it.
  assert.equal(match({ key: "F1" }), "shortcut.help");
  assert.equal(match({ key: "F1", ctrlKey: true }), "shortcut.documentation");
  assert.equal(match({ key: "F1", ctrlKey: true, altKey: true }), "shortcut.online-help");
  assert.equal(match({ key: "F1", altKey: true }), undefined);

  const expand = getDesktopShortcuts().find((item) => item.id === "shortcut.expand-all");
  assert.ok(expand);
  assert.equal(shortcutUnavailableReason(expand, capable), null);
  const reason = shortcutUnavailableReason(expand, { ...capable, groupByWbs: false });
  assert.ok(reason?.en && reason.fa, "an unavailable shortcut must explain itself");
  const cut = getDesktopShortcuts().find((item) => item.id === "shortcut.cut");
  assert.ok(cut);
  assert.equal(cut.command, "edit.cut");
  assert.equal(shortcutUnavailableReason(cut, capable), null);
  assert.match(
    shortcutUnavailableReason(cut, { ...capable, hasSelectedActivity: false })?.en ?? "",
    /Select an activity/i,
  );
});

/**
 * ENG-KEY-K133. Help v26 (Using Shortcut Keys, PDF p.46 / printed p.17) gives the Tools
 * menu exactly three chords - <F9> Schedule, <Shift>+<F9> Level Resources, <Shift>+<F12>
 * Disable Auto-Reorganization - and no chord at all to Schedule options. The audit reported
 * the Level Resources chord as BLOCKED (KEY_REASSIGNED + BLOCKED_MISSING_SURFACE) while the
 * shell answered Shift+F9 with project.schedule-options and parked the leveling row as
 * "not available yet". CB-16 shipped the dialog, so the chord now has its documented target.
 */
test("Help's Shift+F9 opens the Level Resources dialog instead of Schedule options", () => {
  const shortcuts = getDesktopShortcuts(["schedule"]);
  const f9 = shortcuts
    .filter((entry) => /f9/i.test(entry.chord.key ?? ""))
    .map((entry) => [entry.keys, entry.command] as const);
  assert.deepEqual(
    f9,
    [["F9", "tools.run-schedule"], ["Shift+F9", "dialog.level-resources"]],
    "each F9 chord has exactly one owner, and <Shift>+<F9> is Help's Level Resources",
  );
  assert.equal(matchDesktopShortcut({ key: "F9", shiftKey: true }, shortcuts)?.id, "shortcut.leveling");
  assert.equal(matchDesktopShortcut({ key: "F7" }, shortcuts), null, "Help binds <F7> to Spell Check, so CUBI must not answer it");
  assert.equal(
    shortcuts.some((entry) => entry.id === "shortcut.schedule-options"),
    false,
    "the invented Schedule-options chord is gone; the command keeps its menu and toolbar rows",
  );
  assert.deepEqual(shortcutConflicts(shortcuts), []);

  // The Tools menu row Help documents (Alt+T, L) names the same chord, so the menu and the
  // keyboard cannot drift apart.
  const toolsItem = getDesktopMenus(shellState({ hasActivities: true }))
    .find((menu) => menu.id === "tools")
    ?.items.find((item) => item.id === "tools.level-resources");
  assert.equal(toolsItem?.command, "dialog.level-resources");
  assert.equal(toolsItem?.shortcut, "Shift+F9");
  assert.equal(toolsItem?.disabledReason, undefined, "the dialog ships, so the row must not sit disabled");

  // Schedule options stays reachable without a chord: its Project menu row and the schedule
  // window's Options toolbar button are the shipped paths.
  const menus = getDesktopMenus(shellState({ hasActivities: true }));
  assert.ok(
    menus.find((menu) => menu.id === "project")?.items.some((item) => item.id === "project.schedule-options"),
    "Schedule options keeps a menu row",
  );
  assert.ok(
    getDesktopToolbar(shellState({ hasActivities: true })).some((entry) => entry.command === "project.schedule-options"),
    "Schedule options keeps a toolbar button",
  );
});

/** The chord must actually raise the dialog, not merely match a catalogue row. */
test("pressing Shift+F9 opens the Level Resources dialog and asks the host for its catalogue", () => {
  const opens: string[] = [];
  let shown = 0;
  const dialog = { showModal: () => { shown += 1; }, setAttribute: () => { shown += 1; } };
  const keydown: Array<(event: Event) => void> = [];
  const shellHost = {
    innerHTML: "",
    addEventListener: (type: string, listener: (event: Event) => void) => {
      if (type === "keydown") keydown.push(listener);
    },
    querySelectorAll: () => [],
    querySelector: (selector: string) =>
      selector === '[data-desktop-dialog="level-resources"]' ? (dialog as unknown as HTMLDialogElement) : null,
    contains: () => true,
  };
  const host = shellHost as unknown as HTMLElement;
  const commands: string[] = [];
  renderDesktopShell(host, shellState({ hasActivities: true }), {
    onWindowOpen: () => {},
    onWindowClose: () => {},
    onCommand: (command) => { commands.push(command); },
    onDialogOpen: (name) => { opens.push(name); },
  });
  assert.match(String(shellHost.innerHTML), /data-desktop-dialog="level-resources"/, "the render must put the dialog node on the host or the chord silently does nothing");

  let prevented = 0;
  const press = (event: Record<string, unknown>) => {
    for (const listener of keydown) listener(event as unknown as Event);
  };
  press({ key: "F9", shiftKey: true, target: null, preventDefault: () => { prevented += 1; } });
  assert.equal(prevented, 1, "the shell claims Help's chord");
  assert.deepEqual(opens, ["level-resources"], "the host is told to read the leveling catalogue");
  assert.equal(shown, 1, "the dialog reaches the screen");
  assert.deepEqual(commands, [], "the chord opens the dialog rather than dispatching a different command");

  // The same chord in a project with no activity rows explains itself instead of opening an
  // empty dialog or silently doing nothing.
  press({ key: "F9", target: null, preventDefault: () => { prevented += 1; } });
  assert.deepEqual(commands, ["tools.run-schedule"], "plain <F9> stays Help's Schedule row");
  assert.deepEqual(opens, ["level-resources"], "Shift+F9 opened once");
  const levelingRow = getDesktopShortcuts(["schedule"]).find((entry) => entry.id === "shortcut.leveling");
  assert.match(
    shortcutUnavailableReason(levelingRow!, shellState({ hasActivities: false }).capabilities)?.en ?? "",
    /Load activities/i,
    "the gate reuses the reason the toolbar already shows",
  );
  assert.equal(shortcutUnavailableReason(levelingRow!, shellState({ hasActivities: true }).capabilities), null);
});

test("documented but unserviced shortcuts never dispatch a command", () => {
  const recorded = recordHost();
  const dispatched: string[] = [];
  renderDesktopShell(recorded.host, shellState(), {
    onWindowOpen: () => {},
    onWindowClose: () => {},
    onCommand: (command) => { dispatched.push(command); },
  });
  const press = (event: Record<string, unknown>) => {
    for (const listener of recorded.keydown) listener(event as unknown as Event);
  };
  press({ key: "F7", target: null, preventDefault: () => {} });
  press({ key: "F10", target: null, preventDefault: () => {} });
  assert.deepEqual(dispatched, []);
  // Find Next is serviced now: F3 dispatches the real Edit > Find Next command
  // instead of being recorded as an unavailable chord, so it joins the list below
  // rather than staying in the silent group above.
  press({ key: "F3", target: null, preventDefault: () => {} });
  assert.deepEqual(dispatched, ["edit.find-next"]);
  // Cut, Copy, Paste and Delete are serviced now: the chords dispatch the real
  // activity commands instead of being recorded as unavailable.
  press({ key: "x", ctrlKey: true, target: null, preventDefault: () => {} });
  press({ key: "c", ctrlKey: true, target: null, preventDefault: () => {} });
  press({ key: "v", ctrlKey: true, target: null, preventDefault: () => {} });
  press({ key: "Delete", target: null, preventDefault: () => {} });
  assert.deepEqual(dispatched, ["edit.find-next", "edit.cut", "edit.copy", "edit.paste", "edit.delete"]);
  press({ key: "F5", target: null, preventDefault: () => {} });
  assert.deepEqual(dispatched, ["edit.find-next", "edit.cut", "edit.copy", "edit.paste", "edit.delete", "workspace.refresh"]);
});

test("a viewer's clipboard chords stay silent and explain the role", () => {
  const shortcuts = getDesktopShortcuts();
  const readOnly = { ...capable, canWrite: false };
  for (const id of ["shortcut.cut", "shortcut.copy", "shortcut.paste", "shortcut.delete"]) {
    const shortcut = shortcuts.find((item) => item.id === id);
    assert.ok(shortcut, `${id} must stay in the catalogue`);
    assert.ok(shortcutUnavailableReason(shortcut, readOnly)?.en, `${id} must explain why it cannot run`);
  }
  const noClipboard = shortcuts.find((item) => item.id === "shortcut.paste");
  assert.match(
    shortcutUnavailableReason(noClipboard!, { ...capable, hasClipboard: false })?.en ?? "",
    /Copy or cut an activity first/i,
  );
});

test("typing in a field swallows letter and command shortcuts", () => {
  const recorded = recordHost();
  const dispatched: string[] = [];
  renderDesktopShell(recorded.host, shellState(), {
    onWindowOpen: () => {},
    onWindowClose: () => {},
    onCommand: (command) => { dispatched.push(command); },
  });
  const input = { closest: (selector: string) => (selector.includes("input") ? input : null) };
  for (const listener of recorded.keydown) {
    listener({ key: "F5", ctrlKey: false, target: input, preventDefault: () => {} } as unknown as Event);
  }
  assert.deepEqual(dispatched, []);
});

test("Help p.85 / ADM-004b: F1 answers for the active window while its search field has focus", () => {
  const recorded = recordHost();
  const opened: string[] = [];
  const previous = Object.getOwnPropertyDescriptor(globalThis, "window");
  Object.defineProperty(globalThis, "window", {
    value: { open: (url: string) => opened.push(url) },
    configurable: true,
  });
  try {
    renderDesktopShell(recorded.host, { ...shellState(), activeWindow: "project" }, {
      onWindowOpen: () => {},
      onWindowClose: () => {},
      onCommand: () => {},
    });
    // The Projects register focuses [data-project-search] on open, and every
    // register window may do the same; a focused input is not text for F1.
    const input = { closest: (selector: string) => (selector.includes("input") ? input : null) };
    let prevented = 0;
    for (const listener of recorded.keydown) {
      listener({ key: "F1", target: input, preventDefault: () => { prevented += 1; } } as unknown as Event);
    }
    assert.equal(prevented, 1, "F1 must claim the key instead of typing it");
    // ADM-004b / Help ch.14 printed p.108: the printed default has "Always launch Online Help for
    // the F1 shortcut key" not selected, so by default local help launches for F1.
    assert.deepEqual(opened, ["/documentation/"]);
  } finally {
    if (previous) Object.defineProperty(globalThis, "window", previous);
    else Reflect.deleteProperty(globalThis, "window");
  }
});

test("Help p.85: F1 in a modal dialog stays with the dialog", () => {
  const keydown: Array<(event: Event) => void> = [];
  const dialog = { tagName: "DIALOG" };
  const host = {
    innerHTML: "",
    addEventListener: (type: string, listener: (event: Event) => void) => {
      if (type === "keydown") keydown.push(listener);
    },
    querySelectorAll: () => [],
    querySelector: (selector: string) => (selector === "dialog[open]" ? dialog : null),
    contains: () => true,
  } as unknown as HTMLElement;
  renderDesktopShell(host, shellState(), {
    onWindowOpen: () => {},
    onWindowClose: () => {},
    onCommand: () => {},
  });
  let prevented = 0;
  for (const listener of keydown) {
    listener({ key: "F1", target: null, preventDefault: () => { prevented += 1; } } as unknown as Event);
  }
  assert.equal(prevented, 0, "an open modal keeps the keyboard");
});

test("toolbar families follow the closed family list and hidden families leave only the bar", () => {
  const groups = getDesktopToolbarGroups(shellState({}, "en", undefined, ["edit", "reports"]));
  assert.deepEqual(
    groups.map((group) => group.id),
    WORKSPACE_TOOLBAR_GROUPS.filter((id) => id !== "edit" && id !== "reports"),
  );
  for (const group of groups) {
    assert.ok(group.items.length > 0, `${group.id} must not render an empty band`);
    assert.ok(group.items.every((item) => item.group === group.id));
    assert.ok(group.label.en.trim() && group.label.fa.trim());
  }
  const view = getDesktopMenus(shellState({}, "en", undefined, ["edit", "reports"]))
    .find((menu) => menu.id === "view");
  for (const id of ["view.toolbar-edit", "view.toolbar-reports"]) {
    assert.equal(view?.items.find((item) => item.id === id)?.checked, false, "a hidden family stays restorable from View");
  }
});

test("toolbar commands are filtered to the window that can run them", () => {
  const schedule = getDesktopToolbar({ ...shellState(), activeWindow: "schedule" }).map((item) => item.id);
  assert.ok(schedule.includes("toolbar.schedule"));
  assert.ok(schedule.includes("toolbar.columns"));
  assert.equal(schedule.includes("toolbar.reports"), false, "report commands do not belong to the activity window");

  const reports = getDesktopToolbar({ ...shellState(), activeWindow: "reports" }).map((item) => item.id);
  assert.ok(reports.includes("toolbar.reports"));
  assert.equal(reports.includes("toolbar.add-activity"), false);
  assert.equal(reports.includes("toolbar.columns"), false);
});

test("every toolbar icon resolves in the closed registry", () => {
  for (const item of getDesktopToolbar(shellState())) {
    assert.doesNotThrow(() => workspaceIcon(item.icon), `${item.id} uses an unknown icon`);
  }
});

test("dirty windows mark their tab without touching the other tabs", () => {
  const recorded = recordHost();
  renderDesktopShell(recorded.host, { ...shellState(), dirtyWindows: ["project"] }, {
    onWindowOpen: () => {},
    onWindowClose: () => {},
    onCommand: () => {},
  });
  const html = recorded.html();
  assert.match(html, /class="cp-window-tab is-dirty" role="tab" aria-selected="false"[^>]*data-window-dirty="true" data-window-tab="project"/);
  assert.match(html, /cp-window-tab-dirty/);
  assert.doesNotMatch(html, /data-window-dirty="true" data-window-tab="schedule"/);
  assert.match(html, /data-window-close="project"/);
});

test("menu triggers expose their Alt access key and separators render as separators", () => {
  const recorded = recordHost();
  renderDesktopShell(recorded.host, shellState(), {
    onWindowOpen: () => {},
    onWindowClose: () => {},
    onCommand: () => {},
  });
  const html = recorded.html();
  for (const key of ["f", "e", "v", "p", "t", "a", "h"]) {
    assert.match(html, new RegExp(`data-desktop-access="${key}"`));
    assert.match(html, new RegExp(`aria-keyshortcuts="Alt\\+${key.toUpperCase()}"`));
  }
  assert.match(html, /class="cp-menubar-separator" role="separator"/);
});

test("the View → Windows flyout renders collapsed with the active window checked", () => {
  const recorded = recordHost();
  renderDesktopShell(recorded.host, shellState(), {
    onWindowOpen: () => {},
    onWindowClose: () => {},
    onCommand: () => {},
  });
  const html = recorded.html();
  assert.match(html, /data-desktop-submenu="view\.windows"/);
  assert.match(html, /aria-expanded="false" class="cp-menubar-item cp-menubar-submenu-trigger" data-desktop-submenu-trigger="view\.windows"/);
  assert.match(html, /data-desktop-submenu-popup="view\.windows"[^>]*hidden/);
  assert.match(html, /data-desktop-item="window\.schedule"[^>]*data-desktop-window="schedule"[^>]*aria-checked="true"/);
  assert.match(html, /data-desktop-item="window\.wbs"[^>]*data-desktop-window="wbs"/);
  assert.doesNotMatch(html, /data-desktop-item="window\.wbs"[^>]*aria-checked="true"/);
});

test("View menu exposes the Activities Show on Top and Show on Bottom layouts", () => {
  const view = getDesktopMenus({
    ...shellState(),
    activityTopLayout: "activity-network",
    activityBottomLayout: "trace-logic",
  }).find((menu) => menu.id === "view");
  assert.ok(view);
  const item = (id: string) => view.items.find((entry) => entry.id === id);
  for (const id of ["view.top-table", "view.top-table-gantt", "view.top-network", "view.bottom-details", "view.bottom-trace", "view.bottom-none"]) {
    assert.ok(item(id), `missing ${id}`);
  }
  assert.equal(item("view.top-network")?.checked, true);
  assert.equal(item("view.top-table-gantt")?.checked, false);
  assert.equal(item("view.bottom-trace")?.checked, true);
  assert.equal(item("view.bottom-details")?.checked, false);
  assert.equal(item("view.top-network")?.disabledReason, undefined);
  assert.equal(item("view.bottom-trace")?.disabledReason, undefined);
});

// ACT-015: Help v26 Ch.7 printed p.37 of 48 (engineering-v26/pages.txt:19680) admits the Activity Usage
// Spreadsheet to the top layout, and :19734 reaches it through View, Show on Top.
test("View ▸ Show on Top carries the Activity Usage Spreadsheet row", () => {
  const row = (state: Partial<DesktopShellState>) =>
    getDesktopMenus({ ...shellState(), ...state }).find((menu) => menu.id === "view")?.items.find((entry) => entry.id === "view.top-usage-spreadsheet");
  const usage = row({ activityTopLayout: "activity-usage-spreadsheet" });
  assert.ok(usage, "missing view.top-usage-spreadsheet");
  assert.deepEqual(usage?.label, { en: "Show on Top: Activity Usage Spreadsheet", fa: "نمایش در بالا: صفحه‌گستردهٔ مصرف فعالیت" });
  assert.equal(usage?.command, "view.top-usage-spreadsheet");
  assert.equal(usage?.checked, true);
  assert.equal(usage?.disabledReason, undefined);
  // The row checks exactly one layout, and it sits with the other Show on Top rows.
  const view = getDesktopMenus({ ...shellState(), activityTopLayout: "activity-usage-spreadsheet" }).find((menu) => menu.id === "view");
  const ids = (view?.items ?? []).map((entry) => entry.id);
  // One row per layout command, and it sits with the other Show on Top rows.
  assert.equal(ids.filter((entry) => entry === "view.top-usage-spreadsheet").length, 1);
  assert.ok(ids.indexOf("view.top-usage-spreadsheet") < ids.indexOf("view.bottom-details"));
  assert.equal(
    getDesktopMenus({ ...shellState(), activityTopLayout: "activity-usage-spreadsheet" })
      .find((menu) => menu.id === "view")?.items.find((entry) => entry.id === "view.top-table-gantt")?.checked,
    false,
  );
  // Without stored assignment periods the row explains itself instead of painting an empty grid.
  const dry = row({ activityTopLayout: "table-gantt", capabilities: { ...capable, hasAssignmentPeriods: false } });
  assert.equal(dry?.checked, false);
  assert.match(dry?.disabledReason?.en ?? "", /no assignment periods/i);
  // Any other window is out of scope for the Activities layout rows.
  const otherWindow = row({ activeWindow: "project" });
  assert.match(otherWindow?.disabledReason?.en ?? "", /Activities window/i);
});

test("logic layouts explain why they are unavailable instead of pretending to work", () => {
  const view = getDesktopMenus({ ...shellState({ hasRelationships: false }) }).find((menu) => menu.id === "view");
  assert.ok(view);
  assert.match(view.items.find((item) => item.id === "view.top-network")?.disabledReason?.en ?? "", /no persisted relationships/i);
  assert.match(view.items.find((item) => item.id === "view.bottom-trace")?.disabledReason?.en ?? "", /no persisted relationships/i);
  const noSelection = getDesktopMenus({ ...shellState({ hasSelectedActivity: false }) }).find((menu) => menu.id === "view");
  assert.match(noSelection?.items.find((item) => item.id === "view.bottom-trace")?.disabledReason?.en ?? "", /Select an activity/i);
  const otherWindow = getDesktopMenus({ ...shellState(), activeWindow: "project" }).find((menu) => menu.id === "view");
  for (const id of ["view.top-table", "view.top-table-gantt", "view.top-network", "view.bottom-details", "view.bottom-trace", "view.bottom-none"]) {
    assert.match(otherWindow?.items.find((item) => item.id === id)?.disabledReason?.en ?? "", /Activities window/i);
  }
});

test("every application menu item resolves to one recognizable command icon", async () => {
  const { desktopMenuIcon } = await import("./workspace-command-icons.js");
  const check = (menuId: string, items: readonly DesktopMenuItem[]): void => {
    for (const item of items) {
      if (item.separator) {
        assert.equal(desktopMenuIcon(item.id), undefined, `${item.id} is a separator`);
        continue;
      }
      assert.ok(desktopMenuIcon(item.id), `${menuId}/${item.id} must carry an icon`);
      if (item.submenu) check(menuId, item.submenu);
    }
  };
  for (const menu of getDesktopMenus(shellState())) {
    check(menu.id, menu.items);
  }
  assert.equal(desktopMenuIcon("window.schedule"), "gantt");
  assert.equal(desktopMenuIcon("view.windows"), "workspace");
  assert.equal(desktopMenuIcon("project.activities"), "gantt");
  assert.equal(desktopMenuIcon("view.toolbar-layout"), "workspace");
  assert.equal(desktopMenuIcon("view.theme-classic"), "workspace");
});

test("the toolbar follows the Version 26 family order and owns each command once", () => {
  const toolbar = getDesktopToolbar(shellState());
  const groups = getDesktopToolbarGroups(shellState()).map((group) => group.id);
  // Reports and the document windows belong to their own windows, so the
  // Activities context shows the ten families it can actually run.
  assert.deepEqual(groups, ["workspace", "edit", "layout", "view", "project", "activities", "wbs", "gantt", "resources", "tools"]);
  const commands = toolbar
    .map((item) => item.command)
    .filter((value): value is NonNullable<typeof value> => Boolean(value));
  assert.equal(new Set(commands).size, commands.length, "a command must appear in exactly one toolbar family");
  // New and Open are distinct commands that both land on the project window,
  // so only the window navigation command itself must be unique per target.
  const windowTargets = toolbar
    .filter((item) => item.window && !["toolbar.new", "toolbar.open"].includes(item.id))
    .map((item) => item.window);
  assert.equal(new Set(windowTargets).size, windowTargets.length, "a destination window must be opened by one family");
  const layout = toolbar.filter((item) => item.group === "layout").map((item) => item.id);
  assert.deepEqual(layout, [
    "toolbar.open-layout",
    "toolbar.save-layout",
    "toolbar.save-as",
    "toolbar.bars",
    "toolbar.columns",
    "toolbar.timescale",
    "toolbar.filters",
    "toolbar.group-sort",
    "toolbar.group-wbs",
    "toolbar.line-numbers",
    "toolbar.font-row",
    "toolbar.preferences",
  ]);
  assert.equal(toolbar.some((item) => item.id === "toolbar.gantt" && item.group === "layout"), false);
});

test("the activity grid strip uses four distinct reset and split icons", async () => {
  const icons = await import("./workspace-icons.js");
  const names = ["resetTableSplit", "resetDetailsSplit", "resetColumns", "saveAs"] as const;
  const geometries = names.map((name) => icons.workspaceIcon(name));
  assert.equal(new Set(geometries).size, names.length, "each reset command needs its own glyph");
  for (const name of names) assert.ok((icons.WORKSPACE_ICON_NAMES as readonly string[]).includes(name));
});

test("Edit menu exposes Select All, Link/Unlink and honest long-tail entries", () => {
  const edit = getDesktopMenus(shellState()).find((menu) => menu.id === "edit");
  assert.ok(edit);
  const item = (id: string) => edit.items.find((entry) => entry.id === id);
  assert.equal(item("edit.select-all")?.command, "edit.select-all");
  assert.equal(item("edit.select-all")?.shortcut, "Ctrl+A");
  assert.equal(item("edit.select-all")?.disabledReason, undefined);
  assert.equal(item("edit.link")?.command, "edit.link");
  assert.equal(item("edit.unlink")?.command, "edit.unlink");
  // Fill Down states the CUBI equivalent; Dissolve (CB-32) states Help's own precondition for the
  // row, and the route now answers: with a dissolvable selection the menu entry carries no reason
  // at all, and with a measured "not dissolvable" it names Help's precondition instead of a
  // missing service. A host that measured nothing at all says the links are not loaded, which the
  // CB-32 rule test below covers.
  assert.match(item("edit.fill-down")?.disabledReason?.en ?? "", /Activity Details/);
  const notDissolvable = getDesktopMenus(shellState({ selectedDissolvable: false }))
    .find((menu) => menu.id === "edit")?.items.find((entry) => entry.id === "edit.dissolve");
  assert.match(notDissolvable?.disabledReason?.en ?? "", /both a predecessor and a successor/);
  assert.doesNotMatch(notDissolvable?.disabledReason?.en ?? "", /route is unreachable|WBS band/);
  assert.equal(getDesktopMenus(shellState({ selectedDissolvable: true })).find((menu) => menu.id === "edit")?.items.find((entry) => entry.id === "edit.dissolve")?.disabledReason, undefined);
  assert.equal(item("edit.dissolve")?.command, "edit.dissolve");
  // The refusal names the missing half when the host measured the links (apps/web/src/main.ts).
  assert.match(
    getDesktopMenus(shellState({ dissolveRefusal: "NO_PREDECESSOR" })).flatMap((menu) => menu.items).find((entry) => entry.id === "edit.dissolve")?.disabledReason?.en ?? "",
    /no predecessor/,
  );
  assert.match(
    getDesktopMenus(shellState()).find((menu) => menu.id === "project")?.items
      .find((entry) => entry.id === "project.additional-activities")?.disabledReason?.en ?? "",
    /one canonical Activities window/,
  );
});

test("Help's Edit flyouts and Tools/Project rows carry their documented letters and real targets", () => {
  const menus = getDesktopMenus(shellState());
  const menu = (id: string) => menus.find((entry) => entry.id === id);
  const item = (menuId: string, id: string) => menu(menuId)?.items.find((entry) => entry.id === id);

  // Alt+E, A and Alt+E, I are flyouts in "Using Hot Keys", and the Assign flyout
  // owns the five three-key rows CUBI can service. Every child resolves to a
  // command or window the workspace already implements.
  const add = item("edit", "edit.add");
  assert.equal(add?.accessKey, "a", "Help: Alt+E, A");
  assert.deepEqual(
    add?.submenu?.map((entry) => [entry.id, entry.command ?? entry.window]),
    [["edit.add.activity", "project.add-activity"], ["edit.add.wbs", "project.add-wbs"]],
  );
  const assign = item("edit", "edit.assign");
  assert.equal(assign?.accessKey, "i", "Help: Alt+E, I");
  assert.deepEqual(
    assign?.submenu?.map((entry) => [entry.accessKey, entry.id, entry.command ?? entry.window]),
    [
      ["r", "edit.assign.resources", "activity.assign-resources"], // Alt+E, I, R
      ["o", "edit.assign.roles", "roles"], // Alt+E, I, O
      ["c", "edit.assign.activity-codes", "tools.activity-codes"], // Alt+E, I, C
      ["p", "edit.assign.predecessors", "activity.predecessors"], // Alt+E, I, P
      ["s", "edit.assign.successors", "activity.successors"], // Alt+E, I, S
    ],
  );
  assert.equal(assign?.command, undefined, "the flyout row itself is not a command");
  assert.equal(
    assign?.submenu?.find((entry) => entry.id === "edit.assign.resources")?.disabledReason,
    undefined,
    "assignment runs when Help's selected activity is present",
  );
  const unselected = getDesktopMenus(shellState({ hasSelectedActivity: false }))
    .find((entry) => entry.id === "edit")?.items
    .find((entry) => entry.id === "edit.assign")?.submenu
    ?.find((entry) => entry.id === "edit.assign.resources");
  assert.match(unselected?.disabledReason?.en ?? "", /Select an activity/i, "assignment states the missing selection");

  // Row 97 repaired the Activity Codes row of the same flyout. Help's Assign Toolbar says
  // "all of the icons on this toolbar are enabled when the Activities window is active"
  // (printed p. 48, pages.txt:4180-4182) and its row opens the *Assign* Activity Codes dialog
  // (pages.txt:2948-2952), whose CUBI twin is tools.activity-codes (help-toolbar-parity.tsv:18).
  // It used to run admin.dictionaries, which is the p. 50 Dictionaries Toolbar surface the
  // Organization menu refuses with REASONS.admin (:1949) - the fourth door row 96 booked.
  const codesDoor = (menus: ReturnType<typeof getDesktopMenus>) =>
    menus.find((entry) => entry.id === "edit")?.items
      .find((entry) => entry.id === "edit.assign")?.submenu
      ?.find((entry) => entry.id === "edit.assign.activity-codes");
  assert.equal(codesDoor(menus)?.command, "tools.activity-codes", "Alt+E, I, C runs Help p.48's assign twin");
  assert.equal(codesDoor(menus)?.window, undefined, "the door is a command, not a window switch");
  assert.equal(codesDoor(menus)?.disabledReason, undefined, "a selected activity enables it without a role claim");
  const codesUnselected = codesDoor(getDesktopMenus(shellState({ hasSelectedActivity: false })));
  assert.match(codesUnselected?.disabledReason?.en ?? "", /Select an activity/i, "the door states the missing selection");
  assert.ok(codesUnselected?.disabledReason?.fa, "and states it in the second language too");
  // The dictionaries window keeps exactly one door, the role-gated Organization row, on either side
  // of the capability. That is the asymmetry's inverse: no menu path may reach it anonymously.
  for (const state of [shellState(), shellState({ canAdminister: false })]) {
    const carriers = flattenMenuItems(getDesktopMenus(state).flatMap((entry) => entry.items))
      .filter((entry) => entry.command === "admin.dictionaries")
      .map((entry) => entry.id);
    assert.deepEqual(carriers, ["org.dictionaries"], "only the role-gated Organization row carries the dictionaries command");
  }

  // Alt+T, S is Schedule, so the CUBI search row had to give the letter up.
  assert.equal(item("tools", "tools.schedule")?.accessKey, "s");
  assert.equal(item("tools", "tools.schedule")?.command, "tools.run-schedule");
  assert.equal(item("tools", "tools.search")?.accessKey, "e", "search no longer claims Help's Schedule letter");
  // Help v26 printed p.103 of 187 gives Tools > Monitor Thresholds a dialog box of its own ("Use the
  // Monitor Thresholds dialog box to monitor all of the open project's thresholds at once"), so this
  // row stops being a window switch to the register: the register is a destination, the dialog runs
  // the batch. Help's Alt+T, M letter is unchanged by that.
  const monitorThresholdsRow = item("tools", "tools.monitor-thresholds");
  assert.equal(monitorThresholdsRow?.accessKey, "m", "tools.monitor-thresholds answers Help's Alt+T, M");
  assert.equal(monitorThresholdsRow?.command, "dialog.monitor-thresholds");
  assert.equal(monitorThresholdsRow?.window, undefined, "the dialog is Help's own window, not the register");
  assert.equal(monitorThresholdsRow?.disabledReason, undefined);

  // Help v26 Ch.6 names the Issue Navigator as a window of its own ("Choose Tools, Issue
  // Navigator", then "Select the issue you want to review"), and CUBI now ships it over
  // p6-issue-navigator.v1. The row keeps Help's Alt+T, I letter and stops being a window switch to
  // the single-project register: the navigator is the aggregation, the register is a destination.
  const issueNavigation = item("tools", "tools.issue-navigation");
  assert.equal(issueNavigation?.accessKey, "i", "tools.issue-navigation answers Help's Alt+T, I");
  assert.equal(issueNavigation?.command, "tools.issue-navigation");
  assert.equal(issueNavigation?.window, undefined, "the navigator is a dialog, not a window switch");
  assert.equal(
    issueNavigation?.disabledReason,
    undefined,
    "the surface and its endpoint exist, so the row must not be greyed",
  );
  assert.equal(issueNavigation?.label.fa, "پیمایش مسائل…", "the menu row keeps Help's row name");

  // Help v26 Ch.14 (printed "Page 181 of 187") gives Tools > Update Progress its own dialog box,
  // and CUBI now ships that dialog over p6-update-progress.v1. The row therefore runs the command
  // that opens the window instead of switching to Progress, which was only a stand-in while no
  // such surface existed; the Help letter, the command, the absence of a window target and the
  // absence of a grey-out are the four facts that changed together.
  const updateProgress = item("tools", "tools.update-progress");
  assert.equal(updateProgress?.accessKey, "u", "tools.update-progress answers Help's Alt+T, U");
  assert.equal(updateProgress?.command, "tools.update-progress");
  assert.equal(updateProgress?.window, undefined, "Update Progress is a dialog, not a window switch");
  assert.equal(
    updateProgress?.disabledReason,
    undefined,
    "the surface and its endpoints exist, so the row must not be greyed",
  );
  assert.match(updateProgress?.label.en ?? "", /Update Progress/);
  assert.equal(updateProgress?.label.fa, "به‌روزرسانی پیشرفت…", "the menu row and the dialog heading say the same thing");

  // Help v26 Ch.6 (printed "Page 16 of 61") gives Tools > Apply Actuals its own dialog box, and
  // CUBI now ships that dialog over p6-apply-actuals.v1. The row therefore runs a command that
  // opens the window instead of switching to Tracking, which was only a stand-in while no
  // surface existed; the Help letter, the absence of a grey-out and the window-less row are the
  // three facts that changed together.
  const applyActuals = item("tools", "tools.apply-actuals");
  assert.equal(applyActuals?.accessKey, "a", "tools.apply-actuals answers Help's Alt+T, A");
  assert.equal(applyActuals?.command, "tools.apply-actuals");
  assert.equal(applyActuals?.window, undefined, "Apply Actuals is a dialog, not a window switch");
  assert.equal(applyActuals?.disabledReason, undefined, "the surface and its endpoints exist, so the row must not be greyed");
  assert.match(applyActuals?.label.en ?? "", /Apply Actuals/);
  assert.equal(applyActuals?.label.fa, "ثبت عملکرد…", "the menu row and the dialog heading say the same thing");

  // Help v26 (p.45) binds Alt+T, O to Tools > Store Period Performance. CUBI keeps
  // that operation in the Progress window's stored-period section, so the row runs the
  // command that opens the window and focuses the period form; it must not be greyed,
  // because the surface and its API already exist.
  const periodRow = item("tools", "tools.period-performance");
  assert.equal(periodRow?.accessKey, "o", "tools.period-performance answers Help's Alt+T, O");
  assert.equal(periodRow?.command, "tools.period-performance");
  assert.equal(periodRow?.window, undefined, "the row focuses a section, so it runs a command rather than a plain window switch");
  assert.equal(periodRow?.disabledReason, undefined, "the stored-period surface exists, so the row must not be greyed");

  // Alt+P, W and Alt+P, T open windows CUBI already ships.
  assert.equal(item("project", "project.wbs")?.accessKey, "w");
  assert.equal(item("project", "project.wbs")?.window, "wbs");
  assert.equal(item("project", "project.thresholds")?.accessKey, "t");
  assert.equal(item("project", "project.thresholds")?.window, "thresholds");

  // One letter must never run two rows in the same popup level.
  for (const entry of menus) {
    const levels: readonly (readonly DesktopMenuItem[] | undefined)[] = [entry.items, ...entry.items.flatMap((row) => [row.submenu])];
    for (const level of levels) {
      const letters = (level ?? []).map((row) => row.accessKey).filter(Boolean);
      assert.equal(new Set(letters).size, letters.length, `${entry.id}: access letters collide`);
    }
  }
});

test("Find Next is a real Edit row and a working F3, not a parked shortcut", () => {
  const menus = getDesktopMenus(shellState());
  const item = (menuId: string, id: string) => menus.find((e) => e.id === menuId)?.items.find((e) => e.id === id);
  const next = item("edit", "edit.find-next");
  assert.equal(next?.accessKey, "n", "Help: Alt+E, N runs Find Next");
  assert.equal(next?.command, "edit.find-next", "the row runs its own command instead of Find");
  assert.equal(next?.disabledReason, undefined, "Find Next is not parked as unavailable");
  const shortcuts = getDesktopShortcuts(["schedule"]);
  const f3 = shortcuts.find((entry) => entry.id === "shortcut.find-next");
  assert.ok(f3, "F3 stays listed in the shortcut catalogue");
  assert.equal(f3?.command, "edit.find-next", "F3 dispatches Find Next");
  assert.equal(f3?.unavailable, undefined, "the catalogue no longer claims F3 cannot run");
  assert.deepEqual(
    shortcuts.filter((entry) => entry.chord.key === "F3").map((entry) => [entry.id, entry.command]),
    [["shortcut.find-next", "edit.find-next"]],
    "F3 has exactly one owner",
  );
});

test("File's Print Preview and Help's Local Help answer the letters Help documents", () => {
  const menus = getDesktopMenus(shellState());
  const item = (menuId: string, id: string) =>
    menus.find((entry) => entry.id === menuId)?.items.find((entry) => entry.id === id);

  // Alt+F, P prints and Alt+F, V previews. CUBI has one print path - the browser
  // preview, which shows the page as it will print and then prints it - so both
  // rows dispatch the command that exists instead of shipping a second surface,
  // and the copy that used to sit under Tools is gone.
  assert.equal(item("workspace", "file.print")?.command, "file.print");
  const preview = item("workspace", "file.print-preview");
  assert.equal(preview?.accessKey, "v", "Help: Alt+F, V");
  assert.equal(preview?.command, "file.print", "print preview runs the real print path");
  assert.equal(preview?.disabledReason, undefined);
  assert.equal(item("tools", "tools.print-preview"), undefined, "Tools must not keep a second Print Preview row");

  // Help p.43 (Using Hot Keys) spells File > Exit as Alt+F, X. The row dispatches
  // the shell's one existing leave-workspace path instead of adding a second exit
  // implementation, and a browser module cannot close the application itself.
  const exit = item("workspace", "file.exit");
  assert.equal(exit?.accessKey, "x", "Help: Alt+F, X");
  assert.equal(exit?.command, "file.exit", "Exit dispatches the command main.ts answers");
  assert.equal(exit?.disabledReason, undefined, "leaving the workspace never depends on a selection");

  // Alt+H, L opens the documentation this build serves, and the catalogue binds
  // Ctrl+F1 the way Help does. Help reserves Shift+F12 for Tools > Disable
  // Auto-Reorganization, so no CUBI entry may answer that chord with a window.
  const local = item("help", "help.local");
  assert.equal(local?.accessKey, "l", "Help: Alt+H, L");
  assert.equal(local?.command, "help.documentation");
  assert.equal(local?.disabledReason, undefined, "the documentation ships with this build");

  // ADM-004b: Help v26 ch.12 printed p.8 of 49 and ch.14 printed p.108 make the Admin
  // Preferences Online Help URL the target of the Help menu's Online Help row and make a blank
  // URL disable the option for all users. The row runs its own command so the preference is
  // obeyed; Ctrl+Alt+F1 is Help's chord for the same row.
  const online = item("help", "help.online");
  assert.equal(online?.accessKey, "o", "Help: Alt+H, O");
  assert.equal(online?.command, "help.online", "Online Help is its own preference-driven command");
  assert.equal(online?.shortcut, "Ctrl+Alt+F1");
  assert.equal(online?.disabledReason, undefined, "the printed default keeps Online Help on");
  assert.notEqual(online?.command, local?.command, "local and online help stay two different destinations");

  const f1 = getDesktopShortcuts(["schedule"]).filter((entry) => /f1\b/i.test(entry.chord.key ?? ""));
  assert.deepEqual(
    f1.map((entry) => [entry.keys, entry.command]),
    [["F1", "help.context"], ["Ctrl+F1", "help.documentation"], ["Ctrl+Alt+F1", "help.online"]],
  );
  // Help's Tools menu key table binds <Shift>+<F12> to Disable Auto-Reorganization (engineering
  // pages.txt:2263). The row sat unused while no reorganization existed; TOOLS-002 ships the switch, so the
  // chord now answers Help's command and nothing else may take the key.
  const f12 = getDesktopShortcuts(["schedule"]).filter((entry) => /f12/i.test(entry.chord.key ?? ""));
  assert.deepEqual(
    f12.map((entry) => [entry.keys, entry.command]),
    [["Shift+F12", "tools.auto-reorg"]],
    "Shift+F12 runs Help's Tools row, reserved for no other surface",
  );
});

test("ADM-004b: Ctrl+Alt+F1 opens the stored Online Help URL and stays silent when the URL is blank", () => {
  const previous = Object.getOwnPropertyDescriptor(globalThis, "window");
  try {
    const run = (onlineHelp: DesktopShellState["onlineHelp"]): { opened: string[]; prevented: number } => {
      const opened: string[] = [];
      Object.defineProperty(globalThis, "window", {
        value: { open: (url: string) => opened.push(url) },
        configurable: true,
      });
      const recorded = recordHost();
      renderDesktopShell(recorded.host, { ...shellState(), activeWindow: "project", onlineHelp }, {
        onWindowOpen: () => {},
        onWindowClose: () => {},
        onCommand: () => {},
      });
      const input = { closest: () => null };
      let prevented = 0;
      for (const listener of recorded.keydown) {
        listener({
          key: "F1",
          ctrlKey: true,
          altKey: true,
          target: input,
          preventDefault: () => { prevented += 1; },
        } as unknown as Event);
      }
      return { opened, prevented };
    };
    // Unread pair and default Oracle URL: the active window's official P6 V26 topic opens.
    const fallback = run(undefined);
    assert.equal(fallback.prevented, 1);
    assert.deepEqual(fallback.opened, [
      "https://docs.oracle.com/cd/G48902_01/client_help/en_US/managing_projects_using_the_eps.htm",
    ]);
    const custom = run({ url: "https://help.example/portal/", enabled: true, f1Online: false });
    assert.deepEqual(custom.opened, ["https://help.example/portal/"]);
    const blank = run({ url: "", enabled: false, f1Online: false });
    assert.equal(blank.prevented, 1, "a disabled Online Help chord is still claimed, not typed");
    assert.deepEqual(blank.opened, [], "a blank Admin Preferences URL disables Online Help for all users");
  } finally {
    if (previous) Object.defineProperty(globalThis, "window", previous);
    else Reflect.deleteProperty(globalThis, "window");
  }
});

test("Help p.85: F1 resolves the topic of the active window, with a list fallback", () => {
  const schedule = contextHelpTopic("schedule");
  assert.equal(schedule?.topic.title, "Scheduling Projects");
  assert.match(schedule?.topic.url ?? "", /\/schedulingprojects\.htm$/);

  const issues = contextHelpTopic("issues");
  assert.ok(issues?.topic.url, "issues has a traceability topic");
  assert.notEqual(issues?.topic.url, schedule?.topic.url, "the topic follows the window");

  assert.equal(
    contextHelpTopic("backup"),
    null,
    "CUBI backup has no P6 Professional topic, so F1 falls back to the shortcut list",
  );
});

test("ADM-004b: the Admin Preferences Online Help pair drives the Help menu and F1", () => {
  const base = shellState();
  const onlineItem = (patch: Partial<DesktopShellState>) =>
    getDesktopMenus({ ...base, ...patch })
      .find((menu) => menu.id === "help")
      ?.items.find((entry) => entry.id === "help.online");

  // The pair was never read: the printed defaults hold and the row stays enabled.
  const unread = onlineItem({});
  assert.equal(unread?.command, "help.online");
  assert.equal(unread?.disabledReason, undefined);

  // Blank URL: Help ch.14 printed p.108 disables the option on the Help menu for all users.
  const disabled = onlineItem({ onlineHelp: { url: "", enabled: false, f1Online: false } });
  assert.match(disabled?.disabledReason?.en ?? "", /disabled by the administrator/i);
  assert.match(disabled?.disabledReason?.fa ?? "", /مدیر/);
  const disabledFa = onlineItem({
    locale: "fa",
    onlineHelp: { url: "", enabled: false, f1Online: false },
  });
  assert.match(disabledFa?.disabledReason?.fa ?? "", /نشانی راهنمای آنلاین/);

  // A stored custom URL keeps the row enabled.
  const custom = onlineItem({
    onlineHelp: { url: "https://help.example/portal/", enabled: true, f1Online: false },
  });
  assert.equal(custom?.disabledReason, undefined);

  const sched = { ...base, activeWindow: "schedule" as const };
  // The printed default Oracle URL opens the active window's P6 topic inside that hosted help
  // (Help ch.2: "The topic that displays when you open the Online Help reflects the currently
  // active window"), and without the F1 switch local help is what F1 launches (ch.14 p.108).
  assert.match(onlineHelpTarget(sched) ?? "", /\/schedulingprojects\.htm$/);
  assert.equal(contextHelpDestination(sched), "/documentation/");
  assert.equal(contextHelpDestination({ ...sched, locale: "fa" }), "/fa/documentation/");

  // Always launch Online Help for F1 marked: F1 launches the online target.
  const f1Online = {
    ...sched,
    onlineHelp: { url: ONLINE_HELP_ORACLE_URL, enabled: true, f1Online: true },
  };
  assert.equal(contextHelpDestination(f1Online), onlineHelpTarget(f1Online));

  // A custom stored URL launches exactly as stored, for the row and for F1 alike.
  const customState = {
    ...sched,
    onlineHelp: { url: "https://help.example/portal/", enabled: true, f1Online: true },
  };
  assert.equal(onlineHelpTarget(customState), "https://help.example/portal/");
  assert.equal(contextHelpDestination(customState), "https://help.example/portal/");

  // Blank URL: no online target even if a stale f1Online flag is present; F1 keeps local help.
  const blankState = {
    ...sched,
    onlineHelp: { url: "   ", enabled: false, f1Online: true },
  };
  assert.equal(onlineHelpTarget(blankState), null);
  assert.equal(contextHelpDestination(blankState), "/documentation/");
});

test("Project's window rows open the windows Help's Project menu names", () => {
  const menus = getDesktopMenus({
    ...shellState(),
    openWindows: ["project", "schedule", "wbs", "assignments", "expenses", "documents", "issues", "risks", "thresholds"],
  });
  const project = menus.find((entry) => entry.id === "project");

  // Help p.44 puts Resource Assignments, Expenses, Work Products and Documents,
  // Issues and Risks on the Project menu. CUBI already ships every one of those
  // windows on the Project toolbar rail, so the menu rows had to point at the same
  // canonical windows instead of a second surface, and the letters Help prints
  // belong to them rather than to CUBI's own rows.
  for (const [id, key, letter] of [
    ["project.assignments-window", "assignments", "s"],
    ["project.expenses-window", "expenses", "e"],
    ["project.documents-window", "documents", "d"],
    ["project.issues-window", "issues", "i"],
    ["project.risks-window", "risks", "r"],
  ] as const) {
    const row = project?.items.find((entry) => entry.id === id);
    assert.ok(row, `${id} must be on the Project menu`);
    assert.equal(row?.window, key, `${id} opens the ${key} window`);
    assert.equal(row?.accessKey, letter, `Help: Alt+P, ${letter.toUpperCase()}`);
    assert.equal(row?.disabledReason, undefined, "opening a project window is not a write");
  }

  // CUBI's own Project rows keep their place in the menu and hold none of the
  // letters the five window rows now carry.
  const taken = new Set(["s", "e", "d", "i", "r"]);
  for (const id of ["project.add-wbs", "project.relationships", "project.assign-resources", "project.successors"]) {
    const row = project?.items.find((entry) => entry.id === id);
    assert.ok(row, `${id} stays on the menu`);
    assert.ok(!row?.accessKey || !taken.has(row.accessKey), `${id} must not answer a documented window letter`);
  }
});

test("Cut, Copy, Paste and Delete are real commands with exact preconditions", () => {
  const editFor = (patch: Partial<DesktopShellCapabilities>) =>
    getDesktopMenus(shellState(patch)).find((menu) => menu.id === "edit");
  const full = editFor({});
  for (const [id, command, shortcut] of [
    ["edit.cut", "edit.cut", "Ctrl+X"],
    ["edit.copy", "edit.copy", "Ctrl+C"],
    ["edit.paste", "edit.paste", "Ctrl+V"],
    ["edit.delete", "edit.delete", "Del"],
  ] as const) {
    const item = full?.items.find((entry) => entry.id === id);
    assert.equal(item?.command, command, `${id} must dispatch ${command}`);
    assert.equal(item?.shortcut, shortcut);
    assert.equal(item?.disabledReason, undefined, `${id} is enabled with a selection and a write role`);
  }
  const noSelection = editFor({ hasSelectedActivity: false });
  assert.match(noSelection?.items.find((item) => item.id === "edit.copy")?.disabledReason?.en ?? "", /Select an activity/i);
  assert.match(noSelection?.items.find((item) => item.id === "edit.delete")?.disabledReason?.en ?? "", /Select an activity/i);
  assert.equal(noSelection?.items.find((item) => item.id === "edit.paste")?.disabledReason, undefined, "paste only needs the clipboard");
  const noClipboard = editFor({ hasClipboard: false });
  assert.match(noClipboard?.items.find((item) => item.id === "edit.paste")?.disabledReason?.en ?? "", /Copy or cut an activity first/i);
  const readOnly = editFor({ canWrite: false });
  for (const id of ["edit.cut", "edit.copy", "edit.paste", "edit.delete"]) {
    assert.match(
      readOnly?.items.find((item) => item.id === id)?.disabledReason?.en ?? "",
      /write role/i,
      `${id} must name the missing write role`,
    );
    assert.ok(readOnly?.items.find((item) => item.id === id)?.disabledReason?.fa);
  }
  // The same four commands exist once each on the standard toolbar.
  const toolbar = getDesktopToolbar(shellState());
  for (const command of ["edit.cut", "edit.copy", "edit.paste", "edit.delete"]) {
    assert.equal(toolbar.filter((item) => item.command === command).length, 1, `${command} must appear once`);
  }
  const readOnlyToolbar = getDesktopToolbar(shellState({ canWrite: false }));
  assert.match(readOnlyToolbar.find((item) => item.id === "toolbar.paste")?.disabledReason?.en ?? "", /write role/i);
});

test("Link and Unlink state their real preconditions", () => {
  const editFor = (patch: Partial<DesktopShellCapabilities>) =>
    getDesktopMenus(shellState(patch)).find((menu) => menu.id === "edit");
  const none = editFor({ hasSelectedActivity: false, hasMultiSelection: false });
  assert.match(none?.items.find((item) => item.id === "edit.link")?.disabledReason?.en ?? "", /Select an activity/i);
  assert.match(none?.items.find((item) => item.id === "edit.unlink")?.disabledReason?.en ?? "", /at least two activities/i);
  const single = editFor({ hasMultiSelection: false });
  assert.match(single?.items.find((item) => item.id === "edit.unlink")?.disabledReason?.en ?? "", /at least two activities/i);
  const noRelationships = editFor({ hasRelationships: false });
  assert.match(noRelationships?.items.find((item) => item.id === "edit.unlink")?.disabledReason?.en ?? "", /no persisted relationships/i);
  assert.equal(editFor({})?.items.find((item) => item.id === "edit.unlink")?.disabledReason, undefined);
});

test("Dissolve is enabled by Help's rule and names the half that is missing", () => {
  // Help v26: the command deletes the selected activity and rejoins its links
  // (docs/reference/help/engineering-v26/pages.txt:2920-2926), and it is available only when
  // the row has both halves (pages.txt:11287-11288). The host reads that fact off the
  // relationships it loaded; these rows prove the shell lights the control on exactly that
  // answer and never on a guess.
  const editFor = (patch: Partial<DesktopShellCapabilities>) =>
    getDesktopMenus(shellState(patch)).find((menu) => menu.id === "edit")?.items
      .find((item) => item.id === "edit.dissolve");
  const both = editFor({ dissolveRefusal: null });
  assert.equal(both?.command, "edit.dissolve");
  assert.equal(both?.disabledReason, undefined);
  assert.match(editFor({ dissolveRefusal: "NO_PREDECESSOR" })?.disabledReason?.en ?? "", /no predecessor/i);
  assert.match(editFor({ dissolveRefusal: "NO_SUCCESSOR" })?.disabledReason?.en ?? "", /no successor/i);
  assert.match(editFor({ dissolveRefusal: "NO_ACTIVITY" })?.disabledReason?.en ?? "", /Select an activity/i);
  // No answer from the host is not a green light: the row says the links are not loaded.
  assert.match(editFor({})?.disabledReason?.en ?? "", /has not loaded them/i);
  // A session without the write role stays behind the same gate its Delete sibling uses.
  assert.match(editFor({ canWrite: false, dissolveRefusal: null })?.disabledReason?.en ?? "", /write role/i);
  // The rail states the same rule off the same capability.
  const railFor = (patch: Partial<DesktopShellCapabilities>) =>
    getDesktopToolbar(shellState(patch)).find((item) => item.id === "toolbar.dissolve");
  assert.equal(railFor({ dissolveRefusal: null })?.disabledReason, undefined);
  assert.match(railFor({ dissolveRefusal: "NO_SUCCESSOR" })?.disabledReason?.en ?? "", /no successor/i);
  assert.equal(railFor({ dissolveRefusal: null })?.command, "edit.dissolve");
});

test("the edit and display families own Select All, Link/Unlink and Collapse To once", () => {
  const toolbar = getDesktopToolbar(shellState());
  const byId = new Map(toolbar.map((item) => [item.id, item]));
  assert.equal(byId.get("toolbar.select-all")?.command, "edit.select-all");
  assert.equal(byId.get("toolbar.select-all")?.shortcut, "Ctrl+A");
  assert.equal(byId.get("toolbar.link")?.command, "edit.link");
  assert.equal(byId.get("toolbar.unlink")?.command, "edit.unlink");
  assert.equal(byId.get("toolbar.collapse-to")?.command, "view.collapse-to");
  assert.ok(byId.get("toolbar.fill-down")?.disabledReason);
  assert.ok(byId.get("toolbar.dissolve")?.disabledReason);
  // Help's precondition is the only thing left that greys the toolbar icon: a row holding a link in
  // and a link out dispatches edit.dissolve, which is the same command the Edit menu row carries.
  const dissolving = getDesktopToolbar(shellState({ selectedDissolvable: true }));
  assert.equal(dissolving.find((item) => item.id === "toolbar.dissolve")?.command, "edit.dissolve");
  assert.equal(dissolving.find((item) => item.id === "toolbar.dissolve")?.disabledReason, undefined);
  for (const command of ["edit.select-all", "edit.link", "edit.unlink", "view.collapse-to", "edit.dissolve"]) {
    assert.equal(toolbar.filter((item) => item.command === command).length, 1, `${command} must appear once`);
  }
  const noPair = getDesktopToolbar(shellState({ hasMultiSelection: false }));
  assert.match(noPair.find((item) => item.id === "toolbar.unlink")?.disabledReason?.en ?? "", /at least two activities/i);
  const noRows = getDesktopToolbar(shellState({ hasActivities: false }));
  assert.match(noRows.find((item) => item.id === "toolbar.select-all")?.disabledReason?.en ?? "", /Load activities/i);
});

test("Ctrl+A selects all visible activities through the shortcut catalogue", () => {
  const shortcuts = getDesktopShortcuts();
  const shortcut = shortcuts.find((entry) => entry.id === "shortcut.select-all");
  assert.ok(shortcut);
  assert.equal(shortcut.command, "edit.select-all");
  assert.equal(shortcut.keys, "Ctrl+A");
  assert.equal(matchDesktopShortcut({ key: "a", ctrlKey: true }, shortcuts)?.id, "shortcut.select-all");
  assert.match(
    shortcutUnavailableReason(shortcut, shellState({ hasActivities: false }).capabilities)?.en ?? "",
    /Load activities/i,
  );
  assert.equal(shortcutUnavailableReason(shortcut, shellState().capabilities), null);
});

test("the shortcuts dialog offers rebinding controls and explains the browser-reserved chord", () => {
  const recorded = recordHost();
  renderDesktopShell(
    recorded.host,
    {
      ...shellState(),
      shortcutOverrides: { "shortcut.find": { keys: "Ctrl+Alt+F", chord: { key: "f", ctrlOrMeta: true, alt: true } } },
    },
    { onWindowOpen: () => {}, onWindowClose: () => {}, onCommand: () => {} },
  );
  const html = recorded.html();
  assert.match(html, /data-shortcut-change="shortcut\.new"/);
  assert.match(html, /data-shortcut-reset="shortcut\.find"/, "an overridden row can be reset individually");
  assert.doesNotMatch(html, /data-shortcut-reset="shortcut\.new"/, "a default row has nothing to reset");
  assert.match(html, /data-shortcut-reset-all/);
  assert.match(html, /data-shortcut-capture-status/);
  assert.match(html, /<kbd>Ctrl\+Alt\+F<\/kbd>/, "the override replaces the default keys in the dialog");
  assert.match(html, /<kbd>Ctrl\+R<\/kbd> <span class="cp-shortcut-reason">Unavailable — Ctrl\+R is reserved by the browser/);
});

function shortcutCaptureHost() {
  const keydown: Array<(event: Event) => void> = [];
  const click: Array<(event: Event) => void> = [];
  const status = { textContent: "", hidden: true, dataset: {} as Record<string, string> };
  const rows = [
    {
      dataset: { shortcutId: "shortcut.find" },
      classes: new Set<string>(),
      classList: {
        toggle(this: void, name: string, on: boolean) { on ? rowClasses().add(name) : rowClasses().delete(name); },
        remove(this: void, name: string) { rowClasses().delete(name); },
      },
    },
  ];
  const rowClasses = () => rows[0].classes;
  const button = { focused: false, focus() { this.focused = true; } };
  const dialog = {
    open: true,
    querySelector: (selector: string) => {
      if (selector === "[data-shortcut-capture-status]") return status;
      if (selector === '[data-shortcut-change="shortcut.find"]') return button;
      return null;
    },
    querySelectorAll: (selector: string) => (selector === "[data-shortcut-row]" ? rows : []),
  };
  const host = {
    innerHTML: "",
    addEventListener: (type: string, listener: (event: Event) => void) => {
      if (type === "keydown") keydown.push(listener);
      if (type === "click") click.push(listener);
    },
    querySelector: (selector: string) => (selector.includes('data-desktop-dialog="shortcuts"') ? dialog : null),
    querySelectorAll: () => [],
    contains: () => true,
  };
  return { host: host as unknown as HTMLElement, keydown, click, status, button, rows };
}

test("capturing a shortcut rejects typing chords and conflicts, then reports the accepted binding", () => {
  const fixture = shortcutCaptureHost();
  const changes: unknown[] = [];
  renderDesktopShell(fixture.host, shellState(), {
    onWindowOpen: () => {},
    onWindowClose: () => {},
    onCommand: () => {},
    onShortcutOverridesChange: (next) => { changes.push(next); },
  });
  const change = { closest: (selector: string) => (selector === "[data-shortcut-change]" ? { dataset: { shortcutChange: "shortcut.find" } } : null) };
  fixture.click[0]({ target: change } as unknown as Event);
  assert.equal(fixture.button.focused, true, "the Change button keeps focus so the next key lands in the dialog");
  assert.match(fixture.status.textContent, /Press the new shortcut/);

  const press = (event: Record<string, unknown>) => {
    const raw = { preventDefault: () => {}, stopPropagation: () => {}, target: null, ...event };
    for (const listener of fixture.keydown) listener(raw as unknown as Event);
  };
  press({ key: "q" });
  assert.match(fixture.status.textContent, /not a usable shortcut/);
  assert.deepEqual(changes, [], "an unusable chord never reaches the workspace");

  press({ key: "n", ctrlKey: true });
  assert.match(fixture.status.textContent, /Already used by “New project”/);
  assert.deepEqual(changes, []);

  press({ key: "Escape" });
  assert.equal(fixture.status.hidden, true, "Escape cancels the capture quietly");
  assert.equal(fixture.button.focused, true);

  fixture.click[0]({ target: change } as unknown as Event);
  press({ key: "f", ctrlKey: true, altKey: true });
  assert.deepEqual(changes, [
    { "shortcut.find": { keys: "Ctrl+Alt+F", chord: { key: "f", ctrlOrMeta: true, alt: true } } },
  ]);
});

test("Reset and Reset all hand the workspace an override map with the entry removed", () => {
  const fixture = shortcutCaptureHost();
  const changes: Array<Record<string, unknown>> = [];
  const overrides = {
    "shortcut.find": { keys: "Ctrl+Alt+F", chord: { key: "f", ctrlOrMeta: true, alt: true } },
    "shortcut.new": { keys: "Ctrl+Alt+N", chord: { key: "n", ctrlOrMeta: true, alt: true } },
  };
  renderDesktopShell(fixture.host, { ...shellState(), shortcutOverrides: overrides }, {
    onWindowOpen: () => {},
    onWindowClose: () => {},
    onCommand: () => {},
    onShortcutOverridesChange: (next) => { changes.push(next); },
  });
  const reset = { closest: (selector: string) => (selector === "[data-shortcut-reset]" ? { dataset: { shortcutReset: "shortcut.find" } } : null) };
  fixture.click[0]({ target: reset } as unknown as Event);
  assert.deepEqual(changes.at(-1), { "shortcut.new": overrides["shortcut.new"] });

  const resetAll = { closest: (selector: string) => (selector === "[data-shortcut-reset-all]" ? resetAll : null) };
  fixture.click[0]({ target: resetAll } as unknown as Event);
  assert.deepEqual(changes.at(-1), {});
});

test("a re-render cancels an in-flight capture so a refresh cannot rebind silently", () => {
  const fixture = shortcutCaptureHost();
  const changes: unknown[] = [];
  const handlers = {
    onWindowOpen: () => {},
    onWindowClose: () => {},
    onCommand: () => {},
    onShortcutOverridesChange: (next: unknown) => { changes.push(next); },
  };
  renderDesktopShell(fixture.host, shellState(), handlers);
  const change = { closest: (selector: string) => (selector === "[data-shortcut-change]" ? { dataset: { shortcutChange: "shortcut.find" } } : null) };
  fixture.click[0]({ target: change } as unknown as Event);
  renderDesktopShell(fixture.host, shellState(), handlers);
  for (const listener of fixture.keydown) {
    listener({ key: "f", ctrlKey: true, altKey: true, preventDefault: () => {}, stopPropagation: () => {}, target: null } as unknown as Event);
  }
  assert.deepEqual(changes, []);
});

test("each mapped shortcut also links to its official P6 Help topic", () => {
  const recorded = recordHost();
  renderDesktopShell(recorded.host, shellState(), {
    onWindowOpen: () => {},
    onWindowClose: () => {},
    onCommand: () => {},
  });
  const html = recorded.html();
  assert.match(html, /class="cp-shortcut-help" href="https:\/\/docs\.oracle\.com\/cd\/G48902_01\/client_help\/en_US\/managing_projects_using_the_eps\.htm"/);
  assert.match(html, /aria-label="Help: Managing projects using the EPS"/);
  assert.match(html, /target="_blank" rel="noopener noreferrer"/);
  // An unmapped CUBI-only command stays without a link instead of citing a guess. Help's Find row
  // searches the active window (pages.txt:3011-3015), so the catalogue names the window, not activities.
  assert.match(html, /data-shortcut-id="shortcut\.find"><td>Find in the active window<\/td><td><kbd>Ctrl\+F<\/kbd><\/td><td class="cp-shortcut-actions">[^<]*<button[^>]*>Change<\/button><\/td><td class="cp-shortcut-help-cell"><\/td>/);
});

test("Tools > Check Schedule runs Help's dialog and is enabled on the Activities window", () => {
  const tools = getDesktopMenus(shellState()).find((menu) => menu.id === "tools")!;
  const row = tools.items.find((item) => item.id === "tools.check-schedule");
  assert.ok(row, "the Tools menu lost its Check Schedule row");
  assert.equal(row.command, "dialog.check-schedule");
  assert.equal(row.disabledReason, undefined, "activities are loaded, so Help's row is enabled");
  assert.equal(row.accessKey, "h");

  const disabled = getDesktopMenus(shellState({ hasActivities: false })).find((menu) => menu.id === "tools")!;
  const disabledRow = disabled.items.find((item) => item.id === "tools.check-schedule")!;
  assert.match(disabledRow.disabledReason?.en ?? "", /Activities window/);
});

test("the rendered shell carries the Check Schedule sheet and the stored Page Setup", () => {
  const host = {
    innerHTML: "",
    addEventListener: () => {},
    querySelectorAll: () => [],
    querySelector: () => null,
    contains: () => true,
  };
  renderDesktopShell(
    host as unknown as HTMLElement,
    {
      ...shellState({ hasActivities: true }),
      pageSetup: {
        size: "Legal",
        orientation: "portrait",
        margins: { top: 20, right: 15, bottom: 20, left: 15 },
        scaling: { mode: "fit-pages", wide: 2, tall: 1 },
      },
    },
    { onWindowOpen: () => {}, onWindowClose: () => {}, onCommand: () => {} },
  );
  assert.match(host.innerHTML, /data-desktop-dialog="check-schedule"/);
  assert.match(host.innerHTML, /name="checkEnabledOPEN_START"/);
  assert.match(host.innerHTML, /name="scheduleCheckAction" value="run"/);
  // The Page Setup dialog is prefilled from the stored contract, not the shipped default.
  assert.match(host.innerHTML, /name="pageSetupSize"[\s\S]*?<option value="Legal" selected>/);
  assert.match(host.innerHTML, /name="pageSetupMarginTop" min="0" max="60" step="1" value="20"/);
  // Scaling is prefilled the same way: the stored mode is the checked radio and its own number
  // is in the box, so reopening the dialog cannot silently move the user back to 100%.
  assert.match(host.innerHTML, /<div class="cp-dialog-scaling" data-page-setup-scaling="fit-pages">\s*<label class="cp-dialog-check"><input type="radio" name="pageSetupScalingMode" value="fit-pages" data-page-setup-scaling-mode checked>/);
  assert.match(host.innerHTML, /name="pageSetupFitWide" min="1" max="20" step="1" value="2"/);
  assert.match(host.innerHTML, /name="pageSetupFitTall" min="1" max="20" step="1" value="1"/);
  // The modes that are not selected are disabled, so their stale numbers cannot be submitted.
  assert.match(host.innerHTML, /name="pageSetupScalingPercent" min="10" max="400" step="1" value="100" disabled/);
  assert.match(host.innerHTML, /data-page-setup-scaling="percent" aria-disabled="true"/);
  assert.match(host.innerHTML, /<output data-page-setup-contract>Legal portrait · 20\/15\/20\/15 mm · fit 2x1<\/output>/);
});

/**
 * CB-15 - Tools > Reports flyout and Report Wizard (Help p.16 "Using Hot Keys":
 * Alt-T, P then P/G/B, Alt-T, W). The flyout shape is what CB-07 was blocked on,
 * so the rows are asserted against Help letter by letter.
 */
test("Tools > Reports is Help's flyout and Report Wizard runs the dialog", () => {
  const menus = getDesktopMenus(shellState({ hasActivities: true }));
  const tools = menus.find((menu) => menu.id === "tools");
  const byId = new Map((tools?.items ?? []).map((item) => [item.id, item]));

  const reports = byId.get("tools.reports");
  assert.equal(reports?.accessKey, "p", "Help: Alt-T, P");
  assert.equal(reports?.window, undefined, "the flyout row itself is not a window link");
  assert.deepEqual(
    reports?.submenu?.map((entry) => [entry.accessKey, entry.id, entry.command ?? entry.window ?? "disabled"]),
    [
      ["p", "tools.reports.window", "reports"], // Alt-T, P, P
      ["g", "tools.reports.groups", "dialog.report-groups"], // Alt-T, P, G
      ["b", "tools.reports.batch", "dialog.report-batches"], // Alt-T, P, B
    ],
  );
  // The two organising rows are live commands over the stored group/batch
  // contracts, not reasons: the report API serves /reports/groups and
  // /reports/batches, so the dialog rows write and read those.
  const groups = reports?.submenu?.find((entry) => entry.id === "tools.reports.groups");
  assert.equal(groups?.command, "dialog.report-groups");
  assert.equal(groups?.disabledReason, undefined, "the group outline has a stored contract now");
  const batch = reports?.submenu?.find((entry) => entry.id === "tools.reports.batch");
  assert.equal(batch?.command, "dialog.report-batches");
  assert.equal(batch?.disabledReason, undefined, "the batch registry has a stored contract now");

  const wizard = byId.get("tools.generate-report");
  assert.equal(wizard?.command, "dialog.report-wizard", "Help: Alt-T, W runs the wizard");
  assert.equal(wizard?.disabledReason, undefined, "the wizard is a live command, not a reason");
  assert.equal(wizard?.accessKey, "w", "Help: Alt-T, W");

  // CB-27 replaced the coarse announcement for the two layout rows with what
  // Help actually documents: Alt-T, ?, A opens "Select Activity Layouts to
  // Publish" and ?, T opens "Select Tracking Layouts to Publish", each writing
  // the picked layouts to a file (witnessed in
  // docs/workspace/evidence/line5-publish-layouts-v26-2026-12-11/summary.md).
  // PUB-001 replaced the announcement with the Project Web Site Publisher
  // window over p6-project-website.v1 (Help Ch.10, printed pp.1-5 of 5): the
  // row runs the tools.publish.site command, the same one the Publish rail
  // button publish.web runs.
  // Publish's own letter is the shell's fallback "b", not Help's printed "p"
  // (p belongs to Tools > Reports); that is pinned in
  // workspace-desktop-hotkeys.test.ts, not here.
  const publish = byId.get("tools.publish");
  assert.equal(publish?.disabledReason, undefined, "the Publish flyout itself is reachable");
  assert.deepEqual(
    publish?.submenu?.map((entry) => [entry.accessKey, entry.id, entry.command ?? "disabled"]),
    [
      ["p", "tools.publish.site", "tools.publish.site"],
      ["a", "tools.publish.activity-layouts", "dialog.publish-activity-layouts"],
      ["t", "tools.publish.tracking-layouts", "dialog.publish-tracking-layouts"],
    ],
  );
  assert.ok(
    (publish?.submenu ?? []).every((entry) => !entry.disabledReason),
    "publish rows run a dialog instead of staying dead",
  );
});

test("the rendered shell carries the Report Wizard dialog and routes its command", () => {
  const host = {
    innerHTML: "",
    addEventListener: () => {},
    querySelectorAll: () => [],
    querySelector: () => null,
    contains: () => true,
  };
  renderDesktopShell(
    host as unknown as HTMLElement,
    shellState({ hasActivities: true }),
    { onWindowOpen: () => {}, onWindowClose: () => {}, onCommand: () => {} },
  );
  assert.match(host.innerHTML, /data-desktop-dialog="report-wizard"/);
  assert.match(host.innerHTML, /data-report-wizard-panel="subject"/);
  assert.match(host.innerHTML, /name="reportWizardAction" value="finish"/);
  // Without a loaded catalogue the wizard cannot offer a subject, so Finish and
  // Run render disabled instead of pretending to work.
  assert.match(host.innerHTML, /data-report-wizard-finish disabled/);
  assert.match(host.innerHTML, /data-report-wizard-run-submit disabled/);
  // The Tools row carries the wizard command, so menu, rail and hot key agree.
  assert.match(host.innerHTML, /data-desktop-command="dialog\.report-wizard"/);
});

/**
 * The organization dialogs render on every shell, even before the host has
 * loaded anything: empty outline with the Add editor, empty batch list with
 * the member editor, and the Publish announcement that states the EPPM target
 * is absent instead of rendering a form that would pretend to publish.
 */
test("the rendered shell carries the report group, batch and publish dialogs", () => {
  const host = {
    innerHTML: "",
    addEventListener: () => {},
    querySelectorAll: () => [],
    querySelector: () => null,
    contains: () => true,
  };
  renderDesktopShell(
    host as unknown as HTMLElement,
    shellState({ hasActivities: true }),
    { onWindowOpen: () => {}, onWindowClose: () => {}, onCommand: () => {} },
  );
  assert.match(host.innerHTML, /data-desktop-dialog="report-groups"/);
  assert.match(host.innerHTML, /data-report-group-empty/);
  assert.match(host.innerHTML, /name="reportGroupIdDraft"/);
  assert.match(host.innerHTML, /name="reportGroupsAction" value="create"/);
  assert.match(host.innerHTML, /data-desktop-dialog="report-batches"/);
  assert.match(host.innerHTML, /data-report-batch-empty/);
  assert.match(host.innerHTML, /name="reportBatchesAction" value="create"/);
  assert.match(host.innerHTML, /data-desktop-dialog="publish-announcement"/);
  assert.match(host.innerHTML, /data-publish-missing/);
  // The group editor's Add is disabled before an id and name exist, and the
  // batch Add is disabled before members are assigned - no invented rows.
  assert.match(host.innerHTML, /value="create" disabled/);
});

/**
 * CB-15 boundary: the Report Wizard reads its catalogue when the host is told the
 * dialog opened, and the host re-shows the dialog after every action to keep the
 * rendered draft on screen. If that re-show reported another open, the host would
 * reload, reopen, reload again and the page would stop responding.
 */
test("re-showing the wizard dialog puts it on screen without reporting another open", () => {
  const opens: string[] = [];
  let shown = 0;
  const dialog = {
    showModal: () => { shown += 1; },
    setAttribute: () => { shown += 1; },
  };
  const host = {
    innerHTML: "",
    addEventListener: () => {},
    querySelectorAll: () => [],
    querySelector: (selector: string) => (selector === '[data-desktop-dialog="report-wizard"]' ? dialog : null),
    contains: () => true,
  };
  renderDesktopShell(
    host as unknown as HTMLElement,
    shellState({ hasActivities: true }),
    {
      onWindowOpen: () => {},
      onWindowClose: () => {},
      onCommand: () => {},
      onDialogOpen: (name) => { opens.push(name); },
    },
  );
  openDesktopDialog(host as unknown as HTMLElement, "report-wizard");
  assert.deepEqual(opens, ["report-wizard"], "the open the user triggered must reach the host once");
  openDesktopDialog(host as unknown as HTMLElement, "report-wizard", { notify: false });
  assert.deepEqual(opens, ["report-wizard"], "a re-show must not report a second open");
  assert.equal(shown, 2, "both calls still show the dialog");
});

test("an open whose handler re-renders shows the dialog that render produced", () => {
  const shown: string[] = [];
  let current: { showModal: () => void } = { showModal: () => { shown.push("before"); } };
  const host = {
    innerHTML: "",
    addEventListener: () => {},
    querySelectorAll: () => [],
    querySelector: (selector: string) => (selector === '[data-desktop-dialog="report-wizard"]' ? (current as unknown as HTMLDialogElement) : null),
    contains: () => true,
  };
  renderDesktopShell(
    host as unknown as HTMLElement,
    shellState({ hasActivities: true }),
    {
      onWindowOpen: () => {},
      onWindowClose: () => {},
      onCommand: () => {},
      // Standing in for the host's catalogue refresh: renderAppPreservingDrafts
      // replaces the shell markup, which detaches the dialog this open started from.
      onDialogOpen: () => {
        current = { showModal: () => { shown.push("after"); } };
      },
    },
  );
  openDesktopDialog(host as unknown as HTMLElement, "report-wizard");
  assert.deepEqual(shown, ["after"], "showing a dialog the render threw away throws InvalidStateError in the browser");
});

// ---------------------------------------------------------------- TOOLS-003 dictionary rows
//
// Help v26 Ch.11 (matrix row 113) puts the administrator's applications on the Tools menu, and its two
// display rules — VisibleInMenu hides a row (23092-23093) and a token that needs an open project is disabled
// when none is (23048-23049, 23089-23091) — arrive as the served row's enabled pair. The shell renders that
// pair in the served order; it neither counts open projects nor hides a row on its own.

const DICTIONARY_ROWS: ExternalApplicationMenuRow[] = [
  {
    entryName: "status-report",
    scope: "global",
    projectId: "",
    label: "Status Report",
    sortOrder: 10,
    revision: 2,
    apiApplication: false,
    enabled: true,
    disabledReason: "",
  },
  {
    entryName: "site-tool",
    scope: "project",
    projectId: "p1",
    label: "Site Tool",
    sortOrder: 20,
    revision: 1,
    apiApplication: false,
    enabled: false,
    disabledReason: NO_OPEN_PROJECT_REASON,
  },
  {
    entryName: "odd-tool",
    scope: "global",
    projectId: "",
    label: "Odd Tool",
    sortOrder: 30,
    revision: 4,
    apiApplication: true,
    enabled: false,
    disabledReason: "EXTERNAL_APPLICATION_A_FUTURE_REASON",
  },
];

test("the Tools menu lists the dictionary in the served order under the shipped rows", () => {
  const tools = getDesktopMenus({ ...shellState(), externalApplications: DICTIONARY_ROWS })
    .find((entry) => entry.id === "tools");
  const ids = tools?.items.map((entry) => entry.id) ?? [];
  assert.deepEqual(
    ids.filter((id) => id.startsWith("tools.application.")),
    [
      "tools.application.global.status-report",
      "tools.application.project.site-tool",
      "tools.application.global.odd-tool",
    ],
    "the order and the scope prefix are the server's, not a local sort",
  );
  assert.ok(
    ids.indexOf("tools.issue-navigation") < ids.indexOf("tools.application.global.status-report"),
    "dictionary rows come after the Tools rows CUBI already ships",
  );
  assert.equal(ids[ids.indexOf("tools.application.global.status-report") - 1], "tools.sep-applications");
  const item = (id: string): DesktopMenuItem | undefined => tools?.items.find((entry) => entry.id === id);
  assert.equal(item("tools.application.global.status-report")?.command, undefined);
  assert.equal(item("tools.application.global.status-report")?.window, undefined);
  assert.deepEqual(item("tools.application.global.status-report")?.externalApplication, {
    entryName: "status-report",
    scope: "global",
  });
  assert.equal(item("tools.application.global.status-report")?.label.en, "Status Report");
  assert.equal(item("tools.application.global.status-report")?.disabledReason, undefined);
  assert.equal(item("tools.application.project.site-tool")?.disabledReason?.en, "No project is open");
  assert.equal(item("tools.application.project.site-tool")?.disabledReason?.fa, "هیچ پروژه‌ای باز نیست");
  // A reason this shell has never seen shows its own code rather than a borrowed sentence.
  assert.equal(item("tools.application.global.odd-tool")?.disabledReason?.en, "EXTERNAL_APPLICATION_A_FUTURE_REASON");

  // With no dictionary read there is no block and no orphan separator.
  const bare = getDesktopMenus(shellState()).find((entry) => entry.id === "tools");
  assert.ok(!bare?.items.some((entry) => entry.id.startsWith("tools.application.")));
  assert.ok(!bare?.items.some((entry) => entry.id === "tools.sep-applications"));
});

test("pressing a dictionary row hands the host the entry identity and nothing else", () => {
  const render = (locale: string): { host: { innerHTML: string }; click: ((event: Event) => void) | undefined } => {
    const listeners = new Map<string, (event: Event) => void>();
    const host = {
      innerHTML: "",
      addEventListener: (type: string, listener: (event: Event) => void) => listeners.set(type, listener),
      querySelectorAll: () => [],
      querySelector: () => null,
      contains: () => true,
    };
    renderDesktopShell(
      host as unknown as HTMLElement,
      { ...shellState({}, locale), externalApplications: DICTIONARY_ROWS },
      { onWindowOpen: () => {}, onWindowClose: () => {}, onCommand: () => {}, onExternalApplicationLaunch: () => {} },
    );
    return { host, click: listeners.get("click") };
  };
  const english = render("en");
  assert.match(
    english.host.innerHTML,
    /data-desktop-application="status-report" data-desktop-application-scope="global"/,
  );
  assert.match(
    english.host.innerHTML,
    /data-desktop-application="site-tool" data-desktop-application-scope="project"[^>]*disabled/,
    "Help's disable rule renders as a disabled row, not a live one",
  );
  assert.match(english.host.innerHTML, /No project is open/);
  const persian = render("fa-IR");
  assert.match(persian.host.innerHTML, /هیچ پروژه‌ای باز نیست/);

  const launched: string[] = [];
  const listeners = new Map<string, (event: Event) => void>();
  const host = {
    innerHTML: "",
    addEventListener: (type: string, listener: (event: Event) => void) => listeners.set(type, listener),
    querySelectorAll: () => [],
    querySelector: () => null,
    contains: () => true,
  };
  renderDesktopShell(
    host as unknown as HTMLElement,
    { ...shellState(), externalApplications: DICTIONARY_ROWS },
    {
      onWindowOpen: () => {},
      onWindowClose: () => {},
      onCommand: () => {},
      onExternalApplicationLaunch: (row) => launched.push(`${row.scope}:${row.entryName}`),
    },
  );
  const fire = (entryName: string, scope: string, disabled: boolean): void => {
    const target = {
      dataset: { desktopApplication: entryName, desktopApplicationScope: scope },
      hasAttribute: (name: string) => disabled && name === "disabled",
      closest: (selector: string) => (selector === "[data-desktop-application]" ? target : null),
    };
    listeners.get("click")?.({ target, stopPropagation: () => {} } as unknown as Event);
  };
  fire("status-report", "global", false);
  assert.deepEqual(launched, ["global:status-report"], "the press carries only the dictionary identity");
  fire("site-tool", "project", true);
  assert.deepEqual(launched, ["global:status-report"], "a row the server disabled is not launchable");
});

/**
 * TOOLS-003: a background render must not close a menu the person is looking at.
 *
 * The shell writes its whole chrome — menubar included — on every render, and the markup it writes ships
 * closed. The Chromium walk met that as a Tools menu that opened and vanished while the dictionary
 * refetch after a DELETE resolved. This host keeps just enough structure to see the effect: assigning
 * innerHTML rebuilds the trigger and popup in their shipped closed state, exactly as the real DOM does, so
 * a pass here means the render reopened the menu rather than that the old node survived.
 */
type CarryTrigger = {
  dataset: { desktopMenu: string };
  attrs: Map<string, string>;
  setAttribute: (name: string, value: string) => void;
  getAttribute: (name: string) => string | null;
  focus: () => void;
  querySelector: (selector: string) => null;
};

function menuCarryHost() {
  const freshTrigger = (): CarryTrigger => {
    const attrs = new Map([["aria-expanded", "false"]]);
    return {
      dataset: { desktopMenu: "tools" },
      attrs,
      setAttribute: (name: string, value: string) => { attrs.set(name, value); },
      getAttribute: (name: string) => attrs.get(name) ?? null,
      focus: () => {},
      querySelector: () => null,
    };
  };
  const state = { trigger: freshTrigger(), popup: { hidden: true, querySelector: () => null } };
  let rebuilt = 0;
  const host = {
    set innerHTML(_value: string) {
      rebuilt += 1;
      state.trigger = freshTrigger();
      state.popup = { hidden: true, querySelector: () => null };
    },
    get innerHTML() { return ""; },
    addEventListener: () => {},
    querySelector: (selector: string) => {
      if (selector.includes('[data-desktop-menu][aria-expanded="true"]')) {
        return state.trigger.getAttribute("aria-expanded") === "true" ? state.trigger : null;
      }
      if (selector.startsWith('[data-desktop-menu="')) return state.trigger;
      if (selector.startsWith('[data-desktop-popup="')) return state.popup;
      return null;
    },
    querySelectorAll: (selector: string) => (selector === "[data-desktop-menu]" ? [state.trigger] : []),
    contains: () => true,
  };
  const handlers = { onWindowOpen: () => {}, onWindowClose: () => {}, onCommand: () => {} };
  return {
    host: host as unknown as HTMLElement,
    handlers,
    renders: () => rebuilt,
    open: () => { state.trigger.setAttribute("aria-expanded", "true"); state.popup.hidden = false; },
    expanded: () => state.trigger.getAttribute("aria-expanded"),
    popupHidden: () => state.popup.hidden,
  };
}

test("a render nobody caused keeps the open Tools menu open", () => {
  const fixture = menuCarryHost();
  renderDesktopShell(fixture.host, { ...shellState(), externalApplications: DICTIONARY_ROWS }, fixture.handlers);
  fixture.open();
  const beforeRender = fixture.expanded();
  assert.equal(beforeRender, "true", "the fixture starts from an open menu");
  renderDesktopShell(fixture.host, { ...shellState(), externalApplications: DICTIONARY_ROWS }, fixture.handlers);
  assert.ok(fixture.renders() >= 2, "the second render really rebuilt the chrome");
  assert.equal(fixture.expanded(), "true", "the rebuilt trigger is expanded again");
  assert.equal(fixture.popupHidden(), false, "the rebuilt popup is on screen");
});

test("a render with no menu open does not invent one", () => {
  const fixture = menuCarryHost();
  renderDesktopShell(fixture.host, { ...shellState(), externalApplications: DICTIONARY_ROWS }, fixture.handlers);
  assert.equal(fixture.expanded(), "false", "the shipped markup is closed");
  renderDesktopShell(fixture.host, { ...shellState(), externalApplications: DICTIONARY_ROWS }, fixture.handlers);
  assert.equal(fixture.expanded(), "false", "a carry with nothing to carry stays closed");
  assert.equal(fixture.popupHidden(), true, "the popup is not shown by the carry");
});

/**
 * WS-010: the theme registry and the View menu are one seam.
 *
 * `workspace-theme.ts` owns the six CUBI skins, `styles.css` owns their token blocks, and this
 * catalogue is the only surface a user has to switch between them. A row lost here is a skin the
 * contrast tests still measure but nobody can reach, and two rows checked at once would make the
 * `aria-checked` state main.ts paints in `setTheme` disagree with what the menu shows.
 */
const themeState = (theme?: WorkspaceTheme): DesktopShellState =>
  ({ ...shellState({}, "en", DEFAULT_PRESENTATION_FOR_TEST), theme });

const themeRows = (theme?: WorkspaceTheme): DesktopMenuItem[] =>
  getDesktopMenus(themeState(theme)).find((menu) => menu.id === "view")!
    .items.filter((item) => item.id.startsWith("view.theme-"));

test("the View menu offers exactly the registry's six skins and checks exactly one", () => {
  assert.deepEqual(themeRows("modern").map((item) => item.id),
    WORKSPACE_THEME_IDS.map((skin) => `view.theme-${skin}`),
    "the picker must offer the registry's skins in registry order, no more and no fewer");
  for (const skin of WORKSPACE_THEME_IDS) {
    const rows = themeRows(skin);
    assert.deepEqual(rows.map((item) => item.command), rows.map((item) => item.id),
      `${skin}: a theme row must fire its own command, not another skin's`);
    assert.deepEqual(rows.filter((item) => item.checked).map((item) => item.id), [`view.theme-${skin}`],
      `${skin}: exactly one theme row may read as the active skin`);
    for (const row of rows) {
      assert.ok(row.label.en.trim().length > 0 && row.label.fa.trim().length > 0,
        `${row.id} needs both a printed English and a Persian name`);
      assert.equal(row.accessKey, undefined,
        "Help's Using Hot Keys letters no theme row, so the alphabet stays with the documented commands");
      assert.equal(row.disabledReason, undefined,
        `${row.id} switches to a palette that ships and is measured, so it cannot be offered dead`);
    }
  }
  // An unbooted preference is the default skin, not an empty radio group.
  assert.deepEqual(themeRows(undefined).filter((item) => item.checked).map((item) => item.id),
    ["view.theme-classic"], "a state that never set a theme must read as CUBI Classic");
});

test("the rendered View popup marks the active skin and leaves the other five unmarked", () => {
  for (const skin of WORKSPACE_THEME_IDS) {
    const host = {
      innerHTML: "",
      addEventListener: () => {},
      querySelectorAll: () => [],
      querySelector: () => null,
      contains: () => true,
    };
    renderDesktopShell(host as unknown as HTMLElement, themeState(skin), {
      onWindowOpen: () => {},
      onWindowClose: () => {},
      onCommand: () => {},
    });
    const tags = [...host.innerHTML.matchAll(/<button[^>]*data-desktop-item="view\.theme-[a-z]+"[^>]*>/g)]
      .map((match) => match[0]);
    assert.equal(tags.length, WORKSPACE_THEME_IDS.length,
      `${skin}: all six theme rows must be in the rendered popup for a click to land on`);
    const marked = tags.filter((tag) => tag.includes('aria-checked="true"'));
    assert.equal(marked.length, 1, `${skin}: exactly one rendered row may carry aria-checked`);
    assert.ok(marked[0].includes(`data-desktop-item="view.theme-${skin}"`),
      `${skin}: the marked row must be the active skin, got ${marked[0].slice(0, 120)}`);
    // main.ts's setTheme loop and the stylesheet both key off this class.
    assert.ok(marked[0].includes(" is-checked"), `${skin}: the active row must also carry the class`);
  }
});

/* ------------------------------------------------- WS-011: View, Tab Groups and the strip */

const TAB_GROUP_WINDOWS: WorkspaceMenuKey[] = ["schedule", "wbs", "project"];

function shellTabGroups(): TabGroupArrangement {
  const result = tileHorizontally(
    createTabGroupArrangement(TAB_GROUP_WINDOWS, "schedule"),
    "schedule",
    TAB_GROUP_WINDOWS,
  );
  assert.ok(result.ok, "the fixture must tile");
  return result.arrangement;
}

function viewRows(state: DesktopShellState): readonly DesktopMenuItem[] {
  const view = getDesktopMenus(state).find((menu) => menu.id === "view")!;
  const group = view.items.find((item) => item.id === "view.tab-groups")!;
  return group.submenu ?? [];
}

test("View, Tab Groups carries the three rows, their commands and the shortcuts Help prints", () => {
  const rows = viewRows(shellState({ hasMultipleWindows: true }));
  assert.deepEqual(
    rows.map((row) => [row.id, row.command]),
    [
      ["view.tab-groups.horizontal", "view.tab-group-horizontal"],
      ["view.tab-groups.vertical", "view.tab-group-vertical"],
      ["view.tab-groups.merge", "view.tab-group-merge"],
    ],
  );
  // Nothing tiled yet: merge has no tiling to undo, while the two commands that create one can run (:1738, :1753).
  assert.match(rows[2].disabledReason?.en ?? "", /not tiled/i);
  assert.equal(rows[0].disabledReason, undefined);
  assert.equal(rows[1].disabledReason, undefined);

  const tiled = viewRows({ ...shellState({ hasMultipleWindows: true }), tabGroups: shellTabGroups() });
  assert.equal(tiled[0].disabledReason, undefined, "a second tiling stacks onto the first (:1744-1745)");
  assert.equal(tiled[2].disabledReason, undefined, "Merge all Tab Groups is available while the area is tiled (:1762-1763)");
});

test("the tiling rows wait for a second window, which is the condition the shell already reports", () => {
  const rows = viewRows(shellState({ hasMultipleWindows: false }));
  assert.match(rows[0].disabledReason?.en ?? "", /another window/i);
  assert.match(rows[1].disabledReason?.en ?? "", /another window/i);
  assert.equal(rows[0].disabledReason?.fa, "پیش از کاشی‌کردن گروه زبانه، پنجرهٔ دیگری را باز کنید");
});

test("a tiled workspace hands its window strip to the tab groups instead of painting two", () => {
  const host = {
    innerHTML: "",
    addEventListener: () => {},
    querySelectorAll: () => [],
    querySelector: () => null,
    contains: () => true,
  };
  renderDesktopShell(host as unknown as HTMLElement, shellState({ hasMultipleWindows: true }), {
    onWindowOpen: () => {},
    onWindowClose: () => {},
    onCommand: () => {},
  });
  assert.equal((host.innerHTML.match(/class="cp-window-tabs"/g) ?? []).length, 1, "untiled: the strip is the only one");

  const tiledHost = { ...host, innerHTML: "" };
  renderDesktopShell(tiledHost as unknown as HTMLElement, {
    ...shellState({ hasMultipleWindows: true }),
    tabGroups: shellTabGroups(),
  }, {
    onWindowOpen: () => {},
    onWindowClose: () => {},
    onCommand: () => {},
  });
  // Each group paints its own tabs (or its title bar) around the content host, so a second strip would
  // contradict :1723-1724 rather than add to them.
  assert.doesNotMatch(tiledHost.innerHTML, /class="cp-window-tabs"/);
  assert.doesNotMatch(tiledHost.innerHTML, /data-window-tab=/);
});
// CB-61: Help p.49 puts the lock on the View menu - "To lock all toolbars in their current positions,
// choose View, Lock All Toolbars. A checkmark next to Lock All Toolbars indicates that all toolbars are
// currently locked" (pages.txt:2436-2437) - and makes the same row the unlock (pages.txt:2452). CUBI
// carried the flag only in the rail customization menu, so the path Help prints did not exist.
test("the View menu carries Help's checkmarked Lock All Toolbars row", () => {
  const viewRows = (locked: boolean) => getDesktopMenus({ ...shellState(), toolbarsLocked: locked })
    .find((menu) => menu.id === "view")!;
  const row = (locked: boolean) => viewRows(locked).items.find((item) => item.id === "view.lock-all-toolbars");

  const open = row(false);
  assert.ok(open, "View exposes the lock row Help p.49 names");
  assert.equal(open!.command, "view.lock-all-toolbars", "the row runs a command rather than opening a window");
  assert.equal(open!.checked, false, "unlocked toolbars show no checkmark");
  assert.equal(open!.label.en, "Lock All Toolbars", "the label Help prints, not a CUBI paraphrase");
  assert.equal(open!.label.fa, "قفل همه نوارهای ابزار");

  const held = row(true);
  assert.equal(held!.checked, true, "the checkmark reports the persisted flag, as Help says it indicates it");
  assert.equal(held!.label.en, "Lock All Toolbars", "one label plus a checkmark, not the rail menu's label swap");

  // Placement: with the rows that govern the toolbar area, after the family toggles, before the themes.
  const ids = viewRows(true).items.map((item) => item.id);
  assert.ok(
    ids.indexOf("view.toolbar-tools") < ids.indexOf("view.lock-all-toolbars"),
    "the lock follows the toolbar family toggles it freezes",
  );
  assert.ok(
    ids.indexOf("view.lock-all-toolbars") < ids.indexOf("view.theme-classic"),
    "and precedes the theme block",
  );
});

test("the shell registers the Welcome dialog over the lists the host read", () => {
  const host = {
    innerHTML: "",
    addEventListener: () => {},
    querySelectorAll: () => [],
    querySelector: () => null,
    contains: () => true,
  };
  const state: DesktopShellState = {
    ...shellState(),
    welcomeProjects: [{ id: "p-9", name: "Metro Depot" }],
    recentProjects: [{ id: "p-8", name: "Airport Line" }],
  };
  renderDesktopShell(host as unknown as HTMLElement, state, {
    onWindowOpen: () => {},
    onWindowClose: () => {},
    onCommand: () => {},
    onWelcome: () => {},
  });
  assert.match(host.innerHTML, /data-desktop-dialog="welcome"/);
  // Both lists reach the dialog through the state the host owns; the shell renders them and the
  // host's handler is what acts, so neither a portfolio write nor a project switch is faked here.
  assert.match(host.innerHTML, /<option value="p-9">Metro Depot<\/option>/);
  assert.match(host.innerHTML, /Open Last opens Airport Line/);
  assert.match(host.innerHTML, /data-welcome-portfolio>The session&#39;s portfolio has not been read yet/);

  const bare = { ...host, innerHTML: "" };
  renderDesktopShell(bare as unknown as HTMLElement, shellState(), {
    onWindowOpen: () => {},
    onWindowClose: () => {},
    onCommand: () => {},
  });
  assert.match(bare.innerHTML, /data-desktop-dialog="welcome"/);
  assert.match(bare.innerHTML, /data-welcome-no-projects/, "an unread register lists nothing rather than guessing");
  assert.match(bare.innerHTML, /data-welcome-last[^>]*disabled/);
});
// CB-69 - View > Progress Spotlight. Help's Hot Keys table prints the chord (engineering pages.txt:2104),
// the View-menu table prints the row and its "None" shortcut column (:5751-5765), and Ch.6 says what the
// checkmark buys: the module "highlights the activities that fall between the last data date and the new
// data date in the Gantt Chart" (:3159-3162, :15039-15042). The shell owns the row and its refusals; the
// paint and the drag are workspace-view.ts, and the state is workspace-model.ts.
const SPOTLIGHT_BAND = { from: "2026-05-10", to: "2026-06-10", increments: 1 };

function spotlightRow(state: DesktopShellState) {
  const view = getDesktopMenus(state).find((menu) => menu.id === "view")!;
  return flattenMenuItems(view.items);
}

// View > Windows is a flyout whose rows answer to Alt-V, W, <letter>; only the View menu's own
// rows are reached by the Alt-V, <letter> chord Help prints, so the collision census reads them.
function spotlightViewRows(state: DesktopShellState) {
  const view = getDesktopMenus(state).find((menu) => menu.id === "view")!;
  return view.items;
}

test("CB-69 View owns a Progress Spotlight row in Help's own place in the menu", () => {
  const items = spotlightRow({ ...shellState(), spotlightBand: SPOTLIGHT_BAND });
  const at = items.findIndex((item) => item.id === "view.progress-spotlight");
  assert.ok(at > 0, "the row is in the View menu");
  // Alt-V, M Timescale / Alt-V, P Progress Spotlight / Alt-V, N Table Font and Row (:2104 and :2106).
  assert.equal(items[at - 1].id, "view.timescale", "Help lists the row under Timescale");
  assert.equal(items[at].accessKey, "p", "Help prints Alt-V, P for Progress Spotlight");
  assert.equal(items[at].command, "view.toggle-progress-spotlight");
  assert.equal(items[at].checked, false, "the feature ships off, so nothing is highlighted on open");
  assert.equal(items[at].disabledReason, undefined, "activities, a Gantt pane and a data date enable it");
  // The chord was CUBI's to give: Collapse To held "p" only because Help's Arrange Children has no twin.
  assert.equal(items.find((item) => item.id === "view.collapse-to")?.accessKey, "k");
  const keys = spotlightViewRows({ ...shellState(), spotlightBand: SPOTLIGHT_BAND })
    .map((item) => item.accessKey)
    .filter((key): key is string => Boolean(key));
  assert.equal(keys.filter((key) => key === "p").length, 1, "exactly one View row answers to Alt-V, P");
  assert.ok(new Set(keys).size === keys.length, "the View block spends each letter once");
});

test("CB-69 the checkmark is the state the Gantt paints, not a second copy of it", () => {
  const off = spotlightRow({ ...shellState(), spotlightBand: SPOTLIGHT_BAND }).find((item) => item.id === "view.progress-spotlight")!;
  assert.equal(off.checked, false);
  const on = spotlightRow({
    ...shellState(),
    spotlightBand: SPOTLIGHT_BAND,
    progressSpotlight: true,
  }).find((item) => item.id === "view.progress-spotlight")!;
  assert.equal(on.checked, true, "Help's row is a checkmark, not a dialog opener (:3156)");
});

test("CB-69 the row refuses for the reasons Help's own description implies", () => {
  // Ch.6 makes the band a function of the data date (:15043-15048) and of the Gantt Chart (:3162), and the
  // row belongs to the Activities window (:3157, :5751-5752 "Window: Activities").
  const noWindow = spotlightRow({ ...shellState({}), activeWindow: "project", spotlightBand: SPOTLIGHT_BAND })
    .find((item) => item.id === "view.progress-spotlight")!;
  assert.match(noWindow.disabledReason?.en ?? "", /Activities window/, "the spotlight is the Activities window's view");
  const noGantt = spotlightRow({ ...shellState(), ganttVisible: false, spotlightBand: SPOTLIGHT_BAND })
    .find((item) => item.id === "view.progress-spotlight")!;
  assert.match(noGantt.disabledReason?.en ?? "", /Gantt/, "with no Gantt pane there is nothing to highlight");
  const noDate = spotlightRow({ ...shellState(), spotlightBand: null })
    .find((item) => item.id === "view.progress-spotlight")!;
  assert.match(noDate.disabledReason?.en ?? "", /Data Date/i, "the band is measured from the data date");
  const noRows = spotlightRow({ ...shellState({ hasActivities: false }), spotlightBand: SPOTLIGHT_BAND })
    .find((item) => item.id === "view.progress-spotlight")!;
  assert.match(noRows.disabledReason?.en ?? "", /activit/, "an empty project highlights nothing");
  // The Persian wording is the same claim, so the row cannot refuse in one language and allow in the other.
  const fa = spotlightRow({ ...shellState({}, "fa"), ganttVisible: false, spotlightBand: SPOTLIGHT_BAND })
    .find((item) => item.id === "view.progress-spotlight")!;
  assert.ok((fa.disabledReason?.fa ?? "").length > 10, "the refusal is localised, not an English string");
  assert.equal(fa.disabledReason?.en, noGantt.disabledReason?.en, "one rule, both wordings");
});


test("Edit > Replace refuses for the rows it needs, never for a command that does not exist", () => {
  // TB-FUNC-02f. The row refused with "Replace is not available in this workspace yet" while the
  // dialog ships: main.ts's `case "edit.replace"` mounts `workspace-replace.ts`, whose write runs
  // through the global-change preview/apply pair. A refusal that names a missing feature is exactly
  // the decorative-control class this file exists to remove, so the sentence has to name the
  // precondition Help gives the row - the rows whose text it replaces (pages.txt:3030-3032).
  const rowOf = (state: DesktopShellState) =>
    getDesktopMenus(state).flatMap((menu) => menu.items).find((item) => item.id === "edit.replace")!;
  const live = rowOf(shellState());
  assert.equal(live.disabledReason, undefined, "a loaded project must not see a shipped dialog disabled");
  const empty = rowOf(shellState({ hasActivities: false }));
  const en = empty.disabledReason?.en ?? "";
  assert.ok(en.length > 10, "the row says why it refuses");
  assert.match(en, /activit/i, "the refusal names the rows Replace edits");
  assert.doesNotMatch(en, /not available|\byet\b/i, "the refusal may not claim the command is missing");
  const fa = rowOf(shellState({ hasActivities: false }, "fa"));
  assert.ok((fa.disabledReason?.fa ?? "").length > 10, "the refusal is localised, not an English string");
  assert.equal(fa.disabledReason?.en, en, "one rule, both wordings");
});
