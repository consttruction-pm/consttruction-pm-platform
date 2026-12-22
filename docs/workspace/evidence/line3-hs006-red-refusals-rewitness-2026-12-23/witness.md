# HS-006 - the two harnesses HS-002 refused for a red witness, re-dispatched on main, still red, now with a cause

Line 3 · Help parity and witness governance · 2026-12-23. Companion to
`docs/workspace/evidence/line3-hs002-artifact-harvest-2026-12-22/`, whose census left both names in
`UNREGISTERED_BASELINE`, and to `register.md` in HS-005b's directory, which fixed the boot ordering these two already
follow.

## The question, and the answer

HS-002 harvested twenty-three register rows from artifacts CI already retained and refused three: `edit-replace-v26` and
`page-setup-v26` because *the newest retained witness was RED* - scoring an older green run would have buried a live
failure in the register - and `help-online-preference-v26`, which writes its evidence outside the directory the verdict
step reads and stays pinned for that reason alone. So the residue was never "these harnesses do not work"; it was "the
last time we looked, they did not pass, and looking again costs a dispatch". This unit spent those two dispatches.

Both came back RED on main's tip. No register row is written, the tool's HARNESS list gains nothing, and
`UNREGISTERED_BASELINE` stays at 16 names. What did change is the reason attached to each name. HS-002's sentence
was an inference from a stale artifact; the pin now carries a failure that reproduces on the current byte, at a named
line, which is the difference between a pin a reader has to re-litigate and a pin that names work.

## The dispatches

`workflow_dispatch` on `.github/workflows/line5-browser-witness.yml`, event `workflow_dispatch`, `--ref main` with
`sha=6d67e483a6d5c2b6e5b503d1c01e49beaa64e6ce` and `ref_hint=main` passed as inputs:

| harness | run | jobs | conclusion | witnessed sha | verdict over the leaf |
|---|---|---|---|---|---|
| `edit-replace-v26` | 51170493961 | `plan success ; witness (edit-replace-v26.mjs) failure` | failure | `6d67e483a` | `FILE edit-replace-v26/report.json verdict=RED status=failed scenarios=1 pass=0 fail=1 gitHead=6d67e483a testedCodeSha=6d67e483a capturedAt=? problems=[status=failed; scenarios_not_passing fail=1; exceptions=1] ; VERDICT refused red=1 of 1 reports (fixtures_skipped=0)` |
| `page-setup-v26` | 51171149475 | `plan success ; witness (page-setup-v26.mjs) failure` | failure | `6d67e483a` | `FILE page-setup-v26/page-setup-v26.json verdict=RED status=failed scenarios=13 pass=12 fail=1 gitHead=6d67e483a testedCodeSha=6d67e483a capturedAt=2026-12-22T21:14:00.458Z problems=[status=failed; scenarios_not_passing fail=1] ; VERDICT refused red=1 of 1 reports (fixtures_skipped=0)` |

The jobs column is how each run was identified, and it is the reason this unit nearly booked a lie. The first
dispatcher looked for "the newest `workflow_dispatch` run created after START", which races every other line that
dispatches the same workflow; the second confirmed the candidate by its job name `witness (<harness>.mjs)` before
reading a verdict, so a row - or a refusal - can never be scored from another line's artifact. The pairing has to come
from that job name rather than from the run payload: `gh api repos/.../actions/runs/<id>` returns `inputs` null on both
runs even though each was dispatched with a `harness` input, which is the same blind spot HS-003 recorded, and
`head_sha` alone says only that the run started from main.

`git rev-parse origin/main:apps/web/e2e/<harness>.mjs` equals that path at the witnessed sha for both (`11bc221babb0`,
`2c13e1c64823`), so each cause describes the file as it stands on main today rather than a byte that has since been edited.
`git rev-list --count 6d67e483a..origin/main` is 1 commits at the moment of writing (`origin/main` =
99b444993), and both equalities were re-read then rather than carried over from the dispatch: a `workflow_dispatch` head
is not a branch tip, and the only thing that makes a booked cause safe to read next week is that someone measured the
byte again at booking time.

## Why the first pass was not evidence and this one is

The first pair (51168086384 and 51168544884, both dispatched on `0c5991f4b`) failed partly for infrastructural reasons.
`edit-replace-v26` produced no report at all: its `apps/web/e2e/artifacts/` held `edit-replace-v26.mjs.log, preview-server.log` with no leaf directory for
the harness, and the gate printed `VERDICT refused reason=no_evidence_json
path=apps/web/e2e/artifacts/edit-replace-v26`, whose own hint is "the harness never reached its report step (or wrote
elsewhere); an empty artifact is not a witness". Its log died at
`CHROME_DID_NOT_START` in `launchChrome` (`apps/web/e2e/preview-e2e.mjs`, the 20-second wait for `DevToolsActivePort`)
while the preview it had started was answering `/preview/health 200`. Line 5's WB-02 - `014988bcd WB-02: launchChrome retires the browser and the runtime on every failure path (#2727)` - makes `launchChrome`
retire the browser and the runtime on every failure path, and ancestry is the whole point:
`git merge-base --is-ancestor 014988bcd 0c5991f4b` is False, so that run predates the fix it would have needed,
while on `6d67e483a` it is True.

