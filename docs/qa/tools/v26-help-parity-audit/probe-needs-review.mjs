#!/usr/bin/env node
/*
 * Needs-review attribution probe (stages 45-53).
 *
 * Seven v26 specs reproduce a failure in isolation, and the suite report does not call one of them
 * product or test-side without evidence for the distinction. Four of them turn on a question that is
 * answerable from the runtime and not from the source:
 *
 *   activity-trace-logic-v26   "the stored SS+5d edge label is missing" - is the label Persian
 *                              ("SS+5ر", i.e. the unpinned-locale class) or is the lag dropped?
 *   activity-network-v26       "edge REL-RPS-100 has no visible point" - every elementFromPoint
 *                              sample answers <DETAILS>. Which details, does it really cover the
 *                              edge, and does a genuine right-click at that point reach the edge?
 *   progress-history-v26       scenario 03 cannot find the progress form after scenario 02 submitted
 *                              one - is the form gone (product) or does the scenario need to
 *                              re-select the activity (test)?
 *   documents-binary-v26       no file lands in the download directory - is there no download
 *                              control/href (product) or does headless Chrome not honour the
 *                              behaviour the spec sets (harness)?
 *   workspace-responsive-v26   "1280x720 should not need a workspace scroller" - #workspace is
 *                              overflow:auto at every size, so which element ends up below its
 *                              bottom edge, and does the same shell stop scrolling once the
 *                              viewport grows (phase `responsive`)?
 *
 * Reads are DOM reads. The only writes this probe performs are the ones the specs already perform
 * against the ephemeral local preview database (one progress update), plus a synthetic blob-URL
 * anchor click in phase `documents` that never touches application data: it exists to isolate the
 * browser's download behaviour from the product's download code. Nothing is asserted.
 *
 * Usage:
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4761 node probe-needs-review.mjs
 *   WHAT=trace,network CUBI_PREVIEW_URL=... node probe-needs-review.mjs
 *   WHAT values: locale, trace, network, progress, documents, responsive.
 */
