#!/usr/bin/env node
/**
 * COV-04: every file a ledger names has to be a file a reader can open.
 *
 * Why this exists. KB-07 settled the rule for commit cites - a head a cell names is openable when main carries it,
 * or the cell states the lifeline that does. The same registers also name files, and nobody ever wrote the file half
 * down: build-key-matrix.mjs checks quoted heads, key-matrix-drift-provenance.mjs checks the carry's named commits,
 * and no tool asked whether `pages.txt:2043` points at something a reviewer can find. It does not have to be hard to
 * be wrong, which is why it went unnoticed: measured on main 0f35b08af the five source ledgers name 396 cites, and 22
 * of them were dead weight. 18 abbreviate `pages.txt`, a basename six Help corpora share, in a cell that never says
 * which one - 10 of those are inferable from file length alone, 8 are not, and neither number is something a reader
 * should have to compute. 3 name `shell.ts`, a file the repository has never carried, and those had drifted too: the
 * row cited 2004/2366/2066 where the schedule-options menu row, its toolbar button, and the leveling gate sit at
 * 2007/2369/2069. 1 landed on a blank line. Repaired, the derived table reads 305 full-path, 48 basename-unique,
 * 43 cell-qualified. So the register's own practice (name the corpus, then abbreviate) becomes the rule below instead
 * of remaining a habit a reader has to guess.
 *
 * What counts as openable, in the order the tool decides:
 *   full-path      the cite is a tracked path (`docs/reference/help/engineering-v26/pages.txt:2043`).
 *   suffix-unique  the cite is a trailing sequence of exactly one tracked path (`deployment/migrations.py:12`).
 *   basename-unique exactly one tracked file carries the basename (`workspace-view.ts:539`).
 *   cell-qualified several tracked files carry the name, but the cite's own cell prints one candidate in full or as
 *                  "<dir>/<file>", or names exactly one of their parent directories as its own word - the register's
 *                  shorthand ("engineering-v26 pages.txt:5885"), honoured where it is actually written and refused
 *                  where it is only assumed. Qualification is per cell, not per row: a corpus named in the evidence
 *                  column cannot vouch for a cite written in the note. Being uniquely long enough to hold the line is
 *                  NOT a qualification either - an unresolvable cite is a reader's defect, not a tool's guess.
 *
 * Refusals:
 *   PATH_NOT_TRACKED  no tracked path ends with the name. ENG-KEY-K133 is this: its own cell cites `shell.ts:2004`,
 *                     a file the repository has never had, three lines away from the menu row it means, while another
 *                     column of the same row prints apps/web/src/workspace-desktop-shell.ts in full.
 *   PATH_AMBIGUOUS    several tracked paths carry the name and no cell in the ledger settles which one. A reader
 *                     holding that cell has six `pages.txt` to guess between.
 *   LINE_OUT_OF_RANGE the file is known, the line is not. Measured today: zero - which is the proof this code is
 *                     cheap to keep: #2903's PWRC-22 moved code without moving a cite, and a guard is the only thing
 *                     that notices the day it does not.
 *   LINE_BLANK        a cite landing on a whitespace-only line, so the line proves nothing of the claim it annotates.
 *                     The Tools rail's Job Services row cited `job_services_routes.py:175` for its route while that
 *                     line sits blank between `owns()` and `handle()`; the path is decided in `_parse_scope`, whose
 *                     docstring prints `/api/projects/<id>/p6/job-services[…]` at :554, so the cite now reads :553.
 *                     A range is exempt when it contains text: `global-change-contract.ts:307-318` starts on a blank
 *                     and ends on the field.
 *
 * Limits, stated rather than hidden. The tool reads the working tree, so it needs the ledgers and the cited files
 * only - no history, no refs, no API. That makes it the first citation guard on this line that scores identically on
 * a fetch-depth 1 checkout and on a full clone, so its legs do not need the skip-by-name provision KB-07's head
 * guard carries. It cannot judge whether a cite supports the sentence next to it; it judges only whether a reader
 * can get to it, and the repairs this unit lands were each confirmed by reading the cited line.
 *
 *   node register-path-claims.mjs --emit    write the derived table
 *   node register-path-claims.mjs --check   refuse unless the committed table is byte-identical to the derivation
 *   KEY_PATH_CONTROL=1 node register-path-claims.mjs --check
 *                                         plant every refusal outside the checkout and prove each one bites
 */
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { dirname, join, resolve } from "node:path";
import os from "node:os";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const REPO = process.env.KEY_PATH_REPO ? resolve(process.env.KEY_PATH_REPO) : resolve(HERE, "..", "..", "..", "..");
const TOOL = "docs/qa/tools/v26-help-parity-audit/register-path-claims.mjs";
const TABLE = "docs/qa/tools/v26-help-parity-audit/register-path-claims.tsv";
const OUT = process.env.KEY_PATH_OUT ? resolve(process.env.KEY_PATH_OUT) : join(REPO, TABLE);
const ROOT = process.env.KEY_PATH_LEDGERS ? resolve(process.env.KEY_PATH_LEDGERS) : REPO;
const ARGS = process.argv.slice(2);
const CHECK = ARGS.includes("--check");
const EMIT = ARGS.includes("--emit");
const NL = "\n";
const TAB = "\t";

