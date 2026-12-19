/**
 * The Status Updates window (Help v26 Ch.11 procedure, Ch.14 dialog boxes).
 *
 * This module is a reader and a messenger. Every number it paints - the Pending/Held/Rejected
 * counts beside each project, the group counts, the Old and New columns, the drifted fields, the
 * reviewers who have already acted - arrives from `p6-status-update.v1` (`status-update-api.ts`) and
 * is copied through untouched. Nothing here decides whether a card may be approved, rewrites a state,
 * or recomputes a count: Ch.11's workflow belongs to the engine behind
 * `src/construction_pm/status_update.py`, and a second opinion in the browser would be a second
 * answer to give.
 *
 * Help basis (Oracle Primavera P6 Professional Help v26, G57535-02):
 *   - Ch.11 "Approvals (P6 EPPM Only)", printed "Page 6 of 31" to "Page 8 of 31": "Choose Tools,
 *     Approvals, Status Updates." as step 1 of approving or rejecting, Group By (Project, Resource,
 *     Review), selecting projects, "select whether to view Pending, Held, or Rejected status
 *     updates", "click View More to see all the changes", then "Select one or more status update
 *     cards, then click Approve to approve the updates or click Reject to reject the updates."
 *   - Ch.11 overriding: "In the New column, modify the values for the fields you need to change for
 *     each card you are overriding", optionally "mark the Notify Team Member by Email checkbox",
 *     "Click Override", and "After you have changed the data entered for the update, you can later
 *     approve the update." The Override panel therefore keeps the card where it is and re-reads it.
 *   - Ch.11 holding: "Select to view Pending status updates. Select the updates you want to place on
 *     hold, then click Hold." and "You can remove a hold from status updates in the Held view by
 *     selecting them, then clicking Remove Hold."
 *   - Ch.11 discussions: the thread offers "all discussion entries, only those you sent, or only
 *     those received", sorts "newest entries or oldest entries at the top", and posts with "Click
 *     Post".
 *   - Ch.11's three refusals, printed before any action: "You cannot review status updates for
 *     projects that are checked out, projects that are opened exclusively by another user, or if you
 *     are working in offline mode." The window read states them in `review_possible`, so the dialog
 *     can say so before a click instead of after one.
 *   - Ch.14 "Status Updates dialog box (P6 EPPM only)", printed "Page 169 of 187": Search, Group By
 *     (Projects, Resources, Review type), the Project List which "shows the number of pending, held,
 *     and rejected updates for each project", the Pending/Held/Rejected filters, Refresh, Approve
 *     ("Applies the data from the selected status updates to the associated activities"), Reject,
 *     Hold ("only available in Pending view"), Remove Hold ("only available in Held view"), Override,
 *     Select All, Clear All, and a second Search over the card list. The cards carry Activity ID and
 *     Name, Send Email, Discussions, Reviewers, More…, Project, WBS, Submitted User, Changed Field
 *     Name, Old and New.
 *   - Ch.14 "Override Status Updates dialog box" (printed "Page 110 of 187") and "Reject Status
 *     Updates dialog box" (printed "Page 123 of 187"), which are this window's two panels with their
 *     own notify checkbox and, for Reject, "Reason for Rejection: Enter the reason you are rejecting
 *     the update against the relevant fields" plus Comments.
 *
 * What CUBI states rather than hides:
 *   - The submission half of Ch.11 belongs to P6 Team Member Web, which this preview does not have.
 *     `POST /submit` is the surface the window offers for it ([data-su-action="submit"]), and the
 *     panel says plainly that it is CUBI's stand-in for that module rather than a claim about P6.
 *   - Send Email is printed as a card button with no described transport behind it. The receipt says
 *     `delivered: false`, and the panel prints that: the request is recorded against the card, and no
 *     mail is claimed to have gone anywhere.
 *   - There is no Applied view. Ch.14 prints three filters, and an approved card leaves all three, so
 *     Approve's effect is shown in the receipt panel and a Refresh legitimately shows fewer cards.
 */
import type { ApiResult, ApiTransport, ClientError, ProjectContext } from "./client.js";
import { translateWorkspaceUiText } from "./workspace-localization.js";
import {
  approveStatusUpdates,
  holdStatusUpdates,
  listStatusUpdateCards,
  listStatusUpdateProjects,
  overrideStatusUpdates,
  overrideValuesBody,
  postStatusUpdateDiscussion,
  readStatusUpdateCatalogue,
  readStatusUpdateDetails,
  readStatusUpdateDiscussion,
  readStatusUpdateReviewers,
  readStatusUpdateWindow,
  removeStatusUpdateHold,
  rejectStatusUpdates,
  sendStatusUpdateEmail,
  statusUpdateActionIsAvailable,
  statusUpdateAllCardIds,
  statusUpdateBatchOutcome,
  statusUpdateButtonViewRule,
  statusUpdateChangeFields,
  statusUpdateProposedValue,
  submitStatusUpdate,
} from "./status-update-api.js";
import type {
  StatusUpdateAction,
  StatusUpdateBatch,
  StatusUpdateCard,
  StatusUpdateCardList,
  StatusUpdateCatalogue,
  StatusUpdateChange,
  StatusUpdateDetails,
  StatusUpdateDiscussion,
  StatusUpdateDiscussionFilter,
  StatusUpdateDiscussionSort,
  StatusUpdateFilter,
  StatusUpdateGroup,
  StatusUpdateProjectRow,
  StatusUpdateReceipt,
  StatusUpdateReviewers,
  StatusUpdateRow,
  StatusUpdateWindow,
} from "./status-update-api.js";

export { STATUS_UPDATE_API_VERSION, statusUpdatePath } from "./status-update-api.js";

export type StatusUpdateDialogOptions = {
  transport: ApiTransport;
  /** Ch.11 reviews the updates of the projects the session can reach; the read is project-scoped. */
  context: ProjectContext;
  locale: string;
  /** The shell's own project title, which the wire deliberately does not carry. */
  projectName?: string;
  /** Approve writes activity progress, so the workspace is re-read when a batch is applied. */
  onApplied?: () => void;
  onClosed?: () => void;
};

type Notice = { kind: "ok" | "warn" | "error"; message: string };

/** The envelope the router answers with; `details` is the code's own structured payload. */
const errorDetails = (error: ClientError): Record<string, unknown> =>
  typeof error.details === "object" && error.details !== null
    ? (error.details as Record<string, unknown>)
    : {};

type Panel =
  | { kind: "none" }
  | { kind: "more"; updateId: string }
  | { kind: "reviewers"; updateId: string }
  | { kind: "discussion"; updateId: string }
  | { kind: "reject"; updateIds: readonly string[] }
  | { kind: "override"; updateIds: readonly string[] }
  | { kind: "email"; updateId: string }
  | { kind: "submit" };

type State = {
  status: "loading" | "ready" | "error";
  errorCode: string | null;
  window: StatusUpdateWindow | null;
  catalogue: StatusUpdateCatalogue | null;
  projects: readonly StatusUpdateProjectRow[];
  projectSearch: string;
  view: StatusUpdateFilter;
  groupBy: StatusUpdateGroup;
  cardSearch: string;
  newestFirst: boolean;
  list: StatusUpdateCardList | null;
  selected: string[];
  panel: Panel;
  details: StatusUpdateDetails | null;
  reviewers: StatusUpdateReviewers | null;
  discussion: StatusUpdateDiscussion | null;
  discussionDraft: string;
  discussionShow: StatusUpdateDiscussionFilter;
  discussionOrder: StatusUpdateDiscussionSort;
  emailNote: string;
  emailRecipients: string;
  rejectComments: string;
  rejectReasons: Record<string, string>;
  overrideDraft: Record<string, Record<string, string>>;
  notify: boolean;
  submitDraft: { activityId: string; revision: string; percent: string; note: string };
  batch: StatusUpdateBatch | null;
  busy: boolean;
  notice: Notice | null;
};

// ------------------------------------------------------------------ pure, testable pieces

