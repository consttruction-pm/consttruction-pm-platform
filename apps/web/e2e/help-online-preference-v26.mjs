#!/usr/bin/env node
/**
 * ADM-004b browser witness: the Admin Preferences Online Help pair governs what the Help menu's
 * Online Help row and its chords launch, observed in the served Preview.
 *
 * Help v26 authority: `docs/reference/help/administration-v26/pages.txt:2130-2141` ("Set the Online
 * Help location (P6 Professional Only)", ch. 4 of G57530-01, footer "Page 6 of 7"; "Leave the
 * default URL to launch the version of the Help hosted by Oracle when Online Help is selected from
 * the Help menu. Remove the URL to disable the Online Help option from the Help menu for all
 * users.") read with `docs/reference/help/engineering-v26/pages.txt:33614-33623` (printed p. 108 of
 * 187: "When you select the Online Help option from the Help menu, the URL that is specified in
 * this section will launch. By default, the P6 Professional Online Help URL field is populated with
 * the version hosted by Oracle, http://docs.oracle.com/cd/E63417_01_01/client_help/"), is matrix
 * row "Set the Online Help location (P6 Professional Only)" at printed p. 462 of
 * docs/qa/tools/v26-help-parity-audit/help-coverage-matrix.tsv. Line 3 flipped that row to MATCH in
 * `30085b96f` (#2613) from code and unit tests: `apps/web/src/workspace-desktop-shell.ts` derives
 * `onlineHelpTarget()` from the stored pair and `apps/web/src/main.ts` hands it the row it reads
 * from `/administration/preferences`. Nothing had shown the served app obeying it in a browser, and
 * the Administration dialog still carried an older notice saying the opposite ("no menu reads it").
 *
 * This harness shows the served app obeying it and pins the repaired notice:
 * the shipped default URL opens the official topic of the window in focus, a custom URL launches
 * verbatim and really resolves, the F1 switch moves the context-help chord online while Ctrl+F1
 * stays local, and a blank URL disables the menu row with the printed reason - on the server, in the
 * painted menu, and in what the chord does.
 *
 * Usage:
 *   node e2e/help-online-preference-v26.mjs
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4174 node e2e/help-online-preference-v26.mjs
 *
 * Output: `e2e/artifacts/help-online-preference-v26/witness.json` (gitignored) plus frames. Nothing from
 * the run is committed - the probe is the artifact, per the owner's 2026-12-18 directive.
 *
 * `window.open` is replaced by a recorder before the chords are sent. That is the harness's own
 * instrument: the product still computes every destination through `onlineHelpTarget()` /
 * `contextHelpDestination()` and still asks the browser to open it, and the recorder is what lets a
 * headless witness name the target instead of spawning an unreachable popup blocker dialog.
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
const outDir = join(artifactsDir, "help-online-preference-v26");
const reportDir = join(tmpdir(), "help-online-preference");
mkdirSync(outDir, { recursive: true });
mkdirSync(reportDir, { recursive: true });

/** The URL the client and the server both ship as the default (ch. 14 printed p. 108). */
const ORACLE_DEFAULT = "http://docs.oracle.com/cd/E63417_01_01/client_help/";

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const preferenceWrites = [];
const layoutWrites = [];
const sessionWrites = [];
const scheduleWrites = [];
const scenarios = [];
const screenshots = [];
const openedWindows = [];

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
  const file = `help-online-preference-v26/${name}.png`;
  await page.screenshot(file);
  screenshots.push(file);
}

