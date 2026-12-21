/**
 * Baseline assignment, update, history and maintain dialogs.
 *
 * Help p.535: baselines are assigned to four roles (project, primary, secondary,
 * tertiary). The Assign dialog lets the user pick a baseline for each role, with
 * confirmation when replacing an existing assignment. The Update flow previews
 * the changes (added/updated/removed activities) before applying. The History
 * dialog shows the audit trail for each role.
 *
 * The Maintain Baselines dialog is Help's own two-click delete: "Select the baseline you want to
 * delete, click Delete, then click Yes." (ch. 4 printed p. 11 of 61; user guide printed p. 9 of 54).
 * It lists what the register stores — not what a role names — and carries Help's note on the row
 * where it applies, because an active baseline is undeletable rather than silently unassigned.
 */
import type { ApiTransport, ProjectContext } from "./client.js";
import {
  assignBaselineRole,
  baselineAssignInput,
  baselineActiveRole,
  baselineDeleteRefusal,
  deleteBaseline,
  loadBaselineRoleHistory,
  loadBaselineSummary,
  previewBaselineUpdate,
  applyBaselineUpdate,
  BASELINE_CURRENT_PROJECT_VALUE,
  BASELINE_CURRENT_SOURCE_ROLES,
  BASELINE_ROLES,
  BASELINE_SOURCE_LABELS,
  baselineSlotName,
  baselineSlotSubject,
  type BaselineDeleteReceipt,
  type BaselineRole,
  type BaselineSummary,
  type BaselineRoleHistory,
  type BaselineRoleHistoryEntry,
  type BaselineUpdatePreview,
  type BaselineUpdateApplyResult,
  type BaselineRoleAssignment,
} from "./baseline-maintain.js";
import type { BaselineRecord } from "./workspace-cost.js";
import { translateWorkspaceUiText } from "./workspace-localization.js";

export type BaselineAssignDialogState = {
  open: boolean;
  role: BaselineRole | null;
  selectedBaselineId: string;
  busy: boolean;
  error: string | null;
  success: boolean;
};

export type BaselineUpdateDialogState = {
  open: boolean;
  step: "select" | "preview" | "apply";
  sourceBaselineId: string;
  targetBaselineId: string;
  targetName: string;
  baselineType: string;
  addNewActivities: boolean;
  removeMissingActivities: boolean;
  preview: BaselineUpdatePreview | null;
  result: BaselineUpdateApplyResult | null;
  busy: boolean;
  error: string | null;
};

export type BaselineHistoryDialogState = {
  open: boolean;
  role: BaselineRole | null;
  history: BaselineRoleHistory | null;
  busy: boolean;
  error: string | null;
};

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

export function createBaselineAssignDialogState(): BaselineAssignDialogState {
  return {
    open: false,
    role: null,
    selectedBaselineId: "",
    busy: false,
    error: null,
    success: false,
  };
}

export function createBaselineUpdateDialogState(): BaselineUpdateDialogState {
  return {
    open: false,
    step: "select",
    sourceBaselineId: "",
    targetBaselineId: "",
    targetName: "",
    baselineType: "PRIMARY",
    addNewActivities: false,
    removeMissingActivities: false,
    preview: null,
    result: null,
    busy: false,
    error: null,
  };
}

export function createBaselineHistoryDialogState(): BaselineHistoryDialogState {
  return {
    open: false,
    role: null,
    history: null,
    busy: false,
    error: null,
  };
}

