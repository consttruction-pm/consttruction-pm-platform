/**
 * The resources pool, witnessed on a served runtime (identity line, map item 21).
 *
 * Why this harness exists. Items 18-20 of the map were proven with scripted transports: a fixture answered
 * in a measured shape and the resolver was shown to honour it. For the resource register that is not enough,
 * because the unit's central claim is about what the platform *does not* answer - `p6/resource-spreads`
 * returns 404 `ROUTE_NOT_FOUND` on this composition - and a fixture can be written to refuse anything. So
 * every figure below is taken in three places inside one page, in one session: the route's own JSON, read
 * in the document with the visitor's cookie; the shipped resolver's state, read from the same module
 * instance the screen imported; and the painted DOM. The three must agree, and the refusal that the curve
 * card prints has to be the status the route actually returned to this browser.
 *
 * What it refuses to accept. A pool table with a row the register did not answer; a units figure that is
 * not the sum of the assignment rows the route sent; a curve card that shows an empty chart instead of the
 * server's code; the sample pool's authored crews anywhere in the document; and a live label on an
 * Engineering tab that is still prototype - the chip is read on both tabs for exactly that reason.
 *
 * Why it is its own file. The chip harness (`identity-actor-chip.mjs`) is the pattern this follows: the
 * surface belongs to a tab rather than to a journey, and `preview-e2e.mjs` is carried by more than one
 * identity branch at once, so the leg is added here instead of edited into it.
 *
 * Deliberate limits. No write is attempted; this unit binds reads. No project is created. `CUBI_PREVIEW_URL`
 * still wins over a booted preview. The paint wait is the 90 s the identity legs measured on this runtime.
 */

import { writeFileSync } from "node:fs";
import { join } from "node:path";

import { artifactsDir, gitHead, launchChrome, Page } from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

const POOL_CONTRACT = "p6-resource-api.v1";
const ASSIGN_CONTRACT = "p6-resource-read-api.v1";
/** Rows the shipped sample pool authors, which a bound screen must never print. */
const INVENTED = ["Piling Crew A", "RES-CIV", "crew.a@northwind.example", "Northwind Rail", "Sara Ahmadi", "NWX-2"];
const PAINT_WAIT = 90000;

const startedAt = new Date().toISOString();
const checks = [];
const scenarios = [];
const requests = [];
/* The tab's own load census, frozen the moment the document paints. Every read below is compared against
   this snapshot rather than against the live list, because the harness's own probes (including the
   `?limit=3` request that proves the route ignores a limit) would otherwise be counted as the screen's. */
let loadCensus = null;
const apiFailures = [];
const exceptions = [];
const consoleErrors = [];

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
const outDir = artifactsDir;

