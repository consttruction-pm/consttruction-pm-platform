#!/usr/bin/env bash
# Merge 7 measured on the merged tree (origin/main 70f900421, PR #2500's bid comparison).
#
# Main moved twice while merge 6's evidence was being written: 274d1f50c (PR #2498, line 3's witness-reachability
# bundle) and 70f900421 (PR #2500, compare_contractor_bids over the procurement register). Neither claims a
# migration slot — main's registry still ends at 55:summarize-store-registers — so the collision that consumed
# merges 4, 5 and 6 is absent. What this leg has to prove instead is the thing that decides how much of the unit
# gets re-measured: the merge is the prediction (zero conflicted paths), #2500 touches zero paths under apps/, so
# the client tree this unit's witness served is unchanged, while src/ and tests/ did change, so the python suite
# cannot carry and has to run on this head.
#
# Merge-specific assertions bind to the merge commit, not to HEAD, exactly as merge 6's do: the closeout writers
# land above this head and are re-measured deliberately.
set -u
ROOT="C:/Users/SAAM FF/Documents/GitHub/cubi-util002c"
BUNDLE="$ROOT/docs/workspace/evidence/tools005-summary-periods-2026-12-16"
GATES="$BUNDLE/gates"
SUITE_HEAD="372080f4f4061c56fdf6fbe5d2dbf041b3bb1123"
PRE_MERGE="d7adc47a5"
MAIN_OLD="59a3d1a29"
MAIN_NEW="70f900421"
cd "$ROOT" || exit 70
export PYTHONPATH=src
M7=$(git rev-list --merges -n 1 HEAD)
OUT="$GATES/tools005-merge7-checks.txt"
DONE="$OUT.done"
if [ "$M7" != "$(git rev-parse HEAD)" ]; then
  echo "MERGE7_PIN_WRONG newest merge is $M7 but HEAD is $(git rev-parse HEAD) — run this leg on the merge itself"
  exit 63
fi

