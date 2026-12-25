"""Check the citations ADM-004o's BOOKING wrote, using ADM-004o's own resolver.

`pin_cites.py` scans the code files this unit ships: their comments may not carry a head sha or a
run-dependent tally, and every path:line inside them has to land on real code. The booking prose is
the opposite case - the decision register and the acceptance matrix MUST name a run id and a head, and
their cites sit in table rows and wrapped paragraphs rather than in comments - so those files are not
in `FILES`. Dropping them would mean the sentences with the most cites in this unit are the only ones
nobody read.

The input is the four booked passages themselves, not a diff: a diff answers "what changed since some
head", which is a different question after a merge and would drag another unit's prose into this unit's
verdict. Each passage is located by its own heading or key, so the instrument still works on the landed
tree. Resolution and span checking come from `pin_cites`, so there is one implementation of "where does
this cite point" and one of "is that span real". Two shapes the code scan never answers:

  * a table row is one physical line carrying a dozen cites, so a bare `:1559` must continue the
    nearest PRECEDING file and not the last one the line happens to mention - matches are walked in
    position order rather than in two passes;
  * prose wraps, so a bare cite at the head of a line continues the file named on the line above -
    each passage is scanned as one stream.

It applies no sha/tally rules on purpose: a booking row that names its run and head is the point.

Used by: `py -3 -u pin_booked_cites.py` after apply_docs.py and apply_booking.py, and
`py -3 -u pin_booked_cites.py --selftest` to prove the locators and the checks can both fail.
Exit: 0 = every cite in the booked prose resolves onto non-empty content; 1 = at least one does not.
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.stdout.reconfigure(encoding="utf-8")

import pin_cites as pc  # noqa: E402  the resolver this unit already trusts

RUN = "51713107562"


def read(rel):
    return (pc.REPO / rel).read_bytes().decode("utf-8").replace("\r\n", "\n").split("\n")


def passages():
    """The four booked passages, each located by a key only this unit's booking writes."""
    out = []

    reg = read("docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md")
    start = [i for i, l in enumerate(reg) if l.startswith("### D-723 - ADM-004o")]
    assert len(start) == 1, "expected exactly one D-723 entry, found %d" % len(start)
    end = start[0] + 1
    while end < len(reg) and not reg[end].startswith("## Rules this register keeps"):
        end += 1
    out.append(("decision register D-723", reg[start[0]:end]))

    mat = read("docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md")
    rows = [l for l in mat if l.startswith("| 2026-12-25 | ADM-004o ")]
    assert len(rows) == 1, "expected exactly one ADM-004o matrix row, found %d" % len(rows)
    out.append(("acceptance matrix ADM-004o row", rows))

    ver = read("docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv")
    booked = [l for l in ver[1:] if l.strip() and ("github-actions run " + RUN in l)]
    assert len(booked) == 3, "expected three booked verdict rows, found %d" % len(booked)
    out.append(("three help-topic verdict rows", booked))

    cen = read("docs/qa/tools/v26-help-parity-audit/line5-closure-census.mjs")
    at = [i for i, l in enumerate(cen) if '"adm004o-user-prefs-email-wizard-startup-v26": "6",' in l]
    assert len(at) == 1, "expected one ADM-004o census pin, found %d" % len(at)
    back = at[0] - 1
    while back >= 0 and cen[back].strip().startswith("//"):
        back -= 1
    out.append(("census pin block", cen[back + 1:at[0] + 1]))
    return out


def scan(blocks):
    """Resolve and span-check every cite in the given passages. Returns (counters, problems)."""
    problems = []
    tally = dict(code=0, located=0, contested=0, bare_continued=0, bare_unchecked=0, lines=0)
    for label, block in blocks:
        tally["lines"] += len(block)
        text = re.sub(r"\b20\d{2}-\d{2}-\d{2}\b", "DATE", "\n".join(block))
        last, last_cited = None, ""
        events = [(m.start(), "cite", m) for m in pc.CITE.finditer(text)]
        events += [(m.start(), "bare", m) for m in pc.BARE.finditer(text)]
        for _, kind, match in sorted(events, key=lambda e: e[0]):
            if kind == "cite":
                cited, a, b = match.group("file"), int(match.group("a")), match.group("b")
                ext = cited.rsplit(".", 1)[1]
                tag = "%s -> %s:%d%s" % (label, cited, a, "" if b is None else f"-{b}")
                target, how = pc.resolve(cited)
                if target is None:
                    if ext in pc.DOC_EXT and how.startswith("contest"):
                        tally["contested"] += 1   # a corpus basename held in several copies
                        last = None
                        continue
                    problems.append(f"{tag}: {how}")
                    last = None
                    continue
                if ext in pc.DOC_EXT:
                    tally["located"] += 1
                else:
                    tally["code"] += 1
                last, last_cited = target, cited
                pc.check_span(tag, target, a, int(b) if b else a, problems)
                continue
            a, b = int(match.group("a")), match.group("b")
            if last is None:
                tally["bare_unchecked"] += 1      # a number with no file named before it here
                continue
            tally["bare_continued"] += 1
            pc.check_span("%s -> bare %s:%d%s" % (label, last_cited, a, "" if b is None else f"-{b}"),
                          last, a, int(b) if b else a, problems)
    return tally, problems


