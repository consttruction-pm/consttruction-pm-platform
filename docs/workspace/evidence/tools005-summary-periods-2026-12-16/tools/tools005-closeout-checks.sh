#!/usr/bin/env bash
# The last cheap leg: it runs on the closeout documentation head (matrix rows + summary + this bundle), after
# merge 4, so the head that actually gets squash-landed carries its own measurement rather than borrowing one.
#
# Nothing here is expensive: three generated-artifact --check runs, the citation verifier, and the tree chain
# that keeps witness run 07 and the suite bound to this head.
set -u
ROOT="C:/Users/SAAM FF/Documents/GitHub/cubi-util002c"
BUNDLE="$ROOT/docs/workspace/evidence/tools005-summary-periods-2026-12-16"
GATES="$BUNDLE/gates"
MERGE4_HEAD_FILE="$GATES/tools005-merge4-merge.txt"
cd "$ROOT" || exit 70
export PYTHONPATH=src
[ -f "$MERGE4_HEAD_FILE" ] || { echo "no merge-4 record to compare against"; exit 66; }
MERGE4_HEAD=$(grep -oE 'merge_commit=[0-9a-f]{40}' "$MERGE4_HEAD_FILE" | cut -d= -f2)
OUT="$GATES/tools005-closeout-checks.txt"
DONE="$OUT.done"

{
  echo "=== closeout leg, head $(git rev-parse HEAD) tree $(git rev-parse HEAD^{tree}) ==="
  echo "started=$(date -u +%FT%TZ)"
  echo "merge4_head=$MERGE4_HEAD"
  echo ""
  echo "--- what this documentation head changed over the merged tree ---"
  git diff --name-status "$MERGE4_HEAD" HEAD | sed 's/^/  /'
  echo "code_paths=$(git diff --name-only "$MERGE4_HEAD" HEAD -- apps src tests tools package.json tsconfig.json | grep -c .)"
  echo ""
  echo "--- generated artifacts (the matrix rows are an input to the toolbar and coverage checks) ---"
  node docs/qa/tools/v26-help-parity-audit/scan-shortcut-catalogue.mjs --check
  echo "SHORTCUT_CHECK_EXIT=$?"
  node docs/qa/tools/v26-help-parity-audit/build-toolbar-parity.mjs --check
  echo "TOOLBAR_CHECK_EXIT=$?"
  node docs/qa/tools/v26-help-parity-audit/build-help-coverage-matrix.mjs --check
  echo "MATRIX_CHECK_EXIT=$?"
  echo ""
  echo "--- citations on this tree ---"
  node "$BUNDLE/tools/tools005-citations-verify.mjs"
  echo "CITATIONS_EXIT=$?"
  echo ""
  echo "--- the chain that binds the suite and the witness to this head ---"
  echo "apps_web_suite_head=$(git rev-parse 372080f4f:apps/web)"
  echo "apps_web_run07_head=$(git rev-parse b902e66d1:apps/web)"
  echo "apps_web_this_head=$(git rev-parse HEAD:apps/web)"
  node "$BUNDLE/tools/tools005-carry-proof.mjs" 372080f4f HEAD "$GATES/tools005-closeout-carry.txt"
  echo "carry_exit=$?"
  echo "finished=$(date -u +%FT%TZ)"
} > "$OUT" 2>&1
RC=$?
echo "leg_exit=$RC" >> "$OUT"
: > "$DONE"
node "$BUNDLE/tools/tools005-merge3-bind.mjs" tools005-closeout-checks.txt >> "$OUT" 2>&1
echo "CLOSEOUT_CHECKS_EXIT=$RC"
tail -14 "$OUT"
