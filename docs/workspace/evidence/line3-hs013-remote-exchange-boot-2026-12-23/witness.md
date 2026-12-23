# HS-013 - `remote-exchange-v26` becomes a CI witness, and its own walk catches a second way to overwrite committed evidence

UTIL-002c's harness was the last name both older pins agreed was next. HS-012 left it as
`not dispatched, because it writes its report twice from module scope and its teardown is a module-level catch
rather than a finally` and asked for `a decision about the mid-walk copy`. This unit makes that decision, converts
the file, witnesses it on CI, and scores the row from the artifact rather than from a typed claim. It also found
that the instrument which writes rows has been exiting non-zero on a passing control run since HS-012 landed.

## What the file was

`apps/web/e2e/remote-exchange-v26.mjs` opened with `const baseUrl = process.env.CUBI_PREVIEW_URL ||
"http://127.0.0.1:4377";` and never imported `./witness-boot.mjs`, so with no preview attached it walked a localhost
port that nothing owned. It stamped nothing: the archived artifact at
`docs/workspace/evidence/util-002c-remote-exchange-2026-12-11/remote-exchange-v26.json` has `passed: 9`,
`failed: 0` and no `status` field at all, which is why `ci-witness-verdict.mjs` had no verdict to read and the row
could not be scored from it. On top of the two defects HS-011 and HS-012 had already catalogued it carried a third
they did not: `main()` has no `try`, so its release calls (`harness.page?.cdp?.close()`, `harness.chrome?.cdp?.close()`,
`await chrome.stop()`) sit on the success tail, and the only failure path is a module-level `main().catch(...)` that
writes the JSON before anything releases the runtime. A throw mid-walk therefore produced an artifact and left a
Chrome plus a preview port behind.

The archived directory is also the reason the walk exists: 9 scenarios green on `1f5ce666c` with 120 exchange calls
(200x49, 201x5, 204x1, 400x2, 403x3), 18 frames over 16 distinct, and `run11-failed-report.json` beside it recording
the red cascade S7 -> S8/S9 that an `aria-busy` lease caused. Those numbers are the fingerprint this unit compares
against.

## The conversion

Six edits, plus a seventh for the frames. `witness-boot.mjs` is imported; `baseUrl` becomes the empty-string default
the corpus guard spells, and `witness = await ensurePreview(baseUrl, log)` runs before the `/preview/health` poll,
with `baseUrl = witness.baseUrl`, `report.url = baseUrl` and `report.previewBooted = witness.runtime ? "managed" :
"attached"`. The success-tail release calls were deleted. In their place one `witnessRun()` wrapper holds main: its
`catch` is HS-007's crash record (`report.error`, `report.fatal`, `report.abortedAt`, and a `fatal` scenario when the
throw landed outside any recorded leg) and its `finally` releases, stops the witness, calls
`stampWitnessReport(report, scenarios)`, then writes the bytes - stamp before bytes, so an aborted walk still ships a
verdict-readable artifact.

The wrapper is a deliberate choice over re-indenting roughly 640 walked lines. The shape the guard inspects - release
then stamp then write inside one `} finally {`, no `process.exit(` before the stop, stamp within the window after the
brace - is satisfied identically either way, and a wrapper keeps the diff reviewable by a reader who has to check that
nothing else about the walk moved. Before touching a branch the shape was validated against the real corpus guard on a
throwaway copy of the tree (`node e2e/witness-boot.test.mjs`, 12/12), because `LATE_RELEASE` is pinned to six names and
a seventh turns that guard red: the wrapper's release is inside the `finally`, so the name never enters the list.

## Two leaks, not one

The first local walk ran with `CI=true` and still rewrote ten tracked PNGs under
`docs/workspace/evidence/util-002c-remote-exchange-2026-12-11/`. Gating `writeReports()` had kept the JSON out of the
dated directory and left the frames behind, because `capture()` copies every frame into that directory beside its
artifact copy:

```js
  if (writesCommittedEvidence) {
    try {
      writeFileSync(join(evidenceDir, `${name}.png`), bytes);
    } catch { /* the browser copy is still the artifact */ }
  }
```

`writesCommittedEvidence` is `process.env.CI !== "true" && process.env.CI !== "1"`, and it now guards the
`mkdirSync(evidenceDir, ...)`, both writers, and the early return at the head of `writeReports()`' committed copy -
four occurrences, which the census pins as a count so a fifth writer cannot appear unexamined. A CI witness job runs
inside a checkout where those files are tracked, and the directory belongs to the run its name dates: overwriting it
would replace 2026-12-11's evidence with today's walk while leaving the row that cites it pointing at the older date.
The ten PNGs were restored with `git checkout --` and the row was authored after the gate, so no archived evidence
moved.

## What the census measures now

