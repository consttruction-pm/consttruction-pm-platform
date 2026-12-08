/**
 * Contrast and status-colour arithmetic for the CUBI workspace skins.
 *
 * The row in the traceability matrix asks for "light/dark contrast, status
 * signal collision and consistency tests". The palettes live in `styles.css` as
 * `--skin-*` and `--cp-ui-*` custom properties, so the assertions read the file
 * that ships rather than a copy of it that could drift: this module parses the
 * real tokens, composites the alpha values the way a browser would, and returns
 * WCAG 2.1 ratios.
 *
 * It is used by `workspace-contrast.test.ts`. Nothing in the runtime imports it:
 * a browser already composites its own layers, and duplicating the palette in
 * TypeScript would create a second source of truth to keep in step.
 */

export type Rgb = { red: number; green: number; blue: number; alpha: number };

/** WCAG 2.1 AA thresholds. 4.5:1 is body text, 3:1 is large text and UI objects. */
export const AA_TEXT = 4.5;
export const AA_LARGE_OR_UI = 3;
export const AA_INCIDENTAL_HINT = 1.5;

const HEX = /^#([0-9a-f]{3}|[0-9a-f]{4}|[0-9a-f]{6}|[0-9a-f]{8})$/i;
const RGB_FN = /^rgba?\(([^)]*)\)$/i;

/** `#abc`, `#aabbcc`, `rgb(...)`, `rgba(...)` -> channels; anything else is null. */
export function parseColor(raw: string): Rgb | null {
  const value = raw.trim();
  const hex = HEX.exec(value);
  if (hex) {
    const digits = hex[1].toLowerCase();
    if (digits.length === 3 || digits.length === 4) {
      const [r, g, b] = [0, 1, 2].map((index) => parseInt(digits[index] + digits[index], 16));
      const alpha = digits.length === 4 ? parseInt(digits[3] + digits[3], 16) / 255 : 1;
      return { red: r, green: g, blue: b, alpha };
    }
    const [r, g, b, a] = [0, 2, 4, 6].map((index) =>
      index === 6 ? (digits.length === 8 ? parseInt(digits.slice(6, 8), 16) / 255 : 1) : parseInt(digits.slice(index, index + 2), 16),
    );
    return { red: r, green: g, blue: b, alpha: a };
  }
  const fn = RGB_FN.exec(value);
  if (!fn) return null;
  const parts = fn[1].split(/[,/\s]+/).filter((part) => part.length > 0);
  if (parts.length < 3) return null;
  const channel = (token: string): number | null => {
    if (token.endsWith("%")) {
      const percent = Number(token.slice(0, -1));
      return Number.isFinite(percent) ? (percent / 100) * 255 : null;
    }
    const number = Number(token);
    return Number.isFinite(number) ? number : null;
  };
  const red = channel(parts[0]);
  const green = channel(parts[1]);
  const blue = channel(parts[2]);
  if (red === null || green === null || blue === null) return null;
  let alpha = 1;
  if (parts.length > 3) {
    const raw = parts[3].endsWith("%") ? Number(parts[3].slice(0, -1)) / 100 : Number(parts[3]);
    alpha = Number.isFinite(raw) ? Math.min(1, Math.max(0, raw)) : 1;
  }
  return { red, green, blue, alpha };
}

/** Flat colour a translucent layer produces over an opaque backdrop. */
export function composite(upper: Rgb, lower: Rgb): Rgb {
  const blend = (a: number, b: number): number => a * upper.alpha + b * (1 - upper.alpha);
  return {
    red: blend(upper.red, lower.red),
    green: blend(upper.green, lower.green),
    blue: blend(upper.blue, lower.blue),
    alpha: Math.min(1, upper.alpha + lower.alpha * (1 - upper.alpha)),
  };
}

function channelLuminance(value: number): number {
  const srgb = value / 255;
  return srgb <= 0.03928 ? srgb / 12.92 : ((srgb + 0.055) / 1.055) ** 2.4;
}

export function relativeLuminance(color: Rgb): number {
  return (
    0.2126 * channelLuminance(color.red) +
    0.7152 * channelLuminance(color.green) +
    0.0722 * channelLuminance(color.blue)
  );
}

/** WCAG 2.1 contrast ratio, 1 (identical) to 21 (black on white). */
export function contrastRatio(first: Rgb, second: Rgb): number {
  const a = relativeLuminance(first);
  const b = relativeLuminance(second);
  const lighter = Math.max(a, b);
  const darker = Math.min(a, b);
  return (lighter + 0.05) / (darker + 0.05);
}

