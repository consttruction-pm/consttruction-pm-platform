#!/usr/bin/env node
/**
 * Row 89 / SC-41 - the Projects register's Delete, witnessed in the served preview.
 *
 * Help v26 spends one sentence on this command's consequence, in the chapter's own Q&A:
 * "Q. What happens to the reflection when I delete the source project? A. The link is deleted from
 * the source project field in the reflection" (engineering-v26 pages.txt:15648-15649, printed footer
 * "Page 24 of 61"). Chapter 12 gives the command its own profile box - "Delete Projects option …
 * enable users to delete, cut, and paste projects within the EPS node" (pages.txt:26363, printed
 * "Page 34 of 49", which is PDF p.488 of the committed corpus). CUBI had the service behaviour
 * (ProjectLifecycleService.delete_project) and had none of the surface: no route, no menu item, no
 * window. This harness witnesses the whole chain as an operator walks it - right-click, Delete, the
 * confirmation, the register's answer - and refuses to accept any half of it alone.
 *
 * The oracle is written twice, deliberately:
 *   - the register's Source Project cell, painted from the service's batch read;
 *   - the same batch read fetched again (`/api/scenario/source-links`) and the register's row list.
 * A cell that goes empty while the service still reports a link is a client that invented the
 * answer; a service that unlinks while the cell keeps the id is a stale repaint. Both directions are
 * asserted, and the row's menu shape is re-read from `menu-state` rather than assumed.
 *
 * Seven scenarios: the two menu shapes before any write, the ask with Cancel, the p.24 walk itself,
 * the reflection's survival and its pp.24-25 shape, a delete of the row that is open, two refusals
 * that must change nothing, and the Persian window at 1280x720.
 *
 * Usage:
 *   CUBI_TESTED_CODE_SHA=<code commit> node e2e/project-delete-v26.mjs
 *
 * Boots its own full-stack preview through e2e/witness-boot.mjs (construction_pm.preview on a free
 * port, its own temp database) and stops it first in the finally, because the CI witness job builds
 * and serves nothing itself by design. Set CUBI_PREVIEW_URL to attach to a preview you already serve.
 */

import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead, pinWorkspaceLanguage } from "./preview-e2e.mjs";
import { attributeWitnessNoise, ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const outDir = join(artifactsDir, "project-delete-v26");
mkdirSync(outDir, { recursive: true });

const SCENARIO_IDS = ["01", "02", "03", "04", "05", "06", "07"];
const STAMP = Date.now().toString(36).toUpperCase();
const ADMIN = "Project administrator";
/** Ids no other harness writes, so a leftover row can never be mistaken for this run's fixture. */
const SRC = `W89-SRC-${STAMP}`;
const OPENED = `W89-OPEN-${STAMP}`;
const GHOST = `W89-GHOST-${STAMP}`;
const SEALED = "preview-rps-01";
/** The row the register must always keep: the seeded project every persona opens first. */
const REF = { id: "", name: "" };

const scenarios = [];
const screenshots = [];
const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const reads = [];
/** What scenario 05 measured, so the noise claim at the end is exactly as wide as the walk proved. */
const orphanClaim = { count: 0, paths: [] };
let current = "boot";
let report = null;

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
  current = id;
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
  const file = `project-delete-v26/${name}.png`;
  await page.screenshot(file);
  screenshots.push(`${name}.png`);
  return file;
}

/* ------------------------------------------------------------------ *
 * The page's own seams
 * ------------------------------------------------------------------ */

/** One fetch from inside the served page, so the session cookie is the browser's and not a copy. */
async function rest(page, method, path, body = null, { anonymous = false } = {}) {
  const answer = await page.evaluate(`(async () => {
    const response = await fetch(${JSON.stringify(path)}, {
      method: ${JSON.stringify(method)},
      headers: ${body ? '{ "Content-Type": "application/json" }' : "{}"},
      body: ${body === null ? "undefined" : JSON.stringify(JSON.stringify(body))},
      credentials: ${anonymous ? '"omit"' : '"same-origin"'},
      redirect: "manual",
    });
    let json = null;
    try { json = await response.json(); } catch { json = null; }
    return { status: response.status, code: json?.code ?? null, json };
  })()`, { awaitPromise: true });
  reads.push({ scenario: current, method, path, anonymous: Boolean(anonymous), status: answer.status, code: answer.code });
  return answer;
}

