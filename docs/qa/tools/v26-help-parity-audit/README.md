# V26 Help-parity audit instruments

These are **audit-only** scripts. They are not product code, they are not imported by the app, and
they are not part of any CI job. They exist so that the rows in
`docs/qa/CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.md` / `.tsv` can be re-derived from the same
runtime, and so a reviewer can see exactly how each verdict was produced. Nothing here modifies the
repository's own `apps/web/e2e/*-v26.mjs` specs.

All paths assume they are run from the audit working directory with the repository checkout at
`repo/`. Raw output is committed under
`docs/workspace/evidence/v26-keyboard-parity-2026-12-01/`.

| script | purpose | output |
| --- | --- | --- |
| `probe-v2.mjs` | one Chrome, six phases: bilingual shortcut-search passes (`PHASE=search`, `PASS=default\|en\|en-reload\|fa-reload`, `CHUNK=1\|2`), direct-chord probes (`PHASE=keys`), English menu model + 19 Alt-cascade probes (`PHASE=en`), the right-click sweep (`PHASE=ctxmenu`, `REDO_CTX=<ids\|all>`) that opens all 18 surfaces, inventories every row including flyout children, then clicks each row and diffs the workspace, and a selection-controlled re-run of one flyout (`PHASE=assign`, `ASSIGN_LETTERS=rocps`) that re-establishes the row selection before every letter so a child row's disabled state can be attributed to the gate rather than to the previous probe, and a toolbar-reset diagnostic (`PHASES=resetfam`) that walks hide → family menu → Reset Toolbar on the two rail surfaces and records each step's rail, menu inventory and persisted preference | `stage23b/*.json`, `stage23b/*.tsv`, `stage33/context-menus.json`, `stage33/assign-cascade.json`, `stage38/reset-family.json`, `*-DONE.json` markers, `fatal-*.txt` |
| `probe-reach.mjs` | capture-phase + bubble-phase `keydown` listeners; decides `BROWSER_OWNS_KEY` / `CUBI_HANDLES` / `SEEN_NOT_HANDLED` for each chord and for each documented Alt-cascade | `reach/reach.json`, `reach/reach-cascades.json` |
| `probe-context.mjs` | precondition-controlled re-test: the Edit family with one activity row selected, the New/Open/Undo/F9 family with a grid cell focused, F10 with an editor open; records the runtime shortcut dialog rows (27, with 9 unavailable) and intercepts native dialogs through `Page.javascriptDialogOpening` | `context/*.json` |
| `ctx-anchors.cjs` | resolves a Help phrase in `docs/reference/help/engineering-v26/pages.txt` to the chapter-relative printed page the matrix cites, so every citation is re-checkable from the text layer instead of from memory | console table (pinned into `build-context-matrix.mjs` and the matrix) |
| `build-context-matrix.mjs` | turns `stageNN/context-menus.json` into the right-click matrix: one row per menu item with icon, enabled/disabled state, the gating condition the app states, the real execution result and one of the six audit statuses; adds the Help-documented items that have no canonical CUBI contract as `DOCUMENTED DIVERGENCE` instead of dropping them | `docs/qa/CUBI_V26_CONTEXT_MENU_MATRIX_2026-12-01.tsv` / `.md` |
| `run-probe-serial.sh` | serialized driver. The host has ~3.2 GiB free RAM and two concurrent headless Chromes make CDP return `DevTools socket closed`, so this runner never starts a second browser: it waits for an idle slot, retries a phase up to four times, and kills only its own `node`/`construction_pm.preview`/`chrome --headless=new` processes | - |
| `analyze-stage1.mjs` | joins the batch suite log with the isolated per-spec logs and the specs' own JSON artifacts, extracts scenario-level PASS/FAIL/SKIP, and attributes each failure to a test-side or product cause | `stage1-status.tsv/.json/.md` |
| `build-key-matrix.mjs` | joins `help-key-register.tsv` (Help side) with `cubi-shortcut-catalogue.tsv` (static side) and every runtime probe, assigns one of the six audit statuses per row, applies the tracked carry file, and emits the keyboard matrix | `matrix-keys.tsv`, `matrix-keys.md`, `CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.{tsv,md}`, `key-audit-v26/search-matrix.tsv` |
| `key-matrix-overrides.tsv` + `key-matrix-notes.md` | the two hand inputs of the keyboard register: per-cell corrections newer than the committed evidence (each naming the commit that measured it, plus a hash of what the generator produced then) and the paragraphs the `.md` header prints | read by `build-key-matrix.mjs` |
| `key-matrix-drift-provenance.mjs` | regenerates the register in raw mode into a temp dir, blames the committed rows against the tool's `ROW_DISPOSITIONS` spans on one clock (committer dates), and decides per cell whether to carry the hand text or refresh it from the tree; `--verify` then asks git that every named commit exists, touched the register, and carries its own stated date | `key-matrix-overrides.tsv`, console verdict |
| `key-collision-claims.tsv` + `key-letter-collision-audit.mjs` | KB-05's half of the keyboard register: one hand-authored row per `BLOCKED_LETTER_COLLISION` stating, in columns, the letter Help really presses, the row that answers it today, where the documented command sits, whether it is reachable lettered elsewhere, which letters the menu leaves free and whether both personas agree - and an auditor that re-derives every one of those facts from `help-key-register.tsv` and the cascade dump the row cites, refusing on 13 collision shapes plus 8 register shapes (pass 2 asks all 136 rows whether their `evidence_basis` describes the evidence the row carries). Knobs: `CUBI_REPO`, `KEY_COLL_REGISTER`, `KEY_COLL_CLAIMS`, `KEY_COLL_OUT_DIR`, `KEY_COLL_EVIDENCE` (moves what is measured, never what is cited), `KEY_COLL_CONTROL=1` (19 plants, 2 of them falsifications that must stay green), `--check` | `key-collision-adjudication.tsv` (tracked), console refusals, exit code |
| `line5-closure-census.mjs` | counts line 5's four ledgers and its witness rows against the dispositions this census pins, so a row cannot drift out of its recorded state unnoticed; KB-05 added the collision set (the 12 ids, the register/claims/adjudication agreement, and the field-level rules of the decision table) so an unresolved collision republished as VERIFIED is a census failure | console census; `LINE5_CENSUS_CONTROL=1` plants 11 falsifications |
| `build-search-matrix.mjs` | regenerates the shortcut-search deliverable from the newest `search-<pass>-c<chunk>.json` per pass, pairing each query with its translation (and each chord with its case variant) so a verdict states which stage measured it; the file was hand-maintained before, which is how the pre-fix stage31 numbers survived two later passes | `CUBI_V26_SHORTCUT_SEARCH_MATRIX_2026-12-01.{tsv,md}` |
| `preflight-witness-hooks.mjs` | static pre-flight for any `apps/web/e2e/*-v26.mjs` witness: extracts the selectors, `data-*` pairs, command ids and API paths the harness asserts and checks each against `apps/web/src/*.ts` and the Python route modules, so a hook that a merge renamed is found before the RAM window rather than as a scenario failure inside it. Interpolated attributes (`data-desktop-menu="${menu.id}"`) are matched on their value token, an attribute painted only by a `dataset` assignment (`body.dataset.applyActualsHost = ""` → `[data-apply-actuals-host]`) is matched through that set, and a branch inside an OR selector is satisfied when any sibling resolves | console tally, exit 0 green / 1 stale / 2 unusable; `HOOK_CONTROL=1` exercises the dataset and Python-markup rules |
| `print-letters-drift-census.mjs` | register-side drift detector for the two print-letter rows (`ENG-KEY-K004`, `ENG-KEY-K005`): parses the absence sentence out of the committed row, re-measures the shipped Page Setup dialog from `workspace-page-setup.ts` + `workspace-dialogs.ts` + `workspace-desktop-shell.ts`, and requires a merged browser witness whose own scenario title names each control the row calls missing. Refuses to report when its scans collect too little, and calibrates itself in both directions, so it stays a regression guard after the row is corrected | console census; `CB42_ASSERT_RESOLVED=1` exits 1 while the row recites a filled absence |
| `monitor-thresholds-witness-carry-proof.mjs` | decides whether a `monitor-thresholds-v26` witness still describes a head: prints the `apps/web` tree hash, the harness blob and the dialog-module blob for the witnessed head and each later head, and refuses (`exit 1`) unless every head is identical. A checker that cannot say MOVED proves nothing, so one planted head whose served tree really changed is always read and must come back MOVED | console table; exit 0 carries / 1 moved |
| `ci-gate-reading.mjs` | reads the repository's own CI on a given head (`node ci-gate-reading.mjs <branch> <sha>`), greps the python legs' summary lines and the web job's per-leg tallies out of the job logs, records which ref each job actually checked out, and refuses when a leg is missing or prints no summary - so an absent number cannot be quoted as a passing one | `cb39-ci-gate.json`, `cb39-ci-gate.txt` |
| `monitor-thresholds-row-cites.mjs` | citation gate for the register row: parses every `file.ext:NNN(-MMM)` out of the committed row, resolves each basename in the tree at a given head, requires the quoted token inside the range, checks the printed-page footers the row claims, and re-measures the prose numbers (python tally, harness-file count, dialog-family count, evidence file counts, ancestor shas). `pages.txt` is deliberately ambiguous, so a Help citation must name its corpus or it is refused | console tally; exit 0 green / 1 findings |
| `monitor-thresholds-v26-evidence-summary.mjs` | generates the unit's witness document from the artifact alone (no typed numbers): refuses a run that is not clean, a `gitHead != testedCodeSha`, or an artifact whose head is not the pin, and derives the carry/gate section from `ci-gate-reading.mjs` output plus live tree hashes | `docs/workspace/evidence/monitor-thresholds-v26-2026-12-16/summary.md` |
| `cb39-plan.md` | the implementation plan this unit was built from: Help coordinates, the shell/dialog insertion anchors, and the three layers - layer 1 shipped, layers 2-3 are the backend window work the PARTIAL row records | reference only |
| `register-decision-numbers.mjs` | the register's decision-number and row-shape gate (D-737, D-740): `--register=<path> --base=<rev> --check` censuses every `### D-<n> ` heading, refuses a duplicated or malformed number, a number a merge ate, a divider seam that lost its blank, a bold lead-in paragraph glued to what precedes it, and a `### D-` row heading glued the same way; prints how many headings are separated and which claim it could not re-measure when the base ref or the exceptions file is not readable in a shallow checkout. `--control` plants one falsification per claim. Reached by CI through `tests/test_register_decision_numbers.py` | console census, exit code |
| `register-decision-numbers.exceptions` | the named list of row headings the gate scores but does not refuse - one `row-heading-blank: D-<n>` entry per glued heading another line owns, each with the commits that made it and the repair that would clear it. Named by row number, never by line, because the register grows at the bottom. A leg refuses an entry whose heading is no longer glued, so a carve-out cannot outlive the defect it names | input to the `row-heading-blank` claim |
| `lf-needle-audit.py` | the host line-regime fence (D-738, D-742): reads `tests/` by AST, follows a regime-preserving read (`read_bytes().decode()`, or any `open(..., newline=<str>)`) through the names it binds to a fixpoint, and refuses three claims - a `\n` needle that pins a line boundary, a bare `split("\n")` whose pieces keep a trailing CR, and a `\r\n` needle outside a regime probe. Since HS-036 the walk refuses on its own: a surviving finding, or a listed exception the walk covered and sheltered nothing, exits 1 unless `--report-only` is asked for, and `--check` is accepted and means nothing. `--control` plants one falsification per claim. Reached by CI through `tests/test_line_regime_needles_v26.py` | console findings, `--json=<out>`, exit code |
| `--except=<list>` | the optional named list of files the fence scores but does not refuse, each with the measurement that makes the exception honest and the owning PR; a leg refuses an entry that no longer suppresses a real finding. The list shipped with exactly one entry and PUB-001f (D-744) repaired that file at its source, so `lf-needle-audit.exceptions` is no longer in the tree and the fence scores 0 findings with nothing named. Since HS-037 (D-748) the flag is loud about its own reading: the list name resolves against `--repo` rather than the process cwd, and a list that reads `missing`, `unreadable` or `empty` prints `exception list: <status> (<path>)`, counts one refusal of its own, and exits 1 on a walk that found nothing - the state PUB-001f left every caller still naming this flag in. `--report-only` declines that exit and prints the condition unchanged, and `--control` plants one case per status, which takes the fence's own control census from 3 plants to 7. | input to `lf-needle-audit.py` |
| `pr-merge-ref-drift.mjs` | the landing-window check (D-741): `--landed=<sha> --head=<sha> --base=<sha> --merge-ref=<sha|ref> --check` asks, per path this branch owns, whether the tree the `pull_request` rollup scored is the tree that landed. Five claims - `landing-is-squash`, `merge-ref-parent`, `owned-path-blob-identity`, `shared-path-line-survival`, `base-is-ancestor` - and three verdicts: `SAFE`, `EXPLAINED` where a moved base is accounted for line by line, `REFUSED` where it is not. `--base` is the commit the branch was cut from, never `pull_request.base.sha`, and an unreadable merge ref refuses rather than passing. It must run before the merge button, because the platform deletes `refs/pull/<n>/merge` when the PR lands | console verdict, `--json=<path>`, exit code |

