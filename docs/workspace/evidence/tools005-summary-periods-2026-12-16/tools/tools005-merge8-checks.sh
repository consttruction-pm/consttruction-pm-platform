#!/usr/bin/env bash
# Merge 8 measured on the merged tree (origin/main c8e4f76e0: line 3's CB-39/CB-42 bundles and a monitor-thresholds
# client change).
#
# This is the merge that decides how much of the unit gets re-measured, and it decides it in the opposite direction
# from merge 7. Main moved 3 times since 70f900421 and its 51 paths are 40 docs plus 11 under apps/, with nothing in
# src/ or tests/. So the client tree the witness served is stale and run 10 is owed, while the python suite is not
# automatically owed: tools/tools005-suite-carry-merge8.mjs asks which test files can even name a changed path and
# finds four of them in three chunks. Those chunks run again here; the other twenty carry on tree identity plus that
# static measurement, which is a claim the instrument can falsify (a planted path widens the set, see its own output).
#
# Bindings that must hold, and are checked rather than assumed: the newest merge is HEAD, its first parent is the
# pre-merge branch head, its second parent is the measured main tip, no markers survive, no main path is lost, the
# registry keeps this unit's slots, and the suite's own head is still an ancestor.
set -u
ROOT="C:/Users/SAAM FF/Documents/GitHub/cubi-util002c"
BUNDLE="$ROOT/docs/workspace/evidence/tools005-summary-periods-2026-12-16"
GATES="$BUNDLE/gates"
SUITE_HEAD="15b2dbc6a44b48850aba79afdf8ba5c3d042c386"
cd "$ROOT" || exit 70
export PYTHONPATH=src
M8=$(git rev-list --merges -n 1 HEAD)
PRE=$(git rev-list --parents -n 1 "$M8" | awk '{print $2}')
MAINTIP=$(git rev-list --parents -n 1 "$M8" | awk '{print $3}')
MAINOLD=70f9004216f24df916e6a6b37d6118ad93a95409
OUT="$GATES/tools005-merge8-checks.txt"
DONE="$OUT.done"
if [ "$M8" != "$(git rev-parse HEAD)" ]; then
  echo "MERGE8_PIN_WRONG newest merge is $M8 but HEAD is $(git rev-parse HEAD) — run this leg on the merge itself"
  exit 63
fi

