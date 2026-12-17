#!/usr/bin/env bash
# Skip attribution leg for the final suite on 15b2dbc6a.
#
# The chunk transcripts were produced with -q, which prints no skip reasons, and the union instrument can only
# prove the arithmetic (9674 node ids + 40 module-level placeholders = 9714 executed). That leaves 361 item-level
# skips unnamed. Static fitting over the chunk lists explained 11 of the 23 chunks exactly (module placeholders
# plus DSN-gated files) but left chunk-09 with 29 skips in files that carry no DSN literal, and four chunks where
# DSN-carrying files skipped only partly. This leg runs the mechanism-carrying files of those six chunks with
# -rs, so every remaining skip is named rather than assumed to be postgres-shaped.
set -u
ROOT="C:/Users/SAAM FF/Documents/GitHub/cubi-util002c"
BUNDLE="$ROOT/docs/workspace/evidence/tools005-summary-periods-2026-12-16"
OUT="$BUNDLE/gates/tools005-suite-skip-attribution.txt"
DONE="$OUT.done"
cd "$ROOT" || exit 70
export PYTHONPATH=src
{
  echo "=== skip attribution leg, head $(git rev-parse HEAD) ==="
  echo "started=$(date -u +%FT%TZ)"
  echo "command=py -3 -m pytest -q -rs -p no:randomly --tb=line <mechanism-carrying files of chunks 09 13 14 19 20 21>"
  echo "why: the full transcripts ran with -q, so reasons are absent from them; a whole-suite rerun with -rs would"
  echo "     cost another RAM window for a number that is already green, so only the unexplained files are re-run."
  echo ""
  FILES=$(py -3 - <<'PY'
import re, pathlib
B = pathlib.Path("docs/workspace/evidence/tools005-summary-periods-2026-12-16/suite")
mech = re.compile(r"skipif\(|pytest\.skip\(|importorskip\(|xfail\(")
out=[]
for i in (9,13,14,19,20,21):
    for l in (B/"lists"/f"chunk-{i:02d}").read_text(encoding="utf8",errors="replace").splitlines():
        f=l.strip()
        if f and pathlib.Path(f).exists() and mech.search(pathlib.Path(f).read_text(encoding="utf8",errors="replace")):
            out.append(f)
print(" ".join(dict.fromkeys(out)))
PY
)
  echo "mechanism_files=$(echo "$FILES" | wc -w)"
  for f in $FILES; do echo "  $f"; done
  echo ""
  py -3 -m pytest -q -rs -p no:randomly --tb=line $FILES
  echo "SKIP_ATTRIBUTION_EXIT=$?"
  echo "finished=$(date -u +%FT%TZ)"
} > "$OUT" 2>&1
: > "$DONE"
echo "SKIP_LEG_EXIT=$?"
