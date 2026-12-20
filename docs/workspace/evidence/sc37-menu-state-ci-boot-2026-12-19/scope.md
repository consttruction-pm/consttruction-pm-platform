SC-37 — plan (mined from the banked red witness log, not from a matrix row)

Target file: apps/web/e2e/projects-scenario-menu-state-e2e.mjs (648 lines, the SC-12 witness of
pp.24-25 menu state, contract cubi-scenario-register-menu-state.v1).

Witness that defines the unit: %LOCALAPPDATA%/cubi-gates/sc36-plan/run55-failed.log — Actions run
50413514962 on head f576b5f5a, job "witness (projects-scenario-menu-state-e2e.mjs)", P1 and P2 green,
P3 dead, and then the gate refusing the whole artifact:

  E2E FAILED: PAGE_EVALUATION_FAILED: TypeError: (intermediate value).then is not a function
      (async () => (await fetch("/api/projects")).then((r) => r.json()))()
  VERDICT refused reason=no_evidence_json path=apps/web/e2e/artifacts/projects-scenario-menu-state-e2e
  HINT the harness never reached its report step (or wrote elsewhere); an empty artifact is not a witness.

So this unit fixes a witness, not a product behaviour: every one of the defects below is in the probe, and
the product it probes was answering correctly (P1/P2 passed against the live routes).

