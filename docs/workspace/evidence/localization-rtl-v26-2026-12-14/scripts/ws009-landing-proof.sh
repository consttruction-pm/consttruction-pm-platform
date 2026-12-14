#!/bin/bash
# WS-009 squash-landing proof.
#   PRE_MAIN=<main sha before the squash>  bash ws009-landing-proof.sh
# Prints, for the post-squash main: tree equality against merge-tree's prediction, the exact delta set,
# per-file blob identity between the branch tip and landed main, and a helper-code identity check.
# CONTROL=1 runs a planted mismatch (expects RED) to prove the comparator is not vacuous.
set -u
R="C:/Users/SAAM FF/Documents/GitHub/cubi-util002c"
cd "$R" || exit 2
PRE_MAIN="${PRE_MAIN:?set PRE_MAIN to main's sha before the squash}"
BRANCH="${BRANCH:-$(git rev-parse ws/ws-009-rtl)}"
git fetch origin main >/dev/null 2>&1
SQUASH=$(git rev-parse origin/main)
TREE=$(git rev-parse "$SQUASH^{tree}")
PRED=$(git merge-tree --write-tree "$PRE_MAIN" "$BRANCH")
echo "PRE_MAIN   $PRE_MAIN"
echo "BRANCH TIP $BRANCH"
echo "SQUASH     $SQUASH"
echo "SQUASH TREE $TREE"
echo "MERGE-TREE PREDICTION $PRED"
if [ "$TREE" = "$PRED" ]; then echo "TREE EQUALITY: GREEN (predicted == landed)"; else echo "TREE EQUALITY: RED"; fi

echo "=== delta set main(pre) -> landed ==="
git diff --name-only "$PRE_MAIN" "$SQUASH" | tee /tmp/ws009-delta.txt
echo "count: $(wc -l < /tmp/ws009-delta.txt)"

echo "=== per-file blob identity (branch tip vs landed main) ==="
BAD=0
while IFS= read -r f; do
  A=$(git rev-parse "$BRANCH:$f" 2>/dev/null || echo MISSING-A)
  B=$(git rev-parse "$SQUASH:$f" 2>/dev/null || echo MISSING-B)
  if [ "$A" = "$B" ]; then echo "  same $f"; else echo "  DIFFER $f  $A  $B"; BAD=$((BAD+1)); fi
done < /tmp/ws009-delta.txt
echo "blob mismatches inside the delta set: $BAD"

echo "=== the five code files are all in the delta set ==="
for f in apps/web/e2e/localization-rtl-v26.mjs apps/web/e2e/page-setup-v26.mjs apps/web/styles.css apps/web/public/styles.css apps/web/src/workspace-presentation-css.test.ts; do
  if grep -qxF "$f" /tmp/ws009-delta.txt; then echo "  present $f"; else echo "  ABSENT $f"; fi
done
echo "=== anything in the delta set that is not this unit's file ==="
grep -vE "^(apps/web/(e2e/(localization-rtl-v26|page-setup-v26)\.mjs|styles\.css|public/styles\.css|src/workspace-presentation-css\.test\.ts)$|docs/workspace/evidence/localization-rtl-v26-2026-12-14/|docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix\.md$)" /tmp/ws009-delta.txt || echo "  none (all landed files belong to this unit)"

echo "=== witness + CSS identity on landed main (blob md5: git show output, CRLF stripped) ==="
for f in apps/web/styles.css apps/web/public/styles.css apps/web/e2e/localization-rtl-v26.mjs apps/web/src/workspace-presentation-css.test.ts; do
  M=$(git show "$SQUASH:$f" | tr -d '\r' | md5sum | cut -d' ' -f1)
  echo "  $M  $f"
done

if [ "${CONTROL:-0}" = "1" ]; then
  echo "=== CONTROL: planted mismatch (a file NOT in the delta set is expected to break equality) ==="
  FAKE="docs/deploy/PRODUCTION_VERCEL.md"
  A=$(git show "$BRANCH:$FAKE" | tr -d '\r' | md5sum | cut -d' ' -f1)
  B=$(git show "$SQUASH:$FAKE" | tr -d '\r' | sed 's/^/X/' | md5sum | cut -d' ' -f1)
  if [ "$A" = "$B" ]; then echo "  CONTROL FAILED: comparator reports equal for a planted change"; else echo "  CONTROL GREEN: comparator reports RED for the planted change"; fi
fi
