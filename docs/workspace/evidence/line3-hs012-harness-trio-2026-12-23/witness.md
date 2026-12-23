# HS-012 - three harnesses become CI witnesses, and the first judged runs read a stale assertion and two instrument defects

Line 3 · witness governance's tail · 2026-12-23. Branch `feat/line3-hs012-harness-boot`, cut from `02d48e2e1`
(#2760), witnessed on `9c3cbb2ed`. Successor to `line3-hs011-cb15-witness-boot-2026-12-23/`, whose own closing
paragraph left `publish-layouts-v26` pinned; this unit spends that name and two of its neighbours.

## What the three files were

`portfolio-v26`, `print-letters-v26` and `publish-layouts-v26` sat in both census pins at once. Each resolved its
target as `process.env.CUBI_PREVIEW_URL || "http://127.0.0.1:4216"`, so a CI dispatch launched Chrome, polled
`/preview/health` against a port nobody had opened and died before scenario one - the shape
`tests/test_witness_ci_boot_contract.py` is written around, and the recorded cause in the pin comment
(`Error: PREVIEW_DID_NOT_START: fetch failed`). None of the three called `stampWitnessReport`, so even a green local
walk serialised an artifact the verdict step refuses with `[status_absent]`: `portfolio-v26` and `print-letters-v26`
had no `finally` at all and stopped Chrome on two paths, and `publish-layouts-v26` had a `finally` but released
*after* it wrote.

## The conversion, and what the census measures

HS-011's five lines: import the shared boot, `let baseUrl = process.env.CUBI_PREVIEW_URL || ""` with
`let witness = null`, `witness = await ensurePreview(baseUrl, log)` before the first request that needs the runtime,
`baseUrl = witness.baseUrl`, and one teardown that cleans up, releases, stamps and only then writes. The two
no-`finally` files had their tails folded into a single `finally`; `publish-layouts-v26` kept its mid-walk
`writeReport()` - the harness logs progress from inside the walk - and gained the stamped serialisation after the
release, so the last write is the verdict-bearing one. Each also gained HS-007's crash record (a fatal raised
outside the scored legs is recorded unless a leg already failed) and a module-level release for the paths that never
reach the teardown.

Re-measured on the converted head: the census walks 136 `*-v26.mjs` files, 111 import `./witness-boot.mjs`, 22 call
`startManagedRuntime`, 6 do neither - so `UNBOOTABLE_BASELINE` goes from nine names to six, and the trio also leaves
`UNREGISTERED_BASELINE`, with rows scored from their CI artifacts. The trio joins `CI_CERTIFIABLE`, where
`violations()` measures empty for all three. `test_hs012_trio_boots_before_the_health_check_and_stamps_before_the_bytes`
asserts the shape (boot before `launchChrome` and before the health check, release before stamp, stamp before bytes,
exactly one `chrome.stop()` site, the fatal reaching the scored list, a module-level release), and
`test_hs012_orders_break_on_the_mutations_they_describe` moves the release and the stamp lines so neither index
comparison can be vacuous. Both tests were run against the pre-conversion `portfolio-v26` as a control: 2 fail;
against the converted file they pass. `node e2e/witness-boot.test.mjs` is 12/12 and does not need a seventh
`LATE_RELEASE` name, because these three release before they serialise.

## What the first judged runs read

| harness | CI run | scenarios | verdict |
| --- | --- | --- | --- |
| `portfolio-v26` | 51280613521 | 8+0-8 (`S1`-`S8`) | `VERIFIED`, `status=passed`, 0 exceptions / 0 console errors / 0 API failures |
| `publish-layouts-v26` | 51280648445 | 10+0-10 (`S1`-`S8`, plus `S3b`, `S4b`) | `VERIFIED`, same clean counters |
| `print-letters-v26` | 51281458996 | 2+1-3 | `PARTIAL`: `S3` fails on `a scaling control exists: 1 hit(s)` |

Every artifact carries `gitHead == testedCodeSha == 9c3cbb2ed`, so each row traces to the commit CI actually booted.
The local walk on the same tree said the same thing before CI did - 8/0, 10/0, and the identical `S3` message - which
is the point of converting rather than re-authoring: the harness is the instrument, and only CI makes its output
scoreable.

