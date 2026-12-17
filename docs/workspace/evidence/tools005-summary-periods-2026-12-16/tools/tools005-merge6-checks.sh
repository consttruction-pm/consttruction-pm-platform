#!/usr/bin/env bash
# Merge 6 measured on the merged tree, and the carry verdict that lets the remaining legs run once.
#
# Merge 5 had twelve conflicted python paths; merge 6 has none. Main moved by one commit (59a3d1a29) that changes
# one deploy document, so the interesting question is not what was resolved but whether this merge is allowed to
# inherit the measurements merge 5 forces a re-run of. That is decided from git objects rather than argued: the
# produced tree against the predicted merge-tree, the code sub-trees against the pre-merge head, the built bundle
# against the merge-5 gate build, and the carry instrument over the suite head -> this head. Everything the answer
# lets stand (python legs, client legs, run 09, the full suite) is then measured on this tree and not on a head
# that was about to move again.
set -u
ROOT="C:/Users/SAAM FF/Documents/GitHub/cubi-util002c"
BUNDLE="$ROOT/docs/workspace/evidence/tools005-summary-periods-2026-12-16"
GATES="$BUNDLE/gates"
SUITE_HEAD="372080f4f4061c56fdf6fbe5d2dbf041b3bb1123"
PRE_MERGE="429a8dcd6"
MAIN_OLD="98d224a50"
MAIN_NEW="59a3d1a29"
cd "$ROOT" || exit 70
export PYTHONPATH=src
# Merge-specific assertions bind to the merge commit, not to HEAD. The live-leg repairs (main's tail claims in
# tests/test_migrations_summarize_store.py, the two wrapped step comments) land on top of merge 6, and if this leg
# read HEAD it would report a tree_equality failure caused by its own branch's next commit rather than by the merge.
M6=$(git rev-list --merges -n 1 HEAD)
OUT="$GATES/tools005-merge6-checks.txt"
DONE="$OUT.done"

{
  echo "=== merge 6 legs, head $(git rev-parse HEAD) tree $(git rev-parse HEAD^{tree}) ==="
  echo "started=$(date -u +%FT%TZ)"
  echo "merged_main=$(git log -1 --format='%h %s' "$MAIN_NEW")"
  echo "previous_main=$(git log -1 --format='%h %s' "$MAIN_OLD")"
  MB=$(git merge-base "$PRE_MERGE" "$MAIN_NEW")
  echo "merge_base=$MB ($(git log -1 --format='%h %s' "$MB"))"
  echo "merge6_commit=$(git log -1 --format='%h parents=%p subject=%s' "$M6")"
  echo ""
  echo "--- prediction versus what the merge produced ---"
  PRED=$(git merge-tree --write-tree --name-only "$PRE_MERGE" "$MAIN_NEW" 2>/dev/null)
  PRED_TREE=$(printf '%s\n' "$PRED" | head -1)
  PRED_CONF=$(printf '%s\n' "$PRED" | sed -n '2,/^$/p' | grep -c .)
  echo "predicted_tree=$PRED_TREE predicted_conflicted_paths=$PRED_CONF"
  echo "actual_tree=$(git rev-parse "$M6"^{tree})"
  if [ "$PRED_TREE" = "$(git rev-parse "$M6"^{tree})" ]; then
    echo "tree_equality=yes (the merge is the prediction: nothing was hand-resolved, so the objects cannot differ)"
  else
    echo "tree_equality=NO predicted $PRED_TREE but produced $(git rev-parse "$M6"^{tree})"
  fi
  echo ""
  echo "--- what main actually brought ---"
  git diff --name-only "$MAIN_OLD" "$MAIN_NEW" > "$GATES/tools005-merge6-main-paths.txt"
  echo "main_paths=$(wc -l < "$GATES/tools005-merge6-main-paths.txt")"
  git diff --numstat "$MAIN_OLD" "$MAIN_NEW" | awk '{a+=$1; d+=$2} END {print "  added="a" deleted="d}'
  echo "  (the file is line 3's / deploy's own document; this unit's merge took it as git produced it and edited no"
  echo "  line of it — git diff $MAIN_OLD $MAIN_NEW -- docs/deploy/PRODUCTION_VERCEL.md is main's work, not this branch's)"
  echo "code_paths_touched=$(git diff --name-only "$MAIN_OLD" "$MAIN_NEW" -- src tests apps | wc -l)"
  echo ""
  echo "--- the code trees this unit's gates measure ---"
  for d in src tests apps docs/qa; do
    A=$(git rev-parse "$PRE_MERGE:$d"); B=$(git rev-parse "$M6:$d")
    [ "$A" = "$B" ] && echo "  $d tree IDENTICAL to $PRE_MERGE ($A)" || echo "  $d tree CHANGED: $A -> $B"
  done
  echo "diff_vs_pre_merge=$(git diff --name-only "$PRE_MERGE" "$M6" | tr '\n' ' ')"
  echo "markers_in_tracked_files=$(git grep -l -E '^(<<<<<<<|>>>>>>>)' -- src tests apps docs 2>/dev/null | wc -l)"
  echo ""
  echo "--- the registry, unchanged by a docs merge (proof, not assumption) ---"
  py -3 -c "
from construction_pm.deployment.migrations import PRODUCTION_STEPS as S
print('steps=' + str(len(S)), 'contiguous=' + str([e.version for e in S] == list(range(1, len(S) + 1))))
print('tail=' + ', '.join(f'{e.version}:{e.name}' for e in S[-3:]))
"
  echo ""
  echo "--- the built bundle the witness has to serve ---"
  DISK=$(sha256sum apps/web/dist/web/src/main.bundle.js | cut -d' ' -f1)
  SIZE=$(stat -c %s apps/web/dist/web/src/main.bundle.js)
  GATE=$(grep -oE '[0-9a-f]{64}\s+\*?dist/web/src/main\.bundle\.js' "$GATES/tools005-merge5-client-legs.txt" | tail -1 | cut -c1-64)
  echo "disk_bundle_sha256=$DISK disk_bundle_bytes=$SIZE"
  echo "merge5_gate_build_sha256=$GATE same_as_disk=$([ "$DISK" = "$GATE" ] && echo yes || echo no)"
  echo ""
  echo "--- carry: do merge 5's measurements speak for this tree? ---"
  node "$BUNDLE/tools/tools005-carry-proof.mjs" "$SUITE_HEAD" "$M6" "$GATES/tools005-merge6-carry.txt"
  echo "carry_exit=$?"
  echo "carry_target_note=the verdict is suite head -> the merge commit, not -> HEAD: the live-leg repairs land above"
  echo "  merge 6 and are re-measured deliberately, so carrying them into a verdict would misstate what this leg proves."
  echo "head_over_merge6=$(git diff --name-only "$M6" HEAD | tr '\n' ' ')"
  grep -E 'verdict=|code_or_test_paths_changed|client_identical|paths=' "$GATES/tools005-merge6-carry.txt" | head -4
  echo ""
  echo "finished=$(date -u +%FT%TZ)"
} > "$OUT" 2>&1
RC=$?
echo "leg_exit=$RC" >> "$OUT"
: > "$DONE"
node "$BUNDLE/tools/tools005-merge3-bind.mjs" tools005-merge6-checks.txt >> "$OUT" 2>&1
echo "MERGE6_CHECKS_EXIT=$RC"
grep -E 'tree_equality|code_paths_touched|IDENTICAL|CHANGED|same_as_disk|verdict=|markers_in' "$OUT" | head -12
