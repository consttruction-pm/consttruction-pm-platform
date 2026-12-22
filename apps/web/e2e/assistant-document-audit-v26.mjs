#!/usr/bin/env node
/**
 * Served-preview browser witness for the assistant's document-library and audit-history reads -
 * document.search, document.read, document.version (#2615, commit 42503c5ec) and audit.read
 * (#2621, commit feb77b0d2).
 *
 * Why this harness exists: those four tools landed with whole-repo gates, exact-head CI runs and
 * Python suites, and their coverage record stopped at WIRED_READ. Row 86 names that remainder in
 * words - "the assistant document tools (`42503c5ec`, #2615), `audit.read` (`feb77b0d2`, #2621)" -
 * and `grep -rln "document.search" 58bc5f3a6 -- apps/web/e2e` on the landed tree names no harness at
 * all. The one assistant browser pass main carries, apps/web/e2e/assistant-native-witness.mjs, reads
 * wbs.tree, risk.register_read and the proposal store; it never touches the document register, the
 * content-version list or the audit ledger. Nothing has yet shown a user asking the assistant about a
 * project's Work Products & Documents and getting the project's own rows back, nor shown the
 * assistant reading the same audit register the Administration view reads. This file is that pass.
 *
 * Help authority. Help v26 has nothing to say about an AI assistant: `grep -ic assistant
 * docs/reference/help/engineering-v26/pages.txt` answers 0, so this layer is decided under roadmap
 * #2125 §4 ("authorized history and execution evidence", the assistant V1 minimum standard) and the
 * shipped tool contracts, with the silence recorded as gap G-10 rather than papered over. What Help
 * does settle is the semantics these four tools read, and every assertion below is anchored to one of
 * these printed pages of the G57535-02 corpus:
 *   Chapter 6, printed p. 54 of 61 (footer pages.txt:17303, chapter marker :17305-17306):
 *     :17321 "View a project's document library" - "Choose Project, Work Products and Documents."
 *     :17332 "Add a work product or document record" - a record exists before any file does, which is
 *            why scenario 05 reads a record with no stored content as a real zero.
 *     :17343-17349 "Assign a document status or category" - statuses "identify which documents are in
 *            review or completed, and category designations can identify documents that are project
 *            standards or project deliverables". This is the status and resource_type filter half of
 *            document.search.
 *   Chapter 6, printed p. 55 of 61 (footer :17361):
 *     :17367-17372 "Specify work product and document location references" - "P6 Professional supports
 *            two types of document location references, private and public", and step 3 is "In the
 *            appropriate location field, type the full path and filename of the document." One location
 *            per record, one current file. That sentence is why scenario 04 asserts the record's single
 *            content_hash against the bytes, while scenario 05 asserts the version list separately and
 *            checks the record hash equals the LATEST version's hash rather than treating the register
 *            as a file archive.
 *     :17385-17393 "Identify a document as a work product" - a document is a work product "if it is
 *            assigned to a WBS element or activity". That is linked_entity_refs on every row read here.
 *     :17396-17399 "Identify a work product or document as a deliverable" - "Mark the Deliverable
 *            checkbox". A flag on the record, not a document type: scenario 03 filters on it.
 *   Chapter 16, printed pp. 78-79 of 79 (topic :43026, footers :43064 and :43089):
 *     :43043-43046 "you can customize columns of the work product and document table, and group, sort,
 *            and filter document records" - filtering narrows a list, which is document.search.
 *     :43047-43049 "Use WP & Doc Details to view or define properties for the selected document
 *            record" - the details of one selected record, which is document.read. Help's own
 *            list/detail split is the split scenarios 02 and 04 assert.
 *
 * Product surface this reads, with every line number measured on the tree this harness lands on:
 *   src/construction_pm/ai_action_document_tools.py - DOCUMENT_SEARCH_FIELDS ("document_id","title")
 *   :56, DEFAULT_DOCUMENT_TOOL_LIMIT 50 :63, MAX_DOCUMENT_TOOL_LIMIT = DEFAULT_DOCUMENT_PAGE_SIZE :62,
 *   the one-row probe :66, _limit :236-245 (DOCUMENT_TOOL_LIMIT_INVALID), _search_text :195-207, the
 *   search body :327-383 (query echo :326-334, canonical list call at limit+1 :335-344, search_matches
 *   :353, truncation :371-372) and its shipped description :393-399 - "The search is the canonical
 *   library filter over document id and title, not full-text content search." - which is the exact
 *   claim scenario 03 presses; and the version body :545-582 (list_content_versions :547, refusal
 *   envelope :558-568, ascending sort :576, latest_version from the last row :580) with its
 *   "Versions are append-only, so an older version's hash never changes."
 *   src/construction_pm/ai_action_audit_tools.py - AUDIT_REGISTER "cubi_audit_event" :45,
 *   DEFAULT_AUDIT_LIMIT 50 and MAX_AUDIT_LIMIT 200 :47-48, the write-field refusal :147-165, _limit
 *   :168-177, the newest-first paged read at limit+1 :205-226, and the module docstring's rule that the
 *   caller's revision "is reported in provenance and never used as a filter".
 *   src/construction_pm/ai_assistant_orchestration.py - MAX_ASSISTANT_REPLY_CHARS = 4_000 :18 and
 *   _render_answer :44-64, which is json.dumps(sort_keys=True, separators=(",", ":")) into
 *   `${command}: ${body}` clipped to 3_997 characters plus "..." - the rule the reply oracle below
 *   reimplements in JavaScript.
 *   src/construction_pm/http/project_lifecycle_routes.py - the turn route's success payload
 *   :11084-11105 (contract ai-assistant-turn.v1 carrying kind/message/code/language/proposal) and its
 *   stale guard :11017-11022, the documents block :5364+ with the create route at :5586 and the content
 *   upload at :5513, the version list at :5619, the audit route served by CentralAuditAPI.list_project
 *   at :2045, and _record_audit's baseline.capture row at :12746.
 *   apps/web/src/ai-assistant-chat.ts - the panel #cp-ai-assistant-chat :228-229, its form
 *   .cp-ai-chat-form :266 and input .cp-ai-chat-input :268, the transcript :256, the notice
 *   .cp-ai-chat-notice :260 and status .cp-ai-chat-status :262 painted through paint.setStatus with
 *   data-kind :315-318, the recorded-read notice that cites the server's proposal id :307-309, the
 *   refusal path that paints without adding a transcript line :365-368, and friendlyError :331-338 -
 *   the line that turns AI_ASSISTANT_STALE_REVISION into its own sentence.
 *   apps/web/src/ai-action-client.ts:166-212 - sendAssistantTurn posts exactly
 *   {expected_revision, message, language, history} and requires a proposal whenever kind is "answer".
 *   The reply's `language` is the language the *sentence* was written in, not the client's UI tag: a
 *   typed "/command {json}" line is parsed by ai_assistant_orchestration.py:119-181, which returns the
 *   parsed turn without a language, and the field defaults to None at :95, so the executed answer echoes
 *   null; only the unstructured path reaches _understand -> resolve_request, which fills it from the
 *   detector (intelligence/language/resolver.py:864-866). The client never reads it - the panel's
 *   direction comes from its own locale (ai-assistant-chat.ts:231) - so scenario 02 witnesses both halves.
 *
 * Three sources per scenario, because a page that prints confident text proves nothing by itself: what
 * the DOM paints, what the turn request actually returned (captured from the browser's own network
 * traffic), and what the server's own registers say when read out of band - GET /documents,
 * GET /audit, GET /ai/actions/proposals and a SHA-256 recomputed over the exact bytes uploaded. A
 * scenario passes only when they agree.
 *
 * Usage:
 *   CUBI_CHROME_NO_SANDBOX=1 PYTHONPATH=../../src node e2e/assistant-document-audit-v26.mjs
 *
 * Set CUBI_PREVIEW_URL to attach to a preview you already serve; then nothing is booted and nothing is
 * stopped. The artifact directory is this file's stem because the witness workflow derives its verdict
 * target from the harness name.
 */

import { createHash } from "node:crypto";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead, pinWorkspaceLanguage } from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport, attributeWitnessNoise } from "./witness-boot.mjs";
import { commandContractError, sourceToolContract } from "./assistant-contract.mjs";

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const outDir = join(artifactsDir, "assistant-document-audit-v26");
mkdirSync(outDir, { recursive: true });

const REPO_ROOT = join(artifactsDir, "..", "..", "..", "..");
const PROJECT = "preview-rps-01";
const TURN_ROUTE = `/api/projects/${PROJECT}/ai/assistant/turn`;
const OPEN_ROUTE = `/api/projects/${PROJECT}/open`;
const SCENARIO_IDS = ["01", "02", "03", "04", "05", "06", "07"];
const REPLY_LIMIT = 4000;
const FAMILY = ["document.search", "document.read", "document.version", "audit.read"];

/** Pinned from ai-assistant-chat.ts:86 so a rewording fails the run instead of passing quietly. */
const READ_NOTICE = "A read-only measurement was taken and recorded. Nothing in your project was changed.";
const CHAT = "#cp-ai-assistant-chat";
const ASSISTANT_TEXT = `${CHAT} .cp-ai-chat-message-assistant .cp-ai-chat-text`;
const USER_TEXT = `${CHAT} .cp-ai-chat-message-user .cp-ai-chat-text`;

/** Three records, ids no other harness writes, one of them deliberately never uploaded. */
const DOCS = [
  { document_id: "DOC-88-A", resource_type: "drawing", title: "WITNESS88 alpha drawing", deliverable: true },
  { document_id: "DOC-88-B", resource_type: "contract", title: "WITNESS88 beta contract", deliverable: false },
  { document_id: "DOC-88-C", resource_type: "correspondence", title: "WITNESS88 gamma correspondence", deliverable: true },
];
const UPLOADS = [
  { document_id: "DOC-88-A", filename: "witness88a.txt", body: "row88 first revision of the witnessed drawing\n" },
  { document_id: "DOC-88-A", filename: "witness88a-r2.txt", body: "row88 second revision of the witnessed drawing, longer body\n" },
  { document_id: "DOC-88-C", filename: "witness88c.txt", body: "row88 the only revision of the correspondence\n" },
];
const BASELINES = [
  { baseline_id: "BL-88-ONE", name: "ROW88 baseline one" },
  { baseline_id: "BL-88-TWO", name: "ROW88 baseline two" },
];
const ACTIVITY = { activity_id: "A880", wbs_id: "WBS-RPS-ROOT", name: "ROW88 audited activity", renamed: "ROW88 audited activity renamed" };
/** A phrase that exists only inside the uploaded bytes, which is the not-full-text premise. */
const BODY_ONLY_PHRASE = "revision of the witnessed";

