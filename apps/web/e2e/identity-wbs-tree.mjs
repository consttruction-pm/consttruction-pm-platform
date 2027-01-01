/**
 * The WBS hierarchy, witnessed on a served runtime (identity line, map item 23).
 *
 * Why this harness exists. The bound tab makes two kinds of claim at once. It claims what the platform answers
 * - nodes under `p6-wbs-master-api.v1`, one `wbs_nodes` collection per project, each node carrying a `milestones`
 * member - and it claims what the tab does with that answer: a tree keyed on `wbs_id` and walked on the answer's
 * own parent links, a percentage printed only where the dto computed one, an empty `milestones` member described
 * as an empty member rather than as a missing one, and a read census that stops at two GETs. A fixture can be
 * written to say anything about those figures, and this unit's own fixture found a real defect in one of them (a
 * parent chain that loops printed its nodes twice, so rows exceeded nodes). On the served register the same class
 * of defect shows up as a printed row the read never answered, a duplicate code merged into one branch, or a null
 * percentage painted as `0`, so every figure below is taken in one page, in one session: the routes' own JSON,
 * read with the visitor's cookie; the shipped resolver's state, from the module instance the screen imported; and
 * the painted DOM. The three must agree.
 *
 * The one claim only this leg can make. The gaps card prints a sentence about an address the tab never calls:
 * "The per-node address GET …/p6/wbs/:wbs_id/milestones does answer 200". Nothing in a fixture can prove that;
 * only a served runtime can. WB-ROUTES calls it, and if the answer is not 200 the sentence is wrong and this leg
 * says so. The same scenario witnesses the write address the writes card names, and refuses to call it: a binding
 * unit reads, and the no-write census in WB-CLEAN is taken from the browser's own network log rather than from
 * the resolver's `writes.attempted` flag.
 *
 * What it refuses to accept. A printed row the node read did not answer; a row printed twice; a tree order this
 * file cannot recompute from the answer's parent links; a code, name, id, depth, parent, activity count or
 * milestone count that differs from the payload's; a `0` where the dto sent null; an empty `milestones` member
 * labelled as an absent one; a status or technique census, a duplicate-code count or a shape sentence this file
 * cannot recompute; a mode, filter or click that costs a request; a load that sends anything but two GETs to the
 * project's own `/p6/` family, or that spends the per-node reads it only documents; the authored sample
 * hierarchy anywhere in the document; a write control that is offered rather than locked; and a live label on
 * the tab beside this one.
 *
 * Why it is its own file. `identity-resources-pool.mjs` and `identity-activities-tab.mjs` are the pattern: the
 * surface belongs to a tab rather than to a journey, and `preview-e2e.mjs` is carried by more than one identity
 * branch at once. Like those legs, this one is not wired into CI; it is run against a booted preview and its
 * json is the record.
 *
 * Deliberate limits. No write and no project is created - the POST address named on the page is stated, never
 * sent, and the milestone probe is a GET. The English sentences are matched against the dictionary's own
 * templates because the leg boots in `en`; the Persian half of the same claims is pinned in the fixture test.
 * `CUBI_PREVIEW_URL` still wins over a booted preview. The paint wait is the 90 s the identity legs measured on
 * this runtime.
 */

import { writeFileSync } from "node:fs";
import { join } from "node:path";

import { artifactsDir, gitHead, launchChrome, Page } from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

const NODES_CONTRACT = "p6-wbs-master-api.v1";
const SCHEDULE_CONTRACT = "p6-activity-master-api.v1";
/** Vocabularies the served repository enumerates (p6_wbs_master_api.py:64-90, wbs_master_repository.py:24-42).
    Restated here so a wider answer in the field is a disagreement this leg reports rather than absorbs. */
const PARENT_KINDS = ["project", "wbs"];
const STATUSES = ["planned", "active", "inactive", "what_if"];
const TECHNIQUES = ["activities", "milestones"];
/** Node members the resolver reads; source.js:3481-3498, restated so the harness can disagree with it. */
const NODE_MEMBERS = ["wbs_id", "parent_wbs_id", "parent_kind", "code", "name", "sequence_number",
  "record_revision", "status", "percent_complete", "percent_complete_technique"];
/** The four columns the WBS read answers none of, which the gaps card has to say instead of drawing. */
const NOT_ANSWERED = ["Start", "Finish", "Cost", "Baseline", "Rollup", "Roll-up"];
/** Rows the sample hierarchy authors (data.js:128-148), which a bound screen must never print. The ids are read
    out of the shipped module in the page as well, so the list cannot silently drift from it. */
const INVENTED = ["PM-100", "CW-221", "SY-620", "Project management", "Civil works", "Superstructure",
  "Systems and commissioning", "Envelope works", "Northwind Rail"];
/** Nothing on this surface is expected to refuse: the collection, the per-node read and the milestone address
    all answered 200 in the register probe, and the tab's own claim is that the milestone address does. */
const CLAIMED = [];
const PAINT_WAIT = 90000;

const startedAt = new Date().toISOString();
const checks = [];
const scenarios = [];
const requests = [];
/* The tab's own load census, frozen the moment the document paints. The harness probes are taken before it, so
   "what this screen asked for on load" is a claim about the load rather than about this file's curiosity. */
let loadCensus = null;
const apiFailures = [];
const exceptions = [];
const consoleErrors = [];

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
const outDir = artifactsDir;

