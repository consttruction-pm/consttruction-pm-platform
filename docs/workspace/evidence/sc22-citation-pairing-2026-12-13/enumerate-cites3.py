"""SC-22: pair each printed-page cite with *its own* sentence — or with the corpus line it names.

Three defects in SC-21's completeness pass (`enumerate-cites.py`, "v2") are fixed here, and the two defects this
pass found in its own first draft are fixed with them rather than left as caveats.

**v2's pairing is positional, not semantic.** It takes the **first** quoted phrase in a nine-line window that
exists in the corpus and judges every `p.NN` cite in that window against that one phrase. A comment that carries
two cites and two sentences — `apps/web/e2e/projects-scenario-e2e.mjs:1552-1554` names the CSH menu list and the
p.20 steps in one paragraph — therefore gets one phrase for both, and the disagreement the report prints belongs
to the pairing, not to the author. SC-21's row had to name four such sites by hand and declare them correct
(`scenario_merge.py:1315`, `scenario_merge.py:1993`, `test_scenario_merge.py:1279`,
`projects-scenario-e2e.mjs:1554`). v3 pairs per cite: the same-line quote that follows the cite, else the nearest
quote on that line, else the nearest within two lines above or below, else *nothing* — the cite is reported
`NO-QUOTE` (no Help sentence nearby) or `NOT-IN-CORPUS` (a sentence nearby that the corpus does not print).

**v2 cannot represent a cite group.** `scenario_merge.py:47` heads its bullet "(p.113, p.22, p.23, p.25)" and
then quotes one sentence. One of those four is what the quote supports; the checker has no way to say so, so it
either condemns three correct cites or approves four unsupported ones. v3 adds `GROUP`: a cite that shares its
line with two or more cites, where the paired phrase supports at least one member of the group. It is not
`AGREE` — nothing in this file turns a guess into a pass — and it is not `DISAGREE`, because the source did not
contradict the corpus. The fix-log lists each member with the corpus line that decides it.

**A cite can anchor a corpus *line* instead of a sentence, and v3's first draft convicted one.**
`scenario_diff.py:776-777` reads "(G57535-02 p.113 of 187, corpus 33852-33854; the CSH entry itself begins on
p.112 at 33836)": two cites, two anchors, neither resting on a quotation. The draft paired `p.112` with the
nearest quote — "changes have been made to a project", corpus 33853, printed p.113 — and reported DISAGREE, the
same positional error as v2 wearing a better outfit. But an anchor is *stronger evidence than a quotation*: it
names a line of `pages.txt`, and the sheet's own `Page N of M` footer says which printed page that line belongs
to. v3 adds `ANCHOR-AGREE` / `ANCHOR-DISAGREE`, decided by the footer index, and takes precedence over quote
pairing so a line-number claim is never judged by its neighbour's prose. On this tree `33836` resolves to
`Page 112 of 187` at footer line 33843, so the cite v2 could not see and the draft condemned is verified.

**A Help sentence quoted across two comment lines is no sentence at all to a per-line regex.**
`tests/test_scenario_merge.py:1278-1279` opens a quote on one comment line and closes it on the next
("You do not have super user privileges to both the source project and the / reflection" (p.25)), which is
verbatim corpus 15687 on printed p.25. `["“]…["”]` on a single line never matches it, so quote pairing fell to
`NOT-IN-CORPUS`. v3 extracts quote records from the comment-marker-stripped join of the file, so a quote's
opening and closing marks may sit on different lines; a record is a candidate for a cite if its *near end* lies
within two lines of the cite, and the ordering buckets are unchanged.

**v4: the anchor a wrapped sentence carries onto the next line.** `probe-anchor-gap.py` counts this population in the
real tree before any rule is written for it: of 494 cites, 34 find their anchor on their own line, 24 have an anchor
on their own line that belongs to a *different* cite on it, 41 have the nearest anchor on an earlier paragraph line,
40 on a later one, and 1 has the anchor's own text cut by the break. The distance histogram is what sets the reach:
15 of the earlier and 22 of the later sit exactly *one* line away — 37 cites — while the rest are two lines or
further off, where "nearest cite before it" stops being evidence of what the author meant. So v4 joins the cite's line
with the one line after it and runs the same ownership test over the join, and it joins only forward. An anchor on
the *earlier* line is usually a footer measurement the sentence is arguing from rather than the cite's own evidence:
`fix-log-scenario.md:967-968` and `apps/web/src/scenario-merge-dialog.ts:382-384` both read correctly and both go
red if an earlier line is allowed to reach forward, which is why `anchor_for` keeps its one-directional ownership.
Five refusals ride on the join, each there because a row produced a false verdict without it: a neighbour that opens
a bullet, a numbered item, a table row or a heading is a new claim (`fix-log-scenario.md:1082`); a `;` `:` `.` `!` or
`?` between the cite and the anchor closes the first claim (`tests/test_scenario_http_routes.py:626`,
`fix-log-scenario.md:1354`); an anchor the break cuts is repaired only while it still opens with its `corpus`/`at`
keyword (`scenario_diff.py:112-113`); an anchor a copula joins to a *following* cite is that cite's predicate
(`fix-log-scenario.md:453-454`); and a `Page N of M` footer phrase naming another page between them makes the anchor
that footer's line, not the cite's evidence (`fix-log-scenario.md:1008-1009`). `require_resolve` keeps its meaning
outside the log. On this tree v4 moves 14 cites into `ANCHOR-AGREE` and moves **nothing** into a red class, so it is
a strict superset of v3's verdicts; the rows that refuse are listed with their reason in the fix-log's SC-22 entry.

**v4 also repairs one row on v3's own side.** `ANCHOR` did not know the log's own `Page 24 of 61` footer at line
15665 form — the keyword could be followed by `line`/`lines` only as a bare plural — so a correctly verified cite
was skipped and the *next* number on its line was read instead. `docs/audit/fix-log-scenario.md:451`'s p.25, which
rests on "duplicate resources at line 15690", is that row: `NOT-IN-CORPUS` becomes `ANCHOR-AGREE`. Widening the
keyword moves exactly one row of the 494 under v3, measured by running the committed file and this one side by side.

**What the first draft of v3 got wrong, and what pins it now.** Four rules were written here, broke, and were
rewritten; each is named because the control that caught it is the reason it can be trusted:

* *A position map off by one column per line.* Quote records are addressed through the joined text, and the first
  version emitted one entry too many for every line. In a five-line fixture the drift is invisible; three hundred
  lines down it is fatal, and that is how `test_scenario_merge.py:1279`'s wrapped p.25 sentence stayed
  `NOT-IN-CORPUS`. The control `wrapped-quote-deep-in-file` exists only to fail if that column comes back.
* *A booklet hint inherited from a neighbouring line.* Reading ±2 lines for `of 61` made `scenario_merge.py:47`
  `OTHER-DOC` because line 45 carries the sheet's own `Page 23 of 61`. The hint is now read from the cite's own
  line, after the cite only — `hint-is-local-not-neighbour`.
* *An anchor that testifies for the wrong cite.* A footer note like "sheet footer `Page 23 of 61` at 15610"
  sits before a *different* cite on the joined line; letting it lead turned seven correct cites into
  `ANCHOR-DISAGREE` in `scenario_merge.py:2010`, `test_scenario_diff.py:822` and `scenario-merge-dialog.ts:384`.
  An anchor now attaches only to a cite written before it on its own line — `anchor-precedes-cite`.
* *One sentence laundering a group.* `share_quotes` demotes a cite to `GROUP` only when another cite on the line
  is *supported* by that phrase; `all-members-wrong` condemns the case where none is.

**What does not change.** Every-occurrence search, accepted ranges, `AMBIGUOUS` for a phrase at home in two
booklets, `OTHER-DOC`, `NO-QUOTE`, `NOT-IN-CORPUS`, and the normaliser are inherited from v2, and `--compare`
re-runs v2's own window-first rule over the same tree so the classifications are read side by side rather than
argued about. The booklet hint is v2's rule for the v2 pass and the cite-local rule for v3, and the range test is
repaired for v3 (and for the `v2r` pass, which keeps v2's pairing with only that test fixed so the two defects are
attributed separately).

Controls: `check-pairing-controls.py` plants sentences in a fixture corpus and pins the one verdict each synthetic
cite must earn; `check-controls-mutation.py` removes one rule at a time from this file and requires that a control
goes red. A rule no control notices is a rule the suite does not test.

Usage:
    py enumerate-cites3.py <worktree-root> [--compare] [--show rel:line[,line] ...]
"""
import argparse
import bisect
import os
import re
import sys

