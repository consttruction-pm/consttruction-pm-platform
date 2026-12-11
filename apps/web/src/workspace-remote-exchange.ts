/**
 * The Ch.13 remote-project exchange wizard, in the browser.
 *
 * Nothing here decides what checking a project out *is*. The window list, the enabled buttons, the
 * selectable projects and the outcome of Finish all come from `p6-remote-exchange.v1`
 * (`remote-exchange-api.ts`) over the routes asserted in `tests/test_remote_exchange_routes.py` and
 * driven end to end in `tests/test_remote_exchange_production_composition.py`. A window the server
 * does not list is never drawn, and a Finish this server would refuse is never offered as if it
 * would work.
 *
 * Help basis (Oracle Primavera P6 Professional Help v26, G57535-02):
 *   - Ch.13 printed p.1: the consequences the user accepts by clicking Finish, among them "Once a
 *     project is checked out, it can no longer be modified until it has been checked in".
 *   - Ch.13 printed p.3: the Note that changing the General-tab status "does not export project
 *     information or import updated project information" — so this window is the only place the
 *     exchange happens, and the status the dialog reports afterwards is the register's own.
 *   - Ch.13 printed pp.2 and 4: the four procedures and their windows, navigated with "Prev or
 *     Next" only; there is no jump-to-Finish in Help, and there is none here.
 *   - Ch.2 printed pp.13-14 bind Alt-F, K to Check Out and Alt-F, H to Check In, the File-menu table
 *     on printed pp.27-28 documents both rows, and the Action Toolbar table on printed p.46 carries
 *     both buttons under File > Check In and File > Check Out.
 *
 * Three wire facts the frame depends on:
 *
 * 1. Finish is enabled by the server's `at_finish`, not by the stepper's position. The last window
 *    of the local-database procedures is not the last of the XML ones.
 * 2. `open_projects` / `checked_out_projects` are the session's answers (p.2's "it must be open",
 *    p.1's exclusive lease), so the two selection windows grey rows from those lists instead of
 *    letting the user post a selection the contract refuses.
 * 3. The check-out half exports through the same interchange API File > Import/Export uses, so the
 *    rows posted at Finish are the loaded activities in that API's own vocabulary; the check-in
 *    half sends the document text the user chose, verbatim.
 */
import type { ApiTransport, ProjectContext } from "./client.js";
import type { ProjectSummary } from "./session-api.js";
import { translateWorkspaceUiText } from "./workspace-localization.js";
import {
  abandonRemoteExchangeSession,
  advanceRemoteExchange,
  applyRemoteExchangeCheckIn,
  applyRemoteExchangeCheckOut,
  editRemoteExchangeSession,
  openRemoteExchangeSession,
  previewRemoteExchange,
  remoteExchangeDownloadName,
  remoteExchangeLeaseToken,
} from "./remote-exchange-api.js";
import type {
  RemoteExchangeApplied,
  RemoteExchangeCatalogue,
  RemoteExchangePreview,
  RemoteExchangeProcedure,
  RemoteExchangeSession,
  RemoteExchangeTarget,
} from "./remote-exchange-api.js";
import { loadRemoteExchangeCatalogue } from "./remote-exchange-api.js";

export { REMOTE_EXCHANGE_API_VERSION, remoteExchangePath } from "./remote-exchange-api.js";

/** The activity vocabulary `p6-interchange-panel.ts` exports in, kept in one place. */
export const REMOTE_EXCHANGE_ACTIVITY_OBJECT = "p6.primavera.xml.object";

export type RemoteExchangeActivityRow = Readonly<{ id: string; name: string }>;

export type RemoteExchangePageOptions = {
  transport: ApiTransport;
  context: ProjectContext;
  locale: string;
  /** p.1's lease is a write; a reader gets the walk and the preview, never Finish. */
  canRecord: boolean;
  /** The Open Projects window lists the session's own projects, not just this one. */
  projects: readonly ProjectSummary[];
  /** The rows Finish exports; the workspace already has them loaded. */
  activities: readonly RemoteExchangeActivityRow[];
  /** Names the two baselines windows can offer, from the project's stored baselines. */
  baselines?: readonly string[];
  initialProcedure?: RemoteExchangeProcedure;
  onApplied?: (applied: RemoteExchangeApplied) => void;
  /**
   * The window's own exit.  Cancel abandons the draft and then uses it, and the result window's
   * Close uses it directly: a modal `<dialog>` that nothing can dismiss would leave the shell
   * unreachable after the exchange it was opened for.
   */
  onClose?: () => void;
};

/** Help's window titles, as the running heads name them (Ch.13 pp.1-4). */
const WINDOW_LABELS: Readonly<Record<string, { en: string; fa: string }>> = {
  "open-projects": { en: "Open Projects", fa: "پروژه‌های باز" },
  "file-check-out": { en: "Check Out", fa: "Check Out" },
  "file-check-in": { en: "Check In", fa: "Check In" },
  "project-selection": { en: "Project Selection", fa: "انتخاب پروژه" },
  "baselines-to-export": { en: "Baselines to Export", fa: "مبنای قابل خروجی" },
  "baselines-to-import": { en: "Baselines to Import", fa: "مبنای قابل ورودی" },
  target: { en: "Target", fa: "مقصد" },
  "local-database-credentials": { en: "Local Database Credentials", fa: "اعتبارنامهٔ پایگاه دادهٔ محلی" },
  "source-file": { en: "Source File", fa: "فایل مبدأ" },
  "source-database": { en: "Source Database", fa: "پایگاه دادهٔ مبدأ" },
  "import-action": { en: "Import Action", fa: "اقدام ورودی" },
  "update-project-options": { en: "Update Project Options", fa: "گزینه‌های به‌روزرسانی پروژه" },
  "currency-type": { en: "Currency Type", fa: "نوع ارز" },
  "login-eppm-database": { en: "Login to EPPM Database", fa: "ورود به پایگاه دادهٔ EPPM" },
  finish: { en: "Finish", fa: "پایان" },
};

