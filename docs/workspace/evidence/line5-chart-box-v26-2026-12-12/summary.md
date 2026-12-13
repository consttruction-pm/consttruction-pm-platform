# CB-22: View > Chart Box Template (`Alt-V, X`) witnessed on the running preview (2026-12-12)

Line 5, unit CB-22. Harness `apps/web/e2e/chart-box-v26.mjs` (contract `cubi-chart-box-template.v1`).
The scored rows are `ENG-KEY-K051` in `docs/qa/CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.tsv` and the
"Chart Box Template" entry of `docs/qa/tools/v26-help-parity-audit/help-toolbar-register.tsv`, carried in
`help-toolbar-parity.tsv` and `toolbar-verdicts.tsv` as row 139.

## What this run is

A functional witness on the served build: `http://127.0.0.1:4216`, `gitHead 5c9439c7655cdf909e2f656d35f647898970ea73`,
`testedCodeSha 5c9439c7655cdf909e2f656d35f647898970ea73`, captured `2026-12-12T05:54:35.894Z`.
Result **9 pass / 0 fail** across 9 scenarios, with `apiFailures 0,
`consoleErrors 0`, `exceptions 0`, `confirmPrompts 0,
`framesMissing 0` and 0 bundle(s) served differently from this checkout. The page issued
272 recorded API calls.

The box the run scored from (layout revision 290): the chart painted
5 elements `activities`, `code`, `name`, `sequence`, `revision` and the stored layout held
`activities`, `code`, `name`, `sequence`, `revision`. Every number below is read from that state forward, not asserted against a fixture.

The box was found holding something other than the five documented per-element sizes ([["activities",400,60],["code",92,14],["name",184,16],["sequence",80,14],["revision",72,14]],
the server holding [["activities","400x60"],["code","92x14"],["name","184x16"],["revision","72x14"],["sequence","80x14"]]). In that
state a flattened map, a missing type or an already-boundary value is indistinguishable from a correct one,
and a typed value can coincide with what was there. Before scoring anything the run gave each element its
documented default through the dialog itself, which wrote 0 -> 1
and left the layout at revision 290; from there the grid, the sample box, the paint and
the stored layout have four different numbers to agree on: [["activities","104x14"],["code","92x14"],["name","184x16"],["revision","72x14"],["sequence","80x14"]].
Setting that box up took 0 Add(s)

and 0 menu reopen(s) to recover the dialog; setup is allowed to reopen,
the scored Add/Delete rows in S6 are not.

Five Width controls share one `name`, so the run reads the whole grid back after each row it types:

| typed | the grid held after that row | Total Width | dialogs |
| --- | --- | --- | --- |
| activities | activities=104x14 code=92x14 name=184x16 sequence=80x14 revision=72x14 | 828 | 1 |
| code | activities=104x14 code=92x14 name=184x16 sequence=80x14 revision=72x14 | 828 | 1 |
| name | activities=104x14 code=92x14 name=184x16 sequence=80x14 revision=72x14 | 828 | 1 |
| sequence | activities=104x14 code=92x14 name=184x16 sequence=80x14 revision=72x14 | 828 | 1 |
| revision | activities=104x14 code=92x14 name=184x16 sequence=80x14 revision=72x14 | 828 | 1 |

Immediately before OK the grid held [["activities","400x60","104x14"],["code","92x14","92x14"],["name","184x16","184x16"],["sequence","80x14","80x14"],["revision","72x14","72x14"]]
and FormData offered the shell fields ["activities","code","name","sequence","revision"] with widths
["104","92","184","80","72"] and heights ["14","14","16","14","14"] for ["activities"]
selected - the zip that the stored map below had to reproduce.

## Scenarios

| id | claim | status |
| --- | --- | --- |
| S1 | View carries Chart Box Template on X and the row opens Help's six controls | pass |
| S2 | Alt-V, X reaches the same dialog through real key events | pass |
| S3 | Grid, sample box and painted chart agree on order, sizes and Total Width | pass |
| S4 | Shift Down moves the selected element and both the paint and the server follow | pass |
| S5 | Width and Height typed on a row reach the painted box and the stored layout | pass |
| S6 | Add puts a type in the box, Delete takes it out, and a one-element box refuses to empty | pass |
| S7 | The box survives a reload of the app and comes back as the server stored it | pass |
| S8 | Cancel writes nothing and leaves the painted box exactly as it was | pass |
| S9 | The Top Layout Toolbar control raises the same dialog and Cancel still writes nothing | pass |

## The layout writes the page issued

Every POST the dialog flow sent to the layout route, in the order the browser sent it, with the revision
the client posted and the status the server answered. A rejected write would leave the page looking
correct while burning a revision, so the row that issued it is named here rather than inferred.

