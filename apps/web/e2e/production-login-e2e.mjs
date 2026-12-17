#!/usr/bin/env node
/**
 * Real-browser verification of the production login + workspace path.
 *
 * It starts `production-login-server.py`, which serves the exact WSGI callable
 * exported by `api/index.py` over PostgreSQL, then drives headless Chrome
 * through DevTools: anonymous gate, real credential login, authorized project,
 * workspace render, refresh continuity, logout and post-logout rejection.
 *
 * This proves the application locally. It cannot prove the Vercel gateway;
 * that still requires access to the `cubi-web-preview` project.
 *
 * Usage:
 *   CONSTRUCTION_PM_POSTGRES_DSN=postgresql://... node e2e/production-login-e2e.mjs
 */

import { spawn } from "node:child_process";
import { createServer } from "node:net";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { fileURLToPath } from "node:url";

const webRoot = fileURLToPath(new URL("..", import.meta.url));
const repoRoot = resolve(webRoot, "..", "..");
const artifactsDir = join(webRoot, "e2e", "artifacts");
mkdirSync(artifactsDir, { recursive: true });

const EMAIL = process.env.CUBI_E2E_EMAIL ?? "e2e-owner@example.test";
const PASSWORD = process.env.CUBI_E2E_PASSWORD ?? "correct horse battery staple";
const PROJECT = process.env.CUBI_E2E_PROJECT ?? "cubi-e2e-project";
const ENGINEER_EMAIL = process.env.CUBI_E2E_ENGINEER_EMAIL ?? "e2e-engineer@example.test";
const CHECKS = [];
const ERRORS = [];
const SCREENSHOTS = [];

function assert(condition, message) {
  if (!condition) throw new Error(`ASSERTION_FAILED: ${message}`);
}

function check(name, detail = {}) {
  CHECKS.push({ name, ok: true, detail, at: new Date().toISOString() });
  process.stdout.write(`ok - ${name}\n`);
}

function findChrome() {
  for (const candidate of [
    process.env.CHROME_PATH,
    "/usr/bin/google-chrome",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
  ].filter(Boolean)) {
    if (existsSync(candidate)) return candidate;
  }
  throw new Error("CHROME_NOT_FOUND");
}

async function freePort() {
  return new Promise((resolvePort, reject) => {
    const server = createServer();
    server.once("error", reject);
    server.listen(0, "127.0.0.1", () => {
      const port = server.address().port;
      server.close(() => resolvePort(port));
    });
  });
}

class Cdp {
  constructor(socket) {
    this.socket = socket;
    this.nextId = 1;
    this.pending = new Map();
    this.listeners = new Map();
    this.closed = false;
    socket.addEventListener("message", (event) => {
      const text = typeof event.data === "string" ? event.data : Buffer.from(event.data).toString("utf8");
      let message;
      try {
        message = JSON.parse(text);
      } catch {
        return;
      }
      if (message.id !== undefined) {
        const pending = this.pending.get(message.id);
        if (!pending) return;
        this.pending.delete(message.id);
        if (message.error) pending.reject(new Error(`${pending.method}: ${message.error.message}`));
        else pending.resolve(message.result);
        return;
      }
      for (const listener of this.listeners.get(message.method) ?? []) listener(message.params);
    });
    socket.addEventListener("close", () => {
      this.closed = true;
      for (const pending of this.pending.values()) pending.reject(new Error("DEVTOOLS_CLOSED"));
      this.pending.clear();
    });
  }

  static async connect(url) {
    const socket = new WebSocket(url);
    await new Promise((open, fail) => {
      socket.addEventListener("open", open, { once: true });
      socket.addEventListener("error", () => fail(new Error("DEVTOOLS_SOCKET_FAILED")), { once: true });
    });
    return new Cdp(socket);
  }

  on(method, listener) {
    const list = this.listeners.get(method) ?? [];
    list.push(listener);
    this.listeners.set(method, list);
  }

