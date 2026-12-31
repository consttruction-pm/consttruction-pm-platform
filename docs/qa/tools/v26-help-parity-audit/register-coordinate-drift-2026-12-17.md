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
* **one coordinate was on the wrong file** — row 82 (View > Bars) cited `main.ts:2250` for the dialog routing; the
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
`workspace-desktop-shell.ts:952`, the store-actuals dispatch at `main.ts:3944`, and the historical pin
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

The provenance of the matrix's citations was measured before any repair was planned, by a script that carries the same
negative control as the census — a planted fake citation traces to zero sources, a real one traces to its register. On
that pre-repair tree **all 211 unique coordinates in `help-coverage-matrix.tsv` (326 written citations, 0 orphans) came
verbatim from `help-topic-verdicts.tsv`**, and the census classified both ledgers into identical buckets (326
coordinates, 39 shorthand, drift 189) even though one has 150 rows and the other 974. That fixed where CB-45 had to
work: repairing the generated matrix would be overwritten by the next build, so the repair belongs in the topic
register, followed by `build-help-coverage-matrix.mjs` and a re-census of both.

Those step-1 numbers describe a tree this unit then edited, so the instrument is committed (`register-provenance.mjs`)
and the measurement was repeated on the merged tree: `logs/register-provenance-merged.log` reports
`coordinates=249 orphan_not_in_any_committed_source=0`, `STATES line-exists=241 file-unresolved=8`, 327 written
citations across 974 matrix rows, and `source topic-verdicts coords=249` — the provenance claim survives the repair
exactly: every coordinate the generated matrix carries still spells out of the topic register, and nothing was authored
in the generator. Compared against the pre-repair matrix at `92ad02a03` (237 unique, 327 written) the repair retained
155 literals, replaced 82 and introduced 94; the written-citation count is unchanged because the repair re-anchored
existing citations instead of adding any. The 8 `file-unresolved` coordinates are bare basenames — e.g.
`pages.txt` lines 5320-5325, which several corpora share — and are recorded here rather than silently dropped, because a
basename that resolves to more than one file cannot be judged by this instrument at all.

## Controls that fired

* Census self-test on every run: `63/65` planted stale→STALE / ok→OK coordinate pairs discriminated, planted ghost
  path → NOPATH, planted `at <sha>` pin → HISTORIC with the same coordinate reading OK when unpinned, and a
  unique-by-size corpus cite resolving to one file.
* Repair checker against a one-character falsification: `workspace-desktop-shell.ts` line 2106 → `:2107` made `--check` print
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

## Second round: the 4 residuals, and what re-anchoring them proved about the census

CB-44 landed with 4 coordinates its own `--check` still called drifted. They had been re-anchored to the *nearest* line
carrying the anchor text, which is a different question from the one the register asks. Re-measured by **line identity** —
take the exact text the old coordinate pointed at in the landing tree (`git show a361b145c:<file>`), then find that
identical trimmed line in the current file:

| register row | cite | now | proved by |
|---|---|---|---|
| 13 | `administration_application.py:909` | `:919` | `def currency_conversion(` occurs once, at 919 |
| 28, 29 | `project_lifecycle_routes.py:10203` | `:10361` | `/p6/codes` occurs 6 times; the nearest hit to 10203 is the GET branch at 10329, and the sentence cites the POST branch |
| 58 | `production_composition.py:1304-1307` | `:1315-1318` | `build_dissolve_routes` |
| 58 | bare ` and :1315` | ` and :1377` | `dissolve_routes,` inside the routes tuple — the +11 neighbour (1326) is `_build_project_checker_routes`, which the sentence does not claim |

Row 58's bare ` and :1315` predates this table entirely: CB-44 moved the `:1263` half of that pair and left its
continuation behind. A shorthand continuation cite is invisible to a `path:line` regex, which is why the repair table
carries it as its own decision with a literal (`" and :1315"`) instead of a coordinate.

### The apply bug that this exposed

Re-running `--apply` after the repair *corrupted the register*: 35 of 75 decisions were written a second time, and 30 of
those produced double-prefixed paths, because a corpus-qualification decision has its `old` literal as a **suffix of its
`new`** literal (`pages.txt:27271` → `docs/reference/help/engineering-v26/pages.txt:27271`). A checker that asks "does
this cell still carry exactly one `old`?" cannot tell a drifted cell from a repaired one. `--apply` now tests the new
literal first, counts a landed decision as history rather than a rewrite target, and still runs the anchor assertion on
it — which is what detects new drift in a row whose repair landed. The file came back from `HEAD` (`git checkout`, which
preserves the CRLF smudge) and a second `--apply` prints `REPAIR no-op`.

