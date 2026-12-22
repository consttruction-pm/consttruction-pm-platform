# HS-005b - `localization-rtl-v26` witnessed on CI, and its register row scored from that artifact

Line 3 · Help parity and witness governance · 2026-12-22. Companion to `boot-census.md` in this directory and to
PR #2726 (`2a69602db`, parent `f6a66983e`), which converted the harness.

## The dispatch

`workflow_dispatch` on `.github/workflows/line5-browser-witness.yml`, `harness=localization-rtl-v26.mjs`,
`sha=28124aae9`, `ref_hint=main` → run **51141562646**, conclusion `success`, head_sha `945c9f15abba37cd9b1b641a4cecda1b8d120abc`.

| field | value |
|---|---|
| report | `report.json` |
| contract | `localization-rtl.v3` |
| status / scenarios / pass / fail | `passed` / `12` / `12` / `0` |
| gitHead | `28124aae9` |
| testedCodeSha | `28124aae9` |
| capturedAt → finishedAt | `2026-12-22T19:00:29.897Z` → `2026-12-22T19:01:41.791Z` |
| exceptions / consoleErrors / apiFailures (judged) | `0` / `0` / `0` |
| rawConsoleErrors / claimedConsoleErrors | `2` / `2` |
| served bundle | `{"src": "/dist/main.bundle.js", "url": "http://127.0.0.1:43069/dist/main.bundle.js", "status": 200, "bytes": 6520908, "sha256": "fe4cfb2b0b82581952db96918b1361d6c4be0d5932dc9b8ba5185f6608765512"}` |
| artifact leaf | `apps/web/e2e/artifacts/localization-rtl-v26` - 17 files, 1648176 B on disk here. The whole zip is 36 files / 3134495 B: these 17, plus `localization-rtl-v26.mjs.log`, `preview-server.log`, and a `docs/workspace/evidence/localization-rtl-v26-ci-51141562646/` mirror of the leaf that the workflow uploads beside it. |

Verdict, with the repository's own instrument over the leaf directory:

```
FILE localization-rtl-v26/report.json verdict=GREEN status=passed scenarios=12 pass=12 fail=0 gitHead=28124aae9 testedCodeSha=28124aae9 capturedAt=2026-12-22T19:00:29.897Z
VERDICT ok artifacts=1 red=0 fixtures_skipped=0 expect=28124aae9
```

