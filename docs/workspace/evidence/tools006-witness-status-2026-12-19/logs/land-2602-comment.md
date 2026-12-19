## PR #2602 landed as `4af04b02e`

```
LEDGER GREEN pr=2602 checks=28 red=0 landed=4af04b02ec69e159ede22a2d2f0458ace5688ea6 tree=cefd96c6bfdfd35b674ee9ff50f07e2b3f835e06 predicted=cefd96c6bfdfd35b674ee9ff50f07e2b3f835e06 parent=0d38616371342322ff495fbbd4e36b4b0d90a22c
```

28 checks in the transcript, 0 FAIL lines, and the tree the instrument pinned before the merge is the tree main has now. The pre-merge pin recorded `state=OPEN`, `base=merge_base=0d3861637` and predicted tree `cefd96c6bfdfd35b674ee9ff50f07e2b3f835e06`, so the before/after pair is both in this comment rather than in memory.

| measured | value |
|---|---|
| gated head | `53c7212ad56692ec86048ce9f4d5768fb0514427` |
| landing parent (pinned base) | `0d38616371342322ff495fbbd4e36b4b0d90a22c` |
| merge-base at pin time | `0d38616371342322ff495fbbd4e36b4b0d90a22c` (equal to the base, so nothing had to be re-gated) |
| predicted tree | `cefd96c6bfdfd35b674ee9ff50f07e2b3f835e06` |
| tree of gated head 53c7212ad | `cefd96c6bfdfd35b674ee9ff50f07e2b3f835e06` |
| tree of 4af04b02e | `cefd96c6bfdfd35b674ee9ff50f07e2b3f835e06` |
| squash parent | `0d38616371342322ff495fbbd4e36b4b0d90a22c` - single parent |
| authored paths | 8 in the PR delta, 8 landing delta, all blob-equal |
| gated head an ancestor of main | no (squash), which is why the proof is tree equality |

## Authored paths, head blob vs landed blob

| path | head blob | landed blob | carried |
|---|---|---|---|
| `docs/workspace/evidence/tools006-witness-status-2026-12-19/logs/ci-note-head-49ca772d6.md` | `e4efe6cf11` | `e4efe6cf11` | yes |
| `docs/workspace/evidence/tools006-witness-status-2026-12-19/logs/ci-watch-2600-head-49ca772d6.log` | `9fbf873d28` | `9fbf873d28` | yes |
| `docs/workspace/evidence/tools006-witness-status-2026-12-19/logs/land-2600-pin.json` | `31ccde3efc` | `31ccde3efc` | yes |
| `docs/workspace/evidence/tools006-witness-status-2026-12-19/logs/land-2600-post.log` | `841f445847` | `841f445847` | yes |
| `docs/workspace/evidence/tools006-witness-status-2026-12-19/scope.md` | `388e72cde4` | `388e72cde4` | yes |
| `docs/workspace/evidence/tools006-witness-status-2026-12-19/scripts/mk-ci-note.cjs` | `972555fe31` | `972555fe31` | yes |
| `docs/workspace/evidence/tools006-witness-status-2026-12-19/scripts/mk-comment-final.cjs` | `8d6975875c` | `8d6975875c` | yes |
| `docs/workspace/evidence/tools006-witness-status-2026-12-19/scripts/verify-comment.cjs` | `baedd108bc` | `baedd108bc` | yes |

## Controls (so the equality above is a measurement, not a tautology)

- `OK   planted_tree_mismatch_is_detected: landed tree vs merge-base tree eba7f9cbcd157f2480aa9dd295ff09919991a4d0 reports inequality`
- `OK   planted_blob_mismatch_is_detected: changed path docs/workspace/evidence/tools006-witness-status-2026-12-19/logs/ci-note-head-49ca772d6.md: landed e4efe6cf11cec2893a1207ac834b2b48daba6dd7 vs planted pre-change ABSENT`

## Workflow checks on `53c7212ad`

Read from the `check-runs` payload, not from a shell counter.

| check | status | conclusion |
|---|---|---|
| Vercel Preview Comments | completed | success |
| typecheck (apps/desktop) | completed | success |
| typecheck (apps/web) | completed | success |
| typecheck (apps/client-sync) | completed | success |
| test (3.12) | completed | success |
| typecheck (apps/mobile) | completed | success |
| test (3.13) | completed | success |
| test (3.11) | completed | success |

Non-green check runs: none; 8 of 8 completed green.

## Commit statuses on the same head

