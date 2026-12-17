## Landed

Merged by squash as `92ad02a03` (`92ad02a0358bb370a9e17a60aabdbd151691c526`) over parent `fd23c4890`, single parent as a squash requires. GitHub's own record for #2512: `merged=true`, `merge_commit_sha=92ad02a0358bb370a9e17a60aabdbd151691c526`, +4017/-13; `git diff --name-only fd23c4890 92ad02a03` lists 55 files, which is what the comment quotes because GitHub's changed-files counter still reads null for this squash.

### The head that was graded

`1f05c0cb2` — the branch tip at merge time (`origin/docs/tools005-landing-record-v2 == HEAD` was asserted before the merge call, and the merge was pinned to that SHA).

- Actions: `Client Typecheck` success on attempt 1, `ConstructionPM CI` success on attempt 1 — 7 jobs, 66 steps, `all_completed=true`, `all_success=true` (`ci/actions-runs-1f05c0cb2-probe.json`).
- 2 of the unit's four workflows opened no run, from their own `on:` blocks and cross-checked against GitHub's run list (`ci/actions-check-scope-1f05c0cb2.json`): `ConstructionPM Web CI` — pull_request declares 2 path patterns; 0 of this head's 55 changed paths match; `PostgreSQL Integration` — pull_request declares 102 path patterns; 0 of this head's 55 changed paths match. The same classifier predicts and observes all four on control head `4a55965b2`.
- GitHub check runs on this head, re-read for this comment: 8, all completed, none failed (`gates/tools005-docs-pr-checks-1f05c0cb2.txt`).
- Vercel: the only Vercel row this head carries is `Vercel – cubi-web-preview` = success; the two repo-wide contexts do not appear on it, and where they do appear `ci/vercel-env-context-census.json` measured them red on every carrying head with 0 deployment objects behind the status. No code was changed for those rows.

### Landing proof (produced by `tools/tools005-land-proof-any.mjs`, record `land-proof-2512.json`)

The bundle on main carries a `land-proof.json`, but that one is #2486's proof (squash `10936dc0b`, 736 paths). The #2512 record cannot sit inside the commit it proves, so its gates are tabled here and the file is pasted in full at the end of this comment.

| gate | measured |
| --- | --- |
| landed file set == branch delta | 55 landed vs 55 branch paths, `set_equality=true` |
| landed blobs == gated blobs | 54 of 55 identical |
| landed tree == `git merge-tree` prediction | `ca17d5f77ce4` == `ca17d5f77ce4`, `tree_equality=true` |
| negative control | `control_rejected_as_expected` — the same instrument refuses a squash it did not produce |

One blob is expected to differ, because `main` moved under this branch between grading and merge: `docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md`. Against `main` at merge time the landed file changes 2 added / 2 removed lines — exactly this unit's two rows — and re-checking every line the other line added to that file since `10936dc0b` finds 0 of them missing from the landed tree. So the landing is a union, not a takeover: their rows are on `main` untouched, and the merged tree hash equals the `merge-tree` prediction made before the merge call.

### What changed in the ledger here

The four TOOLS-005 rows that landed with #2486 cited only "runs 2 and 4 on head 84198e7c9". `tools/tools005-fix-witness-citation.mjs` rebuilt that citation by counting the reports in this bundle: 8 green reports (runs 2, 4, 5, 6, 7, 8, 9, 10) over 7 distinct heads, each 8/8 scenarios against its own disposable SQLite database (8 database files), 2 aborted attempt-A runs kept as reds; on the last green head `46be9d007` (run 10) 11 of 11 paths those rows cite are the same blob as on the main this PR merged into, with 10 unrelated src/tests paths moved in between. `help-coverage-matrix.tsv` was regenerated and both `build-help-coverage-matrix.mjs --check` (974 Help topics) and `build-toolbar-parity.mjs --check` (139/139 rows/verdicts) pass on the landed tree.

