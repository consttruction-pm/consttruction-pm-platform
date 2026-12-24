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

test("the Options tab's print choices ride on DOM stamps and styles.css is the whole print effect", () => {
  // CB-31. Help's Options tab (`pages.txt:33649-33682`) steers what prints; the mechanism is
  // render-time stamps plus these rules, never injected CSS - pageSetupCss stays byte-identical and
  // the downloaded report, whose generated DOM never carries these stamps, is untouched by design.
  // These assertions pin the stamp vocabulary at the seam: workspace-view.ts emits exactly these
  // attribute names, and a rename on either side must fail here rather than silently print wrong.
  const block = css.slice(css.indexOf("CB-31 — File > Page Setup, Options tab"));
  assert.ok(block.length > 100, "the CB-31 Options print block must exist in styles.css");
  // "Mark to include … on the printed layout" (`:33661-33677`): a cleared pane leaves the flow.
  assert.match(
    block,
    /@media print \{[^]*?\[data-print-include="off"\] \{ display: none !important; \}/,
  );
  // Grid Lines (`:33663`): the dotted Gantt grid and sight lines go, the table's rules turn
  // transparent - the bars and the text stay put.
  assert.match(
    block,
    /@media print \{[^]*?#workspace\[data-cubi-print-grid="off"\] \.cp-gantt-grid,\s*#workspace\[data-cubi-print-grid="off"\] \.cp-gantt-sight-lines \{ display: none !important; \}/,
  );
  for (const rule of [
    /#workspace\[data-cubi-print-grid="off"\] #cp-activity-grid thead th \{[^}]*?border-bottom-color: transparent;[^}]*?border-inline-end-color: transparent;[^}]*?\}/s,
    /#workspace\[data-cubi-print-grid="off"\] #cp-activity-grid tbody td \{[^}]*?border-bottom-color: transparent;[^}]*?border-inline-end-color: transparent;[^}]*?\}/s,
  ]) {
    assert.match(block, rule, "grid-off must clear the table's cell rules to transparent");
  }
  // "Break Page Every Group: Mark to start a new page each time the group changes" (`:33680-33681`).
  assert.match(
    block,
    /@media print \{[^]*?\[data-cubi-print-break-groups\] \[data-print-group-break="first"\] \{[^}]*?break-before: page;/,
  );
  // The break above only lands if the sheet can fragment at all, and a clipped box cannot. Every box
  // between the sheet and the table's rows is a screen scroller, so the print pass has to release the
  // whole chain - measured on the served build, the marked print is 2 sheets without the release and 7
  // with it, one per group. CB-67 moves that release off the mark, because the identical clip stood
  // between an unmarked print and a second sheet: CI's 1440x757 runner printed the witnessed demo
  // board on exactly one sheet, so Help's "Include on: Select which pages to apply the header."
  // (`pages.txt:32471`) had nothing on paper to apply to. The list is pinned box by box because
  // dropping any one of them is exactly the shape that failed: the row still reports
  // `break-before: page` and the sheet still refuses to end.
  const release = block.match(/#workspace \.cp-p6-workspace,([^]*?)\{([^}]*?)\}/);
  assert.ok(release, "the print pass releases no scroller chain, so no sheet can end");
  for (const box of [".cp-p6-shell", ".cp-p6-body", ".cp-main", ".cp-p6-primary", ".cp-p6-split", "#cp-activity-grid", ".cp-table-wrap"]) {
    assert.ok(release[1].includes(`#workspace ${box}`), `the print release drops ${box}, which clips the printed flow`);
  }
  for (const declaration of ["overflow: visible;", "height: auto;", "max-height: none;"]) {
    assert.ok(release[2].includes(declaration), `the print release is missing ${declaration.trim()}`);
  }
  assert.ok(!release[1].includes("display:"), "the print release must not restack the panes; the board moves onto the table's sheet when it does");
  // CB-67's own half of the contract, and the reason the block above is not enough: a release that
  // fires only while "Break Page Every Group" is stamped is the shape that shipped, and it left every
  // unmarked print exactly one viewport long. Re-keying it is a refusal here, not a silent pass.
  assert.ok(!/#workspace\[data-cubi-print-break-groups\][^{]*\{[^}]*overflow:\s*visible/.test(block), "the scroller release went back under the group-break mark");
  // And it must stay in print: releasing these boxes on screen is the scroller the workspace needs.
  assert.ok(!/@media screen \{[^}]*#workspace \.cp-p6-workspace/.test(block), "the scroller release leaked into the screen media");
  assert.ok(!/@media screen \{[^}]*data-cubi-print-break-groups/.test(block), "a group-break rule leaked into the screen media");
  // "Trace logic will print on the following page" (`:33676-33677`).
  assert.match(
    block,
    /@media print \{[^]*?\[data-print-break-before="page"\] \{[^}]*?break-before: page;/,
  );
  // All Columns (`:33662`): the print-only cells exist in the DOM but show only on paper - the rule
  // must stay in `@media screen`, or the print would hide the columns it exists to add. With the
  // cells present the print table releases its fixed screen geometry so the added columns can show.
  assert.match(
    block,
    /@media screen \{[^]*?\.cp-print-only-column \{ display: none; \}/,
  );
  // The print-only state's release, pinned rule by rule because run 11 measured the failure at each of
  // the three layers: the table's fixed screen geometry, the 666 px scroll window that clips the columns
  // horizontally, and the 52 % split track that hands the pane half an A4 landscape sheet. Releasing the
  // window alone lifts the marked print from 2 of 7 reachable columns to 5; the track and the print type
  // cap carry the last two. Every rule is keyed on the same `#workspace:has(.cp-print-only-column)`, so
  // an unmarked print - CB-29/30's bands, S17's group breaks - keeps the geometry it was witnessed on,
  // and the key is checked per rule because dropping it from any one of them makes that rule global.
  const columns = block.match(/\/\* All Columns \(`:33662`\)[^]*?\n  \.cp-gantt-screen-layer/g);
  assert.ok(columns, "the All Columns print release is missing from styles.css entirely");
  const columnRules = columns[0].match(/#workspace:has\(\.cp-print-only-column\)[^{]*\{[^}]*\}/g) ?? [];
  assert.ok(columnRules.length >= 6, `the All Columns release ships ${columnRules.length} rule(s), expected the table geometry, the track, the grid, the wrap, the type cap and the padding`);
  for (const [needle, why] of [
    ["width: auto;", "the printed table keeps its fixed screen column geometry"],
    ["table-layout: auto;", "the print-only columns cannot size to their content"],
    ["grid-template-columns: minmax(0, 1fr) !important;", "the activity pane is printed inside the screen's 52 % track"],
    ["overflow: visible;", "the printed table stays clipped to its 666 px scroll window"],
    ["font-size: min(9px, var(--cp-p6-font-size, 10.5px));", "the 1246 px table cannot reach an A4 landscape sheet"],
    ["padding: 2px 3px;", "the measured 1093 px table width is lost"],
  ]) {
    assert.ok(columns[0].includes(needle), `the All Columns release is missing ${needle.trim()} - ${why}`);
  }
  assert.ok(!/display:/.test(columnRules.join(" ")), "the All Columns release must not touch display; the panes stack through the track, and a display change restacks the screen layout too");
  assert.ok(!/@media screen \{[^}]*cp-print-only-column[^}]*overflow: visible/.test(block), "the All Columns release leaked into the screen media and would take the table's scroller away");
  // The Timescale window's twin boards swap by media (`:33654-33658`): the printed board is the
  // one recomputed against the window, and the screen board's controls never print.
  assert.match(block, /\.cp-gantt-screen-layer \{ display: none !important; \}/);
  assert.match(
    block,
    /\.cp-gantt-print-layer \.cp-gantt-toolbar,\s*\.cp-gantt-print-layer \.cp-gantt-legend \{ display: none !important; \}/,
  );
  assert.match(block, /\.cp-gantt-print-layer \{ display: none; \}/);
});
