/**
 * Witness for the launcher defect found while building the CB-20 portfolio witness (2026-12-10).
 *
 * The launcher the shell falls back to (apps/web/src/main.ts renderBootstrapState, cards built at
 * main.ts:9369-9403 on the merged head) offers every project the session can read. The 2026-12-10 claim
 * above this line used to say that clicking a CUBI-REF-* card gets a 200 from POST /api/projects/<id>/open
 * and then renders nothing, leaving every card disabled. That measurement is superseded, in the code and in
 * the artifacts:
 *
 *   - main.ts:9395-9399 now re-enables every card in a finally, with the comment "An open that is refused,
 *     times out, or is superseded must leave the register clickable ... which is how one unreadable project
 *     became a dead end". The card cannot be left disabled by this path.
 *   - round 50468476314 mounted CUBI-REF-001 in 1000ms and round 50470201704 in 1500ms, both with
 *     POST /api/projects/CUBI-REF-001/open -> 200, tabs:["CUBI-REF-001"], gridRows:180, cardsDisabled:0.
 *   - round 50472234996 mounted it in 1000ms on the same path and is the first round whose re-entry is
 *     readable: transport {retries:0, last:null}, and auth.perRound carrying the navigation, the url,
 *     whether personas were on screen and the logout status for every sign-out round.
 *
 * What that round did show is a different thing, and it is the one this file still witnesses: a sign-out
 * returns to the remembered project rather than to the register, because the choice is browser-local per
 * user (apps/web/src/workspace-preferences.ts:150-163) and the logout revokes only the session
 * (src/construction_pm/preview/server.py:678-693). Help's way back is File > Close All
 * (apps/web/src/workspace-command-help.ts:239), so the register scenario clicks that shipped control and
 * judges the register on the screen where the register lives.
 *
 * Round 50476568398 (head dc50a9139) is the first round to judge that screen, and it answers 9 of 10: the one
 * red is CUBI-REF-001-register-answers-again with {clicked:true, matches:3, visible:true,
 * url:"/app?view=live", offered:0, ids:[]}, while preview-rps-01 on the identical path came back with 5 cards
 * in 33ms. The difference is what was still in flight, and it is a product defect, not a driver race:
 * CUBI-REF-001 is the heavy reference build (gridRows 180), so the reads its open queued answer after the
 * command does, each one still finds its project in `currentWorkspaceState`, and each repaints the workspace
 * over the register the handler had just painted. Two things follow. `closeAllProjects` below now names the
 * screen it is looking at and judges the frame that survives a settle window instead of the first frame with a
 * card in it, because a register that appears for one frame and is then replaced is exactly the failure this
 * file exists to catch. And apps/web/src/main.ts gains the guarded repaint (apps/web/src/main.ts:2584-2592),
 * which lets a background read repaint only while a workspace is mounted - renderApp builds its shell under
 * `.cp-app-shell` (:2686) and renderBootstrapState empties the container before any bootstrap screen (:9064),
 * so the absence of that root is the test for "the user is not looking at the workspace". The fifteen
 * guarded sites are background reads answering: :7988 is the first (a P6 layout-revision refetch), :8972 the last,
 * and :8481 is the one this unit's table certifies. The twenty-four renders a user gesture asked for are not
 * touched; the twenty-fifth is the guard's own call (:2591), which is how those fifteen reach the painter.
 *
 * These addresses are re-measured, not inherited, and so is the difference. Read off main's tip 3000ff958 on
 * 2026-12-24: 26 commits have moved apps/web/src/main.ts by +912/-30 lines since CB-51 landed as a4c6138fe, and the
 * census itself was counted commit by commit - four of them added the six new direct sites, #2583 (+2 tab-group
 * tilers), #2708 (+1 register Delete), #2710 (+1 Lock All Toolbars) and #2747 (+2 View > Toolbars flyout), which is
 * the whole distance between nineteen direct sites certified then and twenty-five now. The guarded half held at
 * fifteen only because #2613's Help-menu read added one and #2660's caption rewrite took one back.
 * `launcher-reference-project-row-cites.mjs` refuses a row whose window no longer holds its claim, so the next move
 * shows up as a red gate rather than prose that reads well and points somewhere else.
 *
 * This script is evidence, not a gate: it records what each card does and never asserts that the
 * product is wrong, because the fix belongs to its own unit. It exists so the claim can be re-read
 * instead of re-argued. Since CB-51 the witness workflow does run it, and it still exits 0 whatever it finds:
 * what the gate reads is the stamped verdict in the artifact, not the exit code. The product claim above the
 * fold is a 2026-12-10 measurement, and the scenarios below deliberately do not re-assert it.
 *
 * Reads and the card click go through a bounded transport retry (see `read`): run 50454933538 died on
 * "Inspected target navigated or closed" before it could observe anything, which is the shape
 * launcher-open-recovery-v26.mjs already tolerates. `report.transport` records how often it fired.
 *
 * Round 50456301902 adds two harness-side facts the first round could not see: the run then died on
 * `Runtime.evaluate: timeout after 30000ms`, and its empty `openCalls` was this file never calling
 * `page.initialize()`. Neither network observation means anything before this commit, so neither is quoted.
 *
 * Round 50468476314 is the first round whose capture is real: `POST /api/projects/CUBI-REF-001/open -> 200`
 * with the project mounting a second later, and a register scenario that failed honestly instead of passing
 * vacuously. Its two remaining reds are this file's own sign-out race, which the `auth` field now exposes -
 * whether the launcher comes back after a reference project is opened is still an open question, not a claim.
 *
 * Round 50470201704 (head 5c39df284) repeats it and names the cause: CUBI-REF-001 mounted again in 1500ms with
 * `POST /api/projects/CUBI-REF-001/open -> 200`, then this file's own re-entry died inside `page.navigate` at
 * 30000ms (`auth: {rounds: 2, lastUrl: null}`) because a live session answers /preview/login with a redirect
 * that the readiness predicate can never accept. The sign-out is now awaited where the server can act on it,
 * and the navigation is tolerated, so the redirect becomes a recorded answer instead of an exception.
 *
 * Usage:
 *   CUBI_PREVIEW_URL=http://host:port node e2e/launcher-reference-project.mjs   # attach to a running preview
 *   node e2e/launcher-reference-project.mjs CUBI-REF-002 preview-rps-01          # boot a managed preview
 *
 * With no CUBI_PREVIEW_URL the witness boot in e2e/witness-boot.mjs starts its own preview on a free port,
 * which is what CI does; the stamped verdict it writes lands in e2e/artifacts/launcher-reference-project/.
 */