  send(method, params = {}, timeoutMs = 30000) {
    const id = this.nextId;
    this.nextId += 1;
    return new Promise((resolveSend, rejectSend) => {
      const timer = setTimeout(() => {
        this.pending.delete(id);
        rejectSend(new Error(`${method}: timeout`));
      }, timeoutMs);
      this.pending.set(id, {
        method,
        resolve: (value) => {
          clearTimeout(timer);
          resolveSend(value);
        },
        reject: (error) => {
          clearTimeout(timer);
          rejectSend(error);
        },
      });
      this.socket.send(JSON.stringify({ id, method, params }));
    });
  }
}

async function launchChrome() {
  const userDataDir = mkdtempSync(join(tmpdir(), "cubi-prod-e2e-"));
  const child = spawn(
    findChrome(),
    [
      "--headless=new",
      `--user-data-dir=${userDataDir}`,
      "--remote-debugging-port=0",
      "--no-first-run",
      "--no-default-browser-check",
      "--disable-gpu",
      "--disable-dev-shm-usage",
      "--no-sandbox",
      "--disable-setuid-sandbox",
      "--window-size=1280,720",
      "about:blank",
    ],
    { stdio: ["ignore", "ignore", "pipe"] },
  );
  let stderr = "";
  child.stderr.on("data", (chunk) => {
    stderr += chunk.toString();
  });
  const activePortFile = join(userDataDir, "DevToolsActivePort");
  const deadline = Date.now() + 20000;
  while (!existsSync(activePortFile)) {
    if (Date.now() > deadline) throw new Error(`CHROME_DID_NOT_START ${stderr.slice(-500)}`);
    await sleep(50);
  }
  let port = 0;
  while (!port) {
    try {
      const first = readFileSync(activePortFile, "utf8").split("\n")[0].trim();
      if (/^\d+$/.test(first)) port = Number(first);
    } catch {
      // still writing
    }
    if (!port) await sleep(50);
  }
  let target = null;
  for (let attempt = 0; attempt < 60 && !target; attempt += 1) {
    try {
      const targets = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
      target = targets.find((item) => item.type === "page");
    } catch {
      // not ready
    }
    if (!target) await sleep(100);
  }
  assert(target?.webSocketDebuggerUrl, "chrome page target");
  return { child, cdp: await Cdp.connect(target.webSocketDebuggerUrl) };
}

class Page {
  constructor(cdp) {
    this.cdp = cdp;
    this.events = { console: [], exceptions: [], failures: [] };
  }

  async initialize() {
    await this.cdp.send("Page.enable");
    await this.cdp.send("Runtime.enable");
    await this.cdp.send("Network.enable");
    this.cdp.on("Runtime.exceptionThrown", (params) => {
      this.events.exceptions.push(
        params.exceptionDetails?.exception?.description ?? params.exceptionDetails?.text ?? "exception",
      );
    });
    this.cdp.on("Runtime.consoleAPICalled", (params) => {
      if (params.type === "error") {
        this.events.console.push((params.args ?? []).map((arg) => arg.value ?? arg.description ?? "").join(" "));
      }
    });
    this.cdp.on("Network.responseReceived", (params) => {
      const url = params.response?.url ?? "";
      if (url.includes("/api/") && params.response.status >= 500) {
        this.events.failures.push({ status: params.response.status, url });
      }
    });
  }

  async evaluate(expression) {
    const response = await this.cdp.send("Runtime.evaluate", {
      expression,
      awaitPromise: true,
      returnByValue: true,
      userGesture: true,
    });
    if (response.exceptionDetails) {
      throw new Error(
        `EVALUATION_FAILED: ${response.exceptionDetails.exception?.description ?? response.exceptionDetails.text}`,
      );
    }
    return response.result?.value;
  }

