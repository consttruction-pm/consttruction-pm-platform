# Line 5 — closure envelope (command bar, toolbars, menus, command paths)

This file defines what "line 5 is closed" means and what is still open at the moment it was written. It is not a
journal of delivered units — that is `docs/audit/fix-log-commandbar.md` — and it is not a ledger: the four ledgers
below belong to the audit line and this file only reads them. What it adds is the one claim no single unit can
make on its own: every Help surface inside line 5's boundary sits in a closed disposition, and the rows that stay
open carry the reason, the dependency and (where it exists) the decision that would move them.

Boundary, from the journal: the per-window command bar and rail toolbars, the menu bar and its submenus, the icon
and hot-key/command paths, right-click menus, the clipboard commands, and the filter/search/display-setting
command paths. Grid/Gantt rendering, activity/WBS semantics, the Details pane, and server contracts for schedulers,
permissions and enterprise data are outside it.

## Status at `cad93a750` (CB-55's squash), re-run green on `288b0b359`

| ledger | rows | closed | still open, with a recorded reason |
| --- | --- | --- | --- |
| `CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.tsv` | 136 | 96 VERIFIED + 29 DOCUMENTED DIVERGENCE | 11 BLOCKED |
| `CUBI_V26_CONTEXT_MENU_MATRIX_2026-12-01.tsv` | 193 | 180 VERIFIED + 4 DOCUMENTED DIVERGENCE | 9 BLOCKED |
| `CUBI_V26_SHORTCUT_SEARCH_MATRIX_2026-12-01.tsv` | 52 | 44 VERIFIED + 8 DOCUMENTED DIVERGENCE | — |
| `docs/qa/tools/v26-help-parity-audit/toolbar-verdicts.tsv` | 139 | 84 MATCH + 27 PARTIAL + 5 DOCUMENTED_DIVERGENCE | 16 GAP, 6 ENTERPRISE_SCOPE, 1 P6_DESKTOP_ONLY |
| `docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv` (line-5 rows) | 12 | 11 VERIFIED with CI witness + 1 PARTIAL by design | — |

The check that holds this table true is `docs/qa/tools/v26-help-parity-audit/line5-closure-census.mjs`:

```
census keyboard=136 ({"VERIFIED":96,"BLOCKED":11,"DOCUMENTED DIVERGENCE":29}) context=193
({"VERIFIED":180,"BLOCKED":9,"DOCUMENTED DIVERGENCE":4}) search=52 ({"VERIFIED":44,"DOCUMENTED DIVERGENCE":8})
census toolbar=139 ({"MATCH":84,"ENTERPRISE_SCOPE":6,"PARTIAL":27,"GAP":16,"DOCUMENTED_DIVERGENCE":5,"P6_DESKTOP_ONLY":1})
register=80 rows, line-5 verified=11 partial=1 zero-scenario=2
GREEN: line 5's four ledgers and its witness rows are in the closed dispositions this census pins
```

It pins the totals, the exact BLOCKED sets, the reason-bearing requirement on every open row, the eleven CI
witnesses (run id, counters, scenario triple) and the two zero-scenario register rows line 5 does not own. Its
control (`LINE5_CENSUS_CONTROL=1`) plants six falsifications — a blanked status, an unknown status, a BLOCKED row
that lost its reason, a MATCH row with neither command nor reason, a line-5 row that lost its CI evidence, a
scenario triple that disagrees with its counters — and requires each to be refused: `CONTROL PASS: all 6 planted
falsifications were refused`.

## CB-58 (2026-12-21): the envelope reopens, and thirteen rows are artifact-scored

The owner transferred 22 rows of line 3's queue to line 5 on 2026-12-20 (`D:\Temp\l3-audit-20261220\REPORT-l3-split-2026-12-20.md`),
so this file's "closed" claim is bounded by that date: the four ledgers above are still in the dispositions the census
pins, and line 5's work is not finished. What CB-58 changes is the witness half of item 1 of that share (WS-002…WS-006).

Two rows the owner named — `workspace-window-tabs-v26` (WS-004) and `activity-multi-select-v26` (WS-006) — were the
last line-5 rows cited from a hand-written local log, and `toolbars-v26`, `toolbar-rails-v26`, `context-menus-v26`
were still pinned to heads that predate CB-58's edit of the shared boot. All five are now scored from downloaded
Actions artifacts on one head, `4dd84a996d38d58e0f1d176bbd9aadb70712afe2`, each judged GREEN by the committed gate:

| harness | Actions run | scenarios | pass / fail |
| --- | --- | --- | --- |
| `workspace-window-tabs-v26` | 50697601965 | 12 | 12 / 0 |
| `activity-multi-select-v26` | 50697601965 | 9 | 9 / 0 |
| `toolbars-v26` | 50697644153 | 15 | 15 / 0 |
| `toolbar-rails-v26` | 50698983191 | 28 | 28 / 0 |
| `context-menus-v26` | 50698993038 | 95 | 95 / 0 |

