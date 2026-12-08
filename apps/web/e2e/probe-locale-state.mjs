#!/usr/bin/env node
/**
 * Locale-state probe (stage: localeprobe).
 *
 * table-layout-line-numbers-prefs-v26 pins the workspace language to English at boot and still sees
 * Persian legends inside the User Preferences dialog ("قلم و رنگ جدول / ارتفاع ردیف / قالب باند"),
 * while the same pin makes English copy assertions pass in other suites. This probe measures the
 * language state at each step instead of guessing: the select value, documentElement.lang/dir, the
 * stored preference, and the legends rendered by two dialogs, before and after the change event.
 */
import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead } from "./preview-e2e.mjs";

const baseUrl = process.env.CUBI_PREVIEW_URL || "http://127.0.0.1:4731";
const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "probe";
const evidenceDir = join(artifactsDir, "..", "..", "..", "..", "docs", "workspace", "evidence", `locale-state-${evidenceDate}`);
const out = { probe: "locale-state", testedCodeSha: gitHead(), steps: [] };

function readState(page, label) {
  return page.evaluate(`(() => {
    const select = document.querySelector("select[data-workspace-language]") ?? document.querySelector("[data-workspace-language]");
    return {
      label: ${JSON.stringify(label)},
      url: location.pathname + location.search,
      selectValue: select?.value ?? null,
      selectOptions: select ? [...select.options].map((option) => option.value) : null,
      htmlLang: document.documentElement.getAttribute("lang"),
      htmlDir: document.documentElement.getAttribute("dir"),
      bodyDir: document.body ? getComputedStyle(document.body).direction : null,
      storedWorkspaceLocale: (() => { try { return localStorage.getItem("cubi:workspace-locale"); } catch { return "storage-blocked"; } })(),
      landingLocale: (() => { try { return localStorage.getItem("cubi:landing-locale"); } catch { return "storage-blocked"; } })(),
      sampleButton: [...document.querySelectorAll("[data-desktop-command], [data-desktop-menu]")].slice(0, 3).map((item) => item.textContent.trim()),
    };
  })()`);
}

function readLegends(page, selector) {
  return page.evaluate(`(() => {
    const dialog = document.querySelector(${JSON.stringify(selector)});
    return {
      open: Boolean(dialog?.open),
      legends: [...(dialog?.querySelectorAll("legend") ?? [])].map((legend) => legend.textContent.trim()),
      fieldsets: [...(dialog?.querySelectorAll("fieldset") ?? [])].length,
    };
  })()`);
}

async function main() {
  const chrome = await launchChrome();
  const page = new Page(chrome.cdp);
  await page.initialize();
  await waitForHttp(`${baseUrl}/preview/health`, 30000);
  await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });

  await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, "form", "login");
  out.steps.push(await readState(page, "login page"));
  await page.evaluate(`(() => {
    const button = [...document.querySelectorAll('button[name="role"]')].find((item) => item.value === "admin");
    button?.click();
    return Boolean(button);
  })()`);
  await page.waitForSelector('[data-project-id="preview-rps-01"]', "project selection");
  await page.click('[data-project-id="preview-rps-01"]');
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows");
  await sleep(1600);
  out.steps.push(await readState(page, "workspace after project open"));

  const applied = await page.evaluate(`(() => {
    const select = document.querySelector("select[data-workspace-language]") ?? document.querySelector("[data-workspace-language]");
    if (!select) return { found: false };
    const before = select.value;
    select.value = "en";
    const after = select.value;
    select.dispatchEvent(new Event("change", { bubbles: true }));
    return { found: true, before, after };
  })()`);
  out.steps.push({ label: "set select to en", ...applied });
  await sleep(1200);
  out.steps.push(await readState(page, "workspace after en change"));

  // Two dialogs that the suites assert English copy inside.
  await page.evaluate(`(() => {
    document.querySelector('[data-desktop-command="dialog.user-preferences"]')?.click();
    return true;
  })()`);
  await sleep(900);
  out.steps.push({ label: "user preferences", ...(await readLegends(page, 'dialog[data-desktop-dialog="user-preferences"]')) });
  await page.evaluate(`(() => { document.querySelector('dialog[open] button[formmethod="dialog"]')?.click(); return true; })()`);
  await sleep(400);

  await page.evaluate(`(() => {
    document.querySelector('[data-desktop-command="dialog.columns"]')?.click();
    return true;
  })()`);
  await sleep(900);
  out.steps.push({ label: "columns dialog", ...(await readLegends(page, "[data-p6-columns-dialog]")) });

  mkdirSync(evidenceDir, { recursive: true });
  writeFileSync(join(evidenceDir, "locale-state.json"), JSON.stringify(out, null, 2));
  console.log(JSON.stringify(out, null, 2));
  page.cdp.close();
  chrome.cdp.close();
  await chrome.stop();
}

await main();
