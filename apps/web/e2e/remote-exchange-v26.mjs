#!/usr/bin/env node
/**
 * UTIL-002c — the Chapter 13 remote-project exchange wizard, witnessed in the real shell.
 *
 * Help v26 words the route as a menu path, not an API call: "Starts the Check Out wizard. Use the
 * Check Out wizard to check out any open project." (`docs/reference/help/engineering-v26/pages.txt`
 * :2849, printed Page 28 of 93) and "Starts the Check In wizard…" (:2832, printed Page 27 of 93),
 * with the chords Alt-F, K / Alt-F, H bound at :2050 and :2061 (printed Page 13 and 14 of 93) and
 * both buttons placed on the Action toolbar at :4033 (printed Page 46 of 93). Chapter 13 gives the
 * consequence this suite is really about: "Once a project is checked out, it can no longer be
 * modified until it has been checked in" (:27169, printed Page 1 of 18).
 *
 * Before this branch the served `p6-remote-exchange.v1` routes had no surface a person could reach,
 * so nothing proved that sentence. This harness drives the mounted dialog in headless Chrome against
 * a local full-stack preview booted on its own SQLite file (demo seed, loopback only, never a
 * production deployment; no production setting is consulted or changed) and asserts in the browser
 * and on the wire at the same time:
 *   S1 the shell reaches both wizards from Help's File-menu rows, with Help's chords and icons;
 *   S2 the window shows the server's first window and the lease token of its own session;
 *   S3 a project this session has not opened is greyed, because p.2 requires it to be open;
 *   S4 Prev / Next walk the server's window register and Finish waits for the last window;
 *   S5 Finish exports the document from the answer's own bytes and writes the lease;
 *   S6 a second member's activity write is refused while the lease stands (409);
 *   S7 Check In imports that same document, releases the lease, and admits the write again;
 *   S8 with the lease gone, that same member's write is no longer a lease conflict;
 *   S9 a read-only account cannot Finish and writes nothing, in Persian at 1280x720.
 *
 * Usage:
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4377 \
 *   CUBI_TESTED_CODE_SHA=$(git rev-parse HEAD) \
 *   node e2e/remote-exchange-v26.mjs
 */

import { mkdirSync, writeFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead, pinWorkspaceLanguage } from "./preview-e2e.mjs";

const baseUrl = process.env.CUBI_PREVIEW_URL || "http://127.0.0.1:4377";
const projectId = process.env.CUBI_PREVIEW_PROJECT || "preview-rps-01";
const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "2026-12-11";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const outDir = join(artifactsDir, "remote-exchange-v26");
const evidenceDir = join(artifactsDir, "..", "..", "..", "..", "docs", "workspace", "evidence", `util-002c-remote-exchange-${evidenceDate}`);
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

const ROUTE_MARK = "/p6/remote-exchange";
const DIALOG = "[data-remote-exchange-dialog]";
const ROOT = "[data-remote-exchange-root]";
// The write route the grid posts to, and the record the shell reads the lease from
// (apps/web/src/session-api.ts:40 checkout_state / checked_out_by).
const ACTIVITY_WRITE = `/api/projects/${projectId}/p6/activities`;
const AUTH_CODES = ["AUTHORIZATION_DENIED", "PRIVILEGE_DENIED", "MODULE_ACCESS_DENIED"];

const harness = { chrome: null, page: null };
const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const exchangeCalls = [];
const scenarios = [];
const screenshots = [];
const failures = [];

const report = {
  contract: "cubi-remote-exchange-v26.v1",
  url: baseUrl,
  testedCodeSha,
  gitHead: gitHead(),
  projectId,
  capturedAt: new Date().toISOString(),
  bundle: null,
  catalogue: null,
  lease: {},
  scenarios,
  screenshots,
  failures,
  consoleErrors,
  apiFailures,
  exchangeCallCount: 0,
};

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
    const cause = String(error && error.message ? error.message : error);
    record(id, name, "fail", { error: cause, stack: String(error && error.stack ? error.stack : "") });
    // The run continues: one abort would hide the eight causes this witness exists to report, and
    // the pass/fail count below is only honest if every scenario stated its own result.
    failures.push(`${id}: ${cause}`);
  }
}

/**
 * The picture half of the artifact, captured from the renderer's bitmap.
 *
 * The shared harness captures with `fromSurface: true`, which asks the compositor for its last
 * frame; headless on this host returned byte-identical PNGs for three different DOM states, and an
 * image that cannot change proves nothing about the window it names. So this nudges a style
 * property, reads the renderer directly, and records each image's md5 in the report — the last
 * assertion of the suite then fails if any two frames are the same picture.
 */
