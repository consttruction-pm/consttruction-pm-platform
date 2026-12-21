#!/usr/bin/env node
/**
 * Browser E2E for the Version 26 Calendars window.
 *
 * Drives the real preview on project preview-rps-01. The register, General tab,
 * Workweek tab and Exceptions tab read and write the persisted calendar master,
 * the immutable snapshot, the work-hour rules and exception facts through the
 * p6-calendar.v1 contracts. Every expected value is read back from the same
 * session's API, so no fixture data is injected into the page.
 *
 * Scenarios cover: seeded register, a real workweek edit that changes CPM,
 * split-shift editing on a working-time calendar, client-side overlap refusal,
 * create-from-base with inherited facts, exception add/remove, persistence
 * after reload, and the 1280x720 layout.
 *
 * Usage:
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4184 node e2e/calendars-v26.mjs
 */

import { copyFileSync, mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead } from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "2026-11-12";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const evidenceCommitSha = process.env.CUBI_EVIDENCE_COMMIT_SHA || null;
const outDir = join(artifactsDir, "calendars-v26");
const evidenceDir = join(artifactsDir, "..", "..", "..", "..", "docs", "workspace", "evidence", `calendars-v26-${evidenceDate}`);
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

const PROJECT = "preview-rps-01";
const TENANT = "cubi-preview-tenant";
const BASE_ID = "CUBI-RPS-CAL";
const TIME_ID = "CUBI-RPS-CAL-TIME";
const stamp = Date.now().toString(36).toUpperCase();
const newId = `RPS-E2E-CAL-${stamp}`;
const newName = "E2E Resource Calendar";
const exceptionDate = "2026-12-25";

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const scenarios = [];
const screenshots = [];

function log(message) {
  process.stdout.write(`${message}\n`);
}

function assert(condition, message) {
  if (!condition) throw new Error(`ASSERTION_FAILED: ${message}`);
}

