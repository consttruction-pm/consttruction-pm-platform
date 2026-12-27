#!/usr/bin/env node
/**
 * PUB-001e - resolve every Help line citation inside the shipped source against the LF-numbered corpora.
 *
 * HS-018's `register-evidence-resolve.mjs` judges the register's citations, and only the register's. The same class of
 * citation lives in `src/`, in comments and docstrings, where nothing judged it: measured on the landed tree by this
 * tool, 64 carriers across 38 files hold 140 `pages.txt:N` citations. Three shapes carry them - a docstring, a `#`
 * run, and a citation the product ships as a string constant (`p6_expense_cost.py:54-58`), which is the one a
 * comment-only scan is blind to and the one a reader most often repeats verbatim. The only reason two of the
 * citations were ever found is that PUB-001c
 * happened to re-read the reports ones by hand
 * (`docs/workspace/evidence/line3-pub001c-reports-tab-2026-12-26/witness.md`). The cause is mechanical: `pages.txt`
 * carries 815 form feeds, Python's `str.splitlines()` counts each as a line break and `grep -n` does not, so a number
 * taken that way sits two lines early - and a number invented in the same session can sit twelve hundred lines away,
 * in another chapter, which is what PUB-001's module docstring did.
 *
 * Six rules, each decidable from the tree:
 *   cite-reversed / cite-out-of-range      - the number is not a line of the book it names.
 *   cite-lands-on-a-blank-line             - every line the range names is empty (`:16700-16701`), so the citation
 *       cannot be read at all. A range that merely *opens* on the blank line a PDF-to-text pass leaves between a
 *       heading and its body (`:23466-23475`) is honest and passes.
 *   cite-page-claim-wrong / -unqualified   - the carrier states a printed page; the footer block that contains the
 *       cited lines says otherwise. When exactly one other book satisfies the claim, the finding names that book,
 *       because the fix is to qualify the citation rather than to move the number.
 *   cite-quote-absent                      - the carrier quotes Help next to the number; the quoted text is not in
 *       the cited block. An elided quote ("Click Approve ... or Reject") is judged segment by segment, a long quote by
 *       its head and tail so that re-flowed lines still pass, and a carrier that cites several ranges is judged as
 *       their union, because one sentence legitimately spans two procedures.
 *
 * Attribution comes before judgment, and both directions occur: `… (:14030-14032)` puts the citation after its
 * sentence, `printed p.13 of 79 (engineering-v26 pages.txt:39727-39736)` puts the page claim before its number. So a
 * quote or a claim attaches to the citations within 90 characters of it *measured as the text between the two tokens*
 * - a 200-character quotation still reaches the citation written after it - and a claim attaches only to the nearest.
 * A gap that contains a sentence break ends the attribution: `to summarize: "CUBI replaces the P6 EPS classification
 * with a Business Domain…"` quotes our own prose, which happens to sit 42 characters after a Help citation, and
 * judging it against that citation would report a defect that is not there.
 *
 * Quotation pairing is done left-to-right with delimiter tests rather than by regex, because the source also uses
 * double quotes for emphasis and for identifiers: pairing `a "x" and "y" b` as (" and ) would report our own prose as
 * a bad Help citation. A quote that is verbatim one of the cited book's heading lines is read as a title - a chapter,
 * tab or control name, which carriers quote while citing the procedure under it - and is judged as existing in that
 * book at or before the cited range; anything else is read as a passage and must fall inside the range plus ten lines.
 * `Delete Projects option - Determines whether the profile will enable users to delete, cut, and paste projects within
 * the EPS node` is Help's heading at :26363 and its description at :26364-26365 joined by the carrier, so a spaced
 * dash separates segments exactly as an ellipsis does.
 *
 * A citation with neither a quote nor a printed page cannot be verified from the tree. That is coverage, not
 * correctness, so the tool ratchets it exactly like HS-018 did: the unanchored set is pinned by identity in
 * `src-citation-anchors.json`, and the class may shrink only by anchoring a citation and re-pinning the baseline.
 * The identity is the citation (`file:book:cited-line`), not the carrier's line number, because an unrelated edit
 * above a carrier moves the address and nothing else. The class is a multiset: a citation two carriers repeat pins
 * twice, and losing one of the two repeats is a shrink the ratchet sees.
 *
 * Paths resolve from where this file sits, so it runs on any host (`tests/test_qa_tools_host_paths.py`).
 *
 * Modes:
 *   (default)                                            judge the landed src/ tree
 *   --src=<dir> --help-root=<dir> --baseline=<json>      judge a planted fixture (the refusal tests)
 *   --json=<out>                                         also dump the classification
 *   --pin-baseline=<out>                                 write the current unanchored set and exit
 *
 * Exit: 0 = every citation passes and the ratchet holds; 1 = a finding or a moved baseline; 2 = bad input.
 */

