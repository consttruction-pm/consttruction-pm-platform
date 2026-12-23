#!/usr/bin/env node
/**
 * ADM-004c browser witness: the Admin Preferences Time Period abbreviations label the served
 * workspace's duration cells, observed in the served Preview.
 *
 * Help v26 authority: `docs/reference/help/administration-v26/pages.txt:2035-2047` ("Set
 * abbreviations for displaying time (P6 Professional Only)", ch. 4 of G57530-01, footer "Page 4 of
 * 7"; "In the Time Period Abbreviations section, type the abbreviations you want to use when
 * displaying each time period.") read with `docs/reference/help/engineering-v26/pages.txt:36910`
 * (printed p. 173 of 187: "For each time period increment, specify the abbreviation you want to use
 * when displaying time unit values") and `:36942` (printed p. 174: "Show Duration Label: Mark to
 * display the time unit abbreviation with the duration value."), is matrix row "Set abbreviations
 * for displaying time (P6 Professional Only)" at printed p. 461 of
 * docs/qa/tools/v26-help-parity-audit/help-coverage-matrix.tsv. Line 3 flipped that row to MATCH in
 * `fd7a41b78` (#2620) from code and unit tests: `apps/web/src/workspace-formats.ts` now threads
 * `formats.timeAbbreviations` through `unitLabel`, and `apps/web/src/main.ts` fills that field from
 * the stored preferences row and clears its cache when the administrator saves. Nothing had shown
 * the served app doing it in a browser.
 *
 * This harness does exactly that on the full-stack preview (`construction_pm.preview`, temporary
 * SQLite `--reset`, admin persona, no mocks, no fixtures standing in for the read model):
 * the five fields are read from the painted tab, the user's own "Show Duration Label" switch
 * (Edit > User Preferences, the `durations.showLabel` control the same Help names on p. 174) makes
 * the served grid print a unit at all, and the administrator's stored abbreviations then relabel
 * the real `activity.planned_duration` cells without a reload, survive a reload and a window
 * switch, obey the dialog's own 12-character guard, and fall back to the shipped spelling when a
 * field is left blank.
 *
 * Usage:
 *   node e2e/admin-time-abbreviations-v26.mjs
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4174 node e2e/admin-time-abbreviations-v26.mjs
 *
 * Output: `e2e/artifacts/admin-time-abbreviations-v26/witness.json` (gitignored) plus frames. Nothing
 * from the run is committed - the probe is the artifact, per the owner's 2026-12-18 directive.
 */

import { mkdirSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import {
  Page,
  artifactsDir,
  gitHead,
  launchChrome,
  pinWorkspaceLanguage,
  waitForHttp,
} from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

const baseUrl = process.env.CUBI_PREVIEW_URL || null;
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const PROJECT = "preview-rps-01";
// HS-008: the directory has to be the harness file's own stem. The witness workflow judges
// `apps/web/e2e/artifacts/<harness>` (`.github/workflows/line5-browser-witness.yml:305`), so writing the report
// under a shorter name made every CI run refuse it as `no_evidence_json` on top of a walk that had passed -
// measured on run 51046911795, 6 of 6 scenarios pass with no noise and a still-red verdict step. No document
// cites the old path, so the rename moves the evidence rather than breaking a pointer to it.
const outDir = join(artifactsDir, "admin-time-abbreviations-v26");
const reportDir = join(tmpdir(), "admin-time-abbreviations");
mkdirSync(outDir, { recursive: true });
mkdirSync(reportDir, { recursive: true });

/** The five fields ch. 14 printed p. 173 asks for, in the order the tab paints them. */
const PRINTED_FIELDS = [
  ["abbreviationHour", "Hour", "h"],
  ["abbreviationDay", "Day", "d"],
  ["abbreviationWeek", "Week", ""],
  ["abbreviationMonth", "Month", ""],
  ["abbreviationYear", "Year", ""],
];

/** What the administrator types here - five spellings no two of which collide. */
const CUSTOM = {
  abbreviationHour: "hr",
  abbreviationDay: "dy",
  abbreviationWeek: "wk",
  abbreviationMonth: "mn",
  abbreviationYear: "yr",
};

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const preferenceWrites = [];
const layoutWrites = [];
const sessionWrites = [];
const scheduleWrites = [];
const scenarios = [];
const screenshots = [];

function log(message) {
  process.stdout.write(`${message}\n`);
}

function assert(condition, message) {
  if (!condition) throw new Error(`ASSERTION_FAILED: ${message}`);
}

function record(id, name, status, details = {}) {
  scenarios.push({ id, name, at: new Date().toISOString(), ...details, status });
  log(`  ${status.toUpperCase()} ${id}. ${name}`);
}

async function scenario(id, name, body) {
  log(`\n[${id}] ${name}`);
  const details = (await body()) ?? {};
  record(id, name, "pass", details);
  return details;
}

async function capture(page, name) {
  const file = `admin-time-abbreviations-v26/${name}.png`;
  await page.screenshot(file);
  screenshots.push(file);
}

/**
 * A desktop-menu command, clicked the way a user reaches it.
 *
 * The menu items are in the document while their menu is closed but have no boxes, so a single
 * sample races the paint; the row is polled until it is visible, which is what the row-79 helper
 * learned to do after one reload flake.
 */
async function runDesktopCommand(page, menuId, command) {
  const opened = await page.evaluate(`(() => {
    const trigger = document.querySelector('[data-desktop-menu="${menuId}"]');
    if (!trigger) return { found: false };
    if (trigger.getAttribute("aria-expanded") !== "true") trigger.click();
    return { found: true, expanded: trigger.getAttribute("aria-expanded") };
  })()`);
  assert(opened.found, `the ${menuId} menu is missing from the served shell`);
  await sleep(300);
  let clicked = false;
  const deadline = Date.now() + 6000;
  while (Date.now() < deadline && !clicked) {
    clicked = await page.evaluate(`(() => {
      const item = [...document.querySelectorAll('[data-desktop-command="${command}"]')]
        .find((entry) => entry.getClientRects().length > 0);
      if (!item || item.hasAttribute("disabled")) return false;
      item.click();
      return true;
    })()`);
    if (!clicked) await sleep(200);
  }
  assert(clicked, `${menuId} > ${command} is missing, hidden or disabled`);
  await sleep(500);
}

async function openAdministration(page) {
  await runDesktopCommand(page, "administration", "admin.preferences");
  await page.waitFor(
    `Boolean(document.querySelector("[data-administration-page] [data-admin-tab]"))`,
    "administration tabs",
    60000,
  );
  await sleep(400);
}

async function openAdminTab(page, key) {
  await page.click(`[data-administration-page] [data-admin-tab="${key}"]`);
  await page.waitFor(
    `document.querySelector("[data-administration-page] [data-admin-body]")?.dataset.adminActiveTab === ${JSON.stringify(key)}`,
    `administration ${key} tab`,
    30000,
  );
  await sleep(400);
}

/** Everything the Time Periods tab paints for the abbreviations, read from its own nodes. */
const timePeriodsState = `(() => {
  const host = document.querySelector("[data-administration-page]");
  const body = host?.querySelector("[data-admin-body]");
  const form = host?.querySelector("[data-admin-preferences-form]");
  const text = (node) => (node?.textContent ?? "").replace(/\\s+/g, " ").trim();
  const fields = [...(host?.querySelectorAll("[data-admin-abbreviation]") ?? [])].map((field) => ({
    key: field.dataset.adminAbbreviation,
    name: field.name,
    maxlength: field.getAttribute("maxlength"),
    value: field.value,
    disabled: field.disabled,
    label: field.closest("label")?.querySelector("span")?.textContent?.trim() ?? null,
  }));
  return {
    activeTab: body?.dataset.adminActiveTab ?? null,
    fields,
    hint: text(host?.querySelector("[data-admin-abbreviation-hint]")),
    meta: text(form?.querySelector("[data-admin-preferences-meta]")),
    notice: text(host?.querySelector("[data-admin-notice]")),
    save: Boolean(form?.querySelector('button[type="submit"]')),
  };
})()`;

/**
 * Submit the Time Periods tab's form and return the notices the client painted.
 *
 * Measured rather than assumed (D:\Temp\row83\tp-submit-2.log): the save paints
 * "Preferences saved." into `[data-admin-notice]`, and the very next repaint replaces the whole
 * Administration window - the remount answers on the preferences tab - so the notice is never in
 * the live DOM once the reload settles. The observer's stream, armed before the submit, is
 * therefore the observation; waiting on the node races the remount and loses, which is what the
 * first run of this harness did.
 */
async function saveAdminPreferences(page) {
  const armed = await page.evaluate(`(() => {
    const root = document.querySelector("[data-administration-page]");
    if (!root) return false;
    window.__abbrevNotices = [];
    const read = () => {
      const node = document.querySelector("[data-admin-notice]");
      const text = (node?.textContent ?? "").replace(/\\s+/g, " ").trim();
      if (text && window.__abbrevNotices[window.__abbrevNotices.length - 1] !== text) {
        window.__abbrevNotices.push(text);
      }
    };
    read();
    window.__abbrevObserver = new MutationObserver(read);
    window.__abbrevObserver.observe(document.body, { childList: true, subtree: true });
    return true;
  })()`);
  assert(armed, "the Administration window is missing");
  const submitted = await page.evaluate(`(() => {
    const form = document.querySelector('[data-administration-page] [data-admin-preferences-form]');
    if (!form) return false;
    form.requestSubmit();
    return true;
  })()`);
  assert(submitted, "the Time Periods tab's preferences form is missing");
  await page.waitFor(
    `/saved|not saved/i.test((window.__abbrevNotices ?? []).join(" | "))`,
    "preferences save notice",
    20000,
  );
  await page.waitFor(`(() => {
    const body = document.querySelector('[data-administration-page] [data-admin-body]');
    return Boolean(body) && Boolean(body.querySelector('[data-admin-preferences-form]'));
  })()`, "remounted preferences form", 30000);
  await sleep(1500);
  return page.evaluate(`(() => {
    window.__abbrevObserver?.disconnect();
    return {
      notices: window.__abbrevNotices ?? [],
      activeTab: document.querySelector('[data-administration-page] [data-admin-body]')?.dataset.adminActiveTab ?? null,
    };
  })()`);
}

/** The stored row as the server answers it, read on the page's own session. */
async function readPreferencesRow(page) {
  return page.evaluate(`(async () => {
    const response = await fetch("/api/projects/${PROJECT}/administration/preferences");
    const body = await response.json().catch(() => null);
    return {
      status: response.status,
      contract: body?.contract_version ?? null,
      revision: body?.revision ?? null,
      timePeriods: body?.time_periods ?? null,
    };
  })()`, { awaitPromise: true });
}

/** The painted duration cells, by activity id, exactly as the grid prints them. */
const gridDurations = `(() => {
  const grid = document.querySelector("#cp-activity-grid");
  const rows = [...(grid?.querySelectorAll("tbody tr[data-activity-id]") ?? [])].slice(0, 8);
  return rows.map((row) => ({
    id: row.dataset.activityId,
    planned: (row.querySelector('[data-column-id="activity.planned_duration"]')?.textContent ?? "").trim(),
    remaining: (row.querySelector('[data-column-id="activity.remaining_duration"]')?.textContent ?? "").trim(),
  }));
})()`;

/** Edit > User Preferences: the two label switches and the dialog's own formatted samples. */
const PREFS_DIALOG = 'dialog[data-desktop-dialog="user-preferences"]';

async function openUserPreferences(page) {
  await runDesktopCommand(page, "edit", "dialog.user-preferences");
  await page.waitFor(
    `Boolean(document.querySelector('${PREFS_DIALOG}[open] [name="formats.durations.showLabel"]'))`,
    "user preferences dialog",
    25000,
  );
  await sleep(400);
}

const userPreferencesState = `(() => {
  const dlg = document.querySelector('${PREFS_DIALOG}');
  if (!dlg) return null;
  const box = (name) => dlg.querySelector('[name="' + name + '"]');
  return {
    open: dlg.open,
    durationUnit: box("formats.durations.unit")?.value ?? null,
    durationLabel: box("formats.durations.showLabel")?.checked ?? null,
    unitsLabel: box("formats.units.showLabel")?.checked ?? null,
    subUnit: box("formats.durations.subUnit")?.checked ?? null,
    samples: [...dlg.querySelectorAll("[data-preference-sample]")].map((out) => ({
      key: out.dataset.preferenceSample,
      text: out.textContent.trim(),
    })),
    durationLabelLegend: box("formats.durations.showLabel")?.closest("label")?.textContent?.replace(/\\s+/g, " ").trim() ?? null,
  };
})()`;

async function markDurationLabel(page) {
  const marked = await page.evaluate(`(() => {
    const box = document.querySelector('${PREFS_DIALOG} [name="formats.durations.showLabel"]');
    if (!box) return false;
    if (!box.checked) box.click();
    return box.checked === true;
  })()`);
  assert(marked, "the Show Duration Label switch would not turn on");
  await sleep(500);
}

async function submitUserPreferences(page) {
  const submitted = await page.evaluate(`(() => {
    const form = document.querySelector('${PREFS_DIALOG} form[data-dialog-form="user-preferences"]');
    if (!form) return false;
    const button = [...form.querySelectorAll('[data-dialog-ok]')].find((b) => b.getClientRects().length > 0);
    if (button) button.click(); else form.requestSubmit();
    return true;
  })()`);
  assert(submitted, "the user preferences form is missing");
  await page.waitFor(
    `document.querySelector('${PREFS_DIALOG}')?.open !== true`,
    "user preferences closed",
    20000,
  );
  await sleep(1200);
}

async function main() {
  let witness = null;
  let chrome = null;
  let threw = null;
  let report = null;
  const root = baseUrl?.replace(/\/$/, "") ?? null;

  try {
    witness = await ensurePreview(root, log);
    const origin = witness.baseUrl;
    await waitForHttp(`${origin}/preview/health`, 20000);

    chrome = await launchChrome();
    const page = new Page(chrome.cdp);
    await page.initialize();
    page.cdp.on("Runtime.exceptionThrown", (params) => {
      exceptions.push(params.exceptionDetails?.exception?.description ?? params.exceptionDetails?.text ?? "unknown exception");
    });
    page.cdp.on("Runtime.consoleAPICalled", (params) => {
      if (params.type !== "error") return;
      consoleErrors.push((params.args ?? []).map((arg) => arg.value ?? arg.description ?? arg.type).join(" "));
    });
    page.cdp.on("Network.requestWillBeSent", (params) => {
      const target = params.request?.url ?? "";
      if (!target.includes("/api/")) return;
      const mutating = ["POST", "PUT", "PATCH", "DELETE"].includes(params.request?.method);
      if (target.includes(`/api/projects/${PROJECT}/administration/preferences`)) {
        preferenceWrites.push({ method: params.request.method, url: target });
      } else if (mutating && target.includes(`/api/projects/${PROJECT}/p6/layouts/`)) {
        // Edit > User Preferences stores the label switch with the saved layout, exactly as that
        // dialog's own note says; it is the witness's own UI state, not schedule data.
        layoutWrites.push({ method: params.request.method, url: target });
      } else if (mutating && /\/api\/projects\/[^/]+\/(open|close)$/.test(target)) {
        // The preview's own project-open handshake, once per workspace boot (the reload is a boot).
        sessionWrites.push({ method: params.request.method, url: target });
      } else if (mutating) {
        scheduleWrites.push({ method: params.request.method, url: target });
      }
    });
    page.cdp.on("Network.responseReceived", (params) => {
      const target = params.response?.url ?? "";
      if (target.includes("/api/") && params.response.status >= 400) {
        apiFailures.push({ status: params.response.status, url: target });
      }
    });

    report = {
      contract: "cubi-admin-time-abbreviations-v26.v1",
      baseUrl: origin,
      gitHead: gitHead(),
      testedCodeSha,
      capturedAt: new Date().toISOString(),
      row: "help-coverage-matrix - 12 Administration / Set abbreviations for displaying time (P6 Professional Only), printed p. 461",
      clauses: [
        "the five abbreviation fields of ch. 14 printed p. 173 are painted with the stored values",
        "the served duration cells print a unit only when the user's own label switch is on",
        "the stored abbreviations relabel the served cells without a reload",
        "the labels survive a reload and a window switch",
        "the 12-character guard and the blank-means-shipped-spelling fallback hold",
        "the only writes are the preferences row, the user's own saved layout and the preview's project-open handshake",
      ],
      project: PROJECT,
      scenarios,
      screenshots,
      exceptions,
      consoleErrors,
      apiFailures,
      preferenceWrites,
      layoutWrites,
      sessionWrites,
      scheduleWrites,
    };

    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await sleep(400);
    await page.navigate(`${origin}/preview/login?next=%2Fapp%3Fview%3Dlive`, "form", "login");
    const adminClicked = await page.evaluate(`(() => {
      const button = document.querySelector('form.persona button[value="admin"]');
      if (!button) return false;
      button.click();
      return true;
    })()`);
    assert(adminClicked, "the admin persona login button is missing");
    await page.waitForSelector(`[data-project-id="${PROJECT}"]`, "project chooser", 60000);
    await page.click(`[data-project-id="${PROJECT}"]`);
    await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows", 90000);
    await sleep(1200);
    // Every label asserted below is the client's English half; the workspace starts in Persian.
    await pinWorkspaceLanguage(page, "en");
    await page.waitFor(`Boolean(document.querySelector("#cp-activity-grid tbody tr[data-activity-id]"))`, "repainted grid", 60000);
    await sleep(1500);

    const rowBefore = await readPreferencesRow(page);
    assert(rowBefore.status === 200, `preferences read failed: ${rowBefore.status}`);

    await scenario("01", "the Time Periods tab paints ch. 14 p. 173's five fields with the stored values and reads nothing", async () => {
      await openAdministration(page);
      await openAdminTab(page, "time-periods");
      const state = await page.evaluate(timePeriodsState);
      assert(state.activeTab === "time-periods", `active tab: ${state.activeTab}`);
      assert(state.save === true, "the admin persona has no Save control");
      assert(state.fields.length === 5, `field count: ${JSON.stringify(state.fields.map((f) => f.key))}`);
      assert(
        JSON.stringify(state.fields.map((field) => [field.key, field.label, field.value, field.maxlength, field.disabled]))
          === JSON.stringify(PRINTED_FIELDS.map(([key, label, value]) => [key, label, value, "12", false])),
        `fields: ${JSON.stringify(state.fields)}`,
      );
      // The tab says what the values are for, in the same breath as the guard it owns.
      assert(/p\. 173 asks for one abbreviation per increment/.test(state.hint), `hint: ${state.hint.slice(0, 200)}`);
      assert(/twelve-character guard on these five fields is CUBI's own storage limit/.test(state.hint), `guard line: ${state.hint.slice(0, 240)}`);
      assert(/label time-unit values in the workspace's duration and unit cells/.test(state.hint), `purpose line: ${state.hint.slice(0, 240)}`);
      assert(/^Revision \d+$/.test(state.meta), `meta: ${state.meta}`);
      const puts = preferenceWrites.filter((entry) => entry.method === "PUT").length;
      assert(puts === 0, `reading the tab wrote the preferences row: ${JSON.stringify(preferenceWrites)}`);
      await capture(page, "01-time-periods-tab");
      return {
        fields: state.fields.map((field) => `${field.key}=${field.value || "(blank)"}`),
        meta: state.meta,
        hint: state.hint.slice(0, 160),
        storedContract: rowBefore.contract,
        storedRevision: rowBefore.revision,
        storedAbbreviations: rowBefore.timePeriods,
      };
    });

    await scenario("02", "the served grid prints no unit until the user's own Show Duration Label switch is on", async () => {
      const before = await page.evaluate(gridDurations);
      assert(before.length >= 6, `only ${before.length} activity rows painted`);
      assert(
        before.every((row) => /^[\d.—-]+$/.test(row.planned)),
        `the grid already labels durations: ${JSON.stringify(before.slice(0, 3))}`,
      );
      await openUserPreferences(page);
      const shape = await page.evaluate(userPreferencesState);
      assert(shape, "the user preferences dialog did not paint the durations block");
      assert(shape.durationLabel === false, `Show Duration Label starts ${shape.durationLabel}`);
      assert(shape.durationUnit === "day", `durations unit: ${shape.durationUnit}`);
      assert(/Show Duration Label/.test(shape.durationLabelLegend ?? ""), `switch label: ${shape.durationLabelLegend}`);
      // p. 203's sentence is the reason the Example output changes with the switch, so the dialog
      // itself is the first place the label has to appear.
      const sampleBefore = shape.samples.find((entry) => entry.key === "durations")?.text ?? "";
      await markDurationLabel(page);
      const marked = await page.evaluate(userPreferencesState);
      const sampleAfter = marked.samples.find((entry) => entry.key === "durations")?.text ?? "";
      assert(sampleBefore === "10", `unlabelled sample: ${sampleBefore}`);
      assert(sampleAfter === "10 d", `labelled sample: ${sampleAfter}`);
      await submitUserPreferences(page);
      await page.waitFor(
        `(() => { const rows = [...document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]")]; return rows.length > 0 && rows.every((r) => / d$/.test((r.querySelector('[data-column-id=\\"activity.planned_duration\\"]')?.textContent ?? "").trim() || "x")); })()`,
        "labelled duration cells",
        30000,
      );
      const after = await page.evaluate(gridDurations);
      assert(
        after.filter((row) => /^\d/.test(row.planned)).every((row) => row.planned.endsWith(" d")),
        `cells lost the shipped day spelling: ${JSON.stringify(after.slice(0, 4))}`,
      );
      await capture(page, "02-shipped-day-spelling");
      return {
        unlabeledCells: before.slice(0, 3).map((row) => `${row.id}=${row.planned}`),
        labelledCells: after.slice(0, 4).map((row) => `${row.id}=${row.planned}`),
        samples: { before: sampleBefore, after: sampleAfter },
        // The planned-duration column is the only cell whose read model states a unit, so the
        // remaining-duration cell prints as stored and never carries a label.
        remainingCells: after.slice(0, 3).map((row) => `${row.id}=${row.remaining}`),
      };
    });

    await scenario("03", "saving the administrator's abbreviations relabels the served duration cells with no reload", async () => {
      await openAdministration(page);
      await openAdminTab(page, "time-periods");
      for (const [key, value] of Object.entries(CUSTOM)) {
        await page.setInput(`[data-administration-page] [data-admin-abbreviation="${key}"]`, value);
        await sleep(200);
      }
      const drafts = await page.evaluate(`(() => {
        return [...document.querySelectorAll("[data-administration-page] [data-admin-abbreviation]")]
          .map((field) => field.dataset.adminAbbreviation + "=" + field.value);
      })()`);
      assert(
        JSON.stringify(drafts) === JSON.stringify(Object.entries(CUSTOM).map(([key, value]) => `${key}=${value}`)),
        `draft fields: ${JSON.stringify(drafts)}`,
      );
      const { notices, activeTab: tabAfterSave } = await saveAdminPreferences(page);
      assert(
        notices.some((text) => /Preferences saved/i.test(text)),
        `no saved notice: ${JSON.stringify(notices)}`,
      );
      await sleep(1500);
      const cells = await page.evaluate(gridDurations);
      assert(
        cells.filter((row) => /^\d/.test(row.planned)).every((row) => row.planned.endsWith(" dy")),
        `cells kept the old spelling: ${JSON.stringify(cells.slice(0, 4))}`,
      );
      const row = await readPreferencesRow(page);
      assert(row.status === 200, `preferences read ${row.status}`);
      for (const [key, value] of Object.entries(CUSTOM)) {
        const api = key.replace(/([A-Z])/g, (letter) => "_" + letter.toLowerCase());
        assert(
          row.timePeriods?.[api] === value,
          `stored ${api} is ${JSON.stringify(row.timePeriods?.[api])}, expected ${value}`,
        );
      }
      await capture(page, "03-custom-abbreviations-applied");
      return {
        notices,
        // The save re-mounts the Administration window, and the remount answers on the preferences tab.
        adminTabAfterSave: tabAfterSave,
        cells: cells.slice(0, 4).map((entry) => `${entry.id}=${entry.planned}`),
        stored: Object.fromEntries(
          Object.keys(CUSTOM).map((key) => {
            const api = key.replace(/([A-Z])/g, (letter) => "_" + letter.toLowerCase());
            return [api, row.timePeriods?.[api]];
          }),
        ),
        revision: row.revision,
        preferencesPuts: preferenceWrites.filter((entry) => entry.method === "PUT").length,
      };
    });

    await scenario("04", "the labels survive a reload and a window switch, because the row is read per project", async () => {
      await page.reload("#cp-activity-grid tbody tr[data-activity-id]", "workspace reload");
      // Measured, not assumed (D:\Temp\row83\abbrev-8.log): a reload paints the grid from the shipped
      // spelling first, because main.ts fills `visualPreferences.presentation.formats.timeAbbreviations`
      // from a background `loadPreferences` read and only then calls repaintWorkspaceAfterBackgroundRead.
      // The scenario therefore records that first paint and waits, bounded, for the row to arrive - the
      // claim is "the stored abbreviation returns after a reload", not "it is painted on the first frame".
      await sleep(600);
      const firstPaint = await page.evaluate(gridDurations);
      let reloaded = firstPaint;
      const settleDeadline = Date.now() + 20000;
      while (Date.now() < settleDeadline) {
        reloaded = await page.evaluate(gridDurations);
        const settledOut = reloaded.filter((row) => /^\d/.test(row.planned));
        if (settledOut.length > 0 && settledOut.every((row) => row.planned.endsWith(" dy"))) break;
        await sleep(500);
      }
      assert(
        reloaded.filter((row) => /^\d/.test(row.planned)).every((row) => row.planned.endsWith(" dy")),
        `reload lost the stored spelling: firstPaint=${JSON.stringify(firstPaint.slice(0, 4))} last=${JSON.stringify(reloaded.slice(0, 4))}`,
      );
      // Alt+3 raises Administration, Alt+2 the Activities window: the same repaint path a user takes.
      for (const [key, modifiers] of [["3", 1], ["2", 1]]) {
        await page.cdp.send("Input.dispatchKeyEvent", { type: "keyDown", key, code: "Digit" + key, windowsVirtualKeyCode: 50 + Number(key), modifiers });
        await page.cdp.send("Input.dispatchKeyEvent", { type: "keyUp", key, code: "Digit" + key, windowsVirtualKeyCode: 50 + Number(key), modifiers });
        await sleep(1500);
      }
      const switched = await page.evaluate(gridDurations);
      assert(
        switched.filter((row) => /^\d/.test(row.planned)).every((row) => row.planned.endsWith(" dy")),
        `window switch lost the stored spelling: ${JSON.stringify(switched.slice(0, 4))}`,
      );
      await openAdministration(page);
      await openAdminTab(page, "time-periods");
      const painted = await page.evaluate(timePeriodsState);
      assert(
        JSON.stringify(painted.fields.map((field) => field.value)) === JSON.stringify(Object.values(CUSTOM)),
        `tab after reload: ${JSON.stringify(painted.fields.map((field) => `${field.key}=${field.value}`))}`,
      );
      await capture(page, "04-labels-after-reload");
      return {
        firstPaint: firstPaint.slice(0, 4).map((entry) => `${entry.id}=${entry.planned}`),
        afterReload: reloaded.slice(0, 4).map((entry) => `${entry.id}=${entry.planned}`),
        afterWindowSwitch: switched.slice(0, 4).map((entry) => `${entry.id}=${entry.planned}`),
        tabFields: painted.fields.map((field) => `${field.key}=${field.value}`),
      };
    });

    await scenario("05", "typing past the field's 12-character bound stops at the keyboard and an over-long value is cut on the way to the write", async () => {
      const typedIn = "daysdaysdaysdx";
      const capped = "daysdaysdays";
      assert(typedIn.length === 14 && capped.length === 12 && typedIn.startsWith(capped), `fixtures ${typedIn.length}/${capped.length}`);
      const selector = '[data-administration-page] [data-admin-abbreviation="abbreviationDay"]';
      await page.setInput(selector, "");
      await sleep(300);
      await page.evaluate(`(() => { const field = document.querySelector('${selector}'); field?.focus(); return Boolean(field); })()`);
      // maxlength is an editing guard, so it is tested with keystrokes: a value assignment is not
      // user editing and does not trip validity.tooLong in Chrome.
      for (const letter of typedIn) {
        const keyCode = letter.toUpperCase().charCodeAt(0);
        await page.cdp.send("Input.dispatchKeyEvent", {
          type: "keyDown", key: letter, code: "Key" + letter.toUpperCase(), text: letter, unmodifiedText: letter,
          windowsVirtualKeyCode: keyCode, nativeVirtualKeyCode: keyCode,
        });
        await page.cdp.send("Input.dispatchKeyEvent", {
          type: "keyUp", key: letter, code: "Key" + letter.toUpperCase(),
          windowsVirtualKeyCode: keyCode, nativeVirtualKeyCode: keyCode,
        });
      }
      await sleep(600);
      const afterTyping = await page.evaluate(`(() => {
        const field = document.querySelector('${selector}');
        return { value: field.value, maxlength: field.getAttribute("maxlength"), tooLong: field.validity.tooLong, valid: field.validity.valid };
      })()`);
      assert(afterTyping.value === capped, `typing ${typedIn.length} characters left ${JSON.stringify(afterTyping.value)} in a maxlength=${afterTyping.maxlength} field`);
      assert(afterTyping.tooLong === false && afterTyping.valid === true, `the typed value was flagged invalid: ${JSON.stringify(afterTyping)}`);
      // The second guard is the write: a value that reaches the field by other means is cut to the
      // same bound before it is sent (workspace-administration.ts slices the draft to 12).
      await page.setInput(selector, typedIn);
      await sleep(400);
      const drafted = await page.evaluate(`(() => document.querySelector('${selector}')?.value ?? null)()`);
      assert(drafted === typedIn, `the assignment was truncated in the DOM to ${JSON.stringify(drafted)}`);
      const saved = await saveAdminPreferences(page);
      assert(saved.notices.some((text) => /Preferences saved/i.test(text)), `no saved notice: ${JSON.stringify(saved.notices)}`);
      await sleep(1500);
      const cappedRow = await readPreferencesRow(page);
      assert(cappedRow.timePeriods?.abbreviation_day === capped, `stored ${JSON.stringify(cappedRow.timePeriods?.abbreviation_day)} instead of the 12-character slice`);
      const cappedCells = await page.evaluate(gridDurations);
      assert(
        cappedCells.filter((entry) => /^\d/.test(entry.planned)).every((entry) => entry.planned.endsWith(" " + capped)),
        `cells did not print the capped spelling: ${JSON.stringify(cappedCells.slice(0, 3))}`,
      );
      // Blank is the administrator's own decision, and the served answer is the shipped spelling.
      await openAdministration(page);
      await openAdminTab(page, "time-periods");
      await page.setInput(selector, "");
      await sleep(500);
      const blankSaved = await saveAdminPreferences(page);
      assert(blankSaved.notices.some((text) => /Preferences saved/i.test(text)), `no saved notice: ${JSON.stringify(blankSaved.notices)}`);
      await sleep(1500);
      const blankRow = await readPreferencesRow(page);
      assert(blankRow.timePeriods?.abbreviation_day === "", `stored blank as ${JSON.stringify(blankRow.timePeriods?.abbreviation_day)}`);
      const blankCells = await page.evaluate(gridDurations);
      assert(
        blankCells.filter((entry) => /^\d/.test(entry.planned)).every((entry) => entry.planned.endsWith(" d")),
        `a blank abbreviation did not return the shipped spelling: ${JSON.stringify(blankCells.slice(0, 3))}`,
      );
      await capture(page, "05-guard-and-blank-fallback");
      return {
        typed: typedIn.length,
        stoppedAt: afterTyping.value,
        maxlength: afterTyping.maxlength,
        draftedPastGuard: drafted.length,
        storedSlice: cappedRow.timePeriods?.abbreviation_day,
        cappedCell: cappedCells[0]?.planned,
        adminTabAfterSave: saved.activeTab,
        blankStored: blankRow.timePeriods?.abbreviation_day,
        blankCell: blankCells[0]?.planned,
      };
    });

    await scenario("06", "the witness wrote only the preferences row and its own layout, and recorded no faults", async () => {
      const puts = preferenceWrites.filter((entry) => entry.method === "PUT").length;
      const gets = preferenceWrites.filter((entry) => entry.method === "GET").length;
      assert(puts === 3, `expected three preferences writes, saw ${puts}: ${JSON.stringify(preferenceWrites)}`);
      assert(gets >= 4, `the row was read back only ${gets} times`);
      assert(
        layoutWrites.length === 1 && layoutWrites[0].url.includes("/p6/layouts/project/activity"),
        `unexpected layout writes: ${JSON.stringify(layoutWrites)}`,
      );
      assert(scheduleWrites.length === 0, `schedule data was written: ${JSON.stringify(scheduleWrites)}`);
      assert(
        sessionWrites.every((entry) => entry.method === "POST" && /\/(open|close)$/.test(entry.url)),
        `unexpected session writes: ${JSON.stringify(sessionWrites)}`,
      );
      assert(sessionWrites.length >= 1, "the workspace never opened the project");
      assert(exceptions.length === 0, `page exceptions: ${JSON.stringify(exceptions)}`);
      assert(consoleErrors.length === 0, `console errors: ${JSON.stringify(consoleErrors)}`);
      assert(apiFailures.length === 0, `API failures: ${JSON.stringify(apiFailures)}`);
      return {
        preferencesPuts: puts,
        preferencesReads: gets,
        layoutWrites: layoutWrites.map((entry) => `${entry.method} ${entry.url.replace(/^.*\/api\//, "api/")}`),
        sessionWrites: sessionWrites.map((entry) => `${entry.method} ${entry.url.replace(/^.*\/api\//, "api/")}`),
        scheduleWrites: 0,
        exceptions: 0,
        consoleErrors: 0,
        apiFailures: 0,
      };
    });
  } catch (error) {
    threw = error;
  } finally {
    if (report) {
      report.scenarios = scenarios;
      report.screenshots = screenshots;
      report.apiFailures = apiFailures;
      report.exceptions = exceptions;
      report.consoleErrors = consoleErrors;
      report.preferenceWrites = preferenceWrites;
      report.layoutWrites = layoutWrites;
      report.sessionWrites = sessionWrites;
      report.scheduleWrites = scheduleWrites;
      stampWitnessReport(report, scenarios);
      report.finishedAt = new Date().toISOString();
      writeFileSync(join(outDir, "witness.json"), JSON.stringify(report, null, 2));
      log(`\nreport: ${join(outDir, "witness.json")}`);
    }
    if (chrome?.stop) await chrome.stop();
    if (witness?.stop) await witness.stop();
  }
  if (threw) {
    log(`FAILED: ${threw?.stack ?? threw}`);
    process.exit(1);
  }
  log(`${report.passed}/${scenarios.length} scenarios passed`);
  process.exit(0);
}

await main();