import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, artifactsDir, gitHead, launchChrome, waitForHttp } from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

// CB-50's witness boot: the harness never names a port. Where the environment supplies a preview it attaches
// to that one and stops nothing; in CI, where nothing is listening, the shared helper starts a managed preview
// on a free port with its own temp database and hands back its address.
let baseUrl = process.env.CUBI_PREVIEW_URL || "";
let witness = null;
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const targets = process.argv.slice(2).length ? process.argv.slice(2) : ["CUBI-REF-001", "preview-rps-01"];
const mountBudgetMs = Number(process.env.CUBI_MOUNT_BUDGET_MS || 15000);
// The gate judges apps/web/e2e/artifacts/launcher-reference-project as a directory, so the evidence lives in
// one named after this harness, as it does for every harness CB-50 converted.
const outDir = join(artifactsDir, "launcher-reference-project");
mkdirSync(outDir, { recursive: true });

// CDP rejections that mean the document is moving rather than that CUBI failed. Same set as
// launcher-open-recovery-v26.mjs:43, which is the harness that proved this shape in CI.
// A CDP round trip the page never answers is the same shape seen from the other side:
// preview-e2e.mjs:2106 rejects `${method}: timeout after ${timeoutMs}ms` while a navigation, or a
// 30-second startup call, holds the document. Round 50456301902 died on exactly that message.
const TRANSIENT = /navigated or closed|Cannot find context|not attached|target closed|Execution context was destroyed|timeout after \d+ms/i;
const transport = { retries: 0, last: null };
// How many sign-out rounds the run needed, and where the login page answered when it did not cooperate.
const auth = { rounds: 0, lastUrl: null, lastLogout: null, perRound: [] };

// The budget has to be larger than the round trip it retries: every CDP send gets 30s, so a 30s budget
// reaches its deadline on the first timeout and rethrows without ever making a second attempt.
/**
 * An evaluate that survives a navigation committing underneath it.
 preview-e2e tolerates the rejection
 * inside its own waitFor; a harness that polls the page once a second has to tolerate it too, or the run
 * dies on transport instead of on an expectation. The retry is bounded, so a page that never settles still
 * fails the scenario it is inside - which is what round 50454933538 of this unit could not do, because the
 * throw landed outside every scenario and left `attempts` empty.
 */
