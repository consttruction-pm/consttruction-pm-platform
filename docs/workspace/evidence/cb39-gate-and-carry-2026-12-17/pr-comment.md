## CB-39 gate leg: where each number comes from

**Head under review**: `19477d50789055178488e7b3cabb54d4bba79bd9` = the code commits plus `origin/main 70f9004216` merged in (no conflicts, nothing hand-resolved).

The local pytest leg was armed twice through a detached watcher and produced **no verdict**: `cb39-gate-final-ba7632f4c.log` is 0 bytes, no `.done` marker was ever written, and the spawned pid is gone. That is the same failure class CB-37 measured for a long-lived node grandchild of a detached shell (`0xC0000409` about 2.3 s after spawn), so it is an instrument fault and is recorded as `no-verdict` - neither a pass nor a red. The record is parked as `cb39-suite-launched-superseded-no-verdict.json`.

The full-suite gate for this unit is therefore the repository's own CI, on this exact tree:

| leg | source | reading |
| --- | --- | --- |
| `test (3.11)` | run 49932219972 | 9669 passed, 25 skipped, 0 failed in 822.95 s |
| `test (3.12)` | run 49932219972 | 9669 passed, 25 skipped, 0 failed in 721.51 s |
| `test (3.13)` | run 49932219972 | 9669 passed, 25 skipped, 0 failed in 632.86 s |
| `web` | run 49932220093 | 2412 + 16 + 3 = 2431 tests, 2431 pass, 0 fail, 0 skipped |

Those runs executed the PR merge ref `b78b0c69bf` (merge of `19477d507` into `70f900421`), whose tree is `9b5953157edb000bb59e88721dec4645ef26f499` - **identical to the tree of `19477d507` itself**, and identical to what `git merge-tree --write-tree HEAD origin/main` predicted before the merge was made. So the green legs describe this branch's content, not an approximation of it.

Two measurements make substituting CI for a local re-run safe rather than merely convenient:

* `git diff --name-only origin/main...HEAD` lists **12 files, 0 of them `.py`** and none under `src/construction_pm`, so the branch cannot move the python suite; the 25 skips are main's database-backed tests that need a DSN this runner does not provide, and the count is identical on all three legs.
* The browser witness (run 6, 15 scenarios / 15 pass, 18:08:23Z-18:10:29Z, `monitor-thresholds-v26.json` with `gitHead == testedCodeSha == b96c379cb`) is carried by **served-tree identity**, not by assumption: `git rev-parse <head>:apps/web` is `049aa634abb705000f4d4d20a53775eeade8e738` on the witnessed head, on `ba7632f4c` and on `19477d507`. `cb39-carry-proof.mjs` asserts that and its negative control is live: it reports `MOVED` with exit 1 for `3bc8f3ea0` (the parent commit, where the dialog state was never forwarded) and for `origin/main`, where the harness file does not exist. No redundant browser run is paid for on a byte-identical bundle; no assertion was loosened to get here.

Every `file:line` and Help coordinate the register row will recite was re-read from this tree by `cb39-row-cites.mjs`: 15 checks green, 3/3 planted falsifications caught (a token sought 40 lines away, a token from the wrong range, a fabricated basename). The same instrument run against landed main `731b51630` goes **red** with `workspace-monitor-thresholds.ts` unreadable, 127 harness files instead of 128, and 8 dialog families instead of 9 - which is this unit's delta, counted rather than claimed.

For the record, unrelated to this branch: main at `70f900421` is red on `PostgreSQL Integration` (run 49896809450) and `PostgreSQL Sync State Integration` (run 49896809472) before executing a single test, because `docker pull postgres:16` returns `429 Too Many Requests` from `auth.docker.io`. Same infrastructure refusal that delayed this unit's own legs.

Nothing in this PR touches the parity registers, the ledger, or any `VERIFIED` row. `monitor-thresholds-v26` enters the register in the follow-up docs PR as **PARTIAL**, because Help's date window cannot reach the engine (`project_lifecycle_routes.py:6183` passes no date arguments into `threshold_application.py:230`) and layers 2-3 of `cb39-plan.md` are backend work outside line 5's declared scope.
