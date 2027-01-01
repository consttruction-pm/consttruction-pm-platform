/**
 * The activity schedule, witnessed on a served runtime (identity line, map item 22).
 *
 * Why this harness exists. Map item 21 proved the resource register with a fixture plus a booted leg, and the
 * activities tab could be proven the same way - but its claims are of two kinds at once. It claims what the
 * platform answers (rows under `p6-activity-master-api.v1`, nodes under `p6-wbs-master-api.v1`, edges under
 * `p6-relationship-api.v1`) and what it does not: the bare `p6/layouts` collection 404s on this composition, so
 * the tab has to say so instead of inventing a layout. The first cut of this unit assumed `p6/relationships`
 * was the same kind of refusal and printed a code the route never gave; that assumption is the reason this file
 * exists, and the reason the relationship read is witnessed in three places like everything else. A fixture can
 * be written to refuse anything, so every figure below is taken in one page, in one session: the routes' own
 * JSON, read with the visitor's cookie; the shipped resolver's state, from the module instance the screen
 * imported; and the painted DOM. The three must agree, and the refusal a card prints has to be the status and
 * code this browser was answered with.
 *
 * What it refuses to accept. A printed row the schedule did not answer; a node code taken from the activity row
 * instead of the node read; a status census, a carried-field count or an edge census that this file cannot
 * recompute from the route payload; a logic card that prints a refusal the relationship read never gave, or an
 * empty card where the read answered edges; a filter, view mode or tab that costs a request; a reload that loses
 * the window it was showing or throws on boot; the sample schedule's authored rows anywhere in the document; and
 * a live label on the tab beside this one.
 *
 * Why it is its own file. `identity-resources-pool.mjs` is the pattern: the surface belongs to a tab rather than
 * to a journey, and `preview-e2e.mjs` is carried by more than one identity branch at once, so the leg is added
 * here instead of edited into it.
 *
 * Deliberate limits. No write is attempted - the unit binds reads, and the census below proves the tab never
 * sends a non-GET to the schedule family. No project is created. `CUBI_PREVIEW_URL` still wins over a booted
 * preview. The paint wait is the 90 s the identity legs measured on this runtime.
 */

import { writeFileSync } from "node:fs";
import { join } from "node:path";

import { artifactsDir, gitHead, launchChrome, Page } from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

const SCHEDULE_CONTRACT = "p6-activity-master-api.v1";
const NODES_CONTRACT = "p6-wbs-master-api.v1";
const REL_CONTRACT = "p6-relationship-api.v1";
/** The members the resolver counts as carried; read from source.js:2794, restated so the harness can disagree. */
const CARRIED = ["name", "short_name", "status_code", "duration_unit", "cost_account_id",
  "primary_resource_id", "actual_start", "actual_finish", "suspend_date", "resume_date", "wbs_id",
  "original_duration"];
/** Rows the sample schedule authors (data.js:103-119), which a bound screen must never print. */
const INVENTED = ["Site survey and geotechnical investigation", "A100", "M700", "Substantial completion", "Northwind Rail"];
/** Refusals this leg asks the runtime for, so its own probes are not counted as the screen's failures. The
    relationship read is not in this list: it is bound now, so a 4xx against it is a fault, not an expected no. */
const CLAIMED = ["/p6/layouts", "/p6/activity-operations", "/p6/activities?limit=3"];
const PAINT_WAIT = 90000;

const startedAt = new Date().toISOString();
const checks = [];
const scenarios = [];
const requests = [];
/* The tab's own load census, frozen the moment the document paints. The harness probes (the `?limit=3` read
   and the write-route probe) are taken before it, so a claim about "what this screen asked for" is a claim
   about the load rather than about this file's curiosity. */
let loadCensus = null;
const apiFailures = [];
const exceptions = [];
const consoleErrors = [];

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
const outDir = artifactsDir;

function log(line) {
  console.log(`[activities-tab] ${line}`);
}

function brief(value) {
  const text = typeof value === "string" ? value : JSON.stringify(value);
  return String(text ?? "").replace(/\s+/g, " ").trim().slice(0, 220);
}

function record(name, condition, observed) {
  checks.push({ name, status: condition ? "pass" : "fail", observed: brief(observed) });
  if (!condition) log(`FAIL ${name}: ${brief(observed)}`);
  return condition;
}

async function scenario(id, name, body) {
  const from = checks.length;
  let status = "pass";
  try {
    await body();
  } catch (error) {
    status = "error";
    record(`${id}-threw`, false, String((error && error.message) || error));
  }
  const rows = checks.slice(from);
  if (rows.some((row) => row.status === "fail")) status = "fail";
  scenarios.push({ id, name, status, checks: rows.length, failed: rows.filter((row) => row.status !== "pass").length });
  log(`${status.toUpperCase()} ${id} ${name} (${rows.length} checks)`);
}

/**
 * One read of everything the bound tab is claiming, taken in the page so the three witnesses cannot be from
 * different loads: the routes' JSON, the resolver's own state, and the painted rows.
 */
