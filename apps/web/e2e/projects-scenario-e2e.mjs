#!/usr/bin/env node
/**
 * Browser E2E for the Projects register's scenario journey (DEC-011 mount).
 *
 * It drives the real local full-stack preview: right-clicking a normal project
 * row must offer Create Reflection, the server must copy the source through its
 * 201 route, the register must re-read the session list and show the new
 * What-If row, right-clicking that row must offer Preview Changes to Project,
 * and the merge dialog must present the server's preview grid with Keep, Delete,
 * Replace and the .xer backup check box all live (DEC-021, DEC-022, DEC-023).
 * Nothing is mocked.
 *
 * S4b drives the dialog's own controls through the real page — Select All / Clear
 * All, the per-activity Merge checkbox, the group-by switch and the Display menu —
 * so DEC-011's page-mounting half is witnessed rather than claimed, and S5 applies
 * from the state S4b leaves behind.
 *
 * S8 closes the other open half of DEC-011 in the page: a fresh reflection, the
 * Prior-to-merging baseline box ticked (it arrives unticked, Help p.22), Merge
 * Changes, and then the source project's own /p6/baselines read must show the
 * baseline the box promised — next -B name, USER_SELECTED, notes naming the
 * reflection it guards. The service half is pinned in tests/test_scenario_merge.py;
 * this is the transport and the read model agreeing with it.
 *
 * S15 witnesses the warning surface of the same dialog (SC-33): the answer the page's own preview
 * call receives carries (sentence, id) pairs, and the block under the grid has to show every one of
 * them — as served in English, and localized from the id in Persian, with the count, the tense and
 * the field list the service alone knows still inside the line.
 *
 * S7 needs a row the register classifies as Shared, and the preview seeds no such
 * build (its reference bundle projects stay personal), so the probe stages one
 * into its own temporary database through e2e/stage-shared-reference.py — the
 * product's PreviewStore plus SQLiteReferenceJournal — and then witnesses the
 * badged row, the disabled menu item, and the service's 403 refusal (SC-05,
 * DEC-013).
 *
 * Usage:
 *   node e2e/projects-scenario-e2e.mjs            # starts its own runtime
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4174 node e2e/projects-scenario-e2e.mjs
 *
 * The bundle is written for `docs/qa/tools/v26-help-parity-audit/ci-witness-verdict.mjs`, the repo's own
 * witness gate, so a run in `.github/workflows/scenario-browser-witness.yml` is judged on its artifact
 * rather than on its exit code: `status`, `passed`, `failed`, `gitHead` and `testedCodeSha` are derived
 * from the records at write time, and a leg that had no surface to witness stays a non-pass.
 */

import { execFileSync, spawnSync } from "node:child_process";
import { copyFileSync, mkdirSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { fileURLToPath } from "node:url";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead, startManagedRuntime, pinWorkspaceLanguage } from "./preview-e2e.mjs";

const here = dirname(fileURLToPath(import.meta.url));
const repoRoot = join(here, "..", "..", "..");

// Same convention as the other browser witnesses: the commit whose code was served, from the environment
// when a runner knows it and from git otherwise. Kept apart from `gitHead` so a run that checked a merge
// ref out can still say which tree painted the answer.
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();

/**
 * `apps/web` as git saw it when the browser started. The bundle is built from that tree, so a dirty worktree
 * means no commit can be credited with what the page showed; read before this probe writes its own evidence.
 *
 * One path is separated rather than ignored: a runner that installs with `npm install` can rewrite the tracked
 * apps/web/package-lock.json before the browser starts, and that churn says nothing about the tested code. It
 * is reported under its own key (`appsWebLockfileChurn`) so the bundle shows what was set aside; any other
 * dirty path still counts against the witness.
 */
function appsWebWorktreeStatus() {
  let lines;
  try {
    lines = execFileSync("git", ["status", "--porcelain", "--", "apps/web"], { cwd: repoRoot })
      .toString()
      .split(/\r?\n/)
      .filter(Boolean);
  } catch {
    return { product: ["GIT_STATUS_FAILED"], lockfile: [] };
  }
  const isLockfile = (line) => line.slice(3).trim() === "apps/web/package-lock.json";
  return { product: lines.filter((line) => !isLockfile(line)), lockfile: lines.filter(isLockfile) };
}
let appsWebStatusAtCapture = [];
let appsWebLockfileChurn = [];
// Set once a bundle exists on disk, so the failure path below does not overwrite a real run's artifact
// with a harness-error shell.
let bundleWritten = false;

const baseUrl = process.env.CUBI_PREVIEW_URL || null;
const outDir = join(artifactsDir, "projects-scenario-e2e");
const evidenceDir = join(artifactsDir, "..", "..", "..", "..", "docs", "workspace", "evidence", "scenario-register-mount-2026-12-08");
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const scenarios = [];
const screenshots = [];

function log(message) {
  process.stdout.write(`${message}\n`);
}

function assert(condition, message) {
  if (!condition) throw new Error(`ASSERTION_FAILED: ${message}`);
}

function record(id, name, status, details = {}) {
  scenarios.push({ id, name, status, at: new Date().toISOString(), ...details });
  log(`  ${status.toUpperCase()} ${id}. ${name}`);
}

async function scenario(id, name, body) {
  log(`\n[${id}] ${name}`);
  try {
    const details = (await body()) ?? {};
    // A body that had no surface to witness reports it through this sentinel, so an
    // untested branch is recorded as a skip and never dressed up as a pass.
    if (details.__skipped) {
      record(id, name, "skipped", { reason: details.__skipped });
      return { skipped: true };
    }
    record(id, name, "pass", details);
    return details;
  } catch (error) {
    record(id, name, "fail", { error: String(error && error.stack ? error.stack : error) });
    throw error;
  }
}

const registerState = `(() => {
  // The register's columns come from the header list in workspace-view.ts:4073, and
  // that order has already moved once: SC-13's Source Project column (p.24 of 61, “select
  // Source Project and click to move the Source Project field into the Selected Options
  // column”) went in at index 2 and pushed Status from 6 to 7, so a hard cell index read the
  // Primary Calendar code instead. The status line is located by its header, so the next
  // insertion fails loudly with the header list rather than asserting the wrong column.
  const firstRow = document.querySelector("[data-project-row]");
  const headers = firstRow
    ? [...(((firstRow.closest("table") || { querySelectorAll: () => [] }).querySelectorAll("thead th")))].map((th) => (th.textContent || "").trim())
    : [];
  const statusIndex = headers.findIndex((header) => header === "Status" || header === "\u0648\u0636\u0639\u06cc\u062a");
  const rows = [...document.querySelectorAll("[data-project-row]")].map((row) => {
    const cells = [...row.querySelectorAll("td")].map((cell) => (cell.textContent || "").trim());
    return {
      id: row.dataset.projectRow,
      current: row.getAttribute("aria-current") === "true",
      cells: cells,
      status: statusIndex >= 0 ? cells[statusIndex] : null,
      sharedBadge: Boolean(row.querySelector(".cp-project-shared-badge")),
    };
  });
  const notice = document.querySelector("[data-scenario-operation-notice]");
  return {
    rows,
    headers,
    statusIndex,
    notice: notice ? { state: notice.dataset.state, text: (notice.textContent || "").trim() } : null,
  };
})()`;

const sourceColumnState = `(() => {
  // The Source Project column is located, not assumed. registerState above records what a hard
  // cell index did when SC-13's column went in ahead of Status, so the header text and the cell
  // that carries the product's own attribute have to agree on one index before anything is
  // asserted about that cell (DEC-015).
  const rows = [...document.querySelectorAll("[data-project-row]")];
  const table = rows.length ? rows[0].closest("table") : null;
  const headers = table ? [...table.querySelectorAll("thead th")].map((th) => (th.textContent || "").trim()) : [];
  const indexOf = (english, persian) => headers.findIndex((header) => header === english || header === persian);
  const headerIndex = indexOf("Source Project", "\u067e\u0631\u0648\u0698\u0647\u0654 \u0645\u0628\u062f\u0623");
  const statusIndex = indexOf("Status", "\u0648\u0636\u0639\u06cc\u062a");
  // Which locale this register is painted in is read from the header the probe just located, not
  // assumed from the probe's own history: the status label is asserted against that locale's exact
  // string, so a screen that drifted to the other language fails with the header list rather than
  // silently passing a substring match.
  const statusHeader = statusIndex >= 0 ? headers[statusIndex] : null;
  const locale = statusHeader === "Status" ? "en" : statusHeader === "\u0648\u0636\u0639\u06cc\u062a" ? "fa" : null;
  const cells = rows.map((row) => {
    const link = row.querySelector("[data-project-source-link]");
    const empty = row.querySelector("[data-project-source-link-empty]");
    const held = link || empty;
    const cell = held ? held.closest("td") : null;
    const tds = cell ? [...row.querySelectorAll("td")].indexOf(cell) : -1;
    return {
      id: row.dataset.projectRow,
      kind: link ? "link" : empty ? "empty" : "absent",
      tag: held ? held.tagName.toLowerCase() : null,
      text: cell ? (cell.textContent || "").trim() : null,
      cellIndex: tds,
      status: statusIndex >= 0 && cell ? (([...row.querySelectorAll("td")][statusIndex] || {}).textContent || "").trim() : null,
      // "Read-only" measured rather than assumed: an editor of any kind inside the cell — a field,
      // a control, or anything the browser treats as contenteditable — is a failure, not a detail.
      editors: cell ? [...cell.querySelectorAll("input, textarea, select, button, [contenteditable]")]
        .map((el) => el.tagName.toLowerCase()) : null,
      editable: cell ? [...cell.querySelectorAll("*")].some((el) => el.isContentEditable) : false,
    };
  });
  return { headers, headerIndex, statusIndex, locale, cells, rowCount: rows.length };
})()`;

const menuState = `(() => {
  const menu = document.querySelector('.cp-context-menu-portal[data-context-menu-kind="project-row"]');
  if (!menu) return null;
  return {
    label: menu.getAttribute("aria-label"),
    items: [...menu.querySelectorAll("[data-activity-menu-command]")].map((item) => ({
      command: item.dataset.activityMenuCommand,
      text: (item.textContent || "").trim(),
      disabled: item.hasAttribute("disabled") || item.getAttribute("aria-disabled") === "true",
      reason: item.getAttribute("title") ?? null,
    })),
  };
})()`;

async function capture(page, name, dir = evidenceDir) {
  const file = `projects-scenario-e2e/${name}.png`;
  await page.screenshot(file);
  mkdirSync(dir, { recursive: true });
  copyFileSync(join(artifactsDir, file), join(dir, `${name}.png`));
  screenshots.push(`${name}.png`);
  return file;
}

// SC-11's witness belongs to its own unit folder, the way SC-10's sits in
// scenario-register-mount-2026-12-08, so a later reader can tell which unit proved what.
const reportEvidenceDir = join(
  artifactsDir, "..", "..", "..", "..", "docs", "workspace", "evidence", "scenario-difference-report-print-2026-12-09",
);

async function openRowMenu(page, projectId) {
  const dispatched = await page.evaluate(`(() => {
    const row = document.querySelector('[data-project-row=${JSON.stringify(projectId)}]');
    if (!row) return false;
    const rect = row.getBoundingClientRect();
    row.dispatchEvent(new MouseEvent("contextmenu", {
      bubbles: true,
      cancelable: true,
      clientX: Math.round(rect.left + 10),
      clientY: Math.round(rect.top + rect.height / 2),
    }));
    return true;
  })()`);
  assert(dispatched, `register row ${projectId} not found for the contextmenu event`);
  await page.waitFor(
    `Boolean(document.querySelector('.cp-context-menu-portal[data-context-menu-kind="project-row"]'))`,
    "project-row context menu",
    5000,
  );
  await sleep(250);
  return page.evaluate(menuState);
}

async function closeMenu(page) {
  await page.evaluate(`(() => {
    document.body.dispatchEvent(new MouseEvent("mousedown", { bubbles: true }));
    const menu = document.querySelector('.cp-context-menu-portal[data-context-menu-kind="project-row"]');
    if (menu) menu.remove();
    return true;
  })()`);
  await sleep(150);
}

async function clickMenuItem(page, command) {
  const clicked = await page.evaluate(`(() => {
    const item = document.querySelector('.cp-context-menu-portal[data-context-menu-kind="project-row"] [data-activity-menu-command=${JSON.stringify(command)}]');
    if (!item || item.hasAttribute("disabled")) return false;
    item.click();
    return true;
  })()`);
  assert(clicked, `menu item ${command} not clickable`);
}

const SHARED_PROJECT = "CUBI-DAM-001";
const SHARED_READ_ONLY_REASON = "Shared reference projects are read-only and cannot be reflected.";

// ---------------------------------------------------------------------------
// SC-36 — the Copy Baselines dialog, as p.20's procedure forks (corpus 15418-15424).
//
// corpus 15418-15424: "In the context menu, click Create Reflection. If the project does not
// contain any baselines, the system responds by creating a reflection. Otherwise, the system
// responds by displaying the Copy Baselines dialog box. For any baselines you want to copy, mark
// checkbox(s) in the Copy column of the Copy Baselines dialog box and click OK. The system responds
// by creating a reflection."
//
// One click therefore has two documented answers, and the register keeps its operation notice for the
// rest of the session (S5b reads the same node 2.5 s later) while every create paints the *same kind*
// of line — so "is a notice on screen" says nothing about this click. The probe below is therefore
// built per call with the sentence the page was already holding, which a fresh answer can never
// equal: the success line carries the new reflection's name and id, and the refusal lines name the
// code this click produced. Matching on both locales is what keeps S16 runnable in Persian.
// ---------------------------------------------------------------------------
const CREATE_NOTICE_HEADS = ["Reflection created", "بازتاب ساخته شد"];
/**
 * The register's status cell, in the two locales the product paints it in — copied from
 * `projectStatusLabel` in workspace-view.ts (the `what_if` case) the way POST_MERGE_HEAD copies its
 * source, so the probe names the label instead of guessing at a substring. S17 runs after S16 pinned
 * the workspace to Persian, which is exactly the case an English-only read would have missed.
 */
const WHAT_IF_LABEL = { en: "What-If", fa: "فرضی" };
// The same command's refusals, in both locales (main.ts paints each of these itself). A helper that
// recognized only success would sit out its whole timeout on a page that had answered honestly.
const REFUSE_NOTICE_HEADS = [
  "Create Reflection stopped",
  "Create Reflection failed",
  "ساختن بازتاب متوقف شد",
  "ساختن بازتاب ناموفق بود",
  SHARED_READ_ONLY_REASON,
  "پروژه‌های مرجع مشترک فقط‌خواندنی‌اند و بازتاب نمی‌پذیرند.",
];

const registerNoticeText = `(document.querySelector("[data-scenario-operation-notice]")?.textContent || "").replace(/\\s+/g, " ").trim()`;

function reflectionForkAnswer(held) {
  return `(() => {
  if (document.querySelector("[data-copy-baselines-dialog]")) return { fork: "dialog" };
  const nodes = [...document.querySelectorAll("[data-scenario-operation-notice]")];
  const created = ${JSON.stringify(CREATE_NOTICE_HEADS)};
  const refused = ${JSON.stringify(REFUSE_NOTICE_HEADS)};
  const before = ${JSON.stringify(held)};
  for (const node of nodes) {
    const text = (node.textContent || "").replace(/\\s+/g, " ").trim();
    if (!text || text === before) continue;
    if (created.some((head) => text.startsWith(head))) {
      return { fork: "created", state: node.dataset.state ?? null, text };
    }
    if (refused.some((head) => text.startsWith(head))) {
      return { fork: "refused", state: node.dataset.state ?? null, text };
    }
  }
  return null;
})()`;
}

/**
 * The dialog's own columns, read as rendered.
 *
 * corpus 30099-30102 prints "Project Name/Baseline Name", then "Project Baseline: A read-only
 * checkbox column that is marked if the baseline is selected as the project baseline", then
 * "Copy: Mark this checkbox to select a baseline to be copied." The probe reports each box's
 * `disabled` next to its `checked`, because "read-only" and "unusable" are different claims and a
 * probe that only counted checkboxes could not tell them apart.
 */
const copyBaselinesState = `(() => {
  const dialog = document.querySelector("[data-copy-baselines-dialog]");
  if (!dialog) return null;
  const box = (tr, key) => {
    const node = tr.querySelector("[" + key + "]");
    return node ? { checked: node.checked, disabled: node.disabled, label: node.getAttribute("aria-label") } : null;
  };
  return {
    open: dialog.open === true || dialog.hasAttribute("open"),
    title: (dialog.querySelector("h2")?.textContent || "").trim(),
    headers: [...(dialog.querySelectorAll("thead th") ?? [])].map((cell) => (cell.textContent || "").replace(/\\s+/g, " ").trim()),
    rows: [...(dialog.querySelectorAll("tbody tr") ?? [])].map((tr) => ({
      id: tr.getAttribute("data-copy-baseline-row"),
      label: (tr.querySelector("th")?.textContent || "").replace(/\\s+/g, " ").trim(),
      projectBaseline: box(tr, "data-project-baseline"),
      copy: box(tr, "data-copy-baseline"),
    })),
    count: (dialog.querySelector("[data-copy-baselines-count]")?.textContent || "").trim(),
    notice: (dialog.querySelector("[data-copy-baselines-notice]")?.textContent || "").trim(),
    readonlyNote: (dialog.querySelector("[data-copy-baselines-readonly]")?.textContent || "").replace(/\\s+/g, " ").trim(),
    // Painted, not merely present: a dialog nested in an unopened dialog is in the DOM and invisible,
    // which every text assertion above would happily accept. One hook, a visible box, real rows.
    hooks: document.querySelectorAll("[data-copy-baselines-dialog]").length,
    innerDialogs: dialog.querySelectorAll("dialog").length,
    display: getComputedStyle(dialog).display,
    box: (() => { const r = dialog.getBoundingClientRect(); return { w: Math.round(r.width), h: Math.round(r.height) }; })(),
    firstRowBox: (() => { const tr = dialog.querySelector("tbody tr"); if (!tr) return null; const r = tr.getBoundingClientRect(); return { w: Math.round(r.width), h: Math.round(r.height) }; })(),
  };
})()`;

/**
 * Clicks Create Reflection and carries p.20's procedure (corpus 15418-15424) to its end.
 *
 * `marks` are baseline ids, marked in order; the default marks nothing, which is the same copy set
 * the no-baseline fork produces. So the steps that only need a reflection keep their exact meaning
 * after S8 leaves a real baseline in the source — and if the source ever has no baselines again the
 * dialog simply never appears and they behave as they did before.
 */
async function clickCreateReflection(page, marks = []) {
  const stale = await page.evaluate(`Boolean(document.querySelector("[data-copy-baselines-dialog]"))`);
  assert(!stale, "a Copy Baselines dialog was left open by the previous step");
  const held = await page.evaluate(registerNoticeText);
  await clickMenuItem(page, "scenario.create-reflection");
  const first = await page.waitFor(reflectionForkAnswer(held),
    "the Copy Baselines dialog or the created reflection", 20000);
  if (first.fork !== "dialog") return { fork: first.fork, notice: first, dialog: null, marks: [] };
  await sleep(300);
  const opened = await page.evaluate(copyBaselinesState);
  assert(opened, "the dialog appeared but its columns could not be read");

  const marked = [];
  for (const baselineId of marks) {
    // Re-queried every time: marking a row repaints the table under the ceiling counter, and a node
    // held from the first read would be detached after the second click.
    const took = await page.evaluate(`((id) => {
      const box = document.querySelector('[data-copy-baselines-dialog] [data-copy-baseline="' + id + '"]');
      if (!box || box.disabled) return false;
      if (!box.checked) box.click();
      return box.checked === true;
    })(${JSON.stringify(baselineId)})`);
    assert(took === true, `the Copy checkbox for ${baselineId} did not take the mark`);
    marked.push(baselineId);
    await sleep(200);
  }
  const state = marks.length > 0 ? await page.evaluate(copyBaselinesState) : opened;

  const ok = await page.evaluate(`(() => {
    const button = document.querySelector('[data-copy-baselines-dialog] [data-copy-baselines-action="ok"]');
    if (!button || button.disabled) return false;
    button.click();
    return true;
  })()`);
  assert(ok === true, "the dialog's OK control was missing or disabled");
  const atOk = await page.evaluate(registerNoticeText);
  const answer = await page.waitFor(reflectionForkAnswer(atOk), "the create's register notice after OK", 30000);
  return { fork: "dialog", notice: answer, dialog: state, marks: marked };
}

/** Answers the open dialog with Cancel, which must leave the register exactly as it was. */
async function cancelCreateReflection(page) {
  const cancelled = await page.evaluate(`(() => {
    const button = document.querySelector('[data-copy-baselines-dialog] [data-copy-baselines-action="cancel"]');
    if (!button || button.disabled) return false;
    button.click();
    return true;
  })()`);
  assert(cancelled === true, "the dialog's Cancel control was missing or disabled");
  await sleep(400);
  const gone = await page.evaluate(`(() => ({
    dialog: Boolean(document.querySelector("[data-copy-baselines-dialog]")),
    notice: (document.querySelector("[data-scenario-operation-notice]")?.textContent || "").trim(),
  }))()`);
  return gone;
}

// ---------------------------------------------------------------------------
// SC-18's post-merge notice, as the product words it.
//
// These four strings are copied from apps/web/src/scenario-merge-dialog.ts:
// nextActionSentences (open_and_schedule_source / delete_listed_records_manually, both locales) and
// postMergeNotice's head template (both locales). check-merge-notice.py compares them byte-for-byte with
// that source on the same head and aborts on any difference, so this probe asserts the product's own
// sentence rather than a paraphrase of it, and a drift in the client fails the check rather than the run.
// The join is postMergeNotice's: the head first, then each instruction the service's ids named, with a
// single space — Help v26 p.23's advice (“We suggest opening and scheduling the source project after merging changes into it.”) riding on the applied answer, in the workspace's locale.
// ---------------------------------------------------------------------------
const POST_MERGE_HEAD = {
  en: (operations, projectId) => `Merge applied: ${operations} record operations written to ${projectId}.`,
  fa: (operations, projectId) => `ادغام اعمال شد: ${operations} عملیات روی رکوردها در پروژهٔ ${projectId} نوشته شد.`,
};
const NEXT_ACTION_SENTENCES = {
  en: {
    open_and_schedule_source: "We suggest opening and scheduling the source project after merging changes into it.",
    delete_listed_records_manually: "Delete the listed records from the source project by hand; a merge leaves them in place.",
  },
  fa: {
    open_and_schedule_source: "توصیه می‌شود پس از ادغام تغییرات در پروژهٔ مبدأ، آن پروژه را باز کنید و زمان‌بندی‌اش را اجرا کنید.",
    delete_listed_records_manually: "رکوردهای فهرست‌شده را به‌صورت دستی از پروژهٔ مبدأ حذف کنید؛ ادغام آن‌ها را از بین نمی‌برد.",
  },
};

/**
 * The sentence the register must paint, built the way postMergeNotice builds it.
 *
 * An id the table does not know falls back to the sentence the service paired with it, exactly as
 * postMergeInstructions does; that fallback is what keeps a new server-side instruction visible, and the
 * probe asserts it rather than assuming the table covers everything.
 */
function expectedMergeNotice(locale, response) {
  const head = POST_MERGE_HEAD[locale](response.counts?.operations ?? 0, response.source?.project_id ?? "");
  const keys = response.next_action_keys ?? [];
  const sentences = response.next_actions ?? [];
  if (!keys.length) return [head, ...sentences].join(" ");
  const lines = [];
  keys.forEach((key, index) => {
    const line = NEXT_ACTION_SENTENCES[locale]?.[key] ?? sentences[index] ?? "";
    if (line) lines.push(line);
  });
  return [head, ...lines].join(" ");
}

/**
 * The apply door: the POST whose *path* ends at `/scenario/merge`.
 *
 * The first rule excluded substrings (`!url.includes("/preview")`), meant to drop `/scenario/merge/preview`.
 * On this fixture that silently dropped the apply itself: the seeded reflection is `preview-rps-01-R1`, so every
 * real apply URL contains the word `preview` inside the project id. That is why 2026-12-12T10:21Z and
 * 2026-12-13T03:50Z both recorded `captureState {array:true, length:0, patched:true}` and `cdpRows: []` while the
 * merge demonstrably applied — the source duration moved, the history gained an `applied` entry, and the notice
 * was painted from the answer. Matching the end of the path instead of the middle of the string keeps the three
 * doors apart without caring what the project is called.
 *
 * The rule exists once, as this function. The in-page wrapper receives it by source text, so the browser and the
 * probe cannot drift into running two different filters, and `check-merge-capture.py` runs this same text.
 */
