# CB-28: the WBS milestone editor names every control for its row (`wbs-milestone-row-names-v26`)

Line 5, unit CB-28. Harness `apps/web/e2e/wbs-milestone-row-names-v26.mjs` (contract `cubi-wbs-milestone-row-names.v1`).
Help v26, `docs/reference/help/engineering-v26/pages.txt`: the WBS milestone procedure at :7109 lists the
steps - "Select the WBS element to which you want to assign weighted milestones, then click the Earned
Value tab" (:7121-7122), "Click the WBS Milestones tab" (:7125), "Click Add, then type a name … in the WBS
Milestone column" (:7126-7127), "Click the corresponding field in the Weight column, then type a number"
(:7128-7129) and "Mark the checkbox in the Completed column when each milestone is complete" (:7130); the
technique's own section (:7014-7019) says the user may "define as many milestones as you need and assign a
level of significance or weight to each of them" (:7017-7018). One milestone is therefore one row with its
own three fields and its own checkbox.

## What this run is

A functional witness on the served build: `http://127.0.0.1:4216`, `gitHead 17c67cc8cc98cc1ba7d3c07797a64d2c4eed39ae`,
`testedCodeSha 17c67cc8c`, captured `2026-12-13T03:41:34.146Z` and finished `2026-12-13T03:42:49.943Z`.
Result **24 pass / 0 fail** over 24 checks in 8 scenarios
(8 pass / 0 fail), with `exceptions 0`,
`consoleErrors 0`, `apiFailures 0`.
Project `preview-rps-01`, WBS node `WBS-RPS-ROOT`.

The node was seeded through the editor itself: 8 non-GET request(s) in the run's own ledger,
the first of them the seed write PUT /api/projects/preview-rps-01/p6/wbs/WBS-RPS-ROOT/milestones posting
`CB28-A`, `CB28-B`, `CB28-C`, and the grid it left was [["CB28-A","Design freeze","3"],["CB28-B","Long-span delivery","5"],["CB28-C","Handover to operations","2"]].
Before the seed the node held [["PB-ONE-1-1","Probe firstsign freeze moved","3"],["PB-TWO-2-2","Probe second","7"]].

## Scenarios

| id | claim | status | checks | time |
| --- | --- | --- | --- | --- |
| S1 | the grid renders one row per stored milestone, each control named for its row | pass | 4 | 978 ms |
| S2 | typing into one row changes that row alone, and the roll-up follows the live grid | pass | 3 | 1627 ms |
| S3 | Add appends a blank row rather than a copy of a row the user typed in | pass | 4 | 660 ms |
| S4 | Remove renumbers the column and never frees a name for a later row to inherit | pass | 3 | 1063 ms |
| S5 | a browser reload re-renders each row from its own stored record (the CB-22 class, three rounds) | pass | 2 | 19040 ms |
| S6 | saving the grid straight after a reload writes the rows it showed, one record each | pass | 4 | 1569 ms |
| S7 | per-row edits reach the server per row, in both directions | pass | 3 | 7500 ms |
| S8 | a Persian grid keeps the same per-row identity | pass | 1 | 3708 ms |

## Every check, with the numbers it read

| check | claim | result |
| --- | --- | --- |
| s1-rows-match-record | every row holds its own stored milestone, in order | pass |
| s1-names-unique | no two controls inside the milestone form share a name | pass |
| s1-role-fields | each row exposes the four roles the readers select by | pass |
| s1-form-identity | the form belongs to the node it claims | pass |
| s2-single-row-edit | row 1 holds the typed text and rows 2-3 are byte-identical to before | pass |
| s2-no-unsubmitted-write | editing the grid sent no write | pass |
| s2-rollup-follows | the total the panel prints is the sum of the weights the rows hold | pass |
| s3-row-count | one Add adds exactly one row | pass |
| s3-new-row-blank | the new row arrives empty with the product's default weight, not holding a typed row's values | pass |
| s3-new-name-unused | the new row names its controls with a token no live row uses | pass |
| s3-ordinal | the ordinal column counts the new row | pass |
| s4-ordinals-contiguous | after removing the first row the ordinals read 1, 2, 3 instead of the old counts | pass |
| s4-token-monotonic | the row added after a removal gets a token higher than every token the form has used | pass |
| s4-names-still-unique | the form still holds no repeated name after add and remove | pass |
| s5-no-reload-collapse | after every reload each row holds its own milestone - no row carries another row's values | pass |
| s5-typed-edit-not-resurrected | the reload shows the stored list rather than the grid the user had left unsaved | pass |
| s6-one-write | one Save is one accepted milestone write | pass |
| s6-ids-survive | the stored list still holds one distinct milestone per row - the reload did not seed a duplicate | pass |
| s6-payload-equals-grid | what the server holds after the save is what the rows showed before it | pass |
| s6-no-refusal | the editor raised no duplicate-ID refusal | pass |
| s7-grid-holds-own-values | each row kept the value typed into it and no other row | pass |
| s7-server-per-row | the stored records are the rows, in order, with their own weights | pass |
| s7-posted-payload | the write the page issued carried three distinct ids | pass |
| s8-fa-rows-match-record | the right-to-left render holds each milestone in its own row | pass |