This comment recounted that series itself, from `git ls-tree` + `git show` of the reports in the squash commit rather than from the working copy, and required each counted figure to be present verbatim in the citation sentences of `docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv` as landed; it is, and 0 stale `84198e7c9` mentions remain in that file.

An instrument defect found on the way: `tools/tools005-ci-record-any.mjs` had no retry, so the watcher for `b03a3d007` printed `WATCH_REFUSED` after 8 polls died on `gh` TLS resets while a direct run of the same census read green. The retry is in, the refused transcript ships as `gates/ci-watch-2512c.log`, and for the graded head the transcript `e2e-tmp/gates/ci-watch-2512d.log` reached `WATCH_DONE` at poll 15 with 0 polls lost to transient `gh` TLS resets.

TOOLS-005 stays **WIRED_WRITE**, not VERIFIED: the matrix row's acceptance still waits on an owner-side production witness, and `src/tests/apps` blobs are untouched by this PR.

### Machine record for the graded head, in full

A commit cannot carry a measurement of its own CI, so `ci/actions-runs-1f05c0cb2-probe.json` exists outside the tree it describes. It is pasted here so the green claim about `1f05c0cb2` has a machine record on the server, not only a filename:

```json
{
 "measured_utc": "2026-12-17T10:18:04.977Z",
 "instrument": "tools/tools005-ci-record-any.mjs over gh api actions/runs",
 "queries": [
  "branch=docs/tools005-landing-record-v2&per_page=50 filtered to head_sha"
 ],
 "head": "1f05c0cb2f764e8c537917f266e2ea4cb40009eb",
 "run_count": 2,
 "all_completed": true,
 "all_success": true,
 "workflow_names_seen": [
  "Client Typecheck",
  "ConstructionPM CI"
 ],
 "unit_gate_names_absent_on_this_head": [
  "ConstructionPM Web CI",
  "PostgreSQL Integration"
 ],
 "total_job_steps": 66,
 "all_jobs_have_steps": true,
 "runs": [
  {
   "name": "Client Typecheck",
   "status": "completed",
   "conclusion": "success",
   "attempt": 1,
   "event": "pull_request",
   "url": "https://github.com/consttruction-pm/consttruction-pm-platform/actions/runs/50026204340"
  },
  {
   "name": "ConstructionPM CI",
   "status": "completed",
   "conclusion": "success",
   "attempt": 1,
   "event": "pull_request",
   "url": "https://github.com/consttruction-pm/consttruction-pm-platform/actions/runs/50026204435"
  }
 ],
 "jobs": [
  {
   "run_id": 50026204340,
   "run": "Client Typecheck",
   "job": "typecheck (apps/client-sync)",
   "job_status": "completed",
   "conclusion": "success",
   "steps": 9
  },
  {
   "run_id": 50026204340,
   "run": "Client Typecheck",
   "job": "typecheck (apps/mobile)",
   "job_status": "completed",
   "conclusion": "success",
   "steps": 9
  },
  {
   "run_id": 50026204340,
   "run": "Client Typecheck",
   "job": "typecheck (apps/desktop)",
   "job_status": "completed",
   "conclusion": "success",
   "steps": 9
  },
  {
   "run_id": 50026204340,
   "run": "Client Typecheck",
   "job": "typecheck (apps/web)",
   "job_status": "completed",
   "conclusion": "success",
   "steps": 9
  },
  {
   "run_id": 50026204435,
   "run": "ConstructionPM CI",
   "job": "test (3.12)",
   "job_status": "completed",
   "conclusion": "success",
   "steps": 10
  },
  {
   "run_id": 50026204435,
   "run": "ConstructionPM CI",
   "job": "test (3.13)",
   "job_status": "completed",
   "conclusion": "success",
   "steps": 10
  },
  {
   "run_id": 50026204435,
   "run": "ConstructionPM CI",
   "job": "test (3.11)",
   "job_status": "completed",
   "conclusion": "success",
   "steps": 10
  }
 ]
}
```

