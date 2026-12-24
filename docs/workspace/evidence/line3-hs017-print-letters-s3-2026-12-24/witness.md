# HS-017 - CB-42's harness-side half: print-letters stops asserting the absences the product filled

Line 3 / Help-and-coverage audit. Unit HS-017 rewrites `apps/web/e2e/print-letters-v26.mjs` S3 (and, once S3 could be
passed, S4) from the 2026-12-11 reading into the shipped Help-shaped reading, witnesses the rewrite in CI, and re-books
`print-letters-v26` from that leg's own artifact. No product file changed.

## 1. What was already measured, and by whom

`docs/workspace/evidence/cb42-print-letters-drift-2026-12-17/summary.md` censused five promised controls on head
`70f900421` and found four of them no longer absent: scaling (CB-29 `eaa91b13d`), the header band and the footer band
(CB-30 `f03b9526e`), and the Options tab plus the tab row (CB-31 `b5d7692d8`). Its DRIFT-COUNT was 4/5; the survivor was
the printer chooser, which stays K005's open call. CB-42 corrected the *register rows* for that drift and wrote, in
`docs/workspace/evidence/line3-hs012-harness-trio-2026-12-23/witness.md`, that "rewriting another unit's scenario
assertions is CB-42's harness-side half, not this unit's". HS-012 therefore shipped the harness booted and booked its
row `PARTIAL 2+1-3` on the red leg rather than quietly rewriting what the row would claim.

