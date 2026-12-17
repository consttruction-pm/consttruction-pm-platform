"""SC-30 — find the line shape that reproduces the mark-parity trap, so the test's control is real.

`quote_records` pairs quotation marks non-overlappingly across the whole joined file, and QUOTE needs 25..220
characters between marks. A code string literal therefore hides a following straight-quoted sentence only when the
text between the literal's closing mark and the sentence's opening mark is itself in that window. This pass sweeps the
gap length and prints, for each, which sentences the checker can see.
"""
import importlib.util
import os
import sys

sys.stdout.reconfigure(encoding="utf-8", newline="\n")
ROOT = os.path.abspath(sys.argv[1])
spec = importlib.util.spec_from_file_location(
    "cks30p", os.path.join(ROOT, "docs", "workspace", "evidence", "sc22-citation-pairing-2026-12-13", "enumerate-cites3.py"))
ck = importlib.util.module_from_spec(spec)
sys.modules["cks30p"] = ck
spec.loader.exec_module(ck)

sentence = "Scheduling related date fields are not shown in the preview but may be updated upon merging changes."
for pad in (0, 10, 20, 25, 30, 45, 60, 90, 105, 140, 200, 230):
    filler = "x" * pad
    lines = [
        'MERGE_FAILURE_LOG_NAME = "prmReflectionMerge.log"',
        '#  p.25 %s says "%s"' % (filler, sentence),
        'HINT = "a second string literal so the stray closer has somewhere to land"',
    ]
    recs = ck.quote_records(lines)
    texts = [ck.norm(r["text"]) for r in recs]
    print("pad %3d  records %d  sentence %s" % (pad, len(recs), any(t.startswith("scheduling") for t in texts)))
    for r in recs:
        print("        open %s close %s %r" % (r["open"], r["close"], r["text"][:70].replace("\n", " ")))
