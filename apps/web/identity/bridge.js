/* ==========================================================================
   CUBI connection layer for the visual-identity environments
   --------------------------------------------------------------------------
   This file is the only code the identity environments gained when they were
   attached to the product. It adds no screen, no style and no data source: it
   connects the already-designed environments to things the platform already
   has, and it never invents a capability the backend does not expose.

   Four jobs, all of them bridges to existing CUBI surfaces:

   1. Path-shaped environment deep links (/identity/enterprise) become the
      environment route the document's own hash router already understands.
   2. The Engineering entry inside the identity document exits to the real
      Engineering workspace (/app) instead of the prototype screen, because the
      live environment is the primary one and stays untouched.
   3. Selected project, locale and theme carry over from the workspace keys the
      product already writes, so entering and returning keeps the user's context.
   4. The signed-in identity of the visitor is read from the real session
      endpoint and the carried-over project is checked against the real project
      register. Availability of an entitlement is only ever what the server
      answered; nothing here infers a role from a name.

   Which dataset a screen shows is stated per environment, not per document. The
   resolver in assets/js/source.js owns that answer and writes it onto the context
   object below; this file only prints it, in the status bar and on the injected
   context line, so no screen can be mistaken for production data.
   ========================================================================== */

const IDENTITY_BASE = "/identity";
const LIVE_ENGINEERING_PATH = "/app";
const LIVE_WORKBENCH_PATH = "/workbench/";
const SESSION_ENDPOINT = "/api/session";
const PROJECTS_ENDPOINT = "/api/projects";

/* Keys the workspace already owns. Read-only here: the identity environments
   never write a product preference, so a visit cannot change Engineering. */
const PROJECT_STORAGE_KEY = "cubi:workspace-project";
const LOCALE_STORAGE_KEY = "cubi:workspace-locale";
const THEME_STORAGE_KEY = "cubi:workspace-theme";

/* The two dataset names, kept identical to the resolver's MODE_SAMPLE / MODE_LIVE
   in assets/js/source.js. The resolver writes the current answer onto the context;
   this file only ever reads it. */
const DATA_MODE_SAMPLE = "identity-sample-set";
const DATA_MODE_LIVE = "live-cubi";

/* The prototype's own preference namespace. Seeded once, and only for the
   fields the visitor has never chosen inside this document. */
const PROTO_PREF_KEY = "cubi-design-proto:v1";
const DARK_PRODUCT_THEMES = new Set(["graphite", "midnight"]);

/* Path tail -> the document's existing environment route. ``ai`` is accepted
   beside ``assistant`` because the navigation offers the environment by name. */
const ENVIRONMENT_ROUTES = {
  workbench: "workbench",
  enterprise: "enterprise",
  scenario: "scenario",
  reports: "reports",
  ai: "assistant",
  assistant: "assistant",
};

const read = (key) => {
  try {
    return window.localStorage.getItem(key);
  } catch {
    /* Private mode or a blocked store: the environment still renders. */
    return null;
  }
};

const write = (key, value) => {
  try {
    window.localStorage.setItem(key, value);
  } catch {
    /* Preference persistence is a convenience, never a requirement. */
  }
};

const params = new URLSearchParams(window.location.search);

function selectedProjectId() {
  const fromUrl = (params.get("project") || "").trim();
  if (fromUrl) return fromUrl;
  const stored = read(PROJECT_STORAGE_KEY);
  if (!stored) return "";
  try {
    const parsed = JSON.parse(stored);
    const candidate =
      typeof parsed === "string"
        ? parsed
        : parsed && (parsed.project_id || parsed.projectId || parsed.id);
    return typeof candidate === "string" ? candidate.trim() : "";
  } catch {
    /* The workspace stores a bare id for some releases. */
    return stored.trim().replace(/^"|"$/g, "");
  }
}

function productTheme() {
  const theme = (read(THEME_STORAGE_KEY) || "").trim().toLowerCase();
  if (!theme) return "";
  return DARK_PRODUCT_THEMES.has(theme) ? "dark" : "light";
}

function productLocale() {
  const locale = (read(LOCALE_STORAGE_KEY) || "").trim().toLowerCase();
  if (!locale) return "";
  return locale.startsWith("fa") ? "fa" : "en";
}

/* The workspace link keeps the project the user is reading, so leaving the
   identity document and coming back does not drop them on an empty register. A
   bound screen that opened a *different* project passes it explicitly: the exit
   carries the project in the address, which is the form the workspace reads at
   bootstrap, and it never writes a product preference on the visitor's behalf. */
function liveEngineeringHref(projectIdOverride) {
  const projectId = (projectIdOverride || "").trim() || selectedProjectId();
  const query = new URLSearchParams({ view: "live" });
  if (projectId) query.set("project", projectId);
  return `${LIVE_ENGINEERING_PATH}?${query.toString()}`;
}

