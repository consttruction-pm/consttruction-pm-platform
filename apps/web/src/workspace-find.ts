/**
 * UTIL-002d — Help v26 Edit > Find / Find Next over the active window.
 *
 * Help documents Find twice and identically, and it never describes a global search:
 *   `pages.txt:3011-3015` (Toolbars, printed p.30) — "Find" / "Opens the Find dialog box." and "In this
 *   dialog box, you can search for a value you specify in the active window.", with the window column
 *   `All` and the group `Find Toolbar` printed inline on line 3011;
 *   `pages.txt:5056-5060` (Using Hot Keys, printed p.63) — the same sentence against `Ctrl+F` and
 *   `Edit > Find`; the Edit-menu table on printed p.14 gives `Alt-E, F` and `Alt-E, N`
 *   (`pages.txt:2089`, `pages.txt:2090`), and `pages.txt:3026-3029` / `pages.txt:5070-5073` bind Find
 *   Next to the criteria "previously entered in the Find dialog box".
 * `grep -c "global search"` over the committed corpus is 0, so the surface searches the window the
 * user is standing in — which is why this module takes the active window as an argument instead of
 * assuming the activity table.
 *
 * Two row sources, because the windows are not one shape. The activity table does not keep every
 * project activity in the DOM: the probe of 2026-12-11 (`probe-find-dom.mjs` against the local
 * preview) counted 14 painted `<tr data-activity-id>` rows in a preview whose `/preview/health`
 * reports 560 activities, and collapsing a WBS branch removes more, so a DOM scan there would silently
 * miss rows — schedule and WBS hits come from the model those tables render (`state.activities`
 * through `activityCellValue`, `state.wbsNodes`) in the grid's own filtered order, and
 * `apps/web/e2e/edit-find-v26.mjs` re-measures the two numbers in the running page. A register window
 * stamps each row it paints, so there the search reads the displayed text: first the window's named
 * marker (`data-resource-row`, `data-role-row`, `data-risk-row`, …), each one taken from the module
 * that emits it and pinned by the anti-rot gate in `workspace-find.test.ts` — the probe confirmed
 * `tr[data-project-row]` and `tr[data-calendar-row]` in the live DOM — and `tbody tr, [role="row"]`
 * inside that window's pane for a table this map has not named yet.
 */
import { activityCellValue } from "./workspace-activity-scope.js";
import type { WorkspaceActivityRow, WorkspaceColumn, WorkspaceLocale, WorkspaceMenuKey, WorkspaceWbsNode } from "./workspace-model.js";
import { getWorkspaceLocaleDirection, translateWorkspaceUiText } from "./workspace-localization.js";

/** What the user typed: a value and the one option Help's dialog implies (case). */
export type FindCriteria = { value: string; caseSensitive: boolean };

/**
 * One place a value occurs. `key` is the reveal token the caller resolves (an activity id, a WBS id,
 * or the row's index in the register); `label` is the row text shown in the dialog; `detail` names
 * the field that matched, so a hit is never an unexplained highlight.
 */
export type FindHit = { key: string; label: string; detail: string };

const MAX_LABEL = 90;