/** Hue in degrees and saturation, used for the "same colour twice" collision test. */
export function hsl(color: Rgb): { hue: number; saturation: number; lightness: number } {
  const r = color.red / 255;
  const g = color.green / 255;
  const b = color.blue / 255;
  const max = Math.max(r, g, b);
  const min = Math.min(r, g, b);
  const delta = max - min;
  let hue = 0;
  if (delta !== 0) {
    if (max === r) hue = ((g - b) / delta) % 6;
    else if (max === g) hue = (b - r) / delta + 2;
    else hue = (r - g) / delta + 4;
    hue *= 60;
    if (hue < 0) hue += 360;
  }
  const lightness = (max + min) / 2;
  const saturation = delta === 0 ? 0 : delta / (1 - Math.abs(2 * lightness - 1));
  return { hue, saturation, lightness };
}

/**
 * Two status colours collide when a user cannot tell them apart at bar size:
 * low luminance separation *and* a small hue gap *and* both actually coloured.
 * Greys are excluded from the hue test on purpose -- they carry no signal.
 */
export function collides(first: Rgb, second: Rgb, hueGap = 25, ratioFloor = 1.6): boolean {
  const ratio = contrastRatio(first, second);
  const a = hsl(first);
  const b = hsl(second);
  const chromatic = a.saturation > 0.15 && b.saturation > 0.15;
  if (!chromatic) return ratio < 1.2;
  let hue = Math.abs(a.hue - b.hue);
  hue = Math.min(hue, 360 - hue);
  return ratio < ratioFloor && hue < hueGap;
}

/** A `selector { declarations }` pair whose body contains no nested block. */
export type CssBlock = { selector: string; body: string };

const BLOCK = /([^{}]+)\{([^{}]*)\}/g;
const THEME_SELECTOR = /^html\[data-cubi-theme="([a-z]+)"\]$/;
const BARE_ROOT = /^:root$/;

/** A selector list that paints on every skin: `:root`, optionally with classic. */
function isDefaultRoot(selector: string): boolean {
  const parts = selector.split(",").map((part) => part.trim()).filter(Boolean);
  if (!parts.length) return false;
  return parts.every((part) =>
    BARE_ROOT.test(part) || THEME_SELECTOR.exec(part)?.[1] === "classic");
}

/** A selector list that belongs to exactly one non-default skin. */
function isSkinBlock(selector: string): string | null {
  const parts = selector.split(",").map((part) => part.trim()).filter(Boolean);
  const themes = parts.map((part) => THEME_SELECTOR.exec(part)?.[1] ?? null);
  if (themes.length && themes.every((theme) => theme !== null && theme === themes[0])) {
    return themes[0] === "classic" ? null : themes[0];
  }
  return null;
}

/**
 * Every flat rule block in the stylesheet.
 *
 * Blocks nested in `@media` are picked up by their inner selector, which is the
 * right behaviour here: no palette token in `styles.css` is declared inside a
 * media query, so a selector like `html[data-cubi-theme="copper"]` always means
 * the skin's base palette.
 */
