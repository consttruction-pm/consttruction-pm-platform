#!/usr/bin/env node
/**
 * The flyout open step is executed in CI, over planted pages, instead of being trusted from a rerun.
 *
 * `preview-e2e.mjs` used to click `[data-nav-flyout-toggle]` once — and only while the flyout was hidden —
 * then wait 20 s for `hidden === false`. When the render that follows project creation replaced the node the
 * click had landed on, nothing re-dispatched it, and the `web` leg died with `WAIT_TIMEOUT: schedule flyout
 * opens`. Two occurrences are recorded in the SC-34 entry of `docs/audit/fix-log-scenario.md`: on `b0178a431`,
 * where rerunning the identical commit went green, and on `9269ecbea` — both on an `apps` tree that same leg
 * had passed at eight other commits. Reading a recurring red out of job history rather than a label is what
 * found it, and rerunning is not a repair.
 *
 * So this file drives the shipped `openWorkspaceMenu` itself, against a fake document that runs the harness's
 * own in-page expressions (they are parsed and executed, not pattern-matched) and reproduces `Page.evaluate`'s
 * and `Page.waitFor`'s contracts, including the exact `WAIT_TIMEOUT: <label>` text and the `Error: ` prefix the
 * CDP exception description carries. Ten planted pages cover: already open, opens on the first, second or third
 * click, never opens, no flyout element, no toggle, the control never painted, and the surface never becoming
 * current.
 *
 * The controls are load-bearing in both directions. A page that swallows one click must pass with three
 * dispatches allowed and must still go red with one, because that difference *is* the fix; a page that needs no
 * click must show the driver dispatched none, so the retry cannot be click-spam; the shipped failure label must
 * survive byte-for-byte, because the lane's attribution records grep for it; and the source scanner is run over
 * the retired one-step text as well, which it must convict — a scan that finds nothing anywhere is vacuous.
 *
 * One method note, because it cost a silent verdict: this file does not patch `process.stdout.write` to read the
 * harness's diagnostic line. In this file's shape, on Node v26.10.0, a test that replaces the stream writer and
 * restores the reference it captured made `node --test` drop the *preceding* top-level test from the report — 13
 * tests declared, `1..12` planned, all green, and nothing says a verdict went missing; a copy using `mock.method`
 * fails at the file level instead. Four variants of this file each lost one verdict while staying green, and the
 * same file with the interception removed reported all thirteen (`docs/workspace/evidence/sc35-flyout-retry-2026-12-18/
 * node26-verdict-drop.txt` records the measured table). A three-test file that intercepts the writer *without*
 * importing the harness does not reproduce it, so the mechanism is not isolated here and no claim is made about
 * when it happens — only that it happened, and that an instrument which can eat a neighbour is worse than the red
 * it explains, in a harness file shared with other legs. The swallowed-click count is therefore asserted on the
 * returned `dispatches` record — the same value the log line interpolates — and the wording of the line is
 * asserted against the shipped source by the scanner below.
 */
import { readFileSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { test } from "node:test";
import assert from "node:assert/strict";
import { openWorkspaceMenu } from "./preview-e2e.mjs";

const here = dirname(fileURLToPath(import.meta.url));
// The checkout is CRLF under core.autocrlf, the blob is LF, and this file compares prose, not bytes.
const harnessSource = readFileSync(join(here, "preview-e2e.mjs"), "utf8").replace(/\r\n/g, "\n");

/** The click that used to be the whole step, kept so the scanner proves it can still see it. */
const RETIRED_ONE_SHOT = [
  "      await page.evaluate(`(() => {",
  '        const flyout = document.querySelector("[data-nav-flyout]");',
  '        if (flyout?.hidden) document.querySelector("[data-nav-flyout-toggle]")?.click();',
  "        return true;",
  "      })()`);",
].join("\n");

class FakeNode {
  constructor(name, props = {}) {
    this.name = name;
    this.hidden = props.hidden ?? false;
    this.clicks = 0;
    this.attrs = { ...(props.attrs ?? {}) };
    this.onClick = props.onClick ?? null;
  }

  getAttribute(name) {
    return this.attrs[name] ?? null;
  }

  setAttribute(name, value) {
    this.attrs[name] = value;
  }

  click() {
    this.clicks += 1;
    if (this.onClick) this.onClick(this);
  }
}

/**
 * A document holding exactly the selectors the driver asks for. An unmapped selector is an error rather than a
 * null, so a driver that starts reaching for a new control cannot pass here by being ignored.
 */
function fakeDocument({
  flyoutPresent = true, togglePresent = true, controlPresent = true,
  hidden = true, swallows = 0, becomesCurrent = true,
} = {}) {
  const flyout = flyoutPresent ? new FakeNode("flyout", { hidden }) : null;
  const toggle = togglePresent ? new FakeNode("toggle") : null;
  const control = controlPresent ? new FakeNode("control", { attrs: { "aria-current": null } }) : null;
  let swallowed = 0;
  if (toggle) {
    toggle.onClick = () => {
      if (!flyout) return;
      if (swallowed < swallows) {
        swallowed += 1;
        return;
      }
      flyout.hidden = false;
    };
  }
  if (control && becomesCurrent) {
    control.onClick = () => control.setAttribute("aria-current", "page");
  }
  const nodes = {
    "[data-nav-flyout]": flyout,
    "[data-nav-flyout-toggle]": toggle,
    '[data-nav-flyout] button[data-menu="schedule"]': control,
    '[data-nav-flyout] button[data-menu="control"]': control,
  };
  return {
    nodes,
    querySelector(selector) {
      if (!(selector in nodes)) throw new Error(`FAKE_HOST_MISSING_SELECTOR: ${selector}`);
      return nodes[selector] ?? null;
    },
  };
}

/** Poll counts are derived from the budget, so a short probe stays short and the suite runs in milliseconds. */
function fakePage(document, { polls = 1 } = {}) {
  const evaluate = async (expression) => {
    try {
      return new Function("document", `return (${expression})`)(document);
    } catch (error) {
      const text = error instanceof Error ? `Error: ${error.message}` : String(error);
      throw new Error(`PAGE_EVALUATION_FAILED: ${text}\n${expression}`);
    }
  };
  const waitFor = async (expression, label, timeoutMs = 20000) => {
    const rounds = Math.max(polls, Math.min(5, Math.round(timeoutMs / 1000)));
    for (let i = 0; i < rounds; i += 1) {
      if (await evaluate(expression)) return true;
      await new Promise((resolve) => setImmediate(resolve));
    }
    throw new Error(`WAIT_TIMEOUT: ${label}`);
  };
  return {
    evaluate,
    waitFor,
    waitForSelector: (selector, label, timeoutMs) =>
      waitFor(`Boolean(document.querySelector(${JSON.stringify(selector)}))`, label, timeoutMs),
    document,
  };
}

async function failureFrom(promise) {
  try {
    await promise;
    return null;
  } catch (error) {
    return error instanceof Error ? error.message : String(error);
  }
}

function toggleClicks(document) {
  const toggle = document.nodes["[data-nav-flyout-toggle]"];
  return toggle ? toggle.clicks : 0;
}

function controlNode(document, menu) {
  return document.nodes[`[data-nav-flyout] button[data-menu="${menu}"]`];
}

test("an already-open flyout needs no dispatched click, and records that", async () => {
  const document = fakeDocument({ hidden: false });
  const page = fakePage(document);
  const out = await openWorkspaceMenu(page, "schedule");
  assert.deepEqual(out.dispatches, [
    { attempt: 1, flyoutPresent: true, alreadyOpen: true, clicked: false },
  ]);
  assert.equal(out.openedAtAttempt, 1);
  assert.equal(toggleClicks(document), 0, "the retry must not spam a flyout that is already open");
  assert.equal(controlNode(document, "schedule").getAttribute("aria-current"), "page");
});

test("the first click opens it: one dispatch, one click", async () => {
  const document = fakeDocument({ swallows: 0 });
  const page = fakePage(document);
  const out = await openWorkspaceMenu(page, "schedule");
  assert.equal(out.dispatches.length, 1);
  assert.equal(out.dispatches[0].clicked, true);
  assert.equal(out.openedAtAttempt, 1);
  assert.equal(toggleClicks(document), 1);
});

test("a click swallowed by the post-create render is re-dispatched (the CI red this unit cures)", async () => {
  const document = fakeDocument({ swallows: 1 });
  const page = fakePage(document);
  const out = await openWorkspaceMenu(page, "schedule");
  assert.equal(out.dispatches.length, 2, JSON.stringify(out.dispatches));
  assert.deepEqual(out.dispatches.map((d) => d.clicked), [true, true]);
  assert.equal(out.openedAtAttempt, 2);
  assert.equal(toggleClicks(document), 2);
});

test("two swallowed clicks still land inside three dispatches", async () => {
  const document = fakeDocument({ swallows: 2 });
  const page = fakePage(document);
  const out = await openWorkspaceMenu(page, "control");
  assert.equal(out.dispatches.length, 3);
  assert.equal(out.openedAtAttempt, 3);
  assert.equal(controlNode(document, "control").getAttribute("aria-current"), "page");
});

test("MUTANT: with the old single dispatch the same page goes red, so the retry is the cure", async () => {
  const document = fakeDocument({ swallows: 1 });
  const page = fakePage(document);
  const message = await failureFrom(openWorkspaceMenu(page, "schedule", { maxDispatches: 1 }));
  assert.equal(message, "WAIT_TIMEOUT: schedule flyout opens");
});

test("a flyout that never opens goes red on the shipped label, after three real dispatches", async () => {
  const document = fakeDocument({ swallows: 99 });
  const page = fakePage(document);
  const message = await failureFrom(openWorkspaceMenu(page, "schedule"));
  assert.equal(message, "WAIT_TIMEOUT: schedule flyout opens");
  assert.equal(toggleClicks(document), 3, "the driver must exhaust its dispatch budget before it fails");
});

test("no flyout element at all: the step goes red rather than waiting forever", async () => {
  const document = fakeDocument({ flyoutPresent: false });
  const page = fakePage(document);
  const message = await failureFrom(openWorkspaceMenu(page, "schedule"));
  assert.equal(message, "WAIT_TIMEOUT: schedule flyout opens");
});

test("no toggle control: nothing is clicked, and the step still goes red", async () => {
  const document = fakeDocument({ togglePresent: false });
  const page = fakePage(document);
  const message = await failureFrom(openWorkspaceMenu(page, "control"));
  assert.equal(message, "WAIT_TIMEOUT: control flyout opens");
});

test("flyout opens but the menu control is never painted: a named miss, not a TypeError on null", async () => {
  const document = fakeDocument({ swallows: 0, controlPresent: false });
  const page = fakePage(document);
  const message = await failureFrom(openWorkspaceMenu(page, "schedule"));
  assert.match(message, /PAGE_EVALUATION_FAILED: Error: FLYOUT_CONTROL_MISSING: schedule/);
});

test("control clicked but the surface never becomes current: the shipped surface label fires", async () => {
  const document = fakeDocument({ swallows: 0, becomesCurrent: false });
  const page = fakePage(document);
  const message = await failureFrom(openWorkspaceMenu(page, "control"));
  assert.equal(message, "WAIT_TIMEOUT: control surface on the empty project");
  assert.equal(controlNode(document, "control").clicks, 1);
});

test("the fake host covers every selector the driver asks the document for", async () => {
  const document = fakeDocument({ swallows: 0 });
  const page = fakePage(document);
  const message = await failureFrom(
    page.evaluate(`(() => document.querySelector("[data-nav-flyout] button[data-menu='ghost']") !== null)()`),
  );
  assert.match(message, /FAKE_HOST_MISSING_SELECTOR/);
});

// --- static half: the scenario must route through the shipped driver, not a private copy --------------------

function scanHarness(source) {
  return {
    oneShotClickLeft: /if \(flyout\?\.hidden\) document\.querySelector\("\[data-nav-flyout-toggle\]"\)\?\.click\(\);/.test(source),
    exportsDriver: /^ {2}openWorkspaceMenu,$/m.test(source),
    definesDriver: /^async function openWorkspaceMenu\(page, menu, \{ maxDispatches = 3, probeBudgetMs = 2000 \} = \{\}\) \{$/m.test(source),
    schedulesViaDriver: /flyoutTelemetry\.schedule = await openWorkspaceMenu\(page, "schedule"\);/.test(source),
    controlsViaDriver: /flyoutTelemetry\.control = await openWorkspaceMenu\(page, "control"\);/.test(source),
    telemetryRecorded: (source.match(/flyoutDispatches: flyoutTelemetry\.(schedule|control)\.dispatches,/g) ?? []).length,
    keepsSurfaceAssertion: /`document\.querySelector\('\$\{controlSelector\}'\)\?\.getAttribute\("aria-current"\) === "page"`/.test(source),
    keepsAuthoritativeWait: /if \(openedAtAttempt === null\) \{\r?\n(?:.*\r?\n){2}?\s*log\(/.test(source)
      && /await page\.waitFor\(flyoutVisible, `\$\{menu\} flyout opens`\);/.test(source),
    namesSwallowedClicks: /log\(`  flyout \$\{menu\} stayed hidden across \$\{dispatches\.length\} dispatched toggle clicks: \$\{JSON\.stringify\(dispatches\)\}`\);/.test(source),
  };
}

test("the shipped harness carries the retry, the export, and the telemetry in both records", () => {
  assert.deepEqual(scanHarness(harnessSource), {
    oneShotClickLeft: false,
    exportsDriver: true,
    definesDriver: true,
    schedulesViaDriver: true,
    controlsViaDriver: true,
    telemetryRecorded: 2,
    keepsSurfaceAssertion: true,
    keepsAuthoritativeWait: true,
    namesSwallowedClicks: true,
  });
});

test("NEGATIVE CONTROL: the same scanner convicts the retired step it replaced", () => {
  const planted = harnessSource
    .replace(
      /^ {2}const controlSelector = `\[data-nav-flyout\] button\[data-menu="\$\{menu\}"\]`;/m,
      RETIRED_ONE_SHOT,
    )
    .replace(/^ {2}openWorkspaceMenu,\n/m, "");
  assert.notEqual(planted, harnessSource, "the plant must actually land in the copy");
  const found = scanHarness(planted);
  assert.equal(found.oneShotClickLeft, true, "a scanner that cannot see the old click is vacuous");
  assert.equal(found.exportsDriver, false, "the planted copy must lose the signature it replaced");
});

test("NEGATIVE CONTROL: patience and a single dispatch are both read as regressions", () => {
  // The retry is a precondition, not a relaxed expectation: if the giving-up wait were handed a longer budget,
  // a flyout the product never renders could go green by waiting. The scanner must see that edit.
  const patient = harnessSource.replace(
    /^ {4}await page\.waitFor\(flyoutVisible, `\$\{menu\} flyout opens`\);$/m,
    "    await page.waitFor(flyoutVisible, `${menu} flyout opens`, 60000);",
  );
  assert.notEqual(patient, harnessSource, "the patience plant must land in the copy");
  assert.equal(
    scanHarness(patient).keepsAuthoritativeWait,
    false,
    "a final wait with a borrowed budget is not the shipped step",
  );

  const oneDispatch = harnessSource.replace(
    "{ maxDispatches = 3, probeBudgetMs = 2000 }",
    "{ maxDispatches = 1, probeBudgetMs = 2000 }",
  );
  assert.notEqual(oneDispatch, harnessSource, "the single-dispatch plant must land in the copy");
  assert.equal(
    scanHarness(oneDispatch).definesDriver,
    false,
    "a driver that dispatches once restores the behaviour this unit exists to cure",
  );
});
