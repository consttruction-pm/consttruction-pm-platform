import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import test from "node:test";
import { translateWorkspaceUiText } from "./workspace-localization.js";
import { catalogSize } from "./workspace-locale-catalogs.js";
import { workspaceToolbarGroupLabel, WORKSPACE_TOOLBAR_GROUPS } from "./workspace-toolbars.js";

/**
 * WS-009 (line 5) - the measured language coverage of the command surfaces.
 *
 * The window matrix's WS-009 row has carried the sentence "RTL/LTR and eight-language coverage" since it was
 * opened, and `workspace-localization.ts` registers ten locales, while Help v26 lists five languages for the
 * product (corpus page 465) and engineering-v26 Ch.14 only says the setting controls "menus, dialog boxes, and
 * messages" (corpus page 618 / printed page 97 of 187). Nothing in the repo had ever counted how much of the
 * menu bar, the toolbar rails, the toolbar commands and the project dialogs each locale can actually render, so
 * the row's number was a claim rather than a measurement. This file measures it.
 *
 * Every number comes from calling the resolver the renderers call - `translateWorkspaceUiText(locale, en, fa)` -
 * on the strings lifted out of the shipped modules. Lifting from source rather than from a fixture list is the
 * point: the surfaces below are what ships, so a locale that loses reachability turns this test red instead of
 * shipping quietly, and closing a gap raises the number here and in the ledger row together.
 *
 * Persian is complete on every surface (it is the inline sibling of each English pair). The other eight locales
 * translate what the shared German/Chinese sentence table or a baseline interface catalog covers and fall back to
 * the English source otherwise, which is the documented contract. The remainder is the language-pack dependency
 * the split report names, not a code defect.
 */

const OFFERED = ["en", "fa", "de", "zh", "ru", "fr", "ja", "ko", "ar", "tr"];
const CATALOG_LOCALES = ["ru", "fr", "ja", "ko", "ar", "tr"];
const SHARED_TABLE_LOCALES = ["de", "zh"];

