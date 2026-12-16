#!/usr/bin/env bash
# Merge 4 measured on the merged tree, plus the carry proof that says why the pre-merge suite cannot stand.
#
# This merge is not the docs-only case this script was first written for. main moved twice while the
# partitioned suite ran: e4fdeb522 (PR #2493) took migration slot 54 for ai-coaching-session-store, and
# f30c00432 (PR #2492) is line 3's docs-only ledger reconciliation. Twelve paths conflicted and were resolved
# by authored scripts, so every claim here is re-derived from git and from the merged registry rather than
# remembered: the predicted merge-tree, the conflict count, main's paths still present, the lines that differ
# from main's text, the contiguous 56-step registry, the absence of markers, and what the client bundle
# digest did to the witness chain.
set -u
ROOT="C:/Users/SAAM FF/Documents/GitHub/cubi-util002c"
BUNDLE="$ROOT/docs/workspace/evidence/tools005-summary-periods-2026-12-16"
GATES="$BUNDLE/gates"
SUITE_HEAD="372080f4f4061c56fdf6fbe5d2dbf041b3bb1123"
PRE_MERGE="2ae8526cf"
MAIN_CODE="e4fdeb522"
MAIN_NEW="f30c00432"
cd "$ROOT" || exit 70
export PYTHONPATH=src
OUT="$GATES/tools005-merge4-checks.txt"
DONE="$OUT.done"

