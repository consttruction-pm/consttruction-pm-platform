# ADM-005c - the notebook's edit-mode row was the one Help surface with no right-click hook

Line 3 · Help parity · 2026-12-23. Branch `feat/line3-adm005c-notebook-field`, base `02d48e2e1` (#2760, the ledger
booking of the unit before this one). Companion to `line3-adm005-clickable-websites-2026-12-16/` (the gesture itself)
and `line3-hs009-adm006-witness-2026-12-23/` (the route to a scoreable register row); the stored note it builds on
landed as PR #2753.

## The sentence, and the half that was missing

ch. 12 printed p. 4 of 49, `docs/reference/help/engineering-v26/pages.txt:24735-24739`:

> You can create a list of websites that users can launch from user defined fields (UDFs), projects websites, and
> Notebook topics, by double clicking on the website and selecting Launch.
> **For any text field in edit mode**, users can right click on the website, then choose to either launch or copy the site.

ADM-005b made the notebook a stored surface, and its read-only row carries `data-website-text`
(`apps/web/src/workspace-activity-details.ts:1008`), so the first sentence is served. The second sentence was not:
`notebookTabMarkup` rendered the editable body as a bare `<input>`, while the UDF text inputs (`:600`) and the
comments textarea (`workspace-comments.ts:155`) carry `data-website-field`. That attribute is not decoration -
`websiteTargetAt` (`apps/web/src/workspace-website-launch.ts:387-395`) looks for `[data-website-field]` first and
returns `null` when neither marker is present, and the bind listens for exactly the two selectors
(`:470`, `:487`). So a URL typed into a notebook row - the state Help's second sentence is about - had neither
Launch nor Copy, and no test could see it because the only assertions were about the saved row.

## The change

One attribute on one element (`apps/web/src/workspace-activity-details.ts:1007`), plus the doc-comment sentence that
had promised only the read half. The behaviour needs no new code because the bind is a single delegated call over
the app root (`apps/web/src/main.ts:2644`, whose comment already names "notebook notes in the Details pane") and an
`<input>` reports both `value` and `selectionStart`, which is what the edit half reads.

The convention also keeps its split: inside a marked field a double-click stays inert on purpose - the module puts
the edit-mode gesture on right-click - so this unit does not give the notebook a double-click the UDF cells do not
have.

## Guard, and proof that the guard can fail

Two comparisons, both existing tests extended rather than new files:

- `apps/web/src/workspace-activity-details.test.ts` - the editable row assertion now requires
  `<input name="body:note-1" … data-website-field …>`, and the read-only tab test asserts `data-website-field` is
  absent there, so the marker cannot leak onto the record half.
- `apps/web/src/workspace-website-launch.test.ts:612` - the static test that already enforces the UDF, comments and
  project-website markers now enforces the notebook edit input from the same source string.

Deleting the attribute was run as a mutant: `npx tsx --test src/workspace-activity-details.test.ts
src/workspace-website-launch.test.ts` → 65 pass / **2 fail**, one in each file. With the attribute restored:
`npx tsx --test src/workspace-notebook.test.ts src/workspace-activity-details.test.ts
src/workspace-website-launch.test.ts` → **71 pass / 0 fail** (the same tally #2753 recorded, because the assertions
were added to existing tests). `npx tsc -p tsconfig.test.json --noEmit` → clean.

No e2e harness reads these markers (`grep -rl "data-website-" apps/web/e2e` is empty), so no register row moves and
nothing needed a CI dispatch in this unit.

## What this does not close

ADM-005 stays `WIRED_WRITE`. Of the three reasons HS-010 named, this closes the second; two remain and are recorded
in the matrix cell and in `CUBI_V26_HELP_DECISION_REGISTER.md` D-702:

1. No CI Chromium leg has double-clicked a *stored* notebook row, nor right-clicked a marked edit field, and watched
   `window.open` fire. That is the next line-3 witness unit; it belongs on a harness that already boots on
   `witness-boot.mjs`, so the artifact is verdict-readable.
2. `_require_notebook_writer` cites the WBS/EPS record privileges of ch. 14 printed pp. 165-166 but checks
   `Permission.PROJECT_WRITE` (`src/construction_pm/administration_application.py:611-625`). Booked as a
   privilege-granularity residual, deliberately neither widened nor narrowed here.
