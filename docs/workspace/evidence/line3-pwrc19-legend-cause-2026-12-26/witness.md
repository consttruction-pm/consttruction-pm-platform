# PWRC-19 — the Graphics-legend witness reports its own cause; the paint-race reading is withdrawn

Branch `line3/pw001diag-witness-cause`, off landed main `e04129086885ac412320c2937d53acfc5c9ea618`. No product
code changes in this unit: it edits one e2e harness, two assertions in one TS unit suite, and four sentences
that said something the next artifact disproved. Decision register D-728 is amended in place (its settle-rule
paragraph), the PUB-001b pack gains Amendment 2, the PUB-001c pack gains its witness outcome, and matrix
line 129's two §2.1 rows record the red instead of promising a booking that did not happen.

## The fact that broke the explanation

`apps/web/e2e/project-website-v26.mjs:355` asserts the Graphics group's legend is `Graphics`. Two CI dispatches
of `line5-browser-witness.yml` failed there with `Error: ASSERTION_FAILED: graphics legend is "Graphic"`:

- run 51898904977 on `b68d3eb0d` (PUB-001b's head), which is what `settledDialogState` was written against;
- run 51929978959 on `e04129086` (PUB-001c's landed head), which ran *through* `settledDialogState`.

`settledDialogState` answers only when two `dialogState` reads 200 ms apart are JSON-equal
(`apps/web/e2e/project-website-v26.mjs:214-223`). A value that survives two consecutive settled reads, on two
heads a day apart, is not a frame caught mid-repaint, so D-728's and the PUB-001b pack's stated cause are
withdrawn rather than softened. Scenario 01 reached and passed the heading, the privilege line and all three
divergence-note assertions before it, so the dialog that painted was this unit's dialog, and the artifact
records no console error, no page exception and no failed API call.

## What has been ruled out, by measurement, and what has not

Ruled out, on this head:

- **A string someone wrote.** `git grep -nE 'Graphic($|[^s])'` over the whole tree returns five lines: two
  `feColorMatrix in="SourceGraphic"` filter attributes in the brand SVGs and three sentences in this
  repository's own documents that quote the error message. `git log --all -S'Graphic"' -- apps/web` returns
  `e04129086`, `9111b2ffb` (the harness comment quoting the failure) and two SVG commits; `git log --all
  -S'>Graphic<'` returns nothing.
- **A second carrier of the attribute.** `apps/web/src/workspace-project-website.ts` writes `data-pw-graphics`
  once, on the fieldset at `:387`; `:181`, `:394`, `:395`, `:396` are `data-pw-graphics-empty/-activity/
  -tracking/-note`, which an exact attribute selector cannot match. The legend at `:388` is
  `<legend>${esc(say(locale, "Graphics", "نمودارها"))}</legend>`.
- **Something rewriting the DOM.** `git grep "textContent = " -- apps/web/src` has no legend target, and
  `MutationObserver` appears only in `apps/web/src/main.ts` and `apps/web/src/global-assistant-launcher.ts`.
- **A stale served bundle.** `git ls-files` tracks no bundle at all, and the workflow checks the pin out
  (`git checkout --detach "$PIN_SHA"`, `.github/workflows/line5-browser-witness.yml:305`) before it runs
  `npm run build` (`:326`); `apps/web/app.html:29` asks for `/dist/main.bundle.js`, which
  `src/construction_pm/preview/server.py:767` maps to the built file. The artifact's `preview-server.log`
  shows that route answering `200 1367816` (the handler logs the compressed length; the uncompressed bundle is
  several times that).
- **A locale side-effect.** `pinWorkspaceLanguage(page, "en")` runs at `:338` before scenario 01 and refuses
  loudly if the document never settles on `en`; the Persian branch would answer `نمودارها`, not `Graphic`.

Not ruled out: the mechanism. What is left is a value present in the served page that this tree does not
contain as a string, which is why the harness now prints the page instead of arguing about it.

## What ships

- `apps/web/e2e/project-website-v26.mjs`: `labelDiagnosis(page, attribute)` returns the matched group count, the
  legend's `outerHTML`, its child-node list (so a split text node is visible), every legend in the dialog, the
  script tags, and a same-origin fetch of the served bundle counted for `Graphics` against `Graphic(?!s)`;
  `assertLegend(...)` calls it only when the value already disagrees, then fails with both readings. The three
  legend assertions (`:355`, `:361`, `:583`) now route through it. Conditions are byte-for-byte the expectations
  they replace — no assertion is relaxed, and a green run pays no fetch.
- `apps/web/src/workspace-project-website.test.ts`: the Graphics and Reports tab tests now match
  `<fieldset data-pw-graphics>\s*<legend>Graphics</legend>` and the Reports pair, instead of the bare fieldset.
  The markup is pinned where the panel builds it, so the next red can only be about the page, not the source.
  Test counts do not move; the assertions got harder.

## Measured, not asserted

- `node --check apps/web/e2e/project-website-v26.mjs` → clean; 8 scenarios unchanged (01 dialog, 02 publish,
  03 edit, 04 schemes, 05 delete, 06 Graphics, 07 Reports, 08 Close).
- `npx tsx --test src/project-website-api.test.ts src/workspace-project-website.test.ts` → **45 passed / 0
  failed** with the two legend pins in place, over the tree whose `workspace-project-website.test.ts` blob is
  `db647191241102e68ae2f0a5d4d1a2ebd080506b` — identical to this head's, which is why the run was taken in the
  sibling checkout that carries `apps/web/node_modules` (`D:/Temp/line3-pub001c-wt`) rather than pretending
  this one did.
- `py -m pytest tests/test_matrix_row_shape.py tests/test_e2e_harness_register_census.py
  tests/test_witness_report_gate_contract.py -q` → **48 passed in 43.05s**.
- `node docs/qa/tools/v26-help-parity-audit/line5-closure-census.mjs` → **GREEN**; with
  `LINE5_CENSUS_CONTROL=1` → **CONTROL PASS: all 8 planted falsifications were refused**.
- `node register-run-claims.mjs` → **14 claims, 0 rows refusing**; `register 140 rows, 153 citations, 132
  distinct runs, 0 cited runs absent from the map`.
- `node register-evidence-resolve.mjs` → **GREEN: every named citation resolves to exactly one tracked file**
  (140 rows: 115 ci, 22 phrase-only against a baseline of 22, 3 resolvable, 0 unresolvable, 0 ambiguous).
- `node build-help-coverage-matrix.mjs` → wrote `help-coverage-matrix.tsv` (668 252 bytes) and
  `CUBI_V26_HELP_COVERAGE_MATRIX_2026-12-02.md` (8 271 bytes) **byte-identical to the committed pair**, so no
  ledger row moves under this unit and the rebuild is recorded as a no-op rather than a change.
- Harness pre-flight `node docs/qa/tools/v26-help-parity-audit/preflight-witness-hooks.mjs
  apps/web/e2e/project-website-v26.mjs` → attr names **24/24**, attr=value **19/20**, command ids **1/1**, api
  routes **3/3**. The one finding is still `value="admin"`, painted by `src/construction_pm/preview/server.py`
  outside the tool's `apps/web/src` scan root — the same scope artifact the PUB-001c pack records, and this
  unit's diff adds no selector, since `labelDiagnosis` walks `document.scripts` instead of querying one.

## What this does not claim

No browser leg is green, so nothing books: register row 86 stays at six scenarios (HS-024 — a red artifact
books nothing), PUB-001b's owed leg stays owed, and matrix line 129 keeps `WIRED_WRITE`. This unit does not
identify the mechanism behind `"Graphic"`; it makes the next artifact describe it. The witness for this change
is the same dispatch: `line5-browser-witness.yml` on the landed sha with `-f harness=project-website-v26.mjs`,
whose artifact will then carry the painted markup and the bundle counts in the failure text if the legend is
still short, or pass and leave the two withdrawn sentences as the record of why the instrument exists.
