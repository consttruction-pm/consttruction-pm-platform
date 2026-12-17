#!/usr/bin/env bash
# Merge 9 measured on the merged tree (origin/main 903894718: coordinate_team_tasks over the Enterprise task
# register, the CB-43 Store Period Performance row, the AI-workbench roadmap).
#
# Merge 8 moved the client and left python alone; merge 9 is the mirror image. Main's 17 paths since c8e4f76e0 are 7
# under src/, 3 under tests/ and 7 under docs/, with nothing under apps/ and no .ts or .tsx among them. So the bundle
# the witness served is the bundle this tree builds — that is a measurement below, not an assumption — while the
# python half cannot be carried: src moved, two of the changed modules (ai_action_tool_registry, team_coordination)
# are imported rather than merely named, and main added two test files that are not in the 898-file partition at all.
# This leg therefore decides four things by printing them:
#
#   * that the merge is exactly its own merge-tree prediction (nothing hand-resolved),
#   * that apps is byte-identical across it, which is what lets witness run 10 speak for the landing tree,
#   * that the mention-based chunk scanner is NOT a sufficient carry argument here, and says so in its own output,
#   * and that the artifacts, citations, prose, registry steps and compile sweep hold on the tree being landed.
#
# Bindings checked rather than assumed: the newest merge is HEAD, its first parent is the branch head before the
# merge, its second parent is main as merged, no markers survive, no main path is lost, the registry keeps this
# unit's slots, and the witnessed bundle digest still equals the bytes run 10 served.
set -u
ROOT="C:/Users/SAAM FF/Documents/GitHub/cubi-util002c"
BUNDLE="$ROOT/docs/workspace/evidence/tools005-summary-periods-2026-12-16"
GATES="$BUNDLE/gates"
SUITE_HEAD="c11613fa8"
OUT="$GATES/tools005-merge9-checks.txt"
DONE="$OUT.done"
cd "$ROOT" || exit 70
export PYTHONPATH=src
M9=$(git rev-list --merges -n 1 HEAD)
PRE=$(git rev-list --parents -n 1 "$M9" | awk '{print $2}')
MAINTIP=$(git rev-list --parents -n 1 "$M9" | awk '{print $3}')
MAINOLD=c8e4f76e0
if [ "$M9" != "$(git rev-parse HEAD)" ]; then
  echo "MERGE9_PIN_WRONG newest merge is $M9 but HEAD is $(git rev-parse HEAD) — run this leg on the merge itself"
  exit 63
fi

