/**
 * Static scan of the witness driver's scenario bodies.
 *
 * The runtime guard in `witness-control.mjs` can only reject a collision in a body that executes, and this
 * unit's defect (`DRIVER_FIELD_COLLISION S6-REFUSED: status`) surfaced on the fallback composition long
 * after twenty-one enabled rows had passed the same rule unnoticed. Proving the fix needs a scan over
 * every registered body, which needs a parser: the driver is full of regular-expression literals whose
 * braces and quotes defeat any hand-rolled walker, so the project's own TypeScript is used here.
 *
 * Spread entries are resolved rather than skipped, because a page-side object is exactly how the `status`
 * column reached the ledger. Four shapes are followed: a local object literal, an inline
 * `page.evaluate(( ) => ...)` callback, a template-literal page source (`page.evaluate(\`(() => ({...}))\`)`,
 * where every `${...}` hole is replaced by an identifier before the string is parsed), and a driver helper
 * that builds such a string (`readLatestAssistant(...)`). A spread that still cannot be resolved is
 * reported in `unresolved_spreads` instead of being counted as clean: the ledger's `returned_fields`
 * column covers those rows at run time, and the instrument says which rows it is guessing about.
 */
import { createRequire } from "node:module";
import { HARNESS_RECORD_FIELDS } from "./witness-control.mjs";

// `typescript` is apps/web's own declared devDependency, and a top-level import of it used to decide this file's
// fate before any caller could say why: measured 2026-12-28 on a checkout with no node_modules, `node --test
// e2e/witness-control.test.mjs` died with ERR_MODULE_NOT_FOUND at import time, and every leg in that file - the
// twelve that do not need a parser included - went unreached. The parser is resolved lazily now, and the
// condition is a named one the callers can skip on. Anything other than "not found" still propagates.
const requireFromCheckout = createRequire(import.meta.url);
const ts = (() => {
  try {
    return requireFromCheckout("typescript");
  } catch (error) {
    if (error?.code === "MODULE_NOT_FOUND" || error?.code === "ERR_MODULE_NOT_FOUND") return null;
    throw error;
  }
})();

export const TYPESCRIPT_UNAVAILABLE = "typescript-unavailable";
/** The sentence a skipping leg prints, and the reason `parser()` refuses. Exported so callers quote it verbatim. */
export const TYPESCRIPT_UNAVAILABLE_REASON =
  `${TYPESCRIPT_UNAVAILABLE}: apps/web declares "typescript": "^5.0.0" and this checkout resolves no `
  + "node_modules, so e2e/witness-scan.mjs has no parser to walk the driver with. The legs that parse skip; CI "
  + "installs the dependency and runs them for real.";

export function typescriptAvailable() {
  return ts !== null;
}

function parser() {
  if (!ts) {
    const error = new Error(TYPESCRIPT_UNAVAILABLE_REASON);
    error.code = TYPESCRIPT_UNAVAILABLE;
    throw error;
  }
  return ts;
}

const FILE_NAME = "assistant-native-witness.mjs";
const PAGE_NAME = "page-side-source.mjs";

export function parseModule(source, fileName = FILE_NAME) {
  const api = parser();
  return api.createSourceFile(fileName, source, api.ScriptTarget.ES2022, true, api.ScriptKind.MJS);
}

function isFunctionBoundary(node) {
  return ts.isArrowFunction(node) || ts.isFunctionExpression(node)
    || ts.isFunctionDeclaration(node) || ts.isMethodDeclaration(node);
}

