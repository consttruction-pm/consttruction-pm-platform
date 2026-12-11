/**
 * Report Runner dialog tests (K098-K101).
 *
 * Verifies the Report Runner dialog renders correctly and handles report execution.
 */
import { describe, it } from "node:test";
import assert from "node:assert";
import { renderReportRunner, ReportRunnerController } from "./workspace-report-runner.js";

describe("Report Runner dialog (K098-K101)", () => {
  it("renders the dialog structure", () => {
    const html = renderReportRunner({
      transport: {} as any,
      context: { project_id: "test-project" } as any,
      locale: "en",
    });

    assert(html.includes('role="dialog"'));
    assert(html.includes("Reports"));
    assert(html.includes("report-runner-select"));
    assert(html.includes("report-runner-run"));
    assert(html.includes("report-runner-refresh"));
  });

  it("renders with Persian locale", () => {
    const html = renderReportRunner({
      transport: {} as any,
      context: { project_id: "test-project" } as any,
      locale: "fa",
    });

    assert(html.includes("گزارش‌ها"));
    assert(html.includes("اجرا"));
    assert(html.includes("بازآوری"));
  });

  it("creates controller instance", () => {
    const controller = new ReportRunnerController({
      transport: {} as any,
      context: { project_id: "test-project" } as any,
      locale: "en",
    });

    assert(controller);
    assert(controller instanceof ReportRunnerController);
  });
});
