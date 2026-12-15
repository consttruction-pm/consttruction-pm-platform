"""SC-30 step 11 — re-place the three quotations that arrived as GROUP instead of AGREE.

`share_quotes` lets one quotation testify for only one cite: the others in the group are demoted. Three of the rev-2
splices put their sentence where an *earlier* cite could reach it as a same-line-before candidate, so the later cite
took the neighbour's phrase instead of its own:

* `scenario_routes.py` — the p.112-114 cite sits on the line that closes the p.21-22 quotation, so the before-bucket
  (checked after the after-bucket but before the below-bucket) handed it the p.21 sentence;
* `test_scenario_merge.py` — same shape, one line further on, for the p.25 cite;
* `projects-scenario-e2e.mjs` — the p.22 cite reached *up* two lines to the *Added* quotation and had no sentence of
  its own, so it was demoted rather than left blind.

The repair is ordering, not new text: each cite gets its quotation opened on its own line after the cite, and the p.22
row is given the sheet's own p.22 sentence. Usage: py -3 sc30-apply-fixes.py <worktree-root>
"""
import os
import sys

sys.stdout.reconfigure(encoding="utf-8", newline="\n")

ROOT = os.path.abspath(sys.argv[1])
CK = os.path.join(ROOT, "docs", "workspace", "evidence", "sc22-citation-pairing-2026-12-13", "enumerate-cites3.py")
ENG = os.path.join(ROOT, "docs", "reference", "help", "engineering-v26", "pages.txt")


def load(name, path):
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod          # py3.13: @dataclass needs the module registered before exec
    spec.loader.exec_module(mod)
    return mod


ck = load("cks30f", CK)
corpus = ck.Corpus(ENG)

FIXES = [
("src/construction_pm/http/scenario_routes.py",
 """Changes to Project* dialog (printed p.21-22 of 61, “If there are any changes to merge, the
system responds by displaying the Preview Changes to Project dialog box.”, and p.112-114 of
187, “Use the Preview Changes to Project dialog box to choose which changes made to a
reflection should be merged into the source project.”). This module serves both under""",
 """Changes to Project* dialog (printed p.112-114 of 187, “Use the Preview Changes to Project
dialog box to choose which changes made to a reflection should be merged into the source
project.”, and p.21-22 of 61, “If there are any changes to merge, the system responds by
displaying the Preview Changes to Project dialog box.”). This module serves both under"""),

("apps/web/e2e/projects-scenario-e2e.mjs",
 """      // among the four statuses the Preview Changes dialog can show, and p.22 says every
      // changed activity's check box is marked by default. Before this unit the status could
      // not appear at all: scenario_diff builds an""",
 """      // among the four statuses the Preview Changes dialog can show, and p.22 says “By
      // default, if there are any activities with changes, all activity check boxes will be
      // marked.” Before this unit the status could not appear at all: scenario_diff builds an"""),

("tests/test_scenario_merge.py",
 """anchored in Help G57535-02: printed p.21-22 of 61, “If there are any changes to merge,
the system responds by displaying the Preview Changes to Project dialog box.”, printed
p.112-114 of 187, “Use the Preview Changes to Project dialog box to choose which changes
made to a reflection should be merged into the source project.”, and printed p.25 of 61,
“Why is the Merge Reflection into Source Project disabled?”. Where the Help cannot be
honoured at all the test asserts the *refusal*, never a substitute behaviour.""",
 """anchored in Help G57535-02: printed p.21-22 of 61, “If there are any changes to merge, the
system responds by displaying the Preview Changes to Project dialog box.” (the procedure and
its notes); printed p.25 of 61, “Why is the Merge Reflection into Source Project disabled?”
(the reflection FAQ); and printed p.112-114 of 187, “Use the Preview Changes to Project dialog
box to choose which changes made to a reflection should be merged into the source project.”
(the dialog reference). Where the Help cannot be honoured at all the test asserts the
*refusal*, never a substitute behaviour."""),
]

per_file = {}
for rel, old, new in FIXES:
    per_file.setdefault(rel, []).append((old, new))
for rel, items in per_file.items():
    path = os.path.join(ROOT, rel)
    text = ck.read_text(path)
    for old, new in items:
        n = text.count(old)
        if n != 1:
            raise SystemExit("ABORT anchor occurs %d times in %s: %r" % (n, rel, old[:60]))
        text = text.replace(old, new)
    open(path, "wb").write(text.replace("\r\n", "\n").encode("utf-8"))
    print("fixed", rel, len(items))

for q in ("By default, if there are any activities with changes, all activity check boxes will be marked.",
          "Use the Preview Changes to Project dialog box to choose which changes made to a reflection should be "
          "merged into the source project."):
    print("corpus check %r -> %s" % (q[:45], corpus.occurrences(q)))

files, rows, skipped = ck.scan(corpus, ROOT, "v3")
import collections
print("scan: files", len(files), "rows", len(rows), dict(collections.Counter(r["kind"] for r in rows)))