Re-dispatching therefore separated a flake from a defect, and the honest answer is "both". For `edit-replace-v26` the
flake was real and is gone - Chrome starts now, the artifact GitHub retains grew from 978 to 2312 bytes, and the
leaf it writes holds `report.json, edit-replace-v26.mjs.log, preview-server.log` instead of nothing - but once the boot stops failing the harness trips on something
that is not infrastructural.

`page-setup-v26` was never infrastructural at all. It published a full thirteen-scenario report on `0c5991f4b` too, and
run 51168544884 failed the same leg with the same message there, so the only thing the re-dispatch changed for it is that
the failure now has a head where nobody can argue the launch was at fault.

## `edit-replace-v26` - the boot succeeds and the document never loads

| field | value |
|---|---|
| report file in the leaf | `report.json` |
| contract | `null` |
| scenarios / pass / fail | `1` / `0` / `1` |
| gitHead / testedCodeSha | `6d67e483a` / `6d67e483a` |
| capturedAt | `null` |
| exceptions / consoleErrors / apiFailures | `1` / `0` / `0` |
| failing scenario | `the run reaches its teardown without throwing` |
| its error | `WAIT_TIMEOUT: first load document` |
| artifact leaf | `apps/web/e2e/artifacts/edit-replace-v26` - 1 files, 0 png, 1383 B on disk here |
| verdict over the leaf | `FILE edit-replace-v26/report.json verdict=RED status=failed scenarios=1 pass=0 fail=1 gitHead=6d67e483a testedCodeSha=6d67e483a capturedAt=? problems=[status=failed; scenarios_not_passing fail=1; exceptions=1] ; VERDICT refused red=1 of 1 reports (fixtures_skipped=0)` |


The scenario list is one leg, `the run reaches its teardown without throwing`, and its error is the boot itself:

```
Error: WAIT_TIMEOUT: first load document
    at Page.waitFor (file:///home/runner/work/consttruction-pm-platform/consttruction-pm-platform/apps/web/e2e/preview-e2e.mjs:2160:11)
    at async Page.navigate (file:///home/runner/work/consttruction-pm-platform/consttruction-pm-platform/apps/web/e2e/preview-e2e.mjs:2175:5)
    at async main (file:///home/runner/work/consttruction-pm-platform/consttruction-pm-platform/apps/web/e2e/edit-replace-v26.mjs:348:5)
    at async file:///home/runner/work/consttruction-pm-platform/consttruction-pm-platform/apps/web/e2e/edit-replace-v26.mjs:492:1
```

`edit-replace-v26.mjs` is 24068 B and declares 8 legs in source; this head recorded one - the teardown leg -
because `Page.navigate` never got a document back, so none of Edit > Replace was exercised. The name stays pinned for a
load or fixture question owned by whoever authored `edit-replace-v26.mjs:348`; it is no longer pinned for a Chrome launch
flake, and saying so is the point of spending the dispatch.

## `page-setup-v26` - S13 still cannot print a second sheet, and the harness's own comment says it can

| field | value |
|---|---|
| report file in the leaf | `page-setup-v26.json` |
| contract | `"cubi-page-setup-v26.v3"` |
| scenarios / pass / fail | `13` / `12` / `1` |
| gitHead / testedCodeSha | `6d67e483a` / `6d67e483a` |
| capturedAt | `"2026-12-22T21:14:00.458Z"` |
| exceptions / consoleErrors / apiFailures | `0` / `0` / `0` |
| failing scenario | `Include on All Pages repeats the band on every sheet of the printed document` |
| its error | `Error: ASSERTION_FAILED: cb30-header-all-pages: the printed document has 1 sheet(s); fewer than 2 cannot distinguish a repeated band from a single one` |
| artifact leaf | `apps/web/e2e/artifacts/page-setup-v26` - 15 files, 12 png, 3169181 B on disk here |
| verdict over the leaf | `FILE page-setup-v26/page-setup-v26.json verdict=RED status=failed scenarios=13 pass=12 fail=1 gitHead=6d67e483a testedCodeSha=6d67e483a capturedAt=2026-12-22T21:14:00.458Z problems=[status=failed; scenarios_not_passing fail=1] ; VERDICT refused red=1 of 1 reports (fixtures_skipped=0)` |


The failing leg is S13, `Include on All Pages repeats the band on every sheet of the printed document`. It refuses inside `printSheets`, before any of the three assertions that give the
scenario its power can read the PDF:

