import assert from "node:assert/strict";
import test from "node:test";
import {
  renderDesktopShell,
  type DesktopShellCapabilities,
  type DesktopShellState,
} from "./workspace-desktop-shell.js";

/**
 * The shell's parked repaint and its two legal resolutions.
 *
 * While a pointer is held inside a dialog whose fields live only in the DOM, a render the person did
 * not cause is held back rather than rebuilding the control under them. That park then resolves one of
 * two ways, and which one wins is a Chrome task-priority question, not a product decision: the release
 * queues a 0 ms timer that replays the held state, or the click that same release produces is dispatched
 * first (input outranks timers) and paints a newer state, making the held one moot. The browser witness
 * measured both orders on one build - pointer-up 21167 with the replay at 21202 and the click render at
 * 21779, and pointer-up 39609 with the click render at 39731 - so the ordering cannot be pinned there.
 * What has to hold in either order is that the park is *accounted*: every held repaint ends up counted
 * as replayed or overtaken, and a dropped one is still visible as a hold with neither.
 *
 * These two tests choose the order deliberately, which is the only place it can be chosen.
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

function shellState(patch: Partial<DesktopShellState> = {}): DesktopShellState {
  return {
    locale: "en",
    activeWindow: "schedule",
    openWindows: ["project", "schedule"],
    capabilities: capable,
    ...patch,
  };
}

/**
 * A document small enough to reason about, installed before the first render so the shell binds its
 * marks here. Only the API the carry path touches exists: the active element, the fullscreen probes and
 * the listener registration, plus the element base class the shell's instanceof test uses.
 */
class FakeElement {
  dataset: Record<string, string> = {};
  open = false;
  isConnected = true;
  parentElement: FakeElement | null = null;
  closestResult: FakeElement | null = null;
  innerHTML = "";
  addEventListener: (type: string, listener: (event: unknown) => void) => void = () => {};
  contains: (node: unknown) => boolean = () => true;
  querySelector: (selector: string) => unknown = () => null;
  querySelectorAll: (selector: string) => unknown[] = () => [];
  closest(): FakeElement | null {
    return this.closestResult;
  }
}

const listeners = new Map<string, ((event: unknown) => void)[]>();
const fakeDocument = {
  activeElement: null as FakeElement | null,
  fullscreenElement: null,
  documentElement: { lang: "en", requestFullscreen: undefined },
  exitFullscreen: () => Promise.resolve(),
  addEventListener(type: string, listener: (event: unknown) => void) {
    const bucket = listeners.get(type) ?? [];
    bucket.push(listener);
    listeners.set(type, bucket);
  },
  querySelector: () => null as FakeElement | null,
  querySelectorAll: () => [] as FakeElement[],
};

// bindUserDrivenMarks and bindHost run their typeof-document checks at the first render, which is the
// first call below, so installing the stub here is early enough. The two element classes back the
// instanceof checks the carry path makes on the pressed node and the host.
const globals = globalThis as unknown as Record<string, unknown>;
globals.document = fakeDocument;
globals.Element = FakeElement;
globals.HTMLElement = FakeElement;

function dispatch(type: string, event: Record<string, unknown>): void {
  // Registration order is delivery order, which is what lets a test run its own listener after the
  // shell's mark for the same event.
  for (const listener of listeners.get(type) ?? []) listener(event);
}

function dialogNode(): { dialog: FakeElement; pressed: FakeElement } {
  const dialog = new FakeElement();
  dialog.open = true;
  dialog.dataset.desktopDialog = "page-setup";
  const pressed = new FakeElement();
  pressed.closestResult = dialog;
  return { dialog, pressed };
}

function makeHost(dialog: FakeElement | null) {
  const writes: string[] = [];
  const host = new FakeElement() as FakeElement & { writes: string[] };
  host.writes = writes;
  let markup = "";
  Object.defineProperty(host, "innerHTML", {
    configurable: true,
    get: () => markup,
    set(value: string) {
      markup = value;
      writes.push(value);
    },
  });
  host.addEventListener = () => {};
  host.contains = () => true;
  host.querySelectorAll = () => [];
  host.querySelector = (selector: string) => {
    // The carry path asks for exactly this one; every other lookup finds nothing, as in the shell's
    // other stubs, so a missing optional branch stays a no-op instead of a throw.
    if (selector.includes('[data-desktop-dialog][open]')) return dialog;
    return null;
  };
  return host as unknown as HTMLElement & { writes: string[] };
}

