/**
 * WS-010 cross-validation: the palette model against the engine that actually paints.
 *
 * `contrast-probe.mts` measures the stylesheet, and a measurement is only evidence if
 * something outside it agrees. This script reads `ws-010-live-engine-scan.json` -- the
 * raw output of `contrast-engine-scan.js`, run in Qoder's in-app browser against the
 * loopback preview, one entry per skin -- and checks three separate things:
 *
 *   1. the arithmetic: the WCAG ratio the tool computes for a colour pair Chromium
 *      measured has to equal the ratio Chromium computed for the same pair;
 *   2. the cascade: for each row state, the paper and ink the tool predicts by walking
 *      `styles.css` (effective declaration -> token -> skin palette -> the inline
 *      Table Style pair the app writes) has to be the hex the engine reports;
 *   3. the outcome: every measured pair has to clear WCAG AA for body text.
 *
 * A wrong luminance curve fails (1). A cascade model that picks the stripe rule instead
 * of the filter band fails (2) even when the arithmetic is perfect. Both would pass a
 * palette-only test.
 *
 *   node ./node_modules/tsx/dist/cli.mjs scripts/contrast-engine-check.mts [fixture.json]
 *
 * Fixture: docs/workspace/evidence/line3-audit-followup-2026-12-07/ws-010-live-engine-scan.json
 */
import { readFileSync } from "node:fs";
import {
  AA_TEXT, DEFAULT_SKIN, contrastRatio, effectiveDeclaration, paletteFor, parseColor, relativeLuminance,
  resolveToken, resolveValue, themedSkins, type Rgb,
} from "../src/workspace-contrast.ts";

const FIXTURE = process.argv[2] ??
  "../../docs/workspace/evidence/line3-audit-followup-2026-12-07/ws-010-live-engine-scan.json";
const css = readFileSync(new URL("../styles.css", import.meta.url), "utf8");
const scan = JSON.parse(readFileSync(FIXTURE, "utf8")) as Record<string, ScanSkin>;

type Measure = { color: string; bg: string; engine: number; paperAlpha?: number } | null;
type ScanSkin = {
  skin: string;
  colorSchemeAttribute: string | null;
  computedColorScheme: string;
  themeSurfaceAttribute: string | null;
  tablePresentation: { background: string; text: string };
  cells: number;
  failing: number;
  translucentCells?: number;
  cellPairs: Array<Measure & { cells: number }>;
  headerCells: Measure[];
  rowStates: Record<string, { cell: Measure; outline: string }>;
  chrome: Record<string, Measure>;
  url: string;
};

const hex = (color: Rgb | null) => (color === null ? "MISSING" :
  "#" + [color.red, color.green, color.blue].map((v) => Math.round(v).toString(16).padStart(2, "0")).join(""));
const anchor = (selector: string) => new RegExp("^" + selector.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "$");

/**
 * Each row state, as the two selectors a real cell in that state answers to: the
 * layered skin's own rule, and the classic (P6-fidelity) rule. `plain` takes its paper
 * from the skin-agnostic rule that steps aside for the semantic bands.
 */
const PAPER = '.cp-p6 #cp-activity-grid tbody tr:not(.cp-p6-tree-band):not(.is-selected):not(.is-filter-match):not([data-activity-kind="summary"]) td';
const LAYER = 'html[data-cubi-theme-surface="layered"] .cp-p6 #cp-activity-grid tbody';
const STATES: Array<{ key: string; paper: [string, string]; ink: [string, string]; tr?: string }> = [
  { key: "plain", paper: [PAPER, PAPER], ink: [`${LAYER} td`, ".cp-p6 #cp-activity-grid tbody td"] },
  // `.cp-p6 tr.is-selected` (the skin-fallback rule) and the grid's own cell rule paint
  // the same token, so the row tint lands twice: 22% becomes 39%. That is what the engine
  // measures, so the model has to stack it -- the doubling is a styling wart, recorded as
  // a follow-up, not a readability failure.
  { key: "is-selected", paper: [`${LAYER} tr.is-selected td`, ".cp-p6 #cp-activity-grid tbody tr.is-selected td"],
    ink: [`${LAYER} tr.is-selected td`, ".cp-p6 #cp-activity-grid tbody tr.is-selected td"], tr: ".cp-p6 tr.is-selected" },
  { key: "is-filter-match", paper: [`${LAYER} tr.is-filter-match td`, ".cp-p6 #cp-activity-grid tbody tr.is-filter-match:not(.cp-p6-tree-band) td"],
    ink: [`${LAYER} tr.is-filter-match td`, ".cp-p6 #cp-activity-grid tbody tr.is-filter-match:not(.cp-p6-tree-band) td"] },
  { key: "is-filter-match is-selected", paper: [`${LAYER} tr.is-filter-match.is-selected td`, ".cp-p6 #cp-activity-grid tbody tr.is-filter-match.is-selected:not(.cp-p6-tree-band) td"],
    ink: [`${LAYER} tr.is-filter-match.is-selected td`, ".cp-p6 #cp-activity-grid tbody tr.is-filter-match.is-selected:not(.cp-p6-tree-band) td"] },
];

