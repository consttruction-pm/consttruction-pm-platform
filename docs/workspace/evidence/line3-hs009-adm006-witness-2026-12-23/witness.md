# HS-009 - ADM-006's walk becomes a CI witness, and the industry tab survives the save that measures it

Line 3 · Help parity and witness governance · 2026-12-23. Head `36fdf5654d147c1360b97972261b70c1749cd0e6` (the witnessed byte), PR #2748, branch
`feat/line3-hs009-adm006-witness`, rebased onto `59dfdfb9a` (HS-008). Companion to
`line3-hs008-artifact-dir-2026-12-23/`, which fixed the same class of defect in two harnesses whose only problem was a
directory name, and to the 2026-12-18 ADM-006 row this unit closes.

## What the row claimed and what the tree said

Matrix line 132 sat at `WIRED_WRITE` on a 2026-12-18 walk of `31d68e3ca` whose cell said two things that were true
then and are not now: that S7 had to be skipped because the served workspace painted no terminology label, and that
the row was `Not VERIFIED` because the activity surfaces still printed one neutral string. ADM-004h put the derived
pair in front of those surfaces (`workspace-activity-details.ts`:66, at the two sites this row once named as one neutral label (`:965`, `:1299`) through `industrySayArgs`), so both sentences
contradicted the tree while the row still carried them. Both are corrected in place rather than deleted, because the
2026-12-18 walk is the history of how the residual was found.

## The three measurements that made this a unit

**1. The tab was lost by the save that proves the row.** `onPreferencesSaved` clears the terminology snapshot and
starts `loadActiveOnlineHelpPreference`; that read lands inside the same frame as the notice paint, so the
Administration window remounts with fresh module state. Before this unit the walk re-clicked the rail after every
save. `pendingAdminTab` -> `rememberedAdminTab` -> `preserveAdminTabAcrossRender` now carries the tab the click
actually reached, which is the dialog's existing `initialTab` shape reached from the path a real save takes.

**2. The confirmation line lives under one frame.** `probe2` installed the harness's own `MutationObserver` before
`requestSubmit()`, then sampled `[data-admin-notice]` every 100 ms for 20 s: 200 samples, `live:""` on all of them,
while the observer held `["Preferences saved."]`, one `[data-administration-page]` host, its `innerHTML` flat at
3753 -> 3759 across the window (`probe2.log`). `Page.waitFor` polls at 100 ms (`preview-e2e.mjs:2158`), so the leg that
polled the node passed on luck at S4 and failed at S9 on the same byte. That is a flaky assert, not a witness. The leg
now asks what the client reported - text taken out of the mutation records, not re-queried from a node that may already
be gone - and publishes the lifetime in the artifact as `noticeLifetime` so the claim carries the window it was visible
in. The assertions did not soften: each save leg still requires the words and still reads the stored row back.

**3. The teardown had no exit door.** Its last line was `await chrome?.close?.().catch(() => {})`, and
`launchChrome` returns `{child, userDataDir, cdp, stop}` (`preview-e2e.mjs:2536-2541`) - there is no `close`, so
optional chaining short-circuited the whole expression into a no-op. Every walk printed its report and kept the loop
alive on the spawn pipes, which is the failure `preview-e2e.mjs:2462-2466` documents in its own words and which on the
shared runner spends a job timeout on a run that had already published its verdict. Three orphaned browsers later, the
teardown retires the tree the way the corpus does (`cdp.close()`, a bounded `stop()`, destroy the pipes) and ends with
`process.exit()` after the teardown and the serialisation - the side of the line `witness-boot.test.mjs:272` allows.
Proven cheaply before dispatch: with the preview dead, the harness returns `rc=1` in 17 s with the failed report still
written, instead of hanging.

## The witness

Dispatched through `.github/workflows/line5-browser-witness.yml` (`workflow_dispatch`,
`harness=adm006-industry-tab-v26.mjs`, `sha=36fdf5654d147c1360b97972261b70c1749cd0e6`, `ref_hint=feat/line3-hs009-adm006-witness`) - the workflow is
line 5's file and was not edited, only dispatched. Run **51225868919**, judged with the repository's own instrument:

```
FILE adm006-industry-tab-v26/36fdf5654-adm006-industry-tab.json verdict=GREEN status=passed scenarios=9 pass=9 fail=0 gitHead=36fdf5654 testedCodeSha=36fdf5654 capturedAt=2026-12-23T02:15:32.349Z
```

`gitHead` and `testedCodeSha` both name `36fdf5654d147c1360b97972261b70c1749cd0e6`; capturedAt `2026-12-23T02:15:32.349Z`. The register row is
`scenario-register-row-sync.mjs --apply`'s output over that artifact, after
`CB53_SYNC_CONTROL=1` printed `CONTROL PASS: all 7 planted falsifications were refused`, so no number in the row or in
this file was typed from memory. Local walk on the same byte, for reference and not as evidence: 9 legs, 9 pass / 0 fail,
every judged array empty, and the process now returns instead of holding the port (`walk7.log`, and
`noticeLifetime` above is what the walk published for the three save legs).

## Ledger movement, measured with the instruments that judge it

| Instrument | Before | After |
|---|---|---|
| register data rows (census convention) | 124 | 125 |
| `UNREGISTERED_BASELINE` | 12 | 11 |
| `UNWITNESSABLE_BASELINE` | 3 | 2 |
| `CI_CERTIFIABLE` | 21 | 22 |

Row counts are read from the rebased tree: `e166b8023` (row 93, `users-profile-assign-v26`) landed on main between the first stamp and this rebase, so this unit's own movement is 124 -> 125 rows, and the four baseline numbers above were re-read after the rebase rather than carried across it (`UNREGISTERED_BASELINE` 11, `UNWITNESSABLE_BASELINE` 2, `CI_CERTIFIABLE` 22, all unchanged by that commit).

Gates on the rebased byte: `node --test apps/web/e2e/witness-boot.test.mjs` 12/12 with the teardown-to-stamp window at
1946 (limit 2000); `pytest tests/test_witness_ci_boot_contract.py tests/test_e2e_harness_register_census.py -q`
27 passed; `npx tsc --noEmit` exit 0; the web build clean; 0 bare LF in every touched file.

## Booked, not fixed here

The sub-frame lifetime of `Preferences saved.` (fixing it means a second handover value through
`mountWorkspaceAdministrationPage` on a path no printed page asks a toast for); the Administration rail click that
strands a mounted window's `Reading project administration...` placeholder; the two remaining
`UNWITNESSABLE_BASELINE` names, which belong to CUBI-003 and SCH-006/line 2; `edit-replace-v26` and `page-setup-v26`
with HS-006's measured causes; and the 11 `UNBOOTABLE_BASELINE` names.