/** `en: "…", fa: "…"` object pairs and direct translateWorkspaceUiText(locale, "…", "…") calls. */
const PAIR = /\ben:\s*"((?:[^"\\]|\\.)*)",\s*fa:\s*"((?:[^"\\]|\\.)*)"/g;
const CALL = /translateWorkspaceUiText\(\s*locale,\s*"((?:[^"\\]|\\.)*)"\s*,\s*"((?:[^"\\]|\\.)*)"\s*\)/g;

const SURFACES = [
  { name: "menu bar and desktop shell", files: ["workspace-desktop-shell.ts"] },
  { name: "toolbar command registry", files: ["workspace-toolbar-registry.ts"] },
  // The registers own their row and host context-menu commands (`RegisterCommandSpec.label`) in their own
  // module; workspace-register-context-menu.ts carries only the two permission reasons they share.
  {
    name: "register commands and context menus",
    files: [
      "workspace-register-context-menu.ts",
      "workspace-risks.ts",
      "workspace-issues.ts",
      "workspace-expenses.ts",
      "workspace-reports.ts",
      "workspace-documents.ts",
    ],
  },
] as const;

/**
 * Floors are the measured value minus three. They are deliberately absolute: a percentage of an
 * unknown total is how the row stayed unmeasured for a month. On the register surface, which has only
 * 26 labels, three would be a tenth of its reach, so its floor is measured minus one.
 */
const FLOORS: Record<string, Record<string, number>> = {
  "menu bar and desktop shell": { de: 117, zh: 118, ru: 139, fr: 136, ja: 138, ko: 138, ar: 138, tr: 137 },
  "toolbar command registry": { de: 41, zh: 42, ru: 49, fr: 46, ja: 48, ko: 48, ar: 48, tr: 48 },
  "register commands and context menus": { de: 3, zh: 4, ru: 4, fr: 3, ja: 4, ko: 4, ar: 4, tr: 4 },
};

/** Labels a surface may carry in Persian exactly as in English, and why that is not a gap. */
const PERSIAN_IDENTICAL = new Set([
  "—",     // the menu separator glyph has no language
  "OBS…",  // an acronym followed by an ellipsis is spelled the same in Persian
]);

function surfaceStrings(files: readonly string[]): Map<string, string> {
  const out = new Map<string, string>();
  for (const file of files) {
    const source = readFileSync(fileURLToPath(new URL(`./${file}`, import.meta.url)), "utf8");
    for (const pattern of [PAIR, CALL]) {
      for (const match of source.matchAll(pattern)) {
        if (!out.has(match[1])) out.set(match[1], match[2]);
      }
    }
  }
  return out;
}

function resolved(locale: string, strings: Map<string, string>): string[] {
  const hits: string[] = [];
  for (const [english, persian] of strings) {
    if (translateWorkspaceUiText(locale, english, persian) !== english) hits.push(english);
  }
  return hits;
}

test("the command surfaces carry a Persian sibling for every English label", () => {
  let total = 0;
  for (const surface of SURFACES) {
    const strings = surfaceStrings(surface.files);
    total += strings.size;
    assert.ok(strings.size > 0, `${surface.files.join("+")} declares no command labels`);
    for (const [english, persian] of strings) {
      if (PERSIAN_IDENTICAL.has(english)) continue;
      assert.notEqual(persian, english, `${surface.files.join("+")}: "${english}" has no Persian form`);
      assert.match(persian, /[؀-ۿ]/, `${surface.files.join("+")}: "${english}" Persian form is not Persian text: ${persian}`);
    }
  }
  // The enumeration itself is a pin: three surfaces, and the shell alone declares hundreds of labels.
  assert.ok(total >= 540, `command surfaces enumerated only ${total} label pairs`);
});

test("each non-Persian locale reaches the part of the command surface it actually ships", () => {
  for (const surface of SURFACES) {
    const strings = surfaceStrings(surface.files);
    const line: string[] = [];
    for (const locale of [...SHARED_TABLE_LOCALES, ...CATALOG_LOCALES]) {
      const count = resolved(locale, strings).length;
      line.push(`${locale}=${count}/${strings.size}`);
      const floor = FLOORS[surface.name][locale];
      assert.ok(count >= floor, `${surface.name}: ${locale} resolves ${count}, pinned floor ${floor}`);
    }
    console.log(`${surface.name}: ${line.join(" ")}`);
  }
});

test("English is never rewritten by the fallback chain", () => {
  for (const surface of SURFACES) {
    const strings = surfaceStrings(surface.files);
    assert.equal(resolved("en", strings).length, 0, `${surface.files.join("+")}: en fell through to another language`);
  }
});

test("every toolbar rail family is named in every offered locale but Turkish is still translated", () => {
  const groups = [...WORKSPACE_TOOLBAR_GROUPS] as string[];
  assert.equal(groups.length, 11);
  for (const locale of OFFERED) {
    for (const group of groups) {
      const label = workspaceToolbarGroupLabel(locale, group as never);
      assert.ok(label.trim().length > 0, `${locale}.${group} is blank`);
      assert.doesNotMatch(label, /^[a-z][a-zA-Z0-9]*(?:\.[a-zA-Z0-9-]+)+$/, `${locale}.${group} renders a key`);
    }
  }
  // Nine locales name the families inline. Turkish is the tenth and has no inline row, so before the
  // resolver fell back per family the whole rail band rendered English for it; nine of eleven now do not.
  const en = groups.map((group) => workspaceToolbarGroupLabel("en", group as never));
  const trChanged = groups.filter((group, i) => workspaceToolbarGroupLabel("tr", group as never) !== en[i]).length;
  assert.ok(trChanged >= 9, `Turkish rail band translates only ${trChanged}/${groups.length} family names`);
});

test("each catalog locale ships a catalog of the promised size", () => {
  for (const locale of CATALOG_LOCALES) {
    assert.ok(catalogSize(locale) >= 500, `${locale} catalog holds ${catalogSize(locale)} entries`);
  }
});

test("right-to-left is declared for exactly the two rtl locales the product offers", async () => {
  const { getWorkspaceLocaleDirection, getAvailableWorkspaceLocales } = await import("./workspace-localization.js");
  const locales = getAvailableWorkspaceLocales() as string[];
  assert.equal(locales.length >= 10, true, `only ${locales.length} locales are registered`);
  const rtl = locales.filter((locale) => getWorkspaceLocaleDirection(locale) === "rtl");
  assert.deepEqual(rtl, ["fa", "ar"], `declared rtl locales are ${rtl.join(",")}`);
});
