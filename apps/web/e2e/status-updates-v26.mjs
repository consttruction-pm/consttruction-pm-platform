#!/usr/bin/env node
/**
 * PCT-001 witness — the Approvals workflow Help v26 Ch. 11 prints, run through the window Ch. 14
 * describes, in real Chrome against the served app over the real routes.
 *
 * Help basis (Oracle Primavera P6 Professional Help v26, G57535-02):
 *   - Ch. 11 "Approvals (P6 EPPM Only)", printed "Page 6 of 31" to "Page 8 of 31" (pages.txt:23299
 *     approve or reject, :23317 override, :23343 hold, :23361 discussion): "Choose Tools, Approvals,
 *     Status Updates.", Group By (Project, Resource, Review), "select whether to view Pending, Held,
 *     or Rejected status updates", "click View More to see all the changes", "Select one or more
 *     status update cards, then click Approve … or click Reject", the override procedure ("In the New
 *     column, modify the values … mark the Notify Team Member by Email checkbox … Click Override …
 *     After you have changed the data entered for the update, you can later approve the update"), the
 *     hold procedure ("Select to view Pending status updates … click Hold", "You can remove a hold
 *     from status updates in the Held view"), and the three refusals ("projects that are checked out,
 *     projects that are opened exclusively by another user, or if you are working in offline mode").
 *   - Ch. 14 "Status Updates dialog box (P6 EPPM only)", printed "Page 169 of 187": Search, Group By,
 *     the Project List which "shows the number of pending, held, and rejected updates for each
 *     project", the three filters, Refresh, Approve ("Applies the data from the selected status
 *     updates to the associated activities"), Reject, Hold ("only available in Pending view"), Remove
 *     Hold ("only available in Held view"), Override, Select All, Clear All, and the card's Activity
 *     ID and Name, Send Email, Discussions, Reviewers, More…, Old and New.
 *   - Ch. 14 "Override Status Updates dialog box" (printed "Page 110 of 187") and "Reject Status
 *     Updates dialog box" (printed "Page 123 of 187"): the notify checkbox, and "Reason for
 *     Rejection: Enter the reason you are rejecting the update against the relevant fields".
 *
 * What is claimed here is behaviour, not markup:
 *   S0 Ch. 11 step 1 — the entrance is Tools ▸ Approvals ▸ Status Updates, and the window that opens
 *      carries the vocabulary the route answers (three filters, three Group By values, five actions)
 *      and names the privilege its writes need;
 *   S1 the submission surface CUBI offers for the Team Member half of Ch. 11 records a card and
 *      applies nothing — the activity keeps the value it had before the submit;
 *   S2 Ch. 14's Project List prints the pending/held/rejected counts the /projects route answers;
 *   S3 Ch. 11's Group By (Project, Resource, Review) really re-reads: the group headers are the
 *      server's own keys and every card count matches the route;
 *   S4 Ch. 14's Search narrows the card list to the typed activity and the counts follow it;
 *   S5 the three views show only their own state, and a view with nothing says so;
 *   S6 Ch. 14's button rules — Hold is Pending-only, Remove Hold is Held-only — and the card moves
 *      Pending → Held → Pending through the product's own routes;
 *   S7 Ch. 14's Out-of-Date mark: the activity moved after the card was written, and the card says so;
 *   S8 Ch. 11's override procedure — edit the New column, Override, then approve later — so the value
 *      that lands on the activity is the override, not what the submitter proposed;
 *   S9 Ch. 14's Approve is the write it prints: the New column lands on the activity, the card leaves
 *      all three filters, and a Refresh legitimately shows fewer cards;
 *   S10 Ch. 11's reviewer rule stays server-side: a card the session is not assigned to refuses with
 *      the engine's own code and writes nothing;
 *   S11 Ch. 14's Reject dialog stamps a reason against the field and the activity is left alone;
 *   S12 Ch. 11's discussion procedure — all/sent/received, newest/oldest, Post — with the router's own
 *      refusal for an empty note;
 *   S13 Ch. 14's Reviewers and More… cards, and Send Email which records the request against the card
 *      and states plainly that no mail was delivered;
 *   S14 the same window in Persian, right-to-left: mirrored columns, Persian captions, nothing clipped;
 *   S15 a read-only session still reads the window, and the route refuses its writes;
 *   S16 the two error envelopes the window parses come from the router, not from the client's guess.
 *
 * Nothing is mocked and no fixture is injected. The activities, their revisions and the reviewer id
 * are whatever the preview project holds, discovered through the same routes the page calls; the
 * cards are created through POST /submit, the route the window itself uses.
 * Unless CUBI_PREVIEW_URL points at an already-running preview, the harness starts its own preview
 * process on a free port over a disposable SQLite file outside the repository.
 *
 * Captures land in the gitignored e2e/artifacts tree and are copied to CUBI_PCT001_OUT (system temp by
 * default) with a digest per PNG: two identical images across different DOM states mean a capture that
 * never painted. Nothing from this run is committed.
 *
 * Usage:
 *   node e2e/status-updates-v26.mjs
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4519 node e2e/status-updates-v26.mjs
 */

import { copyFileSync, existsSync, mkdirSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead, startManagedRuntime, pinWorkspaceLanguage } from "./preview-e2e.mjs";

const PROJECT = "preview-rps-01";
const API = `/api/projects/${PROJECT}`;
const NS = `${API}/p6/status-update`;
const CONTRACT = "p6-status-update.v1";
const PRIVILEGE = "project.add_edit_activities_except_relationships";

const root = "[data-status-update-dialog]";
const host = `${root} [data-status-update-host]`;

/** Ch. 14's five write buttons, in the order the window paints them. */
const ACTIONS = ["approve", "reject", "hold", "remove_hold", "override"];
/** The refusal codes the platform's authorization family can answer a write with (Ch. 8 precedence). */
const REFUSAL_CODES = [
  "PRIVILEGE_DENIED",
  "STATUS_UPDATE_WRITE_NOT_AUTHORIZED",
  "MODULE_ACCESS_DENIED",
  "AUTHORIZATION_DENIED",
];

const scratch = process.env.CUBI_PCT001_OUT
  || join(process.env.LOCALAPPDATA || "/tmp", "pct001", "witness");
const outDir = join(artifactsDir, "status-updates-v26");
mkdirSync(outDir, { recursive: true });
mkdirSync(scratch, { recursive: true });
for (const stale of [join(outDir, "failure.png"), join(scratch, "failure.png")]) {
  if (existsSync(stale)) rmSync(stale);
}

const stamp = Date.now().toString(36).toUpperCase();
const CARD_APPROVE = `PCT-AP-${stamp}`;
const CARD_HOLD = `PCT-HD-${stamp}`;
const CARD_REJECT = `PCT-RJ-${stamp}`;
const CARD_FOREIGN = `PCT-FR-${stamp}`;
const CARD_DRIFT = `PCT-DR-${stamp}`;
const FOREIGN_REVIEWER = `pct-not-a-reviewer-${stamp}`;
const PEER_REVIEWER = `pct-peer-${stamp}`;
/** The value the submitter proposes and the reviewer overrides it to (Help's own example arithmetic). */
const PROPOSED_PERCENT = "55";
const OVERRIDDEN_PERCENT = "70";
const PROPOSED_ACTUAL_START = "2026-12-05";
const REJECT_REASON = "field data incomplete";
const DISCUSSION_NOTE = `Witness ${stamp}: why this percent?`;
const DISCUSSION_NOTE_2 = `Witness ${stamp}: the site log agrees now.`;

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const scenarios = [];
const notes = [];
const digests = [];

/** What the seed read, so a reader can see which activity each card was written against. */
const seed = { user: null, activities: {}, cards: {} };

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
    record(id, name, "pass", details);
  } catch (error) {
    record(id, name, "fail", { error: String(error && error.stack ? error.stack : error) });
    throw error;
  }
}

/**
 * A marker that exists but was never painted proves nothing, so every assertion below first scrolls
 * the node into view and then demands a real box inside the viewport.
 */
async function painted(page, selector) {
  return page.evaluate(`(() => {
    const nodes = [...document.querySelectorAll(${JSON.stringify(selector)})];
    if (!nodes.length) return { count: 0, boxes: [] };
    nodes[0].scrollIntoView({ block: "center", inline: "nearest" });
    const boxes = nodes.map((node) => {
      const box = node.getBoundingClientRect();
      return {
        x: Math.round(box.x), y: Math.round(box.y),
        w: Math.round(box.width), h: Math.round(box.height),
        visible: box.width > 0 && box.height > 0 && box.bottom > 0 && box.top < window.innerHeight,
      };
    });
    return { count: nodes.length, boxes, viewport: { w: window.innerWidth, h: window.innerHeight } };
  })()`);
}

function assertPainted(state, label) {
  assert(state.count > 0, `${label}: no node matched`);
  assert(
    state.boxes.every((box) => box.visible),
    `${label}: a matched node was not painted ${JSON.stringify(state.boxes)} in ${JSON.stringify(state.viewport)}`,
  );
  return state.boxes[0];
}

async function setLanguage(page, locale) {
  // The shared pin drives select[data-workspace-language] and fails loudly when the product refuses
  // the locale, so a scenario can never pass on whatever language the previous run left behind.
  await pinWorkspaceLanguage(page, locale);
  await sleep(900);
}

async function capture(page, name) {
  const file = `status-updates-v26/${name}.png`;
  await page.screenshot(file);
  const source = join(artifactsDir, file);
  const bytes = readFileSync(source);
  const md5 = createHash("md5").update(bytes).digest("hex");
  copyFileSync(source, join(scratch, `${name}.png`));
  digests.push({ file: `${name}.png`, md5, bytes: bytes.length });
  return { file, md5 };
}

async function api(page, method, path, body) {
  return page.evaluate(`(async () => {
    const response = await fetch(${JSON.stringify(path)}, {
      method: ${JSON.stringify(method)},
      headers: { "Content-Type": "application/json" },
      ${body === undefined ? "" : `body: JSON.stringify(${JSON.stringify(body)}),`}
    });
    return { status: response.status, body: await response.json().catch(() => null) };
  })()`, { awaitPromise: true });
}

/** Press a control the way the operator does: it has to exist, be enabled, and be clicked. */
async function press(page, selector, label) {
  const clicked = await page.evaluate(`(() => {
    const node = document.querySelector(${JSON.stringify(selector)});
    if (!node) return "missing";
    if (node.disabled) return "disabled";
    node.scrollIntoView({ block: "center", inline: "nearest" });
    node.click();
    return "clicked";
  })()`);
  assert(clicked === "clicked", `the ${label} control is not usable: ${clicked} for ${selector}`);
  await sleep(300);
}

/** Set a field the way an operator leaves it: value first, then the events the page listens for. */
async function typeInto(page, selector, value) {
  const filled = await page.evaluate(`(() => {
    const node = document.querySelector(${JSON.stringify(selector)});
    if (!node) return "missing";
    if (node.disabled) return "disabled";
    node.scrollIntoView({ block: "center", inline: "nearest" });
    node.value = ${JSON.stringify(String(value))};
    if (node.value !== ${JSON.stringify(String(value))}) return "refused";
    node.dispatchEvent(new Event("input", { bubbles: true }));
    node.dispatchEvent(new Event("change", { bubbles: true }));
    return "changed";
  })()`);
  assert(filled === "changed", `the field ${selector} would not take "${value}": ${filled}`);
  await sleep(250);
}

/** Radios and checkboxes: the product reads the change event, so the witness dispatches it. */
async function setChoice(page, selector, label) {
  const done = await page.evaluate(`(() => {
    const node = document.querySelector(${JSON.stringify(selector)});
    if (!node) return "missing";
    if (node.disabled) return "disabled";
    node.scrollIntoView({ block: "center", inline: "nearest" });
    node.click();
    if (!node.checked) {
      node.checked = true;
      node.dispatchEvent(new Event("change", { bubbles: true }));
    }
    return "checked";
  })()`);
  assert(done === "checked", `the ${label} choice is not usable: ${done} for ${selector}`);
  await sleep(250);
}

async function waitIdle(page, label, timeout = 30000) {
  await page.waitFor(
    `(() => {
      const dialog = document.querySelector(${JSON.stringify(root)});
      if (!dialog || !dialog.open) return false;
      return !dialog.querySelector(".cp-su-busy");
    })()`,
    label,
    timeout,
  );
  await sleep(350);
}

