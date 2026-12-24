# HS-019 — F-KEY-MATRIX-STALE-CELLS: two keyboard rows were measured by hand, now they are derived

Witnessed offline 2026-12-24. Nothing in this unit launches a browser or boots the app: the free RAM on this machine is
under the boot gate and the park holds no built bundle. The measurement already existed — line 5's CI leg ran
`apps/web/e2e/print-letters-v26.mjs` to completion on run 51490654980 — and this unit's work was to make the generator
see it, so the register states the current reading instead of a thirteen-day-old one.

## 1. The finding, measured

`docs/qa/CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.tsv` is generated. Where the evidence and the committed register
disagree, `key-matrix-drift-provenance.mjs` decides per cell whether the committed text is carried (a hand correction
older than the tool's disposition) or refreshed (the tree moved and the tool knows). Read on the tree before this unit:

```
drifted cells: 84 across 18 rows; carried 84, refreshed 0 {"cubi_impl":11,"method":8,"precondition":8,"actual":17,
"evidence_basis":7,"divergence":17,"evidence":16}
carried prose comes from 11 commits: … 731b51630 2026-12-17 docs(CB-42): the print-letter rows, corrected from measurement
```

Twelve of those 84 cells — `cubi_impl, method, precondition, actual, divergence, evidence` × `ENG-KEY-K004`, `ENG-KEY-K005`
— came from one commit, CB-42, and quoted one artifact:
`docs/workspace/evidence/line5-print-letters-v26-2026-12-11/print-letters-v26.json`, `testedCodeSha edcd33637`,
bundle fingerprint `8b0fe101ce8ea952`. That was honest when it was written. It stopped being honest on the next merge:
the same two chords have since been re-pressed on a newer head by the CI leg HS-017 booked into the E2E register
(`github-actions run 51490654980`, `gitHead 089a315d3`, bundle `08e01ae6a6d8a835`, 8 scenarios, 0 failures), and the
generator — which is what a clean checkout runs — still derived the 2026-12-01 stage-41 reading:

```
ENG-KEY-K004 actual :: menu opened by Alt+F: yes | row on U: none | "Page Setup" is modelled as file.settings on E | …
ENG-KEY-K005 actual :: menu opened by Alt+F: yes | row on S: file.save-layout | "Print Setup" is modelled as … | …
```

So the register was right only because a carry made it right, and the moment anyone regenerated without the carry it
would have been wrong in a way that *looks* like the product regressed. Same shape as CB-42's harness drift and
HS-018's citation coverage: something true, kept true by a copy nobody re-derives.

## 2. Claims, sources, witnesses

| claim in this unit | source | witness |
| --- | --- | --- |
| the two rows' measured cells now name the leg that measured them | regenerated `actual`, `method`, `evidence` for K004/K005 | `test_the_print_rows_quote_the_leg_that_measured_them` |
| nothing measured still quotes the old bundle or head | cells carry `run 51490654980`, `089a315d3`, `08e01ae6a6d8a835`; `8b0fe101ce8ea952` survives only where it is explicitly marked superseded — the JSON's `_provenance.supersedes` and the `superseding …` clause of the disposition cite | same test, `OLD_BUNDLE not in method+actual+evidence` |
| the old reading is labelled, not deleted | `actual` splits at ` | older stage41 reading, superseded by this leg:` | `test_the_fresh_reading_supersedes_the_old_one_in_writing` |
| the cells are derived, not carried | `KEY_MATRIX_NO_OVERRIDES=1` regeneration into a temp directory equals the committed register on all seven measured columns of both rows | `test_the_two_rows_are_derived_from_evidence_rather_than_carried` |
| twelve hand cells left the carry file | `key-matrix-overrides.tsv` 82 → 70 rows; provenance: `70 carried cells across 10 commits` | `node …/key-matrix-drift-provenance.mjs --verify` after the commit |
| a hand cell restoring the old reading is caught | planted carry in a temp stage makes `--check` exit non-zero naming `ENG-KEY-K004`, and removing it restores green | `test_a_carry_back_of_the_old_bundle_is_caught_by_the_gate` |
| the new `note` trail cannot write a verdict | K004 publishes `verdict from the live leg in the evidence column, not from this note`; K026/K053 — disposition rows the generator proves — still publish an empty divergence | `test_a_note_trail_cannot_write_a_verdict` |
| the witness is openable, not a filename | `docs/workspace/evidence/v26-keyboard-parity-2026-12-01/stage43/print-letters-family.json`, 469 lines, `git ls-files`-verified in the test | HS-018's `evidence-citation-unresolvable` rule, applied to the keyboard register |

## 3. The mechanism

`stage43/print-letters-family.json` is a verbatim subset of the run artifact, assembled by script rather than by hand:
`_provenance` names the run, the job, the artifact path inside it, the contract, `gitHead`, `testedCodeSha`,
`capturedAt`, the bundle fingerprint, the scenario tally and the zero counts for exceptions/console errors/API failures;
`scenarios` keeps the fields S1–S8 measured; `records` holds one entry per chord the generator is allowed to read a
verdict from (`Alt-F, U`, `Alt-F, S`). Every number in the register traces to one of those fields, so a reader can
`gh run download 51490654980` and diff the artifact against the committed subset.

`build-key-matrix.mjs` gains `printFamilyBySeq`, keyed by the same normalized sequence form the submenu re-run already
uses. When a record covers a row, six cells come from it and the derivation's own verdict is replaced by
`familyVerdict`: `in_app_surface_raised: false` → `PARTIAL / SURFACE_NOT_IN_APP` (K005: the chord dispatches
`file.print`, the counter moves 0→1→2→3, and no CUBI dialog answers a promise Help words as "select a printer and
define printer properties"); otherwise `helpMatch` decides, which is what makes K004 `VERIFIED` from the leg instead of
from a register note. Rows no record covers are byte-identical to before — the diff touches exactly two register rows.

`applyDisposition` keeps its rule that live execution outranks any register note, and gains the one thing that rule
used to discard: a disposition may now define `note`, which attaches an authority trail (`code`, the note, `cite`, and
a sentence saying the verdict came from the evidence column) to a row the generator already proved. It is opt-in per
disposition — K004 is the only one that defines it — so it cannot re-status anything and cannot add prose to rows it
did not attach to.

## 4. What landed

- `docs/workspace/evidence/v26-keyboard-parity-2026-12-01/stage43/print-letters-family.json` — new, tracked witness.
- `docs/qa/tools/v26-help-parity-audit/build-key-matrix.mjs` — the family loader (`stageFile`, so an older stage is
  still found on a partial checkout), the four cell builders, `familyVerdict`, the `note` branch, and K004/K005
  dispositions re-pointed at the leg. K005's static claims were re-measured here rather than inherited: `"printer"`
  appears in ten lines of `apps/web/src` across eight files (four in test modules; the product ones are
  `workspace-desktop-shell.ts:1391`, `workspace-toolbar-registry.ts:407` and `:409`,
  `workspace-command-help.ts:158`, `workspace-command-icons.ts:70`, and the shipped dialog note at
  `workspace-dialogs.ts:4086` which the leg read back), `printerName`/`selectPrinter` score zero, and
  `src/construction_pm` scores zero. The line numbers CB-42 quoted (`shell.ts:1173-1184`,
  `toolbar-registry.ts:356-366`, `dialogs.ts:3529`) have moved and are no longer asserted.
- `docs/qa/CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.tsv` / `.md` — regenerated; two rows changed, status census
  unchanged at 136 rows / 97 VERIFIED / 29 DOCUMENTED DIVERGENCE / 10 BLOCKED.
- `docs/qa/tools/v26-help-parity-audit/key-matrix-overrides.tsv` — 12 cells removed (82 → 70), and the file is now
  exactly what history implies rather than edited by hand to match.
- `tests/test_key_matrix_print_family.py` — the five tests above.

## 5. Verification

```
node docs/qa/tools/v26-help-parity-audit/build-key-matrix.mjs --check
  CHECK RESULT GREEN written=0 compared=3 eol_only=0
node docs/qa/tools/v26-help-parity-audit/key-matrix-drift-provenance.mjs --verify
  PROVENANCE VERIFIED … 70 carried cells across 10 commits, each named to a commit that touched the
  register on the date its note states
CI=true py -3 -X utf8 -m pytest tests/test_key_matrix_print_family.py tests/test_key_matrix_check.py \
    tests/test_matrix_row_shape.py -q
  36 passed
CI=true py -3 -X utf8 -m pytest tests/test_register_run_claim_gate.py tests/test_e2e_harness_register_census.py -q
  40 passed
node docs/qa/tools/v26-help-parity-audit/register-run-claims.mjs --check
  register 138 rows, 122 citations, 117 distinct runs, 47 rows cite no run, 0 cited runs absent from the map
  9 claims, 0 rows refusing          (this park branches before HS-018's five evidence claims)
```

The E2E register's `print-letters-v26` row and the keyboard matrix's two rows now cite the same run, which is the
agreement `tests/test_e2e_harness_register_census.py` keeps honest.

## 6. What this does not claim

It does not re-run anything: `089a315d3` was line 5's tested head, and a squash merge means it is not an ancestor of
`main`, so the register names the run and the artifact rather than implying the reader can `git show` that head. The
leg is cited the way HS-018 requires — `github-actions run 51490654980 (line5-browser-witness)` plus a tracked file a
reader can open — never as a bare artifact name.

K005 stays BLOCKED. Help's Print Setup row promises a printer chooser, CUBI hands the pass to the browser's sheet, and
the charter's conservative path is to record the divergence with the two costed options rather than ask the owner to
decide inside an audit unit.

The other 70 carried cells are other units' hand corrections — CB-18, CB-20, CB-22, CB-26, CB-27, CB-32, TOOLS-002,
CB-66 and the rest — and remain owned by the provenance tool, which still refuses a carry newer than the tool's own
disposition. This unit closed the two rows whose witness had moved, not the carry mechanism.