### Census additions, each with a live plant

* **`ANN_RESOLVED`**: a coordinate the pre-citation scan calls STALE/ABSENT is rescued when the row's own trailing
  annotation names a credible identifier that is measurably on the cited span. On the merged head this rescued 14 topic
  and 3 toolbar coordinates.
* **Route-path specificity**: `anchorCandidates` now harvests quoted route paths (including the last-two-segments form),
  and `specificAnchors` drops any form occurring 0 or more than `ANN_MAX_OCC` (30) times. Measured live:
  `p6_codes:6` kept, `api_projects:239` dropped.
* **Credibility of an annotation symbol**: directory names (`construction_pm` — the rule drops a token followed by `/`)
  and mid-word chopped identifiers (`project_i` from `project_id`) are not symbols. Two false rescues were audited out
  this way, each with its own plant: the chop guard is tested as a pair, mid-word cut → `ANN_NONE` and the same text
  with a space after it → `ANN_OK(chopped)`.
* **A red that locates itself**: a failed anchor assertion prints `anchor_now_at=[…]`, every line of the cited file
  carrying that anchor. Without it the next reader re-derives the whole repair by hand, which is how a drifted cite
  survives two rounds of attention.
* Scope guard: if the annotation pass rescued *everything* the census had flagged, that would be a classifier that
  believes itself; the census exits 1 when `rescued >= drifted_before`.

## CB-45: the repair had to survive a merge

Main's TOOLS-005 delivery moved **133 of the 152** coordinates `topic-coordinate-repair.mjs` had landed, without
touching a single claim. The decisions cached a pair of numbers; numbers are the one thing a merge is allowed to
invalidate. The instrument now treats the cached number as derived data:

* `slideEntry` re-places every `to` against the entry's anchor texts on the current tree. Tolerance is bounded
  (`SLIDE_TOL = 400`, `SPAN_GROW_LIMIT = 220`): an entry whose anchors place it in more than one span, or that would
  grow past the limit, is reported as needing a read instead of being guessed.
* Rows are keyed by the row's **Help address** (chapter, section, title, read at `BASE_REV = a361b145c`), and only
  secondarily by a uniquely-spelled coordinate. A merge that inserts a register row invalidates every row index below
  it; a coordinate can be reworded by the very merge that moved it, so the address must outrank the content match —
  measured as `address_beats_carrier=ok shifted R55->addr R57 carrier R18 landed R57`.
* `rebuildRuns` renumbers every coordinate run a comma-list tail carries, in the order the numbers appear, keeping
  separators and prose tail byte for byte; a token whose runs cannot each be placed by their own anchor is refused.
* `staleClauseOf` is the historical-mention guard: a coordinate inside a clause that declares itself stale (`"Old
  anchors X and Y no longer describe the menu"`) belongs to the disclosure leg, because renumbering it would make the
  row assert the opposite of the evidence. The two Admin-Menu rows keep their numbers and are disclosed instead. The
  plant asks the *rewrite* leg to renumber a disclosed stale coordinate and requires a refusal with the historical
  reason, while the disclosure leg reports no red for that same coordinate — the guard discriminates, it does not
  reject everything mentioning drift.
* `replaceHits` returns early on an empty needle. `String.indexOf("", i)` clamps to the end of the string, so the scan
  advanced no further and never terminated; a disclosure entry has no `from` token, which is exactly the case that
  reaches here empty.
* Occurrence and trim scans are memoised. Un-memoised, a 152-entry table cost minutes, which is how a checker stops
  being run before a merge.

## One census version, one tree: the repair measured against main

Comparing a dump made before the census was hardened with one made after it mixes two variables — what the register
change did, and what the classifier started being able to see. A carry comparison across a docs-only merge (no source
file moved) showed 5 apparent `resolved_to_drifted` regressions that were really `NOCAND -> STALE`: the census had begun
judging cites it used to refuse to judge. So the delta classifies four outcomes, and the comparison re-runs main's own
register bytes through the current census on the merged tree:

| ledger | coordinates | drifted at `92ad02a03` | drifted at `dee8e8ca8` | drifted_to_resolved | resolved_to_drifted | same-class | partition |
|---|---|---|---|---|---|---|---|
| `help-topic-verdicts.tsv` | 412 | 228 | 179 | 49 | **0** | 1 (OK→NEAR) | 412/412 |
| `toolbar-verdicts.tsv` | 151 | 81 | 78 | 3 | **0** | 0 | 151/151 |