function record(id, name, status, details = {}) {
  scenarios.push({ id, name, status, at: new Date().toISOString(), ...details });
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

const requestHeaders = `{
  "Content-Type": "application/json",
  "X-Tenant-Id": ${JSON.stringify(TENANT)},
  "X-Project-Id": ${JSON.stringify(PROJECT)},
  "X-Project-Revision": "7"
}`;

function calendarUrl(suffix = "") {
  return `/api/projects/${PROJECT}/p6/calendars${suffix}`;
}

function ref(id) {
  return `${calendarUrl("/")}${encodeURIComponent(id)}/1`;
}

const calendarState = `(() => {
  const page = document.querySelector("[data-calendar-page]");
  const rows = [...document.querySelectorAll("[data-calendar-row]")].map((row) => ({
    id: row.dataset.calendarId,
    version: row.dataset.calendarVersion,
    selected: row.getAttribute("aria-selected") === "true",
    cells: [...row.querySelectorAll("td")].map((cell) => (cell.textContent || "").trim()),
  }));
  const workdays = [...document.querySelectorAll("[data-calendar-workday]")].map((row) => ({
    weekday: Number(row.dataset.calendarWorkday),
    working: row.querySelector("[data-workday-working]")?.checked ?? null,
    hours: row.querySelector("[data-workday-hours]")?.value ?? null,
    shifts: row.querySelector("[data-workday-shifts]")?.value ?? null,
  }));
  const notice = page?.querySelector("[data-calendar-notice]");
  return {
    activeMenu: document.querySelector(".cp-workspace")?.dataset.activeMenu ?? null,
    toolbar: page?.querySelector(".cp-calendar-window-toolbar strong")?.textContent?.trim() ?? null,
    rows,
    activeTab: document.querySelector('[data-calendar-tab][aria-selected="true"]')?.dataset.calendarTab ?? null,
    caption: page?.querySelector(".cp-calendar-editor .cp-calendar-section-head span")?.textContent?.trim() ?? null,
    workdays,
    exceptionDates: [...document.querySelectorAll("[data-calendar-exception-delete]")].map((button) => button.dataset.calendarExceptionDelete),
    notice: notice ? { kind: notice.dataset.state, text: notice.textContent.trim() } : null,
    dialog: page?.querySelector(".cp-calendar-dialog")?.textContent?.trim() ?? null,
    newDisabled: Boolean(page?.querySelector('[data-calendar-action="new"]')?.disabled),
    baseSelect: page?.querySelector("[data-calendar-base]")?.value ?? null,
    baseDisabled: Boolean(page?.querySelector("[data-calendar-base]")?.disabled),
    baseHint: page?.querySelector("[data-calendar-base-hint]")?.textContent?.trim() ?? null,
    baseOptions: [...document.querySelectorAll("[data-calendar-base] option")].map((option) => option.value),
    monthTitle: page?.querySelector("[data-calendar-month-title]")?.textContent?.trim() ?? null,
    monthSelected: page?.querySelector("[data-calendar-month-selected]")?.textContent?.trim() ?? null,
    monthDays: [...document.querySelectorAll("[data-calendar-month-day]")].map((button) => ({
      date: button.dataset.calendarMonthDay,
      state: button.dataset.calendarMonthState,
      selected: button.getAttribute("aria-pressed") === "true",
    })),
    monthActions: [...document.querySelectorAll("[data-calendar-month-action]")].map((button) => ({
      action: button.dataset.calendarMonthAction,
      disabled: Boolean(button.disabled),
    })),
    tabs: [...document.querySelectorAll("[data-calendar-tab]")].map((button) => button.dataset.calendarTab),
  };
})()`;

const sharedDetails = `(() => {
  const main = document.querySelector(".cp-main[data-details-split]");
  const details = document.querySelector("#cp-details");
  return {
    collapsed: main?.dataset.detailsCollapsed ?? null,
    bottomDisplay: details ? getComputedStyle(details).display : null,
  };
})()`;

async function capture(page, name) {
  const file = `calendars-v26/${name}.png`;
  await page.screenshot(file);
  copyFileSync(join(artifactsDir, file), join(evidenceDir, `${name}.png`));
  screenshots.push(`${name}.png`);
  return file;
}

async function setLanguage(page, locale) {
  const changed = await page.evaluate(`(() => {
    const select = document.querySelector("[data-workspace-language]");
    if (!select) return false;
    select.value = ${JSON.stringify(locale)};
    if (select.value !== ${JSON.stringify(locale)}) return false;
    select.dispatchEvent(new Event("change", { bubbles: true }));
    return true;
  })()`);
  assert(changed, `language selector did not accept ${locale}`);
  await sleep(900);
}

async function openMenu(page, key, selector, label) {
  const clicked = await page.evaluate(`(() => {
    const buttons = [...document.querySelectorAll('[data-menu="${key}"]')];
    const button = buttons.find((entry) => entry.getClientRects().length > 0) ?? buttons[0];
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, `${key} menu button is missing`);
  await page.waitForSelector(selector, label, 20000);
  await sleep(500);
}

async function openCalendars(page) {
  await openMenu(page, "calendars", "[data-calendar-page] .cp-calendar-window-toolbar", "calendar register");
  await page.waitFor(`document.querySelectorAll("[data-calendar-row]").length > 0`, "calendar rows");
  await sleep(300);
}

async function selectCalendar(page, id) {
  await page.click(`[data-calendar-row][data-calendar-id="${id}"][data-calendar-version="1"]`);
  await page.waitForSelector('[data-calendar-tab="workweek"]', "calendar detail tabs");
  await sleep(500);
}

async function selectTab(page, tab) {
  await page.click(`[data-calendar-tab="${tab}"]`);
  await page.waitFor(`document.querySelector('[data-calendar-tab="${tab}"][aria-selected="true"]') !== null`, `${tab} tab`);
  await sleep(300);
}

async function api(page, method, path, body) {
  return page.evaluate(`(async () => {
    const response = await fetch(${JSON.stringify(path)}, {
      method: ${JSON.stringify(method)},
      headers: ${requestHeaders},
      ${body === undefined ? "" : `body: JSON.stringify(${JSON.stringify(body)}),`}
    });
    return { status: response.status, body: await response.json() };
  })()`, { awaitPromise: true });
}

async function readList(page) {
  return api(page, "GET", calendarUrl());
}

async function readCatalogRecord(page, id) {
  const list = await readList(page);
  return list.body.calendars.find((item) => item.calendar_id === id) ?? null;
}

async function readSnapshot(page, id) {
  return api(page, "GET", `${ref(id)}/snapshot`);
}

async function readWorkHours(page, id) {
  return api(page, "GET", `${ref(id)}/work-hours`);
}

async function readExceptions(page, id) {
  return api(page, "GET", `${ref(id)}/exceptions`);
}

async function setWorkday(page, weekday, { working, shifts }) {
  if (working !== undefined) {
    await page.evaluate(`(() => {
      const input = document.querySelector('[data-calendar-workday="${weekday}"] [data-workday-working]');
      if (!input) return false;
      if (input.checked !== ${working}) {
        input.checked = ${working};
        input.dispatchEvent(new Event("change", { bubbles: true }));
      }
      return true;
    })()`);
  }
  if (shifts !== undefined) {
    await page.setInput(`[data-calendar-workday="${weekday}"] [data-workday-shifts]`, shifts);
  }
}

async function saveWorkday(page, weekday) {
  await page.click(`[data-calendar-workday="${weekday}"] [data-workday-save="${weekday}"]`);
  await sleep(700);
}

async function main() {
  /* CI runs this harness with CUBI_PREVIEW_URL unset and never starts a server of its own, so the
     target has to be resolved through the shared boot helper: attach when the environment names a
     preview, otherwise boot a managed one on a free port with its own temp database. */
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
    contract: "cubi-calendars-v26.v1",
    baseUrl,
    gitHead: gitHead(),
    testedCodeSha,
    evidenceCommitSha,
    capturedAt: new Date().toISOString(),
    newCalendarId: newId,
    scenarios,
    screenshots,
    exceptions,
    consoleErrors,
    apiFailures,
  };

  function writeReport() {
    stampWitnessReport(report, scenarios);
    const json = `${JSON.stringify(report, null, 2)}\n`;
    writeFileSync(join(outDir, "calendars-v26.json"), json, "utf8");
    writeFileSync(join(evidenceDir, "calendars-v26.json"), json, "utf8");
  }

  try {
    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await sleep(400);
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, "form", "login");
    await page.evaluate(`(() => {
      const button = [...document.querySelectorAll("form button")].find((item) => (item.textContent || "").trim().startsWith("Planner"));
      if (!button) return false;
      button.click();
      return true;
    })()`);
    await page.waitForSelector('[data-project-id="preview-rps-01"]', "project selection");
    await page.click('[data-project-id="preview-rps-01"]');
    await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows");
    await sleep(1400);
    await setLanguage(page, "en");

    await openCalendars(page);

    /* Locale pin: the preview baseline renders Persian while this suite asserts the English catalog
       strings, so the verdict depended on whichever locale a previous scenario left in the profile
       (test-side:unpinned-locale). Scenarios below that need Persian call setLanguage(page, "fa")
       themselves; no expected value is relaxed by this pin. */
    await setLanguage(page, "en");

    await scenario("01", "پنجرهٔ Calendars فهرست تقویم‌ها را از سرور می‌خواند و پنل Details مشترک را بازنمی‌گذارد", async () => {
      await page.waitFor(`[...document.querySelectorAll("[data-calendar-row]")].some((row) => row.dataset.calendarId === ${JSON.stringify(BASE_ID)})`, "seeded calendar row");
      let state = await page.evaluate(calendarState);
      assert(state.activeMenu === "calendars", `active menu is ${state.activeMenu}`);
      const ids = state.rows.map((row) => row.id);
      assert(ids.includes(BASE_ID), `register is missing ${BASE_ID}: ${ids}`);
      assert(ids.includes(TIME_ID), `register is missing the split-shift calendar: ${ids}`);
      assert(state.newDisabled === false, "New is disabled although calendars exist");
      const list = await readList(page);
      assert(list.status === 200, `catalog status ${list.status}`);
      assert(list.body.calendars.map((item) => item.calendar_id).includes(BASE_ID), "API catalog is missing the base calendar");
      const layout = await page.evaluate(sharedDetails);
      assert(layout.collapsed === "true", `shared details still claim space: ${layout.collapsed}`);
      assert(layout.bottomDisplay === "none", `shared details are still rendered: ${layout.bottomDisplay}`);

      await selectCalendar(page, BASE_ID);
      state = await page.evaluate(calendarState);
      assert(state.caption === `${BASE_ID} / 1`, `selected caption ${state.caption}`);
      assert(state.tabs.join(",") === "general,workweek,month,exceptions,usage", `tabs ${state.tabs}`);
      const snapshot = await readSnapshot(page, BASE_ID);
      assert(snapshot.status === 200 && snapshot.body.kind === "calendar_snapshot", `snapshot ${snapshot.status}`);
      await capture(page, "01-calendar-register");
      return { ids, caption: state.caption, collapsed: layout.collapsed };
    });

    await scenario("02", "ویرایش روز کاری، ذخیرهٔ قاعدهٔ هفته کاری و تغییر نتیجهٔ زمان‌بندی", async () => {
      await selectTab(page, "workweek");
      let state = await page.evaluate(calendarState);
      const friday = state.workdays.find((day) => day.weekday === 4);
      assert(friday?.working === true, `Friday starts as a working day: ${JSON.stringify(friday)}`);
      await setWorkday(page, 4, { working: false });
      await saveWorkday(page, 4);
      await page.waitFor(`document.querySelector("[data-calendar-notice][data-state='ok']") !== null`, "workday notice");
      const rules = await readWorkHours(page, BASE_ID);
      assert(rules.status === 200, `work hours status ${rules.status}`);
      const stored = rules.body.work_hours.find((rule) => rule.kind === "standard_work_week" && rule.weekday === 4);
      assert(stored, "the Friday rule was not stored");
      assert(stored.is_working_day === false, `Friday rule ${JSON.stringify(stored)}`);
      const record = await readCatalogRecord(page, BASE_ID);
      assert(record.record_revision === 2, `master revision after workweek edit ${record.record_revision}`);
      await capture(page, "02-workweek-edited");
      return { fridayRule: stored, revision: record.record_revision };
    });

    await scenario("03", "ویرایش شیفت‌های تفکیک‌شده روی تقویم زمان‌دار و ذخیرهٔ دقیق بازه‌ها", async () => {
      await selectCalendar(page, TIME_ID);
      await selectTab(page, "workweek");
      let state = await page.evaluate(calendarState);
      assert(state.workdays.length === 7, `workday rows ${state.workdays.length}`);
      const monday = state.workdays.find((day) => day.weekday === 0);
      assert(monday?.shifts === "08:00-12:00, 13:00-17:00", `Monday shifts ${monday?.shifts}`);
      await setWorkday(page, 0, { shifts: "08:00-12:00, 13:00-17:00, 18:00-20:00" });
      await saveWorkday(page, 0);
      await page.waitFor(`document.querySelector("[data-calendar-notice][data-state='ok']") !== null`, "shift notice");
      const rules = await readWorkHours(page, TIME_ID);
      const standard = rules.body.work_hours.find((rule) => rule.kind === "standard_work_week" && rule.weekday === 0);
      const detailed = rules.body.work_hours.find((rule) => rule.kind === "standard_detailed_work_hours" && rule.weekday === 0);
      assert(detailed, "the detailed work-hour rule was not stored");
      assert(JSON.stringify(detailed.intervals) === JSON.stringify([["08:00", "12:00"], ["13:00", "17:00"], ["18:00", "20:00"]]), `intervals ${JSON.stringify(detailed.intervals)}`);
      assert(standard?.total_work_hours === "10", `standard hours ${standard?.total_work_hours}`);
      // Two new declarations (standard and detailed) each bump the master, so
      // the revision moves from 1 to 3.
      const record = await readCatalogRecord(page, TIME_ID);
      assert(record.record_revision === 3, `working-time master revision ${record.record_revision}`);
      await capture(page, "03-split-shifts");
      return { intervals: detailed.intervals, total: standard.total_work_hours, revision: record.record_revision };
    });

    await scenario("04", "بازه‌های هم‌پوشان پیش از ارسال رد می‌شوند و رکورد ذخیره‌شده تغییر نمی‌کند", async () => {
      await setWorkday(page, 0, { shifts: "08:00-12:00, 11:00-13:00" });
      await saveWorkday(page, 0);
      const state = await page.evaluate(calendarState);
      assert(state.notice?.kind === "error", `overlap notice ${JSON.stringify(state.notice)}`);
      assert(/non-overlapping|هم‌پوشانی/.test(state.notice?.text ?? ""), `overlap text ${state.notice?.text}`);
      const rules = await readWorkHours(page, TIME_ID);
      const detailed = rules.body.work_hours.find((rule) => rule.kind === "standard_detailed_work_hours" && rule.weekday === 0);
      assert(detailed?.intervals.length === 3, `stored intervals changed: ${JSON.stringify(detailed?.intervals)}`);
      await capture(page, "04-overlap-rejected");
      return { notice: state.notice.text, storedIntervals: detailed.intervals.length };
    });

    await scenario("05", "ایجاد تقویم جدید از تقویم پایه با تعریف، قواعد هفته کاری و تعطیلات کپی‌شده", async () => {
      await page.click('[data-calendar-action="new"]');
      await page.waitForSelector("[data-calendar-new-base]", "new calendar dialog");
      await page.setSelect("[data-calendar-new-base]", `${BASE_ID}|1`);
      await page.setInput("[data-calendar-new-id]", newId);
      await page.setInput("[data-calendar-new-version]", "1");
      await page.setInput("[data-calendar-new-name]", newName);
      await page.setSelect("[data-calendar-new-type]", "resource");
      await page.click('[data-calendar-action="new-submit"]');
      await page.waitFor(`document.querySelector('[data-calendar-row][data-calendar-id="${newId}"]') !== null`, "created calendar row");
      await sleep(600);
      const record = await readCatalogRecord(page, newId);
      assert(record, "created calendar is missing from the API catalog");
      assert(record.calendar_type === "resource", `created type ${record.calendar_type}`);
      assert(record.base_calendar_id === BASE_ID, `created base ${record.base_calendar_id}`);
      assert(record.record_revision === 1, `created revision ${record.record_revision}`);
      const snapshot = await readSnapshot(page, newId);
      assert(snapshot.status === 200, `created snapshot status ${snapshot.status}`);
      // Working-day snapshots omit a kind field by contract; their weekday set
      // is the authoritative shape. The frozen seeded holiday travels with the
      // copied snapshot instead of living in the exception overlay.
      assert(Array.isArray(snapshot.body.snapshot.working_weekdays), `created snapshot weekdays ${JSON.stringify(snapshot.body.snapshot.working_weekdays)}`);
      const copiedHolidays = snapshot.body.snapshot.holidays ?? [];
      assert(copiedHolidays.includes("2026-10-28"), `created snapshot holidays ${JSON.stringify(copiedHolidays)}`);
      const inheritedHours = await readWorkHours(page, newId);
      const inheritedFriday = inheritedHours.body.work_hours.find((rule) => rule.kind === "standard_work_week" && rule.weekday === 4);
      assert(inheritedFriday?.is_working_day === false, `inherited Friday rule ${JSON.stringify(inheritedFriday)}`);
      const inherited = await readExceptions(page, newId);
      assert(inherited.status === 200 && inherited.body.exceptions.length === 0, `created exceptions ${JSON.stringify(inherited.body.exceptions)}`);
      const state = await page.evaluate(calendarState);
      assert(state.rows.some((row) => row.id === newId), "created calendar is not in the register");
      await capture(page, "05-calendar-created");
      return {
        newId,
        revision: record.record_revision,
        copiedHolidays,
        inheritedWorkHourRules: inheritedHours.body.work_hours.length,
      };
    });

    await scenario("05b", "فیلد ارث‌بری تعطیلات و استثناها تقویم پایه را نشان می‌دهد، حذف و بازگردانی می‌شود", async () => {
      await selectCalendar(page, newId);
      await selectTab(page, "general");
      let state = await page.evaluate(calendarState);
      assert(state.baseSelect === `${BASE_ID}|1`, `initial base select ${state.baseSelect}`);
      assert(state.baseDisabled === true, "the base select is editable before Edit is pressed");
      assert(state.baseOptions.includes(BASE_ID + "|1"), `base options ${JSON.stringify(state.baseOptions)}`);

      await page.click('[data-calendar-action="edit"]');
      await page.waitFor(`document.querySelector("[data-calendar-base]")?.disabled === false`, "editable base select");
      await page.setSelect("[data-calendar-base]", "");
      await page.click('[data-calendar-action="save"]');
      await page.waitFor(`document.querySelector("[data-calendar-notice][data-state='ok']") !== null`, "clear-base notice");
      await sleep(400);
      let record = await readCatalogRecord(page, newId);
      assert(record.base_calendar_id === null, `base after clear ${record.base_calendar_id}`);
      state = await page.evaluate(calendarState);
      assert(state.baseSelect === "", `base select after clear ${state.baseSelect}`);
      assert(/does not inherit|ارث‌بری نمی‌کند/.test(state.baseHint ?? ""), `base hint after clear ${state.baseHint}`);
      await capture(page, "05b-base-cleared");

      await page.click('[data-calendar-action="edit"]');
      await page.waitFor(`document.querySelector("[data-calendar-base]")?.disabled === false`, "editable base select again");
      await page.setSelect("[data-calendar-base]", `${BASE_ID}|1`);
      await page.click('[data-calendar-action="save"]');
      await page.waitFor(`document.querySelector("[data-calendar-notice][data-state='ok']") !== null`, "restore-base notice");
      await sleep(400);
      record = await readCatalogRecord(page, newId);
      assert(record.base_calendar_id === BASE_ID, `base after restore ${record.base_calendar_id}`);
      assert(record.base_calendar_version === "1", `base version after restore ${record.base_calendar_version}`);
      state = await page.evaluate(calendarState);
      assert(state.baseSelect === `${BASE_ID}|1`, `base select after restore ${state.baseSelect}`);
      await capture(page, "05c-base-restored");
      return { cleared: true, restoredBase: record.base_calendar_id, revision: record.record_revision };
    });

    await scenario("06", "افزودن و حذف استثنا از جدول واقعی و تأیید از سرور", async () => {
      await selectCalendar(page, newId);
      await selectTab(page, "exceptions");
      await page.setInput('[data-calendar-exception-form] [name="date"]', exceptionDate);
      await page.setSelect('[data-calendar-exception-form] [name="mode"]', "nonwork");
      await page.click('[data-calendar-exception-form] button[type="submit"]');
      await page.waitFor(`document.querySelector('[data-calendar-exception-delete="${exceptionDate}"]') !== null`, "stored exception row");
      let listed = await readExceptions(page, newId);
      assert(listed.body.exceptions.length === 1, `exceptions after add ${listed.body.exceptions.length}`);
      await page.click(`[data-calendar-exception-delete="${exceptionDate}"]`);
      await page.waitFor(`document.querySelector('[data-calendar-exception-delete="${exceptionDate}"]') === null`, "removed exception row");
      await sleep(400);
      listed = await readExceptions(page, newId);
      assert(listed.body.exceptions.length === 0, `exceptions after remove ${listed.body.exceptions.length}`);
      const state = await page.evaluate(calendarState);
      assert(state.notice?.kind === "ok", `remove notice ${JSON.stringify(state.notice)}`);
      await capture(page, "06-exception-removed");
      return { remaining: listed.body.exceptions.map((item) => item.date) };
    });

    await scenario("06b", "شبکهٔ ماه، اقدام غیرکاری/استاندارد و اعمال ستونی روز هفته را روی داده ذخیره‌شده اجرا می‌کند", async () => {
      await selectCalendar(page, newId);
      await selectTab(page, "month");
      const tuesdays = ["2026-11-03", "2026-11-10", "2026-11-17", "2026-11-24"];
      const readDays = () => page.evaluate(calendarState);
      const dayState = async (iso) => (await readDays()).monthDays.find((item) => item.date === iso)?.state ?? null;
      const tuesdayStates = async () => {
        const state = await readDays();
        return tuesdays.map((iso) => state.monthDays.find((item) => item.date === iso)?.state ?? null);
      };

      /* The scenario inspects November 2026 because its day-cell assertions carry November ISO dates,
         while the calendar view opens on the current month. Captured in November the two coincided, so
         the suite silently measured "today" instead of the month its assertions describe; from December
         it failed on a product that behaves the same as it did the day before. Navigate to the month
         the assertions belong to - navigation is asserted at both ends, not assumed. */
      const MONTH_NAMES = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
      const monthTitle = () => page.evaluate(`document.querySelector("[data-calendar-month-title]")?.textContent ?? ""`);
      const monthIndex = async () => {
        const match = (await monthTitle()).match(/([A-Za-z]+)\s+(\d{4})/);
        return match ? Number(match[2]) * 12 + MONTH_NAMES.indexOf(match[1]) : -1;
      };
      const targetMonth = 2026 * 12 + MONTH_NAMES.indexOf("November");
      for (let step = 0; step < 36; step += 1) {
        const at = await monthIndex();
        assert(at >= 0, `calendar month title is not parseable while navigating: ${await monthTitle()}`);
        if (at === targetMonth) break;
        await page.click(at > targetMonth ? '[data-calendar-month-nav="prev"]' : '[data-calendar-month-nav="next"]');
        await sleep(320);
      }
      assert((await monthIndex()) === targetMonth, `the calendar never reached November 2026: ${await monthTitle()}`);

      let state = await readDays();
      assert(/November\s+2026/.test(state.monthTitle ?? ""), `month title ${state.monthTitle}`);
      assert(state.monthDays.length === 30, `November day cells ${state.monthDays.length}`);
      assert(await dayState("2026-11-01") === "nonwork", "Sunday is not marked nonwork");
      assert(await dayState("2026-11-02") === "workday", "Monday is not marked as a workday");
      assert(state.monthActions.every((item) => item.disabled), `actions start enabled ${JSON.stringify(state.monthActions)}`);

      await page.click('[data-calendar-month-day="2026-11-03"]');
      state = await readDays();
      assert(state.monthSelected === "2026-11-03", `selected date ${state.monthSelected}`);
      assert(state.monthActions.every((item) => item.disabled === false), "actions stay disabled after selecting a date");

      await page.click('[data-calendar-month-action="nonwork"]');
      await page.waitFor(`document.querySelector('[data-calendar-month-day="2026-11-03"]')?.dataset.calendarMonthState === "nonwork"`, "nonwork cell");
      let listed = await readExceptions(page, newId);
      assert(listed.body.exceptions.some((item) => item.date === "2026-11-03" && item.mode === "nonwork"), `stored nonwork ${JSON.stringify(listed.body.exceptions)}`);
      await capture(page, "06b-month-nonwork");

      await page.click('[data-calendar-month-day="2026-11-03"]');
      await page.click('[data-calendar-month-action="standard"]');
      await page.waitFor(`document.querySelector('[data-calendar-month-day="2026-11-03"]')?.dataset.calendarMonthState === "workday"`, "standard cell");
      listed = await readExceptions(page, newId);
      assert(!listed.body.exceptions.some((item) => item.date === "2026-11-03"), "the standard action did not remove the exception");

      await page.click('[data-calendar-month-day="2026-11-10"]');
      await page.click('[data-calendar-month-action="nonwork"]');
      await page.waitFor(`document.querySelector('[data-calendar-month-day="2026-11-10"]')?.dataset.calendarMonthState === "nonwork"`, "seed Tuesday before bulk");
      await page.click('[data-calendar-month-weekday="1"]');
      await page.waitFor(`${JSON.stringify(tuesdays)}.every((iso) => document.querySelector('[data-calendar-month-day="' + iso + '"]')?.dataset.calendarMonthState === "nonwork")`, "bulk Tuesday nonwork");
      listed = await readExceptions(page, newId);
      const storedTuesdays = tuesdays.filter((iso) => listed.body.exceptions.some((item) => item.date === iso && item.mode === "nonwork"));
      assert(storedTuesdays.length === tuesdays.length, `bulk stored Tuesdays ${JSON.stringify(storedTuesdays)}`);
      await capture(page, "06c-month-bulk-tuesdays");

      await page.click('[data-calendar-month-day="2026-11-03"]');
      await page.click('[data-calendar-month-action="standard"]');
      await page.waitFor(`document.querySelector('[data-calendar-month-day="2026-11-03"]')?.dataset.calendarMonthState === "workday"`, "first Tuesday reset");
      await page.click('[data-calendar-month-weekday="1"]');
      await page.waitFor(`${JSON.stringify(tuesdays)}.every((iso) => document.querySelector('[data-calendar-month-day="' + iso + '"]')?.dataset.calendarMonthState !== "nonwork")`, "bulk Tuesday reset");
      listed = await readExceptions(page, newId);
      assert(!listed.body.exceptions.some((item) => tuesdays.includes(item.date)), `bulk reset left ${JSON.stringify(listed.body.exceptions)}`);

      await page.click('[data-calendar-month-nav="next"]');
      await page.waitFor(`(document.querySelector("[data-calendar-month-title]")?.textContent ?? "").includes("December 2026")`, "next month title");
      await page.click('[data-calendar-month-nav="prev"]');
      await page.click('[data-calendar-month-nav="prev"]');
      await page.waitFor(`(document.querySelector("[data-calendar-month-title]")?.textContent ?? "").includes("October 2026")`, "previous month title");
      const october = await readDays();
      assert(october.monthDays.length === 31, `October day cells ${october.monthDays.length}`);
      await capture(page, "06d-month-previous");
      return { monthDays: state.monthDays.length, tuesdays, octoberDays: october.monthDays.length };
    });

    await scenario("07", "پس از بارگذاری کامل صفحه، تقویم جدید، شیفت‌ها و اثر قاعدهٔ هفته کاری باقی می‌مانند", async () => {
      await page.navigate(`${baseUrl}/app?project=${PROJECT}&view=live`, "body", "workspace");
      await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows after reload");
      await sleep(1200);
      await openCalendars(page);
      await page.waitFor(`document.querySelector('[data-calendar-row][data-calendar-id="${newId}"]') !== null`, "created calendar after reload");
      const timeRules = await readWorkHours(page, TIME_ID);
      const detailed = timeRules.body.work_hours.find((rule) => rule.kind === "standard_detailed_work_hours" && rule.weekday === 0);
      assert(detailed?.intervals.length === 3, `shift rules after reload ${JSON.stringify(detailed?.intervals)}`);
      const baseRules = await readWorkHours(page, BASE_ID);
      const friday = baseRules.body.work_hours.find((rule) => rule.kind === "standard_work_week" && rule.weekday === 4);
      assert(friday?.is_working_day === false, `Friday rule after reload ${JSON.stringify(friday)}`);
      const facts = await page.evaluate(`(async () => {
        const response = await fetch("/api/v1/workspace/control-room/read", { headers: ${requestHeaders} });
        return response.json();
      })()`, { awaitPromise: true });
      const a140 = facts.workspace.activities.find((activity) => activity.id === "A140");
      assert(a140, "A140 is missing from the workspace read model");
      assert(a140.cells["activity.early_finish"] === "2026-11-05", `A140 finish after workweek edit ${a140.cells["activity.early_finish"]}`);
      await capture(page, "07-persisted-after-reload");
      return { newId, intervals: detailed.intervals.length, fridayWorking: friday.is_working_day, finish: a140.cells["activity.early_finish"] };
    });

    await scenario("08", "پنجرهٔ Calendars در 1280×720 بدون بریدگی چیدمان رندر می‌شود", async () => {
      await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 720, deviceScaleFactor: 1, mobile: false });
      await sleep(600);
      await selectCalendar(page, TIME_ID);
      const layout = await page.evaluate(`(() => {
        const page = document.querySelector("[data-calendar-page]");
        const toolbar = page?.querySelector(".cp-calendar-window-toolbar");
        const register = page?.querySelector(".cp-calendar-register");
        const editor = page?.querySelector(".cp-calendar-editor");
        const box = (element) => {
          if (!element) return null;
          const rect = element.getBoundingClientRect();
          return { x: Math.round(rect.x), y: Math.round(rect.y), width: Math.round(rect.width), height: Math.round(rect.height) };
        };
        return {
          innerWidth: window.innerWidth,
          innerHeight: window.innerHeight,
          toolbar: box(toolbar),
          register: box(register),
          editor: box(editor),
          overflow: document.documentElement.scrollWidth > window.innerWidth,
        };
      })()`);
      assert(layout.innerWidth === 1280 && layout.innerHeight === 720, `viewport ${layout.innerWidth}x${layout.innerHeight}`);
      assert(layout.toolbar && layout.toolbar.width > 0, "toolbar is not rendered");
      assert(layout.register && layout.editor, "register or editor is missing");
      assert(layout.overflow === false, "the page has horizontal overflow at 1280");
      const shared = await page.evaluate(sharedDetails);
      assert(shared.collapsed === "true" && shared.bottomDisplay === "none", `shared details at 1280 ${JSON.stringify(shared)}`);
      await capture(page, "08-calendar-1280x720");
      return { ...layout, collapsed: shared.collapsed };
    });

    report.finishedAt = new Date().toISOString();
    writeReport();
    log(`\nScenarios: ${scenarios.filter((item) => item.status === "pass").length} passed, ${scenarios.filter((item) => item.status === "fail").length} failed`);
  } catch (error) {
    report.finishedAt = new Date().toISOString();
    writeReport();
    log(`\nFAILED: ${error && error.message ? error.message : error}`);
    process.exitCode = 1;
  } finally {
    if (witness) await witness.stop();
    try {
      await chrome.close();
    } catch {
      // The harness already has the failure reason; a close error must not mask it.
    }
  }
}

await main();
// The CDP socket and the child process keep the event loop alive even after the
// report is written; exit explicitly so a completed run cannot hang a terminal.
process.exit(process.exitCode ?? 0);