CITE = re.compile(r"\bp\.\s?(\d{1,3})(?:\s?-\s?(?:p\.\s?)?(\d{1,3}))?\b")
HINT = re.compile(r"\bof\s+(\d{1,3})\b")
QUOTE = re.compile('["“]([^"“”]{25,220})["”]')
FOOT = re.compile(r"Page (\d+) of (\d+)")
# A corpus-line anchor: "corpus 33852-33854", "at 33836", "at **33857**", "footer at line 15665". Four digits
# minimum so prose like "3 records" or a 3-digit page number can never be read as a line number. The optional
# "line"/"lines" after `at` is the audit log's own wording (`docs/audit/fix-log-scenario.md:857`), and without it the
# footer note that *proves* a cite is skipped and the next number on the line is read in its place.
ANCHOR = re.compile(r"\b(?:corpus(?:\s+lines?)?|at(?:\s+lines?)?)\s+\**(\d{4,5})(?:\s*[-–—]\s*\**(\d{4,5}))?\**")
# The audit log's own notation is a bare parenthesised line set: "(15376-15380)", "(15542, 15544)". A code comment
# writes the same thing — `tests/test_scenario_diff.py:823` says the Keep/Delete check boxes "are p.22 (15542,
# 15544)" — but a parenthesised number in a source file can also be an ordinary literal, so outside .md the form
# counts only when a number in it is a line the corpus actually has (see `require_resolve` in `classify`).
ANCHOR_MD = re.compile(r"\((\d{4,5}(?:\s*(?:[-–—]|,)\s*\d{4,5})*)\)")
MARKER = re.compile(r"^(\s*)(?:/{1,2}|#|\*+|;{2})(\s*)")
# What closes a sentence, and therefore what ends one claim and starts the next (see `sentence_breaks`). A period
# only counts at end of word: `pages.txt` is not a full stop, `the same pair. A citation` is.
BREAK = re.compile(r"[;:!?]|\.(?=\s|$)")
# A neighbour line that opens a new structural element is a new claim, not the continuation of the cite's. A single
# `#` is deliberately absent: that is how every comment in a Python file opens, and `scenario_diff.py:112-113` cuts
# an anchor across exactly such a pair. Two or more `#` are a markdown heading or a comment divider.
STRUCTURAL = re.compile(r"^\s*(?:[-*]\s|\d+[.)]\s+\w|\||#{2,6}\s|>\s)")
# The sheet's own footer phrase, as the audit log quotes it when it measures where a page ends. A `Page N of M`
# mention between a cite and an anchor means the anchor is that footer's line, not the cite's evidence.
FOOTER = re.compile(r"\bPage\s+(\d{1,3})\s+of\s+\d{1,3}\b")
# An anchor followed in the same sentence by a copula and a cite is that cite's predicate, not the earlier
# cite's evidence: `fix-log-scenario.md:454`'s `at 15468 is genuinely p.21`. A list item separated by a
# bare comma is not (`:1308`'s `p.22 for the baseline copy at` then `15534-15536, p.25 for the superuser
# FAQ`), because there the anchor completes the phrase that stands before it.
COPULA = re.compile(r"\b(?:is|are|was|were|reads|becomes|means)\b|[-\>]=?|=")
CODE = re.compile(r"`[^`\n]{1,200}`")
SUBS = ("src/construction_pm", "tests", "apps/web/src", "apps/web/e2e", "docs/audit")


