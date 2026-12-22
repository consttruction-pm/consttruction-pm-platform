#!/usr/bin/env node
/**
 * TRK-002 / TRK-001 — the Tracking layout fields TRK-002's row names, asserted one by one, plus
 * the armed Tracking jump Help gives the Issue Navigator.
 *
 * Why this file exists instead of more scenarios in `tracking-layouts-v26.mjs`: that suite proves
 * the register's lifecycle (create, share, save-as, export/import, revisions, delete) and the
 * column/timescale round trip, and TRK-002's own §2.1 row says what it does not cover — "the row's
 * register-field list (top/bottom visibility flags, the Any/All filter reorder, profile choice) is
 * not individually asserted by S1-S8 beyond the column/timescale persistence". This harness
 * witnesses exactly that list, field by field, and adds the clause no browser run has ever carried:
 * Help's Issue Navigator Tracking button (printed Page 92 of 187: "the selected issue's details with
 * its assigned tracking layout"), which could not be armed at all until now because no CI corpus
 * held an issue record that named a tracking layout.
 *
 * Help v26 words each field this suite asserts (chapter 8, `docs/reference/help/engineering-v26/pages.txt`;
 * chapter 8 starts at chunk index 371, so index n prints "Page {n-370} of 31"):
 *   - index 374, printed "Page 4 of 31": "Hide or show the bottom window in a tracking layout - To
 *     hide the Bottom Layout window when it is displayed, click the Display Options bar in the Top
 *     Layout window and select Hide Bottom Window, or choose View, Show on Bottom, No Bottom
 *     Layout", "Hide or show the top window ... select Hide Top Window", and "Hide or show the left
 *     columns ... select Hide Left Columns". Three gestures, three stored booleans, so S2 and S3
 *     assert them separately rather than as one "visibility" claim. Help's own second bullet is
 *     self-contradictory - it says to select "Hide Bottom Window" in order to show a hidden one -
 *     and the register does not copy that: its checkbox says what it does.
 *   - index 376, printed "Page 6 of 31": "In the Parameter column, double-click the first row and
 *     select Any of the Following or All of the Following", then the Parameter/Is/Value steps. The
 *     register stores that choice as `filter.combinator` over the contract's ["all","any"], so S4
 *     asserts the combinator on its own and S5 asserts the row order Help's numbered steps imply.
 *   - index 392, printed "Page 22 of 31": "Display the profile in the Bottom Layout window, click
 *     the Display Options bar, and choose Bottom Layout Options, Profile Settings" - the profile
 *     belongs to the bottom window, which is why S3 asserts the profile block appears and
 *     disappears with that pane choice, and why S6 asserts each profile field separately.
 *   - index 399, printed "Page 29 of 31": "Select the type of information to display: At Completion
 *     Units or At Completion Cost", "Mark the Display Actual using Financial Period data option if
 *     you want to display past period actual values. Do not mark the checkbox if you want to display
 *     actual to date values", and "choose either Top Layout Options or Bottom Layout Options,
 *     Stacked Histogram". Basis, actuals and histogram are therefore three fields, not one
 *     "profile choice", and S6 stores each one and reads it back on its own line.
 *   - index 372, printed "Page 2 of 31": "To help you monitor a project's problem areas, you can
 *     assign tracking layouts to thresholds and issues." That sentence is the licence for S7: the
 *     issue record names a layout, and the navigator's button is the read of that link.
 *   - the four types come from two places: chapter 8's "Create a Project Gantt/Profile"
 *     (pages.txt:20934-20945, printed "Page 13 of 31") says "When you first create this type of
 *     layout, select the bars to include in the Gantt Chart" and step 5 offers "the bars
 *     automatically included in the project Gantt Chart", and the dialog reference (pages.txt:
 *     33444-33456) lists Project Table, Project Bar Chart, Project Gantt/Profile and Resource
 *     Analysis as the four choices the New Layout dialog box offers. S9 asserts all four are
 *     offered here and witnesses what the two Gantt-topped types answer, because the register has
 *     no bars step at create while the model refuses a Gantt pane without one bar (src/
 *     construction_pm/tracking_layout.py:403-406). The field list this suite exists to assert lives
 *     on the panes and the filter, not on the bars, so S1-S8 run on Project Bar Chart: it is the
 *     type whose Top Layout window the create path can carry and whose bottom window still offers
 *     Profile, Spreadsheet and No Bottom Layout.
 *
 * Usage (against an already-running preview, started from this tree):
 *   node preview-full.mjs --port 4299 &
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4299 node e2e/trk002-layout-fields-v26.mjs
 */

import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead } from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
const projectId = process.env.CUBI_PREVIEW_PROJECT || "preview-rps-01";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
// The report directory is the harness's own name, which is what lets the shared CI verdict step find
// it (tests/test_e2e_harness_register_census.py pins the suites that write somewhere else).
const outDir = join(artifactsDir, "trk002-layout-fields-v26");
mkdirSync(outDir, { recursive: true });

// A rerun must not collide with the row a crashed run left behind (`TRACKING_LAYOUT_NAME_TAKEN`), and
// the navigator search needs a token no other row can contain, so both names carry the same stamp.
const stamp = `${new Date().toISOString().replace(/[-:.TZ]/g, "").slice(0, 14)}-${Math.floor(Math.random() * 900 + 100)}`;
const LAYOUT_NAME = `v26 fields ${stamp}`;
const ISSUE_ID = `trk002-${stamp}`;
const ISSUE_TITLE = `TRK002 armed jump ${stamp}`;
// Help's four types (pages.txt:33449-33456). Project Bar Chart is the type the create path can carry
// that still lets the bottom window be a Profile; the two Gantt-topped types are what S9 witnesses.
const KIND = "project-bar-chart";
const GANTT_KINDS = ["project-gantt-profile", "resource-analysis"];
const HELP_KINDS = ["project-table", "project-bar-chart", "project-gantt-profile", "resource-analysis"];

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const apiCalls = [];
const dialogs = [];
const scenarios = [];
const screenshots = [];

const DIALOG = "dialog[data-trkl-dialog]";
const ROUTE_MARK = "/p6/tracking-layouts";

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
  const file = `trk002-layout-fields-v26/${name}.png`;
  await page.screenshot(file);
  screenshots.push(`${name}.png`);
  return file;
}

/** Register requests the browser actually sent, optionally narrowed by method. */
function apiRequests(method = "") {
  return apiCalls.filter(
    (entry) => entry.kind === "request" && entry.url.includes(ROUTE_MARK) && (method === "" || entry.method === method),
  );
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

/** The register keeps its busy notice up across every request; waiting on it beats napping. */
async function waitIdle(page, timeoutMs = 45000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const busy = await page.evaluate(`(() => {
      const dialog = document.querySelector(${JSON.stringify(DIALOG)});
      if (!dialog) return false;
      return [...dialog.querySelectorAll("[role='status']")].some((node) =>
        (node.textContent || "").includes("Reading the register"));
    })()`);
    if (!busy) return true;
    await sleep(250);
  }
  throw new Error("the register never finished a request");
}