export function renderBaselineAssignDialog(
  locale: string,
  state: BaselineAssignDialogState,
  summary: BaselineSummary | null,
  baselines: readonly BaselineRecord[],
): string {
  if (!state.open) return "";
  const role = state.role;
  if (!role) return "";
  const roleLabel = (r: BaselineRole): string => {
    const labels: Record<BaselineRole, [string, string]> = {
      PROJECT: ["Project Baseline", "مبنای پروژه"],
      PRIMARY: ["Primary Baseline", "مبنای اصلی"],
      SECONDARY: ["Secondary Baseline", "مبنای فرعی"],
      TERTIARY: ["Tertiary Baseline", "مبنای سوم"],
    };
    const pair = labels[r];
    return t(locale, pair[0], pair[1]);
  };
  const assignment = summary?.roles[role] ?? null;
  const say = (pair: { en: string; fa: string }): string => t(locale, pair.en, pair.fa);
  // The live-project slot has no snapshot id to print, so the warning names the choice once instead of
  // stacking the register's em dash in front of it; a snapshot is named id first, exactly as the
  // summary table names it.
  const slotPhrase = assignment
    ? assignment.sourceKind === "CURRENT_PROJECT"
      ? say(BASELINE_SOURCE_LABELS.CURRENT_PROJECT)
      : `${say(baselineSlotSubject(assignment))} — ${say(baselineSlotName(assignment))}`
    : "";
  const replaceWarning = assignment
    ? `<p class="cp-baseline-warning" role="alert">${esc(t(locale, `This will replace the current ${roleLabel(role)}: ${slotPhrase}`, `این جایگزین ${roleLabel(role)} فعلی خواهد شد: ${slotPhrase}`))}</p>`
    : "";
  // Ch. 11 printed p. 11 of 31 offers the Project Baseline field two answers; the comparison roles
  // only ever take a stored baseline, so the second choice appears on the slot that documents it.
  const offersCurrentProject = BASELINE_CURRENT_SOURCE_ROLES.includes(role);
  const currentProjectOption = offersCurrentProject
    ? `<option value="${esc(BASELINE_CURRENT_PROJECT_VALUE)}" ${BASELINE_CURRENT_PROJECT_VALUE === state.selectedBaselineId ? "selected" : ""}>${esc(say(BASELINE_SOURCE_LABELS.CURRENT_PROJECT))}</option>`
    : "";
  const baselineOptions = baselines
    .map((b) => `<option value="${esc(b.baselineId)}" ${b.baselineId === state.selectedBaselineId ? "selected" : ""}>${esc(`${b.baselineId} — ${b.name}`)}</option>`)
    .join("");
  const errorBlock = state.error
    ? `<p class="cp-baseline-error" role="alert">${esc(t(locale, "Assignment failed", "انتساب ناموفق بود"))}: ${esc(state.error)}</p>`
    : "";
  const successBlock = state.success
    ? `<p class="cp-baseline-success" role="status">${esc(t(locale, "Baseline assigned successfully.", "مبنا با موفقیت انتساب یافت."))}</p>`
    : "";
  const title = t(locale, `Assign ${roleLabel(role)}`, `انتساب ${roleLabel(role)}`);
  const selectLabel = offersCurrentProject
    ? t(locale, "Select baseline, or the current project", "مبنا را انتخاب کنید، یا پروژهٔ فعلی را")
    : t(locale, "Select baseline", "انتخاب مبنا");
  const assignLabel = t(locale, "Assign", "انتساب");
  const cancelLabel = t(locale, "Cancel", "انصراف");
  const closeLabel = t(locale, "Close", "بستن");
  return `<dialog class="cp-desktop-dialog" data-baseline-dialog="assign" aria-labelledby="cp-baseline-assign-heading" ${state.open ? "open" : ""}>
    <h2 id="cp-baseline-assign-heading">${esc(title)}</h2>
    ${replaceWarning}
    <label class="cp-baseline-field">
      <span>${esc(selectLabel)}</span>
      <select data-baseline-assign-select ${state.busy ? "disabled" : ""}>
        <option value="">${esc(t(locale, "Select baseline…", "انتخاب مبنا…"))}</option>
        ${baselineOptions}
        ${currentProjectOption}
      </select>
    </label>
    ${errorBlock}
    ${successBlock}
    <form method="dialog" class="cp-baseline-footer">
      <button type="button" data-baseline-assign-action="cancel" ${state.busy ? "disabled" : ""}>${esc(cancelLabel)}</button>
      ${state.success
        ? `<button type="submit">${esc(closeLabel)}</button>`
        : `<button type="button" data-baseline-assign-action="assign" ${!state.selectedBaselineId || state.busy ? "disabled" : ""}>${esc(assignLabel)}</button>`}
    </form>
  </dialog>`;
}

