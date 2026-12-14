#!/usr/bin/env python3
"""SC-26 measurement: how much of the blind code-cite population can be anchored without inventing a claim.

SC-25 closed four measured page drifts and left a work list behind it: `blind-code-cites.txt`, the code-file cites
the checker reads but cannot pair (NO-QUOTE or NOT-IN-CORPUS), 275 of them on that tree. SC-25 curated fifteen sites
by hand and measured those. This script measures all of them, and it measures one thing in particular that no
earlier unit has: whether a comment that is blind today contains a run of Help wording copied verbatim while citing
a page that run does not print. That is a hidden drift, and a hidden drift is exactly what the whole line exists to
remove.

Method, deliberately mechanical, because a hand-curated table cannot cover 275 sites honestly:

1. Run SC-22's committed checker (v3) over the tree and keep only the code-file rows whose verdict is blind.
2. For each blind row, build the region its cite annotates. Every page token in the file is located, and a row's
   region runs backward from its own cite token to the end of the preceding one, clipped to WINDOW lines and
   stopped at any prose boundary (blank line, new list item, heading, docstring fence), because a cite answers the
   sentence it sits in -- not the sentence above it. This is the checker's same-line rule (anchor_for testifies for
   the nearest cite after it) with the line wrap allowed, and it is the second fix in this script's history: v1
   paired the longest run in a six-line window with any cite in it, and v2 let the region run in both directions.
   Both convicted cites on wording that belonged to a neighbour.
3. Inside that region, look for Help wording two ways. (a) The longest verbatim run, found with a six-word n-gram
   index over the normalized corpus plus a greedy extension. (b) Each double-quoted span, paired locally inside the
   region -- deliberately not with the checker's pairing, which runs over the whole file, so a quotation mark inside
   a line of code cannot shift which marks belong together. A run this script resolves is wording the sheet really
   prints; whether the checker can reach it is a separate question, and the QUOTE classes below are its answer.
4. Classify the row by what the region says about the page the comment cites:

     QUOTE-BELOW-FLOOR the cite's own sentence carries quoted Help wording that resolves to the cited page, but the
                      run is shorter than ck.QUOTE's character floor, so the checker never treats it as a quotation
     QUOTE-PARITY     the same, with a run long enough to be one: the checker's records are built over the whole
                      file, so a quote mark in a line of code desynchronises the pairing and swallows this quote
     QUOTE-RECORDED   the checker did build a record for the quotation and still left the row blind -- read by hand
     ANCHOR-PARAPHRASE the longest verbatim run resolves to the cited page but sits outside any quotes
     DRIFT            verbatim wording in this cite's own region resolves to a page other than the cited one  <- the
                      reason this script exists
     AMBIGUOUS        the run resolves on more than one page, so pairing it would testify for the wrong sentence
     SHORT            nothing this long resolves: the comment paraphrases, it does not quote
     NO-WINDOW        the cite line is not comment prose at all (it sits in code)
     STRING-LITERAL   the cite sits inside a string literal, where a band would ship to an operator or an assertion

Three hazards this script measures rather than assumes, each found while reading a false positive of an earlier pass:

  * `Corpus.occurrences()` returns nothing for a needle shorter than 25 characters, which is a guard, not an
    absence. "the merge process failed" is 24 normalized characters and prints at corpus l15694 on p.25; a probe
    that reads zero hits for a short phrase must check the guard before it says "not in the sheet".
  * The checker is line-scoped by design, so a comment whose quotation is wrapped mid-sentence — "the merge /
    process failed" — is blind even though its wording is verbatim and its page is right. That is the SPLIT-QUOTE
    class, and it is a wrapping artifact, not a false claim.
  * `ck.CITE` cannot match "pp.22-23" (its word boundary sits before a lone p), so every "pp." page mention in a
    comment is invisible to the audit: never paired, never convicted. This script counts them and uses a wider
    token for region boundaries only, so the number it prints is a blind spot of the checker rather than a row.

Nothing is edited here. The edits this measurement authorizes are the ones where the comment already carries the
sheet's own wording: quoting that run and writing its band on the same physical line turns a blind row into a
paired row without putting a single claim into the tree that the tree does not already make.

Usage: py -3 classify-blind-cites.py [root]      (root defaults to this file's repository)
"""
import importlib.util
import os
import re
import sys
import time

sys.stdout.reconfigure(encoding="utf-8", newline="\n")

ROOT = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", ".."))
CHECKER = os.path.join(ROOT, "docs", "workspace", "evidence",
                       "sc22-citation-pairing-2026-12-13", "enumerate-cites3.py")
