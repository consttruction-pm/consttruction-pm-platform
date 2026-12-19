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
