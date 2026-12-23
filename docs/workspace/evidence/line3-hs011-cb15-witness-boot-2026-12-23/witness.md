# HS-011 - the CB-15 pair becomes a CI witness, and the judged runs read four defects nobody could see

Line 3 · Help parity and witness governance · 2026-12-23. The two CI runs record their own heads - `9db9492b8` (wizard)
and `2d74d8eb6` (organizations) - on branch `feat/line3-hs011-harness-boot` as it stood before this unit was rebased
onto `02d48e2e1`. The commit ids quoted below are the rebased ones (`1b4dd2f19`, `f53feb3e7`, `1550b2390`,
`cfbae063e`, `e4b4bdd6c`, `7dbc10562`), a one-to-one rewrite of the same seven patches; the rebase moved ids and not
bytes, which the register section below verifies.

Companion to `line3-hs005-rtl-witness-boot-2026-12-22/` (same conversion, one harness) and
`line3-hs009-adm006-witness-2026-12-23/` (same route to a scoreable row).

## What the two files were

Both CB-15 harnesses - `apps/web/e2e/report-wizard-v26.mjs` and `apps/web/e2e/report-organizations-v26.mjs` - sat in
two census pins at once. They resolved their target as `process.env.CUBI_PREVIEW_URL || "http://127.0.0.1:4198"`, so
a CI dispatch launched Chrome, polled a port nobody had opened and died before scenario one
(`PREVIEW_DID_NOT_START: fetch failed`, twice on CB-34); and neither called `stampWitnessReport`, so even a green
local walk serialised an artifact the verdict step refused with `[status_absent]`. A harness in that state cannot be
judged, which is also why nothing inside it was ever scored.

## The conversion, and what the census measures

Both now import `apps/web/e2e/witness-boot.mjs`, boot through `ensurePreview`, attach `baseUrl = witness.baseUrl`,
stamp before they write, release the preview inside `} finally {` before the stamp, and carry a module-level
`main().catch` release for a fatal raised before the teardown opens. Measured on `1b4dd2f19`: the register walks 134
`*-v26.mjs` files, 106 import the shared boot, 22 call `startManagedRuntime` directly, and 9 do neither - the nine
pinned in `UNBOOTABLE_BASELINE`, down from eleven. `UNREGISTERED_BASELINE` drops to nine for the same reason, and
both names join `CI_CERTIFIABLE` in `tests/test_witness_ci_boot_contract.py`, so `violations()` now measures empty
for them and the four boot rules guard them too.

Two tests were added rather than a diff to eyeball: `test_hs011_pair_boots_before_the_health_check_and_releases_before_the_verdict`
asserts the order boot → browser → health → cleanup → release → stamp → bytes on both files, and
`test_hs011_orders_break_on_the_mutations_they_describe` plants three mutants (release, stamp, cleanup moved past
their pair) plus a module-release deletion, requiring each to break exactly one comparison. The comparisons address
the teardown window with the four literals that occur exactly once in it, because a slice from `} finally {` to
end-of-file also covers the module release and the evidence copy.

## What the first judged runs read (four classes, all pre-existing)

