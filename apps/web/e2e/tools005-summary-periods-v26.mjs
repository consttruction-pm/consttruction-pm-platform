#!/usr/bin/env node
/**
 * TOOLS-005 witness — Admin ▸ Preferences "Select summarization periods" and the spreads
 * Tools ▸ Summarize stores because of it (Help v26 ch. 11 printed pp. 9-10 of 31,
 * ch. 14 printed p. 108 of 187).
 *
 * What is claimed here is behaviour, not markup:
 *   S1 the Options tab paints the four controls Help names, in the states the register stores;
 *   S2 a changed mark saves through the administration route, and the page's own Refresh button
 *      reads it back from the register rather than from the click that set it;
 *   S3 Tools ▸ Summarize states those marks and the rule that follows from them;
 *   S4 a run stores the time-phased spreads the marked box promises, and each project row states
 *      its own run rather than borrowing another project's count;
 *   S5 the dialog prints the register's stored spread rows row for row, including the cut;
 *   S6 marking both boxes raises the doubling warning and the run says what the Financial Periods
 *      dictionary did (ch. 11 printed p. 10 allows the box to be marked with no financial period
 *      calendars defined, in which case "data will not be summarized by financial period");
 *   S7 clearing both boxes stores no new spread and leaves the earlier rows standing
 *      (ch. 11 printed p. 10: they "must be removed manually");
 *   S8 the same section renders in the page's Persian captions.
 *
 * Every save is a referee'd press: the walk clicks the painted button, asks the document's own
 * submit recorder whether that click reached the form, waits for its PUT on the wire, and books
 * which seam carried it. The row this harness is registered under was booked as PARTIAL precisely
 * because a bare wait timeout could not tell "the click was swallowed" from "the request failed"
 * from "the answer never painted", so the artifact now carries savePresses, waits and writeLedger.
 *
 * Everything runs in real Chrome against the local full-stack preview over the real WSGI routes.
 * The spread data S4 needs is staged through the documented Resource Assign routes (POST
 * p6/resource-assignments, POST p6/resource-assignment-periods) that the Resource Assignments
 * window's own create form and Spreadsheet tab post to — no page fixture is injected and no API
 * response is mocked. The database is a disposable file outside the repository; its path is
 * recorded from /preview/health so these writes cannot be confused with the shared preview or
 * with production.
 *
 * Usage:
 *   CUBI_TESTED_CODE_SHA=<code commit> node e2e/tools005-summary-periods-v26.mjs
 *
 *   Boots its own full-stack preview through e2e/witness-boot.mjs (construction_pm.preview on a free
 *   port, its own temp database) and stops it in the teardown, because the CI witness job builds and
 *   serves nothing itself by design. Set CUBI_PREVIEW_URL to attach to a preview you already serve;
 *   then nothing is booted and nothing is stopped.
 */

import { copyFileSync, existsSync, mkdirSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead } from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
let witness = null;
const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "2026-12-16";
const outDir = join(artifactsDir, "tools005-summary-periods-v26");
const evidenceDir = join(
  artifactsDir,
  "..",
  "..",
  "..",
  "..",
  "docs",
  "workspace",
  "evidence",
  `tools005-summary-periods-${evidenceDate}`,
);
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });
// A stale failure.png from an earlier attempt would read as a scenario that did not pass.
for (const stale of [join(outDir, "failure.png"), join(evidenceDir, "failure.png")]) {
  if (existsSync(stale)) rmSync(stale);
}

const PROJECT = "preview-rps-01";
const stamp = Date.now().toString(36).toUpperCase();
const STAGED = `T5-STAGE-${stamp}`;
const dialogSelector = 'dialog[data-desktop-dialog="summarize"]';
const summarizeRun = {
  contract_version: "p6-summarize.v1",
  scope: "open_projects",
  starting_wbs_id: null,
  summarize_to_wbs_level: null,
  expected_revisions: {},
  open_project_ids: [],
};

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const scenarios = [];
const screenshots = [];
const notes = [];
// Row 98's own instrument ledger. The red this row was booked against was a bare
// `WAIT_TIMEOUT: preference save past revision 0`: the press, the wire and the paint were each
// unmeasured, so the row could not say which of the three lost the Save, and the register had to
// cite another row's walk for the mechanism. These ledgers make that claim readable off this
// artifact alone, and they name the swallow when a future unscoped read brings it back.
const savePresses = [];
const waits = [];
const wireWrites = [];
const wireReads = [];
const inFlight = new Map();
let eventSeq = 0;
let current = "boot";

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
  const file = `tools005-summary-periods-v26/${name}.png`;
  await page.screenshot(file);
  copyFileSync(join(artifactsDir, file), join(evidenceDir, `${name}.png`));
  screenshots.push(`${name}.png`);
  return file;
}

async function api(page, method, path, body) {
  return page.evaluate(`(async () => {
    const response = await fetch(${JSON.stringify(path)}, {
      method: ${JSON.stringify(method)},
      headers: { "Content-Type": "application/json" },
      ${body === undefined ? "" : `body: JSON.stringify(${JSON.stringify(body)}),`}
    });
    return { status: response.status, body: await response.json().catch(() => null) };
  })()`, { awaitPromise: true });
}

/**
 * A marker that exists but was never painted proves nothing, so every assertion below first scrolls
 * the node into view and then demands a real box inside the viewport.
 */
async function painted(page, selector) {
  return page.evaluate(`(() => {
    const nodes = [...document.querySelectorAll(${JSON.stringify(selector)})];
    if (!nodes.length) return { count: 0, boxes: [] };
    nodes[0].scrollIntoView({ block: "center", inline: "nearest" });
    const boxes = nodes.map((node) => {
      const box = node.getBoundingClientRect();
      return {
        x: Math.round(box.x), y: Math.round(box.y),
        w: Math.round(box.width), h: Math.round(box.height),
        visible: box.width > 0 && box.height > 0 && box.bottom > 0 && box.top < window.innerHeight,
      };
    });
    return { count: nodes.length, boxes, viewport: { w: window.innerWidth, h: window.innerHeight } };
  })()`);
}

