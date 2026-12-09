/**
 * WS-010 measurement harness.
 *
 * Prints the contrast matrix the `workspace-contrast.test.ts` assertions are built
 * on, read straight out of a stylesheet: text pairs, UI layers, the status signals
 * a user has to read as meaning, the hard-coded surfaces that leave their ink to the
 * skin, and the same-channel collisions. It takes the CSS
 * path as an argument, so the same measurement can be run against the shipped file
 * and against `git show HEAD:apps/web/styles.css` to document what a palette change
 * actually moved.
 *
 *   node_modules/.bin/tsx scripts/contrast-probe.mts [path/to/styles.css]
 *
 * Evidence for WS-010 lives in
 * docs/workspace/evidence/line3-audit-followup-2026-12-07/.
 */
import { readFileSync } from "node:fs";
import {
  AA_LARGE_OR_UI, AA_TEXT, DEFAULT_SKIN,
  appliesToSelector, backdrops, blockDeclarations, collides, composite, contrastRatio, cssBlocks,
  hsl, missingSkinTokens, optionOverrides, parseColor,
  paletteFor, paletteWithOption, relativeLuminance, resolveToken, sharedTokens,
  skinTokenUniverse, themedSkins, type Rgb,
} from "../src/workspace-contrast.ts";

const cssSource = process.argv[2] ?? new URL("../styles.css", import.meta.url);
const css = readFileSync(cssSource, "utf8");
const fmt = (value: number | null) => (value === null ? "   n/a" : value.toFixed(2).padStart(6));
const hex = (c: Rgb | null) => (c === null ? "MISSING" :
  "#" + [c.red, c.green, c.blue].map((v) => Math.round(v).toString(16).padStart(2, "0")).join(""));

const SKINS = [DEFAULT_SKIN, ...themedSkins(css)];
const UNIVERSE = skinTokenUniverse(css);
const WHITE: Rgb = { red: 255, green: 255, blue: 255, alpha: 1 };
const paletteOf = (skin: string) => paletteFor(css, skin);
const surfaceOf = (skin: string) => resolveToken(paletteOf(skin), "--skin-surface", WHITE) ?? WHITE;

console.log("stylesheet:", String(cssSource));
console.log("skins:", SKINS.join(", "), "| dark skins:",
  SKINS.filter((s) => relativeLuminance(resolveToken(paletteOf(s), "--skin-bg", WHITE) ?? WHITE) <
    relativeLuminance(resolveToken(paletteOf(s), "--skin-text", WHITE) ?? WHITE)).join(", "));
console.log("skin tokens:", UNIVERSE.length, "declared anywhere,",
  Object.keys(sharedTokens(css)).filter((t) => t.startsWith("--skin-")).length, "painted on every skin");
for (const skin of SKINS) {
  const gaps = missingSkinTokens(css, skin);
  console.log(`[${skin}] own=${Object.keys(paletteOf(skin)).filter((k) => k.startsWith("--skin-")).length}/${UNIVERSE.length}` +
    ` | rules that read an undeclared skin token=${gaps.length ? gaps.map((g) => `${g.token} in ${g.selector}`).join(" ") : "none"}`);
}

const TEXT: Array<[string, string]> = [
  ["--skin-text", "--skin-bg"], ["--skin-text", "--skin-surface"], ["--skin-text", "--skin-sunken"],
  ["--skin-text", "--skin-chrome"], ["--skin-text", "--skin-header"], ["--skin-text", "--skin-statusbar"],
  ["--skin-text", "--skin-selection"], ["--skin-text", "--skin-menu-bg"], ["--skin-text", "--skin-details-bg"],
  ["--skin-text", "--skin-row-stripe"], ["--skin-text", "--skin-row-hover"], ["--skin-text", "--skin-filter-match"],
  ["--skin-muted", "--skin-bg"], ["--skin-muted", "--skin-surface"], ["--skin-muted", "--skin-chrome"],
  ["--skin-muted", "--skin-header"],
  ["--skin-accent", "--skin-bg"], ["--skin-accent", "--skin-surface"], ["--skin-accent-strong", "--skin-surface"],
  ["--skin-grid-text", "--skin-grid-head"],
  ["--skin-selected-text", "--skin-row-selected"], ["--skin-selected-text", "--skin-filter-selected"],
];
const LAYERS = ["--skin-border", "--skin-divider", "--skin-row-hover", "--skin-selection", "--skin-gantt-selected",
  "--skin-filter-match", "--skin-network-stroke", "--skin-splitter", "--skin-focus", "--skin-titlebar-accent",
  "--skin-selection-outline"];
const SIGNALS = ["--cp-ui-critical", "--cp-ui-summary", "--cp-ui-bar", "--cp-ui-milestone", "--cp-ui-primary",
  "--cp-ui-status", "--cp-ui-node", "--cp-ui-nonwork", "--cp-ui-selected", "--cp-ui-band"];
const SEMANTIC = ["--cp-success", "--cp-warning", "--cp-error"];

console.log("\n================ text contrast (AA 4.5) ================");
for (const skin of SKINS) {
  const palette = paletteOf(skin);
  const surface = surfaceOf(skin);
  const fails: string[] = [];
  console.log(`\n[${skin}] surface=${hex(surface)}`);
  for (const [fg, bgToken] of TEXT) {
    const fgColor = resolveToken(palette, fg, surface);
    if (!fgColor) { console.log(`     --  ${fg} on ${bgToken}: token not declared by this skin`); continue; }
    const backs = backdrops(palette, bgToken, surface);
    const ratios = backs.map((bg) => contrastRatio(fgColor, bg));
    const min = ratios.length ? Math.min(...ratios) : null;
    if (min !== null && min < AA_TEXT) fails.push(`${fg}/${bgToken} ${min.toFixed(2)}`);
    console.log(`  ${fmt(min)} ${min !== null && min < AA_TEXT ? "FAIL" : " ok "} ${fg} on ${bgToken} (${hex(fgColor)}/${backs.map(hex).join("|")})`);
  }
  console.log(`  => ${fails.length ? fails.join(", ") : "all text pairs pass"}`);
}