/** Every card in the list, flattened in the groups' own order: what Select All selects. */
export function statusUpdateVisibleCards(list: StatusUpdateCardList | null): readonly StatusUpdateCard[] {
  if (list === null) return [];
  const cards: StatusUpdateCard[] = [];
  for (const group of list.groups) cards.push(...group.cards);
  return cards;
}

/** The change rows a card prints, with the label the engine chose for the field. */
export function statusUpdateChangeRows(
  changes: readonly StatusUpdateChange[],
): ReadonlyArray<{ field: string; label: string; old: string; proposed: string; reason: string }> {
  return changes.map((change) => ({
    field: change.field,
    label: change.label.length > 0 ? change.label : change.field,
    old: change.old ?? "",
    proposed: statusUpdateProposedValue(change) ?? "",
    reason: change.rejection_reason,
  }));
}

/**
 * Toggle one card out of the selection.
 *
 * Help's procedure selects "one or more status update cards", so a click adds or removes rather than
 * replacing, and the order the user clicked in is kept: the receipts come back in the order the
 * selection was sent, and a panel that prints them side by side has to line up with it.
 */
export function statusUpdateToggleSelection(
  selected: readonly string[],
  updateId: string,
): readonly string[] {
  const id = updateId.trim();
  if (id.length === 0) return selected;
  return selected.includes(id)
    ? Object.freeze(selected.filter((entry) => entry !== id))
    : Object.freeze([...selected, id]);
}

/** The cards a panel acts on: the marked ones, or the card the button belonged to. */
export function statusUpdatePanelTargets(
  panel: Panel,
  selected: readonly string[],
  fallbackId = "",
): readonly string[] {
  if (panel.kind === "reject" || panel.kind === "override") return panel.updateIds;
  if ("updateId" in panel && panel.updateId.length > 0) return Object.freeze([panel.updateId]);
  if (selected.length > 0) return Object.freeze([...selected]);
  return fallbackId.trim().length > 0 ? Object.freeze([fallbackId.trim()]) : Object.freeze([]);
}

/**
 * The Override body for the cards a batch will act on.
 *
 * A field left exactly as the card states it is not sent: an engine that stamps `overridden_at` for a
 * value the reviewer never touched would report a change that did not happen. A box emptied against a
 * card that did state a value is sent as `null`, which is the one case where typing nothing means
 * something; a box emptied against a card that stated nothing is the same value, so it is not a change.
 */
export function statusUpdateOverrideBody(
  cards: ReadonlyArray<StatusUpdateRow>,
  draft: Record<string, Record<string, string>>,
): Readonly<Record<string, unknown>> {
  const body: Record<string, Record<string, string | null>> = {};
  for (const card of cards) {
    const typed = draft[card.update_id] ?? {};
    const perCard: Record<string, string | null> = {};
    for (const change of card.changes) {
      const value = typed[change.field];
      if (value === undefined) continue;
      const trimmed = value.trim();
      const stated = statusUpdateProposedValue(change);
      if (trimmed === (stated ?? "")) continue;
      perCard[change.field] = trimmed.length === 0 ? null : trimmed;
    }
    if (Object.keys(perCard).length > 0) body[card.update_id] = perCard;
  }
  return overrideValuesBody(body);
}

/** The Reject reasons body, keyed by field as Ch.14's "against the relevant fields" asks. */
export function statusUpdateRejectReasons(
  cards: ReadonlyArray<StatusUpdateRow>,
  draft: Record<string, string>,
): Readonly<Record<string, string>> {
  const out: Record<string, string> = {};
  const fields = new Set<string>();
  for (const card of cards) for (const field of statusUpdateChangeFields(card)) fields.add(field);
  for (const field of fields) {
    const value = draft[field];
    if (value !== undefined && value.trim().length > 0) out[field] = value.trim();
  }
  return Object.freeze(out);
}

/** One receipt's sentence, in the window's language. */
export function statusUpdateReceiptLine(
  receipt: StatusUpdateReceipt,
  say: (english: string, persian: string) => string,
): string {
  if (receipt.kind === "refused") {
    const detail = Object.entries(receipt.detail)
      .map(([key, value]) => `${key}=${Array.isArray(value) ? value.join("|") : String(value ?? "")}`)
      .join(" ");
    return `${receipt.update_id}: ${receipt.error}${detail.length > 0 ? ` (${detail})` : ""}`;
  }
  const state = receipt.row.state;
  if (receipt.applied) {
    const revision = receipt.write?.record_revision;
    const awaiting = receipt.awaiting_reviewer_ids.length > 0
      ? ` · ${say("awaiting", "در انتظار")}: ${receipt.awaiting_reviewer_ids.join(", ")}`
      : "";
    return `${receipt.update_id}: ${say("applied", "اعمال شد")}`
      + `${typeof revision === "number" ? ` · rev ${revision}` : ""}${awaiting}`;
  }
  return `${receipt.update_id}: ${state}`;
}

/** Why a button is not offered, in the words Ch.14 prints beside it. */
export function statusUpdateDisabledReason(
  action: StatusUpdateAction,
  view: StatusUpdateFilter,
  selectedCount: number,
  say: (english: string, persian: string) => string,
): string {
  if (selectedCount <= 0) return say("Select one or more status update cards.", "یک یا چند کارت انتخاب کنید.");
  if (statusUpdateActionIsAvailable(action, view, selectedCount)) return "";
  const rule = statusUpdateButtonViewRule(action);
  const wanted = rule.view === "pending"
    ? say("Pending", "در انتظار")
    : rule.view === "held"
      ? say("Held", "در نگه‌داشت")
      : "";
  return say(
    `This button is only available in ${wanted} view.`,
    `این دکمه فقط در نمای ${wanted} در دسترس است.`,
  );
}

