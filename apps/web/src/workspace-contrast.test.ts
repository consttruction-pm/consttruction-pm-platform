/**
 * WS-010: light/dark contrast, status-signal collision and palette consistency.
 *
 * The assertions read `styles.css` itself instead of a copy of the colours, so a
 * token edited in the stylesheet cannot silently keep a passing test. Everything
 * here is arithmetic on the shipped file: the palettes are merged the way the
 * cascade merges them, translucent layers are composited over the surface of the
 * skin that uses them, and the ratios are WCAG 2.1.
 */
import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";
import {
  AA_LARGE_OR_UI, AA_TEXT, DEFAULT_SKIN,
  backdrops, collides, composite, compareSpecificity, contrastRatio, cssBlocks, effectiveDeclaration, hsl,
  missingSkinTokens, mix, optionOverrides,
  paletteFor, paletteWithOption, parseColor, relativeLuminance, resolvePaintStops, resolveToken, resolveValue,
  skinTokenUniverse, specificity, themedSkins, undeclaredUsages, type Rgb,
} from "./workspace-contrast.js";
import { WORKSPACE_THEME_IDS, DEFAULT_WORKSPACE_THEME, applyWorkspaceTheme } from "./workspace-theme.js";

const LAYERED_SURFACE_ATTR = "data-cubi-theme-surface";
const COLOR_SCHEME_ATTR = "data-cubi-color-scheme";

const css = readFileSync(new URL("../styles.css", import.meta.url), "utf8");
const WHITE: Rgb = { red: 255, green: 255, blue: 255, alpha: 1 };

/** `#rrggbb` for the message, so a failure names the colour it measured. */
const hex = (color: Rgb | null): string => color === null ? "UNDECLARED"
  : "#" + [color.red, color.green, color.blue].map((v) => Math.round(v).toString(16).padStart(2, "0")).join("");

const palettes = new Map<string, Record<string, string>>(WORKSPACE_THEME_IDS.map((skin) => [skin, paletteFor(css, skin)]));
const surfaceOf = (skin: string): Rgb => resolveToken(palettes.get(skin)!, "--skin-surface", WHITE)!;

test("the stylesheet declares exactly the skins the theme picker offers", () => {
  assert.deepEqual(themedSkins(css), WORKSPACE_THEME_IDS.filter((skin) => skin !== DEFAULT_SKIN));
  assert.equal(DEFAULT_WORKSPACE_THEME, DEFAULT_SKIN);
});

test("colour arithmetic follows WCAG 2.1", () => {
  assert.equal(contrastRatio(WHITE, { red: 0, green: 0, blue: 0, alpha: 1 }), 21);
  assert.equal(contrastRatio(WHITE, WHITE), 1);
  assert.ok(Math.abs(contrastRatio(parseColor("#767676")!, WHITE) - 4.54) < 0.01);
  assert.equal(relativeLuminance(WHITE), 1);
  assert.equal(relativeLuminance({ red: 0, green: 0, blue: 0, alpha: 1 }), 0);
  const half = composite({ red: 0, green: 0, blue: 0, alpha: 0.5 }, WHITE);
  assert.deepEqual([half.red, half.green, half.blue], [127.5, 127.5, 127.5]);
  assert.deepEqual(parseColor("#abc"), { red: 170, green: 187, blue: 204, alpha: 1 });
  assert.deepEqual(parseColor("rgba(10, 20, 30, .5)"), { red: 10, green: 20, blue: 30, alpha: 0.5 });
  assert.equal(parseColor("linear-gradient(#fff, #000)"), null);
  // colour-mix and nested var() are what the activity bands are built from, so the
  // arithmetic is checked against hand-computed values before any file is measured.
  const palette = { "--paper": "#ffffff", "--band": "#57431f", "--row": "var(--paper, #000)" };
  const white = parseColor("#ffffff")!;
  /** Rounded channel triple, because `color-mix` is float arithmetic. */
  const rgb = (color: Rgb | null) => color === null ? null
    : [color.red, color.green, color.blue].map((v) => Math.round(v * 10) / 10);
  assert.deepEqual(rgb(mix(white, parseColor("#000000")!, 0.5)), [127.5, 127.5, 127.5]);
  assert.deepEqual(rgb(resolveValue("color-mix(in srgb, #ffffff 70%, #57431f 30%)", palette, white)),
    [204.6, 198.6, 187.8]);
  assert.deepEqual(resolveValue("var(--row)", palette, white), white);
  assert.deepEqual(rgb(resolveValue(
    "color-mix(in srgb, var(--cp-p6-bg-color, var(--skin-surface, #fff)) 30%, var(--band) 70%)", palette, white)),
  [137.4, 123.4, 98.2]);
  assert.equal(resolveValue("var(--nope, nope)", palette, white), null);
});

/**
 * The tool is only evidence if its numbers are the published ones. These ratios are the
 * WebAIM/WCAG reference values for the same pairs, measured here from the stylesheet's
 * own arithmetic; a drift in the luminance curve fails this before it can fail a skin.
 */
test("measured ratios match the published WCAG reference values", () => {
  const golden: Array<[string, string, number]> = [
    ["#000000", "#ffffff", 21],
    ["#767676", "#ffffff", 4.54],
    ["#949494", "#ffffff", 3.03],
    ["#ffffff", "#0000ff", 8.59],
    ["#ffff00", "#0000ff", 8.00],
    ["#777777", "#bbbbbb", 2.33],
    ["#f8fdff", "#57431f", 9.20],
  ];
  for (const [first, second, published] of golden) {
    const measured = contrastRatio(parseColor(first)!, parseColor(second)!);
    assert.ok(Math.abs(measured - published) <= 0.02,
      `${first} on ${second}: tool says ${measured.toFixed(2)}:1, the published value is ${published}:1`);
  }
  // The ladder values the fix was chosen for, cross-checked against a second
  // implementation of the same spec (docs/workspace/evidence/.../ws-010-tool-validation-python.txt).
  assert.ok(contrastRatio(parseColor("#000000")!, parseColor("#b3aa9b")!) >= AA_TEXT);
  assert.ok(contrastRatio(parseColor("#000000")!, parseColor("#ad9766")!) >= AA_TEXT);
});

/**
 * The cascade half of the tool, measured against the weights the specification publishes
 * rather than against this stylesheet. Without it the shadowing test below would only
 * prove that the tool agrees with itself.
 */
test("selector weights match the published cascade reference", () => {
  const golden: Array<[string, [number, number, number]]> = [
    ["*", [0, 0, 0]],
    ["li", [0, 0, 1]],
    ["ul li", [0, 0, 2]],
    ["ul.top-list", [0, 1, 1]],
    ["ul > li", [0, 0, 2]],
    ["#main-navigation", [1, 0, 0]],
    ["li.level_2", [0, 1, 1]],
    ["body .page-section > .card__title", [0, 2, 1]],
    ["ul li:first-child a:hover", [0, 2, 3]],
    ["#main-navigation ul.menu > li", [1, 1, 2]],
    ["tr:nth-child(even)", [0, 1, 1]],
    ["tbody tr:nth-child(2n + 1) td", [0, 1, 3]],
    ["li:not(.active)", [0, 1, 1]],
    // `:not()` itself weighs nothing; only its argument does, and an argument that is
    // itself a pseudo-class is no heavier than the plain one.
    ["li:not(:first-child)", [0, 1, 1]],
    [":where(.a, #b)", [0, 0, 0]],
    [":is(h2, h3)", [0, 0, 1]],
    ["h1 :is(.a, #b)", [1, 0, 1]],
    ["a::before", [0, 0, 2]],
    ["[data-cubi-theme=\"graphite\"]", [0, 1, 0]],
    ["ul li, ol li", [0, 0, 2]],
    ["#a, .b.c.d", [1, 0, 0]],
  ];
  for (const [selector, published] of golden) {
    assert.deepEqual(specificity(selector), published, `${selector} weighs the wrong cascade`);
  }
  assert.equal(compareSpecificity("#a", ".b.c"), 1);
  assert.equal(compareSpecificity(".a", "#z"), -1);
  assert.equal(compareSpecificity("ul li", "div span"), 0);
  // The pair that hid the filter band: equal weight, so document order decides, and the
  // tool has to report the tie instead of guessing from the file.
  assert.equal(compareSpecificity(
    'html[data-cubi-theme-surface="layered"] .cp-p6 #cp-activity-grid tbody tr.is-filter-match td',
    'html[data-cubi-theme-surface="layered"] .cp-p6 #cp-activity-grid tbody tr:nth-child(even) td'), 0);
});