export function renderBaselineUpdateDialog(
  locale: string,
  state: BaselineUpdateDialogState,
  baselines: readonly BaselineRecord[],
): string {
  if (!state.open) return "";
  const title = t(locale, "Update Baseline", "به‌روزرسانی مبنا");
  const errorBlock = state.error
    ? `<p class="cp-baseline-error" role="alert">${esc(state.error)}</p>`
    : "";
  let content = "";
  if (state.step === "select") {
    const sourceOptions = baselines
      .map((b) => `<option value="${esc(b.baselineId)}" ${b.baselineId === state.sourceBaselineId ? "selected" : ""}>${esc(`${b.baselineId} — ${b.name}`)}</option>`)
      .join("");
    const targetOptions = baselines
      .map((b) => `<option value="${esc(b.baselineId)}" ${b.baselineId === state.targetBaselineId ? "selected" : ""}>${esc(`${b.baselineId} — ${b.name}`)}</option>`)
      .join("");
    const types = ["PRIMARY", "SECONDARY", "TERTIARY", "USER_SELECTED"];
    const typeOptions = types
      .map((type) => `<option value="${type}" ${type === state.baselineType ? "selected" : ""}>${esc(type)}</option>`)
      .join("");
    content = `<div class="cp-baseline-update-select">
      <label><span>${esc(t(locale, "Source baseline", "مبنای مبدأ"))}</span>
        <select data-baseline-update-source ${state.busy ? "disabled" : ""}>${sourceOptions}</select>
      </label>
      <label><span>${esc(t(locale, "Target baseline", "مبنای مقصد"))}</span>
        <select data-baseline-update-target ${state.busy ? "disabled" : ""}>
          <option value="">${esc(t(locale, "Create new…", "ایجاد جدید…"))}</option>
          ${targetOptions}
        </select>
      </label>
      ${state.targetBaselineId === "" ? `<label><span>${esc(t(locale, "New baseline name", "نام مبنای جدید"))}</span>
        <input type="text" data-baseline-update-name value="${esc(state.targetName)}" ${state.busy ? "disabled" : ""}>
      </label>
      <label><span>${esc(t(locale, "Baseline type", "نوع مبنا"))}</span>
        <select data-baseline-update-type ${state.busy ? "disabled" : ""}>${typeOptions}</select>
      </label>` : ""}
      <label><input type="checkbox" data-baseline-update-add-new ${state.addNewActivities ? "checked" : ""} ${state.busy ? "disabled" : ""}> ${esc(t(locale, "Add new activities", "افزودن فعالیت‌های جدید"))}</label>
      <label><input type="checkbox" data-baseline-update-remove-missing ${state.removeMissingActivities ? "checked" : ""} ${state.busy ? "disabled" : ""}> ${esc(t(locale, "Remove missing activities", "حذف فعالیت‌های حذف‌شده"))}</label>
    </div>`;
  } else if (state.step === "preview" && state.preview) {
    const preview = state.preview;
    content = `<div class="cp-baseline-update-preview">
      <h3>${esc(t(locale, "Preview changes", "پیش‌نمایش تغییرات"))}</h3>
      <ul>
        <li>${esc(t(locale, `Added: ${preview.addedActivityIds.length} activities`, `افزوده: ${preview.addedActivityIds.length} فعالیت`))}</li>
        <li>${esc(t(locale, `Updated: ${preview.updatedActivityIds.length} activities`, `به‌روزرسانی: ${preview.updatedActivityIds.length} فعالیت`))}</li>
        <li>${esc(t(locale, `Removed: ${preview.removedActivityIds.length} activities`, `حذف‌شده: ${preview.removedActivityIds.length} فعالیت`))}</li>
        <li>${esc(t(locale, `Unchanged: ${preview.unchangedActivityIds.length} activities`, `بدون تغییر: ${preview.unchangedActivityIds.length} فعالیت`))}</li>
      </ul>
    </div>`;
  } else if (state.step === "apply" && state.result) {
    const result = state.result;
    content = `<div class="cp-baseline-update-result">
      <h3>${esc(t(locale, "Baseline updated", "مبنا به‌روزرسانی شد"))}</h3>
      <p>${esc(t(locale, `New baseline: ${result.baseline.baselineId} — ${result.baseline.name}`, `مبنای جدید: ${result.baseline.baselineId} — ${result.baseline.name}`))}</p>
      <ul>
        <li>${esc(t(locale, `Added: ${result.addedActivityIds.length}`, `افزوده: ${result.addedActivityIds.length}`))}</li>
        <li>${esc(t(locale, `Updated: ${result.updatedActivityIds.length}`, `به‌روزرسانی: ${result.updatedActivityIds.length}`))}</li>
        <li>${esc(t(locale, `Removed: ${result.removedActivityIds.length}`, `حذف‌شده: ${result.removedActivityIds.length}`))}</li>
      </ul>
    </div>`;
  }
  const backLabel = t(locale, "Back", "بازگشت");
  const nextLabel = t(locale, "Next", "بعدی");
  const applyLabel = t(locale, "Apply", "اعمال");
  const closeLabel = t(locale, "Close", "بستن");
  const cancelButton = state.step === "select"
    ? `<button type="button" data-baseline-update-action="cancel" ${state.busy ? "disabled" : ""}>${esc(t(locale, "Cancel", "انصراف"))}</button>`
    : `<button type="button" data-baseline-update-action="back" ${state.busy ? "disabled" : ""}>${esc(backLabel)}</button>`;
  const actionButton = state.step === "select"
    ? `<button type="button" data-baseline-update-action="preview" ${!state.sourceBaselineId || state.busy ? "disabled" : ""}>${esc(nextLabel)}</button>`
    : state.step === "preview"
      ? `<button type="button" data-baseline-update-action="apply" ${state.busy ? "disabled" : ""}>${esc(applyLabel)}</button>`
      : `<button type="submit">${esc(closeLabel)}</button>`;
  return `<dialog class="cp-desktop-dialog" data-baseline-dialog="update" aria-labelledby="cp-baseline-update-heading" ${state.open ? "open" : ""}>
    <h2 id="cp-baseline-update-heading">${esc(title)}</h2>
    ${content}
    ${errorBlock}
    <form method="dialog" class="cp-baseline-footer">
      ${cancelButton}
      ${actionButton}
    </form>
  </dialog>`;
}

