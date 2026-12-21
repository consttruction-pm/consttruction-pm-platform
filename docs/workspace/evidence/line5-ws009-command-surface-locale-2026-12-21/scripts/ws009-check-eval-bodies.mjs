// Local gate for witness harnesses: extract every string a harness hands to page.evaluate(), then compile it.
//
//   node ws009-check-eval-bodies.mjs apps/web/e2e/<harness>.mjs
//
// The CI witness is the only place these bodies execute — no local build serves this app on the workstation that
// writes harnesses — so a mismatched quote inside a template literal costs a red Actions run (and a slot in the
// serialised witness group) that nothing on that host would have shown. WS-009 paid exactly that on run
// 50712871813, and this parses the bodies before dispatch instead.
//
// An interpolation is replaced by a stub rather than evaluated, because the check is about the body's own literal
// characters. The stub has to know whether the interpolation sat inside a string: a bare ${x} becomes "stub", while
// the "${familyId}" inside a selector must become "stub" without adding a second pair of quotes. Getting that wrong
// reports a syntax error in a harness that runs green, which is worse than not checking — the first version of this
// file did exactly that to toolbar-rails-v26, and the six controls in logs/eval-bodies.txt are what proved it.
//
// What this gate cannot see is a body that parses and then throws. Run 50721724531 died on `({...})()`: parentheses
// group an object literal, so calling it is a TypeError with no syntax error anywhere. ws009-run-eval-bodies.mjs
// imports the extraction below and executes each body against a fake DOM for exactly that class.
import { readFileSync } from "node:fs";

/** Every literal `page.evaluate` body in a harness, with its line and stubbed interpolation. Shared with the fake-DOM runner. */
export function evalBodies(file) {
  const src = readFileSync(file, "utf8");
  const needle = ".evaluate(";
  const found = [];
  for (let at = src.indexOf(needle); at !== -1; at = src.indexOf(needle, at + needle.length)) {
    const line = src.slice(0, at).split("\n").length;
    const raw = captureArg(src, at + needle.length);
    const quote = raw[0];
    if (quote !== "`" && quote !== '"' && quote !== "'") {
      found.push({ line, skipped: raw.slice(0, 24) });
      continue;
    }
    found.push({ line, body: stubInterpolations(raw.slice(1, -1)) });
  }
  return found;
}

/** Read one argument verbatim, honouring nesting, strings and template literals; stop at the closing paren or a top-level comma. */
function captureArg(src, from) {
  let depth = 0;
  let quote = null;
  const out = [];
  for (let i = from; i < src.length; i += 1) {
    const c = src[i];
    if (quote) {
      out.push(c);
      if (c === quote && src[i - 1] !== "\\") quote = null;
      continue;
    }
    if (c === '"' || c === "'" || c === "`") {
      quote = c;
      out.push(c);
      continue;
    }
    if (c === "(") depth += 1;
    if (c === ")") {
      if (depth === 0) break;
      depth -= 1;
    }
    if (c === "," && depth === 0) break;
    out.push(c);
  }
  return out.join("").trim();
}

/** Replace every ${...} with a stub that is valid where it stood, tracking which string literal the ${ } sat inside. */
function stubInterpolations(text) {
  let out = "";
  let quote = null;
  let i = 0;
  while (i < text.length) {
    const c = text[i];
    if (c === "\\") {
      out += c + (text[i + 1] ?? "");
      i += 2;
      continue;
    }
    if (c === "$" && text[i + 1] === "{") {
      out += quote === "'" || quote === '"' ? "stub" : '"stub"';
      i = skipInterpolation(text, i);
      continue;
    }
    if (quote) {
      out += c;
      if (c === quote) quote = null;
      i += 1;
      continue;
    }
    if (c === '"' || c === "'" || c === "`") {
      quote = c;
      out += c;
      i += 1;
      continue;
    }
    out += c;
    i += 1;
  }
  return out;
}

/** Skip a `${ … }` starting at the `$`, matching braces. Returns the index just past the closing brace. */
function skipInterpolation(text, from) {
  let depth = 0;
  for (let j = from + 1; j < text.length; j += 1) {
    if (text[j] === "{") depth += 1;
    else if (text[j] === "}") {
      depth -= 1;
      if (depth === 0) return j + 1;
    }
  }
  return text.length;
}

/** Compile a stubbed body both ways: as an expression and as a statement list, because page.evaluate accepts either. */
export function compileBody(body) {
  try {
    new Function(`return (${body});`);
    return null;
  } catch (expressionError) {
    try {
      new Function(body);
      return null;
    } catch (statementError) {
      return `${expressionError.message} / ${statementError.message}`;
    }
  }
}

if (process.argv[1] && process.argv[1].endsWith("ws009-check-eval-bodies.mjs")) {
  const file = process.argv[2];
  if (!file) {
    console.log("usage: node ws009-check-eval-bodies.mjs <harness.mjs>");
    process.exit(2);
  }
  let checked = 0;
  let bad = 0;
  let skipped = 0;
  for (const entry of evalBodies(file)) {
    if (entry.skipped !== undefined) {
      skipped += 1;
      console.log(`line ${entry.line}: argument is not a literal (${entry.skipped}) - skipped`);
      continue;
    }
    checked += 1;
    const error = compileBody(entry.body);
    if (!error) continue;
    bad += 1;
    console.log(`line ${entry.line}: SYNTAX ${error}`);
    const shown = entry.body.split("\n").map((l) => l.trim()).filter(Boolean).slice(0, 2);
    for (const l of shown) console.log("   " + l.slice(0, 140));
  }
  console.log(`${file}: evaluate bodies=${checked} syntaxErrors=${bad} nonLiteralArgs=${skipped}`);
  process.exit(bad ? 1 : 0);
}
