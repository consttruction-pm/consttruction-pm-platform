# PWRC-22 — the project-website witness compared its page counts to a number it never measured

**Unit.** Line 3, `apps/web/e2e/project-website-v26.mjs`. Register row **D-745**. Branch
`line3/pwrc22-row86-green-witness-2026-12-29`, cut from landed main `19a0d31c3946b005910833ebffb514c7b836ae85`.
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
| report | `witness.json`, 3,784 B, sha256 `6882720306`, byte-identical to the artifact | this pack |
| harness log | `logs/project-website-v26.mjs.log`, 1,817 B, sha256 `0f7dd255af`, byte-identical | this pack |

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
worktree on this host, preserved rather than re-flowed. Byte-level application, anchor uniqueness asserted, each
step printed in `logs/repair.log`.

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

## Gates on the branch, before it was offered

Every rc and every quoted line below is lifted from `logs/gates.log`, which is two battery prints concatenated verbatim. Print 1 (P6a-P6g) ran under a 15-minute wrapper limit and its shell was reported killed while the last leg was still expected; reading the file afterwards showed the print had completed on its own - `30 passed in 641.43s`, rc=0. Print 2, launched on the assumption that the leg had been cut, re-ran the same command (`30 passed in 403.45s`) and added P6h. Both prints are kept, so the tracked legs stand on two independent runs of one command rather than one reading. Nothing here is a summary.

| gate | print | rc | the line that decides it |
| --- | --- | --- | --- |
| `P6a the line-regime fence, --check` | 1 | 0 | audited 1057 files, 0 findings: lf-needle-on-raw-read=0, bare-lf-split-on-raw-read=0, crlf-needle-on-read=0<br>3 claims, 0 refusing |
| `P6b the line-regime fence, --control` | 1 | 0 | control 3 plants, 0 not biting |
| `P6c register-decision-numbers --check --base=<landed main>` | 1 | 0 | register 74 row headings, 74 distinct, max D-745, 0 duplicated, 0 malformed, 164 lead-in paragraphs, 0 glued, 73/74 headings separated, 1 flush (1 she<br>base 19a0d31c3946b005910833ebffb514c7b836ae85: 73 headings, 0 lost here<br>sheltered: D-613 at line 675 - named in register-decision-numbers.exceptions, not rewritten here |
| `P6d register-decision-numbers --control` | 1 | 0 | decision-row-lost-from-base: bites (every row the base ref carries must still be present here)<br>control 7 plants, 0 not biting; the unmutated copy refuses 0 ways |
| `P6e line5-closure-census` | 1 | 0 | census keyboard=136 ({"VERIFIED":91,"BLOCKED":21,"DOCUMENTED DIVERGENCE":24}) context=193 ({"VERIFIED":180,"BLOCKED":9,"DOCUMENTED DIVERGENCE":4}) sea<br>census toolbar=139 ({"MATCH":84,"ENTERPRISE_SCOPE":6,"PARTIAL":28,"GAP":15,"DOCUMENTED_DIVERGENCE":5,"P6_DESKTOP_ONLY":1}) register=141 rows, line-5 v<br>GREEN: line 5's four ledgers and its witness rows are in the closed dispositions this census pins |
| `P6f build-key-matrix --check` | 1 | 0 | CHECK NOTE dump_head catalogue=45d2c2b05:ancestor probes=45d2c2b05:ancestor audited=19a0d31c3<br>CHECK RESULT GREEN written=0 compared=3 eol_only=3 |
| `P6g the tracked pytest legs that read what this unit moves` | 1 | 0 | 30 passed in 641.43s (0:10:41) |
| `P6g the tracked pytest legs that read what this unit moves` | 2 | 0 | 30 passed in 403.45s (0:06:43) |
| `P6h this unit's own test file, on the branch as it stands` | 2 | 0 | 11 passed in 9.76s |

9 blocks, all rc=0, checked by this script before it would write a line of markdown.

## Inventory

Bytes, sha256 prefixes and line regimes are measured off the files in this directory at the moment this file was written. `witness.md` is not in its own table; `logs/seam-after-commit.log` joins the pack in the commit that follows this one, because it can only be printed once this unit has a head of its own.

| path | bytes | sha256 (10) | CRLF | bare LF | what it is |
| --- | --- | --- | --- | --- | --- |
| `logs/gates.log` | 4182 | `e595caa7ed` | 60 | 0 | the gate battery: P6a-P6g from the first print, P6g again and P6h from the second |
| `logs/project-website-v26.mjs.log` | 1817 | `0f7dd255af` | 0 | 28 | the harness's own log from that run, copied byte-for-byte |
| `logs/register-row.log` | 793 | `7baae5b0f0` | 14 | 0 | the register census before and after D-745 |
| `logs/repair.log` | 8258 | `b46bbb503f` | 107 | 0 | the byte-level hunks (P2) and the comment corrected against the evidence (P3) |
| `logs/seam-survey.log` | 1530 | `f6f084c411` | 25 | 0 | which open PRs claim which register numbers, before D-745 was taken |
| `logs/validation.log` | 2922 | `a7fb6f0187` | 59 | 0 | node --check, the 71-test selector suite, the before/after preflight profile, the tracked legs |
| `logs/witness-run.log` | 5849 | `a209ba7d8a` | 88 | 0 | run metadata, jobs, artifact harvest; keeps the 404 attempt as the mis-invoked reading |
| `witness.json` | 3784 | `6882720306` | 0 | 105 | the artifact's report, copied byte-for-byte |