Defect list, each measured in the file as it stands on main today (51c077e4e's tree):

1. line 404 (P3) and line 460 (P3's check-in read): `(async () => (await fetch(URL)).then((r) => r.json()))()`.
   The await yields a Response, which has no `.then` -> TypeError, and the page evaluation kills the run.
   Rewrite to the shape the same file already uses at readMenuState (line 184): await the fetch, then
   `{ status: response.status, payload: await response.json() }`.
2. lines 408, 440, 464, 467: URLs built by interpolating a JS variable straight into the quoted path
   (`"/api/projects/${SOURCE}/checkout"`). Works while ids are safe, silent the moment they are not, and
   inconsistent with line 185. Switch to `"/api/projects/" + encodeURIComponent(${JSON.stringify(x)}) + "/…"`,
   the idiom projects-scenario-e2e.mjs uses (and the idiom that cost run 50427903836 its green).
3. line 70 `record()`: `scenarios.push({ id, name, status, at, ...details })` — details wins over status.
   P5 returns `{ status: answer.status, … }` at line 615, so its record reads status 200 instead of "pass".
   ci-witness-verdict.mjs counts `s.status === "pass"` (line 79) and puts every other row in
   `scenarios_not_passing`, so even a fully green browser leg would be refused. Fix at the recorder (put
   `status` after the spread) and rename P5's key to `answerStatus` so the record's own words survive.
4. artifact directory: `outDir = join(artifactsDir, "projects-scenario-menu-state")` while the gate looks in
   `apps/web/e2e/artifacts/<harness base>` = `projects-scenario-menu-state-e2e`. Rename, and mirror what the
   working harness does (outDir "projects-scenario-e2e" for projects-scenario-e2e.mjs).
5. the report (line 292) carries gitHead but no `testedCodeSha`, and no `status`/`passed`/`failed`/`skipped`.
   Adopt projects-scenario-e2e.mjs's shape: `testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead()`
   computed once at module top, and the counters derived from the records at write time (lines 3116-3127),
   plus the harness-error bundle for a death before the report object exists (lines 3162-3184) so an early
   crash reads as a failed witness rather than as no_evidence_json.
6. `mkdirSync(outDir/evidenceDir, {recursive:true})` at lines 41-42 run at module load, so a run that dies
   before it boots anything still leaves two directories behind (and in CI, an empty artifact directory is the
   thing the gate then has to refuse with no_evidence_json). Move the creates to the point of first use.

Deliberately NOT in this unit: the pp.24-25 assertions themselves, and the `limitations` note about the p.25
merge-failure log. Nothing may be relaxed (charter), and the two `copyFileSync` sites into
docs/workspace/evidence/scenario-register-menu-state-2026-12-10 stay as they are: that bundle is cited by
SC-12's ledger row.

Boot separation (owner's instruction): keep every runtime-boot call behind one local function
`bootRuntime()` that wraps `startManagedRuntime()` and the health wait, and keep `shutdown()` next to it, so
that when line 5's PR #2563 lands `apps/web/e2e/witness-boot.mjs` the switch is a single import plus two call
sites, and no scenario body changes.

Verification plan (RAM floor 2.66 GB is never lowered, so no local Chromium leg):
  node --check on the file;
  the file's own assertions are exercised by a CI browser witness dispatched with
    harness=projects-scenario-menu-state-e2e.mjs sha=<head> ref_hint=<branch>
  judged by ci-witness-verdict.mjs --expect=<head>; the accepted record must read gitHead == testedCodeSha.
  If the same head also changes a src/tests path, the python legs and npm run typecheck are re-run as usual.

UPDATE 2026-12-19 08:55Z — line 5's #2563 LANDED on main as part of 1a18a26e1, carried into this branch by
the SC-36 pre-landing merge f437d2b02. `apps/web/e2e/witness-boot.mjs` (82 lines) is now on main, so the
"keep the boot separable" clause is replaced by using it:

  export async function ensurePreview(baseUrl, log)   -> { baseUrl, runtime, stop() }
  export function witnessGateStatus(scenarios)        -> "passed" | "failed" | "no_scenarios"
  export function stampWitnessReport(report, scenarios) -> sets scenarios/status/passed/failed

  * defect 5 and the boot separation collapse into one import: `const boot = await ensurePreview(process.env.CUBI_PREVIEW_URL || "<default>", log)`
    and `await boot.stop()` as the first line of the existing finally. Nothing is booted and nothing is stopped when
    CUBI_PREVIEW_URL names a developer's own preview, which is the behaviour the module documents.
  * defect 3 (record() letting details overwrite status) is fixed at the recorder, and the counters come from
    stampWitnessReport rather than from a hand-maintained tally, because the CI gate counts `status === "pass"` per
    scenario and refuses a report with none.
  * the workflow exports CUBI_TESTED_CODE_SHA, so `testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead()`;
    the accepted record must read gitHead == testedCodeSha.
  * `apps/web/e2e/project-register-v26.mjs` is the migrated example to imitate (import at line 33).
  * the module's own tests are `apps/web/e2e/witness-boot.test.mjs` — do not touch them.











## Evidence index (generated)

<!-- sc37-evidence-index begin (scripts/mk-sc37-index.py) -->

This table is written by `scripts/mk-sc37-index.py`, which reads each record's head out of the
record itself, asks git whether that sha is a commit, and requires the verdict line the writing
instrument printed to be present - so a record that moved, vanished or never finished is a refusal
here rather than a stale line in the index. Re-running the script replaces this block; its
`--selftest` judges planted bundles - a record gone, a verdict line gone, a verdict buried in
prose, a head git does not know, a record pinned to another head, a report no longer passing, two
records for one prefix, a landing record deleted, a landing record whose prover reports a rewritten
blob, a shared input moved under a record by another line's merge from main, and the same input moved
by this unit's own squash - and only the untouched ones may release, plus a placement control that a
second write replaces the block instead of stacking it. The fixture cannot require the record the
run is about to write, so this table's own controls row is demanded by the shipped build only.

| record | what it certifies | head it measured |
| --- | --- | --- |
| `ci-witness-run-50518435077-green.txt` | the shipped witness: runner gate lines, watch transcript, local re-judgement, report and screenshot digests | `733047111` |
| `ci-witness-run-50510744604-green.txt` | the earlier green, annotated SUPERSEDED: the harness it ran predates main's boot contract | `52592d3d9` |
| `artifacts/superseded-run-50510744604/projects-scenario-menu-state-evidence.json` | the first run's report, restored out of git by `scripts/mk-sc37-supersede.py` so a committed digest still resolves to bytes | `52592d3d9` |
| `logs/boot-guard-attribution-733047111.txt` | five boot-guard convictions separated into four of this unit's and one of the sibling harness plus this host's CRLF checkout, each answer re-read off the shipped file | `733047111` |
| `logs/patch-selftest-32ea3ce42.txt` | the patch instrument's planted mutants, the scanner's controls, and the page-evaluation bodies judged identically before and after the edits | `32ea3ce42` |
| `logs/cite-census-32ea3ce42.txt` | the citation census on this head: the harness rows against the pinned ceiling, and the ledger count as the tree holds it | `32ea3ce42` |
| `logs/records-selftest-controls-8e12d3523.txt` | the planted mutants that prove the records instrument's two-state selftest discriminates, driven against copies so the shipped file is never the mutant | `8e12d3523` |
| `logs/ledger-row-32ea3ce42.txt` | the ledger row re-measured in the tree that carries it: census, pairing gate, numstat, blob ids | `32ea3ce42` |
| `logs/ledger-record-selftest-56f1729e7.txt` | the planted rows that keep that re-measurement honest, including a mutant that must actually edit the text | `56f1729e7` |
| `logs/carry-main-a08526431.txt` | current main carried into the branch: the merge-tree prediction, the introduced paths, and the seven files this bundle's instruments read proved byte-identical across the merge | `a08526431` |
| `logs/index-controls-f8e6b2fd8.txt` | this index's mutants driven against copies: a marker test that stops anchoring at a line start, a head column rendered empty, duplicate records resolved alphabetically, and the halves of the rule that separates this unit's moved inputs from another line's merge | `f8e6b2fd8` |
| `logs/pr-body-selftest-56f1729e7.txt` | the PR body regenerated from measurements, with a planted census figure proving the number is read rather than restated | `56f1729e7` |
| `logs/landing-squash-1803d2042.txt` | that the squash really is main's: the merge-tree prediction equals the squash tree, the landed path set equals the gated delta, 0 blobs differ, and the three planted controls (mismatch, rewritten, dropped) were each convicted - written by `scripts/record-sc37-landing.py`, which shells out to the shared SC-35 prover rather than restating it | `1803d2042` |
| `logs/scratch-inventory-344a91cd1.txt` | what is still local-only: the unit's scratch folder walked entry by entry, each file sized, compared with `git show HEAD:` for the committed instrument of the same name, and matched to the committed records that cite it - written by `scripts/mk-sc37-scratch-list.py`, which measures the folder rather than recalling it | `344a91cd1` |
| `logs/run-50518435077-gates.txt` | the runner's own gate lines for the shipped witness | `(Actions run 50518435077)` |
| `logs/harness-50518435077.log` | the harness output inside that run: five scenarios, the report status line | `(Actions run 50518435077)` |
| `logs/preview-server-50518435077.log` | the preview server output inside that run, including the health calls the harness made | `(Actions run 50518435077)` |

Heads off main's chain: 12 records are pinned to commits on the gated branch `e8241267e` (landed as `1803d2042`), which
this bundle's landing record prove arrived in main byte-for-byte (the squash tree equals
the merge-tree prediction, the landed set equals the branch delta, 0 blobs differ). Squash-
merging leaves those commits unreachable from HEAD, so ancestry alone would convict them for
the shape of the merge; each still had to pass the moved-input test against the tree being
indexed. Without a landing record covering its branch this table refuses the row instead - the
exemption is earned by the proof, and `--selftest` plants its removal and its rewrite.

Moved by someone else's merge, and said so: 4 records in this table read a file that
changed after the head they are pinned to, and git answers that the commit which moved it came
from main rather than from this unit's branch or its landing squash:
  - `ci-witness-run-50518435077-green.txt` read `witness-boot.mjs`, moved by `efb10a8c8` (test(e2e): CB-52 attribute deliberate refusals so a witness walk can be ga).
  - `boot-guard-attribution-733047111.txt` read `witness-boot.mjs`, moved by `efb10a8c8` (test(e2e): CB-52 attribute deliberate refusals so a witness walk can be ga).
  - `patch-selftest-32ea3ce42.txt` read `witness-boot.mjs`, moved by `efb10a8c8` (test(e2e): CB-52 attribute deliberate refusals so a witness walk can be ga).
  - `carry-main-a08526431.txt` read `witness-boot.mjs`, moved by `efb10a8c8` (test(e2e): CB-52 attribute deliberate refusals so a witness walk can be ga).
The transcripts still describe the trees they measured, which is the claim a record makes; the
shared file moved under them afterwards, through another line's work, and re-witnessing that
combination is that line's obligation, not evidence that this unit's proof expired. A move this
unit made under its own transcript is the other case, and `--selftest` plants both: the
unit-side move refuses the row, the main-side move releases it with the commit named here.

Screenshots are not committed, following SC-36's row: the five PNGs stay in each run's artifact,
and both witness records digest them. They came back byte-identical between the two runs, which is
the reproducibility the deterministic fixture is meant to give.
<!-- sc37-evidence-index end -->
