# PWRC-24 evidence: the CI witness that timed out on a notice the panel had already replaced

Booked against the landed sha `2c27d98cf4` (the squash of #2907 / D-747). Scenario 09 of
`apps/web/e2e/project-website-v26.mjs` had never executed before this run, and this is the first run of this
harness anywhere in which scenario 08 passed.

## the run

| field | value |
| --- | --- |
| workflow | `line5-browser-witness.yml` (dispatch-only), event `workflow_dispatch`, display title "Line 5 browser witness (full-stack preview)" |
| run | 52626149387 · https://github.com/consttruction-pm/consttruction-pm-platform/actions/runs/52626149387 |
| harness | `project-website-v26.mjs` |
| `gitHead` / `testedCodeSha` | `2c27d98cf459047926c84d116c3e655164ab2a0d` / the same value (they agree) |
| contract / baseUrl | `cubi-project-website-v26.v1` · `http://127.0.0.1:44941` |
| verdict | `failed`, 8 passed, 1 failed, ids 01, 02, 03, 04, 05, 06, 07, 08, 09 |
| captured / finished | 2026-12-29T22:37:53.394Z / 2026-12-29T22:38:54.278Z |
| exceptions / consoleErrors / apiFailures | 0 / 0 / 0 |
| artifact | `project-website-v26.mjs-witness-ci-52626149387`, id 18190780715, 2,165,818 B |
| jobs | `plan` 162861711598 completed/success, 6 of 6 steps · `witness (project-website-v26.mjs)` 162861993232 completed/failure, 13 of 17 steps |
| steps not green | "Run project-website-v26.mjs against the served preview", "Gate the artifact on the tested commit" |
| judging | `problems=[status=failed; scenarios_not_passing fail=1]` then `VERDICT refused red=1 of 1 reports (fixtures_skipped=0)` (logs/verdict.log) |

The harness blob the run tested is this branch's base blob: `git rev-parse 2c27d98cf4:apps/web/e2e/project-website-v26.mjs`
and the same command at this branch's base both answer `31efe8aaede71e3397339b9f644f31de5e7cd646`, and `git merge-base
--is-ancestor 2c27d98cf4 HEAD` is true. The diff from that sha to this tip is not empty - it is this unit's own repair,
printed in logs/gates.log as `16  11  apps/web/e2e/project-website-v26.mjs` - and the same log walks the 13 waits on
the base blob and on the shipped file at one line number each, because the repair swaps 11 lines for 11 and puts its
five new lines after `:1151`. So the frames in the trace below are line numbers in the file this pack repairs.

## the scenarios, as the artifact records them

| id | status | name | first line of the error |
| --- | --- | --- | --- |
| 01 | pass | Tools ▸ Publish ▸ Project Web Site opens the publisher dialog on p6-project-website.v1 with the Default scheme protected | — |
| 02 | pass | Publish renders a static site that is listed and fetched back from its own route | — |
| 03 | pass | Witness Site Edited | — |
| 04 | pass | Save Scheme adds a named scheme and Delete Scheme removes only that scheme | — |
| 05 | pass | Delete removes only that published site and its files | — |
| 06 | pass | Graphics tab assigns the project's layouts and the site serves their report pages | — |
| 07 | pass | Reports tab assigns the project's reports and the site serves their pages | — |
| 08 | pass | Display Properties edits one scheme element at a time and Save As keeps those lines on that element | — |
| 09 | fail | The scheme's Scheme field republishes with the element rule, and an out-of-range Size is refused by name | `Error: TIMEOUT waiting for repaired size notice; notice="Replaced scheme “Element Witness Scheme” (revision 2)." state=ok` |

Scenario 03's `name` is the site name the scenario typed, not its title; the harness's own log calls the same id
"Edit republishes in place and the served file carries the edited name". The report carries no title field, so the
table prints what the artifact holds.

## the failure, verbatim

```
Error: TIMEOUT waiting for repaired size notice; notice="Replaced scheme “Element Witness Scheme” (revision 2)." state=ok
    at waitForNotice (file:///home/runner/work/consttruction-pm-platform/consttruction-pm-platform/apps/web/e2e/project-website-v26.mjs:399:9)
    at async file:///home/runner/work/consttruction-pm-platform/consttruction-pm-platform/apps/web/e2e/project-website-v26.mjs:1151:23
    at async scenario (file:///home/runner/work/consttruction-pm-platform/consttruction-pm-platform/apps/web/e2e/project-website-v26.mjs:115:22)
    at async main (file:///home/runner/work/consttruction-pm-platform/consttruction-pm-platform/apps/web/e2e/project-website-v26.mjs:1084:5)
    at async file:///home/runner/work/consttruction-pm-platform/consttruction-pm-platform/apps/web/e2e/project-website-v26.mjs:1204:1
```

The frames inside the harness are `:399` (`waitForNotice` itself), `:1151` (the wait this unit repairs), `:115`
(`scenario`'s body), `:1084` (`main`) and `:1204` (the top-level call) - `logs/notice-census.log` section C prints
that split. Only one of them is a notice wait.

## what the leg at :1151 asks the panel for

Scenario 09's last three acts are at `:1134-1162`. The harness selects the `site-name` element, types `500` into
`[data-pw-element-field="size"]` and clicks `[data-pw-action="save-scheme"]`; `:1138` waits for
`noticeState === "error" && notice.includes("point size")`, which is the panel's refusal sentence at
`project-website-api.ts:522` (`Size is a whole-number point size within the limits the dialog states.`), then
confirms the typed line survived the refusal (`:1141`) and that the stored scheme did not move (`:1146-1147`).
`:1149-1150` type a legal `24` and click the same action again, on a scheme that already exists.

`workspace-project-website.ts:875` is one `state.notice = {` region holding a ternary with two arms:
`Saved scheme “${schemeId}”.` when the save creates, and `Replaced scheme “${schemeId}” (revision ${…}).` when it
replaces. The second save at `:1150` takes the replace arm - which is what the run's own `notice=` field shows. The
wait at `:1151` asked for the create arm. No repaint can satisfy it, so the leg times out with `state=ok`: the strip
was showing a sentence the predicate had never been able to name.

The wait's return value is not discarded. In the file this unit ships, `:1156` reads the revision out of the notice the
wait accepted (`resaved.notice.match(/\(revision (\d+)\)/)`), `:1157` refuses a notice that carries no number to compare
it against, `:1160` compares that announced number to the revision the listing reports, and `:1161` compares the
listing's revision to `elementSchemeRevision + 1`. Those lines are part of this repair, not part of the file the run
tested: the base blob went from the wait straight to a listing and asserted the step (`:1154-1157` there), so the
comparison between the panel's own claim and the API's, taken off the same write, exists only on this branch. Nothing
after `:1151` has executed in either version - in the base blob because the wait could not resolve, and in the repaired
file because no run of it has happened yet.

## the sentences a wait can name

`logs/notice-census.log` section A builds the universe from the two source files by structure rather than by
listing, and the gate rebuilds it the same way independently:

| source | rows |
| --- | --- |
| `state.notice = {` regions in `workspace-project-website.ts` | 10 sentences from 10 regions (8 regions carry a literal; `:799` and `:875` are ternaries contributing both arms; the two counts are printed by a leg of `logs/gates.log`, not recounted here) |
| `return "…"` lines of `websiteDirectoryProblem` (`project-website-api.ts:512`) | 2 |
| `websiteRefusalText` (`project-website-api.ts:522`) - the English half of each code pair, plus the backtick fallback | 26 |
| **sentences in the universe** | **38** |

34 of them are distinct literal strings: `Enter the Web Site Name.` is painted from three places (`:783`, `:822` and
the refusal table), `Enter the scheme name.` from two (`:858` and the refusal table), and the privilege refusal from
two codes. A Persian half of a `say(locale, EN, FA)` pair is a sibling of the same branch, not another sentence, so
the English halves are what the predicates are tested against.

## the 13 waits, before and after

Section B of the census walks each wait to the sentence it selects. "before" is the base blob, "after" is the file
this unit ships.

| # | scen | line | before | named | after | named |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 02 | :646 | `startsWith("Published")` | 2 | `startsWith("Published") && includes(" pages)")` | 1 |
| 2 | 03 | :683 | `startsWith("Saved")` | 2 | `includes("and re-rendered its files")` | 1 |
| 3 | 04 | :707 | `includes("scheme")` | 7 | `startsWith("Saved scheme")` | 1 |
| 4 | 04 | :716 | `startsWith("Deleted scheme")` | 1 | unchanged | 1 |
| 5 | 05 | :728 | `startsWith("Deleted")` | 2 | `includes("and only its files")` | 1 |
| 6 | 06 | :762 | `startsWith("Published")` | 2 | `startsWith("Published") && includes(" pages)")` | 1 |
| 7 | 06 | :797 | `startsWith("Saved")` | 2 | `includes("and re-rendered its files")` | 1 |
| 8 | 07 | :862 | `startsWith("Published")` | 2 | `startsWith("Published") && includes(" pages)")` | 1 |
| 9 | 07 | :899 | `startsWith("Saved")` | 2 | `includes("and re-rendered its files")` | 1 |
| 10 | 08 | :1019 | `includes("scheme")` | 7 | `startsWith("Saved scheme")` | 1 |
| 11 | 09 | :1109 | `startsWith("Published")` | 2 | `startsWith("Published") && includes(" pages)")` | 1 |
| 12 | 09 | :1138 | `includes("point size")` | 1 | unchanged | 1 |
| 13 | 09 | :1151 | `startsWith("Saved scheme")` | 1 | `startsWith("Replaced scheme")` | 1 |

Ten of the thirteen named more than one sentence; none named nothing; eleven sites changed their conjuncts and two
kept them. After the repair no site names more than one and none names none. Seven of the thirteen waits sit on an
arm of one of the two ternaries, which is why a prefix that is unique in the file can still be wrong: uniqueness is
a property of the string, not of the branch that prints it.

The two sites that kept their conjuncts are the two that were already right, and they are the argument for the shape
of the fix rather than of the count: `:716` waits after clicking `[data-pw-delete-scheme="…"]`, whose handler's only
notice assignment is `:923 Deleted scheme “…”.`, and `:1138` is the error leg, which names a refusal sentence that no
other branch paints.

## uniqueness is not the test

The census prints the case CI died on as its own block: `startsWith("Saved scheme")` selects exactly one sentence,
`:875 Saved scheme “…”.` - and the panel painted the sibling arm, so the predicate was satisfied by nothing the run
could produce. `startsWith("Replaced scheme")` selects one sentence too, and it is satisfied by the sentence in the
artifact's `notice=` field. Both facts are reproduced by legs in `tests/test_pwrc24_notice_branch_wording.py`
(`test_the_pre_repair_leg_could_not_have_been_satisfied_by_that_run`,
`test_each_wait_names_a_sentence_the_handler_its_click_calls_can_paint`), which resolve each click through the
panel's `data-pw-action` dispatch to the handler the dispatch calls and then to the `state.notice` assignments inside
that handler, so the arm is chosen by the code path rather than by prefix arithmetic.

## the files the run kept

The artifact's report directory is `apps/web/e2e/artifacts/project-website-v26`. `witness.json` is committed here: the
artifact's file is 5,602 B, sha256:7f17b6692811, and the pack copy is that file as this checkout writes it - 5,762 B on
disk, 160 CRLF endings, sha256:b14b3835130e - which passes through the repo's clean filter to blob
`e606056678c0b3e4a5b812bd4ad0fc3879ab12cf`, the same blob id the artifact's own bytes hash to, so what lands in the tree
is the report byte for byte. `project-website-v26.mjs.log` sits one level above that directory in the artifact, at 2,636 B
and sha256:0ae8568b39e4, and the pack copy under `logs/` carries this checkout's line regime rather than the artifact's:
2,676 B, 40 CRLF endings, sha256:2c3d97634646. The two are not identical on disk and the print says so; they are
identical once CRLF is folded, and the pack copy's clean-filtered blob `64bd3805f9e9ff8a3e5a17509d7c1479ff22669d` is the
blob the artifact's bytes hash to, so the tree stores the run's log unchanged even though the working file is re-ended.
Both comparisons, including the
parsed-JSON equality and the scenario ids, are the section of `logs/gates.log` headed "what the pack's copies of the run's
own files are, byte for byte", which sits between the superseded battery pass it quotes and the `register-path-claims`
legs the rebased main brought in; the re-take of the register-reading gates closes the log under that section.

- `01-publisher-dialog.png` · 284596 B · sha256:321d1f7be13f
- `02-site-published.png` · 276608 B · sha256:8ca6510e517c
- `03-site-edited.png` · 281926 B · sha256:48ee7ea6e949
- `04-scheme-lifecycle.png` · 282231 B · sha256:600b0ed73fa4
- `05-site-deleted.png` · 289700 B · sha256:2bba43f3f3fc
- `06-graphics-tab.png` · 282944 B · sha256:af1e961c6e10
- `07-reports-tab.png` · 236010 B · sha256:fb8a86ddb045
- `08-element-lines.png` · 269894 B · sha256:8b9c4e470a1b
- `witness.json` · 5602 B · sha256:7f17b6692811 — committed here
- `project-website-v26.mjs.log` · 2636 B · sha256:0ae8568b39e4 — committed under `logs/` as 2,676 B re-ended to CRLF,
  same content
- `preview-server.log` · 16783 B · sha256:64c7007fea54 — kept out: it carries the preview DSN

There is no `09-*.png`: the scenario dies at `:1151`, and its capture call is at `:1163`.

## what the run does not prove

It proves nothing green. The artifact is red on its own report and the verdict step refused it, so no ledger row is
re-booked from it and register row 86 keeps its own citation; that is the first half of the two-step sequence D-734
set, and the dispatch on the sha this lands at is the second.

It also does not prove the repaired leg runs. The gate shows the pin now names the arm the click's handler paints and
selects one sentence out of 38, and the artifact shows the sentence the panel really painted at that moment - but the
read-back at `:1152-1162` and the capture at `:1163` have still never executed, and neither has any of scenario 09's
arithmetic after the wait. A green dispatch on the landed sha is what would close that.

Two things this unit leaves where they are. `:1095`, `:1141` and `:1142` read `.find(...).answer` off a control row
without confirming the row exists, so a missing `size` line would raise `TypeError` and name nothing; that is PWRC-25,
not this row, and two of the three sites sit in the very leg above. And no local run of this harness on this host
reaches scenarios 07 or 08 - the environment divergence between this host and the runner is owed by PUB-001b
(task #26), which is why every claim here is carried by a CI artifact rather than by a local replay.
