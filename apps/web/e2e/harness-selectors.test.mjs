#!/usr/bin/env node
/**
 * Static parity between the login harness's selectors and the ids the shipped pages define.
 *
 * `production-login-e2e.mjs` drove the sign-in field through `#cp-login-email` after
 * `d0c697c6f` (PR #2110, 2026-11-22) renamed that control to `#cp-login-username`, and the
 * harness stayed broken for weeks without a single red check, because nothing compiles or
 * runs the file: `web.yml` reaches `e2e/preview-e2e.mjs` and `e2e/form-builder-e2e.mjs`
 * through npm scripts, and this harness is named by no script at all. A `querySelector`
 * that matches nothing only shows up as a `TypeError: Cannot set properties of null` at
 * runtime, behind a live PostgreSQL plus headless Chrome, which is exactly why it went
 * unnoticed.
 *
 * This test closes the gap in the cheapest place that already runs in CI: `npm test` is the
 * `Test` step of `web.yml`, so a selector that no shipped page defines now fails the job in
 * seconds without a browser or a database. It compares against the tree the harness is
 * served from - `apps/web/*.html`, `apps/web/public/**`, and ids the TypeScript views write
 * into the DOM - so it also catches the opposite failure, a page that renames an id and
 * leaves the harness behind.
 *
 * The second test is the instrument's own negative control: the id the bug actually used
 * must still be absent from the live set, otherwise a scan that finds nothing would make
 * the first test pass vacuously.
 */
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { fileURLToPath } from "node:url";
import { test } from "node:test";

const webRoot = fileURLToPath(new URL("..", import.meta.url));
const harnessPath = join(webRoot, "e2e", "production-login-e2e.mjs");

function walk(dir, out = []) {
  for (const entry of readdirSync(dir)) {
    const full = join(dir, entry);
    if (statSync(full).isDirectory()) walk(full, out);
    else out.push(full);
  }
  return out;
}

const files = [];
for (const entry of readdirSync(webRoot)) {
  const full = join(webRoot, entry);
  if (entry.endsWith(".html")) files.push(full);
}
files.push(...walk(join(webRoot, "public")).filter((f) => f.endsWith(".html")));
files.push(...walk(join(webRoot, "src")).filter((f) => f.endsWith(".ts")));

/** Every id the served tree can produce: markup attributes and ids a view assigns itself. */
const liveIds = new Map();
for (const file of files) {
  const text = readFileSync(file, "utf8");
  const rel = relative(webRoot, file).replace(/\\/g, "/");
  for (const m of text.matchAll(/\bid="([^"$]{2,60})"/g)) {
    if (!liveIds.has(m[1])) liveIds.set(m[1], rel);
  }
  for (const m of text.matchAll(/setAttribute\(\s*"id"\s*,\s*"([^"]+)"/g)) {
    if (!liveIds.has(m[1])) liveIds.set(m[1], rel);
  }
}

/** Every `#id` the harness asks the document for, with the line it appears on. */
function selectors(source) {
  const found = [];
  source.split("\n").forEach((line, index) => {
    for (const m of line.matchAll(/querySelector(?:All)?\(\s*["'`]#([A-Za-z0-9_-]+)/g)) {
      found.push({ id: m[1], line: index + 1, text: line.trim().slice(0, 120) });
    }
  });
  return found;
}

const harness = readFileSync(harnessPath, "utf8");
const used = selectors(harness);

test("the login harness only selects ids the served tree defines", () => {
  // A scan that found no selector at all, or a tree that produced no ids, would make the loop below
  // pass without proving anything, so both sizes are asserted first.
  if (used.length < 10) throw new Error(`selector scan looks broken: ${used.length} ids extracted`);
  if (liveIds.size < 100) throw new Error(`id scan looks broken: ${liveIds.size} ids collected`);
  const dead = used.filter((sel) => !liveIds.has(sel.id));
  if (dead.length) {
    const detail = dead.map((d) => `  ${relative(webRoot, harnessPath)}:${d.line}  #${d.id}  ${d.text}`).join("\n");
    throw new Error(
      `${dead.length} selector(s) in the login harness match no id in the served tree:\n${detail}\n` +
        `The harness would crash with "Cannot set properties of null" or time out on a wait. ` +
        `Either fix the selector or ship the id; #${dead[0].id} is defined nowhere in apps/web.`,
    );
  }
});

test("the renamed sign-in control is really gone from the tree", () => {
  // d0c697c6f removed `cp-login-email` from login.html. If the id ever came back into the scan, or if
  // the scan silently collected nothing, the test above would be vacuous. Both are caught here.
  if (liveIds.has("cp-login-email")) {
    throw new Error(`cp-login-email is defined again in ${liveIds.get("cp-login-email")}; ` +
      `re-read the harness before trusting the parity test`);
  }
  if (!liveIds.has("cp-login-username")) {
    throw new Error("login.html no longer ships cp-login-username; the harness target moved");
  }
  if (selectors(harness).some((s) => s.id === "cp-login-email")) {
    throw new Error("the login harness still selects the dead #cp-login-email");
  }
});
