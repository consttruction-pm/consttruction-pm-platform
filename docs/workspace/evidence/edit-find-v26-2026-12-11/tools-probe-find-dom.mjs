#!/usr/bin/env node
/**
 * UTIL-002d discovery probe (scratch, lives outside the repo): what does the DOM of each workspace
 * window actually look like, so the Find-over-the-active-window rule is written against observed
 * markup instead of a guessed selector map.
 *
 * For every window it can reach, the probe walks the pane marked [data-workspace-menu~="<key>"] and
 * reports the repeated-sibling groups inside it (same parent class + tag + class, >= 2 members,
 * carrying text). A repeated group is what a "row" is in the rendered surface, whatever the module.
 *
 * Usage: CUBI_PREVIEW_URL=http://127.0.0.1:4377 node probe-find-dom.mjs
 */
import { setTimeout as sleep } from "node:timers/promises";

const REPO = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c";
const { Page, launchChrome, waitForHttp } = await import(
  `file:///${REPO.replace(/ /g, "%20")}/apps/web/e2e/preview-e2e.mjs`
);
const baseUrl = process.env.CUBI_PREVIEW_URL || "http://127.0.0.1:4377";
const PROJECT = "preview-rps-01";

// Key -> the menu row that opens the window (verified against workspace-desktop-shell.ts rows
// 1378-1542). "schedule"/"project" are already open after the project pick.
const WINDOWS = [
  ["schedule", null],
  ["project", null],
  ["wbs", ["project", "project.wbs"]],
  ["thresholds", ["project", "project.thresholds"]],
  ["assignments", ["project", "project.assignments-window"]],
  ["expenses", ["project", "project.expenses-window"]],
  ["documents", ["project", "project.documents-window"]],
  ["issues", ["project", "project.issues-window"]],
  ["risks", ["project", "project.risks-window"]],
  ["resources", ["organization", "org.resources"]],
  ["roles", ["organization", "org.roles"]],
  ["calendars", ["organization", "org.calendars"]],
  ["reports", ["tools", "tools.reports.window"]],
  ["exchange", ["tools", "tools.import-export"]],
  ["backup", ["tools", "tools.backup"]],
  ["settings", ["administration", "admin.window"]],
];

/** Runs inside the page. Kept as a real function so no string escaping can corrupt it. */
function discover(key) {
  const cls = (el) => (typeof el.className === "string" ? el.className.trim() : "");
  const firstCls = (el) => cls(el).split(/\s+/).filter(Boolean).slice(0, 2).join(".");
  const panes = [...document.querySelectorAll('[data-workspace-menu~="' + key + '"]')];
  const groups = new Map();
  let chars = 0;
  for (const pane of panes) {
    chars += (pane.textContent || "").trim().length;
    const walker = document.createTreeWalker(pane, NodeFilter.SHOW_ELEMENT);
    for (let el = walker.currentNode; el; el = walker.nextNode()) {
      if (!(el.textContent || "").trim()) continue;
      const parent = el.parentElement;
      if (!parent) continue;
      const sig =
        parent.tagName.toLowerCase() + "." + (firstCls(parent) || "#") + " > " +
        el.tagName.toLowerCase() + "." + (firstCls(el) || "#");
      const rec = groups.get(sig) || { count: 0, sample: "", attrs: "" };
      rec.count += 1;
      if (!rec.sample) rec.sample = (el.textContent || "").replace(/\s+/g, " ").trim().slice(0, 60);
      if (!rec.attrs) rec.attrs = [...el.attributes].map((a) => a.name).filter((n) => n.startsWith("data-")).join(",");
      groups.set(sig, rec);
    }
  }
  const typedSel = '[data-activity-id],[data-resource-id],[data-role-id],[data-risk-id],[data-issue-id],[data-document-row],[data-project-row],[data-table-row],[data-wbs-row],[role="row"],tbody tr';
  const typed = {};
  for (const el of document.querySelectorAll(typedSel)) {
    if (!panes.some((p) => p.contains(el))) continue;
    const k = el.tagName.toLowerCase() + (el.getAttribute("role") === "row" ? "[role=row]" : "") + " " +
      [...el.attributes].map((a) => a.name).filter((n) => /-id$|-row$/.test(n)).join(",");
    typed[k] = (typed[k] || 0) + 1;
  }
  return {
    activeMenu: (document.querySelector(".cp-workspace") || {}).dataset
      ? document.querySelector(".cp-workspace").dataset.activeMenu ?? null
      : null,
    panes: panes.length,
    chars,
    typedRows: Object.entries(typed).sort((a, b) => b[1] - a[1]).slice(0, 4),
    repeated: [...groups.entries()].filter(([, v]) => v.count >= 2).sort((a, b) => b[1].count - a[1].count).slice(0, 5)
      .map(([sig, v]) => ({ sig, count: v.count, attrs: v.attrs, sample: v.sample })),
  };
}

