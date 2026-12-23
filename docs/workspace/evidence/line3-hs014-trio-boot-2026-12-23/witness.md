# HS-014 - three harnesses that polled a port nothing had booted, and the evidence they were about to repaint

Line 3 / Help-and-coverage audit. Unit HS-014 converts `activity-udf-values-v26`, `external-applications-v26` and
`formula-columns-v26` onto `apps/web/e2e/witness-boot.mjs`, moves them out of `UNBOOTABLE_BASELINE` and into
`CI_CERTIFIABLE` / the row-sync `HARNESS`, and re-books their register rows from a CI witness.

Head `12218d005aba61288d765246478a0f7cd78ead01`, parent `855ed2fdd` (#2769, HS-013).

## 1. What the three files were

All three were the same shape, written by the same hand in the same period:

```js
let baseUrl = process.env.CUBI_PREVIEW_URL || "http://127.0.0.1:4193";   // (4193, 4193, 4184)
...
const health = await waitForHttp(`${baseUrl}/preview/health`, ...);      // first statement of main()
...
  const report = { ... };                                                // declared inside main()
...
main().then(...).catch((error) => { console.error(...); process.exit(1); });
```

`activity-udf-values-v26` and `external-applications-v26` both defaulted to port 4193, so the two could not even run
side by side against their own servers.

Four defects, all four shared:

1. the default target was a literal localhost port, so a CI job with no `CUBI_PREVIEW_URL` polled a port nothing
   had started;
2. the health poll was the first statement of `main()` - it never booted anything, it only tested whether some other
   process happened to be listening;
3. `report` lived inside `main()`, so anything thrown before the `try` produced no artifact at all, and the
   module-level `catch` hard-exited without stamping a verdict - `ci-witness-verdict.mjs` had nothing to judge;
4. `process.exit(` sat ahead of any teardown, which is exactly the shape `witness-boot.test.mjs` forbids.

Before: 511, 606 and 638 lines. After: 579, 674 and 703.

## 2. The hazard that made this more than a boot fix

Each file also hard-codes a default `CUBI_EVIDENCE_DATE` that names a directory committed to this repository, and
writes both its PNG frames and its JSON report into it:

| harness | default date | committed directory | tracked files | JSON the harness writes there |
| --- | --- | --- | --- | --- |
| `activity-udf-values-v26` | `2026-11-12` | `docs/workspace/evidence/activity-udf-values-v26-2026-11-12` | 7 | `activity-udf-values-v26.json` (tracked) |
| `external-applications-v26` | `2026-12-15` | `docs/workspace/evidence/line3-tools003-external-applications-2026-12-15` | 103 | `tools003-external-applications-v26.json` (tracked) |
| `formula-columns-v26` | `2026-11-13` | `docs/workspace/evidence/formula-columns-v26-2026-11-13` | 12 | `formula-columns-v26.json` (tracked) |

Every one of those three JSON names is a tracked path, and the `external-applications` row cites
`tools003-790e2a562-external-applications-v26-r9.json` from the same directory in its own note. So an unconverted
witness run in CI - which is a checkout where these files are tracked - would have overwritten the archived evidence
its own register row points at, with today's walk. That is a different failure from HS-013's, and bigger: 103 files
in one directory.

`writesCommittedEvidence` is `process.env.CI !== "true" && process.env.CI !== "1"`, and it now gates four sites in
every file: the declaration, `mkdirSync(evidenceDir, ...)`, the frame `copyFileSync`, and the committed JSON copy.
The census pins that count at four, and one of the mutation proofs deletes the JSON gate to show the count is
load-bearing rather than decorative. The three CI artifacts below all carry `evidenceCommitSha = null`, which is the
gate holding: the runs wrote `apps/web/e2e/artifacts/` and nothing else.

## 3. The conversion

The serialisation could not simply be moved into `main()`'s `finally` because these files are 500-700 walked lines
and re-indenting them would bury the change. Each harness therefore keeps `main()` as it was and gains a wrapper:

- module scope: `let baseUrl = process.env.CUBI_PREVIEW_URL || ""; let witness = null; const writesCommittedEvidence
  = ...; let report = null;`
- `main()` boots first - `witness = await ensurePreview(baseUrl, log);` sits above `const health = await waitForHttp(`
  - then adopts `baseUrl = witness.baseUrl;` before any navigation;
- the report literal became an assignment (`report = {`), so the wrapper can see the run that threw;
- `writeArtifacts()` always writes `outDir` (where CI's verdict step looks) and writes `evidenceDir` only when the
  gate allows;
- `main()`'s `finally` releases nothing but the report; the tail became `crashRecord(error)` + `witnessRun()`, whose
  `catch` records the fatal into the scored scenario list and sets `process.exitCode = 1` instead of exiting, and
  whose `finally` is release -> stamp -> write, in that order.

`node apps/web/e2e/witness-boot.test.mjs` (12 tests over the whole corpus) passes on the converted tree: 12 pass / 0
fail.

## 4. Separating the conversion from the product reading

Before booking anything, the unconverted file was run against an identical managed boot - the same `ensurePreview`
runtime, the same checkout, only the harness swapped (`D:/Temp/line3-hs014/boot-and-run.mjs`, log `act-ctl.log`):

```
[boot] witness: preview ready at http://127.0.0.1:62665
[01] an administrator edits a typed UDF and the value survives a full reload
  FAIL 01. ... Error: ASSERTION_FAILED: UDF form is missing after reload
HARNESS_EXIT=1
```

The old code, booted properly, fails the same scenario the converted code passes in CI. The local red is therefore a
reading of this host's served app rather than of the conversion, and the CI leg is the authoritative one.

## 5. What the census measures now

Measured with the census module's own regexes on the converted head: 137 `*-v26.mjs` files, 116 importing
`./witness-boot.mjs`, 22 calling `startManagedRuntime`, 2 doing neither - `account-password-v26` (needs
`CONSTRUCTION_PM_POSTGRES_DSN`) and `schedule-population-v26` (writes into line 2's report directory). The spent
count moves from twelve to fifteen and the pin from five names to two.

## 6. CI witness and the re-booked rows

Three `line5-browser-witness` dispatches on this head, one harness each, run sequentially because the workflow's
`concurrency.group` cancels the middle of three side-by-side runs (HS-012, run 51280627116). The workflow is line
5's file; this unit dispatches it and never edits it. Every artifact below carries
`testedCodeSha = gitHead = 12218d005aba61288d765246478a0f7cd78ead01`.

| harness | run | verdict over the artifact | scenarios | booked as |
| --- | --- | --- | --- | --- |
| `activity-udf-values-v26` | 51327928235 | `VERDICT ok artifacts=1 red=0 fixtures_skipped=0 expect=12218d005` | 5 pass / 0 fail (12:08:08Z) | `VERIFIED 5+0-5`, `verified-ci-witness` |
| `formula-columns-v26` | 51328908655 | `VERDICT ok artifacts=1 red=0 fixtures_skipped=0 expect=12218d005` | 10 pass / 0 fail (12:12:59Z) | `VERIFIED 10+0-10`, `verified-ci-witness` |
| `external-applications-v26` | 51328485595 | report present, workflow conclusion `failure` because scenario 02 is red | 1 pass / 1 blocked | boot attested; row keeps its archived `VERIFIED 11+0-11` |

Each leg was scored through `scenario-register-row-sync.mjs`, and its control mode (`CB53_SYNC_CONTROL=1`, HS-013's
instrument) ran over the same download first: exit 0 with the `CONTROL PASS` line for both green legs, which is the
pair the census pins as having to agree.

The third leg is the interesting one. `witness: no CUBI_PREVIEW_URL, booting a managed preview on a free port with
its own temp database` followed by `preview ready at http://127.0.0.1:41247` proves the conversion did its job, and
scenario 01 (the empty Tools menu) passes. Scenario 02 then dies on
`ASSERTION_FAILED: create TOOLS003-E2E-NOOPEN-… status 403 {"code":"EXTERNAL_APPLICATION_PRIVILEGE_DENIED"}`. That
is not a product regression and not this unit's doing: the harness needs the `sp-global-admin-superuser` profile on
`preview-admin`, and the archived witness applied it out of band - `tools003-browser-witness.sh` runs
`SecurityProfileStore.assign_profile` against its own scratch database before the browser starts, because (its own
words) "the entitlement box cannot be clicked open from this page". A fresh managed boot has no such grant, so the
walk stops at the first write.

Downgrading the row to `PARTIAL 1+1` on that reading would claim the product failed eleven-scenarios-worth of
coverage it was never allowed to exercise, so the row keeps the archived attestation and its note records this leg
for what it proves: the boot works in CI, and the grant has to move into the harness. That move is the follow-up
unit (HS-014b): pass a harness-owned database through `ensurePreview` and make the assignment through the product's
own route or store so the witness is self-contained, then re-witness all eleven scenarios in CI.

## 7. Guards added

`tests/test_e2e_harness_register_census.py` gains two tests: the shape (boot before health, adopted `baseUrl`,
report at module scope, four gate uses, two `join(evidenceDir` writers, no `process.exit(`, release -> stamp ->
write) and its mutation proofs (moving the release line, moving the stamp line, and dropping the committed-JSON
gate - each must break exactly the assertion that describes it, and dropping the gate must not make the harness look
unbootable, so the two claims stay independent). `tests/test_witness_ci_boot_contract.py` moves the trio into
`CI_CERTIFIABLE`. Local run on the landed head: `37 passed`.

## 8. One unrelated host fix

`docs/qa/tools/v26-help-parity-audit/ci-gate-reading.mjs` defaulted its output directory to one remote-control
session's scratch path on one Windows host (`D:/Temp` and every other checkout lacked it), which is why the register
note for CB-39's gate reading was reproducible nowhere. It now defaults to `resolve(tmpdir(), "cubi-ci-gate")` and
creates it; `CB39_OUT_DIR` still wins.

## 9. What stays open

`account-password-v26` and `schedule-population-v26` remain in the pin for the reasons above; `comparisons-window-v26`
stays `UNWITNESSABLE`; the local UDF reload red is recorded rather than settled; and `external-applications-v26`
needs HS-014b before its CI leg can reach eleven scenarios.
