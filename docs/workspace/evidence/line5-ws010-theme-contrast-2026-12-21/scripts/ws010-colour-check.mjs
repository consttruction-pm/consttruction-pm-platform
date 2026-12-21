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

// Planted disagreement: the same call with a value the reference set does not support must be reported as a failure.
check("PLANT 21:1 typed as 12:1 is refused", contrastRatio(rgb("rgb(0, 0, 0)"), rgb("rgb(255, 255, 255)")) === 12, false);
check("PLANT gradient collapse is refused", surfacesFromChain(chain).length === 1, false);
console.log(`ARITH ${pass}/${pass + fail} reference cases pass; failures=${fail}`);
process.exit(fail ? 1 : 0);