/**
 * The first read paints the window's own chrome, so the head is the finished state here: the pane that
 * precedes it carries [data-su-loading] and has no heading at all. waitIdle alone cannot cover this
 * moment because the spinner lives in the header the loading pane has not painted yet, and a window
 * still reading answers every later query with an empty list.
 */
async function waitWindowReady(page, label, timeout = 30000) {
  await page.waitFor(
    `(() => {
      const body = document.querySelector(${JSON.stringify(host)});
      if (!body) return false;
      if (body.querySelector("[data-su-loading]")) return false;
      const heading = body.querySelector(".cp-su-head h2");
      return Boolean(heading) && (heading.textContent ?? "").trim().length > 0;
    })()`,
    label,
    timeout,
  );
  await sleep(300);
}

/**
 * Panels that read their own route (More…, Reviewers, Discussion) paint a placeholder while that
 * read is in flight, so the witness waits for the marker the finished panel prints before asserting.
 */
async function waitPanel(page, selector, label, timeout = 20000) {
  await page.waitFor(
    `(() => {
      const panel = document.querySelector(${JSON.stringify(`${host} [data-su-panel]`)});
      return Boolean(panel?.querySelector(${JSON.stringify(selector)}));
    })()`,
    label,
    timeout,
  );
  await sleep(250);
}

/**
 * The confirmation a write leaves behind is its notice, and the re-read that follows the notice is what
 * repaints the list. Waiting for the sentence, rather than only for the spinner, keeps the witness from
 * reading the previous answer as the new one.
 */
async function waitNoticeText(page, needle, label, timeout = 20000) {
  await page.waitFor(
    `(() => {
      const notice = document.querySelector(${JSON.stringify(`${host} [data-su-notice]`)});
      return Boolean(notice) && (notice.textContent ?? "").includes(${JSON.stringify(needle)});
    })()`,
    label,
    timeout,
  );
  await sleep(250);
}

async function waitNotice(page, label, timeout = 20000) {
  await waitNoticeText(page, "", label, timeout);
}

/** One painted thread entry carries the text, which is the finished re-read rather than the old one. */
async function waitThreadHas(page, needle, label, timeout = 20000) {
  await page.waitFor(
    `(() => {
      const panel = document.querySelector(${JSON.stringify(`${host} [data-su-panel="discussion"]`)});
      return [...(panel?.querySelectorAll("[data-su-entry]") ?? [])]
        .some((entry) => (entry.textContent ?? "").includes(${JSON.stringify(needle)}));
    })()`,
    label,
    timeout,
  );
  await sleep(250);
}

/** The card a route just created is in the painted list, so the next read of the list is honest. */
async function waitCardPainted(page, updateId, label, timeout = 20000) {
  await page.waitFor(
    `Boolean(document.querySelector(${JSON.stringify(`${host} [data-su-card="${updateId}"]`)}))`,
    label,
    timeout,
  );
  await sleep(250);
}

/** The whole painted surface, in the shape the assertions below read. */
async function surface(page) {
  return page.evaluate(`(() => {
    const dialog = document.querySelector(${JSON.stringify(root)});
    if (!dialog) return null;
    // Inside the dialog the host is a child, so it is looked up by its own attribute: the driver's
    // "host" constant carries the dialog prefix for the document-level queries elsewhere in this file,
    // and repeating it here would ask for a dialog inside the dialog and find nothing.
    const body = dialog.querySelector("[data-status-update-host]");
    const at = (selector) => body?.querySelector(selector) ?? null;
    const text = (selector) => (at(selector)?.textContent ?? "").trim();
    const box = (selector) => at(selector)?.value ?? null;
    const button = (action, updateId = null) => {
      // Built by concatenation: a template literal here would be interpolated by the driver's own
      // string, not by the page, and the witness would be matching a selector it never wrote.
      const extra = updateId === null ? "" : '[data-su-update="' + updateId + '"]';
      const node = body?.querySelector('[data-su-action="' + action + '"]' + extra);
      return node
        ? { disabled: Boolean(node.disabled), label: (node.textContent ?? "").trim(), title: node.title ?? "" }
        : null;
    };
    const views = [...(body?.querySelectorAll("[data-su-view]") ?? [])].map((input) => {
      const label = input.closest("label");
      return {
        view: input.dataset.suView,
        checked: input.checked,
        count: (label?.querySelector("[data-su-view-count]")?.textContent ?? "").trim(),
        // The legend's own <span> is the caption; the <b> beside it is the count Ch. 14 prints.
        text: (label?.textContent ?? "").trim(),
      };
    });
    const cards = [...(body?.querySelectorAll("[data-su-card]") ?? [])].map((card) => ({
      update_id: card.dataset.suCard,
      state: card.dataset.suCardState,
      activity_id: card.dataset.suActivity,
      outdated: Boolean(card.querySelector("[data-su-outdated]")),
      outdated_text: (card.querySelector("[data-su-outdated]")?.textContent ?? "").trim(),
      chip: (card.querySelector("[data-su-state-chip]")?.textContent ?? "").trim(),
      reviewers_line: (card.querySelector("[data-su-reviewers-line]")?.textContent ?? "").trim(),
      marked: Boolean(card.querySelector("[data-su-select]")?.checked),
      changes: [...card.querySelectorAll("[data-su-change]")].map((row) => {
        const cells = [...row.querySelectorAll("th,td")].map((cell) => (cell.textContent ?? "").trim());
        const printed = cells[2] ?? "";
        return {
          field: row.dataset.suChange,
          label: cells[0] ?? "",
          old: cells[1] ?? "",
          new: printed.replace(/reason:.*$/s, "").trim(),
          // Whitespace classes here are doubled because this body is interpolated by the driver's own
          // template literal: written single, the backslash is consumed before Chrome sees the code and
          // the page runs a character class for the letter s instead of one for whitespace.
          reason: /reason:\\s*([\\s\\S]*)$/.exec(printed)?.[1]?.trim() ?? "",
        };
      }),
    }));
    const receipt = body?.querySelector("[data-su-region='receipt']") ?? null;
    return {
      open: Boolean(dialog.open),
      direction: getComputedStyle(dialog).direction,
      heading: text(".cp-su-head h2"),
      project_label: text("[data-su-project-label]"),
      readiness: text("[data-su-region='readiness']"),
      notice: at("[data-su-notice]")
        ? { text: at("[data-su-notice]").textContent.trim(), kind: at("[data-su-notice]").className }
        : null,
      error_text: text("[data-su-region='error']"),
      project_search: box("[data-su-field='project-search']"),
      card_search: box("[data-su-field='card-search']"),
      group_by: box("[data-su-field='group-by']"),
      newest_first: Boolean(at("[data-su-field='newest-first']")?.checked),
      views,
      projects: [...(body?.querySelectorAll("[data-su-project]") ?? [])].map((row) => ({
        project_id: row.dataset.suProject,
        cells: [...row.querySelectorAll("th,td")].map((cell) => (cell.textContent ?? "").trim()),
      })),
      groups: [...(body?.querySelectorAll("[data-su-group]") ?? [])].map((group) => ({
        key: group.dataset.suGroup,
        heading: (group.querySelector("h4")?.textContent ?? "").trim(),
        cards: [...group.querySelectorAll("[data-su-card]")].map((card) => card.dataset.suCard),
      })),
      cards,
      empty_text: (body?.querySelector(".cp-calendar-empty")?.textContent ?? "").trim(),
      selected_count: text("[data-su-selected-count]"),
      actions: ${JSON.stringify(ACTIONS)}.map((action) => ({ action, ...button(action) })),
      card_buttons: ["more", "discussion", "email", "reviewers"].map((action) => ({ action, present: Boolean(button(action)) })),
      submit_button: button("open-submit"),
      refresh_button: button("refresh"),
      close_dialog_button: button("close-dialog"),
      panel: body?.querySelector("[data-su-panel]")
        ? {
            kind: body.querySelector("[data-su-panel]").dataset.suPanel,
            heading: (body.querySelector("[data-su-panel] h3")?.textContent ?? "").trim(),
            text: (body.querySelector("[data-su-panel]")?.textContent ?? "").replace(/\\s+/g, " ").trim(),
            reject_rows: [...body.querySelectorAll("[data-su-reject-reason]")].map((row) => ({
              field: row.dataset.suRejectReason,
              label: (row.querySelector("th")?.textContent ?? "").trim(),
              value: row.querySelector("input")?.value ?? null,
            })),
            override_rows: [...body.querySelectorAll("[data-su-override-field]")].map((row) => ({
              // The row carries the field name, the input inside it the update id and target the
              // client's own handler reads, so the witness describes the same pair.
              update_id: row.closest("[data-su-override-card]")?.dataset.suOverrideCard ?? null,
              field: row.dataset.suOverrideField,
              value: row.querySelector("input")?.value ?? null,
            })),
            thread_entries: [...body.querySelectorAll("[data-su-entry]")].map((entry) => ({
              entry_id: entry.dataset.suEntry,
              text: (entry.textContent ?? "").replace(/\\s+/g, " ").trim(),
            })),
            rule_label: (body.querySelector("[data-su-rule-label]")?.textContent ?? "").trim(),
            review_log: [...body.querySelectorAll("[data-su-review]")].map((row) => ({
              reviewer_id: row.dataset.suReview,
              cells: [...row.querySelectorAll("th,td")].map((cell) => (cell.textContent ?? "").trim()),
            })),
            more_dates: (body.querySelector("[data-su-more-dates]")?.textContent ?? "").replace(/\\s+/g, " ").trim(),
            more_outdated: (body.querySelector("[data-su-panel] [data-su-outdated]")?.textContent ?? "").trim(),
            post_button: (() => {
              const node = body.querySelector("[data-su-action='post']");
              return node ? { disabled: Boolean(node.disabled), label: (node.textContent ?? "").trim() } : null;
            })(),
            draft_value: body.querySelector("[data-su-field='discussion-draft']")?.value ?? null,
          }
        : null,
      receipt: receipt
        ? {
            counts: (receipt.querySelector("[data-su-batch-counts]")?.textContent ?? "").trim(),
            lines: [...receipt.querySelectorAll("[data-su-receipt]")].map((row) => ({
              update_id: row.dataset.suReceipt,
              text: (row.textContent ?? "").trim(),
            })),
          }
        : null,
    };
  })()`);
}

/** The card's change row, read by walking the painted card rather than by string-built selectors. */
async function cardChange(page, updateId, field) {
  return page.evaluate(`(() => {
    const card = [...document.querySelectorAll(${JSON.stringify(`${host} [data-su-card]`)})]
      .find((node) => node.dataset.suCard === ${JSON.stringify(updateId)});
    if (!card) return null;
    const row = [...card.querySelectorAll("[data-su-change]")].find((node) => node.dataset.suChange === ${JSON.stringify(field)});
    if (!row) return null;
    const cells = [...row.querySelectorAll("th,td")].map((cell) => (cell.textContent ?? "").trim());
    const printed = cells[2] ?? "";
    return {
      label: cells[0] ?? "",
      old: cells[1] ?? "",
      new: printed.replace(/reason:\\s*[\\s\\S]*$/, "").trim(),
      reason: /reason:\\s*([\\s\\S]*)$/.exec(printed)?.[1]?.trim() ?? "",
    };
  })()`);
}

/** Mark or unmark one card the way Ch. 11's "select one or more status update cards" does it. */
async function markCard(page, updateId, want = true) {
  const done = await page.evaluate(`(() => {
    const card = [...document.querySelectorAll(${JSON.stringify(`${host} [data-su-card]`)})]
      .find((node) => node.dataset.suCard === ${JSON.stringify(updateId)});
    if (!card) return "missing";
    const input = card.querySelector("[data-su-select]");
    if (!input) return "no checkbox";
    input.scrollIntoView({ block: "center", inline: "nearest" });
    if (input.checked !== ${JSON.stringify(want)}) {
      input.click();
      if (input.checked !== ${JSON.stringify(want)}) {
        input.checked = ${JSON.stringify(want)};
        input.dispatchEvent(new Event("change", { bubbles: true }));
      }
    }
    return "marked";
  })()`);
  assert(done === "marked", `the card ${updateId} could not be marked: ${done}`);
  await sleep(350);
  await waitIdle(page, `window idle after marking ${updateId}`);
}