// The same five source ledgers line5-closure-census.mjs counts, so the two instruments cannot disagree about
// what line 5 publishes. Derived tables are excluded on purpose: their cites arrive from these sources.
const LEDGERS = [
  "docs/qa/CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.tsv",
  "docs/qa/CUBI_V26_CONTEXT_MENU_MATRIX_2026-12-01.tsv",
  "docs/qa/CUBI_V26_SHORTCUT_SEARCH_MATRIX_2026-12-01.tsv",
  "docs/qa/tools/v26-help-parity-audit/toolbar-verdicts.tsv",
  "docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv",
];
const LEDGER_TAG = {
  [LEDGERS[0]]: "keyboard",
  [LEDGERS[1]]: "context",
  [LEDGERS[2]]: "search",
  [LEDGERS[3]]: "toolbar",
  [LEDGERS[4]]: "register",
};

const CITE = /(^|[^A-Za-z0-9_./-])([A-Za-z0-9_.-]*(?:\/[A-Za-z0-9_.-]+)*\.(?:ts|tsx|js|mjs|cjs|py|md|txt|json|sql|yml)):(\d+)(?:-(\d+))?/g;
const BAD_CODES = ["PATH_NOT_TRACKED", "PATH_AMBIGUOUS", "LINE_OUT_OF_RANGE", "LINE_BLANK"];

const plain = (s) => String(s).replace(/\r\n/g, NL);
const say = (m) => process.stdout.write(m + NL);
const list = (a, n = 3) => (a.length <= n ? a.join(",") : a.slice(0, n).join(",") + "+" + (a.length - n));

const git = (args) => {
  const r = spawnSync("git", ["-C", REPO, ...args], { encoding: "utf8", maxBuffer: 1 << 28 });
  if (r.status !== 0) throw new Error("git " + args.join(" ") + " -> " + (r.stderr || r.status));
  return r.stdout.trim();
};

const lineCache = new Map();
function linesOf(tracked) {
  if (!lineCache.has(tracked)) {
    const p = join(REPO, tracked);
    lineCache.set(tracked, existsSync(p) ? plain(readFileSync(p, "utf8")).split(NL) : null);
  }
  return lineCache.get(tracked);
}

function trackedPaths() {
  const filter = process.env.KEY_PATH_TRACKED ? readFileSync(resolve(process.env.KEY_PATH_TRACKED), "utf8") : git(["ls-files"]);
  return plain(filter).split(NL).filter(Boolean);
}

