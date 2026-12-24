# HS-016 - the register's run citations get read back, by an instrument that can fail

Line 3 / Help-and-coverage audit. Unit HS-016 gives the witness register the one thing it never had: a reader that
re-asks GitHub about the runs its own rows name. `docs/qa/tools/v26-help-parity-audit/register-run-claims.mjs` resolves
every `run <digits>` citation, refuses a row that rests on a run that did not end green unless the row says why, checks
the retained-artifact exception against `git` rather than against prose, and proves each of its nine claims on a planted
falsification. `tests/test_register_run_claim_gate.py` runs all of it offline against a captured map, so the ratchet
travels with the tree instead of with the machine that last read the API.

Parent head is `main` at the time of the dispatch in §4; the census was taken before anything in this unit was written.

## 1. Why this unit exists

The register is the line's attestation surface: 136 rows, each carrying a scenario count and the evidence that count
came from. Nothing in the tree had ever asked the second half of the question.
`scenario-register-row-sync.mjs` scores an artifact it is handed; `ci-witness-verdict.mjs` reads the artifact's own
pin. Neither resolves a run id. So a row could book a run that ended `failure`, and a row could book a run whose
harness had since been edited, and both stayed green in every leg - which is exactly how row 113's green leg was lost
without anything saying so (HS-014b, same line, one commit earlier in the queue).

## 2. What was measured, before anything was written

The 2026-12-23 read-only census (`non-green-run-claims.md`, 134 rows / 131 raw matches / 95 distinct runs) was
re-taken today against the live API through the tool's own `--fetch`, because the register moved since:
**136 rows, 112 citations, 106 distinct runs - 96 `success`, 8 `failure`, 2 `cancelled`, 0 unreadable.** The counts
differ from December-23's because rows were booked in between and because this reader takes one primary run per row
plus the distinct ids its note cites, instead of every raw match. Six rows refuse:

