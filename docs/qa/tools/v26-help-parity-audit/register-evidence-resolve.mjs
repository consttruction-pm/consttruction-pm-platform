#!/usr/bin/env node
/**
 * HS-018 - resolve the register's non-CI evidence citations against the tracked tree.
 *
 * `register-run-claims.mjs` judges the rows that cite an Actions run: 86 of 136. The other 50 rest on prose -
 * `isolated-log`, `artifact-json`, `batch-log`, `spec re-run (isolated runtime)` - and until now nothing asked whether
 * the artifact such a row names is anywhere the reader can go and look. Measured on the landed register (2026-12-24):
 * 25 rows name a file, and 0 of the 25 write a path that resolves from the repository root. `activities-v26-scenarios`
 * says `logs/localewave13-activities-v26-scenarios.log`; the tracked file is
 * `docs/qa/tools/v26-help-parity-audit/logs/localewave13-activities-v26-scenarios.log`. The evidence exists; the
 * citation does not point at it.
 *
 * So this tool rewrites the citation, not the verdict. It only ever touches the columns that hold prose
 * (`evidence_source`, `note`, `first_failure`), never `status`, `passed`, `failed`, `scenarios` or `root_cause`, and it
 * refuses to write a path it cannot see in `git ls-files`. 24 rows name nothing at all; those are the honest baseline
 * of the F-CITATION-COVERAGE finding, reported and left alone rather than back-filled with an invented target.
 *
 * Like `register-run-claims.mjs`, the paths resolve from where this file sits, so the tool runs on any host
 * (`tests/test_qa_tools_host_paths.py`); `--register` defaults to the landed register.
 *
 * Modes:
 *   --register=<tsv> [--root=<repo>]                 propose (default; prints the per-row plan)
 *   --register=<tsv> --apply                         write the proposals
 *   --json=<out>                                     also dump the classification the gate will consume
 *
 * Exit: 0 = consistent (nothing to do, or proposals applied); 1 = a citation is unresolvable or ambiguous; 2 = bad input.
 */

import { execFileSync } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const REPO = resolve(HERE, "..", "..", "..", "..");
const REGISTER = join(REPO, "docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv");

const COLUMNS = ["evidence_source", "note", "first_failure"];
const FORBIDDEN = ["status", "passed", "failed", "scenarios", "isolated", "root_cause"];
// A tracked-file-shaped mention: something ending in a report extension. `.mjs` is deliberately excluded - harness
// names are not evidence, and a row that cited its own harness would otherwise be "resolved" to itself.
const MENTION = /(?<path>(?:[\w.@-]+\/)*[\w.@-]+\.(?:log|json|txt|md))\b/g;
const DIR_CITE = /\b(?:docs|apps|tests|artifacts)\/[\w.@/-]+/g;
const PHRASE = /\b(isolated-log|artifact-json|batch-log|spec re-run \(isolated runtime\)|evidence dir)\b/;

function arg(name, fallback = null) {
  const eq = process.argv.find((a) => a.startsWith("--" + name + "="));
  if (eq !== undefined) return eq.slice(name.length + 3);
  const i = process.argv.indexOf("--" + name);
  if (i === -1) return fallback;
  const next = process.argv[i + 1];
  return next && !next.startsWith("--") ? next : true;
}

function die(code, message) {
  process.stderr.write(message + "\n");
  process.exit(code);
}

export function readTsv(path) {
  const text = readFileSync(path, "utf8").replace(/^\uFEFF/, "");
  const lines = text.replace(/\r\n/g, "\n").split("\n").filter((line) => line.trim() !== "");
  const header = lines[0].split("\t");
  const rows = lines.slice(1).map((line) => {
    const cells = line.split("\t");
    const row = {};
    header.forEach((key, i) => { row[key] = (cells[i] ?? "").trim(); });
    return row;
  });
  return { header, rows, terminator: text.endsWith("\n") ? "\n" : "" };
}

/** Basename -> tracked paths, from the index rather than the filesystem: an untracked log is not citable evidence. */
export function trackedByName(root) {
  const files = execFileSync("git", ["-C", root, "ls-files", "-z"], { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 })
    .split("\0").filter(Boolean);
  const index = new Map();
  for (const f of files) {
    const base = f.split("/").pop();
    if (!index.has(base)) index.set(base, []);
    index.get(base).push(f);
  }
  return index;
}