export function renderBaselineHistoryDialog(
  locale: string,
  state: BaselineHistoryDialogState,
): string {
  if (!state.open) return "";
  const role = state.role;
  if (!role) return "";
  const roleLabel = (r: BaselineRole): string => {
    const labels: Record<BaselineRole, [string, string]> = {
      PROJECT: ["Project Baseline", "مبنای پروژه"],
      PRIMARY: ["Primary Baseline", "مبنای اصلی"],
      SECONDARY: ["Secondary Baseline", "مبنای فرعی"],
      TERTIARY: ["Tertiary Baseline", "مبنای سوم"],
    };
    const pair = labels[r];
    return t(locale, pair[0], pair[1]);
  };
  const title = t(locale, `${roleLabel(role)} History`, `تاریخچه ${roleLabel(role)}`);
  const loadingBlock = state.busy
    ? `<p class="cp-baseline-loading">${esc(t(locale, "Loading history…", "در حال بارگذاری تاریخچه…"))}</p>`
    : "";
  const errorBlock = state.error
    ? `<p class="cp-baseline-error" role="alert">${esc(t(locale, "Failed to load history", "بارگذاری تاریخچه ناموفق بود"))}: ${esc(state.error)}</p>`
    : "";
  let historyContent = "";
  if (state.history && !state.busy) {
    if (state.history.history.length === 0) {
      historyContent = `<p class="cp-baseline-empty">${esc(t(locale, "No assignment history for this role.", "هیچ تاریخچه انتسابی برای این نقش وجود ندارد."))}</p>`;
    } else {
      const say = (pair: { en: string; fa: string }): string => t(locale, pair.en, pair.fa);
      // The history row states the slot it wrote, and the register stores no verb
      // (`P6BaselineRoleAssignment.to_payload`): what the answer can say is whether anything was
      // there before, which is the difference Help draws between assigning and replacing.
      const subjectOf = (entry: BaselineRoleHistoryEntry): string =>
        entry.sourceKind === "CURRENT_PROJECT"
          ? say(BASELINE_SOURCE_LABELS.CURRENT_PROJECT)
          : entry.baselineId ?? "—";
      const previousOf = (entry: BaselineRoleHistoryEntry): string =>
        entry.previousSourceKind === "CURRENT_PROJECT"
          ? say(BASELINE_SOURCE_LABELS.CURRENT_PROJECT)
          : entry.previousBaselineId ?? "—";
      const actionOf = (entry: BaselineRoleHistoryEntry): string =>
        entry.action ??
        (entry.previousBaselineId === null && entry.previousSourceKind === null
          ? t(locale, "Assigned", "انتساب")
          : t(locale, "Reassigned", "جایگزینی مبنا"));
      const rows = state.history.history
        .map((entry) => `<tr>
          <td>${esc(subjectOf(entry))}</td>
          <td>${esc(actionOf(entry))}</td>
          <td>${esc(previousOf(entry))}</td>
          <td>${esc(entry.assignedBy)}</td>
          <td>${esc(entry.assignedAt)}</td>
        </tr>`)
        .join("");
      historyContent = `<div class="cp-register-table-wrap"><table>
        <thead><tr>
          <th>${esc(t(locale, "Baseline ID", "شناسه مبنا"))}</th>
          <th>${esc(t(locale, "Action", "عمل"))}</th>
          <th>${esc(t(locale, "Previous", "قبلی"))}</th>
          <th>${esc(t(locale, "Assigned By", "انتساب‌دهنده"))}</th>
          <th>${esc(t(locale, "Assigned At", "زمان انتساب"))}</th>
        </tr></thead>
        <tbody>${rows}</tbody>
      </table></div>`;
    }
  }
  const closeLabel = t(locale, "Close", "بستن");
  return `<dialog class="cp-desktop-dialog" data-baseline-dialog="history" aria-labelledby="cp-baseline-history-heading" ${state.open ? "open" : ""}>
    <h2 id="cp-baseline-history-heading">${esc(title)}</h2>
    ${loadingBlock}
    ${errorBlock}
    ${historyContent}
    <form method="dialog" class="cp-baseline-footer">
      <button type="submit">${esc(closeLabel)}</button>
    </form>
  </dialog>`;
}

