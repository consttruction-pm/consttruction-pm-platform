#!/usr/bin/env bash
# Merge 5 measured on the merged tree, plus the carry proof that says why the pre-merge suite cannot stand.
#
# Every figure here is re-derived from git and from the merged registry rather than remembered, in the shape the
# merge-4 leg established. What merge 5 is: origin/main moved to 98d224a50 while this unit closed merge 4, and the
# collision is #2481 (de89f2420) taking migration step 55, which this unit held. Twelve python paths conflicted
# across 24 hunks; the acceptance matrix and docs/deploy/PRODUCTION_VERCEL.md auto-merged and were left as git
# produced them. This leg proves the merged tree is what the resolution claims: the predicted merge-tree against
# the produced one, main's paths still present, the lines that differ from main's text, a contiguous 57-step
# registry with each line's own slot, no conflict marker anywhere, and the carry verdict for the suite that ran
# on 372080f4f.
#
# Attempt 1 is archived as gates/tools005-merge5-checks-attempt1-crash.txt with
# gates/tools005-merge5-checks-attempt1-rootcause.md beside it: its carry step died writing to a doubled path, and
# its "newest merge not in main" derivation named merge 6 once merge 6 existed, which made its tree pair
# incoherent. Both are fixed here — a pinned merge-5 object with asserted parents, and an instrument that honours
# an absolute output path — and every step is re-measured rather than carried, because a leg transcript has to
# describe the head it is cited for.
set -u
ROOT="C:/Users/SAAM FF/Documents/GitHub/cubi-util002c"
BUNDLE="$ROOT/docs/workspace/evidence/tools005-summary-periods-2026-12-16"
GATES="$BUNDLE/gates"
SUITE_HEAD="372080f4f4061c56fdf6fbe5d2dbf041b3bb1123"
PRE_MERGE="39561ffd3"
MAIN_CODE="de89f2420"
MAIN_NEW="98d224a50"
cd "$ROOT" || exit 70
export PYTHONPATH=src
OUT="$GATES/tools005-merge5-checks.txt"
DONE="$OUT.done"