Three of these are not audit-only. `register-decision-numbers.mjs` and `lf-needle-audit.py` run in every
`test (3.11|3.12|3.13)` job through the two `tests/` files named above, so a regression in either one turns CI red
rather than quietly narrowing coverage. `pr-merge-ref-drift.mjs` cannot be reached that way: its subject is the PR's
merge ref, which the platform deletes the moment the PR lands, so CI runs only its twelve fixture legs
(`tests/test_pr_merge_ref_drift.py`) to prove the five claims still bite, and the judgement of a real landing belongs
to whoever is standing at the button. Three of those legs are the ones the tool could not pass against its own
landing: survival is counted whole line by whole line, because a re-wrapped paragraph leaves the line it deleted
inside a longer one, and reading that as a restored line refused a tree that was byte-for-byte the tree the tool had
rebuilt for it.

## Reproduce

```bash
# stage 2/3 probes (one browser job at a time - the driver enforces it)
bash run-probe-serial.sh

# stage 4 matrix. CB-65b made it reproducible from tracked inputs: it picks the highest committed stage
# that carries cascade evidence (stage41 today), then applies key-matrix-overrides.tsv and key-matrix-notes.md.
node build-key-matrix.mjs                      # writes the keyboard matrix + the search register in place
node build-key-matrix.mjs --check              # compares those against a clean regeneration, writes nothing
KEY_MATRIX_OUT_DIR=$TMP node build-key-matrix.mjs        # same bytes, redirected outside the checkout
KEY_MATRIX_NO_OVERRIDES=1 node build-key-matrix.mjs      # raw evidence output, nothing carried
node key-matrix-drift-provenance.mjs --emit    # rebuild the carry file from each cell's introducing commit vs a raw regen
node key-matrix-drift-provenance.mjs --verify  # prove each carried cell names the commit that wrote its text
STAGE_DIR=stage33 node build-key-matrix.mjs    # the pre-CB-65b pin, still honoured for a deliberate re-audit

# KB-05: the twelve BLOCKED_LETTER_COLLISION rows, adjudicated from the dumps they cite
node key-letter-collision-audit.mjs                    # reads register + help-key-register + stage dumps, 0 refusals
node key-letter-collision-audit.mjs --check            # proves the tracked key-collision-adjudication.tsv is derived
KEY_COLL_CONTROL=1 node key-letter-collision-audit.mjs # 19 planted falsifications, 1 must stay green
KEY_COLL_OUT_DIR=$TMP node key-letter-collision-audit.mjs   # emit the table outside the checkout
KEY_COLL_EVIDENCE=$DIR node key-letter-collision-audit.mjs  # re-aim at a copy/fresh stage root (controls; citations stay committed)
KEY_GUARD_CONTROL=1 node build-key-matrix.mjs          # 18 planted shapes on the cascade/label guard
KEY_GUARD_PROVE=1 node build-key-matrix.mjs            # 7 planted basis contradictions + a clean row that must stay silent

# KB-06: the seventeen MENU_ABSENT_BY_PRODUCT_DECISION rows, and the basis rules for all 136
node key-enterprise-absence-audit.mjs                  # reads register + claims + stage dumps + git, 0 refusals
node key-enterprise-absence-audit.mjs --check          # proves the tracked key-enterprise-adjudication.tsv is derived
KEY_ENT_CONTROL=1 node key-enterprise-absence-audit.mjs  # 29 planted falsifications, 3 must stay green
KEY_ENT_REGISTER=$F node key-enterprise-absence-audit.mjs --check   # a candidate register, e.g. under KEY_MATRIX_OUT_DIR
KEY_ENT_OUT_DIR=$TMP node key-enterprise-absence-audit.mjs         # emit the table outside the checkout
KEY_ENT_EVIDENCE=$DIR node key-enterprise-absence-audit.mjs        # re-aim at a byte copy of the stage root (controls)

# KB-07/KB-08: whether a reader can open each commit the register names
node key-head-claims.mjs --emit                # derive key-head-claims.tsv from the register, the run map and git
node key-head-claims.mjs --check               # the table matches, and no published cite is a dead commit
KEY_HEAD_CONTROL=1 node key-head-claims.mjs --check    # 12 planted cites in one register, written outside the checkout
KEY_HEAD_MATRIX=$F node key-head-claims.mjs --check    # judge a candidate register (e.g. under KEY_MATRIX_OUT_DIR)

# COV-04 / COV-05 / COV-06: can a reader open the file, and does the cited line hold the sentence quoted from it
node register-path-claims.mjs --emit              # ledgers + markdown; --claims --emit re-derives quoted-claims-live.tsv
node register-path-claims.mjs --check             # all three tables match, and no published cite is a dead path
node register-path-claims.mjs --check --ledgers   # one scope only (--md: prose, --claims: the quoted-sentence register)
KEY_PATH_CONTROL=1 node register-path-claims.mjs --check  # 8 ledger + 9 prose + 10 claims plants, outside the checkout
KEY_PATH_LEDGERS=$DIR node register-path-claims.mjs --check  # judge a candidate ledger set (what the control pass uses)
KEY_PATH_MD=$DIR node register-path-claims.mjs --check       # judge a candidate prose tree (same trick, prose side)
KEY_PATH_CLAIMS=$F node register-path-claims.mjs --claims --check  # judge a candidate claims register
KEY_PATH_TRACKED=$F node register-path-claims.mjs --check    # judge against a path list other than this tree's

# right-click sweep over the 18 surfaces, then its matrix
STAGE_DIR=stage33 PHASES=ctxmenu REDO_CTX=all node probe-v2.mjs
STAGE_DIR=stage33 node build-context-matrix.mjs   # writes CUBI_V26_CONTEXT_MENU_MATRIX_2026-12-01.{tsv,md}

# selection-controlled re-run of one Edit > Assign flyout: re-establishes the row selection
# before every letter, so a child row's disabled state can be attributed to its gate and not
# to the previous probe leaving a different window active
STAGE_DIR=stage33 PHASES=assign ASSIGN_LETTERS=rocps node probe-v2.mjs   # writes stage33/assign-cascade.json

# bilingual search: four locale passes (default, en, en-reload, fa-reload) x two chunks,
# then the deliverable. DRY=1 on the builder prints the tallies without writing.
STAGE_DIR=stage34 PHASES=search PASS=fa-reload CHUNK=2 node probe-v2.mjs
node build-search-matrix.mjs                # writes CUBI_V26_SHORTCUT_SEARCH_MATRIX_2026-12-01.{tsv,md}

# stage 1 suite classification, isolated per-spec re-run
bash "$WORK/run-isolated.sh" e2e-isolated/specs.txt
node analyze-stage1.mjs            # writes stage1-status.tsv/.json/.md
node build-stage1-doc.mjs          # writes docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.{md,tsv}

# before any witness window: does the harness still describe the merged sources?
node preflight-witness-hooks.mjs ../../../../apps/web/e2e/reports-cascade-v26.mjs   # exit 1 = do not run it yet

# CB-39 close-out instruments (all offline except the CI reader, which only calls gh)
node ci-gate-reading.mjs line5/cb39-monitor-thresholds-dialog-2026-12-16 <full-sha>
node monitor-thresholds-witness-carry-proof.mjs <gate-head> <landed-main>
node monitor-thresholds-row-cites.mjs <head-the-row-describes>
CB39_SHA=<witnessed-head> CB39_GATE_JSON=<dir>/cb39-ci-gate.json CB39_LANDED=<landed-main> \
  node monitor-thresholds-v26-evidence-summary.mjs ../../../../docs/workspace/evidence/monitor-thresholds-v26-2026-12-16/monitor-thresholds-v26.json

# does a verdict row still describe the shipped code? (no browser, no RAM)
node print-letters-drift-census.mjs                      # prints the census, exits 0 once it has collected it
CB42_ASSERT_RESOLVED=1 node print-letters-drift-census.mjs   # exit 1 while the register asserts a filled absence
```

`analyze-stage1.mjs` carries a `SPEC_ATTR` table: five scripts are attributed by reading the
assertion call site against the product source and the commit that moved it, because the assertion
text alone does not show whether the product or the spec is stale.

`build-key-matrix.mjs` carries a `ROW_DISPOSITIONS` table for the mirror case: a silent key can be a
bug or a recorded product decision, and the probe cannot tell. Each entry names the committed
document and line that decides it (retired command, missing surface, browser reservation, sequence
Help itself reuses) and re-statuses the row to `BLOCKED` / `DOCUMENTED DIVERGENCE` while keeping the
measured verdict in the divergence column, so nothing is quietly rewritten as if it had never failed.
`DRY=1` classifies and prints the tallies without touching the committed matrix.