Both dumps are produced by the same `register-coordinate-drift.mjs` on the same tree; the register files are swapped and
restored byte-identically (`RESTORE ok topic sha=2fcc87caa4`), so the only variable is the register text. The delta
asserts its own partition: when `ANN_RESOLVED` was added to the census and not to the delta's good-set, 12 aligned
positions fell through every branch and the script quietly reported a total 400 of 412. A join that cannot state
`classified == aligned_slots` is decoration.

That comparison is now the repo instrument `register-carry-delta.mjs` (defaults to `merge-base HEAD origin/main`,
`--base=`/`--ledger=`/`--keep-dumps` for other rounds). Its own run on this head is kept in
`logs/register-carry-delta-2026-12-17.log`, and it carries two controls beyond the four-bucket plant: the synthetic
`resolved_to_drifted` must be *reported without* turning the process red — otherwise the instrument could never be used
as a gate, since it would always fail its own self-test — and the same synthetic data under the real (non-plant) path
must turn it red, so the first control is not just a silent classifier. Both print `ok`, and the earlier version of this
script failed exactly that way: `CARRYDELTA RED exit=1` with every register leg green.

## The merge with line 3

`92ad02a03` edited the `evidence` cell of 4 rows of `help-topic-verdicts.tsv` while this unit re-anchored 67. Measured
before resolving: identical row sets (153 rows), 82 rows untouched by either side, 0 rows where both sides changed the
same column. The register is therefore a row-wise union, and line 3's pointer-reachability findings stay byte for byte
(`git diff --numstat HEAD^1 HEAD -- help-topic-verdicts.tsv` → 4/4, exactly their rows). The union is written by
`register-merge-union.mjs`, which reads the three merge stages by default and takes `--replay=<merge-ref>` to rebuild a
past merge from its own parents. Replaying `dee8e8ca8` reproduces the landed register byte for byte (`differing=0` over
154 lines, `logs/register-merge-union-replay-dee8e8ca8.log`). Its plants fire both ways: a cross-side edit of the same
evidence cell — line 3 editing the cell this unit repaired — is refused rather than resolved by preference, and
reverting one ours-only row to base, the damage a side-losing merge actually does, is detected. Keeping `cb45-provenance.mjs` session-side was the original call, on the reasoning that only the scripts
gating every merge belong in the repo.
That reasoning is retired here: the owner's line-management rule is that the evidence and the instrument that produced it
both live on GitHub, and a journal that cites a file nobody else can open is a citation to nothing. The script is now
`register-provenance.mjs` in this directory — it takes an optional repo root and otherwise self-locates like the other
four — and the merged-tree measurement it produced is committed with it. The two derived tables were not merged by hand at all: both were regenerated from the merged
registers, so `build-toolbar-parity.mjs --check` and `build-help-coverage-matrix.mjs --check` pass on the merge commit
itself.

## Gate numbers on `dee8e8ca8`

* `topic-coordinate-repair.mjs . --check` → `REPAIR decisions=152 rows=67 occurrences=152 already_applied=152
  pending=0 anchor_checks=442 red=0`, disclosures `measured_unchanged=22 rows=18 anchor_checks=57 red=0`,
  `planted_falsifications_caught=5/5`
* `register-coordinate-repair.mjs . --check` → `decisions=75 anchor_verified=54 corpus_line_verified=21`
* `build-toolbar-parity.mjs --check` → 139 Help rows / 139 verdicts; `build-help-coverage-matrix.mjs --check` → 974 Help
  topics (697 AREA_REVIEWED / 213 AUDITED_ROW / 64 OUT_OF_SCOPE)
* `monitor-thresholds-row-cites.mjs` → 16 checks, red=0, planted controls 3/3. It was red twice on this head before the
  last fix: `project_lifecycle_routes.py:6183` (the monitor call is at 6294 today, same line-identity method) and the
  harness-file census in the CB-39 witness row (128 at `b96c379cb`, 129 on this head, re-measured 3 pass / 0 fail).
* Delivery boundary, measured by `delivery-scope.mjs` (`logs/delivery-scope-2026-12-17.log`): 20 paths, all under
  `docs/qa/`; zero `src/`, `apps/`, `docs/deploy/`, `docs/reference/` lines; each register changed only inside its
  citation column (67 and 4 rows), verdict words unmoved, 153 and 140 CRLF breaks with zero bare LF. The bundle runs the
  five generators/checkers above on the same tree and re-checks the hand-edited witness row against an authorised
  literal list, which rejects a renumber planted inside the cell it just accepted (`9,669` → `9,670` refused).