async function openRegister(page, via = "menu") {
  const result = await page.evaluate(`(() => {
    if (${JSON.stringify(via)} === "menu") {
      const trigger = [...document.querySelectorAll('[data-desktop-menu="view"]')]
        .find((element) => element.getClientRects().length > 0);
      if (!trigger) return "no View trigger";
      trigger.click();
      const row = [...document.querySelectorAll('[data-desktop-item="view.tracking-layouts"]')]
        .find((element) => element.getClientRects().length > 0);
      if (!row) return "no visible View row";
      if (row.hasAttribute("disabled")) return "View row disabled";
      row.click();
      return "clicked";
    }
    const rail = [...document.querySelectorAll('[data-tool-rail-button][data-tool-command-id="view.tracking-layouts"]')]
      .find((element) => element.getClientRects().length > 0);
    if (!rail) return "no rail button";
    if (rail.hasAttribute("disabled")) return "rail button disabled";
    rail.click();
    return "clicked";
  })()`);
  assert(result === "clicked", `Tracking Layouts ${via} entry: ${result}`);
  await page.waitForSelector(`${DIALOG}[open]`, "tracking layout dialog", 15000);
  await page.waitForSelector(`${DIALOG} [data-trkl-block="new"]`, "tracking layout create row", 20000);
  await waitIdle(page);
}

/**
 * Every field this suite is about, read out of the live frame in one pass.
 *
 * Each control also reports whether it is disabled: a field the window has quietly greyed out reads
 * back its old value, which would make a failed write look like a passing round trip.
 */
async function fieldState(page) {
  return page.evaluate(`(() => {
    const dialog = document.querySelector(${JSON.stringify(DIALOG)});
    if (!dialog) return { present: false, open: false };
    const cell = (name) => dialog.querySelector('[data-trkl-cell="' + name + '"]');
    const value = (name) => {
      const el = cell(name);
      return el ? el.value : null;
    };
    const flag = (name) => {
      const el = cell(name);
      return el ? { present: true, checked: Boolean(el.checked), disabled: Boolean(el.disabled) } : { present: false };
    };
    const options = (el) => (el ? [...el.options].map((option) => option.value).filter(Boolean) : []);
    const noticeNode = [...dialog.querySelectorAll("[data-trkl-notice]")]
      .find((node) => node.getAttribute("data-trkl-notice") !== "readonly") ?? null;
    const filterBlock = dialog.querySelector('[data-trkl-block="filter"]');
    const rows = filterBlock
      ? [...filterBlock.querySelectorAll("tr[data-trkl-index]")].map((tr) => {
          const pick = (attr) => tr.querySelector('[data-trkl-filter="' + attr + '"]');
          const field = pick("field");
          const is = pick("is");
          const val = pick("value");
          const up = tr.querySelector('[data-trkl-action="filter-up"]');
          const down = tr.querySelector('[data-trkl-action="filter-down"]');
          return {
            index: Number(tr.getAttribute("data-trkl-index")),
            field: field ? field.value : null,
            is: is ? is.value : null,
            isOptions: options(is),
            valueKind: val ? (val.multiple ? "list" : val.tagName === "SELECT" ? "select" : "input") : "none",
            valueDisabled: val ? Boolean(val.disabled) : true,
            value: val && val.multiple ? [...val.selectedOptions].map((option) => option.value) : (val ? val.value : null),
            valueOptions: val && val.tagName === "SELECT" && !val.multiple ? options(val) : [],
            fieldIsSelect: Boolean(field && field.tagName === "SELECT"),
            fieldOptions: options(field),
            upDisabled: up ? Boolean(up.disabled) : true,
            downDisabled: down ? Boolean(down.disabled) : true,
          };
        })
      : null;
    const profileBlock = dialog.querySelector('[data-trkl-block="profile"]');
    const series = profileBlock
      ? [...profileBlock.querySelectorAll("tr[data-trkl-index]")].map((tr) => {
          const pick = (attr) => tr.querySelector('[data-trkl-series="' + attr + '"]');
          const source = pick("source");
          const depiction = pick("depiction");
          const visible = pick("visible");
          return {
            source: source ? source.value : null,
            sourceOptions: options(source),
            depiction: depiction ? depiction.value : null,
            depictionOptions: options(depiction),
            visible: visible ? Boolean(visible.checked) : null,
          };
        })
      : null;
    return {
      present: true,
      open: Boolean(dialog.open),
      tab: [...dialog.querySelectorAll("[data-trkl-tab]")]
        .find((tab) => tab.getAttribute("aria-selected") === "true")?.getAttribute("data-trkl-tab") ?? "",
      notice: noticeNode?.textContent?.trim() ?? "",
      name: value("name"),
      topVisible: flag("top-visible"),
      topLeftColumns: flag("top-left-columns"),
      bottomVisible: flag("bottom-visible"),
      bottomPane: value("bottom-pane"),
      bottomPaneChoices: options(cell("bottom-pane")),
      hasFilterBlock: Boolean(filterBlock),
      combinator: value("filter-combinator"),
      combinatorChoices: options(cell("filter-combinator")),
      combinatorDisabled: Boolean(cell("filter-combinator")?.disabled),
      filterRows: rows,
      filterAddDisabled: Boolean(dialog.querySelector('[data-trkl-action="filter-add"]')?.disabled),
      hasProfileBlock: Boolean(profileBlock),
      profileBasis: value("profile-basis"),
      profileBasisChoices: options(cell("profile-basis")),
      profileActuals: value("profile-actuals"),
      profileActualsChoices: options(cell("profile-actuals")),
      profileHistogram: value("profile-histogram"),
      profileHistogramChoices: options(cell("profile-histogram")),
      profileEvCumulative: flag("profile-ev-cumulative"),
      profileClasses: [...dialog.querySelectorAll("[data-trkl-profile-class]")].map((box) => ({
        name: box.getAttribute("data-trkl-profile-class"),
        checked: Boolean(box.checked),
        disabled: Boolean(box.disabled),
      })),
      series,
      kindChoices: options(cell("new-kind")),
      problemText: dialog.querySelector('[data-trkl-block="problems"]')?.textContent?.trim() ?? "",
      layoutIds: [...dialog.querySelectorAll('[data-trkl-layout]')].map((row) => row.getAttribute("data-trkl-layout")),
      saveDisabled: Boolean(dialog.querySelector('[data-trkl-action="save"]')?.disabled),
      deleteDisabled: Boolean(dialog.querySelector('[data-trkl-action="delete-current"]')?.disabled),
    };
  })()`);
}

/** Drive a select or a text control the way the browser would: set it, then fire both events. */
async function setValue(page, selector, value) {
  const wanted = String(value);
  const done = await page.evaluate(`(() => {
    const input = document.querySelector(${JSON.stringify(DIALOG)} + ' ' + ${JSON.stringify(selector)});
    if (!input || input.disabled) return "missing-or-disabled";
    input.value = ${JSON.stringify(wanted)};
    if (input.value !== ${JSON.stringify(wanted)}) return "value-rejected";
    input.dispatchEvent(new Event("input", { bubbles: true }));
    input.dispatchEvent(new Event("change", { bubbles: true }));
    return "set";
  })()`);
  assert(done === "set", `${selector} := ${wanted} -> ${done}`);
  await waitIdle(page);
}

/**
 * Tick or untick a checkbox.
 *
 * `checked` is written from the requested state rather than toggled: the window reads the element's
 * own state on both `input` and `change`, so a blind click that landed on an already-correct box
 * would silently undo the step this scenario is about.
 */
async function setFlag(page, selector, want) {
  const done = await page.evaluate(`(() => {
    const box = document.querySelector(${JSON.stringify(DIALOG)} + ' ' + ${JSON.stringify(selector)});
    if (!box || box.disabled) return "missing-or-disabled";
    box.checked = ${JSON.stringify(Boolean(want))};
    box.dispatchEvent(new Event("input", { bubbles: true }));
    box.dispatchEvent(new Event("change", { bubbles: true }));
    return "set";
  })()`);
  assert(done === "set", `${selector} := ${want} -> ${done}`);
  await waitIdle(page);
}

