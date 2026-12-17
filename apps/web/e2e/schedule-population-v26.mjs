#!/usr/bin/env node
/**
 * Browser E2E for SCH-006's population line (§12 of Line 3's plan).
 *
 * The matrix row SCH-006 is `WIRED_WRITE` because every count it proves was read from a
 * served answer and from a renderer call, but never off a painted page. This probe closes
 * exactly that cell: it drives the real preview as the administrator persona, presses
 * **Calculate and show results** (`[data-run-schedule]`) on the 2,100-activity
 * `preview-rps-01` project, and reads `#cp-schedule-run .cp-schedule-population` out of the
 * DOM — its text, its `data-schedule-population` state, and its `data-population-digest`.
 *
 * Nothing is mocked, and no expectation is relaxed to accommodate the browser:
 *  - the digest is compared against the answer of *this* run, captured by wrapping the
 *    page's own `fetch` before the click. A calculation run publishes a new snapshot under a
 *    fresh id, so the digest is per-run by design (`_digest` hashes `identity`); it can never
 *    be compared against a file from an earlier run, which is why the wrapper exists.
 *  - the painted sentence is compared against `sch-006-client-line-2100.txt`, the rendered
 *    line Line 3 measured from the same contract in the same revision, normalised through
 *    this browser's own HTML parser so the comparison is markup-to-markup.
 *  - the numbers are additionally compared against the served half (`served-2100-*.json`),
 *    which runs the same three calls without a browser, so a divergence says whether the
 *    server or the page moved.
 *
 * Usage:
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4199 \
 *   SCH006_SERVED_DIR=%LOCALAPPDATA%\cubi-gates\sch006-build \
 *     node e2e/schedule-population-v26.mjs
 */

import { copyFileSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { freemem, totalmem } from "node:os";
import { fileURLToPath } from "node:url";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead } from "./preview-e2e.mjs";

const here = dirname(fileURLToPath(import.meta.url));
const repoRoot = join(here, "..", "..", "..");
const baseUrl = process.env.CUBI_PREVIEW_URL?.replace(/\/$/, "") || null;
const servedDir = process.env.SCH006_SERVED_DIR || "";
const locales = (process.env.SCH006_LOCALES || "en,fa").split(",").map((x) => x.trim()).filter(Boolean);

const PROJECT = "preview-rps-01";
const CONTRACT = "cubi-schedule-completeness.v1";
const EXPECTED_POPULATION = { stored: 2100, snapshot: 2100, calculated: 2100, returned: 2100, cpmNetworkExcluded: 105 };
const EXPECTED_SOURCE = "activity_master_count";
// The three equalities §12's line asserts, spelled in the order the server builds them
// (schedule_completeness.py:276-282: stored_equals_snapshot, snapshot_equals_output, output_equals_facts).
const EXPECTED_EQUALITY = { stored_equals_snapshot: true, snapshot_equals_output: true, output_equals_facts: true };
// Order-insensitive deep equality, needed because the two sides of the comparison are serialised
// differently for a reason that has nothing to do with the numbers. The served half is Line 3's summary
// file, written with json.dumps(sort_keys=True), so its keys are alphabetical; the browser half is parsed
// straight off the wire, so its keys keep the order schedule_completeness.py:267-282 builds them in
// (stored, snapshot, output, returned_facts, requested, cpm_network, cpm_network_excluded). Comparing the
// two with JSON.stringify would fail on a population whose values agree, inside the window, and would
// blame the page. Sorting keys says the same thing about the data and nothing about the serialiser.
const sortKeys = (value) => {
  if (Array.isArray(value)) return value.map(sortKeys);
  if (value && typeof value === "object") {
    return Object.fromEntries(Object.keys(value).sort().map((key) => [key, sortKeys(value[key])]));
  }
  return value;
};
const canonical = (value) => JSON.stringify(sortKeys(value ?? null));
const sameObject = (a, b) => canonical(a) === canonical(b);
// §12 names the control by its label, in both locales: "press the button whose label is **Calculate and
// show results** … in Persian «محاسبه و نمایش نتیجه»". apps/web/src/schedule-cycle.ts:1443 renders
// <button type="button" data-run-schedule>${safe(labels.calculate)}</button>, so the trimmed text of the
// node is exactly the label — the probe asserts that instead of trusting the attribute alone.
const EXPECTED_RUN_LABEL = { en: "Calculate and show results", fa: "محاسبه و نمایش نتیجه" };
const CLIENT_LINE_FILE = join(
  repoRoot, "docs", "workspace", "evidence", "line3-sch006-completeness-2026-12-10", "sch-006-client-line-2100.txt",
);
const outDir = join(artifactsDir, "schedule-population");
const evidenceDir = join(repoRoot, "docs", "workspace", "evidence", "line2-sch006-population-browser-2026-12-12");
mkdirSync(outDir, { recursive: true });

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
// When this run inherits a session it signs out through the product's own route first; that round trip can
// answer 401 on a session read the app makes between the two documents. It is the probe's intent, not the
// page's fault, so `deliberateSignOff` is the only window in which those two routes are tagged expected — a
// rejection the app itself hits outside that window stays untagged and still fails the run.
let deliberateSignOff = 0;
const scenarios = [];
const screenshots = [];

function log(message) {
  process.stdout.write(`${message}\n`);
}

function assert(condition, message) {
  if (!condition) throw new Error(`ASSERTION_FAILED: ${message}`);
}

/**
 * One line per step of the journey. Both failed windows said only `B-en FAIL`; a scarce window should report
 * the step it died in, which is what the sibling probes' console output already gives their reader.
 */
