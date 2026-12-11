#!/usr/bin/env node
/**
 * UTIL-002d scratch probe: why did witness run 8 scenario 01 time out waiting for the shortcut
 * catalogue? The harness clicks [data-desktop-command="help.shortcuts"] and then waits for
 * dialog[data-desktop-dialog="shortcuts"].open. This probe reproduces only that much and reports
 * (a) every trigger for the command and whether it is visible, (b) the click's own throw, if any,
 * (c) how many shortcut dialog nodes exist, which of them are connected/open, and which other modal
 * dialogs are open at the same moment.
 *
 * Usage: CUBI_PREVIEW_URL=http://127.0.0.1:4377 node probe-shortcuts-open.mjs
 */
import { setTimeout as sleep } from "node:timers/promises";

const REPO = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c";
const { Page, launchChrome, waitForHttp } = await import(
  `file:///${REPO.replace(/ /g, "%20")}/apps/web/e2e/preview-e2e.mjs`
);
const baseUrl = process.env.CUBI_PREVIEW_URL || "http://127.0.0.1:4377";
const PROJECT = "preview-rps-01";

const errors = [];

function survey(label) {
  return {
    label,
    triggers: [...document.querySelectorAll('[data-desktop-command="help.shortcuts"]')].map((el) => ({
      tag: el.tagName.toLowerCase(),
      text: (el.textContent || "").replace(/\s+/g, " ").trim().slice(0, 40),
      visible: el.getClientRects().length > 0,
      disabled: el.hasAttribute("disabled") || el.getAttribute("aria-disabled") === "true",
      inPopup: Boolean(el.closest("[data-desktop-popup]")),
      popupHidden: el.closest("[data-desktop-popup]")?.hidden ?? null,
      connectedHost: Boolean(el.closest(".cp-workspace")),
    })),
    dialogs: [...document.querySelectorAll('dialog[data-desktop-dialog="shortcuts"]')].map((el) => ({
      open: el.open,
      connected: el.isConnected,
      rects: el.getClientRects().length,
      rows: el.querySelectorAll("[data-shortcut-id]").length,
      findRow: Boolean(el.querySelector('[data-shortcut-id="shortcut.find"]')),
      nextRow: Boolean(el.querySelector('[data-shortcut-id="shortcut.find-next"]')),
      parent: el.parentElement ? el.parentElement.className || el.parentElement.tagName.toLowerCase() : null,
    })),
    openModals: [...document.querySelectorAll("dialog[open]")].map((el) =>
      (el.dataset.desktopDialog ?? el.dataset.findDialog !== undefined ? "find" : el.dataset.desktopDialog) ||
      el.className),
    active: document.activeElement?.tagName ?? null,
  };
}

function clickFirstTrigger() {
  const trigger = document.querySelector('[data-desktop-command="help.shortcuts"]');
  if (!trigger) return "no trigger";
  try {
    trigger.click();
    return "clicked";
  } catch (error) {
    return "threw: " + String(error && error.message ? error.message : error);
  }
}

const health = await waitForHttp(`${baseUrl}/preview/health`, 40000);
if (!health) throw new Error("preview health failed");

const chrome = await launchChrome();
const page = new Page(chrome.cdp);
await page.initialize();
if (page.on) page.on("error", (e) => errors.push(String(e && e.message ? e.message : e)));

await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
const hasPersonas = await page.evaluate("Boolean(document.querySelector('.persona'))");
if (!hasPersonas) {
  await page.evaluate(`(async () => (await fetch("/preview/logout", { method: "POST", redirect: "manual" })).status)()`, { awaitPromise: true });
  await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, ".persona", "personas");
}
const loggedIn = await page.evaluate(`(() => {
  const button = [...document.querySelectorAll("form button")].find((b) => (b.textContent || "").trim().startsWith("Planner"));
  if (!button) return false;
  button.click();
  return true;
})()`);
if (!loggedIn) throw new Error("no Planner button");
await page.waitForSelector(`[data-project-id="${PROJECT}"]`, "project list", 30000);
await page.click(`[data-project-id="${PROJECT}"]`);
await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows", 40000);
await sleep(1500);
await page.evaluate('(() => document.documentElement.lang)()').then((lang) => console.log("lang", lang));

console.log("BEFORE " + JSON.stringify(await page.evaluate(`(${survey.toString()})("before")`), null, 1));
console.log("CLICK " + (await page.evaluate(`(${clickFirstTrigger.toString()})()`)));
await sleep(1200);
console.log("AFTER " + JSON.stringify(await page.evaluate(`(${survey.toString()})("after")`), null, 1));

// A second, deliberate route: the visible toolbar button rather than the first DOM match.
const toolbar = await page.evaluate(`(() => {
  const buttons = [...document.querySelectorAll('[data-desktop-command="help.shortcuts"]')].filter((el) => el.getClientRects().length > 0);
  if (!buttons.length) return "none visible";
  try { buttons[0].click(); } catch (error) { return "threw: " + String(error && error.message ? error.message : error); }
  return "clicked " + buttons.length + " visible";
})()`);
console.log("TOOLBAR " + toolbar);
await sleep(1200);
console.log("AFTER2 " + JSON.stringify(await page.evaluate(`(${survey.toString()})("after2")`), null, 1));
console.log("PAGE_ERRORS " + JSON.stringify(errors));
console.log("PROBE-DONE");
process.exit(0);
