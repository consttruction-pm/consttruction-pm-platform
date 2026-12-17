"""Attribute every census row SC-32 adds, instead of reporting the delta as a mystery.

The census counts a `p.NN` token wherever it appears in a scanned subtree, so a test module that
quotes the service's own sentence can raise the blind count without anyone editing prose. This script
scans the base blob and the working copy of every path SC-32 touched through the repository's own
enumerator and prints the rows that exist only in the new text.

Nothing is written inside the checkout: base blobs are parked under the gate directory.
"""

from __future__ import annotations

import collections
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", newline="\n")
# Same rule as the other instruments here: measure the checkout argv points at, falling back to this file's own repo
# root, so the delta is read off the merged tree rather than off the authoring lane.
ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[5]
BASE = "ad586ae9a"
PARK = Path("C:/Users/SAAM FF/AppData/Local/cubi-gates/sc32-plan/park")

spec = importlib.util.spec_from_file_location(
    "cks32d", str(ROOT / "docs/workspace/evidence/sc22-citation-pairing-2026-12-13/enumerate-cites3.py"))
mod = importlib.util.module_from_spec(spec)
sys.modules["cks32d"] = mod
spec.loader.exec_module(mod)
corpus = mod.Corpus(str(ROOT / "docs/reference/help/engineering-v26/pages.txt"))

status = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain"], capture_output=True,
                        text=True, encoding="utf-8", check=True).stdout
rels_touched = [line[3:].strip().strip('"') for line in status.splitlines() if line[3:].strip()]
print("touched paths", len(rels_touched))

# The enumerator refuses a shrunken surface, so park the whole scenario surface rather than only the
# edited files: same walk, same name filters, base blobs on one side and working copies on the other.
def in_scope(rel):
    if not rel.startswith(tuple(f"{s}/" for s in mod.SUBS)):
        return False
    if not rel.endswith((".py", ".ts", ".tsx", ".mjs", ".md")):
        return False
    name = rel.rsplit("/", 1)[-1]
    if not any(word in name for word in ("scenario", "e2e", "reflection")):
        return False
    if rel.startswith("docs/audit/") and name != "fix-log-scenario.md":
        return False
    return True


rels = sorted({rel.replace("\\", "/") for rel in [
    os.path.relpath(os.path.join(dirpath, name), ROOT).replace("\\", "/")
    for sub in mod.SUBS for dirpath, _dirs, names in os.walk(ROOT / sub) for name in names
] if in_scope(rel.replace("\\", "/"))})
print("surface files parked per side", len(rels))

for side in ("base", "new"):
    root = PARK / side
    for rel in rels:
        dst = root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if side == "new":
            dst.write_bytes((ROOT / rel).read_bytes())
        else:
            shown = subprocess.run(["git", "-C", str(ROOT), "show", f"{BASE}:{rel}"],
                                   capture_output=True, check=False)
            dst.write_bytes(shown.stdout if shown.returncode == 0 else b"")

counts = {}
rows = {}
for side in ("base", "new"):
    files, rs, _skipped = mod.scan(corpus, str(PARK / side), "v3")
    counts[side] = collections.Counter(r["rel"] for r in rs)
    rows[side] = rs
    kinds = collections.Counter(r["kind"] for r in rs)
    blind = sum(v for k, v in kinds.items() if k in ("NO-QUOTE", "NOT-IN-CORPUS"))
    print(f"{side}: rows {len(rs)} files {len(files)} blind {blind} {dict(sorted(kinds.items()))}")


def key(r):
    # Identity is the file, the cited page, the verdict and the corpus hits. The qkey/owner fields
    # carry line and column numbers, which shift with any edit; leaving them in makes a moved quote
    # look like a new citation, which is exactly the false attribution this script exists to avoid.
    hits = tuple(sorted(str(h) for h in (r.get("hits") or ())))
    return (r["rel"], str(r.get("cited")), r["kind"], str(r.get("hint")), str(r.get("ncites")), hits)


print("row fields", sorted(rows["new"][0]) if rows["new"] else "none")


base_keys = collections.Counter(key(r) for r in rows["base"])
new_keys = collections.Counter(key(r) for r in rows["new"])
new_row = {key(r): r for r in rows["new"]}
added = new_keys - base_keys
removed = base_keys - new_keys
print("rows added", sum(added.values()), "rows removed", sum(removed.values()))


def phrase(r):
    return (r.get("phrase") or "")[:60].replace("\n", " ")


for k, n in sorted(added.items(), key=lambda kv: str(kv[0])):
    row = new_row[k]
    print(f"  + {n} {k[0]} p.{k[1]} kind={k[2]} corpus={len(k[5])} phrase={phrase(row)!r}")
for k, n in sorted(removed.items(), key=lambda kv: str(kv[0])):
    print(f"  - {n} {k[0]} p.{k[1]} kind={k[2]} corpus={len(k[5])}")
per_file = collections.Counter()
for k, n in added.items():
    per_file[k[0]] += n
print("added rows per file", dict(per_file))
print("VERDICT:", "DELTA ATTRIBUTED" if sum(added.values()) or sum(removed.values()) else "NO DELTA IN TOUCHED FILES")
sys.exit(0)
