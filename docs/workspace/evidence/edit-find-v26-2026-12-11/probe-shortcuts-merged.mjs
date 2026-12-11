#!/usr/bin/env node
/**
 * UTIL-002d scratch probe for witness run 10 (merged head 692f59275), which failed scenario 01 with
 * WAIT_TIMEOUT: shortcut catalogue although apps/web/src is byte-identical to run 9's head (git diff
 * f5c5e00eb..692f59275 -- apps/web/src is empty) and the rebuilt bundle has the same md5. So the
 * question is not what changed in the code but what state the page was in. This probe records, for the
 * first visible [data-desktop-command="help.shortcuts"] control: its ancestor chain, whether a
 * programmatic .click() opens dialog[data-desktop-dialog="shortcuts"], how many such nodes exist and
 * whether the opened node is still connected afterwards, and then repeats the activation with a real
 * CDP mouse click on the same node and on [data-toolbar-command="toolbar.help"], the entry the
 * keyboard line's own witness (activity-shortcuts-v26.mjs:214) uses.
 *
 * Usage: CUBI_PREVIEW_URL=http://127.0.0.1:4377 node probe-shortcuts-merged.mjs
 */
import { setTimeout as sleep } from "node:timers/promises";

const REPO = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c";
const { Page, launchChrome, waitForHttp } = await import(
  `file:///${REPO.replace(/ /g, "%20")}/apps/web/e2e/preview-e2e.mjs`
);
const baseUrl = process.env.CUBI_PREVIEW_URL || "http://127.0.0.1:4377";
const PROJECT = "preview-rps-01";
const TRIGGER = '[data-desktop-command="help.shortcuts"]';
const DIALOG = 'dialog[data-desktop-dialog="shortcuts"]';

function survey(label) {
  const chain = (el) => {
    const out = [];
    for (let node = el.parentElement; node && out.length < 6; node = node.parentElement) {
      const id = Object.keys(node.dataset)
        .filter((key) => key !== "desktopCommand")
        .map((key) => `${key}=${node.dataset[key]}`)
        .join(",");
      out.push(`${node.tagName.toLowerCase()}.${(node.className || "").split(" ")[0]}${id ? `[${id}]` : ""}`);
    }
    return out.join(" < ");
  };
  return {
    label,
    lang: document.documentElement.lang,
    activeWindow: document.querySelector(".cp-workspace")?.dataset.activeMenu ?? null,
    triggers: [...document.querySelectorAll('[data-desktop-command="help.shortcuts"]')].map((el) => ({
      tag: el.tagName.toLowerCase(),
      text: (el.textContent || "").replace(/\s+/g, " ").trim().slice(0, 30),
      visible: el.getClientRects().length > 0,
      rects: el.getClientRects().length,
      disabled: el.hasAttribute("disabled") || el.getAttribute("aria-disabled") === "true",
      chain: chain(el),
    })),
    dialogs: [...document.querySelectorAll('dialog[data-desktop-dialog="shortcuts"]')].map((el) => ({
      open: el.open,
      connected: el.isConnected,
      rows: el.querySelectorAll("[data-shortcut-id]").length,
      findRow: Boolean(el.querySelector('[data-shortcut-id="shortcut.find"]')),
    })),
    openModals: [...document.querySelectorAll("dialog[open]")].map(
      (el) => el.dataset.desktopDialog ?? (el.hasAttribute("data-find-dialog") ? "find" : el.className),
    ),
  };
}

const read = (tag) =>
  page.evaluate(`(${survey.toString()})(${JSON.stringify(tag)})`).then((v) => console.log(tag, JSON.stringify(v, null, 1)));

const health = await waitForHttp(`${baseUrl}/preview/health`, 40000);
if (!health) throw new Error("preview health failed");

const chrome = await launchChrome();
const page = new Page(chrome.cdp);
await page.initialize();
const errors = [];
if (page.on) page.on("error", (e) => errors.push(String(e?.message ?? e)));

await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
const hasPersonas = await page.evaluate('Boolean(document.querySelector(".persona"))');
if (!hasPersonas) {
  await page.evaluate('fetch("/preview/logout", { method: "POST", redirect: "manual" }).then((r) => r.status)', { awaitPromise: true });
  await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, ".persona", "personas");
}
await page.evaluate(`(() => {
  const button = [...document.querySelectorAll("form button")].find((b) => (b.textContent || "").trim().startsWith("Planner"));
  button?.click();
  return Boolean(button);
})()`);
await page.waitForSelector(`[data-project-id="${PROJECT}"]`, "project list", 30000);
await page.click(`[data-project-id="${PROJECT}"]`);
await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows", 40000);
await sleep(1200);
// The witness sets English before scenario 01, so the probe does the same.
await page.evaluate(`(() => {
  const select = document.querySelector("[data-workspace-language]");
  if (!select) return false;
  select.value = "en";
  select.dispatchEvent(new Event("change", { bubbles: true }));
  return true;
})()`);
await sleep(1200);

console.log(
  "SERVED_BUNDLE",
  JSON.stringify(
    await page.evaluate(`(async () => {
      const response = await fetch("/dist/web/src/main.bundle.js");
      const buffer = await response.arrayBuffer();
      const digest = await crypto.subtle.digest("SHA-256", buffer);
      return {
        status: response.status,
        bytes: buffer.byteLength,
        sha256: [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join(""),
      };
    })()`, { awaitPromise: true }),
  ),
);
await read("BEFORE");

// 1. exactly what the witness does: programmatic click on the first eligible trigger
const first = await page.evaluate(`(() => {
  const trigger = [...document.querySelectorAll(${JSON.stringify(TRIGGER)})].find(
    (el) => el.getClientRects().length > 0 && !el.disabled && el.getAttribute("aria-disabled") !== "true");
  if (!trigger) return "none eligible";
  trigger.click();
  return "clicked " + trigger.tagName.toLowerCase() + ":" + (trigger.textContent || "").trim().slice(0, 20);
})()`);
console.log("PROGRAMMATIC", first);
await sleep(1500);
await read("AFTER_PROGRAMMATIC");

// 2. a real CDP mouse click on the same node, via the keyboard line's toolbar entry
const box = await page.evaluate(`(() => {
  const el = document.querySelector('[data-toolbar-command="toolbar.help"]');
  if (!el) return null;
  const r = el.getBoundingClientRect();
  return { x: r.x + r.width / 2, y: r.y + r.height / 2, text: (el.textContent || "").trim().slice(0, 20) };
})()`);
console.log("TOOLBAR_HELP_BOX", JSON.stringify(box));
if (box) {
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mousePressed", x: box.x, y: box.y, button: "left", clickCount: 1 });
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseReleased", x: box.x, y: box.y, button: "left", clickCount: 1 });
  await sleep(1500);
  await read("AFTER_MOUSE_TOOLBAR_HELP");
}
console.log("PAGE_ERRORS", JSON.stringify(errors));
console.log("PROBE-DONE");
process.exit(0);
