import type { ApiTransport, ProjectContext } from "./client.js";
import {
  launchNotice,
  resolveExternalApplicationLaunch,
  type ExternalApplicationLaunch,
  type ExternalApplicationScope,
  type LaunchSelection,
} from "./workspace-external-applications.js";

/**
 * The Tools > Launching External Applications window (Help v26 Ch. 11, matrix row 113).
 *
 * Help describes what the menu item is made of, not what this deployment does with it: "<Application>
 * Required. The path and name of the .exe file to be opened." (23046-23047) and "<Working_Dir>
 * Required. The working directory of the application to be called." (23094-23096) are workstation
 * filesystem statements, and owner decision D1 keeps
 * the workstation out of this build. So the window is the resolved command line plus the server's own
 * `execution: "not_performed"` — the seven Help tags as the dictionary stored them, with the tokens
 * the server actually answered for, the credentials it withheld, and the placeholders it left alone.
 *
 * Nothing here composes its own wording about a run. `launchNotice` is the only sentence, and
 * `resolveExternalApplicationLaunch` refuses a payload that claims otherwise, so a row can be shown
 * as prepared or refused, never as started.
 */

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

export type LaunchSelectionFacts = {
  /** The shell's own tab strip; an empty list is the honest "nothing else is open". */
  openProjectIds: readonly string[];
  selectedProjectId: string;
  /** Only a baseline this session actually selected; never a guessed one. */
  selectedBaselineId?: string;
  /** Help's $PROJECT_CODES: the shell declares the codes it can see, the server substitutes them. */
  projectCodes?: readonly string[];
  locale: string;
};

/**
 * The selection sent to `/menu` and `/resolve`.
 *
 * `language` follows the workspace locale because Help's $LANGUAGE is the operator's interface
 * language, and `country` is left unset rather than invented — the server's own default stands.
 */
export function externalApplicationLaunchSelection(facts: LaunchSelectionFacts): LaunchSelection {
  return {
    openProjects: facts.openProjectIds,
    selectedProject: facts.selectedProjectId,
    selectedBaseline: facts.selectedBaselineId ?? "",
    projectCodes: facts.projectCodes ?? [],
    language: facts.locale,
  };
}

function row(labelEn: string, labelFa: string, locale: string, value: string): string {
  return `<tr><th scope="row">${escapeHtml(text(locale, labelEn, labelFa))}</th><td>${value}</td></tr>`;
}

/** A token list renders as the names only: the server never returns a value it withheld. */
function tokenList(values: readonly string[]): string {
  if (!values.length) return escapeHtml("—");
  return values.map((token) => `<code>${escapeHtml(token)}</code>`).join(" ");
}

/**
 * The resolved state: Help's tags as stored, the line the server produced, and the three lists that
 * say what happened to each placeholder.
 */
export function launchWindowMarkup(launch: ExternalApplicationLaunch, locale: string): string {
  const scopeLabel = launch.scope === "project"
    ? text(locale, "This project", "این پروژه")
    : text(locale, "Global dictionary", "فرهنگ سراسری");
  return `<table class="cp-external-application-facts">
    ${row("Application", "برنامه", locale, `<code>${escapeHtml(launch.application)}</code>`)}
    ${row("Working directory", "پوشهٔ کاری", locale, `<code>${escapeHtml(launch.workingDir)}</code>`)}
    ${row("Parameters as stored", "پارامترها همان‌طور که ذخیره شده", locale, `<code>${escapeHtml(launch.parameters || "—")}</code>`)}
    ${row("Command line", "خط فرمان", locale, `<code class="cp-external-application-cmd">${escapeHtml(launch.resolvedParameters)}</code>`)}
    ${row("Substituted", "جای‌گذاری‌شده", locale, tokenList(Object.keys(launch.substituted)))}
    ${row("Credentials withheld", "رمزهای ارسال‌نشده", locale, tokenList(launch.withheld))}
    ${row("Left unresolved", "بی‌پاسخ مانده", locale, tokenList(launch.unresolved))}
    ${row("Dictionary entry", "ورای فرهنگ", locale, `<code>${escapeHtml(launch.entryName)}</code> · ${escapeHtml(scopeLabel)} · ${escapeHtml(text(locale, `revision ${launch.revision}`, `ویرایش ${launch.revision}`))}`)}
  </table>
  <p class="cp-external-application-notice" data-external-application-notice="resolved">${escapeHtml(launchNotice(launch, locale))}</p>`;
}

/** A refused read stays a refused read: the code is shown, not rewritten as an empty command line. */
export function launchFailureMarkup(code: string, locale: string): string {
  return `<p class="cp-external-application-notice" data-external-application-notice="failed">${escapeHtml(
    text(
      locale,
      `The server did not prepare this command line: ${code}`,
      `سرور این خط فرمان را آماده نکرد: ${code}`,
    ),
  )}</p>`;
}

export type LaunchDialogOptions = {
  transport: ApiTransport;
  context: ProjectContext;
  locale: string;
  /** The dictionary identity only; every field shown comes back from the server. */
  entry: { entryName: string; scope: ExternalApplicationScope };
  selection: LaunchSelection;
  onClosed?: () => void;
};

/**
 * Open the window for one Tools row and resolve it through the server.
 *
 * The frame follows the other body-appended v26 windows: `.cp-modal-register` keeps the shared
 * cascade reachable, and the read is the same `/resolve` a privileged account would reach by hand,
 * so the window cannot show a line the server did not produce.
 */
export function mountWorkspaceExternalApplicationLaunchDialog(
  options: LaunchDialogOptions,
): void {
  document
    .querySelectorAll<HTMLElement>("[data-external-application-dialog]")
    .forEach((element) => element.remove());
  const dialog = document.createElement("dialog");
  dialog.className = "cp-desktop-dialog cp-external-application-dialog cp-modal-register";
  dialog.dataset.externalApplicationDialog = "";
  dialog.setAttribute("aria-labelledby", "cp-external-application-heading");
  const heading = document.createElement("h2");
  heading.setAttribute("id", "cp-external-application-heading");
  heading.textContent = `${text(options.locale, "Launching External Applications", "راه‌اندازی برنامه‌های بیرونی")} — ${options.entry.entryName}`;
  const body = document.createElement("div");
  body.dataset.externalApplicationBody = "";
  body.innerHTML = `<p class="cp-external-application-notice" data-external-application-notice="loading">${escapeHtml(
    text(options.locale, "Reading the dictionary entry…", "خواندن ورای فرهنگ…"),
  )}</p>`;
  const actions = document.createElement("div");
  actions.className = "cp-dialog-buttons";
  actions.innerHTML = `<button type="button" data-external-application-action="close">${escapeHtml(
    text(options.locale, "Close", "بستن"),
  )}</button>`;
  dialog.append(heading, body, actions);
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
    if ((event.target as HTMLElement).closest("[data-external-application-action='close']")) close();
  });
  dialog.addEventListener("close", () => {
    dialog.remove();
    options.onClosed?.();
  });
  const paint = (markup: string): void => {
    body.innerHTML = markup;
  };
  if (typeof dialog.showModal === "function") dialog.showModal();
  void resolveExternalApplicationLaunch(
    options.transport,
    options.context,
    options.entry.scope,
    options.entry.entryName,
    options.selection,
  ).then((result) => {
    // The row may have been closed while the read was in flight; painting into a detached dialog
    // would keep an answered command line off-screen and look like a hang.
    if (!dialog.isConnected) return;
    paint(result.ok
      ? launchWindowMarkup(result.data, options.locale)
      : launchFailureMarkup(result.error.code, options.locale));
  });
}