Scope classification for the same head (`ci/actions-check-scope-1f05c0cb2.json`), one workflow per line:

- `ConstructionPM CI`: predicted_run=true
- `ConstructionPM Web CI`: predicted_run=false — pull_request declares 2 path patterns; 0 of this head's 55 changed paths match
- `Client Typecheck`: predicted_run=true
- `PostgreSQL Integration`: predicted_run=false — pull_request declares 102 path patterns; 0 of this head's 55 changed paths match

### Correction after the cross-check

The heading above first named `land-proof.json`, which is #2486's record (`pr=2486`, `squash_commit=10936dc0b`, `landed_delta_files=736`), not this merge's. That was a citation error in this comment, not a missing file, and it is fixed above. The record this table quotes:

```json
{
 "pr": 2512,
 "branch": "docs/tools005-landing-record-v2",
 "squash_commit": "92ad02a0358bb370a9e17a60aabdbd151691c526",
 "squash_parents": [
  "fd23c489082c4ba500285dec23aa95b3966d6326"
 ],
 "squash_is_single_parent": true,
 "main_before": "fd23c489082c4ba500285dec23aa95b3966d6326",
 "branch_tip": "1f05c0cb2f764e8c537917f266e2ea4cb40009eb",
 "merge_base": "10936dc0b5c985fad59128731798f805bcfe99a4",
 "tip_is_ancestor_of_squash": false,
 "shortstat": "55 files changed, 4017 insertions(+), 13 deletions(-)",
 "label": "main-before x branch-tip",
 "landed_delta_files": 55,
 "branch_delta_files": 55,
 "set_equality": true,
 "landed_not_in_branch": [],
 "branch_not_landed": [],
 "blob_identical": 54,
 "blob_differing": [
  "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"
 ],
 "merge_tree_oid": "ca17d5f77ce48162a6ffe0e25452ceacf71bde5b",
 "landed_tree_oid": "ca17d5f77ce48162a6ffe0e25452ceacf71bde5b",
 "tree_equality": true,
 "negative_control": {
  "label": "control: previous commit on the branch",
  "landed_delta_files": 55,
  "branch_delta_files": 47,
  "set_equality": false,
  "landed_not_in_branch": [
   "docs/qa/tools/v26-help-parity-audit/help-coverage-matrix.tsv",
   "docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv",
   "docs/workspace/evidence/tools005-summary-periods-2026-12-16/ci/actions-check-scope-b03a3d007.json",
   "docs/workspace/evidence/tools005-summary-periods-2026-12-16/ci/actions-runs-b03a3d007-probe.json",
   "docs/workspace/evidence/tools005-summary-periods-2026-12-16/gates/ci-watch-2512c.log",
   "docs/workspace/evidence/tools005-summary-periods-2026-12-16/gates/tools005-docs-pr-checks-b03a3d007.txt",
   "docs/workspace/evidence/tools005-summary-periods-2026-12-16/tools/tools005-ci-record-any.mjs",
   "docs/workspace/evidence/tools005-summary-periods-2026-12-16/tools/tools005-fix-witness-citation.mjs"
  ],
  "branch_not_landed": [],
  "blob_identical": 44,
  "blob_differing": [
   "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md",
   "docs/workspace/evidence/tools005-summary-periods-2026-12-16/summary.md",
   "docs/workspace/evidence/tools005-summary-periods-2026-12-16/tools/tools005-record-final-head.mjs"
  ],
  "merge_tree_oid": "f984a5085da773fcae75b180544fa6b99ac8b44a",
  "landed_tree_oid": "ca17d5f77ce48162a6ffe0e25452ceacf71bde5b",
  "tree_equality": false
 },
 "control_verdict": "control_rejected_as_expected",
 "areas": {
  "docs": 55
 },
 "lines": {
  "+": 4017,
  "-": 13
 },
 "measured_utc": "2026-12-17T10:32:41Z"
}
```

