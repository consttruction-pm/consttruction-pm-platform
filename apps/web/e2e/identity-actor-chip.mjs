/**
 * The shell's actor chip, witnessed on a served runtime (identity line, map item 16).
 *
 * What this harness exists to refuse. The chip used to carry a person this document invented:
 * "Sara Ahmadi", "Project Controls Lead · CUBI EMEA", and the sample project id in the account
 * sheet. A python pin can prove those strings left the source; only a served page can prove that
 * what replaced them is the answer the platform actually gave. So every claim below is a three-way
 * equality — the route's own JSON, the shipped resolver's state, and the text painted into the DOM —
 * taken in one page, in one session, in one run. Nothing asserts a name, a role or a tenant the
 * witness carried in from a fixture: the expected values are derived from `GET /api/session` and
 * `GET /api/enterprise/users` read in the page itself, by the same `display_name or user_id`
 * fallback the platform uses to seed its own catalogue rows.
 *
 * Why it is a file of its own. The chip belongs to the shell rather than to an environment, so it is
 * not part of any `runIdentity*Journey`, and those journeys cannot be extended for it without editing
 * `preview-e2e.mjs` — a file two identity branches are carrying at once. This harness imports the
 * boot, the browser and the page from there and keeps its own census, noise and verdict, so it runs
 * beside the existing legs and can be re-run without them.
 *
 * Deliberate limits. No write is attempted (the chip is a read surface). No Engineering document is
 * opened. The paint wait is the 90 s the identity legs measured on this runtime, not a raised
 * threshold. `CUBI_PREVIEW_URL` still wins over a booted preview. The responsive half asserts what
 * the shipped sheet actually does at small widths: the bound name is hidden there, never replaced by
 * something shorter and invented.
 */

import { writeFileSync } from "node:fs";
import { join } from "node:path";

import { artifactsDir, gitHead, launchChrome, Page } from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

const USERS_CONTRACT = "cubi-enterprise-users.v1";
/** The authored values this unit removed, plus the sample module's project key. */
const INVENTED = ["Sara Ahmadi", "Project Controls Lead", "CUBI EMEA", "NWX-2"];
const PAINT_WAIT = 90000;

const startedAt = new Date().toISOString();
const checks = [];
const scenarios = [];
const requests = [];
const apiFailures = [];
const exceptions = [];
const consoleErrors = [];

/* The shared boot owns the address: nothing is hard-coded, `CUBI_PREVIEW_URL` wins when CI supplies
   one, and a booted runtime overwrites `baseUrl` before the first navigation. The runtime itself is
   a local of main(), because the finally that releases it is main's. */
let baseUrl = process.env.CUBI_PREVIEW_URL || "";
const outDir = artifactsDir;

function log(line) {
  console.log(`[actor-chip] ${line}`);
}

function brief(value) {
  const text = typeof value === "string" ? value : JSON.stringify(value);
  return String(text ?? "").replace(/\s+/g, " ").trim().slice(0, 220);
}

/** Records one measured condition. A red is stored rather than thrown, so one weak route answer
 *  cannot hide the measured state of every other slot on the same page. */
function record(name, condition, observed) {
  checks.push({ name, status: condition ? "pass" : "fail", observed: brief(observed) });
  if (!condition) log(`FAIL ${name}: ${brief(observed)}`);
  return condition;
}

async function scenario(id, name, body) {
  const from = checks.length;
  const t0 = Date.now();
  let error = null;
  try {
    await body();
  } catch (thrown) {
    error = thrown instanceof Error ? `${thrown.name}: ${thrown.message}` : String(thrown);
  }
  const rows = checks.slice(from);
  const failed = rows.filter((row) => row.status !== "pass").length;
  scenarios.push({
    id,
    surface: "identity shell / user chip",
    name,
    status: error ? "error" : failed ? "fail" : "pass",
    duration_ms: Date.now() - t0,
    error,
    checks: rows,
  });
  log(`${error ? "ERROR" : failed ? "RED" : "GREEN"} ${id} — ${name} (${rows.length} checks)`);
}

/* The platform's own derivations, recomputed here from the served JSON rather than imported, so the
   witness stays able to contradict the product instead of agreeing with it by construction. */
