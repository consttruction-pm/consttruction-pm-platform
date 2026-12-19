/**
 * The Copy Baselines dialog box (Help G57535-02).
 *
 * Two pages define this surface. The procedure is p.20 of 61 (corpus 15418-15424):
 * "In the context menu, click Create Reflection. If the project does not contain any
 * baselines, the system responds by creating a reflection. Otherwise, the system responds
 * by displaying the Copy Baselines dialog box. For any baselines you want to copy, mark
 * checkbox(s) in the Copy column of the Copy Baselines dialog box and click OK. The system
 * responds by creating a reflection." The dialog's own definition (corpus 30097-30107)
 * names the columns: "Project Name/Baseline Name: The Project baselines that are
 * available.", "Project Baseline: A read-only checkbox column that is marked if the
 * baseline is selected as the project baseline.", and "Copy: Mark this checkbox to select
 * a baseline to be copied. ... you can select multiple baselines up to the maximum number
 * of baselines permitted at the Admin Preferences dialog box."
 *
 * So this module renders exactly those three columns, bounds the Copy column with the
 * number the server read from the tab, and never writes the Project Baseline slot — that
 * belongs to the Assign Baselines dialog, and a second writer of one field is what DEC-014
 * forbids. Nothing here decides whether a reflection is created: the caller does, after
 * this dialog answers OK, by sending the marked ids as `options.copy_baselines`.
 */
import type {
  ScenarioCopyBaselineRow,
  ScenarioCopyBaselinesAnswer,
} from "./scenario-api.js";
import { translateWorkspaceUiText } from "./workspace-localization.js";

/** The dialog's state: the rows the read answered, what is marked, and the bound. */
export type CopyBaselinesDraft = Readonly<{
  rows: readonly ScenarioCopyBaselineRow[];
  /** Marked baseline ids, in the order the operator marked them. */
  marked: readonly string[];
  /** The Admin Preferences number, or `null` when the asking account is not bound. */
  maxCopy: number | null;
}>;

function t(locale: string, en: string, fa: string): string {
  return translateWorkspaceUiText(locale, en, fa);
}

