#!/usr/bin/env node
/**
 * WS-010 (line 5) - the six CUBI skins, walked on the served page instead of modelled from the stylesheet.
 *
 * The stylesheet half of this row already exists and is strong: apps/web/src/workspace-contrast.ts parses
 * apps/web/styles.css and apps/web/src/workspace-contrast.test.ts (21 tests) proves the AA pairs, the signal
 * collisions, the bar tones, the filter ladder and one 2026-12-07 live capture replayed against the model. What the
 * matrix says is missing, twice, is the *current* live half (matrix line 40: "no current-head browser session was
 * affordable on this host ... the live six-skin re-capture is owed", and line 187 says the same in the change log).
 * A model of the CSS and a fixture from 2026-12-07 cannot answer what this row actually claims: what Chromium paints
 * today, on this head, after the app itself flips the token set.
 *
 * So every assertion here is read out of the rendered page: getComputedStyle colours composited over the ancestor
 * chain that actually paints them, the three data attributes the app sets on documentElement, the storage key, the
 * View menu's own aria state, and the picker's option text. Nothing is imported from workspace-contrast.ts - the
 * module under test is not loaded by the bundle ("Nothing in the runtime imports it", workspace-contrast.ts:1-14), so
 * the harness re-implements the WCAG arithmetic itself, and that arithmetic is falsified by controls in
 * docs/workspace/evidence/line5-ws010-theme-contrast-2026-12-21/controls.txt rather than trusted.
 *
 * Usage:
 *   CUBI_TESTED_CODE_SHA=<code commit> node e2e/workspace-theme-contrast-v26.mjs
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4173 node e2e/workspace-theme-contrast-v26.mjs   # documented attach override
 */
import { copyFileSync, mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead, pinWorkspaceLanguage } from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
const projectId = process.env.CUBI_PREVIEW_PROJECT || "preview-rps-01";
const persona = process.env.CUBI_PREVIEW_PERSONA || "planner";
const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "2026-12-21";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();

const outDir = join(artifactsDir, "workspace-theme-contrast-v26");
const evidenceDir = join(
  artifactsDir,
  "..",
  "..",
  "..",
  "..",
  "docs",
  "workspace",
  "evidence",
  `workspace-theme-contrast-v26-${evidenceDate}`,
);
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

/** workspace-theme.ts:9 - the registry the picker, the menu and the stylesheet must all agree with. */
const SKINS = ["classic", "modern", "graphite", "arctic", "copper", "midnight"];
/** workspace-theme.ts:43-44 - the attribute is dark on exactly these two, and workspace-contrast.ts infers the same list. */
const DARK_SKINS = ["graphite", "midnight"];
const SURFACE_KEY = "cubi:workspace-theme";
const AA_TEXT = 4.5;
const AA_LARGE_OR_UI = 3;
const LARGE_PX = 18.66;
const LARGE_WEIGHT = 700;

/** Containers the text sweep walks. Each is a surface the operator reads, not a fixture invented for the test. */
const SWEEP_CONTAINERS = [
  ".cp-titlebar",
  ".cp-menubar",
  ".cp-toolbar",
  ".cp-window-tabs",
  "#cp-activity-grid thead",
  "#cp-activity-grid tbody",
  "#cp-details",
  ".cp-statusbar",
  ".cp-app-status",
];

const scenarios = [];
const screenshots = [];
const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
/** One entry per skin per measured pass, so the artifact carries the arithmetic and not just the verdict. */
const paintLog = [];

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
    record(id, name, "pass", (await body()) ?? {});
  } catch (error) {
    record(id, name, "fail", { error: String(error && error.stack ? error.stack : error) });
    throw error;
  }
}

async function capture(page, name) {
  const file = `workspace-theme-contrast-v26/${name}.png`;
  await page.screenshot(file);
  copyFileSync(join(artifactsDir, file), join(evidenceDir, `${name}.png`));
  screenshots.push(`${name}.png`);
  return file;
}

/* ------------------------------------------------------------------ WCAG arithmetic -------------------------
 * Mirrors the published 2.1 definition, on colours the browser has already resolved, so no var(),
 * no color-mix() and no gradient survives into these inputs - which is exactly the part a stylesheet model cannot
 * promise. workspace-contrast.test.ts:40 pins the same arithmetic against authored strings; the two agree on the
 * formula and differ on what they feed it.
 *
 * One case is narrower than the sentence above: a *custom property* is not a used value. `getPropertyValue`
 * returns the token's own text, so the nine signal colours and the table presentation colours reach these
 * helpers exactly as the sheet authors them - `--cp-ui-critical: #c0392b` at apps/web/styles.css:3858. That is
 * why hex belongs to this parser; see the note on parseCssColor.
 * ------------------------------------------------------------------------- */

/**
 * Accepts the substituted form (`rgb()`/`rgba()`, which is what every computed *property* value is) and the
 * authored form (`#rgb`, `#rgba`, `#rrggbb`, `#rrggbbaa`, which is what every computed *token* value is).
 * Run 50822151805 died on the difference - `classic: --cp-ui-critical="#c0392b" is not a painted colour
 * (unparseable_ink:#c0392b)` - after seven scenarios had passed, because scenario 07 is the only one that
 * grades tokens rather than painted properties. Expansion follows CSS Colour Level 4. Nothing else is
 * accepted: `var(--x)`, a length, a name, an empty string and a wrong-length hash stay errors, so a token
 * that is genuinely not a colour still fails the walk instead of being guessed at.
 */
function parseCssColor(raw) {
  const text = String(raw ?? "").trim();
  const hash = /^#([0-9a-f]+)$/i.exec(text);
  if (hash) {
    const digits = hash[1];
    if (![3, 4, 6, 8].includes(digits.length)) return null;
    const wide = digits.length >= 6;
    const channel = (index) => parseInt(wide ? digits.slice(index * 2, index * 2 + 2) : digits[index].repeat(2), 16);
    const alphaText = digits.length === 8 ? digits.slice(6, 8) : digits.length === 4 ? digits[3].repeat(2) : "";
    const alpha = alphaText ? parseInt(alphaText, 16) / 255 : 1;
    return { red: channel(0), green: channel(1), blue: channel(2), alpha };
  }
  const match = /^\s*rgba?\(([^)]+)\)\s*$/i.exec(text);
  if (!match) return null;
  const parts = match[1].split(/[,/\s]+/).map((bit) => bit.trim()).filter(Boolean);
  if (parts.length < 3) return null;
  const channel = (value) => (value.endsWith("%") ? (parseFloat(value) / 100) * 255 : parseFloat(value));
  const red = channel(parts[0]);
  const green = channel(parts[1]);
  const blue = channel(parts[2]);
  let alpha = 1;
  if (parts.length > 3) alpha = parts[3].endsWith("%") ? parseFloat(parts[3]) / 100 : parseFloat(parts[3]);
  if (![red, green, blue, alpha].every((v) => Number.isFinite(v))) return null;
  return { red, green, blue, alpha: Math.min(1, Math.max(0, alpha)) };
}

