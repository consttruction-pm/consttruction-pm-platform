#!/usr/bin/env node
/**
 * WS-009 (line 5) - the command surface in the languages the product actually ships.
 *
 * Engineering-v26 Ch.14 bounds this row in one sentence (corpus page 618 / printed page 97 of 187):
 * "Language: Select the language in which to display data in menus, dialog boxes, and messages." The window
 * matrix's WS-009 row has always carried the words "eight-language coverage" and never a count. This harness
 * produces the count in the browser, from the DOM the product renders, and it witnesses the two routing
 * defects found while measuring:
 *
 *   A. The bootstrap surface - the project picker and the project dialog, i.e. the "dialog boxes" and
 *      "messages" of that sentence - resolved only through a verified language pack and the German/Chinese
 *      sentence table. The six baseline interface catalogs (ru, fr, ja, ko, ar, tr, 581 entries each) were
 *      never consulted, so 69-71 of the 122 bootstrap strings per locale - text those catalogs already
 *      carry - rendered English. Measured before the fix: 0 of 122 for those six locales; after it, 69-71,
 *      and German and Chinese keep their 69/71 through the sentence table.
 *      Fixed in `bootstrap-labels.ts:383` (`getBootstrapLabels`); scenario 02 proves it on the served DOM, not
 *      in a unit test.
 *   B. The toolbar rail named its families by picking a whole per-locale pack and falling back to the
 *      English pack as a block. Turkish has no inline pack, so its entire rail band was English even
 *      though nine of the eleven family names have a Turkish form - the two that stay Latin are WBS and
 *      Gantt, spelled the same in both languages. Fixed in `workspace-toolbars.ts:52`; scenario 06 measures
 *      the rail captions the browser paints.
 *
 * What this harness does NOT claim: that the eight non-Persian locales cover the whole surface. They do not,
 * and scenario 08 measures the real ratio per locale in the rendered DOM so the ledger says "measured" instead
 * of "eight". The
 * remainder is the language-pack dependency, not something a witness can invent.
 *
 * Usage:
 *   CUBI_TESTED_CODE_SHA=<code commit> node e2e/command-surface-locale-v26.mjs
 *
 * Boots its own full-stack preview through e2e/witness-boot.mjs and stops it in the finally; set
 * CUBI_PREVIEW_URL to attach to a preview you already serve.
 */

import { copyFileSync, mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead, pinWorkspaceLanguage } from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
const projectId = process.env.CUBI_PREVIEW_PROJECT || "preview-rps-01";
const persona = process.env.CUBI_PREVIEW_PERSONA || "planner";
const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "2026-12-21";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const outDir = join(artifactsDir, "command-surface-locale-v26");
const evidenceDir = join(
  artifactsDir,
  "..",
  "..",
  "..",
  "..",
  "docs",
  "workspace",
  "evidence",
  `command-surface-locale-v26-${evidenceDate}`,
);
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

// Declared in apps/web/src/workspace-localization.ts. The witness reads the DOM for what the control offers;
// this table is only the expectation it compares against.
const LOCALES = [
  { locale: "en", direction: "ltr", baseline: true },
  { locale: "fa", direction: "rtl" },
  { locale: "de", direction: "ltr" },
  { locale: "zh", direction: "ltr" },
  { locale: "ar", direction: "rtl" },
  { locale: "fr", direction: "ltr" },
  { locale: "ja", direction: "ltr" },
  { locale: "ko", direction: "ltr" },
  { locale: "ru", direction: "ltr" },
  { locale: "tr", direction: "ltr" },
];
const CATALOG_LOCALES = ["ru", "fr", "ja", "ko", "ar", "tr"];
const SHARED_TABLE_LOCALES = ["de", "zh"];

