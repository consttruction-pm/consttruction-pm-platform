# SC-36 — Copy Baselines dialog: evidence index (2026-12-19)

Unit: the p.20 fork gets its dialog. Branch `line2/sc36-copy-baselines-dialog-2026-12-19`, PR #2565,
merge base `7b979b725`, product head `a052a4506`, witness head `3794e0253` after three carries. The full argument is
the SC-36 row of
`docs/audit/fix-log-scenario.md`; this folder only holds what was measured.

## Backend suites

| file | what it records |
| --- | --- |
| `backend-scenario-suites-premerge.log` | `tests/test_scenario_service.py` + `tests/test_scenario_http_routes.py` on the pre-merge branch tip: 79 passed |
| `backend-scenario-suites.log` | the same two suites on the merged tree (`f06c496e1`): 79 passed, i.e. 48 + 24 with 7 new |
| `web-typecheck-and-suites.log` | `npm run typecheck` 0 errors and the three touched web suites, 67 passed / 0 failed |
| `pairing-gate-sc36.txt` | `tests/test_help_quote_pairing.py` at the code state: 7 passed |
| `pairing-gate-ledger-spliced.log` | the same gate after the ledger row was appended: 7 passed |
| `logs/register-gate-after-census-amend.txt` | the two Help gates together (`test_help_booklet_register.py` + `test_help_quote_pairing.py`): 33 passed, plus the cross-document census (5 rows, pages 39/61/68) and the line-ending/diff census taken after the register amendment described in the ledger's **Register.** paragraph |
| `logs/help-gates-after-run7-splice.txt` | the same two gates after the seventh-run ledger splice (33 passed in 37.92 s), the ledger's line-ending census (275735 → 277029 B, CRLF 2816, bare LF 0), the sha256 table separating the five green evidence records and the five same-sized harness logs, and the cone sparse-checkout this worktree runs under |

## Citation census

`cite-census-sc36.txt` is the per-file dump (verdict per cite) over the unit's touched files, produced by
`scripts/dump-cites.py` against the checker `docs/workspace/evidence/sc22-citation-pairing-2026-12-13/enumerate-cites3.py`
and the corpus `docs/reference/help/engineering-v26/pages.txt`. It shows the three page-20 addresses carrying their
corpus band on the same line, and it shows the file totals the gate pins. `logs/ledger-cites-after-splice.txt` is the
same dump for `docs/audit/fix-log-scenario.md` alone, after the append: 155 cite rows, 84 blind (blind unchanged;
lines 2653, 2662 and 2717 are the new `ANCHOR-AGREE` rows).
Re-running that dump after the seventh-run splice produced a row-for-row duplicate - all 155 rows agree in verdict,
band, kind and line number - so it stayed outside the repository instead of becoming a second copy of one
measurement.

`eol-and-diff-census.txt` holds the line-ending census that kept this unit's documentation append from becoming a
whole-file rewrite: CR == CRLF == LF, no lone CR, no doubled CR, and the ledger's `git diff --numstat` at 106 added / 0
removed.

## Browser witness (GitHub Actions)

Local memory sits below the `FLOOR_GB = 2.66` gate this unit's browser leg needs, so the page verdict was taken on
`.github/workflows/line5-browser-witness.yml`, dispatched from `main` with the `sha` input pinned to the tested commit
and judged by `docs/qa/tools/v26-help-parity-audit/ci-witness-verdict.mjs --expect=<sha>`. Seven runs; the two red ones
are kept because each found something real, and the last four re-take the verdict each time main's product paths arrived
under the branch.

