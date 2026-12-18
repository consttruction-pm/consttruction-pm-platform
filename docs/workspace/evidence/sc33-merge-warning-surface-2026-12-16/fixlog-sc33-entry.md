### SC-33 — every merge warning arrives with an id, and the screen translates from the id (surface, 2026-12-16)

Four notes are owed by a merge and by nothing else: the relationship removal DEC-001 says the engine cannot tell apart,
the records a merge leaves behind in the source project (printed page 113 of 187), the baseline copy that makes the
operation reversible (printed page 22 of 61, corpus 15534-15536, sheet footer at 15554), and the scheduling dates the
preview never shows (printed page 25 of 61, corpus 15698-15699, sheet footer at 15718). All four were already served, in
English, as free text in the merge answer's `warnings` list, and the dialog printed that text. So an operator reading a
Persian screen was shown four English sentences and nothing else — the one surface of this service that had a
localization regime (DEC-008: the interface localizes from a stable id, never from the journalled sentence) was localizing
from prose.

*The answer carried sentences and no names.* `scenario_merge.py` built its warning list by appending strings from four
places in one function. The unit does not reword any of them — DEC-014 forbids describing one rule in two vocabularies,
and the journal stores exactly those sentences — it pairs each with an id while it is being composed:
`_warning_pairs` returns `[(id, sentence), …]` in the order the service says them, and `_warnings` is now the
sentence-only view of that one list, so the two halves cannot fall out of step. The answer gains `warning_keys`, read
additively by the client like `next_action_keys` before it: an answer without the field parses, and the dialog falls back
to the sentences it has.

*The dialog translates from the id and keeps the sentence as the fallback.* `warningSentences` maps each of the four ids
to a function of the served sentence, and each function re-derives from that sentence the only facts the service knows —
the count of removed relationships, whether the answer is a preview or an apply, the field list after the colon — and
writes them into the Persian line. A sentence whose shape has moved, an id the table has never met, and an answer that
predates the ids all take the same path: the English the service journalled, printed as it arrived. Nothing invents a
count.

*The pairing is now provable from the rendered page.* Each warning renders as its own `<li data-scenario-warning="<id>">`
under one `role="note"` list labelled "Warnings"/"هشدارها". Before this the witness could only count items; now the ids
it reads back are the ids the server sent, in the server's order, beside the text it sent with them.

**What moved.** Nine product and test files, 741 insertions against 19 deletions, recounted from the landed merge
`dd6cb8b50` rather than inherited from the branch (the draft's 8 files / 691 insertions was measured before the CI-repair
round grew `tests/test_scenario_merge.py` by 31 lines and `apps/web/src/scenario-api.test.ts` by 2, and before the pairing
table joined): `src/construction_pm/scenario_merge.py` (the four id constants and the single-pass `_warning_pairs`, with
`_warnings` reduced to its projection), `apps/web/src/scenario-api.ts` (the additive `warning_keys` field, its shape guard,
and its frozen read), `apps/web/src/scenario-merge-dialog.ts` (the table, `mergeWarningLines`, and the labelled list), the
three colocated tests, `tests/test_scenario_merge.py`, `apps/web/e2e/projects-scenario-e2e.mjs` (leg S15), and two rows of
`tests/test_help_quote_pairing.py` 's census table. Seventeen of the deletions sit in the one Python function that stopped
building two lists; the other two are rows of the pairing table that this unit's own added cites made stale,
amended to green counts only, with the reason written under the table instead of here. Three Python tests, five client
tests and one e2e leg are new; no existing assertion was removed — the gate's removal scanner reports 0 removed assertion
lines over the diff, after its own control convicts three planted removals.

**The gate.** The heavy half ran where Line 2 runs heavy legs now: on GitHub-hosted runners, on the head that merged. Run
`50149862286` on `ca5b6120f` reads `test (3.11)`, `test (3.12)` and `test (3.13)` each at 9885 passed, 25 skipped, 17
subtests passed and 0 failed, taken from each job's own pytest summary line rather than from the run's conclusion, and its
check table is 10 of 10: the three matrix jobs, `web`, the four `typecheck (apps/*)` legs and both Vercel checks.
`ci-green-ca5b6120f.txt` prints the run's `headSha` and compares it against the pushed head before it prints anything else,
and ends `VERDICT: CI MATRIX GREEN ON THE REPAIRED HEAD`. The 25 skips are quoted as the job wrote them: this unit produced
no attribution record for them, so no sentence here claims to explain them. The `web` leg's own vitest totals live in its
job log; this row quotes that leg's verdict rather than retyping a number it did not read. The static half is
`docs/workspace/evidence/sc33-merge-warning-surface-2026-12-16/scripts/sc33-final-gates.py`, which recomputes 39 legs in
one pass on this tree and reports `VERDICT: SC33 STATIC GATES PASS`: the compile sweep over both touched Python files,
`node --check` on the probe, the resolve-then-parse proof over every injected `evaluate` body (77 bodies clean, and the
planted dropped-backslash control convicted at 76), the id coupling, the fix-log's CRLF integrity, and the census. The
queued half is committed too: `docs/workspace/evidence/sc33-merge-warning-surface-2026-12-16/scripts/run-gates-sc33.py`
takes a window only after the previous lane's log reports a *passing* verdict — reading whichever `gates-2480-carried*.log`
is newest rather than a filename frozen today, because a queue that hits its ceiling is relaunched under a new name, and
following the stale one would let two runners steal the window from each other. `--selftest-order` plants all four
prior-lane states (no terminal line, ceiling, red, pass) and requires the guard to release only on the last. It also
refuses a green that collected nothing — each leg is compared against a tally floor counted from the tree's own test
declarations ( `docs/workspace/evidence/sc33-merge-warning-surface-2026-12-16/scripts/count-leg-floors.py`:
170/7/49/69/2289), and `--selftest-floors` shows the guard convicting four planted short readings. The bundle's
`witness-lane-preflight.txt` records the fifteen guard legs with each command's own exit code, including the tree guard
measured from both sides — rc 0 on the clean lane, rc 2 once a tracked file is deleted — and the ledger splice refusing
today's file, because `### SC-32 ` is not in the fix-log while #2480 is still open. That refusal is the point of
`docs/workspace/evidence/sc33-merge-warning-surface-2026-12-16/scripts/sc33-fixlog-splice.py`: the entry can only land
after that unit merges, it lands between SC-32 and whatever follows, and it keeps the ledger's CRLF-only shape. The
instrument also refuses a draft whose placeholder fields are still unfilled unless the flag says otherwise, and every one
of those rules is proved against a fabricated ledger by `--selftest` before it is trusted with the real one.

