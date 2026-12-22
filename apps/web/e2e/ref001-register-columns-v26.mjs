#!/usr/bin/env node
/**
 * REF-001 — the Projects register's Customize Columns dialog, witnessed in the running preview.
 *
 * Help v26, Engineering, "To reflect a project" FAQ, printed page 24 of 61 (pages.txt corpus
 * 15636-15643, PDF 286):
 *
 *   "2. From the View menu, select Columns, then select Customize.
 *    3. In the General section of the Available Options column, select Source Project and click
 *       [Add] to move the Source Project field into the Selected Options column.
 *    4. Use the [Up] and [Down] buttons to move the field's position.
 *    5. Click OK. The system responds by displaying the name of the Project ID in the Source
 *       Project field of reflection projects. Note that this field is read-only."
 *
 * `project-register-v26.mjs` and `projects-scenario-e2e.mjs` already witness the register's rows,
 * filters, tree and the populated Source Project cell (SC-13, S17). What none of them could witness
 * is the procedure above, because until this unit the register painted its nine fields
 * unconditionally: there was no Available Options column, no Add button and no position control, so
 * steps 3 and 4 had no counterpart in the product.
 *
 * This harness walks exactly that gap in the shipped bundle: the dialog opens with both option
 * columns, a removal is a draft until OK, the choice survives a reload, the Up buttons move the
 * field Help names, and the moved field stays read-only in its new position. The column set is a
 * client preference (`cubi.projectRegister.columns` in localStorage), so the walk also proves it
 * costs the service no write.
 *
 * It imports nothing but the line-5-owned boot helpers (`witness-boot.mjs`) and the CDP driver
 * already in `preview-e2e.mjs`; neither shared helper is modified by this file.
 *
 * Usage:
 *   CUBI_TESTED_CODE_SHA=<code commit> node e2e/ref001-register-columns-v26.mjs
 */

import { copyFileSync, mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead } from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
let witness = null;
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const evidenceCommitSha = process.env.CUBI_EVIDENCE_COMMIT_SHA || null;
const PROJECT = "preview-rps-01";
const STORAGE_KEY = "cubi.projectRegister.columns";
/** Help's nine register fields, in the order the catalogue paints them before any customization. */
const CATALOGUE = [
  "project_id", "project_name", "source_project", "business_domain",
  "start_date", "date_system", "primary_calendar", "status", "open",
];
const CATALOGUE_HEADERS = [
  "Project ID", "Project Name", "Source Project", "Business Domain", "Start Date",
  "Date System", "Primary Calendar", "Status", "Open",
];

const outDir = join(artifactsDir, "ref001-register-columns-v26");
const evidenceDir = join(
  artifactsDir, "..", "..", "..", "..", "docs", "workspace", "evidence",
  `ref001-register-columns-v26-${new Date().toISOString().slice(0, 10)}`,
);
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const writes = [];
const scenarios = [];
const screenshots = [];
let servedBundle = null;
let recoverPage = async () => {};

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
    await recoverPage();
  }
}

async function capture(page, name) {
  const file = `ref001-register-columns-v26/${name}.png`;
  await page.screenshot(file);
  copyFileSync(join(artifactsDir, file), join(evidenceDir, `${name}.png`));
  screenshots.push(`${name}.png`);
  return file;
}

/**
 * The register as the user sees it: the header text in order, the first row's cell count, the
 * stored preference, and whether the dialog is open. Read in one pass so a scenario judges one
 * repaint instead of racing the register's async Source Project read.
 */
