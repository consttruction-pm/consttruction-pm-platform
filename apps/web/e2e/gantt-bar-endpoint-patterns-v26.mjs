#!/usr/bin/env node
/**
 * Version 26 Gantt endpoint pattern acceptance (ACT-009).
 *
 * Help v26 User Guide, printed page 13 of 37, "Change a Gantt Chart bar's style - under Gantt
 * Chart", step 6: "To change the pattern of the bar's Start Endpoint (first field), body (second
 * field), and Finish Endpoint (end field), click each corresponding field and select a pattern."
 * Before this unit the model, the dialog and the renderer had one pattern field, so the two
 * endpoint glyphs could never be patterned separately from the bar body, and steps 7's two Bar
 * Settings flags were wired in `groupBandBarLayers` but had never been witnessed in CI.
 *
 * Proves in the real preview, through the shipped dialog and the shipped stylesheet:
 *   - the Bar Styles dialog offers three pattern selects per bar type, each carrying Help's four
 *     pattern names;
 *   - a Start Endpoint pattern paints only the start glyph, a Finish Endpoint pattern only the
 *     finish glyph, and a body pattern leaves both glyphs solid - the three fields are independent
 *     on the rendered elements, not just in the stored layout;
 *   - "outline" on an endpoint reads as a ring rather than a fill, and the two triangle endpoints
 *     keep the same 8x5 painted box and the same vertical centring on the bar now that a pattern
 *     has to have a fill to carry;
 *   - the Bar Settings flags decide which band draws the bar, and the band's caps carry their own
 *     endpoint patterns: "show bar when collapsed" appears only while the WBS band is collapsed,
 *     "show bar for grouping bands" is drawn on the band regardless;
 *   - the three fields survive a full reload, render identically in a Persian RTL cell at the same
 *     pattern values, and restoring the documented defaults returns solid endpoints without
 *     moving a schedule cell.
 *
 * Usage:
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4197 \
 *   CUBI_TESTED_CODE_SHA=<code commit> node e2e/gantt-bar-endpoint-patterns-v26.mjs
 */

import { copyFileSync, mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead } from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "2026-12-23";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const evidenceCommitSha = process.env.CUBI_EVIDENCE_COMMIT_SHA || null;
const outDir = join(artifactsDir, "gantt-bar-endpoint-patterns-v26");
const evidenceDir = join(artifactsDir, "..", "..", "..", "..", "docs", "workspace", "evidence", `gantt-bar-endpoint-patterns-v26-${evidenceDate}`);
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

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

async function capture(page, name) {
  const file = `gantt-bar-endpoint-patterns-v26/${name}.png`;
  await page.screenshot(file);
  copyFileSync(join(artifactsDir, file), join(evidenceDir, `${name}.png`));
  screenshots.push(`${name}.png`);
  return file;
}

async function setViewport(page, width, height) {
  await page.cdp.send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: false });
  await sleep(400);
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

async function clickVisible(page, selector) {
  const clicked = await page.evaluate(`(() => {
    const element = [...document.querySelectorAll(${JSON.stringify(selector)})].find((item) => item.getClientRects().length > 0);
    if (!element || element.disabled) return false;
    element.click();
    return true;
  })()`);
  assert(clicked, `not clickable: ${selector}`);
}

/** Applies bar style fields through the shipped dialog and waits for the redraw. */
async function applyBarSettings(page, values) {
  await clickVisible(page, '[data-desktop-command="dialog.bars"]');
  await page.waitForSelector('dialog[data-desktop-dialog="bars"][open]', "bars dialog", 8000);
  await sleep(250);
  const applied = await page.evaluate(`(() => {
    const dialog = document.querySelector('dialog[data-desktop-dialog="bars"]');
    const form = dialog.querySelector('[data-dialog-form="bars"]');
    const values = ${JSON.stringify(values)};
    const set = (name, value) => {
      const field = form.querySelector('[name="bar.' + name + '"]');
      if (!field) return false;
      if (field.type === "checkbox") field.checked = value === true || value === "true";
      else field.value = String(value);
      return true;
    };
    for (const [name, value] of Object.entries(values)) {
      if (!set(name, value)) return { ok: false, name };
    }
    form.querySelector('[data-dialog-ok]').click();
    return { ok: true };
  })()`);
  assert(applied.ok, `bar style field missing: ${applied.name}`);
  await page.waitFor(`!document.querySelector('dialog[data-desktop-dialog="bars"]')?.open`, "bars dialog closed", 8000);
  await sleep(700);
  await page.waitForSelector("#cp-gantt [data-gantt-activity-id]", "gantt rows after bars dialog");
}