/** Resolve one cite against the tracked tree and the row that printed it. */
function classify(cite, start, end, rowText, tracked) {
  const base = cite.split("/").pop();
  const exact = tracked.filter((p) => p === cite || p.endsWith("/" + cite));
  const candidates = cite.includes("/") ? exact : tracked.filter((p) => p.split("/").pop() === base);
  if (candidates.length === 0) return { state: "PATH_NOT_TRACKED", path: "", candidates };
  let path = "";
  let state = "";
  if (candidates.length === 1) {
    path = candidates[0];
    state = cite.includes("/") ? (tracked.includes(cite) ? "full-path" : "suffix-unique") : "basename-unique";
  } else {
    const qualified = candidates.filter((p) => rowMentions(rowText, p));
    if (qualified.length !== 1) return { state: "PATH_AMBIGUOUS", path: "", candidates };
    path = qualified[0];
    state = "cell-qualified";
  }
  const lines = linesOf(path);
  if (lines === null) return { state: "LINE_OUT_OF_RANGE", path, candidates, note: "file absent from the working tree" };
  if (start < 1 || start > lines.length || (end && end > lines.length)) {
    return { state: "LINE_OUT_OF_RANGE", path, candidates, note: `${start}${end ? "-" + end : ""} of ${lines.length}` };
  }
  const from = Math.max(1, start);
  const to = end ? Math.min(end, lines.length) : start;
  const hasText = lines.slice(from - 1, to).some((l) => l.trim() !== "");
  if (!hasText) return { state: "LINE_BLANK", path, candidates, note: `:${start} is blank` };
  return { state, path, candidates, line: lines[start - 1].trim().slice(0, 80) };
}

const esc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

/** Does the row that printed an ambiguous basename actually say which candidate it means?
 *  The corpus may be named three ways the registers already use: the tracked path in full, the "<dir>/<file>" pair,
 *  or the directory as its own word ("engineering-v26 pages.txt:5885"). The word has to be bounded by non-path
 *  characters, so "docs/reference/help/engineering-v26/pages.txt" is the path rule's business, not this one's. */
function rowMentions(rowText, p) {
  if (rowText.includes(p)) return true;
  const parts = p.split("/");
  if (parts.length < 2) return false;
  const dir = parts[parts.length - 2];
  const base = parts[parts.length - 1];
  if (rowText.includes(dir + "/" + base)) return true;
  return new RegExp(`(^|[^A-Za-z0-9_./-])${esc(dir)}([^A-Za-z0-9_./-]|$)`).test(rowText);
}

const kindOf = (p) =>
  !p ? "none"
    : p.startsWith("docs/reference/help/") ? "help"
      : p.startsWith("docs/workspace/evidence/") ? "evidence"
        : p.startsWith("docs/") ? "doc"
          : p.startsWith("apps/") ? "web"
            : p.startsWith("src/") ? "server"
              : p.startsWith("tests/") ? "test"
                : "other";

function derive() {
  const tracked = trackedPaths();
  const rows = [];
  const findings = new Map();
  for (const ledger of LEDGERS) {
    const p = join(ROOT, ledger);
    if (!existsSync(p)) throw new Error("ledger " + ledger + " is not in " + ROOT);
    const text = plain(readFileSync(p, "utf8"));
    text.split(NL).forEach((line, i) => {
      if (i === 0) return; // every source ledger has a header row
      if (!line.trim()) return;
      const rowId = line.split(TAB)[0] || "line-" + (i + 1);
      const seen = new Set();
      // Cell-level, not row-level: a corpus named in one column may not vouch for a cite written in another.
      line.split(TAB).forEach((cellText, ci) => {
        for (const m of cellText.matchAll(CITE)) {
          const cite = m[2];
          const start = +m[3];
          const end = m[4] ? +m[4] : 0;
          const key = ledger + "|" + rowId + "|" + ci + "|" + cite + "|" + start + "|" + end;
          if (seen.has(key)) continue;
          seen.add(key);
          const r = classify(cite, start, end, cellText, tracked);
          const printed = end ? `${cite}:${start}-${end}` : `${cite}:${start}`;
          rows.push([LEDGER_TAG[ledger] || ledger, rowId, i + 1, ci + 1, printed, r.state, r.path, kindOf(r.path), String(r.candidates.length), r.note || r.line || ""]);
          if (BAD_CODES.includes(r.state)) {
            const f = `${r.state} ${LEDGER_TAG[ledger] || ledger} row ${rowId} (${i + 1}) col ${ci + 1} ${printed} candidates=${r.candidates.length} ${list(r.candidates.slice(0, 3))}`;
            findings.set(f, (findings.get(f) || 0) + 1);
          }
        }
      });
    });
  }
  rows.sort((a, b) => (a[0] + a[1] + a[4]).localeCompare(b[0] + b[1] + b[4]));
  const header = ["ledger", "row_id", "row_line", "col", "cite", "state", "resolved_path", "kind", "candidates", "detail"];
  const body = [header.join(TAB), ...rows.map((r) => r.join(TAB))].join(NL) + NL;
  return { body, rows, findings, states: count(rows, 5), kinds: count(rows, 7) };
}