CORPUS = os.path.join(ROOT, "docs", "reference", "help", "engineering-v26", "pages.txt")
CODE = (".py", ".ts", ".tsx", ".mjs")
SEED_WORDS = 6      # shortest run the n-gram index seeds; longer runs are found by extension
MIN_WORDS = 8       # below this the "run" is a shared phrase, not a sentence the comment is quoting
WINDOW = 6          # lines taken past the cite before the region is clipped
BLIND = ("NO-QUOTE", "NOT-IN-CORPUS")
CONVICTIONS = ("DISAGREE", "ANCHOR-DISAGREE", "ANCHOR-OUTSIDE", "AMBIGUOUS")

if not os.path.isfile(CHECKER):
    raise SystemExit("ABORT no committed checker under %s" % ROOT)
spec = importlib.util.spec_from_file_location("enumerate_cites3_sc26", CHECKER)
ck = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ck)

# The checker only recognises a quotation with at least this many characters between the marks. Read off the
# committed pattern instead of hardcoded, so the class is a property of the checker rather than of this script.
QUOTE_FLOOR = int(re.search(r"\{(\d+),", ck.QUOTE.pattern).group(1))

t0 = time.time()
corpus = ck.Corpus(CORPUS)
print("root", ROOT)
print("corpus lines %d | normalized chars %d" % (len(corpus.lines), len(corpus.joined)))

# Seed index: six consecutive normalized corpus words -> the offsets in corpus.joined where that run starts.
# Built once, reused for every row.
words = corpus.joined.split(" ")
index = {}
for i in range(len(words) - SEED_WORDS + 1):
    g = " ".join(words[i:i + SEED_WORDS])
    index.setdefault(g, []).append(i)
print("seed grams %d | unique %d | built in %.1f s" % (len(words) - SEED_WORDS + 1, len(index), time.time() - t0))

_line_off = {}
pos = 0
for n, line in enumerate(corpus.lines, 1):
    p = corpus.joined.find(" " + ck.norm(line) + " ", pos - 1)
    if p < 0:
        p = corpus.joined.find(ck.norm(line), pos)
    if p < 0:
        _line_off[n] = (0, 0)
        continue
    _line_off[n] = (p, p + len(ck.norm(line)))
    pos = p + 1


def offsets_to_line(off):
    import bisect
    i = bisect.bisect_right(corpus.offs, off) - 1
    if i < 0:
        return None
    return corpus.ln_of[i]


def pages_at(offsets):
    out = []
    for o in offsets:
        ln = offsets_to_line(o)
        if ln is None:
            continue
        pg = corpus.page_of_line(ln)
        if pg and pg[0] not in out:
            out.append(pg[0])
    return out


def lines_and_pages(needle):
    """Every corpus line the needle starts on (capped) plus the distinct printed pages that carry it."""
    lines = []
    at = corpus.joined.find(needle)
    while at >= 0:
        ln = offsets_to_line(at)
        if ln and ln not in lines:
            lines.append(ln)
        if len(lines) > 12:
            at = -1
            break
        at = corpus.joined.find(needle, at + 1)
    return lines, sorted(set(pages_at([corpus.joined.find(needle)] + [
        corpus.joined.find(needle, k + 1) for k in range(0, 40) if corpus.joined.find(needle, k + 1) >= 0])))


def longest_verbatim(region_text):
    """Return (run_text, words, [corpus_lines], [pages]) for the longest verbatim run in the region."""
    ws = ck.norm(region_text).split(" ")
    best = None
    i = 0
    while i + SEED_WORDS <= len(ws):
        g = " ".join(ws[i:i + SEED_WORDS])
        if g not in index:
            i += 1
            continue
        needle = g
        j = i + SEED_WORDS
        while j < len(ws):
            trial = needle + " " + ws[j]
            if trial in corpus.joined:
                needle = trial
                j += 1
            else:
                break
        if best is None or len(needle) > best[1]:
            clines, pages = lines_and_pages(needle)
            best = (needle, len(needle), clines, pages)
        i = j if j > i + SEED_WORDS else i + 1
    if best is None:
        return None
    return best[0], len(best[0].split(" ")), best[1], best[2], best[3]


def quoted_spans(text):
    """Double-quoted spans in `text`, newlines allowed inside, each with the line numbers it covers."""
    positions = [m.start() for m in re.finditer(r'"', text)]
    line_at = []
    cur = 1
    acc = 0
    for p in positions:
        while True:
            nxt = text.find("\n", acc)
            if nxt < 0 or nxt > p:
                break
            cur += 1
            acc = nxt + 1
        line_at.append(cur)
    out = []
    for k in range(0, len(positions) - 1, 2):
        a, b = positions[k], positions[k + 1]
        body = text[a + 1:b]
        if "\n\n" in body or len(body) > 600:
            continue
        out.append((body, sorted(set(range(line_at[k], line_at[k + 1] + 1)))))
    return out