async function click(page, innerSelector) {
  const done = await page.evaluate(`(() => {
    const button = document.querySelector(${JSON.stringify(DIALOG)} + ' ${innerSelector}');
    if (!button) return "missing";
    if (button.disabled) return "disabled";
    button.click();
    return "clicked";
  })()`);
  assert(done === "clicked", `${innerSelector}: ${done}`);
  await waitIdle(page);
}

/**
 * Complete one filter row the way Help's Parameter/Is/Value triple asks for it (chapter 8, printed
 * "Page 6 of 31": "In the Parameter column, double-click the first row and select Any of the Following
 * or All of the Following", then the Is and Value columns). The Value cell is whatever the chosen pair
 * renders - a text input for a free field, a select for an enumerated one, a multiple select for a list
 * operator, a disabled cell for an operator that takes no value - so this writes what the register
 * offers instead of inventing a value the contract has no field for, and returns the triple so the
 * caller can assert it back out of the stored document.
 */
async function fillFilterRow(page, choice = {}) {
  const index = Number(choice.index ?? 0);
  const token = choice.token ?? "witness-value";
  const exclude = choice.exclude ?? [];
  const rowSelector = '[data-trkl-block="filter"] tr[data-trkl-index="' + index + '"]';
  const before = await fieldState(page);
  const opening = before.filterRows[index];
  assert(opening, "the filter table has no row at index " + index);
  const field =
    choice.field ?? opening.fieldOptions.find((item) => !exclude.includes(item)) ?? opening.fieldOptions[0];
  assert(Boolean(field), "the Parameter column offered no field for row " + index);
  await setValue(page, rowSelector + ' [data-trkl-filter="field"]', field);
  const row = (await fieldState(page)).filterRows[index];
  assert(row.field === field, `row ${index} kept Parameter ${row.field} instead of ${field}`);
  let written = null;
  if ((row.valueKind === "select" || row.valueKind === "list") && !row.valueDisabled && row.valueOptions.length > 0) {
    written = row.valueOptions[0];
  } else if (row.valueKind === "input" && !row.valueDisabled) {
    written = token;
  }
  if (written !== null) {
    const valueSelector = rowSelector + ' [data-trkl-filter="value"]';
    if (row.valueKind === "list") {
      // A multiple select takes its option's `selected` flag, not the element's `value`.
      const done = await page.evaluate(`(() => {
        const box = document.querySelector(${JSON.stringify(DIALOG)} + ' ' + ${JSON.stringify(valueSelector)});
        if (!box || box.disabled) return "missing-or-disabled";
        const option = [...box.options].find((item) => item.value === ${JSON.stringify(written)});
        if (!option) return "option-missing";
        option.selected = true;
        box.dispatchEvent(new Event("input", { bubbles: true }));
        box.dispatchEvent(new Event("change", { bubbles: true }));
        return "set";
      })()`);
      assert(done === "set", `list value ${written} -> ${done}`);
    } else {
      await setValue(page, valueSelector, written);
    }
    await waitIdle(page);
    const settled = (await fieldState(page)).filterRows[index];
    const shown = Array.isArray(settled.value) ? settled.value.join(",") : String(settled.value ?? "");
    assert(shown.includes(written), `row ${index} did not keep its Value: shows "${shown}", wrote "${written}"`);
  }
  const settled = (await fieldState(page)).filterRows[index];
  return { index, field, is: settled.is, valueKind: settled.valueKind, written, value: settled.value };
}

async function switchTab(page, tab) {
  await click(page, `[data-trkl-tab="${tab}"]`);
}

async function clickRow(page, action, layoutId) {
  await click(page, `[data-trkl-layout="${layoutId}"] [data-trkl-action="${action}"]`);
}

/**
 * Poll the frame until it settles into the shape a scenario is about, then hand back that state.
 *
 * Every entry that opens the register does it in two steps - the frame appears, then the list read
 * lands and the queued reveal or refusal notice is written - so a single sample after a jump proves
 * nothing about the jump. On timeout the error names what was actually on screen, which is the line a
 * later reader needs.
 */
async function waitForState(page, describe, predicate, timeoutMs = 30000) {
  const until = Date.now() + timeoutMs;
  let last = { notice: "", tab: "", name: "" };
  while (Date.now() < until) {
    last = await fieldState(page);
    if (predicate(last)) return last;
    await sleep(400);
  }
  throw new Error(
    describe + " (tab: " + last.tab + ", name: " + last.name + ', notice: "' + last.notice + '")',
  );
}

async function waitForNotice(page, substring, timeoutMs = 25000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const state = await fieldState(page);
    if (state.notice.includes(substring)) return state.notice;
    await sleep(400);
  }
  throw new Error(`notice "${substring}" never appeared (last: "${(await fieldState(page)).notice}")`);
}

/** Close the frame for good; a request still in flight can re-render it. */
async function closeRegister(page) {
  for (let attempt = 0; attempt < 40; attempt += 1) {
    const state = await fieldState(page);
    if (!state.present || !state.open) return true;
    await page.evaluate(`(() => {
      const dialog = document.querySelector(${JSON.stringify(DIALOG)});
      const button = dialog?.querySelector('[data-trkl-action="close-dialog"]');
      if (button) button.click(); else dialog?.close();
    })()`);
    await sleep(200);
  }
  return false;
}

/** Read the stored document straight from the register, so no claim rests on the frame's memory. */
async function serverDocument(page, layoutId) {
  const result = await page.evaluate(`(async () => {
    const response = await fetch(${JSON.stringify(`/api/projects/${projectId}/p6/tracking-layouts/`)} + ${JSON.stringify(layoutId)}, {
      credentials: "same-origin",
      headers: { accept: "application/json" },
    });
    return { status: response.status, body: await response.json().catch(() => null) };
  })()`, { awaitPromise: true });
  assert(result.status === 200, `direct layout document read returned ${result.status}`);
  return result.body?.layout ?? null;
}

async function serverList(page) {
  const result = await page.evaluate(`(async () => {
    const response = await fetch(${JSON.stringify(`/api/projects/${projectId}/p6/tracking-layouts`)}, {
      credentials: "same-origin",
      headers: { accept: "application/json" },
    });
    return { status: response.status, body: await response.json().catch(() => null) };
  })()`, { awaitPromise: true });
  assert(result.status === 200, `direct register read returned ${result.status}`);
  return result.body?.layouts ?? [];
}

/** The served issue record, read through the same route the register writes. */
async function serverIssue(page, issueId) {
  const result = await page.evaluate(`(async () => {
    const response = await fetch(${JSON.stringify(`/api/projects/${projectId}/p6/issues/`)} + ${JSON.stringify(issueId)}, {
      credentials: "same-origin",
      headers: { accept: "application/json" },
    });
    return { status: response.status, body: await response.json().catch(() => null) };
  })()`, { awaitPromise: true });
  assert(result.status === 200, `direct issue read returned ${result.status}`);
  return result.body?.issue ?? null;
}

