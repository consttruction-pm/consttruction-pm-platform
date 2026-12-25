# HS-024 — monitor-thresholds-v26: a clean witness books a decided row as PARTIAL, not VERIFIED

Line 3 / Help-and-coverage audit. Branch `line3/hs024-scope-held-booking`, cut from main at HS-023's landing
(`287c8796e`, #2828), unit commit `41533bca2`; main then moved (`4a01bd6db`: #2830 rewrote row 99
(activity-details-behavior-v26) onto run 51720339914, `ffd2daa5b`: #2831 CB-68 — file overlap only in the
register, the two pins and the ledger) and was merged in as `ad322e6d4`: register auto-merged with both rows
verified in place (row 56 booked as designed, row 99 carrying its new citation, 139 rows, CRLF intact), the two
pins regenerated from the merged register, and every gate re-run on the merged head. Witness dispatched on the landed squash per the HS-022/#2816 recipe:
`gh workflow run line5-browser-witness.yml --ref main -f harness=monitor-thresholds-v26.mjs -f sha=287c8796e…`
(run 51735996078, green; artifact `docs/workspace/evidence/monitor-thresholds-v26-ci-51735996078`, 13 tracked files,
`gitHead == testedCodeSha == 287c8796ef3b68d2697ac72eb602162257464486`, passed 15 / failed 0, status "passed",
empty exceptions / consoleErrors / apiFailures, ids 1…15 unpadded, captured 2026-12-25T06:02:06Z).

## The defect this unit closes

