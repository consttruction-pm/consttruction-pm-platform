# HS-025 — the last two prose rows book from CI artifacts, and a verified row is never scope-held

Line 3 / Help-and-coverage audit. Branch `line3/hs025-prose-to-ci-booking`, cut from main at HS-024's landing
(`a377b993a`, #2834), unit commit `18bd1cb2d`. Two fresh `line5-browser-witness` dispatches on that landed squash (dispatch only, workflow
untouched): run 51747994893 `activity-shortcuts-v26.mjs` GREEN, run 51748344195 `dialog-open-state-v26.mjs` RED.

## The regression this unit closes (measured before the fix)

HS-024's `scopeHeld` keyed only on the cause column: any row whose `root_cause` opens with `PRODUCT:` was held.
Rows 18 and 36 are **VERIFIED** while their causes open with `PRODUCT:` and carry the register's own `(fixed)`
vocabulary — so scoring a synthetic clean artifact over row 18 printed `ROW activity-shortcuts-v26 …
status=PARTIAL` with ` Scope held: ` in the note (measured on the landed sync, 2026-12-25, before the fix). A
clean witness silently *downgrades* a verified row — the mirror image of the HS-024 damage, where a clean witness
would have silently *upgraded* a decided row.

## The fix

`scopeHeld` now requires the row to be PARTIAL **now**: status is what carries the decision. `rootCauseFor`'s
`(fixed)` branch already keeps a `(fixed)` cause byte-identical, so the verified rows lose nothing. The fourteenth
falsification `verified_scope_not_held` plants row 18's real cause text over a VERIFIED row and requires VERIFIED,
cause untouched, no hold in the note. Negative control measured: the sync with the status guard removed prints
`CONTROL verified_scope_not_held caught=false status=PARTIAL heldNote=true` and exits 1 — exactly the regression's
shape. Floor 13 → 14 across the five count sites (sync sentence/exit/comment, census test floor/anchors/expected/
docstring/floor-chain, HS-022 booking test sentence+count, HS-023 attribution sentence, HS-024 booking sentence —
the last found only by running every touched test file together, the HS-023 lesson repeated twice over).

## The bookings

- **Row 18 `activity-shortcuts-v26`**: run 51747994893, green — 9 scenarios, 9 pass / 0 fail,
  `gitHead == testedCodeSha == a377b993a…` (the landed HS-024 squash, a main ancestor — no ancestry caveat), ids
  01,02,02b,03,04,05,06,07,08, empty collectors, captured 2026-12-25T07:33:39Z. Books VERIFIED `9+0-9`, citation
  `github-actions run 51747994893 (line5-browser-witness)`, batch/isolated `9/9` (were `1/1` against 9 scenarios),
  `first_failure` cleared, cause untouched, the superseded b20b1b475 witness paragraph moves into the note's single
  `Previously:` level. Artifact tracked as `docs/workspace/evidence/activity-shortcuts-v26-ci-51747994893`
  (9 files).
- **Row 36 `dialog-open-state-v26`**: run 51748344195, RED — the served head paints no element bound to
  `dialog.resource-codes` (harness scenario 1: `ASSERTION_FAILED: dialog.resource-codes: no element bound to the
  command`; `status "harness-error"`, 1 scenario recorded fail, 0 pass). The sibling activity-shortcuts run on the
  same runner/browser/preview pipeline passed 9/9 minutes earlier, so this is product drift, not environment.
  The verdict gate refuses the artifact shape (whitelist `passed|pass|failed|fail`), so the row books PARTIAL
  through `--allow-red` with the acceptance reason naming the finding for the workspace-shell owner — not a
  decision about the binding's removal. Cause untouched (`(fixed by the per-family *ReadResult rules, CB-37)`),
  tally `0+1-1`, citation run 51748344195, `first_failure = 1: ASSERTION_FAILED: dialog.resource-codes: no
  element bound to the command`, the superseded dc88c495e green witness rides the `Previously:` level. Artifact
  tracked as `docs/workspace/evidence/dialog-open-state-v26-ci-51748344195` (the report only — the run died at
  scenario 1 before painting screenshots).

## The finding (not decided here)

`dialog.resource-codes` renders no `[data-desktop-command]` element on the served head `a377b993a`; the same
binding existed on the row's last green witness head `dc88c495e` (2026-12-16). 98 commits under `apps/web/src`
since; the registry entry (`workspace-toolbar-registry.ts:480` → `run("dialog.resource-codes")`) and the
attribute writer (`workspace-toolbar-view.ts:88`) are intact on this head, so the button is no longer painted in
the default DOM the harness reads. The nearest registry-touching commit is `95caee64f` (line 4's #2808, the
Activity Codes door), which does not touch `dict.resource-codes` — causation is not claimed here. The register
row carries the red; the binding's removal belongs to the workspace-shell owner to explain or repair.

## Verification

```
node --check …/scenario-register-row-sync.mjs                                OK
control (--only=activity-shortcuts-v26, dummy head): 14/14 caught, CONTROL PASS, exit 0
  verified_scope_not_held caught=true status=VERIFIED heldNote=false
negative control (guard → HS-024 predicate): verified_scope_not_held caught=false
  status=PARTIAL heldNote=true, exit 1
booking row 18 --apply: APPLIED 1 rows, GREEN; booking row 36 --allow-red --apply: APPLIED 1 rows, GREEN
git diff --numstat after both: register 2/2; CRLF intact (140 lines)
line5-closure-census: GREEN exit 0 (line-5 verified=29 partial=1 zero-scenario=1)
coverage ledger regen: tsv + md byte-identical (EOL-only touches restored)
run-claims --fetch: runs 51747994893 + 51748344195 added; 0 cited runs absent from the map; the tool
  discloses the row-36 booking (`booked PARTIAL on a red run: dialog-open-state-v26`) and exits 0
evidence-kinds pin (register-evidence-resolve.mjs --json): ci 94 → 96, resolvable 21 → 20, dir-only 1 → 0
  (activity-shortcuts-v26, the register's last dir-only citation), phrase-only 23 unchanged, rows 139
tests: 7 new in tests/test_activity_dialog_booking.py; every touched file together
  (5 files) 58 passed on each of 3.13 / 3.11 / 3.12
```

## What this does not claim

The row-36 PARTIAL is an evidence recording, not a root-cause decision: the `PRODUCT:` cause stays, the red
note names the measured assertion, and the acceptance string states the scoring unit's reading only. The
`dialog-open-state-v26` harness itself is line 5's corpus and is untouched here. The census's prose counter goes
2 → 0 — rows 18 and 36 were the last two prose summary cells; the register now carries no prose scenario cells.
`contradictions` in the tally census is unchanged by this unit's own numbers (its counter does not bookkeep
batch/isolated mismatches; rows 18/36 carried `1/1` against 9 and 10 scenarios and the booking rewrote those
cells to the witnessed tallies).

Witness: `docs/workspace/evidence/line3-hs025-prose-to-ci-booking-2026-12-25/witness.md`.
