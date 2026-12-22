import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import {
  ISSUE_PRIORITIES,
  ISSUE_STATUSES,
  ISSUE_TYPES,
  notifyIssue,
  parseIssue,
} from "./workspace-issues.js";

/**
 * The Issue Navigator window (Help v26 Ch.6 "Use the issue navigator", pages.txt:16700-16701 on the
 * page footed `Page 43 of 61`, and the "Issue Navigator dialog box" reference, pages.txt:32776-32789
 * on the page footed `Page 92 of 187`).
 *
 * This is not a second register. It is one aggregated read of the same `p6_issue` records over
 * every project the session can see, and its purpose is the jump: "Select the issue you want to
 * review", then open it in the window that holds its details — in that issue's own project. Every
 * status, priority and type the table shows came from the server; nothing here re-derives the
 * register's rules.
 */

export const ISSUE_NAVIGATOR_API_VERSION = "p6-issue-navigator.v1";
export const ISSUE_NAVIGATOR_PATH = "/api/p6/issue-navigator";

/** Help, Issue Navigator dialog box: the table "Lists open issues", so open work is the default. */
export type NavigatorState = "open" | "all";

/**
 * Which of Help's five destination buttons a row runs (Issue Navigator dialog box, printed Page 92
 * of 187: Tracking, Activities, WBS, Resources, Issue Details). Help's sixth entry, Notify, is not a
 * destination — "Sends email about the selected issue" — so it is its own control below, not a target.
 */
export type NavigatorTarget = "tracking" | "activities" | "wbs" | "resources" | "issues";

export type NavigatorRow = {
  project_id: string;
  project_revision: number;
  issue: ReturnType<typeof parseIssue>;
};

export type NavigatorResult = {
  state: string;
  status: string | null;
  scanned_projects: number;
  skipped: { project_id: string; error: string }[];
  truncated: boolean;
  limit: number | null;
  listed_by_project: { project_id: string; count: number }[];
  rows: NavigatorRow[];
};

export type NavigatorQuery = {
  state: NavigatorState;
  status: string;
  priority: string;
  owner: string;
  issueType: string;
  search: string;
  limit: number | null;
  projects: readonly string[];
};

export type NavigatorProjectOption = { project_id: string; name: string };

export type NavigatorPageOptions = {
  transport: ApiTransport;
  /** The open project's context authenticates the read; the rows are not limited to it. */
  context: ProjectContext;
  locale: string;
  /** Project names are presentation only; the server decides which projects were scanned. */
  projects: readonly NavigatorProjectOption[];
  /** Run one of Help's destination buttons for the selected row. */
  onJump?: (target: NavigatorTarget, row: NavigatorRow) => void;
};

function text(locale: string, en: string, fa: string): string {
  return locale.split("-")[0] === "fa" ? fa : en;
}

