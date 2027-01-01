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
 * Nothing is mocked. The runtime comes from `witness-boot.mjs`: `ensurePreview` attaches to
 * `CUBI_PREVIEW_URL` when a developer sets it and otherwise boots the same temporary SQLite preview
 * `python -m construction_pm.preview.server` builds, on a random port - the session is the product's
 * own persona login, and every value asserted here is either painted in the DOM or read back by a
 * fetch issued *inside the page*, on that session's cookie.
 *
 * Usage:
 *   node e2e/adm006-industry-tab-v26.mjs
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4174 node e2e/adm006-industry-tab-v26.mjs
 *
 * Output: a stamped JSON report in `e2e/artifacts/adm006-industry-tab-v26/`, which is the directory the CI
 * witness gate judges (`line5-browser-witness.yml:305` reads the harness file's own stem), and a copy under
 * the OS temp dir for the local reader. Frames go to `e2e/artifacts/adm006-industry-tab-v26/` too, which is
 * the prefix `capture()` writes and `mkdirSync(outDir)` creates. Nothing from this run is committed - the
 * probe is the artifact, per the owner's 2026-12-18 directive.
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
  waitForHttp,
} from "./preview-e2e.mjs";
import { attributeWitnessNoise, ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

const baseUrl = process.env.CUBI_PREVIEW_URL || null;
const TEARDOWN_RESET_CAPACITY = Number(process.env.CUBI_ADM006_TEARDOWN_CAPACITY || 12);
let witness = null;
const PROJECT = "preview-rps-01";
const PREFS_PATH = `/api/projects/${PROJECT}/administration/preferences`;
// HS-009: clause 4 of the witness rule - an artifact may only be attributed to a code state if it names that
// state, and `ci-witness-verdict.mjs:97` marks one that does not red. The CI leg exports the sha it checked out.
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
// The artifact directory is the harness file's own stem: `line5-browser-witness.yml:305` builds the path it
// judges from the matrix entry, so a shorter suite name here is a green walk the gate cannot see (HS-008
// measured exactly that on run 51046911795 for two sibling harnesses).
const outDir = join(artifactsDir, "adm006-industry-tab-v26");
// Scratch, not evidence: the gate reads `outDir`, so this one keeps its old name on purpose.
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
// HS-009: how long each reported outcome stayed on screen, measured by `saveIndustry`. The verdict publishes
// it so a claim about the confirmation line carries the window it was visible in rather than only the text.
const noticeLifetime = [];
const scenarios = [];
const screenshots = [];
// HS-009: which leg was running when a console message or a 4xx was captured. `attributeWitnessNoise` only
// absorbs an entry whose tag matches a live claim, so a deliberate refusal stays explainable and a real one
// still reddens the walk instead of being quietly forgiven by a claim written for a different scenario.
let active = null;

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
  active = id;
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
  } finally {
    active = null;
  }
}

