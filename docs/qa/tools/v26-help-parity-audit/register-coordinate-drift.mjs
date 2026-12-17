// Register coordinate drift census (line 5 / CB-44).
//
// toolbar-verdicts.tsv carries the parity verdict for each Help toolbar leaf, and its reason column cites
// "path:line" coordinates in the shipped tree as the evidence for that verdict. Those coordinates rot: the web shell
// grows and the line moves, so a row can describe the product correctly while pointing at a line that holds
// something else entirely. Measured example that started this census (head 5054caa52): register line 115,
// Standard Toolbar > Commit Changes, cites apps/web/src/workspace-desktop-shell.ts:364 for the F10 row, but the F10
// row is at :2106 and :364 sits inside a state-flag interface.
//
// This instrument re-reads every coordinate against the working tree and classifies it, so drift is a measurement
// rather than a suspicion:
//
//   OK        one of the row's own anchor tokens appears on the cited line, or anywhere inside a cited span
//   NEAR      the anchor is within +-4 lines of the citation (Help wraps, code does too)
//   STALE     the anchor exists in that file, but not at the cited line -> the coordinate must be repointed
//   ABSENT    no anchor appears anywhere in that file -> either the symbol is gone or the row names the wrong file
//   NOPATH    the cited file is not in the tree
//   AMBIGUOUS a bare basename matches several files and the citation cannot be checked until it names which one
//   HISTORIC  the citation is quoted as a previous value ("text that cited dispatch at main.ts:2943", or the
//             ":148 at 27d78bd7a" style commit pin) -> it describes the past, so it is not evidence about this tree
//   NOCAND    no anchor token could be harvested from the sentence, which is an instrument limit, not a product fact
//
// Two shapes of citation exist in the register and both are measured here. A full "path:line" cite is self-locating.
// A shorthand continuation - "menu row apps/web/src/workspace-desktop-shell.ts:1188, rail row :1665" or "the command
// row at :288" - inherits the file of the preceding coordinate in the same sentence; a path:line-only scan never
// sees those, and they drift exactly the same way, so bare ":NNNN" tokens are collected and attributed to the file
// the sentence already named.
//
// Anchors are harvested per coordinate, not per row: quoted literals, dotted identifiers, kebab/snake tokens and
// data-/aria- attributes from the window of text before the citation. Tokens that are themselves file names are
// dropped, because a line mentioning "pages.txt" proves nothing about the cited line.
//
// Bare Help citations ("pages.txt:3011-3015") are resolved across every corpus that ships a pages.txt here rather
// than being assumed, in this order: a corpus named immediately before the basename, then the size rule (only a
// corpus long enough to contain the cited line can hold it), then a unique anchor match. If more than one corpus
// survives, the coordinate reports AMBIGUOUS - that is a register defect in its own right, and guessing a book is
// worse than saying the citation cannot be checked.
//
// Self-test (--selftest, and always run in normal mode): the classifier is validated against planted falsifications
// on an in-memory copy of the register, so a repaired tree cannot make the instrument vacuous. MUTANT_STALE must read
// STALE and MUTANT_OK must read OK for the same file and the same anchor set; a planted commit-pinned cite must read
// HISTORIC and the same line without the pin must not; a bare corpus cite must resolve where the size rule decides
// it and stay AMBIGUOUS where it does not. Any control that does not fire makes the census print SELFTEST-RED and
// exit 1, because the numbers it reports would be unfalsifiable.
//
// Usage:
//   node register-coordinate-drift.mjs [repo-root] [--ledger=<repo-relative.tsv>] [--strict] [--selftest]
//   --ledger   census another ledger that cites coordinates; help-coverage-matrix.tsv carries 287 of them
//   --strict   exit 2 when any STALE / ABSENT / NOPATH / AMBIGUOUS coordinate remains (local gate for a repair unit)
//   --selftest run the planted mutants only, no census output
// Exit: 0 = census (or self-test) completed, 1 = instrument broken or a control did not fire, 2 = --strict drift.
import { readFileSync, writeFileSync, existsSync, readdirSync, statSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const argv = process.argv.slice(2);
const flags = new Set(argv.filter((a) => a.startsWith("--")));
const posArg = argv.find((a) => !a.startsWith("--"));
// Self-locating root: this file lives at <repo>/docs/qa/tools/v26-help-parity-audit/, so a checkout under any path
// (CI, a worktree, another machine) resolves its own tree instead of reading someone's absolute home directory.
const here = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(posArg || path.join(here, "..", "..", "..", "..")).replace(/\\/g, "/");
const REG_REL = (argv.find((a) => a.startsWith("--ledger=")) || "").split("=")[1] || "docs/qa/tools/v26-help-parity-audit/toolbar-verdicts.tsv";
const regPath = repoRoot + "/" + REG_REL;
if (!existsSync(regPath)) { console.log("CENSUS-BROKEN: no register at " + regPath + " (derived root " + repoRoot + ")"); process.exit(1); }

const COORD = /([A-Za-z0-9_./-]+\.(?:ts|tsx|js|mjs|py|txt|json)):(\d{1,6}(?:\s*[-–]\s*\d{1,6})?)((?:\s*,\s*\d{1,6}(?:\s*[-–]\s*\d{1,6})?)*)/g;
// The individual numbers inside the comma-list tail of a coordinate.
const LISTNUM = /(\d{1,6})(?:\s*[-–]\s*(\d{1,6}))?/g;
// A shorthand continuation cite: a colon-led number that is not attached to a path. Attributed to the file the
// sentence already named, which is what the register's own prose means by "rail row :1665".
const SHORTHAND = /[\s(]:(\d{1,6})(?:\s*[-–]\s*(\d{1,6}))?(?![\d.:-])/g;
const SEARCH_DIRS = ["apps/web/src", "apps/web/e2e", "apps/web", "src/construction_pm/http", "src/construction_pm", "docs/reference/help", "docs/qa/tools/v26-help-parity-audit"];
// A citation is HISTORIC when the prose presents it as a value that used to be true: either the sentence right
// before it says so, or a commit id right after it pins it to another head.
// How often a plain-word annotation anchor may appear in the cited file and still count as a claim about that line.
// Calibrated from the corpus, not guessed: identifier-shaped tokens are exempt, prose nouns are not.
const ANN_MAX_OCC = 30;
const HIST_PRE = /\b(?:was|previously|earlier|formerly|old cite|cited|superseded)\b[^.]{0,60}$/i;
const HIST_POST = /^\s*(?:\(?\s*)?at\s+[0-9a-f]{7,40}\b/i;

const insideRepo = (rel) => { const a = path.resolve(repoRoot, rel); const r = path.relative(repoRoot, a); return !!r && !r.startsWith("..") && !path.isAbsolute(r); };

const fileIndex = new Map();
function indexFor(basename) {
  if (fileIndex.has(basename)) return fileIndex.get(basename);
  const hits = new Set();
  for (const dir of SEARCH_DIRS) {
    const abs = path.join(repoRoot, dir);
    if (!existsSync(abs)) continue;
    (function walk(d, depth) {
      if (depth > 4) return;
      let ents; try { ents = readdirSync(d); } catch { return; }
      for (const n of ents) {
        const fp = path.join(d, n);
        let st; try { st = statSync(fp); } catch { continue; }
        if (st.isDirectory()) { if (!/node_modules|dist|\.git/.test(n)) walk(fp, depth + 1); }
        else if (n === basename) hits.add(path.relative(repoRoot, fp).replace(/\\/g, "/"));
      }
    })(abs, 0);
  }
  const list = [...hits].filter(insideRepo).sort();
  fileIndex.set(basename, list);
  return list;
}

const fileCache = new Map();
function linesOf(rel) {
  if (fileCache.has(rel)) return fileCache.get(rel);
  let v = null;
  try { v = readFileSync(path.join(repoRoot, rel), "latin1").split(/\r?\n/); } catch { v = null; }
  fileCache.set(rel, v);
  return v;
}

// Bare-basename resolution. Only three things may narrow it, and all three are measurements: the corpus the prose
// names immediately before the basename, the corpus that is long enough to contain the cited line, and a corpus
// whose cited window carries one of the row's own anchor tokens.
function resolveCoord(rec) {
  const rel = rec.rel;
  if (rel.includes("/")) return existsSync(path.join(repoRoot, rel)) && insideRepo(rel) ? [rel] : [];
  let hits = indexFor(path.basename(rel));
  if (hits.length > 1) {
    const named = (rec.pre || "").match(/([a-z][a-z0-9-]*-v26)\s*$/i);
    if (named) { const pick = hits.filter((p) => p.includes("/" + named[1].toLowerCase() + "/")); if (pick.length === 1) return pick; }
    const need = Math.max(...rec.span);
    const sized = hits.filter((p) => { const l = linesOf(p); return !!l && l.length - 1 >= need; });
    if (sized.length === 1) return sized;
    if (sized.length > 1 && rec.cands.length) {
      const tok = sized.filter((p) => { const l = linesOf(p) || []; for (const n of rec.span) for (let d = -3; d <= 3; d++) { const t = l[n - 1 + d] || ""; if (rec.cands.some((c) => t.includes(c))) return true; } return false; });
      if (tok.length === 1) return tok;
    }
    return sized.length ? sized : hits;
  }
  return hits;
}

function anchorCandidates(text) {
  const out = new Set();
  for (const m of text.match(/["“”]([^"“”\n]{4,90})["“”]/g) || []) out.add(m.replace(/[“”"]/g, "").trim());
  for (const m of text.match(/[A-Za-z_$][A-Za-z0-9_$]*(?:\.[A-Za-z_$][A-Za-z0-9_$]*)+/g) || []) out.add(m);
  for (const m of text.match(/[a-z][a-z0-9]*(?:-[a-z0-9.]+){1,6}/g) || []) out.add(m);
  for (const m of text.match(/[A-Za-z][A-Za-z0-9]*(?:_[A-Za-z0-9]+)+/g) || []) out.add(m);
  for (const m of text.match(/\b(?:data|aria|role)-[a-z-]+/g) || []) out.add(m);
  const stop = new Set(["not", "with", "from", "that", "this", "line", "rows", "listed", "cites", "which", "because", "their", "there"]);
  return [...out].filter((t) => t.length >= 5 && !/\.(txt|ts|tsx|js|mjs|py|json)$/i.test(t) && !stop.has(t.toLowerCase()) && !/^[0-9.\s-]+$/.test(t));
}

function classify(rec) {
  if (HIST_PRE.test(rec.pre || "") || HIST_POST.test(rec.after || "")) return { tag: "HISTORIC", detail: (rec.rel) + ":" + rec.cited + " quoted as a previous value" };
  const paths = resolveCoord(rec);
  if (!paths.length) return { tag: "NOPATH", detail: "no file named " + rec.rel + " under the searched roots" };
  if (paths.length > 1) return { tag: "AMBIGUOUS", detail: paths.join(" | ") };
  const lines = linesOf(paths[0]);
  if (!lines) return { tag: "NOPATH", detail: paths[0] };
  const last = Math.max(...rec.span);
  // A line the file does not have is a fact no anchor set can soften, so it is decided before the instrument
  // complains that it had nothing to harvest: an anchor-free cite past EOF was drifting either way.
  if (rec.cited > lines.length) return { tag: "STALE", detail: paths[0] + " cited line beyond end of file (" + lines.length + " lines)" };
  if (!rec.cands.length) return { tag: "NOCAND", detail: paths[0] };
  const onSpan = (lo, hi) => rec.cands.filter((c) => { for (let i = lo; i <= hi; i++) if ((lines[i - 1] || "").includes(c)) return true; return false; });
  const hit = onSpan(rec.cited, Math.min(lines.length, last));
  if (hit.length) return { tag: "OK", detail: paths[0] + " hit=" + JSON.stringify(hit[0]).slice(0, 70) };
  for (let d = 1; d <= 4; d++) { const h = onSpan(Math.max(1, rec.cited - d), Math.min(lines.length, last + d)); if (h.length) return { tag: "NEAR", detail: paths[0] + " offset=" + d + " hit=" + JSON.stringify(h[0]).slice(0, 60) }; }
  const elsewhere = [];
  for (let j = 0; j < lines.length; j++) if (rec.cands.some((c) => lines[j].includes(c))) elsewhere.push(j + 1);
  if (elsewhere.length) return { tag: "STALE", detail: paths[0] + " anchor_lines=" + elsewhere.slice(0, 8).join(",") + (elsewhere.length > 8 ? "+…" : "") + " n=" + elsewhere.length };
  return { tag: "ABSENT", detail: paths[0] + " cands=" + rec.cands.length + " [" + rec.cands.slice(0, 3).join(",").slice(0, 90) + "]" };
}

// Annotation pass (report-only; it never moves a coordinate out of its classify() verdict).
//
// The toolbar register writes its anchor BEFORE the citation ("the command row at :288"), which is what anchorCandidates
// harvests. This topic register writes it AFTER ("administration_persistence.py:48 DICTIONARY_CODES, :128 the Units of
// Measure tab entry"), so a whole ledger reads NOCAND or ABSENT for the wrong reason: the instrument looked left while
// the evidence stood right. Measured here, not assumed - see the ANNOTATION summary and the two selftest cases.
//
// A trailing word is only trusted as an anchor when it could not be prose: identifier shape (camelCase, snake_case,
// kebab, dotted, quoted) or a rare word in that file (<= ANN_MAX_OCC occurrences). "the record" would otherwise make
// any line mentioning the word record pass.
function annotationOf(rec) {
  const paths = resolveCoord(rec);
  if (paths.length !== 1) return { tag: "ANN_NA", tok: paths.join("|") };
  const lines = linesOf(paths[0]);
  if (!lines) return { tag: "ANN_NA", tok: "unreadable" };
  const post = (rec.after || "") + " " + (rec.afterFar || "");
  const stop = new Set(["the", "with", "from", "that", "this", "line", "rows", "listed", "which", "because", "their",
    "there", "where", "when", "into", "also", "only", "none", "holds", "sits", "names", "carries", "defines",
    "record", "renders", "return", "returns", "button", "dialog", "window", "menu", "command", "column", "value",
    "values", "inside", "above", "below", "entry", "entries", "field", "fields", "route", "routes", "test", "tests"]);
  const cands = new Set();
  for (const t of anchorCandidates(post)) cands.add(t);
  for (const raw of post.match(/[A-Za-z_][A-Za-z0-9_]{4,}/g) || []) {
    const t = raw;
    if (stop.has(t.toLowerCase())) continue;
    const identifierShape = /_/.test(t) || (/[a-z][A-Z]/.test(t)) || /^[A-Z][a-z]{3,}[A-Z]/.test(t) || t.length >= 12;
    if (!identifierShape) continue;
    let occ = 0;
    for (let j = 0; j < lines.length; j++) if (lines[j].includes(t)) occ++;
    // A token that appears nowhere in the file is kept: that is the "the symbol is gone" signal, and dropping it
    // would quietly turn a real absence into "no anchor to check".
    if (occ > ANN_MAX_OCC) continue;
    cands.add(t);
  }
  const list = [...cands];
  const shape = { list };
  if (!list.length) return { tag: "ANN_NONE", tok: "", ...shape };
  const last = Math.max(...rec.span);
  const at = (lo, hi) => list.filter((c) => { for (let i = lo; i <= hi; i++) if ((lines[i - 1] || "").includes(c)) return true; return false; });
  const hit = at(rec.cited, Math.min(lines.length, last));
  if (hit.length) return { tag: "ANN_OK", tok: hit[0], ...shape };
  for (let d = 1; d <= 4; d++) { const h = at(Math.max(1, rec.cited - d), Math.min(lines.length, last + d)); if (h.length) return { tag: "ANN_NEAR", tok: h[0] + "@" + d, ...shape }; }
  let elsewhere = 0; for (let j = 0; j < lines.length; j++) if (list.some((c) => lines[j].includes(c))) elsewhere++;
  return elsewhere ? { tag: "ANN_ELSEWHERE", tok: elsewhere + " lines", ...shape } : { tag: "ANN_ABSENT", tok: list.slice(0, 2).join(","), ...shape };
}

// Every coordinate a row writes, in the order it writes it, with shorthand continuations attributed to the file the
// sentence already named.
function citesOf(reason) {
  const toks = [];
  let m;
  COORD.lastIndex = 0;
  while ((m = COORD.exec(reason))) {
    toks.push({ at: m.index, end: m.index + m[0].length, kind: "path", rel: m[1], span: m[2].match(/\d+/g).map(Number), token: m[0] });
    // A comma list cites several lines of one file ("administration_api.py:58,548"). Scanning only the first number
    // made every later number invisible, and they drift exactly the same way; each now gets its own verdict, while
    // the written form stays the whole token - that is the string a repair has to replace, and replacing one number
    // inside a list with a hit-test on the bare number is how a repair would corrupt its neighbour.
    if (m[3]) {
      const base = m.index + m[0].indexOf(m[3]);
      let g; LISTNUM.lastIndex = 0;
      while ((g = LISTNUM.exec(m[3]))) {
        toks.push({ at: base + g.index, end: base + g.index + g[0].length, kind: "list", rel: m[1], span: g.slice(1).filter(Boolean).map(Number), token: m[0] });
      }
    }
  }
  SHORTHAND.lastIndex = 0;
  while ((m = SHORTHAND.exec(reason))) toks.push({ at: m.index, end: m.index + m[0].length, kind: "bare", span: m.slice(1).filter(Boolean).map(Number) });
  toks.sort((a, b) => a.at - b.at);
  let lastRel = null;
  let lastCorpus = null;
  for (const t of toks) {
    if (t.kind === "path") { lastRel = t.rel; if (/help\/[a-z0-9-]+\/pages\.txt$|(^|\/)pages\.txt$/.test(t.rel)) lastCorpus = t.rel; }
    else {
      if (!lastRel) continue;
      // A Help page number is far larger than most source files here, and the register's prose alternates between
      // code and book coordinates. If the nearest preceding coordinate cannot physically hold the cited line but a
      // corpus cited earlier in the same sentence can, the shorthand belongs to the book - measured, not assumed.
      const holderRel = resolveCoord({ rel: lastRel, span: t.span, cands: [], pre: "", after: "" })[0] || lastRel;
      const holder = linesOf(holderRel);
      const overflow = holder && Math.max(...t.span) > holder.length - 1;
      if (overflow && lastCorpus) t.rel = lastCorpus;
      else t.rel = lastRel;
    }
    t.cited = t.span[0];
    t.pre = reason.slice(Math.max(0, t.at - 60), t.at);
    t.after = reason.slice(t.end, t.end + 40);
    // The annotation can run past one clause ("...:151 and is now enforced at the four write routes by NAME/NAME in
    // path"), so the identifier pass gets a wider window than the HISTORIC prose test - but it stops at the NEXT
    // coordinate in the row, because the words after that cite are its annotation, not this one's.
    const nxt = toks[toks.indexOf(t) + 1];
    const stopAt = nxt ? Math.min(nxt.at, t.end + 160) : t.end + 160;
    let far = reason.slice(t.end, stopAt);
    // ...and it stops at the end of the sentence: the next sentence annotates a different claim, and its identifiers
    // (a test name two sentences on) would otherwise be blamed on this coordinate as ANN_ABSENT.
    const sent = far.search(/\.\s+[A-Z]/);
    if (sent > 0) far = far.slice(0, sent);
    t.afterFar = far;
    // A comma-list number has no window of its own before it - the words before ",548" annotate 58 - so its anchors
    // come only from what follows it. Borrowing the primary's anchors would let a drifted continuation read OK on
    // the strength of a sentence written about another line.
    t.cands = t.kind === "list" ? anchorCandidates(t.afterFar + " " + t.after) : anchorCandidates(reason.slice(Math.max(0, t.at - 260), t.at));
    t.written = (t.token || reason.slice(t.at, t.end).trim()).trim();
    t.numText = reason.slice(t.at, t.end).trim();
  }
  // A shorthand cite with no preceding path in the same row cannot be attributed, and guessing a file would invent a
  // verdict; drop it and let the row's own full coordinates carry the evidence.
  return toks.filter((t) => t.rel);
}

function recordsFrom(rowsWithHeader) {
  const header = rowsWithHeader[0].split("\t");
  // Ledgers differ in shape: the toolbar register has toolbar/leaf/status/cubi_command/reason, the coverage matrix
  // has help_chapter/help_section/help_title/coverage/audit_evidence. Only the prose column is required, because it
  // is the only one that carries citations; the identity columns are picked when present so the report stays readable.
  const pick = (...names) => { for (const n of names) { const i = header.indexOf(n); if (i >= 0) return i; } return -1; };
  const col = {
    toolbar: pick("toolbar", "help_toolbar", "help_chapter"),
    leaf: pick("leaf", "help_label", "help_title", "help_section"),
    status: pick("status", "coverage", "row_status"),
    cubi: pick("cubi_command", "cubi", "command"),
    reason: pick("reason", "audit_evidence", "evidence"),
  };
  if (col.reason < 0) { console.log("CENSUS-BROKEN: no prose column in " + JSON.stringify(header)); process.exit(1); }
  const at = (i, f) => (i < 0 ? "" : f[i] || "");
  const recs = [];
  for (let i = 1; i < rowsWithHeader.length; i++) {
    if (!rowsWithHeader[i].trim()) continue;
    const f = rowsWithHeader[i].split("\t");
    const reason = at(col.reason, f);
    for (const t of citesOf(reason)) {
      recs.push({
        regLine: i + 1, toolbar: at(col.toolbar, f), leaf: at(col.leaf, f), status: at(col.status, f), cubi: at(col.cubi, f),
        rel: t.rel, cited: t.cited, span: t.span, pre: t.pre, after: t.after, afterFar: t.afterFar, cands: t.cands, written: t.written, numText: t.numText, reason, shorthand: t.kind === "bare", list: t.kind === "list",
        id: "line" + (i + 1) + " " + at(col.toolbar, f) + " > " + at(col.leaf, f) + " [" + at(col.cubi, f) + "] " + t.written + (t.kind === "bare" ? " (shorthand of " + t.rel + ")" : "") + (t.kind === "list" ? " (list number " + t.numText + ")" : ""),
      });
    }
  }
  return recs;
}

const rows = readFileSync(regPath, "latin1").split(/\r?\n/);

// --- planted falsifications ---------------------------------------------------------
// Both mutants rewrite one coordinate of a real row in memory and classify the result, so the same code path that
// produces the census numbers is what the control exercises. MUTANT_STALE moves a coordinate to a line that holds
// none of the row's anchors while at least one anchor exists elsewhere in that file (the drift signature).
// MUTANT_OK moves a coordinate onto a line that does hold an anchor. A classifier that always says OK, or always
// says STALE, fails one of the two.
function selftest() {
  const base = recordsFrom(rows);
  const candidatesFor = base.filter((r) => { const p = resolveCoord(r); return p.length === 1 && linesOf(p[0]) && r.cands.length; });
  if (candidatesFor.length < 5) { console.log("SELFTEST-RED: only " + candidatesFor.length + " coordinates are classifiable, the mutants have nothing to work with"); return 1; }
  let fired = 0, tried = 0;
  for (const seed of candidatesFor) {
    const paths = resolveCoord(seed);
    const lines = linesOf(paths[0]);
    const anchorLines = [];
    for (let j = 0; j < lines.length && anchorLines.length < 200; j++) if (seed.cands.some((c) => lines[j].includes(c))) anchorLines.push(j + 1);
    if (!anchorLines.length) continue;
    let cold = 0;
    for (let j = 1; j < lines.length && !cold; j++) {
      if (Math.abs(j - anchorLines[0]) <= 6) continue;
      if (!seed.cands.some((c) => lines[j - 1].includes(c))) cold = j;
    }
    if (!cold) continue;
    tried++;
    const stale = classify({ ...seed, rel: paths[0], cited: cold, span: [cold] });
    const ok = classify({ ...seed, rel: paths[0], cited: anchorLines[0], span: [anchorLines[0]] });
    if (stale.tag === "STALE" && ok.tag === "OK") { fired++; continue; }
    console.log("SELFTEST leg " + paths[0] + " cold=" + cold + " warm=" + anchorLines[0] + " -> mutant_stale=" + stale.tag + " mutant_ok=" + ok.tag);
  }
  // A third mutant: a path that is not in the tree must read NOPATH, never silently OK.
  const ghost = classify({ ...candidatesFor[0], rel: "apps/web/src/definitely-not-a-real-file-9f2.ts", span: [candidatesFor[0].cited] });
  // A fourth mutant: the HISTORIC reading must depend on the prose, not on the line. Same coordinate, with and
  // without the "at <sha>" pin - without it the classifier has to keep checking the tree.
  const pinSeed = candidatesFor[0];
  const pinned = classify({ ...pinSeed, pre: pinSeed.pre, after: " at 27d78bd7a and removed later" });
  const unpinned = classify({ ...pinSeed, pre: "which opens the window (", after: ") and the rail row" });
  // A fifth mutant: a corpus citation whose line exists in only one corpus must resolve, and the same line number
  // beyond every corpus must read NOPATH rather than pick a book anyway.
  const corpusHits = indexFor("pages.txt");
  const longest = Math.max(...corpusHits.map((p) => (linesOf(p) || []).length));
  const big = classify({ ...pinSeed, rel: "pages.txt", span: [longest - 5], cited: longest - 5, pre: "engineering ", after: "", cands: ["p"] });
  const over = classify({ ...pinSeed, rel: "pages.txt", span: [longest + 90000], cited: longest + 90000, pre: "pages ", after: "", cands: ["p"] });
  // A sixth mutant pair: the trailing-annotation pass must be able to discriminate. A rare identifier is planted as
  // the annotation on a line that holds it (ANN_OK) and on a cold line (ANN_ELSEWHERE); a common prose noun, which is
  // what "the record" is, must be dropped rather than credit whatever line it lands on (ANN_NONE). Without these the
  // annotation column would be able to say ANN_OK for everything, which is the same vacuity as matching by
  // construction, only on the far side of the citation.
  let ann = { ok: "no-seed", cold: "no-seed", prose: "no-seed" };
  {
    const seed = candidatesFor[0];
    const sp = resolveCoord(seed);
    const ls = sp.length === 1 ? linesOf(sp[0]) : null;
    if (ls) {
      const occ = new Map();
      for (let j = 0; j < ls.length; j++) for (const t of ls[j].match(/[A-Za-z_][A-Za-z0-9_]{5,}/g) || []) {
        if (!/_/.test(t) && !/[a-z][A-Z]/.test(t)) continue;
        occ.set(t, (occ.get(t) || 0) + 1);
      }
      const rare = [...occ].filter(([t, n]) => n === 1 && !seed.cands.some((c) => t.includes(c) || c.includes(t))).map(([t]) => t)[0];
      const common = [...occ].filter(([t, n]) => n > ANN_MAX_OCC).map(([t]) => t)[0];
      if (rare) {
        const at = ls.findIndex((l) => l.includes(rare)) + 1;
        let cold = 0;
        for (let j = 1; j < ls.length && !cold; j++) if (Math.abs(j - at) > 6 && !ls[j - 1].includes(rare)) cold = j;
        ann.ok = annotationOf({ ...seed, rel: sp[0], cited: at, span: [at], after: " " + rare, afterFar: " " + rare + ", and the rail row" }).tag + "(" + rare + "@" + at + ")";
        ann.cold = cold ? annotationOf({ ...seed, rel: sp[0], cited: cold, span: [cold], after: " " + rare, afterFar: " " + rare }).tag : "no-cold-line";
        if (common) ann.prose = annotationOf({ ...seed, rel: sp[0], cited: cold || at, span: [cold || at], after: " " + common, afterFar: " " + common }).tag + "(" + common + ")";
      }
    }
  }
  if (ann.ok.indexOf("ANN_OK") !== 0) { console.log("SELFTEST-RED: the annotation pass did not credit a rare identifier sitting on the cited line (" + ann.ok + ")"); return 1; }
  if (ann.cold !== "ANN_ELSEWHERE") { console.log("SELFTEST-RED: the annotation pass called a cold line " + ann.cold + ", so it cannot detect drift either"); return 1; }
  if (ann.prose.indexOf("ANN_NONE") !== 0 && ann.prose !== "no-seed") {
    console.log("SELFTEST-RED: a common prose noun was trusted as an anchor (" + ann.prose + ") - the distinctiveness rule is not holding"); return 1;
  }
  console.log("SELFTEST annotation controls: rare_identifier_on_line=" + ann.ok + " rare_identifier_on_cold_line=" + ann.cold + " over_common_identifier=" + ann.prose);
  // A seventh mutant pair: the comma-list leg. The register cites several lines of one file as a single token
  // ("administration_api.py:58,548"); a scanner that reads only the first number makes every later number invisible,
  // which is precisely the drift this census exists to find. So: take a real list coordinate, rebuild the same row
  // with one listed number moved beyond the end of its file, and require that the census (a) still sees that number
  // as its own coordinate and (b) refuses it, while the untouched row does not refuse it. If the leg were vacuous -
  // numbers never collected, or always collected and always OK - one of the two readings fails.
  let listCtl = { seed: "no-list-coordinate" };
  {
    const hdr = rows[0].split("\t");
    const rc = ["reason", "audit_evidence", "evidence"].map((n) => hdr.indexOf(n)).find((i) => i >= 0);
    const seed = base.find((r) => r.list && rc >= 0 && resolveCoord(r).length === 1 && linesOf(resolveCoord(r)[0]));
    if (seed) {
      const f = resolveCoord(seed)[0];
      const bad = (linesOf(f) || []).length + 4242;
      const badTok = seed.written.slice(0, seed.written.lastIndexOf(seed.numText)) + bad;
      const src = rows[seed.regLine - 1].split("\t");
      if (src[rc] && src[rc].includes(seed.written)) {
        const mk = (cell) => { const c = src.slice(); c[rc] = cell; return recordsFrom([hdr.join("\t"), c.join("\t")]).map((r) => ({ r, v: classify(r) })); };
        const mutated = mk(src[rc].replace(seed.written, badTok));
        const plain = mk(src[rc]);
        const hit = mutated.find((x) => x.r.cited === bad);
        const twin = plain.find((x) => x.r.written === seed.written && x.r.cited === seed.cited) || plain.find((x) => x.r.written === seed.written);
        listCtl = {
          seed: seed.written + " file=" + f,
          mutant: hit ? hit.v.tag + "/" + (/beyond end of file/.test(hit.v.detail) ? "beyond-eof" : "other") : "number-not-scanned",
          real: twin ? twin.v.tag + "/" + (/beyond end of file/.test(twin.v.detail) ? "beyond-eof" : "other") : "missing",
        };
      }
    }
  }
  console.log("SELFTEST comma-list leg: " + JSON.stringify(listCtl));
  if (listCtl.seed !== "no-list-coordinate") {
    if (listCtl.mutant === "number-not-scanned") { console.log("SELFTEST-RED: a listed line number was not collected as a coordinate"); return 1; }
    if (!/beyond-eof/.test(listCtl.mutant) || ["OK", "NEAR"].includes(listCtl.mutant.split("/")[0])) {
      console.log("SELFTEST-RED: a line number beyond the end of its file read " + listCtl.mutant + ", so the list leg cannot refuse drift"); return 1;
    }
    if (/beyond-eof/.test(listCtl.real)) { console.log("SELFTEST-RED: the untouched row also read beyond-end, so the mutant proves nothing"); return 1; }
  }
  console.log("SELFTEST mutants=" + tried + " discriminating=" + fired + " ghost_path=" + ghost.tag + " pinned=" + pinned.tag +
    " unpinned=" + unpinned.tag + " corpora=" + corpusHits.length + " size_rule=" + big.tag + " beyond_all=" + over.tag);
  if (tried < 3 || fired < 3) { console.log("SELFTEST-RED: fewer than 3 planted falsifications discriminated"); return 1; }
  if (ghost.tag !== "NOPATH") { console.log("SELFTEST-RED: a nonexistent path did not read NOPATH"); return 1; }
  if (pinned.tag !== "HISTORIC") { console.log("SELFTEST-RED: an 'at <sha>' commit pin did not read HISTORIC"); return 1; }
  if (unpinned.tag === "HISTORIC") { console.log("SELFTEST-RED: the HISTORIC rule fires without the pin, so real drift would hide in it"); return 1; }
  if (!["OK", "NEAR", "STALE", "ABSENT"].includes(big.tag)) { console.log("SELFTEST-RED: a unique-by-size corpus cite did not resolve to one file"); return 1; }
  if (over.tag !== "AMBIGUOUS" && over.tag !== "NOPATH") { console.log("SELFTEST-RED: a line beyond every corpus still resolved somewhere"); return 1; }
  console.log("SELFTEST ok (planted stale->STALE, planted ok->OK, planted ghost path->NOPATH, planted pin->HISTORIC, unpinned->" + unpinned.tag + ", size rule->" + big.tag + ", " + fired + "/" + tried + " coordinate pairs discriminated)");
  return 0;
}

if (flags.has("--selftest")) process.exit(selftest());

const stRed = selftest();
if (stRed) process.exit(1);

const recs = recordsFrom(rows);
const tally = {}, buckets = {}, annTally = {};
for (const r of recs) {
  const v = classify(r); r.tag = v.tag; r.detail = v.detail; tally[v.tag] = (tally[v.tag] || 0) + 1; (buckets[v.tag] = buckets[v.tag] || []).push(r);
  const a = annotationOf(r); r.ann = a.tag; r.annTok = a.tok; r.annList = a.list || []; annTally[a.tag] = (annTally[a.tag] || 0) + 1;
}
const TAGS = ["OK", "NEAR", "STALE", "ABSENT", "NOPATH", "AMBIGUOUS", "HISTORIC", "NOCAND"];
console.log("CENSUS root=" + repoRoot + " register=" + REG_REL + " rows=" + (rows.filter((x) => x.trim()).length - 1) +
  " coordinates=" + recs.length + " shorthand=" + recs.filter((r) => r.shorthand).length + " list_numbers=" + recs.filter((r) => r.list).length + " " +
  TAGS.map((t) => t + "=" + (tally[t] || 0)).join(" ") + " files_read=" + fileCache.size + " index_names=" + fileIndex.size);
for (const tag of ["STALE", "ABSENT", "NOPATH", "AMBIGUOUS", "NOCAND", "HISTORIC", "NEAR", "OK"]) {
  const list = buckets[tag] || [];
  if (!list.length) continue;
  console.log("--- " + tag + " (" + list.length + ") ---");
  for (const r of list) console.log(r.id + " :: " + r.detail + " cands=" + r.cands.length + " ann=" + r.ann + (r.annTok ? "(" + r.annTok + ")" : ""));
}
// Report-only cross-check: how the trailing-annotation anchor reads for the same coordinate. Coordinates classified
// OK/NEAR by the prose before the cite and ANN_ELSEWHERE/ANN_ABSENT by the annotation are the interesting ones - they
// mean the row's own claim is not on the line it cites.
console.log("ANNOTATION " + ["ANN_OK", "ANN_NEAR", "ANN_ELSEWHERE", "ANN_ABSENT", "ANN_NONE", "ANN_NA"].map((t) => t + "=" + (annTally[t] || 0)).join(" ") +
  " agree=" + recs.filter((r) => (["OK", "NEAR"].includes(r.tag) && ["ANN_OK", "ANN_NEAR"].includes(r.ann)) || (["STALE", "ABSENT", "NOCAND"].includes(r.tag) && ["ANN_ELSEWHERE", "ANN_ABSENT"].includes(r.ann))).length +
  " conflict=" + recs.filter((r) => ["OK", "NEAR"].includes(r.tag) && ["ANN_ELSEWHERE", "ANN_ABSENT"].includes(r.ann)).length);
// --dump=<path>: the same records, one line per coordinate, with the candidate lines the classifier already found.
// The path is resolved against the current directory, not the repo, so evidence stays out of the worktree. A repair
// author reads this instead of re-grepping the tree; the decisions it produces are then re-measured by the repair
// instrument - the dump proposes, it never decides.
//
// Which harvested tokens are code symbols rather than prose? The annotation pass is deliberately generous (kebab and
// dotted forms count as "not prose") because that is right for spotting an anchor and wrong for declaring "this line
// holds no such thing": "server-side" and "percent-complete" are English, and "p6_wbs_master_api" is a module the
// sentence names, not a symbol it expects on a line. A repair round must never move a coordinate because a hyphenated
// word is missing from a source file, so the dump carries the strict subset in its own column and the consumer decides
// which one it is reasoning with.
function credibleSymbols(list, prose, rel) {
  const kept = [], dropped = [];
  const parts = new Set(String(rel || "").split("/"));
  for (const raw of list || []) {
    const t = String(raw).trim();
    if (!/^[A-Za-z_][A-Za-z0-9_]{4,}$/.test(t)) { dropped.push(t); continue; }
    const shape = /_/.test(t) || /([a-z])([A-Z])/.test(t) || /^[A-Z][A-Z0-9_]+$/.test(t);
    if (!shape) { dropped.push(t); continue; }
    if (prose && (prose.includes(t + ".py") || prose.includes(t + ".ts") || prose.includes(t + ".tsx"))) { dropped.push(t); continue; }
    if (parts.has(t)) { dropped.push(t); continue; }
    kept.push(t);
  }
  return { kept, dropped };
}
{
  // The filter has to discriminate: a real constant survives, while an English kebab word, a module the prose names,
  // a path component and an ordinary noun are all dropped. Without this the column would silently be "everything".
  const prose = "p6_wbs_master_api.py carries no depth guard, per-bucket and the record";
  const cs = credibleSymbols(["MAX_CATEGORY_DEPTH", "server-side", "p6_wbs_master_api", "construction_pm", "dialog"], prose, "src/construction_pm/p6_obs_repository.py");
  const csOk = cs.kept.join(",") === "MAX_CATEGORY_DEPTH" && cs.dropped.length === 4;
  console.log("SELFTEST credible_symbols=" + (csOk ? "ok kept=" + cs.kept.join(",") : "RED kept=" + cs.kept.join(",") + " dropped=" + cs.dropped.join(",")));
  if (!csOk) process.exit(1);
}
const dumpRel = (argv.find((a) => a.startsWith("--dump=")) || "").split("=")[1];
if (dumpRel) {
  const out = ["reg_line\twritten\tnum\tfile\tkind\ttag\tann\tann_token\tann_lines\tanchor_lines\tcands\tannotation_text\tann_sym\tann_sym_lines"];
  for (const r of recs) {
    const p = resolveCoord(r); const f = p.length === 1 ? p[0] : "";
    const L = f ? linesOf(f) : null;
    const at = (toks) => { const s = new Set(); if (L) for (const c of toks) for (let j = 0; j < L.length; j++) if (L[j].includes(c)) s.add(j + 1); return [...s].slice(0, 12).join(","); };
    const annToks = (r.annList || []).slice(0, 6);
    const cred = credibleSymbols(r.annList || [], (r.after || "") + " " + (r.afterFar || ""), f);
    out.push([r.regLine, r.written || "", r.numText || "", f, r.shorthand ? "shorthand" : r.list ? "list" : "path", r.tag, r.ann, annToks.join(","), at(annToks), at(r.cands), r.cands.length, ((r.after || "") + (r.afterFar || "")).replace(/\t/g, " ").trim(), cred.kept.slice(0, 6).join(","), at(cred.kept)].join("\t"));
  }
  writeFileSync(path.resolve(dumpRel), out.join("\n") + "\n", "latin1");
  console.log("DUMP wrote " + (out.length - 1) + " coordinate records to " + dumpRel);
}
const drift = (tally.STALE || 0) + (tally.ABSENT || 0) + (tally.NOPATH || 0) + (tally.AMBIGUOUS || 0);
const okShare = (tally.OK || 0) / Math.max(1, recs.length);
console.log("SUMMARY drift_coordinates=" + drift + " ok=" + (tally.OK || 0) + " near=" + (tally.NEAR || 0) +
  " historic=" + (tally.HISTORIC || 0) + " nocand=" + (tally.NOCAND || 0) + " ok_share=" + okShare.toFixed(2) + " strict=" + flags.has("--strict"));
if (okShare > 0.97) { console.log("DRIFT_CENSUS RED: nearly every coordinate reads OK, which is what matching by construction looks like"); process.exit(1); }
if (flags.has("--strict") && drift > 0) { console.log("DRIFT_CENSUS drift remains in " + drift + " coordinates"); process.exit(2); }
console.log("DRIFT_CENSUS ok (self-test fired, coordinates classified)");
process.exit(0);