const count = (rows, col) => {
  const m = {};
  for (const r of rows) m[r[col]] = (m[r[col]] || 0) + 1;
  return m;
};

function main() {
  if (!CHECK && !EMIT) {
    say("usage: node register-path-claims.mjs --check | --emit");
    return 2;
  }
  const d = derive();
  if (EMIT) {
    writeFileSync(OUT, d.body, "utf8");
    say(`EMITTED ${TABLE} -> ${d.rows.length} cites ${JSON.stringify(d.states)}`);
    return 0;
  }
  let problems = 0;
  for (const [f, n] of d.findings) {
    problems++;
    say(`PATHCLAIM ${f}${n > 1 ? " (x" + n + " in this row)" : ""}`);
  }
  if (problems) {
    say(`PATHCHECK REFUSED ${problems} cites a reader cannot open, of ${d.rows.length} named in the five ledgers`);
    return 1;
  }
  const committed = existsSync(OUT) ? plain(readFileSync(OUT, "utf8")) : null;
  if (committed !== null && committed !== d.body) {
    const a = committed.split(NL);
    const b = d.body.split(NL);
    let firstDiff = -1;
    for (let i = 0; i < Math.max(a.length, b.length); i++) if (a[i] !== b[i]) { firstDiff = i; break; }
    // A row here is wider than any useful one-line quote, so the message names the FIELD that moved and quotes each
    // side of it. Capping the whole row hid the first real hit: a cite whose file shifted under a merge differs only
    // in the published line text, the tenth column, and both 80-character prefixes printed identical.
    const head = (a[0] || b[0] || "").split("\t");
    const fa = (a[firstDiff] || "").split("\t");
    const fb = (b[firstDiff] || "").split("\t");
    let field = -1;
    for (let i = 0; i < Math.max(fa.length, fb.length); i++) if (fa[i] !== fb[i]) { field = i; break; }
    const name = head[field] || `column ${field + 1}`;
    say(`PATHCHECK STALE ${TABLE}: line ${firstDiff + 1} differs in "${name}" (fields ${fa.length} vs ${fb.length}, table ${a.length} lines vs ${b.length}) - committed "${(fa[field] || "").slice(0, 140)}" derived "${(fb[field] || "").slice(0, 140)}"`);
    say("PATHCHECK STALE: re-run with --emit and commit the table");
    return 1;
  }
  say(`PATHCHECK GREEN ${committed === null ? "(no committed table to compare)" : "table matches the derivation"} -> ${d.rows.length} cites ${JSON.stringify(d.states)} kinds ${JSON.stringify(d.kinds)}`);
  return 0;
}

/* ---- the control pass ---------------------------------------------------------------------
   Plants ride in ONE planted ledger set, written to a temporary directory outside the checkout. Each plant is judged
   by the findings attributed to its own row id, so the real ledgers can neither mask a plant nor condemn one, and
   the negative plants state what must NOT be accused.                                                       */
