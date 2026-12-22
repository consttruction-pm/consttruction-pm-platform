import { translateWorkspaceUiText } from "./workspace-localization.js";

/**
 * Projects register > Delete Project.
 *
 * Help v26 spends this command in one sentence: "Q. What happens to the reflection when I delete
 * the source project? A. The link is deleted from the source project field in the reflection"
 * (engineering-v26 pages.txt:15648-15649, printed footer "Page 24 of 61"). Chapter 12 names who may
 * issue it: "Delete Projects option … enable users to delete, cut, and paste projects within the EPS
 * node" (pages.txt:26363, printed "Page 34 of 49"), and the service behind the route refuses a
 * shared reference project outright.
 *
 * So the window says the two things the product actually guarantees and nothing else: the project
 * itself goes, its reflections survive as what-if projects with an empty Source Project field, and
 * there is no undo. It deliberately does not promise anything about the merge journal or about
 * other accounts' open sessions, because the route's answer is the only evidence here.
 *
 * The confirm is in-app rather than `window.confirm`: a register command whose answer can only be
 * observed by a human dismissing a browser-chrome box cannot be witnessed, and the rest of the
 * desktop surface (Copy Baselines, Merge, Comparisons) already keeps its confirmations in the DOM.
 */

export type ProjectDeleteDialogOptions = {
  locale: string;
  projectId: string;
  projectName: string;
  /** Fired once, for the Delete button. The caller owns the write and the repaint. */
  onConfirm: () => void;
  onClosed?: () => void;
};

function escapeHtml(value: string): string {
  return value
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

/** The window's own body, exported so the node suite can pin the sentences without a DOM. */
export function projectDeleteDialogMarkup(
  locale: string,
  projectId: string,
  projectName: string,
): string {
  const t = (en: string, fa: string) =>
    translateWorkspaceUiText(locale as never, en, fa);
  return [
    `<p data-project-delete-target="true"><strong>${escapeHtml(projectId)}</strong>`,
    projectName && projectName !== projectId
      ? ` — ${escapeHtml(projectName)}`
      : "",
    "</p>",
    `<p class="cp-project-delete-warning" data-project-delete-claim="removes">${escapeHtml(
      t(
        "Deleting removes this project from the register and cannot be undone.",
        "حذف، این پروژه را از دفتر حذف می‌کند و بازگرداندنی نیست.",
      ),
    )}</p>`,
    `<p class="cp-project-delete-note" data-project-delete-claim="reflections">${escapeHtml(
      t(
        "Its reflections stay as what-if projects, and their Source Project field reads empty.",
        "بازتاب‌های آن به‌عنوان پروژهٔ what-if می‌مانند و فیلد پروژهٔ مبدأشان خالی خوانده می‌شود.",
      ),
    )}</p>`,
    `<p class="cp-project-delete-note" data-project-delete-claim="read-only">${escapeHtml(
      t(
        "A shared reference project is read-only and is never deleted.",
        "پروژهٔ مرجع مشترک فقط‌خواندنی است و هرگز حذف نمی‌شود.",
      ),
    )}</p>`,
  ].join("");
}

export function projectDeleteDialogHeading(locale: string): string {
  return translateWorkspaceUiText(locale as never, "Delete Project", "حذف پروژه");
}

export function mountProjectDeleteDialog(options: ProjectDeleteDialogOptions): void {
  document
    .querySelectorAll<HTMLElement>("[data-project-delete-dialog]")
    .forEach((element) => element.remove());
  const dialog = document.createElement("dialog");
  dialog.className = "cp-desktop-dialog cp-project-delete-dialog cp-modal-register";
  dialog.setAttribute("data-project-delete-dialog", options.projectId);
  dialog.setAttribute("aria-label", projectDeleteDialogHeading(options.locale));
  const body = document.createElement("div");
  body.setAttribute("data-project-delete-body", "");
  body.innerHTML = projectDeleteDialogMarkup(
    options.locale,
    options.projectId,
    options.projectName,
  );
  const actions = document.createElement("div");
  actions.className = "cp-dialog-buttons";
  actions.innerHTML = `<button type="button" data-project-delete-action="cancel">${escapeHtml(
    translateWorkspaceUiText(options.locale as never, "Cancel", "انصراف"),
  )}</button><button type="button" class="cp-danger" data-project-delete-action="confirm">${escapeHtml(
    translateWorkspaceUiText(options.locale as never, "Delete", "حذف"),
  )}</button>`;
  dialog.append(body, actions);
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
    const target = (event.target as HTMLElement).closest<HTMLElement>("[data-project-delete-action]");
    if (!target) return;
    if (target.dataset.projectDeleteAction === "confirm") {
      // The window closes first: a write that is still in flight must not be interruptible by a
      // second click on the same button, and the register's own notice answers afterwards.
      close();
      options.onConfirm();
      return;
    }
    close();
  });
  dialog.addEventListener("close", () => {
    dialog.remove();
    options.onClosed?.();
  });
  if (typeof dialog.showModal === "function") dialog.showModal();
}
