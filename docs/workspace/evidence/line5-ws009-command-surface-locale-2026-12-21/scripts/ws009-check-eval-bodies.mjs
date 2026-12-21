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
// A stub also has to know what the interpolation expands to, which no token can know: see CODE_STUBS. That guess is
// the third CI-green harness this instrument called broken, and logs/eval-bodies.txt now carries all three classes.
//
// What this gate cannot see is a body that parses and then throws. Run 50721724531 died on `({...})()`: parentheses
// group an object literal, so calling it is a TypeError with no syntax error anywhere. ws009-run-eval-bodies.mjs
// imports the extraction below and executes each body against a fake DOM for exactly that class.
import { readFileSync } from "node:fs";

// A body can only be compiled once its interpolations are replaced, and no single replacement is right everywhere.
// `${JSON.stringify(path)}` wants an expression, so `"stub"` fits; but wbs-hierarchy-v26:136 has
// `${body === undefined ? "" : \`body: JSON.stringify(…),\`}`, whose expansion is a whole property plus its comma, and
// a quoted token inside `{ … }` is exactly the "Unexpected string" this file used to report for that CI-green harness.
// An interpolation in statement position wants the third shape, because a token there runs into the next line's `return`
// with no separator. So each interpolation is stubbed every way in CODE_STUBS and the body is clean if any one shape
// compiles. A defect in the body's own literal characters survives all three — which the planted cases measure.
const CODE_STUBS = ['"stub"', "_ws009stub", ""];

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
    const variants = CODE_STUBS.map((stub) => stubInterpolations(raw.slice(1, -1), stub));
    found.push({ line, body: variants[0], variants });
  }
  return found;
}

/** Read one argument verbatim, honouring nesting, strings and template literals; stop at the closing paren or a top-level comma. */
function captureArg(src, from) {
  // A string is opaque, but a `${ … }` inside a template literal is code again, and that code can open another
  // template. Flattening that to a single quote flag ends the outer template early: wbs-hierarchy-v26:136 has
  // `${body === undefined ? "" : \`body: …\`}`, the inner backtick closed the outer one, and the capture then stopped
  // at a comma that was never at the call's top level — a truncated body, reported as a syntax error in a harness CI
  // has witnessed green. The controls in logs/eval-bodies.txt are what surfaced it, which is the whole reason they run.
  const stack = [];
  let depth = 0;
  const out = [];
  for (let i = from; i < src.length; i += 1) {
    const c = src[i];
    const top = stack[stack.length - 1];
    if (top && top.kind === "string") {
      if (c === "\\") { out.push(c, src[i + 1] ?? ""); i += 1; continue; }
      if (top.template && c === "$" && src[i + 1] === "{") { stack.push({ kind: "interp", depth: 0 }); out.push(c, "{"); i += 1; continue; }
      out.push(c);
      if (c === top.q) stack.pop();
      continue;
    }
    // A code context: the call's own top level, or the inside of a `${ … }`. Opening a string here is what makes the
    // nesting work, so this test has to come before the interpolation branch below.
    if (c === '"' || c === "'" || c === "`") {
      stack.push({ kind: "string", q: c, template: c === "`" });
      out.push(c);
      continue;
    }
    if (top && top.kind === "interp") {
      out.push(c);
      if (c === "{") top.depth += 1;
      else if (c === "}") { if (top.depth === 0) stack.pop(); else top.depth -= 1; }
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
function stubInterpolations(text, codeStub = CODE_STUBS[0]) {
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
      // Inside a ' ' or " " literal a quoted token would close the string early; in a code context the caller's shape decides.
      out += quote === "'" || quote === '"' ? "stub" : codeStub;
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

/** An entry is clean when any stub shape compiles; a defect in the body's own literal characters survives every shape. */
export function compileEntry(entry) {
  const variants = entry.variants ?? [entry.body];
  let last = null;
  for (const body of variants) {
    const error = compileBody(body);
    if (!error) return null;
    last = error;
  }
  return `${last} / all ${variants.length} stub shapes failed`;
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
    const error = compileEntry(entry);
    if (!error) continue;
    bad += 1;
    console.log(`line ${entry.line}: SYNTAX ${error}`);
    const shown = entry.body.split("\n").map((l) => l.trim()).filter(Boolean).slice(0, 2);
    for (const l of shown) console.log("   " + l.slice(0, 140));
  }
  console.log(`${file}: evaluate bodies=${checked} syntaxErrors=${bad} nonLiteralArgs=${skipped}`);
  process.exit(bad ? 1 : 0);
}