const scenarios = [];
const screenshots = [];
const turns = [];
const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const browserWrites = [];
let current = "boot";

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

async function capture(page, name) {
  const file = `assistant-document-audit-v26/${name}.png`;
  await page.screenshot(file);
  screenshots.push(`${name}.png`);
  return file;
}

/* ------------------------------------------------------------------ *
 * Oracles - written from Help's rules and the product's source, then matched against the wire
 * ------------------------------------------------------------------ */

/** The seed declares a record's hash as sha256 over its own id, before any content exists. */
function declaredHash(documentId) {
  return `sha256:${createHash("sha256").update(documentId).digest("hex")}`;
}

/** sha256 over the exact bytes the harness uploaded, computed here rather than read from the server. */
function bodyHash(body) {
  return `sha256:${createHash("sha256").update(body).digest("hex")}`;
}

/**
 * Mirrors _render_answer (ai_assistant_orchestration.py:44-64): Python renders a Mapping through
 * json.dumps(sort_keys=True, separators=(",",":")) and json.loads preserves that member order, so the
 * captured result object is already sorted and JSON.stringify reproduces the server's bytes.
 */
function replyFor(commandName, result) {
  if (result === null || typeof result !== "object" || Array.isArray(result)) {
    return `${commandName} returned no data.`;
  }
  const message = `${commandName}: ${JSON.stringify(result)}`;
  return message.length > REPLY_LIMIT ? `${message.slice(0, REPLY_LIMIT - 3)}...` : message;
}

/**
 * A JSON comparison that does not depend on member order, for the places where the claim is about the
 * fields a payload carries rather than about how the server happened to serialise them. Arrays keep their
 * order: a window of rows, a field list and a version list are claims about order, so they stay strict.
 */
function sortedJson(value) {
  if (Array.isArray(value)) return `[${value.map(sortedJson).join(",")}]`;
  if (value && typeof value === "object") {
    return `{${Object.keys(value).sort().map((key) => `${JSON.stringify(key)}:${sortedJson(value[key])}`).join(",")}}`;
  }
  return JSON.stringify(value === undefined ? null : value);
}

/* ------------------------------------------------------------------ *
 * The out-of-band session - every data write in this run happens here, before Chrome starts
 * ------------------------------------------------------------------ */
let plannerCookie = "";
let adminCookie = "";
let TOOL_CONTRACT = null;
let liveTools = [];
let revision = null;

async function sessionCookie(role) {
  const login = await fetch(`${baseUrl}/preview/login`, {
    method: "POST",
    body: new URLSearchParams({ role, next: "/app" }),
    redirect: "manual",
  });
  return (login.headers.getSetCookie?.() ?? []).map((item) => item.split(";")[0]).join("; ");
}

async function rest(method, path, body, { cookie = null, type = "application/json" } = {}) {
  const res = await fetch(`${baseUrl}${path}`, {
    method,
    headers: { cookie: cookie ?? plannerCookie, ...(body ? { "content-type": type } : {}) },
    body: body ? (type === "application/json" ? JSON.stringify(body) : body) : undefined,
  });
  const text = await res.text();
  let json = null;
  try { json = JSON.parse(text); } catch { json = null; }
  return { status: res.status, json, text };
}

async function openContext(cookie = null) {
  const answer = await rest("POST", OPEN_ROUTE, {}, { cookie });
  assert(answer.status === 200, `open answered ${answer.status} ${answer.text.slice(0, 160)}`);
  return answer.json.context;
}

/** One assistant turn issued from node, for the leg a page cannot reach (the stale guard). */
async function nodeTurn(message, expectedRevision) {
  const answer = await rest("POST", TURN_ROUTE, {
    expected_revision: expectedRevision, message, language: "en", history: [],
  });
  return {
    status: answer.status,
    kind: answer.json?.kind ?? null,
    code: answer.json?.code ?? null,
    language: answer.json?.language ?? null,
    message: answer.json?.message ?? "",
    tool: answer.json?.proposal?.tool_name ?? null,
    proposal_status: answer.json?.proposal?.status ?? null,
    result: answer.json?.proposal?.result ?? null,
  };
}

/** The register's own rows, in register order, as the REST route serves them. */
async function listDocuments() {
  const answer = await rest("GET", `/api/projects/${PROJECT}/documents`);
  return (answer.json?.documents ?? []).map((doc) => [
    doc.document_id, doc.resource_type, doc.status, Boolean(doc.deliverable), doc.revision, doc.content_hash,
  ]);
}

async function listAudit() {
  const answer = await rest("GET", `/api/projects/${PROJECT}/audit?limit=200`);
  return (answer.json?.events ?? []).map((event) => [
    event.audit_id, event.action, event.entity_kind, event.entity_id, event.occurred_at,
  ]);
}

async function listVersions(documentId) {
  const answer = await rest("GET", `/api/projects/${PROJECT}/documents/${documentId}/content/versions`);
  return (answer.json?.versions ?? []).map((row) => [
    row.version, row.content_hash, row.byte_size, row.original_filename, row.document_revision,
  ]);
}

async function proposalRegister() {
  const answer = await rest("GET", `/api/projects/${PROJECT}/ai/actions/proposals`);
  return (answer.json?.proposals ?? []).map((item) => [
    item.tool_name, item.status, item.action, Boolean(item.requires_human_approval), item.is_stale,
  ]);
}

/** Seeds three records, three stored revisions and four audited writes, then proves each landed. */
async function seedProject() {
  revision = (await openContext()).revision;
  const seeded = { documents: [], uploads: [], baselines: [], activity: {}, errors: [] };

  for (const doc of DOCS) {
    const answer = await rest("POST", `/api/projects/${PROJECT}/documents`, {
      ...doc,
      status: "draft",
      storage_ref: `local:witness/${doc.document_id.toLowerCase()}`,
      content_hash: declaredHash(doc.document_id),
      linked_entity_refs: ["WBS-RPS-ROOT"],
      idempotency_key: `row88-create-${doc.document_id}`,
    });
    if (![200, 201].includes(answer.status)) {
      seeded.errors.push(`create ${doc.document_id} ${answer.status} ${answer.text.slice(0, 140)}`);
    }
    seeded.documents.push([doc.document_id, answer.status]);
  }
  for (const upload of UPLOADS) {
    const answer = await rest(
      "POST",
      `/api/projects/${PROJECT}/documents/${upload.document_id}/content?filename=${upload.filename}`
      + `&idempotency_key=row88-up-${upload.document_id}-${upload.filename}`,
      upload.body,
      { type: "text/plain" },
    );
    if (answer.status !== 201) {
      seeded.errors.push(`upload ${upload.filename} ${answer.status} ${answer.text.slice(0, 140)}`);
    }
    seeded.uploads.push([upload.document_id, upload.filename, answer.status]);
  }
  for (const baseline of BASELINES) {
    const answer = await rest("POST", `/api/projects/${PROJECT}/p6/baselines/capture`, {
      ...baseline, expected_revision: revision, currency: "USD",
    });
    if (![200, 201].includes(answer.status)) {
      seeded.errors.push(`baseline ${baseline.baseline_id} ${answer.status} ${answer.text.slice(0, 140)}`);
    }
    seeded.baselines.push([baseline.baseline_id, answer.status]);
  }
  const created = await rest("POST", `/api/projects/${PROJECT}/p6/activities`, {
    contract_version: "p6-activity-master-api.v1", activity_id: ACTIVITY.activity_id,
    wbs_id: ACTIVITY.wbs_id, name: ACTIVITY.name, duration_value: 5, duration_unit: "working-day",
  });
  const patched = await rest("PATCH", `/api/projects/${PROJECT}/p6/activities/${ACTIVITY.activity_id}`, {
    contract_version: "p6-activity-master-api.v1", expected_revision: 1, name: ACTIVITY.renamed,
  });
  if (created.status !== 201) seeded.errors.push(`activity create ${created.status} ${created.text.slice(0, 140)}`);
  if (patched.status !== 200) seeded.errors.push(`activity patch ${patched.status} ${patched.text.slice(0, 140)}`);
  seeded.activity = { create: created.status, patch: patched.status };
  return seeded;
}

/* ------------------------------------------------------------------ *
 * The page side
 * ------------------------------------------------------------------ */

/** Captures every turn the browser itself issues, with the full reply and the structured payload. */
function watchTurns(cdp) {
  const pending = new Map();
  cdp.on("Network.requestWillBeSent", (params) => {
    const url = params.request?.url ?? "";
    if (!url.includes("/ai/assistant/turn")) return;
    let message = null;
    let expectedRevision = null;
    try {
      const payload = JSON.parse(params.request.postData ?? "{}");
      message = payload.message ?? null;
      expectedRevision = payload.expected_revision ?? null;
    } catch { message = null; }
    pending.set(params.requestId, { message, expectedRevision });
  });
  cdp.on("Network.responseReceived", (params) => {
    const entry = pending.get(params.requestId);
    if (entry) entry.status = params.response?.status ?? null;
  });
  cdp.on("Network.loadingFinished", async (params) => {
    const entry = pending.get(params.requestId);
    if (!entry) return;
    pending.delete(params.requestId);
    let parsed = null;
    try {
      const body = await cdp.send("Network.getResponseBody", { requestId: params.requestId });
      parsed = JSON.parse(String(body.body ?? ""));
    } catch { parsed = null; }
    const proposal = parsed?.proposal ?? null;
    turns.push({
      message: entry.message ?? "",
      expected_revision_sent: entry.expectedRevision ?? null,
      http_status: entry.status ?? null,
      contract_version: parsed?.contract_version ?? null,
      kind: parsed?.kind ?? null,
      code: parsed?.code ?? null,
      language: parsed?.language ?? null,
      reply: String(parsed?.message ?? ""),
      tool: proposal?.tool_name ?? null,
      action: proposal?.action ?? null,
      proposal_status: proposal?.status ?? null,
      proposal_id: proposal?.proposal_id ?? null,
      requires_human_approval: proposal?.requires_human_approval ?? null,
      is_stale: proposal?.is_stale ?? null,
      payload: proposal?.payload ?? null,
      result: proposal?.result ?? null,
      result_keys: proposal?.result ? Object.keys(proposal.result).sort() : null,
    });
  });
}