function compositeOver(upper, lower) {
  if (upper.alpha >= 1) return upper;
  const blend = upper.alpha;
  return {
    red: upper.red * blend + lower.red * (1 - blend),
    green: upper.green * blend + lower.green * (1 - blend),
    blue: upper.blue * blend + lower.blue * (1 - blend),
    alpha: 1,
  };
}

function relativeLuminance(color) {
  const channel = (value) => {
    const srgb = value / 255;
    return srgb <= 0.03928 ? srgb / 12.92 : ((srgb + 0.055) / 1.055) ** 2.4;
  };
  return 0.2126 * channel(color.red) + 0.7152 * channel(color.green) + 0.0722 * channel(color.blue);
}

function contrastRatio(a, b) {
  const first = relativeLuminance(a);
  const second = relativeLuminance(b);
  const lighter = Math.max(first, second);
  const darker = Math.min(first, second);
  return (lighter + 0.05) / (darker + 0.05);
}

/** The colour as it would be typed in the sheet, so a red run names the pixel rather than a number. */
function hex(color) {
  if (!color) return "-";
  const part = (value) => Math.round(Math.min(255, Math.max(0, value))).toString(16).padStart(2, "0");
  return `#${part(color.red)}${part(color.green)}${part(color.blue)}${color.alpha < 1 ? `@${Math.round(color.alpha * 100)}%` : ""}`;
}

/** Every `rgb()/rgba()` colour inside a computed background-image, i.e. the stops a gradient can paint. */
function gradientStops(image) {
  if (!image) return [];
  const out = [];
  for (const raw of String(image).match(/rgba?\([^)]*\)/g) ?? []) {
    const color = parseCssColor(raw);
    if (color && color.alpha > 0) out.push(color);
  }
  return out;
}

/**
 * The set of surfaces an ink can land on, composited from the nearest-first chain. A layer that paints both a colour
 * and an image contributes both, because the colour is behind the image and either could be what a pixel shows.
 */
function surfacesFromChain(entries) {
  let candidates = [{ red: 255, green: 255, blue: 255, alpha: 1 }];
  for (const entry of [...(entries ?? [])].reverse()) {
    const layer = parseCssColor(entry.bg);
    const stops = gradientStops(entry.image);
    const next = [];
    for (const base of candidates) {
      for (const stop of stops) next.push(compositeOver(stop, base));
      if (layer && layer.alpha > 0) next.push(compositeOver(layer, base));
    }
    if (next.length) {
      const seen = new Set();
      candidates = next.filter((color) => {
        const key = `${Math.round(color.red)},${Math.round(color.green)},${Math.round(color.blue)}`;
        if (seen.has(key)) return false;
        seen.add(key);
        return true;
      }).slice(0, 12);
    }
  }
  return candidates;
}

/** Worst-case contrast of one painted ink over the surfaces the chain can put behind it. */
function flatten(inkRaw, backdropEntries) {
  const ink = parseCssColor(inkRaw);
  if (!ink) return { error: `unparseable_ink:${inkRaw}` };
  const candidates = surfacesFromChain(backdropEntries);
  if (!candidates.length) return { error: "no_opaque_backdrop" };
  let worst = null;
  for (const surface of candidates) {
    const flat = compositeOver(ink, surface);
    const ratio = contrastRatio(flat, surface);
    if (!worst || ratio < worst.ratio) worst = { ink: flat, surface, ratio };
  }
  return { ink: worst.ink, paper: worst.surface, ratio: worst.ratio, surfaces: candidates.length };
}

/* ---------------------------------------------------------------- page-side collectors ------------------------ */

/** The three attributes applyWorkspaceTheme owns, plus the storage key, read as the served DOM holds them. */
async function skinState(page) {
  return page.evaluate(`(() => {
    const root = document.documentElement;
    const select = document.querySelector("select.cp-workspace-theme");
    const rows = [...document.querySelectorAll("[data-desktop-item^='view.theme-']")];
    let stored = null;
    try { stored = localStorage.getItem(${JSON.stringify(SURFACE_KEY)}); } catch { stored = null; }
    return {
      theme: root.getAttribute("data-cubi-theme"),
      surface: root.getAttribute("data-cubi-theme-surface"),
      scheme: root.getAttribute("data-cubi-color-scheme"),
      stored,
      selectValue: select ? select.value : null,
      selectPresent: Boolean(select),
      selectMarker: select ? select.getAttribute("data-workspace-theme") : null,
      selectLabel: select ? select.getAttribute("aria-label") : null,
      options: select ? [...select.options].map((option) => ({ value: option.value, text: (option.textContent ?? "").trim(), selected: option.selected })) : [],
      menuRows: rows.map((row) => ({
        id: row.dataset.desktopItem,
        checked: row.getAttribute("aria-checked"),
        classChecked: row.classList.contains("is-checked"),
        glyph: (row.querySelector(".cp-menubar-item-check")?.textContent ?? "").trim(),
        text: (row.textContent ?? "").replace(/\\s+/g, " ").trim(),
      })),
    };
  })()`);
}

/**
 * The ancestor chain as the browser paints it, nearest first. backgroundColor alone is not enough: several skins
 * paint chrome surfaces with `--skin-titlebar: linear-gradient(...)`, so the computed colour is transparent while
 * the gradient is what the text actually sits on. workspace-contrast.ts:445 (`backdrops`) makes the same rule
 * against authored strings - a gradient surface must be cleared against every stop - and this is that rule applied
 * to computed values instead of to the stylesheet.
 */
const BACKDROP_CHAIN = `
  const chain = (el) => {
    const out = [];
    for (const node of ancestors(el)) {
      const cs = getComputedStyle(node);
      const bg = cs.backgroundColor;
      const image = cs.backgroundImage && cs.backgroundImage !== "none" ? cs.backgroundImage : "";
      if ((bg && !/,\\s*0\\)$/.test(bg)) || image) out.push({ bg, image });
      if (node === document.documentElement) break;
    }
    return out;
  };
  const ancestors = (el) => {
    const list = [];
    for (let node = el; node && node.nodeType === 1; node = node.parentElement) {
      list.push(node);
      if (node === document.documentElement) break;
    }
    if (list[list.length - 1] !== document.documentElement) list.push(document.documentElement);
    return list;
  };
`;

/**
 * Every visible element that carries its own text, sampled per container. This is deliberately not a fixed list of
 * class names: a skin that repaints a control nothing here enumerates is still measured, which is the difference
 * between a witness and a fixture.
 */