function escapeHtml(value: string): string {
  return value
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function localError(code: string): ApiResult<never> {
  return {
    ok: false,
    error: { code, retryable: false, message_key: "error.request.invalid", available_actions: [] },
  };
}

function nullableText(value: unknown): string | null {
  return typeof value === "string" && value.trim() ? value : null;
}

/**
 * The query the window sends. A cleared control is absent, not empty: the server treats a blank
 * filter value as an invalid vocabulary rather than as "no filter", and an empty field in the
 * layout means the user removed the filter.
 */
export function issueNavigatorQuery(query: NavigatorQuery): string {
  const params = new URLSearchParams();
  if (query.state !== "open") params.set("state", query.state);
  if (query.status.trim()) params.set("status", query.status.trim());
  if (query.priority.trim()) params.set("priority", query.priority.trim());
  if (query.owner.trim()) params.set("owner", query.owner.trim());
  if (query.issueType.trim()) params.set("issue_type", query.issueType.trim());
  if (query.search.trim()) params.set("search", query.search.trim());
  if (query.limit !== null) params.set("limit", String(query.limit));
  for (const projectId of query.projects) {
    if (projectId.trim()) params.append("project", projectId.trim());
  }
  const encoded = params.toString();
  return encoded ? `?${encoded}` : "";
}

/** Read the aggregated contract, refusing a payload that is not the contract this window parses. */
export function parseNavigator(value: unknown): NavigatorResult {
  if (!isRecord(value) || value.contract_version !== ISSUE_NAVIGATOR_API_VERSION) {
    throw new Error("INVALID_NAVIGATOR_RESPONSE");
  }
  if (value.kind !== "p6_issue_navigator" || !Array.isArray(value.issues)) {
    throw new Error("INVALID_NAVIGATOR_RESPONSE");
  }
  const rows = value.issues.map((item) => {
    if (!isRecord(item) || !isRecord(item.scope)) throw new Error("INVALID_NAVIGATOR_ROW");
    const projectId = item.scope.project_id;
    if (typeof projectId !== "string" || !projectId) throw new Error("INVALID_NAVIGATOR_ROW");
    const revision = item.scope.project_revision;
    if (typeof revision !== "number" || !Number.isSafeInteger(revision) || revision < 0) {
      throw new Error("INVALID_NAVIGATOR_ROW");
    }
    // The row's issue body is the same DTO the single-project register reads, so it is parsed by
    // the same function rather than by a second, looser copy.
    return { project_id: projectId, project_revision: revision, issue: parseIssue(item) };
  });
  const skipped = Array.isArray(value.skipped)
    ? value.skipped.flatMap((item) => {
        if (!isRecord(item)) return [];
        const projectId = nullableText(item.project_id);
        const error = nullableText(item.error);
        return projectId && error ? [{ project_id: projectId, error }] : [];
      })
    : [];
  const listed = Array.isArray(value.listed_by_project)
    ? value.listed_by_project.flatMap((item) => {
        if (!isRecord(item) || typeof item.project_id !== "string") return [];
        const count = typeof item.count === "number" && Number.isSafeInteger(item.count) ? item.count : 0;
        return [{ project_id: item.project_id, count }];
      })
    : [];
  return {
    state: typeof value.state === "string" ? value.state : "open",
    status: nullableText(value.status),
    scanned_projects:
      typeof value.scanned_projects === "number" ? value.scanned_projects : rows.length,
    skipped,
    truncated: value.truncated === true,
    limit: typeof value.limit === "number" ? value.limit : null,
    listed_by_project: listed,
    rows,
  };
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

export async function loadIssueNavigator(
  transport: ApiTransport,
  context: ProjectContext,
  query: NavigatorQuery,
): Promise<ApiResult<NavigatorResult>> {
  const result = await transport.get<unknown>(
    `${ISSUE_NAVIGATOR_PATH}${issueNavigatorQuery(query)}`,
    context,
  );
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseNavigator(result.data) };
  } catch (error) {
    return localError(error instanceof Error ? error.message : "INVALID_NAVIGATOR_RESPONSE");
  }
}

type PageState = {
  status: "loading" | "ready" | "error";
  errorCode: string | null;
  result: NavigatorResult | null;
  selectedKey: string | null;
  filters: {
    state: NavigatorState;
    status: string;
    priority: string;
    owner: string;
    issueType: string;
    search: string;
  };
  scopeAllProjects: boolean;
  busy: boolean;
  pendingReload: boolean;
  // Help's Notify answer, kept in the window that asked: the receipt is about this row, and closing
  // the dialog to report it would hide the evidence the operator needs to read.
  notice: { kind: "ok" | "error"; message: string } | null;
  notifying: boolean;
};

/** Identity of a row across projects: the register's own id is only unique inside its project. */
export function navigatorRowKey(projectId: string, issueId: string): string {
  return `${projectId}/${issueId}`;
}

/**
 * Which of Help's buttons the selected row can honestly run. Each destination needs the link the issue
 * record carries: Activities and WBS their activity and WBS reference, Tracking its assigned
 * tracking layout ("display the selected issue's details with its assigned tracking layout"),
 * Resources its assigned resource ("display the selected issue's resource details in the Resources
 * window"). Issue Details always works, because every row came from a register that can show it.
 * Notify is not in this table: it opens no window and needs no link, only a selected row, so it is
 * rendered as its own control and stays disabled until something is selected.
 */
export function navigatorRowCommands(
  row: NavigatorRow | null,
): Record<NavigatorTarget, boolean> {
  return {
    tracking: Boolean(row?.issue.trackingLayoutId),
    activities: Boolean(row?.issue.activityId),
    wbs: Boolean(row?.issue.wbsId),
    resources: Boolean(row?.issue.resourceId),
    issues: Boolean(row),
  };
}