| scenario | posted revision | status | the edit it posted | time the page waited on it |
| --- | --- | --- | --- | --- |
| setup | 290 | 200 | activities,code,name,sequence,revision/5 sizes/20 cols | 245 ms |
| S4 | 291 | 200 | activities,name,code,sequence,revision/5 sizes/20 cols | 223 ms |
| S5 | 292 | 200 | activities,name,code,sequence,revision/5 sizes/20 cols | 122 ms |
| S6 | 293 | 200 | activities,name,code,sequence/5 sizes/20 cols | 140 ms |
| S6 | 294 | 200 | activities,name,code,sequence,revision/5 sizes/20 cols | 136 ms |
| S6 | 295 | 200 | activities,name,code,sequence/5 sizes/20 cols | 179 ms |
| S6 | 296 | 200 | activities,name,code/5 sizes/20 cols | 210 ms |
| S6 | 297 | 200 | activities,name/5 sizes/20 cols | 137 ms |
| S6 | 298 | 200 | activities/5 sizes/20 cols | 161 ms |
| S6 | 299 | 200 | activities,code/5 sizes/20 cols | 348 ms |
| S6 | 300 | 200 | activities,code,name/5 sizes/20 cols | 131 ms |
| S6 | 301 | 200 | activities,code,name,sequence/5 sizes/20 cols | 166 ms |
| S6 | 302 | 200 | activities,code,name,sequence,revision/5 sizes/20 cols | 127 ms |

13 layout write(s) were issued and 0 were rejected.

## Frames, in capture order

- `01-s1-dialog.png`
- `02-s2-chord.png`
- `03-s3-agreement.png`
- `04-s4-shift-down.png`
- `05-s5-sized.png`
- `06-s6-add-delete.png`
- `07-s7-reloaded.png`
- `08-s8-cancel.png`
- `09-s9-toolbar.png`

## The letter (S1)

The View menu row this run read off the live shell, against Help v26 pages.txt:2119 (`Alt-V, X`) and the
procedure at :7180:

| field | value |
| --- | --- |
| menu id | `view.chart-box` |
| access key | `x` |
| command | `dialog.chart-box-template` |
| icon | `chartBox` |
| label | Chart Box Template… |
| rendered | true |
| disabled | false |
| position after the table-font rows | 6 (font row 5) |

The raised dialog is titled exactly "Chart Box Template" and S1 asserts Help's control set is present: the
grid headers ["Field Name","Width","Height","Selected"], an Add, a Delete, a Shift Up and a Shift Down
control, a Total Width row and a Sample Box fieldset. Its legend list came back as ["Data elements in the box","Sample Box"]
over 5 element row(s).

## The chord writes nothing on open (S2)

Alt-V then X, sent as real key events through CDP, raised the same dialog with 5 row(s)
(`activities`, `code`, `name`, `sequence`, `revision`) and the layout route saw 1 write(s) up to that point, which is the number
the run counted before opening the dialog: opening a Chart Box Template is a read, not a save.

## Grid, sample box and paint agree (S3)

Order `activities`, `code`, `name`, `sequence`, `revision`; Help's Total Width read 532 px and the box painted 5 lines.
The widest element is 184 px and the painted box gave its content 184 px
(node layout width 204 px, `box-sizing: content-box`), which is the claim this unit's
CSS change exists to satisfy: Help gives each element a Width (pages.txt:29789) and reports Total Width as
the sum of them (:29791); that the box itself takes the width of its widest element is CUBI's own rendering
rule, stated on the dialog's note at workspace-dialogs.ts:2378 and not quoted from Help, and the room for the
text has to be that figure rather than the figure minus padding and border.

| element | painted size | painted layout width |
| --- | --- | --- |
| activities | 104x14 | 104 |
| code | 92x14 | 92 |
| name | 184x16 | 184 |
| sequence | 80x14 | 80 |
| revision | 72x14 | 72 |

S3 also reads Help's limits off the inputs themselves rather than trusting a constant: every width field
carried min 40 / max 400 and every height field min 10 / max 60, and a scenario that saw anything else fails.

## Order: Shift Down (S4)

Selected `code` and pressed Shift Down. The grid went ["activities","code","name","sequence","revision"] ->
["activities","name","code","sequence","revision"]; the painted box was read back in the new order and the server stored the same list.
Layout revision 290 -> 291, layout writes 1 -> 2: one action, one write.

A reorder repaints the dialog, and the repaint is where this unit's defect lived, so S4 scores the
grid once the page has settled rather than the first frame after the render. Settled, the controls,
the markup that wrote them, and the layout route agree:

| element | markup declares | settled at | the layout holds |
| --- | --- | --- | --- |
| activities | 104x14 | 104x14 | 104x14 |
| name | 184x16 | 184x16 | 184x16 |
| code | 92x14 | 92x14 | 92x14 |
| sequence | 80x14 | 80x14 | 80x14 |
| revision | 72x14 | 72x14 | 72x14 |

