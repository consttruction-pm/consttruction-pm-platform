#!/bin/bash
# ADM-004o: every booking gate re-read on the NINTH merged tree (head 3f2b08212, main a377b993a inside).
# Nothing is carried over from 124286a6a: main's #2834 moved the ledger (monitor-thresholds-v26), the census tool,
# the row-sync rule (HS-024's scopeHeld) and both caches, so each instrument answers for this tree.
# Sequential by design - 2C/4T host, and a sibling line is running its own legs.
cd "D:/CUBI/Documents/GitHub/cubi-line1-pub001" || exit 9
T=docs/qa/tools/v26-help-parity-audit
R=docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv
A=D:/Temp/adm004o/ciart51713107562/apps/web/e2e/artifacts
H=d192c97100d8c478d86e2c6bb1df49bce13593f4

run() {
  echo "== $* =="
  "$@" > D:/Temp/adm004o/batch7_last.txt 2>&1
  rc=$?
  tail -10 D:/Temp/adm004o/batch7_last.txt
  echo "EXIT=$rc"
}

run node $T/line5-closure-census.mjs
LINE5_CENSUS_CONTROL=1 run node $T/line5-closure-census.mjs
run node $T/build-help-coverage-matrix.mjs --check
run node $T/register-run-claims.mjs --check
run node $T/register-run-claims.mjs --control
run node $T/build-key-matrix.mjs --check
# HS-024's rule is the reason this leg is not a formality: a PARTIAL row whose cause opens with `PRODUCT:` is
# held, and ADM-004o's cause is `unknown (fixed)`, so it must still score VERIFIED 6+0-6 over run 51713107562.
run node $T/scenario-register-row-sync.mjs --artifacts=$A --register=$R --head=$H --run=51713107562 \
  --only=adm004o-user-prefs-email-wizard-startup-v26
run git status --porcelain -- $R
CB53_SYNC_CONTROL=1 run node $T/scenario-register-row-sync.mjs --artifacts=$A --register=$R --head=$H --run=51713107562 \
  --only=adm004o-user-prefs-email-wizard-startup-v26
run node --test apps/web/e2e/harness-selectors.test.mjs
run node --test apps/web/e2e/witness-boot.test.mjs
run node --test apps/web/identity-source.test.mjs
run node apps/web/node_modules/typescript/bin/tsc --noEmit -p apps/web
echo "BATCH7_NODE_DONE"
cd D:/Temp/adm004o || exit 9
run py -3 -u pin_cites.py
run py -3 -u pin_cites.py --selftest
run py -3 -u pin_booked_cites.py
run py -3 -u pin_booked_cites.py --selftest
cd "D:/CUBI/Documents/GitHub/cubi-line1-pub001" || exit 9
# The twelve: this unit's ten booking/guard files, plus the two test files #2834 and #2826 brought into the
# collection this head has to be green over.
run py -m pytest -q tests/test_e2e_harness_register_census.py tests/test_help_coverage_matrix_check.py \
  tests/test_register_evidence_citations.py tests/test_register_run_claim_gate.py \
  tests/test_witness_ci_boot_contract.py tests/test_workspace_responsive_booking.py \
  tests/test_activity_network_booking.py tests/test_activity_relationships_booking.py \
  tests/test_res006_primary_resource_decisions.py tests/test_witness_attribution.py \
  tests/test_monitor_thresholds_booking.py tests/test_mcp_project_context.py
echo "BATCH7_DONE"
