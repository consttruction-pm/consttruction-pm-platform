#!/usr/bin/env node
/**
 * Row 92 — the Security Profiles dialog's own write path, walked in Chromium.
 *
 * Row 91 read Chapter 8's *Delete Projects* box off the served dialog and proved what the box decides at the
 * route (`tests/test_project_delete_privilege_gate_v26.py`), but it had to leave the dialog's write surface
 * un-walked: scenario 07 selected the seeded profiles and looked at their checkboxes, so every sentence about
 * pp. 61-73 that involved Save, Add or Delete stayed a reading of the TypeScript rather than a measurement of
 * the page. This harness is that walk. It types a name into the served form, ticks the same box, presses the
 * form's own submit button, and then checks the write three ways: the notice the dialog paints, the list the
 * dialog re-renders, and the store read back over the same session cookie.
 *
 * The dialog is not a mock of the administration API. `createSecurityProfile`, `updateSecurityProfile` and
 * `deleteSecurityProfile` (`apps/web/src/workspace-administration.ts:3619,3646,3675`) are the only way this
 * harness writes a profile, and the assertions are on what the product does with them:
 *   - a new draft is writable where every shipped row is locked, and it needs a name before the button unlocks
 *     (p. 76), which the handler applies to the button directly rather than by re-rendering (line 8466);
 *   - ticking a box stores the closure of `implies`, not just the tick (`autoSelectedPrivileges`, line 3537),
 *     which is why `project.add_project_activity_codes` arrives with its edit twin;
 *   - a `requires` edge is *not* closed client-side, so the blocked notice (p. 69) and the server's refusal
 *     (PRIVILEGE_PREREQUISITE_MISSING) are two different guards on the same click;
 *   - a form that raced the server gets REVISION_CONFLICT and the dialog reloads the stored set (line 9443);
 *   - the built-in row is refused by the button (`editable: false`, security_profiles.py:207) and the default
 *     row by the server, which is why both refusals have to be witnessed separately.
 *
 * Nothing here writes a project, a session or a privilege the product does not already expose, and the two
 * profiles this run creates are deleted by the last scenario over the same button, so the served preview is
 * left as it was found.
 *
 * Usage:
 *   CUBI_TESTED_CODE_SHA=<code commit> node e2e/security-profile-write-v26.mjs
 *
 * Boots its own full-stack preview through e2e/witness-boot.mjs and stops it first in the finally. Set
 * CUBI_PREVIEW_URL to attach to a preview you already serve.
 */

import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead, pinWorkspaceLanguage } from "./preview-e2e.mjs";
import { attributeWitnessNoise, ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const outDir = join(artifactsDir, "security-profile-write-v26");
mkdirSync(outDir, { recursive: true });

const SCENARIO_IDS = ["01", "02", "03", "04", "05", "06", "07", "08"];
const STAMP = Date.now().toString(36).toUpperCase();
const ADMIN = "Project administrator";
/** Chapter 8's box (G57530-01 p. 68) — the one rows 89-91 followed. */
const BOX = "project.delete_projects";
/** A `requires` edge: p. 69's "you must assign these privileges before you can select the marked ones". */
const DEPENDENT = "project.add_edit_delete_template_documents";
const PREREQUISITE = "project.add_edit_delete_documents";
/** An `implies` edge the client closes and the server re-closes: p. 63's "this privilege also selects". */
const IMPLIER = "project.add_project_activity_codes";
const IMPLIED = "project.edit_project_activity_codes";
/** The two seeded rows the dialog refuses to edit, one locked by the product and one by being the default. */
const BUILTIN = "sp-project-superuser";
const DEFAULT = "sp-project-read-only";
const SEALED = "preview-rps-01";
const ADMIN_API = `/api/projects/${SEALED}/administration`;
const PROFILE_API = `${ADMIN_API}/security-profiles`;
const NAME_A = `R92 BOX ${STAMP}`;
const NAME_B = `R92 DEP ${STAMP}`;

const scenarios = [];
const screenshots = [];
const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const reads = [];
const writes = [];
let current = "boot";
let report = null;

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
  const file = `security-profile-write-v26/${name}.png`;
  await page.screenshot(file);
  screenshots.push(`${name}.png`);
  return file;
}

