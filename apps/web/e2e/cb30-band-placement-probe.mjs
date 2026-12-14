#!/usr/bin/env node
/**
 * CB-30 diagnosis: which box does a flow (single-sheet) print band hang from, and which sheet does
 * it land on?
 *
 * Witness run 7 failed one assert: the Footer tab's "Last Page" band printed on sheet 0 of 2. The
 * printed sheets ruled out a ghost page and a pdf-text ordering artifact, so this probe isolates the
 * rule that did it. The preview runtime appends a fixed banner and the shell reserves its height on
 * screen (`body:has(#cubi-preview-banner) .cp-p6 { height: calc(100vh - 46px) }`); unscoped, that
 * reservation beat `@media print { .cp-p6 { height: auto; overflow: visible; } }` on specificity and
 * held the print box at viewport height while its content painted across the sheets. A flow band is
 * laid out at the end of the box it hangs from, so it printed at the box's edge - the first sheet -
 * instead of after the printed content - the last one.
 *
 * The probe is the mechanism proof and stays re-runnable whatever styles.css says: it stamps the
 * band and the page rule itself and varies only the reservation.
 *   phase A - the reservation unscoped (the shape that failed): the token must hold the FIRST sheet;
 *   phase B - the same reservation inside `@media screen` (the fix): the token must hold the LAST.
 * It also reports the print-media geometry (the shell box and the band node) both ways.
 *
 * The stamp carries `data-cb30-probe-band`, not the app's `data-cubi-print-band`. The workspace
 * re-applies its own bands on every shell repaint (applyPageSetupBands, workspace-page-setup.ts)
 * and removes anything matching `[data-cubi-print-band="<kind>"]` first, which silently ate the
 * probe's node between the stamp and the print in the probe's first run. A probe-owned identity
 * keeps the app's band lifecycle out of the measurement; the rules below still spell out the band's
 * whole printed footprint, and the probe asserts its node survived to the print and that no app band
 * reappeared beside it.
 *
 * Usage (against a preview built from this checkout):
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4216 node e2e/cb30-band-placement-probe.mjs
 * PDFs and probe-results.json land in docs/workspace/evidence/page-setup-v26-<date>/diagnosis/.
 */
import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp } from "./preview-e2e.mjs";
import { pdfSheetTexts } from "./pdf-text.mjs";

const baseUrl = process.env.CUBI_PREVIEW_URL || "http://127.0.0.1:4216";
const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "2026-12-14";
const webRoot = fileURLToPath(new URL("..", import.meta.url));
const outDir = process.env.CUBI_PROBE_OUT
  || join(webRoot, "..", "..", "docs", "workspace", "evidence", `page-setup-v26-${evidenceDate}`, "diagnosis");
mkdirSync(outDir, { recursive: true });

const TOKEN_A = "PROBEF1";
const TOKEN_B = "PROBEF2";
const MM_TO_PX = 96 / 25.4;

function log(message) {
  process.stdout.write(`${message}\n`);
}

function assert(condition, message) {
  if (!condition) throw new Error(`ASSERTION_FAILED: ${message}`);
}

/** The layout facts the two phases are judged on, read from the live document. */
const LAYOUT_READ = `(() => {
  const rect = (node) => {
    if (!node) return null;
    const box = node.getBoundingClientRect();
    return { top: Math.round((box.top + window.scrollY) * 10) / 10, height: Math.round(box.height * 10) / 10, bottom: Math.round((box.bottom + window.scrollY) * 10) / 10 };
  };
  const cp = document.querySelector(".cp-p6");
  const style = cp ? getComputedStyle(cp) : null;
  return {
    innerHeight: window.innerHeight,
    cp6Height: style ? style.height : null,
    cp6Overflow: style ? style.overflow : null,
    cp6Rect: rect(cp),
    bandRect: rect(document.querySelector('[data-cb30-probe-band="footer"]')),
  };
})()`;

// The band is stamped with the shape pageSetupBandMarkup writes (workspace-page-setup.ts) and the
// rule exactly as pageSetupBandCss writes it for a flow footer: the Margins tab's bottom 9 mm and
// the Footer distance 4 mm give `margin-bottom: -5mm`, the height is Help's 0.5 in (`pages.txt:31598`).
// The identity attribute is the probe's own: the app's applyPageSetupBands removes
// `[data-cubi-print-band="<kind>"]` on every shell repaint, which ate the first run's stamp.
function stampSource(reservation) {
  return `(() => {
  const head = document.head;
  for (const node of [...document.querySelectorAll("style[data-cubi-probe]")]) node.remove();
  const style = document.createElement("style");
  style.setAttribute("data-cubi-probe", "1");
  style.textContent = ${JSON.stringify(reservation)};
  head.appendChild(style);
  for (const node of [...document.querySelectorAll('[data-cb30-probe-band], [data-cubi-print-band]')]) node.remove();
  const node = document.createElement("div");
  node.className = "cp-print-band cp-print-band-footer";
  node.setAttribute("data-cb30-probe-band", "footer");
  node.setAttribute("data-cubi-print-flow", "flow");
  node.setAttribute("data-cubi-print-sections", "2");
  node.setAttribute("data-cubi-print-dividers", "on");
  node.setAttribute("data-cubi-print-height-in", "0.5");
  node.setAttribute("data-cubi-print-offset-mm", "4");
  ["printed-date", "data-date"].forEach((subject, index) => {
    const section = document.createElement("span");
    section.className = "cp-print-band-section";
    section.setAttribute("data-cubi-print-section", String(index + 1));
    section.setAttribute("data-cubi-print-subject", subject);
    section.textContent = ${JSON.stringify([TOKEN_A, TOKEN_B])}[index];
    node.appendChild(section);
  });
  document.body.appendChild(node);
  return document.body.lastElementChild === node;
})()`;
}

