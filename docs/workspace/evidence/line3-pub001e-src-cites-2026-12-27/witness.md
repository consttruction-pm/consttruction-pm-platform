# PUB-001e — every Help line citation inside `src/` is resolved against the tree; PR #2861

Unit branch `line3/pub001e-cite-coverage`, off main `5f254473c` (merged into the branch as `3500692c7` so the
gate runs on the tree it lands on), decision register **D-730**, discharging the residue D-728 booked:
«HS-018's gate resolves the register's citations against the tree, and nothing yet does that for the ones in
`src/`, which is why this drift survived PUB-001's landing. Booked as PUB-001e.»

## What ships

- Gate: `docs/qa/tools/v26-help-parity-audit/src-citation-coverage.mjs`.
- Pinned class: `docs/qa/tools/v26-help-parity-audit/src-citation-anchors.json` (57 ids).
- Test: `tests/test_src_citation_coverage.py` — 17 legs, `17 passed in 111.24s`.
- Repairs: `src/construction_pm/ai_action_decision_tools.py`, `src/construction_pm/http/project_lifecycle_routes.py`,
  `src/construction_pm/project_schedule_settings_repository.py`, `src/construction_pm/project_website.py`
  (`4 files changed, 12 insertions(+), 10 deletions(-)`).

## What the gate measures on the tree it lands on

    files 38 carriers 64 cites 140 anchored 83 unanchored 57
    baseline pinned 57 today 57 grown 0 shrunk 0
    broken cites 0
    GREEN: every anchored src citation resolves, and the unanchored class is exactly the pinned set

A *carrier* is a run of text in shipped source that holds a Help line citation, in one of three shapes measured
on this tree: a module or class docstring, a `#` comment run, and a **citation shipped as data** — a quoted string
on a code line, e.g. `HELP_VENDOR_CITATION = "docs/reference/help/engineering-v26/pages.txt:40240-40241"`. A
citation is *anchored* when the carrier writes a printed-page claim or a Help quotation beside it (attribution gap
≤ 90 characters, refused across a sentence break); a page claim attaches to its nearest citation and a quotation to
every citation beside it. Every other citation is *unanchored*, and the unanchored set is pinned as a multiset of
`file:book:cited-line` ids so that it can only change by an owner-visible re-pin.

Line numbers are resolved on **LF**, because that is the split the shipped numbers were written against. Measured
on `docs/reference/help/engineering-v26/pages.txt`: `split("\n")` gives 43090 lines and `splitlines()` gives 43904,
a difference of 814 form feeds — that gap is the mechanical cause of every stale citation this unit found, and it is
why the gate reads the corpus with the LF split and refuses a citation whose line is empty.

## What the gate refused before it was ever green (four carriers, all in shipped source)

1. `ai_action_decision_tools.py` wrote "accepts exactly three verbs `(:584)`" and "the status each verb writes onto
   the approval row `(:617)`". Those numbers are lines of `enterprise_workbench_http.py`, not of Help. Read as Help
   lines, `:584` is a line holding nothing but a carriage return (so the citation lands on a blank line, which the
   gate names outright) and `:617` is `Assign an issue to an activity` — Help's issue-assignment step, not an
   approval row. Both now read `(enterprise_workbench_http.py:584)` and `(enterprise_workbench_http.py:617)`.
2. `http/project_lifecycle_routes.py` cited `pages.txt:16700-16701` for the step it quotes as starting
   "Choose Tools, Issue Navigator". Measured: `:16700` and `:16701` are the two empty lines under the step, and the
   step itself is `:16699` — `1. Choose Tools, Issue Navigator.` The cite now names `:16699`.
3. `project_schedule_settings_repository.py` said the Calculations-tab passage is "printed p.13 of 79" at
   `pages.txt:39727-39736`. Measured: the block runs from the footer `13 of 79` at `:39693` to the footer
   `14 of 79` at `:39748`, so `:39727` — `Link Planned or Budget and At Completion for not started activities` —
   sits on printed page **14** of 79. The claim now says 14, and the gate's `cite-page-claim-wrong` leg is what
   proves it.
4. `project_website.py:38` wrote "the Graphics step (`:22839`) and the Reports step (`:22841`) of printed p.3 of 5".
   One page claim sits beside two citations, and the gate attaches a claim to its nearest citation only, so
   `:22841` was verifiable and `:22839` was not — an unanchored citation carrying a claim nobody could resolve. The
   carrier means both steps to hold the page, so the repair writes it that way: each citation gets its own
   "printed p.3 of 5", which is what the corpus foots that block with (`Page 3 of 5` at `:22887`, covering
   `:22833-:22887`).

## Two blind spots the repairs exposed in the scanner, and one in the ratchet

- A fenced block inside a docstring used to end the carrier search, so a citation written after a code sample in the
  same docstring was never judged. The scanner now tracks the fence phase inside a carrier.
- Citations shipped as **string constants** on a code line were not carriers at all, because only docstrings and
  comment runs qualified. That class is what the third carrier shape above now judges; `tests/test_src_citation_coverage.py`
  pins it with a module whose Help numbers are constants, and asserts both a passing case and
  `cite-out-of-range` / `cite-lands-on-a-blank-line` for constants aimed wrong.
- The pinned identity was originally the carrier's *address*, so an unrelated commit that added one line above a
  carrier reported one growth and one shrink for a citation nobody touched (measured on
  `deployment/production_runtime.py`). Ids are now citation identities compared as multisets: line shifts stop
  churning the class, and a citation legitimately named twice — three files do this today, `global_change_api.py:engineering:3030`
  three times and `http/project_lifecycle_routes.py:engineering:23396` and `p6_earned_value_read_model.py:engineering:40242`
  twice each — pins twice instead of collapsing to one.

## Controls that bite

The gate refuses a vacuous green: it exits RED when the scan finds no carriers, no citations or no anchored class,
and the 17 test legs each assert a *named* finding rather than an absence of failure — `cite-lands-on-a-blank-line`,
`cite-out-of-range`, `cite-page-claim-wrong`, `cite-corpus-unqualified`, `cite-quote-absent`, `cite-reversed`,
`unanchored-new`, `unanchored-gone`, plus the ratchet-stability leg that edits a file above a carrier and demands
`grown 0 shrunk 0`. Two legs are coverage assertions over the gate itself: 85 of its judgement lines (floor 80) are
exercised by the fixtures, and the constant-carrier class is asserted at ≥ 5 lines, so a future refactor that drops
a judgement cannot keep the suite green by dropping the test.

## What this unit does not claim

It does not claim the 57 unanchored citations are correct — it claims they are *pinned*, and that any change to
that set is a re-pin a reviewer sees. It does not claim coverage of `tests/`, `docs/qa/` or `apps/`: the scan is
`src/`, which is where D-728's drift lived, and the register's own citations stay under HS-018's
`register-evidence-resolve.mjs`. It does not move a matrix row: register row 129 stays `WIRED_WRITE` for the
reasons D-728 lists — the per-element scheme customizer (PUB-001d), the publish-directory divergence D-706, and
the browser leg — and this unit touches none of them. No witness is booked here; every number above is a
measurement CI re-runs on the tree, not a prose attestation.
