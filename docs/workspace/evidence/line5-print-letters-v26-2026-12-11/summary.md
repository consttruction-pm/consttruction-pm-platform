# CB-19: File > Page Setup (`Alt-F, U`) and File > Print Setup (`Alt-F, S`) witnessed on the running preview (2026-12-11)

Line 5, unit CB-19. Harness `apps/web/e2e/print-letters-v26.mjs` (contract `cubi-page-setup-print.v1`).
The scored rows are `ENG-KEY-K004` and `ENG-KEY-K005` in
`docs/qa/CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.md`.

## What this run is

A functional witness on the served build: `http://127.0.0.1:4216`, `gitHead edcd336377bbbd85dad50b69ba4b795fcf71d2a0`,
`testedCodeSha edcd336377bbbd85dad50b69ba4b795fcf71d2a0`, captured `2026-12-11T07:50:44.549Z`. The shell was measured only after
it stopped rebuilding its menubar: 1 render(s) seen, settled after
3262 ms.
Result **8 pass / 0 fail** across 8 scenarios, with `apiFailures 0,
`consoleErrors 0`, `exceptions 0`, `confirmPrompts 0,
`framesMissing 0` and 0 bundle(s) served differently from this checkout. The page issued
155 recorded `/api/` calls.

## Scenarios

| id | claim | status |
| --- | --- | --- |
| S1 | File carries Page Setup on U and Print Setup on S, and neither row is the old premise | pass |
| S2 | Alt-F, U opens a real Page Setup dialog carrying Help's paper fields | pass |
| S3 | The dialog's control set, measured against what Help's paragraph promises | pass |
| S4 | OK stores the paper and rewrites the @page rule the print pass reads | pass |
| S5 | A reload keeps the stored paper and re-injects the same rule without the user opening the dialog | pass |
| S6 | Cancel stores nothing and leaves the printed page alone | pass |
| S7 | Default restores Help's shipped paper through the same rule | pass |
| S8 | Alt-F, S / V / P all dispatch the browser's print pass, and no CUBI dialog is raised | pass |

## Frames, in capture order

- `01-s1-file-menu.png`
- `02-s2-alt-f-u.png`
- `03-s3-field-audit.png`
- `04-s4-ok-writes-page-rule.png`
- `05-s5-after-reload.png`
- `06-s6-cancel.png`
- `07-s7-default.png`
- `08-s8-print-rows.png`

## The two letters (S1)

The File menu as the live shell rendered it (19 rows, 18 of them painted on
screen while the model was read), taken from the row model rather than from the source table:

| row | access key | command | shortcut text | label | visible | disabled |
| --- | --- | --- | --- | --- | --- | --- |
| file.page-setup | `u` | `dialog.page-setup` | Alt+F, U | Page Setup… Alt+F, U | true | false |
| file.print-setup | `s` | `file.print` | Alt+F, S | Print Setup… Alt+F, S | true | false |

Which row sits on each letter: `u` -> `file.page-setup`, `s` -> `file.print-setup`.
The two premises the BLOCKED cells recite are answered here: `file.save-layout` is
`layout.save` on `y`, and
`file.settings` is on `e` - neither row is the
Page Setup or Print Setup binding the 2026-12-01 cut recorded.

## The surface the chord raises (S2)

Alt-F, U opened `Page Setup` with field groups `Paper`, `Margins (mm)`. Paper sizes offered:
`A3`, `A4`, `A5`, `Letter`, `Legal`, `Tabloid`; orientations: `portrait`, `landscape`. The margin inputs, one column per
input, each as `edge=value (min-max)` as the page reported it:

| margin input |
| --- |
| Top=10 (0-60) |
| Right=10 (0-60) |
| Bottom=10 (0-60) |
| Left=10 (0-60) |

Dialog opened on `A4` `landscape`; other dialogs open at that
moment: none. Footer buttons OK/Cancel/Default all present (asserted in S2).

## What the dialog does not carry (S3)

Help's File-menu paragraph (engineering-v26 `pages.txt:2758-2765`, PDF p.55 / printed p.26) also promises
scaling, a header and a footer, and *Page Setup dialog box* (`:33748-33753`) lists a Header, Footer and
Options tab. The run counted the dialog's own controls for those words - the note sentence is excluded,
because it names the tabs it says are missing. 18 control nodes were counted, 6
of them carrying a `name` attribute:

| control name | in the dialog |
| --- | --- |
| `pageSetupSize` | yes |
| `pageSetupOrientation` | yes |
| `pageSetupMarginTop` | yes |
| `pageSetupMarginRight` | yes |
| `pageSetupMarginBottom` | yes |
| `pageSetupMarginLeft` | yes |