def norm(s):
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def show(s, n=60):
    """A phrase for the report, with the carriage returns of a CRLF source file folded away.

    The comparison runs on `norm`, which already ignores them; this is only so the captured output is plain text
    instead of a line that a diff tool reorders.
    """
    return re.sub(r"\s+", " ", s or "").strip()[:n]


def read_text(path):
    """The git blob's text: CRLF flattened to LF before decode. (SC-24.)

    The quote regex counts every character of quote content, so a checkout that smudges LF to CRLF inflates
    wrapped quotes past both regex edges and moves verdicts — SC-23's crlf-read-hazard.txt measured exactly
    three rows doing that. The bytes git stores are LF and Linux CI runs those bytes; normalizing here makes
    every read on every host give that same text. Patchable via the module's `open` so census runners can
    still wrap reads.
    """
    return open(path, "rb").read().replace(b"\r\n", b"\n").decode("utf-8", "replace")


class Corpus:
    """The v26 sheet text indexed so a phrase answers with every page it is printed on."""

    def __init__(self, path):
        if not os.path.isfile(path):
            raise SystemExit("ABORT no v26 corpus at %s — nothing would be measured" % path)
        self.lines = read_text(path).split(chr(10))
        parts = [norm(l) for l in self.lines]
        self.joined = " " + " ".join(parts) + " "
        starts, pos = [], 0
        for i, p in enumerate(parts, 1):
            if p:
                starts.append((self.joined.index(p, pos), i))
                pos = starts[-1][0] + 1
        self.offs = [o for o, _ in starts]
        self.ln_of = [l for _, l in starts]
        self.sizes = {int(mm.group(2)) for mm in (FOOT.search(l) for l in self.lines) if mm}
        self.next_foot = [None] * (len(self.lines) + 1)
        carry = None
        for i in range(len(self.lines) - 1, -1, -1):
            m = FOOT.search(self.lines[i])
            if m:
                carry = (int(m.group(1)), int(m.group(2)))
            self.next_foot[i] = carry

    def occurrences(self, phrase):
        needle = norm(phrase)
        if len(needle) < 25:
            return []
        out, i = [], self.joined.find(needle)
        while i >= 0 and len(out) < 20:
            lineno = self.ln_of[bisect.bisect_right(self.offs, i) - 1]
            f = self.next_foot[lineno - 1]
            out.append((lineno, f[0] if f else None, f[1] if f else None))
            i = self.joined.find(needle, i + len(needle))
        return out

    def page_of_line(self, lineno):
        """(printed page, booklet size, footer line) for a corpus line, read off the sheet's own footers."""
        if not (1 <= lineno <= len(self.lines)):
            return None
        f = self.next_foot[lineno - 1]
        return (f[0], f[1], None) if f else None


def quote_spans(line):
    return [(m.start(), m.group(1).strip()) for m in QUOTE.finditer(line)]


def quote_records(lines):
    """Quotes whose marks may sit on different comment lines, with each end mapped back to (line, column).

    The file is joined with each line's leading comment marker removed, so a sentence wrapped across `// a` /
    `// b` is one phrase to the corpus. Positions are recorded per joined character, which keeps the same-line
    ordering of the draft intact: an end on the cite's own line still maps to a column of that line.
    """
    text, at = [], []
    for i, line in enumerate(lines, 1):
        stripped = strip_marker(line)
        text.append(stripped)
        at.extend([(i, c) for c in range(len(stripped))])
        text.append(" ")
        at.append((i, len(stripped)))
    joined = "".join(text)
    out = []
    for m in QUOTE.finditer(joined):
        s, e = at[m.start()], at[m.end() - 1]
        if e[0] - s[0] > 2:
            continue
        out.append({"open": s, "close": e, "text": m.group(1).strip()})
    return out


def candidates_v3(records, lines, idx, cite_start, cite_end):
    """Quotes ordered the way a reader attaches them (same line, then two below, then two above).

    A record whose marks straddle lines is placed by the end nearest this cite: a sentence that *closes* on the
    cite's line before the cite sits in the same-line-before bucket, exactly as an inline quotation does.
    """
    after, before, below, above = [], [], [], []
    for r in records:
        if r["open"][0] == idx and r["open"][1] >= cite_end:
            after.append((r["open"][1] - cite_start, r["text"], (r["open"], r["close"])))
        elif r["close"][0] == idx and r["close"][1] <= cite_start:
            before.append((cite_start - r["close"][1], r["text"], (r["open"], r["close"])))
            continue
        else:
            end = r["close"] if (r["close"][0], r["close"][1]) <= (idx, cite_start) else r["open"]
            if end[0] == idx:
                continue
            if not (idx - 2 <= end[0] <= idx + 2):
                continue
            (below if end[0] > idx else above).append(
                (abs(end[0] - idx), end[1], r["text"], (r["open"], r["close"])))
    out = [q[1:3] for q in sorted(after, key=lambda x: x[0])]
    out += [q[1:3] for q in sorted(before, key=lambda x: x[0])]
    out += [q[2:] for q in sorted(below, key=lambda x: (x[0], x[1]))]
    out += [q[2:] for q in sorted(above, key=lambda x: (x[0], -x[1]))]
    return out


