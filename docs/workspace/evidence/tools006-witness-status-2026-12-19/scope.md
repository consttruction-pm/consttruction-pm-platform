# TOOLS-006 / SCH-005 witness status and landing proof (2026-12-19)

Unit: close the two served-browser witness legs the line-3 audit owed - TOOLS-006
(`apps/web/e2e/top-down-estimation-v26.mjs`, matrix line 117) and SCH-005
(`apps/web/e2e/level-resources-v26.mjs`, matrix line 82) - on the current main, land the
PRs that unblock them, and restamp the matrix rows from real transcripts.

Why the legs run here and not on this host: the full-stack preview boot needs about 2.6 GB
and the host had ~2.5 GB free, so a local Chromium walk would have been an unproven claim.
`.github/workflows/line5-browser-witness.yml` (dispatch-only, on main) provisions the
runtime and Chromium and pins the checkout to the dispatched commit, so every verdict below
carries its own `pinned_to=` / `checkout_head=` line.

## Verdicts

| Run | Commit | Harness | Outcome |
|---|---|---|---|
| 50529263715 | `2f6d441b7` | `level-resources-v26.mjs` | GREEN, 5 pass / 0 fail, `WITNESS_ACCEPTABLE` |
| 50529272887 | `2f6d441b7` | `top-down-estimation-v26.mjs` | browser leg clean (`witness_exit=0`) but **refused**: `problems=[status_absent]` |
| 50540200971 | `6cab0ab2b` | `top-down-estimation-v26.mjs` | GREEN, 12 pass / 0 fail, `WITNESS_ACCEPTABLE` |
| 50540717457 | `6cab0ab2b` | `level-resources-v26.mjs` | GREEN, 5 pass / 0 fail, `WITNESS_ACCEPTABLE` |
| 50542556982 | `1794f36cc` | `top-down-estimation-v26.mjs` | GREEN, 12 pass / 0 fail, `WITNESS_ACCEPTABLE` - re-certified on the combined tree (main `42e7b929d` merged into the docs branch) |
| 50542563934 | `1794f36cc` | `level-resources-v26.mjs` | GREEN, 5 pass / 0 fail, `WITNESS_ACCEPTABLE` - same combined tree |

`1794f36ccf35f28fc7558381407e4d7f776e7e7e` is PR #2600's head after that merge; the seven
workflow checks on it are green (`logs/ci-watch-2600-head-1794f36cc.log`) and the only red is
Vercel's `Deployment rate limited - retry in 24 hours` commit status, which is account state.
The merge also brought line 5's CB-52 change to `apps/web/e2e/witness-boot.mjs`, so
`tests/test_witness_report_gate_contract.py` was re-run against the combined tree: 4 passed
(`logs/gate-contract-test-on-combined-tree.txt`).

The transcripts in the previous paragraph describe the head `b5c1f2992e1f88615ec4603f415b71cbf2f77426`,
and the seven workflow checks are green on that head too
(`logs/ci-watch-2600-head-b5c1f2992.log`, `ALL_COMPLETED poll=21` at 22:19:20Z), Vercel's rate-limit
status again the only red. This record commit rides on top of it and touches documentation only, so its
own CI state is carried by blob equality rather than re-argument: all five inputs the witnesses read are
the same blobs on both revs (`logs/ci-note-head-b5c1f2992.md`), and the checks on the landing head are
quoted in the landing comment. `logs/blob-carry-control-vs-6cab0ab2b.txt` pushes the same instrument
against main before the CB-52 merge, where `witness-boot.mjs` does differ and the instrument exits 3,
which is what makes the all-identical reading above a measurement rather than a tautology.

`6cab0ab2b1c2a5f31575d663f48171a547026363` is main after PR #2597, the root-cause repair of
the refusal: the harness stamps through the shared `stampWitnessReport`
(`apps/web/e2e/witness-boot.mjs`) with one predicate driving both the artifact status and the
exit code, and `tests/test_witness_report_gate_contract.py` pins that shape with four
planted mutants.

## Landings proved here

- PR #2595 -> `7b13756f566594d8e379f2f376f86d2b024f4163`, `LEDGER GREEN checks=22 red=0`,
  predicted tree `c2846cd41a384a05f862c4070768334dd35edaae` (`logs/land-2595-post.log`).
- PR #2597 -> `6cab0ab2b1c2a5f31575d663f48171a547026363`, `LEDGER GREEN pr=2597 checks=16 red=0`,
  predicted tree `4a9649d9e5c7dd7832ef366c3db8c7a0cbbe55d5` (`logs/land-2597-post.log`).

Both proofs are tree equality: `tree(origin/main) == git merge-tree --write-tree` prediction,
per-path blob carry, landing-delta path-set equality, single-parent squash shape, the gated
head a non-ancestor, and two planted mismatch controls so the checks are demonstrably not
vacuous. The instrument's post phase refuses to report anything when main has not moved
(`NOT_LANDED_YET`, exit 2), and `logs/land-2595-pin.json` / `logs/land-2597-pin.json` record
each PR as `state=OPEN` with its predicted tree before the merge, so the before/after pair is
in the bundle rather than in memory.

## Instruments

- `scripts/land-pr.cjs` - generalized landing proof; `node land-pr.cjs <pr> <head40> [worktree] pre|post`.
  Pins the pre-state in `${TEMP}/land-<pr>-pin.json` so `post` measures the same base.
  Merge-base vs landing-delta path sets are kept separate on purpose: a two-dot diff against a
  moved main fabricates deletions of other lines' files.
- `scripts/land-2595.cjs` - the first, PR-specific version kept for the transcript it produced.
- `scripts/mk-land-comment.cjs` - builds the PR proof comment from the pin file + transcript, so
  no quoted value is recalled from memory.
- `scripts/extract-verdict.cjs` - pulls the harness's own verdict lines out of a downloaded
  Actions log zip (the `/logs` endpoint streams the zip body; `gh run view --log` returned 0 bytes).
- `scripts/mk-ci-note.cjs` - builds the CI block and the witness-input carry table from the raw
  `check-runs` / `status` API payloads plus `git rev-parse <rev>:<path>`, and exits 3 when any input
  blob moved, so a stale certification cannot be printed as a current one.
- `logs/gate-roundtrip-pre-vs-post-fix.txt` - one fixture pushed through the committed
  `docs/qa/tools/v26-help-parity-audit/ci-witness-verdict.mjs` before and after the repair:
  exit 1 (refused) and exit 0 (certified), proving the gate distinguishes, not the prose.

## Rows this unit wrote

Matrix lines 82 and 117 restamped on `6cab0ab2b`, plus the dated section 2.1 row. Line 117's
harness coordinate was repaired from 1,939 to the measured 1,952 lines on `6cab0ab2b`.
Both rows stay WIRED_WRITE: TOOLS-006 for the function-point weight table and the
per-assignment unit split (the corpus never prints them), SCH-005 for its D4/D5 divergences
and the half-closed privilege rule - not for missing browser runs.