function isMergeApplyUrl(url) {
  if (typeof url !== "string" || !url) return false;
  const path = url.replace(/^[A-Za-z][A-Za-z0-9+.-]*:\/\/[^/?#]*/, "").split(/[?#]/)[0];
  return /\/scenario\/merge\/?$/.test(path);
}

const IS_MERGE_APPLY_RULE = isMergeApplyUrl.toString();

/**
 * Captures the page's own merge-apply answer.
 *
 * The notice has to be compared against the answer of *this* apply, so the response is read off the wire.
 * The transport calls fetch with a URL object (apps/web/src/client.ts:153, :213), which has href and not
 * url, so both shapes are read; keying on only one captures nothing and the scenario then fails on its own
 * guard with the page looking guilty.
 */
async function installMergeCapture(page) {
  const installed = await page.evaluate(`(() => {
    ${IS_MERGE_APPLY_RULE}
    if (window.__sch18Merge) return true;
    const native = window.fetch;
    window.__sch18Merge = [];
    window.fetch = async (...args) => {
      const response = await native.apply(window, args);
      const first = args[0];
      const url = typeof first === "string" ? first : ((first && (first.url || first.href)) || "");
      const method = ((args[1] && args[1].method) || (first && first.method) || "GET").toUpperCase();
      // One rule for both doors: this function's own text, injected above.
      if (method === "POST" && isMergeApplyUrl(url)) {
        let body = null;
        try { body = await response.clone().json(); } catch { body = null; }
        window.__sch18Merge.push({ at: new Date().toISOString(), url, status: response.status, body });
      }
      return response;
    };
    return true;
  })()`);
  assert(installed, "the merge capture could not be installed");
}

/**
 * Reports whether the in-page wrapper is actually the function the page now calls.
 *
 * The window of 10:21:26.877Z is why this exists: S5 passed, the notice was read, and `__sch18Merge` was empty.
 * `check-merge-capture.py` proves the wrapper's filter matches the shipped call shape in Node, so the array
 * staying empty means the page did not route the apply through the function this probe installed. Recording the
 * identity, instead of only the array, turns the next window's failure into an answer.
 */
async function mergeCaptureState(page) {
  return page.evaluate(`(() => ({
    array: Array.isArray(window.__sch18Merge),
    length: Array.isArray(window.__sch18Merge) ? window.__sch18Merge.length : -1,
    patched: String(window.fetch).includes("__sch18Merge"),
  }))()`);
}

/**
 * Captures the dialog's own merge-preview answer (SC-33).
 *
 * Separate from `__sch18Merge` on purpose: S5 and S16 select the apply answer from that array, and a
 * preview row pushed into it would sit one click away of their `.pop()`. The wrapper is cumulative
 * and the URL is kept, so a leg can select its own reflection's newest preview.
 */
async function installPreviewCapture(page) {
  const installed = await page.evaluate(`(() => {
    if (window.__sch33Preview) return String(window.fetch).includes("__sch33Preview");
    const native = window.fetch;
    window.__sch33Preview = [];
    window.fetch = async (...args) => {
      const response = await native.apply(window, args);
      const first = args[0];
      const url = typeof first === "string" ? first : ((first && (first.url || first.href)) || "");
      const method = ((args[1] && args[1].method) || (first && first.method) || "GET").toUpperCase();
      if (method === "POST" && /\\/scenario\\/merge\\/preview$/.test(url)) {
        let body = null;
        try { body = await response.clone().json(); } catch { body = null; }
        window.__sch33Preview.push({ at: new Date().toISOString(), url, status: response.status, body });
      }
      return response;
    };
    return String(window.fetch).includes("__sch33Preview");
  })()`);
  assert(installed, "the preview capture is not the fetch the page now calls");
}

/** How many preview answers the page has received for this reflection so far. */
async function previewRowCount(page, projectId) {
  const rows = await page.evaluate(`(() => (window.__sch33Preview || []).slice())()`);
  return rows.filter((row) => decodeURIComponent(String(row.url ?? "")).includes(projectId)).length;
}

/**
 * The newest preview answer the page itself received, with the capture state on failure.
 *
 * `atLeast` is what makes this a wait rather than a snapshot: the dialog reports itself open before the
 * preview round-trip lands, and a leg that read the array immediately would either find nothing or, worse,
 * find the *previous* opening's answer and call it the current one. A caller therefore notes the count
 * before it opens the dialog and asks for one more row than it saw.
 */
async function lastPreviewAnswer(page, projectId, atLeast = 1) {
  let mine = [];
  for (let attempt = 0; attempt < 40; attempt += 1) {
    const rows = await page.evaluate(`(() => (window.__sch33Preview || []).slice())()`);
    mine = rows.filter((row) => decodeURIComponent(String(row.url ?? "")).includes(projectId));
    if (mine.length >= atLeast) break;
    await sleep(250);
  }
  const last = mine[mine.length - 1] ?? null;
  if (!last) {
    const patched = await page.evaluate(`(() => String(window.fetch).includes("__sch33Preview"))()`);
    assert(false, `no captured preview answer for ${projectId} after ${atLeast} row(s): ${JSON.stringify({
      total: mine.length, urls: mine.map((row) => row.url), patched,
    })}`);
  }
  assert(last.status === 200 && last.body, `the captured preview for ${projectId} answered ${last.status}: ${JSON.stringify(last.body)?.slice(0, 300)}`);
  return last.body;
}

/**
 * Door two: the same answer read off the DevTools network stack, which sees the request whether or not the
 * page's own `fetch` is patched. `Network.enable` is already on (preview-e2e.mjs:2059), and the Cdp dispatcher
 * keeps a list per method (preview-e2e.mjs:1986), so adding and later removing these listeners cannot disturb
 * the harness's own 5xx collector. Bodies are fetched on `loadingFinished`, the same ordering the harness uses
 * for `apiFailures`, and a row whose body cannot be read keeps a `bodyError` rather than vanishing.
 */
function observeMergeApply(page) {
  const rows = [];
  const wanted = new Map();
  const onRequest = (params) => {
    const request = params?.request ?? {};
    if (String(request.method ?? "").toUpperCase() === "POST" && isMergeApplyUrl(request.url ?? "")) {
      wanted.set(params.requestId, request.url);
    }
  };
  const onResponse = (params) => {
    const url = wanted.get(params.requestId);
    if (!url) return;
    rows.push({
      at: new Date().toISOString(), url, requestId: params.requestId,
      status: params.response?.status ?? null, body: null,
    });
  };
  const onFinish = (params) => {
    const row = rows.find((item) => item.requestId === params.requestId && item.body === null);
    if (!row) return;
    page.cdp.send("Network.getResponseBody", { requestId: params.requestId }).then((got) => {
      try {
        row.body = JSON.parse(String(got.body ?? ""));
      } catch (error) {
        row.bodyError = String(error?.message ?? error).slice(0, 140);
      }
    }, (error) => {
      row.bodyError = String(error?.message ?? error).slice(0, 140);
    });
  };
  const pairs = [["Network.requestWillBeSent", onRequest], ["Network.responseReceived", onResponse],
    ["Network.loadingFinished", onFinish]];
  for (const [method, listener] of pairs) page.cdp.on(method, listener);
  return {
    rows,
    detach() {
      for (const [method, listener] of pairs) {
        const list = page.cdp.listeners?.get?.(method) ?? [];
        const at = list.indexOf(listener);
        if (at >= 0) list.splice(at, 1);
      }
    },
  };
}

/** Waits for the network door to have a parsed answer; timing, not judgement — the assertions are elsewhere. */
async function waitForNetworkMergeRow(observer, timeoutMs = 8000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const ready = observer.rows.filter((row) => row.body && typeof row.body === "object");
    if (ready.length) return ready[ready.length - 1];
    await sleep(100);
  }
  return null;
}

/** Reads the painted answer out of the DOM: the node the register prepends, not a copy of the response. */
async function readPaintedNotice(page) {
  // The apply and dialog.close() share the merge() microtask (scenario-merge-dialog.ts:1148-1150 closes
  // first, then calls onMerged), so the paint lands a beat after the loop below sees the dialog gone.
  // Waiting for the node is timing, not judgement: the element, its state and its text are all still
  // asserted in full afterwards, and waitFor throws if the notice never appears.
  await page.waitFor(
    `Boolean(document.querySelector('[data-scenario-operation-notice][data-state="ok"]'))`,
    "register post-merge operation notice",
    10000,
  );
  return page.evaluate(`(() => {
    const nodes = [...document.querySelectorAll("[data-scenario-operation-notice]")];
    const node = nodes[0] ?? null;
    const register = document.querySelector("[data-project-register]");
    const raw = node ? (node.textContent || "") : "";
    return {
      nodes: nodes.length,
      tag: node ? node.tagName.toLowerCase() : null,
      state: node ? (node.dataset.state ?? null) : null,
      role: node ? node.getAttribute("role") : null,
      insideRegister: Boolean(node && register && register.contains(node)),
      // Trim only: the product assigns textContent, so collapsing whitespace here would hide a
      // double space the client actually paints, and the byte comparison below is the claim.
      text: raw.trim(),
      length: raw.length,
    };
  })()`);
}

// Same rule the managed runtime uses to pick the interpreter, so the staging step
// runs under the Python that the repository's own probes already trust.
function pythonCommand() {
  const configured = process.env.CUBI_PYTHON?.trim();
  if (configured) return { executable: configured, prefix: [] };
  if (process.platform === "win32") return { executable: "py", prefix: ["-3"] };
  return { executable: "python3", prefix: [] };
}

/**
 * Give the source project the one cost row the baseline capture needs to detect a currency
 * (e2e/stage-cost-currency.py, the product's SQLiteP6ResourceAssignmentRepository). Idempotent.
 */
function stageCostCurrency(database) {
  const command = pythonCommand();
  const run = spawnSync(
    command.executable,
    [...command.prefix, join(here, "stage-cost-currency.py"), "--database", database],
    { encoding: "utf8", env: { ...process.env, PYTHONIOENCODING: "utf-8" } },
  );
  const stdout = (run.stdout ?? "").trim();
  const stderr = (run.stderr ?? "").trim();
  assert(run.status === 0, `staging the cost row failed: ${stderr || stdout}`);
  return JSON.parse(stdout.split(/\r?\n/).filter(Boolean).pop());
}

/**
 * Stage a duplicate relationship pair on a reflection through the product's own
 * relationship repository (e2e/stage-duplicate-relationship.py) so the difference
 * report has Help's fourth status to show. Idempotent, like the other stagers.
 */
function stageDuplicateRelationship(database, project) {
  const command = pythonCommand();
  const run = spawnSync(
    command.executable,
    [...command.prefix, join(here, "stage-duplicate-relationship.py"), "--database", database, "--project", project],
    { encoding: "utf8", env: { ...process.env, PYTHONIOENCODING: "utf-8" } },
  );
  const stdout = (run.stdout ?? "").trim();
  const stderr = (run.stderr ?? "").trim();
  assert(run.status === 0, `staging the duplicate relationship failed: ${stderr || stdout}`);
  return JSON.parse(stdout.split(/\r?\n/).filter(Boolean).pop());
}

/**
 * Stage the shared reference build in the runtime's own temporary database through
 * the product's store and SQLite reference journal (e2e/stage-shared-reference.py).
 * Idempotent, so a re-run of this probe never fails on an existing registry row.
 */
function stageSharedReference(database) {
  const command = pythonCommand();
  const run = spawnSync(
    command.executable,
    [...command.prefix, join(here, "stage-shared-reference.py"), "--database", database],
    { encoding: "utf8", env: { ...process.env, PYTHONIOENCODING: "utf-8" } },
  );
  const stdout = (run.stdout ?? "").trim();
  const stderr = (run.stderr ?? "").trim();
  assert(
    run.status === 0,
    `shared reference staging failed (exit ${run.status}): ${stdout || stderr || command.executable} ${JSON.stringify([...command.prefix, "e2e/stage-shared-reference.py"])}`,
  );
  return stdout;
}

/**
 * Select a project, force the English workspace, and open the Projects register.
 * Used by the first load and again by S7 after staging, so both witness the same
 * navigation path rather than a probe-only shortcut.
 */
async function openRegister(page, projectId = "preview-rps-01") {
  await page.waitForSelector(`[data-project-id="${projectId}"]`, "project selection");
  await page.click(`[data-project-id="${projectId}"]`);
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows");
  await sleep(1200);
  await page.evaluate(`(() => {
    const select = document.querySelector("[data-workspace-language]");
    if (!select) return false;
    select.value = "en";
    if (select.value !== "en") return false;
    select.dispatchEvent(new Event("change", { bubbles: true }));
    return true;
  })()`);
  await sleep(1200);
  await page.evaluate(`(() => {
    const buttons = [...document.querySelectorAll('[data-menu="project"]')];
    const button = buttons.find((entry) => entry.getClientRects().length > 0) ?? buttons[0];
    if (!button) return false;
    button.click();
    return true;
  })()`);
  await page.waitFor(
    `!document.querySelector("[data-project-metadata-pending]") && document.querySelectorAll("[data-project-row]").length > 0`,
    "projects register rows",
    15000,
  );
  await sleep(600);
  return page.evaluate(registerState);
}

const dialogState = `(() => {
  const dialog = document.querySelector("[data-scenario-merge-dialog]");
  if (!dialog) return null;
  const form = dialog.querySelector("[data-scenario-form]");
  const radios = (name) => [...form.querySelectorAll('input[name="' + name + '"]')].map((input) => ({
    value: input.value,
    checked: input.checked,
    disabled: input.disabled,
  }));
  return {
    open: dialog.open,
    heading: dialog.querySelector("h2")?.textContent?.trim() ?? null,
    parties: (dialog.querySelector(".cp-scenario-parties")?.textContent || "").replace(/\\s+/g, " ").trim(),
    readonly: dialog.querySelector("[data-scenario-readonly]")?.textContent?.trim() ?? null,
    groupBy: radios("group-by"),
    // SC-11 gives every group a band node row, so a probe that means "a difference
    // line" has to say so: data rows carry data-scenario-row, node rows carry
    // data-scenario-band-node, and the two are read apart here rather than mixed.
    gridRows: [...dialog.querySelectorAll('[data-scenario-grid] tr[data-scenario-row]')].map((row) =>
      [...row.querySelectorAll("th,td")].map((cell) => (cell.textContent || "").trim())),
    // S4b reads the grid's grouping and the Merge column itself: which activity each
    // group is keyed by, and which marks exist, are checked and are disabled.
    gridKeys: [...dialog.querySelectorAll('[data-scenario-grid] tr[data-scenario-row]')].map((row) => row.dataset.scenarioRow ?? null),
    gridHiddenRows: [...dialog.querySelectorAll('[data-scenario-grid] tr[data-scenario-row]')]
      .filter((row) => row.hasAttribute("hidden")).length,
    bandNodes: [...dialog.querySelectorAll("[data-scenario-grid] [data-scenario-band-node]")].map((node) => {
      const key = node.dataset.scenarioBandNode ?? "";
      const rows = [...dialog.querySelectorAll('[data-scenario-grid] tr[data-scenario-row="' + key + '"]')];
      return {
        key,
        expanded: node.getAttribute("aria-expanded") === "true",
        head: (node.textContent || "").replace(/\\s+/g, " ").trim(),
        rows: rows.length,
        hidden: rows.filter((row) => row.hasAttribute("hidden")).length,
      };
    }),
    displayMenu: {
      buttonExpanded: dialog.querySelector('[data-scenario-action="display-menu"]')?.getAttribute("aria-expanded") ?? null,
      open: Boolean(dialog.querySelector("[data-scenario-display-menu]")),
      anchored: (dialog.querySelector("[data-scenario-display-menu]")?.getAttribute("style") || "").includes("position:absolute"),
      items: [...(dialog.querySelectorAll("[data-scenario-display-menu] [data-scenario-display-item]") ?? [])].map((item) => ({
        command: item.dataset.scenarioDisplayItem ?? null,
        text: (item.textContent || "").trim(),
        disabled: item.hasAttribute("disabled"),
        reason: item.getAttribute("title") ?? null,
      })),
    },
    find: (() => {
      const row = dialog.querySelector("[data-scenario-find]");
      return {
        open: Boolean(row) && !row?.hasAttribute("hidden"),
        needle: dialog.querySelector("[data-scenario-find-input]")?.value ?? null,
        count: (dialog.querySelector("[data-scenario-find-count]")?.textContent || "").trim(),
        nextDisabled: Boolean(dialog.querySelector('[data-scenario-action="find-next"]')?.hasAttribute("disabled")),
        activeRow: dialog.querySelector('[data-scenario-find="active"]')?.dataset.scenarioRowId ?? null,
      };
    })(),
    // The difference report reads this rule to know what paper it prints on; the probe
    // reads the same element, so the claim is measured rather than taken from a constant.
    pageSetupStyle: (document.querySelector("style[data-cubi-page-setup]")?.textContent || "").replace(/\\s+/g, " ").trim(),
    marks: [...form.querySelectorAll("[data-scenario-mark]")].map((input) => ({
      activityId: input.dataset.scenarioMark ?? null,
      checked: input.checked,
      disabled: input.disabled,
    })),
    actions: {
      selectAll: {
        disabled: form.querySelector('[data-scenario-action="select-all"]')?.disabled ?? null,
        text: form.querySelector('[data-scenario-action="select-all"]')?.textContent?.trim() ?? null,
      },
      clearAll: {
        disabled: form.querySelector('[data-scenario-action="clear-all"]')?.disabled ?? null,
        text: form.querySelector('[data-scenario-action="clear-all"]')?.textContent?.trim() ?? null,
      },
    },
    display: {
      label: (dialog.querySelector(".cp-scenario-display span")?.textContent || "").trim(),
      aria: dialog.querySelector("[data-scenario-display]")?.getAttribute("aria-label") ?? null,
      value: dialog.querySelector("[data-scenario-display]")?.value ?? null,
      options: [...(dialog.querySelectorAll("[data-scenario-display] option") ?? [])].map((option) => option.textContent.trim()),
    },
    gridEmpty: Boolean(dialog.querySelector(".cp-scenario-grid-empty")),
    xer: (() => {
      const box = form.querySelector("[data-scenario-xer-backup]");
      const wrap = box ? box.closest("label") : null;
      return {
        present: Boolean(box),
        checked: box ? box.checked : null,
        disabled: box ? Boolean(box.disabled) : null,
        label: ((wrap && wrap.querySelector("span") ? wrap.querySelector("span").textContent : "") || "").trim(),
        note: ((wrap && wrap.querySelector("small") ? wrap.querySelector("small").textContent : "") || "").trim(),
      };
    })(),
    baseline: (() => {
      const box = form.querySelector("[data-scenario-baseline-copy]");
      const wrap = box ? box.closest("label") : null;
      return {
        checked: box ? box.checked : null,
        disabled: box ? Boolean(box.disabled) : null,
        label: ((wrap && wrap.querySelector("span") ? wrap.querySelector("span").textContent : "") || "").trim(),
        note: ((wrap && wrap.querySelector("small") ? wrap.querySelector("small").textContent : "") || "").trim(),
      };
    })(),
    afterMerging: radios("after-merging"),
    merge: {
      disabled: form.querySelector("[data-scenario-merge]")?.hasAttribute("disabled") ?? null,
      text: form.querySelector("[data-scenario-merge]")?.textContent?.trim() ?? null,
    },
    notice: (form.querySelector("[data-scenario-notice]")?.textContent || "").trim(),
    // SC-33: the warning block has to be counted against the served answer, so the probe reads the
    // rendered lines *and* the id each item carries. An item without an id is a line the interface
    // could not have localized, which is exactly the distinction the witness is about.
    warnings: {
      present: Boolean(dialog.querySelector("[data-scenario-warnings]")),
      label: dialog.querySelector("[data-scenario-warnings]")?.getAttribute("aria-label") ?? null,
      lines: [...(dialog.querySelectorAll("[data-scenario-warnings] [data-scenario-warning]") ?? [])].map((item) => ({
        id: item.dataset.scenarioWarning ?? null,
        text: (item.textContent || "").trim(),
      })),
    },
  };
})()`;

// The print-preview surface is a document of its own (p.20 step 6 prints the preview, not the
// dialog), so its state is read from inside the frame the surface renders. The frame's srcdoc is
// same-origin, which is what lets the probe count the rows that actually reach the paper.
const previewState = `(() => {
  const surface = document.querySelector("[data-scenario-preview]");
  if (!surface) return null;
  const frame = surface.querySelector("[data-scenario-preview-frame]");
  let doc = null;
  try { doc = frame ? frame.contentDocument : null; } catch { doc = null; }
  const styleText = doc ? [...doc.querySelectorAll("style")].map((el) => el.textContent || "").join("\\n") : "";
  return {
    title: surface.getAttribute("aria-label"),
    file: surface.getAttribute("data-report-file"),
    scale: (surface.querySelector("[data-scenario-preview-scale]")?.textContent || "").trim(),
    note: (surface.querySelector(".cp-scenario-preview-note")?.textContent || "").trim(),
    transform: (frame ? frame.getAttribute("style") : "").replace(/\\s+/g, " ").trim(),
    styleText: styleText.replace(/\\s+/g, " ").trim(),
    contract: doc && doc.querySelector("[data-report-contract]") ? doc.querySelector("[data-report-contract]").getAttribute("data-report-contract") : null,
    titleTag: doc ? doc.title : null,
    dir: doc && doc.documentElement ? doc.documentElement.getAttribute("dir") : null,
    bands: doc ? [...doc.querySelectorAll("[data-band]")].map((section) => ({
      key: section.getAttribute("data-band"),
      collapsed: section.getAttribute("data-collapsed") === "true",
      rows: section.querySelectorAll("[data-scenario-row]").length,
      note: (section.querySelector(".cp-report-collapsed")?.textContent || "").replace(/\\s+/g, " ").trim(),
    })) : [],
    printedRows: doc ? doc.querySelectorAll("[data-scenario-row]").length : 0,
    mergeMarks: doc ? [...doc.querySelectorAll(".cp-report-merge")].filter((cell) => (cell.textContent || "").trim()).length : 0,
    notApplied: doc ? doc.querySelectorAll(".cp-report-not-applied").length : 0,
    summary: (doc && doc.querySelector(".cp-report-summary") ? doc.querySelector(".cp-report-summary").textContent : "").replace(/\\s+/g, " ").trim(),
  };
})()`;

/** Clicks one of the dialog's own controls and reads the whole grid back. */
async function clickDialogAction(page, action) {
  const clicked = await page.evaluate(`(() => {
    const button = document.querySelector('[data-scenario-merge-dialog] [data-scenario-action="${action}"]');
    if (!button || button.disabled) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, `${action} was not clickable`);
  await sleep(350);
  return page.evaluate(dialogState);
}

/** Clicks one command of the Display menu, which is the surface Help p.113 names. */
async function runDisplayCommand(page, command) {
  const clicked = await page.evaluate(`(() => {
    const item = document.querySelector('[data-scenario-merge-dialog] [data-scenario-display-item="${command}"]');
    if (!item || item.disabled) return false;
    item.click();
    return true;
  })()`);
  assert(clicked, `the Display command ${command} is missing or disabled`);
  await sleep(350);
  return page.evaluate(dialogState);
}

/** Opens Preview Changes the way the register does: the row's own context menu. */
async function openMergeDialog(page, projectId) {
  await closeMenu(page);
  await openRowMenu(page, projectId);
  await clickMenuItem(page, "scenario.preview-changes");
  let opened = null;
  for (let attempt = 0; attempt < 40 && !opened; attempt += 1) {
    await sleep(250);
    const read = await page.evaluate(dialogState);
    if (read && read.open) opened = read;
  }
  assert(opened, `the merge dialog never opened for ${projectId}`);
  await sleep(250);
  return page.evaluate(dialogState);
}

async function main() {
  let managed = null;
  let url = baseUrl?.replace(/\/$/, "") ?? null;
  let threw = null;
  let report = null;
  try {
    const worktree = appsWebWorktreeStatus();
    appsWebStatusAtCapture = worktree.product;
    appsWebLockfileChurn = worktree.lockfile;
    if (url) {
      await waitForHttp(`${url}/preview/health`, 30000);
    } else {
      log("Starting an isolated preview runtime (temporary SQLite, random port)");
      managed = await startManagedRuntime();
      url = managed.baseUrl;
    }
    log(`Preview runtime: ${url}`);
    const health = await waitForHttp(`${url}/preview/health`, 15000);
    assert(health.status === "ok", "preview health status");

    const chrome = await launchChrome();
    const page = new Page(chrome.cdp);
    await page.initialize();
    page.cdp.on("Runtime.exceptionThrown", (params) => {
      exceptions.push(params.exceptionDetails?.exception?.description ?? params.exceptionDetails?.text ?? "unknown exception");
    });
    page.cdp.on("Runtime.consoleAPICalled", (params) => {
      if (params.type !== "error") return;
      consoleErrors.push((params.args ?? []).map((arg) => arg.value ?? arg.description ?? arg.type).join(" "));
    });
    page.cdp.on("Network.responseReceived", (params) => {
      const target = params.response?.url ?? "";
      if (target.includes("/api/") && params.response.status >= 400) {
        apiFailures.push({ status: params.response.status, url: target });
      }
    });

    report = {
      contract: "cubi-scenario-register-mount.v9",
      baseUrl: url,
      gitHead: gitHead(),
      testedCodeSha,
      appsWebStatusAtCapture,
      appsWebLockfileChurn,
      capturedAt: new Date().toISOString(),
      // v2 adds S7's staged shared reference fixture: the project row and its
      // cubi_reference_project registry row are written into this runtime's own
      // temporary database through the product's store and SQLite journal.
      // v3 adds S4b, which drives the dialog's own controls — Select/Clear All, the
      // per-activity Merge mark, the group-by switch, the Display select and the
      // Merge-enabled invariant — through the real page, not only the unit tests.
      // v7 adds S13 and S14 for SC-11: the Display menu's seven commands over the grid,
      // the band node rows that carry aria-expanded and hide their detail lines, the
      // clipboard text the copy command writes, the match set find builds, and the
      // print-preview document — its @page rule, collapsed-node note, merge marks,
      // magnification and HTML output — read from inside the report document itself.
      // Grid-row probes are narrowed to tr[data-scenario-row] at the same time, because a
      // band node is a row of the grid but not a difference line.
      // v8 adds S17, the page half SC-13 owed its own row: the register's Source Project column
      // read from a live create with no reload, the same cell matched against both routes that
      // answer it, and the read-only clause tested by trying to edit the cell rather than by
      // trusting it. It is also the first scenario that can only pass if the column's async
      // repaint reaches the register that asked for it (DEC-015).
      // v9 re-states the two row-menu legs on the contract SC-41 shipped: Help p.24's Delete rides
      // after the scenario entry on every row shape, so S1 witnesses Create Reflection + Delete on
      // the source row and S3 witnesses Compare + Preview Changes + Delete on the reflection row.
      // Nothing was relaxed to reach that: both legs name every command, its text and its state,
      // and the swap protection between the two menus is now stronger than the bare length rule it
      // replaced. The leg that first measured it is booked in docs/audit/fix-log-scenario.md.
      fixtures: {
        sharedReference: { script: "apps/web/e2e/stage-shared-reference.py", projectId: SHARED_PROJECT },
      },
      scenarios,
      screenshots,
      exceptions,
      consoleErrors,
      apiFailures,
    };

    const seededIds = ["preview-rps-01", "preview-nse-02", "CUBI-REF-001", "CUBI-REF-002", "CUBI-REF-003"];
    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await sleep(400);

    await page.navigate(`${url}/preview/login?next=%2Fapp%3Fview%3Dlive`, "form", "login");
    await page.evaluate(`(() => {
      const button = document.querySelector('form.persona button[value="admin"]');
      if (!button) return false;
      button.click();
      return true;
    })()`);
    await openRegister(page);
    const before = await page.evaluate(registerState);
    assert(before.rows.some((row) => row.id === "preview-rps-01"), "source project row preview-rps-01 in the register");

    await scenario("S1", "a normal project row's context menu offers Create Reflection beside p.24's Delete", async () => {
      const menu = await openRowMenu(page, "preview-rps-01");
      assert(menu?.label === "Project", `menu aria-label is Project, got ${menu?.label}`);
      // SC-41 put Help p.24's Delete on the register's rows, and `projectRowMenuItems` appends it
      // after the scenario entry on every shape it returns (workspace-view.ts:3596-3655), so a normal
      // row answers two items. Both are named: the scenario half keeps the swap protection the row
      // menu always had (a what-if row's first command is Compare with Source, which S3 asserts),
      // and the delete half is witnessed as the enabled command it is on a personal row - S7 holds
      // the read-only shape where the same item arrives disabled with p.24's reason.
      assert(
        menu.items.length === 2
        && menu.items[0].command === "scenario.create-reflection"
        && menu.items[0].text === "Create Reflection"
        && menu.items[0].disabled === false
        && menu.items[1].command === "project.delete"
        && menu.items[1].text === "Delete"
        && menu.items[1].disabled === false
        && menu.items[1].reason === null,
        `unexpected menu items: ${JSON.stringify(menu.items)}`,
      );
      await capture(page, "s1-source-row-menu");
      await closeMenu(page);
      return { items: menu.items };
    });

    let reflectionId = null;
    await scenario("S2", "Create Reflection copies the source and the register shows the What-If row", async () => {
      await openRowMenu(page, "preview-rps-01");
      await clickCreateReflection(page);
      await page.waitFor(
        `Boolean(document.querySelector('[data-scenario-operation-notice][data-state="ok"]'))`,
        "register operation notice",
        20000,
      );
      await sleep(900);
      const after = await page.evaluate(registerState);
      assert(after.notice?.text.startsWith("Reflection created"), `notice text: ${after.notice?.text}`);
      const newRow = after.rows.find((row) => !seededIds.includes(row.id) && row.id !== "preview-rps-01");
      assert(newRow, `no new register row appeared; rows=${JSON.stringify(after.rows.map((row) => row.id))}`);
      assert(after.statusIndex >= 0, `the register exposes no Status header to find the cell in: ${JSON.stringify(after.headers)}`);
      const statusCell = newRow.status ?? "";
      assert(statusCell.includes("What-If"), `new row ${newRow.id} status cell: ${statusCell}`);
      assert(after.rows.length === before.rows.length + 1, `register grew by exactly one row: ${before.rows.length} -> ${after.rows.length}`);
      reflectionId = newRow.id;
      await capture(page, "s2-reflection-in-register");
      return { notice: after.notice, reflectionId, statusCell };
    });

    const edit = await scenario("S2b", "the reflection's activity is edited over the real PATCH route so it differs from the source", async () => {
      // A freshly copied reflection is identical to its source, so an honest
      // preview refuses with NOTHING_TO_MERGE (409). The journey's difference
      // is made by a real schedule edit through the same PATCH endpoint the
      // workspace's activity editor uses, on the same session.
      const edit = await page.evaluate(`(async () => {
        const list = await fetch("/api/projects/${JSON.stringify(reflectionId).slice(1, -1)}/p6/activities").then((r) => r.json());
        const items = (list.activities ?? []).map((item) => item.activity).filter(Boolean);
        items.sort((a, b) => String(a.activity_id).localeCompare(String(b.activity_id)));
        const activity = items[0];
        if (!activity) return { ok: false, reason: "no activities on the reflection" };
        const response = await fetch(
          "/api/projects/" + encodeURIComponent(${JSON.stringify(reflectionId)}) + "/p6/activities/" + encodeURIComponent(activity.activity_id),
          {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              contract_version: "p6-activity-master-api.v1",
              expected_revision: activity.record_revision,
              name: activity.name,
              duration_value: 8,
              duration_unit: activity.duration_unit ?? "d",
              wbs_id: activity.wbs_id,
              duration_type: activity.duration_type ?? "fixed",
              cost_account_id: activity.cost_account_id ?? null,
            }),
          },
        );
        const body = await response.json().catch(() => ({}));
        return { ok: response.status === 200 || response.status === 201, status: response.status, body, id: activity.activity_id, before: activity.duration_value };
      })()`, { awaitPromise: true });
      assert(edit.ok, `reflection activity PATCH failed: ${JSON.stringify(edit)}`);
      return { activityId: edit.id, durationBefore: edit.before, durationAfter: 8 };
    });

    await scenario("S3", "the What-If row's context menu offers Preview Changes to Project", async () => {
      const menu = await openRowMenu(page, reflectionId);
      // A reflection row carries the two scenario commands the mount knows — Compare with
      // Source (CUBI-003) and Preview Changes to Project — plus p.24's Delete, which rides on
      // every row shape (workspace-view.ts:3629-3633). The source row's first command is Create
      // Reflection, which S1 asserts, so the two menus still cannot be swapped by accident.
      assert(
        menu.items.length === 3
        && menu.items.every((entry) => entry.disabled === false && entry.reason === null)
        && menu.items[0].command === "scenario.compare-with-source"
        && menu.items[0].text === "Compare with Source"
        && menu.items[1].command === "scenario.preview-changes"
        && menu.items[1].text === "Preview Changes to Project"
        && menu.items[2].command === "project.delete"
        && menu.items[2].text === "Delete",
        `unexpected reflection menu items: ${JSON.stringify(menu.items)}`,
      );
      await capture(page, "s3-reflection-row-menu");
      return { items: menu.items };
    });

    const dialog = await scenario("S4", "Preview Changes opens the merge dialog over the server grid", async () => {
      await clickMenuItem(page, "scenario.preview-changes");
      await page.waitFor(
        `Boolean(document.querySelector("[data-scenario-merge-dialog][open]"))`,
        "merge dialog",
        20000,
      );
      await sleep(700);
      const state = await page.evaluate(dialogState);
      assert(state.open, "dialog reported open");
      assert(state.heading === "Preview Changes to Project", `heading: ${state.heading}`);
      assert(state.parties.includes(reflectionId) && state.parties.includes("preview-rps-01"), `parties: ${state.parties}`);
      const checkedGroup = state.groupBy.find((radio) => radio.checked);
      assert(checkedGroup?.value === "activity", `default group-by: ${checkedGroup?.value}`);
      assert(state.gridEmpty === false, "the grid must not show the empty state");
      assert(state.gridRows.length >= 1, `grid rendered ${state.gridRows.length} difference rows`);
      const differenceRow = state.gridRows[0];
      assert(differenceRow[1]?.length > 0, `difference row field cell: ${JSON.stringify(differenceRow)}`);
      assert(differenceRow[2] !== differenceRow[3], `before/after must differ: ${JSON.stringify(differenceRow)}`);
      assert(state.xer.present === true && state.xer.disabled === false && state.xer.label.includes(".xer"), `xer backup check box: ${JSON.stringify(state.xer)}`);
      const deleteRadio = state.afterMerging.find((radio) => radio.value === "delete");
      const replaceRadio = state.afterMerging.find((radio) => radio.value === "replace");
      const keepRadio = state.afterMerging.find((radio) => radio.value === "keep");
      assert(!deleteRadio?.disabled && !replaceRadio?.disabled && keepRadio?.checked === true && !keepRadio?.disabled,
        `after-merging radios: ${JSON.stringify(state.afterMerging)}`);
      await capture(page, "s4-merge-dialog");
      return { merge: state.merge, gridRowCount: state.gridRows.length - 1, xer: state.xer };
    });

    await scenario("S4b", "the dialog's controls behave in the browser: Select/Clear All, the per-activity mark, the group-by switch", async () => {
      // The dialog's state machine is unit-tested; this is the same machine driven
      // through the real page, because the acceptance gate for this line is a
      // browser witness and not a test count (DEC-011's remaining half).
      const read = () => page.evaluate(dialogState);
      const clickAction = async (action) => {
        const clicked = await page.evaluate(`(() => {
          const button = document.querySelector('[data-scenario-merge-dialog] [data-scenario-action="${action}"]');
          if (!button || button.disabled) return false;
          button.click();
          return true;
        })()`);
        assert(clicked, `${action} was not clickable`);
        await sleep(400);
        return read();
      };
      const toggleMark = async (activityId) => {
        const toggled = await page.evaluate(`(() => {
          const input = document.querySelector('[data-scenario-merge-dialog] [data-scenario-mark=${JSON.stringify(activityId)}]');
          if (!input || input.disabled) return false;
          input.click();
          return true;
        })()`);
        assert(toggled, `mark for ${activityId} was not clickable`);
        await sleep(400);
        return read();
      };
      const setGroupBy = async (value) => {
        const switched = await page.evaluate(`(() => {
          const input = document.querySelector('[data-scenario-merge-dialog] input[name="group-by"][value="${value}"]');
          if (!input || input.disabled) return false;
          input.click();
          return true;
        })()`);
        assert(switched, `group-by ${value} was not selectable`);
        await sleep(400);
        return read();
      };

      const initial = await read();
      assert(initial.marks.length >= 1, `the grid carries no Merge checkboxes: ${JSON.stringify(initial.marks)}`);
      assert(initial.marks.every((mark) => mark.checked && !mark.disabled),
        `Help p.22 marks every mergeable activity by default: ${JSON.stringify(initial.marks)}`);
      assert(initial.merge.disabled === false, "Merge Changes must be enabled while activities are marked");
      assert(initial.actions.selectAll.disabled === false && initial.actions.clearAll.disabled === false,
        `Select/Clear All availability: ${JSON.stringify(initial.actions)}`);
      assert(initial.actions.selectAll.text === "Select All" && initial.actions.clearAll.text === "Clear All",
        `grid action labels: ${JSON.stringify(initial.actions)}`);
      // Help p.113 renders the pair as “Display: Reflection Differences: Displays a menu
      // that permits you to perform the following operations: copy, select all, find, find
      // next, print preview.” — the span carries the sentence's colon, the select's
      // accessible name is the bare label.
      assert(initial.display.label === "Display:" && initial.display.aria === "Display"
        && initial.display.value === "Reflection Differences",
        `Display menu: ${JSON.stringify(initial.display)}`);
      assert(initial.display.options.length === 1 && initial.display.options[0] === "Reflection Differences",
        `Display options: ${JSON.stringify(initial.display.options)}`);

      const cleared = await clickAction("clear-all");
      assert(cleared.marks.every((mark) => !mark.checked), `Clear All left marks checked: ${JSON.stringify(cleared.marks)}`);
      assert(cleared.merge.disabled === true,
        "Merge Changes must go disabled while nothing is marked, mirroring the server's SCENARIO_SELECTION_EMPTY");

      const selected = await clickAction("select-all");
      assert(selected.marks.every((mark) => mark.checked), `Select All did not re-mark every activity: ${JSON.stringify(selected.marks)}`);
      assert(selected.merge.disabled === false, "Merge Changes must return once something is marked");

      const target = initial.marks[0].activityId;
      const unmarked = await toggleMark(target);
      assert(unmarked.marks.find((mark) => mark.activityId === target)?.checked === false,
        `the individual mark for ${target} stayed checked: ${JSON.stringify(unmarked.marks)}`);
      assert(unmarked.merge.disabled === (unmarked.marks.every((mark) => !mark.checked)),
        `Merge enabled/disabled must follow the mark set exactly: ${JSON.stringify(unmarked.marks)} / ${JSON.stringify(unmarked.merge)}`);
      const remarked = await toggleMark(target);
      assert(remarked.marks.every((mark) => mark.checked) && remarked.merge.disabled === false,
        `re-marking ${target} did not restore the default: ${JSON.stringify(remarked.marks)}`);

      const byActivity = await read();
      const bySubject = await setGroupBy("subject_area");
      assert(bySubject.groupBy.find((radio) => radio.value === "subject_area")?.checked === true,
        `the subject-area radio did not take: ${JSON.stringify(bySubject.groupBy)}`);
      assert(bySubject.gridKeys[0] && bySubject.gridKeys[0] !== byActivity.gridKeys[0],
        `grouping did not change the grid keys: ${JSON.stringify(byActivity.gridKeys)} -> ${JSON.stringify(bySubject.gridKeys)}`);
      // Regrouping is a presentation change: the draft is keyed by activity, so the
      // same marks must survive it.
      assert(JSON.stringify(bySubject.marks) === JSON.stringify(byActivity.marks),
        `the marks changed when the grouping changed: ${JSON.stringify(byActivity.marks)} -> ${JSON.stringify(bySubject.marks)}`);
      const backToActivity = await setGroupBy("activity");
      assert(JSON.stringify(backToActivity.gridKeys) === JSON.stringify(byActivity.gridKeys),
        `switching back did not restore the activity grouping: ${JSON.stringify(backToActivity.gridKeys)}`);
      assert(backToActivity.marks.every((mark) => mark.checked) && backToActivity.merge.disabled === false,
        "the dialog must end where S5 needs it: everything marked, Merge enabled");
      await capture(page, "s4b-dialog-controls");
      return {
        marks: initial.marks,
        afterClearAll: cleared.marks.map((mark) => mark.checked),
        afterToggle: unmarked.marks.map((mark) => mark.checked),
        mergeDisabledWhenEmpty: cleared.merge.disabled,
        gridKeys: { activity: byActivity.gridKeys, subjectArea: bySubject.gridKeys },
        display: initial.display,
      };
    });

    let s5painted = null;
    let s5apply = null;
    let s5applyVia = null;
    let s5captureState = null;
    await scenario("S5", "Merge Changes applies the marked changes to the source project", async () => {
      assert(!dialog.merge.disabled, `Merge Changes unexpectedly disabled (canWrite=false): ${JSON.stringify(dialog.merge)}`);
      // SC-18's witness needs the apply's own answer and the painted notice of the same moment, so the
      // capture goes on before the click and the read happens as soon as the dialog is gone. Two doors, both
      // opened before the click: the page's own `fetch`, and the DevTools network stack behind it.
      await installMergeCapture(page);
      const net = observeMergeApply(page);
      await page.evaluate(`(() => {
        document.querySelector("[data-scenario-merge-dialog] [data-scenario-merge]")?.click();
        return true;
      })()`);
      // scenario-merge-dialog.ts closes and unmounts the dialog on a successful
      // apply and leaves it open with the refusal code in [data-scenario-notice]
      // otherwise; wait for either real ending instead of a fixed sleep.
      const ending = await page.evaluate(`(async () => {
        const deadline = Date.now() + 20000;
        while (Date.now() < deadline) {
          const dialog = document.querySelector("[data-scenario-merge-dialog]");
          if (!dialog || !dialog.open) return { applied: true, notice: null };
          const notice = dialog.querySelector("[data-scenario-notice]")?.textContent?.trim() ?? "";
          // "Merging changes…" is the in-flight status, not an ending.
          if (notice && notice !== "Merging changes…") return { applied: false, notice };
          await new Promise((resolve) => setTimeout(resolve, 250));
        }
        return { applied: null, notice: null };
      })()`, { awaitPromise: true });
      assert(ending.applied === true, `the merge dialog neither applied nor refused: ${JSON.stringify(ending)}`);
      // The apply must be real: the source project now carries the reflection's
      // edited duration, witnessed over the same API the workspace reads, and
      // the reflection's merge log records the apply.
      const witness = await page.evaluate(`(async () => {
        const list = await fetch("/api/projects/preview-rps-01/p6/activities").then((r) => r.json());
        const items = (list.activities ?? []).map((item) => item.activity).filter(Boolean);
        const activity = items.find((item) => item.activity_id === ${JSON.stringify(edit.activityId)});
        const history = await fetch("/api/projects/" + encodeURIComponent(${JSON.stringify(reflectionId)}) + "/scenario/merge/history").then((r) => r.json());
        return { duration: activity?.duration_value ?? null, history };
      })()`, { awaitPromise: true });
      // The API answers duration_value as a string; compare in string space.
      assert(String(witness.duration) === "8", `source activity ${edit.activityId} duration after merge: ${JSON.stringify(witness.duration)} (expected 8)`);
      const applied = (witness.history.merges ?? []).filter((entry) => entry.outcome === "applied");
      assert(applied.length >= 1, `merge history records no applied entry: ${JSON.stringify(witness.history)}`);
      // The notice exists only between the apply and the next register repaint, so it is read here and
      // judged in S5b; reading it later would judge a DOM state the product never showed anyone.
      s5painted = await readPaintedNotice(page);
      const captured = await page.evaluate(`(() => (window.__sch18Merge || []).slice())()`);
      const captureState = await mergeCaptureState(page);
      s5captureState = captureState;
      // Selected by the reflection this scenario merged, not by position: the array is cumulative, and the
      // Persian leg appends its own apply to the same page later in the run.
      const pageRow = captured.filter((row) => decodeURIComponent(String(row.url ?? "")).includes(reflectionId)).pop() ?? null;
      // When the page door answered, the network door is still given a short grace period: the two are meant to
      // see one request, and a cross-check needs both.
      const cdpRow = await waitForNetworkMergeRow(net, pageRow ? 1500 : 8000);
      net.detach();
      s5apply = pageRow ?? cdpRow ?? null;
      s5applyVia = pageRow && cdpRow ? "both" : pageRow ? "page" : cdpRow ? "cdp" : null;
      if (pageRow && cdpRow) {
        assert(pageRow.status === cdpRow.status,
          `the capture doors disagree on the apply status: ${JSON.stringify({ page: pageRow.status, cdp: cdpRow.status })}`);
        assert(JSON.stringify(pageRow.body?.next_action_keys ?? null) === JSON.stringify(cdpRow.body?.next_action_keys ?? null),
          `the capture doors disagree on next_action_keys: ${JSON.stringify({
            page: pageRow.body?.next_action_keys ?? null, cdp: cdpRow.body?.next_action_keys ?? null })}`);
      }
      await closeMenu(page);
      await capture(page, "s5-merge-outcome");
      return { dialogApplied: true, sourceDuration: witness.duration, appliedMerges: applied.length,
        painted: s5painted, applyStatus: s5apply ? s5apply.status : null, applyVia: s5applyVia,
        captureState, cdpRows: net.rows.map((row) => ({ url: row.url, status: row.status,
          hasBody: Boolean(row.body) && typeof row.body === "object", bodyError: row.bodyError ?? null })) };
    });

    // Help p.23: “We suggest opening and scheduling the source project after merging changes into it.”
    await scenario("S5b", "the applied merge paints the post-merge instruction on the register, in English", async () => {
      assert(s5painted, "S5 never read the painted notice");
      assert(s5apply && s5apply.status === 200,
        `no 200 apply answer on either door: ${JSON.stringify({ s5apply, via: s5applyVia, state: s5captureState })}`);
      const answer = s5apply.body ?? {};
      // The service, not the page, decides which instructions apply — and p.23's (“We suggest opening and scheduling the source project after merging changes into it.”) is the one this unit exists for.
      const keys = answer.next_action_keys ?? [];
      assert(keys.includes("open_and_schedule_source"), `the apply answer carries no p.23 instruction id (“We suggest opening and scheduling the source project after merging changes into it.”): ${JSON.stringify(keys)}`);
      assert((answer.next_actions ?? []).length === keys.length,
        `ids and sentences differ in length: ${JSON.stringify(answer.next_actions)} / ${JSON.stringify(keys)}`);
      assert(!(answer.next_actions ?? []).some((s) => /p\.22/.test(s)),
        `a served instruction still cites p.22 (“By default, if there are any activities with changes, all activity check boxes will be marked.”): ${JSON.stringify(answer.next_actions)}`);
      assert(s5painted.nodes === 1, `the register paints ${s5painted.nodes} operation notices`);
      assert(s5painted.state === "ok" && s5painted.role === "status",
        `notice state/role: ${JSON.stringify({ state: s5painted.state, role: s5painted.role })}`);
      assert(s5painted.tag === "p" && s5painted.insideRegister,
        `the notice is not the paragraph inside the register: ${JSON.stringify(s5painted)}`);
      const expected = expectedMergeNotice("en", answer);
      assert(s5painted.text === expected,
        `the painted sentence differs from the client's own line:\n  painted:  ${s5painted.text}\n  expected: ${expected}`);
      assert(s5painted.text.includes(NEXT_ACTION_SENTENCES.en.open_and_schedule_source),
        "p.23's instruction (“We suggest opening and scheduling the source project after merging changes into it.”) is absent from the painted notice");
      assert(/Merge applied: \d+ record operations written to preview-rps-01\./.test(s5painted.text),
        `the notice does not lead with the applied answer: ${s5painted.text}`);
      // The same rule as S16: the interface localizes from the id, so the painted line is the client's
      // sentence, never the served journalled one with its Help citation (scenario_merge.py:2013-2021).
      assert(!/G57535-02|Open and schedule the source project/.test(s5painted.text),
        `the notice pasted the served sentence instead of the client's own line: ${s5painted.text}`);
      // Durability, not just a moment. The window of 05:48:20.890Z proved the apply was real (source duration
      // 8, an `applied` entry in the merge history) and still could not read the notice: the source re-read the
      // apply triggers ends in `renderApp`, which rebuilds the shell (main.ts:2151) and unmounts the paragraph
      // `onMerged` had just painted. An operator who looks away for a second must still be able to finish
      // reading p.23's instruction (“We suggest opening and scheduling the source project after merging changes into it.”), so the witness reads it again once the repaint has had time to land.
      await sleep(2500);
      const again = await page.evaluate(`(() => {
        const nodes = [...document.querySelectorAll("[data-scenario-operation-notice]")];
        const node = nodes[0] ?? null;
        const register = document.querySelector("[data-project-register]");
        return {
          nodes: nodes.length,
          connected: Boolean(node && node.isConnected),
          insideRegister: Boolean(node && register && register.contains(node)),
          state: node ? (node.dataset.state ?? null) : null,
          text: node ? (node.textContent || "").trim() : "",
        };
      })()`);
      assert(again.nodes === 1 && again.connected && again.insideRegister && again.state === "ok",
        `the post-merge notice did not survive the source refresh the apply caused: ${JSON.stringify(again)}`);
      assert(again.text === expected,
        `the notice changed after the repaint:\n  before: ${s5painted.text}\n  after:  ${again.text}`);
      await capture(page, "s5b-post-merge-notice-en");
      return {
        keys,
        operations: answer.counts?.operations ?? null,
        painted: s5painted,
        durable: again,
        applyVia: s5applyVia,
        captureState: s5captureState,
        expected,
        equal: s5painted.text === expected,
        durableEqual: again.text === expected,
      };
    });

    const s8 = await scenario("S8", "the Prior-to-merging baseline box leaves a real baseline in the source project", async () => {
      // DEC-008 lets one reflection merge once, and S5 has already merged the first,
      // so the baseline journey needs its own reflection and its own difference.
      await openRowMenu(page, "preview-rps-01");
      await clickCreateReflection(page);
      let secondId = null;
      for (let attempt = 0; attempt < 24 && !secondId; attempt += 1) {
        await sleep(500);
        const ids = (await page.evaluate(registerState)).rows.map((row) => row.id);
        secondId = ids.find((id) => !seededIds.includes(id) && id !== "preview-rps-01" && id !== reflectionId) ?? null;
      }
      assert(secondId, "no second reflection row appeared in the register");

      let staged = null;
      if (!managed?.database) {
        // Staging writes a cost row into the runtime's SQLite database, which only exists
        // when this probe owns the runtime it started.
        return { __skipped: "CUBI_PREVIEW_URL points at a runtime this probe does not own, so no cost row could be staged" };
      }
      staged = stageCostCurrency(managed.database);
      assert(staged.detected_currencies.length === 1 && staged.detected_currencies[0] === "USD",
        `the staged cost row must leave exactly one currency for the capture: ${JSON.stringify(staged)}`);

      const edited = await page.evaluate(`(async () => {
        const reflection = ${JSON.stringify(secondId)};
        const list = await fetch("/api/projects/" + encodeURIComponent(reflection) + "/p6/activities").then((r) => r.json());
        const items = (list.activities ?? []).map((item) => item.activity).filter(Boolean);
        items.sort((a, b) => String(a.activity_id).localeCompare(String(b.activity_id)));
        const activity = items[0];
        if (!activity) return { ok: false, reason: "no activities on the reflection" };
        const response = await fetch(
          "/api/projects/" + encodeURIComponent(reflection) + "/p6/activities/" + encodeURIComponent(activity.activity_id),
          {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              contract_version: "p6-activity-master-api.v1",
              expected_revision: activity.record_revision,
              name: activity.name,
              duration_value: 12,
              duration_unit: activity.duration_unit ?? "d",
              wbs_id: activity.wbs_id,
              duration_type: activity.duration_type ?? "fixed",
              cost_account_id: activity.cost_account_id ?? null,
            }),
          },
        );
        return { ok: response.status === 200 || response.status === 201, status: response.status, activityId: activity.activity_id };
      })()`, { awaitPromise: true });
      assert(edited.ok, `second reflection activity PATCH failed: ${JSON.stringify(edited)}`);

      // The capture reads its currency from the project's own cost rows and refuses
      // BASELINE_CAPTURE_CURRENCY_REQUIRED when there are none (p6_baseline_capture's documented
      // rule, mirrored by tests/test_scenario_http_routes.py). The dialog renders no currency
      // field — setBaselineCurrency is reached only by the unit tests — so the witness stages the
      // cost row itself, through the product's assignment repository, in the runtime's own
      // temporary database.
      const before = await page.evaluate(`(async () => {
        const response = await fetch("/api/projects/preview-rps-01/p6/baselines");
        const body = await response.json().catch(() => ({}));
        return { status: response.status, names: (body.baselines ?? []).map((entry) => entry.baseline?.name ?? null) };
      })()`, { awaitPromise: true });
      assert(before.status === 200, `the source's baseline list could not be read: ${JSON.stringify(before)}`);

      await openRowMenu(page, secondId);
      await clickMenuItem(page, "scenario.preview-changes");
      await page.waitFor(
        `Boolean(document.querySelector("[data-scenario-merge-dialog][open]"))`,
        "baseline merge dialog",
        20000,
      );
      await sleep(700);
      const opened = await page.evaluate(dialogState);
      // Help p.22: the box is offered, unticked, and the naming rule is stated.
      assert(opened.baseline.checked === false && opened.baseline.disabled === false,
        `the baseline box must arrive unticked and usable: ${JSON.stringify(opened.baseline)}`);
      assert(opened.baseline.label === "Create a copy of the source project as a baseline",
        `baseline option label: ${JSON.stringify(opened.baseline.label)}`);
      assert(opened.baseline.note.includes("next available -B number"),
        `baseline naming note: ${JSON.stringify(opened.baseline.note)}`);

      const ticked = await page.evaluate(`(() => {
        const box = document.querySelector("[data-scenario-merge-dialog] [data-scenario-baseline-copy]");
        if (!box) return null;
        box.click();
        return box.checked;
      })()`);
      assert(ticked === true, `the baseline check box did not take the click: ${JSON.stringify(ticked)}`);
      await sleep(300);
      const shown = await page.evaluate(dialogState);
      assert(shown.baseline.checked === true, "the tick must survive the dialog's own re-render");
      await capture(page, "s8-baseline-box-ticked");

      const ending = await page.evaluate(`(async () => {
        document.querySelector("[data-scenario-merge-dialog] [data-scenario-merge]")?.click();
        const deadline = Date.now() + 30000;
        while (Date.now() < deadline) {
          const dialog = document.querySelector("[data-scenario-merge-dialog]");
          if (!dialog || !dialog.open) return { applied: true, notice: null };
          const notice = dialog.querySelector("[data-scenario-notice]")?.textContent?.trim() ?? "";
          if (notice && notice !== "Merging changes…") return { applied: false, notice };
          await new Promise((resolve) => setTimeout(resolve, 250));
        }
        return { applied: null, notice: null };
      })()`, { awaitPromise: true });
      assert(ending.applied === true,
        `the baseline-bearing merge neither applied nor refused: ${JSON.stringify(ending)}`);

      const after = await page.evaluate(`(async () => {
        const response = await fetch("/api/projects/preview-rps-01/p6/baselines");
        const body = await response.json().catch(() => ({}));
        return { status: response.status, baselines: body.baselines ?? [] };
      })()`, { awaitPromise: true });
      assert(after.status === 200, `baselines read failed: ${JSON.stringify(after)}`);
      const names = after.baselines.map((entry) => entry.baseline?.name ?? null);
      const created = after.baselines
        .map((entry) => entry.baseline)
        .find((baseline) => baseline && !before.names.includes(baseline.name));
      // What the box promises is the product's: a baseline in the source project,
      // named after it with the next -B number, noting the reflection it guards.
      assert(created, `the apply created no readable baseline: before=${JSON.stringify(before.names)} after=${JSON.stringify(names)}`);
      assert(/ - B\d+$/.test(String(created.name)), `baseline name is not "<project> - Bx": ${JSON.stringify(created)}`);
      assert(/^B\d+(\.\d+)?$/.test(String(created.baseline_id)), `baseline id: ${JSON.stringify(created.baseline_id)}`);
      assert(created.baseline_type === "USER_SELECTED", `baseline type: ${JSON.stringify(created.baseline_type)}`);
      assert(String(created.notes ?? "").includes(secondId) && String(created.notes ?? "").includes("p.22"),
        `the baseline must name the reflection it was taken for: ${JSON.stringify(created.notes)}`);
      return { secondId, staged, baseline: created, editedActivityId: edited.activityId, namesBefore: before.names, namesAfter: names };
    });

    // SC-36 — Help G57535-02 p.20 of 61 (corpus 15418-15424) forks Create Reflection on one fact:
    // "If the project does not contain any baselines, the system responds by creating a reflection.
    // Otherwise, the system responds by displaying the Copy Baselines dialog box." Until now CUBI
    // answered the second half of that sentence only in unit tests: the register's context menu went
    // straight to the create, so an operator with baselines in the source never saw the dialog and
    // never chose. S8 is what makes this witnessable in a browser at all — it is the only step that
    // leaves a real baseline in preview-rps-01 — so the dialog scenario belongs directly after it.
    const s8b = await scenario("S8b", "the Copy Baselines dialog lists the source's baselines and OK copies the marked one", async () => {
      if (s8.skipped || !s8.baseline) {
        return { __skipped: "S8 skipped its merge on this runtime, so the source holds no baseline for the dialog to list" };
      }
      const source = "preview-rps-01";
      // Read the dialog's own source of truth over HTTP first. Every on-screen row is then compared
      // with what the route answered rather than with a name this file invents, which is the only way
      // the witness can tell "the dialog listed the project's baselines" from "the dialog listed two".
      const served = await page.evaluate(`(async () => {
        const response = await fetch("/api/projects/" + encodeURIComponent(${JSON.stringify(source)}) + "/scenario/copy-baselines");
        const body = await response.json().catch(() => ({}));
        const listed = await fetch("/api/projects/" + encodeURIComponent(${JSON.stringify(source)}) + "/p6/baselines")
          .then((r) => r.json()).catch(() => ({}));
        return {
          status: response.status,
          body,
          baselineNames: (listed.baselines ?? []).map((entry) => entry.baseline?.name ?? null),
        };
      })()`, { awaitPromise: true });
      assert(served.status === 200, `the copy-baselines read refused: ${JSON.stringify(served)}`);
      assert(served.body.kind === "scenario_copy_baselines", `answer kind: ${JSON.stringify(served.body)}`);
      assert(served.body.contract_version === "cubi-scenario-copy-baselines.v1",
        `answer contract: ${served.body.contract_version}`);
      const servedRows = new Map((served.body.baselines ?? []).map((row) => [row.baseline_id, row]));
      assert(servedRows.size === served.baselineNames.length && servedRows.size >= 1,
        `the dialog's read lists ${servedRows.size} rows against ${served.baselineNames.length} baselines: ${JSON.stringify(served.body.baselines)}`);
      assert((served.body.baselines ?? []).every((row) => served.baselineNames.includes(row.name)),
        `the read named a baseline the project's own list does not hold: ${JSON.stringify(served.body.baselines)}`);

      const beforeCancel = await page.evaluate(registerState);
      const seededRows = beforeCancel.rows.map((row) => row.id);
      await openRowMenu(page, source);
      await clickMenuItem(page, "scenario.create-reflection");
      const appeared = await page.waitFor(
        `Boolean(document.querySelector("[data-copy-baselines-dialog]"))`,
        "the Copy Baselines dialog over a source that has baselines",
        20000,
      );
      assert(appeared === true, "Create Reflection went straight to the create although the source has a baseline");
      await sleep(300);
      const opened = await page.evaluate(copyBaselinesState);
      assert(opened?.open === true, `the dialog is on the page but not open: ${JSON.stringify(opened)}`);
      // What the operator meets is a painted table, not a DOM node: one dialog hook, no dialog nested
      // inside it, and a first row with a box the eye can reach.
      assert(opened.hooks === 1 && opened.innerDialogs === 0,
        `the Copy Baselines surface is not one dialog: ${JSON.stringify({ hooks: opened.hooks, innerDialogs: opened.innerDialogs })}`);
      assert(opened.display !== "none" && opened.box?.h > 0 && opened.firstRowBox?.h > 0,
        `the table is in the DOM but not on the screen: ${JSON.stringify({ display: opened.display, box: opened.box, firstRowBox: opened.firstRowBox })}`);
      // The dialog's definition (corpus 30097-30107) names exactly these three columns and prints the first as one
      // heading: "Project Name/Baseline Name" (corpus 30099) — and no fourth control, because a baseline edit
      // belongs to the Assign Baselines dialog.
      assert(JSON.stringify(opened.headers) === JSON.stringify(["Project Name / Baseline Name", "Project Baseline", "Copy"]),
        `the dialog's columns: ${JSON.stringify(opened.headers)}`);
      assert(opened.rows.length === servedRows.size,
        `the table renders ${opened.rows.length} rows against ${servedRows.size} read rows`);
      for (const row of opened.rows) {
        const servedRow = servedRows.get(row.id);
        assert(servedRow, `the table rendered an id the read did not answer: ${row.id}`);
        assert(row.label === `${served.body.source.name} / ${servedRow.name}`,
          `first column is not "Project Name / Baseline Name": ${JSON.stringify(row.label)}`);
        // corpus 30100: "A read-only checkbox column" — read-only means it carries the state and
        // refuses the edit, which is a different claim from being absent or merely unchecked.
        assert(row.projectBaseline?.disabled === true,
          `the Project Baseline marker is editable: ${JSON.stringify(row.projectBaseline)}`);
        assert(Boolean(row.projectBaseline?.checked) === servedRow.is_project_baseline,
          `the marker disagrees with the PROJECT slot for ${row.id}: ${JSON.stringify(row.projectBaseline)}`);
        assert(row.copy && row.copy.checked === false,
          `a Copy box arrived marked, so OK would copy a baseline nobody chose: ${JSON.stringify(row.copy)}`);
      }
      assert(opened.rows.filter((row) => row.projectBaseline?.checked).length <= 1,
        "two rows carry the project-baseline marker, which the slot cannot mean");
      assert(/Assign Baselines dialog box/.test(opened.readonlyNote),
        `the read-only note does not say where the marker is edited: ${opened.readonlyNote}`);
      // The bound is the Admin Preferences number (corpus 30103-30107), and the only honest way to
      // witness that is to compare the counter with the same route's answer instead of a literal.
      const expectedCount = served.body.max_copy === null ? "" : `0 of ${served.body.max_copy} baselines marked`;
      assert(opened.count === expectedCount,
        `counter for max_copy=${JSON.stringify(served.body.max_copy)}: ${JSON.stringify(opened.count)}`);
      await capture(page, "s8b-copy-baselines-dialog");

      // p.20's OK (corpus 15422-15424) is what creates the reflection, so Cancel must leave the register
      // untouched — the
      // dialog is a question, not a write.
      const cancelled = await cancelCreateReflection(page);
      assert(cancelled.dialog === false, "Cancel left the dialog on the page");
      const afterCancel = await page.evaluate(registerState);
      assert(JSON.stringify(afterCancel.rows.map((row) => row.id)) === JSON.stringify(seededRows),
        `Cancel changed the register: ${JSON.stringify(seededRows)} -> ${JSON.stringify(afterCancel.rows.map((row) => row.id))}`);
      // The register's notice is the operator's only answer to Cancel, and the honest one is silence:
      // not "some sentence that isn't a create", which an earlier step's line would also satisfy.
      assert(afterCancel.notice?.text === beforeCancel.notice?.text,
        `Cancel rewrote the register notice: ${JSON.stringify([beforeCancel.notice, afterCancel.notice])}`);

      // Now the documented answer: mark the baseline S8 created and click OK.
      const target = opened.rows.find((row) => row.id === s8.baseline.baseline_id) ?? opened.rows[0];
      assert(target, "the baseline S8 left in the source is not listed by the dialog");
      await openRowMenu(page, source);
      const create = await clickCreateReflection(page, [target.id]);
      assert(create.fork === "dialog", `the mark-and-OK pass never met the dialog: ${JSON.stringify(create)}`);
      const markedRows = (create.dialog?.rows ?? []).filter((row) => row.copy?.checked).map((row) => row.id);
      assert(JSON.stringify(markedRows) === JSON.stringify([target.id]),
        `the table held a different mark set than was clicked: ${JSON.stringify(create.dialog?.rows)}`);
      assert(create.dialog?.count === (served.body.max_copy === null ? "" : `1 of ${served.body.max_copy} baselines marked`),
        `counter after one mark: ${JSON.stringify(create.dialog?.count)}`);
      assert(create.notice?.fork === "created" && create.notice.state === "ok",
        `OK neither created a reflection nor said why not: ${JSON.stringify(create.notice)}`);
      const afterOk = await page.evaluate(registerState);
      const reflectionId = afterOk.rows.map((row) => row.id).find((id) => !seededRows.includes(id));
      assert(reflectionId, `OK answered a create notice but left no row: ${JSON.stringify(afterOk.rows.map((row) => row.id))}`);
      // "The system responds by creating a reflection" is only proven by what the reflection holds:
      // the marked baseline, and no baseline nobody marked.
      const copied = await page.evaluate(`(async () => {
        const response = await fetch("/api/projects/" + encodeURIComponent(${JSON.stringify(reflectionId)}) + "/p6/baselines");
        const body = await response.json().catch(() => ({}));
        return { status: response.status, names: (body.baselines ?? []).map((entry) => entry.baseline?.name ?? null) };
      })()`, { awaitPromise: true });
      assert(copied.status === 200, `the reflection's baseline read refused: ${JSON.stringify(copied)}`);
      const targetName = servedRows.get(target.id).name;
      assert(copied.names.length === 1 && copied.names[0] === targetName,
        `OK copied ${JSON.stringify(copied.names)} for a single mark of ${JSON.stringify(targetName)}`);
      const sourceAfter = await page.evaluate(`(async () => {
        const body = await fetch("/api/projects/" + encodeURIComponent(${JSON.stringify(source)}) + "/p6/baselines").then((r) => r.json()).catch(() => ({}));
        return (body.baselines ?? []).map((entry) => entry.baseline?.name ?? null);
      })()`, { awaitPromise: true });
      assert(JSON.stringify(sourceAfter) === JSON.stringify(served.baselineNames),
        `the copy took baselines out of the source: ${JSON.stringify(served.baselineNames)} -> ${JSON.stringify(sourceAfter)}`);
      return {
        columns: opened.headers,
        rows: opened.rows,
        maxCopy: served.body.max_copy,
        counter: opened.count,
        readonlyNote: opened.readonlyNote,
        cancelNotice: afterCancel.notice?.text ?? null,
        markedBaselineId: target.id,
        markedName: targetName,
        reflectionId,
        copiedNames: copied.names,
        sourceNamesAfter: sourceAfter,
        okNotice: create.notice,
      };
    });

    await scenario("S9", "a merged reflection refuses a second merge, and the page says so in words", async () => {
      // DEC-008 lets one reflection merge once. The rule is pinned over HTTP by
      // tests/test_scenario_http_routes.py (a second merge answers SCENARIO_ALREADY_MERGED
      // rather than re-deriving the diff); what has never been witnessed is what the
      // register *says* when a user does it. ClientError (apps/web/src/client.ts) carries
      // code / message_key / available_actions / details and no message, so the server's
      // own sentence never reached the screen and the notice was a bare code.
      if (s8.skipped) {
        return { __skipped: "S8 skipped its merge on this runtime, so there is no merged reflection to re-merge" };
      }
      const mergedId = s8.secondId;
      assert(typeof mergedId === "string" && mergedId, "S8 returned no second reflection id");
      const activityId = s8.editedActivityId;
      assert(typeof activityId === "string" && activityId, "S8 returned no edited activity id");

      const readSource = () => page.evaluate(`(async () => {
        const list = await fetch("/api/projects/preview-rps-01/p6/activities").then((r) => r.json());
        const items = (list.activities ?? []).map((item) => item.activity).filter(Boolean);
        const activity = items.find((item) => item.activity_id === ${JSON.stringify(activityId)});
        const history = await fetch("/api/projects/" + encodeURIComponent(${JSON.stringify(mergedId)}) + "/scenario/merge/history").then((r) => r.json());
        const baselines = await fetch("/api/projects/preview-rps-01/p6/baselines").then((r) => r.json());
        return {
          duration: activity?.duration_value ?? null,
          merges: (history.merges ?? []).map((entry) => ({ outcome: entry.outcome, merge_id: entry.merge_id })),
          baselineNames: (baselines.baselines ?? []).map((entry) => entry.baseline?.name ?? null),
        };
      })()`, { awaitPromise: true });

      const beforeAttempt = await readSource();
      assert(beforeAttempt.merges.filter((entry) => entry.outcome === "applied").length === 1,
        `S8 must leave exactly one applied row before S9: ${JSON.stringify(beforeAttempt.merges)}`);

      await closeMenu(page);
      // SC-13's menu states (p.25's disabled shapes, merged in 6ce5e8c65) changed how this
      // refusal reaches the user: workspace-view.ts:2480 now renders Preview Changes disabled
      // and carries the blocker's sentence, because scenario_merge.py:548 answers a merged
      // record with the SCENARIO_ALREADY_MERGED blocker. The click path is gone by design, so
      // the witness reads the entry itself, forces the disabled control, and asks the service
      // the same question the page no longer lets the user ask.
      const mergedMenu = await openRowMenu(page, mergedId);
      const previewEntry = (mergedMenu.items ?? []).find((entry) => entry.command === "scenario.preview-changes");
      assert(previewEntry, `a merged reflection's menu lost Preview Changes: ${JSON.stringify(mergedMenu.items)}`);
      assert(previewEntry.disabled === true, `the second merge must be offered disabled, not clickable: ${JSON.stringify(previewEntry)}`);
      assert(typeof previewEntry.reason === "string" && previewEntry.reason.length > 0,
        `the disabled entry must carry a reason: ${JSON.stringify(previewEntry)}`);
      assert(!previewEntry.reason.includes("SCENARIO_ALREADY_MERGED"),
        `the disabled entry shows the bare code instead of the sentence: ${previewEntry.reason}`);
      assert(/already been merged/i.test(previewEntry.reason), `merged-entry reason: ${previewEntry.reason}`);
      assert(/merges once/i.test(previewEntry.reason), `the reason must state the one-merge rule (DEC-008): ${previewEntry.reason}`);
      await capture(page, "s9-merged-entry-disabled");
      // A forced click on the disabled control must do nothing at all: no dialog, no notice,
      // the same guard S7 proves for the shared-reference row.
      const forced = await page.evaluate(`(() => {
        const button = document.querySelector('.cp-context-menu-portal[data-context-menu-kind="project-row"] [data-activity-menu-command="scenario.preview-changes"]');
        if (!button) return "missing";
        button.dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true }));
        return button.hasAttribute("disabled") ? "disabled" : "enabled";
      })()`);
      assert(forced === "disabled", `the forced click found the entry ${forced}`);
      await sleep(1200);
      const afterForce = await page.evaluate(registerState);
      assert(!afterForce.notice || afterForce.notice.state !== "error",
        `a disabled entry must not fire the command: ${JSON.stringify(afterForce.notice)}`);
      await closeMenu(page);
      // The refusal the entry spares the user from asking for is still the service's own
      // sentence, read from the same session the browser holds.
      const refusal = await page.evaluate(`(async () => {
        const response = await fetch("/api/projects/" + encodeURIComponent(${JSON.stringify(mergedId)}) + "/scenario/merge/preview", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
        return { status: response.status, body: await response.json().catch(() => ({})) };
      })()`, { awaitPromise: true });
      assert(refusal.status === 409, `the second preview must be refused with 409: ${JSON.stringify(refusal)}`);
      // The stable code stays in the answer: it is what the journal, the audit event and
      // the tests name, and a localized reason must not paper over it (DEC-008).
      assert(refusal.body?.code === "SCENARIO_ALREADY_MERGED", `refusal lost the stable code: ${JSON.stringify(refusal.body)}`);
      assert(/already been merged/i.test(refusal.body?.message ?? ""),
        `the refusal is a bare code, not a sentence: ${JSON.stringify(refusal.body)}`);
      const dialogOpen = await page.evaluate(`(() => {
        const dialog = document.querySelector("[data-scenario-merge-dialog]");
        return Boolean(dialog && dialog.open);
      })()`);
      assert(dialogOpen === false, "a merged reflection must not get a merge dialog");

      // "Nothing was written" has to be true rather than claimed: the source keeps the
      // duration the first merge applied, the journal gains no row for the refused
      // attempt, and the baseline list is byte-for-byte what S8 left.
      const afterAttempt = await readSource();
      assert(String(afterAttempt.duration) === String(beforeAttempt.duration),
        `the refused preview changed the source activity: ${JSON.stringify(beforeAttempt.duration)} -> ${JSON.stringify(afterAttempt.duration)}`);
      assert(JSON.stringify(afterAttempt.merges) === JSON.stringify(beforeAttempt.merges),
        `a refused preview journalled something: ${JSON.stringify(beforeAttempt.merges)} -> ${JSON.stringify(afterAttempt.merges)}`);
      assert(JSON.stringify(afterAttempt.baselineNames) === JSON.stringify(beforeAttempt.baselineNames),
        `a refused preview changed the baselines: ${JSON.stringify(beforeAttempt.baselineNames)} -> ${JSON.stringify(afterAttempt.baselineNames)}`);
      await capture(page, "s9-second-merge-refused");
      // The refused preview answers 409 through the page's own fetch. That refusal is this
      // scenario's subject, not a regression, so it is tagged exactly as S7 tags its 403;
      // otherwise the bundle reads as an unexplained API failure.
      for (const failure of apiFailures) {
        if (failure.status === 409 && failure.url.includes(`/${mergedId}/scenario/merge/preview`)) {
          failure.expected = "S9: the no-second-merge refusal (DEC-008) is asserted, not a regression";
        }
      }
      return {
        entryReason: previewEntry.reason,
        refusal: { status: refusal.status, code: refusal.body?.code, message: refusal.body?.message },
        journalRows: afterAttempt.merges.length,
        appliedMerges: afterAttempt.merges.filter((entry) => entry.outcome === "applied").length,
        sourceDuration: afterAttempt.duration,
        baselineNames: afterAttempt.baselineNames,
      };
    });

    await scenario("S10", "Help's whole-record statuses reach the grid, and a duplicate is never applied", async () => {
      // Help G57535-02 printed p.25 of 61: "Q. What happens when there are duplicate records
      // for resources? A. The resources will not be updated. You will have to update the
      // resources in the source project manually." The status list on p.113 of 187 names four
      // statuses the Preview Changes dialog can show, and three of them — *Added*, *Not in
      // Reflection*, *Duplicate Record* — describe a whole record. ``scenario_diff`` builds such
      // a row with no field details, and ``scenario_merge._grid`` used to emit one line per
      // field detail only, so the dialog could never show any status but *Updated*: the plan
      // created, dropped and refused records the user could not see. DEC-005 ("the engine never
      // picks a winner") was pinned in the report by tests/test_scenario_diff.py:496 and had
      // never been visible on screen. This scenario is the witness for the fix and for the
      // refusal, in that order.
      await openRowMenu(page, "preview-rps-01");
      await clickCreateReflection(page);
      let thirdId = null;
      for (let attempt = 0; attempt < 24 && !thirdId; attempt += 1) {
        await sleep(500);
        const ids = (await page.evaluate(registerState)).rows.map((row) => row.id);
        thirdId = ids.find(
          (id) => !seededIds.includes(id) && id !== "preview-rps-01" && id !== reflectionId
          && id !== s8.secondId && id !== s8b.reflectionId,
        ) ?? null;
      }
      assert(thirdId, "no third reflection row appeared in the register");

      if (!managed?.database) {
        return { __skipped: "CUBI_PREVIEW_URL points at a runtime this probe does not own, so no duplicate pair could be staged" };
      }
      const staged = stageDuplicateRelationship(managed.database, thirdId);
      const collisions = Object.keys(staged.collisions ?? {});
      assert(collisions.length === 1, `the stager must leave exactly one colliding pair: ${JSON.stringify(staged)}`);
      const [pairKey] = collisions;
      assert(staged.collisions[pairKey] === 2, `the pair must collide twice: ${JSON.stringify(staged.collisions)}`);
      // The dialog renders a whole-record row by its title, and the title is built from the
      // pair the stager copied, so read it from the staging answer rather than hardcoding it.
      const pairTitle = `${staged.pair[0]} -> ${staged.pair[1]}`;

      // The server's own answer first. The grid rows are built in scenario_merge._grid, whose
      // status cell carries Help's label (HELP_STATUS_LABEL, scenario_diff.py:73) and whose
      // refusal sentence rides in not_applied_reason (DUPLICATE_REASON, scenario_merge.py:177);
      // the diff row's own "resolve before merging" note belongs to the difference report and is
      // pinned by the engine test.
      const grid = await page.evaluate(`(async () => {
        const response = await fetch("/api/projects/" + encodeURIComponent(${JSON.stringify(thirdId)}) + "/scenario/merge/preview", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
        const payload = await response.json();
        const rows = (payload.grid ?? []).map((row) => ({
          domain: row.domain,
          subject_area: row.subject_area,
          entity_id: row.entity_id,
          status: row.status,
          field: row.field,
          label: row.label,
          value_before_merging: row.value_before_merging,
          value_after_merging: row.value_after_merging,
          classification: row.classification ?? null,
          operation: row.operation ?? "",
          merge_selectable: row.merge_selectable,
          marked: row.marked,
          will_apply: row.will_apply,
          not_applied_reason: row.not_applied_reason ?? "",
          activity_id: row.activity_id ?? null,
        }));
        const selection = payload.selection ?? {};
        const notApplied = (payload.not_applied ?? [])
          .filter((item) => item.help_status === "Duplicate Record" || /Duplicate Record is not resolved/i.test(String(item.reason ?? "")))
          .map((item) => ({ entity_id: item.entity_id, reason: item.reason, help_status: item.help_status ?? null }));
        return { status: response.status, rows, notApplied, marked: selection.marked_activity_ids ?? [], code: payload.code ?? null };
      })()`, { awaitPromise: true });
      assert(grid.status === 200, `preview status for the duplicated reflection: ${JSON.stringify(grid)}`);
      const duplicates = grid.rows.filter((row) => row.status === "Duplicate Record" && row.domain === "relationships");
      assert(duplicates.length === 1, `expected exactly one relationship Duplicate Record row: ${JSON.stringify(grid.rows)}`);
      const duplicate = duplicates[0];
      assert(duplicate.entity_id === pairKey, `the duplicate row must name the colliding pair: ${duplicate.entity_id} vs ${pairKey}`);
      assert(duplicate.merge_selectable === false, `a duplicate must not be merge-selectable: ${JSON.stringify(duplicate)}`);
      assert(duplicate.marked === false, `an unmarkable row must not come back marked: ${JSON.stringify(duplicate)}`);
      assert(duplicate.will_apply === false, `a duplicate must never be applied: ${JSON.stringify(duplicate)}`);
      assert(duplicate.classification === "ambiguous", `CMP-01's classification must ride beside the status: ${JSON.stringify(duplicate)}`);
      assert(/not resolved automatically/i.test(duplicate.not_applied_reason), `the row must say why it is not applied: ${JSON.stringify(duplicate.not_applied_reason)}`);
      assert(duplicate.value_before_merging === pairTitle && duplicate.value_after_merging === pairTitle,
        `a duplicate exists on both sides, which is the whole problem: ${JSON.stringify(duplicate)}`);
      assert(grid.notApplied.length === 1 && grid.notApplied[0].entity_id === pairKey, `the plan must list the collision as not applied: ${JSON.stringify(grid.notApplied)}`);

      // The other half of the same fix: the staged relationship is a record the reflection has
      // and the source has not, so its status is *Added* and it has to be on screen with the
      // write behind it.
      const added = grid.rows.filter((row) => row.status === "Added" && row.domain === "relationships");
      assert(added.length === 1, `the staged relationship must show as one Added row: ${JSON.stringify(grid.rows)}`);
      assert(added[0].entity_id === staged.relationship_id, `the Added row must name the record: ${JSON.stringify(added[0])}`);
      assert(added[0].value_before_merging === "" && added[0].value_after_merging === pairTitle,
        `an addition exists only after merging: ${JSON.stringify(added[0])}`);
      assert(added[0].merge_selectable === true && added[0].will_apply === true && added[0].operation === "relationship.create",
        `the Added row must carry its write: ${JSON.stringify(added[0])}`);

      // The divergence the invisible rows caused: a merge marks bands the dialog never offered,
      // and mergeRequest then drops them the moment the user clears any box. After the fix every
      // band the plan marks has a row the user can see.
      const offered = [...new Set(grid.rows.filter((row) => row.merge_selectable).map((row) => row.activity_id).filter(Boolean))].sort();
      assert(offered.length >= 1, "the dialog has nothing to offer on a reflection with a planned write");
      const unshown = [...new Set(grid.marked)].filter((id) => !offered.includes(id));
      assert(unshown.length === 0, `the plan must not mark a band the dialog cannot show: ${JSON.stringify({ unshown, offered, rows: grid.rows })}`);

      // Now the same truth through the dialog the user actually opens.
      await closeMenu(page);
      await openRowMenu(page, thirdId);
      await clickMenuItem(page, "scenario.preview-changes");
      let dialog = null;
      for (let attempt = 0; attempt < 40 && !dialog; attempt += 1) {
        await sleep(250);
        const state = await page.evaluate(dialogState);
        if (state && state.open) dialog = state;
      }
      assert(dialog, "the merge dialog never opened for the duplicated reflection");
      const rendered = (dialog.gridRows ?? []).filter((cells) => cells.some((cell) => /Duplicate Record/i.test(cell)));
      assert(rendered.length === 1, `the dialog must render the duplicate exactly once: ${JSON.stringify(dialog.gridRows)}`);
      const cells = rendered[0];
      const statusCell = cells.find((cell) => /Duplicate Record/i.test(cell)) ?? "";
      // renderGridBody (scenario-merge-dialog.ts:408-417) appends "(not applied)" to the status of
      // any row the plan will not apply and offers a check box only for a merge_selectable row.
      assert(/\(not applied\)/i.test(statusCell), `the duplicate row must be marked as not applied on screen: ${JSON.stringify(cells)}`);
      assert((cells[cells.length - 1] ?? "").trim() === "", `the Merge column must offer nothing for the collision: ${JSON.stringify(cells)}`);
      const renderedAdded = (dialog.gridRows ?? []).filter((row) => row.some((cell) => /^Added/.test(cell)));
      assert(renderedAdded.length >= 1, `the dialog must render the Added record too: ${JSON.stringify(dialog.gridRows)}`);
      await capture(page, "s10-help-statuses-in-the-grid");

      // Select All must not turn the collision into a write. Marks are keyed by activity, so the
      // claim is the real one: every offered mark is live, the collision's own identity never
      // becomes a mark, and the marked set stays the set the plan already carried.
      const clicked = await page.evaluate(`(() => {
        const button = document.querySelector('[data-scenario-merge-dialog] [data-scenario-action="select-all"]');
        if (!button || button.disabled) return false;
        button.click();
        return true;
      })()`);
      assert(clicked, "Select All was not clickable on a reflection with mergeable changes");
      await sleep(400);
      const afterSelect = await page.evaluate(dialogState);
      const markedIds = (afterSelect.marks ?? []).filter((mark) => mark.checked && !mark.disabled).map((mark) => mark.activityId);
      assert(markedIds.length > 0, "Select All marked nothing on a reflection that has mergeable changes");
      assert(!markedIds.includes(pairKey), `the collision identity must never become a mark: ${JSON.stringify(markedIds)}`);
      assert((afterSelect.marks ?? []).every((mark) => mark.disabled === false), `every offered mark must be live: ${JSON.stringify(afterSelect.marks)}`);
      assert(JSON.stringify([...markedIds].sort()) === JSON.stringify(offered),
        `Select All must mark exactly the rows the grid offered: ${JSON.stringify(markedIds)} vs ${JSON.stringify(offered)}`);
      return {
        thirdId,
        pair: pairKey,
        stagedRows: staged.rows,
        duplicate: {
          entity_id: duplicate.entity_id,
          status: duplicate.status,
          classification: duplicate.classification,
          not_applied_reason: duplicate.not_applied_reason,
        },
        added: { entity_id: added[0].entity_id, operation: added[0].operation },
        planNotApplied: grid.notApplied,
        gridStatuses: [...new Set(grid.rows.map((row) => row.status))],
        offeredBands: offered,
        renderedStatusCell: statusCell,
        markedActivities: markedIds,
      };
    });
    await scenario("S11", "an activity added on the reflection is shown as Added, offered a live check box, and lands in the source", async () => {
      // Help G57535-02 printed p.113 of 187 lists *Added* — “Added: Indicates the field and
      // its corresponding value is present in the reflection, but not in the source project” —
      // among the four statuses the Preview Changes dialog can show, and p.22 says “By
      // default, if there are any activities with changes, all activity check boxes will be
      // marked.” Before this unit the status could not appear at all: scenario_diff builds an
      // added record with no field details and scenario_merge._grid emitted one line per field
      // detail. This scenario is the processable half of that fix, taken all the way through the
      // product's own doors — the reflection gains an activity over POST /p6/activities, the
      // dialog offers its band, Merge Changes applies it, and the source project is read back
      // over the same API the workspace uses.
      const before = (await page.evaluate(registerState)).rows.map((row) => row.id);
      await openRowMenu(page, "preview-rps-01");
      await clickCreateReflection(page);
      let fourthId = null;
      for (let attempt = 0; attempt < 24 && !fourthId; attempt += 1) {
        await sleep(500);
        const ids = (await page.evaluate(registerState)).rows.map((row) => row.id);
        fourthId = ids.find((id) => !before.includes(id)) ?? null;
      }
      assert(fourthId, "no fourth reflection row appeared in the register");

      const addedId = "SC11-ADDED";
      const addedName = "Survey the north boundary";
      const created = await page.evaluate(`(async () => {
        const list = await fetch("/api/projects/" + encodeURIComponent(${JSON.stringify(fourthId)}) + "/p6/activities").then((r) => r.json());
        const items = (list.activities ?? []).map((item) => item.activity).filter(Boolean);
        const host = items[0];
        if (!host) return { ok: false, reason: "the reflection carries no activities to host a new one" };
        const response = await fetch("/api/projects/" + encodeURIComponent(${JSON.stringify(fourthId)}) + "/p6/activities", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            activity_id: ${JSON.stringify(addedId)},
            name: ${JSON.stringify(addedName)},
            duration_value: 4,
            duration_unit: host.duration_unit ?? "d",
            wbs_id: host.wbs_id,
          }),
        });
        const body = await response.json().catch(() => ({}));
        return { ok: response.status === 201 || response.status === 200, status: response.status, body, wbsId: host.wbs_id };
      })()`, { awaitPromise: true });
      assert(created.ok, `adding an activity to the reflection failed: ${JSON.stringify(created)}`);

      const preview = await page.evaluate(`(async () => {
        const response = await fetch("/api/projects/" + encodeURIComponent(${JSON.stringify(fourthId)}) + "/scenario/merge/preview", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
        const payload = await response.json();
        const pick = (row) => ({
          domain: row.domain,
          entity_id: row.entity_id,
          activity_id: row.activity_id ?? null,
          status: row.status,
          field: row.field,
          label: row.label,
          value_before_merging: row.value_before_merging,
          value_after_merging: row.value_after_merging,
          operation: row.operation ?? "",
          merge_selectable: row.merge_selectable,
          marked: row.marked,
          will_apply: row.will_apply,
        });
        return {
          status: response.status,
          rows: (payload.grid ?? []).map(pick),
          marked: (payload.selection ?? {}).marked_activity_ids ?? [],
          planned: (payload.planned_operations ?? []).map((op) => op.kind + ":" + (op.entity_id ?? "")),
        };
      })()`, { awaitPromise: true });
      assert(preview.status === 200, `preview status for the added activity: ${JSON.stringify(preview)}`);
      const added = preview.rows.filter((row) => row.status === "Added" && row.domain === "activities");
      assert(added.length === 1, `the new activity must show as exactly one Added row: ${JSON.stringify(preview.rows)}`);
      const addedRow = added[0];
      assert(addedRow.entity_id === addedId && addedRow.activity_id === addedId,
        `the Added row must name the added record: ${JSON.stringify(addedRow)}`);
      assert(addedRow.field === "record", `a whole-record row has no field to compare: ${JSON.stringify(addedRow)}`);
      assert(addedRow.value_before_merging === "" && addedRow.value_after_merging === addedName,
        `an addition exists only after merging, by its title: ${JSON.stringify(addedRow)}`);
      assert(addedRow.merge_selectable === true && addedRow.marked === true && addedRow.will_apply === true,
        `p.22 marks every changed activity by default: ${JSON.stringify(addedRow)}`);
      assert(preview.planned.some((op) => op === `activity.create:${addedId}`),
        `the plan must carry the create behind the Added row: ${JSON.stringify(preview.planned)}`);
      const offered = [...new Set(preview.rows.filter((row) => row.merge_selectable).map((row) => row.activity_id).filter(Boolean))].sort();
      assert([...new Set(preview.marked)].every((id) => offered.includes(id)),
        `the plan must not mark a band the grid cannot show: ${JSON.stringify({ marked: preview.marked, offered })}`);

      await closeMenu(page);
      await openRowMenu(page, fourthId);
      await clickMenuItem(page, "scenario.preview-changes");
      let dialog = null;
      for (let attempt = 0; attempt < 40 && !dialog; attempt += 1) {
        await sleep(250);
        const state = await page.evaluate(dialogState);
        if (state && state.open) dialog = state;
      }
      assert(dialog, "the merge dialog never opened for the reflection with the added activity");
      // The box has to be on the Added row itself: an unmarkable record is a silently dropped
      // record, because mergeRequest sends explicit ids as soon as any box is cleared.
      const rowBoxes = await page.evaluate(`(() => {
        const dialog = document.querySelector("[data-scenario-merge-dialog]");
        return [...dialog.querySelectorAll('[data-scenario-grid] tr[data-scenario-row]')].map((row) => ({
          status: (row.querySelector("td")?.textContent ?? "").trim(),
          mark: row.querySelector("[data-scenario-mark]")?.dataset.scenarioMark ?? null,
          checked: row.querySelector("[data-scenario-mark]")?.checked ?? null,
          disabled: row.querySelector("[data-scenario-mark]")?.disabled ?? null,
        }));
      })()`);
      const addedBoxes = rowBoxes.filter((row) => /^Added/.test(row.status));
      assert(addedBoxes.length === 1, `the dialog must render the Added row once: ${JSON.stringify(rowBoxes)}`);
      assert(addedBoxes[0].mark === addedId,
        `the Added row's own band must carry the check box: ${JSON.stringify(addedBoxes[0])}`);
      assert(addedBoxes[0].checked === true && addedBoxes[0].disabled === false,
        `the Added band must be marked and live: ${JSON.stringify(addedBoxes[0])}`);
      await capture(page, "s11-added-activity-is-markable");

      const ending = await page.evaluate(`(async () => {
        document.querySelector("[data-scenario-merge-dialog] [data-scenario-merge]")?.click();
        const deadline = Date.now() + 20000;
        while (Date.now() < deadline) {
          const open = document.querySelector("[data-scenario-merge-dialog]");
          if (!open || !open.open) return { applied: true, notice: null };
          const notice = open.querySelector("[data-scenario-notice]")?.textContent?.trim() ?? "";
          if (notice && notice !== "Merging changes…") return { applied: false, notice };
          await new Promise((resolve) => setTimeout(resolve, 250));
        }
        return { applied: null, notice: null };
      })()`, { awaitPromise: true });
      assert(ending.applied === true, `the merge of the added activity did not apply: ${JSON.stringify(ending)}`);

      const witness = await page.evaluate(`(async () => {
        const list = await fetch("/api/projects/preview-rps-01/p6/activities").then((r) => r.json());
        const items = (list.activities ?? []).map((item) => item.activity).filter(Boolean);
        const activity = items.find((item) => item.activity_id === ${JSON.stringify(addedId)});
        const history = await fetch("/api/projects/" + encodeURIComponent(${JSON.stringify(fourthId)}) + "/scenario/merge/history").then((r) => r.json());
        return { found: Boolean(activity), name: activity?.name ?? null, duration: activity?.duration_value ?? null, merges: (history.merges ?? []).filter((entry) => entry.outcome === "applied").length };
      })()`, { awaitPromise: true });
      assert(witness.found, `the source project never received the added activity: ${JSON.stringify(witness)}`);
      assert(witness.name === addedName, `the merged activity kept its name: ${JSON.stringify(witness)}`);
      assert(witness.merges >= 1, `the reflection's merge history records no applied entry: ${JSON.stringify(witness)}`);
      await closeMenu(page);
      await capture(page, "s11-added-activity-in-the-source");
      return {
        fourthId,
        addedId,
        gridRow: addedRow,
        dialogRow: addedBoxes[0],
        plannedOperations: preview.planned,
        sourceActivity: { name: witness.name, duration: witness.duration },
      };
    });
    await scenario("S12", "a record deleted from the reflection shows as Not in Reflection: the relationship delete applies, the activity delete is refused in words", async () => {
      // The third of Help p.113's four statuses. It describes a record the source project still
      // has and the reflection no longer has, and the product answers it two different ways, which
      // is exactly why the row has to be on screen: a relationship deleted on the reflection is
      // really deleted from the source by the merge (scenario_merge.py:619-629), while an activity,
      // WBS element or milestone is not (NON_DELETABLE_DOMAINS, scenario_merge.py:166) and the user
      // is told so with the printed manual-deletion sentence (MANUAL_DELETION_REASON,
      // scenario_merge.py:168). Both halves are taken here through the product's own doors, and the
      // source project is read back afterwards so neither claim rests on the payload alone.
      const before = (await page.evaluate(registerState)).rows.map((row) => row.id);
      await openRowMenu(page, "preview-rps-01");
      await clickCreateReflection(page);
      let fifthId = null;
      for (let attempt = 0; attempt < 24 && !fifthId; attempt += 1) {
        await sleep(500);
        const ids = (await page.evaluate(registerState)).rows.map((row) => row.id);
        fifthId = ids.find((id) => !before.includes(id)) ?? null;
      }
      assert(fifthId, "no fifth reflection row appeared in the register");

      const removed = await page.evaluate(`(async () => {
        const project = ${JSON.stringify(fifthId)};
        const activities = await (await fetch("/api/projects/" + encodeURIComponent(project) + "/p6/activities")).json();
        const items = (activities.activities ?? []).map((item) => item.activity).filter(Boolean);
        const links = await (await fetch("/api/projects/" + encodeURIComponent(project) + "/p6/relationships")).json();
        // The list route answers with the API's own DTO wrapper (p6_relationship_api.py:_dto), so the
        // id, the pair and the revision live under .relationship, exactly as an activity row's fields
        // live under .activity. Reading them off the wrapper is what made this delete aim at
        // /p6/relationships/undefined.
        const relationships = (links.relationships ?? []).map((entry) => entry.relationship ?? entry).filter((rel) => rel && rel.relationship_id);
        const touched = new Set();
        for (const rel of relationships) {
          touched.add(rel.predecessor_id);
          touched.add(rel.successor_id);
        }
        // A leaf activity keeps the two refusals independent: nothing cascades, so the only
        // relationship row on screen is the one this scenario deletes on purpose.
        const rel = relationships[0];
        const leaves = items.filter((item) => !touched.has(item.activity_id) && item.wbs_id);
        if (leaves.length === 0 || !rel) {
          return { ok: false, reason: "the reflection has no leaf activity or no relationship", leaves: leaves.map((item) => item.activity_id), rel: rel?.relationship_id ?? null };
        }
        const drop = await fetch("/api/projects/" + encodeURIComponent(project) + "/p6/relationships/" + encodeURIComponent(rel.relationship_id), {
          method: "DELETE",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ expected_revision: rel.record_revision ?? 1 }),
        });
        const dropBody = await drop.json().catch(() => ({}));
        if (drop.status !== 200) return { ok: false, reason: "relationship delete refused", status: drop.status, body: dropBody };
        // Some activities are held by an expense or another blocking table, so try each leaf
        // until one goes through the product's own delete door. Nothing here fabricates a state
        // the API would refuse.
        const candidates = items.filter((item) => !touched.has(item.activity_id) && item.wbs_id);
        for (const leaf of candidates.slice(0, 4)) {
          const kill = await fetch("/api/projects/" + encodeURIComponent(project) + "/p6/activities/" + encodeURIComponent(leaf.activity_id), {
            method: "DELETE",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ confirm_dependencies: true }),
          });
          const killBody = await kill.json().catch(() => ({}));
          if (kill.status !== 200) continue;
          return {
            ok: true,
            activityId: leaf.activity_id,
            activityName: leaf.name ?? "",
            relationshipId: rel.relationship_id,
            pair: [rel.predecessor_id, rel.successor_id],
            tried: candidates.length,
          };
        }
        return { ok: false, reason: "every leaf activity refused the delete", statuses: candidates.map((item) => item.activity_id) };
      })()`, { awaitPromise: true });
      assert(removed.ok, `could not delete a record from the reflection: ${JSON.stringify(removed)}`);
      const activityName = removed.activityName;
      const pairTitle = `${removed.pair[0]} -> ${removed.pair[1]}`;

      const preview = await page.evaluate(`(async () => {
        const response = await fetch("/api/projects/" + encodeURIComponent(${JSON.stringify(fifthId)}) + "/scenario/merge/preview", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
        const payload = await response.json();
        const pick = (row) => ({
          domain: row.domain,
          entity_id: row.entity_id,
          activity_id: row.activity_id ?? null,
          status: row.status,
          field: row.field,
          value_before_merging: row.value_before_merging,
          value_after_merging: row.value_after_merging,
          operation: row.operation ?? "",
          merge_selectable: row.merge_selectable,
          will_apply: row.will_apply,
          not_applied_reason: row.not_applied_reason ?? "",
        });
        return {
          status: response.status,
          rows: (payload.grid ?? []).map(pick),
          manual: (payload.manual_deletion_required ?? []).map((item) => ({
            entity_id: item.entity_id, domain: item.domain ?? "", title: item.title ?? "",
            activity_id: item.activity_id ?? "", reason: item.reason ?? "",
          })),
          planned: (payload.planned_operations ?? []).map((op) => op.kind + ":" + (op.entity_id ?? "")),
        };
      })()`, { awaitPromise: true });
      assert(preview.status === 200, `preview status for the deleted records: ${JSON.stringify(preview)}`);

      const missing = preview.rows.filter((row) => row.status === "Not in Reflection");
      assert(missing.length === 2, `the reflection lost exactly two records: ${JSON.stringify(missing)}`);
      const missingActivity = missing.find((row) => row.domain === "activities");
      const missingRelationship = missing.find((row) => row.domain === "relationships");
      assert(missingActivity && missingRelationship, `each removal must ride in its own domain: ${JSON.stringify(missing)}`);
      // The activity: displayed, never applied, and the sentence says the deletion is manual.
      assert(missingActivity.entity_id === removed.activityId, `the activity row must name the record: ${JSON.stringify(missingActivity)}`);
      assert(missingActivity.will_apply === false, `a deleted activity must not be applied away: ${JSON.stringify(missingActivity)}`);
      assert(missingActivity.value_before_merging === activityName && missingActivity.value_after_merging === "",
        `a removal exists only before merging: ${JSON.stringify(missingActivity)} vs ${activityName}`);
      assert(/deleted from the source by hand/i.test(missingActivity.not_applied_reason),
        `the row must carry the manual-deletion sentence: ${JSON.stringify(missingActivity.not_applied_reason)}`);
      assert(preview.manual.some((item) => item.entity_id === removed.activityId && /by hand/i.test(item.reason)),
        `the plan must list the activity under manual_deletion_required: ${JSON.stringify(preview.manual)}`);
      // The relationship: displayed and genuinely processed, with its own write behind it.
      assert(missingRelationship.entity_id === removed.relationshipId, `the relationship row must name the record: ${JSON.stringify(missingRelationship)}`);
      assert(missingRelationship.operation === "relationship.delete" && missingRelationship.will_apply === true,
        `a relationship deleted on the reflection is deleted from the source: ${JSON.stringify(missingRelationship)}`);
      assert(preview.planned.some((op) => op === "relationship.delete:" + removed.relationshipId),
        `the plan must carry the delete behind the row: ${JSON.stringify(preview.planned)}`);

      await closeMenu(page);
      await openRowMenu(page, fifthId);
      await clickMenuItem(page, "scenario.preview-changes");
      let dialog = null;
      for (let attempt = 0; attempt < 40 && !dialog; attempt += 1) {
        await sleep(250);
        const state = await page.evaluate(dialogState);
        if (state && state.open) dialog = state;
      }
      assert(dialog, "the merge dialog never opened for the reflection with deleted records");
      const rows = await page.evaluate(`(() => {
        const dialog = document.querySelector("[data-scenario-merge-dialog]");
        return [...dialog.querySelectorAll('[data-scenario-grid] tr[data-scenario-row]')].map((row) => ({
          status: (row.querySelector("td")?.textContent ?? "").trim(),
          fields: [...row.querySelectorAll("td")].map((cell) => cell.textContent.trim()),
        }));
      })()`);
      const shownActivity = rows.filter((row) => /^Not in Reflection/.test(row.status) && row.fields.includes(activityName));
      assert(shownActivity.length === 1, `the removed activity must render once: ${JSON.stringify(rows)}`);
      // The removal is on screen and says out loud that it is not applied. That is the difference
      // between Help's answer and a record vanishing from the dialog without a trace.
      assert(/\(not applied\)/i.test(shownActivity[0].status), `the removed activity must say it is not applied: ${JSON.stringify(shownActivity[0])}`);
      const shownRelationship = rows.filter((row) => /^Not in Reflection/.test(row.status) && row.fields.includes(pairTitle));
      assert(shownRelationship.length === 1, `the removed relationship must render once: ${JSON.stringify(rows)}`);
      assert(!/\(not applied\)/i.test(shownRelationship[0].status), `a row the merge applies must not read as refused: ${JSON.stringify(shownRelationship[0])}`);

      // The sentence the service computed for that row has to reach the screen, not only the payload.
      // Help's own words name a list of element kinds, so the probe reads the list back: a marker that
      // says "not applied" without saying what to delete by hand is the defect this closes.
      const surfaced = await page.evaluate(`(() => {
        const dialog = document.querySelector("[data-scenario-merge-dialog]");
        const marks = [...dialog.querySelectorAll('[data-scenario-grid] .cp-scenario-not-applied')].map((node) => ({
          text: node.textContent.trim(),
          title: node.getAttribute("title") ?? "",
        }));
        const notes = [...dialog.querySelectorAll("[data-scenario-manual-deletion]")].map((node) => node.textContent.trim());
        const heading = dialog.querySelector("[data-scenario-manual-deletion-count]")?.textContent?.trim() ?? "";
        const records = [...dialog.querySelectorAll("[data-scenario-manual-deletion-list] li[data-scenario-manual-deletion-record]")].map((node) => node.textContent.trim());
        return { marks, notes, heading, records };
      })()`);
      const refusedMark = surfaced.marks.find((mark) => /Project Issues/.test(mark.title));
      assert(refusedMark, `the refused row must carry the sheet's list of kinds as its own explanation: ${JSON.stringify(surfaced.marks)}`);
      assert(/by hand/i.test(refusedMark.title), "and the instruction, not only the list");
      assert(surfaced.notes.length === 1, `the dialog says the manual-deletion instruction exactly once: ${JSON.stringify(surfaced.notes)}`);
      for (const kind of ["Activities", "Resource Assignments", "WBS elements", "Work Products and Documents", "Project Expenses", "Project Issues"]) {
        assert(surfaced.notes[0].includes(kind), `the notice loses the listed kind ${kind}: ${surfaced.notes[0]}`);
      }
      // The sentence promises "the listed records". Everything under here checks the promise against
      // the same preview's own payload: that a list exists on screen, that it holds exactly the
      // records the plan refused, and that each one is findable by the reference an operator has to
      // type into P6. This is the half no payload assertion can prove, because the defect was a
      // parsed field no surface read.
      assert(surfaced.records.length === preview.manual.length,
        `the dialog lists exactly the records the plan refused: ${JSON.stringify({ list: surfaced.records, plan: preview.manual })}`);
      const refs = surfaced.records.map((text) => text.match(/\(([^()]+)\)\s*$/)?.[1] ?? "");
      const wanted = preview.manual.map((item) => (item.activity_id && item.activity_id !== item.entity_id ? item.activity_id : item.entity_id));
      assert(refs.every((ref) => ref !== ""), `every record line carries a reference: ${JSON.stringify(surfaced.records)}`);
      assert(new Set(refs).size === refs.length, `one record is listed once: ${JSON.stringify(refs)}`);
      assert(wanted.every((ref) => refs.includes(ref)) && refs.every((ref) => wanted.includes(ref)),
        `the on-screen references are the refused records, neither more nor fewer: ${JSON.stringify({ refs, wanted })}`);
      const activityLine = surfaced.records[refs.indexOf(removed.activityId)];
      assert(activityLine, `the deleted activity has to be listed by its activity id: ${JSON.stringify(surfaced.records)}`);
      assert(/^Activities\b/.test(activityLine), `the record is named by its kind, not only by its id: ${activityLine}`);
      if (removed.activityName) {
        assert(activityLine.includes(removed.activityName), `the record keeps the name the source shows: ${activityLine}`);
      }
      // The heading counts its list the way the authority spells it: one record is named by the singular
      // demonstrative and carries no digit, more than one is named by the numeral itself. Demanding a digit in
      // the one-record case is what this leg got wrong on its first page run — the product said "this record"
      // and was right — so both shapes are pinned here, digit-forbidden in one direction and required in the other.
      const headingDigits = surfaced.heading.match(/\d+/);
      if (surfaced.records.length === 1) {
        assert(/this record\b/.test(surfaced.heading) && !headingDigits && !/\brecords\b/.test(surfaced.heading),
          `one refused record is named in the singular, with no digit and no plural: ${JSON.stringify({ heading: surfaced.heading, records: surfaced.records })}`);
      } else {
        assert(headingDigits && Number(headingDigits[0]) === surfaced.records.length && /\brecords\b/.test(surfaced.heading),
          `the heading's numeral is the length of the list it introduces: ${JSON.stringify({ heading: surfaced.heading, records: surfaced.records })}`);
      }
      assert(surfaced.records.length === 1 ? /\brecord\b(?!s)/.test(surfaced.heading) : /\brecords\b/.test(surfaced.heading),
        `the heading agrees with the list in number: ${JSON.stringify(surfaced.heading)}`);
      assert(surfaced.marks.filter((mark) => /by hand/i.test(mark.title)).length
        === preview.rows.filter((row) => !row.will_apply && /deleted from the source by hand/i.test(row.not_applied_reason)).length,
        `every refused row's sentence has to reach the screen once: ${JSON.stringify({ marks: surfaced.marks, rows: preview.rows.filter((row) => !row.will_apply) })}`);
      await capture(page, "s12-not-in-reflection-in-the-grid");

      const ending = await page.evaluate(`(async () => {
        document.querySelector("[data-scenario-merge-dialog] [data-scenario-merge]")?.click();
        const deadline = Date.now() + 20000;
        while (Date.now() < deadline) {
          const open = document.querySelector("[data-scenario-merge-dialog]");
          if (!open || !open.open) return { applied: true, notice: null };
          const notice = open.querySelector("[data-scenario-notice]")?.textContent?.trim() ?? "";
          if (notice && notice !== "Merging changes…") return { applied: false, notice };
          await new Promise((resolve) => setTimeout(resolve, 250));
        }
        return { applied: null, notice: null };
      })()`, { awaitPromise: true });
      assert(ending.applied === true, `the merge of the deleted records did not apply: ${JSON.stringify(ending)}`);

      const witness = await page.evaluate(`(async () => {
        const want = ${JSON.stringify({ activityId: removed.activityId, relationshipId: removed.relationshipId, pair: removed.pair })};
        const activities = await (await fetch("/api/projects/preview-rps-01/p6/activities")).json();
        const links = await (await fetch("/api/projects/preview-rps-01/p6/relationships")).json();
        const items = (activities.activities ?? []).map((item) => item.activity).filter(Boolean);
        const relationships = (links.relationships ?? []).map((entry) => entry.relationship ?? entry).filter((rel) => rel && rel.relationship_id);
        return {
          activityStillInSource: items.some((item) => item.activity_id === want.activityId),
          pairStillInSource: relationships.some((rel) => rel.predecessor_id === want.pair[0] && rel.successor_id === want.pair[1]),
          relationshipStillInSource: relationships.some((rel) => rel.relationship_id === want.relationshipId),
        };
      })()`, { awaitPromise: true });
      // Both halves of Help's answer, measured in the source project rather than in a payload.
      assert(witness.relationshipStillInSource === false, `the source must lose the relationship the reflection deleted: ${JSON.stringify(witness)}`);
      assert(witness.pairStillInSource === false, `no other row may hold the deleted edge: ${JSON.stringify(witness)}`);
      assert(witness.activityStillInSource === true, `a merge must never delete an activity from the source by itself: ${JSON.stringify(witness)}`);
      await closeMenu(page);
      await capture(page, "s12-source-after-the-removals");
      return {
        fifthId,
        removed: { activityId: removed.activityId, relationshipId: removed.relationshipId },
        activityRow: missingActivity,
        relationshipRow: missingRelationship,
        manualDeletionRequired: preview.manual,
        manualDeletionHeading: surfaced.heading,
        manualDeletionList: surfaced.records,
        source: witness,
      };
    });
    let s13 = null;
    s13 = await scenario("S13", "the Display menu over the real grid: node rows, collapse, copy and find", async () => {
      // Help G57535-02 printed p.113 of 187 names the menu over Reflection Differences: "copy,
      // select all, find, find next, print preview, expand all, and collapse all", and printed
      // p.20 steps 3-5 send the user to it for the print preview and for the nodes that must not
      // reach the printout. S4b witnesses the marks; this witnesses the menu, the node state, and
      // the two commands that move text out of the page.
      const before = (await page.evaluate(registerState)).rows.map((row) => row.id);
      await openRowMenu(page, "preview-rps-01");
      await clickCreateReflection(page);
      let sixthId = null;
      for (let attempt = 0; attempt < 24 && !sixthId; attempt += 1) {
        await sleep(500);
        const ids = (await page.evaluate(registerState)).rows.map((row) => row.id);
        sixthId = ids.find((id) => !before.includes(id)) ?? null;
      }
      assert(sixthId, "no reflection row appeared for the Display-menu journey");

      // A freshly copied reflection is identical to its source, so the difference is made through
      // the same PATCH route S2b uses; without it the grid has nothing for the menu to act on.
      const edited = await page.evaluate(`(async () => {
        const list = await fetch("/api/projects/" + encodeURIComponent(${JSON.stringify(sixthId)}) + "/p6/activities").then((r) => r.json());
        const items = (list.activities ?? []).map((item) => item.activity).filter(Boolean);
        items.sort((a, b) => String(a.activity_id).localeCompare(String(b.activity_id)));
        const activity = items[0];
        if (!activity) return { ok: false, reason: "no activities on the reflection" };
        const response = await fetch("/api/projects/" + encodeURIComponent(${JSON.stringify(sixthId)}) + "/p6/activities/" + encodeURIComponent(activity.activity_id), {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            contract_version: "p6-activity-master-api.v1",
            expected_revision: activity.record_revision,
            name: activity.name,
            duration_value: 6,
            duration_unit: activity.duration_unit ?? "d",
            wbs_id: activity.wbs_id,
            duration_type: activity.duration_type ?? "fixed",
            cost_account_id: activity.cost_account_id ?? null,
          }),
        });
        return { ok: response.status === 200 || response.status === 201, status: response.status, id: activity.activity_id };
      })()`, { awaitPromise: true });
      assert(edited.ok, `the Display-menu reflection could not be made to differ: ${JSON.stringify(edited)}`);

      const open = await openMergeDialog(page, sixthId);
      assert(open.bandNodes.length >= 1, `the grid carries no band nodes: ${JSON.stringify(open.bandNodes)}`);
      assert(open.bandNodes.every((node) => node.expanded && node.hidden === 0 && node.rows > 0),
        `a fresh grid shows every node expanded: ${JSON.stringify(open.bandNodes)}`);
      assert(open.gridHiddenRows === 0, `a fresh grid hides nothing: ${open.gridHiddenRows}`);
      assert(open.displayMenu.open === false && open.displayMenu.buttonExpanded === "false",
        `the menu starts closed: ${JSON.stringify(open.displayMenu)}`);
      assert(open.find.open === false, `the find row starts hidden: ${JSON.stringify(open.find)}`);

      const opened = await clickDialogAction(page, "display-menu");
      assert(opened.displayMenu.open, "the Display button did not open the menu");
      const wanted = ["copy", "select-all", "find", "find-next", "print-preview", "expand-all", "collapse-all"];
      const commands = opened.displayMenu.items.map((item) => item.command);
      assert(JSON.stringify(commands) === JSON.stringify(wanted), `Display commands in Help's order: ${JSON.stringify(commands)}`);
      assert(opened.displayMenu.items.every((item) => item.text.length > 0),
        `every command carries its name: ${JSON.stringify(opened.displayMenu.items)}`);
      assert(opened.displayMenu.items.filter((item) => item.disabled).every((item) => (item.reason ?? "").length > 0),
        `a disabled command must say why: ${JSON.stringify(opened.displayMenu.items)}`);
      await capture(page, "s13-display-menu", reportEvidenceDir);

      // Collapse every node. The rows go hidden under their own node, the marks survive, and the
      // commands that would act on invisible text refuse in words instead of writing an empty
      // clipboard, which is the difference between a disabled item and a silent one.
      const collapsed = await runDisplayCommand(page, "collapse-all");
      assert(collapsed.displayMenu.open === false, "running a command must close the menu");
      assert(collapsed.bandNodes.length >= 1 && collapsed.bandNodes.every((node) => !node.expanded),
        `collapse all left a node open: ${JSON.stringify(collapsed.bandNodes)}`);
      assert(collapsed.bandNodes.every((node) => node.hidden === node.rows),
        `a collapsed node hides exactly its own rows: ${JSON.stringify(collapsed.bandNodes)}`);
      assert(collapsed.gridHiddenRows === collapsed.gridKeys.length,
        `hidden ${collapsed.gridHiddenRows} of ${collapsed.gridKeys.length} grid rows`);
      assert(collapsed.marks.length >= 1 && collapsed.marks.every((mark) => mark.checked),
        `collapsing is a view change, not an unmark: ${JSON.stringify(collapsed.marks)}`);
      const idle = await clickDialogAction(page, "display-menu");
      const copyIdle = idle.displayMenu.items.find((item) => item.command === "copy");
      const printIdle = idle.displayMenu.items.find((item) => item.command === "print-preview");
      assert(copyIdle?.disabled === true && (copyIdle?.reason ?? "").length > 0, `copy with nothing visible: ${JSON.stringify(copyIdle)}`);
      // Print preview is not copy's question. p.20 steps 3-5 collapse the nodes that must not
      // reach the printout and only then ask for the preview, so the command has to survive a fully
      // collapsed grid; what it produces there is S14's document, not an empty clipboard.
      assert(printIdle?.disabled === false && (printIdle?.reason ?? "") === "",
        `a collapsed grid must still reach the print preview: ${JSON.stringify(printIdle)}`);
      await capture(page, "s13-all-nodes-collapsed", reportEvidenceDir);

      const expanded = await runDisplayCommand(page, "expand-all");
      assert(expanded.bandNodes.every((node) => node.expanded) && expanded.gridHiddenRows === 0,
        `expand all did not restore the grid: ${JSON.stringify(expanded.bandNodes)}`);
      assert(JSON.stringify(expanded.gridKeys) === JSON.stringify(open.gridKeys),
        "expand all must return the same lines in the same order");

      // p.20 step 5 reaches the same menu by right-clicking inside the grid, at the cursor.
      const anchored = await page.evaluate(`(() => {
        const row = document.querySelector('[data-scenario-merge-dialog] [data-scenario-row]');
        if (!row) return false;
        const rect = row.getBoundingClientRect();
        row.dispatchEvent(new MouseEvent("contextmenu", {
          bubbles: true,
          cancelable: true,
          clientX: Math.round(rect.left + 30),
          clientY: Math.round(rect.top + 6),
        }));
        return true;
      })()`);
      assert(anchored, "the grid row never received the contextmenu event");
      await sleep(300);
      const fromRightClick = await page.evaluate(dialogState);
      assert(fromRightClick.displayMenu.open && fromRightClick.displayMenu.anchored,
        `the context menu must open the commands at the cursor: ${JSON.stringify(fromRightClick.displayMenu)}`);
      assert(JSON.stringify(fromRightClick.displayMenu.items.map((item) => item.command)) === JSON.stringify(wanted),
        "the right-click menu and the button menu must offer the same seven commands");

      // Find: the row opens, a blank needle is not a search, and a typed one reports its set.
      const found = await runDisplayCommand(page, "find");
      assert(found.find.open === true && (found.find.needle ?? "") === "", `find row: ${JSON.stringify(found.find)}`);
      assert(found.find.count === "" && found.find.nextDisabled === true, `a blank needle is not a search: ${JSON.stringify(found.find)}`);
      const typed = await page.evaluate(`(() => {
        const field = document.querySelector('[data-scenario-merge-dialog] [data-scenario-find-input]');
        if (!field) return false;
        field.value = "duration";
        field.dispatchEvent(new Event("input", { bubbles: true }));
        return true;
      })()`);
      assert(typed, "the find field never appeared");
      await sleep(400);
      const searched = await page.evaluate(dialogState);
      const digits = (searched.find.count.match(/\d+/g) ?? []).map(Number);
      assert(digits.length === 2 && digits[1] >= 1, `find must report its match set: ${JSON.stringify(searched.find)}`);
      assert(digits[0] === 1, `the first match is the active one: ${searched.find.count}`);
      assert(searched.find.nextDisabled === false, "find next is live once there is a match");
      assert(searched.find.activeRow, `the first match is marked on the grid: ${JSON.stringify(searched.find)}`);
      const advanced = await clickDialogAction(page, "find-next");
      const nextIndex = Number(advanced.find.count.match(/\d+/)?.[0] ?? 0);
      assert(nextIndex === (digits[1] > 1 ? 2 : 1), `find next moved to ${advanced.find.count} of ${digits[1]}`);
      assert(advanced.find.activeRow && (digits[1] === 1 || advanced.find.activeRow !== searched.find.activeRow),
        `find next kept the old active row: ${JSON.stringify(advanced.find)}`);
      await capture(page, "s13-find-on-the-grid", reportEvidenceDir);

      // Copy. The page's own clipboard writer is replaced by a capture so the delivered text can be
      // measured on a headless page: the command, its visible-row filter and its column layout are
      // still the product's, and the record says which surface was measured.
      await page.evaluate(`(() => {
        window.__copied = null;
        Object.defineProperty(navigator, "clipboard", {
          configurable: true,
          value: { writeText: async (text) => { window.__copied = text; } },
        });
        return true;
      })()`);
      await clickDialogAction(page, "display-menu");
      const afterCopy = await runDisplayCommand(page, "copy");
      const clip = await page.evaluate(`(() => ({
        text: window.__copied ?? null,
        notice: (document.querySelector('[data-scenario-merge-dialog] [data-scenario-notice]')?.textContent || "").trim(),
      }))()`);
      assert(typeof clip.text === "string" && clip.text.length > 0, `copy wrote nothing: ${JSON.stringify(clip)}`);
      const lines = clip.text.split("\n");
      assert(lines[0].split("\t").length === 6 && /Value before merging/.test(lines[0]),
        `the copied block opens with the reference columns: ${JSON.stringify(lines[0])}`);
      const visible = afterCopy.gridKeys.length - afterCopy.gridHiddenRows;
      assert(lines.length - 1 === visible, `copied ${lines.length - 1} lines for ${visible} visible rows`);
      assert(lines.slice(1).every((line) => line.split("\t").length === 6), "every copied line carries the six columns");
      assert(/copied/i.test(afterCopy.notice), `copy must report what it delivered: ${JSON.stringify(afterCopy.notice)}`);
      assert(visible === open.gridKeys.length, `nothing may be hidden at the end of the journey: ${visible} of ${open.gridKeys.length}`);
      await capture(page, "s13-copied-and-found", reportEvidenceDir);
      return {
        reflectionId: sixthId,
        activityId: edited.id,
        bands: open.bandNodes.map((node) => node.key),
        commands,
        findCount: searched.find.count,
        copiedLines: lines.length - 1,
        copyNotice: afterCopy.notice,
        clipboardCaptured: "page-side clipboard sink (the command and its filtering are the product's)",
      };
    });

    await scenario("S14", "print preview: the report document carries the paper, the collapsed node and the merge marks", async () => {
      // p.20 steps 4-7: collapse the nodes "as you would like the information to be displayed in
      // the printout", open the preview, and print; p.114 adds the HTML output and the
      // magnify/reduce pair. The preview is a document of its own, so every claim here is measured
      // inside that document rather than in the dialog behind it.
      assert(s13 && s13.reflectionId, "S13 must leave a reflection with differences to preview");
      // One difference under the default "Group changes by: Activity" is one band node, and a single
      // node cannot show the split the reference describes: collapsing it collapses everything. The
      // second difference is made the way S2b and S13 make one -- a real PATCH on the reflection over
      // the API the grid reads -- with the duration taken from the activity's own value so the edit is
      // never a no-op that leaves the grid unchanged.
      const second = await page.evaluate(`(async () => {
        const reflection = ${JSON.stringify(s13.reflectionId)};
        const list = await fetch("/api/projects/" + encodeURIComponent(reflection) + "/p6/activities").then((r) => r.json());
        const items = (list.activities ?? []).map((item) => item.activity).filter(Boolean);
        items.sort((a, b) => String(a.activity_id).localeCompare(String(b.activity_id)));
        const activity = items[1];
        if (!activity) return { ok: false, reason: "the reflection has a single activity to group" };
        const base = Number(activity.duration_value);
        const response = await fetch(
          "/api/projects/" + encodeURIComponent(reflection) + "/p6/activities/" + encodeURIComponent(activity.activity_id),
          {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              contract_version: "p6-activity-master-api.v1",
              expected_revision: activity.record_revision,
              name: activity.name,
              duration_value: (Number.isFinite(base) ? base : 1) + 3,
              duration_unit: activity.duration_unit ?? "d",
              wbs_id: activity.wbs_id,
              duration_type: activity.duration_type ?? "fixed",
              cost_account_id: activity.cost_account_id ?? null,
            }),
          },
        );
        return { ok: response.status === 200 || response.status === 201, status: response.status, id: activity.activity_id };
      })()`, { awaitPromise: true });
      assert(second.ok, `the second band could not be created on the reflection: ${JSON.stringify(second)}`);
      const state = await openMergeDialog(page, s13.reflectionId);
      assert(state.gridKeys.length >= 1, `the previewed reflection shows no differences: ${JSON.stringify(state.gridKeys)}`);
      assert(state.bandNodes.length >= 2, `S14 needs two band nodes to split: ${JSON.stringify(state.bandNodes)}`);

      const toggled = await page.evaluate(`(() => {
        const button = document.querySelector('[data-scenario-merge-dialog] [data-scenario-band-node] [data-scenario-action="toggle-band"]');
        if (!button) return false;
        button.click();
        return true;
      })()`);
      assert(toggled, "the first band node offers no toggle control");
      await sleep(350);
      const split = await page.evaluate(dialogState);
      const closedNode = split.bandNodes.find((node) => !node.expanded);
      assert(closedNode && split.bandNodes.some((node) => node.expanded),
        `one node closed and the rest open: ${JSON.stringify(split.bandNodes)}`);
      assert(closedNode.hidden === closedNode.rows && closedNode.rows > 0,
        `the closed node hides its own rows: ${JSON.stringify(closedNode)}`);
      const visibleBefore = split.gridKeys.length - split.gridHiddenRows;
      await capture(page, "s14-one-node-collapsed", reportEvidenceDir);

      // The paper the application is set to. Where no Page Setup surface has run yet, the probe
      // plants a rule through the element applyPageSetup owns, so the report is read against a
      // page contract that is deliberately not the one it would fall back to.
      const paper = await page.evaluate(`(() => {
        const existing = document.querySelector("style[data-cubi-page-setup]");
        if (existing) return { source: "application rule", css: existing.textContent || "" };
        const style = document.createElement("style");
        style.setAttribute("data-cubi-page-setup", "true");
        style.textContent = "@media print {\\n  @page { size: A3 portrait; margin: 5mm 6mm 7mm 8mm; }\\n}";
        document.head.appendChild(style);
        return { source: "planted as applyPageSetup writes it", css: style.textContent };
      })()`);
      const declarations = (text) => ((String(text).match(/@page[^{]*\{([^}]*)\}/) ?? [null, ""])[1] || "").replace(/\s+/g, " ").trim();
      const appPaper = declarations(paper.css);
      assert(appPaper.length > 0, `there is no @page rule to print on: ${JSON.stringify(paper)}`);

      // The commands live in the menu over the grid (p.113), and the menu markup only exists while it
      // is open, so the preview is reached the way an operator reaches it. Reading the item on the way
      // in also witnesses DEC-017's own claim: with a node collapsed the command is still clickable.
      const menu = await clickDialogAction(page, "display-menu");
      const printItem = menu.displayMenu.items.find((item) => item.command === "print-preview");
      assert(printItem && printItem.disabled === false && (printItem.reason ?? "") === "",
        `print preview must be reachable with a node collapsed: ${JSON.stringify(printItem)}`);
      const previewed = await runDisplayCommand(page, "print-preview");
      assert(JSON.stringify(previewed.gridKeys) === JSON.stringify(split.gridKeys),
        "opening a preview must not change the grid behind it");
      const surface = await page.evaluate(previewState);
      assert(surface, "print preview never opened a surface");
      assert(surface.contract === "cubi-scenario-difference-report.v1", `report contract: ${surface.contract}`);
      assert(/Reflection Difference Report/.test(surface.titleTag ?? ""), `report title: ${surface.titleTag}`);
      assert(declarations(surface.styleText) === appPaper,
        `the report prints ${declarations(surface.styleText)} while the page is set to ${appPaper} (${paper.source})`);
      const previewBands = surface.bands.filter((band) => band.collapsed);
      assert(previewBands.length === 1 && previewBands[0].key === closedNode.key && previewBands[0].rows === 0,
        `the closed node must reach the paper as a node and no rows: ${JSON.stringify(surface.bands)}`);
      assert(/not printed/i.test(previewBands[0].note), `the closed node must say what it left out: ${JSON.stringify(previewBands[0])}`);
      const noteDigits = (previewBands[0].note.match(/\d+/g) ?? []).map(Number);
      assert(noteDigits[0] === closedNode.rows,
        `the note counts ${noteDigits[0]} rows for a node holding ${closedNode.rows}: ${previewBands[0].note}`);
      assert(surface.printedRows === visibleBefore,
        `the paper carries ${surface.printedRows} rows for ${visibleBefore} visible grid rows`);
      const markedBands = split.marks.filter((mark) => mark.checked && !mark.disabled).map((mark) => mark.activityId);
      const hiddenBands = new Set(split.bandNodes.filter((node) => !node.expanded).map((node) => node.key));
      const expectedMarks = split.gridKeys.filter((key) => !hiddenBands.has(key) && markedBands.includes(key)).length;
      assert(surface.mergeMarks === expectedMarks,
        `the paper marks ${surface.mergeMarks} rows, the grid ${expectedMarks}: ${JSON.stringify({ markedBands, nodes: split.bandNodes })}`);
      assert(surface.summary.length > 0 && surface.note.length > 0,
        `the surface states its own scope: ${JSON.stringify({ summary: surface.summary, note: surface.note })}`);
      await capture(page, "s14-print-preview", reportEvidenceDir);

      // p.114's HTML output. The blob and the file name the product handed the browser are the
      // measurement; the download itself is intercepted so the probe does not write to disk.
      const saved = await page.evaluate(`(() => {
        return new Promise((resolve) => {
          let captured = null;
          let download = null;
          const create = window.URL.createObjectURL.bind(window.URL);
          const click = HTMLAnchorElement.prototype.click;
          window.URL.createObjectURL = (blob) => { captured = blob; return create(blob); };
          HTMLAnchorElement.prototype.click = function () { download = this.download; };
          document.querySelector("[data-scenario-preview] [data-scenario-preview-action='save']").click();
          window.URL.createObjectURL = create;
          HTMLAnchorElement.prototype.click = click;
          if (!captured) return resolve({ ok: false, download });
          captured.text().then((text) => resolve({
            ok: true,
            download,
            type: captured.type,
            size: captured.size,
            head: text.slice(0, 15),
            page: ((text.match(/@page[^{]*\\{([^}]*)\\}/) ?? ["", ""])[1] || "").replace(/\\s+/g, " ").trim(),
          }));
        });
      })()`, { awaitPromise: true });
      assert(saved.ok === true && saved.type === "text/html" && saved.size > 0, `HTML output: ${JSON.stringify(saved)}`);
      assert(/^<!doctype html>/i.test(saved.head ?? ""), `the saved file is a document: ${JSON.stringify(saved.head)}`);
      assert(saved.page === appPaper, `the saved file prints on ${saved.page}, expected ${appPaper}`);
      assert(saved.download === surface.file && /\.html$/.test(String(saved.download)),
        `saved as ${JSON.stringify(saved.download)}, the surface names ${JSON.stringify(surface.file)}`);

      // p.114's magnify/reduce pair, measured on the same document.
      const zoom = async (action) => {
        const clicked = await page.evaluate(`(() => {
          const button = document.querySelector("[data-scenario-preview] [data-scenario-preview-action='${action}']");
          if (!button) return false;
          button.click();
          return true;
        })()`);
        assert(clicked, `the ${action} control is missing from the preview bar`);
        await sleep(250);
        return page.evaluate(previewState);
      };
      const bigger = await zoom("zoom-in");
      assert(bigger.scale === "110%" && bigger.transform.includes("scale(1.1)"),
        `magnify: ${JSON.stringify({ scale: bigger.scale, transform: bigger.transform })}`);
      assert(bigger.printedRows === surface.printedRows, "magnifying must not change what is printed");
      const back = await zoom("zoom-out");
      assert(back.scale === "100%" && back.transform.includes("scale(1)"), `reduce: ${back.scale} / ${back.transform}`);

      // The print button has to reach the report document's own print pass, not the application
      // page behind it, so the probe counts the call inside the frame instead of opening a dialog.
      const printed = await page.evaluate(`(() => {
        const frame = document.querySelector("[data-scenario-preview] [data-scenario-preview-frame]");
        const view = frame ? frame.contentWindow : null;
        if (!view) return { ok: false, reason: "the preview frame has no window" };
        view.__printed = 0;
        const style = [...view.document.querySelectorAll("style")].map((el) => el.textContent || "").join("\\n");
        view.__page = ((style.match(/@page[^{]*\\{([^}]*)\\}/) ?? ["", ""])[1] || "").replace(/\\s+/g, " ").trim();
        view.print = function () { this.__printed += 1; };
        document.querySelector("[data-scenario-preview] [data-scenario-preview-action='print']").click();
        return { ok: view.__printed === 1, printed: view.__printed, page: view.__page };
      })()`);
      assert(printed.ok, `the print pass never reached the report document: ${JSON.stringify(printed)}`);
      assert(printed.page === appPaper, `the sheet that prints carries ${JSON.stringify(printed.page)}, expected ${appPaper}`);

      const closeClicked = await page.evaluate(`(() => {
        const button = document.querySelector("[data-scenario-preview] [data-scenario-preview-action='close']");
        if (!button) return false;
        button.click();
        return true;
      })()`);
      assert(closeClicked, "the preview offers no close control");
      await sleep(250);
      assert((await page.evaluate(previewState)) === null, "close must take the preview surface away");
      await page.evaluate(`(() => {
        document.querySelector('[data-scenario-merge-dialog] [data-scenario-cancel]')?.click();
        return true;
      })()`);
      await sleep(250);
      assert((await page.evaluate(dialogState)) === null, "the dialog must close without applying anything");
      return {
        reflectionId: s13.reflectionId,
        paperSource: paper.source,
        paper: appPaper,
        collapsedNode: closedNode.key,
        collapsedNote: previewBands[0].note,
        printedRows: surface.printedRows,
        visibleRows: visibleBefore,
        mergeMarks: surface.mergeMarks,
        htmlFile: saved.download,
        htmlBytes: saved.size,
        printPassCalls: printed.printed,
        reportContract: surface.contract,
      };
    });
    // SC-33: the notes the merge service decides it owes must reach the operator, one line each, in
    // the language of the screen. The served pairing is read off the wire from the dialog's own
    // preview call, so every claim below compares the rendered block with the answer that produced
    // it — not with a copy of the wording kept inside this probe.
    const WARNING_FA_MARKERS = {
      relationship_removal_needs_baseline: ["رابطه از پروژهٔ مبدأ", "DEC-001"],
      manual_deletion_required: ["G57535-02 ص ۱۱۳", "حذف نمی‌کند"],
      no_prior_merge_baseline: ["G57535-02 ص ۲۲", "علامت نخورده"],
      scheduling_fields_updated: ["G57535-02 ص ۲۵"],
    };
    await scenario("S15", "the merge dialog shows the served warnings, one line each, in the language of the screen", async () => {
      const reflectionId = s13?.reflectionId ?? null;
      assert(reflectionId, "S13 must leave a reflection for the warning surface to be witnessed on");
      await installPreviewCapture(page);

      // English half: the block is the served sentences, in the served order, and nothing of the
      // pairing is invented by the interface.
      const seenEnglish = await previewRowCount(page, reflectionId);
      const english = await openMergeDialog(page, reflectionId);
      const enAnswer = await lastPreviewAnswer(page, reflectionId, seenEnglish + 1);
      const enWarnings = Array.isArray(enAnswer.warnings) ? enAnswer.warnings : null;
      const enKeys = Array.isArray(enAnswer.warning_keys) ? enAnswer.warning_keys : null;
      assert(enWarnings && enKeys, `the served preview carries no warning pairing: ${JSON.stringify({ warnings: enAnswer?.warnings, warning_keys: enAnswer?.warning_keys })}`);
      assert(enKeys.length === enWarnings.length, `the service sent ${enWarnings.length} sentences with ${enKeys.length} ids: ${JSON.stringify(enKeys)}`);
      // The dialog's preview request is the register's empty one, so the prior-to-merging box is
      // untouched and the rollback note is owed: "Mark the Create a copy of the source project as a
      // baseline if you would like to create a baseline in the source project" (corpus 15534-15536,
      // sheet footer `Page 22 of 61` at 15554). A leg that compared two empty lists would pass
      // without ever showing a warning, so the run has to carry at least one.
      assert(enWarnings.length >= 1, `the default preview answered with no warning at all: ${JSON.stringify(enAnswer.baseline)}`);
      assert(english.warnings.present === true, "the dialog renders no warning block although the answer carries warnings");
      assert(english.warnings.label === "Warnings", `the block's accessible name is ${JSON.stringify(english.warnings.label)}`);
      assert(JSON.stringify(english.warnings.lines.map((line) => line.text)) === JSON.stringify(enWarnings),
        `the rendered English lines are not the served sentences:\n  served:  ${JSON.stringify(enWarnings)}\n  painted: ${JSON.stringify(english.warnings.lines.map((line) => line.text))}`);
      assert(JSON.stringify(english.warnings.lines.map((line) => line.id)) === JSON.stringify(enKeys),
        `the items do not carry the ids the answer paired with them: served ${JSON.stringify(enKeys)}, painted ${JSON.stringify(english.warnings.lines.map((line) => line.id))}`);
      await capture(page, "s15-warnings-in-english");
      await page.evaluate(`(() => { document.querySelector('[data-scenario-merge-dialog] [data-scenario-cancel]')?.click(); return true; })()`);
      await sleep(400);

      // Persian half: the same ids on the same answer, localized from the id (DEC-008) rather than
      // pasted from the journalled English, with the dynamic parts the sentence alone knows.
      const pinned = await pinWorkspaceLanguage(page, "fa");
      assert(pinned.lang === "fa", `the workspace did not settle on fa: ${JSON.stringify(pinned)}`);
      // The patch lives on the page's own window, and a locale switch is a re-render rather than a
      // navigation — but the capture is installed defensively, because a leg that silently lost its
      // wrapper would read the *English* row again and report it as the Persian one.
      await installPreviewCapture(page);
      const seenPersian = await previewRowCount(page, reflectionId);
      const persian = await openMergeDialog(page, reflectionId);
      const faAnswer = await lastPreviewAnswer(page, reflectionId, seenPersian + 1);
      assert(Array.isArray(faAnswer.warning_keys) && faAnswer.warning_keys.length === faAnswer.warnings.length,
        `the fa preview answer lost the pairing: ${JSON.stringify({ warnings: faAnswer?.warnings, warning_keys: faAnswer?.warning_keys })}`);
      assert(faAnswer.warnings.length >= 1, "the fa preview answered with no warning at all");
      assert(persian.warnings.lines.length === faAnswer.warnings.length,
        `the Persian screen shows ${persian.warnings.lines.length} of ${faAnswer.warnings.length} served warnings`);
      assert(JSON.stringify(persian.warnings.lines.map((line) => line.id)) === JSON.stringify(faAnswer.warning_keys),
        `the fa items carry different ids than the answer paired: served ${JSON.stringify(faAnswer.warning_keys)}, painted ${JSON.stringify(persian.warnings.lines.map((line) => line.id))}`);
      assert(persian.warnings.label === "هشدارها", `the fa block's accessible name is ${JSON.stringify(persian.warnings.label)}`);
      persian.warnings.lines.forEach((line, index) => {
        const served = faAnswer.warnings[index];
        const markers = WARNING_FA_MARKERS[line.id];
        if (!markers) {
          // An id this probe has not caught up with must still be readable, so the served sentence
          // is what the item has to carry — the same fallback the dialog documents.
          assert(line.text === served, `an unknown warning id was neither kept nor labelled: ${JSON.stringify(line)}`);
          return;
        }
        assert(/[؀-ۿ]/.test(line.text), `the ${line.id} item is not rendered in Persian: ${line.text}`);
        assert(markers.every((marker) => line.text.includes(marker)),
          `the fa sentence for ${line.id} drops ${JSON.stringify(markers)}: ${line.text}`);
        assert(line.text !== served,
          `the fa screen pasted the served English sentence for ${line.id} instead of localizing the id: ${line.text}`);
        // Whatever the sentence interpolates stays: a count, a field list, a project-shaped string.
        const count = /^(\d+)/.exec(served)?.[1];
        if (count) assert(line.text.startsWith(count), `the fa sentence lost the count ${count}: ${line.text}`);
        const fields = /\): (.+)$/.exec(served)?.[1];
        if (fields) assert(line.text.includes(fields), `the fa sentence lost the field list ${fields}: ${line.text}`);
      });
      await capture(page, "s15-warnings-in-persian");
      await page.evaluate(`(() => { document.querySelector('[data-scenario-merge-dialog] [data-scenario-cancel]')?.click(); return true; })()`);
      await pinWorkspaceLanguage(page, "en");

      return {
        reflectionId,
        englishIds: enKeys,
        englishLines: enWarnings.length,
        persianIds: faAnswer.warning_keys,
        persianLines: persian.warnings.lines.map((line) => line.text),
        persianLabel: persian.warnings.label,
      };
    });

    await scenario("S6", "a reference-bundle row that stays personal still offers Create Reflection", async () => {
      await page.evaluate(`(() => {
        const dialog = document.querySelector("[data-scenario-merge-dialog]");
        if (dialog) dialog.querySelector("[data-scenario-cancel]")?.click();
        return true;
      })()`);
      await sleep(400);
      const menu = await openRowMenu(page, "CUBI-REF-001");
      const item = menu.items.find((entry) => entry.command === "scenario.create-reflection");
      assert(item, `no scenario item on the row: ${JSON.stringify(menu.items)}`);
      // CUBI-REF-001 is seeded by the reference import bundle but never registered
      // in cubi_reference_project, so it is an ordinary personal row. The shared
      // classification is the registry's answer, not a project-id pattern (SC-05).
      assert(item.disabled === false, "CUBI-REF-001 is an owned project: its Create Reflection must be enabled");
      await capture(page, "s6-second-owned-row-menu");
      await closeMenu(page);
      return { item };
    });

    await scenario("S7", "a staged shared reference row is listed apart and refuses reflection read-only", async () => {
      if (!managed?.database) {
        // Staging writes the registry row into the runtime's SQLite database, which
        // only exists when this probe started its own managed runtime. Against an
        // external CUBI_PREVIEW_URL there is nothing to stage into.
        return { __skipped: "CUBI_PREVIEW_URL points at a runtime this probe does not own, so no local database could be staged" };
      }
      const staged = stageSharedReference(managed.database);
      // The register reads its shared rows at bootstrap, so re-enter the workspace
      // through the same navigation the journey already uses.
      await page.navigate(`${url}/app?view=live`);
      const reloaded = await openRegister(page);
      const sharedRow = reloaded.rows.find((row) => row.id === SHARED_PROJECT);
      assert(sharedRow, `staged shared row missing from the register: ${JSON.stringify(reloaded.rows.map((row) => row.id))}`);
      assert(sharedRow.sharedBadge, `the ${SHARED_PROJECT} row renders without .cp-project-shared-badge: ${JSON.stringify(sharedRow.cells)}`);
      const personalRow = reloaded.rows.find((row) => row.id === "CUBI-REF-001");
      assert(personalRow && personalRow.sharedBadge === false, "CUBI-REF-001 must stay an unbadged personal row");
      // The two lists the register merges, read from the same session the browser
      // holds: the shared build is listed apart and absent from the personal list.
      const lists = await page.evaluate(`(async () => {
        const ids = async (path) => {
          const payload = await fetch(path).then((response) => response.json());
          return (payload.projects ?? payload).map((row) => row.project_id ?? row.id ?? String(row));
        };
        return { shared: await ids("/api/shared-projects"), personal: await ids("/api/projects") };
      })()`, { awaitPromise: true });
      assert(lists.shared.includes(SHARED_PROJECT), `GET /api/shared-projects: ${JSON.stringify(lists.shared)}`);
      assert(!lists.personal.includes(SHARED_PROJECT), `GET /api/projects must not list the shared build: ${JSON.stringify(lists.personal)}`);
      await capture(page, "s7-shared-row-in-register");

      const menu = await openRowMenu(page, SHARED_PROJECT);
      const item = menu.items.find((entry) => entry.command === "scenario.create-reflection");
      assert(item, `no scenario item on the shared row: ${JSON.stringify(menu.items)}`);
      assert(item.disabled === true, `Create Reflection on a shared row must be disabled: ${JSON.stringify(item)}`);
      assert(item.reason === SHARED_READ_ONLY_REASON, `disabled reason: ${item.reason}`);
      await capture(page, "s7-shared-row-menu-disabled");
      const rowsBefore = reloaded.rows.length;
      // Even a forced click on the disabled control must not reach the create path.
      const forced = await page.evaluate(`(() => {
        const button = document.querySelector('.cp-context-menu-portal[data-context-menu-kind="project-row"] [data-activity-menu-command="scenario.create-reflection"]');
        if (!button) return "missing";
        button.dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true }));
        return Boolean(button.hasAttribute("disabled"));
      })()`);
      await sleep(1500);
      const afterForced = await page.evaluate(registerState);
      assert(forced === true, `the shared row's Create Reflection was not a disabled control: ${forced}`);
      assert(!afterForced.rows.find((row) => row.id === `${SHARED_PROJECT}-R1`), "a forced click created a reflection row");
      assert(afterForced.notice?.state !== "ok", `a forced click produced a success notice: ${JSON.stringify(afterForced.notice)}`);
      assert(afterForced.rows.length === rowsBefore, `register row count changed after the forced click: ${rowsBefore} -> ${afterForced.rows.length}`);
      await closeMenu(page);

      // The menu is not the only door: the service itself refuses the same source,
      // with the capability answer rather than a role denial (DEC-013). This session
      // signs in as the project-administrator persona, so a project grant exists.
      const refusal = await page.evaluate(`(async () => {
        const created = await fetch("/api/projects/${SHARED_PROJECT}/scenario/reflections", {
          method: "POST",
          headers: { "content-type": "application/json" },
          // Exactly the body the workspace's own ScenarioClient sends (DEC-011).
          body: JSON.stringify({}),
        });
        const payload = await created.json();
        const listed = await fetch("/api/projects/${SHARED_PROJECT}/scenario/reflections");
        const list = await listed.json();
        const personal = await fetch("/api/projects").then((response) => response.json());
        return {
          status: created.status,
          payload,
          listStatus: listed.status,
          reflections: Array.isArray(list.reflections) ? list.reflections : null,
          personalIds: (personal.projects ?? personal).map((row) => row.project_id ?? row.id ?? String(row)),
        };
      })()`, { awaitPromise: true });
      assert(refusal.status === 403, `service status for a shared source: ${refusal.status} ${JSON.stringify(refusal.payload)}`);
      assert(refusal.payload.code === "SCENARIO_SHARED_REFERENCE_READ_ONLY", `service code: ${JSON.stringify(refusal.payload)}`);
      assert(refusal.payload.message_key === "error.scenario_shared_reference_read_only", `message_key: ${refusal.payload.message_key}`);
      assert(refusal.payload.detail?.source_project_id === SHARED_PROJECT, `detail: ${JSON.stringify(refusal.payload.detail)}`);
      assert(!/project\.admin|permission/i.test(refusal.payload.message ?? ""), `the answer must not read as a role denial: ${refusal.payload.message}`);
      assert(refusal.listStatus !== 200 || (refusal.reflections ?? []).length === 0,
        `the refused source lists reflections: ${JSON.stringify(refusal.reflections)}`);
      assert(!refusal.personalIds.includes(`${SHARED_PROJECT}-R1`),
        "the refusal left a half-created reflection behind in the personal list");
      // The deliberate refusal is part of this scenario, not a regression. SC-36 added a second door
      // on the same command: the click now reads the source's baselines before it may create, and that
      // read answers the very same capability refusal for the very same reason, so it is tagged here
      // rather than left to read as an unexplained 4xx.
      for (const failure of apiFailures) {
        if (failure.url.includes(`/${SHARED_PROJECT}/scenario/reflections`)
          || failure.url.includes(`/${SHARED_PROJECT}/scenario/copy-baselines`)) {
          failure.expected = "S7: the shared reference refusal is asserted, not a regression";
        }
      }
      return {
        staged,
        database: managed.database,
        sharedList: lists.shared,
        menuItems: menu.items,
        service: { status: refusal.status, code: refusal.payload.code, message: refusal.payload.message, detail: refusal.payload.detail },
        reflectionsAfter: refusal.reflections,
        registerRows: { before: rowsBefore, after: afterForced.rows.length },
      };
    });

    // S16 is last on purpose: it leaves the workspace in Persian, and every scenario above it judges
    // English literals. It is the half SC-18 left owed — the fix-log pins both locales in
    // apps/web/src/scenario-merge-dialog.test.ts, but nothing had read the notice off a painted page in
    // either, and the Persian one is the sentence the operator in question actually sees.
    // Help p.23: “We suggest opening and scheduling the source project after merging changes into it.”
    await scenario("S16", "the same applied merge paints the post-merge instruction in Persian", async () => {
      const pinned = await pinWorkspaceLanguage(page, "fa");
      const before = await page.evaluate(registerState);
      assert(before.headers.length > 0, "the register lost its headers when the locale changed");
      const known = before.rows.map((row) => row.id);

      await openRowMenu(page, "preview-rps-01");
      await clickCreateReflection(page);
      await page.waitFor(
        `Boolean(document.querySelector('[data-scenario-operation-notice][data-state="ok"]'))`,
        "register operation notice (fa)",
        30000,
      );
      await sleep(1200);
      const created = await page.evaluate(registerState);
      assert(created.notice?.text.startsWith("بازتاب ساخته شد"),
        `the fa create notice is not the localized line: ${created.notice?.text}`);
      const row = created.rows.find((entry) => !known.includes(entry.id));
      assert(row, `no new register row appeared in fa; rows=${JSON.stringify(created.rows.map((e) => e.id))}`);
      const faReflection = row.id;

      // A fresh copy is identical to its source, so the difference is made the way S2b makes one: a real
      // PATCH on the reflection, through the same endpoint the activity editor uses.
      const edited = await page.evaluate(`(async () => {
        const list = await fetch("/api/projects/" + encodeURIComponent(${JSON.stringify(faReflection)}) + "/p6/activities").then((r) => r.json());
        const items = (list.activities ?? []).map((item) => item.activity).filter(Boolean);
        items.sort((a, b) => String(a.activity_id).localeCompare(String(b.activity_id)));
        const activity = items[0];
        if (!activity) return { ok: false, reason: "no activities on the reflection" };
        const response = await fetch(
          "/api/projects/" + encodeURIComponent(${JSON.stringify(faReflection)}) + "/p6/activities/" + encodeURIComponent(activity.activity_id),
          {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              contract_version: "p6-activity-master-api.v1",
              expected_revision: activity.record_revision,
              name: activity.name,
              duration_value: 11,
              duration_unit: activity.duration_unit ?? "d",
              wbs_id: activity.wbs_id,
              duration_type: activity.duration_type ?? "fixed",
              cost_account_id: activity.cost_account_id ?? null,
            }),
          },
        );
        return { ok: response.status === 200 || response.status === 201, status: response.status, id: activity.activity_id };
      })()`, { awaitPromise: true });
      assert(edited.ok, `fa reflection activity PATCH failed: ${JSON.stringify(edited)}`);

      await openMergeDialog(page, faReflection);
      let state = await page.evaluate(dialogState);
      if (state.merge.disabled) {
        state = await clickDialogAction(page, "select-all");
      }
      assert(state.merge.disabled === false, `Merge Changes stayed disabled in fa: ${JSON.stringify(state.merge)}`);
      await installMergeCapture(page);
      // The capture array is cumulative across the run, and by now it holds the English apply too, so the fa
      // answer is selected by the reflection it belongs to rather than by position.
      const netFa = observeMergeApply(page);
      await page.evaluate(`(() => {
        document.querySelector("[data-scenario-merge-dialog] [data-scenario-merge]")?.click();
        return true;
      })()`);
      // Locale-free ending detection: the dialog unmounts on success, and stays open with its own refusal.
      const ending = await page.evaluate(`(async () => {
        const deadline = Date.now() + 30000;
        while (Date.now() < deadline) {
          const dialog = document.querySelector("[data-scenario-merge-dialog]");
          if (!dialog || !dialog.open) return { applied: true };
          await new Promise((resolve) => setTimeout(resolve, 250));
        }
        const dialog = document.querySelector("[data-scenario-merge-dialog]");
        return { applied: false, notice: (dialog?.querySelector("[data-scenario-notice]")?.textContent || "").trim() };
      })()`, { awaitPromise: true });
      assert(ending.applied === true, `the fa merge neither applied nor refused: ${JSON.stringify(ending)}`);

      const painted = await readPaintedNotice(page);
      const captured = await page.evaluate(`(() => (window.__sch18Merge || []).slice())()`);
      const faState = await mergeCaptureState(page);
      const forFa = (rows) => rows.filter((row) => decodeURIComponent(String(row.url ?? "")).includes(faReflection));
      const pageFa = forFa(captured).pop() ?? null;
      const cdpFa = await waitForNetworkMergeRow(netFa, pageFa ? 1500 : 8000);
      netFa.detach();
      const apply = pageFa ?? cdpFa ?? null;
      const applyVia = pageFa && cdpFa ? "both" : pageFa ? "page" : cdpFa ? "cdp" : null;
      assert(apply && apply.status === 200,
        `no fa 200 apply answer on either door: ${JSON.stringify({ apply, via: applyVia, state: faState,
          pageRows: forFa(captured).length, cdpRows: netFa.rows.length })}`);
      const answer = apply.body ?? {};
      assert((answer.next_action_keys ?? []).includes("open_and_schedule_source"),
        `the fa apply answer carries no p.23 instruction id (“We suggest opening and scheduling the source project after merging changes into it.”): ${JSON.stringify(answer.next_action_keys)}`);
      assert(answer.source?.project_id === "preview-rps-01", `fa merge source: ${JSON.stringify(answer.source)}`);
      assert(painted.nodes === 1, `the fa register paints ${painted.nodes} operation notices`);
      assert(painted.state === "ok" && painted.role === "status",
        `fa notice state/role: ${JSON.stringify({ state: painted.state, role: painted.role })}`);
      assert(painted.insideRegister, `the fa notice is not inside the register: ${JSON.stringify(painted)}`);
      const expected = expectedMergeNotice("fa", answer);
      assert(painted.text === expected,
        `the painted fa sentence differs from the client's own line:\n  painted:  ${painted.text}\n  expected: ${expected}`);
      assert(painted.text.includes(NEXT_ACTION_SENTENCES.fa.open_and_schedule_source),
        "p.23's instruction (“We suggest opening and scheduling the source project after merging changes into it.”) is absent from the painted fa notice");
      assert(!/Merge applied/.test(painted.text),
        `the painted notice still carries the English head: ${painted.text}`);
      // The service's sentences are journalled English with a Help citation attached
      // (scenario_merge.py:2013-2021). Painting one in Persian would look like a pass to anyone who only
      // checked "is there advice", so the citation and the served wording are ruled out explicitly: the
      // localization must come from the id, which is what DEC-014 means.
      assert(!/G57535-02|Open and schedule the source project/.test(painted.text),
        `the fa notice pasted the served English sentence instead of localizing the id: ${painted.text}`);
      // The durability read S5b makes, repeated here: the refresh the apply triggers is locale-independent, so
      // a Persian line that only survived until the repaint would be a pass this witness must not award.
      await sleep(2500);
      const againFa = await page.evaluate(`(() => {
        const nodes = [...document.querySelectorAll("[data-scenario-operation-notice]")];
        const node = nodes[0] ?? null;
        const register = document.querySelector("[data-project-register]");
        return {
          nodes: nodes.length,
          connected: Boolean(node && node.isConnected),
          insideRegister: Boolean(node && register && register.contains(node)),
          state: node ? (node.dataset.state ?? null) : null,
          text: node ? (node.textContent || "").trim() : "",
        };
      })()`);
      assert(againFa.nodes === 1 && againFa.connected && againFa.insideRegister && againFa.state === "ok",
        `the painted fa notice did not survive the source refresh the apply caused: ${JSON.stringify(againFa)}`);
      assert(againFa.text === expected,
        `the fa notice changed after the repaint:\n  before: ${painted.text}\n  after:  ${againFa.text}`);
      await capture(page, "s16-post-merge-notice-fa");
      return {
        locale: pinned?.lang ?? null,
        reflectionId: faReflection,
        keys: answer.next_action_keys,
        operations: answer.counts?.operations ?? null,
        painted,
        durable: againFa,
        applyVia,
        captureState: faState,
        cdpRows: netFa.rows.map((row) => ({ url: row.url, status: row.status,
          hasBody: Boolean(row.body) && typeof row.body === "object", bodyError: row.bodyError ?? null })),
        expected,
        equal: painted.text === expected,
      };
    });

    await scenario("S17", "the register paints the Source Project column from the routes and keeps it a label", async () => {
      // SC-13 shipped the column with this page half still marked pending, and the stage that
      // tried to supply it failed inside the base clone rather than on this tree. So the claim is
      // read out of the live page here: a reflection row carries the source's Project ID in a
      // field that is read-only, an ordinary row carries nothing, and the value is the service's
      // answer twice over — the batch read the column uses and the per-row read the merge dialog
      // uses (DEC-015). The create comes from Help's own procedure, so it also witnesses that the
      // column fills whichever of its two documented answers the source's baselines produce: a dialog
      // dismissed with OK, or no dialog at all when the source has nothing to copy.
      await page.evaluate(`(() => {
        // If the probe reloaded the page, this is gone. Its survival at the end is the proof that
        // the cell filled from the create's own re-read (main.ts's prefetchScenarioSourceLinks
        // after refreshProjects), not from a page the probe refreshed.
        window.__sc42NoReload = "set-before-create";
        return true;
      })()`);
      const before = await page.evaluate(registerState);
      await openRowMenu(page, "preview-rps-01");
      // Help's procedure for this click has two documented answers (SC-36 quotes it above), and
      // whichever applies is driven here rather than assumed: by now S8 has left a real baseline in
      // this source, so the click answers with the Copy Baselines dialog before any row exists.
      // Going through SC-36's helper is what keeps S17 the journey an operator takes; clicking the
      // menu item and then waiting for a row waits on a dialog nobody dismissed, and the register
      // keeps its notice for the whole session, so "an ok notice is on screen" cannot say that THIS
      // click created anything.
      const create = await clickCreateReflection(page);
      assert(CREATE_NOTICE_HEADS.some((head) => String(create.notice?.text || "").startsWith(head)),
        `the create did not answer with a success line: ${JSON.stringify(create.notice)}`);
      const known = before.rows.map((row) => row.id);
      const created = await page.waitFor(
        `(() => {
          const known = ${JSON.stringify(known)};
          const row = [...document.querySelectorAll("[data-project-row]")]
            .find((entry) => !known.includes(entry.dataset.projectRow));
          return row ? row.dataset.projectRow : null;
        })()`,
        "the new reflection row in the register",
        20000,
      );
      const newId = String(created);
      assert(newId !== "null", `no new register row appeared after Create Reflection: ${JSON.stringify(known)}`);
      // The column is prefetched after the list is re-read, so the cell has to arrive in this same
      // document. Waiting on the cell, rather than sleeping, keeps the witness a fact about the
      // product's own timing and not the probe's patience.
      await page.waitFor(
        `Boolean(document.querySelector('[data-project-row=${JSON.stringify(newId)}] [data-project-source-link]'))`,
        "the Source Project cell for the new reflection",
        15000,
      );
      const column = await page.evaluate(sourceColumnState);
      assert(column.headerIndex >= 0, `the register has no Source Project header to fill: ${JSON.stringify(column.headers)}`);
      const mine = column.cells.find((cell) => cell.id === newId);
      assert(mine && mine.kind === "link", `the new reflection row has no source cell: ${JSON.stringify(mine)}`);
      assert(mine.cellIndex === column.headerIndex,
        `the cell sits at ${mine.cellIndex}, the header names ${column.headerIndex}: ${JSON.stringify(column.headers)}`);
      assert(mine.text === "preview-rps-01", `the cell shows ${JSON.stringify(mine.text)}, not the source's Project ID`);
      assert(mine.tag === "code", `the field is a ${mine.tag}, not the label the product renders`);
      assert(mine.editors.length === 0 && mine.editable === false,
        `the column is a read-only field; the cell carries ${JSON.stringify({ editors: mine.editors, editable: mine.editable })}`);
      // Several reflections may point at one source, so the column has to show the same answer on
      // more than one row — and every reflection row has to show one, while no ordinary project row
      // may invent a source of its own.
      const linked = column.cells.filter((cell) => cell.kind === "link");
      assert(linked.length >= 2, `only ${linked.length} row(s) name a source: ${JSON.stringify(linked.map((cell) => cell.id))}`);
      assert(linked.every((cell) => cell.text === "preview-rps-01"),
        `a row names a source the register did not reflect: ${JSON.stringify(linked.map((cell) => [cell.id, cell.text]))}`);
      // S16 leaves the workspace Persian, so the status label is read in the locale the register is
      // actually painted in and compared exactly — the label the product's own status table gives.
      assert(column.locale, `the register's status header names neither locale: ${JSON.stringify(column.headers)}`);
      const whatIf = WHAT_IF_LABEL[column.locale];
      assert(mine.status === whatIf, `the new row's status cell is ${JSON.stringify(mine.status)}, not the ${column.locale} label ${JSON.stringify(whatIf)}`);
      assert(linked.every((cell) => cell.status === whatIf),
        `a Source Project cell on a row that is not a reflection: ${JSON.stringify(linked.filter((cell) => cell.status !== whatIf).map((cell) => [cell.id, cell.status]))}`);
      const ordinary = column.cells.filter((cell) => ["preview-nse-02", "CUBI-REF-001", "preview-rps-01"].includes(cell.id));
      assert(ordinary.length === 3 && ordinary.every((cell) => cell.kind === "empty" && cell.cellIndex === column.headerIndex),
        `an ordinary row is not showing the empty field: ${JSON.stringify(ordinary)}`);
      // The column's own repaint is what SC-42 had to protect: the create's success sentence is
      // mounted inside the register section this repaint replaces, so the sentence the operator is
      // still reading has to survive the cell that arrived a moment later.
      const heldAfter = await page.evaluate(`((heads) => {
        const nodes = [...document.querySelectorAll("[data-scenario-operation-notice]")];
        const clean = (node) => (node.textContent || "").replace(/\\s+/g, " ").trim();
        const node = nodes.find((entry) => heads.some((head) => clean(entry).startsWith(head)));
        if (!node) return null;
        const register = node.closest("[data-project-register]");
        return {
          state: node.dataset.state ?? null,
          text: clean(node),
          noticeNodes: nodes.length,
          inRegister: Boolean(register),
          sourceCells: register ? register.querySelectorAll("[data-project-source-link]").length : 0,
        };
      })(${JSON.stringify(CREATE_NOTICE_HEADS)})`);
      assert(heldAfter && heldAfter.inRegister && heldAfter.text === String(create.notice.text).replace(/\s+/g, " ").trim(),
        `the column repaint erased the create's own notice: ${JSON.stringify({ held: heldAfter, painted: create.notice })}`);
      assert(heldAfter.sourceCells >= 2,
        `the notice survives in a register whose column never filled: ${JSON.stringify(heldAfter)}`);
      await capture(page, "s17-source-project-column");

      // Read-only, tested as an operator would test it: the cell is double-clicked and the column
      // is read again. Whatever the register does with editing elsewhere, this field may not open one.
      const doubled = await page.evaluate(`(() => {
        const held = document.querySelector('[data-project-row=${JSON.stringify(newId)}] [data-project-source-link]');
        if (!held) return false;
        held.dispatchEvent(new MouseEvent("dblclick", { bubbles: true, cancelable: true }));
        return true;
      })()`);
      assert(doubled, "the source cell disappeared before the read-only check");
      await sleep(400);
      const stillMine = (await page.evaluate(sourceColumnState)).cells.find((cell) => cell.id === newId);
      assert(stillMine.kind === "link" && stillMine.text === mine.text && stillMine.editors.length === 0
        && stillMine.editable === false,
        `double-clicking the field turned it into something else: ${JSON.stringify(stillMine)}`);

      // DEC-014's single authority, measured in the page: the painted cell, the batch route that
      // feeds the column, and the per-row route the dialog reads are one answer about one record.
      const routes = await page.evaluate(`(async () => {
        const id = ${JSON.stringify(newId)};
        const perRow = await fetch("/api/projects/" + encodeURIComponent(id) + "/scenario", { credentials: "same-origin" });
        const batch = await fetch("/api/scenario/source-links?projects=" + encodeURIComponent(id + ",preview-nse-02"), { credentials: "same-origin" });
        return {
          perRowStatus: perRow.status, perRow: await perRow.json().catch(() => null),
          batchStatus: batch.status, batch: await batch.json().catch(() => null),
        };
      })()`, { awaitPromise: true });
      assert(routes.perRowStatus === 200 && routes.batchStatus === 200,
        `the two reads disagree about existing: ${JSON.stringify({ perRowStatus: routes.perRowStatus, batchStatus: routes.batchStatus })}`);
      assert(routes.perRow.kind === "scenario_reflection" && routes.perRow.scenario
        && routes.perRow.scenario.source_project_id === mine.text,
        `the per-row scenario read is not the cell: ${JSON.stringify(routes.perRow && routes.perRow.scenario)}`);
      assert(routes.batch.kind === "scenario_source_links" && routes.batch.links[newId]
        && routes.batch.links[newId].source_project_id === mine.text,
        `the batch route is not the cell: ${JSON.stringify(routes.batch && routes.batch.links)}`);
      assert(routes.batch.unlinked.includes("preview-nse-02") && !("preview-nse-02" in routes.batch.links),
        `the batch route puts a source under an ordinary row: ${JSON.stringify(routes.batch.unlinked)}`);
      const survived = await page.evaluate(`(() => window.__sc42NoReload === "set-before-create")()`);
      assert(survived === true, "the column only filled after a reload, which is not the product's own refresh path");
      return {
        sourceProjectId: "preview-rps-01",
        createFork: create.fork,
        registerLocale: column.locale,
        whatIfLabel: whatIf,
        baselinesMarked: create.marks.length,
        noticeSurvivedRepaint: true,
        noticeState: heldAfter.state,
        noticeNodes: heldAfter.noticeNodes,
        reflectionId: newId,
        cellText: mine.text,
        cellTag: mine.tag,
        headerIndex: column.headerIndex,
        reflectionRowsLinked: linked.length,
        ordinaryCellsEmpty: ordinary.length,
        editorsInCell: mine.editors.length,
        doubleClickOpenedAnEditor: stillMine.editors.length > 0 || stillMine.editable,
        perRowRouteAgrees: true,
        batchRouteAgrees: true,
        noPageReload: true,
      };
    });
  } catch (error) {
    threw = error;
    throw error;
  } finally {
    if (report) {
      // The verdict fields are computed from the records at write time. A summary typed beside the
      // scenario list is the one number in a bundle that can be wrong while every row in it is right,
      // and `failed` counts every non-pass record on purpose: a leg that found no surface to witness
      // is a skip, and a skip must not read as green to the gate.
      const expected = apiFailures.filter((entry) => entry.expected);
      const unexpected = apiFailures.filter((entry) => !entry.expected);
      report.passed = scenarios.filter((entry) => entry.status === "pass").length;
      report.failed = scenarios.filter((entry) => entry.status !== "pass").length;
      report.skipped = scenarios.filter((entry) => entry.status === "skipped").length;
      // The journey asserts deliberate refusals (S7's 403, S9's 409), and those rows stay in the
      // bundle under their own key rather than being dropped: splitting them from a real regression is
      // what lets an empty `apiFailures` mean "nothing unexpected answered 4xx/5xx".
      report.expectedApiFailures = expected;
      report.apiFailures = unexpected;
      const clean = appsWebStatusAtCapture.length === 0 && exceptions.length === 0 && consoleErrors.length === 0;
      report.status = !threw && clean && unexpected.length === 0 && scenarios.length > 0 && report.failed === 0
        ? "passed"
        : "failed";
      const json = JSON.stringify(report, null, 2);
      writeFileSync(join(outDir, "projects-scenario-evidence.json"), json);
      copyFileSync(join(outDir, "projects-scenario-evidence.json"), join(evidenceDir, "projects-scenario-evidence.json"));
      log(`\nEvidence: ${evidenceDir}`);
      log(`status ${report.status} pass ${report.passed} nonpass ${report.failed} skipped ${report.skipped} `
        + `exceptions ${exceptions.length} consoleErrors ${consoleErrors.length} `
        + `apiFailures ${unexpected.length} expected ${expected.length} dirty ${appsWebStatusAtCapture.length}`);
      bundleWritten = true;
    }
    if (managed) managed.stop();
  }
  if (threw) throw threw;
  // Resolving is not the same as being green: a run can finish every leg and still carry a page
  // exception or a skip, and those are recorded in the bundle's summary. Exit on the summary.
  return report?.status ?? "harness-error";
}