def candidates_v2(lines, idx):
    """v2's rule, kept so the comparison is between pairings and not between two different corpora."""
    window = " ".join(lines[max(0, idx - 5):idx + 4])
    return [(m.group(1).strip(), None) for m in QUOTE.finditer(window)]


def anchor_for(line, cite_start, cites, patterns):
    """The corpus-line anchor this cite owns.

    `p.113 of 187, corpus 33852-33854; … p.112 at 33836` carries two cites and two anchors on one joined line. An
    anchor testifies for the nearest cite *before* it, so an anchor sitting between two cites belongs to the first
    and cannot be borrowed by the second.

    A cite that *precedes* its anchor therefore gets nothing here, and the rule deliberately does not read it
    backwards. The first draft of this docstring promised that an anchor with no cite before it "opens the line and
    is attached to the nearest cite that follows"; implementing that sentence turns four real rows red, because the
    shape is overwhelmingly a footer measurement rather than a citation's evidence. `fix-log-scenario.md:967-968`
    reads "the `Page 24 of 61` footer sits / at line 15665 and the `Page 25 of 61` footer at line 15718, so **lines
    15666-15717 are printed p.25**", where the nearest anchor before the cite is the *other* footer's line, and
    `apps/web/src/scenario-merge-dialog.ts:382-384` reads "printed p.23 of 61 states … (corpus 15576-15577, sheet
    footer `Page 23 of 61` at 15610) — and printed p.113 of", where the p.23 cite is two lines above the window and
    the range before p.113 belongs to it. v4 does not need the backwards reading either: every anchor it adopts
    follows its cite, which is why widening the text to the next line is safe and letting an earlier anchor reach
    forward is not.
    """
    mine = []
    for pat in patterns:
        for m in pat.finditer(line):
            prev = [c for c in cites if c.end() <= m.start()]
            if prev and max(prev, key=lambda c: c.end()).start() == cite_start:
                mine.append(m)
    if not mine:
        return None
    return min(mine, key=lambda m: m.start() - cite_start)


def strip_marker(line):
    """Blank a line's comment or bullet marker without moving a column, the way `quote_records` reads it.

    Column preservation is the point: the cite offset the caller holds was measured on the raw line, and a join that
    shifts it would silently re-attach every anchor to its neighbour.
    """
    return MARKER.sub(lambda m: m.group(1) + " " * max(1, len(m.group(2))), line)


def sentence_breaks(text):
    """True when a stretch of prose closes a sentence — where one claim ends and the next begins.

    Cite tokens are removed first because `p.22` carries a period that ends nothing. Numbers are *not* removed:
    when a sentence ends on a corpus line number, that number's full stop is the boundary being tested for.
    `fix-log-scenario.md:452-453` is the case — "the hidden scheduling dates at 15698. The Create-Reflection
    visibility bullets at 15652 are genuinely p.24" — and deleting the digits there deletes the period with them,
    which lets the previous sentence's `at 15684-15687` testify for p.24. A decimal keeps its own stops because a
    period only counts when a space or the line end follows it, so `v1.2.3` and `pages.txt` are not full stops.
    """
    return BREAK.search(CITE.sub(" ", text)) is not None


