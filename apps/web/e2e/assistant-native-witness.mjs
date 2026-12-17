#!/usr/bin/env node
/**
 * Native assistant browser witness — roadmap section 6, item 8.
 *
 * Every Stage-4 capability family landed with a whole-repo gate and an exact-head CI run, and
 * each one stopped at WIRED_READ: no run had ever shown the assistant answering a project
 * question in a real browser. The journey that does exist (preview-e2e.mjs runAiWorkbenchJourney)
 * boots a runtime that never composes the assistant turn surface, so its honest result is the
 * deterministic fallback notice, and it records exactly that. This witness asks the other
 * question, which is the one section 6 item 8 asks: does the native CUBI assistant - with no
 * chat provider and no Universal AI Gateway anywhere in the path - answer a structured command
 * from the project's own registers, and does every surface that claims to host it say so
 * truthfully?
 *
 * The surface map was read off the documents the preview actually serves, not assumed:
 *
 *   /ai-workbench  /dist/ai-workbench-entry.bundle.js  src/workbench/mount.ts
 *                  #aiw-command-form -> #aiw-transcript (.aiw-chat-text, .aiw-chat-notice)
 *   /app           /dist/main.bundle.js                src/ai-assistant-chat.ts + ai-action-panel.ts
 *                  [data-rail-action="assistant"] -> #cp-ai-assistant-chat, #cp-ai-action-panel
 *   /cubi/*        /dist/enterprise-entry.bundle.js    no assistant affordance of any kind
 *   / /platform/   /dist/global-assistant-launcher.bundle.js
 *                  #cubi-assistant-launcher -> link to /app, deliberately no turn call
 *
 * Each scenario is judged from three independent sources, because a page that prints confident
 * text proves nothing by itself: what the DOM shows, what the assistant turn request actually
 * returned over the wire (captured from the browser's own network traffic), and what the server
 * recorded in its proposal store, read out of band through a second authenticated session plus
 * a read-only copy of the SQLite file the running server holds. A scenario passes only when the
 * sources agree.
 *
 * Non-vacuity, in four parts:
 *   - phase B replays the same surface against a runtime that does not compose the turn surface,
 *     where the honest outcome is a 503 and a disclosed fallback, so "ANSWERED" cannot be the
 *     only verdict this driver is capable of producing;
 *   - a command that needs approval (activity.create) is also run, so the two notices the panel
 *     can give - "stored a proposal" versus "answered from the project's own data" - are each
 *     observed happening rather than merely assumed;
 *   - an unknown command and a free-form sentence must clarify and record nothing, which is what
 *     refuses to invent data;
 *   - CUBI_PLANT=<scenario id> contradicts one observation that was really made, and the run
 *     must end FAIL.
 *
 * Usage:
 *   CUBI_CHROME_NO_SANDBOX=1 node e2e/assistant-native-witness.mjs
 *   CUBI_ASSISTANT_ENABLED=false node e2e/assistant-native-witness.mjs   # fallback phase alone
 *   CUBI_PLANT=S1-RISK node e2e/assistant-native-witness.mjs             # must report FAIL
 */