The red leg is line-5 run
[51281458996](https://github.com/consttruction-pm/consttruction-pm-platform/actions/runs/51281458996), whose
`first_failure` is still in the register: `S3: Error: ASSERTION_FAILED: a scaling control exists: 1 hit(s)`. The old
scenario asserted `scalingControls === 0`, `headerControls === 0`, `footerControls === 0`, `optionsControls === 0` and
`tabs.length === 0` above the comment "Recorded, not asserted away" - which is what asserting them away looks like.

## 2. What S3 now demands, and where each number comes from

The assertions read named controls off the live dialog instead of counting words, and every literal is the shipped
constant rather than a memory of a screenshot:

| claim | shipped source | witness |
| --- | --- | --- |
| scaling modes are exactly `percent|fit-pages|fit-timescale` | `workspace-page-setup.ts:78` (`PAGE_SETUP_SCALING_MODES`) | S3 `audit.scalingModes` |
| the four scaling fields exist | `workspace-dialogs.ts:4004,4017,4024,4038` | S3 `audit.scalingFields` |
| the tab row is exactly `page|margins|header|footer|options` | `workspace-page-setup.ts:511` (`PAGE_SETUP_TABS`), rendered at `workspace-dialogs.ts:4136` | S3 `audit.tabButtons` + `audit.panels` |
| the header and footer bands each own at least three fields | `workspace-dialogs.ts:1620` (`pageSetupBandPanel`) | S3 `audit.headerFields` / `audit.footerFields` |
| the Options tab carries its own controls | `workspace-dialogs.ts:1733` (`pageSetupOptionsPanel`) | S3 `audit.optionFields` |
| no printer chooser exists | CB-42's survivor line; `printerName`/`selectPrinter` are 0 in `apps/web/src` | S3 keeps `=== 0`, naming ENG-KEY-K005 |
| each tab actually switches | `workspace-desktop-shell.ts:3986` -> `syncPageSetupTab` (`workspace-dialogs.ts:1864`) | S3 clicks all five and reads the visible panel back |

A tab row that switches nothing is the CB-37 class of defect, so S3 presses every tab, requires its panel to become the
visible one and to hold `aria-selected` alone, and returns the dialog to the Page tab so the scenarios after it see the
surface they were written against. The printer absence stays an assertion rather than becoming a comment: the day a
chooser ships, this scenario refuses and ENG-KEY-K005's row moves with it, instead of the gap ageing the way the four
absences above did.

## 3. What S3 passing exposed - S4 was stale in the same row

`node`-syntax and the offline tests say nothing about the browser, so the rewrite was witnessed. Leg
[51489070074](https://github.com/consttruction-pm/consttruction-pm-platform/actions/runs/51489070074) on head
`6f8a611fe` came back red, but not where it had been red: **S1, S2 and S3 passed, and S4 failed** on
`the Page Setup dialog did not reopen 12s after OK`, with `exceptions=0 consoleErrors=0 apiFailures=0` - the app threw
nothing, it simply did not do what the scenario waited for.

The reason is in the shipped code. `workspace-desktop-shell.ts:4428` computes `keepOpen` from the submitter, and only a
button inside `[data-dialog-apply]` sets it; `main.ts:6367` reopens the dialog only when `keepOpen` is true, with the
comment "The reopen belongs to Apply alone. The shell closes the dialog before it notifies for every other button, so
reopening here undid OK: the press applied the contract and the dialog was on screen again in the same tick, which is
why OK looked ineffective". That is also what Help says: p.111 (`pages.txt:33745-33753`) lists `Default` and `Apply`
for this dialog and gives the keep-open sentence to Apply - "Apply: Click to see your selections without closing this
dialog box". S4 was written against the pre-fix product, where OK reopened; thirteen days of refusals at S3 hid the
fact that S4 had gone stale behind it.

S4 now asserts the close it can prove (`waitClosed`), keeps every stored-contract and no-API-write claim it already
made, and reads the paper back through `Alt-F, U`, which is how Help returns a user to this dialog. Default is the
deliberate exception: `workspace-desktop-shell.ts:3954` passes `keepOpen: true` for the page-setup reset, so S7 keeps
its `waitReopened`, and the shape test refuses the OK path specifically rather than the helper generally.
`waitReopened`'s own docstring said "after OK"; it now says which button reopens and after which one it must not be
called.

## 4. The witness legs

| leg | head | result |
| --- | --- | --- |
| [51489070074](https://github.com/consttruction-pm/consttruction-pm-platform/actions/runs/51489070074) | `6f8a611fe` (S3 rewritten) | S1,S2,S3 pass; S4 fail on the stale reopen wait |
| [51490654980](https://github.com/consttruction-pm/consttruction-pm-platform/actions/runs/51490654980) | `089a315d3` (S4 corrected) | S1-S8 all pass; booked in section 5 |

Local browser runs were not attempted: free physical memory on this workstation measured 1.38 GB against the witness
boot's 2.50 GB gate, and the park holds no built bundle (`apps/web/dist/web/src` is absent), which is the same condition
CB-42 recorded when it went docs-only. The leg is the witness, dispatched through line 5's own workflow
(`--ref feat/line3-hs017-print-letters-s3`, `sha` = the branch head, `harness=print-letters-v26.mjs` with the `.mjs`
suffix HS-016 recorded), and the row is booked from the artifact that leg publishes by
`scenario-register-row-sync.mjs --only=print-letters-v26 --apply` - never by hand.

## 5. The booking and the numbers it moved

Leg [51490654980](https://github.com/consttruction-pm/consttruction-pm-platform/actions/runs/51490654980) on head
`089a315d3` ended `success`: **8 scenarios, 8 pass / 0 fail**, `exceptions=[] consoleErrors=[] apiFailures=[]`,
`framesMissing=[]`, and its artifact stamps `gitHead = testedCodeSha = 089a315d30ebdc2fb438e8be33e32e7a0072772a`.
The row went through `scenario-register-row-sync.mjs --only=print-letters-v26 --apply` on that artifact, which refused
nothing and wrote `print-letters-v26 PARTIAL 2+1-3` -> `VERIFIED 8+0-8` with
`github-actions run 51490654980 (line5-browser-witness)`, keeping `test-side:stale-assertion-booked-cb42` in
`root_cause` and clearing the `first_failure` that had read `S3: Error: ASSERTION_FAILED: a scaling control exists`.

What the passing scenarios put in the artifact is the part worth recording, because those are the numbers S3 now
demands rather than the numbers this file predicts: `scalingModes = percent|fit-pages|fit-timescale` (3, the shipped
set), `scalingFields` 7, `headerFields` 9, `footerFields` 9, `optionsFields` 20, `tabs = page|margins|header|footer|options`
(5) with `tabLabels = Page, Margins, Header, Footer, Options`, and `tabSwitching = page=19, margins=16, header=17,
footer=17, options=22` visible controls - the row that shows the tab row is not decoration. `openGap` carries
`printer: 0`, and the ledger's own `noteMentions` still reports `printer: 1`, which is Help's printer sentence that
CUBI deliberately does not implement: `note` says "Help ties the available sizes to the installed printer; CUBI prints
through the browser, so it offers the paper names the print pass accepts".

S4's artifact closes the loop on the second reading: `closedAfterOk: true`, `cssBefore` A4 landscape / 10mm and
`cssAfter` `size: Legal portrait; margin: 20mm 15mm 20mm 15mm`, `apiWrites: [1, 1]` across the OK press - the contract
was stored locally and no API write happened - and `reopened: {size: Legal, orientation: portrait, margins:
20/15/20/15}` read back through `Alt-F, U`. S7's Default still reopens, so the exception in section 3 is witnessed on
both sides rather than argued.

## 5b. The ratchet this booking caught on itself

Moving the row moved HS-016's gate, in both directions. `--check` refused the freshly booked register with
`print-letters-v26 [VERIFIED] run 51490654980: primary-run-missing`, because `register-run-claims.json` is built from
the ids the register cites and the map predated this leg; `--fetch` on the branch fixes that, and the re-booked row is
only landable with the refreshed map beside it. The other consequence was intended: `tests/test_register_run_claim_gate.py`
pinned its red-run-disclosure falsification to `print-letters-v26` being `PARTIAL`, which was true when HS-016 shipped
and stopped being true the moment this unit re-booked it. The test now finds its target by the property the claim is
about - a row that is `PARTIAL` whose primary run did not conclude `success`, read from the register against the map,
currently `tools005-summary-periods-v26` on run 51484082146 - and refuses with a written reason if that class ever
empties. A pin that names one spec's momentary status is the same species of staleness this unit removed from S3, and
it is fairer to book the fix here than to leave it for the next leg to trip over.

The refreshed census, on this branch: `136 rows, 119 citations, 113 distinct runs, 47 rows cite no run, 0 cited runs
absent from the map`, `9 claims, 0 rows refusing`. The map is the same size it was, because the leg the row stopped
citing (`51281458996`) left it exactly as this leg (`51490654980`) entered - which is the property HS-016 wanted: the
map is a reading of the register, not a ledger of every run that ever happened. Tests as the branch lands: shape 6,
boot contract and harness census 39, run-claim gate 5 - `50 passed`.

## 6. The ratchet that keeps both readings honest

`tests/test_print_letters_s3_help_shape.py` - six tests, all offline - reads the harness and the product source and
refuses any disagreement: the five stale absences and `notOffered` cannot come back; exactly one `=== 0` may remain in
S3 and it must name `K005` and reach the artifact as `openGap`; the presence assertions must still be there by name;
the tab and scaling literals the scenario demands must equal `PAGE_SETUP_TABS` and `PAGE_SETUP_SCALING_MODES` as
exported today; every tab must still be pressed and the scenario must end on the Page tab; and S4 must not wait for a
reopened dialog while S7 still must. `tests/test_witness_ci_boot_contract.py` and
`tests/test_e2e_harness_register_census.py` were re-run against the change (39 passed) so the boot pins and the census
baseline still describe this harness.

HS-016's gate also has to see this leg: `register-run-claims.json` is built from the ids the register cites, so after
the row is re-booked the map is re-fetched on the branch, or the new booking itself refuses with
`primary-run-missing`. That is the ratchet working as designed rather than a step to skip, and section 5b records both
things it caught on this leg.