// Script ranges, used to say "this caption really changed language" instead of "this caption changed".
// Persian and Arabic share the Arabic block; the letter range is what distinguishes a translated caption
// from a digit or punctuation-only one.
const PERSIAN = /[\u0600-\u06FF]/;
const CYRILLIC = /[\u0400-\u04FF]/;
const ARABIC = /[\u0621-\u064A]/;
const CJK = /[\u3000-\u30FF\u3130-\u318F\u4E00-\u9FFF\uAC00-\uD7AF]/;
const SCRIPT = {
  fa: PERSIAN, ar: ARABIC, ru: CYRILLIC, ja: CJK, ko: CJK, zh: CJK,
  de: /[äöüßÄÖÜ]/, fr: /[àâçéèêëîïôùûüæœÀÂÇÉÈÊËÎÏÔÙÛÜÆŒ]/, tr: /[çğışİöü]/,
};

/** Words that are spelled the same in the target language, so their Latin form is not a gap. */
const LATIN_OK = new Set(["WBS", "EPS", "OBS", "OBS…", "Gantt / Charts", "What-If", "PDF", "URL", "CUBI Modern 3D", "—"]);

/**
 * Measured menu-title reach over the seven triggers this witness actually renders (File, Edit, View, Project,
 * Organization, Tools, Help - the shell's eighth family, Admin, is role-gated at workspace-desktop-shell.ts:1985
 * and a planner session is never served it, which scenario 03 asserts). These are the resolver's real numbers for
 * those seven, not a target: the German and Chinese sentence tables stop short of "Organization", so they sit at 6,
 * and every catalog locale resolves all seven, so they sit at 7. "Admin" itself has no entry in any catalog, which
 * is why the row is stated over the rendered bar. A locale that drops below its row is a regression in routing; a
 * locale rising above it is a language pack landing, which raises this table and the ledger together.
 */
const MENU_TITLE_FLOOR = { de: 6, zh: 6, ru: 7, fr: 7, ja: 7, ko: 7, ar: 7, tr: 7 };

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const scenarios = [];
const screenshots = [];
const cells = [];
const census = [];

function log(message) {
  process.stdout.write(`${message}\n`);
}

function assert(condition, message) {
  if (!condition) throw new Error(`ASSERTION_FAILED: ${message}`);
}

function record(id, name, status, details = {}) {
  scenarios.push({ ...details, id, name, status, at: new Date().toISOString() });
  log(`  ${status.toUpperCase()} ${id}. ${name}`);
}

async function scenario(id, name, body) {
  log(`\n[${id}] ${name}`);
  try {
    const details = (await body()) ?? {};
    record(id, name, "pass", details);
  } catch (error) {
    record(id, name, "fail", { error: String(error && error.stack ? error.stack : error) });
    throw error;
  }
}

async function capture(page, name) {
  const file = `command-surface-locale-v26/${name}.png`;
  await page.screenshot(file);
  copyFileSync(join(artifactsDir, file), join(evidenceDir, `${name}.png`));
  screenshots.push(`${name}.png`);
  return file;
}

/** Every visible caption on the bootstrap (pre-project) screen, in document order. */
async function bootstrapCaptions(page) {
  return page.evaluate(`[...document.querySelectorAll("h1,h2,h3,button,label,p,option,[data-project-id]")]
    .map((node) => (node.textContent ?? "").trim())
    .filter((text) => text.length > 1)`);
}

async function bootstrapLanguageOptions(page) {
  return page.evaluate(`(() => {
    const select = document.querySelector("select[data-bootstrap-language]");
    if (!select) return null;
    return [...select.options].map((option) => option.value);
  })()`);
}

async function setBootstrapLanguage(page, locale) {
  const applied = await page.evaluate(`(() => {
    const select = document.querySelector("select[data-bootstrap-language]");
    if (!select) return false;
    select.value = ${JSON.stringify(locale)};
    if (select.value !== ${JSON.stringify(locale)}) return false;
    select.dispatchEvent(new Event("change", { bubbles: true }));
    return true;
  })()`);
  assert(applied, `the bootstrap language control has no ${locale} option`);
  await sleep(700);
}

async function menuTriggers(page) {
  return page.evaluate(`[...document.querySelectorAll("[data-desktop-menu]")].map((trigger) => ({
    id: trigger.dataset.desktopMenu,
    text: (trigger.textContent ?? "").trim(),
  }))`);
}

