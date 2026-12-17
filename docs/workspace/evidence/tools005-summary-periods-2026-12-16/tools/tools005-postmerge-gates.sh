#!/usr/bin/env bash
# Post-merge gates for TOOLS-005, run sequentially on the combined tree (this host has one writable
# RAM window: two gates armed at once manufacture fake reds). Every leg prints its own exit code and
# nothing is piped through tail, which would mask a red.
set -u
ROOT="C:/Users/SAAM FF/Documents/GitHub/cubi-util002c"
GATES="$ROOT/docs/workspace/evidence/tools005-summary-periods-2026-12-16/gates"
PRECOMMIT="${PRECOMMIT:-3dcb90a7d}"
MAINBASE="${MAINBASE:-bb9cb68639bc0765164e6afe859fb5797946dd8e}"

# ---- leg set 1: generated-artifact drift ------------------------------------
OUT="$GATES/tools005-postmerge-checks.txt"
: > "$OUT"
{
  echo "=== generated artifacts on the combined tree ==="
  cd "$ROOT" || exit 70
  node docs/qa/tools/v26-help-parity-audit/scan-shortcut-catalogue.mjs --check
  echo "SHORTCUT_CHECK_EXIT=$?"
  node docs/qa/tools/v26-help-parity-audit/build-toolbar-parity.mjs --check
  echo "TOOLBAR_CHECK_EXIT=$?"
  node docs/qa/tools/v26-help-parity-audit/build-help-coverage-matrix.mjs --check
  echo "MATRIX_CHECK_EXIT=$?"
} >> "$OUT" 2>&1
echo "checks_done=$?" >> "$OUT"

# ---- leg set 2: compile() sweep over every python file the merge touches ----
OUT="$GATES/tools005-postmerge-compile-sweep.txt"
: > "$OUT"
cd "$ROOT" || exit 70
git diff --name-only "$PRECOMMIT" HEAD -- '*.py' > e2e-tmp/merged-py-files.txt
git diff --name-only "$MAINBASE" origin/main -- '*.py' >> e2e-tmp/merged-py-files.txt
sort -u e2e-tmp/merged-py-files.txt -o e2e-tmp/merged-py-files.txt
{
  echo "=== python files swept: $(wc -l < e2e-tmp/merged-py-files.txt) ==="
  PYTHONPATH=src py -3 - <<'PYEOF'
from pathlib import Path
import sys

names = [l.strip() for l in Path("e2e-tmp/merged-py-files.txt").read_text(encoding="utf-8").splitlines() if l.strip()]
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
} >> "$OUT" 2>&1
echo "sweep_done=$?" >> "$OUT"

# ---- leg set 3: client legs --------------------------------------------------
"$ROOT"/e2e-tmp/tools005-client-legs.sh
cp "$GATES/tools005-client-legs.txt" "$GATES/tools005-postmerge-client-legs.txt"
rm -f "$GATES/tools005-client-legs.done"

# ---- leg set 4: targeted python legs ----------------------------------------
OUT="$GATES/tools005-postmerge-python.txt"
: > "$OUT"
{
  echo "=== leg A: postgres register, live DSN (18 tests, zero skips = live rows executed) ==="
  cd "$ROOT" || exit 70
  export PYTHONPATH=src
  CONSTRUCTION_PM_POSTGRES_DSN="postgresql://cubi_e2e_test@127.0.0.1:5433/cubi_e2e_test" \
    py -3 -m pytest -q -rs tests/test_summarize_postgres.py
  echo "PG_EXIT=$?"
  echo "=== leg B: summarize families on the combined tree (postgres file excluded, so A+B are disjoint) ==="
  py -3 -m pytest -q -rs tests/test_summarize.py tests/test_summarize_spreads.py \
    tests/test_summarize_periods_v26.py tests/test_migrations_summary_register.py \
    tests/test_admin_general_options_v26.py
  echo "TARGETED_EXIT=$?"
  echo "=== leg C: control - the same postgres file with no DSN must skip, not pass ==="
  py -3 -m pytest -q -rs tests/test_summarize_postgres.py
  echo "NODSN_EXIT=$?"
} >> "$OUT" 2>&1
echo "python_done=$?" >> "$OUT"
echo done > "$GATES/tools005-postmerge-python.done"