/** A row is addressable only while its project is still one this session may open. */
export function navigatorProjectsSelectable(
  result: NavigatorResult | null,
  options: readonly NavigatorProjectOption[],
): NavigatorProjectOption[] {
  if (!result) return [];
  const scanned = new Set(result.rows.map((row) => row.project_id));
  for (const project of result.listed_by_project) scanned.add(project.project_id);
  return options.filter((project) => scanned.has(project.project_id));
}

export function mountWorkspaceIssueNavigatorPage(
  host: HTMLElement,
  options: NavigatorPageOptions,
): void {
  if (host.dataset.issueNavigatorMounted === "true") return;
  host.dataset.issueNavigatorMounted = "true";
  const { transport, context, locale, projects } = options;
  const projectName = (projectId: string): string =>
    projects.find((project) => project.project_id === projectId)?.name || projectId;
  const state: PageState = {
    status: "loading",
    errorCode: null,
    result: null,
    selectedKey: null,
    filters: { state: "open", status: "", priority: "", owner: "", issueType: "", search: "" },
    // Help's window is about the open projects; CUBI's default stays on the whole visible set so a
    // reader sees the aggregation the acceptance row asks for, and this switch narrows it.
    scopeAllProjects: true,
    busy: false,
    pendingReload: false,
    notice: null,
    notifying: false,
  };
  const say = (en: string, fa: string): string => text(locale, en, fa);
  const labelFor = (value: string): string => value;

  const selectedRow = (): NavigatorRow | null =>
    state.result?.rows.find((row) => navigatorRowKey(row.project_id, row.issue.issueId) === state.selectedKey)
      ?? null;

  function optionList(values: readonly string[], current: string, allLabel: string): string {
    const known = values.includes(current);
    const prefix = current && !known
      ? `<option value="${escapeHtml(current)}" selected>${escapeHtml(current)}</option>`
      : "";
    return (
      prefix
      + `<option value=""${current ? "" : " selected"}>${escapeHtml(allLabel)}</option>`
      + values.map((value) =>
        `<option value="${escapeHtml(value)}"${value === current ? " selected" : ""}>${escapeHtml(labelFor(value))}</option>`,
      ).join("")
    );
  }

  function renderControls(): string {
    const allLabel = say("All", "همه");
    const scopeChoice = state.scopeAllProjects
      ? say("All my projects", "همهٔ پروژه‌های من")
      : say("This project only", "فقط همین پروژه");
    return `<div class="cp-issue-nav-options" data-nav-role="display-options">
      <label class="cp-issue-nav-toggle"><input type="checkbox" data-nav-action="toggle-all-state"${
        state.filters.state === "all" ? " checked" : ""
      }><span>${escapeHtml(say("Display resolved and closed issues", "نمایش مسائل حل‌شده و بسته"))}</span></label>
      <label><span>${escapeHtml(say("Projects", "پروژه‌ها"))}</span><select data-nav-role="scope" data-nav-action="change-scope">
        <option value="all"${state.scopeAllProjects ? " selected" : ""}>${escapeHtml(scopeChoice)}</option>
        <option value="current"${state.scopeAllProjects ? "" : " selected"}>${escapeHtml(
          `${say("Current project", "پروژهٔ فعلی")} — ${projectName(context.project_id)}`,
        )}</option>
      </select></label>
      <label><span>${escapeHtml(say("Status", "وضعیت"))}</span><select data-nav-filter="status">${
        optionList(ISSUE_STATUSES, state.filters.status, allLabel)
      }</select></label>
      <label><span>${escapeHtml(say("Priority", "اولویت"))}</span><select data-nav-filter="priority">${
        optionList(ISSUE_PRIORITIES, state.filters.priority, allLabel)
      }</select></label>
      <label><span>${escapeHtml(say("Type", "نوع"))}</span><select data-nav-filter="issueType">${
        optionList(ISSUE_TYPES, state.filters.issueType, allLabel)
      }</select></label>
      <label><span>${escapeHtml(say("Owner", "مسئول"))}</span><input type="text" data-nav-filter="owner" value="${
        escapeHtml(state.filters.owner)
      }" placeholder="${escapeHtml(say("any", "هرکس"))}"></label>
      <label><span>${escapeHtml(say("Search", "جستجو"))}</span><input type="search" data-nav-filter="search" value="${
        escapeHtml(state.filters.search)
      }" placeholder="${escapeHtml(say("ID, title, description or owner", "شناسه، عنوان، شرح یا مسئول"))}"></label>
      <button type="button" data-nav-action="reload">${escapeHtml(say("Reload", "خواندن دوباره"))}</button>
    </div>`;
  }

  function renderTable(): string {
    if (state.status === "loading") {
      return `<div class="cp-calendar-empty" role="status">${escapeHtml(
        say("Reading issues from your projects…", "در حال خواندن مسائل پروژه‌های شما…"),
      )}</div>`;
    }
    if (state.status === "error") {
      return `<div class="cp-calendar-empty" role="alert">${escapeHtml(
        say("The Issue Navigator could not be read", "خواندن ناوبری مسئله ناموفق بود"),
      )} (${escapeHtml(state.errorCode ?? "unknown")})</div>`;
    }
    const result = state.result;
    if (!result) return "";
    if (!result.rows.length) {
      const filtered = Boolean(
        state.filters.status || state.filters.priority || state.filters.issueType
          || state.filters.owner || state.filters.search,
      );
      return `<div class="cp-calendar-empty">${escapeHtml(filtered
        ? say("No issue matches the current filters.", "هیچ مسئله‌ای با پالایه‌های فعلی مطابقت ندارد.")
        : result.state === "all"
          ? say("No issues are stored in these projects.", "در این پروژه‌ها مسئله‌ای ذخیره نشده است.")
          : say("No project has an open issue.", "هیچ پروژه‌ای مسئلهٔ باز ندارد."))}</div>`;
    }
    const head = [
      say("Project", "پروژه"),
      say("Issue ID", "شناسهٔ مسئله"),
      say("Title", "عنوان"),
      say("Type", "نوع"),
      say("Status", "وضعیت"),
      say("Priority", "اولویت"),
      say("Owner", "مسئول"),
      say("Due Date", "تاریخ سررسید"),
      say("Rev", "ویرایش"),
    ];
    const body = result.rows.map((row) => {
      const key = navigatorRowKey(row.project_id, row.issue.issueId);
      const active = key === state.selectedKey;
      return `<tr data-issue-nav-row data-nav-key="${escapeHtml(key)}" data-project-id="${
        escapeHtml(row.project_id)
      }" data-issue-id="${escapeHtml(row.issue.issueId)}" tabindex="0" role="button" aria-selected="${
        active
      }" class="${active ? "is-selected" : ""}"><td>${escapeHtml(projectName(row.project_id))}</td><td><strong>${
        escapeHtml(row.issue.issueId)
      }</strong></td><td>${escapeHtml(row.issue.title)}</td><td>${escapeHtml(row.issue.issueType)}</td><td><span class="cp-issue-status" data-status="${
        escapeHtml(row.issue.status)
      }">${escapeHtml(row.issue.status)}</span></td><td><span class="cp-issue-priority" data-priority="${
        escapeHtml(row.issue.priority)
      }">${escapeHtml(row.issue.priority)}</span></td><td>${escapeHtml(row.issue.owner)}</td><td>${
        escapeHtml(row.issue.dueDate ?? "—")
      }</td><td>${row.issue.recordRevision}</td></tr>`;
    }).join("");
    return `<table class="cp-admin-table"><thead><tr>${
      head.map((column) => `<th>${escapeHtml(column)}</th>`).join("")
    }</tr></thead><tbody>${body}</tbody></table>`;
  }

  function renderFooter(): string {
    const row = selectedRow();
    const commands = navigatorRowCommands(row);
    const button = (target: NavigatorTarget, en: string, fa: string): string =>
      `<button type="button" data-nav-jump="${target}"${
        commands[target] ? "" : " disabled"
      } title="${escapeHtml(commands[target]
        ? say(`Open this issue in its ${target} view`, `بازکردن این مسئله در نمای ${target}`)
        : say("The selected issue has no link for this view.", "مسئلهٔ انتخاب‌شده پیوندی به این نما ندارد."))}">${
        escapeHtml(say(en, fa))
      }</button>`;
    const summary = summarize(state.result, say, state.scopeAllProjects ? null : context.project_id);
    // The order is Help's own (printed Page 92 of 187): Tracking, Activities, WBS, Resources,
    // Issue Details, Notify. Notify is last because it is the one entry that opens no window, and it
    // is labelled with what this product actually does — the request is recorded, no mail is sent.
    return `<div class="cp-issue-nav-summary" role="status">${escapeHtml(summary)}</div>
      ${state.notice
        ? `<p class="cp-issue-nav-notice" data-nav-notice="${state.notice.kind}" role="${
          state.notice.kind === "ok" ? "status" : "alert"
        }">${escapeHtml(state.notice.message)}</p>`
        : ""}
      <div class="cp-dialog-buttons">
        ${button("tracking", "Tracking", "رهگیری")}
        ${button("activities", "Activities", "فعالیت‌ها")}
        ${button("wbs", "WBS", "ساختار WBS")}
        ${button("resources", "Resources", "منابع")}
        ${button("issues", "Issue Details", "جزئیات مسئله")}
        <button type="button" data-nav-notify${row && !state.notifying ? "" : " disabled"}>${
          escapeHtml(state.notifying
            ? say("Recording…", "در حال ثبت…")
            : say("Notify", "اطلاع دادن"))
        }</button>
        <button type="button" data-nav-action="close-dialog">${escapeHtml(say("Close", "بستن"))}</button>
      </div>`;
  }

  // render() replaces the whole body, and the scrollable table is one of the nodes it replaces, so a
  // repaint would otherwise snap the list back to its first row: arming an issue twenty rows down, or
  // reloading while one is armed, would hide the record the user is looking at. The offset is read off
  // the outgoing container and written to the incoming one, and an armed row the carried offset no
  // longer covers is brought back into view. A minimal DOM shim that models neither scrollTop nor
  // querySelector just skips both steps, which is why each is probed rather than assumed.
  function navTable(): HTMLElement | null {
    return typeof host.querySelector === "function"
      ? host.querySelector<HTMLElement>("[data-nav-role='table']")
      : null;
  }

  function keepScroll(incoming: HTMLElement | null, kept: number): void {
    if (!incoming) return;
    if (kept > 0) incoming.scrollTop = kept;
    if (!state.selectedKey) return;
    const armed = typeof incoming.querySelector === "function"
      ? incoming.querySelector<HTMLElement>(
        `[data-issue-nav-row][data-nav-key=${JSON.stringify(state.selectedKey)}]`)
      : null;
    armed?.scrollIntoView?.({ block: "nearest" });
  }

  function render(): void {
    const outgoing = navTable();
    const kept = typeof outgoing?.scrollTop === "number" ? outgoing.scrollTop : 0;
    host.innerHTML = `<h3 id="cp-issue-navigator-heading">${escapeHtml(say("Issue Navigator", "ناوبری مسئله"))}</h3>
      ${renderControls()}
      <div class="cp-issue-nav-table" data-nav-role="table">${renderTable()}</div>
      ${renderFooter()}`;
    keepScroll(navTable(), kept);
  }

  function query(): NavigatorQuery {
    return {
      state: state.filters.state,
      status: state.filters.status,
      priority: state.filters.priority,
      owner: state.filters.owner,
      issueType: state.filters.issueType,
      search: state.filters.search,
      limit: null,
      projects: state.scopeAllProjects ? [] : [context.project_id],
    };
  }

  async function reload(): Promise<void> {
    if (state.busy) {
      // A control changed while a read was already in flight. Silently dropping that change would
      // leave the table showing one filter while the field beside it shows another, so the settled
      // read is re-run with the controls as they now stand. One change during a read costs one
      // re-read, not a queue: repeated typing collapses into the same follow-up request.
      state.pendingReload = true;
      return;
    }
    state.busy = true;
    state.pendingReload = false;
    state.status = "loading";
    state.errorCode = null;
    render();
    const result = await loadIssueNavigator(transport, context, query());
    state.busy = false;
    if (!result.ok) {
      state.status = "error";
      state.errorCode = result.error.code;
      render();
    } else {
      state.status = "ready";
      state.result = result.data;
      // A reload that no longer contains the selected row must not leave the buttons pointing at a
      // row the user cannot see, so the selection is dropped rather than kept silently.
      if (state.selectedKey && !result.data.rows.some((row) =>
        navigatorRowKey(row.project_id, row.issue.issueId) === state.selectedKey)) {
        state.selectedKey = null;
      }
      render();
    }
    if (state.pendingReload) void reload();
  }

  /**
   * Help's sixth entry on the Issue Navigator dialog box (printed Page 92 of 187): "Notify: Sends
   * email about the selected issue." The route records the request and answers `delivered: false`,
   * because this product has no mail transport, and the window repeats that answer rather than
   * softening it into "notified".
   */
  async function askNotify(): Promise<void> {
    const row = selectedRow();
    if (!row || state.notifying) return;
    state.notifying = true;
    state.notice = null;
    render();
    // The row belongs to its own project, so the write is addressed there; this window's context only
    // authenticates the aggregated read.
    const result = await notifyIssue(transport, {
      ...context,
      project_id: row.project_id,
      revision: row.project_revision,
    }, row.issue.issueId);
    state.notifying = false;
    if (!result.ok) {
      state.notice = {
        kind: "error",
        message: say(
          `Notify refused for ${row.issue.issueId} (${result.error.code}).`,
          `اطلاع‌رسانی برای ${row.issue.issueId} رد شد (${result.error.code}).`,
        ),
      };
      render();
      return;
    }
    const derived = result.data.audienceSource === "issue-owner-and-responsible-manager"
      ? say(" to the issue's owner and responsible manager", " به مسئول مسئله و مدیر مسئول")
      : "";
    // Help's dialog shows one row per recipient under "Name" and "Responsibility" (printed Page 106 of
    // 187), so the receipt names the people rather than a count, and says which of them this product
    // could not put an address on instead of quietly leaving them out.
    const audience = result.data.recipients.map((row) =>
      row.responsibility ? `${row.name} (${row.responsibility})` : row.name).join(say(", ", "، "));
    const missing = result.data.unresolved.length
      ? say(
        ` No email address for ${result.data.unresolved.join(", ")} in the Users window.`,
        ` برای ${result.data.unresolved.join("، ")} در پنجرهٔ کاربران نشانی رایانامه‌ای نیست.`,
      )
      : "";
    state.notice = {
      kind: "ok",
      message: say(
        `Recorded a notification request for ${result.data.issueId}${derived}: ${
          audience || say("no recipients", "بدون گیرنده")}.${missing} No mail was sent (${
          result.data.reason ?? "NO_MAIL_TRANSPORT"}).`,
        `درخواست اطلاع‌رسانی برای ${result.data.issueId}${derived} ثبت شد: ${
          audience || "بدون گیرنده"}.${missing} نامه‌ای ارسال نشد (${
          result.data.reason ?? "NO_MAIL_TRANSPORT"}).`,
      ),
    };
    render();
  }

  host.addEventListener("change", (event) => {
    const target = event.target as HTMLElement;
    // The Display Options checkbox is Help's override, so it is read from the element that fired
    // the event rather than from a re-queried node: render() below replaces the host's children.
    if (target.getAttribute("data-nav-action") === "toggle-all-state") {
      state.filters.state = (target as HTMLInputElement).checked ? "all" : "open";
      void reload();
      return;
    }
    const filter = target.getAttribute("data-nav-filter");
    if (filter) {
      const value = (target as HTMLInputElement).value ?? "";
      if (filter === "issueType") {
        state.filters.issueType = value;
      } else {
        (state.filters as unknown as Record<string, string>)[filter] = value;
      }
      void reload();
      return;
    }
    if (target.getAttribute("data-nav-action") === "change-scope") {
      state.scopeAllProjects = (target as HTMLSelectElement).value !== "current";
      void reload();
    }
  });
  host.addEventListener("click", (event) => {
    const target = event.target as HTMLElement;
    if (target.closest("[data-nav-action='reload']")) {
      void reload();
      return;
    }
    if (target.closest("[data-nav-notify]")) {
      void askNotify();
      return;
    }
    const jump = target.closest<HTMLElement>("[data-nav-jump]");
    if (jump) {
      const row = selectedRow();
      const target2 = jump.getAttribute("data-nav-jump") as NavigatorTarget | null;
      if (row && target2 && navigatorRowCommands(row)[target2]) options.onJump?.(target2, row);
      return;
    }
    const row = target.closest<HTMLElement>("[data-issue-nav-row]");
    if (row?.dataset.navKey) {
      state.selectedKey = row.dataset.navKey;
      // A receipt belongs to the row that asked for it.
      state.notice = null;
      render();
    }
  });
  host.addEventListener("dblclick", (event) => {
    const row = (event.target as HTMLElement).closest<HTMLElement>("[data-issue-nav-row]");
    const match = row?.dataset.navKey
      ? state.result?.rows.find((item) =>
        navigatorRowKey(item.project_id, item.issue.issueId) === row.dataset.navKey)
      : undefined;
    if (match) options.onJump?.("issues", match);
  });
  host.addEventListener("keydown", (event) => {
    const key = event.key;
    if (key !== "Enter" && key !== " ") return;
    const row = (event.target as HTMLElement).closest<HTMLElement>("[data-issue-nav-row]");
    if (!row?.dataset.navKey) return;
    event.preventDefault();
    state.selectedKey = row.dataset.navKey;
    state.notice = null;
    render();
  });

  render();
  void reload();
}

/**
 * What the scan covered, in the window's own words. A skipped project is named rather than
 * counted away: Help's navigator shows the issues it could reach, and the user has to be able to
 * tell "no open issues" from "that project could not be read".
 */
export function summarize(
  result: NavigatorResult | null,
  say: (en: string, fa: string) => string,
  scopeProjectId: string | null,
): string {
  if (!result) return say("Reading…", "در حال خواندن…");
  const counted = scopeProjectId
    ? result.rows.filter((row) => row.project_id === scopeProjectId).length
    : result.rows.length;
  const parts = [
    result.state === "all"
      ? say(`${counted} issues`, `${counted} مسئله`)
      : say(`${counted} open issues`, `${counted} مسئلهٔ باز`),
    scopeProjectId
      ? say("one project", "یک پروژه")
      : say(`${result.scanned_projects} projects scanned`, `${result.scanned_projects} پروژه خوانده شد`),
  ];
  if (result.skipped.length) {
    parts.push(
      say(
        `${result.skipped.length} project not readable (${result.skipped.map((item) => item.error).join(", ")})`,
        `${result.skipped.length} پروژه خوانده نشد (${result.skipped.map((item) => item.error).join("، ")})`,
      ),
    );
  }
  if (result.truncated) {
    parts.push(say("list truncated by the read limit", "فهرست به‌سبب سقف خواندن بریده شده"));
  }
  return parts.join(" · ");
}

/**
 * Open the navigator as a modal, following the same frame rules as the other v26 windows: the
 * shared `.cp-modal-register` scope keeps a `<dialog>` appended to `document.body` inside the
 * register's style cascade.
 */
export function mountWorkspaceIssueNavigatorDialog(
  options: NavigatorPageOptions & { onClosed?: () => void },
): void {
  document.querySelectorAll<HTMLElement>("[data-issue-navigator-dialog]").forEach((element) => element.remove());
  const dialog = document.createElement("dialog");
  dialog.className = "cp-desktop-dialog cp-issue-navigator-dialog cp-modal-register";
  dialog.dataset.issueNavigatorDialog = "";
  dialog.setAttribute("aria-labelledby", "cp-issue-navigator-heading");
  const body = document.createElement("div");
  body.dataset.issueNavigatorHost = "";
  dialog.append(body);
  document.body.append(dialog);
  const close = (): void => {
    if (typeof dialog.close === "function" && dialog.open) {
      dialog.close();
      return;
    }
    dialog.remove();
    options.onClosed?.();
  };
  dialog.addEventListener("click", (event) => {
    if ((event.target as HTMLElement).closest("[data-nav-action='close-dialog']")) close();
  });
  dialog.addEventListener("close", () => {
    dialog.remove();
    options.onClosed?.();
  });
  // Every handoff out of the window — the destination buttons and the double-click on a row —
  // dismisses the navigator first and only then asks the shell for the record. Notify is not one of
  // them: it answers inside this window, so the dialog stays open to show its receipt. The order is
  // not cosmetic: `showModal()` keeps the destination window unreadable and
  // unclickable while it is open, so the clause the window exists for ("display the selected
  // issue's details") cannot be satisfied from underneath it, and closing restores focus to the
  // control that opened the dialog — which would snatch it back from the row the jump just selected
  // if the close ran last. The register's own close path runs, so `onClosed` still fires.
  const jumpTo = options.onJump;
  mountWorkspaceIssueNavigatorPage(body, {
    ...options,
    onJump: jumpTo
      ? (target, row) => {
        close();
        jumpTo(target, row);
      }
      : undefined,
  });
  if (typeof dialog.showModal === "function") dialog.showModal();
}