export async function handleBaselineAssignAction(
  transport: ApiTransport,
  context: ProjectContext,
  state: BaselineAssignDialogState,
  summary: BaselineSummary | null,
  action: string,
  baselineId?: string,
): Promise<BaselineAssignDialogState> {
  if (action === "cancel") {
    return { ...state, open: false, role: null, selectedBaselineId: "", error: null, success: false };
  }
  if (action === "assign") {
    if (!state.role || !baselineId || !summary) return state;
    const expectedRevision = summary.scope.projectRevision;
    const existing = summary.roles[state.role];
    const replace = existing !== null;
    const next: BaselineAssignDialogState = { ...state, busy: true, error: null, success: false };
    // The sentinel is the field's second answer, so it becomes a source kind here instead of a
    // baseline id; every other value is the snapshot the operator named.
    const result = await assignBaselineRole(
      transport,
      context,
      baselineAssignInput(state.role, baselineId, expectedRevision, replace)
    );
    if (!result.ok) {
      return { ...next, busy: false, error: result.error.code };
    }
    return { ...next, busy: false, success: true };
  }
  return state;
}

export async function handleBaselineUpdateAction(
  transport: ApiTransport,
  context: ProjectContext,
  state: BaselineUpdateDialogState,
  action: string,
  updates?: Partial<BaselineUpdateDialogState>,
): Promise<BaselineUpdateDialogState> {
  if (action === "cancel") {
    return { ...createBaselineUpdateDialogState() };
  }
  if (action === "back") {
    if (state.step === "preview") {
      return { ...state, step: "select", preview: null, error: null };
    }
    if (state.step === "apply") {
      return { ...state, step: "preview", result: null, error: null };
    }
    return state;
  }
  if (action === "update-fields") {
    return { ...state, ...updates };
  }
  if (action === "preview") {
    if (!state.sourceBaselineId) return state;
    const next: BaselineUpdateDialogState = { ...state, busy: true, error: null };
    const result = await previewBaselineUpdate(transport, context, {
      sourceBaselineId: state.sourceBaselineId,
      targetBaselineId: state.targetBaselineId || state.sourceBaselineId,
      expectedRevision: context.revision,
      selection: {
        addNewActivities: state.addNewActivities,
        removeMissingActivities: state.removeMissingActivities,
      },
    });
    if (!result.ok) {
      return { ...next, busy: false, error: result.error.code };
    }
    return { ...next, busy: false, step: "preview", preview: result.data };
  }
  if (action === "apply") {
    if (!state.sourceBaselineId || !state.preview) return state;
    const next: BaselineUpdateDialogState = { ...state, busy: true, error: null };
    const result = await applyBaselineUpdate(transport, context, {
      sourceBaselineId: state.sourceBaselineId,
      targetBaselineId: state.targetBaselineId || state.sourceBaselineId,
      targetName: state.targetName || `Updated ${state.sourceBaselineId}`,
      baselineType: state.baselineType,
      expectedRevision: context.revision,
      selection: {
        addNewActivities: state.addNewActivities,
        removeMissingActivities: state.removeMissingActivities,
      },
    });
    if (!result.ok) {
      return { ...next, busy: false, error: result.error.code };
    }
    return { ...next, busy: false, step: "apply", result: result.data };
  }
  return state;
}