function esc(value: string): string {
  return value.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

function label(text: string): string {
  const oneLine = text.replace(/\s+/g, " ").trim();
  return oneLine.length > MAX_LABEL ? `${oneLine.slice(0, MAX_LABEL - 1)}…` : oneLine;
}

function matches(haystack: string, criteria: FindCriteria): boolean {
  const needle = criteria.value.trim();
  if (!needle) return false;
  return criteria.caseSensitive ? haystack.includes(needle) : haystack.toLowerCase().includes(needle.toLowerCase());
}

function cellText(value: string | number | boolean | null): string {
  if (value === null || value === undefined) return "";
  if (typeof value === "boolean") return value ? "true" : "false";
  return String(value);
}

/**
 * Activities are searched in the order the grid lays them out, over the identity fields plus the
 * columns the current layout actually displays. A row yields one hit (the first field that matched),
 * because Help's Find Next walks *occurrences the user can step to*, and a row that answers twice in
 * the same place would make F3 look broken.
 */
export function activityFindHits(
  activities: readonly WorkspaceActivityRow[],
  columns: readonly WorkspaceColumn[],
  criteria: FindCriteria,
  locale: WorkspaceLocale,
): FindHit[] {
  const identity: Array<[string, (activity: WorkspaceActivityRow) => string]> = [
    [translateWorkspaceUiText(locale, "Activity ID", "شناسهٔ فعالیت"), (activity) => activity.id],
    [translateWorkspaceUiText(locale, "Activity Code", "کد فعالیت"), (activity) => activity.code],
    [translateWorkspaceUiText(locale, "Activity Name", "نام فعالیت"), (activity) => activity.name],
    [translateWorkspaceUiText(locale, "WBS", "ساختار شکست"), (activity) => activity.wbsId],
  ];
  const hits: FindHit[] = [];
  for (const activity of activities) {
    const hit = (detail: string): void => {
      hits.push({ key: `activity:${activity.id}`, label: label(activity.name || activity.id), detail });
    };
    for (const [field, read] of identity) {
      if (matches(read(activity), criteria)) {
        hit(field);
        break;
      }
    }
    if (hits.some((entry) => entry.key === `activity:${activity.id}`)) continue;
    for (const column of columns) {
      const value = cellText(activityCellValue(activity, column.id));
      if (!value || !matches(value, criteria)) continue;
      hit(column.label);
      break;
    }
  }
  return hits;
}

/**
 * The WBS window's rows are the structure nodes the register renders, and Find searches the values that
 * register displays: the code, the name, the status, and the two numeric columns the register prints as
 * its own cells. `R${recordRevision}` is the revision cell's rendered form — `workspace-view.ts` writes
 * `R${node.recordRevision}` into `td.cp-wbs-revision-cell`, and `workspace-find.test.ts` fails if that
 * cell stops carrying the prefix, so the searched text cannot drift from the painted text.
 */
export function wbsFindHits(nodes: readonly WorkspaceWbsNode[], criteria: FindCriteria): FindHit[] {
  const hits: FindHit[] = [];
  for (const node of nodes) {
    const text = [node.localCode, node.name, node.status ?? "", String(node.sequenceNumber), `R${node.recordRevision}`].join(" ");
    if (matches(text, criteria)) {
      hits.push({ key: `wbs:${node.id}`, label: label(`${node.localCode} ${node.name}`), detail: node.localCode });
    }
  }
  return hits;
}

/**
 * The row markers each register window puts on its own rows. Every entry is read out of the module
 * that renders it, and `workspace-find.test.ts` fails if that attribute disappears from the source;
 * `tr[data-project-row]` and `tr[data-calendar-row]` were additionally confirmed in the live preview
 * DOM on 2026-12-11. The schedule and WBS windows are absent because their hits come from the model.
 */
export const FIND_ROW_MARKERS: Readonly<Partial<Record<WorkspaceMenuKey, string>>> = {
  project: "tr[data-project-row]",
  resources: "[data-resource-row]",
  roles: "[data-role-row]",
  risks: "[data-risk-row]",
  issues: "[data-issue-row]",
  documents: "[data-document-row]",
  expenses: "[data-expense-row]",
  thresholds: "[data-threshold-row]",
  reports: "[data-report-row]",
  calendars: "[data-calendar-row]",
  assignments: "[data-assignment-row]",
};

const FALLBACK_ROWS = "tbody tr, [role=\"row\"]";

/**
 * The rows of one window, in display order. The named marker wins when the window has rendered rows
 * under it; `tbody tr` covers a register the map has not named, so an unmapped table is searchable
 * rather than silently excluded.
 */
export function findWindowRows(root: Element, window: WorkspaceMenuKey): Element[] {
  const marker = FIND_ROW_MARKERS[window];
  const collected = (selector: string): Element[] =>
    [...root.querySelectorAll(selector)].filter((row) => (row.textContent || "").trim().length > 0);
  if (marker) {
    const marked = collected(marker);
    if (marked.length) return marked;
  }
  return collected(FALLBACK_ROWS);
}

/** Text-based hits over rendered rows; the index is the reveal token. */
export function elementFindHits(rows: readonly Element[], criteria: FindCriteria): FindHit[] {
  const hits: FindHit[] = [];
  rows.forEach((row, index) => {
    const text = (row.textContent || "").replace(/\s+/g, " ").trim();
    if (!text || !matches(text, criteria)) return;
    const cells = [...row.querySelectorAll("td, th")];
    const matchedCell = cells.find((cell) => matches((cell.textContent || "").replace(/\s+/g, " ").trim(), criteria));
    hits.push({
      key: `row:${index}`,
      label: label(text),
      detail: matchedCell ? label(matchedCell.textContent || "") : label(text),
    });
  });
  return hits;
}

/** Find Next wraps: after the last occurrence comes the first, which is what F3 must do. */
export function nextFindCursor(cursor: number, length: number): number {
  if (length <= 0) return -1;
  return (cursor + 1) % length;
}

const FIND_TEXT = {
  title: { en: "Find", fa: "یافتن" },
  inWindow: { en: "Search in window", fa: "جست‌وجو در پنجره" },
  value: { en: "Find value", fa: "مقدار مورد جست‌وجو" },
  caseSensitive: { en: "Match case", fa: "حساس به حروف بزرگ/کوچک" },
  find: { en: "Find", fa: "یافتن" },
  findNext: { en: "Find Next", fa: "یافتن مورد بعدی" },
  close: { en: "Close", fa: "بستن" },
  blank: { en: "Enter a value to find.", fa: "برای یافتن، یک مقدار وارد کنید." },
  none: { en: "No occurrence in this window.", fa: "هیچ موردی در این پنجره پیدا نشد." },
  matched: { en: "occurrences in this window", fa: "مورد در این پنجره" },
  current: { en: "current", fa: "مورد فعلی" },
  field: { en: "field", fa: "فیلد" },
} as const;

export type FindTextKey = keyof typeof FIND_TEXT;

export function findText(locale: WorkspaceLocale, key: FindTextKey): string {
  const entry = FIND_TEXT[key];
  return translateWorkspaceUiText(locale, entry.en, entry.fa);
}

/** The whole dialog body for one state, so the two locales render from one table. */
export function findDialogMarkup(input: {
  windowTitle: string;
  criteria: FindCriteria;
  hits: readonly FindHit[];
  cursor: number;
  notice: "blank" | "none" | null;
  locale: WorkspaceLocale;
}): string {
  const { criteria, hits, cursor, locale } = input;
  const current = cursor >= 0 && cursor < hits.length ? hits[cursor] : null;
  const notice = input.notice
    ? `<p class="cp-find-note" data-find-note="${input.notice}">${esc(findText(locale, input.notice))}</p>`
    : "";
  const counter = hits.length
    ? `<p class="cp-find-counts"><output data-find-matched>${hits.length}</output> ${esc(findText(locale, "matched"))}${
      current ? ` · ${esc(findText(locale, "current"))} <output data-find-current>${cursor + 1}</output>` : ""
    }</p>`
    : "";
  const rows = hits
    .map((hit, index) => `<li class="cp-find-hit${index === cursor ? " is-current" : ""}" data-find-hit="${index}" data-find-key="${esc(hit.key)}">
        <button type="button" data-find-goto="${index}">${esc(hit.label)}</button>
        <span class="cp-find-hit-field">${esc(hit.detail)} <em>${esc(findText(locale, "field"))}</em></span>
      </li>`)
    .join("");
  return `<div class="cp-find-form">
      <p class="cp-find-window" data-find-window="${esc(input.windowTitle)}">${esc(findText(locale, "inWindow"))}: ${esc(input.windowTitle)}</p>
      <label>${esc(findText(locale, "value"))}<input type="text" name="findValue" value="${esc(criteria.value)}" autocomplete="off" spellcheck="false" maxlength="200" data-find-value></label>
      <label class="cp-find-case"><input type="checkbox" name="findCase"${criteria.caseSensitive ? " checked" : ""} data-find-case> ${esc(findText(locale, "caseSensitive"))}</label>
      ${notice}${counter}
      ${rows ? `<ol class="cp-find-hits" data-find-hits>${rows}</ol>` : ""}
    </div>`;
}

/** What Find Next needs after the dialog has closed: the criteria and the rows they matched. */
type FindSession = {
  window: WorkspaceMenuKey;
  criteria: FindCriteria;
  collect: () => FindHit[];
  reveal: (hit: FindHit, index: number) => void;
  cursor: number;
};

let lastFindSession: FindSession | null = null;

/** Test seam and project-switch reset: a stale result set must never survive a window change. */
export function clearWorkspaceFindSession(): void {
  lastFindSession = null;
}

/**
 * Records the criteria a Find was run with. The dialog calls this, and a caller that resolves hits
 * itself (a keyboard repeat after the dialog has been closed) can too — which is what keeps Help's
 * "the search criteria you previously entered in the Find dialog box" true outside the dialog.
 */
export function rememberWorkspaceFind(input: {
  window: WorkspaceMenuKey;
  criteria: FindCriteria;
  collect: () => FindHit[];
  reveal: (hit: FindHit, index: number) => void;
}): void {
  lastFindSession = { ...input, cursor: -1 };
}

export function workspaceFindSession(): { window: WorkspaceMenuKey; criteria: FindCriteria; hits: number } | null {
  if (!lastFindSession) return null;
  return { window: lastFindSession.window, criteria: { ...lastFindSession.criteria }, hits: lastFindSession.collect().length };
}

/**
 * Steps to the next occurrence of the *last* Find (Help's Find Next). Returns false when there is no
 * remembered Find, when it belongs to another window, or when its rows no longer exist — in each case
 * the caller falls back to opening the dialog, which is the only honest answer.
 */
export function repeatWorkspaceFind(window: WorkspaceMenuKey): boolean {
  const session = lastFindSession;
  if (!session || session.window !== window) return false;
  const hits = session.collect();
  if (!hits.length) return false;
  session.cursor = nextFindCursor(session.cursor, hits.length);
  const hit = hits[session.cursor];
  if (!hit) return false;
  session.reveal(hit, session.cursor);
  return true;
}

export type WorkspaceFindOptions = Readonly<{
  window: WorkspaceMenuKey;
  windowTitle: string;
  locale: WorkspaceLocale;
  /** Pre-fills the value box, the way Replace starts from the text the Find box holds. */
  seedValue?: string;
  /** Recomputed on every Find and every Find Next, so a repaint cannot leave a phantom hit. */
  collectHits: (criteria: FindCriteria) => FindHit[];
  revealHit: (hit: FindHit, index: number) => void;
  onClosed?: () => void;
}>;

/** Opens Help's Find dialog box for one window and keeps its result set for Find Next. */
export function mountWorkspaceFindDialog(options: WorkspaceFindOptions): void {
  document.querySelectorAll<HTMLElement>("[data-find-dialog]").forEach((element) => element.remove());
  const dialog = document.createElement("dialog");
  dialog.className = "cp-desktop-dialog cp-find-dialog cp-modal-register";
  dialog.dataset.findDialog = "";
  dialog.setAttribute("dir", getWorkspaceLocaleDirection(options.locale));
  dialog.setAttribute("aria-label", findText(options.locale, "title"));
  // The fallback branch of `render` can hand focus back to the dialog itself when the control the user
  // was on has no identity to restore; a modally shown <dialog> is focusable, and this makes that true
  // in every engine rather than relying on the modal rule.
  dialog.tabIndex = -1;
  const body = document.createElement("div");
  body.dataset.findHost = "";
  const footer = document.createElement("div");
  footer.className = "cp-dialog-buttons";
  footer.innerHTML = `<button type="button" class="cp-primary" data-find-action="find">${esc(findText(options.locale, "find"))}</button>
    <button type="button" data-find-action="next">${esc(findText(options.locale, "findNext"))}</button>
    <button type="button" data-find-action="close">${esc(findText(options.locale, "close"))}</button>`;
  dialog.append(body, footer);
  document.body.append(dialog);
  if (typeof dialog.showModal === "function") dialog.showModal();

  const state = {
    criteria: { value: options.seedValue ?? "", caseSensitive: false } as FindCriteria,
    hits: [] as FindHit[],
    cursor: -1,
    notice: null as "blank" | "none" | null,
  };

  const close = (): void => {
    if (typeof dialog.close === "function" && dialog.open) {
      // `dialog.close()` leaves the element mounted (a closed <dialog> is hidden, not gone), so the
      // node would still answer `[data-find-dialog]` after the user dismissed it. The listener below
      // removes it.
      dialog.close();
      return;
    }
    dialog.remove();
    options.onClosed?.();
  };
  dialog.addEventListener("close", () => {
    dialog.remove();
    options.onClosed?.();
  });

  /**
   * Where the keyboard was inside the host before a re-render replaced it. `null` means focus was not
   * in this region, so the render must not claim it; the empty string means it was on a control this
   * function cannot name, which still counts as "inside the dialog".
   */
  const focusIdentity = (): string | null => {
    const active = document.activeElement;
    if (!(active instanceof HTMLElement) || !body.contains(active)) return null;
    const index = active.dataset.findGoto;
    if (index !== undefined) return `[data-find-goto="${index}"]`;
    if (active.hasAttribute("data-find-value")) return "[data-find-value]";
    if (active.hasAttribute("data-find-case")) return "[data-find-case]";
    return "";
  };

  const render = (): void => {
    const restore = focusIdentity();
    body.innerHTML = findDialogMarkup({
      windowTitle: options.windowTitle,
      criteria: state.criteria,
      hits: state.hits,
      cursor: state.cursor,
      notice: state.notice,
      locale: options.locale,
    });
    const value = body.querySelector<HTMLInputElement>("[data-find-value]");
    if (value) {
      value.addEventListener("input", () => { state.criteria.value = value.value; });
      value.addEventListener("keydown", (event) => {
        if (event.key === "Enter") { event.preventDefault(); runFind(); }
      });
    }
    const caseBox = body.querySelector<HTMLInputElement>("[data-find-case]");
    if (caseBox) caseBox.addEventListener("change", () => { state.criteria.caseSensitive = caseBox.checked; });
    for (const button of body.querySelectorAll<HTMLElement>("[data-find-goto]")) {
      const index = Number(button.dataset.findGoto);
      if (!Number.isFinite(index)) continue;
      button.addEventListener("click", () => goto(index));
    }
    // Stepping through the hit list rebuilds this region, and the button the user activated is gone with
    // the old tree: focus would drop to `document.body`, out of a dialog that is still modal, and the
    // keyboard would have nowhere to continue from. Put it back on the same control of the new tree.
    if (!restore) {
      if (restore === "") dialog.focus();
      return;
    }
    body.querySelector<HTMLElement>(restore)?.focus();
  };

  const run = (reveal: boolean): void => {
    if (!state.criteria.value.trim()) {
      state.hits = [];
      state.cursor = -1;
      state.notice = "blank";
      clearWorkspaceFindSession();
      render();
      return;
    }
    state.hits = options.collectHits(state.criteria);
    state.notice = state.hits.length ? null : "none";
    state.cursor = state.hits.length ? 0 : -1;
    rememberWorkspaceFind({
      window: options.window,
      criteria: { ...state.criteria },
      collect: () => options.collectHits(state.criteria),
      reveal: (hit, index) => { state.cursor = index; options.revealHit(hit, index); render(); },
    });
    if (lastFindSession) lastFindSession.cursor = state.cursor;
    if (reveal && state.hits[0]) options.revealHit(state.hits[0], 0);
    render();
  };
  const runFind = (): void => run(true);
  const goto = (index: number): void => {
    const hit = state.hits[index];
    if (!hit) return;
    state.cursor = index;
    if (lastFindSession) lastFindSession.cursor = index;
    options.revealHit(hit, index);
    render();
  };

  footer.querySelector<HTMLButtonElement>("[data-find-action=\"find\"]")?.addEventListener("click", runFind);
  footer.querySelector<HTMLButtonElement>("[data-find-action=\"next\"]")?.addEventListener("click", () => {
    if (!state.hits.length) { runFind(); return; }
    state.cursor = nextFindCursor(state.cursor, state.hits.length);
    const hit = state.hits[state.cursor];
    if (!hit) return;
    if (lastFindSession) lastFindSession.cursor = state.cursor;
    options.revealHit(hit, state.cursor);
    render();
  });
  footer.querySelector<HTMLButtonElement>("[data-find-action=\"close\"]")?.addEventListener("click", close);
  dialog.addEventListener("cancel", (event) => { event.preventDefault(); close(); });

  render();
  if (!state.criteria.value) body.querySelector<HTMLInputElement>("[data-find-value]")?.focus();
}