const PAGE_RULE = [
  "@media print {",
  "  @page { size: A4 landscape; margin: 12mm 16mm 9mm 14mm; }",
  `  [data-cb30-probe-band="footer"] { display: flex; position: static; margin-bottom: -5mm; height: 0.5in; }`,
  "}",
].join("\n");

// The reservation, in the two shapes being compared. Everything else about the phases is identical.
const UNSCOPED = `${PAGE_RULE}\nbody:has(#cubi-preview-banner) .cp-p6 { height: calc(100vh - 46px); }`;
const SCREEN_SCOPED = `${PAGE_RULE}\n@media screen {\n  body:has(#cubi-preview-banner) .cp-p6 { height: calc(100vh - 46px); }\n}`;

async function printSheets(page, name) {
  const pdf = await page.cdp.send("Page.printToPDF", { printBackground: true, preferCSSPageSize: true });
  const bytes = Buffer.from(pdf.data, "base64");
  writeFileSync(join(outDir, `${name}.pdf`), bytes);
  const { sheets, unreadableStreams } = pdfSheetTexts(bytes);
  assert(unreadableStreams === 0, `${name}: ${unreadableStreams} content stream(s) could not be read, so absence proves nothing`);
  // The index must be the sheet's own: map first, filter after (a filter-then-map reports the
  // post-filter index, which is 0 for any single match and hid the true sheet in the first run).
  const holding = sheets.map((sheet, index) => (sheet.text.includes(TOKEN_A) ? index : -1)).filter((index) => index >= 0);
  log(`  ${name}: ${sheets.length} sheets, ${TOKEN_A} on [${holding.join(",")}], ${bytes.length} bytes`);
  return { name, sheetCount: sheets.length, holding, bytes: bytes.length };
}

async function main() {
  const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);
  log(`preview health ${health.status}`);
  const chrome = await launchChrome();
  const results = {
    contract: "cubi-band-placement-probe.v1",
    baseUrl,
    note: "PROBEF1 is the flow footer band's first section text; a sheet holding it is a sheet holding the band.",
    sheetContentPx: Math.round((210 - 12 - 9) * MM_TO_PX * 10) / 10,
    phases: {},
  };
  try {
    const page = new Page(chrome.cdp);
    await page.initialize();
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
    const hasPersonas = await page.evaluate('Boolean(document.querySelector(".persona"))');
    if (!hasPersonas) {
      await page.evaluate('fetch("/preview/logout", { method: "POST", redirect: "manual" }).then((response) => response.status)', { awaitPromise: true });
      await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, ".persona", "persona cards after sign out");
    }
    const plannerClicked = await page.evaluate(`(() => {
      const button = [...document.querySelectorAll("form button")].find((item) => (item.textContent || "").trim().startsWith("Planner"));
      if (!button) return false;
      button.click();
      return true;
    })()`);
    assert(plannerClicked, "Planner login button is missing");
    await page.waitForSelector('[data-project-id="preview-rps-01"]', "project selection");
    await page.click('[data-project-id="preview-rps-01"]');
    await page.waitForSelector(".cp-p6 #workspace", "workspace surface");
    await sleep(900);

    for (const [phase, reservation] of [["A-unscoped", UNSCOPED], ["B-screen-scoped", SCREEN_SCOPED]]) {
      const stamped = await page.evaluate(stampSource(reservation));
      assert(stamped, `phase ${phase}: the band is not the last body child`);
      await sleep(200);
      await page.cdp.send("Emulation.setEmulatedMedia", { media: "print" });
      await sleep(250);
      const layout = await page.evaluate(LAYOUT_READ);
      await page.cdp.send("Emulation.setEmulatedMedia", { media: "" });
      await sleep(250);
      // The stamp must survive to the print (the app's repaints removed it once), and no app band
      // may sit beside it (a second band contaminates both the sheets and the layout).
      const alive = await page.evaluate(`({
        probe: Boolean(document.querySelector('[data-cb30-probe-band="footer"]')),
        app: document.querySelectorAll("[data-cubi-print-band]").length,
      })`);
      assert(alive.probe, `phase ${phase}: the probe stamp was removed before the print`);
      assert(alive.app === 0, `phase ${phase}: ${alive.app} app band node(s) reappeared beside the stamp`);
      const printed = await printSheets(page, `cb30-probe-${phase}`);
      log(`    layout under print media: ${JSON.stringify(layout)}`);
      results.phases[phase] = { layout, printed };
    }

    // The two phases differ only in where the reservation lives. Phase A is the shape that put the
    // band on the first sheet; phase B is the fix. If they do not differ here, this probe proves
    // nothing and must fail loudly.
    const a = results.phases["A-unscoped"].printed;
    const b = results.phases["B-screen-scoped"].printed;
    assert(a.holding[0] === 0, `phase A (unscoped) put the band on sheet ${JSON.stringify(a.holding)}; the pre-fix shape is not reproduced`);
    assert(b.holding[0] === b.sheetCount - 1, `phase B (screen-scoped) put the band on sheet ${JSON.stringify(b.holding)} of ${b.sheetCount}; the fix does not move it to the last sheet`);
    log("\nMECHANISM CONFIRMED: the unscoped banner reservation lands the flow band on the first sheet; scoped to @media screen it lands on the last.");
  } finally {
    await chrome.stop();
  }
  writeFileSync(join(outDir, "cb30-probe-results.json"), JSON.stringify(results, null, 2));
  log(`wrote ${join(outDir, "cb30-probe-results.json")}`);
}

await main();