function step(locale, message) {
  log(`  [${locale}] ${message}`);
}

function record(id, name, status, details = {}) {
  scenarios.push({ id, name, status, at: new Date().toISOString(), ...details });
  log(`  ${status.toUpperCase()} ${id}. ${name}`);
}

async function scenario(id, name, body) {
  log(`\n[${id}] ${name}`);
  try {
    const details = (await body()) ?? {};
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

function relative(path) {
  return path.startsWith(repoRoot) ? path.slice(repoRoot.length + 1).replace(/\\/g, "/") : path;
}

/**
 * A pin that measures why it is slow, then reads the document instead of trusting its own round trip.
 *
 * `pinWorkspaceLanguage` (preview-e2e.mjs:9125) ships the pin through `Page.evaluate`, whose CDP budget is the
 * helper's own default of 30 s (`Cdp.send(method, params, timeoutMs = 30000)`, preview-e2e.mjs:2018). The fifth
 * window on this head spent exactly that budget and died before it ever reached the run button: the last step the
 * probe printed was `activity grid painted`, the stage's server log shows the same page issuing 32 requests
 * between 20:52:03 and 20:52:45 local (17:22:03–17:22:45Z) — the same five pane endpoints 4–6 times each — and the
 * run's own evidence records empty `exceptions`, `consoleErrors` and `apiFailures`.
 *
 * Four mechanisms produce that shape and this host can supply any of them:
 *  1. **sync-rerender** — the change handler rebuilds the 2,100-row grid synchronously inside the dispatched
 *     event, and `Runtime.evaluate` only answers when the script that dispatched it returns, so the round trip
 *     *is* the handler. The source says this is possible: `changeLocale` (main.ts:2201-2205) is synchronous
 *     (`rememberWorkspaceLocale` then `renderAppPreservingDrafts`), the select owns a listener
 *     (main.ts:2286 through workspace-language-switch.ts:42) and the shell listens by delegation too
 *     (workspace-desktop-shell.ts:3342/3432), so one dispatch can re-render the 2,100-row grid twice;
 *  2. **navigation-commit** — a commit drops the in-flight answer, which is what killed the 04:46:08Z window;
 *  3. **thread-saturated** — the renderer is live but no slot opens inside the budget;
 *  4. **host-starved** — the machine gives neither Chrome nor Node a slice, which is a property of this 2-core
 *     host rather than of the page.
 *
 * So the pin treats the *document* as the fact and measures the rest. `Runtime.evaluate` round trips of a
 * trivial expression are sampled *while* each dispatch is in flight, `Page.*` and `Runtime.executionContext*`
 * events are tapped through `Cdp.on`, an in-page `PerformanceObserver` collects long tasks and event timings
 * beside a `requestAnimationFrame` ticker, and Node's own event-loop lag plus `os.freemem()` are read around the
 * window — mechanism 4 shows up in the Node columns while 1–3 show up in the browser ones. `cause` is then
 * decided by the rules in `classifyPin`, in that order, and every input number lands in the evidence JSON under
 * `runs.<locale>.opened.pinned.pinDiag`. Nothing downstream is relaxed: an absent control, an option the product does
 * not carry, and a document that never settle on the locale all still throw, and the leg still has to paint the
 * line before any of §12's comparisons run.
 */
const PIN_READ_MS = 180000;
const PIN_DISPATCH_MS = 30000;
const PIN_POLL_MS = 20000;
const PIN_FINAL_POLL_MS = 240000;
const PIN_WAIT_MS = 60000;
const PIN_DISPATCH_MAX = 3;
const DIAG_PROBE_MS = 2000;
const DIAG_SAMPLES = 12;
const DIAG_GAP_MS = 1000;

async function read(page, expression, timeoutMs) {
  const response = await page.cdp.send("Runtime.evaluate", {
    expression,
    awaitPromise: false,
    returnByValue: true,
    userGesture: true,
  }, timeoutMs);
  if (response.exceptionDetails) {
    const text = response.exceptionDetails.exception?.description
      ?? response.exceptionDetails.text
      ?? "evaluation failed";
    throw new Error(`PAGE_EVALUATION_FAILED: ${text}\n${expression}`);
  }
  return response.result?.value;
}

/** Shaped as an `evaluate(...)` call site so the lane's template-literal scanner still finds every body. */
function patient(page, timeoutMs = PIN_READ_MS) {
  return { evaluate: (expression, atMostMs = timeoutMs) => read(page, expression, atMostMs) };
}

/** The CDP events that would prove the answer was dropped by a navigation rather than starved out. */
const NAV_METHODS = ["Page.frameStartedLoading", "Page.frameNavigated", "Page.navigatedWithinDocument",
  "Page.loadEventFired", "Page.domContentEventFired", "Page.frameStoppedLoading",
  "Runtime.executionContextDestroyed", "Runtime.executionContextCreated"];

function tapEvents(page, origin) {
  const taps = { events: [], dropped: 0 };
  for (const method of NAV_METHODS) {
    page.cdp.on(method, (params) => {
      if (taps.events.length >= 96) { taps.dropped += 1; return; }
      taps.events.push({ atMs: Date.now() - origin, method, frameId: params?.frameId ?? null });
    });
  }
  return taps;
}

/** Installs the in-page collectors once and reports the DOM weight they are watching. */
async function installCollectors(hud) {
  return hud.evaluate(`(() => {
    if (!window.__pinDiag) {
      const diag = { longtasks: [], events: [], frames: 0, lastFrameAt: performance.now(), maxGapMs: 0, startedAt: performance.now() };
      window.__pinDiag = diag;
      try {
        new PerformanceObserver((list) => {
          for (const entry of list.getEntries()) {
            if (diag.longtasks.length < 32) {
              diag.longtasks.push({ name: entry.name, startMs: Math.round(entry.startTime), durationMs: Math.round(entry.duration) });
            }
          }
        }).observe({ entryTypes: ["longtask"] });
      } catch (error) {
        diag.longtaskObserver = "unavailable: " + String(error && error.name);
      }
      try {
        new PerformanceObserver((list) => {
          for (const entry of list.getEntries()) {
            if (diag.events.length < 32) {
              diag.events.push({ name: entry.name, type: entry.type ?? null, durationMs: Math.round(entry.duration), startMs: Math.round(entry.startTime) });
            }
          }
        }).observe({ type: "event", durationThreshold: 32 });
      } catch (error) {
        diag.eventObserver = "unavailable: " + String(error && error.name);
      }
      const tick = () => {
        const now = performance.now();
        if (now - diag.lastFrameAt > diag.maxGapMs) diag.maxGapMs = Math.round(now - diag.lastFrameAt);
        diag.lastFrameAt = now;
        diag.frames += 1;
        requestAnimationFrame(tick);
      };
      requestAnimationFrame(tick);
    }
    return {
      nodes: document.getElementsByTagName("*").length,
      activityRows: document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]").length,
      localeControls: document.querySelectorAll("select[data-workspace-language]").length,
      ready: document.readyState,
      memoryMB: performance.memory ? Math.round(performance.memory.usedJSHeapSize / 1048576) : null,
    };
  })()`, PIN_READ_MS);
}

/** The same collectors read back, reduced to numbers that a report can quote. */
async function collectDiag(hud) {
  return hud.evaluate(`(() => {
    const d = window.__pinDiag;
    if (!d) return null;
    const top = (list, n) => list.slice().sort((a, b) => b.durationMs - a.durationMs).slice(0, n);
    return {
      longtaskCount: d.longtasks.length,
      longtaskMaxMs: d.longtasks.reduce((m, x) => Math.max(m, x.durationMs), 0),
      longtaskSumMs: d.longtasks.reduce((t, x) => t + x.durationMs, 0),
      longestTasks: top(d.longtasks, 5),
      eventCount: d.events.length,
      eventMaxMs: d.events.reduce((m, x) => Math.max(m, x.durationMs), 0),
      topEvents: top(d.events, 5),
      frames: d.frames,
      maxFrameGapMs: d.maxGapMs,
      observerMs: Math.round(performance.now() - d.startedAt),
      nodes: document.getElementsByTagName("*").length,
      activityRows: document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]").length,
      runButton: Boolean(document.querySelector("[data-run-schedule]")),
      visibility: document.visibilityState,
      longtaskObserver: d.longtaskObserver ?? "ok",
      eventObserver: d.eventObserver ?? "ok",
    };
  })()`, PIN_READ_MS);
}

/**
 * Round trips of a trivial expression. Called concurrently with the in-flight dispatch: if the browser thread
 * has slots, these answer in single-digit milliseconds while the dispatch is still pending; if it does not, the
 * same budget that swallowed the dispatch swallows `1 + 1` too.
 */
async function probeLatency(hud, into, stop) {
  for (let i = 0; i < DIAG_SAMPLES; i += 1) {
    if (stop && stop()) return;
    const at = Date.now();
    try {
      await hud.evaluate(`1 + 1`, DIAG_PROBE_MS);
      into.push(Date.now() - at);
    } catch (error) {
      into.push(/timeout after/.test(String(error?.message ?? "")) ? "timeout" : `error:${String(error?.message ?? error).slice(0, 40)}`);
    }
    await sleep(DIAG_GAP_MS);
  }
}

/** Node's own event-loop lag: a starved host shows here even when Chrome would have answered. */
async function watchLoopLag(ms, into, stop) {
  const stepMs = 50;
  let last = Date.now();
  const until = last + ms;
  const lags = [];
  while (Date.now() < until && !(stop && stop())) {
    await sleep(stepMs);
    const now = Date.now();
    lags.push(now - last - stepMs);
    last = now;
  }
  const sorted = lags.slice().sort((a, b) => a - b);
  into.maxLagMs = sorted.length ? sorted[sorted.length - 1] : 0;
  into.medianLagMs = sorted.length ? sorted[Math.floor(sorted.length / 2)] : 0;
  into.lagSamples = sorted.length;
  return into;
}

/** Decides the mechanism from the measured numbers, in the order the hypotheses are stated above. */
function classifyPin(diag) {
  const navigations = (diag.events?.navigationEvents ?? []).filter((e) =>
    /frameStartedLoading|frameNavigated|loadEventFired|domContentEventFired|executionContextDestroyed/.test(e.method));
  const trivial = (diag.latency?.collected ?? []).flatMap((row) => row.trivial ?? []);
  const timeouts = trivial.filter((x) => x === "timeout").length;
  if (navigations.length > 0) return { cause: "navigation-commit", evidence: `${navigations.length} navigation event(s) during the pin window` };
  if ((diag.collect?.longtaskMaxMs ?? 0) >= PIN_DISPATCH_MS) return { cause: "sync-rerender", evidence: `a single long task of ${diag.collect.longtaskMaxMs}ms exceeds the ${PIN_DISPATCH_MS / 1000}s dispatch budget` };
  if (trivial.length > 0 && timeouts >= Math.ceil(trivial.length / 2)) return { cause: "thread-saturated", evidence: `${timeouts} of ${trivial.length} trivial round trips exceeded ${DIAG_PROBE_MS}ms while the dispatch was in flight` };
  if ((diag.host?.maxLagMs ?? 0) >= 2000) return { cause: "host-starved", evidence: `Node's event loop lagged ${diag.host.maxLagMs}ms with ${diag.host.freememMB}MB free of ${diag.host.totalmemMB}MB` };
  if (diag.droppedAnswers === 0) return { cause: "answered-in-time", evidence: `every dispatch answered in ${diag.pinMs}ms` };
  return { cause: "unattributed", evidence: `dropped=${diag.droppedAnswers} longtaskMax=${diag.collect?.longtaskMaxMs ?? "n/a"} trivial=${JSON.stringify(trivial)}` };
}

async function pinLocale(page, locale) {
  const hud = patient(page);
  const origin = Date.now();
  const taps = tapEvents(page, origin);
  const host = { freememMB: Math.round(freemem() / 1048576), totalmemMB: Math.round(totalmem() / 1048576) };
  const latency = { baseline: [], duringDispatch: [], collected: [] };
  const collectors = await installCollectors(hud).catch((error) => ({ installError: String(error?.message ?? error).slice(0, 160) }));
  step(locale, `pin weight: nodes=${collectors?.nodes ?? "n/a"} rows=${collectors?.activityRows ?? "n/a"} localeControls=${collectors?.localeControls ?? "n/a"}`);
  await probeLatency(hud, latency.baseline);
  const lagWindow = {};
  let pinFinished = false;
  const lagWatch = watchLoopLag(PIN_FINAL_POLL_MS, lagWindow, () => pinFinished);
  const waitStart = Date.now();
  await page.waitFor(
    `document.readyState === "complete" && Boolean(document.querySelector("select[data-workspace-language]") ?? document.querySelector("[data-workspace-language]"))`,
    `${locale} workspace language control`, PIN_WAIT_MS);
  const controlWaitMs = Date.now() - waitStart;
  step(locale, `locale control reachable after ${controlWaitMs}ms`);
  const started = Date.now();
  let dispatches = 0;
  let dropped = 0;
  let failedReads = 0;
  let pinMs = 0;
  let state = null;
  /** Reads the document until it carries the locale; null when the patience window closes first. */
  async function settleWithin(ms) {
    const until = Date.now() + ms;
    while (Date.now() < until) {
      try {
        state = await hud.evaluate(`(() => {
          const select = document.querySelector("select[data-workspace-language]") ?? document.querySelector("[data-workspace-language]");
          return {
            lang: document.documentElement.getAttribute("lang"),
            dir: document.documentElement.getAttribute("dir") ?? getComputedStyle(document.body).direction,
            selected: select?.value ?? null,
            stored: (() => { try { return localStorage.getItem("cubi:workspace-locale"); } catch { return null; } })(),
            rows: document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]").length,
          };
        })()`);
      } catch (error) {
        if (!/timeout after/.test(String(error?.message ?? ""))) throw error;
        failedReads += 1;
        step(locale, `a settle read returned no answer in ${PIN_READ_MS / 1000}s (thread still busy)`);
      }
      if (state?.lang === locale && state?.selected === locale) return state;
      await sleep(500);
    }
    return null;
  }
  /** The shipped pin's own control drive, sampled from the outside while its answer is in flight. */
  async function dispatchOnce() {
    dispatches += 1;
    const at = Date.now();
    let answered = false;
    const inflight = hud.evaluate(`(() => {
      const select = document.querySelector("select[data-workspace-language]")
        ?? document.querySelector("[data-workspace-language]");
      if (!select) return { ok: false, reason: "the workspace language control is absent" };
      select.value = ${JSON.stringify(locale)};
      if (select.value !== ${JSON.stringify(locale)}) {
        return { ok: false, reason: "the control has no ${locale} option: " + [...select.options].map((o) => o.value).join(",") };
      }
      select.dispatchEvent(new Event("change", { bubbles: true }));
      return { ok: true };
    })()`, PIN_DISPATCH_MS).finally(() => { answered = true; });
    const sampler = probeLatency(hud, latency.duringDispatch, () => answered);
    let applied;
    try {
      applied = await inflight;
      pinMs += Date.now() - at;
      if (!applied?.ok) throw new Error(`pinLocale(${locale}): ${applied?.reason}`);
      step(locale, `locale change dispatched (attempt ${dispatches}) and answered in ${Date.now() - at}ms`);
    } catch (error) {
      pinMs += Date.now() - at;
      if (!/timeout after/.test(String(error?.message ?? ""))) throw error;
      dropped += 1;
      step(locale, `attempt ${dispatches} returned no CDP answer in ${PIN_DISPATCH_MS / 1000}s; watching the document`);
    } finally {
      answered = true;
      await sampler;
      latency.collected.push({ attempt: dispatches, dispatchMs: Date.now() - at, trivial: latency.duringDispatch.slice() });
      latency.duringDispatch.length = 0;
    }
  }
  let settled = null;
  for (let attempt = 1; attempt <= PIN_DISPATCH_MAX && !settled; attempt += 1) {
    await dispatchOnce();
    settled = await settleWithin(PIN_POLL_MS);
    if (!settled) step(locale, `attempt ${attempt} left lang=${state?.lang ?? "null"} selected=${state?.selected ?? "null"}`);
  }
  if (!settled) settled = await settleWithin(PIN_FINAL_POLL_MS);
  const collect = await collectDiag(hud).catch((error) => ({ collectError: String(error?.message ?? error).slice(0, 160) }));
  host.freememMB = Math.round(freemem() / 1048576);
  pinFinished = true;
  await lagWatch;
  Object.assign(lagWindow, { observedMs: Date.now() - origin });
  const pinDiag = {
    install: collectors,
    collect,
    latency,
    host: { ...host, ...lagWindow },
    events: { navigationEvents: taps.events, dropped: taps.dropped, count: taps.events.length },
    windowMs: Date.now() - origin,
    dispatches: dispatches,
    droppedAnswers: dropped,
    failedReads: failedReads,
    pinMs: pinMs,
    controlWaitMs: controlWaitMs,
    settleMs: Date.now() - started,
  };
  pinDiag.cause = classifyPin(pinDiag);
  step(locale, `pin cause: ${pinDiag.cause.cause} — ${pinDiag.cause.evidence}`);
  if (!settled) {
    throw new Error(`pinLocale(${locale}): the document never settled on the locale after ${dispatches} dispatch(es) and ${dropped} dropped answer(s) in ${Date.now() - started}ms; cause ${pinDiag.cause.cause}: ${pinDiag.cause.evidence}; state ${JSON.stringify(state)}`);
  }
  return { ...settled, controlWaitMs, pinMs, dispatches, droppedAnswers: dropped, failedReads, settleMs: Date.now() - started, pinDiag };
}

async function capture(page, name) {
  const file = `schedule-population/${name}.png`;
  await page.screenshot(file);
  screenshots.push(`${name}.png`);
  return file;
}

/**
 * Wrap the page's own fetch so the answer of the run that paints the line is readable after
 * the paint. The client unwraps `answer.data` before it extracts the completeness block
 * (apps/web/src/schedule-cycle.ts:168), so the same unwrap happens here — otherwise the probe
 * would compare against a shape the product never used.
 */
async function installRunCapture(page) {
  await page.evaluate(`(() => {
    if (!window.__sch006OriginalFetch) window.__sch006OriginalFetch = window.fetch.bind(window);
    window.__sch006Runs = [];
    window.fetch = async (...args) => {
      const response = await window.__sch006OriginalFetch(...args);
      try {
        // The transport calls fetch(new URL(path, this.baseUrl), ...) — apps/web/src/client.ts:153 and
        // :213 — so the first argument is a URL object: it has href, not url. A Request carries url.
        // Reading only one of the two would silently capture nothing and the run would fail on its own
        // guard instead of on the page. (No backticks in here: this whole body is a template literal.)
        const first = args[0];
        const url = typeof first === "string" ? first : ((first && (first.url || first.href)) || "");
        if (url.includes("/api/v1/schedule/query")) {
          const payload = await response.clone().json();
          const data = (payload.answer && payload.answer.data) || payload.data || payload;
          window.__sch006Runs.push({
            at: new Date().toISOString(),
            status: response.status,
            completeness: data && data.schedule_completeness ? data.schedule_completeness : null,
            activityCount: data ? data.activity_count ?? null : null,
            runIdentity: data ? data.calculation_run_identity ?? null : null,
          });
        }
      } catch {
        window.__sch006Runs.push({ at: new Date().toISOString(), status: response.status, completeness: null,
          captureError: "the response was not JSON" });
      }
      return response;
    };
    return true;
  })()`);
}

async function capturedRuns(page) {
  return page.evaluate(`(() => (window.__sch006Runs || []).map((run) => ({
    at: run.at, status: run.status, activityCount: run.activityCount ?? null,
    runIdentity: run.runIdentity ?? null, digest: run.completeness ? run.completeness.digest : null,
    counts: run.completeness ? run.completeness.counts : null,
    equality: run.completeness ? run.completeness.equality : null,
    contract: run.completeness ? run.completeness.contract : null,
    consistent: run.completeness ? run.completeness.consistent : null,
    storedCountSource: run.completeness ? run.completeness.stored_count_source : null,
    excluded: run.completeness ? (run.completeness.excluded || []).length : null,
    unexplained: run.completeness ? (run.completeness.unexplained_activity_ids || []).length : null,
    identity: run.completeness ? run.completeness.identity : null,
    hasCompleteness: run.completeness ? true : false,
    captureError: run.captureError ?? null,
  })))()`);
}

/** Everything the painted page says about its own population, in one read. */
async function readPaintedPopulation(page, expectedHtml) {
  return page.evaluate(`(() => {
    const host = document.createElement("div");
    host.innerHTML = ${JSON.stringify(expectedHtml)};
    const expected = host.firstElementChild;
    const all = Array.from(document.querySelectorAll(".cp-schedule-population"));
    const inside = all.filter((node) => Boolean(node.closest("#cp-schedule-run")));
    const painted = inside[0] ?? null;
    const norm = (node) => (node ? (node.textContent || "").replace(/\\s+/g, " ").trim() : null);
    return {
      paintedCount: painted ? 1 : 0,
      totalOnPage: all.length,
      insideScheduleRun: inside.length,
      inResultsPanel: Boolean(painted && painted.closest("[data-run-results]")),
      state: painted ? painted.getAttribute("data-schedule-population") : null,
      digest: painted ? painted.getAttribute("data-population-digest") : null,
      text: norm(painted),
      html: painted ? painted.outerHTML : null,
      expectedText: norm(expected),
      expectedHtml: expected ? expected.outerHTML : null,
      textEqual: Boolean(painted && expected && norm(painted) === norm(expected)),
      htmlEqual: Boolean(painted && expected && painted.outerHTML === expected.outerHTML),
      tableRows: document.querySelectorAll("[data-run-results] .cp-schedule-result-table tbody tr").length,
      statusText: document.querySelector("[data-run-status]")?.textContent?.trim() ?? null,
    };
  })()`);
}

/** The renderer's own line for this locale, from the file Line 3 measured on the same contract. */
function expectedLineFor(locale, digest) {
  const doc = JSON.parse(readFileSync(CLIENT_LINE_FILE, "utf8"));
  assert(doc.contract === CONTRACT, `client-line file carries ${doc.contract}, not ${CONTRACT}`);
  const html = locale === "fa" ? doc.faLine : doc.line;
  assert(typeof html === "string" && html.length > 40, `no ${locale} line in ${relative(CLIENT_LINE_FILE)}`);
  assert(html.includes(doc.digest), `the ${locale} line does not carry the file's own digest`);
  assert(/^[0-9a-f]{64}$/.test(String(digest)), `captured digest is not 64 hex: ${digest}`);
  // Per-run by design: the file's digest belongs to the run that produced it, so only the
  // digest token is swapped; every other byte of the expected line stays.
  return { html: html.split(doc.digest).join(digest), fileDigest: doc.digest, rows: doc.rows };
}

async function openSchedulePanel(page, url, locale) {
  // One signed-in administrator per locale run, and the isolation is the shipped probes' own method:
  // progress-history-v26.mjs:204-214 navigates to the persona picker first and only signs out, through the
  // product's `/preview/logout`, when the picker is missing — which is the observable fact that a session was
  // already live. Two windows died before that pattern was read: the first evaluated a fetch on
  // `about:blank` (preview-e2e.mjs:2430 opens there), where the preview origin is cross-origin and Chrome
  // rejects the response; the second evaluated the same call with `awaitPromise` and got no CDP answer inside
  // the helper's 30 s (`Runtime.evaluate: timeout after 30000ms`), which is what a promise dropped by a
  // navigation commit looks like. Neither is a fact about the painted page, and neither is paid for twice:
  // a fresh `launchChrome` profile has no cookie, so the fetch is not issued at all unless it is needed.
  step(locale, "persona picker");
  await page.navigate(`${url}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, `${locale} first contact`);
  const hasPersonas = await page.evaluate(
    `Boolean(document.querySelector('form[action="/preview/login"]'))`);
  let signedOut = null;
  if (!hasPersonas) {
    deliberateSignOff += 1;
    try {
      signedOut = await page.evaluate(
        `fetch("/preview/logout", { method: "POST", redirect: "manual" }).then((response) => response.status)`,
        { awaitPromise: true },
      );
    } finally {
      deliberateSignOff -= 1;
    }
    assert([0, 200, 302, 303].includes(signedOut), `sign-out before ${locale} returned ${signedOut}`);
    step(locale, `inherited session signed out (${signedOut})`);
  }
  await page.navigate(`${url}/preview/login?next=%2Fapp%3Fview%3Dlive`, "form", `${locale} login`);
  const personas = await page.evaluate(`(() => {
    const forms = Array.from(document.querySelectorAll('form[action="/preview/login"]'));
    return {
      formCount: forms.length,
      order: forms.map((form, index) => ({
        index,
        role: form.querySelector('button[name="role"]')?.value ?? null,
        title: (form.textContent || "").replace(/\\s+/g, " ").trim().slice(0, 120),
      })),
    };
  })()`);
  const admin = personas.order.find((entry) => entry.role === "admin");
  assert(admin, `no admin persona form on the login page: ${JSON.stringify(personas)}`);
  // §12 names the third persona form ("Project administrator مدیر پروژه"); the preview's
  // persona order is fixture-owned (src/construction_pm/preview/storage.py), so a change here
  // is a change to the click this witness describes.
  assert(admin.index === 2, `the admin persona is form ${admin.index + 1}, not the third: ${JSON.stringify(personas.order.map((p) => p.role))}`);
  step(locale, `persona picker: ${personas.formCount} forms, admin is #${admin.index + 1}`);
  const clicked = await page.evaluate(`(() => {
    const button = document.querySelector('form.persona button[value="admin"]')
      ?? Array.from(document.querySelectorAll('form[action="/preview/login"] button[value="admin"]'))[0];
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, "the admin persona control was not clickable");
  await page.waitFor(`location.pathname !== "/preview/login" && location.pathname !== "/login"`,
    `${locale} admin sign-in leaves the login page`, 20000);
  step(locale, "signed in as admin");
  await page.waitForSelector(".cp-project-selection, #cp-activity-grid", `${locale} workspace or picker`, 40000);
  const needsPick = await page.evaluate(`Boolean(document.querySelector(".cp-project-selection"))`);
  if (needsPick) {
    await page.waitForSelector(`[data-project-id="${PROJECT}"]`, `${locale} project button`, 40000);
    await page.click(`[data-project-id="${PROJECT}"]`);
    step(locale, `picked ${PROJECT}`);
  }
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", `${locale} activity rows`, 120000);
  step(locale, "activity grid painted");
  const pinned = await pinLocale(page, locale);
  step(locale, `workspace language pinned to ${locale}`);
  const shell = await page.evaluate(`(() => ({
    lang: document.documentElement.lang,
    dir: document.documentElement.dir,
    stored: (() => { try { return localStorage.getItem("cubi:workspace-locale"); } catch { return null; } })(),
    runLabel: document.querySelector("[data-run-schedule]")?.textContent?.trim() ?? null,
  }))()`);
  await page.click('[data-menu="schedule"]');
  await page.waitForSelector("[data-schedule-settings-form]", `${locale} schedule settings`);
  await page.waitForSelector("[data-run-schedule]", `${locale} run control`);
  step(locale, "schedule panel open");
  const control = await page.evaluate(`(() => {
    const button = document.querySelector("[data-run-schedule]");
    const section = button?.closest("#cp-schedule-run");
    return { label: button?.textContent?.trim() ?? null, insideScheduleRun: Boolean(section),
      sectionId: section?.id ?? null, disabled: Boolean(button?.disabled) };
  })()`);
  assert(control.label === EXPECTED_RUN_LABEL[locale],
    `the ${locale} run control is labelled ${JSON.stringify(control.label)}, not §12's ${JSON.stringify(EXPECTED_RUN_LABEL[locale])}`);
  return { personas, signedOut, adminPersonaIndex: admin.index, adminPersonaTitle: admin.title, needsPick, pinned, shell, control };
}

async function main() {
  let threw = null;
  let report = null;
  let chrome = null;
  const url = baseUrl;
  assert(url, "CUBI_PREVIEW_URL must point at the stage's preview server; this probe never starts its own runtime");
  assert(servedDir, "SCH006_SERVED_DIR must point at the served half's output directory");
  try {
    const health = await waitForHttp(`${url}/preview/health`, 20000);
    assert(health.status === "ok", `preview health: ${JSON.stringify(health)}`);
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
    page.cdp.on("Network.responseReceived", (params) => {
      const target = params.response?.url ?? "";
      if (target.includes("/api/") && params.response.status >= 400) {
        // Only /api/ answers are recorded here, so the /preview/logout round trip itself never appears;
        // what it can leave behind is a 401 on the app's session read, inside this window only.
        apiFailures.push({
          status: params.response.status, url: target,
          expected: deliberateSignOff > 0 && target.split("?")[0].endsWith("/api/session"),
        });
      }
    });
    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await sleep(400);

    report = {
      contract: "cubi-schedule-population-browser.v1",
      baseUrl: url,
      gitHead: gitHead(),
      capturedAt: new Date().toISOString(),
      project: PROJECT,
      expectedPopulation: EXPECTED_POPULATION,
      expectedSource: EXPECTED_SOURCE,
      clientLineFile: relative(CLIENT_LINE_FILE),
      servedDir,
      locales,
      runs: {},
      scenarios,
      screenshots,
      exceptions,
      consoleErrors,
      apiFailures,
    };

    for (const locale of locales) {
      const servedPath = join(servedDir, `served-2100-${locale}.json`);
      let served = null;
      try {
        served = JSON.parse(readFileSync(servedPath, "utf8"));
      } catch {
        // A missing served half is declared below rather than assumed away.
      }
      let opened = null;
      let painted = null;
      let answer = null;
      let expected = null;
      await scenario(`B-${locale}`, `the ${locale} run paints the 2,100 population line inside #cp-schedule-run`, async () => {
        opened = await openSchedulePanel(page, url, locale);
        assert(opened.control.insideScheduleRun, "the run control is not inside #cp-schedule-run");
        await installRunCapture(page);
        step(locale, "fetch capture installed");
        const started = Date.now();
        await page.click("[data-run-schedule]");
        step(locale, "Calculate and show results pressed");
        await page.waitFor(
          `(() => {
            const node = document.querySelector("#cp-schedule-run .cp-schedule-population");
            if (!node) return false;
            return /^[0-9a-f]{64}$/.test(node.getAttribute("data-population-digest") || "");
          })()`,
          `${locale} population line painted with a digest`,
          180000,
        );
        const elapsedMs = Date.now() - started;
        step(locale, `population line painted after ${elapsedMs}ms`);
        const runs = await capturedRuns(page);
        const queries = runs.filter((entry) => entry.hasCompleteness);
        assert(queries.length >= 1, `no /api/v1/schedule/query answer captured for ${locale}: ${JSON.stringify(runs)}`);
        answer = queries[queries.length - 1];
        expected = expectedLineFor(locale, answer.digest);
        painted = await readPaintedPopulation(page, expected.html);
        await capture(page, `b-${locale}-population-line`);

        // The answer of this run, on its own terms.
        assert(answer.status === 200, `${locale} query status ${answer.status}`);
        assert(answer.contract === CONTRACT, `${locale} completeness contract ${answer.contract}`);
        assert(answer.consistent === true, `${locale} answer is not consistent`);
        assert(answer.storedCountSource === EXPECTED_SOURCE, `${locale} stored count source ${answer.storedCountSource}`);
        assert(answer.excluded === 0 && answer.unexplained === 0,
          `${locale} answer carries exclusions: ${answer.excluded}/${answer.unexplained}`);
        assert(sameObject(answer.equality, EXPECTED_EQUALITY),
          `${locale} equalities: ${JSON.stringify(answer.equality)}`);
        const counts = answer.counts || {};
        assert(counts.stored === EXPECTED_POPULATION.stored && counts.snapshot === EXPECTED_POPULATION.snapshot
          && counts.output === EXPECTED_POPULATION.calculated && counts.returned_facts === EXPECTED_POPULATION.returned
          && counts.cpm_network_excluded === EXPECTED_POPULATION.cpmNetworkExcluded,
          `${locale} run counts: ${JSON.stringify(counts)}`);

        // The painted page, against this run's own answer.
        assert(painted.paintedCount === 1 && painted.insideScheduleRun === 1,
          `population nodes painted: ${JSON.stringify({ count: painted.paintedCount, inside: painted.insideScheduleRun, total: painted.totalOnPage })}`);
        assert(painted.inResultsPanel, `the line is not inside [data-run-results]: ${JSON.stringify(painted).slice(0, 200)}`);
        assert(painted.state === "consistent", `${locale} data-schedule-population=${painted.state}`);
        assert(painted.digest === answer.digest, `painted digest ${painted.digest} != this run's answer ${answer.digest}`);
        assert(!painted.statusText, `${locale} run status still reports: ${painted.statusText}`);
        assert(painted.textEqual,
          `${locale} painted sentence differs from the renderer's line:\n  painted:  ${painted.text}\n  expected: ${painted.expectedText}`);
        assert(painted.htmlEqual,
          `${locale} painted markup differs from the renderer's line:\n  painted:  ${painted.html}\n  expected: ${painted.expectedHtml}`);

        // The served half, so a divergence names the side that moved.
        assert(served, `no served half at ${relative(servedPath)}`);
        assert(sameObject(served.counts, counts),
          `served counts ${canonical(served.counts)} != browser counts ${canonical(counts)}`);
        assert(served.consistent === true, `served answer for ${locale} is not consistent`);
        assert(served.stored_count_source === answer.storedCountSource, "served and browser disagree on the stored count source");
        assert((served.project || {}).project_id === PROJECT, `served project ${(served.project || {}).project_id}`);
        assert((answer.identity || {}).project_id === PROJECT, `answer identity project ${(answer.identity || {}).project_id}`);
        assert((answer.identity || {}).project_revision === (served.project || {}).revision,
          `revision drift: served ${(served.project || {}).revision} vs answer ${(answer.identity || {}).project_revision}`);
        assert((answer.identity || {}).snapshot_id !== served.snapshot_id && (answer.identity || {}).snapshot_hash !== served.snapshot_hash,
          "the browser run reused the served run's snapshot, so it is not an independent calculation");
        assert(painted.digest !== served.digest,
          "the painted digest equals the served file's digest, which would mean the page painted a cached answer");
        return {
          elapsedMs,
          persona: { adminIndex: opened.adminPersonaIndex, adminTitle: opened.adminPersonaTitle, forms: opened.personas.formCount },
          locale: opened.shell,
          runControl: opened.control,
          projectPick: opened.needsPick,
          resultRows: painted.tableRows,
          served: { digest: served.digest, revision: (served.project || {}).revision, snapshotId: served.snapshot_id,
            counts: served.counts },
          run: { status: answer.status, digest: answer.digest, counts: answer.counts, equality: answer.equality,
            identity: answer.identity, activityCount: answer.activityCount, runIdentity: answer.runIdentity },
          painted: { state: painted.state, digest: painted.digest, text: painted.text, tableRows: painted.tableRows },
          comparisons: {
            textEqual: painted.textEqual,
            htmlEqual: painted.htmlEqual,
            digestMatchesOwnRun: painted.digest === answer.digest,
            countsMatchServed: sameObject(served.counts, counts),
            // Recorded so a future reader can see that the two sides differ in key order by construction
            // and that the comparison above is not that order.
            servedCountKeyOrder: Object.keys(served.counts || {}),
            runCountKeyOrder: Object.keys(counts || {}),
            expectedFileDigest: expected.fileDigest,
            expectedRows: expected.rows,
          },
        };
      });
      if (report && report.runs) {
        report.runs[locale] = {
          servedFile: relative(servedPath),
          servedPresent: Boolean(served),
          opened,
          painted,
          answer,
          expectedFileDigest: expected ? expected.fileDigest : null,
        };
      }
    }

    const untagged = apiFailures.filter((failure) => !failure.expected);
    assert(untagged.length === 0, `unexpected API failures: ${JSON.stringify(untagged)}`);
    assert(exceptions.length === 0, `page exceptions: ${JSON.stringify(exceptions)}`);
    assert(consoleErrors.length === 0, `console errors: ${JSON.stringify(consoleErrors)}`);
  } catch (error) {
    threw = error;
    throw error;
  } finally {
    if (report) {
      const file = join(outDir, "schedule-population-evidence.json");
      writeFileSync(file, JSON.stringify(report, null, 2));
      mkdirSync(evidenceDir, { recursive: true });
      copyFileSync(file, join(evidenceDir, "schedule-population-evidence.json"));
      for (const shot of screenshots) {
        try {
          copyFileSync(join(artifactsDir, `schedule-population/${shot}`), join(evidenceDir, shot));
        } catch {
          // a missing screenshot is visible in the bundle's screenshots list
        }
      }
      log(`\nEvidence: ${evidenceDir}`);
    }
    // No path out of this probe used to release the browser: `launchChrome` spawns a child that survives the
    // node process, and both failed windows ended in `process.exit`. The census of 04:57:40Z found
    // `ORPHAN_HEADLESS_COUNT=0`, so nothing was left held this time, but the release should not depend on
    // that. The teardown is progress-history-v26.mjs:492-496's — close the socket, then stop the tree.
    try {
      chrome?.cdp?.close?.();
    } catch {
      // the socket may already be gone; stopping the tree below is what frees the memory
    }
    try {
      await chrome?.stop?.();
    } catch {
      // stopProcessTree tolerates an already-exited child
    }
  }
  if (threw) throw threw;
}

main().then(
  () => {
    log("\nALL SCENARIOS PASSED");
    process.exit(0);
  },
  (error) => {
    log(`\nE2E FAILED: ${error?.message ?? error}`);
    log(`exceptions: ${JSON.stringify(exceptions, null, 2)}`);
    log(`apiFailures: ${JSON.stringify(apiFailures, null, 2)}`);
    log(`consoleErrors: ${JSON.stringify(consoleErrors, null, 2)}`);
    process.exit(1);
  },
);
