#!/usr/bin/env bash
# TOOLS-005 targeted python legs, including the live Postgres half against the local throw-away
# cluster on 127.0.0.1:5433 (trust auth on loopback, own schema per run, dropped afterwards).
# Leg C is the control that makes leg A's green meaningful: the same file with no DSN must SKIP, so a
# zero-skip count in leg A proves the live rows were executed rather than silently passed.
set -u
cd "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c" || exit 70
OUT="docs/workspace/evidence/tools005-summary-periods-2026-12-16/gates/tools005-python-targeted.txt"
: > "$OUT"
export PYTHONPATH=src
{
  echo "=== module origin (PYTHONPATH proof) ==="
  py -3 -c "import importlib.util; print(importlib.util.find_spec('construction_pm.summarize_postgres').origin)"
  echo
  echo "=== leg A: postgres register, live DSN ==="
  CONSTRUCTION_PM_POSTGRES_DSN="postgresql://cubi_e2e_test@127.0.0.1:5433/cubi_e2e_test" \
    py -3 -m pytest -q -rs tests/test_summarize_postgres.py
  echo "PG_EXIT=$?"
  echo
  echo "=== leg B: summarize families (engine, sqlite register, spreads, migration, admin options) ==="
  py -3 -m pytest -q tests/test_summarize.py tests/test_summarize_spreads.py \
    tests/test_summarize_periods_v26.py tests/test_migrations_summary_register.py \
    tests/test_admin_general_options_v26.py
  echo "TARGETED_EXIT=$?"
  echo
  echo "=== leg C: control - same file with no DSN must skip, not pass ==="
  py -3 -m pytest -q -rs tests/test_summarize_postgres.py 2>&1 | tail -8
  echo "NODSN_EXIT=$?"
} >> "$OUT" 2>&1
echo "py_legs_done=$?" >> "$OUT"
echo done > "docs/workspace/evidence/tools005-summary-periods-2026-12-16/gates/tools005-python-targeted.done"