async function readSchedule(page, projectId) {
  return page.evaluate(`(async () => {
    const grab = async (path) => {
      const response = await fetch(path, { credentials: "same-origin", headers: { Accept: "application/json" }, cache: "no-store" });
      let body = null;
      try { body = await response.json(); } catch { body = null; }
      return { status: response.status, body };
    };
    const pid = ${JSON.stringify(projectId)};
    const base = "/api/projects/" + encodeURIComponent(pid);
    const [schedule, nodes, relationships, layouts, limited, operations] = await Promise.all([
      grab(base + "/p6/activities"),
      grab(base + "/p6/wbs"),
      grab(base + "/p6/relationships"),
      grab(base + "/p6/layouts"),
      grab(base + "/p6/activities?limit=3"),
      grab(base + "/p6/activity-operations"),
    ]);
    const mod = await import("/identity/assets/js/source.js");
    const state = mod.activitiesState();
    const view = mod.activitiesView() || {};
    const rows = Array.from(document.querySelectorAll("tr[data-act]"));
    const groups = Array.from(document.querySelectorAll("tr.act-group"));
    const text = (sel) => {
      const el = document.querySelector(sel);
      return el ? el.textContent.replace(/\\s+/g, " ").trim() : "";
    };
    const navChip = document.querySelector('.eng-nav a[href="#/engineering/activities"] .count');
    return {
      resolver: {
        status: state.status,
        synthetic: view.synthetic ?? "absent",
        pending: view.pending ?? "absent",
        contract: view.contract ?? "absent",
        wbsContract: view.wbsContract ?? "absent",
        projectId: view.projectId ?? "absent",
        revision: view.revision === undefined ? "absent" : view.revision,
        dataDate: view.dataDate === undefined ? "absent" : view.dataDate,
        rows: (view.rows || []).map((r) => ({ id: r.id, name: r.name, type: r.type, status: r.status,
          statusCode: r.statusCode, wbsId: r.wbsId, wbsCode: r.wbsCode, wbsName: r.wbsName,
          nodeMissing: r.nodeMissing, duration: r.duration, durationUnit: r.durationUnit, remaining: r.remaining,
          original: r.original, percent: r.percent, resource: r.resource, costAccount: r.costAccount,
          plannedFinish: r.plannedFinish, actualFinish: r.actualFinish, revision: r.revision,
          linkIn: r.linkIn === undefined ? "absent" : r.linkIn, linkOut: r.linkOut === undefined ? "absent" : r.linkOut })),
        links: (view.links || []).map((l) => ({ id: l.id, predecessor: l.predecessor, successor: l.successor,
          type: l.type, lag: l.lag, lagUnit: l.lagUnit, revision: l.revision,
          predMissing: Boolean(l.predMissing), succMissing: Boolean(l.succMissing) })),
        linkTypes: view.linkTypes === undefined ? "absent" : view.linkTypes,
        linkContract: view.linkContract === undefined ? "absent" : view.linkContract,
        logicError: view.logicError === undefined ? "absent" : view.logicError,
        nodes: (view.nodes || []).map((n) => ({ id: n.id, code: n.code, name: n.name, parent: n.parent })),
        statusCounts: view.statusCounts || null,
        reads: view.reads || null,
        carried: view.carried || null,
        refused: view.refused || null,
        scheduleError: view.scheduleError === undefined ? "absent" : view.scheduleError,
        wbsError: view.wbsError === undefined ? "absent" : view.wbsError,
      },
      sections: mod.activitiesSections() || null,
      dom: {
        rowCount: rows.length,
        ids: rows.map((row) => row.dataset.id),
        groupCount: groups.length,
        groupIds: groups.map((group) => group.dataset.actNode),
        selectedPanelId: (document.querySelector("[data-act-panel]") || {}).dataset
          ? document.querySelector("[data-act-panel]").dataset.actId : null,
        firstRowCells: rows.length ? Array.from(rows[0].children).map((td) => td.textContent.replace(/\\s+/g, " ").trim()) : [],
        rowCellsById: rows.slice(0, 6).map((row) => ({ id: row.dataset.id,
          cells: Array.from(row.children).map((td) => td.textContent.replace(/\\s+/g, " ").trim()) })),
        chipText: navChip ? navChip.textContent.trim() : null,
        chipAbsent: !navChip,
        provenance: text("[data-act-provenance]"),
        openText: text("[data-act-open]"),
        logicText: text("[data-act-logic]"),
        layoutText: text("[data-act-layout]"),
        logicCard: (() => {
          const card = document.querySelector("[data-act-logic]");
          if (!card) return null;
          /* The edge row marks itself data-act-link and carries its served values on the plain attributes
             this renderer uses on every table row (data-dir, data-type, data-end, data-missing), which is
             what the leg reads back; screens-core.js:1195-1196 is where they are painted. */
          const edge = (tr) => ({ id: tr.dataset.actLink, dir: tr.dataset.dir, type: tr.dataset.type,
            end: tr.dataset.end, missing: tr.dataset.missing,
            text: tr.textContent.replace(/\\s+/g, " ").trim() });
          return {
            links: card.dataset.actLinks, status: card.dataset.actLogicStatus, edges: card.dataset.actEdges,
            rows: Array.from(card.querySelectorAll("tr[data-act-link]")).map(edge),
            census: (card.querySelector("[data-act-logic-census]") || {}).textContent?.replace(/\\s+/g, " ").trim() ?? "",
            note: (card.querySelector("[data-act-logic-note]") || {}).textContent?.replace(/\\s+/g, " ").trim() ?? "",
            stateBox: Boolean(card.querySelector(".state-box")),
          };
        })(),
        panelText: text("[data-act-panel]"),
        disabledWrites: document.querySelectorAll("button[disabled][title]").length,
        offeredWrites: document.querySelectorAll('[data-action="act-insert"], [data-action="act-split"], '
          + '[data-action="act-delete"], [data-action="activity-operation"]').length,
        filterValue: (document.querySelector('[data-field="actFilter"]') || {}).value ?? null,
        modes: Array.from(document.querySelectorAll('[data-action="act-mode"]'))
          .map((b) => [b.dataset.mode, b.getAttribute("aria-pressed")]),
        tabs: Array.from(document.querySelectorAll(".act-tab")).map((b) => [b.dataset.tab, b.getAttribute("aria-selected")]),
        pageText: (document.querySelector(".page") || {}).textContent || "",
      },
      truth: { schedule, nodes, relationships, layouts, limited, operations },
    };
  })()`, { awaitPromise: true });
}

/** The payload's own figures, computed here rather than read from the resolver, so the two can disagree. */
function recompute(read) {
  const activities = ((read.schedule.body || {}).activities) || [];
  const nodes = ((read.nodes.body || {}).wbs_nodes) || [];
  const nodeIds = new Set(nodes.map((row) => String(((row && row.wbs) || row || {}).wbs_id ?? "")));
  const rows = activities.map((entry) => (entry && entry.activity) || entry || {});
  const statusCounts = {};
  let withoutStatus = 0;
  let outsideNode = 0;
  for (const a of rows) {
    const status = a.status == null || a.status === "" ? null : String(a.status);
    if (status == null) withoutStatus += 1;
    else statusCounts[status] = (statusCounts[status] || 0) + 1;
    const wbsId = a.wbs_id == null || a.wbs_id === "" ? null : String(a.wbs_id);
    if (wbsId && !nodeIds.has(wbsId)) outsideNode += 1;
  }
  const carried = {};
  for (const key of CARRIED) {
    carried[key] = rows.reduce((n, a) => (a[key] == null || a[key] === "" ? n : n + 1), 0);
  }
  /* The network, folded from the relationship payload the same way the resolver claims to fold it, so the
     card's figures can be disagreed with rather than trusted. */
  const idSet = new Set(rows.map((a) => String(a.activity_id ?? "")));
  const linkRecords = (((read.relationships || {}).body || {}).relationships || [])
    .map((entry) => (entry && entry.relationship) || entry || {});
  const linkTypes = {};
  let linkDangling = 0;
  let linkWithLag = 0;
  let linkWithoutLag = 0;
  for (const l of linkRecords) {
    const type = l.relationship_type == null ? "—" : String(l.relationship_type);
    linkTypes[type] = (linkTypes[type] || 0) + 1;
    const pred = l.predecessor_id == null ? null : String(l.predecessor_id);
    const succ = l.successor_id == null ? null : String(l.successor_id);
    if ((pred && !idSet.has(pred)) || (succ && !idSet.has(succ))) linkDangling += 1;
    if (l.lag_value == null) linkWithoutLag += 1;
    else if (Number(l.lag_value) !== 0) linkWithLag += 1;
  }
  const touches = (id) => linkRecords.filter((l) => String(l.predecessor_id ?? "") === String(id)
    || String(l.successor_id ?? "") === String(id)).map((l) => String(l.relationship_id ?? ""));
  return {
    ids: rows.map((a) => String(a.activity_id ?? "")),
    count: rows.length,
    nodeCount: nodes.length,
    statusCounts,
    withoutStatus,
    outsideNode,
    carried: { carried, of: rows.length },
    links: {
      status: ((read.relationships || {}).status) ?? null,
      contract: (((read.relationships || {}).body) || {}).contract_version ?? null,
      count: linkRecords.length,
      ids: linkRecords.map((l) => String(l.relationship_id ?? "")),
      types: linkTypes, dangling: linkDangling, withLag: linkWithLag, withoutLag: linkWithoutLag,
      touches,
    },
    nameOf: (id) => {
      const a = rows.find((row) => String(row.activity_id ?? "") === String(id));
      return a ? (a.name == null ? null : String(a.name)) : undefined;
    },
    codeOf: (id) => {
      const w = nodes.map((row) => (row && row.wbs) || row || {}).find((node) => String(node.wbs_id ?? "") === String(id));
      return w ? (w.code == null || w.code === "" ? null : String(w.code)) : undefined;
    },
  };
}

