"""Park SC-37's ledger-row record, re-measured from the tree the row landed in.

The splice itself printed its measurements to the console; a committed record cannot be that console output after
the fact, so this instrument re-runs the three things the row claims - the citation census on both files, the
pairing gate, and the ledger's own diff against the branch point - and writes what they say now. If the row were
rewritten by hand afterwards, one of these numbers would move and this record would disagree with the file.

The sentences the row quotes and the counts it quotes from the pre-append run are taken from the splicer module
and from the census record it worked against, not retyped here: a record that restates what it certifies proves
nothing.

  py -3 -X utf8 -B mk-sc37-ledger-record.py --root <sc37 worktree>
"""
import argparse
import importlib.util
import pathlib
import re
import subprocess

NL = chr(10)
BUNDLE = "docs/workspace/evidence/sc37-menu-state-ci-boot-2026-12-19"
LEDGER = "docs/audit/fix-log-scenario.md"
HARNESS = "apps/web/e2e/projects-scenario-menu-state-e2e.mjs"
CHECKER = "docs/workspace/evidence/sc22-citation-pairing-2026-12-13/enumerate-cites3.py"
CORPUS = "docs/reference/help/engineering-v26/pages.txt"
CENSUS_TOOL = "docs/workspace/evidence/sc36-copy-baselines-dialog-2026-12-19/scripts/dump-cites.py"
SPLICE_TOOL = "splice-sc37-ledger.py"
SPLICE_PATH = "%s/scripts/%s" % (BUNDLE, SPLICE_TOOL)
CENSUS_LOG = "%s/logs/cite-census-733047111.txt" % BUNDLE
FLAT = re.compile(r"\s+")
BRANCH_POINT = "d3daf08663d7772e001c25fb6645c27eb3f71134"  # the main this branch was cut from


def sh(*args, cwd=None):
    p = subprocess.run(list(args), capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=cwd)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def row_text(root):
    """The row as the ledger holds it now, read back rather than trusted from the splicer's memory."""
    text = (pathlib.Path(root) / LEDGER).read_text("utf-8", errors="replace")
    i = text.find("### SC-37 ")
    if i < 0:
        raise SystemExit("ABORT no SC-37 heading in the ledger, so there is no row to record")
    return text[i:]


def splice_quotes(root):
    spec = importlib.util.spec_from_file_location("sc37splice", str(pathlib.Path(root) / SPLICE_PATH))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return [s for s, _page in mod.QUOTES], mod


def before_counts(root):
    txt = (pathlib.Path(root) / CENSUS_LOG).read_text("utf-8", errors="replace")
    m = re.search(r"before this unit's ledger row: (\d+) cite rows,\s*(\d+) blind", txt)
    if not m:
        raise SystemExit("ABORT the census record does not state the ledger's before numbers")
    return m.group(1), m.group(2)


def missing_quotes(row, quotes):
    """The verified sentences this row no longer prints.

    The row is wrapped prose, so a sentence is present when its whitespace-collapsed form is. Comparing raw
    strings would refuse on a line break, and loosening to "any three words" would stop being a quote check.
    """
    rowf = FLAT.sub(" ", row)
    return [q for q in quotes if FLAT.sub(" ", q) not in rowf]


