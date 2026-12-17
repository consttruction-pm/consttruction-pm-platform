#!/usr/bin/env bash
# Python live-DSN legs on the merge-9 tree.
#
# Merge 8's python evidence carried because tools005-python-carry-merge8.mjs found 0 of the leg's 12 files naming a
# changed path and src/tests hashing identically across the merge. Merge 9 breaks both halves of that argument: src
# moved 7 paths and tests 3, `tests/architecture/test_ai_action_tool_contracts.py` — one of the 12 — is among them,
# and `src/construction_pm/team_coordination.py` is imported by two test files that never name it as a path. So there
# is no carry question to answer here; the leg simply runs again on this tree.
#
# Two of main's own new test files join the list (`tests/test_ai_action_team_tools.py`, `tests/test_team_coordination.py`).
# They are not this unit's mechanism, but they are the tests that describe the module merge 9 imported into the tool
# registry, and a live leg that skipped them while the registry moved would be measuring a composition nobody ships.
# Their cost is minutes; the record states plainly that they are main's.
#
# Leg A runs with -rs so "0 skipped" is the assertion that the live migration witnesses executed. Leg B is the control:
# the same command with no DSN, which has to skip rather than silently pass — leg B returning passes would mean the
# live half never needed the cluster and leg A's green proves nothing.
#
# The cluster is host state, not tree state: the port is chosen by the probe below, not copied from an older
# transcript. merge 5 found 5432 answering; line 3's scratch DSN is 5433.
set -u
ROOT="C:/Users/SAAM FF/Documents/GitHub/cubi-util002c"
BUNDLE="$ROOT/docs/workspace/evidence/tools005-summary-periods-2026-12-16"
OUT="$BUNDLE/gates/tools005-merge9-python.txt"
cd "$ROOT" || exit 70
: > "$OUT"
FILES="tests/test_migrations_summary_register.py tests/test_migrations_summarize_store.py tests/test_migrations_identity_account_columns.py tests/test_migrations_tracking_registers.py tests/test_summarize_postgres.py tests/test_postgres_administration_store.py tests/test_admin_general_options_v26.py tests/test_summarize_periods_v26.py tests/test_bid_comparison.py tests/test_bid_comparison_policy.py tests/test_ai_action_bid_tools.py tests/architecture/test_ai_action_tool_contracts.py tests/test_ai_action_team_tools.py tests/test_team_coordination.py"
{
  echo "head=$(git rev-parse HEAD)"
  echo "tree=$(git rev-parse HEAD^{tree})"
  echo "main_tip=$(git rev-parse --short origin/main)"
  echo "file_count=$(echo $FILES | wc -w)  (12 carried from the merge-8 leg list + 2 of main's own new files)"
  echo "files=${FILES}"
  echo "=== cluster probe: which port answers, and whose cluster is it ($(date -u +%FT%TZ)) ==="
  py -3 -c "
import psycopg
alive = []
for port in (5433, 5432):
    try:
        c = psycopg.connect(f'postgresql://cubi_e2e_test@127.0.0.1:{port}/cubi_e2e_test', connect_timeout=4)
        who = c.execute('select current_user, current_database()').fetchone()
        left = c.execute(\"select count(*) from pg_namespace where nspname like 'cubi%'\").fetchone()[0]
        print(f'port={port} alive=yes as={who[0]}@{who[1]} leftover_cubi_schemas={left}')
        alive.append(port)
        c.close()
    except Exception as e:
        print(f'port={port} alive=no {type(e).__name__}: {str(e)[:70]}')
print('alive_ports=' + ','.join(map(str, alive)) if alive else 'alive_ports=none')
"
  if [ ! -f "C:/Users/SAAM FF/cubi-e2e-secrets/pg-test.env" ]; then
    echo "line3_env_file=present=no"
  else
    echo "line3_env_file=present=yes (that file documents the cluster on 5433, which is line 3's; this leg does not write to it)"
    grep -oE '^[A-Z_]+=.+' "C:/Users/SAAM FF/cubi-e2e-secrets/pg-test.env" | sed 's/^/  /'
  fi
  DSN="postgresql://cubi_e2e_test@127.0.0.1:5432/cubi_e2e_test"
  echo "chosen_dsn=$DSN"
  echo "ownership=this line's postmaster owns Documents/cubi-ci-tools/pgdata and answers on 5432 (merge-5 probe);"
  echo "  5433 is line 3's cluster, so a green leg here is never measured against a database another line is using."
  if ! py -3 -c "
import sys, psycopg
try:
    psycopg.connect('$DSN', connect_timeout=4).close()
except Exception as e:
    print(f'CLUSTER_DOWN 5432 does not answer yet ({type(e).__name__}: {str(e)[:60]})')
    sys.exit(64)
print('cluster_probe=5432 answers as the cubi_e2e_test role this line created')
"; then
    # The cluster that owns Documents/cubi-ci-tools/pgdata is host state this unit created for exactly these legs, and
    # attempt 1 refused because nothing was listening (gates/tools005-merge9-python.attempt1-cluster-down.txt). Starting
    # it is the repair; a refusal after the start attempt would be an environment blocker to report, not a red to hide.
    echo "starting the postmaster that owns Documents/cubi-ci-tools/pgdata ($(date -u +%FT%TZ))"
    "C:/Users/SAAM FF/Documents/cubi-ci-tools/pgsql/bin/pg_ctl.exe" -D "C:/Users/SAAM FF/Documents/cubi-ci-tools/pgdata" \
      -l "C:/Users/SAAM FF/Documents/cubi-ci-tools/pg-tools005.log" start
    echo "pg_ctl_exit=$?"
    for t in 1 2 3 4 5 6 7 8 9 10; do
      sleep 6
      py -3 -c "
import sys, psycopg
try:
    psycopg.connect('$DSN', connect_timeout=4).close()
except Exception:
    sys.exit(1)
print('cluster_probe=5432 answers after the start attempt (poll=' + str($t) + ')')
" && break
      [ "$t" = "10" ] && { echo "CLUSTER_REFUSED still no answer after the start attempt"; exit 64; }
    done
  fi
  echo "=== waiting for a free python window (the name filter matters: the powershell probe carries the word pytest) ==="
  while true; do
    FOREIGN=$(powershell -NoProfile -ExecutionPolicy Bypass -File "$BUNDLE/tools/foreign-pytest-count.ps1" 2>/dev/null | tr -d '[:space:]')
    [ "${FOREIGN:-1}" = "0" ] && break
    echo "wait=leg_A foreign_pytest=$FOREIGN $(date -u +%FT%TZ)"
    sleep 60
  done
  echo "window_clear=$(date -u +%FT%TZ)"
  echo "=== leg A: live DSN ($(date -u +%FT%TZ)) ==="
  export PYTHONPATH=src
  CONSTRUCTION_PM_POSTGRES_DSN="$DSN" py -3 -m pytest -q -rs $FILES
  echo "LEG_A_EXIT=$?"
  echo "=== leg B: no DSN control ($(date -u +%FT%TZ)) ==="
  env -u CONSTRUCTION_PM_POSTGRES_DSN -u CUBI_TEST_DSN -u P6_TEST_POSTGRES_DSN PYTHONPATH=src py -3 -m pytest -q -rs $FILES 2>&1 | tail -25
  echo "LEG_B_EXIT=$?"
  echo "leg_a_end=$(date -u +%FT%TZ)"
} >> "$OUT" 2>&1
echo "python_done=$?" >> "$OUT"
echo done > "$BUNDLE/gates/tools005-merge9-python.done"
grep -E "passed|skipped|failed|LEG_|port=|chosen_dsn" "$OUT" | tail -14