Settled Total Width is 532, the Width controls are named ["chartBoxWidth-activities","chartBoxWidth-name","chartBoxWidth-code","chartBoxWidth-sequence","chartBoxWidth-revision"],
and the sample box still carries ["activities:width:104px;min-height:14px","name:width:184px;min-height:16px","code:width:92px;min-height:14px","sequence:width:80px;min-height:14px","revision:width:72px;min-height:14px"].

### What the earlier run measured, on f192a8418

That build's settled grid already carried 5 distinct size(s) across
5 element(s) - ["92x14","104x14","184x16","80x14","72x14"] - so the shared-`name` flattening is not
what this artifact records; giving each Width control its own name was already in the build it ran.
What it does record is the publish this unit serialised: 13 layout write(s) over the
12 distinct revision(s) 97-108, in which
1 revision(s) appear twice ([103]), and 1 write(s) came back refused:
- revision 103 answered 409 from "request < post < save < save" (S6)
- the run put the failure on S6: "Error: ASSERTION_FAILED: S6 issued 1 layout write(s) the server refused: [[103,409,\"request < post < save < save\"]]"
The scored run on 5c9439c76 issues 13 write(s) with no revision
repeated and nothing refused (the ledger above), because a second Apply while one is in flight now waits
for the first instead of racing it.

## Sizes: Width and Height typed on a row (S5)

Typed the dialog's own boundary values (activities width 400, height 60) and pressed OK. Total Width went
532 -> 828 px, the box painted the typed line at that size, and the stored layout
kept it: revision 291 -> 292, writes 2 -> 3.

What the grid held when S5 opened it, rendered attribute beside live property:

| element | as rendered | as read |
| --- | --- | --- |
| activities | attr 104x14 | prop 104x14 |
| name | attr 184x16 | prop 184x16 |
| code | attr 92x14 | prop 92x14 |
| sequence | attr 80x14 | prop 80x14 |
| revision | attr 72x14 | prop 72x14 |

That dialog's own Total Width was 532 with 1 chart-box dialog in the document, and the
chart at that moment painted [["activities","104x14"],["name","184x16"],["code","92x14"],["sequence","80x14"],["revision","72x14"]].
The form S5 posted carried ["activities","name","code","sequence","revision"] / ["400","184","92","80","72"] /
["60","16","14","14","14"] for chartBoxField and each row's own Width and Height control,
which is the map the stored sizes had to come from.

## Add, Delete, and a one-element box that refuses to empty (S6)

Add put `revision` in the box, Delete took it back out, and the box was then driven down to a single
element with the same control. Down to 1 element (`activities`) Delete, Shift Up and Shift
Down report disabled [true,true,true] and Delete carries the
reason on the control ("A chart box keeps at least one data element."), so the refusal is stated rather than silent;
the Delete pressed anyway reported "Error: ASSERTION_FAILED: apply delete: disabled". Re-adding through the same control left ["activities","code","name","sequence","revision"] in the grid and
["activities","code","name","sequence","revision"] on the server.

The box already held all five information types when S6 opened, so the type to Add was made the way a
user makes one: Delete took `revision` out at layout revision 293, the
palette offered it again, and the restore round then took 4 Add(s) through the same control.
Setup in the baseline was allowed to reopen the dialog through the menu; nothing in this row did.

The grid the shell rendered, beside the map the layout route held, before S6 touched either:

| element | as rendered | as read | on the server |
| --- | --- | --- | --- |
| activities | attr 400x60 | prop 400x60 | 400x60 |
| name | attr 184x16 | prop 184x16 | 184x16 |
| code | attr 92x14 | prop 92x14 | 92x14 |
| sequence | attr 80x14 | prop 80x14 | 80x14 |
| revision | attr 72x14 | prop 72x14 | 72x14 |

Rendered attribute and live property agreeing is the claim: a control the browser rewrote after the
render is the value a submit posts, and the CB-22 defect was exactly one remembered value reaching
every row of the stored map.

Across the two list actions, the settled grid, the numbers it would post, and the layout:

| after | element | markup | settled |
| --- | --- | --- | --- |
| the freeing Delete | activities | 400x60 | 400x60 |
| the freeing Delete | name | 184x16 | 184x16 |
| the freeing Delete | code | 92x14 | 92x14 |
| the freeing Delete | sequence | 80x14 | 80x14 |
| the Add of `revision` | activities | 400x60 | 400x60 |
| the Add of `revision` | name | 184x16 | 184x16 |
| the Add of `revision` | code | 92x14 | 92x14 |
| the Add of `revision` | sequence | 80x14 | 80x14 |
| the Add of `revision` | revision | 72x14 | 72x14 |

Total Width read 756 after the Delete and 828 after the Add,
over Width controls named ["chartBoxWidth-activities","chartBoxWidth-name","chartBoxWidth-code","chartBoxWidth-sequence","chartBoxWidth-revision"].