The register rows were rewritten only by `scenario-register-row-sync.mjs --apply` reading those artifacts, the census
re-pinned in the same PR to thirteen artifact-scored rows, and the bundle `docs/workspace/evidence/line5-cb58-ws002-006-ci-witness-2026-12-21/`
carries the reports, logs, gate transcripts, control outputs and sha256 digests so the claim survives the 30-day
Actions retention. Re-run on CB-58's tree, the census prints `register=80 rows, line-5 verified=13 partial=1
zero-scenario=2` over the same four ledger totals and stays `GREEN`, with its control still
`CONTROL PASS: all 6 planted falsifications were refused`.

Three instruments were hardened here because a witness is only worth what its own control falsifies.
`scenario-contract-parity.mjs` was planting an inverted operator inside a failure message, where the parity gate
cannot see it, so the mutation now searches the recorded condition and moves to the next mirrored observation when a
condition holds no comparison; it answers `CONTROL PASS: all 29 planted mutants … across 10 harnesses`.
`scenario-register-row-sync.mjs` capped its note column at one superseded claim — a row re-scored by CB-55 and again
by CB-58 would otherwise accumulate a `Previously:` chain nobody reads — and plants a three-level note to prove the
cap, answering `CONTROL PASS: all 6 planted falsifications were refused`. `apps/web/e2e/witness-boot.test.mjs` grew
the magic-port clause, the boot-shape and recorder rules and a pinned late-release debt list, and reads 10/10.

No row of the window matrix was promoted to VERIFIED on this evidence, and that is deliberate rather than
incomplete: `4dd84a996` is a PR-head commit that a squash-merge leaves unreachable from `main`, so a VERIFIED stamped
from its artifact would cite a tree no later reviewer can check out. §2.1 of the matrix records the witness and the
stale local-log pointers are restamped with run ids; the status words stay where the audit line put them, and
WS-003's "Baselines disabled" wording is handed to that line as a narrowing candidate (rail-23 passes with
`hasSection=true, captureLabel="Capture baseline", baselineReadModel=true`) instead of being edited from another line.

## WS-009 (2026-12-21): the language claim in the matrix became a count, and three witness runs died before one lived

Item 2 of the owner's transfer is WS-009 — "RTL/LTR and eight-language coverage" on the command surfaces, matrix line
39, 1.5 working days. The row had carried that phrase since it opened and nothing in the repository could say what it
was worth: `workspace-localization.ts` registers ten locales, Help v26 lists five languages, engineering-v26 Ch.14
says the setting controls "menus, dialog boxes, and messages", and no instrument had ever counted what a locale can
actually render on a command surface. This unit counts it, and the counting found two routing defects rather than two
translation gaps.

`apps/web/src/bootstrap-labels.ts` resolved the launch dialog's labels in a text pack that ships no `bootstrap.*` key,
so it returned the English baseline for every locale while the six shipped interface catalogs (ru, fr, ja, ko, ar, tr —
581 entries each) already named 69-71 of the dialog's 122 labels. `apps/web/src/workspace-toolbars.ts` returned
`WORKSPACE_TOOLBAR_LABELS.en[group]` on any miss, and every Turkish rail family is a miss, so the whole band rendered
English although the Turkish catalog names nine of eleven families. Both now fall through `translateWorkspaceUiText`,
whose chain is verified pack → inline Persian → shared sentence table → interface catalog → English.

`apps/web/src/command-surface-locale-coverage.test.ts` (new) lifts every `en:`/`fa:` pair and every
`translateWorkspaceUiText(locale, …)` call out of the shipped modules — not a fixture list — and reports what the
resolver returns on the tree it runs on. 572 `en`/`fa` command-surface pairs; Persian carries a distinct form for every
one of them except the two the file names by reason (`—` and `OBS…`); the other eight locales resolve 120-142 of 351
shell labels — the six catalog locales 139-142, German and Chinese 120 and 121, because those two route through the
shared sentence table rather than a catalog — 44-53 of 195 toolbar commands and 4-5 of 26 register commands. Floors are
absolute (measured minus three, minus one on the 26-label register surface) so a locale losing reachability turns the
suite red instead of shipping quietly. 15/15 with `apps/web/src/bootstrap-labels.test.ts` on `911e67f80`.

WS-009 is also the first unit whose witness had to be re-dispatched after going red — three times, and all three
failures were the harness's own rather than the product's. After that it was re-run four more times on green heads
because the branch and `main` moved under it, and one further dispatch (50736763377) died on the input rather than the
harness: `harness=command-surface-locale-v26` without `.mjs`, which the plan step reads as a harness that is not on
the target. That is the cost of a witness that names a commit id, and the reason each move below was measured rather
than argued:

| run | head | verdict | what it proved |
| --- | --- | --- | --- |
| 50712871813 | `14176f7ee` | RED 1 / 0 pass / 1 fail | `loginToPicker` wrote a persona selector with nested quotes inside a template literal — an unterminated string that no local tool parses, because no local build serves this app |
| 50716737548 | `2a2c72ade` | RED 4 / 3 pass / 1 fail | scenarios 00-02 walked the served DOM (login, picker, Russian catalog) and 03 refused: the planner persona is served **7** menu triggers, not 8, because `workspace-desktop-shell.ts:1985-1988` pushes administration only on the server-issued `caps.canAdminister` |
| 50721724531 | `0aad921fe` | RED 4 / 3 pass / 1 fail | a shared helper handed `page.evaluate` the body `({...})()`, which is valid JavaScript that calls an object literal — a `TypeError`, with no syntax error anywhere for a compile gate to find |
| 50723175008 | `3cdac0d12` | GREEN 12 / 12 pass / 0 fail | the catalog locales reach the served DOM, Persian mirrors the shell, Turkish paints the rail band from its own catalog, and the census scenario fails if a locale loses the reachability it claims — **superseded by the next row** |
| 50728837650 | `e1ba9d42b` | GREEN 12 / 12 pass / 0 fail | the same witness on the head the PR carried after the rebase onto `547a4c054`, which run 50723175008 had made unreachable — an attestation the ledger cannot rest on. All nine screenshots and the measured cells are byte-identical to that run's, so the rebase moved the commit id and not the behaviour — **superseded by the next row** |
| 50737193353 | `f434a432d` | GREEN 12 / 12 pass / 0 fail | the first witness over `origin/main` merged into the branch. `#2641` had changed `src/construction_pm/preview/runtime.py` — the runtime this workflow boots to serve the page — and added an admin surface, so re-attesting `e1ba9d42b` onto a newer head would have been an argument about code that had never been served together. The run is the measurement: identical nine frames and an identical scenario payload to 50728837650 (`verdicts.txt` §5) — **superseded by the next row** |
| 50741115792 | `294eb595a` | GREEN 12 / 12 pass / 0 fail | `origin/main` moved a second time (#2643, #2636) and the branch merged it, which is the head the PR carries. The same comparison, the same result: nine frames and the scenario payload byte-identical to 50737193353. `scripts/ws009-surface-diff.mjs` turns the "nothing the harness measures moved" sentence into a command — 15 of 15 measured files identical between the two merge heads, `SURFACE OK`, and an exit 1 against `0aad921fe` — **superseded by the next row** |
| 50744663156 | `911e67f80` | GREEN 12 / 12 pass / 0 fail | `origin/main` moved a third time (#2644, #2635) and the branch merged it. The measured tier still matched — 15 of 15 — and the tool refused anyway on five *built* modules, because #2635 changed `apps/web/src/main.ts` and the workflow runs `npm run build` before it boots the preview, so the page under test was composed from different bytes. That refusal is the instrument doing its job on a case the file list would have passed: nine frames and the scenario payload are byte-identical to 50741115792 anyway (`verdicts.txt` §5), which is the measurement rather than the guess |

Two of those classes are now caught before a dispatch burns a serialised witness slot. `ws009-check-eval-bodies.mjs`
extracts and compiles every literal `page.evaluate` body of a harness (12 bodies / 0 syntax errors here, plus nine
harnesses already witnessed green in CI as controls — an interpolation inside a quoted selector initially stubbed to a
double-quoted string and produced a false red on `toolbar-rails-v26`, which is why the controls exist; the same gate
later called `wbs-hierarchy-v26` broken twice over one nested template, once by truncating the capture at the inner
backtick and once by standing a quoted token where the interpolation expands to a whole `key: value,` pair, so an
interpolation is now stubbed three ways and only counted as an error when every shape fails to parse).
`ws009-run-eval-bodies.mjs` goes further and executes each body against a fake DOM, catching the `({...})()` class
that compiles cleanly: it fires on all three planted mutants and on line 219 of the harness as it stood at
`0aad921fe`, printing the same `TypeError` CI printed, while the compile gate over that identical file returns clean.
It is a crash gate and not a behaviour gate — unknown properties resolve to a permissive callable, so a body can pass
it and still assert the wrong thing about a real page, which is what the CI witness remains for. Both gates were then
run over all nine CI-green harnesses together rather than one at a time: 210 bodies, 0 syntax errors and 0 runtime
errors, while the planted file (`scripts/`-adjacent, six bodies) reports exactly its two broken outer bodies and the
called object literal. A gate that cannot fail on a defect it was written for is not evidence.

Register and census: `command-surface-locale-v26` was added to `scenario-register-row-sync.mjs`'s harness set and given
a pending row, the census was re-pinned to it, and the census then refused that ledger — 5 findings, `exit=1` — while
the row was un-attested, which is the proof that the pin is live rather than decorative. The row was written only after
the artifact was downloaded, and prints `register=81 rows, line-5 verified=14 partial=1 zero-scenario=2` over the same
four ledger totals with `GREEN` and `CONTROL PASS: all 6 planted falsifications were refused`. The sync's note column
also changed here: a row with no prior claim is written as "New harness witnessed in CI", because calling a first
attestation a "Scenario conversion" sends a reviewer looking for a superseded claim that never existed. The rebase
moved that attestation, so the row was rewritten from the pending state rather than patched: the pending row was
restored in a scratch copy, the tool proposed from the new artifact (`head=e1ba9d42b run=50728837650`, `refusals=0`),
`--apply` wrote it, and the census went GREEN over it with its control mode still refusing 6/6. The three merges of main moved
it again, and each one was a genuine re-score rather than a first attestation: the input was the committed register, and
`chainHistory` did what it is for — the note now reads "Scenario conversion witnessed in CI on 911e67f80 … Previously:
Scenario conversion witnessed in CI on 294eb595a …", one level deep, with the older claims dropped by the cap rather
than hand-pruned, and `logs/register-sync.txt` shows the proposal, the write, the 6 controls, and a check that the
rows this unit does not own did not move. The census stayed GREEN across all of it, because re-attestation moves a head
and a run id, not a count. Bundle:
`docs/workspace/evidence/line5-ws009-command-surface-locale-2026-12-21/` carries the report, the harness log, both gate
transcripts, the measurement log, `verdicts.txt`, `controls.txt` and sha256 digests, so the claim survives the 30-day
Actions retention and re-judges from its own copy.

No status word moved: WS-009 stays WIRED_WRITE, and not for want of a green run. The witness certifies that locale
routing reaches the served DOM; the row's other half is language-pack content — the eight non-Persian locales fall back
to English for roughly 200 of 351 shell labels by documented contract, which the split report names as the dependency
rather than a code gap. Three findings are recorded here rather than edited, because they belong to other lines: the
Turkish catalog resolves both "Edit" and "Layout" to "Düzen" (WS-010's label-collision family), `Admin` is untranslated
in all nine non-English locales with `Organization` absent from the de/zh sentence tables, and the register-context
surface contributes only 26 labels because the registers keep their command labels in their own modules. The shortcut
catalogue is coupled to the shell in a fourth way worth knowing before another line edits `DESKTOP_SHORTCUTS`: the
27-row gate and this harness both read the menu-trigger count, so a shell change re-pins both.

## WS-010 (2026-12-22): the walk that owned no paper, and six colours the model had been grading green

The next item of the owner's 2026-12-20 transfer is WS-010 — "CUBI theme and state-color semantics", matrix line
40, 1.5 working days in the approved split. Line 3's
2026-12-19 audit had left exactly one thing between the row and VERIFIED: "no current-head browser session was
affordable on this host: measured free RAM 1.83 GB against the served-app walk's ~2.6 GB floor, so the live
six-skin re-capture is owed and the 2026-12-07 capture is stale for these files." The CI leg pays that debt, and a
served browser turns out to disagree with the static model in six places.

| run | head | verdict | what it proved |
| --- | --- | --- | --- |
| 50775368243 | `f94693d42` | RED 6 / 5 pass / 1 fail | the instrument, not the product: the sweep sampled fewer pairs than the harness's own floor assumed, so the floor was retaken from the measured page |
| 50777725978 | `abe2a9ab1` | RED 6 / 5 pass / 1 fail | a real product miss that printed only `CUBI<1.26` - not a diagnosis, which is why every graded pair now reports element, container, CSS colour, painted ink and painted paper |
| 50782596960 | `3fde6dc8e` | RED 6 / 5 pass / 1 fail | the same miss named: `CUBI .cp-titlebar css=rgb(17, 17, 17) painted=#111111@#0f2747=1.26/2surfaces min 3` - the layered bar replaced its background and kept the inherited ink |
| 50786253354 | `020dca0f0` | RED 6 / 5 pass / 1 fail | the titlebar repair held (modern cleared) and two more rules of the same class appeared on graphite: `.cp-window-tabs ... =1.25` and `#cp-details ... =1.03` |
| 50797296728 | `c5a52dbc9` | RED 6 / 5 pass / 1 fail | those pairings held and the mirror image surfaced - correct label ink on the chip's own light paper: `Projects .cp-window-tabs css=rgb(237, 244, 251) painted=#edf4fb@#edf1f6=1.02` |
| 50808445839 | `6aa5977bf` | RED 7 / 6 pass / 1 fail | the chip repair held, scenario 06 ran for the first time, and it named the next family member: `graphite UI: selected-row-boundary ... #4cc8d8@#d8f3f6=1.71` against a 3:1 floor. It throws on graphite, so midnight stayed ungraded live; the same arithmetic over its own tokens gives 1.67 |
| 50822151805 | `70e117b07` | RED 8 / 7 pass / 1 fail | the ring repair held on both branches and all six skins, scenario 07 ran for the first time, and the run went red on the instrument: `classic: --cp-ui-critical="#c0392b" is not a painted colour (unparseable_ink:#c0392b)` - the harness was grading authored token text. Reading that properly found the fifth product miss: `--cp-warning` painting text at 4.18:1 under a comment calling it AA, and 1.33:1 from the critical bar tone |
| 50911258153 | `d24190270` | RED 12 / 11 pass / 1 fail | the painted read fixed, 00-10 green with 07 complete at last, then `dark skin text Not available=2.88 below 4.5` - not a dark skin: the Activity Details empty-state placeholder paints no background of its own, so it sits on the identity strip's `#f7f9fc` on all six skins |
| 50917104253 | `d3a43dfdf` | refused at `plan`, no browser started | `HARNESS_NOT_ON_TARGET` - the `harness` input is matched verbatim against `apps/web/e2e/<input>`, so it needs its `.mjs`. Recorded so a red line in Actions is not read as a failed witness |
| 50917893445 | `d3a43dfdf` | GREEN 12 / 12 pass / 0 fail | all six skins, both sweeps, and the reload: 45 text pairs per skin at min 5.14 with `offenders=[]`, UI floors 4.16 / 9.90 / 9.03 / 6.07 / 7.93 / 7.98 against the 3.0 floor, the reload sweep 30 pairs over eight containers, and the repaired placeholder itself printed as `painted=#5f6b7a@#f7f9fc=5.14` |
| 50926476782 | `832486240` | GREEN 12 / 12 pass / 0 fail | the same harness re-dispatched on the merged tree: `origin/main` at `1650b36a8` moved seven `apps/web` paths over the first green head, `workspace-activity-details.ts` among them, so the certificate was retaken on the DOM this PR actually ships - identical paint, 45 pairs per skin at min 5.14 with `offenders=[]`, UI 4.16 / 9.90 / 9.03 / 6.07 / 7.93 / 7.98, reload sweep 30 pairs |


Five of the six repairs are pairings the stylesheet gets by reading a token; the sixth is a token value the run
itself had measured (`#5f6b7a`, the detail-label ink scenario 05 cleared at 5.14:1 on the failing paper). Each one
arrives with the instrument that keeps it: `apps/web/src/workspace-contrast.test.ts` at 26 tests, five of them this
unit's pairing contracts, each carrying its own negative control (a displaced workbench ink that must still fail
AA, a cascade that must beat the rule it displaces, a ring whose accent-only form must stay below 3:1 on every
dark skin, a placeholder that must stay 1.6:1 apart from the value ink). `ws010-colour-check.mjs` grades 495
reference cases out of the shipped sheet, and `ws010-ink-mutants.mjs` plants twenty-one — including `E3`, which
breaks no ratio at all and is caught only by the separation. Nothing was relaxed to reach green: no floor,
threshold, token list, container list or sampling cap moved.

Two lessons are now instrument-side rather than note-side. A red run must name every miss in its sweep, because a
serialised witness queue makes one-colour-per-dispatch unaffordable: scenario 11 asserts on the whole offender
list, and the samples carry tag, id and classes. And a local host must be able to name an element — `ws010-run-eval-bodies.mjs`
went red on its own fake node (`el.tagName` undefined), which is a host gap, not a harness defect.

WS-010 moves to VERIFIED. Unlike WS-009, the row had one owed measurement rather than an unwired half, and the
register row `workspace-theme-contrast-v26` is written from the artifact by `scenario-register-row-sync.mjs` rather
than typed, and the head that row names is the merge commit `832486240` rather than the commit the merge left
behind: a witness is only worth the tree its head describes. What the row still does not claim: the placeholder over the white field box (5.44:1) is arithmetic,
because the served identity strip renders the transparent variant; the walk samples a capped set of visible pairs
per skin, not every element; and the icon registry's completeness stays with `workspace-icons.test.ts`, which the
harness does not drive — the browser grades icon *contrast* only.

## ACT-group (2026-12-22): six rows that had 51 real scenarios and no artifact

Five of the six transferred register rows read `VERIFIED` on paper alone. `activity-columns-v26`,
`activity-filters-v26` and `activity-table-font-v26` recorded `0+1-1` — a triple that says zero scenarios passed and
one was skipped, under a `passed` column that said 1 — while `activity-wbs-band-v26` recorded `1+1-2`; all four
carried `evidence_source = spec re-run (isolated runtime)`, dated 2026-12-02/03. `schedule-check-v26` carried a prose
summary against `docs/workspace/evidence/schedule-check-v26-2026-12-15`, which is a local walk, not a CI witness.
`edit-find-v26` had no row at all. The harnesses declare 11 / 14 / 6 / 5 / 9 / 6 `await scenario(...)` bodies: 51
graded checks that the register was scoring as roughly one scenario per row. Nothing here was red — it was stale,
which is the failure mode a register without artifacts is built to hide.

**What actually blocked it.** Not a missing assertion. `scenario-register-row-sync.mjs` gates scoring through a
`HARNESS` list: `TARGETS` walks that list, and `pickReports()` can bind a downloaded JSON to a harness only if the
harness is named there. An unlisted spec was therefore never even a candidate — a full-register run scored the fifteen
harnesses it knew and printed nothing about these six, which is the silent no-op `--only` turns into an abort.
an abort. Listing them is the whole change; nothing about what a row may claim was loosened.

**The witnesses.** Six serial dispatches, each downloaded and graded:

| harness | run | scenarios | verdict |
| --- | --- | --- | --- |
| `activity-columns-v26` | 50946311406 | 11 pass / 0 fail | GREEN on `8673de2ee` |
| `activity-filters-v26` | 50946993363 | 14 pass / 0 fail | GREEN on `8673de2ee` |
| `activity-wbs-band-v26` | 50947704866 | 6 pass / 0 fail | GREEN on `8673de2ee` |
| `activity-table-font-v26` | 50948670354 | 5 pass / 0 fail | GREEN on `8673de2ee` |
| `edit-find-v26` | 50949482335 | 9 pass / 0 fail | GREEN on `8673de2ee` |
| `schedule-check-v26` | 50950523133 | 6 pass / 0 fail | GREEN on `8673de2ee` |

51 scenarios, 0 failures, `fixtures_skipped=0` across all six. Dispatch had to be serial: the first attempt fired all
six at once and every run came back `completed/cancelled`, because `line5-browser-witness-${{ github.ref }}` drops
the queued run when a newer dispatch arrives in the same group even with `cancel-in-progress: false`.

**Why the pin is `8673de2ee` and not the run's `head_sha`.** GitHub records these runs at `head_sha` 7346d17fc —
that is the ref tip the `workflow_dispatch` resolved against — while the harness stamped `gitHead = testedCodeSha =
8673de2ee`, the checkout it actually walked. The verdict gate compares the artifact against a sha, so the row pins
the sha the artifact attests. `8673de2ee` is an ancestor of `551c671bd`, and currency was checked rather than
assumed: the six harness blobs, `apps/web/e2e/witness-boot.mjs` (`5de3d3f57`), `apps/web/e2e/preview-e2e.mjs`
(`bba86f7d6`) and `.github/workflows/line5-browser-witness.yml` (`fe2a45822`) are byte-identical between the tested
head and `origin/main`, and the four commits in between (`27b643893`, `7346d17fc`, `e37cc7992`, `551c671bd`) change
only the budget surface and three unrelated harnesses. So these walks describe behaviour that is on `main` now.

**What the ledger moved to.** Six rows re-scored by `--apply` from their own artifact (`edit-find-v26` appended
empty first, per the WS-009/WS-010 rule: the row's VERIFIED status is written out of the artifact, never typed).
`line5-closure-census.mjs` re-pinned in the same PR: line-5 CI-attested rows 15 -> 21, each with its scenario count
pinned so a re-run that loses one turns the census red; register 82 -> 83 rows; zero-scenario set and the one
PARTIAL row unchanged. Controls: `LINE5_CENSUS_CONTROL=1` refuses 6/6 planted falsifications, `CB53_SYNC_CONTROL=1`
refuses 6/6 against an ACT-group artifact (it previously only ever ran against CB-53's), `witness-boot.test.mjs`
10/10, `scenario-contract-parity.mjs` 10/10 harnesses.

**What this does not claim.** No product code changed, because nothing failed: the six walks passed on the shipped
behaviour as it stood. The matrix requirement rows for these ids keep their `WIRED_WRITE` grading — a green harness
closes the register row's evidence, and re-grading a requirement cell belongs to the matrix owner.

## CB-59 (2026-12-22): twelve certificates that named a commit the trunk cannot check out

Every row this unit touches was already artifact-scored: `evidence_source` read `github-actions run <id>
(line5-browser-witness)`, the counters matched the triple, the census pinned the counts. What had rotted underneath
them was the head. A CI witness certifies a walk of one commit, and the value of that certificate is that a reader can
check the commit out of the trunk and re-walk it. Twelve of the line's rows had been scored before later merges made
their heads unreachable, so the register asserted fifteen, twenty-eight, ninety-five green scenarios against commits
that `origin/main` can no longer resolve as ancestors. Measured on `1c7a36f13`: `5d21ebb5`, `4dd84a996`, `911e67f80`,
`94bb52f2c`, `4b9181e1c`, `700ab387e` and `3ac0d1923` all exit 1 from `git merge-base --is-ancestor`. The same drift
had reached the matrix prose at two of the line's own rows, which cited `5d21ebb5` and `700ab387e`/`3ac0d1923`.

**The witnesses.** Thirteen serial dispatches through `line5-browser-witness`, each downloaded and graded by
`ci-witness-verdict.mjs --expect=<that run's head>` before its row was re-scored - serial because the workflow's
concurrency group drops a queued run when a newer dispatch arrives, which is the hazard ACT-group recorded:

| harness | run | scenarios | superseded head it had been citing |
| --- | --- | --- | --- |
| `toolbars-v26` | 50956978313 | 15 pass / 0 fail | `4dd84a996` |
| `gantt-fit-v26` | 50957833283 | 10 / 0 | `94bb52f2c` |
| `gantt-options-v26` | 50958556611 | 18 / 0 | `94bb52f2c` |
| `gantt-scroll-sync-v26` | 50959752700 | 12 / 0 | `94bb52f2c` |
| `activity-baseline-v26` | 50961327707 | 11 / 0 | `94bb52f2c` |
| `activity-details-v26` | 50961871771 | 18 / 0 | `94bb52f2c` |
| `toolbar-rails-v26` | 50962330828 | 28 / 0 | `4dd84a996` |
| `context-menus-v26` | 50963158376 | 95 / 0 | `4dd84a996` |
| `workspace-window-tabs-v26` | 50963590545 | 12 / 0 | `4dd84a996` |
| `activity-multi-select-v26` | 50964121783 | 9 / 0 | `4dd84a996` |
| `command-surface-locale-v26` | 50965006481 | 12 / 0 | `911e67f80` |
| `launcher-reference-project` | 50965447796 | 10 / 0 | `4b9181e1c` |
| `ws011-tab-groups-v26` | 50966528207 | 15 / 0 | `700ab387e` (matrix only - the row did not exist) |

265 scenarios, 0 failures, `fixtures_skipped=0`, and every artifact stamped `gitHead == testedCodeSha`: twelve rows on
`58bc5f3a6`, which the trunk reaches, and `ws011-tab-groups-v26` on `1c7a36f13`, main's own tip, from the harness blob
`d9a02e0f98e8870e67419229c68ce1ef59b19215` - byte-identical on main, which is why the re-witness needed no code change,
only a head the reader can check out. Two of those thirteen rows (`launcher-reference-project`,
`ws011-tab-groups-v26`) had no place in the sync's `HARNESS` list before this unit and so could not be scored at all;
`ws011-tab-groups-v26` entered the register as an empty row and its `VERIFIED` status was written out of the artifact,
never typed.

**The bug this unit found in its own instrument.** Re-running the sync is how the rows were checked, and the second
pass corrupted four of them. `buildRow` chained history with `chainHistory(note)`, which took the note's first segment
and dropped the rest - so on an already-scored row the first segment *was* the sentence the same run had just written,
and the genuine superseded-head claim fell out of the ` Previously:` slot. The instrument was not idempotent against
its own output. The fix is in `scenario-register-row-sync.mjs`: `chainHistory` now takes the sentence it is about to
write and filters it out of the carried segments, and `buildRow` derives the verb from whether any carried segment
differs from what this run would claim, so a re-score that would echo itself keeps the older claim instead of
overwriting it. The register was then reset from `origin/main`, the empty `ws011` row re-appended, and all twelve rows
re-scored from the downloaded artifacts. Proof that the repair is real, measured rather than asserted: the twelve `--only` applies first printed
`APPLIED 1 rows ... (written)` twelve times, and the same twelve re-run against the finished file printed `(no byte
change)` twelve times;
a per-row read-back gives `levels=1`, `echo=False` and a distinct `prev_head` for all twelve; and
`CB53_SYNC_CONTROL=1` now plants a seventh falsification - a re-score against an identical verdict - and refuses it,
so the corruption cannot come back silently. Controls: `CB53_SYNC_CONTROL=1` 7/7 refused,
`LINE5_CENSUS_CONTROL=1` 6/6 refused, census green with line-5 CI rows 21 -> 23.

**Where the line stands after it.** The check this unit exists to make passing was run as an enumeration, not a
sample: all 23 rows whose evidence matches the CI-witness pattern, each head extracted from its own note and tested
against `origin/main`, returns 23 reachable, 0 unreachable - including the five rows this unit did not touch
(`wbs-cut-copy-paste-v26` on `953d1c073`, `wbs-hierarchy-v26` on `2f6d441b7`, `wbs-status-milestones-v26` on
`2adf26403`, `workspace-theme-contrast-v26` on `d3a43dfdf`, and the ACT-group six on `8673de2ee`). The census pins each
of the 23 at its scenario count, so the closure is now 352 graded scenarios that a reader can re-walk from the trunk.
Register 83 -> 84 rows; the one PARTIAL row and the two zero-scenario rows are unchanged. Matrix line 58 (`context-menus-v26`)
and line 127 (`WS-011`) now cite the fresh heads and runs, and the re-attestation was written into those rows rather
than into the section 2.1 change log, because nothing was re-graded: the dispositions are what they were.

**What this does not claim.** No product code changed and no verdict moved - nothing was red, which is exactly why
this drift was survivable to miss. A reachable head is a statement about where the certificate points, not about what
the walk proved; the behaviour behind these rows is attested by the artifacts, and the rows whose requirement cells
line 5 does not own keep their `WIRED_WRITE` grading.

## COV-01 (2026-12-22): sixteen Chapter 2 toolbar topics closed from committed evidence, not from new ceremony

The coverage bucket is line 5's other half: 230 audit topics that sit in `help-coverage-matrix.tsv` as
`AREA_REVIEWED`, meaning the area was reviewed but the individual Help topic was never graded. COV-01 takes the
sixteen Chapter 2 "Menu, Toolbar, and Icon Reference" topics whose subject is a toolbar this line already owns a
register for - Action, Assign, Bottom Layout, Dictionaries, Display, Edit, Enterprise, Find, Layout, Move, Print,
Project, Reports, Standard, Tools, Top Layout - and gives each a real verdict row in
`docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv`: two MATCH (Find, three buttons; Layout, twelve
leaves), thirteen PARTIAL and one DOCUMENTED_DIVERGENCE (Move, which the register carries as a row-less toolbar
because its buttons reposition rows and CUBI reorders through the stored WBS move and paste commands).

Nothing in this batch is a witness that did not already exist. Each evidence cell is derived from the committed leaf
verdicts for that toolbar in `help-toolbar-parity.tsv` - the roster is quoted into the cell, so a reader can see which
button carries which status - plus the rail family and command ids read from
`apps/web/src/workspace-toolbar-registry.ts:26-57`, plus the two CI witnesses that actually exercised these rails:
`toolbars-v26` (15 scenarios, Actions run 50956978313) and `toolbar-rails-v26` (28 observations, run 50962330828),
both GREEN on `58bc5f3a6` and both main-reachable after CB-59. The PARTIAL cells name the missing half rather than
rounding up: for Tools that is nine MATCH of nineteen leaves with Visualizer, Progress Spotlight, Progress Line,
Recalculate Assignment Costs and Job Status still GAPs, and for Enterprise it is five of eight with EPS and OBS
waiting on a stored model.

What the gates measured after the batch: `node docs/qa/tools/v26-help-parity-audit/build-help-coverage-matrix.mjs
--check` prints `coverage ledger matches its inputs: 974 Help topics.`, the matrix moves from 690 `AREA_REVIEWED` /
220 `AUDITED_ROW` to 674 / 236, the rendered coverage report goes from 159 to 175 graded topic rows, and Chapter 2
alone goes from 26 audited / 63 area-reviewed to 42 / 47. Line 5's own-area remainder is therefore 214 topics, not 230.

One drift is disclosed inside these cells rather than repaired by this line. `build-toolbar-parity.mjs --check` on
`1c7a36f13` reports exactly one finding, and it is not a verdict mismatch: PR #2643 hand-edited a reason string into
the *derived* `help-toolbar-parity.tsv` instead of its source row in `toolbar-verdicts.tsv`, so the generator wants to
rewrite it back. That source table belongs to the audit line, which owns the matrix and its ledgers, so the parity
finding is reported to its owner and left alone here; the leaf counts the coverage cells quote are unaffected by it,
which is why the sentence inside each evidence cell names it instead of hiding it.


## WB-01 (2026-12-22): the shared instrument was red on main, and no workflow ran it

**The finding, and whose it is.** Line 4 reported it while landing row 88 (#2697): on a pure `origin/main` tree
`node --test apps/web/e2e/witness-boot.test.mjs` returns 9 pass / 1 fail, and the failure is not in their delta. Both
halves of that are true. The offender is `apps/web/e2e/res007-interval-preference-v26.mjs`, which arrived with #2694
(`5e2d54b09`); the rule it trips is the module-scope branch of the instrument line 5 converted its harnesses into -
`apps/web/e2e/witness-boot.test.mjs:529-532` takes every `writeFileSync` line that names `outDir` and requires a whole
line in the previous three matching `/^\s*stampWitnessReport\((\w+), scenarios\);$/`. On main, res007:301 carried
the stamp and the write on one physical line, so the anchor could not match and the instrument reported an unstamped
artifact although the ordering was already correct. Harness and instrument are both line 5's, so line 5 fixes it.

**What was measured before anything was touched.** A scan of every harness in `apps/web/e2e` on `364919faf`: 116 files
write into the evidence directory, and exactly one of them - res007:301 - keeps the stamp on the same line as its
write. Nothing else trips the rule, so this is one line's shape rather than a guard that drifted out of step with the
corpus it checks.

**The fix.** The two statements each get their own line: `stampWitnessReport(report, scenarios);` at branch :304 and
the `outDir` write at :305, with the sibling `evidenceDir` write at :306 untouched. `witness-boot.test.mjs` itself is
untouched. The cheaper alternative - widening the anchor to accept a same-line stamp - was refused under the standing
rule that a harness guard is never relaxed to make a suite green: the anchor also feeds the object identity check at
:533-539, which has to know which object the write serialises, so a mid-line match would have to re-implement what the
whole-line shape already gives it.

**Falsification.** The collapsed line was planted back into the working copy and the suite re-run: exit 1, 9 pass / 1
fail, `✖ every converted harness keeps its witness edits, in whichever teardown shape it has`, with the assertion at
:532 naming `res007-interval-preference-v26: stampWitnessReport(report, scenarios);  writeFileSync(join(outDir, "re
writes the evidence directory without a stamped verdict`. The file was then restored byte-identically - working-copy sha1 back to
`df34d10123df44ea0b95ad1121632575d7c9ca0e`, `git hash-object` equal to the committed blob
`57835b647ce5735b2e2ef1c1114ae362e9a2c21f`, `git status` clean for that path - and the suite re-ran 10 pass /
0 fail with exit 0. The same plant/restore cycle was repeated on the final WB-01 head (`effe84ebf`), and 10/10
was measured twice on the rebased
tree - once from the repository root and once with the shell in `apps/web`, the directory CI runs `npm test` from.

**The enforcement gap that let it stay red.** No workflow evaluated that suite. `witness-boot.test.mjs` was absent from
`apps/web/package.json`'s `test` script - which CI runs at `web.yml:43`, `client-typecheck.yml:44` and
`deploy-pages.yml:80` - and no other job invoked it, so #2694 merged with the instrument red and nothing printed it.
The branch inserts `node --test e2e/witness-boot.test.mjs` between `witness-control` and `ram-instrument`, which puts
the guard inside every `apps/web/**` pull-request and push-to-main run, with dependencies installed, rather than
inside one line's local habit.

**What the new leg does to the other lines.** 142 PRs are open; by each branch's own diff against its merge-base,
14 of them touch `apps/web/e2e` at all, and only #2702, #2700 and #2355 still merge cleanly with main - the other
eleven already conflict with main, so GitHub produces no merge ref for them and no check can be attributed to them.
Twelve merge trees were then judged twice with this branch's instrument, on `git merge-tree --write-tree <base> <head>`
- once against main as it stands, once against the WB-01 head - so the question "does adding a leg break a PR that is
not mine?" is answered with numbers: against main, all twelve fail with exactly the res007 message; against the WB-01
head, eleven return 10 pass / 0 fail and the twelfth (#2215) stays red in both variants for a reason of its own,
because its merge with main conflicts across 43 of its own e2e files and the tree the probe assembles is not a tree CI
would ever evaluate. The same argument covers the 43 clean-merging PRs that touch no e2e file: their merge tree carries
main's `apps/web/e2e` byte for byte, which is red before this PR and green after it.

**Gates re-run on the rebased tree (`effe84ebf` over `364919faf`).** `node --test apps/web/e2e/witness-boot.test.mjs`
10 pass / 0 fail; `build-help-coverage-matrix.mjs --check` prints `coverage ledger matches its inputs: 974 Help
topics.`; `line5-closure-census.mjs` ends `GREEN: line 5's four ledgers and its witness rows are in the closed
dispositions this census pins` with `register=84 rows, line-5 verified=23 partial=1 zero-scenario=2`. The one known
red is unchanged and belongs to the audit line: `build-toolbar-parity.mjs --check` still reports the single #2643
hand-edit of the derived `help-toolbar-parity.tsv`, which this unit neither introduces nor repairs.

**What this does not claim.** No register row, no matrix row and no verdict move - an instrument count is ledger
evidence, not a product witness. The full `npm test` still cannot run whole on this host (`tsc`/`tsx` need
`node_modules`, and `witness-control.test.mjs` dies locally with `ERR_MODULE_NOT_FOUND: typescript`), which is an
environment limit of this machine rather than a product red; the boot leg is dependency-free, which is why it could be
run directly here and why it is safe to place inside the CI chain. WB-01's own landing row is booked with the next
unit, as every row in the table above was.


## COV-02 (2026-12-22): the last nineteen Chapter 2 toolbar and menu topics close, three of them as gaps

COV-01 left nineteen topics in `Working with Toolbars and Menus` credited only through the area
map, which is the weakest class the ledger allows: it says a spec measured the neighbourhood, not
that this Help passage was examined. COV-02 closes all nineteen with committed verdict rows in
`docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv`. They are seventeen rows, not
nineteen, because the builder joins a row to the Help tree by normalised title and printed page, so
`Customizing Toolbars`/`Customizing toolbars` (both p.47) and `Customizing Menus`/`Customizing
menus` (both p.52) each credit two outline entries from one row. The measurement is read back from
the generated ledger rather than asserted: before the batch the matrix carried
AUDITED_ROW=236 and AREA_REVIEWED=674 (`git show HEAD:.../help-coverage-matrix.tsv`), after it
255 and 655, and every topic in the section is now `AUDITED_ROW` (48 of 48, with the Publish
Toolbar table left `OUT_OF_SCOPE` because the deployment has no publishing target).

No row in the batch is graded from the Help prose alone. Each cell names the product file and line
that carries the behaviour and at least one committed witness for it - either a unit test that the
web job runs through `npm test` (`apps/web/src/workspace-toolbar-rails.test.ts`, 26 tests, and
`apps/web/src/workspace-desktop-shell.test.ts`, 87 tests), or a numbered `record()` observation in
`apps/web/e2e/toolbar-rails-v26.mjs`. That harness sits in the suite register on a head that
`git merge-base --is-ancestor 58bc5f3a6 origin/main` confirms is reachable from main, and this
batch re-ran it on its own commit: the CI artifact
`toolbar-rails-v26.mjs-witness-ci-51033365737` (run 51033365737) reports `verdict=GREEN
status=passed scenarios=28 pass=28 fail=0 gitHead=401221c6c testedCodeSha=401221c6c`, so the
witness and the rows graded from it came from the tree that carries these 17 rows rather than
from an earlier batch head. Verdicts:
three MATCH (`Show or hide toolbars`, `Show or hide toolbar icons`, `Move toolbar icons`), eleven
PARTIAL, three GAP.

The three GAP rows are the batch's real findings, and each negative was measured rather than
assumed. `Set toolbar display options` (p.50) has no surface at all: the persisted document is
exactly `{locked, families}` (`workspace-toolbar-config.ts:47-53`), `normalizeToolbarConfig`
(:158-244) has no branch that would preserve such a field, and the Customize dialog renders the two
rail sections, a create form and the lock/reset buttons with no Options tab
(`workspace-toolbar-view.ts:752-790`), against Help's steps at `docs/reference/help/engineering-v26/pages.txt:2477-2483`. `Customizing
menus` (p.52) and `Customize a menu command` (p.53) are the same absence seen from the section and
from the procedure: menu items are literals built per render by `getDesktopMenus`
(`workspace-desktop-shell.ts:1717-1795`), and `apps/web/src/workspace-desktop-shell.test.ts:687`
only holds because that entry set is static.

Three divergences found here turn into work rather than into prose. `Lock toolbars in position`
(p.49) is a rail-menu entry only: `workspace-toolbar-view.ts:363` swaps the label Lock Toolbars /
Unlock Toolbars with `checked: locked`, and the Customize dialog repeats it at :793, while the
checkmarked View-menu row Help `docs/reference/help/engineering-v26/pages.txt:2436-2437` names is absent from `getDesktopMenus` (the
shell's five `lock` matches are a type-lock comment, File-block prose and a `clock` icon), and the
grips at :106 and :134 keep rendering although Help's tip (:2453-2455) says a locked toolbar loses
them. None of the 28 rail observations records
a locked rail refusing a drag even though the four drag entry points do check the flag
(`workspace-toolbar-view.ts:949`, :1141, :1243, :1249). `Customize a toolbar icon` (p.50) ships
Help's Name field, three styles and Begin a Group, but only the label has a per-icon reset
(:707-709) and the style/group/rename paths rest on unit assertions
(`workspace-toolbar-rails.test.ts:133-134`, :173, :741-825) with no browser observation. Both belong
to CB-61. `Reset toolbars and menus to factory defaults` (p.47) and `Administrator Toolbar (P6
Professional Only)` (p.76) give CB-62 its two concrete jobs: `resetAllToolbars` keeps a custom
family but empties its buttons (`workspace-toolbar-rails.test.ts:184-187` asserts
`custom.buttons deepEqual []`) while Help `docs/reference/help/engineering-v26/pages.txt:2294-2295` says custom toolbars are not reset,
and `defaultFamilyState` hard-codes `visible: true` (`workspace-toolbar-config.ts:85`) with
`defaultVisible: true` for every command (`workspace-toolbar-registry.ts:123`, :219) so the
Administrator toolbar and its ten icons show on first run against a column that prints No five
times - the Top Layout test at `workspace-toolbar-rails.test.ts:587` is the in-suite precedent for
driving that column.

What this batch does not claim. Nine PARTIAL rows carry named missing halves, and the reference row
itself states that seven of the eight menu tables and eleven of the seventeen toolbar tables still
hold GAP or PARTIAL leaf rows. No product code changed here; nothing was re-graded to make a gate
pass, and no row was added for a topic the ledger could not join.

Gates re-run on this tree: `build-help-coverage-matrix.mjs` then `--check` reports "coverage ledger
matches its inputs: 974 Help topics"; `line5-closure-census.mjs` is GREEN with its pins unchanged
(keyboard=136, context=193, search=52, toolbar=139, register=84 with 23 line-5 VERIFIED rows), which
is the census re-pin this unit owes since no counted ledger moved; `build-toolbar-parity.mjs --check`
still reports only the single hand-edited reason string PR #2643 left in the derived table, which
belongs to the audit line and was reported to it rather than repaired here. `witness-boot.test.mjs`
is now inside `npm test`, but `.github/workflows/web.yml` is path-filtered to `apps/web/**`, so
this docs-only head does not run that job: the instrument is green on main itself (web run
51029046806, job 157548053309, `# tests 10  # pass 10  # fail 0`) and re-runs on the next line-5
PR that touches `apps/web/**` - the WB-01 landing row is booked in the table below.

## CB-62a (2026-12-22): Reset All Toolbars stopped emptying the user's custom toolbar

COV-02 found the shape and named it: `resetAllToolbars` restored the predefined families and then
rewrote every custom family as `{ ...family, visible: true, buttons: [], separators: [], style: "icon" }`,
and the suite did not merely tolerate that, it asserted it -
`workspace-toolbar-rails.test.ts:184-187` required `custom.buttons` to deep-equal `[]`. Help says the
opposite: "When you reset toolbars, only P6 Professional toolbars are reset, not custom ones"
(`docs/reference/help/engineering-v26/pages.txt:2293-2295`, printed p.47). A custom toolbar is user
content, so resetting everything deleted the user's work and displayed a toolbar they had hidden.

`apps/web/src/workspace-toolbar-config.ts:492-505` now restores the predefined families from the registry
default and returns the custom families it was given, untouched: buttons, separators, style, rail and
whether the toolbar is displayed. Nothing else in the file changed, so the per-family reset
(`resetFamily`, :472) keeps its own contract of restoring a family's default buttons while preserving rail
and visible - the distinction Help draws between one toolbar and all of them.

The unit row is `apps/web/src/workspace-toolbar-rails.test.ts:170-195`, and the two lines that carry this
unit are :191 (`custom.buttons` keeps the button the user moved into the custom toolbar) and :193 (the
hidden custom toolbar stays hidden). Both were falsified rather than trusted: with the pre-CB-62a body
hand-planted back into the worktree, `node_modules/tsx/dist/cli.mjs --test
src/workspace-toolbar-rails.test.ts` reports `tests 25  pass 24  fail 1` with
`AssertionError: Reset All emptied a custom toolbar, which Help says it must not touch`, and the file was
restored from HEAD (`git status --porcelain` empty, blob `416743422` unchanged).

The browser observation is the 29th in `apps/web/e2e/toolbar-rails-v26.mjs`: :745 records "Reset All
Toolbars restores the predefined toolbars and leaves a hidden custom toolbar alone", which clicks the rail
overflow entry against the served preview and reads the rail back, so the claim is about what a user sees
rather than what a reducer returns. It is witnessed in CI, not locally. Actions run 51091154847
(`line5-browser-witness`) on the then head `e9f448e0c` reported `verdict=GREEN scenarios=29 pass=29 fail=0
gitHead=e9f448e0c0643e90f6eac865dbca8fbbd9fe01b6`; the branch then moved onto main `a55495b2b`, which brought
in other lines' `apps/web` changes, so the 29 were re-witnessed rather than inherited - Actions run
51120027668 on `ffcdb1b49` reports `verdict=GREEN scenarios=29 pass=29 fail=0
gitHead=ffcdb1b494c3900f9d3bc9b2842514fcd44e910a testedCodeSha=ffcdb1b49...`, finished
2026-12-22T17:17:30.573Z with `exceptions`, `consoleErrors` and `apiFailures` all empty. The artifact from
that second run is what register row 72 was scored from - `scenario-register-row-sync.mjs --only=toolbar-rails-v26
--apply` rewrote the row to `VERIFIED 29 0 29+0-29` with the older 28-scenario claim kept as "Previously:",
after its own control mode (`CB53_SYNC_CONTROL=1`) refused its 7 planted falsifications - a foreign gitHead,
a hidden failed scenario, a zero-scenario artifact, a truncated row, nested history, a third-level
"Previously:" stack and a broken clean
runtime - while reporting the one escape it documents, that a re-score echoing itself and dropping the older
claim would pass, which is why the rewritten row keeps its "Previously:" history. `line5-closure-census.mjs` then had its pin moved 28 -> 29 in the same PR and is GREEN, with
`LINE5_CENSUS_CONTROL=1` refusing its 6 planted falsifications first.

The 30 Chapter-2 rows whose evidence cell cited "records 28 observations" were re-pinned to 29, and the
30 rows that named `51091154847`/`e9f448e0c` were re-pinned again to name the landing head, both by anchor
script rather than by hand. Every `path:line` cite in those rows into a file this unit moved lines in was
re-derived from the alignment of the scored head `58bc5f3a6` against this tree, and the check on that sweep
is now a committed instrument: `docs/qa/tools/v26-help-parity-audit/cite-alignment-check.py` reports
`rows_scanned=30 legs_checked=89 legs_moved=20 shape_changed_rows=1 bad=0`
(`workspace-toolbar-config.ts:505/:523/:532` -> `:509/:527/:536`, the harness list in the `Customizing
toolbars` row gaining `:710` -> `:769`), and `--plant` shows the same checker refusing a leg shifted by three
lines and a range whose end was dropped. The one shape-changed row is row 178, whose evidence cell was
rewritten rather than swept, so its four cites were read off `HEAD` line by line, and re-read on this head they are:
`apps/web/src/workspace-toolbar-config.ts:569` is `resetAllToolbars`, `apps/web/src/workspace-toolbar-rails.test.ts:453-460`
are the custom-toolbar survival asserts, `apps/web/e2e/toolbar-rails-v26.mjs:1039` is the harness record of the same
round trip, and `apps/web/src/workspace-toolbar-view.ts:744-749` is the `reset-rename` case, which CB-63 has since
widened from the label alone to name, style, group and visibility. The shorthand this entry first used (`config.ts`,
`rails.test.ts`, `view.ts`) named no file in the tree at all; that is the class COV-05's prose scope now refuses.
That row
("Reset toolbars and menus to factory defaults") keeps PARTIAL: the menu half still has no menu customization
to reset, and the per-icon Reset Help prints at docs/reference/help/engineering-v26/pages.txt:2517 restored only the
label when this row was booked - CB-63.

Gates on this tree, run from `apps/web`: `tsc --noEmit -p tsconfig.json` and `-p tsconfig.test.json` both
clean, `src/workspace-toolbar-rails.test.ts` + `src/workspace-toolbars.test.ts` green at 29/29, and the five
instrument legs green at 75/75 (32 of them `harness-selectors`). The branch was rebased onto main
`ff1250e5f` (line 3's HS-002 harvest of 23 register rows and its 23 additions to
`scenario-register-row-sync.mjs`'s harness list) and again onto `a55495b2b` (line 3's THR-002/DOC-002 matrix
row, its row-91 delete-projects witness and line 2's ISSUE-002 D4). The second rebase touched this unit in
one place: register row 72's neighbourhood, where both sides had rewritten the adjacent `thresholds-v26` row.
It was resolved by row identity - main's `thresholds-v26` keeps its 17-scenario CI re-score and
`toolbar-rails-v26` keeps CB-62a's 29 - and then re-witnessed on the result rather than claimed from the
pre-rebase run, so `git diff --name-only ffcdb1b49 HEAD -- apps/web` being empty is the whole of the
identity proof: the tree Actions booted a browser against is the tree this PR lands. The landing row is
booked in the table below once the squash is read back.

What CB-62a does not close: `Administrator Toolbar` first-run visibility against Help's "Displays by
default?" column is CB-62b, and `defaultFamilyState`'s hard-coded `visible: true`
(`workspace-toolbar-config.ts:85`) is untouched by this unit.

## CB-61 (2026-12-22): View > Lock All Toolbars exists, and the rails show what the lock froze

Help p.49 prints the lock as a checkmarked View-menu row - "To lock all toolbars in their current positions,
choose View, Lock All Toolbars. A checkmark next to Lock All Toolbars indicates that all toolbars are currently
locked" (`docs/reference/help/engineering-v26/pages.txt:2436-2437`), the same row unlocking them again (`:2452`) with the tip that a locked toolbar
loses its move affordances (`:2453-2455`). CUBI had the flag, but only on the rail customization menu, and the
grips kept painting while it was set. p.50's icon menu is the other half of the unit: Name, Default Style,
Text Only, Image and Text, Begin a Group, Reset, Delete (`:2485-2518`), none of which had ever been a browser
observation.

The command now exists end to end: the id `view.lock-all-toolbars` (`apps/web/src/workspace-desktop-shell.ts:431`),
the state field `toolbarsLocked` (:586), the View row placed after the family toggles and before the theme block
with `checked: Boolean(state.toolbarsLocked)` (:1682-1687), read and toggled in `apps/web/src/main.ts:3603-3613`,
and the row exempted from the View lettering that the Hot Keys table claims
(`workspace-desktop-shell.ts:1146-1149`) so the keyboard matrix does not move. `docs/workspace/evidence/v26-keyboard-parity-2026-12-01/cubi-shortcut-catalogue.tsv`
was re-scanned from the shipped menus by `scan-shortcut-catalogue.mjs` rather than hand-edited. The rail menu
keeps its own entry - that is where the affordance it freezes is opened - and it is checkmarked now too
(`workspace-toolbar-view.ts:367`), while a locked session renders no grip (:110) and no family handle (:138) and
refuses the four drag paths (:953, :1145, :1247, :1253).

Two real defects surfaced before the witness could pass, and both were fixed in the product rather than in the
assertion. First the repaint: five witness runs (51065409183, 51067752697, 51076587924, 51079893608, 51086129237)
reported the same thing - the rename reached storage and the painted rail never moved - and run 51092705228 named
the missing half: `applyIncrementalWorkspaceUpdate` patches rows, navigation and details and returns true without
reaching `renderToolbarRails`, so any render that also changes the selection drops a toolbar edit that arrives in
the same paint. `apps/web/src/workspace-view.ts` now forces the full render when a `toolbarConfigSignature` moved;
identity cannot be the test because `renderApp` reads the preference back as a new object on every paint.
Second the harness itself: CI run 51110371827 died at `toolbar-rails-v26.mjs:1212` with "Cannot read properties of
undefined (reading 'evaluate')" because four `railOrder()` calls added with the lock scenarios left out the
argument `railOrder(page)` needs. `node --check` parses a call with a missing argument and no unit suite loads the
harness, so the rule is now a leg in `e2e/harness-selectors.test.mjs`: a module-scope name whose first parameter
is `page` may never be invoked empty. It keys on the declaration because the same file legitimately calls
`railName()`, `railPaint()`, `lockRow()`, `affordances()` and `openViewMenu()` bare - those are closures over
page - and its companion test plants the missing-argument shape, the DOM `.click()` reading, a comment mention and
the local-closure case, then re-reads the shipped rails harness, so the leg cannot go vacuous the way the census
that missed this site did.

The gesture work is in the same branch and is worth naming, because the record only means something with its
method: the rename goes through `requestSubmit` (which is what actually submits the form) with a trusted click on
Apply, the mutation spy watches the whole workspace subtree rather than the rail, and each probe says which half
failed - the write, the repaint, or a throw between them. Six records joined the harness, taking it from the 29
CB-62a left behind to 35: `:1152` the icon menu's Name field renames the rail button it was opened on, `:1186`
Begin a Group and the style choices change both the rail and the menu's own checkmarks, `:1206` Reset and Reset
Toolbar take the rename, the group and the style back, `:1307` View > Lock All Toolbars freezes every rail drag
and takes the grips away, `:1338` the family handle moves a whole family once the flag is clear, `:1343` the same
View row unlocks the rails and the pointer drag works again. A probe run first reported 34/34 (51120488220); the
scoring run is Actions run 51133148213 on `6cc1151f7`, `verdict=GREEN scenarios=35 pass=35 fail=0`, finished
2026-12-22T18:18:19.089Z with `exceptions`, `consoleErrors` and `apiFailures` all empty.

Register row 72 was scored from that artifact by `scenario-register-row-sync.mjs --only=toolbar-rails-v26 --apply`
to `VERIFIED 35 0 35+0-35`, the 29-scenario CB-62a claim kept as "Previously:", after `CB53_SYNC_CONTROL=1` refused
its 7 planted falsifications. `line5-closure-census.mjs` had its pin moved 29 -> 35 in the same unit and is GREEN,
with `LINE5_CENSUS_CONTROL=1` refusing its 6 falsifications first; the census's toolbar dispositions come from
`toolbar-verdicts.tsv`, which this unit did not touch, so the flip described below cannot quiet it.

The verdict table then had to stop describing the old head. 30 rows of
`docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv` named run 51120027668 / `ffcdb1b49` / "29
observations"; the anchor sweep (`D:/Temp/cb61-verdict-repin.py`, counts pinned at 16 + 14 + 1 across exactly those
30 rows, `unmapped_legs=0`) re-pinned them to 51133148213 / `6cc1151f7` / "35 observations" and re-derived 68
`path:line` legs from the difflib alignment of `ffcdb1b49` against this tree, both named legs and the chained ones
(`/ :523`, `, :759`, `and :867`). The committed checker, given the seven files this unit moved lines in, reports
`rows_scanned=30 legs_checked=85 legs_moved=34 shape_changed_rows=2 bad=0`, and `--plant` shows it refusing a leg
shifted by three lines and a range whose end was dropped. The two shape-changed rows are the ones this unit
rewrote rather than swept, so their cites were read off `HEAD` line by line: `workspace-desktop-shell.ts:431`,
`:586`, `:1682-1687`, `:1146-1149`, `main.ts:3566-3576`, `workspace-toolbar-view.ts:367`/`:646-647`/`:711-713` and
the six harness `record()` lines above. Row 184 ("Lock toolbars in position", p.49) moves PARTIAL -> MATCH on that
witness; row 187 ("Customize a toolbar icon", p.50) stays PARTIAL, and the sentence that used to say "no browser
observation records a style, group or rename change" now names the three records that do and leaves open only the
per-icon Reset that restores the label, which is CB-63. One leg the sweep could not reach was fixed by hand:
"handled at :642-646", whose prefix is neither of the two chain forms, so it sat at its `ffcdb1b49` value while
the code under it moved to :646-647. Fourteen sibling rows still described the 28 observations on `58bc5f3a6` as
"that set without the CB-62a row"; they now say without the CB-62a *and CB-61* rows, which is what the arithmetic
of 28/29/35 actually says.

Gates on this tree, run from `apps/web`: `tsc --noEmit -p tsconfig.json` and `-p tsconfig.test.json` both clean,
`src/workspace-toolbar-rails.test.ts` + `src/workspace-toolbars.test.ts` green at 32/32, and the five instrument
legs green at 77/77. The branch was rebased onto main `f6a66983e`, which already carries CB-62a's squash, so
`apps/web` on this head is CB-62a's certified tree plus CB-61's own edits, and the witness ran on exactly that.

What CB-61 does not close: the per-icon Reset that restores style and group is CB-63; first-run visibility for the
six toolbar families Help marks "not displayed by default" is CB-62b; and Help's five menu-customization procedures
(`docs/reference/help/engineering-v26/pages.txt:2562-2566`) still ship nothing, which is what the GAP rows on pp.52-54 record.

## CB-62b (2026-12-23): the five toolbars Help hides by default start hidden

Help v26 Ch.2 closes each of its eighteen toolbar sections with the sentence that says whether the toolbar is on
screen when the workspace first opens. Twelve print the opposite of what six print: Administrator
(`docs/reference/help/engineering-v26/pages.txt:4106`), Find (:5039), Dictionaries (:4300), Publish (:5475), Reports (:5520) and Action (:4034) end with
"By default, this toolbar is not displayed." CUBI painted every family on first run because `defaultFamilyState`
returned a hard-coded `visible: true` (that file's :85 before this unit), so the Administrator row that sat at
PARTIAL was recording a real disagreement between the product and its manual, not a citation gap.

The corpus decides the default now. `ToolbarFamilyDefinition` gained `defaultVisible?: boolean`
(`apps/web/src/workspace-toolbar-registry.ts:30`), whose doc comment states the eighteen-section split and points at
the test that re-measures it; five families carry `defaultVisible: false` with their pages.txt cite on the line
(:59, :65, :66, :67, :68); and `defaultFamilyState` reads the definition
(`apps/web/src/workspace-toolbar-config.ts:80-92`, the value at :88) instead of a constant, so the rails, the
toolbar menu's checkmarks and the Customize dialog agree without a second copy of the list. The sixth sentence is a
documented divergence rather than a fix: Help's Action toolbar is Import, Export, Check In and Check Out, which the
registry places under `project-tools` and `tools`, while the family named `action` holds CUBI's own contextual rail
toggles - hiding that because a differently-meant toolbar shares its name would take working controls off the rail.
Three tests in `apps/web/src/workspace-toolbar-rails.test.ts` read the six sentences out of `pages.txt` directly:
prose not a constant decides visibility, the first-run rails paint thirteen right families and none of the five
mapped toolbars, and a stored choice outranks the default while Reset All restores it.

Two harnesses measured a rail under a family that is now off it, so they show the family first through the product's
own Customize dialog rather than writing a preference key they do not own:
`apps/web/e2e/dictionary-codes-v26.mjs` (`showFamiliesOnRail`, :474) and
`apps/web/e2e/admin-currencies-rail-v26.mjs`. The second one carried an older debt that WB-01 had named and this
unit had to pay before CB-34 could be witnessed at all: it waited on a hard-coded `127.0.0.1:4235`, Actions sets no
`CUBI_PREVIEW_URL`, and both of its CI witness runs died at `PREVIEW_DID_NOT_START: fetch failed` - which had been
booked as an environment shortage and is not one. It now calls `startManagedRuntime()` and stops it in teardown, and
it left `UNBOOTABLE_BASELINE` in `tests/test_e2e_harness_register_census.py`, which is the edit that file asks for in
the PR that boots a name (twelve left there, now eleven).

Three records joined the rails harness, 35 -> 38: `:415` a first-run workspace paints the thirteen toolbars Ch.2
displays and none of the five it hides, `:425` Customize Toolbars shows the five hidden toolbars back onto the rail,
`:808` Reset All returns the five Ch.2 toolbars to absent and Customize Toolbars shows them again. Two CI deaths came
from the new code before it scored, and both were harness bugs, not product bugs. Run 51179823034 died with
`ReferenceError: painted is not defined` at `toolbar-rails-v26.mjs:650`: a Node-side count constant referenced bare
inside a `page.evaluate` template reaches the browser uninterpolated. That class of bug is now a committed rule -
`apps/web/e2e/harness-selectors.test.mjs` scans every `page.evaluate` / `pageEval` template for a comparison against
a Node-side count declared outside it, using the same `readTemplateLiteral` scanner the other legs use so a template
that closes with `})()`, { awaitPromise: true })` is not mistaken for open, and it carries four controls: the shipped
shape fires, the interpolated form is silent, a browser-side `const` of the same name is ignored, a multi-line
template is caught - plus a mutation of the real rails file that reproduces :650 and then restores byte identity, so
the leg cannot go vacuous. Run 51182415229 died later at :938 asking `administrator` to be unchecked in Customize
Toolbars long after the first-run scenario had shown it, because `showHiddenFamilies` asserted a precondition only a
genuine first run can promise; it now accepts a row that is already checked when the rail agrees with the dialog and
still refuses a row that is in neither state.

One dispatch on the way to the scoring run reported success while measuring nothing, which is a workflow bug rather
than a witness: the dispatched `sha` had been orphaned by a force-push, the `--depth=1` fetch produced a parentless
commit, `merge-base` and `TARGET^` both failed, and the fallback made `BASE_SHA == HEAD_SHA`, so the plan's diff was
empty, `detected=[]`, the witness job was skipped and the run went green with no artifact (51184240741). Two queued
runs after it (51186534516, 51187327283) were cancelled by queue contention and re-dispatched. Closing the silent
zero-harness path is booked as WB-03; until it lands, a green witness run is only evidence when its artifact exists.

The scoring run is Actions 51187371611, dispatched on main `4834cae0a` with the sha input pinning `8f6209617`, and its
plan found all three harnesses this unit moved: `toolbar-rails-v26` 38/38 (finished 2026-12-22T22:52:27.428Z),
`dictionary-codes-v26` 11/11 (:22:52:02.158Z) and `admin-currencies-rail-v26` 6/6 (:22:52:24.543Z), each artifact
carrying `gitHead` and `testedCodeSha` equal to `8f62096170e19acfd909182d9e0cd3c769f838f7` and empty `exceptions`,
`consoleErrors` and `apiFailures`. The branch tip `721f62562` differs from that head in
`tests/test_e2e_harness_register_census.py` alone, and the seven files the verdict rows cite are byte-identical across
the two, so the run certifies the tree this PR lands. One invocation trap is worth writing down: passing a short sha
as `--head` makes `verdictOf` call the artifact red ("gitHead 8f62096170e1 is not the witnessed head 8f6209617"), so
the sync's own control went red on the first attempt - the instrument refusing is the proof it works, and the fix was
to pass the full 40 characters.

Register row 72 was re-scored from that artifact by `scenario-register-row-sync.mjs` to `VERIFIED 38 0 38+0-38`, the
35-scenario CB-61 claim kept as "Previously:", after `CB53_SYNC_CONTROL=1` refused its 7 planted falsifications. Two
rows joined it in the same invocation: `admin-currencies-rail-v26` (25) and `dictionary-codes-v26` (37) left their
2026-12-15 local evidence directories for this CI artifact, which is the first time either has been judged on the
path the witness gate reads; their counts stay 6 and 11 because this unit added a helper to each and no scenario
body. Both names were added to the sync's `HARNESS` list, which is what turns an unlisted harness into a refusal
instead of a quiet skip. `line5-closure-census.mjs` had its pin moved 35 -> 38 in the same unit with
`LINE5_CENSUS_CONTROL=1` refusing its 6 falsifications first, and both rails harnesses were added to its `verified`
map, because a row this line moved onto the CI-judged path but did not pin is a row whose count nobody checks: the
census now prints `register=119 rows, line-5 verified=25` where every unit before this one printed 23. That the two
new pins bite was shown rather than asserted - a copy of the five inputs with `dictionary-codes-v26` at
`VERIFIED 10 0 10+0-10` makes the census exit 1 with
`RED register dictionary-codes-v26: counters 10/0 disagree with the pinned 11/0`.

The verdict table then had to stop describing the old head, and 30 rows of
`docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv` named run 51133148213 / `6cc1151f7` / "35 observations".
The anchor sweep (`D:/Temp/cb62b-verdict-repin.py`, counts pinned at 16 + 14 + 1 across exactly those 30 rows)
re-derived 118 `path:line` legs from the difflib alignment of `4834cae0a` against this tree and left 3 where nothing
had moved. Two legs were unmapped because their line's content changed rather than its position, which no alignment
can answer: `workspace-toolbar-registry.ts:43`, the Administrator family row, is now :59 with `defaultVisible: false`
on it, and `workspace-toolbar-config.ts:85`, the hard-coded `visible: true`, no longer exists. Both sit in row 193,
the one row this unit rewrote instead of swept, so its 17 legs were read off `HEAD` line by line - registry :59,
:65-:68, :235, :438; config :88; rails tests :189, :262, :277, :772; harness :415, :425, :808 - and the committed
checker reports `rows_scanned=30 legs_checked=82 legs_moved=81 shape_changed_rows=1 bad=0` with `--plant` catching a
leg shifted by three lines and a range whose end was dropped. Row 193 stays PARTIAL: the toolbar half of its
disagreement is closed, the icon column is CB-62c.

Gates on this tree, run from `apps/web`: `tsc --noEmit -p tsconfig.json` and `-p tsconfig.test.json` both clean,
`tsx --test src/workspace-toolbar-rails.test.ts src/workspace-toolbars.test.ts` green at 35/35 (three tests over the
corpus's "Displays by default?" sentences), the five instrument files green at 0 failures with
`harness-selectors.test.mjs` itself at 38/38 including the two new leaked-count tests, and
`py -3 -m pytest tests/test_witness_ci_boot_contract.py tests/test_e2e_harness_register_census.py` at 24 passed -
including the census baseline this unit shortened by one name. The branch was rebased onto main `4834cae0a`, which
already carries CB-61's squash, so `apps/web` on this head is CB-61's certified tree plus CB-62b's own edits, and the
witness ran on exactly that.

What CB-62b does not close: the same column printed per icon, which is why the Administrator row stays PARTIAL -
`cmd()` still defaults `defaultVisible` to true for all but `top.usage-spreadsheet`, and honouring Help's
icon-level "Displays by default?" column across the toolbar tables is CB-62c; the per-icon Reset that restores style
and group is CB-63; the View-menu toolbar rows that still do not read or write the rail document are CB-64; and the
Action-toolbar divergence above is recorded, not closed, pending the audit line re-grading that row.

## WB-03 (2026-12-23): a dispatch that queues no harness can no longer finish green

CB-62b's own witness trail is what made this unit unavoidable. Run 51184240741 was dispatched with a `sha` that a
force-push had orphaned: the workflow's `--depth=1` fetch resolved it to a parentless graft, so neither
`git merge-base` nor `TARGET^` could name a base, `BASE_SHA` came out equal to `HEAD_SHA`, the changed-harness diff
was empty, `detected=[]` made the witness job's `if` false, and the run finished SUCCESS having started no browser
and uploaded nothing to score. Note 2b of `.github/workflows/line5-browser-witness.yml` had already closed the case
where an operator *names* a harness that is absent from the target, and the plan step printed `NO_HARNESS_REQUESTED`
in a step that returned 0 — an honest log line attached to a dishonest verdict. The same empty diff also arrives
without any force-push, from any dispatch whose pin equals the tip its base was measured against, which is the
ordinary way to re-dispatch a witness that has already landed.

Three guards went into the detect step, and they are stated as refusals rather than messages: an unresolved target is
`TARGET_UNRESOLVED` (a failed `git rev-parse` leaves the literal argument in the variable, and every tree test below
it then fails quietly into zero), a parentless target is split by whether the clone is actually shallow, so the
repository's root commit is not misreported as a force-push, and any dispatch that ends with an empty harness list
prints `WITNESS_PLAN_EMPTY` with the cause that applies and exits 1. A pull-request-shaped plan with nothing changed
still skips legitimately — this workflow declares no `pull_request` trigger today, and the distinction is what keeps
the guard from becoming the note 1 warning about widening it.

`tests/test_witness_plan_refusal_contract.py` runs the snippet rather than reading it: it extracts the detect step's
`run:` block from the YAML, executes it under bash in a throwaway repository (two commits, a complete clone and a
`--depth=1` clone, a bash `jq` shim because the plan step's only jq use is assembling the array) and asserts nine
things — that a changed harness is queued in both shapes, that an explicit harness input on a merge head still
queues, that a requested harness absent from the target still refuses, that the three empty-plan dispatches exit 1
and each names its own cause, and that removing the guard's `exit 1` puts the green back. That last leg is the point:
without it the file proves only that the workflow prints a sentence. Locally: 9 passed, and the three witness-adjacent
contracts (`test_witness_ci_boot_contract.py`, `test_e2e_harness_register_census.py`,
`test_witness_report_gate_contract.py`) stay green with it at 37 passed total.

What WB-03 owes and does not claim here: the file only judges what runs once it is on main (note 1), so the runner-side
proof is a post-merge dispatch of an empty-diff pin, expected to end RED naming `WITNESS_PLAN_EMPTY`, recorded in the
unit after this one alongside the Actions legs that ran the contract.

### WB-03 landed and the proof it promised (PR #2743, 2026-12-23)

The Actions legs ran on head `bdfd9a1b4`: `test (3.11)`, `test (3.12)`, `test (3.13)` (`python -m pytest -q`, so
`test_witness_plan_refusal_contract.py` executed in all three matrices) and the four `typecheck` legs all pass, and the
rollup was green with the usual three red `Vercel – *` status contexts, which never gate. Squash `ece5bb0e1` has the
single parent `548a2cd99`; `git merge-tree --write-tree 548a2cd99 bdfd9a1b4` returns the tree `ece5bb0e1` carries
(`0e3a33f2a…`), and the landed diff against that parent is exactly the three paths the branch shipped, all three
blob-identical to the certified head - so the guard main now holds is byte-for-byte the guard the CI legs executed.
Reading the landed tree rather than the working copy, `TARGET_UNRESOLVED`, `WITNESS_PLAN_EMPTY` and
`PLAN_REFUSED_BEFORE_COUNT` are all present, and the contract on main is the 215-line executing version with its
negative control intact.

The promised runner proof then ran on that main: `workflow_dispatch` of `line5-browser-witness.yml` at
`sha=ece5bb0e1…` with no `harness` input, i.e. the exact shape that had gone silently green. Run **51207289860** ended
`completed / failure`, and the detect step printed

```
WITNESS_PLAN_EMPTY: 0 candidate(s) considered, 0 present on ece5bb0e1…
  cause: BASE_SHA equals HEAD_SHA (ece5bb0e1…), so the diff is empty by construction.
##[error]Process completed with exit code 1.
```

and no witness job started. That is the refusal WB-03 claimed, measured on the runner rather than in the sandbox.

## WB-03b (2026-12-23): a refusal and a skip may not share the run's last sentence

Run 51207289860 arrived RED for the right reason and described itself with the wrong words. Its log ended

```
NO_HARNESS_REQUESTED - the witness job will be skipped and this run produces no browser evidence
```

which is the sentence WB-03 left for a plan that legitimately requested nothing. The cause is an ordering fact inside
the detect step: it writes `harnesses` and `count` to `$GITHUB_OUTPUT` before it refuses, so the `always()` status step
receives `count=0` and has nothing in hand that distinguishes "nobody asked" from "the plan was refused". Both readings
matter to whoever triages a witness run, and the second is the one that used to be invisible.

The status step now reads `steps.detect.outcome` next to the count and has five branches instead of three:
`PLAN_REFUSED_BEFORE_COUNT` when detect failed before reporting a count, `PLAN_REFUSED - detect refused the plan it
computed (count=N)` when it failed after, `PLAN_MISSING_OUTPUT` when the step never ran at all, and only then
`NO_HARNESS_REQUESTED` versus `WITNESS_QUEUED count=N`. The count itself is untouched: WB-03's contract test asserts
`count=0` on a refusal, and the witness job's `if` still skips on it, so this changes what the run says, not what it
does.

`tests/test_witness_plan_refusal_contract.py` grew eight legs on the same principle as the nine already there - execute
the step, do not quote it. It extracts the status step's `run:` block and runs it under bash with the four
`(COUNT, DETECT_OUTCOME)` pairs the runner passes plus the skipped-step pair: `("0","failure")` must say
`PLAN_REFUSED` and must *not* say `NO_HARNESS_REQUESTED`; `("","failure")` keeps `PLAN_REFUSED_BEFORE_COUNT`;
`("0","success")` still reads as the legitimate skip; `("2","success")` reports its count; `("","skipped")` admits the
step never ran. One leg feeds the verdict step the count that a real refusing plan emitted from the shallow sandbox
clone, so the pairing is measured rather than hand-written. The last leg is the control: rebuild the WB-03 step by
deleting the two outcome branches and the `NO_HARNESS_REQUESTED` mislabel returns for `("0","failure")`, which is what
shows the fix load-bearing rather than decorative. Locally: 17 passed for this file, and the witness-adjacent
contracts stay green with it.

WB-03b landed the same clean shape, and its proof is measured on the landed history: squash `0e17d180f` has the single
parent `e91a22e3d`, `git merge-tree --write-tree e91a22e3d a264c454f` returns `c067045beab833f96cf31c7f950878a89e267a7a`
which is exactly the tree that commit carries, and the landed diff against that parent is the three paths the branch
shipped - `line5-browser-witness.yml`, this file, `test_witness_plan_refusal_contract.py` - all three blob-identical to
the certified head `a264c454f`. Three of three, nothing of another line rode in, and the remote branch is gone. That
matters for the next witness dispatch: the workflow main now runs is the five-branch verdict step, so a refusal cannot
arrive here wearing a skip's words.

## CB-64 (2026-12-23): the View menu's Toolbars rows read and write the rail document

Chapter 2 shows the user a flyout. "To show or hide a toolbar: 1. Right-click in the toolbar area, or choose View,
then Toolbars. 2. Point to Toolbars. 3. Select the toolbar you want to show or hide. A checkmark next to the toolbar
name indicates that it is currently displayed. After selecting the toolbar you want to show or hide, the menu closes"
(`docs/reference/help/engineering-v26/pages.txt:2341-2345`), and "To show or hide multiple toolbars: Choose View,
Toolbars, Customize" with a checkbox per toolbar and a Close button (:2347-2351), plus the reset entrance at :2296.
The row that grades those procedures (`help-topic-verdicts.tsv` row 180, 'Show or hide toolbars') had been left MATCH
on a stated exception: CUBI put the toggles directly in the View menu as `Toolbar: <name>` rows instead of a flyout.
That exception was not a shape difference. It was two different surfaces wearing one name.

The eleven rows in that position were never Help's toolbar list. `WORKSPACE_TOOLBAR_GROUPS` names the sections of
CUBI's own command strip - the band `renderToolbar` paints above the workspace, persisted under
`cubi:workspace-toolbars:<user>` and toggled by `[data-toolbar-group]` - while the toolbars a user shows or hides in
Chapter 2 are the twenty-four rail families of the user-scoped v2 document `cubi:workspace-toolbars:v2:<user>`
(`toolbarConfigStorageKey`, workspace-toolbar-config.ts:67-69). "Toolbar: Edit" therefore meant the
command strip's Edit section, and the rail family Edit could only be reached from the rail itself. The COV-02 scoring
recorded that as placement; CB-64 fixes it.

What ships is one read model and three entrances. `toolbarFamilyRows` (apps/web/src/workspace-toolbar-config.ts:561-585)
maps the v2 document to `{id, en, fa, visible, rail, custom}` in rail order, and main.ts:6181 feeds it into the shell
state (:6223) as `railToolbars` (typed at apps/web/src/workspace-desktop-shell.ts:618). The View menu builds
`view.toolbars` with a submenu of exactly those rows (apps/web/src/workspace-desktop-shell.ts:1715-1743) - labelled
after the toolbar itself in both interface languages, `checked: family.visible`, no invented list - then a separator
and `view.toolbars-customize`. `view.reset-all-toolbars` sits beside it (:1744-1751). All three commands are handled
against the stored document (apps/web/src/main.ts:3613-3624, :3626-3629, :3632-3639), through the same
`setFamilyVisible` and `resetAllToolbars` the rail menu calls, so hiding a toolbar from the menu and hiding it from
the rail are one write and CB-62a's rule about what a reset may touch holds on either path. Customize does not open a
second dialog: `openToolbarCustomizeFromMenu` (apps/web/src/workspace-toolbar-view.ts:1298-1311) asks the rail module
for the dialog it owns - it answers false when no rails are mounted, and the caller reports that instead of painting
an empty window. The eleven legacy rows keep their commands and get the honest label, `Main Toolbar: <name>`
(workspace-desktop-shell.ts:1752-1760), because that is the surface they govern.

Nine rows of the View alphabet and the icon contract follow from that. The flyout's family rows, Customize and Reset
All are `letterlessRow` exemptions (workspace-desktop-shell.ts:1183-1191) so the Hot Keys table's View letters do not
move, and `view.toolbars-customize`/`view.reset-all-toolbars` resolve `settings`/`undo` while the generated
`view.rail-toolbar-*` ids resolve structurally the way the `view.toolbar-*` rows already do
(apps/web/src/workspace-command-icons.ts:105-111, :314-316).

Seven unit tests in apps/web/src/workspace-desktop-shell.test.ts (the rows are the document, in document order, one
command each; each checkmark is the document's own `visible` flag including CB-62b's hidden five; the labels in both
languages; Customize after the families with Reset All as its own row; the command strip keeping its commands and
naming its surface; no View letter and one icon each; the *rendered* popup carrying the rail rows and ticking only
the displayed families) plus one in apps/web/src/workspace-toolbar-rails.test.ts (the Customize entrance refuses to
invent a dialog over an unmounted rail). The browser half is eight new records in
apps/web/e2e/toolbar-rails-v26.mjs - :1519 the list, :1551 the three-way tick equality between flyout, rails and
dialog, :1589 the hide taking a toolbar off its rail and closing the menu, :1608 the hide surviving a reload, :1629
the same row restoring it, :1665 View > Toolbars > Customize opening the rail dialog with the same rows and ticks,
:1720 View > Reset All Toolbars restoring Ch.2's first-run split and leaving the custom toolbar alone, and :1770 the
command-strip rows leaving every rail toolbar alone - which takes that harness from 38 observations to 46. The
register row, `line5-closure-census.mjs`'s pin and the "records 38 observations" sentence in thirty ledger rows move
to 46 only from the downloaded artifact, by `scenario-register-row-sync.mjs`, in the same PR's second commit. Nothing
here scores a row on prose.

The artifact for Actions run 51232977686 on 4a65a5138 measured 46 scenarios, 46 pass and 0 fail, with no exceptions, console
errors or API failures, and the eight CB-64 records quoted above are in its scenario JSON as `rail-38` to `rail-45`.
`scenario-register-row-sync.mjs` rewrote the register row from that JSON to `VERIFIED 46 0 46+0-46` on run 51232977686,
`line5-closure-census.mjs`'s pin moved from 38 to 46, and the "records 38 observations" sentence in the thirty ledger rows
that carry it reads "records 46 observations", each with the run and head appended. The historical clauses in those rows name
the heads and runs they were written for and were left alone. A second move came from outside: HS-009 (#2748) inserted 37 lines above this unit's `main.ts` anchors in `origin/main` at 7adb541d4, so every `main.ts` cite in line 5's ledger rows and in the CB-64 paragraphs above moved +37 - twelve numbers, four of them written bare (`main.ts:6144`, `(:6186)`, `:3589-3592`, `:3595-3602`) and therefore invisible to a prefix-only sweep - each proved by content rather than arithmetic: the source line the old number named is the line the new number names. CB-61's `main.ts:3566-3576` in the row-184 sweep above is not one of them: it is quoted as measured on its own head.

Run 51225408765 was the first dispatch on this head and it came back RED on the harness, not the product: the gate
line read `verdict=RED status=failed scenarios=38 pass=37 fail=1 gitHead=fc35e4a8b testedCodeSha=fc35e4a8b`, and the
run said `ASSERTION_FAILED: the rail document cannot be read`. Two defects in my own new block caused it. The reader
asked `localStorage` for the bare `cubi:workspace-toolbars:v2`, which is only the legacy migration source:
`toolbarConfigStorageKey` (workspace-toolbar-config.ts:67-69) writes the user-scoped key, exactly as
`admin-currencies-rail-v26.mjs:300` records and `activity-usage-spreadsheet-top-v26.mjs:991` reads. And one
`page.evaluate` string ended in `}))` with no call, so the page was handed a function instead of a result;
`harness-selectors.test.mjs`'s un-invoked scan named it at toolbar-rails-v26.mjs:1731 and turned the `web` and
`typecheck (apps/web)` legs red on the same head, which is what made it cheap to find. The instrument earned its keep:
the guard wrote the failure, and the fixed block keeps the eight records on the lines the ledger cites.

Run 51230908192 on `1c607d952` then got two records further - `scenarios=40 pass=39 fail=1`, the flyout list and the
three-way tick equality GREEN - and died at toolbar-rails-v26.mjs:1586 with `Cannot read properties of undefined
(reading 'length')`. Third defect, again mine: my rail-delta loop read an identifier named `painted`, which the
first-run scenario at :408 declares as a *number*, so `painted[rail]` was undefined. A scan of the block for
identifiers read from an outer scope and not declared inside it now names exactly one such use, and it is gone: the
before-state is the block's own `railSets`. The gate on that head is the same as before - `node --check`, 38/38 in
`harness-selectors.test.mjs`, 1834 lines and 46 `record(` sites, the eight records still on :1519, :1551, :1589,
:1608, :1629, :1665, :1720 and :1770.

The ledger work for the same head: +82 lines in workspace-desktop-shell.ts moved every cited line below them, so 121
path:line cites across the sixteen line-5 rows of `help-topic-verdicts.tsv` were re-pinned from the `git diff -U0`
hunk map and content-checked against the working tree - each cited range must still be findable, line for line, at
the line the ledger now names. Four cites that were already wrong were repaired rather than shifted: the "mirrored in
the View menu" clause (those lines are the command strip now), `resetFamily` named at workspace-toolbar-config.ts:475
instead of inheriting the previous file, Help's own docs/reference/help/engineering-v26/pages.txt:2375-2378 named instead of being read as a source cite,
and the density claim re-pointed to the responsive record at toolbar-rails-v26.mjs:992. Rows 161-193 now carry 275
code cites, every one of them inside its file and on a non-blank line (four were not, on the previous head);
`line5-closure-census.mjs` stays green and all six of its planted falsifications stay caught.

No verdict changes. Row 180 was MATCH and is MATCH on true evidence now; rows 178 and 179 stay PARTIAL because of
what CB-64 does not touch - no menu customization exists to reset, and Help's per-icon Reset still restores the label
only, which is CB-63. `cubi-shortcut-catalogue.tsv` was regenerated by `scan-shortcut-catalogue.mjs` for the same
line shift (27 rows, the shell line-number column only, `CHECK OK: 27 shortcut rows match DESKTOP_SHORTCUTS.`), the
way CB-61's +35 lines did.

CB-64's row (#2747) is measured on the landed history: squash `714a139ea` has the single parent `fd93e3ffd`,
`git merge-tree --write-tree fd93e3ffd 9ea119060` returns `1939f3d28b62`, which is that commit's tree, and the landed
diff is exactly the thirteen paths the branch shipped, every one blob-identical to the branch head. Two things happened
between the branch and that parent, and both are in the record rather than papered over. `origin/main` moved twice while
the gate ran: first #2748 and #2751 came in together at `7adb541d4` and were merged into the branch (`d179c8157`), which
moved every `apps/web/src/main.ts` anchor this unit cites by +37 and forced a content-gated re-pin of twelve cite
numbers; then #2752 landed as `fd93e3ffd` while the last leg was still running, and rather than burn a second full suite
on a docs-only move its four paths (`build-toolbar-parity.mjs`, `help-toolbar-parity.tsv`, `toolbar-verdicts.tsv`,
`tests/test_toolbar_parity_check.py`) were measured against a trial merge - none of them inside the witness read set,
the parity check exiting 0 with `139 Help rows, 139 verdicts`, its new test 4 passed, and this line's census GREEN
with all six falsifications caught - and the trial merge was aborted so the certified head stayed the one CI ran.
The witness itself was then re-dispatched on the landed tip, which is what makes the certificate main-reachable: run
`51250132797` on `714a139ea` reads `FILE toolbar-rails-v26/evidence.json verdict=GREEN status=passed scenarios=46 pass=46 fail=0 gitHead=714a139ea testedCodeSha=714a139ea capturedAt=2026-12-23T04:51:51.793Z`,
and `scenario-register-row-sync.mjs` rewrote the `toolbar-rails-v26` register row from that
downloaded artifact alone, with the seven `CB53_SYNC_CONTROL` falsifications refused first and the thirty ledger
attestations naming this run beside the one that scored the branch head.


#2755 is the follow-up that pinned CB-64's certificate to the tip it actually landed on, and its own
landing was measured the same way: squash `14fc0095b` has the single parent `7ae4ad628`,
`git merge-tree --write-tree 7ae4ad628 5b9b008e8a` returns `f0543bb8978f9ea002de840553df6c5f1b14f610`, which
is that commit's tree, and the landed diff is exactly the three paths the branch shipped. Two of them are
blob-identical to head `5b9b008e8a` - this journal and `help-topic-verdicts.tsv`. The third is
`docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv`, which landed as a one-row union: line 4's
`users-edit-save-v26` row (run 51246699730) came in through `7ae4ad628` while #2755 was open, so the
squash carries that row beside the `toolbar-rails-v26` row this unit re-synced. Nothing else in the
register moved, which is what the row-level comparison above measures rather than a line count.

## CB-65a (2026-12-23): the keyboard matrix had no check, so its verification was a rewrite

`docs/qa/tools/v26-help-parity-audit/build-key-matrix.mjs` never implemented `--check`. Measured on
pristine `origin/main 073fad7ce`: the flag was an unknown argument, the tool fell through to the
generate path, rewrote both committed matrices and exited 0 - TSV 185017 -> 149142 bytes with 136 of
138 lines changed, MD 62731 -> 54470 bytes with 122 added and 124 removed. So the instrument that
should have reported keyboard-matrix drift reported success while causing it, and dirtied the checkout
it was meant to audit. `tests/test_toolbar_parity_check.py` booked this exact class for the sibling
tool on 2026-12-22; the trap stayed open here until this unit.

What the tool does now: `--check` classifies, compares each versioned artefact against what the
generator would write, prints one `DIFFERS` line per artefact with the byte and line counts on both
sides and the first differing line, and exits 1 on drift without writing (`CHECK RESULT RED
written=0 compared=2`); `--dry` writes nothing and prints no comparison; an argument the tool does not
know is refused with exit 2 and `USAGE_ERROR unknown_arguments` before any input is read; and
`KEY_MATRIX_OUT_DIR` redirects the versioned outputs outside the repository, which is what lets a
tracked test run the generator without making the checkout its bench.

The redirect exposed a second trap that had to be closed in the same unit. `core.autocrlf` is true on
this host and the repository carries no `.gitattributes`, so the two matrices are LF blobs that arrive
as CRLF in the worktree - 185017 -> 185154 and 62731 -> 62883 bytes - while `git status` still calls
the tree clean. Comparing raw bytes would have made the new flag report "first difference at line 1"
for a matrix that agrees with the generator on every line, i.e. permanently red and therefore
unreadable. The comparison is newline-normalised, and a difference that disappears under normalisation
is printed as `CHECK NOTE eol_only ...` and counted in `eol_only=` rather than treated as drift.

Measured controls (D:/Temp/cb65a-probe2.py, cb65a-probe3.py against the patched tool):

- `--chech` -> exit 2, `USAGE_ERROR unknown_arguments --chech` on stderr, no `matrix rows` line, empty
  redirect directory, committed matrices unchanged.
- `KEY_MATRIX_OUT_DIR` pointing at a directory that does not exist -> exit 2, `USAGE_ERROR
  out_dir_missing`, before any row is classified.
- in-place `--check` -> exit 1 with `CHECK RESULT RED written=0 compared=2 eol_only=0` and two DIFFERS
  lines that each say `(normalised from 185154B CRLF on disk)`; the sha256 of both committed matrices
  and `git status --porcelain` are identical before and after the call.
- generate into a redirect, then `--check` on its own output -> `CHECK RESULT GREEN written=0
  compared=2`, so the verdict is derived from the comparison rather than printed because the tool ran.
- the same two artefacts rewritten with CRLF -> still GREEN, with `eol_only=2` and two `CHECK NOTE
  eol_only` lines naming 137 and 150 CRLF endings. Normalisation did not mute falsifiability: one
  planted character in the CRLF copy turned it RED, naming the file, `(normalised from 149279B CRLF on
  disk)` and `first difference at line 2`, and restoring it returned GREEN.
- `--dry` -> `DRY RESULT written=0`, an empty redirect directory, and no `CHECK RESULT` line at all.
- the tracked test `tests/test_key_matrix_check.py` (6 legs) is `6 passed in 9.12s`; as a negative
  control the tool was reverted to `HEAD` and the same file gave `4 failed, 2 errors`, including the
  fixture catching an unredirected generate touching the committed matrices, which is the proof the
  legs exercise the fix and not their own scaffolding.

**CB-65b owns the drift this check now reveals, and it is not "regenerate the matrix".** The committed
TSV carries per-row cascade evidence from probe stage `stage41`, while the generator on a clean
checkout prints `Evidence stage: stage23c(missing en-cascades.json)`: `apps/web/e2e/artifacts/` is not
tracked at all, so the stage that produced the committed rows cannot be re-read here and regeneration
replaces newer evidence with older. The committed MD also carries hand-written paragraphs the
generator never emits - line 9 is `Post-stage correction: CB-42 (2026-12-17, head 70f900421)...
which is where the sibling tool's PR #2643 class of drift lives. Reconciling means either committing
the stage evidence the way `docs/workspace/evidence/act008-gantt-pan-zoom-2026-12-23/` carries its
witness JSON, or carrying the prose into the side the generator derives from; only then can a
blocking CI leg run `build-key-matrix.mjs --check`. Wiring that leg now would gate on a red the fix
cannot resolve, so `tests/test_key_matrix_check.py` pins the no-write invariant and accepts either
verdict, which keeps this unit's evidence honest and leaves CB-65b nothing to inherit silently.
## CB-63b (2026-12-23): the CB-63 witness died twice on the served preview, and the record was the bug

CB-63 (#2759, landed as `2f0be5c4b`) was green in every local gate and red in Actions, twice, on one line:
run 51266875169 on `073fad7ce` and run 51272163320 on the landed tip `2f0be5c4b` both reached 32 of 33
scenarios and stopped at `ASSERTION_FAILED: the style rows do not name the icon the menu was opened on:
{"anchor":"layout.columns","scope":"button","checked":["text"]}`. The anchor in that message belongs to the
icon the *previous* gesture opened, which is the tell: this was never a report about the icon being tested.
The runs' own gate says the same thing in numbers -
`FILE toolbar-rails-v26/evidence.json verdict=RED status=failed scenarios=33 pass=32 fail=1 gitHead=2f0be5c4b`.

Two harness assumptions produced it, and neither is the product. First, `rightClick` waits for *any*
`.cp-tool-menu`, and CUBI leaves the icon menu open after a style click so its checkmarks show live state, so
the read taken immediately after the next right-click returned the stale menu. Second, the claim "styling
Columns reached the icon beside it" compared the neighbour's checked style to the constant `icon`, while an
untouched icon reports the toolbar default resolved through `buttonDisplayStyle` - `text` on the served
preview, `icon` at the desk that authored the record. That is the WB-01/WB-02/WB-03 class exactly: a
witness that measures the local document rather than the served one.

The repair is in `apps/web/e2e/toolbar-rails-v26.mjs` only, and it makes the block stricter, not softer:

- `openIconMenu(page, commandId, familyId)` (:244) closes whatever the previous click left open, right-clicks
  the named icon, and waits until the style rows name *that* icon before anything is read; `iconMenuStyles`
  (:255) returns the row count, the anchor, the declared `data-tool-menu-scope` and the checked styles.
- The granularity block (:1264-1298) reads the toolbar default from the neighbour's own untouched menu
  (:1272, `iconDefault` at :1274) before styling anything, asserts that `beforePaint.style` equals it, and
  derives `altStyle`/`otherStyle` from it. Applied, independent, kept-across-reload and after-Reset style
  claims are all now relative to what the rail starts with, so the same assertions hold on a preview whose
  default differs from this laptop's.
- Three records gained the values they were measured against (`toolbarDefault`, `applied`); names and count
  are unchanged, and the patch script asserts 48 `record(` call sites before and after rather than trusting
  the edit. Worktree 130829 -> 133356 bytes, blobs 128936 -> 131423, +72/-32, pure CRLF, `node --check` clean.

The ledger moved with the harness. `D:/Temp/cb63b-cite-map.py` took each cited line's *text* from the
pre-commit blob and found it again in the post-commit one - 18 distinct lines, 0 ambiguous, 0 unmapped - so
rows 160-192 were re-pinned by content (416->447, 450->481, 467->498, 519->550, 532->563, 614->645, 661->692,
797->828, 866->897, 911->942, 944->975, 959->990, 992->1023, 1221->1252, 1295->1334, 1433->1473, 1578->1618,
1829->1869), not by a shift rule; 31 rows changed, every one of them inside this line's range, 6 cells and
193 CRLF records preserved, and a `grep` over rows outside 160-192 confirms no other row cites a line this
unit moved. Row 186's first outstanding divergence is now the measured pair of runs with their assertion text
and both root causes instead of a promise that a witness is coming, and its thirteen named record cites were
read back off the new harness: all thirteen land on `record(` call sites. Row 186 stays PARTIAL.

Measured on `1f989e8cb`: 76 tests across `harness-selectors.test.mjs`, `witness-boot.test.mjs` and
`witness-control.test.mjs`; 34 in `apps/web/src/workspace-toolbar-rails.test.ts`; `line5-closure-census.mjs`
GREEN with all 6 planted falsifications refused under `LINE5_CENSUS_CONTROL=1`. None of those is the witness:
run 51276873713 was dispatched on the pre-rebase head and 51278094170 on this one, and PR #2765 does not
merge before a run on a main-reachable head is green with `scenarios=33 pass=33 fail=0` in its artifact gate.
Only then is the `toolbar-rails-v26` register row re-synced from the downloaded artifact and row 186
re-graded on that evidence.

## CB-66 / CB-66b (2026-12-23): five dispatches died before the Replace witness reached the engine, and each death named the layer that owned it

`ENG-KEY-K037` was the keyboard ledger's only BLOCKED row whose surface had already shipped. HS-002 left
`edit-replace-v26` in the unregistered pin because its newest retained artifact was a RED witness, three dispatches on `main`
heads died with `WAIT_TIMEOUT: first load document` and no frame at all, and the row's own premise - "Replace
has no surface", citing `workspace-dialog-inventory.md` row 34 as Missing - had been falsified by PR #2351 a week
earlier. So the unit was not a ledger edit waiting on a product decision: it was a harness that had never produced a
scorable artifact, over a dialog nobody had ever driven to the engine.

| run | dispatched from | tested | outcome | what it localised |
| --- | --- | --- | --- | --- |
| 51170493961 | `main` @ `6d67e483a` | `6d67e483a` | RED, 1 leg / 0 pass / 1 exception / 0 frames | `WAIT_TIMEOUT: first load document` - kept as history: WB-02 had retired the launch flake and the document still never arrived |
| 51286857201 | `main` @ `71021ac1c` | `d85a360f6` | RED, 1 leg / 0 pass / 1 exception / 0 frames | the same `WAIT_TIMEOUT` on a second `main` head, which is what ruled out a one-commit flake |
| 51301455792 | `main` @ `fc2b69f64` | `4ad3dc99a` | RED, 1 leg / 0 pass / 1 exception / 0 frames | the harness waited on `/app?view=live` before it authenticated; the preview answers 302 to `/login`, and `Page.navigate` resolves by waiting for `location.href` - `preview-e2e.mjs:2173-2180` on the head it tested, which is `:2229-2232` from `7ddd9d43b` to this one |
| 51307016330 | this branch @ `7ddd9d43b` | `7ddd9d43b` | RED, 4 legs / 2 pass / 2 fail / 1 frame | `ASSERTION_FAILED: the Edit > Replace menu row is missing or disabled` - the rows render inside the popup (`workspace-desktop-shell.ts:2360-2361`), which the visible-row filter read while it was closed |
| 51319868914 | this branch @ `4a37680e4` | `4a37680e4` | RED, 7 legs / 5 pass / 2 fail / 4 frames, **0** apiFailures | `ASSERTION_FAILED: the apply button is missing or disabled` - `press` waited a flat 900 ms for a region the awaited preview fills in |
| 51322411837 | this branch @ `e6338947e` | `e6338947e` | GREEN 8 / 8 pass / 0 fail, 5 frames | the artifact this row is scored from |

The last four columns are read out of each run's own artifact (`gh run download`, then `report.json`), not from the
dispatch notes that used to hold this table. The two head columns are separate because they are separate facts:
`head_sha` is the branch tip the dispatch ran against, `gitHead`/`testedCodeSha` is the commit the preview served,
and they differ on the first three rows - which is also why a line number quoted from an artifact has to say which
head it is valid on.

Between the fourth dispatch and the fifth the served walk found the product defect. `replacePreviewBody` carried the
find/replace pair in a sibling key with `value: null`, while the engine validates the pair *as* `value`
(`src/construction_pm/global_change_api.py:532-534` into `_validate_replacement` :352-363), so every Replace preview
the shipped dialog sent answered **400**. `4a37680e4` puts the pair on `value`, widens
`GlobalChangeAssignmentValue` to say the pair belongs in that domain, and pins both halves in
`apps/web/src/workspace-replace.test.ts`, which had previously asserted the deviant shape and so proved nothing about
the wire. Two more served-run findings were harness bugs with product-shaped causes: the boot took its locale from
`navigator.language` (`apps/web/src/main.ts:9565`), so the walk witnessed Persian captions on this desktop and English
in CI until it pinned the locale after login; and scenarios 03-05 searched for the literal "activity", which is the
*field's* name, so the engine's correct **404 `GLOBAL_CHANGE_NO_MATCHES`** was being read as a failure - the needle
now comes off the first painted row, and scenario 04 additionally asserts a non-zero *changed* count, the half that
says the pair reached `_apply_assignment` rather than only producing a hit list.

Two instruments came out of it, not just a green run. `edit-replace-v26` joins `CI_CERTIFIABLE` in
`tests/test_witness_ci_boot_contract.py`, and because that file's four rules were satisfied by the broken harness,
`apps/web/e2e/harness-selectors.test.mjs` gained the rule **no witness harness waits on the guarded /app route before
it authenticates**, with the two legitimate escapes (`edit-find-v26.mjs:515`'s `.catch`, `workspace-shell-v26.mjs:149`'s
expected redirect) allowed by name and both negative controls live.

The row moved through the registration chain rather than by hand. `edit-replace-v26` joined `CI_CERTIFIABLE`'s twin
list in `scenario-register-row-sync.mjs` (with the exclusion sentence rewritten so only `page-setup-v26` stays
deliberately absent), an honest empty 11-column placeholder went onto the register, the sync was run dry, then in
control mode, then with `--apply`, and what it wrote into the register's new row is the artifact's own numbers:
`edit-replace-v26 VERIFIED 8 0 8+0-8 github-actions run 51322411837 (line5-browser-witness) 8/8 8/8
verified-ci-witness`. The keyboard disposition flipped through the generator rather than by counted in-place edit.
`build-key-matrix.mjs` publishes `K037`'s verdict, citation, basis and `why`; the five cells only this unit measured
went in as their own commit (`1d7691132`) so `key-matrix-drift-provenance.mjs --emit` could blame them and derive the
carry from it instead of from this journal, and `--verify` re-derives all of them. What got installed is the
regenerated pair: `K037` reads `RESOLVED_BY_CB66`, and the `.md` mirror's row, `Status tally:` line, divergence-class
list and post-stage-corrections line came out of the same rule. `--check` is GREEN on this head
(`written=0 compared=3 eol_only=1`) while it stays red on pristine main for the stage41/stage23c drift CB-65a booked
- the difference is this branch's overrides, not a change in the tool's verdict on main. The census
re-pinned with it (`line5-closure-census.mjs` GREEN, and `LINE5_CENSUS_CONTROL=1` refuses all 6 planted
falsifications with exit 0):

```
census keyboard=136 ({"VERIFIED":97,"BLOCKED":10,"DOCUMENTED DIVERGENCE":29}) context=193 ({"VERIFIED":180,"BLOCKED":9,"DOCUMENTED DIVERGENCE":4}) search=52 ({"VERIFIED":44,"DOCUMENTED DIVERGENCE":8})
census toolbar=139 ({"MATCH":84,"ENTERPRISE_SCOPE":6,"PARTIAL":27,"GAP":16,"DOCUMENTED_DIVERGENCE":5,"P6_DESKTOP_ONLY":1}) register=137 rows, line-5 verified=26 partial=1 zero-scenario=2
GREEN: line 5's four ledgers and its witness rows are in the closed dispositions this census pins
```

The block is quoted from the merged tree, which the head reached a third time while #2775 waited on its python legs:
`origin/main` gained `2d05b599f` and line 4's `78b92c16f` (#2773, Admin Categories walked in Chromium), so the branch
merged `78b92c16f` as `701f6329f`. One path conflicted - the shared register TSV, where both lines had appended a row at
the end - and the resolution is union in landed order: main's `admin-categories-v26` row first, this unit's
`edit-replace-v26` row last, each copied byte-for-byte out of the conflict rather than retyped (`crlf=138`,
`bare_lf=0`, and `git diff --check` flags only a trailing space that is already in line 4's own landed row). That is
why the register total reads 136 where this section said 135: line 4's row moved the shared count, and no line-5 number
did - `line-5 verified=26`, `partial=1`, `zero-scenario=2`, keyboard 136 = 97 VERIFIED / 10 BLOCKED / 29 DOCUMENTED
DIVERGENCE, context 193, search 52, toolbar 139 all identical before and after the merge.

A fourth move followed while the legs ran: line 3's HS-014 (`#2779`, landed as `8f4cd94db`) converted
`activity-udf-values-v26`, `external-applications-v26` and `formula-columns-v26` onto the shared boot and rewrote two of
the instruments this branch edits, so the branch merged `8f4cd94db` as `71aa2bc9b`. Three paths conflicted, all the same
shape - both lines appending at one place - and all three resolved by union: the row-sync allow list and the boot
contract's `CI_CERTIFIABLE` keep line 3's three names and this unit's `edit-replace-v26`; the residue prose in
`tests/test_e2e_harness_register_census.py` keeps HS-006's reading of `edit-replace-v26` as the history it is and adds
what CB-66 spent on it. That merge also caught a defect this branch had shipped in its own text: the wrap
`...have spent twelve of them between them, # HS-012 and HS-013 have spent twelve of them between them, and the four
below` duplicated a clause and asserted a residue count that main had already moved to two. The merged sentence reads
fifteen spent by HS-005b through HS-014, the sixteenth by CB-66, one name left in the pin. Neither merge moved a line-5
number: the census on `71aa2bc9b` still prints `register=136 rows, line-5 verified=26 partial=1 zero-scenario=2`, the
keyboard matrix TSV is blob-identical to the one on the head the witness ran against, and the three ledger tests are
61 passed where they were 59 before line 3's two HS-014 tests arrived.

Main moved a fifth time, and this one arrived clean: line 3's HS-015 (`#2784`, landed as `7e0af0d99`)
converted the audit's serial drivers and the visual-QA tools to resolve their own checkout, and added
`tests/test_qa_tools_host_paths.py` - a gate that walks `docs/qa/tools`, `docs/workspace/qa`, `apps/web/e2e` and
`scripts` for machine-specific paths and parses every live tool it finds. This branch took it as `be4405c5f` with no
conflict at all, the first of the five moves that needed no union, but it is not inert for line 5: five of this
unit's 31 paths sit inside the roots that new gate scans (`apps/web/e2e/edit-replace-v26.mjs`,
`apps/web/e2e/harness-selectors.test.mjs`, `build-key-matrix.mjs`, `line5-closure-census.mjs`,
`scenario-register-row-sync.mjs`), so the merged tree was measured against it instead of assumed - none of the
five names a user-profile path, all five pass `node --check`, and the gate itself prints `6 passed` on the merged
tree. The whole battery re-ran on that same tree: 19 gates as wanted, the three ledger tests still `61 passed`,
the gate contracts `21 passed`, and the census still reads `register=136 rows, line-5 verified=26 partial=1
zero-scenario=2`. The merge moved no line-5 number; it only added a neighbour that now watches this unit's own
files.

Main moved a sixth time, and this one was not inert: line 1's ADM-004n (`#2781`, landed as `2fe1a78e4`) added a
witness of its own to the same two instruments this branch edits, and the ai-assistant stdio fix (`#2787`, `78de3204c`)
arrived with it. The branch took both as `98e1aea9d`. Two paths conflicted, both the append-at-one-place shape, and both
resolved by byte-for-byte union with main's entry first: the register TSV carries line 1's
`adm004n-application-wide-prefs-v26` row above this unit's `edit-replace-v26` (`crlf=139, bare_lf=0`, and
`git diff --check` flags only a trailing space that is already in line 1's own landed row), and the row-sync allow list
keeps line 1's comment and name before this unit's. That is why the register total reads `137` where this section said
`136`: line 1's row moved the shared count and no line-5 number did - `line-5 verified=26`, `partial=1`,
`zero-scenario=2`, keyboard 136 = 97 VERIFIED / 10 BLOCKED / 29 DOCUMENTED DIVERGENCE, context 193, search 52,
toolbar 139 all identical before and after. HS-015's host-path gate re-ran green on the merged tree (`6 passed`), and
the battery re-ran with it: 19 gates as wanted, the three ledger tests `61 passed`, the gate contracts `21 passed`.
One cite genuinely moved: line 1's commit pushed `navigator.language` from `apps/web/src/main.ts:9547` to `:9565`, and
this section's cite was re-pinned to the line the merged tree actually has rather than left quoting a comment
delimiter.

Main moved a seventh time while the landing kit was being recorded, and the guard called it non-inert even though
git merged it without a conflict: line 3's HS-014b (`#2788`, `a42cf01de`) appends its own census gate to
`tests/test_e2e_harness_register_census.py`, a path this branch also edits, and inertness is decided by whether a main
move touches one of my paths or a gate input, not by whether the hunks collide. The branch took it as `2ba29f381`. The union is
clean rather than merely committed: this unit's own patch on that file is `patch-id --stable` `4930052edca637cdc3915a88888c675952350f4d` both before and after
the merge, the merge adds `157` lines to that file and removes none, and main's appended block sits byte-identical at the
tail (worktree `crlf=1510`, bare LF `0`). Line 3 edits the end of the file and line 5 edits its header prose and
`UNREGISTERED_BASELINE`, which is the same instrument shared at opposite ends rather than the same lines.

Two counts move across this merge and neither is line 5's. `tests/test_e2e_harness_register_census.py` now carries line
3's two HS-014b tests, so the ledger run reads `63 passed` where the paragraph above recorded `61 passed`; the gate
contracts stay `21 passed`, and the battery re-ran green on the merged tree with `19` gates as wanted. HS-015's
host-path gate re-ran on it too (`6 passed`). The census block above is re-quoted from a fresh run on this tree and is
character-identical to the one booked for the sixth merge: `register=137 rows`, `line-5 verified=26`, `partial=1`,
`zero-scenario=2`, keyboard 136, context 193, search 52 and toolbar 139 - line 3's move touched none of them, and no
path outside this unit's own thirty-one entered or left the branch.

Main moved an eighth time before the squash, and this one could not be measured as inert at all: line 3's HS-014c
(`#2790`, `376c31abf`) re-sources the `external-applications-v26` row inside
`docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv` - the register itself, which is both a path this branch edits
and an input three of this unit's gates read. The branch took it as `f3c83f823` (parents `8c48549ff` and
`376c31abf`). The union is again the byte-for-byte kind: on the merged blob line 3's row equals main's and this
unit's `edit-replace-v26` row equals the pre-merge branch's, my own patch on that file is `patch-id --stable`
`60c962714c6ee838698c9e0fc106758a4cd4544c` before and after the merge, no row entered or left it, and the blob stays
LF-normalised (`bare CR 0`) with the worktree at `crlf=139, bare_lf=0`. Line 3 rewrote line 42 of that file and
this unit's row is line 139, so the shared instrument is met at opposite ends rather than on the same lines.

Two things come back better than they were. `git merge-base origin/main f3c83f823` is `376c31abf` itself, so main
is an ancestor once more and `git merge-tree --write-tree 376c31abf f3c83f823` predicts `cbc69dd904c1`, which
equals the head tree: the landing proof returns to the strong shape (blob identity by construction) instead of
the per-path fallback the eighth move would have forced. And the census block is re-quoted from a fresh run on
this tree, character-identical to the seventh merge's: `census toolbar=139 ({"MATCH":84,"ENTERPRISE_SCOPE":6,"PARTIAL":27,"GAP":16,"DOCUMENTED_DIVERGENCE":5,"P6_DESKTOP_ONLY":1}) register=137 rows, line-5 verified=26 partial=1 zero-scenario=2` - line 3's rewrite is one row
of a toolbar family this unit's walk does not read, and no path outside the thirty-one entered or left the
branch. The battery re-ran on it with `19` gates as wanted, the three ledger files at `63 passed`, the gate
contracts at `21 passed`, and HS-015's host-path gate at `6 passed`.

Main moved a ninth time, and this move is the one that made CI red rather than merely inconvenient: line 3's
HS-016 (`#2791`, inside `eb8dd1f70`, with the oauth route `2ac7c2a08` behind it) adds
`tests/test_register_run_claim_gate.py`, a gate that reads every `run <id>` citation in the register back from
the Actions API against the committed map `docs/qa/tools/v26-help-parity-audit/register-run-claims.json`. On
`04bae3f50` it refused three tests on `test (3.11)` and `test (3.12)` because `edit-replace-v26` cites run
`51322411837` - this unit's witness run, made after line 3 captured their map, so no map of theirs could have
named it. The branch took main as `d72ce214a` (parents `04bae3f50` and `2ac7c2a08`). The union is the
byte-for-byte kind again: `chart-box-v26`, `reports-cascade-v26`, `resource-explorer-v26`, `summarize-v26`, `tools005-summary-periods-v26` came in exactly as main rewrote them, this unit's `edit-replace-v26` row
is byte-equal to the pre-merge branch's, my patch on that file is `patch-id --stable`
`60c962714c6ee838698c9e0fc106758a4cd4544c` - unchanged from the eighth merge, which is what it should be, since nothing here
re-touched the register - and no path outside the thirty-one moved (`31` mine,
`15` incoming, the register the only shared one, zero of my blobs altered by the
merge). The register holds `137` rows against main's `136`
because the extra row is the one this unit witnesses; the blob stays CRLF-clean at
`crlf=139, bare_lf=0`.

The gate was satisfied the way the instrument intends, not by editing it: `register-run-claims.mjs --fetch`
re-captured the map from the API, and the re-capture is a pure superset - `114` runs
against main's `113`, with `51322411837` the only addition, no run removed, and no run whose status, conclusion
or head line 3 had measured changed; only `captured_at` moved, from `2026-12-24T01:59:17.789Z` to `2026-12-24T02:58:10.848Z`. The new entry reads `completed|success` on head
`e6338947e`, which is the head the row books. `--check` now prints
`register 137 rows, 120 citations, 114 distinct runs, 47 rows cite no run, 0 cited runs absent from the map` and `9 claims, 0 rows refusing`.

The battery grew to fit the gate that can now fail this unit: 23 legs as wanted on `d72ce214a`
(the four HS-016 legs added to the nineteen), the three ledger files at `63 passed`, the gate contracts at
`21 passed`, and `tests/test_register_run_claim_gate.py` itself at `5 passed`. The census line is
re-quoted from a fresh run on this tree rather than carried: `toolbar=139 ({"MATCH":84,"ENTERPRISE_SCOPE":6,"PARTIAL":27,"GAP":16,"DOCUMENTED_DIVERGENCE":5,"P6_DESKTOP_ONLY":1}) register=137 rows, line-5 verified=26 partial=1 zero-scenario=2`.

Three documents that asserted the old state were recounted from the ledger, not edited by hand.
`CUBI_V26_BLOCKED_AND_DIVERGENCE_INVENTORY_2026-12-09.md` carried CB-65b's recount of 96/11/29, which was right on
the tree it was written on and stale on this one: its header now states the measured 97/10/29 and keeps 96/11 as the
figure that earlier recount produced, `BLOCKED_MISSING_WITNESS` falls 1 to 0 with `K037` out of it, and
`BLOCKED_MISSING_SURFACE` stays at the 2 CB-65b measured rather than the 4 the pre-merge branch still carried. Two
headings there became closure notes - `K037` here, and `K134`, which TOOLS-002 closed and that file had not been told
about. `workspace-dialog-inventory.md` row 34 had its `Missing` become a `Partial` that names what the walk measured
and what it did not (direction and match case). `tests/test_e2e_harness_register_census.py` lost `edit-replace-v26`
from `UNREGISTERED_BASELINE` and the stale "newest witness is RED" bullet became the CB-66 record above.

**What this does not claim.** The definitions window's own `replace_text` round trip, booked as CB-66c - and
booked as unmeasured, not as known-broken. This unit first read it as posting the sibling-key shape the engine
refuses, and that reading was wrong: `assignmentDocument` (`apps/web/src/global-change-contract.ts:317-328`) puts the
pair on `value`, which is where `src/construction_pm/global_change_api.py:254-257` reads it, and no `replace_text`
plan body in `src/construction_pm` carries a `replacement` key at all. What is actually open is which shape the wire
carries after a round trip: the window sends `step.preview.body` from the server's plan (`parsePlannedStep` at
`apps/web/src/global-change-api.ts:598`, forwarded unchanged by `driveStepBody` at
`apps/web/src/workspace-global-changes.ts:335-336`), and `assignmentFromDocument` at `:546-559` reads a stored
document back as `{value: "", replacement: pair}`. No witness drives a `replace_text` statement through that window.
Neither does it claim `Ctrl+R` opens Replace: the Edit row prints that chord
(`apps/web/src/workspace-desktop-shell.ts:1514`) while the shortcut catalogue gives the same chord to the
browser-reserved refresh substitute (`:2487`), a conflict this walk surfaced for the first time and booked against
`ENG-KEY-K129`'s own row. Help keeps Replace with Find over the search results (docs/reference/help/engineering-v26/pages.txt:3030-3032, 5074-5076), which
the row records as a field-scope divergence rather than parity. The walk pins English for scenarios 01-07 and Persian
for 08, so the other six locales stay on WS-009's row. And the local served runs that found defects 3, 4 and 5 are
rehearsals: their artifacts are not committed and none of them scores a row.

Measured on this head (`d72ce214a`), after all nine merges and re-run rather than carried: `node --check` clean on the five
tools and the three harness files; `line5-closure-census.mjs` GREEN with `LINE5_CENSUS_CONTROL=1` refusing all 6
planted falsifications; `build-key-matrix.mjs --check` GREEN at `written=0 compared=3 eol_only=1`;
`key-matrix-drift-provenance.mjs --verify` GREEN on 82 carried cells across 11 commits;
`scenario-register-row-sync.mjs` dry GREEN against the committed row with `CB53_SYNC_CONTROL=1` refusing all 8
planted falsifications; `node harness-selectors.test.mjs`, `node witness-boot.test.mjs` and
`node witness-control.test.mjs` all exit 0; `py -3 -m pytest -q tests/test_e2e_harness_register_census.py
tests/test_witness_ci_boot_contract.py tests/test_key_matrix_check.py` = 63 passed and
`tests/test_witness_report_gate_contract.py tests/test_witness_plan_refusal_contract.py` = 21 passed; `register-run-claims.mjs --check` is GREEN on the re-captured map and its `--control` refuses all 9 planted falsifications, with `tests/test_register_run_claim_gate.py` at `5 passed`. File hygiene
was re-measured after the writes and it is not uniform, so it is recorded rather than smoothed: the register TSV is
CRLF with zero bare LF, `key-matrix-overrides.tsv` is LF, the generated keyboard `.tsv` and `.md` are LF-only because
that is what `build-key-matrix.mjs` emits, and the tools, the tests and this journal are CRLF with zero bare LF.
Column counts on every row touched re-measure at the header's 15. One instrument this line owns is not green
here, and this unit leaves it as it found it: CB-51's `launcher-reference-project-row-cites.mjs` reports `red=35` on
this head and `red=35` on `origin/main`, because main moved `workspace-desktop-shell.ts`, `workspace-view.ts`,
`workspace-command-help.ts`, `preview/server.py` and `preview-e2e.mjs` under the coordinates it pins. That is a
re-derivation unit of its own, not a paragraph to smooth over in a Replace witness.

## CB-69 (2026-12-26): the spotlight band ships, one Tools leaf leaves GAP, and K046 is re-verified on a witnessed chord

PR #2843 landed as `82dd1d3c0c2992bd08d02ff4a2246d620f5545bf`. It put Help's Progress Spotlight on both surfaces the
Chapter 2 tables name: `tools.progress-spotlight` on the Tools rail (`apps/web/src/workspace-toolbar-registry.ts:593`)
and the View row that answers Alt-V, P (`apps/web/src/workspace-desktop-shell.ts:1124`, which moves the CUBI-only
`view.collapse-to` to `k` at :1142), with the band's window computed in `apps/web/src/workspace-model.ts:770` and
painted in `apps/web/src/workspace-view.ts:2910-2935`.

The witness is Actions run 51866600734 (`line5-browser-witness`, dispatched on that squash while it was main's tip):
11 scenarios, 11 pass, 0 fail, 0 exceptions / consoleErrors / apiFailures, `gitHead == testedCodeSha == 82dd1d3c0`,
10 screenshots and the scored JSON committed as
`docs/workspace/evidence/activity-gantt-overlays-v26-ci-51866600734/`. `activity-gantt-overlays-v26` row 10 of the
register is `11+0-11` from that downloaded artifact - `scenario-register-row-sync.mjs --apply` after its 14
falsification controls refused - and the census pin gained `"activity-gantt-overlays-v26": "11"`. No local rehearsal
scored anything here; the rehearsal that preceded the dispatch stays quarantined under its own evidence date.

What moved because of it:

- `toolbar-verdicts.tsv:121` (`Tools Toolbar > Progress Spotlight`) leaves GAP for PARTIAL, so the committed tally is
  `MATCH 84 / PARTIAL 28 / GAP 15 / ENTERPRISE_SCOPE 6 / DOCUMENTED_DIVERGENCE 5 / P6_DESKTOP_ONLY 1` and the census
  pins that. The leaf is not MATCH: Help's next sentence after the spotlight is "Update progress for spotlighted
  activities" (engineering-v26 `pages.txt:15079-15080`, printed p.276), and the server refuses a highlighted scope at
  `src/construction_pm/update_progress_api.py:297` with `apps/web/src/workspace-update-progress.test.ts:248` asserting
  that refusal. That ceiling belongs to PRO-001, which is why the acceptance matrix now cross-references the leaf.
- ENG-KEY-K046 keeps the status it already had (the tally is still `VERIFIED 97 / BLOCKED 10 / DOCUMENTED DIVERGENCE
  29`, which `tests/test_key_matrix_check.py` pins) and gains `RESOLVED_BY_CB69` in the generator's dispositions plus
  five carried measurement cells, because the stage-41 evidence cannot describe a chord that did not exist when it was
  cut. The carried cells are re-derived from history by `key-matrix-drift-provenance.mjs --emit` in the next commit of
  this PR: the tracked file hand-pins them first, so the instrument - not a note - ends up owning the wording.
- The four Chapter 2 topic cells that listed the spotlight as a GAP (`help-topic-verdicts.tsv:109,111,175,190`) now
  state its real status, with the Tools Toolbar leaf roster re-counted on `82dd1d3c0`: nine MATCH, four GAP
  (Visualizer, Progress Line, Recalculate Assignment Costs, Job Status at `toolbar-verdicts.tsv:117,122,133,135`) and
  six PARTIAL. Job Services left GAP on the TOOLS-006 landing, not here; the cell said so because it counts.
- `help-coverage-matrix.tsv` regenerated: the Ch.6 topic `Progress Spotlight` moves from `has blocked or gap rows` to
  `has partial rows` with `toolbar:Tools Toolbar:Progress Spotlight=PARTIAL keyboard:ENG-KEY-K046=VERIFIED`, and
  `build-help-coverage-matrix.mjs --check` is green on it (974 topics, 255 audited rows).
- The open-rows table below splits: the spotlight no longer waits on "a graphics/status-history surface", it waits on
  line 3's Update Progress scope. Visualizer and Progress Line keep the old reason.

Two things were measured and deliberately left alone. `docs/qa/CUBI_V26_HELP_CAPABILITY_INVENTORY_2026-12-04.md` and
`docs/qa/CUBI_V26_ENVIRONMENT_HELP_PARITY_MATRIX_2026-12-04.md` still describe the spotlight inside their 2026-12-04
buckets; they are dated snapshots that no booking has maintained, and rewriting their bucket counts is a census unit's
job, not a witness booking's. And `docs/workspace/architecture/workspace-toolbar-inventory.md:67` still marks
`command:view.progress-spotlight` as Missing, which #2843 falsified on the implementation side - reported here rather
than repaired, because that file is the Phase 3 blueprint rather than a scored ledger.

## How the line landed

The closure is only as good as the commits it landed in, and each of those proofs was written before the next merge
moved main under it, so they are collected here against the tree they were last re-run on. The journal
(`docs/audit/fix-log-commandbar.md`) carries the surrounding narrative for each unit; this table is the arithmetic.

| PR | unit | branch head | squash on main | pre-merge parent | `merge-tree parent head` = landed tree | blobs |
| --- | --- | --- | --- | --- | --- | --- |
| #2611 | CB-55 | `5af1894d3` | `cad93a750` | `812a557f9` | `7b9a5cd17d3d` = `cad93a750^{tree}` | 9/9 |
| #2618 | CB-56 | `8caa0cb77` | `b7a7111e2` | `1ce9f87df` | `acf2fe3ff075` = `b7a7111e2^{tree}` | 3/3 |
| #2622 | CB-56's landing line | `95b47ee8a` | `288b0b359` | `822a80c39` | `630bb5610fba` = `288b0b359^{tree}` | 1/1 |
| #2634 | CB-58 | `05e2ac3a5` | `3ea8a896d` | `11c283e80` | `ad5b31f4bd26` = `3ea8a896d^{tree}` | 28/28 |
| #2637 | WS-009 | `6ff880e77` | `7ff6c1bf3` (squash) | `2adf26403` | `e5bf644089d` = `7ff6c1bf3^{tree}` = `merge-tree 2adf26403 6ff880e77` | 46/46 |
| #2676 | TOOLS-004 | `3cbd1a72b` | `1650b36a8` (squash) | `c165cd10b` | `f320b4de22a` = `1650b36a8^{tree}` = `merge-tree c165cd10b 3cbd1a72b` | 13/14 |
| #2651 | WS-010 | `492327069` | `300b2a908` (merge) | `1d475c16b` + `492327069` | `5ef02df93b0` = `300b2a908^{tree}` = `merge-tree 1d475c16b 492327069` | ancestry, not blobs |
| #2687 | ACT-group | `1a415364a` | `ffeb5979d` (squash) | `149132afb` | `02bb4587aadf` = `ffeb5979d^{tree}` = `merge-tree 149132afb 1a415364a` | 4/5 |
| #2692 | CB-59 | `77ab7c9ba` | `be2988214` (squash) | `29b5b828e` | `3816b20d6e88` = `be2988214^{tree}` = `merge-tree 29b5b828e 77ab7c9ba` | 4/5 |
| #2696 | COV-01 | `bbdf8f26a` | `e400ea0b3` (squash) | `5e2d54b09` | `d0e25f52a3a1` = `e400ea0b3^{tree}` = `merge-tree 5e2d54b09 bbdf8f26a` | 4/4 |
| #2698 | CB-60 | `72319e7f5` | `364919faf` (squash) | `0a6be81c9` | `4aaa06adac0e` = `364919faf^{tree}` = `merge-tree 0a6be81c9 72319e7f5` | 2/2 |
| #2703 | WB-01 | `6ab33a41c` | `550fe9ccd` (squash) | `c7fddcb07` | `38eb327aee15` = `550fe9ccd^{tree}` = `merge-tree c7fddcb07 6ab33a41c` | 3/3 |
| #2710 | CB-61 | `6b0a898e4` | `3567f156d` (squash) | `945c9f15a` | `8c4d31673db7` = `3567f156d^{tree}` = `merge-tree 945c9f15a 6b0a898e4` | 15/16 |
| #2717 | CB-62a | `24ed318d7` | `f6a66983e` (squash) | `5302fffe8` | `2912fc6c0` = `f6a66983e^{tree}` = `merge-tree 5302fffe8 24ed318d7` | 7/8 |
| #2727 | WB-02 | `ea6e3d852` | `014988bcd` (squash) | `0c5991f4b` | `87177a7a0a6f` = `014988bcd^{tree}` = `merge-tree 0c5991f4b ea6e3d852` | 2/2 |
| #2735 | CB-62b | `b4e765273` | `ae76024cd` (squash) | `51e316c5f` | `10a2c115b20d` = `ae76024cd^{tree}` = `merge-tree 51e316c5f b4e765273` | 13/14 |
| #2743 | WB-03 | `bdfd9a1b4` | `ece5bb0e1` (squash) | `548a2cd99` | `0e3a33f2a694` = `ece5bb0e1^{tree}` = `merge-tree 548a2cd99 bdfd9a1b4` | 3/3 |
| #2745 | WB-03b | `a264c454f` | `0e17d180f` (squash) | `e91a22e3d` | `c067045beab8` = `0e17d180f^{tree}` = `merge-tree e91a22e3d a264c454f` | 3/3 |
| #2747 | CB-64 | `9ea119060` | `714a139ea` (squash) | `fd93e3ffd` | `1939f3d28b` = `714a139ea^{tree}` = `merge-tree fd93e3ffd 9ea119060` | 13/13 |
| #2755 | CB-64's certificate re-pin | `5b9b008e8` | `14fc0095b` (squash) | `7ae4ad628` | `f0543bb8978f` = `14fc0095b^{tree}` = `merge-tree 7ae4ad628 5b9b008e8` | 3/3 |
| #2759 | CB-63 | `2d323e8e2` | `2f0be5c4b` (squash) | `cb9baed71` | `06a4feefad52` = `2f0be5c4b^{tree}` = `merge-tree cb9baed71 2d323e8e2` | 8/8 |
| #2762 | CB-65a | `3401b7d07` | `d85a360f6` (squash) | `02d48e2e1` | `b1bd93458aa5` = `d85a360f6^{tree}` = `merge-tree 02d48e2e1 3401b7d07` | 3/3 |
| #2765 | CB-63b | `5c6cca329` | `2df0f7181` (squash) | `71021ac1c` | `3be48c4af0d3` = `2df0f7181^{tree}` = `merge-tree 71021ac1c 5c6cca329` | 8/8 |
| #2770 | CB-63c | `44c15bd2b` | `f2e15cac3` (squash) | `fc2b69f64` | `6792344669` = `f2e15cac3^{tree}` = `merge-tree fc2b69f64 44c15bd2b` | 7/7 |
| #2771 | CB-65b | `903ce644a` | `9d3ae3c4d` (squash) | `0aa8d2feb` | `d75bdf4cd674` = `9d3ae3c4d^{tree}` = `merge-tree 0aa8d2feb 903ce644a` | 8/8 |
| #2775 | CB-66 / CB-66b | `0e595faf9` | `155118944` (squash) | `b4561c103` | `9d50a62402a9` = `155118944^{tree}` = `merge-tree b4561c103 0e595faf9` | 32/32 |
| #2800 | CB-66d | `cbf5c03f2` | `fc2f40780` (squash) | `c4fc0ce3b` | `d0ff740e5155` = `fc2f40780^{tree}` = `merge-tree c4fc0ce3b cbf5c03f2` | 1/1 |

CB-61's and WB-02's rows were measured on the landed history after their merges, the way WS-009's was. CB-61: squash
`3567f156d` has the single parent `945c9f15a`, `git merge-tree --write-tree 945c9f15a 6b0a898e4` returns
`8c4d31673db74399edffb5873c5c0040e8fc07a6`, which is that commit's tree, and the landed diff is exactly the sixteen
paths the branch shipped - fifteen of them blob-identical to head `6b0a898e4`. The sixteenth is
`docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv`, which two other lines rewrote between the branch head and the
merge (`eee2568e0` against landed `4aa8a91a6`); every row this unit owns is present in the landed blob, which is what
its landing proof asserted path by path rather than by line count. WB-02 is the clean shape: two paths
(`apps/web/e2e/preview-e2e.mjs`, `apps/web/e2e/witness-boot.test.mjs`), both blob-identical, tree equality to the
oid, and the remote branch deleted.

CB-62b (#2735) landed on a main that had moved by fifty paths since the branch was rebased onto `4834cae0a`, so its
proof is the same three measurements rather than one. Squash `ae76024cd` has the single parent `51e316c5f`;
`git merge-tree --write-tree 51e316c5f b4e765273` returns `10a2c115b20dc485d17bad868bfa7638f49297e1`, which is that
commit's tree; and `git diff --name-only 51e316c5f ae76024cd` is exactly the fourteen paths the branch carried, so
nothing of another line's rode in and none of this line's dropped. Thirteen land blob-identical to head `b4e765273`;
the fourteenth is `help-topic-verdicts.tsv`, where main had re-graded its own row 12 between the branch and the merge,
leaving the landed file as the union - one line differs from the branch copy, the sweep's own invariants hold on the
landed blob (no `records 35 observations`, no `VERIFIED 35/35`, thirty rows naming run 51187371611), and the census
re-run against the landed inputs prints `register=119 rows, line-5 verified=25` with GREEN. Because the witness
executed `8f6209617` and the branch tip carried three docs commits since, the attestation is closed the other way
too: all eight cited product and spec files (`workspace-toolbar-config.ts`, `workspace-toolbar-registry.ts`,
`workspace-toolbar-rails.test.ts`, `workspace-desktop-shell.ts`, `toolbar-rails-v26.mjs`, `dictionary-codes-v26.mjs`,
`admin-currencies-rail-v26.mjs`, `harness-selectors.test.mjs`) are blob-identical between the certified head and the
landed tree, so the register rows cite a tree main still contains.

CB-58's row was written when its own proof ran and is re-derived here rather than quoted: `git merge-tree --write-tree
11c283e80 05e2ac3a5` returns `ad5b31f4bd26`, which is the tree `3ea8a896d` landed with, and the squash touches exactly
the 28 paths that PR carried. Two shapes of proof sit in that table now, and the difference is the merge strategy rather than the rigour. The four squashes above are proved by tree equality: `git merge-tree --write-tree <pre-merge parent> <branch head>` returns exactly the tree the squash landed with (`f320b4de22a` for #2676, measured again on this checkout), the squash gained precisely the fourteen paths that PR carried, thirteen of them blob-identical to the branch head, and the fourteenth - `src/construction_pm/http/production_composition.py` - is the one file another PR (#2673, `compose_comparisons_service`, +71 lines) also edits; every line this unit added there is present in main's blob. #2651 is deliberately a merge commit instead, because the row it promotes is certified by a CI witness whose `gitHead` is `832486240`: a squash would have landed the bytes and orphaned the certificate, whereas the merge makes both `832486240` and the earlier code head `d3a43dfdf` ancestors of main by id. The merge tree matches the merge-tree prediction to the oid, so nothing was hand-merged into it, and the graded surface is byte-identical between the witnessed head and landed main - `apps/web/styles.css`, `apps/web/public/styles.css`, `apps/web/e2e/workspace-theme-contrast-v26.mjs` and `apps/web/src/workspace-contrast.test.ts` all carry the same blob in `300b2a908` as in `832486240`. What moved in between belongs to other lines and none of it is a style or a workspace renderer: `calendars-jalali-v26.mjs`, `calendars-usage-v26.mjs`, `threshold_persistence.py` and three test files (#2668, #2669, #2675, #2678).

WS-009's row (#2637) could not be added by the PR it describes - its proof is taken after the merge - so it was deferred to the reachability addendum and is written into this table here, measured on the landed history: squash `7ff6c1bf3` on parent `2adf26403`, all 46 paths the branch shipped blob-identical to head `6ff880e77`, and `merge-tree 2adf26403 6ff880e77` = `e5bf644089d` = `7ff6c1bf3^{tree}`, so the squash is the predicted union with nothing hand-added. The branch head is not an ancestor of main, which is what a squash means; for #2651 the merge strategy was chosen instead for exactly that reason, because a CI certificate names a head by id. CB-58's main-reachable artifacts stay in the addendum that follows.

#2687 (the ACT-group re-score) was re-measured on this checkout rather than carried over from the PR page: the squash
`ffeb5979d` has the single parent `149132afb`, `git merge-tree --write-tree 149132afb 1a415364a` returns
`02bb4587aadf`, which is the tree that commit carries, and the landed diff is exactly the five paths the branch shipped -
`6 5` in the register (five rows rewritten from their downloaded artifacts plus `edit-find-v26` created), `53 0` in this
ledger, `8 2` in the census, `14 0` in the sync, `1 0` in the traceability matrix. Four of the five land blob-identical
to the branch head; the fifth is the traceability matrix, which another line merged rows into between the branch and the
merge, so the landed file is the union rather than the branch copy. Nothing in that diff removes another line's row: the
matrix change is one appended line, and the register changes stay on the six ACT-group rows this unit owns.

CB-59's row is measured the same way, on the landed tree rather than from the PR page. Squash `be2988214` has the single
parent `29b5b828e`; `git merge-tree --write-tree 29b5b828e 77ab7c9ba` returns `3816b20d6e88`, which is the tree that
commit carries, and the landed diff is exactly the five paths the branch shipped - `13 12` in the register (twelve rows
re-scored from their downloaded artifacts plus `ws011-tab-groups-v26` moved off its unreachable head), `80 0` in this
ledger, `7 0` in the census, `40 13` in the sync instrument and `2 2` in the traceability matrix. Four of the five land
blob-identical to the branch head; the fifth is the traceability matrix again, and the cause is the same as #2687's:
between `1c7a36f13` and the pre-merge parent, PR #2691 booked six rows into it - a batch-E census row plus five
requirement rows (RES-001, RES-003, SCH-001, PRO-004, RES-007), none of them line 5's - so the landed file is that
union rather than the branch copy, measured as 777 lines on `77ab7c9ba` against 783 on `be2988214`.
Read back on `be2988214` instead of assumed: matrix line 58 carries run `50963158376` and line 127
carries run `50966528207`, and the register there has 23 CI-witness rows with `ws011-tab-groups-v26` reading
`VERIFIED 15 0 15+0-15` against `github-actions run 50966528207 (line5-browser-witness)` - the certificate that row
needed is a main-reachable head, which is the whole point of the unit.
The census re-runs green in this checkout, whose register and ledger inputs are `be2988214`'s own:
`register=84 rows, line-5 verified=23 partial=1 zero-scenario=2` and `GREEN: line 5's four ledgers and its witness
rows are in the closed dispositions this census pins`.

COV-01's row (#2696) is measured on the landed history: squash `e400ea0b3` has the single parent `5e2d54b09`,
`git merge-tree --write-tree 5e2d54b09 bbdf8f26a` returns `d0e25f52a3a1`, which is that commit's tree, and the landed
diff is exactly the four paths the branch carried - `4 4` in the traceability matrix, `52 0` in this ledger, `16 16`
in `help-coverage-matrix.tsv` and `16 0` in `help-topic-verdicts.tsv` - all four blob-identical to the branch head.
Sixteen Chapter 2 topics therefore moved from `AREA_REVIEWED` to a graded row in a commit that added no product code.

CB-60's row (#2698) is measured the same way: squash `364919faf` on the single parent `0a6be81c9`,
`git merge-tree --write-tree 0a6be81c9 72319e7f5` = `4aaa06adac0e` = `364919faf^{tree}`, and the landed diff is the
two paths the branch shipped - `100 0` in `apps/web/src/workspace-toolbar-rails.test.ts` and `50 0` in
`docs/audit/fix-log-commandbar.md` - both blob-identical to the head. Read back from the landed objects rather than
from the PR page: the rails suite there holds 25 tests and calls `renameButton` at :750, :757 and :825, and the fix
log's `## CB-60` section runs from :3582 in a 3632-line file, including the surviving mutant reported rather than
hidden.

`squash-landing-proof.mjs --prepare` runs while the checks are still on the branch that opened the PR, and the other
lines merge continuously: by the time #2622 was accepted, main had moved 31 paths (`#2621`, `#2620`, `#2623`), so
`--verify` printed `BLOB_IDENTITY 1/1 ok` under `LAND PROOF RED 2 claim(s) failed` — `FILESET main_moved=31` naming
those PRs' files, and `predicted=31ceb8d00d2a` computed against a main that no longer existed. Re-deriving the
prediction against the real parent (`git merge-tree --write-tree 822a80c39 95b47ee8a`) returns the landed tree exactly,
which is what the claim means; the instrument's controls (`planted_blob_mismatch_caught=yes`,
`parent_head_tree_differs=yes`) fired in the same run, so the equality is measured, not assumed. The same re-derivation
cleared #2611 and #2618, and all three rows above were re-checked from this checkout in one pass — `equal=yes` for
each. Each landed diff is also exactly its own PR's paths and nothing else: nine for #2611, three for #2618, one for
#2622.

What the closure reads as true on `288b0b359`, re-run rather than quoted: the census prints the block above verbatim
with `GREEN: line 5's four ledgers and its witness rows are in the closed dispositions this census pins` and
`CONTROL PASS: all 6 planted falsifications were refused`; register rows 33 and 71 still carry
`github-actions run 50651845335 (line5-browser-witness)` and the same for run 50651834056; and the neighbouring
ledgers agree — `toolbar parity matches the register: 139 Help rows, 139 verdicts.` plus `coverage ledger matches its
inputs: 974 Help topics.`

This entry was written as the line's terminal landing record, and CB-58 supersedes that word: the owner's 2026-12-20
transfer put line 3's remaining command-bar and tools work here, so the sequence plainly has no last element. A landing
proof written into the journal needs its own merge, and
its merge needs its own proof, so the sequence has no last element: the next unit that touches line 5 reports its
proof with the row it moves, and the census — not this table — is the guard that makes an unreported move loud.

CB-62a (#2717) is reported here rather than in its own PR for exactly that reason, and its row is measured on the
landed tree. Squash `f6a66983e` has the single parent `5302fffe8` — main had moved again since the branch was rebased
onto `a55495b2b`, carrying #2723 and #2724 — and `git merge-tree --write-tree 5302fffe8 24ed318d7` returns
`2912fc6c0`, which is the tree that squash carries. Seven of the PR's eight paths land blob-identical to the branch
head; the eighth is the register, where #2724 appended three HS-003 rows after the branch was cut, so the landed file
is that union. Row identity survives the union and was read back rather than assumed: on `f6a66983e` the register has
one `toolbar-rails-v26` row reading `VERIFIED 29 0 29+0-29` against run `51120027668`, and its two neighbours keep
their own numbers (`thresholds-v26` 17, `toolbars-v26` 15). The code half of the claim is the one that matters for the
witness: `git diff --name-only ffcdb1b49 f6a66983e -- apps/web` is empty, so the tree Actions 51120027668 booted a
browser against is the tree that landed. Readbacks on the landed tip, run from `apps/web`: the five instrument legs
green at 75/75, and `line5-closure-census.mjs` GREEN with `register=116 rows, line-5 verified=23 partial=1`.


**#2759 (CB-63) landed as `2f0be5c4b` on 2026-12-23T07:03:31Z with all eight check-runs green** -
`typecheck (apps/web|mobile|desktop|client-sync)`, `web`, `test (3.11)`, `test (3.12)`, `test (3.13)`;
`mergeStateStatus` read UNSTABLE only because of the external Vercel status context, which is booked
debt and not a required check. The landing proof is the one the kit prescribes: the squash has a
single parent `cb9baed71`, `git merge-tree --write-tree cb9baed71 2d323e8e2` returns
`06a4feefad52cd010ae27798fdcd2df51409dfe6` which is that commit's own tree, the landed diff against
the parent is exactly the six paths the branch shipped, and all six blobs equal head `2d323e8e2`
byte for byte (`git rev-parse <ref>:<path>`, not `cat-file -e`, which prints nothing on success).
The witness leg is not yet green on a main-reachable head: run 51266875169 on `073fad7ce` reached
32 of 33 scenarios and died on CB-63's own granularity assertion - `the style rows do not name the
icon the menu was opened on: {"anchor":"layout.columns","scope":"button","checked":["text"]}` - and
the assertion is the fault, not the product: it read the neighbour icon's checked style as the
constant `icon` (toolbar-rails-v26.mjs:1258) when `buttonDisplayStyle` legitimately falls back to
the toolbar's own default, which on the served preview is `text`. The record has to capture that
default before it styles Columns and assert the neighbour kept it, which is the same claim without
the environment assumption. Run 51272163320 was dispatched on the landed tip `2f0be5c4b`; ledger row
186 stays PARTIAL with its "not yet attested in Actions" clause until one of these is green, and the
harness fix is booked as CB-63b rather than slipped into this unit's report.
## The witness envelope line 5 leaves behind

Eleven harness rows were scored from downloaded CI artifacts when this section was written, not from logs or memory: `toolbars-v26`,
`gantt-fit-v26`, `gantt-scroll-sync-v26`, `gantt-options-v26`, `activity-baseline-v26`, `activity-details-v26`
(run 50521717958), `wbs-hierarchy-v26` (50528123272), `wbs-status-milestones-v26` (50529631889),
`wbs-cut-copy-paste-v26` (50539018915), `toolbar-rails-v26` (50651834056, 28/28) and `context-menus-v26`
(50651845335, 95/95); every row's `gitHead` and `testedCodeSha` equal the head it was witnessed on, and the
re-score is refused from an artifact that disagrees. `monitor-thresholds-v26` is PARTIAL by design: Help's date
window cannot reach the shipped monitor endpoint, and the dialog reports `windowCarriedToServer=false` instead of
claiming it.

CB-58 carries that envelope to thirteen rows, and its run ids are the ones the register now cites for five of them:
`toolbar-rails-v26` 50698983191 and `context-menus-v26` 50698993038 re-witness the 28/28 and 95/95 on the head whose
`witness-boot.mjs` edit they run through, superseding the 2026-12-20 ids above. The instrument counts moved with it —
`witness-boot.test.mjs` 10/10, `scenario-contract-parity.mjs` 10 harnesses and 29 planted mutants,
`scenario-register-row-sync.mjs` 6 falsifications — and are listed in the CB-58 section rather than rewritten into the
snapshot above.

The instruments that guard this envelope and were each proved falsifiable: `witness-boot.test.mjs` (7/7, with the
self-managed-preview exception named rather than pattern-matched), `scenario-contract-parity.mjs` (8/8 harnesses,
control 8/8 planted mutants), `scenario-artifact-shape-probe.mjs` (16 runs over attach/boot, baseline controls at
`ba061f55a~1` and `106a81c1d`) and `scenario-register-row-sync.mjs` (control 5/5 falsifications per harness).

## What stays open, and what it waits on

**Depends on another line's contract or engine** (building any of these inside line 5 would mean inventing that
contract):

| row | waits on |
| --- | --- |
| `Edit Toolbar > Dissolve` (K023) | line 3's route registration PR #2355; the engine and code path already ship |
| `Dictionaries Toolbar > Activity Step Templates` | an HTTP read contract for `p6_activity_step_template_repository` (in-process API only) |
| `Tools Toolbar > Job Status` | a list route for the durable job plane (only per-job status/result/cancel exist) |
| `Dictionaries Toolbar > Resource Shifts`, `Resource Curves` | a repository and route; today only the generated reference catalogue names them |
| `Tools Toolbar > Visualizer`, `Progress Line` | a graphics/status-history surface; the Gantt paints computed dates only |
| `Tools Toolbar > Progress Spotlight` (`toolbar-verdicts.tsv:121`, PARTIAL since CB-69) | line 3's Update Progress scope: Help's step after the spotlight is "Update progress for spotlighted activities" (engineering-v26 pages.txt:15079-15080, printed p.276), and `src/construction_pm/update_progress_api.py:297` refuses a highlighted scope with `apps/web/src/workspace-update-progress.test.ts:248` asserting that refusal. The band, the rail icon and the Alt-V, P chord ship and are witnessed (CI run 51866600734); what waits is the scoping half, not a surface. |
| `Tools Toolbar > Recalculate Assignment Costs` | a route exposing the leveling cost pass for a selection |
| `Edit Toolbar > Private/Public Document` | a stored per-document visibility field and a privacy contract |
| `Enterprise Toolbar > EPS`, `OBS` | a server model; projects are flat records with their own WBS today |
| `Top Layout Toolbar > Arrange/Align Children` | free-form child offsets in the layout document |
| `Edit Toolbar > Fill Down` (K033) | editable grid cells and the bulk write path (other line) |
| `Admin: Users` (K106), `Security Profiles` (K107) | Global Administration ownership |
| `File: Commit Change(s)` (K014, K119) | a staged-write buffer and the portfolio/commit binding decision |
| `Tools: Activity/Tracking Layouts` (K104, K105) | not a surface gap: Help's chord is answered by the Publish submenu (`Alt-T, B, A/T`) and the ledger keeps them BLOCKED_SURFACE_PARTIAL pending the audit line's re-grade |
| `context menus` 9 BLOCKED rows | `DATA_SAFETY_SCOPE` / `EMPTY_REGISTER_SCOPE`: they ship and run against fixtures; directive 6 forbids pointing them at real data |

`Edit Toolbar > Replace` (K037) left this table in CB-66: the row is VERIFIED on CI run 51322411837
(`docs/workspace/evidence/edit-replace-v26-ci-51322411837/`), and the label it carried here was the keyboard
register's row wearing a toolbar name - the toolbar ledger has always graded its Replace row MATCH.

**Owner decisions** (documented with costed options in the ledgers, not line-5 calls):

- `Print Toolbar > Print Setup` / K005 — accept the browser's print sheet as CUBI's Print Setup (one register edit,
  the shipped comments already document that stance) or build a print-profile API no browser can enumerate.
- `ENTERPRISE_SCOPE` rows (Send Project, Send to Unifier, Select Project Portfolio, Project Portfolios, Publish
  Activity/Tracking Layouts) — these target EPPM publishing that the deployment does not have; the commands are
  shipped and gated with the reason, and only an enterprise deployment decision moves them.
- `P6_DESKTOP_ONLY` (`Edit Toolbar > Spell Check`, K130) — P6 Professional desktop-only feature; CUBI has no
  spell-check engine.

The 29 + 4 + 8 DOCUMENTED DIVERGENCE rows are closed by decision, not pending: each carries the Help sentence it
departs from and the reason. The 27 PARTIAL toolbar rows are shipped surfaces that state their missing half in the
window (for example, the code dictionaries state that the stored contract has no edit/delete/max-length), and each
is already the best honest state the shipped contract allows.


**Reported to another line, deliberately not edited from here**:

- CB-63 kept the rail icon menu's DOM action ids `style-family` and `reset-rename` and gave the three
  style rows `data-tool-menu-scope="button"` (apps/web/src/workspace-toolbar-view.ts:469-474), because
  line 3's generator-owned matrix selects those rows by id
  (docs/qa/CUBI_V26_CONTEXT_MENU_MATRIX_2026-12-01.md:166-169 for ENG-CTX-115..118 and :198-202 for
  ENG-CTX-147..150). Their `rail-style:+text/text/text/...` and `rail-style:+both/both/...` evidence
  describes toolbar-scoped painting - every icon of the rail reporting one style - which is exactly the
  behaviour CB-63 replaced: those ids now write the single icon the menu was opened on
  (apps/web/src/workspace-toolbar-config.ts:446/:455). The rows need line 3's own probe re-run, not a
  hand edit from this line, and the re-run can now assert the granularity it could not see before
  through the scope attribute. Ledger row 186 carries the same divergence with its citations.
- `docs/qa/tools/v26-help-parity-audit/probe-v2.mjs:1085` and `:1457` select those rows by
  `data-tool-family` alone, so a re-run reads one icon's menu; `data-tool-menu-scope` is the hook that
  lets it state per-icon behaviour instead of inferring it from a caption.

**Approximate cites left named rather than nudged** (they predate this unit, so rewriting them here
would move another scoring pass's prose without its measurements): ledger row 184's
`workspace-toolbar-rails.test.ts:308` and rows 185/187's `workspace-toolbar-config.ts:174` land on a
blank line and a closing brace because they name the surrounding block, and row 192's
`(/:65/:66/:67/:68)` are printed pages 65-68 written in a form that reads like line cites. The next pass
that scores those rows re-pins them the way CB-63's rows were re-pinned here.
### CB-63b landed as `2df0f7181` at 08:29:46Z, and its witness is what row 186 was waiting on

The unit was a record fix, not a rail fix, and the chain it had to close was three runs long. Two CB-63 witness
attempts - run 51266875169 on `073fad7ce` and run 51272163320 on the landed tip `2f0be5c4b` - each reached 32 of 33
scenarios and reddened on the same assertion, `the style rows do not name the icon the menu was opened on:
{"anchor":"layout.columns","scope":"button","checked":["text"]}`. Both deaths were in `apps/web/e2e/toolbar-rails-v26.mjs`:
`rightClick` waited for any `.cp-tool-menu`, and CUBI leaves the icon menu open after a style click, so the read looked at
the previous icon's menu; and the checked style was compared to the constant `"icon"` when an untouched icon reports its
toolbar's default, which on the served preview is `"text"`. CB-63b replaced both assumptions with `openIconMenu`
(:244) - dismiss whatever menu the earlier gesture left, then wait until the style rows name this icon - and
`iconMenuStyles` (:255), and every comparison at :1264-1298 now runs against the default the read returns (:1274)
rather than a style the file picks. `node --test e2e/harness-selectors.test.mjs e2e/witness-boot.test.mjs
e2e/witness-control.test.mjs` was 76 green and `npx --yes tsx@4 --test src/workspace-toolbar-rails.test.ts` 34 green on
the head, and the merged tree typechecked.

The landing proof is the usual three measurements: squash `2df0f7181` has the single parent `71021ac1c`;
`git merge-tree --write-tree 71021ac1c 5c6cca329` returns `3be48c4af0d3ecdc3b18f19af8b1609e7e72f7bb`, which is that
commit's tree; and `git diff --name-only 71021ac1c 2df0f7181` is the three paths the branch carried - the harness, this
journal, and `help-topic-verdicts.tsv`.

Then the witness, dispatched against the new main tip so the row could not rest on an unreachable head:
`line5-browser-witness.yml` run **51287311747**, `sha=2df0f7181406d5765eb9a5b9df5cbdb5ecec93d5`,
`harness=toolbar-rails-v26.mjs`, every step green including "Gate the artifact on the tested commit", 08:31:17Z to
08:35:41Z. The artifact is committed at `docs/workspace/evidence/toolbar-rails-v26-ci-51287311747/` (30 files: the
report, 27 screenshots, the harness log, and a `summary.md` that states what the run does and does not prove):
`status=passed`, **48 scenarios, 48 pass / 0 fail**, `exceptions=[]`, `consoleErrors=[]`, `apiFailures=[]`,
`gitHead = testedCodeSha = 2df0f7181`. The five CB-63 records are in that count at
:1252, :1314, :1334, :1359 and :1372.

From that artifact, not from memory:

- `docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv` row 72 went 46+0-46 on `714a139ea` to **48+0-48 on `2df0f7181`**,
  written only by `scenario-register-row-sync.mjs --apply` after its dry proposal and its 8 planted falsifications were
  refused (`CONTROL PASS: all 8 planted falsifications were refused`).
- `line5-closure-census.mjs` re-pinned `toolbar-rails-v26` 46 to 48 and says which artifact moved it; the census is
  GREEN and its 6 controls still refuse.
- `help-topic-verdicts.tsv` row 186 (Customize a toolbar icon, printed p.50) moved **PARTIAL to
  DOCUMENTED_DIVERGENCE**. The gap that held it open was the CI witness - the row said so in its own words - and that is
  green now. What remains is two named product divergences, kept in the row with their citations rather than smoothed
  over: Help's captions "Default Style" / "Text Only (Always)" (docs/reference/help/engineering-v26/pages.txt:2506/:2508) against CUBI's
  "Default Style (Icon)" / "Text Only" (apps/web/src/workspace-toolbar-view.ts:465/:467), and Help's "Default Style"
  clearing the override against `setButtonStyle` writing an explicit icon style
  (apps/web/src/workspace-toolbar-config.ts:455), which is why inheriting the toolbar default takes Reset. Help's Delete
  as removal stays scored on row 184, where it was already. The move is honest in the other direction too: the row does
  not claim parity on captions, and no row in this file became green because a tally needed it.

### CB-63c landed as `f2e15cac3` at 09:53:58Z: the record half of CB-63, written from the artifact

The unit carried no product code. What it carried was the consequence of CB-63b's green witness, and it was written
so that the consequence cannot be typed by hand. `docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv` row 72 moved from
46+0-46 on `714a139ea` to **48+0-48 on `2df0f7181`** through `scenario-register-row-sync.mjs` against the downloaded
artifact of run 51287311747 - dry proposal, then `CB53_SYNC_CONTROL=1` refusing all 8 planted falsifications, then
`--apply` - and `line5-closure-census.mjs` re-pinned `toolbar-rails-v26` from 46 to 48 in the same commit, naming the
run and the two dead attempts (51266875169, 51272163320) that scored nothing because each stopped at 32 of 33. The
artifact itself is committed at `docs/workspace/evidence/toolbar-rails-v26-ci-51287311747/` (30 files: `evidence.json`,
27 screenshots, the harness log, and a `summary.md` that states what the run does and does not prove).

`help-topic-verdicts.tsv` row 186 then moved **PARTIAL to DOCUMENTED_DIVERGENCE**, and the reason is in the row's own
words: the half that held it open was the CI witness, and the CI witness is green. What remains are two named product
divergences kept with their citations instead of smoothed into parity - Help's captions "Default Style" /
"Text Only (Always)" (docs/reference/help/engineering-v26/pages.txt:2506/:2508) against CUBI's "Default Style (Icon)" / "Text Only"
(apps/web/src/workspace-toolbar-view.ts:465/:467), and Help's "Default Style" clearing the override against
`setButtonStyle` writing an explicit icon style (apps/web/src/workspace-toolbar-config.ts:455) - plus one mechanical
divergence booked for line 3. The row's closing sentence records the scoring and the re-grade with the artifact that
caused it, because no row in this ledger became greener to satisfy a tally.

The landing proof is the same three measurements as every other row in this table: `f2e15cac3` has the single parent
`fc2b69f64`; `git merge-tree --write-tree fc2b69f64 44c15bd2b` returns `67923446692302ec176e5281c257205a4a3f3005`,
which is that commit's tree; and the patch is identical on both sides - `git diff 4ad3dc99a 44c15bd2b` and
`git diff fc2b69f64 f2e15cac3` share patch-id `9d6cb5f582e00c13b69a3530` - across the 34 paths the branch carried.
GitHub's checks on the pinned head were 7/7 green (four typechecks plus `test (3.11)`, `(3.12)`, `(3.13)`); the only
red marks on the PR were the external Vercel deployment contexts, which are line 5's standing debt and not a check
this repository runs.

One sequencing fact is worth keeping, because it is what made two PRs instead of one: `build-key-matrix.mjs` never
reads the suite-status register, but `line5-closure-census.mjs` does. A branch that re-grades the register and a
branch that re-pins the census therefore cannot land in either order without the second one carrying a merge of main.
CB-63c took the register, and CB-65b merged main at `f2e15cac3` and inherited the 48 rather than restating it.

### CB-65b landed as `9d3ae3c4d` at 10:27:02Z: the keyboard register is a function of tracked input again

The unit started as a check that could not fail. CB-65a found `build-key-matrix.mjs --check` falling through to the
generate path - it exited 0 while shrinking the register by 36 kB - and once the check stopped writing, the committed
register no longer matched a clean regeneration. The gap was 100 cells, accumulated across eleven units. CB-65b closed
it by deciding each cell rather than overwriting or hand-keeping the whole file: `key-matrix-drift-provenance.mjs`
regenerates in raw mode into a temp directory, blames the committed rows against the generator's `ROW_DISPOSITIONS`
spans on one clock (committer dates, because a merge moves a cell across the boundary otherwise), and splits the drift.
Measured on `d85a360f6`: **99 drifted cells across 37 rows - 77 carried, 22 refreshed.** The 77 are prose a unit wrote
after its own witness, from 10 commits. The 22 are the tree measuring freshly: 19 `cubi_impl` cite lines the
toolbar-rail work moved in `apps/web/src/workspace-desktop-shell.ts` (`:1291` to `:2466` and its neighbours, rows
K115-K136), K136's divergence sentence, and `ENG-KEY-K037`'s divergence and evidence basis.

K037 is the one refresh this unit judged instead of publishing, and the distinction is the point. The regeneration
turned the row VERIFIED on merged code and tests - #2351 landed the Replace dialog and its unit tests - while this
line's queue rule needs implementation plus test plus operational witness, and the stage41 probe the row cited predates
#2351 by a week. The disposition now reads `BLOCKED_MISSING_WITNESS`, the pinned tally stays 96 VERIFIED / 11 BLOCKED /
29 DOCUMENTED DIVERGENCE, and `tests/test_key_matrix_check.py::test_a_row_held_for_a_witness_is_held_by_the_tool_and_the_artefact`
pins the hold inside the generator so no later re-run can publish an un-witnessed VERIFIED. CB-66 is the unit that
clears it.

The reconciliation is idempotent, which is what makes the carry file maintainable instead of annual: `--emit` again on a
tree merged with main gives **77 drifted cells across 17 rows, carried 77, refreshed 0**, with the carry file rewritten
byte-for-byte and `git status --porcelain` empty on it. The property a later unit leans on is that a non-empty diff
after `--emit` means the tree moved, not that the instrument remembered differently. `--check` on the merged tree reports
`CHECK RESULT GREEN written=0 compared=3`, the census is GREEN, and `LINE5_CENSUS_CONTROL=1` prints `CONTROL PASS: all
6 planted falsifications were refused`; `pytest -q tests/test_key_matrix_check.py` is 23 passed.

`.github/workflows/line5-key-matrix-repro.yml` (+80) is the gate that keeps the register regenerable: it runs
`build-key-matrix.mjs --check`, requires the worktree to still be clean afterwards, and re-runs the closure census, on
every push or PR that touches the generator, the carry file, the register, or the censused ledgers. It ran green on this
head as part of the 8/8 below.

The landing proof, measured after the merge rather than before it: `9d3ae3c4d` has the single parent `0aa8d2feb`;
`git merge-tree --write-tree 0aa8d2feb 903ce644a` returns `d75bdf4cd674364f889478166132024e1b5362fd`, which is that
commit's tree; and the patch is identical on both sides - `git diff f2e15cac3 903ce644a` and
`git diff 0aa8d2feb 9d3ae3c4d` share patch-id `dfe42108eeddc771ae2b1896390a846d09decaeb` - across the 11 paths
(+1,059/-123) the branch carried. Two things make that arithmetic worth stating. The head `903ce644a` is itself the
branch's merge of main (`5255a2ef0` plus `f2e15cac3`), which is how the census inherited row 72's 48 from #2770 instead
of restating it; and main moved twice between push and merge - `32d57dcb7` (#2768) and `0aa8d2feb` (#2772), both other
lines' documentation - so the merge was gated against current main, not the base the branch was authored on. `comm` over
the two changed-path sets was empty: none of their ten paths touch the keyboard register, the generator, or the censused
ledgers, so no ledger could contradict another line's landed text. Checks on the pinned head were 8/8 green: `repro`
(run 51304669680), `test (3.11)`, `(3.12)`, `(3.13)` (51304670163) and the four typechecks (51304670455). The only red
mark on the PR remained the external `Vercel - cubi-web-preview` status context, which is line 5's standing debt and not
a check this repository runs.

### CB-66 / CB-66b landed as `155118944` at 03:29:11Z: the Replace row is on main, after nine merges and one declined move

This unit's arithmetic, measured off the landed tree rather than carried from the branch: `155118944` has the single
parent `b4561c103`, which is `origin/main` at the moment of the squash; `9d50a62402a9` is simultaneously `155118944^{tree}`, the
`merge-tree b4561c103 0e595faf9` prediction recorded before the merge, and `0e595faf9^{tree}` - because the eighth merge put
`merge-base(origin/main, 0e595faf9)` back at main's own tip and the ninth kept it there, the squash tree is the head tree
rather than a reconstruction of it. All 32 paths this unit contributes are blob-identical to the gated head
(32/32, nothing differing), and restricted to those 32 paths the two sides carry the same patch,
`patch-id --stable` `2851b6ec4b20` on `git diff 2ac7c2a08 0e595faf9` and on `git diff b4561c103 155118944` - kept as redundancy, since a
tree equality already implies it. 32 files changed, 1152 insertions(+), 160 deletions(-), and no landed path falls outside line 5's own roots.

Main moved ten times while this unit's legs ran. Nine of them were taken as merges rather than skipped: line 3's
HS-013 (`855ed2fdd`), line 2's ACT-004 (`2e843876b`), line 4's admin-categories witness (`78b92c16f`), line 3's
HS-014 (`8f4cd94db`), line 3's HS-015 (`7e0af0d99`), line 1's ADM-004n with the ai-assistant stdio fix
(`78de3204c`), line 3's HS-014b (`a42cf01de`), line 3's HS-014c (`376c31abf`) and line 3's HS-016 with the oauth route
(`2ac7c2a08`) - merged as `7a933bcb6` for `855ed2fdd`, `c1d65e03c` for `2e843876b`, `701f6329f` for `78b92c16f`, `71aa2bc9b` for `8f4cd94db`, `be4405c5f` for `7e0af0d99`, `98e1aea9d` for `78de3204c`, `2ba29f381` for `a42cf01de`, `f3c83f823` for `376c31abf`, `d72ce214a` for `2ac7c2a08`. The tenth (`b4561c103`, #2794's operator-route witness docs) is the only move
this unit declined to merge, and it declined it by rule rather than by preference: 2 incoming paths, none of
them one of this unit's 32 and none of them an input to a line-5 gate, so the squash took it as its parent and
both blobs are carried through byte-identical (`main_added_intact`). The shared register TSV is where lines 1, 3, 4 and
this unit all append, the row-sync allow list is where lines 1 and 3 append beside this unit's harness, and line 3's
HS-016 `register-run-claims.json` is now a third such place; each conflict went by byte-for-byte union with main's
entry first, this unit's last, every byte identical to the side it came from. Two line-5 figures moved across the ten,
both of them named rather than absorbed: the shared register total `136` to `137` when line 1's
`adm004n-application-wide-prefs-v26` row joined the ledger, and the ledger leg `61 passed` to `63 passed` when line 3's
two HS-014b tests joined `tests/test_e2e_harness_register_census.py` at the seventh merge. `line-5 verified=26`,
`partial=1`, `zero-scenario=2`, keyboard 136 = 97 VERIFIED / 10 BLOCKED / 29 DOCUMENTED DIVERGENCE,
context 193, search 52 and toolbar 139 are the same on the landed tree as they were before the first merge.

The battery on `0e595faf9` - re-run per leg on that tree, not carried: **23 legs as wanted**, the three ledger tests
`63 passed`, the witness gate contracts `21 passed`, line 3's HS-016 run-claim gate `5 passed`, HS-015's host-path gate
`6 passed`, `register-run-claims.mjs --check` green on the re-captured map with its `--control` refusing all 9 planted
falsifications. The census re-run on `155118944` itself reads `register=137 rows, line-5 verified=26 partial=1
zero-scenario=2` and `keyboard=136 (VERIFIED 97, BLOCKED 10, DOCUMENTED DIVERGENCE 29)`, so the numbers the row
and the register carry describe the tree they landed in. Those are the census figures on purpose: counting the words in
the same TSV reads 97 VERIFIED / 22 BLOCKED / 30 DIVERGENCE, because `BLOCKED` and `DOCUMENTED DIVERGENCE` also
occur inside evidence cells - which is exactly why the gate, not a grep, is what this journal books from.

What landed for `ENG-KEY-K037`, read back from `155118944` rather than asserted:

```
keyboard K037   : ENG-KEY-K037 | Edit: Replace | Using Hot Keys, PDF p.43 / printed p.14 | Alt-E, R | hot key | menu "edit" (17 rows) opens on Alt+E via apps/web/src/wo
register row    : edit-replace-v26 | VERIFIED | 8 | 0 | 8+0-8 | github-actions run 51322411837 (line5-browser-witness) | 8/8 | 8/8 | verified-ci-witness | New harness w
census keyboard : 136 rows = 97 VERIFIED / 10 BLOCKED / 29 DOCUMENTED DIVERGENCE
```

The register row's scoring source is run `51322411837` on `e6338947e` - 8 scenarios, 8 pass, 0 fail - and the artifact it
was rewritten from is committed beside it (`docs/workspace/evidence/edit-replace-v26-ci-51322411837/`), so the row can
be re-derived by `scenario-register-row-sync.mjs` on any later checkout. The product half is
`apps/web/src/workspace-replace.ts` and `global-change-contract.ts`: the find/replace pair now travels on `value`,
where `src/construction_pm/global_change_api.py:532-534` reads it, which is the reason every Replace preview the
shipped dialog sent used to answer 400. Of the paths that witness executed, `main.ts` is the one the merges moved -
only as main moved it, blob-identical to main's own copy - and the harness differs from the witnessed head by one
comment line where `2728edc21` re-pinned a `preview-e2e.mjs` cite. Line 3's HS-016 gate now resolves that run id from
the map this unit re-captured with `register-run-claims.mjs --fetch` - a pure superset of theirs, `113` runs
to `114` with `51322411837` the only addition, nothing removed and nothing they had measured rewritten.

Checks that gated the merge, on `0e595faf9`: `repro`, `test (3.11)`, `test (3.12)`, `test (3.13)`, `typecheck (apps/client-sync)`, `typecheck (apps/desktop)`, `typecheck (apps/mobile)`, `typecheck (apps/web)`, `web` - Actions run ids `51497524217`, `51497524220`, `51497524231`, `51497524242`. The only non-Actions entries on the PR were
the external `Vercel` contexts, reported apart and never used as a gate; this round the failing one said
`Deployment rate limited - retry in 24 hours` on the linked Vercel account, which is line 5's standing debt and not a
check this repository runs.

What the landing does not close, stated on the landed tree: CB-51's
`docs/qa/tools/v26-help-parity-audit/launcher-reference-project-row-cites.mjs` stays red with `red=35`, booked as its
own re-derivation unit rather than patched piecemeal inside a witness PR. `CB-66c` (which shape the `replace_text`
round trip carries through the definitions window) also stays open as an unmeasured round trip -
`assignmentFromDocument` reads a stored document back as `{value: "", replacement: pair}` while
`assignmentDocument` writes `{value: pair}`, and nothing has walked that path in a browser yet. And the icon-level
read of the same "Displays by default?" column that CB-62b left at PARTIAL is measured, derived and waiting as
`CB-62c`: `51` Help rows carry the column, 11 of them name a CUBI rail command whose shipped default
disagrees - each one named, hidden by derivation rather than by a typed list - 17 agree, 23 name no
command the parity table proposes so they cannot be joined at all, and the Move Toolbar section prints no such column,
which is booked as a named gap rather than guessed around.

### CB-66d landed as `fc2f40780` at 04:59:23Z: what #2775's squash left stale, and the rule that comes out of it

`155118944` is the commit that last wrote the five `ENG-KEY-K037` cells on main, but the carry file
`key-matrix-overrides.tsv` still named `1d7691132` - the branch commit #2775 was squashed from - in those rows' own
provenance columns. `key-matrix-drift-provenance.mjs --verify` derives the file from history rather than from notes, so
on a full-history checkout it refused (measured live at `4b93a2ef0`, whose carry file is the blob #2775 left): `PROVENANCE_DRIFT docs/qa/tools/v26-help-parity-audit/key-matrix-overrides.tsv line 21 is not what the history implies (tracked 84 lines vs derived 84): "ENG-KEY-K037\tcubi_impl\tmenu \"edit\" (17 rows) opens on Alt+E via apps/w"`. CB-66d re-emitted the file with that same tool instead of
editing five lines by hand: 1 file changed, 5 insertions(+), 5 deletions(-), all five of them `ENG-KEY-K037` (`cubi_impl`, `method`, `precondition`, `actual`,
`evidence`), and in each line only the provenance pair moved - `1d7691132` to `155118944` and that commit's
date-and-subject. Nothing else is claimed to be unchanged, it is shown: the tool writes a content hash beside every
carried cell and all 82 of them are byte-identical before and after (`sha1:c720b9c65`, `sha1:b8f11002f`,
`sha1:e2add7207`, `sha1:6fbaf1f45`, `sha1:5db818f83` for the five rows that moved), the line count, the column layout
and the LF blob shape are unchanged, and the landed blob `02bf5dc74` is the gated one. After: `PROVENANCE VERIFIED docs/qa/tools/v26-help-parity-audit/key-matrix-overrides.tsv - 82 carried cells across 11 commits, each named to a commit that touched the register on`.

Two things are booked here rather than acted on unilaterally. **The rule:** an artefact derived from git history has to
be re-derived *on main after a squash lands*, not only on the branch, because the squash is precisely the operation
that changes the history the artefact was derived from - #2775's landing record does not say this, this one does.
**The blind spot:** `ci.yml:36` checks out with `actions/checkout@v7` at its default depth of 1, and
`test_the_provenance_tool_verifies_the_committed_carry_file` skips on a shallow repository by design because the
provenance question needs the register's whole history. So #2797's three `test (3.11/3.12/3.13)` legs were green on the
same tree this unit calls red: a squash-only drift of a history-derived artefact cannot be seen from Actions at all,
only from a full-history local battery. Raising `ci.yml` to `fetch-depth: 0` would make the class of bug visible in CI,
but it also un-skips `tests/test_register_run_claim_gate.py`, which is line 3's gate - a shared-CI behaviour change
that belongs to a decision with the other lines, not to a docs fix, so it is recorded as an open question here.

### CB-62c landed as `6b7371918` at 06:02:15Z: the hidden-icon defaults came out of the text layer, and the plant had to learn that CI reads LF

Nine paths, +1066/-26, no product line beyond one registry import: `help-icon-first-run.mjs` reads the "Displays by
default?" column out of the Help text layer and emits `toolbar-icon-first-run.generated.ts`, and
`workspace-toolbar-registry.ts` takes its first-run set from that table instead of from a typed list. Measured live at
the gated head, the column carries `51` register rows, `11` of them name a CUBI rail command whose shipped default
disagrees, `17` agree, `23` name no command the parity table proposes and are reported as unjoinable rather than joined
by invention; the instrument's four planted falsifications (`icon_cell_blanked`, `first_line_past_end_of_pages`,
`parity_proposes_a_made_up_command`, `registry_lost_the_command`) were all refused, and `node --check` plus the 17-leg
local battery (`D:/Temp/cb62c-gates-lf.txt`, exit 0) ran on the head, not on an earlier draft of it.

**The landing shape was measured, not assumed.** `6b7371918` has one parent, `88cd78c84`, and its tree `43ea63dfe`
equals `git merge-tree --write-tree 88cd78c84 7ec0a2b02`; all nine paths carry the blob the legs were run on, compared
path by path. Main had moved `fc2f40780 -> 88cd78c84` over 17 paths while the legs ran, none of them one of this PR's
nine, so the kit's whole-tree equality to the head was arithmetically unavailable and the landing kit was changed to
prove the substitute instead of relaxing: path set equal to the PR's path set, per-path blob identity, and a required
disjointness between main's advance and the PR - a squash that quietly merged a reviewer's file with someone else's
would now be a refusal rather than a green summary.

**A plant that only bit on Windows is a plant that does not bite.** At `a47470695` CI's `test (3.11)`, `test (3.12)`
and `test (3.13)` legs all ended `failure` on *the plant found no derived row to falsify* - the fixture complaining
about itself, not the gate disagreeing with Help. The falsification searched the literal bytes `hide` + CRLF; that
shape exists only in a Windows worktree, because this repository runs `core.autocrlf=true` with no `.gitattributes`
while Actions checks the same blob out with LF, so on the runner the replacement was a no-op and `planted == original`.
`7ec0a2b02` matches the newline instead of assuming it (`hide(\r?\n)`), all three legs pass at that head, and the LF
shape was verified separately in a full-history worktree checked out with `autocrlf=false`. The rule this line takes
from it: a falsification that depends on a working-tree byte shape is a falsification that runs on one machine, and the
battery's `crlf=/bare_lf=` column is what makes that visible before CI has to.

**The two rows moved because an artifact said so.** Post-merge witnesses on the landed commit - run **51523460080**
(`toolbar-rails-v26.mjs`) and **51523467795** (`admin-currencies-rail-v26.mjs`), both `plan=success witness=success`
with `sha=6b7371918` - were downloaded and fed to `scenario-register-row-sync.mjs`, dry first, then with
`CB53_SYNC_CONTROL=1` (all 8 planted falsifications refused for each spec), then `--apply`. Row 72 became
`toolbar-rails-v26 VERIFIED 51+0-51` (it had been `48+0-48` on run 51287311747) and row 25 became
`admin-currencies-rail-v26 VERIFIED 6+0-6` (run 51187371611 before); `git diff` is 2 lines of
`docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv`, `crlf=140 bare_lf=0`, and each note keeps its `Previously:` chain
rather than echoing itself. HS-016 then refused the register it had just been handed - `9 claims, 2 rows refusing`,
`primary-run-missing` for both new runs, exit 1 - which is the gate doing its job on a row whose witness the captured
map did not hold yet; `register-run-claims.mjs --fetch` re-read the cited runs from Actions and: the same gate, re-run, reads `9 claims, 0 rows refusing` with exit 0 and `--control` still returns `ok: true` with `unguarded: []` and `unfixed: []`; the captured map holds 117 runs, the two new witnesses plus every run the register cited before, minus `51287311747`, which no row cites any more. The census then went red on its
own coordinate - `register toolbar-rails-v26: counters 51/0 disagree with the pinned 48/0`, the same for its scenario
triple, exit 1 - which is what a pin is for: the row moved because an artifact said so, so the pin moves to the
artifact and not the row back to the pin. `line5-closure-census.mjs` is re-pointed in this same commit to `"51"` with
run 51523460080 named where `51287311747` stood, and the three ids the artifact added are quoted out of that
`evidence.json` rather than described: `every painted toolbar's checklist agrees with the derived first-run icon set`,
`the checklist reveals a Help-hidden icon and Reset Toolbar returns it to Help's No`, `an icon Help hides per button
returns through its toolbar's Add or Remove checklist`. Re-measured
on main after the two landings, `line5-closure-census.mjs` exits 0 on `GREEN: line 5's four ledgers and its witness
rows are in the closed dispositions this census pins` and reads `register=138 rows, line-5 verified=26 partial=1
zero-scenario=2` and `keyboard=136 (97/10/29)`, `toolbar=139 (MATCH 84)`: 138 where the branch measured 137, the extra
row being line 4's `admin-privilege-v26` from `220a012fe` (#2799), so no disposition in this record is quoted from a
tree that no longer exists.

**What stayed red, and whose it is.** `witness (page-setup-v26.mjs)` fails at `7ec0a2b02` and fails on main: the control
dispatch **51520278614** on `3000ff958` answers 12 pass / 1 fail with `cb30-header-all-pages: the printed document has
1 sheet(s); fewer than 2 cannot distinguish a repeated band from a single one` - the same red line 3 already books in
`line3-hs002-artifact-harvest-2026-12-22/register.md` and `line3-hs006-red-refusals-rewitness-2026-12-23/witness.md`.
Line 5 does not fold that fix into a first-run-icons PR and does not lower `printSheets`' `minSheets = 2` to make a
matrix green; it reopens as **CB-67** - paginate the Administration band on paper (`@page` plus released
viewport-derived heights in `workspace-page-setup.ts`), not by the accident of a 1440x757 viewport.

### CB-51 landed as `c3b46fed9` at 06:12:43Z: the row gate was run by the tree it landed in, and a stale copy reads red=63

Three paths - the launcher harness's header, the fix-log entry, and the instrument - +131/-60, no product line. The
landing kit proves `c3b46fed9` has one parent (`6b7371918`), that its tree `a96cafba7` equals
`git merge-tree --write-tree 6b7371918 68f173437`, that all three landed blobs equal the gated ones, and that main's
advance `3000ff958 -> 6b7371918` over 25 paths touches none of them. `apps/web/src/main.ts` is the same blob (`9acea11ee`)
on both sides of that advance, which is why 28 re-pinned coordinates can still be true of a tree three PRs newer than
the one they were read off.

**A re-pin is only proven once the tree that carries it exists.** The instrument was extracted from the landed commit
(`git show c3b46fed9:docs/qa/tools/.../launcher-reference-project-row-cites.mjs`, blob-verified before running) and run
against that commit: `rows certified: 28, citations seen in the harness: 23, files read: 9` -> `GREEN: every coordinate
the harness cites holds on this tree`, exit 0; with `CB51_ROW_PROVE=1` the same tree produces 6 reds and
`PROVE ok: the repointed coordinates are caught`, so the green is the tree agreeing rather than the tool reading
nothing. Accidentally running the *other* copy first is the finding worth keeping: the `launcher-reference-project-row-cites.mjs`
that sits in a worktree checked out before this PR - the pre-re-pin table - gates the same tree at **red=63**. Two files
with the same name, one checkout apart, disagree loudly about main. The unit's own lesson generalises: gate a tree with
the instrument that commit carries, which is why `CUBI_REPO`/`<ref>` and the blob comparison exist in this tool rather
than a path handed to it.

**The three red contexts are the account, not the tree.** `Vercel - consttruction-pm-platform-public` and
`Vercel - consttruction-pm-platform-web` answer *Deployment failed*, and `Vercel - cubi-web-preview`
*Deployment rate limited - retry in 24 hours*; no repository leg is red at `68f173437` - `test (3.11/3.12/3.13)`,
the four `typecheck` legs and `web` all pass, and the browser leg for this unit (run **51521521448**, 10 pass / 0 fail,
`gitHead == testedCodeSha == 68f173437`, `confirmPrompts = []`, Close All answering `screen=register` with
`readsAfterClose = 25 / 52`) was paid for before the merge so the row it certifies is a witnessed row.

## What reopens the line

Only the ledgers' own owners can move a row, and any move makes `line5-closure-census.mjs` red: the totals, the
BLOCKED sets and the witness rows are pinned, so the same PR that re-grades a row has to re-pin this census and
update this table. That is deliberate — a line that quietly reopens is exactly the failure this file exists to make
loud. No row in this file claims a product behaviour that was not walked in a browser or read from the shipped
contract on the head named beside it.

## DEFERRED by owner policy, 2026-12-30

The owner fixed the project goal on 2026-12-30: **complete the CUBI Engineering capability set**, and line 5 works only
on the functionality the Engineering environment needs - the command bar and tools inside Engineering, real commands
with no fake or inert control, the Context Menu, Keyboard Shortcuts, RTL and the main interactions there. Every
remaining COV unit, register task and path-claims reference is off the critical path and deferred. Nothing was deleted,
reset or un-done; each unit below is frozen at a named head so resuming costs no archaeology, and the working tree
stays where it was.

**COV-05 - landed, so it is closed rather than open work.** The branch head `dc9d3012b` was squashed into main as
`31044a5c106b9a087540e9fa8c4f66fcb859ef26` (PR #2911): 76 of 76 local legs green and nine green CI checks at the
landing, with the two positional tables re-cut at 396 ledger and 778 prose cites. It made line 5's own prose citations
openable. Deferred in the sense that no further coverage of that class is queued: the next unit does not start because a
cite moved.

**COV-06 - deferred mid-flight at a green measured head.** Branch `line5/cov06-marked-claim-gate-2026-12-30`, open
PR #2914, frozen at merge head `95d375d86` on top of `21423edbf`, `c5e8f5ac2` and `7b40b9746`, cut from main
`31044a5c10`. Measured on that head: all three path-claims scopes green at 396 ledger / 800 prose / 24 claims cites with
zero refusals, the 27-plant negative control pass green, decision numbering green at 78 headings with max D-750, the
keyboard matrix check green, carry provenance verified at 43 cells across 9 commits, the closure census green, and the
help-coverage ledger matching its 974 topics. Left undone on purpose: the three `test` legs were never re-run green on
the frozen head (they were red on the earlier head `c5e8f5ac2` because of the very pin COV-06i repaired), the PR's gate
table still carries placeholders, and no squash-landing proof was run. The PR stays open and un-landed; landing it
needs a fresh CI read, not a re-litigation.

**COV-07 - never started.** The four ledgers the path guard does not read hold 890 further cites, 57 of them measured
dead on the frozen head (38 ambiguous bare `pages.txt`, 17 landing on blank lines, 2 naming a `config.ts` this checkout
does not carry). Booked as register row D-750's tail so the measurement survives.

**Two findings the deferral does not extinguish.** Line 4 reported that the prose table fails to re-derive on main tip
`31044a5c10`, row 430, with D-743 pointing at README text that is no longer there and a `.py` filter string absent from
that README. It is not a defect PR #2911 carried: a clean checkout of that commit exits 0 at 396 ledger and 778 prose
cites, README line 208 does begin the idempotence sentence, and the filter string belongs to the fence-audit tool's own
line 358, which the table reads back correctly. The report reproduces on a tree holding #2911's table with a README
still at #2909's shape, which is why the guard now prints the tree it measured and refuses two scope flags at once.
Second: the same tool counts an end-of-line-only difference as a file differing from HEAD, so a checkout with
`core.autocrlf=true` prints a stale-file count while the diff is empty - recorded here for whoever resumes COV-06,
because it is the same class of instrument that reports a difference the repository does not have.

**What line 5 works on instead.** The Engineering command bar and tools: every command the environment offers either
works or is absent, with no button that renders and does nothing. The first measurement pass is the registry's own
disabled reasons and the dispatch each command reaches, starting with the two that name a missing server contract - the
Activity dissolve command, whose engine ships behind an unreachable route, and Publish, whose reason says PDF and Excel
export is not implemented while a report service that stores, runs and exports exists beside it. Acceptance is the
Engineering window answering in a browser on a named head, not a ledger row turning.
