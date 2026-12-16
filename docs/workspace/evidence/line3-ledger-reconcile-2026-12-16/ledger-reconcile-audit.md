# Line 3 — ledger reconciliation and the five-line coverage census (2026-12-16)

Bundle: `docs/workspace/evidence/line3-ledger-reconcile-2026-12-16/`
Owner of this work: the audit line (line 3). This PR changes the acceptance matrix and
nothing else — no product code, no route, no register, no data, no settings.

## 1. Method and reference pins

Everything below was measured against `origin/main` = `72547d6480980cf60ff8f769c14ca6933aef37f8`,
whose copy of the ledger is blob `9a6b1bfaf8547d853a38da1bafc013b6b0ae70b5`
(`docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md`, 419,984 bytes,
430 lines). Help v26 remains the requirement reference; nothing in this bundle re-derives a Help
quote, it only reconciles the ledger with what is already merged and already witnessed elsewhere.

The instruments committed with this bundle are the only way the numbers below should be read. All
seventeen are pure-python and read-only except where a copy is passed explicitly. Two reach outside
the filesystem: `ledger-ci-leg.py` shells out to `gh` for GitHub reads and issues one unauthenticated
GET of the preview host, and `ledger-landing-proof.py` resolves the PR head through `gh pr view`
unless `--head` is given; both write only their own transcript.

| Instrument | What it answers | How to re-run |
|---|---|---|
| `ledger-verify-matrix.py` | does every row parse to its table's column count, what is the status histogram, how many rows are open | `py -3 ledger-verify-matrix.py <path-to-matrix>` |
| `ledger-escape-history.py` | which §2.1 rows carry literal pipes, which repair is content-preserving | `py -3 ledger-escape-history.py <copy-of-matrix>` then `--write` |
| `ledger-matrix-scope.py` | exactly which rows this PR touched, and that no other byte moved | run from the clone with the branch checked out |
| `ledger-reconcile-lines.py` | per commit since 2026-12-09: code touched, matrix touched, PR number, evidence bundles named | `py -3 ledger-reconcile-lines.py` |
| `ledger-agg-census.py` | aggregates over the recorded commit list | `py -3 ledger-agg-census.py ledger-shape-after.txt` |
| `ledger-name-census.py` | which recent `docs/workspace/evidence/` directories the matrix text actually names, and the status histogram | `py -3 ledger-name-census.py` from the clone |
| `ledger-replay-main.py`, `ledger-splice-history.py`, `ledger-normalise-crlf.py` | the recovery of §10: replay of the requirement-table edits, the gated splice, the line-ending fix | see `ledger-replay-note.txt` |
| `ledger-rerun-control.py` | that the shipped escape tool reproduces the committed block from the base and keeps the rest of the file | `py -3 ledger-rerun-control.py` from the clone |
| `ledger-ci-leg.py` | whether hosted Actions jobs on a given sha run steps, whether `UNSTABLE` means conflict, whether a deployed Preview exists and is reachable | `py -3 ledger-ci-leg.py <out> [sha]` from this bundle |
| `ledger-glyph-delta.py` | which non-ASCII codepoints this branch adds over `origin/main`, and whether any CJK or Arabic one moves | `py -3 ledger-glyph-delta.py` from this bundle |
| `ledger-landing-proof.py` | that the squash merge lands exactly the tree this branch carries, with the gated ledger blob inside it, and that the instrument can tell that from a coincidence | `py -3 ledger-landing-proof.py --predict`, then `--prove <sha-of-the-squash-commit>` |
| `ledger-gate-landing.py` | the gate for the landing-proof commit itself: blob unmoved, seventeen instruments compiling, shape/scope/determinism/glyph green, landing control firing | `py -3 ledger-gate-landing.py` from this bundle |

