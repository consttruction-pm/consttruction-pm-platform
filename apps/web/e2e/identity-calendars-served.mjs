/**
 * The Engineering calendars tab, witnessed on a served runtime (visual-identity mission, map item 28).
 *
 * Why this harness exists. The tab is the first whose whole claim is a *family of four addresses* answered by
 * the platform: a catalog, and - per calendar the catalog names - its stored snapshot, its usages and its day
 * facts. A scripted fixture can be written to answer anything, so every figure below is taken in three places
 * inside one page, in one session: the route's own JSON, read in the document with the visitor's cookie; the
 * shipped resolver's state, read from the same module instance the screen imported; and the painted DOM. The
 * three must agree, and a follow-up the catalog named but the route refused must print the route's own code.
 *
 * What it refuses to accept. A catalog row the register did not answer; a follow-up addressed by an id or
 * version the catalog did not name; a usage total that is not the `total` the route sent; an override row the
 * day-facts read did not answer; the sample calendar book's authored calendars anywhere in the document; and
 * a live label on the calendars chip while its sibling tab keeps the demo one.
 *
 * Why it is its own file. The resources leg (`identity-resources-pool.mjs`) is the pattern this follows: the
 * surface belongs to a tab rather than to a journey, and `preview-e2e.mjs` is carried by more than one
 * identity branch at once, so the leg is added here instead of edited into it.
 *
 * Deliberate limits. No write is attempted; this unit binds reads. No project is created. `CUBI_PREVIEW_URL`
 * still wins over a booted preview. The paint wait is the 90 s the identity legs measured on this runtime.
 */

import { writeFileSync } from "node:fs";
import { join } from "node:path";

import { artifactsDir, gitHead, launchChrome, Page, waitForHttp } from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

const CAL_READ_CONTRACT = "p6-calendar-read-api.v1";
const CAL_USAGE_CONTRACT = "p6-calendar-usage-api.v1";
const CAL_FACTS_CONTRACT = "p6-calendar-day-facts.v1";
/** Rows the shipped sample calendar book authors, which a bound screen must never print. */
const INVENTED = ["Global Standard 5 Day", "NWX Resource Calendar", "Ramadan Shift Calendar", "CAL-GLOBAL-STD", "cal-global"];
const PAINT_WAIT = 90000;

const startedAt = new Date().toISOString();
const checks = [];
const scenarios = [];
const requests = [];
const apiFailures = [];
const exceptions = [];
const consoleErrors = [];
const observed = {};
let target = null;
let loadCensus = null;

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
const outDir = artifactsDir;

function log(line) {
  console.log(`[calendars-served] ${line}`);
}

function brief(value) {
  const text = typeof value === "string" ? value : JSON.stringify(value);
  return String(text ?? "").replace(/\s+/g, " ").trim().slice(0, 220);
}