async function sweepText(page, limit = 8) {
  return page.evaluate(`(() => {${BACKDROP_CHAIN}
    const containers = ${JSON.stringify(SWEEP_CONTAINERS)};
    const out = [];
    for (const container of containers) {
      const root = document.querySelector(container);
      if (!root) { out.push({ container, missing: true }); continue; }
      const seen = new Set();
      for (const el of root.querySelectorAll("*")) {
        if (seen.size >= ${limit}) break;
        if (el.disabled === true || el.getAttribute("aria-disabled") === "true") continue;
        const text = [...el.childNodes].filter((node) => node.nodeType === 3).map((node) => node.textContent.trim()).join("").trim();
        if (text.length < 2) continue;
        const cs = getComputedStyle(el);
        if (cs.display === "none" || cs.visibility === "hidden" || Number(cs.opacity) < 1) continue;
        const box = el.getBoundingClientRect();
        if (box.width < 6 || box.height < 6) continue;
        const key = text.slice(0, 28);
        if (seen.has(key)) continue;
        seen.add(key);
        out.push({
          container,
          sample: text.slice(0, 34),
          // Which element carried the text, not just which panel it was inside: a sweep that reports
          // "Not available in #cp-details" cannot be repaired without opening devtools on a served preview.
          sel: el.tagName.toLowerCase() + (el.id ? "#" + el.id : "")
            + (typeof el.className === "string" && el.className.trim()
              ? "." + el.className.trim().split(" ").filter(Boolean).slice(0, 2).join(".") : ""),
          color: cs.color,
          backdrop: chain(el),
          fontSize: parseFloat(cs.fontSize),
          fontWeight: Number(cs.fontWeight) || 400,
        });
      }
    }
    return out;
  })()`);
}

/**
 * Named UI objects: non-text things an operator has to see, measured against their own painted
 * surface. `stripPresentation` takes the Table Style variables off the root for the duration of the
 * read, because the stylesheet keeps a second branch for users who never opened that dialog and the
 * served environment only ever exercises the first one.
 */
async function uiObjects(page, options = {}) {
  const strip = JSON.stringify(Boolean(options.stripPresentation));
  return page.evaluate(`(() => {${BACKDROP_CHAIN}
    const read = (name, el) => {
      if (!el) return { name, missing: true };
      const cs = getComputedStyle(el);
      return {
        name,
        foreground: cs.outlineColor !== "currentColor" ? cs.outlineColor : cs.color,
        outline: cs.outlineColor,
        outlineWidth: cs.outlineWidth,
        color: cs.color,
        background: cs.backgroundColor,
        backdrop: chain(el),
      };
    };
    const root = document.documentElement;
    const PRESENTATION = ["--cp-p6-bg-color", "--cp-p6-text-color"];
    const saved = ${strip} ? PRESENTATION.map((name) => [name, root.style.getPropertyValue(name)]) : [];
    if (${strip}) for (const [name] of saved) root.style.removeProperty(name);
    const selected = document.querySelector("#cp-activity-grid tbody tr.is-selected")
      ?? document.querySelector("#cp-activity-grid tbody tr[data-activity-id]");
    const icon = document.querySelector(".cp-toolbar [data-toolbar-group] .cp-icon, .cp-toolbar [data-toolbar-group] svg, .cp-toolbar button");
    const title = document.querySelector(".cp-titlebar .cp-window-title, .cp-titlebar [data-window-title], .cp-titlebar");
    const tab = document.querySelector(".cp-window-tabs [data-desktop-window].is-active, .cp-window-tabs button.is-active, .cp-window-tabs button");
    const out = [
      read("selected-row-boundary", selected),
      read("toolbar-icon", icon),
      read("titlebar-caption", title),
      read("active-window-tab", tab),
    ];
    if (${strip}) for (const [name, value] of saved) {
      if (value) root.style.setProperty(name, value); else root.style.removeProperty(name);
    }
    return out;
  })()`);
}

/**
 * The status tokens the skin leaves on documentElement, read two ways.
 *
 * `tokens` is `getPropertyValue` on each custom property, which answers with the token's *authored* text - a
 * substituted chain of tokens, but not a used value: `--cp-ui-primary-strong` is re-declared by both dark skins
 * (`apps/web/styles.css:9067`, `:9117`) and the text that carries it is graded below. A token list that stopped at
 * the graphic half (`--cp-ui-primary`: a 15px toolbar glyph at `:3938`, a dialog button fill at `:4050`, a nav
 * glyph at `:4588`) would leave the readable half ungraded.
 *
 * `painted` is the same token pushed through a real CSS declaration (`probe.style.color = "var(--token)"`) and
 * read back off a computed *property*, which is where the browser does substitute. That is the colour a user
 * sees, so it is the colour the scenario grades; the authored text is kept for the report, and the two are
 * required to agree, which is what stops a token that aliases to another, or resolves to nothing, from being
 * graded as the colour its name promises.
 */
const SIGNAL_TOKENS = [
  "--cp-ui-critical",
  "--cp-ui-summary",
  "--cp-ui-bar",
  "--cp-ui-milestone",
  "--cp-ui-status",
  "--cp-ui-primary",
  "--cp-ui-primary-strong",
  "--cp-success",
  "--cp-warning",
  "--cp-error",
];

async function signalTokens(page) {
  return page.evaluate(`(() => {${BACKDROP_CHAIN}
    const cs = getComputedStyle(document.documentElement);
    const tokens = {};
    for (const name of ${JSON.stringify(SIGNAL_TOKENS)}) tokens[name] = (cs.getPropertyValue(name) || "").trim();
    // The used value, read where the sheet uses it. A probe span inside the shell inherits the ink the shell
    // carries, and a declaration that cannot resolve falls back to that ink, so the baseline is a call on a token
    // nobody declares rather than a guess: painted === unresolved means the name carries no colour here.
    const shell = document.querySelector(".cp-app-shell") ?? document.body;
    const probe = document.createElement("span");
    shell.appendChild(probe);
    const style = probe.style;
    const read = () => getComputedStyle(probe).color;
    style.color = "var(--ws010-token-that-does-not-exist)";
    const unresolved = read();
    const painted = {};
    for (const name of ${JSON.stringify(SIGNAL_TOKENS)}) {
      style.color = "var(" + name + ")";
      const value = read();
      painted[name] = { value, resolves: value !== unresolved };
    }
    probe.remove();
    return {
      tokens,
      painted,
      unresolved,
      skinSurface: (cs.getPropertyValue("--skin-surface") || "").trim(),
      skinBg: (cs.getPropertyValue("--skin-bg") || "").trim(),
      shellChain: chain(document.querySelector(".cp-app-shell") ?? document.body),
      scheme: document.documentElement.getAttribute("data-cubi-color-scheme"),
    };
  })()`);
}

/* --------------------------------------------------------------------- driving the app ---------------------- */

async function loginToPicker(page) {
  await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
  const hasPersonas = await page.evaluate('Boolean(document.querySelector(".persona"))');
  if (!hasPersonas) {
    const logoutStatus = await page.evaluate(
      `fetch("/preview/logout", { method: "POST", redirect: "manual" }).then((response) => response.status)`,
      { awaitPromise: true },
    );
    assert([0, 200, 302, 303].includes(logoutStatus), `unexpected logout status ${logoutStatus}`);
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, ".persona", "persona cards after sign out");
  }
  await page.click(`button[name="role"][value="${persona}"]`);
  await page.waitForSelector("[data-project-id]", "project picker");
  await sleep(900);
}

async function enterWorkspace(page) {
  await page.click(`[data-project-id="${projectId}"]`);
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows");
  await sleep(1500);
}

