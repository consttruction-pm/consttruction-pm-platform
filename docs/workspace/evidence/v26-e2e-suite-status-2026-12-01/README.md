# V26 E2E suite status - raw LOCAL_RUNTIME logs (2026-12-01)

Stage 1 of the #2214 continuation directive. Companion document:
`docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.md` (per-script status, attribution and triage),
machine-readable copy `docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv`.

## Environment

| item | value |
| --- | --- |
| Evidence label | **LOCAL_RUNTIME** - not `OFFICIAL_PREVIEW`, and must not be cited as Preview verification |
| Code under test | `c7d356ee0a2d6d6ff6232a145c11da17a0a71d02` (`origin/main` at audit time) |
| Runtime | `py -3 -m construction_pm.preview --web-root apps/web --reset`, one fresh SQLite database and one own port **per spec** |
| Browser | headless Chrome over CDP, 1440x900 (1366x768 where the spec pins it), one browser job at a time |
| Runner | `docs/qa/tools/v26-help-parity-audit/run-isolated.sh` - serialized, resumable, `kill -0` bail-out when the server dies, `tail -3` of the server log recorded as the `detail` column |
| Spec count | 73 (`*-v26.mjs` + `activities-v26-scenarios.mjs`) |

## Contents

* `summary-isolated.tsv` - one line per spec: `spec / status / exit / seconds / detail`. 62 specs
  produced a record in the final pass; the rest were carried over from the earlier isolated rounds,
  whose per-spec logs are in `logs/`.
* `logs/<spec>.log` - the spec's own stdout: `[NN] <scenario title>` followed by
  `  PASS|FAIL|SKIP NN. <title>`, plus the captured `ASSERTION_FAILED` text, screenshot lines and the
  evidence directory it wrote.
* `logs/<spec>.server.log` is deliberately **not** committed (67 files, 1.6 MB of runtime chatter);
  its last three lines are already preserved in the `detail` column of the summary.
* Screenshots produced by these runs are not committed either: they are reproducible from the runner
  above, and 75 MB of PNGs adds nothing that the assertion text does not already state.

## Reading limits

* A `PASS` here means the spec's assertions held against the product at `c7d356e` on a fresh database.
  It is not a Help-parity verdict and not a Preview verdict.
* Batch-run numbers (`e2e-run/`) are excluded from every status in the companion document: the batch
  runner shares one database, so count-based assertions inherit rows written by earlier specs against
  a 14-activity seed.
* Two specs are `BLOCKED` because the harness, not the product, stopped them: `toolbars-v26` printed
  `PASS 6 toolbar cells at c7d356ee...` and then failed to exit (killed at 162 s), and
  `activity-baseline-v26` waits on a project row its own precondition never opens.