async function runDesktopCommand(page, menuId, command) {
  const opened = await page.evaluate(`(() => {
    const trigger = document.querySelector('[data-desktop-menu="${menuId}"]');
    if (!trigger) return { found: false };
    if (trigger.getAttribute("aria-expanded") !== "true") trigger.click();
    return { found: true };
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

/**
 * Save the preferences form and return the notices the client painted, plus the tab the remounted
 * Administration window answers on. The notice belongs to the window the save replaced, so the
 * observer's stream is the observation (admin-time-abbreviations-v26.mjs:183 measured it).
 */
async function saveAdminPreferences(page) {
  const armed = await page.evaluate(`(() => {
    if (!document.querySelector("[data-administration-page]")) return false;
    window.__helpNotices = [];
    const read = () => {
      const node = document.querySelector("[data-admin-notice]");
      const text = (node?.textContent ?? "").replace(/\\s+/g, " ").trim();
      if (text && window.__helpNotices[window.__helpNotices.length - 1] !== text) {
        window.__helpNotices.push(text);
      }
    };
    read();
    window.__helpObserver = new MutationObserver(read);
    window.__helpObserver.observe(document.body, { childList: true, subtree: true });
    return true;
  })()`);
  assert(armed, "the Administration window is missing");
  const submitted = await page.evaluate(`(() => {
    const form = document.querySelector('[data-administration-page] [data-admin-preferences-form]');
    if (!form) return false;
    form.requestSubmit();
    return true;
  })()`);
  assert(submitted, "the preferences form is missing");
  await page.waitFor(
    `/saved|not saved/i.test((window.__helpNotices ?? []).join(" | "))`,
    "preferences save notice",
    20000,
  );
  await page.waitFor(`(() => {
    const body = document.querySelector('[data-administration-page] [data-admin-body]');
    return Boolean(body) && Boolean(body.querySelector('[data-admin-preferences-form]'));
  })()`, "remounted preferences form", 30000);
  await sleep(1500);
  return page.evaluate(`(() => {
    window.__helpObserver?.disconnect();
    return {
      notices: window.__helpNotices ?? [],
      activeTab: document.querySelector('[data-administration-page] [data-admin-body]')?.dataset.adminActiveTab ?? null,
    };
  })()`);
}

/** The Help menu exactly as the served shell paints it. */
async function helpMenu(page) {
  const opened = await page.evaluate(`(() => {
    const trigger = document.querySelector('[data-desktop-menu="help"]');
    if (!trigger) return false;
    if (trigger.getAttribute("aria-expanded") !== "true") trigger.click();
    return true;
  })()`);
  assert(opened, "the Help menu is missing");
  await sleep(500);
  const items = await page.evaluate(`(() => {
    return [...document.querySelectorAll('[data-desktop-item^="help."]')]
      .filter((n) => n.getClientRects().length > 0)
      .map((n) => ({
        id: n.dataset.desktopItem,
        command: n.dataset.desktopCommand ?? null,
        label: (n.querySelector(".cp-menubar-item-label")?.textContent ?? "").trim(),
        shortcut: (n.querySelector(".cp-menubar-item-shortcut")?.textContent ?? "").trim(),
        reason: (n.querySelector(".cp-menubar-item-reason")?.textContent ?? "").trim(),
        title: n.getAttribute("title") ?? "",
        disabled: n.hasAttribute("disabled") || n.getAttribute("aria-disabled") === "true",
      }));
  })()`);
  assert(items.length >= 3, `the Help menu painted ${JSON.stringify(items.map((i) => i.id))}`);
  return items;
}

async function closeHelpMenu(page) {
  await page.evaluate(`(() => {
    const trigger = document.querySelector('[data-desktop-menu="help"]');
    if (trigger && trigger.getAttribute("aria-expanded") === "true") trigger.click();
    return true;
  })()`);
  await sleep(400);
}

/** One chord, measured by what the recorder caught. */
async function pressF1(page, modifiers) {
  const before = await page.evaluate(`window.__opens.length`);
  await page.evaluate(`(() => {
    const active = document.activeElement;
    if (active && active !== document.body) active.blur();
    document.body.focus();
    return true;
  })()`);
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyDown", key: "F1", code: "F1", windowsVirtualKeyCode: 112, nativeVirtualKeyCode: 112, modifiers });
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyUp", key: "F1", code: "F1", windowsVirtualKeyCode: 112, nativeVirtualKeyCode: 112, modifiers });
  await sleep(900);
  const caught = await page.evaluate(`(() => window.__opens.slice(${before}))()`);
  for (const target of caught) openedWindows.push({ at: new Date().toISOString(), modifiers, target });
  return caught;
}

async function openedTargets(page) {
  return page.evaluate(`(() => window.__opens.slice(0))()`);
}

/**
 * Replace `window.open` with a recorder. The product keeps computing the destination itself; only
 * the browser hand-off is observed, because a headless witness cannot read a popup it was told to
 * spawn and the assertion has to name the URL rather than the window.
 */
async function installRecorder(page) {
  return page.evaluate(`(() => {
    if (window.__recorderInstalled === true) return "already";
    window.__opens = [];
    window.open = function (target) { window.__opens.push(String(target ?? "")); return null; };
    window.__recorderInstalled = true;
    return "installed";
  })()`);
}

/** The row, as the server answers it on the page's own session. */
async function readOnlineHelpRow(page) {
  return page.evaluate(`(async () => {
    const response = await fetch("/api/projects/${PROJECT}/administration/preferences");
    const body = await response.json().catch(() => null);
    return {
      status: response.status,
      revision: body?.revision ?? null,
      url: body?.online_help_url ?? null,
      enabled: body?.online_help_enabled ?? null,
      f1: body?.online_help_f1_enabled ?? null,
    };
  })()`, { awaitPromise: true });
}

/** What the Administration dialog says about the pair right now. */
async function adminOnlineHelpState(page) {
  return page.evaluate(`(() => {
    const host = document.querySelector("[data-administration-page]");
    const url = host?.querySelector("[data-admin-online-help-url]");
    const f1 = host?.querySelector("[data-admin-online-help-f1]");
    const hint = host?.querySelector("[data-admin-online-help-hint]");
    return {
      urlValue: url?.value ?? null,
      urlPlaceholder: url?.placeholder ?? null,
      urlMaxlength: url?.getAttribute("maxlength") ?? null,
      f1Checked: f1?.checked ?? null,
      f1Disabled: f1?.disabled ?? null,
      hint: (hint?.textContent ?? "").replace(/\\s+/g, " ").trim(),
    };
  })()`);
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
    const customUrl = `${origin}/preview/health`;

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
        layoutWrites.push({ method: params.request.method, url: target });
      } else if (mutating && /\/api\/projects\/[^/]+\/(open|close)$/.test(target)) {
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
      contract: "cubi-help-online-preference-v26.v1",
      baseUrl: origin,
      gitHead: gitHead(),
      testedCodeSha,
      capturedAt: new Date().toISOString(),
      row: "help-coverage-matrix - 12 Administration / Set the Online Help location (P6 Professional Only), printed p. 462",
      clauses: [
        "the shipped default URL opens the official topic of the window in focus",
        "a custom stored URL launches verbatim and resolves",
        "the F1 switch sends context help online while Ctrl+F1 stays local",
        "a blank URL disables the menu row with the printed reason and opens nothing",
        "the choice survives a reload and restoring the default re-enables the row",
        "the Administration notice states the read path rather than denying it",
      ],
      project: PROJECT,
      scenarios,
      screenshots,
      openedWindows,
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
    await pinWorkspaceLanguage(page, "en");
    await page.waitFor(`Boolean(document.querySelector("#cp-activity-grid tbody tr[data-activity-id]"))`, "repainted grid", 60000);
    await sleep(1500);
    const recorder = await installRecorder(page);
    assert(recorder === "installed", `the recorder reported ${recorder}`);
    const rowBefore = await readOnlineHelpRow(page);

    await scenario("01", "the shipped default pair opens the official topic of the window in focus, and F1 stays inside the workspace", async () => {
      const items = await helpMenu(page);
      const online = items.find((item) => item.id === "help.online");
      assert(online, `no Online Help row: ${JSON.stringify(items.map((i) => i.id))}`);
      assert(online.label === "Online Help", `label: ${online.label}`);
      assert(online.command === "help.online", `command: ${online.command}`);
      assert(online.shortcut === "Ctrl+Alt+F1", `shortcut: ${online.shortcut}`);
      assert(online.disabled === false, `the row starts disabled: ${online.title}`);
      const local = items.find((item) => item.id === "help.local");
      assert(local?.shortcut === "Ctrl+F1", `local row shortcut: ${local?.shortcut}`);
      await closeHelpMenu(page);
      // The Activities window and the Administration window have different official topics, so the
      // same chord must answer with a different page: the preference is per window, not per brand.
      await page.cdp.send("Input.dispatchKeyEvent", { type: "keyDown", key: "2", code: "Digit2", windowsVirtualKeyCode: 50, modifiers: 1 });
      await page.cdp.send("Input.dispatchKeyEvent", { type: "keyUp", key: "2", code: "Digit2", windowsVirtualKeyCode: 50, modifiers: 1 });
      await sleep(1800);
      const activitiesTarget = (await pressF1(page, 3))[0] ?? null;
      await openAdministration(page);
      await sleep(400);
      const administrationTarget = (await pressF1(page, 3))[0] ?? null;
      assert(activitiesTarget, "Ctrl+Alt+F1 opened nothing in the Activities window");
      assert(administrationTarget, "Ctrl+Alt+F1 opened nothing in the Administration window");
      for (const target of [activitiesTarget, administrationTarget]) {
        assert(
          /^https:\/\/docs\.oracle\.com\/cd\/G48902_01\/client_help\/en_US\/[a-z0-9_.-]+\.htm$/.test(target),
          `not an official topic URL: ${target}`,
        );
      }
      assert(activitiesTarget !== administrationTarget, `both windows opened ${activitiesTarget}`);
      const context = (await pressF1(page, 0))[0] ?? null;
      const ctrlContext = (await pressF1(page, 2))[0] ?? null;
      assert(/^\/(\w{2}\/)?documentation\/$/.test(context ?? ""), `F1 went to ${JSON.stringify(context)}`);
      assert(/^\/(\w{2}\/)?documentation\/$/.test(ctrlContext ?? ""), `Ctrl+F1 went to ${JSON.stringify(ctrlContext)}`);
      await capture(page, "01-default-pair-menu");
      return {
        menu: items.map((item) => `${item.id}/${item.label}/${item.shortcut || "-"}${item.disabled ? "/disabled" : ""}`),
        activitiesTarget,
        administrationTarget,
        f1Target: context,
        ctrlF1Target: ctrlContext,
        serverRow: { url: rowBefore.url, enabled: rowBefore.enabled, f1: rowBefore.f1 },
      };
    });

    await scenario("02", "a custom stored URL launches verbatim and is a destination that really answers", async () => {
      await openAdministration(page);
      await openAdminTab(page, "preferences");
      await page.setInput('[data-administration-page] [data-admin-online-help-url]', customUrl);
      await sleep(500);
      const beforeSave = await adminOnlineHelpState(page);
      assert(beforeSave.urlValue === customUrl, `draft URL: ${beforeSave.urlValue}`);
      const saved = await saveAdminPreferences(page);
      assert(saved.notices.some((text) => /Preferences saved/i.test(text)), `no saved notice: ${JSON.stringify(saved.notices)}`);
      await sleep(1200);
      const marks = (await openedTargets(page)).length;
      await closeHelpMenu(page);
      const target = (await pressF1(page, 3))[0] ?? null;
      assert(target === customUrl, `the chord launched ${JSON.stringify(target)} instead of the stored URL`);
      const row = await readOnlineHelpRow(page);
      assert(row.url === customUrl, `stored URL: ${JSON.stringify(row.url)}`);
      assert(row.enabled === true, `the server says online_help_enabled ${row.enabled} for a non-blank URL`);
      const check = await page.evaluate(`(async () => {
        const response = await fetch(${JSON.stringify(customUrl)});
        return { status: response.status, contentType: response.headers.get("content-type") };
      })()`, { awaitPromise: true });
      assert(check.status === 200, `the launched URL answered ${check.status}`);
      await capture(page, "02-custom-url-launch");
      return {
        customUrl,
        launched: target,
        openedCount: (await openedTargets(page)).length - marks,
        stored: { url: row.url, enabled: row.enabled, f1: row.f1, revision: row.revision },
        resolve: check,
      };
    });

    await scenario("03", "the F1 switch sends the context-help chord online while Ctrl+F1 stays in the workspace", async () => {
      await openAdministration(page);
      await openAdminTab(page, "preferences");
      const marked = await page.evaluate(`(() => {
        const box = document.querySelector('[data-administration-page] [data-admin-online-help-f1]');
        if (!box || box.disabled) return false;
        if (!box.checked) box.click();
        return box.checked === true;
      })()`);
      assert(marked, "the F1 switch could not be turned on for a stored URL");
      const saved = await saveAdminPreferences(page);
      assert(saved.notices.some((text) => /Preferences saved/i.test(text)), `no saved notice: ${JSON.stringify(saved.notices)}`);
      await sleep(1200);
      const contextTarget = (await pressF1(page, 0))[0] ?? null;
      const localTarget = (await pressF1(page, 2))[0] ?? null;
      assert(contextTarget === customUrl, `F1 went to ${JSON.stringify(contextTarget)} with the switch on`);
      assert(/^\/(\w{2}\/)?documentation\/$/.test(localTarget ?? ""), `Ctrl+F1 went to ${JSON.stringify(localTarget)}`);
      const row = await readOnlineHelpRow(page);
      assert(row.f1 === true, `stored online_help_f1_enabled ${JSON.stringify(row.f1)}`);
      await capture(page, "03-f1-online");
      return { f1Target: contextTarget, ctrlF1Target: localTarget, stored: { enabled: row.enabled, f1: row.f1 } };
    });

    await scenario("04", "a blank URL disables the row with the printed reason, kills the chord and flips the server flag", async () => {
      await openAdministration(page);
      await openAdminTab(page, "preferences");
      await page.setInput('[data-administration-page] [data-admin-online-help-url]', "");
      await sleep(600);
      const blankState = await adminOnlineHelpState(page);
      assert(blankState.urlValue === "", `draft URL: ${JSON.stringify(blankState.urlValue)}`);
      assert(blankState.f1Disabled === true, "the F1 switch stayed available with no URL to launch");
      assert(/The URL is blank/.test(blankState.hint), `blank-state notice: ${blankState.hint.slice(0, 180)}`);
      const saved = await saveAdminPreferences(page);
      assert(saved.notices.some((text) => /Preferences saved/i.test(text)), `no saved notice: ${JSON.stringify(saved.notices)}`);
      await sleep(1200);
      const row = await readOnlineHelpRow(page);
      assert(row.enabled === false, `the server still reports online_help_enabled ${row.enabled} for a blank URL`);
      const items = await helpMenu(page);
      const online = items.find((item) => item.id === "help.online");
      assert(online?.disabled === true, `the row stayed enabled: ${JSON.stringify(online)}`);
      assert(
        /disabled by the administrator/i.test(online.reason + " " + online.title),
        `no printed reason: ${JSON.stringify({ reason: online?.reason, title: online?.title })}`,
      );
      const refused = (await pressF1(page, 3)).length;
      assert(refused === 0, `Ctrl+Alt+F1 opened ${refused} window(s) with the preference disabled`);
      const contextTarget = (await pressF1(page, 0))[0] ?? null;
      assert(/^\/(\w{2}\/)?documentation\/$/.test(contextTarget ?? ""), `F1 went to ${JSON.stringify(contextTarget)} instead of staying local`);
      await capture(page, "04-blank-url-disabled");
      return {
        row: { label: online.label, shortcut: online.shortcut, disabled: online.disabled, reason: (online.reason || online.title).slice(0, 160) },
        chordOpens: refused,
        f1Target: contextTarget,
        server: { url: row.url, enabled: row.enabled, f1: row.f1 },
      };
    });

    await scenario("05", "the choice survives a reload, and restoring the shipped default brings the row back with the read-path notice", async () => {
      await page.reload("#cp-activity-grid tbody tr[data-activity-id]", "workspace reload");
      await sleep(4000);
      const reinstalled = await installRecorder(page);
      assert(reinstalled === "installed", `the recorder could not be re-armed after reload: ${reinstalled}`);
      const afterReload = await helpMenu(page);
      const reloadedRow = afterReload.find((item) => item.id === "help.online");
      assert(reloadedRow?.disabled === true, `the row came back enabled after reload: ${JSON.stringify(reloadedRow)}`);
      await closeHelpMenu(page);
      // Put the printed default back, and read what the Administration dialog now says about the pair.
      await openAdministration(page);
      await openAdminTab(page, "preferences");
      await page.setInput('[data-administration-page] [data-admin-online-help-url]', ORACLE_DEFAULT);
      await sleep(500);
      const saved = await saveAdminPreferences(page);
      assert(saved.notices.some((text) => /Preferences saved/i.test(text)), `no saved notice: ${JSON.stringify(saved.notices)}`);
      await sleep(1200);
      const restoredState = await adminOnlineHelpState(page);
      assert(restoredState.urlValue === ORACLE_DEFAULT, `restored URL: ${restoredState.urlValue}`);
      assert(/The row is read, not merely stored/.test(restoredState.hint), `notice: ${restoredState.hint.slice(0, 220)}`);
      assert(/Ctrl\+Alt\+F1/.test(restoredState.hint), `notice does not name the chord: ${restoredState.hint.slice(0, 220)}`);
      assert(!/no menu reads it/.test(restoredState.hint), "the stale denial is back");
      const items = await helpMenu(page);
      const online = items.find((item) => item.id === "help.online");
      assert(online?.disabled === false, `the row stayed disabled after the restore: ${online?.title}`);
      await closeHelpMenu(page);
      const target = (await pressF1(page, 3))[0] ?? null;
      assert(
        /^https:\/\/docs\.oracle\.com\/cd\/G48902_01\/client_help\/en_US\/[a-z0-9_.-]+\.htm$/.test(target ?? ""),
        `the restored chord launched ${JSON.stringify(target)}`,
      );
      const row = await readOnlineHelpRow(page);
      assert(row.enabled === true, `server online_help_enabled ${row.enabled} after the restore`);
      await capture(page, "05-restored-default");
      return {
        afterReloadDisabled: reloadedRow?.disabled,
        notice: restoredState.hint.slice(0, 260),
        restoredTarget: target,
        server: { url: row.url, enabled: row.enabled, f1: row.f1, revision: row.revision },
      };
    });

    await scenario("06", "the witness wrote only the preferences row and recorded no faults", async () => {
      const puts = preferenceWrites.filter((entry) => entry.method === "PUT").length;
      const gets = preferenceWrites.filter((entry) => entry.method === "GET").length;
      assert(puts === 4, `expected four preferences writes, saw ${puts}: ${JSON.stringify(preferenceWrites)}`);
      assert(layoutWrites.length === 0, `unexpected layout writes: ${JSON.stringify(layoutWrites)}`);
      assert(
        sessionWrites.every((entry) => entry.method === "POST" && /\/(open|close)$/.test(entry.url)),
        `unexpected session writes: ${JSON.stringify(sessionWrites)}`,
      );
      assert(scheduleWrites.length === 0, `schedule data was written: ${JSON.stringify(scheduleWrites)}`);
      assert(exceptions.length === 0, `page exceptions: ${JSON.stringify(exceptions)}`);
      assert(consoleErrors.length === 0, `console errors: ${JSON.stringify(consoleErrors)}`);
      assert(apiFailures.length === 0, `API failures: ${JSON.stringify(apiFailures)}`);
      return {
        preferencesPuts: puts,
        preferencesReads: gets,
        launched: (await openedTargets(page)).length,
        layoutWrites: 0,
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
      report.openedWindows = openedWindows;
      report.exceptions = exceptions;
      report.consoleErrors = consoleErrors;
      report.apiFailures = apiFailures;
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