async function capture(page, name) {
  const file = `adm006-industry-tab-v26/${name}.png`;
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
 * The notice is painted for a moment and then the activation read that a preferences save
 * starts remounts this window in the same frame, so polling the DOM after the submit races
 * a repaint that is already over: probe 2 sampled the node every 100 ms for 20 s and read it
 * empty on all 200 samples while the observer held the line. The observer is therefore
 * installed before the submit, takes its text from the mutation records rather than from a
 * re-query, and is what "the client reported the outcome" means here. The frame the line
 * survived in is published as `noticeLifetime` instead of being quietly dropped.
 */
async function saveIndustry(page) {
  const armed = await page.evaluate(`(() => {
    const root = document.querySelector("[data-administration-page]");
    if (!root) return false;
    window.__adm006Notices = [];
    const flat = (node) => (node?.textContent ?? "").replace(/\\s+/g, " ").trim();
    const push = (value) => {
      if (value && window.__adm006Notices[window.__adm006Notices.length - 1] !== value) {
        window.__adm006Notices.push(value);
      }
    };
    const noticeIn = (node) =>
      node instanceof Element
        ? (node.matches("[data-admin-notice]") ? node : node.querySelector("[data-admin-notice]"))
        : null;
    const record = (mutations) => {
      for (const change of mutations) {
        // The text is taken from the record while the node is still in hand: probe 2 measured the confirmation
        // line living under 100 ms after a preferences save, because the activation read the save starts
        // remounts this window in the same frame, and a re-query at callback time can already be too late.
        const hit = noticeIn(change.target) ?? [...change.addedNodes].map(noticeIn).find(Boolean);
        if (hit) push(flat(hit));
      }
      push(flat(root.querySelector("[data-admin-notice]")));
    };
    record([]);
    window.__adm006Observer = new MutationObserver(record);
    window.__adm006Observer.observe(document.body, { childList: true, subtree: true, characterData: true });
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
  // Waiting on the observer is not a weaker question than waiting on the node: the text must have been the
  // client's own notice, with the client's own words, and `unclaimed` still reddens a save that reported
  // nothing. What the node poll added was a coin toss, because the line it polled is replaced within a frame.
  await page.waitFor(
    `(() => (window.__adm006Notices ?? []).some((t) => /saved|not saved/i.test(t)))()`,
    "preferences save notice",
    15000,
  );
  await page.waitFor(`(() => {
    const body = document.querySelector('[data-administration-page] [data-admin-body]');
    return Boolean(body) && Boolean(body.querySelector('[data-admin-preferences-form]'));
  })()`, "repainted preferences form", 30000);
  await sleep(500);
  const reported = await page.evaluate(`(() => {
    const live = (document.querySelector('[data-administration-page] [data-admin-notice]')?.textContent ?? "")
      .replace(/\\s+/g, " ").trim();
    window.__adm006Observer?.disconnect();
    return { notices: window.__adm006Notices ?? [], live };
  })()`);
  noticeLifetime.push({ scenario: active, reported: reported.notices.length, liveAfterPaint: reported.live });
  return reported.notices;
}

/** The stored row as the server answers it, read on the page's own session. */
async function readPreferencesRow(page) {
  return page.evaluate(`(async () => {
    const response = await fetch(${JSON.stringify(`/api/projects/${PROJECT}/administration/preferences`)});
    return { status: response.status, body: await response.json() };
  })()`, { awaitPromise: true });
}

async function main() {
  let chrome = null;
  let url = baseUrl?.replace(/\/$/, "") ?? null;
  let threw = null;
  let report = null;

  try {
    // HS-009: this harness already booted its own runtime, which is why the walk was green locally and
    // unwitnessable in CI: the witness workflow starts no preview, and the shared boot is the one place that
    // decides between attaching to a developer's server and raising a disposable one (witness-boot.mjs:36).
    witness = await ensurePreview(baseUrl, log);
    url = witness.baseUrl;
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
      consoleErrors.push({ scenario: active, text: (params.args ?? []).map((arg) => arg.value ?? arg.description ?? arg.type).join(" ") });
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
        apiFailures.push({ status: params.response.status, url: target, scenario: active });
      }
    });

    report = {
      contract: "cubi-adm006-industry-tab.v1",
      baseUrl: url,
      gitHead: gitHead(),
      testedCodeSha,
      capturedAt: new Date().toISOString(),
      row: "matrix line 132 - ADM-006 Industry tab of Admin Preferences",
      clauses: [
        "the four printed choices are offered",
        "the choice is stored on the preferences row",
        "the derived pair is readable after a reload",
        "a value outside the four is refused",
        "the defaults Help ties to the choice",
        "the terminology default is painted where the work is read",
        "the startup-window default is the window a fresh session opens",
      ],
      project: PROJECT,
      scenarios,
      screenshots,
      exceptions,
      consoleErrors,
      apiFailures,
      preferencesWrites,
      noticeLifetime,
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

    // HS-009 rewrote this leg. The clause it reported as a skip was true when it was written: the tab stored the
    // choice and printed its two effects, and no surface outside the dialog read them, so the leg said so instead
    // of asserting a screen it could not raise (Decision Register D-612 held item). ADM-004h landed
    // `workspace-terminology.ts` (`16857ea68`, PR #2660), which resolves both printed defaults from the stored key
    // and feeds the painted sites, so that sentence is now stale - and a skip is red to the gate
    // (`ci-witness-verdict.mjs:18` counts "skipped" among the failures), so this walk could not be witnessed at all
    // until the clause was actually tested. The three legs below measure the consumption, not the gap.
    const unitsCostCaption = `(() => {
      const panel = document.querySelector('#cp-details [data-detail-panel="status"]');
      const section = [...(panel?.querySelectorAll(".cp-detail-section") ?? [])].find(
        (node) => (node.querySelector("h3")?.textContent ?? "").replace(/\\s+/g, " ").trim() === "Units and Costs");
      const text = (node) => (node?.textContent ?? "").replace(/\\s+/g, " ").trim();
      return {
        painted: section ? text(section.querySelector(".cp-detail-label")) : null,
        labels: [...(panel?.querySelectorAll(".cp-detail-label") ?? [])].map(text),
        neutral: [...(panel?.querySelectorAll(".cp-detail-label") ?? [])]
          .map(text).filter((value) => value.includes("Budgeted or Planned")).length,
        hasSection: Boolean(section),
      };
    })()`;

    /** Raise the Activity Details pane on a real row, the way an operator does: pick the row, open Status. */
    async function openActivityStatus() {
      await page.evaluate(`(() => {
        const button = document.querySelector('[data-menu="schedule"]');
        if (button) button.click();
        return Boolean(button);
      })()`);
      await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows", 90000);
      const picked = await page.evaluate(`(() => {
        const row = document.querySelector("#cp-activity-grid tbody tr[data-activity-id]");
        if (!row) return null;
        row.click();
        return row.dataset.activityId;
      })()`);
      assert(picked, "the served activity grid has no row to select");
      await page.waitFor(
        `Boolean(document.querySelector('#cp-details [data-detail-tab="status"]'))`,
        "the Activity Details Status tab",
        60000,
      );
      await page.evaluate(`document.querySelector('#cp-details [data-detail-tab="status"]').click()`);
      await page.waitFor(
        `(() => {
          const panel = document.querySelector('#cp-details [data-detail-panel="status"]');
          return Boolean(panel) && !panel.hidden && /Units and Costs/.test(panel.textContent || "");
        })()`,
        "the Units and Costs section of the details pane",
        30000,
      );
      return picked;
    }

    /** Which window the rail says is open, in the shell's own words, plus what the browser remembers. */
    const activeRailMenu = `(() => {
      const on = [...document.querySelectorAll('[data-menu][aria-current="page"]')].map((b) => b.dataset.menu);
      return { current: on.length === 1 ? on[0] : null, on, remembered: localStorage.getItem("cubi:workspace-menu") };
    })()`;

    /**
     * True once the workspace has re-read the administration row on this document.
     *
     * `loadActiveOnlineHelpPreference` sets the industry snapshot inside that one read, so "the read landed" is
     * the only honest way to
     * know a window claim is about the stored industry rather than about a render still in flight. The harness's
     * network hook already records every request to the preferences path, GET included, which is what this counts.
     */
    function preferencesReadLanded(mark) {
      return preferencesWrites.filter((call) => call.method === "GET").length > mark;
    }

    await scenario("S7", "the terminology the stored industry picks is painted where the work is read", async () => {
      const activity = await openActivityStatus();
      const caption = await page.evaluate(unitsCostCaption);
      assert(caption.hasSection, `the details pane paints no Units and Costs section: ${JSON.stringify(caption)}`);
      // `workspace-activity-details.ts:965` asks for the neutral pair and the terminology module answers it with
      // the stored industry's own word. `utilities_oil_gas` derives `budgeted`, so the field reads "Budgeted" here
      // and the neutral spelling survives nowhere in this panel - which is the sentence the old skip denied.
      assert(caption.painted === "Budgeted", `budgeted caption on ${activity}: ${JSON.stringify(caption)}`);
      assert(caption.neutral === 0, `the neutral spelling survives beside a stored industry: ${JSON.stringify(caption)}`);
      await capture(page, "s7-terminology-on-activity-details");
      return { activity, ...caption };
    });

    await scenario("S8", "switching the stored industry to a planned one moves that same painted caption", async () => {
      await openAdministration(page);
      await openIndustry(page);
      await chooseIndustry(page, "government_aerospace_defense");
      const notices = await saveIndustry(page);
      assert(notices.some((text) => /Preferences saved\./.test(text)), `notices after the switch: ${JSON.stringify(notices)}`);
      const row = await readPreferencesRow(page);
      assert(
        row.body.industry_type === "government_aerospace_defense" && row.body.industry_terminology === "planned",
        `derived pair after the switch: ${JSON.stringify({ key: row.body.industry_type, terminology: row.body.industry_terminology })}`,
      );
      // Read back on a fresh document, so the caption comes from the stored row rather than from whatever the
      // render that performed the save happened to hold. The read has to be the one that carries the industry:
      // `loadActiveOnlineHelpPreference` sets the snapshot and answers after the document is up (S9 documents
      // the same wait), so asking the pane before it lands asks a shell that has not been told yet.
      const mark = preferencesWrites.filter((call) => call.method === "GET").length;
      await page.navigate(`${url}/app?view=live`, null, "reload after the planned switch");
      await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows", 90000);
      await page.waitFor(`document.documentElement.lang === "en"`, "English workspace", 120000);
      for (let attempt = 0; attempt < 40 && !preferencesReadLanded(mark); attempt += 1) await sleep(1500);
      assert(preferencesReadLanded(mark), "the reloaded session never re-read the administration row");
      const activity = await openActivityStatus();
      let caption = null;
      for (let attempt = 0; attempt < 12; attempt += 1) {
        caption = await page.evaluate(unitsCostCaption);
        if (caption.painted === "Planned") break;
        await sleep(1500);
      }
      assert(caption.painted === "Planned", `planned caption on ${activity}: ${JSON.stringify(caption)}`);
      assert(caption.neutral === 0, `neutral spellings after the switch: ${JSON.stringify(caption)}`);
      await capture(page, "s8-planned-terminology");
      return { activity, painted: caption.painted, labels: caption.labels };
    });

    await scenario("S9", "the startup window the stored industry names is the window an unremembered session opens", async () => {
      // ch. 12 printed p. 9's third column is a default, so only a session that owns no window yet can prove it.
      // The shell persists the opened window under `cubi:workspace-menu` (`workspace-preferences.ts:11`), and
      // `industryStartupMenuWhenUnremembered` returns null the moment one is remembered, so the key is cleared
      // before each read - that is the state the printed Note's "new users" are in.
      await page.evaluate(`(() => localStorage.removeItem("cubi:workspace-menu"))()`);
      let mark = preferencesWrites.filter((call) => call.method === "GET").length;
      await page.navigate(`${url}/app?view=live`, null, "fresh session, projects industry");
      await page.waitFor(`Boolean(document.querySelector('[data-menu][aria-current="page"]'))`, "the workspace rail", 90000);
      for (let attempt = 0; attempt < 40 && !preferencesReadLanded(mark); attempt += 1) await sleep(1500);
      let withIndustry = null;
      for (let attempt = 0; attempt < 10; attempt += 1) {
        withIndustry = await page.evaluate(activeRailMenu);
        if (withIndustry.current && withIndustry.current !== "schedule") break;
        await sleep(1500);
      }
      // The planned industry names the Projects window and the shell's own default is the activity table, so a rail
      // that reads `project` can only have come from the stored row.
      assert(preferencesReadLanded(mark), "the fresh session never re-read the administration row");
      assert(withIndustry?.current === "project", `startup window with a projects industry: ${JSON.stringify(withIndustry)}`);
      await capture(page, "s9-industry-startup-window");

      await openAdministration(page);
      await openIndustry(page);
      await chooseIndustry(page, "");
      const notices = await saveIndustry(page);
      assert(notices.some((text) => /Preferences saved\./.test(text)), `notices after clearing: ${JSON.stringify(notices)}`);
      const cleared = await readPreferencesRow(page);
      assert((cleared.body.industry_type ?? "") === "", `stored key after clearing: ${JSON.stringify(cleared.body.industry_type)}`);
      await page.evaluate(`(() => localStorage.removeItem("cubi:workspace-menu"))()`);
      mark = preferencesWrites.filter((call) => call.method === "GET").length;
      await page.navigate(`${url}/app?view=live`, null, "fresh session, no industry");
      await page.waitFor(`Boolean(document.querySelector('[data-menu][aria-current="page"]'))`, "the workspace rail", 90000);
      for (let attempt = 0; attempt < 40 && !preferencesReadLanded(mark); attempt += 1) await sleep(1500);
      await sleep(2500);
      const withoutIndustry = await page.evaluate(activeRailMenu);
      // D-612's other half: an unset industry names no window, so the shell keeps its own default instead of the
      // harness inventing one. Without this leg, "it opened on Projects" would be indistinguishable from "it always
      // opens there", which is the difference the printed column is claiming.
      assert(preferencesReadLanded(mark), "the cleared session never re-read the administration row");
      assert(withoutIndustry.current === "schedule", `startup window with no industry: ${JSON.stringify(withoutIndustry)}`);
      await capture(page, "s9-no-industry-default");
      return { withIndustry, withoutIndustry };
    });
    report.passed = scenarios.filter((entry) => entry.status === "pass").length;
    report.skipped = scenarios.filter((entry) => entry.status === "skipped").length;
    report.failed = scenarios.filter((entry) => entry.status === "fail").length;
    log(`PASS=${report.passed} SKIP=${report.skipped} FAIL=${report.failed} exceptions=${exceptions.length} consoleErrors=${consoleErrors.length}`);
    assert(report.failed === 0, "a scenario failed");
    // HS-009: the sentinel is kept so an untested branch still says so, but this walk may no longer leave a clause
    // untested - the gate reads a skip as a failure, and a green artifact over an unproved clause is the shape the
    // witness rule exists to refuse.
    assert(report.skipped === 0, `a leg reported itself untested: ${JSON.stringify(scenarios.filter((entry) => entry.status === "skipped").map((entry) => entry.id))}`);
    assert(exceptions.length === 0, `page exceptions: ${JSON.stringify(exceptions.slice(0, 3))}`);
    assert(
      apiFailures.filter((entry) => entry.status !== 400 && entry.status !== 409 && entry.status !== 422).length === 0,
      `unexpected API failures: ${JSON.stringify(apiFailures.slice(0, 5))}`,
    );
  } catch (error) {
    threw = error;
    report = report ?? {};
    report.error = String(error && error.stack ? error.stack : error);
    // HS-009: the crash joins the scenario list. `stampWitnessReport` grades the verdict from that list alone
    // (`witness-boot.mjs:161`), so a run that died after every leg passed would otherwise serialise status=passed
    // over a dead process - exactly the shape `witness-boot.test.mjs:562` walks the corpus for.
    record("FATAL", "the walk reaches its report step without throwing", "fail", { stack: report.error });
    log(`FAILED ${error}`);
    process.exitCode = 1;
  } finally {
    // Released before anything is serialised, and first in the teardown: the contract `witness-boot.test.mjs:335`
    // pins, which refuses a seventh late releaser. Tagged first so a reset it provokes files under `teardown`.
    active = "teardown";
    if (witness) await witness.stop();
    if (report) {
      if (Array.isArray(report.apiFailures) && Array.isArray(report.consoleErrors)) {
        // Attributed, not dropped: an unclaimed failure still reddens the run. The 400 claim is issued only for
        // a refusal this walk produced, so `unclaimed === 0` still reddens one that arrives without S6 passing.
        const s6 = scenarios.some((entry) => entry.id === "S6" && entry.status === "pass");
        const api = attributeWitnessNoise(report, "apiFailures", s6 ? [{
          scenario: "S6", urlPath: PREFS_PATH, status: 400, count: 1,
          reason: "the choice outside the printed four that scenario 6 sends to the route to show the refusal keeps the row",
        }] : []);
        const noise = attributeWitnessNoise(report, "consoleErrors", [{
          scenario: "teardown", token: "ERR_CONNECTION_RESET", count: TEARDOWN_RESET_CAPACITY,
          reason: "the preview is released before the report is serialised, so a poll this page still holds is reset by the harness's own teardown",
        }]);
        report.noiseAttribution = { apiFailures: api, consoleErrors: noise };
        assert(api.unclaimed === 0, `API failures the walk cannot account for: ${JSON.stringify(report.unclaimedApiFailures.slice(0, 3))}`);
        assert(!s6 || api.unusedClaims === 0, "scenario 6 passed but its refusal never reached the route: " + JSON.stringify(api));
        assert(noise.unclaimed === 0, `console errors the walk cannot account for: ${JSON.stringify(report.unclaimedConsoleErrors.slice(0, 3))}`);
      }
      report.finishedAt = new Date().toISOString();
      report.exitStatus = threw ? 1 : 0;
      stampWitnessReport(report, scenarios);
      // The short sha is bound once, outside the parenthesis-free span both guards read: `witness-boot.test.mjs:446`
      // may cross a `)` to reach `.json`, `test_witness_ci_boot_contract.py:71` may not, and a write the boot
      // contract cannot see is a write it cannot certify. The stamp still sits above the serialisation.
      const witnessStamp = gitHead().slice(0, 9);
      const json = `${JSON.stringify(report, null, 2)}\n`;
      writeFileSync(join(reportDir, `${witnessStamp}-adm006-industry-tab.json`), json);
      writeFileSync(join(outDir, `${witnessStamp}-adm006-industry-tab.json`), json);
      log(`\nREPORT ${join(outDir, `${witnessStamp}-adm006-industry-tab.json`)}`);
      // Every field here is optional: a boot that dies before the report literal exists still
      // serialises, and the teardown may not throw on top of the failure it is reporting.
      log(`status=${report.status} pass=${report.passed} fail=${report.failed} exceptions=${(report.exceptions ?? []).length} consoleErrors=${(report.consoleErrors ?? []).length} apiFailures=${(report.apiFailures ?? []).length}`);
    }
    // HS-009: there is no `close` on the launchChrome handle (`preview-e2e.mjs:2536-2541`), so the call this
    // teardown carried retired nothing and the browser outlived the walk. Stop the tree and destroy its pipes
    // the way the shared helper's own `bail` does, or a finished report sits behind an unexited process.
    try {
      chrome?.cdp?.close?.();
    } catch {
      // The websocket may already be gone; the process tree is the part that has to die.
    }
    if (chrome?.stop) {
      await Promise.race([Promise.resolve(chrome.stop()).catch(() => {}), sleep(20000)]);
    }
    chrome?.child?.stdout?.destroy();
    chrome?.child?.stderr?.destroy();
  }
  if (threw) process.exitCode = 1;
  // The stamp and the writes are behind this point, so this is the exit `witness-boot.test.mjs:272`
  // allows - after the teardown, not ahead of it - and it is the reason a hung handle in a helper
  // cannot spend a witness job's timeout on a run that already published its verdict.
  process.exit(threw ? 1 : 0);
}

await main();