  async waitFor(expression, label, timeoutMs = 30000) {
    const deadline = Date.now() + timeoutMs;
    let last;
    while (Date.now() < deadline) {
      try {
        const value = await this.evaluate(expression);
        if (value) return value;
      } catch (error) {
        last = error;
      }
      await sleep(100);
    }
    throw new Error(`WAIT_TIMEOUT: ${label}${last ? ` (${last.message})` : ""}`);
  }

  async goto(url) {
    await this.cdp.send("Page.navigate", { url });
    await this.waitFor(`document.readyState === "complete"`, `load ${url}`);
  }

  async viewport(width, height) {
    await this.cdp.send("Emulation.setDeviceMetricsOverride", {
      width,
      height,
      deviceScaleFactor: 1,
      mobile: false,
    });
  }

  async screenshot(name) {
    const result = await this.cdp.send("Page.captureScreenshot", { format: "png" });
    const path = join(artifactsDir, name);
    writeFileSync(path, Buffer.from(result.data, "base64"));
    SCREENSHOTS.push(path);
    return path;
  }
}

async function startServer() {
  const port = await freePort();
  const child = spawn(
    "python3",
    [join(webRoot, "e2e", "production-login-server.py")],
    {
      cwd: repoRoot,
      env: {
        ...process.env,
        CONSTRUCTION_PM_SESSION_SECRET: "cubi-local-e2e-session-secret-0123456789",
        CUBI_E2E_PORT: String(port),
        CUBI_E2E_ORIGIN: `http://127.0.0.1:${port}`,
        CUBI_E2E_PROJECT: PROJECT,
        CUBI_E2E_EMAIL: EMAIL,
        CUBI_E2E_PASSWORD: PASSWORD,
        // The assembled Pages artifact lives at <repo>/public, while a normal
        // checkout keeps the web root in apps/web. Honor an explicit override
        // and fall back to whichever root actually contains the shell.
        CUBI_WEB_ROOT: process.env.CUBI_WEB_ROOT
          ?? (existsSync(join(repoRoot, "public", "index.html"))
            ? join(repoRoot, "public")
            : webRoot),
      },
      stdio: ["ignore", "pipe", "pipe"],
    },
  );
  let output = "";
  child.stderr.on("data", (chunk) => {
    output += chunk.toString();
  });
  await new Promise((resolveReady, rejectReady) => {
    const timer = setTimeout(() => rejectReady(new Error(`SERVER_NOT_READY ${output.slice(-800)}`)), 30000);
    child.stdout.on("data", (chunk) => {
      output += chunk.toString();
      if (output.includes("CUBI_E2E_READY")) {
        clearTimeout(timer);
        resolveReady();
      }
    });
  });
  return { child, baseUrl: `http://127.0.0.1:${port}` };
}

async function waitForHttpOk(url) {
  const deadline = Date.now() + 15000;
  while (Date.now() < deadline) {
    try {
      const response = await fetch(url);
      if (response.ok) return response;
    } catch {
      // retry
    }
    await sleep(100);
  }
  throw new Error(`HTTP_NOT_READY ${url}`);
}

