"""SC-33 — what phrasing does the committed checker actually read as an anchored cite?

Run as:  python -B anchor-phrasing-probe.py <worktree-root>

The unit's new comments cite four Help pages. Left unwrapped, the checker pairs some of them with the wrong
booklet's sentence and reports OTHER-DOC; wrapped differently, the same claim reports ANCHOR-AGREE. Guessing at
`anchor_for`'s rules from its docstring is how the first draft of this unit got two OTHER-DOC rows, so the shapes
are tested through the shipped `classify` instead: each candidate is a file body, and the printed verdict is what
the census will record for that wording.
"""
import importlib.util
import os
import sys

sys.stdout.reconfigure(encoding="utf-8", newline="\n")
ROOT = os.path.abspath(sys.argv[1])
CHECKER = os.path.join(ROOT, "docs", "workspace", "evidence", "sc22-citation-pairing-2026-12-13",
                       "enumerate-cites3.py")
spec = importlib.util.spec_from_file_location("cks33p", CHECKER)
mod = importlib.util.module_from_spec(spec)
sys.modules["cks33p"] = mod
spec.loader.exec_module(mod)

corpus = mod.Corpus(os.path.join(ROOT, "docs", "reference", "help", "engineering-v26", "pages.txt"))

CASES = {
    "same-line keyword band": [
        '// the records a merge leaves behind are (G57535-02 p.113 of 187, corpus 33852-33854).',
    ],
    "band wrapped to the next line": [
        '// the records a merge leaves behind are (G57535-02 p.113 of 187, corpus',
        '// 33852-33854).',
    ],
    "cite at line end, band next line": [
        '// does not show ("Scheduling related date fields are not shown in the preview but may be updated',
        '// upon merging changes", corpus 15698-15699, sheet footer `Page 25 of 61` at 15718). p.113 of 187',
        '// supplies the fourth, the records a merge leaves in the source, at corpus 33852-33854.',
    ],
    "one clause per line, band beside its cite": [
        '// does not show ("Scheduling related date fields are not shown in the preview but may be updated',
        '// upon merging changes", corpus 15698-15699, sheet footer `Page 25 of 61` at 15718).',
        '// p.113 of 187 supplies the fourth, the records a merge leaves in the source, corpus 33852-33854.',
    ],
    "baseline cite beside its band": [
        '// the rollback copy the operator may mark ("Mark the Create a copy of the source project as a baseline',
        '// if you would like to create a baseline in the source project", p.22 of 61, corpus 15534-15536).',
    ],
    "baseline cite after its band": [
        '// the rollback copy the operator may mark, corpus 15534-15536, is p.22 of 61: "Mark the Create a copy',
        '// of the source project as a baseline if you would like to create a baseline in the source project".',
    ],
    "no booklet in the cite": [
        '// the records a merge leaves behind are G57535-02 p.113, corpus 33852-33854.',
    ],
}

print("corpus lines %d" % len(corpus.lines) if hasattr(corpus, "lines") else "corpus loaded")
for name, body in CASES.items():
    lines = body
    records = mod.quote_records(lines)
    out = []
    for idx, line in enumerate(lines, 1):
        for m in mod.CITE.finditer(line):
            cited = int(m.group(1))
            if not (1 <= cited <= 400):
                continue
            hint = mod.hint_for(corpus.sizes, lines, idx, m.end())
            kind, phrase, hits, _q = mod.classify(corpus, lines, records, idx, m, hint, "v3",
                                                  (mod.ANCHOR, mod.ANCHOR_MD), require_resolve=True)
            out.append("p.%d hint=%s -> %s %s" % (cited, hint, kind, ("hits " + ",".join(str(h[0]) for h in hits[:2]))))
    print("%-38s | %s" % (name, " | ".join(out)))
