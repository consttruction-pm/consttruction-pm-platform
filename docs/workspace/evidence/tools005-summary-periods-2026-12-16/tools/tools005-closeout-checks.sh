#!/usr/bin/env bash
# The last cheap leg: it runs on the closeout documentation head (matrix rows + summary + this bundle), after
# merge 4, so the head that actually gets squash-landed carries its own measurement rather than borrowing one.
#
# Rewritten for merge 4 because the assumptions the merge-3 version was written against no longer hold: the
# merge is no longer HEAD (the coaching-test fix and the evidence commits sit on top of b8d1060cd), the suite
# head is no longer 372080f4f (that run was aborted at 17 of 23 chunks and archived), and the witness is run 08
# on the merge-4 rebuild 370134c4…, not run 07 on b1322c8b…. Nothing is remembered here: the merge commit is
# read with rev-list --merges, the suite head with the suite's own preamble, the run-08 digest with its transcript.
#
# Nothing in this leg is expensive: three generated-artifact --check runs, the citation verifier, and the tree
# chain that binds the suite and the browser witness to this head.
set -u
ROOT="C:/Users/SAAM FF/Documents/GitHub/cubi-util002c"
BUNDLE="$ROOT/docs/workspace/evidence/tools005-summary-periods-2026-12-16"
GATES="$BUNDLE/gates"
SUITE_LOG="$BUNDLE/suite/suite.log"
cd "$ROOT" || exit 70
export PYTHONPATH=src
[ -f "$SUITE_LOG" ] || { echo "NO_SUITE_LOG refusing a closeout with no suite number"; exit 66; }
SUITE_HEAD=$(grep -E '^suite_preamble=' "$SUITE_LOG" | tail -1 | grep -oE 'head=[0-9a-f]{40}' | cut -d= -f2)
[ -n "$SUITE_HEAD" ] || { echo "NO_SUITE_HEAD_IN_PREAMBLE"; exit 66; }
grep -q "SUITE_FINISHED failed=0" "$SUITE_LOG" || { echo "SUITE_NOT_GREEN refusing a closeout leg"; exit 65; }
MERGE4_HEAD=$(git rev-list --merges -1 --first-parent "$SUITE_HEAD" | head -1)
OUT="$GATES/tools005-closeout-checks.txt"
DONE="$OUT.done"

{
  echo "=== closeout leg, head $(git rev-parse HEAD) tree $(git rev-parse HEAD^{tree}) ==="
  echo "started=$(date -u +%FT%TZ)"
  echo "suite_head=$SUITE_HEAD"
  echo "merge4_head=$MERGE4_HEAD ($(git log -1 --format='%h %s' "$MERGE4_HEAD"))"
  echo "merge4_parents=$(git log -1 --format='%p' "$MERGE4_HEAD")"
  echo ""
  echo "--- what this documentation head changed over the suite head ---"
  git diff --name-status "$SUITE_HEAD" HEAD | sed 's/^/  /'
  echo "paths_total=$(git diff --name-only "$SUITE_HEAD" HEAD | grep -c .)"
  echo "code_paths=$(git diff --name-only "$SUITE_HEAD" HEAD -- apps src tests tools package.json tsconfig.json | grep -c .)"
  echo "non_docs_paths=$(git diff --name-only "$SUITE_HEAD" HEAD | grep -v '^docs/' | grep -c .)"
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
  echo "--- step-reference census: no stale 54/55/56 digit anywhere this unit owns ---"
  echo "audit_scope=src tests apps/web/src this bundle the matrix, pattern from tools/resolve-merge4.mjs --audit"
  # the full census is archived, the transcript prints its head; $? after a pipe to head would have reported
  # head's status rather than the auditor's.
  node "$BUNDLE/tools/resolve-merge4.mjs" --audit > "$GATES/tools005-closeout-step-audit.txt" 2>&1
  STEP_AUDIT_EXIT=$?
  echo "step_audit_lines=$(grep -c . "$GATES/tools005-closeout-step-audit.txt") step_audit_files=$(grep -oE '^files_with_step_refs=[0-9]+' "$GATES/tools005-closeout-step-audit.txt" | cut -d= -f2)"
  sed "s/^/  /" "$GATES/tools005-closeout-step-audit.txt" | head -60
  echo "STEP_AUDIT_EXIT=$STEP_AUDIT_EXIT"
  echo ""
  echo "--- the chain that binds the suite and witness run 08 to this head ---"
  echo "apps_web_suite_head=$(git rev-parse "$SUITE_HEAD":apps/web)"
  echo "apps_web_merge4_head=$(git rev-parse "$MERGE4_HEAD":apps/web)"
  echo "apps_web_this_head=$(git rev-parse HEAD:apps/web)"
  echo "suite_head_tree_sha256=$(grep -oE 'dist_bundle_sha256=[0-9a-f]{64}' "$GATES/tools005-run08-serving.txt" 2>/dev/null | head -1 | cut -d= -f2)"
  echo "run08_served_sha256=$(grep -oE 'served_sha256=[0-9a-f]{64}' "$GATES/tools005-run08-serving.txt" 2>/dev/null | head -1 | cut -d= -f2)"
  echo "merge4_build_leg_sha256=$(grep -oE '[0-9a-f]{64}\s+\*?dist/web/src/main\.bundle\.js' "$GATES/tools005-merge4-client-legs.txt" 2>/dev/null | tail -1 | cut -c1-64)"
  echo "bundle_on_disk_sha256=$(sha256sum apps/web/dist/web/src/main.bundle.js 2>/dev/null | cut -d' ' -f1)"
  node "$BUNDLE/tools/tools005-carry-proof.mjs" "$SUITE_HEAD" HEAD "$GATES/tools005-closeout-carry.txt"
  echo "carry_exit=$?"
  echo "finished=$(date -u +%FT%TZ)"
} > "$OUT" 2>&1
RC=$?
echo "leg_exit=$RC" >> "$OUT"
: > "$DONE"
node "$BUNDLE/tools/tools005-merge3-bind.mjs" tools005-closeout-checks.txt >> "$OUT" 2>&1
echo "CLOSEOUT_CHECKS_EXIT=$RC"
tail -16 "$OUT"
