import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";
import assert from "node:assert/strict";

const css = readFileSync(
  join(dirname(fileURLToPath(import.meta.url)), "../styles.css"),
  "utf8",
);

test("CUBI UI layout system registers typography and sizing tokens", () => {
  for (const token of [
    "--cubi-ui-base",
    "--cubi-ui-small",
    "--cubi-ui-label",
    "--cubi-ui-control-height",
    "--cubi-ui-touch-height",
    "--cubi-ui-header-height",
    "--cubi-ui-menu-height",
    "--cubi-ui-page-max",
    "--cubi-ui-table-font-size",
    "--cubi-ui-table-head-size",
  ]) {
    assert.ok(css.includes(token + ":"), token);
  }
});

test("workspace layout gives full-width treatment to auxiliary control surfaces", () => {
  for (const selector of [
    ".cp-main > .cp-smart-guide",
    ".cp-main > .cp-control-summary",
    ".cp-main > .cp-site-logs",
    ".cp-main > .cp-field-ops",
    ".cp-main > .cp-field-assurance",
    ".cp-main > .cp-change-claim",
    ".cp-main > .cp-procurement",
  ]) {
    assert.ok(css.includes(selector), selector);
  }
  assert.ok(css.includes("grid-column: 1 / -1"));
});

test("workspace chart surfaces use the dedicated UI contract", () => {
  assert.ok(css.includes("--cubi-ui-chart-min-height"));
  assert.ok(css.includes("--cubi-ui-chart-height"));
  assert.ok(css.includes(".cp-chart {"));
  assert.ok(css.includes(".cp-chart > svg"));
  assert.ok(css.includes(".cp-chart-scroll {"));
  assert.ok(css.includes("@media print"));
  assert.ok(css.includes("55mm"));
});

test("marketing dashboard chart keeps its local geometry", () => {
  const marketingChartIndex = css.indexOf(".cubi-chart {");
  assert.ok(marketingChartIndex >= 0);
  const marketingChartCss = css.slice(marketingChartIndex, marketingChartIndex + 180);
  assert.ok(marketingChartCss.includes("height:180px"));
  assert.ok(css.includes(".cubi-chart { grid-column:1/-1; height:130px; }"));
  assert.ok(!css.includes(".cubi-chart,\n.cp-chart {"));
});

test("workspace status bar stays above sticky primary navigation", () => {
  assert.ok(css.includes("position: sticky"));
  assert.ok(css.includes("z-index: 30"));
  assert.ok(css.includes("top: 52px"));
  assert.ok(css.includes("white-space: nowrap"));
  assert.ok(css.includes("overflow: hidden"));
});

test("tablet sticky menu does not overlap the 52px status bar", () => {
  const tabletStart = css.indexOf("@media (max-width: 1023px)");
  const mobileStart = css.indexOf("@media (max-width: 760px)");
  assert.ok(tabletStart >= 0 && mobileStart > tabletStart);
  const tabletCss = css.slice(tabletStart, mobileStart);
  assert.ok(!tabletCss.includes(".cp-menu { top: 48px; }"));
});

test("workspace responsive rules prevent menu wrap and cramped columns", () => {
  assert.ok(css.includes("flex-wrap: nowrap"));
  assert.ok(css.includes("overflow-x: auto"));
  assert.ok(css.includes("@media (max-width: 1023px)"));
  assert.ok(css.includes("@media (max-width: 760px)"));
});

test("print layout is explicitly sized for A4 landscape project controls output", () => {
  const printIndex = css.indexOf("@media print");
  assert.ok(printIndex >= 0);
  const printCss = css.slice(printIndex);
  assert.ok(printCss.includes("size: A4 landscape"));
  assert.ok(printCss.includes("table {"));
  assert.ok(printCss.includes("min-width: 0"));
  assert.ok(printCss.includes(".cp-gantt-board"));
  assert.ok(printCss.includes("overflow: visible"));
});

test("the preview banner reservation is a screen rule, so the print box hugs its content", () => {
  // CB-30's S14 judges the Footer tab's single-sheet band on the printed sheet it lands on. The band
  // is in the flow, so it hangs from the shell box; when this reservation beat
  // `@media print { .cp-p6 { height: auto; } }` on specificity and pinned the box at viewport height,
  // the box's content painted onto the next sheet while the band was laid out at the box's edge and
  // printed on the first one. The reservation keeps the screen bars clear of the banner and must not
  // survive into print.
  const selector = "body:has(#cubi-preview-banner) .cp-p6";
  assert.equal(css.split(selector).length - 1, 1, "the .cp-p6 banner reservation must appear exactly once");
  assert.match(
    css,
    /@media screen \{\s*body:has\(#cubi-preview-banner\) \.cp-p6 \{\s*height: calc\(100vh - 46px\);\s*\}\s*\}/,
  );
  // The print block owns the box now and has to release it.
  assert.match(css, /@media print \{[^]*?\.cp-p6 \{ height: auto; overflow: visible; \}/);
});
