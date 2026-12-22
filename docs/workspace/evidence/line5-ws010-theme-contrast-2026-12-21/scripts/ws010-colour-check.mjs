/**
 * Arithmetic gate for the colour helpers inside apps/web/e2e/workspace-theme-contrast-v26.mjs.
 * The harness is a script, not a module (it boots a preview on import), so the helpers are lifted out of the file
 * text and exercised here against the published WCAG reference values, plus the gradient/candidate behaviour the
 * live walk depends on. Every case has an inverse: a helper that passes only because the expected value was typed
 * from its own output is caught by the planted disagreement.
 */
import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

// Resolved from this file's own location, not from a checkout directory name: the same gate has to read the same
// harness whether it runs in the line's main clone or in a worktree cut for another unit.
const repo = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..", "..", "..", "..");
const file = process.argv[2] ?? path.join(repo, "apps/web/e2e/workspace-theme-contrast-v26.mjs");
if (!path.resolve(file).startsWith(repo + path.sep)) {
  console.log("ARITH REFUSED: " + file + " is outside " + repo);
  process.exit(2);
}
const text = readFileSync(file, "utf8");
const start = text.indexOf("function parseCssColor");
const end = text.indexOf("/* ---------------------------------------------------------------- page-side collectors");
if (start < 0 || end < start) {
  console.log("ARITH REFUSED: could not locate the helper block");
  process.exit(2);
}
const helpers = Function(`${text.slice(start, end)}; return { parseCssColor, compositeOver, relativeLuminance, contrastRatio, gradientStops, surfacesFromChain, flatten };`)();
const { parseCssColor, compositeOver, relativeLuminance, contrastRatio, gradientStops, surfacesFromChain, flatten } = helpers;

let pass = 0;
let fail = 0;
const near = (a, b, tol = 0.02) => Math.abs(a - b) <= tol;
function check(label, got, want, tol) {
  const ok = typeof want === "number" ? near(got, want, tol ?? 0.02) : got === want;
  if (ok) pass += 1;
  else fail += 1;
  console.log(`${ok ? "ok  " : "FAIL"} ${label}: got=${JSON.stringify(got)} want=${JSON.stringify(want)}`);
}

const rgb = (raw) => parseCssColor(raw);
check("parse rgb", rgb("rgb(0, 0, 0)")?.red === 0, true);
check("parse rgba alpha", rgb("rgba(10, 20, 30, 0.5)")?.alpha, 0.5, 0.001);
check("parse channel %", rgb("rgb(50%, 0%, 0%)")?.red, 127.5, 0.01);
check("parse rejects a gradient", rgb("linear-gradient(red, blue)") === null, true);
check("black over white", contrastRatio(rgb("rgb(0, 0, 0)"), rgb("rgb(255, 255, 255)")), 21, 0.001);
check("white on white", contrastRatio(rgb("rgb(255, 255, 255)"), rgb("rgb(255, 255, 255)")), 1, 0.001);
check("#767676 on white is the AA boundary", contrastRatio(rgb("rgb(118, 118, 118)"), rgb("rgb(255, 255, 255)")), 4.54, 0.02);
check("luminance of white", relativeLuminance(rgb("rgb(255, 255, 255)")), 1, 0.0001);
check("luminance of black", relativeLuminance(rgb("rgb(0, 0, 0)")), 0, 0.0001);
check("50% black over white", compositeOver(rgb("rgba(0, 0, 0, 0.5)"), rgb("rgb(255, 255, 255)")).red, 127.5, 0.01);
check("opaque ink ignores the surface", compositeOver(rgb("rgb(27, 110, 69)"), rgb("rgb(255, 255, 255)")).red, 27, 0.001);

const stops = gradientStops("linear-gradient(180deg, rgb(53, 75, 96), rgb(23, 35, 49))");
check("gradient stop count", stops.length, 2);
check("gradient first stop", stops[0]?.red, 53, 0.01);
check("no gradient yields no stops", gradientStops("").length, 0);