def anchor_for_v4(lines, idx, m, patterns, corpus, require_resolve):
    """v4: the anchor a wrapped sentence carries onto the *next* line.

    v3 asks one line who owns an anchor, so a cite whose notation wraps gets "nobody": `scenario_diff.py:112` ends
    its line at "(corpus" and prints "15542, 15544)" on the next. v4 asks the same question of the cite's line plus
    the one line after it, and only in that direction. The direction is not an oversight. `probe-anchor-gap.py`
    counts 40 cites whose nearest paragraph anchor sits on an *earlier* line and 41 whose nearest sits on a later
    one, and the two halves are not the same evidence: a following notation continues the cite's claim, while an
    earlier one is usually a footer measurement the sentence is arguing from (`fix-log-scenario.md:968`,
    `scenario-merge-dialog.ts:384` — both in `anchor_for`'s docstring), so reading backwards turned four correct
    rows red. Adopting only forward is what keeps v4 a superset of v3: every verdict v3 reaches, v4 reaches the same
    way, and nothing that v3 passed can be talked out of it by a line above.

    Called only when v3's own-line rule found nothing, so an anchor that stays inside the cite's own line is already
    refused by ownership and is refused again here (adding a following line cannot change which cite *precedes* an
    anchor). Five guards, each earned by a row that produced a false verdict without it:

    * **a neighbour that opens a new structural element is not a continuation.** `fix-log-scenario.md:1082` ends a
      bullet with "the way the p.24→p.25 drift was." and the next bullet opens "(15576-15577)". Joined blindly, that
      range testifies for the dead bullet's cite and condemns it; `STRUCTURAL` says the bullet is a new claim.
    * **no sentence may close between the cite and the anchor.** A `;` `:` `.` `!` or `?` in the stretch between them
      ends the first claim. `tests/test_scenario_http_routes.py:626` is exactly this: the footer note above it ends
      "…carries the same pair." and only then does "A citation that drifts back to p.22" open, so `at 15610` belongs
      to the note and not to that citation. `fix-log-scenario.md:1354` is the same shape one line further on.
    * **an anchor that the break cuts is repaired only when it still opens with its keyword.** `scenario_diff.py:112`
      is one anchor split in half; a bare parenthesised pair whose `(` and `)` fall on different lines is not a line
      claim, so it stays unfound.
    * **a copula joins the anchor to the cite that follows it.** "…the source project" at 15468 is genuinely p.21"
      (`fix-log-scenario.md:453-454`) makes `at 15468` the predicate of p.21, and taking it for the p.24 sixty
      characters earlier convicts a correct line. A comma is not a copula: `:1307-1308` runs "p.22 for the baseline
      copy at / 15534-15536, p.25 for the superuser FAQ at 15687", where each item carries its own anchor and the
      first one belongs backwards. A cite that has its own anchor between the two is likewise left alone.
    * **a `Page N of M` footer phrase between them makes the anchor that footer's line.** `fix-log-scenario.md:1008`
      reads "…inside the p.25 band the sweep / measured — `Page 24 of 61` footer at 15665…", and adopting `at 15665`
      for the p.25 above it turns a correct sentence into a red.

    `require_resolve` keeps its meaning too: outside the audit log, a form that is not the keyword form counts only
    when the corpus actually has one of the lines it names.
    """
    own_raw = lines[idx - 1].rstrip("\r")
    own = strip_marker(own_raw)
    # `strip_marker` shortens a line by the width of its marker, so the caller's column is not the stripped column.
    # The cite's *ordinal* on the line is, because a marker only ever precedes the text.
    raw_cites = list(CITE.finditer(own_raw))
    ordinal = next((i for i, c in enumerate(raw_cites) if c.start() == m.start()), None)
    own_cites = list(CITE.finditer(own))
    if ordinal is None or ordinal >= len(own_cites):
        return None
    cite = own_cites[ordinal]
    cited, cited_to = int(m.group(1)), int(m.group(2)) if m.group(2) else int(m.group(1))
    if not (0 <= idx < len(lines)) or not lines[idx].strip() or STRUCTURAL.match(lines[idx]):
        return None
    next_t = strip_marker(lines[idx].rstrip("\r"))
    joined = own + " " + next_t
    edge = len(own)
    am = anchor_for(joined, cite.start(), list(CITE.finditer(joined)), patterns)
    if am is None:
        return None
    cut = am.start() < edge < am.end()
    if not (am.start() >= edge or cut):
        return None
    if cut and not re.match(r"\s*(?:corpus(?:\s+lines?)?|at(?:\s+lines?)?)\s", am.group(0), re.I):
        return None
    if sentence_breaks(joined[cite.end():am.start()]):
        return None
    # A prose anchor states where something *sits*, so when a cite follows it inside the same sentence the anchor is
    # that cite's predicate, not ours: `fix-log-scenario.md:453-454` runs "…are genuinely p.24, and the merge /
    # procedure's "need superuser access to the source project" at 15468 is genuinely p.21", where `at 15468` proves
    # p.21 and taking it for p.24 by pure precedence convicts a correct line. A parenthesised anchor is the other
    # form — a bracketed aside annotates the claim it *follows* — so `scenario_diff.py:253-254` keeps its
    # "(15508-15509)" for the p.22 that opens the sentence.
    hits = sorted([h for pat in patterns for h in pat.finditer(joined)], key=lambda h: h.start())
    if ANCHOR.match(am.group(0)):
        for c in CITE.finditer(joined):
            if c.start() < am.end():
                continue
            tail = joined[am.end():c.start()]
            if sentence_breaks(tail) or not COPULA.search(tail):
                continue
            if any(h is not am and am.end() <= h.start() < c.start() for h in hits):
                continue        # that cite carries its own anchor, so ours is not its predicate
            return None         # `at 15468 is genuinely p.21`: the anchor is the neighbour's predicate
    # The same signal one step earlier: a `Page N of M` footer phrase between the cite and the anchor makes the
    # anchor that footer's measurement. `fix-log-scenario.md:1008-1009` reads "…inside the p.25 band the sweep /
    # measured — `Page 24 of 61` footer at 15665…", and adopting `at 15665` for p.25 turns a correct sentence red.
    if any(int(pg) not in range(cited, cited_to + 1)
           for pg in FOOTER.findall(joined[cite.end():am.start()])):
        return None
    if require_resolve and not ANCHOR.search(am.group(0)) and not any(
            corpus.page_of_line(int(n)) for n in re.findall(r"\d{4,5}", am.group(0))):
        return None
    return am


def in_range(pages, cited, cited_to):
    """True when the phrase is printed on a page inside the cited range; a bare cite is a one-page range.

    v2's test was `p_ <= cited <= max(p_, cited_to) and p_ <= cited_to or cited <= p_ <= cited_to`, whose first
    clause is satisfied by *any* phrase page at or below the cited page: a cite of p.20 whose sentence prints on
    p.19 passes. The agreement test was monotone, so every cite numbered above the truth agreed. This is measured,
    not inferred — the control `quote-on-line-disagrees` is exactly that case and v2 answers AGREE.
    """
    return any(cited <= p_ <= cited_to for p_ in pages if p_)