`buildRow`'s status mapping was one line: `const status = v.clean ? "VERIFIED" : "PARTIAL"`. Row 56
(`monitor-thresholds-v26`) is PARTIAL **by decision**: its `root_cause` opens with `PRODUCT:` and names the scope
boundary (the shipped monitor endpoint takes no date arguments — `project_lifecycle_routes.py:6294 →
threshold_application.py:230`, `windowCarriedToServer=false` recorded instead of claimed; layers 2-3 of
cb39-plan.md are backend work outside line 5's declared scope). Its witness is clean. Scoring that artifact on the
landed instrument prints `ROW monitor-thresholds-v26 … status=VERIFIED` — a re-score that silently deletes the
register's decision, and `rootCauseFor` would append ` (fixed)` to a cause that never claimed a reproducible
defect. This is the inverse of HS-022's finding, where the cell's `(fixed)` survived because the witness *agreed*
with it; here the witness disagrees with the row's *reason for being open*, and the row must win.

## The fix

`scopeHeld(existing)` — a row whose `root_cause` opens with `PRODUCT:` is partial by decision. On a clean verdict
the sync keeps `status=PARTIAL`, leaves the cause byte-identical, and writes the hold into the note
(`Scope held: PARTIAL by decision - the cause column's PRODUCT: scope statement stands; a clean witness certifies
the delivered layers, not the decided-out-of-scope ones.`). The scope sentence rides **inside** the witnessed
sentence — for the verb's stability check and for the history slot both, so a re-scored held row neither flips its
verb nor echoes its own note into history (HS-012's rescoring_echo, reached through a different door). Red
artifacts, `--allow-red` and `verdictOf` are untouched. The booked row still takes everything the witness owns:
tally `15+0-15`, `batch`/`isolated` `15/15` (were `1/1` against 15 scenarios), `first_failure` cleared (the old
cell was the id map `1 1 | 2 2 | …`, not a failure), `evidence_source` becomes
`github-actions run 51735996078 (line5-browser-witness)` (the register's only `dir-only` citation leaves that
class), and the superseded b96c379cb witness paragraph — including its `DOCUMENTED DIVERGENCE` sentence, kept a
proposal — moves into the note's single `Previously:` level.

Booking measured: dry run printed the designed row; `--apply` wrote **1 row** (`git diff --numstat` 1/1, CRLF
preserved) with the sync's own `GREEN: every rewritten row traces to an artifact whose gitHead equals the witnessed
head`.

## The thirteenth falsification

`product_scope_hold`: a fully valid clean verdict built from a synthetic report (the control's shared artifact's
own verdict may be unclean — a foreign gitHead — which would make the check pass vacuously on both sides) scored
against a planted `PRODUCT:`-scoped row must come out `PARTIAL` with ` Scope held: ` in the note and the cause
untouched. Negative control measured: the sync with the hold line replaced by `const held = false` prints
`CONTROL product_scope_hold caught=false status=VERIFIED` and exits 1. Floor 12 → 13 across all four count sites —
the sync (`planted >= 13`, sentence and exit), the census test (floor chain comment, `>= 13` verdict count, both
mutant anchors, `expected = 13/12`, the eleven-of-eleven docstring line), HS-022's booking test (`all 13 planted`,
`len(verdicts) == 13`), and HS-023's witness-attribution test (`all 13 planted`) — the last one found only by
running every touched test file together, the HS-023 lesson repeated. The stale `Eleven planted falsifications`
comment HS-023 left in the sync is corrected here.

## Verification

```
node --check docs/qa/tools/v26-help-parity-audit/scenario-register-row-sync.mjs                 OK
control (--only=workspace-responsive-v26, dummy head): 13/13 caught, CONTROL PASS, exit 0
  product_scope_hold caught=true status=PARTIAL causeTouched=false
negative control (hold → const held = false): product_scope_hold caught=false status=VERIFIED, exit 1
booking dry run: ROW … status=PARTIAL scenarios=15+0-15 evidence=…51735996078… source=monitor-thresholds-v26.json
booking --apply: APPLIED 1 rows … GREEN (artifact gitHead == witnessed head); numstat 1/1; CRLF intact
coverage ledger regen: help-coverage-matrix.tsv + .md byte-identical (no derived cell depends on the booked columns)
run-claims pin: --fetch refreshed the tracked map (run 51735996078 added; 0 cited runs absent, 0 rows refusing)
evidence-kinds pin: --json rewrite; ci 92 → 93 (pre-merge) then ci 94 / resolvable 21 / phrase-only 23 /
dir-only 1 (activity-shortcuts-v26, resolved by its cited directory) on the merged tree, where row 99's ci
citation from #2830 joins; the pin's register path is relative, not HS-022's absolute worktree path
tally census: pre-merge rows=139 contradictions=18 prose=2 ci=93; merged tree rows=139 contradictions=17
prose=2 ci=94 (this unit: prose −1, ci +1; #2830's row-99 rewrite: contradictions −1)
tests/test_monitor_thresholds_booking.py: 5 tests (hold-on-synthetic, hold-drop mutant red, control 13/13,
  landed-row no-byte-change re-book, row-56 shape pins)
CI=true pytest (booking + census + booking-hs022 + attribution together) on the merged head, 51 passed on
  each of 3.13 / 3.11 / 3.12 (pre-merge head: 51 passed on each of the three as well)
```

## The census pin this booking retired

The repro workflow (line5-key-matrix-repro) went red on the PR head with three REDs - its
line5-closure-census.mjs pinned row 56's pre-booking cells (evidence dir + prose summary) in the partial
bucket. Retired the established way (#2816, #2823, #2830): the pin moves to the booked run citation
(github-actions run 51735996078) and the bucket accepts both shapes the register carries - legacy prose and
the sync's tally - with status still required PARTIAL. Census GREEN locally (exit 0).

## What this does not claim

The scope hold is the sync refusing to overwrite a decision, not a decision of its own: the row stays PARTIAL with
its `PRODUCT:` cause, and the `DOCUMENTED DIVERGENCE` sentence about THRESHOLD_INACTIVE handling rides the history
slot as a proposal, still visible in the row. The tally census's `contradictions=18` is unchanged by this unit —
its counter does not bookkeep the `batch`/`isolated` mismatch this booking fixed. The booking scoped
`--artifacts` to the row's own `ci-51735996078` directory because the corpus also carries the 2026-12-16 legacy
artifact (head b96c379cb) and `pickReports` takes the largest report per name — a whole-corpus run refuses on the
head mismatch, which is the instrument's guard doing its job; the pinned re-book test scores the row's own
directory for the same reason.

Witness: `docs/workspace/evidence/line3-hs024-scope-held-booking-2026-12-25/witness.md`.
