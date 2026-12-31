/**
 * TB-FUNC-02c, found while trying to witness Dissolve on a row that qualifies.
 *
 * Selecting an activity row does not re-render the workspace. It takes
 * `workspace-view.ts::applyIncrementalWorkspaceUpdate`, which patches the grid rows, the Gantt bars,
 * the contextual Add menu and the details pane and returns - because rebuilding the whole surface on
 * every click would throw away the grid's scroll, focus and drag state. The rails were not in that
 * list. Every rail icon whose refusal depends on the selection therefore kept the disabled markup of
 * the paint that preceded the click, and the app printed a reason it had already invalidated: with
 * A155 selected - one link in (`src/construction_pm/preview/fixtures.py:285`), one link out (`:296`) -
 * the Edit toolbar's Dissolve icon still read "select an activity in the grid first" and still carried
 * `data-tool-disabled`, so the command the user could see was unreachable until some unrelated full
 * render happened to repaint it. The same staleness covered Link, Unlink, Edit Activity,
 * Predecessors, Successors, Trace Logic and Assign Resources, and the window-switch branch left the
 * previous window's refusals painted after a menu change.
 *
 * The unit layer could not see it because every piece was right on its own: the registry computes the
 * correct refusal, the renderer paints it correctly, the model carries the selection. Only the route
 * between a selection and the rail was missing - the same shape as ADM-004o's frozen preference panel
 * (`workspace-preference-live-wiring.test.ts`), and why these rules assert the route and the repaint,
 * each with a planted mutant. The browser's own proof is scenario 12 of
 * `e2e/activity-relationships-v26.mjs`, which refuses two rows and lights a third.
 *
 * The same witness then found the other half of the route, upstream of the renderer: every activity
 * write reloads the project through `main.ts::refreshWorkspaceAfterWbsMutation`, which carried the
 * window, the view criteria and the selected WBS node across the re-read while dropping the selected
 * activity. The rail then refused a row the operator never released - correctly, because the state
 * underneath it had lost the selection, which is why the last rule below reads that refresh too.
 */

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { fileURLToPath } from "node:url";

import { TOOLBAR_FAMILY_IDS, type ToolbarCapabilities, type ToolbarContext } from "./workspace-toolbar-registry.js";
import { defaultToolbarConfig, findToolbarFamily } from "./workspace-toolbar-config.js";
import { refreshToolbarRailCommands, renderToolbarRails, type ToolbarRailSession } from "./workspace-toolbar-view.js";

const SRC = fileURLToPath(new URL("./", import.meta.url));
// The checkout is checked out with CRLF endings on Windows, so a rule that reads a two-line shape out
// of the source has to ask the question in one newline dialect.
const read = (name: string): string => readFileSync(SRC + name, "utf8").replace(/\r\n?/g, "\n");
const viewSource = read("workspace-view.ts");

/** The body of one module-level function, by name, in the one newline dialect the checkout allows. */
function functionBody(source: string, name: string): string {
  const start = source.indexOf(`function ${name}(`);
  assert(start >= 0, `${name} is gone from workspace-view.ts; these guards are stale, not green`);
  const end = source.indexOf("\nfunction ", start + name.length);
  return source.slice(start, end > start ? end : undefined);
}

const REFRESH_CALL = "refreshToolbarRailCommands(container, buildToolbarSession(next, options));";

test("the incremental patch that selects a row also repaints the rails it patched around", () => {
  const body = functionBody(viewSource, "applyIncrementalWorkspaceUpdate");
  const calls = body.split("\n").filter((line) => line.includes(REFRESH_CALL));
  // One per patched branch: the selection tail and the window switch. One fewer is the defect coming
  // back for one of the two surfaces.
  assert.equal(calls.length, 2, `the incremental path repaints the rails on ${calls.length} of its two patched branches`);
  // A repaint placed after the branch's `return true` is a comment with a semicolon.
  for (const line of calls) assert(body.indexOf(line) < body.lastIndexOf("return true;"), "a repaint placed past the branch's return never runs");
  // The repaint sits beside the older, narrower fix for the same split; if that has moved, re-read
  // the branch rather than trusting this anchor.
  assert(body.includes("refreshContextAddMenu(container, next, options);"), "the Add-menu refresh this rule is anchored beside has moved; re-read the branch");

  const mutant = body.replace(REFRESH_CALL, "// repaint removed");
  assert.notEqual(mutant, body, "the repaint is not the shape this mutant is planted into");
  assert.equal(mutant.split("\n").filter((line) => line.includes(REFRESH_CALL)).length, 1,
    "losing one of the two repaints slips past this census");
});