Combined state: `failure` (the combined value folds the side projects below; the preview that matters here is its own row).

| context | state | description |
|---|---|---|
| Vercel – cubi-web-preview | success | Deployment has completed |
| Vercel – consttruction-pm-platform-web | failure | Deployment failed. |
| Vercel – consttruction-pm-platform-public | failure | Deployment failed. |

Preview: `Vercel – cubi-web-preview` = success - Deployment has completed.

The remaining red statuses are `Vercel – consttruction-pm-platform-web` and `Vercel – consttruction-pm-platform-public`. They are account/project state, not this diff: the same contexts are red on line 1's code head #2601 `0f959228d` and on #2355 `25eedc3e9`, neither of which touches this evidence directory, and this PR changes documentation under one directory only.

## Watcher log for the gated head

This head's poller parses the payload fields with node instead of the trailing-pipe subtraction that mis-counted `49ca772d6` (disclosed in `scope.md`), so its own `red=` field is trustworthy here; it ends `ALL_WORKFLOWS_GREEN`.

<details><summary>raw poll lines</summary>

```
=== poll 1 22:54:12Z runs=8 completed=1 pending=7 green=1 red=0 | combined=failure Vercel – cubi-web-preview=success:Deployment has completed ; Vercel – consttruction-pm-platform-web=failure:Deployment failed. ; Vercel – consttruction-pm-platform-public=failure:Deployment failed.
=== poll 2 22:56:23Z runs=8 completed=5 pending=3 green=5 red=0 | combined=failure Vercel – cubi-web-preview=success:Deployment has completed ; Vercel – consttruction-pm-platform-web=failure:Deployment failed. ; Vercel – consttruction-pm-platform-public=failure:Deployment failed.
=== poll 3 22:57:33Z runs=8 completed=5 pending=3 green=5 red=0 | combined=failure Vercel – cubi-web-preview=success:Deployment has completed ; Vercel – consttruction-pm-platform-web=failure:Deployment failed. ; Vercel – consttruction-pm-platform-public=failure:Deployment failed.
=== poll 4 22:58:43Z runs=8 completed=5 pending=3 green=5 red=0 | combined=failure Vercel – cubi-web-preview=success:Deployment has completed ; Vercel – consttruction-pm-platform-web=failure:Deployment failed. ; Vercel – consttruction-pm-platform-public=failure:Deployment failed.
=== poll 5 23:00:10Z runs=8 completed=5 pending=3 green=5 red=0 | combined=failure Vercel – cubi-web-preview=success:Deployment has completed ; Vercel – consttruction-pm-platform-web=failure:Deployment failed. ; Vercel – consttruction-pm-platform-public=failure:Deployment failed.
=== poll 6 23:01:49Z runs=8 completed=5 pending=3 green=5 red=0 | combined=failure Vercel – cubi-web-preview=success:Deployment has completed ; Vercel – consttruction-pm-platform-web=failure:Deployment failed. ; Vercel – consttruction-pm-platform-public=failure:Deployment failed.
=== poll 7 23:03:00Z runs=8 completed=5 pending=3 green=5 red=0 | combined=failure Vercel – cubi-web-preview=success:Deployment has completed ; Vercel – consttruction-pm-platform-web=failure:Deployment failed. ; Vercel – consttruction-pm-platform-public=failure:Deployment failed.
=== poll 8 23:04:28Z runs=8 completed=6 pending=2 green=6 red=0 | STATUS_FLAKY
=== poll 9 23:05:32Z runs=8 completed=6 pending=2 green=6 red=0 | combined=failure Vercel – cubi-web-preview=success:Deployment has completed ; Vercel – consttruction-pm-platform-web=failure:Deployment failed. ; Vercel – consttruction-pm-platform-public=failure:Deployment failed.
=== poll 10 23:06:38Z runs=8 completed=6 pending=2 green=6 red=0 | combined=failure Vercel – cubi-web-preview=success:Deployment has completed ; Vercel – consttruction-pm-platform-web=failure:Deployment failed. ; Vercel – consttruction-pm-platform-public=failure:Deployment failed.
=== poll 11 23:07:42Z runs=8 completed=6 pending=2 green=6 red=0 | combined=failure Vercel – cubi-web-preview=success:Deployment has completed ; Vercel – consttruction-pm-platform-web=failure:Deployment failed. ; Vercel – consttruction-pm-platform-public=failure:Deployment failed.
=== poll 12 23:08:46Z runs=8 completed=6 pending=2 green=6 red=0 | combined=failure Vercel – cubi-web-preview=success:Deployment has completed ; Vercel – consttruction-pm-platform-web=failure:Deployment failed. ; Vercel – consttruction-pm-platform-public=failure:Deployment failed.
=== poll 13 23:09:49Z runs=8 completed=6 pending=2 green=6 red=0 | combined=failure Vercel – cubi-web-preview=success:Deployment has completed ; Vercel – consttruction-pm-platform-web=failure:Deployment failed. ; Vercel – consttruction-pm-platform-public=failure:Deployment failed.
=== poll 14 23:11:13Z API_FLAKY | combined=failure Vercel – cubi-web-preview=success:Deployment has completed ; Vercel – consttruction-pm-platform-web=failure:Deployment failed. ; Vercel – consttruction-pm-platform-public=failure:Deployment failed.
=== poll 15 23:12:28Z API_FLAKY | combined=failure Vercel – cubi-web-preview=success:Deployment has completed ; Vercel – consttruction-pm-platform-web=failure:Deployment failed. ; Vercel – consttruction-pm-platform-public=failure:Deployment failed.
=== poll 16 23:13:40Z API_FLAKY | combined=failure Vercel – cubi-web-preview=success:Deployment has completed ; Vercel – consttruction-pm-platform-web=failure:Deployment failed. ; Vercel – consttruction-pm-platform-public=failure:Deployment failed.
=== poll 17 23:14:33Z runs=8 completed=8 pending=0 green=8 red=0 | combined=failure Vercel – cubi-web-preview=success:Deployment has completed ; Vercel – consttruction-pm-platform-web=failure:Deployment failed. ; Vercel – consttruction-pm-platform-public=failure:Deployment failed.
ALL_WORKFLOWS_GREEN runs=8 completed=8 pending=0 green=8 red=0
PR2602_WATCHER_DONE 23:14:34Z
```