async function openViewMenu(page) {
  const opened = await page.evaluate(`(() => {
    const trigger = document.querySelector('[data-desktop-menu="view"]');
    if (!trigger) return false;
    if (trigger.getAttribute("aria-expanded") !== "true") trigger.click();
    return true;
  })()`);
  assert(opened, "the View menu trigger is missing from the served shell");
  await page.waitFor(`document.querySelector('[data-desktop-popup="view"]')?.hidden === false`, "view popup");
  await sleep(200);
}

async function closeMenus(page) {
  await page.evaluate(`document.body.dispatchEvent(new MouseEvent("click", { bubbles: true }))`);
  await sleep(150);
}

/** Clicks the View-menu row for a skin and waits for the token triple the app is supposed to leave behind. */
async function chooseSkinViaMenu(page, skin) {
  await openViewMenu(page);
  const clicked = await page.evaluate(`(() => {
    const row = document.querySelector('[data-desktop-item="view.theme-${skin}"]');
    if (!row) return false;
    row.click();
    return true;
  })()`);
  assert(clicked, `the View menu has no view.theme-${skin} row`);
  await sleep(250);
  await page.waitFor(`document.documentElement.getAttribute("data-cubi-theme") === "${skin}"`, `data-cubi-theme=${skin}`);
}

/** The picker is the other half of the same state; driving it proves the two controls agree on one variable. */
async function chooseSkinViaPicker(page, skin) {
  await page.setSelect(`select.cp-workspace-theme`, skin);
  await sleep(300);
  await page.waitFor(`document.documentElement.getAttribute("data-cubi-theme") === "${skin}"`, `picker set ${skin}`);
}

/** The expected triple, derived from the registry rather than typed six times. */
function expectedTriple(skin) {
  return {
    theme: skin,
    surface: skin === "classic" ? null : "layered",
    scheme: DARK_SKINS.includes(skin) ? "dark" : "light",
  };
}

function sameTriple(state, skin) {
  const want = expectedTriple(skin);
  return state.theme === want.theme && state.surface === want.surface && state.scheme === want.scheme;
}

/** One graded pair, written the way an operator would look it up: where it is, what ink, what paper. */
function describePair(row) {
  const who = row.name ?? row.sample ?? row.container ?? "-";
  const where = `${row.container ? `${row.container} ` : ""}${row.sel ? `on <${row.sel}> ` : ""}`;
  const colours = row.ratio === undefined
    ? `css=${row.color ?? row.foreground ?? "-"} error=${row.error ?? "-"}`
    : `css=${row.color ?? row.foreground ?? "-"} painted=${row.ink}@${row.paper}=${row.ratio}${row.surfaces ? `/${row.surfaces}surfaces` : ""}`;
  return `${who} ${where}${colours} min ${row.min}`;
}

/**
 * Names every offender on the console before the assertion throws. A red CI run that says only "1 of 45 below the
 * floor -> CUBI<1.26" makes the next fix a guess about which element and which two colours were compared, and this
 * witness runs where no debugger can follow it; the lines below are what turns one red into one diagnosis.
 */
function offenderLines(label, rows, limit = 8) {
  const bad = rows.filter((row) => !row.ok);
  for (const row of bad.slice(0, limit)) log(`OFFENDER ${label}: ${describePair(row)}`);
  if (bad.length > limit) log(`OFFENDER ${label}: +${bad.length - limit} more`);
  return bad.map((row) => describePair(row));
}

/** Fails with the offenders named, so a red run points at a control instead of at a count. */
function reportFailures(label, rows) {
  const bad = rows.filter((row) => !row.ok);
  if (bad.length) {
    const detail = bad.slice(0, 6).map(describePair).join(" ; ");
    return `${label}: ${bad.length} of ${rows.length} below the floor -> ${detail}`;
  }
  return "";
}

/** Grades one swept sample by the WCAG size rule and returns a row for the artifact. */
function gradeText(sample) {
  const flat = flatten(sample.color, sample.backdrop);
  const min = sample.fontSize >= LARGE_PX || sample.fontWeight >= LARGE_WEIGHT ? AA_LARGE_OR_UI : AA_TEXT;
  if (flat.error) return { ...sample, name: sample.sample, ok: false, min, error: flat.error, ink: sample.color };
  return {
    ...sample,
    name: sample.sample,
    ratio: Number(flat.ratio.toFixed(2)),
    min,
    ok: flat.ratio >= min,
    ink: hex(flat.ink),
    paper: hex(flat.paper),
    surfaces: flat.surfaces,
  };
}

function gradeUi(object, floor = AA_LARGE_OR_UI) {
  if (object.missing) return { ...object, name: object.name, ok: false, min: floor, error: "element_missing" };
  const edge = flatten(object.outline && object.outline !== "rgba(0, 0, 0, 0)" ? object.outline : object.color, object.backdrop);
  if (edge.error) return { ...object, name: object.name, ok: false, min: floor, error: edge.error, ink: object.color };
  return {
    ...object,
    name: object.name,
    ratio: Number(edge.ratio.toFixed(2)),
    min: floor,
    ok: edge.ratio >= floor,
    ink: hex(edge.ink),
    paper: hex(edge.paper),
    surfaces: edge.surfaces,
  };
}

/* ------------------------------------------------------------------------------ walk ------------------------- */

