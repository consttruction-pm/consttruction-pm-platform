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
- PR #2600 (this bundle) -> `0d38616371342322ff495fbbd4e36b4b0d90a22c`, `LEDGER GREEN pr=2600
  checks=88 red=0`, predicted tree `eba7f9cbcd157f2480aa9dd295ff09919991a4d0`
  (`logs/land-2600-post.log`, `logs/land-2600-pin.json`). Its landing parent `42e7b929d` was already an
  ancestor of the gated head `49ca772d64fe36cbe9965fb02a1b62057219cf5b`, so the prediction is that head's
  own tree and the proof collapses to `tree(main) == tree(49ca772d6)`. Checks on that head: 8 run, 8
  success, and Vercel returned `Deployment has completed` (`logs/ci-note-head-49ca772d6.md`) - the
  rate-limit status that reddened `1794f36cc` and `b5c1f2992` had cleared. The proof is also posted on the
  PR: `pull/2600#issuecomment-7876138948`.
- PR #2602 (the record commit above) -> `4af04b02ec69e159ede22a2d2f0458ace5688ea6`, `LEDGER GREEN
  pr=2602 checks=28 red=0`, predicted tree `cefd96c6bfdfd35b674ee9ff50f07e2b3f835e06`
  (`logs/land-2602-post.log`, `logs/land-2602-pin.json`). Its base and merge-base were both
  `0d3861637`, so `merge-tree` predicted the head's own tree and the same digest is measured on
  `53c7212ad` and on the landing commit - the eight authored paths are blob-equal on both. Checks on
  `53c7212ad`: 8 check runs, all completed green (`logs/ci-checkruns-head-53c7212ad.json`), and the
  preview status `Deployment has completed` (`logs/ci-status-head-53c7212ad.json`); the combined state
  is `failure` only because of the two unrelated Vercel projects named in PR #2602's body. The proof is
  posted on the PR: `pull/2602#issuecomment-7876677132`.

Every landing in this bundle is proved by tree equality: `tree(origin/main) == git merge-tree --write-tree`
prediction, per-path blob carry, landing-delta path-set equality, single-parent squash shape, the gated
head a non-ancestor, and two planted mismatch controls so the checks are demonstrably not
vacuous. The instrument's post phase refuses to report anything when main has not moved
(`NOT_LANDED_YET`, exit 2), and `logs/land-2595-pin.json` / `logs/land-2597-pin.json` /
`logs/land-2602-pin.json` record each PR as `state=OPEN` with its predicted tree before the merge, so the
before/after pair is in the bundle rather than in memory.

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
  blob moved, so a stale certification cannot be printed as a current one. The copy here is the one that
  produced `logs/ci-note-head-49ca772d6.md`: the check count and the status sentence are read from the
  payload instead of being written as fixed prose, which is why `logs/ci-note-head-b5c1f2992.md` says
  "Seven workflow checks" while this head has eight.
- `scripts/mk-comment-final.cjs` and `scripts/verify-comment.cjs` - assemble the landing comment from the
  instrument transcripts and then check the assembled text (byte length, balanced fences, no U+FFFD, the
  SHAs and the `LEDGER GREEN` line present) before it is posted. The posted body was read back from the
  API and matched the local file byte for byte.
- `logs/ci-watch-2600-head-49ca772d6.log` - kept with a post-run annotation because its `red=` field
  mis-counts: the poller subtracts a pattern with a trailing pipe that its own joined lines do not have,
  so a fully green head prints `RED_ON_HEAD red=8`. The check states quoted anywhere in this bundle come
  from the API payloads, not from that counter. The earlier `logs/ci-watch-2600-head-b5c1f2992.log`
  counts correctly because it never used the subtraction.
- `logs/gate-roundtrip-pre-vs-post-fix.txt` - one fixture pushed through the committed
  `docs/qa/tools/v26-help-parity-audit/ci-witness-verdict.mjs` before and after the repair:
  exit 1 (refused) and exit 0 (certified), proving the gate distinguishes, not the prose.
- `scripts/pr2602-ci-watch.sh` and `logs/ci-watch-2602-head-53c7212ad.log` - the poller rewritten after
  the mis-count above: it parses the payload fields with node instead of subtracting a trailing-pipe
  pattern, so its `red=` is the same measurement as the table in the PR comment. It ends
  `ALL_WORKFLOWS_GREEN runs=8 completed=8 pending=0 green=8 red=0`.
- `scripts/mk-comment-2602.cjs`, `scripts/post-2602-comment.cjs` and
  `scripts/repair-comment-2602-check.cjs` - build the PR #2602 landing comment from
  `land-2602-pin.json`, `land-2602-post.log` and the two payload files (no value recalled from prose),
  measure `tree(53c7212ad)` from the object database and exit non-zero if it differs from the pinned
  prediction, then post it and compare the read-back bytes. The third file is the repair that replaced
  the assembler's encoding check with a code-point scan and self-tests that scan against a planted
  mutant, which is what makes the printed `has_U+FFFD=false` a result rather than a formality.
- Name mapping for the four inputs above, because the harness reads them from `%TEMP%`:
  `%TEMP%/pr2602-ci-watch.log` is committed as `logs/ci-watch-2602-head-53c7212ad.log`,
  `%TEMP%/ci2602-checkruns.json` as `logs/ci-checkruns-head-53c7212ad.json`,
  `%TEMP%/ci2602-status.json` as `logs/ci-status-head-53c7212ad.json`, and the comment body as
  `logs/land-2602-comment.md`. The `cmp` check against the sources was run before the commit.

With those files in the tree, the scripts that produced the last posted proof are themselves published, so
the record closes under self-reference: the only instrument still outside git is one that regenerates a
comment already stored verbatim on the PR.

## Rows this unit wrote

Matrix lines 82 and 117 restamped on `6cab0ab2b`, plus the dated section 2.1 row. Line 117's
harness coordinate was repaired from 1,939 to the measured 1,952 lines on `6cab0ab2b`.
Both rows stay WIRED_WRITE: TOOLS-006 for the function-point weight table and the
per-assignment unit split (the corpus never prints them), SCH-005 for its D4/D5 divergences
and the half-closed privilege rule - not for missing browser runs.