function esc(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

export function createCopyBaselinesDraft(
  answer: ScenarioCopyBaselinesAnswer,
): CopyBaselinesDraft {
  // Nothing is marked when the dialog opens: Help's column is marked by the operator, and a
  // pre-marked row would copy a baseline nobody chose.
  return { rows: answer.baselines, marked: [], maxCopy: answer.max_copy };
}

export function isMarked(draft: CopyBaselinesDraft, baselineId: string): boolean {
  return draft.marked.includes(baselineId);
}

/** How many more baselines may be marked; `null` means the bound does not apply. */
export function remainingMarks(draft: CopyBaselinesDraft): number | null {
  if (draft.maxCopy === null) return null;
  return Math.max(0, draft.maxCopy - draft.marked.length);
}

export function ceilingReached(draft: CopyBaselinesDraft): boolean {
  const remaining = remainingMarks(draft);
  return remaining !== null && remaining <= 0;
}

/**
 * Whether the Copy checkbox of one row may be acted on.
 *
 * Clearing a mark is always allowed — the bound limits what may be *selected*, and a dialog
 * that froze at the ceiling would trap the operator with the wrong set chosen.
 */
export function canMark(draft: CopyBaselinesDraft, baselineId: string): boolean {
  if (!draft.rows.some((row) => row.baseline_id === baselineId)) return false;
  if (isMarked(draft, baselineId)) return true;
  return !ceilingReached(draft);
}

export function toggleCopyBaseline(
  draft: CopyBaselinesDraft,
  baselineId: string,
): CopyBaselinesDraft {
  if (!canMark(draft, baselineId)) return draft;
  return isMarked(draft, baselineId)
    ? { ...draft, marked: draft.marked.filter((id) => id !== baselineId) }
    : { ...draft, marked: [...draft.marked, baselineId] };
}

/** The answer to send as `options.copy_baselines` when OK is clicked. */
export function copyBaselinesSelection(draft: CopyBaselinesDraft): readonly string[] {
  // Only ids the read returned: a row removed by another session between the read and the OK
  // must not travel into a create the server would refuse with an unfamiliar id.
  const known = new Set(draft.rows.map((row) => row.baseline_id));
  return draft.marked.filter((id) => known.has(id));
}

export function dialogTitle(locale: string): string {
  return t(locale, "Copy Baselines", "کپی مبناها");
}

/** corpus 30103-30107, spoken as the refusal the column's bound produces. */
export function ceilingNotice(locale: string, maxCopy: number): string {
  return t(
    locale,
    `You can copy up to ${maxCopy} baselines, the maximum permitted at the Admin Preferences dialog box. Clear a marked baseline to choose another.`,
    `شما می‌توانید تا ${maxCopy} مبنرا کپی کنید، که حداکثر مجاز در گفت‌وگوی «ترجیحات مدیر» است. برای انتخاب مبنای دیگر، تیک یکی از مبناهای نشان‌دار را بردارید.`,
  );
}

/** corpus 30100-30102: the marker is shown here and edited there. */
export function projectBaselineNotice(locale: string): string {
  return t(
    locale,
    "The Project Baseline column is read-only here. Choose which baseline is the project baseline in the Assign Baselines dialog box.",
    "ستون «مبنای پروژه» در اینجا فقط‌خواندنی است. انتخاب مبنای پروژه در گفت‌وگوی «انتساب مبناها» انجام می‌شود.",
  );
}

export function copyNotice(locale: string): string {
  return t(
    locale,
    "For any baselines you want to copy, mark checkbox(s) in the Copy column and click OK.",
    "برای هر مبنا که می‌خواهید کپی شود، جعبهٔ ستون «کپی» را نشان‌دار کنید و «تأیید» را بزنید.",
  );
}

/** The sentence shown when the server refuses the marked set anyway. */
export function staleSelectionNotice(locale: string): string {
  return t(
    locale,
    "That baseline is no longer a baseline of this project. The list has been refreshed; mark your baselines again.",
    "آن مبنا دیگر مبنا این پروژه نیست. فهرست تازه شد؛ مبناهای خود را دوباره نشان‌دار کنید.",
  );
}

/**
 * The dialog body. Rendered as a string so the columns are assertable without a browser, the
 * way the other scenario dialogs in this product are tested.
 */
export function renderCopyBaselinesDialog(
  locale: string,
  draft: CopyBaselinesDraft,
  options: { busy?: boolean; notice?: string | null } = {},
): string {
  const busy = options.busy === true;
  const head = `<tr>
      <th scope="col">${esc(t(locale, "Project Name", "نام پروژه"))} / ${esc(t(locale, "Baseline Name", "نام مبنا"))}</th>
      <th scope="col">${esc(t(locale, "Project Baseline", "مبنای پروژه"))}</th>
      <th scope="col">${esc(t(locale, "Copy", "کپی"))}</th>
    </tr>`;
  const body = draft.rows
    .map((row) => {
      const marked = isMarked(draft, row.baseline_id);
      const markable = canMark(draft, row.baseline_id);
      const copyBox = `<input type="checkbox" data-copy-baseline="${esc(row.baseline_id)}" ${
        marked ? "checked " : ""
      }${markable || marked ? "" : "disabled "}aria-label="${esc(
        t(locale, `Copy ${row.name}`, `کپی ${row.name}`),
      )}">`;
      // Read-only, per corpus 30100: rendered as a disabled checkbox carrying the state, never
      // as an editable control, and never as a button that could re-point the slot.
      const projectBox = `<input type="checkbox" data-project-baseline="" disabled ${
        row.is_project_baseline ? "checked " : ""
      }aria-label="${esc(t(locale, "Project Baseline (read-only)", "مبنای پروژه (فقط‌خواندنی)"))}">`;
      return `<tr data-copy-baseline-row="${esc(row.baseline_id)}">
      <th scope="row">${esc(`${row.project_name} / ${row.name}`)}</th>
      <td>${projectBox}</td>
      <td>${copyBox}</td>
    </tr>`;
    })
    .join("");
  const notice = options.notice
    ? `<p class="cp-scenario-notice" data-copy-baselines-notice="" role="alert">${esc(options.notice)}</p>`
    : "";
  const remaining = remainingMarks(draft);
  const counter = remaining === null
    ? ""
    : `<p class="cp-copy-baselines-count" data-copy-baselines-count="">${esc(
        t(
          locale,
          `${draft.marked.length} of ${draft.maxCopy} baselines marked`,
          `${draft.marked.length} از ${draft.maxCopy} مبنای نشان‌دار`,
        ),
      )}</p>`;
  return `<dialog class="cp-desktop-dialog cp-scenario-dialog cp-copy-baselines-dialog" data-copy-baselines-dialog="" aria-labelledby="cp-copy-baselines-heading">
    <h2 id="cp-copy-baselines-heading">${esc(dialogTitle(locale))}</h2>
    <p class="cp-copy-baselines-help">${esc(copyNotice(locale))}</p>
    <p class="cp-copy-baselines-readonly" data-copy-baselines-readonly="">${esc(projectBaselineNotice(locale))}</p>
    <table class="cp-copy-baselines-grid">
      <thead>${head}</thead>
      <tbody>${body}</tbody>
    </table>
    ${counter}
    ${notice}
    <form method="dialog" class="cp-scenario-footer">
      <button type="button" data-copy-baselines-action="cancel" ${busy ? "disabled " : ""}>${esc(
        t(locale, "Cancel", "انصراف"),
      )}</button>
      <button type="button" data-copy-baselines-action="ok" ${busy ? "disabled " : ""}>${esc(
        t(locale, "OK", "تأیید"),
      )}</button>
    </form>
  </dialog>`;
}

export type CopyBaselinesDialogOptions = {
  answer: ScenarioCopyBaselinesAnswer;
  locale: string;
  /** Sends the marked ids to the create route; the caller owns the reflection result. */
  onCreate: (selection: readonly string[]) => void;
  onCancel: () => void;
};

/**
 * Put the dialog on the page and keep its marks in the DOM.
 *
 * The create itself belongs to the caller (`main.ts`'s scenario command), because Help's
 * answer to OK is the reflection: the same notice, the same register refresh and the same
 * refusal sentences the no-baseline path already uses must not be painted twice.
 *
 * The renderer returns a whole `<dialog>`, because a string is what the columns can be
 * asserted against without a browser. So the mount hosts that element rather than wrapping it:
 * a dialog put inside another dialog is `display: none` until it is itself opened, and the
 * operator would have met an empty box. The host carries the events (change and click both
 * bubble, and every repaint replaces the inner nodes) and closes the dialog it hosts.
 */
export function mountCopyBaselinesDialog(options: CopyBaselinesDialogOptions): void {
  dismissCopyBaselinesDialog();
  let draft = createCopyBaselinesDraft(options.answer);
  let notice: string | null = null;

  const host = document.createElement("div");
  host.dataset.copyBaselinesHost = "";
  document.body.append(host);

  const dialogOf = (): HTMLDialogElement | null =>
    host.querySelector<HTMLDialogElement>("dialog");

  const paint = (): void => {
    host.innerHTML = renderCopyBaselinesDialog(options.locale, draft, { notice });
    const dialog = dialogOf();
    if (!dialog) return;
    if (typeof dialog.showModal === "function") {
      dialog.showModal();
    } else {
      dialog.setAttribute("open", "");
    }
  };

  host.addEventListener("change", (event) => {
    const input = event.target as HTMLInputElement | null;
    const baselineId = input?.dataset?.copyBaseline;
    if (!baselineId) return;
    const before = draft;
    draft = toggleCopyBaseline(before, baselineId);
    // A blocked mark leaves the draft alone, so the dialog has to say why the box did not move:
    // the ceiling is documented on this column, and silence would read as a dead control.
    notice = draft === before && !isMarked(before, baselineId) && ceilingReached(before)
      ? ceilingNotice(options.locale, before.maxCopy ?? 0)
      : null;
    paint();
  });

  host.addEventListener("click", (event) => {
    const target = (event as MouseEvent).target as HTMLElement | null;
    const action = target?.dataset?.copyBaselinesAction;
    if (!action) return;
    if (action === "cancel") {
      const dialog = dialogOf();
      if (dialog && typeof dialog.close === "function" && dialog.open) dialog.close();
      host.remove();
      options.onCancel();
      return;
    }
    if (action === "ok") {
      options.onCreate(copyBaselinesSelection(draft));
    }
  });

  paint();
}

/** Close a dialog the caller created, used when the create answers or fails. */
export function dismissCopyBaselinesDialog(): void {
  document
    .querySelectorAll<HTMLElement>("[data-copy-baselines-host]")
    .forEach((element) => {
      const dialog = element.querySelector<HTMLDialogElement>("dialog");
      if (dialog && typeof dialog.close === "function" && dialog.open) dialog.close();
      element.remove();
    });
  document
    .querySelectorAll<HTMLElement>("[data-copy-baselines-dialog]")
    .forEach((element) => {
      const dialog = element as HTMLDialogElement;
      if (typeof dialog.close === "function" && dialog.open) dialog.close();
      element.remove();
    });
}
