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
 *   node register-path-claims.mjs --emit    write the derived tables
 *   node register-path-claims.mjs --check   refuse unless the committed tables are byte-identical to the derivation
 *   KEY_PATH_CONTROL=1 node register-path-claims.mjs --check
 *                                         plant every refusal outside the checkout and prove each one bites:
 *                                         8 shapes in a ledger copy, 9 in a markdown copy (10 refusals, 7 controls)
 *
 * COV-05 adds the second scope: line 5's own prose. The ledgers are not the only place this line prints a cite, and
 * the markdown was measured with the same classifier (every tracked doc under docs/qa at 11244cb0e: 36 files carry
 * cites in 14 of them, 770 cites) - 33 name no tracked file at all, 33 print a basename several files share with
 * nothing beside them to say which, and 24 land on a blank line, over 12 documents. The largest single cause is not a
 * typo: `build-key-matrix.mjs` shortens the keyboard matrix's `cubi_impl` column by rewriting every
 * `apps/web/src/workspace-desktop-shell.ts` to `shell.ts` before it clips the cell to 110 characters, so the derived
 * document publishes 23 cites of a file the repository has never carried, and the clip can cut a line number in half.
 * Repaired, the prose table reads 428 full-path, 320 basename-unique, 22 suffix-unique, 8 cell-qualified over 778
 * cites, and the count sits where it does because eight of the base cites were fakes this unit reworded away rather
 * than re-pointed: a sentence that *describes* a dead cite should name the shape, not print a coordinate it knows is
 * wrong.
 * A register cell and a prose sentence are the same object to a reviewer, so from this commit `--check` judges both
 * scopes and refuses the build until each one is clean.
 */
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { dirname, join, resolve } from "node:path";
import os from "node:os";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const TABLE = "docs/qa/tools/v26-help-parity-audit/register-path-claims.tsv";
const MD_TABLE = "docs/qa/tools/v26-help-parity-audit/markdown-path-claims.tsv";
const CLAIMS_TABLE = "docs/qa/tools/v26-help-parity-audit/quoted-claims.tsv";
const CLAIMS_LIVE = "docs/qa/tools/v26-help-parity-audit/quoted-claims-live.tsv";
const REPO = process.env.KEY_PATH_REPO ? resolve(process.env.KEY_PATH_REPO) : resolve(HERE, "..", "..", "..", "..");
const TOOL = "docs/qa/tools/v26-help-parity-audit/register-path-claims.mjs";
const OUT = process.env.KEY_PATH_OUT ? resolve(process.env.KEY_PATH_OUT) : join(REPO, TABLE);
const MD_OUT = process.env.KEY_PATH_MD_OUT ? resolve(process.env.KEY_PATH_MD_OUT) : join(REPO, MD_TABLE);
const ROOT = process.env.KEY_PATH_LEDGERS ? resolve(process.env.KEY_PATH_LEDGERS) : REPO;
const MD_ROOT = process.env.KEY_PATH_MD ? resolve(process.env.KEY_PATH_MD) : REPO;
// A planted claim register rides a file, not a directory: the claims scope reads the register from here and resolves
// every coordinate against this checkout's tree, so a plant accuses a real file rather than a copied one.
const CLAIM_SRC = process.env.KEY_PATH_CLAIMS ? resolve(process.env.KEY_PATH_CLAIMS) : join(REPO, CLAIMS_TABLE);
const CLAIM_OUT = process.env.KEY_PATH_CLAIMS_OUT ? resolve(process.env.KEY_PATH_CLAIMS_OUT) : join(REPO, CLAIMS_LIVE);
const ARGS = process.argv.slice(2);
const CHECK = ARGS.includes("--check");
const EMIT = ARGS.includes("--emit");
const MD_ONLY = ARGS.includes("--md");
const LEDGER_ONLY = ARGS.includes("--ledgers");
const CLAIMS = ARGS.includes("--claims");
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

