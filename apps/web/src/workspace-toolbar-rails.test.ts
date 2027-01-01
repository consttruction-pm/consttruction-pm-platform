import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import type { PreferenceStorage } from "./workspace-preferences.js";
import { WORKSPACE_ICON_NAMES } from "./workspace-icons.js";
import {
  TOOLBAR_COMMANDS,
  TOOLBAR_FAMILIES,
  TOOLBAR_FAMILY_IDS,
  toolbarCommand,
  toolbarCommandActive,
  toolbarCommandDisabledReason,
  toolbarCommandsForFamily,
  type ToolbarContext,
} from "./workspace-toolbar-registry.js";
import { renderMainWorkspace } from "./workspace-view.js";
import { createWorkspaceState } from "./workspace-model.js";
import { ICON_FIRST_RUN_HIDDEN, ICON_FIRST_RUN_HIDDEN_IDS } from "./toolbar-icon-first-run.generated.js";
import {
  LEGACY_WORKSPACE_TOOLBAR_KEY,
  buttonDisplayStyle,
  createCustomFamily,
  defaultToolbarConfig,
  deleteCustomFamily,
  findToolbarFamily,
  familiesForRail,
  moveButton,
  normalizeToolbarConfig,
  readToolbarConfig,
  renameButton,
  renameCustomFamily,
  resetAllToolbars,
  resetButton,
  resetFamily,
  setButtonStyle,
  setButtonVisible,
  setFamilyRail,
  setFamilyStyle,
  setFamilyVisible,
  setToolbarsLocked,
  toggleSeparator,
  toolbarConfigSignature,
  toolbarConfigStorageKey,
  toolbarWorkspaceKey,
  writeToolbarConfig,
} from "./workspace-toolbar-config.js";
import { openToolbarCustomizeFromMenu, renderToolbarRails } from "./workspace-toolbar-view.js";
import { WORKSPACE_NAVIGATION } from "./workspace-navigation.js";

const RIGHT_FAMILIES = [
  "project-tools", "assign", "edit", "layout", "print", "action",
  "administrator", "bottom-layout", "top-layout", "display", "find", "dictionaries", "publish",
  "standard-reports", "tools", "activity", "critical-check", "schedule",
] as const;

/**
 * CB-62b: Help v26 Ch.2 closes each of its eighteen toolbar sections with whether the toolbar is on screen when
 * the workspace first opens. Six print "By default, this toolbar is not displayed." and twelve print "This
 * toolbar is displayed by default." — Enterprise included (:4939), so nothing in the chapter is silent about it.
 * The test below re-measures that split from the committed corpus and checks every cite, so a drift in the corpus
 * fails here instead of passing a hand-kept count. Kept as [Help section, CUBI family, pages.txt sentence line]
 * in the chapter's own order; an empty family is a section CUBI has no toolbar for.
 *
 * Action is that case. Help's Action toolbar (:4032) is Import, Export, Check In and Check Out, which the registry
 * carries under project-tools and tools, while CUBI's family named "action" holds its own contextual rail toggles
 * (assistant, comments, notebook, record details, suggested actions, help). The chapter's other unmapped sections
 * are Move (:5250, no menu command or shortcut at all) and Enterprise (:4927, one environment in CUBI), and its
 * Standard toolbar (:5631) is the left rail's project family.
 */
const HELP_HIDDEN_SECTIONS: ReadonlyArray<readonly [string, string, number]> = [
  ["Action Toolbar", "", 4034],
  ["Administrator Toolbar", "administrator", 4106],
  ["Dictionaries Toolbar", "dictionaries", 4300],
  ["Find Toolbar", "find", 5039],
  ["Publish Toolbar", "publish", 5475],
  ["Reports Toolbar", "standard-reports", 5520],
];

const HELP_HIDDEN_FAMILY_IDS = HELP_HIDDEN_SECTIONS.map(([, family]) => family).filter(Boolean);

/** Rail markup only paints visible families, so tests about handles or buttons ask for every toolbar on. */
function allFamiliesVisible(config: ReturnType<typeof defaultToolbarConfig>) {
  let next = config;
  for (const family of config.families) {
    if (!family.visible) next = setFamilyVisible(next, family.id, true);
  }
  return next;
}

/**
 * CB-62c put the per-icon half of Help's "Displays by default?" column into the first run, so a test that enumerates
 * buttons has to ask for them on the way the product does - `setButtonVisible`, the same mutation the Add or Remove
 * menu issues - rather than reading a rail that no longer carries every command.
 */
function allButtonsVisible(config: ReturnType<typeof defaultToolbarConfig>) {
  let next = config;
  for (const family of next.families) {
    for (const button of family.buttons) {
      if (!button.visible) next = setButtonVisible(next, family.id, button.id, true);
    }
  }
  return next;
}

/**
 * The one button that starts hidden for a reason this extractor cannot read: Help states the Activity Usage
 * Spreadsheet's default inside the Top Layout prose (`pages.txt:6045-6048`) rather than in the column, and the audited
 * parity table proposes no command for that row, so `help-icon-first-run.mjs` books it as unjoinable and the registry
 * keeps the typed `defaultVisible: false`.
 */
const TYPED_HIDDEN_BUTTONS = new Set(["top.usage-spreadsheet"]);

function memoryStorage(seed: Record<string, string> = {}): PreferenceStorage & { values: Map<string, string> } {
  const values = new Map(Object.entries(seed));
  return {
    values,
    getItem: (key: string) => values.get(key) ?? null,
    setItem: (key: string, value: string) => { values.set(key, value); },
    removeItem: (key: string) => { values.delete(key); },
  };
}

function context(overrides: Partial<ToolbarContext> = {}): ToolbarContext {
  return {
    activeWindow: "schedule",
    locale: "en",
    capabilities: {
      hasWbs: true,
      hasSelectedActivity: true,
      hasMultiSelection: true,
      hasActivities: true,
      hasRelationships: true,
      hasLayout: true,
      canUndoLayout: true,
      canRedoLayout: true,
      groupByWbs: true,
      canAdminister: true,
      canOpenFieldChooser: true,
    },
    ...overrides,
  };
}

test("the right rail registers the eighteen Version 26 toolbar families", () => {
  const right = TOOLBAR_FAMILIES.filter((family) => family.rail === "right");
  assert.deepEqual(right.map((family) => family.id), RIGHT_FAMILIES);
  assert.equal(right.length, 18);
  for (const family of right) {
    assert.ok(family.label.en.trim(), `${family.id} needs an English label`);
    assert.ok(family.label.fa.trim(), `${family.id} needs a Persian label`);
    assert.ok(toolbarCommandsForFamily(family.id).length > 0, `${family.id} must own at least one command`);
  }
});

test("one registry defines every command once with a real target and icon", () => {
  const ids = new Set<string>();
  const knownIcons = new Set<string>(WORKSPACE_ICON_NAMES);
  for (const command of TOOLBAR_COMMANDS) {
    assert.ok(!ids.has(command.id), `duplicate command id ${command.id}`);
    ids.add(command.id);
    assert.ok(knownIcons.has(command.icon), `${command.id} uses an unknown icon ${command.icon}`);
    assert.ok(command.families.length > 0, `${command.id} must belong to a family`);
    for (const family of command.families) {
      assert.ok(TOOLBAR_FAMILY_IDS.includes(family), `${command.id} references missing family ${family}`);
    }
    assert.ok(command.target.kind.length > 0);
  }
  assert.equal(toolbarCommand("does.not.exist"), null);
});

test("defaults include every registry family and every command", () => {
  const config = defaultToolbarConfig();
  assert.equal(config.locked, false);
  assert.deepEqual(config.families.map((family) => family.id), [...TOOLBAR_FAMILY_IDS]);
  assert.equal(familiesForRail(config, "left").length, 6);
  assert.equal(familiesForRail(config, "right").length, 18);
  for (const family of config.families) {
    const hidden = HELP_HIDDEN_FAMILY_IDS.includes(family.id);
    assert.equal(family.visible, !hidden, `${family.id} first-run visibility follows Help (${hidden ? "not displayed" : "displayed"} by default)`);
    assert.equal(family.style, "icon");
    assert.deepEqual(family.buttons.map((button) => button.id), toolbarCommandsForFamily(family.id).map((command) => command.id));
    // CB-62c: the same column printed per button, read by help-icon-first-run.mjs out of the Help text layer.
    for (const button of family.buttons) {
      const derived = ICON_FIRST_RUN_HIDDEN_IDS.includes(button.id);
      const typed = TYPED_HIDDEN_BUTTONS.has(button.id);
      assert.equal(button.visible, !(derived || typed),
        `${family.id}/${button.id} starts ${derived || typed ? "off" : "on"} on the first run`
        + `${derived ? " (Help's per-icon column reads No)" : typed ? " (typed, the column does not cover it)" : ""}`);
    }
  }
  assert.deepEqual(
    config.families.filter((family) => !family.visible).map((family) => family.id).sort(),
    [...HELP_HIDDEN_FAMILY_IDS].sort(),
    "exactly the five mapped Help-hidden toolbars are absent on first run",
  );
});

/**
 * The eighteen Ch.2 sections and the registry family each one governs. Three have no family of their own, and
 * the reason is Help's own text rather than a CUBI gap, so the table states it instead of leaving the absence
 * to be rediscovered.
 */
const HELP_TOOLBAR_SECTIONS: ReadonlyArray<readonly [string, string, string]> = [
  ["Action Toolbar", "", "its Import / Export / Check In / Check Out icons are project-tools and tools commands in CUBI, and the family named action holds CUBI's own rail toggles"],
  ["Administrator Toolbar", "administrator", ""],
  ["Assign Toolbar", "assign", ""],
  ["Bottom Layout Toolbar", "bottom-layout", ""],
  ["Dictionaries Toolbar", "dictionaries", ""],
  ["Display Toolbar", "display", ""],
  ["Edit Toolbar", "edit", ""],
  ["Enterprise Toolbar", "", "CUBI runs one environment, and the rendering test below asserts no rail family is labelled Enterprise"],
  ["Find Toolbar", "find", ""],
  ["Layout Toolbar", "layout", ""],
  ["Move Toolbar", "", "Help gives this toolbar no menu command and no shortcut at all (pages.txt:5270-5271), and CUBI's hierarchy moves are planning commands"],
  ["Print Toolbar", "print", ""],
  ["Project Toolbar", "project-tools", ""],
  ["Publish Toolbar", "publish", ""],
  ["Reports Toolbar", "standard-reports", ""],
  ["Standard Toolbar", "", "its five File-menu icons (New :5638, Open :5657, Close All :5673, Commit :5684, Refresh :5687) are the left rail's project family in CUBI"],
  ["Tools Toolbar", "tools", ""],
  ["Top Layout Toolbar", "top-layout", ""],
];