function unquote(text) {
  return text.replace(/^["'`]|["'`]$/g, "");
}

/** Top-level property names of an object literal, plus the identifiers it spreads. */
function literalEntries(node, sf) {
  const keys = [];
  const spreads = [];
  for (const prop of node.properties) {
    if (ts.isSpreadAssignment(prop)) {
      spreads.push(prop.expression.getText(sf).trim());
      continue;
    }
    if (ts.isShorthandPropertyAssignment(prop)) { keys.push(prop.name.getText(sf)); continue; }
    if (!prop.name) continue;
    keys.push(ts.isComputedPropertyName(prop.name)
      ? `[computed:${prop.name.getText(sf)}]`
      : unquote(prop.name.getText(sf)));
  }
  return { keys, spreads };
}

function objectBody(node) {
  let body = node.body;
  if (!body) return null;
  while (body && ts.isParenthesizedExpression(body)) body = body.expression;
  return body && ts.isObjectLiteralExpression(body) ? body : null;
}

/** Object-literal keys returned by `fn` itself, ignoring anything a nested callback returns. */
function returnedKeys(fn, sf) {
  const keys = [];
  const spreads = [];
  const bare = [];
  const collect = (expr) => {
    let inner = expr;
    while (ts.isParenthesizedExpression(inner)) inner = inner.expression;
    if (ts.isObjectLiteralExpression(inner)) {
      const entries = literalEntries(inner, sf);
      keys.push(...entries.keys);
      spreads.push(...entries.spreads);
    } else if (ts.isIdentifier(inner)) {
      // `return view;` publishes the whole evaluated object, so the identifier is resolved like a spread.
      bare.push(inner.getText(sf));
    }
  };
  if (isFunctionBoundary(fn)) {
    const concise = objectBody(fn);
    if (concise) collect(concise);
  }
  const walk = (node) => {
    if (node !== fn && isFunctionBoundary(node)) return;
    if (ts.isReturnStatement(node) && node.expression) collect(node.expression);
    ts.forEachChild(node, walk);
  };
  walk(fn);
  return { keys, spreads, bare };
}

/**
 * The JavaScript text a template-literal argument carries. Each `${...}` hole becomes the identifier
 * `HOLE`, which keeps the source parseable: the holes sit in value positions in this driver, and a
 * computed key becomes `[computed:HOLE]`, which is reported rather than guessed at.
 */
function templateSource(node) {
  if (ts.isNoSubstitutionTemplateLiteral(node) || ts.isStringLiteral(node)) return node.text;
  if (ts.isTemplateExpression(node)) {
    return node.head.text
      + node.templateSpans.map((span) => ` HOLE ${span.literal.text}`).join("");
  }
  return null;
}

function findFunctionDeclaration(sf, name) {
  let found = null;
  const walk = (node) => {
    if (found) return;
    if ((ts.isFunctionDeclaration(node) || ts.isVariableDeclaration(node))
      && node.name && node.name.getText(sf) === name) {
      found = node;
      return;
    }
    ts.forEachChild(node, walk);
  };
  walk(sf);
  return found;
}

/** The template text a driver helper returns, for helpers such as `readLatestAssistant` that build page source. */
function firstReturnedString(decl, sf) {
  let found = null;
  const walk = (node) => {
    if (found) return;
    if (ts.isReturnStatement(node) && node.expression) {
      const text = templateSource(node.expression);
      if (text !== null) { found = text; return; }
    }
    ts.forEachChild(node, walk);
  };
  walk(decl);
  return found;
}

/**
 * Keys a page-side source string publishes: the entry function is the first function in the evaluated
 * text, and its own returned shape is the published one.
 */
function keysFromPageSource(text) {
  if (!text || !/[({]/.test(text)) return null;
  const sf = parseModule(text, PAGE_NAME);
  let entry = null;
  const find = (node) => {
    if (entry) return;
    if (isFunctionBoundary(node)) { entry = node; return; }
    ts.forEachChild(node, find);
  };
  find(sf);
  return entry ? resolveReturnKeys(entry, sf) : null;
}

/** Keys an evaluated argument contributes, across the three shapes this driver uses. */
function evalKeys(arg, sf) {
  if (isFunctionBoundary(arg)) return resolveReturnKeys(arg, sf);
  if (ts.isCallExpression(arg)) {
    if (arg.expression && ts.isIdentifier(arg.expression)) {
      const decl = findFunctionDeclaration(sf, arg.expression.getText(sf));
      const text = decl ? firstReturnedString(decl, sf) : null;
      return text === null ? null : keysFromPageSource(text);
    }
    return null;
  }
  const text = templateSource(arg);
  return text === null ? null : keysFromPageSource(text);
}

/**
 * Keys a spread identifier can contribute: a local `const view = { ... }`, or the object a
 * `page.evaluate` publishes. Returns null when the initializer is not statically visible.
 */
export function resolveIdentifierKeys(root, name, sf) {
  parser();
  let found = null;
  const walk = (node) => {
    if (found) return;
    if (ts.isVariableDeclaration(node) && node.name.getText(sf) === name && node.initializer) {
      let init = node.initializer;
      if (ts.isAwaitExpression(init)) init = init.expression;
      if (ts.isAsExpression(init)) init = init.expression;
      if (ts.isObjectLiteralExpression(init)) {
        const entries = literalEntries(init, sf);
        let keys = entries.keys;
        const unresolved = [];
        for (const spread of entries.spreads) {
          const nested = resolveIdentifierKeys(init, spread.replace(/\s+/g, ""), sf);
          if (nested) keys = keys.concat(nested.keys);
          else unresolved.push(spread);
        }
        found = { keys, unresolved };
        return;
      }
      if (ts.isCallExpression(init)) {
        const arg = [...init.arguments].reverse().find((item) => isFunctionBoundary(item))
          ?? init.arguments[0];
        if (arg) {
          const page = evalKeys(arg, sf);
          found = page;
          return;
        }
      }
      found = null;
      return;
    }
    ts.forEachChild(node, walk);
  };
  walk(root);
  return found;
}

/** The keys a function publishes, with its spreads and bare-identifier returns resolved one hop. */
function resolveReturnKeys(fn, sf) {
  const own = returnedKeys(fn, sf);
  let keys = own.keys;
  const unresolved = [];
  for (const name of [...own.spreads, ...own.bare].map((item) => item.replace(/\s+/g, ""))) {
    const nested = resolveIdentifierKeys(fn, name, sf);
    if (nested) keys = keys.concat(nested.keys);
    else unresolved.push(name);
  }
  return { keys, unresolved };
}

/** Every `scenario(...)` registration, with the keys its body can publish into the ledger row. */
export function scanScenarioBodies(source, fields = HARNESS_RECORD_FIELDS, sf = null) {
  parser(); // an `sf` handed in by a caller that got one before the dependency went missing still cannot walk
  const file = sf ?? parseModule(source);
  const rows = [];
  const visit = (node) => {
    if (ts.isCallExpression(node) && node.expression.getText(file).endsWith("scenario")
      && node.arguments.length >= 4) {
      const idNode = node.arguments[1];
      const body = node.arguments[3];
      if (ts.isStringLiteral(idNode) && isFunctionBoundary(body)) {
        const own = returnedKeys(body, file);
        const shape = resolveReturnKeys(body, file);
        const resolvedKeys = shape.keys.filter((key) => !own.keys.includes(key));
        const published = [...own.keys, ...resolvedKeys];
        rows.push({
          id: idNode.text,
          own_keys: own.keys,
          spread_sources: own.spreads,
          resolved_keys: resolvedKeys,
          unresolved_spreads: shape.unresolved,
          offenders: published.filter((key) => fields.includes(key)).map((key) => `${idNode.text}:${key}`),
        });
      }
    }
    ts.forEachChild(node, visit);
  };
  visit(file);
  return rows;
}

export function registeredScenarioIds(source) {
  return scanScenarioBodies(source).map((row) => row.id);
}