/* COV-06g: say which tree was measured. The derivation reads the working tree, so a checkout that lags the commit its
   table was emitted from reports the difference as a stale table. That cost a real diagnosis: line 4 measured main's
   landed `markdown-path-claims.tsv` against a README.md still at #2909's shape - #2911 inserted three lines above the
   bullet D-743 quotes, so row 430's `README.md:208-213` read as pointing at the wrong text and the neighbouring row's
   literal (`if fn.endswith(".py"):`) was blamed on it. A clean `31044a5c10` is green, exit 0; the instrument was right
   and the report was a stale tree. Every finding now names the commit under measurement and how many of the files it
   read differ from it, so "main's table is broken" and "your worktree is behind main" cannot be confused. */
let treeStateCache = null;
function treeState() {
  if (treeStateCache === null) {
    let head = "not-a-checkout";
    const dirty = new Set();
    try {
      head = git(["rev-parse", "HEAD"]).slice(0, 10);
      for (const line of git(["status", "--porcelain"]).split(NL)) {
        if (!line.trim()) continue;
        dirty.add(line.slice(3).split(" -> ").pop().replace(/^"|"$/g, "").trim());
      }
    } catch { head = "not-a-checkout"; }
    treeStateCache = { head, dirty };
  }
  return treeStateCache;
}

/** Paths this run read that the checkout carries differently from HEAD, plus the tables it compares against. */
function dirtyInputs(extra = []) {
  const { dirty } = treeState();
  return [...new Set([...lineCache.keys(), ...extra])].filter((p) => dirty.has(p));
}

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

/* The units a reader takes in at once: one table cell, or one paragraph - and a list item is a paragraph even when
   the markdown puts no blank line between its siblings. Markdown prose wraps, so a sentence is not a line: a cite's
   own line is recovered from its offset in the unit, and the unit is what may vouch for its corpus. Blank lines
   divide prose, "|" divides a row, and a `-`/`*`/`1.` marker opens a new unit, because the rule COV-04 set for the
   ledgers - a corpus named in another column cannot vouch for this cite - reads across bullets the same way.
   Without the marker rule the COV-04 section of the audit README is a single 66-line unit naming four corpora, so
   every bare cite in it is ambiguous by construction; that was measured on this branch, not assumed. */
const ITEM_RE = /^\s*(?:[-*+]|\d+[.)])\s+/;
function unitsOf(lines) {
  const units = [];
  let heading = "unheaded";
  let block = [];
  const flush = () => {
    if (block.length) units.push({ text: block.map((b) => b.text).join(NL), line: block[0].line, anchor: heading, cell: false });
    block = [];
  };
  lines.forEach((text, i) => {
    const h = /^#{1,6}\s+(.*)$/.exec(text);
    if (h) { flush(); heading = h[1].replace(/`/g, "").trim().slice(0, 28); block.push({ text, line: i + 1 }); return; }
    if (/^\s*\|/.test(text)) {
      flush();
      const anchor = (text.split("|")[1] || "").replace(/`/g, "").trim().slice(0, 28) || heading;
      text.split("|").forEach((cellText) => units.push({ text: cellText, line: i + 1, anchor, cell: true }));
      return;
    }
    if (!text.trim()) { flush(); return; }
    if (ITEM_RE.test(text)) flush();
    block.push({ text, line: i + 1 });
  });
  flush();
  return units;
}