async function read(page, expression, options = {}, budgetMs = 90000) {
  const deadline = Date.now() + budgetMs;
  for (;;) {
    try {
      return await page.evaluate(expression, options);
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      if (!TRANSIENT.test(message) || Date.now() >= deadline) throw error;
      transport.retries += 1;
      transport.last = message;
      await sleep(500);
    }
  }
}

/** The same window for the click: the card is clickable, it is the document that is moving. */
async function clickLive(page, selector, budgetMs = 90000) {
  const deadline = Date.now() + budgetMs;
  for (;;) {
    try {
      return await page.click(selector);
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      if (!TRANSIENT.test(message) || Date.now() >= deadline) throw error;
      transport.retries += 1;
      transport.last = message;
      await sleep(500);
    }
  }
}

/**
 * Sign out and wait for the answer. src/construction_pm/preview/server.py:678-693 revokes the session and
 * clears the cookie on POST /preview/logout, so the request has to have finished before anything reads the
 * next page - round 50468476314 and round 50470201704 both show what the fire-and-forget form costs: the
 * POST is still in flight when the navigation starts, the session survives, and /preview/login answers with
 * a redirect into the mounted app. Awaiting is safe here because the caller only calls this on a settled
 * document, with nothing navigating; round 50456301902 hung on the same await issued mid-navigation. The
 * sibling harnesses use this shape (launcher-open-recovery-v26.mjs:142-144), and its status is recorded.
 */
async function signOut(page) {
  const answered = await read(
    page,
    'fetch("/preview/logout", { method: "POST", redirect: "manual" }).then((response) => response.status).catch(() => "failed")',
    { awaitPromise: true },
    45000,
  ).catch(() => "unreadable");
  // src/construction_pm/preview/server.py:678-693 answers a logout that worked with 303, and redirect:"manual"
  // surfaces that as an opaque-redirect filtered response whose status reads 0. Name it, or the next reader
  // mistakes the server's correct answer for a failed request: round 50472234996's auth.lastLogout is 0
  // because the logout was revoked, which is the fact the reopen scenario below depends on.
  const status = answered === 0 ? "opaque-redirect (303)" : answered;
  auth.lastLogout = status;
  return status;
}

/**
 * Navigate, but never let one wedged document end the pass. preview-e2e.mjs:2232 waits for
 * `document.readyState === "complete" && location.href.startsWith(<expected>)`, and a login page that
 * answers a live session by redirecting into the app can never satisfy that predicate: round 50470201704
 * died inside navigate at 30000ms, before the code that records where it landed was reached. The redirect is
 * the finding, so the wrapper waits for a complete document instead and reports the outcome as a string.
 */
async function navigateSettled(page, url, label, budgetMs = 30000) {
  try {
    await page.navigate(url, null, label);
    return "navigated";
  } catch (error) {
    const message = String(error && error.message ? error.message : error);
    // Wall-clock bound, not a tick counter: one probe of a wedged document costs the full 30000ms CDP round
    // trip, so a loop that assumed 1000ms per pass would silently run for ten minutes and eat the job.
    const deadline = Date.now() + budgetMs;
    do {
      const ready = await read(page, 'document.readyState', {}, 8000).catch(() => null);
      if (ready === "complete") return `redirected (navigate said: ${message})`;
      await sleep(1000);
    } while (Date.now() < deadline);
    return `never settled (navigate said: ${message})`;
  }
}

/**
 * Get to a sign-out that can be shown, not assumed. Each round asks the login page where it is: persona cards
 * end the loop, anything else means the session survived and gets an awaited logout on the settled document
 * before the next round asks again. Three rounds, then the caller throws - and the artifact says which round it
 * stopped on, what the navigation answered, and what status the logout returned, because "boot-reached-launcher:
 * false" alone cannot tell my driver's race apart from a product that will not show the launcher again.
 */
async function ensureSignedOut(page) {
  for (let round = 1; round <= 3; round += 1) {
    const nav = await navigateSettled(
      page,
      `${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`,
      `login (sign-out round ${round})`,
    );
    auth.rounds += 1;
    const url = await read(page, 'location.pathname + location.search').catch(() => null);
    const personas = await waitPersona(page);
    auth.lastUrl = url;
    // Each round is what it says it is: the answer the navigation gave, where the page ended up, whether
    // cards were on screen, and the status the logout returned when it was needed. Without this the next
    // round has to guess again, which is what two rounds of this file's own reds cost.
    const entry = { round, nav, url, personas, logout: null };
    auth.perRound.push(entry);
    if (personas) return true;
    entry.logout = await signOut(page);
  }
  return false;
}

