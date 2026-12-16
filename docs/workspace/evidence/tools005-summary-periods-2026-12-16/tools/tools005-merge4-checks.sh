#!/usr/bin/env bash
# Merge 4 (main 6d743c1ac) measured on the merged tree, with the carry proof for the suite that ran below it.
#
# main moved one commit while this unit's suite was running, and that commit is another line's file
# (docs/deploy/PRODUCTION_VERCEL.md). The rule is to merge main before landing and to document rather than
# hand-edit a file owned elsewhere; the expensive consequence (re-running a multi-hour suite) is decided by
# measurement: tools005-carry-proof.mjs says whether the suite's numbers still describe this tree.
set -u
ROOT="C:/Users/SAAM FF/Documents/GitHub/cubi-util002c"
BUNDLE="$ROOT/docs/workspace/evidence/tools005-summary-periods-2026-12-16"
GATES="$BUNDLE/gates"
SUITE_HEAD="372080f4f4061c56fdf6fbe5d2dbf041b3bb1123"
MAIN_NEW="6d743c1ac"
cd "$ROOT" || exit 70
export PYTHONPATH=src
OUT="$GATES/tools005-merge4-checks.txt"
DONE="$OUT.done"

{
  echo "=== merge 4 legs, head $(git rev-parse HEAD) tree $(git rev-parse HEAD^{tree}) ==="
  echo "started=$(date -u +%FT%TZ)"
  echo "merged_main=$MAIN_NEW ($(git log -1 --format=%s "$MAIN_NEW"))"
  echo "merge_base=$(git merge-base "$SUITE_HEAD" "$MAIN_NEW")"
  echo ""
  echo "--- what main contributed ---"
  git diff --name-status "$SUITE_HEAD" HEAD
  echo "ownership_note=the single path is docs/deploy/, owned by the Preview/deploy line; this unit resolved"
  echo "  nothing by hand in it (merge-tree predicted the tree before the merge and the merge reproduced it)"
  echo ""
  echo "--- carry: does the suite that ran on $SUITE_HEAD speak for this tree? ---"
  node "$BUNDLE/tools/tools005-carry-proof.mjs" "$SUITE_HEAD" HEAD "$GATES/tools005-merge4-carry.txt"
  echo "carry_exit=$?"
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
  echo "--- client bytes unchanged, so witness run 07 still binds the landing head ---"
  echo "apps_web_tree_suite_head=$(git rev-parse "$SUITE_HEAD":apps/web)"
  echo "apps_web_tree_head=$(git rev-parse HEAD:apps/web)"
  echo "run07_tree=b902e66d14c05b04d463719273254cbc3e528a83 apps_web=$(git rev-parse b902e66d1:apps/web)"
  echo "finished=$(date -u +%FT%TZ)"
} > "$OUT" 2>&1
RC=$?
echo "leg_exit=$RC" >> "$OUT"
: > "$DONE"
node "$BUNDLE/tools/tools005-merge3-bind.mjs" tools005-merge4-checks.txt >> "$OUT" 2>&1
echo "MERGE4_CHECKS_EXIT=$RC"