{
  echo "=== merge 7 legs, head $(git rev-parse HEAD) tree $(git rev-parse HEAD^{tree}) ==="
  echo "started=$(date -u +%FT%TZ)"
  echo "merged_main=$(git log -1 --format='%h %s' "$MAIN_NEW")"
  echo "previous_main=$(git log -1 --format='%h %s' "$MAIN_OLD")"
  echo "skipped_main_commits=$(git rev-list --count "$MAIN_OLD".."$MAIN_NEW") ($(git log --format='%h' "$MAIN_OLD".."$MAIN_NEW" | tr '\n' ' '))"
  MB=$(git merge-base "$PRE_MERGE" "$MAIN_NEW")
  echo "merge_base=$MB ($(git log -1 --format='%h %s' "$MB"))"
  echo "merge7_commit=$(git log -1 --format='%h parents=%p subject=%s' "$M7")"
  PARENTS=$(git rev-list --parents -n 1 "$M7" | awk '{print $2" "$3}')
  WANT="$(git rev-parse "$PRE_MERGE") $(git rev-parse "$MAIN_NEW")"
  if [ "$PARENTS" != "$WANT" ]; then echo "MERGE7_PARENTS_WRONG parents=$PARENTS want=$WANT"; exit 63; fi
  echo "pin_check=first parent $(git rev-parse --short "$PRE_MERGE") (branch head before merge 7), second parent $(git rev-parse --short "$MAIN_NEW") (main as merged)"
  echo ""
  echo "--- prediction versus what the merge produced ---"
  PRED=$(git merge-tree --write-tree --name-only "$PRE_MERGE" "$MAIN_NEW" 2>/dev/null)
  PRED_TREE=$(printf '%s\n' "$PRED" | head -1)
  PRED_CONF=$(printf '%s\n' "$PRED" | sed -n '2,/^$/p' | grep -c .)
  PRED_MSG=$(printf '%s\n' "$PRED" | grep -c '^CONFLICT (content)')
  echo "predicted_tree=$PRED_TREE predicted_conflicted_paths=$PRED_CONF predicted_conflict_messages=$PRED_MSG"
  echo "actual_tree=$(git rev-parse "$M7"^{tree})"
  if [ "$PRED_TREE" = "$(git rev-parse "$M7"^{tree})" ]; then
    echo "tree_equality=yes (the merge is the prediction: nothing was hand-resolved, so the objects cannot differ)"
  else
    echo "tree_equality=NO predicted $PRED_TREE but produced $(git rev-parse "$M7"^{tree})"
  fi
  echo ""
  echo "--- what main brought ---"
  git diff --name-only "$MAIN_OLD" "$MAIN_NEW" > "$GATES/tools005-merge7-main-paths.txt"
  echo "main_paths=$(wc -l < "$GATES/tools005-merge7-main-paths.txt")"
  git diff --numstat "$MAIN_OLD" "$MAIN_NEW" | awk '{a+=$1; d+=$2} END {print "  added="a" deleted="d}'
  for a in src tests apps docs; do
    echo "  paths_in_$a=$(git diff --name-only "$MAIN_OLD" "$MAIN_NEW" -- "$a" | wc -l)"
  done
  echo "main_paths_missing=$(while read -r p; do git cat-file -e "$M7:$p" 2>/dev/null || echo "$p"; done < "$GATES/tools005-merge7-main-paths.txt" | wc -l)"
  echo "paths_this_unit_edited_after_main=$(git diff --name-only "$MAIN_NEW" "$M7" -- $(tr '\n' ' ' < "$GATES/tools005-merge7-main-paths.txt") | wc -l)"
  echo "main_touched_migrations=$(git diff --name-only "$MAIN_OLD" "$MAIN_NEW" -- src/construction_pm/deployment/migrations.py | wc -l)"
  echo ""
  echo "--- the code trees this unit's gates measure ---"
  for d in src tests apps docs/qa; do
    A=$(git rev-parse "$PRE_MERGE:$d"); B=$(git rev-parse "$M7:$d")
    [ "$A" = "$B" ] && echo "  $d tree IDENTICAL to $PRE_MERGE ($A)" || echo "  $d tree CHANGED: $A -> $B"
  done
  echo "apps_paths_from_main=$(git diff --name-only "$MAIN_OLD" "$MAIN_NEW" -- apps | wc -l) (zero means the witness's served bundle still describes the merged tree)"
  echo "diff_vs_pre_merge=$(git diff --name-only "$PRE_MERGE" "$M7" | wc -l) files"
  echo "markers_in_tracked_files=$(git grep -l -E '^(<<<<<<<|>>>>>>>)' -- src tests apps docs 2>/dev/null | wc -l)"
  echo ""
  echo "--- the registry, which #2500 left alone (proof, not assumption) ---"
  py -3 -c "
from construction_pm.deployment.migrations import PRODUCTION_STEPS as S
names = [e.name for e in S]
print('steps=' + str(len(S)), 'contiguous=' + str([e.version for e in S] == list(range(1, len(S) + 1))))
print('tail=' + ', '.join(f'{e.version}:{e.name}' for e in S[-5:]))
from construction_pm.deployment.migrations import _validate_registry
print('validate_registry_returns_all=' + str(len(_validate_registry(S)) == len(S)))
main_last = 'summarize-store-registers'
print('main_registry_end_at_merge_parent=' + str([e.version for e in S if e.name == main_last]))
"
  echo ""
  echo "--- compile sweep on the merged python (main's 13 code paths plus this unit's) ---"
  py -3 -c "
import subprocess, sys
files = subprocess.run(['git','ls-files','*.py'], capture_output=True, text=True).stdout.split()
bad = []
for f in files:
    try:
        compile(open(f, 'rb').read(), f, 'exec')
    except SyntaxError as e:
        bad.append(f + ': ' + str(e))
print('compile_sweep files=' + str(len(files)) + ' failures=' + str(len(bad)))
for b in bad[:10]:
    print('  ' + b)
"
  echo ""
  echo "--- the built bundle the witness served ---"
  DISK=$(sha256sum apps/web/dist/web/src/main.bundle.js | cut -d' ' -f1)
  SIZE=$(stat -c %s apps/web/dist/web/src/main.bundle.js)
  GATE=$(grep -oE '[0-9a-f]{64}\s+\*?dist/web/src/main\.bundle\.js' "$GATES/tools005-merge5-client-legs.txt" | tail -1 | cut -c1-64)
  RUN09=$(grep -oE '(^| )served_sha256=[0-9a-f]{64}' "$GATES/tools005-run09-serving.txt" | head -1 | grep -oE '[0-9a-f]{64}')
  echo "disk_bundle_sha256=$DISK disk_bundle_bytes=$SIZE"
  echo "merge5_gate_build_sha256=$GATE same_as_disk=$([ "$DISK" = "$GATE" ] && echo yes || echo no)"
  echo "run09_served_sha256=$RUN09 same_as_disk=$([ "$DISK" = "$RUN09" ] && echo yes || echo no)"
  echo ""
  echo "--- the migration families on the merged tree (no DSN, so the live half skips) ---"
  py -3 -m pytest -q tests/ -k "migrations" 2>&1 | tail -2
  echo "MIGRATIONS_LEG_EXIT=${PIPESTATUS[0]}"
  echo ""
  echo "--- main's own new families, run beside this unit's ---"
  py -3 -m pytest -q tests/test_bid_comparison.py tests/test_bid_comparison_policy.py tests/test_ai_action_bid_tools.py tests/architecture/test_ai_action_tool_contracts.py 2>&1 | tail -2
  echo "BID_LEG_EXIT=${PIPESTATUS[0]}"
  echo ""
  echo "--- carry: does the suite that ran on $SUITE_HEAD speak for this tree? ---"
  node "$BUNDLE/tools/tools005-carry-proof.mjs" "$SUITE_HEAD" "$M7" "$GATES/tools005-merge7-carry.txt"
  echo "carry_exit=$?"
  grep -E 'verdict=|code_or_test_paths_changed|client_identical|paths_changed' "$GATES/tools005-merge7-carry.txt" | head -4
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
node "$BUNDLE/tools/tools005-merge3-bind.mjs" tools005-merge7-checks.txt >> "$OUT" 2>&1
echo "MERGE7_CHECKS_EXIT=$RC"