function deriveExpected(session, users) {
  const userId = String(session?.user_id ?? "");
  const items = Array.isArray(users?.items) ? users.items : [];
  const row = items.find((item) => String(item?.user_id ?? "") === userId) ?? null;
  const stored = row && typeof row.display_name === "string" && row.display_name.trim()
    ? row.display_name.trim()
    : null;
  const roles = (Array.isArray(session?.roles) ? session.roles : []).map(String);
  const words = stored ? stored.trim().split(/[\s-]+/).filter(Boolean).slice(0, 2) : [];
  return {
    userId,
    tenantId: String(session?.tenant_id ?? ""),
    roles,
    roleText: roles.join(" · "),
    rowFound: Boolean(row),
    nameSource: stored ? "enterprise-users" : "session-user-id",
    displayName: stored || userId,
    initials: words.map((word) => [...word][0].toUpperCase()).join(""),
    contract: users?.contract_version ?? null,
    nextCursor: users?.next_cursor ?? null,
    itemCount: items.length,
  };
}

/** Everything the chip paints, plus what the shipped module says it resolved. */
async function readChip(page) {
  return page.evaluate(`(async () => {
    const chip = document.querySelector("#user-chip");
    const slot = (which) => {
      const el = chip ? chip.querySelector('[data-actor="' + which + '"]') : null;
      return el ? el.textContent : null;
    };
    const topbar = document.querySelector(".topbar");
    let resolver = null;
    try {
      const state = (await import("/identity/assets/js/source.js")).identityActorState();
      resolver = {
        status: state.status,
        userId: state.userId,
        displayName: state.displayName,
        nameSource: state.nameSource,
        initials: state.initials,
        roles: state.roles,
        tenantId: state.tenantId,
        code: state.code,
        retryable: state.retryable,
      };
    } catch (error) {
      resolver = { import_error: String((error && error.message) || error) };
    }
    return {
      chip_found: Boolean(chip),
      status: chip ? chip.dataset.actorStatus : null,
      aria: chip ? chip.getAttribute("aria-label") : null,
      name: slot("name"),
      role: slot("role"),
      initials: slot("initials"),
      topbar_text: topbar ? topbar.textContent : "",
      resolver,
    };
  })()`, { awaitPromise: true });
}

/** The account sheet, opened the way a visitor opens it; its rows come back label/value paired. */
async function readDialog(page) {
  return page.evaluate(`(() => {
    const dialog = document.querySelector("#dialog-root .dialog");
    if (!dialog) return { open: false };
    const rows = Array.from(dialog.querySelectorAll(".dialog__body .row")).map((row) => ({
      label: (row.querySelector("span")?.textContent || "").trim(),
      value: (row.querySelector("strong")?.textContent || "").trim(),
    }));
    return {
      open: true,
      title: (dialog.querySelector("#dialog-title")?.textContent || "").trim(),
      subtitle: (dialog.querySelector(".sub")?.textContent || "").trim() || null,
      rows,
      hints: Array.from(dialog.querySelectorAll(".field-hint")).map((node) => node.textContent.trim()),
      text: dialog.textContent,
    };
  })()`);
}

async function openSheet(page) {
  await page.click("#user-chip");
  await page.waitFor(`Boolean(document.querySelector("#dialog-root .dialog"))`, "the account sheet opens");
}

async function closeSheet(page) {
  await page.click('#dialog-root [data-action="dialog-confirm"]');
  await page.waitFor(`document.querySelector("#dialog-root").children.length === 0`, "the account sheet closes");
}

function inventedHits(text) {
  return INVENTED.filter((token) => String(text ?? "").includes(token));
}