`ledger-shape-before.txt` and `ledger-shape-after.txt` are the raw transcripts, including exit codes.
`ledger-gate.txt` is the PR gate: the compile sweep with its planted-syntax control, the two
committed tests that name the matrix (51 passed), the shape verifier, the scope control and the
glyph scan, each with its exit code.

The column rule this file uses is CommonMark/GFM: a cell separator is an unescaped `|`; a literal
pipe inside a cell must be written as a backslash-pipe, including inside inline code. Six columns
for the requirement table (§2), four for the history table (§2.1). Splitting rows on a plain
`split("|")` is wrong on this file and produced three phantom defects in an early draft of this
audit; the shipped instruments use a negative-lookbehind regex instead.

## 2. Finding: the ledger rendered broken in eighteen places

On the base, `ledger-verify-matrix.py` reports:

```
main_rows=104 main_shape_problems=2
history_rows=110 history_shape_problems=16
VERDICT=RED
```

Requirement table: DOC-002 (7 cells, from an inline `deliverable=true` tri-state list) and RES-007
(9 cells, from an inline verb list). History table: sixteen rows whose evidence cells contain
literal pipes — nineteen of them inside inline code (CSS custom-property lists such as
`--cp-p6-font-family|font-size|row-height`, enum lists such as `construction|oil_gas|infrastructure`,
a `grep 'x|y'` pattern), one of them a prose pipe, and one row (the 2026-11-14 SCH-004 entry) that
is actually two rows concatenated on a single physical line through a `. || 2026-11-14` seam.

The repair inserts 42 escapes (18 on the base, 60 now) and splits that one seam into two rows. It
changes no word. Three rules decide whether a pipe is literal, and they are applied in order:
inside an inline code span; lacking a space on at least one side; and, only when a row still has
exactly one cell too many, the last interior pipe (which cannot be a real boundary because the
trailing terminator is the final character of the line).

Controls, all recorded in `ledger-matrix-scope.txt`:

- **content preservation** — flattening the history table (deleting every pipe and every space)
  gives 276,687 characters on both sides of the change: `history_content_preserved=True`.
- **negative control** — appending one character to a salvaged row makes the same comparator
  unequal: `negative_control_history=True`, so the equality above is not a blind pass.
- **determinism** — running the escape tool against a pristine copy of the base reproduces the
  same 17 repairs and the same seam split (`ledger-shape-after.txt`, lines 3-22).
- **scope** — 99 of 104 requirement rows are byte-identical, the five that changed are
  `PRO-002, TOOLS-001, DOC-002, RES-007, AUTH-001`, of which DOC-002 and RES-007 are escapes-only,
  and the prose outside both tables is identical: `outside_tables_identical=True`.

After: `main_rows=104 main_shape_problems=0`, `history_rows=116 history_shape_problems=0`,
`VERDICT=GREEN`.

`ledger-glyph-scan.py` ran over the two new documents (`ledger-glyph-scan.txt`): both are CLEAN, no
literal backslash-u escapes and no CJK or Arabic-block codepoint. For the matrix itself the honest
comparison is a delta, and `ledger-glyph-delta.py` computes it against `origin/main`'s blob
(`ledger-gate-final.txt`, section 6): 55 non-ASCII codepoints on each side, with three count changes
only — SECTION SIGN +1, EM DASH +8, RIGHTWARDS ARROW +3, all of them the typography of the five new
§2.1 rows (a section reference, prose dashes, and `MISSING → WIRED_WRITE` arrows). No Arabic-block or
CJK codepoint moves: the Persian labels the ledger already carries are untouched by this PR.

No committed test guards either table's shape (`git grep -l traceability-and-acceptance origin/main`
over `tests/` returns nothing). That is recorded as a gap, §9 proposes the instrument to close it;
this PR does not add a test file, since the matrix has no test of its own to extend.

## 3. Finding: three rows contradicted merged reality