Add moved one line in and no others: the sizes the layout held for the elements already in the box went
["activities:400x60","name:184x16","code:92x14","sequence:80x14"] ->
[["activities","400x60"],["code","92x14"],["name","184x16"],["revision","72x14"],["sequence","80x14"]], the new element arriving at its documented default.

| Add | dialog | stored revision | stored sizes |
| --- | --- | --- | --- |
| code | ok | 299 | [["activities","400x60"],["code","92x14"],["name","184x16"],["revision","72x14"],["sequence","80x14"]] |
| name | ok | 300 | [["activities","400x60"],["code","92x14"],["name","184x16"],["revision","72x14"],["sequence","80x14"]] |
| sequence | ok | 301 | [["activities","400x60"],["code","92x14"],["name","184x16"],["revision","72x14"],["sequence","80x14"]] |
| revision | ok | 302 | [["activities","400x60"],["code","92x14"],["name","184x16"],["revision","72x14"],["sequence","80x14"]] |

## Survives a reload (S7)

After a full reload of `/app` and re-entering the project, the chart painted `activities`, `code`, `name`, `sequence`, `revision` at
layout revision 302, each element at its stored size:

| element | stored size |
| --- | --- |
| activities | 400x60 |
| code | 92x14 |
| name | 184x16 |
| sequence | 80x14 |
| revision | 72x14 |

Reopening View > Chart Box Template listed the same order. Launcher re-entry was needed: yes.

## Cancel writes nothing (S8)

Width 333 typed on `activities`, then Cancel. The layout route saw 13 write(s) in total
(the same count as before Cancel), the stored revision stayed 302, the painted order was unchanged
(true), and reopening the dialog showed 400 px for that row rather than the discarded
draft. Cancel is a dismissal, not a partial save.

## Reached from the Top Layout Toolbar (S9)

Help's toolbar register carries the same command on the Top Layout Toolbar (pages.txt:3252-3253), so this
row was scored on the rail control rather than on the menu row. The bar holds 2 copy/copies of
it in group `layout`, labelled "Chart Box" with the tooltip
"Chart box elements, widths and order", bound to `dialog.chart-box-template`, visible true,
disabled false. Clicking it raised `Chart Box Template` - the same surface as the menu path,
carrying headers Field Name / Width / Height / Selected, the Sample Box fieldset and all four list actions
([true,true,true,true]), with the grid listing ["activities","code","name","sequence","revision"]: the order the layout route
holds at revision 302. Opening it issued no write and Cancel left both the write count and the
revision where they were (0 write(s), revision 302). The rail label is
CUBI's short form "Chart Box" against Help's "Chart Box Template"; the command, the surface and the behaviour
are Help's, and the register says so on the toolbar row.

## Bundle provenance

Fingerprint `4ad2ba5d8ee55c6f` over 5 built bundles; each was hashed on disk and
again as the preview served it.

| bundle | bytes | sha256 (disk) | served identical |
| --- | --- | --- | --- |
| ai-workbench-entry.bundle.js | 557696 | 23507da06e54af36 | true |
| enterprise-entry.bundle.js | 500380 | 31e3c06c15105edc | true |
| global-assistant-launcher.bundle.js | 594715 | 7ed2464f5c321794 | true |
| landing-entry.bundle.js | 514977 | 56fe563387e85b50 | true |
| main.bundle.js | 5237651 | 963c8038c0eecf03 | true |

## What the run leaves behind

The witness edits the demo project's own layout through the product, and the artifact says so rather than
hand-restoring it: layout revision 302 on `/api/projects/preview-rps-01/p6/layouts/project/activity` holds
["activities","code","name","sequence","revision"] at {"activities":{"height":60,"width":400},"code":{"height":14,"width":92},"name":{"height":16,"width":184},"revision":{"height":14,"width":72},"sequence":{"height":14,"width":80}}. It started from
["activities","code","name","sequence","revision"].

## What this evidence does not claim

Help introduces this dialog for another window too - pages.txt:29784-29785 describes it as the way to
customize chart box content "when you view information in the Activity Network", and :3252-3253 carries the
same command on the Top Layout Toolbar for "Projects, Resources, Work Breakdown Structure". This witness
drives the WBS Chart View only, reached three ways: the View menu row, Help's chord, and the toolbar control
(S9). The Activity Network window is not claimed and stays an untested surface. Help's rule that the
row is disabled when a table or Gantt Chart is the active window is honoured at window level (the run reaches
the chart through the real WBS navigation control), not per activity row.
The five information types are CUBI's stored WBS fields, because the product draws one stored fact per line
(pages.txt:7180: "To change the displayed information, choose View, Chart Box Template, then an information
type"); the palette never offers a type the chart cannot draw.