async function openStatusWindow(page) {
  await page.evaluate(`(() => {
    document.querySelector(${JSON.stringify(root)})?.remove();
  })()`);
  const toolsOpen = await page.evaluate(`(() => {
    const trigger = document.querySelector('[data-desktop-menu="tools"]');
    if (!trigger) return "no tools trigger";
    trigger.click();
    const popup = document.querySelector('[data-desktop-popup="tools"]');
    return popup && !popup.hidden ? "popup open" : "popup stayed hidden";
  })()`);
  assert(toolsOpen === "popup open", `the Tools menu did not open: ${toolsOpen}`);
  // Ch. 2's command table prints Approvals as a fly-out of its own (pages.txt:3830, "Approvals >
  // Timesheets"), so Ch. 11's step 1 is two menus deep and the witness walks both.
  const submenu = await page.evaluate(`(() => {
    const trigger = document.querySelector('[data-desktop-submenu-trigger="tools.approvals"]');
    if (!trigger) return "no Approvals trigger";
    trigger.scrollIntoView({ block: "nearest", inline: "nearest" });
    trigger.click();
    const popup = document.querySelector('[data-desktop-submenu-popup="tools.approvals"]');
    return popup && !popup.hidden ? "submenu open" : "submenu stayed hidden";
  })()`);
  assert(submenu === "submenu open", `the Approvals fly-out did not open: ${submenu}`);
  const rowBox = assertPainted(
    await painted(page, '[data-desktop-command="tools.status-updates"]'),
    "Tools > Approvals > Status Updates row",
  );
  const rowLabel = await page.evaluate(`(() => {
    const node = document.querySelector('[data-desktop-command="tools.status-updates"]');
    return { text: (node?.textContent ?? "").trim(), disabled: Boolean(node?.disabled) };
  })()`);
  assert(!rowLabel.disabled, `the Approvals row is disabled: ${JSON.stringify(rowLabel)}`);
  await page.evaluate(`(() => {
    document.querySelector('[data-desktop-command="tools.status-updates"]').click();
  })()`);
  await page.waitForSelector(`${root}[open]`, "Status Updates window", 20000);
  await waitWindowReady(page, "first window read painted the window");
  await waitIdle(page, "first window read settled");
  return { rowBox, rowLabel };
}

async function closeStatusWindow(page) {
  await page.evaluate(`(() => {
    const dialog = document.querySelector(${JSON.stringify(root)});
    if (!dialog) return;
    dialog.querySelector('[data-su-action="close-dialog"]')?.click();
    dialog.remove();
  })()`);
  await page.waitFor(`!document.querySelector(${JSON.stringify(root)})`, "status window removed", 15000);
  await sleep(250);
}

async function sessionUser(page) {
  const result = await api(page, "GET", "/api/session");
  assert(result.status === 200, `the session read answered ${result.status}`);
  assert(typeof result.body?.user_id === "string" && result.body.user_id.length > 0, "the session names no user");
  return result.body.user_id;
}

async function activityRows(page) {
  const result = await api(page, "GET", `${API}/p6/activities`);
  assert(result.status === 200, `the activities read answered ${result.status}`);
  return (result.body?.activities ?? []).map((entry) => entry.activity ?? entry);
}

async function activityRow(page, activityId) {
  const rows = await activityRows(page);
  const row = rows.find((entry) => entry.activity_id === activityId) ?? null;
  assert(row, `${activityId} is absent from the activities route`);
  return row;
}

/** POST /submit, the route the window's own Submit panel calls, with the caller's proposed fields. */
async function submitCard(page, body) {
  const result = await api(page, "POST", `${NS}/submit`, body);
  assert(
    result.status === 201,
    `submitting ${body.update_id} answered ${result.status}: ${JSON.stringify(result.body)}`,
  );
  return result.body;
}

/**
 * The cards every later scenario reads back from the routes. Each one is written against a different
 * activity, so no scenario's receipt can be another scenario's leftover, and each carries its own
 * update id so the ledger names what it measured.
 */
async function seedCards(page) {
  const user = await sessionUser(page);
  seed.user = user;
  const rows = await activityRows(page);
  const inProgress = rows.filter((row) => /in progress/i.test(String(row.status ?? "")));
  const notStarted = rows.filter((row) => /not started/i.test(String(row.status ?? "")));
  assert(inProgress.length >= 1, `the preview project holds no In Progress activity: ${JSON.stringify(rows.map((row) => [row.activity_id, row.status]))}`);
  assert(notStarted.length >= 4, `the preview project holds too few Not Started activities: ${notStarted.length}`);
  const targets = {
    approve: inProgress[0],
    hold: notStarted[0],
    reject: notStarted[1],
    foreign: notStarted[2],
    drift: notStarted[3],
    panel: notStarted[4] ?? inProgress[1] ?? notStarted[0],
  };
  for (const [name, row] of Object.entries(targets)) {
    seed.activities[name] = {
      activity_id: row.activity_id,
      status: row.status,
      record_revision: row.record_revision,
      percent_complete: row.percent_complete ?? null,
      actual_start: row.actual_start ?? null,
    };
  }

  const approveCard = await submitCard(page, {
    activity_id: targets.approve.activity_id,
    expected_revision: targets.approve.record_revision,
    proposed: { percent_complete: PROPOSED_PERCENT, actual_start: PROPOSED_ACTUAL_START },
    approval_rule: "any",
    update_id: CARD_APPROVE,
    reviewer_ids: [user, PEER_REVIEWER],
    required_reviewer_ids: [user, PEER_REVIEWER],
  });
  const holdCard = await submitCard(page, {
    activity_id: targets.hold.activity_id,
    expected_revision: targets.hold.record_revision,
    proposed: { percent_complete: "20" },
    approval_rule: "all",
    update_id: CARD_HOLD,
    reviewer_ids: [user, PEER_REVIEWER],
    required_reviewer_ids: [user, PEER_REVIEWER],
  });
  const rejectCard = await submitCard(page, {
    activity_id: targets.reject.activity_id,
    expected_revision: targets.reject.record_revision,
    proposed: { percent_complete: "10", remaining_duration: "4" },
    approval_rule: "any",
    update_id: CARD_REJECT,
    reviewer_ids: [user],
  });
  const foreignCard = await submitCard(page, {
    activity_id: targets.foreign.activity_id,
    expected_revision: targets.foreign.record_revision,
    proposed: { percent_complete: "25" },
    approval_rule: "any",
    update_id: CARD_FOREIGN,
    reviewer_ids: [FOREIGN_REVIEWER],
    required_reviewer_ids: [FOREIGN_REVIEWER],
  });
  const driftCard = await submitCard(page, {
    activity_id: targets.drift.activity_id,
    expected_revision: targets.drift.record_revision,
    proposed: { percent_complete: "30" },
    approval_rule: "any",
    update_id: CARD_DRIFT,
    reviewer_ids: [user],
  });
  seed.cards = {
    [CARD_APPROVE]: approveCard.update,
    [CARD_HOLD]: holdCard.update,
    [CARD_REJECT]: rejectCard.update,
    [CARD_FOREIGN]: foreignCard.update,
    [CARD_DRIFT]: driftCard.update,
  };
  seed.panelActivity = targets.panel.activity_id;
  seed.panelPercent = String((targets.panel.percent_complete ?? 0)).length > 0
    ? String(Number(targets.panel.percent_complete ?? 0) + 10)
    : "10";
  notes.push(`seeded five cards against ${Object.values(targets).map((row) => row.activity_id).join(", ")}`);
  return { user, targets };
}

async function windowRead(page) {
  const result = await api(page, "GET", NS);
  assert(result.status === 200, `the window read answered ${result.status}`);
  return result.body;
}

async function cardsRead(page, query) {
  const result = await api(page, "GET", `${NS}/cards?${query}`);
  assert(result.status === 200, `the cards read (${query}) answered ${result.status}`);
  return result.body;
}

async function projectsRead(page, query = "") {
  const result = await api(page, "GET", `${NS}/projects${query ? `?${query}` : ""}`);
  assert(result.status === 200, `the projects read answered ${result.status}`);
  return result.body;
}

async function detailsRead(page, updateId) {
  const result = await api(page, "GET", `${NS}/${updateId}`);
  assert(result.status === 200, `the details read for ${updateId} answered ${result.status}`);
  return result.body;
}

function paintedCards(state) {
  return state.cards.map((card) => card.update_id);
}

function groupKeys(state) {
  return state.groups.map((group) => group.key);
}