import { copyFileSync, existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { spawnSync } from "node:child_process";
import { Page, launchChrome, startManagedRuntime, gitHead, artifactsDir, pinWorkspaceLanguage } from "./preview-e2e.mjs";
import { commandContractError, sourceToolContract } from "./assistant-contract.mjs";

const PROJECT_ID = "preview-rps-01";
const TURN_CONTRACT = "ai-assistant-turn.v1";
const composeAssistant = process.env.CUBI_ASSISTANT_ENABLED !== "false"
  && !process.argv.includes("--fallback");
const label = process.env.CUBI_LABEL || (composeAssistant ? "enabled" : "fallback");
const plant = process.env.CUBI_PLANT || "";
const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "2026-12-17";

/**
 * The reply the page renders is clipped by the server's own limit, so the driver reads that
 * number out of the source it is testing instead of assuming where an answer may end.
 */
function serverReplyLimit() {
  const source = readFileSync(
    join(artifactsDir, "..", "..", "..", "..", "src", "construction_pm", "ai_assistant_orchestration.py"),
    "utf8",
  );
  const found = source.match(/^MAX_ASSISTANT_REPLY_CHARS\s*=\s*([0-9_]+)\s*$/m);
  if (!found) throw new Error("REPLY_LIMIT_NOT_IN_SOURCE");
  return Number(found[1].replace(/_/g, ""));
}

const REPLY_LIMIT = serverReplyLimit();

/**
 * Commands are typed only if the shipped `input_schema` of the named tool accepts their payload.
 * The first Persian run lost a whole witness window to `{"audience": "standup"}`, which the server
 * rightly refused; that mistake belongs to the driver and is now caught before Chrome starts.
 */
const REPO_ROOT = join(artifactsDir, "..", "..", "..", "..");
const TOOL_CONTRACT = sourceToolContract(REPO_ROOT);
if (TOOL_CONTRACT.size < 40) throw new Error(`TOOL_CONTRACT_SCAN_BROKEN: ${TOOL_CONTRACT.size} tools`);
let liveToolNames = null;
const commandsChecked = [];

const outDir = join(artifactsDir, `assistant-native-${label}`);
const evidenceDir = join(
  artifactsDir, "..", "..", "..", "..", "docs", "workspace", "evidence",
  `assistant-native-browser-witness-${evidenceDate}`,
);
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

const surfaces = [];
const scenarios = [];
const screenshots = [];
const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const orphanTurns = [];
const misfiledTurns = [];
const unverifiableTurns = [];
let activeTurns = null;

/** Live children, so an abort raised before the guarded region still tears them down. */
const teardowns = [];

async function drainTeardowns() {
  while (teardowns.length) {
    const stop = teardowns.pop();
    try {
      await stop();
    } catch (error) {
      log(`teardown failed: ${String(error instanceof Error ? error.message : error)}`);
    }
  }
}

function log(message) {
  process.stdout.write(`${message}\n`);
}

function assert(condition, message) {
  if (!condition) throw new Error(`ASSERTION_FAILED: ${message}`);
}

function expect(condition, message, scenarioId) {
  if (plant === scenarioId) {
    throw new Error(
      `PLANTED_EXPECTATION_FAILED: ${scenarioId} would have passed without the plant; ` +
      `the real observation was: ${message}`,
    );
  }
  return assert(condition, message);
}

function surface(record) {
  const entry = { scenarios: [], turns: [], screenshots: [], ...record };
  surfaces.push(entry);
  return entry;
}

async function scenario(current, id, name, body) {
  const started = Date.now();
  log(`[${id}] ${name}`);
  try {
    const detail = (await body()) ?? {};
    const record = { id, surface: current.id, name, status: "pass", duration_ms: Date.now() - started, ...detail };
    scenarios.push(record);
    current.scenarios.push(record);
    log(`  PASS ${id} (${record.duration_ms} ms)`);
    return record;
  } catch (error) {
    const message = String(error instanceof Error ? error.message : error);
    const record = {
      id, surface: current.id, name, status: "fail", duration_ms: Date.now() - started,
      error: message,
    };
    scenarios.push(record);
    current.scenarios.push(record);
    log(`  FAIL ${id}: ${message.slice(0, 240)}`);
    // A product assertion that went red is a finding about the surface, not a broken driver: the
    // remaining surfaces still have to be measured on the same head, so only a harness error aborts.
    if (!message.startsWith("ASSERTION_FAILED")) throw error;
    return record;
  }
}

async function capture(page, current, name) {
  const file = await page.screenshot(`assistant-native-${label}/${name}.png`);
  const copy = join(evidenceDir, `${name}.png`);
  copyFileSync(file, copy);
  screenshots.push(`${name}.png`);
  current.screenshots.push(`${name}.png`);
  return copy;
}

/** The document path the network layer itself attributes to a request. */
function originPath(request) {
  const headers = request?.headers ?? {};
  const key = Object.keys(headers).find((name) => name.toLowerCase() === "referer");
  if (!key || !headers[key]) return null;
  try {
    return new URL(String(headers[key])).pathname;
  } catch {
    return null;
  }
}

/** A surface document, reduced to the same shape a referer path has. */
function documentPath(value) {
  if (!value) return null;
  try {
    return new URL(String(value), "http://surface.local").pathname;
  } catch {
    return null;
  }
}

/**
 * Binds the assistant turn traffic of one page to the surface that is currently under test.
 * The switch is not trusted on its own: each captured request also carries the document the
 * network layer says issued it, and a bucket that claims a turn from another document is a red.
 */
function watchTurns(cdp) {
  const pending = new Map();
  cdp.on("Network.requestWillBeSent", (params) => {
    const url = params.request?.url ?? "";
    if (!url.includes("/ai/assistant/turn")) return;
    let message = null;
    try {
      message = JSON.parse(params.request.postData ?? "{}").message ?? null;
    } catch {
      message = null;
    }
    pending.set(params.requestId, {
      url,
      message,
      document: activeTurns?.document ?? null,
      bucket: activeTurns?.bucket,
      referrer: originPath(params.request),
      frame_id: params.frameId ?? null,
    });
  });
  cdp.on("Network.responseReceived", (params) => {
    const entry = pending.get(params.requestId);
    if (!entry) return;
    entry.status = params.response?.status ?? null;
  });
  cdp.on("Network.loadingFinished", async (params) => {
    const entry = pending.get(params.requestId);
    if (!entry) return;
    pending.delete(params.requestId);
    let parsed = null;
    try {
      const body = await cdp.send("Network.getResponseBody", { requestId: params.requestId });
      parsed = JSON.parse(String(body.body ?? ""));
    } catch {
      parsed = null;
    }
    const record = {
      document: entry.document,
      message: entry.message,
      http_status: entry.status ?? null,
      code: parsed?.code ?? null,
      contract_version: parsed?.contract_version ?? null,
      kind: parsed?.kind ?? null,
      message_head: String(parsed?.message ?? "").slice(0, 260),
      reply_chars: String(parsed?.message ?? "").length,
      reply_tail: String(parsed?.message ?? "").slice(-12),
      proposal_id: parsed?.proposal?.proposal_id ?? null,
      proposal_status: parsed?.proposal?.status ?? null,
      proposal_tool: parsed?.proposal?.tool_name ?? null,
      proposal_action: parsed?.proposal?.action ?? null,
      requires_human_approval: parsed?.proposal?.requires_human_approval ?? null,
      recorded_result: parsed?.proposal?.result != null,
    };
    record.origin_document = entry.referrer ?? await frameOrigin(cdp, entry.frame_id);
    record.filed_under = entry.document;
    // The driver compares the whole reply against the page; the report keeps only its head,
    // length and tail, so the evidence file does not carry the payload twice.
    Object.defineProperty(record, "reply", { value: String(parsed?.message ?? ""), enumerable: false });
    if (!record.origin_document) {
      // A capture nobody can attribute is a bucket without a connection, not an empty result.
      unverifiableTurns.push(record);
    } else if (documentPath(entry.document) !== record.origin_document) {
      misfiledTurns.push(record);
    }
    const bucket = entry.bucket ?? activeTurns?.bucket ?? orphanTurns;
    bucket.push(record);
  });
}

/** Resolves the issuing document from the browser's own frame record. */
async function frameOrigin(cdp, frameId) {
  if (!frameId) return null;
  try {
    const { frameTree } = await cdp.send("Page.getFrameTree");
    const frames = [frameTree.frame, ...(frameTree.childFrames ?? [])];
    const frame = frames.find((item) => item.id === frameId);
    return frame?.url ? new URL(frame.url).pathname : null;
  } catch {
    return null;
  }
}

/** Points the turn capture at one surface and records the document the page really held. */
async function useSurface(page, current) {
  try {
    current.armed_on = await page.evaluate("location.pathname");
  } catch {
    // A page that cannot answer cannot own a bucket either; the witness says so instead of
    // filing later turns under a document nobody confirmed was loaded.
    current.armed_on = "unreadable";
  }
  activeTurns = { bucket: current.turns, document: current.document };
  return current;
}

function turnsSince(current, from) {
  return current.turns.slice(from);
}

function lastTurn(current, from) {
  const added = turnsSince(current, from);
  return added[added.length - 1] ?? null;
}

/**
 * Types a command into a surface and waits for the browser to actually issue the turn.
 *
 * A page can hold the form in the DOM before its own listeners are attached, and a submit that
 * is swallowed there looks identical to a refused command later on, so the driver only reports a
 * question it watched leave the page.
 */
async function ask(page, current, { form, field, expectRefusal = false }, text) {
  // The contract governs `/tool.name {json}` lines, which are the only messages the server routes to
  // a tool. A free-form sentence is the opposite case: the surface has to clarify it, so the driver
  // must be allowed to send text no schema describes.
  const structured = /^\s*\/[a-z][a-z0-9]*(?:\.[a-z0-9_]+)+/.test(text);
  if (structured) {
    const reason = commandContractError(TOOL_CONTRACT, text,
      { available: liveToolNames, allowUnknown: expectRefusal });
    if (reason) throw new Error(`DRIVER_CONTRACT_RED from ${current.document}: ${reason}`);
  }
  commandsChecked.push({ document: current.document, text, structured, expect_refusal: expectRefusal });
  const before = current.turns.length;
  const attempts = [];
  for (let attempt = 0; attempt < 3; attempt += 1) {
    const sent = await page.evaluate(`(() => {
      const node = document.querySelector(${JSON.stringify(form)});
      const input = node?.querySelector(${JSON.stringify(field)});
      if (!node || !input) return { ok: false, reason: "submit control absent" };
      const proto = input instanceof HTMLTextAreaElement
        ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
      const descriptor = Object.getOwnPropertyDescriptor(proto, "value");
      if (descriptor?.set) descriptor.set.call(input, ${JSON.stringify(text)});
      else input.value = ${JSON.stringify(text)};
      input.dispatchEvent(new Event("input", { bubbles: true }));
      const button = node.querySelector("[type=submit]");
      if (button) button.click();
      else if (typeof node.requestSubmit === "function") node.requestSubmit();
      else node.dispatchEvent(new SubmitEvent("submit", { bubbles: true, cancelable: true }));
      return { ok: true, value: input.value, had_button: Boolean(button), ready: document.readyState };
    })()`);
    attempts.push({ attempt, ...sent });
    if (!sent.ok) break;
    const deadline = Date.now() + 15000;
    while (Date.now() < deadline) {
      if (current.turns.length > before) return { before, send: sent, attempts };
      await new Promise((resolve) => setTimeout(resolve, 250));
    }
  }
  const state = await page.evaluate(`(() => ({
    ready: document.readyState,
    forms: document.querySelectorAll("form").length,
    scripts: [...document.querySelectorAll("script[src]")].map((item) => item.src.split("/").pop()),
  }))()`);
  throw new Error(`SUBMIT_NOT_ISSUED from ${current.document}: ${json(attempts)} page ${json(state)}`);
}

/** Reads the newest assistant message rendered by a transcript region. */
function readLatestAssistant(scope, textClass) {
  return `(() => {
    const nodes = document.querySelectorAll(${JSON.stringify(`${scope} ${textClass}`)});
    return {
      count: nodes.length,
      text: nodes.length ? nodes[nodes.length - 1].textContent : "",
    };
  })()`;
}

async function waitForAssistantText(page, scope, textClass, needle, timeoutMs = 30000) {
  const condition = needle === null
    ? "Boolean(last)"
    : `Boolean(last && last.textContent.includes(${JSON.stringify(needle)}))`;
  try {
    await page.waitFor(
      `(() => {
        const nodes = document.querySelectorAll(${JSON.stringify(`${scope} ${textClass}`)});
        const last = nodes[nodes.length - 1];
        return ${condition};
      })()`,
      `assistant text ${needle ? `containing "${needle}"` : ""} in ${scope}`,
      timeoutMs,
    );
  } catch (error) {
    // The page not showing what was asked of it is an observation about the surface, not a broken
    // driver, so it is recorded as a scenario red and the remaining surfaces still get measured.
    throw new Error(`ASSERTION_FAILED: ${String(error instanceof Error ? error.message : error)}`);
  }
}

/** Waits for the browser to finish reporting the turn it already issued. */
async function waitTurn(current, from, timeoutMs = 20000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    if (current.turns.length > from) return lastTurn(current, from);
    await new Promise((resolve) => setTimeout(resolve, 200));
  }
  throw new Error(`ASSERTION_FAILED: no turn response captured on ${current.document}`);
}

/**
 * Rendered conversation text that stands in for an answer instead of being one.
 * The composer's own `placeholder` attribute is deliberate instructional copy, so only message
 * bodies are scanned.
 */
const PLACEHOLDER_PATTERN = "lorem ipsum|\\bTODO\\b|\\bFIXME\\b|placeholder|coming soon|not implemented|\\bXXX\\b";
function readPlaceholders(scope, textClass) {
  return `(() => {
    const pattern = new RegExp(${JSON.stringify(PLACEHOLDER_PATTERN)}, "i");
    return [...document.querySelectorAll(${JSON.stringify(`${scope} ${textClass}`)})]
      .map((node) => node.textContent)
      .filter((text) => pattern.test(text)).slice(0, 3);
  })()`;
}

/**
 * Evidence cells the report would print as a measurement behind which there is none: a turn that
 * claims an executed read yet carries no kind, tool or record status.
 */
function placeholderCells() {
  const rows = [];
  for (const item of surfaces) {
    for (const turn of item.turns) {
      if (turn.kind !== "answer" && turn.recorded_result !== true) continue;
      for (const field of ["kind", "proposal_tool", "proposal_status"]) {
        if (turn[field] === null || turn[field] === undefined || turn[field] === "") {
          rows.push({ surface: item.document, message: String(turn.message).slice(0, 40), field });
        }
      }
    }
  }
  return rows;
}

