# RAM threshold provenance, and the two sensitivity runs behind it

The owner asked which script was allegedly changed from `1.5` to `3.0`, which leg of this mission would use it, whether
any leg actually ran under it, and what can be done about a starved host without touching the browser witness. This file
answers those four questions from the archived logs only. It does not restate a verdict that no log carries, and it keeps
three numbers separate that are easy to collapse into one: free physical RAM, available commit charge, and a floor
belonging to a different unit.

## 1. The only lowered threshold in this bundle is 2.0 -> 1.5, and it gates start time

Three places in this bundle carry a physical-free-RAM floor, all of them the same `NEED_FREE_GB` knob:

- `tools/assistant-suite-chunks.sh:31-33` - `NEED_FREE_GB="${NEED_FREE_GB:-1.5}"`, with the reason in the comment above it:
  "servers from another line now leave ~1.5 GB, and waiting for 2.0 would never grant."
- `tools/assistant-skip-itemize.sh:20` - `NEED_FREE_GB="${NEED_FREE_GB:-1.5}"`.
- `tools/assistant-ram-sensitivity.sh:69` records the whole history inside its own output rather than hiding it:
  `threshold_history predecessor_tools005=none(foreign_pytest_only) this_bundle_first=2.0 this_bundle_armed=1.5`

The edit window is timestamped in the same log, `logs/ram-sensitivity.log:4-6`:

```
armed_2.0_refusals=8 rounds 08:08:03Z..08:12:04Z at free_gb 1.39,1.78,1.81,1.78,1.80,1.85,1.82,1.54 all foreign_pytest=0; no chunk started (suite.log wait= lines)
armed_1.5_grants=collect 1.72..2.09, chunks 1.54..2.13 (lowest chunk-08 at 1.54), all foreign_pytest=0 (suite.log grant= lines)
threshold_edit_mtime=08:12:51Z, between the last armed-2.0 refusal (08:12:04Z) and the restart preamble (08:13:09Z)
```

So `1.5` was reached by lowering `2.0` after eight refusals on a host that other lines keep at ~1.5 GB, not by raising
anything. `assistant-ram-sensitivity.sh:27-30` carries the measurement constants, all unchanged since the run they
describe: `HIGH_GB=2.4`, `LOW_LO=1.45`, `LOW_HI=1.95`, `HOG_MB=900`. None of them is a pass/fail criterion for the test
suite; they decide when a pass is started and which side of the starvation window it was started in.

## 2. No script in this mission was changed to 3.0, and no leg ran under one

`grep -rn "3\.0" docs/workspace/evidence/assistant-native-browser-witness-2026-12-17/tools/` returns nothing. The number
`3.0` exists on this machine in one place, and it is a different measure owned by a different unit:

`docs/workspace/evidence/line3-tools003-external-applications-2026-12-15/tools003-browser-witness.sh:29` -
`MIN_COMMIT="${MIN_COMMIT:-3.0}"`, explained at lines 17-18 as "the available-commit floor (commit limit minus current
charge)", which replaced a `BUSY_NODE==0` exclusion. Commit charge is the Windows page-file headroom, not free physical
RAM; on this host the two differ by an order of magnitude (the instrument's own readout reported `free_phys_gb=2.06`
beside `commit_gb=15.38`). That script's physical floor is `MIN_FREE="${MIN_FREE:-2.6}"` at line 16, and its `STREAK`
and `CEILING` knobs belong to line 3's Chromium leg. No leg of the assistant witness calls that script, and this mission
did not modify it.

The third number the owner named, the `2.66GB` floor, belongs to neither of those files: it is
`FLOOR_GB = 2.66` at `docs/workspace/evidence/line2-sch006-population-browser-2026-12-12/stage-and-serve.py:29`, and it
is untouched here. The instruction to leave `1.5`, `2.2` and `2.4` alone was followed literally - no value in
`assistant-ram-sensitivity.sh`, `assistant-suite-chunks.sh` or `assistant-skip-itemize.sh` was edited in this session,
and `2.2` appears only as a historical escalated-commit figure quoted in `tools/ram-host-readout.ps1:5`.

Reading `2.0 -> 1.5` (this bundle, physical RAM, start gate) and `1.5 -> 3.0` (not present anywhere) as the same edit is
what this document exists to prevent.

## 3. H6 is the run that measured the comparison

`logs/ram-sensitivity.log:37-53`, quoted exactly:

```
grant=high 2.50 at=2026-12-17T18:10:30Z
pass=high free_gb=2.52 foreign_pytest=0 at=2026-12-17T18:10:48Z
pass=high exit=0 duration=63s free_after=2.33 tally: 78 passed, 188 skipped in 59.18s
hog_start alloc_mb=900 free_before=2.32 at=2026-12-17T18:11:59Z
hog_settled free_gb=1.56 pid=13113
pass=low free_gb=1.78 foreign_pytest=0 at=2026-12-17T18:14:18Z
pass=low exit=0 duration=58s free_after=1.30 tally: 78 passed, 188 skipped in 54.86s
hog_exit pid=13113
hog_stopped free_gb=1.99 at=2026-12-17T18:15:26Z
```

Both passes ran the identical 91-file chunk list (`chunk_files=91 (identical list for both passes)`), and the verdict at
line 58 states the comparison and its own limit:

```
RAM_SENS_VERDICT=PASS identical counts (78 passed, 188 skipped, no failures) at free_gb=2.52 and free_gb=1.78; low pass inside the 1.45-1.95 window: yes; durations 63s vs 58s; the lowered threshold gates start time, not results
```