{
  echo "=== merge 8 legs, head $(git rev-parse HEAD) tree $(git rev-parse HEAD^{tree}) ==="
  echo "started=$(date -u +%FT%TZ)"
  echo "merged_main=$(git log -1 --format='%h %s' "$MAINTIP")"
  echo "previous_main=$(git log -1 --format='%h %s' "$MAINOLD")"
  echo "pre_merge_branch_head=$(git log -1 --format='%h %s' "$PRE")"
  echo "skipped_main_commits=$(git rev-list --count "$MAINOLD".."$MAINTIP") ($(git log --format='%h %s' "$MAINOLD".."$MAINTIP" | tr '\n' '|'))"
  MB=$(git merge-base "$PRE" "$MAINTIP")
  echo "merge_base=$MB ($(git log -1 --format='%h %s' "$MB"))"
  echo "merge8_commit=$(git log -1 --format='%h parents=%p subject=%s' "$M8")"
  PARENTS=$(git rev-list --parents -n 1 "$M8" | awk '{print $2" "$3}')
  WANT="$PRE $MAINTIP"
  if [ "$PARENTS" != "$WANT" ]; then echo "MERGE8_PARENTS_WRONG parents=$PARENTS want=$WANT"; exit 63; fi
  echo "pin_check=first parent $PRE is the branch head before merge 8, second parent $MAINTIP is main as merged"
  git merge-base --is-ancestor "$SUITE_HEAD" HEAD && echo "suite_head_ancestor=yes ($(git rev-parse --short "$SUITE_HEAD") is in this history)" || echo "suite_head_ancestor=NO"
  echo ""
  echo "--- prediction versus what the merge produced ---"
  PRED=$(git merge-tree --write-tree --name-only "$PRE" "$MAINTIP" 2>/dev/null)
  PRED_TREE=$(printf '%s\n' "$PRED" | head -1)
  PRED_CONF=$(printf '%s\n' "$PRED" | sed -n '2,/^$/p' | grep -c .)
  PRED_MSG=$(printf '%s\n' "$PRED" | grep -c '^CONFLICT (content)')
  echo "predicted_tree=$PRED_TREE predicted_conflicted_paths=$PRED_CONF predicted_conflict_messages=$PRED_MSG"
  echo "actual_tree=$(git rev-parse "$M8"^{tree})"
  if [ "$PRED_TREE" = "$(git rev-parse "$M8"^{tree})" ]; then
    echo "tree_equality=yes (the merge is the prediction: nothing was hand-resolved, so the objects cannot differ)"
  else
    echo "tree_equality=NO predicted $PRED_TREE but produced $(git rev-parse "$M8"^{tree})"
  fi
  echo ""
  echo "--- what main brought ---"
  git diff --name-only "$MB" "$MAINTIP" > "$GATES/tools005-merge8-main-paths.txt"
  echo "main_paths=$(wc -l < "$GATES/tools005-merge8-main-paths.txt")"
  git diff --numstat "$MB" "$MAINTIP" | awk '{a+=$1; d+=$2} END {print "  added="a" deleted="d}'
  for a in src tests apps docs; do
    echo "  paths_in_$a=$(git diff --name-only "$MB" "$MAINTIP" -- "$a" | wc -l)"
  done
  echo "main_paths_missing=$(while read -r p; do git cat-file -e "$M8:$p" 2>/dev/null || echo "$p"; done < "$GATES/tools005-merge8-main-paths.txt" | wc -l)"
  echo "paths_this_unit_edited_after_main=$(git diff --name-only "$MAINTIP" "$M8" -- $(tr '\n' ' ' < "$GATES/tools005-merge8-main-paths.txt") | wc -l)"
  echo "main_touched_migrations=$(git diff --name-only "$MB" "$MAINTIP" -- src/construction_pm/deployment/migrations.py | wc -l)"
  echo "  (0 means this unit keeps steps 55-57; the registry census below is the proof, not this line)"
  echo ""
  echo "--- the code trees the gates measure, and the carry keys ---"
  for d in src tests apps docs/qa; do
    A=$(git rev-parse "$PRE:$d" 2>/dev/null); B=$(git rev-parse "$M8:$d" 2>/dev/null)
    [ "$A" = "$B" ] && echo "  $d tree IDENTICAL to $PRE ($A)" || echo "  $d tree CHANGED: $A -> $B"
  done
  echo "python_identity_carry_key: src and tests identical across the merge is what lets a chunk be carried at all;"
  echo "  apps changing is what owes a new witness run. Both are measured above, neither is assumed."
  echo "diff_vs_pre_merge=$(git diff --name-only "$PRE" "$M8" | wc -l) files"
  echo "markers_in_tracked_files=$(git grep -l -E '^(<<<<<<<|>>>>>>>)' -- src tests apps docs 2>/dev/null | wc -l)"
  echo ""
  echo "--- the registry on the merged tree ---"
  py -3 -c "
from construction_pm.deployment.migrations import PRODUCTION_STEPS as S, _validate_registry
print('steps=' + str(len(S)), 'contiguous=' + str([e.version for e in S] == list(range(1, len(S) + 1))))
print('tail=' + ', '.join(f'{e.version}:{e.name}' for e in S[-5:]))
print('validate_registry_returns_all=' + str(len(_validate_registry(S)) == len(S)))
for n in ('summarize-store-registers','project-administration-summarize-periods','project-summary-register','monitor-thresholds' if any(e.name=='monitor-thresholds' for e in S) else 'external-application-dictionary'):
    print('  step_of_' + n + '=' + str([e.version for e in S if e.name == n]))
"
  echo ""
  echo "--- the built bundle the witness served, against what this tree builds ---"
  if [ -f apps/web/dist/web/src/main.bundle.js ]; then
    DISK=$(sha256sum apps/web/dist/web/src/main.bundle.js | cut -d' ' -f1)
    SIZE=$(stat -c %s apps/web/dist/web/src/main.bundle.js)
  else
    DISK=absent SIZE=0
  fi
  GATE=$(grep -oE '[0-9a-f]{64}\s+\*?dist/web/src/main\.bundle\.js' "$GATES/tools005-merge5-client-legs.txt" | tail -1 | cut -c1-64)
  RUN09=$(grep -oE '(^| )served_sha256=[0-9a-f]{64}' "$GATES/tools005-run09-serving.txt" | head -1 | grep -oE '[0-9a-f]{64}')
  echo "stale_disk_bundle_sha256=$DISK stale_disk_bundle_bytes=$SIZE"
  echo "merge5_gate_build_sha256=$GATE same_as_stale_disk=$([ "$DISK" = "$GATE" ] && echo yes || echo no)"
  echo "run09_served_sha256=$RUN09 same_as_stale_disk=$([ "$DISK" = "$RUN09" ] && echo yes || echo no)"
  echo "  (the disk bundle predates the merge; tools005-merge8-client-legs.sh rebuilds it and run 10 serves the result)"
  echo ""
  echo "--- carry: does the suite that ran on $SUITE_HEAD speak for this tree? ---"
  node "$BUNDLE/tools/tools005-carry-proof.mjs" "$SUITE_HEAD" "$M8" "$GATES/tools005-merge8-carry.txt"
  echo "carry_exit=$?"
  grep -E 'verdict=|code_or_test_paths_changed|client_identical|paths_changed' "$GATES/tools005-merge8-carry.txt" | head -5
  echo ""
  echo "--- which chunks can even see what main changed (the suite carry measurement) ---"
  node "$BUNDLE/tools/tools005-suite-carry-merge8.mjs" > "$GATES/tools005-merge8-suite-carry.txt" 2>&1
  echo "SUITE_CARRY_EXIT=$?"
  grep -E 'merge_base=|chunk_files_total=|mechanism_carriers=|affected_chunks=|carried_chunks=|affected_chunk_files=|conftest_carriers=' "$GATES/tools005-merge8-suite-carry.txt"
  echo "carrier list:"
  grep -E '^  tests/|^  src/' "$GATES/tools005-merge8-suite-carry.txt"
  echo "control (planted path must widen the set):"
  node "$BUNDLE/tools/tools005-suite-carry-merge8.mjs" src/construction_pm/deployment/migrations.py 2>&1 | grep -E 'planted_paths=|mechanism_carriers=|affected_chunks='
  echo "SUITE_CARRY_CONTROL_EXIT=$?"
  echo ""
  echo "--- generated artifacts on the merged tree ---"
  node docs/qa/tools/v26-help-parity-audit/scan-shortcut-catalogue.mjs --check
  echo "SHORTCUT_CHECK_EXIT=$?"
  node docs/qa/tools/v26-help-parity-audit/build-toolbar-parity.mjs --check
  echo "TOOLBAR_CHECK_EXIT=$?"
  node docs/qa/tools/v26-help-parity-audit/build-help-coverage-matrix.mjs --check
  echo "MATRIX_CHECK_EXIT=$?"
  echo ""
  echo "--- citations on the merged tree ---"
  node "$BUNDLE/tools/tools005-citations-verify.mjs"
  echo "CITATIONS_EXIT=$?"
  echo ""
  echo "--- step prose: does any live comment name a step that has since moved? ---"
  node "$BUNDLE/tools/tools005-step-prose-audit.mjs" --selftest
  echo "PROSE_SELFTEST_EXIT=$?"
  node "$BUNDLE/tools/tools005-step-prose-audit.mjs"
  echo "PROSE_AUDIT_EXIT=$?"
  echo ""
  echo "finished=$(date -u +%FT%TZ)"
} > "$OUT" 2>&1
RC=$?
echo "leg_exit=$RC" >> "$OUT"
: > "$DONE"
node "$BUNDLE/tools/tools005-merge3-bind.mjs" tools005-merge8-checks.txt >> "$OUT" 2>&1
echo "MERGE8_CHECKS_EXIT=$RC"