/** A read-only look at the store the live server is writing to. */
function readStore(database) {
  const script = [
    "import json,sqlite3,sys",
    "db=sys.argv[-1].replace('\\\\','/')",
    "con=sqlite3.connect('file:%s?mode=ro'%db,uri=True,timeout=15)",
    "CITE=('rules_version','writes','contract_version','candidate_domains','node_count',"
      + "'candidate_count','task_count','read_back','truncated')",
    "def cite(raw):",
    "    if raw is None: return None",
    "    doc=json.loads(raw)",
    "    out={key:doc.get(key) for key in CITE if key in doc}",
    "    out['_result_bytes']=len(raw)",
    "    out['_top_level_keys']=len(doc)",
    "    return out",
    "props=[{'proposal_id':r[0],'status':r[1],'tool_name':json.loads(r[2]).get('tool_name'),"
      + "'action':json.loads(r[2]).get('action'),'requested_by':json.loads(r[2]).get('requested_by'),"
      + "'requires_human_approval':json.loads(r[2]).get('requires_human_approval'),"
      + "'has_result':r[3] is not None,'citable':cite(r[3])} for r in con.execute("
      + "'select proposal_id,status,proposal_json,result_json from ai_action_proposals')]",
    "events=[{'event_type':r[0],'proposal_id':r[1]} for r in con.execute("
      + "'select event_type,proposal_id from ai_action_audit_events')]",
    "print(json.dumps({'proposals':props,'audit_events':events},ensure_ascii=False))",
  ].join("\n");
  const result = spawnSync("py", ["-3.13", "-c", script, database], { encoding: "utf-8" });
  if (result.status !== 0) {
    throw new Error(`STORE_READ_FAILED: ${String(result.stderr ?? "").slice(0, 300)}`);
  }
  return JSON.parse(result.stdout.trim().split("\n").pop());
}