/* ------------------------------------------------------------------ *
 * The seams this row needs
 * ------------------------------------------------------------------ */

/** One fetch from inside the served page, so the write carries the browser's own session cookie. */
async function rest(page, method, path, body = null) {
  const answer = await page.evaluate(`(async () => {
    const response = await fetch(${JSON.stringify(path)}, {
      method: ${JSON.stringify(method)},
      headers: ${body ? '{ "Content-Type": "application/json" }' : "{}"},
      body: ${body === null ? "undefined" : JSON.stringify(JSON.stringify(body))},
      credentials: "same-origin",
      redirect: "manual",
    });
    let json = null;
    try { json = await response.json(); } catch { json = null; }
    const clean = (row) => row && ({
      profile_id: row.profile_id, name: row.name, scope: row.scope, revision: row.revision,
      editable: row.editable, is_builtin: row.is_builtin, is_default: row.is_default,
      assigned_users: row.assigned_users, privileges: (row.privileges ?? []).slice().sort(),
    });
    return {
      status: response.status,
      code: json?.code ?? null,
      message_key: json?.message_key ?? null,
      details: json?.details ?? null,
      deleted: json?.deleted ?? null,
      profile: clean(json?.profile),
      profiles: Array.isArray(json?.profiles) ? json.profiles.map(clean) : null,
      privileges: Array.isArray(json?.privileges) ? json.privileges.map((row) => row.key) : null,
      effective: Array.isArray(json?.effective) ? json.effective : null,
      assigned_profile_ids: Array.isArray(json?.assigned_profile_ids) ? json.assigned_profile_ids : null,
      can_edit_security_profiles: json?.can_edit_security_profiles ?? null,
    };
  })()`, { awaitPromise: true });
  reads.push({ scenario: current, method, path, status: answer.status, code: answer.code });
  return answer;
}