function assertPainted(state, label) {
  assert(state.count > 0, `${label}: no node matched`);
  assert(
    state.boxes.every((box) => box.visible),
    `${label}: a matched node was not painted ${JSON.stringify(state.boxes)} in ${JSON.stringify(state.viewport)}`,
  );
  return state.boxes[0];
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

async function openAdministration(page) {
  // The Administration window is a workspace tab: clicking the menu again while it is already the
  // active tab can leave the mounted host alone, so only raise it when nothing is mounted yet.
  const mounted = await page.evaluate(`(() => {
    const host = document.querySelector("[data-administration-page]");
    return Boolean(host && host.querySelector("[data-admin-tab]"));
  })()`);
  if (!mounted) await openMenu(page, "administration", "[data-administration-page] .cp-register-toolbar", "administration panel");
  await page.waitFor(
    `(() => {
      const host = document.querySelector("[data-administration-page]");
      return Boolean(host) && Boolean(host.querySelector("[data-admin-tab]"));
    })()`,
    "administration tabs settled",
  );
  await sleep(400);
}

async function openTab(page, tab) {
  await page.click(`[data-admin-tab="${tab}"]`);
  await page.waitFor(
    `document.querySelector("[data-administration-page] [data-admin-body]")?.dataset.adminActiveTab === ${JSON.stringify(tab)}`,
    `administration ${tab} tab`,
  );
  await sleep(400);
}

/** The revision the tab itself prints, from the record the register answered. */
async function shownRevision(page) {
  return page.evaluate(`(() => {
    const meta = document.querySelector("[data-administration-page] [data-admin-preferences-meta]");
    const match = /Revision\\s+(\\d+)/.exec(meta?.textContent ?? "");
    return match ? Number(match[1]) : null;
  })()`);
}

async function readNotice(page) {
  return page.evaluate(`(() => {
    const shown = document.querySelector("[data-administration-page] [data-admin-notice]");
    if (!shown) return { state: null, message: null };
    return { state: shown.dataset.state ?? null, message: (shown.textContent ?? "").trim() };
  })()`);
}

/**
 * The Administration window re-reads thirteen register rows when it mounts, and that read finishes
 * asynchronously. Marking controls during the read lets the read's own render wipe the save notice,
 * so the harness waits for the tab to go quiet (the printed revision unchanged across a pause, with
 * no loading placeholder) before it touches anything.
 */
async function settleAdministration(page) {
  await page.waitFor(
    `(() => {
      const host = document.querySelector("[data-administration-page]");
      return Boolean(host?.querySelector("[data-admin-tab]")) && Boolean(host?.querySelector("[data-admin-preferences-meta]"));
    })()`,
    "administration register read landed",
  );
  let previous = await shownRevision(page);
  for (let attempt = 0; attempt < 6; attempt += 1) {
    await sleep(1200);
    const now = await shownRevision(page);
    const loading = await page.evaluate(`(() => {
      const host = document.querySelector("[data-administration-page]");
      return /Reading project administration/.test(host?.textContent ?? "");
    })()`);
    if (!loading && now !== null && now === previous) return now;
    previous = now;
  }
  return previous;
}

/** The page's own Refresh button: it re-reads every register row the tab renders. */
async function reloadAdministration(page, expectRevision) {
  // Run 09 attempt A died here with "click target not found". The cause is measured, not assumed: saving
  // preferences invalidates the shell's cached default duration (main.ts:7068), loadActiveActivityDurationDefault
  // then re-renders the app (main.ts:7439), and the remounted window re-reads its register rows — the preview log
  // for that attempt shows the reads running 23:01:16 to 23:01:21, every one answered 200, while the tab printed
  // the loading placeholder instead of its toolbar. Page.click settles for 2.5 s and then asserts once, so the
  // click landed inside that re-read. Waiting on the same condition the first mount uses is the repair: the
  // preferences meta and the Refresh button come from the same render, so when the meta is painted the button
  // exists, and a window that never leaves its loading state still goes red here on WAIT_TIMEOUT.
  await settleAdministration(page);
  const toolbarBack = await page.evaluate(`(() => {
    const host = document.querySelector("[data-administration-page]");
    const button = [...(host?.querySelectorAll("[data-admin-action]") ?? [])]
      .find((entry) => entry.dataset.adminAction === "reload");
    return { host: Boolean(host), button: Boolean(button), loading: /Reading project administration/.test(host?.textContent ?? "") };
  })()`);
  assert(toolbarBack.button, `administration Refresh button is missing after the save re-read: ${JSON.stringify(toolbarBack)}`);
  await page.click('[data-administration-page] [data-admin-action="reload"]');
  await page.waitFor(
    `(() => {
      const meta = document.querySelector("[data-administration-page] [data-admin-preferences-meta]");
      return Boolean(meta) && /Revision\\s+(\\d+)/.test(meta.textContent) &&
        Number(/Revision\\s+(\\d+)/.exec(meta.textContent)[1]) >= ${JSON.stringify(expectRevision)};
    })()`,
    `administration refresh back to revision ${expectRevision}`,
  );
  await sleep(300);
}

/** Reads the four controls, the legend and the note exactly as the rendered page shows them. */
async function adminSection(page) {
  return page.evaluate(`(() => {
    const host = document.querySelector("[data-administration-page]");
    const section = host?.querySelector("[data-admin-summarize-section]");
    const text = (node) => (node?.textContent ?? "").trim();
    const control = (marker) => {
      const node = section?.querySelector("[data-admin-summarize-" + marker + "]");
      if (!node) return null;
      return {
        tag: node.tagName,
        checked: node.tagName === "INPUT" ? node.checked : null,
        value: node.tagName === "SELECT" ? node.value : null,
        options: node.tagName === "SELECT" ? [...node.options].map((option) => option.value) : null,
        disabled: node.disabled,
      };
    };
    const revision = /Revision\\s+(\\d+)/.exec(text(host?.querySelector("[data-admin-preferences-meta]")))?.[1] ?? null;
    return {
      activeTab: host?.querySelector("[data-admin-body]")?.dataset.adminActiveTab ?? null,
      legend: text(section?.querySelector("legend")),
      byCalendar: control("by-calendar"),
      wbsInterval: control("wbs-interval"),
      resourceInterval: control("resource-interval"),
      byFinancial: control("by-financial"),
      hint: text(host?.querySelector("[data-admin-summarize-hint]")),
      revisionShown: revision,
      notice: text(host?.querySelector("[data-admin-notice]")) || null,
      noticeState: host?.querySelector("[data-admin-notice]")?.dataset.state ?? null,
    };
  })()`);
}

/**
 * A wait the walk books rather than a wait it merely suffers. Every poll lands in `waits` with how
 * many beats it took and whether it was seen, so a collapse reads as a counted absence in the
 * artifact instead of a thrown string with no context (rows 96 and 97 made the same claim
 * measurable for the Categories panel; this row owes it to the Options tab it was booked against).
 */
async function bookedWait(label, probe, timeoutMs = 20000, beatMs = 250) {
  const startedAt = Date.now();
  const beats = Math.max(1, Math.round(timeoutMs / beatMs));
  for (let beat = 0; beat < beats; beat += 1) {
    if (await probe()) {
      waits.push({ scenario: current, label, beats: beat + 1, ms: Date.now() - startedAt, outcome: "seen" });
      return true;
    }
    await sleep(beatMs);
  }
  waits.push({ scenario: current, label, beats, ms: Date.now() - startedAt, outcome: "absent" });
  return false;
}

/** The non-GET calls the page itself made, aggregated so the artifact stays a ledger not a dump. */
function wireLedger() {
  const byKey = new Map();
  for (const entry of wireWrites) {
    const key = `${entry.scenario}|${entry.method}|${entry.path}|${entry.status}`;
    byKey.set(key, (byKey.get(key) ?? 0) + 1);
  }
  return [...byKey].map(([key, count]) => {
    const [scenario, method, path, status] = key.split("|");
    return { scenario, method, path, status: Number(status), count };
  });
}

/** Records what the document answers to the walk's own presses; installed once, survives repaints. */
async function installPressRecorder(page) {
  await page.evaluate(`(() => {
    if (window.__row98Submits) return;
    window.__row98Submits = [];
    window.__row98Clicks = [];
    // Capture phase at the document: the panel's own submit listener is below this, so the
    // recorder sees a submit the panel then refuses to act on as well as one it never received.
    document.addEventListener("submit", (event) => {
      window.__row98Submits.push([...event.target.attributes].map((a) => a.name).join("|"));
    }, true);
    // Bubble phase at the document, which sits above the panel's click listener, so a handler
    // that eats the click shows up here as prevented:true rather than as a missing request.
    document.addEventListener("click", (event) => {
      const node = event.target;
      window.__row98Clicks.push({
        kind: node.tagName === "BUTTON" ? "button" : node.tagName,
        prevented: event.defaultPrevented,
        submit: node.type ?? null,
        inForm: Boolean(node.form),
      });
    });
    window.addEventListener("click", (event) => {
      window.__row98Clicks.push({ last: true, prevented: event.defaultPrevented });
    });
  })()`);
}

/** What the served page says about itself when a Save press produced no request at all. */
async function saveDiagnosis(page) {
  return page.evaluate(`(() => {
    const hosts = [...document.querySelectorAll("[data-administration-page]")];
    const forms = [...document.querySelectorAll("[data-admin-preferences-form]")];
    const form = forms[0];
    const submit = form?.querySelector('button[type="submit"]');
    const shown = document.querySelector("[data-administration-page] [data-admin-notice]");
    const meta = document.querySelector("[data-administration-page] [data-admin-preferences-meta]");
    return {
      hosts: hosts.length,
      hostsWithForm: hosts.filter((host) => host.querySelector("[data-admin-preferences-form]")).length,
      forms: forms.length,
      formAttrs: form ? [...form.attributes].map((a) => a.name) : null,
      submitFound: Boolean(submit),
      submitConnected: Boolean(submit?.isConnected),
      submitDisabled: Boolean(submit?.disabled),
      submitOwnsForm: Boolean(submit && submit.form === form),
      // The ADM-004n mirror is what made a panel-wide click read as a tab switch; when it is on
      // the host and the pressed button is gone, the swallow is the mechanism, not a lost frame.
      hostMirror: hosts.map((host) => host.dataset.adminTab ?? null),
      activeTab: document.querySelector("[data-administration-page] [data-admin-body]")?.dataset.adminActiveTab ?? null,
      valid: typeof form?.checkValidity === "function" ? form.checkValidity() : null,
      invalid: form ? [...form.elements].filter((el) => el.willValidate && !el.checkValidity())
        .map((el) => el.name + ":" + el.validationMessage) : null,
      revisionShown: (meta?.textContent ?? "").trim() || null,
      notice: shown ? { state: shown.dataset.state ?? null, message: (shown.textContent ?? "").trim() } : null,
      submits: window.__row98Submits ?? null,
      clicks: window.__row98Clicks ?? null,
    };
  })()`);
}

/**
 * Presses the tab's own Save button and reads what the page answered, without judging it.
 * The submit event is dispatched synchronously inside click(), so whether Chrome's activation step
 * reached the form is measurable on the spot: a button that is no longer in the document was
 * replaced by a repaint the click itself caused, which is how a Save click can send nothing at all.
 * Scenario S9 needs this read on its own, so the judgement lives in savePreferences.
 */
async function pressSave(page) {
  await installPressRecorder(page);
  const before = await shownRevision(page);
  const writesBefore = wireWrites.length;
  const press = await page.evaluate(`(() => {
    const live = () => document.querySelector("[data-admin-preferences-form]");
    const form = live();
    if (!form) return { seam: "no-form" };
    const submit = form.querySelector('button[type="submit"]');
    if (!submit) return { seam: "no-submit", formAttrs: [...form.attributes].map((a) => a.name) };
    if (submit.disabled) return { seam: "disabled-submit", label: (submit.textContent || "").trim() };
    const submitsBefore = (window.__row98Submits || []).length;
    const clicksBefore = (window.__row98Clicks || []).length;
    submit.click();
    const submitted = (window.__row98Submits || []).length > submitsBefore;
    const taken = (window.__row98Clicks || []).slice(clicksBefore).filter((entry) => !entry.last);
    const prevented = taken.some((entry) => entry.prevented);
    // Read the node back after the dispatch: a handler that repaints the panel replaces the
    // button, and a button that is no longer in the document has lost its form association.
    const detached = !submit.isConnected || live() !== form;
    if (submitted) return { seam: "pressed:button", submitted, prevented, detached, clicks: taken.length };
    if (prevented || detached) {
      return { seam: "swallowed", submitted, prevented, detached, clicks: taken, hostMirror: [...document.querySelectorAll("[data-administration-page]")].map((host) => host.dataset.adminTab ?? null) };
    }
    return { seam: "silent", submitted, prevented, detached, clicks: taken };
  })()`);
  return { press, before, writesBefore };
}

/** The referee half: the press above, then the wire, then the paint, each booked as it answers. */
async function savePreferences(page) {
  const { press, before, writesBefore } = await pressSave(page);
  savePresses.push({ scenario: current, revisionBefore: before, ...press });
  if (press.seam !== "pressed:button" && press.seam !== "silent") {
    throw new Error(
      `SWALLOWED: the Options tab's Save press never reached its form (${JSON.stringify(press)}) ` +
        `page read ${JSON.stringify(await saveDiagnosis(page))}`,
    );
  }
  if (press.seam === "silent") {
    // Nothing prevented the click and nothing was repainted, so the browser's own activation step
    // is what the panel lost. The form's submit() runs the same handler; the walk books that it had
    // to use it instead of pretending the operator's click worked.
    const rebuilt = await page.evaluate(`(() => {
      const form = document.querySelector("[data-admin-preferences-form]");
      if (!form) return "no-form";
      form.requestSubmit();
      return (window.__row98Submits || []).length > 0 ? "pressed:form" : "form-answers-nothing";
    })()`);
    savePresses[savePresses.length - 1].fallback = rebuilt;
    assert(rebuilt === "pressed:form", `the preferences form answered no submit at all: ${rebuilt}`);
    notes.push(`scenario ${current}: the Options tab's Save click reached no form and no repaint ` +
      `explained it, so the walk saved through the form's own requestSubmit (${rebuilt})`);
  }
  // First the wire: the press is only worth what the register was asked to store.
  const onWire = await bookedWait("preference save on the wire", () => wireWrites.length > writesBefore, 20000);
  if (!onWire) {
    throw new Error(
      `TIMEOUT: the Save press sent no write request past revision ${before} ` +
        `(seam ${JSON.stringify(press)}; the panel's submit handler answers early on busy, on a ` +
        `session that may not edit, or on preferences never read) page read ${JSON.stringify(await saveDiagnosis(page))}`,
    );
  }
  // Either the save notice or the revision the tab prints from the server's own answer proves the
  // write; the notice can be wiped by a concurrent register read, the revision cannot be invented.
  const moved = await bookedWait(`preference save past revision ${before}`, async () => {
    const shown = await readNotice(page);
    if (shown.state === "error") return true;
    const revision = await shownRevision(page);
    return shown.state === "ok" && /Preferences saved/.test(shown.message ?? "")
      || (revision !== null && revision > Number(before ?? 0));
  }, 20000);
  if (!moved) {
    throw new Error(
      `WAIT_TIMEOUT: preference save past revision ${before} (the write reached the wire and the ` +
        `tab never painted its answer; seam ${JSON.stringify(press)}) page read ${JSON.stringify(await saveDiagnosis(page))}`,
    );
  }
  const notice = await readNotice(page);
  assert(notice.state !== "error", `the save reported ${JSON.stringify(notice)}`);
  await sleep(400);
  return notice;
}

/** Marks the section through the rendered controls, then presses the form's own Save button. */
async function markPeriods(page, marks) {
  const toggle = async (marker, want) => {
    const selector = `[data-admin-preferences-form] [data-admin-summarize-${marker}]`;
    // Named away from the module's `current` scenario id, which the press ledger books under.
    const isMarked = await page.evaluate(`(() => {
      const node = document.querySelector(${JSON.stringify(selector)});
      return node ? node.checked === true : null;
    })()`);
    assert(isMarked !== null, `${marker} control is not on the page`);
    if (isMarked !== want) {
      await page.click(selector);
      await sleep(250);
    }
    const shown = await page.evaluate(`(() => {
      const node = document.querySelector(${JSON.stringify(selector)});
      return node ? node.checked === true : null;
    })()`);
    assert(shown === want, `${marker} checkbox still reads ${shown} after the click`);
  };
  const pick = async (marker, value) => {
    await page.setSelect(`[data-admin-preferences-form] [data-admin-summarize-${marker}]`, value);
    await sleep(250);
    const shown = await page.evaluate(`(() => {
      const node = document.querySelector(${JSON.stringify(`[data-admin-preferences-form] [data-admin-summarize-${marker}]`)});
      return node?.value ?? null;
    })()`);
    assert(shown === value, `${marker} select reads ${shown}, wanted ${value}`);
  };
  await toggle("by-calendar", marks.byCalendar);
  await pick("wbs-interval", marks.wbsInterval);
  await pick("resource-interval", marks.resourceInterval);
  await toggle("by-financial", marks.byFinancial);
  return savePreferences(page);
}

async function preferencesRecord(page) {
  const result = await api(page, "GET", `/api/projects/${PROJECT}/administration/preferences`);
  assert(result.status === 200, `preferences read answered ${result.status}`);
  return result.body;
}

async function summarizeCatalogue(page) {
  const result = await api(page, "GET", `/api/projects/${PROJECT}/p6/summarize`);
  assert(result.status === 200, `summarize catalogue read answered ${result.status}`);
  return result.body;
}

/** Raises Tools > Summarize the way the shell does: Alt+T, then the row's own letter Z. */
async function openDialog(page) {
  await closeDialog(page);
  const focused = await page.evaluate(`(() => {
    const trigger = document.querySelector('[data-desktop-menu="tools"]');
    if (!trigger) return "no menubar trigger";
    trigger.focus();
    return document.activeElement === trigger ? "menubar trigger" : "focus refused";
  })()`);
  assert(focused === "menubar trigger", `could not focus the shell for the chord: ${focused}`);
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyDown", key: "t", code: "KeyT", windowsVirtualKeyCode: 84, nativeVirtualKeyCode: 84, modifiers: 1 });
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyUp", key: "t", code: "KeyT", windowsVirtualKeyCode: 84, nativeVirtualKeyCode: 84, modifiers: 1 });
  await sleep(300);
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyDown", key: "z", code: "KeyZ", windowsVirtualKeyCode: 90, nativeVirtualKeyCode: 90 });
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyUp", key: "z", code: "KeyZ", windowsVirtualKeyCode: 90, nativeVirtualKeyCode: 90 });
  await page.waitForSelector(`${dialogSelector}[open]`, "summarize dialog raised by Alt-T, Z", 20000);
  return waitSettled(page);
}

async function closeDialog(page) {
  for (let attempt = 0; attempt < 40; attempt += 1) {
    const open = await page.evaluate(`(() => {
      const dialog = document.querySelector(${JSON.stringify(dialogSelector)});
      return Boolean(dialog && dialog.open);
    })()`);
    if (!open) return true;
    await page.evaluate(`(() => {
      const dialog = document.querySelector(${JSON.stringify(dialogSelector)});
      if (!dialog) return;
      const cancel = dialog.querySelector("[data-dialog-cancel]");
      if (cancel) cancel.click();
      else dialog.close();
    })()`);
    await sleep(200);
  }
  return false;
}

async function dialogRead(page) {
  return page.evaluate(`(() => {
    const dialog = document.querySelector(${JSON.stringify(dialogSelector)});
    if (!dialog || !dialog.open) return { open: false };
    const text = (node) => (node?.textContent ?? "").trim();
    return {
      open: true,
      periodsState: text(dialog.querySelector("[data-summarize-periods-state]")),
      periodsRule: text(dialog.querySelector("[data-summarize-periods-rule]")),
      hasPeriodsSection: Boolean(dialog.querySelector("[data-summarize-periods]")),
      hasSpreadsSection: Boolean(dialog.querySelector("[data-summarize-spreads]")),
      spreadRows: [...dialog.querySelectorAll("[data-summarize-spread]")].map((row) =>
        [...row.querySelectorAll("td")].map((cell) => text(cell))),
      spreadsTruncated: text(dialog.querySelector("[data-summarize-spreads-truncated]")) || null,
      spreadsEmpty: text(dialog.querySelector("[data-summarize-spreads-empty]")) || null,
      busy: Boolean(dialog.querySelector("[data-summarize-busy]")),
      hasResult: Boolean(dialog.querySelector("[data-summarize-result]")),
      resultVerdict: text(dialog.querySelector("[data-summarize-result-verdict]")) || null,
      runError: text(dialog.querySelector("[data-summarize-run-error]")) || null,
      runDisabled: Boolean(dialog.querySelector("[data-summarize-run]")?.disabled),
      reloadDisabled: Boolean(dialog.querySelector("[data-summarize-reload]")?.disabled),
      projects: [...dialog.querySelectorAll("[data-summarize-project]")].map((row) => ({
        id: row.dataset.summarizeProject,
        verdict: text(row.querySelectorAll("td")[2] ?? row).slice(0, 60),
        outcome: text(row.querySelector("[data-summarize-period-outcome]")) || null,
        notes: [...row.querySelectorAll("[data-summarize-period-note]")].map((span) => text(span)),
      })),
    };
  })()`);
}

/** The dialog is settled when its catalogue read finished: no busy note and Run clickable again. */
async function waitSettled(page, timeoutMs = 40000) {
  const deadline = Date.now() + timeoutMs;
  let last = await dialogRead(page);
  while (Date.now() < deadline) {
    if (last.open && !last.busy && !last.runDisabled && !last.reloadDisabled) return last;
    await sleep(300);
    last = await dialogRead(page);
  }
  assert(last.open, "the Summarize dialog never opened");
  assert(!last.busy, "the dialog stayed busy: its catalogue read never finished");
  assert(!last.runDisabled, "Run stayed disabled: the catalogue never became runnable");
  return last;
}

async function submitDialog(page, marker) {
  await sleep(400);
  const clicked = await page.evaluate(`(() => {
    const button = document.querySelector(${JSON.stringify(`${dialogSelector} [data-summarize-${marker}]`)});
    if (!button) return "missing";
    if (button.disabled) return "disabled";
    button.click();
    return "clicked";
  })()`);
  assert(clicked === "clicked", `submit ${marker}: ${clicked}`);
}

/** Waits until the dialog reports a finished run (a result block, or a run error). */
async function waitRun(page, timeoutMs = 60000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const state = await page.evaluate(`(() => {
      const dialog = document.querySelector(${JSON.stringify(dialogSelector)});
      if (!dialog) return { gone: true };
      const text = (node) => (node?.textContent ?? "").trim();
      return {
        busy: Boolean(dialog.querySelector("[data-summarize-busy]")),
        hasResult: Boolean(dialog.querySelector("[data-summarize-result]")),
        error: text(dialog.querySelector("[data-summarize-run-error]")) || null,
      };
    })()`);
    if (state.hasResult || state.error) return state;
    if (state.busy) {
      await sleep(300);
      continue;
    }
    const stillWorking = await page.evaluate(`(() => {
      const dialog = document.querySelector(${JSON.stringify(dialogSelector)});
      return Boolean(dialog?.querySelector('[data-summarize-run][disabled]'));
    })()`);
    if (stillWorking) {
      await sleep(300);
      continue;
    }
    return state;
  }
  throw new Error("WAIT_TIMEOUT: the summarize run never reported a result");
}

