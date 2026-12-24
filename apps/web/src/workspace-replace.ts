/**
 * Edit > Replace (Help v26 Ch.2).
 *
 * Help describes the command twice and both halves are load-bearing:
 *   - pages.txt:3030-3032 — "Replace — Replaces text found in search results with new text you
 *     specify", on the Find Toolbar, available in "All" windows.
 *   - pages.txt:5074-5076 — the same sentence against the chord `Ctrl+R` and the menu path
 *     `Edit > Replace`.
 *
 * "Found in search results" is what makes this a bulk write and not a cell edit: the rows it may
 * touch are the rows the surface's search already matched. The browser's search haystack is
 * `searchableText()` in `workspace-filter-sort.ts`, which lowercases `id`, `code`, `name`, `wbsId`
 * and every visible cell value, so Replace asks the same question of the fields the engine is
 * allowed to write — a case-insensitive `contains` — and writes with `replace_text`, the pair
 * `global_change_api.py` evaluates on the server.
 *
 * The window deliberately owns no matching logic of its own:
 *   - it never computes a row set (the engine's preview is the only answer to "which rows?"),
 *   - it never applies without the token its own preview returned, so a replace is always
 *     previewed, revision-checked and audited like a Global Change statement,
 *   - it offers only the fields the published catalogue says accept `contains` and `replace_text`,
 *     which is why the field list arrives from `/catalogue` instead of a constant here.
 *
 * `Ctrl+R` itself is reserved by the browser for reload; the shell declares that reason in the
 * shortcut catalogue (the same reservation `REASONS.browserReload` records for refresh), so the
 * working path is the Edit menu's access letter, exactly as Help's menu column states.
 */
import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import {
  GLOBAL_CHANGE_ENGINE_API_VERSION,
  applyRequestBody,
  type GlobalChangeApplyRequest,
  type GlobalChangeCatalogue,
  type GlobalChangePreview,
  type GlobalChangePreviewRequest,
} from "./global-change-api.js";
import { applyPreview, loadCatalogue, previewStatement } from "./global-change-api.js";
import type { WorkspaceLocale } from "./workspace-model.js";
import { getWorkspaceLocaleDirection, translateWorkspaceUiText } from "./workspace-localization.js";

/**
 * The refusals this window can realistically hit. Resolved lazily because the localized strings
 * below are the same table the dialog renders, and a module-level map would read them before the
 * const initializes.
 */
export function replaceErrorText(code: string, locale: WorkspaceLocale): string {
  if (code === "GLOBAL_CHANGE_REVISION_CONFLICT") return replaceText(locale, "revisionConflict");
  if (code === "GLOBAL_CHANGE_NO_MATCHES") return replaceText(locale, "noneMatched");
  if (code === "GLOBAL_CHANGE_FILTER_REQUIRED") return replaceText(locale, "blankFind");
  if (code === "GLOBAL_CHANGE_PREVIEW_FORBIDDEN") {
    return translateWorkspaceUiText(locale,
      "This preview belongs to another user or scope.",
      "این پیش‌نمایش به کاربر یا محدودهٔ دیگری تعلق دارد.");
  }
  return code;
}

/** The engine's own preview page bound; the window never asks for more than the server allows. */
export const REPLACE_PREVIEW_LIMIT = 100;

/** What the dialog holds while the user types: two strings and a field choice. */
export type ReplaceDraft = {
  find: string;
  replace: string;
  fields: string[];
};

/**
 * The text fields this engine can replace inside: a field must accept the `contains` filter and
 * the `replace_text` assignment, or the preview would refuse the plan the moment it was sent.
 * Order follows the catalogue so the dialog matches the register's own field order.
 */
export function replaceFieldOptions(catalogue: GlobalChangeCatalogue): string[] {
  return catalogue.fields
    .filter((field) =>
      field.kind === "text" &&
      field.filterable &&
      field.assignable &&
      field.filter_operators.includes("contains") &&
      field.assignment_operators.includes("replace_text"))
    .map((field) => field.name);
}

/** Why the dialog must not send a preview, or `null` when the draft is complete. */
export function replaceBlockReason(draft: ReplaceDraft): "blankFind" | "noFields" | null {
  if (!draft.find.trim()) return "blankFind";
  if (draft.fields.length === 0) return "noFields";
  return null;
}

/**
 * The one preview body the window ever sends. One `contains` condition per chosen field under
 * `match: "any"` reproduces "found in search results" across those fields, and one `replace_text`
 * assignment per field is what makes a row that matched on a *different* field a harmless no-op:
 * `replace_text` returns the cell unchanged when the needle is not in it.
 */