console.log("\n================ layers vs surface (3:1 for boundaries) ================");
for (const skin of SKINS) {
  const palette = paletteOf(skin);
  const surface = surfaceOf(skin);
  console.log(`[${skin}] ` + LAYERS.map((token) => {
    const color = resolveToken(palette, token, surface);
    return `${token.replace("--skin-", "")}=${color ? `${hex(color)}@${fmt(contrastRatio(color, surface))}` : "UNDECL"}`;
  }).join(" "));
}

console.log("\n================ status signals vs surface ================");
for (const skin of SKINS) {
  const palette = paletteOf(skin);
  const surface = surfaceOf(skin);
  const low: string[] = [];
  console.log(`\n[${skin}]`);
  for (const token of [...SIGNALS, ...SEMANTIC]) {
    const color = resolveToken(palette, token, surface);
    const ratio = color ? contrastRatio(color, surface) : null;
    const tone = color ? hsl(color) : null;
    const floor = (token === "--cp-ui-status" || token === "--cp-success" || token === "--cp-error") ? AA_TEXT : AA_LARGE_OR_UI;
    const faint = token === "--cp-ui-node" || token === "--cp-ui-nonwork" || token === "--cp-ui-selected" || token === "--cp-ui-band";
    if (!faint && ratio !== null && ratio < floor) low.push(`${token} ${ratio.toFixed(2)}`);
    console.log(`  ${fmt(ratio)} ${faint ? "deco" : ratio !== null && ratio < floor ? "LOW" : " ok "} ${token} = ${hex(color)} hue=${tone ? tone.hue.toFixed(0) : "-"} sat=${tone ? tone.saturation.toFixed(2) : "-"}`);
  }
  console.log(`  => ${low.length ? low.join(", ") : "every meaningful signal clears the surface"}`);
}

console.log("\n================ literal paper under skin ink ================");
// The failure mode WS-010 found live: a rule paints a hard-coded surface and leaves
// the ink to the skin, so a dark skin drops near-white text on a pale band. Palette
// tests cannot see it -- both colours are fine on their own. Reported as a ranked
// inventory, not an assertion: some of these are deliberate P6 fidelity (summary
// yellow, the blue selection) and only a real DOM scan can settle them.
for (const skin of SKINS) {
  const palette = paletteOf(skin);
  const surface = surfaceOf(skin);
  const ink = resolveToken(palette, "--skin-text", surface) ?? WHITE;
  const hits: Array<{ selector: string; paper: string; ratio: number }> = [];
  let checked = 0;
  for (const block of cssBlocks(css)) {
    if (!appliesToSelector(block.selector, skin)) continue;
    const decls = blockDeclarations(block.body);
    const raw = decls.background ?? decls["background-color"];
    if (!raw || /var\(|gradient\(/i.test(raw)) continue;
    if (decls.color) continue; // the rule carries its own ink
    const paperColor = parseColor(raw);
    if (!paperColor) continue;
    checked += 1;
    const paper = paperColor.alpha < 1 ? composite(paperColor, surface) : paperColor;
    const ratio = contrastRatio(ink, paper);
    if (ratio < AA_TEXT) hits.push({ selector: block.selector.replace(/\s+/g, " ").slice(0, 96), paper: hex(paper), ratio });
  }
  hits.sort((a, b) => a.ratio - b.ratio);
  console.log(`\n[${skin}] skin ink ${hex(ink)} | ${checked} literal surfaces, ${hits.length} under ${AA_TEXT}:1`);
  for (const hit of hits.slice(0, 12)) {
    console.log(`  ${hit.ratio.toFixed(2)} FAIL ${hit.paper} ${hit.selector}`);
  }
}

console.log("\n================ same-channel collisions ================");
const CHANNELS: Array<[string, string[]]> = [
  ["gantt bar fill", ["--cp-ui-critical", "--cp-ui-summary", "--cp-ui-bar", "--cp-ui-milestone"]],
  ["message text", ["--cp-success", "--cp-warning", "--cp-error"]],
  ["filter ladder", ["--skin-filter-match", "--skin-filter-selected"]],
];
const variants = SKINS.flatMap((skin) =>
  [skin, ...Object.keys(optionOverrides(css)).filter((o) => o.startsWith("data-bar-tone=")).map((o) => `${skin}+${o}`)]);
for (const variant of variants) {
  const [skin, option] = variant.split("+");
  const palette = option ? paletteWithOption(css, skin, option) : paletteOf(skin);
  const surface = resolveToken(palette, "--skin-surface", WHITE)!;
  const hits: string[] = [];
  for (const [channel, tokens] of CHANNELS) {
    for (let i = 0; i < tokens.length; i += 1) {
      for (let j = i + 1; j < tokens.length; j += 1) {
        const a = resolveToken(palette, tokens[i], surface);
        const b = resolveToken(palette, tokens[j], surface);
        if (!a || !b) continue;
        if (collides(a, b)) hits.push(`${channel}: ${tokens[i]} ${hex(a)} vs ${tokens[j]} ${hex(b)} ratio=${contrastRatio(a, b).toFixed(2)} hue=${hsl(a).hue.toFixed(0)}/${hsl(b).hue.toFixed(0)}`);
      }
    }
  }
  console.log(`[${variant}] ${hits.length ? "\n   " + hits.join("\n   ") : "clean"}`);
}