def resolve_quote(body):
    """A quoted span is verbatim when its normalization occurs in the corpus; return (words, lines, pages)."""
    n = ck.norm(body)
    if not n or n not in corpus.joined:
        return None
    clines, pages = lines_and_pages(n)
    return len(n.split(" ")), len(n), clines, pages


def comment_lines(lines):
    """Set of 1-based line numbers that are comment prose, plus the docstring blocks they sit in."""
    out = set()
    in_doc = 0
    for i, raw in enumerate(lines, 1):
        s = raw.strip()
        is_c = s.startswith("#") or s.startswith("//") or s.startswith("*") or s.startswith("/*")
        if in_doc or is_c:
            out.add(i)
        in_doc += raw.count('"""') + raw.count("'''")
        in_doc %= 2
    return out


files, rows, skipped = ck.scan(corpus, ROOT, "v3")
code_rows = [r for r in rows if r["rel"].endswith(CODE)]
blind = [r for r in code_rows if r["kind"] in BLIND]
_cnt = {}
for _r in code_rows:
    _cnt[_r["kind"]] = _cnt.get(_r["kind"], 0) + 1
print("code-file cites by kind: %s" % "  ".join("%s=%d" % (k, v) for k, v in sorted(_cnt.items())))
print("scanned files %d | cites %d | code-file cites %d | blind code cites %d | convictions today %d"
      % (len(files), len(rows), len(code_rows), len(blind),
         sum(1 for r in code_rows if r["kind"] in CONVICTIONS)))
print()

# ---- locate every cite token per file so a region can be bounded by its neighbouring cites ------------------
_cache = {}
_cites = {}


def file_lines(rel):
    if rel not in _cache:
        _cache[rel] = ck.read_text(os.path.join(ROOT, rel)).split(chr(10))
    return _cache[rel]


REGION_CITE = re.compile(r"\bp{1,2}\.\s?(\d{1,3})(?:\s?-\s?(?:p{1,2}\.\s?)?(\d{1,3}))?\b")


def cite_tokens(rel):
    if rel not in _cites:
        L = file_lines(rel)
        toks = []
        for i, raw in enumerate(L, 1):
            # Boundaries use a wider pattern than the checker: `pp.22-23` opens a new claim too, and ck.CITE does
            # not match it at all (its \b sits before a lone p). That mismatch is measured below as pp_mentions.
            for m in REGION_CITE.finditer(raw):
                toks.append((i, m.start(), m.end(), int(m.group(1)),
                            int(m.group(2)) if m.group(2) else int(m.group(1))))
        _cites[rel] = toks
    return _cites[rel]


NEW_ITEM = re.compile(r"^(\*+|-|\d+[.)]|#+|//+|/\*|\")(?:\s|$)")


def starts_new(raw):
    """True when a line opens a new claim rather than continuing the sentence above it."""
    t = raw.strip()
    if not t:
        return True
    if NEW_ITEM.match(t):
        return True
    return t.count(chr(34) * 3) % 2 == 1 or t.count(chr(39) * 3) % 2 == 1


def region_for(rel, line, col, cited, cited_to):
    """The text this cite annotates: everything from the preceding cite token up to this one, backward only.

    The checker pairs a quote that sits before its cite on one physical line; this is that rule with the line wrap
    allowed. A backward-only region is what keeps the measurement honest: v2 of this script took the text between
    the neighbouring cites in BOTH directions, and that convicted `scenario_diff.py:7` (p.113) on the scheduling
    sentence which is itself quoted and cited at `:14` (p.25) -- wording that precedes the NEXT cite belongs to
    that next cite, not to this one.
    """
    toks = cite_tokens(rel)
    here = None
    for k, (ln, a, b, c, d) in enumerate(toks):
        if ln == line and a == col and c == cited and d == cited_to:
            here = k
            break
    if here is None:
        return None, None, None
    L = file_lines(rel)
    if here == 0:
        prev_ln, prev_end = None, 0
    else:
        prev_ln, prev_end = toks[here - 1][0], toks[here - 1][2]
    hi = line
    lo = max(1, line - WINDOW)
    if prev_ln:
        lo = max(lo, prev_ln)
    # A region never crosses a prose boundary: a blank line, a new list item, a heading, or a docstring fence
    # opens a NEW claim. Without this rule the wording of the bullet above is charged to the first cite of the
    # bullet below it -- which is how v3 "found" three drifts that were really the previous bullet's own quoted
    # material (scenario_merge.py:49's p.113 quote read as a conviction for the "(p.21 note)" cite at :52).
    if starts_new(L[line - 1]):
        lo = line
    else:
        i = line - 1
        while i > lo and not starts_new(L[i - 1]):
            i -= 1
        lo = max(lo, i + 1)
    parts = []
    for i in range(lo, hi + 1):
        raw = L[i - 1]
        a = prev_end if i == prev_ln else 0
        b = col if i == hi else len(raw)
        parts.append(raw[a:b] if a < b else "")
    return " ".join(parts), lo, hi