## Still open

* 179 topic and 78 toolbar coordinates are still flagged. 92 and 45 read ABSENT — the sentence's claim is prose or a
  Help-corpus line from which no symbol can be harvested — and 82 and 32 read STALE against an anchor the census matched
  to a different line. `logs/residual-scope-2026-12-17.log`, regenerated on this head by `register-residual-scope.mjs`,
  breaks that residue into the next unit's work list: 84 topic rows and 19 toolbar rows, by kind
  `path=150 / shorthand=17 / list=12` and `path=48 / shorthand=30`, with 78 and 47 carrying no annotation at all and 39
  of the toolbar cites pointing into the `pages.txt` corpus, which a symbol harvest cannot verify and needs a
  literal-search pass instead. Every one needs a per-row read; that is the next unit's scope, not a mechanical pass.
* Row 58's two `production_composition.py` cites stay census-STALE because that sentence names modules rather than line
  symbols. Countervailing evidence: CB-44's explicit `build_dissolve_routes` and `dissolve_routes,` anchors both pass.
* 22 disclosures stay unrenumbered by the historical-mention guard.
* Carried boundary blocker from CB-43: Help's multi-project Store Now needs a derivation endpoint in
  `src/construction_pm`, outside line 5's declared scope.

## What moved to GitHub rather than staying on the drive

The round closed with an owner rule: a unit is not finished where its result lives only in a local session directory. So
the three instruments that made the claims above are committed next to the ledgers they gate — `register-carry-delta.mjs`,
`register-merge-union.mjs`, `delivery-scope.mjs` — each self-locating, so they run from any checkout rather than from one
machine's absolute path, and each with a plant that proves its guard can fire. A fourth joins them:
`register-residual-scope.mjs`, which runs the census over both registers itself and prints the residue as a schedulable
list (`logs/residual-scope-2026-12-17.log`), keyed by row *and* literal so a disclosed coordinate cannot excuse a
different coordinate on the same row. Its plant caught two real porting bugs before commit: annotations were being
counted into the file histogram, and the disclosure set was built from arrays of pairs instead of the joined key, so
nothing matched. The run logs that back the numbers are committed under `logs/` beside the 387 the directory already
carries. Two of the three gained something by the move: the carry delta needed the verdict-isolation controls described
above, and the union needed `--replay`, because an instrument that can only run while a merge conflict is live can never
be validated, and an unvalidated instrument is an assumption.

The same rule moves the browser witnesses off the RAM queue: `.github/workflows/line5-browser-witness.yml` (committed on
`line5/cb41-apply-actuals-parity-2026-12-16` as `d5d673751`) runs the unchanged `apps/web/e2e/*-v26.mjs` harness against
the served full-stack preview on an Actions runner, deriving its matrix from the harness files the change touches, and
posts the verdict, artifact bundle and evidence date on the job summary. It is not pushed yet: GitHub refuses any push
that creates or updates a file under `.github/workflows/` unless the credential carries the `workflow` scope, and this
machine's token has `gist, read:org, repo`. The witness therefore stays BLOCKED on one owner authorisation
(`gh auth refresh --hostname github.com -s workflow`, or committing that one file from the GitHub web UI); the local
2.50 GB sustained gate remains the alternative path and has not been lowered.

No browser witness ran or was required in either round: these units change no shipped code, and the charter keeps the
previous witness for docs-only units.

## Third merge with main: the census reproduced on the combined tree

Checks went green on `c49ae4009` (all three python legs, four typechecks, the preview), while `origin/main` had moved to
`29d62a214` by 192 files — 9 of them under `apps/web` (`scenario-api.ts`, `scenario-merge-dialog.ts`,
`scenario-reasons.ts`, `scenario-difference-report.ts` and their tests, plus one e2e harness). A register cites code by
file and line, so the question before merging is whether that movement relocated anything the rows point at. It did not:
the overlap between main's 192 changed paths and this unit's paths is zero, and neither register names a
`scenario-*` file at all (grep of both TSVs: 0 hits).

