# CB-58 — line 5's WS-002…WS-006 CI witness bundle (2026-12-21)

Five harnesses that line 5 owns were witnessed on GitHub Actions on one code head, and the E2E register rows for
them are re-scored from these artifacts rather than from a hand-written local log. The bundle exists because the
Actions artifact itself expires after 30 days; after that, everything the register claim rests on must still be
readable here.

Witnessed head (the pushed CB-58 commit, branch `line5/cb58-ws002-006-ci-witness-2026-12-21`):

    4dd84a996d38d58e0f1d176bbd9aadb70712afe2

## What is in this directory

| path | what it is |
| --- | --- |
| `reports/<harness>-ci-<run>.json` | the report the verdict gate judged inside CI, byte-for-byte as downloaded |
| `logs/<harness>-ci-<run>.log.txt` | the harness stdout/stderr the workflow teed beside the artifact (boot, page, teardown lines) |
| `verdicts.txt` | `ci-witness-verdict.mjs --expect=4dd84a996…` run over each downloaded directory, with its exit code |
| `controls.txt` | the four instruments' self-tests: census (6 falsifications), register sync (6), scenario-contract parity (29 mutants / 10 harnesses), `witness-boot.test.mjs` (10 tests) |
| `digests.txt` | sha256 + byte count of every copied report and log |
| `scripts/cb58-bundle.mjs` | how the `reports/` and `logs/` copies were made from the extracted zips (edit `OUT` and the scratch dirs to re-run) |
| `scripts/cb58-judge.mjs` | the loop that ran the committed gate over each downloaded run directory and printed the fields the register row reads |

## The five witnesses

| harness | run | report file | scenarios | pass / fail | register row |
| --- | --- | --- | --- | --- | --- |
| `workspace-window-tabs-v26` | 50697601965 | `report.json` | 12 | 12 / 0 | VERIFIED, `12+0-12` |
| `activity-multi-select-v26` | 50697601965 | `report.json` | 9 | 9 / 0 | VERIFIED, `9+0-9` |
| `toolbars-v26` | 50697644153 | `report.json` | 15 | 15 / 0 | VERIFIED, `15+0-15` |
| `toolbar-rails-v26` | 50698983191 | `evidence.json` | 28 | 28 / 0 | VERIFIED, `28+0-28` |
| `context-menus-v26` | 50698993038 | `context-menus-v26.json` | 95 | 95 / 0 | VERIFIED, `95+0-95` |

Every report carries `gitHead == testedCodeSha == 4dd84a996…` and empty `exceptions` / `consoleErrors` /
`apiFailures`, which is what the gate requires before it prints `verdict=GREEN`. `toolbar-rails-v26` and
`context-menus-v26` publish under their pre-CB-53 file names; the gate walks the judged directory for any
scenario-bearing JSON, so the name difference is recorded here rather than papered over.

## Re-judging after the Actions artifact expires

From the repository root, with this directory checked out as `<BUNDLE>`:

    node docs/qa/tools/v26-help-parity-audit/ci-witness-verdict.mjs <BUNDLE>/reports --expect=4dd84a996d38d58e0f1d176bbd9aadb70712afe2

The gate judges the copied reports directly; it does not need the run to still exist. To re-derive a register row
from a copied artifact, point `scenario-register-row-sync.mjs` at a directory laid out as the CI one is
(`<harness>/report.json`) with `--head=4dd84a996…` and the matching `--run`.

`digests.txt` is sha256 over these files, so a host that rewrites line endings would invalidate it. The directory
carries a `.gitattributes` marking `*.json` and `*.txt` `-text` for exactly that reason: with the repository's
`core.autocrlf=true`, an unattributed checkout converts these LF copies to CRLF and every digest disagrees with the
file it names. On a fresh checkout, re-hash a copy and compare the `sha256=` field that names it:

    sha256sum reports/workspace-window-tabs-v26-ci-50697601965.json

Every `digests.txt` entry was re-hashed against its file after the copies were made, in this directory: 10 of 10
matched (`digest verify ok=10 bad=0 of 10`).

## What this bundle does not claim

It proves that these five harnesses ran green in CI on this head and that the register rows are re-scored from
those artifacts. It does not promote any WS row of the window traceability matrix to VERIFIED: the witnessed head
is a PR-head commit that a squash-merge leaves unreachable from `main`, and WS-002/WS-003 carry named residuals
that this unit did not close. §2.1 of the matrix records the witness; the status columns stay as the audit line
graded them.
