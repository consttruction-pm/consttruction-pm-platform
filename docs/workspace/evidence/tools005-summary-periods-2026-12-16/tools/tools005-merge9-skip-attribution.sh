#!/usr/bin/env bash
# The -rs re-run that names the skips the static fit could not explain on the merge-9 tree.
#
# The partition runner used -q, so the chunk transcripts carry counts but no reasons. tools/tools005-merge9-skip-fit.py
# derives, from this union and these chunk lists, which chunks do not close at residual zero; only the
# mechanism-carrying files of those chunks are re-run here, because a whole-suite -rs pass would cost another
# hour-scale RAM window for a number that is already green.
#
# The file list is read from suite-merge9/lists/rs-files.txt rather than retyped, so the leg cannot drift from the fit.
set -u
ROOT="C:/Users/SAAM FF/Documents/GitHub/cubi-util002c"
BUNDLE="$ROOT/docs/workspace/evidence/tools005-summary-periods-2026-12-16"
WORK="$BUNDLE/suite-merge9"
OUT="$BUNDLE/gates/tools005-merge9-skip-attribution.txt"
LIST="$WORK/lists/rs-files.txt"
cd "$ROOT" || exit 70
export PYTHONPATH=src
[ -s "$LIST" ] || { echo "LEG_REFUSED $LIST is empty — the fit found no residual mechanism files, so there is nothing to name"; exit 66; }
FILES=$(tr '\n' ' ' < "$LIST")
NF=$(wc -l < "$LIST")

wait_free () {
  while true; do
    foreign=$(powershell -NoProfile -ExecutionPolicy Bypass -File "$BUNDLE/tools/foreign-pytest-count.ps1" 2>/dev/null | tr -d '[:space:]')
    [ "${foreign:-1}" = "0" ] && break
    echo "wait=skip-attribution foreign_pytest=$foreign $(date -u +%FT%TZ)"
    sleep 60
  done
}

{
  echo "=== merge-9 skip attribution leg, head $(git rev-parse HEAD) ==="
  echo "started=$(date -u +%FT%TZ)"
  echo "instrument: tools/tools005-merge9-skip-fit.py (static, no pytest) then this pass"
  echo "command=py -3 -m pytest -q -rs -p no:randomly --tb=line <$NF mechanism-carrying files of the residual chunks>"
  echo "why: the full transcripts ran with -q, so reasons are absent from them; only the unexplained files are re-run."
  echo ""
  echo "mechanism_files=$NF"
  sed 's/^/  /' "$LIST"
  echo ""
  wait_free
  py -3 -m pytest -q -rs -p no:randomly --tb=line $FILES
  echo "SKIP_ATTRIBUTION_EXIT=$?"
  echo "finished=$(date -u +%FT%TZ)"
} > "$OUT" 2>&1
echo "SKIP_LEG_EXIT=$? out=gates/tools005-merge9-skip-attribution.txt"