const chain = [{ bg: "rgba(0, 0, 0, 0)", image: "linear-gradient(180deg, rgb(53, 75, 96), rgb(23, 35, 49))" }, { bg: "rgb(255, 255, 255)", image: "" }];
const surfaces = surfacesFromChain(chain);
check("chain offers both gradient stops as surfaces", surfaces.length, 2);
const dark = surfaces.reduce((best, s) => (relativeLuminance(s) < relativeLuminance(best) ? s : best), surfaces[0]);
check("the darkest gradient stop is kept", Math.round(dark.red), 23);
const light = surfaces.reduce((best, s) => (relativeLuminance(s) > relativeLuminance(best) ? s : best), surfaces[0]);
// The nearer element paints the gradient, so the white base underneath is not a surface text can sit on. A walk
// that kept it would grade chrome text against a paper that is never visible and report a false pass.
check("a nearer gradient covers the white base", Math.round(light.red), 53);
const covered = surfacesFromChain([{ bg: "rgba(0, 0, 0, 0)", image: "none" }, { bg: "rgb(255, 255, 255)", image: "" }]);
check("an element that paints nothing keeps the base", Math.round(covered[0].red), 255);
const stacked = surfacesFromChain([{ bg: "rgba(26, 39, 54, 1)", image: "" }, { bg: "rgb(17, 26, 39)", image: "" }]);
check("an opaque nearer layer is the surface", Math.round(stacked[0].red), 26);

const whiteInk = flatten("rgb(255, 255, 255)", chain);
check("white text on a gradient is graded against its lighter stop", whiteInk.ratio, 9.03, 0.2);
const blackInk = flatten("rgb(0, 0, 0, 0.5)", chain);
check("semi-transparent ink composites before it is graded", blackInk.ratio > 1 && blackInk.ratio < 21, true);
check("unparseable ink is an error, not a zero", flatten("not a colour", chain).error !== undefined, true);
check("an empty chain still has the white canvas", flatten("rgb(0, 0, 0)", []).ratio, 21, 0.001);

// The titlebar pair, read out of the shipped stylesheet instead of typed: run 50782596960 measured the wordmark as
// #111111 on the modern bar at 1.26:1, because `.cp-p6 .cp-titlebar` carries the workbench ink and the layered rule
// replaced only the background. These cases hold the repair to the arithmetic that justified it: white clears AA on
// every stop of every declared bar, and the ink that shipped before the repair does not.
// Every case below reads `apps/web/styles.css`, which is the copy the preview serves and therefore the copy the
// witness measures. The published asset is `apps/web/public/styles.css`, and the repo pins the two to the same
// bytes twice over (`workspace-modal-register-css.test.ts`, `workspace-presentation-css.test.ts`). Those two legs
// were red for the three pushes before this case existed, because every gate in this unit reads the served copy:
// a repair that lives only there never reaches a user. So the mirror is compared byte for byte first.
const served = readFileSync(path.join(repo, "apps/web/styles.css"));
check("the published stylesheet is the served one, byte for byte",
  served.equals(readFileSync(path.join(repo, "apps/web/public/styles.css"))), true);