/** The persona screen, if it arrives. Bounded, so the caller decides what its absence means. */
async function waitPersona(page, budgetMs = 10000) {
  for (let waited = 0; waited <= budgetMs; waited += 500) {
    if (await read(page, 'Boolean(document.querySelector(".persona"))')) return true;
    await sleep(500);
  }
  return false;
}

/** What the page shows right now: launcher cards, a mounted shell, or neither. */
async function surface(page) {
  return read(page, `(() => {
    const cards = [...document.querySelectorAll(".cp-project-option[data-project-id]")];
    return {
      cards: cards.map((card) => ({
        id: card.getAttribute("data-project-id"),
        shared: card.classList.contains("is-shared"),
        disabled: card.hasAttribute("disabled"),
      })),
      shellTrigger: document.querySelectorAll('[data-desktop-menu="workspace"]').length,
      tabs: [...document.querySelectorAll("[data-project-tab]")].map((tab) => tab.getAttribute("data-project-tab")),
      gridRows: document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]").length,
      startupPanel: [...document.querySelectorAll("[data-workspace-startup]")]
        .map((panel) => panel.getAttribute("data-workspace-startup")).join(",") || null,
      errorPanel: /The workspace could not open/.test(document.body?.innerText || ""),
      url: location.pathname + location.search,
    };
  })()`);
}

/**
 * Take the persona the login page offers, through the form the product renders.
 */
async function chooseAdministrator(page) {
  return read(page, `(() => {
    const button = [...document.querySelectorAll("form button")].find((item) => (item.textContent || "").trim().startsWith("Project administrator"));
    if (!button) return false;
    button.click();
    return true;
  })()`);
}

/**
 * Sign out and let the next boot answer for itself.
 *
 * This is an observation, not a return to the register. The app remembers the last project it opened per user
 * in the browser (apps/web/src/workspace-preferences.ts:150-163, key at :12), writes that on a confirmed open
 * (apps/web/src/main.ts:1310-1320, which also rewrites the url) and hands it to the next boot
 * (apps/web/src/main.ts:9635 `preferredProjectIdForUser`). A logout revokes the server session and none of that
 * (src/construction_pm/preview/server.py:678-693), so the boot that follows comes back to the project, not to
 * the launcher - the shape rounds 50468476314 and 50470201704 read as a poisoned boot.
 */
async function reopenAfterSignOut(page, budgetMs = 90000) {
  const logout = await signOut(page);
  const nav = await navigateSettled(
    page,
    `${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`,
    "login (after sign-out)",
  );
  auth.rounds += 1;
  const personas = await waitPersona(page);
  if (!personas) {
    return { logout, nav, personas: false, url: await read(page, 'location.pathname + location.search').catch(() => null), cards: null, tabs: [], gridRows: null };
  }
  if (!(await chooseAdministrator(page))) throw new Error("the login page offered no Project administrator persona");
  // Wall-clock bounded for the same reason navigateSettled is: one wedged read costs a full CDP round trip,
  // and a tick-counted loop here could quietly spend the job's budget waiting for a screen that never paints.
  // The budget is enterLauncher's own 90s: a cold boot of /app?view=live answers its first API call 30s later
  // on this host, and a shorter one would read that product slowness as this scenario failing.
  const deadline = Date.now() + budgetMs;
  let seen = null;
  do {
    // The persona click submits a form, so a read can land on the navigation. Keep the last frame that
    // answered instead of letting one transient abort the pass: round 50456301902 lost its tail that way.
    seen = await surface(page).catch(() => seen);
    if (seen && (seen.cards.length || seen.tabs.length || seen.shellTrigger)) break;
    await sleep(500);
  } while (Date.now() < deadline);
  if (!seen) return { logout, nav, personas: true, url: null, cards: null, tabs: [], gridRows: null, unreadable: true };
  return { logout, nav, personas: true, url: seen.url, cards: seen.cards.length, tabs: seen.tabs, gridRows: seen.gridRows };
}

