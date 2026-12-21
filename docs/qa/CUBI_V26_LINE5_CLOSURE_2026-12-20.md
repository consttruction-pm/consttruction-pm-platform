# Line 5 — closure envelope (command bar, toolbars, menus, command paths)

This file defines what "line 5 is closed" means and what is still open at the moment it was written. It is not a
journal of delivered units — that is `docs/audit/fix-log-commandbar.md` — and it is not a ledger: the four ledgers
below belong to the audit line and this file only reads them. What it adds is the one claim no single unit can
make on its own: every Help surface inside line 5's boundary sits in a closed disposition, and the rows that stay
open carry the reason, the dependency and (where it exists) the decision that would move them.

Boundary, from the journal: the per-window command bar and rail toolbars, the menu bar and its submenus, the icon
and hot-key/command paths, right-click menus, the clipboard commands, and the filter/search/display-setting
command paths. Grid/Gantt rendering, activity/WBS semantics, the Details pane, and server contracts for schedulers,
permissions and enterprise data are outside it.

## Status at `cad93a750` (CB-55's squash), re-run green on `288b0b359`

| ledger | rows | closed | still open, with a recorded reason |
| --- | --- | --- | --- |
| `CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.tsv` | 136 | 96 VERIFIED + 29 DOCUMENTED DIVERGENCE | 11 BLOCKED |
| `CUBI_V26_CONTEXT_MENU_MATRIX_2026-12-01.tsv` | 193 | 180 VERIFIED + 4 DOCUMENTED DIVERGENCE | 9 BLOCKED |
| `CUBI_V26_SHORTCUT_SEARCH_MATRIX_2026-12-01.tsv` | 52 | 44 VERIFIED + 8 DOCUMENTED DIVERGENCE | — |
| `docs/qa/tools/v26-help-parity-audit/toolbar-verdicts.tsv` | 139 | 84 MATCH + 27 PARTIAL + 5 DOCUMENTED_DIVERGENCE | 16 GAP, 6 ENTERPRISE_SCOPE, 1 P6_DESKTOP_ONLY |
| `docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv` (line-5 rows) | 12 | 11 VERIFIED with CI witness + 1 PARTIAL by design | — |

The check that holds this table true is `docs/qa/tools/v26-help-parity-audit/line5-closure-census.mjs`:

```
census keyboard=136 ({"VERIFIED":96,"BLOCKED":11,"DOCUMENTED DIVERGENCE":29}) context=193
({"VERIFIED":180,"BLOCKED":9,"DOCUMENTED DIVERGENCE":4}) search=52 ({"VERIFIED":44,"DOCUMENTED DIVERGENCE":8})
census toolbar=139 ({"MATCH":84,"ENTERPRISE_SCOPE":6,"PARTIAL":27,"GAP":16,"DOCUMENTED_DIVERGENCE":5,"P6_DESKTOP_ONLY":1})
register=80 rows, line-5 verified=11 partial=1 zero-scenario=2
GREEN: line 5's four ledgers and its witness rows are in the closed dispositions this census pins
```

It pins the totals, the exact BLOCKED sets, the reason-bearing requirement on every open row, the eleven CI
witnesses (run id, counters, scenario triple) and the two zero-scenario register rows line 5 does not own. Its
control (`LINE5_CENSUS_CONTROL=1`) plants six falsifications — a blanked status, an unknown status, a BLOCKED row
that lost its reason, a MATCH row with neither command nor reason, a line-5 row that lost its CI evidence, a
scenario triple that disagrees with its counters — and requires each to be refused: `CONTROL PASS: all 6 planted
falsifications were refused`.

## CB-58 (2026-12-21): the envelope reopens, and thirteen rows are artifact-scored

The owner transferred 22 rows of line 3's queue to line 5 on 2026-12-20 (`D:\Temp\l3-audit-20261220\REPORT-l3-split-2026-12-20.md`),
so this file's "closed" claim is bounded by that date: the four ledgers above are still in the dispositions the census
pins, and line 5's work is not finished. What CB-58 changes is the witness half of item 1 of that share (WS-002…WS-006).