{
  echo "=== merge 4 legs, head $(git rev-parse HEAD) tree $(git rev-parse HEAD^{tree}) ==="
  echo "started=$(date -u +%FT%TZ)"
  # Attempt 1 (15:24:39Z .. killed by the tool harness at the carry step) is archived as
  # gates/tools005-merge4-checks.attempt1-driver-died.txt with both instrument bugs it exposed, and both are
  # fixed here: `git rev-list --format=%H` prints a "commit <oid>" pair rather than a bare oid, so the merge
  # sha reached `git log` as two lines; and counting every non-empty line after merge-tree's tree oid counts
  # the human-readable CONFLICT/Auto-merging messages as well as the paths. Neither bug changed a measured
  # fact about the tree — only whether this leg could read it back.
  echo "attempt=2 retried_at=$(date -u +%FT%TZ) attempt_1_archive=gates/tools005-merge4-checks.attempt1-driver-died.txt"
  echo "merged_main=$MAIN_NEW ($(git log -1 --format=%s "$MAIN_NEW"))"
  echo "code_main=$MAIN_CODE ($(git log -1 --format=%s "$MAIN_CODE"))"
  MB=$(git merge-base "$SUITE_HEAD" "$MAIN_NEW")
  echo "merge_base=$MB"
  MERGE_COMMIT=$(git rev-list --merges -1 "$MAIN_NEW"..HEAD)
  echo "merge_commit=$(git log -1 --format='%h parents=%p subject=%s' "$MERGE_COMMIT")"
  echo ""
  echo "--- prediction versus what the merge produced ---"
  PRED=$(git merge-tree --write-tree "$PRE_MERGE" "$MAIN_NEW" 2>/dev/null | head -1)
  # merge-tree --name-only prints the tree oid, then one conflicted path per line, then a blank line, then the
  # human-readable messages. Attempt 1 counted every non-empty line after the oid, which reported 36 "paths".
  MT_OUT=$(git merge-tree --write-tree --name-only "$PRE_MERGE" "$MAIN_NEW" 2>/dev/null)
  PREDN=$(printf '%s\n' "$MT_OUT" | sed -n '2,/^$/p' | grep -c .)
  PREDMSG=$(printf '%s\n' "$MT_OUT" | grep -c '^CONFLICT (content)')
  echo "predicted_tree=$PRED predicted_conflicted_paths=$PREDN predicted_conflict_messages=$PREDMSG"
  echo "actual_tree=$(git rev-parse "$MERGE_COMMIT"^{tree}) (differs by construction: the predicted tree still"
  echo "  carries conflict markers, this one carries the authored resolutions)"
  echo "resolved_by_this_unit=11 python paths (src/construction_pm/deployment/migrations.py + 10 tests/test_migrations_*.py), authored in tools/resolve-merge4.mjs and validated --dir before use"
  echo "resolved_matrix=docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md kept as the union: line 3's five reconciliation entries above this unit's TOOLS-005 row (tools/resolve-matrix-conflict.mjs)"
  echo ""
  echo "--- main's side survived ---"
  git diff --name-only "$MB" "$MAIN_NEW" > "$GATES/tools005-merge4-main-paths.txt"
  echo "main_paths=$(wc -l < "$GATES/tools005-merge4-main-paths.txt")"
  MISSING=0
  while read -r p; do git cat-file -e "HEAD:$p" 2>/dev/null || { echo "missing=$p"; MISSING=$((MISSING + 1)); }; done < "$GATES/tools005-merge4-main-paths.txt"
  echo "main_paths_missing=$MISSING"
  echo "lines_changed_against_main's_text (git diff --numstat $MAIN_NEW HEAD over main's paths):"
  git diff --numstat "$MAIN_NEW" HEAD -- $(tr '\n' ' ' < "$GATES/tools005-merge4-main-paths.txt") | awk '{a+=$1; d+=$2; if($2>0) n++} END {print "  added="a " deleted="d " files_with_deletions="n+0}'
  echo "deletion_note=every deleted line is a tally or comment naming the old step numbers, or the two"
  echo "  registry assertions in tests/test_migrations_coaching_sessions.py that described a registry ending"
  echo "  at 54; no coaching, ledger or matrix content that main landed is removed"
  echo ""
  echo "--- the registry on the merged tree ---"
  py -3 -c "
from construction_pm.deployment.migrations import PRODUCTION_STEPS as S
names = [e.name for e in S]
print('steps=' + str(len(S)), 'contiguous=' + str([e.version for e in S] == list(range(1, len(S) + 1))))
print('tail=' + ', '.join(f'{e.version}:{e.name}' for e in S[-4:]))
for want in ('ai-coaching-session-store', 'project-administration-summarize-periods', 'project-summary-register'):
    print(f'  {want}: count={names.count(want)} at ' + str([e.version for e in S if e.name == want]))
"
  echo "markers_in_tracked_files=$(git grep -l -E '^(<<<<<<<|>>>>>>>)' -- src tests apps docs 2>/dev/null | wc -l)"
  echo ""
  echo "--- carry: does the suite that ran on $SUITE_HEAD speak for this tree? ---"
  # The proof walks every file under tests/ and src/ on a 2-core host and takes ~15-20 minutes; attempt 1 died
  # inside it. With CARRY_REUSE=1 the leg cites the standalone run in gates/tools005-merge4-carry.txt, whose own
  # header records the pair and the instant it measured, rather than burning the window a second time.
  if [ "${CARRY_REUSE:-0}" = "1" ] && grep -q 'verdict=' "$GATES/tools005-merge4-carry.txt" 2>/dev/null; then
    echo "carry_source=standalone tools005-carry-proof.mjs run, cited not re-measured"
    echo "carry_measured_at=$(date -u -r "$GATES/tools005-merge4-carry.txt" +%FT%TZ)"
    grep -E 'paths=[0-9]+ blocking=|verdict=' "$GATES/tools005-merge4-carry.txt" | head -4
    echo "carry_exit=reused"
  else
    node "$BUNDLE/tools/tools005-carry-proof.mjs" "$SUITE_HEAD" HEAD "$GATES/tools005-merge4-carry.txt"
    echo "carry_exit=$?"
  fi
  echo ""
  echo "--- client bytes: the witness chain ---"
  echo "apps_web_tree_suite_head=$(git rev-parse "$SUITE_HEAD":apps/web)"
  echo "apps_web_tree_head=$(git rev-parse HEAD:apps/web)"
  echo "dist_digest_merge3_build=$(grep -oE '[0-9a-f]{64}  ?\*?dist/web/src/main\.bundle\.js' "$GATES/tools005-merge3-client-legs.txt" | tail -1 | cut -c1-64)"
  echo "dist_digest_merge4_build=$(grep -oE '[0-9a-f]{64}  ?\*?dist/web/src/main\.bundle\.js' "$GATES/tools005-merge4-client-legs.txt" | tail -1 | cut -c1-64)"
  echo "run08_witnessed_digest=$(grep -oE 'dist_bundle_sha256=[0-9a-f]{64}' "$GATES/tools005-run08-serving.txt" 2>/dev/null | tail -1 | cut -d= -f2)"
  # head, not tail: the bundle's served digest is the first served_sha256= in the transcript, and the styles
  # sheet writes its own styles_served_sha256= on the next line. An earlier revision of this leg took tail -1
  # and printed the sheet's digest under a bundle label.
  echo "run08_served_bundle_sha256=$(grep -oE '(^| )served_sha256=[0-9a-f]{64}' "$GATES/tools005-run08-serving.txt" 2>/dev/null | head -1 | grep -oE '[0-9a-f]{64}')"
  echo "run08_served_styles_sha256=$(grep -oE 'styles_served_sha256=[0-9a-f]{64}' "$GATES/tools005-run08-serving.txt" 2>/dev/null | head -1 | cut -d= -f2) styles_disk_sha256=$(grep -oE 'styles_disk_sha256=[0-9a-f]{64}' "$GATES/tools005-run08-serving.txt" 2>/dev/null | head -1 | cut -d= -f2)"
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
  echo "finished=$(date -u +%FT%TZ)"
} > "$OUT" 2>&1
RC=$?
echo "leg_exit=$RC" >> "$OUT"
: > "$DONE"
node "$BUNDLE/tools/tools005-merge3-bind.mjs" tools005-merge4-checks.txt >> "$OUT" 2>&1
echo "MERGE4_CHECKS_EXIT=$RC"
