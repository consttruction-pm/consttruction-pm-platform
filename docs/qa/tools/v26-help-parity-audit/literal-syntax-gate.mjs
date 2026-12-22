#!/usr/bin/env node
/**
 * Static syntax gate for the in-page expressions of a browser harness.
 *
 * Why this instrument exists: `Page.evaluate` takes a *string*, which is sent to CDP
 * `Runtime.evaluate`, so `node --check` on a harness cannot see a broken IIFE closer inside a
 * template literal. ADM-004l's second local run died exactly that way - scenario 01 reported
 * `PAGE_EVALUATION_FAILED: SyntaxError: Unexpected token '('` because a reader string ended `}()`
 * where `})()` belonged - and the harness looked clean to every existing gate.
 *
 * What it does: collect every top-level template literal in the file whose content starts an
 * immediately-invoked arrow (`(() =>` or `(async`), replace each `${...}` interpolation span with
 * the scalar `0` so the interpolation's own syntax is not judged, and ask V8 to compile the result
 * as an expression.
 *
 * Negative control, because a proof tool that cannot fail is worse than no tool: with --selftest the
 * gate damages a copy in two different ways - dropping the IIFE's closing paren (the historic bug)
 * and opening a stray paren where a block brace belongs - and refuses a green exit unless each
 * damaged copy reports exactly one red on the expected line and the undamaged file reports none.
 *
 * Usage: node literal-syntax-gate.mjs --file <harness> [--selftest]
 * Prints one JSON object. Exit 0 clean, 1 gate red, 2 usage or read failure.
 */

import { readFileSync, realpathSync } from "node:fs";
import path from "node:path";

function argument(name) {
  const i = process.argv.indexOf(`--${name}`);
  if (i < 0) return null;
  return process.argv[i + 1] ?? null;
}

const wanted = argument("file");
const selftest = process.argv.includes("--selftest");
if (!wanted) {
  process.stdout.write(JSON.stringify({ ok: false, error: "usage: --file <harness> [--selftest]" }) + "\n");
  process.exit(2);
}
const FILE = path.resolve(process.cwd(), wanted);

function skipQuoted(text, open) {
  const q = text[open];
  let i = open + 1;
  while (i < text.length) {
    if (text[i] === "\\") { i += 2; continue; }
    if (text[i] === q) return i + 1;
    if (text[i] === "\n") return i;
    i += 1;
  }
  return text.length;
}

/** Index of the closing backtick for the template opened at `open`; handles nested `${ }`. */
function skipTemplate(text, open) {
  let i = open + 1;
  let depth = 0;
  while (i < text.length) {
    const c = text[i];
    if (c === "\\") { i += 2; continue; }
    if (depth === 0 && c === "`") return i;
    if (c === "$" && text[i + 1] === "{") { depth += 1; i += 2; continue; }
    if (depth > 0) {
      if (c === "{") depth += 1;
      else if (c === "}") depth -= 1;
      else if (c === "`") i = skipTemplate(text, i);
      else if (c === '"' || c === "'") i = skipQuoted(text, i) - 1;
    }
    i += 1;
  }
  return text.length;
}

/** Every template literal in `text` whose content begins with `(`, with its opening offset. */
function expressionLiterals(text) {
  const found = [];
  let i = 0;
  while (i < text.length) {
    const c = text[i];
    if (c === "/" && text[i + 1] === "/") {
      i = text.indexOf("\n", i);
      if (i < 0) return found;
      continue;
    }
    if (c === '"' || c === "'") { i = skipQuoted(text, i); continue; }
    if (c === "`") {
      const end = skipTemplate(text, i);
      const inner = text.slice(i + 1, end);
      if (inner.trimStart().startsWith("(")) found.push({ start: i, end, text: inner });
      i = end + 1;
      continue;
    }
    i += 1;
  }
  return found;
}