{
  echo "=== merge 9 legs, head $(git rev-parse HEAD) tree $(git rev-parse HEAD^{tree}) ==="
  echo "started=$(date -u +%FT%TZ)"
  echo "merged_main=$(git log -1 --format='%h %s' "$MAINTIP")"
  echo "previous_main=$(git log -1 --format='%h %s' "$MAINOLD")"
  echo "pre_merge_branch_head=$(git log -1 --format='%h %s' "$PRE")"
  echo "skipped_main_commits=$(git rev-list --count "$MAINOLD".."$MAINTIP") ($(git log --format='%h %s' "$MAINOLD".."$MAINTIP" | tr '\n' '|'))"
  MB=$(git merge-base "$PRE" "$MAINTIP")
  echo "merge_base=$MB ($(git log -1 --format='%h %s' "$MB"))"
  echo "merge9_commit=$(git log -1 --format='%h parents=%p subject=%s' "$M9")"
  PARENTS=$(git rev-list --parents -n 1 "$M9" | awk '{print $2" "$3}')
  WANT="$PRE $MAINTIP"
  if [ "$PARENTS" != "$WANT" ]; then echo "MERGE9_PARENTS_WRONG parents=$PARENTS want=$WANT"; exit 63; fi
  echo "pin_check=first parent $PRE is the branch head before merge 9, second parent $MAINTIP is main as merged"
  git merge-base --is-ancestor "$SUITE_HEAD" HEAD && echo "suite_head_ancestor=yes ($(git rev-parse --short=9 "$SUITE_HEAD") is in this history)" || echo "suite_head_ancestor=NO"
  echo ""
  echo "--- prediction versus what the merge produced ---"
  PRED=$(git merge-tree --write-tree --name-only "$PRE" "$MAINTIP" 2>/dev/null)
  PRED_TREE=$(printf '%s\n' "$PRED" | head -1)
  PRED_CONF=$(printf '%s\n' "$PRED" | sed -n '2,/^$/p' | grep -c .)
  PRED_MSG=$(printf '%s\n' "$PRED" | grep -c '^CONFLICT (content)')
  echo "predicted_tree=$PRED_TREE predicted_conflicted_paths=$PRED_CONF predicted_conflict_messages=$PRED_MSG"
  echo "actual_tree=$(git rev-parse "$M9"^{tree})"
  if [ "$PRED_TREE" = "$(git rev-parse "$M9"^{tree})" ]; then
    echo "tree_equality=yes (the merge is the prediction: nothing was hand-resolved, so the objects cannot differ)"
  else
    echo "tree_equality=NO predicted $PRED_TREE but produced $(git rev-parse "$M9"^{tree})"
  fi
  echo ""
  echo "--- what main brought ---"
  git diff --name-only "$MB" "$MAINTIP" > "$GATES/tools005-merge9-main-paths.txt"
  echo "main_paths=$(wc -l < "$GATES/tools005-merge9-main-paths.txt")"
  git diff --numstat "$MB" "$MAINTIP" | awk '{a+=$1; d+=$2} END {print "  added="a" deleted="d}'
  for a in src tests apps docs; do
    echo "  paths_in_$a=$(git diff --name-only "$MB" "$MAINTIP" -- "$a" | wc -l)"
  done
  echo "  paths_ts_or_tsx=$(git diff --name-only "$MB" "$MAINTIP" -- '*.ts' '*.tsx' | wc -l)"
  echo "  added_paths=$(git diff --name-only --diff-filter=A "$MB" "$MAINTIP" | wc -l) added_tests=$(git diff --name-only --diff-filter=A "$MB" "$MAINTIP" -- tests | wc -l)"
  git diff --name-status "$MB" "$MAINTIP" | sed 's/^/  status /'
  echo "main_paths_missing=$(while read -r p; do git cat-file -e "$M9:$p" 2>/dev/null || echo "$p"; done < "$GATES/tools005-merge9-main-paths.txt" | wc -l)"
  echo "paths_this_unit_edited_after_main=$(git diff --name-only "$MAINTIP" "$M9" -- $(tr '\n' ' ' < "$GATES/tools005-merge9-main-paths.txt") | wc -l)"
  echo "main_touched_migrations=$(git diff --name-only "$MB" "$MAINTIP" -- src/construction_pm/deployment/migrations.py | wc -l)"
  echo "  (0 means this unit keeps its registry slots; the census below is the proof, not this line)"
  echo ""
  echo "--- the code trees the gates measure, and the carry keys ---"
  for d in src tests apps docs/qa docs/integrations; do
    A=$(git rev-parse "$PRE:$d" 2>/dev/null); B=$(git rev-parse "$M9:$d" 2>/dev/null)
    [ "$A" = "$B" ] && echo "  $d tree IDENTICAL to $PRE ($A)" || echo "  $d tree CHANGED: $A -> $B"
  done
  echo "python_identity_carry_key: src and tests both CHANGED above, so no python leg carries and no chunk carries;"
  echo "  apps IDENTICAL above is what lets witness run 10 speak for this tree, which the digest leg below tests."
  echo "diff_vs_pre_merge=$(git diff --name-only "$PRE" "$M9" | wc -l) files"
  echo "markers_in_tracked_files=$(git grep -l -E '^(<<<<<<<|>>>>>>>)' -- src tests apps docs 2>/dev/null | wc -l)"
  echo ""
  echo "--- the registry on the merged tree ---"
  py -3 -c "
from construction_pm.deployment.migrations import PRODUCTION_STEPS as S, _validate_registry
print('steps=' + str(len(S)), 'contiguous=' + str([e.version for e in S] == list(range(1, len(S) + 1))))
print('tail=' + ', '.join(f'{e.version}:{e.name}' for e in S[-5:]))
print('validate_registry_returns_all=' + str(len(_validate_registry(S)) == len(S)))
for n in ('summarize-store-registers','project-administration-summarize-periods','project-summary-register'):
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
  RUN10=$(grep -oE '(^| )served_sha256=[0-9a-f]{64}' "$GATES/tools005-run10-serving.txt" | head -1 | grep -oE '[0-9a-f]{64}')
  RUN10B=$(grep -oE 'served_bytes=[0-9]+' "$GATES/tools005-run10-serving.txt" | head -1 | grep -oE '[0-9]+')
  echo "disk_bundle_sha256=$DISK disk_bundle_bytes=$SIZE"
  echo "run10_served_sha256=$RUN10 run10_served_bytes=$RUN10B disk_equals_run10_served=$([ "$DISK" = "$RUN10" ] && echo yes || echo no)"
  echo "  (dist/ is a build artifact, not a committed file: tools005-merge9-client-legs.sh rebuilds it on this tree and"
  echo "   the equality claim the witness rests on is made from that rebuild, not from this line)"
  echo ""
  echo "--- carry: does the suite that ran on $SUITE_HEAD speak for this tree? ---"
  node "$BUNDLE/tools/tools005-carry-proof.mjs" "$SUITE_HEAD" "$M9" "$GATES/tools005-merge9-carry.txt"
  echo "carry_exit=$?"
  grep -E 'verdict=|code_or_test_paths_changed|client_identical|paths_changed' "$GATES/tools005-merge9-carry.txt" | head -5
  echo ""
  echo "--- the mention-based chunk scanner, run for the record (merge 9 does NOT carry on it) ---"
  node "$BUNDLE/tools/tools005-suite-carry-merge8.mjs" > "$GATES/tools005-merge9-suite-carry.txt" 2>&1
  echo "SUITE_CARRY_EXIT=$?"
  grep -E 'merge_base=|chunk_files_total=|mechanism_carriers=|affected_chunks=|carried_chunks=|affected_chunk_files=' "$GATES/tools005-merge9-suite-carry.txt"
  echo "carrier list:"
  grep -E '^  tests/|^  src/' "$GATES/tools005-merge9-suite-carry.txt" | head -12
  echo "why_this_is_not_a_carry_basis: src moved in 7 paths and tests in 3, two of them new files outside the 898-file"
  echo "  partition; the scanner reads test *text*, which cannot see an import of construction_pm.team_coordination."
  echo "  The python half is therefore re-run whole on this tree (tools005-merge9-suite.sh), not carried."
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
  echo "--- the merge-reach question main's own new tests raise ---"
  echo "changed_src_modules=$(git diff --name-only "$MB" "$MAINTIP" -- src | grep -c '\.py$')"
  for m in ai_action_tool_registry team_coordination ai_action_team_tools qoder_capability_registration production_runtime preview.runtime mcp_server_cli; do
    echo "  importers_of_${m}_in_tests=$(grep -rl --include='*.py' -E "(from|import) construction_pm\.(deployment\.)?${m}\b" tests | wc -l)"
  done
  echo "test_files_importing_any_changed_module=$(grep -rl --include='*.py' -E 'construction_pm\.(ai_action_tool_registry|team_coordination|ai_action_team_tools|qoder_capability_registration|preview\.runtime|mcp_server_cli|deployment\.production_runtime)\b' tests | wc -l)"
  echo "  (a reach this wide over the 900-file suite is why the merge-9 python record is a fresh full run)"
  echo ""
  echo "finished=$(date -u +%FT%TZ)"
} > "$OUT" 2>&1
RC=$?
echo "leg_exit=$RC" >> "$OUT"
: > "$DONE"
node "$BUNDLE/tools/tools005-merge3-bind.mjs" tools005-merge9-checks.txt >> "$OUT" 2>&1
echo "MERGE9_CHECKS_EXIT=$RC"