export function remoteExchangeWindowLabel(windowId: string, locale: string): string {
  const entry = WINDOW_LABELS[windowId];
  if (!entry) return windowId.replace(/-/g, " ");
  return translateWorkspaceUiText(locale as never, entry.en, entry.fa);
}

/**
 * Whether a project may join the selection right now, in Help's terms.
 *
 * p.2: "To check out a project, it must be open." p.1: a check-in needs the lease this user holds.
 * Both answers come from the session envelope the server resolved, never from a client-side guess.
 */
export function remoteExchangeSelectionBlock(
  projectId: string,
  session: RemoteExchangeSession,
): string | null {
  if (session.direction === "check-out") {
    return session.open_projects.includes(projectId)
      ? null
      : 'p.2: "To check out a project, it must be open." This project is not open in the session.';
  }
  return session.checked_out_projects.includes(projectId)
    ? null
    : "This project is not checked out, so there is no lease to give back.";
}

/** The rows Finish posts for the check-out half, in the interchange API's own vocabulary. */
export function remoteExchangeExportRows(activities: readonly RemoteExchangeActivityRow[]): {
  values: Record<string, string>[];
  extensions: Record<string, string>[];
} {
  return {
    values: activities.map((activity) => ({
      "activity.id": activity.id,
      "activity.name": activity.name,
    })),
    extensions: activities.map(() => ({ [REMOTE_EXCHANGE_ACTIVITY_OBJECT]: "Activity" })),
  };
}

/** The target each procedure's first real window offers, straight from the catalogue. */
export function remoteExchangeTargetsFor(
  catalogue: RemoteExchangeCatalogue | null,
  procedure: RemoteExchangeProcedure,
): readonly RemoteExchangeTarget[] {
  if (!catalogue) return [];
  // The catalogue declares the procedures by their windows, so a procedure without a target or
  // source window has nothing to offer here; both halves otherwise show both destinations.
  const choice = catalogue.procedures.find((entry) => entry.id === procedure);
  if (!choice) return [];
  const needsTarget = choice.windows.some(
    (windowId) => windowId === "target" || windowId === "file-check-out" || windowId === "file-check-in",
  );
  return needsTarget ? catalogue.targets : [];
}

/**
 * The destination each procedure is defined by, and the one the contract will accept for it.
 *
 * Help Ch.13 does not offer a choice inside a wizard: "Check out a project to XML" and "Check out a
 * project to P6 Pro Local Database" are separate procedures, and the contract refuses the other
 * value with TARGET_MISMATCH. So the target window confirms this destination and names the other
 * procedure rather than pretending a radio button could switch between them.
 */
export function remoteExchangeImpliedTarget(procedure: RemoteExchangeProcedure): RemoteExchangeTarget {
  return procedure.endsWith("local-database") ? "p6-pro-local-database" : "xml";
}

/** The other procedure that reaches the same destination half. */
export function remoteExchangeOtherProcedure(
  procedure: RemoteExchangeProcedure,
): RemoteExchangeProcedure | null {
  const pairs: Record<RemoteExchangeProcedure, RemoteExchangeProcedure> = {
    "check-out-xml": "check-out-local-database",
    "check-out-local-database": "check-out-xml",
    "check-in-xml": "check-in-local-database",
    "check-in-local-database": "check-in-xml",
  };
  return pairs[procedure] ?? null;
}

/**
 * Finish's availability, stated once for the button and its tooltip.
 *
 * `canRecord` only hides what the server would refuse; the server stays the authority, which is why
 * the dialog still posts when a stale client says otherwise and shows the refusal it gets back.
 */
export function remoteExchangeFinishState(
  session: RemoteExchangeSession,
  canRecord: boolean,
  busy: boolean,
  hasDocument = true,
): { enabled: boolean; reason: string | null } {
  if (busy) return { enabled: false, reason: null };
  if (!session.at_finish) {
    return { enabled: false, reason: "Finish is offered on the last window only, as Help navigates it." };
  }
  if (!canRecord) {
    return { enabled: false, reason: "Checking a project out or in writes the project's lease." };
  }
  if (session.direction === "check-in" && !hasDocument) {
    // p.4: Finish imports the file the wizard was pointed at; with no file there is nothing to
    // import, and the route would answer REMOTE_EXCHANGE_PAYLOAD_REQUIRED.
    return { enabled: false, reason: "Choose or paste the document to check in first." };
  }
  if (session.procedure === "check-in-xml" && session.import_action === null) {
    return {
      enabled: false,
      reason: 'p.3: "Double click the Import Action field to select how the project data is checked in."',
    };
  }
  if (
    session.procedure === "check-in-xml"
    && session.connected_to_eppm
    && session.currency_types.length > 0
    && session.currency_type === null
  ) {
    // p.3, step 7 is a selection, and the route refuses Finish without one; the dictionary is only
    // named here when it actually offered a code, so an empty one never blocks the walk.
    return {
      enabled: false,
      reason:
        'p.3: "If you are connected to a P6 EPPM database, select the currency for the projects in the Currency Type dialog box."',
    };
  }
  if (session.direction === "check-out" && session.target !== remoteExchangeImpliedTarget(session.procedure)) {
    return {
      enabled: false,
      reason:
        'p.2: "Select Check out to XML." — this wizard checks out to the destination its own title names.',
    };
  }
  return { enabled: true, reason: null };
}