const handlers = {
  onWindowOpen: () => {},
  onWindowClose: () => {},
  onCommand: () => {},
};

/** The newest state the shell was asked to paint: a third window tab only it carries. */
const HELD_STATE = shellState({ openWindows: ["project", "schedule", "wbs"] });
const OLD_STATE = shellState();

async function settle(): Promise<void> {
  // One macrotask: the microtask that unmarks a user-driven dispatch, then the release's flush timer.
  await new Promise((resolve) => setTimeout(resolve, 0));
}

test("a render that lands while a press is held in a carried dialog is parked, not painted", async () => {
  const { dialog, pressed } = dialogNode();
  const host = makeHost(dialog);
  renderDesktopShell(host, OLD_STATE, handlers);
  assert.equal(host.writes.length, 1, "the first render paints");
  dispatch("pointerdown", { target: pressed });
  // The mark that says "this render came from a person" clears on a microtask, so the parked render is
  // asked for after it clears: a background read is exactly that - not caused by the press.
  await Promise.resolve();
  const before = host.writes.length;
  renderDesktopShell(host, HELD_STATE, handlers);
  assert.equal(host.writes.length, before, "a press held inside the dialog must not rebuild it");
  assert.equal(host.dataset.desktopDeferredRenders, "1");
  assert.equal(host.dataset.desktopFlushedRenders ?? "0", "0");
  assert.equal(host.dataset.desktopSupersededRenders ?? "0", "0");
  // Leave the module counter balanced for the tests that follow.
  dispatch("pointerup", { target: pressed });
  await settle();
  assert.equal(host.writes.length, before + 1, "the release replays the parked render");
  assert.match(host.writes[host.writes.length - 1], /data-window-tab="wbs"/);
});

test("the release's own click render resolves the park and is counted as overtaken, not lost", async () => {
  const { dialog, pressed } = dialogNode();
  const host = makeHost(dialog);
  renderDesktopShell(host, OLD_STATE, handlers);
  dispatch("pointerdown", { target: pressed });
  await Promise.resolve();
  renderDesktopShell(host, HELD_STATE, handlers);
  assert.equal(host.dataset.desktopDeferredRenders, "1");
  const parked = host.writes.length;
  dispatch("pointerup", { target: pressed });
  // The click the release produces runs before the 0 ms flush timer - Chrome dispatches input ahead of
  // timers - and it is user-driven, so it is not carried: it paints. The parked state it replaces is the
  // same newest state, so nothing is lost; what must not happen is the hold going unaccounted.
  let paintedDuringClick = -1;
  listeners.set("click", [...(listeners.get("click") ?? []), () => {
    renderDesktopShell(host, HELD_STATE, handlers);
    paintedDuringClick = host.writes.length;
  }]);
  dispatch("click", { target: pressed });
  assert.equal(paintedDuringClick, parked + 1, "the click render paints");
  assert.equal(host.dataset.desktopSupersededRenders, "1", "the parked repaint is marked as overtaken");
  assert.equal(host.dataset.desktopFlushedRenders ?? "0", "0", "the flush timer had nothing left to replay");
  await settle();
  assert.equal(host.writes.length, parked + 1, "and the released timer did not paint a second time");
});

test("a park with neither a replay nor an overtake is the one signal no counter carries", async () => {
  // The accounting only means something if the failure case is still visible: hold a press, park a
  // render, then end the press while the host has left the document. Nothing paints and neither
  // resolution is counted, which is what the witness reads as a lost repaint.
  const { dialog, pressed } = dialogNode();
  const host = makeHost(dialog);
  renderDesktopShell(host, OLD_STATE, handlers);
  dispatch("pointerdown", { target: pressed });
  await Promise.resolve();
  renderDesktopShell(host, HELD_STATE, handlers);
  const parked = host.writes.length;
  (host as unknown as FakeElement).isConnected = false;
  dispatch("pointerup", { target: pressed });
  await settle();
  assert.equal(host.writes.length, parked, "a detached host is not painted");
  assert.equal(host.dataset.desktopFlushedRenders ?? "0", "0");
  assert.equal(host.dataset.desktopSupersededRenders ?? "0", "0");
  assert.equal(host.dataset.desktopDeferredRenders, "1", "the hold is still on record");
});