function seedPreferences() {
  let prefs = {};
  try {
    prefs = JSON.parse(read(PROTO_PREF_KEY) || "{}") || {};
  } catch {
    prefs = {};
  }
  let changed = false;
  /* The document already honours ?theme= and ?lang=, and those win over the
     carried-over preference; only an unset field is seeded. */
  if (!prefs.theme && !params.get("theme")) {
    const theme = productTheme();
    if (theme) {
      prefs.theme = theme;
      changed = true;
    }
  }
  if (!prefs.lang && !params.get("lang")) {
    const locale = productLocale();
    if (locale) {
      prefs.lang = locale;
      changed = true;
    }
  }
  if (changed) write(PROTO_PREF_KEY, JSON.stringify(prefs));
}

/* A path-shaped deep link must land on its environment before the hash router
   reads the address, so this runs synchronously at module evaluation. */
function resolveEnvironmentRoute() {
  const tail = window.location.pathname
    .slice(IDENTITY_BASE.length)
    .replace(/^\/+|\/+$/g, "");
  if (!tail || tail.includes(".")) return "";
  const route = ENVIRONMENT_ROUTES[tail.toLowerCase()];
  if (!route) return "";
  const hash = `#/${route}`;
  if (window.location.hash !== hash) window.location.hash = hash;
  return route;
}