def judge_anchor(corpus, cited, cited_to, hint_size, m):
    """Decide a cite from the corpus line(s) the cite itself names, using the sheet's footer.

    A parenthesised line set like `(15542, 15544)` claims both lines, so the endpoints are the min and max of every
    number in the match rather than the two capture groups; a single line repeats itself.
    """
    nums = sorted({int(n) for n in re.findall(r"\d{4,5}", m.group(0))})
    a, b = nums[0], nums[-1]
    owners = [corpus.page_of_line(n) for n in (a, b)]
    if any(o is None for o in owners):
        return "ANCHOR-OUTSIDE", [(n, o[0] if o else None, o[1] if o else None) for n, o in zip((a, b), owners)]
    pages = {o[0] for o in owners}
    sizes = {o[1] for o in owners}
    hits = [(n, o[0], o[1]) for n, o in zip((a, b), owners)]
    if hint_size is not None and hint_size not in sizes:
        return "OTHER-DOC", hits
    if in_range(pages, min(cited, cited_to), max(cited, cited_to)):
        return "ANCHOR-AGREE", hits
    if len(sizes) > 1:
        return "AMBIGUOUS", hits
    return "ANCHOR-DISAGREE", hits


def judge(corpus, cited, cited_to, hint_size, hits):
    """v2's verdict, kept byte-for-byte as SC-21 ran it, defects included, so the baseline is reproducible."""
    scope = [h for h in hits if hint_size is None or h[2] == hint_size]
    if not scope:
        return "OTHER-DOC", hits
    pages = {h[1] for h in scope if h[1]}
    if any(p_ <= cited <= max(p_, cited_to) and p_ <= cited_to or cited <= p_ <= cited_to for p_ in pages):
        return "AGREE", scope
    if len({h[2] for h in scope}) > 1:
        return "AMBIGUOUS", scope
    return "DISAGREE", scope


def judge3(corpus, cited, cited_to, hint_size, hits):
    """The scope rules of v2 with the range test repaired: the phrase must be printed where the cite says it is."""
    scope = [h for h in hits if hint_size is None or h[2] == hint_size]
    if not scope:
        return "OTHER-DOC", hits
    pages = {h[1] for h in scope if h[1]}
    if in_range(pages, min(cited, cited_to), max(cited, cited_to)):
        return "AGREE", scope
    if len({h[2] for h in scope}) > 1:
        return "AMBIGUOUS", scope
    return "DISAGREE", scope


def classify(corpus, lines, records, idx, m, hint_size, rule, patterns=(ANCHOR,), require_resolve=False):
    """(kind, phrase, hits, quote-key) for one cite occurrence under one pairing rule.

    `v2` is SC-21's checker unchanged; `v2r` is the same window-first pairing with only the range test repaired, so
    the two defects are attributed separately instead of being credited to whichever rewrite shipped them together.
    `v3` is the shipped rule; `v4` is `v3` with one addition — when a cite has no anchor of its own, ownership is
    re-decided over the sentence window the cite occupies (its line plus whichever immediate neighbour continues it).
    Every other step (hint, candidates, sharing) is shared.

    `require_resolve` guards the bare parenthetical anchor outside the audit log. In prose `(15437-15440)` is only
    ever a sheet line, but in code a parenthesised four-digit pair can be an ordinary number, so outside `.md` the
    form counts only when at least one of its numbers is a line the corpus actually has. The keyword form
    ("corpus 999999") is an explicit claim and is always judged, including when it names a line that does not exist.
    """
    cited, cited_to = int(m.group(1)), int(m.group(2)) if m.group(2) else int(m.group(1))
    test = judge3 if rule != "v2" else judge
    if rule in ("v3", "v4"):
        am = anchor_for(lines[idx - 1], m.start(), list(CITE.finditer(lines[idx - 1])), patterns)
        if am is not None and require_resolve and not ANCHOR.search(am.group(0)):
            if not any(corpus.page_of_line(int(n)) for n in re.findall(r"\d{4,5}", am.group(0))):
                am = None
        if am is None and rule == "v4":
            am = anchor_for_v4(lines, idx, m, patterns, corpus, require_resolve)
        if am:
            kind, hits = judge_anchor(corpus, cited, cited_to, hint_size, am)
            return kind, am.group(0), hits, None
        cand = candidates_v3(records, lines, idx, m.start(), m.end())
    else:
        cand = candidates_v2(lines, idx)
    for q, key in cand:
        if "Page " in q:
            continue
        found = corpus.occurrences(q)
        if found:
            kind, scope = test(corpus, cited, cited_to, hint_size, found)
            return kind, q, scope, key
    has_quote = any(QUOTE.search(l) for l in lines[max(0, idx - 5):min(len(lines), idx + 4)])
    return ("NOT-IN-CORPUS" if has_quote else "NO-QUOTE"), None, [], None


def hint_v2(lines, idx):
    """v2's booklet rule, kept as SC-21 ran it: line first, then a nine-line window cut to 200 characters."""
    h = HINT.search(lines[idx - 1]) or HINT.search(" ".join(lines[max(0, idx - 5):idx + 4])[:200])
    return int(h.group(1)) if h else None


def hint_for(sizes, lines, idx, cite_end):
    """The booklet this cite itself claims: an `of NNN` on the cite's own line, after it.

    v2 searched a nine-line window, which makes a neighbour's footer this cite's booklet claim. Two measured cases
    pull in opposite directions and both go away when the hint is cite-local. `docs/audit/fix-log-scenario.md:1296`
    writes "p.112 of 187" and v2's `[:200]` cut severed the number mid-digit, so the window yielded "of 1" and
    `judge` rejected a *correct* anchor as another document. `src/construction_pm/scenario_merge.py:47` heads its
    bullet "(p.113, p.22, p.23, p.25)" two lines under prose that mentions `Page 23 of 61`, and inheriting 61 turned
    four CSH cites into OTHER-DOC. A cite that names no booklet is judged against whichever booklet prints the
    phrase, and a phrase at home in two booklets is already `AMBIGUOUS`. Numbers the corpus never prints as a footer
    are ignored, so prose like "3 of 4 columns" cannot masquerade as a booklet.
    """
    for m in HINT.finditer(lines[idx - 1]):
        if m.start() >= cite_end and int(m.group(1)) in sizes:
            return int(m.group(1))
    return None


