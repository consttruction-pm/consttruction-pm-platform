# PWRC-22 — the project-website witness compared its page counts to a number it never measured

**Unit.** Line 3, `apps/web/e2e/project-website-v26.mjs`. Register row **D-745**. Branch
`line3/pwrc22-row86-green-witness-2026-12-29`, cut from landed main `19a0d31c3946b005910833ebffb514c7b836ae85`
(PUB-001f, #2901), replayed onto `e0a8bde6b439af4282b8fb762b6be2e936fd7b62` (KB-07, #2902), then rebased onto
`94b776b569442cfbca13e9b5b804014749f3564b` (`feat(ai)`, #2900) — main's tip as this branch was offered. Both moves
are proved content-free in *What main did while this unit was drafted*.
**No product code, no `src/`, no workflow, no §2.1 matrix cell and no ledger row moved.**

## The run this pack is

| field | value | where it is printed |
| --- | --- | --- |
| workflow | `line5-browser-witness.yml` | `logs/witness-run.log` P1 |
| run id | 52435443388 | P1 |
| dispatch inputs | `harness=project-website-v26.mjs`, `sha=19a0d31c39…` | P1 |
| head_branch / ref | `main` (dispatched `--ref default`) | P1 |
| created → finished | 2026-12-29T02:44:43Z → 03:08:46Z | P1 |
| run status / conclusion | completed / failure | P1 |
| failed steps | 'Run project-website-v26.mjs against the served preview', 'Gate the artifact on the tested commit' | P1b |
| artifact | `project-website-v26` id 18110545809, extracted to a new directory holding nothing else | P1b |
| report | `witness.json`, 3,784 B, sha256 `6882720306` — the committed blob is the artifact byte for byte | this pack, `logs/committed-blob.log` P25 |
| harness log | `logs/project-website-v26.mjs.log`, 1,817 B, sha256 `0f7dd255af` — the same, 28 CR apart in the working copy | this pack, P25 |

The report's own fields: `gitHead == testedCodeSha == 19a0d31c39…`, `status: failed`, `passed: 5`, `failed: 1`,
scenario ids 01–06, `exceptions` / `consoleErrors` / `apiFailures` all empty, `capturedAt`
2026-12-29T03:08:19.322Z.

## The red, quoted

```
FAIL 06. Graphics tab assigns the project's layouts and the site serves their report pages
FAILED: Error: ASSERTION_FAILED: the graphics-free republish served 21 pages
    at file:///…/apps/web/e2e/project-website-v26.mjs:791:7
```

`logs/project-website-v26.mjs.log` lines 24–28. Scenarios 01–05 are `PASS` in the same file.

## What the run measured, and what it compared it to

| measured, in this one run | value | where |
| --- | --- | --- |
| plain site published by scenario 02 | **21** pages (`siteId ws-b8001437e75d`, `directory row79-witness-site`, `revision 1`) | `witness.json`, scenario 02 |
| graphics-free republish, scenario 06 | **21** pages | the error text above |
| what line 791 required | `Number(savedRow.cells[5]) === 8` | `git show 19a0d31c39:…` |

Two CI runs three days apart print the same plain count, and neither prints 8:

| pack | head | captured | scenarios | scenario 02 `pages` |
| --- | --- | --- | --- | --- |
| `docs/workspace/evidence/project-website-v26-ci-51871587624/witness.json` (ledger row 86's) | `e1c1cac1e…` | 2026-12-26T00:36:09.963Z | 6, passed 6 / failed 0 | **21** |
| this pack | `19a0d31c39…` | 2026-12-29T03:08:19.322Z | 6 recorded (of 10 declared), 5 / 1 | **21** |

`b68d3eb0d` (PUB-001b, #2848) introduced `pages > 8` and `Number(savedRow.cells[5]) === 8` at
2026-12-26T08:18:08+03:30 — 04:48:08Z, four hours after that first 21 — and `e04129086` (PUB-001c, #2853) copied
the pair into the reports scenarios (`logs/repair.log`, and the `git log -S` print in D-745). The older pack's
scenario 06 is 'Close dismisses the dialog', so the graphics and reports comparisons have never executed in CI.
Where the `8` came from is not recoverable from the evidence in the tree; this pack does not guess.

The product side is arithmetic, not opinion: `src/construction_pm/project_website.py` computes
`page_count=len(files)` (:1727, :1753, :1893) and the graphics pages are added into that same `files` dict
(`graphics/index.html`, `graphics/<index>.html`), so clearing an assignment returns exactly the plain set. 21 is
the product being right; the harness was quoting a number nothing measured.

## What closed on the way to the red

Scenario 01 passed, and its `legendReads` are `{"ms":0,"graphics":"Graphics",
"graphicsHtml":"<legend>Graphics</legend>"}` and the same pair at `ms:200`. That is PWRC-21's fix proven in CI:
the read, the markup from that same read, and the expected caption now agree, which is the question D-732 left
open and D-734 conditioned this dispatch on.

## The repair

13 added, 4 removed, six hunks, `git diff --check` clean. The file went 74,616 B / 1,194 CRLF / sha256
`744312666e` to 75,518 B / 1,203 CRLF / 0 bare LF / `b5a2fc6ee7` — the CRLF regime the checkout hands every
worktree on this host, preserved rather than re-flowed. As committed objects the same pair is 73,422 B /
`865ac3e3ff` to 74,315 B / `8d023aeac5`: the gap between the two readings is the CR count of the file, not a
difference in content, and `logs/committed-blob.log` prints both from the object store. Byte-level application,
anchor uniqueness asserted, each step printed in `logs/repair.log`.

| hunk | what it does |
| --- | --- |
| `main()` state | `let plainPages = 0;` beside the other module state |
| scenario 02 | stores `plainPages = pages;` after the measurement and its floor, with the comment saying why |
| scenario 06 | `assert(plainPages > 0, …)` then `pages > plainPages`, then `=== plainPages` on the graphics-free republish |
| scenario 07 | the same pair for the reports tab |

No assertion was softened: the growth comparison is still strict, the return-to-plain comparison is still an
equality, and both message strings now name the number they compared against.

## The gate that keeps it from coming back

`tests/test_pwrc22_plain_page_count.py`, eleven legs: no page-count comparison anywhere in the harness against a
numeric literal; four planted controls that put each retired line back and must convict; a `> 0` floor planted
outside the measuring scenario, which is a pin and must refuse; the wiring of `plainPages` from declaration to
store to both readers; the shipped *and* retired predicates executed by node against the numbers this pack carries;
the report's identity and tallies; the older pack's 21 and its pre-PUB-001b scenario 06; and the arithmetic that
keeps row 86 un-booked.

The controls earned their place. The guard's first pattern was
`(cells\[5\]|\bpages)\s*(op)\s*(\d+)`, which walks straight past `Number(savedRow.cells[5]) === 8` because the
closing paren sits between the operand and the comparison. Eight legs passed with that hole in place; the two
`*_equals` controls failed, and the shipped pattern now carries the paren. That run is the reason this file exists
in its current shape rather than the first one.

## What main did while this unit was drafted

Main moved twice between the cut and the offer, and the branch followed it both times.

| main moved to | landed | what it was | this unit's paths |
| --- | --- | --- | --- |
| `e0a8bde6b4` | 2026-12-29T03:36:07Z | KB-07 (#2902): the head-claims gate, its 53-row table, +100 lines in `tests/test_key_matrix_check.py`, one matrix cell | none of the 12; it added a gate this unit then had to answer |
| `94b776b56` | 2026-12-29T09:34:40Z | `feat(ai)` (#2900): the unified provider router channel, 31 paths | none of the 12; it does not touch the register either |

The second move is where a rebase could quietly rewrite content, so it is measured rather than asserted
(`logs/reseat.log`). `git patch-id --stable` over `e0a8bde6b4..4cd20eaf84` and over `94b776b56..8e00f04e20` is the
same id `c01cb64288656057250f4550ba2c2be9967993dc`: the change this unit contributes is one change. The three paths
it owns are the same objects at both heads — harness `b78a405b99`, register `4483a410f9`, guard `6d622c0dde` — and
the tree of `8e00f04e20` differs from that of `4cd20eaf84` in exactly #2900's 31 paths and nothing else.

The register heading census is the same at every base this unit has stood on: 73 headings, all distinct, max
`D-744`, at `19a0d31c39`, at `e0a8bde6b4` and at `94b776b56` — so `D-745` was free at each of them. The seated tree
is re-checked with `register-decision-numbers.mjs --check --base=<live main>`, which reads the base's 73 headings
and `0 lost here` on both later trees (`logs/gates-replay.log` and `logs/gates-seated.log`, P12d). The number is
derived from live main once more
before the squash (`logs/number-pre-land.log`), because the rule is that no two rows land under one heading.

The open seams were re-surveyed against this head rather than the cut one (`logs/seam-after-commit.log`): of the 40
highest-numbered open PRs against main, whose head objects this clone holds, `pairs merged clean: 17 | conflicts
naming the register: 0 | conflicts naming something else of mine: 23`, and of this unit's paths only the register is
shared — `the collision surface is the register row alone: no open PR moves the harness, the guard or the pack`. The
97 older open PRs are counted in the print and not merge-tree probed; a draft that has sat against a main this old
needs re-seating by its own owner whatever this unit does.

## KB-07's head-claims gate, and what the red on this machine is made of

The replay brought in a gate that did not exist when this unit was cut. KB-07 (#2902, main `e0a8bde6b4`, landed
2026-12-29T03:36:07Z) added `docs/qa/tools/v26-help-parity-audit/key-head-claims.mjs`, the 53-row table beside it, and
a pytest leg that runs the tool with `--check`. That leg is the only non-zero block in either later battery. On the
replayed tree P12h reading 1 refuses with 30 `HEADCHECK TABLE_STALE` lines and P12k ends
`1 failed, 67 passed in 790.65s` at `tests/test_key_matrix_check.py:1428` (`logs/gates-replay.log`); on the seated
tree the same two blocks refuse with 29 lines and `1 failed, 67 passed in 650.86s` (`logs/gates-seated.log`). Every
other block in the seated print came back rc=0 — the line-regime fence and its control, the register-number check and
its control, the closure census, the key-matrix check, and this unit's own guard at `11 passed in 9.37s` — or printed
an inventory rather than a verdict (P12a, P12i, P12j).

Nothing this unit does feeds that gate, and that is measured three ways. The tool's inputs are
`HEAD:docs/qa/CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.tsv`, `register-run-claims.json`, and git; all three are the
same objects at main and at this head (`logs/kb07-readings.log`, P14e3), and the matrix is not among the paths this
unit moves. Planting main's own matrix bytes and re-running reproduces the refusal exactly — same rc, same line count
(P12h reading 5, in both prints). Then the control: a detached `--no-checkout` worktree whose HEAD *is* `94b776b569`,
sharing this object store and this ref inventory, with the two booked inputs handed over as blobs proved equal to
each other (P15a), refuses with the same 29 objections, the same line numbers, and detail bodies that are the same
bytes (P15b). **The gate is red on main in this clone; nothing in this unit opened it.**

| reading | what it printed | where |
| --- | --- | --- |
| the tool's own control | `KEY_HEAD_CONTROL=1 --check` → rc=0, `HEADCHECK CONTROL PASS: all 12 plants behaved as the guard claims (7 refusals fired, 5 controls not accused)` — the instrument is sound, so the red is not a broken guard | `logs/gates-replay.log` P12h 2 |
| the derivation, redirected | `--emit` into `D:\Temp` → rc=0, `53 tokens {"commit":31,"fingerprint":3,"not-an-object":5,"run-id":14}`, the checkout left unwritten | P12h 3 |
| the table before the ref cleanup | 11 rows only in the derived table and 11 only in the committed one; by column: `ref_count` 11, `ref_names` 11, `state` 3, `harness_drift` 3, `booked_runs` 1, `kind` 1 — every gained ref name a `pr/<n>`, none lost | `logs/kb07-readings.log` P14e, P14e4 |
| the table after it | 1 row only in the derived table and 1 only in the committed one, and they are the same token | `logs/gates-seated.log` P12h 4 |

The mechanism sits in the tool: line 222, `git branch -r --contains <token>`, is its only ref input, and when the
replay battery ran this clone held 2,576 `refs/remotes/pr/*` pull heads that the register-number survey had fetched.
A clone that never ran that survey cannot see them.

Taking those refs out is the reading that stopped a wrong story. It moved the count from 30 to **29**, not to 0
(`logs/kb07-readings.log`, P20a/P20c), so "the survey refs account for the refusal" was falsified rather than repeated
— and the same cleanup is what makes P12h reading 4 on the seated tree say something precise: one derived row and one
committed row, the same token `089a315d3`, differing in the `kind` column alone.

That one cell is a fact about which objects *this clone* holds, and it is printed as one (`logs/kb07-readings.log`,
P23). `089a315d3` is HS-017's print-letters commit — P23a reads the object back as
`HS-017: S4 reads OK as apply-and-close, which S3's refusal had hidden since the product fixed it`, dated
2026-12-24T05:50:23Z, 1,401 bytes, `git cat-file -t` = commit. P23b: `merge-base --is-ancestor` returns rc=1 against
both `origin/main` and this HEAD, so nothing that lands can reach it. P23c: exactly one ref in this clone contains it,
`refs/heads/feat/line3-hs017-print-letters-s3`, with zero under `refs/remotes`. P23e: the remote has no such branch at
all — `git ls-remote --heads origin feat/line3-hs017-print-letters-s3` answers nothing. A fresh Actions clone therefore
cannot resolve the token as a commit, which is precisely the state the committed table was derived in. The tool sets
`kind` at line 302 from whether the token resolves as a commit, so the row reads
`commit-ref` in a clone that cannot reach that head — which is the reading the committed table carries — and
`commit` in this one. `--check` then compares *positionally* against a table the tool sorts by kind-then-token
(line 387), so a single row changing kind accuses every row beneath it: one content difference plus 28 positions is
the 29 stale lines. One clone-local object explains the whole accusation set.

Two things follow, and neither is a fix made here.

CI does not carry this verdict. `ci.yml` checks out at `fetch-depth: 1`, which makes
`tests/test_key_matrix_check.py`'s `_history_available()` (line 1014) false, so the leg skips there — printed at P12j
and P14b; run alone on this clone the leg is `1 failed in 19.82s` (P20d). No workflow names `key-head-claims.mjs`, and
`line5-browser-witness.yml`, which does fetch full history, never calls it.

The deleted refs were this clone's housekeeping, and the change is reversible: the 2,575 ref names were written to
`survey-refs.txt` before the deletion, one `git fetch` of the pull-head refspec restores them, and no branch, tag or
`origin/*` ref was touched — HEAD and `origin/main` are the same before and after (P20b). This unit does not ask the
gate to be loosened, and it does not re-derive anyone else's table from a machine that happens to hold an extra
object.

Reading 6 of P12h — the same tool with `KEY_HEAD_MATRIX` pointed at this register instead of the keyboard matrix — is
kept in the logs as the mis-invocation it is. Its `HEAD_AUTHORITY_NOT_ON_MAIN` lines (138 in the replay print, 140 in
the seated one) say nothing about this unit: column 0 of a markdown row is a sentence, not an `ENG-KEY-*` id.

## What this pack does not claim

That ledger row 86 is re-booked. It is not, and cannot be from this artifact: a VERIFIED row may only cite a run
on a main-reachable head, and this report is a `failed` one that recorded six of the ten scenarios the shipped
file declares. Row 86 keeps its citation to run 51871587624 until the green ten-scenario witness runs on the sha
this repair lands at — that is PWRC-23, and the two-step sequence is the one D-734 set.

That the growth comparisons (`pages > plainPages`) have run in CI. They have not. The equality is what the red
proved and what this unit re-takes; the strict inequality is what `page_count=len(files)` says must hold once a
layout is assigned, and PWRC-23's run is what will show it.

That PUB-001b's owed browser leg (task #26) or the §2 PUB-001 row of
`docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md` is resolved. Both stay as they
were, for the same reason: the witness that would book them has not run green yet.

## Gates on the branch

Three trees were measured, because main moved twice while this unit was drafted. `logs/gates.log` is prints 1 and 2, taken on the base the branch was cut from (`19a0d31c39`); `logs/gates-replay.log` is print 3, taken after the replay onto `e0a8bde6b4` (KB-07, #2902); `logs/gates-seated.log` is print 4, taken on the head this branch is offered with, `8e00f04e20` on `94b776b569` (#2900). Print 1 ran under a 15-minute wrapper limit and its shell was reported killed before the file had been read back; reading the print afterwards showed it had completed on its own (`30 passed in 641.43s`, rc=0), and print 2 - launched on the assumption that the leg had been cut - re-ran the same command (`30 passed in 403.45s`). Both are kept, so the tracked legs stand on two independent runs of one command rather than one reading. Every rc and every quoted line below is lifted from those files; nothing here is a summary. A block with rc=`i` printed an inventory and no verdict. Where a print counts the paths this unit moves (P12a: 12 paths, +1114 -4) it reads the committed tree at that moment; the logs this document writes afterwards join the same diff and are listed file by file in the inventory. One heading is the printing script's own stale label: in print 4 `P12l` still reads "on the replayed tree" while the verdict it carries is the seated one (`11 passed in 9.37s`, rc=0). Headings are lifted verbatim rather than retyped, so the mismatch stands where a reader can check it against `logs/gates-seated.log`.

### On the base this branch was cut from


| gate | tree | rc | the line that decides it |
| --- | --- | --- | --- |
| `P6a the line-regime fence, --check` | 1 | 0 | audited 1057 files, 0 findings: lf-needle-on-raw-read=0, bare-lf-split-on-raw-read=0, crlf-needle-on-read=0<br>3 claims, 0 refusing |
| `P6b the line-regime fence, --control` | 1 | 0 | lf-needle-on-raw-read: bites (a needle literal containing "\n" is matched against text this checkout reads through the host's line regime)<br>bare-lf-split-on-raw-read: bites (text read raw is split on exactly "\n" and its pieces are used whole, so a CRLF worktree hands them a trailing CR)<br>crlf-needle-on-read: bites (a literal containing "\r\n" is matched against a read outside a regime probe, pinning the verdict to one host's line regim |
| `P6c register-decision-numbers --check --base=<landed main>` | 1 | 0 | register 74 row headings, 74 distinct, max D-745, 0 duplicated, 0 malformed, 164 lead-in paragraphs, 0 glued, 73/74 headings separated, 1 flush (1 she<br>base 19a0d31c3946b005910833ebffb514c7b836ae85: 73 headings, 0 lost here<br>sheltered: D-613 at line 675 - named in register-decision-numbers.exceptions, not rewritten here |
| `P6d register-decision-numbers --control` | 1 | 0 | decision-number-duplicate: bites (no two rows may book the same `### D-<n>` number)<br>decision-heading-malformed: bites (a `### D` row heading must read `### D-<digits> ` plus a title)<br>decision-row-lost-from-base: bites (every row the base ref carries must still be present here) |
| `P6e line5-closure-census` | 1 | 0 | census keyboard=136 ({"VERIFIED":91,"BLOCKED":21,"DOCUMENTED DIVERGENCE":24}) context=193 ({"VERIFIED":180,"BLOCKED":9,"DOCUMENTED DIVERGENCE":4}) sea<br>census toolbar=139 ({"MATCH":84,"ENTERPRISE_SCOPE":6,"PARTIAL":28,"GAP":15,"DOCUMENTED_DIVERGENCE":5,"P6_DESKTOP_ONLY":1}) register=141 rows, line-5 v<br>GREEN: line 5's four ledgers and its witness rows are in the closed dispositions this census pins |
| `P6f build-key-matrix --check` | 1 | 0 | CHECK NOTE prose_heads quoted=4 unknown=0 from_dumps=45d2c2b05,535a915ab,19dfd040b from_ci_runs=95<br>CHECK NOTE dump_head catalogue=45d2c2b05:ancestor probes=45d2c2b05:ancestor audited=19a0d31c3<br>CHECK NOTE eol_only docs/qa/CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.tsv - committed as LF, checked out with 137 CRLF endings (357467B on disk vs 35 |
| `P6g the tracked pytest legs that read what this unit moves` | 1 | 0 | 30 passed in 641.43s (0:10:41) |
| `P6g the tracked pytest legs that read what this unit moves` | 2 | 0 | 30 passed in 403.45s (0:06:43) |
| `P6h this unit's own test file, on the branch as it stands` | 2 | 0 | 11 passed in 9.76s |

### On the replayed tree, `e0a8bde6b4`


| gate | tree | rc | the line that decides it |
| --- | --- | --- | --- |
| `P12a what the replay brought in (asked 2026-12-29T09:34:41Z)` | replay | i | CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.tsv main blob 358244 B 05d0651a79 / head blob 358244 B 05d0651a79 / same blob: True<br>key-head-claims.tsv                            main blob   5271 B d4eb3316e6 / head blob   5271 B d4eb3316e6 / same blob: True<br>CUBI_V26_HELP_DECISION_REGISTER.md             main blob 419824 B 5afd6bd52f / head blob 426796 B fb1eeb75bb / same blob: False |
| `P12b the line-regime fence, --check` | replay | 0 | audited 1057 files, 0 findings: lf-needle-on-raw-read=0, bare-lf-split-on-raw-read=0, crlf-needle-on-read=0<br>3 claims, 0 refusing |
| `P12c the line-regime fence, --control` | replay | 0 | control 3 plants, 0 not biting |
| `P12d register-decision-numbers --check --base=<new main>` | replay | 0 | register 74 row headings, 74 distinct, max D-745, 0 duplicated, 0 malformed, 164 lead-in paragraphs, 0 glued, 73/74 headings separated, 1 flush (1 she<br>base e0a8bde6b439af4282b8fb762b6be2e936fd7b62: 73 headings, 0 lost here<br>sheltered: D-613 at line 675 - named in register-decision-numbers.exceptions, not rewritten here |
| `P12e register-decision-numbers --control` | replay | 0 | decision-number-duplicate: bites (no two rows may book the same `### D-<n>` number)<br>decision-heading-malformed: bites (a `### D` row heading must read `### D-<digits> ` plus a title)<br>decision-row-lost-from-base: bites (every row the base ref carries must still be present here) |
| `P12f line5-closure-census` | replay | 0 | census keyboard=136 ({"VERIFIED":91,"BLOCKED":21,"DOCUMENTED DIVERGENCE":24}) context=193 ({"VERIFIED":180,"BLOCKED":9,"DOCUMENTED DIVERGENCE":4}) sea<br>census toolbar=139 ({"MATCH":84,"ENTERPRISE_SCOPE":6,"PARTIAL":28,"GAP":15,"DOCUMENTED_DIVERGENCE":5,"P6_DESKTOP_ONLY":1}) register=141 rows, line-5 v<br>GREEN: line 5's four ledgers and its witness rows are in the closed dispositions this census pins |
| `P12g build-key-matrix --check` | replay | 0 | CHECK NOTE prose_heads quoted=4 unknown=0 from_dumps=45d2c2b05,535a915ab,19dfd040b from_ci_runs=95<br>CHECK NOTE dump_head catalogue=45d2c2b05:ancestor probes=45d2c2b05:ancestor audited=4cd20eaf8<br>CHECK NOTE eol_only docs/qa/CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.tsv - committed as LF, checked out with 137 CRLF endings (358381B on disk vs 35 |
| `P12h KB-07 key-head-claims, six readings of one gate` | replay | i | - |
| `1. --check as the gate runs it` | replay | 1 | HEADCHECK TABLE_STALE line 4<br>HEADCHECK TABLE_STALE line 5<br>HEADCHECK TABLE_STALE line 6 |
| `2. KEY_HEAD_CONTROL=1 --check (plants outside the checkout)` | replay | 0 | CONTROL main-authority want=no-refusal caught=true findings=0 no line for this plant<br>CONTROL branch-witness want=no-refusal caught=true findings=0 no line for this plant<br>CONTROL booked-head-plain want=no-refusal caught=true findings=0 no line for this plant |
| `5. --check with the matrix planted from origin/main (identical` | replay | 1 | HEADCHECK TABLE_STALE line 4<br>HEADCHECK TABLE_STALE line 5<br>HEADCHECK TABLE_STALE line 6 |
| `6. MIS-INVOKED: KEY_HEAD_MATRIX pointed at the help decision r` | replay | 1 | why reading 6 means nothing: the tool's register constant is CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.tsv, so "no row id" is the keyboard row_id<br>reading 1 rc=1 / reading 5 rc=1 / same verdict on main's own bytes: True |
| `P12i the tokens that diverge, and why they are clone facts` | replay | i | ancestor of origin/main: no<br>ancestor of origin/main: no<br>ancestor of origin/main: no |
| `P12j is the new gate inside a tracked leg, and on what checkou` | replay | i | single byte is written, because a silently skipped carry reads to a reviewer as a repaired register;<br>def test_unknown_argument_is_refused_before_any_work_is_done(tmp_path) -> None:<br>def test_a_missing_redirect_directory_is_refused(tmp_path) -> None: |
| `P12k the tracked pytest legs that read what this unit moves, p` | replay | 1 | instrument did, green in a control run that always passed the knob and broken in exactly this leg.<br>encoding="utf-8", errors="replace", cwd=str(REPO), timeout=1800)<br>E         HEADCHECK TABLE_STALE line 29 |
| `P12l this unit's own test file, on the replayed tree` | replay | 0 | 11 passed in 5.45s<br>/ 11 passed in 5.45s |
| `P12 done in 1293 s` | replay | i | - |

### On the seated tree, `94b776b569` - the head this branch is offered with


| gate | tree | rc | the line that decides it |
| --- | --- | --- | --- |
| `P12a what the replay brought in (asked 2026-12-29T10:23:41Z)` | seated | i | CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.tsv main blob 358244 B 05d0651a79 / head blob 358244 B 05d0651a79 / same blob: True<br>key-head-claims.tsv                            main blob   5271 B d4eb3316e6 / head blob   5271 B d4eb3316e6 / same blob: True<br>CUBI_V26_HELP_DECISION_REGISTER.md             main blob 419824 B 5afd6bd52f / head blob 426796 B fb1eeb75bb / same blob: False |
| `P12b the line-regime fence, --check` | seated | 0 | audited 1065 files, 0 findings: lf-needle-on-raw-read=0, bare-lf-split-on-raw-read=0, crlf-needle-on-read=0<br>3 claims, 0 refusing |
| `P12c the line-regime fence, --control` | seated | 0 | control 3 plants, 0 not biting |
| `P12d register-decision-numbers --check --base=<new main>` | seated | 0 | register 74 row headings, 74 distinct, max D-745, 0 duplicated, 0 malformed, 164 lead-in paragraphs, 0 glued, 73/74 headings separated, 1 flush (1 she<br>base 94b776b569442cfbca13e9b5b804014749f3564b: 73 headings, 0 lost here<br>sheltered: D-613 at line 675 - named in register-decision-numbers.exceptions, not rewritten here |
| `P12e register-decision-numbers --control` | seated | 0 | decision-number-duplicate: bites (no two rows may book the same `### D-<n>` number)<br>decision-heading-malformed: bites (a `### D` row heading must read `### D-<digits> ` plus a title)<br>decision-row-lost-from-base: bites (every row the base ref carries must still be present here) |
| `P12f line5-closure-census` | seated | 0 | census keyboard=136 ({"VERIFIED":91,"BLOCKED":21,"DOCUMENTED DIVERGENCE":24}) context=193 ({"VERIFIED":180,"BLOCKED":9,"DOCUMENTED DIVERGENCE":4}) sea<br>census toolbar=139 ({"MATCH":84,"ENTERPRISE_SCOPE":6,"PARTIAL":28,"GAP":15,"DOCUMENTED_DIVERGENCE":5,"P6_DESKTOP_ONLY":1}) register=141 rows, line-5 v<br>GREEN: line 5's four ledgers and its witness rows are in the closed dispositions this census pins |
| `P12g build-key-matrix --check` | seated | 0 | CHECK NOTE prose_heads quoted=4 unknown=0 from_dumps=45d2c2b05,535a915ab,19dfd040b from_ci_runs=95<br>CHECK NOTE dump_head catalogue=45d2c2b05:ancestor probes=45d2c2b05:ancestor audited=8e00f04e2<br>CHECK NOTE eol_only docs/qa/CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.tsv - committed as LF, checked out with 137 CRLF endings (358381B on disk vs 35 |
| `P12h KB-07 key-head-claims, six readings of one gate` | seated | i | - |
| `1. --check as the gate runs it` | seated | 1 | HEADCHECK TABLE_STALE line 5<br>HEADCHECK TABLE_STALE line 6<br>HEADCHECK TABLE_STALE line 7 |
| `2. KEY_HEAD_CONTROL=1 --check (plants outside the checkout)` | seated | 0 | CONTROL main-authority want=no-refusal caught=true findings=0 no line for this plant<br>CONTROL branch-witness want=no-refusal caught=true findings=0 no line for this plant<br>CONTROL booked-head-plain want=no-refusal caught=true findings=0 no line for this plant |
| `5. --check with the matrix planted from origin/main (identical` | seated | 1 | HEADCHECK TABLE_STALE line 5<br>HEADCHECK TABLE_STALE line 6<br>HEADCHECK TABLE_STALE line 7 |
| `6. MIS-INVOKED: KEY_HEAD_MATRIX pointed at the help decision r` | seated | 1 | why reading 6 means nothing: the tool's register constant is CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.tsv, so "no row id" is the keyboard row_id<br>reading 1 rc=1 / reading 5 rc=1 / same verdict on main's own bytes: True |
| `P12i the tokens that diverge, and why they are clone facts` | seated | i | ancestor of origin/main: no<br>ancestor of origin/main: no |
| `P12j is the new gate inside a tracked leg, and on what checkou` | seated | i | single byte is written, because a silently skipped carry reads to a reviewer as a repaired register;<br>def test_unknown_argument_is_refused_before_any_work_is_done(tmp_path) -> None:<br>def test_a_missing_redirect_directory_is_refused(tmp_path) -> None: |
| `P12k the tracked pytest legs that read what this unit moves, p` | seated | 1 | instrument did, green in a control run that always passed the knob and broken in exactly this leg.<br>encoding="utf-8", errors="replace", cwd=str(REPO), timeout=1800)<br>E         HEADCHECK TABLE_STALE line 29 |
| `P12l this unit's own test file, on the replayed tree` | seated | 0 | 11 passed in 9.37s<br>/ 11 passed in 9.37s |
| `P12 done in 1076 s` | seated | i | - |

#### The non-zero blocks, and why they are carried rather than fixed here

P12h KB-07 key-head-claims (rc=1 on: gates-replay, gates-seated) came back non-zero for exactly one reason, and it is not this unit: KB-07's `key-head-claims.mjs --check`, six readings of one gate. On the replayed tree readings 1 and 5 refuse with 30 `TABLE_STALE` lines and on the seated tree with 29; reading 6 is a mis-invocation kept as diagnosis; readings 2, 3 and 4 - the tool's own control, the redirected derivation, and the row-by-row diff - come back green, and after the survey refs were deleted reading 4 narrows to one derived row against one committed row, the same token. The cause is this clone's objects, not this unit's diff: `089a315d3` is HS-017's print-letters commit, held by exactly one ref here (`refs/heads/feat/line3-hs017-print-letters-s3`, none under `refs/remotes`, no such branch on the remote), and the tool's `kind` column is chosen from whether the token resolves as a commit. A control worktree whose HEAD *is* main refuses with the same 29 objections, the same line numbers and the same detail bytes, so the gate is red on main on this machine; planting main's own matrix bytes reproduces it too. `logs/gates-replay.log` / `logs/gates-seated.log` (P12h) and `logs/kb07-readings.log` (P14e, P15, P20, P23) carry the readings, and the section "KB-07's head-claims gate" carries the argument.
P12k the tracked pytest legs that read what this unit moves (rc=1 on: gates-replay, gates-seated) came back non-zero for exactly one reason, and it is not this unit: four tracked pytest files, one leg of them: `test_the_head_claims_table_matches_the_committed_register`, KB-07's own leg, asserting the same `--check` verdict as P12h reading 1 and failing at `tests/test_key_matrix_check.py:1428` - `1 failed, 67 passed` in both prints. The other 67 legs are green. No workflow runs that leg on a real checkout: `ci.yml` checks out at fetch-depth 1 and `_history_available()` (line 1014) skips it, which is printed in the same battery (P12j). `logs/gates-replay.log` / `logs/gates-seated.log` (P12k) and `logs/kb07-readings.log` (P20d) carry it.

43 blocks over the three prints (10 of them inventories with no verdict); 8 non-zero readings of 2 declared blocks, all of them above. This script refuses to write the document if a block prints a verdict and comes back non-zero without being named here.

## Inventory

Bytes, sha256 prefixes and line regimes are measured off the files in this directory at the moment this file was written. `witness.md` is not in its own table. Each log is the verbatim text of a script print from `D:\Temp`, joined in the order it ran; nothing in them was typed for the document. The two copies of the CI artifact are listed at their working-copy size: as committed blobs they are the artifact byte for byte (3,784 B / `6882720306` and 1,817 B / `0f7dd255af`, zero CR), and this host's checkout re-flows them to CRLF, which is the 105 and 28 byte gap. `logs/committed-blob.log` prints both readings.

| path | bytes | sha256 (10) | CRLF | bare LF | what it is |
| --- | --- | --- | --- | --- | --- |
| `logs/committed-blob.log` | 5722 | `aa941a82b3` | 80 | 0 | the committed tree read out of the object store: artifact copies, harness blobs, line regimes (P9), re-taken at the offered head after two rebases moved the working copies to CRLF while the blobs stayed the artifact bytes (P25) |
| `logs/gates-replay.log` | 15910 | `41aa0fbc36` | 204 | 0 | the same battery re-taken after the replay onto e0a8bde6b4 (KB-07, #2902): P12a-P12l |
| `logs/gates-seated.log` | 13502 | `ee29551759` | 182 | 0 | the battery a third time on the seated tree, head 8e00f04e20 on live main 94b776b569 (#2900) |
| `logs/gates.log` | 4182 | `e595caa7ed` | 60 | 0 | the gate battery on the base this branch was cut from: P6a-P6g, then P6g again and P6h |
| `logs/kb07-readings.log` | 19380 | `19cd4372ed` | 257 | 0 | what KB-07 changed for this unit, the divergence decomposed cell by cell, the survey-ref cleanup, the control run at main, and the object facts behind the one row that remains (P14, P15, P20, P23) |
| `logs/number-pre-land.log` | 2014 | `5a3a3a6515` | 31 | 0 | the row number re-derived from live main immediately before this unit was offered: fetch, heading census, open PR heads, first free number (P18) |
| `logs/number-recheck.log` | 1066 | `858709f7a9` | 17 | 0 | the register number re-derived live across every ref this clone can see (P10) |
| `logs/project-website-v26.mjs.log` | 1845 | `a9316d9794` | 28 | 0 | the harness's own log from that run; the committed blob is its bytes exactly (1,817 B / `0f7dd255af`), the directory holds the CRLF checkout (P25) |
| `logs/register-row.log` | 2703 | `2db8b1c89a` | 41 | 0 | the register census before and after D-745, then the file as it stands after P13 |
| `logs/repair.log` | 8258 | `b46bbb503f` | 107 | 0 | the byte-level hunks (P2) and the comment corrected against the evidence (P3) |
| `logs/reseat.log` | 1992 | `60f33ea3c5` | 30 | 0 | the proof that the second reseat moved the base and not the content: patch-id, blob names, path sets, heading census at every base (P21) |
| `logs/seam-after-commit.log` | 10577 | `e9c0ee908b` | 109 | 0 | the seam re-taken against the head this branch is offered with: which open PR moves which of this unit's paths, and what merge-tree says about each pair (P17) |
| `logs/seam-survey.log` | 1530 | `f6f084c411` | 25 | 0 | which open PRs claim which register numbers, before D-745 was taken |
| `logs/validation.log` | 2922 | `a7fb6f0187` | 59 | 0 | node --check, the 71-test selector suite, the before/after preflight profile, the tracked legs |
| `logs/witness-run.log` | 5849 | `a209ba7d8a` | 88 | 0 | run metadata, jobs, artifact harvest; keeps the 404 attempt as the mis-invoked reading |
| `witness.json` | 3889 | `f575ea4521` | 105 | 0 | the artifact's report; the committed blob is its bytes exactly (3,784 B / `6882720306`), the directory holds the CRLF checkout (P25) |