/**
 * Reads the rendered endpoint glyphs and the bar body they hang off. `gradient` is the boolean the
 * stylesheet decides, not the class the markup carries, so a rule that exists but never wins a
 * cascade cannot pass a scenario.
 */
const glyphState = `(() => {
  const read = (element, parent) => {
    if (!element) return null;
    const style = getComputedStyle(element);
    const box = element.getBoundingClientRect();
    const host = (parent ?? element.parentElement)?.getBoundingClientRect();
    return {
      className: element.className,
      pattern: element.getAttribute("data-gantt-endpoint-pattern"),
      gradient: /repeating-linear-gradient/.test(style.backgroundImage),
      backgroundImage: style.backgroundImage.slice(0, 96),
      transparentFill: style.backgroundColor === "rgba(0, 0, 0, 0)" || style.backgroundColor === "transparent",
      insetRing: /inset/.test(style.boxShadow),
      clipped: /^polygon/.test(style.clipPath),
      width: Math.round(box.width * 10) / 10,
      height: Math.round(box.height * 10) / 10,
      centreOffset: host ? Math.round(((box.top + box.height / 2) - (host.top + host.height / 2)) * 10) / 10 : null,
    };
  };
  const group = (bars) => [...bars].map((bar) => ({
    kind: bar.getAttribute("data-gantt-bar-kind"),
    bodyPattern: bar.getAttribute("data-gantt-bar-pattern"),
    bodyGradient: /repeating-linear-gradient/.test(getComputedStyle(bar).backgroundImage),
    body: read(bar, bar),
    start: read(bar.querySelector(".cp-gantt-endpoint.is-start"), bar),
    finish: read(bar.querySelector(".cp-gantt-endpoint.is-finish"), bar),
  }));
  const activityBars = group(document.querySelectorAll('#cp-gantt [data-gantt-bar-kind="task"]'));
  const bandBars = group(document.querySelectorAll('#cp-gantt [data-gantt-summary="derived"]'));
  return {
    activityBars,
    bandBars,
    bandKinds: bandBars.map((bar) => bar.kind),
    groupRows: document.querySelectorAll("#cp-gantt .cp-gantt-group-row[data-gantt-wbs-id]").length,
    bars: document.querySelectorAll("#cp-gantt [data-gantt-bar-kind], #cp-gantt [data-gantt-summary]").length,
    rows: document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]").length,
    table: [...document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]")].slice(0, 8)
      .map((row) => (row.innerText || "").replace(/\\s+/g, " ").trim()).join(" | "),
    dir: document.documentElement.dir || document.documentElement.getAttribute("dir") || "ltr",
    overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
  };
})()`;

/** What the dialog itself offers, read off the live form rather than off the source. */
const patternFields = `(() => {
  const dialog = document.querySelector('dialog[data-desktop-dialog="bars"]');
  const form = dialog?.querySelector('[data-dialog-form="bars"]');
  if (!form) return { ok: false };
  const kinds = [...form.querySelectorAll("[data-bar-style]")].map((node) => node.getAttribute("data-bar-style"));
  const perKind = {};
  for (const kind of kinds) {
    const fields = ["startPattern", "pattern", "finishPattern"].map((field) => {
      const name = ["bar", kind, field].join(".");
      const select = form.querySelector('[name="' + name + '"]');
      return select ? { field, options: [...select.options].map((option) => option.value), value: select.value } : null;
    });
    perKind[kind] = fields;
  }
  return { ok: true, kinds, perKind };
})()`;

function pickTask(state) {
  const bar = state.activityBars.find((item) => item.start || item.finish) ?? state.activityBars[0];
  assert(bar, "the fixture drew no task bar");
  return bar;
}