function escapeText(value) {
  return String(value).replace(/[&<>"']/g, (character) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  })[character]);
}

/* Engineering is the live environment. Every address that would open the
   prototype's Engineering screen instead leaves the identity document for the
   real workspace, so there is only ever one Engineering in the product. */
function interceptEngineeringLinks(event) {
  const anchor = event.target && event.target.closest
    ? event.target.closest('a[href^="#/engineering"]')
    : null;
  if (!anchor) return;
  event.preventDefault();
  event.stopPropagation();
  window.location.assign(liveEngineeringHref());
}

/* The environment switcher is a <select> driven by the document's own change
   handler. Captured before it runs, the Engineering choice becomes a real exit. */
function interceptEngineeringChoice(event) {
  const select = event.target;
  if (!select || select.id !== "context-select") return;
  if (select.value !== "engineering") return;
  event.stopImmediatePropagation();
  event.preventDefault();
  window.location.assign(liveEngineeringHref());
}

function markEngineeringEntry() {
  const anchor = document.querySelector('a[data-nav="engineering"]');
  if (!anchor) return;
  anchor.setAttribute("href", liveEngineeringHref());
  anchor.setAttribute("data-cubi-exit", "engineering");
  const label = anchor.getAttribute("title") || "Engineering";
  anchor.setAttribute(
    "title",
    `${label} — opens the live CUBI workspace (/app)`,
  );
}

/* One rail entry returns to the Personal Workbench, which is the signed-in
   entry to every environment. It reuses the prototype's own rail markup, so no
   style was added for it and the identity sheet stays untouched. */
function addReturnEntry() {
  const rail = document.querySelector(".rail");
  if (!rail || rail.querySelector("[data-cubi-return]")) return;
  const entry = document.createElement("a");
  entry.className = "rail__item";
  entry.href = LIVE_WORKBENCH_PATH;
  entry.setAttribute("data-cubi-return", "workbench");
  entry.setAttribute("aria-label", "Return to the CUBI workbench");
  entry.setAttribute("title", "Return to the CUBI workbench");
  /* Built as nodes rather than markup: nothing here comes from the URL or from
     a server response, and the rail markup mirrors the document's own entries. */
  const icon = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  icon.setAttribute("class", "icon");
  icon.setAttribute("aria-hidden", "true");
  const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
  use.setAttribute("href", "#i-external");
  icon.append(use);
  const label = document.createElement("span");
  label.className = "rail__label";
  label.textContent = "CUBI";
  entry.append(icon, label);
  const spacer = rail.querySelector(".rail__spacer");
  if (spacer && spacer.nextSibling) rail.insertBefore(entry, spacer.nextSibling);
  else rail.append(entry);
}

/* The carried-over context is printed where the document already shows status, and
   it states which dataset the visitor is looking at. ``projectState`` is what the
   real project register answered, never an inference: an unreadable register leaves
   the project stated without a claim about it. The data statement comes from
   ``context.environmentDataMode``, which assets/js/source.js owns; a blocked read
   prints the server's own code instead of quietly falling back to the sample. */
function addContextLine(session, projectState = "unknown") {
  const footer = document.querySelector(".statusbar");
  if (!footer) return;
  let line = footer.querySelector("[data-cubi-context]");
  if (!line) {
    line = document.createElement("span");
    line.className = "statusbar__meta";
    line.setAttribute("data-cubi-context", "true");
    footer.append(line);
  }
  const projectId = selectedProjectId();
  const parts = [];
  if (session && session.tenant_id) parts.push(`Tenant ${session.tenant_id}`);
  if (!projectId) {
    parts.push("No project selected");
  } else if (projectState === "absent") {
    parts.push(`Project ${projectId} is not in your project register`);
  } else {
    parts.push(`Project ${projectId}`);
  }
  const mode = context.environmentDataMode || DATA_MODE_SAMPLE;
  let dataPart = "Environment data is the identity sample set";
  let dataTitle =
    "Selected project and appearance come from your workspace; the rows in " +
    "these environments are the identity line's synthetic sample set.";
  if (context.dataCode) {
    /* A bound environment never falls back to sample rows, so a refusal is stated
       as the server's own code rather than as a dataset claim. */
    dataPart = `Live read blocked: ${context.dataCode}`;
    dataTitle =
      "The live read for this environment was refused by the server, so the " +
      "screen shows that code instead of rows or numbers.";
  } else if (mode === DATA_MODE_LIVE) {
    dataPart = "Environment reads live CUBI data";
    dataTitle =
      "Selected project and appearance come from your workspace; the rows here " +
      "come from CUBI reads made with your own session and permissions.";
    if (context.dataDate) dataPart += ` · Data date ${context.dataDate}`;
  }
  parts.push(dataPart);
  line.textContent = parts.join(" · ");
  line.title = dataTitle;
  line.setAttribute("data-cubi-data-mode", mode);
}

async function readSession() {
  try {
    const response = await fetch(SESSION_ENDPOINT, {
      credentials: "same-origin",
      headers: { Accept: "application/json" },
      cache: "no-store",
    });
    /* The boundary already gated the document. A missing or expired session is
       reported, not guessed at: the bridge never fabricates an identity. */
    if (!response.ok) return null;
    const payload = await response.json();
    const session = payload && typeof payload === "object"
      ? (payload.session && typeof payload.session === "object" ? payload.session : payload)
      : null;
    return session && session.user_id ? session : null;
  } catch {
    return null;
  }
}

/* The selected project is checked against the register the platform already
   serves at /api/projects, the same read the Personal Workbench uses. Three
   answers only: "verified", "absent", and "unknown" for anything the server did
   not say. A transport failure or a 401 is never reported as "not yours". */
async function readProjectMatch(projectId) {
  if (!projectId) return "none";
  try {
    const response = await fetch(PROJECTS_ENDPOINT, {
      credentials: "same-origin",
      headers: { Accept: "application/json" },
      cache: "no-store",
    });
    if (!response.ok) return "unknown";
    const payload = await response.json();
    const rows = payload && Array.isArray(payload.projects) ? payload.projects : null;
    if (!rows) return "unknown";
    const listed = rows.some((row) => {
      const id = row && (row.project_id ?? row.id);
      return typeof id === "string" ? id.trim() === projectId : false;
    });
    return listed ? "verified" : "absent";
  } catch {
    return "unknown";
  }
}

/* Slice 2 and 3 of the connection unit (real read models) consume this object.
   It is the single place the identity document learns about the product, so a
   data binding cannot accidentally read a different context. ``environment`` is
   read from the address rather than stored: the document's own router can move
   the route with a history call that raises no hashchange, and a stale name
   would be a wrong claim about where the visitor is. */
const context = {
  version: 1,
  get environment() {
    return (window.location.hash.replace(/^#\/?/, "").split("/")[0]) || "";
  },
  projectId: selectedProjectId(),
  projectState: "unknown",
  engineeringHref: liveEngineeringHref(),
  /** Real Engineering exit for one specific register row. */
  projectHref: (projectId) => liveEngineeringHref(projectId),
  workbenchHref: LIVE_WORKBENCH_PATH,
  dataMode: DATA_MODE_SAMPLE,
  /** What the environment on screen is reading; the resolver overwrites this. */
  environmentDataMode: DATA_MODE_SAMPLE,
  dataDate: null,
  dataCode: null,
  dataRetryable: false,
  session: null,
};

function install() {
  /* Turn a path-shaped deep link into the route the document's router reads. */
  resolveEnvironmentRoute();
  document.addEventListener("click", interceptEngineeringLinks, true);
  document.addEventListener("change", interceptEngineeringChoice, true);
  markEngineeringEntry();
  addReturnEntry();
  addContextLine(null, context.projectState);
  /* Route changes keep the exit target current and refresh the context line. */
  window.addEventListener("hashchange", () => {
    markEngineeringEntry();
    context.projectId = selectedProjectId();
    context.engineeringHref = liveEngineeringHref();
    addContextLine(context.session, context.projectState);
  });
  /* The resolver announces every dataset change, so the printed statement can
     never lag behind what the screen started showing. */
  window.addEventListener("cubi-identity:data", () => {
    addContextLine(context.session, context.projectState);
  });
}

seedPreferences();
install();
window.__CUBI_IDENTITY__ = context;

readSession().then(async (session) => {
  context.session = session;
  context.projectState = await readProjectMatch(context.projectId);
  addContextLine(session, context.projectState);
});