The harness blob the run executed is the blob this PR ships. `git rev-parse 28124aae9:apps/web/e2e/localization-rtl-v26.mjs`
is `6bbe63a1bb0f`, which equals the branch head's blob (`6bbe63a1bb0f`, equal: `True`), while `origin/main` still carries the #2726 blob
`9651ba5b90d1` - the difference being this PR's `2` commits that touch that file (`git rev-list --count origin/main..28124aae9 --
apps/web/e2e/localization-rtl-v26.mjs`). So the row certifies the file as PR #2731 lands it, and the witness ran on
that exact blob rather than a version that has since moved.

## Why the first dispatch did not count

Run 51136112597 on `2a69602db` walked the product cleanly - 12 scenarios, 12 pass, 0 fail, `status=passed` - and the
workflow still refused it: the harness step exited 1 on `WITNESS NOT CLEAN: 0 failed scenario(s), 0 exception(s), 2
console error(s), 0 api failure(s)`, and the gate step reported `consoleErrors=2`. Both entries were
`network: Failed to load resource: net::ERR_CONNECTION_RESET`, and `preview-server.log` ends at the last poll tick
with no server-side error.

That noise is this unit's own ordering, not a product fault: #2726 moved the release to the first statement of the
teardown, which is what `witness-boot.mjs` asks for and what line 5's guard pins by refusing a seventh late
releaser. Releasing first closes the preview while the page still holds a poll in flight; the workspace polls six
routes on a timer (each appears 42-44 times in that run's `preview-server.log`), so up to six resets can be the
teardown's, and the local run of the same code recorded 0 because no tick was in flight when it released.

The fix attributes rather than deletes. Console entries now carry the scenario that was active when they arrived,
the teardown sets that tag to `teardown` before it releases, and `attributeWitnessNoise` consumes tagged
`ERR_CONNECTION_RESET` entries against a claim capped at the measured fan-out. The artifact publishes
`rawConsoleErrors` and `claimedConsoleErrors` beside the judged field, so a reviewer can see which assertion
absorbed what. It is the instrument line 1's ADM-004l runs on its own deliberate refusals
(`admin-preferences-three-tabs-v26.mjs:919`: three 400s and a 409 in `apiFailures`), with a capacity rather than an
exact claim because a reset race has no count decided in advance - which is also why this harness cannot copy
ADM-004l's `unusedClaims === 0` assertion, since a quiet run leaves claims unused by design.

### Falsification of the claim, against the shipped text

`tools/attribute-noise-falsification.py` extracts the `attributeWitnessNoise(...)` call from the harness source
verbatim and runs it over synthetic reports, so the bounds are measured rather than described:

| case | judged | raw | claimed | clean |
|---|---|---|---|---|
| two teardown resets (what run 51136112597 recorded) | 0 | 2 | 2 | yes |
| a reset tagged `L03` (a live scenario) | 1 | 1 | 0 | no |
| seven teardown resets against a capacity of six | 1 | 7 | 6 | no |
| a `teardown`-tagged entry that is not a reset | 1 | 1 | 0 | no |
| one live page error beside one reset | 1 | 2 | 1 | no |

`exceptions` and `apiFailures` are untouched by every case: the claim names one field, and the harness never tags
those two arrays, so they cannot be absorbed here.

### The counters disagreed with the arrays, and now cannot

Run 51139261638 on `dc4289c07` showed the attribution working and the wiring still wrong: the instrument read the
leaf as `verdict=GREEN status=passed scenarios=12 pass=12 fail=0` with the judged `consoleErrors` empty beside
`rawConsoleErrors=2` / `claimedConsoleErrors=2`, while the harness step exited 1 on `WITNESS NOT CLEAN: ... 2
console error(s)`. The attribution call sat below `report.counts = {...}`, so the counters published the raw capture
and the gate read the attributed array. It moved above, and the teardown gained a refusal between the stamp and the
serialise. Extracted verbatim from the shipped file and run over five reports:

| report shape | result |
|---|---|
| the shipped defect - `counts.consoleErrors=2`, judged array empty | throws `report.counts.consoleErrors=2 disagrees with the published consoleErrors[0]` |
| attributed and counted together (clean run) | no throw |
| an unclaimed console error counted where it stands | no throw |
| the same disagreement in `exceptions` | throws `report.counts.exceptions=1 disagrees with the published exceptions[0]` |
| a field `report.counts` never wrote | throws `report.counts.exceptions=undefined disagrees with the published exceptions[0]` |

The last two rows matter for the guard's reach: a loop narrowed to `consoleErrors` passes the first three cases and
misses the fourth, and a guard that read only present keys misses the fifth. `tools/counter-array-falsification.py`
is that probe; `tools/measure_boot3.py` is the census walk the next section cites.

## Local witness of the same shape (recorded, not cited as evidence)

`node e2e/localization-rtl-v26.mjs` with no `CUBI_PREVIEW_URL`, on the attributed tree: preview booted on
`http://127.0.0.1:53897` with its own temp database, `REPORT {"scenarios":12,"passed":12,"failed":0,
"exceptions":0,"consoleErrors":0,"apiFailures":0} status=passed`, `WITNESS CLEAN`, and `rawConsoleErrors=0`. The
local run is recorded rather than cited: it adds only the fact that the attribution path stays inert when there is
nothing to absorb, which the CI artifact cannot show because its own walk happened to race.

## Gates on this tree

| gate | result |
|---|---|
| `apps/web` `node --test e2e/witness-boot.test.mjs` (line 5's shape guard) | green, with 256 characters of slack left inside its 2,000-character teardown window |
| `node --test e2e/harness-selectors.test.mjs` | green |
| `py -m pytest tests/test_e2e_harness_register_census.py tests/test_matrix_row_shape.py tests/test_help_quote_pairing.py` | 34 passed |
| `py -m pytest tests/test_witness_ci_boot_contract.py tests/test_witness_report_gate_contract.py` | 8 passed |
| `CB53_SYNC_CONTROL=1` over this artifact | refuses all 7 planted falsifications, writes nothing |
| register diff | 1 row scored, 118 data rows total |
| `UNREGISTERED_BASELINE` | 16 names (was 17 before this row) |
| section 2.1 date-led rows | 251 before this insertion, 252 after it, 253 on the tree after main's PRO-004 row also landed |

## What is and is not claimed

The row says `VERIFIED 12+0-12` and nothing more: it certifies that this harness booted its own preview, walked
twelve localization scenarios, and published no unexplained fault on `28124aae9` - and the two resets its own teardown
caused are the two the artifact names as claimed. It does not promote any requirement row -
`localization-rtl-v26` witnesses line 3's WS-009 surface, whose status cell moves in its own unit - and it is not a
witness of the merged tree beyond the one this run checked out. The remaining sixteen names in `UNREGISTERED_BASELINE` and the twelve bootless harnesses `UNBOOTABLE_BASELINE`
and `boot-census.md` measure stay booked to the lines that authored them.
