"""SC-30 step 13 — check the parity control behaves as the test claims, then splice the pinned tables into the test.

The test asserts a mechanism, so the mechanism is run here first: the same Help sentence, straight-quoted next to a
code string literal, must be invisible to `quote_records`; curly-quoted it must be visible. Then the three literal
blocks from `repairs-block.txt` (PAIRS, BLIND_AFTER, SENTENCES) replace the marker comments in the test file, and the
checker's digest is pinned.

Usage: py -3 sc30-splice-test.py <worktree-root> <repairs-block.txt> <checker-sha256>
"""
import hashlib
import importlib.util
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8", newline="\n")

ROOT = os.path.abspath(sys.argv[1])
BLOCKS = os.path.abspath(sys.argv[2])
SHA = sys.argv[3]
TEST = os.path.join(ROOT, "tests", "test_help_quote_pairing.py")

ck_path = os.path.join(ROOT, "docs", "workspace", "evidence", "sc22-citation-pairing-2026-12-13", "enumerate-cites3.py")
spec = importlib.util.spec_from_file_location("cks30t", ck_path)
ck = importlib.util.module_from_spec(spec)
sys.modules["cks30t"] = ck
spec.loader.exec_module(ck)

sentence = "Scheduling related date fields are not shown in the preview but may be updated upon merging changes."
straight = [
    'MERGE_FAILURE_LOG_NAME = "prmReflectionMerge.log"',
    '#  the sheet answers why the merge is refused, and p.25 reads "%s"' % sentence,
    'HINT = "the next string literal gives that stray closer somewhere to land"',
]
curly = [
    'MERGE_FAILURE_LOG_NAME = "prmReflectionMerge.log"',
    '#  the sheet answers why the merge is refused, and p.25 reads “%s”' % sentence,
    'HINT = "the next string literal gives that stray closer somewhere to land"',
]
for name, lines in (("straight", straight), ("curly", curly)):
    texts = {ck.norm(r["text"]) for r in ck.quote_records(lines)}
    print("%-8s records %d, sentence visible: %s" % (name, len(texts), ck.norm(sentence) in texts))
    for t in sorted(texts):
        print("      %r" % t[:80])

assert ck.norm(sentence) not in {ck.norm(r["text"]) for r in ck.quote_records(straight)}, "control is wrong"
assert ck.norm(sentence) in {ck.norm(r["text"]) for r in ck.quote_records(curly)}, "control is wrong"

blocks = open(BLOCKS, encoding="utf-8").read()


def grab(header, closer):
    i = blocks.index(header)
    j = blocks.index("\n" + closer, i)
    return blocks[i:j + 1]


pairs = grab("PAIRS = [", "]")
blind = grab("BLIND_AFTER = {", "}")
sents = grab("SENTENCES = [", "]")
print("literals:", len(pairs.splitlines()), len(blind.splitlines()), len(sents.splitlines()))

text = open(TEST, encoding="utf-8", newline="").read()
for marker, block in (("# <<PAIRS>>", pairs.rstrip("\n")[len("PAIRS = ["):].strip("\n")),
                      ("# <<BLIND>>", blind.rstrip("\n")[len("BLIND_AFTER = {"):].strip("\n")),
                      ("# <<SENTENCES>>", sents.rstrip("\n")[len("SENTENCES = ["):].strip("\n"))):
    n = text.count(marker)
    if n != 1:
        raise SystemExit("ABORT marker %r occurs %d times" % (marker, n))
    text = text.replace(marker, block)
n = text.count("<<CHECKER_SHA>>")
if n != 1:
    raise SystemExit("ABORT digest marker occurs %d times" % n)
text = text.replace("<<CHECKER_SHA>>", SHA)
open(TEST, "wb").write(text.replace("\r\n", "\n").encode("utf-8"))
print("spliced", TEST, len(text), "sha256", hashlib.sha256(text.encode("utf-8")).hexdigest()[:16])