import { mkdirSync, readFileSync, readdirSync, writeFileSync, existsSync } from "node:fs";
import { createHash } from "node:crypto";
import { dirname, join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { fileURLToPath } from "node:url";
import { Cdp, Page, launchChrome, waitForHttp, gitHead } from "../../../../apps/web/e2e/preview-e2e.mjs";

const baseUrl = process.env.CUBI_PREVIEW_URL || "http://127.0.0.1:4207";
const HERE = dirname(fileURLToPath(import.meta.url));
const STAGE = process.env.STAGE_DIR || "stage46";
const OUT = join(HERE, "..", "..", "..", "..", "apps", "web", "e2e", "artifacts", STAGE);
const DOWNLOADS = join(OUT, "downloads");
mkdirSync(DOWNLOADS, { recursive: true });
const WHAT = (process.env.WHAT || "locale,trace,network,progress,documents").split(",").map((s) => s.trim());
const log = (m) => process.stdout.write(`${m}\n`);
const record = {
  contract: "cubi-needs-review-attribution.v1",
  baseUrl,
  gitHead: gitHead(),
  testedCodeSha: process.env.CUBI_TESTED_CODE_SHA || gitHead(),
  at: new Date().toISOString(),
  phases: WHAT,
  steps: [],
};
const flush = () => writeFileSync(join(OUT, "needs-review.json"), `${JSON.stringify(record, null, 2)}\n`);
const step = (name, value) => {
  record.steps.push({ name, at: new Date().toISOString(), ...value });
  flush();
  log(`  ${name}: ${JSON.stringify(value).slice(0, 500)}`);
};

/** Every browser block below returns a JSON string, so one helper covers all reads. */
async function read(page, name, body) {
  // A body that is one expression becomes `return <expr>`; a statement body already returns.
  const script = /^\s*JSON\.stringify\(/.test(body)
    ? `(() => { return ${body.trim()}; })()`
    : `(() => { ${body} })()`;
  try {
    const value = await page.evaluate(script);
    const parsed = typeof value === "string" ? JSON.parse(value) : value;
    step(name, parsed);
    return parsed;
  } catch (error) {
    writeFileSync(join(OUT, `failed-eval-${name}.js`), `${script}\n`);
    step(name, { probeError: String(error?.message ?? error).slice(0, 400), scriptSaved: `failed-eval-${name}.js` });
    return { probeError: String(error?.message ?? error) };
  }
}

function cdpHooks(page, sink) {
  page.cdp.on("Runtime.exceptionThrown", (p) =>
    sink.exceptions.push(p.exceptionDetails?.exception?.description ?? p.exceptionDetails?.text ?? "exception"));
  page.cdp.on("Network.requestWillBeSent", (p) => {
    const m = p.request?.method ?? "GET";
    const u = p.request?.url ?? "";
    if (m !== "GET" && u.includes("/api/")) sink.writes.push(`${m} ${u}`);
  });
  for (const method of ["Page.downloadWillBegin", "Page.downloadProgress", "Browser.downloadWillBegin", "Browser.downloadProgress"]) {
    page.cdp.on(method, (p) => sink.downloads.push({ via: method, ...p }));
  }
}

async function openMenuCommand(page, command) {
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyDown", key: "Escape", code: "Escape", windowsVirtualKeyCode: 27, nativeVirtualKeyCode: 27 }).catch(() => {});
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyUp", key: "Escape", code: "Escape", windowsVirtualKeyCode: 27, nativeVirtualKeyCode: 27 }).catch(() => {});
  await sleep(250);
  await page.evaluate(`(() => {
    const trigger = document.querySelector('[data-desktop-menu="view"]');
    if (trigger) trigger.click();
    return Boolean(trigger);
  })()`);
  await sleep(500);
  const clicked = await page.evaluate(`(() => {
    const item = [...document.querySelectorAll('[data-desktop-command="${command}"]')].find((e) => e.getClientRects().length > 0);
    if (item) item.click();
    return Boolean(item);
  })()`);
  if (!clicked) {
    // Record what the open menu did offer, so a missing command is evidence and not a guess.
    await read(page, `menu_inventory_for_${command.replace(/\W+/g, "_")}`, `
      JSON.stringify({
        visibleCommands: [...document.querySelectorAll("[data-desktop-command]")]
          .filter((e) => e.getClientRects().length > 0)
          .map((e) => e.getAttribute("data-desktop-command")).slice(0, 40),
      })`);
  }
  await sleep(1700);
  return clicked;
}

/** Click an <a download> the page itself created and watch the filesystem. */
async function blobDownloadAttempt(page, tag) {
  const created = await page.evaluate(`(() => {
    if (typeof URL.createObjectURL !== "function") return "URL.createObjectURL missing";
    const blob = new Blob([${JSON.stringify(`${tag} probe payload`)}], { type: "text/plain" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = "${tag}.txt";
    anchor.rel = "noopener";
    document.body.append(anchor);
    anchor.click();
    anchor.remove();
    return "clicked:" + anchor.download;
  })()`);
  const deadline = Date.now() + 6000;
  let files = [];
  while (Date.now() < deadline) {
    files = readdirSync(DOWNLOADS).filter((entry) => !entry.endsWith(".crdownload"));
    if (files.includes(`${tag}.txt`)) break;
    await sleep(200);
  }
  return { created, landed: files.includes(`${tag}.txt`), dir: files };
}

/** Mirrors the specs' login helper so a phase can be measured under the role that uses it. */
async function loginAs(page, label) {
  await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
  const hasPersonas = await page.evaluate('Boolean(document.querySelector(".persona"))');
  if (!hasPersonas) {
    await page.evaluate(`fetch("/preview/logout", { method: "POST", redirect: "manual" }).then((r) => r.status)`, { awaitPromise: true }).catch(() => null);
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, ".persona", "persona cards after sign out");
  }
  const clicked = await page.evaluate(`(() => {
    const wanted = ${JSON.stringify(label)}.toLowerCase();
    const buttons = [...document.querySelectorAll("form button")];
    const hit = buttons.find((i) => (i.textContent || "").trim().toLowerCase().startsWith(wanted))
      ?? buttons.find((i) => (i.textContent || "").toLowerCase().includes(wanted))
      ?? null;
    if (hit) hit.click();
    return hit ? (hit.textContent || "").trim().slice(0, 40) : null;
  })()`);
  step("login_button_text", {
    label,
    found: clicked,
    buttons: JSON.parse(await page.evaluate(`(() => JSON.stringify([...document.querySelectorAll("form button")].map((b) => (b.textContent || "").trim().slice(0, 34)).slice(0, 8)))()`)),
  });
  if (!clicked) return false;
  await page.waitForSelector('[data-project-id="preview-rps-01"]', "project selection").catch(() => null);
  await page.click('[data-project-id="preview-rps-01"]').catch(() => null);
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows").catch(() => null);
  await sleep(1400);
  await page.evaluate(`(() => {
    const select = document.querySelector("[data-workspace-language]");
    if (!select) return false;
    select.value = "en";
    select.dispatchEvent(new Event("change", { bubbles: true }));
    return true;
  })()`);
  await sleep(1000);
  return true;
}

async function main() {
  const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);
  if (!(health.status === "ok" || health.status === 200)) throw new Error(`preview health ${health.status}`);
  const chrome = await launchChrome();
  const page = new Page(chrome.cdp);
  await page.initialize();
  const sink = { exceptions: [], writes: [], downloads: [] };
  cdpHooks(page, sink);

  /* Which CDP download channel does this Chrome accept on a page-target session? */
  const downloadSetup = { page: null, browser: null };
  downloadSetup.page = await page.cdp
    .send("Page.setDownloadBehavior", { behavior: "allow", downloadPath: DOWNLOADS })
    .then((r) => ({ ok: true, result: r ?? {} }))
    .catch((e) => ({ ok: false, error: String(e?.message ?? e) }));
  downloadSetup.browserViaPageSession = await page.cdp
    .send("Browser.setDownloadBehavior", { behavior: "allow", downloadPath: DOWNLOADS, eventsEnabled: true })
    .then((r) => ({ ok: true, result: r ?? {} }))
    .catch((e) => ({ ok: false, error: String(e?.message ?? e) }));
  step("download_channel_probe_setup", downloadSetup);

  /* --- login as planner, pin English through the in-app selector --- */
  await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
  await page.evaluate(`(() => {
    const button = [...document.querySelectorAll("form button")].find((i) => (i.textContent || "").trim().startsWith("Planner"));
    if (button) button.click();
    return Boolean(button);
  })()`);
  await page.waitForSelector('[data-project-id="preview-rps-01"]', "project selection");
  await page.click('[data-project-id="preview-rps-01"]');
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows");
  await sleep(1200);
  await page.evaluate(`(() => {
    const select = document.querySelector("[data-workspace-language]");
    if (!select) return false;
    select.value = "en";
    select.dispatchEvent(new Event("change", { bubbles: true }));
    return true;
  })()`);
  await sleep(1200);

  if (WHAT.includes("locale")) {
    await read(page, "locale_after_setLanguage", `
      JSON.stringify({
        htmlLang: document.documentElement.lang || "",
        dir: document.documentElement.dir || "",
        selectValue: document.querySelector("[data-workspace-language]")?.value ?? null,
        viewMenuLabel: document.querySelector('[data-desktop-menu="view"]')?.textContent?.trim() ?? null,
        gridHeaders: [...document.querySelectorAll("#cp-activity-grid thead th")].map((h) => h.textContent.trim()).slice(0, 6),
      })`);
  }

  /* --- Trace Logic: the A170 edge label, verbatim, under both locales --- */
  if (WHAT.includes("trace")) {
    // The pane describes the selection, so the probe selects A130 the way the spec does.
    await page.evaluate(`(() => {
      const row = document.querySelector('#cp-activity-grid tbody tr[data-activity-id="A130"]');
      if (row) { row.scrollIntoView({ block: "center" }); row.click(); }
      return Boolean(row);
    })()`);
    await sleep(900);
    const clicked = await openMenuCommand(page, "view.bottom-trace");
    step("trace_open", { menuCommand: "view.bottom-trace", clicked });
    await page.waitForSelector("[data-trace-logic]", "Trace Logic", 12000).catch((e) => log(`  trace pane: ${e.message}`));
    const traceRead = `
      const section = document.querySelector("[data-trace-logic]");
      const groups = [...(section?.querySelectorAll(".cp-trace-group") ?? [])].map((group) => ({
        title: (group.querySelector("h3")?.textContent ?? "").replace(/\\s+/g, " ").trim(),
        rows: [...group.querySelectorAll(".cp-trace-row")].map((row) => {
          const edge = row.querySelector(".cp-trace-edge");
          const text = (edge?.textContent ?? "").trim();
          return {
            id: row.getAttribute("data-trace-activity-id"),
            edge: text,
            edgeCodePoints: [...text].map((c) => c.codePointAt(0)),
            title: row.getAttribute("title") ?? "",
            level: Number(row.querySelector(".cp-trace-level")?.textContent || 0),
          };
        }),
      }));
      return JSON.stringify({
        menuClicked: ${JSON.stringify(String(clicked))},
        present: Boolean(section),
        htmlLang: document.documentElement.lang || "",
        sectionText: (section?.textContent ?? "").replace(/\\s+/g, " ").trim().slice(0, 200),
        groupCount: groups.length,
        groups,
      })`;
    await read(page, "trace_rows_en", traceRead);
    // Same pane under the unpinned (Persian) default, which is the class the suite report names.
    await page.evaluate(`(() => {
      const select = document.querySelector("[data-workspace-language]");
      if (!select) return false;
      select.value = "fa";
      select.dispatchEvent(new Event("change", { bubbles: true }));
      return true;
    })()`);
    await sleep(1600);
    await read(page, "trace_rows_fa", traceRead);
    await page.evaluate(`(() => {
      const select = document.querySelector("[data-workspace-language]");
      if (!select) return false;
      select.value = "en";
      select.dispatchEvent(new Event("change", { bubbles: true }));
      return true;
    })()`);
    await sleep(1200);
  }

  /* --- Network: what actually sits on top of the edge hit path, and what a real right-click meets --- */
  if (WHAT.includes("network")) {
    const clicked = await openMenuCommand(page, "view.top-network");
    step("network_open", { menuCommand: "view.top-network", clicked });
    await read(page, "network_edge_hit", `
      const id = "REL-RPS-100";
      const target = document.querySelector('[data-network-edge-hit="' + id + '"]');
      if (!target) return JSON.stringify({ present: false, edges: document.querySelectorAll("[data-network-edge-hit]").length });
      target.scrollIntoView({ block: "center", inline: "center" });
      let length = 0;
      try { length = target.getTotalLength(); } catch { return JSON.stringify({ present: true, error: "no getTotalLength" }); }
      const matrix = target.getScreenCTM();
      const svg = document.querySelector("[data-network-view] .cp-network-svg");
      const sr = svg?.getBoundingClientRect?.();
      const hostRect = svg?.closest("[data-network-view]")?.getBoundingClientRect?.();
      const ownerChain = [];
      let anc = target.parentElement;
      while (anc && anc !== document.body) {
        ownerChain.push(anc.tagName.toLowerCase() + (anc.getAttribute("class") ? "." + anc.getAttribute("class").split(" ")[0] : "") + (anc.getAttribute("data-network-relationship-id") ? "[rel=" + anc.getAttribute("data-network-relationship-id") + "]" : ""));
        anc = anc.parentElement;
      }
      const samples = [];
      for (const fraction of [0.5, 0.4, 0.6, 0.3, 0.7, 0.2, 0.8, 0.1, 0.9]) {
        const local = target.getPointAtLength(length * fraction);
        const x = Math.round(local.x * matrix.a + local.y * matrix.c + matrix.e);
        const y = Math.round(local.x * matrix.b + local.y * matrix.d + matrix.f);
        const hit = document.elementFromPoint(x, y);
        const details = hit?.closest?.("details");
        const dr = details?.getBoundingClientRect?.();
        samples.push({
          fraction,
          x,
          y,
          inViewport: x >= 1 && y >= 1 && x < innerWidth - 1 && y < innerHeight - 1,
          hitTag: hit?.tagName ?? "none",
          hitClass: hit?.getAttribute?.("class") ?? "",
          hitEdgeId: hit?.getAttribute?.("data-network-edge-hit") ?? "",
          relationshipOwner: hit?.closest?.("[data-network-relationship-id]")?.getAttribute("data-network-relationship-id") ?? "",
          hitIsPathAncestor: Boolean(hit && (hit === target || target.contains(hit) === false && hit.contains(target))),
          hitPointerEvents: hit ? getComputedStyle(hit).pointerEvents : "",
          detailsClass: details?.getAttribute("class") ?? "",
          detailsSummary: (details?.querySelector("summary")?.textContent ?? "").replace(/\\s+/g, " ").trim().slice(0, 40),
          detailsContainsSvg: Boolean(details && svg && details.contains(svg)),
          detailsOpen: details ? String(details.open) : "",
          detailsRect: dr ? [Math.round(dr.left), Math.round(dr.top), Math.round(dr.right), Math.round(dr.bottom)] : null,
        });
      }
      return JSON.stringify({
        present: true,
        edges: document.querySelectorAll("[data-network-edge-hit]").length,
        viewport: [innerWidth, innerHeight],
        svgRect: sr ? [Math.round(sr.left), Math.round(sr.top), Math.round(sr.right), Math.round(sr.bottom)] : null,
        viewRect: hostRect ? [Math.round(hostRect.left), Math.round(hostRect.top), Math.round(hostRect.right), Math.round(hostRect.bottom)] : null,
        targetChain: ownerChain.slice(0, 6),
        targetPointerEvents: getComputedStyle(target).pointerEvents,
        targetStrokeWidth: target.getAttribute("stroke-width") ?? getComputedStyle(target).strokeWidth,
        reachableSamples: samples.filter((s) => s.relationshipOwner === id).length,
        samples,
      });`);

    /* A genuine right-click, at the sample the edge sweep says is closest to the middle. */
    const best = record.steps.find((s) => s.name === "network_edge_hit")?.samples?.find((s) => s.inViewport) ?? null;
    if (best) {
      await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseMoved", x: best.x, y: best.y, button: "none", buttons: 0 });
      await page.cdp.send("Input.dispatchMouseEvent", { type: "mousePressed", x: best.x, y: best.y, button: "right", buttons: 2, clickCount: 1 });
      await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseReleased", x: best.x, y: best.y, button: "right", buttons: 0, clickCount: 1 });
      await sleep(600);
      await read(page, "network_real_rightclick", `
        const menu = document.querySelector(".cp-context-menu");
        return JSON.stringify({
          sample: { x: ${best.x}, y: ${best.y}, hitTag: ${JSON.stringify(best.hitTag)}, relationshipOwner: ${JSON.stringify(best.relationshipOwner)} },
          menuPresent: Boolean(menu),
          menuLabel: menu?.getAttribute("aria-label") ?? null,
          commands: [...(menu?.querySelectorAll("[data-activity-menu-command]") ?? [])].map((i) => i.getAttribute("data-activity-menu-command")),
          labels: [...(menu?.querySelectorAll("[data-activity-menu-command]") ?? [])].map((i) => (i.textContent || "").trim()).slice(0, 8),
        })`);
      await page.cdp.send("Input.dispatchKeyEvent", { type: "keyDown", key: "Escape", code: "Escape", windowsVirtualKeyCode: 27, nativeVirtualKeyCode: 27 });
      await page.cdp.send("Input.dispatchKeyEvent", { type: "keyUp", key: "Escape", code: "Escape", windowsVirtualKeyCode: 27, nativeVirtualKeyCode: 27 });
      await sleep(300);
    }
  }

  /* --- Progress: does the form survive a submitted update? --- */
  if (WHAT.includes("progress")) {
    await page.evaluate(`(() => {
      const buttons = [...document.querySelectorAll('[data-menu="progress"]')];
      const button = buttons.find((i) => i.getClientRects().length > 0) ?? buttons[0];
      if (button) button.click();
      return Boolean(button);
    })()`);
    await page.waitForSelector("[data-progress-page] .cp-register-toolbar", "progress window");
    // stage48 clicked the row before the register finished loading and measured "no selection";
    // wait for the row itself, the way progress-history-v26's selectActivity does.
    await page.waitForSelector('[data-progress-row][data-activity-id="A130"]', "progress register rows", 20000)
      .catch((e) => log(`  progress register: ${e.message}`));
    await sleep(400);
    await page.evaluate(`(() => {
      const row = document.querySelector('[data-progress-row][data-activity-id="A130"]');
      if (row) row.click();
      return Boolean(row);
    })()`);
    await page.waitForSelector("[data-progress-form]", "progress editor", 15000).catch((e) => log(`  no form after select: ${e.message}`));
    await sleep(700);
    const before = await read(page, "progress_before", `
      JSON.stringify({
        form: Boolean(document.querySelector("[data-progress-form]")),
        statusSelect: Boolean(document.querySelector('[data-progress-form] [name="status"]')),
        selectedRow: document.querySelector("[data-progress-row].is-selected")?.getAttribute("data-activity-id") ?? null,
        historyRows: document.querySelectorAll("[data-progress-history-row]").length,
        detailHeader: document.querySelector(".cp-register-details header span")?.textContent?.trim() ?? null,
        editorText: (document.querySelector(".cp-register-detail-content")?.textContent ?? "").replace(/\\s+/g, " ").trim().slice(0, 120),
      })`);
    if (before.form) {
      // Fill the form exactly as progress-history-v26's submitProgress does.
      await page.setSelect('[data-progress-form] [name="status"]', "In Progress");
      await page.setInput('[data-progress-form] [name="percent-complete"]', "40");
      await page.setInput('[data-progress-form] [name="actual-start"]', "2026-10-07");
      await page.setInput('[data-progress-form] [name="remaining-duration"]', "4");
      await page.click('[data-progress-form] button[type="submit"]');
      // Sample inside the page: a transient re-render between scenarios is invisible to round-trips.
      const timeline = JSON.parse(await page.evaluate(`(async () => {
        const marks = [];
        const t0 = performance.now();
        for (let i = 0; i < 56; i += 1) {
          marks.push([
            Math.round(performance.now() - t0),
            Number(Boolean(document.querySelector("[data-progress-form]"))),
            Number(Boolean(document.querySelector('[data-progress-form] [name="status"]'))),
            document.querySelectorAll("[data-progress-history-row]").length,
          ].join("/"));
          await new Promise((resolve) => setTimeout(resolve, 150));
        }
        return JSON.stringify(marks);
      })()`, { awaitPromise: true }));
      const rows = timeline.map((mark) => mark.split("/").map(Number));
      const firstWithHistory = rows.find((r) => r[3] > 0) ?? null;
      step("progress_submit_timeline", {
        samples: rows.length,
        formNeverMissing: rows.every((r) => r[1] === 1),
        statusSelectNeverMissing: rows.every((r) => r[2] === 1),
        missingWindows: rows.filter((r) => r[1] === 0 || r[2] === 0).slice(0, 8),
        firstWithHistory,
        last: rows[rows.length - 1],
      });
      await read(page, "progress_after_submit_settled", `
        JSON.stringify({
          form: Boolean(document.querySelector("[data-progress-form]")),
          statusSelect: Boolean(document.querySelector('[data-progress-form] [name="status"]')),
          selectedRow: document.querySelector("[data-progress-row].is-selected")?.getAttribute("data-activity-id") ?? null,
          rowCount: document.querySelectorAll("[data-progress-row]").length,
          historyRows: document.querySelectorAll("[data-progress-history-row]").length,
          detailHeader: document.querySelector(".cp-register-details header span")?.textContent?.trim() ?? null,
          notice: document.querySelector("[data-progress-notice]")?.textContent?.trim() ?? null,
          noticeState: document.querySelector("[data-progress-notice]")?.dataset?.state ?? null,
          editorText: (document.querySelector(".cp-register-detail-content")?.textContent ?? "").replace(/\\s+/g, " ").trim().slice(0, 160),
        })`);
      /* Re-select and read again: does the register still offer the same record? */
      await page.evaluate(`(() => {
        const row = document.querySelector('[data-progress-row][data-activity-id="A130"]');
        if (row) row.click();
        return Boolean(row);
      })()`);
      await sleep(1200);
      await read(page, "progress_after_reselect", `
        JSON.stringify({
          rowStillPresent: Boolean(document.querySelector('[data-progress-row][data-activity-id="A130"]')),
          form: Boolean(document.querySelector("[data-progress-form]")),
          statusSelect: Boolean(document.querySelector('[data-progress-form] [name="status"]')),
          historyRows: document.querySelectorAll("[data-progress-history-row]").length,
          selectedRow: document.querySelector("[data-progress-row].is-selected")?.getAttribute("data-activity-id") ?? null,
        })`);
    }
  }

  /* --- Documents: the control the product renders, then the browser's own download channel --- */
  if (WHAT.includes("documents")) {
    step("documents_login", { role: "admin", ok: await loginAs(page, "admin") });
    await page.evaluate(`(() => {
      const buttons = [...document.querySelectorAll('[data-menu="documents"]')];
      const button = buttons.find((i) => i.getClientRects().length > 0) ?? buttons[0];
      if (button) button.click();
      return Boolean(button);
    })()`);
    await sleep(2500);
    await read(page, "documents_register", `
      const host = document.querySelector("[data-documents-page]");
      return JSON.stringify({
        opened: Boolean(host),
        status: host?.dataset?.documentsStatus ?? null,
        rows: [...(host?.querySelectorAll("[data-document-row]") ?? [])].slice(0, 6).map((r) => r.getAttribute("data-document-id")),
        versionRows: [...(host?.querySelectorAll("tr[data-document-version]") ?? [])].map((r) => r.getAttribute("data-document-version")),
        downloadButtons: [...(host?.querySelectorAll('[data-document-action="download-content"]') ?? [])].map((b) => ({
          tag: b.tagName,
          version: b.getAttribute("data-document-version") ?? "",
          disabled: String(b.disabled),
          text: (b.textContent || "").trim(),
        })),
        anchors: [...document.querySelectorAll("a[download], [data-document-download], [data-document-version-download]")].slice(0, 6)
          .map((el) => ({ tag: el.tagName, download: el.getAttribute("download") ?? "", hrefPrefix: (el.getAttribute("href") ?? "").slice(0, 30) })),
        apiRequests: [...document.querySelectorAll("[data-documents-page] [data-document-action]")].length,
      })`);

    /* Exercise the product's own download control. The record is created through the same form the
       spec uses, on the ephemeral preview database the driver deletes after the run. */
    const probeDocId = `DOC-PROBE-${Date.now().toString(36).toUpperCase()}`;
    const pdfText = `%PDF-1.7\nCUBI needs-review probe ${probeDocId}\n%%EOF\n`;
    const probeSha = `sha256:${createHash("sha256").update(pdfText).digest("hex")}`;
    await page.evaluate(`(() => {
      const button = document.querySelector('[data-documents-page] [data-document-action="new"]');
      if (button) button.click();
      return Boolean(button);
    })()`);
    await sleep(700);
    const filled = await page.evaluate(`(() => {
      const host = document.querySelector("[data-documents-page]");
      const setValue = (name, value) => {
        const input = host?.querySelector("[name='" + name + "']");
        if (!input) return false;
        input.value = value;
        input.dispatchEvent(new Event("input", { bubbles: true }));
        input.dispatchEvent(new Event("change", { bubbles: true }));
        return true;
      };
      const id = setValue("document-id", ${JSON.stringify(probeDocId)});
      const title = setValue("document-title", "needs-review probe");
      // documents-binary-v26 scenario 01 also fills document-storage. Without it the form stays
      // invalid and requestSubmit() posts nothing, which is what stage 53 recorded as
      // documents_after_create rowPresent:false with no document POST in the write log.
      const storage = setValue("document-storage", ${JSON.stringify(`object://probe/${probeDocId}`)});
      const input = host?.querySelector('[name="document-create-file"]');
      let file = "no-file-input";
      if (input) {
        const data = new TextEncoder().encode(${JSON.stringify(pdfText)});
        const transfer = new DataTransfer();
        transfer.items.add(new File([data], "probe-evidence.pdf", { type: "application/pdf" }));
        input.files = transfer.files;
        input.dispatchEvent(new Event("change", { bubbles: true }));
        file = "assigned";
      }
      const form = host?.querySelector("[data-document-form]");
      return JSON.stringify({
        id, title, storage, file,
        valid: form ? form.checkValidity() : null,
        firstInvalid: form?.querySelector(":invalid")?.getAttribute("name") ?? null,
      });
    })()`);
    step("documents_create_form_filled", JSON.parse(filled));
    // The product hashes the chosen file itself; the spec waits for the same signal before submitting.
    const hashed = await page
      .waitFor(
        `(() => {
          const node = document.querySelector("[data-documents-page] [data-document-chosen-file]");
          return Boolean(node && (node.textContent || "").includes("sha256:"));
        })()`,
        "chosen file carries the computed hash",
        15000,
      )
      .then(() => true)
      .catch((e) => String(e.message).slice(0, 120));
    const hashBefore = await page.evaluate(`(() => JSON.stringify({
      chosen: document.querySelector("[data-documents-page] [data-document-chosen-file]")?.textContent?.trim().slice(0, 90) ?? null,
      hashField: document.querySelector("[data-documents-page] [name='document-hash']")?.value ?? null,
      uploadDisabled: document.querySelector('[data-documents-page] [data-document-action="upload-content"]')?.disabled ?? null,
      submitLabel: document.querySelector("[data-documents-page] [data-document-form] button[type=submit]")?.textContent?.trim().slice(0, 40) ?? null,
    }))()`);
    step("documents_hash_state", { hashed, expectedSha: probeSha, ...JSON.parse(hashBefore) });
    await page.evaluate(`(() => {
      const form = document.querySelector("[data-documents-page] [data-document-form]");
      if (form) form.requestSubmit();
      return Boolean(form);
    })()`);
    await page
      .waitFor(`Boolean(document.querySelector('[data-document-row][data-document-id="${probeDocId}"]'))`, "created document row", 15000)
      .then(() => true)
      .catch((e) => String(e.message).slice(0, 120));
    await read(page, "documents_after_create", `
      const host = document.querySelector("[data-documents-page]");
      return JSON.stringify({
        rowPresent: Boolean(host?.querySelector('[data-document-row][data-document-id="${probeDocId}"]')),
        status: host?.dataset?.documentsStatus ?? null,
        selected: host?.dataset?.documentsSelected ?? null,
        notice: host?.querySelector("[data-document-notice]")?.textContent?.trim() ?? null,
        versionRows: [...(host?.querySelectorAll("tr[data-document-version]") ?? [])].map((r) => r.getAttribute("data-document-version")),
        downloadButtons: [...(host?.querySelectorAll('[data-document-action="download-content"]') ?? [])].map((b) => ({
          tag: b.tagName,
          version: b.getAttribute("data-document-version") ?? "",
          disabled: String(b.disabled),
          text: (b.textContent || "").trim(),
        })),
      })`);
    const rowSelected = await page.evaluate(`(() => {
      const row = document.querySelector('[data-document-row][data-document-id="${probeDocId}"]');
      if (row) row.click();
      return Boolean(row);
    })()`);
    await sleep(900);
    await page.evaluate(`(() => {
      const tab = document.querySelector('[data-documents-page] [data-document-tab="content"]');
      if (tab) tab.click();
      return Boolean(tab);
    })()`);
    await sleep(1200);
    const downloadBefore = readdirSync(DOWNLOADS);
    const clickedDownload = await page.evaluate(`(() => {
      const button = document.querySelector('[data-documents-page] [data-document-action="download-content"]');
      if (button) button.click();
      return Boolean(button);
    })()`);
    await sleep(4000);
    step("documents_product_download_click", {
      rowSelectedForVersions: Boolean(rowSelected),
      buttonClicked: Boolean(clickedDownload),
      filesBefore: downloadBefore,
      filesAfter: readdirSync(DOWNLOADS),
      downloadEvents: sink.downloads.slice(-6),
    });
    await read(page, "documents_after_download_click", `
      const host = document.querySelector("[data-documents-page]");
      return JSON.stringify({
        notice: host?.querySelector("[data-document-notice]")?.textContent?.trim() ?? null,
        noticeState: host?.querySelector("[data-document-notice]")?.dataset?.state ?? null,
      })`);
    step("blob_download_on_page_session", await blobDownloadAttempt(page, "probe-page-session"));
    step("downloads_seen_via_cdp", { count: sink.downloads.length, sample: sink.downloads.slice(0, 4) });

    /* The client refuses to save with DOCUMENT_CONTENT_HASH_MISSING while the server answers the
       same GET with 200 + bytes, so the question is what the *browser* is allowed to see on that
       response. This is the identical same-origin fetch FetchApiTransport.download makes, with the
       header set dumped verbatim - it separates a server-side header omission from a client-side
       read of a header that is there. */
    const rawFetch = await page
      .evaluate(`(async () => {
        const project = new URLSearchParams(location.search).get("project") || "cubi-hq";
        const doc = ${JSON.stringify(probeDocId)};
        const contentUrl = "/api/projects/" + project + "/documents/" + doc + "/content/1";
        const versionsUrl = "/api/projects/" + project + "/documents/" + doc + "/content/versions";
        const shape = (res, bytes) => ({
          status: res.status,
          type: res.type,
          redirected: res.redirected,
          url: res.url.slice(-40),
          wanted: res.headers.get("X-Content-SHA256"),
          disposition: res.headers.get("Content-Disposition"),
          headerNames: [...res.headers.keys()].sort(),
          bytes,
        });
        const out = { project, doc };
        // No scope headers on purpose: the documents routes take tenant/project from the session and
        // the path (project_lifecycle_routes.py:3291 resolves context through open_project), so the
        // only variable left is what the browser lets the page read from the response.
        out.plain = await fetch(contentUrl, { credentials: "same-origin" })
          .then(async (res) => shape(res, (await res.text()).length))
          .catch((e) => ({ error: String(e && e.message ? e.message : e) }));
        out.noStore = await fetch(contentUrl, { credentials: "same-origin", cache: "no-store" })
          .then(async (res) => shape(res, (await res.text()).length))
          .catch((e) => ({ error: String(e && e.message ? e.message : e) }));
        out.controlJson = await fetch(versionsUrl, { credentials: "same-origin" })
          .then(async (res) => shape(res, (await res.text()).length))
          .catch((e) => ({ error: String(e && e.message ? e.message : e) }));
        out.xhr = await new Promise((resolve) => {
          const xhr = new XMLHttpRequest();
          xhr.open("GET", contentUrl, true);
          xhr.withCredentials = true;
          xhr.onload = () =>
            resolve({
              status: xhr.status,
              wanted: xhr.getResponseHeader("X-Content-SHA256"),
              disposition: xhr.getResponseHeader("Content-Disposition"),
              allHeaders: xhr.getAllResponseHeaders().split("\\n").map((l) => l.split(":")[0]).filter(Boolean).sort(),
              bytes: (xhr.responseText || "").length,
            });
          xhr.onerror = () => resolve({ xhrError: true, status: xhr.status });
          xhr.send();
        });
        return JSON.stringify(out);
      })()`, { awaitPromise: true })
      .catch((error) => JSON.stringify({ probeError: String(error?.message ?? error).slice(0, 240) }));
    step("documents_raw_fetch_headers", JSON.parse(String(rawFetch)));

    /* Control: the workbook export route (project_lifecycle_routes.py:5107) sends the same
       Content-Disposition: attachment shape and activity-export-assign-v26 measured 6013 real bytes
       arriving in this browser on 2026-12-01. Reading it here in the same page separates "Chrome
       intercepts attachment responses" from "this document response is special". */
    const exportChannel = await page
      .evaluate(`(async () => {
        const project = new URLSearchParams(location.search).get("project") || "cubi-hq";
        const url = "/api/projects/" + project + "/exchange/export?dataset=activities&format=xlsx";
        try {
          const res = await fetch(url, { credentials: "same-origin" });
          const buffer = await res.arrayBuffer();
          return JSON.stringify({
            status: res.status,
            type: res.type,
            disposition: res.headers.get("Content-Disposition"),
            contentType: res.headers.get("Content-Type"),
            wanted: res.headers.get("X-Content-SHA256"),
            headerNames: [...res.headers.keys()].sort(),
            bytes: buffer.byteLength,
          });
        } catch (error) {
          return JSON.stringify({ error: String(error && error.message ? error.message : error) });
        }
      })()`, { awaitPromise: true })
      .catch((error) => JSON.stringify({ probeError: String(error?.message ?? error).slice(0, 240) }));
    step("export_channel_fetch", JSON.parse(String(exportChannel)));

    /* stage62 disproved both remaining browser-side theories: the workbook route proves
       `Content-Disposition: attachment` is not the trigger, and an application/pdf document whose
       stored filename has no extension came back 200 with the prefixed digest and its 39 real bytes
       in the very same page, so the media type is not the trigger either. The one property left that
       differs from the failing UI-created document (probe-evidence.pdf -> 204, zero bytes) is the
       filename extension inside Content-Disposition. This A/B fixes mime and body size and varies
       only the name: extension-less, .txt, then the exact failing name against a .bin control. */
    const typeAB = await page
      .evaluate(`(async () => {
        const project = new URLSearchParams(location.search).get("project") || "cubi-hq";
        const hex = async (buf) => [...new Uint8Array(await crypto.subtle.digest("SHA-256", buf))]
          .map((b) => b.toString(16).padStart(2, "0")).join("");
        const put = async (suffix, mime, text, name) => {
          const docId = "DOC-PROBE-AB-" + suffix;
          const buf = new TextEncoder().encode(text);
          const hash = "sha256:" + (await hex(buf.buffer.slice(0)));
          const created = await fetch("/api/projects/" + project + "/documents", {
            method: "POST",
            credentials: "same-origin",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              document_id: docId, resource_type: "drawing", title: "Stage A/B " + suffix,
              status: "draft", storage_ref: "object://probe/" + docId, content_hash: hash,
              linked_entity_refs: [], idempotency_key: "create-" + docId,
            }),
          }).then(async (r) => ({ status: r.status, body: (await r.text()).slice(0, 90) }))
            .catch((e) => ({ error: String(e && e.message ? e.message : e) }));
          const qs = new URLSearchParams({
            expected_revision: "1", content_type: mime, filename: name,
            idempotency_key: "upload-" + docId,
          });
          const uploaded = await fetch("/api/projects/" + project + "/documents/" + docId + "/content?" + qs.toString(), {
            method: "POST",
            credentials: "same-origin",
            headers: { "Content-Type": mime, "X-File-Name": name, "X-Expected-Revision": "1", "Idempotency-Key": "upload-" + docId },
            body: new Blob([buf], { type: mime }),
          }).then(async (r) => ({ status: r.status, body: (await r.text()).slice(0, 120) }))
            .catch((e) => ({ error: String(e && e.message ? e.message : e) }));
          const fetched = await fetch("/api/projects/" + project + "/documents/" + docId + "/content/1", { credentials: "same-origin" })
            .then(async (res) => ({
              status: res.status,
              contentType: res.headers.get("Content-Type"),
              disposition: res.headers.get("Content-Disposition"),
              wanted: res.headers.get("X-Content-SHA256"),
              bytes: (await res.arrayBuffer()).byteLength,
            }))
            .catch((e) => ({ error: String(e && e.message ? e.message : e) }));
          return { docId, name, mime, created, uploaded, fetched };
        };
        const stamp = Date.now().toString(36).toUpperCase();
        return JSON.stringify({
          pdf: await put(stamp + "-PDF", "application/pdf", "%PDF-1.7\\nCUBI A/B probe " + stamp + "\\n%%EOF\\n", "probe-" + stamp + "-nameless"),
          txt: await put(stamp + "-TXT", "text/plain", "CUBI A/B plain text probe " + stamp + "\\n", "probe-" + stamp + "-nameless.txt"),
          pdfNamed: await put(stamp + "-PDFN", "application/pdf", "%PDF-1.7\\nCUBI A/B named probe " + stamp + "\\n%%EOF\\n", "probe-evidence.pdf"),
          binNamed: await put(stamp + "-BINN", "application/pdf", "%PDF-1.7\\nCUBI A/B bin probe " + stamp + "\\n%%EOF\\n", "probe-evidence.bin"),
        });
      })()`, { awaitPromise: true })
      .catch((error) => JSON.stringify({ probeError: String(error?.message ?? error).slice(0, 240) }));
    step("documents_type_ab_probe", JSON.parse(String(typeAB)));

    /* stage63 left exactly one variable: the extension inside Content-Disposition.
       probe-<stamp>-nameless (application/pdf) came back 200 with 39 bytes and probe-evidence.pdf
       (same mime, same route, same page, same fetch) came back 204 with no body, while the server
       logged 200 + bytes for both. A bodyless 204 carrying only cache-control/connection/pragma is
       not a response the Python app can produce - every app response includes date/server/
       x-request-id - so Chrome's download subsystem is taking the response away from the renderer.
       Two things still decide whether the product may keep relying on that header: does the takeover
       follow the browser download policy, and is it remembered per URL? Deny downloads, then read the
       same four URLs again, once verbatim and once with a query parameter that no server code reads. */
    const abDocs = ["pdf", "txt", "pdfNamed", "binNamed"]
      .map((key) => JSON.parse(String(typeAB))[key])
      .filter((doc) => doc?.docId);
    const policyDeny = await page.cdp
      .send("Page.setDownloadBehavior", { behavior: "deny" })
      .then(() => ({ ok: true }))
      .catch((error) => ({ ok: false, error: String(error?.message ?? error).slice(0, 160) }));
    const deniedRead = await page
      .evaluate(`(async () => {
        const project = new URLSearchParams(location.search).get("project") || "cubi-hq";
        const docs = ${JSON.stringify(abDocs.map((doc) => doc.docId))};
        const read = async (url) => {
          try {
            const res = await fetch(url, { credentials: "same-origin" });
            return {
              status: res.status,
              contentType: res.headers.get("Content-Type"),
              disposition: res.headers.get("Content-Disposition"),
              wanted: res.headers.get("X-Content-SHA256"),
              headerNames: [...res.headers.keys()].sort(),
              bytes: (await res.arrayBuffer()).byteLength,
            };
          } catch (error) {
            return { error: String(error && error.message ? error.message : error) };
          }
        };
        const out = {};
        for (const docId of docs) {
          const base = "/api/projects/" + project + "/documents/" + docId + "/content/1";
          out[docId] = { plain: await read(base), busted: await read(base + "?_ab=stage64") };
        }
        return JSON.stringify(out);
      })()`, { awaitPromise: true })
      .catch((error) => JSON.stringify({ probeError: String(error?.message ?? error).slice(0, 240) }));
    const policyRestore = await page.cdp
      .send("Page.setDownloadBehavior", { behavior: "allow", downloadPath: DOWNLOADS, eventsEnabled: true })
      .then(() => ({ ok: true }))
      .catch((error) => ({ ok: false, error: String(error?.message ?? error).slice(0, 160) }));
    step(
      "documents_download_policy_controls",
      { policyDeny, restore: policyRestore, docs: abDocs.map((doc) => ({ docId: doc.docId, name: doc.name, mime: doc.mime })), reads: JSON.parse(String(deniedRead)) },
    );

    /* Same click with the browser-target session driving the download behaviour. */
    let browserLevel = null;
    try {
      const port = readFileSync(join(chrome.userDataDir, "DevToolsActivePort"), "utf8").split("\n")[0].trim();
      const version = await (await fetch(`http://127.0.0.1:${port}/json/version`)).json();
      const browserCdp = await Cdp.connect(version.webSocketDebuggerUrl);
      const set = await browserCdp
        .send("Browser.setDownloadBehavior", { behavior: "allow", downloadPath: DOWNLOADS, eventsEnabled: true })
        .then((r) => ({ ok: true, result: r ?? {} }))
        .catch((e) => ({ ok: false, error: String(e?.message ?? e) }));
      await sleep(200);
      const attempt = await blobDownloadAttempt(page, "probe-browser-session");
      browserLevel = { endpoint: version.webSocketDebuggerUrl?.replace(/\/devtools\/browser\/.*/, "/devtools/browser/<id>"), ua: version["Browser"] ?? null, set, attempt };
      browserCdp.close();
    } catch (error) {
      browserLevel = { error: String(error?.message ?? error).slice(0, 300) };
    }
    step("blob_download_on_browser_session", browserLevel);
  }

  /* --- Responsive: what makes #workspace need a scroller at 1280x720? ---
     workspace-responsive-v26 scenario 01 asserts scrollHeight === clientHeight there (stage43).
     This measures the same shell, as the same admin role, and names the element that is below
     the workspace bottom so the row becomes an attributed finding instead of a guess. */
  if (WHAT.includes("responsive")) {
    await page.navigate(
      `${baseUrl}/app?project=preview-rps-01&view=live`,
      "#cp-activity-grid tbody tr[data-activity-id]",
      "schedule for responsive probe",
    );
    await sleep(1500);
    for (const [width, height] of [[1280, 720], [1366, 768], [1920, 1080], [844, 390]]) {
      await page.cdp.send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: false });
      await sleep(1300);
      await read(page, `responsive_${width}x${height}`, `
        const ws = document.querySelector("#workspace");
        const wsRect = ws?.getBoundingClientRect();
        const pick = (sel) => {
          const el = document.querySelector(sel);
          if (!el) return null;
          const r = el.getBoundingClientRect();
          const s = getComputedStyle(el);
          return { sel, top: Math.round(r.top), bottom: Math.round(r.bottom), height: Math.round(r.height),
                   minHeight: s.minHeight, maxHeight: s.maxHeight, overflowY: s.overflowY, flex: s.flex, display: s.display };
        };
        const below = ws ? [...ws.querySelectorAll("*")]
          .filter((el) => {
            const r = el.getBoundingClientRect();
            return r.height > 0 && wsRect && r.bottom > wsRect.bottom + 1;
          })
          .slice(0, 10)
          .map((el) => {
            const raw = el.className;
            const cls = typeof raw === "string" ? raw : String(raw?.baseVal ?? "");
            return {
              path: el.tagName.toLowerCase() + (el.id ? "#" + el.id : "") + (cls ? "." + cls.split(/\\s+/).filter(Boolean).slice(0, 2).join(".") : ""),
              bottom: Math.round(el.getBoundingClientRect().bottom),
              height: Math.round(el.getBoundingClientRect().height),
            };
          }) : [];
        return JSON.stringify({
          viewport: [innerWidth, innerHeight],
          workspace: ws ? {
            overflowY: getComputedStyle(ws).overflowY,
            scrollHeight: ws.scrollHeight,
            clientHeight: ws.clientHeight,
            maxScrollTop: ws.scrollHeight - ws.clientHeight,
            rectTop: Math.round(wsRect?.top ?? 0),
            rectBottom: Math.round(wsRect?.bottom ?? 0),
          } : null,
          parts: [".cp-p6", ".cp-p6-workspace", ".cp-p6-shell", ".cp-p6-titlebar", ".cp-menubar", ".cp-toolbar",
                  "[data-window-tabs]", ".cp-main", "#cp-activity-grid", "#cp-details", "#cp-p6-module-stage"].map(pick),
          overflowers: below,
          details: (() => {
            const d = document.querySelector("#cp-details")?.getBoundingClientRect();
            return d ? { top: Math.round(d.top), bottom: Math.round(d.bottom), fullyInside: d.top >= 0 && d.bottom <= innerHeight + 1 } : null;
          })(),
          documentScroll: document.documentElement.scrollHeight - document.documentElement.clientHeight,
          bodyScroll: document.body.scrollHeight - document.body.clientHeight,
        })`);
    }
    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1366, height: 768, deviceScaleFactor: 1, mobile: false });
  }

  step("writes_seen", { writes: sink.writes });
  step("exceptions", { count: sink.exceptions.length, sample: sink.exceptions.slice(0, 3) });
  step("artifacts", { outDir: OUT, downloadsDir: DOWNLOADS, exists: existsSync(DOWNLOADS) });
  log(`done -> ${OUT}/needs-review.json`);
  chrome.cdp.close();
  await Promise.resolve(chrome.stop?.()).catch(() => {});
  process.exit(0);
}

main().catch((error) => {
  record.fatal = String(error?.stack ?? error);
  flush();
  log(`FATAL: ${String(error?.stack ?? error)}`);
  process.exit(1);
});