const registerState = `(() => {
  const register = document.querySelector("[data-project-register]");
  if (!register) return null;
  const dialog = register.querySelector("[data-project-columns-dialog]");
  const selectedRows = dialog ? [...dialog.querySelectorAll("[data-project-columns-entry]")] : [];
  const availableRows = dialog ? [...dialog.querySelectorAll("[data-project-columns-available-entry]")] : [];
  return {
    headers: [...register.querySelectorAll("table thead th")].map((th) => (th.textContent || "").trim()),
    rowCells: register.querySelectorAll("tbody tr:first-child td").length,
    rowCount: register.querySelectorAll("[data-project-row]").length,
    count: register.querySelector("[data-project-register-count]")?.textContent?.trim() ?? null,
    control: register.querySelector("[data-project-columns-open]")?.textContent?.trim() ?? null,
    stored: (() => { try { return JSON.parse(localStorage.getItem(${JSON.stringify(STORAGE_KEY)}) ?? "null"); } catch { return "unreadable"; } })(),
    dialog: dialog ? {
      open: dialog.hasAttribute("open") || dialog.open === true,
      heading: (dialog.querySelector("h3")?.textContent || "").trim(),
      headings: [...dialog.querySelectorAll("h4")].map((entry) => (entry.textContent || "").trim()),
      selected: selectedRows.map((row) => ({
        id: row.dataset.projectColumnsEntry,
        position: Number(row.dataset.projectColumnsPosition),
        label: (row.querySelector(".cp-project-columns-name")?.textContent || "").trim(),
        upDisabled: row.querySelector('[data-project-columns-move][data-delta="-1"]')?.disabled ?? null,
        downDisabled: row.querySelector('[data-project-columns-move][data-delta="1"]')?.disabled ?? null,
      })),
      available: availableRows.map((row) => row.dataset.projectColumnsAvailableEntry),
      emptyAvailable: Boolean(dialog.querySelector(".cp-project-columns-empty")),
      note: (dialog.querySelector(".cp-project-columns-note")?.textContent || "").trim(),
    } : null,
  };
})()`;

/** Every Source Project cell in the table, and whether any of them carries a control. */
const sourceCells = `(() => {
  const register = document.querySelector("[data-project-register]");
  if (!register) return null;
  const column = [...register.querySelectorAll("table thead th")].findIndex((th) => /^(Source Project|پروژهٔ مبدأ)$/.test((th.textContent || "").trim()));
  const rows = [...register.querySelectorAll("tbody [data-project-row]")];
  return {
    column,
    cells: rows.map((row) => {
      const cell = row.querySelectorAll("td")[column];
      if (!cell) return { project: row.dataset.projectRow, cell: null };
      return {
        project: row.dataset.projectRow,
        text: (cell.textContent || "").trim(),
        link: cell.querySelector("[data-project-source-link]")?.textContent?.trim() ?? null,
        empty: Boolean(cell.querySelector("[data-project-source-link-empty]")),
        controls: cell.querySelectorAll("input, select, textarea, button, [contenteditable]").length,
      };
    }),
  };
})()`;

/** One click inside the dialog, reported with what the register and the draft looked like after it. */
async function clickRegister(page, selector) {
  const clicked = await page.evaluate(`(() => {
    const element = document.querySelector(${JSON.stringify(selector)});
    if (!element) return "absent";
    if (element.disabled) return "disabled";
    element.click();
    return true;
  })()`);
  assert(clicked === true, `${selector} is ${clicked}`);
  await sleep(280);
}