## The field names on the live form (S1)

The milestone form on `WBS-RPS-ROOT` (revision 25) held 3 row(s)
and 12 named controls, 12 of them distinct. The names as the page wrote them:

`milestone_id_0, milestone_name_0, milestone_weight_0, milestone_completed_0, milestone_id_1, milestone_name_1, milestone_weight_1, milestone_completed_1, milestone_id_2, milestone_name_2, milestone_weight_2, milestone_completed_2`

| row | token | ordinal | Milestone ID | Name | Weight | Completed |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 0 | 1 | CB28-A | Design freeze | 3 | true |
| 2 | 1 | 2 | CB28-B | Long-span delivery | 5 | false |
| 3 | 2 | 3 | CB28-C | Handover to operations | 2 | false |

Selected by role rather than by name, the same four fields read `id`, `name`, `weight`, `completed`, `id`, `name`, `weight`, `completed`, `id`, `name`, `weight`, `completed` - which is what the
editor's own readers use, so nothing in the shipped path depends on the `name` attribute at all.
The panel printed Total Weight 10 and the roll-up "30.00%".

## Add and Remove (S3, S4)

Add appended row 4 with token 3 arriving empty
(`id=""`, `name=""`, weight `1`) while the typed rows kept
[["CB28-A","Edited first only","11"],["CB28-B","Long-span delivery","5"],["CB28-C","Handover to operations","2"]]; its four controls were
named with a token no live row used. Remove took the first row out and the ordinals read
`1`, `2`, `3` over tokens `1`, `2`, `3`, `4`, so a later Add cannot inherit a freed name;
the form still held 16 names with 16 distinct.

## The reload, three rounds (S5)

Each round is a real document reload followed by re-entering the project and reopening this node's
milestone tab, so the rows are re-rendered from the server exactly the way a returning user sees them:

| round | rows | distinct IDs | matches the record | names unique | re-entered through the project card |
| --- | --- | --- | --- | --- | --- |
| 1 | 3 | 3 | true | true | false |
| 2 | 3 | 3 | true | true | false |
| 3 | 3 | 3 | true | true | false |

The grid after each reload held [[["CB28-A","Design freeze","3"],["CB28-B","Long-span delivery","5"],["CB28-C","Handover to operations","2"]],[["CB28-A","Design freeze","3"],["CB28-B","Long-span delivery","5"],["CB28-C","Handover to operations","2"]],[["CB28-A","Design freeze","3"],["CB28-B","Long-span delivery","5"],["CB28-C","Handover to operations","2"]]],
against the server's [["CB28-A","Design freeze","3"],["CB28-B","Long-span delivery","5"],["CB28-C","Handover to operations","2"]].
Collapsed rounds: 0 of 3.
The unsaved text the earlier scenario typed ("Edited first only") came back in 0 of 3 rounds -
a reload shows the stored list, not the draft the user left.

## Save straight after a reload (S6) and per-row edits (S7)

S6 pressed Save once on the reloaded grid: 1 write(s), ids
`CB28-A`, `CB28-B`, `CB28-C` - one record per row. The editor's own error field read
"" with 0 refused request(s) in that scenario, so no duplicate-ID
refusal had to stand between the grid and the write. What the rows showed
before the save was [["CB28-A","Design freeze","3"],["CB28-B","Long-span delivery","5"],["CB28-C","Handover to operations","2"]] and the
route afterwards holds [["CB28-A","Design freeze","3"],["CB28-B","Long-span delivery","5"],["CB28-C","Handover to operations","2"]].

S7 typed a different value into each row, in each of the three text fields, and toggled Completed both ways:

| row | typed ID | typed Name | typed Weight | Completed | tries over that row's three text cells |
| --- | --- | --- | --- | --- | --- |
| 1 | CB28-A | Design freeze moved | 4 | false | 1 / 1 / 1 |
| 2 | CB28-D | Third-party test | 6 | true | 1 / 1 / 1 |
| 3 | CB28-C | Handover to operations | 2 | false | 1 / 1 / 1 |