| row | cited run | run conclusion | why the census refuses |
| --- | --- | --- | --- |
| `chart-box-v26` | [50447520244](https://github.com/consttruction-pm/consttruction-pm-platform/actions/runs/50447520244) | failure | booked `verified-ci-witness` on it, with a note claiming byte-identity to the witnessed harness |
| `reports-cascade-v26` | same | failure | same |
| `resource-explorer-v26` | same | failure | same |
| `summarize-v26` | same | failure | same |
| `tools005-summary-periods-v26` | same | failure | same |
| `external-applications-v26` | [51328485595](https://github.com/consttruction-pm/consttruction-pm-platform/actions/runs/51328485595) | failure | CI's red line-5 leg, scenario 02 `403 EXTERNAL_APPLICATION_PRIVILEGE_DENIED` - the row HS-014b (#2788) re-books |

The five harvest rows are the interesting ones, because their exception was real when HS-002 wrote it and stopped being
real afterwards. Run 50447520244 tested `0051a8f64`; `git diff --numstat 0051a8f64..HEAD` on each named harness says:

| harness | added | removed | the commit between |
| --- | --- | --- | --- |
| `apps/web/e2e/chart-box-v26.mjs` | 25 | 7 | `1a18a26e1` (CB-50, #2563) |
| `apps/web/e2e/reports-cascade-v26.mjs` | 18 | 3 | `1a18a26e1` |
| `apps/web/e2e/resource-explorer-v26.mjs` | 27 | 12 | `1a18a26e1` |
| `apps/web/e2e/summarize-v26.mjs` | 25 | 7 | `1a18a26e1` |
| `apps/web/e2e/tools005-summary-periods-v26.mjs` | 32 | 9 | `1a18a26e1` |

CB-50 edited all five harnesses - it gave them the shared witness boot - so the files the register certifies are not
the files that ship, and never were at the moment HS-002 booked them (the note's own sentence names `1a18a26e1` as the
landing commit). The row numbers came from an artifact GitHub retained; the thing they describe is gone. That is a
stale attestation, not a fabricated one, and it is fixed by re-witnessing, not by editing a note.

Rows the census also named, which are **not** refusals, and why the tool says so in its own output:
`print-letters-v26` rests on run [51281458996](https://github.com/consttruction-pm/consttruction-pm-platform/actions/runs/51281458996)
(failure) and is booked `PARTIAL` with the red reason - HS-012 booked that leg through `--allow-red`, which is the
register's honest vocabulary for a witness that was red. Six further rows (`gantt-bar-styles-v26`,
`gantt-bar-endpoint-patterns-v26`, `launcher-reference-project`, `workspace-theme-contrast-v26`,
`security-profile-write-v26`, `gantt-pan-zoom-v26`) cite a red or cancelled run *in their history* while their primary
`evidence_source` run is green; a note that records a failure nobody is hiding is not a defect.

## 3. The instrument

`node docs/qa/tools/v26-help-parity-audit/register-run-claims.mjs`

| mode | what it does | needs |
| --- | --- | --- |
| `--check` | judges the register against a captured run map; prints the counts and the refusing rows; exit 1 on any refusal | none (offline, deterministic) |
| `--fetch <path>` | writes that map from `GET /repos/{owner}/{repo}/actions/runs/{id}` | `GITHUB_TOKEN`/`GH_TOKEN`, or `gh` |
| `--control` | plants one falsification per claim, plus one honest row the exception must save; exit 1 if a claim cannot fail | `git` (it builds a scratch repository) |

Nine claims: `ci-claim-unrunned`, `primary-run-missing`, `cited-run-missing`, `primary-run-not-green`,
`red-run-undisclosed`, `harness-drifted-from-cited-head`, `harvest-claim-unreadable`, `partial-reason-missing`,
`verified-with-failures`. Three rules are deliberate and are recorded here because each one could have been written
stricter:

- A row that cites no run at all is not a problem. 47 rows were booked before the witness leg existed and their
  `evidence_source` says so (`isolated-log`, `spec re-run (isolated runtime)`, `artifact-json`, an evidence directory).
  The gate judges the claims a row makes; it does not retroactively demand CI for history that never claimed CI.
  That is also why the tool refuses to invent a citation: it never writes the register.
- A red primary run is accepted when the row is `PARTIAL` (the red is the finding) or when the row's note names that
  run id, states the retained-artifact harvest, and that claim survives `git diff <run head> -- <harness>`. The last
  clause is the point of the unit: HS-002's byte-identity sentence becomes a check instead of a sentence.
- A clone that cannot see the cited commit (`shallow`, which is `actions/checkout`'s default) reports
  `harvest-claim-unreadable` rather than accusing the register of a drift it has no evidence for.
  `CUBI_GATE_REQUIRE_HISTORY=1` makes the environment answer into a refusal, so a full clone is still judged hard.

The tool resolves its own checkout from its path (`HERE`, four levels up) and takes `CUBI_REGISTER_TSV`/`--register`
for anything else, which is the rule HS-015 pinned in `tests/test_qa_tools_host_paths.py`.

## 4. What the census changed, and the re-witness

- Four of the five stale rows are re-booked off fresh line-5 legs dispatched on `main` for the tested head
  `78de3204c1dd6ee749e9811f065a89dd4aea2b9d`: runs
  [51478936808](https://github.com/consttruction-pm/consttruction-pm-platform/actions/runs/51478936808)
  (`chart-box-v26`, 9/9), [51482337019](https://github.com/consttruction-pm/consttruction-pm-platform/actions/runs/51482337019)
  (`reports-cascade-v26`, 7/7), [51482753058](https://github.com/consttruction-pm/consttruction-pm-platform/actions/runs/51482753058)
  (`resource-explorer-v26`, 9/9) and [51483382536](https://github.com/consttruction-pm/consttruction-pm-platform/actions/runs/51483382536)
  (`summarize-v26`, 8/8). Each row is rewritten by `scenario-register-row-sync.mjs --only=<spec>` from its own artifact,
  never by hand, so the numbers, the head pin and the run id travel together. The re-dispatch cost two lessons worth
  recording: the `harness` input is interpolated verbatim as `apps/web/e2e/${harness}`, so it must carry the `.mjs`
  suffix - runs 51481273055, 51481486213, 51481639879 and 51481749305 all died at the plan step with
  `HARNESS_NOT_ON_TARGET` for exactly that reason - and dispatching five legs together leaves three `cancelled`,
  because GitHub keeps only the newest queued run in a concurrency group even with `cancel-in-progress: false`
  (51478952403, 51478961278, 51478978016). One leg at a time is the only way this lane serialises.
- `tools005-summary-periods-v26` does not come back green, and it is not a flake: runs
  [51478989663](https://github.com/consttruction-pm/consttruction-pm-platform/actions/runs/51478989663) and
  [51484082146](https://github.com/consttruction-pm/consttruction-pm-platform/actions/runs/51484082146) fail the same
  way at S2, so the row is booked `PARTIAL` through `--allow-red` rather than `VERIFIED`. Its scenario cell moves from
  `8+0-8` to `1+2-3` because the abort truncates the run at S2 plus the teardown entry: the leg attests three records,
  and a register that kept eight would be attesting a witness nobody has. F-TOOLS005-SAVE-SILENT-BAIL in §5 says what
  the red is; the row's `root_cause` is labelled `needs-review:options-save-click-sends-no-request` because the tool
  preserves that column and the old value (`verified-ci-witness`) would have contradicted the new status.
- `external-applications-v26` is not touched here. #2788 landed as `a42cf01de` and its follow-up PR books row 42 from
  line-5 run 51476436092 (`d49f7179f`, 11/11); this branch is rebased onto whatever main holds before its census test
  is expected to pass, and the two units never edit the same row in parallel.
- `tests/test_register_run_claim_gate.py` carries five tests: the control mode must flip all nine claims; the captured
  map must cover every id the register cites; the register as landed must pass `--check`; HS-002's original
  `chart-box-v26` booking, replayed as a fixture row against its own stale one-run map, must refuse again (the drift
  claim, or the unreadable claim on a shallow clone - the test reads which one the environment earns); and stripping
  the run id from a booked `PARTIAL` row's note must not matter while it stays `PARTIAL` and must refuse the moment it
  is called `VERIFIED`. That ratchet carries its own map on purpose: re-witnessing the row removes `50447520244` from
  the ids the landed register cites, and `--fetch` builds the map from exactly those ids.

The census as it lands, in `census-after-rebooking.txt` (`.json` beside it): **136 rows, 119 citations, 113 distinct
runs, 47 rows cite no run, 0 cited runs absent from the map, 9 claims, 0 rows refusing.** The map carries those 113 runs
plus `captured_at`; it was re-fetched after this branch rebased onto `376c31abf`, because #2790's leg
[51476436092](https://github.com/consttruction-pm/consttruction-pm-platform/actions/runs/51476436092) is now a citation
the register makes and the old map did not know - which is `primary-run-missing` refusing a row that was booked honestly,
and the one case this unit's own ratchet caught on itself. Two rows stay in the disclosed class the census prints without
refusing: `tools005-summary-periods-v26` and `print-letters-v26`, both `PARTIAL` on a red run they name.

## 5. What stays open, by name

- **F-TOOLS005-SAVE-SILENT-BAIL** - the re-witness found a red the register could not see while it rested on a
  harvested artifact. `tools005-summary-periods-v26` S2 clicks the Options tab's Save and the browser never issues a
  write: `preview-server.log` on both red legs carries only `GET /api/projects/preview-rps-01/administration/preferences`
  lines around the click, the tab's own `Revision` stays 0, and no `[data-admin-notice]` appears, so the harness times
  out in `waitFor` instead of reporting a refused save. `apps/web/src/workspace-administration.ts:9217`
  (`if (state.busy) return;`) and `:9389` (`if (!state.preferences) return;`, inside the submit branch) are the two
  silent returns that fit the evidence; which one fires is a unit of its own, so the row is booked `PARTIAL` naming both
  run ids rather than guessed at here.
- **F-REGISTER-SNAPSHOT-AGE** - `--check` judges the register against a captured map, and a map is only as current as
  the last `--fetch`. Nothing refuses a month-old map today: GitHub can delete a run, or a green leg can be re-run red -
  tools005 is that case, measured twice on 2026-12-24 - and the offline census would not notice. Closes by re-running
  `--fetch` in a scheduled leg and refusing on a map whose
  `captured_at` is older than that leg's own interval - which needs a schedule nobody has booked for line 3 yet, so the
  field is recorded in the file and no age gate pretends to exist before it does.
- **F-CITATION-COVERAGE** - 47 rows attest themselves with a local log or an evidence directory and cite no Actions
  run. `docs/workspace/evidence/**` is not verified to still exist by this gate; only `print-letters-v26`-style CI
  claims are. Closes by walking those `evidence_source` values against the tree in a mode that has nothing to do with
  the API, which is the next unit's job rather than a claim made here.