test("collision detection separates look-alikes from opposites", () => {
  assert.equal(collides(parseColor("#d99a00")!, parseColor("#D99A00")!), true);
  assert.equal(collides(parseColor("#c0392b")!, parseColor("#2f5fa8")!), false);
  // Greys carry no hue signal, so only a luminance gap can separate them.
  assert.equal(collides(parseColor("#bbbbbb")!, parseColor("#cccccc")!), true);
  assert.equal(collides(parseColor("#222222")!, parseColor("#cccccc")!), false);
});

/**
 * Body-text pairs. Pairs whose tokens a skin does not declare are skipped here on
 * purpose: the coverage test below proves that such a token is genuinely not
 * needed by that skin, so the contrast loop can stay about colour alone.
 */
const TEXT_PAIRS: Array<[string, string]> = [
  ["--skin-text", "--skin-bg"], ["--skin-text", "--skin-surface"], ["--skin-text", "--skin-sunken"],
  ["--skin-text", "--skin-chrome"], ["--skin-text", "--skin-header"], ["--skin-text", "--skin-statusbar"],
  ["--skin-text", "--skin-selection"], ["--skin-text", "--skin-menu-bg"], ["--skin-text", "--skin-details-bg"],
  ["--skin-muted", "--skin-bg"], ["--skin-muted", "--skin-surface"], ["--skin-muted", "--skin-chrome"],
  ["--skin-muted", "--skin-header"],
  ["--skin-accent", "--skin-bg"], ["--skin-accent", "--skin-surface"],
  ["--skin-accent-strong", "--skin-surface"],
  ["--skin-selected-text", "--skin-row-selected"], ["--skin-grid-text", "--skin-grid-head"],
  ["--skin-text", "--skin-row-stripe"], ["--skin-text", "--skin-row-hover"],
  ["--skin-text", "--skin-filter-match"], ["--skin-selected-text", "--skin-filter-selected"],];

test("every skin keeps its text at WCAG AA against the surfaces it paints", () => {
  for (const skin of WORKSPACE_THEME_IDS) {
    const palette = palettes.get(skin)!;
    for (const [fgToken, bgToken] of TEXT_PAIRS) {
      const fg = resolveToken(palette, fgToken, surfaceOf(skin));
      if (fg === null) continue; // not declared by this skin -- covered elsewhere
      const backdrops = [bgToken].flatMap((token) => backdropsOf(palette, token, skin));
      for (const bg of backdrops) {
        const ratio = contrastRatio(fg, bg);
        assert.ok(ratio >= AA_TEXT,
          `${skin}: ${fgToken} ${hex(fg)} on ${bgToken} ${hex(bg)} is ${ratio.toFixed(2)}:1, needs ${AA_TEXT}:1`);
      }
    }
  }
});

