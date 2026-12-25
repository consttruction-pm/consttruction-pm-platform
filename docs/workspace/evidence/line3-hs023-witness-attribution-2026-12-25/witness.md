# HS-023 — witness: a witness is booked to the harness its own name states, never to a shorter name contained in it

Line 3 / Help-and-coverage audit. Date 2026-12-25. Branch `feat/line3-hs023-witness-attribution` (cut from main at
HS-022's landing `424adfa55`), unit commit `d206a2f2f`, witness commit `691566f76` (adds only this document; its
CI cycle certified the unit's own measurements), then a merge of main as it moved (`dc20863bd`: #2824, #2825,
#2827 — no file overlap with this unit's four files, auto-merged) as `6214cd7ec`; the re-run gates below are on
that merged head. The PR's certifying Actions run is recorded in the PR description.

## The defect, measured as mis-books before the fix

`pickReports` in `docs/qa/tools/v26-help-parity-audit/scenario-register-row-sync.mjs` took the **first** harness in
`HARNESS` order that merely *started* a report's basename or *contained* its directory name, and `HARNESS` is the
hand-listed names first and then the tree's names sorted — so list order, not the report's own name, decided
ownership. `HARNESS` measured `named=81 tree=140 union=141` with **six substring-collision pairs**; four of them were
safe only by list order (a hand-list edit or a tree-only addition flips them):

| shorter | longer | who won before the fix |
| --- | --- | --- |
| `thresholds-v26` (named, idx 53) | `monitor-thresholds-v26` (tree, idx 116) | shorter |
| `context-menus-v26` (named, idx 15) | `register-context-menus-v26` (tree, idx 125) | shorter |
| `exchange-v26` (tree) | `remote-exchange-v26` (named) | longer |
| `relationships-v26` (tree) | `activity-relationships-v26` (tree) | longer |
| `resources-v26` (tree) | `level-resources-v26` (named) | longer |
| `suspend-resume-v26` (named) | `activity-suspend-resume-v26` (named) | shorter |

Two of the shorter-wins pairs were driven to real mis-books as **dry runs** against tracked artifacts
(`PROPOSED only`, nothing written):

1. `--artifacts=docs/workspace/evidence/monitor-thresholds-v26-2026-12-16 --only=thresholds-v26` printed
   `ROW thresholds-v26 … scenarios=15+0-15 … source=monitor-thresholds-v26.json` over a register row that reads
   `17+0-17`, followed by `GREEN: every rewritten row traces to an artifact whose gitHead equals the witnessed head`.
2. A copy of `register-context-menus-v26-2026-11-13/contract.json` with its declared counters made truthful
   (`passed 65 → 9`, the only check refusing it today) booked `ROW context-menus-v26 … scenarios=9+0-9` over a row
   reading `95+0-95`.

So the instrument could rewrite a row from a witness that belongs to a different harness and still print `GREEN`.

## The fix

The rule is now: a report belongs to the **longest** harness its file name equals or prefixes with `<h>-`, or the
longest its directory name does (`ownersOf`); where the two disagree the report is **contested** and never booked; the
empty-refusal names the harness that actually owns what is in the directory (`the reports here belong to …`).

Measured on the whole tracked corpus (sweep over all 141 harness names against `docs/workspace/evidence`, one dummy
head, the pre-fix instrument `8b3ecf29e` vs the patched one, `PROPOSED only`, no byte written): the patched instrument
differs from the pre-fix one in **exactly five names** — the two previously silent mis-books now refuse with the owner
named, two bare refusals name their kin, and `thresholds-v26` is scored off its own report. `ROW` count 0 before and
after (one head cannot certify 140 harnesses), so no bookable row is lost. The three rows that book from tracked CI
artifacts (`workspace-responsive-v26`, `activity-network-v26`, `edit-replace-v26`) still book
`APPLIED 1 rows … (no byte change)` onto a temp register.

## Verification

```
node --check docs/qa/tools/v26-help-parity-audit/scenario-register-row-sync.mjs                 OK
CB53_SYNC_CONTROL=1 … --only=workspace-responsive-v26
  CONTROL sibling_collision_layout caught=true contested=1 shortBooked=false
  CONTROL PASS: all 12 planted falsifications were refused                                     (exit 0)
CI=true py -3.13 -X utf8 -m pytest tests/test_witness_attribution.py -q
  5 passed in 27.36s
CI=true py -3.11 -X utf8 -m pytest tests/test_witness_attribution.py -q
  5 passed in 26.26s
CI=true py -3.13 -X utf8 -m pytest tests/test_witness_attribution.py \
    tests/test_e2e_harness_register_census.py tests/test_workspace_responsive_booking.py -q
  46 passed in 41.69s
mis-book re-runs (dry): REFUSE thresholds-v26 … the reports here belong to monitor-thresholds-v26
                        REFUSE context-menus-v26 … the reports here belong to register-context-menus-v26
sweep over all 141 harness names (six concurrent shards over a proven disjoint partition of the names,
                        pre-fix `8b3ecf29e` instrument vs the patched one): differing=5, exactly the five names above
                        (register-context-menus-v26, level-resources-v26, suspend-resume-v26, monitor-thresholds-v26,
                        thresholds-v26); every other shard reports differing=0
tally census on the branch register: rows=139 cells=136 contradictions=18 prose=3 ci=92 (unchanged - this unit books no row;
                        re-measured the same on the merged tree after main moved to dc20863bd)
```

The control's twelfth planted falsification is the sibling-collision layout itself (misfiled report booked for nobody,
correctly-filed twin books its own name); the floor moved 11 → 12 with it, in the sync, the census test and HS-022's
booking-test sentence. Two additional floor-count sites — the census mutant's `expected = 11/10` line and HS-022's
`len(verdicts) == 11` — were missed by the rehearsed patch and were caught by running all three touched test files
together (2 failed on exactly those two asserts); fixed in-place before push, and the 46-passed leg above is the
post-fix run.

One correction the rehearsal forced, recorded because it shapes the rule: the six measured pairs are all **infix**
collisions (`monitor-`, `register-`, `level-`, `activity-`, `remote-` prefix the shorter name), so a layout whose
*directory* is named after the short harness is itself attributable to the short name and the report is **contested**,
not kin-refused; the kin sentence appears only when the directory belongs to the long harness — the tracked-corpus
case both mis-books cite. A second methodological correction: the sweep's name extraction initially read 140 names —
its regex required a `-v26` suffix and dropped the hand-listed `launcher-reference-project` (the 81st named harness);
fixed, and the sweep above covers all 141 names the instrument ships.

## What this does not claim

The sweep stays a measurement, not a pytest leg: the control already holds the behavior the sweep would re-prove. The
two mis-books were dry runs — no register byte was ever changed by the defect, and this unit changes no register row
(the tally census above is unchanged), so no coverage-ledger or pin regeneration rides on it. The 18 remaining tally
contradictions (HS-022's census) and the 3 prose cells are other units' work.