def selftest() -> int:
    """Each locator and each check must be able to fail, or the green above means nothing."""
    fails = []

    tally, problems = scan(passages())
    if problems or tally["code"] < 15:
        fails.append("the booked passages themselves do not scan clean (%d code cites, %d problem(s))"
                     % (tally["code"], len(problems)))

    original = globals()["read"]

    def locator_refuses(rel, transform, want, why):
        """Re-run the locators over one tampered file: a locator that cannot miss must be proven to miss."""
        def fake(name):
            lines = original(name)
            return transform(lines) if name == rel else lines
        globals()["read"] = fake
        try:
            passages()
            got, ok = "no refusal raised", False
        except AssertionError as exc:
            got, ok = str(exc), (want in str(exc))
        finally:
            globals()["read"] = original
        print("LOCATOR %-26s %s" % (rel.rsplit("/", 1)[-1],
                                    "refused: " + got[:74] if ok else "WRONG/NO REFUSAL: " + got[:74]))
        if not ok:
            fails.append(why)

    # 1. a booked passage that is simply gone must stop the run, not scan fewer lines silently.
    locator_refuses("docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md",
                    lambda b: [l for l in b if not l.startswith("### D-723")],
                    "expected exactly one D-723 entry", "a missing D-723 heading was accepted")
    # 2. the same row booked twice is a row booked wrongly.
    locator_refuses("docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md",
                    lambda b: b + [l for l in b if l.startswith("| 2026-12-25 | ADM-004o ")],
                    "expected exactly one ADM-004o matrix row", "a duplicated matrix row was accepted")
    # 3. a verdict row that lost its run citation is an unbooked row wearing a booked file's clothes.
    locator_refuses("docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv",
                    lambda b: [l.replace("github-actions run " + RUN, "isolated-log") if i == 114 else l
                               for i, l in enumerate(b)],
                    "expected three booked verdict rows", "a verdict row with no run citation still counted")
    # 4. a census pin whose scenario count moved is exactly what the pin exists to catch.
    locator_refuses("docs/qa/tools/v26-help-parity-audit/line5-closure-census.mjs",
                    lambda b: [l.replace('"adm004o-user-prefs-email-wizard-startup-v26": "6",',
                                         '"adm004o-user-prefs-email-wizard-startup-v26": "5",') for l in b],
                    "expected one ADM-004o census pin", "the census pin was located without its pinned count")

    # 5. cites the locators cannot see. The blank line is read out of the file rather than guessed, so
    #    the plant states a fact about the tree instead of a fact about this script.
    prefs = "apps/web/src/workspace-user-preferences.ts"
    blank = next(i for i, l in enumerate(original(prefs), 1) if not l.strip())
    for tag, block, want in (
        ("nonexistent file", ["see workspace-teleportation.ts:40-44 for the mechanism"], "absent"),
        ("span past end", ["see %s:99999-100000" % prefs], "falls outside"),
        ("blank-line span", ["see %s:%d-%d" % (prefs, blank, blank)], "empty or comment-only"),
    ):
        _, probs = scan([("planted " + tag, block)])
        hit = [p for p in probs if want in p]
        print("CHECK   %-26s %s" % (tag, "refused: " + hit[0][:74] if hit else "NOT REFUSED"))
        if not hit:
            fails.append("the instrument stayed quiet about a planted " + tag)

    # 6. the positional rule: a bare span continues the NEAREST preceding file. Both plants are row 116's
    #    real shape - dialogs.ts:1198-1220 plus its guard, then the preferences module plus a bare span -
    #    so the second plant is not a hypothetical: it is the booked sentence with the two file names
    #    swapped, which is the defect this scan was written to catch. dialogs.ts holds 5062 lines and
    #    workspace-user-preferences.ts 555, so a bare :1559 can only continue the first, and an instrument
    #    that picked the other file by line order rather than by position would have to say so.
    both = [
        "the panels come from apps/web/src/workspace-dialogs.ts:1198-1220, and the guard is at :1559,",
        "while the preference keys are at %s:194-206 and :472." % prefs,
    ]
    _, probs = scan([("planted ordering", both)])
    swapped = [
        "the panels come from %s:194-206, and the guard is at :1559," % prefs,
        "while the preference keys are at apps/web/src/workspace-dialogs.ts:1198-1220 and :472.",
    ]
    _, wrong = scan([("planted swap", swapped)])
    print("CHECK   %-26s %s" % ("bare continuation",
                                "resolved both files from their own prose" if not probs
                                else "refused: " + probs[0][:74]))
    print("CHECK   %-26s %s" % ("same prose, files swapped",
                                "refused: " + wrong[0][:74] if wrong else "NOT REFUSED - the plant is vacuous"))
    if probs:
        fails.append("the positional continuation misfiled a bare span")
    if not wrong or "falls outside" not in wrong[0]:
        fails.append("a bare span attributed to the wrong module was not refused")

    print("selftest: 4 locator falsifications and 4 check falsifications exercised")
    for f in fails:
        print("SELFTEST " + f)
    return 1 if fails else 0


def main() -> int:
    pc.build_index()
    if "--selftest" in sys.argv:
        return selftest()
    blocks = passages()
    tally, problems = scan(blocks)
    print("%d booked line(s) over %d passages: %d code cite(s) and %d located doc/corpus cite(s) span-checked, "
          "%d corpus basename(s) held in several copies, %d bare span(s) continuing the nearest preceding cite, "
          "%d bare number(s) left unchecked"
          % (tally["lines"], len(blocks), tally["code"], tally["located"], tally["contested"],
             tally["bare_continued"], tally["bare_unchecked"]))
    for p in problems:
        print("CITE  " + p)
    if problems:
        print("BOOKED-CITES RED: %d problem(s)" % len(problems))
        return 1
    print("BOOKED-CITES ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