async function openMenu(page, id) {
  const opened = await page.evaluate(`(() => {
    const trigger = document.querySelector('[data-desktop-menu="${id}"]');
    if (!trigger) return false;
    if (trigger.getAttribute("aria-expanded") !== "true") trigger.click();
    return true;
  })()`);
  assert(opened, `menu ${id} is missing`);
  await page.waitFor(`document.querySelector('[data-desktop-popup="${id}"]')?.hidden === false`, `${id} popup`);
  await sleep(220);
}

async function closeMenus(page) {
  await page.evaluate(`document.body.dispatchEvent(new MouseEvent("click", { bubbles: true }))`);
  await sleep(150);
}

/** Captions of the View menu, keyed by the stable data-desktop-item id. */
async function viewMenuItems(page) {
  await openMenu(page, "view");
  const items = await page.evaluate(`[...document.querySelectorAll('[data-desktop-popup="view"] [data-desktop-item]')]
    .map((item) => ({ id: item.dataset.desktopItem, text: (item.textContent ?? "").trim(), disabled: item.disabled === true }))`);
  await closeMenus(page);
  assert(items.length > 10, `the View menu rendered only ${items.length} items`);
  return items;
}

/** The rail families as the browser paints them: one aria-label per visible toolbar group. */
async function toolbarGroups(page) {
  return page.evaluate(`[...document.querySelectorAll("[data-toolbar-group]")].map((group) => ({
    id: group.dataset.toolbarGroup,
    label: group.getAttribute("aria-label") ?? "",
    title: group.title ?? "",
    buttons: group.querySelectorAll("button").length,
  }))`);
}

async function rootState(page) {
  // `({...})()` is legal JavaScript and always throws: the parentheses group an object literal, and calling one is
  // a TypeError, not a value. Run 50721724531 died on exactly that, on the first scenario that reached this
  // helper — a syntax-only gate cannot see it, so the whole object is wrapped in an arrow instead.
  return page.evaluate(`(() => ({
    lang: document.documentElement.getAttribute("lang"),
    dir: document.documentElement.getAttribute("dir") ?? getComputedStyle(document.body).direction,
    workspaceDir: getComputedStyle(document.querySelector(".cp-workspace") ?? document.body).direction,
    stored: (() => { try { return localStorage.getItem("cubi:workspace-locale"); } catch { return null; } })(),
  }))()`);
}

function byId(rows) {
  const out = {};
  for (const row of rows) out[row.id] = row.text ?? row.label ?? "";
  return out;
}

function differing(baseline, other) {
  const ids = Object.keys(baseline).filter((id) => other[id] !== undefined);
  return ids.filter((id) => baseline[id] !== other[id]);
}

/**
 * A caption that reached the screen as a lookup key rather than as text is a defect, in any locale. The
 * length guard keeps a legitimate short dotted caption ("v2.6") out of the accusation; every real key in
 * these modules ("view.toolbar-resources", "bootstrap.workspaceTitle") is longer.
 */
function keyShaped(text) {
  if (text === "undefined" || text === "null" || text === "NaN") return true;
  return text.length >= 5 && /^[a-z][a-zA-Z0-9]*(?:[.][a-zA-Z0-9-]+)+$/.test(text);
}

async function loginToPicker(page) {
  cells.push({ viewport: "1366x768", locale: "en", direction: "ltr", role: persona, stage: "picker" });
  await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
  const hasPersonas = await page.evaluate('Boolean(document.querySelector(".persona"))');
  if (!hasPersonas) {
    const logoutStatus = await page.evaluate(
      `fetch("/preview/logout", { method: "POST", redirect: "manual" }).then((response) => response.status)`,
      { awaitPromise: true },
    );
    assert([0, 200, 302, 303].includes(logoutStatus), `unexpected logout status ${logoutStatus}`);
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, ".persona", "persona cards after sign out");
  }
  await page.click(`button[name="role"][value="${persona}"]`);
  await page.waitForSelector("[data-project-id]", "project picker");
  await sleep(900);
}