/** Flat colours a backdrop token can paint, so gradients are judged on every stop. */
function backdropsOf(palette: Record<string, string>, token: string, skin: string): Rgb[] {
  const surface = surfaceOf(skin);
  const raw = palette[token];
  if (raw === undefined) return [];
  if (!/gradient\(/i.test(raw)) {
    const flat = resolveToken(palette, token, surface);
    return flat ? [flat] : [];
  }
  const stops = [...raw.matchAll(/(#[0-9a-f]{3,8}\b|rgba?\([^)]*\))/gi)]
    .map((match) => parseColor(match[1]))
    .filter((color): color is Rgb => color !== null)
    .map((color) => (color.alpha < 1 ? composite(color, surface) : color));
  return stops.length ? stops : [surface];
}

/**
 * Status signals the user has to read as *meaning*: the critical path, the summary
 * bar, ordinary bars, milestones, the primary action and the status ink. The
 * deliberately faint layers -- `--cp-ui-node`, `--cp-ui-nonwork`, `--cp-ui-selected`
 * and the row stripes -- are excluded: they are background shading whose boundary
 * comes from a border, and WCAG 1.4.11 does not grade incidental decoration.
 *
 * `--cp-ui-primary` is in the 3:1 list because that is what the sheet paints with it: a 15px toolbar glyph
 * (styles.css:3938), a dialog button fill (:4050), a nav glyph and a focus outline. The same hue as *text* is a
 * different token, `--cp-ui-primary-strong` (:3941, :4291, :4724), and it is graded at the text floor below.
 * `--cp-warning` sits in the text list even though it is also the 3px card stripe at :1402, because the stricter
 * of a token's two duties is the one that governs it.
 */
const SIGNAL_3TO1 = ["--cp-ui-critical", "--cp-ui-summary", "--cp-ui-bar", "--cp-ui-milestone", "--cp-ui-primary"];
const SIGNAL_45_TEXT = ["--cp-ui-status", "--cp-success", "--cp-error", "--cp-warning", "--cp-ui-primary-strong"];

test("status signals stay visible on light and dark skins alike", () => {
  for (const skin of WORKSPACE_THEME_IDS) {
    const palette = palettes.get(skin)!;
    const surface = surfaceOf(skin);
    for (const token of SIGNAL_3TO1) {
      const color = resolveToken(palette, token, surface);
      assert.ok(color, `${skin}: ${token} is undeclared`);
      const ratio = contrastRatio(color!, surface);
      assert.ok(ratio >= AA_LARGE_OR_UI,
        `${skin}: ${token} ${hex(color)} on surface ${hex(surface)} is ${ratio.toFixed(2)}:1, needs ${AA_LARGE_OR_UI}:1`);
    }
    for (const token of SIGNAL_45_TEXT) {
      const color = resolveToken(palette, token, surface);
      assert.ok(color, `${skin}: ${token} is undeclared`);
      const ratio = contrastRatio(color!, surface);
      assert.ok(ratio >= AA_TEXT,
        `${skin}: ${token} ${hex(color)} as text on ${hex(surface)} is ${ratio.toFixed(2)}:1, needs ${AA_TEXT}:1`);
    }
  }
});

test("the dark skins are the ones the palette is actually dark on", () => {
  const inferred = WORKSPACE_THEME_IDS.filter((skin) => {
    const palette = palettes.get(skin)!;
    return relativeLuminance(resolveToken(palette, "--skin-bg", WHITE)!) <
      relativeLuminance(resolveToken(palette, "--skin-text", WHITE)!);
  });
  const declared: string[] = [];
  for (const skin of WORKSPACE_THEME_IDS) {
    const root = stubRoot();
    applyWorkspaceTheme(skin, root as unknown as HTMLElement);
    if (root.attributes.get("data-cubi-color-scheme") === "dark") declared.push(skin);
  }
  assert.deepEqual(inferred, declared,
    "a skin whose text is lighter than its page must be declared dark, or the browser paints light-form controls on it");
  assert.deepEqual(declared, ["graphite", "midnight"]);
  // The layered block paints `color-scheme: light` on every skin, so the dark
  // declaration has to be the one a browser ends up with, or native controls
  // (scrollbars, selects, date pickers) come back light on a graphite surface.
  const layered = effectiveDeclaration(css, /^html\[data-cubi-theme-surface="layered"\]$/, "color-scheme");
  const dark = effectiveDeclaration(css, /^html\[data-cubi-color-scheme="dark"\]$/, "color-scheme");
  assert.equal(layered?.value, "light", "the layered block is the light baseline");
  assert.equal(dark?.value, "dark",
    "html[data-cubi-color-scheme=\"dark\"] must win, otherwise applyWorkspaceTheme's attribute paints nothing");
});

test("layered skins get the layered surface attribute and classic does not", () => {
  for (const skin of WORKSPACE_THEME_IDS) {
    const root = stubRoot();
    applyWorkspaceTheme(skin, root as unknown as HTMLElement);
    if (skin === DEFAULT_SKIN) assert.equal(root.attributes.has(LAYERED_SURFACE_ATTR), false);
    else assert.equal(root.attributes.get(LAYERED_SURFACE_ATTR), "layered");
  }
});

/** Two rows cannot mean different things if a user cannot tell their colours apart. */
const CHANNELS: Array<[string, string[]]> = [
  ["gantt bar fill", ["--cp-ui-critical", "--cp-ui-summary", "--cp-ui-bar", "--cp-ui-milestone"]],
  ["message text", ["--cp-success", "--cp-warning", "--cp-error"]],
  ["filter ladder", ["--skin-filter-match", "--skin-filter-selected"]],
];

test("no two status signals inside one channel are tellable apart only by name", () => {
  const variants = WORKSPACE_THEME_IDS.flatMap((skin) =>
    [skin, ...Object.keys(optionOverrides(css)).map((option) => `${skin}+${option}`)]);
  for (const variant of variants) {
    const [skin, option] = variant.split("+");
    const palette = option ? paletteWithOption(css, skin, option) : paletteFor(css, skin);
    const surface = resolveToken(palette, "--skin-surface", WHITE)!;
    for (const [channel, tokens] of CHANNELS) {
      for (let i = 0; i < tokens.length; i += 1) {
        for (let j = i + 1; j < tokens.length; j += 1) {
          const a = resolveToken(palette, tokens[i], surface);
          const b = resolveToken(palette, tokens[j], surface);
          if (!a || !b) continue; // the row-background ladder is layered-only
          assert.equal(collides(a, b), false,
            `${variant}: ${channel} -- ${tokens[i]} ${hex(a)} and ${tokens[j]} ${hex(b)} sit ` +
            `${contrastRatio(a, b).toFixed(2)}:1 apart at hues ${hsl(a).hue.toFixed(0)}/${hsl(b).hue.toFixed(0)}`);
        }
      }
    }
  }
});

test("no two status signals anywhere share the identical colour", () => {
  for (const skin of WORKSPACE_THEME_IDS) {
    const palette = palettes.get(skin)!;
    const surface = surfaceOf(skin);
    const seen = new Map<string, string>();
    for (const [, tokens] of CHANNELS) {
      for (const token of tokens) {
        const color = resolveToken(palette, token, surface);
        if (!color) continue;
        const key = hex(color);
        const other = seen.get(key);
        assert.notEqual(other, token, `${skin}: ${token} and ${other} are both ${key}`);
        seen.set(key, token);
      }
    }
  }
});

test("the alternate bar tones change the signal without erasing the warning", () => {
  const tones = Object.entries(optionOverrides(css)).filter(([option]) => option.startsWith("data-bar-tone="));
  assert.ok(tones.length >= 2, "the Bars dialog offers alternate critical tones, so the stylesheet must declare them");
  const defaults = new Map(WORKSPACE_THEME_IDS.map((skin) =>
    [skin, hex(resolveToken(palettes.get(skin)!, "--cp-ui-critical", surfaceOf(skin)))]));
  for (const [option, overrides] of tones) {
    assert.ok(overrides["--cp-ui-critical"], `${option} must actually re-declare the critical tone`);
    for (const skin of WORKSPACE_THEME_IDS) {
      const palette = paletteWithOption(css, skin, option);
      const surface = surfaceOf(skin);
      const critical = resolveToken(palette, "--cp-ui-critical", surface)!;
      const warning = resolveToken(palette, "--cp-warning", surface)!;
      assert.notEqual(hex(critical), hex(warning),
        `${skin}+${option}: the critical bar tone and the warning signal are the same colour`);
      assert.equal(collides(critical, warning), false,
        `${skin}+${option}: ${hex(critical)} bar tone vs ${hex(warning)} warning is ${contrastRatio(critical, warning).toFixed(2)}:1`);
      assert.notEqual(hex(critical), defaults.get(skin),
        `${skin}+${option}: the tone looks identical to the default critical colour, so picking it does nothing`);
    }
  }
  // What the browser actually paints is the *last* flat rule, and on the running
  // preview a critical bar carries the 1px literal edge from the Gantt token block,
  // not the earlier `var(--cp-error)` outline. Two claims survive that fact: the
  // edge may not be derived from the tone the user picks (an amber tone would then
  // erase the only seam), and it has to read as a seam against the fill underneath
  // it. WCAG 1.4.11 itself is carried by the fill-vs-surface rule above.
  const edge = effectiveDeclaration(css, /^\.cp-gantt-bar\.is-critical$/, "outline");
  assert.ok(edge, "critical bars must keep an outline declaration");
  assert.doesNotMatch(edge!.value, /--cp-ui-critical|--cp-bar|--skin-/,
    `${edge!.selector}: the critical bar edge is painted from the tone the user picks (${edge!.value})`);
  const edgeColor = parseColor(edge!.value.replace(/^.*?\b(solid|dashed|dotted)\s+/, ""));
  assert.ok(edgeColor, `the critical bar edge colour ${edge!.value} cannot be measured`);
  for (const skin of WORKSPACE_THEME_IDS) {
    const palette = palettes.get(skin)!;
    const surface = surfaceOf(skin);
    const fill = resolveToken(palette, "--cp-ui-critical", surface)!;
    const seam = contrastRatio(composite(edgeColor!, fill), fill);
    assert.ok(seam >= 1.2,
      `${skin}: the ${edge!.value} edge over ${hex(fill)} is only ${seam.toFixed(2)}:1, so the bar has no visible seam`);
  }
  // The fill itself has to come from the palette token, so a dark skin gets its
  // lifted tone. Per-bar inline `--cp-bar-body` from the Bars dialog is a user
  // setting measured by the dialog tests, not by this stylesheet contract.
  const fill = effectiveDeclaration(css, /^\.cp-gantt-bar\.is-critical$/, "background");
  assert.ok(fill && /--cp-ui-critical/.test(fill.value),
    `the critical bar fill must be skin-driven, found ${fill ? fill.value : "nothing"}`);
});

test("the layered skins declare the same skin-token set", () => {
  const universe = skinTokenUniverse(css);
  const layered = WORKSPACE_THEME_IDS.filter((skin) => skin !== DEFAULT_SKIN);
  const reference = Object.keys(palettes.get(layered[0])!).filter((token) => token.startsWith("--skin-")).sort();
  for (const skin of layered) {
    const present = Object.keys(palettes.get(skin)!).filter((token) => token.startsWith("--skin-")).sort();
    assert.deepEqual(present, reference, `${skin} declares a different skin-token set than ${layered[0]}`);
  }
  assert.ok(universe.length >= reference.length);
});

test("no rule reads a skin token its skin never declares", () => {
  for (const skin of WORKSPACE_THEME_IDS) {
    const missing = missingSkinTokens(css, skin);
    assert.deepEqual(missing, [], `${skin} uses ${missing.map((m) => `${m.token} in ${m.selector}`).join(", ")}`);
  }
});

test("no rule reads a token the stylesheet declares nowhere", () => {
  assert.deepEqual(undeclaredUsages(css), []);
});

function stubRoot() {
  const attributes = new Map<string, string>();
  return {
    attributes,
    setAttribute(name: string, value: string) { attributes.set(name, value); },
    removeAttribute(name: string) { attributes.delete(name); },
  };
}

/**
 * Why the selected row is not in the colour-collision ladder: selection is marked
 * by a 2px outline around the row and a tint, not by the tint alone. The outline is
 * the signal WCAG 1.4.11 grades, so this test measures it against every skin's own
 * selected background. If the outline rule is dropped, the tints have to carry it.
 */
test("row selection is carried by a boundary and a tint, not a tint alone", () => {
  const GRID = /^html\[data-cubi-theme-surface="layered"\] \.cp-p6 #cp-activity-grid tbody tr\.is-selected td$/;
  const tint = effectiveDeclaration(css, GRID, "background");
  assert.ok(tint && /--skin-row-selected/.test(tint.value),
    `the activity table must keep a skin-driven selected-row tint, found ${tint ? tint.value : "nothing"}`);
  assert.match(css, /tr\.is-selected\s*\{\s*outline:\s*2px solid var\(--skin-selection-outline,\s*var\(--cp-blue\)\)/,
    "the selected row needs a boundary that survives any skin tint");
  for (const skin of WORKSPACE_THEME_IDS) {
    const palette = palettes.get(skin)!;
    const surface = surfaceOf(skin);
    const outline = resolveToken(palette, "--skin-selection-outline", surface) ?? resolveToken(palette, "--cp-blue", surface);
    const row = resolveToken(palette, "--skin-row-selected", surface) ?? surface;
    assert.ok(outline, `${skin}: neither --skin-selection-outline nor --cp-blue is declared, so the selection outline paints nothing`);
    const ratio = contrastRatio(outline!, row);
    assert.ok(ratio >= AA_LARGE_OR_UI,
      `${skin}: the selection outline ${hex(outline)} against the selected row ${hex(row)} is ${ratio.toFixed(2)}:1, needs ${AA_LARGE_OR_UI}:1`);
  }
  assert.match(css, /tbody tr:focus-visible\s*\{[^}]*outline:\s*2px solid var\(--skin-focus\)/);
});

/**
 * The Activity Table is not painted from the palette: the Table Style dialog writes
 * `--cp-p6-bg-color` and `--cp-p6-text-color` as a *pair*, so grid ink that reads only
 * the skin tokens paints near-white text on a user-chosen white paper. Live on graphite
 * before the fix: 54 of 60 checked cells sat at 1.11:1, and no palette test could see it
 * because the palettes themselves were fine. This contract is about the fallback chain.
 */
const GRID_INK_RULES: Array<[string, RegExp]> = [
  ["classic cells", /^\.cp-p6 #cp-activity-grid tbody td$/],
  ["layered cells", /^html\[data-cubi-theme-surface="layered"\] \.cp-p6 #cp-activity-grid tbody td$/],
  ["layered selection", /^html\[data-cubi-theme-surface="layered"\] \.cp-p6 #cp-activity-grid tbody tr\.is-selected td$/],
];
const GRID_PAPER_RULES: Array<[string, RegExp]> = [
  ["ordinary rows", /^\.cp-p6 #cp-activity-grid tbody tr:not\(\.cp-p6-tree-band\)/],
  ["logic and action columns", /^\.cp-p6 #cp-activity-grid tbody td\.cp-logic-column$/],
];

test("activity-grid ink stays paired with the Table Style paper", () => {
  for (const [label, selector] of GRID_INK_RULES) {
    const color = effectiveDeclaration(css, selector, "color");
    assert.ok(color && /--cp-p6-text-color/.test(color.value),
      `${label}: grid ink must follow the table's own text colour, found ${color ? color.value : "nothing"}`);
  }
  for (const [label, selector] of GRID_PAPER_RULES) {
    const background = effectiveDeclaration(css, selector, "background");
    assert.ok(background && /--cp-p6-bg-color/.test(background.value),
      `${label}: grid paper must follow the table's own background, found ${background ? background.value : "nothing"}`);
  }
  // Paired fallbacks, or a user who never opened the Table Style dialog inherits a
  // paper from one system and an ink from the other.
  const lastHex = (declaration: string): Rgb => {
    const found = [...declaration.matchAll(/#[0-9a-f]{3,8}\b/gi)].pop();
    assert.ok(found, `no literal fallback colour inside ${declaration}`);
    return parseColor(found[0])!;
  };
  const ink = lastHex(effectiveDeclaration(css, GRID_INK_RULES[0][1], "color")!.value);
  const paper = lastHex(effectiveDeclaration(css, GRID_PAPER_RULES[0][1], "background")!.value);
  const ratio = contrastRatio(ink, paper);
  assert.ok(ratio >= AA_TEXT,
    `the Table Style dialog defaults (${hex(ink)} on ${hex(paper)}) are only ${ratio.toFixed(2)}:1`);
});

/**
 * The CSS pairing above is only honest while the app really writes both properties: a
 * background without its matching ink would put a skin colour under a user's paper.
 */
test("every table-presentation writer sets ink and paper together", () => {
  for (const source of ["./main.ts", "./workspace-view.ts"]) {
    const text = readFileSync(new URL(source, import.meta.url), "utf8");
    const lines = text.split(/\r?\n/);
    const paperLines = lines
      .map((line, index) => [index, line] as const)
      .filter(([, line]) => line.includes("--cp-p6-bg-color"));
    assert.ok(paperLines.length, `${source} never writes --cp-p6-bg-color`);
    for (const [index] of paperLines) {
      const window = lines.slice(Math.max(0, index - 3), index + 4).join("\n");
      assert.match(window, /--cp-p6-text-color/,
        `${source}:${index + 1} sets the table background without its matching text colour`);
    }
  }
});

/**
 * The filter ladder paints its own paper, so it has to paint its own ink. Live on
 * graphite the Table Style pair (black on white) sat on the skin's amber band at 2.9:1;
 * the first repair mixed the band toward the paper, which the same measurement showed
 * washed the two ladder steps together on the light skins. A band that owns tone and ink
 * is readable in both worlds and keeps its step -- and the generic paper rule has to step
 * aside for it, which the engine scan caught by watching the highlight disappear.
 */
const FILTER_MATCH = /^html\[data-cubi-theme-surface="layered"\] \.cp-p6 #cp-activity-grid tbody tr\.is-filter-match td$/;
const FILTER_SELECTED = /^html\[data-cubi-theme-surface="layered"\] \.cp-p6 #cp-activity-grid tbody tr\.is-filter-match\.is-selected td$/;
const FILTER_BANDS: Array<[string, RegExp, string, string]> = [
  ["match", FILTER_MATCH, "--skin-filter-match", "--skin-text"],
  ["selected", FILTER_SELECTED, "--skin-filter-selected", "--skin-selected-text"],
];

test("the filter ladder owns its paper and its ink, and the paper rule steps aside", () => {
  const paperRule = effectiveDeclaration(css, GRID_PAPER_RULES[0][1], "background");
  assert.ok(paperRule && /:not\(\.is-filter-match\)/.test(paperRule.selector),
    `the generic paper rule out-specifies the band and erases the highlight (${paperRule ? paperRule.selector : "no paper rule"})`);
  for (const skin of WORKSPACE_THEME_IDS.filter((name) => name !== DEFAULT_SKIN)) {
    const palette = palettes.get(skin)!;
    const surface = surfaceOf(skin);
    for (const [label, selector, paperToken, inkToken] of FILTER_BANDS) {
      const rule = effectiveDeclaration(css, selector, "background");
      assert.ok(rule && rule.value.includes(paperToken),
        `${skin}: the ${label} band must paint the skin's own tone, found ${rule ? rule.value : "nothing"}`);
      const inkRule = effectiveDeclaration(css, selector, "color");
      assert.ok(inkRule && inkRule.value.includes(inkToken),
        `${skin}: the ${label} band paints its own paper, so it must also paint its own ink, found ${inkRule ? inkRule.value : "nothing"}`);
      const band = resolveToken(palette, paperToken, surface)!;
      const ink = resolveToken(palette, inkToken, surface)!;
      const ratio = contrastRatio(ink, band);
      assert.ok(ratio >= AA_TEXT,
        `${skin}: ${label} band ${hex(band)} with ${inkToken} ${hex(ink)} is ${ratio.toFixed(2)}:1, needs ${AA_TEXT}:1`);
    }
    // Two ladder steps that read alike are one step, and the filter state is lost.
    const match = resolveToken(palette, "--skin-filter-match", surface)!;
    const selected = resolveToken(palette, "--skin-filter-selected", surface)!;
    assert.equal(collides(match, selected), false,
      `${skin}: filter match ${hex(match)} and selected ${hex(selected)} sit ${contrastRatio(match, selected).toFixed(2)}:1 apart`);
  }
  // Classic keeps the P6 literals, which is what the reference table paints; the
  // exclusion above must not have pulled the layered ladder into that skin.
  const classicMatch = effectiveDeclaration(css, /^\.cp-p6 #cp-activity-grid tbody tr\.is-filter-match:not\(\.cp-p6-tree-band\) td$/, "background");
  assert.ok(classicMatch && /^#fff3c4$/i.test(classicMatch.value.trim()),
    `classic must keep the reference filter tone, found ${classicMatch ? classicMatch.value : "nothing"}`);
  // ... and because that tone is a literal, the same rule has to carry a literal ink:
  // leaving it out let the classic selection's white ink through and measured 1.25:1.
  const classicBands = [
    [/^\.cp-p6 #cp-activity-grid tbody tr\.is-filter-match:not\(\.cp-p6-tree-band\) td$/, "#fff3c4"],
    [/^\.cp-p6 #cp-activity-grid tbody tr\.is-filter-match\.is-selected:not\(\.cp-p6-tree-band\) td$/, "#ffe58f"],
  ] as Array<[RegExp, string]>;
  for (const [selector, tone] of classicBands) {
    const ink = effectiveDeclaration(css, selector, "color");
    assert.ok(ink && parseColor(ink.value), `classic filter band ${tone} declares no readable ink`);
    const ratio = contrastRatio(parseColor(ink!.value)!, parseColor(tone)!);
    assert.ok(ratio >= AA_TEXT,
      `classic: the ${tone} filter band with ${ink!.value} ink is ${ratio.toFixed(2)}:1, needs ${AA_TEXT}:1`);
  }
});

/**
 * CI run 50911258153 reached scenario 11, reloaded into graphite and measured the italic "Not available"
 * placeholder at 2.88:1. Nothing to do with a dark skin: the element owns no paper. An ordinary field paints the
 * white box at :4246, and the identity variant strips that box (`background: transparent`, :4260) to sit on the
 * strip's own #f7f9fc (:6556) - light paper on all six skins. The greys that carried the placeholder reached
 * 2.62:1 (#97a1ae) and 3.04:1 (#8a95a3) on the field, and 2.88:1 on the strip, so the ink is a token now and it
 * is graded here against both papers the shipped sheet paints under it. It stays a step lighter than a real
 * value, because a placeholder that reads like data is a different defect.
 */
const PLACEHOLDER_RULES: Array<[string, RegExp]> = [
  ["p6 details", /^\.cp-p6 \.cp-detail-value\.is-empty$/],
  ["plain details", /^\.cp-detail-value\.is-empty$/],
];
const PLACEHOLDER_PAPERS: Array<[string, RegExp]> = [
  ["the field box", /^\.cp-detail-value$/],
  ["the identity strip", /^\.cp-p6 \.cp-detail-identity$/],
];

test("the empty-state placeholder clears AA on both papers it lands on", () => {
  for (const [label, selector] of PLACEHOLDER_RULES) {
    const ink = effectiveDeclaration(css, selector, "color");
    assert.ok(ink && /--cp-ui-detail-empty/.test(ink.value),
      `${label}: the placeholder must read the paired token, found ${ink ? ink.value : "nothing"}`);
  }
  for (const skin of WORKSPACE_THEME_IDS) {
    const surface = surfaceOf(skin);
    const declared = resolveToken(palettes.get(skin)!, "--cp-ui-detail-empty", surface);
    assert.ok(declared, `${skin}: --cp-ui-detail-empty resolves to nothing`);
    assert.ok(/^#[0-9a-f]{3,8}$/i.test(palettes.get(skin)!["--cp-ui-detail-empty"].trim()),
      `${skin}: the placeholder token must stay a literal colour, found ${palettes.get(skin)!["--cp-ui-detail-empty"]}`);
    for (const [label, selector] of PLACEHOLDER_PAPERS) {
      const paper = effectiveDeclaration(css, selector, "background");
      const rgb = paper ? parseColor(paper.value) : null;
      assert.ok(rgb, `${skin} ${label}: no literal paper to grade against, found ${paper?.value ?? "nothing"}`);
      const ratio = contrastRatio(declared!, rgb!);
      assert.ok(ratio >= AA_TEXT,
        `${skin}: placeholder ${hex(declared)} on ${label} ${hex(rgb)} is ${ratio.toFixed(2)}:1, needs ${AA_TEXT}:1`);
    }
    // Tellability, the other direction: the placeholder has to stay visibly a placeholder against the value ink
    // (.cp-p6 .cp-detail-value) or the repair would have erased the state it was grading.
    const valueInk = effectiveDeclaration(css, /^\.cp-p6 \.cp-detail-value$/, "color");
    const value = valueInk ? parseColor(valueInk.value) : null;
    assert.ok(value, `the real value ink is unreadable: ${valueInk?.value ?? "nothing"}`);
    assert.ok(contrastRatio(declared!, value!) >= 1.6,
      `${skin}: placeholder ${hex(declared)} sits ${contrastRatio(declared!, value!).toFixed(2)}:1 from the value ink ${hex(value)}, needs 1.6:1`);
    assert.ok(relativeLuminance(declared!) > relativeLuminance(value!),
      `${skin}: the placeholder must read lighter than a value, ${hex(declared)} vs ${hex(value)}`);
  }
});

/**
 * The layered skins repaint the titlebar with the skin's own bar, and a repaint that
 * carries no ink of its own inherits the workbench's: CI measured the wordmark as
 * #111111 on #0f2747, 1.26:1, on modern (run 50782596960). Both halves are pinned --
 * the rule must read the token, and every skin's declared ink must clear AA against
 * *both* stops of its own gradient, because text on a gradient is graded against the
 * stop it is hardest to read on.
 */
test("the layered titlebar paints its ink with its paper", () => {
  const LAYERED_BAR = /^html\[data-cubi-theme-surface="layered"\] \.cp-titlebar$/;
  const paper = effectiveDeclaration(css, LAYERED_BAR, "background");
  assert.ok(paper && paper.value.includes("--skin-titlebar"),
    `the layered titlebar must paint the skin's own bar, found ${paper ? paper.value : "nothing"}`);
  const ink = effectiveDeclaration(css, LAYERED_BAR, "color");
  assert.ok(ink && ink.value.includes("--skin-titlebar-text"),
    `a titlebar that repaints its paper must repaint its ink, found ${ink ? ink.value : "nothing"}`);
  for (const skin of WORKSPACE_THEME_IDS.filter((name) => name !== DEFAULT_SKIN)) {
    const palette = palettes.get(skin)!;
    const stops = backdrops(palette, "--skin-titlebar", surfaceOf(skin));
    assert.ok(stops.length >= 2, `${skin}: --skin-titlebar resolved to ${stops.length} paint stop(s), expected a gradient`);
    const declared = resolveToken(palette, "--skin-titlebar-text", surfaceOf(skin));
    assert.ok(declared, `${skin}: paints a bar it declares no ink for`);
    for (const stop of stops) {
      const ratio = contrastRatio(declared!, stop);
      assert.ok(ratio >= AA_TEXT,
        `${skin}: titlebar ink ${hex(declared)} on bar ${hex(stop)} is ${ratio.toFixed(2)}:1, needs ${AA_TEXT}:1`);
    }
  }
  // Classic keeps the reference workbench bar: white chrome, dark ink. The layered
  // fallback must not have been pointed at that pairing.
  const workbenchPaper = effectiveDeclaration(css, /^\.cp-p6 \.cp-titlebar$/, "background");
  const workbenchInk = effectiveDeclaration(css, /^\.cp-p6 \.cp-titlebar$/, "color");
  assert.ok(workbenchPaper && workbenchInk && parseColor(workbenchInk.value),
    `classic titlebar lost its paper or its ink (${workbenchPaper?.value ?? "none"} / ${workbenchInk?.value ?? "none"})`);
  for (const stop of resolvePaintStops(workbenchPaper!.value, palettes.get(DEFAULT_SKIN)!, WHITE)) {
    const ratio = contrastRatio(parseColor(workbenchInk!.value)!, stop);
    assert.ok(ratio >= AA_TEXT,
      `classic: titlebar ink ${workbenchInk!.value} on ${hex(stop)} is ${ratio.toFixed(2)}:1, needs ${AA_TEXT}:1`);
  }
});

/**
 * The classic engineering workbench block ("Classic engineering workbench theme", line 8407) writes
 * its inks unscoped, so every layered skin inherits them; the layered section is what re-pairs them.
 * CI run 50786253354 measured what a missed pairing looks like: the window tab label at
 * rgb(17,17,17) on graphite's #1a2736 — 1.25:1 — and the Activity Details head at #1f2d3d on
 * graphite's #202f40 — 1.03:1. Both are text the served-page sweep reads, and both were invisible.
 *
 * The contract is the pairing rather than the colour: where a layered rule moves a surface onto a
 * skin token, the text sitting on that surface moves onto a skin token too, and clears AA against
 * every stop the element actually paints on. The last loop is the negative control — it re-measures
 * the workbench ink the pairing replaced and requires it to fail, so deleting a pairing cannot turn
 * this test green by leaving an ink that was never a problem.
 */
test("a layered surface re-inks the workbench text it covers", () => {
  const pairings = [
    { name: "window tab chip", layered: /^html\[data-cubi-theme-surface="layered"\] \.cp-p6 \.cp-window-tab$/, workbench: /^\.cp-p6 \.cp-window-tab$/, papers: ["--skin-sunken"] },
    { name: "window tab label", layered: /^html\[data-cubi-theme-surface="layered"\] \.cp-p6 \.cp-window-tab-label$/, workbench: /^\.cp-p6 \.cp-window-tab-label$/, papers: ["--skin-chrome", "--skin-surface", "--skin-sunken"] },
    { name: "window tab close", layered: /^html\[data-cubi-theme-surface="layered"\] \.cp-p6 \.cp-window-tab-close$/, workbench: /^\.cp-window-tab-close$/, papers: ["--skin-chrome", "--skin-surface", "--skin-sunken"] },
    { name: "details head", layered: /^html\[data-cubi-theme-surface="layered"\] \.cp-p6 \.cp-details-head h2$/, workbench: /^\.cp-p6 \.cp-details-head h2$/, papers: ["--skin-chrome", "--skin-surface"] },
    { name: "activity details heading", layered: /^html\[data-cubi-theme-surface="layered"\] \.cp-p6 \.cp-activity-details-heading h2$/, workbench: /^\.cp-p6 \.cp-activity-details-heading h2$/, papers: ["--skin-chrome"] },
    { name: "activity details note", layered: /^html\[data-cubi-theme-surface="layered"\] \.cp-p6 \.cp-activity-details-heading span$/, workbench: /^\.cp-p6 \.cp-activity-details-heading span$/, papers: ["--skin-chrome"] },
  ] as const;
  const darkSkins = ["graphite", "midnight"];
  for (const pair of pairings) {
    const ink = effectiveDeclaration(css, pair.layered, "color");
    assert.ok(ink && /--skin-/.test(ink.value),
      `${pair.name}: the layered section paints a skin surface under this text but leaves the workbench ink (found ${ink?.value ?? "nothing"})`);
    for (const skin of WORKSPACE_THEME_IDS.filter((name) => name !== DEFAULT_SKIN)) {
      const palette = palettes.get(skin)!;
      const resolved = resolveValue(ink!.value, palette, surfaceOf(skin));
      assert.ok(resolved, `${pair.name}/${skin}: ${ink!.value} does not resolve to a colour`);
      for (const paper of pair.papers) {
        const stops = backdrops(palette, paper, surfaceOf(skin));
        assert.ok(stops.length, `${pair.name}/${skin}: ${paper} resolves to no paint stop`);
        for (const stop of stops) {
          const ratio = contrastRatio(resolved!, stop);
          assert.ok(ratio >= AA_TEXT,
            `${skin}: ${pair.name} ink ${hex(resolved)} on ${paper} ${hex(stop)} is ${ratio.toFixed(2)}:1, needs ${AA_TEXT}:1`);
        }
      }
    }
    // Negative control: the ink this pairing displaces is the one CI measured, and it fails.
    const displaced = effectiveDeclaration(css, pair.workbench, "color");
    const oldInk = displaced ? parseColor(displaced.value) : null;
    assert.ok(oldInk, `${pair.name}: no unscoped workbench ink to displace, so the pairing proves nothing`);
    for (const skin of darkSkins) {
      const palette = palettes.get(skin)!;
      const worst = Math.min(...pair.papers
        .flatMap((paper) => backdrops(palette, paper, surfaceOf(skin)))
        .map((stop) => contrastRatio(oldInk!, stop)));
      assert.ok(worst < AA_TEXT,
        `${skin}: ${pair.name} workbench ink ${hex(oldInk)} already clears AA at ${worst.toFixed(2)}:1 — this row is not the defect the run reported`);
    }
  }
});

/**
 * Every repair in this file is a cascade question before it is a colour question: a layered
 * rule that paints the right colour and still loses to the workbench block paints nothing.
 * This asserts the selector pair as weights and document order, so a rule that is edited away
 * or reordered fails with the two selectors named instead of a ratio nobody can act on.
 */
function layeredBeatsClassic(sheet: string, layered: string, classic: string) {
  const blocks = cssBlocks(sheet);
  const indexOf = (selector: string) => blocks.findIndex((block) =>
    block.selector.split(",").map((part) => part.trim()).includes(selector));
  const a = indexOf(layered);
  const b = indexOf(classic);
  assert.ok(a >= 0, `no layered rule for ${layered} — the paper the pairing measures never paints`);
  assert.ok(b >= 0, `${classic} was expected to still carry the classic paint this rule displaces`);
  const weight = compareSpecificity(layered, classic);
  assert.ok(weight > 0 || (weight === 0 && a > b),
    `${layered} does not beat ${classic} (weight ${weight}, order ${a} vs ${b}) — the classic chrome wins the cascade`);
}

/**
 * The pairing above is arithmetic; this is the half that says the arithmetic runs at all. CI run
 * 50797296728 measured graphite's tab text on `#edf1f6` — a chrome the layered section never
 * declares — because the workbench block paints that colour on the tab chip (line 7738) and on the
 * close glyph (line 8105), and re-inking a label does not move the surface under it. So each chip
 * rule is checked as a cascade question: the layered selector must exist, must beat the classic
 * selector that paints the light chrome, and must answer with a skin token rather than a literal.
 */
test("the layered tab strip repaints the chrome the served sweep measured", () => {
  const LAYERED_TAB = 'html[data-cubi-theme-surface="layered"] .cp-p6 .cp-window-tab';
  layeredBeatsClassic(css, LAYERED_TAB, ".cp-p6 .cp-window-tab");
  layeredBeatsClassic(css,
    'html[data-cubi-theme-surface="layered"] .cp-p6 .cp-window-tab-item .cp-window-tab-close',
    ".cp-p6 .cp-window-tab-item .cp-window-tab-close");

  const chipPaper = effectiveDeclaration(css, /\.cp-p6 \.cp-window-tab$/, "background");
  assert.ok(chipPaper && /--skin-/.test(chipPaper.value),
    `the tab chip's effective paper is ${chipPaper?.value ?? "nothing"}, not a skin surface (${chipPaper?.selector ?? "no rule"})`);
  // The glyph reads on the chip it sits in; a second painted patch would put it back on classic chrome.
  const closePaper = effectiveDeclaration(css, /\.cp-window-tab-close$/, "background");
  assert.ok(closePaper && closePaper.value.trim() === "transparent",
    `the close glyph paints its own paper again: ${closePaper?.value ?? "nothing"}`);

  for (const skin of WORKSPACE_THEME_IDS.filter((name) => name !== DEFAULT_SKIN)) {
    const palette = palettes.get(skin)!;
    const stops = backdrops(palette, "--skin-sunken", surfaceOf(skin));
    assert.ok(stops.length, `${skin}: --skin-sunken resolves to no paint stop`);
    const chipInk = effectiveDeclaration(css, /\.cp-p6 \.cp-window-tab$/, "color");
    assert.ok(chipInk && /--skin-/.test(chipInk.value),
      `the tab chip's effective ink is ${chipInk?.value ?? "nothing"}, not a skin ink`);
    for (const stop of stops) {
      const ink = resolveValue(chipInk!.value, palette, surfaceOf(skin));
      assert.ok(ink, `${skin}: ${chipInk!.value} does not resolve to a colour`);
      const ratio = contrastRatio(ink!, stop);
      assert.ok(ratio >= AA_TEXT,
        `${skin}: tab chip ink ${hex(ink)} on chip ${hex(stop)} is ${ratio.toFixed(2)}:1, needs ${AA_TEXT}:1`);
    }
  }
});

/**
 * A ring is a signal only while it reads on the paper it is drawn over. CI run 50808445839 got
 * past the chip repair and measured graphite's selected-row ring at #4cc8d8 on #d8f3f6, 1.71:1
 * against the 3:1 floor of WCAG 1.4.11. The scenario asserts per skin and the run threw on
 * graphite, so midnight was never graded live; the same arithmetic over the tokens the shipped
 * sheet declares for it puts its ring at 1.67:1, which is why this contract grades every skin
 * rather than the one the browser happened to reach. The band under the
 * ring is the Table Style dialog's paper, painted on the table element itself with a literal white
 * fallback (line 6221) nearer to the row than any skin layer, so a dark skin was drawing its own
 * accent across a user's light table. Two branches therefore have to hold: with the dialog open the
 * ring takes the ink the dialog pairs with that paper, and with it closed the grid takes the skin's
 * own paper, the way the wrap around it already does.
 */
const DIALOG_DEFAULTS: { ink: Rgb; paper: Rgb } = {
  // The pair the sheet itself documents for a table presentation, at lines 6220 and 6221.
  ink: parseColor("#24364b")!,
  paper: parseColor("#ffffff")!,
};

test("the selection ring pairs with the paper the Table Style dialog paints", () => {
  const RING = 'html[data-cubi-theme-surface="layered"] .cp-p6 #cp-activity-grid tbody tr.is-selected';
  const GRID_TABLE = 'html[data-cubi-theme-surface="layered"] .cp-p6 #cp-activity-grid table';
  layeredBeatsClassic(css, RING, "tr.is-selected");
  layeredBeatsClassic(css, GRID_TABLE, ".cp-p6 #cp-activity-grid table");

  const ring = effectiveDeclaration(css, /tbody tr\.is-selected$/, "outline-color");
  assert.ok(ring && /--cp-p6-text-color/.test(ring.value) && /--skin-selection-outline/.test(ring.value),
    `the ring must take the table's own ink and keep the accent as its fallback, found ${ring?.value ?? "nothing"}`);
  const table = effectiveDeclaration(css, /#cp-activity-grid table$/, "background");
  assert.ok(table && /--cp-p6-bg-color/.test(table.value) && /--skin-surface/.test(table.value),
    `the grid paper must nest the skin surface under the dialog colour, found ${table?.value ?? "nothing"}`);
  // The table is the layer that sits directly under a row, and it was the one left behind: the wrap
  // around it already took a skin paper, so an un-nested table printed a white board inside dark chrome.
  const wrap = effectiveDeclaration(css, /\.cp-p6 \.cp-table-wrap$/, "background");
  assert.ok(wrap && /--skin-/.test(wrap.value),
    `the grid wrap no longer paints a skin paper, so the table nesting above is the wrong pairing: ${wrap?.value ?? "nothing"}`);

  const band = effectiveDeclaration(css, /\.cp-p6 tr\.is-selected$/, "background");
  assert.ok(band && /--skin-row-selected/.test(band.value),
    `the selected row is tinted by ${band?.value ?? "nothing"}, not by the skin selection colour`);

  for (const skin of WORKSPACE_THEME_IDS) {
    const palette = palettes.get(skin)!;
    const surface = surfaceOf(skin);
    // Branch A - a table presentation exists, so the ring is whatever the shipped declaration
    // resolves to when the dialog's own ink is present. Swapping the fallback order therefore
    // lands the accent on a light table, which is the pair the run measured.
    const onDialogPaper = resolveValue(band!.value, palette, DIALOG_DEFAULTS.paper);
    assert.ok(onDialogPaper, `${skin}: ${band!.value} does not resolve over the dialog paper`);
    const pairedRing = resolveValue(ring!.value, { ...palette, "--cp-p6-text-color": hex(DIALOG_DEFAULTS.ink) }, DIALOG_DEFAULTS.paper);
    assert.ok(pairedRing, `${skin}: the ring declaration ${ring!.value} resolves to nothing with a table presentation set`);
    const paired = contrastRatio(pairedRing!, onDialogPaper!);
    assert.ok(paired >= AA_LARGE_OR_UI,
      `${skin}: the ring ${hex(pairedRing!)} on the selected band ${hex(onDialogPaper!)} is ` +
      `${paired.toFixed(2)}:1, needs ${AA_LARGE_OR_UI}:1`);
    // Branch B - nobody opened the dialog, so the grid paints the skin surface and the accent returns.
    const onSkinPaper = resolveValue(band!.value, palette, surface);
    assert.ok(onSkinPaper, `${skin}: ${band!.value} does not resolve over ${hex(surface)}`);
    const accent = resolveToken(palette, "--skin-selection-outline", WHITE) ?? resolveToken(palette, "--cp-blue", WHITE);
    assert.ok(accent, `${skin}: neither --skin-selection-outline nor --cp-blue is declared`);
    const unpaired = contrastRatio(accent!, onSkinPaper!);
    assert.ok(unpaired >= AA_LARGE_OR_UI,
      `${skin}: the skin accent ${hex(accent!)} on the selected band ${hex(onSkinPaper!)} is ` +
      `${unpaired.toFixed(2)}:1, needs ${AA_LARGE_OR_UI}:1`);
    // The tripwire that says this contract is about a real defect: on a skin whose paper is dark,
    // the accent on a *forced white* table is exactly the pair the run measured. If a future edit
    // makes that pair readable again, the ring is no longer the offender and this row must be retired.
    if (relativeLuminance(surface) < 0.2) {
      const offender = contrastRatio(accent!, onDialogPaper!);
      assert.ok(offender < AA_LARGE_OR_UI,
        `${skin}: the accent ${hex(accent!)} already clears the floor on the dialog paper at ${offender.toFixed(2)}:1 ` +
        `- this row is not the defect run 50808445839 reported`);
    }
  }
});

/**
 * Colour arithmetic cannot catch a rule that never runs. The P6-fidelity stripe rule and
 * the filter band used to carry equal weight, and the later one won: the live engine scan
 * measured the classic filter band as the plain stripe. This is the cascade half of the
 * contract, stated as weights and document order rather than as colours.
 */
test("row bands are not shadowed by the generic row rules", () => {
  const LAYERED = /\[data-cubi-theme-surface="layered"\]/;
  const blocks = cssBlocks(css);
  const flat = (pattern: RegExp) => blocks.flatMap((block, index) => block.selector
    .split(",").map((part) => part.trim()).filter((part) => pattern.test(part))
    .map((part) => ({ selector: part, index, layered: LAYERED.test(part) })));
  const bands = flat(/#cp-activity-grid tbody tr\.is-filter-match[^ ]* td$/);
  const generic = flat(/#cp-activity-grid tbody tr:(?:nth-child\(even\)|hover) td$/);
  assert.ok(bands.length >= 4, `both skins should declare the filter ladder, found ${bands.length}`);
  for (const band of bands) {
    for (const other of generic) {
      if (band.layered !== other.layered) continue; // different skins never compete
      const weight = compareSpecificity(band.selector, other.selector);
      assert.ok(weight > 0 || (weight === 0 && band.index > other.index),
        `${band.selector} ${JSON.stringify(specificity(band.selector))} is shadowed by ` +
        `${other.selector} ${JSON.stringify(specificity(other.selector))}`);
    }
  }
});

/**
 * The fixture is the raw return value of `apps/web/scripts/contrast-engine-scan.js`, run
 * with `evaluateScript` in Qoder's in-app browser against the official loopback preview
 * (`http://127.0.0.1:4187/app?project=preview-rps-01&view=live`), one entry per skin, with
 * the theme switched through the app's own `cubi:workspace-theme` key and a cache-bypassing
 * reload before every capture. It is kept because a palette test can only prove that the
 * model agrees with itself; here Chromium's own colours, cascade and compositing are the
 * second opinion. `scripts/contrast-engine-check.mts` prints the same comparison as a
 * standalone command.
 */
type EngineSample = { color: string; bg: string; engine: number; paperAlpha?: number } | null;
type EngineScan = {
  skin: string;
  computedColorScheme: string;
  themeSurfaceAttribute: string | null;
  tablePresentation: { background: string; text: string };
  cells: number;
  failing: number;
  translucentCells?: number;
  cellPairs: Array<EngineSample & { cells: number }>;
  headerCells: EngineSample[];
  rowStates: Record<string, { cell: EngineSample; outline: string }>;
  chrome: Record<string, EngineSample>;
};

const GRID_LAYER = 'html[data-cubi-theme-surface="layered"] .cp-p6 #cp-activity-grid tbody';
const GRID_PAPER = '.cp-p6 #cp-activity-grid tbody tr:not(.cp-p6-tree-band):not(.is-selected):not(.is-filter-match):not([data-activity-kind="summary"]) td';
const ENGINE_STATES: Array<{ key: string; paper: [string, string]; ink: [string, string]; tr?: string }> = [
  { key: "plain", paper: [GRID_PAPER, GRID_PAPER],
    ink: [`${GRID_LAYER} td`, ".cp-p6 #cp-activity-grid tbody td"] },
  // `.cp-p6 tr.is-selected` paints the same tint one layer below the cell rule, so 22%
  // arrives as 39%. The engine measures the stack; the model has to stack too.
  { key: "is-selected", paper: [`${GRID_LAYER} tr.is-selected td`, ".cp-p6 #cp-activity-grid tbody tr.is-selected td"],
    ink: [`${GRID_LAYER} tr.is-selected td`, ".cp-p6 #cp-activity-grid tbody tr.is-selected td"], tr: ".cp-p6 tr.is-selected" },
  { key: "is-filter-match", paper: [`${GRID_LAYER} tr.is-filter-match td`, ".cp-p6 #cp-activity-grid tbody tr.is-filter-match:not(.cp-p6-tree-band) td"],
    ink: [`${GRID_LAYER} tr.is-filter-match td`, ".cp-p6 #cp-activity-grid tbody tr.is-filter-match:not(.cp-p6-tree-band) td"] },
  { key: "is-filter-match is-selected", paper: [`${GRID_LAYER} tr.is-filter-match.is-selected td`, ".cp-p6 #cp-activity-grid tbody tr.is-filter-match.is-selected:not(.cp-p6-tree-band) td"],
    ink: [`${GRID_LAYER} tr.is-filter-match.is-selected td`, ".cp-p6 #cp-activity-grid tbody tr.is-filter-match.is-selected:not(.cp-p6-tree-band) td"] },
];

test("the live engine scan and the stylesheet model agree on every measured pair", () => {
  const scan = JSON.parse(readFileSync(
    new URL("../../../docs/workspace/evidence/line3-audit-followup-2026-12-07/ws-010-live-engine-scan.json", import.meta.url),
    "utf8")) as Record<string, EngineScan>;
  assert.deepEqual(Object.keys(scan).sort(), [...WORKSPACE_THEME_IDS].sort(),
    "the fixture has to cover every skin the picker offers");
  const anchor = (selector: string) => new RegExp("^" + selector.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "$");
  for (const skin of Object.keys(scan)) {
    const entry = scan[skin];
    const palette = paletteFor(css, skin);
    const surface = surfaceOf(skin);
    const inline: Record<string, string> = { ...palette };
    if (entry.tablePresentation.background) inline["--cp-p6-bg-color"] = entry.tablePresentation.background;
    if (entry.tablePresentation.text) inline["--cp-p6-text-color"] = entry.tablePresentation.text;
    // The grid table owns its paper (`.cp-p6 #cp-activity-grid table`), so a translucent
    // row tint lands on the table's colour, not on the skin surface.
    const against = (entry.tablePresentation.background && parseColor(entry.tablePresentation.background)) || surface;
    const classic = skin === DEFAULT_SKIN;

    assert.equal(entry.themeSurfaceAttribute, classic ? null : "layered",
      `${skin}: applyWorkspaceTheme set ${JSON.stringify(entry.themeSurfaceAttribute)}`);
    assert.ok(entry.cells >= 200, `${skin}: only ${entry.cells} grid cells were measured`);

    const samples: Array<[string, EngineSample]> = [
      ...entry.cellPairs.map((pair): [string, EngineSample] => [`${pair.color} on ${pair.bg} (x${pair.cells})`, pair]),
      ...entry.headerCells.map((cell, index): [string, EngineSample] => [`header th ${index}`, cell]),
      ...Object.entries(entry.chrome).map(([selector, cell]): [string, EngineSample] => [`chrome ${selector}`, cell]),
      ...ENGINE_STATES.map((state): [string, EngineSample] => [`row ${state.key}`, entry.rowStates[state.key]?.cell ?? null]),
    ];
    for (const [label, sample] of samples) {
      if (!sample) continue;
      const ink = parseColor(sample.color);
      const paper = parseColor(sample.bg);
      if (!ink || !paper) assert.fail(`${skin}: ${label} returned unparsable colours ${sample.color}/${sample.bg}`);
      const tool = contrastRatio(ink, paper);
      // 8-bit rounding of the composite moves a bright ratio by ~0.04, which is the floor
      // of any comparison between two implementations that print hex colours.
      assert.ok(Math.abs(tool - sample.engine) <= 0.05,
        `${skin}: ${label} ${sample.color}/${sample.bg} -- the tool says ${tool.toFixed(2)}:1, Chromium says ${sample.engine}:1`);
      assert.ok(tool >= AA_TEXT, `${skin}: ${label} ${sample.color} on ${sample.bg} is ${tool.toFixed(2)}:1, needs ${AA_TEXT}:1`);
    }

    for (const state of ENGINE_STATES) {
      const measured = entry.rowStates[state.key]?.cell;
      if (!measured) continue;
      const paperSel = classic ? state.paper[1] : state.paper[0];
      const inkSel = classic ? state.ink[1] : state.ink[0];
      const paperRule = effectiveDeclaration(css, anchor(paperSel), "background");
      const inkRule = effectiveDeclaration(css, anchor(inkSel), "color");
      if (!paperRule || !inkRule) {
        assert.fail(`${skin}: ${state.key} has no ${paperRule ? "" : "background "}${inkRule ? "" : "color "}declaration for ${paperSel}`);
      }
      const under = state.tr
        ? resolveValue(effectiveDeclaration(css, anchor(state.tr), "background")?.value ?? "", inline, against)
        : null;
      const paper = resolveValue(paperRule.value, inline, under ?? against);
      const ink = resolveValue(inkRule.value, inline, paper ?? against);
      assert.equal(hex(paper), measured.bg,
        `${skin}: ${state.key} paper -- the stylesheet predicts ${hex(paper)} (${paperRule.value.trim()} on ${paperRule.selector}), the engine painted ${measured.bg}`);
      assert.equal(hex(ink), measured.color,
        `${skin}: ${state.key} ink -- the stylesheet predicts ${hex(ink)} (${inkRule.value.trim()}), the engine painted ${measured.color}`);
    }
  }
});
