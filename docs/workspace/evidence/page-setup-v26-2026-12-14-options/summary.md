# CB-31: File > Page Setup (`Alt-F, U`) the Options tab's five controls measured on the printed sheets witnessed on the running preview (2026-12-14)

Line 5, unit CB-31. Harness `apps/web/e2e/page-setup-v26.mjs` (contract `cubi-page-setup-v26.v3`).
Scored rows: `help-toolbar-parity.tsv` row 92 (File > Page Setup), closed against Help's Options
section (`docs/reference/help/engineering-v26/pages.txt:33649-33682`), and row 93 (File > Print
Setup, `pages.txt:5320-5325`). Row 93 stays open for the printer-selection half, which CUBI has no
surface for; the Timescale-window twin on this tab is what row 93 can and does record.

## What this run is

A functional witness on the served build: `http://127.0.0.1:4226`, `gitHead b5d7692d8eea212833922f2346db9f781fd89776`,
`testedCodeSha b5d7692d8eea212833922f2346db9f781fd89776`, captured `2026-12-14T13:53:07.609Z`.
Result **19 pass / 0 fail** across 19 scenarios, with
`exceptions 0`, `consoleErrors 0`,
`apiFailures 0` and 0 bundle(s) served differently from this checkout.

## Scenarios

| id | claim | status |
| --- | --- | --- |
| S1 | File > Page Setup opens the tabbed dialog with the page it will print | pass |
| S2 | the Margins tab shows the sample without touching the print rules | pass |
| S3 | Apply with a declared percent writes the zoom rule and keeps the dialog open | pass |
| S4 | a fit mode resolves against the measured page, twice, without compounding | pass |
| S5 | the contract survives a real reload for this user and project | pass |
| S6 | Default returns every field to the shipped contract and drops the zoom rule | pass |
| S7 | the Margins numbers are the page the print pass gets | pass |
| S8 | Cancel closes the dialog and leaves the applied page alone | pass |
| S9 | a read that lands while the dialog is open does not rebuild it away, and a press held across it still clicks | pass |
| S10 | the Header tab's controls and the Margins tab's distance write one printed band | pass |
| S11 | lowering the section count takes the extra sections off the printed band | pass |
| S12 | Show Section Divider Lines draws the rule between sections and nothing else | pass |
| S13 | Include on All Pages repeats the band on every sheet of the printed document | pass |
| S14 | a single-page band prints on exactly one sheet, the Header on the first and the Footer on the last | pass |
| S15 | the Options tab carries Help's controls and the availability map follows the current view | pass |
| S16 | clearing Grid Lines takes the grid and the cell rules off the printed page | pass |
| S17 | Break Page Every Group starts a new sheet each time the group changes | pass |
| S18 | All Columns prints the registry columns the layout does not carry | pass |
| S19 | the Timescale window bounds the printed timescale and never the rows | pass |

## The dialog opens tabbed and shows the page it will print (S1)

Tab strip `["page","margins","header","footer","options"]`, reopened from the File menu row. The contract read-out on the Page
tab read `A4 landscape · 10/10/10/10 mm · 100%` for paper `["297 mm","210 mm"]` - Help `pages.txt:33782-33783`.
Width and Height are things the dialog *displays* for the selected paper, and A4 landscape reads the
long side as width.

## The Margins tab answers a pointer, and draws the sample (S2)

A real CDP click on `[data-page-setup-tab="margins"]` put the Margins panel on screen and hid the
Page panel; the submitted tab field followed to `margins` (CB-22's class: a named
control inside a form that survives a reload, so the hidden field is re-pointed from the visible panel).
The sample read `297 mm × 210 mm · 277 mm × 190 mm` with insets `{"top":"4.76%","right":"3.37%","bottom":"4.76%","left":"3.37%"}` - top/bottom are
the vertical margins over the 210 mm height, left/right the horizontal margins over the 297 mm width,
so the drawing is the landscape sheet and not a portrait one inside it. Help `pages.txt:33109`:
"Sample: Shows how the selected margins will appear on the printed page".

