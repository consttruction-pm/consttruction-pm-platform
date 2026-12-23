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
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

// HS-013: no localhost default. The witness workflow exports no CUBI_PREVIEW_URL, so this file resolved port 4377,
// launched Chrome against it, polled /preview/health into nothing and died before S1 - the shape
// tests/test_witness_ci_boot_contract.py is written around, and the reason its register row could not be scored
// from CI. With an empty target ensurePreview boots a managed preview on a free port against its own temp sqlite,
// which is what the harness always said it wanted in its own Usage block. A developer who exports
// CUBI_PREVIEW_URL still attaches to their own server, and then nothing here is booted or stopped.
let baseUrl = process.env.CUBI_PREVIEW_URL || "";
let witness = null;
const projectId = process.env.CUBI_PREVIEW_PROJECT || "preview-rps-01";
const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "2026-12-11";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const outDir = join(artifactsDir, "remote-exchange-v26");
const evidenceDir = join(artifactsDir, "..", "..", "..", "..", "docs", "workspace", "evidence", `util-002c-remote-exchange-${evidenceDate}`);
// `outDir` is the directory the CI verdict step reads. `evidenceDir` is the committed copy that the run its name
// dates produced, and a CI walk runs inside a checkout where that file is tracked - writing it there would
// overwrite dated evidence with today's numbers, so it is gated rather than deleted.
const writesCommittedEvidence = process.env.CI !== "true" && process.env.CI !== "1";
mkdirSync(outDir, { recursive: true });
if (writesCommittedEvidence) mkdirSync(evidenceDir, { recursive: true });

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
// Refusals a scenario asks for on purpose (a read-only account's 403s). The run-wide check below
// still fails on any other 4xx, so this list cannot hide an accident: it is only written by the
// scenario that made the request.
const expectedRefusals = [];

// A row this run owns and can re-create: a fixed activity id would collide with an earlier witness
// on the same preview database, and a collision reads as a refusal on the wire.
const runNonce = `${process.env.CUBI_EVIDENCE_DATE ?? "run"}-${Date.now().toString(36).slice(-5)}`;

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
  // The fixed fields are written last: a scenario that returns a wire answer — which is what most
  // of them do — carries its own `status`, and letting it overwrite the scenario's result made a
  // refused write look like a passing row in the report.
  scenarios.push({ ...details, id, name, status, at: new Date().toISOString() });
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

/** Let the renderer actually paint before a frame is asked for. */
async function paintFrame(page) {
  await page.evaluate(
    `new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(() => resolve(true))))`,
    { awaitPromise: true },
  );
  await sleep(120);
}

/**
 * The picture half of the artifact, captured from the renderer's bitmap.
 *
 * The shared harness captures with `fromSurface: true` and nothing else; measured on this host,
 * that returned one md5 for three backgrounds painted 500 ms apart, and `fromSurface: false`
 * returned a 6,259-byte blank page. Asking for the frame beyond the viewport is what makes the
 * compositor paint a fresh frame here (3 distinct images for 3 distinct states), and waiting for
 * two animation frames is what makes that state the one on screen. The pipeline's own liveness is
 * proved once, by captureCanary, rather than assumed.
 */
async function capture(page, name) {
  await paintFrame(page);
  const result = await page.cdp.send("Page.captureScreenshot", {
    format: "png",
    fromSurface: true,
    captureBeyondViewport: true,
  });
  const bytes = Buffer.from(result.data, "base64");
  writeFileSync(join(outDir, `${name}.png`), bytes);
  if (writesCommittedEvidence) {
    try {
      writeFileSync(join(evidenceDir, `${name}.png`), bytes);
    } catch { /* the browser copy is still the artifact */ }
  }
  const md5 = createHash("md5").update(bytes).digest("hex");
  if (screenshots.some((shot) => shot.md5 === md5)) {
    console.log(`  WARNING ${name}.png is byte-identical to an earlier frame (${md5})`);
  }
  screenshots.push({ name: `${name}.png`, md5, bytes: bytes.length });
  log(`  captured remote-exchange-v26/${name}.png md5=${md5}`);
  return md5;
}

/**
 * Prove the capture can see a change before any frame it produces counts as evidence.
 *
 * Asserting that unrelated frames differ is not this test: S1, S2 and S3 all look at the same
 * wizard window, so their bytes *should* match. What has to be demonstrated is that the pipeline is
 * alive — one painted change, two frames, different md5s — and that the frames which must show
 * different states do. captureCanary is the first half; the run's closing block is the second.
 */