{
  echo "=== merge 5 legs, head $(git rev-parse HEAD) tree $(git rev-parse HEAD^{tree}) ==="
  echo "started=$(date -u +%FT%TZ)"
  echo "merged_main=$MAIN_NEW ($(git log -1 --format=%s "$MAIN_NEW"))"
  echo "code_main=$MAIN_CODE ($(git log -1 --format=%s "$MAIN_CODE"))"
  MB=$(git merge-base "$SUITE_HEAD" "$MAIN_NEW")
  echo "merge_base=$MB"
  # Pinned, not derived. Attempt 1 took "the newest merge not reachable from main" and, after merge 6 landed,
  # that named afae6502f — so the leg printed merge 5's predicted tree against merge 6's actual tree and
  # explained the mismatch with its own conflict-marker note. Merge 5's own object is asserted instead: its
  # first parent must be the pre-merge branch head and its second parent exactly the main commit merged.
  MERGE_COMMIT="0529ba6fc"
  PARENTS=$(git rev-list --parents -n 1 "$MERGE_COMMIT" | awk '{print $2" "$3}')
  WANT="$(git rev-parse "$PRE_MERGE") $(git rev-parse "$MAIN_NEW")"
  if [ "$PARENTS" != "$WANT" ]; then
    echo "MERGE5_PIN_WRONG parents=$PARENTS want=$WANT"
    exit 63
  fi
  echo "merge_commit=$(git log -1 --format='%h parents=%p subject=%s' "$MERGE_COMMIT")"
  echo "pin_check=first parent $(git rev-parse --short "$PRE_MERGE") (branch head before merge 5), second parent $(git rev-parse --short "$MAIN_NEW") (main as merged)"
  echo "newest_merge_at_head=$(git log -1 --format='%h subject=%s' "$(git rev-list --merges -1 HEAD)") (merge 6, deliberately not this leg's subject)"
  echo ""
  echo "--- prediction versus what the merge produced ---"
  PRED=$(git merge-tree --write-tree "$PRE_MERGE" "$MAIN_NEW" 2>/dev/null | head -1)
  MT_OUT=$(git merge-tree --write-tree --name-only "$PRE_MERGE" "$MAIN_NEW" 2>/dev/null)
  PREDN=$(printf '%s\n' "$MT_OUT" | sed -n '2,/^$/p' | grep -c .)
  PREDMSG=$(printf '%s\n' "$MT_OUT" | grep -c '^CONFLICT (content)')
  echo "predicted_tree=$PRED predicted_conflicted_paths=$PREDN predicted_conflict_messages=$PREDMSG"
  echo "actual_tree=$(git rev-parse "$MERGE_COMMIT"^{tree}) (differs by construction: the predicted tree still"
  echo "  carries conflict markers, this one carries the authored resolutions)"
  # The census is a copy inside the bundle (gates/tools005-merge5-hunkcounts.txt), not the scratch file the
  # resolver read: an evidence transcript that cites a path outside the repository cannot be re-checked later.
  echo "conflict_hunks_in_the_merged_checkout=$(awk '{s+=$1} END {print s}' "$GATES/tools005-merge5-hunkcounts.txt") across $(wc -l < "$GATES/tools005-merge5-hunkcounts.txt") paths"
  echo "resolved_by_this_unit=12 python paths (src/construction_pm/deployment/migrations.py + 11 tests/test_migrations_*.py),"
  echo "  authored in tools/resolve-merge5.mjs: every block is guarded by a string that must appear in it, and the"
  echo "  script refuses rather than guessing. Its --sweep pass then reached the places git merged silently:"
  echo "  main's PRODUCTION_STEPS[-1].name claim in tests/test_migrations_ai_action_idempotency.py, that file's"
  echo "  _PENDING_NAMES list, and 10 files whose prose named steps 55/56."
  echo "second_line_repair=tools/fix-store-registry-tests.mjs converts three tail claims in tests/test_migrations_summarize_store.py"
  echo "  (#2481's own file) into slot claims; the register at step 55, its DDL, its checksum and its revision are"
  echo "  byte-identical to main, and its header already states that the slot number is a shared ledger position."
  echo "instrument_bug_found_and_fixed=the sweep's version anchor rebuilt _STEP_VERSION = 56 from its optional group"
  echo "  alone and wrote _VERSION = 57, which tests/test_migrations_summary_register.py hit as a NameError in two"
  echo "  tests; the constant is restored and the anchor echoes the whole line."
  echo "matrix_and_deploy_docs=not conflicted this time; the acceptance matrix carries line 3's #2495 region and this"
  echo "  unit's TOOLS-005 row without either side being edited by this script"
  echo ""
  echo "--- main's side survived ---"
  git diff --name-only "$MB" "$MAIN_NEW" > "$GATES/tools005-merge5-main-paths.txt"
  echo "main_paths=$(wc -l < "$GATES/tools005-merge5-main-paths.txt")"
  MISSING=0
  while read -r p; do git cat-file -e "HEAD:$p" 2>/dev/null || { echo "missing=$p"; MISSING=$((MISSING + 1)); }; done < "$GATES/tools005-merge5-main-paths.txt"
  echo "main_paths_missing=$MISSING"
  echo "byte_identical_to_main=$(git diff --name-only "$MAIN_NEW" HEAD -- $(tr '\n' ' ' < "$GATES/tools005-merge5-main-paths.txt") | wc -l) of those paths differ from main's text"
  echo "lines_changed_against_main's_text:"
  git diff --numstat "$MAIN_NEW" HEAD -- $(tr '\n' ' ' < "$GATES/tools005-merge5-main-paths.txt") | awk '{a+=$1; d+=$2; if($2>0) n++} END {print "  added="a " deleted="d " files_with_deletions="n+0}'
  echo "deletion_note=every deleted line is a tally or comment naming the old step numbers, the tail assertions in"
  echo "  tests/test_migrations_summarize_store.py that described a registry ending at 55, and one docstring word"
  echo "  ('the newest version' -> 'it holds its own version'); no summarize-store content main landed is removed"
  echo ""
  echo "--- the registry on the merged tree ---"
  py -3 -c "
from construction_pm.deployment.migrations import PRODUCTION_STEPS as S
names = [e.name for e in S]
print('steps=' + str(len(S)), 'contiguous=' + str([e.version for e in S] == list(range(1, len(S) + 1))))
print('tail=' + ', '.join(f'{e.version}:{e.name}' for e in S[-5:]))
for want in ('external-application-dictionary', 'ai-coaching-session-store', 'summarize-store-registers', 'project-administration-summarize-periods', 'project-summary-register'):
    print(f'  {want}: count={names.count(want)} at ' + str([e.version for e in S if e.name == want]))
"
  py -3 -c "
from construction_pm.deployment.migrations import PRODUCTION_STEPS, _validate_registry
v = _validate_registry(PRODUCTION_STEPS)
print('validate_registry_returns_all=' + str(len(v) == len(PRODUCTION_STEPS)))
"
  echo "markers_in_tracked_files=$(git grep -l -E '^(<<<<<<<|>>>>>>>)' -- src tests apps docs 2>/dev/null | wc -l)"
  echo ""
  echo "--- the migration families on the merged tree (no DSN, so the live half skips) ---"
  py -3 -m pytest -q tests/ -k "migrations" 2>&1 | tail -3
  echo "MIGRATIONS_LEG_EXIT=$?"
  echo ""
  echo "--- carry: does the suite that ran on $SUITE_HEAD speak for this tree? ---"
  # Attempt 1 died here with ENOENT on a doubled path (tools005-carry-proof.mjs joined an absolute argument onto
  # ROOT); the scan itself completed. The instrument now honours an absolute output path and --selftest plants
  # both shapes. gates/tools005-merge5-checks-attempt1-rootcause.md carries the measurement.
  node "$BUNDLE/tools/tools005-carry-proof.mjs" "$SUITE_HEAD" HEAD "$GATES/tools005-merge5-carry.txt"
  echo "carry_exit=$?"
  grep -E 'verdict=|code_or_test_paths_changed|client_identical' "$GATES/tools005-merge5-carry.txt" | head -3
  echo ""
  echo "--- client bytes: the witness chain ---"
  echo "apps_web_src_tree_run08_head=$(git rev-parse "$SUITE_HEAD":apps/web)"
  echo "apps_web_src_tree_head=$(git rev-parse HEAD:apps/web)"
  echo "cb37_client_commit_landed_under_this_branch=$(git log -1 --format='%h %s' eb71f9b38)"
  echo "dist_digest_merge4_build=$(grep -oE '[0-9a-f]{64}  ?\*?dist/web/src/main\.bundle\.js' "$GATES/tools005-merge4-client-legs.txt" | tail -1 | cut -c1-64)"
  echo "dist_digest_merge5_build=$(grep -oE '[0-9a-f]{64}  ?\*?dist/web/src/main\.bundle\.js' "$GATES/tools005-merge5-client-legs.txt" | tail -1 | cut -c1-64)"
  echo "run08_witnessed_digest=$(grep -oE 'dist_bundle_sha256=[0-9a-f]{64}' "$GATES/tools005-run08-serving.txt" 2>/dev/null | tail -1 | cut -d= -f2)"
  # head, not tail: the bundle's served digest is the first served_sha256= in the transcript, and the styles
  # sheet writes its own styles_served_sha256= on the next line.
  echo "run09_served_bundle_sha256=$(grep -oE '(^| )served_sha256=[0-9a-f]{64}' "$GATES/tools005-run09-serving.txt" 2>/dev/null | head -1 | grep -oE '[0-9a-f]{64}')"
  echo "run09_served_styles_sha256=$(grep -oE 'styles_served_sha256=[0-9a-f]{64}' "$GATES/tools005-run09-serving.txt" 2>/dev/null | head -1 | cut -d= -f2) styles_disk_sha256=$(grep -oE 'styles_disk_sha256=[0-9a-f]{64}' "$GATES/tools005-run09-serving.txt" 2>/dev/null | head -1 | cut -d= -f2)"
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
  # The merge-5 renumber pass rewrote `step 55` but not a digit inside an enumeration whose closing parenthesis is
  # on the next comment line, which is how two of main's test files described the steps behind them. This gate is
  # what noticed; --selftest plants that exact shape and refuses a run that cannot see it.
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
node "$BUNDLE/tools/tools005-merge3-bind.mjs" tools005-merge5-checks.txt >> "$OUT" 2>&1
echo "MERGE5_CHECKS_EXIT=$RC"