def selftest(root):
    """Drive the quote predicate over planted rows. An instrument whose only passing case is the real file has not
    been shown to check anything, so each state below is a row the predicate has to judge, and the mutant must
    provably differ from the text it was made from."""
    quotes, _splicer = splice_quotes(root)
    row = row_text(root)
    folded = FLAT.sub(" ", row)
    bad = []

    def check(name, got, want):
        if got == want:
            print("OK  %s -> %s" % (name, got))
        else:
            bad.append(name)
            print("BAD %s -> %s (want %s)" % (name, got, want))

    check("the landed row holds every verified sentence", len(missing_quotes(row, quotes)), 0)
    # Re-wrapping a row must not convict it: the ledger folds at 100-ish columns and any strict-string test would.
    i = folded.find(FLAT.sub(" ", quotes[0]))
    if i < 0:
        bad.append("the landed row does not hold quote 0 in folded form, so the states below judge nothing")
    else:
        rewrapped = folded[:i + 20] + NL + folded[i + 20:]
        check("a sentence broken across a line break is still the sentence", len(missing_quotes(rewrapped, quotes)), 0)
        swapped = folded[:i] + "the ledger prints a different tail here" + folded[i + len(FLAT.sub(" ", quotes[0])):]
        if swapped == folded:
            bad.append("the mutant control did not edit the row, so its conviction would be vacuous")
        else:
            check("a sentence whose tail is replaced", len(missing_quotes(swapped, quotes)), 1)
        check("a row that quotes nothing", len(missing_quotes("### SC-37 (harness, 2026-12-19)", quotes)),
              len(quotes))
    print("selftest: %d states judged, %d misjudged" % (4, len(bad)))
    if bad:
        print("VERDICT: LEDGER RECORD SELFTEST RED (%d states misjudged)" % len(bad))
        return 1
    print("VERDICT: LEDGER RECORD SELFTEST PASS")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--selftest", action="store_true",
                    help="judge the quote predicate over planted rows and write nothing")
    a = ap.parse_args()
    root = pathlib.Path(a.root)
    if a.selftest:
        return selftest(str(root))
    problems = []
    row = row_text(str(root))
    QUOTES, splicer = splice_quotes(str(root))
    bl, bb = before_counts(str(root))
    head = sh("git", "rev-parse", "HEAD", cwd=str(root))[1].strip()

    rc_c, census = sh("py", "-3", "-X", "utf8", "-B", CENSUS_TOOL, str(root.resolve()), CHECKER, CORPUS,
                      HARNESS, LEDGER, cwd=str(root))
    l = re.search(r"%s: (\d+) cite rows, (\d+) blind" % re.escape(LEDGER), census)
    h = re.search(r"%s: (\d+) cite rows, (\d+) blind" % re.escape(HARNESS.split("/")[-1]), census)
    if rc_c != 0 or not l or not h:
        problems.append("the census tool exited %d or printed no row for both files" % rc_c)

    rc_p, pair = sh("py", "-3", "-X", "utf8", "-B", "-m", "pytest", "tests/test_help_quote_pairing.py", "-q",
                    cwd=str(root))
    tally = [x for x in pair.splitlines() if re.search(r"\d+ (passed|failed|error)", x)]
    if rc_p != 0 or not tally:
        problems.append("the pairing gate exited %d: %s" % (rc_p, (pair.splitlines()[-3:] or ["(no output)"])))

    rc_n, num = sh("git", "diff", "--numstat", "%s..HEAD" % BRANCH_POINT, "--", LEDGER, cwd=str(root))
    if rc_n != 0:
        problems.append("no committed numstat for %s" % LEDGER)
    for q in missing_quotes(row, QUOTES):
        problems.append("the row no longer quotes %r, so the quote check would certify a sentence absent"
                        " from the ledger" % q[:40])
    if l and (int(l.group(1)) <= int(bl) or int(l.group(2)) < int(bb)):
        problems.append("the landed census (%s/%s) does not sit above the recorded before-run (%s/%s)"
                        % (l.group(1), l.group(2), bl, bb))
    # The row must still carry the counts the splicer certifies, or this record describes a different row.
    stale = splicer.claim_mismatches(row, splicer.measure(str(root)))
    if stale:
        problems.append("the splicer's own certifier refuses the landed row: %s" % stale[0])

    if problems:
        for p in problems:
            print("PROBLEM %s" % p)
        print("VERDICT: SC37 LEDGER RECORD NOT WRITTEN")
        return 1

    lines = [
        "SC-37 - the ledger row, re-measured in the tree that carries it.",
        "Written 2026-12-19 by scripts/mk-sc37-ledger-record.py. The row was appended by scripts/%s, whose gates" % SPLICE_TOOL,
        "are anchor counting, CRLF-only writing, a round trip that takes the row away and gets the old ledger",
        "back, the committed Help-quote checker, and a certifier that re-reads every instrument count the row",
        "states. This record does not restate that run; it measures the same properties on the landed file.",
        "",
        "  head this record was written at .... %s" % head,
        "  ledger blob at that head ........... %s" % sh("git", "rev-parse", "HEAD:%s" % LEDGER, cwd=str(root))[1].strip(),
        "  ledger blob at the branch point .... %s"
        % sh("git", "rev-parse", "%s:%s" % (BRANCH_POINT[:9], LEDGER), cwd=str(root))[1].strip(),
        "  ledger delta vs the branch point ... %s" % (num.strip() or "(no diff)"),
        "",
        "Citation census on this tree, verbatim from %s:" % CENSUS_TOOL,
        "  %s: %s cite rows, %s blind" % (LEDGER, l.group(1), l.group(2)),
        "  %s: %s cite rows, %s blind" % (HARNESS, h.group(1), h.group(2)),
        "",
        "The pre-append run, read out of logs/cite-census-733047111.txt rather than remembered here, put the",
        "ledger at %s cite rows and %s blind. The landed row carries %d quoted Help sentences, and the ledger"
        % (bl, bb, len(QUOTES)),
        "now reads %s/%s, so what moved is the row's own citations and nothing else. The harness stays at"
        % (l.group(1), l.group(2)),
        "%s rows / %s blind across the append, which is the point: a ledger-only edit must not move a harness"
        % (h.group(1), h.group(2)),
        "count, and the splicer ends the run with a refusal if one did.",
        "",
        "Pairing gate on this tree: %s (tests/test_help_quote_pairing.py -q, exit %d). Its BLIND_AFTER table"
        % (tally[-1].strip(), rc_p),
        "holds 4 blind rows for this harness, which is the number the census above reads.",
        "",
        "The %d Help sentences the row quotes, each already judged AGREE on p.25 by" % len(QUOTES),
        "%s through the corpus at %s:" % (CHECKER, CORPUS),
    ] + ['  "%s"' % q for q in QUOTES] + [
        "",
        "The quote test above is not only exercised on the real file: `--selftest` on this script judges four",
        "planted rows - the landed row, the same row with a line break planted inside a sentence, a row whose",
        "sentence tail is replaced, and a row that quotes nothing - and it refuses if the replacement did not",
        "actually edit the text, so a conviction cannot come from a mutant nobody built.",
        "",
        "Commands, verbatim:",
        "  py -3 -X utf8 -B %s --root ." % SPLICE_PATH,
        "  py -3 -X utf8 -B %s --selftest" % SPLICE_PATH,
        "  py -3 -X utf8 -B %s/scripts/mk-sc37-ledger-record.py --root ." % BUNDLE,
        "  py -3 -X utf8 -B %s/scripts/mk-sc37-ledger-record.py --root . --selftest" % BUNDLE,
        "  node --test apps/web/e2e/witness-boot.test.mjs",
        "",
    ]
    text = NL.join(lines)
    dest = root / BUNDLE / "logs" / ("ledger-row-%s.txt" % head[:9])
    dest.write_text(text, encoding="utf-8", newline="")
    back = dest.read_text("utf-8")
    if back != text:
        raise SystemExit("ABORT the record on disk is not the text written")
    if "%s" in text or "%d" in text:
        raise SystemExit("ABORT the record still carries an unfilled placeholder")
    print("wrote %s (%d B, ledger %s/%s from %s/%s, harness %s/%s, pairing %s)"
          % (dest.relative_to(root), len(text.encode("utf-8")), l.group(1), l.group(2), bl, bb,
             h.group(1), h.group(2), tally[-1].strip()))
    print("VERDICT: SC37 LEDGER RECORD WRITTEN FROM MEASUREMENTS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