def in_code_span(line, pos):
    """True when `pos` sits inside a markdown inline-code span, which is a mention of a cite and not a citation.

    `docs/audit/fix-log-scenario.md:1107` tabulates how many times each string appears in a source file — "`p.23`
    — 2, `p.22` — 2" — and pairing those mentions with the prose sentence of the neighbouring row is what produced
    four of v3's six DISAGREE rows. A backtick-delimited run quotes a string; it does not vouch for a page.
    """
    return any(m.start() <= pos < m.end() for m in CODE.finditer(line))


def scan(corpus, root, rule):
    files = []
    for sub in SUBS:
        d = os.path.join(root, sub)
        if not os.path.isdir(d):
            continue
        for dirpath, dirnames, filenames in os.walk(d):
            for name in sorted(filenames):
                if not name.endswith((".py", ".ts", ".tsx", ".mjs", ".md")):
                    continue
                if "scenario" not in name and "e2e" not in name and "reflection" not in name:
                    continue
                if sub == "docs/audit" and name != "fix-log-scenario.md":
                    continue
                files.append(os.path.join(dirpath, name))
    if len(files) < 20:
        raise SystemExit("ABORT only %d files in scope — the surface moved and the census would be vacuous" % len(files))
    rows = []
    skipped = 0
    for path in files:
        rel = os.path.relpath(path, root).replace(chr(92), "/")
        text = read_text(path)
        lines = text.split(chr(10))
        records = quote_records(lines)
        patterns = (ANCHOR, ANCHOR_MD)
        frows = []
        for idx, line in enumerate(lines, 1):
            if rel.endswith(".md") and idx < 2:
                continue
            raw = list(CITE.finditer(line))
            cites = [c for c in raw if not (rel.endswith(".md") and in_code_span(line, c.start()))]
            skipped += len(raw) - len(cites)
            for m in cites:
                cited = int(m.group(1))
                cited_to = int(m.group(2)) if m.group(2) else cited
                if not (1 <= cited <= 400):
                    continue
                hint_size = (hint_for(corpus.sizes, lines, idx, m.end()) if rule in ("v3", "v4") else hint_v2(lines, idx))
                kind, phrase, hits, qkey = classify(corpus, lines, records, idx, m, hint_size, rule, patterns,
                                              require_resolve=not rel.endswith(".md"))
                frows.append({"kind": kind, "rel": rel, "line": idx, "cited": cited, "cited_to": cited_to,
                              "hint": hint_size, "phrase": phrase, "hits": hits, "ncites": len(cites), "qkey": qkey})
        if rule in ("v3", "v4"):
            share_quotes(frows)
        rows.extend(frows)
    return files, rows, skipped


def share_quotes(frows):
    """One corpus sentence vouches for one cite — the nearest — and cannot convict the others that reached for it.

    This is the group defect in its general shape. `scenario_merge.py:47` puts four cites in one parenthetical and
    one quotation two lines below; `projects-scenario-e2e.mjs:1552-1554` puts a CSH cite and a p.20 cite around one
    menu quotation. A per-cite rule still hands every one of them the same phrase, so the phrase either condemns
    three correct cites or excuses four unsupported ones. `GROUP` names the situation instead of choosing: the owner
    is the cite the corpus supports, and each sibling carries the owner's address so the fix-log can decide it from
    the sheet rather than from the checker.
    """
    by_quote = {}
    for r in frows:
        if r["kind"].startswith("ANCHOR") or not r["phrase"]:
            continue
        # Keyed on the quotation itself — where its marks sit in the file — and not on its text. The same Help
        # sentence is quoted in a dozen places across a 1,300-line log, and an AGREE in one of them says nothing
        # about a cite in another; four cites in one parenthetical reaching one open-quote/close-quote pair is the
        # situation a group actually describes. `distant-owner-must-not-launder` and `all-members-wrong` pin both.
        by_quote.setdefault(r["qkey"], []).append(r)
    for qkey, group in by_quote.items():
        if len(group) < 2:
            continue
        owners = [g for g in group if g["kind"] == "AGREE"]
        if not owners:
            continue
        owner = owners[0]
        for g in group:
            g["shared"] = len(group)
            if g["kind"] in ("DISAGREE", "AMBIGUOUS", "OTHER-DOC"):
                g["kind"] = "GROUP"
                g["owner"] = "%s:%d p.%d" % (owner["rel"], owner["line"], owner["cited"])


def tally(rows):
    out = {}
    for r in rows:
        out[r["kind"]] = out.get(r["kind"], 0) + 1
    return out


