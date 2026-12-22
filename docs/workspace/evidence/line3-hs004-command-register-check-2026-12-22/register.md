# HS-004 - the command register's `--check` that could not fail (line 3, 2026-12-22)

Unit: HS-004, the twenty-second unit of «خط ۳ — ممیزی Help و ماتریس پوشش». Branch `feat/line3-hs004-command-register-check`, cut from landed main `c2667181f` and rebased once onto HS-002's landing `dd29b554f` (#2716) and again onto `399839f07` (#2706, which is what made this PR re-publish): `git diff --name-only` between the cut and the current base touches neither the registry, this tool, nor the command register, so every figure below holds on both trees. The branch tip was `679377855` when this file generated, and the PR's squash commit is what lands it, named in the matrix row. No CI minutes and no browser: one audit instrument, one new gate, and the numbers the parity document counts.

## The finding

Five passages in two ledger files report running `extract-cubi-commands.mjs --check` as a gate:

- `docs/governance/PROJECT_STATE_LEDGER.md:2374` - 1 citation.
- `docs/governance/PROJECT_STATE_LEDGER.md:2386` - 1 citation.
- `docs/governance/PROJECT_STATE_LEDGER.md:2389` - 1 citation.
- `docs/workspace/evidence/activity-suspend-resume-v26-2026-12-12/summary.md:246` - 1 citation.
- `docs/workspace/evidence/activity-suspend-resume-v26-2026-12-12/summary.md:285` - 1 citation.

Measured on `c2667181f`: the script never read `process.argv`, so the flag was accepted, ignored, and the run regenerated `cubi-command-register.tsv`, overwrote the committed copy, and printed the write-path line. The quoted "125 commands in 23 families" was true of those heads, so nothing in those passages is a lie - it is worse than a lie in the one way that matters for a gate: it reports a verification that did not happen. An accepted-and-ignored flag is also an invitation, because the next invented `--verify-everything` will be reported as passing too.

The parity document does not itself cite the flag: `docs/qa/CUBI_V26_TOOLBAR_PARITY_2026-12-02.md:301` on that tree runs the write path. That was this unit's first assumption and it was wrong, so the header comment and the gate's docstring name the two files above instead.

## What shipped

1. `docs/qa/tools/v26-help-parity-audit/extract-cubi-commands.mjs` - a real `--check`: compare the emitted text against the committed file over newline-normalised bytes, print `CHECK OK`/`CHECK FAILED` with up to ten differing lines, exit 0/1, write nothing. Unknown arguments now exit 2 with a usage line. The idiom is the folder's own (`scan-shortcut-catalogue.mjs:80`, `build-toolbar-parity.mjs:344`), including the normalisation, which matters here because the checkout is CRLF and this script emits LF.
2. `tests/test_cubi_command_register_check.py` - four legs, in a throwaway tree at the same relative depths so the tool's `../../../../apps/web/src/...` import resolves and so no leg dirties the tree it measures.
3. `docs/qa/CUBI_V26_TOOLBAR_PARITY_2026-12-02.md` - present-tense tallies re-measured (below), CB-34's recount kept as history with a correction paragraph pointed at it, and a `--check` line in Reproduce.
4. This document and a `HS-004` row in section 2.1 of the traceability matrix.

## The gate, leg by leg

A check that cannot fail is the defect, so each leg is a control on a different way the fix could be hollow:

| leg | what it plants | expected | why |
|---|---|---|---|
| committed register | nothing | `CHECK OK`, exit 0, file byte-identical | a "check" that verifies by rewriting is this unit's bug |
| invented flag | `--verify-everything` | exit 2, usage on stderr, no write | an unknown gate name must not fall through to the write path |
| registry drift | one command prepended to `TOOLBAR_COMMANDS` | exit 1, `CHECK FAILED`, stderr names `planted.check-only` | the check reads the registry, not its own output, and a reviewer can see what moved |
| register drift | one row inserted into the `.tsv` | exit 1 | the file-side direction of the same drift |

Then the third leg regenerates without `--check` and the check goes green again, which is the only way to show the refusal came from the registry and not from the fixture. `4 passed in 11.70s`

Two mistakes were made writing this file and both are recorded because they are the reason the fixture looks the way it does: the register is a sibling of the tool, not its child (`TOOL_REL / "cubi-command-register.tsv"` made `mkdir` hit a file), and the fixture probed with the bare tool, which rewrote LF into the CRLF copy and looked like drift. Probing with `--check` instead is also the evidence that the comparison normalises line endings, since the copy it checks is CRLF.