| file | run | tested sha | verdict |
| --- | --- | --- | --- |
| `ci-witness-run-50427903836.txt` + `witness-evidence-f06c496e1-red.json` + `logs/harness-50427903836.log` | 50427903836 | `f06c496e1` | RED — 9/10, S8b died on a harness `SyntaxError` (URL interpolation); S1–S8 green proved the fork harmless to existing steps |
| `ci-witness-run-50428624846.txt` + `witness-evidence-ba8f72faa-red.json` + `logs/harness-50428624846.log` | 50428624846 | `ba8f72faa` | RED — 9/10, S8b reached the dialog and read an empty read-only sentence, behind which was the nested-hidden-`<dialog>` product defect fixed in `a052a4506` |
| `ci-witness-run-50429795348-green.txt` + `witness-evidence-a052a4506-green.json` + `logs/harness-50429795348.log` | 50429795348 | `a052a4506` | **GREEN** — `verdict=GREEN status=passed scenarios=20 pass=20 fail=0 gitHead=a052a4506 testedCodeSha=a052a4506`, `VERDICT ok artifacts=1 red=0 fixtures_skipped=0`, `WITNESS_ACCEPTABLE`, `apiFailures=0 consoleErrors=0 exceptions=0 skipped=0` |
| `ci-witness-run-50431670523-green.txt` + `witness-evidence-51c077e4e-green.json` + `logs/harness-50431670523.log` | 50431670523 | `51c077e4e` | **GREEN** — the same 20/20 verdict re-taken on the merged tree (which carries Line 3's #2564 product paths), so the accepted page witness names the commit that lands; `VERDICT ok artifacts=1 red=0 fixtures_skipped=0 expect=51c077e4e`, `WITNESS_ACCEPTABLE` |
| `ci-witness-run-50467805626-green.txt` + `witness-evidence-f437d2b02-green.json` + `logs/harness-50467805626.log` | 50467805626 | `f437d2b02` | **GREEN** — re-taken again after main's #2567 (which rewrote part of the shared `apps/web/src/main.ts`) and #2563 (`apps/web/e2e/witness-boot.mjs`) were carried in: 96 paths from main, 84 of them product paths; `verdict=GREEN status=passed scenarios=20 pass=20 fail=0 gitHead=f437d2b02 testedCodeSha=f437d2b02`, `VERDICT ok artifacts=1 red=0 fixtures_skipped=0 expect=f437d2b02`, `WITNESS_ACCEPTABLE` |
| `ci-witness-run-50471859703-green.txt` + `witness-evidence-ca9a482ae-green.json` + `logs/harness-50471859703.log` + `logs/carry-proof-ca9a482ae.txt` | 50471859703 | `ca9a482ae` | **GREEN** — re-taken after Line 3's #2574 (PCT-001 status updates, 42 product paths) and #2573 arrived under the branch: 99 paths carried, one edited on both sides, and the carry proved in `logs/carry-proof-ca9a482ae.txt`; `verdict=GREEN status=passed scenarios=20 pass=20 fail=0 gitHead=ca9a482ae testedCodeSha=ca9a482ae`, `VERDICT ok artifacts=1 red=0 fixtures_skipped=0 expect=ca9a482ae`, `WITNESS_ACCEPTABLE` |
| `ci-witness-run-50475285425-green.txt` + `witness-evidence-3794e0253-green.json` + `logs/harness-50475285425.log` + `logs/carry-proof-3794e0253.txt` | 50475285425 | `3794e0253` | **GREEN** — re-taken after Line 3's #2578 (`apps/web/e2e/witness-boot.test.mjs` + three `wbs-*.mjs` harnesses) and #2579 (`src/construction_pm/privilege_gates.py`, whose `ENGINEERING_PATH_PREFIXES` covers the `/api/projects/` namespace this harness requests through) were carried in: 10 paths, 6 of them product, 0 edited on both sides; `verdict=GREEN status=passed scenarios=20 pass=20 fail=0 gitHead=3794e0253 testedCodeSha=3794e0253`, `VERDICT ok artifacts=1 red=0 fixtures_skipped=0 expect=3794e0253`, `WITNESS_ACCEPTABLE` |

The `.json` files are the artifacts' own evidence records, copied unmodified. Screenshots stay in the Actions artifacts
(`projects-scenario-e2e.mjs-witness-ci-<run id>`) rather than in the repository. The five green records are five
different blobs - `df76104642` for `a052a4506`, `3baa1fec7b` for `51c077e4e`, `6e48975812` for `f437d2b02`,
`fbf98cb18b` for `ca9a482ae`, `1703be78d4` for `3794e0253` - each naming its own `gitHead`, which is what stops five
runs being one measurement quoted five times. All five green harness logs are exactly 5721 B, not only the last two: a
green run's log differs from the next only in the sha it names and the port the preview got (38057, 38361, 46857 for the
fifth, sixth and seventh). Their distinctness is therefore the digests `a914769279`, `e527060c03`, `33906dfddc`,
`059ae36a45`, `fd2b687039`, never the sizes.

## Scripts

`scripts/dump-cites.py` re-runs the per-file census used above. `scripts/land-sc36.py` is the landing instrument: it
refuses to merge unless every check on the head answered, unless `origin/main` is still the sha it is given, and unless
the landed commit is a single-parent squash whose tree equals the pre-merge `merge-tree` prediction; it then runs the
tree-equality prover with its three planted controls. It was carried forward from SC-35's lander and, on 2026-12-19,
repaired where the copy had kept the older unit's words: the squash body it posts said `SC-35:`, it wrote its landing
record into SC-35's folder, and it called the prover without naming this unit. The prover
(`docs/workspace/evidence/sc35-flyout-retry-2026-12-18/scripts/prove-sc35-squash-landing.py`) took those fixes as its
own generalisation rather than being duplicated: it gained `--unit`, so the three measurements certify any landing, and
its "all N are the unit's own" line - which printed that sentence exactly when paths were outside the unit - now prints
the partition it measured. SC-35's two parked logs still quote the old wording; the instrument line is what changed.