Offered: paper size true, orientation true, four margins true.
Groups: `Paper`, `Margins (mm)`. Control-level absences - scaling 0, header
0, footer 0, options 0,
printer 0; tabs rendered: none.
The same words appear in the dialog's prose note, which is a disclaimer and not a capability:
scaling 0, header 1, footer 1,
options 0, printer 0.

> Applies to the printed page through the browser's own print dialog. Help's header and footer tabs are not offered because a browser does not print author-defined page margins.

## OK writes the paper the print pass reads (S4, S5)

OK stored `cubi:workspace-page-setup:v1:preview-admin:preview-rps-01` = `{"size":"Legal","orientation":"portrait","margins":{"top":20,"right":15,"bottom":20,"left":15}}` and rewrote `document.head`'s
`style[data-cubi-page-setup]` from "@media print { @page { size: A4 landscape; margin: 10mm 10mm 10mm 10mm; } }" to "@media print { @page { size: Legal portrait; margin: 20mm 15mm 20mm 15mm; } }".
The dialog reopened on the applied paper (Legal portrait
margins 20/15/20/15), and API writes during OK went 1 -> 1 - Page Setup is a
browser-local contract, so a write here would have been the bug.

After a full reload the same rule was re-injected without the dialog being opened
("@media print { @page { size: Legal portrait; margin: 20mm 15mm 20mm 15mm; } }"), on project `preview-rps-01` - the reload restored the project itself, and the
record re-read was the one OK wrote, `cubi:workspace-page-setup:v1:preview-admin:preview-rps-01`. Re-opening through the chord
read Legal portrait margins 20/15/20/15.
Projects that refused to mount on the way: none.

## Cancel, Default (S6, S7)

- Cancel after choosing `A3` / top margin `40` left the stored
  record and the rule untouched (still 1 page-setup record(s) in storage, rule "@media print { @page { size: Legal portrait; margin: 20mm 15mm 20mm 15mm; } }").
- Default restored `A4` `landscape`: the rule went
  "@media print { @page { size: Legal portrait; margin: 20mm 15mm 20mm 15mm; } }" -> "@media print { @page { size: A4 landscape; margin: 10mm 10mm 10mm 10mm; } }", stored `{"size":"A4","orientation":"landscape","margins":{"top":10,"right":10,"bottom":10,"left":10}}`.

## The print rows (S8)

`window.print` was replaced by a counter first, because a headless browser shows no print sheet; the
scenario claims only that each row reaches the print path and raises no in-app surface:

| chord | print calls before -> after | dialogs left open |
| --- | --- | --- |
| Alt-F, S | 0 -> 1 | none |
| Alt-F, V | 1 -> 2 | none |
| Alt-F, P | 2 -> 3 | none |

Probe state at the end: `{"calls":3,"at":["2026-12-11T07:51:22.143Z","2026-12-11T07:51:26.533Z","2026-12-11T07:51:30.382Z"]}`; confirm prompts during the whole run:
0.

## Launcher re-entries

Recorded with the projects that refused to mount (1 re-entry):

| where | project | did not mount |
| --- | --- | --- |
| S5-reload | preview-rps-01 | none |

## Bundle provenance

Fingerprint `8b0fe101ce8ea952` over 5 built bundles; each was hashed on disk and
again as the preview served it.

| bundle | bytes | sha256 (disk) | served identical |
| --- | --- | --- | --- |
| ai-workbench-entry.bundle.js | 558485 | c7955937ee73a4ec | true |
| enterprise-entry.bundle.js | 500380 | 31e3c06c15105edc | true |
| global-assistant-launcher.bundle.js | 595504 | 69f10d36e9975596 | true |
| landing-entry.bundle.js | 515650 | 8b47b3a9e087bbd6 | true |
| main.bundle.js | 5201355 | 3301d3c5058547d5 | true |

## What this evidence does not claim

Nothing here shows a printer being chosen or a sheet of paper coming out: `window.print()` is counted,
not observed, and Help's Print Setup dialog box (`pages.txt:2766-2770` - "select a printer and define
printer properties") has no CUBI counterpart. Header, footer, scaling and the Options tab stay absent
(S3), so the row's parity is the key binding plus the paper contract, not Help's whole dialog. The
register moves in the commit after this artifact, from the numbers above; `ENG-KEY-K005` stays BLOCKED
with both options costed, because whether CUBI should raise its own Print Setup surface is the owner's
decision rather than this unit's.
