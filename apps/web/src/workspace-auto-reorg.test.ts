import assert from "node:assert/strict";
import test from "node:test";
import {
  AUTO_REORG_WINDOWS,
  AutoReorgController,
  applyAutoReorg,
  isAutoReorgWindow,
} from "./workspace-auto-reorg.js";
import { createWorkspaceState, withActivities, withWbsNodes } from "./workspace-model.js";
import { renderMainWorkspace } from "./workspace-view.js";

type Row = { id: string; rank: number };

const ids = (rows: readonly Row[]) => rows.map((row) => row.id);

/** Re-organizes the way the renderers do: by the row's live group/sort rank. */
const organized = (rows: readonly Row[]) => [...rows].sort((a, b) => a.rank - b.rank);

test("the switch covers the windows Help names, and nothing else", () => {
  assert.deepEqual([...AUTO_REORG_WINDOWS], ["schedule", "project"]);
  assert.equal(isAutoReorgWindow("schedule"), true);
  assert.equal(isAutoReorgWindow("project"), true);
  // Help scopes the setting to main windows whose data it reorganizes; the dialogs and the registers it
  // does not sort stay out (engineering pages.txt:24302-24303).
  assert.equal(isAutoReorgWindow("issues"), false);
  assert.equal(isAutoReorgWindow("cost"), false);
  assert.equal(isAutoReorgWindow(undefined), false);
});

test("a window organizes on every repaint until the operator switches it off", () => {
  const controller = new AutoReorgController();
  assert.equal(controller.isEnabled("schedule"), true, "Help's default: auto-reorganization is enabled");
  const rows = [{ id: "a", rank: 1 }, { id: "b", rank: 2 }];
  assert.deepEqual(ids(controller.order("schedule", organized(rows), (row) => row.id)), ["a", "b"]);
  // Editing a row moves it while the switch is on, because the renderer re-organizes each repaint.
  const edited = [{ id: "a", rank: 9 }, { id: "b", rank: 2 }];
  assert.deepEqual(ids(controller.order("schedule", organized(edited), (row) => row.id)), ["b", "a"]);
  assert.equal(controller.heldOrder("schedule"), null, "nothing is remembered while the switch is on");
});

test("switching off holds the order the window last showed, across add, edit and remove", () => {
  const controller = new AutoReorgController();
  const rows = [{ id: "a", rank: 1 }, { id: "b", rank: 2 }, { id: "c", rank: 3 }];
  controller.order("schedule", organized(rows), (row) => row.id);
  controller.toggle("schedule");
  assert.equal(controller.isEnabled("schedule"), false);
  // The first repaint after the press records the shown order and answers with it.
  assert.deepEqual(ids(controller.order("schedule", organized(rows), (row) => row.id)), ["a", "b", "c"]);
  // An edit that moves `a` to the end cannot move it on screen while the switch is off.
  const edited = [{ id: "a", rank: 9 }, { id: "b", rank: 2 }, { id: "c", rank: 3 }];
  assert.deepEqual(ids(controller.order("schedule", organized(edited), (row) => row.id)), ["a", "b", "c"]);
  // Removing a row removes it from the held order; the survivors keep their places.
  const shrank = [{ id: "a", rank: 9 }, { id: "c", rank: 3 }];
  assert.deepEqual(ids(controller.order("schedule", organized(shrank), (row) => row.id)), ["a", "c"]);
  // A row created while the switch is off joins the end and stays there on the next repaint.
  const grew = [{ id: "a", rank: 9 }, { id: "c", rank: 3 }, { id: "d", rank: 0 }];
  assert.deepEqual(ids(controller.order("schedule", organized(grew), (row) => row.id)), ["a", "c", "d"]);
  assert.deepEqual(controller.heldOrder("schedule"), ["a", "c", "d"]);
  assert.deepEqual(ids(controller.order("schedule", organized(grew), (row) => row.id)), ["a", "c", "d"]);
});

test("Help's always-reorganize actions release the order but keep the switch", () => {
  const controller = new AutoReorgController();
  const rows = [{ id: "a", rank: 1 }, { id: "b", rank: 2 }];
  controller.toggle("schedule");
  controller.order("schedule", rows, (row) => row.id);
  assert.deepEqual(controller.heldOrder("schedule"), ["a", "b"]);
  // "When you change views, apply a filter, cut, copy, paste, or refresh data, P6 Professional will
  // reorganize the data, regardless of whether Disable Auto-Reorganization is enabled or disabled."
  controller.reorganize("schedule");
  assert.equal(controller.isEnabled("schedule"), false, "the action reorganizes, it does not switch back on");
  assert.equal(controller.heldOrder("schedule"), null);
  const edited = [{ id: "a", rank: 9 }, { id: "b", rank: 2 }];
  assert.deepEqual(ids(controller.order("schedule", organized(edited), (row) => row.id)), ["b", "a"]);
  assert.deepEqual(controller.heldOrder("schedule"), ["b", "a"], "the new order is the held one");
});