## Measured output on this tree

```
$ node docs/qa/tools/v26-help-parity-audit/extract-cubi-commands.mjs --check
CHECK OK: docs/qa/tools/v26-help-parity-audit/cubi-command-register.tsv matches the registry - 133 commands, 24 families

$ node docs/qa/tools/v26-help-parity-audit/extract-cubi-commands.mjs --verify-everything
usage: node docs/qa/tools/v26-help-parity-audit/extract-cubi-commands.mjs [--check]
refusing unknown argument(s): --verify-everything
exit 2

$ # registry carries one command the register does not
CHECK FAILED: <throwaway-tree>/docs/qa/tools/v26-help-parity-audit/cubi-command-register.tsv no longer matches apps/web/src/workspace-toolbar-registry.ts
registry: planted.check-only	Planted		planted	command:planted.noop		no	yes	no
exit 1; cubi-command-register.tsv unchanged
```

## The parity document's numbers, then and now

| claim | at CB-34's head (document) | measured on `399839f07` |
|---|---|---|
| commands in the catalogue | 124 | **133** |
| families | 23 | **24** |
| placed in a family | - | 133 of 133 |
| carrying a `disabledReason` | 51 | **52** |
| `disabledReason: always(...)` | 7 | **4** - registry lines 279, 308, 460, 461 |
| `whenWindow(...)` | ("the remaining 44") | 46 |
| inline capability predicates | not counted | 2 |
| register column `has_disabled_reason` = yes | - | 53, because the column is `disabledReason \|\| active` |

The extra yes row is `display.panels` at `apps/web/src/workspace-toolbar-registry.ts:427`, which carries only an `active` predicate. The conflation is booked in the document rather than fixed there: changing the column would move CB-34's verdict rows, which are not this unit's to re-status.

Three commands the document listed as unconditional are no longer in that list, and this unit did not put them there: `dict.resource-codes` and `dict.project-codes` now reach `run("dialog.resource-codes")` / `run("dialog.project-codes")` (`workspace-desktop-shell.ts:3422-3423`) and `publish.web` reaches `run("tools.publish.site")` (`main.ts:4603`), all three with no disabled reason. What was measured is the registry line and the existence of a dispatch target; whether those surfaces behave as Help describes is their owning rows' claim in `toolbar-verdicts.tsv`.

## Diff, gates, bytes

```
47      17       docs/qa/CUBI_V26_TOOLBAR_PARITY_2026-12-02.md
47      3       docs/qa/tools/v26-help-parity-audit/extract-cubi-commands.mjs
1      0       docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md
140      0       tests/test_cubi_command_register_check.py

$ py -m pytest tests/test_cubi_command_register_check.py -q
4 passed in 11.70s

$ node --check docs/qa/tools/v26-help-parity-audit/extract-cubi-commands.mjs
(silent)
```

docs/qa/tools/v26-help-parity-audit/extract-cubi-commands.mjs: working copy CRLF 89, bareLF 0; git blob CR 0 (tool)
docs/qa/tools/v26-help-parity-audit/cubi-command-register.tsv: working copy CRLF 158, bareLF 0; git blob CR 0 (register)
apps/web/src/workspace-toolbar-registry.ts: working copy CRLF 578, bareLF 0; git blob CR 0 (registry)
docs/qa/CUBI_V26_TOOLBAR_PARITY_2026-12-02.md: working copy CRLF 339, bareLF 0; git blob CR 0 (parity doc)
tests/test_cubi_command_register_check.py: working copy CRLF 140, bareLF 0; git blob CR 0 (this gate)

## Reproduce

```bash
node docs/qa/tools/v26-help-parity-audit/extract-cubi-commands.mjs --check; echo $?   # CHECK OK, exit 0, no write
node docs/qa/tools/v26-help-parity-audit/extract-cubi-commands.mjs --bogus; echo $?      # exit 2, file untouched
py -m pytest tests/test_cubi_command_register_check.py -q
```

## Not claimed

No browser ran, no CI dispatch was spent, and no verdict row was re-statused. The gate runs where the repository's own runner collects `tests/` - `.github/workflows/ci.yml:50` is `python -m pytest -q`, which is what the `test (3.11/3.12/3.13)` legs execute - so this PR's own checks are the witness that the new file is collected. The five ledger passages were left as their authors wrote them, because line 3 owns this document and the coordination of the ledgers, not their rows. `help-online-preference-v26`'s renamed output, the 20 harnesses HS-002 pinned, and the 2 phantom rows HS-001 pinned stay open where they were.