def main():
    # The report prints em dashes and Persian-free ASCII alike, but on Windows a redirected stdout is cp1252 with
    # CRLF translation, which turns the committed artifacts into a different file on every run. Pin both.
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--compare", action="store_true")
    ap.add_argument("--show", default="")
    a = ap.parse_args()
    corpus = Corpus(os.path.join(a.root, "docs", "reference", "help", "engineering-v26", "pages.txt"))
    files3, rows3, skip3 = scan(corpus, a.root, "v3")
    t3 = tally(rows3)
    print("root", a.root)
    print("scanned files %d | cites %d | markdown code-span mentions skipped %d"
          % (len(files3), len(rows3), skip3))
    for k in sorted(t3, key=lambda x: -t3[x]):
        print("  %-14s %d" % (k, t3[k]))
    print()
    for r in rows3:
        if r["kind"] in ("DISAGREE", "ANCHOR-DISAGREE", "ANCHOR-OUTSIDE", "OTHER-DOC", "AMBIGUOUS", "GROUP"):
            print("%-15s %s:%d cites p.%d%s%s | %s | hits %s%s"
                  % (r["kind"], r["rel"], r["line"], r["cited"],
                     ("-" + str(r["cited_to"])) if r["cited_to"] != r["cited"] else "",
                     (" hint/of " + str(r["hint"])) if r["hint"] else "", show(r["phrase"]),
                     ", ".join("l%d:p%s/%s" % h for h in r["hits"][:4]),
                     (" | owner " + r["owner"]) if r.get("owner") else ""))
    if a.compare:
        files2, rows2, skip2 = scan(corpus, a.root, "v2")
        t2 = tally(rows2)
        files_r, rows_r, skip_r = scan(corpus, a.root, "v2r")
        tr = tally(rows_r)
        print()
        print("=== v2r (SC-21 pairing, range test repaired) — isolates the judge defect ===")
        print("scanned files %d | cites %d" % (len(files_r), len(rows_r)))
        for k in sorted(tr, key=lambda x: -tr[x]):
            print("  %-14s %d" % (k, tr[k]))
        print()
        print("=== v2 (window-first pairing) over the same tree ===")
        print("scanned files %d | cites %d | markdown code-span mentions skipped %d"
          % (len(files2), len(rows2), skip2))
        for k in sorted(t2, key=lambda x: -t2[x]):
            print("  %-14s %d" % (k, t2[k]))
        key = lambda r: (r["rel"], r["line"], r["cited"], r["cited_to"])

        def by_occurrence(rows):
            """One entry per cite *occurrence*: a line can repeat the same page, and a table keyed by the page pair
            silently compares the first row of one file against the second of the other."""
            seen, out = {}, {}
            for r in rows:
                k = key(r)
                i = seen.get(k, 0)
                seen[k] = i + 1
                out[k + (i,)] = r
            return out

        o2, o3 = by_occurrence(rows2), by_occurrence(rows3)
        if set(o2) != set(o3):
            raise SystemExit("ABORT the two rules disagree about which cites exist (%d vs %d keys) — the "
                             "comparison would be between different populations" % (len(o2), len(o3)))

        def delta(oa, ob):
            """Verdict changes matched occurrence by occurrence, never by sorted-kind coincidence."""
            out = {}
            for k in sorted(oa):
                x, y = oa[k]["kind"], ob[k]["kind"]
                if x != y:
                    out.setdefault((x, y), []).append(k)
            return out

        moved = delta(o2, o3)
        print()
        print("=== class changes, per cite (%d of %d) ===" % (sum(len(v) for v in moved.values()), len(o2)))
        for (x, y), ks in sorted(moved.items(), key=lambda kv: -len(kv[1])):
            print("%-15s -> %-15s %d" % (x, y, len(ks)))
        print()
        for (x, y), ks in sorted(moved.items()):
            if y.endswith("AGREE") or x in ("DISAGREE", "ANCHOR-DISAGREE"):
                for k in ks[:40]:
                    r3 = o3[k]
                    print("  %-14s -> %-14s %s:%d cites p.%d | v3 evidence %r | hits %s"
                          % (x, y, k[0], k[1], k[2], show(r3["phrase"], 44),
                             ", ".join("l%d:p%s/%s" % h for h in r3["hits"][:2])))
        files4, rows4, skip4 = scan(corpus, a.root, "v4")
        t4 = tally(rows4)
        print()
        print("=== v4 (v3 plus the adjacent-line anchor) over the same tree ===")
        print("scanned files %d | cites %d | markdown code-span mentions skipped %d"
              % (len(files4), len(rows4), skip4))
        for k in sorted(t4, key=lambda x: -t4[x]):
            print("  %-14s %d" % (k, t4[k]))
        o4 = by_occurrence(rows4)
        if set(o4) != set(o3):
            raise SystemExit("ABORT v4 changed which cites exist (%d vs %d keys) — it may only change verdicts"
                             % (len(o4), len(o3)))
        moved4 = delta(o3, o4)
        print()
        print("=== v3 -> v4 class changes, per cite (%d of %d) ===" % (sum(len(v) for v in moved4.values()), len(o3)))
        for (x, y), ks in sorted(moved4.items(), key=lambda kv: -len(kv[1])):
            print("%-15s -> %-15s %d" % (x, y, len(ks)))
        print()
        for (x, y), ks in sorted(moved4.items()):
            for k in ks:
                r4 = o4[k]
                print("  %-14s -> %-14s %s:%d cites p.%d | v4 anchor %r | hits %s"
                      % (x, y, k[0], k[1], k[2], show(r4["phrase"], 44),
                         ", ".join("l%d:p%s/%s" % h for h in r4["hits"][:2])))
    if a.show:
        print()
        print("=== requested sites, both rules ===")
        files2, rows2, skip2 = scan(corpus, a.root, "v2")
        want = {}
        for spec in a.show.split(","):
            rel, ln = spec.rsplit(":", 1)
            want.setdefault(rel, set()).add(int(ln))
        for rule, rows in (("v2", rows2), ("v3", rows3)):
            for r in rows:
                if r["rel"] in want and r["line"] in want[r["rel"]]:
                    print("%s %-15s %s:%d cites p.%d | %r | hits %s"
                          % (rule, r["kind"], r["rel"], r["line"], r["cited"], show(r["phrase"], 44),
                             ", ".join("l%d:p%s/%s" % h for h in r["hits"][:3])))


if __name__ == "__main__":
    sys.exit(main())