async function main() {
  let runtime = null;
  let baseUrl = process.env.CUBI_PREVIEW_URL?.trim() || null;
  if (baseUrl) {
    log(`using the preview already running at ${baseUrl}`);
  } else {
    log("starting a disposable full-stack preview for this witness");
    runtime = await startManagedRuntime();
    baseUrl = runtime.baseUrl;
    log(`preview up at ${baseUrl} over ${runtime.database}`);
  }
  const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);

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
    const url = params.response?.url ?? "";
    if (url.includes("/api/") && params.response.status >= 500) {
      apiFailures.push({ status: params.response.status, url });
    }
  });

  const report = {
    contract: "cubi-pct001-status-updates.v1",
    baseUrl,
    gitHead: gitHead(),
    testedCodeSha: process.env.CUBI_TESTED_CODE_SHA || null,
    capturedAt: new Date().toISOString(),
    project: PROJECT,
    health,
    isolation: {
      database: health.database,
      production: health.production,
      demo_data: health.demo_data,
      read_only: health.read_only,
      mode: health.mode,
      note: runtime
        ? "the harness started this preview itself: a disposable SQLite file in the system temp directory, its path recorded from /preview/health; the shared .preview database and production are never opened"
        : "CUBI_PREVIEW_URL was supplied, so the report records the database /preview/health names for this run",
    },
    seed,
    scenarios,
    screenshots: digests,
    notes,
    exceptions,
    consoleErrors,
    apiFailures,
  };

  try {
    await page.cdp.send("Network.enable", {});
    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await sleep(400);

    await scenario("S0", "Ch. 11 step 1 — Tools > Approvals > Status Updates opens the window Ch. 14 prints", async () => {
      await loginAs(page, baseUrl, "Planner");
      // The cards every later scenario measures are written here, through the route Ch. 11's
      // "submit an update" procedure uses, so the window has five pending cards to paint.
      await seedCards(page);
      const windowBefore = await windowRead(page);
      assert(
        windowBefore.contract_version === CONTRACT,
        `the namespace answers contract ${JSON.stringify(windowBefore.contract_version)}, not ${CONTRACT}`,
      );
      assert(
        windowBefore.privilege === PRIVILEGE,
        `the window names privilege ${JSON.stringify(windowBefore.privilege)}, not ${PRIVILEGE}`,
      );
      assert(
        JSON.stringify(windowBefore.filters) === JSON.stringify(["pending", "held", "rejected"]),
        `the route's filters are ${JSON.stringify(windowBefore.filters)}`,
      );
      assert(
        JSON.stringify(windowBefore.groups) === JSON.stringify(["project", "resource", "review"]),
        `the route's Group By values are ${JSON.stringify(windowBefore.groups)}`,
      );
      assert(
        JSON.stringify(windowBefore.actions) === JSON.stringify(ACTIONS),
        `the route's actions are ${JSON.stringify(windowBefore.actions)}`,
      );
      const { rowLabel } = await openStatusWindow(page);
      const state = await surface(page);
      assert(state.open, "the window is not open");
      assert(
        state.heading.length > 0 && /status update/i.test(state.heading),
        `the window's heading is "${state.heading}"`,
      );
      assert(
        state.views.map((view) => view.view).join(",") === "pending,held,rejected",
        `the painted filters are ${JSON.stringify(state.views)}`,
      );
      assert(
        state.views.find((view) => view.checked)?.view === "pending",
        `the window did not open on Pending: ${JSON.stringify(state.views)}`,
      );
      assert(
        (state.group_by ?? "") === "project",
        `Group By opened on ${JSON.stringify(state.group_by)}`,
      );
      assert(
        state.actions.every((action) => action !== null),
        `a write button is missing: ${JSON.stringify(state.actions)}`,
      );
      assert(
        state.readiness.includes(PRIVILEGE),
        `the readiness line does not name the privilege: "${state.readiness}"`,
      );
      assert(
        [CARD_APPROVE, CARD_HOLD, CARD_REJECT, CARD_FOREIGN, CARD_DRIFT].every((id) => paintedCards(state).includes(id)),
        `a seeded card is missing from the painted Pending list: ${JSON.stringify(paintedCards(state))}`,
      );
      assert(
        state.cards.length === 5,
        `the seed left ${state.cards.length} pending cards painted, expected 5: ${JSON.stringify(paintedCards(state))}`,
      );
      for (const name of ["more", "discussion", "email", "reviewers"]) {
        assert(
          state.card_buttons.find((button) => button.action === name)?.present,
          `Ch. 14's ${name} card control is not painted: ${JSON.stringify(state.card_buttons)}`,
        );
      }
      const headingBox = assertPainted(await painted(page, `${root} .cp-su-head h2`), "window heading");
      const cardsBox = assertPainted(await painted(page, `${root} [data-su-region="cards"]`), "Status Cards list");
      await capture(page, "S0-window-open");
      report.readOnlyWindow = { review_possible: windowBefore.review_possible, refusal: windowBefore.refusal ?? null };
      return {
        heading: state.heading,
        privilege_line: state.readiness,
        views: state.views,
        group_by: state.group_by,
        actions: state.actions.map((action) => ({ action: action.action, label: action.label })),
        menu_row: rowLabel,
        headingBox,
        cardsBox,
        painted_cards: paintedCards(state),
      };
    });

    await scenario("S1", "CUBI's submission surface records a card and applies nothing to the activity", async () => {
      const before = await activityRow(page, seed.panelActivity);
      await press(page, `${host} [data-su-action="open-submit"]`, "Submit an update…");
      const panel = await surface(page);
      assert(panel.panel?.kind === "submit", `the submit panel did not open: ${JSON.stringify(panel.panel)}`);
      assert(
        /no P6 Team Member module|submission surface/i.test(panel.panel.text),
        `the panel does not say what it stands in for: "${panel.panel.text}"`,
      );
      await typeInto(page, `${root} [data-su-panel="submit"] [data-su-field="submit-activity"]`, seed.panelActivity);
      await typeInto(page, `${root} [data-su-panel="submit"] [data-su-field="submit-revision"]`, String(before.record_revision));
      await typeInto(page, `${root} [data-su-panel="submit"] [data-su-field="submit-percent"]`, seed.panelPercent);
      await typeInto(page, `${root} [data-su-panel="submit"] [data-su-field="submit-note"]`, seed.user);
      const panelBox = assertPainted(await painted(page, `${root} [data-su-panel="submit"]`), "Submit panel");
      await capture(page, "S1-submit-panel");
      await press(page, `${root} [data-su-panel="submit"] [data-su-action="confirm-submit"]`, "Submit");
      await waitNotice(page, "the submit notice painted");
      await waitIdle(page, "submit settled");
      const after = await surface(page);
      assert(
        (after.notice?.text ?? "").length > 0,
        "submitting through the panel left no notice at all",
      );
      const pending = await cardsRead(page, "state=pending&group_by=project");
      const panelCard = (pending.groups ?? []).flatMap((group) => group.cards ?? [])
        .find((card) => card.activity_id === seed.panelActivity && card.submitted_user === seed.user);
      assert(panelCard, `the panel's submit is absent from the pending read: ${JSON.stringify(pending.groups?.map((g) => g.cards?.length))}`);
      seed.panelCard = panelCard.update_id;
      // Ch. 11's procedure is about the card the reviewer then sees, so the confirmation the window
      // prints has to name that same id rather than a generic "submitted".
      assert(
        after.notice.text.includes(panelCard.update_id),
        `the notice reads "${after.notice.text}" while the route created ${panelCard.update_id}`,
      );
      const activity = await activityRow(page, seed.panelActivity);
      assert(
        String(activity.percent_complete ?? "0") === String(before.percent_complete ?? "0"),
        `a submitted-but-unapproved update moved the activity: ${before.percent_complete} -> ${activity.percent_complete}`,
      );
      // The notice arrives before the list is re-read, so the painted-card claim waits for its own
      // marker rather than for whatever the list happened to hold a moment ago.
      await waitCardPainted(page, panelCard.update_id, "the submitted card repainted in Pending");
      const repainted = await surface(page);
      assert(
        (repainted.cards ?? []).some((card) => card.update_id === panelCard.update_id),
        `the new card is not painted in Pending: ${JSON.stringify(paintedCards(repainted))}`,
      );
      await capture(page, "S1-submitted-card");
      return {
        panelBox,
        panel_activity: seed.panelActivity,
        created: panelCard.update_id,
        notice: after.notice,
        activity_before: before.percent_complete,
        activity_after: activity.percent_complete,
      };
    });

    await scenario("S2", "Ch. 14's Project List prints the route's own pending/held/rejected counts", async () => {
      // Re-read first: S1 added a card through the panel, and the counts below are only a parity
      // claim if the painted list is the one the routes currently answer.
      await press(page, `${host} [data-su-action="refresh"]`, "Refresh");
      await waitIdle(page, "window re-read for the count parity");
      const projects = await projectsRead(page);
      const row = (projects.projects ?? []).find((entry) => entry.project_id === PROJECT);
      assert(row, `the projects route does not list ${PROJECT}: ${JSON.stringify(projects)}`);
      const state = await surface(page);
      const paintedRow = state.projects.find((entry) => entry.project_id === PROJECT);
      assert(paintedRow, `the Project List omits ${PROJECT}: ${JSON.stringify(state.projects)}`);
      // The row prints Project | Pending | Held | Rejected in that order.
      assert(
        paintedRow.cells.length >= 4,
        `the Project List row is not Ch. 14's four columns: ${JSON.stringify(paintedRow.cells)}`,
      );
      assert(
        Number(paintedRow.cells[1]) === row.pending
          && Number(paintedRow.cells[2]) === row.held
          && Number(paintedRow.cells[3]) === row.rejected,
        `the Project List says ${JSON.stringify(paintedRow.cells)} while /projects says ${JSON.stringify(row)}`,
      );
      for (const view of state.views) {
        const routeCount = row[view.view];
        assert(
          Number(view.count) === routeCount,
          `the ${view.view} filter reads ${view.count} while the project row reads ${routeCount}`,
        );
      }
      const listBox = assertPainted(await painted(page, `${root} [data-su-region="projects"]`), "Project List");
      await capture(page, "S2-project-list");
      return { route_row: row, painted_row: paintedRow.cells, view_counts: state.views, listBox };
    });

    await scenario("S3", "Ch. 11's Group By re-reads the server: Project, Resource and Review each group differently", async () => {
      const seen = {};
      for (const group of ["project", "resource", "review"]) {
        await typeInto(page, `${host} [data-su-field="group-by"]`, group);
        await waitIdle(page, `cards re-read for Group By ${group}`);
        const state = await surface(page);
        const route = await cardsRead(page, `state=pending&group_by=${group}`);
        const routeKeys = (route.groups ?? []).map((entry) => entry.key);
        assert(
          JSON.stringify(groupKeys(state)) === JSON.stringify(routeKeys),
          `Group By ${group}: the page painted ${JSON.stringify(groupKeys(state))}, the route answered ${JSON.stringify(routeKeys)}`,
        );
        const routeCount = (route.groups ?? []).reduce((sum, entry) => sum + (entry.cards?.length ?? 0), 0);
        assert(
          state.cards.length === routeCount,
          `Group By ${group}: ${state.cards.length} painted cards, ${routeCount} in the read`,
        );
        for (const painted of state.groups) {
          const expected = (route.groups ?? []).find((entry) => entry.key === painted.key);
          assert(
            painted.cards.length === (expected?.cards?.length ?? -1),
            `Group By ${group}: the ${painted.key} header says ${painted.cards.length}, the route says ${expected?.cards?.length}`,
          );
        }
        seen[group] = { keys: groupKeys(state), headings: state.groups.map((entry) => entry.heading), cards: state.cards.length };
        if (group === "review") {
          assert(
            groupKeys(state).includes("review_required"),
            `the Review grouping does not offer Help's Review Required row: ${JSON.stringify(groupKeys(state))}`,
          );
        }
        await capture(page, `S3-group-by-${group}`);
      }
      const distinct = new Set(Object.values(seen).map((entry) => entry.keys.join("|")));
      assert(distinct.size >= 2, `Group By painted the same keys for every value: ${JSON.stringify(seen)}`);
      await typeInto(page, `${host} [data-su-field="group-by"]`, "project");
      await waitIdle(page, "Group By back to Project");
      return seen;
    });

    await scenario("S4", "Ch. 14's Search narrows the cards to what the route answers for the same term", async () => {
      const target = seed.activities.approve.activity_id;
      await typeInto(page, `${host} [data-su-field="card-search"]`, target);
      await waitIdle(page, "card search applied");
      const state = await surface(page);
      const route = await cardsRead(page, `state=pending&group_by=project&search=${encodeURIComponent(target)}`);
      const routeCards = (route.groups ?? []).flatMap((entry) => entry.cards ?? []);
      const routeIds = routeCards.map((card) => card.update_id).sort();
      assert(
        JSON.stringify(paintedCards(state).slice().sort()) === JSON.stringify(routeIds),
        `searching "${target}" painted ${JSON.stringify(paintedCards(state))}, the route answered ${JSON.stringify(routeIds)}`,
      );
      assert(
        routeIds.includes(CARD_APPROVE),
        `the search lost the card on ${target}: ${JSON.stringify(routeIds)}`,
      );
      // Ch. 14 prints one Search box, and the router matches it against activity id and name, the
      // submitted user and the changed fields; what the witness owns is that the page narrows exactly
      // as far as the route does for the same term.
      const routeActivities = JSON.stringify(routeCards.map((card) => card.activity_id).sort());
      const paintedActivities = JSON.stringify(state.cards.map((card) => card.activity_id).sort());      assert(
        routeActivities === paintedActivities,
        `the search kept different activities on each side: page ${paintedActivities}, route ${routeActivities}`,
      );
      const searchBox = assertPainted(await painted(page, `${root} [data-su-field="card-search"]`), "card Search field");
      await capture(page, "S4-search-cards");
      await typeInto(page, `${host} [data-su-field="card-search"]`, "");
      await waitIdle(page, "card search cleared");
      const restored = await surface(page);
      assert(
        restored.cards.length > state.cards.length,
        `clearing the search did not restore the list: ${state.cards.length} -> ${restored.cards.length}`,
      );
      return { term: target, painted: paintedCards(state), route: routeIds, searchBox, restored: restored.cards.length };
    });

    await scenario("S5", "the three views show their own state only, and an empty view says so", async () => {
      const held = await cardsRead(page, "state=held&group_by=project");
      const heldCount = (held.groups ?? []).reduce((sum, entry) => sum + (entry.cards?.length ?? 0), 0);
      assert(heldCount === 0, `the seed expected an empty Held view, found ${heldCount} cards`);
      await setChoice(page, `${host} [data-su-view="held"]`, "Held filter");
      await waitIdle(page, "Held view painted");
      const heldState = await surface(page);
      assert(
        heldState.cards.length === 0,
        `the Held view painted cards the route says are absent: ${JSON.stringify(paintedCards(heldState))}`,
      );
      assert(
        /held/i.test(heldState.empty_text) && heldState.empty_text.length > 0,
        `the empty Held view says "${heldState.empty_text}"`,
      );
      const emptyBox = assertPainted(await painted(page, `${root} .cp-calendar-empty`), "empty-state message");
      await capture(page, "S5-held-empty");
      await setChoice(page, `${host} [data-su-view="pending"]`, "Pending filter");
      await waitIdle(page, "back to Pending");
      const pending = await surface(page);
      assert(
        pending.cards.length > 0 && pending.cards.every((card) => card.state === "pending"),
        `the Pending view painted ${JSON.stringify(pending.cards.map((card) => [card.update_id, card.state]))}`,
      );
      return { held_message: heldState.empty_text, emptyBox, pending_cards: pending.cards.length };
    });

    await scenario("S6", "Ch. 14's button rules — Hold is Pending-only, Remove Hold is Held-only — and the card moves", async () => {
      const rulesFor = (state) => {
        const out = {};
        for (const action of ACTIONS) {
          const button = state.actions.find((entry) => entry.action === action);
          out[action] = { disabled: button?.disabled, title: button?.title ?? "" };
        }
        return out;
      };
      const pendingView = await surface(page);
      const rules = rulesFor(pendingView);
      // Ch. 14's card is "Select the status update you want to hold", so with nothing marked every
      // write control is grey and says so; the view rule only becomes visible once a card is marked.
      for (const action of ACTIONS) {
        assert(
          rules[action].disabled === true && /Select one or more/i.test(rules[action].title),
          `${action} is live with nothing marked: ${JSON.stringify(rules[action])}`,
        );
      }
      await markCard(page, CARD_HOLD);
      const marked = await surface(page);
      assert(
        marked.selected_count === "1",
        `the selected count is "${marked.selected_count}" after marking one card`,
      );
      const markedRules = rulesFor(marked);
      assert(
        markedRules.hold.disabled === false,
        `Hold stayed disabled with a card marked in the Pending view: ${JSON.stringify(markedRules.hold)}`,
      );
      assert(
        markedRules.remove_hold.disabled === true && /Held view/i.test(markedRules.remove_hold.title),
        `Remove Hold does not print Ch. 14's Held-view rule: ${JSON.stringify(markedRules.remove_hold)}`,
      );
      const holdBox = assertPainted(await painted(page, `${root} [data-su-action="hold"]`), "Hold button");
      await capture(page, "S6-pending-hold-ready");
      await press(page, `${host} [data-su-action="hold"]`, "Hold");
      await waitIdle(page, "hold receipt painted");
      const heldReceipt = await surface(page);
      assert(
        heldReceipt.receipt?.lines.some((line) => line.update_id === CARD_HOLD && /held/i.test(line.text)),
        `the hold receipt does not read as held: ${JSON.stringify(heldReceipt.receipt)}`,
      );
      await setChoice(page, `${host} [data-su-view="held"]`, "Held filter");
      await waitIdle(page, "Held view after the hold");
      const heldView = await surface(page);
      assert(
        paintedCards(heldView).includes(CARD_HOLD),
        `the held card is not in the Held view: ${JSON.stringify(paintedCards(heldView))}`,
      );
      assert(
        heldView.cards.find((card) => card.update_id === CARD_HOLD)?.state === "held",
        "the card in the Held view is not marked held",
      );
      assert(
        heldView.cards.find((card) => card.update_id === CARD_HOLD)?.marked === false,
        "the mark survived the loadList refresh, so the next read would not test the Held-view rule",
      );
      const heldRules = rulesFor(heldView);
      await markCard(page, CARD_HOLD, true);
      const heldMarked = rulesFor(await surface(page));
      assert(
        heldRules.hold.disabled === true && heldRules.hold.title.length > 0,
        `Hold is live in the Held view before a card is marked: ${JSON.stringify(heldRules.hold)}`,
      );
      assert(
        heldMarked.hold.disabled === true && /Pending view/i.test(heldMarked.hold.title),
        `Hold is not Pending-only with a card marked in the Held view: ${JSON.stringify(heldMarked.hold)}`,
      );
      assert(
        heldMarked.remove_hold.disabled === false,
        `Remove Hold is not live for a card marked in the Held view: ${JSON.stringify(heldMarked.remove_hold)}`,
      );
      const removeBox = assertPainted(await painted(page, `${root} [data-su-action="remove_hold"]`), "Remove Hold button");
      await capture(page, "S6-held-view");
      await press(page, `${host} [data-su-action="remove_hold"]`, "Remove Hold");
      await waitIdle(page, "remove-hold receipt painted");
      const released = await cardsRead(page, "state=pending&group_by=project");
      assert(
        (released.groups ?? []).flatMap((entry) => entry.cards ?? []).some((card) => card.update_id === CARD_HOLD),
        "the card did not come back to Pending",
      );
      const heldNow = await cardsRead(page, "state=held&group_by=project");
      assert(
        (heldNow.groups ?? []).flatMap((entry) => entry.cards ?? []).length === 0,
        `the Held read still lists cards after Remove Hold: ${JSON.stringify(heldNow.groups?.map((g) => g.cards?.map((c) => c.update_id)))}`,
      );
      await setChoice(page, `${host} [data-su-view="pending"]`, "Pending filter");
      await waitIdle(page, "back to Pending for the next scenarios");
      return { pending_rules: rules, marked_rules: markedRules, held_rules: heldRules, held_marked_rules: heldMarked, holdBox, removeBox };
    });

    await scenario("S7", "Ch. 14's Out-of-Date mark: the activity moved after the card was written", async () => {
      const driftActivity = seed.activities.drift.activity_id;
      const row = await activityRow(page, driftActivity);
      const moved = await api(page, "PATCH", `${API}/p6/activities/${driftActivity}`, {
        expected_revision: row.record_revision,
        percent_complete: 12,
      });
      assert(moved.status === 200, `moving ${driftActivity} answered ${moved.status}: ${JSON.stringify(moved.body)}`);
      await press(page, `${host} [data-su-action="refresh"]`, "Refresh");
      await waitIdle(page, "window re-read after the activity moved");
      const state = await surface(page);
      const card = state.cards.find((entry) => entry.update_id === CARD_DRIFT);
      assert(card, `the drift card left the Pending view: ${JSON.stringify(paintedCards(state))}`);
      assert(card.outdated, `the card is not marked out of date: ${JSON.stringify(card)}`);
      assert(
        /percent_complete/i.test(card.outdated_text),
        `the Out-of-Date mark does not name the field: "${card.outdated_text}"`,
      );
      const details = await detailsRead(page, CARD_DRIFT);
      assert(
        details.outdated === true && (details.drifted_fields ?? []).includes("percent_complete"),
        `the details read disagrees: ${JSON.stringify({ outdated: details.outdated, drifted: details.drifted_fields })}`,
      );
      const outdatedBox = assertPainted(await painted(page, `${root} [data-su-card="${CARD_DRIFT}"] [data-su-outdated]`), "Out-of-Date mark");
      await capture(page, "S7-out-of-date-card");
      return {
        activity: driftActivity,
        painted_mark: card.outdated_text,
        route_drift: details.drifted_fields,
        outdatedBox,
      };
    });

    await scenario("S8", "Ch. 11's override procedure — change the New column, Override, then approve the overridden value", async () => {
      await markCard(page, CARD_APPROVE);
      await press(page, `${host} [data-su-action="override"]`, "Override");
      const panel = await surface(page);
      assert(panel.panel?.kind === "override", `the Override panel did not open: ${JSON.stringify(panel.panel)}`);
      assert(
        /New column|modify the values/i.test(panel.panel.text),
        `the Override panel does not print Ch. 11's instruction: "${panel.panel.text}"`,
      );
      const percentInput = panel.panel.override_rows.find((row) => row.field === "percent_complete");
      assert(percentInput, `the Override panel has no Percent Complete field: ${JSON.stringify(panel.panel.override_rows)}`);
      await typeInto(
        page,
        `${root} [data-su-panel="override"] [data-su-override-card="${CARD_APPROVE}"] [data-su-override-field="percent_complete"] input`,
        OVERRIDDEN_PERCENT,
      );
      await setChoice(page, `${root} [data-su-panel="override"] [data-su-field="notify"]`, "Notify Team Member by Email");
      const panelBox = assertPainted(await painted(page, `${root} [data-su-panel="override"]`), "Override panel");
      await capture(page, "S8-override-panel");
      await press(page, `${root} [data-su-panel="override"] [data-su-action="confirm-override"]`, "Override confirm");
      await waitIdle(page, "override receipt painted");
      const after = await surface(page);
      const line = after.receipt?.lines.find((entry) => entry.update_id === CARD_APPROVE);
      assert(line, `the override left no receipt line: ${JSON.stringify(after.receipt)}`);
      // Ch. 11: "the update remains in the Pending view" — so an override is not an apply, and the
      // receipt the window prints must not say otherwise.
      assert(
        !/applied/i.test(line.text) && /pending/i.test(line.text),
        `the override receipt reads "${line.text}" instead of leaving the card pending`,
      );
      assert(
        after.panel === null,
        `the Override panel stayed painted after the write: ${JSON.stringify(after.panel?.kind)}`,
      );
      const changed = await cardChange(page, CARD_APPROVE, "percent_complete");
      assert(
        Number(changed?.new) === Number(OVERRIDDEN_PERCENT),
        `the New column still reads ${JSON.stringify(changed)} after the override`,
      );
      const details = await detailsRead(page, CARD_APPROVE);
      assert(
        String(details.overridden_date ?? "").length > 0,
        `More… never stamped an Overridden Date: ${JSON.stringify(Object.keys(details))}`,
      );
      const pendingAfterOverride = await cardsRead(page, "state=pending&group_by=project");
      assert(
        (pendingAfterOverride.groups ?? []).flatMap((entry) => entry.cards ?? [])
          .some((card) => card.update_id === CARD_APPROVE && card.state === "pending"),
        `Ch. 11 leaves an overridden update awaiting approval, the read says otherwise: ${JSON.stringify(pendingAfterOverride.groups?.map((g) => g.cards?.map((c) => [c.update_id, c.state])))}`,
      );
      const activityAfterOverride = await activityRow(page, seed.activities.approve.activity_id);
      assert(
        Number(activityAfterOverride.percent_complete) !== Number(OVERRIDDEN_PERCENT),
        `the override wrote ${activityAfterOverride.percent_complete} straight to the activity, which is Approve's job`,
      );
      await capture(page, "S8-overridden-new-column");
      return {
        panelBox,
        new_column: changed,
        route_details: { overridden_date: details.overridden_date, outdated: details.outdated },
        receipt: after.receipt,
        activity_after_override: activityAfterOverride.percent_complete,
      };
    });

    await scenario("S9", "Ch. 14's Approve applies the card's data to the activity — here the overridden value", async () => {
      const before = await activityRow(page, seed.activities.approve.activity_id);
      assert(
        String(before.percent_complete) !== OVERRIDDEN_PERCENT,
        `the activity already holds ${before.percent_complete} before Approve, so this leg proves nothing`,
      );
      const state = await surface(page);
      const marked = state.cards.find((card) => card.update_id === CARD_APPROVE)?.marked;
      if (!marked) await markCard(page, CARD_APPROVE);
      const approveButton = (await surface(page)).actions.find((entry) => entry.action === "approve");
      assert(approveButton?.disabled === false, `Approve is not live for the marked card: ${JSON.stringify(approveButton)}`);
      const approveBox = assertPainted(await painted(page, `${root} [data-su-action="approve"]`), "Approve button");
      await capture(page, "S9-before-approve");
      await press(page, `${host} [data-su-action="approve"]`, "Approve");
      await waitIdle(page, "approve receipt painted");
      const receipt = await surface(page);
      const line = receipt.receipt?.lines.find((entry) => entry.update_id === CARD_APPROVE);
      assert(line && /applied/i.test(line.text), `the approve receipt does not read as applied: ${JSON.stringify(line)}`);
      const activity = await activityRow(page, seed.activities.approve.activity_id);
      assert(
        Number(activity.percent_complete) === Number(OVERRIDDEN_PERCENT),
        `Approve wrote ${activity.percent_complete} to the activity, not the overridden ${OVERRIDDEN_PERCENT}`,
      );
      assert(
        String(activity.actual_start ?? "") === PROPOSED_ACTUAL_START,
        `Approve left Actual Start at ${JSON.stringify(activity.actual_start)}`,
      );
      const pendingNow = await cardsRead(page, "state=pending&group_by=project");
      assert(
        !(pendingNow.groups ?? []).flatMap((entry) => entry.cards ?? []).some((card) => card.update_id === CARD_APPROVE),
        "the approved card is still in the Pending read; Ch. 14 prints no Applied view, so it must leave all three",
      );
      for (const view of ["pending", "held", "rejected"]) {
        const read = await cardsRead(page, `state=${view}&group_by=project`);
        assert(
          !(read.groups ?? []).flatMap((entry) => entry.cards ?? []).some((card) => card.update_id === CARD_APPROVE),
          `the approved card is still visible in the ${view} read`,
        );
      }
      await press(page, `${host} [data-su-action="refresh"]`, "Refresh");
      await waitIdle(page, "window re-read after the approve");
      const refreshed = await surface(page);
      assert(
        !paintedCards(refreshed).includes(CARD_APPROVE),
        "Refresh repainted the approved card",
      );
      const details = await detailsRead(page, CARD_APPROVE);
      assert(
        String(details.applied_date ?? "").length > 0,
        `More… never stamped an Applied Date: ${JSON.stringify({ applied_date: details.applied_date })}`,
      );
      const reviewWindow = await api(page, "GET", `${NS}/${CARD_APPROVE}/reviewers`);
      assert(
        (reviewWindow.body?.approved_by ?? []).includes(seed.user),
        `the reviewers read does not credit the approve: ${JSON.stringify(reviewWindow.body)}`,
      );
      await capture(page, "S9-after-approve");
      return {
        activity_before: before.percent_complete,
        activity_after: activity.percent_complete,
        actual_start_after: activity.actual_start,
        receipt_line: line,
        applied_date: details.applied_date,
        approved_by: reviewWindow.body?.approved_by,
        approveBox,
      };
    });

    await scenario("S10", "Ch. 11's reviewer rule stays behind the route: a card the session is not assigned to refuses", async () => {
      const before = await activityRow(page, seed.activities.foreign.activity_id);
      await markCard(page, CARD_FOREIGN);
      await press(page, `${host} [data-su-action="approve"]`, "Approve on a foreign card");
      await waitIdle(page, "refusal receipt painted");
      const state = await surface(page);
      const line = state.receipt?.lines.find((entry) => entry.update_id === CARD_FOREIGN);
      assert(
        line && /NOT_A_ASSIGNED_REVIEWER/.test(line.text),
        `the refusal line is ${JSON.stringify(line)}`,
      );
      assert(
        /refused: 1/.test(state.receipt.counts),
        `the batch counts do not record the refusal: "${state.receipt.counts}"`,
      );
      const activity = await activityRow(page, seed.activities.foreign.activity_id);
      assert(
        String(activity.percent_complete ?? "0") === String(before.percent_complete ?? "0"),
        `a refused approve still wrote the activity: ${before.percent_complete} -> ${activity.percent_complete}`,
      );
      const stillPending = await cardsRead(page, "state=pending&group_by=project");
      assert(
        (stillPending.groups ?? []).flatMap((entry) => entry.cards ?? []).some((card) => card.update_id === CARD_FOREIGN),
        "the refused card left the Pending read, which no Ch. 14 view explains",
      );
      const foreignCard = (stillPending.groups ?? []).flatMap((entry) => entry.cards ?? [])
        .find((card) => card.update_id === CARD_FOREIGN);
      assert(
        (foreignCard?.approved_by ?? []).length === 0
          && (foreignCard?.pending_reviewers ?? []).includes(FOREIGN_REVIEWER),
        `the card's reviewer split is ${JSON.stringify({ approved: foreignCard?.approved_by, pending: foreignCard?.pending_reviewers })}`,
      );
      const receiptBox = assertPainted(await painted(page, `${root} [data-su-region="receipt"]`), "receipt panel");
      await capture(page, "S10-refused-approval");
      await markCard(page, CARD_FOREIGN, false);
      return {
        receipt_counts: state.receipt.counts,
        receipt_line: line,
        painted_reviewers_line: state.cards.find((card) => card.update_id === CARD_FOREIGN)?.reviewers_line,
        activity_percent: activity.percent_complete,
        receiptBox,
      };
    });

    await scenario("S11", "Ch. 14's Reject dialog stamps a reason against the field and writes nothing", async () => {
      const before = await activityRow(page, seed.activities.reject.activity_id);
      await markCard(page, CARD_REJECT);
      await press(page, `${host} [data-su-action="reject"]`, "Reject");
      const panel = await surface(page);
      assert(panel.panel?.kind === "reject", `the Reject panel did not open: ${JSON.stringify(panel.panel)}`);
      const fields = panel.panel.reject_rows.map((row) => row.field);
      assert(
        fields.includes("percent_complete") && fields.includes("remaining_duration"),
        `the Reject dialog lists ${JSON.stringify(fields)} for a card with two changes`,
      );
      assert(
        /reason you are rejecting/i.test(panel.panel.text),
        `the Reject panel does not print Ch. 14's instruction: "${panel.panel.text}"`,
      );
      await typeInto(
        page,
        `${root} [data-su-panel="reject"] [data-su-reject-reason="percent_complete"] [data-su-field="reason"]`,
        REJECT_REASON,
      );
      await typeInto(page, `${root} [data-su-panel="reject"] [data-su-field="comments"]`, "not until the site log agrees");
      await setChoice(page, `${root} [data-su-panel="reject"] [data-su-field="notify"]`, "Notify Team Member by Email");
      const targets = (panel.panel.text.match(new RegExp(CARD_REJECT, "g")) ?? []).length;
      assert(targets >= 1, `the Reject panel does not name the card it will act on: "${panel.panel.text}"`);
      const panelBox = assertPainted(await painted(page, `${root} [data-su-panel="reject"]`), "Reject panel");
      await capture(page, "S11-reject-panel");
      await press(page, `${root} [data-su-panel="reject"] [data-su-action="confirm-reject"]`, "Reject confirm");
      await waitIdle(page, "reject receipt painted");
      const rejected = await cardsRead(page, "state=rejected&group_by=project");
      const card = (rejected.groups ?? []).flatMap((entry) => entry.cards ?? []).find((entry) => entry.update_id === CARD_REJECT);
      assert(card, `the rejected card is not in the Rejected read: ${JSON.stringify(rejected.groups?.map((g) => g.cards?.length))}`);
      const reasonRow = (card.changes ?? []).find((change) => change.field === "percent_complete");
      assert(
        reasonRow?.rejection_reason === REJECT_REASON,
        `the route's rejection reason is ${JSON.stringify(reasonRow?.rejection_reason)}`,
      );
      const unreasoned = (card.changes ?? []).find((change) => change.field === "remaining_duration");
      assert(
        (unreasoned?.rejection_reason ?? "").length === 0,
        `a reason was stamped on a field none was entered for: ${JSON.stringify(unreasoned)}`,
      );
      await setChoice(page, `${host} [data-su-view="rejected"]`, "Rejected filter");
      await waitIdle(page, "Rejected view painted");
      const view = await surface(page);
      const paintedRow = await cardChange(page, CARD_REJECT, "percent_complete");
      assert(
        paintedRow?.reason.includes(REJECT_REASON),
        `the Rejected view prints ${JSON.stringify(paintedRow)} without its reason`,
      );
      assert(
        paintedRow?.new === reasonRow?.proposed,
        `the Rejected view's New column reads ${JSON.stringify(paintedRow?.new)}, the route says ${JSON.stringify(reasonRow?.proposed)}`,
      );
      const activity = await activityRow(page, seed.activities.reject.activity_id);
      assert(
        String(activity.percent_complete ?? "0") === String(before.percent_complete ?? "0"),
        `a rejected update wrote to the activity anyway: ${before.percent_complete} -> ${activity.percent_complete}`,
      );
      const details = await detailsRead(page, CARD_REJECT);
      assert(
        String(details.rejected_date ?? "").length > 0 && details.rejected_date_available,
        `More… never stamped a Rejected Date: ${JSON.stringify({ rejected_date: details.rejected_date })}`,
      );
      const reasonBox = assertPainted(await painted(page, `${root} [data-su-card="${CARD_REJECT}"] [data-su-change="percent_complete"]`), "rejected change row");
      await capture(page, "S11-rejected-view");
      await setChoice(page, `${host} [data-su-view="pending"]`, "Pending filter");
      await waitIdle(page, "back to Pending");
      return {
        panel_fields: fields,
        panelBox,
        reason_row: paintedRow,
        route_reason: reasonRow?.rejection_reason,
        unreasoned_row: unreasoned,
        activity_percent: activity.percent_complete,
        rejected_date: details.rejected_date,
        reasonBox,
      };
    });

    await scenario("S12", "Ch. 11's discussion procedure: filters, sort, Post, and the router's own empty-note refusal", async () => {
      await press(page, `${host} [data-su-action="discussion"][data-su-update="${CARD_HOLD}"]`, "Discussions");
      const opened = await surface(page);
      assert(opened.panel?.kind === "discussion", `the Discussion panel did not open: ${JSON.stringify(opened.panel)}`);
      await waitPanel(page, "[data-su-thread]", "discussion thread read");
      await waitIdle(page, "discussion read settled");
      // Post's enabled state is read off the settled window, not off the snapshot that proved the panel
      // opened: while the thread read is in flight the window's single-write guard disables every button
      // in the panel, so the pre-idle snapshot reports "busy" and would say something about Ch. 14's
      // reviewer rule that it has no business saying.
      const withThread = await surface(page);
      assert(
        withThread.panel?.post_button && withThread.panel.post_button.disabled === false,
        `Ch. 14's Post button is not live for a reviewer: ${JSON.stringify(withThread.panel?.post_button)}`,
      );
      const filterLabels = await page.evaluate(`(() => {
        const panel = document.querySelector(${JSON.stringify(`${root} [data-su-panel="discussion"]`)});
        return [...panel.querySelectorAll("[data-su-discussion-show]")].map((input) => ({
          value: input.dataset.suDiscussionShow,
          checked: input.checked,
          label: (input.closest("label")?.textContent ?? "").trim(),
        }));
      })()`);
      assert(
        filterLabels.map((entry) => entry.value).join(",") === "all,sent,received",
        `the discussion filters are ${JSON.stringify(filterLabels)}`,
      );
      assert(
        /all discussion entries|only those you sent|only those received/i.test(
          filterLabels.map((entry) => entry.label).join(" | "),
        ),
        `the discussion filters are not Ch. 11's three: ${JSON.stringify(filterLabels)}`,
      );
      await press(page, `${root} [data-su-panel="discussion"] [data-su-action="post"]`, "Post with an empty draft");
      await waitNoticeText(page, "EMPTY_DISCUSSION_ENTRY", "the empty note refused by name");
      const refused = await surface(page);
      assert(
        (refused.notice?.text ?? "").includes("EMPTY_DISCUSSION_ENTRY"),
        `an empty note is not refused with the router's own code: ${JSON.stringify(refused.notice)}`,
      );
      const threadBefore = (await api(page, "GET", `${NS}/${CARD_HOLD}/discussion?show=all&order=newest`)).body;
      const entriesBefore = (threadBefore?.entries ?? []).length;
      await typeInto(page, `${root} [data-su-panel="discussion"] [data-su-field="discussion-draft"]`, DISCUSSION_NOTE);
      const threadBox = assertPainted(await painted(page, `${root} [data-su-panel="discussion"] [data-su-thread]`), "discussion thread");
      await capture(page, "S12-discussion-panel");
      await press(page, `${root} [data-su-panel="discussion"] [data-su-action="post"]`, "Post");
      await waitThreadHas(page, DISCUSSION_NOTE, "the posted note repainted in the thread");
      const posted = await surface(page);
      assert(
        posted.panel?.thread_entries.some((entry) => entry.text.includes(DISCUSSION_NOTE)),
        `the posted note is not in the repainted thread: ${JSON.stringify(posted.panel?.thread_entries)}`,
      );
      const threadAfter = await api(page, "GET", `${NS}/${CARD_HOLD}/discussion?show=all&order=newest`);
      assert(
        (threadAfter.body?.entries ?? []).length === entriesBefore + 1,
        `the thread grew by ${(threadAfter.body?.entries ?? []).length - entriesBefore} entries`,
      );
      await setChoice(page, `${root} [data-su-panel="discussion"] [data-su-discussion-show="sent"]`, "only those you sent");
      await waitIdle(page, "sent filter re-read");
      const sent = await surface(page);
      assert(
        (sent.panel?.thread_entries.length ?? 0) >= 1
          && sent.panel.thread_entries.every((entry) => entry.text.includes(seed.user)),
        `the sent filter shows entries from another author: ${JSON.stringify(sent.panel?.thread_entries)}`,
      );
      await setChoice(page, `${root} [data-su-panel="discussion"] [data-su-discussion-show="received"]`, "only those received");
      await waitIdle(page, "received filter re-read");
      const received = await surface(page);
      // The session is the only author here, so Ch. 11's "only those received" has to empty the
      // thread rather than keep showing the note its own user posted.
      assert(
        (received.panel?.thread_entries ?? []).length === 0,
        `the received filter still shows the session's own entry: ${JSON.stringify(received.panel?.thread_entries)}`,
      );
      const receivedEmpty = await api(page, "GET", `${NS}/${CARD_HOLD}/discussion?show=received&order=newest`);
      assert(
        (receivedEmpty.body?.entries ?? []).length === 0,
        `the route disagrees about the received filter: ${JSON.stringify(receivedEmpty.body?.entries)}`,
      );
      await setChoice(page, `${root} [data-su-panel="discussion"] [data-su-discussion-show="all"]`, "all discussion entries");
      await waitIdle(page, "all filter re-read");
      // A second note, so the sort test below reverses two entries rather than one.
      await typeInto(page, `${root} [data-su-panel="discussion"] [data-su-field="discussion-draft"]`, DISCUSSION_NOTE_2);
      await press(page, `${root} [data-su-panel="discussion"] [data-su-action="post"]`, "Post the second note");
      await waitThreadHas(page, DISCUSSION_NOTE_2, "the second note repainted in the thread");
      const secondPosted = await surface(page);
      assert(
        secondPosted.panel?.thread_entries.some((entry) => entry.text.includes(DISCUSSION_NOTE_2)),
        `the second note is not in the thread: ${JSON.stringify(secondPosted.panel?.thread_entries)}`,
      );
      const allView = await surface(page);
      const newest = allView.panel?.thread_entries.map((entry) => entry.entry_id) ?? [];
      await typeInto(page, `${root} [data-su-panel="discussion"] [data-su-field="discussion-order"]`, "oldest");
      await waitIdle(page, "thread re-sorted");
      const oldest = (await surface(page)).panel?.thread_entries.map((entry) => entry.entry_id) ?? [];
      assert(
        newest.length > 0 && oldest.length > 0
          && JSON.stringify(oldest) === JSON.stringify(newest.slice().reverse()),
        `the sort did not reverse the thread: ${JSON.stringify({ newest, oldest })}`,
      );
      await capture(page, "S12-discussion-thread");
      await press(page, `${root} [data-su-panel="discussion"] [data-su-action="close-panel"]`, "close the Discussion panel");
      return {
        filters: filterLabels,
        threadBox,
        empty_refusal: refused.notice?.text,
        entries_before: entriesBefore,
        entries_after: (threadAfter.body?.entries ?? []).length,
        order_newest: newest,
        order_oldest: oldest,
      };
    });

    await scenario("S13", "Ch. 14's Reviewers and More… cards, and Send Email which claims no delivery", async () => {
      await press(page, `${host} [data-su-action="reviewers"][data-su-update="${CARD_HOLD}"]`, "Reviewers");
      const reviewersPanel = await surface(page);
      assert(reviewersPanel.panel?.kind === "reviewers", `the Reviewers panel did not open: ${JSON.stringify(reviewersPanel.panel)}`);
      await waitPanel(page, "[data-su-rule-label]", "reviewers read");
      const reviewers = await surface(page);
      const route = await api(page, "GET", `${NS}/${CARD_HOLD}/reviewers`);
      assert(
        route.status === 200 && route.body.approval_rule === "all",
        `the reviewers route answers ${route.status} with ${JSON.stringify(route.body?.approval_rule)}`,
      );
      assert(
        reviewers.panel.rule_label === route.body.rule_label,
        `the panel's rule label is "${reviewers.panel.rule_label}", the route says "${route.body.rule_label}"`,
      );
      assert(
        route.body.assigned_reviewer_ids.every((id) => reviewers.panel.text.includes(id))
          && route.body.required_reviewer_ids.every((id) => reviewers.panel.text.includes(id))
          && reviewers.panel.text.includes(seed.user)
          && reviewers.panel.text.includes(PEER_REVIEWER),
        `the assigned list omits a reviewer: "${reviewers.panel.text}" vs ${JSON.stringify(route.body)}`,
      );
      assert(
        reviewers.panel.review_log.length === (route.body.reviews ?? []).length
          || (route.body.reviews ?? []).length === 0,
        `the review log painted ${reviewers.panel.review_log.length} rows for ${JSON.stringify(route.body.reviews)}`,
      );
      const reviewersBox = assertPainted(await painted(page, `${root} [data-su-panel="reviewers"]`), "Reviewers panel");
      await capture(page, "S13-reviewers-panel");
      await press(page, `${root} [data-su-panel="reviewers"] [data-su-action="close-panel"]`, "close Reviewers");
      // More… is read on the card S11 rejected, because that is the one card whose dialog rows Ch. 14
      // prints a Rejected Date for; the Pending view cannot paint its button, so the filter moves first.
      await setChoice(page, `${host} [data-su-view="rejected"]`, "Rejected filter");
      await waitIdle(page, "Rejected view painted for the More… leg");
      await press(page, `${host} [data-su-action="more"][data-su-update="${CARD_REJECT}"]`, "More…");
      const moreOpened = await surface(page);
      assert(moreOpened.panel?.kind === "more", `the More… panel did not open: ${JSON.stringify(moreOpened.panel)}`);
      await waitPanel(page, "[data-su-more-dates]", "card details read");
      const morePanel = await surface(page);
      const details = await detailsRead(page, CARD_REJECT);
      for (const label of ["Submitted Date", "Rejected Date", "Applied Date", "Overridden Date", "Project", "WBS", "Submitted User"]) {
        assert(
          morePanel.panel.more_dates.includes(label),
          `More… does not print Ch. 14's ${label} row: "${morePanel.panel.more_dates}"`,
        );
      }
      assert(
        morePanel.panel.more_dates.includes(String(details.submitted_user)),
        `More… loses the Submitted User value: "${morePanel.panel.more_dates}"`,
      );
      assert(
        morePanel.panel.text.includes("Activity Codes") && morePanel.panel.text.includes("UDFs"),
        `More… is missing the codes or UDF section: "${morePanel.panel.text.slice(0, 200)}"`,
      );
      const codesFrom = await page.evaluate(`(() => {
        const panel = document.querySelector(${JSON.stringify(`${root} [data-su-panel="more"]`)});
        return {
          codes_from: (panel.querySelector("[data-su-codes-from]")?.textContent ?? "").trim(),
          udfs_from: (panel.querySelector("[data-su-udfs-from]")?.textContent ?? "").trim(),
          rows: panel.querySelectorAll("[data-su-more-codes] tr").length,
          udf_rows: panel.querySelectorAll("[data-su-more-udfs] tr").length,
        };
      })()`);
      assert(
        codesFrom.codes_from === details.codes_from && codesFrom.udfs_from === details.udfs_from,
        `the provenance lines disagree with the route: ${JSON.stringify({ painted: codesFrom, route: { codes_from: details.codes_from, udfs_from: details.udfs_from } })}`,
      );
      const moreBox = assertPainted(await painted(page, `${root} [data-su-panel="more"]`), "More… panel");
      await capture(page, "S13-more-panel");
      await press(page, `${root} [data-su-panel="more"] [data-su-action="close-panel"]`, "close More…");
      await setChoice(page, `${host} [data-su-view="pending"]`, "Pending filter");
      await waitIdle(page, "back in Pending for the Send Email leg");
      const emailBefore = await api(page, "GET", `${NS}/${CARD_HOLD}/discussion?show=all&order=newest`);
      await press(page, `${host} [data-su-action="email"][data-su-update="${CARD_HOLD}"]`, "Send Email");
      const emailPanel = await surface(page);
      assert(emailPanel.panel?.kind === "email", `the email panel did not open: ${JSON.stringify(emailPanel.panel)}`);
      assert(
        /no mail|delivered/i.test(emailPanel.panel.text),
        `the email panel claims a transport it does not have: "${emailPanel.panel.text}"`,
      );
      await typeInto(page, `${root} [data-su-panel="email"] [data-su-field="email-note"]`, "please resubmit the field data");
      const emailBox = assertPainted(await painted(page, `${root} [data-su-panel="email"]`), "Send Email panel");
      await capture(page, "S13-email-panel");
      await press(page, `${root} [data-su-panel="email"] [data-su-action="send-email"]`, "Send Email confirm");
      await waitNoticeText(page, "delivered: false", "the email notice stated that nothing was delivered");
      const afterEmail = await surface(page);
      assert(
        /delivered: false/.test(afterEmail.notice?.text ?? ""),
        `the email notice does not state the delivery answer: ${JSON.stringify(afterEmail.notice)}`,
      );
      const emailReceipt = await api(page, "GET", `${NS}/${CARD_HOLD}`);
      const afterThread = await api(page, "GET", `${NS}/${CARD_HOLD}/discussion?show=all&order=newest`);
      assert(
        (afterThread.body?.entries ?? []).length === (emailBefore.body?.entries ?? []).length,
        "Send Email wrote a discussion entry it never promised",
      );
      await press(page, `${root} [data-su-panel="email"] [data-su-action="close-panel"]`, "close the email panel");
      return {
        reviewersBox,
        rule_label: reviewers.panel.rule_label,
        moreBox,
        more_codes: codesFrom,
        emailBox,
        email_notice: afterEmail.notice,
        card_state: emailReceipt.body?.state ?? null,
        thread_entries: (afterThread.body?.entries ?? []).length,
      };
    });

    await scenario("S14", "the same window in Persian, right-to-left: mirrored columns, Persian captions, nothing clipped", async () => {
      await closeStatusWindow(page);
      await setLanguage(page, "fa");
      const direction = await page.evaluate(`(() => ({
        html: document.documentElement.getAttribute("dir"),
        body: getComputedStyle(document.body).direction,
      }))()`);
      assert(direction.html === "rtl", `the shell did not go right-to-left: ${JSON.stringify(direction)}`);
      const { rowLabel } = await openStatusWindow(page);
      const state = await surface(page);
      assert(state.direction === "rtl", `the dialog still lays out left-to-right: ${JSON.stringify(state)}`);
      const captions = await page.evaluate(`(() => {
        // Bare host lookup again: ${'$'}{host} already carries the dialog prefix, and re-applying it
        // inside the dialog asks for a window inside the window.
        const body = document.querySelector(${JSON.stringify(root)})?.querySelector("[data-status-update-host]");
        const at = (selector) => (body?.querySelector(selector)?.textContent ?? "").trim();
        return {
          heading: at(".cp-su-head h2"),
          views: [...body.querySelectorAll("[data-su-view]")].map((input) => ({
            view: input.dataset.suView,
            label: (input.closest("label")?.textContent ?? "").trim(),
          })),
          groups: [...body.querySelectorAll("[data-su-field='group-by'] option")].map((option) => option.textContent.trim()),
          actions: [...body.querySelectorAll("[data-su-region='actions'] button")].map((button) => (button.textContent ?? "").trim()),
          toolbar: at("[data-su-region='toolbar']"),
          project_list: at("[data-su-region='projects'] h3"),
          cards_heading: (body.querySelector("[data-su-card] h4")?.textContent ?? "").trim(),
        };
      })()`);
      const persian = (value) => /[\u0600-\u06FF]/.test(String(value ?? ""));
      assert(persian(captions.heading), `the Persian heading is "${captions.heading}"`);
      assert(persian(captions.project_list), `the Project List legend is "${captions.project_list}"`);
      assert(
        captions.views.length === 3 && captions.views.every((entry) => persian(entry.label)),
        `the three filters are not all in Persian: ${JSON.stringify(captions.views)}`,
      );
      assert(
        captions.groups.length === 3 && captions.groups.every((label) => persian(label)),
        `Group By options are not in Persian: ${JSON.stringify(captions.groups)}`,
      );
      assert(
        captions.actions.length >= 5 && captions.actions.every((label) => persian(label)),
        `the action bar is not in Persian: ${JSON.stringify(captions.actions)}`,
      );
      assert(
        persian(captions.toolbar) && !/Search cards/.test(captions.toolbar),
        `the toolbar kept an English label: "${captions.toolbar}"`,
      );
      // Ch. 14's Project List is the first column; in a right-to-left writing direction CSS Grid
      // places that column on the right, so the mirror is measurable rather than assumed.
      const geometry = await page.evaluate(`(() => {
        const box = (selector) => {
          const node = document.querySelector(${JSON.stringify(root)}).querySelector(selector);
          if (!node) return null;
          const rect = node.getBoundingClientRect();
          return { x: Math.round(rect.x), right: Math.round(rect.right), w: Math.round(rect.width), h: Math.round(rect.height) };
        };
        const dialog = document.querySelector(${JSON.stringify(root)}).getBoundingClientRect();
        const cards = [...document.querySelectorAll(${JSON.stringify(`${host} [data-su-card]`)})].map((card) => {
          const rect = card.getBoundingClientRect();
          return { x: Math.round(rect.x), right: Math.round(rect.right), w: Math.round(rect.width) };
        });
        return {
          projects: box("[data-su-region='projects']"),
          cards_region: box("[data-su-region='cards']"),
          toolbar: box("[data-su-region='toolbar']"),
          receipt: box("[data-su-region='receipt']"),
          viewport: { w: window.innerWidth, h: window.innerHeight },
          dialog: { w: Math.round(dialog.width), h: Math.round(dialog.height), x: Math.round(dialog.x) },
          cards,
          overflow: {
            document: document.documentElement.scrollWidth - document.documentElement.clientWidth,
            cards_region: (() => {
              const node = document.querySelector(${JSON.stringify(root)}).querySelector("[data-su-region='cards']");
              return node ? node.scrollWidth - node.clientWidth : null;
            })(),
          },
        };
      })()`);
      assert(
        geometry.projects && geometry.cards_region && geometry.projects.x > geometry.cards_region.x,
        `the columns did not mirror: ${JSON.stringify(geometry)}`,
      );
      assert(
        geometry.overflow.document <= 1,
        `the page scrolls sideways in Persian: ${JSON.stringify(geometry.overflow)}`,
      );
      assert(
        geometry.cards.every((card) => card.right <= geometry.dialog.x + geometry.dialog.w + 1),
        `a Persian card runs outside the dialog: ${JSON.stringify(geometry.cards)}`,
      );
      const headingBox = assertPainted(await painted(page, `${root} .cp-su-head h2`), "Persian heading");
      await capture(page, "S14-persian-window");
      // One panel in Persian too: Ch. 14's Reject dialog is the one with per-field inputs.
      await markCard(page, CARD_DRIFT);
      await press(page, `${host} [data-su-action="reject"]`, "Reject (Persian)");
      const faReject = await page.evaluate(`(() => {
        const panel = document.querySelector(${JSON.stringify(`${root} [data-su-panel="reject"]`)});
        if (!panel) return null;
        return {
          heading: (panel.querySelector("h3")?.textContent ?? "").trim(),
          labels: [...panel.querySelectorAll("[data-su-reject-reason] th")].map((cell) => (cell.textContent ?? "").trim()),
          confirm: (panel.querySelector("[data-su-action='confirm-reject']")?.textContent ?? "").trim(),
          direction: getComputedStyle(panel).direction,
        };
      })()`);
      assert(faReject, "the Persian Reject panel did not paint");
      assert(persian(faReject.heading), `the Persian Reject heading is "${faReject.heading}"`);
      assert(persian(faReject.confirm), `the Persian Reject button is "${faReject.confirm}"`);
      assert(
        faReject.labels.length > 0 && faReject.labels.every((label) => persian(label)),
        `the per-field reasons are not in Persian: ${JSON.stringify(faReject.labels)}`,
      );
      assert(faReject.direction === "rtl", `the Reject panel is not right-to-left: ${JSON.stringify(faReject)}`);
      const rejectBox = assertPainted(await painted(page, `${root} [data-su-panel="reject"]`), "Persian Reject panel");
      await capture(page, "S14-persian-reject-panel");
      await press(page, `${root} [data-su-panel="reject"] [data-su-action="close-panel"]`, "close the Persian Reject panel");
      await markCard(page, CARD_DRIFT, false);
      await closeStatusWindow(page);
      await setLanguage(page, "en");
      const backToEnglish = await openStatusWindow(page);
      return {
        direction,
        captions,
        geometry,
        headingBox,
        rejectBox,
        fa_panel: faReject,
        row_label: rowLabel,
        reopened: backToEnglish.rowLabel,
      };
    });

    await scenario("S15", "a read-only session reads the window and the route refuses its writes", async () => {
      await closeStatusWindow(page);
      await loginAs(page, baseUrl, "Viewer");
      const windowReadBefore = await windowRead(page);
      assert(
        windowReadBefore.contract_version === CONTRACT,
        `the read-only window read is not this contract: ${JSON.stringify(windowReadBefore)}`,
      );
      await openStatusWindow(page);
      const state = await surface(page);
      assert(
        state.cards.length > 0,
        `the read-only session painted no cards: ${JSON.stringify(state)}`,
      );
      await markCard(page, CARD_HOLD);
      const withMark = await surface(page);
      const approveButton = withMark.actions.find((entry) => entry.action === "approve");
      assert(approveButton, "the read-only window lost its Approve button entirely");
      const refusal = await api(page, "POST", `${NS}/approve`, { update_ids: [CARD_HOLD] });
      assert(refusal.status === 403, `the approve route answered ${refusal.status} for a read-only profile`);
      assert(
        REFUSAL_CODES.includes(refusal.body?.code),
        `the approve refusal is not an authorization code: ${JSON.stringify(refusal.body)}`,
      );
      assert(
        refusal.body?.contract_version === CONTRACT,
        `the refusal did not come from this family's routes: ${JSON.stringify(refusal.body)}`,
      );
      const holdRefusal = await api(page, "POST", `${NS}/hold`, { update_ids: [CARD_HOLD], reason: "read-only witness" });
      assert(holdRefusal.status === 403, `the hold route answered ${holdRefusal.status} for a read-only profile`);
      assert(
        REFUSAL_CODES.includes(holdRefusal.body?.code),
        `the hold refusal is not an authorization code: ${JSON.stringify(holdRefusal.body)}`,
      );
      const pending = await cardsRead(page, "state=pending&group_by=project");
      const card = (pending.groups ?? []).flatMap((entry) => entry.cards ?? []).find((entry) => entry.update_id === CARD_HOLD);
      assert(card, "the refused write moved the card out of Pending anyway");
      assert(card.state === "pending", `the refused hold left the card in ${card.state}`);
      const readerBox = assertPainted(await painted(page, `${root} [data-su-region="cards"]`), "read-only cards list");
      await capture(page, "S15-read-only-window");
      await closeStatusWindow(page);
      await loginAs(page, baseUrl, "Planner");
      return {
        reader_can_read: state.cards.length,
        approve_button: approveButton,
        approve_refusal: { status: refusal.status, code: refusal.body?.code },
        hold_refusal: { status: holdRefusal.status, code: holdRefusal.body?.code },
        card_state_after: card?.state,
        readerBox,
      };
    });

    await scenario("S16", "the two error envelopes the window parses are the router's own answers", async () => {
      const unknown = await api(page, "GET", `${NS}/PCT-NO-SUCH-CARD`);
      assert(unknown.status === 404, `an unknown update id answered ${unknown.status}`);
      assert(unknown.body?.code === "UNKNOWN_UPDATE", `the unknown-id refusal is ${JSON.stringify(unknown.body)}`);
      assert(
        unknown.body?.contract_version === CONTRACT,
        `the refusal did not name this contract: ${JSON.stringify(unknown.body)}`,
      );
      assert(
        typeof unknown.body?.message_key === "string" && unknown.body.message_key.startsWith("error."),
        `the refusal carries no message key: ${JSON.stringify(unknown.body)}`,
      );
      assert(
        Array.isArray(unknown.body?.available_actions),
        `the refusal carries no available_actions list: ${JSON.stringify(unknown.body)}`,
      );
      const badFilter = await api(page, "GET", `${NS}/cards?state=applied`);
      assert(badFilter.status === 400, `an out-of-contract filter answered ${badFilter.status}`);
      assert(badFilter.body?.code === "INVALID_STATE", `the filter refusal is ${JSON.stringify(badFilter.body)}`);
      // The captured submit_empty_progress document is the same case: an empty proposal is a field
      // that changes nothing, so the engine refuses it as EMPTY_PROGRESS_CHANGE rather than storing
      // a card whose Old and New columns would print the same thing.
      const emptyTarget = seed.activities.reject.activity_id;
      const emptyProgress = await api(page, "POST", `${NS}/submit`, {
        activity_id: emptyTarget,
        expected_revision: (await activityRow(page, emptyTarget)).record_revision,
        proposed: {},
        update_id: `PCT-EMPTY-${stamp}`,
        reviewer_ids: [seed.user],
      });
      assert(
        emptyProgress.status === 400 && emptyProgress.body?.code === "EMPTY_PROGRESS_CHANGE",
        `a proposal that changes nothing answered ${emptyProgress.status}: ${JSON.stringify(emptyProgress.body)}`,
      );
      assert(
        emptyProgress.body?.contract_version === CONTRACT
          && Array.isArray(emptyProgress.body?.available_actions)
          && typeof emptyProgress.body?.message_key === "string",
        `the third envelope is not the shape the client parses: ${JSON.stringify(emptyProgress.body)}`,
      );
      const stillThere = await cardsRead(page, "state=pending&group_by=project");
      assert(
        !(stillThere.groups ?? []).flatMap((entry) => entry.cards ?? [])
          .some((card) => card.update_id === `PCT-EMPTY-${stamp}`),
        "a refused submit still stored a card",
      );
      await openStatusWindow(page);
      const state = await surface(page);
      const errorPaneAbsent = state.error_text.length === 0;
      assert(errorPaneAbsent, `the window painted an error pane it should not have: "${state.error_text}"`);
      const cardsBox = assertPainted(await painted(page, `${root} [data-su-region="cards"]`), "cards after the refusals");
      await capture(page, "S16-after-refusals");
      await closeStatusWindow(page);
      return {
        unknown: { status: unknown.status, code: unknown.body?.code, message_key: unknown.body?.message_key },
        bad_filter: { status: badFilter.status, code: badFilter.body?.code },
        empty_progress: { status: emptyProgress.status, code: emptyProgress.body?.code },
        cardsBox,
      };
    });

    report.result = "pass";
  } catch (error) {
    report.result = "fail";
    report.fatal = String(error && error.stack ? error.stack : error);
    try {
      await page.screenshot("status-updates-v26/failure.png");
      copyFileSync(join(outDir, "failure.png"), join(scratch, "failure.png"));
    } catch {
      notes.push("the failure screenshot could not be taken");
    }
    log(`\nFAILED: ${report.fatal}`);
  }

  report.finishedAt = new Date().toISOString();
  // The CI gate (docs/qa/tools/v26-help-parity-audit/ci-witness-verdict.mjs) certifies an artifact from its
  // top-level `status` and by recounting the scenario rows, and it refuses a report that omits either: run
  // 50461446516 printed 17/17 with zero exceptions and still read `problems=[status_absent]`. `result` stays as
  // the field this harness's own log and the evidence README read; `status` + the counters are the gate's.
  report.status = report.result;
  report.passed = scenarios.filter((row) => row && row.status === "pass").length;
  report.failed = scenarios.filter((row) => !row || row.status !== "pass").length;
  report.pngDigests = pngDigests();
  const reportFile = join(scratch, "witness-report.json");
  writeFileSync(reportFile, JSON.stringify(report, null, 2));
  writeFileSync(join(outDir, "witness-report.json"), JSON.stringify(report, null, 2));
  log(`\nwrote ${reportFile}`);
  log(`result=${report.result} status=${report.status} passed=${report.passed} failed=${report.failed} database=${report.isolation.database} production=${report.isolation.production}`);
  // Each capture is listed with the digest of the bytes on disk, so two runs that produced the same
  // PNG for different DOM states are visible in the log instead of only inside the artifact.
  for (const png of report.pngDigests) log(`md5 ${png.md5} ${png.bytes} status-updates-v26/${png.file}`);
  await page.cdp.send("Browser.close").catch(() => {});
  if (runtime) {
    try {
      const stopped = await runtime.stop();
      notes.push(`preview_stopped=${JSON.stringify(stopped ?? true)}`);
    } catch (error) {
      notes.push(`preview_stop_reported=${String(error)}`);
    }
  }
  const failed =
    report.result !== "pass" ||
    scenarios.some((row) => row.status !== "pass") ||
    exceptions.length > 0 ||
    consoleErrors.length > 0 ||
    apiFailures.length > 0;
  log(
    `scenarios=${scenarios.length} pass=${scenarios.filter((row) => row.status === "pass").length} ` +
      `exceptions=${exceptions.length} consoleErrors=${consoleErrors.length} apiFailures=${apiFailures.length}`,
  );
  log(`witness_exit=${failed ? 1 : 0}`);
  process.exit(failed ? 1 : 0);
}

