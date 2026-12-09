import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";

const sourceCss = readFileSync(new URL("../styles.css", import.meta.url), "utf8");
const publicCss = readFileSync(new URL("../public/styles.css", import.meta.url), "utf8");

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

test("the chart box stops capping the sizes its dialog writes", () => {
  // Help gives every data element its own Width and Height (pages.txt:29789-29790, pp.126 and 3252)
  // and the renderer emits them inline, so a fixed cap on the box would silently drop what the user
  // typed. The box now sizes to its widest element, and the chart column scrolls when it is wider.
  const node = /\.cp-wbs-chart-node \{([^}]*)\}/.exec(sourceCss);
  assert.ok(node, "the chart box rule must exist");
  assert.match(node[1], /width: max-content/);
  assert.match(node[1], /max-width: none/);
  assert.doesNotMatch(node[1], /max-width: 280px/);
  const chart = /\.cp-wbs-chart \{([^}]*)\}/.exec(sourceCss);
  assert.ok(chart && /overflow: auto/.test(chart[1]), "a wide chart box must stay reachable by scrolling");
});

test("the Chart Box Template dialog is styled where both stylesheet copies serve it", () => {
  for (const css of [sourceCss, publicCss]) {
    assert.match(css, /\.cp-chart-box-table \{[^}]*border-collapse: collapse/);
    const sample = /\.cp-chart-box-sample \{([^}]*)\}/.exec(css);
    assert.ok(sample, "Help's Sample Box needs its own rule");
    assert.match(sample[1], /flex-direction: column/);
    // Each sample line is drawn at the stored width and height, so it clips instead of reflowing.
    const line = /\.cp-chart-box-sample-line \{([^}]*)\}/.exec(css);
    assert.ok(line, "the sample line rule must exist");
    assert.match(line[1], /overflow: hidden/);
    const actions = /\.cp-chart-box-actions button:disabled \{([^}]*)\}/.exec(css);
    assert.ok(actions, "Add, Delete and Shift need a disabled state the user can see");
    assert.match(actions[1], /cursor: default/);
  }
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
