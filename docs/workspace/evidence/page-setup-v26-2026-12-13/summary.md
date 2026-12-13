# CB-29: File > Page Setup (`Alt-F, U`) tabbed dialog and print contract witnessed on the running preview (2026-12-13)

Line 5, unit CB-29. Harness `apps/web/e2e/page-setup-v26.mjs` (contract `cubi-page-setup-v26.v1`).
Scored rows: `help-toolbar-parity.tsv` row 92 (File > Page Setup: tabs, Page-tab scaling,
Margins-tab sample) and the button contract Help gives at `pages.txt:33747-33756`. Row 93
(File > Print Setup) is deliberately left open here; it is `CB-31`.

## What this run is

A functional witness on the served build: `http://127.0.0.1:4216`, `gitHead eaa91b13dc5bf30ef30db2327fae8736a03c962b`,
`testedCodeSha eaa91b13dc5bf30ef30db2327fae8736a03c962b`, captured `2026-12-13T19:32:56.600Z`.
Result **9 pass / 0 fail** across 9 scenarios, with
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

## The dialog opens tabbed and shows the page it will print (S1)

Tab strip `["page","margins"]`, reopened from the File menu row. The contract read-out on the Page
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
| S3 | [data-page-setup-tab="page" | 920,195 | `[179,889,62,32]` | `[1424,805]` | self |
| S3 | [data-page-setup-apply | 655,671 | `[655,626,59,32]` | `[1424,805]` | self |
| S4 | [data-page-setup-apply | 655,671 | `[655,626,59,32]` | `[1424,805]` | self |
| S4 | [data-page-setup-apply | 655,671 | `[655,626,59,32]` | `[1424,805]` | self |
| S6 | [data-dialog-default | 580,671 | `[655,540,80,32]` | `[1424,805]` | self |
| S7 | [data-page-setup-tab="margins" | 847,169 | `[153,810,75,32]` | `[1424,805]` | self |
| S7 | [name="pageSetupAction"][value="ok"] \| .cp-dialog-primary \| [data-dialog-ok | 770,645 | `[629,743,53,32]` | `[1424,805]` | self |
| S8 | [data-page-setup-tab="margins" | 847,195 | `[179,810,75,32]` | `[1424,805]` | self |
| S8 | [data-dialog-cancel | 714,645 | `[629,691,47,32]` | `[1424,805]` | self |
| S9 | [data-page-setup-tab="margins" | 847,169 | `[153,810,75,32]` | `[1424,805]` | self |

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
*after* the dialog is on screen: 12 read(s) answered while it was open, the last
being `http://127.0.0.1:4216/api/projects/preview-rps-01/p6/cost-accounts`. This is the class of render that used to answer a real pointer press
with a node that had already been thrown away, so the run holds the button down until the shell has
something to hold back: the press was kept down for 1954 ms
(down at ms `19209`, up at ms `21163`), of which 600 ms
were spent waiting for the shell to report its first parked repaint.

With the mouse still down, the control being pressed was still the live node inside the dialog
(`true`) and the dialog was still in the document's top layer
(`true`); it was still showing the Margins tab (`"margins"`) with the
typed margin in hand (`"9"`). The shell parked 2 repaint(s)
while the button was down and wrote 0 rebuilds of this dialog in that window: a render
that would take the mouse-down node out of the document is held back, because Chrome then delivers
the release without a click. The park is not a loss - the shell replayed
1 held render(s) after the release, and 3 rebuild(s) of this
dialog landed from ms `21163` onward, out of 3 across the run.
The release moved the tab to `"page"` - a click, not a stranded mouse-down - the
typed margin stayed `"9"`, and the read's own value reached the page in the same
window (`"تاریخ داده: 2026-10-12"`).

## Bundle provenance
Fingerprint `8f3d2e416944fcc2` over 5 built bundles; each was hashed on disk
and again as the preview served it.

| bundle | bytes | sha256 (disk) | served identical |
| --- | --- | --- | --- |
| ai-workbench-entry.bundle.js | 557696 | 23507da06e54af36 | true |
| enterprise-entry.bundle.js | 500380 | 31e3c06c15105edc | true |
| global-assistant-launcher.bundle.js | 594715 | 7ed2464f5c321794 | true |
| landing-entry.bundle.js | 514977 | 56fe563387e85b50 | true |
| main.bundle.js | 5283075 | 82688432c7a464e7 | true |

## What this evidence does not claim

Nothing here shows a printer being chosen or a sheet of paper coming out: the harness reads the
`@page` rule and the zoom rule the print pass consumes, and counts `window.print` nowhere. Help's
Page Setup dialog also carries Header, Footer and Options tabs (`pages.txt:33751-33753`, with the
sections at `:32468`, `:31594`, `:33649`), and its Print Setup row (`:5320-5325`) names printer
selection; CUBI ships none of those surfaces, which is exactly why register row 92 is scored
`PARTIAL` here instead of `MATCH` and why row 93 stays `GAP` as `CB-31` - a control with no effect
on the printed page is not parity, and per the unit's honesty rule the tabs are absent from the
surface rather than being rendered dead. Scaling is verified as a CSS contract; how a given printer
driver renders it is outside what any browser witness can show.
