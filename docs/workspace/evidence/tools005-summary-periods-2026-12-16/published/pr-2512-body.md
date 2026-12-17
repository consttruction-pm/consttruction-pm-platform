## What this PR is

The landing record for PR #2486 (TOOLS-005, Tools > Summarize honours the stored summarization periods). That unit landed by squash as `10936dc0b` over main `a361b145c`; pushing to `main` is not permitted here, so the record ships as its own docs-only PR. **55 paths, +4017/-13, all under `docs/` — the classifier counts 0 non-docs path in this diff (GitHub had not finished computing its own file counter when this was written; the additions/deletions above are its record).**

## What was measured

| claim | value | record |
| --- | --- | --- |
| merged head | `4a55965b2` — the head the checks graded green | `gates/tools005-landing-head.txt` |
| checks on that head | 4 runs, 9 jobs, 94 steps, `all_success=true` (measured 2026-12-17T06:59:08Z) | `ci/actions-runs-4a55965b2.json` |
| landing commit | `10936dc0b`, one parent `a361b145c`, ancestor of `origin/main` | `gates/tools005-landing-head.txt` |
| tree equality | squash tree `22419fda4…` equals the `git merge-tree --write-tree` prediction | `land-proof.json` |
| file set | 736 landed files = 736 branch-delta files, `set_equality=true`, 0 either side | `land-proof.json` |
| blob identity | 736 of 736 blobs byte-identical to the trees the gates ran against | `land-proof.json` |
| negative control | same verifier at `4a55965b2~1` returns `set_equality=false`, `blob_identical=718` → `control_rejected_as_expected` | `land-proof.json` |
| size | 182,013 added / 153 deleted across 736 files — GitHub's PR record and `git diff --shortstat` agree | `ci/pr-2486-landed-files.json` |
| Vercel on the merged head | `success` at 2026-12-17T06:35:50Z — a preview deployment on a pushed commit, not production and not this row's acceptance witness | `ci/vercel-status-4a55965b2.json` |

## The one red that needed root-causing

`ConstructionPM Web CI` failed its first attempt on step 12, `Browser E2E for rendered assistant avatars`, with `WAIT_TIMEOUT: schedule flyout opens`: 130 `ok`, 0 `not ok`, 60 screenshots. Attribution, not preference:

- the `apps` tree of the graded head `bb702fb6c` and of `4a55965b2` is the same tree object, so the served E2E source did not move (`git diff --name-only bb702fb6c 4a55965b2 -- apps` is empty);
- the failing assertion is `openWorkspaceMenu("schedule")` at `apps/web/e2e/preview-e2e.mjs:8715`, whose `WAIT_TIMEOUT` text is composed at `:8688` after the toggle click at `:8685`;
- the label is already attributed in three earlier records outside this unit (`line3-doc002-deliverable-flag-2026-12-14/doc002-ci-attribution-3f73a6eeb.txt` hits=3, `ai-workbench-proposal-impact-2026-11-21/README.md` hits=1, `docs/deploy/PRODUCTION_VERCEL.md` hits=1), and
- rerunning **the same commit** (`gh run rerun --failed`, no new commit) went green: attempt 2 success at 2026-12-17T06:57:35Z.

Full witness: `gates/tools005-ci-web-flake-4a55965b2.txt`. No code was changed to chase this red.

## Prose corrections carried here

The bundle's earlier sentences said "the 721 paths this branch changes". 721 was true of merge 10's tip `e224d6eca`; the tip that landed carries 736. `tools/tools005-scope-stale-paths.mjs` now measures both branch deltas and shows the 15-path difference is docs-only (`paths_removed_from_it=0`, `non_docs_between=0`) with a planted control that refuses, and both sentences are scoped to the head they measured. `summary.md` also gains a Landing section generated from the records, never typed.

## Status

TOOLS-005 stays **WIRED_WRITE**, not VERIFIED — the matrix row's acceptance still waits on an owner-side production witness (blocked on the owner's test account; production stays read-only). The Help reference blob is untouched by this unit.

## Vercel rows, measured on this head

