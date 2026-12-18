#!/usr/bin/env bash
# Leg C of tools005-merge4-python.sh, re-run on its own. The first attempt was cut short when the tool that
# launched it hit a 25-minute limit between leg B and this echo, so the transcript stopped after the compileall
# banner with no COMPILE_EXIT — an instrument death, not a test result. The truncated file is archived as
# tools005-merge4-compile-sweep.truncated-by-tool-timeout.txt; legs A and B of that run are complete and were
# not re-run.
set -u
ROOT="C:/Users/SAAM FF/Documents/GitHub/cubi-util002c"
BUNDLE="$ROOT/docs/workspace/evidence/tools005-summary-periods-2026-12-16"
CO="$BUNDLE/gates/tools005-merge4-compile-sweep.txt"
cd "$ROOT" || exit 70
{
  echo "head=$(git rev-parse HEAD)"
  echo "tree=$(git rev-parse HEAD^{tree})"
  echo "retried_at=$(date -u +%FT%TZ) reason=driver killed between leg B and leg C"
  echo "=== compileall src tests ==="
  py -3 -m compileall -q src tests
  echo "COMPILE_EXIT=$?"
  echo "=== py_files=$(find src tests -name '*.py' | wc -l) ==="
} > "$CO" 2>&1
RC=$?
echo "compile_done=$RC" >> "$CO"
: > "$CO.done"
tail -4 "$CO"