Those are the values the harness typed; the last column is how many typed tries each of the row's three
text cells needed before the live row carried the value, and a cell that never took is an error the run
throws rather than a row it reports. The grid held [["CB28-A","Design freeze moved","4",false],["CB28-D","Third-party test","6",true],["CB28-C","Handover to operations","2",false]]
and after the single write in S7's ledger the route returned
[["CB28-A","Design freeze moved","4",false],["CB28-D","Third-party test","6",true],["CB28-C","Handover to operations","2",false]]. Every cell was
read back from its own row before the next one was touched, which is how this run separates a lost edit from
a lost claim.

## Persian (S8)

With `document.documentElement.dir === "rtl"` the same editor listed
[["CB28-A","Design freeze moved","4"],["CB28-D","Third-party test","6"],["CB28-C","Handover to operations","2"]] over tokens
`0`, `1`, `2` - per-row identity does not depend on writing direction.

## How the defect was measured before the fix

The pre-fix reproduction is recorded in `docs/audit/fix-log-commandbar.md`, section CB-28: on the served
pre-fix build a node holding two distinct milestones re-rendered after a document reload as two rows
carrying the same values, in three reload rounds out of three. It is quoted there rather than re-scored
here, because this contract's `testedCodeSha` already contains the fix - re-running the collapse against
this build would measure the remedy, not the defect. Pass that run's log as the fourth argument of this
tool to render the numbers as a table instead.

## The write ledger

Every non-GET request the page issued, in order, with the milestone ids its own body carried:

| scenario | method | route | posted ids |
| --- | --- | --- | --- |
| setup | POST | /api/projects/preview-rps-01/open | not recorded |
| setup | PUT | /api/projects/preview-rps-01/p6/wbs/WBS-RPS-ROOT/milestones | `CB28-A`, `CB28-B`, `CB28-C` |
| S5 | POST | /api/projects/preview-rps-01/open | not recorded |
| S5 | POST | /api/projects/preview-rps-01/open | not recorded |
| S5 | POST | /api/projects/preview-rps-01/open | not recorded |
| S6 | PUT | /api/projects/preview-rps-01/p6/wbs/WBS-RPS-ROOT/milestones | `CB28-A`, `CB28-B`, `CB28-C` |
| S7 | PUT | /api/projects/preview-rps-01/p6/wbs/WBS-RPS-ROOT/milestones | `CB28-A`, `CB28-D`, `CB28-C` |
| cleanup | PUT | /api/projects/preview-rps-01/p6/wbs/WBS-RPS-ROOT/milestones | `PB-ONE-1-1`, `PB-TWO-2-2` |

4 of them went to the milestone route.
Nothing in this run was refused: `apiFailures 0`.

## Bundle provenance

Fingerprint `8484ca13864ad5c7` over 5 built bundles; each was hashed on disk and
again as the preview served it, and 0 came back different.

| bundle | bytes | sha256 (disk) | served identical |
| --- | --- | --- | --- |
| ai-workbench-entry.bundle.js | 557696 | 23507da06e54af36 | true |
| enterprise-entry.bundle.js | 500380 | 31e3c06c15105edc | true |
| global-assistant-launcher.bundle.js | 594715 | 7ed2464f5c321794 | true |
| landing-entry.bundle.js | 514977 | 56fe563387e85b50 | true |
| main.bundle.js | 5251017 | 1e1bbed066f10b44 | true |

## What the run leaves behind

The witness edits the demo project's own milestone list through the product and restores it through the same
editor: `WBS-RPS-ROOT` now holds [["PB-ONE-1-1","Probe firstsign freeze moved","3",true],["PB-TWO-2-2","Probe second","7",false]]
(the restore write posted ids `PB-ONE-1-1`, `PB-TWO-2-2`). Before the run the node held
[["PB-ONE-1-1","Probe firstsign freeze moved","3"],["PB-TWO-2-2","Probe second","7"]]. Those two probe rows are
left in place on purpose: they are the state the reproduction of this defect ran against, and the next
WBS-002 pass reads them back rather than rewriting them.

## What this evidence does not claim

Help puts the milestone table on the Earned Value tab of the WBS element (pages.txt:7121-7125: select the
element, then the Earned Value tab, then choose WBS Milestones Percent Complete, then click the WBS
Milestones tab). CUBI renders it as a
'Milestones' tab on the same node details surface, and that placement is documented as a divergence in
`docs/audit/fix-log-commandbar.md`, not claimed as parity by this witness. This run scores the milestone
rows only: it does not re-verify the technique selection, the percent-complete arithmetic across the whole
WBS roll-up, or the four status types - those are WBS-002's rows, re-measured on this same head as
`docs/workspace/evidence/wbs-002-status-milestones-2026-12-13/contract.json`.
