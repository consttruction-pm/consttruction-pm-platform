/**
 * Layout Manager dialog (K104).
 *
 * Displays a list of layout definitions and allows the user to manage them:
 * New, Open, Save As, Delete, Import, Export. Help v26 pages.txt:2583-2595.
 */
import type { ApiTransport, ProjectContext } from "./client.js";
import type { LayoutDefinition } from "./p6-field-layout-foundation.js";
import type { LayoutCatalogEntry, StoredLayoutScope } from "./workspace-layout-selector.js";
import { loadLayoutCatalog, layoutCatalogEntries, layoutDisplayName } from "./workspace-layout-selector.js";
import { translateWorkspaceUiText } from "./workspace-localization.js";

export type LayoutManagerOptions = {
  transport: ApiTransport;
  context: ProjectContext;
  locale: string;
};

type LayoutManagerState = {
  layouts: LayoutCatalogEntry[];
  selectedLayoutId: string | null;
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

export function renderLayoutManager(options: LayoutManagerOptions): string {
  const { locale } = options;
  const title = t(locale, "Activity Layouts", "چیدمان‌های فعالیت");
  const newLabel = t(locale, "New", "جدید");
  const openLabel = t(locale, "Open", "باز کردن");
  const saveAsLabel = t(locale, "Save As", "ذخیره به نام");
  const deleteLabel = t(locale, "Delete", "حذف");
  const importLabel = t(locale, "Import", "وارد کردن");
  const exportLabel = t(locale, "Export", "صادر کردن");
  const noLayouts = t(locale, "No layouts defined", "هیچ چیدمانی تعریف نشده است");
  const selectLayout = t(locale, "Select a layout", "چیدمانی انتخاب کنید");

  return `
    <div class="layout-manager-dialog" role="dialog" aria-label="${escapeHtml(title)}">
      <h2>${escapeHtml(title)}</h2>
      <div class="layout-manager-content">
        <div class="layout-list-panel">
          <h3>${escapeHtml(t(locale, "Available Layouts", "چیدمان‌های موجود"))}</h3>
          <select id="layout-manager-select" aria-label="${escapeHtml(selectLayout)}">
            <option value="">${escapeHtml(selectLayout)}</option>
          </select>
          <div class="layout-manager-actions">
            <button id="layout-manager-new">${escapeHtml(newLabel)}</button>
            <button id="layout-manager-open" disabled>${escapeHtml(openLabel)}</button>
            <button id="layout-manager-save-as" disabled>${escapeHtml(saveAsLabel)}</button>
            <button id="layout-manager-delete" disabled>${escapeHtml(deleteLabel)}</button>
          </div>
          <div class="layout-manager-io">
            <button id="layout-manager-import">${escapeHtml(importLabel)}</button>
            <button id="layout-manager-export" disabled>${escapeHtml(exportLabel)}</button>
          </div>
        </div>
      </div>
    </div>
  `;
}

export class LayoutManagerController {
  private state: LayoutManagerState = {
    layouts: [],
    selectedLayoutId: null,
    error: null,
  };

  constructor(private options: LayoutManagerOptions) {}

  async initialize(): Promise<void> {
    await this.loadLayouts();
    this.bindEvents();
  }

  private async loadLayouts(): Promise<void> {
    try {
      const catalog = await loadLayoutCatalog(
        this.options.transport,
        this.options.context,
        "activity",
      );
      this.state.layouts = layoutCatalogEntries(catalog, this.options.locale);
      this.renderLayoutList();
    } catch (error) {
      this.state.error = error instanceof Error ? error.message : "UNKNOWN_ERROR";
    }
  }

  private renderLayoutList(): void {
    const select = document.getElementById("layout-manager-select") as HTMLSelectElement;
    if (!select) return;

    const { locale } = this.options;
    select.innerHTML = `<option value="">${escapeHtml(t(locale, "Select a layout", "چیدمانی انتخاب کنید"))}</option>`;
    for (const entry of this.state.layouts) {
      const option = document.createElement("option");
      option.value = `${entry.scope}:${entry.layout.view_id}`;
      option.textContent = `${entry.name} (${entry.scope})`;
      select.appendChild(option);
    }
  }

  private bindEvents(): void {
    const select = document.getElementById("layout-manager-select") as HTMLSelectElement;
    const openButton = document.getElementById("layout-manager-open") as HTMLButtonElement;
    const saveAsButton = document.getElementById("layout-manager-save-as") as HTMLButtonElement;
    const deleteButton = document.getElementById("layout-manager-delete") as HTMLButtonElement;
    const exportButton = document.getElementById("layout-manager-export") as HTMLButtonElement;

    if (select) {
      select.addEventListener("change", () => {
        this.state.selectedLayoutId = select.value || null;
        const hasSelection = !!this.state.selectedLayoutId;
        if (openButton) openButton.disabled = !hasSelection;
        if (saveAsButton) saveAsButton.disabled = !hasSelection;
        if (deleteButton) deleteButton.disabled = !hasSelection;
        if (exportButton) exportButton.disabled = !hasSelection;
      });
    }

    // Button handlers would be implemented here for full functionality
    // For now, this is a scaffold
  }
}
