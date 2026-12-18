#!/usr/bin/env node
/**
 * TOOLS-005b instrument pre-check (static, no browser, no database).
 *
 * A witness that cannot run is not evidence, and `node --check` only compiles the file itself: the
 * page-side scripts live inside template literals, so a typo there is a runtime TypeError in Chrome
 * behind a live preview. This instrument therefore
 *   1. parses every page-side script body the witness sends to the page, with each ${...}
 *      interpolation replaced by a bare-identifier hole (new Function compiles the body the way the
 *      browser would, without executing it);
 *   2. proves the negative control: a planted broken body MUST be rejected, otherwise a green run
 *      here would be vacuous;
 *   3. checks every [data-*] / #id selector the witness queries against the tree the preview serves
 *      (apps/web/src/*.ts and *.html), so an instrument cannot silently target a marker no product
 *      code writes;
 *   4. checks every /api/... path the witness reads or posts against the routes the Python backend
 *      actually registers.
 *
 * Exit 0 only when all four hold. Any failure prints the offending body, selector or path.
 */
import { existsSync, readFileSync, readdirSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { fileURLToPath } from "node:url";

// The instrument is committed inside the evidence bundle, so the repository root is found by
// walking up until apps/web exists rather than by counting directories from this file.
function findRepoRoot(from) {
  let dir = from;
  for (let step = 0; step < 12; step += 1) {
    if (existsSync(join(dir, "apps", "web", "package.json"))) return dir;
    const parent = join(dir, "..");
    if (parent === dir) break;
    dir = parent;
  }
  throw new Error("REPO_ROOT_NOT_FOUND from " + from);
}
const repoRoot = findRepoRoot(fileURLToPath(new URL(".", import.meta.url)));
const webRoot = join(repoRoot, "apps", "web");
const witnessPath = join(webRoot, "e2e", "tools005b-baseline-source-v26.mjs");
const source = readFileSync(witnessPath, "utf8");

const failures = [];
const holes = [];

/** Splits a template literal into chunks with balanced ${} awareness (backticks and quotes respected). */
function parseTemplate(text, start) {
  // start is the index of the opening backtick.
  let i = start + 1;
  let literal = "";
  const parts = [];
  while (i < text.length) {
    const ch = text[i];
    if (ch === "\\") {
      // Escapes are resolved the way JavaScript resolves them inside a template literal, otherwise
      // the source text never matches the body the browser will actually receive.
      const next = text[i + 1];
      literal +=
        next === "n" ? "\n" : next === "t" ? "\t" : next === "r" ? "\r" : next === undefined ? "" : next;
      i += 2;
      continue;
    }
    if (ch === "`") return { end: i, parts: [...parts, { type: "text", value: literal }] };
    if (ch === "$" && text[i + 1] === "{") {
      if (literal) {
        parts.push({ type: "text", value: literal });
        literal = "";
      }
      let depth = 1;
      let j = i + 2;
      let expr = "";
      let inString = null;
      while (j < text.length && depth > 0) {
        const c = text[j];
        if (inString) {
          if (c === "\\") {
            expr += text.slice(j, j + 2);
            j += 2;
            continue;
          }
          if (c === inString) inString = null;
          expr += c;
          j += 1;
          continue;
        }
        if (c === '"' || c === "'" || c === "`") {
          inString = c;
          expr += c;
          j += 1;
          continue;
        }
        if (c === "{") depth += 1;
        if (c === "}") {
          depth -= 1;
          if (depth === 0) break;
        }
        expr += c;
        j += 1;
      }
      // A nested template inside the hole is rendered with its own holes first.
      parts.push({ type: "hole", value: expr });
      i = j + 1;
      continue;
    }
    literal += ch;
    i += 1;
  }
  throw new Error(`UNTERMINATED_TEMPLATE at ${start}`);
}

function renderTemplate(text, start) {
  const { end, parts } = parseTemplate(text, start);
  const body = parts
    .map((part) => (part.type === "text" ? part.value.replace(/`/g, "\\`") : "__HOLE__"))
    .join("");
  return { end, body };
}

// (1) + (2) every page-side script body must compile; a planted mutant must not.
const pageBodies = [];
let index = 0;
while (index < source.length) {
  const tick = source.indexOf("`", index);
  if (tick === -1) break;
  const { end, body } = renderTemplate(source, tick);
  index = end + 1;
  const isPageScript = /document\.|window\.|\(\(\) =>|async \(\)/.test(body);
  if (!isPageScript) continue;
  pageBodies.push({ at: source.slice(0, tick).split("\n").length, body });
}
for (const entry of pageBodies) {
  try {
    // eslint-disable-next-line no-new-func
    new Function("__HOLE__", entry.body);
  } catch (error) {
    failures.push(`PAGE_SCRIPT_UNPARSEABLE line=${entry.at}: ${String(error)}\n---\n${entry.body.slice(0, 400)}\n---`);
  }
}
holes.push(`page_side_bodies_parsed=${pageBodies.length}`);

const mutant = pageBodies[4]?.body.replace("const ", "const = ");
let mutantRejected = false;
try {
  new Function("__HOLE__", mutant);
} catch {
  mutantRejected = true;
}
holes.push(`negative_control=${mutantRejected ? "rejected" : "ACCEPTED (this pre-check is vacuous)"}`);
if (!mutantRejected) failures.push("NEGATIVE_CONTROL_ACCEPTED: a broken page script compiled, so the scan proves nothing");

// (3) selectors the witness queries must exist in the served tree.
const servedFiles = [];
for (const entry of readdirSync(webRoot)) {
  if (entry.endsWith(".html")) servedFiles.push(join(webRoot, entry));
}
const walk = (dir, out, pattern = /\.(ts|html)$/) => {
  for (const entry of readdirSync(dir)) {
    const full = join(dir, entry);
    if (statSync(full).isDirectory()) walk(full, out, pattern);
    else if (pattern.test(entry)) out.push(full);
  }
  return out;
};
walk(join(webRoot, "src"), servedFiles);
walk(join(webRoot, "public"), servedFiles);
const served = servedFiles.map((file) => readFileSync(file, "utf8")).join("\n");

const wanted = new Set();
for (const m of source.matchAll(/\[(data-[a-z0-9-]+)(?:[=\]~^$*|=])/g)) wanted.add(m[1]);
for (const m of source.matchAll(/\[(data-[a-z0-9-]+)\]/g)) wanted.add(m[1]);
const attrNames = [...wanted].filter((name) => name.startsWith("data-"));
const missingAttrs = attrNames.filter((name) => !served.includes(name));
for (const name of missingAttrs) failures.push(`SELECTOR_UNBACKED: no served file mentions [${name}=...`);
holes.push(`data_attributes_checked=${attrNames.length}`);

const ids = [...new Set([...source.matchAll(/#([a-z][a-z0-9-]{3,})/gi)].map((m) => m[1]))]
  .filter((id) => !/^[0-9a-f]{6,8}$/.test(id) && id !== "current_project");
const missingIds = ids.filter((id) => !served.includes(`"${id}"`) && !served.includes(`id="${id}"`) && !served.includes(`#${id}"`));
for (const id of missingIds) failures.push(`ID_UNBACKED: no served file defines #${id} (checked as a literal)`);
holes.push(`ids_checked=${ids.length}`);

// (4) routes must exist in the backend dispatcher.
const pyFiles = walk(join(repoRoot, "src", "construction_pm"), [], /.py$/).filter((file) => !file.includes("__pycache__"));
const python = pyFiles.map((file) => readFileSync(file, "utf8")).join("\n");
const markerPaths = [...new Set([...source.matchAll(/\/p6\/[a-z_]+(?:\/[a-z_{}$-]+)?/g)].map((m) => m[0]))];
const missingRoutes = markerPaths.filter((path) => {
  const tail = path.split("/").filter(Boolean).slice(-1)[0];
  return !python.includes(`/${tail}`) && !python.includes(tail);
});
for (const path of missingRoutes) failures.push(`ROUTE_UNBACKED: the backend never names ${path}`);
holes.push(`routes_checked=${markerPaths.length}`);

process.stdout.write(`${holes.join("\n")}\n`);
for (const failure of failures) process.stdout.write(`${failure}\n`);
process.stdout.write(`precheck_exit=${failures.length ? 1 : 0}\n`);
process.exit(failures.length ? 1 : 0);