**The coupling, because it is the part that can rot silently.** The gate imports the service from this checkout, builds a
plan that earns all four notes — two relationship removals, one surviving deletion, an unmarked baseline, two hidden
dates — calls `_warning_pairs` for preview and apply, and reads each served sentence back through a transcription of the
dialog's own parse. It requires the count the Persian line would quote to equal the plan's own relationship total, the
field list to equal the plan's own scheduling list, the marker the preview/apply branch turns on to be present in the
preview answer and absent from the applied one, exactly one `): ` to split on, and the Help citation to sit on the near
side of that separator so a translated line never carries a stray parenthetical into its list. Five planted defects prove
the leg is not decorative: rewording the tense marker, leaving the preview's marker in the applied sentence, pushing the
citation past the split, serving a count off the plan, and renaming the response field inside the sentence — each one
convicted, and none of them convicted by a checker that only proves the tree parses.

**Witness, and its limit.** S15 is the browser half of the same claim: the page's own preview answer is captured from the
network, compared item-for-item against the rendered English lines, then the screen is switched to Persian and a second
preview is compared against the rendered Persian lines, which must differ from the served text while keeping the count, the
tense and the field list. It was taken, on a runner. Leg S15 of `projects-scenario-e2e.mjs` ran in witness run
`50257842780`, whose evidence JSON pins `gitHead` and `testedCodeSha` to the same commit,
`68016d76ea36ab6511348effdd575f3048f5a8fe`, and `dd6cb8b50` — SC-33's landing merge — is an ancestor of that commit, so the
page the runner drove carried this unit's ids. The bundle reads 19 scenarios, `passed 19 failed 0 skipped 0`, empty
`exceptions`, `consoleErrors` and `apiFailures` arrays, and 27 screenshots, among them `s15-warnings-in-english.png` and
`s15-warnings-in-persian.png`. The S15 record itself: `englishIds ["no_prior_merge_baseline"]`,
`persianIds ["no_prior_merge_baseline"]`, 1 English line and one Persian line under the heading `هشدارها`. That project's
preview served exactly one warning, and the ids the page rendered under the Persian heading are the ids the server sent,
translated rather than copied; the four-note plan that exercises all four ids is the Python half, which is where a missing
id would surface first.

**Census.** The branch's own baseline is re-measured here rather than inherited from the pin, because main had gained 7
commits since `890cea69b` and sat at `586d860c7`, carried into SC-33's branch by `b0b72e97f`: `base-census-head.txt` counts
a main export at that branch's base as rows 526, blind 307, `ANCHOR-AGREE` 84, and `final-gates-carried-main.txt` counts
the SC-33 tree at rows 544, blind 314, `ANCHOR-AGREE` 95 — with `AGREE` 111, `GROUP` 24 and `NO-QUOTE` 172 unchanged and
the fix-log at that merge reading 152 rows / 84 blind. The table therefore gains 18 rows, of which 7 are blind and 11 are
cited under a corpus band that proves them. `added-cite-rows.txt` lists the 20 cites that sit on lines this unit added — 11
`ANCHOR-AGREE` and 9 `NOT-IN-CORPUS`, row for row — and the row count moves by less than that because two of those cites
reuse a citation the rewrite left on the same line; the blind ones are the fixtures that copy the service's own sentences,
where a fixture that dropped the citation would be asserting against a string the product never sends. Writing them cost a
finding worth recording: the checker pairs a cite with the band on the cite's own line, so a band wrapped to the next line
is read against the neighbouring sentence, which turned two correct citations into `OTHER-DOC` rows until they were
rewrapped. That rule is now stated where the cites are, and `anchor-phrasing-probe.py` measures it against the shipped
checker instead of asserting it.