const sheet = served.toString("utf8");
// `gradientStops` reads what `getComputedStyle` returns, and a browser answers every colour in `rgb()` form. The
// sheet writes hex, so the gate normalises the same way before handing the value over — otherwise the gradient
// collapses to no stops and every pair below is graded against the white canvas.
const toComputed = (raw) => raw.replace(/#([0-9a-f])([0-9a-f])([0-9a-f])\b/gi,
  (_, r, g, b) => `rgb(${parseInt(r + r, 16)}, ${parseInt(g + g, 16)}, ${parseInt(b + b, 16)})`)
  .replace(/#([0-9a-f]{6})\b/gi, (_, h) => `rgb(${parseInt(h.slice(0, 2), 16)}, ${parseInt(h.slice(2, 4), 16)}, ${parseInt(h.slice(4, 6), 16)})`);
const bars = [...sheet.matchAll(/--skin-titlebar:\s*(linear-gradient\([^)]*\))/g)].map((match) => toComputed(match[1]));
check("the sheet still declares one bar per skin", bars.length >= 6, true);
check("a bar in the sheet's own notation has stops", gradientStops("linear-gradient(180deg, #1b4473, #0f2747)").length, 0);
for (const [index, bar] of bars.entries()) {
  const onWhite = flatten("rgb(255, 255, 255)", [{ bg: "rgba(0, 0, 0, 0)", image: bar }]);
  check(`white titlebar ink clears AA on bar ${index + 1}`, onWhite.ratio >= 4.5, true);
}
const onNavy = flatten("rgb(17, 17, 17)", [{ bg: "rgba(0, 0, 0, 0)", image: toComputed("linear-gradient(180deg, #1b4473, #0f2747)") }]);
check("the pre-repair ink is what CI measured", Math.round(onNavy.ratio * 100) / 100, 1.26, 0.01);
const layeredRule = /html\[data-cubi-theme-surface="layered"\] \.cp-titlebar \{([^}]*)\}/.exec(sheet);
check("the shipped layered titlebar rule paints its own ink", /color:\s*var\(--skin-titlebar-text/.test(layeredRule?.[1] ?? ""), true);
check("every layered skin declares the ink it paints", (sheet.match(/--skin-titlebar-text:/g) ?? []).length >= 5, true);

// The second CI red (run 50786253354) was the same miss on two other surfaces: the window tab label kept the
// classic workbench ink #111111 on graphite's #1a2736 (measured 1.25:1) and the Activity Details head kept
// #1f2d3d on graphite's #202f40 (measured 1.03:1). The cases below read the palettes out of the shipped sheet,
// so a repair that only passes in the unit test's own copy of the colours is caught here too.
const blocks = new Map([...sheet.matchAll(/html\[data-cubi-theme="([^"]+)"\] \{([\s\S]*?)\}/g)].map((match) => [match[1], match[2]]));
const token = (block, name) => {
  const found = new RegExp(name + ":\\s*([^;]+);").exec(block ?? "");
  return found ? toComputed(found[1].trim()) : "";
};
check("every layered skin carries a palette block", ["modern", "graphite", "arctic", "copper", "midnight"]
  .filter((name) => !blocks.has(name)).join(","), "");
const pairedInk = (selector) => {
  const rule = new RegExp("html\\[data-cubi-theme-surface=\"layered\"\\] " + selector.replace(/[.*+?^${}()|[\]\\]/g, (c) => "\\" + c) + "[^{}]*\\{([^}]*)\\}").exec(sheet);
  return rule?.[1] ?? "";
};
check("the shipped tab label rule pairs an ink", /color:\s*var\(--skin-/.test(pairedInk(".cp-p6 .cp-window-tab-label")), true);
check("the shipped tab close rule pairs an ink", /color:\s*var\(--skin-/.test(pairedInk(".cp-p6 .cp-window-tab-close")), true);
check("the shipped details head rule pairs an ink", /color:\s*var\(--skin-/.test(pairedInk(".cp-p6 .cp-details-head h2")), true);
check("the shipped activity heading rule pairs an ink", /color:\s*var\(--skin-/.test(pairedInk(".cp-p6 .cp-activity-details-heading h2")), true);
check("the shipped activity note rule pairs an ink", /color:\s*var\(--skin-/.test(pairedInk(".cp-p6 .cp-activity-details-heading span")), true);
// The third CI red (run 50797296728) is the same miss read from the other side: the label ink had been
// paired to the skin, but the chip it sits on kept the workbench block's own #edf1f6 (styles.css:7746), so
// graphite painted #edf4fb text on a #edf1f6 patch — the 1.02:1 below, recomputed from the two colours the
// run printed. Re-inking a surface nobody re-papered is not a repair, so the sheet has to re-paper the chip
// and stop the close glyph from painting a second patch of classic chrome inside it.
check("CI measured the light chip under a re-inked label",
  Math.round(flatten("rgb(237, 244, 251)", [{ bg: "rgb(237, 241, 246)", image: "none" }]).ratio * 100) / 100, 1.02, 0.02);
check("the shipped chip rule re-papers the chip", /background:\s*var\(--skin-/.test(pairedInk(".cp-p6 .cp-window-tab")), true);
check("the shipped close rule stops painting its own patch",
  /background:\s*transparent/.test(pairedInk(".cp-p6 .cp-window-tab-item .cp-window-tab-close")), true);
// The two numbers the run printed, recomputed from the colours it printed with them.
check("CI measured the unpaired tab ink on graphite", Math.round(flatten("rgb(17, 17, 17)", [{ bg: "rgb(26, 39, 54)", image: "none" }]).ratio * 100) / 100, 1.25, 0.02);
check("CI measured the unpaired details ink on graphite", Math.round(flatten("rgb(31, 45, 61)", [{ bg: "rgb(32, 47, 64)", image: "none" }]).ratio * 100) / 100, 1.03, 0.02);
for (const skin of ["modern", "graphite", "arctic", "copper", "midnight"]) {
  const block = blocks.get(skin) ?? "";
  const inks = [["tab label", "--skin-text"], ["close glyph", "--skin-muted"], ["details head", "--skin-text"], ["activity note", "--skin-muted"]];
  const papers = ["--skin-chrome", "--skin-surface", "--skin-sunken"];
  for (const [label, name] of inks) {
    const ink = token(block, name);
    if (!ink) {
      check(skin + " " + label + " reads a declared ink", name + ":undeclared", name + ":declared");
      continue;
    }
    for (const paper of papers) {
      const stop = token(block, paper);
      if (!stop) {
        check(skin + " " + label + " sits on a declared paper", paper + ":undeclared", paper + ":declared");
        continue;
      }
      const ratio = flatten(ink, [{ bg: stop, image: "none" }]).ratio;
      check(`${skin} ${label} clears AA on ${paper}`, Math.round(ratio * 100) / 100 >= 4.5, true);
    }
  }
}

// The fourth CI red (run 50808445839) is the same class of miss read from a third direction: the tab chip is
// paper, the label is ink, and the selected-row ring is a signal drawn over somebody else's paper. CI measured
// graphite's ring at #4cc8d8 on #d8f3f6 = 1.71:1 (scenario 06) and threw there, because the scenario asserts per
// skin, so midnight never reached the browser; the case below derives midnight's 1.67:1 from the shipped tokens
// instead of from the run, and the contract in workspace-contrast.test.ts grades every skin for that reason.
// The band under the ring is
// the Table Style dialog's paper, which the workbench block falls back to literal white, so the sheet now pairs
// the ring with the dialog's own ink and nests the skin surface under the dialog paper for the branch where no
// presentation exists. Both branches are graded below, per skin, from the tokens the shipped sheet declares.
const bandFallback = toComputed(/\.cp-p6 tr\.is-selected \{ background: var\(--skin-row-selected,\s*([^)]*)\);/.exec(sheet)?.[1] ?? "#eef4fb");
const ringRule = /html\[data-cubi-theme-surface="layered"\] \.cp-p6 #cp-activity-grid tbody tr\.is-selected \{([\s\S]*?)\}/.exec(sheet)?.[1] ?? "";
check("the shipped ring rule takes the table's own ink", /outline-color:\s*var\(--cp-p6-text-color/.test(ringRule), true);
check("the shipped ring rule keeps the skin accent as its fallback", /var\(--skin-selection-outline/.test(ringRule), true);
check("the grid table nests the skin surface under the dialog colour",
  /html\[data-cubi-theme-surface="layered"\] \.cp-p6 #cp-activity-grid table \{\s*\n\s*background: var\(--cp-p6-bg-color, var\(--skin-surface, #ffffff\)\);/.test(sheet), true);
check("the same nesting is the sheet's established idiom for a table presentation",
  (sheet.match(/background: var\(--cp-p6-bg-color, var\(--skin-surface/g) ?? []).length >= 3, true);
check("the wrap under the grid already painted a skin surface",
  /html\[data-cubi-theme-surface="layered"\] \.cp-p6 \.cp-table-wrap \{ background: var\(--skin-surface\);/.test(sheet), true);
// The number that makes the diagnosis reproducible, recomputed from the colours the run printed, plus the
// same arithmetic applied to the skin the run never reached. The second case has no witness behind it: it is
// derived, and it is labelled derived so a later reader does not mistake it for a CI measurement.
const graphiteTint = token(blocks.get("graphite"), "skin-row-selected");
check("CI measured the accent ring on the dialog paper (graphite)",
  Math.round(flatten(token(blocks.get("graphite"), "skin-selection-outline"), [{ bg: graphiteTint, image: "none" }]).ratio * 100) / 100, 1.71, 0.02);
const midnightTint = token(blocks.get("midnight"), "skin-row-selected");
check("derived, not measured: midnight's own tokens give the same miss at 1.67:1",
  Math.round(flatten(token(blocks.get("midnight"), "skin-selection-outline"), [{ bg: midnightTint, image: "none" }]).ratio * 100) / 100, 1.67, 0.02);
for (const skin of ["modern", "graphite", "arctic", "copper", "midnight"]) {
  const block = blocks.get(skin) ?? "";
  const tint = token(block, "skin-row-selected") || bandFallback;
  // Branch A: a table presentation exists, so the ring is the dialog's ink on the dialog's paper.
  const bandOnDialog = flatten("rgb(36, 54, 75)", [{ bg: tint, image: "none" }]);
  check(`${skin} dialog ink clears 3:1 on the selected band`, Math.round(bandOnDialog.ratio * 100) / 100 >= 3, true);
  // Branch B: no presentation, so the grid paints the skin surface and the accent returns on top of it.
  const surface = token(block, "skin-surface");
  const accent = token(block, "skin-selection-outline");
  const bandOnSkin = flatten(accent, [{ bg: tint, image: "none" }, { bg: surface, image: "none" }]);
  check(`${skin} accent clears 3:1 on the skin's own band`, Math.round(bandOnSkin.ratio * 100) / 100 >= 3, true);
}

/* ---------------------------------------------------------------- the fifth repair, and the instrument gap -------------------------- */

// Run 50822151805 passed scenarios 00-06 and died on 07 with `classic: --cp-ui-critical="#c0392b" is not a painted
// colour (unparseable_ink:#c0392b)`. That was the instrument, not the product: `getComputedStyle(root)
// .getPropertyValue("--token")` answers with the token's *authored* text, so hex reaches the walk while every
// computed property arrives as rgb(). The parser now reads both, and the cases below pin the equivalence to CSS
// Colour Level 4's own expansion rules rather than to whatever the parser returns.
check("hex #c0392b is the rgb the browser paints", [parseCssColor("#c0392b")?.red, parseCssColor("#c0392b")?.green,
  parseCssColor("#c0392b")?.blue].join(","), "192,57,43");
check("an authored hex equals its substituted form",
  contrastRatio(parseCssColor("#c0392b"), rgb("rgb(255, 255, 255)")),
  contrastRatio(rgb("rgb(192, 57, 43)"), rgb("rgb(255, 255, 255)")), 0.0001);
check("the three-digit hash repeats its digits", [parseCssColor("#abc")?.red, parseCssColor("#abc")?.green,
  parseCssColor("#abc")?.blue].join(","), "170,187,204");
check("a four-digit hash carries alpha", parseCssColor("#f0a3")?.alpha, 51 / 255, 0.001);
check("an eight-digit hash carries alpha", parseCssColor("#1b447380")?.alpha, 128 / 255, 0.001);
check("a six-digit hash stays opaque", parseCssColor("#1b4473")?.alpha, 1, 0.0001);
// The parser is deliberately not a CSS resolver: what it cannot name it refuses, so a token that never became a
// colour still stops the walk instead of being guessed.
check("an unresolvable var() stays an error", flatten("var(--skin-text)", chain).error !== undefined, true);
check("a wrong-length hash stays an error", flatten("#12345", chain).error !== undefined, true);
check("a colour keyword stays an error", flatten("white", chain).error !== undefined, true);
// `gradientStops` still reads only rgb() because it is fed `background-image`, which the browser always substitutes.
check("a gradient written in hex still has no stops", gradientStops("linear-gradient(180deg, #1b4473, #0f2747)").length, 0);

// Scenario 07 is the only place the walk grades tokens, so the gate grades the same tokens over the same chain the
// page builds (`--skin-surface` over `--skin-bg`), from the shipped sheet, for all six skins. The floors come from
// what the sheet paints with each token - fills, glyphs and 3px stripes at 3:1, message and status text at 4.5:1 -
// and the split is written out in the harness and in workspace-contrast.test.ts, which agree token for token.
const rootBlock = /:root \{([\s\S]*?)\n\}/.exec(sheet)?.[1] ?? "";
const signal = (skin, name) => token(blocks.get(skin) ?? "", name) || token(rootBlock, name) || token(sheet, name);
const SC07_UI = ["cp-ui-bar", "cp-ui-milestone", "cp-ui-critical", "cp-ui-summary", "cp-ui-primary"];
const SC07_TEXT = ["cp-success", "cp-warning", "cp-error", "cp-ui-status", "cp-ui-primary-strong"];
// `token()` above hands back a *normalised* value, because the rest of the gate feeds it to the same arithmetic the
// browser runs on substituted colours. That is the wrong shape for the premise check below, which has to see what the
// sheet actually typed: a normaliser cannot tell a literal from an alias, and an alias is the one thing that would
// split the authored text from the painted value silently. So this reads the declaration characters.
const typed = (block, name) => {
  const found = new RegExp(name + ":\\s*([^;]+);").exec(block ?? "");
  return found ? found[1].trim() : "";
};
const typedSignal = (skin, name) => typed(blocks.get(skin) ?? "", name) || typed(rootBlock, name) || typed(sheet, name);
for (const skin of ["classic", "modern", "graphite", "arctic", "copper", "midnight"]) {
  const block = blocks.get(skin) ?? "";
  const chain07 = [{ bg: token(block, "skin-surface") || signal(skin, "skin-surface"), image: "none" },
    { bg: token(block, "skin-bg") || signal(skin, "skin-bg"), image: "none" }];
  for (const name of [...SC07_UI, ...SC07_TEXT]) {
    const authored = signal(skin, name);
    check(`${skin} --${name} is declared`, authored.length > 0, true);
    // The premise under scenario 07's painted read. The harness now grades the *used* value off a probe inside the
    // shell and requires it to agree with this authored text; the two can only be held to agreeing while the sheet
    // authors a literal colour. A token that aliases to another token, or reaches for a keyword this walk cannot
    // name, would split the readings somewhere no static gate looks - so the static half is checked here.
    const literal = typedSignal(skin, name);
    check(`${skin} --${name} is typed as a literal colour`, /^#[0-9a-f]{3,8}$/i.test(literal), true);
    // And the two readings agree on arithmetic here exactly as they have to agree in the browser: the characters the
    // sheet typed and the colour the walk grades are one colour, not two that happen to look alike in the report.
    check(`${skin} --${name} typed and substituted name one colour`,
      Boolean(parseCssColor(literal)) && contrastRatio(parseCssColor(literal), parseCssColor(authored)) === 1, true);
    const flat = flatten(authored, chain07);
    check(`${skin} --${name} resolves for the walk`, flat.error === undefined, true);
    const floor = SC07_UI.includes(name) ? 3 : 4.5;
    check(`${skin} --${name} clears ${floor}:1 ${SC07_UI.includes(name) ? "as a signal" : "as text"}`,
      Math.round((flat.ratio ?? 0) * 100) / 100 >= floor, true);
  }
  // A signal that is only tellable apart from its neighbour by its name is not a signal. The amber bar tone is the
  // hardest case: it repaints `--cp-ui-critical` to #d99a00, the warning's own hue, so the two have to stay apart by
  // brightness. This is the constraint that rejected the first mid-amber tried for the dark skins (1.33:1 apart).
  const amberTone = parseCssColor(token(/:root\[data-bar-tone="amber"\] \{([\s\S]*?)\}/.exec(sheet)?.[1] ?? "", "cp-ui-critical"));
  check(`${skin} warning stays tellable from the amber bar tone`,
    contrastRatio(parseCssColor(signal(skin, "cp-warning")), amberTone) >= 1.6, true);
}
// What the sheet shipped before this repair, recomputed from the value its own comment named. Not a CI measurement:
// run 50822151805 never reached the arithmetic because the parser refused the token first.
const lightChain = [{ bg: "#ffffff", image: "none" }];
check("derived, not measured: #A87100 was 4.18:1 as text on white",
  Math.round(flatten("#A87100", lightChain).ratio * 100) / 100, 4.18, 0.02);
check("derived, not measured: the same amber on graphite was 3.62:1",
  Math.round(flatten("#A87100", [{ bg: "#1a2736", image: "none" }]).ratio * 100) / 100, 3.62, 0.02);
check("derived, not measured: the same amber on midnight was 3.76:1",
  Math.round(flatten("#A87100", [{ bg: "#10243a", image: "none" }]).ratio * 100) / 100, 3.76, 0.02);
check("the shipped root amber clears the AA floor it claims", flatten(signal("classic", "cp-warning"), lightChain).ratio >= 4.5, true);
for (const skin of ["graphite", "midnight"]) {
  check(`${skin} lifts the warning amber the way its block lifts its two siblings`,
    /--cp-warning:\s*#[0-9a-f]{6};/.test(blocks.get(skin) ?? ""), true);
}

/* ---------------------------------------------------------------- the sixth repair: the placeholder ink -------------------------- */

// Run 50911258153 cleared 00-10 and died on 11 with `dark skin text Not available=2.88 below 4.5`. The wording
// pointed the next fix at the dark skins; the arithmetic sent it back to the sheet. The element owns no paper: an
// ordinary field paints the white box (.cp-detail-value) and the identity variant strips that box away
// (.cp-detail-identity-field .cp-detail-value { background: transparent }) so it sits on the strip's own
// #f7f9fc (.cp-p6 .cp-detail-identity). Both papers are light in every skin, which is why the repair is one
// root token rather than the per-skin lift the warning amber needed.
const fieldPaper = /(^|\n)\.cp-detail-value \{[^}]*background:\s*(#[0-9a-f]{3,8});/.exec(sheet)?.[2] ?? "";
const stripPaper = /(^|\n)\.cp-p6 \.cp-detail-identity \{[^}]*background:\s*(#[0-9a-f]{3,8});/.exec(sheet)?.[2] ?? "";
const placeholderInk = typed(sheet, "cp-ui-detail-empty");
const emptyRuleInk = /\.cp-p6 \.cp-detail-value\.is-empty \{\s*color:\s*([^;]+);/.exec(sheet)?.[1] ?? "";
const plainRuleInk = /(^|\n)\.cp-detail-value\.is-empty \{\s*color:\s*([^;]+);/.exec(sheet)?.[2] ?? "";
const valueInk = /(^|\n)\.cp-p6 \.cp-detail-value \{\s*color:\s*(#[0-9a-f]{3,8});/.exec(sheet)?.[2] ?? "";
check("the field box still paints its own paper", fieldPaper.toLowerCase(), "#fff");
check("the identity strip still paints its own paper", stripPaper.toLowerCase(), "#f7f9fc");
check("the value ink the placeholder has to stay apart from", valueInk.toLowerCase(), "#1f2d3d");
check("the placeholder token is typed as a literal colour", /^#[0-9a-f]{3,8}$/i.test(placeholderInk), true);
check("the p6 empty rule reads the token, not a copy of it", /--cp-ui-detail-empty/.test(emptyRuleInk), true);
check("the plain empty rule reads the token too", /--cp-ui-detail-empty/.test(plainRuleInk), true);
// What the run measured, recomputed from the two colours it printed. The scenario name blamed graphite; the pair
// is skin-independent, which is the whole reason this section grades light papers on all six skins.
check("run 50911258153 measured #8a95a3 on the strip at 2.88:1",
  Math.round(flatten("#8a95a3", [{ bg: "#f7f9fc", image: "none" }]).ratio * 100) / 100, 2.88, 0.01);
check("the same grey on the field box was 3.04:1",
  Math.round(flatten("#8a95a3", [{ bg: "#ffffff", image: "none" }]).ratio * 100) / 100, 3.04, 0.01);
check("and the other rule's grey was 2.62:1",
  Math.round(flatten("#97a1ae", [{ bg: "#ffffff", image: "none" }]).ratio * 100) / 100, 2.62, 0.01);
for (const skin of ["classic", "modern", "graphite", "arctic", "copper", "midnight"]) {
  const ink = signal(skin, "cp-ui-detail-empty");
  check(`${skin} --cp-ui-detail-empty resolves`, parseCssColor(ink) !== null, true);
  check(`${skin} --cp-ui-detail-empty is the shipped token, not a skin override`,
    Boolean(parseCssColor(ink)) && contrastRatio(parseCssColor(ink), parseCssColor(placeholderInk)) === 1, true);
  check(`${skin} placeholder clears AA on the field box`,
    flatten(ink, [{ bg: fieldPaper, image: "none" }]).ratio >= 4.5, true);
  check(`${skin} placeholder clears AA on the identity strip`,
    flatten(ink, [{ bg: stripPaper, image: "none" }]).ratio >= 4.5, true);
  // A placeholder that reads exactly like data is the other way to fail this pair, and a repair that darkened the
  // grey to the value ink to clear the floor would pass every ratio above.
  check(`${skin} placeholder stays tellable from a real value`,
    contrastRatio(parseCssColor(ink), parseCssColor(valueInk)) >= 1.6, true);
  check(`${skin} placeholder stays lighter than a real value`,
    relativeLuminance(parseCssColor(ink)) > relativeLuminance(parseCssColor(valueInk)), true);
}
check("PLANT the grey CI measured is refused as AA text",
  flatten("#8a95a3", [{ bg: "#f7f9fc", image: "none" }]).ratio >= 4.5, false);
check("PLANT a placeholder inked like a value is refused as tellable",
  contrastRatio(parseCssColor("#1f2d3d"), parseCssColor(valueInk)) >= 1.6, false);

// Planted disagreement: the same call with a value the reference set does not support must be reported as a failure.
check("PLANT 21:1 typed as 12:1 is refused", contrastRatio(rgb("rgb(0, 0, 0)"), rgb("rgb(255, 255, 255)")) === 12, false);
check("PLANT gradient collapse is refused", surfacesFromChain(chain).length === 1, false);
check("PLANT an aliased token is refused as authored text", /^#[0-9a-f]{3,8}$/i.test("var(--cp-blue)"), false);
console.log(`ARITH ${pass}/${pass + fail} reference cases pass; failures=${fail}`);
process.exit(fail ? 1 : 0);