async function panelView(page) {
  return page.evaluate(`(() => {
    const chat = document.querySelector(${JSON.stringify(CHAT)});
    if (!chat) return { present: false };
    const assistant = [...chat.querySelectorAll(".cp-ai-chat-message-assistant .cp-ai-chat-text")];
    const user = [...chat.querySelectorAll(".cp-ai-chat-message-user .cp-ai-chat-text")];
    const rail = document.querySelector('[data-rail-action="assistant"]');
    return {
      present: true,
      open: chat.open === true,
      rail_pressed: rail?.getAttribute("aria-expanded") ?? null,
      forms: chat.querySelectorAll(".cp-ai-chat-form").length,
      inputs: chat.querySelectorAll(".cp-ai-chat-input").length,
      transcript_role: chat.querySelector(".cp-ai-chat-transcript")?.getAttribute("role") ?? null,
      empty_text: chat.querySelector(".cp-ai-chat-empty")?.textContent ?? "",
      privacy: chat.querySelector(".cp-ai-chat-privacy")?.textContent ?? "",
      description: chat.querySelector(".cp-ai-chat-description")?.textContent ?? "",
      panel_present: Boolean(document.querySelector("#cp-ai-action-panel")),
      panel_state: document.querySelector(".cp-ai-action-state")?.textContent ?? "",
      user_messages: user.length,
      last_user: user.length ? user[user.length - 1].textContent : "",
      assistant_messages: assistant.length,
      text: assistant.length ? assistant[assistant.length - 1].textContent : "",
      texts: assistant.map((node) => node.textContent),
      notice: chat.querySelector(".cp-ai-chat-notice")?.textContent ?? "",
      status: chat.querySelector(".cp-ai-chat-status")?.textContent ?? "",
      status_kind: chat.querySelector(".cp-ai-chat-status")?.dataset?.kind ?? "",
      input_disabled: Boolean(chat.querySelector(".cp-ai-chat-input")?.disabled),
      send_label: chat.querySelector(".cp-ai-chat-send")?.textContent ?? "",
    };
  })()`);
}

/**
 * The assistant's rail entry, read as the user's accessibility tree would see it.
 *
 * `expanded` is the attribute main.ts:7636 paints after it toggles the panel; `open` is the details
 * element's own state. They are read in one evaluate so the pair cannot straddle a render.
 */
async function railMirror(page) {
  return page.evaluate(`(() => {
    const buttons = [...document.querySelectorAll('[data-rail-action="assistant"]')];
    const chat = document.querySelector(${JSON.stringify(CHAT)});
    return {
      buttons: buttons.length,
      command: buttons[0]?.getAttribute("data-tool-command-id") ?? "",
      label: buttons[0]?.getAttribute("aria-label") ?? "",
      expanded: buttons[0]?.getAttribute("aria-expanded") ?? null,
      pressed: buttons[0]?.getAttribute("aria-pressed") ?? null,
      open: chat ? chat.open === true : null,
      focus_is_summary: document.activeElement === chat?.querySelector("summary"),
    };
  })()`);
}

/**
 * Clicks the rail entry and reads the result inside the same task as the click.
 *
 * The mirror is painted with setAttribute on a node the template rebuilds, so a later evaluate can land
 * after a render and see nothing. Measured with a scratch decay probe on the same tree: the paint is there
 * in the click's own task on all four toggles, it survived 2500 ms on two of them and was rebuilt away at
 * ~700 ms on the other two. So the click and its read share one script, which is what the product
 * guarantees, while the survival window is only ever recorded.
 */
async function railClick(page) {
  return page.evaluate(`(() => {
    const button = document.querySelector('[data-rail-action="assistant"]');
    const chat = document.querySelector(${JSON.stringify(CHAT)});
    if (!button || !chat) return { missing: true, buttons: document.querySelectorAll('[data-rail-action="assistant"]').length };
    const before = { expanded: button.getAttribute("aria-expanded"), open: chat.open === true };
    button.click();
    return {
      buttons: document.querySelectorAll('[data-rail-action="assistant"]').length,
      command: button.getAttribute("data-tool-command-id") ?? "",
      label: button.getAttribute("aria-label") ?? "",
      same_node: button === document.querySelector('[data-rail-action="assistant"]'),
      before_expanded: before.expanded ?? null,
      before_open: before.open,
      expanded: button.getAttribute("aria-expanded") ?? null,
      pressed: button.getAttribute("aria-pressed") ?? null,
      open: chat.open === true,
      focus_is_summary: document.activeElement === chat.querySelector("summary"),
    };
  })()`);
}

/**
 * Types a command into the panel and waits until the browser really issued it and answered.
 *
 * A page can hold the form in the DOM before its listeners attach, and a swallowed submit looks
 * identical to a refused command later on, so the driver only reports a command it watched leave.
 */
async function ask(page, message) {
  const structured = /^\s*\/[a-z][a-z0-9]*(?:\.[a-z0-9_]+)/.test(message);
  assert(structured, `the driver typed something that is not a /command {json} line: ${message}`);
  const before = turns.length;
  const attempts = [];
  for (let attempt = 0; attempt < 3; attempt += 1) {
    const sent = await page.evaluate(`(() => {
      const form = document.querySelector(${JSON.stringify(`${CHAT} .cp-ai-chat-form`)});
      const input = form?.querySelector(".cp-ai-chat-input");
      if (!form || !input) return { ok: false, reason: "chat form absent" };
      const descriptor = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value");
      if (descriptor?.set) descriptor.set.call(input, ${JSON.stringify(message)});
      else input.value = ${JSON.stringify(message)};
      input.dispatchEvent(new Event("input", { bubbles: true }));
      const button = form.querySelector("[type=submit]");
      if (button) button.click();
      else if (typeof form.requestSubmit === "function") form.requestSubmit();
      return { ok: true, had_button: Boolean(button), ready: document.readyState };
    })()`);
    attempts.push({ attempt, ...sent });
    if (!sent.ok) break;
    const deadline = Date.now() + 15000;
    while (Date.now() < deadline) {
      if (turns.length > before) return { before };
      await sleep(200);
    }
  }
  throw new Error(`SUBMIT_NOT_ISSUED: ${message}: ${JSON.stringify(attempts)}`);
}

function lastTurn(before) {
  return turns.length > before ? turns[turns.length - 1] : null;
}

/**
 * The per-turn ledger as the artifact carries it.
 *
 * Read at write time, never at report-creation time: `turns` fills up as the walk goes, so a snapshot taken
 * when the report object is built serializes an empty list even in a green run, and a red run would then lose
 * exactly the rows that explain it.
 */
function turnSummaries() {
  return turns.map((turn) => ({
    message: turn.message,
    http_status: turn.http_status,
    kind: turn.kind,
    code: turn.code,
    language: turn.language,
    contract_version: turn.contract_version,
    tool: turn.tool,
    proposal_status: turn.proposal_status,
    requires_human_approval: turn.requires_human_approval,
    reply_chars: turn.reply.length,
    reply_head: turn.reply.slice(0, 120),
    result_keys: turn.result_keys,
  }));
}

/** Waits for the panel's newest assistant line to be the reply the network layer captured. */
async function settle(page, before) {
  const turn = lastTurn(before);
  assert(turn, "the captured turn vanished before the panel could paint it");
  const reply = turn.reply;
  await page.waitFor(`(() => {
    const nodes = document.querySelectorAll(${JSON.stringify(ASSISTANT_TEXT)});
    const last = nodes[nodes.length - 1];
    if (!last) return false;
    const text = last.textContent ?? "";
    const reply = ${JSON.stringify(reply)};
    return reply.length > 80 ? text.startsWith(reply.slice(0, 80)) : text === reply;
  })()`, `the panel paints "${reply.slice(0, 60)}"`, 20000);
  await sleep(200);
  return { view: await panelView(page), turn };
}

/** The transcript a walk of this length should have produced, counted from the network alone. */
function transcriptExpectation() {
  return {
    user_messages: turns.length,
    assistant_messages: turns.filter((turn) => (turn.http_status ?? 0) < 400).length,
  };
}

/* ------------------------------------------------------------------ *
 * The run
 * ------------------------------------------------------------------ */

