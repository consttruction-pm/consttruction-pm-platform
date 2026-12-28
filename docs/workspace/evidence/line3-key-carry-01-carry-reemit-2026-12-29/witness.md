# KEY-CARRY-01 — the key-matrix carry is re-emitted on landed main so its provenance columns name reachable commits

Working branch `line3/key-carry-01-provenance`, cut by fast-forwarding PUB-001d's branch to `origin/main` =
`057f49c20` (the #2896 / KB-06 squash). `git rev-list --count origin/main..HEAD` = 0 commits at the cut, and
`merge-base --is-ancestor origin/main HEAD` is rc=0, so this unit's single commit sits directly on main. Register row
**D-742**. This pack holds the log the row's figures come from.

## What ships

- Content: `docs/qa/tools/v26-help-parity-audit/key-matrix-overrides.tsv` — 35 of its 43 rows re-attributed, in the
  `source_commit` and `source_note` columns only.
- Booking: `docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md` row D-742.
- This folder: `logs/gates-key-carry.log` (blocks K1, K1b, K3, K3b, K4, K5, K6).
- No product code, no `src/` file, no workflow, no exceptions entry, no §2.1 cell.

## The defect, as main carries it

`key-matrix-drift-provenance.mjs --verify` on `057f49c20` exits 1:

    drifted cells: 43 across 12 rows; carried 43, refreshed 0
    {"cubi_impl":4,"method":4,"precondition":4,"actual":11,"divergence":10,"evidence":10}
    PROVENANCE_UNREACHABLE_COMMIT docs/qa/tools/v26-help-parity-audit/key-matrix-overrides.tsv
    names 6512b6bbe in 35 cells and HEAD cannot reach it - the signature of a squash-merge

The blamed object exists (`git cat-file -t 6512b6bbe` = `commit`, committed `2026-12-29T00:27:45+03:30`, subject
`docs(qa): regenerate the keyboard register from the adjudicated Enterprise family`), `merge-base --is-ancestor
6512b6bbe origin/main` is rc=1, `6512b6bbe..origin/main` is 1 commit (the squash `057f49c20`, single parent
`e846835f1da42de45258d55fc9eef59f02ffd364`), and the only ref containing it is
`remotes/origin/line5/kb06-enterprise-absence-2026-12-28`. Read back from the squash itself, the same commit ships the
carry at `41 62 docs/qa/tools/v26-help-parity-audit/key-matrix-overrides.tsv`.

This is the same class PUB-001d booked, re-instantiated larger by the unit that landed after it: the first pass of this
unit (block K1, on `e846835f1`) cleared 15 rows that named `8f8e0f22b`; #2896 then rewrote the file and shipped 35 rows
naming its own pre-squash head.

## The repair, as measured on this base (block K3)

    --emit on this base: rc=0 | EMITTED ... with 43 cells
    carry file: 43993 bytes / 43 rows -> 43949 bytes / 43 rows | sha256 dd38dcb270 -> 95a709f394
    naming 6512b6bbe before/after: 35 rows / 0 rows | header identical=True
    commits named before: 2a4ebced6 x6, 322631bf6 x2, 6512b6bbe x35
    commits named after:  057f49c20 x35, 2a4ebced6 x6, 322631bf6 x2
    differing lines 35 | columns that moved {'source_commit': 35, 'source_note': 35}
    columns untouched on every changed row ['field', 'prior_hash', 'row_id', 'text']
    git diff --numstat: 35 35 docs/qa/tools/v26-help-parity-audit/key-matrix-overrides.tsv
    --verify after the emit: rc=0 | PROVENANCE VERIFIED ... 43 carried cells across 3 commits
    second --emit rc=0 | 43949 bytes -> 43949 bytes | byte-identical to the first emit=True

Each named commit is an ancestor of `origin/main` (rc=0) and touched
`docs/qa/CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.tsv` on the date its own note states:

    057f49c20 rc=0  35 rows  2026-12-29  KB-06: adjudicate the 17 Enterprise absences ...
    2a4ebced6 rc=0   6 rows  2026-12-28  line5 KB-05: twelve letter collisions adjudicated ...
    322631bf6 rc=0   2 rows  2026-12-28  feat(p6-codes): a code labelled Global is filed once ...

No cell text, fingerprint or verdict moves: the four identity columns are unchanged on all 35 rows, which is what lets
this unit claim it re-dated the carries rather than re-deciding them.

## The refusals still bite on the repaired file

`KEY_PROV_CONTROL=1 node key-matrix-drift-provenance.mjs --verify` exits 0 on the repaired carry:

    CONTROL unreachable_commit caught=true PROVENANCE_UNREACHABLE_COMMIT
    CONTROL absent_commit caught=true PROVENANCE_ABSENT_COMMIT
    CONTROL reachable_commit_not_accused caught=true
    PROVENANCE CONTROL PASS: all 3 planted carries were classified correctly

## Line-ending regime

The emit writes the file back LF: 43,949 bytes on disk, 0 CRLF, 44 bare LF — the same shape `origin/main`'s blob has
(43,949 bytes, 0 CRLF, 44 bare LF). The 43,993 bytes read before the emit are that blob plus the 44 CRs that
`core.autocrlf=true` restores on checkout; there is no `.gitattributes` in the tree. Line 5 books the file as LF at
`docs/qa/CUBI_V26_LINE5_CLOSURE_2026-12-20.md:1335`. This pack's log is written with CRLF records throughout — 154
CRLF, 28,533 bytes — and its 7 bare LF are kept as printed rather than normalised: four fall inside captured
`git status --porcelain` output, between its ` M` line and its `??` line, and three between a
`git diff --numstat` line and git's own `warning: in the working copy of ...` line. None of them is a leg that wrote
the wrong terminator; they are newlines that git itself emitted inside a block of captured output.

## Gates on the tree this repair leaves

    build-key-matrix.mjs --check  rc=0 | CHECK RESULT GREEN written=0
        (3 notes, all eol_only: 137 / 170 / 73 CRLF endings on disk vs the LF blob)
    line5-closure-census.mjs      rc=0 | keyboard=136 {"VERIFIED":91,"BLOCKED":21,"DOCUMENTED DIVERGENCE":24}
        context=193 search=52 toolbar=139 register=141 rows line-5 verified=51 partial=1
    LINE5_CENSUS_CONTROL=1        rc=0 | all planted falsifications caught=true
    lf-needle-audit --check       rc=0 | audited 1056 files, 0 findings (1 suppressed by exception)
    tests/test_key_matrix_check.py rc=0 | 36 passed in 451.16s, no FAILED line

Block K4 ran these gates on the row as first booked; block K5 re-ran every one that can read the register after the
KB-06f paragraph was added, and caught this unit's own seam defect (booked in the list below); block K6 takes the
register gates again on the bytes this commit carries.

## Line 5 reached the same repair independently

Seen on block K4's `git fetch origin --prune`: `origin/line5/kb06f-carry-provenance-main-2026-12-29` at `eda986232`
(committed `2026-12-29T01:52:03+03:30`, seven minutes after block K3 finished, merge-base with main still `057f49c20`)
ships `key-matrix-overrides.tsv` byte-identical to this unit's emit - 43,949 bytes each, sha256 `95a709f394` each,
`git diff` over that path between the two trees empty - and adds a README paragraph describing the same
attribution-only shape. Two independent `--emit` runs of line 5's instrument on the same base agreeing byte-for-byte is
the strongest available evidence that the carry is a derivation rather than a hand-edit. Whichever of the two lands
first leaves the other's carry diff empty rather than conflicting; the register gates on this pack's final text are
blocks K5 and K6 in `logs/gates-key-carry.log`.

## The CI half is an owner action and stays unapplied

`docs/qa/tools/v26-help-parity-audit/line5-key-matrix-repro.pending-2026-12-28.patch` adds `fetch-depth: 0` and two
provenance legs to `.github/workflows/line5-key-matrix-repro.yml`. `README.md:204-208` books it as unapplied and says
applying it is one owner action. This host's credential cannot push it: `gh auth status` prints
`Token scopes: 'gist', 'read:org', 'repo'` — no `workflow` scope — and `gh api -i /user` returned no scope header, so
the client-side print is the one booked. On this base the patch still applies cleanly: `git apply --check` rc=0,
workflow blob `9c6800575`, patch blob `316043bc7`. Until it is applied, `tests/test_key_matrix_check.py:482` and `:499`
are the only legs that read this class, and both skip when `git rev-parse --is-shallow-repository` is true (`:486`,
`:514`) — which is exactly how #2878's carry stayed green on main.

## Legs named as broken, kept rather than deleted

- The first full `tests/test_key_matrix_check.py` run reported `1 failed, 30 passed in 589.93s` with `rc=143` and no
  output from `test_every_collision_refusal_is_proven_to_bite` (`tests/test_key_matrix_check.py:899`). That was this
  host's 600-second launcher cap killing node, not the tree refusing: the leg's own subprocess timeout is 1800 s
  (`:869`), alone on the same working copy it is `1 passed in 119.00s`, and uncapped the same file is
  `31 passed in 560.93s`. Both later runs are uncapped.
- Blocks K1 and K1b crashed inside their own tally comprehensions — `AttributeError` calling `.strip()` on lists, then
  an `IndexError` reading column 3 of a short line. K3 re-took both legs behind a `cells()` guard that requires 6
  fields; no figure is carried out of either crashed block.
- The first column-diff script searched the header for a column named `commit`, found none, fell back to index 4 and
  handed `source_note` prose to `git merge-base`, printing five `ancestor-of-HEAD rc=128` lines. Those lines stay in
  the log as a mis-invoked reading; the ancestry figures booked above are K3's, taken with `hdr.index('source_commit')`.
- Host trap worth repeating: `subprocess.run` turns text mode on whenever `errors=` is passed, so a byte read written
  as `text=False, errors='replace'` returns `str` and every `.count(b'...')` on it raises `TypeError`. The regime legs
  now call git with `capture_output=True, text=False` and nothing else.
- `--emit` was first attempted through a string-mangled tool path and died with `MODULE_NOT_FOUND` before writing;
  `git status` taken immediately after was clean, so nothing partial was left behind.
- Re-seating this row to add the KB-06f paragraph put a **second blank line above the rules divider**, and the register
  gates said so: `register-decision-numbers.mjs --control` exited 1 with `rules-divider-shape: does not bite (refused:
  none)` / `control 7 plants, 1 not biting`, and `tests/test_register_decision_numbers.py` was `2 failed, 9 passed` -
  `test_an_eaten_divider_seam_refuses` deleted a blank above the divider and the gate still exited 0, because the seam
  it policed no longer existed. K5's two failing legs are kept here as the measurement of that broken seam, not carried
  as a green figure; the divider is back to one blank line and block K6 re-took the register gates on the final bytes.
- K1/K1b measured `e846835f1`, which stopped being main's tip while they ran. Their 15-row figures are labelled in the
  log as what they measured; the row stands on K3's re-taken numbers.

## What does not move

The keyboard register's two artefacts are untouched in the working tree and the index; `git status --porcelain` before
the row was written is one modified path (the carry file) plus this untracked folder. Pins held: keyboard=136 as
91/21/24, context=193, search=52, toolbar=139, register=141 rows, line-5 verified=51 partial=1.

## Reproduce

    cd /d/Temp/line3-pub001d-wt
    node docs/qa/tools/v26-help-parity-audit/key-matrix-drift-provenance.mjs --verify
    node docs/qa/tools/v26-help-parity-audit/key-matrix-drift-provenance.mjs --emit   # rewrite the carry
    KEY_PROV_CONTROL=1 node docs/qa/tools/v26-help-parity-audit/key-matrix-drift-provenance.mjs --verify
    node docs/qa/tools/v26-help-parity-audit/build-key-matrix.mjs --check
    node docs/qa/tools/v26-help-parity-audit/line5-closure-census.mjs
    py -3 -I -u -m pytest -q -p no:randomly tests/test_key_matrix_check.py   # ~8 min; do not cap under 600 s
    git apply --check docs/qa/tools/v26-help-parity-audit/line5-key-matrix-repro.pending-2026-12-28.patch

The battery scripts are `D:/Temp/kc1.py`, `kc2.py`, `kc3.py`, `kc3b.py`, `kc4.py`, `kc5.py`, `kc6.py`; the row wrapper
is `D:/Temp/kwrap.py`, the re-seat is `D:/Temp/reseat742.py`, and the figure settle is `D:/Temp/kcsettle.py`.