Since 2026-12-09 main received 282 commits. 136 of them touched product or client code; only 19 of
those also touched the ledger, and 32 commits touched the ledger at all (`ledger-shape-after.txt`).
That gap is how a ledger goes stale: a unit lands by squash merge, its register says explicitly
that the matrix row "is the owner's to move", and the row keeps its pre-implementation token.

Three requirement rows were in that state and are now realigned. In each case the token moved to
`WIRED_WRITE` and no further; the previous inspection text is kept verbatim, marked superseded.

- **PRO-002 — Apply Actuals.** The row still read `MISSING (Apply Actuals)` although PR #2330
  squash-merged as `5ddc866c4` on 2026-12-09T14:06:14Z with six routes under
  `/api/projects/<id>/p6/apply-actuals`, the append-only `apply_actuals_runs` /
  `apply_actuals_periods` stores and its own register. The register's legs are transcribed as it
  states them (python 14 suites 358 passed / 0 failed; web 8 files 159 / 0; live witness exit 0;
  socket witness with the 400 not-forward refusal; web witness 90 PASS / 0 FAIL; `npm test` 1887
  then preview-server 16 / 16) and are deliberately not summed.
- **TOOLS-001 — Tools > Project Checker.** The row still read `MISSING` although PR #2370
  squash-merged as `45438e72a` on 2026-12-15 with 22 checks, three served routes and four test
  files holding 23, 29, 18 and 8 test functions. Six owner decisions in `OPEN_DECISIONS`
  (`src/construction_pm/project_checker_api.py:51`) stay open, and that bundle holds an audit plan
  but no served or browser witness transcript.
- **AUTH-001 — a user changes their own password.** The row read `NOT_AUDITED` with two line
  citations that no longer point where they did on `327de401c` (`production_web.py:638` is a
  `max_age` expression now, `:671` is a comment). This bundle's pass is the first evidence on the
  row: the route dispatches at `production_web.py:503` to `_change_password` at `:672`, which calls
  `identity.change_password` at `:705` over `identity_session.py:449`; the policy refusal is
  `password_policy_error` (`:133`, `PASSWORD_TOO_SHORT` at `:138`); `tests/test_production_web_app.py`
  witnesses rehash-plus-revoke, the wrong-current-password refusal (403
  `CURRENT_PASSWORD_INVALID`) and the policy/CSRF refusals (400 `PASSWORD_TOO_SHORT`, 403
  `CSRF_TOKEN_INVALID`). The client form exists in `apps/web/src/personal-workbench.ts` in both
  locales and is mounted from `apps/web/src/main.ts:8263`. The divergence from Help — which puts the
  command on Edit, User Preferences, the Password tab (corpus 6262-6284, printed pages 82-83, and
  the Change Password dialog at 29755-29757) — is recorded, not rewritten. None of the seven tests
  in `apps/web/src/personal-workbench.test.ts` touches the password form, and no browser witness
  exists, so the row is explicitly not VERIFIED.

Five dated rows were added to §2.1, newest first, so every status token has a history entry naming
the commit it is measured on: one per realignment above, one for the shape repair and the census,
and one for the environment re-measurement of §7, which closes no row.

## 4. Triage of the token-versus-body detector

`ledger-reconcile-lines.py` also flags rows whose leading token disagrees with a status word used
later in the same cell. On the base it flagged eleven rows. Only three were real staleness (§3).
The rest are the instrument's own limitation, and this is the honest ledger of them:

- `L83 SCH-006` — token is VERIFIED, body names WIRED_WRITE because it narrates "was `WIRED_WRITE`
  until the 2026-12-14 §12 click named below". A promoted row, not a contradiction.