`remote-exchange-v26` left `UNBOOTABLE_BASELINE` (6 -> 5) and `UNREGISTERED_BASELINE` (6 -> 5) and entered
`CI_CERTIFIABLE` in `tests/test_witness_ci_boot_contract.py` and `HARNESS` in the row-sync instrument. Re-measured on
the rebased head (`4ad3dc99a` plus line 2's #2763, which added a harness that already imports the shared
boot), the census walks 137 `*-v26.mjs` files, 113 of them importing `./witness-boot.mjs`, 22 calling
`startManagedRuntime`, and 5 doing neither - those five stay pinned. Two behavioural tests cover the conversion: the
order (boot before the health call, release before stamp before bytes, one `chrome.stop()` site, `report.url` bound to
the resolved base) and its mutation proofs (moving the release line, moving the stamp line, and re-adding the
success-tail stop the unit deleted - the last one also checked against `unbootable()` so the mutation fails for the
reason the claim states and not incidentally).

## Local red, CI green, and what that actually measured

The first walk on this Windows host scored 6/9: S7 (`admin project open`) hit `WAIT_TIMEOUT`, and S8/S9 followed it
into the same lease cascade run 11 recorded. CI on the converted bytes scored 9/0. Rather than assume either reading,
the walk was repeated locally on a quiet host: 9/9, `witness: no CUBI_PREVIEW_URL, booting a managed preview on a free
port with its own temp database`, ready at `http://127.0.0.1:51600`, `SCENARIOS 9 passed, 0 failed of 9 - exchange
calls 120 - frames 18/16 distinct`, with `gitHead` and `testedCodeSha` both `f559b451a`. That is the same call and
frame fingerprint as the archived green run and as CI, so the red measured a loaded machine, not the conversion, and
the conservative path - book the CI witness, leave every other unit's assertions alone - is the one taken. No
scenario assertion in any harness was edited by this unit.

## Scoring the row, and the instrument defect its own control exposed

Line 5's `line5-browser-witness.yml` was dispatched, not modified (`harness=remote-exchange-v26.mjs`,
`sha=f559b451a1c47ba93546b1cc8958e3cbd50b1531`, one harness per dispatch, one dispatch per ref). Run **51289530764**
retained the artifact; `ci-witness-verdict.mjs` read `VERDICT ok artifacts=1 red=0 expect=f559b451a` - pointed at
`.../apps/web/e2e/artifacts/remote-exchange-v26`, since its `candidates()` lists files rather than walking the download
root, which is the same reason the workflow passes the inner directory. The row was then rewritten by
`scenario-register-row-sync.mjs --apply` over the same download, and `root_cause` set to `verified-ci-witness`:

`remote-exchange-v26 | VERIFIED | 9 | 0 | 9+0-9 | github-actions run 51289530764 (line5-browser-witness) | 9/9 | 9/9
| verified-ci-witness | New harness witnessed in CI on f559b451a: 9 scenarios, 9 pass / 0 fail
(2026-12-23T08:45:42.381Z); ids S1..S8,+1.` - 134 data rows on the rebased tree (line 2's #2763 added one of its own), all 11 columns wide.

The control pass over that same artifact is what found the defect. It printed
`CONTROL PASS: all 8 planted falsifications were refused` and exited **1**, because HS-012 added the eighth
falsification, moved the sentence to `mutants.length + 4`, and left the exit on `mutants.length + 3`. Any lane that
trusts a status - which is the only sane thing for a gate to trust - would have aborted on a control that passed, and
the scoring step had to be changed to look at a stdout line and ignore its return code, which is exactly the inversion
this register exists to prevent. The fix removes the duplicated constant instead of re-syncing it: every
falsification reports through one `control(tag, ok, extra)` helper that owns `planted`, and the closing sentence and
the exit both read it, with a floor of eight so a control that loses a falsification fails rather than passing on
seven of seven. `tests/test_e2e_harness_register_census.py` pins this behaviourally, over a fixture artifact it builds
itself (control mode exits before any code path that touches the register, so its `--run` is an argument shape and not
a claim about an Actions run), and proves both halves by mutation: an exit one below its sentence, and a lost
falsification. Both end non-zero, and both must close with `CONTROL FAIL`.

## Guards on this head, and what stays open

`tests/test_e2e_harness_register_census.py` plus `tests/test_witness_ci_boot_contract.py`: 35 passed (29 + 4 before
this unit's two additions). `apps/web/e2e/witness-boot.test.mjs`: 12 tests, 12 pass, 0 fail. Control mode over the CI
artifact: 8 of 8 refused, exit 0. `git status` on the walked tree shows only the five intended files; the dated
evidence directory is untouched.

Still pinned, still honest: `account-password-v26` needs `CONSTRUCTION_PM_POSTGRES_DSN`; `activity-udf-values-v26`,
`external-applications-v26` and `formula-columns-v26` carry the same localhost default *and* the same
`copyFileSync(join(artifactsDir, file), join(evidenceDir, ...))` tracked-evidence hazard this unit just closed for
frames, so each conversion has to gate both writers; `schedule-population-v26` is line 2's report directory and
`comparisons-window-v26` writes outside the judged one; `edit-replace-v26` and `page-setup-v26` stay
registered-but-refused for the reasons booked in HS-006. Outside this lane: ADM-005's Chromium leg now has a home on
`print-letters-v26`, and CB-42's harness-side half (the stale `S3` assertion on that file) is still owed by whoever
re-witnesses it.