function deriveMarkdown() {
  const tracked = trackedPaths();
  const docs = tracked.filter((p) => p.startsWith("docs/qa/") && p.endsWith(".md"));
  const rows = [];
  const findings = new Map();
  for (const doc of docs) {
    const p = join(MD_ROOT, doc);
    if (!existsSync(p)) continue; // tracked in the ref but absent here: prose may lag a checkout, the ledger scope throws
    const lines = plain(readFileSync(p, "utf8")).split(NL);
    for (const u of unitsOf(lines)) {
      for (const m of u.text.matchAll(CITE)) {
        const cite = m[2];
        const start = +m[3];
        const end = m[4] ? +m[4] : 0;
        const line = u.line + (u.text.slice(0, m.index).match(/\n/g) || []).length;
        const r = classify(cite, start, end, u.text, tracked);
        const printed = end ? `${cite}:${start}-${end}` : `${cite}:${start}`;
        rows.push([doc, String(line), u.anchor, printed, r.state, r.path, kindOf(r.path), String(r.candidates.length), r.note || r.line || ""]);
        if (BAD_CODES.includes(r.state)) {
          const f = `${r.state} ${doc}:${line}${u.cell ? " cell" : ""} ${printed} candidates=${r.candidates.length} ${list(r.candidates.slice(0, 3))}`;
          findings.set(f, (findings.get(f) || 0) + 1);
        }
      }
    }
  }
  rows.sort((a, b) => (a[0] + a[1].padStart(6, "0") + a[3]).localeCompare(b[0] + b[1].padStart(6, "0") + b[3]));
  const header = ["doc", "line", "anchor", "cite", "state", "resolved_path", "kind", "candidates", "detail"];
  const body = [header.join(TAB), ...rows.map((r) => r.join(TAB))].join(NL) + NL;
  return { body, rows, findings, states: count(rows, 4), kinds: count(rows, 6), docs: new Set(rows.map((r) => r[0])).size };
}

const count = (rows, col) => {
  const m = {};
  for (const r of rows) m[r[col]] = (m[r[col]] || 0) + 1;
  return m;
};

/* COV-06: the third scope - what a coordinate is claimed to SAY.
   COV-04 and COV-05 prove a cite OPENS. Neither proves the sentence at it. That gap is not theoretical: #2909 landed
   thirteen lines of code above the `.py` filter D-742 quotes, `--check` stayed green, and the register's coordinate
   went on naming a line that no longer holds the filter. COV-05 repaired seventeen such rows by reading them, then
   measured four ways to catch the class automatically and every one over-accused a third to two thirds of clean
   prose (per-cite containment 475 of 618; per-unit union 471 + 1191 of 207; attach-verb 77 of 82; definition-owner
   222 of 279; tightest same-clause 113 of 163). Prose quotes a name for many reasons - as a word it discusses, as a
   key defined elsewhere, as a call site rather than a definition - so no scan can recover "this text is what that
   line says" from a sentence. The claim therefore has to be WRITTEN DOWN, and once written it can be measured on
   every build. `quoted-claims.tsv` is that register: id, the document that prints the coordinate, the coordinate as
   printed, the literal, and the basis that earned it. Each row is re-derived against the tree into
   `quoted-claims-live.tsv`, so a landing that moves a sentence moves a column and `--check` refuses the build.

   A row is accepted when the literal sits inside the cited window (whitespace-collapsed, so a wrapped Help sentence
   still matches its own line breaks). Refusals:
     DOC_NOT_TRACKED  the register names a document the checkout does not carry.
     CITE_NOT_IN_DOC  the coordinate is no longer printed there - prose that deleted a cite stops being able to pin
                      the line it used to name (COV-05's five superseded forms land here if they are ever republished).
     PATH_* / LINE_*  the coordinate itself fails the COV-04 classifier, judged with the same unit/cell as its vouching
                      text, so this scope cannot be greener than the scopes above it.
     LITERAL_MOVED    the literal is in the file, outside the window. The finding names where it lives now, which is
                      the whole point: the repair is a line number, not a guess.
     LITERAL_ABSENT   the literal is nowhere in the file - the claim was always wrong, or the code was renamed.
   Claim rows carry no ambiguity of their own: `basis` states why the sentence is worth pinning, and the pytest leg
   reads the literal back out of the derived table rather than restating it. */
const flatten = (s) => String(s).replace(/\s+/g, " ").trim();

/** The text that may vouch for a coordinate in a given document: the markdown unit, or the physical ledger row. */
function claimContext(doc) {
  const lines = plain(readFileSync(join(REPO, doc), "utf8")).split(NL);
  if (!doc.endsWith(".md")) return lines.map((text, i) => ({ text, line: i + 1 }));
  return unitsOf(lines);
}

