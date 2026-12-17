# Register coordinate drift — census, adjudication, repair (line 5, CB-44, 2026-12-17)

## What was measured

`toolbar-verdicts.tsv` carries the parity verdict for each Help v26 toolbar leaf, and its `reason` column cites
`path:line` coordinates in the shipped tree as the evidence for that verdict. Those coordinates rot as
`main.ts` / `workspace-desktop-shell.ts` / the route files grow, so a row can describe the product correctly while
pointing at a line that holds something else entirely. The census instrument
([register-coordinate-drift.mjs](register-coordinate-drift.mjs)) re-reads every coordinate against the working tree
and classifies it; the repair instrument ([register-coordinate-repair.mjs](register-coordinate-repair.mjs)) carries
one adjudicated decision per repointed coordinate and re-measures each of them in `--check`.

Run on head `903894718`, 139 register rows, **150 coordinates** (104 with a written path, 46 shorthand continuations
of the form `rail row :1665` that inherit the file the sentence already named):

| stage | OK | NEAR | STALE | ABSENT | NOPATH | AMBIGUOUS | HISTORIC | NOCAND | drift |
|---|---|---|---|---|---|---|---|---|---|
| before repair | 22 | 1 | 38 | 28 | 1 | 28 | 3 | 29 | **95** |
| after repair | 33 | 1 | 31 | 47 | 0 | 1 | 3 | 34 | **79** |

`drift` counts STALE + ABSENT + NOPATH + AMBIGUOUS. The repair removed every unresolvable citation (28 AMBIGUOUS
bare `pages.txt` cites → 1, and the 1 NOPATH) and moved 11 coordinates onto lines that hold their own anchor.

## The repairs

74 decisions over 29 register rows, each one written by measuring the declaration the sentence claims, never by
shifting a number until the census went quiet:

* **dispatch cases in `main.ts`** — `edit.export-excel` `:2374`→`:3352`, `admin.preferences` `:2355`→`:3326`,
  `tools.activity-codes` `:2366`→`:3290`, `file.print` `:2264`→`:3241`, `workspace.refresh` `:2265`→`:3125`,
  `edit.find-next` `:3027`→`:3259`, `edit.replace` `:3043`→`:3275`, `project.set-default` `:3008-3019`→`:3149-3159`,
  `clearWorkspaceFindSession()` `:861`→`:999`, `collectFindHits` `:2774`→`:2996`, `documentationHref` `:2269`→`:3251`.
* **menu / rail / chord rows in `workspace-desktop-shell.ts`** — `file.check-in` `:999`→`:1164`,
  `file.check-out` `:1010`→`:1175`, `file.print-preview` `:656`→`:1206`, `edit.find` `:1179`→`:1303`,
  `edit.replace` `:1188`→`:1312`, `edit.dissolve` `:698`→`:1343`, `shortcut.commit` `:364`→`:2106`,
  `REASONS.obs` `:360`→`:752`, `REASONS.autoReorg` `:367`→`:762`, chord map `"project.set-default": "p"`
  `:847`→`:923`, plus the shorthand continuations `rail row :1665`→`:1814` and
  `the toolbar title at :1711`→`:1819`.
* **registry entries** — `project.check-in` `:236`→`:251`, `project.check-out` `:235`→`:250`,
  `project.set-default` `:225`→`:241`, `enterprise.users` `:287`→`:326`, `edit.dissolve` `:288`→`:295`,
  `tools.check-schedule` `:417`→`:455`, `tools.global-change` `:435`→`:483`, `tools.apply-actuals` `:442`→`:490`.
* **one coordinate was on the wrong file** — row 82 (View > Bars) cited `main.ts:2257` for the dialog routing; the
  routing is `case "dialog.bars"` in `workspace-desktop-shell.ts:3045`. Repointed with the file named.
* **python evidence** — `administration_api.py:462-582`→`:573-695` (`def currencies` … `convert_amount`),
  `administration_application.py:797`→`:909` (`def currency_conversion`),
  `project_lifecycle_routes.py:9825`→`:10203` (POST `/p6/codes`), `wsgi.py:163-171`→`:156-172` (`def _dispatch(`),
  `production_composition.py:1263`→`:1304-1307` (the dissolve mount).
* **dialog and test spans** — `workspace-dialogs.ts:1314-1427`→`:1337-1450` (`scheduleCheckDialogMarkup`),
  `workspace-find.ts:242-291`→`:253-291` (the find session block),
  `workspace-desktop-shell.test.ts:586-590`→`:580-604` (the Set Default test).