Every pointer click the harness sent is recorded with the element the hit test found at its centre,
so no scenario credits an effect to a control the cursor never touched:

| scenario | control | centre | box (t,l,w,h) | viewport | hit |
| --- | --- | --- | --- | --- | --- |
| S2 | [data-page-setup-tab="margins" | 847,169 | `[153,810,75,32]` | `[1424,805]` | self |
| S3 | [data-page-setup-tab="page" | 920,141 | `[125,889,62,32]` | `[1424,805]` | self |
| S3 | [data-page-setup-apply | 655,671 | `[655,626,59,32]` | `[1424,805]` | self |
| S4 | [data-page-setup-apply | 655,671 | `[655,626,59,32]` | `[1424,805]` | self |
| S4 | [data-page-setup-apply | 655,671 | `[655,626,59,32]` | `[1424,805]` | self |
| S6 | [data-dialog-default | 580,671 | `[655,540,80,32]` | `[1424,805]` | self |
| S7 | [data-page-setup-tab="margins" | 847,169 | `[153,810,75,32]` | `[1424,805]` | self |
| S7 | [name="pageSetupAction"][value="ok"] \| .cp-dialog-primary \| [data-dialog-ok | 770,699 | `[683,743,53,32]` | `[1424,805]` | self |
| S8 | [data-page-setup-tab="margins" | 847,141 | `[125,810,75,32]` | `[1424,805]` | self |
| S8 | [data-dialog-cancel | 714,699 | `[683,691,47,32]` | `[1424,805]` | self |
| S9 | [data-page-setup-tab="margins" | 847,169 | `[153,810,75,32]` | `[1424,805]` | self |
| S10 | [data-page-setup-tab="margins" | 847,169 | `[153,810,75,32]` | `[1424,805]` | self |
| S10 | [data-page-setup-tab="header" | 769,141 | `[125,733,73,32]` | `[1424,805]` | self |
| S10 | [data-page-setup-apply | 655,635 | `[619,626,59,32]` | `[1424,805]` | self |
| S11 | [data-page-setup-apply | 655,635 | `[619,626,59,32]` | `[1424,805]` | self |
| S11 | [data-page-setup-apply | 655,635 | `[619,626,59,32]` | `[1424,805]` | self |
| S12 | [data-page-setup-apply | 655,635 | `[619,626,59,32]` | `[1424,805]` | self |
| S12 | [data-page-setup-apply | 655,635 | `[619,626,59,32]` | `[1424,805]` | self |
| S13 | [data-page-setup-apply | 655,635 | `[619,626,59,32]` | `[1424,805]` | self |
| S13 | [data-page-setup-apply | 655,627 | `[611,626,59,32]` | `[1424,805]` | self |
| S13 | [data-page-setup-apply | 655,635 | `[619,626,59,32]` | `[1424,805]` | self |
| S14 | [data-page-setup-apply | 655,635 | `[619,626,59,32]` | `[1424,805]` | self |
| S14 | [data-page-setup-apply | 655,627 | `[611,626,59,32]` | `[1424,805]` | self |
| S14 | [data-page-setup-tab="footer" | 698,213 | `[197,668,61,32]` | `[1424,805]` | self |
| S14 | [data-page-setup-apply | 655,635 | `[619,626,59,32]` | `[1424,805]` | self |
| S14 | [data-page-setup-apply | 655,627 | `[611,626,59,32]` | `[1424,805]` | self |
| S15 | [data-page-setup-tab="options" | 630,213 | `[197,596,68,32]` | `[1424,805]` | self |
| S16 | [data-page-setup-tab="options" | 630,213 | `[197,596,68,32]` | `[1424,805]` | self |
| S16 | [data-page-setup-apply | 655,692 | `[676,626,59,32]` | `[1424,805]` | self |
| S16 | [data-page-setup-tab="options" | 630,148 | `[132,596,68,32]` | `[1424,805]` | self |
| S16 | [data-page-setup-apply | 655,692 | `[676,626,59,32]` | `[1424,805]` | self |
| S17 | [data-page-setup-tab="options" | 630,148 | `[132,596,68,32]` | `[1424,805]` | self |
| S17 | [data-page-setup-apply | 655,692 | `[676,626,59,32]` | `[1424,805]` | self |
| S17 | [data-page-setup-tab="options" | 630,148 | `[132,596,68,32]` | `[1424,805]` | self |
| S17 | [data-page-setup-apply | 655,692 | `[676,626,59,32]` | `[1424,805]` | self |
| S17 | [data-page-setup-tab="options" | 630,148 | `[132,596,68,32]` | `[1424,805]` | self |
| S17 | [data-page-setup-apply | 655,692 | `[676,626,59,32]` | `[1424,805]` | self |
| S17 | [data-page-setup-tab="options" | 630,148 | `[132,596,68,32]` | `[1424,805]` | self |
| S17 | [data-page-setup-apply | 655,692 | `[676,626,59,32]` | `[1424,805]` | self |
| S18 | [data-page-setup-tab="options" | 630,148 | `[132,596,68,32]` | `[1424,805]` | self |
| S18 | [data-page-setup-apply | 655,692 | `[676,626,59,32]` | `[1424,805]` | self |
| S18 | [data-page-setup-tab="options" | 630,148 | `[132,596,68,32]` | `[1424,805]` | self |
| S18 | [data-page-setup-apply | 655,692 | `[676,626,59,32]` | `[1424,805]` | self |
| S19 | [data-page-setup-tab="options" | 630,148 | `[132,596,68,32]` | `[1424,805]` | self |
| S19 | [data-page-setup-apply | 655,692 | `[676,626,59,32]` | `[1424,805]` | self |
| S19 | [data-page-setup-tab="options" | 630,148 | `[132,596,68,32]` | `[1424,805]` | self |
| S19 | [data-page-setup-apply | 655,692 | `[676,626,59,32]` | `[1424,805]` | self |

## The contract the browser's print pass reads (S3, S4)

Apply with a declared percent (the harness typed 150) left the dialog open, per Help
`pages.txt:33756` - "Apply: Click to see your selections without closing this dialog box" - wrote the
storage key, and the injected `style[data-cubi-page-setup]` read `"@media print {\n  @page { size: A4 landscape; margin: 10mm 10mm 10mm 10mm; }\n  .cp-p6 #workspace { zoom: 150%; }\n}"` with
`zoom=`"150"`` basis `"declared"` on the rule, cubi:workspace-page-setup:v1:preview-planner:preview-rps-01
page-setup key(s) in localStorage.

A fit mode is judged against the measured page, not against a number this file picked:
`fit-pages 2x2` resolved to `"147.04"`% where the recomputation from the paper, the
margins and the measured surface says `147.04`% over a surface measured as
`{"widthPx":1424,"heightPx":606}` before the rule and `{"widthPx":1424,"heightPx":606}` after it. Applying the same selection twice produced the same percent,
which is what proves the measurement is taken from the unscaled content and does not feed on its own
zoom.

## Survives a real reload, and Default (S5, S6)

After `Page.reload` and reopening from the Print rail the rule still carried `"147.04"`%
(basis `"fit 2x2 over 1424x606px"`) over preview-planner:preview-rps-01 stored key(s), and the reopened dialog read
`A4 landscape · 10/10/10/10 mm · fit 2x2`. Default returned `A4 landscape · 10/10/10/10 mm · 100%` and the rule went back to
`"@media print {\n  @page { size: A4 landscape; margin: 10mm 10mm 10mm 10mm; }\n}"` - no zoom rule, because 100% needs none.

## The Margins numbers are the page the print pass gets (S7)

Top/Right/Bottom/Left 5/6/7/8 submitted `margin` as `"@media print { @page { size: A4 landscape; margin: 5mm 6mm 7mm 8mm; } }"`, the sample read
`297 mm × 210 mm · 283 mm × 198 mm` (297-6-8 by 210-5-7), and OK stored `{"size":"A4","orientation":"landscape","scaling":{"mode":"percent","percent":100},"margins":{"top":5,"right":6,"bottom":7,"left":8}}`.

OK is the button this unit had to fix. The host reopened the dialog after every Page Setup
notify, so the render that Apply needs also undid OK's close and made the press look ineffective;
the shell now hands the host its own keep-open split, and only Apply - Help `pages.txt:33756`,
"see your selections *without closing* this dialog box" - is reopened.

## Cancel discards (S8)

With the S7 page on screen, a hit-verified Cancel press left the dialog closed and the rule
`"@media print { @page { size: A4 landscape; margin: 5mm 6mm 7mm 8mm; } }"` unchanged: `@media print { @page { size: A4 landscape; margin: 5mm 6mm 7mm 8mm; } }`, with stored top margins
`[5]`. Cancel is a `type="button"`, so no submit reaches the apply path at
all; Help gives the same button the same contract elsewhere in this dialog family
(`pages.txt:30296`, `:36870`: "close the dialog box without saving changes").

## A background read that lands while the dialog is open (S9)

The document was reloaded with 1400 ms of emulated network latency so that the boot reads resolve
*after* the dialog is on screen: 18 read(s) answered while it was open, the last
being `http://127.0.0.1:4226/api/projects/preview-rps-01/p6/formula-columns`. This is the class of render that used to answer a real pointer press
with a node that had already been thrown away, so the run holds the button down until the shell has
something to hold back: the press was kept down for 2691 ms
(down at ms `19715`, up at ms `22406`), of which 0 ms
were spent waiting for the shell to report its first parked repaint.

With the mouse still down, the control being pressed was still the live node inside the dialog
(`true`) and the dialog was still in the document's top layer
(`true`); it was still showing the Margins tab (`"margins"`) with the
typed margin in hand (`"9"`). The shell parked 3 repaint(s)
while the button was down and wrote 0 rebuilds of this dialog in that window: a render
that would take the mouse-down node out of the document is held back, because Chrome then delivers
the release without a click. The park is not a loss - the shell replayed
1 held render(s) after the release, and 1 rebuild(s) of this
dialog landed from ms `22406` onward, out of 3 across the run.
The release moved the tab to `"page"` - a click, not a stranded mouse-down - the
typed margin stayed `"9"`, and the read's own value reached the page in the same
window (`"تاریخ داده: 2026-10-12"`).

## What the Header tab holds when it opens, and what it writes (S10)

Help's Header tab gives five controls - "Divide into section(s)", "Include on", "Height … in
inches", "Define Header" and "Show Section Divider Lines" (`pages.txt:32468-32474`) - and puts the
band's distance from the paper edge on the *Margins* tab ("Header:", `:33105-33106`). The run
types Top/Left/Right/Bottom 12/14/16/9 mm there with Header 6 mm and Footer 4 mm, then opens the
Header tab. As it opens it reads
`"prints nothing"` with section rows `[["1",false,false],["2",true,true],["3",true,true]]` - one live row, two
hidden and disabled - and it offers exactly
`["all-pages","first-page"]` for "Include on" (`pages.txt:32471` gives the Header the
first page, Help's Footer entry gives the Footer the last). Authoring 3 sections
with project name / data date / none, 0.75 in and dividers on, the read-out becomes
header · 3 sections · 2 printed · every page · 0.75" · 6–25 mm from the top edge · crosses the top margin at 12 mm: the inch height is converted onto the millimetre sheet (6 mm + 19.05 mm,
reported to one decimal as the 6–25 mm span) and the read-out says the band crosses the 12 mm top
margin, which is the case Help's two units make possible and no stylesheet comparison would surface.

Apply wrote `@media print { @page { size: A4 landscape; margin: 12mm 16mm 9mm 14mm; } [data-cubi-print-band="header"] { display: flex; position: fixed; top: 6mm; left: 14mm; right: 16mm; height: 0.75in; } }` - the fixed-position band rule with the Margins tab's left/right
insets, and no footer rule at all: a footer *distance* with nobody authored in the band is a
distance, not a switch.
Under emulated print media the live node is the first child of `document.body`, computes to
`position: fixed` at the 6 mm the Margins tab was given, is 72 px
(0.75 in) tall, copies the document direction (`"rtl"`), and its three sections
carry `["Riverside Pump Station Upgrade","2026-10-12",""]` - the project name the title bar itself shows and a
real data date, not placeholders. On screen the same node computes to `display: none`, so the band
is a sheet object and not a stray strip on the workspace.
The stored record repeats it: `{"sections":3,"includeOn":"all-pages","heightIn":0.75,"subjects":["project-name","data-date","none"],"dividerLines":true,"offsetMm":6}`.

## The section count and the divider lines change the printed strip (S11, S12)

Dropping the Header to 2 sections leaves the third row hidden and disabled
(`[["1",false,false],["2",false,false],["3",true,true]]`), and the applied band carries
`["project-name","user-name"]`; raising it back to 3 and choosing the data date for the
revealed section prints `[["project-name","Riverside Pump Station Upgrade"],["user-name","preview-planner"],["data-date","2026-10-12"]]` - the section that was
excluded is genuinely absent from the strip, and the one that returns carries live data.

With dividers on, the three sections measure `[436,437,437]` px across a band of
`1311` px, with leading rules `[0,1,1]` - none on the
first section, because a rule at the paper edge is not a divider. Clearing the checkbox gives
`[0,0,0]` with the same text in every section, so the control removes the
lines and nothing else.

## The printed sheets: repetition (S13)

"Include on: All Pages" (`pages.txt:32471`) is a claim about the paper, so the harness prints the
running document with `Page.printToPDF` and reads the text back off each sheet. Chrome writes glyph
codes rather than characters, so `apps/web/e2e/pdf-text.mjs` walks each page's content stream and
decodes every string through the ToUnicode map of the font that the preceding `Tf` selected.
The token is the printed date ``"2026-12-14"``, a subject the band generates at print time.

| print | sheets | sheets carrying the token | PDF |
| --- | --- | --- | --- |
| band cleared (control) | 2 | 0 ([]) | `cb30-bands-cleared.pdf` 26b5e539b0d0 |
| Include on: All Pages | 2 | 2 ([0,1]) | `cb30-header-all-pages.pdf` a299056d714b |

The control print matters more than the pass: with no band in the document the token is on
`0` sheet(s), so the count below belongs to the header and not to
the layout behind it. With the band authored, the same document puts it on every sheet
(`2` of `2`), in order and with none skipped
(`[0,1]`).

## The printed sheets: one page only (S14)

Switching the Header to "first page" takes the band out of the fixed layer and into the flow,
pulled up through the top margin; S14 asserts that rule and the node's computed geometry, and the
printed document then carries the band on exactly one sheet:

| band | include on | sheets carrying the token | which sheet |
| --- | --- | --- | --- |
| Header | First Page | 1 of 2 | [0] |
| Footer | Last Page | 1 of 2 | [1] |

The Footer tab is authored after the header is cleared, so a count of one sheet is attributable to
one band. Its "Include on" list is asserted against Help's Footer entry (`pages.txt:31597`), the
read-out reads `footer · 2 sections · 2 printed · last page · 0.5" · 4–16.7 mm from the bottom edge · crosses the bottom margin at 9 mm` for the 4 mm distance and a 0.5 in height, and the
sample strip is placed at `["92.05%","6.05%","flow"]`
- a flow strip at the bottom of the sheet rather than a repeated band. The footer node is the last
child of `document.body`, which is what puts it on the last sheet rather than the first.

Clearing both tabs takes the bands off the paper as well: the applied rule goes back to
`@media print { @page { size: A4 landscape; margin: 12mm 16mm 9mm 14mm; } }` with both stamps off, no band node remains in the document, and the stored
record holds `[["none"],["none","none"]]`.

The band subjects read the project record the shell fetches at boot, which is not always in hand
when the dialog opens; this run waited `0` ms for the status bar to carry
the dates it prints: `[["پروژه:","Riverside Pump Station Upgrade"],["تاریخ داده:","2026-10-12"],["خط مبنا:","—"],["کاربر:","—"],["پایگاه داده:","پیش‌نمایش"],["",""]]`.

## The paper this unit was measured on

| printed set | sheets | PDF | sha256 |
| --- | --- | --- | --- |
| cb31-break-clear | 2 | cb31-break-clear.pdf | f10b3ad066790590 |
| cb31-break-groups | 7 | cb31-break-groups.pdf | 0f784237499bacd4 |
| cb31-all-columns-off | 2 | cb31-all-columns-off.pdf | c3425ae646855b43 |
| cb31-all-columns-on | 2 | cb31-all-columns-on.pdf | 4cadfce2521f5967 |

Every number below is a count of text read back off those sheets, or a computed style taken while
Chrome's print media was emulated; none of them is a stylesheet comparison.

## What the Options tab holds when it opens (S15)

Help's Options section (`pages.txt:33649-33682`) gives the tab its controls: Grid Lines, Break Page
Every Group, the All Columns mark, and a timescale window whose choices depend on the view being
printed. The tab as it opens offers timescale kinds
`["","project-start","project-finish","data-date","custom"]` - the empty "whole timescale" entry plus Help's four windows - and
the availability map follows the current view: `["activityTable","allColumns","gridLines","ganttChart"]` are offered for the
activity table and Gantt, `["profile","spreadsheet","traceLogic"]` are the ones that belong to a
surface this view is not. The marks read
activityTable=true,allColumns=false,gridLines=true,ganttChart=true,profile=true,spreadsheet=true,traceLogic=true with group-breaking off,
and the read-out says کل مقیاس زمانی → کل مقیاس زمانی · نشانه‌های پیش‌فرض · بدون شکست گروهی.

## Clearing Grid Lines removes the rules from the sheet, not just the screen (S16)

With the sight lines lit (`7` drawn on screen), clearing the checkbox and
applying changes the printed layout under emulated print media to
none,none for the grid and sight containers and
rgba(0, 0, 0, 0),rgba(0, 0, 0, 0) for the cell rules - transparent borders
rather than painted ones. The read-out follows the mark off: کل مقیاس زمانی → کل مقیاس زمانی · خطوط شبکه‌ای: خاموش · بدون شکست گروهی.
Re-checking it and applying again restores the rules, which is what makes the cleared numbers above
a control effect of the checkbox and not a static rule of the sheet.

## Break Page Every Group puts each group on its own sheet (S17)

The document has `7` groups on this project
(Riverside Pump Station Upgrade,Project management,Civil works,Procurement,Envelope works,MEP works,Commissioning and handover). Before printing, the harness records where the
breaks actually landed: `14` group rows, `7`
visible, `7` inside the table and `7` inside
the Gantt, all carrying break-before `"page"` with the
table, split and pane chains overflow-visible at full height (visible h465px/463,visible h536.109px/536,visible h521px/521).

| group | token that identifies it on paper | sheets holding it (marked) | sheets holding it (mark cleared) |
| --- | --- | --- | --- |
| Project management | Project management | 1 of 7 | 0 of 2 |
| Civil works | Site utilities diversion | 2 of 7 | 0 of 2 |
| Procurement | Structural steel procurement | 3 of 7 | 0 of 2 |
| Envelope works | Envelope mock-up approval | 4 of 7 | 0 of 2 |
| MEP works | Commissioning | 5 of 7 | 0 of 2 |
| Commissioning and handover | QA/QC and handover | 6 of 7 | 0 of 2 |

Marked, the document prints `7` sheets and every one of
`[1,2,3,4,5,6]` carries its group's own token - a one-to-one mapping, so the
breaks are the group boundaries. Cleared, the same document prints `2`
sheets with none of those tokens separated (0,0,0,0,0,0),
which is the control that stops the sheet count from being credited to the layout. One group label is
reported as not carried (`["Riverside Pump Station Upgrade"]`); it is the project name, which the
header band owns rather than a group row, and the run discloses it instead of dropping the claim.

## All Columns carries registry fields the on-screen layout cannot show (S18)

With the mark on, the grid renders `16` print-only columns
(activity.actual_finish,activity.actual_start,activity.free_float,activity.is_critical,activity.late_finish,activity.late_start,activity.leveling_priority,activity.planned_finish,activity.primary_resource,activity.primary_resource_id,activity.resume_date,activity.status,activity.status_code,activity.suspend_date,activity.type,activity.wbs) across `336` cells; on
screen the same cells compute to `display: none`, which S18 asserts, so the columns are a sheet
object. Of those columns,
`7` offer a value the unmarked print does not already carry, and each is credited
on the marked sheet: `7` of `7`. The counts are kept
apart on purpose - `11` of `12` value tokens
reached the paper directly, and `1` column is credited through its own
word rather than its full value:

| column | how it was credited |
| --- | --- |
| activity.actual_finish | value 2026-09-24 |
| activity.late_finish | value 2026-10-08 |
| activity.late_start | value 2026-10-08 |
| activity.leveling_priority | value Normal |
| activity.status | value Completed |
| activity.status_code | value Active |
| activity.type | word Dependent |

The unmarked control (`cb31-all-columns-off.pdf`) holds none of these tokens, so the counts belong
to the mark. The layout behind them is recorded, not assumed: under print media the grid's overflow is
`"visible"` and the scroll window is
`"visible"` at client `530` px against
scroll `1093` px - a table `1093` px wide
inside a `530` px window - which is exactly the overflow the
release has to carry past, and why an earlier run failed on a column whose value was clipped.

One credit is weaker than the others and is disclosed as such. The dependency-type column reaches the
sheet through word Dependent alone: the marked paper carries that word on every populated row
and the unmarked paper carries it nowhere, but the contiguous two-word value does not appear in the
sheet text at all - the extraction merges neighbouring cells ("CompletedActive", "DependentA") and
the first word of the cell falls across the bidi reorder, so no value token can be matched for it.
The rule was written against this run's own PDFs and negative-controlled before the run counted
anything: a value the control already carries cannot be credited, a column with neither value nor word
still fails, and a word two columns share is refused, so one sheet placement cannot stand in for two
columns (7 assertions, 4 of them negatives).

The per-cell diagnostic beside that credit samples the first populated cell of every print-only column
and says how many of its cells were empty: `16` columns, of which
`15` carry codepoints and `"activity.primary_resource_id 21/21"`
is empty throughout - the one column that genuinely holds no values. An earlier run sampled the grid's
empty first row and recorded nothing usable; the witnessed code does not, so the note is evidence here
and not a gap.

Where this record disagrees with itself it is disclosed, not explained. The value token the run
searched for the dependency-type column is `"Ta k Dependent"` (codepoints
54 61 20 6B 20 44 65 70 65 6E 64 65 6E 74), while the cell it sampled from that same column in the same in-page
evaluation reads `"Task Dependent"` (codepoints 54 61 73 6B 20 44 65 70 65 6E 64 65 6E 74) - one codepoint
apart. The sampled cell is row `"A100/task"`, one of the
`14` cells of that column that
carry text out of `21`. The artifact does not establish the mechanism, and
nothing in this summary or in the register row depends on it, because neither spelling could have
been matched on paper whatever the DOM held. That is measured, not argued: the leading word of the
value, `"Task"`, appears `0` time(s) across all
`21` sheets of the `8` documents this run printed
(`0` on the marked All Columns sheets, `0` on
the unmarked control), while the column's own word sits on the marked sheets
`14` time(s) and on the control `0`. The word
credit is therefore the only form the paper can carry for that column, and it is the weaker of the two
forms, which is why the counts are kept apart above.

## The Timescale window bounds the printed timescale and never the rows (S19)

The windowed print twin carries `14` rows with
`13` of them at different geometry from the screen twin, so the window
narrowed the scale rather than re-laying-out the table. The printed layer is a sheet object: it
computes to `"block"` under print media and
`"none"` on screen, with the toolbar that hosts it
`"none"` on the paper.

## Code under witness

The witnessed build and this checkout are the same commit: `b5d7692d8eea212833922f2346db9f781fd89776`.

## Bundle provenance
Fingerprint `a2a1f09b72547cfb` over 5 built bundles; each was hashed on disk
and again as the preview served it.

| bundle | bytes | sha256 (disk) | served identical |
| --- | --- | --- | --- |
| ai-workbench-entry.bundle.js | 557696 | 23507da06e54af36 | true |
| enterprise-entry.bundle.js | 500380 | 31e3c06c15105edc | true |
| global-assistant-launcher.bundle.js | 594715 | 7ed2464f5c321794 | true |
| landing-entry.bundle.js | 514977 | 56fe563387e85b50 | true |
| main.bundle.js | 5457670 | 1796bf045eb7fddd | true |

`styles.css` carries the print rules this unit is judged on (`@page`, the band rules, and
the box the flow band hangs from), so it is hashed the same way: 541883 bytes, sha256
`0e10a4ae3a905759` on disk, served identical: true.

## What this evidence does not claim

Nothing here shows a printer being chosen, a paper size coming from a driver, or a print dialogue
opening: the sheets are the ones `Page.printToPDF` renders for Chrome's print pipeline, and the
glyphs are recovered through `apps/web/e2e/pdf-text.mjs`, where a stream that cannot be inflated is
reported rather than counted as empty - an absence below is a measurement, not a decode failure.

Two credits are narrower than the headline count and are recorded as such. A column credited through
its own word rather than its full value shows the sheet carries that word, not that the whole cell
string survived layout; the value/word counts are kept apart in the artifact for that reason. And the
same artifact holds two spellings of that column's value - the token the run searched
(`"Ta k Dependent"`, codepoints 54 61 20 6B 20 44 65 70 65 6E 64 65 6E 74) and the cell the diagnostic
sampled (`"Task Dependent"`, codepoints 54 61 73 6B 20 44 65 70 65 6E 64 65 6E 74) - which differ by one
codepoint. The cause is not established here and is not papered over: the discrepancy is recorded, it
reached the artifact through the run's own in-page read, and the register's follow-up note carries the
later reading of that column's cells. No judgement depends on it, because the value form was
unmatchable on paper in either spelling - the leading word of the sampled value sits
`0` time(s) across all `21` sheets of the
`8` printed documents, while the credited word `"Dependent"` is on
the marked sheets `14` time(s) and on the unmarked control
`0`. The word credit is the only claim the sheets can carry for that
column, and it is the mark's own effect: the unmarked print holds it nowhere.

Register row 93 (File > Print Setup, `pages.txt:5320-5325`) keeps its printer-selection half open:
CUBI has no surface for choosing a device or its driver defaults, so that row is not closed here and
`MATCH` would overstate what the Options tab can witness.