const problems: string[] = [];
const note = (skin: string, text: string) => problems.push(`[${skin}] ${text}`);
const SKINS = Object.keys(scan);
const skinsInStylesheet = [DEFAULT_SKIN, ...themedSkins(css)];

console.log("fixture:", FIXTURE);
console.log("skins:", SKINS.join(", "), "| declared by the stylesheet:", skinsInStylesheet.join(", "));
for (const skin of SKINS) if (!skinsInStylesheet.includes(skin)) note(skin, "measured skin is not a skin the stylesheet declares");

for (const skin of SKINS) {
  const entry = scan[skin];
  const classic = skin === DEFAULT_SKIN;
  const palette = paletteFor(css, skin);
  const surface = resolveToken(palette, "--skin-surface", { red: 255, green: 255, blue: 255, alpha: 1 })!;
  // The app writes the Table Style pair inline, so the model has to see it too.
  const inline: Record<string, string> = { ...palette };
  if (entry.tablePresentation.background) inline["--cp-p6-bg-color"] = entry.tablePresentation.background;
  if (entry.tablePresentation.text) inline["--cp-p6-text-color"] = entry.tablePresentation.text;
  // `.cp-p6 #cp-activity-grid table` paints the Table Style paper, so a translucent row
  // tint lands on that paper and not on the skin surface. The live ancestor chain confirms
  // it on graphite: td rgba(76,200,216,.22) over tr rgba(76,200,216,.22) over a transparent
  // tbody over `table bg=rgb(255,255,255)`, which is the #b9e9f0 the engine reports.
  const against = (entry.tablePresentation.background && parseColor(entry.tablePresentation.background)) || surface;

  console.log(`\n================ ${skin} ================`);
  console.log(`url=${entry.url} surface-attr=${entry.themeSurfaceAttribute ?? "none"} ` +
    `color-scheme=${entry.computedColorScheme} (attr ${entry.colorSchemeAttribute ?? "none"}) ` +
    `table=${entry.tablePresentation.background}/${entry.tablePresentation.text}`);
  if (classic && entry.themeSurfaceAttribute !== null) note(skin, "classic must not get the layered surface attribute");
  if (!classic && entry.themeSurfaceAttribute !== "layered") note(skin, "layered skin is missing its surface attribute");
  const darkPalette = relativeIsDark(palette);
  if (darkPalette && entry.computedColorScheme !== "dark") note(skin, "dark palette but the engine reports color-scheme " + entry.computedColorScheme);
  if (!darkPalette && classic && entry.computedColorScheme !== "normal") note(skin, "classic should inherit the page scheme, engine says " + entry.computedColorScheme);
  if (entry.cells !== 210 || entry.failing !== 0) {
    if (entry.failing > 0) note(skin, `engine measured ${entry.failing} of ${entry.cells} cells under ${AA_TEXT}:1`);
  }
  console.log(`engine: ${entry.cells} cells (${entry.translucentCells ?? 0} translucent papers composited to the table), ` +
    `${entry.failing} under ${AA_TEXT}:1, ${entry.cellPairs.length} distinct pairs, chrome ${Object.keys(entry.chrome).length}`);

  let checked = 0;
  const compare = (label: string, sample: Measure) => {
    if (!sample) return;
    const ink = parseColor(sample.color);
    const paper = parseColor(sample.bg);
    if (!ink || !paper) { note(skin, `${label}: unparsable engine colours ${sample.color}/${sample.bg}`); return; }
    const tool = contrastRatio(ink, paper);
    const drift = Math.abs(tool - sample.engine);
    checked += 1;
    const verdict = tool < AA_TEXT ? "FAIL AA" : "ok";
    console.log(`  ${verdict} ${label.padEnd(24)} ${sample.color} on ${sample.bg} engine=${sample.engine.toFixed(2)} tool=${tool.toFixed(2)} drift=${drift.toFixed(3)}`);
    // The engine computes on the float composite and prints the 8-bit hex, so the pair in
    // the record is not exactly the pair its own ratio came from. Rounding a bright channel
    // by 0.5/255 moves a 16:1 ratio by ~0.04, which is the floor of any honest comparison.
    if (drift > 0.05) note(skin, `${label} ${sample.color}/${sample.bg}: tool says ${tool.toFixed(2)}:1, the engine says ${sample.engine}:1`);
    if (tool < AA_TEXT) note(skin, `${label} ${sample.color} on ${sample.bg} is ${tool.toFixed(2)}:1, needs ${AA_TEXT}:1`);
  };
  for (const pair of entry.cellPairs) compare(`cell x${pair.cells}`, pair);
  entry.headerCells.forEach((cell, index) => compare(`header th ${index}`, cell));
  for (const [selector, cell] of Object.entries(entry.chrome)) compare(`chrome ${selector}`, cell);
  for (const state of STATES) compare(`row ${state.key}`, entry.rowStates[state.key]?.cell ?? null);
  console.log(`  => ${checked} engine pairs re-computed, ${problems.filter((p) => p.startsWith(`[${skin}]`)).length} problems so far`);

  // The cascade half: predict the painted colours from the stylesheet alone.
  for (const state of STATES) {
    const measured = entry.rowStates[state.key]?.cell;
    if (!measured) { note(skin, `engine reported no ${state.key} row`); continue; }
    const paperSel = classic ? state.paper[1] : state.paper[0];
    const inkSel = classic ? state.ink[1] : state.ink[0];
    const paperRule = effectiveDeclaration(css, anchor(paperSel), "background");
    const inkRule = effectiveDeclaration(css, anchor(inkSel), "color");
    if (!paperRule || !inkRule) { note(skin, `${state.key}: no ${paperRule ? "" : "background "}${inkRule ? "" : "color "}declaration for ${paperSel}`); continue; }
    const paper = resolveValue(paperRule.value, inline, (state.tr &&
      resolveValue(effectiveDeclaration(css, anchor(state.tr), "background")?.value ?? "", inline, against)) || against);
    const ink = resolveValue(inkRule.value, inline, paper ?? against);
    const ok = hex(paper) === measured.bg && hex(ink) === measured.color;
    console.log(`  ${ok ? "match  " : "MISS   "}${state.key.padEnd(24)} predicted ${hex(ink)}/${hex(paper)} ` +
      `(${paperRule.value.trim()}${state.tr ? " over " + state.tr : ""} / ${inkRule.value.trim()}) engine ${measured.color}/${measured.bg}`);
    if (!ok) note(skin, `${state.key}: the stylesheet predicts ${hex(ink)} on ${hex(paper)} (${paperRule.selector}), the engine painted ${measured.color} on ${measured.bg}`);
  }
}

function relativeIsDark(palette: Record<string, string>): boolean {
  const white = { red: 255, green: 255, blue: 255, alpha: 1 };
  const bg = resolveToken(palette, "--skin-bg", white)!;
  const text = resolveToken(palette, "--skin-text", { red: 0, green: 0, blue: 0, alpha: 1 })!;
  return relativeLuminance(bg) < relativeLuminance(text);
}

console.log(`\n================ verdict ================`);
console.log(`${SKINS.length} skins, ${problems.length} disagreements between the engine and the tool`);
for (const problem of problems) console.log("  " + problem);
if (problems.length) { console.log("RESULT: FAIL"); process.exitCode = 1; }
else console.log("RESULT: the live engine and the stylesheet model agree on every measured pair, and every pair clears AA");