```
Error: ASSERTION_FAILED: cb30-header-all-pages: the printed document has 1 sheet(s); fewer than 2 cannot distinguish a repeated band from a single one
    at assert (file:///home/runner/work/consttruction-pm-platform/consttruction-pm-platform/apps/web/e2e/page-setup-v26.mjs:137:25)
    at printSheets (file:///home/runner/work/consttruction-pm-platform/consttruction-pm-platform/apps/web/e2e/page-setup-v26.mjs:880:3)
    at async file:///home/runner/work/consttruction-pm-platform/consttruction-pm-platform/apps/web/e2e/page-setup-v26.mjs:1687:24
    at async scenario (file:///home/runner/work/consttruction-pm-platform/consttruction-pm-platform/apps/web/e2e/page-setup-v26.mjs:168:22)
    at async main (file:///home/runner/work/consttruction-pm-platform/consttruction-pm-platform/apps/web/e2e/page-setup-v26.mjs:1650:5)
    at async file:///home/runner/work/consttruction-pm-platform/consttruction-pm-platform/apps/web/e2e/page-setup-v26.mjs:2296:1
```

What makes this worth booking rather than shrugging at is that the harness argues about exactly this failure. At its
lines 1675-1680 the file says the control print was relaxed to one sheet because "CI's 1440x757 printed this demo board
one row short of a second sheet, where a local window fits that row", and that the at-least-two requirement - the one
that gives the scenario its power - "sits on the repeated print below". The repeated print is `cb30-header-all-pages`, and on CI
it comes back with one sheet too. So the split that was supposed to make the scenario sound does not: run 51168544884
(`0c5991f4b`) reports 13 legs with 12 passing and the same `cb30-header-all-pages: the printed document has 1 sheet(s); fewer than 2 cannot distinguish a repeated band from a single one`, with the noise counters
identical in both reports (exceptions 0, consoleErrors 0, apiFailures 0). Deterministic, not flaky.

The local witness of 2026-12-14 is the other half of the finding. `f03b9526e`, retained under
`docs/workspace/evidence/page-setup-v26-2026-12-14/`, ran 14 legs with 0 failures, and its own summary
records its `Include on: All Pages` row as 2 sheet(s), the band on 2 ([0,1]), evidence pdf `cb30-header-all-pages.pdf` - which is exactly what S13 was written to prove, and what CI's run cannot
observe because the document is one sheet long. This head publishes 13 legs. The fixture's shape moved between the
local witness and CI, and the scenario's written defence moved with it, which is precisely the drift a register row would
have buried.

This is booked and not repaired here. `page-setup-v26.mjs` is 142436 B, it belongs to the CB-30 unit's author, and a sound fix
means making the printed document overflow on CI's viewport and then re-dispatching to prove it - the author's call, not
a transcription this unit can improve by editing another line's harness.

## The matrix's own run citations, re-censused

The ledger half of the mandate, run over the whole matrix rather than only the rows this unit touches: every Actions run
id the matrix cites was resolved against the API, and each non-success id was re-read against the sentence that names it.

| measure | value |
|---|---|
| distinct run ids cited | 176 |
| ids GitHub no longer returns | 0 |
| conclusions | success 133, failure 42, cancelled 1 |
| ids cited with a green word whose run did not succeed | 0 |

So a reviewer who follows any citation from section 2 lands on a run that exists and that agrees with the prose naming
it. The 43 non-success ids are cited inside sentences that already say RED, refused, or exited 1 - HS-002's own
refusals, WB-02's failing legs, and the runs this unit just booked are among them. This is a claim that the matrix and
the API agree, not a claim that any harness is green.

## Gates

| gate | result |
|---|---|
| register data rows | 118 - unchanged by this unit, because nothing was scored |
| `UNREGISTERED_BASELINE` | 16 names before this unit, 16 after |
| names still pinned | `edit-replace-v26` and `page-setup-v26` both remain listed, and the comment above the list now names each one's cause |
| `py -m pytest tests/test_e2e_harness_register_census.py tests/test_matrix_row_shape.py tests/test_help_quote_pairing.py -q` | 34 passed in 10.35s |
| section 2.1 date-led rows | 254 before this insertion, 255 after - line 2's RES-006 row (#2733) landed on the same block while this unit was being booked, and the two rows sit unioned newest-first |
| line endings | matrix bareLF 0, census test bareLF 0, this document LF-only |

## What is and is not claimed

Nothing here promotes or demotes a requirement row: neither harness is cited as the witness of a section 2 requirement -
searched in the matrix, both names appear only in section 2.1's journal and in the evidence-name table - so the unit's
value is a pin that names its causes and citations that were re-verified. What stays booked, and where: the two causes
above with their run ids; `help-online-preference-v26` writing evidence outside the verdict directory; the `status`-less
reports of `auto-reorg-v26` and `tools005b-baseline-source-v26`; `account-password-v26`'s Postgres DSN dependency; and
the 12 harnesses `UNBOOTABLE_BASELINE` pins. Each is a conversion or a product question owned by the line that
authored it, and this unit's discipline is to spend dispatches and report what came back, red or green.