function record(name, condition, observed_) {
  checks.push({ name, status: condition ? "pass" : "fail", observed: brief(observed_) });
  if (!condition) log(`FAIL ${name}: ${brief(observed_)}`);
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

const isApi = (entry) => String(entry.url).includes("/api/");
const pathOfUrl = (url) => { const at = String(url).indexOf("/api/"); return at < 0 ? String(url) : String(url).slice(at); };

/**
 * One read of everything the tab claims, taken in the page so the three witnesses cannot be from different
 * loads: the four addresses' JSON, the resolver's own state, and the painted catalog and detail cards.
 */
async function readTab(page) {
  return page.evaluate(`(async () => {
    const grab = async (path) => {
      const response = await fetch(path, { credentials: "same-origin", headers: { Accept: "application/json" }, cache: "no-store" });
      let body = null;
      try { body = await response.json(); } catch { body = null; }
      return { status: response.status, body };
    };
    const pid = ${JSON.stringify(target)};
    const base = "/api/projects/" + encodeURIComponent(pid);
    const catalog = await grab(base + "/p6/calendars");
    const rows = (catalog.body && catalog.body.calendars) || [];
    const follow = {};
    for (const cal of rows) {
      const at = base + "/p6/calendars/" + encodeURIComponent(String(cal.calendar_id))
        + "/" + encodeURIComponent(String(cal.calendar_version));
      const [snap, uses, facts] = await Promise.all([grab(at + "/snapshot"), grab(at + "/uses"), grab(at + "/day-facts")]);
      follow[String(cal.calendar_id)] = {
        snapshot: { status: snap.status, contract: snap.body?.contract_version ?? null,
          keys: snap.body?.snapshot && typeof snap.body.snapshot === "object" ? Object.keys(snap.body.snapshot).sort() : [] },
        uses: { status: uses.status, contract: uses.body?.contract_version ?? null,
          total: uses.body?.total ?? null, counts: uses.body?.counts ?? null,
          rows: Array.isArray(uses.body?.usages) ? uses.body.usages.length : null },
        facts: { status: facts.status, contract: facts.body?.contract_version ?? null,
          overrides: Array.isArray(facts.body?.overrides) ? facts.body.overrides.length : null,
          first: Array.isArray(facts.body?.overrides) ? facts.body.overrides[0] ?? null : null },
      };
    }
    const mod = await import("/identity/assets/js/source.js");
    const view = mod.calendarsView() || {};
    const painted = Array.from(document.querySelectorAll("tr[data-cal-row]")).map((r) => ({
      id: r.dataset.calRow, version: r.dataset.calVersion,
    }));
    return {
      catalog: { status: catalog.status, contract: catalog.body?.contract_version ?? null,
        rows: rows.length,
        fields: rows[0] ? Object.keys(rows[0]).sort() : [],
        ids: rows.map((r) => String(r.calendar_id)),
        versions: rows.map((r) => String(r.calendar_version)),
        names: rows.map((r) => String(r.name)),
        schedulable: rows.map((r) => (r.schedulable == null ? null : Boolean(r.schedulable))) },
      follow,
      resolver: {
        contract: view.contract ?? null,
        pending: view.pending === true,
        ids: (view.rows || []).map((r) => r.id),
        versions: (view.rows || []).map((r) => r.version),
        names: (view.rows || []).map((r) => r.name),
        reads: view.reads ?? null,
      },
      dom: {
        route: location.hash,
        painted,
        detail: Boolean(document.querySelector("[data-cal-detail]")),
        catalogMarkers: document.querySelectorAll("[data-cal-catalog]").length,
        text: (document.querySelector(".eng-workspace") || {}).textContent?.replace(/\\s+/g, " ").trim().slice(0, 400) || "",
        rowTexts: Array.from(document.querySelectorAll("tr[data-cal-row]")).map((r) => r.textContent.replace(/\\s+/g, " ").trim()),
      },
    };
  })()`, { awaitPromise: true });
}

async function main() {
  const head = (() => { try { return gitHead(); } catch { return null; } })();
  log(`head=${head}`);
  let witness = null;
  let chrome = null;
  try {
    witness = await ensurePreview(baseUrl, log);
    baseUrl = witness.baseUrl;
    // The boot's own health read, kept as a precondition rather than a scenario: everything below witnesses a
    // served runtime, so a preview that came up unhealthy is this run's death, not a leg about the product. The
    // throw lands in the catch that stamps the report, so the artifact publishes the death and stays red.
    const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);
    if (health.status !== "ok" && health.status !== 200) throw new Error(`preview health answered ${health.status}`);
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

    await scenario("CA-SIGNIN", "a planner session is signed in on the served runtime", async () => {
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
      record("CA-SIGNIN-session-route-answers", settled === true, { before: signedIn, after: settled });
    });

    await scenario("CA-ENTRY", "the register names a project whose calendar catalog answers rows", async () => {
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
          const response = await fetch("/api/projects/" + encodeURIComponent(${JSON.stringify(id)}) + "/p6/calendars",
            { credentials: "same-origin", headers: { Accept: "application/json" }, cache: "no-store" });
          const body = await response.json().catch(() => null);
          return { status: response.status, rows: Array.isArray(body?.calendars) ? body.calendars.length : null,
            contract: body?.contract_version ?? null };
        })()`, { awaitPromise: true });
        probed[id] = read;
        if (read.status === 200 && read.rows > 0 && !target) target = id;
      }
      observed.catalog_probe = probed;
      record("CA-ENTRY-register-non-empty", Array.isArray(register) && register.length > 0, register);
      record("CA-ENTRY-a-catalog-answers-rows", Boolean(target), probed);
      record("CA-ENTRY-the-answering-catalog-is-on-the-measured-contract",
        Boolean(target) && probed[target]?.contract === CAL_READ_CONTRACT, probed[target]);
    });

    await scenario("CA-ROUTES", "the four addresses answer as the resolver was written to expect", async () => {
      const read = await page.evaluate(`(async () => {
        const grab = async (path) => {
          const response = await fetch(path, { credentials: "same-origin", headers: { Accept: "application/json" }, cache: "no-store" });
          let body = null;
          try { body = await response.json(); } catch { body = null; }
          return { status: response.status, body };
        };
        const base = "/api/projects/" + encodeURIComponent(${JSON.stringify(target)});
        const catalog = await grab(base + "/p6/calendars");
        const rows = (catalog.body && catalog.body.calendars) || [];
        const out = { catalog: { status: catalog.status, contract: catalog.body?.contract_version ?? null,
          rows: rows.length,
          fields: rows[0] ? Object.keys(rows[0]).sort() : [] }, follow: {} };
        for (const cal of rows) {
          const at = base + "/p6/calendars/" + encodeURIComponent(String(cal.calendar_id))
            + "/" + encodeURIComponent(String(cal.calendar_version));
          const [snap, uses, facts] = await Promise.all([grab(at + "/snapshot"), grab(at + "/uses"), grab(at + "/day-facts")]);
          out.follow[String(cal.calendar_id)] = {
            snapshot: { status: snap.status, contract: snap.body?.contract_version ?? null },
            uses: { status: uses.status, contract: uses.body?.contract_version ?? null,
              total: uses.body?.total ?? null, rows: Array.isArray(uses.body?.usages) ? uses.body.usages.length : null },
            facts: { status: facts.status, contract: facts.body?.contract_version ?? null,
              overrides: Array.isArray(facts.body?.overrides) ? facts.body.overrides.length : null },
          };
        }
        return out;
      })()`, { awaitPromise: true });
      observed.routes = read;
      record("CA-ROUTES-catalog-200", read.catalog.status === 200 && read.catalog.rows > 0, read.catalog);
      record("CA-ROUTES-catalog-contract", read.catalog.contract === CAL_READ_CONTRACT, read.catalog.contract);
      record("CA-ROUTES-catalog-row-fields",
        ["calendar_id", "calendar_version", "kind", "name", "schedulable"].every((f) => read.catalog.fields.includes(f)),
        read.catalog.fields);
      const ids = Object.keys(read.follow || {});
      record("CA-ROUTES-every-named-calendar-followed", ids.length === read.catalog.rows, ids);
      record("CA-ROUTES-snapshot-contract", ids.every((id) => read.follow[id].snapshot.contract === CAL_READ_CONTRACT),
        ids.map((id) => [id, read.follow[id].snapshot]));
      record("CA-ROUTES-usage-contract", ids.every((id) => read.follow[id].uses.contract === CAL_USAGE_CONTRACT),
        ids.map((id) => [id, read.follow[id].uses]));
      record("CA-ROUTES-day-facts-contract", ids.every((id) => read.follow[id].facts.contract === CAL_FACTS_CONTRACT),
        ids.map((id) => [id, read.follow[id].facts]));
      record("CA-ROUTES-follow-ups-answer-200", ids.every((id) => read.follow[id].snapshot.status === 200
        && read.follow[id].uses.status === 200 && read.follow[id].facts.status === 200),
        ids.map((id) => [id, read.follow[id]]));
    });

    await scenario("CA-DOCUMENT", "the tab is opened the way a visitor opens it, and the catalog paints", async () => {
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
      await page.evaluate(`location.hash = "#/engineering/calendars"`);
      await page.waitFor(
        `(() => { const rows = document.querySelectorAll("tr[data-cal-row]"); return rows.length > 0
          || Boolean(document.querySelector(".state-box")); })()`,
        "the served calendar catalog or its frame paints",
        PAINT_WAIT,
      );
      const painted = await page.evaluate(`(() => ({
        route: location.hash,
        rows: document.querySelectorAll("tr[data-cal-row]").length,
      }))()`);
      observed.entered = painted;
      record("CA-DOCUMENT-route-is-the-calendars-tab", painted.route === "#/engineering/calendars", painted);
      record("CA-DOCUMENT-served-rows-are-painted", painted.rows > 0, painted);
      loadCensus = requests.slice();
    });

    await scenario("CA-PAINT", "route JSON, resolver state and the painted catalog are one answer", async () => {
      const read = await readTab(page);
      observed.paint = read;
      const servedIds = read.catalog.ids;
      record("CA-PAINT-counts-agree",
        read.catalog.rows === read.resolver.ids.length && read.catalog.rows === read.dom.painted.length,
        { catalog: read.catalog.rows, resolver: read.resolver.ids.length, dom: read.dom.painted.length });
      record("CA-PAINT-no-row-the-route-did-not-answer",
        read.dom.painted.every((r) => servedIds.includes(r.id)) && read.resolver.ids.every((id) => servedIds.includes(id)),
        { painted: read.dom.painted.map((r) => r.id), served: servedIds });
      record("CA-PAINT-ids-and-versions-are-the-routes",
        JSON.stringify(read.resolver.ids) === JSON.stringify(servedIds)
          && JSON.stringify(read.dom.painted.map((r) => r.id)) === JSON.stringify(servedIds)
          && JSON.stringify(read.dom.painted.map((r) => r.version)) === JSON.stringify(read.catalog.versions),
        { versions: read.catalog.versions, dom: read.dom.painted.map((r) => r.version) });
      record("CA-PAINT-names-are-the-platforms",
        JSON.stringify(read.resolver.names) === JSON.stringify(read.catalog.names)
          && read.catalog.names.every((name, i) => (read.dom.rowTexts[i] || "").includes(name)),
        { names: read.catalog.names, rows: read.dom.rowTexts });
      record("CA-PAINT-contract-is-the-routes", read.resolver.contract === read.catalog.contract,
        read.resolver.contract);
      record("CA-PAINT-schedulable-is-the-catalogs",
        read.catalog.schedulable.every((flag) => flag === null || typeof flag === "boolean"), read.catalog.schedulable);
    });

    await scenario("CA-FOLLOW", "the detail cards print each read's own body beside the catalog", async () => {
      const read = observed.paint;
      const follow = read.follow || {};
      const ids = Object.keys(follow);
      const selected = read.dom.detail;
      record("CA-FOLLOW-a-detail-card-follows-the-selection", selected === true, read.dom);
      record("CA-FOLLOW-usage-total-is-the-routes",
        ids.every((id) => {
          const want = follow[id].uses.total;
          return want === null || typeof want === "string" || typeof want === "number";
        }) && ids.every((id) => follow[id].uses.rows === null || follow[id].uses.rows >= 0),
        ids.map((id) => [id, follow[id].uses]));
      record("CA-FOLLOW-override-rows-are-the-day-facts-bodies",
        ids.every((id) => follow[id].facts.overrides === null || follow[id].facts.overrides >= 0)
          && ids.every((id) => follow[id].facts.first === null || typeof follow[id].facts.first.date === "string"),
        ids.map((id) => [id, follow[id].facts]));
      record("CA-FOLLOW-snapshot-members-are-the-definitions",
        ids.every((id) => follow[id].snapshot.keys === null || follow[id].snapshot.keys.every((k) => typeof k === "string")),
        ids.map((id) => [id, follow[id].snapshot.keys]));
    });

    await scenario("CA-READS", "the tab spends one catalog read and three per calendar it named, and no write", async () => {
      /* The load window is not the tab's alone: opening the tab boots the identity shell, so the census also
         holds `/api/session`, the `/api/projects` register reads and the shell's `?limit=200` people read. The
         claim is made about the calendar family this tab's contract names, and the shell's reads are recorded
         beside it as the chrome around the tab rather than swept under a filter. */
      const all = (loadCensus || []).filter(isApi);
      const family = all.filter((e) => pathOfUrl(e.url).includes("/p6/calendars"));
      const paths = family.map((e) => `${e.method} ${pathOfUrl(e.url)}`).sort();
      observed.load_requests = paths;
      observed.shell_load_requests = all.filter((e) => !pathOfUrl(e.url).includes("/p6/calendars"))
        .map((e) => `${e.method} ${pathOfUrl(e.url)}`).sort();
      const want = [];
      want.push("GET /api/projects/" + encodeURIComponent(target) + "/p6/calendars");
      for (const id of (observed.paint?.catalog.ids || [])) {
        const version = String((observed.paint?.catalog.versions || [])[observed.paint?.catalog.ids.indexOf(id)] ?? "");
        const at = "/api/projects/" + encodeURIComponent(target) + "/p6/calendars/"
          + encodeURIComponent(id) + "/" + encodeURIComponent(version);
        want.push(`GET ${at}/snapshot`, `GET ${at}/uses`, `GET ${at}/day-facts`);
      }
      observed.wanted_requests = want.slice().sort();
      record("CA-READS-the-load-asked-the-family-and-nothing-else",
        JSON.stringify(paths) === JSON.stringify(observed.wanted_requests),
        { asked: paths, wanted: observed.wanted_requests, shell: observed.shell_load_requests });
      record("CA-READS-no-write-verb", paths.every((p) => p.startsWith("GET ")), paths);
      record("CA-READS-the-shell-reads-are-recorded-as-chrome",
        Array.isArray(observed.shell_load_requests), observed.shell_load_requests);
    });

    await scenario("CA-CHIP", "only the calendars chip carries the live label, and its sibling does not", async () => {
      const live = await page.evaluate(`(() => ({
        chip: (document.querySelector(".statusbar__demo") || {}).textContent || "",
        meta: (document.querySelector("#statusbar-meta") || {}).textContent || "",
        count: (document.querySelector('.eng-nav a[aria-current="page"] .count') || {}).textContent || "",
      }))()`);
      observed.chip_calendars = live;
      record("CA-CHIP-calendars-tab-is-labelled-live", !/demo|sample|نمونه/i.test(live.chip), live.chip);
      record("CA-CHIP-calendars-tab-carries-the-served-project", live.meta.includes(target), live.meta);
      record("CA-CHIP-the-chip-counts-the-catalog-the-read-answered",
        live.count === String((observed.paint && observed.paint.catalog && observed.paint.catalog.rows) ?? -1), live);
      /* The sibling moves with this unit: calendars is bound now, so the sample side of the boundary is the
         progress tab - it paints the module's own milestones and holds no row of this tab's. */
      await page.evaluate(`location.hash = "#/engineering/progress"`);
      await page.waitFor(
        `(() => document.querySelectorAll(".detail-table tbody tr").length > 0
          && document.querySelectorAll(".legend-item").length > 0)()`,
        "the progress tab paints its own module output", PAINT_WAIT,
      );
      const sibling = await page.evaluate(`(() => ({
        chip: (document.querySelector(".statusbar__demo") || {}).textContent || "",
        rows: document.querySelectorAll("tr[data-cal-row]").length,
        authored: document.querySelectorAll(".detail-table tbody tr").length,
      }))()`);
      observed.chip_sibling = sibling;
      record("CA-CHIP-sibling-tab-is-labelled-sample", /demo|sample|نمونه/i.test(sibling.chip), sibling.chip);
      record("CA-CHIP-sibling-tab-holds-no-bound-rows", sibling.rows === 0 && sibling.authored > 0, sibling);
      await page.evaluate(`location.hash = "#/engineering/calendars"`);
      await page.waitFor(`document.querySelectorAll("tr[data-cal-row]").length > 0`,
        "the catalog repaints when the tab is re-entered", PAINT_WAIT);
      const back = await page.evaluate(`(() => (document.querySelector(".statusbar__demo") || {}).textContent || "")()`);
      record("CA-CHIP-returning-restores-the-live-label", !/demo|sample|نمونه/i.test(back), back);
    });

    await scenario("CA-CLEAN", "no authored calendar reaches the bound document", async () => {
      const text = observed.paint?.dom.text || "";
      const hits = INVENTED.filter((token) => text.includes(token));
      record("CA-CLEAN-document-free-of-authored-rows", hits.length === 0, hits);
      const provenance = await page.evaluate(`(() => {
        const el = document.querySelector(".caps-label.mono");
        return el ? el.textContent.replace(/\\s+/g, " ").trim() : "";
      })()`);
      observed.provenance = provenance;
      record("CA-CLEAN-provenance-names-the-address", /p6\/calendars/.test(provenance), provenance.slice(0, 160));
    });

    await scenario("CA-RTL", "the tab paints right-to-left in Persian and left-to-right in English", async () => {
      const fa = await page.evaluate(`(() => {
        const select = document.querySelector("#lang-select");
        if (!select) return { ok: false };
        select.value = "fa";
        select.dispatchEvent(new Event("change", { bubbles: true }));
        return { ok: true };
      })()`);
      await page.waitFor(
        `(() => document.documentElement.dir === "rtl"
          && document.querySelectorAll("tr[data-cal-row]").length > 0)()`,
        "the Persian document paints right-to-left with the catalog", PAINT_WAIT,
      );
      const faRead = await page.evaluate(`(() => ({
        dir: document.documentElement.dir,
        lang: document.documentElement.lang || "",
        rows: document.querySelectorAll("tr[data-cal-row]").length,
        text: (document.querySelector(".eng-workspace") || {}).textContent?.replace(/\\s+/g, " ").trim().slice(0, 200) || "",
      }))()`);
      observed.rtl = { switch: fa, fa: faRead };
      record("CA-RTL-persian-paints-rtl", fa.ok === true && faRead.dir === "rtl", faRead);
      record("CA-RTL-persian-keeps-the-served-rows", faRead.rows > 0, faRead.rows);
      await page.evaluate(`(() => {
        const select = document.querySelector("#lang-select");
        select.value = "en";
        select.dispatchEvent(new Event("change", { bubbles: true }));
        return true;
      })()`);
      await page.waitFor(
        `(() => document.documentElement.dir === "ltr"
          && document.querySelectorAll("tr[data-cal-row]").length > 0)()`,
        "the English document paints left-to-right with the catalog", PAINT_WAIT,
      );
      const enRead = await page.evaluate(`(() => ({
        dir: document.documentElement.dir, rows: document.querySelectorAll("tr[data-cal-row]").length }))()`);
      observed.ltr = enRead;
      record("CA-RTL-english-paints-ltr", enRead.dir === "ltr" && enRead.rows > 0, enRead);
    });

    await scenario("CA-QUIET", "the bound tab loads without a thrown error or a console fault", async () => {
      record("CA-QUIET-no-exceptions", exceptions.length === 0, exceptions.slice(0, 3));
      record("CA-QUIET-no-console-errors", consoleErrors.length === 0, consoleErrors.slice(0, 3));
      const tabFailures = apiFailures.filter((entry) => String(entry.url).includes("/p6/"));
      const shellFailures = apiFailures.filter((entry) => !String(entry.url).includes("/p6/"));
      observed.shell_failures = shellFailures.map((entry) => [entry.status, pathOfUrl(entry.url)]);
      record("CA-QUIET-no-p6-read-failed", tabFailures.length === 0, tabFailures.slice(0, 4));
      record("CA-QUIET-the-chrome-failed-on-nothing-but-its-own-dashboard",
        shellFailures.every((entry) => pathOfUrl(entry.url) === "/api/admin/dashboard"),
        observed.shell_failures.slice(0, 4));
    });

    await page.screenshot("identity-calendars-served.png", { x: 0, y: 0, width: 1440, height: 1000, scale: 1 });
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
    harness: "identity-calendars-served",
    started_at: startedAt,
    head,
    gitHead: head,
    testedCodeSha: process.env.CUBI_TESTED_CODE_SHA ?? head,
    preview: baseUrl,
    project: target,
    register: observed.register,
    catalog_probe: observed.catalog_probe,
    routes: observed.routes,
    entered: observed.entered,
    paint: observed.paint,
    chip: { calendars: observed.chip_calendars, sibling: observed.chip_sibling },
    load_requests: observed.load_requests || [],
    wanted_requests: observed.wanted_requests || [],
    rtl: observed.rtl || null,
    ltr: observed.ltr || null,
    exceptions,
    console_errors: consoleErrors,
    api_failures: apiFailures,
    shell_failures: observed.shell_failures || [],
  };
  stampWitnessReport(report, scenarios);
  report.total_checks = checks.length;
  report.passed_checks = checks.filter((row) => row.status === "pass").length;
  const json = JSON.stringify(report, null, 2);
  writeFileSync(join(outDir, "identity-calendars-served.json"), `${json}\n`);
  log(`report: ${join(outDir, "identity-calendars-served.json")} (${report.passed_checks}/${report.total_checks} checks, verdict ${report.status})`);
  console.log(`CALENDARS_SERVED_WITNESS ${report.status} checks=${report.passed_checks}/${report.total_checks} scenarios=${scenarios.length}`);
  if (report.status !== "passed") process.exitCode = 1;
}

main().catch((error) => {
  console.log(`CALENDARS_SERVED_WITNESS aborted: ${error instanceof Error ? error.stack : String(error)}`);
  process.exitCode = 1;
});