</details>

<details><summary>raw landing-proof transcript (land-pr.cjs, post phase)</summary>

```
OK   pr_head_is_gated_commit: pr head 53c7212ad56692ec86048ce9f4d5768fb0514427 gated 53c7212ad56692ec86048ce9f4d5768fb0514427
OK   landing_parent_pinned: main was 0d38616371342322ff495fbbd4e36b4b0d90a22c when the prediction was taken
OK   main_moved_off_parent: main is now 4af04b02ec69e159ede22a2d2f0458ace5688ea6
OK   landed_tree_equals_prediction: tree(origin/main)=cefd96c6bfdfd35b674ee9ff50f07e2b3f835e06 predicted=cefd96c6bfdfd35b674ee9ff50f07e2b3f835e06
OK   changed_paths_are_exactly_the_landing_delta: landed=8 predicted=8
OK   pr_content_in_main docs/workspace/evidence/tools006-witness-status-2026-12-19/logs/ci-note-head-49ca772d6.md: head e4efe6cf11cec2893a1207ac834b2b48daba6dd7 landed e4efe6cf11cec2893a1207ac834b2b48daba6dd7
OK   pr_content_in_main docs/workspace/evidence/tools006-witness-status-2026-12-19/logs/ci-watch-2600-head-49ca772d6.log: head 9fbf873d28017b38dd46df8140ab56c7f7ac65d0 landed 9fbf873d28017b38dd46df8140ab56c7f7ac65d0
OK   pr_content_in_main docs/workspace/evidence/tools006-witness-status-2026-12-19/logs/land-2600-pin.json: head 31ccde3efc1e593283a089fac5428b4ff6ebbbcc landed 31ccde3efc1e593283a089fac5428b4ff6ebbbcc
OK   pr_content_in_main docs/workspace/evidence/tools006-witness-status-2026-12-19/logs/land-2600-post.log: head 841f445847a110a0bf61f63529cdf60376c7d980 landed 841f445847a110a0bf61f63529cdf60376c7d980
OK   pr_content_in_main docs/workspace/evidence/tools006-witness-status-2026-12-19/scope.md: head 388e72cde413af1c98e3a9b32a4a8148b8b2a423 landed 388e72cde413af1c98e3a9b32a4a8148b8b2a423
OK   pr_content_in_main docs/workspace/evidence/tools006-witness-status-2026-12-19/scripts/mk-ci-note.cjs: head 972555fe311e7070a41346bc0f97ab3c10877c69 landed 972555fe311e7070a41346bc0f97ab3c10877c69
OK   pr_content_in_main docs/workspace/evidence/tools006-witness-status-2026-12-19/scripts/mk-comment-final.cjs: head 8d6975875c631a5a8068a80c16e2d545b66e4b74 landed 8d6975875c631a5a8068a80c16e2d545b66e4b74
OK   pr_content_in_main docs/workspace/evidence/tools006-witness-status-2026-12-19/scripts/verify-comment.cjs: head baedd108bc1d66b2f40bb9bba7282a657edf600b landed baedd108bc1d66b2f40bb9bba7282a657edf600b
OK   predicted_blob_carried docs/workspace/evidence/tools006-witness-status-2026-12-19/logs/ci-note-head-49ca772d6.md: predicted e4efe6cf11cec2893a1207ac834b2b48daba6dd7 landed e4efe6cf11cec2893a1207ac834b2b48daba6dd7
OK   predicted_blob_carried docs/workspace/evidence/tools006-witness-status-2026-12-19/logs/ci-watch-2600-head-49ca772d6.log: predicted 9fbf873d28017b38dd46df8140ab56c7f7ac65d0 landed 9fbf873d28017b38dd46df8140ab56c7f7ac65d0
OK   predicted_blob_carried docs/workspace/evidence/tools006-witness-status-2026-12-19/logs/land-2600-pin.json: predicted 31ccde3efc1e593283a089fac5428b4ff6ebbbcc landed 31ccde3efc1e593283a089fac5428b4ff6ebbbcc
OK   predicted_blob_carried docs/workspace/evidence/tools006-witness-status-2026-12-19/logs/land-2600-post.log: predicted 841f445847a110a0bf61f63529cdf60376c7d980 landed 841f445847a110a0bf61f63529cdf60376c7d980
OK   predicted_blob_carried docs/workspace/evidence/tools006-witness-status-2026-12-19/scope.md: predicted 388e72cde413af1c98e3a9b32a4a8148b8b2a423 landed 388e72cde413af1c98e3a9b32a4a8148b8b2a423
OK   predicted_blob_carried docs/workspace/evidence/tools006-witness-status-2026-12-19/scripts/mk-ci-note.cjs: predicted 972555fe311e7070a41346bc0f97ab3c10877c69 landed 972555fe311e7070a41346bc0f97ab3c10877c69
OK   predicted_blob_carried docs/workspace/evidence/tools006-witness-status-2026-12-19/scripts/mk-comment-final.cjs: predicted 8d6975875c631a5a8068a80c16e2d545b66e4b74 landed 8d6975875c631a5a8068a80c16e2d545b66e4b74
OK   predicted_blob_carried docs/workspace/evidence/tools006-witness-status-2026-12-19/scripts/verify-comment.cjs: predicted baedd108bc1d66b2f40bb9bba7282a657edf600b landed baedd108bc1d66b2f40bb9bba7282a657edf600b
OK   untouched_authored_paths_were_already_on_main: 0 authored path(s) unchanged by the landing: (none)
OK   planted_tree_mismatch_is_detected: landed tree vs merge-base tree eba7f9cbcd157f2480aa9dd295ff09919991a4d0 reports inequality
OK   planted_blob_mismatch_is_detected: changed path docs/workspace/evidence/tools006-witness-status-2026-12-19/logs/ci-note-head-49ca772d6.md: landed e4efe6cf11cec2893a1207ac834b2b48daba6dd7 vs planted pre-change ABSENT
OK   landing_is_squash_with_one_parent: parents(origin/main)=0d38616371342322ff495fbbd4e36b4b0d90a22c
OK   landing_parent_is_the_pinned_base: parent=0d38616371342322ff495fbbd4e36b4b0d90a22c pinned=0d38616371342322ff495fbbd4e36b4b0d90a22c
OK   gated_head_is_non_ancestor: merge-base --is-ancestor 53c7212ad 4af04b02e -> false
OK   pr_closed_as_merged: state=MERGED mergedAt=2026-12-19T23:18:17Z mergeCommit=4af04b02ec69e159ede22a2d2f0458ace5688ea6
LEDGER GREEN pr=2602 checks=28 red=0 landed=4af04b02ec69e159ede22a2d2f0458ace5688ea6 tree=cefd96c6bfdfd35b674ee9ff50f07e2b3f835e06 predicted=cefd96c6bfdfd35b674ee9ff50f07e2b3f835e06 parent=0d38616371342322ff495fbbd4e36b4b0d90a22c
```

</details>