The low pass was produced by this unit's own bounded allocation of 900 MB (`hog_start alloc_mb=900`), not by the sibling
line's processes, and the hog exited before the log ended. Nothing in this run reused an older grant: the earlier
`armed_1.5_grants` lines in section 1 are provenance for the gate, not evidence for the verdict.

## 4. H7 is a separate re-run that refused, recorded rather than overwritten

After the guards changed, the same command was re-armed with `LOGS` pointing at a fresh directory so the H6 record stayed
byte-identical. `logs/h7/ram-sensitivity.log` starts at `2026-12-17T19:31:29Z` on head `98a1efb56…`, waited 40 rounds
inside `free_gb=1.34..2.26`, and ended:

```
  wait_high free_gb=1.76 foreign_pytest=1 round=38
  wait_high free_gb=1.86 foreign_pytest=1 round=39
  wait_high free_gb=1.83 foreign_pytest=1 round=40
RAM_SENS_REFUSED never_reached_high_window
```

`HIGH_GB=2.4` was never satisfied while `foreign_pytest=0`, so no pass ran and there is no H7 verdict - only a refusal.
Four of the 40 rounds saw a foreign pytest; the rest were simply not roomy. That is the instrument behaving correctly on
a busy host, and H7 is filed as a refusal under `logs/h7/` instead of being smoothed into H6 or dropped. The H6 grant
figures stand as the only measured comparison, and the two-guard redesign is proven by the controls below rather than by
a second live run.

## 5. What the instrument got wrong before it got right

The first version recorded each pass with `RAM_SENS_${label}_SUMMARY="$tally"`. Bash expands a word into an assignment
only when the variable name is literal, so that line executed as a command, every `RAM_SENS_*` variable stayed unset, and
the pass-to-pass comparison compared two empty strings and printed `RAM_SENS_VERDICT=PASS`. Two defects followed from
that:

1. A PASS that was structurally incapable of failing. Fixed with `printf -v`, and the fix is only credible because the
   old form is reproduced and condemned: `tools/assistant-ram-controls.sh` control 1 prints
   `control=assignment_form ... old_form_var=UNSET printf_v_var=SET`.
2. A single guard could not be shown to be necessary. The repair is now two guards with disjoint trigger states -
   `counts_missing` (exit 68) when neither summary carries a parseable tally, and `duration_missing` (exit 69) when an
   elapsed time is absent or non-positive. `tools/assistant-ram-sensitivity.sh` counts the first and refuses before it
   can interpolate fabricated zeros; the durations are what a `set -u` abort would never have reported at all, so the
   verdict line interpolates with `:-na` defaults and lets the guards own their states.

Each guard is deleted on its own and condemned by its own mutant, so no control can be refused for an unrelated reason:

```
RAM_CONTROL_VERDICT=PASS unset_refused=68 duration_refused=69 replay_green=0 differ_refused=66 counts_mutant=PASS duration_mutant=PASS
```

The fixtures for those replays are read out of `logs/ram-sensitivity.log` at run time (`tools/assistant-ram-controls.sh:89-100`),
so the controls cannot certify a pair of numbers the instrument never measured. The node-side instrument repeats the same
design for portability, including `counts_guard_mutant_falsely_passes`, `duration_guard_mutant_falsely_passes` and
`both_guards_mutant_falsely_passes`.

## 6. What runs when the host RAM is the constraint

The portable half of this proof does not need the local box at all, and that is the answer to the "non-browser options"
question - nothing here weakens a gate, it moves work to a machine that is not starved:

- `apps/web/e2e/ram-instrument.test.mjs` execs the instrument's own non-vacuity proof from inside `npm test`, which the
  existing `web` job already runs on `ubuntu-latest`. It refuses if any `ASSERT id=…` line is missing or not `PASS`,
  because a zero exit code from a silent runner is indistinguishable from a vacuous one here.
- `tools/assistant-ram-controls.sh` accepts `ROOT=` and `OUT=` overrides for the same reason, and writes to a CI
  directory so a hosted run never rewrites the committed record of a local round.
- The Windows-only host reads (`GlobalMemoryStatusEx`, CIM) stay host-specific: off Windows they are recorded as SKIP
  and excluded from the required set, and the rollup prints `LOCAL_RESOURCE_GATE=not_proven_here`. A hosted PASS is
  therefore unable to masquerade as proof of free RAM on the instrumented machine.
- `.github/workflows/assistant-ram-instrument.yml` is authored and YAML-valid in this working tree but not yet pushed:
  the token here is an OAuth App token without the `workflow` scope, and GitHub rejects any commit that adds a workflow
  file. That is a disclosed blocker, not a substitute path; the npm-test route above is what gives hosted coverage today.

What a hosted runner cannot do is answer the original question. Whether counts agree between a roomy and a starved pass
is a property of this 2-core 7.9 GB host with the owner's Chrome and six sibling preview servers on it, so that leg stays
local and its verdict stays separate: `REMOTE_CI_PASS`, `RAM_INSTRUMENT_PASS` and `LOCAL_RESOURCE_GATE_PASS` are reported
individually, and the first two never stand in for the third.

## 7. Not claimed here

- No claim that H7 produced a comparison; it refused.
- No claim that any threshold was raised to 3.0 for this mission, or that commit headroom and free physical RAM are
  interchangeable.
- No claim that the local host had 2.66 GB free at the moment of the low pass; the low pass deliberately ran at
  `free_gb=1.78` under a self-imposed allocation, and `2.66` is another unit's floor quoted above.
- No merge, and no landing proof - both await the owner's explicit authorization.