function control() {
  // Measured red on run 52609500484: a Windows-shaped default (`TEMP || TMP || "D:/Temp"`) is empty on a Linux
  // runner, so mkdtemp asked for a D: that does not exist and the whole control leg died on ENOENT. Node's own
  // tmpdir() is the portable floor, TMPDIR is what a POSIX runner actually sets, and the parent is created so a
  // RAM-disk TMPDIR that has not been mounted yet fails with a message rather than as a mystery.
  const TMP = process.env.KEY_PATH_TMP || process.env.TMPDIR || process.env.TEMP || process.env.TMP || os.tmpdir();
  mkdirSync(TMP, { recursive: true });
  const tmp = mkdtempSync(join(TMP, "cov04ctl-"));
  const ledgers = LEDGERS.map((l) => plain(readFileSync(join(REPO, l), "utf8")));
  const cols = ledgers[0].split(NL)[0].split(TAB).length;
  const plants = [
    { tag: "no-such-file", want: "PATH_NOT_TRACKED", body: "the rail reads shell.ts:2004 and nothing else" },
    { tag: "bare-corpus", want: "PATH_AMBIGUOUS", body: "Help lists the chord at pages.txt:12" },
    { tag: "line-past-end", want: "LINE_OUT_OF_RANGE", body: "the guard sits at apps/web/src/workspace-view.ts:9999999" },
    { tag: "blank-line", want: "LINE_BLANK", body: "routing is decided at src/construction_pm/http/job_services_routes.py:175" },
    { tag: "full-path", want: "", body: "see docs/reference/help/engineering-v26/pages.txt:2043 for the chord table" },
    { tag: "cell-qualified", want: "", body: "abbreviated as pages.txt:2043 while the same row prints docs/reference/help/engineering-v26/pages.txt:2043" },
    { tag: "corpus-token", want: "", body: "engineering-v26 pages.txt:2043 is the row Help points at" },
    { tag: "range-over-blank", want: "", body: "the field block spans apps/web/src/global-change-contract.ts:307-318" },
  ];
  // A negative plant may only claim cites the instrument accepts on the real tree, so the refusal it does NOT get
  // means the rule works rather than that the target line happens to be blank.
  for (const p of plants) {
    if (p.want) continue;
    for (const m of p.body.matchAll(CITE)) {
      const r = classify(m[2], +m[3], m[4] ? +m[4] : 0, p.body, trackedPaths());
      if (BAD_CODES.includes(r.state)) throw new Error("plant " + p.tag + " claims an unacceptable cite: " + r.state + " " + m[2] + " (" + (r.note || "") + ")");
    }
  }
  const rowOf = (p) => Array.from({ length: cols }, (_, i) => (i === 0 ? "PLANT-" + p.tag : i === 2 ? p.body : "")).join(TAB);
  ledgers[0] = ledgers[0].replace(/\s*$/, NL) + plants.map(rowOf).join(NL) + NL;
  LEDGERS.forEach((l, i) => {
    const p = join(tmp, l);
    mkdirSync(dirname(p), { recursive: true });
    writeFileSync(p, ledgers[i], "utf8");
  });
  const env = { ...process.env, KEY_PATH_LEDGERS: tmp, KEY_PATH_OUT: join(tmp, "out.tsv") };
  delete env.KEY_PATH_CONTROL;
  const res = spawnSync(process.execPath, [join(REPO, TOOL), "--check"], { cwd: REPO, encoding: "utf8", env, maxBuffer: 64 << 20 });
  const out = (res.stdout || "") + (res.stderr || "");
  const lines = out.split(NL).filter(Boolean);
  let caught = 0;
  for (const p of plants) {
    const mine = lines.filter((l) => l.includes("PLANT-" + p.tag));
    const hit = p.want ? mine.some((l) => l.startsWith("PATHCLAIM " + p.want)) : !mine.some((l) => /^PATHCLAIM /.test(l));
    if (hit) caught += 1;
    say(`CONTROL ${p.tag} want=${p.want || "no-refusal"} caught=${hit} findings=${mine.length} ${(mine[0] ?? (out ? "no line for this plant" : "child printed nothing")).slice(0, 118)}`);
  }
  say("PATHCHECK CONTROL child rc=" + res.status + " lines=" + lines.length);
  rmSync(tmp, { recursive: true, force: true });
  const wanted = plants.filter((x) => x.want).length;
  say(caught === plants.length
    ? `PATHCHECK CONTROL PASS: all ${plants.length} plants behaved as the guard claims (${wanted} refusals fired, ${plants.length - wanted} controls not accused)`
    : `PATHCHECK CONTROL FAIL escaped=${plants.length - caught} of ${plants.length}`);
  return caught === plants.length ? 0 : 1;
}

if (process.env.KEY_PATH_CONTROL === "1") process.exitCode = control();
else process.exitCode = main();