export async function handleBaselineHistoryLoad(
  transport: ApiTransport,
  context: ProjectContext,
  state: BaselineHistoryDialogState,
  role: BaselineRole,
): Promise<BaselineHistoryDialogState> {
  const next: BaselineHistoryDialogState = { ...state, open: true, role, busy: true, error: null, history: null };
  const result = await loadBaselineRoleHistory(transport, context, role);
  if (!result.ok) {
    return { ...next, busy: false, error: result.error.code };
  }
  return { ...next, busy: false, history: result.data };
}

/**
 * Project > Maintain Baselines, in the two steps Help writes: the stored list with a Delete button,
 * then the Yes/No answer. `pending` is the row whose Delete was clicked, so the confirmation names
 * the snapshot it will remove instead of a selection the operator may have changed meanwhile.
 */
export type BaselineMaintainDialogState = {
  open: boolean;
  step: "list" | "confirm";
  pending: string;
  /** The snapshot a refusal speaks about, kept after `pending` is cleared so the error names it. */
  failed: string;
  busy: boolean;
  error: string | null;
  receipt: BaselineDeleteReceipt | null;
};

export function createBaselineMaintainDialogState(): BaselineMaintainDialogState {
  return { open: false, step: "list", pending: "", failed: "", busy: false, error: null, receipt: null };
}

/** The English half of Help's refusal sentence, kept next to the row it explains. */
export const BASELINE_ACTIVE_NOTE: Record<BaselineRole, { en: string; fa: string }> = {
  PROJECT: { en: "", fa: "" },
  PRIMARY: {
    en: "You cannot delete an active baseline: this baseline is the Primary Baseline.",
    fa: "نمی‌توانید مبنای فعال را حذف کنید؛ این مبنا مبنای اصلی پروژه است.",
  },
  SECONDARY: {
    en: "You cannot delete an active baseline: this baseline is the Secondary Baseline.",
    fa: "نمی‌توانید مبنای فعال را حذف کنید؛ این مبنا مبنای فرعی پروژه است.",
  },
  TERTIARY: {
    en: "You cannot delete an active baseline: this baseline is the Tertiary Baseline.",
    fa: "نمی‌توانید مبنای فعال را حذف کنید؛ این مبنا مبنای سوم پروژه است.",
  },
};

/**
 * The fourth field's own sentence. Help's note does not call the Project Baseline "active", and the
 * server does not either — it refuses under ``BASELINE_PROJECT_SLOT_IN_USE`` because the assignment
 * row's foreign key is what stands in the way, and the operator's next click is Assign, not Delete.
 */
export const BASELINE_PROJECT_SLOT_NOTE: { en: string; fa: string } = {
  en: "This baseline is the Project Baseline. Assign another source to that field before deleting it.",
  fa: "این مبنا مبنای پروژه است. پیش از حذف آن، منبع دیگری را در آن فیلد انتساب دهید.",
};