async function loginAsPlanner(page) {
  await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, "form", "login");
  const hasPersonas = await page.evaluate('Boolean(document.querySelector(".persona"))');
  if (!hasPersonas) {
    await page.evaluate('fetch("/preview/logout", { method: "POST", redirect: "manual" }).then((response) => response.status)', { awaitPromise: true });
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, ".persona", "persona cards after sign out");
  }
  const clicked = await page.evaluate(`(() => {
    const button = [...document.querySelectorAll("form button")].find((item) => (item.textContent || "").trim().startsWith("Planner"));
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, "Planner login button is missing");
  await page.waitForSelector(`[data-project-id="${PROJECT}"]`, "project selection");
  await page.click(`[data-project-id="${PROJECT}"]`);
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows", 60000);
  await sleep(900);
}

async function openMenu(page, key, selector, label) {
  await page.evaluate('(() => { const menu = document.querySelector("[data-context-menu-portal]"); menu?.remove(); return true; })()');
  const clicked = await page.evaluate(`(() => {
    const buttons = [...document.querySelectorAll('[data-menu="${key}"]')];
    const button = buttons.find((entry) => entry.getClientRects().length > 0) ?? buttons[0];
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, `${key} menu button is missing`);
  await page.waitForSelector(selector, label, 20000);
  await page.waitFor(
    `Boolean(document.querySelector("[data-project-register-count]")) && document.querySelectorAll("[data-project-row]").length > 0`,
    "project register rows",
    20000,
  );
  await sleep(500);
}

/** Bring the workspace to a locale through the page's own control, the way a user does. */
async function setLanguage(page, locale) {
  const current = await page.evaluate('document.querySelector("[data-workspace-language]")?.value ?? null');
  if (current === locale) {
    await page.waitFor(`document.documentElement.lang === ${JSON.stringify(locale)}`, `${locale} language`, 30000);
    return;
  }
  const armed = await page.evaluate(`(() => {
    const control = document.querySelector("select[data-workspace-language]") ?? document.querySelector("[data-workspace-language]");
    if (!control) return "absent";
    control.value = ${JSON.stringify(locale)};
    if (control.value !== ${JSON.stringify(locale)}) return "unoffered";
    setTimeout(() => control.dispatchEvent(new Event("change", { bubbles: true })), 0);
    return "queued";
  })()`);
  assert(armed === "queued", `the language control ${armed}`);
  await page.waitFor(`document.documentElement.lang === ${JSON.stringify(locale)}`, `${locale} language`, 180000);
  await sleep(700);
}

function writeReport() {
  const report = {
    contract: "cubi-ref001-register-columns-v26.v1",
    help: "G57535-02 v26 pages.txt corpus 15636-15643 (printed p.24 of 61, PDF 286)",
    clause: "The register's fields are a user choice between Available and Selected Options, and the Source Project field stays read-only whatever its position",
    baseUrl,
    project: PROJECT,
    storageKey: STORAGE_KEY,
    catalogue: CATALOGUE,
    gitHead: gitHead(),
    testedCodeSha,
    evidenceCommitSha,
    capturedAt: new Date().toISOString(),
    servedBundle,
    scenarios,
    screenshots,
    exceptions,
    consoleErrors,
    apiFailures,
    writes,
  };
  stampWitnessReport(report, scenarios);
  writeFileSync(join(outDir, "report.json"), `${JSON.stringify(report, null, 2)}\n`);
  writeFileSync(join(evidenceDir, "ref001-register-columns-report.json"), `${JSON.stringify(report, null, 2)}\n`);
  const failed = scenarios.filter((entry) => entry.status !== "pass").length;
  log(`\nreport: ${scenarios.length - failed}/${scenarios.length} scenarios passed -> ${join(outDir, "report.json")}`);
}

async function main() {
  witness = await ensurePreview(baseUrl, log);
  baseUrl = witness.baseUrl;
  const health = await waitForHttp(`${baseUrl}/preview/health`, 40000);
  if (!(health.status === "ok" || health.status === 200)) throw new Error(`preview health ${JSON.stringify(health).slice(0, 200)}`);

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
    const request = params.request ?? {};
    if (!["POST", "PUT", "PATCH"].includes(request.method)) return;
    if (!/\/api\//.test(request.url ?? "")) return;
    writes.push({ method: request.method, url: request.url, requestId: params.requestId, post: (request.postData ?? "").slice(0, 400) });
  });
  page.cdp.on("Network.responseReceived", (params) => {
    const response = params.response ?? {};
    if (response.status < 400 || !/\/api\//.test(response.url ?? "")) return;
    apiFailures.push({ url: response.url, status: response.status });
  });

  recoverPage = async () => {
    await page.evaluate(`(() => {
      document.querySelectorAll("dialog[open]").forEach((element) => { try { element.close(); } catch { element.removeAttribute("open"); } });
      return true;
    })()`);
    await sleep(300);
  };

  try {
    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await sleep(400);
    await loginAsPlanner(page);
    await openMenu(page, "project", "[data-project-register]", "projects register");

    const first = await page.evaluate(registerState);
    assert(first, "the projects register never painted");

    // Hash the bundle the page actually loaded, so the artifact names the code it saw.
    const started = await page.evaluate(`(() => {
      window.__cpBundleDigest = null;
      const script = document.querySelector('script[src*="main.bundle"]');
      if (!script) return false;
      const requested = new URL(script.getAttribute("src"), location.href).href;
      fetch(requested).then((response) => response.arrayBuffer().then(async (buffer) => {
        const digest = await crypto.subtle.digest("SHA-256", buffer);
        window.__cpBundleDigest = {
          src: script.getAttribute("src"),
          bytes: buffer.byteLength,
          sha256: [...new Uint8Array(digest)].map((byte) => byte.toString(16).padStart(2, "0")).join(""),
        };
      })).catch((error) => { window.__cpBundleDigest = { error: String(error) }; });
      return true;
    })()`);
    assert(started, "the page did not load a main bundle script tag");
    await page.waitFor('Boolean(window.__cpBundleDigest)', "served bundle hashed", 120000);
    servedBundle = await page.evaluate('window.__cpBundleDigest');
    assert(servedBundle?.sha256, "the served bundle could not be hashed from the page");

    await scenario("01", "the register opens on the catalogue's nine fields with nothing stored", async () => {
      assert(JSON.stringify(first.headers) === JSON.stringify(CATALOGUE_HEADERS), `headers are ${JSON.stringify(first.headers)}`);
      assert(first.rowCells === 9, `the first row has ${first.rowCells} cells against 9 headers`);
      assert(first.stored === null, `a fresh profile already stores ${JSON.stringify(first.stored)}`);
      assert(/Customize Columns|سفارشی‌سازی ستون‌ها/.test(first.control ?? ""), `the control reads ${JSON.stringify(first.control)}`);
      await capture(page, "01-default-register");
      return { headers: first.headers, rowCount: first.rowCount, control: first.control };
    });

    await scenario("02", "step 2: Customize answers with Available Options and Selected Options", async () => {
      await clickRegister(page, "[data-project-columns-open]");
      const opened = await page.evaluate(registerState);
      assert(opened.dialog?.open === true, `the dialog did not open: ${JSON.stringify(opened).slice(0, 200)}`);
      assert(opened.dialog.selected.length === 9, `Selected Options lists ${opened.dialog.selected.length} fields`);
      assert(
        JSON.stringify(opened.dialog.selected.map((row) => row.position)) === JSON.stringify([1, 2, 3, 4, 5, 6, 7, 8, 9]),
        `positions read ${JSON.stringify(opened.dialog.selected.map((row) => row.position))}`,
      );
      assert(opened.dialog.selected[0].upDisabled === true, "the first row's Up button is live");
      assert(opened.dialog.selected.at(-1).downDisabled === true, "the last row's Down button is live");
      assert(opened.dialog.available.length === 0 && opened.dialog.emptyAvailable === true, `Available holds ${JSON.stringify(opened.dialog.available)}`);
      // The draft is a draft: opening the window cannot restyle the table behind it.
      assert(JSON.stringify(opened.headers) === JSON.stringify(CATALOGUE_HEADERS), `the table moved under the dialog: ${JSON.stringify(opened.headers)}`);
      await capture(page, "02-columns-dialog");
      return { selected: opened.dialog.selected.map((row) => row.id), available: opened.dialog.available };
    });

    await scenario("03", "steps 3-5: a removal is a draft until OK, and OK is what redraws the register", async () => {
      await clickRegister(page, '[data-project-columns-remove="business_domain"]');
      const drafted = await page.evaluate(registerState);
      assert(drafted.dialog.selected.length === 8, `the draft still lists ${drafted.dialog.selected.length} fields`);
      assert(drafted.dialog.available.includes("business_domain"), "the field never reached Available Options");
      assert(JSON.stringify(drafted.headers) === JSON.stringify(CATALOGUE_HEADERS), "the draft reached the table before OK");
      await capture(page, "03-draft-not-committed");

      await clickRegister(page, "[data-project-columns-ok]");
      const ok = await page.evaluate(registerState);
      assert(JSON.stringify(ok.headers) === JSON.stringify(CATALOGUE_HEADERS.filter((header) => header !== "Business Domain")), `OK painted ${JSON.stringify(ok.headers)}`);
      assert(ok.rowCells === 8, `the rows kept ${ok.rowCells} cells after the column left`);
      assert(ok.stored?.includes("business_domain") === false, `OK stored ${JSON.stringify(ok.stored)}`);
      assert(ok.dialog === null || ok.dialog.open !== true, "the dialog stayed open after OK");
      await capture(page, "04-after-ok");
      return { headers: ok.headers, stored: ok.stored };
    });

    await scenario("04", "step 5 outlives the visit: a reload paints the stored layout", async () => {
      await page.navigate(`${baseUrl}/app?view=live`, "#cp-activity-grid tbody tr[data-activity-id]", "workspace after reload");
      await sleep(900);
      await openMenu(page, "project", "[data-project-register]", "projects register after reload");
      const reloaded = await page.evaluate(registerState);
      assert(JSON.stringify(reloaded.headers) === JSON.stringify(CATALOGUE_HEADERS.filter((header) => header !== "Business Domain")), `reload painted ${JSON.stringify(reloaded.headers)}`);
      assert(JSON.stringify(reloaded.stored) === JSON.stringify(CATALOGUE.filter((id) => id !== "business_domain")), `storage reads ${JSON.stringify(reloaded.stored)}`);
      await capture(page, "05-after-reload");
      return { headers: reloaded.headers, stored: reloaded.stored };
    });

    await scenario("05", "step 3: Available Options hands the field back to the register", async () => {
      await clickRegister(page, "[data-project-columns-open]");
      const opened = await page.evaluate(registerState);
      assert(opened.dialog.available.includes("business_domain"), `Available reads ${JSON.stringify(opened.dialog.available)}`);
      await clickRegister(page, '[data-project-columns-add="business_domain"]');
      const drafted = await page.evaluate(registerState);
      assert(drafted.dialog.selected.length === 9, `the draft lists ${drafted.dialog.selected.length} fields after Add`);
      assert(drafted.dialog.selected.at(-1).id === "business_domain", "Add did not put the field at the end of Selected Options");
      await clickRegister(page, "[data-project-columns-ok]");
      const back = await page.evaluate(registerState);
      assert(back.headers.length === 9, `the register shows ${JSON.stringify(back.headers)}`);
      assert(back.headers.at(-1) === "Business Domain", `Add landed it at ${JSON.stringify(back.headers)}`);
      assert(back.rowCells === 9, `the rows show ${back.rowCells} cells`);
      await capture(page, "06-added-back");
      return { headers: back.headers, stored: back.stored };
    });

    await scenario("06", "step 4: the Up button moves Source Project one place, and it stays read-only where it lands", async () => {
      await clickRegister(page, "[data-project-columns-open]");
      const before = await page.evaluate(registerState);
      const from = before.dialog.selected.find((row) => row.id === "source_project")?.position ?? null;
      assert(typeof from === "number", `Source Project is not in the selection: ${JSON.stringify(before.dialog.selected)}`);

      await clickRegister(page, '[data-project-columns-move="source_project"][data-delta="-1"]');
      const drafted = await page.evaluate(registerState);
      const moved = drafted.dialog.selected.find((row) => row.id === "source_project");
      // Help's step 4 is one position per press, and the dialog prints the position it moved to.
      assert(moved?.position === from - 1, `one Up click took it from ${from} to ${JSON.stringify(moved)}`);
      assert(/read-only|فقط‌خواندنی/.test(drafted.dialog.note ?? ""), `the dialog note reads ${JSON.stringify(drafted.dialog.note)?.slice(0, 160)}`);
      await clickRegister(page, "[data-project-columns-ok]");
      const ok = await page.evaluate(registerState);
      assert(ok.headers[moved.position - 1] === "Source Project", `Source Project landed in ${JSON.stringify(ok.headers)}`);
      assert(ok.rowCells === 9, `the rows show ${ok.rowCells} cells`);
      // Moving a field reorders the header; it cannot add or drop one.
      assert(JSON.stringify([...ok.headers].sort()) === JSON.stringify([...CATALOGUE_HEADERS].sort()), `the move changed the field set: ${JSON.stringify(ok.headers)}`);

      const cells = await page.evaluate(sourceCells);
      assert(cells.column === moved.position - 1, `the header scan puts Source Project at ${cells.column}, the dialog said ${moved.position}`);
      assert(cells.cells.length > 0 && cells.cells.every((cell) => cell.controls === 0), `a control entered the read-only cell: ${JSON.stringify(cells.cells).slice(0, 300)}`);
      await capture(page, "07-moved-readonly");

      // A dead arrow stays dead: the first row cannot be moved above itself, and Cancel discards.
      await clickRegister(page, "[data-project-columns-open]");
      const edge = await page.evaluate(registerState);
      assert(edge.dialog.selected[0].upDisabled === true, "the edge Up button is live");
      await clickRegister(page, '[data-project-columns-remove="status"]');
      await clickRegister(page, "[data-project-columns-cancel]");
      const cancelled = await page.evaluate(registerState);
      assert(JSON.stringify(cancelled.headers) === JSON.stringify(ok.headers), "Cancel redrew the table");
      assert(JSON.stringify(cancelled.stored) === JSON.stringify(ok.stored), `Cancel stored ${JSON.stringify(cancelled.stored)}`);
      await capture(page, "08-cancel-kept-order");
      return { from, to: moved.position, headers: ok.headers, rows: cells.cells.length, stored: cancelled.stored };
    });

    await scenario("07", "the same dialog answers in Persian, and the field set is restored through the dialog", async () => {
      await setLanguage(page, "fa");
      await openMenu(page, "project", "[data-project-register]", "projects register in Persian");
      const fa = await page.evaluate(registerState);
      // The same nine fields, in the order the previous scenario left them, now named in Persian.
      assert(fa.headers.length === 9, `the Persian register shows ${JSON.stringify(fa.headers)}`);
      assert(fa.headers[1] === "پروژهٔ مبدأ", `the moved column did not come back Persian: ${JSON.stringify(fa.headers)}`);
      assert(!fa.headers.some((header) => /Project|Business|Date|Status|Open/.test(header)), `English headers survived: ${JSON.stringify(fa.headers)}`);

      await clickRegister(page, "[data-project-columns-open]");
      const opened = await page.evaluate(registerState);
      assert(/سفارشی‌کردن ستون‌های پروژه/.test(opened.dialog.heading ?? ""), `the heading reads ${JSON.stringify(opened.dialog.heading)}`);
      assert(opened.dialog.headings.some((heading) => /گزینه‌های موجود/.test(heading)) && opened.dialog.headings.some((heading) => /گزینه‌های انتخاب‌شده/.test(heading)),
        `the two option columns read ${JSON.stringify(opened.dialog.headings)}`);
      assert(opened.dialog.selected.some((row) => /پروژهٔ مبدأ/.test(row.label)), `the selected labels read ${JSON.stringify(opened.dialog.selected.map((row) => row.label))}`);
      await capture(page, "09-fa-dialog");

      await clickRegister(page, '[data-project-columns-remove="source_project"]');
      const drafted = await page.evaluate(registerState);
      assert(drafted.dialog.selected.every((row) => row.id !== "source_project"), "the Persian draft kept the field");
      assert(drafted.dialog.available.includes("source_project"), "the Persian Available column never received it");
      await clickRegister(page, "[data-project-columns-ok]");
      const removed = await page.evaluate(registerState);
      assert(removed.headers.length === 8, `Persian OK painted ${JSON.stringify(removed.headers)}`);
      assert(removed.rowCells === 8, `the Persian rows kept ${removed.rowCells} cells`);

      // Put the nine fields back so the profile is left the way a visitor expects: the same set,
      // in the order this walk chose, which is the point of the dialog.
      await clickRegister(page, "[data-project-columns-open]");
      await clickRegister(page, '[data-project-columns-add="source_project"]');
      await clickRegister(page, "[data-project-columns-ok]");
      const restored = await page.evaluate(registerState);
      assert(JSON.stringify([...restored.stored].sort()) === JSON.stringify([...CATALOGUE].sort()), `the walk left ${JSON.stringify(restored.stored)}`);
      await setLanguage(page, "en");
      await capture(page, "10-restored");
      return {
        headings: opened.dialog.headings,
        headersAfterRestore: restored.headers,
        stored: restored.stored,
      };
    });

    // The hygiene walk is its own scenario, so a red product assertion above cannot be read as
    // "the run never checked the page for damage" and the tallies land beside the scenarios that
    // produced them.
    await scenario("08", "the walk leaves no server fault, no exception, no console error and no write", async () => {
      const faults = apiFailures.filter((entry) => entry.status >= 500);
      assert(faults.length === 0, `server faults: ${JSON.stringify(faults).slice(0, 300)}`);
      assert(exceptions.length === 0, `page exceptions: ${JSON.stringify(exceptions).slice(0, 400)}`);
      const unexpected = consoleErrors.filter((entry) => !/40[0-9]|Failed to load resource/i.test(entry.text ?? entry ?? ""));
      assert(unexpected.length === 0, `console errors: ${JSON.stringify(unexpected).slice(0, 400)}`);
      // The column set is a client preference: the only write this walk may cause is the project open.
      const serverWrites = writes.filter((entry) => !/\/api\/projects\/[^/]+\/open$/.test(entry.url));
      assert(serverWrites.length === 0, `the columns walk wrote server state: ${JSON.stringify(serverWrites.map((entry) => entry.url)).slice(0, 400)}`);
      return {
        writes: writes.map((entry) => entry.url.replace(baseUrl, "")),
        apiFailures: apiFailures.map((entry) => `${entry.status} ${entry.url.replace(baseUrl, "")}`),
        exceptions: exceptions.length,
        consoleErrors: consoleErrors.length,
      };
    });

    const failed = scenarios.filter((entry) => entry.status === "fail");
    if (failed.length) {
      process.exitCode = 1;
      log(`\n${scenarios.length - failed.length}/${scenarios.length} ref001-columns scenarios passed, ${failed.length} failed: ${failed.map((entry) => entry.id).join(", ")}`);
    } else {
      log(`\nAll ${scenarios.length} ref001-columns scenarios passed`);
    }
  } catch (error) {
    exceptions.push(String(error && error.stack ? error.stack : error));
    scenarios.push({ id: "ref001-columns-aborted", name: "the run reaches its teardown without throwing",
      status: "fail", at: new Date().toISOString(), error: String(error && error.message ? error.message : error) });
    process.exitCode = 1;
  } finally {
    if (witness) await witness.stop();
    writeReport();
    await chrome.stop();
  }
}

await main();
