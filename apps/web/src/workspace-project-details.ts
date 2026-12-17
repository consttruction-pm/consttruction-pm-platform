/**
 * Project Details for the Tracking window.
 *
 * Help v26 p.638: "Use the Project Details dialog box to view general
 * information about the selected project. To display the Project Details
 * dialog box from the Tracking window, select a project, right-click, then
 * click Project Details." The reference dialog has General (p.596), Status
 * (p.689), Proj Codes (p.636) and Summary (p.692) tabs.
 *
 * The tracking read model only stores the project identity, the published
 * schedule provenance and the summarized schedule facts, so this dialog shows
 * General and Status with those stored values. Proj Codes, the Summary tab's
 * summarization/baseline fields, the Responsible Manager and the project Web
 * site URL are not part of the read model; the dialog says so instead of
 * printing empty controls.
 */
import type { ContextMenuItem } from "./workspace-context-menu.js";

export const PROJECT_DETAILS_TABS = ["general", "status"] as const;

export type ProjectDetailsTab = (typeof PROJECT_DETAILS_TABS)[number];

export type ProjectDetailsSummary = {
  activityCount: number;
  notStartedCount: number;
  inProgressCount: number;
  completedCount: number;
  criticalCount: number;
  projectFinish: string | null;
  meanPercentComplete: string | null;
  meanPercentBasis: string;
  diagnosticCount: number;
};

/** The subset of the tracking read that the dialog can show verbatim. */
export type ProjectDetailsData = {
  projectId: string;
  tenantId: string;
  projectRevision: number;
  calculationRunIdentity: string | null;
  scheduleProjection: string;
  authoritative: boolean;
  summary: ProjectDetailsSummary;
};

function text(locale: string, en: string, fa: string): string {
  return locale.split("-")[0] === "fa" ? fa : en;
}