async function oracle(baseUrl, role) {
  const response = await fetch(`${baseUrl}/preview/login`, {
    method: "POST",
    body: new URLSearchParams({ role, next: "/app" }),
    redirect: "manual",
  });
  const cookies = typeof response.headers.getSetCookie === "function"
    ? response.headers.getSetCookie()
    : [];
  const cookie = cookies.map((item) => item.split(";")[0]).join("; ");
  if (!cookie) throw new Error(`ORACLE_LOGIN_FAILED: no cookie for ${role} (status ${response.status})`);
  const send = async (method, path, body) => {
    const res = await fetch(`${baseUrl}${path}`, {
      method,
      headers: { "Content-Type": "application/json", cookie },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    const text = await res.text();
    let json = null;
    try {
      json = JSON.parse(text);
    } catch {
      json = null;
    }
    return { status: res.status, json, text };
  };
  return { role, cookie, get: (path) => send("GET", path), post: (path, body) => send("POST", path, body) };
}

const TURN_PATH = `/api/projects/${PROJECT_ID}/ai/assistant/turn`;

function json(value) {
  return JSON.stringify(value);
}

/* ------------------------------------------------------------- phase A: native path */

async function runEnabledPhase() {
  process.env.CUBI_AI_ENABLED = "true";
  const runtime = await startManagedRuntime({ reset: true });
  teardowns.push(async () => runtime.stop());
  log(`runtime ${runtime.baseUrl} (database ${runtime.database})`);
  const chrome = await launchChrome();
  teardowns.push(async () => chrome.stop());
  const page = new Page(chrome.cdp);
  await page.initialize();
  page.cdp.on("Runtime.exceptionThrown", (params) => {
    exceptions.push(params.exceptionDetails?.exception?.description ?? params.exceptionDetails?.text);
  });
  page.cdp.on("Runtime.consoleAPICalled", (params) => {
    if (params.type !== "error") return;
    consoleErrors.push((params.args ?? [])
      .map((arg) => arg.value ?? arg.description ?? arg.type).join(" "));
  });
  page.cdp.on("Network.responseReceived", (params) => {
    const url = params.response?.url ?? "";
    if (url.includes("/api/") && (params.response?.status ?? 0) >= 500) {
      apiFailures.push({ status: params.response.status, url });
    }
  });
  watchTurns(page.cdp);

  const planner = await oracle(runtime.baseUrl, "planner");
  const viewer = await oracle(runtime.baseUrl, "viewer");
  const health0 = await (await fetch(`${runtime.baseUrl}/preview/health`)).json();
  const wbs0 = await planner.get(`/api/projects/${PROJECT_ID}/p6/wbs`);
  const risks0 = await planner.get(`/api/projects/${PROJECT_ID}/risks`);
  const store0 = readStore(runtime.database);
  // From here on the driver may only ask for tools this composition really registered.
  liveToolNames = health0.assistant?.available_tools ?? null;

  try {
    // ------------------------------------------------------------ S0 the composition itself
    const composition = surface({
      id: "S0", name: "preview composition", document: "/preview/health",
      bundle: "server", affordance: "health.assistant", owner: "src/construction_pm/preview/runtime.py",
    });
    await useSurface(page, composition);
    await scenario(composition, "S0-COMPOSED", "the health block reports the turn surface the routes really hold", async () => {
      const assistant = health0.assistant ?? {};
      const bundle = await (await fetch(`${runtime.baseUrl}/dist/ai-workbench-entry.bundle.js`)).text();
      expect(
        assistant.turn_surface_composed === true && assistant.actions_enabled === true,
        `health says ${json(assistant).slice(0, 200)}`,
        "S0-COMPOSED",
      );
      for (const tool of ["risk.identify", "risk.register_read", "team.task_read", "wbs.tree", "activity.create"]) {
        expect(
          (assistant.available_tools ?? []).includes(tool),
          `${tool} absent from ${json(assistant.available_tools ?? []).slice(0, 200)}`,
          "S0-COMPOSED",
        );
      }
      // Without this, a browser pass could only prove a stale artifact still answers.
      expect(
        bundle.includes("answered from the project's own data"),
        "the served workbench bundle predates the executed-read notice",
        "S0-COMPOSED",
      );
      return {
        turn_surface_composed: assistant.turn_surface_composed,
        actions_enabled: assistant.actions_enabled,
        provider_environment_complete: assistant.provider_environment_complete,
        available_tool_count: (assistant.available_tools ?? []).length,
        bundle_carries_notice: true,
        bundle_bytes: bundle.length,
      };
    });
    composition.verdict = "ANSWERED";

    // ------------------------------------------------------------ S1 /ai-workbench
    const workbench = surface({
      id: "S1", name: "AI workbench", document: "/ai-workbench",
      bundle: "ai-workbench-entry.bundle.js", affordance: "#aiw-command-form -> #aiw-transcript",
      owner: "src/workbench/mount.ts",
    });
    await useSurface(page, workbench);
    await page.navigate(
      `${runtime.baseUrl}/ai-workbench?project=${PROJECT_ID}&lang=en`,
      'form[action="/preview/login"]',
      "workbench sign-in gate",
      `${runtime.baseUrl}/login`,
    );
    await page.click('button[name="role"][value="planner"]');
    await page.waitFor(
      `location.pathname === "/ai-workbench" && Boolean(document.querySelector("#aiw-command-form"))`,
      "workbench command form",
      30000,
    );
    await page.waitForSelector("#aiw-transcript", "workbench transcript region");

    await scenario(workbench, "S1-EMPTY", "an empty conversation renders no assistant claim", async () => {
      const view = await page.evaluate(`(() => ({
        assistant: document.querySelectorAll('#aiw-transcript [data-chat-role="assistant"]').length,
        user: document.querySelectorAll('#aiw-transcript [data-chat-role="user"]').length,
        notice: document.querySelector("#aiw-transcript .aiw-chat-notice")?.textContent ?? "",
      }))()`);
      expect(
        view.assistant === 0 && view.notice === "",
        `precondition broken, the transcript already claims something: ${json(view)}`,
        "S1-EMPTY",
      );
      return view;
    });

    await scenario(workbench, "S1-RISK", "the risk capability answers a structured read in the browser", async () => {
      const { before } = await ask(page, workbench,
        { form: "#aiw-command-form", field: "#aiw-command-input" }, "/risk.identify {}");
      await waitForAssistantText(page, "#aiw-transcript", '[data-chat-role="assistant"] .aiw-chat-text', "risk.identify");
      const view = await page.evaluate(readLatestAssistant(
        "#aiw-transcript", '[data-chat-role="assistant"] .aiw-chat-text',
      ));
      const notice = await page.evaluate(`document.querySelector("#aiw-transcript .aiw-chat-notice")?.textContent ?? ""`);
      const controls = await page.evaluate(`(() => ({
        review: document.querySelectorAll("#aiw-transcript .aiw-chat-review").length,
        decide: document.querySelectorAll('#aiw-transcript [data-workbench="decide-proposal"]').length,
        execute: document.querySelectorAll('#aiw-transcript [data-workbench="execute-proposal"]').length,
        proposal_id: document.querySelectorAll("#aiw-transcript .aiw-chat-proposal-id").length,
      }))()`);
      const planBlocks = await page.evaluate(`document.querySelectorAll("#aiw-plan-region .aiw-plan-block").length`);
      const turn = lastTurn(workbench, before);
      expect(view.text === turn?.reply,
        `the page rendered something other than the reply the server sent: dom ${json(view.text.slice(0, 120))} reply ${json(String(turn?.reply ?? "").slice(0, 120))}`,
        "S1-RISK");
      expect(view.text.length === turn?.reply_chars,
        `the page rendered ${view.text.length} chars for a ${turn?.reply_chars}-char reply`, "S1-RISK");
      expect(/"contract_version":"ai-risk-identification\.v1"/.test(view.text),
        `the answer must name the contract it measured under: ${view.text.slice(0, 200)}`, "S1-RISK");
      expect(/"candidate_domains":\["schedule","cost","resource","quality"\]/.test(view.text),
        `the answer must name the domains it examined: ${view.text.slice(0, 200)}`, "S1-RISK");
      // The citable payload is longer than any single reply, so the clip marker is what tells a
      // reader the measurement continues past the rendered text; the stored result carries the rest.
      expect((turn?.reply_chars ?? 0) >= REPLY_LIMIT ? view.text.endsWith("...") : !view.text.endsWith("..."),
        `the ${turn?.reply_chars}-char reply neither fits the ${REPLY_LIMIT}-limit nor shows it was clipped: ${json(view.text.slice(-24))}`,
        "S1-RISK");
      expect(!/stored a proposal/i.test(notice),
        `an executed read must not be described as awaiting approval: ${notice}`, "S1-RISK");
      expect(/answered from the project's own data/.test(notice),
        `the panel must say where the answer came from: ${notice}`, "S1-RISK");
      expect(turn?.kind === "answer" && turn?.http_status === 200 && turn?.contract_version === TURN_CONTRACT,
        `the turn request did not answer: ${json(turn)}`, "S1-RISK");
      expect(turn?.proposal_status === "executed" && turn?.recorded_result === true,
        `the read was not executed and recorded server-side: ${json(turn)}`, "S1-RISK");
      expect(controls.review === 0 && controls.decide === 0 && controls.execute === 0,
        `a read must not offer a decision control: ${json(controls)}`, "S1-RISK");
      expect(planBlocks === 0, `the canonical answer must not also show a fallback plan: ${planBlocks}`, "S1-RISK");
      const placeholders = await page.evaluate(readPlaceholders(
        "#aiw-transcript", '[data-chat-role="assistant"] .aiw-chat-text',
      ));
      expect(placeholders.length === 0,
        `the transcript rendered stand-in text instead of an answer: ${json(placeholders)}`, "S1-RISK");
      await capture(page, workbench, "s1-workbench-risk-answer");
      return {
        sources: ["dom", "http", "panel"],
        turn,
        notice,
        reply_limit: REPLY_LIMIT,
        transcript_messages: view.count,
        placeholder_messages: placeholders.length,
        answer_head: view.text.slice(0, 240),
        answer_tail: view.text.slice(-24),
        candidate_count: (view.text.match(/"candidate_count":(\d+)/) ?? [])[1] ?? null,
        observed_fact_count: (view.text.match(/"observed_fact_count":(\d+)/) ?? [])[1] ?? null,
        decision_controls: controls,
      };
    });

    await scenario(workbench, "S1-FIDELITY", "the numbers in the answer are the project's own numbers", async () => {
      const { before } = await ask(page, workbench,
        { form: "#aiw-command-form", field: "#aiw-command-input" }, "/wbs.tree {}");
      await waitForAssistantText(page, "#aiw-transcript", '[data-chat-role="assistant"] .aiw-chat-text', "wbs.tree");
      const view = await page.evaluate(readLatestAssistant(
        "#aiw-transcript", '[data-chat-role="assistant"] .aiw-chat-text',
      ));
      const turn = lastTurn(workbench, before);
      const domNodes = Number((view.text.match(/"node_count":(\d+)/) ?? [])[1] ?? NaN);
      const restNodes = Array.isArray(wbs0.json?.wbs_nodes) ? wbs0.json.wbs_nodes.length : null;
      expect(Number.isInteger(domNodes) && domNodes > 0,
        `the assistant reported no WBS nodes: ${view.text.slice(0, 160)}`, "S1-FIDELITY");
      expect(domNodes === restNodes,
        `the assistant said ${domNodes} nodes, the WBS service says ${restNodes}`, "S1-FIDELITY");
      expect(turn?.kind === "answer" && turn?.proposal_tool === "wbs.tree",
        `turn mismatch: ${json(turn)}`, "S1-FIDELITY");
      return {
        sources: ["dom", "http", "rest"],
        assistant_node_count: domNodes,
        rest_node_count: restNodes,
        register_risk_count_rest: Array.isArray(risks0.json?.risks) ? risks0.json.risks.length : null,
        risks_http: risks0.status,
        turn,
      };
    });

    await scenario(workbench, "S1-TEAM", "the team capability answers from the same register the panel uses", async () => {
      const { before } = await ask(page, workbench,
        { form: "#aiw-command-form", field: "#aiw-command-input" }, '/team.task_read {"limit": 3}');
      await waitForAssistantText(page, "#aiw-transcript", '[data-chat-role="assistant"] .aiw-chat-text', "team.task_read");
      const view = await page.evaluate(readLatestAssistant(
        "#aiw-transcript", '[data-chat-role="assistant"] .aiw-chat-text',
      ));
      const turn = lastTurn(workbench, before);
      expect(/"rules_version":"coordinate-team-tasks-rules-v1"/.test(view.text),
        `the task answer must cite its published rules: ${view.text.slice(0, 200)}`, "S1-TEAM");
      expect(/TEAM-B1/.test(view.text),
        `the answer must carry the derivation it used: ${view.text.slice(0, 200)}`, "S1-TEAM");
      expect(turn?.kind === "answer" && turn?.proposal_tool === "team.task_read",
        `turn mismatch: ${json(turn)}`, "S1-TEAM");
      return { turn, task_count: (view.text.match(/"task_count":(\d+)/) ?? [])[1] ?? null,
        answer_head: view.text.slice(0, 240) };
    });

    await scenario(workbench, "S1-PROPOSAL", "a command that changes the project is stored, not executed", async () => {
      const wbsId = wbs0.json?.wbs_nodes?.[0]?.wbs?.wbs_id ?? wbs0.json?.wbs_nodes?.[0]?.wbs_id;
      assert(wbsId, `S1-FIDELITY precondition: no WBS node in ${json(wbs0.json).slice(0, 200)}`);
      const command = `/activity.create ${json({
        activity_id: "A9-WITNESS-1",
        name: "Assistant browser witness activity",
        duration_value: 5,
        duration_unit: "working-day",
        wbs_id: String(wbsId),
      })}`;
      const { before } = await ask(page, workbench,
        { form: "#aiw-command-form", field: "#aiw-command-input" }, command);
      await waitForAssistantText(page, "#aiw-transcript", '[data-chat-role="assistant"] .aiw-chat-text',
        "activity.create");
      const view = await page.evaluate(readLatestAssistant(
        "#aiw-transcript", '[data-chat-role="assistant"] .aiw-chat-text',
      ));
      const notice = await page.evaluate(`document.querySelector("#aiw-transcript .aiw-chat-notice")?.textContent ?? ""`);
      const controls = await page.evaluate(`(() => ({
        review: document.querySelectorAll("#aiw-transcript .aiw-chat-review").length,
        proposal_id: document.querySelector("#aiw-transcript .aiw-chat-proposal-id")?.textContent ?? "",
      }))()`);
      const turn = lastTurn(workbench, before);
      expect(turn?.kind === "action_proposal" && turn?.proposal_status === "proposed",
        `a mutation must come back as a pending proposal: ${json(turn)}`, "S1-PROPOSAL");
      expect(turn?.requires_human_approval === true && turn?.recorded_result === false,
        `the mutation must be unexecuted: ${json(turn)}`, "S1-PROPOSAL");
      expect(/stored a proposal/i.test(notice),
        `the panel must describe a pending proposal: ${notice}`, "S1-PROPOSAL");
      expect(controls.review === 1 && controls.proposal_id === turn?.proposal_id,
        `the pending proposal must be reachable for review: ${json(controls)}`, "S1-PROPOSAL");
      // The paired notice is what makes the executed-read assertion above meaningful.
      await capture(page, workbench, "s1-workbench-pending-proposal");
      const healthNow = await (await fetch(`${runtime.baseUrl}/preview/health`)).json();
      expect(healthNow.activity_count === health0.activity_count,
        `a stored proposal changed activities: ${health0.activity_count} -> ${healthNow.activity_count}`,
        "S1-PROPOSAL");
      return {
        sources: ["dom", "http", "health"],
        turn, notice, review_controls: controls.review, proposal_id: controls.proposal_id,
        activity_count_unchanged: healthNow.activity_count === health0.activity_count,
      };
    });

    await scenario(workbench, "S1-UNKNOWN", "an unknown command clarifies and records nothing", async () => {
      const { before } = await ask(page, workbench,
        { form: "#aiw-command-form", field: "#aiw-command-input", expectRefusal: true },
        "/no.such.tool {}");
      await waitForAssistantText(page, "#aiw-transcript", '[data-chat-role="assistant"] .aiw-chat-text',
        "Unknown command");
      const turn = lastTurn(workbench, before);
      expect(turn?.kind === "clarification" && turn?.proposal_id == null,
        `an unknown command must create no record: ${json(turn)}`, "S1-UNKNOWN");
      const list = await planner.get(`/api/projects/${PROJECT_ID}/ai/actions/proposals`);
      const ids = (list.json?.proposals ?? []).map((item) => item.proposal_id);
      expect(!ids.includes(turn?.proposal_id), "unknown command was persisted", "S1-UNKNOWN");
      const planBlocks = await page.evaluate(`document.querySelectorAll("#aiw-plan-region .aiw-plan-block").length`);
      expect(planBlocks === 0, `a clarification must not fabricate a plan: ${planBlocks}`, "S1-UNKNOWN");
      return { turn, http: list.status, proposal_count: ids.length, plan_blocks: planBlocks };
    });

    await scenario(workbench, "S1-FREEFORM", "a free-form sentence names the supported format instead of guessing", async () => {
      const { before } = await ask(page, workbench,
        { form: "#aiw-command-form", field: "#aiw-command-input", expectRefusal: true },
        "Which activity is most likely to delay handover?");
      await waitForAssistantText(page, "#aiw-transcript", '[data-chat-role="assistant"] .aiw-chat-text', null);
      const view = await page.evaluate(readLatestAssistant(
        "#aiw-transcript", '[data-chat-role="assistant"] .aiw-chat-text',
      ));
      const turn = lastTurn(workbench, before);
      expect(turn?.kind === "clarification",
        `a free-form sentence must not be presented as a measurement: ${json(turn)}`, "S1-FREEFORM");
      expect(/structured command/.test(view.text),
        `the reply must name the format it supports: ${view.text.slice(0, 160)}`, "S1-FREEFORM");
      return { turn, reply_head: view.text.slice(0, 200) };
    });

    await scenario(workbench, "S1-STALE", "a stale revision is refused with its own code", async () => {
      const context = await planner.get(`/api/projects/${PROJECT_ID}`);
      const revision = context.json?.project?.revision ?? context.json?.revision ?? null;
      const response = await planner.post(TURN_PATH, {
        message: "/risk.register_read {}", language: "en", expected_revision: (revision ?? 0) + 5,
      });
      expect(response.status === 409 && response.json?.code === "AI_ASSISTANT_STALE_REVISION",
        `stale revision answered ${response.status} ${json(response.json).slice(0, 160)}`, "S1-STALE");
      return { http: response.status, code: response.json?.code, current_revision: revision };
    });

    await scenario(workbench, "S1-PERSIAN", "the same native answer renders in the Persian document", async () => {
      const fa = surface({
        id: "S1-FA", name: "AI workbench (fa)", document: "/ai-workbench?lang=fa",
        bundle: "ai-workbench-entry.bundle.js", affordance: "#aiw-command-form",
        owner: "src/workbench/mount.ts",
      });
      await useSurface(page, fa);
      await page.navigate(`${runtime.baseUrl}/ai-workbench?project=${PROJECT_ID}&lang=fa`,
        "#aiw-command-form", "workbench in Persian");
      const { before } = await ask(page, fa,
        { form: "#aiw-command-form", field: "#aiw-command-input" },
        '/team.briefing_prepare {"mode": "standup"}');
      const turn = await waitTurn(fa, before);
      expect(turn?.http_status === 200,
        `the Persian briefing turn was refused: ${json(turn)}`, "S1-PERSIAN");
      expect(turn?.kind === "answer", `the Persian turn did not answer: ${json(turn)}`, "S1-PERSIAN");
      await waitForAssistantText(page, "#aiw-transcript", '[data-chat-role="assistant"] .aiw-chat-text',
        "team.briefing_prepare");
      const view = await page.evaluate(`(() => {
        const nodes = document.querySelectorAll('#aiw-transcript [data-chat-role="assistant"] .aiw-chat-text');
        return {
          text: nodes.length ? nodes[nodes.length - 1].textContent : "",
          lang: document.documentElement.getAttribute("lang"),
          dir: document.documentElement.getAttribute("dir") ?? getComputedStyle(document.body).direction,
          author: document.querySelector('#aiw-transcript [data-chat-role="assistant"] .aiw-chat-author')?.textContent ?? "",
        };
      })()`);
      expect(view.text === turn?.reply && view.text.startsWith("team.briefing_prepare:"),
        `the Persian answer is not the briefing the tool returned: ${json(view.text.slice(0, 200))}`, "S1-PERSIAN");
      expect(view.lang === "fa" && view.dir === "rtl",
        `the document is ${view.lang}/${view.dir}, not fa/rtl`, "S1-PERSIAN");
      expect(view.author.length > 0 && view.author !== "Assistant",
        `the assistant author was not translated: ${view.author}`, "S1-PERSIAN");
      const placeholders = await page.evaluate(readPlaceholders(
        "#aiw-transcript", '[data-chat-role="assistant"] .aiw-chat-text',
      ));
      expect(placeholders.length === 0,
        `the Persian transcript rendered stand-in text: ${json(placeholders)}`, "S1-PERSIAN");
      await capture(page, fa, "s1f-workbench-fa-briefing");
      fa.verdict = "ANSWERED";
      return { lang: view.lang, dir: view.dir, author: view.author, turn,
        placeholder_messages: placeholders.length,
        answer_head: view.text.slice(0, 220) };
    });

    await scenario(workbench, "S1-STORE", "the server recorded every turn, attributed and mutation-free", async () => {
      const store = readStore(runtime.database);
      const newProposals = store.proposals.slice(store0.proposals.length);
      const byTool = new Map(newProposals.map((item) => [item.tool_name, item]));
      for (const tool of ["risk.identify", "wbs.tree", "team.task_read", "team.briefing_prepare"]) {
        const record = byTool.get(tool);
        expect(record && record.status === "executed" && record.action === "read"
          && record.has_result === true,
        `${tool} server record: ${json(record)}`, "S1-STORE");
        expect(record.requires_human_approval === false, `${tool} claims an approval gate`, "S1-STORE");
        expect(typeof record.requested_by === "string" && record.requested_by.length > 0,
          `${tool} was recorded without an actor`, "S1-STORE");
      }
      const pending = byTool.get("activity.create");
      expect(pending && pending.status === "proposed" && pending.has_result === false,
        `activity.create server record: ${json(pending)}`, "S1-STORE");
      // Whatever the reply clipped, the stored result still carries: an executed read is citable
      // because it names the rules and contract it measured under, and that it wrote nothing.
      const citableOf = (tool) => byTool.get(tool)?.citable ?? null;
      const risk = citableOf("risk.identify");
      expect(risk?.rules_version === "identify-project-risks-rules-v1"
        && risk?.writes === "none"
        && risk?.contract_version === "ai-risk-identification.v1"
        && risk?.read_back?.register_unchanged === true
        && json(risk?.candidate_domains) === json(["schedule", "cost", "resource", "quality"]),
      `the stored risk answer is not citable: ${json(risk)}`, "S1-STORE");
      for (const tool of ["team.task_read", "team.briefing_prepare"]) {
        const record = citableOf(tool);
        expect(typeof record?.rules_version === "string" && /-rules-v\d+$/.test(record.rules_version)
          && record.writes === "none",
        `${tool} stored no rules version or write declaration: ${json(record)}`, "S1-STORE");
      }
      const tree = citableOf("wbs.tree");
      expect(Number.isInteger(tree?.node_count) && tree.node_count > 0 && tree._result_bytes > 0,
        `the stored WBS read has no measurable payload: ${json(tree)}`, "S1-STORE");
      expect(pending.citable === null,
        `a proposal awaiting a decision cannot carry a result: ${json(pending.citable)}`, "S1-STORE");
      const newEvents = store.audit_events.slice(store0.audit_events.length);
      const types = [...new Set(newEvents.map((item) => item.event_type))];
      expect(types.some((type) => type === "assistant_turn_requested"),
        `the turn was never audited: ${json(types)}`, "S1-STORE");
      expect(!types.some((type) => /executed|approved/.test(type) && !/proposal/.test(type))
        || pending != null,
      `mutation audit without a pending proposal: ${json(types)}`, "S1-STORE");
      return {
        sources: ["store", "http"],
        proposals_recorded: newProposals.length,
        citable_rules_versions: Object.fromEntries(
          [...byTool].map(([tool, item]) => [tool, item.citable?.rules_version ?? null]),
        ),
        stored_result_bytes: Object.fromEntries(
          [...byTool].map(([tool, item]) => [tool, item.citable?._result_bytes ?? 0]),
        ),
        proposal_statuses: Object.fromEntries([...byTool].map(([tool, item]) => [tool, item.status])),
        audit_event_types: types,
        audit_events_recorded: newEvents.length,
      };
    });

    // ------------------------------------------------------------ S2 /app workspace
    const workspace = surface({
      id: "S2", name: "workspace chat panel", document: "/app",
      bundle: "main.bundle.js", affordance: "#cp-ai-assistant-chat / #cp-ai-action-panel",
      owner: "src/ai-assistant-chat.ts",
    });
    await useSurface(page, workspace);
    await page.navigate(`${runtime.baseUrl}/app`, "[data-desktop-shell]", "workspace shell");
    // The panel's wording is asserted in English below; the workspace default locale is the
    // user's stored choice, so the driver pins it through the control a user would use.
    await pinWorkspaceLanguage(page, "en");
    await page.waitFor(`Boolean(document.querySelector('[data-project-id="${PROJECT_ID}"]'))`,
      "project register after login", 30000);
    await page.evaluate(`(() => {
      const row = document.querySelector('[data-project-id="${PROJECT_ID}"]');
      row?.click();
      return Boolean(row);
    })()`);
    await page.waitFor(`Boolean(document.querySelector("#cp-ai-assistant-chat"))`,
      "workspace assistant panel mounted", 30000);

    await scenario(workspace, "S2-MOUNT", "the rail opens the chat panel and the actions panel together", async () => {
      const rail = await page.evaluate(`(() => {
        const button = document.querySelector('[data-rail-action="assistant"]');
        return { present: Boolean(button), pressed: button?.getAttribute("aria-expanded") ?? null };
      })()`);
      expect(rail.present, "the assistant rail button is absent", "S2-MOUNT");
      await page.click('[data-rail-action="assistant"]');
      const view = await page.evaluate(`(() => {
        const chat = document.querySelector("#cp-ai-assistant-chat");
        const button = document.querySelector('[data-rail-action="assistant"]');
        return {
          open: chat?.open ?? false,
          pressed: button?.getAttribute("aria-expanded") ?? null,
          input: Boolean(chat?.querySelector(".cp-ai-chat-input")),
          form: Boolean(chat?.querySelector(".cp-ai-chat-form")),
          transcript_role: chat?.querySelector(".cp-ai-chat-transcript")?.getAttribute("role") ?? null,
          empty_text: chat?.querySelector(".cp-ai-chat-empty")?.textContent ?? "",
          actions_panel: Boolean(document.querySelector("#cp-ai-action-panel")),
        };
      })()`);
      expect(view.open && view.pressed === "true",
        `the rail does not mirror the panel: ${json(view)}`, "S2-MOUNT");
      expect(view.form && view.input && view.transcript_role === "log",
        `panel affordances incomplete: ${json(view)}`, "S2-MOUNT");
      expect(view.empty_text.length > 0 && view.actions_panel,
        `the empty transcript or the actions panel is missing: ${json(view)}`, "S2-MOUNT");
      return view;
    });

    await scenario(workspace, "S2-ANSWER", "the workspace panel answers a read and says the record is not pending", async () => {
      const { before } = await ask(page, workspace,
        { form: ".cp-ai-chat-form", field: ".cp-ai-chat-input" }, "/risk.register_read {}");
      await waitForAssistantText(page, "#cp-ai-assistant-chat",
        ".cp-ai-chat-message-assistant .cp-ai-chat-text", "risk.register_read");
      const view = await page.evaluate(`(() => {
        const chat = document.querySelector("#cp-ai-assistant-chat");
        const texts = chat.querySelectorAll(".cp-ai-chat-message-assistant .cp-ai-chat-text");
        const notice = chat.querySelector(".cp-ai-chat-notice");
        const status = chat.querySelector(".cp-ai-chat-status");
        return {
          text: texts.length ? texts[texts.length - 1].textContent : "",
          assistant_messages: texts.length,
          notice: notice?.textContent ?? "",
          status: status?.textContent ?? "",
          status_kind: status?.dataset?.kind ?? "",
          form_dir: chat.getAttribute("dir"),
        };
      })()`);
      const turn = lastTurn(workspace, before);
      expect(turn?.kind === "answer" && turn?.proposal_status === "executed",
        `workspace turn did not execute a read: ${json(turn)}`, "S2-ANSWER");
      expect(/A read-only measurement was taken and recorded/.test(view.notice),
        `the panel must state the read changed nothing: ${view.notice}`, "S2-ANSWER");
      expect(view.notice.includes(`ID: ${turn?.proposal_id}`),
        `the recorded read must be cited by its server id: ${view.notice}`, "S2-ANSWER");
      expect(view.status_kind === "success" && view.status.length === 0,
        `a successful read must not raise a status line: ${json(view).slice(0, 160)}`, "S2-ANSWER");
      const placeholders = await page.evaluate(readPlaceholders(
        "#cp-ai-assistant-chat", ".cp-ai-chat-message-assistant .cp-ai-chat-text",
      ));
      expect(placeholders.length === 0,
        `the workspace transcript rendered stand-in text: ${json(placeholders)}`, "S2-ANSWER");
      await capture(page, workspace, "s2-workspace-assistant-answer");
      return { sources: ["dom", "http"], turn, notice: view.notice,
        placeholder_messages: placeholders.length,
        answer_head: view.text.slice(0, 240), register_count:
          (view.text.match(/"risk_count":(\d+)/) ?? [])[1] ?? null };
    });

    await scenario(workspace, "S2-PROPOSALS", "the actions panel lists the executed read without an approve control", async () => {
      await page.click('[data-rail-action="assistant"]');
      const railState = await page.evaluate(`(() => ({
        chat_open: document.querySelector("#cp-ai-assistant-chat")?.open ?? null,
        pressed: document.querySelector('[data-rail-action="assistant"]')?.getAttribute("aria-expanded") ?? null,
      }))()`);
      expect(railState.chat_open === false && railState.pressed === "false",
        `the rail does not close the panel: ${json(railState)}`, "S2-PROPOSALS");
      await page.click('[data-rail-action="assistant"]');
      await page.evaluate(`(() => {
        const panel = document.querySelector("#cp-ai-action-panel");
        if (panel) panel.open = true;
        return Boolean(panel);
      })()`);
      await page.waitFor(`(() => {
        const items = document.querySelectorAll("#cp-ai-action-panel .cp-ai-action-list li");
        return items.length > 0;
      })()`, "action panel proposal list", 20000);
      const readTurn = [...workspace.turns].reverse()
        .find((item) => item.proposal_tool === "risk.register_read") ?? null;
      assert(readTurn?.proposal_id, `no recorded read to locate: ${json(workspace.turns).slice(0, 200)}`);
      const createTurn = [...workspace.turns].reverse()
        .find((item) => item.proposal_tool === "activity.create") ?? null;
      const view = await page.evaluate(`(() => {
        const panel = document.querySelector("#cp-ai-action-panel");
        const cards = [...panel.querySelectorAll(".cp-ai-action-list li")];
        const byId = (proposalId) => cards.find((card) => (card.textContent ?? "").includes(proposalId)) ?? null;
        const texts = (card) => card ? {
          heading: card.querySelector("h4")?.textContent ?? "",
          state: card.querySelector(".cp-ai-action-state")?.textContent ?? "",
          buttons: [...card.querySelectorAll("button")].map((b) => b.textContent ?? ""),
        } : null;
        return {
          cards: cards.length,
          read: texts(byId(${JSON.stringify(readTurn.proposal_id)})),
          pending: createTurn?.proposal_id ? texts(byId(createTurn.proposal_id)) : null,
          pending_id: createTurn?.proposal_id ?? null,
        };
      })()`);
      expect(view.read && /read-only measurement/i.test(view.read.state),
        `the recorded read is described as a project change: ${json(view.read)}`, "S2-PROPOSALS");
      expect(!/Activity created successfully/i.test(view.read.state),
        `an executed read claims an activity was created: ${view.read.state}`, "S2-PROPOSALS");
      expect(view.read.buttons.length === 0,
        `an executed read offers a decision control: ${json(view.read.buttons)}`, "S2-PROPOSALS");
      expect(view.read.heading.includes("risk.register_read"),
        `the read card must name the measurement it records: ${view.read.heading}`, "S2-PROPOSALS");
      if (view.pending) {
        expect(/ready for review/i.test(view.pending.state),
          `the pending proposal must be described as awaiting a decision: ${view.pending.state}`, "S2-PROPOSALS");
        expect(view.pending.buttons.some((text) => /approve/i.test(text)),
          `the pending proposal must offer approval: ${json(view.pending.buttons)}`, "S2-PROPOSALS");
      }
      await capture(page, workspace, "s2-workspace-action-panel-records");
      return { ...view, read_id: readTurn.proposal_id, rail_toggles: true };
    });

    await scenario(workspace, "S2-ROLE", "a read-only session can ask but cannot create or inspect records", async () => {
      // The revision comes from the server rather than a literal, so the role check cannot
      // be satisfied by an accidental 409 on a stale number.
      const context = await planner.get(`/api/projects/${PROJECT_ID}`);
      const revision = context.json?.project?.revision ?? context.json?.revision ?? null;
      assert(Number.isInteger(revision), `no project revision to send: ${json(context.json).slice(0, 160)}`);
      const read = await viewer.post(TURN_PATH, {
        message: "/wbs.tree {}", language: "en", expected_revision: revision,
      });
      const create = await viewer.post(TURN_PATH, {
        message: `/activity.create ${json({
          activity_id: "A9-VIEWER", name: "must not be prepared", duration_value: 1,
          duration_unit: "working-day", wbs_id: "wbs-root",
        })}`,
        language: "en",
        expected_revision: revision,
      });
      const list = await viewer.get(`/api/projects/${PROJECT_ID}/ai/actions/proposals`);
      expect(read.status === 200 && read.json?.kind === "answer",
        `a reader was refused the native read: ${read.status} ${json(read.json).slice(0, 160)}`, "S2-ROLE");
      expect(create.status === 200 && create.json?.kind === "clarification"
        && create.json?.proposal == null,
      `a reader was able to create a record: ${create.status} ${json(create.json).slice(0, 160)}`, "S2-ROLE");
      expect(/not allowed/i.test(String(create.json?.message ?? "")),
        `the refusal must name the reason: ${String(create.json?.message).slice(0, 120)}`, "S2-ROLE");
      expect(list.status === 403,
        `proposal payloads were readable without write authority: ${list.status}`, "S2-ROLE");
      return {
        sources: ["http"],
        read: { http: read.status, kind: read.json?.kind },
        create: { http: create.status, kind: create.json?.kind, message_head:
          String(create.json?.message).slice(0, 120) },
        proposals: list.status,
      };
    });

    // ------------------------------------------------------------ S3 /cubi/*
    const enterprise = surface({
      id: "S3", name: "enterprise workbench", document: "/cubi/workspace",
      bundle: "enterprise-entry.bundle.js", affordance: null, owner: "src/enterprise/app.ts",
    });
    await useSurface(page, enterprise);
    await page.navigate(`${runtime.baseUrl}/cubi/workspace`, "body", "enterprise workbench");
    await scenario(enterprise, "S3-SCAN", "the enterprise surface carries no assistant entry point at all", async () => {
      const view = await page.evaluate(`(() => {
        const selectors = ["#aiw-command-form", "#cp-ai-assistant-chat", ".cp-ai-chat-input",
          "#cubi-assistant-launcher", "[data-rail-action=\\"assistant\\"]", "form[data-assistant]"];
        const found = {};
        for (const selector of selectors) found[selector] = document.querySelectorAll(selector).length;
        return {
          path: location.pathname,
          ready: document.readyState,
          shells: document.querySelectorAll("[data-enterprise-shell], [data-desktop-shell]").length,
          scripts: [...document.querySelectorAll("script[src]")].map((node) => node.getAttribute("src")),
          found,
          total: Object.values(found).reduce((sum, n) => sum + n, 0),
        };
      })()`);
      await capture(page, enterprise, "s3-enterprise-no-assistant-affordance");
      expect(view.ready === "complete" && view.path.startsWith("/cubi"),
        `the enterprise document never settled: ${json(view).slice(0, 200)}`, "S3-SCAN");
      // Not a red: an absent affordance is the gap this witness exists to report. The scenario
      // fails only if the scan itself is unreliable (a half-loaded document).
      enterprise.verdict = view.total === 0 ? "MISSING_SURFACE" : "PRESENT";
      return { ...view, verdict: enterprise.verdict };
    });
    if (!enterprise.verdict) enterprise.verdict = "BLOCKED";

    // ------------------------------------------------------------ S4 public launcher
    const landing = surface({
      id: "S4", name: "public launcher", document: "/platform/",
      bundle: "global-assistant-launcher.bundle.js", affordance: "#cubi-assistant-launcher",
      owner: "src/global-assistant-launcher.ts",
    });
    await useSurface(page, landing);
    await page.navigate(`${runtime.baseUrl}/platform/`, "#cubi-assistant-launcher", "public platform page");
    await scenario(landing, "S4-LAUNCHER", "the public launcher is an entry point, not a pretend chat", async () => {
      const before = landing.turns.length;
      await page.click("#cubi-assistant-launcher");
      await page.waitForSelector("#cubi-assistant-popover", "launcher popover");
      const view = await page.evaluate(`(() => {
        const popover = document.querySelector("#cubi-assistant-popover");
        return {
          expanded: document.querySelector("#cubi-assistant-launcher")?.getAttribute("aria-expanded") ?? null,
          link: popover.querySelector("a[href]")?.getAttribute("href") ?? null,
          inputs: popover.querySelectorAll("textarea, input").length,
          buttons: popover.querySelectorAll("button").length,
          text_head: (popover.textContent ?? "").replace(/\\s+/g, " ").trim().slice(0, 160),
        };
      })()`);
      expect(/^\/(app|workbench)/.test(view.link ?? ""), `the launcher links to ${view.link}`, "S4-LAUNCHER");
      expect(view.inputs === 0, `the public launcher must not fake a chat box: ${view.inputs}`, "S4-LAUNCHER");
      expect(landing.turns.length === before, "the public launcher made an assistant turn call", "S4-LAUNCHER");
      await capture(page, landing, "s4-public-launcher");
      landing.verdict = "DESIGNED_WITHOUT_TURN";
      return { ...view, assistant_turn_calls: landing.turns.length - before };
    });
    if (!landing.verdict) landing.verdict = "BLOCKED";
  } finally {
    await drainTeardowns();
  }

  return { health: health0, wbs: wbs0.status, risks: risks0.status, store_before: store0 };
}

/* ------------------------------------------------------ phase B: the honest fallback */

async function runFallbackPhase() {
  delete process.env.CUBI_AI_ENABLED;
  const runtime = await startManagedRuntime({ reset: true });
  teardowns.push(async () => runtime.stop());
  const health = await (await fetch(`${runtime.baseUrl}/preview/health`)).json();
  log(`fallback runtime ${runtime.baseUrl}`);
  const chrome = await launchChrome();
  teardowns.push(async () => chrome.stop());
  const page = new Page(chrome.cdp);
  await page.initialize();
  page.cdp.on("Runtime.exceptionThrown", (params) => {
    exceptions.push(params.exceptionDetails?.exception?.description ?? params.exceptionDetails?.text);
  });
  page.cdp.on("Runtime.consoleAPICalled", (params) => {
    if (params.type !== "error") return;
    consoleErrors.push((params.args ?? [])
      .map((arg) => arg.value ?? arg.description ?? arg.type).join(" "));
  });
  watchTurns(page.cdp);

  try {
    const fallback = surface({
      id: "S5", name: "workbench without the turn surface", document: "/ai-workbench",
      bundle: "ai-workbench-entry.bundle.js", affordance: "#aiw-command-form",
      owner: "src/workbench/mount.ts",
    });
    await useSurface(page, fallback);
    await scenario(fallback, "S5-HEALTH", "the health block does not claim a surface the routes do not hold", async () => {
      expect(health.assistant?.turn_surface_composed === false,
        `health claims ${json(health.assistant).slice(0, 200)}`, "S5-HEALTH");
      return { turn_surface_composed: health.assistant?.turn_surface_composed,
        actions_enabled: health.assistant?.actions_enabled };
    });
    await page.navigate(
      `${runtime.baseUrl}/ai-workbench?project=${PROJECT_ID}&lang=en`,
      'form[action="/preview/login"]',
      "fallback workbench gate",
      `${runtime.baseUrl}/login`,
    );
    await page.click('button[name="role"][value="planner"]');
    await page.waitFor(
      `location.pathname === "/ai-workbench" && Boolean(document.querySelector("#aiw-command-form"))`,
      "fallback command form",
      30000,
    );
    await scenario(fallback, "S5-FALLBACK", "the unmounted surface refuses, and the panel says so out loud", async () => {
      const { before } = await ask(page, fallback,
        { form: "#aiw-command-form", field: "#aiw-command-input" }, "/risk.identify {}");
      await page.waitFor(
        `(() => {
          const notice = document.querySelector("#aiw-transcript .aiw-chat-notice");
          return Boolean(notice && notice.textContent.includes("deterministic command planner"));
        })()`,
        "fallback disclosure",
        30000,
      );
      const view = await page.evaluate(`(() => ({
        notice: document.querySelector("#aiw-transcript .aiw-chat-notice")?.textContent ?? "",
        assistant: document.querySelectorAll('#aiw-transcript [data-chat-role="assistant"] .aiw-chat-text').length,
        plan_blocks: document.querySelectorAll("#aiw-plan-region .aiw-plan-block").length,
        fallback_panel: document.querySelector("#aiw-fallback")?.hidden ?? null,
      }))()`);
      const turn = lastTurn(fallback, before);
      expect(turn?.http_status === 503 && turn?.code === "AI_ASSISTANT_NOT_CONFIGURED",
        `the unmounted surface must refuse: ${json(turn)}`, "S5-FALLBACK");
      expect(view.assistant === 0,
        `no assistant text may be invented for an unread command: ${view.assistant}`, "S5-FALLBACK");
      expect(view.plan_blocks > 0, `the fallback planner never ran: ${json(view)}`, "S5-FALLBACK");
      await capture(page, fallback, "s5-fallback-disclosure");
      return { sources: ["dom", "http"], turn, ...view };
    });
    const failed = fallback.scenarios.filter((item) => item.status === "fail");
    fallback.verdict = failed.length === 0 ? "HONEST_FALLBACK" : "FAIL";

    const workspaceFallback = surface({
      id: "S6", name: "workspace chat without the turn surface", document: "/app",
      bundle: "main.bundle.js", affordance: "#cp-ai-assistant-chat",
      owner: "src/ai-assistant-chat.ts",
    });
    await useSurface(page, workspaceFallback);
    await page.navigate(`${runtime.baseUrl}/app`, "[data-desktop-shell]", "workspace shell (fallback)");
    await pinWorkspaceLanguage(page, "en");
    await page.waitFor(`Boolean(document.querySelector('[data-project-id="${PROJECT_ID}"]'))`,
      "project register", 30000);
    await page.evaluate(`(() => {
      const row = document.querySelector('[data-project-id="${PROJECT_ID}"]');
      row?.click();
      return Boolean(row);
    })()`);
    await page.waitFor(`Boolean(document.querySelector("#cp-ai-assistant-chat"))`,
      "workspace assistant panel", 30000);
    await scenario(workspaceFallback, "S6-REFUSED", "the workspace panel reports unavailability instead of answering", async () => {
      const { before } = await ask(page, workspaceFallback,
        { form: ".cp-ai-chat-form", field: ".cp-ai-chat-input" }, "/risk.register_read {}");
      await page.waitFor(`(() => {
        const status = document.querySelector("#cp-ai-assistant-chat .cp-ai-chat-status");
        return Boolean(status && status.textContent.length > 0);
      })()`, "workspace unavailability status", 30000);
      const view = await page.evaluate(`(() => {
        const chat = document.querySelector("#cp-ai-assistant-chat");
        return {
          status: chat.querySelector(".cp-ai-chat-status")?.textContent ?? "",
          status_kind: chat.querySelector(".cp-ai-chat-status")?.dataset?.kind ?? "",
          assistant: chat.querySelectorAll(".cp-ai-chat-message-assistant").length,
          notice: chat.querySelector(".cp-ai-chat-notice")?.textContent ?? "",
        };
      })()`);
      const turn = lastTurn(workspaceFallback, before);
      expect(turn?.http_status === 503, `the turn was not refused: ${json(turn)}`, "S6-REFUSED");
      expect(view.status_kind === "error" && view.assistant === 0 && view.notice === "",
        `an unavailable assistant must not render an answer: ${json(view)}`, "S6-REFUSED");
      expect(/not configured|temporarily unavailable/i.test(view.status),
        `the status must name the deployment state: ${view.status}`, "S6-REFUSED");
      await capture(page, workspaceFallback, "s6-workspace-unavailable");
      workspaceFallback.verdict = "REFUSED_AS_EXPECTED";
      return { sources: ["dom", "http"], turn, ...view };
    });
  } finally {
    await drainTeardowns();
  }
}

/* ------------------------------------------------------------------------- report */

function writeReport(report) {
  const payload = JSON.stringify(report, null, 2);
  writeFileSync(join(outDir, "assistant-native.json"), payload);
  writeFileSync(join(evidenceDir, `assistant-native-${report.label}.json`), payload);
  const lines = [
    "# Native assistant browser witness - " + report.label,
    "",
    "contract " + report.contract + " - head " + String(report.git_head).slice(0, 9) +
      " - tested " + String(report.tested_code_sha).slice(0, 9) +
      " - plant " + (report.planted ?? "none"),
    "",
    "| surface | document | armed on | bundle | owner | verdict | scenarios | turn calls |",
    "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ...surfaces.map((item) => "| " + item.id + " " + item.document + " | " +
      (item.armed_on ?? "never") + " | " + item.bundle +
      " | " + item.owner + " | " + (item.verdict ?? "UNVERDICTED") +
      " | " + item.scenarios.filter((s) => s.status === "pass").length + "/" + item.scenarios.length +
      " | " + item.turns.length + " |"),
    "",
    "## Scenarios",
    "",
    ...scenarios.map((item) => "- " + item.id + " " + item.status.toUpperCase() + " - " + item.name +
      (item.error ? "\n  - " + item.error : "")),
    "",
    "## Captured assistant turns",
    "",
    "| filed under | issuing document | message | http | kind/code | tool | record status |",
    "| --- | --- | --- | --- | --- | --- | --- |",
    ...surfaces.flatMap((item) => item.turns.map((turn) => "| " + item.document + " | " +
      (turn.origin_document ?? "UNVERIFIED") + " | " +
      String(turn.message).slice(0, 34) + " | " + turn.http_status + " | " +
      (turn.kind ?? turn.code ?? "-") + " | " + (turn.proposal_tool ?? "-") + " | " +
      (turn.proposal_status ?? "-") + " |")),
    "",
    "## Runtime noise",
    "",
    "- driver messages typed: " + commandsChecked.length + ", of which " +
      commandsChecked.filter((item) => item.structured).length +
      " were /command lines held to the shipped schema of " + TOOL_CONTRACT.size +
      " tools in src/construction_pm (" +
      commandsChecked.filter((item) => item.expect_refusal).length + " intended refusals)",
    "- page exceptions: " + exceptions.length,
    "- console errors: " + consoleErrors.length,
    "- assistant turns filed against no surface: " + orphanTurns.length,
    "- assistant turns filed under the wrong document: " + misfiledTurns.length,
    "- assistant turns with no verifiable issuing document: " + unverifiableTurns.length,
    "- evidence cells claiming a read with no measurement behind them: " +
      (report.placeholder_cells ?? []).length +
      ((report.placeholder_cells ?? []).length
        ? " -> " + json(report.placeholder_cells) : ""),
    "- assistant messages carrying stand-in text: " + scenarios
      .reduce((sum, item) => sum + (item.placeholder_messages ?? 0), 0),
    "- 5xx api responses: " + apiFailures.filter((item) => item.status >= 500).length,
    ""
  ];
  writeFileSync(join(evidenceDir, `assistant-native-${report.label}.md`), lines.join("\n"));
  const verdictPath = join(evidenceDir, `verdict-${report.label}.json`);
  const reds = scenarios.filter((item) => item.status === "fail");
  const verdict = {
    verdict: report.status === "passed" ? "PASS" : "FAIL",
    label: report.label,
    contract: report.contract,
    git_head: report.git_head,
    tested_code_sha: report.tested_code_sha,
    planted: report.planted ?? null,
    scenarios_pass: scenarios.filter((item) => item.status === "pass").length,
    scenarios_fail: reds.length,
    surfaces: Object.fromEntries(surfaces.map((item) => [item.id, item.verdict ?? "UNVERDICTED"])),
    exceptions: exceptions.length,
    console_errors: consoleErrors.length,
    orphan_turns: orphanTurns.length,
    misfiled_turns: misfiledTurns.length,
    unverifiable_turns: unverifiableTurns.length,
    placeholder_cells: (report.placeholder_cells ?? []).length,
    stand_in_messages: scenarios.reduce((sum, item) => sum + (item.placeholder_messages ?? 0), 0),
    commands_held_to_schema: commandsChecked.filter((item) => item.structured && !item.expect_refusal).length,
    tools_in_source: TOOL_CONTRACT.size,
    failure: report.failure ?? null,
  };
  writeFileSync(join(outDir, "verdict.json"), JSON.stringify(verdict, null, 2));
  writeFileSync(verdictPath, JSON.stringify(verdict, null, 2));
  return verdict;
}

async function main() {
  const report = {
    contract: "cubi-assistant-native-browser-witness.v1",
    started_at: new Date().toISOString(),
    label,
    assistant_composed: composeAssistant,
    git_head: gitHead(),
    tested_code_sha: process.env.CUBI_TESTED_CODE_SHA || gitHead(),
    project_id: PROJECT_ID,
    turn_contract: TURN_CONTRACT,
    driver_contract: null,
    planted: plant || null,
    evidence_dir: evidenceDir,
    artifacts_dir: outDir,
    bundle_present: existsSync(join(artifactsDir, "..", "dist", "web", "src", "ai-workbench-entry.bundle.js")),
    surfaces,
    scenarios,
    screenshots,
    turn_calls: 0,
    exceptions,
    console_errors: consoleErrors,
    orphan_turns: orphanTurns,
    misfiled_turns: misfiledTurns,
    unverifiable_turns: unverifiableTurns,
    api_failures: apiFailures,
  };
  let failure = null;
  try {
    // One phase per process: the fallback phase must boot its own runtime without the
    // environment flag, and two Chrome plus two server processes do not fit on this host
    // alongside the suite gate. The wrapper runs both labels and joins the evidence.
    report.phase = composeAssistant ? await runEnabledPhase() : await runFallbackPhase();
  } catch (error) {
    failure = String(error instanceof Error ? error.message : error);
    report.failure = failure;
    log(`FATAL: ${failure}`);
    await drainTeardowns();
  }
  report.finished_at = new Date().toISOString();
  // Assembled after the phase: a command is appended as it is typed, so a block built when the
  // report object was created would publish an empty list however many commands the run sent.
  report.driver_contract = {
    tools_in_source: TOOL_CONTRACT.size,
    commands_typed: commandsChecked.length,
    commands_expected_refused: commandsChecked.filter((item) => item.expect_refusal).length,
    commands: commandsChecked.map((item) => ({
      document: item.document, text: item.text.trim(), structured: item.structured,
    })),
  };
  report.turn_calls = surfaces.reduce((sum, item) => sum + item.turns.length, 0);
  const reds = scenarios.filter((item) => item.status === "fail");
  const undictated = surfaces.filter((item) => !item.verdict);
  const placeholderRows = placeholderCells();
  report.placeholder_cells = placeholderRows;
  // An uncaught page exception means the page kept rendering while its own script
  // broke, which is exactly the state a confident DOM would hide. Console errors are
  // reported but not gated: a deliberately refused turn request logs its own 503.
  // A turn bucket is only evidence while it is connected to the document that issued the
  // call, so a misfiled or unattributable capture fails the witness even when the page looks right.
  report.status = !failure && reds.length === 0 && undictated.length === 0
    && orphanTurns.length === 0 && misfiledTurns.length === 0
    && unverifiableTurns.length === 0 && placeholderRows.length === 0
    && exceptions.length === 0 ? "passed" : "failed";
  const verdict = writeReport(report);
  log(`\nsurfaces: ${surfaces.map((item) => `${item.id}=${item.verdict ?? "UNVERDICTED"}`).join(" ")}`);
  log(`turn calls captured: ${report.turn_calls}`);
  log(`scenarios: ${scenarios.length - reds.length} pass / ${reds.length} fail`);
  if (undictated.length) log(`UNVERDICTED SURFACES: ${undictated.map((i) => i.id).join(",")}`);
  if (orphanTurns.length) log(`ORPHAN TURN CAPTURES: ${orphanTurns.length}`);
  if (misfiledTurns.length) {
    log(`MISFILED TURN CAPTURES: ${misfiledTurns.map((item) => item.filed_under + "<>" + item.origin_document).join(" | ")}`);
  }
  if (unverifiableTurns.length) log(`UNVERIFIABLE TURN ORIGINS: ${unverifiableTurns.length}`);
  if (placeholderRows.length) {
    log(`PLACEHOLDER CELLS: ${placeholderRows.map((row) => `${row.surface}:${row.field}`).join(" | ")}`);
  }
  if (exceptions.length) log(`PAGE EXCEPTIONS: ${exceptions.map((item) => String(item).slice(0, 120)).join(" | ")}`);
  log(`page exceptions: ${exceptions.length}, console errors: ${consoleErrors.length}`);
  log(`WITNESS_VERDICT=${verdict.verdict}`);
  if (verdict.verdict !== "PASS") process.exitCode = 1;
  // The wrapper's exit marker is only honest if a leaked child handle cannot park the
  // process after the verdict is on disk, so a live loop is cut short instead of waited on.
  setTimeout(() => process.exit(process.exitCode ?? 0), 5000).unref();
}

await main();