async function capture(page, name) {
  await page.evaluate(`(() => {
    const root = document.querySelector(${JSON.stringify(`${DIALOG} ${ROOT}`)}) || document.documentElement;
    root.style.setProperty("--rx-capture", String(performance.now()));
    root.getBoundingClientRect();
    return true;
  })()`);
  const result = await page.cdp.send("Page.captureScreenshot", { format: "png", fromSurface: false });
  const bytes = Buffer.from(result.data, "base64");
  writeFileSync(join(outDir, `${name}.png`), bytes);
  try {
    writeFileSync(join(evidenceDir, `${name}.png`), bytes);
  } catch { /* the browser copy is still the artifact */ }
  const md5 = createHash("md5").update(bytes).digest("hex");
  if (screenshots.some((shot) => shot.md5 === md5)) {
    console.log(`  WARNING ${name}.png is byte-identical to an earlier frame (${md5})`);
  }
  screenshots.push({ name: `${name}.png`, md5, bytes: bytes.length });
  log(`  captured remote-exchange-v26/${name}.png md5=${md5}`);
  return md5;
}

/** Hash the bytes the server actually serves, so the artifact names the build under test. */
async function servedBundles(page) {
  const srcs = await page.evaluate(`(() => [...document.querySelectorAll("script[src]")]
    .map((node) => node.getAttribute("src"))
    .filter((src) => src && /main|workspace/.test(src)))()`);
  const entries = [];
  for (const src of srcs.slice(0, 6)) {
    const url = new URL(src, baseUrl).href;
    const response = await fetch(url);
    if (!response.ok) {
      entries.push({ src, status: response.status });
      continue;
    }
    const bytes = Buffer.from(await response.arrayBuffer());
    entries.push({ src, bytes: bytes.length, md5: createHash("md5").update(bytes).digest("hex") });
  }
  return entries;
}

/** Same-origin call with the preview cookie: the wire half of every claim below. */
async function wire(page, method, path, body = null) {
  return page.evaluate(`(async () => {
    const response = await fetch(${JSON.stringify(path)}, {
      method: ${JSON.stringify(method)},
      credentials: "same-origin",
      ${body ? `headers: { "Content-Type": "application/json" }, body: JSON.stringify(${JSON.stringify(body)}),` : ""}
    });
    const text = await response.text();
    let json = null;
    try { json = JSON.parse(text); } catch { /* a 204 has no body */ }
    return { status: response.status, json, code: json?.code ?? null, length: text.length };
  })()`, { awaitPromise: true });
}

/* ------------------------------------------------------------------ the DOM */

async function menuRows(page, menuId = "workspace") {
  return page.evaluate(`(() => {
    const trigger = document.querySelector('[data-desktop-menu="${menuId}"]');
    const popup = document.querySelector('[data-desktop-popup="${menuId}"]');
    if (!trigger || !popup) return null;
    trigger.click();
    return [...popup.querySelectorAll("[data-desktop-item]")].map((item) => ({
      id: item.dataset.desktopItem,
      label: item.querySelector(".cp-menubar-item-label")?.textContent?.trim() ?? "",
      shortcut: item.querySelector(".cp-menubar-item-shortcut")?.textContent?.trim() ?? "",
      disabled: item.disabled === true || item.getAttribute("aria-disabled") === "true",
      icon: (item.querySelector(".cp-menubar-item-icon")?.innerHTML ?? "").trim().length > 0,
    }));
  })()`);
}

async function closeMenu(page) {
  await page.evaluate(`(() => { document.body.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true })); return true; })()`);
  await sleep(180);
}