function esc(value: string): string {
  return value
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

export function projectDetailsMenuItems(locale: string): ContextMenuItem[] {
  return [{
    command: "project-details",
    label: text(locale, "Project Details…", "جزئیات پروژه…"),
    icon: "details",
  }];
}

function tabLabel(tab: ProjectDetailsTab, locale: string): string {
  switch (tab) {
    case "general":
      return text(locale, "General", "عمومی");
    case "status":
      return text(locale, "Status", "وضعیت");
  }
}

function field(key: string, label: string, value: string): string {
  return `<div class="cp-project-details-field" data-project-details-field="${key}"><dt>${esc(label)}</dt><dd>${value}</dd></div>`;
}

function dashless(value: string | null): string {
  return value === null || value.trim() === "" ? "—" : esc(value);
}

function renderGeneral(data: ProjectDetailsData, locale: string): string {
  const rows = [
    field("project-id", text(locale, "Project ID", "شناسه پروژه"), esc(data.projectId)),
    field("revision", text(locale, "Revision", "نسخه"), String(data.projectRevision)),
    field("tenant", text(locale, "Tenant", "مستأجر"), esc(data.tenantId)),
    field(
      "calculation-run",
      text(locale, "Calculation run", "اجرای محاسبه"),
      data.calculationRunIdentity ? `<code>${esc(data.calculationRunIdentity)}</code>` : "—",
    ),
    field(
      "schedule-projection",
      text(locale, "Schedule projection", "تصویر زمان‌بندی"),
      `<code>${esc(data.scheduleProjection)}</code>`,
    ),
    field(
      "authoritative",
      text(locale, "Authoritative", "مرجع"),
      data.authoritative ? text(locale, "Yes", "بله") : text(locale, "No", "خیر"),
    ),
  ];
  return `<dl class="cp-project-details-grid">${rows.join("")}</dl><p class="cp-project-details-note">${esc(
    text(
      locale,
      "Project name, responsible manager, Web site URL and project codes are not stored in the tracking read model.",
      "نام پروژه، مدیر مسئول، نشانی وب‌سایت و کدهای پروژه در مدل خواندن رهگیری ذخیره نشده‌اند.",
    ),
  )}</p>`;
}

function renderStatus(data: ProjectDetailsData, locale: string): string {
  const s = data.summary;
  const rows = [
    field("project-finish", text(locale, "Project finish", "پایان پروژه"), dashless(s.projectFinish)),
    field("activities", text(locale, "Activities", "فعالیت‌ها"), String(s.activityCount)),
    field("not-started", text(locale, "Not started", "شروع‌نشده"), String(s.notStartedCount)),
    field("in-progress", text(locale, "In progress", "در جریان"), String(s.inProgressCount)),
    field("completed", text(locale, "Completed", "تکمیل‌شده"), String(s.completedCount)),
    field("critical", text(locale, "Critical", "بحرانی"), String(s.criticalCount)),
    field(
      "mean-percent",
      text(locale, "Mean % complete", "% میانگین تکمیل"),
      dashless(s.meanPercentComplete),
    ),
    field("diagnostics", text(locale, "Diagnostics", "عیب‌یابی‌ها"), String(s.diagnosticCount)),
  ];
  return `<dl class="cp-project-details-grid">${rows.join("")}</dl><p class="cp-project-details-note">${esc(
    text(
      locale,
      `Percent values use ${s.meanPercentBasis}; every count and date is a stored published schedule fact.`,
      `درصدها بر پایهٔ ${s.meanPercentBasis} محاسبه می‌شوند؛ هر شمارش و تاریخ، واقعیت ذخیره‌شدهٔ زمان‌بندی منتشرشده است.`,
    ),
  )}</p><p class="cp-project-details-note">${esc(
    text(
      locale,
      "Data Date, actual start/finish, Must Finish By and anticipated dates are not stored in the tracking read model.",
      "تاریخ داده، شروع/پایان واقعی، «باید تا» و تاریخ‌های پیش‌بینی‌شده در مدل خواندن رهگیری ذخیره نشده‌اند.",
    ),
  )}</p>`;
}

export type ProjectDetailsBodyInput = {
  data: ProjectDetailsData;
  locale: string;
  tab?: ProjectDetailsTab;
};

export function renderProjectDetailsBody(input: ProjectDetailsBodyInput): string {
  const tab = input.tab ?? "general";
  const tabs = PROJECT_DETAILS_TABS
    .map(
      (entry) =>
        `<button type="button" role="tab" data-project-details-tab="${entry}" aria-selected="${entry === tab}">${esc(tabLabel(entry, input.locale))}</button>`,
    )
    .join("");
  const panels = PROJECT_DETAILS_TABS
    .map((entry) => {
      const body = entry === "general" ? renderGeneral(input.data, input.locale) : renderStatus(input.data, input.locale);
      return `<section data-project-details-panel="${entry}" role="tabpanel"${entry === tab ? "" : " hidden"}>${body}</section>`;
    })
    .join("");
  return `<div class="cp-project-details-tabs" role="tablist" aria-label="${esc(
    text(input.locale, "Project details sections", "بخش‌های جزئیات پروژه"),
  )}">${tabs}</div>${panels}`;
}

export function renderProjectDetailsDialog(input: ProjectDetailsBodyInput): string {
  const title = text(input.locale, "Project Details", "جزئیات پروژه");
  return `<dialog class="cp-project-details" data-project-details-dialog data-project-id="${esc(input.data.projectId)}" aria-label="${esc(title)}">
    <header class="cp-project-details-head"><strong>${esc(title)} — ${esc(input.data.projectId)}</strong>
      <button type="button" class="cp-project-details-close" data-project-details-cancel aria-label="${esc(
        text(input.locale, "Close", "بستن"),
      )}">×</button>
    </header>
    <div data-project-details-body>${renderProjectDetailsBody(input)}</div>
    <footer class="cp-project-details-foot">
      <button type="button" data-project-details-cancel>${esc(text(input.locale, "Close", "بستن"))}</button>
    </footer>
  </dialog>`;
}

/**
 * Opens the read-only details dialog over the tracking surface. There is no
 * draft and no OK: every value is a stored fact, so closing is the only exit.
 */
export function openProjectDetailsDialog(input: {
  host: HTMLElement;
  locale: string;
  data: ProjectDetailsData;
}): void {
  input.host.querySelectorAll<HTMLElement>("[data-project-details-dialog]").forEach((element) => element.remove());
  const template = document.createElement("template");
  template.innerHTML = renderProjectDetailsDialog({ data: input.data, locale: input.locale }).trim();
  const dialog = template.content.firstElementChild as HTMLDialogElement | null;
  if (!dialog) return;
  input.host.appendChild(dialog);
  const body = dialog.querySelector<HTMLElement>("[data-project-details-body]");
  const close = (): void => {
    dialog.remove();
  };
  body?.querySelectorAll<HTMLElement>("[data-project-details-tab]").forEach((button) => {
    button.addEventListener("click", () => {
      const tab = button.dataset.projectDetailsTab as ProjectDetailsTab;
      body.querySelectorAll<HTMLElement>("[data-project-details-tab]").forEach((other) => {
        other.setAttribute("aria-selected", String(other === button));
      });
      body.querySelectorAll<HTMLElement>("[data-project-details-panel]").forEach((panel) => {
        panel.hidden = panel.dataset.projectDetailsPanel !== tab;
      });
    });
  });
  dialog.querySelectorAll("[data-project-details-cancel]").forEach((button) => {
    button.addEventListener("click", close);
  });
  dialog.addEventListener("close", () => dialog.remove());
  dialog.addEventListener("cancel", () => dialog.remove());
  dialog.showModal();
}
