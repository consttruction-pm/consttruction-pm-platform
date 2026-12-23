# ACT-009 - Help p.13 step 6's three pattern fields, witnessed in CI

Unit: matrix line 50 (`ACT-009`), Help v26 User Guide, "Change a Gantt Chart bar's style - under
Gantt Chart", printed page 13 of 37 (`docs/reference/help/user-guide-v26/pages.txt` lines
11125-11146). Branch `line2/act009-gantt-endpoint-patterns-2026-12-23`, PR #2763, booked head
`41746431862b53982e8a3a98aa652fbba4612171`.

## What the cell said, and what was actually missing

The acceptance clause read `per-endpoint patterns/collapsed/summary-only flags remain absent`. Two
of those three words were doing work the third was not. Step 6 asks for a pattern on the Start
Endpoint, the body and the Finish Endpoint; CUBI had one `pattern` field, one `Pattern` select, one
`is-pattern-*` class on the bar body, and both endpoint glyphs were always solid. That was a product
absence and it is closed here.

Step 7 ("specify whether to show the bar when collapsed, as summary bars only, or both") was not
absent. `groupBandBarLayers` (`apps/web/src/workspace-view.ts:7826`) returns
`style.showForGroupingBands || (collapsed && style.showWhenCollapsed)` and the dialog has carried
both checkboxes with a unit test. What step 7 lacked was a witness: no CI run had read those two
flags out of a rendered bar, so the cell's wording was an honest summary of the *evidence* and not of
the code. Legs 07 and 08 of the new harness read them in a browser now - the band bar appears only
while the WBS band is collapsed and disappears on expand, and the grouping-band caps carry endpoint
patterns of their own - which is why the clause is re-scored rather than merely extended.

## The one design decision worth reading

The pattern rides on `data-gantt-endpoint-pattern`, a data attribute, and not on a class. The shape
class string a marker carries is what `workspace-view.test.ts` already asserts on
(`cp-gantt-endpoint is-start is-diamond`, `... is-start is-triangle-down`) and what
`gantt-bar-styles-v26.mjs` captures in the browser (`className` of `.cp-gantt-endpoint.is-start`).
Appending a pattern class would have broken both, and rewriting their assertions to accommodate a
paint would have put this unit's convenience above evidence that already exists.

Two endpoint shapes were drawn with the zero-size border trick (`width: 0; border-top: 5px solid`),
which has no fill for a pattern to sit on. They become an 8x5 box with a `clip-path`, the technique
the same stylesheet already uses for the identical body shapes at `.cp-gantt-bar.is-body-triangle-*`.
The painted box, the 5px height and the vertical centring are unchanged; the rule the older suite
pins (`.cp-p6 .cp-gantt-endpoint.is-triangle-down {`) still exists; and leg 06 measures the box and
the centring in the browser rather than trusting this paragraph. `outline` paints an inset ring
because `clip-path` clips decoration outward, and `solid` needs no rule at all.

## The witness, and the two runs that were not enough

Run 51284752723 (`line5-browser-witness`, harness=gantt-bar-endpoint-patterns-v26.mjs, sha booked
head) returned `verdict=GREEN status=passed scenarios=11 pass=11 fail=0` and `WITNESS_ACCEPTABLE`;
the report in `witness-green-51284752723.json` stamps `gitHead` and `testedCodeSha` both equal to the
booked head, `capturedAt=2026-12-23T08:18:57.705Z`, empty `exceptions`/`consoleErrors`/`apiFailures`,
and 11 screenshots. Run 51284765174 returned the same shape for `gantt-bar-styles-v26`
(`scenarios=9 pass=9 fail=0`, `capturedAt=2026-12-23T08:19:11.304Z`) in `witness-green-51284765174.json`.

Two earlier runs are named rather than dropped:

* 51278599191 on `fc0f2acb2` was GREEN 11/11, and is not what the row rests on. The next commit
  (`417464318`) changed the harness itself to satisfy `harness-selectors.test.mjs`'s combinator rule -
  the pattern-select lookup had been built by concatenating a marker onto a selector - and a witness
  does not carry across a byte change to the thing that took it. The PR's Client Typecheck and
  ConstructionPM Web CI legs were red for exactly that reason, reproduced locally as one failing test
  out of 46 before the fix and zero after it.
* 51275939503 was the first attempt to re-source `gantt-bar-styles-v26`, whose read set this unit moves.
  It printed `witness: preview ready at http://127.0.0.1:46509` and then nothing until the
  30-minute job timeout cancelled it, uploading no artifact. The prologue of that run is byte-equivalent
  to the harness that finished in 45 seconds either side of it, so the cause was looked for rather than
  assumed; the retry on the same workflow and the same tree came back 9/9 in under two minutes. The
  reading this record takes is that the hang belonged to the runner, and the dead run stays named here
  because a record that only lists its winners is not evidence.

## Why the sibling row moved

`gantt-bar-styles-v26` sat at VERIFIED on `isolated-log` - a local transcript, the shape HS-001 exists
to retire - and this unit changes three of the files its verdict reads: `apps/web/styles.css`,
`apps/web/public/styles.css` and `apps/web/src/workspace-view.ts`. The old claim was void here whether
or not anyone scored it. It is re-sourced from run 51284765174 instead, and `git diff --name-only
cb9baed71..417464318 -- apps/web/e2e/gantt-bar-styles-v26.mjs apps/web/e2e/witness-boot.mjs
apps/web/e2e/preview-e2e.mjs` is empty: the harness and its two shared helpers are the same bytes the
isolated-log row walked, and only the product underneath them moved.

