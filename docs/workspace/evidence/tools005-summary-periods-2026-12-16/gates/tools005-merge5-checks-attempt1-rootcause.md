# merge-5 checks attempt 1 — two instrument defects, found by reading the transcript back

Attempt 1's transcript is kept unchanged as `gates/tools005-merge5-checks-attempt1-crash.txt` (with its
`.done` marker); `gates/tools005-merge5-checks.txt` is the re-run that the ledger cites.

The leg printed `MERGE5_CHECKS_EXIT=0` and bound cleanly (`delta_in_window=0`, `bound_head=c7767e09e`), and it is
green on everything it measured: registry `steps=57 contiguous=True`, `main_paths_missing=0`,
`markers_in_tracked_files=0`, migrations `78 passed, 45 skipped`, `SHORTCUT_CHECK_EXIT=0`, `TOOLBAR_CHECK_EXIT=0`,
`MATRIX_CHECK_EXIT=0`, `CITATIONS_EXIT=0`, `PROSE_SELFTEST_EXIT=0`, `PROSE_AUDIT_EXIT=0`. Two of its lines are
still wrong, and both are defects in this unit's instruments rather than results about the tree.

## 1. The carry step crashed and the leg still exited 0

```
node:fs:3020
    return binding.writeFileUtf8(
Error: ENOENT: no such file or directory, open 'C:\Users\SAAM FF\Documents\GitHub\cubi-util002c\C:\Users\SAAM FF\Documents\GitHub\cubi-util002c\docs\...\gates\tools005-merge5-carry.txt'
    at file:///.../tools/tools005-carry-proof.mjs:177:1
carry_exit=1
```

The writer did `writeFileSync(join(ROOT, outPath), lines)`. Every leg calls it with an absolute `$GATES/...`
path, so `join` produced `ROOT + ROOT-relative-garbage` and the file never appeared. `path.join` only prepends
when the second argument is relative; the merge-2/3/4 legs never exposed this because merge 4 ran the proof
through `CARRY_REUSE=1` and cited a standalone invocation that had passed a relative name.

Three consequences are recorded here rather than hidden. First, the crash happened *after* the scan (the corpus
load plus the per-path read classification had already run), so nothing was skipped except the write. Second,
the leg's exit code came from the brace group, not from the step: `tools005-merge5-checks.sh` has no `set -e`,
so a failing node step inside `{ ... } > "$OUT"` still yields `leg_exit=0`. The transcripts in this bundle are
therefore read by their in-log markers (`carry_exit=`, `MIGRATIONS_LEG_EXIT=`), which is what caught this.
Third, the same absolute-path call sits in `tools005-closeout-checks.sh:71` and `tools005-merge6-checks.sh:80`,
so the defect would have recursed into every later leg; the merge-4 leg avoided it only because that leg ran with
`CARRY_REUSE=1` (`tools005-merge4-checks.sh:81`) and cited a standalone invocation whose output argument was
ROOT-relative, where `join` happens to produce the correct path.

Repair: `outTarget()` uses the argument as given when it is absolute and resolves it against ROOT otherwise, and
the `--selftest` gained a second planted case — one absolute and one relative output path, refusing if either
lands anywhere but exactly where asked. `SELFTEST_EXIT=0` after it, printing
`selftest_paths: absolute_kept=true relative_resolved_to_root=true`. The header line the transcript stamps is
now `instrument=revision 3`.

## 2. `merge_commit` named merge 6, so the tree pair was incoherent

```
merge_commit=afae6502f parents=429a8dcd6 59a3d1a29 subject=Merge origin/main (59a3d1a29) ...
predicted_tree=93ae3444cba7fb32c5ff03398b33b2785ab189bf predicted_conflicted_paths=12
actual_tree=9b4e0448e710dab758935f92bab8b8cf1cbe8528
```

The step derived the merge as "the newest merge commit not reachable from `98d224a50`". That was correct when
merge 5 was the last merge; after merge 6 landed, the newest such merge is `afae6502f`, whose second parent is
`59a3d1a29` — so the transcript compared merge 5's predicted tree (12 conflicted paths) against **merge 6's**
actual tree and explained the difference with the conflict-marker note. The comparison it printed could not have
matched, and not because of the resolution.

Repair: the leg pins merge 5 by object (`MERGE5_COMMIT=0529ba6fc`) and asserts its parents before writing
anything — first parent `39561ffd3` (the pre-merge branch head), second parent exactly `$MAIN_NEW` — refusing
with `MERGE5_PIN_WRONG` if main's tip is not the merged side. Re-measured in attempt 2.

## What the timing line also settles

Attempt 1 ran `started=2026-12-16T20:11:57Z` to `finished=2026-12-16T20:15:40Z` — 3 minutes 43 seconds — with the
whole carry scan inside it. The merge-4 leg's note about this instrument ("takes ~15-20 minutes", and the two
earlier attempts that hit the harness cap at 25 and 28 minutes) describes revision 1, which re-opened every input
file per changed path. Revision 2 loads the corpus once: `gates/tools005-merge4-carry.txt` stamps
`corpus_files=1484+7 corpus_load_seconds=4.3 scan_seconds=30.3`. Re-running the proof inside a leg is therefore
cheap and the `CARRY_REUSE` shortcut is not needed here.