/**
 * Return to the project register the way the product says to: Help v26 File > Close All.
 *
 * One command, "project.close-all", is rendered three times - File menu (apps/web/src/workspace-desktop-shell.ts:1414),
 * Standard toolbar (:2177) and the Ctrl+W chord (:2470) - and every rendering carries
 * data-desktop-command="project.close-all" from the menu row (:2319), the fly-out row the chord runs (:2340) and the
 * toolbar button (:2376), which the shell dispatches at :3544. Its handler
 * (apps/web/src/main.ts:3748) is the only path that clears the remembered project (:3765) and drops the project
 * from the url (:3768), and the product's own help text states the promise being measured:
 * "Close All clears the browser-local project tabs and returns to the project register"
 * (apps/web/src/workspace-command-help.ts:239).
 */
/**
 * What the page shows, named. `surface` counts cards, and "no cards" cannot tell a register that lists nothing
 * apart from a workspace painted back over it - the distinction round 50476568398 turned on. The tags are the
 * product's: renderApp mounts the workspace under `.cp-app-shell` (apps/web/src/main.ts:2686), and
 * renderBootstrapState clears the container (apps/web/src/main.ts:9064) before appending a `main` for each of
 * its own screens - cp-shell-loading while busy, cp-project-selection for the register, cp-shell-error for a
 * refusal. workspace-view.ts:5385 renders a `section.cp-project-selection` inside a mounted project, which is
 * why every selector here is tag-qualified.
 */
async function registerFrame(page) {
  return read(page, `(() => {
    const selection = document.querySelector("main.cp-project-selection");
    const heading = selection ? selection.querySelector("h1") : null;
    return {
      cards: [...document.querySelectorAll(".cp-project-option[data-project-id]")].map((card) => ({
        id: card.getAttribute("data-project-id"),
        disabled: card.hasAttribute("disabled"),
      })),
      screen: selection ? "register"
        : document.querySelector("main.cp-shell-loading") ? "busy"
        : document.querySelector("main.cp-shell-error") ? "error"
        : document.querySelector(".cp-app-shell") ? "workspace" : "none",
      heading: heading ? (heading.textContent || "").trim().slice(0, 48) : null,
      tabs: [...document.querySelectorAll("[data-project-tab]")].map((tab) => tab.getAttribute("data-project-tab")),
      gridRows: document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]").length,
      url: location.pathname + location.search,
    };
  })()`);
}

async function closeAllProjects(page, budgetMs = 90000, settleMs = 4000) {
  const click = await read(page, `(() => {
    const buttons = [...document.querySelectorAll('[data-desktop-command="project.close-all"]')];
    const button = buttons.find((item) => !item.disabled && item.offsetParent !== null) ?? buttons[0];
    if (!button) return { clicked: false, matches: 0 };
    button.click();
    return { clicked: true, matches: buttons.length, visible: button.offsetParent !== null };
  })()`).catch(() => null);
  const empty = {
    clicked: false, matches: click ? click.matches : 0, visible: false, appearedMs: null, judgedMs: null,
    screen: "unreadable", heading: null, cards: [], tabs: [], gridRows: null, url: null, frames: [], framesTotal: 0,
  };
  if (!click || !click.clicked) return empty;
  const started = Date.now();
  const frames = [];
  let seen = null;
  let appearedMs = null;
  // Two budgets, because Help states two claims: the register has to come back, and it has to stay. Polling
  // until the first card and returning there is what let round 50476568398's red look like an empty register;
  // the settle window is what turns "appeared, then painted over" into the failure it is. Both waits are
  // wall-clock bounded for the reason navigateSettled gives: one wedged read costs a full CDP round trip.
  for (;;) {
    const frame = await registerFrame(page).catch(() => null);
    if (frame) {
      seen = frame;
      const ms = Date.now() - started;
      frames.push({ ms, screen: frame.screen, cards: frame.cards.length, tabs: frame.tabs.length, gridRows: frame.gridRows, url: frame.url });
      if (appearedMs === null && frame.cards.length) appearedMs = ms;
    }
    const elapsed = Date.now() - started;
    if (appearedMs === null ? elapsed >= budgetMs : elapsed >= appearedMs + settleMs) break;
    await sleep(500);
  }
  // The artifact is judged by a gate that reads it whole, so the timeline is bounded rather than exhaustive:
  // the head and tail of a 90s wait say what the middle would, and the count is recorded next to it.
  const timeline = frames.length <= 24
    ? frames
    : [...frames.slice(0, 12), { omitted: frames.length - 24 }, ...frames.slice(-12)];
  return {
    clicked: true,
    matches: click.matches,
    visible: click.visible,
    appearedMs,
    judgedMs: frames.length ? frames[frames.length - 1].ms : null,
    screen: seen ? seen.screen : "unreadable",
    heading: seen ? seen.heading : null,
    cards: seen ? seen.cards : [],
    tabs: seen ? seen.tabs : [],
    gridRows: seen ? seen.gridRows : null,
    url: seen ? seen.url : null,
    frames: timeline,
    framesTotal: frames.length,
  };
}

