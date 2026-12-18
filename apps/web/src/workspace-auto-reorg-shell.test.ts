import assert from "node:assert/strict";
import test from "node:test";
import {
  getDesktopMenus,
  getDesktopShortcuts,
  getDesktopToolbar,
  matchDesktopShortcut,
  renderDesktopShell,
  type DesktopShellCapabilities,
  type DesktopShellState,
} from "./workspace-desktop-shell.js";
import { workspaceIcon } from "./workspace-icons.js";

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

const state = (patch: Partial<DesktopShellState> = {}): DesktopShellState => ({
  locale: "en",
  activeWindow: "schedule",
  openWindows: ["project", "schedule"],
  capabilities: { ...capable },
  ...patch,
});

const toolsRow = (patch: Partial<DesktopShellState> = {}) =>
  getDesktopMenus(state(patch)).find((menu) => menu.id === "tools")?.items.find((item) => item.id === "tools.auto-reorg");

/**
 * TOOLS-002. Help v26 Ch.11 names the switch on the Tools menu ("With any window active, choose Tools,
 * Disable Auto-Reorganization", engineering pages.txt:24321), as a Tools toolbar button (:24323) and as
 * the <Shift>+<F12> chord (:2263), and states the indicator: "A square outline surrounding the icon on the
 * menu or in the toolbar indicates that Auto-Reorganization is currently disabled" (:24329-24330).
 */
test("Tools carries Help's Disable Auto-Reorganization row for the window it acts on", () => {
  const row = toolsRow();
  assert.ok(row, "the Tools menu must show Help's row");
  assert.equal(row.command, "tools.auto-reorg");
  assert.equal(row.label.en, "Disable Auto-Reorganization");
  assert.ok(row.label.fa.trim(), "the row is labelled in both languages");
  assert.equal(row.shortcut, "Shift+F12");
  // The name is Help's in both states; the state shows as the check, not as a renamed row.
  assert.equal(toolsRow({ autoReorgDisabled: ["schedule"] })?.label.en, "Disable Auto-Reorganization");
  assert.equal(row.checked, false, "Help's default: auto-reorganization is enabled");
  assert.equal(row.disabledReason, undefined, "the Activities window is organized, so the row runs");
  assert.equal(row.accessKey, "d", "Help gives the row no Tools letter, so CUBI's is its own first letter");

  // The square outline follows the switch, and only for the window the operator pressed it in (:24338-24339).
  assert.equal(toolsRow({ autoReorgDisabled: ["schedule"] })?.checked, true);
  assert.equal(toolsRow({ activeWindow: "project", autoReorgDisabled: ["project"] })?.checked, true);
  assert.equal(
    toolsRow({ activeWindow: "project", autoReorgDisabled: ["schedule"] })?.checked,
    false,
    "switching the Activities window off does not mark the Projects window",
  );

  // Auto-reorganization applies to main windows whose data CUBI organizes; elsewhere the row states that.
  const elsewhere = toolsRow({ activeWindow: "resources" });
  assert.match(elsewhere?.disabledReason?.en ?? "", /Activities and Projects/, "the row names the two windows");
  assert.ok(elsewhere?.disabledReason?.fa, "the reason is localized too");
});

test("the Tools toolbar button mirrors the menu row and disappears where there is no order to hold", () => {
  const rail = (patch: Partial<DesktopShellState> = {}) =>
    getDesktopToolbar(state(patch)).find((item) => item.id === "toolbar.auto-reorg");
  const off = rail({ autoReorgDisabled: ["schedule"] });
  assert.ok(off, "Help's Tools toolbar button (pages.txt:24323) ships");
  assert.equal(off.command, "tools.auto-reorg");
  assert.equal(off.shortcut, "Shift+F12");
  assert.equal(off.active, true, "the pressed state is Help's square outline");
  assert.match(off.title?.en ?? "", /currently disabled/);
  assert.equal(rail()?.active, false, "the default is unpressed");
  assert.match(rail()?.title?.en ?? "", /Disable automatic reorganization/);
  assert.ok(/<path d="[^"]+">/.test(workspaceIcon(off.icon!)), "the button renders a real glyph");
  assert.equal(rail({ activeWindow: "project" }) !== undefined, true, "the Projects window is organized too");
  assert.equal(rail({ activeWindow: "resources" }), undefined, "no rail button where no rows are reorganized");
});

test("Shift+F12 runs Help's Tools row and nothing else claims it", () => {
  const shortcuts = getDesktopShortcuts(["schedule"]);
  const entry = shortcuts.find((item) => item.id === "shortcut.auto-reorg");
  assert.ok(entry, "the chord is in the catalogue the shortcuts dialog prints");
  assert.equal(entry.keys, "Shift+F12");
  assert.equal(entry.command, "tools.auto-reorg");
  assert.equal(matchDesktopShortcut({ key: "F12", shiftKey: true }, shortcuts)?.id, "shortcut.auto-reorg");
  assert.equal(matchDesktopShortcut({ key: "F12" }, shortcuts), null, "plain <F12> stays the browser's");
  // The Tools toolbar table names Shift+F2 for this command (pages.txt:5826) while the menu key table names
  // <Shift>+<F12> (:2263). CUBI binds the keyboard register's chord and leaves F2 free; binding one command
  // to two keys would hide the divergence instead of recording it in help-toolbar-parity.tsv.
  assert.equal(matchDesktopShortcut({ key: "F2", shiftKey: true }, shortcuts), null);
});

test("pressing the chord dispatches the command the shell answers", () => {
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
  const commands: string[] = [];
  renderDesktopShell(host as unknown as HTMLElement, state(), {
    onWindowOpen: () => {},
    onWindowClose: () => {},
    onCommand: (command) => { commands.push(command); },
  });
  let prevented = 0;
  for (const listener of keydown) {
    listener({ key: "F12", shiftKey: true, target: null, preventDefault: () => { prevented += 1; } } as unknown as Event);
  }
  assert.equal(prevented, 1, "the shell claims Help's chord");
  assert.deepEqual(commands, ["tools.auto-reorg"]);

  // The same press while a field owns the caret stays with the field. The live witness found this: after
  // typing in the Activities filter box, <Shift>+<F12> does nothing until focus leaves the box. The shell
  // applies one typing rule to its command chords - <F5> is documented the same way in
  // workspace-desktop-shell.test.ts ("typing in a field swallows letter and command shortcuts") and only
  // <F1> is exempted, because Help pp.85-86 require context help from a register's search box. CUBI keeps
  // that single rule rather than inventing a second exemption for this row.
  prevented = 0;
  commands.length = 0;
  const field = { closest: (selector: string) => (selector.includes("input") ? field : null) };
  for (const listener of keydown) {
    listener({ key: "F12", shiftKey: true, target: field, preventDefault: () => { prevented += 1; } } as unknown as Event);
  }
  assert.equal(prevented, 0, "the caret keeps the key");
  assert.deepEqual(commands, [], "the chord does not fire from inside a text field");
});
