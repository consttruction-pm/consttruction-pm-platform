"""SC-27: the plural cite form, read by the shipped pipeline rather than re-implemented.

`docs/audit/fix-log-scenario.md`'s SC-26 entry closes by naming what that unit did not do: `CITE` in the committed
checker is `\\bp\\.\\s?(\\d{1,3})...`, and between the two `p` characters of `pp.24-25` there is no word boundary, so
every plural citation in the walked surface is invisible to it. This module widens exactly that prefix to
`p{1,2}\\.` and nothing else.

Why patching rather than a second implementation: `scan()` and `classify()` read the module-global `CITE`, so the
plural rule is *the shipped rule* with one pattern replaced. Per-line quote pairing (`candidates_v3`), the
markdown code-span skip (`in_code_span`), the booklet-size hint (`hint_for`), the anchor notations and the
one-sentence-vouches-one-cite grouping (`share_quotes`) all stay the committed code, which is what makes the
comparison in `check-pp-widening.py` a measurement instead of an opinion about a rewrite.

What is deliberately not added here is the spelled-out form `pages 281-284`, which `measure-pp-form.py` finds in
two docstrings (`src/construction_pm/scenario_api.py:8`, `src/construction_pm/scenario_repository.py:4`). Those
numbers are EPPM user-manual pages, not Engineering booklet pages: reading them against this corpus would convict
two sentences that are correct in their own document, so the rule declines to see them and the entry says so.

Usage: py -3 enumerate-cites-pp.py <worktree-root> [--corpus path] [--show]
"""
import importlib.util
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8", newline="\n")

HERE = os.path.dirname(os.path.abspath(__file__))
CHECKER = os.path.normpath(os.path.join(HERE, "..", "sc22-citation-pairing-2026-12-13", "enumerate-cites3.py"))
DEFAULT_CORPUS = os.path.normpath(os.path.join(HERE, "..", "..", "..", "reference", "help", "engineering-v26",
                                               "pages.txt"))

# The only widening this unit claims: the plural of the shipped prefix. `p.` matches exactly as before, `pp.` is
# newly visible, and the range tail accepts the plural on its right side too (`pp.24-pp.25`).
CITE_PP = re.compile(r"\bp{1,2}\.\s?(\d{1,3})(?:\s?-\s?(?:p{1,2}\.\s?)?(\d{1,3}))?\b")


def load_checker(path=CHECKER):
    if not os.path.isfile(path):
        raise SystemExit("ABORT no committed checker at %s" % path)
    spec = importlib.util.spec_from_file_location("cites3", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def key(row):
    """Identity of a row as the census reports it: a file, a line, and the page range it claims."""
    return (row["rel"], row["line"], row["cited"], row["cited_to"])


def census(ck, corpus, root, plural):
    """Run one checker over one tree. `plural=False` uses the committed pattern, `True` uses CITE_PP.

    The module attribute is restored in a finally block because the same process holds both checkers, and a
    leaked patch would make the baseline of the next measurement the thing it is supposed to be compared with.
    """
    shipped = ck.CITE
    ck.CITE = CITE_PP if plural else shipped
    try:
        return ck.scan(corpus, root, "v3")
    finally:
        ck.CITE = shipped


def diff(base_rows, pp_rows):
    """The three quantities the widening gate is allowed to claim: added, dropped, and re-verdicted."""
    bkeys = {key(r) for r in base_rows}
    added = [r for r in pp_rows if key(r) not in bkeys]
    dropped = [r for r in base_rows if key(r) not in {key(x) for x in pp_rows}]
    before, after = {}, {}
    for r in base_rows:
        before.setdefault((r["rel"], r["line"], r["cited"]), []).append(r["kind"])
    for r in pp_rows:
        after.setdefault((r["rel"], r["line"], r["cited"]), []).append(r["kind"])
    moved = [(k, before[k], after[k]) for k in before if k in after and before[k] != after[k]]
    return added, dropped, moved


def main():
    root = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.getcwd()
    corpus_path = DEFAULT_CORPUS
    if "--corpus" in sys.argv:
        corpus_path = sys.argv[sys.argv.index("--corpus") + 1]
    if not os.path.isfile(corpus_path):
        raise SystemExit("ABORT no v26 corpus at %s" % corpus_path)
    ck = load_checker()
    corpus = ck.Corpus(corpus_path)
    f0, rows0, skip0 = census(ck, corpus, root, False)
    f1, rows1, skip1 = census(ck, corpus, root, True)
    added, dropped, moved = diff(rows0, rows1)
    print("tree %s" % root)
    print("committed rule : %d files | %d rows | %d skipped mentions" % (len(f0), len(rows0), skip0))
    print("plural rule    : %d files | %d rows | %d skipped mentions" % (len(f1), len(rows1), skip1))
    print("added %d | dropped %d | existing verdicts moved %d" % (len(added), len(dropped), len(moved)))
    for k, a, b in moved:
        print("   MOVED %s:%s p.%s  %s -> %s" % (k[0], k[1], k[2], a, b))
    if "--show" in sys.argv or added:
        print("\nnewly visible citations, with the verdict the sheet gives them:")
        for r in sorted(added, key=lambda r: (r["rel"], r["line"])):
            print("  %-52s:%-5d pp.%s-%s  %-13s hint=%s  %s"
                  % (r["rel"], r["line"], r["cited"], r["cited_to"], r["kind"], r["hint"],
                     (r["phrase"] or "").replace("\n", " ")[:70]))
        tally = {}
        for r in added:
            tally[r["kind"]] = tally.get(r["kind"], 0) + 1
        print("tally of the added rows:", tally)
    return 0


if __name__ == "__main__":
    sys.exit(main())