export function replacePreviewBody(
  draft: ReplaceDraft,
  projectRevision: number,
  previewLimit = REPLACE_PREVIEW_LIMIT,
): GlobalChangePreviewRequest {
  const find = draft.find.trim();
  return {
    contract_version: GLOBAL_CHANGE_ENGINE_API_VERSION,
    subject: "activities",
    filter: {
      match: "any",
      conditions: draft.fields.map((field) => ({ field, operator: "contains" as const, value: find })),
    },
    action: {
      kind: "assign",
      assignments: draft.fields.map((field) => ({
        field,
        operator: "replace_text" as const,
        // CB-66: the pair goes on `value`, which is where `assignmentDocument` (global-change-contract.ts:300-311)
        // has always put it and where the engine reads it. The previous shape carried `value: null`
        // with the pair in a sibling `replacement`, so the engine's `_validate_replacement` saw a
        // non-mapping and answered 400 GLOBAL_CHANGE_VALUE_INVALID for every Replace preview the
        // dialog sent - measured in the served preview on 2026-12-23, where the local run's
        // preview-server.log records "POST /api/projects/preview-rps-01/p6/global-changes/preview 400".
        value: { find, replace: draft.replace },
      })),
    },
    expected_revision: projectRevision,
    preview_limit: previewLimit,
  };
}

/** The apply half: the token this window's own preview handed back. */
export function replaceApplyBody(previewToken: string, idempotencyKey: string): GlobalChangeApplyRequest {
  return applyRequestBody(previewToken, idempotencyKey);
}

/** Strings the dialog renders, kept in one table so the two locales cannot drift apart. */
const REPLACE_TEXT = {
  title: { en: "Replace", fa: "جایگزینی" },
  find: { en: "Find what", fa: "متن مورد جست‌وجو" },
  replace: { en: "Replace with", fa: "جایگزینی با" },
  fields: { en: "Find in", fa: "جست‌وجو در" },
  preview: { en: "Preview", fa: "پیش‌نمایش" },
  apply: { en: "Replace All", fa: "جایگزینی همه" },
  cancel: { en: "Cancel", fa: "انصراف" },
  close: { en: "Close", fa: "بستن" },
  matched: { en: "rows match", fa: "ردیف مطابق" },
  changed: { en: "rows change", fa: "ردیف تغییر می‌کند" },
  unchanged: { en: "rows unchanged", fa: "ردیف بدون تغییر" },
  rows: { en: "Rows the preview matched", fa: "ردیف‌های یافته‌شده در پیش‌نمایش" },
  activity: { en: "Activity", fa: "فعالیت" },
  before: { en: "Before", fa: "پیش از" },
  after: { en: "After", fa: "پس از" },
  blankFind: {
    en: "Enter the text to find; Replace never rewrites every row.",
    fa: "متن مورد جست‌وجو را وارد کنید؛ جایگزینی هرگز همهٔ ردیف‌ها را بازنویسی نمی‌کند.",
  },
  noFields: { en: "Choose at least one field to search.", fa: "حداقل یک فیلد برای جست‌وجو انتخاب کنید." },
  noPreviewYet: {
    en: "Preview the change before replacing anything.",
    fa: "پیش از جایگزینی، تغییر را پیش‌نمایش کنید.",
  },
  noneMatched: {
    en: "No row in the project holds that text.",
    fa: "هیچ ردیفی در پروژه این متن را ندارد.",
  },
  truncated: {
    en: "More rows match than the preview lists; Replace All still covers all of them.",
    fa: "ردیف‌های بیشتری مطابق‌اند تا فهرست پیش‌نمایش؛ جایگزینی همه بازم همه را پوشش می‌دهد.",
  },
  applied: { en: "Replaced in", fa: "جایگزین‌شد در" },
  revisionConflict: {
    en: "The project changed after the preview; preview again.",
    fa: "پروژه پس از پیش‌نمایش تغییر کرد؛ دوباره پیش‌نمایش بگیرید.",
  },
} as const;

export type ReplaceTextKey = keyof typeof REPLACE_TEXT;

export function replaceText(locale: WorkspaceLocale, key: ReplaceTextKey): string {
  const entry = REPLACE_TEXT[key];
  return translateWorkspaceUiText(locale, entry.en, entry.fa);
}