export function cssBlocks(css: string): CssBlock[] {
  const stripped = css.replace(/\/\*[\s\S]*?\*\//g, " ");
  return [...stripped.matchAll(BLOCK)].map((match) => ({
    selector: match[1].trim(),
    body: match[2],
  }));
}

/** The skin a palette block belongs to, or null when it is not a skin block. */
export function blockTheme(selector: string): string | null {
  return isSkinBlock(selector);
}

function declarations(body: string): Record<string, string> {
  const found: Record<string, string> = {};
  for (const [name, value] of Object.entries(allDeclarations(body))) {
    if (name.startsWith("--")) found[name] = value;
  }
  return found;
}

/** Every declaration in a block. Names are kept as written (custom properties are case-sensitive). */
function allDeclarations(body: string): Record<string, string> {
  const found: Record<string, string> = {};
  for (const statement of body.split(";")) {
    const [name, ...rest] = statement.split(":");
    const property = name?.trim();
    if (!property) continue;
    const value = rest.join(":").trim();
    if (value) found[property] = value;
  }
  return found;
}

/**
 * Every declaration in one rule body, property names as authored.
 *
 * The palette helpers only need the custom properties; this exists for the audits
 * that measure what a rule *paints* -- background, colour, outline -- so a tool can
 * ask whether a literal surface also carries a literal ink.
 */
export function blockDeclarations(body: string): Record<string, string> {
  return allDeclarations(body);
}

/**
 * Tokens the file declares for every skin, in document order.
 *
 * Only unconditional root blocks count. `:root[data-bar-tone="amber"]` and
 * `.cp-vd` also declare palette tokens, but they apply to one element or to a
 * user-chosen option, so folding them into the default palette would report a
 * skin colour the browser never paints. Conditional roots are exposed through
 * {@link optionOverrides} instead.
 */
export function sharedTokens(css: string): Record<string, string> {
  const found: Record<string, string> = {};
  for (const block of cssBlocks(css)) {
    if (isDefaultRoot(block.selector)) Object.assign(found, declarations(block.body));
  }
  return found;
}

/**
 * Palette values a user option switches, keyed by `<attribute>=<value>`.
 *
 * Covers the Bars-dialog tone picker (`:root[data-bar-tone="amber"]`), which is
 * where two status signals can be made identical by design.
 */
export function optionOverrides(css: string): Record<string, Record<string, string>> {
  const found: Record<string, Record<string, string>> = {};
  for (const block of cssBlocks(css)) {
    for (const part of block.selector.split(",").map((p) => p.trim())) {
      const match = /^:root\[([\w-]+)="([^"]+)"\]$/.exec(part);
      if (!match) continue;
      const declarationsOfOption = declarations(block.body);
      if (!Object.keys(declarationsOfOption).length) continue;
      found[`${match[1]}=${match[2]}`] = { ...found[`${match[1]}=${match[2]}`], ...declarationsOfOption };
    }
  }
  return found;
}

/** Tokens a skin declares for itself, exactly as written. */
export function themeTokens(css: string, theme: string): Record<string, string> {
  const found: Record<string, string> = {};
  if (theme === "classic") return found;
  for (const block of cssBlocks(css)) {
    if (isSkinBlock(block.selector) === theme) Object.assign(found, declarations(block.body));
  }
  return found;
}

/** Every skin that declares its own palette tokens. */
export function themedSkins(css: string): string[] {
  const names: string[] = [];
  for (const block of cssBlocks(css)) {
    const theme = isSkinBlock(block.selector);
    if (theme && !names.includes(theme)) names.push(theme);
  }
  return names;
}

/** What a browser ends up using for a skin: shared declarations, then its own. */
export function paletteFor(css: string, theme: string): Record<string, string> {
  return { ...sharedTokens(css), ...themeTokens(css, theme) };
}

/** The same palette with one user option applied, e.g. `data-bar-tone="amber"`. */
export function paletteWithOption(css: string, theme: string, option: string): Record<string, string> {
  return { ...paletteFor(css, theme), ...(optionOverrides(css)[option] ?? {}) };
}

const VARIABLE = /var\(\s*(--[\w-]+)\s*(?:,\s*([^)]*))?\)/;

/**
 * Resolve one palette entry to the flat colour the browser paints.
 *
 * `against` is the surface a translucent token actually sits on *in that skin*,
 * never a fixed white: compositing `rgba(76,200,216,.2)` over white instead of
 * over the graphite surface is how a dark theme gets wrongly failed.
 * `var(--x, fallback)` follows the same rule the browser uses.
 */
export function resolveToken(
  palette: Record<string, string>,
  token: string,
  against: Rgb,
  depth = 0,
): Rgb | null {
  if (depth > 6) return null;
  const raw = palette[token];
  if (raw === undefined) return null;
  const variable = VARIABLE.exec(raw);
  if (variable) {
    const resolved = resolveToken(palette, variable[1], against, depth + 1);
    if (resolved) return resolved.alpha < 1 ? composite(resolved, against) : resolved;
    const fallback = variable[2] ? parseColor(variable[2]) : null;
    return fallback ? (fallback.alpha < 1 ? composite(fallback, against) : fallback) : null;
  }
  const color = parseColor(raw);
  if (!color) return null;
  return color.alpha < 1 ? composite(color, against) : color;
}

/** The colour a translucent skin layer lands on: its own surface over its own page. */
export function baseSurface(palette: Record<string, string>): Rgb {
  const opaque = { red: 255, green: 255, blue: 255, alpha: 1 };
  const page = resolveToken(palette, "--skin-bg", opaque);
  const surface = resolveToken(palette, "--skin-surface", page ?? opaque);
  return surface ?? page ?? opaque;
}