- `L89 TRK-001`, `L90 TRK-002` — compound tokens ("WIRED_READ (four tracking views); WIRED_WRITE
  (the register window …)"); the detector reads the first word only.
- `L113 TOOLS-003`, `L118 PRO-004`, `L122 RES-006`, `L130 ADM-005` — the body contains the words
  BLOCKED, "not VERIFIED" or MISSING inside a narrative about blocked legs or a prior state.
- `L125 TRK-003` — genuine staleness, but the row is line 1's (its own body records "amended
  2026-12-13 by line 1's TRK-003 unit"), and `docs/audit/fix-log-commandbar.md` carries that unit.
  Left as it is, named in §5 so line 1 can move it with its own evidence.

## 5. Open rows and the line that owns them

After this PR the ledger holds 104 requirement rows: 7 VERIFIED, 3 NOT_APPLICABLE, 65 WIRED_WRITE,
12 WIRED_READ, 9 NOT_AUDITED, 6 MISSING, 2 SHELL_ONLY — 94 rows are not closed in the Help-parity
sense, because only VERIFIED plus NOT_APPLICABLE ends a row.

The open rows split as follows. "claimed" means a document outside the matrix names the row; the
audit line's own `line3-audit-followup-2026-12-07/matrix-recount-2026-12-10.md` names most of them,
which is a backlog, not another line's work.

| Row | Token on main | Claimed outside the matrix by | Read |
|---|---|---|---|
| TRK-003 | MISSING | `docs/audit/fix-log-commandbar.md` | line 1 built the surface; the token lags its own body — line 1's to move |
| CUBI-003 | NOT_AUDITED | `docs/audit/fix-log-scenario.md` | line 2 (scenario/Reflections) scope |
| REF-001 | MISSING | `docs/ai-workbench/AI_ASSISTANT_V1_CAPABILITY_ROADMAP.md`, scenario register | ai-assistant / line 2 |
| REF-002 | MISSING | `docs/engineering/CUBI_REFERENCE_PROJECTS_IMPORT_MAPPING.md` | reference-import work, line 2 |
| WS-010 | NOT_AUDITED | `docs/architecture/SCENARIO_SERVICE_DECISION_REGISTER.md` | line 2 |
| SCH-005 | NOT_AUDITED | `docs/governance/PROJECT_STATE_LEDGER.md`, `docs/qa/CUBI_V26_EXECUTION_CHECKPOINT.md` | schedule line |
| ADM-004, ADM-006 | NOT_AUDITED | audit line recount only | unclaimed by any implementation line |
| CUBI-001, CUBI-002 | NOT_AUDITED | audit line recount only | CUBI-product requirements, no code claimed |
| TOOLS-002 | SHELL_ONLY | audit line recount only | shell exists, behaviour does not |
| PUB-001 | SHELL_ONLY | audit line recount only | publish layouts: shell only |
| TOOLS-004, TOOLS-005 | NOT_AUDITED | TOOLS-005 also in the line3 TOOLS-003 bundle | next audit-line candidates |
| TOOLS-006 | MISSING | audit line recount only | real gap, buildable; see the TOOLS-006/007 audit findings in §8 |
| TOOLS-007 | MISSING | audit line recount only | D-50 refuses it and Help refutes the row |
| WS-011 | NOT_AUDITED | audit line recount only | workspace surface, unclaimed |

A second traceability gap, measured not inferred: 30 evidence directories created under
`docs/workspace/evidence/` between 2026-12-10 and 2026-12-16 are never named anywhere in the matrix
text, while 17 are named (`ledger-shape-before.txt`, the NAMED/ABSENT census). Examples of the
unnamed ones: `line5-portfolio-v26-2026-12-11`, `sc24-checker-read-normalization-2026-12-14`,
`workbook-roundtrip-2026-12-14`, `documents-v26-2026-12-14`, `line3-tools001-project-checker-2026-12-10`.
Witness exists on main without a ledger pointer to it. Naming each bundle in its row is the owning
line's edit; the audit line can do it as a follow-up pass if the owner wants the matrix to be the
single index.

## 6. Five-line roll-up as the ledger sees it

- **line 1 (command bar / toolbar, structure):** CB-* work lands through main (`CB-36` in
  `fa6d97304`); its TRK-003 row still reads MISSING though the unit is merged — one token behind.
- **line 2 (scenario / Reflections, decision register DEC-001..DEC-013):** owns the sc22-sc31
  bundles, four of which the matrix never names; WS-010 and CUBI-003 sit on its own register.
- **line 3 (audit, this line):** reconciled PRO-002, TOOLS-001, AUTH-001 here; holds TOOLS-006 as
  the next buildable Engineering gap and TOOLS-007 as a refusal to record rather than build.
- **line 4 (enterprise / admin / EPPM):** EPPM-001, EPPM-002 and LEGAL-001 are NOT_APPLICABLE by
  the owner's scope decision; ADM-004 and ADM-006 remain unclaimed NOT_AUDITED rows.
- **line 5 (workstation, publishing, reports):** the `line5-*` bundles exist for portfolio,
  publish-layouts, reports-flyout, print-letters and chart-box; the corresponding rows (WS-010,
  WS-011, PUB-001) are still NOT_AUDITED or SHELL_ONLY, so this is the widest code-versus-ledger
  gap of the five.

## 7. Environment blockers: cited, then re-measured on this head, and two of the three fell

The first draft of this section cited the three standing blockers from the units
that met them (`adm005-2aeeeb041-ci.txt`, `tools003-c3c7fee00-ci.txt`,
`tools003-c3c7fee00-walk-block.txt`): hosted Actions jobs finish with zero steps,
Vercel refuses previews from a private organisation on the Hobby plan, and the
Chromium walk needs a free-RAM window this 2C/4T host has not funded (95 rounds
against a 2.6 GB floor). A docs PR has its own head, so its own CI leg is
measurable; `ledger-ci-leg.py` was run against `2dfbfeda5` twice — while the python
matrix was still in flight (`ledger-ci-leg.txt`) and after it settled
(`ledger-ci-leg-settled.txt`). Two of the three inherited claims no longer hold and
the third changed shape. Recording that here is the audit line's job, and nothing was
promoted because of it.

- **Hosted Actions is not producing zero-step jobs on this head, and its python
  matrix is green on it.** Run `49794914114` (`Client Typecheck`) finished
  `conclusion=success`, four jobs of nine steps each with the steps actually executed
  (`Set up job`, `Checkout`, `Set up Node`, `Install dependencies`, `Typecheck`,
  `Runtime tests`, the post steps, `Complete job`). Run `49794914165`
  (`ConstructionPM CI`) carries `test (3.11)`, `test (3.12)`, `test (3.13)`; in the
  first reading all three sat in `step 6 Run test suite`, and in the settled reading
  the run is `status=completed conclusion=success` with each job at ten completed
  steps. Every one of the eight check-runs attached to `2dfbfeda5` is
  `completed / success` (`ledger-ci-leg-settled.txt`, lines 21-28). The zero-step
  finding was true of the runs the earlier units inspected; it is not a property of
  this repository now.
- **`mergeStateStatus=UNSTABLE` is a pending leg, not a conflict.** The census
  records `mergeable=MERGEABLE`, `mergeStateStatus=UNSTABLE`, `state=OPEN`, with
  `checks=9 pass=6 pending=3`; the three pending names are exactly the
  `test (3.11/3.12/3.13)` jobs above, and the Vercel contexts (`Vercel Preview
  Comments` and `Vercel – cubi-web-preview`) were already `pass`. The branch is level
  with `origin/main` (`git rev-list --count HEAD..origin/main` = 0).
- **The repository-wide census is not "100 failures in the last 100 runs".** Three
  readings of the same command, minutes apart: `failure=78 success=19 None=3`, then
  `failure=75 success=21 None=4`, then `failure=73 success=25 None=2`. The window was
  moving because runs were still finishing, including this PR's own. Per-workflow at
  the second reading: `Client Typecheck` 24 failures / 9 successes, `ConstructionPM
  CI` 25/3, `ConstructionPM Web CI` 23/4, the two PostgreSQL integration suites 3/3,
  `Graph Update` 1, `Runner Diagnostic` 1. Read it as a window over a busy repository,
  not as a verdict on this PR.
- **A deployed Preview now exists for this head, and it is not reachable
  anonymously.** Two Vercel projects still fail, but with a specific current reason
  that is not the Hobby-plan sentence: `There is no GitHub account connected to this
  Vercel account`, for `consttruction-pm-platform-web` and
  `consttruction-pm-platform-public`. The third, `cubi-web-preview`, deployed and
  published `cubi-web-preview-git-docs-line3-ledger-reconc-f4e9dc-hasan-28ad.vercel.app`.
  One unauthenticated GET of that host returns `http_code=200` on
  `https://vercel.com/login?next=%2Fsso-api…` — Vercel Deployment Protection
  redirects to SSO (`redirected_to_vercel_sso=True`). The deployed-Preview click is
  therefore blocked by authentication, not by the absence of a deployment.
- **The local Chromium walk was not re-tested here.** This PR needs no browser, and
  taking a free-RAM measurement would have meant starting a walk on a host whose
  four preview servers and parallel runners are off-limits to this line. The 95-round
  floor from `tools003-c3c7fee00-walk-block.txt` stays as that unit recorded it.

Consequence, stated rather than acted on: the click-dependent promotions of §8
(PRO-002, TOOLS-001, AUTH-001, ADM-005) no longer need a deployment to be created,
they need a way to reach the one that exists — Vercel SSO for that preview, or a
local Chromium walk in a funded RAM window. The hosted-CI leg is the one blocker this
census retires outright on `2dfbfeda5`: the python matrix and the client typechecks are
green there, which is precisely the evidence `tools003-c3c7fee00-ci.txt` and
`adm005-2aeeeb041-ci.txt` could not obtain. It retires a reason, not a status: the
witnesses those rows still need are browser witnesses, and a green suite on a docs head
is not a click. No row in this PR is promoted on the strength of these numbers, no token
moved because of them, and the owner's ruling is still what stands between
`WIRED_WRITE` and `VERIFIED`.

## 8. TOOLS-006 and TOOLS-007, the next audit rows

The read-only audit of these two rows (delivered 2026-12-16, no writes) concluded:

- **TOOLS-006 is a real, buildable gap.** Help states the adjusted-units arithmetic the row needs
  (a 400 h assignment plus a 50 % change becomes 600 h), the resource-type set exists
  (`src/construction_pm/p6_resource_master_repository.py:8`), the activity write path is already
  revision-guarded (`activity_master_repository.py:217` and `:511`), the field registry has a weight
  field to hang the arithmetic on (`p6_field_registry.py:389`, `activity.estimated_weight`), and the
  Tools insertion point in `apps/web/src/workspace-desktop-shell.ts` is already used by TOOLS-003.
  What is missing is persistence and computation: `grep -rn adjusted_unit src` returns zero hits on
  `72547d648`, so no table stores and no function derives an adjusted figure. Two owner decisions
  gate the build: the weight basis and the exact adjusted-units formula.
- **TOOLS-007 should not be built as written.** D-50 refuses it — recorded at
  `docs/qa/CUBI_V26_ADMIN_GUIDE_G57530-01_CLOSURE_2026-12-04.md:470` ("Visualizer stays out of
  `MODULES` by decision, not by omission") and applied in row 23 of that guide (line 167), which
  keeps PARTIAL precisely because of it. The gate already answers an unknown module
  (`evaluate_module_gate`, `src/construction_pm/privilege_gates.py:960`), the module list itself
  lives in `security_privileges.MODULES`, and the Visualizer clause the row leans on belongs to
  VIZ-001 as an unmapped gap in `p6_code_reference.py`. The row needs the owner's ruling: rewrite
  the clause to what Help supports, or close it as NOT_APPLICABLE with D-50 as the reason.

Recommended order, cheapest evidence first: (1) promote the matrix shape check into a committed
test (§9); (2) TOOLS-006 build after the two owner decisions; (3) TOOLS-007 ruling, then a one-line
ledger change; (4) the bundle-naming pass of §5; (5) the click-dependent promotions (PRO-002,
TOOLS-001, AUTH-001, ADM-005) — §7 shows the deployment is no longer the obstacle for (5), an
authenticated path to the existing preview or a funded Chromium window is, and the owner's ruling
is still required for the token itself.

## 9. What this PR does not do

- It does not mark any row VERIFIED, and it does not change a row that belongs to another line's
  in-flight unit; §4 and §5 name those rows and their owners instead.
- It does not touch product code, routes, registers, data or settings, and it does not re-run a
  witness another line already produced; every figure here is transcribed from a committed
  transcript and pinned to the commit it was measured on.
- It does not present `resolve_site_launchable` as an operational capability.
- It proposes one instrument it does not itself commit: `ledger-verify-matrix.py` is ready to become
  `tests/test_v26_matrix_shape.py` (assert 104 six-cell rows, four-cell history rows, and a
  planted-mismatch control so the assertion cannot pass vacuously). That file belongs with a code
  leg, so it waits for the owner's nod rather than riding in on a docs PR.
- The ADM-005 landing-proof files (`adm005-landing2-proof.py`, `adm005-landing2-proof.txt`) are
  carried here, as the owner directed, and are not reopened: they are copied verbatim into this
  bundle and their content is unchanged.

## 10. Disclosure: one tool bug, its blast radius, and the recovery

While the §2.1 repairs were being applied, `ledger-escape-history.py` had a defect: it rebuilt the
file from the history block only, dropping the 139 lines before it and the 177 after it. The output
was written before the defect was noticed, so the working copy briefly held 115 rows and no header.

It cost nothing and it is fully recoverable, and here is the proof rather than the apology:

- the repaired block was saved before the restore, so no repair work was lost;
- the file was restored from the index (`git checkout --`), and the six requirement-table edits were
  replayed verbatim from the recorded edit calls (`ledger-replay-note.txt`), each anchor asserted to
  match exactly once;
- the splice was gated by the content control of §2 (276,687 flattened characters equal, negative
  control firing) and by the shape verifier, both of which ran on the recovered file;
- the committed result is the scope report of §2: 5 requirement rows, 5 new history rows, 1 split,
  nothing else. `git diff --numstat` against `origin/main` on the final tree is 27 insertions and 21
  deletions in one file, which is exactly 21 changed lines plus the five new rows plus the seam
  split. The two later commits (`af6b7d5ba`, the §7 census) add only evidence files and, in the
  ledger itself, one history row plus one corrected digit in the census row (§2.1 read 139
  code-touching commits where the instrument recorded 136); the requirement rows have not moved
  since, and `ledger-rerun-control.py` still reproduces the repaired block byte for byte.

A second, smaller self-correction belongs here because it was made before the merge rather than
discovered after it. The first version of `ledger-landing-proof.py` pinned the branch head as a
constant, and its `--predict` transcript was recorded against `ee921483a`. Committing that
transcript creates a new head, so the file would have carried a prediction of a tree that is no
longer the PR head and the instrument would have been proving the wrong commit. It now reads the
head live from `gh pr view 2492 --json headRefOid`, with `--head` as an override, while the matrix
blob `44495558c2264b5e6cabb742ae12352a7ae94d90` stays pinned because that is the value the gate
recorded. Both runs and the firing control are in `ledger-landing-prediction.txt`; the prediction
for the head that is actually merged is taken after the push and posted as a comment on the PR,
since `main` cannot receive a post-merge transcript without a second PR.

The instrument shipped in this bundle no longer has that defect: it now writes
`lines[:start] + repaired + lines[end:]`, and the scope control above is what any future run of it
would be judged by.