async function main() {
  const witness = await ensurePreview(baseUrl, log);
  baseUrl = witness.baseUrl;
  const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);
  if (!(health.status === "ok" || health.status === 200)) throw new Error(`preview health ${health.status}`);

  const chrome = await launchChrome();
  const page = new Page(chrome.cdp);
  await page.initialize();
  await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
  page.cdp.on("Runtime.exceptionThrown", (params) => {
    exceptions.push(params.exceptionDetails?.exception?.description ?? params.exceptionDetails?.text ?? "unknown exception");
  });
  page.cdp.on("Runtime.consoleAPICalled", (params) => {
    if (params.type !== "error") return;
    consoleErrors.push((params.args ?? []).map((arg) => arg.value ?? arg.description ?? arg.type).join(" "));
  });
  page.cdp.on("Network.responseReceived", (params) => {
    const url = params.response?.url ?? "";
    if (url.includes("/api/") && params.response.status >= 500) {
      apiFailures.push({ status: params.response.status, url });
    }
  });

  const report = {
    contract: "cubi-workspace-theme-contrast-v26.v1",
    baseUrl,
    gitHead: gitHead(),
    testedCodeSha,
    capturedAt: new Date().toISOString(),
    skins: SKINS,
    scenarios,
    screenshots,
    exceptions,
    consoleErrors,
    apiFailures,
    paintLog,
  };

  try {
    await loginToPicker(page);
    await enterWorkspace(page);

    // 00 - the served page boots on the default skin and offers exactly the six the registry names.
    await scenario("00", "the served page boots on Classic and the picker offers exactly the six registry skins", async () => {
      await page.evaluate(`(() => { try { localStorage.removeItem(${JSON.stringify(SURFACE_KEY)}); } catch {} return true; })()`);
      await page.navigate(`${baseUrl}/app?view=live`, "#cp-activity-grid tbody tr[data-activity-id]", "workspace with no stored skin");
      await sleep(1600);
      const state = await skinState(page);
      assert(sameTriple(state, "classic"), `default token triple is theme=${state.theme} surface=${state.surface} scheme=${state.scheme}`);
      assert(state.selectPresent, "select.cp-workspace-theme is not in the served DOM");
      assert(state.selectMarker === "true", `the picker carries data-workspace-theme=${state.selectMarker}`);
      const values = state.options.map((option) => option.value);
      assert(JSON.stringify(values) === JSON.stringify(SKINS), `picker option order is ${values.join(",")}`);
      const selected = state.options.filter((option) => option.selected).map((option) => option.value);
      assert(selected.length === 1 && selected[0] === "classic", `picker selection is ${selected.join(",")}`);
      assert(state.stored === null || state.stored === "classic", `storage holds ${state.stored} with no operator choice made`);
      await capture(page, "00-classic-default");
      return { options: values.length, theme: state.theme, surface: state.surface, scheme: state.scheme, stored: state.stored };
    });

    // 01 - the View menu is the Help-visible control; it marks the active skin by state, class and glyph, not colour.
    await scenario("01", "the View menu carries the six skins and marks the active one three ways", async () => {
      await openViewMenu(page);
      const state = await skinState(page);
      await closeMenus(page);
      const ids = state.menuRows.map((row) => row.id);
      const want = SKINS.map((skin) => `view.theme-${skin}`);
      assert(JSON.stringify(ids) === JSON.stringify(want), `menu rows are ${ids.join(",")}`);
      const marked = state.menuRows.filter((row) => row.checked === "true").map((row) => row.id);
      assert(marked.length === 1 && marked[0] === "view.theme-classic", `aria-checked rows are ${marked.join(",")}`);
      const glyphed = state.menuRows.filter((row) => row.glyph === "✓").map((row) => row.id);
      assert(glyphed.length === 1 && glyphed[0] === "view.theme-classic", `check glyphs are on ${glyphed.join(",")}`);
      const classed = state.menuRows.filter((row) => row.classChecked).map((row) => row.id);
      assert(classed.length === 1 && classed[0] === "view.theme-classic", `is-checked class is on ${classed.join(",")}`);
      const captions = state.menuRows.map((row) => row.text).filter(Boolean);
      assert(captions.every((text) => !/[{}]|^view\.theme-/.test(text)), `a menu caption leaked its key: ${captions.join("|")}`);
      await capture(page, "01-view-menu-skins");
      return { rows: ids.length, marked: marked[0], glyphed: glyphed[0], captions };
    });

    // 02 - every skin is reachable through the menu and leaves the documented triple, storage and menu state behind.
    await scenario("02", "each skin is reachable from the View menu and leaves the documented token triple", async () => {
      const walked = [];
      for (const skin of SKINS) {
        await chooseSkinViaMenu(page, skin);
        const state = await skinState(page);
        assert(sameTriple(state, skin), `${skin}: theme=${state.theme} surface=${state.surface} scheme=${state.scheme}`);
        assert(state.stored === skin, `${skin}: storage holds ${state.stored}`);
        const open = state.menuRows.filter((row) => row.checked === "true").map((row) => row.id);
        assert(open.length === 1 && open[0] === `view.theme-${skin}`, `${skin}: menu marks ${open.join(",") || "nothing"}`);
        walked.push({ skin, theme: state.theme, surface: state.surface, scheme: state.scheme, stored: state.stored, marked: open[0] });
        if (["modern", "graphite", "midnight"].includes(skin)) await capture(page, `02-skin-${skin}`);
      }
      assert(walked.length === SKINS.length, `walked ${walked.length} skins`);
      return { skins: walked.map((row) => row.skin), dark: walked.filter((row) => row.scheme === "dark").map((row) => row.skin), walked };
    });

    // 03 - a skin switch is a token change. A marker planted on the grid must survive it untouched.
    await scenario("03", "switching skins changes tokens only: planted DOM identity survives the walk", async () => {
      await chooseSkinViaMenu(page, "classic");
      await page.evaluate(`(() => {
        const grid = document.querySelector("#cp-activity-grid");
        grid.dataset.ws010Probe = "planted";
        const row = document.querySelector("#cp-activity-grid tbody tr[data-activity-id]");
        row?.click();
        return true;
      })()`);
      await sleep(700);
      const before = await page.evaluate(`(() => ({
        probe: document.querySelector("#cp-activity-grid")?.dataset.ws010Probe ?? null,
        rows: document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]").length,
        selected: document.querySelectorAll("#cp-activity-grid tbody tr.is-selected").length,
        firstRow: document.querySelector("#cp-activity-grid tbody tr[data-activity-id]")?.dataset.activityId ?? null,
        gridNode: document.querySelectorAll("#cp-activity-grid").length,
      }))()`);
      assert(before.probe === "planted" && before.rows > 0, `baseline grid ${JSON.stringify(before)}`);
      for (const skin of ["copper", "graphite", "arctic", "classic"]) await chooseSkinViaMenu(page, skin);
      const after = await page.evaluate(`(() => ({
        probe: document.querySelector("#cp-activity-grid")?.dataset.ws010Probe ?? null,
        rows: document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]").length,
        selected: document.querySelectorAll("#cp-activity-grid tbody tr.is-selected").length,
        firstRow: document.querySelector("#cp-activity-grid tbody tr[data-activity-id]")?.dataset.activityId ?? null,
        gridNode: document.querySelectorAll("#cp-activity-grid").length,
      }))()`);
      assert(after.probe === "planted", "the planted marker disappeared, so the grid was rebuilt by a skin switch");
      assert(after.rows === before.rows && after.firstRow === before.firstRow, `grid identity moved: ${JSON.stringify(before)} -> ${JSON.stringify(after)}`);
      assert(after.selected >= 1, `no row stayed selected across the skin walk: ${after.selected}`);
      return { rows: after.rows, selected: after.selected, firstRow: after.firstRow, survivedSkins: 4 };
    });

    // 04 - the sheet the browser loaded is the sheet under test, and it carries one block per skin.
    await scenario("04", "the served stylesheet carries a palette block for exactly the five layered skins", async () => {
      const served = await page.evaluate(`fetch("/styles.css", { cache: "no-store" }).then((response) => response.text().then((text) => ({ status: response.status, length: text.length, head: text.slice(0, 120), text })))`, { awaitPromise: true });
      assert(served.status === 200, `served /styles.css returned ${served.status}`);
      assert(served.length > 500000, `served /styles.css is only ${served.length} bytes`);
      const found = {};
      for (const skin of SKINS) {
        const marker = `html[data-cubi-theme="${skin}"]`;
        found[skin] = served.text.split(marker).length - 1;
      }
      const layered = SKINS.filter((skin) => skin !== "classic");
      assert(layered.every((skin) => found[skin] >= 1), `no palette block for ${layered.filter((skin) => !found[skin]).join(",")}`);
      assert(/data-cubi-theme-surface="layered"/.test(served.text), "the served sheet has no layered-surface rules");
      assert(/data-cubi-color-scheme="dark"/.test(served.text), "the served sheet has no dark-scheme rules");
      await page.evaluate(`(() => { const cs = getComputedStyle(document.documentElement); return cs.colorScheme; })()`);
      return { bytes: served.length, blocks: found, classicBlocks: found.classic };
    });

    // 05 - the live AA claim: text as Chromium paints it, on every skin, composited over the chain behind it.
    await scenario("05", "every skin keeps its served text at WCAG AA against the surface it paints on", async () => {
      const perSkin = [];
      for (const skin of SKINS) {
        await chooseSkinViaMenu(page, skin);
        const samples = await sweepText(page, 12);
        const rows = samples.filter((sample) => !sample.missing).map(gradeText);
        const unresolvable = rows.filter((row) => row.error);
        assert(unresolvable.length === 0, `unresolvable painted colours on ${skin}: ${unresolvable.slice(0, 3).map((row) => `${row.sample ?? row.container}=${row.error}`).join(", ")}`);
        // The floor is measured, not wished: run 50775368243 counted 37 distinct text pairs on classic with the
        // per-container cap at 8. It is a degenerate-sweep tripwire (a page that lost most of its visible text), and
        // the containers the sweep really reached are recorded in paintLog so a future tightening cites this artifact.
        assert(rows.length >= 30, `the sweep measured only ${rows.length} text pairs on ${skin}`);
        const worst = rows.reduce((best, row) => (row.ratio < best.ratio ? row : best), rows[0]);
        const offenders = offenderLines(`${skin} text`, rows);
        const problems = reportFailures(`${skin} text`, rows);
        // The three lowest pairs are recorded whether the skin passed or not, so the artifact says what the
        // witness nearly caught and not only what it caught.
        const lowest = [...rows].sort((a, b) => a.ratio - b.ratio).slice(0, 3).map(describePair);
        paintLog.push({
          skin,
          kind: "text",
          pairs: rows.length,
          min: Number(worst.ratio.toFixed(2)),
          worst: worst.sample,
          lowest,
          offenders,
          containers: [...new Set(rows.map((row) => row.container))],
        });
        assert(!problems, problems || "measured");
        perSkin.push({ skin, pairs: rows.length, min: Number(worst.ratio.toFixed(2)), worst: worst.sample, offenders: offenders.length });
      }
      await chooseSkinViaMenu(page, "classic");
      const floors = perSkin.map((row) => `${row.skin}=${row.min}`);
      assert(perSkin.every((row) => row.min >= AA_TEXT), `a skin dropped below 4.5: ${floors.join(" ")}`);
      await capture(page, "05-classic-after-text-sweep");
      return { perSkin, floors, threshold: AA_TEXT };
    });

    // 06 - the non-text objects an operator navigates by, at the 1.4.11 floor, per skin.
    await scenario("06", "boundaries, icons and the active tab clear 3:1 on every skin", async () => {
      const perSkin = [];
      for (const skin of SKINS) {
        await chooseSkinViaMenu(page, skin);
        const objects = (await uiObjects(page)).map((object) => gradeUi(object));
        // The ring keeps a second branch for an operator who never opened the Table Style dialog.
        // The served page always has a presentation, so that branch is measured here by taking the
        // presentation away for one read and putting it back, rather than left to arithmetic.
        const readPresentation = `(() => { const cs = getComputedStyle(document.documentElement);
          return ["--cp-p6-bg-color", "--cp-p6-text-color"].map((name) => cs.getPropertyValue(name).trim()); })()`;
        const declared = await page.evaluate(readPresentation);
        const ringless = (await uiObjects(page, { stripPresentation: true }))
          .filter((object) => object.name === "selected-row-boundary")
          .map((object) => ({ ...gradeUi(object), name: "selected-ring-unpresented" }));
        const restored = await page.evaluate(readPresentation);
        assert(JSON.stringify(declared) === JSON.stringify(restored),
          `the presentation strip left the root recoloured: ${JSON.stringify(declared)} -> ${JSON.stringify(restored)}`);
        const measured = [...objects, ...ringless].filter((row) => !row.error);
        assert(measured.length >= 4, `only ${measured.length} UI objects resolved on ${skin}: ${[...objects, ...ringless].map((row) => `${row.name}=${row.error ?? row.ratio}`).join(", ")}`);
        // The count above cannot tell a fifth reading that resolved from one that errored and was dropped, and a
        // second branch that is always dropped is the decoration this scenario was written to remove. So the
        // un-presented ring is required by name, with its error quoted if it is missing.
        const ringRow = ringless.find((row) => row.name === "selected-ring-unpresented");
        assert(ringRow && ringRow.error === undefined,
          `the un-presented ring did not resolve on ${skin}: ${ringRow ? ringRow.error : "the stripped read returned no boundary"}`);
        // Both readings are graded, not just logged: a branch that is measured and then left out of the
        // assert is decoration. `measured` already dropped anything that failed to resolve, and the count
        // above is what stops a silent collapse back to the four objects the walk had before.
        const offenders = offenderLines(`${skin} UI`, measured);
        const problems = reportFailures(`${skin} UI`, measured);
        paintLog.push({
          skin,
          kind: "ui",
          objects: measured.map((row) => `${row.name}=${row.ratio}`),
          min: Math.min(...measured.map((row) => row.ratio)),
          offenders,
        });
        assert(!problems, problems || "measured");
        perSkin.push({ skin, objects: measured.map((row) => `${row.name}=${row.ratio}`) });
      }
      await chooseSkinViaMenu(page, "classic");
      return { skins: perSkin.map((row) => row.skin), detail: perSkin, floor: AA_LARGE_OR_UI };
    });

    // 07 - the status vocabulary: visible on light and dark alike, tellable apart, and actually skin-aware.
    await scenario("07", "status signals stay visible and distinct on light and dark skins", async () => {
      // The floor each token answers to comes from what the sheet paints with it, not from its name. The census:
      // `--cp-ui-bar`, `--cp-ui-milestone`, `--cp-ui-summary` and `--cp-ui-critical` reach a bar fill; `--cp-ui-primary`
      // reaches a 15px icon glyph (`apps/web/styles.css:3938`), a dialog button fill (`:4050`) and a nav glyph (`:4588`)
      // and never a run of text - where the sheet wants the primary hue as text it takes `--cp-ui-primary-strong`
      // (`:3941`, `:4291`, `:4724`, re-declared by both dark skins at `:9067`/`:9117`), which is graded at the text
      // floor below. Those five are non-text objects, so WCAG 1.4.11 sets their floor at 3:1.
      // `--cp-success`, `--cp-warning`, `--cp-error` and `--cp-ui-status` are `color:` values on message and status
      // text - the feedback line at `:7126`, the shortfall/difference pair at `:2511`/`:2512`, the state ink at
      // `:3960` and `:5176` - at body sizes, so they answer to 4.5:1. The amber is also the 3px card stripe at
      // `:1402`, which is the stricter of its two duties and why it stays here rather than joining the UI list.
      const UI_ONLY = ["--cp-ui-bar", "--cp-ui-milestone", "--cp-ui-critical", "--cp-ui-summary", "--cp-ui-primary"];
      const TEXT_BEARING = ["--cp-success", "--cp-warning", "--cp-error", "--cp-ui-status", "--cp-ui-primary-strong"];
      const perSkin = [];
      const classicHex = {};
      for (const skin of SKINS) {
        await chooseSkinViaMenu(page, skin);
        const read = await signalTokens(page);
        assert(read.skinSurface && read.skinBg, `${skin}: the sheet declares no --skin-surface/--skin-bg to measure against`);
        // baseSurface (workspace-contrast.ts:313): --skin-surface over --skin-bg over the white canvas. Same derivation,
        // read off the browser instead of parsed out of the stylesheet, so a skin that repaints the shell cannot hide.
        const surface = [{ bg: read.skinSurface, image: "" }, { bg: read.skinBg, image: "" }, ...read.shellChain];
        const rows = [];
        for (const [name, raw] of Object.entries(read.tokens)) {
          assert(raw.length > 0, `${skin}: ${name} is not declared on documentElement`);
          const paint = read.painted[name];
          // Grade the colour the browser actually paints. The authored text is measured too, and the two must agree:
          // that is what stops a token which aliases, or resolves to nothing at this surface, from being graded as
          // the colour its name promises.
          assert(paint.resolves, `${skin}: ${name}="${raw}" paints nothing - var(${name}) on the shell leaves ${paint.value}, the same ink a token that does not exist leaves`);
          const authored = flatten(raw, surface);
          assert(!authored.error, `${skin}: ${name}="${raw}" is not a painted colour (${authored.error})`);
          const flat = flatten(paint.value, surface);
          assert(!flat.error, `${skin}: ${name} resolves to ${paint.value}, which this harness cannot parse (${flat.error})`);
          assert(Math.abs(flat.ratio - authored.ratio) < 0.02, `${skin}: ${name} reads ${authored.ratio.toFixed(2)}:1 from its authored text "${raw}" but ${flat.ratio.toFixed(2)}:1 as painted ${paint.value} - the token and its substitution disagree`);
          const min = UI_ONLY.includes(name) ? AA_LARGE_OR_UI : AA_TEXT;
          rows.push({
            name,
            raw,
            // Same shape the DOM rows take (gradeText / gradeEdge), so describePair names the pixel: the authored
            // token text as `color`, the composited ink and its worst paper as `ink`/`paper`.
            color: `${raw}→${paint.value}`,
            ratio: Number(flat.ratio.toFixed(2)),
            min,
            ok: flat.ratio >= min,
            ink: hex(flat.ink),
            paper: hex(flat.paper),
            surfaces: flat.surfaces,
            hex: `${Math.round(flat.ink.red)},${Math.round(flat.ink.green)},${Math.round(flat.ink.blue)}`,
          });
        }
        const problems = reportFailures(`${skin} signals`, rows);
        const hexes = rows.map((row) => row.hex);
        const shared = hexes.filter((hex, index) => hexes.indexOf(hex) !== index);
        assert(!problems, problems || "measured");
        assert(shared.length === 0, `${skin}: two signals share a colour: ${shared.join(",")}`);
        if (skin === "classic") for (const row of rows) classicHex[row.name] = row.hex;
        const moved = rows.filter((row) => classicHex[row.name] && classicHex[row.name] !== row.hex).map((row) => row.name);
        const darkSkinAdapts = DARK_SKINS.includes(skin);
        assert(!darkSkinAdapts || moved.length >= 3, `${skin} is dark but re-declares only ${moved.length} signals: ${moved.join(",")}`);
        perSkin.push({ skin, signals: rows.map((row) => `${row.name}=${row.ratio}`), adapted: moved.length });
      }
      await chooseSkinViaMenu(page, "classic");
      assert(perSkin.every((row) => DARK_SKINS.includes(row.skin) === (row.skin === "graphite" || row.skin === "midnight")), "the dark-skin list drifted");
      return { perSkin: perSkin.map((row) => row.skin), detail: perSkin, textFloor: AA_TEXT, uiFloor: AA_LARGE_OR_UI };
    });

    // 08 - the signal is not colour alone: what a bar carries in text and shape, measured on the served DOM.
    await scenario("08", "bar state survives without colour: kind, shape and title text carry it", async () => {
      await page.evaluate(`(() => {
        const gantt = document.querySelector("#cp-gantt");
        gantt?.scrollIntoView({ block: "center" });
        return true;
      })()`);
      await sleep(400);
      const bars = await page.evaluate(`(() => {
        const nodes = [...document.querySelectorAll("[data-gantt-bar-kind]")];
        return {
          total: nodes.length,
          kinds: [...new Set(nodes.map((node) => node.dataset.ganttBarKind))].sort(),
          shapes: [...new Set(nodes.map((node) => (node.className.match(/is-body-[a-z]+/) || [""])[0]))].sort(),
          patterns: [...new Set(nodes.map((node) => (node.className.match(/is-pattern-[a-z0-9]+/) || [""])[0]))].sort(),
          critical: nodes.filter((node) => node.classList.contains("is-critical")).map((node) => node.getAttribute("title") ?? ""),
          titled: nodes.filter((node) => (node.getAttribute("title") ?? "").length > 0).length,
          sampleTitle: nodes.map((node) => node.getAttribute("title") ?? "").filter(Boolean).slice(0, 3),
        };
      })()`);
      assert(bars.total > 0, "no Gantt bar carries data-gantt-bar-kind in the served DOM");
      assert(bars.kinds.length >= 2, `only one bar kind rendered (${bars.kinds.join(",")}), so kind cannot separate task from milestone`);
      assert(bars.patterns.length >= 1 && bars.patterns.some((shape) => shape.startsWith("is-pattern-")), `bars carry no non-colour pattern class: ${bars.patterns.join(",")}`);
      assert(bars.titled === bars.total, `${bars.total - bars.titled} of ${bars.total} bars have no text title`);
      assert(bars.critical.every((title) => /critical|بحران|کلیدی/i.test(title) || title.length === 0), `a critical bar's title does not name the state: ${bars.critical.slice(0, 3).join(" | ")}`);
      const rows = await page.evaluate(`(() => {
        const nodes = [...document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]")].slice(0, 40);
        return { total: nodes.length, labelled: nodes.filter((node) => (node.getAttribute("aria-label") ?? "").length > 0 || (node.textContent ?? "").trim().length > 0).length };
      })()`);
      assert(rows.labelled === rows.total, `activity rows without a text channel: ${rows.total - rows.labelled}`);
      await capture(page, "08-gantt-bars");
      return { bars: bars.total, kinds: bars.kinds, patterns: bars.patterns, criticalBars: bars.critical.length, sampleTitle: bars.sampleTitle, gridRows: rows.total };
    });

    // 09 - the seam the change log removed: a menu click does not resync the picker until something re-renders.
    await scenario("09", "the picker and the menu share one state, and the menu-wins staleness is bounded", async () => {
      await chooseSkinViaMenu(page, "classic");
      await chooseSkinViaPicker(page, "modern");
      const viaPicker = await skinState(page);
      assert(viaPicker.theme === "modern" && viaPicker.selectValue === "modern", `picker path left theme=${viaPicker.theme} select=${viaPicker.selectValue}`);
      await chooseSkinViaMenu(page, "midnight");
      const stale = await skinState(page);
      assert(stale.theme === "midnight", `the menu did not apply midnight: ${stale.theme}`);
      assert(stale.selectValue === "modern", `the picker was re-synced by the menu, contrary to matrix line 187: ${stale.selectValue}`);
      assert(stale.menuRows.filter((row) => row.checked === "true").map((row) => row.id).join() === "view.theme-midnight", "the menu disagrees with the attributes");
      await pinWorkspaceLanguage(page, "de");
      const resynced = await skinState(page);
      assert(resynced.selectValue === "midnight", `the next render did not resync the picker: ${resynced.selectValue}`);
      assert(resynced.theme === "midnight", `a locale switch repainted the skin token: ${resynced.theme}`);
      await pinWorkspaceLanguage(page, "en");
      await chooseSkinViaMenu(page, "classic");
      await capture(page, "09-picker-menu-seam");
      return { staleSelectValue: stale.selectValue, resyncedAfterRender: resynced.selectValue, divergence: "menu click leaves select.cp-workspace-theme stale until the next render" };
    });

    // 10 - the registry's own labels, on the served DOM, in the launch locales that carry them.
    await scenario("10", "every skin label is localized under fa and tr falls back to English", async () => {
      const english = (await skinState(page)).options.map((option) => option.text);
      assert(english.length === SKINS.length, `English labels came back for ${english.length} skins`);
      assert(english.every((text) => text.startsWith("CUBI ")), `the English label shape changed: ${english.join(" | ")}`);
      await pinWorkspaceLanguage(page, "fa");
      const faState = await skinState(page);
      const fa = faState.options.map((option) => option.text);
      assert(fa.every((text) => /[؀-ۿ]/.test(text)), `fa labels are not Persian: ${fa.join(" | ")}`);
      assert(fa.every((text, index) => text !== english[index]), `a fa label equals its English source: ${fa.filter((text, index) => text === english[index]).join(" | ")}`);
      assert(faState.selectLabel && /[؀-ۿ]/.test(faState.selectLabel), `the picker's aria-label stayed English: ${faState.selectLabel}`);
      await pinWorkspaceLanguage(page, "tr");
      const tr = (await skinState(page)).options.map((option) => option.text);
      assert(JSON.stringify(tr) === JSON.stringify(english), `tr did not fall back to the English registry: ${tr.join(" | ")}`);
      await pinWorkspaceLanguage(page, "en");
      const back = (await skinState(page)).options.map((option) => option.text);
      assert(JSON.stringify(back) === JSON.stringify(english), "returning to English lost the registry labels");
      await capture(page, "10-skin-labels-en");
      return { english, fa, trFallback: true, pickerLabel: faState.selectLabel };
    });

    // 11 - the operator's own path: choose a skin, close the tab, come back; and the attributes clear on Classic.
    await scenario("11", "the chosen skin survives a reload and Classic leaves no surface attribute", async () => {
      await chooseSkinViaMenu(page, "graphite");
      const before = await skinState(page);
      assert(sameTriple(before, "graphite"), `graphite before reload read ${before.theme}/${before.surface}/${before.scheme}`);
      await page.navigate(`${baseUrl}/app?view=live`, "#cp-activity-grid tbody tr[data-activity-id]", "workspace after reload");
      await sleep(1700);
      const after = await skinState(page);
      assert(sameTriple(after, "graphite"), `graphite after reload read ${after.theme}/${after.surface}/${after.scheme}`);
      assert(after.stored === "graphite", `storage after reload holds ${after.stored}`);
      assert(after.selectValue === "graphite", `the picker after a cold load reads ${after.selectValue}`);
      await openViewMenu(page);
      const marked = (await skinState(page)).menuRows.filter((row) => row.checked === "true").map((row) => row.id);
      await closeMenus(page);
      assert(marked.join() === "view.theme-graphite", `after reload the menu marks ${marked.join(",")}`);
      // Run 50911258153 died here with `dark skin text Not available=2.88 below 4.5`: no element, no ink, no
      // paper, and the artifact stored only the count, so the next fix would have been a guess. It was not even a
      // dark-skin miss - the placeholder sits on the identity strip's own #f7f9fc, which every skin paints - and
      // the wording hid that. Same lesson scenario 05 learned: name the pair, list every offender, record the
      // lowest ones whether the scenario passed or not.
      const sweep = (await sweepText(page, 6)).filter((sample) => !sample.missing).map(gradeText);
      assert(sweep.length >= 12, `the reload sweep measured only ${sweep.length} text pairs on graphite`);
      const worstDark = sweep.reduce((best, row) => (row.ratio < best.ratio ? row : best), sweep[0]);
      const offenders = offenderLines("graphite text after reload", sweep);
      const problems = reportFailures("graphite text after reload", sweep);
      const lowest = [...sweep].sort((a, b) => a.ratio - b.ratio).slice(0, 3).map(describePair);
      paintLog.push({
        skin: "graphite-after-reload",
        kind: "text",
        pairs: sweep.length,
        min: Number(worstDark.ratio.toFixed(2)),
        worst: worstDark.sample,
        lowest,
        offenders,
        containers: [...new Set(sweep.map((row) => row.container))],
      });
      assert(!problems, problems || "measured");
      await chooseSkinViaMenu(page, "classic");
      const cleared = await skinState(page);
      assert(cleared.surface === null, `Classic still carries data-cubi-theme-surface=${cleared.surface}`);
      assert(cleared.scheme === "light", `Classic reads data-cubi-color-scheme=${cleared.scheme}`);
      await capture(page, "11-graphite-after-reload");
      return { theme: after.theme, surface: after.surface, scheme: after.scheme, stored: after.stored, menuMarked: marked[0], classicCleared: cleared.surface === null, darkTextMin: worstDark.ratio };
    });

    assert(exceptions.length === 0, `exceptions: ${exceptions.join(" | ")}`);
    assert(consoleErrors.length === 0, `console errors: ${consoleErrors.join(" | ")}`);
    assert(apiFailures.length === 0, `API failures: ${JSON.stringify(apiFailures)}`);
  } finally {
    if (witness) await witness.stop();
    stampWitnessReport(report, scenarios);
    writeFileSync(join(outDir, "report.json"), JSON.stringify(report, null, 2));
    writeFileSync(join(evidenceDir, "report.json"), JSON.stringify(report, null, 2));
    chrome.stop();
  }

  log(`\nWS-010 theme/contrast E2E: ${scenarios.filter((row) => row.status === "pass").length}/${scenarios.length} scenarios passed`);
  log(`Text floors: ${paintLog.filter((row) => row.kind === "text").map((row) => `${row.skin}=${row.min}`).join(" ")}`);
  log(`Text coverage: ${paintLog.filter((row) => row.kind === "text").map((row) => `${row.skin}=${row.pairs}pairs/${row.containers.length}containers`).join(" ")}`);
  log(`UI floors: ${paintLog.filter((row) => row.kind === "ui").map((row) => `${row.skin}=${row.min}`).join(" ")}`);
  log(`Screenshots: ${screenshots.join(", ")}`);
}

main().catch((error) => {
  process.stderr.write(`${error && error.stack ? error.stack : error}\n`);
  process.exitCode = 1;
});