async function main() {
  let head = null;
  try {
    head = gitHead();
  } catch {
    head = null;
  }
  const witness = await ensurePreview(baseUrl, log);
  baseUrl = witness.baseUrl;
  let chrome = null;
  const truth = {};
  const observed = {};
  let expected = null;

  try {
    chrome = await launchChrome();
    const page = new Page(chrome.cdp);
    await page.initialize();
    await page.cdp.send("Emulation.setDeviceMetricsOverride", {
      width: 1440,
      height: 900,
      deviceScaleFactor: 1,
      mobile: false,
    });
    page.cdp.on("Network.requestWillBeSent", (params) => {
      const url = params.request?.url ?? "";
      if (url.includes("/api/")) requests.push({ method: params.request.method, url });
    });
    page.cdp.on("Network.responseReceived", (params) => {
      const url = params.response?.url ?? "";
      if (url.includes("/api/") && params.response.status >= 400) {
        apiFailures.push({ status: params.response.status, url });
      }
    });
    page.cdp.on("Runtime.exceptionThrown", (params) => {
      exceptions.push(params.exceptionDetails?.exception?.description ?? params.exceptionDetails?.text ?? "unknown");
    });
    page.cdp.on("Runtime.consoleAPICalled", (params) => {
      if (params.type !== "error") return;
      consoleErrors.push((params.args ?? []).map((arg) => arg.value ?? arg.description ?? arg.type).join(" "));
    });

    await scenario("AC-SIGNIN", "a planner session is signed in on the served runtime", async () => {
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
      record("AC-SIGNIN-session-route-answers", settled === true, { before: signedIn, after: settled });
    });

    await scenario("AC-ROUTES", "the two routes the chip reads answer in this session", async () => {
      const read = await page.evaluate(`(async () => {
        const grab = async (path) => {
          const response = await fetch(path, { credentials: "same-origin", headers: { Accept: "application/json" }, cache: "no-store" });
          return { status: response.status, body: await response.json().catch(() => null) };
        };
        return { session: await grab("/api/session"), users: await grab("/api/enterprise/users?limit=200") };
      })()`, { awaitPromise: true });
      truth.session = read.session;
      truth.users = read.users;
      expected = deriveExpected(read.session.body, read.users.body);
      record("AC-ROUTES-session-200", read.session.status === 200, read.session.status);
      record("AC-ROUTES-users-200", read.users.status === 200, read.users.status);
      record("AC-ROUTES-session-identifies-the-user", expected.userId !== "", Object.keys(read.session.body ?? {}));
      record("AC-ROUTES-session-carries-no-display-name", read.session.body?.display_name === undefined,
        read.session.body?.display_name);
      record("AC-ROUTES-users-contract", read.users.body?.contract_version === USERS_CONTRACT,
        read.users.body?.contract_version);
      record("AC-ROUTES-users-items-is-a-list", Array.isArray(read.users.body?.items),
        { items: read.users.body?.items?.length ?? null, cursor: read.users.body?.next_cursor ?? null });
      record("AC-ROUTES-actor-row-in-the-catalogue", expected.rowFound,
        { user_id: expected.userId, items: expected.itemCount, cursor: expected.nextCursor });
    });

    await scenario("AC-ENTRY", "the identity document is opened on the register's own project", async () => {
      const register = await page.evaluate(
        `fetch("/api/projects", { credentials: "same-origin", headers: { Accept: "application/json" }, cache: "no-store" })
          .then((response) => response.json())
          .then((payload) => (payload.projects || []).map((row) => String(row.project_id)).sort())`,
        { awaitPromise: true },
      );
      observed.register = register;
      record("AC-ENTRY-register-non-empty", Array.isArray(register) && register.length > 0, register);
      const target = String((register || [])[0] ?? "");
      observed.project = target;
      requests.length = 0;
      apiFailures.length = 0;
      exceptions.length = 0;
      consoleErrors.length = 0;
      await page.navigate(
        `${baseUrl}/identity/workbench?project=${encodeURIComponent(target)}`,
        "[data-cubi-context]",
        "identity workbench document",
      );
      await page.waitFor(
        `(() => { const c = window.__CUBI_IDENTITY__; return Boolean(c) && c.environment === "workbench"; })()`,
        "the identity shell renders",
        PAINT_WAIT,
      );
      await page.waitFor(
        `(() => { const chip = document.querySelector("#user-chip"); return Boolean(chip) && chip.dataset.actorStatus !== "idle"; })()`,
        "the chip's actor read settles",
        PAINT_WAIT,
      );
    });

    await scenario("AC-PAINT", "the painted chip equals the route answer, through the shipped resolver", async () => {
      const painted = await readChip(page);
      observed.painted = painted;
      record("AC-PAINT-chip-present", painted.chip_found === true, painted.chip_found);
      record("AC-PAINT-status-ready", painted.status === "ready", painted.status);
      record("AC-PAINT-name-is-the-served-name", painted.name === expected.displayName,
        { painted: painted.name, expected: expected.displayName, name_source: expected.nameSource });
      record("AC-PAINT-role-is-the-served-roles", painted.role === (expected.roleText || painted.resolver?.code || ""),
        { painted: painted.role, served_roles: expected.roles });
      record("AC-PAINT-initials-follow-the-stored-name", painted.initials === expected.initials,
        { painted: painted.initials, expected: expected.initials, row_found: expected.rowFound });
      record("AC-PAINT-aria-label-is-the-served-name", painted.aria === expected.displayName, painted.aria);
      const resolver = painted.resolver ?? {};
      record("AC-PAINT-resolver-imported", !resolver.import_error, resolver.import_error ?? "ok");
      record("AC-PAINT-resolver-name-matches-dom", resolver.displayName === painted.name,
        { resolver: resolver.displayName, dom: painted.name });
      record("AC-PAINT-resolver-user-matches-route", String(resolver.userId) === expected.userId,
        { resolver: resolver.userId, route: expected.userId });
      record("AC-PAINT-resolver-tenant-matches-route", String(resolver.tenantId) === expected.tenantId,
        { resolver: resolver.tenantId, route: expected.tenantId });
      record("AC-PAINT-resolver-roles-match-route", JSON.stringify(resolver.roles) === JSON.stringify(expected.roles),
        { resolver: resolver.roles, route: expected.roles });
      record("AC-PAINT-resolver-names-its-source", resolver.nameSource === expected.nameSource, resolver.nameSource);
      record("AC-PAINT-resolver-carries-no-code", resolver.code === null, resolver.code);
    });

    await scenario("AC-INVENTED", "no authored person, role, tenant or sample project survives in the shell", async () => {
      const painted = await readChip(page);
      record("AC-INVENTED-topbar-clean", inventedHits(painted.topbar_text).length === 0,
        { hits: inventedHits(painted.topbar_text), text: painted.topbar_text });
      record("AC-INVENTED-slots-hold-no-authored-value",
        [painted.name, painted.role, painted.initials].every((value) => inventedHits(value).length === 0),
        [painted.name, painted.role, painted.initials]);
      const documentHits = inventedHits(await page.evaluate(`document.body.textContent`));
      observed.document_invented_hits = documentHits;
      /* The Reports sample sheet still carries its authored preparer line, which this unit was told to
         leave registered rather than rewritten; the claim being witnessed is that the shell chrome
         carries none of it, so a document-wide hit is reported here, not asserted as a red. */
      log(`document-wide occurrences left standing (out of this unit's scope): ${JSON.stringify(documentHits)}`);
    });

    await scenario("AC-SHEET", "the account sheet states the session's own ids, roles and name route", async () => {
      await openSheet(page);
      const sheet = await readDialog(page);
      observed.sheet_en = sheet;
      const values = (sheet.rows || []).map((row) => row.value);
      record("AC-SHEET-opened", sheet.open === true, sheet.open);
      record("AC-SHEET-title-is-the-served-name", sheet.title === expected.displayName,
        { title: sheet.title, expected: expected.displayName });
      record("AC-SHEET-subtitle-follows-the-served-roles",
        expected.roleText ? sheet.subtitle === expected.roleText : Boolean(sheet.subtitle) && !sheet.subtitle.includes("common."),
        { subtitle: sheet.subtitle, roles: expected.roleText });
      record("AC-SHEET-three-labelled-rows", (sheet.rows || []).length === 3, sheet.rows);
      record("AC-SHEET-account-equals-route-user", values.includes(expected.userId),
        { expected: expected.userId, painted: values });
      record("AC-SHEET-tenant-equals-route-tenant", values.includes(expected.tenantId),
        { expected: expected.tenantId, painted: values });
      record("AC-SHEET-roles-equals-route-roles", values.includes(expected.roleText),
        { expected: expected.roleText, painted: values });
      record("AC-SHEET-labels-render-from-the-bundle",
        (sheet.rows || []).every((row) => row.label && !row.label.includes("common.")), sheet.rows);
      const hint = (sheet.hints || []).find((text) => text.includes("/api/")) ?? "";
      observed.name_route_hint = hint;
      record("AC-SHEET-hint-names-the-route-that-named-it",
        hint.endsWith(expected.nameSource === "enterprise-users" ? "/api/enterprise/users" : "/api/session"), hint);
      record("AC-SHEET-carries-no-authored-value", inventedHits(sheet.text).length === 0, inventedHits(sheet.text));
      await page.screenshot("identity-actor-sheet-en.png", { x: 780, y: 0, width: 660, height: 560, scale: 1 });
      await closeSheet(page);
    });

    await scenario("AC-SHELL", "the chip is the shell's, not a screen's: it survives a route change", async () => {
      const before = await readChip(page);
      await page.evaluate(`(() => { location.hash = "#/system"; return true; })()`);
      await page.waitFor(`document.querySelector("#view")?.textContent.length > 0`, "the design-system sheet paints");
      const after = await readChip(page);
      record("AC-SHELL-name-stable", before.name === after.name, { before: before.name, after: after.name });
      record("AC-SHELL-role-stable", before.role === after.role, { before: before.role, after: after.role });
      record("AC-SHELL-initials-stable", before.initials === after.initials,
        { before: before.initials, after: after.initials });
      record("AC-SHELL-status-still-ready", after.status === "ready", after.status);
      await page.evaluate(`(() => { location.hash = "#/workbench"; return true; })()`);
      await page.waitFor(`document.querySelector("#view")?.textContent.length > 0`, "back to the workbench screen");
    });

    await scenario("AC-FA", "the same session paints the same actor in the Persian sheet", async () => {
      await page.setSelect("#lang-select", "fa");
      await page.waitFor(`document.documentElement.dir === "rtl"`, "the document flips to RTL", 30000);
      const painted = await readChip(page);
      record("AC-FA-name-is-the-served-name", painted.name === expected.displayName,
        { painted: painted.name, expected: expected.displayName });
      record("AC-FA-role-is-the-served-roles", painted.role === (expected.roleText || painted.resolver?.code || ""),
        painted.role);
      record("AC-FA-topbar-clean", inventedHits(painted.topbar_text).length === 0, inventedHits(painted.topbar_text));
      await openSheet(page);
      const sheet = await readDialog(page);
      observed.sheet_fa = sheet;
      const enLabels = (observed.sheet_en?.rows || []).map((row) => row.label);
      const faLabels = (sheet.rows || []).map((row) => row.label);
      record("AC-FA-labels-localised",
        faLabels.length === enLabels.length && faLabels.length === 3
        && faLabels.every((label, index) => label && label !== enLabels[index] && !label.includes("common.")),
        { en: enLabels, fa: faLabels });
      record("AC-FA-values-unchanged",
        (sheet.rows || []).map((row) => row.value).join("")
          === (observed.sheet_en?.rows || []).map((row) => row.value).join(""),
        { fa: sheet.rows, en: observed.sheet_en?.rows });
      record("AC-FA-title-still-the-served-name", sheet.title === expected.displayName, sheet.title);
      record("AC-FA-hint-names-the-same-route", (sheet.hints || []).some((text) =>
        text.endsWith(expected.nameSource === "enterprise-users" ? "/api/enterprise/users" : "/api/session")),
      sheet.hints);
      record("AC-FA-carries-no-authored-value", inventedHits(sheet.text).length === 0, inventedHits(sheet.text));
      await page.screenshot("identity-actor-sheet-fa.png", { x: 0, y: 0, width: 1440, height: 620, scale: 1 });
      await closeSheet(page);
      await page.setSelect("#lang-select", "en");
      await page.waitFor(`document.documentElement.dir === "ltr"`, "back to LTR", 30000);
    });

    await scenario("AC-WIDTHS", "at small widths the bound name is hidden, never replaced", async () => {
      const probe = async (device) => {
        await page.click(`[data-device-btn="${device}"]`);
        await page.waitFor(`document.body.dataset.device === ${JSON.stringify(device)}`, `${device} preview applied`);
        return page.evaluate(`(() => {
          const chip = document.querySelector("#user-chip");
          const meta = chip.querySelector(".user-chip__meta");
          const avatar = chip.querySelector('[data-actor="initials"]');
          const shown = (el) => getComputedStyle(el).display !== "none";
          return { chip: shown(chip), meta: shown(meta), initials: avatar.textContent.trim() };
        })()`);
      };
      observed.tablet = await probe("tablet");
      record("AC-WIDTHS-tablet-hides-the-name-block", observed.tablet.meta === false, observed.tablet);
      record("AC-WIDTHS-tablet-keeps-the-served-initials",
        observed.tablet.chip === true && observed.tablet.initials === expected.initials, observed.tablet);
      observed.mobile = await probe("mobile");
      record("AC-WIDTHS-mobile-hides-the-chip", observed.mobile.chip === false, observed.mobile);
      await page.click('[data-device-btn="desktop"]');
      await page.waitFor(`document.body.dataset.device === "desktop"`, "desktop preview restored");
      const restored = await readChip(page);
      record("AC-WIDTHS-desktop-restores-the-bound-name", restored.name === expected.displayName, restored.name);
    });

    await scenario("AC-CENSUS", "the chip's reads are GETs on the two mounted routes, one users call only", async () => {
      const paths = requests.map((entry) => {
        try {
          return { method: entry.method, path: new URL(entry.url).pathname, search: new URL(entry.url).search };
        } catch {
          return { method: entry.method, path: entry.url, search: "" };
        }
      });
      observed.api_requests = paths.map((entry) => `${entry.method} ${entry.path}${entry.search}`);
      const sessionReads = paths.filter((entry) => entry.path === "/api/session");
      const usersReads = paths.filter((entry) => entry.path === "/api/enterprise/users");
      record("AC-CENSUS-every-api-read-is-get", paths.every((entry) => entry.method === "GET"),
        paths.filter((entry) => entry.method !== "GET"));
      record("AC-CENSUS-session-was-read", sessionReads.length >= 1, sessionReads.length);
      record("AC-CENSUS-users-read-exactly-once", usersReads.length === 1,
        usersReads.map((entry) => `${entry.path}${entry.search}`));
      record("AC-CENSUS-users-read-pages-wide", usersReads.every((entry) => entry.search.includes("limit=200")),
        usersReads.map((entry) => entry.search));
      record("AC-CENSUS-no-per-user-probe",
        paths.every((entry) => !/^\/api\/enterprise\/users\/./.test(entry.path)), observed.api_requests);
      record("AC-CENSUS-no-4xx-5xx-on-api", apiFailures.length === 0, apiFailures.slice(0, 4));
    });

    await scenario("AC-QUIET", "the bound shell loads without a thrown error or a console fault", async () => {
      record("AC-QUIET-no-exceptions", exceptions.length === 0, exceptions.slice(0, 3));
      record("AC-QUIET-no-console-errors", consoleErrors.length === 0, consoleErrors.slice(0, 3));
    });

    await page.screenshot("identity-actor-chip.png", { x: 0, y: 0, width: 1440, height: 120, scale: 1 });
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
    harness: "identity-actor-chip",
    started_at: startedAt,
    head,
    gitHead: head,
    testedCodeSha: process.env.CUBI_TESTED_CODE_SHA ?? head,
    preview: baseUrl,
    expected,
    session_route: truth.session,
    users_route_head: {
      status: truth.users?.status,
      contract_version: truth.users?.body?.contract_version ?? null,
      item_count: Array.isArray(truth.users?.body?.items) ? truth.users.body.items.length : null,
      next_cursor: truth.users?.body?.next_cursor ?? null,
    },
    register: observed.register,
    project: observed.project,
    painted: observed.painted,
    sheet: { en: observed.sheet_en, fa: observed.sheet_fa },
    widths: { tablet: observed.tablet, mobile: observed.mobile },
    api_requests: observed.api_requests,
    document_invented_hits: observed.document_invented_hits,
    name_route_hint: observed.name_route_hint,
    exceptions,
    console_errors: consoleErrors,
    api_failures: apiFailures,
  };
  stampWitnessReport(report, scenarios);
  report.total_checks = checks.length;
  report.passed_checks = checks.filter((row) => row.status === "pass").length;
  const json = JSON.stringify(report, null, 2);
  const file = join(outDir, "identity-actor-chip.json");
  writeFileSync(join(outDir, "identity-actor-chip.json"), `${json}\n`);
  log(`report: ${file} (${report.passed_checks}/${report.total_checks} checks, verdict ${report.status})`);
  console.log(`ACTOR_CHIP_WITNESS ${report.status} checks=${report.passed_checks}/${report.total_checks} scenarios=${scenarios.length}`);
  if (report.status !== "passed") process.exitCode = 1;
}

main().catch((error) => {
  console.log(`ACTOR_CHIP_WITNESS aborted: ${error instanceof Error ? error.stack : String(error)}`);
  process.exitCode = 1;
});