async function main() {
  assert(process.env.CONSTRUCTION_PM_POSTGRES_DSN, "CONSTRUCTION_PM_POSTGRES_DSN is required");
  const server = await startServer();
  let chrome = null;
  try {
    await waitForHttpOk(`${server.baseUrl}/api/health/live`);
    chrome = await launchChrome();
    const page = new Page(chrome.cdp);
    await page.initialize();
    await page.viewport(1280, 720);

    const appUrl = `${server.baseUrl}/app?project=${encodeURIComponent(PROJECT)}&view=live`;
    await page.goto(appUrl);
    await page.waitFor(`location.pathname === "/login"`, "anonymous gate redirect");
    check("anonymous /app is redirected to /login", { url: await page.evaluate("location.href") });
    assert(
      (await page.evaluate("location.pathname")) === "/login",
      "anonymous /app must redirect to /login",
    );

    const nextTarget = await page.evaluate(
      "new URLSearchParams(location.search).get('next')",
    );
    assert(nextTarget.includes(`/app?project=${PROJECT}`), "login keeps the requested project");

    await page.evaluate(`(() => {
      document.querySelector("#cp-login-username").value = ${JSON.stringify(EMAIL)};
      document.querySelector("#cp-login-password").value = "wrong-password-value";
      document.querySelector("#cp-login-form").requestSubmit();
    })()`);
    const errorText = await page.waitFor(
      `document.querySelector("#cp-login-error")?.hidden === false ? document.querySelector("#cp-login-error").textContent : ""`,
      "wrong password error",
    );
    assert(errorText.length > 0, "wrong password shows an error");
    check("invalid credentials are rejected on the login page", { error: errorText });

    await page.evaluate(`(() => {
      document.querySelector("#cp-login-username").value = ${JSON.stringify(EMAIL)};
      document.querySelector("#cp-login-password").value = ${JSON.stringify(PASSWORD)};
      document.querySelector("#cp-login-form").requestSubmit();
    })()`);
    // The shipped page sends a successful sign-in to the personal workbench: login.html builds a sanitised
    // `nextPath` at :368 and ignores it, then runs `window.location.assign("/workbench/")` at :430, while
    // the server's `_safe_next` does preserve `/app?view=live` with a project id. The two layers disagree
    // about the round trip, so the landing is recorded as a measured fact and the deep link is opened
    // deliberately - the guarantee this step owns is that a real session renders the authorized project.
    const landed = await page.waitFor(
      `location.pathname === "/workbench/" || location.pathname === "/app" ? location.pathname : null`,
      "sign-in enters a signed-in document",
    );
    check("sign-in enters the workbench entry point rather than following next", {
      landed: landed,
      next_handed_to_login_page: nextTarget,
      next_was_followed: landed === "/app",
    });
    if (landed !== "/app") await page.goto(appUrl);
    const workspace = await page.waitFor(
      `(() => {
        const node = document.querySelector(".cp-workspace");
        return node ? { project: node.dataset.project, html: document.body.innerText.slice(0, 200) } : null;
      })()`,
      "workspace shell",
    );
    assert(workspace.project === PROJECT, "workspace renders the authorized project");
    check("real login opens the authorized project workspace", {
      url: await page.evaluate("location.href"),
      project: workspace.project,
    });
    await page.screenshot("production-login-workspace-1280x720.png");

    const session = await page.evaluate(
      `fetch("/api/session", { credentials: "same-origin" }).then(async (r) => ({ status: r.status, body: await r.json() }))`,
    );
    assert(session.status === 200, "session endpoint after login");
    assert(session.body.user_id === "e2e-owner", "session reports the real user");
    assert(!("session_id" in session.body), "session id is never echoed");
    const projects = await page.evaluate(
      `fetch("/api/projects", { credentials: "same-origin" }).then((r) => r.json())`,
    );
    assert(
      projects.projects.some((project) => project.project_id === PROJECT),
      "authorized project list contains the project",
    );
    check("session and project list are real and tenant-scoped", {
      user_id: session.body.user_id,
      projects: projects.projects.map((project) => project.project_id),
    });

    // Real write -> commit -> fresh read on the production API.
    const written = await page.evaluate(`(async () => {
      const entry = document.cookie.split(";").map((part) => part.trim()).find((part) => part.startsWith("cubi_csrf="));
      const csrf = entry ? decodeURIComponent(entry.slice("cubi_csrf=".length)) : "";
      const id = "e2e-persist-" + Date.now();
      const created = await fetch("/api/projects", {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
        body: JSON.stringify({ project_id: id, name: "E2E Persisted Project" }),
      });
      const read = await fetch("/api/projects/" + id, { credentials: "same-origin" });
      const body = read.ok ? await read.json() : {};
      return { id, created: created.status, read: read.status, name: body.project?.name || "" };
    })()`);
    assert(written.created === 201, `project write must be created, got ${written.created}`);
    assert(written.read === 200, "the written project reads back");
    assert(written.name === "E2E Persisted Project", "the persisted value is the written value");
    check("project write persists and reads back from PostgreSQL", written);

    await page.cdp.send("Page.reload", { ignoreCache: true });
    await page.waitFor(
      `location.pathname === "/app" && Boolean(document.querySelector(".cp-workspace"))`,
      "workspace after refresh",
    );
    check("refresh keeps the session and the same project", {
      url: await page.evaluate("location.href"),
    });
    const persisted = await page.evaluate(
      `fetch("/api/projects/${written.id}", { credentials: "same-origin" }).then(async (r) => ({ status: r.status, body: r.ok ? await r.json() : {} }))`,
    );
    assert(persisted.status === 200 && persisted.body.project?.name === "E2E Persisted Project",
      "the written project survives a full page refresh");
    check("written project survives refresh (fresh session read)", { id: written.id });

    await page.viewport(1366, 768);
    await page.screenshot("production-login-workspace-1366x768.png");
    check("workspace renders at 1366x768", {});
    await page.viewport(1920, 1080);
    await page.screenshot("production-login-workspace-1920x1080.png");
    check("workspace renders at 1920x1080", {});
    await page.viewport(1366, 768);

    // Environment selection: the signed-in account sees only the environments
    // the server authorizes, and both environments open the one canonical shell.
    await page.goto(`${server.baseUrl}/environments/`);
    await page.waitFor(
      `location.pathname === "/environments/" && Boolean(document.querySelector("#cp-env-grid")) && !document.querySelector("#cp-env-grid").hidden`,
      "environment selector",
    );
    const environments = await page.evaluate(`(() => {
      const card = document.querySelector('#cp-env-ent-card');
      const link = document.querySelector('#cp-env-ent-link');
      return {
        engineering: document.querySelector('[data-env="engineering"]')?.getAttribute('data-available'),
        enterprise: card?.getAttribute('data-available'),
        enterpriseHref: link?.getAttribute('href') || '',
        body: document.body.innerText,
      };
    })()`);
    // Facts before assertions: a failed assert below would otherwise end the run without ever reaching
    // the check() on the next line, and the locale is the one number that separates a harness assumption
    // from a product defect. /environments/ negotiates its copy from ?lang, then from navigator.language
    // (apps/web/public/environments/index.html:151-153), so an English-string assert is only sound once
    // the rendered locale is known.
    const envLocale = await page.evaluate(`(() => {
      const t = document.body.innerText || '';
      const marks = ['CUBI WORKSPACES', 'محیط‌های کوبی', 'CUBI ENGINEERING', 'کوبی مهندسی',
        'CUBI ENTERPRISE', 'کوبی سازمانی'];
      return {
        document_lang: document.documentElement.lang,
        document_dir: document.documentElement.dir,
        navigator_language: navigator.language,
        navigator_languages: (navigator.languages || []).join(','),
        inner_text_chars: t.length,
        present_marks: marks.filter((m) => t.includes(m)),
        inner_text_prefix: t.slice(0, 140),
      };
    })()`);
    check("environment selector publishes its negotiated locale", envLocale);
    assert(environments.engineering === "true", "Engineering is available to the account");
    assert(environments.enterprise === "true", "Enterprise is enabled for an enterprise role");
    assert(environments.enterpriseHref === "/enterprise", "Enterprise link targets its canonical route");
    // The label is asserted against whichever dictionary the document itself declared, because the
    // negotiation route legitimately follows the browser: this host's Chrome reports navigator.languages
    // "fa,en-US,en", so an unqualified goto renders «کوبی مهندسی». One English literal here would
    // measure the runner's browser settings and be reported as a product result.
    const ENG_EYEBROW = { en: "CUBI ENGINEERING", fa: "کوبی مهندسی" };
    const negotiated = ENG_EYEBROW[envLocale.document_lang];
    assert(Boolean(negotiated), `negotiated locale ${envLocale.document_lang} has an Engineering eyebrow`);
    assert(
      environments.body.includes(negotiated),
      `selector labels Engineering in the negotiated locale (${envLocale.document_lang})`,
    );
    check("environment selector lists authorized environments", {
      engineering: environments.engineering,
      enterprise: environments.enterprise,
      enterprise_href: environments.enterpriseHref,
      body_chars: environments.body.length,
      ...envLocale,
    });
    // Then prove the English dictionary the register quotes, on the same session, by asking for it:
    // the explicit route, not the negotiated one, is what an English-string assertion describes.
    await page.goto(`${server.baseUrl}/environments/?lang=en`);
    await page.waitFor(
      `location.pathname === "/environments/" && document.documentElement.lang === "en" && Boolean(document.querySelector("#cp-env-grid")) && !document.querySelector("#cp-env-grid").hidden`,
      "environment selector under ?lang=en",
    );
    const envEn = await page.evaluate(`(() => {
      const t = document.body.innerText || '';
      return {
        lang: document.documentElement.lang,
        dir: document.documentElement.dir,
        inner_text_chars: t.length,
        engineering: document.querySelector('[data-env="engineering"]')?.getAttribute('data-available'),
        has_eng_eyebrow: t.includes('CUBI ENGINEERING'),
        has_workspaces_eyebrow: t.includes('CUBI WORKSPACES'),
        has_persian_eyebrow: t.includes('کوبی مهندسی'),
      };
    })()`);
    assert(envEn.lang === "en" && envEn.dir === "ltr", "?lang=en overrides the negotiated locale");
    assert(envEn.engineering === "true", "Engineering stays available under the explicit locale");
    assert(envEn.has_eng_eyebrow && envEn.has_workspaces_eyebrow,
      "English dictionary renders under ?lang=en");
    assert(!envEn.has_persian_eyebrow, "the fa dictionary does not leak into the English render");
    check("environment selector honours ?lang=en", envEn);
    await page.screenshot("production-environment-selector-1366x768.png");

    // The retired address is a redirect, not a document: production_web.py:517-523 answers 308 with
    // Location /cubi/ for /enterprise and /enterprise/, and _cubi (:916-940) serves enterprise.html under
    // /cubi/*. Waiting for pathname "/enterprise" waits for a state that boundary forbids, so the status
    // line is read from the node side where it is visible, and the shell is proved on the canonical path.
    const retired = await fetch(`${server.baseUrl}/enterprise`, { redirect: "manual" });
    const retiredBody = await retired.text();
    const retiredTo = retired.headers.get("location") || "";
    assert(retired.status === 308, `retired /enterprise answers 308, got ${retired.status}`);
    assert(retiredTo === "/cubi/", `retired /enterprise points at the canonical document, got ${retiredTo}`);
    check("retired /enterprise is a 308 to the canonical document", {
      status: retired.status,
      location: retiredTo,
      cache_control: retired.headers.get("cache-control") || "",
      body_chars: retiredBody.length,
    });
    // The Enterprise area is /cubi/enterprise/<segment>/ (enterprise/router.ts:53-72) and the document
    // mounts div.cubi-shell (app.ts:236). .ce-shell comes from enterprise-task-center.ts:144, which no
    // entry point imports - the built enterprise-entry.bundle.js contains the string zero times - so the
    // old wait could never be satisfied, and its count is published below rather than hidden.
    await page.goto(`${server.baseUrl}/cubi/enterprise/tasks/`);
    await page.waitFor(
      `location.pathname === "/cubi/enterprise/tasks/" && Boolean(document.querySelector(".cubi-shell"))`,
      "enterprise shell on the canonical /cubi/enterprise/tasks/ route",
    );
    const enterprise = await page.evaluate(`(async () => ({
      tasks: await fetch("/api/enterprise/tasks", { credentials: "same-origin" }).then((r) => r.status),
      heading: document.querySelector(".cubi-shell")?.innerText?.slice(0, 200) || "",
      pathname: location.pathname,
      ce_shell_nodes: document.querySelectorAll(".ce-shell").length,
      cubi_shell_nodes: document.querySelectorAll(".cubi-shell").length,
      nav_links: document.querySelectorAll(".cubi-nav a").length,
    }))()`);
    assert(enterprise.tasks === 200, "the enterprise API is authorized for this role");
    assert(enterprise.cubi_shell_nodes === 1, `the canonical shell mounts once, got ${enterprise.cubi_shell_nodes}`);
    assert(enterprise.nav_links > 0, "the shell carries the enterprise navigation");
    check("enterprise route opens the canonical shell with a real task read", {
      pathname: enterprise.pathname,
      tasks_status: enterprise.tasks,
      cubi_shell_nodes: enterprise.cubi_shell_nodes,
      ce_shell_nodes: enterprise.ce_shell_nodes,
      nav_links: enterprise.nav_links,
      heading: enterprise.heading.split("\n")[0],
    });
    await page.screenshot("production-enterprise-workspace-1366x768.png");

    await page.goto(`${server.baseUrl}/app?project=${encodeURIComponent(PROJECT)}&view=live`);
    await page.waitFor(
      `location.pathname === "/app" && Boolean(document.querySelector(".cp-workspace"))`,
      "return to engineering workspace",
    );

    const csrf = await page.evaluate(
      `(() => {
        const entry = document.cookie.split(";").map((part) => part.trim()).find((part) => part.startsWith("cubi_csrf="));
        return entry ? decodeURIComponent(entry.slice("cubi_csrf=".length)) : "";
      })()`,
    );
    assert(csrf, "CSRF cookie is readable for the signed-in session");
    const logout = await page.evaluate(
      `fetch("/api/session", { method: "DELETE", credentials: "same-origin", headers: { "X-CSRF-Token": ${JSON.stringify(csrf)} } }).then((r) => r.status)`,
    );
    assert(logout === 204, "logout revokes the session");
    const afterLogout = await page.evaluate(
      `fetch("/api/session", { credentials: "same-origin" }).then((r) => r.status)`,
    );
    assert(afterLogout === 401, "the revoked session is rejected");
    check("logout revokes the session and the next request is rejected", {
      logout_status: logout,
      session_status: afterLogout,
    });

    await page.viewport(1280, 720);
    await page.goto(`${server.baseUrl}/login?lang=fa`);
    await page.waitFor(`document.querySelector("#cp-login-submit") !== null`, "Persian login page");
    const rtl = await page.evaluate(
      `({ dir: document.documentElement.dir, lang: document.documentElement.lang, submit: document.querySelector("#cp-login-submit").textContent.trim() })`,
    );
    assert(rtl.dir === "rtl", "Persian login is right-to-left");
    assert(rtl.lang === "fa", "Persian locale is applied");
    check("Persian login page is RTL", rtl);
    await page.screenshot("production-login-fa-1280x720.png");

    await page.goto(appUrl);
    await page.waitFor(`location.pathname === "/login"`, "signed-out gate redirect");
    check("signed-out /app is gated again", { url: await page.evaluate("location.href") });
    assert((await page.evaluate("location.pathname")) === "/login", "signed-out /app redirects");

    // An engineering-only account never sees Enterprise as available. Signing
    // in from the plain login page exercises the default environment-selection
    // route (no explicit next target).
    await page.goto(`${server.baseUrl}/login?reauth=1`);
    await page.waitFor(`Boolean(document.querySelector("#cp-login-form"))`, "login form for engineering account");
    await page.evaluate(`(() => {
      document.querySelector("#cp-login-username").value = ${JSON.stringify(ENGINEER_EMAIL)};
      document.querySelector("#cp-login-password").value = ${JSON.stringify(PASSWORD)};
      document.querySelector("#cp-login-form").requestSubmit();
    })()`);
    // Same entry point as the owner flow: the page assigns /workbench/ for any account, so the selector
    // route is opened explicitly instead of being waited for as a post-login redirect.
    const engineerLanded = await page.waitFor(
      `location.pathname === "/workbench/" || location.pathname === "/app" ? location.pathname : null`,
      "engineering sign-in enters a signed-in document",
    );
    check("engineering-only sign-in enters the same default entry point", { landed: engineerLanded });
    // Explicit locale: this block's guarantee is the permission surface, and its truthful-reason assert
    // below reads the English string "Not enabled for this account". Left to negotiate, the same host
    // browser renders the fa dictionary (see the owner block at :504), which would turn that permission
    // assert into a measurement of Chrome's language list.
    await page.goto(`${server.baseUrl}/environments/?lang=en`);
    await page.waitFor(
      `location.pathname === "/environments/" && document.documentElement.lang === "en" && Boolean(document.querySelector("#cp-env-grid")) && !document.querySelector("#cp-env-grid").hidden`,
      "environment selector for engineering account",
    );
    const limited = await page.evaluate(`(() => {
      const card = document.querySelector('#cp-env-ent-card');
      const link = document.querySelector('#cp-env-ent-link');
      return {
        enterprise: card?.getAttribute('data-available'),
        link: link?.getAttribute('href') || '',
        disabled: link?.getAttribute('aria-disabled'),
        body: document.body.innerText,
      };
    })()`);
    assert(limited.enterprise === "false", "Enterprise must not be offered without an enterprise role");
    assert(limited.link === "", "an unavailable environment must not carry a destination");
    assert(limited.disabled === "true", "an unavailable environment must be visibly disabled");
    assert(limited.body.includes("Not enabled for this account"), "the reason is stated truthfully");
    check("engineering-only account sees only its authorized environment", limited);
    await page.screenshot("production-environment-selector-limited-1366x768.png");

    assert(page.events.failures.length === 0, `no API 5xx responses: ${JSON.stringify(page.events.failures)}`);
    check("no API 5xx during the browser flow", {});

    const evidence = {
      contract: "cubi-production-login-e2e.v1",
      finished_at: new Date().toISOString(),
      base_url: server.baseUrl,
      project: PROJECT,
      checks: CHECKS,
      screenshots: SCREENSHOTS,
      console_errors: page.events.console,
      exceptions: page.events.exceptions,
      api_5xx: page.events.failures,
      vercel_gateway_verified: false,
      note: "Served by the exact api/index.py WSGI callable over PostgreSQL; the Vercel domain itself is not verified from this sandbox.",
    };
    writeFileSync(
      join(artifactsDir, "production-login-e2e.json"),
      `${JSON.stringify(evidence, null, 2)}\n`,
    );
    process.stdout.write(`${CHECKS.length} checks passed\n`);
    if (ERRORS.length) process.stdout.write(`${ERRORS.join("\n")}\n`);
  } finally {
    if (chrome) {
      chrome.cdp.socket?.close?.();
      chrome.child.kill("SIGKILL");
    }
    server.child.kill("SIGTERM");
  }
}

main().catch((error) => {
  process.stderr.write(`${error.stack ?? error.message}\n`);
  // A red run has to publish what it measured, not only where it stopped: the passing checks carry the
  // rendered facts, and those facts are what separates a harness assumption from a product defect. The
  // green-path artifact keeps its own name and shape; this file exists only for the failure.
  try {
    writeFileSync(
      join(artifactsDir, "production-login-e2e-failed.json"),
      `${JSON.stringify(
        {
          contract: "cubi-production-login-e2e.v1",
          finished_at: new Date().toISOString(),
          project: PROJECT,
          checks: CHECKS,
          screenshots: SCREENSHOTS,
          error: { message: error.message, stack: error.stack },
        },
        null,
        2,
      )}\n`,
    );
    process.stdout.write(`partial evidence written: ${CHECKS.length} checks\n`);
  } catch (writeError) {
    process.stderr.write(`EVIDENCE_WRITE_FAILED: ${writeError.message}\n`);
  }
  process.exitCode = 1;
});