function esc(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

/**
 * Mount the wizard into `host`. Every step is one call to the family: open, edit, advance,
 * preview, apply. The frame holds no rule of its own about which project may be checked out.
 */
export function mountWorkspaceRemoteExchangePage(
  host: HTMLElement,
  options: RemoteExchangePageOptions,
): void {
  const { transport, context, locale, canRecord } = options;
  const say = (en: string, persian: string): string =>
    translateWorkspaceUiText(locale as never, en, persian);

  const state: {
    status: "loading" | "ready" | "error" | "applied";
    busy: boolean;
    errorCode: string | null;
    catalogue: RemoteExchangeCatalogue | null;
    session: RemoteExchangeSession | null;
    preview: RemoteExchangePreview | null;
    applied: RemoteExchangeApplied | null;
    procedure: RemoteExchangeProcedure;
    documentText: string;
    credential: { new_password: string; confirm_password: string };
  } = {
    status: "loading",
    busy: true,
    errorCode: null,
    catalogue: null,
    session: null,
    preview: null,
    applied: null,
    procedure: options.initialProcedure ?? "check-out-xml",
    documentText: "",
    credential: { new_password: "", confirm_password: "" },
  };

  const sessionId = (): string => state.session?.session_id ?? "";
  const targetFor = (procedure: RemoteExchangeProcedure): RemoteExchangeTarget =>
    remoteExchangeImpliedTarget(procedure);

  const setError = (code: string | null): void => {
    state.errorCode = code;
    state.status = code === null ? state.status : "error";
    render();
  };

  const adopt = (session: RemoteExchangeSession): void => {
    state.session = session;
    state.status = "ready";
    state.errorCode = null;
    // Preview is a read of the promise, so it is refreshed with every window the user reaches;
    // apply is not, which is why Finish still needs its explicit click.
    state.preview = null;
    if (!session.at_finish) {
      state.busy = false;
      render();
      return;
    }
    // The Finish summary is a read this window still owes, so it belongs to being busy. Clearing the
    // flag before the preview landed let an observer — the walk, or a person who stops reading at the
    // first idle frame — take "Reading what Finish will do…" for the window's settled answer.
    state.busy = true;
    render();
    void loadPreview();
  };

  async function loadPreview(): Promise<void> {
    if (!sessionId()) {
      state.busy = false;
      render();
      return;
    }
    const result = await previewRemoteExchange(transport, context, sessionId());
    if (!result.ok) {
      setError(result.error.code);
      state.busy = false;
      render();
      return;
    }
    state.preview = result.data;
    state.busy = false;
    render();
  }

  async function openWizard(procedure: RemoteExchangeProcedure): Promise<void> {
    state.status = "loading";
    state.busy = true;
    state.procedure = procedure;
    render();
    const result = await openRemoteExchangeSession(transport, context, {
      procedure,
      project_ids: [context.project_id],
      target: targetFor(procedure),
    });
    if (!result.ok) {
      state.busy = false;
      setError(result.error.code);
      return;
    }
    // From here adopt owns the flag: it releases it on a settled window and holds it while the
    // Finish preview is still on the wire.
    adopt(result.data);
  }

  async function step(direction: "prev" | "next"): Promise<void> {
    const session = state.session;
    if (!session || state.busy) return;
    state.busy = true;
    render();
    const result = await advanceRemoteExchange(transport, context, session.session_id, direction);
    if (!result.ok) {
      state.busy = false;
      setError(result.error.code);
      return;
    }
    adopt(result.data);
  }

  async function edit(body: Record<string, unknown>): Promise<void> {
    const session = state.session;
    if (!session || state.busy) return;
    state.busy = true;
    render();
    const result = await editRemoteExchangeSession(transport, context, session.session_id, body);
    if (!result.ok) {
      state.busy = false;
      setError(result.error.code);
      return;
    }
    adopt(result.data);
  }

  async function finish(): Promise<void> {
    const session = state.session;
    if (!session || state.busy || !session.at_finish) return;
    state.busy = true;
    render();
    const token = remoteExchangeLeaseToken(session);
    const result =
      session.direction === "check-out"
        ? await applyRemoteExchangeCheckOut(transport, context, session.session_id, {
            ...remoteExchangeExportRows(options.activities),
            expected_revision: token,
          })
        : await applyRemoteExchangeCheckIn(transport, context, session.session_id, {
            document: state.documentText,
            expected_revision: token,
          });
    if (!result.ok) {
      // A conflict is a real answer, not a dead end: the draft stays where the user walked it, and
      // an empty PUT re-reads the lease token so the next Finish can succeed. The refusal itself
      // stays on screen — the user needs to know the first click wrote nothing.
      const code = result.error.code;
      if (code === "PROJECT_REVISION_CONFLICT") {
        const refreshed = await editRemoteExchangeSession(transport, context, session.session_id, {});
        if (refreshed.ok) {
          state.session = refreshed.data;
          state.preview = null;
          if (refreshed.data.at_finish) {
            // The re-read owes the same Finish summary, so it is still busy work; loadPreview is what
            // releases the flag once the window can state its own consequence.
            render();
            await loadPreview();
            setError(code);
            return;
          }
        }
      }
      state.busy = false;
      setError(code);
      return;
    }
    state.busy = false;
    state.applied = result.data;
    state.status = "applied";
    render();
    options.onApplied?.(result.data);
  }

  async function closeAway(): Promise<void> {
    const session = state.session;
    if (session) await abandonRemoteExchangeSession(transport, context, session.session_id);
    state.session = null;
    state.preview = null;
    render();
    // Abandoning the draft is only half of Cancel: the modal has to go, or the shell behind it
    // stays unreachable and the blanked page offers nothing to click.
    options.onClose?.();
  }

  // -- rendering ----------------------------------------------------------
  function stepper(): string {
    const session = state.session;
    if (!session) return "";
    return `<ol class="cp-rx-steps" aria-label="${esc(
      say("Wizard windows", "پنجره‌های جادوگر"),
    )}">${session.windows
      .map(
        (windowId, index) =>
          `<li class="${index === session.step_index ? "cp-rx-step cp-rx-step-active" : index < session.step_index ? "cp-rx-step cp-rx-step-done" : "cp-rx-step"}" data-rx-step="${esc(windowId)}">${esc(
            remoteExchangeWindowLabel(windowId, locale),
          )}</li>`,
      )
      .join("")}</ol>`;
  }

  function projectRows(): string {
    const session = state.session;
    if (!session) return "";
    const ids = new Set([...session.projects, ...options.projects.map((project) => project.project_id)]);
    const named = new Map(options.projects.map((project) => [project.project_id, project.name]));
    return [...ids]
      .map((id) => {
        const blocked = remoteExchangeSelectionBlock(id, session);
        const picked = session.projects.includes(id);
        return `<label class="cp-rx-row${blocked ? " cp-rx-row-blocked" : ""}">
          <input type="checkbox" data-rx-project="${esc(id)}" ${picked ? "checked" : ""} ${blocked ? "disabled" : ""} />
          <span>${esc(named.get(id) ?? id)}</span>
          <code>${esc(id)}</code>
          ${blocked ? `<em class="cp-rx-block">${esc(say(blocked, blocked))}</em>` : ""}
        </label>`;
      })
      .join("");
  }

  function windowBody(session: RemoteExchangeSession): string {
    const windows = session.windows;
    const current = session.window;
    const heading = remoteExchangeWindowLabel(current, locale);
    if (current === "open-projects" || current === "project-selection") {
      return `<p>${esc(
        session.direction === "check-out"
          ? say(
              "To check out a project, it must be open. Projects this session has not opened are greyed.",
              "برای Check Out شدن، پروژه باید باز باشد. پروژه‌های باز نشده خاکستری‌اند.",
            )
          : say(
              "Only a project you currently have checked out can be checked in.",
              "فقط پروژه‌ای که هم‌اکنون Check Out شده قابل Check In است.",
            ),
      )}</p><div class="cp-rx-list">${projectRows()}</div>`;
    }
    if (current === "file-check-out" || current === "file-check-in" || current === "target") {
      const checkingIn = session.direction === "check-in";
      const targets = remoteExchangeTargetsFor(state.catalogue, state.procedure);
      const implied = remoteExchangeImpliedTarget(state.procedure);
      return `<p>${esc(
        checkingIn
          ? say(
              "Select the source: an XML document, or a P6 Pro local database.",
              "مبدأ را انتخاب کنید: فایل XML یا پایگاه دادهٔ محلی P6 Pro.",
            )
          : say(
              "Select Check out to XML, or Check out to P6 Pro Local Database (SQLite).",
              "Check out to XML یا Check out to P6 Pro Local Database را انتخاب کنید.",
            ),
      )}</p>${targets
        .map(
          (target) =>
            `<label class="cp-rx-row${target === implied ? "" : " cp-rx-row-blocked"}"><input type="radio" name="cp-rx-target" data-rx-target="${esc(target)}" ${
              session.target === target ? "checked" : ""
            } ${target === implied ? "" : "disabled"} /><span>${esc(
              target === "xml"
                ? checkingIn
                  ? say("Check in from XML", "ورود از XML")
                  : say("Check out to XML", "خروجی به XML")
                : checkingIn
                  ? say("Check in from P6 Pro Local Database", "ورود از پایگاه دادهٔ محلی P6 Pro")
                  : say("Check out to P6 Pro Local Database", "خروجی به پایگاه دادهٔ محلی P6 Pro"),
            )}</span>${
              target === implied
                ? ""
                : `<em class="cp-rx-block">${esc(
                    say(
                      "That destination is the other wizard, opened from the same menu.",
                      "آن مقصد جادوگر دیگری است که از همان منو باز می‌شود.",
                    ),
                  )}</em>`
            }</label>`,
        )
        .join("")}`;
    }
    if (current === "baselines-to-export" || current === "baselines-to-import") {
      const names = options.baselines ?? [];
      return `<p>${esc(
        current === "baselines-to-export"
          ? say(
              "Optionally, for each project you selected to export, click Select.. in the Baselines to Export column, then select which baselines to export with the project.",
              "در صورت نیاز، برای هر پروژهٔ انتخاب‌شده در ستون Baselines to Export روی Select کلیک کنید و مبناهای قابل خروجی را انتخاب کنید.",
            )
          : say(
              "Optionally select the baselines to import with the checked in projects and click Next.",
              "در صورت نیاز مبناهای قابل ورودی را انتخاب و Next را بزنید.",
            ),
      )}</p>${
        names.length === 0
          ? `<p class="cp-rx-empty">${esc(say("This project has no stored baseline to offer.", "این پروژه مبنای ذخیره‌شده‌ای ندارد."))}</p>`
          : names
              .map(
                (name) =>
                  `<label class="cp-rx-row"><input type="checkbox" data-rx-baseline="${esc(name)}" ${
                    session.baselines.includes(name) ? "checked" : ""
                  } /><span>${esc(name)}</span></label>`,
              )
              .join("")
      }`;
    }
    if (current === "source-file") {
      return `<p>${esc(
        say(
          "Browse to and select Check in from XML, then select the file you want to check in.",
          "به Browse بروید، Check in from XML را انتخاب و فایل مورد نظر برای Check In را برگزینید.",
        ),
      )}</p><input type="file" data-rx-file accept=".xml,application/xml,text/xml" />
        <textarea data-rx-document rows="6" placeholder="${esc(
          say("…or paste the document here", "…یا متن فایل را اینجا بچسبانید"),
        )}">${esc(state.documentText)}</textarea>`;
    }
    if (current === "source-database" || current === "login-eppm-database") {
      return `<p>${esc(
        say(
          "Select Check in from P6 Pro local database (SQLite) and click Next.",
          "گزینهٔ Check in from P6 Pro local database (SQLite) را انتخاب و Next را بزنید.",
        ),
      )}</p><label>${esc(say("Source database", "پایگاه دادهٔ مبدأ"))}<input data-rx-source value="${esc(
        session.source_database,
      )}" /></label>${
        current === "login-eppm-database"
          ? `<label>${esc(say("Connected to a P6 EPPM database", "اتصال به پایگاه دادهٔ P6 EPPM"))}<input type="checkbox" data-rx-eppm ${
              session.connected_to_eppm ? "checked" : ""
            } /></label>`
          : ""
      }`;
    }
    if (current === "local-database-credentials") {
      const database = `${session.source_database || context.project_id}${
        state.catalogue?.rules.local_database_suffix ?? "_Local"
      }`;
      return `<p>${esc(
        say(
          "Enter the Login name and Password for the local database.",
          "نام کاربری و رمز پایگاه دادهٔ محلی را وارد کنید.",
        ),
      )}</p><p class="cp-rx-file">${esc(say("Local database", "پایگاه دادهٔ محلی"))}: <code>${esc(database)}</code></p>
        <label>${esc(say("Password", "رمز"))}<input type="password" data-rx-password value="${esc(state.credential.new_password)}" /></label>
        <label>${esc(say("Confirm password", "تأیید رمز"))}<input type="password" data-rx-confirm value="${esc(state.credential.confirm_password)}" /></label>`;
    }
    if (current === "import-action") {
      const actions = state.catalogue?.import_actions ?? [];
      return `<p>${esc(
        say(
          "Double click the Import Action field to select how the project data is checked in.",
          "روی فیلد Import Action دوبار کلیک کنید تا نحوهٔ ورود داده مشخص شود.",
        ),
      )}</p>${actions
        .map(
          (action) =>
            `<label class="cp-rx-row"><input type="radio" name="cp-rx-action" data-rx-action="${esc(action)}" ${
              session.import_action === action ? "checked" : ""
            } /><span>${esc(
              action === "update-existing"
                ? say("Update Existing Project", "به‌روزرسانی پروژهٔ موجود")
                : action === "replace-existing"
                  ? say("Replace Existing Project", "جایگزینی پروژهٔ موجود")
                  : say("Ignore this Project", "چشم‌پوشی از این پروژه"),
            )}</span></label>`,
        )
        .join("")}`;
    }
    if (current === "update-project-options") {
      const scope = state.catalogue?.rules.delete_unreferenced_scope ?? [];
      const never = state.catalogue?.rules.delete_never_touches ?? [];
      return `<p>${esc(
        say(
          "The Delete field applies only to relationships to external projects, thresholds, activities, activity relationships, and activity resource assignments. Global data types are not affected by this setting.",
          "گزینهٔ Delete فقط بر پیوندهای پروژه‌های بیرونی، آستانه‌ها، فعالیت‌ها، روابط فعالیت و تخصیص منبع مؤثر است؛ داده‌های Global تحت تأثیر نیستند.",
        ),
      )}</p><label class="cp-rx-row"><input type="checkbox" data-rx-delete ${
        session.delete_unreferenced ? "checked" : ""
      } /><span>${esc(say("Delete unreferenced data", "حذف داده‌های بدون ارجاع"))}</span></label>
        <ul class="cp-rx-types">${scope.map((type) => `<li>${esc(type)}</li>`).join("")}</ul>
        <p class="cp-rx-empty">${esc(say("Never touched", "هرگز تغییر نمی‌کند"))}: ${esc(never.join(", "))}</p>
        <p>${esc(
          say(
            "If you are connected to a P6 EPPM database, select the currency for the projects in the Currency Type dialog box.",
            "اگر به پایگاه دادهٔ P6 EPPM متصل باشید، ارز پروژه‌ها را در جعبهٔ گفت‌وگوی Currency Type انتخاب کنید.",
          ),
        )}</p><label class="cp-rx-row"><input type="checkbox" data-rx-eppm ${
          session.connected_to_eppm ? "checked" : ""
        } /><span>${esc(say("Connected to a P6 EPPM database", "اتصال به پایگاه دادهٔ P6 EPPM"))}</span></label>`;
    }
    if (current === "currency-type") {
      // p.3, step 7 asks for a selection, so the window offers the dictionary's own codes rather
      // than a title. An empty dictionary is stated as empty: the route owes a currency only where
      // it offered one, and a silently unselectable list would look like the wizard's fault.
      const codes = session.currency_types;
      const chosen = session.currency_type ?? "";
      return `<p>${esc(
        say(
          "If you are connected to a P6 EPPM database, select the currency for the projects in the Currency Type dialog box.",
          "اگر به پایگاه دادهٔ P6 EPPM متصل باشید، ارز پروژه‌ها را در جعبهٔ گفت‌وگوی Currency Type انتخاب کنید.",
        ),
      )}</p>${
        codes.length
          ? `<label class="cp-rx-row"><span>${esc(say("Currency", "ارز"))}</span><select data-rx-currency><option value="" ${
              chosen ? "" : "selected"
            }>${esc(say("Select a currency", "یک ارز انتخاب کنید"))}</option>${codes
              .map(
                (code) =>
                  `<option value="${esc(code)}" ${code === chosen ? "selected" : ""}>${esc(code)}</option>`,
              )
              .join("")}</select></label>`
          : `<p class="cp-rx-empty">${esc(
              say(
                "The currency dictionary has no currency for this project, so this window has nothing to select.",
                "دایرهٔ ارز برای این پروژه ارزی ندارد، بنابراین این پنجره چیزی برای انتخاب ندارد.",
              ),
            )}</p>`
      }<label class="cp-rx-row"><input type="checkbox" data-rx-eppm ${
        session.connected_to_eppm ? "checked" : ""
      } /><span>${esc(say("Connected to a P6 EPPM database", "اتصال به پایگاه دادهٔ P6 EPPM"))}</span></label>`;
    }
    if (current === "finish") {
      return finishBody(session, windows);
    }
    return `<p>${esc(say("Nothing to set on this window; click Next.", "این پنجره گزینه‌ای ندارد؛ Next را بزنید."))}</p>`;
  }

  function finishBody(session: RemoteExchangeSession, windows: readonly string[]): string {
    const preview = state.preview;
    if (!preview) {
      return `<p>${esc(say("Reading what Finish will do…", "در حال خواندن نتیجهٔ Finish…"))}</p>`;
    }
    const lines: string[] = [];
    if (session.direction === "check-out") {
      lines.push(
        say("Export the selected projects", "خروجی گرفتن از پروژه‌های انتخاب‌شده"),
        `: ${preview.projects.map((id) => `<code>${esc(id)}</code>`).join(", ") || "—"}`,
      );
      if (preview.baselines.length) {
        lines.push(
          `${esc(say("with baselines", "همراه با مبنا"))}: ${preview.baselines.map((b) => `<code>${esc(b)}</code>`).join(", ")}`,
        );
      }
      if (preview.local_database.length) {
        lines.push(
          `${esc(say("into local databases", "در پایگاه‌های دادهٔ محلی"))}: ${preview.local_database.map((d) => `<code>${esc(d)}</code>`).join(", ")}`,
        );
      }
      if (preview.closed_projects.length) {
        lines.push(
          `${esc(say("not open, so refused", "باز نیست و رد می‌شود"))}: ${preview.closed_projects.map((p) => `<code>${esc(p)}</code>`).join(", ")}`,
        );
      }
    } else {
      lines.push(
        say("Import the document and give the project back", "واردکردن فایل و پس‌دادن پروژه"),
        ` (${esc(say("Import Action", "اقدام ورودی"))}: <code>${esc(preview.import_action ?? "—")}</code>${
          preview.check_in.currency_type
            ? `, ${esc(say("Currency", "ارز"))}: <code>${esc(preview.check_in.currency_type)}</code>`
            : ""
        })`,
      );
      lines.push(
        ` ${esc(say("Existing global data which is used in the project is not updated when you check in a project.", "دادهٔ Global موجود که در پروژه استفاده شده، هنگام Check In به‌روز نمی‌شود."))} ${
          preview.global_data_effect.existing_global_data_updated ? "!" : ""
        }`,
      );
    }
    return `<p>${esc(say("Finish will", "دکمهٔ Finish این کار را می‌کند:"))} ${lines.join(" ")}</p>
      <p class="cp-rx-order">${esc(say("Order", "ترتیب"))}: <code>${esc(preview.apply_order)}</code></p>
      <p class="cp-rx-warning">${esc(
        say(
          "Once a project is checked out, it can no longer be modified until it has been checked in.",
          "وقتی پروژه‌ای Check Out شود، تا Check In شدن قابل تغییر نخواهد بود.",
        ),
      )} ${esc(
        say(
          "Changing the status of a project to Checked Out or Checked In, in the General tab, does not export project information or import updated project information.",
          "تغییر وضعیت پروژه به Checked Out یا Checked In در سربرگ General هیچ اطلاعاتی را صادر یا وارد نمی‌کند.",
        ),
      )}</p>
      <p class="cp-rx-progress">${windows
        .map((windowId) => `<span class="cp-rx-chip${windows.indexOf(windowId) <= session.step_index ? " cp-rx-chip-done" : ""}">${esc(remoteExchangeWindowLabel(windowId, locale))}</span>`)
        .join("")}</p>`;
  }

  function appliedBody(): string {
    const applied = state.applied;
    if (!applied) return "";
    if (applied.direction === "check-out") {
      const data = applied.document?.data ?? "";
      return `<h3>${esc(say("Checked out", "Check Out شد"))}</h3>
        <p><code>${esc(applied.status.check_out_status)}</code> — ${esc(say("by", "توسط"))} <code>${esc(
          applied.status.checked_out_by,
        )}</code> ${esc(say("on", "در"))} <code>${esc(applied.status.date_checked_out)}</code></p>
        <p class="cp-rx-warning">${esc(
          say(
            "While you have projects checked out, other users will be able to open the projects in the EPPM database but will not be able to modify them.",
            "تا وقتی پروژه‌ها Check Out هستند، کاربران دیگر می‌توانند آن‌ها را باز کنند ولی نمی‌توانند تغییرشان دهند.",
          ),
        )}</p>
        <p><a download="${esc(remoteExchangeDownloadName(context.project_id, applied))}" data-rx-download href="data:application/xml;charset=utf-8,${encodeURIComponent(
          data,
        )}">${esc(say("Save the exported XML", "ذخیرهٔ XML خروجی"))}</a> (${data.length} ${esc(
          say("characters", "کاراکتر"),
        )})</p>`;
    }
    return `<h3>${esc(say("Checked in", "Check In شد"))}</h3>
      <p>${applied.rows.length} ${esc(say("rows imported", "ردیف وارد شد"))} — ${esc(
        applied.status.check_out_status,
      )}</p>
      <p class="cp-rx-warning">${esc(
        say(
          "The lease is released, so other users may modify the project again.",
          "قفل آزاد شد و دیگران می‌توانند پروژه را ویرایش کنند.",
        ),
      )}</p>`;
  }

  function render(): void {
    const session = state.session;
    const heading = say("Remote project exchange", "تبادل پروژهٔ راه دور");
    const finish = session
      ? remoteExchangeFinishState(
          session,
          canRecord,
          state.busy,
          session.direction === "check-out" || state.documentText.trim().length > 0,
        )
      : { enabled: false, reason: null };
    host.innerHTML = `<section class="cp-rx" data-remote-exchange-root aria-busy="${state.busy ? "true" : "false"}">
      <h3 id="cp-remote-exchange-heading">${esc(heading)}</h3>
      <div class="cp-rx-tabs">${(state.catalogue?.procedures ?? [])
        .map(
          (entry) =>
            `<button type="button" class="${entry.id === state.procedure ? "cp-rx-tab cp-rx-tab-active" : "cp-rx-tab"}" data-rx-procedure="${esc(entry.id)}" title="${esc(entry.menu_path)} · ${esc(entry.title)}">${esc(entry.title)}</button>`,
        )
        .join("")}</div>
      ${session ? `<div class="cp-rx-stepper">${stepper()}</div>` : ""}
      ${
        state.status === "error"
          ? `<p class="cp-rx-error" role="alert"><code>${esc(state.errorCode ?? "REMOTE_EXCHANGE_FAILED")}</code> ${esc(
              say("The server refused this step; nothing was written by it.", "سرور این گام را رد کرد؛ چیزی نوشته نشد."),
            )}</p>`
          : ""
      }
      ${
        // The window's own content is marked apart from its chrome, because the stepper names every
        // window — including Currency Type — and a reader that cannot tell the two apart can "find" a
        // line the panel never printed.
        session && state.status !== "applied"
          ? `<div class="cp-rx-body" data-rx-body>${windowBody(session)}</div>`
          : ""
      }
      ${state.status === "applied" ? `<div class="cp-rx-body" data-rx-body>${appliedBody()}</div>` : ""}
      ${
        session && state.status !== "applied"
          ? `<div class="cp-dialog-buttons">
            <button type="button" data-rx-action="prev" ${session.can_go_back && !state.busy ? "" : "disabled"}>${esc(say("Prev", "قبلی"))}</button>
            <button type="button" data-rx-action="next" ${session.can_go_next && !state.busy ? "" : "disabled"}>${esc(say("Next", "بعدی"))}</button>
            <button type="button" data-rx-action="finish" ${finish.enabled ? "" : "disabled"} title="${esc(finish.reason ? say(finish.reason, finish.reason) : "")}">${esc(say("Finish", "پایان"))}</button>
            <button type="button" data-rx-action="cancel">${esc(say("Cancel", "انصراف"))}</button>
          </div>`
          // The exchange is over, or there is nothing to walk: either way the window needs its own
          // way out, because a modal with no dismiss control traps the shell behind it.
          : `<div class="cp-dialog-buttons">
            <button type="button" data-rx-action="close">${esc(say("Close", "بستن"))}</button>
          </div>`
      }
      ${
        session
          ? `<p class="cp-rx-note">${esc(say("Lease token", "توکن قفل"))}: <code data-rx-token>${session.expected_revision}</code> · ${esc(
              say("windows", "پنجره‌ها"),
            )}: ${session.windows.length} · ${esc(say("at Finish", "در Finish"))}: ${session.at_finish ? "yes" : "no"}</p>`
          : ""
      }
    </section>`;
    wire();
  }

  function wire(): void {
    const root = host.querySelector<HTMLElement>("[data-remote-exchange-root]");
    if (!root) return;
    root.querySelectorAll<HTMLButtonElement>("[data-rx-procedure]").forEach((button) => {
      button.addEventListener("click", () => {
        const procedure = button.dataset.rxProcedure as RemoteExchangeProcedure | undefined;
        if (procedure) void openWizard(procedure);
      });
    });
    root.querySelectorAll<HTMLElement>("[data-rx-action]").forEach((button) => {
      button.addEventListener("click", () => {
        const action = button.dataset.rxAction;
        if (action === "prev") void step("prev");
        else if (action === "next") void step("next");
        else if (action === "finish") void finish();
        else if (action === "cancel") void closeAway();
        else if (action === "close") options.onClose?.();
      });
    });
    root.querySelectorAll<HTMLInputElement>("[data-rx-project]").forEach((input) => {
      input.addEventListener("change", () => {
        const session = state.session;
        if (!session) return;
        const id = input.dataset.rxProject ?? "";
        const next = new Set(session.projects);
        if (input.checked) next.add(id);
        else next.delete(id);
        void edit({ project_ids: [...next] });
      });
    });
    root.querySelectorAll<HTMLInputElement>("[data-rx-target]").forEach((input) => {
      input.addEventListener("change", () => void edit({ target: input.dataset.rxTarget as RemoteExchangeTarget }));
    });
    root.querySelectorAll<HTMLInputElement>("[data-rx-baseline]").forEach((input) => {
      input.addEventListener("change", () => {
        const session = state.session;
        if (!session) return;
        const name = input.dataset.rxBaseline ?? "";
        const next = new Set(session.baselines);
        if (input.checked) next.add(name);
        else next.delete(name);
        void edit({ baselines: [...next] });
      });
    });
    root.querySelectorAll<HTMLInputElement>("input[data-rx-action]").forEach((input) => {
      input.addEventListener("change", () => void edit({ import_action: input.dataset.rxAction }));
    });
    root.querySelectorAll<HTMLInputElement>("[data-rx-delete]").forEach((input) => {
      input.addEventListener("change", () => {
        const session = state.session;
        if (!session) return;
        void edit({
          delete_unreferenced: input.checked,
          // p.3's scope, taken from the catalogue so the client cannot name a global data type.
          delete_data_types: input.checked ? (state.catalogue?.rules.delete_unreferenced_scope ?? []) : [],
        });
      });
    });
    root.querySelectorAll<HTMLInputElement>("[data-rx-eppm]").forEach((input) => {
      input.addEventListener("change", () => void edit({ connected_to_eppm: input.checked }));
    });
    const currency = root.querySelector<HTMLSelectElement>("select[data-rx-currency]");
    if (currency) {
      currency.addEventListener("change", () => void edit({ currency_type: currency.value }));
    }
    const source = root.querySelector<HTMLInputElement>("[data-rx-source]");
    if (source) {
      source.addEventListener("change", () => void edit({ source_database: source.value.trim() }));
    }
    const password = root.querySelector<HTMLInputElement>("[data-rx-password]");
    const confirm = root.querySelector<HTMLInputElement>("[data-rx-confirm]");
    if (password && confirm) {
      const send = (): void => {
        state.credential = { new_password: password.value, confirm_password: confirm.value };
        void edit({ local_database_credential: { ...state.credential } });
      };
      password.addEventListener("change", send);
      confirm.addEventListener("change", send);
    }
    const documentBox = root.querySelector<HTMLTextAreaElement>("[data-rx-document]");
    if (documentBox) {
      documentBox.addEventListener("input", () => {
        state.documentText = documentBox.value;
      });
    }
    const file = root.querySelector<HTMLInputElement>("[data-rx-file]");
    if (file) {
      file.addEventListener("change", () => {
        const chosen = file instanceof HTMLInputElement ? file.files?.[0] : null;
        if (!chosen) return;
        const reader = new FileReader();
        reader.addEventListener("load", () => {
          state.documentText = String(reader.result ?? "");
          render();
        });
        reader.readAsText(chosen);
      });
    }
  }

  void (async () => {
    const catalogue = await loadRemoteExchangeCatalogue(transport, context);
    if (!catalogue.ok) {
      state.busy = false;
      setError(catalogue.error.code);
      return;
    }
    state.catalogue = catalogue.data;
    await openWizard(state.procedure);
  })();
}

/**
 * The File > Check Out / File > Check In window itself.
 *
 * Styled by the shared dialog classes the workspace register already carries, and closed by
 * abandoning the draft: p.2's Prev/Next walk has no Cancel side effect, so an unfinished wizard
 * must not leave a lease behind — which the routes prove by refusing an apply before Finish.
 */
export function mountWorkspaceRemoteExchangeDialog(
  options: RemoteExchangePageOptions & { onClosed?: () => void },
): void {
  document
    .querySelectorAll<HTMLElement>("[data-remote-exchange-dialog]")
    .forEach((element) => element.remove());
  const dialog = document.createElement("dialog");
  dialog.className = "cp-desktop-dialog cp-remote-exchange-dialog cp-modal-register";
  dialog.dataset.remoteExchangeDialog = "";
  dialog.setAttribute("aria-labelledby", "cp-remote-exchange-heading");
  const body = document.createElement("div");
  body.dataset.remoteExchangeHost = "";
  dialog.append(body);
  document.body.append(dialog);
  let appliedAlready = false;
  const close = (): void => {
    if (typeof dialog.close === "function" && dialog.open) {
      dialog.close();
      return;
    }
    dialog.remove();
    options.onClosed?.();
  };
  dialog.addEventListener("close", () => {
    dialog.remove();
    // A Finish re-reads the workspace through onApplied; a walk the user abandoned must not
    // trigger that second read, or the dialog invents a change it never made.
    if (!appliedAlready) options.onClosed?.();
  });
  const onApplied = options.onApplied;
  mountWorkspaceRemoteExchangePage(body, {
    ...options,
    onClose: close,
    onApplied: (applied) => {
      appliedAlready = true;
      onApplied?.(applied);
    },
  });
  if (typeof dialog.showModal === "function") dialog.showModal();
}