import { execFileSync } from "node:child_process";
import { readFileSync, writeFileSync, existsSync, readdirSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const REPO = resolve(HERE, "..", "..", "..", "..");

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

const SRC = resolve(arg("src", join(REPO, "src")));
const HELP_ROOT = resolve(arg("help-root", join(REPO, "docs/reference/help")));
const BASELINE = resolve(arg("baseline", join(HERE, "src-citation-anchors.json")));
const EXTENSIONS = [".py", ".ts", ".tsx", ".mjs", ".sql", ".md"];

/** The books are whatever corpora are parked under the help root - no book name is hardcoded into the grammar. */
function corpora() {
  const map = new Map();
  if (!existsSync(HELP_ROOT)) die(2, `no help root at ${HELP_ROOT}`);
  for (const entry of readdirSync(HELP_ROOT)) {
    const file = join(HELP_ROOT, entry, "pages.txt");
    if (!/-v26$/.test(entry) || !existsSync(file)) continue;
    const body = readFileSync(file, "utf8").split("\n");
    // A file that ends in a newline splits into one phantom line past its last text. Dropping it is what makes
    // the out-of-range message ("which has N lines") state the last number a citation may legally name.
    if (body.at(-1) === "") body.pop();
    const footers = [];
    body.forEach((text, i) => {
      const m = /Page\s+(\d+)\s+of\s+(\d+)/.exec(text);
      if (m) footers.push({ line: i + 1, page: Number(m[1]), total: Number(m[2]) });
    });
    map.set(entry, { dir: entry, key: entry.replace(/-v26$/, ""), body, footers });
  }
  if (map.size === 0) die(2, `no pages.txt corpus under ${HELP_ROOT}`);
  return map;
}

const BOOKS = corpora();
const ENGINEERING = BOOKS.get("engineering-v26") ?? [...BOOKS.values()][0];

/** Which book a prose token names: "engineering", "G57529-01 user-guide", "reporting guide". */
function bookNamed(text) {
  const hay = (text || "").toLowerCase().replace(/[-_]/g, " ");
  let best = null;
  for (const book of BOOKS.values()) {
    const words = book.key.replace(/-/g, " ").replace(/\bhelp\b/g, "").trim();
    if (!words || !hay.includes(words)) continue;
    if (!best || words.length > best.words.length) best = { book, words };
  }
  return best ? best.book : null;
}

/** The printed-page block containing `line`: content runs from the previous footer to this one. */
function blockOf(book, line) {
  let prev = 0;
  for (const footer of book.footers) {
    if (line <= footer.line) return { start: prev + 1, end: footer.line, ...footer };
    prev = footer.line;
  }
  return null;
}

/**
 * Comparison form. Whitespace collapses because the corpus re-flows a sentence across lines, and the four quote
 * glyphs fold because a carrier that quotes a sentence containing Help's `"scheme,"` has to write it with single
 * quotes inside its own double quotes - `project_website.py:7`. Glyph choice is not a wrong citation; absent words are.
 */
const norm = (s) => (s || "").replace(/\s+/g, " ").replace(/["'‘’“”]/g, "'").trim().toLowerCase();

/**
 * A citation as the source writes it. `pages.txt:N` is the explicit form; `pages.txt:2077, 2920-2926, 4779-4783` is one
 * citation with several targets; a bare `:N` continues the nearest anchor in the same comment block, which is how both
 * `pages.txt:2179-2181, :5855-5882` and `Help printed p.3 of 5, procedure steps 3-6 (:22860-22866)` are written.
 */
const ANCHOR = /(?:(?<book>[\w-]+-v26)\/)?pages\.txt:(?<list>\d{3,6}(?:\s*[-\u2013]\s*\d{3,6})?(?:\s*,\s*\d{3,6}(?:\s*[-\u2013]\s*\d{3,6})?)*)/gi;
const RANGE = /(\d{3,6})(?:\s*[-\u2013]\s*(\d{3,6}))?/g;
const BARE = /(?<![A-Za-z0-9.\-_]):(\d{3,6})(?:\s*[-\u2013]\s*(\d{3,6}))?/g;
const CLAIM = /printed\s+p\.?\s*(\d+)\s+of\s+(\d+)|[Pp]age\s+(\d+)\s+of\s+(\d+)/g;
const BREAK = /[.!?:]\s+[A-Z]/;
const NOT_HELP = /pages\.txt|\.py\b|\.ts\b|\.mjs\b|\/|\d{6,}|github|http/i;
const OPENED_BY = /^[\s([{,:—–-]*$/;
const CLOSED_BY = /^[\s).,;:!?"'’—–-]*$/;

/**
 * Quoted spans, paired left-to-right. A candidate is a quotation only if it opens with a letter or digit, is not
 * immediately glued to another quote, and is at least a phrase: that is what separates Help's words from
 * `the *tally*, and Help defines` or `"Current Budget" - "Original budget…"`.
 */
function quotes(blob) {
  const out = [];
  let i = 0;
  while (i < blob.length) {
    const open = blob.indexOf('"', i);
    if (open === -1) break;
    const close = blob.indexOf('"', open + 1);
    if (close === -1) break;
    const text = blob.slice(open + 1, close);
    const before = open === 0 ? " " : blob[open - 1];
    const after = close === blob.length - 1 ? " " : blob[close + 1];
    const ok =
      text.length >= 18 &&
      /^[A-Za-z0-9]/.test(text) &&
      !NOT_HELP.test(text) &&
      text.trim().split(/\s+/).length >= 4 &&
      OPENED_BY.test(before) &&
      CLOSED_BY.test(after);
    if (ok) {
      out.push({ text, at: open, atEnd: close + 1 });
      i = close + 1;
      continue;
    }
    i = open + 1;
  }
  return out;
}

/**
 * Which lines a quote covers, so re-flow, ellipsis and a carrier's own joining do not read as a wrong citation.
 * `Click Approve ... or Reject` is two segments by the ellipsis; `Delete Projects option - Determines whether…`
 * is two segments because a carrier names Help's heading and its description in one quoted string, and the corpus
 * prints them on the two lines :26363 and :26364.
 */
function segmentHits(quote, window) {
  for (const seg of quote.split(/\s*(?:\.{3}|…|\s[-–—]\s)\s*/)) {
    const s = norm(seg);
    if (s.length < 12) continue;
    if (!window.includes(s.slice(0, 60)) || !window.includes(s.slice(-60))) return false;
  }
  return true;
}

const headings = new Map();

/** Normalised heading lines of a book, and the first line each one sits on. Help prints these flush left. */
function headingLines(book) {
  let map = headings.get(book.key);
  if (!map) {
    map = new Map();
    book.body.forEach((text, i) => {
      const n = norm(text);
      if (n.length >= 12 && !map.has(n)) map.set(n, i + 1);
    });
    headings.set(book.key, map);
  }
  return map;
}

/**
 * Which lines of a file are comment or docstring context. A gate that scanned code lines as citations would judge
 * `dict[1:23198]` a Help anchor; a gate that scanned only `#` lines would miss the class this unit exists for, since
 * PUB-001's five stale numbers sat in a Python module docstring.
 *
 * A citation written after code on the same line (`return x  # pages.txt:999`) is deliberately outside the scan.
 * Measured 2026-12-26, all 43 lines in `src/` that both begin with code and mention `pages.txt` are continuation
 * lines of a docstring the fence state already covers, so nothing is lost - and `tests/test_src_citation_coverage.py`
 * refuses the day a citing line falls outside a judged block, which is when this sentence would become a hole.
 */
/** The triple-quote on a Python line, and whether the same line closes it. */
function fenceOn(text) {
  for (const fence of ['"""', "'''"]) {
    const at = text.indexOf(fence);
    if (at !== -1) return { fence, at, closes: text.slice(at + 3).includes(fence) };
  }
  return null;
}

function commentFlags(lines, ext) {
  const flags = new Array(lines.length).fill(false);
  if (ext === ".md") return flags.map(() => true);
  let open = null;
  for (let i = 0; i < lines.length; i += 1) {
    const trimmed = lines[i].trim();
    if (open) {
      flags[i] = true;
      if (trimmed.includes(open)) open = null;
      continue;
    }
    const fence = ext === ".py" ? fenceOn(trimmed) : null;
    const marker =
      trimmed.startsWith("#") ||
      trimmed.startsWith("//") ||
      trimmed.startsWith("--") ||
      trimmed.startsWith("*") ||
      trimmed.startsWith("/*") ||
      (fence !== null && fence.at === 0);
    if (!marker && fence === null) continue;
    if (marker) flags[i] = true;
    if (trimmed.startsWith("/*") && !trimmed.includes("*/")) {
      open = "*/";
      continue;
    }
    /* A triple quote *anywhere* on the line opens prose the scan must not lose. `SQL = """` is not a carrier line
     * itself - the citation is in the body under it - but treating only a line-initial fence as an opener left the
     * machine out of phase for the rest of the file, which is how `deployment/migrations.py:1687`'s
     * `pages.txt:23527-23532` stayed invisible: its docstring, two thousand lines after the last assignment string,
     * read as code. `tests/test_src_citation_coverage.py` asserts every citing line of `src/` lands in a judged
     * block, so this pairing cannot silently drift again. */
    if (fence && !fence.closes) open = fence.fence;
  }
  return flags;
}

/** Contiguous comment/prose runs, so a quote or a bare cite that wraps a line is still one carrier. */
function blocks(lines, ext) {
  const flags = commentFlags(lines, ext);
  const out = [];
  let run = null;
  lines.forEach((text, i) => {
    if (flags[i]) {
      if (run && run.end === i) {
        run.end = i + 1;
        run.lines.push(text);
      } else {
        if (run) out.push(run);
        run = { start: i, end: i + 1, lines: [text] };
      }
    } else if (run) {
      out.push(run);
      run = null;
    }
  });
  if (run) out.push(run);
  /* Citations shipped as data rather than prose: `HELP_VENDOR_CITATION = ".../pages.txt:40240-40241"`. The comment
   * scan cannot see them because they sit after an `=`, and they are the citations a reader is most likely to
   * repeat verbatim, because the product prints them. Each such line is its own carrier. */
  lines.forEach((text, i) => {
    if (flags[i] || !/["'`][^"'`]*pages\.txt:[^"'`]*["'`]/.test(text)) return;
    if (out.some((b) => b.start <= i && i < b.end)) return;
    out.push({ start: i, end: i + 1, lines: [text] });
  });
  return out.sort((a, b) => a.start - b.start);
}

const STRIP = /^\s*(?:#{1,2}|\/\/\/?|\*|--|"""|''')\s*/;

function files() {
  let tracked = [];
  try {
    const out = execFileSync("git", ["-C", SRC, "ls-files", "."], { encoding: "utf8", maxBuffer: 32 * 1024 * 1024 });
    tracked = out.split("\n").filter(Boolean).filter((f) => EXTENSIONS.some((e) => f.endsWith(e)));
  } catch {
    /* A planted fixture directory is not a git index. The walk below is the same scan without it. */
  }
  if (tracked.length > 0) return tracked.map((f) => join(SRC, f));
  if (!existsSync(SRC)) die(2, `no source tree at ${SRC}`);
  const walk = (dir) =>
    readdirSync(dir, { withFileTypes: true }).flatMap((e) =>
      e.isDirectory()
        ? walk(join(dir, e.name))
        : EXTENSIONS.some((x) => e.name.endsWith(x))
          ? [join(dir, e.name)]
          : [],
    );
  return walk(SRC);
}

/** Advice, not a judgment: the nearest non-empty line to a blank citation, so the repair is one grep away. */
function nearestText(body, line) {
  for (let d = 1; d <= 8; d += 1) {
    for (const cand of [line - d, line + d]) {
      if (cand >= 1 && cand <= body.length && body[cand - 1].trim() !== "") return cand;
    }
  }
  return line;
}

const cites = [];
const quoteClaims = [];
const judged = [];
let carriers = 0;

for (const path of files()) {
  const rel = path.slice(SRC.length + 1).replace(/\\/g, "/");
  const ext = rel.slice(rel.lastIndexOf("."));
  const lines = readFileSync(path, "utf8").replace(/\r\n/g, "\n").split("\n");
  for (const block of blocks(lines, ext)) {
    const blob = block.lines.map((t) => t.replace(STRIP, "")).join(" ");
    if (!/pages\.txt:/i.test(blob)) continue;
    carriers += 1;
    judged.push({ file: rel, start: block.start + 1, end: block.end });
    const parsed = [];
    for (const m of blob.matchAll(ANCHOR)) {
      const named = m.groups.book ? BOOKS.get(m.groups.book.toLowerCase()) : bookNamed(blob.slice(Math.max(0, m.index - 45), m.index));
      const listAt = m.index + m[0].indexOf(m.groups.list);
      for (const part of m.groups.list.matchAll(RANGE)) {
        parsed.push({
          book: named ?? ENGINEERING,
          qualified: Boolean(named) || Boolean(m.groups.book),
          start: Number(part[1]),
          end: Number(part[2] ?? part[1]),
          at: listAt + part.index,
          atEnd: listAt + part.index + part[0].length,
          written: part[0],
        });
      }
    }
    for (const m of blob.matchAll(BARE)) {
      if (parsed.some((p) => p.start === Number(m[1]))) continue;
      const named = bookNamed(blob.slice(Math.max(0, m.index - 45), m.index));
      parsed.push({
        book: named ?? ENGINEERING,
        qualified: Boolean(named),
        start: Number(m[1]),
        end: Number(m[2] ? Number(m[2]) : Number(m[1])),
        at: m.index,
        atEnd: m.index + m[0].length,
        written: m[0],
      });
    }
    if (parsed.length === 0) continue;
    const claimMatches = [...blob.matchAll(CLAIM)].map((m) => ({
      page: Number(m[1] ?? m[3]),
      total: Number(m[2] ?? m[4]),
      at: m.index,
      atEnd: m.index + m[0].length,
    }));
    const quoteMatches = quotes(blob);

    const made = [];
    for (const cite of parsed) {
      const bookKey = cite.book.key;
      const body = cite.book.body;
      const record = {
        file: rel,
        line: block.start + 1,
        book: bookKey,
        bookObj: cite.book,
        qualified: cite.qualified,
        start: cite.start,
        end: cite.end,
        written: cite.written,
        at: cite.at,
        atEnd: cite.atEnd,
        quotes: [],
        claims: [],
        kinds: [],
      };
      if (cite.end < cite.start) record.kinds.push(["cite-reversed", `${cite.written} runs backwards`]);
      if (cite.start > body.length || cite.end > body.length) {
        record.kinds.push(["cite-out-of-range", `${cite.written} is past the end of ${bookKey}-v26, which has ${body.length} lines`]);
      } else if (body.slice(cite.start - 1, cite.end).every((t) => t.trim() === "")) {
        record.kinds.push([
          "cite-lands-on-a-blank-line",
          `every line of ${cite.written} in ${bookKey}-v26 is empty; the nearest text is :${nearestText(body, cite.start)}`,
        ]);
      }
      const from = Math.max(1, cite.start - 10);
      const to = Math.min(body.length, cite.end + 10);
      record.window = norm(body.slice(from - 1, to).join(" "));
      cites.push(record);
      made.push(record);
    }

    /* Which citation each claim and each quotation is written beside. Distance is the text between the two tokens,
     * measured in either direction, because a carrier writes `Help: "…" (pages.txt:14019-14020)` as often as it
     * writes `printed p.13 of 79 (engineering-v26 pages.txt:39727-39736)`. A sentence break inside that gap ends the
     * attribution, so our own prose sitting a clause after a citation is not read as Help's text. A page claim
     * attaches to one citation (the nearest); a quotation attaches to every citation beside it, because
     * "Click Approve ... or Reject" names two procedures and is satisfied only by their union. */
    const token = (x) => ({ from: x.at, to: x.atEnd });
    const gap = (a, b) => (b.from >= a.to ? b.from - a.to : a.from - b.to);
    const between = (a, b) => (b.from >= a.to ? blob.slice(a.to, b.from) : blob.slice(b.to, a.from));
    const beside = (x) => {
      const t = token(x);
      return made
        .map((rec) => ({ rec, d: gap(t, { from: rec.at, to: rec.atEnd }) }))
        .filter((h) => h.d <= 90 && !BREAK.test(between(t, { from: h.rec.at, to: h.rec.atEnd })))
        .sort((p, q) => p.d - q.d)
        .map((h) => h.rec);
    };
    for (const claim of claimMatches) {
      const nearest = beside(claim)[0];
      if (nearest) nearest.claims.push(claim);
    }
    for (const q of quoteMatches) {
      const recs = beside(q);
      if (recs.length === 0) continue;
      for (const rec of recs) rec.quotes.push(q.text);
      quoteClaims.push({ file: rel, line: block.start + 1, text: q.text, recs });
    }

    for (const record of made) {
      for (const claim of record.claims) {
        const span = blockOf(record.bookObj, record.start);
        if (span && span.page === claim.page && span.total === claim.total) continue;
        const alt = [...BOOKS.values()].filter((b) => {
          if (record.start > b.body.length) return false;
          const bl = blockOf(b, record.start);
          return bl && bl.page === claim.page && bl.total === claim.total;
        });
        if (alt.length === 1 && !record.qualified) {
          record.kinds.push([
            "cite-corpus-unqualified",
            `${record.written} claims printed p.${claim.page} of ${claim.total}; in ${record.book}-v26 :${record.start} sits in the block footed "${span ? span.page + " of " + span.total : "no footer"}", and the claim is true only in ${alt[0].key}-v26`,
          ]);
        } else {
          record.kinds.push([
            "cite-page-claim-wrong",
            `${record.written} claims printed p.${claim.page} of ${claim.total}; ${record.book}-v26 :${record.start} sits in the block footed "${span ? span.page + " of " + span.total : "no footer"}"`,
          ]);
        }
      }
    }
  }
}

/* A quote may be satisfied by any citation written beside it: "Click Approve ... or Reject" names the two
 * procedures that both use those verbs, and demanding that each range alone hold the whole sentence is wrong. */
const seenQuote = new Set();
for (const q of quoteClaims) {
  const key = `${q.file}:${q.line}:${q.text}`;
  if (seenQuote.has(key)) continue;
  seenQuote.add(key);
  const nq = norm(q.text);
  /* A quote that is verbatim one of Help's heading lines names a chapter, a tab or a control rather than a passage,
   * and a carrier uses it that way: `ch. 12 "Defining Administrative Preferences (P6 Professional Only)", the same
   * procedure at printed page 7 of 49 (engineering-v26/pages.txt:24906-24925)` cites the procedure, not the line the
   * chapter title sits on. Such a quote is judged as a title instead - a heading of the book it is cited to, at or
   * before the cited range - because demanding the title inside the procedure's lines would report a defect in a
   * citation that is correct. */
  const asTitle = q.recs.some((r) => {
    const at = headingLines(r.bookObj).get(nq);
    return at !== undefined && at <= r.end + 10;
  });
  if (asTitle) continue;
  const joined = q.recs.map((r) => r.window).join(" ");
  if (segmentHits(q.text, joined)) continue;
  const detail = `the carrier quotes "${q.text.slice(0, 72)}…"; that passage is not in ` +
    q.recs.map((r) => `${r.book}-v26 :${r.start}-${r.end}`).join(" nor ") +
    `, is not one of those books' heading lines, and its segments do not appear inside the cited ranges widened by ten lines`;
  for (const rec of q.recs) rec.kinds.push(["cite-quote-absent", detail]);
}

/* The pinned identity is the citation itself - file, book, cited line - and not the carrier's address. Measured the
 * day this gate landed: another line's commit added one line above `deployment/production_runtime.py`'s carrier and
 * the class reported a growth and a shrink for a citation nobody touched. Because an id is a citation and not a
 * place, three files legitimately name the same one twice, so the class is a multiset: a repeated citation pins
 * twice, and dropping one of the two repeats is a shrink the ratchet sees. */
const unanchored = cites.filter((c) => c.quotes.length === 0 && c.claims.length === 0).map((c) => `${c.file}:${c.book}:${c.start}`);
const broken = cites.filter((c) => c.kinds.length > 0);

let baseline = null;
if (existsSync(BASELINE)) baseline = JSON.parse(readFileSync(BASELINE, "utf8"));
const counts = (list) => {
  const m = new Map();
  for (const x of list) m.set(x, (m.get(x) ?? 0) + 1);
  return m;
};
const pinned = baseline ? [...baseline.unanchored].sort() : [];
const today = [...unanchored].sort();
const pc = counts(pinned);
const tc = counts(today);
const grown = [];
const shrunk = [];
for (const key of new Set([...pc.keys(), ...tc.keys()])) {
  const delta = (tc.get(key) ?? 0) - (pc.get(key) ?? 0);
  for (let i = 0; i < Math.abs(delta); i += 1) (delta > 0 ? grown : shrunk).push(key);
}

const payload = {
  scanned_files: new Set(cites.map((c) => c.file)).size,
  carriers,
  judged_blocks: judged,
  cites: cites.length,
  anchored: cites.length - unanchored.length,
  unanchored: unanchored.length,
  findings: broken.map((c) => ({ file: c.file, line: c.line, book: c.book, start: c.start, end: c.end, kinds: c.kinds })),
  ratchet: { pinned: pinned.length, today: today.length, grown, shrunk },
};

if (arg("json")) writeFileSync(resolve(String(arg("json"))), JSON.stringify(payload, null, 2) + "\n", "utf8");
if (arg("pin-baseline")) {
  writeFileSync(
    resolve(String(arg("pin-baseline"))),
    JSON.stringify({ captured_at: new Date().toISOString(), source: "src/", unanchored: today }, null, 2) + "\n",
    "utf8",
  );
  process.stdout.write(`pinned ${today.length} unanchored cites -> ${String(arg("pin-baseline"))}\n`);
  process.exit(0);
}

process.stdout.write(
  `files ${payload.scanned_files} carriers ${payload.carriers} cites ${payload.cites} anchored ${payload.anchored} unanchored ${payload.unanchored}\n` +
    `baseline pinned ${pinned.length} today ${today.length} grown ${grown.length} shrunk ${shrunk.length}\n` +
    `broken cites ${broken.length}\n`,
);
for (const c of broken) {
  for (const [kind, detail] of c.kinds) process.stdout.write(`  ${kind} ${c.file}:${c.line} [${c.book}-v26 ${c.start}-${c.end}] ${detail}\n`);
}
for (const g of grown.slice(0, 10)) process.stdout.write(`  unanchored-new ${g}\n`);
for (const s of shrunk.slice(0, 10)) process.stdout.write(`  unanchored-gone ${s}\n`);
if (broken.length || grown.length || shrunk.length) {
  process.stdout.write("RED: src citations do not resolve to what the carriers say they do\n");
  process.exit(1);
}
process.stdout.write("GREEN: every anchored src citation resolves, and the unanchored class is exactly the pinned set\n");