**`build-key-matrix.mjs` could not be re-run to emit the committed keyboard matrix; CB-65b measured the drift and made
the run honest.** CB-42 recorded why it used to be unsafe: the runtime evidence lived in
`apps/web/e2e/artifacts/stage*/en-cascades.json`, which are untracked (`git ls-files apps/web/e2e/artifacts` = 0) while
the register header cites stage41, and no worktree on this box held stage41 - so `stageCandidates()` fell back to
whatever older stage directory the machine still had and the join silently degraded. Re-running the unmodified
generator over HEAD picked `stage23c` and emitted a different register: 136 rows rewritten on 6 cascades and 107 menu
items, 73 FAILED (64 of them `MENU_NOT_RENDERED`) where the committed register carries none - its tally VERIFIED 95,
BLOCKED 12, DOCUMENTED DIVERGENCE 29 - and the deliverable shrank from 180181 to 148658 bytes (the `.md` 61944 to
54869). That log is kept in `docs/workspace/evidence/cb42-print-letters-drift-2026-12-17/generator-regeneration-hazard.txt`.
The correction it forced was procedural: apply a keyboard correction twice, by counted anchors, once to
`ROW_DISPOSITIONS` in the generator and once to the emitted `.tsv`, each anchor required to hit exactly once.

CB-65b replaced that procedure with three tracked inputs and one instrument:

* **Stage discovery reads what is committed.** The cascade JSON for stages 23-47 is tracked under
  `docs/workspace/evidence/v26-keyboard-parity-2026-12-01/` (217 files on `a405608dd`, 193 of them JSON), so
  `stageCandidates()` scans that root as well
  as `apps/web/e2e/artifacts` and ranks by stage number (`stageRank`) instead of by what the machine happens to keep;
  a clean checkout announces `evidence stage: stage47 from docs/workspace/evidence/v26-keyboard-parity-2026-12-01
  (highest-numbered stage with cascade evidence)`, 203 cascades - stage47 being KB-04's re-stage of the 103 hot-key
  rows on a `19dfd040b` build. `stageFile()` then falls back through the
  older stages per file, which is how the search passes recorded in stage34 (52 rows) join stage23b's 20 instead of
  vanishing behind the chosen stage.
* **Hand text is an input, not a second write.** `key-matrix-overrides.tsv` carries, one row per cell, the register
  prose no committed stage JSON reproduces - each line naming the commit that measured it and a `sha1` of what the
  generator produced when it was captured - and `key-matrix-notes.md` carries the `.md`'s hand paragraphs. A row whose
  `row_id` or `field` does not exist, whose text is empty, whose commit is not a hex sha, or which repeats a pair aborts
  the run with `OVERRIDE_ERROR` and writes nothing, because a silently skipped carry reads as a repaired register.
