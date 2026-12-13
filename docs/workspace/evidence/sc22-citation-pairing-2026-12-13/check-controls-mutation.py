"""SC-22 controls, second half: prove each rule in the checker is load-bearing.

`check-pairing-controls.py` pins what the checker must answer on twenty-one synthetic cites. This script asks the
opposite question: if a rule is removed, does anything go red? It rewrites one rule at a time in an in-memory copy
of the checker, runs the same control suite against that copy, and records the cases that fail. A mutant that the
controls do not notice is a rule the suite does not actually test, so the script exits nonzero on a silent mutant.

Run:  py check-controls-mutation.py [path-to-enumerate-cites3.py]

Exit 0 lists every mutant and the case it reddens; that pairing is the claim that the suite measures the rules and
not just the tree.
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CHECKER = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "enumerate-cites3.py")
SRC = open(CHECKER, encoding="utf-8").read()

# (name, what is being weakened, source replacement, the case that must go red)
MUTANTS = [
    ("monotone-range",
     "v2's agreement test again passes any cite numbered above the phrase's page",
     ("    return any(cited <= p_ <= cited_to for p_ in pages if p_)",
      "    return any(p_ <= cited <= max(p_, cited_to) and p_ <= cited_to or cited <= p_ <= cited_to for p_ in pages if p_)"),
     "quote-on-line-disagrees"),
    ("shifted-positions",
     "the joined-text position map carries one extra column per line, as the first draft did",
     ("at.extend([(i, c) for c in range(len(stripped))])",
      "at.extend([(i, c) for c in range(len(stripped) + 1)])"),
     "wrapped-quote-deep-in-file"),
    ("no-hint",
     "the booklet hint is never read, so a cite in the wrong booklet looks like a page that merely lacks the phrase",
     ("def hint_for(sizes, lines, idx, cite_end):",
      "def hint_for(sizes, lines, idx, cite_end):\n    return None # mutant"),
     "hint-scopes-to-other-doc"),
    ("window-hint",
     "SC-21's hint rule, which lets a neighbouring line's footer scope the cite",
     ('hint_size = (hint_for(corpus.sizes, lines, idx, m.end()) if rule == "v3" else hint_v2(lines, idx))',
      "hint_size = hint_v2(lines, idx) # mutant"),
     "hint-is-local-not-neighbour"),
    ("no-ownership",
     "the demotion that keeps one sentence from condemning every cite in a group",
     ("def share_quotes(frows):",
      "def share_quotes(frows):\n    return # mutant"),
     "group-shares-one-quote"),
    ("no-anchors",
     "line-number claims ignored, so the footers cannot decide the cites they printed",
     ("        am = anchor_for(lines[idx - 1], m.start(), list(CITE.finditer(lines[idx - 1])), patterns)",
      "        am = None # mutant"),
     "anchor-right-line"),
    ("leading-anchor",
     "an anchor inherited by a cite written after it on the joined line",
     ("    if not mine:\n        return None",
      "    if not mine:\n        for pat in patterns:\n"
      "            for m in pat.finditer(line):\n"
      "                if m.end() <= cite_start and not [c for c in cites if c.end() <= m.start()]:\n"
      "                    return m\n        return None # mutant"),
     "anchor-precedes-cite"),
    ("unresolved-anchor",
     "a parenthesised number in code counts as a sheet line even when the corpus has no such line",
     ("""        if am is not None and require_resolve and not ANCHOR.search(am.group(0)):
            if not any(corpus.page_of_line(int(n)) for n in re.findall(r"\\d{4,5}", am.group(0))):
                am = None""",
      "        pass # mutant"),
     "bare-pair-outside-the-sheet"),
    ("text-keyed-ownership",
     "cites grouped by the sentence they quote rather than by the quotation they reached, so one correct paragraph "
     "excuses a wrong page three hundred lines away",
     ('by_quote.setdefault(r["qkey"], []).append(r)',
      'by_quote.setdefault(r["phrase"], []).append(r)  # mutant'),
     "distant-owner-must-not-launder"),
    ("md-only-anchors",
     "the parenthetical line-set notation restricted to the audit log, as it was first written",
     ("        patterns = (ANCHOR, ANCHOR_MD)",
      '        patterns = (ANCHOR,) + ((ANCHOR_MD,) if rel.endswith(".md") else ()) # mutant'),
     "line-set-anchor-in-code"),
]


def run_suite(path):
    out = subprocess.run([sys.executable, os.path.join(HERE, "check-pairing-controls.py"), path],
                         capture_output=True, text=True, cwd=HERE)
    failed = [l.split()[1] for l in out.stdout.splitlines() if l.startswith("FAIL ")]
    tally = [l for l in out.stdout.splitlines() if l.startswith("cases")]
    return failed, (tally[0] if tally else "cases unreadable (%s)" % (out.stderr.strip()[:200] or "no output"))


def main():
    if not os.path.isfile(CHECKER):
        raise SystemExit("ABORT no checker at %s" % CHECKER)
    clean, tally = run_suite(CHECKER)
    print("clean checker | %s | failing cases %d" % (tally, len(clean)))
    for name in clean:
        print("      UNEXPECTED FAILURE on the shipped checker: %s" % name)
    silent = []
    for name, why, (old, new), must in MUTANTS:
        if SRC.count(old) != 1:
            print("\n%s: ABORT the rule this mutant removes is not where the patch expects (%d matches)" % (name, SRC.count(old)))
            return 2
        path = os.path.join(HERE, "mutant-%s.py" % name)
        open(path, "w", encoding="utf-8", newline="\n").write(SRC.replace(old, new))
        failed, t = run_suite(path)
        if must in failed:
            status = "DETECTED"
        elif failed:
            status = "VIA-OTHER"
        else:
            status = "SILENT"
        print("\n%-20s %-16s %s" % (name, status, t))
        print("     weakens: %s" % why)
        print("     reddens: %s" % (", ".join(sorted(failed)) if failed else "nothing at all"))
        if status == "SILENT":
            silent.append(name)
        os.remove(path)
    print()
    if clean or silent:
        print("MUTATION GATE RED: unexpected clean failures %s | undetected rules %s"
              % (",".join(clean) or "none", ",".join(silent) or "none"))
        return 1
    print("mutants %d | every rule has a control that goes red when it is removed" % len(MUTANTS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