* **corpus qualification** — 32 bare `pages.txt:NNNN` cites named no book although six corpora ship a file of that
  name on this tree (`administration-v26` 4400 lines, `engineering-v26` 43089, `licensing-v26` 702,
  `reporting-guide-v26` 2308, `user-guide-v26` 14137, `visualizer-help-v26` 4010). Each one now carries its corpus
  path. Two were decided by the prose that already named the book and confirmed by reading the cited window
  (`user-guide-v26` `:3641-3668` = "Create project codes"; `administration-v26` `:3594-3598` =
  "Store Period Performance option"); the rest by the size rule, and where the row quotes Help the quoted literal was
  found at the cited line ("Alt-E, F" `:2089`, "Find Next" `:3026-3029`, "Replaces text found in" `:3030-3032`,
  "Alt-T, O" `:2183`, "Opens the Find dialog box" `:3011-3015`).

53 decisions carry an anchor that `--check` re-measures on the cited line or span; the other 21 are corpus
qualifications whose floor is that the numbered line exists in the corpus now named. Both are falsifiable.

## Coordinates flagged and deliberately NOT changed

Adjudication reads the cited line, so the census verdict is not the decision. These were confirmed correct against
`903894718` and stay as they are: `apply-actuals-api.ts:39`, `workspace-find.ts:208` (`findDialogMarkup`),
`workspace-replace.ts:279` (`mountWorkspaceReplaceDialog`), `global_change_api.py:134` (`SUPPORTED_SUBJECTS`),
`dissolve_routes.py:35-38` (`owns()`), `project_lifecycle_routes.py:8696` and prefix `:8705`,
`p6_code_repository.py:33/:76-81/:80/:99-100`, `workspace-presentation.ts:479` (the sight-line default),
`workspace-schedule-check.ts:53-106` (the analysis list), `global-change-contract.ts:208`,
`workspace-progress.ts:885`, `workspace-period-actuals.ts:11/:109`, the `tools.period-performance` chord at
`workspace-desktop-shell.ts:952`, the store-actuals dispatch at `main.ts:3951`, and the historical pin
`workspace-toolbar-registry.ts:148 … at 27d78bd7a`.

## Why the census still reports 79, and why `--strict` is not a merge gate

Two honest limits, both measured here rather than assumed:

1. **ABSENT over-reports on code coordinates.** The anchor set comes from the prose before the citation, and this
   register writes identifiers that the source never spells: row 74 says the shell disables `org.obs` "with the
   reason at" `…:752`, and line 752 really is `obs: { en: … }`; row 6's clause ends "…served
   p6-remote-exchange.v1 routes; menu row" before the check-in coordinate, so the harvested tokens describe the
   transport, not the menu row. Of the 39 remaining code-side flags, the ones inside the 74 decisions were each
   read and confirmed; the census cannot tell those two situations apart.
2. **The flags also under-report.** Row 58's `workspace-desktop-shell.ts:698` read OK/NEAR and the line actually
   holds `administration: { en: "Administration" … }`, a different menu's label. A classifier that can miss drift in
   one direction must not be trusted as a gate in the other, so `--strict` exists for a repair author to walk the
   list, and `register-coordinate-repair.mjs --check` — which re-measures the claim rather than a token neighbourhood
   — is what this unit gates on.

