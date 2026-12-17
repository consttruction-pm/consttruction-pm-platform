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
import { readFileSync, existsSync, readdirSync, statSync } from "node:fs";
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

const COORD = /([A-Za-z0-9_./-]+\.(?:ts|tsx|js|mjs|py|txt|json)):(\d{1,6}(?:\s*[-–]\s*\d{1,6})?)/g;
// A shorthand continuation cite: a colon-led number that is not attached to a path. Attributed to the file the
// sentence already named, which is what the register's own prose means by "rail row :1665".
const SHORTHAND = /[\s(]:(\d{1,6})(?:\s*[-–]\s*(\d{1,6}))?(?![\d.:-])/g;
const SEARCH_DIRS = ["apps/web/src", "apps/web/e2e", "apps/web", "src/construction_pm/http", "src/construction_pm", "docs/reference/help", "docs/qa/tools/v26-help-parity-audit"];
// A citation is HISTORIC when the prose presents it as a value that used to be true: either the sentence right
// before it says so, or a commit id right after it pins it to another head.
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
  if (!rec.cands.length) return { tag: "NOCAND", detail: paths[0] };
  const last = Math.max(...rec.span);
  if (rec.cited > lines.length) return { tag: "STALE", detail: paths[0] + " cited line beyond end of file (" + lines.length + " lines)" };
  const onSpan = (lo, hi) => rec.cands.filter((c) => { for (let i = lo; i <= hi; i++) if ((lines[i - 1] || "").includes(c)) return true; return false; });
  const hit = onSpan(rec.cited, Math.min(lines.length, last));
  if (hit.length) return { tag: "OK", detail: paths[0] + " hit=" + JSON.stringify(hit[0]).slice(0, 70) };
  for (let d = 1; d <= 4; d++) { const h = onSpan(Math.max(1, rec.cited - d), Math.min(lines.length, last + d)); if (h.length) return { tag: "NEAR", detail: paths[0] + " offset=" + d + " hit=" + JSON.stringify(h[0]).slice(0, 60) }; }
  const elsewhere = [];
  for (let j = 0; j < lines.length; j++) if (rec.cands.some((c) => lines[j].includes(c))) elsewhere.push(j + 1);
  if (elsewhere.length) return { tag: "STALE", detail: paths[0] + " anchor_lines=" + elsewhere.slice(0, 8).join(",") + (elsewhere.length > 8 ? "+…" : "") + " n=" + elsewhere.length };
  return { tag: "ABSENT", detail: paths[0] + " cands=" + rec.cands.length + " [" + rec.cands.slice(0, 3).join(",").slice(0, 90) + "]" };
}

// Every coordinate a row writes, in the order it writes it, with shorthand continuations attributed to the file the
// sentence already named.
function citesOf(reason) {
  const toks = [];
  let m;
  COORD.lastIndex = 0;
  while ((m = COORD.exec(reason))) toks.push({ at: m.index, end: m.index + m[0].length, kind: "path", rel: m[1], span: m[2].match(/\d+/g).map(Number) });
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
    t.cands = anchorCandidates(reason.slice(Math.max(0, t.at - 260), t.at));
    t.written = reason.slice(t.at, t.end).trim();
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
        rel: t.rel, cited: t.cited, span: t.span, pre: t.pre, after: t.after, cands: t.cands, reason, shorthand: t.kind === "bare",
        id: "line" + (i + 1) + " " + at(col.toolbar, f) + " > " + at(col.leaf, f) + " [" + at(col.cubi, f) + "] " + t.written + (t.kind === "bare" ? " (shorthand of " + t.rel + ")" : ""),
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
const tally = {}, buckets = {};
for (const r of recs) { const v = classify(r); r.tag = v.tag; r.detail = v.detail; tally[v.tag] = (tally[v.tag] || 0) + 1; (buckets[v.tag] = buckets[v.tag] || []).push(r); }
const TAGS = ["OK", "NEAR", "STALE", "ABSENT", "NOPATH", "AMBIGUOUS", "HISTORIC", "NOCAND"];
console.log("CENSUS root=" + repoRoot + " register=" + REG_REL + " rows=" + (rows.filter((x) => x.trim()).length - 1) +
  " coordinates=" + recs.length + " shorthand=" + recs.filter((r) => r.shorthand).length + " " +
  TAGS.map((t) => t + "=" + (tally[t] || 0)).join(" ") + " files_read=" + fileCache.size + " index_names=" + fileIndex.size);
for (const tag of ["STALE", "ABSENT", "NOPATH", "AMBIGUOUS", "NOCAND", "HISTORIC", "NEAR", "OK"]) {
  const list = buckets[tag] || [];
  if (!list.length) continue;
  console.log("--- " + tag + " (" + list.length + ") ---");
  for (const r of list) console.log(r.id + " :: " + r.detail + " cands=" + r.cands.length);
}
const drift = (tally.STALE || 0) + (tally.ABSENT || 0) + (tally.NOPATH || 0) + (tally.AMBIGUOUS || 0);
const okShare = (tally.OK || 0) / Math.max(1, recs.length);
console.log("SUMMARY drift_coordinates=" + drift + " ok=" + (tally.OK || 0) + " near=" + (tally.NEAR || 0) +
  " historic=" + (tally.HISTORIC || 0) + " nocand=" + (tally.NOCAND || 0) + " ok_share=" + okShare.toFixed(2) + " strict=" + flags.has("--strict"));
if (okShare > 0.97) { console.log("DRIFT_CENSUS RED: nearly every coordinate reads OK, which is what matching by construction looks like"); process.exit(1); }
if (flags.has("--strict") && drift > 0) { console.log("DRIFT_CENSUS drift remains in " + drift + " coordinates"); process.exit(2); }
console.log("DRIFT_CENSUS ok (self-test fired, coordinates classified)");
process.exit(0);