function assertGlyph(glyph, expected, label) {
  assert(glyph, `${label}: the endpoint element is not in the DOM`);
  if (expected.pattern !== undefined) {
    assert(glyph.pattern === expected.pattern, `${label}: endpoint pattern attribute ${glyph.pattern} != ${expected.pattern}`);
  }
  if (expected.gradient !== undefined) {
    assert(glyph.gradient === expected.gradient, `${label}: gradient painted ${glyph.gradient}, expected ${expected.gradient} (${glyph.backgroundImage})`);
  }
  if (expected.transparentFill !== undefined) {
    assert(glyph.transparentFill === expected.transparentFill, `${label}: fill transparency ${glyph.transparentFill}, expected ${expected.transparentFill}`);
  }
  if (expected.insetRing !== undefined) {
    assert(glyph.insetRing === expected.insetRing, `${label}: inset ring ${glyph.insetRing}, expected ${expected.insetRing}`);
  }
  if (expected.shapeClass) {
    assert(glyph.className.includes(expected.shapeClass), `${label}: shape class missing from "${glyph.className}"`);
  }
  if (expected.clipped !== undefined) {
    assert(glyph.clipped === expected.clipped, `${label}: clipped box ${glyph.clipped}, expected ${expected.clipped}`);
  }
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
    if (url.includes("/api/") && params.response.status >= 500) apiFailures.push({ status: params.response.status, url });
  });

  const report = {
    contract: "cubi-gantt-endpoint-patterns-v26.v1",
    baseUrl,
    gitHead: gitHead(),
    testedCodeSha,
    evidenceCommitSha,
    capturedAt: new Date().toISOString(),
    scenarios,
    screenshots,
    exceptions,
    consoleErrors,
    apiFailures,
  };

  function writeReport() {
    stampWitnessReport(report, scenarios);
    const json = JSON.stringify(report, null, 2);
    writeFileSync(join(outDir, "gantt-bar-endpoint-patterns-v26.json"), json);
    writeFileSync(join(evidenceDir, "gantt-bar-endpoint-patterns-v26.json"), json);
  }

  try {
    await setViewport(page, 1366, 768);
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
    const hasPersonas = await page.evaluate('Boolean(document.querySelector(".persona"))');
    if (!hasPersonas) {
      await page.evaluate(`fetch("/preview/logout", { method: "POST", redirect: "manual" }).then((response) => response.status)`, { awaitPromise: true });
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
    await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows");
    await sleep(1500);
    await page.waitForSelector("#cp-gantt [data-gantt-activity-id]", "gantt rows");

    let baseline = null;

    await scenario("01", "the Bar Styles dialog offers Help's three pattern fields for every bar type", async () => {
      await clickVisible(page, '[data-desktop-command="dialog.bars"]');
      await page.waitForSelector('dialog[data-desktop-dialog="bars"][open]', "bars dialog", 8000);
      await sleep(250);
      const fields = await page.evaluate(patternFields);
      assert(fields.ok, "the bars dialog form was not readable");
      assert(fields.kinds.length === 7, `the dialog drew ${fields.kinds.length} bar types, not seven: ${fields.kinds.join(",")}`);
      for (const kind of fields.kinds) {
        const [start, body, finish] = fields.perKind[kind];
        for (const [name, field] of [["startPattern", start], ["pattern", body], ["finishPattern", finish]]) {
          assert(field, `${kind}: the dialog has no bar.${kind}.${name} select`);
          assert(
            JSON.stringify(field.options) === JSON.stringify(["solid", "striped", "hatched", "outline"]),
            `${kind}.${field.field}: options are ${field.options.join(",")}, not Help's four pattern names`,
          );
        }
        assert(start.value === "solid" && body.value === "solid" && finish.value === "solid", `${kind}: the stored defaults are not all solid`);
      }
      await page.evaluate(`document.querySelector('dialog[data-desktop-dialog="bars"] [data-dialog-cancel]').click()`);
      await page.waitFor(`!document.querySelector('dialog[data-desktop-dialog="bars"]')?.open`, "bars dialog closed", 8000);
      await sleep(400);
      await capture(page, "01-bars-dialog-pattern-fields-en-1366");
      return { kinds: fields.kinds, taskFields: fields.perKind.task };
    });

    await scenario("02", "the shipped defaults draw no endpoint gradient before any style edit", async () => {
      baseline = await page.evaluate(glyphState);
      assert(baseline.bars > 0 && baseline.rows > 0, "the fixture drew no bars or no rows");
      const summaryBars = baseline.bandBars.filter((bar) => bar.kind === "summary");
      assert(summaryBars.length > 0, "the grouping bands drew no summary bar to pattern");
      for (const bar of summaryBars) {
        assertGlyph(bar.start, { pattern: "solid", gradient: false, transparentFill: false, shapeClass: "is-triangle-down" }, "default summary start");
        assertGlyph(bar.finish, { pattern: "solid", gradient: false, transparentFill: false, shapeClass: "is-triangle-down" }, "default summary finish");
        assert(bar.bodyPattern === "solid", `default summary body pattern is ${bar.bodyPattern}, not solid`);
      }
      await capture(page, "02-default-endpoints-en-1366");
      return { bars: baseline.bars, bandKinds: baseline.bandKinds, start: summaryBars[0].start, finish: summaryBars[0].finish };
    });

    await scenario("03", "a striped Start Endpoint paints the start glyph and nothing else", async () => {
      await applyBarSettings(page, {
        "task.startShape": "diamond",
        "task.finishShape": "diamond",
        "task.pattern": "solid",
        "task.startPattern": "striped",
        "task.finishPattern": "solid",
      });
      const state = await page.evaluate(glyphState);
      const bar = pickTask(state);
      assertGlyph(bar.start, { pattern: "striped", gradient: true, shapeClass: "is-diamond" }, "start");
      assertGlyph(bar.finish, { pattern: "solid", gradient: false, shapeClass: "is-diamond" }, "finish");
      assert(bar.bodyGradient === false, "the body took the endpoint's pattern");
      assert(/cp-gantt-endpoint is-start is-diamond/.test(bar.start.className), `the shape class string changed: "${bar.start.className}"`);
      await capture(page, "03-striped-start-en-1366");
      return { start: bar.start, finish: bar.finish };
    });

    await scenario("04", "an outline Finish Endpoint reads as a ring rather than a fill", async () => {
      await applyBarSettings(page, { "task.finishPattern": "outline" });
      const state = await page.evaluate(glyphState);
      const bar = pickTask(state);
      assertGlyph(bar.finish, { pattern: "outline", transparentFill: true, insetRing: true, shapeClass: "is-diamond" }, "finish");
      assertGlyph(bar.start, { pattern: "striped", gradient: true, transparentFill: false }, "start");
      await capture(page, "04-outline-finish-en-1366");
      return { finish: bar.finish, start: bar.start };
    });

    await scenario("05", "a hatched body leaves both endpoints on their own patterns", async () => {
      await applyBarSettings(page, { "task.pattern": "hatched" });
      const state = await page.evaluate(glyphState);
      const bar = pickTask(state);
      assert(bar.bodyPattern === "hatched", `body pattern attribute is ${bar.bodyPattern}, not hatched`);
      assert(bar.bodyGradient === true, "the body carries no hatch gradient");
      assertGlyph(bar.start, { pattern: "striped", gradient: true }, "start");
      assertGlyph(bar.finish, { pattern: "outline", gradient: false, insetRing: true }, "finish");
      await capture(page, "05-hatched-body-solid-intent-en-1366");
      return { bodyPattern: bar.bodyPattern, start: bar.start.pattern, finish: bar.finish.pattern };
    });

    await scenario("06", "triangle endpoints keep their painted box and centring once patterned", async () => {
      await applyBarSettings(page, {
        "task.startShape": "triangle-down",
        "task.finishShape": "triangle-up",
        "task.startPattern": "striped",
        "task.finishPattern": "hatched",
      });
      const state = await page.evaluate(glyphState);
      const bar = pickTask(state);
      for (const [label, glyph, shape, pattern] of [
        ["start", bar.start, "is-triangle-down", "striped"],
        ["finish", bar.finish, "is-triangle-up", "hatched"],
      ]) {
        assertGlyph(glyph, { pattern, gradient: true, shapeClass: shape, transparentFill: false }, label);
        assert(glyph.clipped, `${label}: the triangle is not a clipped box (${glyph.className})`);
        assert(Math.abs(glyph.width - 8) <= 0.6, `${label}: painted width ${glyph.width}px, expected the 8px box the border trick drew`);
        assert(Math.abs(glyph.height - 5) <= 0.6, `${label}: painted height ${glyph.height}px, expected the 5px box the border trick drew`);
        assert(Math.abs(glyph.centreOffset) <= 1, `${label}: the glyph sits ${glyph.centreOffset}px off the bar centre`);
      }
      await capture(page, "06-patterned-triangles-en-1366");
      return { start: bar.start, finish: bar.finish };
    });

    await scenario("07", "show bar when collapsed draws the band bar only while the band is collapsed", async () => {
      await applyBarSettings(page, { "task.showWhenCollapsed": true, "task.showForGroupingBands": false });
      const expanded = await page.evaluate(glyphState);
      assert(
        !expanded.bandKinds.includes("task"),
        `the task bar painted a band while expanded: ${expanded.bandKinds.join(",")}`,
      );
      await clickVisible(page, "[data-wbs-collapse-all]", "collapse all");
      await page.waitForSelector("#cp-gantt .cp-gantt-group-row[data-gantt-wbs-id]", "group rows after collapse");
      await sleep(900);
      const collapsed = await page.evaluate(glyphState);
      const band = collapsed.bandBars.find((bar) => bar.kind === "task");
      assert(band, `no task bar was drawn on a collapsed band: ${collapsed.bandKinds.join(",")}`);
      assertGlyph(band.start, { pattern: "striped", gradient: true }, "collapsed band start");
      assertGlyph(band.finish, { pattern: "hatched", gradient: true }, "collapsed band finish");
      await capture(page, "07-collapsed-band-bar-en-1366");
      await clickVisible(page, "[data-wbs-expand-all]", "expand all");
      await page.waitForSelector("#cp-gantt [data-gantt-activity-id]", "activity rows after expand");
      await sleep(900);
      const back = await page.evaluate(glyphState);
      assert(!back.bandKinds.includes("task"), "the collapsed band bar stayed drawn after expanding");
      return { expandedKinds: expanded.bandKinds, collapsedKinds: collapsed.bandKinds, band: { start: band.start, finish: band.finish } };
    });

    await scenario("08", "grouping-band bars carry their own endpoint patterns", async () => {
      await applyBarSettings(page, {
        "summary.startShape": "diamond",
        "summary.finishShape": "triangle-down",
        "summary.startPattern": "outline",
        "summary.finishPattern": "striped",
        "summary.showForGroupingBands": true,
        "summary.pattern": "hatched",
      });
      const state = await page.evaluate(glyphState);
      const band = state.bandBars.find((bar) => bar.kind === "summary");
      assert(band, `no summary band bar was drawn: ${state.bandKinds.join(",")}`);
      assertGlyph(band.start, { pattern: "outline", transparentFill: true, insetRing: true, shapeClass: "is-diamond" }, "band start");
      assertGlyph(band.finish, { pattern: "striped", gradient: true, shapeClass: "is-triangle-down", clipped: true }, "band finish");
      assert(band.bodyPattern === "hatched" && band.bodyGradient, "the band body lost its own pattern");
      // The task bar's endpoints keep the values this scenario never touched.
      const task = pickTask(state);
      assertGlyph(task.start, { pattern: "striped", gradient: true }, "task start");
      await capture(page, "08-grouping-band-caps-en-1366");
      return { band: { start: band.start, finish: band.finish, bodyPattern: band.bodyPattern }, task: task.start.pattern };
    });

    await scenario("09", "the three pattern fields survive a full reload", async () => {
      await page.reload("#cp-gantt [data-gantt-activity-id]", "reload after endpoint patterns");
      await sleep(900);
      const reloaded = await page.evaluate(glyphState);
      const band = reloaded.bandBars.find((bar) => bar.kind === "summary");
      assert(band, "the reloaded chart drew no summary band bar");
      assertGlyph(band.start, { pattern: "outline", transparentFill: true, insetRing: true }, "reloaded band start");
      assertGlyph(band.finish, { pattern: "striped", gradient: true }, "reloaded band finish");
      const task = pickTask(reloaded);
      assertGlyph(task.start, { pattern: "striped", gradient: true }, "reloaded task start");
      assertGlyph(task.finish, { pattern: "hatched", gradient: true }, "reloaded task finish");
      assert(reloaded.table === baseline.table, "the reload changed a schedule cell");
      await capture(page, "09-endpoint-patterns-after-reload-en-1366");
      return { band: { start: band.start.pattern, finish: band.finish.pattern }, task: { start: task.start.pattern, finish: task.finish.pattern } };
    });

    await scenario("10", "the same endpoint patterns render in a Persian RTL cell without overflow", async () => {
      await setViewport(page, 1366, 768);
      await setLanguage(page, "fa");
      await page.waitForSelector("#cp-gantt [data-gantt-activity-id]", "gantt rows after language switch");
      const rtl = await page.evaluate(glyphState);
      assert(rtl.dir === "rtl", `document direction is ${rtl.dir}, not rtl`);
      assert(rtl.overflow <= 1, `the RTL chart overflows horizontally by ${rtl.overflow}px`);
      const task = pickTask(rtl);
      assertGlyph(task.start, { pattern: "striped", gradient: true, shapeClass: "is-triangle-down" }, "rtl task start");
      assertGlyph(task.finish, { pattern: "hatched", gradient: true, shapeClass: "is-triangle-up" }, "rtl task finish");
      assert(Math.abs(task.start.centreOffset) <= 1 && Math.abs(task.finish.centreOffset) <= 1, "the RTL glyphs left the bar centre");
      const band = rtl.bandBars.find((bar) => bar.kind === "summary");
      assert(band && band.start.pattern === "outline" && band.finish.pattern === "striped", "the RTL band caps lost their patterns");
      await capture(page, "10-endpoint-patterns-fa-rtl-1366");
      return { dir: rtl.dir, overflow: rtl.overflow, start: task.start, finish: task.finish };
    });

    await scenario("11", "restoring the documented defaults returns solid endpoints and moves no schedule cell", async () => {
      await setLanguage(page, "en");
      await setViewport(page, 1366, 768);
      await applyBarSettings(page, {
        "task.startShape": "none",
        "task.finishShape": "none",
        "task.pattern": "solid",
        "task.startPattern": "solid",
        "task.finishPattern": "solid",
        "task.showWhenCollapsed": false,
        "task.showForGroupingBands": false,
        "summary.startShape": "triangle-down",
        "summary.finishShape": "triangle-down",
        "summary.pattern": "solid",
        "summary.startPattern": "solid",
        "summary.finishPattern": "solid",
      });
      const restored = await page.evaluate(glyphState);
      assert(restored.table === baseline.table, "restoring the style changed a schedule cell");
      assert(restored.rows === baseline.rows, "restoring the style changed the row count");
      for (const bar of restored.bandBars.filter((item) => item.kind === "summary")) {
        assertGlyph(bar.start, { pattern: "solid", gradient: false, transparentFill: false }, "restored band start");
        assertGlyph(bar.finish, { pattern: "solid", gradient: false, transparentFill: false }, "restored band finish");
      }
      for (const bar of restored.activityBars) {
        assert(!bar.start && !bar.finish, `a task bar still draws an endpoint: ${bar.start?.className ?? bar.finish?.className}`);
      }
      await capture(page, "11-endpoint-patterns-restored-en-1366");
      return { bars: restored.bars, bandKinds: restored.bandKinds, rows: restored.rows };
    });

    writeReport();
    log(`\nAll ${report.passed} Gantt endpoint pattern scenarios passed`);
    if (report.failed) process.exitCode = 1;
  } catch (error) {
    writeReport();
    throw error;
  } finally {
    if (witness) await witness.stop();
    page.cdp.close();
    await chrome.stop();
  }
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