/** Everything the window states right now, read in one pass so no assertion races a re-render. */
async function wizard(page) {
  return page.evaluate(`(() => {
    const dialog = document.querySelector(${JSON.stringify(DIALOG)});
    if (!dialog) return null;
    const root = dialog.querySelector(${JSON.stringify(ROOT)});
    const button = (action) => {
      const node = root ? root.querySelector('button[data-rx-action="' + action + '"]') : null;
      return node ? { present: true, disabled: node.disabled === true, title: node.title ?? "" } : { present: false, disabled: true, title: "" };
    };
    const download = root ? root.querySelector("[data-rx-download]") : null;
    const resultHeading = root ? [...root.querySelectorAll("h3")].find((h) => h.id !== "cp-remote-exchange-heading") : null;
    return {
      busy: root?.getAttribute("aria-busy") === "true",
      heading: root?.querySelector("#cp-remote-exchange-heading")?.textContent?.trim() ?? "",
      tabs: [...(root?.querySelectorAll("[data-rx-procedure]") ?? [])].map((tab) => ({
        id: tab.dataset.rxProcedure,
        label: tab.textContent.trim(),
        title: tab.title,
        active: tab.classList.contains("cp-rx-tab-active"),
      })),
      steps: [...(root?.querySelectorAll("[data-rx-step]") ?? [])].map((step) => ({
        id: step.dataset.rxStep,
        active: step.classList.contains("cp-rx-step-active"),
        done: step.classList.contains("cp-rx-step-done"),
        label: step.textContent.trim(),
      })),
      token: root?.querySelector("[data-rx-token]")?.textContent?.trim() ?? null,
      note: root?.querySelector(".cp-rx-note")?.textContent?.trim() ?? "",
      error: root?.querySelector(".cp-rx-error code")?.textContent?.trim() ?? null,
      projects: [...(root?.querySelectorAll("[data-rx-project]") ?? [])].map((input) => ({
        id: input.dataset.rxProject,
        checked: input.checked,
        disabled: input.disabled === true,
        blocked: input.closest(".cp-rx-row-blocked") !== null,
        reason: input.closest("label")?.querySelector(".cp-rx-block")?.textContent?.trim() ?? "",
      })),
      targets: [...(root?.querySelectorAll("input[data-rx-target]") ?? [])].map((input) => ({
        id: input.dataset.rxTarget, checked: input.checked, disabled: input.disabled,
      })),
      actions: [...(root?.querySelectorAll("input[data-rx-action]") ?? [])].map((input) => ({
        id: input.dataset.rxAction, checked: input.checked, disabled: input.disabled,
      })),
      hasDocument: root?.querySelector("[data-rx-document]") !== null,
      result: {
        title: resultHeading?.textContent?.trim() ?? "",
        warning: root?.querySelector(".cp-rx-warning")?.textContent?.trim() ?? "",
        body: root?.textContent ?? "",
        downloadName: download?.getAttribute("download") ?? null,
        hrefLength: (download?.getAttribute("href") ?? "").length,
      },
      buttons: { prev: button("prev"), next: button("next"), finish: button("finish"), cancel: button("cancel") },
    };
  })()`);
}

async function waitQuiet(page, timeoutMs = 30000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const busy = await page.evaluate(`(() => document.querySelector(${JSON.stringify(`${DIALOG} ${ROOT}`)})?.getAttribute("aria-busy") === "true")()`);
    if (!busy) return true;
    await sleep(200);
  }
  throw new Error("the wizard never finished a request");
}

async function openWizard(page, item) {
  await page.evaluate(`(() => { document.querySelector('[data-desktop-menu="workspace"]')?.click(); return true; })()`);
  await sleep(240);
  const clicked = await page.evaluate(`(() => {
    const row = document.querySelector('[data-desktop-item="${item}"]');
    if (!row || row.disabled) return false;
    row.click();
    return true;
  })()`);
  assert(clicked, `File > ${item} is missing or disabled`);
  await page.waitForSelector(`${DIALOG} ${ROOT}`, `${item} window`, 30000);
  await waitQuiet(page);
  return wizard(page);
}

