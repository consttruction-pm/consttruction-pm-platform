import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";

const sourceCss = readFileSync(new URL("../styles.css", import.meta.url), "utf8");
const publicCss = readFileSync(new URL("../public/styles.css", import.meta.url), "utf8");

/** Body of the first rule matching `pattern`, so a missing rule fails loudly. */
function ruleFor(pattern: RegExp): string {
  const match = pattern.exec(sourceCss);
  if (!match) throw new Error(`stylesheet has no rule matching ${pattern}`);
  return match[1];
}

test("workspace CSS copies are identical for preview and published assets", () => {
  assert.equal(sourceCss, publicCss);
});

test("settings module keeps its center visible and gives it a full-width layout", () => {
  assert.doesNotMatch(
    sourceCss,
    /\.cp-workspace\[data-active-menu="settings"\] \.cp-center\{display:none!important\}/,
  );
  assert.match(
    sourceCss,
    /\.cp-workspace\[data-active-menu="settings"\] \.cp-center\{grid-column:1\/-1;grid-row:auto;align-content:start;gap:12px\}/,
  );
});

test("startup, progress, and preview-only empty states have visible styling", () => {
  assert.match(sourceCss, /\.cp-startup-card\{/);
  assert.match(sourceCss, /\.cp-module-empty-state\{/);
  assert.match(sourceCss, /prefers-reduced-motion:reduce\)\{\.cp-startup-progress span\{animation:none/);
});

test("WBS level colour fills the row band and the solid hierarchy spines", () => {
  const bandRule = /\.cp-p6 #cp-activity-grid tbody tr\.cp-p6-tree-band > td:not\(\.cp-logic-column\):not\(\.cp-actions-column\) \{([^}]*)\}/.exec(sourceCss);
  assert.ok(bandRule, "the WBS row rule must still cover every data cell");
  assert.match(bandRule[1], /background-color: var\(--cp-wbs-level, #0000ff\)/);
  assert.match(bandRule[1], /color: var\(--cp-wbs-ink, #000000\)/);
  // Band typography and height come from the band presentation, not from the
  // activity table font variables.
  assert.match(bandRule[1], /font-family: var\(--cp-wbs-font-family, inherit\)/);
  assert.match(bandRule[1], /font-size: var\(--cp-wbs-font-size, inherit\)/);
  assert.match(bandRule[1], /height: var\(--cp-wbs-row-height, auto\)/);
  assert.match(sourceCss, /\.cp-p6 \.cp-p6-wbs-title::after \{ content: ":"; \}/);
  assert.doesNotMatch(sourceCss, /--cp-wbs-band/);
  const spineRule = /\.cp-p6 \.cp-p6-wbs-spine \{([^}]*)\}/.exec(sourceCss);
  assert.ok(spineRule, "each ancestor level must draw a solid spine");
  assert.match(spineRule[1], /width: 14px/);
  assert.match(spineRule[1], /background: var\(--cp-spine/);
  assert.match(sourceCss, /\.cp-p6 \.cp-p6-wbs-toggle \{[\s\S]*?border: 1px solid #808080/);
  // The reference chart has no frozen label pane; only WBS branch ends rule.
  assert.doesNotMatch(sourceCss, /cp-gantt-tree-rail/);
  assert.doesNotMatch(sourceCss, /cp-gantt-axis-label/);
  assert.doesNotMatch(sourceCss, /--cp-gantt-label-width/);
  assert.match(sourceCss, /\.cp-p6 \.cp-gantt-row\.is-group-end \{ border-bottom: 1px dashed #c0c0c0; \}/);
  assert.match(sourceCss, /\.cp-p6 \.cp-gantt-endpoint\.is-triangle-down \{/);
  assert.doesNotMatch(sourceCss, /tr\.cp-p6-wbs-band > td\.cp-p6-wbs-cell-td/);
  assert.doesNotMatch(sourceCss, /tr\.cp-p6-wbs-band:hover > td\.cp-p6-wbs-cell-td/);
});

test("endpoint pattern rules give every drawn endpoint shape a fill to carry the pattern", () => {
  // Help p.13 step 6 puts a pattern on the Start Endpoint and the Finish Endpoint as well as the
  // body, so the glyph rules have to be able to paint one: the two triangles are a clipped box
  // rather than a zero-size border trick, and all four pattern names have endpoint rules.
  for (const pattern of ["striped", "hatched"]) {
    assert.match(
      sourceCss,
      new RegExp(`\\.cp-p6 \\.cp-gantt-endpoint\\[data-gantt-endpoint-pattern="${pattern}"\\] \\{ background-image: repeating-linear-gradient\\(`),
    );
  }
  assert.match(
    sourceCss,
    /\.cp-p6 \.cp-gantt-endpoint\[data-gantt-endpoint-pattern="outline"\] \{ background-color: transparent; box-shadow: inset/,
  );
  assert.match(sourceCss, /\.cp-p6 \.cp-gantt-endpoint\.is-triangle-down \{ width: 8px; height: 5px; border: 0; clip-path: polygon\(0 0, 100% 0, 50% 100%\); \}/);
  assert.match(sourceCss, /\.cp-p6 \.cp-gantt-endpoint\.is-triangle-up \{ width: 8px; height: 5px; border: 0; clip-path: polygon\(50% 0, 100% 100%, 0 100%\); \}/);
  // The endpoint rules ride after the shape rules, so equal specificity resolves on the pattern.
  assert.ok(
    sourceCss.indexOf('.cp-gantt-endpoint[data-gantt-endpoint-pattern="striped"]') > sourceCss.indexOf(".cp-gantt-endpoint.is-triangle-down"),
    "endpoint pattern rules must follow the shape rules that set the fill",
  );
  // "solid" is the absence of a rule, not a rule that redeclares the fill.
  assert.doesNotMatch(sourceCss, /\.cp-gantt-endpoint\[data-gantt-endpoint-pattern="solid"\]/);
});

test("the WBS chart paints its back and box colours from the presentation", () => {
  // Chart View reads the two Help v26 p.129 colour switches off custom
  // properties, so the stored layout - not a stylesheet constant - decides.
  assert.match(sourceCss, /\.cp-wbs-chart \{[^}]*background: var\(--cp-wbs-chart-back, #ffffff\);/);
  assert.match(sourceCss, /\.cp-wbs-chart-node \{[^}]*background: var\(--cp-wbs-chart-box, #fff\);/);
  assert.match(sourceCss, /\.cp-wbs-chart-node \{[^}]*font-family: var\(--cp-wbs-font-family, inherit\);/);
  assert.match(sourceCss, /\.cp-wbs-chart-node \{[^}]*font-size: var\(--cp-wbs-font-size, 12px\);/);
  // Selection still has to read on a custom box colour, so the state tints the
  // stored box colour instead of replacing it with a fixed grey.
  const selected = /\.cp-wbs-chart-node\.is-selected \{([^}]*)\}/.exec(sourceCss);
  assert.ok(selected, "the selected chart box rule must exist");
  assert.match(selected[1], /background: color-mix\(in srgb, var\(--cp-wbs-chart-box, #fff\)/);
  assert.match(selected[1], /border-color: var\(--cp-blue\)/);
});

test("activity grid headers stay sticky while the rows scroll", () => {
  const headerRule = /\.cp-p6 #cp-activity-grid thead th \{([^}]*)\}/.exec(sourceCss);
  assert.ok(headerRule, "the activity grid header rule must exist");
  assert.match(headerRule[1], /position: sticky/);
  assert.match(headerRule[1], /top: 0/);
  // A later `position: relative` override would scroll every data column
  // header away with the rows while the sync keeps both panes moving.
  assert.doesNotMatch(sourceCss, /thead th\[data-column-id\] \{ position: relative; \}/);
});

test("the Keyboard Shortcuts dialog fits its own frame in both directions", () => {
  // WS-009. Witness run 28, with this block parked, measured the "Editing" and "View and schedule"
  // tables at 698px and 855px in ltr and 663px and 844px in rtl against a 518px table area inside a
  // 558px content box, so the open dialog scrolled 337px sideways in en and 326px in fa and the
  // Change/Help columns left the frame. Run 29 reads 518/518/518 with zero scroll on both sides, and
  // the pair is re-taken on every merged head through runs 35 (fixed) and 36 (parked) on the landing
  // head; the numbers, the screenshots and every red are in
  // docs/workspace/evidence/localization-rtl-v26-2026-12-14.
  const block = /\/\* WS-009 \(RTL\/LTR coverage\)[\s\S]*?\.cp-shortcut-actions \{ white-space: normal; \}/.exec(sourceCss);
  assert.ok(block, "the shortcuts-dialog fit block must exist");
  const rules = block[0].replace(/\/\*[\s\S]*?\*\//g, "");
  assert.match(rules, /\[data-desktop-dialog="shortcuts"\] table \{ table-layout: fixed; \}/);
  assert.match(rules, /\[data-desktop-dialog="shortcuts"\] td \{ white-space: normal; overflow-wrap: anywhere; \}/);
  assert.match(rules, /\[data-desktop-dialog="shortcuts"\] \.cp-shortcut-actions \{ white-space: normal; \}/);
  // The four proportional columns are what keeps the fixed layout honest; if one is retuned without
  // the others the table stops filling the frame, so the sum is the thing under test.
  const widths = [...rules.matchAll(/td:nth-child\((\d)\) \{ width: (\d+)%; \}/g)];
  assert.equal(widths.length, 4, "one width per shortcut column");
  assert.deepEqual(widths.map((w) => Number(w[1])), [1, 2, 3, 4]);
  assert.equal(widths.reduce((sum, w) => sum + Number(w[2]), 0), 100);
  // Direction-neutral by construction: nothing here may name a physical edge, and nothing may widen
  // past the shortcuts dialog into the other desktop dialogs.
  assert.doesNotMatch(rules, /(margin|padding)-(left|right)\s*:/);
  assert.doesNotMatch(rules, /(^|[;{])\s*(left|right)\s*:/m);
  assert.doesNotMatch(rules, /inset-inline|border-(start|end)-/);
  assert.doesNotMatch(rules, /\.cp-desktop-dialog(?!\[data-desktop-dialog="shortcuts"\])/);
});

test("the Resource Explorer keeps its own pane, depth indent and selected row", () => {
  const layout = ruleFor(/\.cp-p6 \.cp-resource-layout \{([^}]*)\}/);
  // Help v26 Ch.8 puts the window beside the analysis rows, so the grid has two
  // tracks and neither may collapse the table.
  assert.match(layout, /grid-template-columns:[^;]*minmax\(260px[^;]*minmax\(0/);
  assert.match(ruleFor(/\.cp-p6 \.cp-explorer-pane \{([^}]*)\}/), /border: 1px solid/);
  const name = ruleFor(/\.cp-p6 \.cp-explorer-table td\.cp-explorer-name \{([^}]*)\}/);
  assert.match(name, /padding-inline-start: calc\(6px \+ var\(--cp-explorer-depth, 0\) \* 12px\)/);
  assert.match(
    ruleFor(/\.cp-p6 \.cp-explorer-table tr\[aria-selected="true"\] td,\s*\.cp-p6 \.cp-explorer-table tr\[aria-selected="true"\] th \{([^}]*)\}/),
    /background: #e6f0fa/,
  );
  // A logical property, because the pane reads right-to-left under the fa locale.
  assert.match(ruleFor(/\.cp-p6 \.cp-explorer-warnings \{([^}]*)\}/), /background: #fdf8ec/);
  assert.doesNotMatch(sourceCss, /\.cp-explorer[^{]*\{[^}]*padding-left/);
});

test("the Tools > Summarize dialog carries both register tables inside its own box", () => {
  // TOOLS-005. The witness's S5 capture came out byte-identical across two databases whose
  // summarized_at stamps differ, which is only possible if the stamped column never entered the
  // painted box. The geometry probe measured the dialog at 518px of client width against a spread
  // table needing 1124px, with the last cell starting at x = -176, so the run's own screenshot could
  // not show the fact it was meant to prove. The fix widens this dialog on the precedent the bars and
  // check-schedule rules already set and lets each register scroll inside its own fieldset; witness
  // run 04 then reads the live DOM and asserts all nine spread columns and all eleven node columns
  // sit inside the dialog with the stamp cell painted (docs/workspace/evidence/
  // tools005-summary-periods-2026-12-16/).
  const width = ruleFor(/\.cp-desktop-dialog\[data-desktop-dialog="summarize"\] \{([^}]*)\}/);
  assert.match(width, /width: min\(1180px, calc\(100vw - 32px\)\)/);
  assert.match(width, /width: min\(\d+px, calc\(100vw - \d+px\)\)/, "the width must stay capped by the viewport");
  const spreadsRule = ruleFor(/fieldset\[data-summarize-spreads\] \{([^}]*)\}/);
  assert.match(spreadsRule, /overflow-x: auto/);
  // Both registers, not only the one the witness opened: the rollup fieldset shares the rule.
  assert.match(
    sourceCss,
    /fieldset\[data-summarize-rollup\],\s*\.cp-desktop-dialog\[data-desktop-dialog="summarize"\] fieldset\[data-summarize-spreads\]/,
    "the two fieldsets must be one rule so they cannot drift apart",
  );
  // Direction-neutral: a physical edge would put the scrollbar on the wrong side under fa.
  assert.doesNotMatch(width + spreadsRule, /(margin|padding|border)-(left|right)\s*:/);
  // The published copy carries the same block, because that is the file a deployed site serves.
  assert.match(
    publicCss,
    /\.cp-desktop-dialog\[data-desktop-dialog="summarize"\] \{ width: min\(1180px, calc\(100vw - 32px\)\); \}/,
  );
  assert.match(publicCss, /fieldset\[data-summarize-spreads\] \{ overflow-x: auto; \}/);
});