export function renderBaselineMaintainDialog(
  locale: string,
  state: BaselineMaintainDialogState,
  baselines: readonly BaselineRecord[],
  summary: BaselineSummary | null,
): string {
  if (!state.open) return "";
  const say = (pair: { en: string; fa: string }): string => t(locale, pair.en, pair.fa);
  const title = t(locale, "Maintain Baselines", "نگهداری مبناها");
  const typeLabel = t(locale, "Type", "نوع");
  const createdLabel = t(locale, "Created", "زمان ایجاد");
  const nameHeader = t(locale, "Name", "نام");
  const idHeader = t(locale, "Baseline ID", "شناسه مبنا");
  const actionsHeader = t(locale, "Actions", "عملیات");
  const deleteLabel = t(locale, "Delete", "حذف");
  const activeLabel = t(locale, "Active", "فعال");
  const closingLabel = t(locale, "Close", "بستن");
  const rows = baselines
    .map((baseline) => {
      const role = baselineActiveRole(baseline.baselineId, summary);
      const refusal = baselineDeleteRefusal(baseline.baselineId, summary);
      // Help makes an assigned baseline undeletable rather than quietly unassigning it, so the row
      // states which slot blocks the command and offers no button that could only fail.
      const note = role
        ? say(BASELINE_ACTIVE_NOTE[role])
        : refusal === "BASELINE_PROJECT_SLOT_IN_USE"
          ? say(BASELINE_PROJECT_SLOT_NOTE)
          : "";
      const token = role
        ? activeLabel
        : t(locale, "Project Baseline", "مبنای پروژه");
      const actions = refusal
        ? `<td><span class="cp-muted" data-baseline-undeletable="${esc(refusal)}">${esc(token)}</span>${
            note ? `<p class="cp-baseline-warning" role="note">${esc(note)}</p>` : ""
          }</td>`
        : `<td><button type="button" data-baseline-maintain-action="delete" data-baseline-id="${esc(baseline.baselineId)}" ${state.busy ? "disabled" : ""}>${esc(deleteLabel)}</button></td>`;
      return `<tr data-baseline-row="${esc(baseline.baselineId)}">
        <td><strong>${esc(baseline.baselineId)}</strong></td>
        <td>${esc(baseline.name)}</td>
        <td>${esc(baseline.baselineType)}</td>
        <td>${esc(baseline.createdAt)}</td>
        ${actions}
      </tr>`;
    })
    .join("");
  const empty = `<p class="cp-baseline-empty">${esc(t(locale, "No baselines are stored for this project.", "هیچ مبنایی برای این پروژه ذخیره نشده است."))}</p>`;
  const list = baselines.length
    ? `<div class="cp-register-table-wrap"><table>
        <thead><tr>
          <th>${esc(idHeader)}</th>
          <th>${esc(nameHeader)}</th>
          <th>${esc(typeLabel)}</th>
          <th>${esc(createdLabel)}</th>
          <th>${esc(actionsHeader)}</th>
        </tr></thead>
        <tbody>${rows}</tbody>
      </table></div>`
    : empty;
  const pending = state.pending
    ? baselines.find((baseline) => baseline.baselineId === state.pending) ?? null
    : null;
  // The confirm step is Help's "then click Yes", phrased with the snapshot the operator selected.
  const confirm = pending
    ? `<p class="cp-baseline-warning" role="alert">${esc(t(
        locale,
        `Delete the baseline ${pending.baselineId} — ${pending.name}?`,
        `مبنا ${pending.baselineId} — ${pending.name} حذف شود؟`
      ))}</p>
      <div class="cp-baseline-confirm-actions">
        <button type="button" data-baseline-maintain-action="yes" ${state.busy ? "disabled" : ""}>${esc(t(locale, "Yes", "بله"))}</button>
        <button type="button" data-baseline-maintain-action="no" ${state.busy ? "disabled" : ""}>${esc(t(locale, "No", "خیر"))}</button>
      </div>`
    : "";
  const errorBlock = state.error
    ? `<p class="cp-baseline-error" role="alert">${esc(
        deleteFailureCopy(locale, state.error, state.failed || pending?.baselineId || state.pending)
      )}</p>`
    : "";
  const successBlock = state.receipt
    ? `<p class="cp-baseline-success" role="status">${esc(t(
        locale,
        `Baseline ${state.receipt.baselineId} deleted; ${state.receipt.activitiesDeleted} baseline activity windows and ${state.receipt.rollupRowsCleared} project-baseline rows were removed with it.`,
        `مبنای ${state.receipt.baselineId} حذف شد؛ ${state.receipt.activitiesDeleted} بازهٔ فعالیت مبنا و ${state.receipt.rollupRowsCleared} سطر فهرست مبنای پروژه هم با آن حذف شدند.`
      ))}</p>`
    : "";
  return `<dialog class="cp-desktop-dialog" data-baseline-dialog="maintain" aria-labelledby="cp-baseline-maintain-heading" ${state.open ? "open" : ""}>
    <h2 id="cp-baseline-maintain-heading">${esc(title)}</h2>
    ${state.step === "confirm" ? confirm : list}
    ${errorBlock}
    ${successBlock}
    <form method="dialog" class="cp-baseline-footer">
      <button type="submit">${esc(closingLabel)}</button>
    </form>
  </dialog>`;
}