async function loginAs(page, label) {
  await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
  const hasPersonas = await page.evaluate('Boolean(document.querySelector(".persona"))');
  if (!hasPersonas) {
    await page.evaluate(`(async () => { await fetch("/preview/logout", { method: "POST", redirect: "manual" }); })()`, { awaitPromise: true });
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, ".persona", "persona cards after sign out");
  }
  const clicked = await page.evaluate(`(() => {
    const button = [...document.querySelectorAll("form button")].find((item) => (item.textContent || "").trim().startsWith(${JSON.stringify(label)}));
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, `${label} login button is missing`);
  await page.waitForSelector(`[data-project-id="${PROJECT}"]`, "project selection");
  await page.click(`[data-project-id="${PROJECT}"]`);
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows");
  await sleep(1200);
  await setLanguage(page, "en");
}

async function main() {
  // CI sets no CUBI_PREVIEW_URL on purpose, so the preview has to come up here or this harness
  // witnesses nothing at all. When the variable is set, this stays the attach path it always was.
  witness = await ensurePreview(baseUrl, log);
  baseUrl = witness.baseUrl;
  const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);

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
  page.cdp.on("Network.requestWillBeSent", (params) => {
    const url = params.request?.url ?? "";
    if (!url.includes("/api/")) return;
    inFlight.set(params.requestId, {
      scenario: current,
      method: params.request?.method ?? "?",
      path: url.replace(baseUrl, "").split("?")[0],
    });
  });
  page.cdp.on("Network.loadingFailed", (params) => {
    inFlight.delete(params.requestId);
  });
  page.cdp.on("Network.responseReceived", (params) => {
    const url = params.response?.url ?? "";
    const seen = inFlight.get(params.requestId);
    if (seen) {
      const entry = { ...seen, status: params.response?.status ?? 0, seq: (eventSeq += 1) };
      if (entry.method === "GET") wireReads.push(entry);
      else wireWrites.push(entry);
      if (entry.method !== "GET") inFlight.delete(params.requestId);
    }
    if (url.includes("/api/") && params.response.status >= 500) {
      apiFailures.push({ status: params.response.status, url });
    }
  });

  const report = {
    contract: "cubi-tools005-summary-periods.v1",
    baseUrl,
    gitHead: gitHead(),
    testedCodeSha: process.env.CUBI_TESTED_CODE_SHA || null,
    capturedAt: new Date().toISOString(),
    project: PROJECT,
    stagedAssignment: STAGED,
    health,
    isolation: {
      database: health.database,
      production: health.production,
      demo_data: health.demo_data,
      read_only: health.read_only,
      note: "the harness writes only to this disposable SQLite file, started with --database outside the repository; the shared .preview database and production are never opened",
    },
    scenarios,
    screenshots,
    notes,
    exceptions,
    consoleErrors,
    apiFailures,
    // The press ledger and the wait ledger are the row's own claim that a Save is measured, not
    // assumed: each entry names which seam carried it and each wait how many beats it answered in.
    savePresses,
    waits,
  };

  try {
    await page.cdp.send("Network.enable", {});
    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await sleep(400);
    await loginAs(page, "Project administrator");

    const stored = await preferencesRecord(page);
    report.storedPreferences = { summarize_periods: stored.summarize_periods ?? null, revision: stored.revision ?? null };
    log(`stored summarize_periods ${JSON.stringify(stored.summarize_periods)} revision=${stored.revision}`);

    await openAdministration(page);
    await openTab(page, "preferences");
    await settleAdministration(page);

    await scenario("S1", "Options tab paints Help's four summarization controls in the stored states", async () => {
      const view = await adminSection(page);
      assert(view.activeTab === "preferences", `active tab is ${view.activeTab}`);
      assert(view.legend === "Select summarization periods", `legend is "${view.legend}"`);
      assert(view.byCalendar?.tag === "INPUT", "By calendar control is not a checkbox");
      assert(view.byFinancial?.tag === "INPUT", "By financial period control is not a checkbox");
      assert(view.wbsInterval?.tag === "SELECT", "WBS Level control is not a select");
      assert(view.resourceInterval?.tag === "SELECT", "Resource/Role Assignment Level control is not a select");
      // ch. 11 printed p. 9 offers exactly the four increments in both interval fields.
      for (const [marker, control] of [["WBS Level", view.wbsInterval], ["Resource/Role Assignment Level", view.resourceInterval]]) {
        assert(
          JSON.stringify(control.options) === JSON.stringify(["day", "week", "month", "year"]),
          `${marker} options are ${JSON.stringify(control.options)}`,
        );
        assert(!control.disabled, `${marker} select is disabled for a project administrator`);
      }
      // The painted controls are the register's stored section, not a client-side guess.
      assert(view.byCalendar.checked === Boolean(stored.summarize_periods?.by_calendar), "By calendar does not show the stored mark");
      assert(view.byFinancial.checked === Boolean(stored.summarize_periods?.by_financial_period), "By financial period does not show the stored mark");
      assert(view.wbsInterval.value === stored.summarize_periods?.wbs_interval, `WBS interval shows ${view.wbsInterval.value}, register stores ${stored.summarize_periods?.wbs_interval}`);
      assert(view.resourceInterval.value === stored.summarize_periods?.resource_interval, `resource interval shows ${view.resourceInterval.value}, register stores ${stored.summarize_periods?.resource_interval}`);
      assert(String(view.revisionShown) === String(stored.revision), `the tab shows revision ${view.revisionShown}, the register answers ${stored.revision}`);
      assert(view.hint.includes("ch. 11 p. 9") || view.hint.includes("p. 10"), `hint cites the printed page: "${view.hint}"`);
      const boxes = {
        section: assertPainted(await painted(page, "[data-admin-summarize-section]"), "summarize section"),
        byCalendar: assertPainted(await painted(page, "[data-admin-summarize-by-calendar]"), "By calendar checkbox"),
        wbsInterval: assertPainted(await painted(page, "[data-admin-summarize-wbs-interval]"), "WBS Level select"),
        resourceInterval: assertPainted(await painted(page, "[data-admin-summarize-resource-interval]"), "Resource interval select"),
        byFinancial: assertPainted(await painted(page, "[data-admin-summarize-by-financial]"), "By financial period checkbox"),
        hint: assertPainted(await painted(page, "[data-admin-summarize-hint]"), "summarization hint"),
      };
      await capture(page, "S1-options-summarization-section");
      return { legend: view.legend, hint: view.hint, revision: view.revisionShown, boxes };
    });

    await scenario("S2", "a changed mark saves through the administration route and reads back on Refresh", async () => {
      const notice = await markPeriods(page, { byCalendar: true, wbsInterval: "month", resourceInterval: "week", byFinancial: false });
      const after = await preferencesRecord(page);
      assert(after.summarize_periods.by_calendar === true, "By calendar did not save as marked");
      assert(after.summarize_periods.by_financial_period === false, "By financial period did not save as cleared");
      assert(after.summarize_periods.wbs_interval === "month", `WBS interval stored ${after.summarize_periods.wbs_interval}`);
      assert(after.summarize_periods.resource_interval === "week", `resource interval stored ${after.summarize_periods.resource_interval}`);
      assert(
        Number(after.revision) > Number(stored.revision ?? 0),
        `revision did not move: ${stored.revision} -> ${after.revision}`,
      );
      report.revisionAfterSave = after.revision;
      // The tab's own Refresh button re-reads the register, so what follows cannot be the click's
      // own leftover state.
      await reloadAdministration(page, Number(after.revision));
      const view = await adminSection(page);
      assert(String(view.revisionShown) === String(after.revision), `refreshed tab shows revision ${view.revisionShown}, register answers ${after.revision}`);
      assert(view.resourceInterval.value === "week", `refreshed select shows ${view.resourceInterval.value}`);
      assert(view.wbsInterval.value === "month", `refreshed WBS select shows ${view.wbsInterval.value}`);
      assert(view.byCalendar.checked === true && view.byFinancial.checked === false, "refreshed checkboxes lost the stored marks");
      assert(view.hint.includes("Resource/Role Assignment Level week"), `hint did not follow the stored width: "${view.hint}"`);
      await capture(page, "S2-options-saved-read-back");
      return {
        stored: after.summarize_periods,
        revision_before: stored.revision ?? null,
        revision_after: after.revision,
        save_notice: notice,
        hint: view.hint,
      };
    });

    // Stage the time-phased rows a marked run needs, through the documented assignment routes.
    const activities = await page.evaluate(`(() => [...document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]")].map((row) => row.dataset.activityId))()`);
    const activityId = activities[0];
    const resources = await api(page, "GET", `/api/projects/${PROJECT}/p6/resources`);
    const resourceId = (resources.body?.resources ?? []).map((item) => item.resource?.resource_id ?? item.resource_id).filter(Boolean)[0];
    assert(activityId, "the grid exposed no activity to stage an assignment on");
    assert(resourceId, "the project exposes no resource to stage an assignment on");
    const created = await api(page, "POST", `/api/projects/${PROJECT}/p6/resource-assignments`, {
      contract_version: "p6-resource-write-api.v1",
      assignment_id: STAGED,
      activity_id: activityId,
      resource_id: resourceId,
      units: 20,
      remaining_units: 20,
      planned_cost: 2000,
      remaining_cost: 2000,
      unit: "h",
      currency: "USD",
    });
    assert(created.status === 200, `staging assignment POST answered ${created.status} ${JSON.stringify(created.body)}`);
    const stagedBuckets = [];
    for (const [period_start, units, cost] of [["2026-10-01", 8, 800], ["2026-11-01", 12, 1200]]) {
      const write = await api(page, "POST", `/api/projects/${PROJECT}/p6/resource-assignment-periods`, {
        assignment_id: STAGED,
        activity_id: activityId,
        resource_id: resourceId,
        period_start,
        units,
        cost,
      });
      assert(write.status === 200, `staging bucket ${period_start} POST answered ${write.status} ${JSON.stringify(write.body)}`);
      stagedBuckets.push({ period_start, units, cost });
    }
    report.staging = {
      route_note: "POST /api/projects/<id>/p6/resource-assignments and POST .../p6/resource-assignment-periods are the routes the Resource Assignments window's create form and its Spreadsheet tab write through",
      activity_id: activityId,
      resource_id: resourceId,
      assignment_id: STAGED,
      buckets: stagedBuckets,
    };
    log(`staged ${STAGED} on ${activityId}/${resourceId} with ${stagedBuckets.length} monthly buckets`);

    let dialogAfterRun = null;
    await scenario("S3", "Tools > Summarize states the administrator's marks and the rule that follows", async () => {
      const view = await openDialog(page);
      const catalogue = await summarizeCatalogue(page);
      const periods = catalogue.summarize_periods;
      assert(view.hasPeriodsSection, "the dialog renders no summarization-periods fieldset");
      assert(periods?.read === true, `the catalogue reports the section unreadable: ${JSON.stringify(periods)}`);
      const expected =
        `${periods.labels.by_calendar} is marked (${periods.labels.wbs_interval} ${periods.wbs_interval}, ` +
        `${periods.labels.resource_interval} ${periods.resource_interval}); ` +
        `${periods.labels.by_financial_period} is cleared.`;
      assert(
        view.periodsState === expected,
        `state sentence is "${view.periodsState}", the server's own labels give "${expected}"`,
      );
      assert(
        view.periodsRule === "By calendar stores the activity and resource spreads at the two widths above; spreads a marked run left behind are not removed when the box is later cleared (ch. 11 p. 10).",
        `rule sentence is "${view.periodsRule}"`,
      );
      assertPainted(await painted(page, `${dialogSelector} [data-summarize-periods-state]`), "periods state line");
      assertPainted(await painted(page, `${dialogSelector} [data-summarize-periods-rule]`), "periods rule line");
      await capture(page, "S3-dialog-states-marks-and-rule");
      return { state: view.periodsState, rule: view.periodsRule, server_period_section: periods };
    });

    await scenario("S4", "the run stores the spreads the marked box promises and each row states its own", async () => {
      await submitDialog(page, "run");
      const settled = await waitRun(page);
      assert(!settled.error, `the run reported an error: ${settled.error}`);
      assert(settled.hasResult, "the run left no result section behind");
      const view = await waitSettled(page);
      dialogAfterRun = view;
      const own = view.projects.find((row) => row.id === PROJECT);
      assert(own, `the project table has no row for ${PROJECT}: ${JSON.stringify(view.projects.map((row) => row.id))}`);
      assert(own.outcome && own.outcome.includes("Periods stored for: By calendar."), `own row says "${own.outcome}"`);
      const rows = Number(/Spread rows: (\d+)\./.exec(own.outcome)?.[1] ?? 0);
      assert(rows > 0, `the run stored no spread: "${own.outcome}"`);
      assert(own.outcome.includes(`Spread rows: ${rows}.`), "the row's own count is unreadable");
      const catalogue = await summarizeCatalogue(page);
      const registerRows = catalogue.spreads ?? [];
      assert(registerRows.length > 0, "the register answers no spread rows after a marked run");
      if (catalogue.spreads_truncated === true) {
        assert(
          rows >= registerRows.length,
          `the row states ${rows} stored spreads while the bounded register list already holds ${registerRows.length}`,
        );
        notes.push(`the register capped its spread list at ${registerRows.length} of the ${rows} rows the run wrote`);
      } else {
        assert(
          rows === registerRows.length,
          `the row states ${rows} stored spreads, the register answers ${registerRows.length}`,
        );
      }
      // A project the run spread nothing for must not carry this project's count.
      const others = view.projects.filter((row) => row.id !== PROJECT && row.outcome);
      for (const other of others) {
        assert(
          other.outcome !== own.outcome,
          `project ${other.id} repeats ${PROJECT}'s outcome verbatim: "${other.outcome}"`,
        );
      }
      await capture(page, "S4-run-stored-spreads");
      return {
        own_row: own,
        other_rows: view.projects.filter((row) => row.id !== PROJECT).map((row) => ({ id: row.id, outcome: row.outcome, notes: row.notes })),
        register_spreads: registerRows.length,
        result_verdict: view.resultVerdict,
      };
    });

    await scenario("S5", "the dialog prints the register's stored spreads row for row", async () => {
      await submitDialog(page, "reload");
      const view = await waitSettled(page);
      const catalogue = await summarizeCatalogue(page);
      const server = catalogue.spreads ?? [];
      assert(server.length > 0, "the register answers no spreads at all");
      assert(
        view.spreadRows.length === server.length,
        `the dialog prints ${view.spreadRows.length} rows, the register answers ${server.length}`,
      );
      const modeLabels = { calendar: "By calendar", financial: "By financial period" };
      const kindLabels = { wbs: "WBS", resource: "Resource" };
      const metricLabels = { units: "Units", cost: "Cost", remaining_units: "Remaining Units", remaining_cost: "Remaining Cost" };
      for (const [index, row] of server.entries()) {
        const printed = view.spreadRows[index];
        const expected = [
          modeLabels[row.mode] ?? row.mode,
          row.subject_id ? `${kindLabels[row.subject_kind] ?? row.subject_kind} — ${row.subject_id}` : kindLabels[row.subject_kind] ?? row.subject_kind,
          row.period_key ?? "(no key)",
          row.interval ?? "dictionary period",
          `${row.period_start ?? ""} → ${row.period_end ?? ""}`,
          metricLabels[row.metric] ?? row.metric,
          row.value === null || row.value === undefined ? "not stored" : String(row.value),
          row.currency ?? "not stated",
          row.summarized_at ?? "no stamp",
        ];
        assert(printed.length === expected.length, `row ${index} prints ${printed.length} cells, the register has ${expected.length} facts`);
        for (const [cell, want] of expected.entries()) {
          assert(
            printed[cell] === want,
            `row ${index} cell ${cell}: dialog "${printed[cell]}" vs register "${want}" (${JSON.stringify(row)})`,
          );
        }
      }
      const truncated = catalogue.spreads_truncated === true;
      assert(
        Boolean(view.spreadsTruncated) === truncated,
        `truncation marker ${view.spreadsTruncated ? "shown" : "hidden"} while the register says spreads_truncated=${catalogue.spreads_truncated}`,
      );
      if (truncated) {
        assert(
          view.spreadsTruncated.includes(`cut this list at ${server.length} rows`),
          `truncation sentence is "${view.spreadsTruncated}" for ${server.length} printed rows`,
        );
        notes.push(`the register capped its spread answer at ${server.length} rows; the dialog says so instead of passing the cut off as the whole spread`);
      }
      assert(view.spreadsEmpty === null, "rows exist yet the dialog still prints the empty sentence");
      assertPainted(await painted(page, `${dialogSelector} [data-summarize-spread-table]`), "spread table");
      // Every column has to be inside the dialog's own box, otherwise the screenshot proves the
      // visible columns only — and the stamped column, whose text is the one fact that changes
      // between runs, is exactly the one that would be silently clipped.
      const geometry = await page.evaluate(`(() => {
        const dialog = document.querySelector(${JSON.stringify(dialogSelector)});
        const box = (node) => {
          const r = node.getBoundingClientRect();
          return { left: Math.round(r.left), right: Math.round(r.right), width: Math.round(r.width) };
        };
        const read = (selector) => {
          const group = dialog?.querySelector(selector);
          const table = group?.querySelector("table");
          const rows = table?.querySelectorAll("tbody tr").length ?? 0;
          const lastCell = table?.querySelector("tbody tr:last-child td:last-child");
          const head = [...(table?.querySelectorAll("thead th") ?? [])];
          const groupBox = group ? box(group) : null;
          const inside = head.filter((th) => {
            const r = th.getBoundingClientRect();
            return r.left >= groupBox.left - 1 && r.right <= groupBox.right + 1;
          }).length;
          const lastBox = lastCell ? box(lastCell) : null;
          return {
            group: groupBox,
            tableWidth: table ? Math.round(table.getBoundingClientRect().width) : null,
            columns: head.length,
            columnsInside: inside,
            rows,
            lastCellText: lastCell ? (lastCell.textContent ?? "").trim() : null,
            lastCellInside: Boolean(lastBox && groupBox && lastBox.left >= groupBox.left - 1 && lastBox.right <= groupBox.right + 1),
          };
        };
        return {
          dialogWidth: dialog ? Math.round(dialog.getBoundingClientRect().width) : null,
          spreads: read("[data-summarize-spreads]"),
          rollup: read("[data-summarize-rollup]"),
        };
      })()`);
      assert(
        geometry.spreads.columnsInside === geometry.spreads.columns,
        `only ${geometry.spreads.columnsInside} of ${geometry.spreads.columns} spread columns sit inside the dialog (${JSON.stringify(geometry.spreads.group)})`,
      );
      assert(geometry.spreads.lastCellInside, `the stamped column is outside the painted box: ${JSON.stringify(geometry.spreads)}`);
      assert(
        geometry.spreads.lastCellText === server[server.length - 1].summarized_at,
        `the painted stamp "${geometry.spreads.lastCellText}" is not the register's "${server[server.length - 1].summarized_at}"`,
      );
      assert(
        geometry.rollup.columnsInside === geometry.rollup.columns,
        `only ${geometry.rollup.columnsInside} of ${geometry.rollup.columns} WBS-node columns sit inside the dialog (${JSON.stringify(geometry.rollup.group)})`,
      );
      await capture(page, "S5-register-spreads-printed");
      return {
        rows: server.length,
        sample: view.spreadRows.slice(0, 3),
        truncated: view.spreadsTruncated,
        geometry,
      };
    });

    await scenario("S6", "marking both boxes raises the doubling warning and states what the dictionary did", async () => {
      await closeDialog(page);
      await openAdministration(page);
      await openTab(page, "preferences");
      await settleAdministration(page);
      const notice = await markPeriods(page, { byCalendar: true, wbsInterval: "month", resourceInterval: "week", byFinancial: true });
      const after = await preferencesRecord(page);
      assert(after.summarize_periods.by_financial_period === true, "the second box did not save as marked");
      const view = await openDialog(page);
      assert(view.periodsState.includes("By financial period is marked"), `state is "${view.periodsState}"`);
      assert(
        view.periodsRule === "Both boxes are marked, so one run stores the spreads twice over and the runtime of summarizer jobs increases (ch. 11 p. 10).",
        `rule is "${view.periodsRule}"`,
      );
      await capture(page, "S6-both-boxes-marked-warning");
      await submitDialog(page, "run");
      await waitRun(page);
      const ran = await waitSettled(page);
      const own = ran.projects.find((row) => row.id === PROJECT);
      assert(own && own.outcome, `own row states no outcome after the both-marked run: ${JSON.stringify(own)}`);
      const catalogue = await summarizeCatalogue(page);
      const spreads = catalogue.spreads ?? [];
      const financialRows = spreads.filter((row) => row.mode === "financial");
      const calendarRows = spreads.filter((row) => row.mode === "calendar");
      const dict = await api(page, "GET", `/api/projects/${PROJECT}/p6/financial-periods`);
      const dictCount = (dict.body?.periods ?? dict.body?.items ?? []).length;
      assert(calendarRows.length > 0, `a both-marked run left no calendar rows: ${JSON.stringify(spreads.slice(0, 3))}`);
      if (dictCount === 0) {
        // ch. 11 printed p. 10: the box stays markable with no financial period calendars defined,
        // and the run then says data was not summarized by financial period instead of inventing a
        // bucket the dictionary never had.
        assert(
          own.notes.some((text) => text.includes("'By financial period' is marked but no financial period calendars are defined")),
          `an empty dictionary produced no note: ${JSON.stringify(own.notes)}`,
        );
        assert(financialRows.length === 0, `${financialRows.length} financial rows stored against an empty dictionary`);
      } else {
        assert(financialRows.length > 0, `the dictionary holds ${dictCount} periods yet the both-marked run stored no financial rows`);
      }
      await capture(page, "S6-both-marked-run-rows");
      return {
        financial_periods: dictCount,
        dictionary_status: dict.status,
        save_notice: notice,
        state: view.periodsState,
        rule: view.periodsRule,
        own_row: own,
        calendar_rows: calendarRows.length,
        financial_rows: financialRows.length,
      };
    });

    await scenario("S7", "clearing both boxes stores no new spread and leaves the earlier rows standing", async () => {
      const before = await summarizeCatalogue(page);
      const beforeRows = before.spreads ?? [];
      assert(beforeRows.length > 0, "no spread rows were standing before the cleared run");
      const fingerprint = (rows) =>
        rows
          .map((row) => `${row.mode}|${row.subject_kind}|${row.subject_id}|${row.period_key}|${row.metric}|${row.value}`)
          .sort()
          .join(",");
      await closeDialog(page);
      await openAdministration(page);
      await openTab(page, "preferences");
      await settleAdministration(page);
      const notice = await markPeriods(page, { byCalendar: false, wbsInterval: "month", resourceInterval: "week", byFinancial: false });
      const after = await preferencesRecord(page);
      assert(
        after.summarize_periods.by_calendar === false && after.summarize_periods.by_financial_period === false,
        `both boxes did not clear: ${JSON.stringify(after.summarize_periods)}`,
      );
      const view = await openDialog(page);
      assert(
        view.periodsState.includes("By calendar is cleared") && view.periodsState.includes("By financial period is cleared"),
        `state is "${view.periodsState}"`,
      );
      assert(
        view.periodsRule === "Neither box is marked, so a run saves the rollup and stores no resource spreads at all (ch. 11 p. 10).",
        `rule is "${view.periodsRule}"`,
      );
      await submitDialog(page, "run");
      await waitRun(page);
      const ran = await waitSettled(page);
      const own = ran.projects.find((row) => row.id === PROJECT);
      assert(own, "the project row disappeared after the cleared run");
      assert(
        own.outcome === null || !own.outcome.includes("Periods stored for: By calendar."),
        `a cleared run claims calendar storage: "${own.outcome}"`,
      );
      assert(
        own.outcome === null || own.outcome.includes("Periods stored for: nothing"),
        `a cleared run states stored modes: "${own.outcome}"`,
      );
      assert(
        own.notes.some((text) => text.includes("Neither 'By calendar' nor 'By financial period' is marked on the Options tab")),
        `the cleared run left no note: ${JSON.stringify(own.notes)}`,
      );
      const afterCatalogue = await summarizeCatalogue(page);
      const afterRows = afterCatalogue.spreads ?? [];
      assert(
        afterRows.length === beforeRows.length,
        `the cleared run changed the standing spreads: ${beforeRows.length} -> ${afterRows.length} (ch. 11 printed p. 10 says they must be removed by hand)`,
      );
      assert(
        fingerprint(afterRows) === fingerprint(beforeRows),
        "the standing spread rows changed identity after a cleared run",
      );
      const printed = await dialogRead(page);
      assert(
        printed.spreadRows.length === beforeRows.length,
        `the dialog now prints ${printed.spreadRows.length} rows while ${beforeRows.length} stand in the register`,
      );
      await capture(page, "S7-cleared-boxes-keep-old-spreads");
      return {
        state: view.periodsState,
        rule: view.periodsRule,
        save_notice: notice,
        own_row: own,
        rows_before: beforeRows.length,
        rows_after: afterRows.length,
        printed_rows: printed.spreadRows.length,
      };
    });

    await scenario("S8", "the same section renders in the page's Persian captions", async () => {
      await setLanguage(page, "fa");
      await closeDialog(page);
      await openAdministration(page);
      await openTab(page, "preferences");
      await settleAdministration(page);
      const admin = await adminSection(page);
      assert(admin.legend === "انتخاب دوره‌های خلاصه‌سازی", `Persian legend is "${admin.legend}"`);
      assert(
        admin.byCalendar.checked === false && admin.resourceInterval.value === "week",
        `the Persian tab lost the stored section: ${JSON.stringify(admin)}`,
      );
      assert(admin.hint.includes("هیچ‌یک از دو گزینه علامت ندارد"), `Persian hint is "${admin.hint}"`);
      assertPainted(await painted(page, "[data-admin-summarize-section]"), "Persian summarize section");
      const view = await openDialog(page);
      const catalogue = await summarizeCatalogue(page);
      const labels = catalogue.summarize_periods?.labels ?? {};
      const expectedState =
        `«${labels.by_calendar ?? "By calendar"}» علامت ندارد (${labels.wbs_interval ?? "WBS Level"} ماه، ` +
        `${labels.resource_interval ?? "Resource/Role Assignment Level"} هفته)؛ ` +
        `«${labels.by_financial_period ?? "By financial period"}» علامت ندارد.`;
      assert(view.periodsState === expectedState, `Persian state sentence is "${view.periodsState}", expected "${expectedState}"`);
      assert(
        view.periodsRule === "هیچ‌یک از دو گزینه علامت ندارد، پس یک اجرا جمع‌بندی را ذخیره می‌کند و هیچ spread منابعی نمی‌اندازد (باب ۱۱، ص ۱۰).",
        `Persian rule sentence is "${view.periodsRule}"`,
      );
      assertPainted(await painted(page, `${dialogSelector} [data-summarize-periods-state]`), "Persian periods state line");
      assertPainted(await painted(page, `${dialogSelector} [data-summarize-periods-rule]`), "Persian periods rule line");
      await capture(page, "S8-persian-section-and-dialog");
      await setLanguage(page, "en");
      return { legend: admin.legend, hint: admin.hint, state: view.periodsState, rule: view.periodsRule };
    });

    // S9 is the instrument's own negative control, and the reproduction this row was asked for:
    // ADM-004n's unscoped read is planted on the served panel (nothing in the shipped sources is
    // touched, and the listener comes back off), so the walk can be seen naming the swallow it was
    // booked blind against, then pressing the same button clean once the plant is gone.
    await scenario("S9", "the press referee names a planted panel-wide swallow and answers clean once it is removed", async () => {
      await closeDialog(page);
      await openAdministration(page);
      await openTab(page, "preferences");
      await settleAdministration(page);
      await page.click('[data-admin-preferences-form] [data-admin-summarize-by-calendar]');
      await sleep(250);
      const marked = await page.evaluate(`(() => {
        const node = document.querySelector("[data-admin-preferences-form] [data-admin-summarize-by-calendar]");
        return node ? node.checked === true : null;
      })()`);
      assert(marked === true, "the planted leg lost its own checkbox: " + marked);
      const planted = await page.evaluate(`(() => {
        const host = document.querySelector("[data-administration-page]");
        if (!host) return "no host";
        window.__row98Plant = (event) => {
          // The read as ADM-004n shipped it: no carrier scoping, so the host's own mirror answers
          // for every click inside the panel, and the branch finished with a repaint.
          const carrier = event.target.closest ? event.target.closest("[data-admin-tab]") : null;
          if (!carrier) return;
          const body = host.querySelector("[data-admin-body]");
          if (!body) return;
          body.innerHTML = body.innerHTML;
        };
        host.addEventListener("click", window.__row98Plant, true);
        return "planted";
      })()`);
      assert(planted === "planted", `the plant could not be installed: ${planted}`);
      const { press, before, writesBefore } = await pressSave(page);
      savePresses.push({ scenario: "S9", planted: true, revisionBefore: before, ...press });
      assert(press.seam === "swallowed", `the plant did not swallow the Save press: ${JSON.stringify(press)}`);
      assert(press.submitted === false, `a swallowed press still reached its form: ${JSON.stringify(press)}`);
      assert(press.detached === true, `the press was lost without a repaint, so the plant is not the mechanism: ${JSON.stringify(press)}`);
      // Booked as the absence the plant exists to prove: the operator's click sent nothing at all,
      // which is the sentence this row's ledger carried as needs-review:options-save-click-sends-no-request.
      const onWire = await bookedWait("planted save stays off the wire", () => wireWrites.length > writesBefore, 2000);
      assert(onWire === false, `the planted swallow reached the wire anyway: ${JSON.stringify(wireWrites.slice(writesBefore))}`);
      const named = await saveDiagnosis(page);
      assert(
        (named.hosts ?? 0) >= 1 && named.hostMirror.every((mirror) => mirror === "preferences"),
        `the diagnosis does not read the mirror the swallow needs: ${JSON.stringify(named.hostMirror)}`,
      );
      const removed = await page.evaluate(`(() => {
        const host = document.querySelector("[data-administration-page]");
        if (!host || !window.__row98Plant) return false;
        host.removeEventListener("click", window.__row98Plant, true);
        delete window.__row98Plant;
        return true;
      })()`);
      assert(removed, "the plant could not be taken back off the panel");
      const notice = await savePreferences(page);
      const after = await preferencesRecord(page);
      assert(
        after.summarize_periods.by_calendar === true,
        `the same button wrote nothing after the plant came off: ${JSON.stringify(after.summarize_periods)}`,
      );
      assert(
        Number(after.revision) > Number(before ?? 0),
        `the clean press did not move the revision: ${before} -> ${after.revision}`,
      );
      const last = savePresses[savePresses.length - 1];
      assert(last.seam === "pressed:button", `the press after the plant is not the operator's seam: ${JSON.stringify(last)}`);
      await capture(page, "S9-plant-named-and-cleared");
      return {
        planted: press,
        named: { hosts: named.hosts, hostMirror: named.hostMirror, submitConnected: named.submitConnected, notice: named.notice },
        clean: last,
        revision: after.revision,
        save_notice: notice,
      };
    });

    report.finalPreferences = (await preferencesRecord(page)).summarize_periods ?? null;
    report.finalSpreads = ((await summarizeCatalogue(page)).spreads ?? []).length;
    await closeDialog(page);
    report.result = "pass";
  } catch (error) {
    report.result = "fail";
    report.fatal = String(error && error.stack ? error.stack : error);
    // The crash has to reach the list the verdict is computed from, or an aborted run writes a
    // passing artifact: this catch sits in main while the stamp lives in writeReport, which is why
    // the same-shape rule from batch 8 could not see it.
    scenarios.push({ id: "tools005-summary-periods-aborted", name: "the run reaches its teardown without throwing",
      status: "fail", at: new Date().toISOString(), error: String(error && error.message ? error.message : error) });
    try {
      await page.screenshot("tools005-summary-periods-v26/failure.png");
      copyFileSync(join(artifactsDir, "tools005-summary-periods-v26/failure.png"), join(evidenceDir, "failure.png"));
    } catch {
      notes.push("the failure screenshot could not be taken");
    }
    log(`\nFAILED: ${report.fatal}`);
  }

  report.finishedAt = new Date().toISOString();
  report.writeLedger = wireLedger();
  report.instrument = {
    presses: savePresses.length,
    cleanPresses: savePresses.filter((entry) => entry.seam === "pressed:button").length,
    fallbacks: savePresses.filter((entry) => entry.fallback).length,
    waits: waits.length,
    waitsSeen: waits.filter((entry) => entry.outcome === "seen").length,
    waitsAbsent: waits.filter((entry) => entry.outcome === "absent").length,
    wireWrites: wireWrites.length,
    wireReads: wireReads.length,
  };
  stampWitnessReport(report, scenarios);
  writeFileSync(join(outDir, "witness-report.json"), JSON.stringify(report, null, 2));
  log(`\nwrote ${join(outDir, "witness-report.json")}`);
  await page.cdp.send("Browser.close").catch(() => {});
  const failed =
    report.result !== "pass" ||
    scenarios.some((row) => row.status !== "pass") ||
    exceptions.length > 0 ||
    consoleErrors.length > 0 ||
    apiFailures.length > 0;
  log(
    `scenarios=${scenarios.length} pass=${scenarios.filter((row) => row.status === "pass").length} ` +
      `exceptions=${exceptions.length} consoleErrors=${consoleErrors.length} apiFailures=${apiFailures.length}`,
  );
  log(
    `waits=${waits.length} writes=${wireWrites.length} reads=${wireReads.length} ` +
      `presses=${savePresses.map((entry) => `${entry.scenario}:${entry.seam}${entry.fallback ? `/${entry.fallback}` : ""}`).join(",")}`,
  );
  log(`witness_exit=${failed ? 1 : 0}`);
  process.exitCode = failed ? 1 : 0;
}

try {
  await main().catch((error) => {
    log(`FATAL ${String(error && error.stack ? error.stack : error)}`);
    log("witness_exit=1");
    process.exitCode = 1;
  });
} finally {
  // The harness calls main() from module scope, so this is the only teardown it has. Nothing else
  // will stop the preview it booted, and a report written inside main() is already on disk here.
  if (witness) await witness.stop();
}