Two rows the owner named — `workspace-window-tabs-v26` (WS-004) and `activity-multi-select-v26` (WS-006) — were the
last line-5 rows cited from a hand-written local log, and `toolbars-v26`, `toolbar-rails-v26`, `context-menus-v26`
were still pinned to heads that predate CB-58's edit of the shared boot. All five are now scored from downloaded
Actions artifacts on one head, `4dd84a996d38d58e0f1d176bbd9aadb70712afe2`, each judged GREEN by the committed gate:

| harness | Actions run | scenarios | pass / fail |
| --- | --- | --- | --- |
| `workspace-window-tabs-v26` | 50697601965 | 12 | 12 / 0 |
| `activity-multi-select-v26` | 50697601965 | 9 | 9 / 0 |
| `toolbars-v26` | 50697644153 | 15 | 15 / 0 |
| `toolbar-rails-v26` | 50698983191 | 28 | 28 / 0 |
| `context-menus-v26` | 50698993038 | 95 | 95 / 0 |

The register rows were rewritten only by `scenario-register-row-sync.mjs --apply` reading those artifacts, the census
re-pinned in the same PR to thirteen artifact-scored rows, and the bundle `docs/workspace/evidence/line5-cb58-ws002-006-ci-witness-2026-12-21/`
carries the reports, logs, gate transcripts, control outputs and sha256 digests so the claim survives the 30-day
Actions retention. Re-run on CB-58's tree, the census prints `register=80 rows, line-5 verified=13 partial=1
zero-scenario=2` over the same four ledger totals and stays `GREEN`, with its control still
`CONTROL PASS: all 6 planted falsifications were refused`.

Three instruments were hardened here because a witness is only worth what its own control falsifies.
`scenario-contract-parity.mjs` was planting an inverted operator inside a failure message, where the parity gate
cannot see it, so the mutation now searches the recorded condition and moves to the next mirrored observation when a
condition holds no comparison; it answers `CONTROL PASS: all 29 planted mutants … across 10 harnesses`.
`scenario-register-row-sync.mjs` capped its note column at one superseded claim — a row re-scored by CB-55 and again
by CB-58 would otherwise accumulate a `Previously:` chain nobody reads — and plants a three-level note to prove the
cap, answering `CONTROL PASS: all 6 planted falsifications were refused`. `apps/web/e2e/witness-boot.test.mjs` grew
the magic-port clause, the boot-shape and recorder rules and a pinned late-release debt list, and reads 10/10.

No row of the window matrix was promoted to VERIFIED on this evidence, and that is deliberate rather than
incomplete: `4dd84a996` is a PR-head commit that a squash-merge leaves unreachable from `main`, so a VERIFIED stamped
from its artifact would cite a tree no later reviewer can check out. §2.1 of the matrix records the witness and the
stale local-log pointers are restamped with run ids; the status words stay where the audit line put them, and
WS-003's "Baselines disabled" wording is handed to that line as a narrowing candidate (rail-23 passes with
`hasSection=true, captureLabel="Capture baseline", baselineReadModel=true`) instead of being edited from another line.

## How the line landed

The closure is only as good as the commits it landed in, and each of those proofs was written before the next merge
moved main under it, so they are collected here against the tree they were last re-run on. The journal
(`docs/audit/fix-log-commandbar.md`) carries the surrounding narrative for each unit; this table is the arithmetic.

| PR | unit | branch head | squash on main | pre-merge parent | `merge-tree parent head` = landed tree | blobs |
| --- | --- | --- | --- | --- | --- | --- |
| #2611 | CB-55 | `5af1894d3` | `cad93a750` | `812a557f9` | `7b9a5cd17d3d` = `cad93a750^{tree}` | 9/9 |
| #2618 | CB-56 | `8caa0cb77` | `b7a7111e2` | `1ce9f87df` | `acf2fe3ff075` = `b7a7111e2^{tree}` | 3/3 |
| #2622 | CB-56's landing line | `95b47ee8a` | `288b0b359` | `822a80c39` | `630bb5610fba` = `288b0b359^{tree}` | 1/1 |

`squash-landing-proof.mjs --prepare` runs while the checks are still on the branch that opened the PR, and the other
lines merge continuously: by the time #2622 was accepted, main had moved 31 paths (`#2621`, `#2620`, `#2623`), so
`--verify` printed `BLOB_IDENTITY 1/1 ok` under `LAND PROOF RED 2 claim(s) failed` — `FILESET main_moved=31` naming
those PRs' files, and `predicted=31ceb8d00d2a` computed against a main that no longer existed. Re-deriving the
prediction against the real parent (`git merge-tree --write-tree 822a80c39 95b47ee8a`) returns the landed tree exactly,
which is what the claim means; the instrument's controls (`planted_blob_mismatch_caught=yes`,
`parent_head_tree_differs=yes`) fired in the same run, so the equality is measured, not assumed. The same re-derivation
cleared #2611 and #2618, and all three rows above were re-checked from this checkout in one pass — `equal=yes` for
each. Each landed diff is also exactly its own PR's paths and nothing else: nine for #2611, three for #2618, one for
#2622.