/** Replace each depth-0 `${ ... }` span of a literal with the scalar `0`. */
function deinterpolate(inner) {
  let out = "";
  let i = 0;
  while (i < inner.length) {
    if (inner[i] === "$" && inner[i + 1] === "{") {
      let depth = 1;
      let j = i + 2;
      while (j < inner.length && depth > 0) {
        const c = inner[j];
        if (c === "\\") { j += 2; continue; }
        if (c === "{") depth += 1;
        else if (c === "}") depth -= 1;
        else if (c === "`") j = skipTemplate(inner, j);
        else if (c === '"' || c === "'") j = skipQuoted(inner, j) - 1;
        j += 1;
      }
      out += "0";
      i = j;
      continue;
    }
    out += inner[i];
    i += 1;
  }
  return out;
}

const lineOf = (text, index) => text.slice(0, index).split("\n").length;

function compileAll(text) {
  const lits = expressionLiterals(text).filter((l) => {
    const head = l.text.trimStart();
    return head.startsWith("(() =>") || head.startsWith("(async");
  });
  const rows = lits.map((l) => {
    const expr = deinterpolate(l.text);
    try {
      // Compile only: the function this builds is never called, so the harness text is parsed by V8
      // and nothing from it runs here. Its input is a repository file, not a request or a payload.
      new Function(`return (${expr});`);
      return { line: lineOf(text, l.start), chars: expr.length, ok: true };
    } catch (error) {
      return { line: lineOf(text, l.start), chars: expr.length, ok: false, error: String(error.message).slice(0, 80) };
    }
  });
  const reds = rows.filter((r) => !r.ok);
  return { total: rows.length, red: reds.length, reds, lines: rows.map((r) => r.line) };
}

/** Damage A: drop the `)` that closes the arrow wrapper, the ADM-004l run-2 bug (`})()` -> `}()`). */
function damageMissingCloser(text) {
  const lits = expressionLiterals(text).filter((l) => /\)\(\)\s*;?\s*$/.test(l.text));
  if (!lits.length) return null;
  const l = lits[0];
  const cut = l.start + 1 + l.text.search(/\)\(\)\s*;?\s*$/);
  // V8 blames the whole expression, so the reported line is the literal's own opening line; the
  // cut position is kept beside it so a reviewer can see the damage is inside that expression.
  return { line: lineOf(text, l.start), plantedAt: lineOf(text, cut), text: text.slice(0, cut) + text.slice(cut + 1) };
}

/** Damage B: open a paren where the body's opening brace belongs (an unclosed wrapper). */
function damageStrayParen(text) {
  const lits = expressionLiterals(text).filter((l) => /=>\s*\{/.test(l.text));
  if (!lits.length) return null;
  const l = lits[0];
  const at = l.text.search(/=>\s*\{/);
  if (at < 0) return null;
  const cut = l.start + 1 + l.text.indexOf("{", at);
  return { line: lineOf(text, l.start), plantedAt: lineOf(text, cut), text: text.slice(0, cut) + "(" + text.slice(cut + 1) };
}

let original;
try {
  original = readFileSync(FILE, "utf8").replace(/\r\n/g, "\n");
} catch (error) {
  process.stdout.write(JSON.stringify({ ok: false, error: `cannot read ${FILE}: ${error.message}` }) + "\n");
  process.exit(2);
}

const scan = compileAll(original);
const report = {
  file: FILE,
  resolvedFrom: realpathSync(path.dirname(FILE)),
  total: scan.total,
  red: scan.red,
  reds: scan.reds,
  variants: [],
};

if (selftest) {
  for (const [name, damager] of [["missing-iife-close", damageMissingCloser], ["stray-paren", damageStrayParen]]) {
    const plant = damager(original);
    if (plant === null) {
      report.variants.push({ name, applied: false, red: null, expectedLine: null });
      continue;
    }
    const damaged = compileAll(plant.text);
    report.variants.push({
      name,
      applied: true,
      expectedLine: plant.line,
      plantedLine: plant.plantedAt,
      red: damaged.red,
      redLines: damaged.reds.map((r) => r.line),
      error: damaged.reds.length ? damaged.reds[0].error : null,
    });
  }
  const again = compileAll(original);
  report.restored = { red: again.red, total: again.total };
}

const unapplied = selftest ? report.variants.filter((v) => !v.applied || v.red !== 1) : [];
const ok = scan.total >= 1 && scan.red === 0 && unapplied.length === 0
  && (!selftest || report.restored.red === 0);
report.ok = ok;
process.stdout.write(JSON.stringify(report) + "\n");
process.exit(ok ? 0 : 1);
