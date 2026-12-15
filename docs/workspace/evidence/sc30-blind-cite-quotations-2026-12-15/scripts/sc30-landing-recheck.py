"""SC-30 landing re-check — does the census that SC-30's entry quotes hold on landed main?

SC-30's entry quotes 516 rows / 307 blind on "the tree the entry leaves behind". The landed commit is a squash, so the
claim must be re-read from `origin/main` itself, in a detached archive (this pass touches no worktree), against the
byte-identical committed checker. Run from the following unit: it is the instrument behind the `**Landing.**` record,
and `sc30-landing-recheck-1623c51bc.txt` is the same reading taken from the working tree of the branch that later
carries that record, which is how the log shows nothing after the landing moved the table.

Usage: py -3 sc30-landing-recheck.py <any-checkout-root> <ref>
"""
import collections
import hashlib
import importlib.util
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile

sys.stdout.reconfigure(encoding="utf-8", newline="\n")
ROOT = os.path.abspath(sys.argv[1])
REF = sys.argv[2]

p = subprocess.run(["git", "-C", ROOT, "rev-parse", "--short", REF], capture_output=True)
sha = p.stdout.decode().strip()
tmp = tempfile.mkdtemp(prefix="sc30-recheck-")
dest = os.path.join(tmp, sha)
os.makedirs(dest, exist_ok=True)
tar = os.path.join(tmp, sha + ".tar")
w = subprocess.run(["git", "-C", ROOT, "archive", "--format=tar", "-o", tar, sha], capture_output=True)
assert w.returncode == 0, w.stderr.decode("utf-8", "replace")[:300]
with tarfile.open(tar) as tf:
    tf.extractall(dest, filter="data")

spec = importlib.util.spec_from_file_location(
    "cks30r", os.path.join(dest, "docs", "workspace", "evidence", "sc22-citation-pairing-2026-12-13", "enumerate-cites3.py"))
ck = importlib.util.module_from_spec(spec)
sys.modules["cks30r"] = ck
spec.loader.exec_module(ck)
raw = open(os.path.join(dest, "docs", "workspace", "evidence", "sc22-citation-pairing-2026-12-13",
                        "enumerate-cites3.py"), "rb").read()
print("ref %s | checker bytes %d | sha256 %s" % (sha, len(raw), hashlib.sha256(raw).hexdigest()[:20]))
print("note: git archive on this host exports the autocrlf working shape, so this byte count and digest are the CRLF "
      "form (46142 bytes); the test pins the LF blob digest 7be5497b49ecc3a1… instead, which is the point of that fix.")

corpus = ck.Corpus(os.path.join(dest, "docs", "reference", "help", "engineering-v26", "pages.txt"))
files, rows, skipped = ck.scan(corpus, dest, "v3")
c = collections.Counter(r["kind"] for r in rows)
blind = sum(v for k, v in c.items() if k in ("NO-QUOTE", "NOT-IN-CORPUS"))
print("main rows %d scanned files %d %s blind %d" % (len(rows), len(files), dict(sorted(c.items())), blind))
EXPECT = {"rows": 516, "blind": 307, "AGREE": 101, "ANCHOR-AGREE": 84, "GROUP": 24,
          "NO-QUOTE": 172, "NOT-IN-CORPUS": 135}
got = {"rows": len(rows), "blind": blind, "AGREE": c["AGREE"], "ANCHOR-AGREE": c["ANCHOR-AGREE"],
       "GROUP": c["GROUP"], "NO-QUOTE": c["NO-QUOTE"], "NOT-IN-CORPUS": c["NOT-IN-CORPUS"]}
print("matches SC-30's quoted table on landed main:", got == EXPECT, "|", got)

# Where the remaining blind rows live: per-file, so the next slice can be chosen from measured residue.
per = collections.Counter(r["rel"] for r in rows if r["kind"] in ("NO-QUOTE", "NOT-IN-CORPUS"))
print("\nblind rows per file on main (top 15):")
for rel, n in per.most_common(15):
    print("   %4d  %s" % (n, rel))
kinds = collections.defaultdict(collections.Counter)
for r in rows:
    if r["kind"] in ("NO-QUOTE", "NOT-IN-CORPUS"):
        kinds[r["kind"]][r["rel"]] += 1
print("NO-QUOTE files %d | NOT-IN-CORPUS files %d" % (len(kinds["NO-QUOTE"]), len(kinds["NOT-IN-CORPUS"])))

# The archive tree is a full checkout (about a gigabyte on this repository), so it is removed here rather than left in
# TEMP for a human to find. Nothing else in this pass writes outside it.
shutil.rmtree(tmp, ignore_errors=True)
print("\narchive tree removed: %s still present: %s" % (tmp, os.path.exists(tmp)))
