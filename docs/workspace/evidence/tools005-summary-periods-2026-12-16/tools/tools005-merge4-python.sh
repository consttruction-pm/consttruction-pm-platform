#!/usr/bin/env bash
# Python legs on the merge-4 tree. Leg A runs against the throw-away cluster on 127.0.0.1:5433 with -rs, so
# "0 skipped" is the assertion that the live migration witnesses actually executed: a deployment whose ledger
# stops at step 55 must reach 56 through the real Postgres register, and the summarization-periods cell must
# arrive on a database that predates it. Leg B is the control: the same command with no DSN, which has to
# skip rather than silently pass, proving the live coverage is isolation-honest. Leg C is the compile sweep
# over src and tests, which is the cheap whole-tree syntax gate merge 2 and merge 3 also recorded.
set -u
ROOT="C:/Users/SAAM FF/Documents/GitHub/cubi-util002c"
BUNDLE="$ROOT/docs/workspace/evidence/tools005-summary-periods-2026-12-16"
OUT="$BUNDLE/gates/tools005-merge4-python.txt"
CO="$BUNDLE/gates/tools005-merge4-compile-sweep.txt"
cd "$ROOT" || exit 70
: > "$OUT"
FILES="tests/test_migrations_summary_register.py tests/test_summarize_postgres.py tests/test_postgres_administration_store.py tests/test_admin_general_options_v26.py tests/test_summarize_periods_v26.py"
{
  echo "head=$(git rev-parse HEAD)"
  echo "tree=$(git rev-parse HEAD^{tree})"
  echo "main_tip=$(git rev-parse --short origin/main)"
  echo "=== leg A: live DSN ($(date -u +%FT%TZ)) ==="
  export PYTHONPATH=src
  CONSTRUCTION_PM_POSTGRES_DSN="postgresql://cubi_e2e_test@127.0.0.1:5433/cubi_e2e_test" \
    py -3 -m pytest -q -rs $FILES
  echo "LEG_A_EXIT=$?"
  echo "=== leg B: no DSN control ($(date -u +%FT%TZ)) ==="
  env -u CONSTRUCTION_PM_POSTGRES_DSN -u CUBI_TEST_DSN PYTHONPATH=src py -3 -m pytest -q -rs $FILES 2>&1 | tail -25
  echo "LEG_B_EXIT=$?"
} >> "$OUT" 2>&1
{
  echo "head=$(git rev-parse HEAD)"
  echo "=== compileall src tests ==="
  py -3 -m compileall -q src tests
  echo "COMPILE_EXIT=$?"
  echo "=== py_files=$(find src tests -name '*.py' | wc -l) ==="
} > "$CO" 2>&1
echo "python_done=$?" >> "$OUT"
echo done > "$BUNDLE/gates/tools005-merge4-python.done"
echo "compile_done=$?" >> "$CO"
echo done > "$BUNDLE/gates/tools005-merge4-compile-sweep.done"
grep -E "passed|skipped|failed|LEG_|COMPILE_EXIT|py_files" "$OUT" "$CO" | tail -12