main().then(
  (status) => {
    if (status === "passed") {
      log("\nALL SCENARIOS PASSED");
      process.exit(0);
    }
    log(`\nWITNESS NOT GREEN: the bundle's own summary says status=${status}`);
    process.exit(1);
  },
  (error) => {
    log(`\nE2E FAILED: ${error?.message ?? error}`);
    log(`exceptions: ${JSON.stringify(exceptions, null, 2)}`);
    log(`apiFailures: ${JSON.stringify(apiFailures, null, 2)}`);
    log(`consoleErrors: ${JSON.stringify(consoleErrors, null, 2)}`);
    // A death before the report object is built leaves the artifact directory empty, and an empty
    // directory reads as "the harness never ran" rather than as this run's actual failure. Record the
    // shape the gate understands, with a status that can never be mistaken for a witness.
    if (!bundleWritten) {
      const json = JSON.stringify({
        contract: "cubi-scenario-register-mount.v9",
        status: "harness-error",
        error: String(error?.message ?? error),
        gitHead: gitHead(),
        testedCodeSha,
        appsWebStatusAtCapture,
        appsWebLockfileChurn,
        scenarios,
        exceptions,
        consoleErrors,
        apiFailures: apiFailures.filter((entry) => !entry.expected),
        expectedApiFailures: apiFailures.filter((entry) => entry.expected),
        passed: scenarios.filter((entry) => entry.status === "pass").length,
        failed: scenarios.filter((entry) => entry.status !== "pass").length,
        skipped: scenarios.filter((entry) => entry.status === "skipped").length,
        capturedAt: new Date().toISOString(),
      }, null, 2);
      writeFileSync(join(outDir, "projects-scenario-evidence.json"), json);
      copyFileSync(join(outDir, "projects-scenario-evidence.json"), join(evidenceDir, "projects-scenario-evidence.json"));
      log(`harness-error bundle written: ${join(evidenceDir, "projects-scenario-evidence.json")}`);
    }
    process.exit(1);
  },
);