/** Sign in and land on the launcher. Reused per target so each attempt starts from a clean boot. */
async function enterLauncher(page) {
  // Sign out before every target - and prove it. The step-3 form fired the logout and navigated without
  // waiting, which is how round 50468476314 reached its second target still inside the first one's app.
  if (!(await ensureSignedOut(page))) {
    throw new Error(`the login page never showed persona cards after ${auth.rounds} sign-out rounds (last answer: ${auth.lastUrl})`);
  }
  if (!(await chooseAdministrator(page))) throw new Error("the login page offered no Project administrator persona");
  // A cold boot of /app?view=live answers its first API call 30s later on this host (measured
  // 2026-12-10, twice), and that is the app's own WORKSPACE_STARTUP_SLOW path, not a hung server.
  for (let waited = 0; waited <= 90000; waited += 1000) {
    const seen = await surface(page);
    if (seen.cards.length) return { ...seen, bootedInMs: waited, stalled: false, bootCalls: openCalls.slice() };
    await sleep(1000);
  }
  // Not throwing here is the point: a boot that never reaches the launcher is the second half of
  // this defect, and the requests it made on its own are the evidence of it.
  const stalled = await surface(page);
  return { ...stalled, bootedInMs: null, stalled: true, bootCalls: openCalls.slice() };
}

witness = await ensurePreview(baseUrl);
baseUrl = witness.baseUrl;
await waitForHttp(`${baseUrl}/preview/health`, 200, "health", 20000);
// Declared before the launch so the teardown is total: a failure between launchChrome and the loop still has
// to release both the browser and the witness runtime, and a `const` in its temporal dead zone would throw
// inside the finally before the report is written.
let chrome = null;
let page = null;
chrome = await launchChrome();
page = new Page(chrome.cdp);
// The line this file was missing. Network.enable lives in initialize(), so without it every listener below
// is registered on a domain that was never turned on: run 50456301902's `openCalls: []` and
// `bootCalls: []` were this harness's silence, not a product observation. initialize() also installs the
// shared EXCEPTIONS, CONSOLE_ERRORS and API_FAILURES sinks, which were equally dead here.
await page.initialize();
// Two lists because a single guessed filter was the second half of the mistake: openCalls keeps the route
// the defect is about, apiCalls keeps every /api/ answer the window produced, so the artifact can name the
// route that really responded instead of asserting the one this file expected.
const openCalls = [];
const apiCalls = [];
// Close All confirms when a project still holds unsaved edits (apps/web/src/main.ts:3753-3759). Nothing here
// edits a project, so an entry in report.confirmPrompts means that assumption went wrong - and an unhandled
// modal would otherwise hang the reads that follow it, which is how round 50456301902 lost its tail.
const confirmPrompts = [];
const requestMethod = new Map();
page.cdp.on("Network.requestWillBeSent", (params) => {
  requestMethod.set(params.requestId, params.request?.method ?? "?");
});
page.cdp.on("Network.responseReceived", (params) => {
  const url = params.response?.url ?? "";
  if (!url.includes("/api/")) return;
  const entry = { method: requestMethod.get(params.requestId) ?? "?", status: params.response.status, url: url.replace(baseUrl, "") };
  apiCalls.push(entry);
  if (entry.url.includes("/open")) openCalls.push(entry);
});
page.cdp.on("Network.loadingFailed", (params) => {
  apiCalls.push({ method: requestMethod.get(params.requestId) ?? "?", status: "FAILED", url: `id ${params.requestId}` });
});
page.cdp.on("Page.javascriptDialogOpening", (params) => {
  confirmPrompts.push({ at: new Date().toISOString(), type: params.type, message: String(params.message ?? "").slice(0, 240) });
  page.cdp.send("Page.handleJavaScriptDialog", { accept: true }).catch(() => undefined);
});