`print-letters-v26`'s red is a stale harness, not a product defect, and the evidence is its own archive. On
`edcd33637` (2026-12-11, `docs/workspace/evidence/line5-print-letters-v26-2026-12-11/print-letters-v26.json`) `S3`
passed with `controlCount: 18`, `notOffered: {scaling: 0, header: 0, footer: 0, options: 0, printer: 0}`, `tabs: []`.
The dialog it audits has since grown what Help `:2758-2765` and `:33748-33753` promise: a Scaling fieldset with a
radiogroup (`workspace-dialogs.ts:4063-4064`, three modes at `workspace-page-setup.ts:78`, radios at
`workspace-dialogs.ts:4048`), header and footer band offsets among the six margin fields (`:4097`, `:4101`), and five
tab buttons (`:4134`, `PAGE_SETUP_TABS` at `workspace-page-setup.ts:511`) - landed by CB-29 (`eaa91b13d`), CB-30
(`f03b9526e`) and CB-31 (`b5d7692d8`). CB-42 measured exactly that drift and corrected the *register row*
(`docs/workspace/evidence/cb42-print-letters-drift-2026-12-17/summary.md`, DRIFT-COUNT 4/5, survivor: the printer
chooser), leaving `S3` asserting the pre-CB-29 reading. The reason nobody noticed is this unit's own defect: the
harness could not run in CI, so nothing re-measured it. Rewriting another unit's scenario assertions is CB-42's
harness-side half, not this unit's, so the row is scored `PARTIAL` with the reason stated in its own note column and
`root_cause=test-side:stale-assertion-booked-cb42`.

## Two defects in the scoring instrument, found by its own control

Scoring the red row broke the register, and the census caught it: `first_failure` quoted the scenario's stack trace
through `slice(0, 140)`, newlines included, so the row spilled onto a second physical line and
`test_harness_register_census_matches_its_pinned_baseline` read `    at assert (file:///home/runner/...` as a phantom
harness. `scenario-register-row-sync.mjs` now flattens every cell it writes through a `singleLine()` helper
(truncate, then flatten - the other order keeps a newline that falls inside the 140 characters).

That fix was found by adding a falsification for it, and the falsification found a second one. `CONTROL
rescoring_echo` - the seventh, which requires a re-score to be byte-identical rather than to push its own sentence
into the history slot - reported `caught=true` over a green artifact and `caught=false` over a red one: `buildRow`
compared the history slot against the bare claim while the cell it writes is `claim + redNote + previously`, so a
second pass over any red row displaced the claim it was supposed to preserve. The comparison now uses the sentence
the row actually writes, and the control passes 8/8 over both a green and a red artifact. One label also changed:
`--allow-red` wrote `owner-accepted reason:`, naming a conversation that did not happen - line 3 decides what Help
does not decide and documents the conservative path, it does not escalate - so the cell now reads
`acceptance stated by the scoring unit:`. Only this unit's row used that string, so no older claim moved.

## The dispatch contract, extended by one measured fact

The workflow is line 5's file; this unit dispatched it and did not edit it. HS-011's two rules held (the `harness`
input needs its `.mjs` extension, and it takes exactly one name per dispatch). The new fact is that three
dispatches on one ref do not run side by side: `concurrency.group: line5-browser-witness-${{ github.ref }}` with
`cancel-in-progress: false` queued them and the middle one (51280627116) ended `cancelled` before any job started,
retaining no artifact. One dispatch per ref at a time is the shape that actually produces an artifact, and it is
recorded in the census comment so the next unit does not spend two runs to learn it.

## Register, and what stays open

The three rows were authored as `0+0-0` / `pending:` and rewritten by
`node docs/qa/tools/v26-help-parity-audit/scenario-register-row-sync.mjs --apply` reading the downloaded artifacts,
one `--only=<harness>` pass per run. `portfolio-v26` `VERIFIED 8+0-8`, `publish-layouts-v26` `VERIFIED 10+0-10`,
`print-letters-v26` `PARTIAL 2+1-3`; `tests/test_e2e_harness_register_census.py` and
`tests/test_witness_ci_boot_contract.py` are 31/31 on this head. The branch was then rebased onto `71021ac1c`
(#2764's squash), which rewrites the commit ids but not the witnessed bytes: on the rebased head `portfolio-v26.mjs`
is still blob `23d7e83808eb15c7f0a97e3e4ce1761c8fbe1efe`, `print-letters-v26.mjs` still
`486cd663b17c20fff73f4ffb0ffb8a3c2be33efc` and `publish-layouts-v26.mjs` still
`5214f8ee49c80a012af59921e8273349287f1585` - the three files exactly as the artifacts carry them - so no row was
re-scored after the rebase.

Still pinned, still honest: `remote-exchange-v26` writes its report twice from module scope and its teardown is a
module-level catch rather than a `finally`, so it needs this conversion plus a decision about the mid-walk copy -
the next unit in this lane; `account-password-v26` needs `CONSTRUCTION_PM_POSTGRES_DSN`; `activity-udf-values-v26`,
`external-applications-v26` and `formula-columns-v26` keep their localhost defaults; `schedule-population-v26` is
line 2's report directory and `comparisons-window-v26` writes outside the judged one. `edit-replace-v26` and
`page-setup-v26` stay registered-but-refused for the reasons booked in HS-006. Outside this lane, ADM-005 still
needs its Chromium leg (double-clicking a stored notebook row and right-clicking a marked edit field), which belongs
on a harness that boots on `witness-boot.mjs` so the artifact is verdict-readable - and `print-letters-v26` is now
such a harness, so that leg has a home.