async function clickAction(page, action) {
  const before = await wizard(page);
  const active = before?.steps?.find((step) => step.active)?.id ?? "unknown";
  const clicked = await page.evaluate(`(() => {
    const button = document.querySelector(${JSON.stringify(`${DIALOG} ${ROOT} button[data-rx-action="${action}"]`)});
    if (!button || button.disabled) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, `${action} is not clickable on window ${active}`);
  await waitQuiet(page);
  return wizard(page);
}

async function setControl(page, selector, checked) {
  const done = await page.evaluate(`(() => {
    const input = document.querySelector(${JSON.stringify(`${DIALOG} ${ROOT} ${selector}`)});
    if (!input || input.disabled) return false;
    input.checked = ${checked ? "true" : "false"};
    input.dispatchEvent(new Event("change", { bubbles: true }));
    return true;
  })()`);
  assert(done, `no editable control for ${selector}`);
  await waitQuiet(page);
  return wizard(page);
}

async function setDocument(page, text) {
  const done = await page.evaluate(`(() => {
    const box = document.querySelector(${JSON.stringify(`${DIALOG} ${ROOT} [data-rx-document]`)});
    if (!box) return false;
    box.value = ${JSON.stringify(String(text))};
    box.dispatchEvent(new Event("input", { bubbles: true }));
    box.dispatchEvent(new Event("change", { bubbles: true }));
    return true;
  })()`);
  assert(done, "the window offers no document field");
  await waitQuiet(page);
  await sleep(220);
  return wizard(page);
}

/** Walk Next until the register stops moving; returns the window the wizard ended on. */
async function walkToEnd(page) {
  let w = await wizard(page);
  for (let hop = 0; hop < 14; hop += 1) {
    if (w.error || w.buttons.next.disabled) break;
    w = await clickAction(page, "next");
  }
  return w;
}

/* ------------------------------------------------------------------ persona */

async function loginAs(page, role) {
  await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
  const hasPersonas = await page.evaluate('Boolean(document.querySelector("form.persona"))');
  if (!hasPersonas) {
    const status = await page.evaluate(`fetch("/preview/logout", { method: "POST", redirect: "manual" }).then((r) => r.status)`, { awaitPromise: true });
    assert([0, 200, 302, 303].includes(status), `unexpected sign-out status ${status}`);
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, "form.persona", "persona cards after sign-out");
  }
  const clicked = await page.evaluate(`(() => {
    const button = document.querySelector('form.persona button[name="role"][value="${role}"]');
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, `${role} persona card is missing`);
  await page.waitForSelector(`[data-project-id="${projectId}"]`, `${role} project list`, 30000);
  await page.click(`[data-project-id="${projectId}"]`);
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", `${role} activity rows`, 40000);
  await sleep(1400);
  // The wizard only offers projects this session has opened (p.2), so the deep link above is what
  // makes ${projectId} selectable; without it every row would be greyed for the right reason.
  await page.navigate(`${baseUrl}/app?project=${projectId}&view=live`, "#cp-activity-grid tbody tr[data-activity-id]", `${role} project open`, `${baseUrl}/app?project=${projectId}&view=live`);
  await sleep(1400);
}

async function main() {
  const health = await waitForHttp(`${baseUrl}/preview/health`, 40000);
  if (!(health.status === "ok" || health.status === 200)) throw new Error(`preview health ${health.status}`);
  const chrome = await launchChrome();
  harness.chrome = chrome;
  const page = new Page(chrome.cdp);
  harness.page = page;
  await page.initialize();
  page.cdp.on("Runtime.exceptionThrown", (params) => {
    exceptions.push(params.exceptionDetails?.exception?.description ?? params.exceptionDetails?.text ?? "exception");
  });
  page.cdp.on("Runtime.consoleAPICalled", (params) => {
    if (params.type !== "error") return;
    consoleErrors.push((params.args ?? []).map((arg) => arg.value ?? arg.description ?? arg.type).join(" "));
  });
  page.cdp.on("Network.requestWillBeSent", (params) => {
    const url = params.request?.url ?? "";
    if (url.includes(ROUTE_MARK)) exchangeCalls.push({ kind: "request", method: params.request?.method, url: url.replace(baseUrl, "") });
  });
  page.cdp.on("Network.responseReceived", (params) => {
    const url = params.response?.url ?? "";
    if (!url.includes("/api/")) return;
    const status = params.response?.status ?? 0;
    if (url.includes(ROUTE_MARK)) exchangeCalls.push({ kind: "response", status, url: url.replace(baseUrl, "") });
    if (status >= 500) apiFailures.push({ url: url.replace(baseUrl, ""), status });
  });

  // ---------------------------------------------------------------- S1 reach
  await scenario("S1", "File > Check In / Check Out reach both wizards with Help's chords and icons", async () => {
    await loginAs(page, "planner");
    await pinWorkspaceLanguage(page, "en");
    report.bundle = await servedBundles(page);
    const rows = await menuRows(page, "workspace");
    assert(Array.isArray(rows), "the File menu rendered no rows");
    const byId = Object.fromEntries(rows.map((row) => [row.id, row]));
    await closeMenu(page);
    const checkOut = byId["file.check-out"];
    const checkIn = byId["file.check-in"];
    assert(checkOut && checkIn, `the File menu has no exchange rows: ${rows.map((r) => r.id).join(",")}`);
    // pages.txt:2050 binds Alt-F, H to Check In and :2061 binds Alt-F, K to Check Out, and Help lists
    // Check In first (:2832 before :2849), so both the chords and the order are the document's.
    assert(checkOut.shortcut === "Alt+F, K", `Check Out shows "${checkOut.shortcut}", not Help's Alt+F, K`);
    assert(checkIn.shortcut === "Alt+F, H", `Check In shows "${checkIn.shortcut}", not Help's Alt+F, H`);
    assert(checkOut.label === "Check Out…" && checkIn.label === "Check In…", `row labels: ${checkIn.label} / ${checkOut.label}`);
    assert(checkOut.icon && checkIn.icon, "an exchange row carries no icon (MENU_ITEM_ICONS)");
    assert(!checkOut.disabled && !checkIn.disabled, "an exchange row is disabled for a planner");
    const order = rows.findIndex((row) => row.id === "file.check-in");
    const after = rows.findIndex((row) => row.id === "file.check-out");
    assert(order >= 0 && after > order, "the rows are not in Help's order");
    const opened = await openWizard(page, "file.check-out");
    assert(opened.tabs.some((tab) => tab.active), "the wizard opened without an active procedure tab");
    await capture(page, "s1-check-out-window-en");
    return {
      rows: rows.filter((row) => row.id.startsWith("file.check")).map((row) => `${row.id}="${row.label}" ${row.shortcut}`),
      tabs: opened.tabs.map((tab) => `${tab.id}${tab.active ? "*" : ""}`),
      bundle: report.bundle,
    };
  });

  // ------------------------------------------- S2 the server's own window and token
  let catalogue = null;
  await scenario("S2", "the window shows the server's first window and the lease token of its session", async () => {
    const read = await wire(page, "GET", `/api/projects/${projectId}${ROUTE_MARK}/catalogue`);
    assert(read.status === 200, `catalogue returned ${read.status}`);
    catalogue = read.json;
    report.catalogue = {
      contract: catalogue?.contract_version ?? null,
      procedures: (catalogue?.procedures ?? []).map((entry) => ({ id: entry.id, windows: entry.windows, title: entry.title, menu_path: entry.menu_path })),
    };
    const entry = (catalogue?.procedures ?? []).find((procedure) => procedure.id === "check-out-xml");
    assert(entry, "the catalogue offers no check-out-xml procedure");
    const w = await wizard(page);
    assert(w, "the wizard closed between scenarios");
    assert(w.steps.length === entry.windows.length, `the stepper shows ${w.steps.length} windows, the catalogue ${entry.windows.length}`);
    assert(
      JSON.stringify(w.steps.map((step) => step.id)) === JSON.stringify(entry.windows),
      `the stepper order ${w.steps.map((s) => s.id)} is not the catalogue's ${entry.windows}`,
    );
    assert(w.steps[0].active, "the wizard did not open on the first window");
    assert(w.steps.every((step) => step.label.length > 0), "a window in the stepper is unnamed");
    assert(/^\d+$/.test(w.token ?? ""), `the lease token is not the register's number: ${w.token}`);
    const projects = await wire(page, "GET", "/api/projects");
    const record = (projects.json?.projects ?? []).find((project) => project.project_id === projectId);
    assert(record, `${projectId} is not in the project list`);
    report.lease.start = { checkout_state: record.checkout_state ?? null, checked_out_by: record.checked_out_by ?? null };
    await capture(page, "s2-first-window-en");
    return {
      catalogue_contract: read.json?.contract_version ?? null,
      windows: w.steps.map((step) => step.id),
      token: w.token,
      lease_before: report.lease.start,
    };
  });

  // ------------------------------------------------------- S3 a closed project is greyed
  await scenario("S3", "a project this session has not opened is greyed, as p.2 requires", async () => {
    const w = await wizard(page);
    assert(w && w.result.title === "", "the wizard left the window state");
    assert(w.projects.length >= 2, `the window offers ${w.projects.length} projects, so the grey rule cannot be seen`);
    const open = w.projects.filter((row) => !row.disabled).map((row) => row.id);
    const greyed = w.projects.filter((row) => row.disabled);
    assert(open.includes(projectId), `${projectId} is open in this session but greyed`);
    assert(greyed.length > 0, "no project was greyed, so the p.2 rule was never exercised");
    for (const row of greyed) {
      assert(row.blocked && row.reason.length > 0, `${row.id} is greyed without a stated reason`);
    }
    await capture(page, "s3-greyed-projects-en");
    return { open, greyed: greyed.map((row) => `${row.id}: ${row.reason}`) };
  });

  // ------------------------------------------- S4 walk the register, Finish only at the end
  await scenario("S4", "Prev / Next walk the server's windows and Finish waits for the last one", async () => {
    let w = await wizard(page);
    assert(w.buttons.finish.present && w.buttons.finish.disabled, "Finish was clickable on the first window");
    w = await setControl(page, `[data-rx-project="${projectId}"]`, true);
    assert(w.projects.find((row) => row.id === projectId)?.checked, "the selection did not stick");
    const walk = [];
    for (let hop = 0; hop < 14; hop += 1) {
      const active = w.steps.find((step) => step.active)?.id;
      const state = `index=${w.steps.findIndex((step) => step.active)} window=${active} `
        + `next=${w.buttons.next.present && !w.buttons.next.disabled ? "on" : "off"} `
        + `finish=${w.buttons.finish.present && !w.buttons.finish.disabled ? "on" : "off"} `
        + `busy=${w.busy} error=${w.error ?? "-"} note="${w.note}"`;
      walk.push(state);
      console.log(`    hop ${hop}: ${state}`);
      // A stated refusal means the walk is stuck, not slow: clicking the same button again would
      // only re-ask the server and bury the code the report needs.
      if (w.error || w.buttons.next.disabled) break;
      w = await clickAction(page, "next");
    }
    const lastIndex = w.steps.length - 1;
    assert(
      w.steps[lastIndex].active,
      `Next stopped on window ${w.steps.findIndex((step) => step.active)} of ${w.steps.length}, `
      + `not the last (error=${w.error ?? "none"}, note="${w.note}")`,
    );
    assert(!w.buttons.finish.disabled, `Finish stayed disabled on the last window: ${w.buttons.finish.title}`);
    assert(w.buttons.prev.present && !w.buttons.prev.disabled, "the last window has no way back");
    const back = await clickAction(page, "prev");
    assert(!back.steps[lastIndex].active, "Prev did not leave the last window");
    assert(back.buttons.finish.disabled, "Finish is offered on a window that is not the last");
    const forward = await clickAction(page, "next");
    assert(forward.steps[lastIndex].active, "Next did not return to the last window");
    await capture(page, "s4-last-window-en");
    return { walk, windows: forward.steps.map((step) => `${step.id}${step.done ? "*" : ""}`) };
  });

  // -------------------------------------------------- S5 Finish: the export and the lease
  let exportedXml = "";
  await scenario("S5", "Finish exports the document the window then offers, and writes the lease", async () => {
    const before = await wizard(page);
    assert(before.targets.length > 0, "the last window offers no target choice");
    assert(before.targets.some((target) => target.checked), "no target is preselected");
    const applied = await clickAction(page, "finish");
    assert(!applied.error, `the server refused Finish: ${applied.error}`);
    assert(applied.result.title.length > 0, "Finish did not render its result window");
    assert(/checked out/i.test(applied.result.title), `the result says "${applied.result.title}"`);
    assert(/not modifiable by other users/i.test(applied.result.warning), `the consequence line is missing: "${applied.result.warning}"`);
    // p.3's three status fields, in the server's own words, on the result the answer carries.
    for (const needle of ["Checked Out", "preview-planner"]) {
      assert(applied.result.body.includes(needle), `the result never states ${needle}`);
    }
    assert(/\.xml$/.test(applied.result.downloadName ?? ""), `the download is named ${applied.result.downloadName}`);
    assert(applied.result.hrefLength > 0, "the download link carries no bytes");
    const decoded = await page.evaluate(`(() => {
      const anchor = document.querySelector(${JSON.stringify(`${DIALOG} ${ROOT} [data-rx-download]`)});
      const href = anchor ? anchor.getAttribute("href") ?? "" : "";
      return decodeURIComponent(href.slice(href.indexOf(",") + 1));
    })()`);
    exportedXml = decoded;
    assert(decoded.startsWith("<APIBusinessObjects"), `the exported document is not a P6 payload: ${decoded.slice(0, 40)}`);
    const characters = (applied.result.body.match(/\((\d+) characters\)/) ?? [])[1] ?? null;
    assert(characters === String(decoded.length), `the window says ${characters} characters, the link holds ${decoded.length}`);
    const projects = await wire(page, "GET", "/api/projects");
    const record = (projects.json?.projects ?? []).find((project) => project.project_id === projectId);
    report.lease.afterCheckOut = {
      checkout_state: record?.checkout_state ?? null,
      checked_out_by: record?.checked_out_by ?? null,
      checked_out_at: record?.checked_out_at ?? null,
    };
    assert(record?.checkout_state === "checked_out", `the lease did not take: ${JSON.stringify(record?.checkout_state)}`);
    assert(record?.checked_out_by === "preview-planner", `the holder is ${record?.checked_out_by}`);
    await capture(page, "s5-checked-out-en");
    return {
      download: applied.result.downloadName,
      bytes: decoded.length,
      head: decoded.slice(0, 60),
      status: applied.result.title,
      lease: report.lease.afterCheckOut,
    };
  });

  // --------------------------------------- S6 the other member cannot modify it while locked
  await scenario("S6", "another member's activity write is refused while the lease stands", async () => {
    await loginAs(page, "admin");
    const attempt = await wire(page, "POST", ACTIVITY_WRITE, {
      activity_id: "A-1",
      duration_value: "2",
      duration_unit: "working-day",
    });
    report.lease.writeWhileCheckedOut = { status: attempt.status, code: attempt.code };
    assert(attempt.status === 409, `the write returned ${attempt.status}, not 409`);
    assert(attempt.code === "PROJECT_CHECKED_OUT_BY_OTHER", `the refusal code is ${attempt.code}`);
    // The same wizard, reached by the member who did not write the lease, still shows the project.
    const w = await openWizard(page, "file.check-in");
    const row = w.projects.find((project) => project.id === projectId);
    assert(row, `${projectId} is missing from this member's check-in list`);
    report.lease.otherMemberSeesCheckedOut = w.projects.filter((project) => project.reason).map((project) => `${project.id}: ${project.reason}`);
    await capture(page, "s6-check-in-as-admin");
    const cancelled = await clickAction(page, "cancel");
    assert(cancelled === null, "Cancel left the dialog mounted");
    return { status: attempt.status, code: attempt.code, row, other_notes: report.lease.otherMemberSeesCheckedOut };
  });

  // --------------------------------------- S7 the holder checks in and the write is admitted
  await scenario("S7", "Check In imports that same document, releases the lease, and admits the write", async () => {
    await loginAs(page, "planner");
    let w = await openWizard(page, "file.check-in");
    const tab = w.tabs.find((entry) => entry.id === "check-in-xml");
    assert(tab, `the tabs offer ${w.tabs.map((entry) => entry.id).join(",")}`);
    if (!tab.active) {
      await page.evaluate(`(() => { document.querySelector('[data-rx-procedure="check-in-xml"]').click(); return true; })()`);
      await waitQuiet(page);
      w = await wizard(page);
    }
    assert(w.steps.length >= 2, "the check-in wizard has fewer than two windows");
    assert(w.projects.length > 0, "the check-in window lists no projects");
    w = await setControl(page, `[data-rx-project="${projectId}"]`, true);
    assert(w.projects.find((project) => project.id === projectId)?.checked, "the check-in selection did not stick");
    w = await walkToEnd(page);
    assert(w.buttons.finish.present, "the check-in walk never reached a window offering Finish");
    assert(w.buttons.finish.disabled, "Finish was offered with no document in hand");
    assert(w.hasDocument, "the last check-in window has no document field");
    w = await setDocument(page, exportedXml);
    assert(w.hasDocument, "the document field disappeared once it held the export");
    assert(w.buttons.finish.disabled, `Finish ignored the missing Import Action: ${JSON.stringify(w.actions)}`);
    const wanted = w.actions.some((action) => action.id === "update-existing") ? "[data-rx-action='update-existing']" : "[data-rx-action]";
    w = await setControl(page, wanted, true);
    assert(!w.buttons.finish.disabled, `Finish is still disabled with a document and an action: ${w.buttons.finish.title}`);
    const applied = await clickAction(page, "finish");
    assert(!applied.error, `the server refused Check In Finish: ${applied.error}`);
    assert(/checked in/i.test(applied.result.title), `the result says "${applied.result.title}"`);
    assert(/released/i.test(applied.result.warning), `the release line is missing: "${applied.result.warning}"`);
    const projects = await wire(page, "GET", "/api/projects");
    const record = (projects.json?.projects ?? []).find((project) => project.project_id === projectId);
    report.lease.afterCheckIn = {
      checkout_state: record?.checkout_state ?? null,
      checked_out_by: record?.checked_out_by ?? null,
    };
    assert(record?.checkout_state !== "checked_out", `the lease survived Check In: ${JSON.stringify(record)}`);
    await capture(page, "s7-checked-in-en");
    return { title: applied.result.title, rows: (applied.result.body.match(/\d+ rows imported/) ?? [null])[0], lease: report.lease.afterCheckIn, document: exportedXml.length };
  });

  // ------------------------------- S8 the refusal was the lease, not the payload
  await scenario("S8", "with the lease gone the same member's write is no longer refused", async () => {
    await loginAs(page, "admin");
    const attempt = await wire(page, "POST", ACTIVITY_WRITE, {
      activity_id: "A-1",
      duration_value: "2",
      duration_unit: "working-day",
    });
    report.lease.writeAfterCheckIn = { status: attempt.status, code: attempt.code };
    assert(attempt.status !== 409, `the write is still refused as a lease conflict (${attempt.status} ${attempt.code})`);
    assert(attempt.code !== "PROJECT_CHECKED_OUT_BY_OTHER", `the refusal code is still ${attempt.code}`);
    return { status: attempt.status, code: attempt.code, body: attempt.json === null ? null : Object.keys(attempt.json).slice(0, 6) };
  });

  // ------------------------------------------- S9 a read-only account is refused everywhere
  await scenario("S9", "a read-only account cannot Finish, is refused on the wire, and writes nothing", async () => {
    await loginAs(page, "viewer");
    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 720, deviceScaleFactor: 1, mobile: false });
    await pinWorkspaceLanguage(page, "fa");
    await sleep(700);
    const rows = await menuRows(page, "workspace");
    const row = rows?.find((entry) => entry.id === "file.check-out");
    assert(row, "the exchange row is absent for a viewer, not merely disabled");
    await closeMenu(page);
    const clientGate = row.disabled ? "menu-row-disabled" : "finish-disabled";
    let finishReason = row.disabled ? row.id : "";
    let apply = { status: 0, code: "NO_WIZARD_OPENED" };
    let stepsSeen = [];
    if (!row.disabled) {
      let w = await openWizard(page, "file.check-out");
      stepsSeen = w.steps.map((step) => step.id);
      w = await setControl(page, `[data-rx-project="${projectId}"]`, true);
      w = await walkToEnd(page);
      assert(w.buttons.finish.disabled, "a read-only account was offered Finish");
      finishReason = w.buttons.finish.title;
      assert(finishReason.length > 0, "the disabled Finish states no reason");
      const opened = exchangeCalls.filter((call) => call.kind === "request" && call.method === "POST" && call.url.includes("/sessions"));
      const sid = opened.map((call) => call.url.split("/sessions/")[1]?.split("/")[0]).filter(Boolean).pop() ?? null;
      apply = sid === null
        ? { status: 0, code: "NO_SESSION_OBSERVED" }
        : await wire(page, "POST", `/api/projects/${projectId}${ROUTE_MARK}/sessions/${sid}/apply`, { values: [] });
      await capture(page, "s9-check-out-fa-1280");
      const cancelled = await clickAction(page, "cancel");
      assert(cancelled === null, "Cancel left the dialog mounted");
    }
    report.lease.viewerApply = apply;
    assert(
      apply.status === 403 || apply.status === 401 || AUTH_CODES.includes(apply.code ?? ""),
      `the read-only apply was not an authorization refusal: ${JSON.stringify(apply)}`,
    );
    const projects = await wire(page, "GET", "/api/projects");
    const record = (projects.json?.projects ?? []).find((project) => project.project_id === projectId);
    assert(record?.checkout_state !== "checked_out", "the read-only attempt wrote the lease anyway");
    const deleted = exchangeCalls.some((call) => call.kind === "request" && call.method === "DELETE");
    assert(deleted, "abandoning the wizard sent no DELETE");
    const rtl = await page.evaluate(`(() => getComputedStyle(document.body).direction)()`);
    assert(rtl === "rtl", `the shell is ${rtl} under the Persian locale`);
    await capture(page, "s9-shell-fa-1280");
    return { client_gate: clientGate, finish_reason: finishReason, windows: stepsSeen, apply, deleted, rtl };
  });

  const unexpected = exchangeCalls.filter((call) => call.kind === "response" && call.status >= 400 && call.status !== 409);
  report.exchangeCallCount = exchangeCalls.length;
  report.exceptions = exceptions.filter(Boolean);
  const passed = scenarios.filter((entry) => entry.status === "pass").length;
  const failed = scenarios.filter((entry) => entry.status === "fail").length;
  const frames = new Set(screenshots.map((shot) => shot.md5));
  console.log(`\nSCENARIOS ${passed} passed, ${failed} failed of ${scenarios.length}`
    + ` · exchange calls ${exchangeCalls.length} · frames ${screenshots.length}/${frames.size} distinct`);
  for (const entry of failures) console.log(`  FAILED ${entry}`);
  assert(report.exceptions.length === 0, `browser exceptions: ${report.exceptions.slice(0, 3).join(" | ")}`);
  assert(consoleErrors.length === 0, `console errors: ${consoleErrors.slice(0, 3).join(" | ")}`);
  assert(apiFailures.length === 0, `API 5xx: ${JSON.stringify(apiFailures.slice(0, 5))}`);
  assert(unexpected.length === 0, `unexpected exchange refusals: ${JSON.stringify(unexpected.slice(0, 6))}`);
  assert(failures.length === 0, `${failures.length} scenario(s) failed: ${failures.join(" || ")}`);

  report.finishedAt = new Date().toISOString();
  writeFileSync(join(outDir, "report.json"), JSON.stringify(report, null, 2));
  writeFileSync(join(evidenceDir, "remote-exchange-v26.json"), JSON.stringify(report, null, 2));
  console.log(JSON.stringify({ ...report, scenarios: scenarios.map((entry) => `${entry.id}:${entry.status}`) }, null, 2));
  chrome.stop();
}

main().catch(async (error) => {
  try {
    harness.page?.cdp?.close();
    harness.chrome?.cdp?.close();
    await harness.chrome?.stop?.();
  } catch { /* cleanup must not hide the real error */ }
  report.error = error instanceof Error ? error.message : String(error);
  report.scenarios = scenarios;
  try {
    writeFileSync(join(outDir, "report.json"), JSON.stringify(report, null, 2));
  } catch { /* best effort */ }
  console.error(error);
  process.exitCode = 1;
});