const scenarios = [];
/** A scenario is what this harness can honestly judge: its own path through the launcher, not the product's. */
function scenario(id, name, ok, details) {
  const at = new Date().toISOString();
  scenarios.push(ok
    ? { id, name, status: "pass", at, details }
    : { id, name, status: "fail", at, details, error: `not observed: ${JSON.stringify(details)}` });
}

const report = { contract: "cubi-launcher-open-attempt.v1", baseUrl, transport, auth, confirmPrompts, gitHead: gitHead(), testedCodeSha, capturedAt: new Date().toISOString(), mountBudgetMs, attempts: [] };

/**
 * One target's pass: reach the launcher, judge the card, click it, watch the mount, sign out to record what
 * that answers, then close the projects the way the product does and read the register again. Anything that
 * throws inside it is recorded against this target and rethrown, so the caller keeps the other target's
 * measurement instead of losing the whole run.
 */
async function attemptTarget(page, target) {
  const attempt = { target };
  try {
    openCalls.length = 0;
    const before = await enterLauncher(page);
    const card = before.cards.find((item) => item.id === target);
    Object.assign(attempt, { onLauncher: Boolean(card), cardShared: card?.shared ?? null, cardDisabledOnArrival: card?.disabled ?? null, bootedInMs: before.bootedInMs, bootCalls: before.bootCalls });
    // Reaching the launcher is the first thing this file can be believed about; a boot that never lands there
    // is recorded as a failed observation, not as a silent skip.
    scenario(`${target}-boot-reached-launcher`, `${target}: the boot after entering the launcher reaches the project cards`,
      !before.stalled, { url: before.url, cardsOffered: before.cards.length });
    if (before.stalled) {
      attempt.result = "the boot after this selection never reached the launcher";
      attempt.surface = { url: before.url, tabs: before.tabs, gridRows: before.gridRows, shellTrigger: before.shellTrigger, startupPanel: before.startupPanel, errorPanel: before.errorPanel };
      report.attempts.push(attempt);
      console.log(`${target}: ${attempt.result} (its own requests on boot: ${attempt.bootCalls.map((call) => `${call.status} ${call.url}`).join(", ") || "none"})`);
      return;
    }
    if (!card) {
      attempt.result = "not-offered";
      attempt.cards = before.cards.map((item) => item.id);
      report.attempts.push(attempt);
      scenario(`${target}-card-offered`, `${target}: the launcher offers this project card`, false,
        { offered: attempt.cards });
      console.log(`${target}: the launcher offered ${attempt.cards.join(", ")}`);
      return;
    }
    scenario(`${target}-card-offered`, `${target}: the launcher offers this project card`, true,
      { shared: card.shared, disabledOnArrival: card.disabled });
    // The click's own window: everything the boot fired is already in attempt.bootCalls, so what is left
    // after this reset is what the click did.
    openCalls.length = 0;
    apiCalls.length = 0;
    await clickLive(page, `.cp-project-option[data-project-id="${target}"]`);
    let mountedMs = null;
    for (let waited = 0; waited <= mountBudgetMs; waited += 500) {
      const seen = await surface(page);
      if (seen.tabs.includes(target) || seen.gridRows > 0 || seen.shellTrigger > 0) {
        mountedMs = waited;
        attempt.mounted = { tabs: seen.tabs, gridRows: seen.gridRows, shellTrigger: seen.shellTrigger };
        break;
      }
      await sleep(500);
    }
    const after = await surface(page);
    attempt.mountedInMs = mountedMs;
    attempt.after = { url: after.url, tabs: after.tabs, gridRows: after.gridRows, shellTrigger: after.shellTrigger, cardsDisabled: after.cards.filter((item) => item.disabled).length, cardsOffered: after.cards.length, startupPanel: after.startupPanel, errorPanel: after.errorPanel };
    attempt.openCalls = openCalls.slice();
    attempt.apiCalls = apiCalls.slice(-20);
    attempt.result = mountedMs === null ? "click answered but nothing mounted" : "mounted";
    // Two observations, both about this harness's own contract: the click has to reach the server at all,
    // and the register has to answer again afterwards. Mounting is NOT asserted here - it is written into
    // attempt.result and read out of the artifact, because that is the claim this file exists to re-measure
    // rather than to police.
    scenario(`${target}-click-reached-the-server`, `${target}: clicking the card produced an HTTP answer`,
      attempt.openCalls.length > 0, { calls: attempt.openCalls, api: attempt.apiCalls });
    // The re-entry has to leave the app and come back, because that is where the register lives: on a
    // mounted screen no card is on display, so a disabled count of zero there counts no cards rather than
    // no disabled cards. Round 50456301902 passed this scenario for that reason alone, which is the kind of
    // green this file refuses to keep.
    //
    // Rounds 4 and 5 then left by signing out, which does not leave: the browser still remembers the project,
    // so the next boot answered /app?view=live&project=<target> with no cards and the scenario measured that
    // instead of the register. Both halves are now separate observations - what a sign-out does, and what the
    // product's own Close All does - and neither one is allowed to pass by finding no cards.
    const reopened = await reopenAfterSignOut(page);
    attempt.afterSignout = reopened;
    scenario(`${target}-signout-reopens-remembered-project`, `${target}: a sign-out alone answers the next boot with the project the browser remembers, not the register`,
      reopened.personas && Boolean(reopened.url) && reopened.url.includes(`project=${target}`) && reopened.cards === 0, reopened);
    // apiCalls was reset before the card click (above), so whatever is appended between here and the settle
    // window is a read the closed project answered after Close All - the mechanism round 50476568398 died on.
    const readsBeforeClose = apiCalls.length;
    const closed = await closeAllProjects(page);
    const again = closed.cards.find((item) => item.id === target);
    attempt.reentry = {
      clicked: closed.clicked, matches: closed.matches, visible: closed.visible,
      appearedMs: closed.appearedMs, judgedMs: closed.judgedMs, screen: closed.screen, heading: closed.heading,
      url: closed.url, offered: closed.cards.length, present: Boolean(again),
      disabled: again?.disabled ?? null, ids: closed.cards.map((item) => item.id),
      tabs: closed.tabs, gridRows: closed.gridRows, framesTotal: closed.framesTotal, frames: closed.frames,
      readsAfterClose: apiCalls.length - readsBeforeClose,
      lateReads: apiCalls.slice(readsBeforeClose).slice(-6).map((call) => `${call.method} ${call.status} ${call.url}`),
    };
    // Three claims, none of them droppable. closed.clicked alone passes on a control that exists while the
    // register never comes back. closed.cards.length alone passes on one frame of register before a late read
    // repaints the workspace. And the card has to be the enabled one the user came for.
    scenario(`${target}-register-answers-again`, `${target}: Help's Close All returns to the register, and the register is what is still on screen after a settle window, offering this card enabled`,
      closed.clicked && closed.screen === "register" && closed.cards.length > 0 && Boolean(again) && again.disabled === false, attempt.reentry);
    report.attempts.push(attempt);
    console.log(`${target}: ${attempt.result}${mountedMs === null ? ` (register still: ${JSON.stringify(attempt.after)})` : ` in ${mountedMs}ms`}`);
  } catch (error) {
    // A half-finished pass still says what the page looked like when it got there.
    attempt.aborted = String(error && error.message ? error.message : error);
    report.attempts.push(attempt);
    throw error;
  }
}