test("Help v26 Ch.2's prose, not a constant, decides which toolbars are on screen", () => {
  const corpus = new URL("../../../docs/reference/help/engineering-v26/pages.txt", import.meta.url);
  const pages = readFileSync(corpus, "utf8").replace(/\r\n/g, "\n").split("\n");
  const heading = /^([A-Z][A-Za-z &/,'-]{2,60} Toolbar)(?: \(P6[^)]*\))?$/;
  const sections: Array<{ name: string; line: number }> = [];
  pages.forEach((line, index) => {
    const match = heading.exec(line);
    if (match) sections.push({ name: match[1].trim(), line: index + 1 });
  });
  assert.deepEqual(
    sections.map((section) => section.name),
    HELP_TOOLBAR_SECTIONS.map(([name]) => name),
    `Chapter 2 prints these eighteen toolbar sections, in this order (${corpus.pathname})`,
  );

  // Each sentence sits in the section's opening prose. Administrator's wraps and the corpus glues the next
  // sentence to it ("displayed.The", :4106-4107), so the match runs over a whitespace-normalised join while the
  // citation stays on the line the sentence begins on.
  const notShown = /By default, this toolbar is\s+not\s+displayed/g;
  const shown = /[Tt]his toolbar is displayed by default/g;
  const hiddenSections: Array<[string, number]> = [];
  const beginLines = new Map<string, number>();
  for (const section of sections) {
    const window = pages.slice(section.line - 1, section.line + 13);
    const joined = window.join(" ").replace(/\s+/g, " ");
    const notCount = (joined.match(notShown) ?? []).length;
    const shownCount = (joined.match(shown) ?? []).length;
    assert.equal(notCount + shownCount, 1, `${section.name} (:${section.line}) must print exactly one first-run sentence, saw not=${notCount} displayed=${shownCount}`);
    if (!notCount) continue;
    const begin = window.findIndex((line) => line.includes("By default, this toolbar is"));
    assert.ok(begin >= 0, `${section.name} prints the sentence inside a wrapped line only`);
    hiddenSections.push([section.name, section.line + begin]);
    beginLines.set(section.name, section.line + begin);
  }
  assert.deepEqual(
    hiddenSections.map(([name]) => name).sort(),
    HELP_HIDDEN_SECTIONS.map(([name]) => name).sort(),
    "exactly six Ch.2 sections print \"By default, this toolbar is not displayed.\"",
  );
  for (const [name, family, line] of HELP_HIDDEN_SECTIONS) {
    assert.equal(beginLines.get(name), line, `the pages.txt cite for ${name} drifted from the corpus`);
    if (!family) continue;
    assert.ok(TOOLBAR_FAMILIES.some((candidate) => candidate.id === family), `${name} maps to the ${family} family, which the registry must define`);
  }

  const flagged = TOOLBAR_FAMILIES.filter((family) => family.defaultVisible === false).map((family) => family.id);
  assert.deepEqual(
    flagged.sort(),
    [...HELP_HIDDEN_FAMILY_IDS].sort(),
    "the registry flags defaultVisible: false on exactly the mapped families the corpus says are absent on first run",
  );
  // The one section whose sentence CUBI does not follow, stated rather than left to rot: its toolbar is not the
  // family that shares its name (see the HELP_HIDDEN_SECTIONS note), so hiding the family would remove working
  // controls instead of matching Help.
  assert.equal(findToolbarFamily(defaultToolbarConfig(), "action")?.visible, true, "CUBI's contextual rail toggles stay on screen even though Help's Action toolbar is absent by default");

  const config = defaultToolbarConfig();
  const familyOf = new Map(HELP_TOOLBAR_SECTIONS.map(([name, family]) => [name, family]));
  assert.deepEqual(
    config.families.filter((family) => !family.visible).map((family) => family.id).sort(),
    HELP_TOOLBAR_SECTIONS.filter(([name]) => beginLines.get(name) && familyOf.get(name)).map(([, family]) => family).sort(),
    "the default document hides each mapped family and only those",
  );
  for (const section of sections) {
    const family = familyOf.get(section.name);
    if (!family) continue;
    const state = config.families.find((candidate) => candidate.id === family);
    assert.ok(state, `${section.name} names the ${family} family, which the registry must define`);
    if (section.name === "Action Toolbar") continue;
    assert.equal(state.visible, !beginLines.get(section.name), `${section.name} first-run visibility follows its Ch.2 sentence`);
  }
});

test("the first-run rails paint thirteen right families and none of the five mapped toolbars Help hides", () => {
  const container = {};
  const session = { config: defaultToolbarConfig(), context: context(), translate: (english: string) => english, onChange: () => {}, direction: "ltr" as const };
  const markup = renderToolbarRails(container as HTMLElement, session);
  assert.equal((markup.left.match(/data-tool-family="/g) ?? []).length, 6, "the left rail is unaffected by Ch.2's first-run prose");
  assert.equal((markup.right.match(/data-tool-family="/g) ?? []).length, 13, "the right rail paints the toolbars Ch.2 displays by default");
  for (const familyId of HELP_HIDDEN_FAMILY_IDS) {
    assert.doesNotMatch(markup.right, new RegExp(`data-tool-family="${familyId}"`), `${familyId} is absent from a first-run rail`);
  }
  for (const id of RIGHT_FAMILIES) {
    if (HELP_HIDDEN_FAMILY_IDS.includes(id)) continue;
    assert.match(markup.right, new RegExp(`data-tool-family="${id}"`), `${id} is on screen on the first run`);
  }
});

/**
 * CB-62c: Help v26 Ch.2 prints "Displays by default?" per icon as well as per toolbar, and eleven of those cells read
 * "No" against a command this registry carries (`icon-first-run.tsv`, generated by help-icon-first-run.mjs from
 * pages.txt). The list is what the extractor could join to a real rail id; the rail has to agree with it, a family
 * being shown must not be enough to paint one, and Reset has to return the icon to Help's answer rather than to "on".
 */
test("the eleven icons whose Help cell reads No are off the first run and return only through Add or Remove", () => {
  const rx = (id: string) => new RegExp(`data-tool-command-id="${id.replace(/\./g, "\\.")}"`);
  assert.equal(ICON_FIRST_RUN_HIDDEN.length, 11, "the extractor's hidden list moved; re-derive it rather than editing here");
  const session = {
    context: context(), translate: (english: string) => english, onChange: () => {}, direction: "ltr" as const,
  };

  const first = renderToolbarRails({} as HTMLElement, { ...session, config: defaultToolbarConfig() });
  const rail = first.left + first.right;
  for (const cite of ICON_FIRST_RUN_HIDDEN) {
    assert.ok(toolbarCommand(cite.command), `${cite.command} is not in the registry, so the derived default is stale`);
    assert.doesNotMatch(rail, rx(cite.command),
      `${cite.toolbar} > ${cite.menuPath} (pages.txt:${cite.line}, printed page ${cite.page}) is Help-hidden on first run`);
  }

  // The Administrator toolbar is itself off on the first run, so the three admin icons need a stronger read: showing
  // the toolbar must not be the same decision as showing the icon.
  const adminIds = ICON_FIRST_RUN_HIDDEN.filter((cite) => cite.toolbar === "Action Toolbar").map((cite) => cite.command);
  assert.equal(adminIds.length, 3, "the admin icons are the Action Toolbar rows");
  const shown = renderToolbarRails({} as HTMLElement,
    { ...session, config: setFamilyVisible(defaultToolbarConfig(), "administrator", true) }).right;
  for (const id of adminIds) {
    assert.match(shown, /data-tool-family="administrator"/, "the family the reveal below needs is on screen");
    assert.doesNotMatch(shown, rx(id), `${id} stays off until the icon itself is added`);
  }

  // Add or Remove Buttons issues setButtonVisible; the icon then carries its real desktop command, not a placeholder.
  let revealed = setFamilyVisible(defaultToolbarConfig(), "administrator", true);
  for (const id of adminIds) revealed = setButtonVisible(revealed, "administrator", id, true);
  const markup = renderToolbarRails({} as HTMLElement, { ...session, config: revealed }).right;
  for (const id of adminIds) {
    assert.match(markup, new RegExp(`<button[^>]*data-tool-command-id="${id.replace(/\./g, "\\.")}"[^>]*data-desktop-command=`),
      `${id} reaches its window once the user adds it`);
  }

  // Reset Toolbar restores Help's answer for the icon, not the fact that the user had just shown it.
  const reset = resetFamily(revealed, "administrator");
  for (const id of adminIds) {
    assert.equal(findToolbarFamily(reset, "administrator")?.buttons.find((button) => button.id === id)?.visible, false,
      `${id} returns to Help's "No" when its toolbar is reset`);
  }
  // Per-icon Reset has to restore Help's answer too. A resetButton that hardcoded `visible: true` - which is what it
  // did before CB-62 - passes every other test in this file and fails here.
  const visibleBefore = findToolbarFamily(revealed, "administrator")?.buttons.find((b) => b.id === "enterprise.users")?.visible;
  const afterReset = resetButton(revealed, "administrator", "enterprise.users");
  assert.equal(visibleBefore, true, "the reveal above has to have shown the icon for this claim to mean anything");
  assert.equal(findToolbarFamily(afterReset, "administrator")?.buttons.find((b) => b.id === "enterprise.users")?.visible,
    false, "per-icon Reset returns the icon to Help's \"No\", not to shown");
});

test("a stored choice outranks Help's first-run default, and Reset All restores the default", () => {
  const shown = setFamilyVisible(defaultToolbarConfig(), "administrator", true);
  const normalized = normalizeToolbarConfig(shown);
  assert.equal(findToolbarFamily(normalized, "administrator")?.visible, true, "normalizeToolbarConfig must not re-hide what the user showed");
  const storage = memoryStorage();
  writeToolbarConfig("u1", toolbarWorkspaceKey("p1"), shown, storage);
  assert.equal(readToolbarConfig("u1", toolbarWorkspaceKey("p1"), storage).families.find((family) => family.id === "administrator")?.visible, true, "the round trip keeps the shown Administrator toolbar");

  const hiddenAgain = resetAllToolbars(normalized);
  assert.equal(findToolbarFamily(hiddenAgain, "administrator")?.visible, false, "Reset All Toolbars returns to Help's first run");
  assert.deepEqual(hiddenAgain.families.filter((family) => !family.visible).map((family) => family.id).sort(), [...HELP_HIDDEN_FAMILY_IDS].sort());

  // Per-toolbar Reset inside the Customize dialog leaves the displayed/hidden choice alone: the user is
  // restoring the icons on a toolbar they already decided to show.
  const resetOne = resetFamily(shown, "administrator");
  assert.equal(findToolbarFamily(resetOne, "administrator")?.visible, true, "resetting a family's content keeps it on screen");
});

test("family visibility, button visibility and ordering are independent", () => {
  let config = defaultToolbarConfig();
  config = setFamilyVisible(config, "schedule", false);
  assert.equal(findToolbarFamily(config, "schedule")?.visible, false);

  config = setButtonVisible(config, "layout", "layout.open", false);
  assert.equal(findToolbarFamily(config, "layout")?.buttons.find((button) => button.id === "layout.open")?.visible, false);
  config = setButtonVisible(config, "layout", "layout.open", true);
  assert.equal(findToolbarFamily(config, "layout")?.buttons.find((button) => button.id === "layout.open")?.visible, true);

  config = moveButton(config, "layout.open", "layout", "layout", 0);
  assert.equal(findToolbarFamily(config, "layout")?.buttons[0].id, "layout.open");

  config = setFamilyStyle(config, "layout", "both");
  assert.equal(findToolbarFamily(config, "layout")?.style, "both");
  config = setToolbarsLocked(config, true);
  assert.equal(config.locked, true);
});

test("a command moves between families and between rails without duplication", () => {
  let config = defaultToolbarConfig();
  // layout.open is registered for the Layout family, which also lives on the
  // right rail; a custom toolbar accepts any registered command.
  const created = createCustomFamily(config, "My checks");
  config = created.config;
  assert.equal(findToolbarFamily(config, created.familyId)?.rail, "floating");

  config = moveButton(config, "layout.open", "layout", created.familyId, 0);
  assert.equal(findToolbarFamily(config, "layout")?.buttons.find((button) => button.id === "layout.open")?.visible, false);
  assert.deepEqual(findToolbarFamily(config, created.familyId)?.buttons.map((button) => button.id), ["layout.open"]);
  config = setButtonVisible(config, created.familyId, "print.print", true);
  assert.deepEqual(findToolbarFamily(config, created.familyId)?.buttons.map((button) => button.id), ["layout.open", "print.print"]);
  config = setButtonVisible(config, created.familyId, "print.print", false);
  assert.equal(findToolbarFamily(config, created.familyId)?.buttons.find((button) => button.id === "print.print")?.visible, false);
  assert.equal(config.families.filter((family) => family.buttons.some((button) => button.id === "layout.open" && button.visible)).length, 1);
  // Normalizing a persisted configuration must not resurrect the moved button.
  const normalized = normalizeToolbarConfig(JSON.parse(JSON.stringify(config)));
  assert.equal(findToolbarFamily(normalized, "layout")?.buttons.find((button) => button.id === "layout.open")?.visible, false);

  // A predefined family rejects a command it does not support.
  const untouched = moveButton(config, "layout.open", created.familyId, "print", 0);
  assert.equal(untouched, config);

  config = setFamilyRail(config, "print", "left", 0);
  assert.equal(findToolbarFamily(config, "print")?.rail, "left");
  assert.equal(familiesForRail(config, "left")[0].id, "print");
  assert.equal(familiesForRail(config, "right").some((family) => family.id === "print"), false);
});

test("per-toolbar and global reset restore the predefined toolbars and leave custom ones alone", () => {
  let config = defaultToolbarConfig();
  config = setFamilyVisible(config, "print", false);
  config = setButtonVisible(config, "print", "print.print", false);
  config = toggleSeparator(config, "print", "print.print");
  config = resetFamily(config, "print");
  assert.equal(findToolbarFamily(config, "print")?.visible, false);
  assert.equal(findToolbarFamily(config, "print")?.buttons.find((button) => button.id === "print.print")?.visible, true);
  assert.deepEqual(findToolbarFamily(config, "print")?.separators, []);

  const created = createCustomFamily(config, "My checks");
  config = moveButton(created.config, "print.print", "print", created.familyId, 0);
  // The user hid the custom toolbar before resetting everything.
  config = setFamilyVisible(config, created.familyId, false);
  config = resetAllToolbars(config);
  assert.equal(findToolbarFamily(config, "print")?.visible, true);
  assert.equal(findToolbarFamily(config, "schedule")?.rail, "right");
  const custom = findToolbarFamily(config, created.familyId);
  assert.ok(custom, "reset preserves the custom toolbar definition");
  assert.equal(custom?.custom, true);
  // Help says a custom toolbar is not reset, so the button moved into it survives and the hidden state
  // survives with it. Both assertions fail against the previous shape, which emptied and re-showed it.
  assert.deepEqual(custom?.buttons.map((button) => button.id), ["print.print"],
    "Reset All emptied a custom toolbar, which Help says it must not touch");
  assert.equal(custom?.visible, false, "Reset All displayed a custom toolbar the user had hidden");
  assert.equal(findToolbarFamily(config, "print")?.buttons.find((button) => button.id === "print.print")?.visible, true, "the predefined family did not come back with its own buttons");
  assert.equal(config.locked, false);

  config = renameCustomFamily(config, created.familyId, "Renamed");
  assert.equal(findToolbarFamily(config, created.familyId)?.name, "Renamed");
  config = deleteCustomFamily(config, created.familyId);
  assert.equal(findToolbarFamily(config, created.familyId), undefined);
});

test("configuration is persisted per user and per project and never mixes workspaces", () => {
  const storage = memoryStorage();
  const projectA = toolbarWorkspaceKey("project-a");
  const projectB = toolbarWorkspaceKey("project-b");
  assert.notEqual(projectA, projectB);

  let config = defaultToolbarConfig();
  config = setFamilyVisible(config, "print", false);
  writeToolbarConfig("user@example.com", projectA, config, storage);

  const readA = readToolbarConfig("user@example.com", projectA, storage);
  assert.equal(findToolbarFamily(readA, "print")?.visible, false);
  const readB = readToolbarConfig("user@example.com", projectB, storage);
  assert.equal(findToolbarFamily(readB, "print")?.visible, true, "another project keeps the default");

  const otherUser = readToolbarConfig("other@example.com", projectA, storage);
  assert.equal(findToolbarFamily(otherUser, "print")?.visible, true, "another user keeps the default");

  const key = toolbarConfigStorageKey("user@example.com");
  const document = JSON.parse(storage.values.get(key) ?? "{}");
  assert.equal(document.version, 2);
  assert.ok(document.workspaces[projectA]);
  assert.ok(!JSON.stringify(document).includes("activityId"), "toolbar preferences must not store project data");
});

test("the pre-rail hidden-group preference migrates once into the versioned document", () => {
  const storage = memoryStorage({
    [`${LEGACY_WORKSPACE_TOOLBAR_KEY}:migrated%40example.com`]: JSON.stringify(["reports", "tools"]),
  });
  const config = readToolbarConfig("migrated@example.com", toolbarWorkspaceKey("p1"), storage);
  assert.equal(findToolbarFamily(config, "standard-reports")?.visible, false);
  assert.equal(findToolbarFamily(config, "tools")?.visible, false);
  assert.equal(findToolbarFamily(config, "navigation")?.visible, true);
  assert.ok(storage.values.get(toolbarConfigStorageKey("migrated@example.com"))?.includes('"version":2'));

  const second = readToolbarConfig("migrated@example.com", toolbarWorkspaceKey("p1"), storage);
  assert.equal(findToolbarFamily(second, "standard-reports")?.visible, false);
});

test("a malformed preference falls back to complete defaults instead of an empty rail", () => {
  const storage = memoryStorage({
    [toolbarConfigStorageKey("bad@example.com")]: "{not json",
  });
  const config = readToolbarConfig("bad@example.com", "project:x", storage);
  assert.equal(config.families.length, TOOLBAR_FAMILIES.length);
  assert.equal(normalizeToolbarConfig({ families: [{ id: "unknown" }] }).families.length, TOOLBAR_FAMILIES.length);
});

test("a stored preference naming a retired command degrades without losing the family", () => {
  // CB-34 removed the invented enterprise.currencies rail row. A user who saved a toolbar
  // while it existed must not lose the administrator family, its other buttons, or the
  // Help-documented Currencies row: workspace-toolbar-config.ts:104 drops any id the registry
  // no longer defines, and :132-139 re-adds every current command with its default visibility.
  const stored = normalizeToolbarConfig({
    families: [{
      id: "administrator",
      buttons: [
        { id: "enterprise.currencies", visible: true },
        { id: "admin.currencies", visible: true },
        { id: "enterprise.users", visible: true },
      ],
      separators: ["enterprise.currencies"],
    }],
  });
  const family = stored.families.find((entry) => entry.id === "administrator");
  assert.ok(family, "the administrator family survives");
  const ids = family.buttons.map((button) => button.id);
  assert.ok(!ids.includes("enterprise.currencies"), "the retired id is dropped");
  assert.ok(!family.separators.includes("enterprise.currencies"), "its separator reference goes too");
  assert.ok(ids.includes("admin.currencies"), "Help's Currencies row is still there");
  // Normalisation keeps the user's stored order and appends the rest, so the invariant is
  // the set of ids, not their sequence.
  assert.deepEqual([...ids].sort(), toolbarCommandsForFamily("administrator").map((command) => command.id).sort());
});

test("disabled commands expose a reason and administrator commands respect the role", () => {
  const permissions = toolbarCommand("admin.permissions");
  assert.ok(permissions);
  assert.ok(toolbarCommandDisabledReason(permissions, context({ capabilities: { ...context().capabilities, canAdminister: false } })));
  assert.equal(toolbarCommandDisabledReason(permissions, context()), null);

  // G57530-01 pp. 73-76: the Users rail button reaches the shipped account window,
  // so it is enabled for an administrator and disabled for everyone else.
  const users = toolbarCommand("enterprise.users");
  assert.ok(users);
  assert.equal(toolbarCommandDisabledReason(users, context()), null, "Users is still disabled for an administrator");
  assert.deepEqual(users.target, { kind: "command", command: "admin.users" });
  assert.ok(
    toolbarCommandDisabledReason(users, context({ capabilities: { ...context().capabilities, canAdminister: false } })),
    "a non-administrator must not be able to run the users command",
  );

  // Chapter 2 audit: Baselines and Security Profiles are not missing services. The Cost
  // page stores and captures baselines, and the Permission Matrix tab is the shipped
  // security surface, so both rail commands are enabled and reach those targets.
  const baselines = toolbarCommand("project.baselines");
  assert.ok(baselines);
  assert.equal(toolbarCommandDisabledReason(baselines, context()), null, "Baselines is still disabled");
  assert.deepEqual(baselines.target, { kind: "window", window: "cost" });

  const security = toolbarCommand("enterprise.security");
  assert.ok(security);
  assert.equal(toolbarCommandDisabledReason(security, context()), null, "Security Profiles is still disabled");
  assert.deepEqual(security.target, { kind: "command", command: "admin.permissions" });
  assert.ok(
    toolbarCommandDisabledReason(security, context({ capabilities: { ...context().capabilities, canAdminister: false } })),
    "a non-administrator must not be able to run the security command",
  );

  // The UDF definition editor now exists on the Administration window's User
  // Defined Fields tab, so the dictionary rail command opens that surface instead
  // of staying disabled; the role gate still applies.
  const udfs = toolbarCommand("enterprise.udfs");
  assert.ok(udfs);
  assert.equal(toolbarCommandDisabledReason(udfs, context()), null, "UDF definitions is still disabled");
  assert.deepEqual(udfs.target, { kind: "command", command: "admin.udfs" });
  assert.ok(
    toolbarCommandDisabledReason(udfs, context({ capabilities: { ...context().capabilities, canAdminister: false } })),
    "a non-administrator must not be able to open the UDF definitions",
  );

  // Audit History is not a missing surface either: the Administration window
  // renders the project's audit trail from GET /api/projects/<id>/audit, so the
  // rail button runs the same command the Admin menu row uses. The role gate stays.
  const audit = toolbarCommand("enterprise.audit");
  assert.ok(audit);
  assert.equal(toolbarCommandDisabledReason(audit, context()), null, "Audit History is still disabled");
  assert.deepEqual(audit.target, { kind: "command", command: "admin.audit" });
  assert.ok(
    toolbarCommandDisabledReason(audit, context({ capabilities: { ...context().capabilities, canAdminister: false } })),
    "a non-administrator must not be able to open the audit history",
  );

  // Page Setup is the same class: the dialog writes the @page rules the browser's
  // print pass reads, so the Print rail runs it instead of sitting disabled.
  const pageSetup = toolbarCommand("print.page-setup");
  assert.ok(pageSetup);
  assert.equal(toolbarCommandDisabledReason(pageSetup, context()), null, "Page Setup is still disabled");
  assert.deepEqual(pageSetup.target, { kind: "command", command: "dialog.page-setup" });

  // Help p.66 also lists Print Setup on this toolbar. P6 opens the operating
  // system's printer dialog there, which is the browser print sheet file.print
  // already reaches, so the row runs the existing path instead of being disabled.
  const printSetup = toolbarCommand("print.print-setup");
  assert.ok(printSetup, "the Print rail has no Print Setup command");
  assert.equal(toolbarCommandDisabledReason(printSetup, context()), null, "Print Setup is still disabled");
  assert.deepEqual(printSetup.target, { kind: "command", command: "file.print" });

  // Help p.68 Project > Set Default Project acts on the browser's own per-user
  // register, which is a real effect, so the Project rail runs the command instead
  // of sitting disabled with a "no default field" reason.
  const setDefault = toolbarCommand("project.set-default");
  assert.ok(setDefault, "the Project rail has no Set Default Project command");
  assert.equal(
    toolbarCommandDisabledReason(setDefault, context()),
    null,
    "Set Default Project is still disabled while the preference writes succeed",
  );
  assert.deepEqual(setDefault.target, { kind: "command", command: "project.set-default" });

  // CB-43: Help's Ch.2 Tools toolbar table (engineering-v26 pages.txt:5916-5926, whose page footer sits at :5969 =
  // printed p.77 of 93) lists a Store Period Performance button: "Opens the Store Period Performance dialog box. In
  // this dialog box, you can store past period actuals for any open project in defined financial periods." The
  // command, its Alt-T, O chord (pages.txt:2183) and the Tools menu row shipped first, so this asserts the rail button
  // exists now and runs the very command those two run (main.ts:3959) instead of a second implementation of its own.
  const periodPerformance = toolbarCommand("tools.period-performance");
  assert.ok(periodPerformance, "the Tools rail has no Store Period Performance command");
  assert.deepEqual(
    periodPerformance.target,
    { kind: "command", command: "tools.period-performance" },
    "the toolbar button must run the command the menu row and the chord already run",
  );
  assert.equal(periodPerformance.label.en, "Store Period Performance", "the button carries Help's leaf name");
  assert.ok(periodPerformance.label.fa.trim(), "the button needs a Persian label");
  assert.ok(periodPerformance.families.includes("tools"), "Help puts this button on the Tools toolbar");
  for (const activeWindow of ["schedule", "progress", "settings", "reports", "project"] as const) {
    assert.equal(
      toolbarCommandDisabledReason(periodPerformance, context({ activeWindow })),
      null,
      `the command activates a window rather than acting on the one in view, so ${activeWindow} cannot disable it`,
    );
  }

  const edit = toolbarCommand("edit.fill-down");
  assert.ok(edit);
  assert.ok(toolbarCommandDisabledReason(edit, context()));

  const addActivity = toolbarCommand("planning.add-activity");
  assert.ok(addActivity);
  const noWbs = context({
    capabilities: { ...context().capabilities, hasWbs: false },
  });
  assert.ok(toolbarCommandDisabledReason(addActivity, noWbs));
});

test("a command shown outside the window it can act on explains why", () => {
  // Every registry command may be placed on the right rail, which is visible
  // in every window. A command that only works in specific windows must carry
  // a reason when the active window is outside that set, otherwise the button
  // is a decorative control that silently does nothing.
  const windows: Array<ToolbarContext["activeWindow"]> = [
    "settings", "reports", "project", "resources", "progress", "documents",
  ];
  for (const command of TOOLBAR_COMMANDS) {
    if (!command.windows) continue;
    for (const activeWindow of windows) {
      if (command.windows.includes(activeWindow)) continue;
      const reason = toolbarCommandDisabledReason(command, context({ activeWindow }));
      assert.ok(reason, `${command.id} is enabled in ${activeWindow} where it cannot act`);
    }
  }
});

test("every enabled rail action and dialog command reaches a real dispatcher", async () => {
  const { readFileSync } = await import("node:fs");
  const source = readFileSync(new URL("./main.ts", import.meta.url), "utf8");
  // `navigation` is the one rail action the workspace renderer owns; the rest
  // run from the workspace dispatcher in main.ts.
  const viewHandled = new Set(["navigation"]);
  for (const command of TOOLBAR_COMMANDS) {
    if (command.target.kind !== "rail") continue;
    const action = command.target.action;
    if (viewHandled.has(action)) continue;
    assert.match(source, new RegExp(`case "${action}":`), `rail action ${action} has no handler`);
  }
  assert.match(source, /case "comments":\s*\n\s*openWorkspaceComments\(container\)/);
  // Rail buttons live outside the desktop host, so the shell's click router
  // never sees their dialog commands; main must route them explicitly.
  assert.match(source, /command\.startsWith\("dialog\."\)/);
  assert.match(source, /openDesktopDialog\(desktopHost, command\.slice\("dialog\."\.length\)/);
});

test("the navigation family reaches all twenty-one workspace windows", () => {
  const targets = toolbarCommandsForFamily("navigation")
    .filter((command) => command.target.kind === "window")
    .map((command) => (command.target as { window: string }).window);
  const expected = WORKSPACE_NAVIGATION.map((item) => item.key);
  assert.equal(new Set(targets).size, targets.length, "a window is registered twice");
  assert.deepEqual([...targets].sort(), [...expected].sort());
});

test("every toolbar command either reaches a dispatcher or is honestly disabled", async () => {
  const { readFileSync } = await import("node:fs");
  const source = readFileSync(new URL("./main.ts", import.meta.url), "utf8");
  const windows = WORKSPACE_NAVIGATION.map((item) => item.key);
  const maxCapabilities = {
    hasWbs: true,
    hasSelectedActivity: true,
    hasMultiSelection: true,
    hasActivities: true,
    hasRelationships: true,
    hasLayout: true,
    canUndoLayout: true,
    canRedoLayout: true,
    groupByWbs: true,
    canAdminister: true,
    canOpenFieldChooser: true,
  };
  const enabledSomewhere = (command: (typeof TOOLBAR_COMMANDS)[number]): boolean =>
    windows.some((activeWindow) => toolbarCommandDisabledReason(command, {
      activeWindow,
      locale: "en",
      capabilities: maxCapabilities,
      detailsVisible: true,
      ganttVisible: true,
      lineNumbers: true,
    }) === null);

  for (const command of TOOLBAR_COMMANDS) {
    if (command.target.kind === "window") {
      assert.ok(windows.includes(command.target.window), `${command.id} targets unknown window ${command.target.window}`);
      continue;
    }
    if (command.target.kind === "rail" || command.target.kind === "fullscreen") continue;
    if (command.target.kind === "none") {
      // A row with no behaviour is only honest while it really cannot be clicked anywhere.
      assert.ok(!enabledSomewhere(command), `${command.id} carries no target but is enabled in some window, so it paints a button that does nothing`);
      continue;
    }
    const target = command.target.command;
    if (target.startsWith("dialog.")) {
      // main.ts routes every dialog.* command to the shared dialog surface.
      assert.match(source, /command\.startsWith\("dialog\."\)/, "dialog routing is missing");
      continue;
    }
    if (!enabledSomewhere(command)) continue;
    assert.match(
      source,
      new RegExp(`case "${target.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}":`),
      `${command.id} → ${target} is enabled somewhere but has no dispatcher`,
    );
  }
});

test("a command with no behaviour carries no stand-in target and paints no dispatch attribute", () => {
  // TB-FUNC-03: four rows named the nearest working command as their target while sitting
  // permanently disabled - Fill Down named Select All, both Publish rows named Print, Additional
  // Activities View named Refresh. Nothing could fire them, because targetAttributes emits no
  // data-desktop-command for a disabled button, but the table asserted a false equivalence (Fill
  // Down *is* Select All) and the dispatcher test above deliberately skips a row that is never
  // enabled, so the first commit to soften one `always(...)` reason would have lit a control that
  // runs something else. They now carry the `{ kind: "none" }` state, which no dispatcher can read.
  const standIns = ["project.additional-activities", "edit.fill-down", "publish.pdf", "publish.excel"];
  const session = {
    config: allButtonsVisible(allFamiliesVisible(defaultToolbarConfig())),
    context: context(),
    translate: (english: string) => english,
    onChange: () => {},
    direction: "ltr" as const,
  };
  const markup = renderToolbarRails({} as HTMLElement, session).right;
  for (const id of standIns) {
    const command = toolbarCommand(id);
    assert.ok(command, `${id} left the registry`);
    assert.deepEqual(command.target, { kind: "none" }, `${id} carries a stand-in target again`);
    const button = new RegExp(`<button[^>]*data-tool-command-id="${id}"[^>]*>`).exec(markup)?.[0] ?? "";
    assert.ok(button, `${id} is not on the rail the test renders`);
    assert.match(button, /data-tool-disabled="true"/, `${id} paints as clickable without a target`);
    assert.doesNotMatch(button, /data-desktop-command=|data-desktop-window=|data-rail-action=|data-fullscreen-toggle=/, `${id} still ships a dispatch attribute`);
  }
});

test("a rail button that names a window reaches the canonical activation", async () => {
  const { readFileSync } = await import("node:fs");
  const view = readFileSync(new URL("./workspace-view.ts", import.meta.url), "utf8");
  const main = readFileSync(new URL("./main.ts", import.meta.url), "utf8");
  // The rails render outside the desktop host, so the shell router cannot see
  // their window targets. The view must delegate them and main must hand them
  // to the same activateWindow the menus, tabs and hot keys use.
  assert.match(view, /\[data-desktop-window\]/, "rail window targets are not delegated");
  assert.match(view, /options\.onDesktopWindow\?\.\(target\.dataset\.desktopWindow/, "no window delegation from the rail");
  assert.match(main, /onDesktopWindow: \(menu\) => activateWindow\(menu\)/, "window delegation bypasses the canonical activation");
  // Every window-target command names a window the shell can actually open.
  const windows = WORKSPACE_NAVIGATION.map((item) => item.key);
  for (const command of TOOLBAR_COMMANDS.filter((item) => item.target.kind === "window")) {
    assert.ok(windows.includes((command.target as { window: string }).window as never), `${command.id} targets an unopenable window`);
  }
});

test("rendering exposes both rails, every family and its Add or Remove control", () => {
  const container = {};
  const session = {
    // CB-62b: five families start hidden, and CB-62c eleven icons do, because Help's Ch.2 says so; the rail paints
    // only what is on. This test is about family and button coverage, so it asks for all of them on - through the
    // same setFamilyVisible/setButtonVisible mutations the Customize dialog makes. The first-run markup is its own
    // pair of tests.
    config: allButtonsVisible(allFamiliesVisible(defaultToolbarConfig())),
    context: context(),
    translate: (english: string) => english,
    onChange: () => {},
    direction: "ltr" as const,
  };
  const markup = renderToolbarRails(container as HTMLElement, session);
  assert.equal((markup.left.match(/data-tool-family="/g) ?? []).length, 6);
  assert.equal((markup.right.match(/data-tool-family="/g) ?? []).length, 18);
  assert.match(markup.right, /data-tool-family="top-layout"/);
  assert.match(markup.right, /data-tool-family="critical-check"/);
  assert.match(markup.right, /data-tool-family="schedule"/);
  assert.doesNotMatch(markup.right, /data-tool-family="enterprise"/, "the Engineering rail has no Enterprise environment family");
  assert.doesNotMatch(markup.right, /aria-label="Enterprise"/, "no rail family is labelled Enterprise");
  assert.match(markup.left, /data-tool-add-remove/);
  assert.match(markup.right, /data-tool-add-remove/);
  assert.match(markup.left, /cp-tool-rail-menu/);
  assert.match(markup.right, /cp-tool-rail-menu/);

  // G57530-01 pp. 73-76: Users shipped as the Administration window's account tab,
  // so the rail button carries that command instead of a disabled placeholder.
  assert.match(markup.right, /<button[^>]*data-tool-command-id="enterprise\.users"[^>]*data-desktop-command="admin\.users"[^>]*>/);
  assert.doesNotMatch(markup.right, /<button[^>]*data-tool-command-id="enterprise\.users"[^>]*data-tool-disabled="true"/);
  // Commands still without a server contract keep their label but carry no target
  // attribute, so a click cannot fire a command that is not available.
  // CB-34 moved this example off enterprise.currencies: the currency dictionary ships
  // (administration_api.py:462-582, project_lifecycle_routes.py:7372 GET and :7392 POST,
  // tests/test_admin_currencies_v26.py), so that row was a lie rather than an illustration.
  // CB-36 moves it off the code dictionaries for the same reason. `p6_code_definition`
  // stores a free-text subject_area (`subject_area: str` at p6_code_repository.py:33,
  // NOT NULL at :78, indexed at :83) and the deployed POST forwards whatever area the
  // client names
  // (project_lifecycle_routes.py:9825), so Help's Resource Codes and Project Codes
  // windows (engineering-v26 pages.txt:3535-3543, :3564-3575) address a contract that
  // exists; both rows now carry their dialog command and neither is greyed.
  for (const row of ["resource-codes", "project-codes"]) {
    assert.match(
      markup.right,
      new RegExp(`<button[^>]*data-tool-command-id="dict\\.${row}"[^>]*data-desktop-command="dialog\\.${row}"[^>]*>`),
      `Dictionaries > ${row} reaches Help's window`,
    );
    assert.doesNotMatch(
      markup.right,
      new RegExp(`<button[^>]*data-tool-command-id="dict\\.${row}"[^>]*data-tool-disabled="true"`),
      `Dictionaries > ${row} is no longer denied`,
    );
  }
  // Help v26 documents one Currencies command - "choose Admin, Currencies"
  // (pages.txt:30247-30249, the Action Toolbar row at :4148, Alt-A, C at :2204) - and the rail
  // reaches it through the Administration window's currency tab, so the row is enabled, carries
  // that desktop command, and no second Currencies button exists in the family.
  assert.match(markup.right, /<button[^>]*data-tool-command-id="admin\.currencies"[^>]*data-desktop-command="admin\.currencies"[^>]*>/);
  assert.doesNotMatch(markup.right, /<button[^>]*data-tool-command-id="admin\.currencies"[^>]*data-tool-disabled="true"/);
  assert.doesNotMatch(markup.right, /data-tool-command-id="enterprise\.currencies"/, "the invented duplicate is gone; Help has one Currencies row");
  // Counted on the command attribute rather than the label text, which the rail renders
  // through a localised span: one currencies row in both rails is the invariant.
  assert.equal(
    (markup.right.concat(markup.left).match(/data-tool-command-id="[a-z.]*currencies"/g) ?? []).length,
    1,
    "one Currencies row in the rail",
  );
});

// WS-003 — Help v26 Ch.2 "Top Layout Toolbar": engineering-v26 pages.txt:6005-6080, printed pp.78-79 of 93
// (the page footers that close the range sit at :6034 and :6096). The family follows the Bottom Layout toolbar
// because the corpus prints "Bottom Layout Toolbar" (:4240, printed p.49 of 93) before it.
const TOP_LAYOUT_ROWS = ["top.table", "top.gantt", "top.network", "top.relationships", "top.usage-spreadsheet"];

test("the Top Layout family registers Help's five schedule-window rows in table order", () => {
  const family = TOOLBAR_FAMILIES.find((item) => item.id === "top-layout");
  assert.ok(family, "the registry has no Top Layout family");
  assert.equal(family.rail, "right");
  assert.ok(family.label.fa.trim(), "the rail label needs Help's Persian wording");
  const ids = TOOLBAR_FAMILIES.map((item) => item.id);
  assert.equal(
    ids.indexOf("top-layout"),
    ids.indexOf("bottom-layout") + 1,
    "the two layout families keep the corpus order on the rail",
  );
  assert.deepEqual(toolbarCommandsForFamily("top-layout").map((command) => command.id), TOP_LAYOUT_ROWS);
});

test("Help's \"Displays by default?\" column drives the first-run Top Layout buttons", () => {
  const family = defaultToolbarConfig().families.find((item) => item.id === "top-layout");
  assert.ok(family, "the first-run configuration omits the Top Layout family");
  const visible = new Map(family.buttons.map((button) => [button.id, button.visible]));
  // :6012, :6015, :6018 and :6040 each print "Yes"; only the Activity Usage Spreadsheet row prints
  // "Displays by default? No" (:6045-6048), so it stays hidden until the user customizes the toolbar.
  for (const id of ["top.table", "top.gantt", "top.network", "top.relationships"]) {
    assert.equal(visible.get(id), true, `${id} is a default-visible Help row`);
  }
  assert.equal(visible.get("top.usage-spreadsheet"), false, "Help hides the Activity Usage Spreadsheet row");
});

test("exactly one Top Layout button reads pressed for the resolved pane", () => {
  const rows: Array<{ layout: NonNullable<ToolbarContext["activityTopLayout"]>; pressed: string }> = [
    { layout: "table-only", pressed: "top.table" },
    { layout: "table-gantt", pressed: "top.gantt" },
    { layout: "activity-network", pressed: "top.network" },
    { layout: "activity-usage-spreadsheet", pressed: "top.usage-spreadsheet" },
  ];
  const capabilities = { ...context().capabilities, hasAssignmentPeriods: true };
  const PANE_ROWS = ["top.table", "top.gantt", "top.network", "top.usage-spreadsheet"];
  for (const row of rows) {
    const ctx = context({ capabilities, activityTopLayout: row.layout, ganttRelationships: true });
    const active = PANE_ROWS.filter((id) => {
      const command = toolbarCommand(id);
      assert.ok(command, `${id} is missing from the registry`);
      return toolbarCommandActive(command, ctx);
    });
    // The four pane rows are mutually exclusive by construction; Relationship Lines is excluded because Help
    // makes it a presentation toggle inside the Gantt pane (:6040-6042), so it stays pressed alongside one.
    assert.deepEqual(active, [row.pressed], `${row.layout} must check one Top Layout pane, not ${active.join(",")}`);
  }
  const unset = context({ capabilities });
  assert.deepEqual(
    PANE_ROWS.filter((id) => toolbarCommandActive(toolbarCommand(id)!, unset)),
    [],
    "a window without a resolved top pane must leave the four pane rows unchecked",
  );
  // Relationship Lines is the odd row: it is not a pane, so it follows the painted Gantt rather than
  // the stored layout, and Help's default is shown (the field defaults to true at workspace-model.ts:359).
  const paneOnly = context({ capabilities, activityTopLayout: "table-gantt", ganttRelationships: true });
  const hidden = context({ capabilities, activityTopLayout: "table-gantt", ganttRelationships: false });
  const relationships = toolbarCommand("top.relationships");
  assert.ok(relationships);
  assert.equal(toolbarCommandActive(relationships, paneOnly), true, "lines shown by default read as active");
  assert.equal(toolbarCommandActive(relationships, hidden), false, "the button must uncheck when the Gantt hides lines");
  assert.equal(
    toolbarCommandActive(relationships, context()),
    true,
    "showGanttRelationships defaults to true (workspace-model.ts:359), so an unset context reads pressed",
  );
  assert.equal(
    toolbarCommandActive(relationships, context({ activeWindow: "project", ganttRelationships: true })),
    false,
    "only the Activities window paints the Gantt, so the line toggle reads unchecked elsewhere",
  );

  // Pressed is painted, not only computed: the rail's aria-pressed mirrors the predicate.
  const markup = renderToolbarRails({} as HTMLElement, {
    config: defaultToolbarConfig(),
    context: paneOnly,
    translate: (english: string) => english,
    onChange: () => {},
    direction: "ltr" as const,
  });
  assert.match(
    markup.right,
    /<button[^>]*data-tool-command-id="top\.gantt"[^>]*aria-pressed="true"/,
    "the rail does not paint the resolved top pane",
  );
  assert.doesNotMatch(
    markup.right,
    /<button[^>]*data-tool-command-id="top\.table"[^>]*aria-pressed="true"/,
    "two Top Layout buttons read pressed at once",
  );
});

test("a Top Layout button that cannot act explains why", () => {
  for (const id of TOP_LAYOUT_ROWS) {
    const command = toolbarCommand(id);
    assert.ok(command, `${id} is missing from the registry`);
    for (const activeWindow of ["project", "resources", "progress", "settings", "reports"] as const) {
      assert.ok(
        toolbarCommandDisabledReason(command, context({ activeWindow })),
        `${command.id} is enabled in ${activeWindow}, where the top pane does not exist`,
      );
    }
  }
  // Inside the Activities window the missing facts each get their own reason, mirroring
  // isWorkspaceTopLayoutAvailable (workspace-view.ts:433-443) instead of inventing a second rule.
  const empty = context({
    capabilities: { ...context().capabilities, hasActivities: false, hasRelationships: false, hasAssignmentPeriods: false },
  });
  const network = toolbarCommand("top.network");
  const relationships = toolbarCommand("top.relationships");
  const usage = toolbarCommand("top.usage-spreadsheet");
  const table = toolbarCommand("top.table");
  assert.ok(network && relationships && usage && table);
  assert.equal(toolbarCommandDisabledReason(network, empty)?.en, "Load activities in the Activities window first");
  const relationshipsOnly = context({ capabilities: { ...context().capabilities, hasRelationships: false } });
  assert.equal(
    toolbarCommandDisabledReason(network, relationshipsOnly)?.en,
    "This project has no persisted relationships",
  );
  assert.ok(toolbarCommandDisabledReason(relationships, empty));
  assert.equal(toolbarCommandDisabledReason(usage, empty)?.en, "This project stores no assignment periods to show");
  assert.equal(
    toolbarCommandDisabledReason(table, empty),
    null,
    "the table pane needs no stored facts, so it stays available (Help :6012-6014)",
  );
});

test("the rail-only Relationship Lines command reaches the dispatcher that paints the Gantt", async () => {
  const { readFileSync } = await import("node:fs");
  const main = readFileSync(new URL("./main.ts", import.meta.url), "utf8");
  const shell = readFileSync(new URL("./workspace-desktop-shell.ts", import.meta.url), "utf8");
  const command = toolbarCommand("top.relationships");
  assert.ok(command);
  assert.deepEqual(command.target, { kind: "command", command: "view.toggle-relationship-lines" });
  // Help prints "None" for this icon's menu command (:6040-6042), so the rail is the only surface that offers
  // it. If the union member or the case disappears, the button becomes decorative without any test noticing.
  assert.match(
    shell,
    /\| "view\.toggle-relationship-lines"/,
    "the desktop command union omits the rail-only command, so the shell would drop it",
  );
  assert.match(
    main,
    /case "view\.toggle-relationship-lines":[\s\S]{0,700}setGanttRelationshipsVisible\(state, !state\.showGanttRelationships\)/,
    "the dispatcher must flip the same state the Gantt header control writes",
  );
});

test("the browser witness and the registry name the same right rail", async () => {
  const { readFileSync } = await import("node:fs");
  const harness = readFileSync(new URL("../e2e/toolbar-rails-v26.mjs", import.meta.url), "utf8");
  const block = harness.match(/const RIGHT_FAMILIES = \[([\s\S]*?)\];/);
  assert.ok(block, "the witness no longer declares RIGHT_FAMILIES");
  const listed = (block[1].match(/"([^"]+)"/g) ?? []).map((name) => name.slice(1, -1));
  assert.deepEqual(
    listed,
    TOOLBAR_FAMILIES.filter((family) => family.rail === "right").map((family) => family.id),
    "the Chromium witness checks a stale rail, so a missing family would pass there and fail here",
  );
});

// CB-60: the rail's rename field was the one toolbar affordance with no unit witness. Help's rename verb is
// toolbar-level - View, Toolbars, Customize, "select the custom toolbar, then click Rename or Delete"
// (docs/reference/help/engineering-v26/pages.txt:2542-2544) - and the shipped rail carries that idea one level
// down as a per-button input with an 80-character budget (apps/web/src/workspace-toolbar-view.ts:453-454). The
// corpus has no button-level rename sentence, so no claim below is attributed to Help's wording. What is
// asserted is the label's whole life - model, stored document, painted markup, reset - not that a function
// exists.
test("a renamed rail button carries its label through storage and rendering, and reset drops the override", () => {
  const storage = memoryStorage();
  const workspace = toolbarWorkspaceKey("rename-project");
  const base = defaultToolbarConfig();
  const linkButton = (config: typeof base) => findToolbarFamily(config, "edit")?.buttons.find((b) => b.id === "edit.link");

  assert.equal(toolbarCommand("edit.link")?.label.en, "Link", "the registry label the override replaces");
  assert.equal(linkButton(base)?.label, undefined, "first run stores no override, so the registry label shows");

  const config = renameButton(base, "edit", "edit.link", "  Predecessor Link  ");
  assert.equal(linkButton(config)?.label, "Predecessor Link", "the rename trims what the field was handed");
  assert.ok(
    !findToolbarFamily(config, "edit")!.buttons.some((b) => b.id !== "edit.link" && b.label),
    "renaming one command leaves the family's other buttons on their registry labels",
  );
  assert.ok(
    !findToolbarFamily(renameButton(config, "edit", "edit.link", "   "), "edit")!.buttons
      .find((b) => b.id === "edit.link")!.label,
    "an empty rename clears the override instead of painting a blank button",
  );

  writeToolbarConfig("rename@example.com", workspace, config, storage);
  assert.equal(
    linkButton(readToolbarConfig("rename@example.com", workspace, storage))?.label,
    "Predecessor Link",
    "the label survives the versioned document",
  );
  assert.equal(
    linkButton(readToolbarConfig("rename@example.com", toolbarWorkspaceKey("other-project"), storage))?.label,
    undefined,
    "another project keeps the registry label",
  );

  const rendered = renderToolbarRails({} as HTMLElement, {
    config: setFamilyStyle(config, "edit", "text"),
    context: context(),
    translate: (english: string) => english,
    onChange: () => {},
    direction: "ltr" as const,
  });
  assert.match(
    rendered.right,
    /<button[^>]*data-tool-command-id="edit\.link"[^>]*aria-label="Predecessor Link"/,
    "the accessible name is the renamed label, so a screen reader and a hit-test agree",
  );
  assert.match(
    rendered.right,
    /data-tool-command-id="edit\.link"[\s\S]*?<span class="cp-tool-label">Predecessor Link<\/span>/,
    "the text style paints the renamed label where the registry label used to be",
  );

  const afterReset = resetFamily(config, "edit");
  assert.equal(linkButton(afterReset)?.label, undefined, "Reset Toolbar removes the rename with the rest of the overrides");
});

// CB-63: Help p.50's icon menu (pages.txt:2506-2510) sets the display style of the selected icon, and
// :2517 closes the menu's maintenance half with "To reset the selected icon to its default settings,
// choose Reset." Both sentences are about one icon. Before this unit the three style rows wrote
// family.style, so styling an icon restyled every neighbour, and the menu's Reset could only give the
// name back - style and group were reachable only through Reset Toolbar (pages.txt:2377).
test("CB-63: the icon menu styles one icon, and Reset restores name, style, group and visibility", () => {
  const base = defaultToolbarConfig();
  const editFamily = (config: ReturnType<typeof defaultToolbarConfig>) => findToolbarFamily(config, "edit")!;
  const buttonIn = (config: ReturnType<typeof defaultToolbarConfig>, id: string) =>
    editFamily(config).buttons.find((button) => button.id === id)!;

  const styled = setButtonStyle(base, "edit", "edit.link", "both");
  assert.equal(buttonIn(styled, "edit.link").style, "both", "the row styles the icon the menu was opened on");
  assert.equal(editFamily(styled).style, "icon", "an icon's own choice does not rewrite the toolbar's default");
  const siblings = editFamily(styled).buttons.filter((button) => button.id !== "edit.link");
  assert.ok(siblings.length >= 3, "the Edit toolbar has neighbours to isolate the write from");
  assert.ok(siblings.every((button) => button.style === undefined),
    "styling one icon gave the icons beside it an override they were never asked for");
  assert.equal(buttonDisplayStyle(editFamily(styled), buttonIn(styled, "edit.link")), "both");
  assert.equal(buttonDisplayStyle(editFamily(styled), siblings[0]), "icon",
    "an icon that never chose a style follows the toolbar's default");

  assert.notEqual(toolbarConfigSignature(base), toolbarConfigSignature(styled),
    "an icon's style is rail content, so the signature the rails diff on must move with it");

  const storage = memoryStorage();
  const workspace = toolbarWorkspaceKey("cb63-project");
  writeToolbarConfig("cb63@example.com", workspace, styled, storage);
  assert.equal(buttonIn(readToolbarConfig("cb63@example.com", workspace, storage), "edit.link").style, "both",
    "the icon's style survives the versioned document, not just the in-memory edit");

  const junk = normalizeToolbarConfig(JSON.parse(JSON.stringify({
    ...styled,
    families: styled.families.map((family) => (family.id === "edit"
      ? { ...family, buttons: family.buttons.map((button) => (button.id === "edit.link" ? { ...button, style: "compact" } : button)) }
      : family)),
  })));
  assert.equal(buttonIn(junk, "edit.link").style, undefined,
    "a stored style outside the three Help prints is refused rather than painted");

  let dirty = setButtonStyle(base, "edit", "edit.link", "text");
  dirty = renameButton(dirty, "edit", "edit.link", "Predecessor Link");
  dirty = toggleSeparator(dirty, "edit", "edit.link");
  dirty = setButtonVisible(dirty, "edit", "edit.link", false);
  assert.ok(editFamily(dirty).separators.includes("edit.link"), "the group was set on the icon being reset");
  const after = resetButton(dirty, "edit", "edit.link");
  const restored = buttonIn(after, "edit.link");
  assert.equal(restored.label, undefined, "Reset gave the icon back its registry name (pages.txt:2517)");
  assert.equal(restored.style, undefined, "Reset gave the icon back the toolbar's default style");
  assert.equal(restored.visible, true, "Reset brought the hidden icon back onto the toolbar");
  assert.equal(editFamily(after).separators.includes("edit.link"), false, "Reset took the group separator off that icon");
  assert.equal(editFamily(after).style, "icon", "the toolbar's own default is not something an icon's Reset may clear");

  let twoGroups = toggleSeparator(dirty, "edit", "edit.undo");
  twoGroups = resetButton(twoGroups, "edit", "edit.link");
  assert.deepEqual(findToolbarFamily(twoGroups, "edit")!.separators, ["edit.undo"],
    "Reset removed the selected icon's group and left the neighbour's in place");

  // Help's default for an icon is the registry's, not a constant `true`. Activity Usage Spreadsheet is the
  // case where the two differ (workspace-toolbar-registry.ts:457, pages.txt:6045-6048 "No (hidden until
  // customized)"), so a resetButton that hardcoded visible: true passes every assertion above and fails here.
  const layoutFamily = (config: ReturnType<typeof defaultToolbarConfig>) => findToolbarFamily(config, "top-layout")!;
  const spread = (config: ReturnType<typeof defaultToolbarConfig>) =>
    layoutFamily(config).buttons.find((button) => button.id === "top.usage-spreadsheet");
  const shown = setButtonVisible(base, "top-layout", "top.usage-spreadsheet", true);
  assert.equal(spread(shown)?.visible, true, "the icon can be put on the toolbar by hand");
  assert.equal(spread(resetButton(shown, "top-layout", "top.usage-spreadsheet"))?.visible, false,
    "Reset returns an icon to the default Help prints for it, which here is hidden");
  assert.equal(toolbarCommand("top.usage-spreadsheet")?.defaultVisible, false, "the registry is where that default lives");
});

// CB-63's other half is what the rail actually paints: one icon's style must show on that icon and
// nowhere else, and the rail's own shape (name shown, wide width) follows the icons on it rather than
// only the toolbar default.
test("CB-63: one icon's style paints that icon, widens the rail, and a Reset paints it away", () => {
  const markup = (html: string, commandId: string) => {
    const at = html.indexOf(`data-tool-command-id="${commandId}"`);
    assert.notEqual(at, -1, `the right rail renders ${commandId}`);
    const start = html.lastIndexOf("<button", at);
    const end = html.indexOf("</button>", at);
    return html.slice(start, end);
  };
  const render = (config: ReturnType<typeof defaultToolbarConfig>) => renderToolbarRails({} as HTMLElement, {
    config,
    context: context(),
    translate: (english: string) => english,
    onChange: () => {},
    direction: "ltr" as const,
  });

  const on = setButtonStyle(allFamiliesVisible(defaultToolbarConfig()), "edit", "edit.link", "text");
  const rendered = render(on);
  const chosen = markup(rendered.right, "edit.link");
  assert.match(chosen, /data-tool-style="text"/, "the icon paints the style its menu chose");
  assert.match(chosen, /class="[^"]*has-text/, "and the markup admits it shows text");
  assert.match(chosen, /<span class="cp-tool-label">Link<\/span>/, "with the label where an icon-only button has none");
  const neighbour = markup(rendered.right, "edit.undo");
  assert.match(neighbour, /data-tool-style="icon"/, "the icon beside it keeps the toolbar default");
  assert.ok(!neighbour.includes("cp-tool-label"), "and paints no label the user never asked for");
  assert.equal(rendered.rightWide, true, "a rail carrying an icon that shows text takes the wide width");
  assert.match(rendered.right, /data-tool-family="edit"[\s\S]*?<span class="cp-tool-family-name">Edit<\/span>/,
    "the toolbar names itself, because something on it is showing text");

  const back = resetButton(on, "edit", "edit.link");
  const rest = render(back);
  assert.match(markup(rest.right, "edit.link"), /data-tool-style="icon"/, "Reset put the icon back to the default style");
  assert.ok(!markup(rest.right, "edit.link").includes("cp-tool-label"), "and the label away with it");
  assert.equal(rest.rightWide, false, "the rail is narrow again once no icon on it shows text");
});

// The budget is enforced in two places with two different jobs: renameButton clips what an operator types in the
// field, and normalizeButton refuses a stored label outside the budget outright, so a hand-edited preference cannot
// paint a string the input would never have accepted.
test("a stored label outside the 80-character budget falls back to the registry label", () => {
  const key = toolbarConfigStorageKey("oversize@example.com");
  const workspace = toolbarWorkspaceKey("oversize-project");
  const document = {
    version: 2,
    workspaces: {
      [workspace]: {
        locked: false,
        families: [{
          id: "edit",
          rail: "right",
          visible: true,
          style: "icon",
          buttons: [{ id: "edit.link", visible: true, label: "y".repeat(90) }],
          separators: [],
        }],
      },
    },
  };
  const storage = memoryStorage({ [key]: JSON.stringify(document) });
  const config = readToolbarConfig("oversize@example.com", workspace, storage);
  const button = findToolbarFamily(config, "edit")?.buttons.find((b) => b.id === "edit.link");
  assert.ok(button, "the family and its command survive an unusable label");
  assert.equal(button!.label, undefined, "the oversized override is refused, not truncated into a different string");
  assert.equal(toolbarCommand("edit.link")?.label.en, "Link", "so the rail paints the registry label");

  const typed = renameButton(defaultToolbarConfig(), "edit", "edit.link", "z".repeat(90));
  assert.equal(
    findToolbarFamily(typed, "edit")?.buttons.find((b) => b.id === "edit.link")?.label,
    "z".repeat(80),
    "the field's own path clips to the 80-character budget it declares",
  );
});
// CB-61: Help p.49's tip (pages.txt:2453-2455) says locking toolbars takes the move affordances away
// from each toolbar. The rails already refuse every drag while the flag is set (workspace-toolbar-view.ts
// guards on session.config.locked in all four entry points), and this pins that the markup admits it too:
// no grip and no family handle on either rail, while the rest of the customization surface stays. The
// same command unlocks (pages.txt:2452), which is why the assertions run against the two flags rather
// than against a toggle.
test("locking the toolbars removes every grip and family handle from the rails", () => {
  const session = (locked: boolean) => ({
    // CB-62b: with five toolbars hidden on first run only thirteen right-rail handles exist; the lock claim is
    // about every family's handle, so the rails are shown in full before the flag is set.
    config: allFamiliesVisible(setToolbarsLocked(defaultToolbarConfig(), locked)),
    context: context(),
    translate: (english: string) => english,
    onChange: () => {},
    direction: "ltr" as const,
  });
  const render = (locked: boolean) => renderToolbarRails({} as HTMLElement, session(locked));
  const count = (markup: string, needle: string) => markup.split(needle).length - 1;
  const free = render(false);
  const held = render(true);

  assert.ok(count(free.right, "data-tool-grip") > 0, "an unlocked rail paints its per-button grips");
  assert.equal(count(free.right, "data-tool-family-handle"), 18, "each of the eighteen right families carries its move handle");
  assert.equal(count(free.left, "data-tool-family-handle"), 6, "and so does each of the six left families");

  assert.equal(count(held.right, "data-tool-grip"), 0, "a locked toolbar loses its grips (pages.txt:2453-2455)");
  assert.equal(count(held.right, "data-tool-family-handle"), 0, "the family handles go with them");
  assert.equal(count(held.left, "data-tool-grip"), 0, "the flag is global, so the left rail locks too");
  assert.equal(count(held.left, "data-tool-family-handle"), 0, "and loses its handles with it");

  // CB-61 nearly shipped a prose comment written inside renderButton's template literal, which
  // reaches the browser as button text and broke the rail menu in CI. Markup may not carry comment
  // prose or Help quotations into the DOM, in either lock state.
  for (const [rail, markup] of [
    ["unlocked right", free.right], ["unlocked left", free.left],
    ["locked right", held.right], ["locked left", held.left],
  ] as const) {
    assert.ok(!/\/\/ CB-/.test(markup), `${rail} rail renders comment prose into its markup`);
    assert.ok(!/Help pages\.txt/.test(markup), `${rail} rail renders Help prose into its markup`);
  }

  assert.equal(
    count(held.right, "data-tool-add-remove"),
    count(free.right, "data-tool-add-remove"),
    "Help locks positions, not customization: Add or Remove stays available",
  );
  assert.equal(
    count(held.right, "data-tool-family="),
    count(free.right, "data-tool-family="),
    "the families themselves still render while locked",
  );
});

function fakeWorkspaceHost() {
  return {
    innerHTML: "",
    hidden: false,
    dataset: {} as Record<string, string>,
    classList: { toggle: () => {}, contains: () => false },
    setAttribute: () => {},
    removeAttribute: () => {},
    getAttribute: () => null,
    hasAttribute: () => false,
    querySelector: () => null,
    querySelectorAll: () => [],
    addEventListener: () => {},
    appendChild: () => {},
  };
}

test("a toolbar edit repaints the rails even when the same render carries a selection change", () => {
  // CB-61. The rail markup was already correct and so was the stored document; what the browser witness could
  // not get was the repaint, because the render that carried the rename also carried a selection change and
  // took the incremental branch. This row drives that branch directly.
  const state = createWorkspaceState({ tenant_id: "tenant-1", project_id: "project-1", revision: 3 }, "en");
  const before = renameButton(defaultToolbarConfig(), "layout", "layout.columns", "Before Name");
  const after = renameButton(defaultToolbarConfig(), "layout", "layout.columns", "After Name");
  const host = fakeWorkspaceHost();
  renderMainWorkspace(host as unknown as HTMLElement, state, { toolbarConfig: before, onToolbarConfigChange: () => {} });
  assert.match(host.innerHTML, /aria-label="Before Name"/, "the rail did not paint the stored rename at all");
  const painted = host.innerHTML;

  // The bug's shape: the same edit, but this render also moves the selected activity.
  renderMainWorkspace(host as unknown as HTMLElement, { ...state, selectedActivityId: "A-1" }, { toolbarConfig: after, onToolbarConfigChange: () => {} });
  assert.match(host.innerHTML, /aria-label="After Name"/, "the rails kept a stale label because only the selection changed in this render");
  assert.ok(!host.innerHTML.includes("Before Name"), "the renamed label survived the repaint");
  assert.notEqual(host.innerHTML, painted, "the rail repaint was a no-op");
});

test("an untouched toolbar preference does not force a workspace rebuild on a selection change", () => {
  // The other half of CB-61: the guard may not turn every paint into a rebuild. The preference is read back as
  // a fresh object on every render, so a signature - not identity - is what keeps the fast path alive.
  const state = createWorkspaceState({ tenant_id: "tenant-1", project_id: "project-1", revision: 3 }, "en");
  const config = renameButton(defaultToolbarConfig(), "layout", "layout.columns", "Steady Name");
  const host = fakeWorkspaceHost();
  renderMainWorkspace(host as unknown as HTMLElement, state, { toolbarConfig: config, onToolbarConfigChange: () => {} });
  const painted = host.innerHTML;
  renderMainWorkspace(host as unknown as HTMLElement, { ...state, selectedActivityId: "A-1" }, { toolbarConfig: JSON.parse(JSON.stringify(config)), onToolbarConfigChange: () => {} });
  assert.equal(host.innerHTML, painted, "an unchanged toolbar preference in a different object forced a full rebuild");
});

/**
 * CB-64: the desktop shell's View > Toolbars > Customize row reaches the dialog this module owns instead of
 * rebuilding one, and it must say so honestly when there is no mounted rail to ask. The positive path — the dialog
 * that actually opens — needs a document, so it is witnessed in the browser (apps/web/e2e/toolbar-rails-v26.mjs),
 * not asserted here.
 */
test("CB-64: the menu's Customize entrance refuses to invent a dialog over an unmounted rail", () => {
  // No rails yet: the module has never been handed a container.
  assert.equal(openToolbarCustomizeFromMenu(), false, "before any workspace paints, the row must report that it opened nothing");
  // Rails painted into a detached container (the shape every markup leg in this file uses): the handle exists and
  // the session is bound to it, yet nothing is on screen, so opening a body-level dialog would be a lie.
  const detached = { innerHTML: "" } as unknown as HTMLElement;
  renderToolbarRails(detached, {
    config: defaultToolbarConfig(),
    context: context(),
    translate: (english: string) => english,
    onChange: () => {},
    direction: "ltr" as const,
  });
  assert.equal(openToolbarCustomizeFromMenu(), false, "a container that is not connected cannot host the dialog");
  // The positive path, with the smallest document that lets the module ask: a connected container whose session is
  // bound must reach openCustomizeDialog itself - the dialog element, its marker attribute and the modal call are
  // what the shell's row is buying. The browser witness re-measures the dialog's contents for real.
  const created: Record<string, unknown>[] = [];
  const element = (tag: string): Record<string, unknown> => ({
    tag,
    className: "",
    innerHTML: "",
    attributes: {} as Record<string, string>,
    setAttribute(this: Record<string, unknown> & { attributes: Record<string, string> }, name: string, value: string) {
      this.attributes[name] = value;
    },
    removeAttribute(this: Record<string, unknown> & { attributes: Record<string, string> }, name: string) {
      delete this.attributes[name];
    },
    addEventListener: () => {},
    removeEventListener: () => {},
    appendChild: (child: unknown) => child,
    remove: () => {},
    focus: () => {},
    querySelector: () => null,
    querySelectorAll: () => [],
    closest: () => null,
    classList: { add: () => {}, remove: () => {} },
    getBoundingClientRect: () => ({ top: 0, left: 0, right: 0, bottom: 0, width: 0, height: 0 }),
  });
  const body = element("body");
  const mounted = { innerHTML: "", isConnected: true } as unknown as HTMLElement;
  renderToolbarRails(mounted, {
    config: defaultToolbarConfig(),
    context: context(),
    translate: (english: string) => english,
    onChange: () => {},
    direction: "ltr" as const,
  });
  const hadDocument = "document" in globalThis;
  const previousDocument = (globalThis as Record<string, unknown>).document;
  Object.defineProperty(globalThis, "document", {
    configurable: true,
    writable: true,
    value: {
      body,
      createElement: (tag: string) => {
        const node = element(tag) as Record<string, unknown> & { attributes: Record<string, string> };
        if (tag === "dialog") node.showModal = () => { node.attributes.modal = "true"; };
        created.push(node);
        return node;
      },
      addEventListener: () => {},
      removeEventListener: () => {},
      querySelector: () => null,
      querySelectorAll: () => [],
      activeElement: null,
    },
  });
  try {
    assert.equal(openToolbarCustomizeFromMenu(), true, "a mounted rail must answer the menu's Customize row");
    const dialog = created.find((node) => node.tag === "dialog");
    assert.ok(dialog, "the entrance builds the dialog element the rail menu builds");
    const attributes = (dialog as { attributes: Record<string, string> }).attributes;
    assert.equal(attributes["data-tool-customize-dialog"], "true", "the same marker the rail menu's dialog carries");
    assert.equal(attributes.modal, "true", "and it is shown modally, not left in the document closed");
  } finally {
    if (hadDocument) Object.defineProperty(globalThis, "document", { configurable: true, writable: true, value: previousDocument });
    else delete (globalThis as Record<string, unknown>).document;
  }
});

// CB-69 — Help gives the same feature two entrances: "choose View, Progress Spotlight, or click
// [icon] on the Tools toolbar" (engineering pages.txt:15041-15042), and the toolbar reference
// describes the button itself: "Enables or disables the Progress Spotlight feature ... highlights
// the activities that fall between the previous and new data dates" (:3156-3162). The registry is
// the only place a rail button is defined, so these legs read it rather than a hand-kept list.
test("CB-69 the Tools rail carries Help's Progress Spotlight icon, label and tooltip", () => {
  const command = toolbarCommand("tools.progress-spotlight");
  assert.ok(command, "Help's Tools toolbar section lists the icon (:3152-3166)");
  assert.equal(command.label.en, "Progress Spotlight");
  assert.ok(command.label.fa.trim() && command.label.fa !== command.label.en, "the rail button is localised");
  assert.ok((WORKSPACE_ICON_NAMES as readonly string[]).includes(command.icon), "the glyph resolves in the icon sheet");
  assert.deepEqual(command.families, ["tools", "schedule"], "Help's Tools toolbar, plus CUBI's schedule rail");
  assert.match(command.tooltip.en, /data date/i, "the tooltip names what the band is measured from (:15043-15044)");
  assert.match(command.tooltip.en, /\(Alt-V, P\)$/, "and prints Help's own chord (:2104)");
  assert.equal(command.tooltip.en, command.tooltip.en.trim(), "no trailing space before the chord");
  assert.ok(command.tooltip.fa.length > 20, "the Persian tooltip is a sentence, not a transliteration");
  // The two entrances must be one command, or the checkmark and the button would disagree.
  assert.deepEqual(command.target, { kind: "command", command: "view.toggle-progress-spotlight" });
});

test("CB-69 the rail button is pressed only with the band, and says what is missing otherwise", () => {
  const command = toolbarCommand("tools.progress-spotlight")!;
  const band = { from: "2026-05-10", to: "2026-06-10", increments: 1 };
  assert.equal(toolbarCommandActive(command, context()), false, "the feature ships off (:3156)");
  assert.equal(
    toolbarCommandActive(command, context({ progressSpotlight: true, spotlightBand: band })),
    true,
    "the pressed state is the state the Gantt paints",
  );
  assert.equal(
    toolbarCommandActive(command, context({ progressSpotlight: true, spotlightBand: band, activeWindow: "project" })),
    false,
    "another window cannot show the band, so the button is not pressed there either",
  );
  assert.match(
    toolbarCommandDisabledReason(command, context({ activeWindow: "project" }))?.en ?? "",
    /Activities|schedule/i,
    "Help's row is the Activities window's view (:5751-5752)",
  );
  assert.match(
    toolbarCommandDisabledReason(command, context({ ganttVisible: false, spotlightBand: band }))?.en ?? "",
    /Gantt/,
    "with the chart pane closed there is nothing to highlight (:3160)",
  );
  assert.match(
    toolbarCommandDisabledReason(command, context({ spotlightBand: null }))?.en ?? "",
    /Data Date/i,
    "the band has no first date to be measured from (:15043)",
  );
  assert.equal(
    toolbarCommandDisabledReason(command, context({ progressSpotlight: true, spotlightBand: band })),
    null,
    "a schedule window with a Gantt pane and a data date runs the command",
  );
});

test("CB-69 both entrances land on the dispatcher that derives the band", async () => {
  const { readFileSync } = await import("node:fs");
  const main = readFileSync(new URL("./main.ts", import.meta.url), "utf8");
  const shell = readFileSync(new URL("./workspace-desktop-shell.ts", import.meta.url), "utf8");
  assert.match(
    shell,
    /\| "view\.toggle-progress-spotlight"/,
    "the command has to be in the desktop command union or the shell drops it",
  );
  assert.match(
    main,
    /case "view\.toggle-progress-spotlight":[\s\S]{0,900}setProgressSpotlight\(state, !state\.progressSpotlight\)/,
    "the dispatcher flips the same state the model owns",
  );
  // The band is derived from the data date and the timescale, so the Gantt cannot paint a stale window.
  assert.match(
    main,
    /spotlightWindow\(projectDataDate \?\? null, state\.ganttScale, state\.spotlightSpan\)/,
    "the painted band is measured from the read data date at render time",
  );
});