The 40 corpus-side flags are the residual work: verifying that a Help page number really carries the quoted sentence
means reading the book, which this census deliberately does not do. They are itemised in
`cb44-census-after-repair.log` (kept in the unit's local evidence, not committed) and are queued as their own unit
rather than being quietly excluded from the count.

## The same drift in the next ledger (measured, not repaired here)

The census takes `--ledger=<repo-relative.tsv>` because it is not a toolbar-register tool. Pointed at
`help-coverage-matrix.tsv` on this head it measures **974 rows, 326 coordinates (39 shorthand)**:
OK 44, NEAR 5, STALE 99, ABSENT 86, NOPATH 0, AMBIGUOUS 4, HISTORIC 4, NOCAND 84 → **drift_coordinates=189**,
ok_share 0.13. That ledger is line-adjacent but larger than the one repaired here, so it is queued as its own unit
with this instrument as its gate; it is deliberately not swept into this changeset, which stays 5 files and 29
repaired register rows.

## Screening the next ledger exposed an instrument blind spot

Pointing the census at `help-topic-verdicts.tsv` — the register that authors the coverage matrix's evidence column —
gave the census's first run on a ledger that does not write its anchors the way the toolbar register does. The toolbar
register writes the claim *before* the citation (`the command row at :288`); the topic register writes it *after*
(`administration_persistence.py:48 DICTIONARY_CODES, :128 the Units of Measure tab entry`), so a pre-citation anchor
scan reports NOCAND or ABSENT for reasons that have nothing to do with the tree. 84 of 326 coordinates in that ledger
read NOCAND.

Two additions, both measured rather than assumed:

* **An annotation pass (`ANNOTATION …` line, plus a `--dump=` of every coordinate with its candidate lines).** For
  each coordinate the words after the citation are harvested within the same clause — cut at the next coordinate and
  at the end of the sentence — and only identifier-shaped or file-rare tokens (≤ 30 occurrences) count, because
  otherwise any line containing the word "record" passes. The pass is report-only: it never moves a coordinate out of
  its `classify()` verdict, and the toolbar numbers are byte-identical before and after it was added (150 coordinates,
  drift 79, OK 33, NEAR 1, HISTORIC 3, NOCAND 34).
* **Three annotation controls in the self-test, which runs on every census:** a rare identifier planted on the cited
  line must read `ANN_OK`, the same identifier on a cold line must read `ANN_ELSEWHERE`, and an identifier that
  occurs more than 30 times in the file must be dropped (`ANN_NONE`). Fired on both ledgers:
  `rare_identifier_on_line=ANN_OK(baseline_type@25) rare_identifier_on_cold_line=ANN_ELSEWHERE over_common_identifier=ANN_NONE(ApiResult)`.

What the pass says about each ledger, on head `ce411208f`:

| ledger | coordinates | ANN_OK | ANN_NEAR | ANN_ELSEWHERE | ANN_ABSENT | ANN_NONE | agree | conflict |
|---|---|---|---|---|---|---|---|---|
| `toolbar-verdicts.tsv` | 150 | 10 | 0 | 9 | 36 | 94 | 32 | 12 |
| `help-topic-verdicts.tsv` | 326 | 11 | 1 | 69 | 90 | 151 | 139 | 22 |

`conflict` is the number worth reading: coordinates the pre-citation scan called OK or NEAR while the row's own
annotation identifier is not on the cited line. Those 12 and 22 are under-reported drift, and they are why this unit
gates on a repair instrument that re-measures a written claim (`register-coordinate-repair.mjs --check`) rather than
on any single classifier's verdict. `ANN_ABSENT` is not a verdict either — an annotation can legitimately name a
symbol that lives in the file the *next* clause cites — so every flagged coordinate still has to be read.

The provenance of the matrix's citations was measured before any repair was planned, by a throwaway script kept as
local evidence (`cb45-provenance.mjs`; it carries the same negative control as the census — a planted fake citation
traces to zero sources, a real one traces to its register): **all 211 unique coordinates in
`help-coverage-matrix.tsv` (326 written citations, 0 orphans) come verbatim from `help-topic-verdicts.tsv`**, and the
census classifies both ledgers into identical buckets (326 coordinates, 39 shorthand, drift 189) even though one has
150 rows and the other 974. That fixes where CB-45 must work: repairing the generated matrix would be overwritten by
the next build, so the repair belongs in the topic register, followed by `build-help-coverage-matrix.mjs` and a
re-census of both.

## Controls that fired

* Census self-test on every run: `63/65` planted stale→STALE / ok→OK coordinate pairs discriminated, planted ghost
  path → NOPATH, planted `at <sha>` pin → HISTORIC with the same coordinate reading OK when unpinned, and a
  unique-by-size corpus cite resolving to one file.
* Repair checker against a one-character falsification: `…shell.ts:2106` → `:2107` made `--check` print
  `REPAIR-RED … row 115` and exit 1; restoring the file reproduced digest `c505ecdd43cc94ea`, and `--check` returned
  green. Nothing is written when any assertion fails.
* After the `--ledger` generalisation the toolbar census reproduced its own numbers exactly (150 coordinates,
  drift 79, OK 33, NEAR 1, HISTORIC 3, NOCAND 34), so the column picking did not silently change what is counted.
  Attribution of an unattributable shorthand is dropped rather than guessed: a bare `:NNNN` with no preceding path in
  the row is not a coordinate anyone can check.
* `build-toolbar-parity.mjs --check` → `toolbar parity matches the register: 139 Help rows, 139 verdicts.`
* `build-help-coverage-matrix.mjs --check` → `coverage ledger matches its inputs: 974 Help topics.`
* Verdict distribution is unchanged by this unit (MATCH 80 / PARTIAL 25 / GAP 18 / ENTERPRISE_SCOPE 7 /
  DOCUMENTED_DIVERGENCE 5 / P6_DESKTOP_ONLY 4): the repair moved citations, not claims.

No browser witness ran or was required: this unit changes no shipped code, and the charter keeps the previous
witness for docs-only units.