test("one builder assembles the rail capabilities, and both render paths use it", () => {
  // The repaint needs the session with no render in progress. If it built its own copy of the
  // capability literal instead, the rail and the desktop shell's menu rows
  // (`workspace-desktop-shell.ts:1061`) would answer one command two ways.
  const literals = viewSource.split("\n").filter((line) => line.includes("dissolveRefusal: dissolveRefusal("));
  assert.equal(literals.length, 1, "a second capability literal is back, so the repaint and the full paint can disagree");
  const builder = functionBody(viewSource, "buildToolbarSession");
  assert(builder.includes("dissolveRefusal: dissolveRefusal(state.selectedActivityId, state.relationships),"),
    "the one capability literal is not inside the builder the repaint calls");
  assert(viewSource.includes("renderToolbarRails(container, buildToolbarSession(state, options))"),
    "the full render still builds its own session instead of the shared one");

  const mutant = viewSource.replace(
    "renderToolbarRails(container, buildToolbarSession(state, options))",
    "renderToolbarRails(container, { ...buildToolbarSession(state, options), context: { ...buildToolbarSession(state, options).context, lineNumbers: true } })",
  );
  assert.notEqual(mutant, viewSource, "the render site is not the shape this mutant is planted into");
  assert(!mutant.includes("renderToolbarRails(container, buildToolbarSession(state, options))"),
    "an inline session at the render site would still pass this rule");
});

/** A container the repaint can walk: one buttons host per family, no browser involved. */
function fakeRail(familyIds: readonly string[]) {
  const hosts = new Map(familyIds.map((id) => [id, { innerHTML: "" }]));
  const nodes = familyIds.map((id) => ({
    dataset: { toolFamily: id },
    querySelector: (selector: string) => (selector === "[data-tool-family-buttons]" ? hosts.get(id) ?? null : null),
  }));
  const container = {
    querySelectorAll: (selector: string) => (selector === "[data-tool-family]" ? nodes : []),
  };
  return { container: container as unknown as HTMLElement, hosts };
}

function railSession(capabilities: Partial<ToolbarCapabilities>): ToolbarRailSession {
  const context: ToolbarContext = {
    activeWindow: "schedule",
    locale: "en",
    capabilities: {
      hasWbs: true,
      hasSelectedActivity: false,
      hasMultiSelection: false,
      hasActivities: true,
      hasRelationships: true,
      dissolveRefusal: "NO_ACTIVITY",
      hasLayout: true,
      canUndoLayout: false,
      canRedoLayout: false,
      groupByWbs: false,
      canAdminister: true,
      canOpenFieldChooser: true,
      hasAssignmentPeriods: false,
      ...capabilities,
    },
    detailsVisible: true,
    ganttVisible: true,
    lineNumbers: true,
    ganttRelationships: true,
    progressSpotlight: false,
    spotlightBand: null,
  };
  return {
    config: defaultToolbarConfig(),
    context,
    translate: (english) => english,
    onChange: () => undefined,
    direction: "ltr",
  };
}

/** The toolbar the command sits on in the shipped default configuration. */
function familyOf(commandId: string): string {
  const config = defaultToolbarConfig();
  const id = TOOLBAR_FAMILY_IDS.find((familyId) => findToolbarFamily(config, familyId)
    ?.buttons.some((button) => button.id === commandId && button.visible));
  assert(id, `${commandId} is not a visible button of any default toolbar`);
  return id as string;
}

const DISSOLVE = "edit.dissolve";
const BUTTON_RX = new RegExp(`<button[^>]*data-tool-command-id="${DISSOLVE}"[^>]*>`);

test("selecting a row makes the refused icon live, and a row missing a half refuses it again", () => {
  const familyId = familyOf(DISSOLVE);
  const { container, hosts } = fakeRail([familyId]);
  // A rail painted with nothing selected: the state the first click had to dislodge.
  renderToolbarRails(container, railSession({}));
  const painted = (): string => BUTTON_RX.exec(hosts.get(familyId)?.innerHTML ?? "")?.[0] ?? "";

  assert(refreshToolbarRailCommands(container, railSession({})) >= 1, "the repaint found no mounted family to write");
  const refused = painted();
  assert(refused, `${DISSOLVE} is not on the toolbar the repaint writes`);
  assert.match(refused, /data-tool-disabled="true"/, "an unmeasured selection paints the icon as clickable");
  assert.doesNotMatch(refused, /data-desktop-command=/, "a refused icon still ships its dispatch attribute");

  const count = refreshToolbarRailCommands(container, railSession({ hasSelectedActivity: true, dissolveRefusal: null }));
  assert(count >= 1, "the repaint stopped writing after the first refresh, so the rail freezes again");
  const live = painted();
  assert.match(live, new RegExp(`data-desktop-command="${DISSOLVE}"`),
    `the icon stayed refused on a row with both halves: ${live}`);
  assert.doesNotMatch(live, /data-tool-disabled=/, "the icon keeps its disabled claim after the repaint cleared it");

  // A repaint, not a one-way latch: a row with no successor must grey the icon out again in the same
  // mounted DOM, naming the half that is missing.
  refreshToolbarRailCommands(container, railSession({ hasSelectedActivity: true, dissolveRefusal: "NO_SUCCESSOR" }));
  const again = painted();
  assert.match(again, /data-tool-disabled="true"/, "the repaint latched live and cannot state a new refusal");
  assert.match(again, /no successor/i, `the refusal does not name the missing half: ${again}`);
});

