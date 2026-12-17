## What this PR is

The evidence carry for the #2519 cycle: the instruments that gated and proved that landing, and the witnesses
they wrote, committed into `docs/deploy/evidence/line4/2026-12-17/` so every number row 59 publishes stays
checkable from `main` after the cycle that produced it.

Added in this pass (15 files, 191,293 bytes):

| File | What it proves |
| --- | --- |
| `merge-2519.py`, `merge-2519-1797524806.json` | the pre-merge gate: 38 preconditions, 27 controls, Actions census 66/66 steps over 7 rows |
| `merge-2519-1797524459.json` | the same gate without a merge grant: every reader live, the only failures were `census_all_completed` and `census_no_red`, both from one cause: `test (3.11)` and `test (3.13)` were still running at the 2026-12-17T16:21:12Z read, and the same gate cleared them at 2026-12-17T16:26:53Z |
| `census-2481-6f6081013-1797525491.json` | the check-run census the gate delegates to |
| `landing-proof-2519.py`, `landing-proof-2519-1797526281.json` | squash-landing proof: tree equality, per-file blob identity for all 36 paths, append-only |
| `post-landing-witness-2519.py`, `post-landing-witness-2519-1797526644.json` | the production witness: which build the alias serves, schema shape, `/login` bytes against `apps/web/login.html` |
| `poll-ci-2519.py` | the Actions watcher whose census the gate read |
| `census-2481.py`, `stage-evidence-line4.py` | shared instruments the gate and the previous staging pass call |

`MANIFEST.json` keeps one entry per file with the size and sha256 over the bytes git stores, so
`git show HEAD:docs/deploy/evidence/line4/2026-12-17/<name> | sha256sum` reproduces it. The new `revision`
block names this pass, its size, the document blob it was staged against, and the files it added; the original
`document_blob_at_staging` pin for the rows-58/59 pass is left untouched.

## Ownership and scope

Line 4 only, and inside line 4 only the evidence directory. The diff is 17 paths: 15 new files under `docs/deploy/evidence/line4/2026-12-17/`, the extended `MANIFEST.json`, and one README paragraph. `docs/deploy/PRODUCTION_VERCEL.md`, `src/construction_pm/deployment/*` and `production_runtime.py` are untouched, so the audited document keeps the exact blob row 59 pins - `2e8e48e5e0`, 537,098 bytes, 6,183 lines, 59 rows, 0 CR bytes - and the migration register is unchanged. Every instrument here is read-only: it queries the GitHub REST API and the `vercel` CLI with the host's own credentials and stores identifiers, hashes and counts. No production setting was altered, no DDL was issued, and no `.env` file was opened to produce any byte in this PR.

## Verification

- The chain this carries, end to end: gate `merge-2519-1797524806.json` = 38 preconditions and 27 controls all true (7 Actions rows, no payment annotation), merge reply `41bdcd7c2aca`; landing proof `landing-proof-2519-1797526281.json` = pass, landed tree `e34b1de207` equal to the `merge-tree` prediction, per-file blob identity for all 36 landed paths, 25 gating verdicts and 21 controls, and all 33 manifest digests re-hashed against the landed tree with a planted mismatch correctly flagged; production witness `post-landing-witness-2519-1797526644.json` = pass, 17 gating verdicts and 21 controls, alias `dpl_59Sph5s4CQdJ5jGcC8XE9hEAgC5P` serving commit `48a0738c7` which carries the landing, the landing's own build `dpl_2YZYnEW1hp9pDBTTzkiQ7bNJ17Hj` READY 5.348 s after the squash commit, and served `/login` bytes `d9c226465e6e` equal to `apps/web/login.html` on main (`87aaf6b8494c`).
- Superseded runs are published, not deleted: `landing-proof-2519-1797525862.superseded-drift-in-pass.json` (a drift verdict counted inside `pass`) and `post-landing-witness-2519-1797526461.superseded-control-assumed-production-on-landing.json` (a control that assumed production still sat on the landing) travel beside the fixed versions, so a reader sees the defect and the repair; unlabeled authoring iterations stay out of the record.
- Compile gate: every `.py` in the directory compiled with the builtin `compile()` on this host - 21 files, 0 failures.
- Secret scan over the added bytes with the value-shaped pattern: 15 files, 191,293 bytes at their stored digests, 0 hits. The scanner is value-shaped - a bare `-----BEGIN` does not fire, so a source file that names the pattern is not a leak - and it carries its own negative control: 1 hit on a planted OpenSSH key header, 1 on a planted `ghp_` token, 0 on a header prefix with no key type, and 0 hits on this script's own text. The same scan runs again inside this PR's own merge gate; that gate artifact is carried by the next unit, exactly as this pass carries row 59's.

## Gate

Checks run on this head. Per the line-4 charter the gate is the head's own GitHub Actions check-run census
(every row completed, steps executed equal to steps declared, no payment annotation) before the merge, followed
by a landing proof by blob identity. This pass changes no production behaviour and no document row: it moves
the record from the line-4 host into the repository.