# --- measured blind spot of the checker itself: "pp.N-M" is not a cite to ck.CITE -----------------------------
PP = re.compile(r"\bpp\.\s?\d")
pp_files = {}
for rel in sorted({r["rel"] for r in code_rows}):
    n = sum(len(PP.findall(x)) for x in file_lines(rel))
    if n:
        pp_files[rel] = n
print("pp-style page mentions in the code files that carry cites: %d across %d files -- the checker reads none of "
      "them as cites, so they can never be paired or convicted (%s)"
      % (sum(pp_files.values()), len(pp_files),
         ", ".join("%s=%d" % (os.path.basename(k), v) for k, v in sorted(pp_files.items(), key=lambda x: -x[1]))))
print()

def quote_records_of(rel):
    """The checker's own quote records for this file, as normalized texts."""
    if rel not in _qrecs:
        _qrecs[rel] = {ck.norm(q["text"]) for q in ck.quote_records(file_lines(rel))}
    return _qrecs[rel]


_qrecs = {}
counts = {}
per_file = {}
detail = {}
listing = []
consumed = {}
for r in blind:
    rel, ln = r["rel"], r["line"]
    L = file_lines(rel)
    raw = L[ln - 1]
    # pick the r-th unclaimed cite token on this line that matches the row's page pair
    key = (rel, ln, r["cited"], r["cited_to"])
    taken = consumed.get(key, 0)
    col = None
    seen = 0
    for m in ck.CITE.finditer(raw):
        c = int(m.group(1))
        d = int(m.group(2)) if m.group(2) else c
        if c == r["cited"] and d == r["cited_to"]:
            if seen == taken:
                col = m.start()
                break
            seen += 1
    consumed[key] = taken + 1
    if col is None:
        counts["NO-TOKEN"] = counts.get("NO-TOKEN", 0) + 1
        continue
    text, lo, hi = region_for(rel, ln, col, r["cited"], r["cited_to"])
    stripped = raw.strip()
    prose = comment_lines(L)
    if text is None:
        cls = "NO-REGION"
    elif ln not in prose:
        cls = "STRING-LITERAL" if stripped.startswith(("*", "/*")) or stripped[:1] in ("'", '"', "f", "r") else "NO-WINDOW"
    else:
        found = longest_verbatim(text)
        nwords = found[1] if found else 0
        pages = found[4] if found else []
        long_enough = nwords >= MIN_WORDS
        # Quoted Help wording in this cite's own sentence, resolved locally. `quoted_spans` pairs marks inside the
        # region, so it is deliberately NOT the checker's pairing: where the two disagree, the difference is a
        # measured reach limit of the checker rather than a claim the comment does not make.
        q_page = []
        for body, covered in quoted_spans(text):
            res = resolve_quote(body)
            if not res or res[0] < 4:
                continue
            if r["cited"] in res[3]:
                q_page.append((body, res, ln in covered))
        if q_page:
            recs = quote_records_of(rel)
            below = [q for q in q_page if len(ck.norm(q[0])) < QUOTE_FLOOR]
            unseen = [q for q in q_page if ck.norm(q[0]) not in recs and len(ck.norm(q[0])) >= QUOTE_FLOOR]
            if len(below) == len(q_page):
                cls = "QUOTE-BELOW-FLOOR"      # the checker's QUOTE needs 25 characters between the marks
            elif unseen:
                cls = "QUOTE-PARITY"           # the file's own quote characters desynchronise the global pairing
            else:
                cls = "QUOTE-RECORDED"         # the checker saw this quote and still left the row blind: per-row bug
        elif pages and r["cited"] not in pages:
            # A run this long that resolves to one page and disagrees is a measured drift; a run spread over
            # several pages is wording the sheet repeats, so pairing it would testify for the wrong sentence.
            cls = "SHORT" if not long_enough else ("AMBIGUOUS" if len(pages) > 1 else "DRIFT")
        elif long_enough:
            cls = "ANCHOR-PARAPHRASE"
        else:
            cls = "SHORT"
        if cls not in ("SHORT", "NO-WINDOW", "STRING-LITERAL", "NO-REGION"):
            detail.setdefault(cls, []).append((r, found, q_page))
    counts[cls] = counts.get(cls, 0) + 1
    listing.append((r, cls))
    per_file.setdefault(rel, {}).setdefault(cls, 0)
    per_file[rel][cls] += 1

