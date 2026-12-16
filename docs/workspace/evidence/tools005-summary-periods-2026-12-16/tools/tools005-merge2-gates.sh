#!/usr/bin/env bash
# Gates for the second main merge (TOOLS-003 landing), measured on the combined tree. Sequential: this
# host has one usable RAM window and two gates armed at once manufacture reds that belong to neither side.
# Nothing is piped through tail, which would mask a red.
set -u
ROOT="C:/Users/SAAM FF/Documents/GitHub/cubi-util002c"
BUNDLE="$ROOT/docs/workspace/evidence/tools005-summary-periods-2026-12-16"
GATES="$BUNDLE/gates"
PRECOMMIT="e18930d0f"
MAIN_OLD="fa6d97304"
MAIN_NEW="2491fb788"
DSN="postgresql://cubi_e2e_test@127.0.0.1:5433/cubi_e2e_test"
cd "$ROOT" || exit 70
export PYTHONPATH=src

# ---- leg 1: generated-artifact drift -----------------------------------------
OUT="$GATES/tools005-merge2-checks.txt"
{
  echo "=== merge 2 (main $MAIN_NEW) generated artifacts, head $(git rev-parse --short HEAD) ==="
  node docs/qa/tools/v26-help-parity-audit/scan-shortcut-catalogue.mjs --check
  echo "SHORTCUT_CHECK_EXIT=$?"
  node docs/qa/tools/v26-help-parity-audit/build-toolbar-parity.mjs --check
  echo "TOOLBAR_CHECK_EXIT=$?"
  node docs/qa/tools/v26-help-parity-audit/build-help-coverage-matrix.mjs --check
  echo "MATRIX_CHECK_EXIT=$?"
} > "$OUT" 2>&1
echo "checks_exit=$?" >> "$OUT"

# ---- leg 2: compile() sweep over every python file either side of merge 2 touches ----
git diff --name-only "$MAIN_OLD" "$PRECOMMIT" -- '*.py' > "$ROOT/e2e-tmp/merge2-py-side.txt"
git diff --name-only "$MAIN_OLD" "$MAIN_NEW" -- '*.py' >> "$ROOT/e2e-tmp/merge2-py-side.txt"
sort -u "$ROOT/e2e-tmp/merge2-py-side.txt" -o "$ROOT/e2e-tmp/merge2-py-files.txt"
OUT="$GATES/tools005-merge2-compile-sweep.txt"
{
  echo "=== python files swept: $(wc -l < "$ROOT/e2e-tmp/merge2-py-files.txt") ==="
  PYTHONPATH=src py -3 - <<'PYEOF'
from pathlib import Path
import sys

names = [l.strip() for l in Path("e2e-tmp/merge2-py-files.txt").read_text(encoding="utf-8").splitlines() if l.strip()]
bad = []
for name in names:
    p = Path(name)
    if not p.exists():
        bad.append((name, "missing"))
        continue
    try:
        compile(p.read_text(encoding="utf-8"), name, "exec")
    except SyntaxError as exc:
        bad.append((name, f"{exc.__class__.__name__}: {exc}"))
print(f"swept={len(names)} failures={len(bad)}")
for name, why in bad:
    print(f"FAIL {name}: {why}")
sys.exit(1 if bad else 0)
PYEOF
  echo "COMPILE_SWEEP_EXIT=$?"
} > "$OUT" 2>&1

# ---- leg 3+4: client legs and the client test suite ---------------------------
LEGOUT="$GATES/tools005-merge2-client-legs.txt" "$ROOT/e2e-tmp/tools005-client-legs.sh"
LEGOUT="$GATES/tools005-merge2-client-tests.txt" "$ROOT/e2e-tmp/tools005-postmerge-client-tests.sh"

# ---- leg 5: targeted python legs, disjoint by construction -------------------
OUT="$GATES/tools005-merge2-python.txt"
{
  echo "=== leg A: live DSN - postgres register + both migration witnesses + main's external-application store ==="
  CONSTRUCTION_PM_POSTGRES_DSN="$DSN" P6_TEST_POSTGRES_DSN="$DSN" \
    py -3 -m pytest -q -rs tests/test_summarize_postgres.py tests/test_migrations_summary_register.py \
      tests/test_external_application_persistence.py tests/test_external_application_api.py
  echo "PG_EXIT=$?"
  echo "=== leg B: summarize families + the whole step registry, no DSN (the postgres file is leg A's) ==="
  py -3 -m pytest -q -rs tests/test_summarize.py tests/test_summarize_spreads.py \
    tests/test_summarize_periods_v26.py tests/test_admin_general_options_v26.py \
    $(grep -rl "PRODUCTION_STEPS" tests --include='*.py' | tr '\n' ' ') \
    tests/test_external_application_http_routes.py
  echo "TARGETED_EXIT=$?"
  echo "=== leg C: control - leg A's files with no DSN must skip, not pass ==="
  py -3 -m pytest -q -rs tests/test_summarize_postgres.py tests/test_migrations_summary_register.py
  echo "NODSN_EXIT=$?"
} > "$OUT" 2>&1
echo "python_exit=$?" >> "$OUT"
echo done > "$OUT.done"
echo "MERGE2_GATE_LEGS_DONE"