async function loginAs(page, label) {
  await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
  const hasPersonas = await page.evaluate('Boolean(document.querySelector(".persona"))');
  if (!hasPersonas) {
    await page.evaluate(
      `fetch("/preview/logout", { method: "POST", redirect: "manual" }).then((response) => response.status)`,
      { awaitPromise: true },
    );
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, ".persona", "persona cards after sign out");
  }
  const clicked = await page.evaluate(`(() => {
    const button = [...document.querySelectorAll("form button")].find((item) => (item.textContent || "").trim().startsWith(${JSON.stringify(label)}));
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, `${label} login button is missing`);
  await page.waitForSelector(`[data-project-id="${SEALED}"]`, "project selection");
  await page.click(`[data-project-id="${SEALED}"]`);
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows");
  await sleep(1200);
}

async function openRegister(page, locale = "en") {
  await page.navigate(`${baseUrl}/app?view=live`, "form", "workspace reload");
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows after reload");
  await sleep(900);
  await pinWorkspaceLanguage(page, locale);
  const clicked = await page.evaluate(`(() => {
    const buttons = [...document.querySelectorAll('[data-menu="project"]')];
    const button = buttons.find((item) => item.getClientRects().length > 0) ?? buttons[0];
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, "the Projects menu button is missing");
  await page.waitForSelector("tr[data-project-row]", "the Projects register rows");
  await sleep(500);
}

/** Administration > Security Profiles, in the served shell, ending on the Project scope list. */
async function openSecurityProfiles(page, scope = "project") {
  const found = await page.evaluate(`(() => {
    const trigger = document.querySelector('[data-desktop-menu="administration"]');
    if (!trigger) return false;
    if (trigger.getAttribute("aria-expanded") !== "true") trigger.click();
    return true;
  })()`);
  assert(found, "the administration menu is missing from the served shell");
  await sleep(300);
  let clicked = false;
  for (let attempt = 0; attempt < 12 && !clicked; attempt += 1) {
    clicked = await page.evaluate(`(() => {
      const item = document.querySelector('[data-desktop-command="admin.security"]');
      if (!item || item.disabled || !item.getClientRects().length) return false;
      item.click();
      return true;
    })()`);
    if (!clicked) await sleep(200);
  }
  assert(clicked, "Administration > Security Profiles is missing, hidden or disabled");
  await page.waitFor(
    'Boolean(document.querySelector("[data-administration-page] [data-admin-tab]"))',
    "the administration window's tabs",
    90000,
  );
  await page.click('[data-administration-page] [data-admin-tab="security"]');
  await page.waitFor(
    'document.querySelector("[data-administration-page] [data-admin-body]")?.dataset.adminActiveTab === "security"',
    "the Security Profiles tab to be the active one",
    60000,
  );
  await page.waitFor(
    'Boolean(document.querySelector("[data-admin-security-scope]")) || Boolean(document.querySelector("[data-admin-security-error]"))',
    "the profile scope switch or its failure notice",
    30000,
  );
  const broken = await page.evaluate('document.querySelector("[data-admin-security-error]")?.textContent ?? ""');
  assert(!broken, `the served Security Profiles dialog reports ${JSON.stringify(broken)}`);
  await page.click(`[data-admin-security-scope="${scope}"]`);
  await page.waitFor(
    `document.querySelector('[data-admin-security-scope="${scope}"]')?.getAttribute("aria-pressed") === "true"`,
    `the ${scope} profile list`,
    30000,
  );
  await sleep(400);
}

async function pickProfile(page, profileId) {
  await page.click(`[data-admin-security-profile="${profileId}"]`);
  await page.waitFor(
    `document.querySelector('[data-admin-security-profile="${profileId}"]')?.getAttribute("aria-current") === "true"`,
    `the ${profileId} profile to be the selected one`,
    30000,
  );
  await sleep(300);
}

/** The whole editable shape of the form as the operator sees it. */
function readForm(page) {
  return page.evaluate(`(() => {
    const form = document.querySelector("[data-admin-profile-form]");
    const name = form?.querySelector('input[name="admin-profile-name"]');
    const submit = form?.querySelector("button[type=submit]");
    const box = document.querySelector('[data-admin-privilege="${BOX}"]');
    const active = document.querySelector("[data-admin-security-profile][aria-current='true']");
    return {
      hasForm: Boolean(form),
      nameValue: name?.value ?? null,
      nameDisabled: name ? name.disabled === true : null,
      submitText: (submit?.textContent ?? "").replace(/\\s+/g, " ").trim(),
      submitDisabled: submit ? submit.disabled === true : null,
      count: document.querySelector("[data-admin-privilege-count]")?.textContent?.trim() ?? null,
      cancel: Boolean(document.querySelector('[data-admin-action="cancel-profile"]')),
      addDisabled: document.querySelector('[data-admin-action="new-profile"]')?.disabled === true,
      deleteDisabled: document.querySelector("[data-admin-security-delete]")?.disabled === true,
      boxChecked: box ? box.checked === true : null,
      boxDisabled: box ? box.disabled === true : null,
      selected: active?.getAttribute("data-admin-security-profile") ?? null,
      shippedNotice: [...document.querySelectorAll("[data-admin-body] .cp-register-notice")]
        .map((row) => (row.textContent ?? "").replace(/\\s+/g, " ").trim()).join(" | "),
      blocked: document.querySelector("[data-admin-privilege-blocked]")?.textContent?.replace(/\\s+/g, " ").trim() ?? "",
      applied: document.querySelector("[data-admin-security-applied]")?.textContent?.replace(/\\s+/g, " ").trim() ?? "",
      noticeState: document.querySelector("[data-admin-notice]")?.dataset.state ?? null,
      noticeText: (document.querySelector("[data-admin-notice]")?.textContent ?? "").replace(/\\s+/g, " ").trim(),
      listed: [...document.querySelectorAll("[data-admin-security-profile]")]
        .map((row) => row.getAttribute("data-admin-security-profile")),
      listedText: [...document.querySelectorAll("[data-admin-security-profile]")]
        .map((row) => (row.textContent ?? "").replace(/\\s+/g, " ").trim()),
    };
  })()`);
}

/** Tick or untick a served checkbox the way a click does, so the dialog's own closure runs. */
async function tick(page, key, want = true) {
  const done = await page.evaluate(`(() => {
    const input = document.querySelector('[data-admin-privilege="${key}"]');
    if (!input || input.disabled) return false;
    if (input.checked !== ${want ? "true" : "false"}) {
      input.click();
      input.dispatchEvent(new Event("change", { bubbles: true }));
    }
    return true;
  })()`);
  assert(done, `${key} is missing or disabled in the served grid`);
  await sleep(350);
}

async function nameTheDraft(page, value) {
  const typed = await page.evaluate(`(() => {
    const input = document.querySelector('[data-admin-profile-form] input[name="admin-profile-name"]');
    if (!input || input.disabled) return false;
    input.value = ${JSON.stringify(value)};
    input.dispatchEvent(new Event("input", { bubbles: true }));
    return true;
  })()`);
  assert(typed, "the served Add dialog has no writable name field");
  await sleep(250);
}

async function pressAdd(page) {
  await page.click('[data-admin-action="new-profile"]');
  await page.waitFor(
    'Boolean(document.querySelector("[data-admin-action=\\"cancel-profile\\"]"))',
    "the draft's Cancel control",
    20000,
  );
  await sleep(300);
}

async function save(page) {
  const clicked = await page.evaluate(`(() => {
    const submit = document.querySelector('[data-admin-profile-form] button[type=submit]');
    if (!submit || submit.disabled) return false;
    submit.click();
    return true;
  })()`);
  assert(clicked, "the profile form's own submit button was missing or disabled when the walk pressed it");
  await page.waitFor(
    'Boolean(document.querySelector("[data-admin-notice]"))',
    "the dialog's write notice",
    40000,
  );
  await sleep(1200);
}

/** Wait for the notice the dialog paints after a write, and read it once. */
async function waitNotice(page, state) {
  await page.waitFor(
    `document.querySelector("[data-admin-notice]")?.dataset.state === ${JSON.stringify(state)}`,
    `the ${state} write notice`,
    40000,
  );
  const text = await page.evaluate(
    `(document.querySelector("[data-admin-notice]")?.textContent ?? "").replace(/\\s+/g, " ").trim()`,
  );
  writes.push({ scenario: current, state, text });
  return text;
}

async function listProfiles(page, scope = "project") {
  const view = await rest(page, "GET", `${PROFILE_API}?scope=${scope}`);
  assert(view.status === 200, `the profile list reads ${view.status} ${view.code}`);
  return view;
}

function findProfile(view, id) {
  return (view.profiles ?? []).find((row) => row.profile_id === id) ?? null;
}

/* ------------------------------------------------------------------ *
 * The walk
 * ------------------------------------------------------------------ */

async function main() {
  const witness = await ensurePreview(baseUrl, log);
  baseUrl = witness.baseUrl;
  const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);
  if (!(health.status === "ok" || health.status === 200)) throw new Error(`preview health ${health.status}`);
  log(`witness: ${witness.runtime ? "booted" : "attached"} (preview ${baseUrl})`);

  const before = await (async () => {
    const chrome = await launchChrome();
    return { chrome };
  })();
  const chrome = before.chrome;
  const page = new Page(chrome.cdp);
  await page.initialize();
  await page.cdp.send("Network.enable", {});
  page.cdp.on("Runtime.exceptionThrown", (params) => {
    exceptions.push({ scenario: current, text: params.exceptionDetails?.exception?.description ?? params.exceptionDetails?.text ?? "unknown exception" });
  });
  page.cdp.on("Runtime.consoleAPICalled", (params) => {
    if (params.type !== "error") return;
    consoleErrors.push({ scenario: current, text: (params.args ?? []).map((arg) => arg.value ?? arg.description ?? arg.type).join(" ") });
  });
  page.cdp.on("Network.responseReceived", (params) => {
    const url = params.response?.url ?? "";
    if (!url.includes("/api/")) return;
    const status = params.response?.status ?? 0;
    if (status < 400) return;
    apiFailures.push({ scenario: current, status, url: url.replace(baseUrl, "").split("?")[0] });
  });

  try {
    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1366, height: 768, deviceScaleFactor: 1, mobile: false });
    await loginAs(page, ADMIN);

    const opening = await listProfiles(page);
    assert(opening.can_edit_security_profiles === true, "the signed-in administrator cannot edit security profiles in this runtime");
    const seededIds = (opening.profiles ?? []).map((row) => row.profile_id);

    report = {
      contract: "cubi-security-profile-write-v26.v1",
      baseUrl,
      gitHead: gitHead(),
      testedCodeSha,
      capturedAt: new Date().toISOString(),
      helpAuthority: {
        addEditDelete: "G57530-01 p. 63 (the Add/Edit/Delete Security Profiles privilege, pp. 61-73)",
        namedDraft: "p. 76 (a new profile needs a name; Default guards deletion)",
        prerequisite: "p. 69 ('You must assign these privileges before you can select the marked ones')",
        alsoSelects: "p. 63 ('This privilege also selects …')",
        inUse: "p. 78 (an assigned profile is removed by un-assigning it first)",
      },
      fixtures: {
        sealed: SEALED, builtin: BUILTIN, defaultProfile: DEFAULT, box: BOX,
        dependent: DEPENDENT, prerequisite: PREREQUISITE, implier: IMPLIER, implied: IMPLIED,
        nameA: NAME_A, nameB: NAME_B,
      },
      seededProfileIds: seededIds,
      catalogueCount: (opening.privileges ?? []).length,
      scenarios,
      screenshots,
      reads,
      writes,
      exceptions,
      consoleErrors,
      apiFailures,
    };

    await openRegister(page);
    await openSecurityProfiles(page);

    await scenario("01", "the shipped rows are locked and Add opens a draft that is not", async () => {
      await pickProfile(page, BUILTIN);
      const shipped = await readForm(page);
      assert(shipped.nameDisabled === true, "the built-in profile's name field was writable");
      assert(shipped.boxDisabled === true, "the built-in profile's privilege boxes were editable");
      assert(shipped.deleteDisabled === true, "the built-in profile's Delete button was enabled");
      assert(/shipped by the product/i.test(shipped.shippedNotice), `no shipped-row notice: ${shipped.shippedNotice}`);
      assert(shipped.addDisabled === false, "the Add button is disabled for a profile-administrator session");
      await pressAdd(page);
      const draft = await readForm(page);
      assert(draft.nameDisabled === false, "the new draft's name field is not writable");
      assert(draft.nameValue === "", `the new draft starts with ${JSON.stringify(draft.nameValue)}`);
      assert(draft.cancel === true, "the draft has no Cancel control");
      assert(/Add profile/i.test(draft.submitText), `the draft's submit button reads ${JSON.stringify(draft.submitText)}`);
      assert(draft.count === `0 / ${report.catalogueCount}`, `the draft's count reads ${JSON.stringify(draft.count)}`);
      assert(draft.boxDisabled === false, "the draft's Delete Projects box is disabled before anything is ticked");
      await capture(page, "01-add-opens-a-writable-draft");
      return {
        shipped: { nameDisabled: shipped.nameDisabled, boxDisabled: shipped.boxDisabled, deleteDisabled: shipped.deleteDisabled },
        draft: { submitText: draft.submitText, count: draft.count, cancel: draft.cancel },
      };
    });

    await scenario("02", "an unnamed draft cannot be saved and naming it unlocks the button", async () => {
      const blank = await readForm(page);
      assert(blank.submitDisabled === true, "an unnamed draft could be submitted");
      await nameTheDraft(page, "   ");
      const spaced = await readForm(page);
      assert(spaced.submitDisabled === true, "a name of spaces alone unlocked the button");
      await nameTheDraft(page, NAME_A);
      const named = await readForm(page);
      assert(named.submitDisabled === false, `${NAME_A} did not unlock the submit button`);
      assert(named.nameValue === NAME_A, `the field reads ${JSON.stringify(named.nameValue)}`);
      await capture(page, "02-named-draft-unlocks-save");
      return { blankDisabled: blank.submitDisabled, spacedDisabled: spaced.submitDisabled, namedDisabled: named.submitDisabled };
    });

    let profileA = null;
    await scenario("03", "ticking Chapter 8's box and pressing Save writes a custom profile the store agrees to", async () => {
      await tick(page, BOX);
      const armed = await readForm(page);
      assert(armed.boxChecked === true, "the box did not read ticked after the click");
      assert(armed.count === `1 / ${report.catalogueCount}`, `the count reads ${armed.count} after one tick`);
      await save(page);
      const notice = await waitNotice(page, "ok");
      assert(/Security profile added/i.test(notice), `the add notice reads ${JSON.stringify(notice)}`);
      const view = await listProfiles(page);
      const mine = (view.profiles ?? []).filter((row) => row.name === NAME_A);
      assert(mine.length === 1, `the store lists ${mine.length} profiles named ${NAME_A}`);
      profileA = mine[0].profile_id;
      assert(/^sp-[0-9a-f]{12}$/.test(profileA), `the written profile id is ${profileA}`);
      assert(seededIds.includes(profileA) === false, "the written id collides with a seeded profile");
      assert(mine[0].privileges.join() === BOX, `${profileA} stores ${JSON.stringify(mine[0].privileges)}`);
      assert(mine[0].editable === true && mine[0].is_builtin === false, `${profileA} is not an editable custom row`);
      assert(mine[0].revision === 1, `${profileA} starts at revision ${mine[0].revision}`);
      const painted = await readForm(page);
      assert(painted.listed.includes(profileA), `${profileA} is not in the re-rendered list`);
      await capture(page, "03-box-saved-through-the-dialog");
      return {
        notice, profileId: profileA, stored: mine[0].privileges, revision: mine[0].revision,
        editable: mine[0].editable, countAfterTick: armed.count,
      };
    });

    await scenario("04", "the written row's box is editable where the built-in row's is disabled", async () => {
      assert(profileA, "scenario 03 wrote no profile to compare against");
      await openRegister(page);
      await openSecurityProfiles(page);
      await pickProfile(page, profileA);
      const written = await readForm(page);
      assert(written.boxChecked === true, `${profileA} reads unticked after a reload`);
      assert(written.boxDisabled === false, `${profileA}'s box is disabled: a dialog-written row is treated as shipped`);
      assert(written.deleteDisabled === false, `${profileA}'s Delete button is disabled even though it is custom`);
      assert(written.count === `1 / ${report.catalogueCount}`, `the written row's count reads ${written.count}`);
      await pickProfile(page, BUILTIN);
      const builtin = await readForm(page);
      assert(builtin.boxChecked === true && builtin.boxDisabled === true, `the built-in row reads ${JSON.stringify(builtin)}`);
      await capture(page, "04-written-row-vs-shipped-row");
      return {
        written: { checked: written.boxChecked, disabled: written.boxDisabled, count: written.count },
        builtin: { checked: builtin.boxChecked, disabled: builtin.boxDisabled },
      };
    });

    let profileB = null;
    await scenario("05", "a dependent box is warned about, refused by the server, and saved once its prerequisite is ticked", async () => {
      await pressAdd(page);
      await nameTheDraft(page, NAME_B);
      await tick(page, DEPENDENT);
      const warned = await readForm(page);
      assert(warned.blocked.includes("You must assign these privileges"), `no prerequisite warning: ${JSON.stringify(warned.blocked)}`);
      assert(warned.blocked.includes("Add/Edit/Delete Work Products and Documents"), `the warning does not name the missing privilege by its served label: ${warned.blocked}`);
      await save(page);
      const notice = await waitNotice(page, "error");
      assert(/requires a privilege that is not selected/i.test(notice), `the refusal reads ${JSON.stringify(notice)}`);
      const afterRefusal = await listProfiles(page);
      assert(
        (afterRefusal.profiles ?? []).some((row) => row.name === NAME_B) === false,
        "the refused write still created a profile",
      );
      await tick(page, PREREQUISITE);
      const cleared = await readForm(page);
      assert(cleared.blocked === "", `the warning survived the prerequisite tick: ${cleared.blocked}`);
      await save(page);
      const added = await waitNotice(page, "ok");
      assert(/Security profile added/i.test(added), `the second save reads ${JSON.stringify(added)}`);
      const view = await listProfiles(page);
      const mine = (view.profiles ?? []).filter((row) => row.name === NAME_B);
      assert(mine.length === 1, `the store lists ${mine.length} rows named ${NAME_B}`);
      profileB = mine[0].profile_id;
      assert(
        mine[0].privileges.join() === [DEPENDENT, PREREQUISITE].sort().join(),
        `${profileB} stores ${JSON.stringify(mine[0].privileges)}`,
      );
      await capture(page, "05-prerequisite-guard-both-sides");
      return {
        refusalNotice: notice, addNotice: added, profileId: profileB,
        stored: mine[0].privileges, warning: warned.blocked.slice(0, 120),
      };
    });

    await scenario("06", "a form that raced the server meets the conflict notice and reloads what is stored", async () => {
      assert(profileA, "scenario 03 wrote no profile to race");
      await openRegister(page);
      await openSecurityProfiles(page);
      await pickProfile(page, profileA);
      const held = await readForm(page);
      assert(held.count === `1 / ${report.catalogueCount}`, `the dialog holds ${held.count} before the race`);
      const stored = await listProfiles(page);
      const row = findProfile(stored, profileA);
      assert(row && row.revision === 1, `${profileA} reads revision ${row?.revision} before the race`);
      const moved = await rest(page, "PUT", `${PROFILE_API}/${profileA}`, {
        expected_revision: 1, privileges: [BOX, IMPLIER], is_default: false,
      });
      assert(moved.status === 200, `the background save answered ${moved.status} ${moved.code}`);
      assert(moved.profile.revision === 2, `the background save left revision ${moved.profile.revision}`);
      assert(
        moved.profile.privileges.join() === [BOX, IMPLIER, IMPLIED].sort().join(),
        `the server stored ${JSON.stringify(moved.profile.privileges)}: the implies edge did not close`,
      );
      await tick(page, "project.summarize_projects");
      const stillStale = await readForm(page);
      assert(stillStale.count === `2 / ${report.catalogueCount}`, `the stale form now counts ${stillStale.count}`);
      await save(page);
      const notice = await waitNotice(page, "error");
      assert(/Someone saved this profile first/i.test(notice), `the conflict notice reads ${JSON.stringify(notice)}`);
      await sleep(1500);
      const reloaded = await readForm(page);
      assert(reloaded.count === `3 / ${report.catalogueCount}`, `the dialog did not reload the stored set: ${reloaded.count}`);
      const summary = await readBoxState(page);
      assert(summary.checked === true, "the reload unticked the box the server still stores");
      await capture(page, "06-revision-conflict-through-save");
      return {
        backgroundRevision: moved.profile.revision, storedPrivileges: moved.profile.privileges,
        notice, countBeforeReload: stillStale.count, countAfterReload: reloaded.count,
      };
    });

    await scenario("07", "the built-in row is refused by the button and the default row by the server behind it", async () => {
      await pickProfile(page, DEFAULT);
      const row = await readForm(page);
      assert(row.deleteDisabled === false, `${DEFAULT} is custom by the server's own flag but its Delete is disabled`);
      await page.click(`[data-admin-security-delete="${DEFAULT}"]`);
      const notice = await waitNotice(page, "error");
      assert(/Clear the Default checkbox/i.test(notice), `the default-row refusal reads ${JSON.stringify(notice)}`);
      const still = await listProfiles(page);
      assert(findProfile(still, DEFAULT), "the refused delete still removed the default row");
      await pickProfile(page, BUILTIN);
      const builtin = await readForm(page);
      assert(builtin.deleteDisabled === true, "the built-in row's Delete button became clickable");
      const refused = await rest(page, "DELETE", `${PROFILE_API}/${BUILTIN}`);
      assert(refused.status === 409 && refused.code === "PROFILE_IS_BUILTIN", `a direct built-in delete answered ${refused.status} ${refused.code}`);
      await capture(page, "07-two-refusals-two-guards");
      return { defaultNotice: notice, builtinDeleteDisabled: builtin.deleteDisabled, directDelete: refused.code };
    });

    await scenario("08", "the dialog's own Delete takes both written rows out of the list and the store", async () => {
      for (const id of [profileA, profileB]) {
        assert(id, "a written profile is missing at the cleanup leg");
        await pickProfile(page, id);
        const state = await readForm(page);
        assert(state.deleteDisabled === false, `${id}'s Delete is disabled at the cleanup leg`);
        await page.click(`[data-admin-security-delete="${id}"]`);
        const notice = await waitNotice(page, "ok");
        assert(/Security profile deleted/i.test(notice), `the delete notice reads ${JSON.stringify(notice)}`);
        const view = await listProfiles(page);
        assert(findProfile(view, id) === null, `${id} is still stored after the dialog reported it deleted`);
      }
      const final = await listProfiles(page);
      const left = (final.profiles ?? []).filter((row) => [NAME_A, NAME_B].includes(row.name));
      assert(left.length === 0, `cleanup left ${JSON.stringify(left.map((row) => row.name))} behind`);
      const painted = await readForm(page);
      assert(
        painted.listed.filter((id) => !seededIds.includes(id)).length === 0,
        `the list still paints written rows: ${JSON.stringify(painted.listed)}`,
      );
      await capture(page, "08-rows-gone-both-ways");
      return { removed: [profileA, profileB], seededStillListed: (final.profiles ?? []).length };
    });

    report.writtenDuringRun = [profileA, profileB].filter(Boolean);
    report.noiseAttribution = {
      apiFailures: attributeWitnessNoise(report, "apiFailures", [
        { scenario: "05", urlPath: PROFILE_API, status: 400, reason: "the dependent box was saved without its prerequisite, which p. 69 refuses on the server after the dialog warned about it" },
        { scenario: "06", urlPath: `${PROFILE_API}/${profileA}`, status: 409, reason: "the raced form carried the revision the background save had moved past" },
        { scenario: "07", urlPath: `${PROFILE_API}/${DEFAULT}`, status: 409, reason: "the default profile is refused until Default is cleared (p. 76)" },
        { scenario: "07", urlPath: `${PROFILE_API}/${BUILTIN}`, status: 409, reason: "the shipped superuser row is not editable or deletable (p. 61)" },
      ]),
      exceptions: attributeWitnessNoise(report, "exceptions", []),
      consoleErrors: attributeWitnessNoise(report, "consoleErrors", []),
    };
    const unexplained = [report.apiFailures, report.exceptions, report.consoleErrors]
      .reduce((total, list) => total + (Array.isArray(list) ? list.length : 0), 0);
    assert(unexplained === 0, `unexplained noise: ${JSON.stringify({ apiFailures: report.apiFailures, exceptions: report.exceptions, consoleErrors: report.consoleErrors })}`);
  } finally {
    if (witness) await witness.stop();
    if (report) {
      stampWitnessReport(report, scenarios);
      report.finishedAt = new Date().toISOString();
      writeFileSync(join(outDir, "witness.json"), JSON.stringify(report, null, 2));
      log(`\nreport: ${join(outDir, "witness.json")}`);
    }
    chrome.stop();
  }

  const failed = scenarios.filter((entry) => entry.status !== "pass");
  log(`\n${scenarios.length - failed.length}/${SCENARIO_IDS.length} scenarios passed`);
  for (const entry of failed) log(`FAILED ${entry.id}: ${String(entry.error ?? entry.name).split("\n")[0]}`);
  if (failed.length || scenarios.length !== SCENARIO_IDS.length) process.exitCode = 1;
}

/** Just the box, for the reload check in scenario 06. */
function readBoxState(page) {
  return page.evaluate(`(() => {
    const input = document.querySelector('[data-admin-privilege="${BOX}"]');
    return { present: Boolean(input), checked: input ? input.checked === true : null, disabled: input ? input.disabled === true : null };
  })()`);
}

main().catch((error) => {
  process.stderr.write(`${error && error.stack ? error.stack : error}\n`);
  process.exitCode = 1;
});
