# Acceptance readbacks - round H6

head `98a1efb56e90d6750abadb2429c9d511e66d8033`
assembled by `tools/assistant-readbacks.py 6` from the round's own logs, at 2026-12-17T16:56:36Z

| condition | measured | source |
| --- | --- | --- |
| `npm test` in `apps/web` | 2435 pass / 0 fail of 2435 + 16 pass / 0 fail of 16 + 8 pass / 0 fail of 8 + 18 pass / 0 fail of 18; leg exit 0 | logs/webtest-H6.log |
| four witness legs land | enabled: exit 0, PASS | fallback: exit 0, PASS | plant: exit 1, FAIL | plant-fallback: exit 1, FAIL | logs/assistant-trio-H6-console.log |
| plant coverage, by row | plant: armed=S2-RACE,S1-UNKNOWN,S0-COMPOSED fired=S0-COMPOSED,S1-UNKNOWN,S2-RACE unreached=none coverage=COMPLETE measurement=COMPLETE per_row=S0-COMPOSED:7green+0red,S1-UNKNOWN:3green+0red,S2-RACE:6green+0red ledger_rows=S2-RACE:FAIL,S1-UNKNOWN:FAIL,S0-COMPOSED:FAIL leg=FAIL rows_pass=18 rows_fail=3 | plant-fallback: armed=S5-HEALTH fired=S5-HEALTH unreached=none coverage=COMPLETE measurement=COMPLETE per_row=S5-HEALTH:1green+0red ledger_rows=S5-HEALTH:FAIL leg=FAIL rows_pass=2 rows_fail=1 | verdict-plant-H6 ledgers |
| attribution of every plant-leg red | plant_proof=plant armed=S2-RACE,S1-UNKNOWN,S0-COMPOSED fired=S0-COMPOSED,S1-UNKNOWN,S2-RACE unreached=none rows_measured=3 per_row=[S0-COMPOSED:7green+0red,S1-UNKNOWN:3green+0red,S2-RACE:6green+0red] measurement=COMPLETE ledger_measurement=COMPLETE reds=S0-COMPOSED,S1-UNKNOWN,S2-RACE clean_reds=none attribution=CLEAN | plant_proof=plant-fallback armed=S5-HEALTH fired=S5-HEALTH unreached=none rows_measured=1 per_row=[S5-HEALTH:1green+0red] measurement=COMPLETE ledger_measurement=COMPLETE reds=S5-HEALTH clean_reds=none attribution=CLEAN | logs/assistant-trio-H6-console.log |
| contract mutants fire | 18 pass / 0 fail of 18; 6/6 plant-control tests present: a plant armed without a pending slot is refused; a plant measures a red condition instead of claiming one; the driver defers every forced red to the end of its own row; a plant-leg red is only a finding when the clean leg cannot explain it; coverage of a deferred plant counts rows, not measurement records; the leg readback shares these rules instead of restating them | logs/witness-contract-H6.log |
| readback negative controls | rc=0 | PLANT_MEASUREMENT_REFUSED plant: S1-UNKNOWN | PLANT_READBACK_DISAGREEMENT plant: ledger=COMPLETE recomputed=INCOMPLETE | rc=1 | PLANT_ATTRIBUTION_REFUSED plant: S2-PROPOSALS | rc=1 | rc=0 | logs/plant-readback-control-H6.log |
| red_rows reconciles clean vs planted | plant vs enabled: reds=['S0-COMPOSED', 'S1-UNKNOWN', 'S2-RACE'] clean_reds=none only_in_plant=['S0-COMPOSED', 'S1-UNKNOWN', 'S2-RACE'] unexplained=[] | plant-fallback vs fallback: reds=['S5-HEALTH'] clean_reds=none only_in_plant=['S5-HEALTH'] unexplained=[] | verdict-*.json H6 |

missing_instruments=0