1. **A stale rail-gate expectation.** Run 51258612381 died in wizard scenario 01 demanding that
   `tools.reports.groups` and `tools.reports.batch` be DISABLED with reason strings. Those expectations came from
   CB-15's first half (`57eaa9802`, #2288 - the flyout and the wizard); CB-15's second half (`c499e8708`, #2297)
   shipped both rows as stored contracts. `report-organizations-v26` scenario 01 asserts the same two rows are live
   and passes them on CI, so the fix requires liveness instead of a reason (`f53feb3e7`).
2. **Four dead `assert` helper calls.** The same run threw `TypeError: assert.deepEqual is not a function` at
   organizations `:676`/`:685` - the reorder leg has been dead on arrival since #2297 landed it - and after that was
   rewritten to the file's own two-argument form, run 51260843594 died one leg later on
   `assert.equal is not a function` (`:722`) with `assert.notEqual` waiting at `:726`. All four became string
   equality / inequality on the same claims (`f53feb3e7`, `cfbae063e`).
3. **A leg that asserted a routing the product no longer has.** Run 51262145771 passed 01-11 and timed out on
   `WAIT_TIMEOUT: publish announcement dialog` with no console error and no API failure. Tools ▸ Publish ▸ Project
   Web Site stopped opening that stub when line 4's PUB-001 landed the Project Web Site Publisher (`769a45aca`,
   PR #2606, matrix line 129 - `main.ts` calls `mountWorkspaceProjectWebsiteDialog`, at `:4705` on this base), and the two layout rows
   got their own registers (`workspace-dialogs.ts:3369`, `:3408`). Scenario 12 now requires each row to be enabled
   and visible in the flyout and each to open its own shipped window, with the announcement stub asserted absent
   (`e4b4bdd6c`). No line-4 file was touched.
4. **My own rewrite, caught the same way.** Run 51264748184 threw `ReferenceError: data is not defined` in
   `publishState`: `${JSON.stringify(PUBLISHER)} [data-pw-root]` splices a quoted string next to a bare token, which
   parses - `node --check` is clean - and only fails when executed as page script. One concatenated selector now
   (`7dbc10562`), and the class is caught off-tree: rebuilding `publishState` from the harness's own constants and
   refusing any `querySelector` argument that is not one balanced selector runs green here before the next dispatch.

## The dispatch contract, stated rather than changed

`.github/workflows/line5-browser-witness.yml` is line 5's file; this unit dispatched it and did not edit it. Two of
its refusals cost a run each and are recorded so line 3 does not repeat them: the `harness` input is matched against
the tree verbatim, so it needs the extension (`report-organizations-v26.mjs`, not `report-organizations-v26` -
run 51264371019 ended `HARNESS_NOT_ON_TARGET`), and it accepts exactly one name per dispatch, because a
space-separated list survives `names=("$DISPATCH_HARNESS")` and trips `REFUSE … unsafe characters` (run 51258337215).

## Register, verdicts, and what stays open

The `report-wizard-v26` and `report-organizations-v26` rows - the register's last two, appended after
`gantt-pan-zoom-v26` on the base this unit rebases onto - were authored as `0+0-0` / `pending:` and then rewritten by `node docs/qa/tools/v26-help-parity-audit/scenario-register-row-sync.mjs --apply` reading the downloaded
artifacts - wizard `VERIFIED 9+0-9` on run 51260815813, organizations `VERIFIED 13+0-13` on run 51265905565, each
with `gitHead == testedCodeSha == the witnessed head`. The branch was then rebased onto `02d48e2e1` (#2760's squash), which rewrites
those commit ids but not the witnessed bytes: on the rebased head `report-organizations-v26.mjs` is still blob
`fff8daa7c29a1a87b8c4d1602e87cbf8ef992b83` and `report-wizard-v26.mjs` still `557a22086c630b048d8e48dd8a45f9a4135aa1dd`,
identical to what the two artifacts carry, so each row describes the file as merged and nothing was re-scored after
the rebase. The instrument's own control mode was run over the new list:
`CB53_SYNC_CONTROL=1 … --only=report-organizations-v26` → "CONTROL PASS: all 7 planted falsifications were refused".

`tests/test_e2e_harness_register_census.py` and `tests/test_witness_ci_boot_contract.py` are 29/29 on this head. Still
pinned, still honest: `publish-layouts-v26` and `remote-exchange-v26` (dispatched, artifact not retained when the pin
was written), `account-password-v26` (needs `CONSTRUCTION_PM_POSTGRES_DSN`), `schedule-population-v26` (line 2's
report directory), and the remaining localhost-default names. One finding is booked rather than fixed, because it is
line 4's: `publishAnnouncementDialogMarkup` (`workspace-dialogs.ts:3266`) and the `dialog.publish-announcement`
command mapping (`workspace-desktop-shell.ts:400`, `:3535`) survive with no menu row routed to them after #2606, so
either the Publish rows should still reach the announcement or that markup is dead.