async function loginAs(page, baseUrl, label) {
  await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
  const hasPersonas = await page.evaluate('Boolean(document.querySelector(".persona"))');
  if (!hasPersonas) {
    await page.evaluate(`(async () => { await fetch("/preview/logout", { method: "POST", redirect: "manual" }); })()`, { awaitPromise: true });
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, ".persona", "persona cards after sign out");
  }
  const clicked = await page.evaluate(`(() => {
    const button = [...document.querySelectorAll("form button")].find((item) => (item.textContent || "").trim().startsWith(${JSON.stringify(label)}));
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, `${label} login button is missing`);
  await page.waitForSelector(`[data-project-id="${PROJECT}"]`, "project selection", 30000);
  await page.click(`[data-project-id="${PROJECT}"]`);
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows", 30000);
  await sleep(1200);
  await setLanguage(page, "en");
}

function pngDigests() {
  if (!existsSync(outDir)) return [];
  return readdirSync(outDir)
    .filter((name) => name.endsWith(".png"))
    .sort()
    .map((name) => {
      const bytes = readFileSync(join(outDir, name));
      return { file: name, md5: createHash("md5").update(bytes).digest("hex"), bytes: bytes.length };
    });
}

main().catch((error) => {
  log(`FATAL ${String(error && error.stack ? error.stack : error)}`);
  log("witness_exit=1");
  process.exit(1);
});