async function loginAs(page, label) {
  await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
  const hasPersonas = await page.evaluate('Boolean(document.querySelector(".persona"))');
  if (!hasPersonas) {
    await page.evaluate(
      `fetch("/preview/logout", { method: "POST", redirect: "manual" }).then((response) => response.status)`,
      { awaitPromise: true },
    );
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, ".persona", "persona cards after sign out");
  }
  const clicked = await page.evaluate(`(() => {
    const button = [...document.querySelectorAll("form button")].find((item) => (item.textContent || "").trim().startsWith(${JSON.stringify(label)}));
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, `${label} login button is missing`);
  await page.waitForSelector(`[data-project-id="${SEALED}"]`, "project selection");
  await page.click(`[data-project-id="${SEALED}"]`);
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows");
  await sleep(1200);
}

async function openRegister(page) {
  const clicked = await page.evaluate(`(() => {
    const buttons = [...document.querySelectorAll('[data-menu="project"]')];
    const button = buttons.find((item) => item.getClientRects().length > 0) ?? buttons[0];
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, "the Projects menu button is missing");
  await page.waitForSelector("tr[data-project-row]", "the Projects register rows");
  await sleep(500);
}

/** A full reload, which is how the register honestly learns about rows created outside the page. */
async function reloadRegister(page, locale = "en") {
  await page.navigate(`${baseUrl}/app?view=live`, "form", "workspace reload");
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows after reload");
  await sleep(900);
  await pinWorkspaceLanguage(page, locale);
  await openRegister(page);
}

/** Right-click a register row and read the menu the operator is offered. */
async function rowMenu(page, projectId) {
  const items = await page.evaluate(`(() => {
    const row = document.querySelector('tr[data-project-row="${projectId}"]');
    if (!row) return { missing: true };
    const rect = row.getBoundingClientRect();
    row.dispatchEvent(new MouseEvent("contextmenu", {
      bubbles: true, cancelable: true, clientX: rect.left + 12, clientY: rect.top + 6,
    }));
    const menu = document.querySelector('[data-context-menu-kind="project-row"]');
    if (!menu) return { missing: false, empty: true, items: [] };
    return {
      missing: false,
      empty: false,
      items: [...menu.querySelectorAll("[data-activity-menu-command]")].map((button) => ({
        command: button.dataset.activityMenuCommand,
        label: (button.querySelector(".cp-context-text")?.textContent || button.textContent || "").trim(),
        disabled: button.hasAttribute("disabled") || button.disabled === true,
        reason: button.getAttribute("title") || "",
        separator: Boolean(button.previousElementSibling?.classList?.contains("cp-context-separator")),
      })),
    };
  })()`);
  assert(!items?.missing, `register row ${projectId} is not on the page`);
  assert(!items?.empty, "right-click produced no menu at all");
  return items.items;
}

/** Close whatever menu is open, so the next right-click cannot borrow the previous one. */
async function dismissMenu(page) {
  await page.evaluate(`(() => {
    document.body.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
    document.body.click();
    return true;
  })()`);
  await sleep(200);
}

/** Click a menu command the way the operator does, and let the menu's own handler dispatch it. */
async function clickMenuCommand(page, command) {
  const clicked = await page.evaluate(`(() => {
    const menu = document.querySelector('[data-context-menu-kind="project-row"]');
    const button = menu?.querySelector('[data-activity-menu-command="${command}"]');
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, `the register menu offered no "${command}" row to click`);
  await sleep(200);
}

async function dialogState(page) {
  return page.evaluate(`(() => {
    const dialog = document.querySelector("[data-project-delete-dialog]");
    if (!dialog) return null;
    const claims = {};
    for (const node of dialog.querySelectorAll("[data-project-delete-claim]")) {
      claims[node.getAttribute("data-project-delete-claim")] = (node.textContent || "").trim();
    }
    return {
      target: dialog.getAttribute("data-project-delete-dialog"),
      label: dialog.getAttribute("aria-label"),
      open: dialog.open === true,
      claims,
      body: (dialog.textContent || "").replace(/\\s+/g, " ").trim(),
      cancel: Boolean(dialog.querySelector('[data-project-delete-action="cancel"]')),
      confirm: Boolean(dialog.querySelector('[data-project-delete-action="confirm"]')),
      rect: (() => {
        const r = dialog.getBoundingClientRect();
        return { left: r.left, top: r.top, right: r.right, bottom: r.bottom };
      })(),
      viewport: { width: innerWidth, height: innerHeight },
      direction: getComputedStyle(dialog).direction,
    };
  })()`);
}

async function actOnDialog(page, action) {
  const clicked = await page.evaluate(`(() => {
    const button = document.querySelector('[data-project-delete-dialog] [data-project-delete-action="${action}"]');
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, `the delete window has no ${action} button`);
}

async function noticeState(page) {
  return page.evaluate(`(() => {
    const notice = document.querySelector("[data-scenario-operation-notice]");
    return notice ? { state: notice.dataset.state ?? null, text: (notice.textContent || "").trim() } : null;
  })()`);
}

/** The register's own rendering of one row, read off the table rather than from a cache. */
async function rowState(page, projectId) {
  return page.evaluate(`(() => {
    const row = document.querySelector('tr[data-project-row="${projectId}"]');
    if (!row) return null;
    const cells = [...row.querySelectorAll("td")].map((cell) => (cell.textContent || "").trim());
    const link = row.querySelector("[data-project-source-link]");
    const empty = row.querySelector("[data-project-source-link-empty]");
    return {
      cells,
      status: cells[7] ?? null,
      openCell: cells[8] ?? null,
      source: link ? link.getAttribute("data-project-source-link") : null,
      sourceText: link ? (link.textContent || "").trim() : null,
      sourceEmpty: empty ? empty.getAttribute("data-project-source-link-empty") : null,
    };
  })()`);
}

/** p.24's answer, computed from the service's batch read instead of from what the cell shows. */
async function serviceLinks(page, projectIds) {
  const query = projectIds.filter(Boolean).join(",");
  const answer = await rest(page, "GET", `/api/scenario/source-links?projects=${encodeURIComponent(query)}`);
  assert(answer.status === 200, `source-links read ${answer.status} ${answer.code}`);
  const json = answer.json ?? {};
  return {
    links: json.links ?? {},
    unlinked: json.unlinked ?? [],
    orphaned: json.orphaned ?? [],
  };
}

async function registerIds(page) {
  return page.evaluate(`(() => [...document.querySelectorAll("tr[data-project-row]")]
    .map((row) => row.getAttribute("data-project-row")))()`);
}

/** The project tabs the shell shows: what the operator actually has open. */
async function openTabs(page) {
  return page.evaluate(`[...document.querySelectorAll("[data-project-tab]")]
    .map((tab) => tab.getAttribute("data-project-tab"))`);
}
async function headerProject(page) {
  return page.evaluate(`(() => document.querySelector(".cp-project")?.getAttribute("data-project-id") ?? null)()`);
}

/* ------------------------------------------------------------------ *
 * The walk
 * ------------------------------------------------------------------ */

async function main() {
  const witness = await ensurePreview(baseUrl, log);
  baseUrl = witness.baseUrl;
  const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);
  if (!(health.status === "ok" || health.status === 200)) throw new Error(`preview health ${health.status}`);

  const chrome = await launchChrome();
  const page = new Page(chrome.cdp);
  await page.initialize();
  await page.cdp.send("Network.enable", {});
  page.cdp.on("Runtime.exceptionThrown", (params) => {
    exceptions.push({ scenario: current, text: params.exceptionDetails?.exception?.description ?? params.exceptionDetails?.text ?? "unknown exception" });
  });
  page.cdp.on("Runtime.consoleAPICalled", (params) => {
    if (params.type !== "error") return;
    consoleErrors.push({ scenario: current, text: (params.args ?? []).map((arg) => arg.value ?? arg.description ?? arg.type).join(" ") });
  });
  page.cdp.on("Network.responseReceived", (params) => {
    const url = params.response?.url ?? "";
    if (!url.includes("/api/")) return;
    const status = params.response?.status ?? 0;
    if (status < 400) return;
    apiFailures.push({ scenario: current, status, url: url.replace(baseUrl, "").split("?")[0] });
  });

  try {
    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1366, height: 768, deviceScaleFactor: 1, mobile: false });
    await loginAs(page, ADMIN);

    /* Two fixtures, made through the same routes the register's own client uses. The source project
     * is created, reflected, and then deleted - p.24's whole question. The second fixture is the row
     * that gets deleted while it is the open project (scenario 05). */
    const created = await rest(page, "POST", "/api/projects", { project_id: SRC, name: `ROW89 source ${SRC}` });
    assert([200, 201].includes(created.status), `creating ${SRC} returned ${created.status} ${created.code}`);
    const second = await rest(page, "POST", "/api/projects", { project_id: OPENED, name: `ROW89 openable ${OPENED}` });
    assert([200, 201].includes(second.status), `creating ${OPENED} returned ${second.status} ${second.code}`);
    const reflected = await rest(page, "POST", `/api/projects/${SRC}/scenario/reflections`, {});
    assert(reflected.status === 200 || reflected.status === 201, `reflecting ${SRC} returned ${reflected.status} ${reflected.code}`);
    REF.id = reflected.json?.reflection?.project_id ?? reflected.json?.project_id ?? "";
    REF.name = reflected.json?.reflection?.name ?? "";
    assert(REF.id, `the reflection create returned no project id: ${JSON.stringify(reflected.json).slice(0, 200)}`);
    log(`fixtures: ${SRC} -> ${REF.id}; second row ${OPENED}`);

    await reloadRegister(page);
    assert((await registerIds(page)).includes(REF.id), "the new what-if row is not on the register after a reload");

    report = {
      contract: "cubi-project-delete-v26.v1",
      baseUrl,
      gitHead: gitHead(),
      testedCodeSha,
      capturedAt: new Date().toISOString(),
      helpAuthority: {
        sourceDelete: "engineering-v26 pages.txt:15648-15649, printed footer \"Page 24 of 61\"",
        epsAuthority: "pages.txt:26363, printed \"Page 34 of 49\" = PDF p.488; Ch.8 box p.68",
        hiddenMerge: "printed pp.24-25 (the menu answer the service calls MENU_MERGE_HIDDEN_WHAT_IF_WITHOUT_SOURCE)",
      },
      fixtures: { source: SRC, reflection: REF.id, reflectionName: REF.name, openable: OPENED, ghost: GHOST, sealed: SEALED },
      scenarios,
      screenshots,
      reads,
      exceptions,
      consoleErrors,
      apiFailures,
    };

    await scenario("01", "the register offers Delete beside the scenario commands on both row shapes", async () => {
      const source = await rowMenu(page, SRC);
      const sourceByCommand = new Map(source.map((item) => [item.command, item]));
      assert(source.map((item) => item.command).join(",") === "scenario.create-reflection,project.delete",
        `source row menu ${JSON.stringify(source.map((item) => item.command))}`);
      assert(sourceByCommand.get("project.delete")?.label === "Delete", `delete label ${sourceByCommand.get("project.delete")?.label}`);
      assert(sourceByCommand.get("project.delete")?.separator === true, "Ch.12's command is not separated from the scenario family");
      assert(!sourceByCommand.get("project.delete")?.disabled, "a project this session owns must not be disabled");
      const reflection = await rowMenu(page, REF.id);
      assert(reflection.map((item) => item.command).join(",") === "scenario.compare-with-source,scenario.preview-changes,project.delete",
        `reflection row menu ${JSON.stringify(reflection.map((item) => item.command))}`);
      assert(reflection[reflection.length - 1]?.command === "project.delete", "Delete must be the last row on a what-if too");
      await dismissMenu(page);
      await capture(page, "01-register-row-menu");
      return { source: source.map((item) => item.command), reflection: reflection.map((item) => item.command) };
    });

    await scenario("02", "the window asks in the page, says p.24's answer, and Cancel writes nothing", async () => {
      await rowMenu(page, SRC);
      await clickMenuCommand(page, "project.delete");
      const dialog = await dialogState(page);
      assert(dialog, "no delete window was mounted");
      assert(dialog.target === SRC, `window names ${dialog.target}`);
      assert(dialog.label === "Delete Project", `window label ${dialog.label}`);
      assert(dialog.open, "the window is not an open dialog");
      assert(Object.keys(dialog.claims).sort().join(",") === "read-only,reflections,removes",
        `the window says ${JSON.stringify(Object.keys(dialog.claims))}`);
      // p.24's consequence, in the window before the write is possible.
      assert(/reflections stay as what-if projects/i.test(dialog.claims.reflections), `reflections claim ${dialog.claims.reflections}`);
      assert(/Source Project field reads empty/i.test(dialog.claims.reflections), `reflections claim ${dialog.claims.reflections}`);
      assert(/cannot be undone/i.test(dialog.claims.removes), `removes claim ${dialog.claims.removes}`);
      assert(/shared reference project is read-only/i.test(dialog.claims["read-only"]), `read-only claim ${dialog.claims["read-only"]}`);
      assert(dialog.cancel && dialog.confirm, "the window is missing a cancel or a confirm");
      await capture(page, "02-delete-window");
      await actOnDialog(page, "cancel");
      await page.waitFor(`(!document.querySelector("[data-project-delete-dialog]"))`, "the window after cancel", 8000);
      const stillThere = await rowState(page, SRC);
      assert(stillThere, "Cancel removed the row, which it must not do");
      const links = await serviceLinks(page, [REF.id]);
      assert(links.links?.[REF.id], `cancel must leave the link alone: ${JSON.stringify(links)}`);
      await dismissMenu(page);
      return { claims: Object.keys(dialog.claims), rowSurvived: Boolean(stillThere) };
    });

    await scenario("03", "confirming deletes the source and empties the reflection's Source Project field", async () => {
      // The cell must be holding the source id before the write, or the "now empty" claim is vacuous.
      const before = await rowState(page, REF.id);
      assert(before?.source === REF.id || before?.sourceText === SRC,
        `the reflection's Source Project cell does not name the source before the delete: ${JSON.stringify(before)}`);
      await rowMenu(page, SRC);
      await clickMenuCommand(page, "project.delete");
      await page.waitForSelector('[data-project-delete-dialog]', "the delete window");
      await actOnDialog(page, "confirm");
      await page.waitFor(
        `(!document.querySelector('tr[data-project-row="${SRC}"]')) && Boolean(document.querySelector("[data-scenario-operation-notice]"))`,
        "the source row to leave the register",
        20000,
      );
      await page.waitFor(
        `Boolean(document.querySelector('[data-project-source-link-empty="${REF.id}"]'))`,
        "the reflection's Source Project cell to read empty",
        20000,
      );
      const gone = await rowState(page, SRC);
      assert(!gone, "the deleted row is still rendered");
      const after = await rowState(page, REF.id);
      assert(after?.sourceEmpty === REF.id && !after?.source, `the cell still claims a source: ${JSON.stringify(after)}`);
      // The oracle the second way: the service's own batch read, not the repaint of it.
      const links = await serviceLinks(page, [REF.id]);
      assert(!links.links?.[REF.id], `the service still links the reflection: ${JSON.stringify(links)}`);
      assert(links.unlinked.includes(REF.id), `the reflection is not reported as unlinked: ${JSON.stringify(links)}`);
      assert(!links.orphaned.includes(REF.id), "the link was reported as orphaned, not unlinked - p.24 says deleted");
      const notice = await noticeState(page);
      assert(notice?.state === "ok", `notice ${JSON.stringify(notice)}`);
      assert(new RegExp(`Deleted ${SRC}`).test(notice.text), `notice text ${notice.text}`);
      assert(/Source Project field/i.test(notice.text), `notice text ${notice.text}`);
      await capture(page, "03-after-delete");
      return { notice: notice.text, cell: after?.sourceEmpty, unlinked: links.unlinked };
    });

    await scenario("04", "the reflection survives as What-If and its menu loses the merge entry", async () => {
      const row = await rowState(page, REF.id);
      assert(row, "the reflection disappeared with its source");
      assert(/^What-If$|^What-if$/i.test(row.status ?? ""), `the surviving row's status cell reads ${row.status}`);
      const menu = await rowMenu(page, REF.id);
      const commands = menu.map((item) => item.command);
      assert(commands.join(",") === "scenario.compare-with-source,project.delete",
        `after the delete the row still offers ${JSON.stringify(commands)}`);
      // The same shape read the second way, straight from the service that owns it.
      const state = await rest(page, "GET", `/api/projects/${REF.id}/scenario/menu-state`);
      assert(state.status === 200, `menu-state ${state.status} ${state.code}`);
      assert(state.json?.what_if_status === true, `what_if_status ${state.json?.what_if_status}`);
      assert(state.json?.has_source_link === false, `has_source_link ${state.json?.has_source_link}`);
      assert(state.json?.merge_reflection?.visible === false, `merge visible ${JSON.stringify(state.json?.merge_reflection)}`);
      assert(state.json?.merge_reflection?.hidden_reason === "MENU_MERGE_HIDDEN_WHAT_IF_WITHOUT_SOURCE",
        `hidden_reason ${state.json?.merge_reflection?.hidden_reason}`);
      // And the surviving row is a real project: opening it is the register's own control.
      const opened = await rest(page, "POST", `/api/projects/${REF.id}/open`, {});
      assert(opened.status === 200, `opening the surviving reflection returned ${opened.status} ${opened.code}`);
      await dismissMenu(page);
      await capture(page, "04-reflection-survives");
      return { status: row.status, commands, hidden: state.json?.merge_reflection?.hidden_reason };
    });

    await scenario("05", "deleting the row that is open leaves the workspace on another project", async () => {
      await reloadRegister(page);
      const openButton = await page.evaluate(`(() => {
        const button = document.querySelector('[data-project-open="${OPENED}"]');
        if (!button) return false;
        button.click();
        return true;
      })()`);
      assert(openButton, `${OPENED} has no Open control on the register`);
      await page.waitFor(
        `(document.querySelector(".cp-project")?.getAttribute("data-project-id") ?? "") === ${JSON.stringify(OPENED)}`,
        "the workspace to switch to the fixture",
        25000,
      );
      await sleep(1200);
      assert((await headerProject(page)) === OPENED, `header project ${await headerProject(page)}`);
      // The tab strip while the fixture is the context project - this is the list the recovery reads,
      // measured from the page rather than from what the walk hopes the shell kept.
      const tabsBefore = await openTabs(page);
      assert(tabsBefore.includes(SEALED), `${SEALED} is not an open tab to return to: ${JSON.stringify(tabsBefore)}`);
      await openRegister(page);
      await rowMenu(page, OPENED);
      await clickMenuCommand(page, "project.delete");
      await page.waitForSelector('[data-project-delete-dialog]', "the delete window");
      await actOnDialog(page, "confirm");
      await page.waitFor(
        `(document.querySelector(".cp-project")?.getAttribute("data-project-id") ?? "") !== ${JSON.stringify(OPENED)}`,
        "the workspace to leave the deleted project",
        25000,
      );
      const landed = await headerProject(page);
      assert(landed && landed !== OPENED, `the workspace settled on ${landed}`);
      // The recovery returns to a tab the operator already had open rather than cold-opening whatever
      // row the register lists first: the probe measured a cold open of the heavy reference build
      // holding the page for ~25 s after the delete, which is a project open, not a deletion.
      const survivors = tabsBefore.filter((id) => id && id !== OPENED);
      assert(survivors.includes(landed),
        `the workspace opened ${landed} instead of returning to a tab that was already open: ${JSON.stringify(tabsBefore)}`);
      const service = await rest(page, "GET", `/api/projects/${landed}/p6/activities`, null);
      assert(service.status === 200, `the landed project's activity read answered ${service.status} ${service.code}`);
      const activityCount = Array.isArray(service.json?.activities) ? service.json.activities.length : null;
      assert(activityCount !== null, `the activity read carries no list: ${JSON.stringify(service.json).slice(0, 160)}`);
      await page.waitFor(
        `document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]").length === ${activityCount}`,
        `the grid to settle at the service's ${activityCount} activity rows for ${landed}`, 45000,
      );
      await sleep(900);
      await openRegister(page);
      const ids = await registerIds(page);
      assert(!ids.includes(OPENED), `the register still lists the deleted row: ${JSON.stringify(ids)}`);
      assert(ids.includes(SEALED), `the register lost the project that was switched to: ${JSON.stringify(ids)}`);
      const sealed = await rest(page, "POST", `/api/projects/${SEALED}/open`, {});
      assert(sealed.status === 200, `the seeded project no longer opens after the delete: ${sealed.status} ${sealed.code}`);
      await capture(page, "05-open-row-deleted");
      // Deleting the project the workspace stood on leaves the reads that open had queued in flight, and
      // they answer for a row the register no longer has. That is the cascade's own shape rather than a
      // defect - but only while every one of them names the deleted project, so the claim made at the end
      // of the walk is exactly as wide as this measurement and nothing else can borrow it.
      const orphan = apiFailures.filter((entry) => entry.scenario === "05");
      const strays = orphan.filter((entry) => !entry.url.includes(`/api/projects/${OPENED}/`));
      assert(strays.length === 0, `scenario 05 failed a read that is not the deleted project's: ${JSON.stringify(
        strays.map((item) => `${item.status} ${item.url}`))}`);
      orphanClaim.count = orphan.length;
      orphanClaim.paths = [...new Set(orphan.map((item) => `${item.status} ${item.url}`))].map(
        (line) => line.replace(OPENED, "<deleted>"));
      return { landed, tabs: tabsBefore, activityCount, rows: ids.length, orphanReads: orphan.length };
    });

    await scenario("06", "a refusal changes nothing, and a session-less delete never reaches the service", async () => {
      const before = await registerIds(page);
      const ghost = await rest(page, "DELETE", `/api/projects/${GHOST}`);
      assert(ghost.status === 403, `an unknown project id returned ${ghost.status} ${ghost.code}`);
      assert(ghost.code === "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED", `refusal code ${ghost.code}`);
      const after = await registerIds(page);
      assert(after.join(",") === before.join(","), `the register changed after a refusal: ${JSON.stringify(after)}`);
      // No cookie, same origin: the route must answer before it can look at any project.
      const anon = await rest(page, "DELETE", `/api/projects/${REF.id}`, null, { anonymous: true });
      assert(anon.status === 401, `a session-less delete returned ${anon.status} ${anon.code}`);
      assert(anon.code === "SESSION_REQUIRED", `session-less refusal code ${anon.code}`);
      const survivor = await rowState(page, REF.id);
      assert(survivor, "the anonymous delete removed the reflection row");
      const links = await serviceLinks(page, [REF.id]);
      assert(!links.links?.[REF.id] && links.unlinked.includes(REF.id), `the anonymous call disturbed the link: ${JSON.stringify(links)}`);
      await capture(page, "06-refusals");
      return { ghostStatus: ghost.status, ghostCode: ghost.code, anonStatus: anon.status, anonCode: anon.code };
    });

    await scenario("07", "the Persian register asks the same question in the same words", async () => {
      await reloadRegister(page, "fa");
      const menu = await rowMenu(page, REF.id);
      const del = menu.find((item) => item.command === "project.delete");
      assert(del?.label === "حذف", `Persian menu label ${del?.label}`);
      await clickMenuCommand(page, "project.delete");
      const dialog = await dialogState(page);
      assert(dialog?.label === "حذف پروژه", `Persian window label ${dialog?.label}`);
      assert(/حذف، این پروژه را از دفتر حذف می‌کند و بازگرداندنی نیست/.test(dialog.claims.removes), `fa removes ${dialog.claims.removes}`);
      assert(/بازتاب‌های آن به‌عنوان پروژهٔ what-if می‌مانند/.test(dialog.claims.reflections), `fa reflections ${dialog.claims.reflections}`);
      assert(/پروژهٔ مرجع مشترک فقط‌خواندنی است و هرگز حذف نمی‌شود/.test(dialog.claims["read-only"]), `fa read-only ${dialog.claims["read-only"]}`);
      assert(dialog.direction === "rtl", `window direction ${dialog.direction}`);
      assert(dialog.rect.left >= 0 && dialog.rect.top >= 0 && dialog.rect.right <= dialog.viewport.width
        && dialog.rect.bottom <= dialog.viewport.height, `window outside the viewport ${JSON.stringify(dialog.rect)}`);
      await capture(page, "07-persian-window");
      await actOnDialog(page, "cancel");
      await page.waitFor(`(!document.querySelector("[data-project-delete-dialog]"))`, "the window after cancel", 8000);
      const survivor = await rowState(page, REF.id);
      assert(survivor, "the Persian cancel removed the row");
      await dismissMenu(page);
      return { label: del?.label, window: dialog?.label, direction: dialog.direction };
    });

    report.deletedProjectReads = orphanClaim;
    report.noiseAttribution = {
      apiFailures: attributeWitnessNoise(report, "apiFailures", [
        { scenario: "06", urlPath: `/api/projects/${GHOST}`, status: 403, reason: "the register's route refuses an id this session does not own" },
        { scenario: "06", urlPath: `/api/projects/${REF.id}`, status: 401, reason: "a delete without a session never reaches the service" },
        { scenario: "05", token: OPENED, count: orphanClaim.count, reason: "the reads the deleted project's own open had queued before the cascade removed it" },
      ]),
      exceptions: attributeWitnessNoise(report, "exceptions", []),
      consoleErrors: attributeWitnessNoise(report, "consoleErrors", []),
    };
    const unexplained = [report.apiFailures, report.exceptions, report.consoleErrors]
      .reduce((total, list) => total + (Array.isArray(list) ? list.length : 0), 0);
    assert(unexplained === 0, `unexplained noise: ${JSON.stringify({ apiFailures: report.apiFailures, exceptions: report.exceptions, consoleErrors: report.consoleErrors })}`);
  } finally {
    if (witness) await witness.stop();
    if (report) {
      stampWitnessReport(report, scenarios);
      report.finishedAt = new Date().toISOString();
      writeFileSync(join(outDir, "witness.json"), JSON.stringify(report, null, 2));
      log(`\nreport: ${join(outDir, "witness.json")}`);
    }
    chrome.stop();
  }

  const failed = scenarios.filter((entry) => entry.status !== "pass");
  log(`\n${scenarios.length - failed.length}/${SCENARIO_IDS.length} scenarios passed`);
  for (const entry of failed) log(`FAILED ${entry.id}: ${String(entry.error ?? entry.name).split("\n")[0]}`);
  if (failed.length || scenarios.length !== SCENARIO_IDS.length) process.exitCode = 1;
}

main().catch((error) => {
  process.stderr.write(`${error && error.stack ? error.stack : error}\n`);
  process.exitCode = 1;
});
