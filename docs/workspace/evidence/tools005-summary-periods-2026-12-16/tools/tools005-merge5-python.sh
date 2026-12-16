#!/usr/bin/env bash
# Python legs on the merge-5 tree, against the throw-away cluster this unit created.
#
# Two host facts are recorded here instead of being carried from the merge-4 transcript. First, the cluster
# listens on 127.0.0.1:5432 as of this measurement, not 5433: the postmaster that owns
# Documents/cubi-ci-tools/pgdata was started without a -p override, so it took the default port, and the probe
# below answers as cubi_e2e_test@cubi_e2e_test with zero leftover cubi_* schemas, which is this cluster and not
# somebody else's. Port is host state, not tree state, so the DSN is written from the probe rather than from the
# earlier transcript. Second, tests/test_migrations_summarize_store.py joins the file list: #2481's live
# convergence tests read the registry tail, and merge 5 moved that tail under them.
#
# Leg A runs with -rs so "0 skipped" is the assertion that the live migration witnesses executed: a deployment
# whose ledger stops at step 56 must reach 57 through the real Postgres register, and the summarization-periods
# cell must arrive on a database that predates it. Leg B is the control: the same command with no DSN, which has
# to skip rather than silently pass.
#
# Attempt 1 (archived as tools005-merge5-python.attempt1-live-red.txt) went red once, at
# tests/test_migrations_summarize_store.py:408, on `assert [55, 56, 57] == [55]`: #2481's convergence boot is an
# unbounded apply_migrations(), which meant "only my step is left" while 55 was the end of the ledger and means
# "three steps are left" after merge 5. The leg also reached 85% of leg B before the tool's wall-clock cap stopped
# it, so leg B and the compile sweep have no numbers from that attempt — recorded here rather than hidden.
# Two files join the list for the re-run because they carry the same unbounded-apply shape (main's
# identity-account-columns and tracking-registers live tests) and were edited by the prose pass; nothing had
# exercised them with a DSN on a 57-step registry.
#
# Attempt 2 (archived as tools005-merge5-python.attempt2-stopped-before-commit.txt) was stopped on purpose so the
# repairs were committed before the transcript was stamped. Attempt 3 (archived as
# tools005-merge5-python.attempt3-leg-a-shape-red.txt) went red again in the same test, at line 442, with
# `AttributeError: 'dict' object has no attribute 'version'`: the coexistence continuation this unit added read
# `step.version`, but apply_migrations() reports applied steps as dicts — the file's own lines 393 and 412, both of
# which passed in the same run, say so. That red is this line's own making, not main's and not the environment's.
# It also names the CI reds: .github/workflows/ci.yml exports P6_TEST_POSTGRES_DSN for a live postgres:16 service and
# tests/test_migrations_summarize_store.py:288 aliases it into CONSTRUCTION_PM_POSTGRES_DSN, so the live half runs in
# CI — which is why ConstructionPM CI went red on afae6502f (the [55, 56, 57] != [55] claim) and stayed red on
# 36a26529f (this shape error), while the branch was green on 372080f4f before merge 5.
# leg that matters. Attempt 4 (started 18:47:47Z) finished green on c146e3cba — leg A 181 passed in 877.72s with
# LEG_A_EXIT=0, leg B 174 passed and 7 skipped in 851.73s with LEG_B_EXIT=0 — but it was first mislabelled as cut off
# by the shell's time limit because I sampled it mid-leg A and renamed the file while this script still held it open.
# The leg kept writing into the renamed inode, so the archive looked like a run with no verdict. Attempt 5 (started
# 19:03:34Z) was relaunched on that mistaken belief and stopped mid-leg A once attempt 4's numbers were known; its
# partial file also carries a stray python_done=0 written by attempt 4's ending shell, which opened the output path by
# name after the rename. The full account is gates/tools005-merge5-python.attempt4-renaming-incident.txt, and the
# canonical gates/tools005-merge5-python.txt is a copy of attempt 4 with a PROVENANCE line saying so. Two rules come
# out of it: never rename or edit a log this script is writing to, and read only the LEG_*_EXIT markers as verdicts.
set -u
ROOT="C:/Users/SAAM FF/Documents/GitHub/cubi-util002c"
BUNDLE="$ROOT/docs/workspace/evidence/tools005-summary-periods-2026-12-16"
OUT="$BUNDLE/gates/tools005-merge5-python.txt"
CO="$BUNDLE/gates/tools005-merge5-compile-sweep.txt"
cd "$ROOT" || exit 70
: > "$OUT"
FILES="tests/test_migrations_summary_register.py tests/test_migrations_summarize_store.py tests/test_migrations_identity_account_columns.py tests/test_migrations_tracking_registers.py tests/test_summarize_postgres.py tests/test_postgres_administration_store.py tests/test_admin_general_options_v26.py tests/test_summarize_periods_v26.py"
{
  echo "head=$(git rev-parse HEAD)"
  echo "tree=$(git rev-parse HEAD^{tree})"
  echo "main_tip=$(git rev-parse --short origin/main)"
  echo "files=${FILES}"
  echo "=== cluster probe: which port answers, and whose cluster is it ($(date -u +%FT%TZ)) ==="
  py -3 -c "
import psycopg
for port in (5433, 5432):
    try:
        c = psycopg.connect(f'postgresql://cubi_e2e_test@127.0.0.1:{port}/cubi_e2e_test', connect_timeout=4)
        who = c.execute('select current_user, current_database()').fetchone()
        left = c.execute(\"select count(*) from pg_namespace where nspname like 'cubi%'\").fetchone()[0]
        print(f'port={port} alive=yes as={who[0]}@{who[1]} leftover_cubi_schemas={left}')
        c.close()
    except Exception as e:
        print(f'port={port} alive=no {type(e).__name__}: {str(e)[:70]}')
"
  DSN="postgresql://cubi_e2e_test@127.0.0.1:5432/cubi_e2e_test"
  echo "chosen_dsn=$DSN"
  echo "=== leg A: live DSN ($(date -u +%FT%TZ)) ==="
  export PYTHONPATH=src
  CONSTRUCTION_PM_POSTGRES_DSN="$DSN" py -3 -m pytest -q -rs $FILES
  echo "LEG_A_EXIT=$?"
  echo "=== leg B: no DSN control ($(date -u +%FT%TZ)) ==="
  env -u CONSTRUCTION_PM_POSTGRES_DSN -u CUBI_TEST_DSN -u P6_TEST_POSTGRES_DSN PYTHONPATH=src py -3 -m pytest -q -rs $FILES 2>&1 | tail -25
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
echo done > "$BUNDLE/gates/tools005-merge5-python.done"
echo "compile_done=$?" >> "$CO"
echo done > "$BUNDLE/gates/tools005-merge5-compile-sweep.done"
grep -E "passed|skipped|failed|LEG_|COMPILE_EXIT|py_files|port=|chosen_dsn" "$OUT" "$CO" | tail -14