function assert(cond, msg) {
  if (!cond) throw new Error("ASSERT: " + msg);
}

const health = await waitForHttp(`${baseUrl}/preview/health`, 40000);
assert(health.status === "ok" || health.status === 200, `preview health ${health.status}`);

const chrome = await launchChrome();
const page = new Page(chrome.cdp);
await page.initialize();

await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
const hasPersonas = await page.evaluate("Boolean(document.querySelector('.persona'))");
if (!hasPersonas) {
  await page.evaluate(`(async () => (await fetch("/preview/logout", { method: "POST", redirect: "manual" })).status)()`, { awaitPromise: true });
  await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, ".persona", "personas");
}
const loggedIn = await page.evaluate(`(() => {
  const button = [...document.querySelectorAll("form button")].find((b) => (b.textContent || "").trim().startsWith("Planner"));
  if (!button) return false;
  button.click();
  return true;
})()`);
assert(loggedIn, "Planner login button");
await page.waitForSelector(`[data-project-id="${PROJECT}"]`, "project list", 30000);
await page.click(`[data-project-id="${PROJECT}"]`);
await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows", 40000);
await sleep(1500);

const results = [];
for (const [key, viaMenu] of WINDOWS) {
  let opened = false;
  const hasTab = await page.evaluate(`Boolean(document.querySelector('[data-window-open="${key}"]'))`);
  if (hasTab) {
    await page.click(`[data-window-open="${key}"]`);
    opened = true;
  } else if (viaMenu) {
    const [menuId, itemId] = viaMenu;
    const trig = await page.evaluate(`(() => { const t = document.querySelector('[data-desktop-menu=${JSON.stringify(menuId)}]'); if (!t) return false; t.click(); return true; })()`);
    if (trig) {
      const popup = await page
        .waitFor(`document.querySelector('[data-desktop-popup=${JSON.stringify(menuId)}]')?.hidden === false`, `${menuId} popup`, 6000)
        .then(() => true)
        .catch(() => false);
      if (popup) {
        opened = await page.evaluate(`(() => { const i = document.querySelector('[data-desktop-item=${JSON.stringify(itemId)}]'); if (!i || i.hasAttribute("disabled")) return false; i.click(); return true; })()`);
      }
    }
  }
  await sleep(1000);
  const probe = await page.evaluate(`(${discover.toString()})(${JSON.stringify(key)})`);
  results.push({ key, opened, ...probe });
  console.log(`${key}${opened ? "" : " [NOT OPENED]"} active=${probe.activeMenu} panes=${probe.panes} chars=${probe.chars}`);
  for (const r of probe.repeated) console.log(`    repeat ${r.count}x ${r.sig}  data=[${r.attrs}]  "${r.sample}"`);
  for (const [t, n] of probe.typedRows) console.log(`    typed  ${n}x ${t}`);
}

console.log("PROBE_JSON " + JSON.stringify({ contract: "cubi-find-dom-probe.v1", at: new Date().toISOString(), baseUrl, results }));
console.log("PROBE-DONE");
process.exit(0);
