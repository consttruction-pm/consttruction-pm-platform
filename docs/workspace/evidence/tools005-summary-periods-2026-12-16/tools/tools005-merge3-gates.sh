#!/usr/bin/env bash
# Gates for the third main merge (ADM-005 Exception Site List + identify_project_risks), measured on the
# combined tree b902e66d1. Sequential: this host has one usable RAM window and two gates armed at once
# manufacture reds that belong to neither side. Nothing is piped through tail, which would mask a red.
#
# The 866-second no-DSN summarize/step-registry leg of merge 2 is deliberately not repeated here: main's
# three commits touch none of those files, and the full partitioned suite running on this same head
# contains every one of them (chunk ids and tallies recorded in suite/). What is measured here instead is
# the fast feedback the merge could actually break: generated artifacts, the compile sweep over both sides,
# the client bundle and suite, the live-DSN postgres legs, and main's own new python files.
set -u
ROOT="C:/Users/SAAM FF/Documents/GitHub/cubi-util002c"
BUNDLE="$ROOT/docs/workspace/evidence/tools005-summary-periods-2026-12-16"
GATES="$BUNDLE/gates"
PRECOMMIT="faf83708d"
MAIN_OLD="2491fb788"
MAIN_NEW="72547d648"
DSN="postgresql://cubi_e2e_test@127.0.0.1:5433/cubi_e2e_test"
cd "$ROOT" || exit 70
export PYTHONPATH=src

# ---- leg 1: generated-artifact drift -----------------------------------------
OUT="$GATES/tools005-merge3-checks.txt"
{
  echo "=== merge 3 (main $MAIN_NEW) generated artifacts, head $(git rev-parse --short HEAD) ==="
  node docs/qa/tools/v26-help-parity-audit/scan-shortcut-catalogue.mjs --check
  echo "SHORTCUT_CHECK_EXIT=$?"
  node docs/qa/tools/v26-help-parity-audit/build-toolbar-parity.mjs --check
  echo "TOOLBAR_CHECK_EXIT=$?"
  node docs/qa/tools/v26-help-parity-audit/build-help-coverage-matrix.mjs --check
  echo "MATRIX_CHECK_EXIT=$?"
} > "$OUT" 2>&1
echo "checks_exit=$?" >> "$OUT"

# ---- leg 2: compile() sweep over every python file either side of merge 3 touches ----
git diff --name-only "$MAIN_OLD" "$PRECOMMIT" -- '*.py' > "$ROOT/e2e-tmp/merge3-py-side.txt"
git diff --name-only "$MAIN_OLD" "$MAIN_NEW" -- '*.py' >> "$ROOT/e2e-tmp/merge3-py-side.txt"
sort -u "$ROOT/e2e-tmp/merge3-py-side.txt" -o "$ROOT/e2e-tmp/merge3-py-files.txt"
OUT="$GATES/tools005-merge3-compile-sweep.txt"
{
  echo "=== python files swept: $(wc -l < "$ROOT/e2e-tmp/merge3-py-files.txt") ==="
  PYTHONPATH=src py -3 - <<'PYEOF'
from pathlib import Path
import sys

names = [l.strip() for l in Path("e2e-tmp/merge3-py-files.txt").read_text(encoding="utf-8").splitlines() if l.strip()]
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

# ---- RAM gate before the client legs -----------------------------------------
# Legs 1 and 2 are light and run immediately. The client suite and the postgres legs need the single
# usable memory window, so the script waits for another line's pytest to leave rather than arming beside
# it; every reading is logged so a stall is attributable to the host and not to the code.
WAIT="$GATES/tools005-merge3-wait.txt"
: > "$WAIT"
for i in $(seq 1 90); do
  N=$(powershell -NoProfile -ExecutionPolicy Bypass -File "$ROOT/e2e-tmp/foreign-pytest-count.ps1" 2>/dev/null | tr -d '[:space:]')
  FREE=$(powershell -NoProfile -Command 'gwmi Win32_OperatingSystem | Select-Object -ExpandProperty FreePhysicalMemory' 2>/dev/null | tr -d '[:space:]')
  FREE_MB=$((${FREE:-0} / 1024))
  echo "$(date -u +%H:%M:%SZ) round=$i foreign_pytest=${N:-?} free_mb=$FREE_MB" >> "$WAIT"
  if [ "${N:-1}" = "0" ] && [ "$FREE_MB" -ge 1800 ]; then
    echo "GATE_MET round=$i free_mb=$FREE_MB" >> "$WAIT"
    break
  fi
  sleep 20
done
grep -q GATE_MET "$WAIT" || echo "GATE_NOT_MET after 90 rounds; continuing with the measured state" >> "$WAIT"

# ---- leg 3+4: client legs and the client test suite ---------------------------
LEGOUT="$GATES/tools005-merge3-client-legs.txt" "$ROOT/e2e-tmp/tools005-client-legs.sh"
LEGOUT="$GATES/tools005-merge3-client-tests.txt" "$ROOT/e2e-tmp/tools005-postmerge-client-tests.sh"

# ---- leg 5: live-DSN postgres legs plus main's own new python files -----------
OUT="$GATES/tools005-merge3-python.txt"
{
  echo "=== leg A: live DSN - this unit's postgres register + migration witness, and main's ADM-005 store ==="
  CONSTRUCTION_PM_POSTGRES_DSN="$DSN" P6_TEST_POSTGRES_DSN="$DSN" \
    py -3 -m pytest -q -rs tests/test_summarize_postgres.py tests/test_migrations_summary_register.py \
      tests/test_adm005_exception_sites_v26.py
  echo "PG_EXIT=$?"
  echo "=== leg B: the step registry this unit renumbered, and the two files main's risk tool touches ==="
  py -3 -m pytest -q -rs $(grep -rl "PRODUCTION_STEPS" tests --include='*.py' | tr '\n' ' ') \
    tests/test_ai_action_risk_tools.py
  echo "REGISTRY_EXIT=$?"
  echo "=== leg C: control - leg A's files with no DSN must skip, not pass ==="
  py -3 -m pytest -q -rs tests/test_summarize_postgres.py tests/test_migrations_summary_register.py
  echo "NODSN_EXIT=$?"
} > "$OUT" 2>&1
echo "python_exit=$?" >> "$OUT"
echo done > "$OUT.done"
echo "MERGE3_GATE_LEGS_DONE"