function deriveClaims() {
  const tracked = trackedPaths();
  if (!existsSync(CLAIM_SRC)) throw new Error("claim register " + CLAIMS_TABLE + " is not in the checkout");
  const src = plain(readFileSync(CLAIM_SRC, "utf8")).split(NL).filter((l) => l.trim());
  const rows = [];
  const findings = new Map();
  const ctx = new Map();
  const note = (f, id, doc, printed, literal, path) => {
    findings.set(f, (findings.get(f) || 0) + 1);
    rows.push([id, doc, printed, literal, f.split(" ")[0], path || "", "", f]);
  };
  for (const line of src.slice(1)) {
    const [id, doc, printed, literal, basis] = line.split(TAB);
    if (!existsSync(join(REPO, doc)) || !tracked.includes(doc)) {
      note(`DOC_NOT_TRACKED ${id} ${doc}`, id, doc, printed, literal);
      continue;
    }
    if (!ctx.has(doc)) ctx.set(doc, claimContext(doc));
    const unit = ctx.get(doc).find((u) => u.text.includes(printed));
    if (!unit) {
      note(`CITE_NOT_IN_DOC ${id} ${doc} prints no ${printed}`, id, doc, printed, literal);
      continue;
    }
    const m = /^(.+?):(\d+)(?:-(\d+))?$/.exec(printed);
    if (!m) {
      note(`CITE_NOT_IN_DOC ${id} ${printed} carries no line number`, id, doc, printed, literal);
      continue;
    }
    const r = classify(m[1], +m[2], m[3] ? +m[3] : 0, unit.text, tracked);
    if (BAD_CODES.includes(r.state)) {
      note(`${r.state} ${id} ${printed} candidates=${r.candidates.length}${r.note ? " " + r.note : ""}`, id, doc, printed, literal, r.path);
      continue;
    }
    const a = +m[2], b = m[3] ? +m[3] : a;
    const tl = linesOf(r.path) || [];
    const win = flatten(tl.slice(a - 1, b).join(" "));
    const lit = flatten(literal);
    if (win.includes(lit)) {
      let at = "";
      for (let i = a; i <= b; i++) if (flatten(tl[i - 1]).includes(lit)) { at = String(i); break; }
      rows.push([id, doc, printed, literal, "held", r.path, at, win.slice(0, 90)]);
      continue;
    }
    const elsewhere = [];
    tl.forEach((l, i) => { if (flatten(l).includes(lit)) elsewhere.push(i + 1); });
    if (elsewhere.length) note(`LITERAL_MOVED ${id} ${printed} -> ${r.path}:${list(elsewhere, 3).replace(/,/g, ",")} (window ${a}-${b})`, id, doc, printed, literal, r.path);
    else note(`LITERAL_ABSENT ${id} ${printed} has no ${lit.slice(0, 40)} in ${r.path}`, id, doc, printed, literal, r.path);
    void basis;
  }
  rows.sort((x, y) => x[0].localeCompare(y[0]));
  const header = ["id", "doc", "cite", "literal", "state", "resolved_path", "literal_line", "window"];
  const body = [header.join(TAB), ...rows.map((x) => x.join(TAB))].join(NL) + NL;
  return { body, rows, findings, states: count(rows, 4), docs: new Set(rows.map((x) => x[1])).size };
}

/** Refuse a derived table that has moved away from the derivation, naming the FIELD that moved. */
function stale(scope, table, committed, derived) {
  const a = committed.split(NL);
  const b = derived.split(NL);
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
  say(`PATHCHECK STALE ${table}: ${scope} line ${firstDiff + 1} differs in "${name}" (fields ${fa.length} vs ${fb.length}, table ${a.length} lines vs ${b.length}) - committed "${(fa[field] || "").slice(0, 140)}" derived "${(fb[field] || "").slice(0, 140)}"`);
  // Order matters here: without the tree this run read, a lagging checkout is indistinguishable from a table that
  // landed wrong, and the repair then gets aimed at the wrong file.
  const moved = dirtyInputs([table]);
  if (moved.length) {
    say(`PATHCHECK STALE NOTE head=${treeState().head}: ${moved.length} file(s) this run read differ from HEAD (${list(moved, 4)}) - a worktree that lags the commit the table was emitted from reports the same difference a stale table does, so reset to the measured head and run again before repairing anything`);
  }
  say("PATHCHECK STALE: re-run with --emit and commit the table");
  return false;
}