async function captureCanary(page) {
  const before = await capture(page, "c0-capture-canary-before");
  // An opaque overlay, not a background color: the preview login page paints its own body
  // background, so setting one on the root changes no pixel and would blame the pipeline for a
  // change it was never asked to draw.
  await page.evaluate(`(() => {
    const band = document.createElement("div");
    band.id = "rx-capture-canary";
    band.style.cssText = "position:fixed;left:0;top:0;width:420px;height:320px;background:#d400aa;z-index:2147483647";
    document.body.appendChild(band);
    return true;
  })()`);
  const after = await capture(page, "c0-capture-canary-after");
  await page.evaluate(`(() => { document.getElementById("rx-capture-canary")?.remove(); return true; })()`);
  assert(before !== after, `this host returned the same frame (${after}) across an opaque overlay, so no screenshot here can be evidence`);
  return { before, after };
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
      // p.3 step 7 lives on a select, not a radio: the codes the deployed dictionary really offered,
      // the code the draft holds, and the note the window shows when the dictionary has none.
      currency: {
        select: root?.querySelector("select[data-rx-currency]") !== null,
        codes: [...(root?.querySelectorAll("select[data-rx-currency] option") ?? [])]
          .map((option) => option.value)
          .filter(Boolean),
        value: root?.querySelector("select[data-rx-currency]")?.value ?? null,
        emptyNote: root?.querySelector(".cp-rx-empty")?.textContent?.trim() ?? "",
        connected: root?.querySelector("[data-rx-eppm]")?.checked ?? null,
      },
      hasDocument: root?.querySelector("[data-rx-document]") !== null,
      // The bytes the client is holding, not just the field: a pasted document that silently fell out
      // of state would still show a textarea and pass a present/absent check.
      documentLength: (root?.querySelector("[data-rx-document]")?.value ?? "").length,
      result: {
        title: resultHeading?.textContent?.trim() ?? "",
        warning: root?.querySelector(".cp-rx-warning")?.textContent?.trim() ?? "",
        // The panel's own content, not the section's text: the stepper spells every window title, so
        // a whole-root match can "find" a summary line the panel never printed.
        body: root?.querySelector("[data-rx-body]")?.textContent ?? "",
        chrome: root?.textContent ?? "",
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

/** Picks an option on a `<select>` the way a person does: set the value, then let change fire. */
async function setSelect(page, selector, value) {
  const done = await page.evaluate(`(() => {
    const node = document.querySelector(${JSON.stringify(`${DIALOG} ${ROOT} ${selector}`)});
    if (!node || node.disabled) return false;
    node.value = ${JSON.stringify(String(value))};
    if (node.value !== ${JSON.stringify(String(value))}) return false;
    node.dispatchEvent(new Event("change", { bubbles: true }));
    return true;
  })()`);
  assert(done, `no selectable option ${value} for ${selector}`);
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

/** Walk Next until the register stops moving; returns the window the wizard ended on.
 *
 * `onWindow` runs on the window the wizard is standing on, before its Next is clicked, and may return
 * a fresher wizard state. That is how a browser run answers a collecting window the way a person does
 * — paste the document on p.3's source window, click the Import Action radio — instead of stuffing the
 * answer into the opening body, which is exactly what let the server's early rule stay hidden.
 */
async function walkToEnd(page, { onWindow = null, hops = null } = {}) {
  let w = await wizard(page);
  for (let hop = 0; hop < 14; hop += 1) {
    const active = w?.steps?.find((step) => step.active)?.id ?? "unknown";
    if (hops) hops.push(`${active} next=${w?.buttons?.next.disabled ? "off" : "on"} error=${w?.error ?? "-"}`);
    if (!w || w.error || !w.buttons.next.present || w.buttons.next.disabled) break;
    if (onWindow) {
      const answered = await onWindow(w, active);
      if (answered) w = answered;
    }
    w = await clickAction(page, "next");
  }
  return w;
}

/** Walk one direction until the wizard stands on ``window``, hop by honest hop.
 *
 * The register is the unit under test, so landing somewhere is not enough: every hop has to be a hop
 * the server allowed, and an answer has to be given by the control on the window that asks for it.
 * This is the shape `walkToEnd` cannot take, because S7 has to stop on a middle window, be refused
 * there, answer, then walk back to paste a document — the walk a person actually makes.
 */
async function walkToWindow(page, window, { direction = "next", hops = null, max = 10 } = {}) {
  for (let hop = 0; hop < max; hop += 1) {
    const w = await wizard(page);
    assert(w, "the wizard unmounted mid-walk");
    const active = w.steps.find((step) => step.active)?.id ?? "unknown";
    if (active === window) return w;
    assert(!w.error, `cannot walk ${direction} to ${window}: ${active} already answers ${w.error}`);
    const control = direction === "next" ? w.buttons.next : w.buttons.prev;
    assert(
      control.present && !control.disabled,
      `cannot walk ${direction} to ${window}: ${direction} is off on ${active} (${control.title})`,
    );
    const moved = await clickAction(page, direction);
    const landed = moved?.steps?.find((step) => step.active)?.id ?? "unknown";
    assert(landed !== active, `${active} ignored ${direction} and stayed itself`);
    hops?.push(`${direction} ${active}->${landed}${moved?.error ? ` error=${moved.error}` : ""}`);
  }
  throw new Error(`walking ${direction} never reached ${window}`);
}

/** Cancel closes a `<dialog>`, and HTML queues its `close` event as a task, so the unmount is polled. */async function waitForDialogGone(page, timeoutMs = 6000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const mounted = await page.evaluate(`Boolean(document.querySelector(${JSON.stringify(DIALOG)}))`);
    if (!mounted) return true;
    await sleep(200);
  }
  return false;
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
  // The boot comes first: the health poll below is the first request in this file that needs a runtime, and in CI
  // there was none. report.url is filled at module scope, before any address is known, so it is refreshed here.
  witness = await ensurePreview(baseUrl, log);
  baseUrl = witness.baseUrl;
  report.url = baseUrl;
  report.previewBooted = witness.runtime ? "managed" : "attached";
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

  // The pictures are only evidence if this host can paint a change into a frame at all, so the
  // capture pipeline is tested before any screenshot it produces is trusted.
  await page.navigate(`${baseUrl}/preview/login`, null, "login page");
  report.captureCanary = await captureCanary(page);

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
    const controls = {};
    for (let hop = 0; hop < 14; hop += 1) {
      const active = w.steps.find((step) => step.active)?.id;
      controls[active] = {
        projects: w.projects.length,
        targets: w.targets.map((target) => `${target.id}${target.checked ? "=" : ""}`),
        actions: w.actions.map((action) => `${action.id}${action.checked ? "=" : ""}`),
        document: w.hasDocument,
      };
      // p.2's window is a choice, and the wizard preselects the one the menu item named:
      // "Select Check out to XML." A window that offers no radio cannot be walked as documented.
      if (active === "target") {
        assert(w.targets.length > 0, "the target window offers no destination to select");
        assert(w.targets.some((target) => target.checked), "the target window preselects nothing");
      }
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
    return {
      walk,
      windows: forward.steps.map((step) => `${step.id}${step.done ? "*" : ""}`),
      controls_per_window: controls,
    };
  });

  // -------------------------------------------------- S5 Finish: the export and the lease
  let exportedXml = "";
  await scenario("S5", "Finish takes the lease through the lifecycle authority: refused without it, real with it", async () => {
    const before = await wizard(page);
    assert(before.steps.some((step) => step.active && step.id === "finish"), "Finish was clicked off a window that is not the last");
    assert(!before.buttons.finish.disabled, "the last window offers no Finish");
    const refused = await clickAction(page, "finish");
    // The refusal is provoked on purpose and is the point of the half, so the run-wide leak check
    // must not read it as one.
    expectedRefusals.push({ status: 403, url: "/apply" });
    assert(
      refused.error === "REMOTE_EXCHANGE_INTERCHANGE_DENIED",
      `Finish did not report the lease authority's refusal to a planner: ${JSON.stringify(refused.error)}`,
    );
    const untouched = await wire(page, "GET", "/api/projects");
    const stillIn = (untouched.json?.projects ?? []).find((project) => project.project_id === projectId);
    assert(stillIn?.checkout_state !== "checked_out", "the refused Finish wrote the lease anyway");
    report.lease.plannerFinish = { code: refused.error, checkout_state: stillIn?.checkout_state ?? null };
    await capture(page, "s5-planner-refused-en");

    // Finish's lease is not this unit's rule to invent. project_remote_exchange_routes.py:645 hands
    // the lease to ProjectLifecycleAPI.set_project_checkout, and that authority asks
    // Permission.PROJECT_ADMIN (project_lifecycle.py:1389-1394) — the same call the deployed
    // /checkout route makes (project_lifecycle_routes.py:9926), so the wizard inherits the rule the
    // rest of the product already has rather than adding a second one. The planner persona is
    // {"planner"} (preview/storage.py:66-73); the administrator is {"project_admin"}
    // (preview/storage.py:81-87), which is the identity the lease is written under.
    await loginAs(page, "admin");
    await openWizard(page, "file.check-out");
    const walked = await walkToEnd(page);
    const last = walked.steps.length - 1;
    assert(walked.steps[last].active, `the administrator's walk stopped on window ${last} of ${walked.steps.length}`);
    assert(!walked.buttons.finish.disabled, `Finish stayed disabled for the account that holds the grant: ${walked.buttons.finish.title}`);
    const applied = await clickAction(page, "finish");
    assert(!applied.error, `the server refused Finish: ${applied.error}`);
    assert(applied.result.title.length > 0, "Finish did not render its result window");
    assert(/checked out/i.test(applied.result.title), `the result says "${applied.result.title}"`);
    assert(
      /will not be able to modify them/i.test(applied.result.warning),
      `the consequence line is missing: "${applied.result.warning}"`,
    );
    // p.3's three status fields, in the server's own words, on the result the answer carries.
    for (const needle of ["Checked Out", "preview-admin"]) {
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
    assert(record?.checked_out_by === "preview-admin", `the holder is ${record?.checked_out_by}`);
    await capture(page, "s5-checked-out-en");
    return {
      planner_finish: report.lease.plannerFinish,
      admin_windows: walked.steps.map((step) => `${step.id}${step.active ? "*" : ""}`),
      download: applied.result.downloadName,
      bytes: decoded.length,
      head: decoded.slice(0, 60),
      status: applied.result.title,
      lease: report.lease.afterCheckOut,
    };
  });

  // --------------------------------------- S6 the other member cannot modify it while locked
  let activityBody = null;
  await scenario("S6", "another member's activity write is refused while the lease stands", async () => {
    // The lease above belongs to preview-admin, so "another member" is the planner: it holds
    // PROJECT_WRITE (which is why the wizard let it walk at all) and not the lease.
    await loginAs(page, "planner");
    // The write has to be a write this project would otherwise accept: preview-rps-01 has a
    // canonical WBS, and a project with WBS rows refuses an unassigned activity with 400
    // WBS_REQUIRED (activity_master_repository.py:415) long before the lease would matter. Hanging
    // the activity off a real branch is what makes the 409 below about the lease and nothing else.
    const wbs = await wire(page, "GET", `/api/projects/${projectId}/p6/wbs`);
    const node = (wbs.json?.wbs_nodes ?? [])[0] ?? null;
    const branch = node?.wbs?.wbs_id ?? null;
    assert(branch, `the project offers no WBS branch to attach an activity to: ${JSON.stringify(wbs.json)?.slice(0, 160)}`);
    activityBody = {
      // A fixed id would collide with the row S8 leaves behind on the second run of the week, and a
      // collision looks exactly like a refused write from the wire.
      activity_id: `RX-WITNESS-${runNonce}`,
      name: "UTIL-002c witness activity",
      wbs_id: branch,
      duration_value: "2",
      duration_unit: "working-day",
    };
    const attempt = await wire(page, "POST", ACTIVITY_WRITE, activityBody);
    report.lease.writeWhileCheckedOut = { status: attempt.status, code: attempt.code, wbs_id: branch };
    assert(attempt.status === 409, `the write returned ${attempt.status}, not 409`);
    assert(attempt.code === "PROJECT_CHECKED_OUT_BY_OTHER", `the refusal code is ${attempt.code}`);
    // The same wizard, reached by the member who did not write the lease. Either answer is a real
    // surface of this unit — a window that lists the project, or a draft this member may not open —
    // so the scenario records which one it got instead of assuming, and fails on neither.
    let otherMemberWindow = null;
    // Every exchange refusal this half provokes belongs to the scenario that asked for it, and only to
    // the codes the assertions below accept. The run-wide leak check therefore has nothing to forgive.
    const plannerCallsFrom = exchangeCalls.length;
    try {
      const w = await openWizard(page, "file.check-in");
      const row = w?.projects?.find((project) => project.id === projectId) ?? null;
      otherMemberWindow = row
        ? { mounted: true, listed: true, blocked: Boolean(row.blocked), reason: row.reason ?? "" }
        : { mounted: true, listed: false, projects: (w?.projects ?? []).map((project) => `${project.id}:${project.blocked ? project.reason : "open"}`).slice(0, 6) };
      report.lease.otherMemberSeesCheckedOut = (w?.projects ?? [])
        .filter((project) => project.reason)
        .map((project) => `${project.id}: ${project.reason}`);
      await capture(page, "s6-check-in-as-planner");
      await clickAction(page, "cancel");
      assert(await waitForDialogGone(page), "Cancel abandoned the draft but left the modal mounted");
    } catch (error) {
      const refusal = exchangeCalls.filter((call) => call.kind === "response" && call.status >= 400).pop();
      otherMemberWindow = { mounted: false, refusal: refusal ? `${refusal.status} ${refusal.url}` : String(error.message).slice(0, 120) };
      assert(
        error instanceof Error && /409|403/.test(String(error.message)),
        `the other member's check-in window failed for a reason the wire does not explain: ${String(error.message).slice(0, 160)}`,
      );
      await capture(page, "s6-check-in-as-planner");
    }
    const provoked = exchangeCalls
      .slice(plannerCallsFrom)
      .filter((call) => call.kind === "response" && call.status >= 400);
    for (const call of provoked) {
      assert(
        call.status === 403 || call.status === 409,
        `the other member's check-in drew ${call.status} on ${call.url}, a refusal this scenario does not claim`,
      );
      expectedRefusals.push({ status: call.status, url: call.url });
    }
    report.lease.plannerExchangeRefusals = provoked.map((call) => `${call.status} ${call.url}`);
    return {
      status: attempt.status,
      code: attempt.code,
      window: otherMemberWindow,
      other_notes: report.lease.otherMemberSeesCheckedOut,
      provoked,
    };
  });

  // --------------------------------------- S7 the holder checks in and the write is admitted
  await scenario("S7", "the holder checks the same document in, the lease releases, and the write is admitted", async () => {
    // Only the holder may release it: project_lifecycle.py:1404 answers PROJECT_CHECKOUT_CONFLICT
    // for anybody else, which is the other half of p.1's "until it has been checked in".
    await loginAs(page, "admin");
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
    // p.3 answers its own windows: the document is chosen at step 3, the Import Action is set at step 4,
    // and Finish owes the payload at the last one. So the walk stops on each, takes the refusal the
    // deployed dialog is supposed to give, answers it there, and only then moves on. Stuffing the
    // answers into the opening body is what kept this rule invisible to the suites.
    const hops = [];
    w = await walkToWindow(page, "source-file", { hops });
    assert(w.hasDocument, "the source window offers no document field, so p.3 step 3 has no surface");
    await capture(page, "s7-source-file-en");
    // The payload is owed at Finish, not at the window that names the file, so this hop is legal by
    // design; the disabled Finish below is what proves the rule instead of an early refusal.
    w = await walkToWindow(page, "import-action", { hops });
    const offered = w.actions.map((action) => action.id);
    assert(offered.length > 0, `the Import Action window offers nothing to pick: ${JSON.stringify(w.actions)}`);
    assert(offered.includes("update-existing"), `the catalogue offers ${offered.join(",")}`);
    const pick = "update-existing";
    const refused = await clickAction(page, "next");
    expectedRefusals.push({ status: 400, url: "/advance" });
    assert(
      refused.error === "REMOTE_EXCHANGE_IMPORT_ACTION_REQUIRED",
      `Next off an unanswered Import Action returned ${refused.error ?? "no error"} instead of refusing`,
    );
    assert(
      refused.steps.find((step) => step.active)?.id === "import-action",
      "the refusal moved the walk off the window that asks for the answer",
    );
    await capture(page, "s7-import-action-refused-en");
    w = await setControl(page, `[data-rx-action="${pick}"]`, true);
    assert(w.actions.find((action) => action.id === pick)?.checked, "the Import Action selection did not stick");
    assert(!w.error, `answering the window left its refusal on screen: ${w.error}`);
    // p.3 step 7 is a branch of the register, not a window that stands on the road: with no connection
    // declared the Currency Type window is absent, and declaring it on the window that carries the
    // checkbox inserts it between Update Project Options and Finish. Both shapes are walked, in order.
    w = await walkToWindow(page, "update-project-options", { hops });
    const unconnected = w.steps.map((step) => step.id);
    assert(
      !unconnected.includes("currency-type"),
      `the register offered Currency Type with no connection: ${unconnected.join(",")}`,
    );
    assert(w.currency.connected === false, "the connection checkbox arrived already checked");
    await capture(page, "s7-update-options-no-connection-en");
    w = await setControl(page, "[data-rx-eppm]", true);
    const declared = w.steps.map((step) => `${step.id}${step.active ? "*" : ""}`);
    assert(w.currency.connected === true, "the connection declaration did not stick");
    assert(
      declared.includes("currency-type"),
      `declaring the connection never inserted the Currency Type window: ${declared.join(",")}`,
    );
    assert(
      declared.indexOf("currency-type") === declared.indexOf("finish") - 1,
      `Currency Type does not sit immediately before Finish: ${declared.join(",")}`,
    );
    w = await walkToWindow(page, "currency-type", { hops });
    const codes = w.currency.codes;
    const currency = {
      branch: codes.length ? "offered" : "empty",
      offered_codes: codes,
      select_on_window: w.currency.select,
      register_before_declaration: unconnected,
      register_after_declaration: declared,
    };
    // Published before any later assertion, because a run that fails on the collecting path still has
    // to say which path it was on; the object is mutated in place, so this stays the live record.
    report.currency = currency;
    await capture(page, "s7-currency-type-en");
    if (codes.length) {
      // The hop off an unanswered window is the server's own refusal, and it stays on the window that
      // asks — the deployed half of the rule the route test pins at unit level.
      const unpaid = await clickAction(page, "next");
      expectedRefusals.push({ status: 400, url: "/advance" });
      assert(
        unpaid.error === "REMOTE_EXCHANGE_CURRENCY_TYPE_REQUIRED",
        `Next off an unanswered Currency Type returned ${unpaid.error ?? "no error"} instead of refusing`,
      );
      assert(
        unpaid.steps.find((step) => step.active)?.id === "currency-type",
        "the refusal moved the walk off the window that asks for the answer",
      );
      await capture(page, "s7-currency-refused-en");
      // The second code where the dictionary has two: a selection that silently fell back to the leading
      // option would still report a value.
      const chosenCode = codes.length > 1 ? codes[1] : codes[0];
      w = await setSelect(page, "select[data-rx-currency]", chosenCode);
      assert(w.currency.value === chosenCode, `the select kept "${w.currency.value}" instead of ${chosenCode}`);
      assert(!w.error, `answering the window left its refusal on screen: ${w.error}`);
      // Prev and Next across the inserted window prove the register runs both ways with it and that the
      // answer survives the round trip rather than being re-defaulted by the hop.
      w = await walkToWindow(page, "update-project-options", { direction: "prev", hops });
      w = await walkToWindow(page, "currency-type", { hops });
      assert(w.currency.value === chosenCode, `the round trip lost the selection: "${w.currency.value}"`);
      currency.chosen = chosenCode;
    } else {
      // Nothing to select: the window says so, and the walk is not gated on an answer the deployed
      // dictionary never offered. Recorded as the empty branch so this run cannot be read as the
      // collecting path.
      assert(/no currency/i.test(w.currency.emptyNote), `an empty dictionary is stated as "${w.currency.emptyNote}"`);
      currency.empty_note = w.currency.emptyNote;
    }
    w = await walkToWindow(page, "finish", { hops });
    const windows = w.steps.map((step) => `${step.id}${step.active ? "*" : ""}`);
    assert(
      windows.includes("currency-type"),
      `Finish was reached without the window the connection granted: ${windows.join(",")}`,
    );
    assert(w.buttons.finish.disabled, "Finish was enabled with no document in hand");
    assert(/document/i.test(w.buttons.finish.title), `the disabled Finish states no reason: "${w.buttons.finish.title}"`);
    await capture(page, "s7-finish-needs-document-en");
    // Prev is the only way back to the window that owns the file, so the walk also proves the register
    // runs both ways before anything is pasted.
    w = await walkToWindow(page, "source-file", { direction: "prev", hops });
    w = await setDocument(page, exportedXml);
    assert(
      w.documentLength === exportedXml.length,
      `the document field kept ${w.documentLength} of the ${exportedXml.length} characters pasted`,
    );
    assert(w.buttons.finish.disabled, "Finish answered off its own window");
    assert(/last window/i.test(w.buttons.finish.title), `the off-window Finish states no reason: "${w.buttons.finish.title}"`);
    w = await walkToWindow(page, "finish", { hops });
    assert(!w.buttons.finish.disabled, `Finish is still disabled with a document and an action: ${w.buttons.finish.title}`);
    // The wire behind the panel. Both halves are asserted because each would pass alone on a defect: a
    // panel that echoes the draft the browser holds, and a route that stored nothing.
    const s7sid = exchangeCalls
      .filter((call) => call.kind === "request" && /\/sessions\/[^/]+\/advance/.test(call.url))
      .pop()?.url?.split("/sessions/")[1]?.split("/")[0] ?? null;
    assert(s7sid, "the check-in walk never posted an advance, so no session id reached the call log");
    const served = await wire(page, "GET", `/api/projects/${projectId}${ROUTE_MARK}/sessions/${s7sid}`);
    currency.session_status = served.status;
    currency.served_currency_types = (served.json?.currency_types ?? []).slice(0, 8);
    currency.served_currency_type = served.json?.currency_type ?? null;
    if (currency.chosen) {
      assert(
        served.json?.currency_type === currency.chosen,
        `the deployed route holds ${JSON.stringify(served.json?.currency_type)}, not ${currency.chosen}`,
      );
      assert(
        (served.json?.currency_types ?? []).includes(currency.chosen),
        "the select offered a code the route's own dictionary does not carry",
      );
      // "Currency" alone is not evidence: the stepper and the finish chips both name the Currency Type
      // window. The summary sentence is what only the panel's own answer prints.
      currency.finish_panel_excerpt = w.result.body.replace(/\s+/g, " ").trim().slice(0, 240);
      assert(
        /Finish will|دکمهٔ Finish/.test(w.result.body),
        `Finish's own panel prints no summary sentence: "${currency.finish_panel_excerpt}"`,
      );
      assert(
        w.result.body.includes(currency.chosen),
        `Finish does not print the selected code ${currency.chosen}: "${currency.finish_panel_excerpt}"`,
      );
    } else {
      assert(served.json?.currency_type === null, `the empty dictionary answered ${JSON.stringify(served.json?.currency_type)}`);
      assert((served.json?.currency_types ?? []).length === 0, "the window said empty while the route served a list");
    }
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
    return {
      title: applied.result.title,
      rows: (applied.result.body.match(/\d+ rows imported/) ?? [null])[0],
      lease: report.lease.afterCheckIn,
      document: exportedXml.length,
      windows,
      hops,
      import_action: pick,
      currency,
      refused_unanswered_hop: "REMOTE_EXCHANGE_IMPORT_ACTION_REQUIRED",
      refused_unanswered_currency_hop: currency.chosen ? "REMOTE_EXCHANGE_CURRENCY_TYPE_REQUIRED" : null,
    };
  });

  // ------------------------------- S8 the refusal was the lease, not the payload
  await scenario("S8", "with the lease gone the same member's write is no longer refused", async () => {
    await loginAs(page, "planner");
    assert(activityBody, "S6 never built a write this project accepts, so there is nothing to re-try");
    const attempt = await wire(page, "POST", ACTIVITY_WRITE, activityBody);
    report.lease.writeAfterCheckIn = { status: attempt.status, code: attempt.code };
    // The same bytes, the same member, the same project: only the lease changed. A 400 here would
    // mean the pair proved nothing about the lease, so this asserts acceptance, not merely
    // "not a conflict".
    assert(
      attempt.status === 200 || attempt.status === 201,
      `the write was still refused after Check In: ${attempt.status} ${attempt.code ?? ""}`,
    );
    return { status: attempt.status, code: attempt.code, body: attempt.json === null ? null : Object.keys(attempt.json).slice(0, 6) };
  });

  // ------------------------------------------- S9 a read-only account is refused everywhere
  await scenario("S9", "a read-only account is refused the wizard, the write and the lease", async () => {
    await loginAs(page, "viewer");
    // From here every exchange call belongs to the read-only account, which is the only claim about
    // "a draft this viewer left mounted" that the log can actually support.
    const viewerCallsFrom = exchangeCalls.length;
    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 720, deviceScaleFactor: 1, mobile: false });
    await pinWorkspaceLanguage(page, "fa");
    await sleep(700);
    const rows = await menuRows(page, "workspace");
    const row = rows?.find((entry) => entry.id === "file.check-out");
    assert(row, "the exchange row is absent for a viewer, not merely disabled");
    await closeMenu(page);
    const gates = [];
    if (row.disabled) gates.push("menu-row-disabled");
    let stepsSeen = [];
    let windowRefusal = null;
    let sid = null;
    let mounted = false;
    if (!row.disabled) {
      let w = null;
      try {
        w = await openWizard(page, "file.check-out");
        mounted = w !== null;
      } catch (error) {
        gates.push(`wizard-not-mounted: ${String(error.message).slice(0, 80)}`);
      }
      if (w) {
        stepsSeen = w.steps.map((step) => step.id);
        windowRefusal = w.error;
        if (windowRefusal) {
          gates.push(`window-refusal:${windowRefusal}`);
        } else {
          const target = w.projects.find((project) => project.id === projectId);
          assert(target, "the check-out window lists no row for the project the viewer has open");
          if (target.disabled) {
            assert(target.reason.length > 0, "the viewer's project row is greyed without a stated reason");
            gates.push(`project-row-disabled:${target.reason}`);
          } else {
            w = await setControl(page, `[data-rx-project="${projectId}"]`, true);
            w = await walkToEnd(page);
            assert(w.buttons.finish.disabled, "a read-only account was offered Finish");
            assert(w.buttons.finish.title.length > 0, "the disabled Finish states no reason");
            gates.push(`finish-disabled:${w.buttons.finish.title}`);
          }
        }
        const drafted = exchangeCalls
          .slice(viewerCallsFrom)
          .filter((call) => call.kind === "request" && call.method === "POST" && call.url.includes("/sessions/"));
        sid = drafted.map((call) => call.url.split("/sessions/")[1]?.split("/")[0]).filter(Boolean).pop() ?? null;
        await capture(page, "s9-check-out-fa-1280");
        await clickAction(page, w.buttons.cancel.present ? "cancel" : "close");
      }
    }
    // The wire behind the window: the account may not open a draft, and a draft id it cannot have
    // is not a way in either. Both refusals are provoked here on purpose, so they are recorded as
    // expected before the run-wide "no unexpected refusals" check reads the same log.
    const opened = await wire(page, "POST", `/api/projects/${projectId}${ROUTE_MARK}/sessions`, {
      procedure: "check-out-xml", project_ids: [projectId], target: "xml",
    });
    expectedRefusals.push({ status: opened.status, url: `${ROUTE_MARK}/sessions` });
    const apply = sid === null
      ? { status: opened.status, code: opened.code ?? "NO_SESSION_CREATED" }
      : await wire(page, "POST", `/api/projects/${projectId}${ROUTE_MARK}/sessions/${sid}/apply`, { values: [] });
    if (sid !== null) expectedRefusals.push({ status: apply.status, url: `${ROUTE_MARK}/sessions/${sid}/apply` });
    report.lease.viewer_open = { status: opened.status, code: opened.code ?? null, draft_observed: sid !== null };
    report.lease.viewerApply = apply;
    for (const answer of [opened, apply]) {
      assert(
        answer.status === 403 || answer.status === 401 || AUTH_CODES.includes(answer.code ?? ""),
        `the read-only wire answer was not an authorization refusal: ${JSON.stringify(answer)}`,
      );
    }
    const projects = await wire(page, "GET", "/api/projects");
    const record = (projects.json?.projects ?? []).find((project) => project.project_id === projectId);
    assert(record?.checkout_state !== "checked_out", "the read-only attempt wrote the lease anyway");
    const deleted = exchangeCalls
      .slice(viewerCallsFrom)
      .some((call) => call.kind === "request" && call.method === "DELETE");
    assert(sid === null || deleted, "a draft was left mounted: abandoning the wizard sent no DELETE");
    const rtl = await page.evaluate(`(() => getComputedStyle(document.body).direction)()`);
    assert(rtl === "rtl", `the shell is ${rtl} under the Persian locale`);
    await capture(page, "s9-shell-fa-1280");
    // Every refusal the read-only account provokes in this scenario is the point of the scenario, so
    // the run-wide leak check has to be able to tell it apart from an accidental one.
    for (const call of exchangeCalls.slice(viewerCallsFrom)) {
      if (call.kind === "response" && call.status >= 400) expectedRefusals.push({ status: call.status, url: call.url });
    }
    return {
      gates,
      mounted,
      windows: stepsSeen,
      window_refusal: windowRefusal,
      open: report.lease.viewer_open,
      apply,
      deleted,
      rtl,
    };
  });

  const unexpected = exchangeCalls.filter((call) => {
    if (call.kind !== "response" || call.status < 400) return false;
    // Each provoking scenario (S5's planner Finish, S6's other member, S9's read-only account) lists
    // the answer it asked for. Nothing is forgiven by status code alone.
    return !expectedRefusals.some((entry) => entry.status === call.status && call.url.includes(entry.url));
  });
  report.exchangeCallCount = exchangeCalls.length;
  report.expectedRefusals = expectedRefusals;
  report.exceptions = exceptions.filter(Boolean);
  // Written before the closing asserts, so a run that fails on one of them still reports the counts
  // that describe it instead of leaving the reader with a truncated file.
  const responses = exchangeCalls.filter((call) => call.kind === "response");
  report.exchangeCalls = {
    total: exchangeCalls.length,
    requests: exchangeCalls.filter((call) => call.kind === "request").length,
    responses: responses.length,
    byStatus: responses.reduce((tally, call) => ({ ...tally, [call.status]: (tally[call.status] ?? 0) + 1 }), {}),
    byEndpoint: responses.reduce((tally, call) => {
      const endpoint = call.url.replace(/^\/api\/projects\/[^/]+\/p6\/remote-exchange/, "").replace(/\/[0-9a-f-]{8,}\//g, "/<id>/");
      return { ...tally, [endpoint]: (tally[endpoint] ?? 0) + 1 };
    }, {}),
  };
  const passed = scenarios.filter((entry) => entry.status === "pass").length;
  const failed = scenarios.filter((entry) => entry.status === "fail").length;
  const frames = new Set(screenshots.map((shot) => shot.md5));
  report.frames = { total: screenshots.length, distinct: frames.size };
  console.log(`\nSCENARIOS ${passed} passed, ${failed} failed of ${scenarios.length}`
    + ` · exchange calls ${exchangeCalls.length} · frames ${screenshots.length}/${frames.size} distinct`);
  for (const entry of failures) console.log(`  FAILED ${entry}`);
  assert(report.exceptions.length === 0, `browser exceptions: ${report.exceptions.slice(0, 3).join(" | ")}`);
  assert(consoleErrors.length === 0, `console errors: ${consoleErrors.slice(0, 3).join(" | ")}`);
  assert(apiFailures.length === 0, `API 5xx: ${JSON.stringify(apiFailures.slice(0, 5))}`);
  assert(unexpected.length === 0, `unexpected exchange refusals: ${JSON.stringify(unexpected.slice(0, 6))}`);
  // S1, S2 and S3 all look at the same wizard window, so demanding a unique md5 per frame would
  // punish the harness for the page being steady. What is asserted instead: the pipeline is live
  // (captureCanary), and the frames that name different states do differ.
  const md5Of = Object.fromEntries(screenshots.map((shot) => [shot.name, shot.md5]));
  const pairsThatMustDiffer = [
    ["s1-check-out-window-en.png", "s4-last-window-en.png", "the first and the last wizard window"],
    ["s5-planner-refused-en.png", "s5-checked-out-en.png", "the refused Finish and the Finish that took the lease"],
    ["s5-checked-out-en.png", "s7-checked-in-en.png", "the checked-out result and the checked-in result"],
  ];
  for (const [left, right, label] of pairsThatMustDiffer) {
    assert(md5Of[left] && md5Of[right], `${left} or ${right} was never captured, so "${label}" has no picture`);
    assert(md5Of[left] !== md5Of[right], `"${label}" produced the same bytes (${md5Of[left]}); one of the two frames is not the state it names`);
  }
  report.frames.must_differ = pairsThatMustDiffer.map(([l, r]) => `${l}!=${r}`);
  report.passed = passed;
  report.failed = failed;
  // The record is written before the closing asserts, so the run that failed is the run whose numbers
  // the ledger can cite; a witness whose evidence disappears on failure is not a witness.
  writeReports();
  assert(failures.length === 0, `${failures.length} scenario(s) failed: ${failures.join(" || ")}`);

  report.finishedAt = new Date().toISOString();
  writeReports();
  console.log(JSON.stringify({ ...report, scenarios: scenarios.map((entry) => `${entry.id}:${entry.status}`) }, null, 2));
}

/** One copy next to the browser artifacts, one in the committed evidence directory. */
function writeReports() {
  const json = JSON.stringify(report, null, 2);
  writeFileSync(join(outDir, "report.json"), json);
  if (!writesCommittedEvidence) return;
  try {
    writeFileSync(join(evidenceDir, "remote-exchange-v26.json"), json);
  } catch { /* the artifacts copy is still on disk */ }
}

/**
 * HS-013: one teardown for every exit path, in the order the witness guards score.
 *
 * Before this, the runtime was stopped only where main() reached its own last lines, the report was serialised
 * before any of that, and the module-level catch wrote an unstamped JSON - so a CI walk that threw left the runner
 * holding the port it booted, and a walk that finished left an artifact the verdict step refuses with
 * `status_absent`. Wrapping main rather than re-indenting its 640 walked lines keeps the diff to the teardown.
 * The CDP sockets stay closed first because they are handles on the event loop: a run that released the preview but
 * kept the browser attached never exited, which is the bug the old success tail was written for.
 */
async function witnessRun() {
  try {
    await main();
  } catch (error) {
    const fatal = String(error && error.stack ? error.stack : error);
    report.error = error instanceof Error ? error.message : String(error);
    report.fatal = fatal;
    report.abortedAt = new Date().toISOString();
    // HS-007's crash record: a fatal raised outside a scored leg has to reach the list the stamp scores, or the
    // artifact of a run that never finished reads `status: passed`. Only when no leg already failed, so an
    // ordinary red walk keeps its own scenario count.
    if (!scenarios.some((entry) => entry.status === "fail")) {
      record("fatal", "the walk threw outside its recorded legs", "fail", { error: fatal });
    }
    console.error(error);
    process.exitCode = 1;
  } finally {
    harness.page?.cdp?.close();
    harness.chrome?.cdp?.close();
    // Released before anything is serialised, and after the last call that needs the preview: a write that threw
    // between these lines would leave the runner holding the port it booted, which is the ordering
    // apps/web/e2e/witness-boot.test.mjs refuses a seventh of.
    if (witness?.stop) await witness.stop();
    stampWitnessReport(report, scenarios);
    try {
      writeReports();
    } catch { /* the stamp is on the object; a full disk is not this unit's defect */ }
    if (harness.chrome?.stop) await harness.chrome.stop().catch(() => {});
  }
}

// The paths that never reach main()'s teardown - a boot whose health check throws, a Chrome that will not start -
// are covered by that same finally, because witnessRun owns it. Nothing runs after the walk but this.
witnessRun().catch((error) => {
  console.error(String(error && error.stack ? error.stack : error));
  process.exitCode = 1;
});