print("=== classification of the blind code cites ===")
for k in sorted(counts, key=lambda x: -counts[x]):
    print("  %-18s %d" % (k, counts[k]))
print("  total %d" % sum(counts.values()))
print()

for cls in ("DRIFT", "AMBIGUOUS", "QUOTE-BELOW-FLOOR", "QUOTE-PARITY", "QUOTE-RECORDED", "ANCHOR-PARAPHRASE"):
    rows_ = detail.get(cls, [])
    print("=== %s: %d rows ===" % (cls, len(rows_)))
    for r, found, qs in rows_[:40]:
        run = ("verbatim %d words -> p.%s at %s" % (found[1], ",".join(map(str, found[4])),
               ", ".join("l%d" % c for c in found[3][:3]))) if found else "no run"
        print("  %s:%d cites p.%d-%d | %s" % (r["rel"], r["line"], r["cited"], r["cited_to"], run))
        if found:
            print("      run | %s" % ck.show(found[0], 140))
            for c in found[3][:2]:
                print("      corpus l%d p.%s | %s" % (c, corpus.page_of_line(c)[0] if corpus.page_of_line(c) else "?",
                      ck.show(corpus.lines[c - 1], 140)))
        for body, res, same_line in qs[:2]:
            print("      quoted %d words / %d chars (floor %d) %s -> p.%s at %s | %s"
                  % (res[0], len(ck.norm(body)), QUOTE_FLOOR, "on the cite line" if same_line else "wrapped",
                     ",".join(map(str, res[3])), ", ".join("l%d" % c for c in res[2][:3]), ck.show(body, 100)))
        print("      %s" % ck.show(r.get("phrase") or (file_lines(r["rel"])[r["line"] - 1]), 130))
    if len(rows_) > 40:
        print("  (%d more)" % (len(rows_) - 40))
    print()

print("=== checker kind x measured class ===")
by_kind = {}
for cls, rows_ in detail.items():
    for r, _f, _q in rows_:
        by_kind[(r["kind"], cls)] = by_kind.get((r["kind"], cls), 0) + 1
for (kind, cls), n in sorted(by_kind.items(), key=lambda x: (-x[1], x[0])):
    print("  %-14s %-18s %d" % (kind, cls, n))
print("  (SHORT/NO-WINDOW/STRING-LITERAL rows are not carried in `detail`, so only the actionable classes cross-tab)")
print()

# The row-level artifact a follow-up unit works from: every blind cite, its checker verdict, and this measurement.
out_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "blind-classified.txt")
with open(out_path, "w", encoding="utf-8", newline=chr(10)) as fh:
    fh.write("# blind code cites classified by classify-blind-cites.py on " + ROOT + chr(10))
    fh.write("# rel:line  checker-kind  cited p.A-B  class  |  cite line" + chr(10))
    for r, cls in sorted(listing, key=lambda x: (x[0]["rel"], x[0]["line"], x[0]["cited"])):
        fh.write("%-56s:%-5d %-14s p.%d-%-3d %-16s | %s"
                 % (r["rel"], r["line"], r["kind"], r["cited"], r["cited_to"], cls,
                    ck.show(file_lines(r["rel"])[r["line"] - 1].strip(), 120)) + chr(10))
print("row listing: %s (%d rows)" % (os.path.basename(out_path), len(listing)))
print("  string-literal rows: %d, of which the checker saw NOT-IN-CORPUS %d and NO-QUOTE %d"
      % (sum(1 for _, c in listing if c == "STRING-LITERAL"),
         sum(1 for r, c in listing if c == "STRING-LITERAL" and r["kind"] == "NOT-IN-CORPUS"),
         sum(1 for r, c in listing if c == "STRING-LITERAL" and r["kind"] == "NO-QUOTE")))
print()

print("=== per file ===")
for rel in sorted(per_file, key=lambda x: -sum(per_file[x].values())):
    tot = sum(per_file[rel].values())
    print("%-56s %3d | %s" % (rel, tot, "  ".join("%s=%d" % (k, v) for k, v in sorted(per_file[rel].items()))))
print()
print("elapsed %.1f s" % (time.time() - t0))
sys.exit(0)