async function enterWorkspace(page) {
  await page.click(`[data-project-id="${projectId}"]`);
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows");
  await sleep(1500);
}

async function main() {
  const witness = await ensurePreview(baseUrl, log);
  baseUrl = witness.baseUrl;
  const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);
  if (!(health.status === "ok" || health.status === 200)) throw new Error(`preview health ${health.status}`);

  const chrome = await launchChrome();
  const page = new Page(chrome.cdp);
  await page.initialize();
  page.cdp.on("Runtime.exceptionThrown", (params) => {
    exceptions.push(params.exceptionDetails?.exception?.description ?? params.exceptionDetails?.text ?? "unknown exception");
  });
  page.cdp.on("Runtime.consoleAPICalled", (params) => {
    if (params.type !== "error") return;
    consoleErrors.push((params.args ?? []).map((arg) => arg.value ?? arg.description ?? arg.type).join(" "));
  });
  page.cdp.on("Network.responseReceived", (params) => {
    const url = params.response?.url ?? "";
    if (url.includes("/api/") && params.response.status >= 500) {
      apiFailures.push({ status: params.response.status, url });
    }
  });

  const report = {
    contract: "cubi-command-surface-locale-v26.v1",
    baseUrl,
    gitHead: gitHead(),
    testedCodeSha,
    capturedAt: new Date().toISOString(),
    declaredLocales: LOCALES.map((entry) => entry.locale),
    cells,
    scenarios,
    screenshots,
    census,
    exceptions,
    consoleErrors,
    apiFailures,
  };

  let enPicker = [];
  let enTriggers = {};
  let enView = {};
  let enRail = {};

  try {
    // 00 - preconditions. Login and the picker render are a named scenario on purpose: a preview that never
    // came up has to fail as a red witness with zero passed scenarios, not as a run that names nothing.
    await scenario("00", "the preview serves a workspace whose language control offers every declared locale", async () => {
      await loginToPicker(page);
      const options = await bootstrapLanguageOptions(page);
      assert(Array.isArray(options) && options.length > 0, "the bootstrap screen has no language control");
      for (const entry of LOCALES) {
        assert(options.includes(entry.locale), `${entry.locale} is not offered on the bootstrap screen: ${options.join(",")}`);
      }
      const captions = await bootstrapCaptions(page);
      assert(captions.length > 6, `the picker rendered only ${captions.length} captions`);
      await capture(page, "00-picker-en");
      return { offered: options.length, captions: captions.length };
    });

    // 01 - the picker's English baseline, captured positionally so 02 can diff against the same elements.
    await scenario("01", "the picker's English captions are recorded as the baseline", async () => {
      // Pinned, not assumed: the bootstrap screen renders whatever locale the browser already carries, so the
      // baseline every later diff compares against is taken after "en" is selected rather than on first paint.
      await setBootstrapLanguage(page, "en");
      enPicker = await bootstrapCaptions(page);
      const latinOnly = enPicker.filter((text) => !PERSIAN.test(text) && !CYRILLIC.test(text));
      assert(latinOnly.length >= 5, `only ${latinOnly.length} of ${enPicker.length} picker captions are English`);
      assert(!enPicker.some(keyShaped), "the English picker already shows a raw key");
      return { baseline: enPicker.length };
    });

    // 02 - defect A, on the served DOM. Russian has a shipped catalog; the bootstrap resolver used to ignore it.
    await scenario("02", "the picker follows the shipped baseline catalog for Russian", async () => {
      await setBootstrapLanguage(page, "ru");
      const ru = await bootstrapCaptions(page);
      assert(ru.length >= Math.floor(enPicker.length * 0.6), `the Russian picker rendered only ${ru.length} of ${enPicker.length} captions`);
      const cyrillic = ru.filter((text) => CYRILLIC.test(text));
      // Of the 24 bootstrap label keys the picker paints, 15 resolve through the Russian catalog; a floor of
      // 8 keeps the assertion about routing without making a dynamic caption load-bearing.
      assert(cyrillic.length >= 8, `the Russian picker shows only ${cyrillic.length} Cyrillic captions`);
      assert(!ru.some(keyShaped), "the Russian picker exposes a raw key");
      await capture(page, "01-picker-ru");
      await setBootstrapLanguage(page, "en");
      const back = await bootstrapCaptions(page);
      assert(JSON.stringify(back) === JSON.stringify(enPicker), "returning to English did not restore the picker baseline");
      return { cyrillic: cyrillic.length, captions: ru.length };
    });

    // 03 - the workspace itself, and the English baseline for the surfaces below.
    await scenario("03", "the workspace menu bar renders the English baseline", async () => {
      await enterWorkspace(page);
      await pinWorkspaceLanguage(page, "en");
      const triggers = await menuTriggers(page);
      // Eight menu families are declared, and the eighth is role-gated: workspace-desktop-shell.ts:1985-1988
      // pushes `administration` only when the session's server-issued `caps.canAdminister` is true. This witness
      // signs in as the planner persona, so the expectation is seven named families rather than a floor, and the
      // gated family is asserted absent: a bar that served `administration` to a planner would be a permission
      // leak surfacing through a locale test, which is worth more here than a passing count.
      const expected = persona === "admin" ? 8 : 7;
      assert(triggers.length === expected, `the menu bar rendered ${triggers.length} triggers for the ${persona} persona, expected ${expected}`);
      const families = triggers.map((trigger) => trigger.id);
      assert(!families.includes("administration") || persona === "admin", `the ${persona} persona was served the administration menu`);
      enTriggers = byId(triggers);
      const root = await rootState(page);
      assert(root.dir === "ltr", `English root direction is ${root.dir}`);
      assert(root.lang === "en", `English root lang is ${root.lang}`);
      enView = byId(await viewMenuItems(page));
      enRail = byId(await toolbarGroups(page));
      assert(Object.keys(enRail).length >= 4, `the rail painted only ${Object.keys(enRail).length} families`);
      await capture(page, "02-workspace-en");
      return { triggers: triggers.length, viewItems: Object.keys(enView).length, railFamilies: Object.keys(enRail).length };
    });

    // 04 - Persian is the complete baseline of the command surface; anything else here is a real gap.
    await scenario("04", "Persian mirrors the menu bar and flips the layout direction", async () => {
      await pinWorkspaceLanguage(page, "fa");
      const root = await rootState(page);
      assert(root.workspaceDir === "rtl", `workspace direction under fa is ${root.workspaceDir}`);
      assert(root.lang === "fa", `root lang under fa is ${root.lang}`);
      const fa = byId(await menuTriggers(page));
      const changed = differing(enTriggers, fa);
      assert(changed.length === Object.keys(enTriggers).length, `only ${changed.length}/${Object.keys(enTriggers).length} menu titles are Persian`);
      for (const id of Object.keys(fa)) {
        if (LATIN_OK.has(fa[id])) continue;
        assert(PERSIAN.test(fa[id]), `menu ${id} is not Persian under fa: ${fa[id]}`);
        assert(!keyShaped(fa[id]), `menu ${id} renders a key under fa`);
      }
      await capture(page, "03-menubar-fa");
      return { changed: changed.length, of: Object.keys(enTriggers).length };
    });

    // 05 - the menu CONTENT, not just the titles: Help's sentence names menu boxes and dialog boxes.
    await scenario("05", "every item of the View menu is Persian", async () => {
      const fa = byId(await viewMenuItems(page));
      const ids = Object.keys(enView).filter((id) => fa[id] !== undefined);
      assert(ids.length >= 10, `only ${ids.length} View items matched by id`);
      const untranslated = ids.filter((id) => fa[id] === enView[id] && !LATIN_OK.has(fa[id]));
      assert(untranslated.length === 0, `View items still English under fa: ${untranslated.slice(0, 6).join(",")}`);
      const notPersian = ids.filter((id) => !PERSIAN.test(fa[id]) && !LATIN_OK.has(fa[id]) && !/CUBI/.test(fa[id]));
      assert(notPersian.length === 0, `View items with no Persian text: ${notPersian.slice(0, 6).join(",")}`);
      return { items: ids.length };
    });

    // 06 - defect B on the rail the user sees. Turkish has no inline family pack; its catalog does the work.
    await scenario("06", "Turkish paints the toolbar rail from its catalog instead of English", async () => {
      await pinWorkspaceLanguage(page, "tr");
      const rail = byId(await toolbarGroups(page));
      const ids = Object.keys(enRail).filter((id) => rail[id] !== undefined);
      assert(ids.length >= 4, `only ${ids.length} rail families matched by id under tr`);
      const changed = differing(enRail, rail).filter((id) => !LATIN_OK.has(enRail[id]));
      // Measured: 9 of 11 family names, WBS and the Gantt band being the Latin exceptions.
      assert(changed.length >= Math.max(1, ids.length - 3), `Turkish rail translated ${changed.length}/${ids.length} family captions`);
      // A Turkish caption is only evidence if it left the Latin script or is a word Turkish spells with Latin
      // letters ("Proje", "Etkinlikler"), so the check is "no key leaked" plus a recorded script count, not a
      // letter-class requirement.
      for (const id of changed) assert(!keyShaped(rail[id]), `rail ${id} renders a lookup key under tr: ${rail[id]}`);
      const turkishLetters = changed.filter((id) => SCRIPT.tr.test(rail[id])).length;
      await capture(page, "04-toolbar-rail-tr");
      return { translated: changed.length, of: ids.length, turkishLetters, sample: changed.slice(0, 4).map((id) => `${id}:${rail[id]}`) };
    });

    // 07 - Arabic exercises the second rtl direction on the same surface.
    await scenario("07", "Arabic mirrors the workspace and translates the menu titles", async () => {
      await pinWorkspaceLanguage(page, "ar");
      const root = await rootState(page);
      assert(root.workspaceDir === "rtl", `workspace direction under ar is ${root.workspaceDir}`);
      const ar = byId(await menuTriggers(page));
      const changed = differing(enTriggers, ar);
      assert(changed.length >= Object.keys(enTriggers).length - 2, `Arabic translated ${changed.length}/${Object.keys(enTriggers).length} menu titles`);
      for (const id of changed) {
        assert(ARABIC.test(ar[id]), `menu ${id} changed but carries no Arabic: ${ar[id]}`);
        assert(!keyShaped(ar[id]), `menu ${id} renders a key under ar`);
      }
      await capture(page, "05-menubar-ar");
      return { translated: changed.length };
    });

    // 08 - the census. One row per locale, counted from the DOM, recorded in the artifact and the ledger.
    await scenario("08", "the per-locale command-surface census is measured, not asserted", async () => {
      for (const locale of [...SHARED_TABLE_LOCALES, ...CATALOG_LOCALES]) {
        await pinWorkspaceLanguage(page, locale);
        const row = byId(await menuTriggers(page));
        const rail = byId(await toolbarGroups(page));
        const titles = differing(enTriggers, row).filter((id) => !LATIN_OK.has(enTriggers[id]));
        const families = differing(enRail, rail).filter((id) => !LATIN_OK.has(enRail[id]));
        const bad = Object.values(row).filter(keyShaped);
        assert(bad.length === 0, `${locale} renders a lookup key in the menu bar: ${bad.join(",")}`);
        // Each locale is pinned to the reach it actually has (see MENU_TITLE_FLOOR), which is what turns the
        // matrix's "eight-language coverage" sentence into a number that can move.
        assert(titles.length >= MENU_TITLE_FLOOR[locale], `${locale} translates ${titles.length} menu titles, pinned floor ${MENU_TITLE_FLOOR[locale]}`);
        census.push({
          locale,
          menuTitlesTranslated: titles.length,
          menuTitles: Object.keys(enTriggers).length,
          menuTitlesPinnedFloor: MENU_TITLE_FLOOR[locale],
          railFamiliesTranslated: families.length,
          railFamilies: Object.keys(enRail).length,
        });
        log(`  census ${JSON.stringify(census[census.length - 1])}`);
      }
      assert(census.length === 8, `census recorded ${census.length} locales`);
      await capture(page, "06-census-locale");
      return { locales: census.length, rows: census };
    });

    // 09 - no locale may leak a key, a placeholder or the word undefined into visible chrome.
    await scenario("09", "no offered locale exposes a raw key or undefined in the command surface", async () => {
      const offenders = {};
      for (const locale of ["en", "fa", "ru", "tr", "ar", "ja"]) {
        await pinWorkspaceLanguage(page, locale);
        const texts = await page.evaluate(`[...document.querySelectorAll("[data-desktop-menu],[data-desktop-item],[data-toolbar-group],button,summary,[role='tab']")]
          .map((node) => (node.textContent ?? "").trim() || node.getAttribute("aria-label") || "")
          .filter((text) => text.length > 0)`);
        const bad = texts.filter(keyShaped);
        if (bad.length) offenders[locale] = bad.slice(0, 5);
      }
      assert(Object.keys(offenders).length === 0, `raw keys reached the screen: ${JSON.stringify(offenders)}`);
      return { checked: 6 };
    });

    // 10 - the choice survives a reload, which is how a real operator returns to the app.
    await scenario("10", "the chosen locale survives a full reload", async () => {
      await pinWorkspaceLanguage(page, "ru");
      await page.navigate(`${baseUrl}/app?view=live`, "#cp-activity-grid tbody tr[data-activity-id]", "workspace after reload");
      await sleep(1600);
      const root = await rootState(page);
      assert(root.stored === "ru", `stored locale after reload is ${root.stored}`);
      assert(root.lang === "ru", `root lang after reload is ${root.lang}`);
      const row = byId(await menuTriggers(page));
      const changed = differing(enTriggers, row);
      assert(changed.length >= MENU_TITLE_FLOOR.ru, `after reload Russian translates ${changed.length} menu titles, pinned floor ${MENU_TITLE_FLOOR.ru}`);
      await capture(page, "07-after-reload-ru");
      return { stored: root.stored, translated: changed.length };
    });

    // 11 - and English is still exactly English afterwards, so no translation bled into the baseline.
    await scenario("11", "returning to English restores the recorded baseline exactly", async () => {
      await pinWorkspaceLanguage(page, "en");
      const row = byId(await menuTriggers(page));
      const rail = byId(await toolbarGroups(page));
      const bleed = Object.keys(enTriggers).filter((id) => row[id] !== enTriggers[id]);
      assert(bleed.length === 0, `English menu titles differ from the baseline: ${bleed.join(",")}`);
      const railBleed = Object.keys(enRail).filter((id) => rail[id] !== enRail[id]);
      assert(railBleed.length === 0, `English rail captions differ from the baseline: ${railBleed.join(",")}`);
      await capture(page, "08-back-to-en");
      return { restored: Object.keys(enTriggers).length };
    });

    assert(exceptions.length === 0, `exceptions: ${exceptions.join(" | ")}`);
    assert(consoleErrors.length === 0, `console errors: ${consoleErrors.join(" | ")}`);
    assert(apiFailures.length === 0, `API failures: ${JSON.stringify(apiFailures)}`);
  } finally {
    if (witness) await witness.stop();
    stampWitnessReport(report, scenarios);
    writeFileSync(join(outDir, "report.json"), JSON.stringify(report, null, 2));
    writeFileSync(join(evidenceDir, "report.json"), JSON.stringify(report, null, 2));
    chrome.stop();
  }

  log(`\nCommand-surface locale E2E: ${scenarios.filter((row) => row.status === "pass").length}/${scenarios.length} scenarios passed`);
  log(`Census: ${census.map((row) => `${row.locale}=${row.menuTitlesTranslated}/${row.menuTitles}`).join(" ")}`);
  log(`Screenshots: ${screenshots.join(", ")}`);
}

main().catch((error) => {
  process.stderr.write(`${error && error.stack ? error.stack : error}\n`);
  process.exitCode = 1;
});
