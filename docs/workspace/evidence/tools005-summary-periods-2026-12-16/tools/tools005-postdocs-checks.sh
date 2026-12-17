#!/usr/bin/env bash
# The post-commit artifact leg promised by the superseded-note appended to tools005-merge3-checks.txt.
#
# An accidental second invocation of the merge-3 driver truncated that leg's transcript and its 09:01Z
# attribution block at ~09:19:57Z, while the working copy carried this unit's uncommitted documentation
# delta. This leg closes the promise on the committed head: it re-measures the generated-artifact checks,
# re-reads every citation from the tree, and proves that the documentation commit changed no client byte,
# which is what keeps witness run 07 (bundle b1322c8b on b902e66d1) valid for the head this PR lands.
set -u
ROOT="C:/Users/SAAM FF/Documents/GitHub/cubi-util002c"
BUNDLE="$ROOT/docs/workspace/evidence/tools005-summary-periods-2026-12-16"
GATES="$BUNDLE/gates"
RUN07_HEAD="b902e66d14c05b04d463719273254cbc3e528a83"
cd "$ROOT" || exit 70
OUT="$GATES/tools005-postdocs-checks.txt"
DONE="$OUT.done"

{
  echo "=== post-docs artifact leg, head $(git rev-parse HEAD) tree $(git rev-parse HEAD^{tree}) ==="
  echo "started=$(date -u +%Y-%m-%dT%H:%M:%S.%3NZ)"
  echo "why=the merge3 checks/compile transcripts lost their 09:01Z binding to an accidental driver re-run"
  echo "     (see the superseded block in tools005-merge3-checks.txt); this leg measures the committed tree."
  echo ""
  echo "--- generated artifacts (read the shell sources, and now the edited matrix rows) ---"
  node docs/qa/tools/v26-help-parity-audit/scan-shortcut-catalogue.mjs --check
  echo "SHORTCUT_CHECK_EXIT=$?"
  node docs/qa/tools/v26-help-parity-audit/build-toolbar-parity.mjs --check
  echo "TOOLBAR_CHECK_EXIT=$?"
  node docs/qa/tools/v26-help-parity-audit/build-help-coverage-matrix.mjs --check
  echo "MATRIX_CHECK_EXIT=$?"
  echo ""
  echo "--- citations in this unit's docs re-read from the checked-out tree ---"
  node "$BUNDLE/tools/tools005-citations-verify.mjs"
  echo "CITATIONS_EXIT=$?"
  echo ""
  echo "--- the documentation delta changes no client or server byte, so run 07 still binds the landing head ---"
  echo "code_paths_changed_since_run07_head=$(git diff --name-only "$RUN07_HEAD" HEAD -- apps src tests tools package.json tsconfig.json | wc -l)"
  echo "apps_web_tree_run07=$(git rev-parse "$RUN07_HEAD":apps/web)"
  echo "apps_web_tree_head=$(git rev-parse HEAD:apps/web)"
  echo "styles_disk_sha256=$(powershell -NoProfile -Command "(Get-FileHash -Algorithm SHA256 'apps/web/styles.css').Hash.ToLower()" | tr -d '\r')"
  echo "styles_citation_run07=c488e6672196f17d607e4bb3bd9a3ab2ac87505d4903f66ce903059750b31dc0"
  echo "dist_bundle_exists_on_disk=$(powershell -NoProfile -Command "if (Test-Path 'dist/web/src/main.bundle.js') { (Get-Item 'dist/web/src/main.bundle.js').Length } else { 'absent' }" | tr -d '\r')"
  echo "dist_bundle_sha256=$(powershell -NoProfile -Command "(Get-FileHash -Algorithm SHA256 'dist/web/src/main.bundle.js').Hash.ToLower()" | tr -d '\r')"
  echo "dist_bundle_run07_served=b1322c8b5c7031efb622c5b61d9f56a2e282fe80f6e934edea3276baf1e8ee3c"
  echo ""
  echo "--- attribution ---"
  echo "tracked_diff_files=$(git diff --name-only | wc -l)"
  echo "tracked_staged_files=$(git diff --cached --name-only | wc -l)"
  echo "untracked_outside_e2e_tmp=$(git ls-files --others --exclude-standard | grep -vc '^e2e-tmp/')"
  echo "finished=$(date -u +%Y-%m-%dT%H:%M:%S.%3NZ)"
} > "$OUT" 2>&1
RC=$?
echo "leg_exit=$RC" >> "$OUT"
: > "$DONE"
node "$BUNDLE/tools/tools005-merge3-bind.mjs" tools005-postdocs-checks.txt
echo "POSTDOCS_EXIT=$RC"