What the closure reads as true on `288b0b359`, re-run rather than quoted: the census prints the block above verbatim
with `GREEN: line 5's four ledgers and its witness rows are in the closed dispositions this census pins` and
`CONTROL PASS: all 6 planted falsifications were refused`; register rows 33 and 71 still carry
`github-actions run 50651845335 (line5-browser-witness)` and the same for run 50651834056; and the neighbouring
ledgers agree — `toolbar parity matches the register: 139 Help rows, 139 verdicts.` plus `coverage ledger matches its
inputs: 974 Help topics.`

This entry was written as the line's terminal landing record, and CB-58 supersedes that word: the owner's 2026-12-20
transfer put line 3's remaining command-bar and tools work here, so the sequence plainly has no last element. A landing
proof written into the journal needs its own merge, and
its merge needs its own proof, so the sequence has no last element: the next unit that touches line 5 reports its
proof with the row it moves, and the census — not this table — is the guard that makes an unreported move loud.

## The witness envelope line 5 leaves behind

Eleven harness rows were scored from downloaded CI artifacts when this section was written, not from logs or memory: `toolbars-v26`,
`gantt-fit-v26`, `gantt-scroll-sync-v26`, `gantt-options-v26`, `activity-baseline-v26`, `activity-details-v26`
(run 50521717958), `wbs-hierarchy-v26` (50528123272), `wbs-status-milestones-v26` (50529631889),
`wbs-cut-copy-paste-v26` (50539018915), `toolbar-rails-v26` (50651834056, 28/28) and `context-menus-v26`
(50651845335, 95/95); every row's `gitHead` and `testedCodeSha` equal the head it was witnessed on, and the
re-score is refused from an artifact that disagrees. `monitor-thresholds-v26` is PARTIAL by design: Help's date
window cannot reach the shipped monitor endpoint, and the dialog reports `windowCarriedToServer=false` instead of
claiming it.

CB-58 carries that envelope to thirteen rows, and its run ids are the ones the register now cites for five of them:
`toolbar-rails-v26` 50698983191 and `context-menus-v26` 50698993038 re-witness the 28/28 and 95/95 on the head whose
`witness-boot.mjs` edit they run through, superseding the 2026-12-20 ids above. The instrument counts moved with it —
`witness-boot.test.mjs` 10/10, `scenario-contract-parity.mjs` 10 harnesses and 29 planted mutants,
`scenario-register-row-sync.mjs` 6 falsifications — and are listed in the CB-58 section rather than rewritten into the
snapshot above.

