#!/usr/bin/env node
/**
 * ADM-006 browser witness: the Industry tab of Admin Preferences, observed in the served Preview.
 *
 * matrix row 132 of docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md
 * asks that "the stored industry type is readable, and the defaults Help ties to it change with it".
 * Help G57535-02 ch. 12 printed p. 9 gives the procedure ("Click the Industry tab. Select the option
 * that most closely aligns with your industry") and the table that names exactly two effects; ch. 14
 * printed p. 91 defines the tab and its four choices. Before this probe the tab did not exist in the
 * client at all: the choice was storable through the HTTP route (migration step 42) but no served
 * surface could read or write it.
 *
 * Nothing is mocked. The runtime is `startManagedRuntime()` - the same temporary SQLite preview
 * `python -m construction_pm.preview.server` builds, on a random port - the session is the product's
 * own persona login, and every value asserted here is either painted in the DOM or read back by a
 * fetch issued *inside the page*, on that session's cookie.
 *
 * Usage:
 *   node e2e/adm006-industry-tab-v26.mjs
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4174 node e2e/adm006-industry-tab-v26.mjs
 *
 * Output: a JSON report under the OS temp dir, plus frames in the gitignored `e2e/artifacts/` tree.
 * Nothing from this run is committed - the probe is the artifact, per the owner's 2026-12-18 directive.
 */

import { mkdirSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import {
  Page,
  artifactsDir,
  gitHead,
  launchChrome,
  startManagedRuntime,
  waitForHttp,
} from "./preview-e2e.mjs";

const baseUrl = process.env.CUBI_PREVIEW_URL || null;
const PROJECT = "preview-rps-01";
const outDir = join(artifactsDir, "adm-006-industry-tab");
const reportDir = join(tmpdir(), "adm-006-industry-tab");
mkdirSync(outDir, { recursive: true });
mkdirSync(reportDir, { recursive: true });

/** ch. 14 printed p. 91, in the order ch. 12 printed p. 9 prints the table. */
const PRINTED_CHOICES = [
  ["engineering_construction", "Engineering and Construction"],
  ["government_aerospace_defense", "Government, Aerospace and Defense"],
  ["high_technology_manufacturing_others", "High-Technology, Manufacturing and Others"],
  ["utilities_oil_gas", "Utilities, Oil and Gas"],
];

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const preferencesWrites = [];
const scenarios = [];
const screenshots = [];

function log(message) {
  process.stdout.write(`${message}\n`);
}

function assert(condition, message) {
  if (!condition) throw new Error(`ASSERTION_FAILED: ${message}`);
}

function record(id, name, status, details = {}) {
  // The verdict is the recorder's own field, spread last: S6 returns the HTTP status it read,
  // and `{ ...details }` in front of `status` used to let that 400 overwrite the pass, which
  // made the report tally 5 of 7 while the console printed six PASSes.
  scenarios.push({ id, name, at: new Date().toISOString(), ...details, status });
  log(`  ${status.toUpperCase()} ${id}. ${name}`);
}

async function scenario(id, name, body) {
  log(`\n[${id}] ${name}`);
  try {
    const details = (await body()) ?? {};
    // A clause with no surface to witness reports itself through this sentinel, so an
    // untested branch is recorded as a skip and never dressed up as a pass.
    if (details.__skipped) {
      record(id, name, "skipped", { reason: details.__skipped });
      return { skipped: true };
    }
    record(id, name, "pass", details);
    return details;
  } catch (error) {
    record(id, name, "fail", { error: String(error && error.stack ? error.stack : error) });
    throw error;
  }
}

async function capture(page, name) {
  const file = `adm-006-industry-tab/${name}.png`;
  await page.screenshot(file);
  screenshots.push(file);
}

async function openAdministration(page) {
  // The workspace restores its open windows across a document reload, so after S5's reload the
  // Administration window is already on screen and its first read is still in flight. Clicking
  // the rail again while a mounted window is loading leaves the shell's fresh
  // "Reading project administration…" placeholder painted and nothing to replace it
  // (adm006-diag-mount-1.txt: htmlLen 152, mounted=true, tabs [] at +1 s, +3 s and +7 s;
  // adm006-diag-reads-1.txt: the same window without the extra click paints fully by +8 s).
  // So the window is raised only when nothing is mounted, which is the convention
  // apps/web/e2e/tools005-summary-periods-v26.mjs:179 already documents, and the wait covers a
  // cold read: 17 administration reads had returned 2 s after the reload and the last ones at
  // ~2.3 s, so 60 s is headroom, not a lowered expectation.
  const mounted = await page.evaluate(`(() => {
    const host = document.querySelector("[data-administration-page]");
    return Boolean(host && (host.querySelector("[data-admin-tab]") || host.querySelector("[data-admin-body]")));
  })()`);
  if (!mounted) {
    const clicked = await page.evaluate(`(() => {
      const buttons = [...document.querySelectorAll('[data-menu="administration"]')];
      const button = buttons.find((entry) => entry.getClientRects().length > 0) ?? buttons[0];
      if (!button) return false;
      button.click();
      return true;
    })()`);
    assert(clicked, "the Administration menu button is missing from the served workspace");
  }
  await page.waitFor(
    `Boolean(document.querySelector('[data-administration-page] [data-admin-tab="industry"]'))`,
    "administration Industry tab",
    60000,
  );
  await sleep(400);
}

async function openIndustry(page) {
  await page.click('[data-administration-page] [data-admin-tab="industry"]');
  await page.waitFor(
    `document.querySelector('[data-administration-page] [data-admin-body]')?.dataset.adminActiveTab === "industry"`,
    "Industry tab body",
    20000,
  );
  await sleep(300);
}

/** Everything the Industry tab paints, read from its own nodes. */
const industryState = `(() => {
  const page = document.querySelector("[data-administration-page]");
  const body = page?.querySelector("[data-admin-body]");
  const form = page?.querySelector("[data-admin-preferences-form]");
  const select = form?.querySelector("[data-admin-industry-type]");
  const text = (node) => (node?.textContent ?? "").replace(/\\s+/g, " ").trim();
  return {
    activeTab: body?.dataset.adminActiveTab ?? null,
    tabs: [...(page?.querySelectorAll("[data-admin-tab]") ?? [])].map((tab) => ({
      key: tab.dataset.adminTab,
      selected: tab.getAttribute("aria-selected") === "true",
      label: text(tab),
    })),
    select: select
      ? {
          name: select.name,
          disabled: select.disabled,
          value: select.value,
          options: [...select.querySelectorAll("option")].map((option) => ({
            value: option.value,
            label: (option.textContent || "").trim(),
            selected: option.selected,
          })),
        }
      : null,
    current: text(page?.querySelector("[data-admin-industry-current]")),
    hint: text(page?.querySelector("[data-admin-industry-hint]")),
    meta: text(form?.querySelector("[data-admin-preferences-meta]")),
    save: Boolean(form?.querySelector('button[type="submit"]')),
    notice: text(page?.querySelector("[data-admin-notice]")),
    noticeState: page?.querySelector("[data-admin-notice]")?.dataset.state ?? null,
  };
})()`;

/** A choice is made the way an administrator makes it: a real select change, then Save. */
async function chooseIndustry(page, value) {
  const changed = await page.evaluate(`(() => {
    const select = document.querySelector('[data-administration-page] [data-admin-industry-type]');
    if (!select || select.disabled) return false;
    select.value = ${JSON.stringify(value)};
    if (select.value !== ${JSON.stringify(value)}) return false;
    select.dispatchEvent(new Event("change", { bubbles: true }));
    return true;
  })()`);
  assert(changed, `the Industry select would not take ${value}`);
  await sleep(300);
}

/**
 * Submit the Industry tab's form and collect the notices the client painted.
 *
 * The notice is painted for a moment and then the host's own reload re-renders the
 * workspace, so polling the DOM after the submit races the repaint and can miss it. The
 * observer is installed before the submit and records every text the notice node ever
 * held, which is what "the client reported the outcome" means in a served browser.
 */
async function saveIndustry(page) {
  const armed = await page.evaluate(`(() => {
    const root = document.querySelector("[data-administration-page]");
    if (!root) return false;
    window.__adm006Notices = [];
    const record = () => {
      const node = root.querySelector("[data-admin-notice]");
      const text = (node?.textContent ?? "").replace(/\\s+/g, " ").trim();
      if (text && window.__adm006Notices[window.__adm006Notices.length - 1] !== text) {
        window.__adm006Notices.push(text);
      }
    };
    record();
    window.__adm006Observer = new MutationObserver(record);
    window.__adm006Observer.observe(document.body, { childList: true, subtree: true });
    return true;
  })()`);
  assert(armed, "the Administration window is missing");
  const submitted = await page.evaluate(`(() => {
    const form = document.querySelector('[data-administration-page] [data-admin-preferences-form]');
    if (!form) return false;
    form.requestSubmit();
    return true;
  })()`);
  assert(submitted, "the Industry tab's preferences form is missing");
  await page.waitFor(
    `(() => { const n = document.querySelector('[data-administration-page] [data-admin-notice]'); return Boolean(n) && /saved|not saved/i.test(n.textContent || ""); })()`,
    "preferences save notice",
    15000,
  );
  await page.waitFor(`(() => {
    const body = document.querySelector('[data-administration-page] [data-admin-body]');
    return Boolean(body) && Boolean(body.querySelector('[data-admin-preferences-form]'));
  })()`, "repainted preferences form", 30000);
  await sleep(500);
  return page.evaluate(`(() => {
    window.__adm006Observer?.disconnect();
    return window.__adm006Notices ?? [];
  })()`);
}

/** The stored row as the server answers it, read on the page's own session. */
async function readPreferencesRow(page) {
  return page.evaluate(`(async () => {
    const response = await fetch(${JSON.stringify(`/api/projects/${PROJECT}/administration/preferences`)});
    return { status: response.status, body: await response.json() };
  })()`, { awaitPromise: true });
}

async function main() {
  let managed = null;
  let chrome = null;
  let url = baseUrl?.replace(/\/$/, "") ?? null;
  let threw = null;
  let report = null;

  try {
    if (url) {
      await waitForHttp(`${url}/preview/health`, 30000);
    } else {
      log("Starting an isolated preview runtime (temporary SQLite, random port)");
      managed = await startManagedRuntime();
      url = managed.baseUrl;
    }
    log(`Preview runtime: ${url}`);
    const health = await waitForHttp(`${url}/preview/health`, 15000);
    assert(health.status === "ok", "preview health status");

    chrome = await launchChrome();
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
      const target = params.request?.url ?? "";
      if (target.includes(`/api/projects/${PROJECT}/administration/preferences`)) {
        preferencesWrites.push({ method: params.request.method, url: target });
      }
    });
    page.cdp.on("Network.responseReceived", (params) => {
      const target = params.response?.url ?? "";
      if (target.includes("/api/") && params.response.status >= 400) {
        apiFailures.push({ status: params.response.status, url: target });
      }
    });

    report = {
      contract: "cubi-adm006-industry-tab.v1",
      baseUrl: url,
      gitHead: gitHead(),
      capturedAt: new Date().toISOString(),
      row: "matrix line 132 - ADM-006 Industry tab of Admin Preferences",
      clauses: [
        "the four printed choices are offered",
        "the choice is stored on the preferences row",
        "the derived pair is readable after a reload",
        "a value outside the four is refused",
        "the defaults Help ties to the choice",
      ],
      project: PROJECT,
      scenarios,
      screenshots,
      exceptions,
      consoleErrors,
      apiFailures,
      preferencesWrites,
    };

    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await sleep(400);

    await page.navigate(`${url}/preview/login?next=%2Fapp%3Fview%3Dlive`, "form", "login");
    await page.evaluate(`(() => {
      const button = document.querySelector('form.persona button[value="admin"]');
      if (!button) return false;
      button.click();
      return true;
    })()`);
    await page.waitForSelector(`[data-project-id="${PROJECT}"]`, "project chooser", 60000);
    await page.click(`[data-project-id="${PROJECT}"]`);
    await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows", 90000);
    await sleep(1000);
    // Every label asserted below is the client's English half; the preview starts in Persian.
    await page.evaluate(`(() => {
      const select = document.querySelector("[data-workspace-language]");
      if (!select) return false;
      setTimeout(() => {
        select.value = "en";
        select.dispatchEvent(new Event("change", { bubbles: true }));
      }, 0);
      return true;
    })()`);
    await page.waitFor(`document.documentElement.lang === "en"`, "English workspace", 180000);
    await page.waitFor(`Boolean(document.querySelector("#cp-activity-grid tbody tr[data-activity-id]"))`, "repainted grid", 60000);

    const rowBefore = await readPreferencesRow(page);
    assert(rowBefore.status === 200, `preferences read failed: ${rowBefore.status}`);

    await scenario("S1", "Admin Preferences offers the Industry tab beside Preferences (ch. 12 p. 9 step 3)", async () => {
      await openAdministration(page);
      const state = await page.evaluate(industryState);
      const keys = state.tabs.map((tab) => tab.key);
      const preferencesIndex = keys.indexOf("preferences");
      assert(preferencesIndex >= 0, `Preferences tab missing: ${JSON.stringify(keys)}`);
      assert(keys.includes("industry"), `Industry tab missing: ${JSON.stringify(keys)}`);
      // The printed dialog is one window; the new tab is a tab of it, not a replacement, and the
      // window still opens on the tab it opened on before.
      assert(
        state.tabs.find((tab) => tab.key === "preferences")?.selected === true,
        `default selection: ${JSON.stringify(state.tabs)}`,
      );
      await openIndustry(page);
      const opened = await page.evaluate(industryState);
      assert(opened.activeTab === "industry", `active tab: ${opened.activeTab}`);
      await capture(page, "s1-industry-tab");
      return {
        tabs: keys,
        industryTabPosition: keys.indexOf("industry"),
        label: opened.tabs.find((tab) => tab.key === "industry")?.label,
      };
    });

    await scenario("S2", "the tab paints the four choices of ch. 14 p. 91 and nothing else", async () => {
      const state = await page.evaluate(industryState);
      assert(state.select, "the Industry select is not painted");
      assert(state.select.name === "admin-industry-type", `select name: ${state.select.name}`);
      assert(state.select.disabled === false, "the select is disabled for the admin persona");
      const labels = state.select.options.map((option) => option.label);
      const values = state.select.options.map((option) => option.value);
      assert(labels[0] === "Not set", `first choice: ${labels[0]}`);
      assert(
        JSON.stringify(values) === JSON.stringify(["", ...PRINTED_CHOICES.map(([value]) => value)]),
        `option values: ${JSON.stringify(values)}`,
      );
      assert(
        JSON.stringify(labels) === JSON.stringify(["Not set", ...PRINTED_CHOICES.map(([, label]) => label)]),
        `option labels: ${JSON.stringify(labels)}`,
      );
      // The stored row of a fresh preview names no industry, and the tab says which effects that
      // leaves un-derived instead of showing an empty box.
      assert(
        /Stored industry: not set . terminology none derived . startup window none derived/.test(state.current),
        `stored line: ${state.current}`,
      );
      assert(/No industry is set/.test(state.hint), `hint: ${state.hint}`);
      await capture(page, "s2-four-choices");
      return { options: state.select.options, current: state.current };
    });

    await scenario("S3", "selecting restates the two printed effects and writes nothing", async () => {
      const writesBefore = preferencesWrites.filter((call) => call.method === "PUT").length;
      const chosen = [];
      for (const [value, label] of PRINTED_CHOICES) {
        await chooseIndustry(page, value);
        const state = await page.evaluate(industryState);
        const expected =
          value === "engineering_construction"
            ? ["Budgeted Units, Budgeted Cost, Original Duration", "Activities window"]
            : value === "utilities_oil_gas"
              ? ["Budgeted Units, Budgeted Cost, Original Duration", "Projects window"]
              : ["Planned Units, Planned Cost, Planned Duration", "Projects window"];
        assert(
          state.hint.includes(`terminology ${expected[0]}, default startup window ${expected[1]}`),
          `${label} hint: ${state.hint}`,
        );
        // p. 9's Note travels with the choice, because it is the page that prints the procedure.
        assert(
          state.hint.includes('Changing it later is "immediately effective for new users" but not for users already logged in'),
          `note line: ${state.hint}`,
        );
        chosen.push({ value, terminology: expected[0], startupWindow: expected[1] });
      }
      const writesAfter = preferencesWrites.filter((call) => call.method === "PUT").length;
      assert(writesAfter === writesBefore, `selection wrote to the server: ${JSON.stringify(preferencesWrites)}`);
      const row = await readPreferencesRow(page);
      assert(
        (row.body.industry_type ?? "") === (rowBefore.body.industry_type ?? ""),
        `the row moved without a save: ${JSON.stringify(row.body)}`,
      );
      await capture(page, "s3-effects-notice");
      return { chosen, preferencesWrites: preferencesWrites.length };
    });

    const saved = await scenario("S4", "Save writes industry_type once, under the revision the tab read", async () => {
      const revisionBefore = Number(rowBefore.body.revision);
      await chooseIndustry(page, "utilities_oil_gas");
      const state = await page.evaluate(industryState);
      assert(state.meta.includes(`Revision ${revisionBefore}`), `revision line: ${state.meta}`);
      const writesBefore = preferencesWrites.filter((call) => call.method === "PUT").length;
      const notices = await saveIndustry(page);
      assert(
        notices.some((text) => /Preferences saved\./.test(text)),
        `notices painted after the write: ${JSON.stringify(notices)}`,
      );
      assert(
        preferencesWrites.filter((call) => call.method === "PUT").length === writesBefore + 1,
        `write count: ${JSON.stringify(preferencesWrites)}`,
      );
      // Out of band, on the same session: what the server kept, not what the client rendered.
      const row = await readPreferencesRow(page);
      assert(row.body.industry_type === "utilities_oil_gas", `stored key: ${row.body.industry_type}`);
      assert(row.body.industry_terminology === "budgeted", `derived terminology: ${row.body.industry_terminology}`);
      assert(row.body.industry_startup_window === "projects", `derived window: ${row.body.industry_startup_window}`);
      assert(Number(row.body.revision) === revisionBefore + 1, `revision: ${row.body.revision}`);
      // The host drops its cached default-duration read on any preferences write, which re-renders
      // the workspace and remounts this window: the administrator has to land back on the tab they
      // were on, because ch. 12 printed p. 9 keeps them in the dialog. The remount re-runs the
      // window's own 13 reads, which measured 180 ms to 2.3 s each on this very runtime
      // (adm006-diag-reads-1.txt), so the wait is bounded on the repaint rather than on a fixed
      // sleep — walk 6 lost that race at 1500 ms and printed activeTab null while the reads were
      // still in flight.
      let repainted = true;
      try {
        await page.waitFor(
          `(() => {
            const body = document.querySelector("[data-administration-page] [data-admin-body]");
            return Boolean(
              body
              && body.dataset.adminActiveTab === "industry"
              && /Stored industry: utilities_oil_gas/.test(body.textContent || "")
            );
          })()`,
          "the Industry tab after the save remounts the window",
          30000,
        );
      } catch {
        repainted = false;
      }
      const shown = await page.evaluate(industryState);
      assert(
        repainted && shown.activeTab === "industry",
        `the save moved the dialog off the Industry tab: ${JSON.stringify({
          activeTab: shown.activeTab,
          tabs: shown.tabs.map((tab) => tab.key),
          meta: shown.meta,
        })}`,
      );
      assert(
        /Stored industry: utilities_oil_gas . terminology budgeted . startup window projects/.test(shown.current),
        `stored line after save: ${shown.current}`,
      );
      assert(shown.meta.includes(`Revision ${revisionBefore + 1}`), `revision line: ${shown.meta}`);
      await capture(page, "s4-saved-row");
      return {
        revisionBefore,
        revisionAfter: Number(row.body.revision),
        stored: row.body,
        noticesPainted: notices,
        activeTabAfterSave: shown.activeTab,
        currentLine: shown.current,
      };
    });

    await scenario("S5", "a reload of the served window reads the stored choice back", async () => {
      await page.navigate(`${url}/app?view=live`, null, "reload workspace");
      await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows", 90000);
      await page.waitFor(`document.documentElement.lang === "en"`, "English workspace", 120000);
      await sleep(800);
      await openAdministration(page);
      await openIndustry(page);
      const state = await page.evaluate(industryState);
      const option = state.select?.options.find((entry) => entry.value === "utilities_oil_gas");
      assert(option?.selected === true, `stored choice not selected after reload: ${JSON.stringify(state.select?.options)}`);
      assert(
        /Stored industry: utilities_oil_gas . terminology budgeted . startup window projects/.test(state.current),
        `stored line after reload: ${state.current}`,
      );
      // The General tab is untouched by the write, which is the whole-row rule the same dialog
      // follows for every other field of the row.
      assert(
        state.meta.includes(`Revision ${saved.revisionAfter} · preview-admin`),
        `revision line: ${state.meta}`,
      );
      await capture(page, "s5-after-reload");
      return { selected: option, current: state.current, meta: state.meta };
    });

    await scenario("S6", "the server refuses a choice outside the printed four and keeps the row", async () => {
      const refusedRecord = await page.evaluate(`(async () => {
        const base = ${JSON.stringify(`/api/projects/${PROJECT}/administration/preferences`)};
        const row = await fetch(base).then((response) => response.json());
        const response = await fetch(base, {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            currency: row.currency,
            unit_of_measure: row.unit_of_measure,
            date_display: row.date_display,
            decimal_places: row.decimal_places,
            fiscal_year_start_month: row.fiscal_year_start_month,
            wbs_category_name: row.wbs_category_name,
            password_policy_enabled: row.password_policy_enabled,
            industry_type: "mining_and_metals",
            expected_revision: row.revision,
          }),
        });
        const body = await response.json();
        const after = await fetch(base).then((entry) => entry.json());
        // The refusal envelope carries the code at the top level, the same shape
        // tests/test_admin_general_options_v26.py:1577 asserts on.
        return { refusal: { httpStatus: response.status, code: body?.code ?? body?.error?.code ?? null, kept: after.industry_type, revision: after.revision } };
      })()`, { awaitPromise: true });
      const refused = refusedRecord.refusal;
      assert(refused.httpStatus >= 400, `a bogus industry was accepted: ${JSON.stringify(refused)}`);
      assert(refused.code === "INVALID_ADMIN_INDUSTRY_TYPE", `refusal code: ${JSON.stringify(refused)}`);
      assert(refused.kept === "utilities_oil_gas", `the refusal changed the row: ${JSON.stringify(refused)}`);
      // An unknown key still reads back into the tab as the stored value rather than as a blank,
      // but a refusal cannot be the way to get there.
      await openIndustry(page);
      const state = await page.evaluate(industryState);
      assert(/Stored industry: utilities_oil_gas/.test(state.current), `stored line: ${state.current}`);
      await capture(page, "s6-refused-choice");
      return refused;
    });

    await scenario("S7", "the defaults the row's clause asks for: does the stored terminology reach another surface?", async () => {
      const painted = await page.evaluate(`(() => {
        const texts = [...document.querySelectorAll("body *")]
          .filter((node) => node.children.length === 0)
          .map((node) => (node.textContent || "").trim());
        return {
          neutral: texts.filter((text) => text === "Budgeted or Planned").length,
          plannedOnly: texts.filter((text) => text === "Planned Units").length,
          budgetedOnly: texts.filter((text) => text === "Budgeted Units").length,
        };
      })()`);
      if (painted.neutral === 0) {
        // The neutral label lives in the Activity Details window, which this walk does not open.
        // Say so instead of asserting a surface that is not on screen.
        return {
          __skipped:
            "the served workspace on this walk does not paint a terminology label; the neutral " +
            '"Budgeted or Planned" strings are at apps/web/src/workspace-activity-details.ts:964 ' +
            "and :1297, which no industry switch changes (Decision Register D-612 held item)",
        };
      }
      assert(
        painted.neutral > 0 && painted.plannedOnly === 0 && painted.budgetedOnly === 0,
        `terminology surfaces: ${JSON.stringify(painted)}`,
      );
      // Passing here is the gap, stated: the row stores the choice, the dialog prints its two
      // effects, and no other CUBI surface reads them, so p. 9's "defaults change with it" is not
      // met by this build.
      return { gapProvenOnScreen: painted };
    });

    report.finishedAt = new Date().toISOString();
    report.passed = scenarios.filter((entry) => entry.status === "pass").length;
    report.skipped = scenarios.filter((entry) => entry.status === "skipped").length;
    report.failed = scenarios.filter((entry) => entry.status === "fail").length;
    writeFileSync(
      join(reportDir, "adm006-industry-tab.json"),
      JSON.stringify(report, null, 2),
      "utf8",
    );
    log(`\nREPORT ${join(reportDir, "adm006-industry-tab.json")}`);
    log(`PASS=${report.passed} SKIP=${report.skipped} FAIL=${report.failed} exceptions=${exceptions.length} consoleErrors=${consoleErrors.length}`);
    assert(report.failed === 0, "a scenario failed");
    assert(exceptions.length === 0, `page exceptions: ${JSON.stringify(exceptions.slice(0, 3))}`);
    if (baseUrl) {
      log("apiFailures (an expected 4xx refusal is listed, not a defect): " + JSON.stringify(apiFailures.slice(0, 5)));
    } else {
      assert(
        apiFailures.filter((entry) => entry.status !== 400 && entry.status !== 409 && entry.status !== 422).length === 0,
        `unexpected API failures: ${JSON.stringify(apiFailures.slice(0, 5))}`,
      );
    }
  } catch (error) {
    threw = error;
    if (report) {
      report.error = String(error && error.stack ? error.stack : error);
      writeFileSync(join(reportDir, "adm006-industry-tab.json"), JSON.stringify(report, null, 2), "utf8");
    }
    log(`FAILED ${error}`);
    process.exitCode = 1;
  } finally {
    await chrome?.close?.().catch(() => {});
    await managed?.stop?.().catch(() => {});
  }
  if (threw) process.exitCode = 1;
}

await main();