function log(line) {
  console.log(`[wbs-tree] ${line}`);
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
async function readTree(page, projectId) {
  return page.evaluate(`(async () => {
    const grab = async (path) => {
      const response = await fetch(path, { credentials: "same-origin", headers: { Accept: "application/json" }, cache: "no-store" });
      let body = null;
      try { body = await response.json(); } catch { body = null; }
      return { status: response.status, body };
    };
    const pid = ${JSON.stringify(projectId)};
    const base = "/api/projects/" + encodeURIComponent(pid);
    const [nodes, schedule] = await Promise.all([grab(base + "/p6/wbs"), grab(base + "/p6/activities")]);
    const first = ((nodes.body && nodes.body.wbs_nodes) || [])[0] || {};
    const firstId = String((first.wbs || first).wbs_id || "");
    const [one, milestones] = await Promise.all([
      grab(base + "/p6/wbs/" + encodeURIComponent(firstId)),
      grab(base + "/p6/wbs/" + encodeURIComponent(firstId) + "/milestones"),
    ]);
    const sample = await import("/identity/assets/js/data.js").then((m) => m.wbsNodes || []).catch(() => []);
    const mod = await import("/identity/assets/js/source.js");
    const state = mod.wbsState();
    const view = mod.wbsView() || {};
    const rows = Array.from(document.querySelectorAll("tr.wbs-row"));
    const table = document.querySelector("[data-wbs-tree]");
    const panel = document.querySelector("[data-wbs-panel]");
    const text = (sel) => {
      const el = document.querySelector(sel);
      return el ? el.textContent.replace(/\\s+/g, " ").trim() : "";
    };
    const cells = (tr) => Array.from(tr.children).map((td) => ({
      text: td.textContent.replace(/\\s+/g, " ").trim(),
      pad: getComputedStyle(td).paddingInlineStart,
    }));
    const navChip = document.querySelector('.eng-nav a[href="#/engineering/wbs"] .count');
    return {
      resolver: {
        status: state.status,
        synthetic: view.synthetic ?? "absent",
        pending: view.pending ?? "absent",
        contract: view.contract ?? "absent",
        projectId: view.projectId ?? "absent",
        scopeRevision: view.scopeRevision === undefined ? "absent" : view.scopeRevision,
        countsAnswered: view.countsAnswered === undefined ? "absent" : view.countsAnswered,
        nodeError: view.nodeError === undefined ? "absent" : view.nodeError,
        scheduleError: view.scheduleError === undefined ? "absent" : view.scheduleError,
        refused: view.refused ?? null,
        writes: view.writes ?? null,
        statuses: view.statuses ?? null,
        techniques: view.techniques ?? null,
        reads: view.reads || null,
        nodes: (view.nodes || []).map((n) => ({ id: n.id, code: n.code, name: n.name, parent: n.parent,
          parentKind: n.parentKind, parentMissing: Boolean(n.parentMissing), status: n.status,
          technique: n.technique, percent: n.percent, percentCarried: n.percentCarried,
          sequence: n.sequence, revision: n.revision, scopeRevision: n.scopeRevision,
          milestoneRows: n.milestoneRows, activityCount: n.activityCount })),
        tree: (view.rows || []).map((entry) => ({ id: entry.node.id, depth: entry.depth,
          detached: Boolean(entry.detached) })),
      },
      sections: mod.wbsSections() || null,
      dom: {
        rowCount: rows.length,
        ids: rows.map((row) => row.dataset.id),
        rows: rows.map((row) => ({ id: row.dataset.id, depth: row.dataset.depth,
          parentKind: row.dataset.parentKind, status: row.dataset.status,
          detached: row.dataset.detached || null, orphan: row.dataset.orphan || null,
          selected: row.dataset.selected || null,
          codeSpan: (row.querySelector(".pkg-code") || {}).textContent ?? null, cells: cells(row) })),
        tableAttrs: table ? { nodes: table.dataset.wbsNodes, roots: table.dataset.wbsRoots,
          depth: table.dataset.wbsDepth, mode: table.dataset.wbsMode } : null,
        headers: Array.from(document.querySelectorAll("[data-wbs-tree] thead th"))
          .map((th) => th.textContent.replace(/\\s+/g, " ").trim()),
        shapeText: text("[data-wbs-shape]"),
        panelAttrs: panel ? { id: panel.dataset.wbsId, status: panel.dataset.status,
          percent: panel.dataset.percent, technique: panel.dataset.technique,
          milestones: panel.dataset.milestones, activities: panel.dataset.activities } : null,
        panelText: panel ? panel.textContent.replace(/\\s+/g, " ").trim() : "",
        countsAnswered: (document.querySelector("[data-wbs-counts]") || {}).dataset
          ? document.querySelector("[data-wbs-counts]").dataset.wbsAnswered : null,
        countCensusText: text("[data-wbs-count-census]"),
        tallyText: text("[data-wbs-tally]"),
        gapsText: text("[data-wbs-gaps]"),
        writesText: text("[data-wbs-writes]"),
        provenanceText: text("[data-wbs-provenance]"),
        openText: text("[data-wbs-open]"),
        cardHeadText: (document.querySelector(".page .card__head .caps-label") || {}).textContent
          ? document.querySelector(".page .card__head .caps-label").textContent.replace(/\\s+/g, " ").trim() : "",
        chipText: navChip ? navChip.textContent.trim() : null,
        chipAbsent: !navChip,
        lockedWrites: Array.from(document.querySelectorAll("button[disabled][title]"))
          .filter((b) => /sends reads|خواندن/.test(b.title || "")).length,
        writeActions: Array.from(document.querySelectorAll("[data-action]"))
          .map((el) => el.dataset.action).filter((a) => a.indexOf("wbs") === 0),
        filterValue: (document.querySelector('[data-field="wbsFilter"]') || {}).value ?? null,
        modes: Array.from(document.querySelectorAll('[data-action="wbs-mode"]'))
          .map((b) => [b.dataset.mode, b.getAttribute("aria-pressed")]),
        skeleton: Boolean(document.querySelector(".skeleton")),
        stateBox: Boolean(document.querySelector(".state-box")),
        sampleIds: sample.map((n) => String(n.id)),
        sampleCodes: sample.map((n) => String(n.code)),
        pageText: (document.querySelector(".page") || {}).textContent || "",
      },
      truth: { nodes, schedule, one, milestones },
    };
  })()`, { awaitPromise: true });
}

/** The node as the answer carries it, folded here rather than trusted from the resolver. */
function foldNodes(body) {
  const rows = ((body || {}).wbs_nodes) || [];
  return rows.map((row) => {
    const w = (row && row.wbs) || row || {};
    const text = (value) => (value == null || value === "" ? null : String(value));
    return {
      id: w.wbs_id == null ? "" : String(w.wbs_id),
      code: text(w.code),
      name: text(w.name),
      parent: text(w.parent_wbs_id),
      parentKind: text(w.parent_kind),
      status: text(w.status),
      technique: text(w.percent_complete_technique),
      percent: w.percent_complete === undefined ? null : w.percent_complete,
      percentCarried: w.percent_complete != null,
      sequence: w.sequence_number == null ? null : String(w.sequence_number),
      revision: w.record_revision == null ? null : String(w.record_revision),
      milestoneRows: Array.isArray(row && row.milestones) ? row.milestones.length : null,
      scopeRevision: row && row.scope && row.scope.project_revision != null
        ? String(row.scope.project_revision) : null,
    };
  });
}

/**
 * The payload's own figures, computed here instead of read from the resolver, so the two can disagree. The tree
 * is rebuilt from the answer's parent links with the same rules the screen documents: roots are the project-linked
 * nodes plus anything with no parent or a parent this read did not list, children follow their parent in payload
 * order, a chain that loops is printed once and labelled, and nothing is dropped.
 */
function recompute(read) {
  const nodes = foldNodes(read.nodes.body);
  const byId = new Map(nodes.map((n) => [n.id, n]));
  const kids = new Map();
  let parentMissing = 0;
  for (const n of nodes) {
    const known = Boolean(n.parent) && byId.has(n.parent);
    n.parentMissing = Boolean(n.parent) && !known;
    if (n.parentMissing) parentMissing += 1;
    const key = known ? n.parent : "";
    kids.set(key, [...(kids.get(key) || []), n]);
  }
  const order = new Map(nodes.map((n, i) => [n.id, i]));
  for (const list of kids.values()) list.sort((a, b) => order.get(a.id) - order.get(b.id));
  const roots = nodes.filter((n) => n.parentKind === "project" || !n.parent || !byId.has(n.parent));
  const rootsByParentKind = nodes.filter((n) => n.parentKind === "project").length;
  const walk = (node, depth, seen) => {
    const next = new Set(seen);
    next.add(node.id);
    const out = [];
    for (const child of kids.get(node.id) || []) {
      if (next.has(child.id)) continue;
      out.push({ id: child.id, depth: depth + 1 }, ...walk(child, depth + 1, next));
    }
    return out;
  };
  const tree = [];
  for (const root of roots) tree.push({ id: root.id, depth: 0 }, ...walk(root, 0, new Set()));
  const unreachable = new Set(nodes.map((n) => n.id));
  for (const entry of tree) unreachable.delete(entry.id);
  /* Two different figures, and the screen prints both: how many nodes the roots cannot reach, and how many chain
     heads are labelled at the top of the list. A two-node loop is two unreachable nodes and one labelled head. */
  const unreachableCount = unreachable.size;
  for (const n of nodes) {
    if (!unreachable.has(n.id)) continue;
    const chain = [{ id: n.id, depth: 0, detached: true }, ...walk(n, 0, new Set())];
    for (const entry of chain) unreachable.delete(entry.id);
    tree.push(...chain);
  }
  const maxDepth = tree.reduce((n, entry) => Math.max(n, entry.depth), 0);

  const scheduleRows = (((read.schedule || {}).body) || {}).activities;
  const scheduleAnswered = Array.isArray(scheduleRows);
  const activities = scheduleAnswered ? scheduleRows.map((row) => (row && row.activity) || row || {}) : [];
  const under = new Map();
  let activitiesCarryingNode = 0;
  let activitiesWithoutNode = 0;
  for (const a of activities) {
    const id = a.wbs_id == null || a.wbs_id === "" ? null : String(a.wbs_id);
    if (!id) continue;
    activitiesCarryingNode += 1;
    if (!byId.has(id)) { activitiesWithoutNode += 1; continue; }
    under.set(id, (under.get(id) || 0) + 1);
  }
  for (const n of nodes) n.activityCount = under.has(n.id) ? under.get(n.id) : (scheduleAnswered ? 0 : null);

  const statusCounts = {};
  const techniqueCounts = {};
  for (const n of nodes) {
    statusCounts[n.status || "—"] = (statusCounts[n.status || "—"] || 0) + 1;
    techniqueCounts[n.technique || "—"] = (techniqueCounts[n.technique || "—"] || 0) + 1;
  }
  const codeSeen = new Map();
  for (const n of nodes) codeSeen.set(n.code, (codeSeen.get(n.code) || 0) + 1);
  const duplicates = [...codeSeen.entries()].filter(([code, n]) => code !== null && n > 1);
  const percentNonNull = nodes.filter((n) => n.percentCarried);
  const milestoneRows = nodes.reduce((sum, n) => sum + (n.milestoneRows || 0), 0);
  return {
    nodes,
    ids: nodes.map((n) => n.id),
    tree,
    count: nodes.length,
    roots: roots.length,
    rootsByParentKind,
    maxDepth,
    detachedNodes: tree.filter((entry) => entry.detached).length,
    unreachableCount,
    parentMissing,
    duplicateIds: nodes.length - byId.size,
    statusCounts,
    techniqueCounts,
    duplicateCodeValues: duplicates.length,
    duplicateCodeExamples: duplicates.slice(0, 3).map(([code, n]) => `${code}×${n}`),
    maxCodeLength: nodes.reduce((n, node) => Math.max(n, node.code ? node.code.length : 0), 0),
    percentCarried: percentNonNull.length,
    percentTechniques: [...new Set(percentNonNull.map((n) => String(n.technique)))],
    milestoneRows,
    milestoneNodes: nodes.filter((n) => (n.milestoneRows || 0) > 0).length,
    milestonesCarried: nodes.length > 0 && nodes.every((n) => n.milestoneRows !== null),
    scheduleAnswered,
    activities: scheduleAnswered ? activities.length : null,
    activitiesCarryingNode: scheduleAnswered ? activitiesCarryingNode : null,
    activitiesWithoutNode,
    nodesWithActivities: scheduleAnswered ? nodes.filter((n) => (n.activityCount || 0) > 0).length : null,
    nodesWithoutActivities: scheduleAnswered ? nodes.filter((n) => n.activityCount === 0).length : null,
    byId,
    activityCountOf: (id) => (scheduleAnswered ? (under.get(id) || 0) : null),
    codeOf: (id) => { const n = byId.get(id); return n ? n.code : undefined; },
    nameOf: (id) => { const n = byId.get(id); return n ? n.name : undefined; },
    parentOf: (id) => { const n = byId.get(id); return n ? n.parent : undefined; },
    depthOf: (id) => (tree.find((entry) => entry.id === id) || {}).depth,
    percentOf: (id) => { const n = byId.get(id); return n ? n.percent : undefined; },
    milestonesOf: (id) => { const n = byId.get(id); return n ? n.milestoneRows : undefined; },
    matches: (query) => {
      const q = String(query || "").trim().toLowerCase();
      if (!q) return tree.map((entry) => entry.id);
      return tree.filter((entry) => {
        const n = byId.get(entry.id) || {};
        return `${entry.id} ${n.code || ""} ${n.name || ""}`.toLowerCase().includes(q);
      }).map((entry) => entry.id);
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

    await scenario("WB-SIGNIN", "a planner session is signed in on the served runtime", async () => {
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
      record("WB-SIGNIN-session-route-answers", settled === true, { before: signedIn, after: settled });
    });

    await scenario("WB-ENTRY", "the register names a project whose node read actually answers a hierarchy", async () => {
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
          const response = await fetch("/api/projects/" + encodeURIComponent(${JSON.stringify(id)}) + "/p6/wbs",
            { credentials: "same-origin", headers: { Accept: "application/json" }, cache: "no-store" });
          const body = await response.json().catch(() => null);
          return { status: response.status, rows: Array.isArray(body?.wbs_nodes) ? body.wbs_nodes.length : null,
            contract: body?.contract_version ?? null, code: body?.code ?? null };
        })()`, { awaitPromise: true });
        probed[id] = read;
      }
      observed.nodes_probe = probed;
      /* The tab is worth witnessing where the register is richest: the project with the most answered nodes gives
         the walk, the depth sentence and the duplicate-code rule real material rather than a one-level list. */
      const ranked = Object.entries(probed)
        .filter(([, read]) => read.status === 200 && read.rows > 0)
        .sort((a, b) => (b[1].rows - a[1].rows) || String(a[0]).localeCompare(String(b[0])));
      target = ranked.length ? ranked[0][0] : "";
      observed.target_rule = { ranked, chosen: target };
      record("WB-ENTRY-register-non-empty", Array.isArray(register) && register.length > 0, register);
      record("WB-ENTRY-a-node-read-answers-nodes", Boolean(target), probed);
      record("WB-ENTRY-the-answering-read-is-on-the-measured-contract",
        Boolean(target) && probed[target]?.contract === NODES_CONTRACT, probed[target]);
      record("WB-ENTRY-every-register-answer-is-a-json-envelope",
        Object.values(probed).every((read) => read.status >= 200 && read.status < 600
          && (read.contract !== null || read.code !== null)), probed);
      record("WB-ENTRY-the-target-is-the-richest-hierarchy-in-the-register",
        Boolean(target) && ranked.length > 0 && ranked[0][1].rows === Math.max(...Object.values(probed).map((r) => r.rows || 0)),
        { chosen: target, rows: probed[target]?.rows, all: Object.fromEntries(Object.entries(probed).map(([k, v]) => [k, v.rows])) });
    });

    await scenario("WB-ROUTES", "the two reads answer on their contracts, the per-node address answers 200, and the write address is named but never called", async () => {
      const read = await page.evaluate(`(async () => {
        const grab = async (path) => {
          const response = await fetch(path, { credentials: "same-origin", headers: { Accept: "application/json" }, cache: "no-store" });
          let body = null;
          try { body = await response.json(); } catch { body = null; }
          return { status: response.status, body };
        };
        const base = "/api/projects/" + encodeURIComponent(${JSON.stringify(target)});
        const [nodes, schedule] = await Promise.all([grab(base + "/p6/wbs"), grab(base + "/p6/activities")]);
        const list = (nodes.body && nodes.body.wbs_nodes) || [];
        const first = list[0] || {};
        const firstId = String((first.wbs || first).wbs_id || "");
        const [one, milestones] = await Promise.all([
          grab(base + "/p6/wbs/" + encodeURIComponent(firstId)),
          grab(base + "/p6/wbs/" + encodeURIComponent(firstId) + "/milestones"),
        ]);
        const members = new Set();
        /* The collection's own members, read off the answer the tab asked for. This set used to be filled from
           each row, so it measured the node DTO envelope (contract_version, kind, scope, wbs, milestones) and the
           two-member claim below could not hold no matter what the route answered. */
        const outer = new Set(Object.keys(nodes.body || {}));
        const parentKinds = {};
        const statuses = {};
        const techniques = {};
        let percentNonNull = 0;
        let milestoneMember = 0;
        let milestoneRows = 0;
        const codes = [];
        let longest = 0;
        for (const row of list) {
          const w = (row && row.wbs) || row || {};
          for (const key of Object.keys(w)) members.add(key);
          parentKinds[String(w.parent_kind)] = (parentKinds[String(w.parent_kind)] || 0) + 1;
          statuses[String(w.status)] = (statuses[String(w.status)] || 0) + 1;
          techniques[String(w.percent_complete_technique)] = (techniques[String(w.percent_complete_technique)] || 0) + 1;
          if (w.percent_complete != null) percentNonNull += 1;
          if (Array.isArray(row && row.milestones)) {
            milestoneMember += 1;
            milestoneRows += row.milestones.length;
          }
          if (w.code != null && w.code !== "") {
            codes.push(String(w.code));
            longest = Math.max(longest, String(w.code).length);
          }
        }
        const dupes = {};
        for (const code of codes) dupes[code] = (dupes[code] || 0) + 1;
        return {
          firstId,
          nodes: { status: nodes.status, contract: nodes.body?.contract_version ?? null, rows: list.length,
            top: [...outer].sort(), members: [...members].sort(),
            kind: first.kind ?? null, scope: first.scope ?? null,
            parentKinds, statuses, techniques, percentNonNull, milestoneMember, milestoneRows,
            duplicateCodes: Object.entries(dupes).filter(([, n]) => n > 1).map(([c, n]) => c + "\u00d7" + n),
            longest, codeSample: [...new Set(codes)].sort().slice(0, 8) },
          schedule: { status: schedule.status, contract: schedule.body?.contract_version ?? null,
            rows: ((schedule.body && schedule.body.activities) || []).length,
            wbsIds: [...new Set(((schedule.body && schedule.body.activities) || [])
              .map((row) => String(((row && row.activity) || row || {}).wbs_id ?? "")))].length },
          one: { status: one.status, kind: one.body?.kind ?? null, contract: one.body?.contract_version ?? null,
            wbsId: one.body?.wbs_id ?? null, members: Object.keys(one.body || {}).sort() },
          milestones: { status: milestones.status, kind: milestones.body?.kind ?? null,
            wbsId: milestones.body?.wbs_id ?? null,
            contract: milestones.body?.contract_version ?? null,
            members: Object.keys(milestones.body || {}).sort(),
            rows: Array.isArray(milestones.body?.milestones) ? milestones.body.milestones.length : null },
        };
      })()`, { awaitPromise: true });
      observed.routes = read;
      record("WB-ROUTES-nodes-answer-rows", read.nodes.status === 200 && read.nodes.rows > 0
        && read.nodes.contract === NODES_CONTRACT, { status: read.nodes.status, rows: read.nodes.rows,
        contract: read.nodes.contract });
      record("WB-ROUTES-the-collection-has-only-its-two-top-members",
        read.nodes.top.join(",") === "contract_version,wbs_nodes", read.nodes.top);
      record("WB-ROUTES-a-node-row-is-the-dto-the-resolver-reads",
        NODE_MEMBERS.every((member) => read.nodes.members.includes(member)), read.nodes.members);
      record("WB-ROUTES-a-node-row-carries-its-own-envelope",
        read.nodes.kind === "p6_wbs_master" && read.nodes.scope && read.nodes.scope.project_id === target
          && read.nodes.scope.project_revision != null, { kind: read.nodes.kind, scope: read.nodes.scope });
      record("WB-ROUTES-parent_kind-vocabulary-is-the-enumerated-one",
        Object.keys(read.nodes.parentKinds).every((k) => PARENT_KINDS.includes(k)), read.nodes.parentKinds);
      record("WB-ROUTES-status-vocabulary-is-the-enumerated-one",
        Object.keys(read.nodes.statuses).every((s) => STATUSES.includes(s)), read.nodes.statuses);
      record("WB-ROUTES-technique-vocabulary-is-the-enumerated-one",
        Object.keys(read.nodes.techniques).every((k) => TECHNIQUES.includes(k)), read.nodes.techniques);
      record("WB-ROUTES-percent-is-null-unless-the-technique-computes-one",
        read.nodes.percentNonNull === 0 || read.nodes.percentNonNull === (read.nodes.techniques.milestones || 0),
        { percentNonNull: read.nodes.percentNonNull, milestonesTechnique: read.nodes.techniques.milestones });
      record("WB-ROUTES-the-milestones-member-is-carried-on-every-node",
        read.nodes.milestoneMember === read.nodes.rows, { carried: read.nodes.milestoneMember,
        nodes: read.nodes.rows, rows: read.nodes.milestoneRows });
      record("WB-ROUTES-the-codes-are-the-register-s-own", read.nodes.codeSample.length > 0
        && read.nodes.longest > 0, { sample: read.nodes.codeSample, longest: read.nodes.longest,
        duplicates: read.nodes.duplicateCodes });
      record("WB-ROUTES-schedule-answers-rows", read.schedule.status === 200
        && read.schedule.contract === SCHEDULE_CONTRACT && read.schedule.rows > 0, read.schedule);
      record("WB-ROUTES-the-per-node-address-answers", read.one.status === 200 && read.one.kind === "p6_wbs_master",
        read.one);
      /* The sentence the gaps card prints about an address this tab never calls, witnessed on the runtime that
         has to support it. */
      record("WB-ROUTES-the-milestone-address-answers-200", read.milestones.status === 200
        && read.milestones.kind === "p6_wbs_milestones", read.milestones);
      record("WB-ROUTES-the-milestone-answer-is-the-address-it-was-asked-for",
        read.milestones.wbsId === read.firstId, { asked: read.firstId, answered: read.milestones.wbsId });
      const writes = requests.filter((entry) => entry.method !== "GET");
      observed.probe_writes = writes;
      record("WB-ROUTES-the-leg-never-sent-a-write", writes.length === 0, writes.slice(0, 4));
    });

    await scenario("WB-DOCUMENT", "the tab is opened the way a visitor opens it, and the hierarchy paints", async () => {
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
      await page.evaluate(`location.hash = "#/engineering/wbs"`);
      await page.waitFor(
        `(() => { const rows = document.querySelectorAll("tr.wbs-row"); return rows.length > 0
          || Boolean(document.querySelector(".state-box")); })()`,
        "the bound hierarchy or its frame paints",
        PAINT_WAIT,
      );
      const painted = await page.evaluate(`(() => ({
        route: location.hash,
        rows: document.querySelectorAll("tr.wbs-row").length,
        table: Boolean(document.querySelector("[data-wbs-tree]")),
        attrs: (() => { const t = document.querySelector("[data-wbs-tree]"); return t ? {
          nodes: t.dataset.wbsNodes, roots: t.dataset.wbsRoots, depth: t.dataset.wbsDepth, mode: t.dataset.wbsMode } : null; })(),
        modes: Array.from(document.querySelectorAll('[data-action="wbs-mode"]')).map((b) => b.dataset.mode),
        hasFilter: Boolean(document.querySelector('[data-field="wbsFilter"]')),
        skeleton: Boolean(document.querySelector(".skeleton")),
        stateBox: Boolean(document.querySelector(".state-box")),
      }))()`);
      observed.entered = painted;
      record("WB-DOCUMENT-route-is-the-wbs-tab", painted.route === "#/engineering/wbs", painted);
      record("WB-DOCUMENT-served-nodes-are-painted", painted.rows > 0, painted);
      record("WB-DOCUMENT-the-answer-painted-a-table-not-a-frame", painted.table && !painted.stateBox, painted);
      record("WB-DOCUMENT-the-table-declares-what-it-counted",
        Number(painted.attrs?.nodes) > 0 && Number(painted.attrs?.roots) > 0, painted.attrs);
      record("WB-DOCUMENT-the-tab-keeps-its-two-views-and-its-filter",
        painted.modes.join(",") === "tree,list" && painted.hasFilter, painted);
      loadCensus = requests.slice();
    });

    await scenario("WB-PAINT", "route JSON, resolver state and the painted rows are one answer", async () => {
      const read = await readTree(page, target);
      observed.paint = read;
      const truth = recompute(read.truth);
      observed.truth_census = { nodes: truth.count, roots: truth.roots, rootsByParentKind: truth.rootsByParentKind,
        maxDepth: truth.maxDepth, detached: truth.detachedNodes, unreachable: truth.unreachableCount,
        orphans: truth.parentMissing, duplicateIds: truth.duplicateIds,
        duplicateCodes: truth.duplicateCodeExamples, activities: truth.activities, percentCarried: truth.percentCarried };
      record("WB-PAINT-counts-agree", truth.ids.length === read.resolver.nodes.length
        && truth.ids.length === read.dom.rowCount && Number(read.dom.tableAttrs?.nodes) === truth.count,
        { route: truth.count, resolver: read.resolver.nodes.length, dom: read.dom.rowCount,
        table: read.dom.tableAttrs?.nodes });
      record("WB-PAINT-the-rows-are-the-nodes", read.resolver.reads?.rows === truth.count
        && read.resolver.reads?.rows === read.resolver.reads?.nodes,
        { rows: read.resolver.reads?.rows, nodes: read.resolver.reads?.nodes });
      record("WB-PAINT-every-printed-row-was-answered",
        read.dom.ids.every((id) => truth.ids.includes(id)) && truth.ids.every((id) => read.dom.ids.includes(id)),
        { printed_not_answered: read.dom.ids.filter((id) => !truth.ids.includes(id)).slice(0, 4),
        answered_not_printed: truth.ids.filter((id) => !read.dom.ids.includes(id)).slice(0, 4) });
      record("WB-PAINT-no-node-is-printed-twice",
        new Set(read.dom.ids).size === read.dom.ids.length, { rows: read.dom.ids.length,
        distinct: new Set(read.dom.ids).size });
      record("WB-PAINT-the-order-is-the-answers-own-walk",
        JSON.stringify(read.dom.ids) === JSON.stringify(truth.tree.map((entry) => entry.id)),
        { printed: read.dom.ids.slice(0, 6), recomputed: truth.tree.slice(0, 6).map((e) => e.id) });
      record("WB-PAINT-every-parent-precedes-its-child", truth.tree.every((entry, index) => {
        const parent = truth.parentOf(entry.id);
        if (!parent || !truth.byId.has(parent)) return true;
        return truth.tree.findIndex((e) => e.id === parent) < index;
      }), truth.tree.filter((entry) => {
        const parent = truth.parentOf(entry.id);
        return parent && truth.byId.has(parent)
          && truth.tree.findIndex((e) => e.id === parent) > truth.tree.findIndex((e) => e.id === entry.id);
      }).slice(0, 4));
      const depthMismatch = read.dom.rows.filter((row) => String(row.depth) !== String(truth.depthOf(row.id)));
      record("WB-PAINT-the-depth-is-the-walk-s-own", read.resolver.reads?.maxDepth === truth.maxDepth
        && depthMismatch.length === 0, { printed: depthMismatch.slice(0, 4).map((r) => [r.id, r.depth]),
        recomputed: truth.maxDepth });
      const samples = [read.dom.rows[0], read.dom.rows[Math.floor((read.dom.rows.length - 1) / 2)],
        read.dom.rows.find((row) => truth.parentOf(row.id) && truth.byId.has(truth.parentOf(row.id))),
        read.dom.rows.find((row) => (truth.activityCountOf(row.id) || 0) > 0)].filter((row) => row && row.id);
      observed.sampled_rows = samples.map((row) => ({ id: row.id, depth: row.depth, cells: row.cells.map((c) => c.text) }));
      const codeChecks = samples.map((row) => ({ id: row.id, span: row.codeSpan, route: truth.codeOf(row.id) }));
      /* The code is printed in its own span, so the comparison is exact rather than a substring of the cell:
         a null code has to leave the span empty, and a code that is a prefix of another node's cannot pass on
         that other row's text. */
      record("WB-PAINT-the-code-column-is-the-served-code",
        codeChecks.length > 0 && codeChecks.every((entry) => (entry.route === null
          ? !String(entry.span ?? "").trim()
          : String(entry.span ?? "").trim() === String(entry.route))), codeChecks);
      const nameChecks = samples.map((row) => ({ id: row.id, route: truth.nameOf(row.id),
        printed: row.cells[1].text }));
      record("WB-PAINT-the-name-column-is-the-served-name",
        nameChecks.every((entry) => entry.route === null || String(entry.printed).includes(String(entry.route))),
        nameChecks.slice(0, 3));
      record("WB-PAINT-the-id-column-is-the-served-id",
        samples.every((row) => row.cells[2].text.includes(row.id)), samples.map((row) => row.cells[2].text).slice(0, 3));
      record("WB-PAINT-the-parent-column-is-the-served-parent",
        samples.every((row) => {
          const parent = truth.parentOf(row.id);
          return !parent || row.cells[5].text.includes(String(parent));
        }), samples.map((row) => [row.id, truth.parentOf(row.id), row.cells[5].text]).slice(0, 3));
      record("WB-PAINT-the-activity-count-is-the-schedule-join",
        samples.every((row) => row.cells[3].text.includes(String(truth.activityCountOf(row.id)))),
        samples.map((row) => [row.id, row.cells[3].text, truth.activityCountOf(row.id)]).slice(0, 4));
      record("WB-PAINT-the-milestone-column-is-the-member-s-own-length",
        samples.every((row) => {
          const carried = truth.milestonesOf(row.id);
          return carried === null ? row.cells[10].text.includes("member absent")
            : row.cells[10].text === String(carried);
        }),
        samples.map((row) => [row.id, row.cells[10].text, truth.milestonesOf(row.id)]).slice(0, 4));
      record("WB-PAINT-the-status-badge-is-the-served-status",
        read.dom.rows.every((row) => row.status === String(truth.byId.get(row.id)?.status ?? "")),
        read.dom.rows.filter((row) => row.status !== String(truth.byId.get(row.id)?.status ?? "")).slice(0, 3));
      record("WB-PAINT-the-panel-opens-on-a-node-the-read-answered",
        Boolean(read.dom.panelAttrs) && truth.ids.includes(read.dom.panelAttrs.id), read.dom.panelAttrs);
      record("WB-PAINT-the-panel-carries-the-served-fields",
        read.dom.panelAttrs && read.dom.panelAttrs.status === String(truth.byId.get(read.dom.panelAttrs.id)?.status ?? "")
          && read.dom.panelAttrs.technique === String(truth.byId.get(read.dom.panelAttrs.id)?.technique ?? "")
          && read.dom.panelAttrs.percent === String(truth.percentOf(read.dom.panelAttrs.id) ?? ""),
        read.dom.panelAttrs);
      record("WB-PAINT-the-project-on-the-page-is-the-served-one",
        read.resolver.projectId === target && read.dom.pageText.includes(target),
        { resolver: read.resolver.projectId, printed: read.dom.pageText.slice(0, 80) });
      record("WB-PAINT-the-read-is-not-marked-synthetic", read.resolver.synthetic === false
        && read.resolver.pending === false && read.resolver.contract === NODES_CONTRACT,
        { synthetic: read.resolver.synthetic, pending: read.resolver.pending, contract: read.resolver.contract });
      record("WB-PAINT-both-frames-are-ready", read.sections?.wbs?.state === "ready"
        && read.sections?.activities?.state === "ready", read.sections);
      record("WB-PAINT-the-header-answers-none-of-the-undelivered-columns",
        read.dom.headers.length === 11 && read.dom.headers.every((h) => !NOT_ANSWERED.includes(h)),
        read.dom.headers);
    });

    await scenario("WB-CENSUS", "the figures printed on the page are recomputable from the payload", async () => {
      const read = observed.paint;
      const truth = recompute(read.truth);
      const r = read.resolver.reads || {};
      record("WB-CENSUS-the-read-census-is-the-answers-own",
        r.nodes === truth.count && r.roots === truth.roots && r.rootsByParentKind === truth.rootsByParentKind
          && r.maxDepth === truth.maxDepth && r.rows === truth.tree.length,
        { resolver: r, recomputed: { nodes: truth.count, roots: truth.roots, byLink: truth.rootsByParentKind,
          depth: truth.maxDepth, rows: truth.tree.length } });
      record("WB-CENSUS-no-node-is-unreachable-or-orphan-in-this-register",
        r.detachedNodes === truth.unreachableCount && r.parentMissing === truth.parentMissing
          && r.duplicateIds === truth.duplicateIds,
        { resolver: { detached: r.detachedNodes, orphans: r.parentMissing, dupIds: r.duplicateIds },
        recomputed: { unreachable: truth.unreachableCount, heads: truth.detachedNodes,
          orphans: truth.parentMissing, dupIds: truth.duplicateIds } });
      record("WB-CENSUS-the-detached-and-orphan-rows-are-labelled",
        read.dom.rows.filter((row) => row.detached === "true").length === truth.detachedNodes
          && read.dom.rows.filter((row) => row.orphan === "true").length === truth.parentMissing,
        { labelled: read.dom.rows.filter((row) => row.detached === "true" || row.orphan === "true").length,
        recomputed: truth.detachedNodes + truth.parentMissing });
      record("WB-CENSUS-the-shape-sentence-states-those-figures",
        read.dom.shapeText.includes(`${truth.roots} roots (${truth.rootsByParentKind} by parent_kind)`)
          && read.dom.shapeText.includes(`deepest chain ${truth.maxDepth}`)
          && read.dom.shapeText.includes(`${truth.tree.length} rows printed`)
          && read.dom.shapeText.includes(`${truth.unreachableCount} unreachable from a root`),
        read.dom.shapeText.slice(0, 220));
      record("WB-CENSUS-status-census-is-the-answers-own",
        JSON.stringify(read.resolver.statuses) === JSON.stringify(truth.statusCounts),
        { resolver: read.resolver.statuses, recomputed: truth.statusCounts });
      record("WB-CENSUS-technique-census-is-the-answers-own",
        JSON.stringify(read.resolver.techniques) === JSON.stringify(truth.techniqueCounts),
        { resolver: read.resolver.techniques, recomputed: truth.techniqueCounts });
      record("WB-CENSUS-the-tally-line-on-the-page-states-those-counts",
        Object.entries(truth.statusCounts).every(([k, n]) => read.dom.tallyText.includes(`${k} ${n}`))
          && Object.entries(truth.techniqueCounts).every(([k, n]) => read.dom.tallyText.includes(`${k} ${n}`)),
        read.dom.tallyText.slice(0, 200));
      record("WB-CENSUS-the-schedule-join-is-the-answers-own",
        r.activities === truth.activities && r.activitiesCarryingNode === truth.activitiesCarryingNode
          && r.activitiesWithoutNode === truth.activitiesWithoutNode
          && r.nodesWithActivities === truth.nodesWithActivities
          && r.nodesWithoutActivities === truth.nodesWithoutActivities,
        { resolver: r, recomputed: { activities: truth.activities, carrying: truth.activitiesCarryingNode,
          outside: truth.activitiesWithoutNode, with: truth.nodesWithActivities, without: truth.nodesWithoutActivities } });
      record("WB-CENSUS-the-count-line-on-the-page-states-the-join",
        read.dom.countCensusText.includes(`${truth.activities} activity rows read`)
          && read.dom.countCensusText.includes(`${truth.activitiesCarryingNode} named a node`)
          && read.dom.countCensusText.includes(`${truth.nodesWithActivities} of ${truth.count} nodes have rows under them`)
          && read.dom.countCensusText.includes(`${truth.activitiesWithoutNode} name a node this read did not list`),
        read.dom.countCensusText.slice(0, 240));
      record("WB-CENSUS-the-counts-card-answers-because-the-schedule-did",
        read.dom.countsAnswered === String(truth.scheduleAnswered)
          && read.resolver.countsAnswered === truth.scheduleAnswered,
        { card: read.dom.countsAnswered, resolver: read.resolver.countsAnswered, route: truth.scheduleAnswered });
      record("WB-CENSUS-duplicate-codes-are-the-answers-own",
        r.duplicateCodeValues === truth.duplicateCodeValues
          && JSON.stringify(r.duplicateCodeExamples || []) === JSON.stringify(truth.duplicateCodeExamples)
          && r.maxCodeLength === truth.maxCodeLength,
        { resolver: { values: r.duplicateCodeValues, examples: r.duplicateCodeExamples, longest: r.maxCodeLength },
        recomputed: { values: truth.duplicateCodeValues, examples: truth.duplicateCodeExamples, longest: truth.maxCodeLength } });
      record("WB-CENSUS-the-duplicate-sentence-is-printed-exactly-when-there-are-duplicates",
        read.dom.provenanceText.includes("code value is used by more than one node") === (truth.duplicateCodeValues > 0)
          && (truth.duplicateCodeValues === 0
            || truth.duplicateCodeExamples.every((example) => read.dom.provenanceText.includes(example))),
        read.dom.provenanceText.slice(0, 240));
      record("WB-CENSUS-the-provenance-names-both-reads-and-their-statuses",
        read.dom.provenanceText.includes("/p6/wbs read " + truth.count)
          && read.dom.provenanceText.includes("/p6/activities read " + truth.activities)
          && read.dom.provenanceText.includes("status " + read.truth.nodes.status)
          && read.dom.provenanceText.includes("status " + read.truth.schedule.status)
          && read.dom.provenanceText.includes("Nothing is merged with the sample set"),
        read.dom.provenanceText.slice(0, 240));
      record("WB-CENSUS-the-card-head-names-the-read-it-is-standing-on",
        read.dom.cardHeadText.includes(NODES_CONTRACT) && read.dom.cardHeadText.includes(target),
        read.dom.cardHeadText.slice(0, 200));
    });

    await scenario("WB-PERCENT", "a percentage appears only where the answer computed one", async () => {
      const read = observed.paint;
      const truth = recompute(read.truth);
      const r = read.resolver.reads || {};
      record("WB-PERCENT-the-carried-count-is-the-answer-s-own", r.percentCarried === truth.percentCarried,
        { resolver: r.percentCarried, recomputed: truth.percentCarried, nodes: truth.count });
      record("WB-PERCENT-a-null-percentage-is-kept-null",
        read.resolver.nodes.filter((n) => n.percent === null).length === truth.count - truth.percentCarried,
        { nulls: read.resolver.nodes.filter((n) => n.percent === null).length,
        expected: truth.count - truth.percentCarried });
      const zeroPainted = read.dom.rows.filter((row) => {
        const cell = row.cells[9].text;
        return truth.percentCarried === 0 && /(^|\D)0(\.0+)?\s*%?($|\D)/.test(cell);
      });
      record("WB-PERCENT-no-zero-is-painted-where-the-read-computed-none",
        truth.percentCarried > 0 || zeroPainted.length === 0,
        zeroPainted.slice(0, 4).map((row) => [row.id, row.cells[9].text]));
      const nullRows = read.dom.rows.filter((row) => truth.percentOf(row.id) == null);
      const naRows = nullRows.filter((row) => row.cells[9].text.includes("not answered"));
      /* No escape hatch: the register this leg targets answers no percentage at all, so the wording is checked on
         every row and a painted skeleton would fail here rather than pass vacuously. */
      record("WB-PERCENT-the-absence-is-said-in-words",
        nullRows.length === truth.count - truth.percentCarried && nullRows.length > 0
          && naRows.length === nullRows.length,
        { nulls: nullRows.length, worded: naRows.length,
        sample: nullRows.slice(0, 3).map((row) => row.cells[9].text) });
      record("WB-PERCENT-the-gaps-card-states-carried-of-total",
        read.dom.gapsText.includes(`${truth.percentCarried} of ${truth.count} nodes arrived with a percent_complete`),
        read.dom.gapsText.slice(0, 240));
      record("WB-PERCENT-only-the-milestones-technique-could-ever-carry-one",
        truth.percentCarried === 0 || truth.percentTechniques.every((k) => k === "milestones"),
        { techniques: truth.percentTechniques, carried: truth.percentCarried });
      record("WB-PERCENT-the-four-undelivered-fields-are-listed-as-unanswered",
        read.dom.gapsText.includes("the read answers none") && !NOT_ANSWERED.some((h) => read.dom.headers.includes(h)),
        { gaps: read.dom.gapsText.slice(0, 160), headers: read.dom.headers });
    });

    await scenario("WB-MILESTONES", "an empty member is an empty member, and the address that would fill it is named without a placeholder", async () => {
      const read = observed.paint;
      const truth = recompute(read.truth);
      const r = read.resolver.reads || {};
      record("WB-MILESTONES-the-member-is-carried-on-every-node",
        r.milestonesCarried === true && truth.milestonesCarried === true,
        { resolver: r.milestonesCarried, recomputed: truth.milestonesCarried });
      record("WB-MILESTONES-the-row-and-node-counts-are-the-answer-s-own",
        r.milestoneRows === truth.milestoneRows && r.milestoneNodes === truth.milestoneNodes,
        { resolver: { rows: r.milestoneRows, nodes: r.milestoneNodes },
        recomputed: { rows: truth.milestoneRows, nodes: truth.milestoneNodes } });
      record("WB-MILESTONES-an-empty-member-is-not-printed-as-a-missing-one",
        read.dom.rows.every((row) => row.cells[10].text.includes("member absent") === false),
        read.dom.rows.slice(0, 3).map((row) => row.cells[10].text));
      record("WB-MILESTONES-the-gaps-card-states-the-carried-rows",
        read.dom.gapsText.includes(`carried ${truth.milestoneRows} milestone rows over ${truth.milestoneNodes} nodes`),
        read.dom.gapsText.slice(0, 260));
      /* The address the sentence names is path-shaped, so the tab prints the pattern rather than a value it never
         read. A leftover `{...}` anywhere in the document is the same class of defect. */
      record("WB-MILESTONES-the-address-is-named-with-its-parameter",
        read.dom.gapsText.includes("/p6/wbs/:wbs_id/milestones"), read.dom.gapsText.slice(0, 260));
      record("WB-MILESTONES-no-unfilled-placeholder-reaches-the-page",
        !/\{\w+\}/.test(read.dom.pageText), (read.dom.pageText.match(/\{\w+\}/g) || []).slice(0, 4));
      /* The paint collector keeps the raw {status, body} pair a grab returns, so the envelope this claim reads
         lives under body - the WB-ROUTES probe normalises it and this one does not. */
      record("WB-MILESTONES-the-milestone-address-answered-this-very-session",
        read.truth.milestones.status === 200 && read.truth.milestones.body?.kind === "p6_wbs_milestones",
        { status: read.truth.milestones.status, kind: read.truth.milestones.body?.kind,
        rows: Array.isArray(read.truth.milestones.body?.milestones)
          ? read.truth.milestones.body.milestones.length : null });
    });

    await scenario("WB-REFUSAL", "a read that answered is not framed as a refusal, and no invented code reaches the page", async () => {
      const read = observed.paint;
      record("WB-REFUSAL-the-answered-schedule-is-not-refused",
        read.resolver.refused?.activities === null && read.resolver.scheduleError === null,
        { refused: read.resolver.refused, error: read.resolver.scheduleError });
      record("WB-REFUSAL-the-answered-nodes-carry-no-error", read.resolver.nodeError === null
        && read.resolver.status === "ready", { nodeError: read.resolver.nodeError, status: read.resolver.status });
      record("WB-REFUSAL-the-writes-card-states-the-address-and-sends-nothing",
        read.dom.writesText.includes("POST") && read.dom.writesText.includes("/p6/wbs")
          && read.dom.writesText.includes("non-GET requests this screen sent: 0"), read.dom.writesText.slice(0, 240));
      record("WB-REFUSAL-the-write-address-is-the-one-the-unit-measured",
        (read.resolver.writes?.route || "").includes("POST") && read.resolver.writes?.attempted === false,
        read.resolver.writes);
      record("WB-REFUSAL-no-invented-fault-code-is-on-the-page",
        !["CONTRACT_MISMATCH", "SOURCE_UNREACHABLE", "WBS_MASTER_UNAVAILABLE"].some((code) => read.dom.pageText.includes(code)),
        ["CONTRACT_MISMATCH", "SOURCE_UNREACHABLE", "WBS_MASTER_UNAVAILABLE"].filter((code) => read.dom.pageText.includes(code)));
      record("WB-REFUSAL-the-open-questions-are-listed", read.dom.openText.length > 40, read.dom.openText.slice(0, 160));
    });

    await scenario("WB-VIEW", "the two views, the filter and the selection change the paint and ask the runtime nothing", async () => {
      const before = observed.paint;
      const truth = recompute(before.truth);
      requests.length = 0;
      const listMode = await page.evaluate(`(() => {
        const button = document.querySelector('[data-action="wbs-mode"][data-mode="list"]');
        if (!button) return { clicked: false };
        button.click();
        const rows = Array.from(document.querySelectorAll("tr.wbs-row"));
        const table = document.querySelector("[data-wbs-tree]");
        return {
          clicked: true,
          rows: rows.length,
          ids: rows.map((row) => row.dataset.id),
          mode: table ? table.dataset.wbsMode : null,
          pads: [...new Set(rows.map((row) => getComputedStyle(row.children[0]).paddingInlineStart))],
          pressed: Array.from(document.querySelectorAll('[data-action="wbs-mode"]'))
            .map((b) => [b.dataset.mode, b.getAttribute("aria-pressed")]),
        };
      })()`);
      observed.list_mode = listMode;
      record("WB-VIEW-list-mode-prints-every-answered-node",
        listMode.clicked && listMode.rows === truth.count
          && JSON.stringify(listMode.ids) === JSON.stringify(truth.tree.map((e) => e.id)),
        { printed: listMode.rows, recomputed: truth.count });
      record("WB-VIEW-list-mode-says-so-on-the-table", listMode.mode === "list", listMode.mode);
      record("WB-VIEW-list-mode-drops-the-indent", listMode.pads.length === 1, listMode.pads);
      record("WB-VIEW-the-mode-segment-answers",
        JSON.stringify(listMode.pressed) === JSON.stringify([["tree", "false"], ["list", "true"]]), listMode.pressed);
      record("WB-VIEW-switching-the-view-costs-no-read",
        requests.filter((entry) => entry.url.includes("/p6/")).length === 0,
        requests.filter((entry) => entry.url.includes("/p6/")));
      const treeMode = await page.evaluate(`(() => {
        document.querySelector('[data-action="wbs-mode"][data-mode="tree"]').click();
        const rows = Array.from(document.querySelectorAll("tr.wbs-row"));
        return {
          rows: rows.length,
          pads: [...new Set(rows.map((row) => getComputedStyle(row.children[0]).paddingInlineStart))],
          mode: document.querySelector("[data-wbs-tree]").dataset.wbsMode,
        };
      })()`);
      observed.tree_mode = treeMode;
      record("WB-VIEW-tree-mode-restores-the-hierarchy", treeMode.rows === truth.count && treeMode.mode === "tree",
        treeMode);
      record("WB-VIEW-the-indent-follows-the-answer-s-depth", treeMode.pads.length === truth.maxDepth + 1,
        { pads: treeMode.pads, depth: truth.maxDepth });
      const deep = truth.tree.find((entry) => entry.depth === truth.maxDepth) || truth.tree[1] || truth.tree[0] || {};
      const filtered = await page.evaluate(`(() => {
        const input = document.querySelector('[data-field="wbsFilter"]');
        if (!input) return { typed: false };
        input.value = ${JSON.stringify(deep.id)};
        input.dispatchEvent(new Event("input", { bubbles: true }));
        const rows = Array.from(document.querySelectorAll("tr.wbs-row"));
        return {
          typed: true, value: input.value, rows: rows.length, ids: rows.map((row) => row.dataset.id),
          note: (document.querySelector("[data-wbs-provenance]") || {}).textContent
            ? document.querySelector("[data-wbs-provenance]").textContent.replace(/\\s+/g, " ").trim() : "",
        };
      })()`);
      observed.filter = { fragment: deep.id, ...filtered };
      const matches = truth.matches(deep.id);
      record("WB-VIEW-the-filter-narrows-to-answered-nodes",
        filtered.typed && filtered.rows === matches.length && matches.length > 0 && matches.length < truth.count,
        { printed: filtered.rows, recomputed: matches.length, served: truth.count, fragment: deep.id });
      record("WB-VIEW-the-filter-note-states-shown-of-total",
        filtered.note.includes(`the filter shows ${matches.length} of ${truth.count} nodes`),
        filtered.note.slice(-160));
      record("WB-VIEW-the-filter-costs-no-read",
        requests.filter((entry) => entry.url.includes("/p6/")).length === 0,
        requests.filter((entry) => entry.url.includes("/p6/")));
      const cleared = await page.evaluate(`(() => {
        const input = document.querySelector('[data-field="wbsFilter"]');
        input.value = "";
        input.dispatchEvent(new Event("input", { bubbles: true }));
        return { rows: document.querySelectorAll("tr.wbs-row").length,
          note: (document.querySelector("[data-wbs-provenance]") || {}).textContent.replace(/\\s+/g, " ").trim() };
      })()`);
      record("WB-VIEW-clearing-the-filter-returns-every-node", cleared.rows === truth.count, cleared.rows);
      record("WB-VIEW-the-filter-note-goes-away-with-the-filter",
        !cleared.note.includes("the filter shows"), cleared.note.slice(-120));
      const pick = truth.tree[Math.min(truth.tree.length - 1, truth.maxDepth + 1)] || truth.tree[0] || {};
      const selected = await page.evaluate(`(() => {
        const row = document.querySelector('tr.wbs-row[data-id="' + CSS.escape(${JSON.stringify(pick.id)}) + '"]');
        if (!row) return { clicked: false };
        row.click();
        const panel = document.querySelector("[data-wbs-panel]");
        return { clicked: true, panel: panel ? panel.dataset.wbsId : null,
          selected: document.querySelectorAll('tr.wbs-row[data-selected="true"]').length,
          panelText: panel ? panel.textContent.replace(/\\s+/g, " ").trim() : "" };
      })()`);
      observed.selection = { pick: pick.id, ...selected };
      record("WB-VIEW-clicking-a-row-opens-that-node", selected.clicked && selected.panel === pick.id, selected);
      record("WB-VIEW-one-row-is-marked-selected", selected.selected === 1, selected.selected);
      /* A field the answer left null is worded as an absence on this card, so the harness asks for that
         wording instead of for the string "null"; a field the answer filled has to appear verbatim. */
      const picked = truth.byId.get(pick.id) || {};
      const factPrinted = (value) => (value == null || value === ""
        ? selected.panelText.includes("not answered")
        : selected.panelText.includes(String(value)));
      record("WB-VIEW-the-panel-repeats-the-served-identity",
        selected.panelText.includes(String(pick.id)) && factPrinted(picked.name) && factPrinted(picked.code)
          && factPrinted(picked.status),
        { panel: selected.panelText.slice(0, 200), picked: { id: pick.id, name: picked.name, code: picked.code } });
      record("WB-VIEW-the-panel-facts-are-the-answer-s-own",
        factPrinted(picked.sequence) && factPrinted(picked.revision) && factPrinted(picked.scopeRevision)
          && factPrinted(picked.parent) && factPrinted(picked.technique),
        { pick: pick.id, node: { sequence: picked.sequence, revision: picked.revision,
          scopeRevision: picked.scopeRevision, parent: picked.parent, technique: picked.technique },
        panel: selected.panelText.slice(0, 220) });
      record("WB-VIEW-selecting-a-node-costs-no-read",
        requests.filter((entry) => entry.url.includes("/p6/")).length === 0,
        requests.filter((entry) => entry.url.includes("/p6/")));
    });

    await scenario("WB-CHIP", "the bound tab carries the live label, and the sample tab beside it does not", async () => {
      await page.evaluate(`location.hash = "#/engineering/wbs"`);
      await page.waitFor(`document.querySelectorAll("tr.wbs-row").length > 0`,
        "the bound hierarchy is on screen before its label is read", PAINT_WAIT);
      const live = await page.evaluate(`(() => ({
        chip: (document.querySelector(".statusbar__demo") || {}).textContent || "",
        meta: (document.querySelector("#statusbar-meta") || {}).textContent || "",
        nav: (() => { const c = document.querySelector('.eng-nav a[href="#/engineering/wbs"] .count');
          return c ? c.textContent.trim() : null; })(),
      }))()`);
      observed.chip_wbs = live;
      const truth = recompute(observed.paint.truth);
      record("WB-CHIP-wbs-tab-is-labelled-live", !/demo|sample|نمونه/i.test(live.chip), live.chip);
      record("WB-CHIP-wbs-tab-carries-the-served-project", live.meta.includes(target), live.meta);
      record("WB-CHIP-the-nav-count-is-the-answered-nodes",
        Number(String(live.nav || "").replace(/[^\d]/g, "")) === truth.count, { chip: live.nav, route: truth.count });
      /* And the sibling moves again. Map item 25 bound the gantt route, item 26 the relationships network,
         and item 28 the calendars register - each deleted the authored table this leg stepped to next.
         Progress is the sample side now: it paints the module's own milestones and legend over the
         prototype's curve, and holds no served node, no `data-wbs-tree` and no bound row of any kind.
         The claim is the one the pair can make: sample in, sample drawn, nothing asked. */
      await page.evaluate(`location.hash = "#/engineering/progress"`);
      await page.waitFor(
        `(() => document.querySelectorAll(".detail-table tbody tr").length > 0 && document.querySelectorAll(".legend-item").length > 0)()`,
        "the progress tab paints its authored milestones", PAINT_WAIT,
      );
      const sibling = await page.evaluate(`(() => ({
        chip: (document.querySelector(".statusbar__demo") || {}).textContent || "",
        boundRows: document.querySelectorAll("tr.wbs-row").length,
        wbsTree: Boolean(document.querySelector("[data-wbs-tree]")),
        authored: document.querySelectorAll(".detail-table tbody tr").length,
      }))()`);
      observed.chip_sibling = sibling;
      record("WB-CHIP-sibling-tab-is-labelled-sample", /demo|sample|نمونه/i.test(sibling.chip), sibling.chip);
      record("WB-CHIP-sibling-tab-holds-no-bound-rows",
        sibling.boundRows === 0 && !sibling.wbsTree && sibling.authored > 0, sibling);
      await page.evaluate(`location.hash = "#/engineering/wbs"`);
      await page.waitFor(`document.querySelectorAll("tr.wbs-row").length > 0`,
        "the hierarchy repaints when the tab is re-entered", PAINT_WAIT);
      const back = await page.evaluate(`(() => ({
        chip: (document.querySelector(".statusbar__demo") || {}).textContent || "",
        rows: document.querySelectorAll("tr.wbs-row").length,
      }))()`);
      record("WB-CHIP-returning-restores-the-live-label",
        !/demo|sample|نمونه/i.test(back.chip) && back.rows > 0, back);
    });

    await scenario("WB-CLEAN", "no authored hierarchy reaches the bound document, and the load stays two GETs", async () => {
      const read = observed.paint;
      const hits = INVENTED.filter((token) => read.dom.pageText.includes(token));
      record("WB-CLEAN-document-free-of-authored-nodes", hits.length === 0, hits);
      record("WB-CLEAN-no-sample-id-or-code-is-a-printed-row",
        read.dom.ids.every((id) => !read.dom.sampleIds.includes(id))
          && read.dom.rows.every((row) => read.dom.sampleCodes.every((code) => !row.cells[0].text.includes(code))),
        { sampleIds: read.dom.sampleIds.slice(0, 6), printed: read.dom.ids.slice(0, 6) });
      record("WB-CLEAN-writes-are-refused-not-offered",
        read.dom.writeActions.filter((a) => a !== "wbs-mode").length === 0 && read.dom.lockedWrites >= 3,
        { actions: read.dom.writeActions, locked: read.dom.lockedWrites });
      const writes = requests.filter((entry) => entry.method !== "GET");
      const loadWrites = (loadCensus || []).filter((entry) => entry.method !== "GET");
      record("WB-CLEAN-no-write-was-ever-sent", writes.length === 0 && loadWrites.length === 0,
        { run: writes.slice(0, 3), load: loadWrites.slice(0, 3) });
      const census = (loadCensus || []).filter((entry) => entry.url.includes("/p6/"))
        .map((entry) => entry.url.slice(entry.url.indexOf("/p6/")).split("?")[0]);
      observed.load_family = census;
      record("WB-CLEAN-the-tab-asked-exactly-two-route-addresses",
        [...new Set(census)].sort().join(",") === "/p6/activities,/p6/wbs", census);
      record("WB-CLEAN-the-load-never-went-down-a-node-path",
        /* A collection address is three segments ("/p6/wbs"); a node address is four and a milestone address
           five. The threshold used to be two, which the load's own two collections tripped every time, so the
           check failed on exactly the census its neighbour pins as correct. */
        census.filter((path) => path.split("/").length > 3).length === 0, census);
      record("WB-CLEAN-the-load-asked-no-query",
        (loadCensus || []).every((entry) => !/\?/.test(entry.url.slice(entry.url.indexOf("/p6/")))),
        (loadCensus || []).map((entry) => entry.url).filter((url) => url.includes("/p6/") && url.includes("?")));
      /* The tab counts the nodes it was answered, not the rows this file happened to look at: a collection of one
         or two would be the harness's probes showing through into the census. */
      record("WB-CLEAN-the-card-does-not-count-its-own-probes",
        read.resolver.reads?.nodes === recompute(read.truth).count && read.resolver.reads?.nodes > 2,
        { nodes: read.resolver.reads?.nodes });
    });

    await scenario("WB-RELOAD", "a fresh document load restores the window the visitor left on this tab", async () => {
      const panelId = observed.paint.dom.panelAttrs?.id || "";
      const deepHref = `${baseUrl}/identity/?project=${encodeURIComponent(target)}#/engineering/wbs`;
      exceptions.length = 0;
      consoleErrors.length = 0;
      const seedWindow = `(() => {
        const key = "cubi-design-proto:eng-view:v1";
        const stored = JSON.parse(sessionStorage.getItem(key) || "{}");
        stored.wbs = { mode: "list", sel: ${JSON.stringify(panelId)}, filter: "" };
        sessionStorage.setItem(key, JSON.stringify(stored));
        return { key, wbs: stored.wbs };
      })()`;
      const seeded = await page.evaluate(seedWindow);
      observed.reload_seed = seeded;
      const snapshot = `(() => {
        const table = document.querySelector("[data-wbs-tree]");
        const panel = document.querySelector("[data-wbs-panel]");
        return {
          href: location.href,
          hash: location.hash,
          rows: document.querySelectorAll("tr.wbs-row").length,
          mode: table ? table.dataset.wbsMode : null,
          selected: document.querySelectorAll('tr.wbs-row[data-selected="true"]').length,
          pads: table ? [...new Set(Array.from(table.querySelectorAll("tr.wbs-row"))
            .map((row) => getComputedStyle(row.children[0]).paddingInlineStart))] : [],
          panel: panel ? panel.dataset.wbsId : null,
          skeleton: Boolean(document.querySelector(".skeleton")),
          stateBox: Boolean(document.querySelector(".state-box")),
          stored: (JSON.parse(sessionStorage.getItem("cubi-design-proto:eng-view:v1") || "{}").wbs) || null,
        };
      })()`;
      /* (a) The reload a visitor performs from the address the shell links to. `identity/bridge.js` resolves the
         path-shaped deep link while the module is still evaluating and writes the hash from it, so
         `/identity/workbench?project=…#/engineering/wbs` returns the visitor to the Workbench they navigated away
         from. That is a real cost of the address design, already registered under map item 22; it is measured
         again here on this tab rather than steered around. */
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
      record("WB-RELOAD-the-document-boots-again", booted === true, snapped);
      record("WB-RELOAD-boot-survives-a-stored-wbs-window", exceptions.length === 0, exceptions.slice(0, 3));
      record("WB-RELOAD-no-console-fault-on-boot", consoleErrors.length === 0, consoleErrors.slice(0, 3));
      record("WB-RELOAD-a-path-shaped-address-returns-its-own-environment",
        snapped.hash === "#/workbench" && snapped.rows === 0,
        { before: hrefBefore, after: snapped, because: "identity/bridge.js writes the hash from the path" });
      /* (b) The same fresh document load on the address the tab's route lives in: `/identity/` carries no
         path-shaped environment, so nothing overwrites the fragment and the boot-time restore of
         `state.eng.wbs` is what decides the window. */
      await page.evaluate(seedWindow);
      await page.cdp.send("Page.navigate", { url: deepHref });
      const painted = await page.waitFor(
        `(() => { const rows = document.querySelectorAll("tr.wbs-row"); return rows.length > 0
          || Boolean(document.querySelector(".state-box")); })()`,
        "the hierarchy paints from the stored window on a fresh load",
        PAINT_WAIT,
      ).catch(() => false);
      const restored = await page.evaluate(snapshot);
      observed.restored = restored;
      record("WB-RELOAD-the-shell-boots-again", painted === true, restored);
      record("WB-RELOAD-the-deep-link-keeps-the-wbs-tab", restored.hash === "#/engineering/wbs", restored);
      record("WB-RELOAD-the-rows-come-back", restored.rows > 0 && !restored.stateBox, restored);
      record("WB-RELOAD-the-mode-comes-back", restored.mode === "list" && restored.pads.length === 1, restored);
      record("WB-RELOAD-the-selection-comes-back", restored.panel === panelId && restored.selected === 1,
        { before: panelId, after: restored });
      record("WB-RELOAD-the-stored-window-is-the-one-persisted",
        JSON.stringify(restored.stored) === JSON.stringify(seeded.wbs), { seeded: seeded.wbs, stored: restored.stored });
      record("WB-RELOAD-the-deep-link-boots-without-a-fault",
        exceptions.length === 0 && consoleErrors.length === 0,
        { exceptions: exceptions.slice(0, 3), consoleErrors: consoleErrors.slice(0, 3) });
    });

    await scenario("WB-QUIET", "the bound tab loads without a thrown error or a console fault", async () => {
      record("WB-QUIET-no-exceptions", exceptions.length === 0, exceptions.slice(0, 3));
      record("WB-QUIET-no-console-errors", consoleErrors.length === 0, consoleErrors.slice(0, 3));
      /* The shell's own chrome asks `/api/admin/dashboard`, which a preview started for the witness answers
         503 - the refusal item 27 named for the costs leg and the resources and calendars legs carry as their
         chrome claim. The surface's claim is the strict half: nothing on any other address failed. */
      const unclaimed = apiFailures.filter((entry) => !CLAIMED.some((path) => String(entry.url).includes(path))
        && !String(entry.url).endsWith("/api/admin/dashboard"));
      record("WB-QUIET-the-surface-refused-nothing", unclaimed.length === 0, unclaimed.slice(0, 4));
      record("WB-QUIET-the-chrome-failed-on-nothing-but-its-own-dashboard",
        apiFailures.every((entry) => String(entry.url).endsWith("/api/admin/dashboard")), apiFailures.slice(0, 4));
    });

    await page.screenshot("identity-wbs-tree.png", { x: 0, y: 0, width: 1440, height: 1000, scale: 1 });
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
    harness: "identity-wbs-tree",
    started_at: startedAt,
    head,
    gitHead: head,
    testedCodeSha: process.env.CUBI_TESTED_CODE_SHA ?? head,
    preview: baseUrl,
    project: target,
    register: observed.register,
    nodes_probe: observed.nodes_probe,
    target_rule: observed.target_rule,
    routes: observed.routes,
    entered: observed.entered,
    paint: observed.paint,
    truth_census: observed.truth_census,
    sampled_rows: observed.sampled_rows,
    list_mode: observed.list_mode,
    tree_mode: observed.tree_mode,
    filter: observed.filter,
    selection: observed.selection,
    chip: { wbs: observed.chip_wbs, sibling: observed.chip_sibling },
    load_family: observed.load_family,
    probe_writes: observed.probe_writes,
    reload_seed: observed.reload_seed,
    reload_href: observed.reload_href,
    reload_snap: observed.reload_snap,
    restored: observed.restored,
    exceptions,
    console_errors: consoleErrors,
    api_failures: apiFailures,
  };
  stampWitnessReport(report, scenarios);
  report.total_checks = checks.length;
  report.passed_checks = checks.filter((row) => row.status === "pass").length;
  const json = JSON.stringify(report, null, 2);
  writeFileSync(join(outDir, "identity-wbs-tree.json"), `${json}\n`);
  log(`report: ${join(outDir, "identity-wbs-tree.json")} (${report.passed_checks}/${report.total_checks} checks, verdict ${report.status})`);
  console.log(`WBS_TREE_WITNESS ${report.status} checks=${report.passed_checks}/${report.total_checks} scenarios=${scenarios.length}`);
  if (report.status !== "passed") process.exitCode = 1;
}

main().catch((error) => {
  console.log(`WBS_TREE_WITNESS aborted: ${error instanceof Error ? error.stack : String(error)}`);
  process.exitCode = 1;
});