async function main() {
  let head = "";
  try {
    head = gitHead();
  } catch {
    head = null;
  }
  const witness = await ensurePreview(baseUrl, log);
  baseUrl = witness.baseUrl;
  let chrome = null;
  const observed = {};
  let target = "";

  try {
    chrome = await launchChrome();
    const page = new Page(chrome.cdp);
    await page.initialize();
    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 1000, deviceScaleFactor: 1, mobile: false });
    page.cdp.on("Network.requestWillBeSent", (params) => {
      const url = params.request?.url ?? "";
      if (url.includes("/api/")) requests.push({ method: params.request.method, url, search: url.slice(url.indexOf("?")) });
    });
    page.cdp.on("Network.responseReceived", (params) => {
      const url = params.response?.url ?? "";
      if (url.includes("/api/") && params.response.status >= 400) apiFailures.push({ status: params.response.status, url });
    });
    page.cdp.on("Runtime.exceptionThrown", (params) => {
      exceptions.push(params.exceptionDetails?.exception?.description ?? params.exceptionDetails?.text ?? "unknown");
    });
    page.cdp.on("Runtime.consoleAPICalled", (params) => {
      if (params.type !== "error") return;
      consoleErrors.push((params.args ?? []).map((arg) => arg.value ?? arg.description ?? arg.type).join(" "));
    });

    await scenario("AT-SIGNIN", "a planner session is signed in on the served runtime", async () => {
      const signedIn = await page.evaluate(
        `fetch("/api/session", { credentials: "same-origin", headers: { Accept: "application/json" } })
          .then((response) => response.ok).catch(() => false)`,
        { awaitPromise: true },
      );
      if (!signedIn) {
        await page.navigate(`${baseUrl}/login`, 'form[action="/preview/login"]', "identity sign-in");
        await page.click('button[name="role"][value="planner"]');
        await page.waitFor(`location.pathname === "/workbench/"`, "planner lands on the Personal Workbench", 30000);
      }
      const settled = await page.evaluate(
        `fetch("/api/session", { credentials: "same-origin", headers: { Accept: "application/json" } })
          .then((response) => response.ok)`,
        { awaitPromise: true },
      );
      record("AT-SIGNIN-session-route-answers", settled === true, { before: signedIn, after: settled });
    });

    await scenario("AT-ENTRY", "the register names a project whose schedule actually answers rows", async () => {
      const register = await page.evaluate(
        `fetch("/api/projects", { credentials: "same-origin", headers: { Accept: "application/json" }, cache: "no-store" })
          .then((response) => response.json())
          .then((payload) => (payload.projects || []).map((row) => String(row.project_id)).sort())`,
        { awaitPromise: true },
      );
      observed.register = register;
      const probed = {};
      for (const id of register || []) {
        const read = await page.evaluate(`(async () => {
          const response = await fetch("/api/projects/" + encodeURIComponent(${JSON.stringify(id)}) + "/p6/activities",
            { credentials: "same-origin", headers: { Accept: "application/json" }, cache: "no-store" });
          const body = await response.json().catch(() => null);
          return { status: response.status, rows: Array.isArray(body?.activities) ? body.activities.length : null,
            contract: body?.contract_version ?? null };
        })()`, { awaitPromise: true });
        probed[id] = read;
        if (read.status === 200 && read.rows > 0 && !target) target = id;
      }
      observed.schedule_probe = probed;
      record("AT-ENTRY-register-non-empty", Array.isArray(register) && register.length > 0, register);
      record("AT-ENTRY-a-schedule-answers-rows", Boolean(target), probed);
      record("AT-ENTRY-the-answering-schedule-is-on-the-measured-contract",
        Boolean(target) && probed[target]?.contract === SCHEDULE_CONTRACT, probed[target]);
    });

    await scenario("AT-ROUTES", "the schedule, the node read and the network answer, and the layout and write addresses are refused by name", async () => {
      const read = await page.evaluate(`(async () => {
        const grab = async (path) => {
          const response = await fetch(path, { credentials: "same-origin", headers: { Accept: "application/json" }, cache: "no-store" });
          let body = null;
          try { body = await response.json(); } catch { body = null; }
          return { status: response.status, body };
        };
        const base = "/api/projects/" + encodeURIComponent(${JSON.stringify(target)});
        const [schedule, nodes, relationships, layouts, limited, operations] = await Promise.all([
          grab(base + "/p6/activities"),
          grab(base + "/p6/wbs"),
          grab(base + "/p6/relationships"),
          grab(base + "/p6/layouts"),
          grab(base + "/p6/activities?limit=3"),
          grab(base + "/p6/activity-operations"),
        ]);
        const first = (schedule.body?.activities || [])[0] || {};
        return {
          schedule: { status: schedule.status, contract: schedule.body?.contract_version ?? null,
            rows: (schedule.body?.activities || []).length,
            members: Object.keys(first.activity || first).sort().slice(0, 40),
            scope: first.scope ?? null },
          nodes: { status: nodes.status, contract: nodes.body?.contract_version ?? null,
            rows: (nodes.body?.wbs_nodes || []).length },
          relationships: { status: relationships.status, code: relationships.body?.code ?? null,
            contract: relationships.body?.contract_version ?? null,
            rows: (relationships.body?.relationships || []).length,
            members: Object.keys(((relationships.body?.relationships || [])[0] || {}).relationship || {}).sort(),
            types: [...new Set((relationships.body?.relationships || [])
              .map((row) => String(((row && row.relationship) || row || {}).relationship_type ?? "")))].sort() },
          layouts: { status: layouts.status, code: layouts.body?.code ?? null },
          limited: { status: limited.status, rows: (limited.body?.activities || []).length },
          operations: { status: operations.status, code: operations.body?.code ?? null },
        };
      })()`, { awaitPromise: true });
      observed.routes = read;
      record("AT-ROUTES-activities-answers-rows", read.schedule.status === 200 && read.schedule.rows > 0, read.schedule);
      record("AT-ROUTES-activities-row-is-the-dto-the-resolver-reads",
        read.schedule.members.includes("activity_id") && read.schedule.members.includes("wbs_id")
          && read.schedule.members.includes("duration_value"), read.schedule.members);
      record("AT-ROUTES-activities-scope-carries-a-project-revision",
        read.schedule.scope && read.schedule.scope.project_revision != null, read.schedule.scope);
      record("AT-ROUTES-wbs-answers-nodes", read.nodes.status === 200 && read.nodes.rows > 0
        && read.nodes.contract === NODES_CONTRACT, read.nodes);
      record("AT-ROUTES-relationships-answer-edges", read.relationships.status === 200
        && read.relationships.contract === REL_CONTRACT && read.relationships.rows > 0, read.relationships);
      record("AT-ROUTES-a-relationship-row-is-the-dto-the-resolver-folds",
        ["relationship_id", "predecessor_id", "successor_id", "relationship_type", "lag_value", "lag_unit"]
          .every((member) => read.relationships.members.includes(member)), read.relationships.members);
      record("AT-ROUTES-the-types-are-the-answers-own", read.relationships.types.length > 0
        && read.relationships.types.every((type) => /^[A-Z]{2}$/.test(type)), read.relationships.types);
      record("AT-ROUTES-bare-layouts-refused", read.layouts.status === 404
        && read.layouts.code === "ROUTE_NOT_FOUND", read.layouts);
      record("AT-ROUTES-activity-operations-refused-to-a-get", read.operations.status === 404, read.operations);
      record("AT-ROUTES-limit-is-ignored-by-the-route", read.limited.status === 200
        && read.limited.rows === read.schedule.rows, { asked: 3, ...read.limited });
    });

    await scenario("AT-DOCUMENT", "the tab is opened the way a visitor opens it, and the schedule paints", async () => {
      requests.length = 0;
      apiFailures.length = 0;
      exceptions.length = 0;
      consoleErrors.length = 0;
      await page.navigate(
        `${baseUrl}/identity/workbench?project=${encodeURIComponent(target)}`,
        "[data-cubi-context]",
        "identity shell",
      );
      await page.waitFor(
        `(() => { const c = window.__CUBI_IDENTITY__; return Boolean(c) && c.environment === "workbench"; })()`,
        "the identity shell renders",
        PAINT_WAIT,
      );
      await page.evaluate(`location.hash = "#/engineering/activities"`);
      await page.waitFor(
        `(() => { const rows = document.querySelectorAll("tr[data-act]"); return rows.length > 0
          || Boolean(document.querySelector(".state-box")); })()`,
        "the bound schedule table or its frame paints",
        PAINT_WAIT,
      );
      const painted = await page.evaluate(`(() => ({
        route: location.hash,
        rows: document.querySelectorAll("tr[data-act]").length,
        groups: document.querySelectorAll("tr.act-group").length,
        activitiesTab: Boolean(document.querySelector(".act-tab")),
      }))()`);
      observed.entered = painted;
      record("AT-DOCUMENT-route-is-the-activities-tab", painted.route === "#/engineering/activities", painted);
      record("AT-DOCUMENT-served-rows-are-painted", painted.rows > 0, painted);
      record("AT-DOCUMENT-the-tab-keeps-its-three-sections", painted.activitiesTab, painted);
      loadCensus = requests.slice();
    });

    await scenario("AT-PAINT", "route JSON, resolver state and the painted rows are one answer", async () => {
      const read = await readSchedule(page, target);
      observed.paint = read;
      const truth = recompute(read.truth);
      observed.truth_census = { count: truth.count, nodeCount: truth.nodeCount, outsideNode: truth.outsideNode,
        withoutStatus: truth.withoutStatus, statusCounts: truth.statusCounts };
      const served = read.resolver.rows.map((row) => row.id);
      record("AT-PAINT-counts-agree", truth.ids.length === served.length && truth.ids.length === read.dom.rowCount,
        { route: truth.ids.length, resolver: served.length, dom: read.dom.rowCount });
      record("AT-PAINT-the-resolver-kept-the-route-order", JSON.stringify(truth.ids) === JSON.stringify(served),
        { route: truth.ids.slice(0, 6), resolver: served.slice(0, 6) });
      const missing = read.dom.ids.filter((id) => !truth.ids.includes(id));
      const unpainted = truth.ids.filter((id) => !read.dom.ids.includes(id));
      record("AT-PAINT-every-printed-row-was-answered", missing.length === 0 && unpainted.length === 0,
        { printed_but_not_answered: missing.slice(0, 4), answered_but_not_printed: unpainted.slice(0, 4) });
      const firstServed = read.resolver.rows[0] || {};
      const samples = [read.resolver.rows[0], read.resolver.rows[Math.floor((read.resolver.rows.length - 1) / 2)],
        read.resolver.rows.find((row) => row.wbsId && !row.nodeMissing)].filter((row) => row && row.id);
      const cellsById = await page.evaluate(`(async () => {
        const wanted = ${JSON.stringify(samples.map((row) => row.id))};
        const out = {};
        for (const id of wanted) {
          const row = document.querySelector('tr[data-act][data-id="' + CSS.escape(id) + '"]');
          out[id] = row ? Array.from(row.children).map((td) => td.textContent.replace(/\\s+/g, " ").trim()) : null;
        }
        return out;
      })()`, { awaitPromise: true });
      observed.printed_cells = cellsById;
      const nameChecks = samples.map((row) => ({ id: row.id, route: truth.nameOf(row.id), resolver: row.name,
        printed: (cellsById?.[row.id] || [])[1] ?? null }));
      record("AT-PAINT-the-name-column-is-the-served-name",
        nameChecks.length > 0 && nameChecks.every((entry) => entry.route === entry.resolver
          && entry.printed !== null && String(entry.printed).includes(String(entry.route ?? ""))), nameChecks);
      const firstCells = cellsById[firstServed.id] || [];
      const joined = read.resolver.rows.filter((row) => row.wbsId && !row.nodeMissing).slice(0, 5);
      const codeChecks = joined.map((row) => ({ id: row.id, wbsId: row.wbsId, printed_code: row.wbsCode,
        node_code: truth.codeOf(row.wbsId) }));
      record("AT-PAINT-codes-come-from-the-node-read",
        codeChecks.length > 0 && codeChecks.every((row) => row.printed_code === row.node_code), codeChecks);
      record("AT-PAINT-no-code-is-borrowed-from-the-activity-row",
        read.resolver.rows.every((row) => !row.nodeMissing || row.wbsCode === null),
        read.resolver.rows.filter((row) => row.nodeMissing).slice(0, 3));
      record("AT-PAINT-the-project-on-the-page-is-the-served-one",
        read.resolver.projectId === target && read.dom.pageText.includes(target),
        { resolver: read.resolver.projectId, printed: read.dom.pageText.slice(0, 80) });
      record("AT-PAINT-no-data-date-is-published", read.resolver.dataDate === null, read.resolver.dataDate);
      record("AT-PAINT-the-schedule-frame-is-ready", read.sections?.activities?.state === "ready",
        read.sections?.activities);
      record("AT-PAINT-the-chip-counts-the-served-rows", read.dom.chipText !== null
        && Number(String(read.dom.chipText).replace(/[^\d]/g, "")) === truth.count,
        { chip: read.dom.chipText, route: truth.count });
    });

    await scenario("AT-CENSUS", "the counts printed on the page are recomputable from the payload", async () => {
      const read = observed.paint;
      const truth = recompute(read.truth);
      record("AT-CENSUS-status-census-is-the-answers-own",
        JSON.stringify(read.resolver.statusCounts) === JSON.stringify(truth.statusCounts),
        { resolver: read.resolver.statusCounts, recomputed: truth.statusCounts });
      record("AT-CENSUS-the-census-text-on-the-page-carries-those-statuses",
        Object.keys(truth.statusCounts).every((status) => read.dom.provenance.includes(status)),
        read.dom.provenance.slice(0, 200));
      record("AT-CENSUS-rows-without-a-status-are-counted",
        read.resolver.reads?.rowsWithoutStatus === truth.withoutStatus,
        { resolver: read.resolver.reads?.rowsWithoutStatus, recomputed: truth.withoutStatus });
      record("AT-CENSUS-rows-outside-the-node-read-are-counted",
        read.resolver.reads?.activitiesWithoutWbsNode === truth.outsideNode,
        { resolver: read.resolver.reads?.activitiesWithoutWbsNode, recomputed: truth.outsideNode });
      record("AT-CENSUS-the-reads-note-names-all-four-reads",
        /reads:/.test(read.dom.provenance) && read.dom.provenance.includes("/p6/relationships")
          && read.dom.provenance.includes("/p6/layouts"), read.dom.provenance.slice(0, 220));
      const carriedAgree = JSON.stringify(read.resolver.carried) === JSON.stringify(truth.carried);
      record("AT-CENSUS-carried-fields-match-the-payload", carriedAgree,
        { resolver: read.resolver.carried, recomputed: truth.carried });
      record("AT-CENSUS-carried-fields-are-printed-as-n-of-of",
        Object.keys(truth.carried.carried).every((key) => read.dom.provenance.includes(key)),
        read.dom.provenance.slice(0, 240));
      record("AT-CENSUS-no-carried-field-is-invented",
        Object.keys(read.resolver.carried?.carried || {}).sort().join(",") === CARRIED.slice().sort().join(","),
        Object.keys(read.resolver.carried?.carried || {}));
    });

    await scenario("AT-REFUSAL", "the one read this runtime refuses is refused on the page with its own answer", async () => {
      const read = observed.paint;
      const layout = read.resolver.refused?.layout || null;
      record("AT-REFUSAL-layout-refusal-carries-the-http-answer",
        layout && layout.status === read.truth.layouts.status && layout.code === read.truth.layouts.body?.code,
        { resolver: layout, route: { status: read.truth.layouts.status, code: read.truth.layouts.body?.code } });
      record("AT-REFUSAL-the-layout-card-names-its-route",
        read.dom.layoutText.includes("/p6/layouts") && read.dom.layoutText.includes(String(layout?.code)),
        read.dom.layoutText.slice(0, 200));
      record("AT-REFUSAL-a-refusal-is-not-silence", read.dom.layoutText.length > 40,
        read.dom.layoutText.slice(0, 160));
      record("AT-REFUSAL-the-layout-frame-is-blocked-not-empty",
        read.sections?.layout?.state === "blocked" && read.sections?.layout?.code === layout?.code, read.sections?.layout);
      /* The other half of the same sentence: a read that answered is not framed as a refusal. This is the
         check the first cut of the tab could not pass, and the reason the leg exists. */
      record("AT-REFUSAL-the-answered-network-is-not-framed-as-a-refusal",
        read.resolver.refused?.logic === null && read.sections?.logic?.state === "ready"
          && read.truth.relationships.status === 200,
        { refused: read.resolver.refused?.logic, frame: read.sections?.logic, route: read.truth.relationships.status });
      record("AT-REFUSAL-no-invented-code-reaches-the-logic-card",
        !read.dom.logicText.includes("SOURCE_UNREACHABLE"), read.dom.logicText.slice(0, 200));
      record("AT-REFUSAL-the-open-questions-are-listed", /Progress history and calendar usage|تاریخچهٔ پیشرفت/.test(read.dom.openText),
        read.dom.openText.slice(0, 160));
    });

    await scenario("AT-LINKS", "the logic card prints the edges the relationship read answered, and only those", async () => {
      const read = observed.paint;
      const truth = recompute(read.truth);
      const card = read.dom.logicCard || {};
      const selected = read.dom.selectedPanelId;
      const expected = truth.links.touches(selected);
      const norm = (obj) => JSON.stringify(Object.entries(obj || {}).sort());
      const edgeOf = (id) => read.resolver.links.find((l) => l.id === id) || {};
      observed.link_census = { route: truth.links.count, types: truth.links.types, dangling: truth.links.dangling,
        withLag: truth.links.withLag, withoutLag: truth.links.withoutLag, selected, expected };
      record("AT-LINKS-the-route-answered-edges", truth.links.status === 200 && truth.links.count > 0,
        { status: truth.links.status, count: truth.links.count, contract: truth.links.contract });
      record("AT-LINKS-the-resolver-folded-every-served-edge",
        read.resolver.links.length === truth.links.count
          && JSON.stringify(read.resolver.links.map((l) => l.id).sort()) === JSON.stringify(truth.links.ids.slice().sort()),
        { resolver: read.resolver.links.length, route: truth.links.count });
      record("AT-LINKS-the-card-is-for-the-activity-on-the-page",
        Boolean(selected) && Number(card.links) === expected.length && (card.rows || []).length === expected.length,
        { selected, hook: card.links, printed: (card.rows || []).length, recomputed: expected.length });
      record("AT-LINKS-every-printed-edge-touches-that-activity",
        (card.rows || []).every((row) => expected.includes(row.id)),
        { printed: (card.rows || []).map((row) => row.id), expected });
      record("AT-LINKS-no-edge-is-printed-that-the-route-did-not-answer",
        (card.rows || []).every((row) => truth.links.ids.includes(row.id)) && (card.rows || []).length > 0,
        (card.rows || []).map((row) => row.id));
      /* Both of these refuse to pass on an unread hook: a card whose direction or end the harness could not
         read is a card that printed nothing, not a card that agreed. */
      record("AT-LINKS-the-direction-is-what-the-answer-states",
        (card.rows || []).length > 0 && (card.rows || []).every((row) => ["in", "out"].includes(row.dir)
          && (row.dir === "in" ? edgeOf(row.id).successor === selected : edgeOf(row.id).predecessor === selected)),
        (card.rows || []).slice(0, 4));
      record("AT-LINKS-the-other-end-is-the-other-activity",
        (card.rows || []).every((row) => Boolean(row.end) && row.end === (row.dir === "in"
          ? edgeOf(row.id).predecessor : edgeOf(row.id).successor)),
        (card.rows || []).slice(0, 4));
      record("AT-LINKS-the-type-and-lag-are-the-served-strings",
        (card.rows || []).every((row) => row.text.includes(row.type)
          && (edgeOf(row.id).lag == null || row.text.includes(String(edgeOf(row.id).lag)))),
        (card.rows || []).slice(0, 3).map((row) => row.text));
      record("AT-LINKS-the-degree-is-the-folds-own-arithmetic",
        read.resolver.rows.filter((row) => row.id === selected)
          .every((row) => (row.linkIn || 0) + (row.linkOut || 0) === expected.length),
        read.resolver.rows.find((row) => row.id === selected));
      const printedDangling = (card.rows || []).filter((row) => row.missing === "true").length;
      const foldedDangling = (card.rows || []).filter((row) => edgeOf(row.id).predMissing || edgeOf(row.id).succMissing).length;
      record("AT-LINKS-a-dangling-end-is-marked-where-the-fold-says-it-is",
        printedDangling === foldedDangling, { printedDangling, foldedDangling });
      record("AT-LINKS-the-whole-read-census-is-the-payload-s",
        read.resolver.reads?.links === truth.links.count
          && read.resolver.reads?.linksWithoutActivity === truth.links.dangling
          && read.resolver.reads?.linksWithLag === truth.links.withLag
          && read.resolver.reads?.linksWithoutLag === truth.links.withoutLag,
        { resolver: read.resolver.reads, recomputed: { count: truth.links.count, dangling: truth.links.dangling,
          withLag: truth.links.withLag, withoutLag: truth.links.withoutLag } });
      record("AT-LINKS-the-type-census-is-the-answers-own", norm(read.resolver.linkTypes) === norm(truth.links.types),
        { resolver: read.resolver.linkTypes, recomputed: truth.links.types });
      record("AT-LINKS-the-census-line-on-the-page-states-that-count",
        String(card.census || "").includes(String(truth.links.count)), String(card.census || "").slice(0, 200));
      record("AT-LINKS-the-card-shows-the-status-the-route-gave",
        String(card.status) === String(truth.links.status), { card: card.status, route: truth.links.status });
      record("AT-LINKS-the-card-names-the-contract-it-read",
        read.resolver.linkContract === REL_CONTRACT && String(card.edges || "").length > 0,
        { resolver: read.resolver.linkContract, types: card.edges });
      record("AT-LINKS-no-edge-is-invented-for-a-row-with-none",
        read.resolver.rows.every((row) => truth.links.touches(row.id).length === (row.linkIn || 0) + (row.linkOut || 0)),
        read.resolver.rows.filter((row) => truth.links.touches(row.id).length !== (row.linkIn || 0) + (row.linkOut || 0)).slice(0, 3));
    });

    await scenario("AT-VIEW", "grouping, filter and selection change the paint and ask the runtime nothing", async () => {
      const before = observed.paint;
      const truth = recompute(before.truth);
      requests.length = 0;
      const listMode = await page.evaluate(`(() => {
        const button = document.querySelector('[data-action="act-mode"][data-mode="list"]');
        if (!button) return { clicked: false };
        button.click();
        const rows = Array.from(document.querySelectorAll("tr[data-act]"));
        return {
          clicked: true,
          rows: rows.length,
          ids: rows.map((row) => row.dataset.id),
          groups: document.querySelectorAll("tr.act-group").length,
          pressed: Array.from(document.querySelectorAll('[data-action="act-mode"]'))
            .map((b) => [b.dataset.mode, b.getAttribute("aria-pressed")]),
        };
      })()`);
      observed.list_mode = listMode;
      record("AT-VIEW-list-mode-has-no-node-heads", listMode.clicked && listMode.groups === 0, listMode);
      record("AT-VIEW-list-mode-prints-the-same-rows",
        listMode.rows === truth.count && JSON.stringify(listMode.ids) === JSON.stringify(truth.ids),
        { printed: listMode.rows, route: truth.count });
      record("AT-VIEW-the-mode-segment-answers",
        JSON.stringify(listMode.pressed) === JSON.stringify([["wbs", "false"], ["list", "true"]]), listMode.pressed);
      const afterList = requests.filter((entry) => /\/p6\//.test(entry.url)).length;
      record("AT-VIEW-grouping-costs-no-read", afterList === 0, requests.filter((e) => /\/p6\//.test(e.url)));

      const wbsMode = await page.evaluate(`(() => {
        document.querySelector('[data-action="act-mode"][data-mode="wbs"]').click();
        return {
          groups: Array.from(document.querySelectorAll("tr.act-group")).map((g) => g.dataset.actNode),
          rows: document.querySelectorAll("tr[data-act]").length,
        };
      })()`);
      const nodeIds = new Set((before.resolver.nodes || []).map((n) => n.id));
      observed.wbs_mode = wbsMode;
      record("AT-VIEW-every-head-is-a-node-the-read-listed",
        wbsMode.groups.length > 0 && wbsMode.groups.every((id) => nodeIds.has(id)),
        { heads: wbsMode.groups.slice(0, 6), nodes: nodeIds.size });
      record("AT-VIEW-grouping-prints-the-same-rows-again", wbsMode.rows === truth.count, wbsMode);

      const probeRow = (before.resolver.rows || []).find((row) => row.name && row.id) || {};
      const fragment = String(probeRow.id || "");
      const filtered = await page.evaluate(`(() => {
        const input = document.querySelector('[data-field="actFilter"]');
        if (!input) return { typed: false };
        input.value = ${JSON.stringify(fragment)};
        input.dispatchEvent(new Event("input", { bubbles: true }));
        const rows = Array.from(document.querySelectorAll("tr[data-act]"));
        return {
          typed: true, value: input.value,
          rows: rows.length,
          ids: rows.map((row) => row.dataset.id),
          groups: document.querySelectorAll("tr.act-group").length,
        };
      })()`);
      observed.filter = filtered;
      const matches = truth.ids.filter((id) => {
        const row = before.resolver.rows.find((entry) => entry.id === id) || {};
        return `${id} ${row.name || ""} ${row.wbsId || ""} ${row.wbsCode || ""}`.toLowerCase().includes(fragment.toLowerCase());
      });
      record("AT-VIEW-the-filter-narrows-to-the-answered-rows",
        filtered.typed && filtered.rows === matches.length && matches.length > 0
          && (matches.length < truth.count || truth.count === 1),
        { printed: filtered.rows, recomputed: matches.length, served: truth.count, fragment });
      record("AT-VIEW-a-filtered-screen-groups-nothing", filtered.groups === 0, filtered);
      record("AT-VIEW-the-filter-costs-no-read",
        requests.filter((entry) => /\/p6\//.test(entry.url)).length === 0,
        requests.filter((e) => /\/p6\//.test(e.url)));

      const cleared = await page.evaluate(`(() => {
        const input = document.querySelector('[data-field="actFilter"]');
        input.value = "";
        input.dispatchEvent(new Event("input", { bubbles: true }));
        return { rows: document.querySelectorAll("tr[data-act]").length };
      })()`);
      record("AT-VIEW-clearing-the-filter-returns-every-row", cleared.rows === truth.count, cleared);

      const pick = (before.resolver.rows || [])[Math.min(2, (before.resolver.rows || []).length - 1)] || {};
      const selected = await page.evaluate(`(() => {
        const row = document.querySelector('tr[data-act][data-id="' + ${JSON.stringify(pick.id)} + '"]');
        if (!row) return { clicked: false };
        row.click();
        const panel = document.querySelector("[data-act-panel]");
        return { clicked: true, panel: panel ? panel.dataset.actId : null,
          selected: document.querySelectorAll('tr[data-act][data-selected="true"]').length,
          panelText: panel ? panel.textContent.replace(/\\s+/g, " ").trim().slice(0, 200) : "" };
      })()`);
      observed.selection = selected;
      record("AT-VIEW-clicking-a-row-opens-that-activity", selected.clicked && selected.panel === pick.id, selected);
      record("AT-VIEW-one-row-is-marked-selected", selected.selected === 1, selected);
      record("AT-VIEW-the-panel-repeats-the-served-identity",
        selected.panelText.includes(String(pick.id)) && selected.panelText.includes(String(pick.name ?? "")),
        selected.panelText);
    });

    await scenario("AT-TABS", "the three sections of the panel are the answer's own members", async () => {
      const tabs = await page.evaluate(`(() => {
        const out = {};
        const panel = () => document.querySelector("[data-act-panel]");
        for (const key of ["status", "dates", "gaps"]) {
          const button = document.querySelector('.act-tab[data-tab="' + key + '"]');
          if (!button) { out[key] = { missing: true }; continue; }
          button.click();
          /* The click re-renders, so the node clicked is detached by the time it is read: the selected state
             is taken from the tabs that are actually on the page, not from the handle that was pressed. */
          const live = Array.from(document.querySelectorAll(".act-tab"))
            .map((b) => [b.dataset.tab, b.getAttribute("aria-selected")]);
          const text = panel() ? panel().textContent.replace(/\\s+/g, " ").trim() : "";
          out[key] = { selected: button.getAttribute("aria-selected"), live, length: text.length, text: text.slice(0, 400) };
        }
        return out;
      })()`);
      observed.tabs = Object.fromEntries(Object.entries(tabs).map(([key, value]) => [key, {
        selected: value.selected, live: value.live, length: value.length,
      }]));
      const picked = observed.selection.panel || "";
      const read = observed.paint;
      const row = (read.resolver.rows || []).find((entry) => entry.id === picked) || {};
      record("AT-TABS-each-section-selects-alone",
        Object.entries(tabs).every(([key, value]) => value.live.filter(([, on]) => on === "true").length === 1
          && (value.live.find(([tab]) => tab === key) || [])[1] === "true"), tabs);
      record("AT-TABS-the-gaps-section-names-what-the-read-does-not-answer",
        /not answered|پاسخ/i.test(tabs.gaps.text || ""), (tabs.gaps.text || "").slice(0, 200));
      record("AT-TABS-the-dates-section-only-prints-answered-dates",
        row.actualStart == null || (tabs.dates.text || "").includes(String(row.actualStart)),
        { actual_start: row.actualStart, printed: (tabs.dates.text || "").slice(0, 200) });
      await page.evaluate(`document.querySelector('.act-tab[data-tab="status"]').click()`);
    });

    await scenario("AT-RELOAD", "a fresh document load restores the window the visitor left, and the path-shaped address is measured for the environment it owns", async () => {
      const panelId = observed.selection.panel;
      exceptions.length = 0;
      consoleErrors.length = 0;
      const seedWindow = `(() => {
        const key = "cubi-design-proto:eng-view:v1";
        const stored = JSON.parse(sessionStorage.getItem(key) || "{}");
        stored.act = { mode: "list", tab: "dates", sel: ${JSON.stringify(panelId)}, filter: "" };
        sessionStorage.setItem(key, JSON.stringify(stored));
        return { key, act: stored.act };
      })()`;
      const seeded = await page.evaluate(seedWindow);
      observed.reload_seed = seeded;
      const snapshot = `(() => {
        const panel = document.querySelector("[data-act-panel]");
        return {
          href: location.href,
          hash: location.hash,
          rows: document.querySelectorAll("tr[data-act]").length,
          groups: document.querySelectorAll("tr.act-group").length,
          logicCard: Boolean(document.querySelector("[data-act-logic]")),
          skeleton: Boolean(document.querySelector(".skeleton")),
          stateBox: Boolean(document.querySelector(".state-box")),
          h1: (document.querySelector(".page-head__title") || {}).textContent || null,
          panel: panel ? panel.dataset.actId : null,
          dateTab: (document.querySelector('.act-tab[data-tab="dates"]') || {}).getAttribute?.("aria-selected") ?? null,
          listPressed: (document.querySelector('[data-action="act-mode"][data-mode="list"]') || {}).getAttribute?.("aria-pressed") ?? null,
          stored: (JSON.parse(sessionStorage.getItem("cubi-design-proto:eng-view:v1") || "{}").act) || null,
        };
      })()`;
      /* (a) The reload a visitor performs, taken on the address they are actually on. Both mechanisms were
         measured before this was written: `location.reload()` through Runtime.evaluate and CDP `Page.reload`
         each came back on `#/workbench` (probe-reload-2.log, then this leg's run at 91/97). The reason is in
         the document, not in the browser: `identity/bridge.js:153-163` resolves the path-shaped deep link at
         module evaluation and writes the hash from it, so reloading
         `/identity/workbench?project=…#/engineering/activities` returns the visitor to the Workbench they
         navigated away from. That is a real cost of the address design, so it is stated as its own check here
         and registered as what stays open in map item 22, rather than being steered around. */
      const hrefBefore = await page.evaluate("location.href");
      observed.reload_href = hrefBefore;
      await page.cdp.send("Page.reload", { ignoreCache: false });
      const booted = await page.waitFor(
        `(() => { const c = window.__CUBI_IDENTITY__; return Boolean(c) && c.environment === "workbench"; })()`,
        "the identity shell boots again after the reload",
        PAINT_WAIT,
      ).catch(() => false);
      const snapped = await page.evaluate(snapshot);
      observed.reload_snap = snapped;
      record("AT-RELOAD-the-document-boots-again", booted === true, snapped);
      record("AT-RELOAD-boot-survives-a-stored-activities-window", exceptions.length === 0, exceptions.slice(0, 3));
      record("AT-RELOAD-no-console-fault-on-boot", consoleErrors.length === 0, consoleErrors.slice(0, 3));
      record("AT-RELOAD-a-path-shaped-address-returns-its-own-environment",
        snapped.hash === "#/workbench" && snapped.rows === 0,
        { before: hrefBefore, after: snapped, because: "identity/bridge.js:161 writes the hash from the path" });
      /* (b) The same fresh document load on the address the route itself lives in: `/identity/` carries no
         path-shaped environment, so nothing overwrites the fragment and the boot-time restore is what decides
         the window (`state.eng.act` is read at app.js:177-183, while the module is still evaluating). A failed
         wait is a recorded check, not an abort — the first cut threw on its first timeout and reported one red
         line where it had eight claims. */
      await page.evaluate(seedWindow);
      const deepHref = `${baseUrl}/identity/?project=${encodeURIComponent(target)}#/engineering/activities`;
      await page.cdp.send("Page.navigate", { url: deepHref });
      const painted = await page.waitFor(
        `(() => { const rows = document.querySelectorAll("tr[data-act]"); return rows.length > 0
          || Boolean(document.querySelector(".state-box")); })()`,
        "the schedule paints from the stored window on a fresh load",
        PAINT_WAIT,
      ).catch(() => false);
      const restored = await page.evaluate(snapshot);
      observed.restored = restored;
      record("AT-RELOAD-the-shell-boots-again", painted === true, restored);
      record("AT-RELOAD-the-deep-link-keeps-the-activities-tab", restored.hash === "#/engineering/activities", restored);
      record("AT-RELOAD-the-rows-come-back", restored.rows > 0, restored);
      record("AT-RELOAD-the-mode-comes-back", restored.groups === 0 && restored.listPressed === "true", restored);
      record("AT-RELOAD-the-section-comes-back", restored.dateTab === "true", restored);
      record("AT-RELOAD-the-panel-comes-back-with-the-same-activity", restored.panel === panelId,
        { before: panelId, after: restored.panel });
      record("AT-RELOAD-the-stored-window-is-the-one-persisted",
        JSON.stringify(restored.stored) === JSON.stringify(seeded.act), { seeded: seeded.act, stored: restored.stored });
      record("AT-RELOAD-the-deep-link-boots-without-a-fault",
        exceptions.length === 0 && consoleErrors.length === 0,
        { exceptions: exceptions.slice(0, 3), consoleErrors: consoleErrors.slice(0, 3) });
    });

    await scenario("AT-CHIP", "the bound tab carries the live label, and the sample tab beside it does not", async () => {
      /* Read from an address the scenario chose for itself: the reload scenario above demonstrably moves the
         document, so a chip that merely happened to be on screen would be a claim about scenario order. */
      await page.evaluate(`location.hash = "#/engineering/activities"`);
      await page.waitFor(`document.querySelectorAll("tr[data-act]").length > 0`,
        "the bound schedule is on screen before its label is read", PAINT_WAIT);
      const live = await page.evaluate(`(() => ({
        chip: (document.querySelector(".statusbar__demo") || {}).textContent || "",
        meta: (document.querySelector("#statusbar-meta") || {}).textContent || "",
      }))()`);
      observed.chip_activities = live;
      record("AT-CHIP-activities-tab-is-labelled-live", !/demo|sample|نمونه/i.test(live.chip), live.chip);
      record("AT-CHIP-activities-tab-carries-the-served-project", live.meta.includes(target), live.meta);
      /* The same move as in the resources leg. The gantt route is bound since map item 25, the relationships
         route since map item 26, and the calendars register since item 28, so none can prove the sample half
         of this boundary any more and the authored book each painted is gone with it. Progress is the tab
         that is still sample; the bound marker stays `tr[data-act]` - served schedule rows, which the
         authored milestones and the module's critical list never publish. */
      await page.evaluate(`location.hash = "#/engineering/progress"`);
      await page.waitFor(
        `(() => document.querySelectorAll(".detail-table tbody tr").length > 0 && document.querySelectorAll(".legend-item").length > 0)()`,
        "the progress tab paints its authored milestones", PAINT_WAIT,
      );
      const sibling = await page.evaluate(`(() => ({
        chip: (document.querySelector(".statusbar__demo") || {}).textContent || "",
        boundRows: document.querySelectorAll("tr[data-act]").length,
        authored: document.querySelectorAll(".detail-table tbody tr").length,
      }))()`);
      observed.chip_sibling = sibling;
      record("AT-CHIP-sibling-tab-is-labelled-sample", /demo|sample|نمونه/i.test(sibling.chip), sibling.chip);
      record("AT-CHIP-sibling-tab-holds-no-bound-rows", sibling.boundRows === 0 && sibling.authored > 0, sibling);
      await page.evaluate(`location.hash = "#/engineering/activities"`);
      await page.waitFor(`document.querySelectorAll("tr[data-act]").length > 0`,
        "the schedule repaints when the tab is re-entered", PAINT_WAIT);
      const back = await page.evaluate(`(() => (document.querySelector(".statusbar__demo") || {}).textContent || "")()`);
      record("AT-CHIP-returning-restores-the-live-label", !/demo|sample|نمونه/i.test(back), back);
    });

    await scenario("AT-CLEAN", "no authored schedule row reaches the bound document", async () => {
      const text = observed.paint.dom.pageText;
      const hits = INVENTED.filter((token) => text.includes(token));
      record("AT-CLEAN-document-free-of-authored-rows", hits.length === 0, hits);
      record("AT-CLEAN-writes-are-refused-not-offered",
        observed.paint.dom.offeredWrites === 0 && observed.paint.dom.disabledWrites >= 3,
        { offered: observed.paint.dom.offeredWrites, disabled: observed.paint.dom.disabledWrites });
      const writes = requests.filter((entry) => entry.method !== "GET");
      record("AT-CLEAN-no-write-was-ever-sent", writes.length === 0, writes.slice(0, 4));
      const census = (loadCensus || []).filter((entry) => /\/p6\//.test(entry.url))
        .map((entry) => entry.url.slice(entry.url.indexOf("/p6/")).split("?")[0]);
      observed.load_family = census;
      record("AT-CLEAN-the-tab-asked-exactly-four-route-addresses",
        [...new Set(census)].sort().join(",") === "/p6/activities,/p6/layouts,/p6/relationships,/p6/wbs", census);
      record("AT-CLEAN-the-load-asked-no-limit",
        (loadCensus || []).every((entry) => !/\/p6\/[^?]*\?/.test(entry.url)),
        (loadCensus || []).map((entry) => entry.url).filter((url) => /\/p6\/[^?]*\?/.test(url)));
    });

    await scenario("AT-QUIET", "the bound tab loads without a thrown error or a console fault", async () => {
      record("AT-QUIET-no-exceptions", exceptions.length === 0, exceptions.slice(0, 3));
      record("AT-QUIET-no-console-errors", consoleErrors.length === 0, consoleErrors.slice(0, 3));
      const unclaimed = apiFailures.filter((entry) => !CLAIMED.some((path) => String(entry.url).includes(path)));
      record("AT-QUIET-refusals-are-only-the-claimed-routes", unclaimed.length === 0, unclaimed.slice(0, 4));
    });

    await page.screenshot("identity-activities-tab.png", { x: 0, y: 0, width: 1440, height: 1000, scale: 1 });
  } finally {
    if (chrome) {
      try {
        await chrome.stop();
      } catch (error) {
        log(`browser teardown: ${error instanceof Error ? error.message : error}`);
      }
    }
    if (witness) await witness.stop();
  }

  const report = {
    harness: "identity-activities-tab",
    started_at: startedAt,
    head,
    gitHead: head,
    testedCodeSha: process.env.CUBI_TESTED_CODE_SHA ?? head,
    preview: baseUrl,
    project: target,
    register: observed.register,
    schedule_probe: observed.schedule_probe,
    routes: observed.routes,
    entered: observed.entered,
    paint: observed.paint,
    truth_census: observed.truth_census,
    list_mode: observed.list_mode,
    wbs_mode: observed.wbs_mode,
    filter: observed.filter,
    selection: observed.selection,
    tabs: observed.tabs,
    reload_seed: observed.reload_seed,
    reload_href: observed.reload_href,
    reload_snap: observed.reload_snap,
    restored: observed.restored,
    printed_cells: observed.printed_cells,
    link_census: observed.link_census,
    chip: { activities: observed.chip_activities, sibling: observed.chip_sibling },
    load_family: observed.load_family,
    exceptions,
    console_errors: consoleErrors,
    api_failures: apiFailures,
  };
  stampWitnessReport(report, scenarios);
  report.total_checks = checks.length;
  report.passed_checks = checks.filter((row) => row.status === "pass").length;
  const json = JSON.stringify(report, null, 2);
  writeFileSync(join(outDir, "identity-activities-tab.json"), `${json}\n`);
  log(`report: ${join(outDir, "identity-activities-tab.json")} (${report.passed_checks}/${report.total_checks} checks, verdict ${report.status})`);
  console.log(`ACTIVITIES_TAB_WITNESS ${report.status} checks=${report.passed_checks}/${report.total_checks} scenarios=${scenarios.length}`);
  if (report.status !== "passed") process.exitCode = 1;
}

main().catch((error) => {
  console.log(`ACTIVITIES_TAB_WITNESS aborted: ${error instanceof Error ? error.stack : String(error)}`);
  process.exitCode = 1;
});
