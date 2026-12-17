# CB-20: File > Select Project Portfolio (`Alt-F, L`) witnessed on the running preview (2026-12-11)

Line 5, unit CB-20. Harness `apps/web/e2e/portfolio-v26.mjs` (contract `cubi-portfolio-selection.v1`).
The scored row is `ENG-KEY-K013` in `docs/qa/CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.md`.

## What this run is

A functional witness on the served build: `http://127.0.0.1:4216`, `gitHead c12761b40ee033f2c8223500a2e3c3078dfc4c48`,
`testedCodeSha c12761b40ee033f2c8223500a2e3c3078dfc4c48`, captured `2026-12-11T06:31:54.935Z`.
Result **8 pass / 0 fail** across 8 scenarios, with `apiFailures 0,
`consoleErrors 0`, `exceptions 0`, `confirmPrompts 0,
`framesMissing 0` and 0 bundle(s) served differently from this checkout. The page issued
540 recorded API calls.

## Scenarios

| id | claim | status |
| --- | --- | --- |
| S1 | File carries Select Project Portfolio on L and the row opens the session dialog | pass |
| S2 | Every row is the server's, derived from the project register | pass |
| S3 | Alt-F, L opens the dialog as a real key cascade and reads the session (ENG-KEY-K013) | pass |
| S4 | OK stores the choice and only that portfolio's projects stay available | pass |
| S5 | Opening a portfolio closes the projects this browser has open | pass |
| S6 | Cancel writes nothing and leaves the session's portfolio alone | pass |
| S7 | Reload re-reads the session and keeps the draft the user was on | pass |
| S8 | OK on the portfolio that is already current writes nothing and closes nothing | pass |

## Frames, in capture order

- `01-s1-dialog.png`
- `02-s2-rows.png`
- `03-s3-alt-f-l.png`
- `04-s4-narrowed.png`
- `05-s5-closed-and-widened.png`
- `06-s6-cancel.png`
- `07-s7-reload.png`
- `08-s8-unchanged.png`

## The letter (S1, S3)

The File menu row this run read off the live model:

| field | value |
| --- | --- |
| access key | `l` |
| command | `dialog.select-portfolio` |
| shortcut text | Alt+F, L |
| label | Select Project Portfolio… Alt+F, L |
| rendered | true |
| disabled | false |

S3 reaches the same dialog through the real key cascade rather than a click, and the cascade is proved
to have read the session: `GET /api/session/portfolio` went 4 -> 5 calls while the chord
was pressed, and the dialog it observed held 0 row(s). Both scenarios assert the raised
surface's title is exactly "Select a Portfolio", that a row is present with Help's unfiltered "all" row, that
exactly one radio is checked, and that the effect note cites `Help pages.txt:2853-2862`; a scenario that
saw anything else fails the run, and neither failed.

The row model S1 read back for the dialog opened from the menu: 4 rows, stored portfolio
"all".

## The rows are the server's (S2)

The dialog listed 4 rows. Each one was compared with the catalogue answer and with the
readable project register, so a row cannot be a label the page invented:

| key | label (dialog) | count (dialog) | count (server) |
| --- | --- | --- | --- |
| all | All Projects | 5 | 5 |
| industrial | Industrial | 2 | 2 |
| infrastructure | Infrastructure | 2 | 2 |
| oil_gas | Oil Gas | 1 | 1 |

Readable projects behind those counts: 5. Stored portfolio at that moment: "all".

## Selecting a portfolio narrows the register (S4)

Chose `infrastructure` (Infrastructure, 2 projects;
picked from the entry-project domain). Writes to the session route went 0 -> 1; the Projects
window then listed 2 row(s) and `/api/projects` answered 2, with no foreign
domain among them. Confirm prompts during the switch: 0.

## Opening a portfolio closes the open projects (S5)

Project `preview-rps-01` was open (1 -> 0 tabs before -> after). Selecting the unfiltered
"all" row wrote 1 -> 2 and the tab strip emptied; the register came back to 5
row(s) client-side and 5 from the server. Projects that refused to mount on the way: none.

## Refusals and no-ops (S6, S7, S8)

- Cancel moved to `industrial` and wrote 2 -> 2; the stored portfolio stayed
  "all".
- Reload re-read the session (18 -> 19 GETs) and kept the draft `all` while the stored
  value stayed "all"; total writes at that point 2.
- OK on the portfolio that was already current wrote 2 -> 2 and closed nothing
  (1 -> 1 tabs before -> after); unmountable projects seen then: none.

## Launcher re-entries

Every time a scenario had to walk the launcher to get back into the shell, with the projects that refused
to mount (1 re-entries recorded):

| step | projects that did not mount |
| --- | --- |
| preview-rps-01 | none |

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

`ENG-KEY-K013` is recorded as BLOCKED. The surface exists and works, so what is owed here is the owner's
decision about the flip path, not a missing dialog: attach this artifact to the row as it stands, or wait
for a full matrix regeneration (which needs the gitignored stage artefacts this run does not carry). Both
options are costed in the register's divergence cell, and the row was not moved by this unit.
Authoring portfolios (`Enterprise > Project Portfolios`) stays Missing by product decision; this witness
covers the selector only. Closing the open projects is browser-local in CUBI - the tab strip empties in the
client, and nothing here claims a server closed a project.