const COLOR_STOP = /(#[0-9a-f]{3,8}\b|rgba?\([^)]*\))/gi;

/** Splits on commas that are not nested inside `var(...)`/`rgb(...)`. */
function splitArguments(text: string): string[] {
  const parts: string[] = [];
  let depth = 0;
  let current = "";
  for (const char of text) {
    if (char === "(") depth += 1;
    if (char === ")") depth -= 1;
    if (char === "," && depth === 0) { parts.push(current); current = ""; continue; }
    current += char;
  }
  if (current.trim()) parts.push(current);
  return parts.map((part) => part.trim());
}

/** `var(--x, fallback)` with the fallback taken to its matching paren, not the first `)`. */
function parseVariable(text: string): { token: string; fallback: string } | null {
  const match = /^var\(\s*(--[\w-]+)\s*(?:,\s*([\s\S]*))?\)$/.exec(text.trim());
  if (!match) return null;
  return { token: match[1], fallback: (match[2] ?? "").trim() };
}

/**
 * Resolve one colour expression: a token reference, a literal, or a nested `var()`.
 *
 * The stylesheet nests these (`var(--cp-p6-bg-color, var(--skin-surface, #fff))`)
 * because the Table Style variables are written by the app at runtime and are absent
 * from the file, so a resolver that stops at the first `)` sees a truncated fallback.
 */
export function resolveValue(
  text: string,
  palette: Record<string, string>,
  against: Rgb,
  depth = 0,
): Rgb | null {
  if (depth > 6) return null;
  const trimmed = text.trim();
  const variable = parseVariable(trimmed);
  if (variable) {
    const declared = palette[variable.token];
    if (declared !== undefined) {
      const resolved = resolveValue(declared, palette, against, depth + 1);
      if (resolved) return resolved.alpha < 1 ? composite(resolved, against) : resolved;
    }
    if (variable.fallback) {
      const fallback = resolveValue(variable.fallback, palette, against, depth + 1);
      if (fallback) return fallback.alpha < 1 ? composite(fallback, against) : fallback;
    }
    return null;
  }
  const mixed = parseColorMix(trimmed, palette, against, depth);
  if (mixed) return mixed;
  const color = parseColor(trimmed);
  if (!color) return null;
  return color.alpha < 1 ? composite(color, against) : color;
}

const COLOR_MIX = /^color-mix\(\s*in\s+([a-z-]+)\s*,\s*([\s\S]+?)\s+([\d.]+)%\s*,\s*([\s\S]+?)\s*(?:([\d.]+)%\s*)?\)$/i;

/**
 * `color-mix(in srgb, A 70%, B 30%)` flattened to one colour.
 *
 * The activity bands in `styles.css` are built with this function, so a measurement
 * tool that cannot read it silently treats a painted band as unpainted.
 */
export function parseColorMix(
  text: string,
  palette: Record<string, string>,
  against: Rgb,
  depth = 0,
): Rgb | null {
  if (depth > 6) return null;
  const match = COLOR_MIX.exec(text.trim());
  if (!match) return null;
  const first = resolveValue(match[2], palette, against, depth + 1);
  const second = resolveValue(match[4], palette, against, depth + 1);
  if (!first || !second) return null;
  const share = parseFloat(match[5] ?? match[3]) / 100;
  const weight = match[5] === undefined ? 1 - share : share;
  return mix(first, second, weight);
}

/** `first` blended toward `second` by `shareOfSecond` (sRGB, as the browser does). */
export function mix(first: Rgb, second: Rgb, shareOfSecond: number): Rgb {
  const share = Math.min(1, Math.max(0, shareOfSecond));
  return {
    red: first.red * (1 - share) + second.red * share,
    green: first.green * (1 - share) + second.green * share,
    blue: first.blue * (1 - share) + second.blue * share,
    alpha: 1,
  };
}

/**
 * Every flat colour a declaration can paint on `against`.
 *
 * Covers the three forms the palette actually uses: a solid value, a gradient
 * (judged on each stop), and a `color-mix` over the row's own paper.
 */
export function resolvePaintStops(
  value: string,
  palette: Record<string, string>,
  against: Rgb,
): Rgb[] {
  if (/gradient\(/i.test(value)) {
    const stops = [...value.matchAll(COLOR_STOP)]
      .map((match) => parseColor(match[1]))
      .filter((color): color is Rgb => color !== null)
      .map((color) => (color.alpha < 1 ? composite(color, against) : color));
    return stops.length ? stops : [against];
  }
  const flat = resolveValue(value, palette, against);
  return flat ? [flat] : [];
}

/**
 * Every colour a backdrop token can paint.
 *
 * `--skin-grid-head` is a flat colour in the classic skin and a two-stop
 * gradient in the layered ones. Text sitting on a gradient has to clear the
 * ratio against *both* stops, so the backdrop resolves to a list and callers
 * assert against the worst entry.
 */
export function backdrops(
  palette: Record<string, string>,
  token: string,
  against: Rgb,
): Rgb[] {
  const raw = palette[token];
  if (raw === undefined) return [];
  return resolvePaintStops(raw, palette, against);
}

const LAYERED_SCOPED = /\[\s*data-cubi-theme-surface\s*=\s*"layered"\s*\]/;
const THEME_SCOPED = /\[\s*data-cubi-theme\s*=\s*"([a-z]+)"\s*\]/g;
const BARE_SKIN_USAGE = /var\(\s*(--skin-[\w-]+)\s*\)/g;

/** The default skin, which never carries `data-cubi-theme-surface="layered"`. */
export const DEFAULT_SKIN = "classic";

/**
 * The cascade weight of one selector as `(id, class, type)`.
 *
 * A selector list weighs its most specific argument. `:not()`, `:is()` and `:has()`
 * contribute the weight of their most specific argument, `:where()` nothing, any other
 * functional pseudo-class weighs exactly one class with its argument weighing nothing,
 * and a pseudo-element counts as a type -- the accounting the spec uses. This exists
 * because two rules in `styles.css` can carry the same colour and still disagree: the
 * P6-fidelity stripe rule sits later in the file than the filter band and beats it on
 * document order when their weights are equal, which no palette test can see.
 */
export function specificity(selector: string): [number, number, number] {
  return splitArguments(selector)
    .map(specificityOfSingle)
    .reduce((best, next) => (compareWeights(next, best) > 0 ? next : best), [0, 0, 0]);
}

function compareWeights(first: [number, number, number], second: [number, number, number]): number {
  for (let index = 0; index < 3; index += 1) {
    if (first[index] !== second[index]) return first[index] - second[index];
  }
  return 0;
}

function specificityOfSingle(selector: string): [number, number, number] {
  // `:nth-child(even)` must not leave "even" behind looking like an element name, so a
  // functional pseudo-class is dropped whole before the type scan.
  let argument: [number, number, number] = [0, 0, 0];
  const unwrapped = selector.replace(
    /:(?:not|is|has)\(((?:[^()]|\([^()]*\))*)\)/gi,
    (_match, args: string) => {
      const inner = specificity(args);
      argument = [argument[0] + inner[0], argument[1] + inner[1], argument[2] + inner[2]];
      return " ";
    });
  const functional = unwrapped.match(/(?<!:):(?!:)[a-z-]+\([^)]*\)/gi) ?? [];
  const body = unwrapped.replace(/(?<!:):(?!:)[a-z-]+\([^)]*\)/gi, " ");
  const ids = (body.match(/#[\w-]+/g) ?? []).length;
  const attributes = (body.match(/\[[^\]]*\]/g) ?? []).length;
  const classes = (body.match(/\.[\w-]+/g) ?? []).length;
  const pseudoElements = (body.match(/::[a-z-]+/gi) ?? []).length;
  const pseudoClasses = (body.match(/(?<!:):(?!:)[a-z-]+/gi) ?? []).length +
    functional.filter((name) => !/^:where\(/i.test(name)).length;
  const bare = body
    .replace(/::?[a-z-]+/gi, " ")
    .replace(/#[\w-]+/g, " ")
    .replace(/\[[^\]]*\]/g, " ")
    .replace(/\.[\w-]+/g, " ")
    .replace(/[>+~*(),]/g, " ");
  const types = (bare.match(/[a-z][a-z0-9-]*/gi) ?? []).length + pseudoElements;
  return [ids + argument[0], classes + attributes + pseudoClasses + argument[1], types + argument[2]];
}

/** Negative when `first` is weaker, positive when it is stronger, zero on a tie. */
export function compareSpecificity(first: string, second: string): number {
  const a = specificity(first);
  const b = specificity(second);
  for (let index = 0; index < 3; index += 1) {
    if (a[index] !== b[index]) return a[index] - b[index];
  }
  return 0;
}

/**
 * The declaration a browser ends up applying for one property of one selector.
 *
 * Cascade order, not file order of the first match: `.cp-gantt-bar.is-critical`
 * is declared twice, and asserting against the earlier block would measure a rule
 * the live page never paints (confirmed against the running preview, where the
 * effective outline was the 1px literal from the later block). Specificity is out
 * of scope here because both re-declarations have identical specificity; the
 * helper is documented as last-flat-rule-wins.
 */
export function effectiveDeclaration(
  css: string,
  selector: RegExp,
  property: string,
): { value: string; selector: string } | null {
  const wanted = property.toLowerCase();
  for (const block of [...cssBlocks(css)].reverse()) {
    const matched = block.selector.split(",").map((part) => part.trim()).filter((part) => selector.test(part));
    if (!matched.length) continue;
    const found = allDeclarations(block.body);
    const name = Object.keys(found).find((key) => key.toLowerCase() === wanted);
    if (name !== undefined) return { value: found[name], selector: matched.join(", ") };
  }
  return null;
}

/**
 * Whether one rule can paint the given skin.
 *
 * Layered styling is gated on `data-cubi-theme-surface="layered"`, which
 * `applyWorkspaceTheme` sets for every skin except classic, and a skin block is
 * gated on its own `data-cubi-theme` value. A token that only ever appears in
 * layered rules is therefore not a classic defect -- asserting that would fail
 * the suite for a rule the browser never applies.
 */
export function appliesToSelector(selector: string, skin: string): boolean {
  for (const part of selector.split(",")) {
    const themes = [...part.matchAll(THEME_SCOPED)].map((match) => match[1]);
    const layeredOnly = LAYERED_SCOPED.test(part);
    if (themes.length && !themes.includes(skin)) continue;
    if (layeredOnly && skin === DEFAULT_SKIN) continue;
    return true;
  }
  return false;
}

/**
 * `var(--skin-*)` uses without a fallback that the skin never declares.
 *
 * Each entry carries the rule that uses it, so a failure points at the selector
 * instead of just a missing name.
 */
export function missingSkinTokens(css: string, skin: string): Array<{ token: string; selector: string }> {
  const palette = paletteFor(css, skin);
  const missing = new Map<string, string>();
  for (const block of cssBlocks(css)) {
    if (!appliesToSelector(block.selector, skin)) continue;
    for (const match of block.body.matchAll(BARE_SKIN_USAGE)) {
      const token = match[1];
      if (palette[token] === undefined && !missing.has(token)) {
        missing.set(token, block.selector.replace(/\s+/g, " ").slice(0, 120));
      }
    }
  }
  return [...missing].map(([token, selector]) => ({ token, selector })).sort((a, b) => a.token.localeCompare(b.token));
}

/**
 * Every `var(--token)` use with no fallback whose token is declared nowhere.
 *
 * A declaration on any selector counts: `.cp-wb { --wb-navy: ... }` is a real
 * declaration for everything inside that subtree. What does not count is a token
 * no rule ever defines -- `var(--x)` with no fallback then resolves to nothing,
 * the property is invalid at computed-value time, and the intended colour
 * silently disappears.
 */
export function undeclaredUsages(css: string): Array<{ token: string; selector: string }> {
  const declared = new Set<string>();
  for (const block of cssBlocks(css)) {
    for (const token of Object.keys(declarations(block.body))) declared.add(token);
  }
  const found = new Map<string, string>();
  for (const block of cssBlocks(css)) {
    for (const match of block.body.matchAll(/var\(\s*(--[\w-]+)\s*\)/g)) {
      const token = match[1];
      if (!declared.has(token) && !found.has(token)) {
        found.set(token, block.selector.replace(/\s+/g, " ").slice(0, 120));
      }
    }
  }
  return [...found].map(([token, selector]) => ({ token, selector })).sort((a, b) => a.token.localeCompare(b.token));
}


/** Every `--skin-*` token any palette block declares, for the parity check. */
export function skinTokenUniverse(css: string): string[] {
  const names = new Set<string>();
  for (const block of cssBlocks(css)) {
    const theme = isSkinBlock(block.selector);
    if (theme === null && !isDefaultRoot(block.selector)) continue;
    for (const token of Object.keys(declarations(block.body))) {
      if (token.startsWith("--skin-")) names.add(token);
    }
  }
  return [...names].sort();
}

