/**
 * Report Runner dialog.
 *
 * Displays a list of report definitions and allows the user to run them,
 * viewing the results in a table. K098-K101: Reports > Report Wizard / Reports / Report Groups.
 */
import type { ApiTransport, ProjectContext } from "./client.js";
import type { ReportDefinition, ReportRun, ReportList } from "./workspace-reports.js";
import { loadReports, runReport } from "./workspace-reports.js";
import { translateWorkspaceUiText } from "./workspace-localization.js";

export type ReportRunnerOptions = {
  transport: ApiTransport;
  context: ProjectContext;
  locale: string;
};

type ReportRunnerState = {
  reports: ReportDefinition[];
  selectedReportId: string | null;
  lastRun: ReportRun | null;
  running: boolean;
  error: string | null;
};

function t(locale: string, en: string, fa: string): string {
  return translateWorkspaceUiText(locale, en, fa);
}

function escapeHtml(value: string): string {
  return value
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

export function renderReportRunner(options: ReportRunnerOptions): string {
  const { locale } = options;
  const title = t(locale, "Reports", "گزارش‌ها");
  const runLabel = t(locale, "Run", "اجرا");
  const refreshLabel = t(locale, "Refresh", "بازآوری");
  const noReports = t(locale, "No reports defined", "هیچ گزارشی تعریف نشده است");
  const selectReport = t(locale, "Select a report to run", "گزارشی برای اجرا انتخاب کنید");
  const runningLabel = t(locale, "Running...", "در حال اجرا...");
  const rowsLabel = t(locale, "Rows", "ردیف‌ها");
  const generatedLabel = t(locale, "Generated", "تولید شده");

  return `
    <div class="report-runner-dialog" role="dialog" aria-label="${title}">
      <h2>${title}</h2>
      <div class="report-runner-content">
        <div class="report-list-panel">
          <h3>${t(locale, "Available Reports", "گزارش‌های موجود")}</h3>
          <select id="report-runner-select" aria-label="${selectReport}">
            <option value="">${selectReport}</option>
          </select>
          <div class="report-runner-actions">
            <button id="report-runner-run" disabled>${runLabel}</button>
            <button id="report-runner-refresh">${refreshLabel}</button>
          </div>
        </div>
        <div class="report-results-panel">
          <h3>${t(locale, "Results", "نتایج")}</h3>
          <div id="report-runner-results">
            <p class="placeholder">${noReports}</p>
          </div>
        </div>
      </div>
    </div>
  `;
}

export class ReportRunnerController {
  private state: ReportRunnerState = {
    reports: [],
    selectedReportId: null,
    lastRun: null,
    running: false,
    error: null,
  };

  constructor(private options: ReportRunnerOptions) {}

  async initialize(): Promise<void> {
    await this.loadReports();
    this.bindEvents();
  }

  private async loadReports(): Promise<void> {
    try {
      const result = await loadReports(
        this.options.transport,
        this.options.context,
        { subject: "", search: "" },
      );
      if (result.ok) {
        this.state.reports = result.data.reports;
        this.renderReportList();
      } else {
        this.state.error = result.error.code;
      }
    } catch (error) {
      this.state.error = error instanceof Error ? error.message : "UNKNOWN_ERROR";
    }
  }

  private renderReportList(): void {
    const select = document.getElementById("report-runner-select") as HTMLSelectElement;
    if (!select) return;

    select.innerHTML = `<option value="">${t(this.options.locale, "Select a report to run", "گزارشی برای اجرا انتخاب کنید")}</option>`;
    for (const report of this.state.reports) {
      const option = document.createElement("option");
      option.value = report.reportId;
      option.textContent = report.name;
      select.appendChild(option);
    }
  }

  private bindEvents(): void {
    const select = document.getElementById("report-runner-select") as HTMLSelectElement;
    const runButton = document.getElementById("report-runner-run") as HTMLButtonElement;
    const refreshButton = document.getElementById("report-runner-refresh") as HTMLButtonElement;

    if (select) {
      select.addEventListener("change", () => {
        this.state.selectedReportId = select.value || null;
        if (runButton) {
          runButton.disabled = !this.state.selectedReportId;
        }
      });
    }

    if (runButton) {
      runButton.addEventListener("click", () => this.runSelectedReport());
    }

    if (refreshButton) {
      refreshButton.addEventListener("click", () => this.loadReports());
    }
  }

  private async runSelectedReport(): Promise<void> {
    if (!this.state.selectedReportId) return;

    this.state.running = true;
    this.state.error = null;
    this.renderRunningState();

    try {
      const result = await runReport(
        this.options.transport,
        this.options.context,
        this.state.selectedReportId,
      );

      if (result.ok) {
        this.state.lastRun = result.data;
        this.renderResults();
      } else {
        this.state.error = result.error.code;
        this.renderError();
      }
    } catch (error) {
      this.state.error = error instanceof Error ? error.message : "UNKNOWN_ERROR";
      this.renderError();
    } finally {
      this.state.running = false;
    }
  }

  private renderRunningState(): void {
    const resultsDiv = document.getElementById("report-runner-results");
    if (!resultsDiv) return;
    resultsDiv.innerHTML = `<p class="running">${t(this.options.locale, "Running report...", "در حال اجرای گزارش...")}</p>`;
  }

  private renderResults(): void {
    const resultsDiv = document.getElementById("report-runner-results");
    if (!resultsDiv || !this.state.lastRun) return;

    const { columns, rows, rowCount, generatedAt } = this.state.lastRun;
    const generatedDate = new Date(generatedAt).toLocaleString(this.options.locale);

    let html = `
      <div class="report-summary">
        <p><strong>${escapeHtml(t(this.options.locale, "Rows", "ردیف‌ها"))}:</strong> ${rowCount}</p>
        <p><strong>${escapeHtml(t(this.options.locale, "Generated", "تولید شده"))}:</strong> ${escapeHtml(generatedDate)}</p>
      </div>
    `;

    if (rows.length === 0) {
      html += `<p class="no-data">${escapeHtml(t(this.options.locale, "No data", "بدون داده"))}</p>`;
    } else {
      html += `<table class="report-results-table"><thead><tr>`;
      for (const col of columns) {
        html += `<th>${escapeHtml(col)}</th>`;
      }
      html += `</tr></thead><tbody>`;
      for (const row of rows) {
        html += `<tr>`;
        for (const col of columns) {
          const value = row[col];
          const displayValue = value == null ? "" : String(value);
          html += `<td>${escapeHtml(displayValue)}</td>`;
        }
        html += `</tr>`;
      }
      html += `</tbody></table>`;
    }

    resultsDiv.innerHTML = html;
  }

  private renderError(): void {
    const resultsDiv = document.getElementById("report-runner-results");
    if (!resultsDiv) return;
    resultsDiv.innerHTML = `<p class="error">${t(this.options.locale, "Error", "خطا")}: ${this.state.error}</p>`;
  }
}