async function main() {
  // startManagedRuntime forces CUBI_AI_ACTIONS_ENABLED but inherits everything else, and the witness
  // workflow exports no AI flag of its own, so the conversational surface has to be turned on here.
  // apps/web/e2e/assistant-native-witness.mjs:655 does the same thing on the harness main already ships;
  // without it /preview/health reports turn_surface_composed false and the first assertion below is red.
  process.env.CUBI_AI_ENABLED = "true";
  const witness = await ensurePreview(baseUrl, log);
  baseUrl = witness.baseUrl;
  const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);
  assert(health.status === "ok" || health.status === 200, `preview health ${JSON.stringify(health)}`);
  assert(health.assistant?.turn_surface_composed === true, `the assistant turn surface is not composed: ${JSON.stringify(health.assistant)}`);
  assert(health.assistant?.actions_enabled === true, `the AI actions runtime is off: ${JSON.stringify(health.assistant)}`);

  TOOL_CONTRACT = sourceToolContract(REPO_ROOT);
  assert(TOOL_CONTRACT.size >= 40, `the tool contract scan looks broken: ${TOOL_CONTRACT.size} tools`);
  liveTools = health.assistant?.available_tools ?? [];
  plannerCookie = await sessionCookie("planner");

  // Every data write in this run happens before the browser exists, so the browser's own ledger can
  // claim - and be checked claiming - that the assistant path never touched a record.
  const seeded = await seedProject();
  assert(seeded.errors.length === 0, `seeding refused: ${JSON.stringify(seeded.errors)}`);
  adminCookie = await sessionCookie("admin");
  const seededDocuments = await listDocuments();
  const seededAudit = await listAudit();
  const seededVersions = await listVersions("DOC-88-A");
  const seededProposals = await proposalRegister();
  assert(seededDocuments.length === DOCS.length, `the register holds ${seededDocuments.length} of ${DOCS.length} records`);
  assert(seededAudit.length === 4, `the audit register holds ${seededAudit.length} rows, expected the four audited writes`);
  assert(seededVersions.length === 2, `DOC-88-A stores ${seededVersions.length} content versions, expected 2`);
  assert(seededProposals.length === 0, `the preview shipped ${seededProposals.length} proposals, so the record counts below would not be this walk's`);
  // Measured on this tree: none of these writes moves the project revision, so every turn below can be
  // sent at `revision`, and the stale leg has to be produced rather than waited for.
  const revisionNow = (await openContext()).revision;
  assert(revisionNow === revision, `the seed moved the project revision ${revision} -> ${revisionNow}`);

  const chrome = await launchChrome();
  const page = new Page(chrome.cdp);
  let threw = null;
  let report = null;

  await page.initialize();
  await page.cdp.send("Network.enable", {});
  page.cdp.on("Runtime.exceptionThrown", (params) => {
    exceptions.push(params.exceptionDetails?.exception?.description ?? params.exceptionDetails?.text ?? "unknown exception");
  });
  page.cdp.on("Runtime.consoleAPICalled", (params) => {
    if (params.type !== "error") return;
    consoleErrors.push((params.args ?? []).map((arg) => arg.value ?? arg.description ?? arg.type).join(" "));
  });
  watchTurns(page.cdp);
  page.cdp.on("Network.responseReceived", (params) => {
    const url = params.response?.url ?? "";
    if (!url.includes("/api/")) return;
    const status = params.response?.status ?? 0;
    const path = url.replace(baseUrl, "").split("?")[0];
    if (status >= 400) apiFailures.push({ scenario: current, status, url: path });
  });
  page.cdp.on("Network.requestWillBeSent", (params) => {
    const method = params.request?.method ?? "";
    const url = params.request?.url ?? "";
    if (!url.includes("/api/") || method === "GET" || method === "OPTIONS") return;
    const path = url.replace(baseUrl, "").split("?")[0];
    const kind = path === TURN_ROUTE ? "assistant_turn" : path === OPEN_ROUTE ? "session_open" : "data_write";
    browserWrites.push({ scenario: current, method, url: path, kind, at: new Date().toISOString() });
  });

  const turnWrites = () => browserWrites.filter((entry) => entry.kind === "assistant_turn");
  const sessionWrites = () => browserWrites.filter((entry) => entry.kind === "session_open");
  const dataWrites = () => browserWrites.filter((entry) => entry.kind === "data_write");

  try {
    report = {
      contract: "cubi-assistant-document-audit-v26.v1",
      baseUrl,
      gitHead: gitHead(),
      testedCodeSha,
      capturedAt: new Date().toISOString(),
      project: PROJECT,
      seeded: {
        revision,
        documents: seeded.documents,
        uploads: seeded.uploads,
        baselines: seeded.baselines,
        activity: seeded.activity,
        register_rows: seededDocuments,
        audit_rows: seededAudit,
      },
      helpAuthority: {
        documentLibrary: "ch.6 printed p.54 of 61 (pages.txt:17303 footer; :17321 view, :17332 add record)",
        statusCategory: "ch.6 :17343-17349 assign a document status or category",
        locationRefs: "ch.6 printed p.55 of 61 (:17361 footer; :17367-17372 private/public location references, one path+filename at :17376)",
        workProduct: "ch.6 :17385-17393 a document becomes a work product when assigned to a WBS element or activity",
        deliverable: "ch.6 :17396-17399 mark the Deliverable checkbox",
        wpDocsWindow: "ch.16 printed pp.78-79 of 79 (:43026 topic, :43064 and :43089 footers)",
        filterList: "ch.16 :43043-43046 customize columns, group, sort and filter document records",
        recordDetails: "ch.16 :43047-43049 WP & Doc Details for the selected document record",
        assistantLayer: "Help v26 is silent (grep -ic assistant pages.txt = 0); decided under #2125 §4 (authorized history and execution evidence) and gap G-10, per the 2026-12-22 owner delegation",
      },
      toolContract: {
        family: FAMILY,
        served_tool_count: liveTools.length,
        served_family: FAMILY.filter((name) => liveTools.includes(name)),
        schemas: Object.fromEntries(FAMILY.map((name) => [name, TOOL_CONTRACT.get(name) ?? null])),
        reply_limit: REPLY_LIMIT,
      },
      oracles: {
        declared_hashes: DOCS.map((doc) => [doc.document_id, declaredHash(doc.document_id)]),
        upload_hashes: UPLOADS.map((upload) => [upload.document_id, upload.filename, upload.body.length, bodyHash(upload.body)]),
        render_rule: "json.dumps(dict(result), ensure_ascii=False, sort_keys=True, separators=(',',':')) into `${command}: ${body}`, clipped to 3997 characters plus '...' (ai_assistant_orchestration.py:44-64)",
      },
      scenarios,
      screenshots,
      exceptions,
      consoleErrors,
      apiFailures,
      browserWrites,
      turns: turnSummaries(),
    };

    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await sleep(400);
    current = "mount";
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp`, "form", "login");
    await page.evaluate(`(() => {
      const button = [...document.querySelectorAll("form button")].find((item) => (item.textContent || "").trim().startsWith("Planner"));
      button?.click();
      return true;
    })()`);
    await page.waitForSelector(`[data-project-id="${PROJECT}"]`, "project register");
    await page.click(`[data-project-id="${PROJECT}"]`);
    await page.waitFor('Boolean(document.querySelector("[data-desktop-shell]"))', "desktop shell", 30000);
    await pinWorkspaceLanguage(page, "en");
    await page.waitFor(`Boolean(document.querySelector(${JSON.stringify(CHAT)}))`, "assistant panel mounted", 30000);
    // The rail button is the only way a user reaches this panel, so the walk opens it the way the product
    // does rather than setting `open` from the outside. Each click and its read share one task (railClick):
    // main.ts:7626-7637 flips the details element and paints aria-expanded on the button, and
    // workspace-toolbar-view.ts:105 rebuilds that button without the attribute on the next render. The
    // durable state is the panel itself, so the survival window of the paint is recorded, never asserted,
    // and the rail is clicked open, closed and reopened so both toggle legs are witnessed before the walk.
    const railReads = {};
    railReads.open = await railClick(page);
    await sleep(700);
    railReads.after_700 = await railMirror(page);
    await sleep(1800);
    railReads.after_2500 = await railMirror(page);
    railReads.close = await railClick(page);
    railReads.reopen = await railClick(page);
    await page.waitFor(`document.querySelector(${JSON.stringify(CHAT)})?.open === true`, "assistant panel open", 10000);
    await sleep(600);

    /* ---------------------------------------------------------------- 01 */
    current = "01";
    await scenario("01", "the served preview composes the four document/audit reads, the shipped schema describes exactly them, and the panel is a real affordance", async () => {
      const missing = FAMILY.filter((name) => !liveTools.includes(name));
      assert(missing.length === 0, `a tool this row witnesses is absent from the served registry: ${JSON.stringify(missing)}`);
      const writeShaped = liveTools.filter((name) => /^document\.(create|update|delete|upload|assign|link|attach)/.test(name));
      assert(writeShaped.length === 0, `the registry offers write-shaped document tools: ${JSON.stringify(writeShaped)}`);
      const schemas = {};
      for (const name of FAMILY) {
        const contract = TOOL_CONTRACT.get(name);
        assert(contract, `the shipped source does not register ${name}, which the served preview claims`);
        assert(name.startsWith("document.") ? contract.file === "ai_action_document_tools.py"
          : contract.file === "ai_action_audit_tools.py", `${name} is registered by ${contract.file}`);
        schemas[name] = { properties: contract.properties, required: contract.required };
      }
      assert(JSON.stringify(schemas["document.search"].properties) === JSON.stringify(["search", "resource_type", "status", "deliverable", "limit"]),
        `document.search's schema allows ${JSON.stringify(schemas["document.search"].properties)}`);
      assert(schemas["document.search"].required === null, "document.search requires a field, so an unfiltered read would be refused");
      assert(JSON.stringify(schemas["document.read"].properties) === JSON.stringify(["document_id"])
        && JSON.stringify(schemas["document.read"].required) === JSON.stringify(["document_id"]),
      `document.read's schema reads ${JSON.stringify(schemas["document.read"])}`);
      assert(JSON.stringify(schemas["audit.read"].properties) === JSON.stringify(["limit"]),
        `audit.read's schema allows ${JSON.stringify(schemas["audit.read"].properties)}`);

      const view = await panelView(page);
      assert(view.present && view.open && view.forms === 1 && view.inputs === 1,
        `the assistant panel is not one usable form: ${JSON.stringify(view).slice(0, 240)}`);
      // The rail is the only entry a user has to this panel, and one click does three things: it toggles
      // the details element, it paints the mirrored state on the button, and it moves focus to the summary
      // (main.ts:7630-7637). All three are read in the click's own task. What is asserted about the paint
      // is the invariant the source can guarantee: when the attribute is there it agrees with the panel,
      // and it is only ever absent, never wrong, because the template that rebuilds the button
      // (workspace-toolbar-view.ts:105) emits no aria-expanded at all.
      assert(railReads.open.buttons === 1 && railReads.open.same_node
        && railReads.open.command === "action.assistant" && railReads.open.label === "CUBI Assistant",
      `the assistant rail entry is not the single button the product renders: ${JSON.stringify(railReads.open)}`);
      assert(railReads.open.before_open === false && railReads.open.open === true
        && railReads.open.expanded === "true" && railReads.open.focus_is_summary,
      `the rail click did not open the panel, mirror it and move focus: ${JSON.stringify(railReads.open)}`);
      assert(railReads.close.before_open === true && railReads.close.open === false
        && railReads.close.expanded === "false",
      `the rail does not close the panel it opened: ${JSON.stringify(railReads.close)}`);
      assert(railReads.reopen.open === true && railReads.reopen.expanded === "true",
      `the rail's second click did not reopen the panel: ${JSON.stringify(railReads.reopen)}`);
      assert(railReads.open.pressed === null,
        `the rail claims a pressed state the registry never gives it: ${JSON.stringify(railReads.open.pressed)}`);
      const railSamples = [railReads.open, railReads.after_700, railReads.after_2500, railReads.close, railReads.reopen];
      const contradicting = railSamples.filter((item) => item.expanded !== null && item.expanded !== String(item.open));
      assert(contradicting.length === 0, `the rail mirror contradicted the panel: ${JSON.stringify(contradicting)}`);
      report.rail_mirror = {
        at_open_click: railReads.open.expanded,
        at_close_click: railReads.close.expanded,
        at_reopen_click: railReads.reopen.expanded,
        survives_700ms: railReads.after_700.expanded,
        survives_2500ms: railReads.after_2500.expanded,
        panel_open_while_paint_absent: railReads.after_2500.expanded === null ? railReads.after_2500.open : null,
        aria_pressed_ever_painted: railSamples.some((item) => item.pressed !== null),
        samples: railSamples.map((item) => ({ expanded: item.expanded, open: item.open })),
      };
      assert(view.transcript_role === "log", `the transcript is role="${view.transcript_role}"`);
      assert(view.empty_text.length > 0 && view.privacy.length > 0 && view.description.length > 0,
        `the panel ships no empty state, privacy line or description`);
      assert(view.assistant_messages === 0 && view.user_messages === 0 && view.notice === "" && view.status === "",
        `the transcript did not start empty: ${JSON.stringify(view).slice(0, 200)}`);
      assert(view.panel_present, "the actions panel that would carry a proposal is absent");
      assert(turns.length === 0, `${turns.length} turns were issued before this scenario asked for one`);
      await capture(page, "01-composed-panel");
      return {
        tools: { served: liveTools.length, family: FAMILY.filter((name) => liveTools.includes(name)), write_shaped: writeShaped.length },
        schemas,
        panel: { forms: view.forms, inputs: view.inputs, transcript_role: view.transcript_role, empty_text: view.empty_text.slice(0, 70) },
        turns_issued: turns.length,
      };
    });

    /* ---------------------------------------------------------------- 02 */
    current = "02";
    await scenario("02", "document.search reads the whole library the REST register holds, and the page paints only what the payload supports", async () => {
      const restRows = await listDocuments();
      const { before } = await ask(page, "/document.search {}");
      const { view, turn } = await settle(page, before);

      // The envelope is the route's own contract, field by field. `language` is null here and that is the
      // product's behaviour, not a missing value: a typed command carries no sentence for the detector, so
      // the parser returns the turn without a language (ai_assistant_orchestration.py:119-181, default None
      // at :95). Scenario 02 proves the field is alive below with a spoken request on the same route.
      const envelope = { status: turn.http_status, kind: turn.kind, code: turn.code, contract_version: turn.contract_version, language: turn.language };
      assert(turn.http_status === 200 && turn.kind === "answer" && turn.code === null
        && turn.contract_version === "ai-assistant-turn.v1" && turn.language === null,
      `the turn envelope reads ${JSON.stringify(envelope)}`);
      // The same route, asked in words instead of typed as a command, does carry a language. This leg keeps
      // the null above from being a silently dead field: it is issued from node, so it cannot add a line to
      // the transcript the browser asserts, and the capability question resolves to a clarification with no
      // proposal, so it cannot move the registers scenarios 06 and 07 count.
      const spoken = await nodeTurn("what can you do?", revision);
      assert(spoken.status === 200 && spoken.kind === "clarification" && spoken.code === "CAPABILITIES"
        && spoken.language === "en" && spoken.tool === null && spoken.proposal_status === null,
      `a spoken request on the same route reads ${JSON.stringify(spoken).slice(0, 200)}`);
      assert(/\/document\.search\b/.test(spoken.message) && /\/audit\.read\b/.test(spoken.message),
        `the capability answer does not list the tools this row witnesses: ${spoken.message.slice(0, 160)}`);
      assert(turn.tool === "document.search" && turn.proposal_status === "executed" && turn.action === "read"
        && turn.requires_human_approval === false && turn.is_stale === false,
      `the turn did not execute an unattended read: ${JSON.stringify(turn).slice(0, 220)}`);
      assert(sortedJson(turn.payload) === sortedJson({ deliverable: null, limit: 50, resource_type: null, search: null, status: null }),
        `the proposal stored payload ${JSON.stringify(turn.payload)}`);
      const result = turn.result ?? {};
      assert(JSON.stringify(Object.keys(result).sort()) === JSON.stringify(["contract_version", "count", "documents", "kind", "provenance", "query", "refusal", "status", "truncated"]),
        `the search result carries ${JSON.stringify(Object.keys(result).sort())}`);
      assert(result.contract_version === "ai-document-tools.v1" && result.kind === "document_library" && result.status === "read",
        `the result claims ${result.contract_version}/${result.kind}/${result.status}`);
      assert(result.refusal === null && result.truncated === false, "a full page reported a refusal or truncation");
      assert(result.count === DOCS.length && result.documents.length === DOCS.length,
        `the library holds ${DOCS.length} records and the answer returned ${result.count}`);
      assert(sortedJson(result.query) === sortedJson({ deliverable: null, limit: 50, resource_type: null, search: null, status: null }),
        `the unfiltered query echoed ${JSON.stringify(result.query)}`);
      assert(JSON.stringify(result.provenance?.search_matches) === JSON.stringify(["document_id", "title"]),
        `search_matches reads ${JSON.stringify(result.provenance?.search_matches)}`);
      assert(result.provenance?.service === "document-api" && result.provenance?.actor_id === "preview-planner"
        && result.provenance?.project_id === PROJECT && result.provenance?.tenant_id === "cubi-preview-tenant"
        && result.provenance?.document_register_is_revision_scoped === false
        && result.provenance?.caller_project_revision_id === String(revision),
      `provenance is not the document register's own answer: ${JSON.stringify(result.provenance).slice(0, 220)}`);

      const wireRows = result.documents.map((doc) => [
        doc.document_id, doc.resource_type, doc.status, Boolean(doc.deliverable), doc.revision, doc.content_hash,
      ]);
      assert(JSON.stringify(wireRows) === JSON.stringify(restRows),
        `the assistant's rows disagree with GET /documents: ${JSON.stringify(wireRows.map((r) => r.slice(0, 5)))} vs ${JSON.stringify(restRows.map((r) => r.slice(0, 5)))}`);
      const uploadedHash = Object.fromEntries(UPLOADS.map((upload) => [upload.document_id, bodyHash(upload.body)]));
      for (const doc of result.documents) {
        const expected = uploadedHash[doc.document_id] ?? declaredHash(doc.document_id);
        assert(doc.content_hash === expected, `${doc.document_id} reads ${doc.content_hash}, the independent SHA-256 says ${expected}`);
        assert(JSON.stringify(doc.linked_entity_refs) === JSON.stringify(["WBS-RPS-ROOT"]),
          `${doc.document_id} is not tied to the WBS element it was assigned to: ${JSON.stringify(doc.linked_entity_refs)}`);
        assert(doc.project_id === PROJECT && doc.tenant_id === "cubi-preview-tenant", `${doc.document_id} belongs to another scope`);
      }

      assert(view.assistant_messages === 1 && view.user_messages === 1,
        `the transcript holds ${view.assistant_messages} assistant and ${view.user_messages} user lines`);
      assert(view.text === turn.reply, "the painted line is not the reply the wire carried");
      assert(view.text === replyFor("document.search", result), "the painted line is not what the rendering rule computes from the payload");
      assert(view.text.startsWith('document.search: {"contract_version":"ai-document-tools.v1","count":3,'),
        `the answer line reads "${view.text.slice(0, 90)}"`);
      assert(view.status_kind === "success" && view.status === READ_NOTICE
        && view.notice === `${READ_NOTICE} ID: ${turn.proposal_id}`,
      `the panel does not state the read changed nothing: ${JSON.stringify({ status: view.status, kind: view.status_kind, notice: view.notice }).slice(0, 260)}`);
      assert(view.input_disabled === false && view.send_label.length > 0, "the panel left the form locked after the answer");
      assert(!/\bTODO\b|\bstub\b|\bplaceholder\b/i.test(view.text), `the answer line carries stand-in text: ${view.text.slice(0, 160)}`);
      await capture(page, "02-search-full-library");
      return {
        sources: ["dom", "wire", "rest_register", "sha256_oracle"],
        count: result.count,
        rows: wireRows.map((row) => [row[0], row[1], row[3], row[4], row[5].slice(0, 14)]),
        query: result.query,
        search_matches: result.provenance.search_matches,
        register_agrees: true,
        hash_oracle_agrees: true,
        reply_chars: view.text.length,
        clipped: view.text.length >= REPLY_LIMIT,
        notice_id: turn.proposal_id,
      };
    });

    /* ---------------------------------------------------------------- 03 */
    current = "03";
    await scenario("03", "the library filters narrow the list, a small limit is an honest window, an unused status is a verified zero, and the search is not full text", async () => {
      const restRows = await listDocuments();
      const legs = [];
      const cases = [
        {
          message: '/document.search {"search": "gamma"}',
          ids: ["DOC-88-C"],
          authority: "ch.6 :17321-17331 - the library holds the titles the filter reads",
          check: (result) => assert(JSON.stringify(result.provenance.search_matches) === JSON.stringify(["document_id", "title"]),
            `a filtered read changed the fields it declares: ${JSON.stringify(result.provenance.search_matches)}`),
        },
        {
          message: '/document.search {"resource_type": "contract"}',
          ids: ["DOC-88-B"],
          authority: "ch.6 :17343-17349 - category designations identify what a record is",
          check: (result) => assert(result.query.resource_type === "contract" && result.documents.every((doc) => doc.resource_type === "contract"),
            `the type filter returned ${JSON.stringify(result.documents.map((doc) => doc.resource_type))}`),
        },
        {
          message: '/document.search {"deliverable": true}',
          ids: ["DOC-88-A", "DOC-88-C"],
          authority: "ch.6 :17396-17399 - the Deliverable checkbox is a flag on the record",
          check: (result) => assert(result.documents.every((doc) => doc.deliverable === true) && result.count === 2,
            `the deliverable filter returned ${JSON.stringify(result.documents.map((doc) => [doc.document_id, doc.deliverable]))}`),
        },
        {
          message: '/document.search {"status": "superseded"}',
          ids: [],
          authority: "ch.6 :17343-17349 - a status nobody has assigned must read as an empty list, not as the whole library",
          check: (result) => assert(result.count === 0 && JSON.stringify(result.documents) === "[]" && result.truncated === false
            && result.status === "read" && result.refusal === null,
          `a zero result was not honest: ${JSON.stringify(result).slice(0, 200)}`),
        },
        {
          message: '/document.search {"search": "revision of the witnessed"}',
          ids: [],
          authority: "ch.6 :17367-17372 stores a location reference, and the shipped description rules out full text",
          check: (result) => {
            const inBytes = UPLOADS.some((upload) => upload.body.includes(BODY_ONLY_PHRASE));
            const inFields = DOCS.some((doc) => doc.title.includes(BODY_ONLY_PHRASE) || doc.document_id.includes(BODY_ONLY_PHRASE));
            assert(inBytes && !inFields, "the not-full-text leg lost its premise");
            assert(result.count === 0 && result.query.search === BODY_ONLY_PHRASE,
              `a phrase that exists only inside the uploaded bytes matched ${result.count} records, so the search reached into file content`);
          },
        },
        {
          message: '/document.search {"limit": 2}',
          ids: ["DOC-88-A", "DOC-88-B"],
          authority: "ch.16 :43043-43046 - a filter narrows a list; the list still says it was narrowed",
          check: (result) => {
            assert(result.count === 2 && result.documents.length === 2 && result.truncated === true,
              `limit=2 answered count=${result.count} truncated=${result.truncated}`);
            assert(JSON.stringify(result.documents.map((doc) => doc.document_id)) === JSON.stringify(restRows.map((row) => row[0]).slice(0, 2)),
              "the window is not the first two rows of the REST register's order");
            assert(result.query.limit === 2, `the query echoed limit ${result.query.limit}`);
          },
        },
      ];

      for (const item of cases) {
        const { before } = await ask(page, item.message);
        const { view, turn } = await settle(page, before);
        assert(turn.tool === "document.search" && turn.proposal_status === "executed" && turn.http_status === 200,
          `${item.message} did not execute a read: ${JSON.stringify(turn).slice(0, 180)}`);
        const result = turn.result ?? {};
        assert(JSON.stringify(result.documents.map((doc) => doc.document_id)) === JSON.stringify(item.ids),
          `${item.message} returned ${JSON.stringify(result.documents.map((doc) => doc.document_id))}`);
        assert(result.count === item.ids.length, `${item.message} reported count ${result.count} for ${item.ids.length} rows`);
        item.check(result);
        assert(view.text === turn.reply && view.text === replyFor("document.search", result),
          `${item.message} painted something the payload does not carry: ${view.text.slice(0, 120)}`);
        assert(view.notice === `${READ_NOTICE} ID: ${turn.proposal_id}`, `${item.message} lost its recorded-read citation`);
        legs.push({
          message: item.message, count: result.count, truncated: result.truncated,
          ids: item.ids, reply_chars: view.text.length, authority: item.authority,
        });
      }
      const after = await listDocuments();
      assert(JSON.stringify(after) === JSON.stringify(restRows), "a filtered read changed the register");
      await capture(page, "03-filters-and-window");
      return { legs, register_rows: restRows.length, register_unchanged: true };
    });

    /* ---------------------------------------------------------------- 04 */
    current = "04";
    await scenario("04", "document.read answers for the selected record - Help's WP & Doc Details - and a missing one is refused inside a recorded read", async () => {
      const restRows = await listDocuments();
      const { before } = await ask(page, '/document.read {"document_id": "DOC-88-A"}');
      const { view, turn } = await settle(page, before);
      const result = turn.result ?? {};
      assert(turn.tool === "document.read" && turn.proposal_status === "executed" && turn.action === "read",
        `document.read did not execute: ${JSON.stringify(turn).slice(0, 200)}`);
      assert(JSON.stringify(Object.keys(result).sort()) === JSON.stringify(["contract_version", "document", "document_id", "kind", "provenance", "refusal", "revision", "status"]),
        `the read result carries ${JSON.stringify(Object.keys(result).sort())}`);
      assert(result.kind === "document_record" && result.status === "read" && result.refusal === null,
        `the read reported ${result.kind}/${result.status} with refusal ${JSON.stringify(result.refusal)}`);
      const doc = result.document ?? {};
      const registerRow = restRows.find((row) => row[0] === "DOC-88-A");
      assert(doc.document_id === "DOC-88-A" && doc.title === DOCS[0].title && doc.resource_type === "drawing"
        && doc.status === "draft" && doc.deliverable === true, `the record reads ${JSON.stringify(doc).slice(0, 220)}`);
      // ch.6 :17367-17372 keeps one location per record, so the record's hash is the CURRENT file only.
      assert(doc.revision === 3 && result.revision === 3, `two stored revisions left the record at ${doc.revision}`);
      assert(doc.content_hash === bodyHash(UPLOADS[1].body),
        `the record's hash is not the independent SHA-256 of the bytes last uploaded: ${doc.content_hash}`);
      assert(JSON.stringify([doc.document_id, doc.resource_type, doc.status, doc.deliverable, doc.revision, doc.content_hash]) === JSON.stringify(registerRow),
        "the record disagrees with the REST register row for the same document");
      assert(JSON.stringify(doc.linked_entity_refs) === JSON.stringify(["WBS-RPS-ROOT"]), "the record lost its WBS assignment");
      assert(result.provenance?.caller_project_revision_id === String(revision)
        && result.provenance?.document_register_is_revision_scoped === false,
      `provenance misreports the revision scope: ${JSON.stringify(result.provenance).slice(0, 200)}`);
      assert(view.text === replyFor("document.read", result)
        && view.text.startsWith('document.read: {"contract_version":"ai-document-tools.v1","document":{'),
      `the record line reads "${view.text.slice(0, 110)}"`);
      assert(view.notice === `${READ_NOTICE} ID: ${turn.proposal_id}`, "the record read lost its citation");
      const afterRead = await listDocuments();
      assert(JSON.stringify(afterRead) === JSON.stringify(restRows), "reading a record moved the register");

      const missing = await ask(page, '/document.read {"document_id": "DOC-88-ZZZ"}');
      const missingState = await settle(page, missing.before);
      const missingResult = missingState.turn.result ?? {};
      assert(missingState.turn.http_status === 200 && missingState.turn.kind === "answer"
        && missingState.turn.proposal_status === "executed" && missingState.turn.action === "read",
      `a refused read was not an executed read: ${JSON.stringify(missingState.turn).slice(0, 200)}`);
      assert(missingResult.status === "refused" && missingResult.document === null && missingResult.revision === null,
        `the missing record answered ${JSON.stringify(missingResult).slice(0, 200)}`);
      assert(missingResult.refusal?.code === "DOCUMENT_NOT_FOUND" && missingResult.refusal?.category === "validation"
        && missingResult.refusal?.retryable === false, `the refusal envelope reads ${JSON.stringify(missingResult.refusal)}`);
      assert(missingResult.document_id === "DOC-88-ZZZ", "the refusal answered for a different document");
      assert(missingState.view.text === replyFor("document.read", missingResult)
        && missingState.view.text.includes('"refusal":{"category":"validation","code":"DOCUMENT_NOT_FOUND"'),
      `the painted refusal lost its code: ${missingState.view.text.slice(0, 160)}`);
      assert(missingState.view.notice === `${READ_NOTICE} ID: ${missingState.turn.proposal_id}`,
        `the refusal left the panel without its recorded-read statement: ${missingState.view.notice.slice(0, 90)}`);
      const restMissing = await rest("GET", `/api/projects/${PROJECT}/documents/DOC-88-ZZZ`);
      assert(restMissing.status === 404 || restMissing.json?.code === "DOCUMENT_NOT_FOUND",
        `the REST route disagrees with the tool's refusal: ${restMissing.status} ${JSON.stringify(restMissing.json).slice(0, 120)}`);
      await capture(page, "04-record-read-and-refusal");
      return {
        record: [doc.document_id, doc.resource_type, doc.status, doc.deliverable, doc.revision, doc.content_hash.slice(0, 18)],
        register_row: registerRow.map((cell, index) => (index === 5 ? String(cell).slice(0, 18) : cell)),
        refusal: { ...missingResult.refusal, document_id: missingResult.document_id },
        rest_route_agrees: true,
      };
    });

    /* ---------------------------------------------------------------- 05 */
    current = "05";
    await scenario("05", "document.version lists the append-only revisions the uploads stored, and a record with no upload says zero", async () => {
      const stored = UPLOADS.filter((upload) => upload.document_id === "DOC-88-A");
      const oracle = stored.map((upload, index) => ({
        version: index + 1,
        byte_size: upload.body.length,
        content_hash: bodyHash(upload.body),
        original_filename: upload.filename,
        document_revision: index + 2,
      }));
      const { before } = await ask(page, '/document.version {"document_id": "DOC-88-A"}');
      const { view, turn } = await settle(page, before);
      const result = turn.result ?? {};
      assert(turn.tool === "document.version" && turn.proposal_status === "executed",
        `document.version did not execute: ${JSON.stringify(turn).slice(0, 180)}`);
      assert(JSON.stringify(Object.keys(result).sort()) === JSON.stringify(["contract_version", "document_id", "kind", "latest_version", "provenance", "refusal", "status", "version_count", "versions"]),
        `the version result carries ${JSON.stringify(Object.keys(result).sort())}`);
      assert(result.kind === "document_versions" && result.status === "read" && result.refusal === null,
        `the version read reported ${result.kind}/${result.status}`);
      assert(result.document_id === "DOC-88-A", "the version list answered for another document");
      assert(result.version_count === oracle.length && result.latest_version === oracle.length,
        `the answer lists ${result.version_count} versions, latest ${result.latest_version}`);
      assert(JSON.stringify(result.versions.map((row) => row.version)) === JSON.stringify([1, 2]),
        `versions came back in the order ${JSON.stringify(result.versions.map((row) => row.version))}`);
      for (const row of result.versions) {
        const expected = oracle.find((item) => item.version === row.version);
        assert(row.content_hash === expected.content_hash,
          `version ${row.version} hash ${row.content_hash} is not sha256(${expected.original_filename}) = ${expected.content_hash}`);
        assert(row.byte_size === expected.byte_size, `version ${row.version} is ${row.byte_size} bytes, the uploaded body is ${expected.byte_size}`);
        assert(row.original_filename === expected.original_filename, `version ${row.version} came from ${row.original_filename}`);
        assert(row.document_revision === expected.document_revision, `version ${row.version} was stored at record revision ${row.document_revision}`);
        assert(row.content_type === "text/plain" && row.scan?.status === "clean" && row.uploaded_by === "preview-planner",
          `version ${row.version} metadata reads ${JSON.stringify({ type: row.content_type, scan: row.scan?.status, by: row.uploaded_by })}`);
      }
      assert(new Set(result.versions.map((row) => row.content_hash)).size === 2, "two different bodies share one hash");
      const recordRow = (await listDocuments()).find((row) => row[0] === "DOC-88-A");
      assert(recordRow[5] === result.versions[result.versions.length - 1].content_hash,
        "the record's current hash is not the latest version's hash, so the register no longer points at one file");
      // Append-only means a later read repeats the same rows, byte for byte.
      const restVersions = await listVersions("DOC-88-A");
      assert(JSON.stringify(restVersions) === JSON.stringify(result.versions.map((row) => [row.version, row.content_hash, row.byte_size, row.original_filename, row.document_revision])),
        `the tool's version list disagrees with GET /content/versions: ${JSON.stringify(restVersions).slice(0, 200)}`);
      assert(JSON.stringify(restVersions) === JSON.stringify(seededVersions), "a read changed the stored version rows");
      assert(view.text === replyFor("document.version", result), "the version line is not its own payload");
      assert(view.notice === `${READ_NOTICE} ID: ${turn.proposal_id}`, "the version read lost its citation");

      const never = await ask(page, '/document.version {"document_id": "DOC-88-B"}');
      const neverState = await settle(page, never.before);
      const neverResult = neverState.turn.result ?? {};
      assert(neverState.turn.http_status === 200 && neverResult.status === "read",
        `a record with no upload was not a clean read: ${JSON.stringify(neverState.turn).slice(0, 180)}`);
      assert(neverResult.version_count === 0 && neverResult.latest_version === null
        && JSON.stringify(neverResult.versions) === "[]" && neverResult.refusal === null,
      `the zero-version answer reads ${JSON.stringify(neverResult).slice(0, 200)}`);
      // The painted line is the sorted-key JSON, so `latest_version` sits between `kind` and `provenance`
      // rather than beside the counters. The claim is that both halves of the zero are on the page, not that
      // they are adjacent, and the replyFor equality above already pins the whole line.
      assert(neverState.view.text === replyFor("document.version", neverResult)
        && neverState.view.text.includes('"latest_version":null')
        && neverState.view.text.includes('"version_count":0,"versions":[]'),
      `the painted zero reads "${neverState.view.text.slice(-90)}"`);
      const stillDeclared = (await listDocuments()).find((row) => row[0] === "DOC-88-B");
      assert(stillDeclared[5] === declaredHash("DOC-88-B") && stillDeclared[4] === 1,
        "the never-uploaded record's declared hash or revision moved during the version legs");
      const neverRest = await listVersions("DOC-88-B");
      assert(JSON.stringify(neverRest) === "[]", `the REST version list for DOC-88-B holds ${neverRest.length} rows`);
      await capture(page, "05-append-only-versions");
      return {
        versions: result.versions.map((row) => [row.version, row.byte_size, row.original_filename, row.document_revision, row.scan?.status, row.content_hash.slice(0, 18)]),
        oracle: oracle.map((row) => [row.version, row.byte_size, row.original_filename, row.document_revision, row.content_hash.slice(0, 18)]),
        record_hash: recordRow[5].slice(0, 18),
        rest_agrees: true,
        zero_record: { document_id: neverResult.document_id, version_count: neverResult.version_count, latest_version: neverResult.latest_version },
      };
    });

    /* ---------------------------------------------------------------- 06 */
    current = "06";
    await scenario("06", "audit.read pages the same append-only register the REST route serves, newest first, and the assistant's own reads add no rows", async () => {
      const restEvents = await listAudit();
      const expectedOrder = [
        ["activity.update", "activity", "A880"],
        ["activity.create", "activity", "A880"],
        ["baseline.capture", "baseline", "BL-88-TWO"],
        ["baseline.capture", "baseline", "BL-88-ONE"],
      ];
      assert(JSON.stringify(restEvents.map((row) => [row[1], row[2], row[3]])) === JSON.stringify(expectedOrder),
        `the seeded audit register is not the four audited writes in order: ${JSON.stringify(restEvents.map((row) => [row[1], row[3]]))}`);

      const { before } = await ask(page, '/audit.read {"limit": 200}');
      const { view, turn } = await settle(page, before);
      const result = turn.result ?? {};
      assert(turn.tool === "audit.read" && turn.proposal_status === "executed" && turn.action === "read",
        `audit.read did not execute: ${JSON.stringify(turn).slice(0, 180)}`);
      assert(JSON.stringify(Object.keys(result).sort()) === JSON.stringify(["contract_version", "count", "events", "kind", "limit", "provenance", "refusal", "scope", "status", "truncated"]),
        `the audit result carries ${JSON.stringify(Object.keys(result).sort())}`);
      assert(result.contract_version === "ai-audit-history.v1" && result.kind === "project_audit_history"
        && result.status === "read" && result.refusal === null && result.truncated === false,
      `the audit answer reads ${result.contract_version}/${result.kind}/${result.status}`);
      assert(result.limit === 200 && result.count === 4 && result.events.length === 4,
        `limit=200 returned count=${result.count} events=${result.events?.length}`);
      assert(result.provenance?.source_register === "cubi_audit_event"
        && result.provenance?.service === "central-audit-api"
        && result.provenance?.service_contract === "cubi-central-audit.v1"
        && result.provenance?.tools_contract === "ai-audit-history.v1"
        && result.provenance?.audit_register_is_revision_scoped === false
        && result.provenance?.caller_project_revision_id === String(revision),
      `the audit provenance misreports its register: ${JSON.stringify(result.provenance).slice(0, 240)}`);
      assert(sortedJson(result.scope) === sortedJson({ project_id: PROJECT, tenant_id: "cubi-preview-tenant" }),
        `the audit scope reads ${JSON.stringify(result.scope)}`);
      const wireEvents = result.events.map((event) => [
        event.audit_id, event.action, event.entity_kind, event.entity_id, event.occurred_at,
      ]);
      assert(JSON.stringify(wireEvents) === JSON.stringify(restEvents),
        `the assistant's audit rows disagree with GET /audit: ${JSON.stringify(wireEvents.map((r) => r.slice(0, 4)))} vs ${JSON.stringify(restEvents.map((r) => r.slice(0, 4)))}`);
      assert(JSON.stringify(wireEvents.map((row) => row[0])) === JSON.stringify([4, 3, 2, 1]),
        `the register did not come back newest first: ${JSON.stringify(wireEvents.map((row) => row[0]))}`);
      assert(result.events.every((event) => event.actor_user_id === "preview-planner"
        && event.project_id === PROJECT && event.tenant_id === "cubi-preview-tenant"),
      "an audit row names an actor or a scope this session did not use");
      const baselineRows = result.events.filter((event) => event.action === "baseline.capture");
      assert(baselineRows.length === 2 && baselineRows.every((event) => typeof event.detail?.baseline_id === "string"
        && event.detail?.project_id === PROJECT && event.detail?.replayed === false),
      `the baseline rows lost their detail envelope: ${JSON.stringify(baselineRows.map((e) => e.detail)).slice(0, 220)}`);
      const activityRows = result.events.filter((event) => event.entity_kind === "activity");
      assert(activityRows.length === 2 && activityRows.every((event) => event.entity_id === "A880"),
        "the activity rows do not name the activity this walk wrote");
      assert(view.text === replyFor("audit.read", result)
        && view.text.startsWith('audit.read: {"contract_version":"ai-audit-history.v1","count":4,'),
      `the audit line reads "${view.text.slice(0, 110)}"`);
      assert(view.notice === `${READ_NOTICE} ID: ${turn.proposal_id}`, "the audit read lost its citation");

      const window = await ask(page, '/audit.read {"limit": 2}');
      const windowState = await settle(page, window.before);
      const windowResult = windowState.turn.result ?? {};
      const windowIds = windowResult.events?.map((event) => event.audit_id) ?? [];
      assert(windowResult.count === 2 && windowResult.truncated === true
        && JSON.stringify(windowIds) === JSON.stringify([4, 3]),
      `limit=2 answered count=${windowResult.count} truncated=${windowResult.truncated} ids=${JSON.stringify(windowIds)}`);
      assert(JSON.stringify(windowIds) === JSON.stringify(restEvents.slice(0, 2).map((row) => row[0])),
        "the audit window is not the newest two rows of the register");
      assert(windowState.view.text === replyFor("audit.read", windowResult), "the window line is not its own payload");

      const readsBefore = await listAudit();
      const extra = await ask(page, '/document.search {"resource_type": "drawing"}');
      const extraState = await settle(page, extra.before);
      assert(extraState.turn.proposal_status === "executed" && extraState.turn.result?.count === 1,
        `the extra document read answered ${JSON.stringify(extraState.turn.result).slice(0, 140)}`);
      const readsAfter = await listAudit();
      assert(JSON.stringify(readsAfter) === JSON.stringify(readsBefore),
        `assistant reads appended to the audit register: ${JSON.stringify(readsBefore.map((row) => row[1]))} -> ${JSON.stringify(readsAfter.map((row) => row[1]))}`);
      await capture(page, "06-audit-register-agreement");
      return {
        events: wireEvents.map((row) => [row[0], row[1], row[3], row[4].slice(11, 23)]),
        rest_agrees: true,
        window: { count: windowResult.count, truncated: windowResult.truncated, ids: windowIds },
        register_rows_before_reads: readsBefore.length,
        register_rows_after_reads: readsAfter.length,
        source_register: result.provenance.source_register,
      };
    });

    /* ---------------------------------------------------------------- 07 */
    current = "07";
    await scenario("07", "malformed payloads and unknown commands refuse without a record, a stale revision is refused with its own code, and the browser issued no data write at all", async () => {
      const registerBefore = await proposalRegister();
      const documentsBefore = await listDocuments();
      const auditBefore = await listAudit();
      const viewBefore = await panelView(page);

      const refusals = [
        { message: '/document.read {"title": "x"}', code: "DOCUMENT_READ_PAYLOAD_INVALID:title" },
        { message: '/document.search {"limit": 5, "title": "x"}', code: "DOCUMENT_SEARCH_PAYLOAD_INVALID:title" },
        { message: '/audit.read {"limit": 0}', code: "AUDIT_LIMIT_INVALID" },
      ];
      const seen = [];
      const predictions = [];
      for (const item of refusals) {
        // The oracle written the second time, in JavaScript: apps/web/e2e/assistant-contract.mjs reads the
        // shipped input_schema blocks straight out of src/construction_pm/ai_action_*.py and says whether a
        // command is schema-valid. Where it says "unknown field", the server must refuse with its
        // payload-invalid code naming that field; where it says "valid", the refusal has to be a value rule
        // the schema cannot express (a limit below the minimum), not a silent disagreement.
        const predicted = commandContractError(TOOL_CONTRACT, item.message, { available: liveTools });
        const { before } = await ask(page, item.message);
        const deadline = Date.now() + 8000;
        while (Date.now() < deadline && !lastTurn(before)) await sleep(150);
        const turn = lastTurn(before);
        assert(turn, `${item.message} produced no captured turn`);
        await sleep(400);
        assert(turn.http_status === 400 && turn.code === item.code,
          `${item.message} answered ${turn.http_status} ${turn.code}, expected 400 ${item.code}`);
        assert(turn.tool === null && turn.result === null && turn.reply === "",
          `a payload the schema refuses still produced a record: ${JSON.stringify(turn).slice(0, 180)}`);
        if (item.code.includes(":")) {
          const field = item.code.split(":")[1];
          assert(predicted && predicted.includes(field) && predicted.includes("unknown field"),
            `the server refused ${item.message} for field "${field}" but the contract scan reads it as valid: ${predicted}`);
        } else {
          assert(predicted === null,
            `${item.message} was refused with the value rule ${item.code} while the contract scan also objects: ${predicted}`);
        }
        predictions.push({ message: item.message, code: item.code, contract_says: predicted ?? "valid" });
        seen.push(item.code);
      }
      const errorView = await panelView(page);
      assert(errorView.status_kind === "error" && errorView.status.includes("AUDIT_LIMIT_INVALID"),
        `the panel did not paint the last refusal with its own code: ${JSON.stringify(errorView).slice(0, 260)}`);
      assert(errorView.notice === "", `a refused request claimed a record: "${errorView.notice}"`);
      assert(errorView.assistant_messages === viewBefore.assistant_messages,
        `the refusals painted answers: ${viewBefore.assistant_messages} -> ${errorView.assistant_messages}`);
      assert(errorView.user_messages === viewBefore.user_messages + refusals.length,
        `the refusals lost their own lines: ${viewBefore.user_messages} -> ${errorView.user_messages}`);
      assert(errorView.input_disabled === false, "a refusal left the form locked");

      const unknown = await ask(page, '/document.create {"document_id": "DOC-88-A"}');
      const unknownState = await settle(page, unknown.before);
      assert(unknownState.turn.kind === "clarification" && unknownState.turn.http_status === 200
        && unknownState.turn.tool === null && unknownState.turn.proposal_id === null,
      `a write-shaped command name answered ${unknownState.turn.kind}/${unknownState.turn.http_status} with tool ${unknownState.turn.tool}`);
      assert(unknownState.turn.reply.startsWith("Unknown command: document.create. Available commands:"),
        `the clarification reads "${unknownState.turn.reply.slice(0, 120)}"`);
      assert(FAMILY.every((name) => unknownState.turn.reply.includes(name)),
        "the clarification does not list the four commands this row witnesses");
      assert(unknownState.view.text === unknownState.turn.reply, "the clarification painted something else");
      assert(unknownState.view.notice === "", "a clarification claimed a recorded read");
      const unknownPrediction = commandContractError(TOOL_CONTRACT, '/document.create {"document_id": "DOC-88-A"}',
        { available: liveTools });
      assert(unknownPrediction === "document.create: no such tool in src/construction_pm/ai_action_*.py",
        `the contract scan does not know the command the server clarified: ${unknownPrediction}`);
      const registerAfterRefusals = await proposalRegister();
      assert(registerAfterRefusals.length === registerBefore.length,
        `the refusals and the clarification left records behind: ${registerBefore.length} -> ${registerAfterRefusals.length}`);

      // The stale guard, measured as a pair: the same message is accepted at the register's revision and
      // refused one past it, so a 409 cannot be an accidental answer on a number that was never good.
      const staleProbe = '/document.search {"resource_type": "correspondence"}';
      const fresh = await nodeTurn(staleProbe, revision);
      assert(fresh.status === 200 && fresh.kind === "answer" && fresh.proposal_status === "executed"
        && fresh.result?.count === 1,
      `the same message at the current revision answered ${fresh.status} ${fresh.code}; the stale leg below would prove nothing`);
      const stale = await nodeTurn(staleProbe, revision + 1);
      assert(stale.status === 409 && stale.code === "AI_ASSISTANT_STALE_REVISION",
        `an expected_revision one past the register answered ${stale.status} ${stale.code}`);
      assert(stale.tool === null && stale.result === null && stale.message === "",
        "a stale turn still recorded a proposal");
      const staleAgain = await nodeTurn(staleProbe, revision + 1);
      assert(staleAgain.status === 409 && staleAgain.code === "AI_ASSISTANT_STALE_REVISION",
        "the stale refusal is not reproducible");
      const clientSource = readFileSync(join(REPO_ROOT, "apps", "web", "src", "ai-assistant-chat.ts"), "utf8");
      assert(/if \(code === "AI_ASSISTANT_STALE_REVISION"\) return t\.staleRevision;/.test(clientSource),
        "the shipped panel no longer maps this code to its own stale sentence");

      const documentsAfter = await listDocuments();
      const auditAfter = await listAudit();
      assert(JSON.stringify(documentsAfter) === JSON.stringify(documentsBefore),
        `the walk changed the document register: ${JSON.stringify(documentsBefore.map((row) => row.slice(0, 5)))} -> ${JSON.stringify(documentsAfter.map((row) => row.slice(0, 5)))}`);
      assert(JSON.stringify(auditAfter) === JSON.stringify(auditBefore),
        `the walk changed the audit register: ${JSON.stringify(auditBefore.map((row) => row[1]))} -> ${JSON.stringify(auditAfter.map((row) => row[1]))}`);
      const allProposals = await proposalRegister();
      const readRecords = allProposals.filter((row) => row[1] === "executed" && row[2] === "read");
      assert(allProposals.length === readRecords.length,
        `a proposal is not an executed read: ${JSON.stringify(allProposals.filter((row) => row[1] !== "executed" || row[2] !== "read"))}`);
      assert(readRecords.every((row) => row[3] === false), "a read proposal demanded a human decision");
      assert(readRecords.every((row) => row[4] === false), `executed reads went stale under the walk: ${JSON.stringify(readRecords.filter((row) => row[4] === true))}`);
      assert(FAMILY.every((name) => readRecords.some((row) => row[0] === name)),
        `a witnessed tool never recorded a read: ${JSON.stringify([...new Set(readRecords.map((row) => row[0]))])}`);
      const expectedTranscript = transcriptExpectation();
      const finalView = await panelView(page);
      assert(finalView.user_messages === expectedTranscript.user_messages
        && finalView.assistant_messages === expectedTranscript.assistant_messages,
      `the transcript disagrees with the captured network: dom ${finalView.assistant_messages}/${finalView.user_messages} vs turns ${expectedTranscript.assistant_messages}/${expectedTranscript.user_messages}`);
      assert(finalView.texts.length === expectedTranscript.assistant_messages
        && finalView.texts.every((text, index) => text.length > 0)
        && new Set(finalView.texts).size === finalView.texts.length,
      "the transcript repeats a line, which means a reply was painted twice or not at all");

      assert(dataWrites().length === 0,
        `the browser issued ${dataWrites().length} data writes: ${JSON.stringify(dataWrites().slice(0, 4))}`);
      assert(turnWrites().length === turns.length,
        `${turns.length} turns were captured but ${turnWrites().length} turn requests were seen`);
      // The only HTTP failures this walk should produce are the three refusals it asserts above, so
      // they are claimed here by route, status and scenario; anything else stays in apiFailures and the
      // gate refuses the artifact for it (witness-boot attributeWitnessNoise).
      const attributed = attributeWitnessNoise(report, "apiFailures", refusals.map((item) => ({
        scenario: "07", reason: `deliberate refusal ${item.code}`, urlPath: TURN_ROUTE, status: 400, count: 1,
      })));
      assert(report.rawApiFailures.length === refusals.length,
        `the walk saw ${report.rawApiFailures.length} API failures, expected the ${refusals.length} deliberate refusals: ${JSON.stringify(report.rawApiFailures.slice(0, 4))}`);
      assert(attributed.unclaimed === 0,
        `unclaimed API failures from the page: ${JSON.stringify(report.unclaimedApiFailures).slice(0, 240)}`);
      assert(report.rawApiFailures.every((entry) => entry.status < 500),
        `the preview answered 5xx: ${JSON.stringify(report.rawApiFailures.filter((entry) => entry.status >= 500).slice(0, 3))}`);
      assert(exceptions.length === 0, `page exceptions: ${JSON.stringify(exceptions.slice(0, 2)).slice(0, 260)}`);
      assert(consoleErrors.length === 0, `console errors: ${JSON.stringify(consoleErrors.slice(0, 2)).slice(0, 260)}`);
      const adminView = await openContext(adminCookie);
      assert(adminView.revision === revision, `a second session sees project revision ${adminView.revision}; the walk wrote to the project`);
      await capture(page, "07-refusals-stale-clean-ledger");
      return {
        refusals: seen,
        contract_predictions: predictions,
        unknown_command: unknownPrediction,
        painted_error: errorView.status.slice(0, 90),
        clarification_head: unknownState.turn.reply.slice(0, 90),
        stale: {
          same_message: fresh.status, stale_status: stale.status, stale_code: stale.code,
          reproducible: staleAgain.status === 409,
        },
        proposals: {
          total: allProposals.length, executed_reads: readRecords.length,
          tools: [...new Set(readRecords.map((row) => row[0]))].sort(),
        },
        ledger: {
          browser_turn_writes: turnWrites().length,
          browser_session_writes: sessionWrites().length,
          browser_data_writes: dataWrites().length,
          node_turns: 3,
          noise_claimed: attributed.claimed,
          second_session_revision: adminView.revision,
        },
        transcript: expectedTranscript,
      };
    });
  } catch (error) {
    threw = error;
  } finally {
    // Release before the write, the way the boot contract pins it: the runtime is the scarce resource on
    // this host and the artifact is the valuable one.
    let releaseFailure = null;
    try {
      if (chrome?.stop) await chrome.stop();
      if (witness?.stop) await witness.stop();
      page.cdp.close();
    } catch (error) {
      releaseFailure = error;
    }
    if (report) {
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
      report.turns = turnSummaries();
      report.turnLedger = {
        captured: turns.length,
        answered: turns.filter((turn) => turn.kind === "answer").length,
        clarified: turns.filter((turn) => turn.kind === "clarification").length,
        refused: turns.filter((turn) => (turn.http_status ?? 0) >= 400).length,
        tools: [...new Set(turns.map((turn) => turn.tool).filter(Boolean))].sort(),
        max_reply_chars: Math.max(0, ...turns.map((turn) => turn.reply.length)),
        clipped_replies: turns.filter((turn) => turn.reply.length >= REPLY_LIMIT).length,
      };
      report.ledger = {
        assistantTurns: turns.length,
        browserTurnWrites: turnWrites().length,
        browserSessionWrites: sessionWrites().length,
        browserDataWrites: dataWrites().length,
        seedWrites: seededWritesTotal(),
        projectRevision: revision,
        documents: seededDocuments.length,
        auditRows: seededAudit.length,
        api5xx: (report.rawApiFailures ?? apiFailures).filter((entry) => entry.status >= 500).length,
        apiFailuresRaw: (report.rawApiFailures ?? apiFailures).length,
        apiFailuresUnclaimed: report.unclaimedApiFailures?.length ?? apiFailures.length,
        exceptions: exceptions.length,
        consoleErrors: consoleErrors.length,
      };
      stampWitnessReport(report, scenarios);
      report.finishedAt = new Date().toISOString();
      writeFileSync(join(outDir, "witness.json"), JSON.stringify(report, null, 2));
      log(`\nreport: ${join(outDir, "witness.json")}`);
    }
    if (releaseFailure) log(`release: ${String(releaseFailure?.message ?? releaseFailure)}`);
  }

  function seededWritesTotal() {
    return DOCS.length + UPLOADS.length + BASELINES.length + 2;
  }

  const failed = scenarios.filter((entry) => entry.status !== "pass");
  log(`\n${scenarios.length - failed.length}/${SCENARIO_IDS.length} scenarios passed`);
  for (const entry of failed) log(`FAILED ${entry.id}: ${String(entry.error ?? entry.name).split("\n")[0]}`);
  if (failed.length || threw) process.exitCode = 1;
}

main().catch((error) => {
  process.stderr.write(`${error && error.stack ? error.stack : error}\n`);
  process.exit(1);
});
