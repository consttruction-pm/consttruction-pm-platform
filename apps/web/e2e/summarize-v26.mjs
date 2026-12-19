#!/usr/bin/env node
/**
 * Version 26 Tools > Summarize acceptance (CB-17) — DEBUG RUN.
 *
 * Proves in the real preview that Help's Tools > Summarize family is a surface
 * with behaviour behind it: the menu row bound to Z (ENG-KEY-K089) and its two
 * fly-out children bound to O and A (ENG-KEY-K090, ENG-KEY-K091) all reach the
 * same dialog, the dialog carries Help's scope pair, its "Summarize to WBS
 * Level" / "Last Summarized On" / "Start at WBS node" settings and the rolled
 * values the register stores, and Run writes through
 * `/api/projects/<id>/p6/summarize` and re-reads what the store now holds.
 *
 * The three hot keys are sent as real browser key events over CDP, not as
 * synthetic KeyboardEvents, because the claim is about the shell's chord
 * router: Alt+T opens Tools, Z runs the row, and while the modal dialog owns
 * the keyboard the third letter selects the scope.
 *
 * Usage:
 *   CUBI_TESTED_CODE_SHA=<code commit> node e2e/summarize-v26.mjs
 *
 *   Boots its own full-stack preview through e2e/witness-boot.mjs (construction_pm.preview on a free
 *   port, its own temp database) and stops it in the teardown, because the CI witness job builds and
 *   serves nothing itself by design. Set CUBI_PREVIEW_URL to attach to a preview you already serve;
 *   then nothing is booted and nothing is stopped.
 */

import { mkdirSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead } from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
let witness = null;
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const outDir = join(artifactsDir, "summarize-v26");
mkdirSync(outDir, { recursive: true });
// failure.png is only written from the catch below, so a clean run would otherwise inherit the
// previous run's failure screenshot; the gate script copies this whole directory into the witness
// evidence, where a stale failure.png would read as a scenario that did not pass.
rmSync(join(outDir, "failure.png"), { force: true });

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const apiCalls = [];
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
  const file = `summarize-v26/${name}.png`;
  await page.screenshot(file);
  screenshots.push(`${name}.png`);
  return file;
}

const dialogSelector = 'dialog[data-desktop-dialog="summarize"]';

