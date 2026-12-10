/**
 * Layout Manager dialog tests (K104).
 *
 * Verifies the Layout Manager dialog renders correctly.
 */
import { describe, it } from "node:test";
import assert from "node:assert";
import { renderLayoutManager, LayoutManagerController } from "./workspace-layout-manager.js";

describe("Layout Manager dialog (K104)", () => {
  it("renders the dialog structure", () => {
    const html = renderLayoutManager({
      transport: {} as any,
      context: { project_id: "test-project" } as any,
      locale: "en",
    });

    assert(html.includes('role="dialog"'));
    assert(html.includes("Activity Layouts"));
    assert(html.includes("layout-manager-select"));
    assert(html.includes("layout-manager-new"));
    assert(html.includes("layout-manager-open"));
    assert(html.includes("layout-manager-save-as"));
    assert(html.includes("layout-manager-delete"));
    assert(html.includes("layout-manager-import"));
    assert(html.includes("layout-manager-export"));
  });

  it("renders with Persian locale", () => {
    const html = renderLayoutManager({
      transport: {} as any,
      context: { project_id: "test-project" } as any,
      locale: "fa",
    });

    assert(html.includes("چیدمان‌های فعالیت"));
    assert(html.includes("جدید"));
    assert(html.includes("باز کردن"));
    assert(html.includes("حذف"));
  });

  it("creates controller instance", () => {
    const controller = new LayoutManagerController({
      transport: {} as any,
      context: { project_id: "test-project" } as any,
      locale: "en",
    });

    assert(controller);
    assert(controller instanceof LayoutManagerController);
  });
});