GitHub's status list for `1f05c0cb2` is: `Vercel – cubi-web-preview` = success (combined `success`). The two repo-wide contexts **do not appear on this head at all**, so nothing on this PR depends on them.

They are still an environment-level condition wherever they do appear, measured rather than asserted: `ci/vercel-env-context-census.json` (produced by `tools/tools005-vercel-env-census.mjs`) found them red on 17 of 17 recent PR heads that carry them, green on 0, including 5 docs-only branches that change no buildable path; 0 deployment objects existed for the head it queried, so a red there is a refused build with nothing behind it and no OID is attributed to it.

`cubi-web-preview` — the project this unit deploys from — is green on every head here. No code was changed to make any other Vercel row green, per the standing waiver.

## Supersedes #2511

The first attempt branched from `4a55965b2`, but #2486 landed by **squash**, so `main` does not carry that ancestry: GitHub took the merge base as `a361b145c`, both sides then added the same 736 paths, and the few that differ made #2511 `mergeable_state=dirty` with a 763-file diff. This branch is that same commit cherry-picked onto current `main` (`10936dc0b`, whose tree equals `4a55965b2`'s `22419fda4…`), so the first version of this branch carried exactly 29 docs paths; the head that is landing now carries 55, the difference being the record files themselves (still 0 non-docs paths), and the two branch trees are identical (`a652f2e28985…` on both).

## Checks on this head

`1f05c0cb2` (`status=null`, `mergeable_state=unknown`) opens 2 Actions runs: `Client Typecheck` **success** on attempt 1, `ConstructionPM CI` **success** on attempt 1 — 7 jobs, 66 steps, `all_completed=true`, `all_success=true` (`ci/actions-runs-1f05c0cb2-probe.json`).

These 2 of this unit's four workflows open no run for a docs-only diff, read off their own `on:` blocks and cross-checked against the run list in `ci/actions-check-scope-1f05c0cb2.json`:
- `ConstructionPM Web CI` — pull_request declares 2 path patterns; 0 of this head's 55 changed paths match
- `PostgreSQL Integration` — pull_request declares 102 path patterns; 0 of this head's 55 changed paths match

The classifier is validated the other way round on the landing head `4a55965b2`, where it predicts all four and GitHub ran all four (`ci/actions-check-scope-4a55965b2.json`), so the two absent rows above are a measured trigger scope and not a silent narrowing of the expectation.

Docs-only diff: the CI that graded `4a55965b2` already speaks for `src`/`tests`/`apps`, and no blob under those roots moves here.

## Landed

Squash-merged as `92ad02a03` (`92ad02a0358bb370a9e17a60aabdbd151691c526`) over the single parent `fd23c4890`, landed tree `ca17d5f77ce4`. `origin/main` was `92ad02a03` when this section was written. 55 paths landed (`git diff --name-only fd23c4890 92ad02a03`), 0 of them outside `docs/`; GitHub's own diffstat for the PR at head `1f05c0cb2` reads +4017/-13; its changed-files counter still reads null for this squash. `origin/main` is exactly this commit, and `git merge-base --is-ancestor` confirms main carries the squash.

The head that was graded is the PR head itself, `1f05c0cb2`: 2 Actions runs (`Client Typecheck` success, `ConstructionPM CI` success), 7 jobs, 66 steps, `all_completed=true`, `all_success=true`, plus 8 check runs re-read now and all clean. Its full probe record, the file-set / blob-identity / tree-equality gates and the negative control are in https://github.com/consttruction-pm/consttruction-pm-platform/pull/2512#issuecomment-7803479549.

Of the 5 record paths this body and its comment name, 3 are in the bundle on `origin/main`; 2 are not — `actions-runs-1f05c0cb2-probe.json`, `actions-check-scope-1f05c0cb2.json` — because a commit cannot carry a measurement of its own CI, so the probe record is pasted as JSON in that comment and the scope record is quoted there one workflow per line.

TOOLS-005 stays **WIRED_WRITE**, not VERIFIED: the row's acceptance still needs an owner-side production witness, and no `src`, `tests` or `apps` blob moved here.