function main() {
  if (!CHECK && !EMIT) {
    say("usage: node register-path-claims.mjs --check | --emit [--md | --ledgers | --claims]");
    return 2;
  }
  // A flag that is silently ignored reads as a scope that passed. `--checks` measured zero refusals on a tree with 57.
  const known = new Set(["--check", "--emit", "--md", "--ledgers", "--claims"]);
  const unknown = ARGS.filter((a) => !known.has(a));
  if (unknown.length) {
    say(`PATHCHECK ARGS refuses unknown flag ${unknown.join(" ")} - the scopes are --md, --ledgers and --claims`);
    return 2;
  }
  const scopes = [];
  // The scope flags are alternatives, not additive: passing two used to take the last one quietly, so a run asked for
  // "everything" measured one scope and said GREEN about it. Refuse the combination instead of guessing the intent.
  const asked = ["--ledgers", "--md", "--claims"].filter((a) => ARGS.includes(a));
  if (asked.length > 1) {
    say(`PATHCHECK ARGS refuses ${asked.length} scope flags ${asked.join(" ")} - pass one, or none for all three`);
    return 2;
  }
  if (!MD_ONLY && !CLAIMS) scopes.push({ ...derive(), table: TABLE, out: OUT, scope: "ledgers", unit: "the five ledgers", tally: LEDGERS.length + " ledgers" });
  if (!LEDGER_ONLY && !CLAIMS) scopes.push({ ...deriveMarkdown(), table: MD_TABLE, out: MD_OUT, scope: "prose", unit: "line 5's markdown prose", tally: null });
  if (CLAIMS || (!MD_ONLY && !LEDGER_ONLY)) scopes.push({ ...deriveClaims(), table: CLAIMS_LIVE, out: CLAIM_OUT, scope: "claims", unit: "the quoted-claims register", tally: null });
  const tables = scopes.map((d) => d.table);
  const read = dirtyInputs(tables);
  say(`PATHCHECK MEASURED head=${treeState().head} scopes=${scopes.map((d) => d.scope).join(",")} files=${lineCache.size} differs_from_head=${read.length}${read.length ? " (" + list(read, 4) + ")" : ""}`);
  if (EMIT) {
    for (const d of scopes) {
      mkdirSync(dirname(d.out), { recursive: true });
      writeFileSync(d.out, d.body, "utf8");
      say(`EMITTED ${d.table} -> ${d.rows.length} cites across ${d.tally || d.docs + " docs"} ${JSON.stringify(d.states)}`);
    }
    return 0;
  }
  let problems = 0;
  for (const d of scopes) {
    for (const [f, n] of d.findings) {
      problems++;
      say(`PATHCLAIM ${f}${n > 1 ? " (x" + n + " in this row)" : ""}`);
    }
  }
  const total = scopes.reduce((n, d) => n + d.rows.length, 0);
  if (problems) {
    say(`PATHCHECK REFUSED ${problems} cites a reader cannot open, of ${total} named in ${scopes.map((d) => d.unit).join(" and ")}`);
    return 1;
  }
  for (const d of scopes) {
    const committed = existsSync(d.out) ? plain(readFileSync(d.out, "utf8")) : null;
    if (committed !== null && committed !== d.body) {
      stale(d.scope, d.table, committed, d.body);
      return 1;
    }
  }
  say(`PATHCHECK GREEN ${scopes.map((d) => `${d.scope} ${existsSync(d.out) ? "table matches the derivation" : "(no committed table to compare)"} -> ${d.rows.length} cites ${JSON.stringify(d.states)} kinds ${JSON.stringify(d.kinds)}`).join(" | ")}`);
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

  /* COV-05's plants ride a markdown copy, because the prose scope decides blame at unit level and a planted row in a
     ledger cannot test that. `MD_ROOT` redirects only where the .md is READ from; resolution still runs against this
     checkout's tracked tree, so a plant that names a real file is judged on real content. One tracked doc is copied
     and the plants appended, which keeps the child's scan to a single document and every finding attributable to a
     known line number. Attribution is `doc:line printed-cite`, not a tag: a prose finding quotes the cite and the
     unit's own line, and the line is what distinguishes the bullet-split plant from the cell-alone one. */
  const rider = "docs/qa/tools/v26-help-parity-audit/key-matrix-notes.md";
  if (!trackedPaths().includes(rider)) throw new Error("markdown plant rider " + rider + " is not tracked");
  const mdPlants = [
    { tag: "md-dead-name", want: "PATH_NOT_TRACKED", cite: "cov05_ghost_module.py:7", lines: ["The panel loads `cov05_ghost_module.py:7` before it renders anything."] },
    { tag: "md-bare-corpus", want: "PATH_AMBIGUOUS", cite: "pages.txt:12", lines: ["Help lists the chord at `pages.txt:12` and nothing else in this paragraph."] },
    { tag: "md-past-end", want: "LINE_OUT_OF_RANGE", cite: "apps/web/src/workspace-view.ts:9999999", lines: ["The rail is built at `apps/web/src/workspace-view.ts:9999999`."] },
    { tag: "md-blank-line", want: "LINE_BLANK", cite: "src/construction_pm/http/job_services_routes.py:175", lines: ["The route is decided at `src/construction_pm/http/job_services_routes.py:175`."] },
    // The COV-04 rule that a cell cannot borrow another cell's corpus, tested where it was written for prose.
    { tag: "md-cell-alone", want: "PATH_AMBIGUOUS", cite: "pages.txt:12", unit: " and abbreviated to `pages.txt:12` here ", lines: ["| named in full as docs/reference/help/engineering-v26/pages.txt:2043 | and abbreviated to `pages.txt:12` here |"] },
    // And the same rule across a bullet boundary: the marker opens a unit, so the previous bullet's corpus is gone.
    { tag: "md-bullet-split", want: "PATH_AMBIGUOUS", cite: "pages.txt:12", at: 1, unit: "- and the next bullet abbreviates it to `pages.txt:12`", lines: ["- the corpus is spelled out as docs/reference/help/engineering-v26/pages.txt:2043 in this bullet", "- and the next bullet abbreviates it to `pages.txt:12`"] },
    { tag: "md-full-path", want: "", cite: "docs/reference/help/engineering-v26/pages.txt:2043", lines: ["See `docs/reference/help/engineering-v26/pages.txt:2043` for the chord table."] },
    { tag: "md-corpus-token", want: "", cite: "pages.txt:2043", lines: ["engineering-v26 pages.txt:2043 is the row Help points at."] },
    // A heading is the first line of the unit it introduces, so the heading's corpus vouches for its own paragraph.
    { tag: "md-heading-vouches", want: "", cite: "pages.txt:2043", at: 1, lines: ["## engineering-v26 is the corpus this heading names", "So the bare `pages.txt:2043` below it resolves without repeating the path."] },
  ];
  const mdRoot = join(tmp, "md");
  const mdLines = plain(readFileSync(join(REPO, rider), "utf8")).split(NL).concat([""]);
  for (const p of mdPlants) {
    p.first = mdLines.length + 1;
    mdLines.push(...p.lines, "");
  }
  for (const p of mdPlants) {
    // Pre-checked against the unit the guard will actually see, so a plant's own vouching text cannot rescue it.
    const block = p.unit ?? p.lines.join(NL);
    for (const m of block.matchAll(CITE)) {
      const printed = m[4] ? `${m[2]}:${m[3]}-${m[4]}` : `${m[2]}:${m[3]}`;
      if (printed !== p.cite) continue; // a plant's other cites are the vouching text, which must stay acceptable
      const r = classify(m[2], +m[3], m[4] ? +m[4] : 0, block, trackedPaths());
      if (p.want && r.state !== p.want) throw new Error("plant " + p.tag + " does not hold: " + r.state + " " + printed + " (" + (r.note || "") + ")");
      if (!p.want && BAD_CODES.includes(r.state)) throw new Error("plant " + p.tag + " claims an unacceptable cite: " + r.state + " " + printed + " (" + (r.note || "") + ")");
    }
  }
  const mdPath = join(mdRoot, rider);
  mkdirSync(dirname(mdPath), { recursive: true });
  writeFileSync(mdPath, mdLines.join(NL), "utf8");
  const mdEnv = { ...process.env, KEY_PATH_MD: mdRoot, KEY_PATH_MD_OUT: join(mdRoot, "out.tsv") };
  delete mdEnv.KEY_PATH_CONTROL;
  const mdRes = spawnSync(process.execPath, [join(REPO, TOOL), "--md", "--check"], { cwd: REPO, encoding: "utf8", env: mdEnv, maxBuffer: 64 << 20 });
  const mdOut = (mdRes.stdout || "") + (mdRes.stderr || "");
  const mdLinesOut = mdOut.split(NL).filter(Boolean);
  let mdCaught = 0;
  for (const p of mdPlants) {
    const at = p.first + (p.at || 0);
    const mine = mdLinesOut.filter((l) => l.includes(rider + ":" + at + " ") && l.includes(" " + p.cite + " "));
    const hit = p.want ? mine.some((l) => l.startsWith("PATHCLAIM " + p.want)) : !mine.length;
    if (hit) mdCaught += 1;
    say(`CONTROL ${p.tag} want=${p.want || "no-refusal"} caught=${hit} findings=${mine.length} ${(mine[0] ?? (mdOut ? "no line for this plant" : "child printed nothing")).slice(0, 118)}`);
  }
  say("PATHCHECK CONTROL md-child rc=" + mdRes.status + " lines=" + mdLinesOut.length);

  /* COV-06's plants ride a claim register, not a ledger or a doc copy: the scope reads its rows from KEY_PATH_CLAIMS and
     resolves every coordinate against this checkout, so each plant below is judged on the same tree the real register is.
     Coordinates and literals are taken from measurements, not invented - the blank line, the six-way `pages.txt` and the
     sentence thirteen lines out of its window are all things this repository actually contains today. */
  const claimPlants = [
    { tag: "claim-dead-doc", want: "DOC_NOT_TRACKED", doc: "docs/qa/tools/v26-help-parity-audit/quoted-claims-ghost.tsv", printed: "workspace-view.ts:539", literal: "if fn.endswith" },
    { tag: "claim-not-printed", want: "CITE_NOT_IN_DOC", doc: "docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv", printed: "src/construction_pm/http/job_services_routes.py:9999999", literal: "def owns" },
    { tag: "claim-no-line", want: "CITE_NOT_IN_DOC", doc: "docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv", printed: "src/construction_pm/http/job_services_routes.py", literal: "def owns" },
    { tag: "claim-ambiguous", want: "PATH_AMBIGUOUS", doc: "docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv", printed: "pages.txt:23413-23419", literal: "In the Summarized Data section" },
    { tag: "claim-blank", want: "LINE_BLANK", doc: "docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv", printed: "apps/web/src/resource-explorer.ts:32", literal: "updateWorkspaceResourcesPage" },
    { tag: "claim-moved", want: "LITERAL_MOVED", doc: "docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv", printed: "src/construction_pm/http/job_services_routes.py:553-554", literal: "def owns(self, path: str)" },
    { tag: "claim-absent", want: "LITERAL_ABSENT", doc: "docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv", printed: "src/construction_pm/http/job_services_routes.py:553-554", literal: "no checkout carries this sentence anywhere" },
    // The negative plants: the shape the scope must accept. `claim-range-blank-inside` is the README's own worked example
    // of a window that crosses a blank, quoted here so an over-accusing classifier trips on a cite this repository
    // publishes on purpose; `claim-window-after-blank` is the repaired `assignmentDocument` window - the same function
    // the tools README prints wrongly, cited now on the lines that actually hold the sentence the prose quotes.
    { tag: "claim-held", want: "", doc: "docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md", printed: "lf-needle-audit.py:358", literal: 'if fn.endswith(".py"):' },
    { tag: "claim-range-blank-inside", want: "", doc: "docs/qa/tools/v26-help-parity-audit/README.md", printed: "global-change-contract.ts:307-318", literal: 'condition.operator !== "is_true"' },
    { tag: "claim-window-after-blank", want: "", doc: "docs/qa/CUBI_V26_LINE5_CLOSURE_2026-12-20.md", printed: "apps/web/src/global-change-contract.ts:317-328", literal: 'value: assignment.replacement ?? { find: "", replace: "" }' },
  ];
  for (const p of claimPlants) {
    if (p.want) continue;
    if (!trackedPaths().includes(p.doc)) throw new Error("plant " + p.tag + " rides an untracked document: " + p.doc);
    const body = plain(readFileSync(join(REPO, p.doc), "utf8")).split(NL);
    const carries = p.doc.endsWith(".md")
      ? unitsOf(body).some((u) => u.text.includes(p.printed))
      : body.some((l) => l.includes(p.printed));
    if (!carries) throw new Error("plant " + p.tag + " prints a coordinate its document does not carry: " + p.printed);
  }
  const claimRows = [["id", "doc", "printed", "literal", "basis"].join(TAB),
    ...claimPlants.map((p) => ["PCTL-" + p.tag, p.doc, p.printed, p.literal, "control"].join(TAB))].join(NL) + NL;
  const claimPath = join(tmp, "quoted-claims.tsv");
  writeFileSync(claimPath, claimRows, "utf8");
  const claimEnv = { ...process.env, KEY_PATH_CLAIMS: claimPath, KEY_PATH_CLAIMS_OUT: join(tmp, "claims-out.tsv") };
  delete claimEnv.KEY_PATH_CONTROL;
  const claimRes = spawnSync(process.execPath, [join(REPO, TOOL), "--claims", "--check"], { cwd: REPO, encoding: "utf8", env: claimEnv, maxBuffer: 64 << 20 });
  const claimOut = (claimRes.stdout || "") + (claimRes.stderr || "");
  const claimLines = claimOut.split(NL).filter(Boolean);
  let claimCaught = 0;
  for (const p of claimPlants) {
    const mine = claimLines.filter((l) => l.includes("PCTL-" + p.tag));
    const hit = p.want ? mine.some((l) => l.startsWith("PATHCLAIM " + p.want)) : !mine.length;
    if (hit) claimCaught += 1;
    say(`CONTROL ${p.tag} want=${p.want || "no-refusal"} caught=${hit} findings=${mine.length} ${(mine[0] ?? (claimOut ? "no line for this plant" : "child printed nothing")).slice(0, 118)}`);
  }
  say("PATHCHECK CONTROL claims-child rc=" + claimRes.status + " lines=" + claimLines.length);
  rmSync(tmp, { recursive: true, force: true });
  const all = plants.length + mdPlants.length + claimPlants.length;
  const got = caught + mdCaught + claimCaught;
  const wanted = [...plants, ...mdPlants, ...claimPlants].filter((x) => x.want).length;
  say(got === all
    ? `PATHCHECK CONTROL PASS: all ${all} plants behaved as the guard claims (${wanted} refusals fired, ${all - wanted} controls not accused)`
    : `PATHCHECK CONTROL FAIL escaped=${all - got} of ${all} (ledgers ${caught}/${plants.length}, prose ${mdCaught}/${mdPlants.length}, claims ${claimCaught}/${claimPlants.length})`);
  return got === all ? 0 : 1;
}

if (process.env.KEY_PATH_CONTROL === "1") process.exitCode = control();
else process.exitCode = main();
