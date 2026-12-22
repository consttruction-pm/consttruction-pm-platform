#!/usr/bin/env node
/**
 * Served-preview browser witness for ACT-015's remainder - the Spreadsheet Options dialog box and the
 * averaging it applies to the Activity Usage Spreadsheet.
 *
 * Why this harness exists: the sheet is witnessed twice now - activity-usage-v26.mjs on the bottom half and
 * activity-usage-spreadsheet-top-v26.mjs (row 85) on the top layout - and both rows close by naming the same
 * gap. The existing coverage records only that the command EXISTS:
 * apps/web/e2e/activity-usage-v26.mjs:129 stores
 * `optionsButton: Boolean(surface?.querySelector("[data-usage-options-open]"))` and :430 asserts it, and
 * `grep -rln "usage-options" apps/web/e2e` names exactly that file. Nothing has opened the dialog, set a
 * division increment, or watched a served cell change. This file does.
 *
 * Help authority (docs/reference/help/engineering-v26/pages.txt, Chapter 14 - the chapter marker sits at
 * :36573, right after the "Page 166 of 187" footer at :36572; grep the markers with "Chapter [0-9]" and
 * "Page 16[5-9] of 187" because they carry leading padding and ^Chapter matches nothing):
 *   printed p. 167 of 187 (title :36592, purpose :36593-36594)
 *     "Use the Spreadsheet Options dialog box in the Activity Usage Spreadsheet and Resource Usage
 *      Spreadsheet to display the timescale based on an average value you specify."
 *   :36595-36596  "Calculate Average: Mark to specify the values you want to use to divide the timescale
 *                  interval totals."
 *   :36597-36598  "Divide Interval Totals By: To divide the timescale interval totals by an increment you
 *                  specify, type it in this field."
 *   :36599-36604  "Base on Hours Per Timeperiod: To divide the timescale interval totals by automatic
 *                  increments, based on the date interval selected, mark this checkbox. When you choose this
 *                  option, the Divide Interval Totals By field displays the division increment based on the
 *                  division increment specified in User Preferences for the corresponding date interval: 1h
 *                  for Hour date interval, 2h for Shift date interval, 8h for Day date interval, 40h for week
 *                  date interval, and so on."
 *   :36605        "Unit of Measure: Specify the unit of measure for the timescale intervals."
 *   footer "Page 167 of 187" at :36623.
 *   Ch.7 printed p. 38 of 48 (:19716) "You cannot change the data in the Activity Usage Spreadsheet." is the
 *   read-only half of scenario 07; the same chapter's "Right-click in the spreadsheet, then choose ..." route
 *   (:19781-19782, mirrored by the options comment at workspace-usage-spreadsheet-options.ts:875-878) is what
 *   scenario 06 presses.
 *
 * Product surface this reads, with every line number measured on the tree this harness lands on:
 *   apps/web/src/workspace-usage-spreadsheet-options.ts - the scoped storage key :229-230 through
 *   activityUsageScopedKey :233-238, defaults :284-289, normalizeActivityUsageSpreadsheetOptions :295-305,
 *   positiveDecimalText :308-316, daysBetween :320-325, workingDaysInInterval :328-339, hoursPerTimeperiod
 *   :348-362 (the interval comes from the first two stored starts at :357-358 and only a single start falls
 *   back to unitIntervalDays :364-368), the whole divisor oracle activityUsageAverageDivisor :379-415,
 *   store :434-450, the dialog body :720-784 (the readonly Divide field at :763-768, the state line :743-751,
 *   the footer :778-783 and the close control at :753 which also carries data-usage-options-cancel) and
 *   openActivityUsageOptionsDialog :805-873: Apply calls onApply without closing (:858-860), OK closes then
 *   applies (:861-865), Default resets the draft only (:854-857), every change re-renders the body (:836-852)
 *   and an unparseable increment keeps the last good one (:844-846).
 *   apps/web/src/workspace-view.ts - openUsageOptionsDialog :3716-3726 hosts the dialog on the render
 *   container and feeds periodStarts from the model's own period columns (:3674-3678);
 *   applyUsageSpreadsheetOptions :3691-3703 writes localStorage and calls renderUsageSurfaces, which replaces
 *   only [data-usage-top-body] (:3905-3916) so the open dialog survives Apply; the sheet's shortcut-menu route
 *   is the menu case that reaches openUsageOptionsDialog, classified by the usage-spreadsheet branch at
 *   :2839-2840 - which is why a right-clicked cell in #cp-usage-top (:3816) cannot be mistaken for a table row
 *   (#cp-activity-grid is a different section, :4625).
 *   apps/web/src/workspace-activity-usage.ts - divideDecimalText :248-269 (half-up at two places, trailing
 *   zeros trimmed), the divisor resolution :300-303 where `divides` is false for a divisor of 1, the cell
 *   division :325, the row total as the sum of the DIVIDED cells :336, the period foot :339-344 and the grand
 *   total :352 all reading those divided values, the read-only source note :470-473 that carries
 *   data-usage-avg-divisor, the surface stamp :486-488, the sheet controls :409-412 and the cell/row/foot
 *   attributes at :478, :541, :544, :550 and :566.
 *
 * Usage:
 *   CUBI_CHROME_NO_SANDBOX=1 PYTHONPATH=../../src node e2e/usage-spreadsheet-options-v26.mjs
 *
 * Set CUBI_PREVIEW_URL to attach to a preview you already serve; then nothing is booted and nothing is
 * stopped. The artifact directory is this file's stem because the witness workflow derives its verdict target
 * from the harness name.
 */

import { mkdirSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { fileURLToPath } from "node:url";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead } from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const outDir = join(artifactsDir, "usage-spreadsheet-options-v26");
mkdirSync(outDir, { recursive: true });

const PROJECT = "preview-rps-01";
const RESOURCE = "RPS-CIVIL-CREW";
const OPTIONS_PREFIX = "cubi:workspace:activity-usage-spreadsheet-options:v1";
const FIELDS = ["budgeted_units", "budgeted_cost"];
const SCENARIO_IDS = ["01", "02", "03", "04", "05", "06", "07"];

// Two activities so a row total is a real sum rather than one number copied through, and ids that no other
// harness writes, so a shared preview cannot make this file's ledger mean somebody else's traffic.
const ASSIGNMENTS = [
  { assignment_id: "AS-OP-A130", activity_id: "A130", units: "8", planned_cost: "800" },
  { assignment_id: "AS-OP-A160", activity_id: "A160", units: "10", planned_cost: "1040.50" },
];
// Phase one stores exactly ONE distinct period start. That is the only state in which Help's printed
// "8h for Day date interval, 40h for week date interval" is readable straight off Unit of Measure, because
// hoursPerTimeperiod :357-358 takes the interval from the first two stored starts and falls back to the unit
// only when there is a single start. Seeding the rest later is what lets scenario 05 witness the other half.
const PERIODS_ONE = [
  { assignment_id: "AS-OP-A130", activity_id: "A130", period_start: "2026-10-01", units: "5", cost: "500" },
];
const PERIODS_MORE = [
  { assignment_id: "AS-OP-A130", activity_id: "A130", period_start: "2026-11-01", units: "3", cost: "300" },
  { assignment_id: "AS-OP-A160", activity_id: "A160", period_start: "2026-10-01", units: "4", cost: "400" },
  { assignment_id: "AS-OP-A160", activity_id: "A160", period_start: "2026-12-01", units: "6", cost: "640.50" },
];
const ALL_PERIODS = [...PERIODS_ONE, ...PERIODS_MORE];

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const apiWrites = [];
const apiReads = [];
const scenarios = [];
const screenshots = [];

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
  log(`\n[${id}] ${name}`);
  try {
    const details = (await body()) ?? {};
    record(id, name, "pass", details);
  } catch (error) {
    record(id, name, "fail", { error: String(error && error.stack ? error.stack : error) });
    throw error;
  }
}

async function pageEval(page, payload, options = {}) {
  return page.evaluate(payload, { awaitPromise: true, ...options });
}

async function clickVisible(page, selector, label) {
  const clicked = await pageEval(page, `(() => {
    const node = [...document.querySelectorAll(${JSON.stringify(selector)})]
      .find((entry) => entry.getClientRects().length > 0);
    if (!node) return "missing";
    if (node.hasAttribute("disabled")) return "disabled";
    node.click();
    return "clicked";
  })()`);
  assert(clicked === "clicked", `${label} is not clickable: ${clicked}`);
  await sleep(700);
}