## How the register rows were written

Neither row was typed. Both were written by
`node docs/qa/tools/v26-help-parity-audit/scenario-register-row-sync.mjs --artifacts=<downloaded run
artifact> --register=docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv --head=<full sha> --run=<id>
--only=<spec> --apply`, whose refusal list is what makes that statement mean something: a report whose
`gitHead` or `testedCodeSha` is not the witnessed head, a zero scenario count, a declared counter that
disagrees with the scenario list, or a non-empty `exceptions`/`consoleErrors`/`apiFailures` writes
nothing and exits 1. The two specs were added to that instrument's `HARNESS` list for the same reason
HS-001 added its own - an unlisted spec is skipped quietly, which is the failure mode the list exists
to refuse. The instrument's self-test was run on this input: `CB53_SYNC_CONTROL=1` planted seven
falsifications and every one was refused (`CONTROL PASS: all 7 planted falsifications were refused`).

## The second rebase, and what a carry has to be measured on

Three more `main` moves landed after the booking commit was written (#2765 CB-63b's icon-menu reads, #2766 the
assistant's MCP handshake, #2767 HS-012's boot trio). The branch was rebased onto `4ad3dc99a`, which is the point
where a witness either carries or does not, and the test is not rhetorical: `git rev-parse` over the fifteen read-set
paths returns the booking head's bytes for all fifteen, and the booking commit itself is documentation-only over the
head the witnesses ran (`git diff --name-only 417464318..bcc38c364 -- apps/web/ tests/` is empty), so neither the moves
nor the booking touched the product the harness reads or the tests that pin it.
Neither witness was re-taken; runs 51284752723 and 51284765174 still describe the tree that lands, and
`blob-carry.txt` holds both tables - base against each main tip, and witness head against booking head - because a
carry that is asserted in prose is the thing this record exists to refuse.

The rebase also re-pinned the census, and one number in it was wrong the first time: the row said 138 `*-v26.mjs`
harnesses where the tree holds 137 on the base, on the witness head and on the booking head alike. The register went
130 to 133 and `CI_CERTIFIABLE` 26 to 29 because #2767 appended three rows and three allowlist entries of its own, and
both sides of those appends were kept. The wrong figure is named here rather than edited out, because a census that is
only ever restated correctly teaches the next reader nothing about how it is taken.

## What this unit does not claim

No per-type style preview graphic. No Add/Delete of custom bar rows. Matrix line 50 therefore stays
`WIRED_WRITE`, and the register's two VERIFIED rows describe eleven and nine browser readings, not a
closed requirement.

## The landing read-back, and the one path that did not carry

#2763 squash-merged as `fc2b69f64b9eaf404a430a407aa0cd57691815fb` at 2026-12-23T09:38:07Z with
`--match-head-commit 470e5f83996bf1944654d22e82ccca4de7a06f37`. The merge was authorised on the Actions
rollup being green on that head: four typechecks, `web`, and `test (3.11)` / `test (3.12)` / `test (3.13)`
all pass. The only red row is Vercel's `cubi-web-preview`, which fails on `build-rate-limit` and is reported
apart rather than as a gate.

Then the read-back, which is the part that decides anything: fifteen read-set paths, `git rev-parse` against
the landing commit and the booking head. Fourteen match. The fifteenth is `apps/web/e2e/preview-e2e.mjs`,
`ee8aa220` on the witnessed tree and `75c5eee7` on main - moved not by this unit but by #2756 (line 5's
identity environments), which landed in the same window. Reading the move, all six hunks of
`git diff -U0 4ad3dc99a origin/main -- apps/web/e2e/preview-e2e.mjs` sit inside `runEnterpriseJourney`, and
both gantt harnesses import only `Page, launchChrome, waitForHttp, artifactsDir, gitHead` from that file
with zero occurrences of the changed function (`grep -c` returns 0 for each).

That scoping is a reading of someone else's diff, not a certificate, so it was not relied on. Both harnesses
were re-witnessed on the landing commit itself: runs 51300520742 (`gantt-bar-endpoint-patterns-v26`,
`scenarios=11 pass=11 fail=0`, `gitHead=fc2b69f64 testedCodeSha=fc2b69f64`,
`capturedAt=2026-12-23T09:44:01.004Z`) and 51300543832 (`gantt-bar-styles-v26`, `scenarios=9 pass=9 fail=0`,
same head, `capturedAt=2026-12-23T09:43:51.606Z`), each re-judged from its downloaded artifact with
`ci-witness-verdict.mjs --expect=fc2b69f64b9e...` printing `VERDICT ok artifacts=1 red=0
fixtures_skipped=0`. Both register rows were then rewritten from those artifacts by
`scenario-register-row-sync.mjs --apply`; the same invocation under `CB53_SYNC_CONTROL=1` refused all eight
planted falsifications on this input. The instrument's control count is eight here and was seven at the
booking head - main's copy reads `mutants.length + 4` where `417464318` read `mutants.length + 3`, measured
with `git show <rev>:docs/qa/tools/v26-help-parity-audit/scenario-register-row-sync.mjs`.

The rows therefore now rest on witnesses taken on the commit that ships, and the 417464318 pair - which was
and remains a true record of what those two harnesses did on that tree - stays in each row's `Previously:`
chain rather than being edited out. Census re-measured on the landing tree: register 133 data rows,
`git ls-tree -r HEAD -- apps/web/e2e` 137 `*-v26.mjs` harnesses, `CI_CERTIFIABLE` 29 entries, section 2.1
263 date-led rows before the row this commit adds. `landing-readback.txt` holds both tables.
