#!/usr/bin/env bash
# The step-54 live migration leg. The families leg skips exactly one test for want of a DSN
# (tests/test_migrations_summary_register.py:229), and that test is the live proof that a deployment
# whose ledger stops at step 53 starts answering a summarize run after step 54. Run it with the
# throw-away cluster on 127.0.0.1:5433 and -rs so "0 skipped" is the assertion that the rows executed.
set -u
cd "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c" || exit 70
OUT="docs/workspace/evidence/tools005-summary-periods-2026-12-16/gates/tools005-postmerge-step54-live.txt"
: > "$OUT"
{
  echo "=== step-54 live: migrations + register against the throw-away cluster ==="
  export PYTHONPATH=src
  CONSTRUCTION_PM_POSTGRES_DSN="postgresql://cubi_e2e_test@127.0.0.1:5433/cubi_e2e_test" \
    py -3 -m pytest -q -rs tests/test_migrations_summary_register.py
  echo "STEP54_EXIT=$?"
} >> "$OUT" 2>&1
echo "step54_done=$?" >> "$OUT"
echo done > "docs/workspace/evidence/tools005-summary-periods-2026-12-16/gates/tools005-postmerge-step54-live.done"