try {
  for (const target of targets) {
    // One target's transport death is a fact about that target, not a licence to lose the other one's
    // measurement: the pass is a call, so its failure is recorded against it and the loop moves on.
    try {
      await attemptTarget(page, target);
    } catch (error) {
      const message = String(error && error.message ? error.message : error);
      scenario(`${target}-attempt-witnessed`, `${target}: this harness finished its own pass over the card`,
        false, { error: message });
      console.log(`${target}: attempt aborted: ${message}`);
    }
  }

} catch (error) {
  // The verdict is computed from the scenario list and nothing else, so a run that threw has to say so there;
  // a report that only carries an error field would serialise as passed over a half-finished measurement.
  scenarios.push({ id: "launcher-reference-project-aborted", name: "the run reaches its teardown without throwing",
    status: "fail", at: new Date().toISOString(),
    error: String(error && error.message ? error.message : error) });
  throw error;
} finally {
  if (witness) await witness.stop();
  if (chrome) await chrome.stop().catch(() => {});
  // Clause 4: the gate attributes this artifact only to a code state the artifact itself names, and both heads
  // are already in `report` (gitHead, testedCodeSha).
  stampWitnessReport(report, scenarios);
  writeFileSync(join(outDir, "launcher-reference-project.json"), JSON.stringify(report, null, 2));
  console.log(`\nArtifacts: ${outDir}`);
}