test("the repaint writes what a full paint writes and leaves a hidden toolbar alone", () => {
  const familyId = familyOf(DISSOLVE);
  const session = railSession({ hasSelectedActivity: true, dissolveRefusal: null });
  // Every toolbar the default configuration puts on the right rail, which is where the Edit toolbar
  // and the selection-dependent commands live (`workspace-toolbar-rails.test.ts`'s RIGHT_FAMILIES).
  const fromFullPaint = BUTTON_RX.exec(renderToolbarRails({} as unknown as HTMLElement, session).right)?.[0] ?? "";
  const { container, hosts } = fakeRail([familyId]);
  renderToolbarRails(container, railSession({}));
  refreshToolbarRailCommands(container, session);
  const fromRepaint = hosts.get(familyId)?.innerHTML.match(BUTTON_RX)?.[0] ?? "";
  assert(fromFullPaint && fromRepaint, "one of the two paths stopped painting the button, so the comparison proves nothing");
  assert.equal(fromRepaint, fromFullPaint, "the repaint invented its own button markup; the rail can now drift from a full paint");

  // A toolbar the user hid must not be resurrected by a repaint: hiding is a rebuild-path change.
  const config = defaultToolbarConfig();
  const hidden = { ...config, families: config.families.map((family) => (family.id === familyId ? { ...family, visible: false } : family)) };
  const { container: hiddenContainer, hosts: hiddenHosts } = fakeRail([familyId]);
  renderToolbarRails(hiddenContainer, railSession({}));
  assert.equal(refreshToolbarRailCommands(hiddenContainer, { ...session, config: hidden }), 0,
    "the repaint painted into a toolbar the configuration hides");
  assert.equal(hiddenHosts.get(familyId)?.innerHTML, "", "markup landed in a hidden toolbar's host");
  // An unmounted container is not a rail: 0, not a crash.
  assert.equal(refreshToolbarRailCommands({} as unknown as HTMLElement, session), 0, "the repaint ran without a mounted session");
});

const mainSource = read("main.ts");

/** The body of the arrow-const reload, up to the render that publishes the state it built. */
function reloadBody(): string {
  const start = mainSource.indexOf("const refreshWorkspaceAfterWbsMutation = async");
  assert(start >= 0, "refreshWorkspaceAfterWbsMutation is gone from main.ts; this guard is stale, not green");
  const end = mainSource.indexOf("renderApp(container, nextState, persistence);", start);
  assert(end > start, "the reload no longer ends in the render that publishes its state");
  return mainSource.slice(start, end);
}

test("the reload that follows an activity write keeps the row the operator selected", () => {
  const body = reloadBody();
  const carry = "nextState = carryActivitySelection(nextState, current);";
  assert(body.includes(carry), "the reload publishes its state without carrying the selection, so every write deselects the row under the operator");
  assert.equal(body.split("\n").filter((line) => line.includes(carry)).length, 1,
    "the reload carries the selection on a different number of paths than the single render that publishes it");
  // It belongs beside the WBS carry it is modelled on, inside the same window between the re-read and
  // the render; a carry written after the render is a state change nobody paints.
  assert(body.indexOf("nextState = selectWbs(nextState, selectedWbsId)") < body.indexOf(carry),
    "the activity selection is carried somewhere other than beside the WBS selection this rule models");

  const helper = functionBody(mainSource, "carryActivitySelection");
  // Both halves travel together. The grid paints membership of `selectedActivityIds`
  // (`workspace-view.ts:7411`) while every single-row command reads `selectedActivityId`
  // (`main.ts`'s `edit.dissolve`), so a carry that keeps one and drops the other re-opens the exact
  // disagreement between the row and the icon the repaint above closes.
  assert(helper.includes("selectedActivityIdList(current).filter("),
    "the carry copies the selection without asking whether the re-read still holds those rows");
  assert(helper.includes("selectedActivityIds: present") && helper.includes("selectedActivityId: primary"),
    "the carry keeps one half of the selection and drops the other, so a selected row can still refuse its own commands");
  assert(helper.includes("if (!present.length) return next;"),
    "a selection with no surviving row is republished as a row the grid cannot paint");

  const mutant = body.replace(carry, "// carry removed");
  assert.notEqual(mutant, body, "the reload is not the shape this mutant is planted into");
  assert(!mutant.includes(carry), "the mutant left a second copy of the carry somewhere in the reload");
});
