#!/bin/bash
# ADM-004o landing paperwork: the docs-only gate batch on branch docs/adm-004o-landing-booking.
# Nothing under src/ or apps/ moves in this PR, so the code legs (tsc, node --test) are not re-run; what is
# re-run is every instrument that reads the booked passages, the register and the caches, plus the twelve-file
# pytest set whose guards parse the register's citations.
cd "D:/CUBI/Documents/GitHub/cubi-line1-pub001" || exit 9
T=docs/qa/tools/v26-help-parity-audit
R=docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv
B=docs/workspace/evidence/adm004o-user-prefs-email-wizard-startup-2026-12-25
A=D:/Temp/adm004o/ciart51713107562/apps/web/e2e/artifacts
H=d192c97100d8c478d86e2c6bb1df49bce13593f4
LOG=D:/Temp/adm004o/gates_docs_landing.log
: > $LOG

run() {
  echo "== $* ==" >> $LOG
  "$@" >> $LOG 2>&1
  rc=$?
  echo "EXIT=$rc" >> $LOG
  tail -4 $LOG
  echo "---- EXIT=$rc"
}

run node $T/line5-closure-census.mjs
LINE5_CENSUS_CONTROL=1 run node $T/line5-closure-census.mjs
run node $T/build-help-coverage-matrix.mjs --check
run node $T/register-run-claims.mjs --check
run node $T/register-run-claims.mjs --control
run node $T/build-key-matrix.mjs --check
run node $T/scenario-register-row-sync.mjs --artifacts=$A --register=$R --head=$H --run=51713107562 \
  --only=adm004o-user-prefs-email-wizard-startup-v26
run git status --porcelain -- $R
CB53_SYNC_CONTROL=1 run node $T/scenario-register-row-sync.mjs --artifacts=$A --register=$R --head=$H --run=51713107562 \
  --only=adm004o-user-prefs-email-wizard-startup-v26
run py -3 -u $B/make_bundle.py --check
cd D:/Temp/adm004o || exit 9
run py -3 -u pin_cites.py
run py -3 -u pin_cites.py --selftest
run py -3 -u pin_booked_cites.py
run py -3 -u pin_booked_cites.py --selftest
cd "D:/CUBI/Documents/GitHub/cubi-line1-pub001" || exit 9
run py -m pytest -q tests/test_e2e_harness_register_census.py tests/test_help_coverage_matrix_check.py \
  tests/test_register_evidence_citations.py tests/test_register_run_claim_gate.py \
  tests/test_witness_ci_boot_contract.py tests/test_workspace_responsive_booking.py \
  tests/test_activity_network_booking.py tests/test_activity_relationships_booking.py \
  tests/test_res006_primary_resource_decisions.py tests/test_witness_attribution.py \
  tests/test_monitor_thresholds_booking.py tests/test_mcp_project_context.py
echo "DOCS_GATE_DONE" >> $LOG
