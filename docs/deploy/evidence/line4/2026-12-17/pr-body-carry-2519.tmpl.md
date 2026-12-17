## What this PR is

The evidence carry for the #2519 cycle: the instruments that gated and proved that landing, and the witnesses
they wrote, committed into `docs/deploy/evidence/line4/2026-12-17/` so every number row 59 publishes stays
checkable from `main` after the cycle that produced it.

Added in this pass (@@ADDED@@ files, @@ADDED_BYTES@@ bytes):

| File | What it proves |
| --- | --- |
| `merge-2519.py`, `merge-2519-@@GATE_STAMP@@.json` | the pre-merge gate: @@PRECONDS@@ preconditions, @@CONTROLS@@ controls, Actions census @@STEPS@@ |
| `merge-2519-@@SMOKE_STAMP@@.json` | the same gate without a merge grant: every reader live, the only failures were @@SMOKE_FAILING@@ |
| `census-2481-@@CENSUS_NAME@@.json` | the check-run census the gate delegates to |
| `landing-proof-2519.py`, `landing-proof-2519-@@LP_STAMP@@.json` | squash-landing proof: tree equality, per-file blob identity for all 36 paths, append-only |
| `post-landing-witness-2519.py`, `post-landing-witness-2519-@@WL_STAMP@@.json` | the production witness: which build the alias serves, schema shape, `/login` bytes against `apps/web/login.html` |
| `poll-ci-2519.py` | the Actions watcher whose census the gate read |
| `census-2481.py`, `stage-evidence-line4.py` | shared instruments the gate and the previous staging pass call |

`MANIFEST.json` keeps one entry per file with the size and sha256 over the bytes git stores, so
`git show HEAD:docs/deploy/evidence/line4/2026-12-17/<name> | sha256sum` reproduces it. The new `revision`
block names this pass, its size, the document blob it was staged against, and the files it added; the original
`document_blob_at_staging` pin for the rows-58/59 pass is left untouched.

## Ownership and scope

@@SCOPE@@

## Verification

- @@VERIFY@@
- Secret scan over the added bytes with the value-shaped pattern: @@SECRETS@@

## Gate

Checks run on this head. Per the line-4 charter the gate is the head's own GitHub Actions check-run census
(every row completed, steps executed equal to steps declared, no payment annotation) before the merge, followed
by a landing proof by blob identity. This pass changes no production behaviour and no document row: it moves
the record from the line-4 host into the repository.
