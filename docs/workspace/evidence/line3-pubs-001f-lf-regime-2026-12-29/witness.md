# PUB-001f — the reports witness normalises its own Help read

The line-regime fence is left with no exception to name, and the repair taken is the shape the
fence itself recognises.

Working branch `line3/pubs-001f-lf-regime-2026-12-29`, cut from landed main at
`317b541420bf0665ca23b78a6c0d90a7694d9080` (the #2899 / KEY-CARRY-01 squash), which is still `origin/main`
at the push. Register row **D-744**. Host facts the whole unit turns on: Windows 10.0.17763, Git Bash,
`core.autocrlf=true` at system scope, no `.gitattributes` anywhere in the tree, so a checkout of an LF blob
is a CRLF file here and an LF file on the runners.

## What this unit changes

- `tests/test_project_website_reports_v26.py` — one hunk pair inside `_help_line()`, 2 hunks / +9 -2 lines:
  the read is normalised (`.replace("\r\n", "\n")`) before `.split("\n")`, and the docstring says why.
  Its 28 test legs keep their names and their bodies.
- `tests/test_line_regime_needles_v26.py` — 7 hunks / +23 -10 lines: the intro sentence, the score leg
  (`test_the_tree_carries_none_of_the_three_claims_outside_named_exceptions` renamed to
  `test_the_tree_carries_none_of_the_three_claims`, now run with no `--except` in front of it), and the
  ratchet leg, which keeps its guard for a list that returns and asserts the empty state today.
- `docs/qa/tools/v26-help-parity-audit/lf-needle-audit.exceptions` — deleted. Blob `9bc27b2ee3`, 2,041 bytes,
  sha256 `4afa26c970`, one entry: the reports file this unit repaired at its source.
- `docs/qa/tools/v26-help-parity-audit/README.md` — 1 line for 1: the tool table's exception row now describes
  `--except=<list>` as the optional flag it is.
- `docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md` — row D-744, inserted above the rules divider.
- No product code, no `src/` file, no workflow, no §2.1 matrix cell, and `lf-needle-audit.py` itself is not
  in this diff at all.

## The claim, and the four shapes that decide it

`lf-needle-audit.py` refuses an instrument whose verdict can move with the checkout's line regime. Put its
`audit_file()` on four temp modules (block L2b): the cut's bare split answers
`[('bare-lf-split-on-raw-read', 6)]`; the normalised split answers `[]`; the regime probe answers `[]`; and
the repair the deleted exception list itself named - `.rstrip("\r")` on the returned piece - still answers
`[('bare-lf-split-on-raw-read', 6)]`, `rc=1` on the command line. That is why the shipped shape is the
normalisation: the fence clears a hazard at the split, not at the return, and a fix that the instrument would
go on refusing is not a fix.

The hazard between hosts, measured rather than described (block L4b): the blob is 2,904,274 bytes with 43,089
LF records, this checkout 2,947,363 bytes with 43,089 CRLF records and 0 bare LF; split three ways each gives
43,090 pieces. The cut's reader differs from an LF read on 43,089 of them and every difference is exactly one
trailing CR; the repaired reader differs on 0. Numbering does not move - the first line naming
`Project Website` is 942 and 12 lines name it, identically on the cut read, the repaired read and the runner
read - which is the property the helper exists to keep, since a `:NNNNN` citation in this repo means what
`grep -n` answers.

## Verdicts this unit must not move, and did not

Both suites that could notice ran four times (block L5), invoked the way CI invokes them
(`py -3 -u -m pytest -q` from the root; `-I` is not usable here because it implies `-E` and so drops the
`tests` package from the path):

| tree | pages.txt as | result |
| --- | --- | --- |
| cut | CRLF checkout | `40 passed in 170.99s`, rc=0 |
| cut | LF blob | `40 passed in 216.68s`, rc=0 |
| repaired | CRLF checkout | `40 passed in 320.38s`, rc=0 |
| repaired | LF blob | `40 passed in 378.81s`, rc=0 |

`pages.txt` was restored byte-identical (sha256 `5cd68317b6`) after each excursion, and the LF twin measures
2,904,274 bytes / 0 CRLF / 43,089 bare LF / sha256 `6977137f4b` - the blob exactly. The gate battery (L7)
then prints the pins: fence `audited 1056 files, 0 findings` and `3 claims, 0 refusing` with no `--except`,
`control 3 plants, 0 not biting`; `register-decision-numbers.mjs --check --base=317b54142` prints 73 row
headings, 73 distinct, max D-744, 0 duplicated, 0 malformed, 0 glued lead-ins, `7 claims, 0 refusing`, and
`base …: 72 headings, 0 lost here`; `--control` prints `control 7 plants, 0 not biting`;
`build-key-matrix.mjs --check` prints `CHECK RESULT GREEN written=0 compared=3 eol_only=3`; and
`line5-closure-census.mjs` still prints `keyboard=136`, `context=193`, `search=52`, `toolbar=139`,
`register=141 rows, line-5 verified=51 partial=1`.

## The register seam, read before pushing

D-744 is free on every open register line: #2897 carries at most D-742, #2882 carries main's D-743 plus its
own D-742, #2894 does not touch the file at all (`numstat` empty). Three-way `git merge-file` against each
(L6), base = merge-base with main: #2897 gives 1 conflicted hunk at the seam, where both rows insert above the
same `---`; #2882 auto-merges to 74 rows, max D-744; #2894 auto-merges to 73. So the numbers do not collide
and only the seam does, and whichever of #2897 and this lands second re-seats its row - the same shape
D-743's pack booked.

## The row as it ships

L8b measures the inserted block against the file on disk: `### D-744` at line 4782, the block ending on a blank
line at 4931, the single `---` divider at 4932, a blank at 4933 and `## Rules this register keeps for every
future unit` at 4934 - the divider being the last `---` in the file (23 of them). 150 lines, widest 99, none
over 99; the file goes 4,792 lines to 4,942 with its 1,408 over-99 lines unmoved, so the row keeps the shape
gate's column budget without touching anyone else's. The whole file is 424,766 bytes / 4,942 CRLF records / 0
bare LF / sha256 `1883862a55`; 73 row headings, 73 distinct, max D-744, and no heading the cut carried is
missing. The row's only non-ascii characters are `§`, the em dash and the ellipsis; no booking marker survives
in it. The four other paths come out at 45,315 bytes / 959 CRLF (reports witness), 12,893 / 260 (fence test),
53,429 / 473 (README), all 0 bare LF, and the deleted exceptions blob at 2,041 bytes / object `9bc27b2ee3` /
sha256 `4afa26c970` names exactly one entry.

## Legs named as broken, and kept here rather than deleted

- Two attempts at the pytest matrix died at collection with `ModuleNotFoundError: No module named 'tests'`
  because `py -3 -I` implies `-E`, which ignores `PYTHONPATH`. Fixed by invoking the legs as CI does.
- The first hazard probe imported the test module outside pytest and resolved `construction_pm` through this
  host's editable install at `D:\CUBI\Documents\GitHub\cubi-served-main` instead of this worktree, dying on
  `ImportError: cannot import name '_ComposedWebsiteReports'`. The claim needs no application code, so L4
  measures it on the bytes.
- L4's line `pieces where the repaired reader differs from a Linux LF read: 43089` is mislabelled by its own
  expression: `sum(a != b.rstrip("\r"))` compares the cut pieces to the repaired ones. The between-hosts
  figure is L4b's, and L4 stays in the log as the diagnosis.
- `register-decision-numbers.mjs --check` without `--base` prints `NOT RE-MEASURED: decision-row-lost-from-base`
  on a partial clone; the readings above are taken with `--base=317b54142`, which is what closes that leg.
- L8/B5 prints `row block: widest 4634`, but its expression is `max(len(x) for x in the whole file)`: 4,634 is
  a pre-existing line outside this row. L8b measures the row itself - widest 99, 0 lines over 99 - and the
  file, where the over-99 count is 1,408 on the cut and 1,408 now. L8 stays in the log as printed.

## What this pack does not claim

That a verdict ever moved: 31 call sites take the piece whole, every joined-range needle was matched on both
regimes, and the four-way run above agrees. The repair buys an invariant - after it, the verdict cannot move -
and that is the only claim this unit books.

## Inventory

- block L0+L1 — from `kf-base.txt`: 2762 bytes, widest line 158, sha256 f330dbff07
  pre-repair baseline: fence legs on the cut, the two suites as the cut had them, and both again against pages.txt materialised as the LF blob
- block L2 — from `kf-legs.txt`: 8280 bytes, widest line 314, sha256 e6662f88ae
  what the repair changes, counted on def boundaries: legs, bodies, hunks, +/- lines
- block L2b — from `kf-plant.txt`: 1646 bytes, widest line 108, sha256 9645dd05fe
  four reader shapes through audit_file() and through --file=, including the rstrip repair the exception list named
- block L3 — from `kf-after.txt`: 3246 bytes, widest line 235, sha256 da0f8fc237
  the repaired tree: fence --check/--control, the single-file and directory probes, the plant probe, both suites on CRLF and LF reads
- block L4 — from `kf-l4.txt`: 1038 bytes, widest line 82, sha256 52a2a94726
  first pass at the hazard on the bytes plus the tree state; its one labelled figure is corrected in L4b and named as such
- block L4b — from `kf-cr.txt`: 1359 bytes, widest line 118, sha256 faabe52a37
  the cut reader and the repaired reader against an actual LF read, piece by piece
- block L5 — from `kf-pytest.txt`: 2266 bytes, widest line 217, sha256 2fb44550a7
  the four pytest readings and the byte identity of every pages.txt excursion
- block L6 — from `kf-seam.txt`: 2248 bytes, widest line 112, sha256 c92dfa61e0
  the register seam against #2897, #2882 and #2894 by git merge-file
- block L7 — from `kf-final.txt`: 5990 bytes, widest line 204, sha256 f203e660c3
  the gate battery on the tree this unit ships: fence, register gates, key-matrix pins, the tracked legs, the Help census
- block L8 — from `kf-shape.txt`: 2790 bytes, widest line 188, sha256 cff7194ec7
  the same shape claims re-taken on the register text after the last substitution
- block L8b — from `kf-row-measure.txt`: 3080 bytes, widest line 164, sha256 755103d04e
  the row-scoped census: block span, width, numbering, the four surviving byte censuses, and the deleted blob

The log these blocks are copied into verbatim is `logs/gates-lf-regime.log`: 38873 bytes,
557 CRLF records, 0 bare LF, sha256 6f132efbdc.