* **Carried or refreshed is decided, not remembered.** `key-matrix-drift-provenance.mjs` regenerates in raw mode
  (`KEY_MATRIX_NO_OVERRIDES=1`) into a temp directory, blames `git log -L` over the committed register against the
  `ROW_DISPOSITIONS` spans read from `git blame HEAD` of the generator - both on committer dates, because a merge
  otherwise moves a cell across the boundary - and splits the drift. Measured on `d85a360f6`: **99 drifted cells across
  37 rows, 77 carried and 22 refreshed.** The 77 are prose a unit wrote after its witness, from 10 commits. The 22 are
  the tree measuring freshly: 19 `cubi_impl` cite lines that the toolbar-rail work moved in
  `apps/web/src/workspace-desktop-shell.ts` (`:1291` -> `:2466` and its neighbours, rows K115-K136), K136's divergence
  sentence, and `ENG-KEY-K037`'s divergence and evidence basis - the row `3cbc94f79` re-statused in
  `ROW_DISPOSITIONS` (Replace over the global-change engine, merged as PR #2351) without ever regenerating the artefact.
  K037 is the one refresh CB-65b judged rather than published: the regeneration turned it VERIFIED on merged code and
  tests, while the inventory's queue rule needs implementation + test + operational witness and the stage41 probe the row
  cites predates #2351 by a week. The disposition read `BLOCKED_MISSING_WITNESS` so the row stayed open on CB-66 and the
   pinned tally (96 VERIFIED, 11 BLOCKED, 29 DOCUMENTED DIVERGENCE) did not move.
  **CB-66 (2026-12-23) is the run that hold was waiting for.** github-actions run 51322411837 on `e6338947e` walked
  `apps/web/e2e/edit-replace-v26.mjs` scenarios 01-08 on the served preview - 8 pass / 0 fail, 0 apiFailures, 0 unclaimed
  noise - and committed the artifact at `docs/workspace/evidence/edit-replace-v26-ci-51322411837/`. The disposition now
  reads `RESOLVED_BY_CB66`, so the generator publishes the verdict, the citation and the basis; the five cells the walk
  measured (`cubi_impl`, `method`, `precondition`, `actual`, `evidence`) are newer than any stage JSON and are therefore
  carried in the same file, derived by `--emit` from the commit that measured them rather than typed. The tally moved with
  the witness to **97 VERIFIED, 10 BLOCKED, 29 DOCUMENTED DIVERGENCE**, and the census re-pinned to it.
  `tests/test_key_matrix_check.py::test_a_row_held_for_a_witness_is_held_by_the_tool_and_the_artefact` keeps both halves
  of that rule - the discharged row must be reproducible from the tool plus its carry, and a row still held for a surface
  nobody built (`ENG-KEY-K107`) must not be flippable by re-running the generator - and
  `::test_a_verified_row_cannot_cite_an_artifact_that_is_not_in_the_tree` refuses any VERIFIED row whose witness artifact
  is absent from the tree, with a planted missing directory as its negative control.
  `--verify` keeps the carry file honest afterwards: every named commit must exist, must be reachable from HEAD, must
  have touched the register, and must carry the date its own note states. **KB-04b (2026-12-28) added the reachability
  half, because "exists" and "is what the history implies" were not the same question.** #2878 squash-landed KB-04 as
  `a405608dd`, which rewrote the branch commit `31c3a145e` that 36 carried cells had been emitted against; the file
  verified against its own derivation on the branch and named a commit main had never received. `--verify` now says so
  by name - `PROVENANCE_ABSENT_COMMIT` when this clone has no such object, `PROVENANCE_UNREACHABLE_COMMIT` when it has
  one HEAD cannot reach, the squash signature - and on a shallow clone it prints `PROVENANCE NOTE shallow clone` instead
  of quietly skipping. `KEY_PROV_CONTROL=1` plants all three shapes against the committed file (unreachable, absent,
  reachable-and-must-stay-silent) through `KEY_PROV_OVERRIDES`, which points the tool at a copy outside the checkout so
  a falsification run cannot dirty the tree it attests.
* **The reconciliation is idempotent.** Run the same `--emit` after CB-65b's own commit lands on a tree merged with
  main, and the split collapses to **77 drifted cells across 17 rows, carried 77, refreshed 0**, with the carry file
  rewritten byte-for-byte (`git status --porcelain` on it is empty). The 22 refreshed cells were the tree catching up
  with itself, and they stayed caught up; what is left is only prose that no committed stage JSON reproduces. That is
  the property a later unit can lean on: `--emit` on a reconciled tree changes nothing, so a non-empty diff after it
  means the tree moved again rather than that the instrument remembered differently.

The register is therefore a function of tracked input again, and `line5-key-matrix-repro.yml` gates it. CB-65b wrote that
leg with `--check`, a dirty-worktree guard behind it and the census plus its planted-falsification step - three
instruments, one of them the carry file only indirectly - and it did not run `--verify`, which is the only thing in the
repository that reads the carried commits against history. KB-04b wrote the two missing steps (`--verify`, then the
same run under `KEY_PROV_CONTROL=1`) and the `fetch-depth: 0` both of them need, and they are tracked at
`line5-key-matrix-repro.pending-2026-12-28.patch` (3,525 bytes as a blob, sha256 `8270458f5859…`) rather than applied,
because GitHub refuses to accept a push whose commits touch `.github/workflows/` from this host's credential - an OAuth
token scoped `gist, read:org, repo`, no `workflow` scope. That is the same limit that left KB-02's and KB-03's prepared
steps sitting in session scratch instead of on the leg. COV-04 adds a second patch behind it,
`line5-key-matrix-repro.pending-2026-12-29.patch` (4,004 bytes, sha256 `688ddc2de5…`), which names
`register-path-claims.mjs`, `register-path-claims.tsv` and the context matrix in both path filters, and adds the
`--check` step with its `KEY_PATH_CONTROL=1` plant step behind it - the fourth instrument, and the only citation guard
on this line that needs no history. Verified rather than asserted: base blob `9c6800575` → 12-28 → 12-29 reproduces the
intended file byte-for-byte (`42737d6d38…`, 10 steps, 14 push paths, parses as YAML), each `git apply --check` clean.

Applying them is two owner actions, in that order, with one detail that is easy to lose: `core.autocrlf` is true on this
host, so a checked-out `.patch` comes back with CRLF endings and `git apply` refuses it - measured on this branch,
`error: patch failed: .github/workflows/line5-key-matrix-repro.yml:4` then `patch does not apply`, which is the same
defect class this unit chases in the ledgers: an instruction that reads as actionable and is not. Take the patch from
the object store, which holds the LF blob the hashes above were taken over:
`git show HEAD:docs/qa/tools/v26-help-parity-audit/line5-key-matrix-repro.pending-2026-12-28.patch | git apply`, then
the same line for `-2026-12-29`.
Until then the leg runs: `node
build-key-matrix.mjs --check`, which compares three artefacts, writes nothing, and here reports
`CHECK RESULT GREEN written=0 compared=3 eol_only=0`; `line5-closure-census.mjs`
once on the register and once under `LINE5_CENSUS_CONTROL=1`; and `--verify` is exercised only by
`tests/test_key_matrix_check.py`, on a host that has the history. The pytest skips on a shallow clone - which is what
`actions/checkout` produces by default, and precisely how a carry citing an unreachable commit stayed green on main
after #2878 - so the class is gated locally and by this unit's control run, not by CI, until the patch is applied.
Once it is, the leg refuses both ways: `PROVENANCE_NOT_VERIFIED` if a passing run never says it verified, and
`PROVENANCE_LEG_IS_SHALLOW` if the fetch depth stops taking effect, so the history-dependent half cannot decay back into
a skip nobody notices. One honest limit stays: a machine that holds a *newer*
untracked stage under `apps/web/e2e/artifacts` will see the check refuse, because its evidence outranks the committed
stage41. The fix in that case is to commit the stage JSON the way `docs/workspace/evidence/act008-gantt-pan-zoom-2026-12-23/`
carries its witness, then re-emit the carry file - not to edit the register by hand.

## KB-05: what the collision rows owe, and three host traps

The twelve `BLOCKED_LETTER_COLLISION` rows ask the owner to spend a letter, so the register has to be
right about which row holds which letter today. `key-letter-collision-audit.mjs` is that obligation: it
re-derives the occupant, the target state, the free-letter set and the persona agreement from the same
`stage47/en-cascades.json` the rows cite, and it never flips a verdict - all twelve stay BLOCKED and out
of VERIFIED coverage until an owner decides, and shifting a classification to improve the tally is
refused as a defect rather than accepted as progress. `key-collision-adjudication.tsv` is tracked output:
`--check` compares it cell for cell, so the table an owner reads is the table the evidence derives.

Three traps this unit measured rather than assumed:

* **A negative control must not edit the thing it attests.** The first version of the `KEY_COLL_CONTROL`
  evidence plant perturbed the committed cascade dumps in place and corrupted four tracked files
  (~79k diff lines, restored with `git checkout --`). The rule now holds in the tool: `evidenceCopy()`
  copies only the audited leaves into a temp root, perturbs that copy, and the unperturbed copy run
  (`evidence_copied_clean`) must stay green so the refusal is provably the blanked access key.
* **The builder's third artifact is not this unit's to write.** `build-key-matrix.mjs` emits
  `key-audit-v26/search-matrix.tsv` under `docs/workspace/evidence/**`, which the ledger unit owns.
  A rebuild here goes to `KEY_MATRIX_OUT_DIR` and only the two `docs/qa` deliverables are copied back;
  the third file is compared by `--check`, never rewritten from this side.
* **`core.autocrlf=true` with no `.gitattributes` makes a clean tree look dirty.** Files committed with
  LF show as modified the moment a tool rewrites them with CRLF, and the honest reading of such a diff
  is `git diff --ignore-cr-at-eol` plus the reported `eol_only` count from `--check`. The same trap
  reaches comparisons inside the tools: a label test written on ASCII ranges passes for the wrong
  reason, because both locales end their labels with the same `…`. Script is compared by codepoint
  (`[\u0600-\u06FF\uFB8D\uFEFC\uFEFF]`), not by "is it printable ASCII".

## KB-06: seventeen comfortable absences, a basis rule that reaches 136 rows, and four traps

`MENU_ABSENT_BY_PRODUCT_DECISION` is the least demanding status in the register: a product decision, a commit,
nothing owed. K068-K084 carried it from one sentence written inside `build-key-matrix.mjs`, and
`key-enterprise-absence-audit.mjs` is the instrument that reads that sentence against git and against the stage
dumps the rows cite. The sentence did not survive it. The menu id was dropped at `8235b8af2` (2026-11-26, #2138
through #2168) and re-added two days later at `ee90abf89` (2026-11-28, #2175) as the `organization` block at
`apps/web/src/workspace-desktop-shell.ts:2030`, built by `getDesktopMenus` at `:1303` - so the family is live
under another letter, not gone - and four of the seventeen commands have a measured row on that block while two
more have a nearest label in a different menu. The adjudication therefore splits the family four ways instead of
one: 11 `NOT_MODELLED` (no measured label, not even one within a stem of it), 2 `OTHER_MENU_CANDIDATE` (the
nearest label lives on `view.view.tracking-layouts` and `workspace.file.select-portfolio`, so the register records
a candidate and refuses to call it a successor), 3 `ALT_O_LETTERED` (resources, roles and calendars answer
`ALT+O, R`, `ALT+O, O` and `ALT+O, C`), and 1 `ALT_O_BLOCKED` where the row is on the block and `disabled`, which
is why its chord cell says a dash. Twelve `stage47/en-cascades.json` records press Alt-N and all twelve have
`menu_opened_by_first_key=false`; that is the runtime half of every sentence, and `--check` proves the tracked
`key-enterprise-adjudication.tsv` (17 rows x 23 derived columns) is byte-for-byte that derivation. No verdict
moved: the rows stay `DOCUMENTED DIVERGENCE` and the register is still 136 = 91 VERIFIED / 21 BLOCKED /
24 DOCUMENTED DIVERGENCE. What changed is what the cells assert.

Auditing the seventeen found the same hole under rows nobody was auditing, and the instrument says so in numbers:
run against the KB-05 register it refuses 18 groups - 89 rows cite `reach/reach-cascades.json` for a sequence its
6 records never pressed, 96 rows carry a `PROBED` leg that ties no artifact to the head it was taken on, all 17
Enterprise rows have a `STATIC` leg naming no document, 6 publish a measured successor none of their cells names,
and 9 are judged on an Alt-N record they share with a sibling without saying so. `PROBED (this chord)` was the
shortcut template's whole basis on seventeen rows: a claim naming no artifact, no head, no document, while the same
tool already refused that shape on a hand-written disposition. That dump holds six reach records (K001, K040,
K068, K085, K086, K106) and was being appended to the evidence column of every row of a family, so the published
cells claimed a witness the file cannot answer for. The basis templates now compose from the records a row
actually has, and the register rules apply to all 136 rows: a `PROBED` leg names an artifact and the head it was
taken on, a `STATIC` leg names the document the verdict turns on, a head has to be recorded by some dump or
resolvable in this checkout, a cited artifact has to be tracked, and a reach citation needs a reach record.
`tests/test_key_matrix_check.py` runs those
rules as legs, `line5-closure-census.mjs` pins the Enterprise id set and the 11/2/3/1 class split, and three new
mutants (promote an Enterprise row to VERIFIED, give a `NOT_MODELLED` row a chord, splice a row out of the
adjudication) confirm the pins refuse them: CONTROL PASS 14 of 14.

Four traps this unit measured rather than assumed:

* **A child must not inherit the control switch.** The `--check` leg of `key-enterprise-controls.mjs` spawned the
  auditor with the parent's environment, so it entered `plant()` again instead of checking - the run never ended
  (killed at the 30-minute cap, `rc null`, and its captured output was the controls module's own baseline line).
  The child env now strips all six `KEY_ENT_*` knobs; one deliberate child leg stays, so CLI wiring is still
  covered while the 29 plants run in-process.
* **A module-level path constant makes every plant judge the same file.** With the plants in-process, `const
  MATRIX = resolve(process.env.…)` is evaluated once, at import, and the 29 falsifications all hit the first
  register - the failure looked like a missing code (`the auditor does not pass the register it is being handed`).
  Every input path is resolved where it is used, and the git and disk sweeps are memoized in `SCAN`/`HISTORY`,
  which is also what took the controls from over thirty minutes to one pass.
* **A pin written from the prose rather than the data fires on true rows.** The first census rules failed on
  legitimate cells: chords are uppercase (`ALT+O, R`), `ALT_O_BLOCKED` correctly carries "-" for a chord, five
  blueprint cites read `none - <reason>` instead of a line number, `measured_personas` is "-" exactly for
  `NOT_MODELLED`, and shell item ids carry their menu prefix (`{ id: "org.resources" }`), so a needle built from
  `ref.split(".").pop()` searches for a string the source never contains. Each rule was rewritten from the rows,
  not the rows relabelled to fit the rule - the same instruction that kept the collision rows' `BLOCKED` verdicts
  untouched in KB-05.

* **A carried cell can hide a generator defect.** With the carries switched off
  (`KEY_MATRIX_NO_OVERRIDES=1`) the same guard that had gone quiet on the published file refused two rows:
  `K090` and `K091` led a `PROBED` leg with no head at all, and their carried text from 2026-12-09 was the only
  place the head appeared. `tests/test_key_matrix_check.py::test_the_committed_carry_file_matches_the_committed_register`
  then failed for the same reason in the other direction - the register now restores an artifact into the evidence
  column that the 2026-12-09 carry does not name. Both are instrument bugs, not label problems: the three
  `summarize-v26` dispositions now say `on e79f1f220` themselves, and the carry file is re-derived rather than
  patched cell by cell.

Re-deriving the carry file is what closed the unit: `key-matrix-drift-provenance.mjs --emit` against the composed
register turned 64 drifted cells into 43 carries plus 21 refreshes (K089, K090 and K091 stopped being carried
prose because the generator's disposition now postdates the artefact and states the same facts with the head
named), so `overrides: 43 cells across 12 rows (applied 43, already matching 0, premise moved 0)`, and a second
`--emit` on the same tree emitted the identical file - the fixed point the register has to sit on. `--verify`
prints `PROVENANCE REACHABLE 3 named commits`, and the fifteen cells that used to name KB-05's branch commit
`8f8e0f22b` - unreachable on main since its squash, the exact disease KB-04b was written to detect - are gone.
What a squash still costs is named rather than hidden: 35 of the 43 carries now attribute to this branch's
register commit, which the merge rewrites, so one `--emit` on main (KB-06f) is what keeps every cell nameable by a
reader. KB-06f ran it on `057f49c20` and the diff is attribution only: 43 cells before and after, 0 row+field pairs
added or dropped, 0 texts and 0 `prior_hash` values moved, 35 `source_commit` and the same 35 `source_note` columns
rewritten from `6512b6bbe` to `057f49c20`, the other 8 cells (`2a4ebced6` x6, `322631bf6` x2) untouched, and
`--verify` green on main with all three plants still firing. The register is never hand-edited, and a rebuild goes to `KEY_MATRIX_OUT_DIR` with only the two `docs/qa`
deliverables copied back - the third file it writes lives under `docs/workspace/evidence/**` and belongs to the
ledger unit, so it is compared and never rewritten from here. Two separate regenerations of the rebased tree
produced identical bytes for both deliverables, so the composed register is a derivation and not a hand-tuned
artifact.

## KB-07: what a cite has to be, and the one sentence that was not

* The rule the unit settled, from the register's own practice rather than a preference: a commit named as the head a
  measurement ran on may be a branch tip or a pre-merge head - the cell reports where it measured, not what main
  contains - provided the cell states the lifeline, a ref a reader can resolve or a booked run whose checkout head
  carries it. A commit named as *authority* for shipped behaviour has to be one main carries. `key-head-claims.mjs`
  grades that from the words around the token (`gitHead`/`testedCodeSha`/`head`/`commit`/`on` = witness, anything
  else = authority) and publishes the git fact behind every token in `key-head-claims.tsv`: kind, role, state
  (`main`, `origin-branch`, `run-booked`, `run-ancestor`, `no-ref`, `absent`, blob), the refs holding it, the runs
  booked on it, and any harness drift between it and main.
* Exactly one cite failed it, and it was a real defect, not a label: ENG-KEY-K037's authority trail read "the product
  half is `4a37680e4` - `apps/web/src/workspace-replace.ts` `replacePreviewBody` posts the pair as value", but that
  commit is on no ref, is not an ancestor of main, and opens only as an ancestor of the booked run head
  `e6338947e`. The repair follows the code, not the number: `155118944` (#2775) is the commit main carries whose
  `workspace-replace.ts` (`b8ca0e1ed`) and `workspace-replace.test.ts` (`f9691cb68`) are byte-identical to the ones
  the witness ran, and it is the last main touch of both, so it is named as the product half while `4a37680e4` stays
  published as the dispatch head it was - labelled, not deleted. `155118944` is also the reason the harness sentence
  is safe: the measured head's `edit-replace-v26.mjs` (`d351da963`) differs from main's (`b37e8cc06`) by one
  `//` line inside a comment, all 499 executable lines identical, and the dispatch head's copy (`0e26d3a01`) does
  differ executably, which is what the cell now says. No verdict moved: K037 stays VERIFIED, 136 rows still
  91/21/24, and `scenario-register-row-sync.mjs`'s narrative comment got the same one-clause label.
* Cost, because the obvious implementation was not runnable: classifying each of the register's ~400 hex
  occurrences with its own git calls took 200 s+ per pass, and an eleven-plant control pass did not finish in ten
  minutes. Batching to one `cat-file --batch-check` over the published tokens, one `rev-list HEAD`, and one
  `rev-list --parents --not HEAD` over the booked heads (the `--not HEAD` alone was 40 s of output nobody reads)
  brings `--check` to 13 s and all twelve plants in a single child to 41 s.
* The rule then caught the instrument that publishes it. Re-deriving `key-matrix-overrides.tsv` after the K037
  repair moved five cells' `source_commit` from `057f49c20` to `0fe667a9f` - cells whose text KB-07 never touched -
  and `--verify` called the result correct. The cause was in the tool since CB-65b: attribution ran per *row line*
  (`body === cells.join(TAB)` over `git log -- MATRIX` patches), so a commit that rewrote one cell of a row was
  credited with all fifteen columns of it. That is the mechanical reason a re-emit followed every register landing
  from #2775 on (CB-66d, KB-04b, CB-69g, KB-06f): the squash destroys the branch commit, and untouched cells die with
  it. So `source_commit` now means what its name claims - the commit that introduced *this* cell's text, found as the
  oldest writer of the newest run that still carries it - while the carry/refresh decision keeps the row-level answer
  it legitimately needs. `--verify` gained `PROVENANCE_NOT_INTRODUCED` for the two ways the claim can be false (the
  named commit's register does not hold the text; its parent already did), and `KEY_PROV_CONTROL=1` plants the second
  shape from this repository's own history rather than an invented commit: 4 plants, 3 refusals fire, the tracked
  attribution stays silent. Measured on this branch: 43 cells across 9 introducing commits instead of 3 blame
  commits, `text` and `prior_hash` byte-identical on every line, 0 pairs added or removed, 36 attributions moved
  backwards to the commit that wrote them, and no cell naming `0fe667a9f`. KB-07 read that as the last landing of its
  class "because there is no branch commit left for the squash to destroy", and COV-04 measured the claim false. Any
  unit that rewrites carried prose puts a branch commit back into `source_commit`: when #2906 squashed, 5 of the 43
  cells (K023, K046, K104, K105, K134) named `92ad74c0a`, a commit main never received, and `--verify` refused the
  landed tree with `PROVENANCE_UNREACHABLE_COMMIT`. So the re-derive is a standing cost of touching carried prose, not
  a debt that retires. COV-04f ran `--emit` on `4974122b9` and got attribution-only again - 5 lines changed, `text`
  and `prior_hash` byte-identical on all of them, 0 row+field pairs added or dropped, 43 cells before and after - and
  because the commit token never reaches the published register, no downstream artefact needed re-emitting:
  `build-key-matrix --check`, `key-head-claims --check`, `register-path-claims --check`,
  `build-toolbar-parity --check` and `build-help-coverage-matrix --check` all stayed green on that tree untouched.
  What makes the class
  repairable rather than visible is the distinction worth keeping: `--verify` only runs where history exists -
  KB-04b's CI leg behind `fetch-depth: 0`, and the pytest leg skips on a shallow checkout by that same measurement -
  so with the workflow patch still unapplied (`docs/qa/tools/v26-help-parity-audit/line5-key-matrix-repro.pending-*.patch`,
  `.github/workflows/` being outside this token's scope) trunk could land a stranded carry green. Measured on the
  landed commit itself: `Line 5 keyboard matrix reproducibility = success` at `4974122b9` while `--verify` on the
  same tree was rc 1, and trunk `ConstructionPM CI` passed there at `13526 passed, 41 skipped` - the skip being the
  shallow condition, since `.github/workflows/` sets `fetch-depth` only in `line5-browser-witness.yml` and every
  other checkout takes the action's default 1.

## COV-04: the file half of the sentence KB-07 settled

* Same rule, one level down. KB-07 made a commit cite something a reader can open; the same cells also name *files*,
  and no instrument had ever asked. Measured on main `0f35b08af` the five source ledgers print 396 cites, and 22 of
  them were dead weight: 18 abbreviate `pages.txt` - a basename six Help corpora share - inside a cell that never says
  which one, 3 name `shell.ts`, a file the repository has never carried, and 1 lands on a blank line.
  `register-path-claims.mjs` grades each cite against `git ls-files` and publishes path, kind, candidate count and the
  cited line itself in `register-path-claims.tsv`: 305 full-path, 48 basename-unique, 43 cell-qualified once repaired.
* The repairs go to the layer that authors them, which is not always the register. Eleven of the keyboard cites are
  template strings inside `build-key-matrix.mjs`, so correcting only the published `.tsv` turned `--check` red - the
  register is a function of the tool plus the carry, not a file anybody edits. The tool was corrected, the register
  regenerated, and five carried cells (`K023`, `K046`, `K104`, `K105`, `K134`) then needed
  `key-matrix-drift-provenance.mjs --emit` to absorb the repaired prose. `toolbar-verdicts.tsv` is itself a source, so
  its 6 cells were repaired there and `help-toolbar-parity.tsv` was re-emitted from it.
* The corpus is chosen by reading the cited line, never by length. Ten of the 18 bare `pages.txt` cites were settleable
  from nothing but the fact that one of the six corpora is long enough to hold them - and the guard refuses that state
  on purpose, because a length inference is the tool guessing on the reader's behalf instead of the ledger saying what
  it means. All 18 were adjudicated against the line they cite: engineering-v26 `:6012-6014` prints the *Show on Top*
  row the Tools rail describes while user-guide-v26 `:6012` prints "Assigning Resource Curves"; `:11328-11331` prints
  the dissolve lag rule, `:2077` prints "Alt-E, O Dissolve", `:2263` prints "<Shift> + <F12> Disable
  Auto-Reorganization". Every one of the 18 is engineering-v26.
* The class the guard exists for is the one that looked like evidence. `shell.ts` was never a file: ENG-KEY-K133 cited
  `shell.ts` lines 2004/2366/2066 while another column of the same row printed
  `apps/web/src/workspace-desktop-shell.ts` in full, and the numbers had drifted too - the Project menu row, the
  toolbar button and the `caps.hasActivities` gate sit at `2007`/`2369`/`2069`. A cite that resolves to the wrong line
  is an anecdote wearing a citation. The fourth refusal the Tools rail carried was of the same kind:
  `job_services_routes.py` line 175 was offered as the route while `:175` is the blank between `owns()` and `handle()`; the
  path is decided in `_parse_scope`, whose docstring prints `/api/projects/<id>/p6/job-services[…]` at `:554`, so the
  cite reads `:553`. A range is exempt from `LINE_BLANK` when any line inside it carries text, which is why
  `global-change-contract.ts:307-318` stays published though it opens on a blank.
* Qualification is per cell, not per row - the same lesson KB-07 learned about row-level blame, applied to prose. A
  corpus named in the `evidence` column cannot vouch for a cite written in the `divergence` sentence. The accepted
  token forms are the ones these registers already use: the tracked path in full, the `<dir>/<file>` pair, or the
  parent directory as its own word ("engineering-v26 pages.txt:5885"), bounded by the same non-path class the cite
  regex uses so a directory appearing inside a longer path stays the full-path rule's business.
* It is the first citation guard on this line with no CI-blind half. Every head leg above skips or prints a `NOTE` on a
  `fetch-depth: 1` checkout; this one is a working-tree read plus `git ls-files`, so it scores identically on a shallow
  clone and needs none of KB-07's skip-by-name provision. Measured on this branch: `--check` 18 s, the 8-plant
  `KEY_PATH_CONTROL=1` pass 26 s, both green.
* Its limits, stated. The denominator is the five source ledgers `line5-closure-census.mjs` counts; derived tables are
  excluded because their cites arrive from those sources. Four of the five print file cites at all - the shortcut
  search matrix (53 rows) names no path, which the pytest leg treats as a floor rather than a freeze so the day it
  does print one the leg is not red for the wrong reason. And the tool cannot judge whether a cite supports the
  sentence next to it; it judges only whether a reader can get there. Every repair here was confirmed by reading the
  cited line.
* The published line text is what caught the first merge. Carrying main's `04e2cc63f` (#2904) shifted
  `apps/web/e2e/preview-e2e.mjs` by two lines and `--check` came back `PATHCHECK STALE` - not a refusal, because
  `:5358` still holds text, but not the text the register had quoted. Reading the sentence found the worse defect
  underneath, the class no resolver can see: the "dispatched without scrolling" leg is `press()`'s `realClick` at
  `apps/web/e2e/global-change-v26.mjs:496`, and the row had named a different harness that never carried that code.
  Repaired in the source cell (`toolbar-verdicts.tsv` row 124, which now also names `clickVisible` at `:508-512` and
  the two report-toolbar presses at `:2133` and `:2205`), then re-emitted through `help-toolbar-parity.tsv`,
  `register-path-claims.tsv` and the coverage artefacts. The counts did not move - 396 cites, 305/48/43 - which is the
  point: a repair invisible to a count is only pinned by the text, so the pytest leg asserts the repaired cite
  publishes and the exact mis-pointed one stays gone. The `STALE` message was fixed in the same pass: it quoted the
  row's first 80 characters, and every column inside that cap was equal, so a difference in the tenth field printed
  two identical strings. It now names the field and quotes each side of it (mutation-proved on `kind` and `detail`,
  rc 1 then 0).
* The guard that exists to catch unopenable references had one of its own. Run 52609500484 went red on all three
  Python matrices with `ENOENT: no such file or directory, mkdtemp 'D:/Temp/cov04ctl-XXXXXX'`: the control pass took
  its temp root from `TEMP || TMP || "D:/Temp"`, and a Linux runner sets neither variable, so the fallback was a
  drive that machine has never had. `os.tmpdir()` is now the floor, `TMPDIR` is honoured, an explicit
  `KEY_PATH_TMP` / `KEY_HEAD_TMP` wins, and the parent directory is created so a not-yet-mounted RAM-disk `TMPDIR`
  reports itself instead of dying as a mystery. Measured both ways: control green with `TEMP`/`TMP` unset, and green
  with a three-deep non-existent parent (8/8 plants here; 12/12 in `key-head-claims.mjs`, which carried the same
  default and is fixed in the same pass - its control leg skips by name on CI, so there the defect was latent, not
  absent). Same class as every cite in this section: something that reads as actionable on the host that wrote it
  and is not actionable where it runs.

## COV-05: the same rule, applied to the prose that describes it

* A reviewer cannot tell a ledger cell from a sentence, so `--check` now judges both. Measured on `11244cb0e` with the
  ledger classifier pointed at the markdown - 36 tracked `.md` under `docs/qa`, cites in 14 of them, 770 cites - 90 of
  those cites were ones a reader could not open: 33 named a file the repository does not carry, 33 abbreviated a
  basename several files share with nothing in the same unit to say which, 24 landed on a blank line. They sat in 12
  documents, the worst six being the derived keyboard matrix (23), the closure (14), the register (16), the admin
  closure (9), the blocked inventory (9) and the toolbar note (5). Repaired, the prose table publishes 778 cites as 428
  full-path, 320 basename-unique, 22 suffix-unique, 8 cell-qualified, and `--check` is green on both scopes.
* The biggest single cause was an instrument, not a typo, and it was the same defect COV-04 found in the ledgers.
  `build-key-matrix.mjs` shortens the keyboard matrix's `cubi_impl` column by rewriting every
  `apps/web/src/workspace-desktop-shell.ts` to `shell.ts` and clipping the cell to 110 characters - so the document it
  derives published 23 cites of a file the repository has never carried, and the clip could cut a line number in
  half. Fixing only the `.md` would have been a label: the generator was corrected to keep the path and to clip on a
  word boundary, and the document was regenerated from it.
* A prose cite is vouched for by its *unit*, not its line or its row: one table cell, or one paragraph, with a list
  item counting as its own paragraph. `unitsOf` divides on blank lines, on `|`, and on a `-`/`*`/`1.` marker, because
  the COV-04 rule that a neighbour's corpus cannot vouch reads across bullets the same way. Measured, not assumed: the
  audit's own COV-04 section is 66 lines naming four corpora, so without the marker rule every bare cite in it is
  ambiguous by construction. A heading is the first line of the unit it introduces, so a heading that names a corpus
  vouches for its own paragraph - which is what the `md-heading-vouches` control plant proves.
* Eight cites were removed rather than re-pointed, and the arithmetic of that is measurable: `-1` in the admin closure,
  `-3` in the register, `-2` each in this README's COV-04 section and the coordinate-drift note, taking 770 to 762
  (`KEY_PATH_MD` pointed at a copy of the base documents re-derives the whole before-state). Each of those passages
  *describes* a
  dead coordinate - "the row printed a `pages.txt` line in the 238xx range, which is past the end of every corpus that
  name belongs to" - and printing a fake cite to explain a fake cite is how an audit ends up teaching the shape it is
  complaining about. The repair states the range in words ("at lines 121 and 145 of `p6_financial_period_api.py`",
  "`pages.txt` lines 5320-5325"), which the cite regex ignores on purpose, so the sentence keeps its evidence without
  publishing a coordinate it knows is wrong. The section you are reading then adds sixteen cites of its own, all of them
  measured, which is why the committed table publishes 778.
* Nine markdown plants ride a temp copy under `KEY_PATH_MD`, alongside the eight ledger plants. The prose rules are
  unit rules, and a planted ledger row cannot test them: `md-cell-alone` proves a table row's second cell may not
  borrow the first cell's corpus, `md-bullet-split` proves a bullet may not borrow the previous bullet's, and
  `md-heading-vouches` proves the one place where borrowing *is* allowed. Attribution is by `doc:line` plus the printed
  cite rather than by a row id, because a prose finding carries the unit's line number and nothing else. The five
  negative plants are pre-checked against the real tree before the child runs, so their silence means the rule works
  rather than that the target line happens to be blank.
* What the guard still cannot see, measured on this unit. It judges whether a reader can *get* to a line, not whether
  that line supports the sentence beside it, and a drift that leaves text on the line is invisible to it. Twelve
  coordinates in the register, the admin closure and the toolbar note resolved to a live line and still aimed elsewhere
  (and two more in the admin gap note's copy of the same passage); each was repaired by reading the target, and the
  repaired forms are what publish now - the advisory lock at
  `src/construction_pm/deployment/production_runtime.py:2924`, the website privilege at
  `src/construction_pm/project_website.py:70`, the Web-site publication step at
  `docs/reference/help/engineering-v26/pages.txt:22841`, the migration at
  `src/construction_pm/deployment/migrations.py:1820`, the
  persistence defaults at `src/construction_pm/administration_persistence.py:735`, `renderUsers` at
  `apps/web/src/workspace-administration.ts:6944`, `set_modules` at `src/construction_pm/user_directory.py:1072`, the
  unit-label pair at `apps/web/src/workspace-formats.ts:127-130` and `apps/web/src/workspace-view.ts:7712`, the composer
  at `src/construction_pm/importing/reference_persistence.py:1304`, and the dissolve sentence at
  `apps/web/src/workspace-view.ts:7207`. The pytest leg pins the superseded forms at zero, so one cannot come back
  behind a passing count. The residue is booked as COV-06: a quoted-literal containment gate that asks whether the text
  a sentence claims is on that line actually is, with the rows already measured for it - `help-topic-verdicts.tsv`
  rows 31/36, `tests/test_summarize_spread_removal_v26.py`'s docstring, and the user preferences note's cites that
  this unit cleared for openability but did not re-read for content.
* Merging `4e74a0cc4` into this branch proved the limit on the spot, because a landing that rewrites a file moves every
  coordinate the prose below it names. Line 345 of `lf-needle-audit.py` - the `.py` filter D-742 names as the reason two
  merged PRs could not change the fence's file count - sits at
  `docs/qa/tools/v26-help-parity-audit/lf-needle-audit.py:358` once HS-037 grows the fence thirteen lines above it, and
  what sits at 345 now is another line of the same function body, so it still reads as code and the guard stayed green
  the whole time. Four more coordinates were already mis-pointed when this branch arrived, two of them moved again under
  it, and each was corrected against the merged tree rather than
  left for the next unit: the register's self-cite to line 3368 belonged to a neighbouring row, while the sentence
  beside it names the line where D-737's row lists what it left open,
  `docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md:3998`; D-743's two cites into this README wanted the idempotence property
  and the pending-patch booking, `docs/qa/tools/v26-help-parity-audit/README.md:208-213` and
  `docs/qa/tools/v26-help-parity-audit/README.md:218-222`, not the reachability paragraph they landed on; and KB-04b's
  row cited lines 469-472 of `tests/test_key_matrix_check.py` for a shallow skip when that leg reads the carry file and
  never skips, while `tests/test_key_matrix_check.py:508-511` is the check and the skip it describes. Both tables were
  then re-emitted on the merged head: 396 cites across 5 ledgers, and the prose table moves only by the five cites this
  note adds - 773 to 778 as 428 full-path, 320 basename-unique, 22 suffix-unique, 8 cell-qualified - with both scopes
  green.
* Both scopes need only the working tree, so neither takes a `fetch-depth: 1` skip. Measured on this branch:
  `--check` (both scopes) 19 s, `--md --check` 12 s, `--claims --check` 6 s, the 27-plant `KEY_PATH_CONTROL=1` pass
  71 s, all green.

## COV-06: the cite that opens and still aims elsewhere

* What the two positional scopes cannot see. `--ledgers` and `--md` prove a coordinate resolves to a tracked file and a
  non-blank, in-range line. They do not prove the line says what the sentence claims. #2909 is the proof this matters:
  it landed thirteen lines of the fence above the `.py` filter D-742 quotes at
  `docs/qa/tools/v26-help-parity-audit/lf-needle-audit.py:358`, `--check` stayed green the whole way, and the register
  went on naming a line that held a different statement of the same function. COV-05 repaired seventeen such rows by
  hand; this unit gives the class a gate.
* Automatic containment measured unusable, so the claim is written down instead. Four sweeps over the same prose, each
  intended to infer "this text is what that line says" from the citing sentence, accused a third to two thirds of
  clean prose: per-cite containment 475 of 618, per-unit union 471 plus a 1191-row cross-product over 207 units,
  attach-verb 77 of 82, definition-owner 222 of 279, tightest same-clause 113 of 163. Prose names a symbol for reasons
  no scan can recover - as a word under discussion, as a key defined elsewhere, as a call site rather than a
  definition - and a gate that cries wolf gets switched off inside a week. `quoted-claims.tsv` is the alternative: a
  row per sentence a human pinned, with `id`, the document that prints the coordinate, the coordinate as printed, the
  literal, and a `basis` that says why it is worth pinning. Twenty-four rows across ten documents seed this unit, and
  every one is re-derived against the checkout into `quoted-claims-live.tsv` on every build.
* Refusals, and why each is a different repair. `DOC_NOT_TRACKED` - the register names a document the checkout does not
  carry. `CITE_NOT_IN_DOC` - the coordinate is no longer printed there, which is how a rewritten sentence that deleted
  its own cite gets caught. `PATH_*` and `LINE_*` - the coordinate fails the COV-04 classifier first, judged with the
  same unit or cell as its vouching text, so this scope can never be greener than the scopes above it.
  `LITERAL_MOVED` - the literal is in the file but outside the window, and the finding names the lines it lives on now,
  which turns the repair into a line number rather than a guess. `LITERAL_ABSENT` - the literal is nowhere in the
  file, so the claim was always wrong or the code was renamed. Containment is whitespace-collapsed over the cited
  window, so a Help sentence wrapped across four corpus lines still matches its own line breaks; `literal_line` is
  empty for exactly those multi-line rows, which is the row's shape and not a miss.
* What the sweep found while it was being built, all repaired rather than relabelled.
  `docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv` row 40 published a route coordinate resting on a blank
  line, where the route literal actually sits at `src/construction_pm/http/job_services_routes.py:553-554`; that
  ledger feeds `help-coverage-matrix.tsv` verbatim, so the dead cite republished in a table the guard does not read.
  `tests/test_summarize_spread_removal_v26.py`'s docstring quoted administration G57530-01's procedure at
  `:2115-2135`, which is the *next* printed page's text, and four further windows that named neither page they were
  said to carry; the docstring now prints the page each sentence is actually on (administration pp. 5-6 of 7,
  engineering ch. 11 pp. 9-10, ch. 12 pp. 7-8, ch. 14 p. 108) and its last leg reads every one of them back by footer.
  And `assignmentDocument` was published as `apps/web/src/global-change-contract.ts:307-318` in eight places - the
  keyboard matrix row ENG-KEY-K037, the blocked inventory, CB-66's closure, the `build-key-matrix.mjs` sentence that
  composes that matrix row, and four shipped comments in `apps/web/src/workspace-global-changes.ts` and
  `apps/web/e2e/global-change-v26.mjs` - for a window that is a blank line plus `conditionDocument`; the function is
  317-328 and the `value:` line those sentences quote is 324. The matrix row is generated text, so the repair went
  into the generator and the artefact was re-derived from it; an edit to the row alone turns
  `build-key-matrix.mjs --check` RED, which is how that was caught. Both of the last pair are pinned in
  `quoted-claims.tsv`, so the corrected windows cannot drift back quietly.
* COV-06g: the run names the tree it measured. `linesOf()` reads the working tree, so a checkout that lags the commit
  a table was emitted from reports the same difference a stale table does. That cost a diagnosis: main's
  `markdown-path-claims.tsv` against a README still at #2909's shape: #2911 had inserted three lines above the bullet
  D-743 quotes, so that row's `docs/qa/tools/v26-help-parity-audit/README.md:208-213` pointed at the wrong text - a clean
  `31044a5c10` is green at exit 0. Every pass now prints `PATHCHECK MEASURED head=<sha> scopes=... files=...
  differs_from_head=...`, a `STALE NOTE` naming the files that differ when a mismatch is reported, and refuses an
  unknown flag or two scope flags at exit 2 instead of silently ignoring them - an ignored `--claims-out` redirect is
  how a check ends up reading the committed paths while the operator believes otherwise, and `--md --claims` used to
  measure the claims scope alone while a reader would have counted two.
* COV-06h: the carry verifier names the generator it ran. `key-matrix-drift-provenance.mjs` regenerates with the
  **working tree's** `build-key-matrix.mjs` and compares that output to **HEAD's** artefact - the right split for blame,
  the wrong one for a half-committed tree. With the generator sentence moved to `317-328` and the artefact not yet
  committed, `--verify` refused `key-matrix-overrides.tsv` at line 13 (`tracked 45 lines vs derived 46`,
  `ENG-KEY-K037 evidence`): a current carry file judged against a cut the repository never held. The run now prints
  `PROVENANCE STALE NOTE` whenever the generator that ran is not the copy HEAD carries, so a refusal on a dirty tree
  reads as commit-then-re-verify instead of the register needing a re-emit. It is a diagnostic, not a leg - a CI
  checkout is clean by construction, so nothing there can print it - and what stands behind it is the pair of runs
  recorded in D-750: the note with the drift on the uncommitted tree, neither of them on the committed one.
* COV-06i: a superseded coordinate a row must keep naming is bounded, not silenced. COV-05's blanket ban on stale
  cites held until D-750 tried to book the very drift it describes: the seam sentence cannot say "the filter used to be
  at line 345, it is at 358 now" without printing the wrong one, so the leg failed on its own register. Banning the
  string would have meant deleting the finding, which is the failure mode this whole line exists to refuse. The pin is
  now a carrier list plus a pairing rule: the stale form may exist in the register, in the table derived from it, and in
  the pin itself - nowhere else - and every register line that prints it must print the repaired coordinate within eight
  lines, so naming the old window forces the new one onto the same page. Falsified by planting a fourth carrier in the
  derived table (refused: "a document beside the register publishes the superseded fence cite"), and by a register line
  printing the old form alone (refused: "names the drifted fence cite without the repaired one beside it").
* Measured on this branch, at clean `31044a5c10` plus this unit's edits: `--claims --check` 24 cites across 10
  documents, all `held`, zero refusals; the two positional tables re-emitted unchanged in shape at 396 ledger cites
  and 798 prose cites; the 27-plant `KEY_PATH_CONTROL=1` pass green (17 refusals fired, 10 controls not accused), of
  which ten plants are the claims set - seven refusals and three controls, including the README's own
  range-over-blank example so an over-accusing classifier trips on a cite this repository publishes on purpose.
* Limits, stated. The register is curated, not exhaustive: 24 pinned sentences out of 396 ledger and 798 prose cites,
  and every unpinned cite is still only proven openable. Four ledgers the guard does not read -
  `help-topic-verdicts.tsv`, `help-toolbar-parity.tsv`, `key-matrix-overrides.tsv`, `topic-coordinate-open.tsv` - hold
  890 further cites of which 57 are dead today (38 `PATH_AMBIGUOUS` bare `pages.txt`, 17 `LINE_BLANK`, 2
  `PATH_NOT_TRACKED`); that is booked as COV-07 rather than folded in here, because widening the scope and adding a
  new one in the same landing makes neither result readable. And containment proves the sentence sits at the window,
  not that the surrounding paraphrase summarises it faithfully - the last word on that stays a reader's.

## KB-08: the table has to describe the repository, not the clone it was derived in

* The defect, measured rather than argued: three of KB-07's columns were answers about the *running machine*.
  Containment asked `git branch -r --contains`, which walks every remote namespace a host carries - so a laptop
  holding `gh/pr2933`, `linetip/main` and a `pref-next` path remote answered differently from a CI checkout holding
  only `origin/*`, and one branch-shaped token re-grouped ~30 rows into `TABLE_STALE` (30 rows on line 3's host,
  29 here). `kind` was chosen from what the clone could open (`commit-ref` existed only to record a fetch state) and
  `harness_drift` from what it could compare (`unknown-absent` covered both "not fetched" and "not in the
  repository", two very different facts). "On main" was `rev-list HEAD`, which on a feature checkout overstates
  reachability. Worst of the lot, a clone whose batch update-ref had seeded no refs printed 56 false
  `HEAD_WITNESS_UNLOCATABLE` refusals (2026-12-29), and the `line5/func01-dissolve-route` row of 2026-12-31 turned on
  which branches the machine happened to hold.
* What the derivation reads now: the upstream namespace is picked once (`origin` first, else a namespace carrying its
  own `HEAD` symref, else the widest), the trunk is that namespace's `main`/`master` - printed on every pass as
  `HEADCHECK trunk origin/main d882de7fb; refs refs/remotes/origin` - and containment is asked under that namespace
  alone with `for-each-ref --contains`. If no remote namespace exists the trunk falls back to the checkout's `main`
  and the line says so. `kind` now states what the register *claims*: a booked run's head is a `commit` whether or not
  this clone holds its object, because the booking is committed data every reader gets. `harness_drift` splits the
  machine fact (`unopenable`) from the repository facts (`not-on-trunk`, `not-at-cite`) and is measured against the
  trunk's copy, since the sentence the column supports is "differs from main's". Rows are sorted token-first, because
  a kind-first key turned one changed column into thirty lines of diff.
* The certainty gate is the other half: when a clone cannot open an object a verdict rests on - a commit-shaped cite
  whose cell names a harness file, the head of a run the register cites by id, or a booked head the unlocatable
  accusation needs - one `HEADCHECK NOTE` names the objects and nothing is derived, table or re-emit alike. The
  `HEAD_WITNESS_UNLOCATABLE` accusation in particular is withheld unless *every* booked head in the map is openable
  here, because "no branch, no run, nothing carries this" is a claim about the whole graph and one unfetched head
  makes it unprovable - which is the exact shape of the 56 false refusals above.
* The re-emit this landed with was measured, not assumed: on a fat clone the derivation differs from the committed
  table in exactly 8 `ref_names` cells losing their `origin/` prefix (16 lines of a CR-normalised sorted diff; every
  other row byte-identical) and in row order. 53 tokens, states `{main:20, origin-branch:8, run-booked:2,
  run-ancestor:1}`, verdicts `ACCEPTED:53`, refused=0 - so no live verdict moved; only the words answering "where"
  and "relative to what".
* `tests/test_key_head_clone_independence.py` carries the seven legs this needs, each in a temporary repository driven
  through `KEY_HEAD_REPO`/`KEY_HEAD_MATRIX`/`KEY_HEAD_RUNMAP`/`KEY_HEAD_OUT` (7 passed in 142 s): a second and third
  remote namespace plus a local branch cannot move one byte of the derivation; with `HEAD` on a feature tip, an
  authority cite that only that feature carries is `HEAD_AUTHORITY_NOT_ON_MAIN` and clears the moment `origin/main`
  carries it - the proof the 12-plant control cannot give, since there trunk and checkout are one commit; an
  unopenable booked head withholds the unlocatable accusation behind one NOTE and flushes it once the map is
  complete; a booked run head publishes `commit`/`run-booked` with `commit-ref` gone from the vocabulary; harness
  drift reads `executable-moved` while the checkout *is* the drifted commit (a HEAD-relative comparison would print
  `same`); and the committed table itself is pinned to the vocabulary - token-first order, namespace-relative
  `ref_names`, no `commit-ref`, no `unknown-absent`.
* The drift leg found a real defect on its first run, the same disease one level down: `HARNESS_PATH` is a `/g`
  regex asked both `.test()` (which advances `lastIndex`) and `.matchAll()` (which clones the regex *from* that
  index), so whichever cell a `.test()` visited last decided whether the next `matchAll` could see a harness path at
  the start of its cell - one planted row published `-` in `harness_drift` instead of `executable-moved` purely from
  cell order. The stateless twin `HARNESS_NAME` answers the yes/no question now; measured before and after on the
  same planted repository.

## Known instrument limits (recorded, not hidden)

* Two halves of KB-07's head legs cannot run in CI either, and skip by name: head states are git facts, so on a
  `fetch-depth: 1` checkout `key-head-claims.mjs` prints `HEADCHECK NOTE this clone is shallow` and returns 0
  instead of accusing 19 reachable commits of being absent, and `test_the_head_claims_table_matches_the_committed_register`
  plus `test_the_head_guard_refuses_a_cite_the_reader_cannot_open` skip on the helper
  `test_a_probed_head_must_be_recorded_by_an_artifact_or_resolved_by_git` already uses. The plants need history too:
  they hang commits off HEAD's tree, which a one-commit clone cannot see either way. Both legs are measured in a full
  clone (`--check` 13 s, `KEY_HEAD_CONTROL=1` 41 s, 12/12 plants as claimed). KB-08's seven legs have no such
  excuse and say so: they build their own repositories, so a one-commit CI checkout runs them for real.
  `origin-branch` is also only as durable as the branch that holds it - `ref_names` is published for that reason,
  namespace-relative (`line5/k098-k101-register-2026-12-11`, not `origin/...`), and a force-push or delete of that
  branch under the upstream turns those cells' cites red rather than silently re-labelling them.
* Two halves of KB-06's adjudication legs cannot run in CI at all, and say so instead of passing quietly:
  `actions/checkout` defaults to `fetch-depth: 1`, where `git cat-file -e 8235b8af2^{commit}` answers 128 and
  `git log -S` returns an empty success (KB-02 measured that shape on run 51929614526). So
  `test_the_decision_pair_the_adjudication_cites_is_the_pair_git_resolves` and
  `test_a_probed_head_must_be_recorded_by_an_artifact_or_resolved_by_git` skip on a shallow clone - the twelve rows
  whose head only git can locate (K013, K023, K051, K090, K091, K098-K101, K104, K105, K134) would be reported as
  unlocated there, which is a statement about the clone and not about the register. Both halves are measured in a full
  clone and in the `fetch-depth: 0` witness legs. The limit is the checkout's, not the artefact's: on run 52372820383
  the shallow `repro` leg still reproduced the committed register byte for byte, because the builder publishes
  `no-history: shallow checkout` where a sha is not derivable instead of borrowing one. Measured the same way in a
  `--depth 1` clone of `0b55342bc`: `build-key-matrix.mjs --check` GREEN with `written=0 compared=3 eol_only=3`, the
  census GREEN, and `test_key_matrix_check.py` **32 passed, 4 skipped** with each skip naming its reason (two provenance
  legs, the two new history legs). `key-enterprise-absence-audit.mjs --check` is a full-clone leg too - at fetch-depth 1
  it exits 1 with 34 `ENTERPRISE_DECISION_COMMIT_UNREACHABLE` plus one grouped `BASIS_HEAD_NOT_RECORDED` over the same
  twelve rows, refusing rather than passing, which is why no CI leg runs it on a shallow checkout.
* `preflight-witness-hooks.mjs` proves that a harness talks about things that exist; it proves nothing
  about whether the product behaves the way the row claims. A reference can resolve and the scenario can
  still fail, so a green pre-flight never entitles a matrix row to move — only a witnessed run does. The
  corpus is `apps/web/src/**/*.ts` minus `*.test.ts` plus the Python route modules, matched on literal
  substrings and path segments, so a string assembled at runtime from pieces that never appear together
  reads as stale; those cases are decided by reading the harness line, not by editing the checker.
  One class was worth teaching the checker instead of reading around: a hook painted by a `dataset`
  assignment (`workspace-apply-actuals.ts:810` sets `body.dataset.applyActualsHost`, which is the DOM
  attribute `[data-apply-actuals-host]`) has no literal twin, and CB-41's pre-flight called it stale on
  `233647a9c` - which would have wasted a RAM window on a working harness. 190 attributes in that corpus are
  painted through a `.dataset` assignment and 124 of them have no literal twin anywhere, so the gap was
  systemic rather than one bad line; the rule enumerates assignments (`=`, `??=`, `+=`; comparisons do
  not count) rather than guessing. `HOOK_CONTROL=1` proves the set is populated and narrow, and a planted
  `[data-plant-a-fake-hook]` still reports `attr names: 35/36 resolved | STALE` with exit 1, so the new
  rule did not make the pre-flight permissive.
  A second class, found on PUB-001d's harness: an attribute the *preview server* paints is served markup
  rather than TypeScript, so it has no literal twin in `apps/web/src` either. `preview/server.py:988-993`
  emits `<button type="submit" name="role" value="{role}">` from an f-string, so
  `form.persona button[value="admin"]` - the login leg every `project-website-v26` run depends on - read
  `attr=value pairs: 26/27 resolved | STALE: value="admin"`. The rule mirrors the interpolated-attribute one
  over the Python corpus: the attribute must be emitted interpolated there *and* the value token must exist
  as a quoted literal there, so a renamed role still reads stale instead of matching a sentence of prose.
  `HOOK_CONTROL=1` now proves both halves: `value="admin"` resolves and a fabricated
  `value="admin-not-a-role"` still reads stale. Counted on this harness only - one of 27 pairs - so the
  rule is scoped to what was measured rather than to a claim about every witness.
* `probe-v2.mjs` writes each phase's JSON immediately, so a crashed phase still leaves partial
  evidence; `*-DONE.json` distinguishes a complete pass from a backfilled one.
* The login flow strips `?lang=` (`/app` redirect), so a locale can only be pinned through the
  in-app `[data-workspace-language]` select; passes that need English therefore reload after
  switching, and the `fa-reload` pass proves the state returns to Persian.
* Cascade verdicts are conservative: `MENU_ONLY_NO_EXECUTION` means the popup opened and the second
  letter only moved focus. A row is never marked `MISSING` on mechanism alone - unprobed letter pairs
  stay `PARTIAL` with `evidence_basis = MECHANISM`.
* Chromium never owns any of the tested chords here; the reach probe proves the keydown reaches the
  document, so a "no effect" observation is a CUBI observation, not a browser artifact.
* The right-click sweep reads **both** menu implementations: the shared viewport portal
  (`[data-activity-context-menu]`, including its `data-context-menu-depth="1"` flyouts) and the
  toolbar's own surfaces (`[data-tool-menu]`, whose rows repeat one `data-tool-menu-action` across
  several distinct items and are therefore addressed by `data-tool-focus-key`). Reading only the
  first is what made working toolbar rows look inert.
* Toolbar rows are measured against four channels, because a toolbar command changes almost
  nothing that an innerHTML-length diff sees: `layout.rail.labels` (the captions a rename touches),
  `layout.rail.captions` (the same caption keyed by `family:command`, read from `aria-label`),
  `layout.rail.lock_icon` (the rail menu swaps `settings` for `lock`, which is the only rendering of
  the locked state - no element carries a lock dataset attribute) and the existing family/button/
  style/separators lists. Before these existed, `rename-apply`, `reset-rename` and `toggle-lock`
  were recorded as inert clicks.
* `layout.rail.labels` alone is blind to a rename, and that blindness - not the product - is what
  left `rename-apply` FAILED and `reset-rename` PARTIAL after the first fix: `workspace-toolbar-view.ts:104`
  emits the caption `<span>` only when `family.style !== "icon"`, and an icon rail is the default, so
  the button has no text node. The caption a user sees there is the `aria-label` on line 105 (also the
  accessibility tree and the tooltip), which is why `captions` exists and why the rename row's own
  label probe reads `aria-label` too.
* A `Reset*` row is measured with its own precondition: every executed toolbar row is followed by
  `restoreToolbarPrefs()`, so the rail is already back at its default when the Reset row runs and the
  row has nothing to restore. `dirtyToolbarForReset()` therefore dirties the configuration through
  another row of the same open menu (Hide Button, a family visibility row, or the rename form) inside
  the Reset row's before/after window and records what it dirtied. `build-context-matrix.mjs` reads
  that field: a row that still shows no delta after dirtying is reported as `NO_DELTA_AFTER_DIRTY`
  instead of being excused by the precondition.
* The rename **Apply** control is a form submit that carries only `data-tool-focus-key`
  (`workspace-toolbar-view.ts:426`), so `clickContextCommand` falls back to the focus key when no
  `data-tool-menu-action` matches - but only for an element whose own action attribute, if it has
  one, equals the requested command, so the fallback cannot click the wrong row.
* Toolbar rows persist a browser preference (`main.ts:3649` → `workspace-toolbar-config.ts:264`), so
  the sweep snapshots `localStorage` per surface and restores it after each executed row; without
  that, row N was measured against the model row N-1 left behind.
* Executing a row can destroy the precondition for the next one on the same surface, so the sweep
  repairs the tree instead of reporting the damage: `Collapse All` / `Collapse to Level` leave the
  WBS closed, which made the following rows look like `TARGET_GONE`. The sweep re-expands the tree
  after a collapse row and re-rights-clicks when the anchor disappeared (`tree_restores` counts it),
  and it retries a nested probe whose menu never opened (`nested_menu_attempts_failed`) before
  calling a submenu parent inert.
* A row is only executed when it is safe: mutating commands stay `BLOCKED` with
  `DATA_SAFETY_SCOPE`, register rows that need fixtures stay `BLOCKED` with `EMPTY_REGISTER_SCOPE`
  and are executed against created records by `apps/web/e2e/register-context-menus-v26.mjs`. The
  distinction between "the audit refused to run it" and "it does nothing" is carried in the matrix,
  never collapsed into one status.
* A re-measurement must replace the number it re-measured, and three places in the instrument kept
  the old one instead (all three were found because a verdict did not move after the evidence did):
  `PHASES=ctxmenu` stored only inside the measured branch, so a run with `REDO_CTX` lost every
  carried surface that came after the last re-measured one - stage35 wrote 13 of 18 surfaces this
  way, and the register surfaces had to be merged back by hand; `sweepPlans` appended a forced
  cascade beside the copy it superseded, so a stage file held two measurements of the same key
  sequence; and `build-key-matrix.mjs` read the row's disabled state from the menu-model dump taken
  at the baseline (nothing selected) rather than from the cascade's own
  `item_rows_for_second_key`, which is the state the key press met. The probe now stores after the
  loop, replaces a sequence instead of appending, and the builder prefers the runtime reading - that
  is what moved `ENG-KEY-K018` (Cut) and `ENG-KEY-K031` (Link Activities) from PARTIAL to VERIFIED
  on evidence stage35 had already produced.
* A command gated on a multi-row selection cannot be probed with one row selected. `edit.unlink` is
  gated on `caps.hasMultiSelection` (`workspace-desktop-shell.ts:762`), and the grid widens the
  selection only for a Shift click (`workspace-view.ts:1764`, `onActivitySelect(id, { range: true })`)
  - Ctrl/meta clicks are ignored - so `ensureRowSelection(true)` shift-clicks a second visible row
  and re-establishes the range if the reset between probes dropped it. `MULTI_COMMANDS` names the
  commands that get that precondition (default `edit.unlink`).
* Three more instrument defects surfaced in stage38-40, each of which had been reporting a product
  finding that did not exist:
  `REDO_ROWS` was matched against the full row id (`ENG-KEY-K032`) while it is written as the key
  suffix (`K032`), so two runs described as "re-measured K032" reused the cached cascade and proved
  nothing - `redoWants()` now accepts either form;
  the shift-click candidate was captured *before* the anchor click, which re-renders the grid, so the
  event was dispatched on a detached row and every candidate reported `rows=1` - each attempt now
  re-resolves both rows by activity id and falls back to the grid's Shift+ArrowDown range extension;
  and the reset-family dirty step hid a button, which removes the anchor from the rail, so the menu
  the sweep re-opened belonged to the next family instance of the same command (stage39: `prefs.user`
  is rendered by `administration`, `layout` and `administrator`, and hiding the first left the
  selector pointing at `layout`). The row then reset a family nothing had dirtied and was recorded as
  inert. The dirty step now changes the anchor's own family style, which `resetFamily` also undoes and
  which leaves the anchor in place.
* `run-stage42-serial.sh` is the re-run that gives the third fix its own evidence. The diagnostic
  deliberately still hides the button - that is what reproduces the stale anchor - and then presses the
  reset row of the hidden family's own Add-or-Remove menu, but its `verify-restored` step split
  `clicked:<family>:<command>` at index 1 and asked the rail for a button whose command was the family
  name, so it printed `still-hidden` in the same record where the rail count had already gone back to
  137. `stage40/reset-family.json` and `stage41/reset-family.json` carry the identical `at`, which is
  how the defect survived the stage41 run: stage41 measured `PHASES=en` only and copied the older
  diagnostic forward. `stage42/reset-family.json` is the first post-fix measurement and is internally
  consistent: `reset-via-family-menu` takes the rail 136 -> 137 with `+navigation:nav.all` and
  `+administration:prefs.user`, and `verify-restored` reports `present:nav.all` / `present:prefs.user`.
  The following `reset-family` step then shows no delta, because nothing is dirty any more - which is
  the whole explanation of the "inert Reset Toolbar" row, and why that row needed no product change.