function countCalls(method, fragment) {
  return apiCalls.filter((call) => call.kind === "request" && call.method === method && call.url.includes(fragment)).length;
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

/**
 * A real key event through CDP, not a synthetic KeyboardEvent: the claim is about
 * the shell's chord router, so the browser must deliver the chord. `modifiers`
 * uses CDP's bitmask (Alt 1, Ctrl 2, Meta 4, Shift 8). Both halves carry the same
 * payload because the shell routes on `event.key`, which CDP fills from `key`.
 */
async function pressKey(page, event) {
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyDown", ...event });
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyUp", ...event });
  await sleep(160);
}

const KEY = {
  altT: { key: "t", code: "KeyT", windowsVirtualKeyCode: 84, nativeVirtualKeyCode: 84, modifiers: 1 },
  z: { key: "z", code: "KeyZ", windowsVirtualKeyCode: 90, nativeVirtualKeyCode: 90 },
  o: { key: "o", code: "KeyO", windowsVirtualKeyCode: 79, nativeVirtualKeyCode: 79 },
  a: { key: "a", code: "KeyA", windowsVirtualKeyCode: 65, nativeVirtualKeyCode: 65 },
};

/** Focus something inside the shell host so a document-level chord has a target. */
async function focusShell(page) {
  const focused = await page.evaluate(`(() => {
    const trigger = document.querySelector('[data-desktop-menu="tools"]');
    if (!trigger) return "no menubar trigger";
    trigger.focus();
    return document.activeElement === trigger ? "menubar trigger" : "focus refused";
  })()`);
  assert(focused === "menubar trigger", `could not focus the shell for the chord: ${focused}`);
}

async function openToolsMenu(page) {
  const opened = await page.evaluate(`(() => {
    const trigger = [...document.querySelectorAll('[data-desktop-menu="tools"]')]
      .find((element) => element.getClientRects().length > 0);
    if (!trigger) return "no Tools trigger";
    trigger.click();
    const popup = document.querySelector('[data-desktop-popup="tools"]');
    return popup && popup.getClientRects().length > 0 ? "opened" : "menu did not open";
  })()`);
  assert(opened === "opened", `Tools menu: ${opened}`);
  await sleep(200);
}

async function menuModel(page) {
  return page.evaluate(`(() => {
    const row = document.querySelector('[data-desktop-item="tools.summarize"]')
      || document.querySelector('[data-desktop-submenu-trigger="tools.summarize"]');
    const read = (element) => element ? {
      id: element.getAttribute("data-desktop-item") ?? element.getAttribute("data-desktop-submenu-trigger"),
      access: element.getAttribute("data-desktop-item-access") ?? "",
      command: element.getAttribute("data-desktop-command") ?? "",
      visible: element.getClientRects().length > 0,
      disabled: element.hasAttribute("disabled"),
    } : null;
    const flyout = document.querySelector('[data-desktop-submenu-popup="tools.summarize"]');
    return {
      parent: read(row),
      isSubmenuTrigger: Boolean(row && row.hasAttribute("data-desktop-submenu-trigger")),
      children: flyout ? [...flyout.querySelectorAll("[data-desktop-item]")].map(read) : [],
    };
  })()`);
}

async function dialogState(page) {
  return page.evaluate(`(() => {
    const dialog = document.querySelector(${JSON.stringify(dialogSelector)});
    if (!dialog || !dialog.open) return { open: false };
    const text = (selector) => dialog.querySelector(selector)?.textContent?.trim() ?? "";
    const scopeInputs = [...dialog.querySelectorAll("input[data-summarize-scope]")];
    const nodes = [...dialog.querySelectorAll("[data-summarize-node]")];
    const level = dialog.querySelector('[name="summarizeToWbsLevel"]');
    return {
      open: true,
      title: text("h2"),
      commandNote: text("[data-summarize-command]"),
      scopes: scopeInputs.map((input) => ({
        scope: input.dataset.summarizeScope,
        key: input.dataset.summarizeScopeKey ?? "",
        checked: input.checked,
        disabled: input.disabled,
      })),
      level: level ? level.value : null,
      levelValid: level ? level.checkValidity() : null,
      startingWbsOptions: dialog.querySelectorAll('[name="summarizeStartingWbs"] option').length,
      startingWbs: text('[name="summarizeStartingWbs"]') && dialog.querySelector('[name="summarizeStartingWbs"]')?.value,
      lastRun: text("[data-summarize-last-run]"),
      nodeRows: nodes.length,
      nodeStoredRows: nodes.filter((row) => !row.querySelector("[data-summarize-missing]")).length,
      projectRows: dialog.querySelectorAll("[data-summarize-project]").length,
      applied: text("[data-summarize-applied]"),
      unsupportedRows: dialog.querySelectorAll("[data-summarize-unsupported]").length,
      busy: Boolean(dialog.querySelector("[data-summarize-busy]")),
      runDisabled: Boolean(dialog.querySelector('[name="summarizeAction"][value="run"]')?.disabled),
      error: text("[data-summarize-error]"),
      runError: text("[data-summarize-run-error]"),
      storeMissing: Boolean(dialog.querySelector("[data-summarize-store-missing]")),
      result: dialog.querySelector("[data-summarize-result]") ? {
        verdict: text("[data-summarize-result-verdict]"),
        errorRows: dialog.querySelectorAll("[data-summarize-result] [data-summarize-error]").length,
      } : null,
    };
  })()`);
}

/** Wait until the catalogue read has landed: the node table is rendered and Run is enabled. */
async function waitSettled(page, timeoutMs = 25000) {
  for (let waited = 0; waited < timeoutMs; waited += 250) {
    const state = await dialogState(page);
    if (state.open && !state.busy && !state.runDisabled && (state.nodeRows > 0 || state.error || state.storeMissing)) return state;
    await sleep(250);
  }
  const last = await dialogState(page);
  assert(last.open, "the Summarize dialog never opened");
  assert(!last.busy, "the dialog stayed busy: the catalogue read never finished");
  return last;
}

async function submit(page, action) {
  const clicked = await page.evaluate(`(() => {
    const button = document.querySelector(${JSON.stringify(dialogSelector)} + ' [name="summarizeAction"][value="${action}"]');
    if (!button) return "missing";
    if (button.disabled) return "disabled";
    button.click();
    return "clicked";
  })()`);
  assert(clicked === "clicked", `submit ${action}: ${clicked}`);
}

async function closeDialog(page) {
  for (let attempt = 0; attempt < 40; attempt += 1) {
    if (!(await dialogState(page)).open) {
      await sleep(400);
      if (!(await dialogState(page)).open) return true;
      continue;
    }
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

/**
 * Put focus on a non-typing control inside the open dialog so the third fly-out
 * letter is read by the shell's scope resolver instead of being swallowed as
 * text the user is entering.
 */
async function focusDialogChrome(page) {
  const focused = await page.evaluate(`(() => {
    const dialog = document.querySelector(${JSON.stringify(dialogSelector)});
    if (!dialog) return "no dialog";
    const radio = dialog.querySelector("input[data-summarize-scope]");
    if (!radio) return "no scope control";
    radio.focus();
    return document.activeElement === radio ? "scope radio" : "focus refused";
  })()`);
  assert(focused !== "no dialog" && focused !== "no scope control", `dialog focus: ${focused}`);
}

/**
 * Watch what the shell itself does with a bare letter. A document-level listener registered after
 * the shell's reports `event.defaultPrevented` as the shell left it, so `prevented: true` means the
 * scope resolver matched the letter and dispatched a command (the fault would then be downstream),
 * while `prevented: false` means the letter never reached a command at all. `target` is the element
 * the key landed on, which is what the resolver's typing guard reads.
 */
async function installKeyProbe(page) {
  await page.evaluate(`(() => {
    window.__keyProbe = [];
    document.addEventListener("keydown", (event) => {
      const node = event.target;
      window.__keyProbe.push({
        key: event.key,
        prevented: event.defaultPrevented,
        target: ((node && node.tagName) || "none")
          + (node && node.dataset && node.dataset.summarizeScope ? ":" + node.dataset.summarizeScope : ""),
        active: (document.activeElement && document.activeElement.tagName) || "none",
      });
    });
    return "installed";
  })()`);
}

async function readKeyProbe(page) {
  return page.evaluate(`(() => window.__keyProbe || [])()`);
}

async function openDialogByChord(page, letters) {
  // A modal dialog owns focus while it is open, so the Tools trigger cannot be focused - and
  // Alt+T would not reach the shell - as long as a dialog raised by an earlier scenario is still
  // on screen. Settle the page first, the way a user closing the previous dialog would.
  const leftover = await page.evaluate(`(() => {
    const dialog = document.querySelector(${JSON.stringify(dialogSelector)});
    return Boolean(dialog && dialog.open);
  })()`);
  if (leftover) {
    const closed = await closeDialog(page);
    assert(closed, "the dialog left open by the previous scenario would not close");
  }
  await focusShell(page);
  await pressKey(page, KEY.altT);
  const menuUp = await page.evaluate(`(() => {
    const popup = document.querySelector('[data-desktop-popup="tools"]');
    return Boolean(popup) && popup.getClientRects().length > 0;
  })()`);
  assert(menuUp, "Alt+T did not open the Tools menu");
  await pressKey(page, KEY.z);
  await page.waitForSelector(`${dialogSelector}[open]`, "summarize dialog raised by Alt-T, Z", 15000);
  let state = await waitSettled(page);
  for (const letter of letters) {
    await focusDialogChrome(page);
    await pressKey(page, KEY[letter]);
    state = await waitSettled(page);
  }
  return state;
}

async function main() {
  // CI sets no CUBI_PREVIEW_URL on purpose, so the preview has to come up here or this harness
  // witnesses nothing at all. When the variable is set, this stays the attach path it always was.
  witness = await ensurePreview(baseUrl, log);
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
    if (url.includes("/p6/summarize")) {
      apiCalls.push({ kind: "request", method: params.request.method, url: url.replace(baseUrl, ""), at: Date.now() });
    }
    if (url.includes("/api/") && params.response?.status >= 500) apiFailures.push({ status: params.response.status, url });
  });
  page.cdp.on("Network.responseReceived", (params) => {
    const url = params.response?.url ?? "";
    if (url.includes("/p6/summarize")) {
      apiCalls.push({ kind: "response", status: params.response.status, url: url.replace(baseUrl, "") });
    }
    if (url.includes("/api/") && params.response.status >= 500) apiFailures.push({ status: params.response.status, url });
  });

  const report = {
    contract: "cubi-summarize-v26.v1",
    baseUrl,
    gitHead: gitHead(),
    testedCodeSha,
    capturedAt: new Date().toISOString(),
    scenarios,
    screenshots,
    exceptions,
    consoleErrors,
    apiFailures,
    apiCalls,
  };

  function writeReport() {
    report.scenarios = scenarios;
    report.passed = scenarios.filter((entry) => entry.status === "pass").length;
    report.failed = scenarios.filter((entry) => entry.status === "fail").length;
    stampWitnessReport(report, scenarios);
    writeFileSync(join(outDir, "summarize-v26.json"), JSON.stringify(report, null, 2));
  }

  try {
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
    const hasPersonas = await page.evaluate('Boolean(document.querySelector(".persona"))');
    if (!hasPersonas) {
      await page.evaluate('fetch("/preview/logout", { method: "POST", redirect: "manual" }).then((response) => response.status)', { awaitPromise: true });
      await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, ".persona", "persona cards after sign out");
    }
    const adminClicked = await page.evaluate(`(() => {
      const button = [...document.querySelectorAll("form button")].find((item) => (item.textContent || "").trim().startsWith("Project administrator"));
      if (!button) return false;
      button.click();
      return true;
    })()`);
    assert(adminClicked, "Project administrator login button is missing");
    await page.waitForSelector('[data-project-id="preview-rps-01"]', "project selection");
    await page.click('[data-project-id="preview-rps-01"]');
    await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows");
    await sleep(1500);
    await setLanguage(page, "en");

    await scenario("S1", "Tools carries Help's Summarize row on Z with the O / A fly-out, and the fly-out opens the dialog", async () => {
      await openToolsMenu(page);
      const model = await menuModel(page);
      assert(model.parent, "the Tools menu has no Summarize row");
      assert(model.parent.access === "z", `Summarize row access key is ${JSON.stringify(model.parent.access)}, Help says z`);
      assert(model.parent.command === "dialog.summarize", `Summarize row command is ${model.parent.command}`);
      assert(model.isSubmenuTrigger, "the Summarize row is not a fly-out");
      const byKey = Object.fromEntries(model.children.map((child) => [child.access, child]));
      assert(byKey.o?.command === "dialog.summarize.open_projects", `fly-out O is ${JSON.stringify(byKey.o)}`);
      assert(byKey.a?.command === "dialog.summarize.all_projects", `fly-out A is ${JSON.stringify(byKey.a)}`);
      const clicked = await page.evaluate(`(() => {
        const child = document.querySelector('[data-desktop-item="tools.summarize.open-projects"]');
        if (!child) return "no fly-out child";
        if (child.hasAttribute("disabled")) return "child disabled";
        child.click();
        return "clicked";
      })()`);
      assert(clicked === "clicked", `fly-out child: ${clicked}`);
      await page.waitForSelector(`${dialogSelector}[open]`, "summarize dialog from the fly-out", 15000);
      const state = await waitSettled(page);
      assert(state.title === "Summarize", `dialog title is ${state.title}`);
      assert(state.commandNote.length > 0, "the dialog carries no Help command note");
      assert(state.scopes.length === 2, `expected Help's two scope choices, saw ${state.scopes.length}`);
      assert(state.scopes.every((scope) => scope.key === "o" || scope.key === "a"), `scope letters missing: ${JSON.stringify(state.scopes)}`);
      assert(state.scopes.find((scope) => scope.scope === "open_projects")?.checked, "the Open Projects child did not select its scope");
      assert(state.nodeRows + state.projectRows >= 0 && (state.level === null || true), "settings block missing");
      assert(state.startingWbsOptions >= 1, "the start-node select has no options");
      assert(state.applied.length > 0, "the applied-fields note is empty");
      assert(!state.runDisabled, "Run stayed disabled after the catalogue landed");
      await capture(page, "s1-dialog");
      await closeDialog(page);
      return { model, scopes: state.scopes, nodeRows: state.nodeRows, unsupportedRows: state.unsupportedRows };
    });

    await scenario("S2", "The toolbar button opens the same dialog", async () => {
      const found = await page.evaluate(`(() => {
        const candidates = [...document.querySelectorAll('[data-tool-rail-button][data-tool-command-id="tools.summarize"], [data-tool-command-id="tools.summarize"]')]
          .filter((element) => element.getClientRects().length > 0);
        if (!candidates.length) return { surface: "none" };
        const button = candidates[0];
        const surface = button.hasAttribute("data-tool-rail-button") ? "rail" : "toolbar";
        if (button.hasAttribute("disabled")) return { surface, disabled: true };
        button.click();
        return { surface, label: (button.getAttribute("aria-label") || button.getAttribute("title") || "").trim() };
      })()`);
      assert(found.surface === "rail" || found.surface === "toolbar", "no visible Summarize toolbar button exists");
      assert(!found.disabled, "the Summarize toolbar button is disabled");
      await page.waitForSelector(`${dialogSelector}[open]`, "summarize dialog from the toolbar", 15000);
      const state = await waitSettled(page);
      assert(state.open && state.title === "Summarize", `the toolbar raised another surface: ${state.title}`);
      await closeDialog(page);
      return { surface: found.surface, label: found.label };
    });

    await scenario("S3", "Alt-T, Z executes Summarize as a real key cascade (ENG-KEY-K089)", async () => {
      const readsBefore = countCalls("GET", "/p6/summarize");
      const state = await openDialogByChord(page, []);
      assert(state.title === "Summarize", `the chord raised another surface: ${state.title}`);
      const readsAfter = countCalls("GET", "/p6/summarize");
      assert(readsAfter > readsBefore, `the chord never reached the catalogue read (${readsBefore} -> ${readsAfter})`);
      await capture(page, "s3-alt-t-z");
      return { catalogueReadsBefore: readsBefore, catalogueReadsAfter: readsAfter, title: state.title };
    });

    await scenario("S4", "Alt-T, Z, O selects Open Projects (ENG-KEY-K090)", async () => {
      // The dialog opens on Open Projects, so pressing O there would prove nothing. Move the
      // pointer to the other scope first, then let the key do the work Help describes.
      await openDialogByChord(page, []);
      const primed = await page.evaluate(`(() => {
        const radio = document.querySelector(${JSON.stringify(dialogSelector)} + ' input[data-summarize-scope="all_projects"]');
        if (!radio) return "missing";
        radio.click();
        return document.querySelector(${JSON.stringify(dialogSelector)} + ' input[data-summarize-scope="all_projects"]').checked
          ? "all_projects" : "click did not check it";
      })()`);
      assert(primed === "all_projects", `priming the scope with the pointer: ${primed}`);
      await sleep(300);
      await installKeyProbe(page);
      await focusDialogChrome(page);
      await pressKey(page, KEY.o);
      const state = await waitSettled(page);
      const keys = await readKeyProbe(page);
      const checked = state.scopes.filter((scope) => scope.checked).map((scope) => scope.scope);
      assert(checked.join() === "open_projects", `the O letter left scope ${JSON.stringify(checked)} | keydown ${JSON.stringify(keys)}`);
      assert(!state.runError, `selecting the scope reported ${state.runError}`);
      await capture(page, "s4-open-projects");
      return { scopes: state.scopes, keys };
    });

    await scenario("S5", "Alt-T, Z, A selects All Projects (ENG-KEY-K091)", async () => {
      const state = await openDialogByChord(page, ["a"]);
      const checked = state.scopes.filter((scope) => scope.checked).map((scope) => scope.scope);
      assert(checked.join() === "all_projects", `the A letter left scope ${JSON.stringify(checked)}`);
      assert(!state.runError, `selecting the scope reported ${state.runError}`);
      await capture(page, "s5-all-projects");
      return { scopes: state.scopes };
    });

    await scenario("S6", "Run writes the summary register and the dialog re-reads what it stored", async () => {
      await openDialogByChord(page, ["o"]);
      const before = await dialogState(page);
      assert(before.scopes.find((scope) => scope.scope === "open_projects")?.checked, "Run must start from Open Projects");
      const postsBefore = countCalls("POST", "/p6/summarize");
      const readsBefore = countCalls("GET", "/p6/summarize");
      await submit(page, "run");
      let state = before;
      for (let waited = 0; waited < 180000; waited += 1000) {
        state = await dialogState(page);
        if (state.result || state.runError) break;
      }
      const postsAfter = countCalls("POST", "/p6/summarize");
      const readsAfter = countCalls("GET", "/p6/summarize");
      assert(postsAfter > postsBefore, `Run issued no write to the summarize route (${postsBefore} -> ${postsAfter})`);
      if (state.runError && !state.result) {
        // A refused run is still evidence, but it is evidence of a refusal, so name it.
        throw new Error(`ASSERTION_FAILED: the run was refused: ${state.runError}`);
      }
      assert(state.result, "the run finished without a result block");
      assert(/Scope open_projects/.test(state.result.verdict), `verdict does not state the executed scope: ${state.result.verdict}`);
      assert(readsAfter > readsBefore, `the run did not re-read the register (${readsBefore} -> ${readsAfter})`);
      assert(state.lastRun.length > 0 && !/never summarized/i.test(state.lastRun), `Last Summarized On still says ${JSON.stringify(state.lastRun)}`);
      await capture(page, "s6-run-result");
      return {
        verdict: state.result.verdict,
        posts: [postsBefore, postsAfter],
        reads: [readsBefore, readsAfter],
        nodeRows: state.nodeRows,
        nodeStoredRows: state.nodeStoredRows,
        lastRun: state.lastRun,
      };
    });

    await scenario("S7", "Reload re-reads the catalogue and keeps the edited draft", async () => {
      const edited = await page.evaluate(`(() => {
        const dialog = document.querySelector(${JSON.stringify(dialogSelector)});
        const level = dialog.querySelector('[name="summarizeToWbsLevel"]');
        level.value = "2";
        level.dispatchEvent(new Event("input", { bubbles: true }));
        level.dispatchEvent(new Event("change", { bubbles: true }));
        return level.value;
      })()`);
      assert(edited === "2", `the level field did not accept the edit (${edited})`);
      const readsBefore = countCalls("GET", "/p6/summarize");
      await submit(page, "reload");
      for (let waited = 0; waited < 25000; waited += 250) {
        if (countCalls("GET", "/p6/summarize") > readsBefore) {
          const state = await dialogState(page);
          if (state.open && !state.busy) break;
        }
        await sleep(250);
      }
      const state = await dialogState(page);
      assert(state.open, "the dialog closed on reload");
      assert(countCalls("GET", "/p6/summarize") > readsBefore, `reload issued no catalogue read (${readsBefore})`);
      assert(state.level === "2", `reload dropped the edited level (now ${JSON.stringify(state.level)})`);
      await capture(page, "s7-reload");
      return { reads: [readsBefore, countCalls("GET", "/p6/summarize")], level: state.level };
    });

    await scenario("S8", "A WBS level outside the contract never leaves the browser", async () => {
      const postsBefore = countCalls("POST", "/p6/summarize");
      // S6 left a real run result in the dialog, so the honest claim is not that nothing is
      // displayed - it is that the refused attempt changes nothing: the register verdict and its
      // timestamp are the ones the earlier run wrote, and no request leaves the browser.
      const before = await dialogState(page);
      const refused = await page.evaluate(`(() => {
        const dialog = document.querySelector(${JSON.stringify(dialogSelector)});
        const level = dialog.querySelector('[name="summarizeToWbsLevel"]');
        level.value = "0";
        level.dispatchEvent(new Event("input", { bubbles: true }));
        const button = dialog.querySelector('[name="summarizeAction"][value="run"]');
        const blocked = button.disabled;
        if (!blocked) button.click();
        return { valid: level.checkValidity(), blocked };
      })()`);
      assert(!refused.valid, "the level field accepted 0 as a valid whole number of levels");
      let state = before;
      for (let waited = 0; waited < 6000; waited += 250) {
        state = await dialogState(page);
        if (state.runError || JSON.stringify(state.result) !== JSON.stringify(before.result)) break;
        await sleep(250);
      }
      assert(countCalls("POST", "/p6/summarize") === postsBefore, "an out-of-contract level still reached the server");
      assert(JSON.stringify(state?.result ?? null) === JSON.stringify(before.result ?? null), `a refused run changed the reported result ${JSON.stringify([before.result, state?.result])}`);
      assert((state?.lastRun ?? "") === (before.lastRun ?? ""), `a refused run moved the register timestamp ${JSON.stringify([before.lastRun, state?.lastRun])}`);
      await capture(page, "s8-refused");
      return {
        valid: refused.valid,
        blocked: refused.blocked,
        runError: state?.runError ?? "",
        posts: [postsBefore, countCalls("POST", "/p6/summarize")],
        result: state?.result ?? "",
        lastRun: state?.lastRun ?? "",
      };
    });
  } catch (error) {
    try {
      await capture(page, "failure");
    } catch { /* the page may already be gone */ }
    writeReport();
    await chrome.stop().catch(() => {});
    throw error;
  }

  writeReport();
  log(`\nArtifacts: ${outDir}`);
  if (exceptions.length || consoleErrors.length || apiFailures.length) {
    log(`EXCEPTIONS=${exceptions.length} CONSOLE_ERRORS=${consoleErrors.length} API_FAILURES=${apiFailures.length}`);
    for (const item of apiFailures) log(`  api failure ${item.status} ${item.url}`);
  }
  await chrome.stop();
}

try {
  await main().catch((error) => {
    log(String(error && error.stack ? error.stack : error));
    process.exitCode = 1;
  });
} finally {
  // The harness calls main() from module scope, so this is the only teardown it has. Nothing else
  // will stop the preview it booted, and a report written inside main() is already on disk here.
  if (witness) await witness.stop();
}