async function capture(page, name) {
  const file = `usage-spreadsheet-options-v26/${name}.png`;
  await page.screenshot(file);
  screenshots.push(`${name}.png`);
  return file;
}

async function setLanguage(page, locale) {
  const changed = await pageEval(page, `(() => {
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

/**
 * Opens the Layout Options bar dialog and waits for it, repeating only the press.
 *
 * Row 85 measured this race on the served preview (run 50782690963): a /app reload renders progressively, so
 * the button that answered clickVisible can be replaced by the next repaint before its handler opens the
 * dialog. The predicate stays and only the press repeats; apps/web/e2e/activity-shortcuts-v26.mjs:193-221
 * establishes the same repair for the same race. The same shape is used for this unit's own dialog below.
 */
async function openLayoutOptions(page) {
  const OPENED = 'document.querySelector("[data-layout-options-dialog]")?.open === true';
  const seen = [];
  for (let attempt = 1; attempt <= 3; attempt += 1) {
    await clickVisible(page, "[data-layout-options-open]", "Layout Options bar");
    try {
      await page.waitFor(OPENED, `layout options dialog (attempt ${attempt})`, 4000);
      await sleep(250);
      return;
    } catch (error) {
      seen.push({ attempt, error: String(error?.message ?? error) });
      await sleep(600);
    }
  }
  await page.waitFor(OPENED, `layout options dialog, after ${JSON.stringify(seen)}`);
  await sleep(250);
}

async function closeLayoutOptions(page) {
  await pageEval(page, `(() => {
    document.querySelector("[data-layout-options-close]")?.click();
    return true;
  })()`);
  await sleep(250);
}

async function showTopSpreadsheet(page) {
  await openLayoutOptions(page);
  await page.setSelect("[data-top-layout]", "activity-usage-spreadsheet");
  await page.waitFor(
    'document.querySelector(".cp-p6-split[data-top-layout]")?.dataset.topLayout === "activity-usage-spreadsheet"',
    "top layout repaint",
  );
  await page.waitFor('document.querySelector("#cp-usage-top [data-usage-cell]") !== null', "the top sheet paints cells");
  await sleep(900);
  await closeLayoutOptions(page);
}

/* ------------------------------------------------------------------ *
 * The oracle - written from Help's rules, then matched to the product's source line by line
 * ------------------------------------------------------------------ */

/** Mirrors workspace-activity-usage.ts:248-269 - half-up at two places, trailing zeros trimmed. */
function divideDecimalText(value, divisor) {
  const trimmed = String(value).trim();
  const negative = trimmed.startsWith("-");
  const unsigned = negative ? trimmed.slice(1) : trimmed;
  const [whole = "0", fraction = ""] = unsigned.split(".");
  const divisorText = String(divisor);
  const [divisorWhole = "0", divisorFraction = ""] = divisorText.split(".");
  if (divisorWhole === "" && divisorFraction === "") return trimmed;
  const scale = 2;
  const numerator = BigInt(`${whole || "0"}${fraction}`) * 10n ** BigInt(divisorFraction.length + scale);
  const denominator = BigInt(`${divisorWhole || "0"}${divisorFraction}`) * 10n ** BigInt(fraction.length);
  if (denominator === 0n) return trimmed;
  const quotient = numerator / denominator;
  const remainder = numerator % denominator;
  const rounded = remainder * 2n >= denominator ? quotient + 1n : quotient;
  const digits = rounded.toString().padStart(scale + 1, "0");
  const head = digits.slice(0, digits.length - scale);
  const tail = digits.slice(digits.length - scale).replace(/0+$/, "");
  const sign = negative && rounded !== 0n ? "-" : "";
  return `${sign}${head}${tail ? `.${tail}` : ""}`;
}

/** Mirrors workspace-assignments.ts addDecimalText - exact decimal sum at the widest fraction, null when empty. */
function addDecimalText(values) {
  const usable = values.filter((value) => typeof value === "string" && value.trim() !== "");
  if (!usable.length) return null;
  const parts = usable.map((value) => {
    const text = value.trim();
    const neg = text.startsWith("-");
    const [w = "0", f = ""] = (neg ? text.slice(1) : text).split(".");
    return { neg, whole: w || "0", fraction: f };
  });
  const scale = Math.max(...parts.map((entry) => entry.fraction.length));
  let total = 0n;
  for (const entry of parts) {
    const scaled = BigInt(`${entry.whole}${entry.fraction.padEnd(scale, "0")}`);
    total += entry.neg ? -scaled : scaled;
  }
  const negative = total < 0n;
  const digits = (negative ? -total : total).toString().padStart(scale + 1, "0");
  const whole = digits.slice(0, digits.length - scale) || "0";
  const fraction = scale > 0 ? digits.slice(digits.length - scale).replace(/0+$/, "") : "";
  return `${negative ? "-" : ""}${whole}${fraction ? `.${fraction}` : ""}`;
}

/** Mirrors workingDaysInInterval :328-339 - a Monday-to-Friday count, which is Help's 40h week. */
function workingDaysInInterval(start, days) {
  const first = Date.parse(`${start}T00:00:00Z`);
  if (!Number.isFinite(first) || days <= 0) return 0;
  let count = 0;
  for (let offset = 0; offset < Math.min(days, 400); offset += 1) {
    const weekday = new Date(first + offset * 86_400_000).getUTCDay();
    if (weekday >= 1 && weekday <= 5) count += 1;
  }
  return count;
}

function unitIntervalDays(unit) {
  if (unit === "weeks") return 7;
  return 1;
}

/** Mirrors hoursPerTimeperiod :348-362, including the single-start fallback to Unit of Measure. */
function hoursPerTimeperiod(starts, unit) {
  const sorted = [...new Set(starts.filter((value) => typeof value === "string" && value.length === 10))].sort(
    (a, b) => a.localeCompare(b),
  );
  if (!sorted.length) return null;
  let intervalDays;
  if (sorted.length > 1) {
    const gap = Math.round((Date.parse(`${sorted[1]}T00:00:00Z`) - Date.parse(`${sorted[0]}T00:00:00Z`)) / 86_400_000);
    intervalDays = gap > 0 ? gap : unitIntervalDays(unit);
  } else {
    intervalDays = unitIntervalDays(unit);
  }
  return Math.max(1, workingDaysInInterval(sorted[0], intervalDays)) * 8;
}

/** Mirrors positiveDecimalText :308-316. */
function positiveDecimalText(value) {
  if (typeof value !== "string") return null;
  const trimmed = value.trim();
  if (!/^\d+(\.\d+)?$/.test(trimmed)) return null;
  return Number.parseFloat(trimmed) > 0 ? trimmed : null;
}

/** Mirrors activityUsageAverageDivisor :379-415, returning the English reason the dialog paints. */
function divisorFor(options, starts) {
  if (!options.calculateAverage) return { divisor: null, basis: null, reason: null };
  if (options.baseOnHoursPerTimeperiod) {
    const auto = hoursPerTimeperiod(starts, options.unitOfMeasure);
    if (auto !== null) return { divisor: auto, basis: "hours", reason: null };
    const manual = options.divideIntervalTotalsBy === null ? null : Number.parseFloat(options.divideIntervalTotalsBy);
    if (manual !== null && manual > 0) {
      return {
        divisor: manual,
        basis: "manual",
        reason: "No stored period interval could be read, so the typed increment is used instead of the automatic hours per timeperiod.",
      };
    }
    return {
      divisor: null,
      basis: null,
      reason: "No stored period interval could be read and no increment is typed, so interval totals are shown undivided.",
    };
  }
  const manual = options.divideIntervalTotalsBy === null ? null : Number.parseFloat(options.divideIntervalTotalsBy);
  if (manual !== null && manual > 0) return { divisor: manual, basis: "manual", reason: null };
  return {
    divisor: null,
    basis: null,
    reason: "Calculate Average is marked but Divide Interval Totals By holds no positive number, so interval totals are shown undivided.",
  };
}

const REASON_NO_POSITIVE = "Calculate Average is marked but Divide Interval Totals By holds no positive number, so interval totals are shown undivided.";

/**
 * What the served pane must paint, from the seeded rows and the dialog's state. Cells are the divided stored
 * sums; the row total, the period foot and the grand total are sums of those DIVIDED numbers, which is what
 * workspace-activity-usage.ts:336, :339-344 and :352 do - and what an oracle that divided the totals instead
 * would get wrong, which is why stored_divided_total is recorded alongside it.
 */
function expectedSheet(periods, options) {
  const starts = [...new Set(periods.map((row) => row.period_start))].sort((a, b) => a.localeCompare(b));
  const activities = [...new Set(periods.map((row) => row.activity_id))];
  const average = divisorFor(options, starts);
  const divides = average.divisor !== null && average.divisor !== 1;
  const rows = [];
  const byField = {};
  for (const fieldId of FIELDS) {
    const key = fieldId === "budgeted_units" ? "units" : "cost";
    const fieldRows = activities.map((activityId) => {
      const cells = starts.map((period_start) => {
        const stored = addDecimalText(
          periods
            .filter((row) => row.activity_id === activityId && row.period_start === period_start)
            .map((row) => String(row[key])),
        );
        return {
          period_start,
          stored,
          value: stored !== null && divides ? divideDecimalText(stored, average.divisor ?? 1) : stored,
        };
      });
      const storedTotal = addDecimalText(cells.map((cell) => cell.stored));
      const row = {
        activityId,
        fieldId,
        cells,
        total: addDecimalText(cells.map((cell) => cell.value)),
        dividedStoredTotal:
          storedTotal !== null && divides ? divideDecimalText(storedTotal, average.divisor ?? 1) : storedTotal,
      };
      rows.push(row);
      return row;
    });
    byField[fieldId] = {
      periodTotals: starts.map((period_start) => ({
        period_start,
        value: addDecimalText(fieldRows.map((row) => row.cells.find((cell) => cell.period_start === period_start)?.value ?? null)),
      })),
      grandTotal: addDecimalText(fieldRows.map((row) => row.total)),
    };
  }
  return { starts, average, divides, rows, byField };
}

/** The state the dialog defaults to, so scenario 01 can compare the painted sheet against nothing applied. */
const DEFAULTS = { calculateAverage: false, divideIntervalTotalsBy: null, baseOnHoursPerTimeperiod: false, unitOfMeasure: "days" };

/* ------------------------------------------------------------------ *
 * In-page readers
 * ------------------------------------------------------------------ */

/** The painted pane: rows, cells, totals, divisor stamps, controls and any editor inside the sheet. */
async function sheetState(page) {
  return pageEval(page, `(() => {
    const top = document.querySelector("#cp-usage-top");
    const surface = top?.querySelector('[data-usage-view="spreadsheet"]') ?? null;
    const source = top?.querySelector("[data-usage-source]") ?? null;
    const value = (node) => (node && node.dataset.value !== undefined ? (node.dataset.value === "" ? null : node.dataset.value) : null);
    const rows = [...(top?.querySelectorAll("[data-usage-row]") ?? [])].map((row) => ({
      activityId: row.dataset.activityId ?? null,
      fieldId: row.dataset.usageField ?? null,
      cells: [...row.querySelectorAll("[data-usage-cell]")].map((cell) => ({
        period: cell.dataset.periodStart ?? null,
        value: cell.dataset.value === "" ? null : cell.dataset.value ?? null,
        text: (cell.textContent || "").trim(),
      })),
      total: value(row.querySelector("[data-usage-row-total-cell]")),
      totalAttr: (row.dataset.usageRowTotal ?? "") === "" ? null : row.dataset.usageRowTotal,
    }));
    const foot = [...(top?.querySelectorAll("[data-usage-total-row]") ?? [])].map((row) => ({
      fieldId: row.dataset.usageField ?? null,
      cells: [...row.querySelectorAll("[data-usage-period-total]")].map((cell) => ({
        period: cell.dataset.periodStart ?? null,
        value: cell.dataset.value === "" ? null : cell.dataset.value,
      })),
      grandTotal: value(row.querySelector("[data-usage-grand-total]")),
    }));
    const editors = [...(top?.querySelectorAll('input, textarea, select, [contenteditable="true"], [contenteditable=""]') ?? [])]
      .map((node) => ({
        tag: node.tagName.toLowerCase(),
        scope: node.hasAttribute("data-usage-scope"),
        identity: node.hasAttribute("data-usage-scope") ? "data-usage-scope"
          : node.hasAttribute("data-usage-metric") ? "data-usage-metric" : null,
        ce: (node.getAttribute("contenteditable") || "").toLowerCase() === "true",
      }));
    return {
      topPresent: Boolean(top),
      periods: [...(top?.querySelectorAll("[data-usage-period]") ?? [])].map((cell) => cell.dataset.usagePeriod ?? null),
      rows,
      foot,
      surfaceDivisor: surface?.dataset.usageAvgDivisor ?? null,
      sourceDivisor: source?.dataset.usageAvgDivisor ?? null,
      sourceText: (source?.textContent || "").replace(/\\s+/g, " ").trim(),
      hasOptionsButton: Boolean(top?.querySelector("[data-usage-options-open]")),
      optionsLabel: (top?.querySelector("[data-usage-options-open]")?.textContent || "").trim(),
      hasFieldsButton: Boolean(top?.querySelector("[data-usage-fields-open]")),
      fieldsSummary: (top?.querySelector("[data-usage-fields-summary]")?.textContent || "").replace(/\\s+/g, " ").trim(),
      editors,
      cellCount: (top?.querySelectorAll("[data-usage-cell]") ?? []).length,
    };
  })()`);
}

/** The dialog body as one comparable signature, plus each control's painted state. */
async function optionsState(page) {
  return pageEval(page, `(() => {
    const dialogs = [...document.querySelectorAll("[data-usage-options-dialog]")];
    if (!dialogs.length) return { present: false, count: 0, signature: null };
    const dialog = dialogs[0];
    const body = dialog.querySelector("[data-usage-options-body]");
    const control = (name) => {
      const node = body?.querySelector('[data-usage-option="' + name + '"]');
      if (!node) return null;
      return {
        tag: node.tagName.toLowerCase(),
        type: node.getAttribute("type") ?? null,
        inputmode: node.getAttribute("inputmode") ?? null,
        checked: node.tagName === "INPUT" && node.type === "checkbox" ? node.checked : null,
        value: node.value ?? null,
        readonly: node.hasAttribute("readonly"),
        options: node.tagName === "SELECT" ? [...node.options].map((entry) => entry.value + (entry.selected ? "*" : "")) : null,
        ariaLabel: node.getAttribute("aria-label") ?? null,
      };
    };
    const buttons = [...(body?.querySelectorAll("[data-usage-options-default],[data-usage-options-cancel],[data-usage-options-apply],[data-usage-options-ok]") ?? [])]
      .map((node) => ({
        key: node.hasAttribute("data-usage-options-default") ? "default"
          : node.hasAttribute("data-usage-options-cancel") ? (node.classList.contains("cp-usage-options-close") ? "close" : "cancel")
          : node.hasAttribute("data-usage-options-apply") ? "apply" : "ok",
        label: (node.textContent || "").trim(),
      }));
    const labels = [...(body?.querySelectorAll("label") ?? [])].map((node) => (node.textContent || "").replace(/\\s+/g, " ").trim());
    const read = {
      present: true,
      count: dialogs.length,
      open: dialog.open === true,
      underTopPane: Boolean(dialog.closest("#cp-usage-top")),
      paneScopedQuery: document.querySelector("#cp-usage-top [data-usage-options-dialog]") !== null,
      fieldsets: body?.querySelectorAll("fieldset").length ?? 0,
      head: (dialog.querySelector(".cp-usage-options-head strong")?.textContent || "").replace(/\\s+/g, " ").trim(),
      legend: (body?.querySelector("legend")?.textContent || "").trim(),
      labels,
      calculateAverage: control("calculateAverage"),
      baseOnHours: control("baseOnHoursPerTimeperiod"),
      divide: control("divideIntervalTotalsBy"),
      unit: control("unitOfMeasure"),
      state: (body?.querySelector("[data-usage-options-state]")?.textContent || "").replace(/\\s+/g, " ").trim(),
      note: (body?.querySelector(".cp-usage-options-note")?.textContent || "").replace(/\\s+/g, " ").trim(),
      buttons,
    };
    read.signature = JSON.stringify({ ...read, present: undefined, count: undefined, open: undefined });
    return read;
  })()`);
}

async function pressOptionsButton(page) {
  const OPENED = 'document.querySelectorAll("[data-usage-options-dialog]").length === 1 && document.querySelector("[data-usage-options-dialog]")?.open === true';
  const seen = [];
  for (let attempt = 1; attempt <= 3; attempt += 1) {
    await clickVisible(page, "#cp-usage-top [data-usage-options-open]", "Spreadsheet Options button");
    try {
      await page.waitFor(OPENED, `spreadsheet options dialog (attempt ${attempt})`, 4000);
      await sleep(300);
      return;
    } catch (error) {
      seen.push({ attempt, error: String(error?.message ?? error) });
      await sleep(600);
    }
  }
  await page.waitFor(OPENED, `spreadsheet options dialog, after ${JSON.stringify(seen)}`);
  await sleep(300);
}

/** Sets one dialog control the way a user does: value, then the change event the handler listens for (:837). */
async function setOption(page, name, value) {
  const done = await pageEval(page, `(() => {
    const node = document.querySelector('[data-usage-option="' + ${JSON.stringify(name)} + '"]');
    if (!node) return { found: false };
    const isCheck = node.type === "checkbox";
    if (isCheck) node.checked = ${JSON.stringify(Boolean(value))};
    else node.value = ${JSON.stringify(String(value))};
    node.dispatchEvent(new Event("change", { bubbles: true }));
    return { found: true, isCheck };
  })()`);
  assert(done?.found, `the dialog carries no [data-usage-option="${name}"] control`);
  await sleep(450);
}

async function pressDialogButton(page, key) {
  const SELECTORS = {
    default: '[data-usage-options-dialog] [data-usage-options-default]',
    cancel: '[data-usage-options-dialog] button[data-usage-options-cancel]:not(.cp-usage-options-close)',
    apply: '[data-usage-options-dialog] [data-usage-options-apply]',
    ok: '[data-usage-options-dialog] [data-usage-options-ok]',
    close: '[data-usage-options-dialog] .cp-usage-options-close',
  };
  const selector = SELECTORS[key];
  assert(selector, `unknown dialog button ${key}`);
  const pressed = await pageEval(page, `(() => {
    const node = [...document.querySelectorAll(${JSON.stringify(selector)})]
      .find((entry) => entry.getClientRects().length > 0);
    if (!node) return "missing";
    node.click();
    return "clicked";
  })()`);
  assert(pressed === "clicked", `the dialog's ${key} control (${selector}) is not clickable: ${pressed}`);
  await sleep(800);
}

async function closeDialog(page) {
  await pageEval(page, `(() => {
    document.querySelectorAll("[data-usage-options-dialog]").forEach((node) => node.remove());
    return true;
  })()`);
  await sleep(250);
}

/** Opens the dialog through the sheet's own shortcut menu, the route Help Ch.7 describes (:19781-19782). */
async function pressSheetMenuOptions(page) {
  const dispatched = await pageEval(page, `(() => {
    const cell = document.querySelector("#cp-usage-top [data-usage-cell]");
    if (!cell) return "no-cell";
    const box = cell.getBoundingClientRect();
    cell.dispatchEvent(new MouseEvent("contextmenu", {
      bubbles: true, cancelable: true, view: window,
      clientX: Math.round(box.left + box.width / 2), clientY: Math.round(box.top + box.height / 2),
    }));
    return "dispatched";
  })()`);
  assert(dispatched === "dispatched", `the sheet offered no cell to right-click: ${dispatched}`);
  await sleep(700);
  const items = await pageEval(page, `(() => [...document.querySelectorAll(".cp-context-menu-portal [data-activity-menu-command]")]
    .map((node) => ({ command: node.dataset.activityMenuCommand, label: (node.textContent || "").replace(/\\s+/g, " ").trim() })))()`);
  const pressed = await pageEval(page, `(() => {
    const node = document.querySelector('.cp-context-menu-portal [data-activity-menu-command="usage-spreadsheet-options"]');
    if (!node) return "missing";
    node.click();
    return "clicked";
  })()`);
  assert(
    pressed === "clicked",
    `the sheet's shortcut menu does not offer Spreadsheet Options; the menu that opened carries ${JSON.stringify(items.map((item) => item.command))}`,
  );
  await sleep(900);
  return items;
}

async function seed(page, periods) {
  const result = await pageEval(page, `(async () => {
    const base = "/api/projects/${PROJECT}/p6/";
    const out = [];
    const post = async (path, body) => {
      const response = await fetch(base + path, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify(body),
      });
      let payload = null;
      try { payload = await response.json(); } catch { payload = null; }
      out.push({ path, status: response.status, ok: response.ok, code: payload?.code ?? null });
    };
    for (const assignment of ${JSON.stringify(ASSIGNMENTS)}) {
      await post("resource-assignments", {
        contract_version: "p6-resource-write-api.v1",
        assignment_id: assignment.assignment_id,
        activity_id: assignment.activity_id,
        resource_id: "${RESOURCE}",
        role_id: null,
        units: assignment.units,
        unit: "hour",
        planned_cost: assignment.planned_cost,
        currency: "USD",
        calendar_id: null,
        calendar_version: null,
        note: "ACT-015 spreadsheet-options E2E fixture",
      });
    }
    for (const period of ${JSON.stringify(periods)}) {
      await post("resource-assignment-periods", {
        assignment_id: period.assignment_id,
        activity_id: period.activity_id,
        resource_id: "${RESOURCE}",
        period_start: period.period_start,
        units: period.units,
        cost: period.cost,
      });
    }
    return out;
  })()`);
  const failed = result.filter((entry) => !entry.ok && !(entry.code === "ALREADY_EXISTS" || entry.status === 409));
  assert(failed.length === 0, `seed writes failed: ${JSON.stringify(failed.slice(0, 3))}`);
  return result.map((entry) => [entry.path, entry.status]);
}

/** The stored facts straight from the service - what the dialog must never change.
 *
 *  The read API wraps each row: _period_dto (src/construction_pm/p6_resource_read_api.py:112-130) returns
 *  {contract_version, kind, scope, period: {activity_id, period_start, units, cost, ...}} and the route hands
 *  that list back untouched (src/construction_pm/http/project_lifecycle_routes.py:9928), so the fields live one
 *  level down. Unwrapping with `item.period ?? item` is what apps/web/e2e/activity-usage-v26.mjs:272 and
 *  apps/web/e2e/assignments-v26.mjs:283 already do; reading the fields off the wrapper yields an all-undefined
 *  object per row, which is what made the first dispatch of this harness report
 *  "the service no longer holds the stored fact: {}".
 */
async function storedRows(page) {
  return pageEval(page, `(async () => {
    const response = await fetch("/api/projects/${PROJECT}/p6/resource-assignment-periods");
    const payload = await response.json();
    return (payload.periods ?? []).map((entry) => {
      const item = entry.period ?? entry;
      return {
        activity_id: item.activity_id,
        period_start: item.period_start,
        units: item.units,
        cost: item.cost,
      };
    });
  })()`);
}

async function readOptionsStorage(page) {
  return pageEval(page, `(() => {
    const keys = Object.keys(localStorage).filter((key) => key.startsWith(${JSON.stringify(OPTIONS_PREFIX)}));
    const key = keys[0] ?? null;
    let value = null;
    if (key) { try { value = JSON.parse(localStorage.getItem(key)); } catch { value = null; } }
    return { keys, key, value };
  })()`);
}

/** Every painted number in the pane, keyed activity|field|period, so a red can name the number. */
function paintedCells(state) {
  const out = {};
  for (const row of state.rows) {
    for (const cell of row.cells) out[`${row.activityId}|${row.fieldId}|${cell.period}`] = cell.value;
    out[`${row.activityId}|${row.fieldId}|ROW`] = row.total;
    out[`${row.activityId}|${row.fieldId}|ROW_ATTR`] = row.totalAttr;
  }
  for (const foot of state.foot) {
    for (const cell of foot.cells) out[`FOOT|${foot.fieldId}|${cell.period}`] = cell.value;
    out[`FOOT|${foot.fieldId}|GRAND`] = foot.grandTotal;
  }
  return out;
}

function oracleCells(expected) {
  const out = {};
  for (const row of expected.rows) {
    for (const cell of row.cells) out[`${row.activityId}|${row.fieldId}|${cell.period_start}`] = cell.value;
    out[`${row.activityId}|${row.fieldId}|ROW`] = row.total;
    out[`${row.activityId}|${row.fieldId}|ROW_ATTR`] = row.total;
  }
  for (const fieldId of Object.keys(expected.byField)) {
    for (const cell of expected.byField[fieldId].periodTotals) out[`FOOT|${fieldId}|${cell.period_start}`] = cell.value;
    out[`FOOT|${fieldId}|GRAND`] = expected.byField[fieldId].grandTotal;
  }
  return out;
}

function compareCells(painted, oracle) {
  const keys = [...new Set([...Object.keys(painted), ...Object.keys(oracle)])];
  const mismatches = [];
  for (const key of keys) {
    const left = painted[key] === undefined ? "<absent>" : painted[key];
    const right = oracle[key] === undefined ? "<absent>" : oracle[key];
    if (String(left) !== String(right)) mismatches.push(`${key} painted=${String(left)} oracle=${String(right)}`);
  }
  return mismatches;
}

/* ------------------------------------------------------------------ *
 * The walk
 * ------------------------------------------------------------------ */

async function main() {
  const witness = await ensurePreview(baseUrl, log);
  baseUrl = witness.baseUrl;
  const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);
  if (!(health.status === "ok" || health.status === 200)) throw new Error(`preview health ${JSON.stringify(health)}`);

  const chrome = await launchChrome();
  const page = new Page(chrome.cdp);
  let threw = null;
  let report = null;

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
    if (!url.includes("/api/")) return;
    if (params.response.status >= 500) apiFailures.push({ status: params.response.status, url });
    if (String(params.request?.method ?? "GET") === "GET") apiReads.push(url.replace(baseUrl, ""));
  });
  page.cdp.on("Network.requestWillBeSent", (params) => {
    const method = params.request?.method ?? "";
    const url = params.request?.url ?? "";
    if (!url.includes("/api/")) return;
    if (method === "GET" || method === "OPTIONS") return;
    apiWrites.push({ method, url: url.replace(baseUrl, ""), at: new Date().toISOString() });
  });

  let seeded = [];
  let finalOracle = null;
  try {
    report = {
      contract: "cubi-usage-spreadsheet-options-v26.v1",
      baseUrl,
      gitHead: gitHead(),
      testedCodeSha,
      capturedAt: new Date().toISOString(),
      project: PROJECT,
      seededAssignments: ASSIGNMENTS.map((item) => item.assignment_id),
      seedPhaseOne: PERIODS_ONE.map((item) => [item.activity_id, item.period_start, item.units, item.cost]),
      seedPhaseTwo: PERIODS_MORE.map((item) => [item.activity_id, item.period_start, item.units, item.cost]),
      helpAuthority: {
        dialog: "ch.14 printed p.167 of 187 (pages.txt:36592-36605; footer :36623; chapter marker :36573)",
        calculateAverage: ":36595-36596",
        divideIntervalTotalsBy: ":36597-36598",
        baseOnHoursPerTimeperiod: ":36599-36604",
        unitOfMeasure: ":36605",
        readOnly: "ch.7 printed p.38 of 48 (:19716)",
        shortcutMenu: "ch.7 :19781-19782",
      },
      oracleConstants: {
        singleStartDays: hoursPerTimeperiod(["2026-10-01"], "days"),
        singleStartHours: hoursPerTimeperiod(["2026-10-01"], "hours"),
        singleStartWeeks: hoursPerTimeperiod(["2026-10-01"], "weeks"),
        threeStarts: hoursPerTimeperiod(["2026-10-01", "2026-11-01", "2026-12-01"], "days"),
        workingDaysInOctober2026: workingDaysInInterval("2026-10-01", 31),
        weekdayOf2026_10_01: new Date(Date.parse("2026-10-01T00:00:00Z")).getUTCDay(),
      },
      scenarios,
      screenshots,
      exceptions,
      consoleErrors,
      apiFailures,
      apiWrites,
    };

    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await sleep(400);
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, "form", "login");
    await pageEval(page, `(() => {
      const button = [...document.querySelectorAll("form button")].find((item) => (item.textContent || "").trim().startsWith("Planner"));
      if (!button) return false;
      button.click();
      return true;
    })()`);
    await page.waitForSelector('[data-project-id="preview-rps-01"]', "project selection");
    await page.click('[data-project-id="preview-rps-01"]');
    await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows");
    await sleep(1400);
    await setLanguage(page, "en");
    assert((await storedRows(page)).length === 0, "the reset preview already stores assignment periods");
    seeded = await seed(page, PERIODS_ONE);
    assert((await storedRows(page)).length === PERIODS_ONE.length, "phase-one seeding did not store its one period");
    await page.reload("#cp-activity-grid tbody tr[data-activity-id]", "reload after seeding");
    await sleep(1200);
    await showTopSpreadsheet(page);

    await scenario("01", "the sheet's Spreadsheet Options command opens exactly one dialog carrying Help's four controls at the product's defaults", async () => {
      const before = await sheetState(page);
      assert(before.topPresent && before.cellCount > 0, "the top sheet is not painted before the dialog is opened");
      assert(before.hasOptionsButton, "the spreadsheet half carries no [data-usage-options-open] control");
      assert(before.optionsLabel === "Spreadsheet Options…", `the command is labelled "${before.optionsLabel}"`);
      assert(before.hasFieldsButton, "the Spreadsheet Fields command is missing beside it");
      // The summary is written through activityUsageFieldLabel -> industrySayArgs (:196-199), so its wording is
      // the project's terminology profile, not a literal. The field identities are the stable claim.
      assert(/^Fields: .+, .+/.test(before.fieldsSummary), `the field summary reads "${before.fieldsSummary}"`);
      assert(JSON.stringify([...new Set(before.rows.map((row) => row.fieldId))]) === JSON.stringify(FIELDS),
        `the default spreadsheet fields are ${JSON.stringify([...new Set(before.rows.map((row) => row.fieldId))])}`);
      assert(before.rows.length === FIELDS.length * 1 && before.rows.every((row) => row.activityId === "A130"),
        `phase one should paint the one activity that stores a period, rows are ${JSON.stringify(before.rows.map((row) => [row.activityId, row.fieldId]))}`);
      assert(before.surfaceDivisor === null && before.sourceDivisor === null, "a divisor is stamped before anything was marked");
      const unmarked = expectedSheet(PERIODS_ONE, DEFAULTS);
      assert(unmarked.average.divisor === null, "the oracle divides with nothing marked");
      const beforeMismatch = compareCells(paintedCells(before), oracleCells(unmarked));
      assert(beforeMismatch.length === 0, `unmarked cells are not the stored sums: ${JSON.stringify(beforeMismatch.slice(0, 4))}`);

      await pressOptionsButton(page);
      const dialog = await optionsState(page);
      assert(dialog.present && dialog.count === 1, `the press produced ${dialog.count} dialogs`);
      assert(dialog.open, "the dialog is in the document but not open");
      assert(dialog.underTopPane === false && dialog.paneScopedQuery === false,
        "the dialog mounted inside #cp-usage-top, although workspace-view.ts:3716-3726 passes the render container as host");
      assert(dialog.head === "Spreadsheet Options", `the head reads "${dialog.head}"`);
      assert(dialog.fieldsets === 1, `Help names one dialog and the body paints ${dialog.fieldsets} fieldsets`);
      assert(dialog.legend === "Calculate Average", `the fieldset legend reads "${dialog.legend}"`);
      assert(dialog.labels.length === 4, `Help names four controls and the body paints ${dialog.labels.length} labels: ${JSON.stringify(dialog.labels)}`);
      for (const expected of ["Calculate Average", "Base on Hours Per Timeperiod", "Divide Interval Totals By", "Unit of Measure"]) {
        assert(dialog.labels.some((label) => label.includes(expected)), `no label reads "${expected}"; labels are ${JSON.stringify(dialog.labels)}`);
      }
      assert(dialog.calculateAverage?.type === "checkbox" && dialog.calculateAverage.checked === false, `Calculate Average is ${JSON.stringify(dialog.calculateAverage)}`);
      assert(dialog.baseOnHours?.type === "checkbox" && dialog.baseOnHours.checked === false, `Base on Hours Per Timeperiod is ${JSON.stringify(dialog.baseOnHours)}`);
      assert(dialog.divide?.type === "text" && dialog.divide.inputmode === "decimal" && dialog.divide.value === "" && dialog.divide.readonly === false,
        `the Divide field is ${JSON.stringify(dialog.divide)}; :763-768 renders type=text inputmode=decimal and readonly only under Base on Hours Per Timeperiod`);
      assert(JSON.stringify(dialog.unit?.options) === JSON.stringify(["hours", "days*", "weeks"]), `Unit of Measure options are ${JSON.stringify(dialog.unit?.options)}`);
      assert(dialog.state === "Interval totals are shown as stored sums.", `the state line reads "${dialog.state}"`);
      assert(dialog.note === "Averages divide the stored interval totals for display; the stored period facts are not changed.",
        `the note reads "${dialog.note}"`);
      assert(dialog.buttons.length === 5, `the dialog footer plus the close control should be five buttons, found ${JSON.stringify(dialog.buttons)}`);
      for (const key of ["default", "cancel", "apply", "ok", "close"]) {
        assert(dialog.buttons.some((button) => button.key === key), `the dialog carries no ${key} control: ${JSON.stringify(dialog.buttons)}`);
      }
      await capture(page, "01-options-dialog-defaults");
      return {
        labels: dialog.labels,
        buttons: dialog.buttons.map((button) => `${button.key}:${button.label}`),
        state: dialog.state,
        note: dialog.note,
        commandLabel: before.optionsLabel,
        mountedUnderTopPane: dialog.underTopPane,
        cellsBefore: before.cellCount,
        seedWrites: seeded.length,
      };
    });

    await scenario("02", "with one stored interval, Base on Hours Per Timeperiod shows the increments Help prints and the served sheet divides by them", async () => {
      await setOption(page, "calculateAverage", true);
      const marked = await optionsState(page);
      assert(marked.state === REASON_NO_POSITIVE, `marking alone reads "${marked.state}"`);
      await setOption(page, "baseOnHoursPerTimeperiod", true);
      const auto = await optionsState(page);
      assert(auto.divide?.readonly === true, "the Divide field stays writable while Base on Hours Per Timeperiod is marked");
      assert(auto.divide?.value === "8", `Help prints 8h for a Day interval (:36602-36604) and the field shows ${String(auto.divide?.value)}`);
      assert(auto.state === "Each interval total is divided by 8 (hours per timeperiod).", `the state line reads "${auto.state}"`);

      await setOption(page, "unitOfMeasure", "weeks");
      const asWeeks = await optionsState(page);
      assert(asWeeks.divide?.value === "40", `Help prints 40h for a week interval and the field shows ${String(asWeeks.divide?.value)}`);
      await setOption(page, "unitOfMeasure", "hours");
      const asHours = await optionsState(page);
      assert(asHours.divide?.value === "8", `an Hour interval over one working day should read 8h, field shows ${String(asHours.divide?.value)}`);
      await setOption(page, "unitOfMeasure", "days");
      const backToDays = await optionsState(page);
      assert(backToDays.divide?.value === "8", `returning to Days lost the increment (${String(backToDays.divide?.value)})`);

      const writesBefore = apiWrites.length;
      await pressDialogButton(page, "apply");
      const stillOpen = await optionsState(page);
      assert(stillOpen.present && stillOpen.open, "Apply closed the dialog, although :858-860 calls onApply without closing");
      const choice = { calculateAverage: true, divideIntervalTotalsBy: null, baseOnHoursPerTimeperiod: true, unitOfMeasure: "days" };
      const painted = await sheetState(page);
      const mismatch = compareCells(paintedCells(painted), oracleCells(expectedSheet(PERIODS_ONE, choice)));
      assert(mismatch.length === 0, `dividing by 8 does not follow the oracle: ${JSON.stringify(mismatch.slice(0, 6))}`);
      assert(painted.surfaceDivisor === "8" && painted.sourceDivisor === "8",
        `the divisor stamps are surface=${String(painted.surfaceDivisor)} source=${String(painted.sourceDivisor)}`);
      assert(/total by 8/.test(painted.sourceText), `the source note does not name the increment: "${painted.sourceText}"`);
      assert(apiWrites.length === writesBefore, `Apply issued ${apiWrites.length - writesBefore} API write(s); averaging is a stored preference only`);
      await capture(page, "02-hours-per-timeperiod-divides");
      return {
        fieldValues: { days: auto.divide?.value, weeks: asWeeks.divide?.value, hours: asHours.divide?.value },
        state: auto.state,
        divisor: painted.surfaceDivisor,
        cells: painted.rows.map((row) => [row.activityId, row.fieldId, row.cells.map((cell) => cell.value ?? "-").join("/"), row.total]),
        applyKeepsDialogOpen: stillOpen.open === true,
        writesOnApply: apiWrites.length - writesBefore,
      };
    });

    await scenario("03", "a typed increment divides the served cells, and the automatic field becomes writable again when its basis is unmarked", async () => {
      await setOption(page, "baseOnHoursPerTimeperiod", false);
      const freed = await optionsState(page);
      assert(freed.divide?.readonly === false, "unmarking Base on Hours Per Timeperiod left the Divide field readonly");
      assert(freed.divide?.value === "", `the automatic 8 stayed painted after its basis was unmarked: "${freed.divide?.value}"`);
      assert(freed.state === REASON_NO_POSITIVE, `unmarking the basis reads "${freed.state}"`);
      await setOption(page, "divideIntervalTotalsBy", "4");
      const typed = await optionsState(page);
      assert(typed.divide?.value === "4", `the typed increment reads back as ${String(typed.divide?.value)}`);
      assert(typed.state === "Each interval total is divided by 4.", `the state line reads "${typed.state}"`);
      await pressDialogButton(page, "apply");
      const painted = await sheetState(page);
      const expected = expectedSheet(PERIODS_ONE, { calculateAverage: true, divideIntervalTotalsBy: "4", baseOnHoursPerTimeperiod: false, unitOfMeasure: "days" });
      const mismatch = compareCells(paintedCells(painted), oracleCells(expected));
      assert(mismatch.length === 0, `dividing by 4 does not follow the oracle: ${JSON.stringify(mismatch.slice(0, 6))}`);
      assert(painted.surfaceDivisor === "4", `the surface stamps ${String(painted.surfaceDivisor)}`);
      assert(painted.rows.every((row) => row.cells.every((cell) => cell.text === (cell.value ?? "—"))),
        "a painted cell disagrees with its own data-value attribute");
      const storedBack = await storedRows(page);
      const seeded = storedBack.find((entry) => entry.activity_id === PERIODS_ONE[0].activity_id
        && entry.period_start === PERIODS_ONE[0].period_start);
      assert(storedBack.length === PERIODS_ONE.length && seeded?.units === "5" && seeded?.cost === "500",
        `the service no longer holds the stored fact: ${JSON.stringify(seeded ?? storedBack[0] ?? null)}`);
      await capture(page, "03-typed-increment-divides");
      return {
        state: typed.state,
        divisor: painted.surfaceDivisor,
        cells: painted.rows.map((row) => [row.activityId, row.fieldId, row.cells.map((cell) => cell.value ?? "-").join("/"), row.total]),
        sourceText: painted.sourceText,
        storedUnchanged: storedBack,
      };
    });

    await scenario("04", "an increment that is not a positive number is rejected without disturbing the last good one, and 1 stamps a divisor that divides nothing", async () => {
      const retained = [];
      for (const raw of ["0", "-2", "abc", "1.5.5"]) {
        await setOption(page, "divideIntervalTotalsBy", raw);
        const after = await optionsState(page);
        const painted = await sheetState(page);
        retained.push({ raw, field: after.divide?.value, state: after.state, divisor: painted.surfaceDivisor });
        assert(after.divide?.value === "4", `typing "${raw}" left the field at "${String(after.divide?.value)}"; :844-846 keeps the last positive value for non-blank garbage`);
        assert(after.state === "Each interval total is divided by 4.", `typing "${raw}" reads "${after.state}"`);
        assert(painted.surfaceDivisor === "4", `typing "${raw}" repainted the pane before Apply (stamp ${String(painted.surfaceDivisor)})`);
      }
      for (const blank of ["", " "]) {
        await setOption(page, "divideIntervalTotalsBy", blank);
        const after = await optionsState(page);
        assert(after.divide?.value === "", `typing "${blank}" left the field at "${String(after.divide?.value)}"; :844-846 clears a blank draft`);
        assert(after.state === REASON_NO_POSITIVE, `a blank increment reads "${after.state}"`);
      }
      await pressDialogButton(page, "apply");
      const undivided = await sheetState(page);
      assert(undivided.surfaceDivisor === null, `Applying a blank increment left a divisor stamped (${String(undivided.surfaceDivisor)})`);
      const stored = expectedSheet(PERIODS_ONE, DEFAULTS);
      const mismatch = compareCells(paintedCells(undivided), oracleCells(stored));
      assert(mismatch.length === 0, `an empty increment changed a cell: ${JSON.stringify(mismatch.slice(0, 4))}`);

      await setOption(page, "divideIntervalTotalsBy", "1");
      const byOne = await optionsState(page);
      assert(byOne.state === "Each interval total is divided by 1.", `the state line for 1 reads "${byOne.state}"`);
      await pressDialogButton(page, "apply");
      const paintedOne = await sheetState(page);
      assert(paintedOne.surfaceDivisor === "1", "divisor 1 is not stamped, although :486-488 checks divisor !== null and only :303 declines to divide");
      const unchanged = compareCells(paintedCells(paintedOne), oracleCells(stored));
      assert(unchanged.length === 0, `dividing by 1 changed a cell, although :303 treats divisor === 1 as no division: ${JSON.stringify(unchanged.slice(0, 4))}`);
      await capture(page, "04-invalid-increments-rejected");
      return { retained, oneStamped: paintedOne.surfaceDivisor, oneState: byOne.state, oneCells: paintedOne.rows.map((row) => row.cells.map((cell) => cell.value).join("/")) };
    });

    await scenario("05", "once the stored starts define the interval the increment follows them instead of Unit of Measure, and the row total is the sum of divided cells", async () => {
      const more = await seed(page, PERIODS_MORE);
      seeded = seeded.concat(more);
      await page.reload("#cp-activity-grid tbody tr[data-activity-id]", "reload after the second seed phase");
      await sleep(1200);
      await showTopSpreadsheet(page);
      const starts = [...new Set(ALL_PERIODS.map((row) => row.period_start))].sort();
      assert(JSON.stringify(starts) === JSON.stringify(["2026-10-01", "2026-11-01", "2026-12-01"]), `period columns ${JSON.stringify(starts)}`);
      assert(hoursPerTimeperiod(starts, "days") === 176, `a 31-day interval from 2026-10-01 holds ${workingDaysInInterval(starts[0], 31)} working days, so the oracle reads ${hoursPerTimeperiod(starts, "days")}`);

      await pressOptionsButton(page);
      await setOption(page, "calculateAverage", true);
      await setOption(page, "baseOnHoursPerTimeperiod", true);
      const dialog = await optionsState(page);
      assert(dialog.divide?.value === "176", `the automatic field reads ${String(dialog.divide?.value)} where the stored starts say 176`);
      assert(dialog.state === "Each interval total is divided by 176 (hours per timeperiod).", `the state line reads "${dialog.state}"`);
      await setOption(page, "unitOfMeasure", "weeks");
      const asWeeks = await optionsState(page);
      assert(asWeeks.divide?.value === "176", "Unit of Measure overrode the interval the stored starts define, although :357-358 reads the interval from them");
      await setOption(page, "unitOfMeasure", "days");
      await pressDialogButton(page, "apply");
      const painted = await sheetState(page);
      const choice = { calculateAverage: true, divideIntervalTotalsBy: null, baseOnHoursPerTimeperiod: true, unitOfMeasure: "days" };
      const expected = expectedSheet(ALL_PERIODS, choice);
      const mismatch = compareCells(paintedCells(painted), oracleCells(expected));
      assert(mismatch.length === 0, `the three-column divided sheet does not follow the oracle: ${JSON.stringify(mismatch.slice(0, 8))}`);
      assert(JSON.stringify(painted.periods) === JSON.stringify(starts), `the painted period headers are ${JSON.stringify(painted.periods)}`);

      // The discriminating claim about :336. A130's cost cells are 500/176 = 2.84 and 300/176 = 1.7, so the
      // row prints 4.54; dividing the stored total 800/176 would print 4.55. A single rounding apart, and only
      // this seed separates them.
      const costRow = expected.rows.find((row) => row.activityId === "A130" && row.fieldId === "budgeted_cost");
      const paintedCost = painted.rows.find((row) => row.activityId === "A130" && row.fieldId === "budgeted_cost");
      assert(costRow.total !== costRow.dividedStoredTotal,
        `this seed no longer separates the readings (sum-of-divided ${costRow.total}, divided stored total ${costRow.dividedStoredTotal})`);
      assert(paintedCost.total === costRow.total,
        `the row total reads ${String(paintedCost.total)}; the sum of divided cells is ${costRow.total} and dividing the stored total would be ${costRow.dividedStoredTotal}`);
      assert(paintedCost.totalAttr === costRow.total, `tr[data-usage-row] stamps ${String(paintedCost.totalAttr)} while its cell reads ${String(paintedCost.total)}`);
      await capture(page, "05-interval-from-stored-starts");
      return {
        starts,
        workingDays: workingDaysInInterval(starts[0], 31),
        autoHours: 176,
        weeksKept: asWeeks.divide?.value,
        sumOfDivided: costRow.total,
        dividedStoredTotal: costRow.dividedStoredTotal,
        paintedRowTotal: paintedCost.total,
        cells: painted.rows.map((row) => [row.activityId, row.fieldId, row.cells.map((cell) => cell.value ?? "-").join("/"), row.total]),
        foot: painted.foot.map((foot) => [foot.fieldId, foot.cells.map((cell) => cell.value ?? "-").join("/"), foot.grandTotal]),
      };
    });

    await scenario("06", "the shortcut menu reaches the same dialog, OK persists through a reload, and Cancel, the close control and Default behave as the product wires them", async () => {
      const openSignature = (await optionsState(page)).signature;
      await closeDialog(page);
      const menuItems = await pressSheetMenuOptions(page);
      const commands = menuItems.map((item) => item.command);
      assert(commands.includes("usage-spreadsheet-options"), `the sheet menu offers ${JSON.stringify(commands)}`);
      assert(commands.includes("usage-fields"), "the sheet menu lost its Spreadsheet Fields row beside Options");
      const menuDialog = await optionsState(page);
      assert(menuDialog.present && menuDialog.count === 1, `the menu route opened ${menuDialog.count} dialogs`);
      assert(menuDialog.signature === openSignature, "the menu route and the button route paint different dialogs");

      await setOption(page, "baseOnHoursPerTimeperiod", false);
      await setOption(page, "divideIntervalTotalsBy", "7");
      const draft = await optionsState(page);
      assert(draft.state === "Each interval total is divided by 7.", `the draft state reads "${draft.state}"`);
      await pressDialogButton(page, "cancel");
      const afterCancel = await optionsState(page);
      assert(!afterCancel.present, "Cancel left the dialog in the document");
      const kept = await sheetState(page);
      assert(kept.surfaceDivisor === "176", `Cancel changed the pane, which now stamps ${String(kept.surfaceDivisor)}`);
      const cancelStorage = await readOptionsStorage(page);
      assert(cancelStorage.value?.baseOnHoursPerTimeperiod === true, `Cancel still stored the draft: ${JSON.stringify(cancelStorage.value)}`);

      await pressOptionsButton(page);
      await setOption(page, "baseOnHoursPerTimeperiod", false);
      await setOption(page, "divideIntervalTotalsBy", "7");
      await pressDialogButton(page, "ok");
      const afterOk = await optionsState(page);
      assert(!afterOk.present, "OK left the dialog mounted, although :861-865 closes before applying");
      const applied = await sheetState(page);
      assert(applied.surfaceDivisor === "7", `OK did not apply the typed increment (stamp ${String(applied.surfaceDivisor)})`);
      const stored = await readOptionsStorage(page);
      assert(stored.keys.length === 1 && stored.key.endsWith(`:${PROJECT}`),
        `the options key is not scoped to this project: ${JSON.stringify(stored.keys)}`);
      assert(stored.value?.divideIntervalTotalsBy === "7" && stored.value?.calculateAverage === true && stored.value?.baseOnHoursPerTimeperiod === false,
        `the stored options are ${JSON.stringify(stored.value)}`);

      await page.reload("#cp-activity-grid tbody tr[data-activity-id]", "reload keeps the stored averaging");
      await sleep(1300);
      await showTopSpreadsheet(page);
      const afterReload = await sheetState(page);
      assert(afterReload.surfaceDivisor === "7", `the reload lost the divisor (stamp ${String(afterReload.surfaceDivisor)})`);
      const reloaded = compareCells(paintedCells(afterReload), oracleCells(expectedSheet(ALL_PERIODS, {
        calculateAverage: true, divideIntervalTotalsBy: "7", baseOnHoursPerTimeperiod: false, unitOfMeasure: "days",
      })));
      assert(reloaded.length === 0, `the reloaded sheet disagrees with the oracle: ${JSON.stringify(reloaded.slice(0, 6))}`);

      await pressOptionsButton(page);
      await pressDialogButton(page, "default");
      const resetDraft = await optionsState(page);
      assert(resetDraft.calculateAverage?.checked === false && resetDraft.divide?.value === "" && resetDraft.unit?.value === "days",
        `Default left the draft at ${JSON.stringify({ ca: resetDraft.calculateAverage?.checked, dv: resetDraft.divide?.value, u: resetDraft.unit?.value })}`);
      assert(resetDraft.state === "Interval totals are shown as stored sums.", `the reset draft reads "${resetDraft.state}"`);
      const paneStillDivided = await sheetState(page);
      assert(paneStillDivided.surfaceDivisor === "7", "Default repainted the pane, although :854-857 only resets the draft");
      await pressDialogButton(page, "apply");
      const undone = await sheetState(page);
      assert(undone.surfaceDivisor === null, `Applying the defaults left ${String(undone.surfaceDivisor)}`);
      const undidMismatch = compareCells(paintedCells(undone), oracleCells(expectedSheet(ALL_PERIODS, DEFAULTS)));
      assert(undidMismatch.length === 0, `the pane is not back to stored sums: ${JSON.stringify(undidMismatch.slice(0, 4))}`);

      await pressOptionsButton(page);
      await setOption(page, "calculateAverage", true);
      await setOption(page, "divideIntervalTotalsBy", "9");
      await pressDialogButton(page, "close");
      const afterClose = await optionsState(page);
      assert(!afterClose.present, "the × close control left the dialog mounted, although :753 carries data-usage-options-cancel");
      const afterClosePane = await sheetState(page);
      assert(afterClosePane.surfaceDivisor === null, "the × close control applied the 9 it was shown");
      const closeStorage = await readOptionsStorage(page);
      assert(closeStorage.value?.divideIntervalTotalsBy === null, `the close control stored the draft: ${JSON.stringify(closeStorage.value)}`);
      await capture(page, "06-routes-persistence-and-buttons");
      return {
        commands,
        sameDialogFromBothRoutes: menuDialog.signature === openSignature,
        cancelKept: kept.surfaceDivisor,
        okApplied: applied.surfaceDivisor,
        storageKey: stored.key,
        storageValue: stored.value,
        reloadKept: afterReload.surfaceDivisor,
        defaultNeededApply: paneStillDivided.surfaceDivisor,
        appliedDefaults: undone.surfaceDivisor,
        closeDiscarded: afterClosePane.surfaceDivisor,
      };
    });

    await scenario("07", "averaging stays a display choice: the stored facts read back whole, the pane exposes no editor, and the walk writes nothing outside its own seed", async () => {
      await pressOptionsButton(page);
      await setOption(page, "calculateAverage", true);
      await setOption(page, "baseOnHoursPerTimeperiod", false);
      await setOption(page, "divideIntervalTotalsBy", "176");
      await pressDialogButton(page, "ok");
      const painted = await sheetState(page);
      const choice = { calculateAverage: true, divideIntervalTotalsBy: "176", baseOnHoursPerTimeperiod: false, unitOfMeasure: "days" };
      const expected = expectedSheet(ALL_PERIODS, choice);
      const mismatch = compareCells(paintedCells(painted), oracleCells(expected));
      assert(mismatch.length === 0, `the divided sheet does not follow the oracle: ${JSON.stringify(mismatch.slice(0, 8))}`);
      assert(painted.sourceDivisor === "176", `the source note stamps ${String(painted.sourceDivisor)}`);
      finalOracle = {
        periods: expected.starts,
        divisor: expected.average.divisor,
        basis: expected.average.basis,
        cells: painted.rows.map((row) => [row.activityId, row.fieldId, row.cells.map((cell) => cell.value ?? "-").join("/"), row.total]),
        foot: painted.foot.map((foot) => [foot.fieldId, foot.cells.map((cell) => cell.value ?? "-").join("/"), foot.grandTotal]),
      };

      const storedBack = await storedRows(page);
      assert(storedBack.length === ALL_PERIODS.length, `the service now holds ${storedBack.length} period rows, seeded ${ALL_PERIODS.length}`);
      for (const row of ALL_PERIODS) {
        const found = storedBack.find((entry) => entry.activity_id === row.activity_id && entry.period_start === row.period_start);
        assert(found && String(found.units) === String(row.units) && String(found.cost) === String(row.cost),
          `the stored row ${row.activity_id}/${row.period_start} reads ${JSON.stringify(found)} after averaging`);
      }
      assert(painted.rows.every((row) => row.cells.every((cell) => cell.text === (cell.value ?? "—"))),
        "a divided cell's text disagrees with its data-value, so the read-only projection is not what was computed");

      // Help ch.7 printed p.38 of 48 (:19716) "You cannot change the data in the Activity Usage Spreadsheet."
      // The claim is about data editors, so it is measured on inputs, textareas and live contenteditable nodes;
      // the pane's own view selects are recorded, not forbidden, because they change the view and not a fact.
      const dataEditors = painted.editors.filter((entry) => entry.tag === "input" || entry.tag === "textarea" || entry.ce);
      assert(dataEditors.length === 0, `the read-only sheet exposes ${dataEditors.length} data editor(s): ${JSON.stringify(dataEditors.slice(0, 3))}`);

      const seedPaths = ["/resource-assignments", "/resource-assignment-periods"];
      const seedWrites = apiWrites.filter((entry) => seedPaths.some((path) => entry.url.endsWith(path)));
      const sessionWrites = apiWrites.filter((entry) => entry.url.endsWith("/open"));
      const otherWrites = apiWrites.filter((entry) => !seedPaths.some((path) => entry.url.endsWith(path)) && !entry.url.endsWith("/open"));
      const expectedSeeds = ASSIGNMENTS.length * 2 + PERIODS_ONE.length + PERIODS_MORE.length; // :812 and :988 both post every assignment, so the second count is 2 assignments + 3 periods, not 3 periods.
      assert(seedWrites.length === expectedSeeds, `the walk made ${seedWrites.length} seed writes, expected ${expectedSeeds}: ${JSON.stringify(seedWrites.map((entry) => entry.url))}`);
      assert(otherWrites.length === 0, `the witnessed interactions issued ${otherWrites.length} write(s): ${JSON.stringify(otherWrites.slice(0, 4))}`);
      const keys = await readOptionsStorage(page);
      assert(keys.keys.length === 1, `the walk left ${keys.keys.length} spreadsheet-options keys: ${JSON.stringify(keys.keys)}`);
      assert(exceptions.length === 0, `uncaught page exceptions: ${JSON.stringify(exceptions.slice(0, 3))}`);
      assert(consoleErrors.length === 0, `console errors: ${JSON.stringify(consoleErrors.slice(0, 3))}`);
      assert(apiFailures.length === 0, `API 5xx responses: ${JSON.stringify(apiFailures.slice(0, 3))}`);
      report.ledger = {
        apiReads: apiReads.length,
        seedWrites: seedWrites.length,
        sessionWrites: sessionWrites.length,
        interactionWrites: otherWrites.length,
        optionsStorageKeys: keys.keys,
        exceptions: exceptions.length,
        consoleErrors: consoleErrors.length,
        api5xx: apiFailures.length,
      };
      await capture(page, "07-display-only-and-clean");
      return { ...report.ledger, divisor: painted.surfaceDivisor, storedRows: storedBack.length, paneEditors: painted.editors };
    });
  } catch (error) {
    threw = error;
  } finally {
    // Release before the write, the way the boot contract pins it (apps/web/e2e/witness-boot.test.mjs): the
    // runtime is the scarce resource on this host and the artifact is the valuable one.
    let releaseFailure = null;
    try {
      if (chrome?.stop) await chrome.stop();
      if (witness?.stop) await witness.stop();
      page.cdp.close();
    } catch (error) {
      releaseFailure = error;
    }
    if (report) {
      // Abort guard: an unfinished leg is recorded as failed rather than silently shrinking the count the
      // verdict gate reads (ci-witness-verdict.mjs treats a missing scenario as absent evidence).
      const seen = new Set(scenarios.map((entry) => entry.id));
      for (const id of SCENARIO_IDS) {
        if (seen.has(id)) continue;
        scenarios.push({
          id,
          name: "did not run",
          status: "fail",
          error: threw ? String(threw.stack ?? threw) : "the harness stopped before this scenario",
          at: new Date().toISOString(),
        });
      }
      report.threw = threw ? String(threw.stack ?? threw) : null;
      report.finalOracle = finalOracle;
      stampWitnessReport(report, scenarios);
      report.finishedAt = new Date().toISOString();
      writeFileSync(join(outDir, "witness.json"), JSON.stringify(report, null, 2));
      log(`\nreport: ${join(outDir, "witness.json")}`);
    }
    if (releaseFailure) log(`release: ${String(releaseFailure?.message ?? releaseFailure)}`);
  }

  const failed = scenarios.filter((entry) => entry.status !== "pass");
  log(`\n${scenarios.length - failed.length}/${SCENARIO_IDS.length} scenarios passed`);
  if (failed.length) {
    for (const entry of failed) log(`FAILED ${entry.id}: ${String(entry.error ?? entry.name).split("\n")[0]}`);
  }
  if (failed.length || threw) process.exitCode = 1;
}

main().catch((error) => {
  process.stderr.write(`${error && error.stack ? error.stack : error}\n`);
  process.exit(1);
});