/**
 * One row's mentions, judged. `kind` is what the gate ratchets on:
 *   ci           - an Actions run is cited (register-run-claims.mjs owns that row entirely)
 *   resolvable   - a named file resolves exactly as written
 *   relocatable  - a named file is tracked, but under a different directory than the row wrote
 *   unresolvable - a named file no longer exists in the index
 *   ambiguous    - the basename matches more than one tracked file, and nothing in the row says which one
 *   dir-only     - a tracked directory is cited and no file is
 *   phrase-only  - nothing is named at all: the F-CITATION-COVERAGE baseline class
 *
 * Generic basenames are scoped before they are called ambiguous: `activity-shortcuts-v26` cites
 * `docs/workspace/evidence/activity-shortcuts-v26-2026-12-15` in one column and `summary.md` in another, and 53 tracked
 * files are named `summary.md`. The row's own cited directory is the only sensible reading, so one candidate inside it
 * resolves; two, or none, is a genuine ambiguity and the tool says so rather than guessing.
 */
export function judge(row, index, root) {
  const source = row.evidence_source || "";
  if (/\bgithub-actions|\bgithub-actions\s+run\s+\d{6,}|\bruns?\s+\d{6,}/i.test(source)) return { kind: "ci", mentions: [] };
  const blob = COLUMNS.map((c) => row[c] || "").join(" ");
  const dirs = [...new Set((blob.match(DIR_CITE) || []).map((d) => d.replace(/[.,;:]+$/, "")))];
  const found = [];
  for (const m of blob.matchAll(MENTION)) {
    const written = m.groups.path;
    if (/\/[\w.@-]+\.mjs$/.test(written)) continue;
    const base = written.split("/").pop();
    let hits = index.get(base) || [];
    let scoped = null;
    if (hits.length !== 1) {
      const inside = hits.filter((h) => dirs.some((d) => h.startsWith(d + "/")));
      if (inside.length === 1) { hits = inside; scoped = "cited directory"; }
      else {
        // A second scoping rule, for the Help anchors: `monitor-thresholds-v26` cites `pages.txt:33364-33375` and six
        // tracked files are named `pages.txt`, one per help book. The row already names its authority
        // ("Help authority engineering-v26 printed p.103 of 187"), so a candidate whose own parent directory is named
        // in the row is the row's meaning. One match, and only one, is required - otherwise the mention stays ambiguous.
        const books = hits.filter((h) => {
          const parent = h.split("/").slice(-2, -1)[0];
          return parent && new RegExp(`(^|[\\s/])${escapeRe(parent)}($|[\\s/.,;)])`).test(blob);
        });
        if (books.length === 1) { hits = books; scoped = "named help book"; }
      }
    }
    let state = "unresolvable";
    if (hits.length === 0) state = "unresolvable";
    else if (hits.length > 1) state = "ambiguous";
    else if (hits[0] === written.replace(/^\.\//, "")) state = "resolvable";
    else state = "relocatable";
    found.push({ written, base, tracked: hits[0] || null, state, scoped });
  }
  const dirOk = dirs.filter((d) => existsDir(root, d));
  if (!found.length) {
    if (dirOk.length) return { kind: "dir-only", mentions: [], dirs: dirOk };
    if (dirs.length) return { kind: "unresolvable-dir", mentions: [], dirs };
    return { kind: PHRASE.test(blob) ? "phrase-only" : "no-citation", mentions: [] };
  }
  const worst = found.some((f) => f.state === "ambiguous") ? "ambiguous"
    : found.some((f) => f.state === "unresolvable") ? "unresolvable"
      : found.every((f) => f.state === "relocatable") ? "relocatable"
        : found.some((f) => f.state === "relocatable") ? "partly-relocatable" : "resolvable";
  return { kind: worst, mentions: found, dirs: dirOk };
}

function existsDir(root, rel) {
  try {
    return execFileSync("git", ["-C", root, "ls-files", "--", rel], { encoding: "utf8" }).trim().length > 0;
  } catch {
    return false;
  }
}

const escapeRe = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

/**
 * Replace a mention with its tracked path, but only where the mention stands alone.
 *
 * `logs/headcheck-exchange-v26.log` also occurs inside the rewritten `docs/qa/tools/.../logs/headcheck-exchange-v26.log`,
 * and bare `summary.md` occurs inside every evidence path, so a blind `split/join` would happily double a prefix that
 * is already correct. The lookbehind is what makes the rewrite idempotent, which matters because the tool is meant to
 * be re-run: a second pass over resolved prose must propose nothing.
 */
function replaceMention(text, written, tracked) {
  const re = new RegExp("(?<![\\w./@-])" + escapeRe(written) + "(?![\\w./-]*[\\w])", "g");
  return text.replace(re, tracked);
}

/** Apply one rewrite: the bare mention becomes its tracked path, everywhere it appears in the citation columns. */
function relocate(row, mentions) {
  const changed = { ...row };
  const edits = [];
  for (const column of COLUMNS) {
    let text = row[column] || "";
    for (const m of mentions) {
      if (m.state !== "relocatable" || !m.tracked) continue;
      const before = text;
      text = replaceMention(text, m.written, m.tracked);
      if (text !== before) edits.push({ column, from: m.written, to: m.tracked, scoped: !!m.scoped });
    }
    changed[column] = text;
  }
  return { row: changed, edits };
}

function main() {
  const register = String(arg("register", REGISTER));
  const root = resolve(String(arg("root", REPO)));
  const apply = arg("apply") === true;
  const jsonOut = arg("json");

  const { header, rows, terminator } = readTsv(register);
  for (const column of FORBIDDEN) {
    if (!header.includes(column)) die(2, `register header is missing ${column}; this tool assumes the landed column set`);
  }
  const index = trackedByName(root);

  const census = {
    captured_at: new Date().toISOString(), register: String(register), rows: rows.length, kinds: {},
    phrase_only_specs: [], relocatable_rows: [], unresolvable: [], ambiguous: [], edits: [], scoped: [],
  };
  const next = rows.map((row) => {
    const verdict = judge(row, index, root);
    census.kinds[verdict.kind] = (census.kinds[verdict.kind] ?? 0) + 1;
    if (verdict.kind === "phrase-only") census.phrase_only_specs.push(row.spec);
    for (const m of verdict.mentions) if (m.scoped) census.scoped.push({ spec: row.spec, written: m.written, tracked: m.tracked, rule: m.scoped });
    if (verdict.kind === "unresolvable" || verdict.kind === "unresolvable-dir") census.unresolvable.push({ spec: row.spec, mentions: verdict.mentions.map((m) => m.written), dirs: verdict.dirs || [] });
    if (verdict.kind === "ambiguous") census.ambiguous.push({ spec: row.spec, mentions: verdict.mentions.map((m) => m.written) });
    const movable = verdict.mentions.filter((m) => m.state === "relocatable");
    if (!movable.length) return row;
    const { row: rewritten, edits } = relocate(row, movable);
    census.relocatable_rows.push(row.spec);
    census.edits.push({ spec: row.spec, edits });
    for (const column of FORBIDDEN) if (rewritten[column] !== row[column]) die(1, `refusing: this tool would change ${column} for ${row.spec}`);
    return rewritten;
  });

  const lines = [header.join("\t"), ...next.map((row) => header.map((h) => row[h] ?? "").join("\t"))];
  const text = lines.join("\n") + terminator;
  if (apply) writeFileSync(register, text, "utf8");

  process.stdout.write(
    `rows ${census.rows} kinds ${JSON.stringify(census.kinds)} relocatable_rows ${census.relocatable_rows.length} ` +
    `unresolvable ${census.unresolvable.length} ambiguous ${census.ambiguous.length} ` +
    `phrase_only ${census.phrase_only_specs.length}\n`
  );
  for (const e of census.edits.slice(0, 40)) {
    process.stdout.write(`  ${e.spec}: ${e.edits.map((x) => x.from + " -> " + x.to).join(", ")}\n`);
  }
  for (const u of census.unresolvable.slice(0, 20)) {
    process.stdout.write(`  UNRESOLVED ${u.spec}: ${(u.mentions || []).join(", ") || (u.dirs || []).join(", ")}\n`);
  }
  for (const a of census.ambiguous.slice(0, 20)) {
    process.stdout.write(`  AMBIGUOUS ${a.spec}: ${a.mentions.join(", ")}\n`);
  }
  for (const s of census.scoped.slice(0, 20)) {
    process.stdout.write(`  SCOPED ${s.spec}: ${s.written} -> ${s.tracked} (resolved by its ${s.rule})\n`);
  }
  // The baseline the gate ratchets on: what the register said, when, and which rows named nothing. `edits` stays out -
  // the rewrites are witnessed by the register diff itself, not by a copy of them in a second file.
  if (jsonOut) {
    const { edits, ...baseline } = census;
    writeFileSync(String(jsonOut), JSON.stringify(baseline, null, 2), "utf8");
  }
  process.stdout.write(`${apply ? "APPLIED" : "PROPOSED only"} - ${census.edits.length} rows would change citation columns\n`);
  if (census.unresolvable.length || census.ambiguous.length) {
    process.stdout.write("RED: citations above do not resolve to one tracked file\n");
    process.exit(1);
  }
  process.stdout.write("GREEN: every named citation resolves to exactly one tracked file\n");
}

// Importable as well as runnable: `register-run-claims.mjs` calls `judge` directly so the census and the gate cannot
// grow two different readings of what a citation means.
const invokedDirectly = process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url);
if (invokedDirectly) main();