async function loginAs(page, role) {
  await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
  const hasPersonas = await page.evaluate('Boolean(document.querySelector("form.persona"))');
  if (!hasPersonas) {
    const logoutStatus = await page.evaluate(
      `fetch("/preview/logout", { method: "POST", redirect: "manual" }).then((response) => response.status)`,
      { awaitPromise: true },
    );
    assert([0, 200, 302, 303].includes(logoutStatus), `unexpected sign-out status ${logoutStatus}`);
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, "form.persona", "persona cards after sign-out");
  }
  const clicked = await page.evaluate(`(() => {
    const button = document.querySelector('form.persona button[name="role"][value="${role}"]');
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, `${role} persona card is missing`);
  await page.waitForSelector(`[data-project-id="${projectId}"]`, `${role} project selection`, 25000);
  await page.click(`[data-project-id="${projectId}"]`);
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows", 40000);
  await sleep(1200);
}

/** Open the Project Issues register through the shell menu, as Help's window reference does. */
async function openIssues(page) {
  await page.evaluate(`(() => {
    const menu = document.querySelector('[data-menu="issues"]');
    if (menu) menu.click();
    return Boolean(menu);
  })()`);
  await page.waitFor(
    `(() => {
      const issues = document.querySelector("[data-issues-page]");
      return Boolean(issues) && !issues.textContent.includes("Reading project issues");
    })()`,
    "issue register settled",
  );
  await sleep(400);
}

/**
 * Write an issue record through the register's own form, choosing the layout from the picklist the
 * window reads out of the tracking-layout register. Returns the layout ids that picklist offered.
 */
async function createIssueWithLayout(page, layoutId) {
  await openIssues(page);
  await page.click('[data-issue-action="new"]');
  await page.waitForSelector("[data-issue-form] select[name=issue-tracking-layout]", "issue tracking picklist", 25000);
  const offered = await page.evaluate(`(() => {
    const select = document.querySelector("select[name=issue-tracking-layout]");
    return [...select.options].map((option) => option.value).filter(Boolean);
  })()`);
  const chosen = await page.evaluate(`(() => {
    const select = document.querySelector("select[name=issue-tracking-layout]");
    select.value = ${JSON.stringify(layoutId)};
    if (select.value !== ${JSON.stringify(layoutId)}) return "refused";
    select.dispatchEvent(new Event("input", { bubbles: true }));
    select.dispatchEvent(new Event("change", { bubbles: true }));
    return select.value;
  })()`);
  assert(chosen === layoutId, `tracking layout picklist refused the witness layout: ${chosen} (options: ${offered.join(",")})`);
  await page.evaluate(`(() => {
    const form = document.querySelector("[data-issue-form]");
    const put = (name, value) => {
      const el = form.querySelector('[name="' + name + '"]');
      if (!el || el.readOnly) return;
      el.value = value;
      el.dispatchEvent(new Event("input", { bubbles: true }));
      el.dispatchEvent(new Event("change", { bubbles: true }));
    };
    put("issue-id", ${JSON.stringify(ISSUE_ID)});
    put("issue-title", ${JSON.stringify(ISSUE_TITLE)});
    put("issue-owner", "TRK-002 witness");
    const identified = form.querySelector('[name="issue-identified"]');
    if (identified && !identified.value) put("issue-identified", "2026-12-22");
    form.querySelector('button[type="submit"]').click();
    return true;
  })()`);
  const noticeText = await page.waitFor(
    `(() => {
      const notice = document.querySelector("[data-issue-notice]");
      const text = notice ? notice.textContent : "";
      return /Issue (created|saved)/i.test(text || "") ? text : false;
    })()`,
    "issue record written",
  );
  const record = await serverIssue(page, ISSUE_ID);
  return { offered, notice: String(noticeText), record };
}

async function openNavigator(page) {
  await page.evaluate(`(() => {
    const menu = document.querySelector('[data-desktop-menu="tools"]');
    if (menu && menu.getAttribute("aria-expanded") !== "true") menu.click();
    return Boolean(menu);
  })()`);
  await page.waitFor('document.querySelector(\'[data-desktop-popup="tools"]\')?.hidden === false', "Tools popup open");
  await page.click('[data-desktop-item="tools.issue-navigation"]');
  await page.waitForSelector("[data-issue-navigator-dialog]", "issue navigator dialog", 25000);
  await page.waitFor(
    `(() => {
      const table = document.querySelector("[data-issue-navigator-dialog] [data-nav-role=table]");
      return Boolean(table) && !table.textContent.includes("Reading issues");
    })()`,
    "navigator read finished",
  );
  await sleep(300);
}

async function closeNavigator(page) {
  await page.evaluate(`(() => {
    document.querySelector('[data-issue-navigator-dialog] [data-nav-action="close-dialog"]')?.click();
    return true;
  })()`);
  await page.waitFor('!document.querySelector("[data-issue-navigator-dialog]")', "navigator closed");
  await sleep(300);
}

/** Narrow the navigator to the witness row and select it, which is what arms Help's buttons. */
async function armWitnessRow(page) {
  await page.setSelect('[data-issue-navigator-dialog] [data-nav-filter="status"]', "");
  await page.setInput('[data-issue-navigator-dialog] [data-nav-filter="search"]', ISSUE_TITLE);
  const clicked = await page.waitFor(
    `(() => {
      const row = document.querySelector('[data-issue-navigator-dialog] [data-issue-nav-row][data-issue-id=${JSON.stringify(ISSUE_ID)}]');
      if (!row) return false;
      row.click();
      return true;
    })()`,
    "witness issue row listed and selected",
  );
  assert(clicked === true, `navigator row ${ISSUE_ID} is not on screen`);
  await sleep(400);
}

function jumpState(page) {
  return page.evaluate(`(() => {
    const dialog = document.querySelector("[data-issue-navigator-dialog]");
    if (!dialog) return { present: false };
    const button = dialog.querySelector('[data-nav-jump="tracking"]');
    const other = dialog.querySelector('[data-nav-jump="wbs"]');
    return {
      present: true,
      exists: Boolean(button),
      disabled: button ? Boolean(button.disabled) : null,
      title: button ? button.getAttribute("title") ?? "" : "",
      wbsTitle: other ? other.getAttribute("title") ?? "" : "",
      wbsDisabled: other ? Boolean(other.disabled) : null,
    };
  })()`);
}

async function pressTrackingJump(page) {
  await page.evaluate('document.querySelector(\'[data-issue-navigator-dialog] [data-nav-jump="tracking"]\').click();');
  await page.waitForSelector(`${DIALOG}[open]`, "register opened by the jump", 20000);
  await waitIdle(page);
}

async function main() {
  /* CI runs this with CUBI_PREVIEW_URL unset and never starts a server of its own, so the target
     comes from the shared boot helper: attach when the environment names a preview, otherwise boot a
     managed one on a free port with its own temp database. */
  const witness = await ensurePreview(baseUrl, log);
  baseUrl = witness.baseUrl;
  const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);
  if (!(health.status === "ok" || health.status === 200)) throw new Error(`preview health ${health.status}`);
  const chrome = await launchChrome();
  const page = new Page(chrome.cdp);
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
    if (url.includes(ROUTE_MARK)) {
      apiCalls.push({ kind: "request", method: params.request.method, url: url.replace(baseUrl, ""), at: Date.now() });
    }
  });
  page.cdp.on("Network.responseReceived", (params) => {
    const url = params.response?.url ?? "";
    if (url.includes(ROUTE_MARK)) {
      apiCalls.push({ kind: "response", status: params.response.status, url: url.replace(baseUrl, ""), at: Date.now() });
    }
    if (url.includes("/api/") && params.response.status >= 500) apiFailures.push({ status: params.response.status, url });
  });
  page.cdp.on("Page.javascriptDialogOpening", async (params) => {
    dialogs.push(params.message ?? "confirm");
    await page.cdp.send("Page.handleJavaScriptDialog", { accept: true }).catch(() => undefined);
  });

  const report = {
    contract: "p6-tracking-layout.v1",
    exchangeFormat: "cubi-tracking-layout.v1",
    baseUrl,
    projectId,
    layoutKind: KIND,
    issueId: ISSUE_ID,
    gitHead: gitHead(),
    testedCodeSha,
    capturedAt: new Date().toISOString(),
    scenarios,
    screenshots,
    exceptions,
    consoleErrors,
    apiFailures,
    apiCalls,
    dialogs,
  };

  function writeReport() {
    stampWitnessReport(report, scenarios);
    writeFileSync(join(outDir, "trk002-layout-fields-v26.json"), JSON.stringify(report, null, 2));
  }

  const created = { layoutId: null };
  let exitCode = 0;

  try {
    await loginAs(page, "admin");
    // The assertions read the English catalogue; a shared preview profile can keep another locale.
    await setLanguage(page, "en");

    await scenario("S1", "Create with Help's Project Bar Chart type gives the window the panes that type allows", async () => {
      await openRegister(page, "menu");
      const offered = await fieldState(page);
      // pages.txt:33449-33456 names four types; the register's "New layout type" must show all four
      // even though two of them answer with the model's bars rule (S9 witnesses that, not this).
      assert(
        HELP_KINDS.every((kind) => offered.kindChoices.includes(kind)),
        `the type selector is missing a Help type: ${offered.kindChoices.join(",")}`,
      );
      await setValue(page, '[data-trkl-cell="new-kind"]', KIND);
      await setValue(page, '[data-trkl-cell="new-name"]', LAYOUT_NAME);
      await click(page, '[data-trkl-action="create"]');
      const notice = await waitForNotice(page, "Created");
      assert(notice.includes(LAYOUT_NAME), `notice does not name the layout: ${notice}`);
      const state = await fieldState(page);
      assert(state.tab === "design", `create must land on the Layout tab, saw ${state.tab}`);
      assert(state.name === LAYOUT_NAME, `draft name is ${state.name}`);
      assert(state.topVisible.present && state.topVisible.checked, "top window flag is absent or unticked");
      assert(state.bottomVisible.present && state.bottomVisible.checked, "bottom window flag is absent or unticked");
      assert(state.topLeftColumns.checked, "left columns flag is absent or unticked");
      assert(state.bottomPaneChoices.includes("profile"), `the type's bottom panes exclude profile: ${state.bottomPaneChoices.join(",")}`);
      assert(state.hasFilterBlock, "the filter block is missing from the Layout tab");
      assert(state.combinatorChoices.join(",") === "all,any", `combinator choices are ${state.combinatorChoices.join(",")}`);
      assert(["all", "any"].includes(state.combinator), `unexpected default combinator ${state.combinator}`);
      assert(Array.isArray(state.filterRows) && state.filterRows.length === 0, "a new layout did not start with an empty filter");
      assert(!state.hasProfileBlock || state.bottomPane === "profile", "the profile block is up without a profile pane");
      const stored = (await serverList(page)).find((item) => item.name === LAYOUT_NAME);
      assert(stored, "the created layout is absent from the server's own list");
      created.layoutId = stored.layout_id;
      assert(stored.kind === KIND, `the register stored kind ${stored.kind}`);
      const doc = await serverDocument(page, created.layoutId);
      assert(doc?.top?.visible === true && doc?.bottom?.visible === true, "stored panes are not both visible");
      assert(doc?.filter?.combinator === state.combinator, "stored combinator disagrees with the frame");
      await capture(page, "s1-created");
      return {
        layoutId: created.layoutId,
        kind: stored.kind,
        combinator: state.combinator,
        bottomPane: doc?.bottom?.pane ?? null,
        bottomPaneChoices: state.bottomPaneChoices,
        posts: apiRequests("POST").length,
      };
    });

    await scenario("S2", "Top window visibility and left-column visibility are separate stored fields", async () => {
      await setFlag(page, '[data-trkl-cell="top-visible"]', false);
      const state = await fieldState(page);
      assert(state.topVisible.checked === false, "the frame kept the top window ticked");
      assert(state.topLeftColumns.checked === true, "unticking the top window also moved the left columns flag");
      assert(!state.saveDisabled, "the window refused to accept the visibility change");
      await click(page, '[data-trkl-action="save"]');
      const savedNotice = await waitForNotice(page, "Layout saved as revision");
      let stored = await serverDocument(page, created.layoutId);
      assert(stored.top.visible === false, `stored top.visible is ${stored.top.visible}`);
      assert(stored.top.show_left_columns === true, `stored show_left_columns moved with it: ${stored.top.show_left_columns}`);

      // The other half of Help's pair: bring the window back and drop only the left columns.
      await setFlag(page, '[data-trkl-cell="top-visible"]', true);
      await setFlag(page, '[data-trkl-cell="top-left-columns"]', false);
      await click(page, '[data-trkl-action="save"]');
      await waitForNotice(page, "Layout saved as revision");
      stored = await serverDocument(page, created.layoutId);
      assert(stored.top.visible === true, `top.visible after the second save is ${stored.top.visible}`);
      assert(stored.top.show_left_columns === false, `show_left_columns is ${stored.top.show_left_columns}`);

      // Re-open from the register list so the values come off the server rather than this frame.
      await switchTab(page, "open");
      await clickRow(page, "open", created.layoutId);
      await waitForNotice(page, "Opened");
      const reopened = await fieldState(page);
      assert(reopened.tab === "design", `open did not switch to the Layout tab (${reopened.tab})`);
      assert(reopened.topVisible.checked === true, "the reopened frame lost top.visible");
      assert(reopened.topLeftColumns.checked === false, "the reopened frame lost show_left_columns");
      await capture(page, "s2-visibility");
      return { savedNotice, topVisible: stored.top.visible, showLeftColumns: stored.top.show_left_columns };
    });

    await scenario("S3", "Bottom window visibility persists alone, and the profile block follows the pane choice", async () => {
      const before = await fieldState(page);
      assert(before.bottomPaneChoices.length > 0, "the bottom pane picker offered no choices");
      await setFlag(page, '[data-trkl-cell="bottom-visible"]', false);
      await click(page, '[data-trkl-action="save"]');
      await waitForNotice(page, "Layout saved as revision");
      let stored = await serverDocument(page, created.layoutId);
      assert(stored.bottom.visible === false, `stored bottom.visible is ${stored.bottom.visible}`);
      assert(stored.top.visible === true, "hiding the bottom window moved the top window flag");

      // Help puts the profile in the Bottom Layout window (printed Page 22 of 31), so the profile
      // block has to appear and disappear with that choice rather than sit in the frame regardless.
      const others = before.bottomPaneChoices.filter((item) => item !== "profile");
      const other = others[0] ?? "hidden";
      await setValue(page, '[data-trkl-cell="bottom-pane"]', other);
      const switched = await fieldState(page);
      assert(switched.hasProfileBlock === false, `the profile block survived a move to pane ${other}`);
      assert(switched.bottomPane === other, `the frame reads pane ${switched.bottomPane}`);
      await setValue(page, '[data-trkl-cell="bottom-pane"]', "profile");
      const withProfile = await fieldState(page);
      assert(withProfile.hasProfileBlock, "the profile block never appeared with the profile pane");
      assert(withProfile.profileBasisChoices.length === 2, "the profile basis picker is empty");
      assert(withProfile.profileClasses.length > 0, "the profile offers no resource classes");
      await click(page, '[data-trkl-action="save"]');
      await waitForNotice(page, "Layout saved as revision");
      stored = await serverDocument(page, created.layoutId);
      assert(stored.bottom.pane === "profile", `stored bottom.pane is ${stored.bottom.pane}`);
      await setFlag(page, '[data-trkl-cell="bottom-visible"]', true);
      await click(page, '[data-trkl-action="save"]');
      await waitForNotice(page, "Layout saved as revision");
      stored = await serverDocument(page, created.layoutId);
      assert(stored.bottom.visible === true, `bottom.visible did not come back: ${stored.bottom.visible}`);
      assert(stored.bottom.profile, "a profile-pane layout stored no profile document");
      await capture(page, "s3-bottom-pane");
      return {
        choices: before.bottomPaneChoices,
        pane: stored.bottom.pane,
        visible: stored.bottom.visible,
        profileKeys: Object.keys(stored.bottom.profile ?? {}).sort(),
      };
    });

    await scenario("S4", "Any/All is a stored field of its own, and Open reads it back from the register", async () => {
      const state = await fieldState(page);
      assert(state.combinatorDisabled === false, "the Any/All selector is disabled for an editable layout");
      const target = state.combinator === "any" ? "all" : "any";
      await setValue(page, '[data-trkl-cell="filter-combinator"]', target);
      await click(page, '[data-trkl-action="filter-add"]');
      const draft = await fieldState(page);
      assert(draft.filterRows.length === 1, `the filter table holds ${draft.filterRows.length} rows after Add`);
      const options = draft.filterRows[0].fieldOptions;
      assert(options.length > 0, "the Parameter column offered no filterable field");
      const chosenField = options[0];
      const row = await fillFilterRow(page, { index: 0, field: chosenField, token: "witness-value" });
      const writtenValue = row.written;
      await click(page, '[data-trkl-action="save"]');
      const notice = await waitForNotice(page, "Layout saved as revision");
      let stored = await serverDocument(page, created.layoutId);
      assert(stored.filter.combinator === target, `stored combinator is ${stored.filter.combinator}, not ${target}`);
      assert(stored.filter.rows.length === 1, `stored filter holds ${stored.filter.rows.length} rows`);
      assert(stored.filter.rows[0].field === chosenField, `stored row names ${stored.filter.rows[0].field}`);
      if (writtenValue !== null) {
        assert(String(stored.filter.rows[0].value) === writtenValue, `stored value is ${stored.filter.rows[0].value}`);
      }

      // The other row of Help's pair, written on its own so the flip is attributable.
      await setValue(page, '[data-trkl-cell="filter-combinator"]', target === "any" ? "all" : "any");
      await click(page, '[data-trkl-action="save"]');
      await waitForNotice(page, "Layout saved as revision");
      stored = await serverDocument(page, created.layoutId);
      assert(stored.filter.combinator !== target, "the combinator did not move off the first value");
      await switchTab(page, "open");
      await clickRow(page, "open", created.layoutId);
      await waitForNotice(page, "Opened");
      const reopened = await fieldState(page);
      assert(
        reopened.combinator === stored.filter.combinator,
        `the reopened frame shows ${reopened.combinator}, the register stores ${stored.filter.combinator}`,
      );
      assert(reopened.filterRows.length === 1, "the stored filter row did not survive the round trip");
      assert(reopened.filterRows[0].field === chosenField, "the stored row's Parameter did not survive");
      await capture(page, "s4-combinator");
      return {
        combinator: stored.filter.combinator,
        field: chosenField,
        operator: stored.filter.rows[0].is,
        valueKind: row.valueKind,
        value: writtenValue,
        notice,
      };
    });

    await scenario("S5", "The Order buttons move one filter row, and the stored array follows them", async () => {
      await click(page, '[data-trkl-action="filter-add"]');
      const draft = await fieldState(page);
      assert(draft.filterRows.length === 2, `expected two filter rows, saw ${draft.filterRows.length}`);
      const options = draft.filterRows[1].fieldOptions;
      const secondField = options.find((item) => item !== draft.filterRows[0].field) ?? options[options.length - 1];
      assert(Boolean(secondField), "the Parameter column offered no field that row 0 does not already carry");
      // The row Help's numbered steps add is a complete Parameter/Is/Value triple, and the register
      // refuses a save on a half-filled one - "Filter row 2 · Value" is the answer for an empty row.
      // Filling it here is also what makes the reorder observable on both sides afterwards.
      await fillFilterRow(page, { index: 1, field: secondField, token: "witness-value-2" });
      const named = await fieldState(page);
      const orderBefore = named.filterRows.map((row) => row.field).join(",");
      assert(secondField !== named.filterRows[0].field, "both rows carry the same field, so a reorder would be invisible");
      assert(named.filterRows[0].upDisabled && !named.filterRows[0].downDisabled, "row 0's order buttons are not top-of-list shaped");
      assert(!named.filterRows[1].upDisabled && named.filterRows[1].downDisabled, "row 1's order buttons are not bottom-of-list shaped");
      await click(page, '[data-trkl-action="filter-down"][data-trkl-index="0"]');
      const moved = await fieldState(page);
      const orderMoved = moved.filterRows.map((row) => row.field).join(",");
      assert(orderMoved === named.filterRows.map((row) => row.field).reverse().join(","), `down moved the wrong rows: ${orderMoved}`);
      await click(page, '[data-trkl-action="save"]');
      await waitForNotice(page, "Layout saved as revision");
      let stored = await serverDocument(page, created.layoutId);
      assert(
        stored.filter.rows.map((row) => row.field).join(",") === orderMoved,
        `the stored order is ${stored.filter.rows.map((row) => row.field).join(",")}, the frame showed ${orderMoved}`,
      );

      // And back: the button pair is reversible, which is what makes the first move a reorder rather
      // than a re-render the harness happened to read at the wrong moment.
      await click(page, '[data-trkl-action="filter-up"][data-trkl-index="1"]');
      const restored = await fieldState(page);
      assert(restored.filterRows.map((row) => row.field).join(",") === orderBefore, "up did not restore the order");
      await click(page, '[data-trkl-action="save"]');
      await waitForNotice(page, "Layout saved as revision");
      stored = await serverDocument(page, created.layoutId);
      assert(stored.filter.rows.map((row) => row.field).join(",") === orderBefore, "the restored order did not persist");

      // Delete is indexed, so removing one row has to leave the other rather than the first.
      await click(page, '[data-trkl-action="filter-remove"][data-trkl-index="1"]');
      const afterRemove = await fieldState(page);
      assert(afterRemove.filterRows.length === 1, `remove left ${afterRemove.filterRows.length} rows`);
      assert(afterRemove.filterRows[0].field === orderBefore.split(",")[0], "remove took the wrong row");
      await click(page, '[data-trkl-action="save"]');
      await waitForNotice(page, "Layout saved as revision");
      stored = await serverDocument(page, created.layoutId);
      assert(stored.filter.rows.length === 1, `stored filter holds ${stored.filter.rows.length} rows after remove`);
      await capture(page, "s5-reorder");
      return { orderBefore, orderMoved, storedOrder: stored.filter.rows.map((row) => row.field), remaining: stored.filter.rows.length };
    });

    await scenario("S6", "Each profile field persists on its own, and Open reads them back from the register", async () => {
      const state = await fieldState(page);
      assert(state.hasProfileBlock, "the profile block vanished before the profile assertions");
      const baseline = await serverDocument(page, created.layoutId);
      const baseProfile = baseline.bottom.profile ?? {};
      const baseClasses = [...(baseProfile.resource_classes ?? [])];
      const wantedBasis = state.profileBasisChoices.find((item) => item !== state.profileBasis);
      const wantedActuals = state.profileActualsChoices.find((item) => item !== state.profileActuals);
      const wantedHistogram = state.profileHistogramChoices.find((item) => item !== state.profileHistogram);
      assert(wantedBasis && wantedActuals && wantedHistogram, "a profile picker offered only one value");
      await setValue(page, '[data-trkl-cell="profile-basis"]', wantedBasis);
      await setValue(page, '[data-trkl-cell="profile-actuals"]', wantedActuals);
      await setValue(page, '[data-trkl-cell="profile-histogram"]', wantedHistogram);
      const wantedClass = state.profileClasses.map((item) => item.name).find((item) => !baseClasses.includes(item));
      assert(wantedClass, "every resource class was already ticked, so one more proves nothing");
      await setFlag(page, `[data-trkl-profile-class="${wantedClass}"]`, true);
      const wantedEv = !state.profileEvCumulative.checked;
      await setFlag(page, '[data-trkl-cell="profile-ev-cumulative"]', wantedEv);
      await click(page, '[data-trkl-action="series-add"]');
      const afterAdd = await fieldState(page);
      const lastIndex = afterAdd.series.length - 1;
      const wantedDepiction = afterAdd.series[lastIndex].depictionOptions.find((item) => item !== afterAdd.series[lastIndex].depiction);
      assert(wantedDepiction, "the series depiction picker offers one value");
      await setValue(
        page,
        `[data-trkl-block="profile"] tr[data-trkl-index="${lastIndex}"] [data-trkl-series="depiction"]`,
        wantedDepiction,
      );
      await setFlag(page, `[data-trkl-block="profile"] tr[data-trkl-index="${lastIndex}"] [data-trkl-series="visible"]`, false);
      const edited = await fieldState(page);
      assert(!edited.problemText.includes("TRACKING_LAYOUT"), `the frame reports contract problems: ${edited.problemText}`);
      await click(page, '[data-trkl-action="save"]');
      await waitForNotice(page, "Layout saved as revision");
      let stored = await serverDocument(page, created.layoutId);
      const profile = stored.bottom.profile;
      assert(profile.basis === wantedBasis, `stored basis is ${profile.basis}`);
      assert(profile.actuals === wantedActuals, `stored actuals is ${profile.actuals}`);
      assert(profile.histogram === wantedHistogram, `stored histogram is ${profile.histogram}`);
      assert(profile.resource_classes.includes(wantedClass), `stored classes are ${profile.resource_classes.join(",")}`);
      assert(
        profile.resource_classes.length === baseClasses.length + 1,
        `class count moved from ${baseClasses.length} to ${profile.resource_classes.length}`,
      );
      assert(profile.earned_value_cumulative === wantedEv, `stored earned_value_cumulative is ${profile.earned_value_cumulative}`);
      assert(profile.series.length === afterAdd.series.length, `stored ${profile.series.length} series, the frame showed ${afterAdd.series.length}`);
      const last = profile.series[profile.series.length - 1];
      assert(last.depiction === wantedDepiction, `the added series stored depiction ${last.depiction}`);
      assert(last.visible === false, `the added series stored visible ${last.visible}`);
      // The writes above must not have moved the rest of the pane, or "profile choice" would be a
      // claim about the whole bottom window rather than about the profile.
      assert(stored.bottom.pane === "profile" && stored.bottom.visible === true, "the profile write moved the bottom pane");
      assert(stored.top.visible === true && stored.top.show_left_columns === false, "the profile write moved the top flags");
      assert(stored.filter.rows.length === 1, "the profile write moved the filter rows");

      await switchTab(page, "open");
      await clickRow(page, "open", created.layoutId);
      await waitForNotice(page, "Opened");
      const reopened = await fieldState(page);
      assert(reopened.profileBasis === wantedBasis, "the reopened frame lost the stored basis");
      assert(reopened.profileActuals === wantedActuals, "the reopened frame lost the stored actuals");
      assert(reopened.profileHistogram === wantedHistogram, "the reopened frame lost the stored histogram");
      assert(reopened.profileEvCumulative.checked === wantedEv, "the reopened frame lost the earned-value flag");
      assert(
        reopened.profileClasses.find((item) => item.name === wantedClass)?.checked === true,
        `the reopened frame lost class ${wantedClass}`,
      );
      assert(reopened.series.length === afterAdd.series.length, "the reopened frame lost the stored series");
      assert(reopened.series[reopened.series.length - 1].visible === false, "the reopened frame lost the series visibility flag");
      await capture(page, "s6-profile");
      return {
        basis: wantedBasis,
        actuals: wantedActuals,
        histogram: wantedHistogram,
        resourceClass: wantedClass,
        previousClasses: baseClasses,
        earnedValueCumulative: wantedEv,
        seriesCount: afterAdd.series.length,
        seriesDepiction: wantedDepiction,
        lastSeries: last,
      };
    });

    await scenario("S7", "An issue that names the layout arms the navigator's Tracking button and reveals it", async () => {
      await closeRegister(page);
      const { offered, notice, record } = await createIssueWithLayout(page, created.layoutId);
      assert(offered.includes(created.layoutId), "the record editor did not offer the register's layout");
      assert(record?.tracking_layout_id === created.layoutId, `the served record names ${record?.tracking_layout_id}`);
      await openNavigator(page);
      await armWitnessRow(page);
      const armed = await jumpState(page);
      assert(armed.exists, "the navigator has no Tracking button");
      assert(armed.disabled === false, `the Tracking button stayed disabled for an armed row: ${JSON.stringify(armed)}`);
      assert(/tracking/i.test(armed.title), `the armed button does not name its destination: ${armed.title}`);
      await capture(page, "s7-armed");
      await pressTrackingJump(page);
      // A jump opens the register, which then reads the list and only afterwards claims the reveal
      // (workspace-tracking-layouts.ts:1120-1136), so the settle is awaited rather than sampled once.
      const revealed = await waitForState(
        page,
        "the armed jump never opened the layout in the register",
        (state) => state.tab === "design" && state.name === LAYOUT_NAME,
      );
      assert(revealed.profileBasis !== null, "the revealed draft lost the profile fields");
      assert(revealed.filterRows?.length === 1, "the revealed draft lost the filter row");
      await capture(page, "s7-revealed");
      await closeNavigator(page);
      return {
        offeredLayouts: offered.length,
        notice,
        issueId: ISSUE_ID,
        buttonTitle: armed.title,
        revealedName: revealed.name,
        revealedBasis: revealed.profileBasis,
      };
    });

    await scenario("S8", "A layout the record still names but the register no longer holds is refused by name", async () => {
      await closeRegister(page);
      await openRegister(page, "rail");
      await switchTab(page, "open");
      await clickRow(page, "open", created.layoutId);
      await click(page, '[data-trkl-action="delete-current"]');
      await waitForNotice(page, "Layout deleted.");
      const stillListed = (await serverList(page)).some((item) => item.layout_id === created.layoutId);
      assert(stillListed === false, "the register still lists the deleted layout");

      // The record keeps its link - deleting a layout does not rewrite every issue that named it - so
      // the jump has to say which layout it could not find instead of opening an empty frame.
      await closeRegister(page);
      await openNavigator(page);
      await armWitnessRow(page);
      const armed = await jumpState(page);
      assert(armed.disabled === false, "the button disarmed itself while the record still names the layout");
      await pressTrackingJump(page);
      const refusal = await waitForState(
        page,
        "the jump never answered with the named refusal",
        (state) => state.notice.includes(created.layoutId),
      );
      assert(/not in this project|register/i.test(refusal.notice), `the refusal is not the named one: "${refusal.notice}"`);
      assert(refusal.name !== LAYOUT_NAME, "the deleted layout reopened anyway");
      assert(refusal.tab !== "design" || refusal.name !== LAYOUT_NAME, "the refusal arrived with the deleted layout open");
      await capture(page, "s8-refusal");

      // Nothing the witness wrote survives: the layout is gone above, the issue goes here, and no
      // register call answered with a status this suite did not intend. The cleanup has to walk the
      // register's own gesture: a row click only chooses the record (workspace-issues.ts:1026-1037
      // returns before any action), removeSelected does nothing without a selection (:1200-1202), and
      // the Delete control is rendered by the details panel, not the row (:954-957).
      await closeRegister(page);
      await closeNavigator(page);
      await openIssues(page);
      const ROW = '[data-issue-row][data-issue-id="' + ISSUE_ID + '"]';
      const hadRow = await page.evaluate(`(() => Boolean(document.querySelector(${JSON.stringify(ROW)})))()`);
      assert(hadRow, "the witness issue is not listed in the register it was created in");
      await page.evaluate(`(() => document.querySelector(${JSON.stringify(ROW)})?.click())()`);
      const pressed = await page.waitFor(
        `(() => {
          const button = document.querySelector('[data-issue-details] [data-issue-action="delete"]');
          if (!button || button.disabled) return false;
          button.click();
          return true;
        })()`,
        "the details panel never offered a live Delete issue button once the witness row was chosen",
        20000,
      );
      assert(pressed === true, "the Delete issue button never answered");
      const told = await page.waitFor(
        `(() => document.querySelector("[data-issue-notice]")?.textContent ?? false)()`,
        "the issues register never answered the delete",
        25000,
      );
      assert(String(told).includes("Issue deleted."), `the delete notice is not the expected one: "${told}"`);
      await page.waitFor(
        `(() => Boolean(document.querySelector(${JSON.stringify(ROW)})) === false)()`,
        "the witness issue outlived its own deletion notice",
        25000,
      );
      const remaining = await page.evaluate(`(() => Boolean(document.querySelector(${JSON.stringify(ROW)})))()`);
      const failedCalls = apiCalls.filter(
        (entry) => entry.kind === "response" && entry.url.includes(ROUTE_MARK) && entry.status >= 400,
      );
      assert(remaining === false, "the witness issue is still listed");
      assert(failedCalls.length === 0, `register calls failed: ${JSON.stringify(failedCalls.slice(0, 3))}`);
      await capture(page, "s8-cleaned");
      return {
        issueRowWasListed: hadRow,
        issueDeleted: remaining === false,
        deleteNotice: String(told),
        registerCalls: apiCalls.length,
        methods: apiCalls.filter((entry) => entry.kind === "request").reduce((acc, entry) => {
          acc[entry.method] = (acc[entry.method] ?? 0) + 1;
          return acc;
        }, {}),
        refusal: refusal.notice,
        confirmations: dialogs.length,
      };
    });

    await scenario("S9", "The two Gantt-topped Help types reach the server and answer its bars rule", async () => {
      // pages.txt:33449-33456 offers four types and pages.txt:20936-20938 says a Project
      // Gantt/Profile is created with bars already chosen, but the register's create block has no
      // bars step and newLayoutDocument posts an empty one, so the model's own rule
      // (tracking_layout.py:403-406) answers. Asserting the refusal keeps that in the record as a
      // witnessed fact rather than an inference, and keeps the two claims apart: the type is
      // offered, and the type is not creatable from this window.
      // Witnessed rather than assumed: the toolbar registry gates this command to schedule windows
      // (workspace-toolbar-registry.ts:323, `disabledReason: whenWindow(scheduleOnly)`), so the suite
      // records what the rail answers from the Issues page and then takes Help's own gesture -
      // "choose View, Layout, Open" (pages.txt chapter 8, printed Page 2 of 31) - which is the path
      // S1 used and the one this row claims.
      const railFromIssues = await page.evaluate(`(() => {
        const rail = [...document.querySelectorAll('[data-tool-rail-button][data-tool-command-id="view.tracking-layouts"]')]
          .find((element) => element.getClientRects().length > 0);
        if (!rail) return "no rail button";
        if (rail.hasAttribute("disabled")) return "rail button disabled";
        rail.click();
        return "clicked";
      })()`);
      await sleep(1500);
      const railOpened = await page.evaluate(`(() => Boolean(document.querySelector(${JSON.stringify(DIALOG)})))()`);
      if (railOpened) await closeRegister(page);
      await openRegister(page, "menu");
      const leftovers = (await serverList(page)).filter((item) => item.name.startsWith("v26 "));
      assert(leftovers.length === 0, `the witness left layouts behind: ${leftovers.map((item) => item.name).join(",")}`);
      const answers = [];
      for (const kind of GANTT_KINDS) {
        const wanted = "v26 gantt " + kind + " " + stamp;
        const postsBefore = apiRequests("POST").length;
        const refusalsBefore = apiCalls.filter(
          (entry) => entry.kind === "response" && entry.url.includes(ROUTE_MARK) && entry.status === 400,
        ).length;
        await setValue(page, '[data-trkl-cell="new-kind"]', kind);
        await setValue(page, '[data-trkl-cell="new-name"]', wanted);
        await click(page, '[data-trkl-action="create"]');
        // Wait on this attempt's own 400 rather than on the notice text: the previous kind left the
        // same sentence up, and a stale match would witness nothing.
        const until = Date.now() + 25000;
        let refused = [];
        while (Date.now() < until) {
          refused = apiCalls.filter(
            (entry) => entry.kind === "response" && entry.url.includes(ROUTE_MARK) && entry.status === 400,
          );
          if (refused.length > refusalsBefore) break;
          await sleep(300);
        }
        assert(refused.length === refusalsBefore + 1, "expected one 400 for the " + kind + " create, saw " + (refused.length - refusalsBefore));
        const postsAfter = apiRequests("POST").length;
        assert(postsAfter === postsBefore + 1, kind + " create did not reach the server: POSTs " + postsBefore + " -> " + postsAfter);
        const notice = (await fieldState(page)).notice;
        assert(notice.includes("TRACKING_LAYOUT_GANTT_NEEDS_BARS"), kind + " answered something else: " + notice);
        const state = await fieldState(page);
        assert((await serverList(page)).some((item) => item.name === wanted) === false, kind + " was stored despite the refusal");
        assert(state.layoutIds.length === 0, kind + " appears among the register's rows despite the refusal");
        assert(!state.name, kind + " left a draft open in the window: " + state.name);
        assert(state.tab === "open", kind + " moved the window off the Open tab: " + state.tab);
        answers.push({ kind: kind, notice: notice, posts: postsAfter - postsBefore, status400: refused.length });
      }
      await capture(page, "s9-gantt-refused");
      return {
        kinds: answers.map((entry) => entry.kind),
        notice: answers[0].notice,
        refusals: answers.length,
        railEntry: railFromIssues,
        railOpenedFromIssues: railOpened,
        posts: answers.reduce((total, entry) => total + entry.posts, 0),
      };
    });

    assert(exceptions.length === 0, `page exceptions: ${exceptions.slice(0, 3).join(" | ")}`);
    assert(consoleErrors.length === 0, `console errors: ${consoleErrors.slice(0, 3).join(" | ")}`);
    assert(apiFailures.length === 0, `API 5xx: ${JSON.stringify(apiFailures.slice(0, 3))}`);
    report.counts = {
      scenarios: scenarios.length,
      passed: scenarios.filter((entry) => entry.status === "pass").length,
      apiCalls: apiCalls.length,
      exceptions: exceptions.length,
      consoleErrors: consoleErrors.length,
      apiFailures: apiFailures.length,
    };
    writeReport();
    log(`\nOK ${report.counts.passed}/${report.counts.scenarios} scenarios, ${report.counts.apiCalls} register calls`);
    log(`Artifacts: ${outDir}`);
  } catch (error) {
    writeReport();
    log(`\nFAILED ${String(error && error.stack ? error.stack : error)}`);
    log(`Artifacts: ${outDir}`);
    try {
      await capture(page, "failure");
    } catch {
      /* the failure screenshot is best-effort */
    }
    exitCode = 1;
  } finally {
    if (witness) await witness.stop();
    await chrome.stop().catch(() => {});
  }
  process.exit(exitCode);
}

main().catch((error) => {
  log(`FATAL ${String(error && error.stack ? error.stack : error)}`);
  process.exit(1);
});