test("the switch belongs to one window only", () => {
  const controller = new AutoReorgController();
  controller.toggle("schedule");
  controller.order("schedule", [{ id: "a", rank: 1 }], (row) => row.id);
  assert.equal(controller.isEnabled("project"), true, "the Projects window keeps organizing");
  assert.deepEqual([...controller.disabledWindows()], ["schedule"]);
  controller.toggle("project");
  assert.deepEqual([...controller.disabledWindows()].sort(), ["project", "schedule"]);
  // A release aimed at one window leaves the other one's held order alone.
  controller.order("project", [{ id: "p", rank: 1 }], (row) => row.id);
  controller.reorganize("schedule");
  assert.deepEqual(controller.heldOrder("project"), ["p"]);
  assert.equal(controller.heldOrder("schedule"), null);
  // A window CUBI does not organize answers nothing and changes nothing: both switches stay off and the
  // Projects window keeps the order it is holding.
  controller.reorganize("issues");
  assert.deepEqual([...controller.disabledWindows()].sort(), ["project", "schedule"]);
  assert.deepEqual(controller.heldOrder("project"), ["p"]);
  // reorganize() with no window - the refresh chord - releases every held order but no switch.
  controller.reorganize();
  assert.equal(controller.heldOrder("project"), null);
  assert.deepEqual([...controller.disabledWindows()].sort(), ["project", "schedule"]);
});

test("pressing the row again reorganizes at once", () => {
  const controller = new AutoReorgController();
  const rows = [{ id: "a", rank: 9 }, { id: "b", rank: 2 }];
  controller.toggle("schedule");
  controller.order("schedule", organized(rows), (row) => row.id);
  controller.order("schedule", organized(rows), (row) => row.id);
  assert.deepEqual(controller.heldOrder("schedule"), ["b", "a"]);
  assert.equal(controller.toggle("schedule"), false);
  assert.equal(controller.heldOrder("schedule"), null, "switching back on reorganizes rather than resuming");
  assert.deepEqual(ids(controller.order("schedule", organized(rows), (row) => row.id)), ["b", "a"]);
});

test("closing the project or logging out switches auto-reorganization back on", () => {
  const controller = new AutoReorgController();
  controller.toggle("schedule");
  controller.toggle("project");
  controller.order("project", [{ id: "p", rank: 1 }], (row) => row.id);
  assert.deepEqual([...controller.disabledWindows()].sort(), ["project", "schedule"]);
  controller.resetAll();
  assert.deepEqual([...controller.disabledWindows()], []);
  assert.equal(controller.isEnabled("schedule"), true);
  assert.equal(controller.heldOrder("project"), null);
});

test("the renderers keep their behaviour when no controller is wired", () => {
  const rows = [{ id: "a", rank: 2 }, { id: "b", rank: 1 }];
  assert.deepEqual(ids(applyAutoReorg(undefined, "schedule", rows, (row) => row.id)), ["a", "b"]);
  const controller = new AutoReorgController();
  controller.toggle("schedule");
  assert.deepEqual(ids(applyAutoReorg(controller, "schedule", rows, (row) => row.id)), ["a", "b"]);
  assert.deepEqual(ids(applyAutoReorg(controller, "project", rows, (row) => row.id)), ["a", "b"]);
});

/**
 * The renderer witness. The switch must change the rows the Activities window actually paints, not only
 * the list the controller holds, so this runs the shipped `renderMainWorkspace` entry point that main.ts
 * calls and reads the table rows out of the markup.
 */
const paintedActivities = (
  controller: AutoReorgController | undefined,
  names: Record<string, string>,
): string[] => {
  const base = createWorkspaceState({ tenant_id: "tenant-1", project_id: "project-1", revision: 3 }, "en");
  const rows = ["A-1", "A-2", "A-3"].map((id) => ({ id, wbsId: "W1", code: id, name: names[id]! }));
  const state = {
    ...withWbsNodes(withActivities(base, rows), [
      { id: "W1", parentKind: "project" as const, parentWbsId: null, localCode: "W1", name: "Work", sequenceNumber: 1, recordRevision: 1 },
    ]),
    activeMenu: "schedule" as const,
    activityFilter: "",
    activitySort: { columnId: "activity_name", direction: "asc" as const },
    activitySortLevels: [],
    activityGroupBy: "none" as const,
    activityGroupLevels: [],
  };
  const container = { innerHTML: "", querySelectorAll: () => [] };
  renderMainWorkspace(container as unknown as HTMLElement, state as never, controller ? { autoReorg: controller } : {});
  return [...String(container.innerHTML).matchAll(/<tr role="row" data-activity-id="([^"]+)"/g)].map((match) => match[1]!);
};

test("the painted Activities table holds its order while the switch is off", () => {
  const controller = new AutoReorgController();
  const ascending = { "A-1": "Alpha", "A-2": "Bravo", "A-3": "Charlie" };
  assert.deepEqual(paintedActivities(controller, ascending), ["A-1", "A-2", "A-3"]);
  controller.toggle("schedule");
  // The first repaint after the press is the order the operator was shown, and it becomes the held one.
  assert.deepEqual(paintedActivities(controller, ascending), ["A-1", "A-2", "A-3"]);
  // Renaming the first row to sort last must not move it while the switch is off.
  const edited = { "A-1": "Zulu", "A-2": "Bravo", "A-3": "Charlie" };
  assert.deepEqual(paintedActivities(controller, edited), ["A-1", "A-2", "A-3"]);
  // Without the switch the same data paints in the new group/sort order, which is what the held order replaces.
  assert.deepEqual(paintedActivities(undefined, edited), ["A-2", "A-3", "A-1"]);
  // Help's always-reorganize action: the next repaint follows the sort again, switch still off.
  controller.reorganize("schedule");
  assert.deepEqual(paintedActivities(controller, edited), ["A-2", "A-3", "A-1"]);
  assert.deepEqual(paintedActivities(controller, ascending), ["A-2", "A-3", "A-1"], "the released repaint becomes the held order");
  controller.toggle("schedule");
  assert.deepEqual(paintedActivities(controller, ascending), ["A-1", "A-2", "A-3"], "switching back on follows the criteria");
});