The instruments that guard this envelope and were each proved falsifiable: `witness-boot.test.mjs` (7/7, with the
self-managed-preview exception named rather than pattern-matched), `scenario-contract-parity.mjs` (8/8 harnesses,
control 8/8 planted mutants), `scenario-artifact-shape-probe.mjs` (16 runs over attach/boot, baseline controls at
`ba061f55a~1` and `106a81c1d`) and `scenario-register-row-sync.mjs` (control 5/5 falsifications per harness).

## What stays open, and what it waits on

**Depends on another line's contract or engine** (building any of these inside line 5 would mean inventing that
contract):

| row | waits on |
| --- | --- |
| `Edit Toolbar > Dissolve` (K023) | line 3's route registration PR #2355; the engine and code path already ship |
| `Dictionaries Toolbar > Activity Step Templates` | an HTTP read contract for `p6_activity_step_template_repository` (in-process API only) |
| `Tools Toolbar > Job Status` | a list route for the durable job plane (only per-job status/result/cancel exist) |
| `Dictionaries Toolbar > Resource Shifts`, `Resource Curves` | a repository and route; today only the generated reference catalogue names them |
| `Tools Toolbar > Visualizer`, `Progress Spotlight`, `Progress Line` | a graphics/status-history surface; the Gantt paints computed dates only |
| `Tools Toolbar > Recalculate Assignment Costs` | a route exposing the leveling cost pass for a selection |
| `Edit Toolbar > Private/Public Document` | a stored per-document visibility field and a privacy contract |
| `Enterprise Toolbar > EPS`, `OBS` | a server model; projects are flat records with their own WBS today |
| `Top Layout Toolbar > Arrange/Align Children` | free-form child offsets in the layout document |
| `Edit Toolbar > Replace` (K037), `Fill Down` (K033) | bulk field writes and editable grid cells (other line) |
| `Admin: Users` (K106), `Security Profiles` (K107) | Global Administration ownership |
| `File: Commit Change(s)` (K014, K119) | a staged-write buffer and the portfolio/commit binding decision |
| `Tools: Activity/Tracking Layouts` (K104, K105) | not a surface gap: Help's chord is answered by the Publish submenu (`Alt-T, B, A/T`) and the ledger keeps them BLOCKED_SURFACE_PARTIAL pending the audit line's re-grade |
| `context menus` 9 BLOCKED rows | `DATA_SAFETY_SCOPE` / `EMPTY_REGISTER_SCOPE`: they ship and run against fixtures; directive 6 forbids pointing them at real data |

**Owner decisions** (documented with costed options in the ledgers, not line-5 calls):

- `Print Toolbar > Print Setup` / K005 — accept the browser's print sheet as CUBI's Print Setup (one register edit,
  the shipped comments already document that stance) or build a print-profile API no browser can enumerate.
- `ENTERPRISE_SCOPE` rows (Send Project, Send to Unifier, Select Project Portfolio, Project Portfolios, Publish
  Activity/Tracking Layouts) — these target EPPM publishing that the deployment does not have; the commands are
  shipped and gated with the reason, and only an enterprise deployment decision moves them.
- `P6_DESKTOP_ONLY` (`Edit Toolbar > Spell Check`, K130) — P6 Professional desktop-only feature; CUBI has no
  spell-check engine.

The 29 + 4 + 8 DOCUMENTED DIVERGENCE rows are closed by decision, not pending: each carries the Help sentence it
departs from and the reason. The 27 PARTIAL toolbar rows are shipped surfaces that state their missing half in the
window (for example, the code dictionaries state that the stored contract has no edit/delete/max-length), and each
is already the best honest state the shipped contract allows.

## What reopens the line

Only the ledgers' own owners can move a row, and any move makes `line5-closure-census.mjs` red: the totals, the
BLOCKED sets and the witness rows are pinned, so the same PR that re-grades a row has to re-pin this census and
update this table. That is deliberate — a line that quietly reopens is exactly the failure this file exists to make
loud. No row in this file claims a product behaviour that was not walked in a browser or read from the shipped
contract on the head named beside it.