function esc(value: unknown): string {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function show(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  return String(value);
}

// ------------------------------------------------------------------ the window

export function mountWorkspaceStatusUpdatePage(host: HTMLElement, options: StatusUpdateDialogOptions): void {
  const locale = options.locale;
  const say = (english: string, persian: string): string =>
    translateWorkspaceUiText(locale as never, english, persian);
  /**
   * Ch.14's card prints the changed field's own name, and the route answers that name from the shared
   * field dictionary, which is English for every locale. The window's other captions come from `say`, so
   * in Persian these names are translated from the same ten fields the router tracks (the table at
   * src/construction_pm/status_update.py:_PROGRESS_FIELD_ROWS) and anything it does not know keeps the
   * router's spelling rather than a guess.
   */
  const PERSIAN_FIELD_NAMES: Readonly<Record<string, string>> = {
    actual_start: "شروع واقعی",
    actual_finish: "پایان واقعی",
    percent_complete: "درصد تکمیل",
    remaining_duration: "مدت باقی‌مانده",
    remaining_start: "شروع باقی‌مانده",
    expected_finish: "پایان مورد انتظار",
    suspend_date: "تاریخ تعلیق",
    resume_date: "تاریخ ازسرگیری",
    status: "وضعیت",
    status_code: "رمز وضعیت",
  };
  const fieldName = (field: string, label: string): string => {
    const english = label.length > 0 ? label : field;
    if (!locale.startsWith("fa")) return english;
    const persian = PERSIAN_FIELD_NAMES[field];
    return persian === undefined ? english : persian;
  };
  const hostRoot = host;
  // The window paints into its own layer so a panel opening beside it cannot erase the card list.
  const surface = document.createElement("div");
  surface.dataset.statusUpdateSurface = "";
  hostRoot.append(surface);

  const state: State = {
    status: "loading",
    errorCode: null,
    window: null,
    catalogue: null,
    projects: [],
    projectSearch: "",
    view: "pending",
    groupBy: "project",
    cardSearch: "",
    newestFirst: true,
    list: null,
    selected: [],
    panel: { kind: "none" },
    details: null,
    reviewers: null,
    discussion: null,
    discussionDraft: "",
    discussionShow: "all",
    discussionOrder: "newest",
    emailNote: "",
    emailRecipients: "",
    rejectComments: "",
    rejectReasons: {},
    overrideDraft: {},
    notify: false,
    submitDraft: { activityId: "", revision: "", percent: "", note: "" },
    batch: null,
    busy: false,
    notice: null,
  };

  // The pane the first read is waiting behind. It carries its own marker because the window has no
  // head to paint yet, so the spinner inside the header cannot be what a caller waits for: a witness
  // (or a user) that looks for the finished window has to be able to tell "still reading" from
  // "read and empty", and this node is the only one that says the former.
  surface.innerHTML = `<div class="cp-calendar-empty" role="status" data-su-loading="">${esc(
    say("Reading the status updates awaiting review…", "در حال خواندن بروزرسانی‌های در انتظار بررسی…"),
  )}</div>`;

  const projectLabel = (): string =>
    (options.projectName ?? "").trim().length > 0 ? String(options.projectName) : options.context.project_id;

  const cards = (): readonly StatusUpdateCard[] => statusUpdateVisibleCards(state.list);

  const cardById = (updateId: string): StatusUpdateCard | null =>
    cards().find((card) => card.update_id === updateId) ?? null;

  const setNotice = (kind: Notice["kind"], message: string): void => {
    state.notice = { kind, message };
  };

  /**
   * The refusal, with its named details.
   *
   * Ch.11's refusals are specific ("projects that are checked out", a reviewer who is not assigned,
   * a card in a state the action cannot take), and the details are what make the answer actionable:
   * STATE_NOT_ALLOWED names the state, ACTIVITY_WRITE_REFUSED names the card whose row the store
   * rejected, and an update nobody can find names the id. A code alone would leave the reviewer
   * guessing which of the selected cards to look at.
   */
  const describeError = (error: ClientError): string => {
    const detail = errorDetails(error);
    const parts = [error.code];
    for (const key of ["update_id", "activity_id", "state", "action", "field", "reviewer_id", "cause", "reason"]) {
      if (typeof detail[key] === "string" || typeof detail[key] === "number") {
        parts.push(`${key}=${String(detail[key])}`);
      }
    }
    if (Array.isArray(detail.update_ids)) parts.push(`update_ids=${detail.update_ids.join(",")}`);
    if (Array.isArray(detail.fields)) parts.push(`fields=${detail.fields.join(",")}`);
    if (error.retryable) parts.push(say("retry", "تلاش دوباره"));
    return parts.join(" · ");
  };

  // ------------------------------------------------------------------ reads

  async function loadWindow(): Promise<void> {
    const [windowRead, catalogueRead] = await Promise.all([
      readStatusUpdateWindow(options.transport, options.context),
      readStatusUpdateCatalogue(options.transport, options.context, locale),
    ]);
    if (!windowRead.ok) {
      state.status = "error";
      state.errorCode = windowRead.error.code;
      setNotice("error", describeError(windowRead.error));
      return;
    }
    if (!catalogueRead.ok) {
      state.status = "error";
      state.errorCode = catalogueRead.error.code;
      setNotice("error", describeError(catalogueRead.error));
      return;
    }
    state.window = windowRead.data;
    state.catalogue = catalogueRead.data;
    // A read that comes back lifts the failure pane. Ch.14 prints Refresh as the window's own button,
    // and a dialog that stayed on its error page after a successful re-read would leave the reviewer
    // with no way back into the queue, so the error and its notice clear with the refusal.
    if (state.status === "error") {
      state.status = "loading";
      state.errorCode = null;
      state.notice = null;
    }
    if (!windowRead.data.groups.includes(state.groupBy)) state.groupBy = "project";
    if (!windowRead.data.filters.includes(state.view)) state.view = "pending";
  }

  async function loadList(): Promise<void> {
    const [cardsRead, projectsRead] = await Promise.all([
      listStatusUpdateCards(options.transport, options.context, {
        state: state.view,
        groupBy: state.groupBy,
        search: state.cardSearch,
        newestFirst: state.newestFirst,
      }),
      listStatusUpdateProjects(options.transport, options.context, state.projectSearch),
    ]);
    if (!cardsRead.ok) {
      state.status = "error";
      state.errorCode = cardsRead.error.code;
      setNotice("error", describeError(cardsRead.error));
      return;
    }
    state.list = cardsRead.data;
    if (projectsRead.ok) state.projects = projectsRead.data.projects;
    // A card that left the view while the user sat on it cannot still be marked, so the selection is
    // trimmed to what the read still shows rather than sending a stale id to a button.
    const visible = new Set(cards().map((card) => card.update_id));
    state.selected = state.selected.filter((id) => visible.has(id));
    state.status = "ready";
  }

  async function refresh(): Promise<void> {
    state.busy = true;
    render();
    await loadWindow();
    if (state.status !== "error") await loadList();
    state.busy = false;
    render();
  }

  async function openPanel(panel: Panel): Promise<void> {
    state.panel = panel;
    state.details = null;
    state.reviewers = null;
    state.discussion = null;
    state.busy = true;
    render();
    if (panel.kind === "more") {
      const read = await readStatusUpdateDetails(options.transport, options.context, panel.updateId);
      if (read.ok) state.details = read.data;
      else setNotice("error", describeError(read.error));
    } else if (panel.kind === "reviewers") {
      const read = await readStatusUpdateReviewers(options.transport, options.context, panel.updateId);
      if (read.ok) state.reviewers = read.data;
      else setNotice("error", describeError(read.error));
    } else if (panel.kind === "discussion") {
      await loadDiscussion();
    } else if (panel.kind === "override") {
      state.overrideDraft = {};
      for (const id of panel.updateIds) {
        const card = cardById(id);
        if (card === null) continue;
        const draft: Record<string, string> = {};
        for (const change of card.changes) draft[change.field] = statusUpdateProposedValue(change) ?? "";
        state.overrideDraft[id] = draft;
      }
    } else if (panel.kind === "email") {
      const card = cardById(panel.updateId);
      state.emailRecipients = card === null ? "" : card.submitted_user;
    }
    state.busy = false;
    render();
  }

  async function loadDiscussion(): Promise<void> {
    const panel = state.panel;
    if (panel.kind !== "discussion") return;
    const read = await readStatusUpdateDiscussion(options.transport, options.context, panel.updateId, {
      show: state.discussionShow,
      order: state.discussionOrder,
    });
    if (read.ok) state.discussion = read.data;
    else setNotice("error", describeError(read.error));
  }

  // ------------------------------------------------------------------ writes

  /**
   * One batch action, and the receipts it produced.
   *
   * A card's own refusal is not a failed request: the batch answer counts applied and refused, and the
   * panel prints both. Afterwards the list is re-read, because Approve moves the activity and the
   * card's Out-of-Date mark is a live read.
   */
  async function runBatch(
    action: StatusUpdateAction,
    call: () => Promise<ApiResult<StatusUpdateBatch>>,
  ): Promise<void> {
    if (state.selected.length === 0) {
      setNotice("warn", say("Select one or more status update cards.", "یک یا چند کارت انتخاب کنید."));
      render();
      return;
    }
    state.busy = true;
    state.notice = null;
    render();
    const result = await call();
    state.busy = false;
    if (!result.ok) {
      setNotice("error", describeError(result.error));
      await loadList();
      render();
      return;
    }
    state.batch = result.data;
    const outcome = statusUpdateBatchOutcome(result.data);
    setNotice(
      outcome.kind === "applied" ? "ok" : outcome.kind === "partial" ? "warn" : "error",
      outcome.message,
    );
    if (result.data.applied > 0) options.onApplied?.();
    await loadList();
    render();
  }

  // ------------------------------------------------------------------ rendering

  /**
   * The panels that call one route of their own (Submit, Post, Send Email) still need the window's
   * single-write guard: every one of those buttons renders `disabled` under state.busy, so without it
   * the affordance exists but is unreachable and a second click submits, posts or mails twice.
   */
  async function whileBusy<T>(call: () => Promise<T>): Promise<T> {
    state.busy = true;
    render();
    try {
      return await call();
    } finally {
      state.busy = false;
    }
  }

  /**
   * A re-read is a round trip as well. The panels paint their placeholder under state.busy and the
   * controls hold, so a reviewer who changes the filter twice in a row sees one answer rather than
   * the earlier read arriving last, and the window's own "working…" is true while it is waiting.
   */
  async function reloadBusy(reload: () => Promise<unknown>): Promise<void> {
    state.busy = true;
    render();
    try {
      await reload();
    } finally {
      state.busy = false;
      render();
    }
  }

  const viewLabel = (view: StatusUpdateFilter): string => {
    const entry = state.catalogue?.filters.find((filter) => filter.id === view);
    if (entry !== undefined) return entry.label;
    return view.charAt(0).toUpperCase() + view.slice(1);
  };

  const groupLabel = (group: StatusUpdateGroup): string => {
    const entry = state.catalogue?.groups.find((item) => item.id === group);
    if (entry !== undefined) return entry.label;
    return group;
  };

  const actionLabel = (action: StatusUpdateAction): string => {
    const entry = state.catalogue?.actions.find((item) => item.id === action);
    return entry?.label ?? action.replace("_", " ");
  };

  const stateLabel = (card: StatusUpdateRow): string => {
    const entry = state.catalogue?.states.find((item) => item.id === card.state);
    if (entry !== undefined) return entry.label;
    return card.state.charAt(0).toUpperCase() + card.state.slice(1);
  };

  function renderToolbar(): string {
    const counts = state.list?.counts ?? { pending: 0, held: 0, rejected: 0 };
    const filters = state.window?.filters ?? (["pending", "held", "rejected"] as const);
    const views = filters.length > 0 ? filters : (["pending", "held", "rejected"] as const);
    return `
      <div class="cp-register-toolbar cp-su-toolbar" data-su-region="toolbar">
        <label class="cp-su-search">
          <span>${esc(say("Search", "جستجو"))}</span>
          <input type="search" data-su-field="project-search" value="${esc(state.projectSearch)}"
            placeholder="${esc(say("project name or ID", "نام یا شناسهٔ پروژه"))}" />
        </label>
        <fieldset class="cp-su-views">
          <legend>${esc(say("View", "نمایش"))}</legend>
          ${views.map((view) => `
            <label>
              <input type="radio" name="cp-su-view" data-su-view="${esc(view)}"${view === state.view ? " checked" : ""} />
              <span>${esc(viewLabel(view))}</span>
              <b data-su-view-count="${esc(view)}">${counts[view]}</b>
            </label>`).join("")}
        </fieldset>
        <label class="cp-su-group">
          <span>${esc(say("Group By", "گروه‌بندی"))}</span>
          <select data-su-field="group-by">
            ${(state.window?.groups ?? (["project", "resource", "review"] as const)).map((group) => `
              <option value="${esc(group)}"${group === state.groupBy ? " selected" : ""}>${esc(groupLabel(group))}</option>`).join("")}
          </select>
        </label>
        <label class="cp-su-search">
          <span>${esc(say("Search cards", "جستجوی کارت‌ها"))}</span>
          <input type="search" data-su-field="card-search" value="${esc(state.cardSearch)}" />
        </label>
        <label class="cp-su-newest">
          <input type="checkbox" data-su-field="newest-first"${state.newestFirst ? " checked" : ""} />
          <span>${esc(say("Newest first", "جدیدترین اول"))}</span>
        </label>
        <button type="button" data-su-action="refresh">${esc(say("Refresh", "به‌روزرسانی"))}</button>
      </div>`;
  }

  function renderProjectList(): string {
    const rows = state.projects.length > 0
      ? state.projects
      : [{
          project_id: options.context.project_id,
          project_name: projectLabel(),
          searchable: projectLabel().toLowerCase(),
          pending: state.list?.counts.pending ?? 0,
          held: state.list?.counts.held ?? 0,
          rejected: state.list?.counts.rejected ?? 0,
          total: (state.list?.counts.pending ?? 0) + (state.list?.counts.held ?? 0) + (state.list?.counts.rejected ?? 0),
        } satisfies StatusUpdateProjectRow];
    return `
      <div class="cp-admin-body cp-su-projects" data-su-region="projects">
        <h3>${esc(say("Project List", "فهرست پروژه‌ها"))}</h3>
        <table class="cp-admin-table">
          <thead><tr>
            <th>${esc(say("Project", "پروژه"))}</th>
            <th>${esc(say("Pending", "در انتظار"))}</th>
            <th>${esc(say("Held", "در نگه‌داشت"))}</th>
            <th>${esc(say("Rejected", "رد شده"))}</th>
          </tr></thead>
          <tbody>
            ${rows.map((row) => `
              <tr data-su-project="${esc(row.project_id)}">
                <th scope="row"><span>${esc(row.project_name || row.project_id)}</span><small>${esc(row.project_id)}</small></th>
                <td>${row.pending}</td>
                <td>${row.held}</td>
                <td>${row.rejected}</td>
              </tr>`).join("")}
          </tbody>
        </table>
      </div>`;
  }

  function renderCard(card: StatusUpdateCard): string {
    const marked = state.selected.includes(card.update_id);
    const rows = statusUpdateChangeRows(card.changes);
    const reviewers = card.approved_by.length > 0
      ? `${say("approved", "تأیید کرده")}: ${card.approved_by.join(", ")}`
      : "";
    const awaiting = card.pending_reviewers.length > 0
      ? ` · ${say("awaiting", "در انتظار")}: ${card.pending_reviewers.join(", ")}`
      : "";
    return `
      <article class="cp-su-card${card.outdated ? " is-outdated" : ""}" data-su-card="${esc(card.update_id)}"
        data-su-card-state="${esc(card.state)}" data-su-activity="${esc(card.activity_id)}">
        <header>
          <label class="cp-su-mark">
            <input type="checkbox" data-su-select="${esc(card.update_id)}"${marked ? " checked" : ""} />
            <span class="cp-su-visually-hidden">${esc(say("Select card", "انتخاب کارت"))}</span>
          </label>
          <h4>${esc(card.activity_id)} · ${esc(card.activity_name || card.activity_id)}</h4>
          <span class="cp-su-state" data-su-state-chip="${esc(card.state)}">${esc(stateLabel(card))}</span>
          <span class="cp-su-wbs">${esc(say("WBS", "WBS"))}: ${esc(show(card.wbs_id))}</span>
          <span class="cp-su-user">${esc(say("Submitted User", "کاربر ثبت‌کننده"))}: ${esc(show(card.submitted_user))}`
      + ` · ${esc(show(card.submitted_at))}</span>
          ${card.outdated ? `<span class="cp-su-outdated" data-su-outdated="">${esc(
            `${say("Out of date", "به‌روز نیست")}: ${card.drifted_fields.join(", ")}`,
          )}</span>` : ""}
        </header>
        <table class="cp-admin-table cp-su-changes">
          <thead><tr>
            <th>${esc(say("Changed Field Name", "نام فیلد تغییریافته"))}</th>
            <th>${esc(say("Old", "قدیم"))}</th>
            <th>${esc(say("New", "جدید"))}</th>
          </tr></thead>
          <tbody>
            ${rows.map((row) => `<tr data-su-change="${esc(row.field)}">
              <th scope="row">${esc(fieldName(row.field, row.label))}</th>
              <td>${esc(show(row.old))}</td>
              <td>${esc(show(row.proposed))}${row.reason.length > 0
                ? `<small>${esc(say("reason", "دلیل"))}: ${esc(row.reason)}</small>` : ""}</td>
            </tr>`).join("")}
          </tbody>
        </table>
        <p class="cp-su-reviewers" data-su-reviewers-line="">${esc(card.approval_rule === "all"
          ? say("All assigned reviewers must approve before it is accepted", "همهٔ بازبینان باید تأیید کنند")
          : say("Any one assigned reviewer can approve", "هر یک از بازبینان می‌تواند تأیید کند"))}`
      + `${reviewers.length > 0 ? ` · ${esc(reviewers)}` : ""}${awaiting.length > 0 ? ` · ${esc(awaiting)}` : ""}</p>
        <footer class="cp-su-card-actions">
          <button type="button" data-su-action="more" data-su-update="${esc(card.update_id)}">${esc(say("More…", "بیشتر…"))}</button>
          <button type="button" data-su-action="discussion" data-su-update="${esc(card.update_id)}">${esc(say("Discussions", "گفت‌وگوها"))}</button>
          <button type="button" data-su-action="email" data-su-update="${esc(card.update_id)}">${esc(say("Send Email", "ارسال ایمیل"))}</button>
          <button type="button" data-su-action="reviewers" data-su-update="${esc(card.update_id)}">${esc(say("Reviewers", "بازبینان"))}</button>
        </footer>
      </article>`;
  }

  function renderCards(): string {
    const list = state.list;
    if (list === null) {
      return `<div class="cp-calendar-empty" role="status">${esc(say("No status updates read yet.", "هنوز بروزرسانی‌ای خوانده نشده است."))}</div>`;
    }
    if (list.groups.length === 0) {
      return `<div class="cp-calendar-empty" role="status">${esc(
        `${say("No", "هیچ")} ${viewLabel(state.view)} ${say("status updates.", "بروزرسانی وضعیت.")}`,
      )}</div>`;
    }
    return list.groups.map((group) => `
      <section class="cp-su-group" data-su-group="${esc(group.key)}">
        <h4>${esc(group.label || group.key)} <b>${group.count}</b></h4>
        ${group.cards.map((card) => renderCard(card)).join("")}
      </section>`).join("");
  }

  function renderActions(): string {
    const reviewBlocked = state.window !== null && !state.window.review_possible;
    const buttons: StatusUpdateAction[] = ["approve", "reject", "hold", "remove_hold", "override"];
    return `
      <div class="cp-register-toolbar cp-su-actions" data-su-region="actions">
        ${buttons.map((action) => {
          const reason = reviewBlocked
            ? say("Review is not possible for this project right now.", "بررسی اکنون ممکن نیست.")
            : statusUpdateDisabledReason(action, state.view, state.selected.length, say);
          return `<button type="button" data-su-action="${esc(action)}"${reason.length > 0 ? " disabled" : ""}
            title="${esc(reason)}">${esc(actionLabel(action))}</button>`;
        }).join("")}
        <span class="cp-su-selected" data-su-selected-count="">${state.selected.length}</span>
        <button type="button" data-su-action="select-all">${esc(say("Select All", "انتخاب همه"))}</button>
        <button type="button" data-su-action="clear-all">${esc(say("Clear All", "پاک کردن انتخاب"))}</button>
        <button type="button" data-su-action="open-submit">${esc(say("Submit an update…", "ثبت بروزرسانی…"))}</button>
        <button type="button" data-su-action="close-panel">${esc(say("Close", "بستن"))}</button>
      </div>`;
  }

  function renderReadiness(): string {
    const windowRead = state.window;
    if (windowRead === null) return "";
    if (windowRead.review_possible) {
      return `<p class="cp-su-hint" data-su-region="readiness">${esc(
        `${say("Writes require the privilege", "نویس‌ها نیازمند دسترسی")}: ${windowRead.privilege}`,
      )}</p>`;
    }
    const refusal = windowRead.refusal;
    return `<p class="cp-register-notice cp-su-refusal" data-su-region="readiness" role="alert">${esc(
      `${say("Review is not possible now", "بررسی اکنون ممکن نیست")}: ${refusal === null ? "" : refusal.code}`,
    )}</p>`;
  }

  function renderPanel(): string {
    const panel = state.panel;
    if (panel.kind === "none") return "";
    const card = "updateId" in panel ? cardById(panel.updateId) : null;
    const heading = panel.kind === "more"
      ? say("More…", "بیشتر…")
      : panel.kind === "reviewers"
        ? say("Reviewers", "بازبینان")
        : panel.kind === "discussion"
          ? say("Discussion", "گفت‌وگو")
          : panel.kind === "reject"
            ? say("Reject Status Updates", "رد بروزرسانی‌های وضعیت")
            : panel.kind === "override"
              ? say("Override Status Updates", "بازنویسی بروزرسانی‌های وضعیت")
              : panel.kind === "email"
                ? say("Send Email", "ارسال ایمیل")
                : say("Submit an update", "ثبت بروزرسانی");
    return `
      <section class="cp-admin-body cp-su-panel" data-su-region="panel" data-su-panel="${esc(panel.kind)}" aria-label="${esc(heading)}">
        <header><h3>${esc(heading)}</h3>
          <button type="button" data-su-action="close-panel">${esc(say("Close", "بستن"))}</button></header>
        ${panel.kind === "more" ? renderMore(card) : ""}
        ${panel.kind === "reviewers" ? renderReviewers() : ""}
        ${panel.kind === "discussion" ? renderDiscussion() : ""}
        ${panel.kind === "reject" ? renderReject(panel.updateIds) : ""}
        ${panel.kind === "override" ? renderOverride(panel.updateIds) : ""}
        ${panel.kind === "email" ? renderEmail() : ""}
        ${panel.kind === "submit" ? renderSubmit() : ""}
      </section>`;
  }

  function renderMore(card: StatusUpdateCard | null): string {
    const details = state.details;
    if (details === null) {
      return state.busy
        ? `<p role="status">${esc(say("Reading the card…", "در حال خواندن کارت…"))}</p>`
        : `<p role="alert">${esc(say("The card could not be read.", "کارت خوانده نشد."))}</p>`;
    }
    const codes = details.activity_codes.length > 0
      ? details.activity_codes.map((row) => `<tr><th scope="row">${esc(row.code_type || row.code_id)}</th><td>${esc(row.value)}</td></tr>`).join("")
      : `<tr><td colspan="2">${esc(say("none", "هیچ"))}</td></tr>`;
    const udfs = details.udf_values.length > 0
      ? details.udf_values.map((row) => `<tr><th scope="row">${esc(row.field)}</th><td>${esc(show(row.value))}</td></tr>`).join("")
      : `<tr><td colspan="2">${esc(say("none", "هیچ"))}</td></tr>`;
    return `
      <p class="cp-su-card-id">${esc(card === null ? details.update_id : `${card.activity_id} · ${card.activity_name}`)}</p>
      <dl data-su-more-dates="">
        <div><dt>${esc(say("Submitted Date", "تاریخ ثبت"))}</dt><dd>${esc(show(details.submitted_date))}</dd></div>
        <div><dt>${esc(say("Held Date", "تاریخ نگه‌داشت"))}</dt><dd>${esc(details.held_date_available ? details.held_date : "—")}</dd></div>
        <div><dt>${esc(say("Rejected Date", "تاریخ رد"))}</dt><dd>${esc(details.rejected_date_available ? details.rejected_date : "—")}</dd></div>
        <div><dt>${esc(say("Applied Date", "تاریخ اعمال"))}</dt><dd>${esc(show(details.applied_date))}</dd></div>
        <div><dt>${esc(say("Overridden Date", "تاریخ بازنویسی"))}</dt><dd>${esc(show(details.overridden_date))}</dd></div>
        <div><dt>${esc(say("Project", "پروژه"))}</dt><dd>${esc(show(details.project || projectLabel()))}</dd></div>
        <div><dt>${esc(say("WBS", "WBS"))}</dt><dd>${esc(show(details.wbs))}</dd></div>
        <div><dt>${esc(say("Submitted User", "کاربر ثبت‌کننده"))}</dt><dd>${esc(show(details.submitted_user))}</dd></div>
      </dl>
      ${details.outdated ? `<p class="cp-su-outdated" data-su-outdated="">${esc(
        `${say("Out of date", "به‌روز نیست")}: ${details.drifted_fields.join(", ")}`,
      )}</p>` : ""}
      <h4>${esc(say("Activity Codes", "کدهای فعالیت"))} <small data-su-codes-from="">${esc(details.codes_from)}</small></h4>
      <table class="cp-admin-table" data-su-more-codes=""><tbody>${codes}</tbody></table>
      <h4>${esc(say("UDFs", "فیلدهای سفارشی"))} <small data-su-udfs-from="">${esc(details.udfs_from)}</small></h4>
      <table class="cp-admin-table" data-su-more-udfs=""><tbody>${udfs}</tbody></table>`;
  }

  function renderReviewers(): string {
    const reviewers = state.reviewers;
    if (reviewers === null) {
      return state.busy
        ? `<p role="status">${esc(say("Reading the reviewers…", "در حال خواندن بازبینان…"))}</p>`
        : `<p role="alert">${esc(say("The reviewers could not be read.", "بازبینان خوانده نشد."))}</p>`;
    }
    const rows = reviewers.reviews.length > 0
      ? reviewers.reviews.map((review) => `<tr data-su-review="${esc(review.reviewer_id)}">
          <th scope="row">${esc(review.reviewer_id)}</th><td>${esc(review.action)}</td><td>${esc(show(review.acted_at))}</td>
        </tr>`).join("")
      : `<tr><td colspan="3">${esc(say("no action recorded", "هیچ اقدامی ثبت نشده"))}</td></tr>`;
    return `
      <p data-su-rule-label="">${esc(reviewers.rule_label)}</p>
      <dl>
        <div><dt>${esc(say("Assigned", "محول‌شده"))}</dt><dd>${esc(reviewers.assigned_reviewer_ids.join(", ") || "—")}</dd></div>
        <div><dt>${esc(say("Required", "الزامی"))}</dt><dd>${esc(reviewers.required_reviewer_ids.join(", ") || "—")}</dd></div>
        <div><dt>${esc(say("Approved by", "تأیید شده توسط"))}</dt><dd>${esc(reviewers.approved_by.join(", ") || "—")}</dd></div>
        <div><dt>${esc(say("Must act", "باید اقدام کند"))}</dt><dd>${esc(reviewers.pending_reviewer_ids.join(", ") || "—")}</dd></div>
      </dl>
      <table class="cp-admin-table" data-su-review-log=""><thead><tr>
        <th>${esc(say("Reviewer", "بازبین"))}</th><th>${esc(say("Action", "اقدام"))}</th><th>${esc(say("When", "زمان"))}</th>
      </tr></thead><tbody>${rows}</tbody></table>`;
  }

  function renderDiscussion(): string {
    const thread = state.discussion;
    const entries = thread?.entries ?? [];
    // Ch.14's Post button is not gated on the draft. This window paints by replacing the surface, so a
    // keystroke cannot repaint it without throwing away the box the reviewer is typing in — a button
    // disabled on an empty draft could therefore never be enabled. The empty note is refused where it
    // belongs: postStatusUpdateDiscussion answers EMPTY_DISCUSSION_ENTRY, the router's own code, without
    // reaching the network.
    return `
      <fieldset class="cp-su-discussion-filters">
        <legend>${esc(say("Show", "نمایش"))}</legend>
        ${(["all", "sent", "received"] as const).map((option) => `
          <label><input type="radio" name="cp-su-show" data-su-discussion-show="${option}"${option === state.discussionShow ? " checked" : ""} />
          <span>${esc(option === "all"
            ? say("all discussion entries", "همهٔ گفت‌وگوها")
            : option === "sent"
              ? say("only those you sent", "فقط ارسال‌شده‌های شما")
              : say("only those received", "فقط دریافتی‌ها"))}</span></label>`).join("")}
      </fieldset>
      <label class="cp-su-discussion-order">
        <span>${esc(say("Sort", "ترتیب"))}</span>
        <select data-su-field="discussion-order">
          <option value="newest"${state.discussionOrder === "newest" ? " selected" : ""}>${esc(say("newest entries at the top", "جدیدترین در بالا"))}</option>
          <option value="oldest"${state.discussionOrder === "oldest" ? " selected" : ""}>${esc(say("oldest entries at the top", "قدیمی‌ترین در بالا"))}</option>
        </select>
      </label>
      <ol data-su-thread="">
        ${entries.length === 0
          ? `<li>${esc(say("no entries yet", "هنوز ورودی‌ای نیست"))}</li>`
          : entries.map((entry) => `<li data-su-entry="${esc(entry.entry_id)}">
              <b>${esc(entry.author)}</b><time>${esc(show(entry.posted_at))}</time><p>${esc(entry.body)}</p></li>`).join("")}
      </ol>
      <label class="cp-su-post">
        <span>${esc(say("Type your comments", "یادداشت خود را بنویسید"))}</span>
        <textarea data-su-field="discussion-draft" rows="3">${esc(state.discussionDraft)}</textarea>
      </label>
      <button type="button" data-su-action="post"${state.busy ? " disabled" : ""}>${esc(say("Post", "ثبت"))}</button>`;
  }

  function renderReject(updateIds: readonly string[]): string {
    const cards = updateIds.map((id) => cardById(id)).filter((card): card is StatusUpdateCard => card !== null);
    const fields = new Map<string, string>();
    for (const card of cards) {
      for (const change of card.changes) if (!fields.has(change.field)) fields.set(change.field, fieldName(change.field, change.label));
    }
    return `
      <p>${esc(say(
        "Enter the reason you are rejecting the update against the relevant fields, then add any comments.",
        "دلیل رد را مقابل فیلدهای مربوطه وارد کنید، سپس یادداشت اضافه کنید.",
      ))}</p>
      <table class="cp-admin-table" data-su-reject-fields=""><tbody>
        ${[...fields.entries()].map(([field, label]) => `<tr data-su-reject-reason="${esc(field)}">
          <th scope="row">${esc(label.length > 0 ? label : field)}</th>
          <td><input type="text" data-su-field="reason" data-su-reason-field="${esc(field)}"
            value="${esc(state.rejectReasons[field] ?? "")}" /></td></tr>`).join("")}
      </tbody></table>
      <label><span>${esc(say("Comments", "یادداشت‌ها"))}</span>
        <textarea data-su-field="comments" rows="3">${esc(state.rejectComments)}</textarea></label>
      <label><input type="checkbox" data-su-field="notify"${state.notify ? " checked" : ""} />
        <span>${esc(say("Notify Team Member by Email", "به‌ اطلاع‌رسانی عضو تیم با ایمیل"))}</span></label>
      <button type="button" data-su-action="confirm-reject"${cards.length === 0 || state.busy ? " disabled" : ""}>${esc(
        say("Reject", "رد"),
      )}</button>
      <ul data-su-reject-targets="">${cards.map((card) => `<li>${esc(card.update_id)}</li>`).join("")}</ul>`;
  }

  function renderOverride(updateIds: readonly string[]): string {
    const cards = updateIds.map((id) => cardById(id)).filter((card): card is StatusUpdateCard => card !== null);
    return `
      <p>${esc(say(
        "Modify the values in the New column for the fields you need to change for each card you are overriding.",
        "مقدار ستون جدید را برای فیلدهایی که باید تغییر کنند، برای هر کارت بازنویسی کنید.",
      ))}</p>
      ${cards.map((card) => `
        <section data-su-override-card="${esc(card.update_id)}">
          <h4>${esc(card.activity_id)} · ${esc(card.activity_name || card.activity_id)}</h4>
          <table class="cp-admin-table"><tbody>
            ${card.changes.map((change) => {
              const draft = state.overrideDraft[card.update_id]?.[change.field]
                ?? statusUpdateProposedValue(change) ?? "";
              return `<tr data-su-override-field="${esc(change.field)}">
                <th scope="row">${esc(fieldName(change.field, change.label))}</th>
                <td>${esc(show(change.old))}</td>
                <td><input type="text" data-su-field="override" data-su-override-update="${esc(card.update_id)}"
                  data-su-override-target="${esc(change.field)}" value="${esc(draft)}" /></td>
              </tr>`;
            }).join("")}
          </tbody></table>
        </section>`).join("")}
      <label><input type="checkbox" data-su-field="notify"${state.notify ? " checked" : ""} />
        <span>${esc(say("Notify Team Member by Email", "به‌ اطلاع‌رسانی عضو تیم با ایمیل"))}</span></label>
      <button type="button" data-su-action="confirm-override"${cards.length === 0 || state.busy ? " disabled" : ""}>${esc(
        say("Override", "بازنویسی"),
      )}</button>
      <p>${esc(say(
        "An override rewrites the New column and leaves the update awaiting approval, which is what lets you approve it later.",
        "بازنویسی، ستون جدید را عوض می‌کند و کارت را در انتظار تأیید می‌گذارد تا بعداً بتوانید تأییدش کنید.",
      ))}</p>`;
  }

  function renderEmail(): string {
    return `
      <label><span>${esc(say("Recipients", "گیرندگان"))}</span>
        <input type="text" data-su-field="recipients" value="${esc(state.emailRecipients)}" /></label>
      <label><span>${esc(say("Note", "یادداشت"))}</span>
        <textarea data-su-field="email-note" rows="3">${esc(state.emailNote)}</textarea></label>
      <button type="button" data-su-action="send-email"${state.busy ? " disabled" : ""}>${esc(say("Send Email", "ارسال ایمیل"))}</button>
      <p>${esc(say(
        "The request is recorded against the card; this preview sends no mail, and the receipt says so.",
        "درخواست روی کارت ثبت می‌شود؛ این پیش‌نمایش ایمیلی نمی‌فرستد و رسید هم همین را می‌گوید.",
      ))}</p>`;
  }

  function renderSubmit(): string {
    const fields = state.window?.fields ?? [];
    const percent = fields.find((field) => field.field === "percent_complete");
    return `
      <p>${esc(say(
        "CUBI has no P6 Team Member module, so this panel is the submission surface Ch.11 assumes: it records the update against one activity and applies nothing until a reviewer approves it.",
        "کابی پیمانهٔ Team Member را ندارد، پس این پنل همان سطح ثبت است که فصل ۱۱ فرض می‌کند: بروزرسانی روی یک فعالیت ثبت می‌شود و تا تأیید بازبین چیزی اعمال نمی‌کند.",
      ))}</p>
      <label><span>${esc(say("Activity ID", "شناسهٔ فعالیت"))}</span>
        <input type="text" data-su-field="submit-activity" value="${esc(state.submitDraft.activityId)}" /></label>
      <label><span>${esc(say("Expected revision", "ویرایش مورد انتظار"))}</span>
        <input type="number" step="1" data-su-field="submit-revision" value="${esc(state.submitDraft.revision)}" /></label>
      <label><span>${esc(percent?.label ?? "Percent Complete")}</span>
        <input type="text" data-su-field="submit-percent" value="${esc(state.submitDraft.percent)}" /></label>
      <label><span>${esc(say("Reviewer IDs", "شناسهٔ بازبینان"))}</span>
        <input type="text" data-su-field="submit-note" value="${esc(state.submitDraft.note)}"
          placeholder="${esc(say("comma separated", "با ویرگول"))}" /></label>
      <button type="button" data-su-action="confirm-submit"${state.busy ? " disabled" : ""}>${esc(
        say("Submit", "ثبت"),
      )}</button>`;
  }

  function renderBatch(): string {
    const batch = state.batch;
    if (batch === null) return "";
    return `
      <section class="cp-su-receipt" data-su-region="receipt">
        <h3>${esc(`${actionLabel(batch.action)} · ${say("receipt", "رسید")}`)}</h3>
        <p data-su-batch-counts="">${batch.selected} · ${say("applied", "اعمال")}: ${batch.applied} · ${
          say("refused", "رد")}: ${batch.refused}</p>
        <ul>${batch.receipts.map((receipt) => `<li data-su-receipt="${esc(receipt.update_id)}">${esc(
          statusUpdateReceiptLine(receipt, say),
        )}</li>`).join("")}</ul>
      </section>`;
  }

  function render(): void {
    if (state.status === "error") {
      surface.innerHTML = `
        <header class="cp-su-head"><h2 id="cp-status-update-heading">${esc(say("Status Updates", "بروزرسانی‌های وضعیت"))}</h2></header>
        <p class="cp-su-error" role="alert" data-su-region="error">${esc(state.notice?.message ?? state.errorCode ?? "")}</p>
        <button type="button" data-su-action="refresh">${esc(say("Try again", "تلاش دوباره"))}</button>
        <button type="button" data-su-action="close-dialog">${esc(say("Close", "بستن"))}</button>`;
      return;
    }
    const notice = state.notice;
    surface.innerHTML = `
      <header class="cp-su-head">
        <h2 id="cp-status-update-heading">${esc(state.catalogue?.title ?? say("Status Updates", "بروزرسانی‌های وضعیت"))}</h2>
        <span class="cp-su-project" data-su-project-label="">${esc(projectLabel())}</span>
        ${state.busy ? `<span class="cp-su-busy" role="status">${esc(say("working…", "در حال کار…"))}</span>` : ""}
      </header>
      ${renderReadiness()}
      ${notice === null ? "" : `<p class="cp-register-notice cp-su-notice is-${notice.kind}" role="status" data-su-notice="">${esc(notice.message)}</p>`}
      ${renderToolbar()}
      <div class="cp-su-columns">
        ${renderProjectList()}
        <div class="cp-su-cards" data-su-region="cards">${renderCards()}</div>
      </div>
      ${renderActions()}
      ${renderBatch()}
      ${renderPanel()}`;
  }

  // ------------------------------------------------------------------ events

  surface.addEventListener("click", (event) => {
    const target = event.target as HTMLElement;
    const trigger = target.closest<HTMLElement>("[data-su-action], [data-su-view], [data-su-select]");
    if (trigger === null) return;
    const view = trigger.dataset.suView;
    if (view !== undefined && view !== "") {
      state.view = view as StatusUpdateFilter;
      void reloadBusy(loadList);
      return;
    }
    const select = trigger.dataset.suSelect;
    if (select !== undefined && select !== "") {
      state.selected = [...statusUpdateToggleSelection(state.selected, select)];
      render();
      return;
    }
    const updateId = trigger.dataset.suUpdate ?? "";
    const action = trigger.dataset.suAction ?? "";
    void (async () => {
      if (action === "refresh") { await refresh(); return; }
      if (action === "select-all") {
        state.selected = [...statusUpdateAllCardIds(state.list ?? emptyList())];
        render();
        return;
      }
      if (action === "clear-all") { state.selected = []; render(); return; }
      if (action === "close-panel") { state.panel = { kind: "none" }; render(); return; }
      if (action === "more" || action === "reviewers" || action === "discussion" || action === "email") {
        if (updateId.length === 0) return;
        // The four card buttons differ only in which panel they open, and each names its own card.
        await openPanel(
          action === "more"
            ? { kind: "more", updateId }
            : action === "reviewers"
              ? { kind: "reviewers", updateId }
              : action === "discussion"
                ? { kind: "discussion", updateId }
                : { kind: "email", updateId },
        );
        return;
      }
      if (action === "reject" || action === "override") {
        // Ch.11's step is "Select one or more status update cards", then click. An empty selection has
        // no panel to fill, so the dialog says which step is missing instead of opening a blank one.
        if (state.selected.length === 0) {
          setNotice("warn", say("Select one or more status update cards.", "یک یا چند کارت انتخاب کنید."));
          render();
          return;
        }
        await openPanel(
          action === "reject"
            ? { kind: "reject", updateIds: [...state.selected] }
            : { kind: "override", updateIds: [...state.selected] },
        );
        return;
      }
      if (action === "open-submit") { await openPanel({ kind: "submit" }); return; }
      if (action === "approve") {
        await runBatch("approve", () => approveStatusUpdates(options.transport, options.context, state.selected));
        return;
      }
      if (action === "hold") {
        await runBatch("hold", () => holdStatusUpdates(options.transport, options.context, state.selected));
        return;
      }
      if (action === "remove_hold") {
        await runBatch("remove_hold", () => removeStatusUpdateHold(options.transport, options.context, state.selected));
        return;
      }
      if (action === "confirm-reject") {
        const ids = statusUpdatePanelTargets(state.panel, state.selected);
        await openPanel({ kind: "none" });
        await runBatch("reject", () => rejectStatusUpdates(options.transport, options.context, ids, {
          comments: state.rejectComments,
          reasons: statusUpdateRejectReasons(selectedCardsFor(ids), state.rejectReasons),
          notify: state.notify,
        }));
        state.rejectComments = "";
        state.rejectReasons = {};
        return;
      }
      if (action === "confirm-override") {
        const ids = statusUpdatePanelTargets(state.panel, state.selected);
        const body = statusUpdateOverrideBody(selectedCardsFor(ids), state.overrideDraft);
        await openPanel({ kind: "none" });
        await runBatch("override", () => overrideStatusUpdates(options.transport, options.context, ids, body, state.notify));
        // The card stays awaiting approval, so the reviewer's next read is the same view with new
        // numbers in it rather than a different view.
        await loadList();
        render();
        return;
      }
      if (action === "post") {
        const panel = state.panel;
        if (panel.kind !== "discussion") return;
        // While a write is in flight the button is painted disabled; a second event that arrives
        // anyway (a fast double click, a stale focus) must not post the same note twice.
        if (state.busy) return;
        const posted = await whileBusy(() => postStatusUpdateDiscussion(
          options.transport, options.context, panel.updateId, state.discussionDraft,
        ));
        if (!posted.ok) setNotice("error", describeError(posted.error));
        else {
          state.discussionDraft = "";
          setNotice("ok", say("Entry posted.", "یادداشت ثبت شد."));
        }
        await loadDiscussion();
        render();
        return;
      }
      if (action === "send-email") {
        const panel = state.panel;
        if (panel.kind !== "email") return;
        if (state.busy) return;
        const sent = await whileBusy(() => sendStatusUpdateEmail(options.transport, options.context, panel.updateId, {
          note: state.emailNote,
          recipients: state.emailRecipients.split(",").map((entry) => entry.trim()).filter((entry) => entry.length > 0),
        }));
        if (!sent.ok) setNotice("error", describeError(sent.error));
        else {
          setNotice(
            sent.data.delivered ? "ok" : "warn",
            say(
              `Recorded against the card; delivered: ${String(sent.data.delivered)}.`,
              `روی کارت ثبت شد؛ ارسال‌شده: ${String(sent.data.delivered)}.`,
            ),
          );
        }
        render();
        return;
      }
      if (action === "confirm-submit") {
        if (state.busy) return;
        const draft = state.submitDraft;
        const reviewers = draft.note.split(",").map((entry) => entry.trim()).filter((entry) => entry.length > 0);
        const revision = Number.parseInt(draft.revision, 10);
        if (draft.activityId.trim().length === 0 || !Number.isFinite(revision)) {
          setNotice("warn", say("An activity ID and its revision are needed.", "شناسهٔ فعالیت و ویرایش آن لازم است."));
          render();
          return;
        }
        const result = await whileBusy(() => submitStatusUpdate(options.transport, options.context, {
          activity_id: draft.activityId.trim(),
          expected_revision: revision,
          proposed: Object.freeze({ percent_complete: draft.percent.trim() }),
          reviewer_ids: Object.freeze(reviewers),
          required_reviewer_ids: Object.freeze(reviewers),
        }));
        if (!result.ok) setNotice("error", describeError(result.error));
        else {
          setNotice("ok", `${say("Submitted", "ثبت شد")}: ${result.data.update.update_id}`);
          state.panel = { kind: "none" };
          state.submitDraft = { activityId: "", revision: "", percent: "", note: "" };
          await loadList();
        }
        render();
      }
    })();
  });

  /** The cards a panel names, which are not always the ones still marked in the list. */
  function selectedCardsFor(ids: readonly string[]): readonly StatusUpdateRow[] {
    return ids.map((id) => cardById(id)).filter((card): card is StatusUpdateCard => card !== null);
  }

  surface.addEventListener("input", (event) => {
    const target = event.target as HTMLElement;
    const field = target.dataset.suField;
    if (field === undefined) return;
    const value = "value" in target ? String((target as HTMLInputElement).value) : "";
    if (field === "project-search") {
      state.projectSearch = value;
      void reloadBusy(loadList);
      return;
    }
    if (field === "card-search") {
      state.cardSearch = value;
      void reloadBusy(loadList);
      return;
    }
    if (field === "discussion-draft") { state.discussionDraft = value; return; }
    if (field === "comments") { state.rejectComments = value; return; }
    if (field === "email-note") { state.emailNote = value; return; }
    if (field === "recipients") { state.emailRecipients = value; return; }
    if (field === "reason") {
      const name = target.dataset.suReasonField;
      if (name !== undefined && name !== "") state.rejectReasons[name] = value;
      return;
    }
    if (field === "override") {
      const updateId = target.dataset.suOverrideUpdate ?? "";
      const name = target.dataset.suOverrideTarget ?? "";
      if (updateId.length === 0 || name.length === 0) return;
      state.overrideDraft[updateId] = { ...(state.overrideDraft[updateId] ?? {}), [name]: value };
      return;
    }
    if (field === "submit-activity") { state.submitDraft.activityId = value; return; }
    if (field === "submit-revision") { state.submitDraft.revision = value; return; }
    if (field === "submit-percent") { state.submitDraft.percent = value; return; }
    if (field === "submit-note") { state.submitDraft.note = value; return; }
  });

  surface.addEventListener("change", (event) => {
    const target = event.target as HTMLElement;
    const field = target.dataset.suField;
    const value = "value" in target ? String((target as HTMLInputElement).value) : "";
    if (field === "group-by") {
      state.groupBy = (value as StatusUpdateGroup) ?? "project";
      void reloadBusy(loadList);
      return;
    }
    if (field === "newest-first") {
      state.newestFirst = (target as HTMLInputElement).checked;
      void reloadBusy(loadList);
      return;
    }
    if (field === "notify") { state.notify = (target as HTMLInputElement).checked; return; }
    if (field === "discussion-order") {
      state.discussionOrder = value === "oldest" ? "oldest" : "newest";
      void reloadBusy(loadDiscussion);
      return;
    }
    const showOption = target.closest<HTMLElement>("[data-su-discussion-show]");
    const picked = showOption?.dataset.suDiscussionShow;
    if (picked === "all" || picked === "sent" || picked === "received") {
      state.discussionShow = picked;
      void reloadBusy(loadDiscussion);
    }
  });

  const emptyList = (): StatusUpdateCardList => ({
    contract_version: "p6-status-update.v1",
    state: state.view,
    group_by: state.groupBy,
    counts: { pending: 0, held: 0, rejected: 0 },
    total: 0,
    groups: [],
  });

  void (async () => {
    await loadWindow();
    if (state.status !== "error") await loadList();
    render();
  })();
}

export function mountWorkspaceStatusUpdateDialog(
  options: StatusUpdateDialogOptions,
): void {
  document
    .querySelectorAll<HTMLElement>("[data-status-update-dialog]")
    .forEach((element) => element.remove());
  const dialog = document.createElement("dialog");
  dialog.className = "cp-desktop-dialog cp-status-update-dialog cp-modal-register";
  dialog.dataset.statusUpdateDialog = "";
  dialog.setAttribute("aria-labelledby", "cp-status-update-heading");
  const body = document.createElement("div");
  body.dataset.statusUpdateHost = "";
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
    if ((event.target as HTMLElement).closest("[data-su-action='close-dialog']")) close();
  });
  dialog.addEventListener("close", () => {
    dialog.remove();
    options.onClosed?.();
  });
  mountWorkspaceStatusUpdatePage(body, options);
  if (typeof dialog.showModal === "function") dialog.showModal();
}
