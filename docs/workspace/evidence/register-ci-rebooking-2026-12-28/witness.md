# register CI re-booking - three phrase-only rows re-sourced from one dispatched witness run

Branch `line2/register-ci-rebooking-2026-12-28`, whose tip is the witnessed head `1b8ba9c89` with nothing committed
             over it - the same commit origin/main resolved to when GitHub received the dispatch, per the run record
             in `measured-facts.txt`. So the three certificates stand on the bytes this branch starts from. No product
             byte moves in this unit, and the distance between the witnessed commit and main's head where this file is
             written (`998a6efe1`, 6 paths: apps/web/e2e/ram-instrument.test.mjs,
             apps/web/e2e/witness-control.test.mjs, apps/web/e2e/witness-scan.mjs,
             apps/web/e2e/witness-teardown.test.mjs, docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md,
             docs/qa/tools/v26-help-parity-audit/register-decision-numbers.mjs) lies outside the read set the
             witnesses boot.
Run 52227821188 was dispatched with `harness=` the three file names; the workflow planned three legs, all ended
             `completed|success`, and each artifact carries `gitHead == testedCodeSha == 1b8ba9c89`.
An earlier batch, run `52211325378` at `af6b05089`, also ended green on these three harnesses and is not booked:
             main's next landing rewrote `apps/web/e2e/preview-e2e.mjs`, a path the read set carries, so the
             certificates here were taken again at the head above. `measured-facts.txt` carries both readings,
             including where the discarded bundle went.

| register row | file line | CI run | scenarios | tested head |
| --- | --- | --- | --- | --- |
| `activity-scale-v26` | 16 | 52227821188 | 8 pass / 0 fail | `1b8ba9c89` |
| `gantt-calendar-exceptions-v26` | 46 | 52227821188 | 5 pass / 0 fail | `1b8ba9c89` |
| `relationships-v26` | 64 | 52227821188 | 12 pass / 0 fail | `1b8ba9c89` |

No requirement row's status word changes in this unit, and none is claimed to. What changes is the class of evidence
             three register rows rest on: the census the boot gate consumes moves ci 117 -> 120 and phrase-only 21 ->
             18, and the specs that left the phrase-only class are exactly the three above - measured as the
             intersection of the pin's phrase-only list with `CI_CERTIFIABLE` in
             `tests/test_witness_ci_boot_contract.py`.
`register-evidence-kinds.json` is re-pinned by its owning instrument with the register passed as a repo-relative path
             (`f8745b3d` -> `2cb107cc`), and the run-claims map is re-crawled over the rewritten register so the run
             these rows cite is in the map the judge reads.
The register write is the sync instrument's own: `--apply` after a dry pass, after three control passes that each
             planted and refused their falsifications, and a second dry run on the written file proposes the lines the
             file now carries. Row 64 is the one whose recorded numbers moved, from `1+0-1` to a report of 12 passing
             legs, and its stale `first_failure` cell - which named a local `logic drawer did not open` assertion -
             was cleared by that write, because the run the row now cites recorded no failure.

## files this folder publishes

- `.gitattributes` (8 bytes)
- `measured-facts.txt` (17327 bytes)
- `run-52227821188-activity-scale-v26.log` (25786 bytes)
- `run-52227821188-gantt-calendar-exceptions-v26.log` (25438 bytes)
- `run-52227821188-relationships-v26.log` (27421 bytes)
- `witness-green-52227821188-activity-scale-v26.json` (2608 bytes)
- `witness-green-52227821188-gantt-calendar-exceptions-v26.json` (2299 bytes)
- `witness-green-52227821188-relationships-v26.json` (8098 bytes)
- `witness.md` states no size for itself, since the size can only be measured after the file is written; its bytes are
             covered below by `blob-carry.txt` and `digests.txt`.
- plus `blob-carry.txt` and `digests.txt`, which this script writes after `witness.md` on purpose: an index that lists
             its own bytes would have to be rewritten by the very write it documents. `blob-carry.txt` therefore names
             the content files and omits both index files; `digests.txt`, written last, carries the sha256 of every
             file in the folder except itself, `blob-carry.txt` included.