function esc(value: string): string {
  return value.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

/** The form region: two text inputs and the catalogue-derived field checkboxes. */
export function replaceFormMarkup(
  draft: ReplaceDraft,
  fields: readonly string[],
  locale: WorkspaceLocale,
): string {
  const boxes = fields.map((field) => `
        <label class="cp-replace-field"><input type="checkbox" name="replaceField" value="${esc(field)}"${
    draft.fields.includes(field) ? " checked" : ""}> ${esc(field)}</label>`).join("");
  return `<div class="cp-replace-form">
      <label>${esc(replaceText(locale, "find"))}<input type="text" name="replaceFind" value="${esc(draft.find)}" autocomplete="off" spellcheck="false" maxlength="200"></label>
      <label>${esc(replaceText(locale, "replace"))}<input type="text" name="replaceWith" value="${esc(draft.replace)}" autocomplete="off" spellcheck="false" maxlength="200"></label>
      <fieldset class="cp-replace-fields"><legend>${esc(replaceText(locale, "fields"))}</legend>${boxes}
      </fieldset>
    </div>`;
}

/** The result region: counts the preview reported and the before/after rows it returned. */
export function replacePreviewMarkup(
  preview: GlobalChangePreview,
  locale: WorkspaceLocale,
): string {
  const rows = preview.rows.map((row) => `<tr data-replace-row="${esc(row.activity_id)}">
          <td>${esc(row.label)}</td>
          <td>${esc(Object.values(row.before).map((value) => value ?? "").join(" · "))}</td>
          <td>${esc(Object.values(row.after).map((value) => value ?? "").join(" · "))}</td>
        </tr>`).join("");
  const note = preview.matched_count === 0
    ? `<p class="cp-replace-note" data-replace-note="none">${esc(replaceText(locale, "noneMatched"))}</p>`
    : preview.truncated
      ? `<p class="cp-replace-note" data-replace-note="truncated">${esc(replaceText(locale, "truncated"))}</p>`
      : "";
  return `<div class="cp-replace-result">
      <p class="cp-replace-counts"><output data-replace-matched>${preview.matched_count}</output> ${esc(replaceText(locale, "matched"))},
        <output data-replace-changed>${preview.affected_count}</output> ${esc(replaceText(locale, "changed"))},
        <output data-replace-unchanged>${preview.unchanged_count}</output> ${esc(replaceText(locale, "unchanged"))}</p>${note}
      ${rows ? `<table class="cp-replace-rows"><thead><tr><th>${esc(replaceText(locale, "activity"))}</th><th>${esc(replaceText(locale, "before"))}</th><th>${esc(replaceText(locale, "after"))}</th></tr></thead><tbody>${rows}</tbody></table>` : ""}
    </div>`;
}

/** Why the dialog is showing a message instead of a result. */
export function replaceBlockMarkup(reason: "blankFind" | "noFields" | null, locale: WorkspaceLocale): string {
  if (reason === null) return "";
  return `<p class="cp-replace-error" data-replace-block="${reason}">${esc(replaceText(locale, reason))}</p>`;
}

/** The whole window body for one state. */
export function replaceDialogMarkup(input: {
  draft: ReplaceDraft;
  fields: readonly string[];
  locale: WorkspaceLocale;
  preview?: GlobalChangePreview | null;
  appliedCount?: number | null;
  block?: "blankFind" | "noFields" | null;
  notice?: string | null;
}): string {
  const { draft, fields, locale } = input;
  const applied = input.appliedCount !== null && input.appliedCount !== undefined
    ? `<p class="cp-replace-applied" data-replace-applied>${esc(replaceText(locale, "applied"))} <output>${input.appliedCount}</output></p>`
    : "";
  const notice = input.notice ? `<p class="cp-replace-error" data-replace-notice>${esc(input.notice)}</p>` : "";
  const result = input.preview
    ? replacePreviewMarkup(input.preview, locale)
    : `<p class="cp-replace-note" data-replace-note="awaiting">${esc(replaceText(locale, "noPreviewYet"))}</p>`;
  // Help names the window ("Replace", pages.txt:5074-5076), so the modal carries that name rather
  // than opening as an anonymous dialog.
  return `<h2 class="cp-replace-title" data-replace-title>${esc(replaceText(locale, "title"))}</h2>
    ${replaceFormMarkup(draft, fields, locale)}
    ${replaceBlockMarkup(input.block ?? null, locale)}${notice}${applied}${result}`;
}

export type WorkspaceReplaceOptions = Readonly<{
  transport: ApiTransport;
  context: ProjectContext;
  locale: WorkspaceLocale;
  /** The text the Find box holds when the command runs: Help's Replace starts from the search. */
  findText: string;
  canWrite: boolean;
  onClosed?: () => void;
}>;

type ReplaceSession = {
  draft: ReplaceDraft;
  fields: readonly string[];
  preview: GlobalChangePreview | null;
  appliedCount: number | null;
  block: "blankFind" | "noFields" | null;
  notice: string | null;
};

/**
 * Opens the modal Replace window. It reads the catalogue first because the field list and the
 * operators are the server's declaration, not this file's; a catalogue without the Replace
 * operators (an older engine) leaves the window with no field to offer rather than sending a plan
 * the engine would refuse.
 */
export function mountWorkspaceReplaceDialog(options: WorkspaceReplaceOptions): void {
  document.querySelectorAll<HTMLElement>("[data-replace-dialog]").forEach((element) => element.remove());
  const dialog = document.createElement("dialog");
  dialog.className = "cp-desktop-dialog cp-replace-dialog cp-modal-register";
  dialog.dataset.replaceDialog = "";
  dialog.setAttribute("dir", getWorkspaceLocaleDirection(options.locale));
  dialog.setAttribute("aria-label", replaceText(options.locale, "title"));
  const body = document.createElement("div");
  body.dataset.replaceHost = "";
  const footer = document.createElement("div");
  footer.className = "cp-dialog-buttons";
  dialog.append(body, footer);
  document.body.append(dialog);

  const session: ReplaceSession = {
    draft: { find: options.findText, replace: "", fields: [] },
    fields: [],
    preview: null,
    appliedCount: null,
    block: null,
    notice: null,
  };

  const close = (): void => {
    if (typeof dialog.close === "function" && dialog.open) {
      dialog.close();
      return;
    }
    dialog.remove();
    options.onClosed?.();
  };

  const render = (): void => {
    body.innerHTML = replaceDialogMarkup({
      draft: session.draft,
      fields: session.fields,
      locale: options.locale,
      preview: session.preview,
      appliedCount: session.appliedCount,
      block: session.block,
      notice: session.notice,
    });
    footer.innerHTML = `<button type="button" data-replace-action="preview">${esc(replaceText(options.locale, "preview"))}</button>
      <button type="button" data-replace-action="apply"${session.preview && session.preview.affected_count > 0 ? "" : " disabled"}>${esc(replaceText(options.locale, "apply"))}</button>
      <button type="button" data-replace-action="close">${esc(replaceText(options.locale, "close"))}</button>`;
    if (!options.canWrite) {
      footer.querySelectorAll<HTMLButtonElement>("button[data-replace-action]").forEach((button) => {
        if (button.dataset.replaceAction !== "close") button.disabled = true;
      });
    }
  };

  const readForm = (): void => {
    const find = body.querySelector<HTMLInputElement>('input[name="replaceFind"]');
    const replace = body.querySelector<HTMLInputElement>('input[name="replaceWith"]');
    const checked = [...body.querySelectorAll<HTMLInputElement>('input[name="replaceField"]:checked')].map((box) => box.value);
    session.draft = { find: find?.value ?? "", replace: replace?.value ?? "", fields: checked };
    session.block = replaceBlockReason(session.draft);
  };

  void loadCatalogue(options.transport, options.context).then((result) => {
    if (!result.ok) {
      session.notice = replaceErrorText(result.error.code, options.locale);
      render();
      return;
    }
    session.fields = replaceFieldOptions(result.data);
    if (session.fields.length > 0) session.draft.fields = [...session.fields];
    session.block = replaceBlockReason(session.draft);
    render();
  });

  body.addEventListener("input", (event) => {
    const target = event.target as HTMLElement;
    if (!target.matches('input[name="replaceFind"], input[name="replaceWith"], input[name="replaceField"]')) return;
    readForm();
    // Any edit invalidates the preview the way a changed statement does: the token belongs to the
    // plan that produced it, so Replace All must not stay reachable on a stale promise.
    session.preview = null;
    session.appliedCount = null;
    render();
  });

  dialog.addEventListener("click", async (event) => {
    const action = (event.target as HTMLElement).closest<HTMLElement>("[data-replace-action]")?.dataset.replaceAction;
    if (!action) return;
    if (action === "close") {
      close();
      return;
    }
    readForm();
    if (action === "preview") {
      if (session.block) {
        session.preview = null;
        render();
        return;
      }
      const result = await previewStatement(
        options.transport,
        options.context,
        replacePreviewBody(session.draft, options.context.revision),
      );
      session.preview = result.ok ? result.data : null;
      session.notice = result.ok ? null : replaceErrorText(result.error.code, options.locale);
      session.appliedCount = null;
      render();
      return;
    }
    if (action === "apply") {
      if (!session.preview) {
        session.notice = replaceText(options.locale, "noPreviewYet");
        render();
        return;
      }
      const result = await applyPreview(
        options.transport,
        options.context,
        replaceApplyBody(session.preview.preview_token, `replace-${Date.now()}`),
      );
      if (result.ok) {
        session.appliedCount = result.data.affected_count;
        session.preview = null;
        session.notice = null;
      } else {
        session.preview = null;
        session.notice = replaceErrorText(result.error.code, options.locale);
      }
      render();
      return;
    }
  });

  dialog.addEventListener("close", () => {
    dialog.remove();
    options.onClosed?.();
  });
  body.addEventListener("keydown", (event) => {
    if ((event as KeyboardEvent).key === "Escape") close();
  });
  render();
  if (typeof dialog.showModal === "function") dialog.showModal();
  else dialog.setAttribute("open", "");
}

/** Re-exported so the wiring layer imports one module for the whole Replace surface. */
export { GLOBAL_CHANGE_ENGINE_API_VERSION };
export type { ApiResult, GlobalChangePreview };