`origin/main` was therefore merged into the branch (`17af73cde`, no conflict), and the two measuring instruments were
re-run on the combined tree rather than trusted to carry: `logs/residual-scope-17af73cde.log` reports the topic
register at `coordinates=412 flagged=179 rows_involved=84` and the toolbar register at `151/78/19` — the same verdict
counts as the pre-merge run — and `logs/delivery-scope-17af73cde.log` re-measures the boundary at `PATHS modified=22`
(the unit's 20 plus those two logs), still every path under `docs/qa/`, with all five generator/checker legs ok on the
new head, including `ROW_CITES ok head=17af73cde checks=16 red=0`, and the suite row still exactly one changed row in
two listed cells.

Moving `register-provenance.mjs` in with its run log made the final delivery boundary 25 paths, again all under
`docs/qa/` (`logs/delivery-scope-2026-12-17-final.log`, which is one of the 25 it counts). CI then ran on
`e05030d37` — the merged tree, not the pre-merge branch — and every check came back green: `test (3.11)`,
`test (3.12)`, `test (3.13)`, the four `typecheck` legs and the preview, which is the merged-tree compile/typecheck
claim for the 9 `apps/web` files folded in from main. The commit that lands these paragraphs adds only the paths listed
above, and its checks are recorded on the pull request rather than here.

## Landing

`#2516` squash-merged at `2026-12-17T17:31:51Z`; `origin/main` became `4f632c80d`. The gated head was `1721b3219`.

A squash makes that head a non-ancestor of main, so the usual way of confirming a merge — asking whether the head is
reachable, or reading the PR's own verdict after the fact — is unreliable exactly at the moment it matters. The proof
here is therefore about content, and it is produced by a repo-resident instrument so the next reader can run it rather
than take it on trust: `squash-landing-proof.mjs --pr=<n> --prepare` before the merge, `--verify` after. For this PR
(`logs/squash-landing-proof-2516.log`) it reports `BLOB_IDENTITY 25/25 ok`, `FILESET main_moved=25 pr_paths=25
equal=yes`, and `MERGE_TREE predicted=afc906eccd13 landed=afc906eccd13 equal=yes`: every file the unit changed is on
main with the same blob as on the gated head, main moved by exactly that file set and nothing else, and the landed tree
is what a three-way merge of pre-merge main with the gated head predicts.

One chronological detail keeps that honest. The repo-resident instrument was first run on this PR *after* the merge, so
its `--main-pre` value had to be supplied rather than read from a live snapshot; the value it was given, `48a0738c7`, is
the same one a session-side probe recorded independently at 17:15:18Z, sixteen minutes before `merged_at=17:31:51Z`, and
`git rev-parse 4f632c80d^` confirms it is the squash's first parent. So the file-set claim is not circular here — but a
future reader running only `--verify` without an independent pre-merge main has no such protection, which is why
`--prepare` belongs before the merge. That 17:15:18Z snapshot is committed next to the retroactive one
(`logs/landing-state-2516-presnapshot.json` against `logs/landing-state-2516.json`); the two agree on `mainSha`,
`headSha`, `base`, all 25 paths and all 25 blobs, and differ only in `at` — which is exactly what an early
`--prepare` buys.

Both controls discriminate. A planted blob substitution is caught, so the identity claim is not a comparison of a file
with itself. And re-predicting the merge from the head's *parent* yields a different tree (`142996f8baf5` against
`afc906eccd13`), so the tree claim is about this commit; the first version of that control re-predicted from a different
merge base and printed "vacuous", because a branch that shares no paths with main merges to the same tree whatever base
is named — a control that cannot fail is not evidence, and it is kept in the script to say so out loud.

The same self-destruction exists on the boundary side, and it produced two misleading runs before it was understood.
`delivery-scope.mjs` measures everything between its BASE and the tree, and its default BASE is
`merge-base(HEAD, origin/main)`. After a merge that default is main's own tip, so the register legs reported
`changed=0` and seven REDs — not a regression but a unit whose delta had moved into history. Naming a stale base instead
(the pre-merge `29d62a214`) is worse in a different way: other lines land on main meanwhile, and 15 paths from line 2's
`sc32-landing-record` evidence were attributed to this unit. The honest ref for a landed squash is its own parent, so
`logs/delivery-scope-2516-landed.log` runs it against `48a0738c7` and reads `PATHS modified=30` — the unit's 25 plus the
five files of this close-out — `SCOPE toolbar-verdicts.tsv … changed=4 citation_column_only=4 other=0
verdict_words_moved=0` and `SCOPE help-topic-verdicts.tsv … changed=67 citation_column_only=67 other=0`, all five
generator/checker legs ok on this tree (`ROW_CITES ok head=862adece3 checks=16 red=0`), the suite row still one
row in two listed cells, and zero RED lines. That log's own `head=862adece3` line is the HEAD when the run started, not
the commit that files it: it counted the close-out files while they were still uncommitted, and any commit that records
its own boundary moves the HEAD it reports, so the discrepancy is disclosed rather than papered over by re-running.