/**
 * The refusal as the operator reads it. The codes are the route's own, so an active baseline answers
 * the same sentence whether the register knew it beforehand or the server refused the click.
 */
export function deleteFailureCopy(locale: string, code: string, baselineId: string): string {
  if (code.startsWith("BASELINE_ACTIVE_CANNOT_DELETE:")) {
    const role = code.slice("BASELINE_ACTIVE_CANNOT_DELETE:".length) as BaselineRole;
    const note = BASELINE_ACTIVE_NOTE[role];
    if (note && note.en) return t(locale, note.en, note.fa);
    return t(locale, "You cannot delete an active baseline.", "نمی‌توانید مبنای فعال را حذف کنید.");
  }
  if (code === "BASELINE_PROJECT_SLOT_IN_USE") {
    return t(locale, BASELINE_PROJECT_SLOT_NOTE.en, BASELINE_PROJECT_SLOT_NOTE.fa);
  }
  if (code === "BASELINE_NOT_FOUND") {
    return t(
      locale,
      `The baseline ${baselineId} is no longer stored; refresh the register.`,
      `مبنای ${baselineId} دیگر ذخیره نشده است؛ فهرست را به‌روز کنید.`
    );
  }
  if (code === "BASELINE_DELETE_STALE_REVISION") {
    return t(
      locale,
      "The project changed since this register was read. Refresh and try again.",
      "پروژه پس از خواندن این فهرست تغییر کرده است. به‌روزرسانی کنید و دوباره امتحان نمایید."
    );
  }
  return t(locale, "Baseline delete failed", "حذف مبنا ناموفق بود") + ` (${code})`;
}

export async function handleBaselineMaintainAction(
  transport: ApiTransport,
  context: ProjectContext,
  state: BaselineMaintainDialogState,
  summary: BaselineSummary | null,
  action: string,
  baselineId?: string,
): Promise<BaselineMaintainDialogState> {
  if (action === "open") {
    return { ...createBaselineMaintainDialogState(), open: true };
  }
  if (action === "close" || action === "cancel") {
    return createBaselineMaintainDialogState();
  }
  if (action === "no") {
    // Help's "No" dismisses the confirmation only; the register stays open on its list.
    return { ...state, step: "list", pending: "", failed: "", error: null, busy: false };
  }
  if (action === "delete") {
    if (!baselineId) return state;
    return { ...state, step: "confirm", pending: baselineId, failed: "", error: null, receipt: null };
  }
  if (action === "yes") {
    if (!state.pending) return state;
    const next: BaselineMaintainDialogState = { ...state, busy: true, error: null };
    const result = await deleteBaseline(transport, context, {
      baselineId: state.pending,
      expectedRevision: context.revision,
      summary,
    });
    if (!result.ok) {
      // Back to the list, because the row that was refused is the row the operator needs to see:
      // `failed` keeps the snapshot's own id in the sentence after `pending` is cleared.
      return { ...next, busy: false, step: "list", pending: "", failed: state.pending, error: result.error.code };
    }
    return { ...next, busy: false, step: "list", pending: "", failed: "", receipt: result.data };
  }
  return state;
}