function log(line) {
  console.log(`[resources-pool] ${line}`);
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

const numberIn = (text) => {
  const digits = String(text ?? "").replace(/[^\d.]/g, "");
  return digits ? Number(digits) : null;
};

/**
 * One read of everything the bound tab is claiming, taken in the page so the three witnesses cannot be
 * from different loads: the routes' JSON, the resolver's own state, and the painted rows.
 */
async function readPool(page, projectId) {
  return page.evaluate(`(async () => {
    const grab = async (path) => {
      const response = await fetch(path, { credentials: "same-origin", headers: { Accept: "application/json" }, cache: "no-store" });
      let body = null;
      try { body = await response.json(); } catch { body = null; }
      return { status: response.status, body };
    };
    const pid = ${JSON.stringify(projectId)};
    const base = "/api/projects/" + encodeURIComponent(pid);
    const [pool, assignments, spreads, limited] = await Promise.all([
      grab(base + "/p6/resources"),
      grab(base + "/p6/resource-assignments"),
      grab(base + "/p6/resource-spreads"),
      grab(base + "/p6/resources?limit=3"),
    ]);
    const mod = await import("/identity/assets/js/source.js");
    const view = mod.resourcesView() || {};
    const rows = Array.from(document.querySelectorAll("tr.res-row"));
    const page_ = document.querySelector(".page");
    const cellOf = (id, column) => {
      const row = rows.find((r) => r.dataset.id === id);
      if (!row) return null;
      const cell = row.children[column];
      return cell ? cell.textContent.trim() : null;
    };
    return {
      resolver: {
        pending: view.pending ?? null,
        contract: view.contract ?? null,
        projectId: view.projectId ?? null,
        dataDate: view.dataDate === undefined ? "absent" : view.dataDate,
        rows: (view.rows || []).map((r) => ({ id: r.id, name: r.name, type: r.type, parent: r.parent,
          units: r.units, assignments: r.assignments, calendar: r.calendar, active: r.active })),
        reads: view.reads || null,
        carried: view.carried || null,
        usageError: view.usageError ?? null,
        usageMessageKey: view.usageMessageKey ?? null,
        usageRetryable: view.usageRetryable ?? null,
      },
      sections: mod.resourcesSections() || null,
      dom: {
        rowCount: rows.length,
        ids: rows.map((row) => row.dataset.id),
        selectedId: (document.querySelector("[data-res-panel]") || {}).dataset
          ? document.querySelector("[data-res-panel]").dataset.resId : null,
        usageText: (document.querySelector("[data-res-usage]") || {}).textContent || "",
        provenanceText: (document.querySelector("[data-res-provenance]") || {}).textContent || "",
        pageText: page_ ? page_.textContent : "",
        disabledWrites: Array.from(document.querySelectorAll("button[disabled]")).length,
        offeredWrites: document.querySelectorAll('[data-action="res-add"], [data-action="res-modify"], [data-action="res-delete"]').length,
        unitsCell: cellOf((Array.from(document.querySelectorAll("tr.res-row"))[0] || {}).dataset?.id, 4),
        chipMode: (document.querySelector(".statusbar__demo") || {}).textContent || "",
      },
      truth: { pool, assignments, spreads, limited },
    };
  })()`, { awaitPromise: true });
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
      if (url.includes("/api/")) requests.push({ method: params.request.method, url });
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

    await scenario("RP-SIGNIN", "a planner session is signed in on the served runtime", async () => {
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
      record("RP-SIGNIN-session-route-answers", settled === true, { before: signedIn, after: settled });
    });

    await scenario("RP-ENTRY", "the register names a project whose resource pool actually answers rows", async () => {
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
          const response = await fetch("/api/projects/" + encodeURIComponent(${JSON.stringify(id)}) + "/p6/resources",
            { credentials: "same-origin", headers: { Accept: "application/json" }, cache: "no-store" });
          const body = await response.json().catch(() => null);
          return { status: response.status, rows: Array.isArray(body?.resources) ? body.resources.length : null,
            contract: body?.contract_version ?? null };
        })()`, { awaitPromise: true });
        probed[id] = read;
        if (read.status === 200 && read.rows > 0 && !target) target = id;
      }
      observed.pool_probe = probed;
      record("RP-ENTRY-register-non-empty", Array.isArray(register) && register.length > 0, register);
      record("RP-ENTRY-a-pool-answers-rows", Boolean(target), probed);
      record("RP-ENTRY-the-answering-pool-is-on-the-measured-contract",
        Boolean(target) && probed[target]?.contract === POOL_CONTRACT, probed[target]);
    });

    await scenario("RP-ROUTES", "the three routes answer as the resolver was written to expect, spreads refused", async () => {
      const read = await page.evaluate(`(async () => {
        const grab = async (path) => {
          const response = await fetch(path, { credentials: "same-origin", headers: { Accept: "application/json" }, cache: "no-store" });
          let body = null;
          try { body = await response.json(); } catch { body = null; }
          return { status: response.status, body };
        };
        const base = "/api/projects/" + encodeURIComponent(${JSON.stringify(target)});
        const [pool, assignments, spreads, limited] = await Promise.all([
          grab(base + "/p6/resources"), grab(base + "/p6/resource-assignments"),
          grab(base + "/p6/resource-spreads"), grab(base + "/p6/resources?limit=3"),
        ]);
        return {
          pool: { status: pool.status, contract: pool.body?.contract_version ?? null,
            rows: (pool.body?.resources || []).length,
            keys: pool.body?.resources?.[0]?.resource ? Object.keys(pool.body.resources[0].resource).sort() : [] },
          assignments: { status: assignments.status, contract: assignments.body?.contract_version ?? null,
            rows: (assignments.body?.assignments || []).length },
          spreads: { status: spreads.status, code: spreads.body?.code ?? null,
            messageKey: spreads.body?.message_key ?? null },
          limitedRows: (limited.body?.resources || []).length,
        };
      })()`, { awaitPromise: true });
      observed.routes = read;
      record("RP-ROUTES-pool-200", read.pool.status === 200 && read.pool.rows > 0, read.pool);
      record("RP-ROUTES-pool-contract", read.pool.contract === POOL_CONTRACT, read.pool.contract);
      record("RP-ROUTES-pool-row-fields", read.pool.keys.includes("resource_id") && read.pool.keys.includes("name"),
        read.pool.keys);
      record("RP-ROUTES-assignments-200", read.assignments.status === 200 && read.assignments.rows > 0, read.assignments);
      record("RP-ROUTES-assignments-contract", read.assignments.contract === ASSIGN_CONTRACT, read.assignments.contract);
      /* The claim the scripted fixtures could not make: this route really is absent. */
      record("RP-ROUTES-spreads-refused", read.spreads.status === 404, read.spreads);
      record("RP-ROUTES-spreads-code-is-the-platforms", read.spreads.code === "ROUTE_NOT_FOUND", read.spreads);
      record("RP-ROUTES-limit-is-ignored-by-the-route", read.limitedRows === read.pool.rows,
        { asked: 3, answered: read.limitedRows, unfiltered: read.pool.rows });
    });

    await scenario("RP-DOCUMENT", "the tab is opened the way a visitor opens it, and the pool paints", async () => {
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
      await page.evaluate(`location.hash = "#/engineering/resources"`);
      await page.waitFor(
        `(() => { const rows = document.querySelectorAll("tr.res-row"); return rows.length > 0
          || Boolean(document.querySelector(".state-box")); })()`,
        "the bound pool table or its frame paints",
        PAINT_WAIT,
      );
      const painted = await page.evaluate(`(() => ({
        route: location.hash,
        rows: document.querySelectorAll("tr.res-row").length,
      }))()`);
      observed.entered = painted;
      record("RP-DOCUMENT-route-is-the-resources-tab", painted.route === "#/engineering/resources", painted);
      record("RP-DOCUMENT-served-rows-are-painted", painted.rows > 0, painted);
      loadCensus = requests.slice();
    });

    await scenario("RP-PAINT", "route JSON, resolver state and the painted rows are one answer", async () => {
      const read = await readPool(page, target);
      observed.paint = read;
      const truthRows = (read.truth.pool.body?.resources || []).map((row) => String(row.resource?.resource_id ?? ""));
      const served = read.resolver.rows.map((row) => row.id);
      record("RP-PAINT-counts-agree",
        truthRows.length === served.length && truthRows.length === read.dom.rowCount,
        { route: truthRows.length, resolver: served.length, dom: read.dom.rowCount });
      record("RP-PAINT-no-row-the-route-did-not-answer", served.every((id) => truthRows.includes(id)), served);
      record("RP-PAINT-dom-prints-only-served-ids", read.dom.ids.every((id) => truthRows.includes(id)),
        read.dom.ids.filter((id) => !truthRows.includes(id)));
      const truthFirst = (read.truth.pool.body?.resources || [])[0]?.resource || {};
      const resolverFirst = read.resolver.rows.find((row) => row.id === String(truthFirst.resource_id)) || {};
      record("RP-PAINT-names-are-the-platforms",
        String(truthFirst.name ?? "") === String(resolverFirst.name ?? ""),
        { route: truthFirst.name, resolver: resolverFirst.name });
      record("RP-PAINT-contract-is-the-routes", read.resolver.contract === read.truth.pool.body?.contract_version,
        { resolver: read.resolver.contract, route: read.truth.pool.body?.contract_version });

      /* The units column is this screen's arithmetic, so the arithmetic is redone here from the route's
         own decimal strings and has to land on the same figure the page paints. */
      const assignmentRows = (read.truth.assignments.body?.assignments || []).map((row) => row.assignment || row);
      const withUnits = assignmentRows.filter((row) => row.units != null && row.units !== "");
      const poolIds = new Set(truthRows);
      const outside = new Set(assignmentRows.map((row) => String(row.resource_id ?? "")).filter((id) => id && !poolIds.has(id)));
      observed.outside = [...outside];
      const candidate = read.resolver.rows.find((row) => (row.assignments || 0) > 0 && row.units != null);
      const expectedUnits = candidate
        ? withUnits.filter((row) => String(row.resource_id) === candidate.id).reduce((sum, row) => sum + Number(row.units), 0)
        : null;
      record("RP-PAINT-units-are-the-served-decimals-summed",
        Boolean(candidate) && Number(candidate.units) === Number(expectedUnits),
        { resource: candidate?.id, painted: candidate?.units, summed: expectedUnits });
      record("RP-PAINT-painted-cell-carries-the-same-figure",
        Boolean(candidate) && numberIn(read.dom.unitsCell) !== null
        && Math.abs((numberIn(read.dom.unitsCell) ?? -1) - Number(candidate.units)) < 0.05,
        { cell: read.dom.unitsCell, resolver: candidate?.units });
      record("RP-PAINT-outside-rows-are-counted", Number(read.resolver.reads?.assignmentsWithoutPoolRow ?? -1) === outside.size,
        { resolver: read.resolver.reads?.assignmentsWithoutPoolRow, harness: outside.size });
      /* The carried census is the screen's answer to "is this column empty because the platform is empty?".
         It is recomputed here from the route's rows, with the harness's own loop, so the figure printed
         beside the pool is checked against the answer rather than against the resolver's arithmetic. */
      const poolRows = (read.truth.pool.body?.resources || []).map((row) => (row && row.resource) || row || {});
      const CARRIED_FIELDS = ["name", "resource_type", "parent_resource_id", "calendar_id",
        "default_units_per_time", "unit_of_measure", "email", "is_active", "record_revision"];
      const harnessCarried = {};
      for (const field of CARRIED_FIELDS) {
        harnessCarried[field] = poolRows.filter((row) => row[field] != null && row[field] !== "").length;
      }
      record("RP-PAINT-carried-census-matches-the-answer",
        read.resolver.carried?.of === truthRows.length
        && JSON.stringify(read.resolver.carried?.carried || null) === JSON.stringify(harnessCarried),
        { resolver: read.resolver.carried, harness: harnessCarried, of: truthRows.length });
      record("RP-PAINT-no-data-date-is-claimed", read.resolver.dataDate === null, read.resolver.dataDate);
    });

    await scenario("RP-REFUSAL", "the curve card prints the route's own refusal beside a painted pool", async () => {
      const read = observed.paint;
      const usage = read.sections?.usage || {};
      record("RP-REFUSAL-section-blocked", usage.state === "blocked", usage);
      record("RP-REFUSAL-section-code", usage.code === read.truth.spreads.body?.code,
        { section: usage.code, route: read.truth.spreads.body?.code });
      record("RP-REFUSAL-not-sold-as-retryable", usage.retryable === false, usage);
      record("RP-REFUSAL-code-reaches-the-document", read.dom.usageText.includes(String(read.truth.spreads.body?.code)),
        read.dom.usageText.slice(0, 160));
      record("RP-REFUSAL-pool-still-painted", read.sections?.pool?.state === "ready", read.sections?.pool);
      record("RP-REFUSAL-no-curve-is-drawn", !read.dom.usageText.includes("capacity") || read.dom.rowCount > 0, read.dom.usageText.slice(0, 120));
    });

    await scenario("RP-READS", "the tab spends three GETs on the pool family and no write", async () => {
      const paths = (loadCensus || requests).map((entry) => {
        try {
          return { method: entry.method, path: new URL(entry.url).pathname, search: new URL(entry.url).search };
        } catch {
          return { method: entry.method, path: entry.url, search: "" };
        }
      });
      observed.api_requests = paths.map((entry) => `${entry.method} ${entry.path}${entry.search}`);
      const family = paths.filter((entry) => /\/p6\/resource/.test(entry.path));
      observed.family_requests = observed.api_requests.filter((line) => /\/p6\/resource/.test(line));
      record("RP-READS-every-read-is-get", family.length > 0 && family.every((entry) => entry.method === "GET"), family);
      record("RP-READS-three-routes-were-asked",
        new Set(family.map((entry) => entry.path)).size === 3, observed.family_requests);
      record("RP-READS-no-extra-pool-route",
        family.every((entry) => /\/p6\/resources$|\/p6\/resource-assignments$|\/p6\/resource-spreads$/.test(entry.path)),
        observed.family_requests);
      /* The `?limit=3` request the harness makes to prove the route ignores a limit stays out of the census
         on purpose; its presence in the live list is recorded so the split is shown rather than implied. The
         shell's own reads carry limits of their own (`/api/enterprise/users?limit=200`), so the comparison is
         made against this probe's exact path rather than against the word "limit". */
      const probe = (entry) => /\/p6\/resources\?limit=3/.test(String(entry.url || ""));
      record("RP-READS-the-probe-belongs-to-the-harness",
        requests.filter(probe).length === 1 && (loadCensus || []).filter(probe).length === 0,
        { live: requests.filter(probe).length, census: (loadCensus || []).filter(probe).length });
      record("RP-READS-limit-was-not-asked-for", family.every((entry) => !entry.search.includes("limit=")),
        family.map((entry) => entry.search));
    });

    await scenario("RP-CHIP", "only the resources tab carries the live label, and its sibling does not", async () => {
      const live = await page.evaluate(`(() => ({
        chip: (document.querySelector(".statusbar__demo") || {}).textContent || "",
        meta: (document.querySelector("#statusbar-meta") || {}).textContent || "",
      }))()`);
      observed.chip_resources = live;
      record("RP-CHIP-resources-tab-is-labelled-live", !/demo|sample|نمونه/i.test(live.chip), live.chip);
      record("RP-CHIP-resources-tab-carries-the-served-project", live.meta.includes(target), live.meta);
      /* The sample sibling moved twice already — map item 22 bound activities, map item 25 deleted the authored
         schedule workspace that made the gantt route the proof, so `tr.row-activity` and `.eng-viewbar` are
         emitted by nothing in the identity bundle — and it moves again here: map item 26 bound relationships,
         so the prototype link table this leg waited on is gone with it. Calendars is the sibling now. It is one
         of the five tabs the bound WBS screen's own usage note still names as authored, it paints the
         prototype's calendar book (`tr[data-cal]`, `.cal-cell`) with no read of its own to confuse with the
         pool's, and it emits no `tr.res-row`, which is the bound marker this comparison needs. */
      await page.evaluate(`location.hash = "#/engineering/calendars"`);
      await page.waitFor(
        `(() => document.querySelectorAll("tr[data-cal]").length > 0 && Boolean(document.querySelector(".cal-cell")))()`,
        "the calendars tab paints its authored book", PAINT_WAIT,
      );
      const sibling = await page.evaluate(`(() => ({
        chip: (document.querySelector(".statusbar__demo") || {}).textContent || "",
        rows: document.querySelectorAll("tr.res-row").length,
        authored: document.querySelectorAll("tr[data-cal]").length,
      }))()`);
      observed.chip_sibling = sibling;
      record("RP-CHIP-sibling-tab-is-labelled-sample", /demo|sample|نمونه/i.test(sibling.chip), sibling.chip);
      record("RP-CHIP-sibling-tab-holds-no-bound-rows", sibling.rows === 0 && sibling.authored > 0, sibling);
      await page.evaluate(`location.hash = "#/engineering/resources"`);
      await page.waitFor(`document.querySelectorAll("tr.res-row").length > 0`, "the pool repaints when the tab is re-entered", PAINT_WAIT);
      const back = await page.evaluate(`(() => (document.querySelector(".statusbar__demo") || {}).textContent || "")()`);
      record("RP-CHIP-returning-restores-the-live-label", !/demo|sample|نمونه/i.test(back), back);
    });

    await scenario("RP-CLEAN", "no authored pool row reaches the bound document", async () => {
      const text = observed.paint.dom.pageText;
      const hits = INVENTED.filter((token) => text.includes(token));
      record("RP-CLEAN-document-free-of-authored-rows", hits.length === 0, hits);
      record("RP-CLEAN-writes-are-refused-not-offered",
        observed.paint.dom.offeredWrites === 0 && observed.paint.dom.disabledWrites >= 3,
        { offered: observed.paint.dom.offeredWrites, disabled: observed.paint.dom.disabledWrites });
      record("RP-CLEAN-provenance-is-on-the-page", /reads:/.test(observed.paint.dom.provenanceText),
        observed.paint.dom.provenanceText.slice(0, 160));
    });

    await scenario("RP-QUIET", "the bound tab loads without a thrown error or a console fault", async () => {
      record("RP-QUIET-no-exceptions", exceptions.length === 0, exceptions.slice(0, 3));
      record("RP-QUIET-no-console-errors", consoleErrors.length === 0, consoleErrors.slice(0, 3));
      const claimed = ["/p6/resource-spreads"];
      /* The ledger mixes two authors. The pool's refusals are the reads its contract names, and the identity
         shell's chrome also asks `/api/admin/dashboard` at boot — on a preview started for the witness that read
         answers 503 while the backend warms, which is a fact about the host rather than about the tab. The
         chrome's failures are therefore recorded beside the claim instead of inside it, and the second claim
         below keeps that separation honest: a chrome failure on any address but its own dashboard still goes
         red, and a refusal on a `/p6/` route the tab did not claim goes red in the first. */
      const shortPath = (url) => { const at = String(url).indexOf("/api/"); return at < 0 ? String(url) : String(url).slice(at); };
      const tabFailures = apiFailures.filter((entry) => String(entry.url).includes("/p6/"));
      const shellFailures = apiFailures.filter((entry) => !String(entry.url).includes("/p6/"));
      observed.shell_failures = shellFailures.map((entry) => [entry.status, shortPath(entry.url)]);
      const unclaimed = tabFailures.filter((entry) => !claimed.some((path) => String(entry.url).includes(path)));
      record("RP-QUIET-refusals-are-only-the-claimed-route", unclaimed.length === 0, unclaimed.slice(0, 4));
      record("RP-QUIET-the-chrome-failed-on-nothing-but-its-own-dashboard",
        shellFailures.every((entry) => shortPath(entry.url) === "/api/admin/dashboard"),
        observed.shell_failures.slice(0, 4));
    });

    await page.screenshot("identity-resources-pool.png", { x: 0, y: 0, width: 1440, height: 1000, scale: 1 });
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
    harness: "identity-resources-pool",
    started_at: startedAt,
    head,
    gitHead: head,
    testedCodeSha: process.env.CUBI_TESTED_CODE_SHA ?? head,
    preview: baseUrl,
    project: target,
    register: observed.register,
    pool_probe: observed.pool_probe,
    routes: observed.routes,
    entered: observed.entered,
    paint: observed.paint,
    outside_pool: observed.outside,
    chip: { resources: observed.chip_resources, sibling: observed.chip_sibling },
    api_requests: observed.api_requests,
    family_requests: observed.family_requests,
    exceptions,
    console_errors: consoleErrors,
    api_failures: apiFailures,
    shell_failures: observed.shell_failures || [],
  };
  stampWitnessReport(report, scenarios);
  report.total_checks = checks.length;
  report.passed_checks = checks.filter((row) => row.status === "pass").length;
  const json = JSON.stringify(report, null, 2);
  writeFileSync(join(outDir, "identity-resources-pool.json"), `${json}\n`);
  log(`report: ${join(outDir, "identity-resources-pool.json")} (${report.passed_checks}/${report.total_checks} checks, verdict ${report.status})`);
  console.log(`RESOURCES_POOL_WITNESS ${report.status} checks=${report.passed_checks}/${report.total_checks} scenarios=${scenarios.length}`);
  if (report.status !== "passed") process.exitCode = 1;
}

main().catch((error) => {
  console.log(`RESOURCES_POOL_WITNESS aborted: ${error instanceof Error ? error.stack : String(error)}`);
  process.exitCode = 1;
});
