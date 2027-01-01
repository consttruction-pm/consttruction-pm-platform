# CUBI assistant tool registry

Part I operational surface for the CUBI Form Builder and Report Intelligence mission: the 20
capability IDs Qoder may discover and invoke, with the contract, evidence and status of each.
Tables A-C are those 20. Table A′ adds the four Form Builder capabilities the mission's own
capability list requires but the 20 IDs did not cover (trialling a formula, reading a released
version, listing assignable members). Table D records the schedule, calendar, global-change and
report tools the same registry composes for the native assistant, which are outside the Part I list
but share its contract, permission model and audit trail. The seven Report Intelligence contracts
added by this mission (`report.*` in Table D) are also outside the Part I list: the Part I REPORT-01..10
IDs are the Form Builder submission surface, while `report.*` drives the report register, and both are
composed into the connector now.
Status vocabulary is defined in [CAPABILITY-STATUS.md](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/docs/integrations/qoder-plugin/CAPABILITY-STATUS.md).

## Provenance

| Field | Value |
|---|---|
| Branch | Tables A–C from `feat/qoder-oauth-pkce-identity`; Table E and the composition counts from `main` |
| Evidence commit | `feeb37d8fa351e2858af0414d13a3b99db283544` (PR #2547 squash) for Table E and the three composition counts. The `document.*` and `audit.read` rows and the updated 51/53/77 counts were re-derived on 2026-12-20 over the document-library and audit-history slices; the three `knowledge.*` rows and the 54/56/80 counts were re-derived the same day over the knowledge-corpus slice; the `progress.read` and `tracking.read` rows and the 54/58/81 counts were re-derived on 2026-12-21 over the progress/tracking slice, and the preview figure was re-measured on the merged tree that also carries SC-43's `scenario.read_reflection` row (**59**, connector still 54, production still 81); the `activity.read` row and the 54/60/82 counts were re-derived on 2026-12-21 over the Activity Table slice, on the tree that merges `origin/main` into it; the `workspace.read` row and the 54/61/83 counts were re-derived the same day over the Workspace control room slice, on the merged tree that carries it; the `schedule.compare` row and the **54/62/83** counts — the third figure unchanged, because that read does not compose on the Postgres runtime — were re-derived the same day over the Comparisons window slice, on this branch's own tip before it lands; and the `schedule.calculate` row and the **54/62/84** counts — the first two unchanged, because the durable run composes on the deployed runtime alone — were re-derived on 2026-12-22 over that slice; and the `cost.read` row and the **55/63/85** counts — every leg up one, because the read composes on the connector, preview and production alike, which the two `schedule.*` ids and the progress pair do not — were re-derived the same day over the cost roll-up slice, on the tree that merges `origin/main` into it; and the `risk.create`/`risk.update` rows and the **57/65/87** counts — connector and preview each booted with both ids present once, the deployed figure by the arithmetic gap 6 documents, since no Postgres DSN exists on this host — were re-derived the same day over the risk register's writes slice; and the `risk.delete` row and the **58/66/88** counts — connector and preview each booted with the id present once, the deployed figure again by the arithmetic gap 6 documents rather than a boot, since no Postgres DSN exists on this host — were re-derived 2026-12-23 over the register's destructive slice; and the `decision.read`/`decision.record`
rows and the **60/68/90** counts — connector and preview each booted with both ids present once, the
deployed figure once more by the arithmetic gap 6 documents rather than a boot, since no Postgres DSN
exists on this host — were re-derived the same day over the approval-decision slice; and the
`expense.create`/`expense.update`/`expense.delete` rows and the **63/71/93** counts — connector and
preview each booted with all three ids present once, the deployed figure once more by the arithmetic gap
6 documents rather than a boot, since no Postgres DSN exists on this host — were re-derived the same day
over the expense-write slice; and the seven `issue.*` rows and the **70/78/100** counts — connector and
preview each booted with all seven ids present once (`tests/test_mcp_server_lazy_composition.py` pins the
connector at 70 with the seven ids listed, and `tests/architecture/test_production_runtime_issue_wiring.py`
boots the preview with `CUBI_AI_ACTIONS_ENABLED` both ways), the deployed figure once more by the arithmetic
gap 6 documents rather than a boot, since no Postgres DSN exists on this host — were re-derived on
2026-12-26/27 over the project-issue register slice; and the two `schedule.job_status`/`schedule.job_result`
rows and the **70/78/102** counts — the first two unchanged and the third up two, because both reads ride the
one `schedule_calculate=` keyword the deployed call passes alone, and the deployed figure is once more the
arithmetic gap 6 documents rather than a boot, since no Postgres DSN exists on this host — were re-derived
2026-12-27 over the durable-run read slice. Re-derive with
the commands at the end — the rows are only as current as that run. |
| Mission baseline | `24710e9add5eeccb225b171ef79a4fefd26f0bce` |
| Recorded | 2026-12-10 for Tables A–C, 2026-12-18 for the capability families and the compositions, 2026-12-20 for the Work Products and Documents family, `audit.read` and the knowledge corpus family, 2026-12-21 for `progress.read`, `tracking.read`, `activity.read`, `workspace.read` and `schedule.compare`, and 2026-12-22 for `schedule.calculate`, `cost.read`, `risk.create` and `risk.update`, and 2026-12-23 for `risk.delete`, `decision.read`, `decision.record`, `expense.create`, `expense.update` and `expense.delete`, and 2026-12-26/27 for the seven `issue.*` rows and for `schedule.job_status` and `schedule.job_result` |
| Line anchors | Every one of the 79 Table D and Table E rows names the line that carries its `tool_name`, verified against the blob on `main` (`git show origin/main:src/construction_pm/<module>`), not against any working tree: the `file:///` paths below point into the main local clone of this repository on `D:`, which sits on its own checkout and can therefore show a different line for the same module. This sweep re-anchored 21 rows whose line had drifted away from their tool (17 in Table D, the 2 `compliance.*` and 2 `team.*` rows that PR #2547's own commits moved) and gave the 7 module-only rows a line, then added the 5 measured ids no table listed. The three `document.*` rows and `audit.read` were added 2026-12-20 and enter `origin/main` with their slices; the three `knowledge.*` rows were measured the same day against the blob that carries them (`ai_action_knowledge_tools.py`, lines 377, 455 and 569), and that module also enters `origin/main` with this slice. The two progress rows are anchored the same way and their module enters `origin/main` with this slice, so until it lands the drift command below reads them from the working tree — the blob that lands — and names the module in its own output; the payload-shape repair moved those two anchors from 470 and 636 to 490 and 649, because the helper it added sits above both builders. The 59th row is SC-43's `scenario.read_reflection`, which arrived on `main` with #2639 and anchors to the blob the same way; the sweep that printed `checked 59 drift 0` ran on the merged tree. The 60th row is this slice's `activity.read` (`ai_action_activity_tools.py:1444`), and because its tool enters `main` with this slice the sweep below was run against the merged tree, where it prints `checked 60 drift 0`; against
`origin/main` it reports nine rows — `activity.read` itself plus the eight moved anchors, and the
"actual" line it prints for each of those eight is exactly the number this row replaced, which is the
honest reading of a slice that has not landed yet. Growing those two modules also moved eight rows that were already on `main`, all re-anchored from the merged blob in the same run: `activity.create` 364 → 372, `activity.update` 613 → 621, `activity.delete` 856 → 864, `wbs.tree` 596 → 619, `resource.capacity` 704 → 727, `resource.leveling` 801 → 824, `resource.check_availability` 1435 → 1458, `schedule.health_summary` 1127 → 1150. The 61st row is this slice's `workspace.read` (`ai_action_workspace_tools.py:744`); it is a new module, so its anchor was read from the module's own blob, and no Table D or E row moved: the merged-tree sweep below reads every row out of the landing blob and none of them is anchored inside a module this slice grows. Eleven *prose* citations in these two documents did move, and are re-pinned here — `origin/main` grew `production_runtime.py` by sixteen lines and `preview/runtime.py` by fourteen above them, and this slice's own four lines in `qoder_capability_registration.py` moved two more. The sweep reads every Table D and Table E row out of the landing blob and prints `checked 61 drift 0 [] from working tree ['ai_action_workspace_tools.py']` on the merged tree — the module named in that last list is this slice's own new file, which `origin/main` does not carry until this row lands, so the instrument falls back to the blob that lands it. A second merge of `origin/main` (SCH-003b #2656, `faad0fe6a`) then moved exactly one further anchor, `project.data_date.update` 275 → 289, because that row's module gained fourteen lines above its `tool_name`; it shifted no prose citation at all, because its edits to `production_runtime.py` (:1454 on that tree, :1458 here) and `preview/runtime.py` (:2264) are single lines replaced in place — those two coordinates are the values after this slice's own insertions, listed with the rest below rather than left as the workspace tree's numbers. Pointed at `d598b5828` — the tip before that merge — the same command prints `checked 61 drift 1 ['project.data_date.update']` and exits 1, which is what shows the re-pin tracks a measured move rather than a guess. The 62nd row is this slice's `schedule.compare` (`ai_action_schedule_tools.py:467` there, `:478` here); it is a new module, so the sweep below reads that one row from the landing blob and prints `checked 62 drift 0 [] from working tree ['ai_action_schedule_tools.py']` on this branch's tip — the other 61 resolve inside blobs `origin/main` already carries, because this slice grows no module a Table D or E row is anchored in. What did move is prose: eleven source coordinates shifted under its insertions and are re-pinned across these two documents and the roadmap — `production_runtime.py` 1452 → 1454, 1481 → 1483, 1511 → 1513, 1648 → 1650, 1719 → 1721, 1767 → 1769, 1806 → 1808 and 1840 → 1861, `preview/runtime.py` 2258 → 2264 and 2588 → 2616, and `qoder_capability_registration.py` 326 → 333. Each was located by matching the cited line *and its two lines above* against the old blob rather than by hunk arithmetic: the bare text repeats — `authorization_policy=policy,` occurs three times in the deployed runtime — so a digit-only search pins a citation into the neighbouring call, which is the failure mode the context rule exists to catch. One citation was wrong rather than moved: the workspace.read record's `workspace-view.ts:2918` for the line-numbers toggle names that file's `gantt` parameter on `origin/main` and on the workspace squash alike, and the toggle sits at `:2919`; the roadmap says so on the record that made the claim. The 63rd row is this slice's `schedule.calculate` (`ai_action_schedule_tools.py:805`), which lives in a module the previous row's slice *created* — so unlike `ai_action_workspace_tools.py` it is already on `origin/main` and the sweep's working-tree fallback never fires for it, and that is what the pre-merge run can honestly say. Three readings, 2026-12-22. Before the code commit, when `HEAD` *was* `c165cd10b` and `HEAD`'s copy of the module was 509 lines with neither this slice's guard lines nor its builder, `REF=HEAD` and `REF=origin/main` printed the identical line: `checked 63 drift 2 ['schedule.compare', 'schedule.calculate'] from working tree []`. After that commit (`825758ac3`), `REF=HEAD` prints `checked 63 drift 0 []` — all 63 rows satisfied out of committed blobs, with the fallback list empty — and `REF=origin/main` still prints the `drift 2` line, which is the honest reading of a slice that has not merged. A third run, with an unresolvable `REF` so every module goes through the working-tree fallback, printed `checked 63 drift 0 [] from working tree [...]` with **27** module names in that last list: it says this tree satisfied the rows, not that any blob did. No reading is the sweep failing to fire — each checked 63 rows, and the two it names are exactly the two rows this slice moved or added. No Table D row is anchored inside that module, and no other Table E row moved. One did: `schedule.compare` 467 → 478, because this slice gave the three shared guards (`_identifier`, `_session_id`, `_checked_execution`) a code parameter and their explanatory lines sit above both builders. What moved in prose is nine coordinates: `production_runtime.py` 1454→1458, 1483→1487, 1513→1517, 1806→1812, 1843→1847, 1851→1855 and 1861→1872, `qoder_capability_registration.py` 333→336, and `ai_action_schedule_tools.py` 63→65; `preview/runtime.py` is untouched by this slice, so its 2264, 2616 and 2897 stand. Four citations turned out to be wrong rather than moved — found by reading the line each one names, not by hunk arithmetic — and are corrected rather than shifted: the two gap-6 rows that said "the `build_ai_action_tools(` call at `production_runtime.py:1736`" and "at `:1769`" named a comment line and a migration-step note, and that call exists exactly once in the deployed runtime — at `:1872`, which is where both rows link now with their old coordinates kept as prose history; the workspace-era row that said the `activity_api` dependency "is built at :1511" was stale by two slices and sits at `:1517`; the roadmap's `risk.identify` paragraph cited `production_runtime.py:1660` for the `build_risk_dependencies(` call although `:1650` holds `report_schedule_store,` on `origin/main` and `policy,` on this head, while the call is `:1692` there and `:1696` here with its `checker=` keyword at `:1701`; and the `qoder_capability_registration.py` parenthetical that said `def _make_executor` "is :298 on this head" is :308 on the landing tree. Five prose links had been re-pinned in their visible text by the previous slice without their `#L` fragments following them (`production_runtime.py` 1513/1511, 1721/1719, 1769/1767, 1861/1840 and `qoder_capability_registration.py` 333/326). All five are closed here, two of them by re-anchoring rather than by copying the number into the fragment: the `1721/1719` and `1769/1767` pair are gap 6's own two rows, whose live target is the single `build_ai_action_tools(` call now at `:1872`, so both link `:1872` and keep their old coordinates as prose history, while `1513/1511` follows the `P6ActivityMasterAPI` construction to `1517/1517`. An audit of every `[file.py:N](…#Lm)` link in these two documents — the instrument that found the five — now reports one difference, `QODER-CONNECTION.md:317` — `:305` where the audit first ran, plus the twelve
lines this slice's gap-5 append inserted above it, where a single link names two coordinates (`authorization.py:194 and :207`) and a fragment can carry only one; it points at the first, which is what the sentence leans on. The 64th row is this slice's `cost.read`
(`ai_action_cost_tools.py:407`), whose tool enters `main` with the branch, so the sweep ran both ways and
both readings are recorded. At 10:07 UTC it printed `REF=HEAD` → `checked 64 drift 0 [] from working tree []`
at exit 0 and `REF=origin/main` → `checked 64 drift 1 ['cost.read'] from working tree
['ai_action_cost_tools.py']` at exit 1. On the head this record lands from it prints `checked 64 drift 0 []
from working tree []` at exit 0 and `checked 64 drift 0 [] from working tree ['ai_action_cost_tools.py']`
respectively: the second is the documented fallback rather than a claim that upstream carries the row —
`origin/main` has no `ai_action_cost_tools.py`, so the instrument reads that one row from the blob that lands
it, and the row's anchor was re-checked against that blob in between (`:407` is
`tool_name="cost.read",` in `git show HEAD:src/construction_pm/ai_action_cost_tools.py`). Drift stays
reachable: bumping this row's anchor to `#L409` in a copy of this document, the published command unchanged,
prints `checked 64 drift 1 ['cost.read'] from working tree []` and exits 1 — so `drift 0` is a verdict that
could have been red.
The prose coordinates outside the tables are not covered by that sweep, so they were checked separately:
**41** `file:line` pairs — every coordinate this slice's section, gap 12 and the two appends name, from
`ai_action_cost_tools.py:70` to `deployment/production_runtime.py:1975` — read against
`git show HEAD:src/construction_pm/<module>` printed `checked 41 new-prose coordinates against HEAD, misses 0`
at exit 0. That checker has two controls of its own, both because it failed before it worked: a planted
reorder of `cost_persistence.py:20` must register as a miss (`caught=True`), and an earlier version of the
prefix lookup returned the key instead of the value, so the two language-suite rows resolved under
`src/construction_pm/tests/` and were reported as beyond end-of-file. A coordinate audit that cannot see a
wrong coordinate is not evidence. The 65th and 66th rows are this slice's `risk.create`
(`ai_action_risk_tools.py:1881`) and `risk.update` (`:2046`), and they are the first pair in this table added
to a module that two of its rows already live in — `ai_action_risk_tools.py` carried the reads at 903 and
1524 and carries them at **906** and **1527** here, because the two builders this slice wrote sit below
them in the same file. So the sweep moves twice on one module, and it is the family's own test file that
moves with it: `tests/test_ai_action_risk_tools.py:223` is `:228`, and its two subset reads at `:930` and
`:1058` are `:939` and `:1067`. Three readings, each from the published command above rather than a private
copy. `REF=HEAD` prints `checked 66 drift 0 [] from working tree []` at exit 0 — every row satisfied out of
committed blobs, none needing the fallback. `REF=origin/main` prints `checked 66 drift 4
['risk.register_read', 'risk.identify', 'risk.create', 'risk.update'] from working tree []` at exit 1, and
the four it names are exactly the two rows this slice moved and the two it added, which is the honest
reading of a slice that has not landed. The floor in the same command is now `len(rows)<66`, so a table
that loses rows cannot pass by being short. Drift stays reachable on the new rows: moving the
`risk.create` row's link fragment from `#L1802` to `#L1810` in this document, the published command
unchanged, prints `checked 66 drift 1 ['risk.create'] from working tree []` and exits 1, and the file
came back byte-for-byte — digest `5a69522a4369` compared after the write-back — with `drift 0` on the
rerun. Where the plant lands matters: the first version of that control moved the row's *visible*
coordinate and left its `#L` fragment alone, and printed `drift 0` exactly as a sound table does,
because the instrument reads the fragment. That is the same defect the cost record names in prose links
re-pinned without their fragments, caught here by a control rather than by reading. The 67th row is this slice's `risk.delete` (`ai_action_risk_tools.py:2257`), and because it lands in the module two earlier rows are anchored in, the sweep moves on the family again: `risk.create` 1881 → **1923** and `risk.update` 2046 → **2088**, both shifted by the 42 lines the delete builder and its audit block put above them, while the two reads stay at 906 and 1527 because every insertion is below them. Two readings, from the published command below. `REF=HEAD` on the head this record lands from prints `checked 67 drift 0 [] from working tree []` at exit 0. `REF=origin/main` — which is `99b444993` here, two PRs past the squash this branch was cut from — prints `checked 67 drift 3 ['risk.create', 'risk.update', 'risk.delete'] from working tree []` at exit 1, naming exactly the two rows this slice moved and the one it added. The floor in the same command is now `len(rows)<67`. Drift stays reachable on the new row: moving that row's visible coordinate and its `#L` fragment together from `:2257`/`#L2257` to `:2265`/`#L2265` prints `checked 67 drift 1 ['risk.delete'] from working tree []` at exit 1, the document comes back byte-for-byte at digest `6641428485ad4ac1`, and the rerun reads `drift 0` again. The module's own digest, taken after the three-mutant control on the delete legs restored it, is `da1346901352bcf2`. The 68th and 69th rows are this slice's `decision.read`
(`ai_action_decision_tools.py:323`) and `decision.record` (`:453`), and they land in no module an earlier
row is anchored in: the pair is a new module, so the sweep reads both rows from the working tree and
names it there, and no Table D row and no other Table E row moves. Drift on the new rows is reachable
the same way as before: bending the `decision.read` coordinate and its `#L` fragment together prints
`drift 1 ['decision.read']` at exit 1, and the document returns byte-for-byte to its pre-mutant digest.
The instrument's own floor moved from 67 to 69 in the same commit that added the rows, so a table that
loses one cannot pass. After the code commit, `REF=HEAD` prints `checked 69 drift 0 [] from working tree
[]` — every row, including the two new ones, resolves out of the committed blob — and `REF=origin/main`
prints `checked 69 drift 0 [] from working tree ['ai_action_decision_tools.py']`, the landing-blob
fallback the cost record names: `origin/main` has no such module, so those two rows are read from the tree
that lands and the reading is labelled as such rather than claimed as upstream. No earlier row drifted
against either ref, because this slice grows no module a row is anchored in. What did move is prose:
**32** coordinates across the four delivery documents and six files (71 rewrite sites, because the same
pair is cited in more than one document), every one re-pinned by matching the cited line and the
two above it rather than by hunk arithmetic — `production_runtime.py` 1170→1172, 1458→1460, 1488→1490,
1518→1520, 1650→1659, 1697→1706, 1698→1707, 1721→1735, 1848→1862, 1850→1864, 1859→1873, 1872→1886,
1878→1892, 1885→1899, 1920→1934, 1944→1959, 1949→1964; `preview/runtime.py` 2264→2265, 2539→2540,
2626→2627, 2909→2920, 2916→2930; `mcp_server_cli.py` 309→322, 312→325, 330→344;
`ai_action_tool_registry.py` 697→702; `qoder_capability_registration.py` 186→194, 189→197, 230→238,
336→344, 346→354; and
`tests/test_ai_action_schedule_tools.py` 780→**782**, the one coordinate whose referent did not merely
move — this slice rewrote the assertion that lives there, from `== 66` to `== 68`, and pushed it two
lines down with the presence assertion that now names both ids. Every other pair was verified by
re-reading the new coordinate and comparing its three-line context to the base blob at the old one —
38 of 38 doc-scoped pairs identical on the first pass, 8 of 8 on the second, which covers the four
documents — so the referent moved and not the claim. The citation sweep over all four docs prints
`checked 377 bad 5`, the five being the blank-line citations the previous records already carried, with
the `CUBI_CITE_SHIFT=1` control at `bad 58`; 54 of this slice's own coordinates carry a text expectation
in the same instrument and all 54 read back what their prose says they name. One family of those coordinates deserves
the note the schedule slice made for the same shape: the three links that read `production_runtime.py:1910` here (`:1885`
before this slice) name `store=ai_action_store,` *inside* the deployed `build_ai_action_tools(` call, whose
opening line is `:1888` on the base blob and `:1913` here — re-pinned by content, which keeps them where the previous
record had them rather than silently promoting them to the call's first line. The 70th, 71st and 72nd
rows are this slice's `expense.create` (`ai_action_expense_tools.py:736`), `expense.update` (`:884`) and
`expense.delete` (`:1036`). They land in a module no earlier row is anchored in — the tables cited
`cost_api.py` and `cost_persistence.py`, never this one — so the sweep reads all three rows from the
working tree and names it there, and no Table D row and no other Table E row moves. Two readings, from
the published command: `REF=HEAD` prints `checked 72 drift 0 [] from working tree []` at exit 0, and
`REF=origin/main` prints `checked 72 drift 0 [] from working tree ['ai_action_expense_tools.py']` — the
landing-blob fallback, not a claim that upstream carries the module. The instrument's floor moved 69 → 72
with the rows, in the command this file publishes and in the copy that ran. Drift stays reachable on the
new rows:
bending the `expense.create` anchor in a copy of this document, the command unchanged, prints
`checked 72 drift 1 ['expense.create'] from working tree []` at exit 1. What moved is prose: the map this
slice measured against the pre-slice blob `ecc252fb1` holds 46 coordinates across six files and **31**
citation tokens in these four documents changed number under it — `mcp_server_cli.py` 199→200, 201→202,
215→216, 223→224, 228→229, 230→231, 234→235, 322→323, 325→326, 334→335, 344→345; `preview/runtime.py`
2265→2266, 2540→2541, 2627→2628, 2920→2921, 2930→2931; `qoder_capability_registration.py` 89→90,
194→207, 197→210, 238→251, 344→357, 354→367; `ai_action_tool_registry.py` 702→710, 708→716;
`production_runtime.py` 1172→1173, 1460→1461, 1490→1491, 1520→1521, 1659→1660, 1706→1707, 1707→1708,
1735→1736, 1862→1863, 1864→1865, 1873→1884, 1886→1897, 1892→1903, 1899→1910, 1902→1913, 1934→1945,
1937→1948, 1938→1949, 1959→1970, 1964→1975; and `tests/test_ai_action_schedule_tools.py` 782→**784**,
again the coordinate whose referent this slice rewrote rather than moved (`== 68` → `== 71`). Every pair
came from matching the old blob's line text against the tree and taking only a unique hit; a repeated
line was reported rather than guessed, which is why `qoder_capability_registration.py`'s shifts below
`:105` are 13-line jumps — the twelve lines this slice inserted there are its explanatory comment plus the
three ids — while its `:89` is a 1-line shift from the comment line the same block split.
`production_runtime.py` shifts by depth: the import at the top and the `expenses=ai_expense_dependencies,`
keyword are one line each, and the ten-line `ai_expense_dependencies` block at `:1872` sits above every
citation below it, so those move +11 — the deployed `build_ai_action_tools(` call and its `store=` keyword
are `:1913`/`:1910` from `:1902`/`:1899`, and `:1937`/`:1938` are `:1948`/`:1949`. `mcp_server_cli.py`
carries one inserted import line and an eight-line `expenses=` block below `:350`, so each coordinate
this file cites there moves +1. Fifteen coordinates in the *earlier* records turned out to be wrong
rather than moved — found by asking what line each citation now reads, which in every case was a comment
above the call the sentence names — and are corrected here: `compose_comparisons_service(` at
`production_runtime.py:1888` (four sites), `ai_cost_dependencies = CostReadDependencies(` at `:1867` with
its `cost_api=` at `:1868` and the `cost=` keyword at `:1979` (three sites), `build_risk_dependencies(` at
`:1711` with its `risks=` keyword at `:1948`, the deployed `build_ai_action_tools(` at `:1913`,
`workspace_read_service = WorkspaceControlRoomReadService(` at `:1495` passed at `:1986`, and the preview's
own `cost=CostReadDependencies(` at `preview/runtime.py:2940` (three sites), which three records cited at
`:2921` — a line inside the comment block above the decision mount at `:2925`, nineteen lines above the cost
mount. The citation sweep over all four documents now prints `checked 400 bad 5` — five blank-line hits, all
of them in the roadmap, being the superseded history coordinates its own data-date and cost-api re-pin lists
carry (the
live lines there are `289` and `521`) —
with the `CUBI_CITE_SHIFT=1` control at `bad 61`, and **94** coordinates carry a text expectation in the
same instrument with `mismatch 0`, so every one of them reads back what its prose says it names. The
handshake-only boot ran the same two instruments afterwards over its own re-pin: **23** file citations
found by matching the old blob's line text against the moved file (a number is applied only on a unique
hit), **12** bare `:NNN` continuations that inherit the shift from the file named earlier in the same
sentence, and **2** `deployment/migrations.py` rows that moved with #2753's +35 rather than with this
unit — 37 tokens in all. The sweep now prints `checked 404 bad 5` with the control at `bad 61` and
**112** text expectations at `mismatch 0`; the same five blank-line hits are the roadmap's superseded
history rows named above, not new ones. The 73rd through 79th rows are this slice's seven `issue.*` ids
(`ai_action_issue_tools.py`, lines 653, 731, 818, 933, 1073, 1206 and 1329 — each one printed by matching the
`tool_name=` line in the module rather than by adding a constant to the builder's length), and the module is
new: `git cat-file -e origin/main:src/construction_pm/ai_action_issue_tools.py` fails there, and on this
branch's own tip `81935d64d` too, so both sweeps below read exactly one module from the working tree and name
it — the landing-blob fallback the cost record labels, not a claim about upstream. No Table D or Table E row
moved, and that was measured rather than assumed: running the same instrument with an unresolvable `REF` puts
all **31** anchor modules through the working-tree fallback and still prints `checked 79 drift 0`, which is
what says this slice's uncommitted edits to `preview/runtime.py`, `production_runtime.py`, `mcp_server_cli.py`,
`ai_action_tool_registry.py` and `qoder_capability_registration.py` shifted no anchor out from under a row. Two
readings on the shipped file. `REF=origin/main` — `5f254473c`, which has moved past the `99b444993` the expense
record pinned — prints `checked 79 drift 0 [] from working tree ['ai_action_issue_tools.py']`, so upstream
drift took no row either. The planted control bends `issue.list`'s visible coordinate and its `#L` fragment
together from `:653`/`#L653` to `:661`/`#L661` in a copy written outside the repository: that copy prints
`checked 79 drift 1 ['issue.list']` and the file itself reads `drift 0` on the same run, so the seven rows are
reachable by the instrument instead of merely passing it. The floor in the published command moved from 72 to
79 with them, and a second control shows the floor is what catches a disappearance rather than the anchor test:
deleting the `issue.list` row from a copy written outside the repository leaves `drift 0` but prints
`checked 78` and exits 1, while the shipped file prints `checked 79` and exits 0. What moved in prose is three
coordinates that name the connector's `build_ai_action_tools(` call, in this file and in
`QODER-CONNECTION.md`: five sites here and one there said `mcp_server_cli.py:411`, and two more there said
`:340` for the same call. Neither was this slice — `origin/main` `5f254473c` carries the call at `:424`, so 411
had already drifted past it by an earlier merge, and the anchor sweep cannot see that because it reads only
Table D and Table E rows — and this slice's own insertions then put it at `:452`. All eight are re-pinned to
`:452`, the one `#L411` fragment moving with its visible coordinate rather than after it, and the referent was
read at the new number (`tools = build_ai_action_tools(`) instead of computed by hunk arithmetic. Two further
coordinates in the same `QODER-CONNECTION.md` paragraph were re-pinned the same way: the connector's
`EnterpriseWorkbenchStore` bag `:319-323` → `:335-341` and the `CostAPI` its neighbour builds `:364` →
`:314-316`, each verified by printing the line. The keyword count the same paragraph quotes as 16 is **17** on
this tree, read off the AST. The 80th and 81st rows are this slice's `schedule.job_status`
(`ai_action_schedule_tools.py:1218`) and `schedule.job_result` (`:1364`), each read off the module's own
`tool_name=` line rather than by lengthening a list, and each spelled as a literal at its declaration site for
exactly that reason: a constant there satisfies the code and defeats both this sweep and the matrix's
deployed-only exemption, which demands a greppable `tool_name="<id>"` under the package, and
`tests/test_ai_action_schedule_job_read_tools.py:307-309` is what pins literal and constant to the same string
so grep-ability is not bought with a divergence. Two readings of the published command, and each names a
different pair. `REF=origin/main` prints `checked 81 drift 2 ['schedule.job_result', 'schedule.job_status']
from working tree ['ai_action_issue_tools.py']` at exit 1: the schedule module *is* on `main` — since the
compare and calculate slices — so the landing-blob fallback the cost and issue records describe never fires
for these two rows, and `main`'s copy of it is 850 lines, so both coordinates sit past its end rather than at
a wrong line. The instrument cannot tell those apart and reports drift either way, which is why the pre-merge
leg is `REF=HEAD`: that leg prints `checked 81 drift 2 ['decision.read', 'decision.record'] from working tree
[]` at exit 1, with both new rows satisfied out of a committed blob and no fallback. The two rows it names are
not this slice's. They are the pair an unrelated merge moved — `a32c03d42` (#2863, whose tip `cd1cf7edc` is
what `origin/main` names now) put two comment lines above `decision.read`'s builder in a module this branch
never edits, taking `decision.read` 323 → **325** and `decision.record` 453 → **455** there — and both rows are
re-pinned to those numbers, because this cell's own rule is that an anchor is verified against the blob on
`main` and that is also what a merge keeps. Before the re-pin the same command against `origin/main` printed
`checked 79 drift 2 ['decision.read', 'decision.record']` — 79 because the two job rows were not in the table
yet — and after it those two rows read clean there and surface here instead, so each leg fails on exactly the
rows the other tree does not carry rather than on a guess. Prose coordinates are the other half of that split
and stay HEAD-based: `:323` and `:453` still appear in prose below, and in `CAPABILITY-AUDIT-MATRIX.md:226`,
whose cites leg resolves against the working tree where both numbers name the declaration. The floor in the
published command moved from 79 to 81 with the two rows. Two controls, each on a copy written outside the
repository, each judged as a *set difference* against the shipped run on the same REF because no REF reads
`drift 0` while a slice is unmerged: bending the new row's visible coordinate and its `#L` fragment together
from `:1218`/`#L1218` to `:1226`/`#L1226` prints `checked 81 drift 3 ['decision.read', 'decision.record',
'schedule.job_status']` at exit 1 — the bent row added to the branch's own two, which is what the set
difference buys over a bare "drift" — and deleting the `schedule.job_result` row leaves the drift list exactly
as the shipped file has it while printing `checked 80` and exiting 1, so the floor is what catches a
disappearance. The shipped document read `drift 2` on both legs before and after, and a run re-taken after the
rows and prose above had settled printed those same four readings at digest `ae7921d23351711c` over 1820 lines.
A digest of this file cannot be pinned by this file — the edit that names it moves it, which is why the earlier
`d637332ad231a40d` over 1807 names one run rather than the document — so what the no-residue check actually
carries is that the four readings hold across a run, not the number it printed. Prose coordinates are the other
half of the split, and this
slice's own leg found three groups of them stale: `qoder_capability_registration.py`'s `def _make_executor` is
`:364` on that slice's head and its `AIActionProposal(` construction `:392`, not the `:318`/`:367` gap 8 carried — the
`def` has moved 322 → 330 → 343 → 356 → 364 across the risk, decision, expense, issue and job-read slices,
each adding rows to a table above it, with the construction twenty-eight lines behind it at every step. Two more
tables landed since, so on the tree this file describes today the same pair is `:402` and `:441`, printed from
the file rather than carried forward — which is also what gap 8 now cites. That record
also supersedes the "`:308` on the landing tree" that the record above this one printed; the deployed
control-room service is built at `deployment/production_runtime.py:1501` and handed to the builder at `:2006`,
with that single call at `:1924` rather than `:1884`, and `:2003` is the comment above the keyword, not the
keyword; the preview's two control-room services are `preview/runtime.py:2156` and `:2170`, not `:2135` and
`:2149`. Each was confirmed by printing the line it names. Two candidates were nothing rather than drift:
`tests/test_ai_action_risk_tools.py:1058` is a blank line because that "`:1058` are … `:1067`" is a
from-then-to-now pair inside a dated record, and `QODER-CONNECTION.md#L132` names a heading in another document
— the census resolves it as a file and a line without reading it as a tool declaration, which is the reason it
exists. That census now ships at `tools/registry_citation_census.py`. It lived only under `D:/Temp` when the
sentence above this one first printed its figures, and an instrument nobody else can run is the same defect it
is meant to catch. Its reading was `checked 133 link coordinates, 12 links without one, 0 text/fragment
disagreements, 106 bare continuations, bad 0` when that slice landed, and on the tree this file describes
today it is `checked 138 link coordinates, 15 links without one, 0 text/fragment disagreements, 112 bare
continuations, bad 0`. Those fifteen carry no coordinate by design — seven test modules across eight links,
four source modules cited by file alone (`ai_action_output_schemas.py`, `ai_action_tool_registry.py`,
`preview/runtime.py`, `qoder_hosted_approval.py`) and two documents across three links — each checked for
existence and nothing more. The four
planted mutants, each a copy written outside the repository, each caught by the leg meant to catch it:
`#L99999` prints `bad 2` — `the file has 1456 lines` and a text/fragment disagreement, because bending only the
fragment desynchronises the pair; a coordinate moved onto a blank line prints `bad 1` naming `blank line`;
renaming the module prints `bad 1` with `not in this checkout`, so a deleted file is drift rather than silence;
and bending the visible `:1218` to `:1226` while the fragment stays prints `bad 1` with
`TEXT [ai_action_schedule_tools.py:1226] — visible :1226 against fragment #L1218`. The two continuation misses
today's exit prints beside that line are informational by design. One is the `:2170` above: prose splits on the dot
inside `runtime.py`, so the bare `:NNN` inherits `workspace_read_provider.py` rather than the file it names. The
other is the `:364` a dozen lines above, which is a coordinate on that slice's head on purpose — the sentence
prints today's pair (`:402`, `:441`) right next to it, so a reader who checks the old one finds a named reason
rather than a silent drift. |

| Derivation | Contracts read from the built registry (`build_ai_action_tools` → `register_tools_as_capabilities` → `CapabilityRegistry.snapshot()`), not from this file. The connector's registrations were re-measured by calling `mcp_server_cli.main()` in-process with the loop replaced by a stub that resolves the bundle the way `MCPServer._resolve_connector` does (its stderr line prints the same number): 54 across the progress pair, which composes neither service and publishes neither id, and **55** since `cost.read` (2026-12-22), because that read mounts over the `CostAPI` this connector already composes for the risk tools, and **57** since `risk.create` and `risk.update` the same day, because the one `build_risk_tools` call those two reads already come from now answers four ids where it answered two, and **58** since `risk.delete` the next day, when the same call answered five. It boots **60** since the
decision pair the same day, and that number needed its own mount: the connector composes its dependency
bag beside its risk register at `mcp_server_cli.py:304-323` and passes it at the call on `:400`, so the
first pass — registry, permission map, production, preview — left this leg answering 58 with neither id
present. Its keyword list grows to 16 for the same reason — 15 with the decision pair, and the expense
trio's `expenses=` bag is the sixteenth, mounted at `:353` over the `connector_cost_api` the read half
wraps at `:345` rather than a second cost service, which is why those three writes took this leg from 60
to **63** in one pass. The seven `issue.*` ids took it from 63 to **70** on 2026-12-26, and that needed its
own register rather than a keyword: the connector composes a `P6IssueAPI` at `mcp_server_cli.py:439-446` over
the `conn` and the `transaction_manager` it already holds — `SQLiteP6IssueRepository(conn)` for the rows,
`SQLiteTrackingLayoutStore(conn)` and `UserDirectoryStore(conn)` for the reference checks, the same three
dictionaries the preview hands the class so an accepted payload cannot differ between the surfaces — and gives
that object to `build_issue_dependencies` at `:447-450`, which is passed as `issues=` at `:491`. The keyword
list on the `build_ai_action_tools(` call at `:452` is therefore **17** long, measured off the AST rather than
counted by hand, and it is the one surface with no holder: the stdio connector builds its register in front of
the call and serves no HTTP routes for it to drift from, which is the asymmetry
`tests/architecture/test_production_runtime_issue_wiring.py` pins for each of the three legs. `tests/test_mcp_server_lazy_composition.py`
boots this connector through `mcp_server_cli.main()` and pins 70 with all seven ids named, so the figure cannot
quietly fall back to 63. The durable run's two reads moved neither leg, and that was booted rather than argued:
on 2026-12-27 the same one-liner prints **70** with no `schedule.` id present at all, and its preview twin
prints **78** whose only schedule ids are `schedule.compare`, `schedule.critical_path` and
`schedule.health_summary` — neither job read — because both ride the `schedule_calculate=` keyword the deployed
call at `deployment/production_runtime.py:1924` passes and those two calls do not. The AST probe below prints
production **42**, preview **42**, connector **17** keywords, none of them added by this slice, which is the
whole reason the deployed figure goes 100 → **102**: `build_ai_action_tools` answers **45** keyword-only
parameters, read off `inspect.signature` the same day, and the gate at `ai_action_tool_registry.py:822` opens
three ids on it where it opened one. The deployed count stays arithmetic rather than a boot, since no Postgres
DSN exists on this host. The preview and deployed sets are derived from the dependencies each composition passes to `build_ai_action_tools`, which is what decides them. Re-run the commands at the end before quoting any row. |

Every row below is a **registered** contract, not a design intention. Two further tool specs
(`form_submission_write`, `form_workflow`) exist in the same module and are registered as well;
they are outside the Part I mission list and are excluded from Tables A-C deliberately, not
accidentally. Table A′ lists the four Form Builder capabilities that the mission's own capability
list asks for and the 20 IDs did not cover.

Five further contracts — `qoder.agent.session.start`, `qoder.agent.turn.send`,
`qoder.agent.reply.read`, `qoder.agent.connection.reconnect`, `qoder.agent.connection.disconnect`
— are registered **only** when `CUBI_QODER_API_KEY` is present, and only for `supported_hosts =
("internal",)`, so Qoder never discovers them. They belong to Direction B and are documented with
their status in
[QODER-CONNECTION.md §2.2](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/docs/integrations/qoder-plugin/QODER-CONNECTION.md#L132),
not here.

## Table A — identity, routing, exposure

| Tool ID | Capability ID | Source Path | API/Service (`FormBuilderAPI`) | Permission | Gateway Registration | MCP Exposure |
|---|---|---|---|---|---|---|
| FORM-01 | `form_create` | [ai_action_form_tools.py:529](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L529) | `assistant_draft`, `create_template` | `form.create` | `v1.0`, scope `tenant/project`, hosts `qoder,internal`, binding `ai_action_runtime.propose:form_create` | `tools/list`¹ + `tools/call`² |
| FORM-02 | `form_read` | [...:559](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L559) | `get_template` | `form.read` | `v1.0`, `tenant/project`, `qoder,internal`, `ai_action_runtime.read:form_read` | `tools/list`¹ + `tools/call`² |
| FORM-03 | `form_update` | [...:584](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L584) | `save_template` | `form.design` | `v1.0`, `tenant/project`, `qoder,internal`, `ai_action_runtime.propose:form_update` | `tools/list`¹ + `tools/call`² |
| FORM-04 | `form_validate` | [...:647](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L647) | `validate`, `get_template` | `form.read` | `v1.0`, `tenant/project`, `qoder,internal`, `ai_action_runtime.read:form_validate` | `tools/list`¹ + `tools/call`² |
| FORM-05 | `form_preview` | [...:695](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L695) | `inspect_submission` | `form.read` | `v1.0`, `tenant/project`, `qoder,internal`, `ai_action_runtime.read:form_preview` | `tools/list`¹ + `tools/call`² |
| FORM-06 | `form_clone` | [...:728](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L728) | `copy_template` | `form.create` | `v1.0`, `tenant/project`, `qoder,internal`, `ai_action_runtime.propose:form_clone` | `tools/list`¹ + `tools/call`² |
| FORM-07 | `form_compare_versions` | [...:770](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L770) | `diff_versions` | `form.read` | `v1.0`, `tenant/project`, `qoder,internal`, `ai_action_runtime.read:form_compare_versions` | `tools/list`¹ + `tools/call`² |
| FORM-08 | `form_publish` | [...:952](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L952) | `publish_template` | `form.publish` | `v1.0`, `tenant/project`, `qoder,internal`, `ai_action_runtime.propose:form_publish` | `tools/list`¹ + `tools/call`² |
| FORM-09 | `form_list` | [...:980](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L980) | `list_templates` | `form.read` | `v1.0`, `tenant/project`, `qoder,internal`, `ai_action_runtime.read:form_list` | `tools/list`¹ + `tools/call`² |
| FORM-10 | `form_library_search` | [...:1067](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L1067) | `list_templates` | `form.read` | `v1.0`, `tenant/project`, `qoder,internal`, `ai_action_runtime.read:form_library_search` | `tools/list`¹ + `tools/call`² |
| FORM-W1 | `form_submission_write` | [...:1784](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L1784) | `create_submission`, `save_submission` | `form.fill` | `v1.0`, `tenant/project`, `qoder,internal`, `ai_action_runtime.propose:form_submission_write` | `tools/list`¹ + `tools/call`² |
| FORM-W2 | `form_workflow` | [...:1854](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L1854) | `transition` | `form.review` | `v1.0`, `tenant/project`, `qoder,internal`, `ai_action_runtime.propose:form_workflow` | `tools/list`¹ + `tools/call`² |
| REPORT-01 | `form_submission_list` | [...:1153](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L1153) | `list_submissions` | `form.read` | `v1.0`, `tenant/project`, `qoder,internal`, `ai_action_runtime.read:form_submission_list` | `tools/list`¹ + `tools/call`² |
| REPORT-02 | `form_submission_read` | [...:1183](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L1183) | `get_submission` | `form.read` | `v1.0`, `tenant/project`, `qoder,internal`, `ai_action_runtime.read:form_submission_read` | `tools/list`¹ + `tools/call`² |
| REPORT-03 | `form_submission_search` | [...:1243](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L1243) | `list_submissions` | `form.read` | `v1.0`, `tenant/project`, `qoder,internal`, `ai_action_runtime.read:form_submission_search` | `tools/list`¹ + `tools/call`² |
| REPORT-04 | `form_submission_validate` | [...:1312](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L1312) | `get_submission`, `evaluate_submission` | `form.read` | `v1.0`, `tenant/project`, `qoder,internal`, `ai_action_runtime.read:form_submission_validate` | `tools/list`¹ + `tools/call`² |
| REPORT-05 | `form_report_summarize` | [...:1371](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L1371) | `overview`, `stats`, `list_submissions` | `form.read` | `v1.0`, `tenant/project`, `qoder,internal`, `ai_action_runtime.read:form_report_summarize` | `tools/list`¹ + `tools/call`² |
| REPORT-06 | `form_report_analyze` | [...:1394](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L1394) | `aggregate` | `form.read` | `v1.0`, `tenant/project`, `qoder,internal`, `ai_action_runtime.read:form_report_analyze` | `tools/list`¹ + `tools/call`² |
| REPORT-07 | `form_report_compare` | [...:1505](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L1505) | `aggregate` (twice, via `_aggregate_pair` at [...:1428](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L1428)) | `form.read` | `v1.0`, `tenant/project`, `qoder,internal`, `ai_action_runtime.read:form_report_compare` | `tools/list`¹ + `tools/call`² |
| REPORT-08 | `form_approval_status` | [...:1592](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L1592) | `get_submission`, `overview`, `list_submissions` | `form.read` | `v1.0`, `tenant/project`, `qoder,internal`, `ai_action_runtime.read:form_approval_status` | `tools/list`¹ + `tools/call`² |
| REPORT-09 | `form_report_export` | [...:1652](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L1652) | `export_submission`, `print_submission` | `form.export` | `v1.0`, `tenant/project`, `qoder,internal`, `ai_action_runtime.read:form_report_export` | `tools/list`¹ + `tools/call`² |
| REPORT-10 | `form_report_provenance` | [...:1727](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L1727) | `get_submission` | `form.read` | `v1.0`, `tenant/project`, `qoder,internal`, `ai_action_runtime.read:form_report_provenance` | `tools/list`¹ + `tools/call`² |

`FORM-W1` and `FORM-W2` were missing from this table until the contract-integrity unit: both are
`_ToolSpec` entries in the same module as the other 24 (`ai_action_form_tools.py:1784`, `:1854`, both
listed in that module's `__all__`-equivalent tuple at `:1910-1911`), both are registered by
`build_form_tools`, and both declare `action="write"` with `requires_human_approval=True`, so they
were shipped and undocumented rather than absent. Their permissions come from the same map the
gateway reads (`qoder_capability_registration.py:144` and `:148`), not from a name guess. Table B
carries the same two rows for the same reason.

`MCP Exposure` means the capability is reachable through the connector that Qoder launches
(`mcp_server_cli.main()` for stdio, `build_mcp_http_routes` for hosted Streamable HTTP). It is not
a guarantee that a given caller sees it: discovery and invocation are both filtered per call by the
Engineering authorizer against the caller's project grant.

## Table A′ — Form Builder capabilities the Part I IDs did not cover

The mission's §4 list asks for calculations/formulas, versioned forms and approval-workflow steps.
FORM-01..FORM-10 answer form design and release, and `form_workflow` moves a report through the
workflow, but nothing exposed the formula engine, the immutable version history, or the directory a
workflow step assigns to. These four close that gap by wrapping the `FormBuilderAPI` methods the web
designer already uses — no second evaluator, no second repository.

| Tool ID | Capability ID | Source Path | API/Service (`FormBuilderAPI`) | Permission | Gateway Registration | MCP Exposure |
|---|---|---|---|---|---|---|
| FORM-X1 | `form_test_formula` | [ai_action_form_tools.py:804](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L804) | `test_formula` | `form.read` | `v1.0`, `tenant/project`, `qoder,internal`, `ai_action_runtime.read:form_test_formula` | `tools/list`¹ + `tools/call`² |
| FORM-X2 | `form_list_versions` | [...:847](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L847) | `list_versions` | `form.read` | `v1.0`, `tenant/project`, `qoder,internal`, `ai_action_runtime.read:form_list_versions` | `tools/list`¹ + `tools/call`² |
| FORM-X3 | `form_get_version` | [...:873](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L873) | `get_version` | `form.read` | `v1.0`, `tenant/project`, `qoder,internal`, `ai_action_runtime.read:form_get_version` | `tools/list`¹ + `tools/call`² |
| FORM-X4 | `form_list_assignees` | [...:906](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L906) | `list_assignees` | `form.read` | `v1.0`, `tenant/project`, `qoder,internal`, `ai_action_runtime.read:form_list_assignees` | `tools/list`¹ + `tools/call`² |

Each one is read-only at the Gateway because the method it calls checks `Permission.FORM_READ`
itself and writes nothing: a formula trial leaves the draft revision unchanged, and a version read
returns the immutable snapshot rather than the live draft.

## Table B — behaviour contract

| Tool ID | Side Effect | Approval | Revision Required | Input Schema (properties / required) | Output Schema |
|---|---|---|---|---|---|
| FORM-01 | `write` | `human` | yes | `library`, `locale`, `prompt`, `template_id` / **`prompt`** | 35 keys: `action`, `category`, `chart_count`, `contract_version`, `created_at`, `created_by`, `decided_by`, `default_locale`, `draft_dirty`, `draft_origin`, `expires_at`, `field_count`, `formula_count`, `has_validation_errors`, `intent_digest`, `kind`, `library`, `next_step`, `payload`, `payload_keys`, `project_revision_id`, `proposal_id`, `record_revision`, `requested_by`, `requires_human_approval`, `schema_hash`, `status`, `table_count`, `tags`, `template_id`, `title`, `title_text`, `tool_name`, `updated_at`, `updated_by` — a write answers either its own keys or the pending envelope (14 keys, `proposal_id`, `intent_digest`, `expires_at` among them) |
| FORM-02 | `none` | none | no | `library`, `template_id` / **`template_id`** | 25 keys: `category`, `chart_count`, `contract_version`, `created_at`, `created_by`, `default_locale`, `draft_dirty`, `field_count`, `formula_count`, `has_validation_errors`, `kind`, `library`, `payload`, `published`, `published_version`, `record_revision`, `schema_hash`, `status`, `table_count`, `tags`, `template_id`, `title`, `title_text`, `updated_at`, `updated_by` |
| FORM-03 | `write` | `human` | yes | `expected_revision`, `library`, `template`, `template_id` / **`expected_revision`, `template`, `template_id`** | 37 keys: `action`, `category`, `chart_count`, `contract_version`, `created_at`, `created_by`, `decided_by`, `default_locale`, `draft_dirty`, `expires_at`, `field_count`, `formula_count`, `has_validation_errors`, `intent_digest`, `kind`, `library`, `next_step`, `payload`, `payload_keys`, `project_revision_id`, `proposal_id`, `published`, `published_version`, `record_revision`, `requested_by`, `requires_human_approval`, `schema_hash`, `status`, `table_count`, `tags`, `template_id`, `title`, `title_text`, `tool_name`, `updated_at`, `updated_by`, `valid` — a write answers either its own keys or the pending envelope (14 keys, `proposal_id`, `intent_digest`, `expires_at` among them) |
| FORM-04 | `none` | none | no | `for_publish`, `library`, `template`, `template_id` / — | 5 keys: `contract_version`, `issues`, `kind`, `valid`, `validated_subject` |
| FORM-05 | `none` | none | no | `period_start`, `period_end`, `report_date`, `tables`, `template_id`, `template_version`, `values` / **`template_id`** | 16 keys: `bindings`, `calculated`, `contract_version`, `engine_version`, `formula_metadata`, `kind`, `persisted`, `table_totals`, `tables`, `template`, `template_id`, `template_library`, `template_version`, `validation`, `value_types`, `values` |
| FORM-06 | `write` | `human` | yes | `new_template_id`, `publish`, `source_library`, `target_library`, `template_id`, `version` / **`target_library`, `template_id`** | 38 keys: `action`, `category`, `chart_count`, `contract_version`, `created_at`, `created_by`, `decided_by`, `default_locale`, `draft_dirty`, `expires_at`, `field_count`, `formula_count`, `has_validation_errors`, `intent_digest`, `kind`, `library`, `next_step`, `payload`, `payload_keys`, `project_revision_id`, `proposal_id`, `published`, `record_revision`, `requested_by`, `requires_human_approval`, `schema_hash`, `source_template_id`, `source_template_version`, `status`, `table_count`, `tags`, `template_id`, `title`, `title_text`, `tool_name`, `updated_at`, `updated_by`, `valid` — a write answers either its own keys or the pending envelope (14 keys, `proposal_id`, `intent_digest`, `expires_at` among them) |
| FORM-07 | `none` | none | no | `from_version`, `library`, `template_id`, `to_version` / **`from_version`, `template_id`, `to_version`** | 6 keys: `contract_version`, `diff`, `from_version`, `kind`, `template_id`, `to_version` |
| FORM-08 | `write` | `human` | yes | `change_reason`, `expected_revision`, `library`, `template_id` / **`expected_revision`, `template_id`** | 40 keys: `action`, `category`, `chart_count`, `contract_version`, `created_at`, `created_by`, `decided_by`, `default_locale`, `draft_dirty`, `expires_at`, `field_count`, `formula_count`, `has_validation_errors`, `intent_digest`, `issues`, `kind`, `library`, `next_step`, `payload`, `payload_keys`, `project_revision_id`, `proposal_id`, `publish_applied`, `published`, `published_version`, `record_revision`, `refusal`, `requested_by`, `requires_human_approval`, `schema_hash`, `status`, `table_count`, `tags`, `template_id`, `title`, `title_text`, `tool_name`, `updated_at`, `updated_by`, `valid` — a write answers either its own keys or the pending envelope (14 keys, `proposal_id`, `intent_digest`, `expires_at` among them) |
| FORM-09 | `none` | none | no | `category`, `library`, `status` / — | 5 keys: `categories`, `contract_version`, `kind`, `library`, `templates` |
| FORM-10 | `none` | none | no | `category`, `library`, `query`, `status` / **`query`** | 7 keys: `contract_version`, `kind`, `libraries_searched`, `project_id`, `query`, `result_count`, `templates` |
| FORM-W1 | `write` | `human` | yes | `assigned_to`, `expected_revision`, `mode`, `period_end`, `period_start`, `report_date`, `submission_id`, `tables`, `template_id`, `template_version`, `title`, `values` / **`mode`** | 34 keys: `action`, `assigned_to`, `author`, `bindings`, `calculated`, `contract_version`, `created_at`, `decided_by`, `editable`, `expires_at`, `intent_digest`, `kind`, `next_step`, `payload_keys`, `project_revision_id`, `proposal_id`, `record_revision`, `report_date`, `requested_by`, `requires_human_approval`, `revisions`, `status`, `submission_id`, `tables`, `template`, `template_id`, `template_library`, `template_version`, `title`, `tool_name`, `updated_at`, `validation`, `value_types`, `values` — a write answers either its own keys or the pending envelope (14 keys, `proposal_id`, `intent_digest`, `expires_at` among them) |
| FORM-W2 | `write` | `human` | yes | `action`, `expected_revision`, `on_behalf_of`, `reason`, `submission_id` / **`action`, `expected_revision`, `submission_id`** | 37 keys: `action`, `approvals`, `assigned_to`, `author`, `bindings`, `calculated`, `contract_version`, `created_at`, `decided_by`, `editable`, `expires_at`, `intent_digest`, `kind`, `next_step`, `payload_keys`, `project_revision_id`, `proposal_id`, `record_revision`, `report_date`, `requested_by`, `requires_human_approval`, `revisions`, `status`, `submission_id`, `submitted_at`, `tables`, `template`, `template_id`, `template_library`, `template_version`, `title`, `tool_name`, `transition_applied`, `updated_at`, `value_types`, `values`, `workflow` — a write answers either its own keys or the pending envelope (14 keys, `proposal_id`, `intent_digest`, `expires_at` among them) |
| REPORT-01 | `none` | none | no | `limit`, `status`, `template_id` / — | 4 keys: `contract_version`, `kind`, `project_id`, `submissions` |
| REPORT-02 | `none` | none | no | `submission_id` / **`submission_id`** | 25 keys: `approvals`, `assigned_to`, `author`, `bindings`, `calculated`, `contract_version`, `created_at`, `decided_at`, `editable`, `kind`, `record_revision`, `report_date`, `revisions`, `status`, `submission_id`, `submitted_at`, `tables`, `template`, `template_id`, `template_library`, `template_version`, `title`, `updated_at`, `value_types`, `values` |
| REPORT-03 | `none` | none | no | `from_date`, `query`, `status`, `template_id`, `to_date` / — | 10 keys: `contract_version`, `filters`, `indexed`, `kind`, `match_method`, `project_id`, `query`, `result_count`, `scanned`, `submissions` |
| REPORT-04 | `none` | none | no | `for_submit`, `submission_id` / **`submission_id`** | 14 keys: `bindings`, `blocking`, `calculated`, `contract_version`, `engine_version`, `formula_metadata`, `kind`, `submission_id`, `submission_status`, `table_totals`, `tables`, `validation`, `value_types`, `values` |
| REPORT-05 | `none` | none | no | `limit`, `status` / — | 7 keys: `contract_version`, `counts`, `engine_stats`, `interpretation_rule`, `kind`, `project_id`, `provenance` |
| REPORT-06 | `none` | none | no | `approved_only`, `period_start`, `period_end`, `template_id` / **`period_start`, `period_end`, `template_id`** | 8 keys: `contract_version`, `kind`, `period`, `project_id`, `provenance`, `source_template_id`, `value_types`, `values` |
| REPORT-07 | `none` | none | no | `approved_only`, `period_start_a`, `period_end_a`, `period_start_b`, `period_end_b`, `template_id` / **the four periods + `template_id`** | 12 keys: `aggregation_a`, `aggregation_b`, `approved_only`, `contract_version`, `delta`, `interpretation_rule`, `kind`, `period_a`, `period_b`, `project_id`, `provenance`, `source_template_id` |
| REPORT-08 | `none` | none | no | `limit`, `submission_id` / — | 11 keys: `approvals`, `awaiting_review`, `awaiting_review_count`, `contract_version`, `kind`, `pending_approval_count`, `project_id`, `record_revision`, `status`, `submission_id`, `template` |
| REPORT-09 | `none` | none | no | `format`, `locale`, `submission_id` / **`submission_id`** | 10 keys: `body_base64`, `byte_length`, `content_type`, `filename`, `format`, `http_status`, `pdf_note`, `requested_format`, `requested_pdf`, `status` |
| REPORT-10 | `none` | none | no | `submission_id` / **`submission_id`** | 11 keys: `approval_state`, `bindings`, `contract_version`, `field_provenance`, `form_version`, `kind`, `project_id`, `record_revision`, `reporting_period`, `revisions`, `submission_id` |
| FORM-X1 | `none` | none | no | `expression`, `formula_id`, `library`, `result_type`, `sample_values`, `template_id` / **`expression`, `formula_id`, `template_id`** | 8 keys: `calculated`, `contract_version`, `engine_version`, `errors`, `expression`, `formula_id`, `kind`, `valid` |
| FORM-X2 | `none` | none | no | `library`, `template_id` / **`template_id`** | 5 keys: `contract_version`, `kind`, `library`, `template_id`, `versions` |
| FORM-X3 | `none` | none | no | `library`, `template_id`, `version` / **`template_id`, `version`** | 10 keys: `change_reason`, `contract_version`, `kind`, `library`, `payload`, `published_at`, `published_by`, `schema_hash`, `template_id`, `version` |
| FORM-X4 | `none` | none | no | — / — (the project comes from the session) | 4 keys: `assignees`, `contract_version`, `kind`, `project_id` |

Six of the 26 contracts are writes (`form_create`, `form_update`, `form_clone`, `form_publish`,
`form_submission_write`, `form_workflow`) and carry `idempotent = false`, `approval_mode = human`,
`revision_required = true`; the 20 reads carry `idempotent = true`. No contract carries a literal
replay claim any more — `_tool_to_contract` derives the flag from the classified side effect and
`tools/assistant_contract_integrity.py:630-639` reports the split for all 105 ids, with
`tests/test_ai_action_idempotency_contract.py::test_no_capability_with_a_side_effect_advertises_idempotency`
failing if a write ever advertises otherwise. All 26 carry `version 1.0`; the four Table A′ contracts
are built by the same `_tool_to_contract` path and carry the same flags.

Every cell in the `Output Schema` column is the key list `ai_action_output_schemas.OUTPUT_SCHEMAS`
enforces for that id, produced by the runtime witness rather than written by hand, and
`tests/architecture/test_ai_action_output_schemas.py::TestTheRegistryDocStatesTheCatalog` reads this
table back and fails if a row drifts from the module, defers to a gap, or drops one of the 26. The
six write rows additionally list the keys of the pending envelope
(`qoder_hosted_approval.py:88`) that answers before a human has decided, because the
gateway validates that answer too; a read row never contains `proposal_id`.

## Table C — evidence and status

`Unit` = [tests/test_ai_action_form_tools.py](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/tests/test_ai_action_form_tools.py) (31 cases).
`Stdio` = [tests/test_mcp_server_composition.py](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/tests/test_mcp_server_composition.py) (19 cases).
`HTTP` = [tests/test_mcp_http_production_composition.py](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/tests/test_mcp_http_production_composition.py) (28 cases).
`Journal` = [tests/test_gateway_audit_sqlite.py](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/tests/test_gateway_audit_sqlite.py) (57 cases).

| Tool ID | Test IDs | Runtime Evidence | Status |
|---|---|---|---|
| FORM-01 | `test_workstream_a_exposes_every_mission_tool_id`, `test_write_tools_require_approval_and_read_tools_do_not`, `test_form_create_drafts_from_natural_language_and_persists`, `test_reader_role_is_denied_every_write` | `Stdio:test_a_pinned_revision_and_a_membership_run_the_write` → real draft row, journal `succeeded`, audit `invocation_started`+`invocation_succeeded`; `HTTP:test_a_write_tool_creates_a_draft_it_cannot_publish` → draft visible to a following `form_list`; `Stdio:test_a_denied_membership_leaves_the_write_unrun` → zero journal rows | WIRED_WRITE |
| FORM-02 | `test_form_read_returns_definition` | Registered in `Stdio:test_the_entry_point_registers_the_part_i_tools`; read-back through `get_template` in Unit | WIRED_READ |
| FORM-03 | `test_write_tools_require_approval_and_read_tools_do_not`, `test_form_update_writes_under_revision_lock` | Revision lock proven in Unit; write transport path proven by the FORM-01 evidence (same executor and journal) | WIRED_WRITE |
| FORM-04 | `test_form_validate_checks_stored_and_inline_structures` | Unit + registration | WIRED_READ |
| FORM-05 | `test_form_preview_computes_without_persisting` | Unit + registration; the "no persist" side of that test is the side-effect proof | WIRED_READ |
| FORM-06 | `test_write_tools_require_approval_and_read_tools_do_not`, `test_form_clone_produces_independent_template` | Unit + registration; write path shares the FORM-01 journal evidence | WIRED_WRITE |
| FORM-07 | `test_form_compare_versions_diffs_two_releases` | Unit + registration | WIRED_READ |
| FORM-08 | `test_write_tools_require_approval_and_read_tools_do_not`, `test_form_publish_releases_a_valid_draft`, `test_reader_role_is_denied_every_write` | Unit proves publish against the canonical API with `form.publish`; no connector-level publish has been executed, because the connector stops at draft | WIRED_WRITE |
| FORM-09 | `test_payload_cannot_smuggle_scope_claims`, `test_tools_never_read_project_scope_from_the_payload`, `test_form_list_and_library_search` | `HTTP:test_a_read_tool_answers_from_the_real_library` → `kind=form_template_list`, `contract_version=cubi-form-builder-api.v1`, audit pair, grant re-read per call; `HTTP:test_a_write_tool_creates_a_draft_it_cannot_publish` → read-back of the created draft | WIRED_READ |
| FORM-10 | `test_form_list_and_library_search` | Unit + registration | WIRED_READ |
| REPORT-01 | `test_report_01_and_02_read_real_submissions`, `test_reader_role_can_read_but_not_export` | Unit + registration | WIRED_READ |
| REPORT-02 | `test_report_01_and_02_read_real_submissions` | Unit + registration | WIRED_READ |
| REPORT-03 | `test_report_03_search_narrows_by_text_and_period` | Unit + registration | WIRED_READ |
| REPORT-04 | `test_report_04_revalidates_stored_values` | Unit + registration | WIRED_READ |
| REPORT-05 | `test_report_05_summarizes_reporting_state` | Unit + registration | WIRED_READ |
| REPORT-06 | `test_report_06_analyzes_with_provenance` | Unit + registration; provenance payload asserted inside the test | WIRED_READ |
| REPORT-07 | `test_report_07_compares_two_periods_without_zeroing_gaps` | Unit + registration; missing periods stay `None` (proven, not defaulted) | WIRED_READ |
| REPORT-08 | `test_report_08_lists_reports_awaiting_review` | Unit + registration | WIRED_READ |
| REPORT-09 | `test_report_09_exports_xlsx_and_print_document`, `test_reader_role_can_read_but_not_export` | Unit proves the `form.export` denial for a reader role; no connector-level export executed | WIRED_READ |
| REPORT-10 | `test_report_10_reports_data_origin_and_approval_state` | Unit + registration | WIRED_READ |
| FORM-X1 | `test_the_version_and_formula_capabilities_reach_the_registry`, `test_form_test_formula_evaluates_the_draft_with_sample_values`, `test_a_formula_naming_a_field_the_form_lacks_refuses_with_an_error` | Unit proves the shared Formula Core result (96.0 from `[workforce] * [hours_worked]`), the unchanged draft revision after a trial, and `FIELD_NOT_FOUND` instead of a number | WIRED_READ |
| FORM-X2 | `test_form_version_tools_read_releases_not_the_live_draft` | Unit + registration; both releases listed newest-first with their recorded `change_reason` | WIRED_READ |
| FORM-X3 | `test_form_version_tools_read_releases_not_the_live_draft` | Unit proves version 1 returns the pre-`extra_note` payload and version 9 raises `FORM_TEMPLATE_VERSION_NOT_FOUND` | WIRED_READ |
| FORM-X4 | `test_form_list_assignees_uses_the_session_project_as_its_only_scope` | Unit + registration; the directory provider records the `AuthorizationContext` it receives, proving the project came from the session and that a `project_id` in the payload is refused | WIRED_READ |

¹ Discovery of all 20 over the hosted transport is asserted in one case:
`HTTP:test_twenty_part_i_tools_are_discoverable_over_http`, which also pins that the unqualified
account sees an empty list until a project is selected, and that every advertised tool has an
object `inputSchema` and a description. Before `cubi/project_select`, discovery is empty.

² Per-tool invoke evidence, including persistence and audit, is in Table C. Only FORM-01, FORM-08,
FORM-03 and FORM-06 are write contracts; only FORM-01 and FORM-09 have been invoked end-to-end
through a connector in this commit.

## Table D — the schedule, calendar and report surface (outside the Part I list)

These contracts are what the **native assistant** discovers: derived from the composition that
`open_preview_runtime` actually hands `AIActionRuntime` with `CUBI_AI_ACTIONS_ENABLED=1`, not from
a factory list. Nine of them were unreachable before this commit — the legacy factories took a
`BackendScope` and an `AuthorizationContext` as keywords, so the runtime could not call them and
the Gateway could not classify them. They are now bridged once in
[ai_action_tool_registry.py](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_tool_registry.py)
and audited by
[test_ai_action_tool_contracts.py](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/tests/architecture/test_ai_action_tool_contracts.py).

The seven `report.*` rows are the §5 Report Intelligence surface: thin contracts over the one
`ReportAPI` instance each deployment already serves, composed into the preview assistant (24 → 31 tools),
the stdio connector (27 → 34 → 47 → 50 → 51 → 54 registered, see Table E) and the production runtime, each in exactly one place.

`Verb` is the action word the tool itself carries; `Side effect` is what the Gateway records for it.
They differ on purpose — `create`/`update`/`delete` are mutations, and treating the verb as the class
is what made a write look side-effect-free.

| Tool ID | Permission | Verb → side effect | Approval | Source module | Status |
|---|---|---|---|---|---|
| `activity.create` | `project.write` | `create` → `write` | human | [ai_action_activity_tools.py:372](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_activity_tools.py#L372) | WIRED_WRITE |
| `activity.update` | `project.write` | `update` → `write` | human | [...:621](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_activity_tools.py#L621) | WIRED_WRITE |
| `activity.delete` | `project.write` | `delete` → `destructive` | human | [...:864](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_activity_tools.py#L864) | WIRED_WRITE |
| `activity.calendar.assign` | `project.schedule` | `update` → `write` | human | [ai_action_calendar_tools.py:144](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_calendar_tools.py#L144) | WIRED_WRITE |
| `baseline.capture` | `project.write` | `create` → `write` | human | [ai_action_baseline_tools.py:187](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_baseline_tools.py#L187) | WIRED_WRITE |
| `baseline.variance` | `project.read` | `read` → `none` | none | [ai_action_read_tools.py:502](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_read_tools.py#L502) | WIRED_READ |
| `calendar.read` | `project.read` | `read` → `none` | none | [ai_action_calendar_working_days_tools.py:123](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_calendar_working_days_tools.py#L123) | WIRED_READ |
| `calendar.working_days.update` | `project.write` | `write` → `write` | human | [...:237](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_calendar_working_days_tools.py#L237) | WIRED_WRITE |
| `change.draft_request` | `project.write` | `create` → `write` | human | [ai_action_change_tools.py:170](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_change_tools.py#L170) | WIRED_WRITE |
| `change.history.read` | `project.read` | `read` → `none` | none | [ai_action_global_change_tools.py:272](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_global_change_tools.py#L272) | WIRED_READ |
| `evm.summary` | `project.read` | `read` → `none` | none | [ai_action_read_tools.py:238](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_read_tools.py#L238) | WIRED_READ |
| `field.log_event` | `project.write` | `create` → `write` | human | [ai_action_field_tools.py:163](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_field_tools.py#L163) | WIRED_WRITE |
| `global_change.preview` | `project.read` | `read` → `none` | none | [ai_action_global_change_tools.py:112](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_global_change_tools.py#L112) | WIRED_READ |
| `global_change.execute` | `project.write` | `write` → `write` | human | [...:180](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_global_change_tools.py#L180) | WIRED_WRITE |
| `issue.list` | `project.read` | `read` → `none` | none | [ai_action_issue_tools.py:653](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_issue_tools.py#L653) | WIRED_READ |
| `issue.read` | `project.read` | `read` → `none` | none | [ai_action_issue_tools.py:731](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_issue_tools.py#L731) | WIRED_READ |
| `issue.history` | `project.read` | `read` → `none` | none | [ai_action_issue_tools.py:818](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_issue_tools.py#L818) | WIRED_READ |
| `issue.create` | `project.write` | `create` → `write` | human | [ai_action_issue_tools.py:933](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_issue_tools.py#L933) | WIRED_WRITE |
| `issue.update` | `project.write` | `update` → `write` | human | [ai_action_issue_tools.py:1073](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_issue_tools.py#L1073) | WIRED_WRITE |
| `issue.comment` | `project.write` | `update` → `write` | human | [ai_action_issue_tools.py:1206](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_issue_tools.py#L1206) | WIRED_WRITE |
| `issue.delete` | `project.write` | `delete` → `destructive` | human | [ai_action_issue_tools.py:1329](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_issue_tools.py#L1329) | GATED_WRITE |
| `management.report` | `project.read` | `read` → `none` | none | [ai_action_management_report_tools.py:283](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_management_report_tools.py#L283) | WIRED_READ |
| `project.data_date.read` | `project.read` | `read` → `none` | none | [ai_action_data_date_tools.py:111](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_data_date_tools.py#L111) | WIRED_READ |
| `project.data_date.update` | `project.schedule` | `write` → `write` | human | [...:289](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_data_date_tools.py#L289) | WIRED_WRITE |
| `project.plan.create` | `project.write` | `create` → `write` | human | [ai_action_project_plan_tools.py:531](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_project_plan_tools.py#L531) | WIRED_WRITE |
| `report.catalogue` | `project.read` | `read` → `none` | none | [:221](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_report_intelligence_tools.py#L221) | WIRED_READ |
| `report.list_definitions` | `project.read` | `read` → `none` | none | [:240](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_report_intelligence_tools.py#L240) | WIRED_READ |
| `report.read_definition` | `project.read` | `read` → `none` | none | [:271](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_report_intelligence_tools.py#L271) | WIRED_READ |
| `report.run` | `project.read` | `execute` → `write` | human | [:314](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_report_intelligence_tools.py#L314) | WIRED_WRITE |
| `report.list_runs` | `project.read` | `read` → `none` | none | [:338](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_report_intelligence_tools.py#L338) | WIRED_READ |
| `report.read_run` | `project.read` | `read` → `none` | none | [:362](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_report_intelligence_tools.py#L362) | WIRED_READ |
| `report.export_run` | `project.read` | `read` → `none` | none | [:408](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_report_intelligence_tools.py#L408) | WIRED_READ |
| `relationship.create` | `project.write` | `create` → `write` | human | [ai_action_relationship_tools.py:249](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_relationship_tools.py#L249) | WIRED_WRITE |
| `relationship.update` | `project.write` | `update` → `write` | human | [...:509](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_relationship_tools.py#L509) | WIRED_WRITE |
| `relationship.delete` | `project.write` | `delete` → `destructive` | human | [...:656](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_relationship_tools.py#L656) | WIRED_WRITE |
| `resource.assignment.create` | `project.write` | `create` → `write` | human | [ai_action_resource_tools.py:254](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_resource_tools.py#L254) | WIRED_WRITE |
| `resource.capacity` | `project.read` | `read` → `none` | none | [ai_action_read_tools.py:727](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_read_tools.py#L727) | WIRED_READ |
| `resource.check_availability` | `project.write` | `read` → `none` | none | [ai_action_read_tools.py:1458](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_read_tools.py#L1458) | WIRED_READ |
| `resource.leveling` | `project.schedule` | `read` → `none` | none | [ai_action_read_tools.py:824](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_read_tools.py#L824) | WIRED_READ |
| `scenario.read_reflection` | `project.read` | `read` → `none` | none | [ai_action_scenario_read_tools.py:303](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_scenario_read_tools.py#L303) | WIRED_READ |
| `scenario.simulate_impact` | `project.write` | `create` → `write` | human | [ai_action_scenario_tools.py:872](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_scenario_tools.py#L872) | WIRED_WRITE |
| `schedule.critical_path` | `project.read` | `read` → `none` | none | [ai_action_read_tools.py:383](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_read_tools.py#L383) | WIRED_READ |
| `schedule.health_summary` | `project.read` | `read` → `none` | none | [ai_action_read_tools.py:1150](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_read_tools.py#L1150) | WIRED_READ |
| `wbs.tree` | `project.read` | `read` → `none` | none | [ai_action_read_tools.py:619](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_read_tools.py#L619) | WIRED_READ |

The seven `issue.*` rows are the §4 project-issue surface: contracts over the one
`P6IssueAPI` each deployment already mounts on `/api/projects/<id>/p6/issues*`
(`http/project_lifecycle_routes.py:9327-9438`), so the transition table, the append-only journal, the
revision counter and the reference checks against the resource master and the tracking-layout register
are the register's, and every refusal the tools report is the register's own code passed through
(`ISSUE_NOT_FOUND`, `ISSUE_REVISION_CONFLICT`, `ISSUE_STATUS_TRANSITION_INVALID`,
`ISSUE_RESOLUTION_NOTE_REQUIRED`, `ISSUE_RESOURCE_INACTIVE`, `TRACKING_LAYOUT_NOT_FOUND`). What the
family adds is only what an MCP answer needs and the register does not own: the API's `contract_version`
and the tool's own `ISSUE_WRITE_CONTRACT_VERSION`, an `expected_revision` that is mandatory on all four
mutations and bound to the proposal by `_checked_execution`, a read-back of the row after each write, and
one durable idempotency record per key (`ai_action_activity_tools.py:53-153`), whose fingerprint covers
tenant, project, project revision and payload — so re-using a key for a different request is refused with
`AI_ACTION_IDEMPOTENCY_KEY_REUSE` rather than silently run twice. The preview and the deployed runtime
hand the family an `IssueApiHolder` because they build the tools tuple before the register exists, and
`adopt()` refuses a second different authority; the stdio connector builds its register in front of its
tool call and therefore passes the object itself, over the same connection and transaction manager as its
expense writes. `issue.delete` is recorded GATED_WRITE rather than WIRED_WRITE on purpose: the destructive
leg is proven against a real SQLite register and its read-back proves the row unreadable afterwards, but no
destructive execution was ever authorised on a live project, so the gate that has been opened is the code's,
not a production one. Nothing in the family is LIVE_VERIFIED by this file's own threshold, and the hosted
wire still lists 94 tools (`cubi-gateway-hosted`) until the owner redeploys — these seven ids reach that
surface through `deployment/production_runtime.py:1918/1997/2297`, not through anything measured here.

Five rows came from this sweep's re-derivation rather than the original Table D list:
`change.draft_request`, `field.log_event`, `resource.check_availability`,
`scenario.simulate_impact` and `schedule.health_summary`, which the roadmap's P0 records delivered
after Table D was first written.
Their permissions are `CANONICAL_CAPABILITY_PERMISSIONS`, their verbs the `action` each definition
carries, their side effects `_SIDE_EFFECT_MAP[action]` in
[qoder_capability_registration.py:32](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/qoder_capability_registration.py#L32)
— the same three sources the Gateway reads, so the row cannot disagree with the contract. Two of the
five are worth naming: `resource.check_availability` is a read that the canonical map grants at
`project.write`, and `scenario.simulate_impact` is registered by the deployed composition too, over
the same scenario family the reflection dialogs mount on (#2933); a connector session still gets no
answer from it, because `GatewayPrincipal` carries no product session (gap 6).

`project.data_date.update` is mapped to `project.schedule`, not `project.write`, because it goes
through `P6ScheduleSnapshotPublicationAPI.save_settings`, whose own minimum is `project.schedule`;
`resource.leveling` and `activity.calendar.assign` follow the same rule. The permissions were taken
from the service each tool calls, so the Gateway grant and the service decision cannot drift.

### The report leg, measured over the connector transport

[tests/test_mcp_server_composition.py](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/tests/test_mcp_server_composition.py)
(`TestTheConnectorServesReportIntelligence`, 4 cases) boots the object graph `mcp_server_cli.main()`
composes, mints an OAuth bearer through the §9 PKCE flow, seeds two activities and one definition
through the repositories the report service reads, then speaks MCP to it. Nothing is stubbed and no
row is passed to a tool.

| Observation | Measured value |
|---|---|
| `tools/list` for a `write`-level member | 31 names of the 34 registered at that commit; `form_publish`, `form_update`, `form_workflow` are withheld by the authorizer. Re-measured on the same branch through the same authorizer and host filter: 44 of the 47 registrations are discoverable, and the withheld set is exactly those three design-time form ids. The connector's 47 registrations are re-measured at `feeb37d8f` (gap 6); the 44 is that earlier authorizer run and is not claimed as today's measurement |
| internal-only contracts | no `qoder.agent.*` name is discovered |
| `tools/list`, `tools/call` with no credential | `MCP_AUTHENTICATION_REQUIRED` |
| `cubi/project_select` on a project with no grant row | `MCP_PROJECT_NOT_AUTHORIZED` |
| `report.catalogue` | `contract_version = p6-report-api.v1`, 3 subjects |
| `report.list_definitions` | the one seeded definition, no invented entries |
| `report.run` | `row_count = 1`; the row is the stored `A-1` (`5 working-day`, `50.0`, `In Progress`); `parameter_sources = {status: explicit}`; `project_revision = 3` |
| `report.export_run` | xlsx and pdf whose decoded bytes equal the declared `byte_length` and `content_sha256`, start with `PK` and `%PDF-`, and carry `charts = UNSUPPORTED_IN_REPORT_PIPELINE` |
| `report.run` with an undeclared `project_id` | `GATEWAY_INPUT_INVALID`, and `project_report_run` still holds zero rows |
| membership deleted between two invokes | the next `report.run` answers `GATEWAY_PERMISSION_DENIED` |

The same handshake was also driven against `python -m construction_pm.mcp_server_cli` as a real child
process over pipes (newline JSON in, newline JSON out - the loop used to answer its replies in
`Content-Length` frames, which is what item 13 of `QODER-CONNECTION.md` changed): 31 discovered ids
including all seven
`report.*`, the same three refusal codes, and exports of 5132 xlsx bytes, 39900 pdf bytes and a 106-byte
csv whose first line is `Activity ID,Activity Name,Status,Duration,Percent Complete`. That child-process
run is reported here rather than committed as a test, because interpreter boot per call costs minutes on
this host; the in-process transport test is what the gates run.

## Table E — the capability families added after the report surface

These thirty-seven ids are what the Native Assistant roadmap delivered after §5 — the figure is the row
count of the table below, read off the rows: the sentence carried twenty-seven against twenty-six rows on
2026-12-22, when the table was the authority; the `cost.read` row added the same day brought the prose
to twenty-seven, the risk register's two writes took it to 29, the family's destructive member added
2026-12-23 took it to 30, the approval-decision pair added the same day took it to 32, the expense
trio mounted the same day over the register's own write seam took it to 35, and the durable run's two
reads added 2026-12-27 take it to **37** today.
The count is the sweep's
own: the instrument at the end of this file prints `checked 81`, which is these 37 rows plus the 44 of
Table D. That second figure is not the one this sentence used to carry: the seven `issue.*` rows were added
to Table D without this sentence following, so it said "the 37 of Table D" against 44 rows for one slice —
which is precisely the drift the sweep exists to make impossible for a *line*, and does not for a count.
The anchor sweep this file publishes checks each row's
*line*, so a prose count could drift under it unnoticed:
the Project Checker
read, the canonical risk register, the coaching surface, the procurement comparison, the team
coordination slice, the Work Products and Documents library family added 2026-12-20
(`document.search`, `document.read`, `document.version` — #2125 §4 and gap G-10), the central
audit history read added the same day (`audit.read` — #2125 §4), the knowledge corpus family
added the same day (`knowledge.search`, `knowledge.read`, `knowledge.ask` — the `knowledge.*` entry
of the roadmap's open-families list, which the `document.*` delivery record carries at
`AI_ASSISTANT_V1_CAPABILITY_ROADMAP.md:853`, and the CUBI-owned-knowledge rule of #2125's safety
section) and the Update Progress / Tracking read pair added 2026-12-21 (`progress.read`,
`tracking.read` — the `progress.read`/`tracking.read` entry of that same open list, carried at
`AI_ASSISTANT_V1_CAPABILITY_ROADMAP.md:853` and named as the next bounded, unblocked family at :988)
and the Activity Table read added the next day (`activity.read` — the `workspace.read`/
`activity.read`/`project.read` entry of that open list, carried at :854 and left open at :990 until
those rows closed it) and the Workspace control room read added the same day (`workspace.read` —
the first id of that same :854 triple, which the roadmap names as the next bounded read at its
`activity.read` record and leaves `project.read` open behind it, blocked on the absence of a
canonical project read service) and the Comparisons window read added the same day
(`schedule.compare` — the `schedule.calculate`/`schedule.compare` entry of that open list, whose
other half landed the next day, so the pair is now complete: the read composes on the preview, the
write on the deployed runtime, and neither reaches the connector. The write takes no worker token —
that token belongs to the worker that claims a queued run, not to the request that queues one, so the
assistant submits under the engineer's own session grant and the register's single-flight fingerprint
is what keeps the ask from becoming two calculations) and the cost roll-up read added the same day
(`cost.read` — the `cost.*` entry of that same open list, which the roadmap carries at
`AI_ASSISTANT_V1_CAPABILITY_ROADMAP.md:856`; this was its first id, and the three expense writes that
stayed open behind it are the last row group below) and the approval-decision pair added 2026-12-23
(`decision.read`, `decision.record` — the `decision.*` entry of that same open list, which closes the
composition half of it: the plane was served, migrated and role-gated before this slice, and only the
assistant's door to it was missing) and the expense write trio added the same day
(`expense.create`, `expense.update`, `expense.delete` — the half of that `cost.*` entry the read left
open, mounted on Help's own write path: G57535-02 pages 56-60 print it and the Expenses tab chapter prints
the remaining/at-completion equation on its "Page 24 of 79"). Every cell is
derived from the objects the stdio connector registers — permission
from `CANONICAL_CAPABILITY_PERMISSIONS`, verb from the tool definition, side effect and approval mode
from the `CapabilityContract` — not from a hand-kept list, which is what made the previous sweep
stale. Re-measured against the connector's own boot at `feeb37d8f`: all thirteen ids delivered then
were registered, each with `side_effect = none`, `approval_mode = none`, `idempotent = true` and
`supported_hosts = ("qoder", "internal")`, the three `document.*` ids plus `audit.read` were
measured the same way on 2026-12-20 (connector 51 registrations, preview 53), and the three
`knowledge.*` ids were measured the same way the same day (connector **54**, its stderr printing the
same number, preview **56** with all three ids present in `runtime.ai_tool_names`). The permission
column below is the canonical map's value for the same id. Rows are `WIRED_READ`: the contracts are composed
and executed in-process against real stores; the twenty ids that preceded the pair compose on the
deployed Postgres runtime too (gap 6), and `activity.read` joins them rather than following the
pair's split — the same `P6ActivityMasterAPI` object the activity write tools and the deployed
Activity Table surface use is what production hands `build_ai_action_tools`
([production_runtime.py:1521](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/deployment/production_runtime.py#L1521)),
so no store stands between the read and that backend. `schedule.compare` follows the pair's split rather
than `activity.read`: the deployed runtime calls the window's own
`compose_comparisons_service` (`deployment/production_runtime.py:1888`) and that helper answers `None`
for a Postgres Activity Master, because the run register is the scenario store on the master's own SQLite
connection — so neither `/api/projects/<id>/p6/comparisons` nor `schedule.compare` is mounted there, and
the assistant id is absent *with* the window rather than half-bound to a store that cannot answer it. The
pair is the first Table E family the engine splits:
`tracking.read` composes on Postgres, `progress.read` does not, because the family's run register is
a SQLite table (`update_progress_persistence.py`, and `compose_update_progress_service` returning
`None` for any non-SQLite `activities.connection`), and neither id reaches the connector, which
composes neither service — both measured in gap 6 rather than asserted here. No row claims the
deployed-browser evidence that would make it `LIVE_VERIFIED`.

Three of the thirteen persisted while declaring no side effect, and §2.D reclassified all three
instead of defending the label: `coaching.session_start` and `coaching.progress_record` append the
coach's own journal rows — the very rows `coaching.session_read` returns, so a second call changes
what a later read answers — and `compliance.run_checks` writes the cited report into
`project_checker_runs` / `project_checker_run_projects`, which migration step 63 created on this
engine so the deployment has a register to write into at all. Each id now declares `action="create"`,
which `_tool_to_contract` turns into `side_effect="write"`, `approval_mode="human"`,
`revision_required=True` and `idempotent=False`; the grant stays `project.read` because the registers
are scoped to the project the caller may already read, and what a host must now supply is the
approval, not a wider permission. `tests/test_ai_action_coaching_tools.py::test_the_coaching_domain_splits_on_whether_a_row_is_written`,
`::test_the_gateway_registers_the_journal_writes_as_writes` and
`tests/test_ai_action_compliance_tools.py::test_the_checker_run_is_a_write_because_it_records_a_row`
assert the split from the code rather than from the name. The write path is then gated and counted
end to end: `tests/test_ai_action_coaching_tools.py::test_a_coaching_write_is_gated_by_approval_and_records_one_row`
runs propose → approve → execute and asserts one journal row, and
`tests/test_ai_action_risk_tools.py::test_the_assistant_reads_the_real_register_and_identifies_from_it`
drives `/compliance.run_checks {}` through the same lifecycle on the composed preview surface. All
three are readable afterwards, and the checker's read-back is
verified on a live server by `tests/integration/test_postgres_project_checker_live.py`. One silent
hazard comes with the change: `UserConfiguredAIActionPermissionAdapter` matches a grant on
`operation == proposal.action`, so a grant written for `read` stops authorising these three ids
rather than denying them loudly — the journey fixtures in `tests/test_ai_action_risk_tools.py` now
derive the granted operation from the composed tool instead of hard-coding `read`. The three `document.*` tools
write nothing at all; `document.search` is the canonical library filter over `document_id` and
`title` (not full-text content search), `document.read` returns the stored record with its revision
and `document.version` lists the append-only content versions with their hashes. `audit.read` reads
the append-only `cubi_audit_event` register through `CentralAuditAPI.list_project` -- the same
history `GET /api/projects/{id}/audit` serves -- newest first, bounded by `limit` (default 50, max
200) and with a full page reported as `truncated`; it writes nothing and takes no invented filters.
The three `knowledge.*` ids are the same promise on the Help corpus: they are registered on the
`knowledge.read` grant rather than `project.read`, because the corpus is deployment-wide and a card
is not project state. `knowledge.search` is the canonical tiered ranking (`knowledge_card` published
only unless the caller may review unpublished central cards, `project_knowledge` and
`assistant_memory` after it) through the same `KnowledgeAPI` the `/api/knowledge*` routes serve, with
`limit` bounded and a full page reported as `truncated`; `knowledge.read` answers a named `card_id`
with its content, provenance and available locales, refusing a draft to a principal that cannot
review one; `knowledge.ask` answers from published cards with citations carrying each card's
`source_version`, and says so with `insufficient_knowledge` and a `next_step` when the corpus has no
answer. Only that gap path persists anything, and only the assistant's own journals: one
`assistant_memory` row recording the unanswered question and one `knowledge_audit` row, no project
row. The distinction holds here for a reason the coaching and compliance rows did not have:
`SqliteKnowledgeStore.save_memory` is an `INSERT ... ON CONFLICT(user_id, tenant_id, project_id,
memory_key) DO UPDATE` and the gap path always writes the fixed key `knowledge_gap.last_question`, so
repeating a question converges on the same single row instead of appending, which is what keeps
`idempotent = true` honest for an id that does touch a table. What that row changes is disclosed, not
hidden: `assistant_memory` is one of the three tiers `knowledge.search` ranks, so a recorded gap can
shape a later answer -- the tool description says so, and the row is per principal, never shared.
That is why this one id keeps `side_effect = "none"` while the three above do not: the append they
made was the answer a later read returned, whereas the gap row is the assistant remembering a
question, converging on replay, and reaching no project table. The instrument that caught the three
was re-run for this unit and reports `reads with a durable call in their chain: 0`, so the remaining
disclosed writes are these two rows and nothing else.
The refusal codes are measured, not invented: an unknown card passes the tool's own validation and
comes back as the API's `KNOWLEDGE_CARD_NOT_FOUND`, a `card_id` the tool cannot name is
`KNOWLEDGE_TOOL_CARD_ID_INVALID`, and a `locale` or `language` the publication registry does not
carry is `KNOWLEDGE_TOOL_LOCALE_INVALID` / `KNOWLEDGE_TOOL_LANGUAGE_INVALID`. That last rule is
narrower than the intent engine: `knowledge.*` accepts the nine locales the corpus registry publishes
(`fa, en, ar, de, fr, ru, zh-Hans, ja, ko`), so Spanish, Turkish and Hindi — which the engine does
detect, and which the engine will route to these ids in their own language — are refused as an
unsupported locale rather than answered in English. Reported, not papered over: adding a locale to
the corpus is a publication-registry decision.

| Tool ID | Permission | Verb → side effect | Approval | Source module | Status |
|---|---|---|---|---|---|
| `compliance.rule_set` | `project.read` | `read` → `none` | none | [ai_action_compliance_tools.py:332](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_compliance_tools.py#L332) | WIRED_READ |
| `compliance.run_checks` | `project.read` | `create` → `write` | human | [:484](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_compliance_tools.py#L484) | WIRED_WRITE |
| `risk.register_read` | `project.read` | `read` → `none` | none | [ai_action_risk_tools.py:906](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_risk_tools.py#L906) | WIRED_READ |
| `risk.identify` | `project.read` | `read` → `none` | none | [:1527](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_risk_tools.py#L1527) | WIRED_READ |
| `risk.create` | `project.write` | `create` → `write` | human | [ai_action_risk_tools.py:1923](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_risk_tools.py#L1923) | WIRED_WRITE |
| `risk.update` | `project.write` | `update` → `write` | human | [:2088](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_risk_tools.py#L2088) | WIRED_WRITE |
| `risk.delete` | `project.write` | `delete` → `destructive` | human | [:2257](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_risk_tools.py#L2257) | WIRED_WRITE |
| `coaching.session_start` | `project.read` | `create` → `write` | human | [ai_action_coaching_tools.py:619](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_coaching_tools.py#L619) | WIRED_WRITE |
| `coaching.progress_record` | `project.read` | `create` → `write` | human | [:856](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_coaching_tools.py#L856) | WIRED_WRITE |
| `coaching.session_read` | `project.read` | `read` → `none` | none | [:1039](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_coaching_tools.py#L1039) | WIRED_READ |
| `procurement.bid_read` | `project.read` | `read` → `none` | none | [ai_action_bid_tools.py:795](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_bid_tools.py#L795) | WIRED_READ |
| `procurement.bid_policy_read` | `project.read` | `read` → `none` | none | [:887](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_bid_tools.py#L887) | WIRED_READ |
| `procurement.bid_compare` | `project.read` | `read` → `none` | none | [:681](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_bid_tools.py#L681) | WIRED_READ |
| `team.task_read` | `project.read` | `read` → `none` | none | [ai_action_team_tools.py:623](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_team_tools.py#L623) | WIRED_READ |
| `team.briefing_prepare` | `project.read` | `read` → `none` | none | [:776](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_team_tools.py#L776) | WIRED_READ |
| `team.collaboration_roster` | `project.read` | `read` → `none` | none | [:892](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_team_tools.py#L892) | WIRED_READ |
| `document.search` | `project.read` | `read` → `none` | none | [ai_action_document_tools.py:386](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_document_tools.py#L386) | WIRED_READ |
| `document.read` | `project.read` | `read` → `none` | none | [:487](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_document_tools.py#L487) | WIRED_READ |
| `document.version` | `project.read` | `read` → `none` | none | [:587](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_document_tools.py#L587) | WIRED_READ |
| `audit.read` | `project.read` | `read` → `none` | none | [ai_action_audit_tools.py:278](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_audit_tools.py#L278) | WIRED_READ |
| `knowledge.search` | `knowledge.read` | `read` → `none` | none | [ai_action_knowledge_tools.py:377](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_knowledge_tools.py#L377) | WIRED_READ |
| `knowledge.read` | `knowledge.read` | `read` → `none` | none | [:455](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_knowledge_tools.py#L455) | WIRED_READ |
| `knowledge.ask` | `knowledge.read` | `read` → `none` | none | [:569](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_knowledge_tools.py#L569) | WIRED_READ |
| `progress.read` | `project.read` | `read` → `none` | none | [ai_action_progress_tools.py:490](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_progress_tools.py#L490) | WIRED_READ |
| `tracking.read` | `project.read` | `read` → `none` | none | [:649](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_progress_tools.py#L649) | WIRED_READ |
| `activity.read` | `project.read` | `read` → `none` | none | [ai_action_activity_tools.py:1444](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_activity_tools.py#L1444) | WIRED_READ |
| `workspace.read` | `project.read` | `read` → `none` | none | [ai_action_workspace_tools.py:744](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_workspace_tools.py#L744) | WIRED_READ |
| `schedule.compare` | `project.read` | `read` → `none` | none | [ai_action_schedule_tools.py:478](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_schedule_tools.py#L478) | WIRED_READ |
| `schedule.calculate` | `project.write` | `create` → `write` | human | [ai_action_schedule_tools.py:805](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_schedule_tools.py#L805) | WIRED_WRITE |
| `schedule.job_status` | `project.read` | `read` → `none` | none | [ai_action_schedule_tools.py:1218](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_schedule_tools.py#L1218) | WIRED_READ |
| `schedule.job_result` | `project.read` | `read` → `none` | none | [:1364](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_schedule_tools.py#L1364) | WIRED_READ |
| `cost.read` | `project.read` | `read` → `none` | none | [ai_action_cost_tools.py:407](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_cost_tools.py#L407) | WIRED_READ |
| `decision.read` | `project.read` | `read` → `none` | none | [ai_action_decision_tools.py:325](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_decision_tools.py#L325) | WIRED_READ |
| `decision.record` | `project.write` | `create` → `write` | human | [:455](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_decision_tools.py#L455) | WIRED_WRITE |
| `expense.create` | `project.write` | `create` → `write` | human | [ai_action_expense_tools.py:736](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_expense_tools.py#L736) | WIRED_WRITE |
| `expense.update` | `project.write` | `update` → `write` | human | [:884](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_expense_tools.py#L884) | WIRED_WRITE |
| `expense.delete` | `project.write` | `delete` → `destructive` | human | [:1036](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_expense_tools.py#L1036) | WIRED_WRITE |

`team.collaboration_roster` is listed with the other two because the roadmap row it implements
(`coordinate_team_tasks`) asks for the roster as part of the summary; it reads the project's own
membership rows through the single writer of that register and writes nothing. The coordination
slice publishes `writes: "none"` and marks every follow-up `not-executed` — assignment, notification
and meeting actions are not capabilities of this deployment, and a payload naming one is refused as
`TEAM_TASK_WRITE_FIELD_UNSUPPORTED` before the register is read.

The progress pair is the first Table E family whose *side-effect-free* claim has a write path next to
it, so it is measured rather than asserted: `progress.read` reaches exactly two service methods
(`UpdateProgressService.row` and `.list_runs`) and never an entry point that appends, and the suite
counts the calls through a wrapper rather than trusting the read; `tracking.read` only projects.
The assistant's service is composed by the dialog's own helper with `progress_api=None`, the
collaborator whose two write paths append a progress event — the route keeps its real one, so the
difference is assistant-only. A payload naming any write field is refused by name before either
store is opened, and `tests/test_ai_action_progress_tools.py` re-reads the project after two turns to
show the settings revision and every row count unchanged.

The pair also has to be *reachable*, which is language-engine work rather than tool work. Twenty
sentences — one per supported language for each surface, every one of them printed off the engine
before it was written down — now resolve to the two ids in
`tests/test_intelligence_language_engine.py`, and six bare-word requests do the same (`progress`,
`progress runs`, `tracking`, "what does the tracking table say", and the two Persian window names).
Before the slice those Persian words were `NO_MATCH` and `progress` answered
`schedule.health_summary`. Which annotation carries that is measured with three single-file mutants,
each restored byte-for-byte: deleting the two `_concept` entries turns **15** of those 30 ids red,
deleting the tracking hint *and* its `SEGMENT_CONCEPTS` fallback together turns **14** red (either one
alone turns none, which is why both are kept), and deleting the two `TOOL_HINTS` rows turns **3** red —
the Arabic and German progress sentences plus the signature assertion. The count a reader should
expect from a fourth mutant is in the comment above the hints, because "the lexicon makes it route" is
only true per path, and the family suite asserts the signature directly
(`test_the_pair_are_annotated_on_their_own_subject_words`).

One product defect came out of that routing evidence rather than into it. The first version of
`tracking.read` returned the live `TrackingRequest` inside its validated payload, and a resolved
command turns that payload into the JSON command text the deterministic parser reads — so a Persian
sentence about the tracking view ended in `TypeError: Object of type TrackingRequest is not JSON
serializable` instead of an answer. The validated payload is plain values now (`scale`, `group_by`,
`sort`, `direction`, `limit`) and `execute` rebuilds the canonical request through the same
`_tracking_request` helper that validated it, so no field is normalised one way when it is checked and
another when it is read. `test_a_validated_payload_is_the_plain_shape_the_assistant_publishes` round
trips the payload through `json` and executes the result; reverting the return shape to the live object
turns **12** ids red (the JSON test, all ten tracking languages, and the both-surfaces guard) while the
layout test stays green — the old code passed every behavioural assertion the family had, which is
exactly how the defect survived to the routing layer.

The Activity Table row is the first read of an existing window rather than a new projection, so it
answers through the surface's own service: `P6ActivityMasterAPI.list` for `activity_page` (filter,
sort, bounded `offset`/`limit`, `layout`) and `.get` for `activity_row` (a named `activity_id`, with
`found` and `not_found_reason` = `no_such_activity_or_hidden_by_limited_wbs_read` distinguishing an
absent row from a scoped one). It writes nothing, and the family suite proves the shape rather than
trusting it: `count` is the returned page, `matched_activity_count` the filtered set before the page,
`project_activity_count` every row the project holds, and `truncated` only when a further row exists.
Every refusal is the tool's own code and is asserted by name — `AI_ACTION_ACTIVITY_READ_{PAYLOAD,
LIMIT,OFFSET,SORT,DIRECTION,STATUS,STATUS_CODE,SEARCH,WBS_ID,ACTIVITY_ID,PROJECT_REVISION}_INVALID`,
`AI_ACTION_ACTIVITY_TOOL_SCOPE_MISMATCH`, and the storage/transaction guards — and a payload naming a
write field is refused as `AI_ACTION_ACTIVITY_READ_WRITE_FIELD_UNSUPPORTED` before the store is read.
`tests/test_ai_action_activity_read_tools.py` carries **59** ids, `tests/test_ai_action_wbs_read_tools.py`
**9**.

That slice also closed a real authorization defect on the neighbouring `wbs.tree` row, which is why
both suites grew together. The Gateway's own `_checked_scope` built its `AuthorizationContext` without
`account_type`, so a migrated Pro User carrying a stale `project_admin` role token was served the whole
WBS tree, while the same user through the web surface is refused: `application/authorization.py:473`
decides on the account type, not on the token. `build_wbs_tree_tool` and `build_activity_read_tool` now
take the `ProjectAccessService` and hydrate the grant (`grant_for` → `with_grant`) before either service
is asked, both runtimes pass it, and `test_a_migrated_pro_user_is_refused_where_the_role_token_alone_used
_to_decide` shows the refusal arriving as the runtime wrapper `AI_ACTION_EXECUTION_OUTCOME_UNCERTAIN`
whose `__cause__` is the `AuthorizationError` for `permission=project.read` — on the hydrated surface and
the bare one. The tree also says when no membership service reached it (`membership_grant_available`),
so a composition gap cannot read as a grant.

Reaching the new id is engine work again, and the numbers below are the measured ones. The activity-table
section of `tests/test_intelligence_language_engine.py` is **28** ids over ten languages plus the guards,
green on the merged tree, and five single-file mutants bound what each annotation is responsible for —
each restored byte-for-byte, `git status` clean afterwards:

| Mutant | Result on the 28 ids | What it proves |
|---|---|---|
| `activity_table` concept id renamed away | **8** red | the concept carries those eight sentences |
| `TOOL_HINTS` row for `activity.read` dropped | **9** red | the hint carries nine, and its joint mutant with the rename is also **9**, so the concept's eight sit inside that nine rather than adding to it |
| hint dropped **and** concept renamed | **9** red | removing both routes removes no more than the hint alone |
| the dropped Persian alias `لیست فعالیت‌ها` re-added | **1** red | the copula guard is load-bearing, not decorative |
| the multi-word enum guard loosened to word matching | **1** red | a bare preposition cannot claim the status `in progress` |

The one alias left out of `concepts.py` is that fourth row written down: the folded copula `چیست` is one
edit from the folded `لیست`, so the alias would publish a word that a plain "what is the critical path"
question nearly matches. The Persian status phrase (`در حال انجام`) is not bound yet either, and the
suite says so with `test_a_persian_status_phrase_is_not_bound_yet` instead of leaving the gap implied.

### The Workspace control room read

`workspace.read` answers the screen the other schedule reads are quoted against: the applied activity layout with its formula columns, one bounded page of that layout's rows, or one activity's whole workspace row with the early and late dates, float and critical flag the published snapshot calculates. It delegates to the same `WorkspaceControlRoomReadService.read` the window calls, so the revision token, the Limited-WBS narrowing and the `STALE_WORKSPACE_READ_SCOPE` conflict are the surface's own; the tool adds no calculation of its own and says so in its answer: `read_model_contract` and `canonical_wbs` report which contract the provider answered on (`ai_action_workspace_tools.py:661-663`), and `snapshot_published` with `calculated_row_count` report how many rows actually carry `activity.early_start` (`:666-667`) rather than assuming a published CPM pass. The thirteen register sections the read model leaves empty are reported as placeholders with `authoritative: False` rather than as findings, and the six procurement keys are authoritative only where a register is attached.

`tests/test_ai_action_workspace_tools.py` carries **50** ids and `tests/architecture/test_production_runtime_workspace_wiring.py` **5**; the engine section of `tests/test_intelligence_language_engine.py` carries **27** over ten languages plus the guards. Five single-file mutants bound what each annotation is responsible for, each restored byte-for-byte with `git status` clean afterwards:

| Mutant | Result | What it proves |
|---|---|---|
| `workspace_view` concept removed, `TOOL_HINTS` row kept | **25** red | the concept carries the routing, not the hint table |
| `TOOL_HINTS` row dropped, concept kept | **0** red | the hint is redundant here, because the tool's own name states its subject — unlike `activity.read`, where the hint alone carried nine |
| hint dropped **and** concept removed | **26** red | the pair removes no more than the concept alone plus the signature assertion |
| `_enum_option` restored to first-alphabetical-match | **5** red | "show the workspace" is a prefix of all three selector values; binding the first answered the column question instead of the page, and `sorted by duration` lost `duration_value` to `remaining_duration` |
| the implied-row rule removed | **4** red | naming one activity in the workspace states the row selector; without it the page default dropped the reference |

Two vocabulary rules came out of the measurements rather than from the design. The concept publishes a head word per language, not the phrase: the term index keys a multi-word spelling whole *and* by each of its words, so `فضای کاری` handed the part `كاري` — already `working_day`'s word — to this concept, and «با مدت ۵ روز کاری بساز» named a workspace it never mentioned. `test_the_workspace_alias_does_not_claim_the_persian_working_day` fails if the phrase is published again, and a sweep over the built index shows no published word of `workspace_view` claimed by any other concept. The second rule is on the tool description: `tool_signature` turns every description word into a concept claim, so disclaiming the field, quality, change and document registers by name made this read a candidate for progress, change-order and document questions, and «wie ist der fortschritt» went from one clear answer to AMBIGUOUS the moment the tool was registered. The description now says the registers are left empty without naming them, and `test_the_workspace_is_annotated_on_its_own_subject_words` asserts the four stolen concepts stay out of the signature.

### The Comparisons window read

`schedule.compare` answers the grid the browser's Comparisons window projects between a project and one of its reflections: the Added / Updated / Not in Reflection / Duplicate rows over the project, WBS, milestone, activity and relationship domains, plus the recorded runs that bank one observation of that grid and the one row a run stored. It takes four modes and no other knob — `current` looks without banking, `latest` reopens the most recent banked run, `history` lists the runs by their identity rather than their payloads, `run` reads one run's rows back — and every one of them is keyed by the reflection, so a request that names no reflection is answered with the one missing slot rather than a guessed side. The tool delegates to the same `ComparisonsService` the window's `/api/projects/<id>/p6/comparisons` routes are mounted on, and that is the unit's falsifiable claim: `compose_comparisons_service` in `http/production_composition.py:1022` is the only place in `src/` where `ComparisonsService(` is constructed, `tests/architecture/test_production_runtime_schedule_wiring.py` proves it by walking every module's AST, and the booted preview shows the identity directly (`runtime.comparisons_service is the object the id reads, runtime.comparisons_service._differences is runtime.scenario_differences`). Nothing in the tool recomputes a difference: `row_count_total` counts the rows the engine returned before `differences` carries at most `MAX_DIFFERENCE_ROWS` of them and `truncated` says which side of that line the answer sits on, `coverage` carries `compared_domains`, `incomparable` and `not_compared` so an empty list is never read as "nothing differs", and `provenance.captured_at` with `source_moved_after_reflection` pass the engine's own observation stamp through. The nine write-shaped words a caller might try — `record`, `save`, `persist`, `apply`, `merge`, `delete`, `update`, `edit`, `write` — are refused by name rather than quietly served the read, and the engine's refusal codes are translated rather than swallowed; `COMPARISONS_RUN_NOT_FOUND` is retryable only in `mode=latest`, where it honestly means "nothing has been banked yet", and the same code from `mode=run` names an id that will never exist.

`tests/test_ai_action_schedule_tools.py` carries **52** ids (**35** over the fakes and the booted preview, **17** over the shipped catalog), `tests/architecture/test_production_runtime_schedule_wiring.py` **10**, and the engine section of `tests/test_intelligence_language_engine.py` carries **33**, selected by:

```bash
PYTHONPATH=src py -3 -m pytest tests/test_intelligence_language_engine.py -k "schedule_difference or difference_answer or difference_request or history_word or unnumbered_run or group_by_knob or both_annotations or difference_concept or window_noun or comparison_alias or difference_read_leaves or difference_is_annotated" -q
```

Five mutants bound what each annotation is responsible for, run on this tree and restored byte-for-byte; the language figures are over the 33 ids above, with the 20-id registry fixture and the booted 62-id catalog named separately because the two answer differently when an annotation goes missing:

| Mutant | Result | What it proves |
|---|---|---|
| `TOOL_HINTS` row for `schedule.compare` dropped | 9 of 10 routing ids red on both catalogs (eight `AMBIGUOUS`, Russian `NO_MATCH` on the fixture) | the hint row carries routing here, unlike `workspace.read`, where the same mutant was 0 red because the tool's own name states its subject |
| `schedule_difference` concept removed from all three tables, five caches rebuilt | the same 9 ids red, but *answering another family*: fa/en/ar reach `schedule.health_summary` and fr/es/ru reach `activity.read` on the fixture, `tracking.read` on the booted catalog | the exact-phrase spellings are what separate this grid from the surfaces that share its window noun |
| hint dropped **and** concept removed | identical to the concept alone (9), and only then does `tool_signature` stop claiming `schedule_difference` | the two annotations overlap, so a single-component mutant prints a misleading count — `test_both_annotations_carry_the_difference_routing` runs all three and asserts the survivor (`hi`, whose phrase hit is exact and whose verb sits in the id segment) |
| the same concept mutant with **only** `_TERM_INDEX` patched | 9 ids red, `tool_signature` still carrying the concept | an incomplete mutant is a lying mutant: `_TERM_ENTRIES`, `_TERM_PARTS`, `_HAN_TERMS`, `_FUZZY_ALPHABET` and `_ALPHABET_BY_LANGUAGE` are derived from the concept table at import, and the committed test rebuilds them |
| the `schedule_compare` keyword removed from the preview call site (`preview/runtime.py:2931`) | **27** ids red across the three schedule suites, including `test_no_mapping_outlives_a_tool_the_product_composes` | the read is tested against the composition the product runs, so a wiring regression cannot pass the unit's own suites |

Two vocabulary rules came out of the measurements rather than the design, both recorded in
`intelligence/concepts.py`. The Persian alias `جدول مقایسه` and the English "comparison grid" were
published first and removed: a multi-word alias indexes its parts, so they handed the bare word
"comparison" to this concept, and with them present a bid question (`مقایسه پیشنهادهای خرید`) reached
`schedule.compare` and asked for a reflection id over the booted catalog. `test_the_dropped_persian_comparison_alias_does_not_claim_the_grid`
fails if either spelling returns, and `test_the_difference_concept_shares_no_phrase_with_another_concept`
names the seven generic words the concept does share (`schedule`, `tabla`, `tableau`, `tablosu`, `таблица`,
`तालिका`, `جدول`) so the next one is a decision. The second rule is the one gap 11 records: registering a
second read whose id segment is "compare" gives that verb to both, which the engine answers by asking.

### The durable recalculation run write

`schedule.calculate` is the write half of that pair, and the first Table E id whose answer is a queued job
rather than a read: the durable run the browser's recalculate control submits, reached from a sentence. It
takes one field — `snapshot_id` — because every other input the calculation needs is a fact the published
snapshot already carries (its calculation identity, activity and relationship counts, engine version, and
the tenant/project/revision scope the run is bound in), so a caller-supplied copy of any of them would be a
second authority over a schedule. The schema is `additionalProperties: False`
([ai_action_schedule_tools.py:822](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_schedule_tools.py#L822))
and the validator refuses the sixteen derived names explicitly — `_CALCULATE_REFUSED_FIELDS` at `:530`,
`AI_ACTION_SCHEDULE_CALCULATE_FIELD_NOT_AUTHORITY:<names>` at `:686`, an unrecognised key at `:689` — so
`{"snapshot_id": "S-1", "force": true}` cannot come back as a run that honoured the caller's `force`.

The authority it submits through is the unit's falsifiable claim, and it is the opposite of the read above:
`compose_scheduling_job_api` (`http/production_composition.py:1558`) is the only place in `src/` that
constructs a `SchedulingJobAPI` (`:1561` and `:1583`), and it is called from inside
`build_project_lifecycle_wsgi_app`, which hands the object it mounted on
`/api/v1/schedule/projects/<id>/jobs` back out through its `scheduling_job_api_sink` parameter (`:1709`,
called at `:1838`). The deployed runtime composes its assistant catalog *before* it composes that app, so
what travels to the builder is `SchedulingJobApiHolder`
([:590](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_schedule_tools.py#L590))
— empty at advertisement time, filled by the app a moment later, and refusing a second, different object
with `AI_ACTION_SCHEDULE_CALCULATE_SECOND_AUTHORITY` at `:607`. Rebuilding a job API on the catalog side
would have been the easier code and the worse product: the app's instance is built with the leveling
recorder and the cost-input resolver, so a second one is a *weaker* calculation authority than the
operator's click gets, and two runners over one register is exactly the failure the holder exists to make
impossible. An unfilled holder answers `AI_ACTION_SCHEDULE_CALCULATE_NOT_MOUNTED` (`:723`) instead of
queueing a run no worker will ever claim.

Queued is not finished, and the answer is shaped so a model cannot collapse the two. `status` reports what
the *call* achieved — `queued`, `deduplicated` or `refused` (`CALCULATE_OUTCOMES` at `:525`) — while
`job_state` reports which of the register's five states the row is in (`CALCULATE_JOB_STATES` at `:521`:
`QUEUED`, `LEASED`, `SUCCEEDED`, `FAILED`, `CANCELLED`); `read_back` carries the row the tool fetched after
submitting (`:791`), `recalculation_performed` is true only when that read-back says `SUCCEEDED` (`:797`),
and `writes_performed` is 0 for a deduplicated ask and 1 otherwise (`:773`). A lost read-back keeps
`writes_performed` at 1 and names the missing proof rather than rewriting a landed write as a refusal
(`:778-790`). Nothing in the tool runs the engine, takes a worker token (`worker_token_used: False`, `:657`),
cancels, or reads a result: `test_no_worker_cancel_or_result_path_is_reachable_from_the_tool` walks the
module's own surface for those paths. Twenty-three of the engine's codes are translated rather than passed
through, with `retryable` stated per code (`_CALCULATE_REFUSALS`, `:553-580`), because the difference a
caller needs is between `SCHEDULING_JOB_SUBMIT_CONTENTION` — another claim on the same fingerprint, which a
later ask can win — and `SCHEDULING_JOB_SNAPSHOT_NOT_FOUND`, which no later ask changes. The two shared
guards carry the family's own codes (`AI_ACTION_SCHEDULE_CALCULATE_SESSION_REQUIRED` at `:704`,
`..._SCOPE_MISMATCH` at `:713`), and a non-numeric session revision is refused before anything is submitted
(`:736-745`): the assistant's context holds `str(context.revision)`
(`http/project_lifecycle_routes.py:11131` on the assistant's turn door, `:11319` on the `/ai/actions/…/execute` door) while the register's single-flight fingerprint hashes the
revision as a number, so a string would quietly queue a run the operator's own click does not recognise as
the same calculation — a schedule calculated twice, reported as one.

`tests/test_ai_action_schedule_calculate_tools.py` carries **20** ids, the engine section of
`tests/test_intelligence_language_engine.py` **88** of its then-402, and
`tests/architecture/test_production_runtime_scheduling_job_wiring.py` **10** — nine of them there when this
section was written, the tenth being `test_the_reads_follow_the_run_the_route_queued_and_the_worker_calculated`,
which this family added — selected by:

```bash
PYTHONPATH=src CUBI_AI_ACTIONS_ENABLED=1 py -3 -m pytest tests/test_intelligence_language_engine.py -k "recalculation_request or second_spelling or calculate_answer_survives or both_annotations or run_concept or english_routes or question_about_a_calculation or run_vocabulary or bare_calculation or read_only_session or run_leaves or recompute_imperatives or run_is_annotated" -q
PYTHONPATH=src py -3 -m pytest tests/test_ai_action_schedule_calculate_tools.py -q
PYTHONPATH=src py -3 -m pytest tests/architecture/test_production_runtime_scheduling_job_wiring.py -q
```

Six mutants, each restoring its file byte-for-byte with the hash re-checked after the write-back. The four
language mutants ran over the 88 ids above, on the tree that answered them; re-read on 2026-12-27 the same
selector collects **94** of the **489** ids that file now collects, the growth being other slices' parametrised
sentences plus this line's own one leg (`test_the_job_reads_are_offered_long_before_they_are_speakable`, which
that selector does not match), so the four red-counts below are dated figures and not a current census. The
last two mutants run over their own suites, which still answer 20 and — after this family — 10:

| Mutant | Result | What it proves |
|---|---|---|
| `schedule_run` concept id renamed in `intelligence/concepts.py` | **24** of 88 red | the concept row is load-bearing on this family, where the `workspace.read` equivalent was 25 red and the `schedule.compare` one 9 of 10 routing ids |
| `TOOL_HINTS` row for `schedule.calculate` dropped | **23** red | the hint row carries a different set than the concept: the overlap is the routing, the difference is which languages fall to `AMBIGUOUS` and which to a neighbouring read |
| hint dropped **and** concept id renamed | **25** red | the pair removes more than either alone, so a single-component mutant misstates what each annotation owns — the committed `test_both_annotations_carry_the_run_routing` runs all three and asserts the survivors per language |
| the English alias published as "recalculation run" instead of "recalculate schedule" | **5** red, including `test_the_run_leaves_the_grids_own_row_number_with_the_grid` | the alias shape is a measured decision: the multi-word spelling indexes the bare part `run`, which is how a `schedule.calculate` vocabulary stole `schedule.compare`'s "the difference rows of run 7 for RPS-01" leg during this slice |
| the extra-field refusal removed from `validate_payload` | **1** of 20 red: `test_every_authority_field_is_refused_by_name_instead_of_quietly_dropped` | the payload guard, not the JSON schema, is what answers an authority field by name — the schema alone would reject the key without naming it |
| `scheduling_job_api_sink` no longer handed to the lifecycle app | **1** of **10** red: `test_the_deployed_runtime_fills_the_holder_the_catalog_reads` | the one-object claim is tested against the composition, so an assistant answering from a register the routes never touch cannot pass. Re-run 2026-12-27 after the tenth leg: the count moved and the *set* did not — `test_the_reads_follow_the_run_the_route_queued_and_the_worker_calculated` stays green, because it adopts a holder it constructs itself into a locally built app, so it proves the register is shared between one app's routes and the two reads while only the leg that reads the deployed call site can see a route wired to a different object |

Two vocabulary rules came out of the measurements rather than the design, both recorded on the concept row
in `intelligence/concepts.py`. English publishes `recalculation queue` and `recalculate schedule`, not
`recalculation run`: the request still routes from "create a recalculation run for snapshot S-PROD" — and
even from "create a run for snapshot S-PROD" — because the creating verb and the compound carry the route,
while publishing the bare word `run` would have moved a grid row-number question into another family.
Persian publishes the compound `دوباره‌محاسبه` rather than the plain `محاسبه` for the same reason: with the
plain noun published, `محاسبه را نشان بده` — a read — reached this write. Arabic has no single-word
equivalent that avoids `حساب`, and the cost is measured rather than argued away: «اعرض الحساب» now answers
`activity.read` instead of the capability list, which `test_the_run_vocabulary_moves_only_clarifications_onto_read_questions`
pins along with the other five moved read legs. Which annotation carries which language is measured, not
assumed: on the ten primary sentences, dropping the hint row leaves Persian, Hindi and Chinese answering
`AMBIGUOUS`, removing the concept row leaves those three plus Turkish, and the joint mutant is identical to
the concept alone until `tool_signature` stops claiming `schedule_run` — so Arabic, German, English,
Spanish, French and Russian route on either annotation while Turkish routes only on its published spelling
(`yeniden hesaplama koşusu`) and the other three only on the hint's verb. `test_both_annotations_carry_the_run_routing`
asserts that split per language.

Mission 83419 U1 cycle 3 (2026-12-30) released the prose gap this section
pinned. The sentence set `CALC_PROSE` used to answer a read in Persian, Russian and Chinese; it now reaches
the run's own `snapshot_id` clarification in all three, through three different measured shapes. Persian
`زمان‌بندی را بازمحاسبه کن` needed only the new create cue `بازمحاسبه` — the bare `محاسبه` deliberately
stays on the analyze row, because to compute is to be shown and to re-compute is to start the job, and the
old leg stays pinned as a read beside the new one. Russian `пересчитай расписание` with the cue alone tied
all five create tools within the margin, because no word of the sentence names the run concept; the release
therefore claims the verb `пересчитай` on the concept row too. The plausible noun phrase `пересчёт
расписания` was measured and rejected for that slot: its parts index publishes the generic schedule noun
onto the run, and with it the baseline request `сохрани расписание как новую базу` left its own ambiguity
and landed on `schedule.calculate`. Chinese fuses verb and object into one token (`重新计算进度`) that the
bigram index cannot bridge to a four-character term, so the compound as typed is indexed in both tables —
the earlier attempts at the `ACTION_TERMS`-only fix left the leg on the read because `计算` is already this
language's analyze word. The Hindi leg stays `NO_MATCH` until its locale work (A-04), and the English pair
stands as measured. The released legs and the bare-Persian leg are pinned, slot named, in
`test_the_prose_recompute_imperatives_reach_the_write_where_served`.

### The two reads of that run

`schedule.calculate` ends its own sentence at "queued". `schedule.job_status` and
`schedule.job_result` ([ai_action_schedule_tools.py:1218](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_schedule_tools.py#L1218),
[:1364](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_schedule_tools.py#L1364))
are the other half of it, and they ride that write's gate at
[ai_action_tool_registry.py:822](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_tool_registry.py#L822)
rather than a keyword of their own: a surface that composes no job register has no run to read, so it
advertises neither id, and the connector's **70** and the preview's **78** stand while the deployed
catalog moves 100 → **102**. Both ids read the *same* holder the write submits through (`:590`, filled by
`scheduling_job_api_sink`), and a second authority adopted onto it stays refused (`:607`).

`status` again reports the call and never the run: `observed`/`not_found`/`refused` on the status read
(`JOB_STATUS_OUTCOMES` at `:861`) and `result`/`pending`/`unavailable`/`not_found`/`refused` on the result
read (`:866`), with the register's five states carried beside them as `job_state`, `states`,
`terminal_states` (`JOB_TERMINAL_STATES` at `:851`), `is_terminal` and `awaiting_worker` (`:856`). The
engine raises one `SCHEDULING_JOB_NOT_SUCCEEDED` for all four non-succeeded states, so the pair translates
it from the row it just read — `pending` while the state is `QUEUED` or `LEASED`, `unavailable` once it is
terminal (`:1314`, `:1319`) — and answers the question a waiting engineer actually has next,
`will_a_future_ask_change_it`, out of that state rather than out of a promise. A result document with no
`result` block is refused as shape-unknown (`JOB_READ_RESULT_SHAPE_CODE` at `:918`, raised from `:1087`)
instead of being reported as an empty answer.

Nothing is reshaped on the way out and nothing is quietly truncated: the register's own result document is
carried whole up to `MAX_JOB_RESULT_PAYLOAD_BYTES` (`:874`, twenty thousand), and above that bound nothing
is carried — the answer reports measured `payload_bytes`, `payload_shape`, `payload_keys` and per-key bytes
(`:1110`) next to the `output_hash` that still survives, so a reader can tell a cut from a small answer.

Reads cannot turn into runs. `_JOB_READ_REFUSED_FIELDS` (`:892`) extends the write's own table with the
names a caller reaches for when it wants this read to be a wait, a tick, a by-snapshot lookup or a page of
rows, `worker_token` among the inherited ones, and the family proves the negative twice: every field
refused by name, and the recorder's call sequence (`["status", "status", "result_payload"]`) with the row's
`attempts` still 1. Cross-tenant and cross-project asks get the register's own not-found, which is what
makes the read IDOR-safe as behaviour rather than as a claim.

Both ids carry `project.read`, the permission the operator's own job routes ask for —
`GET /api/v1/schedule/projects/<id>/jobs/<job_id>` and its `/result` half open the project through
`open_project` (`http/project_lifecycle_routes.py:13844`, served at `:13872` and `:13876`) while submit and
cancel demand `PROJECT_WRITE` (`:13840`) — and each id is gated on a grant of its own, so revoking the read
leaves the write and its queued run alone. A proposal naming another project, tenant or session cannot
move the scope the context carries (`JOB_READ_SESSION_CODE` at `:910`, `JOB_READ_SCOPE_CODE` at `:911`),
and an unfilled holder answers `AI_ACTION_SCHEDULE_JOB_READ_NOT_MOUNTED` (`:913`) rather than a state no
register holds.

`tests/test_ai_action_schedule_job_read_tools.py` carries **28** ids over a live `SchedulingJobService` and
a real job repository, with a recorder that raises on `submit`, `cancel`, `worker_status` and `tick`;
`tests/architecture/test_production_runtime_scheduling_job_wiring.py` carries **10** and boots one
composition once, walking the whole flow — the route queues, the worker's tick calculates, the assistant
reads the same document the operator's `GET` serves. What the slice does *not* claim is reachability by
prose: neither id has a lexicon row, and
`test_the_job_reads_are_offered_long_before_they_are_speakable` in the language suite records what a run
question does today instead of hiding it.

### The cost roll-up read

`cost.read` answers the Expenses page and nothing else: a project's expenses with their planned, actual
and remaining cost, one expense by id, the per-currency summary, and the Enterprise cost-account tree.
Four modes (`ai_action_cost_tools.py:73`), one `CostAPI`, and no arithmetic in the assistant layer — the
formula Help G57535-02 page 23 gives, `Remaining Cost = Budgeted or Planned Cost − Actual Cost`, is applied
at the canonical write boundary (`cost_persistence.py:215`), so a read that recomputed it would be a second
authority over a number the store already owns. The envelope says so in the field a reader would otherwise
infer: `amounts_recomputed: False` and `writes_performed: 0`
([:226 and :227](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_cost_tools.py#L226)).
G57529-01 page 32 is the surface's own description and also the reason the concept is a sibling of `cost`
rather than a child: "P6 Professional does not include expenses when leveling resources". Page 58 names the
three accrual values the store validates (`cost_persistence.py:20`), and the tool reports them in
`accrual_vocabulary` instead of translating them.

One shape forced a rule here. A Cost API refusal does not raise, it *returns* a dict shaped like a result
(`_error`, `cost_api.py:521`), so an empty answer and a denied one are one keystroke apart. Every call in
the module is inspected for that shape (`:250-254`) and surfaced as `status: "refused"` carrying the API's
own `code`/`category`/`retryable`, while `expenses: []` keeps its meaning: this project has no expenses.
`omitted_surfaces` (`:111-116`) names what the read does not cover — the two history reads, which
`audit.read` answers, the spending plan, and the activity-level cost columns — so silence is not mistaken
for coverage. Twelve write-shaped words (`:87-100`) are refused by name rather than dropped
(`:188-196`), because `create_expense`, `update_expense` and `delete_expense` exist on the same service and a
silently ignored `planned_amount_to_create` reads as accepted.

The writes that sentence defers to are their own three ids since 2026-12-23, mounted beside the read rather
than folded into it. `expense.create`, `expense.update` and `expense.delete` validate against the printed
write path (G57535-02 pages 56-60, "Enter Planned Cost, Remaining Cost, and Actual Cost, and then click
OK."), take tenant, project and revision from the session, call the same `CostAPI` the tab's routes reach,
and answer with the row the register read back — `derived_by_register: ["at_completion_amount"]` says where
the fourth number came from, so the assistant layer still holds no arithmetic. Four fields are CUBI
extensions rather than Help's (`expense_id`, `currency`, `wbs_id`, `expense_date`), each named with the
reason the family needs it, and `tests/test_expense_help_basis_v26.py` reads every probe and every absent
token off the archives instead of off this paragraph. `tests/test_ai_action_expense_tools.py` carries **23**
ids over the real `CostAPI`, including the four mount legs that re-measure the connector boot, the preview
composition, the registry's `expenses=` bag and the Gateway contracts; the help-basis module carries **12**.
What the language engine does with the three ids — the measured 30-cell clarification grid, the read
preservation, and the write-verb lean the mount uncovered — is the section after this one.

`tests/test_ai_action_cost_tools.py` carries **28** ids over the real `CostAPI` on a seeded SQLite store and
the built registry; `tests/architecture/test_production_runtime_cost_wiring.py` carries **17** ids over
the three compositions, the gateway grant, and the one-object claim, including the mutation control
`test_the_mutation_that_would_break_the_family_is_caught`. Every figure in this section was re-measured on
the tree that merges current `origin/main`: unit **28**, wiring **17**, registry **8**, plugin package **22**,
MCP composition **22**, and the merged run of cost unit + language engine + registry + `tests/architecture`
**711** passed on 2026-12-30 at the write-family mount (the language module is 523 ids, of which the
selector below picks 83).

```bash
PYTHONPATH=src CUBI_AI_ACTIONS_ENABLED=1 py -3 -m pytest tests/test_intelligence_language_engine.py -k "expense or turkish_accusative or cpi_question" -q
```

Routing runs over the **83** ids that selector picks out of the language module's 523, and the selector is
deliberately wider than the family: it carries
`test_the_cpi_question_keeps_the_read_that_computes_the_index`, because that question moved onto this read's
concept when the id was mounted and stayed with `evm.summary` only after the subject row was added. Twenty-three
words in ten languages come from one concept entry (`concepts.py:576-593`) and two annotation rows
(`lexicon.py:249` and `:365`), and the first five mutants below are what separates the three. The twenty-three
are the distinct folded forms the index publishes: the entry's Persian row now shares «هزینه» with the money
concept (and, through the folded multi-word alias «شاخص عملکرد هزینه», with `cpi`), and the Spanish and Arabic
rows carry the singular heads users actually write, so the vocabulary test names the two shared spellings
instead of claiming a clean set.

| Mutant | Result | What it proves |
|---|---|---|
| `TOOL_HINTS` row for `cost.read` dropped (`lexicon.py:249`) | **1** of the 83 ids red — only `test_the_expense_read_is_annotated_on_its_own_subject_words` | the hint row is not what routes this family on its own: the concept and the subject row carry it, and this test is what stops the annotation decaying unnoticed |
| `TOOL_SUBJECTS` row dropped (`lexicon.py:365`) | **23** red, including eight of the ten primary sentences | the subject row is the difference between 26 and 20 points on a sentence whose only noun is "project"; without it the read ties with four other reads and the engine asks |
| `expense` concept id renamed in `concepts.py` (all five derived caches rebuilt at import) | **23** red — 22 of the subject mutant's ids plus the concept's own vocabulary test, and the annotation test survives here where it was red above | the concept is what carries the ten-language grid; the row-declaration test survives a concept rename because it asserts the annotation exists, and `test_the_expense_concept_claims_twenty_three_words_and_one_named_share` is the id that dies instead |
| hint dropped **and** subject dropped | **23**, the identical id set to the subject alone (compared name by name, not by count) | the two annotations do overlap here, so a mutant that removes both proves nothing extra — recorded because a count alone would read as if it did |
| `evm.summary` subject row dropped (`lexicon.py:373`) | **2** red: `test_the_cpi_question_keeps_the_read_that_computes_the_index` and `test_all_three_annotations_carry_the_expense_routing` | mounting this read gave the shared `cost` concept a subject owner for the first time, which would have stolen the CPI question from the read that computes it; the row is a repair, and it is tested as one |
| `resource.check_availability` subject row dropped (`lexicon.py:385`) | **1** red: the `which resources are overallocated?` leg of `test_the_expense_read_leaves_other_questions_with_their_own_tools` | measured on 2026-12-30 (mission 83419 U1 cycle 5): without the row the two availability reads tie at 29 and runnable-unique silently runs the capacity profile, which is the defect this row closes — the read that computes the `overallocated` field has to own the answer |
| write-field refusal removed (`ai_action_cost_tools.py:193-195`) | **5** of the 28 unit ids red, all five `test_a_write_shaped_request_is_refused_by_name` parametrised fields | the refusal is the product, not the docstring: a dropped raise turns `post_cost` into a quiet read |
| whole-project filter guard removed (`:308-309`) | **1** of 28 (`test_mode_and_limit_are_validated_rather_than_defaulted_silently`) | `summary` and `accounts` refuse the filters their service does not take, so the tool cannot advertise a narrowing the store lacks |
| connector `cost` bag removed (`mcp_server_cli.py:433`) | **2** of 47 red across the wiring, registry and plugin-package suites: `test_the_assistant_bag_and_the_tools_read_the_same_cost_object[connector-…]` and `test_the_connector_shares_its_risk_cost_api_with_the_assistant` | the connector figure is read from the built registry, and the family's one-object claim is read from the same boot rather than from prose |

Two vocabulary rules came out of the measurements. The concept publishes single-word heads only: a
multi-word alias indexes its parts, and an English "nonresource cost" would hand the bare word `cost` — the
whole alias of the parent concept, owned by `baseline.capture`, `baseline.variance`, `evm.summary`,
`procurement.bid_compare` and `project.comparison` — into this concept's fuzzy alphabet. That is the same
collision the Comparisons section records, avoided here rather than repaired. The second rule belongs to the
engine and is gap 12 below.

### The expense writes at the language layer

Since 2026-12-30 the three ids are also *routable*, and what the engine promises them is measured, not
assumed. Over a grid of ten languages × create/update/delete (30 sentences) every one lands on a
`MISSING_PARAMETERS` clarification that names its own command — `expense.create` asks for the register's five
required fields, `expense.update` and `expense.delete` for `expense_id` and `expected_revision` — and no
sentence ever resolves straight into a durable write. The published read matrix is untouched by the mount:
every primary sentence and every second spelling still reach `cost.read` on the merged pool, the Turkish
accusative leg keeps reaching it on the stage-1 pool it was pinned on, and a cue sentence that wants both
("record it and show me") resolves to the *read*, because the
runnable-rule asymmetry (a read needs nothing, a write needs everything) is exactly what keeps an
approval-gated command from being proposed off an ambiguous verb. All four behaviors are pinned by
`test_the_expense_writes_are_invisible_until_the_one_call_composes_it`,
`test_an_expense_write_sentence_names_the_write_and_asks_for_its_own_slots`,
`test_mounting_the_writes_leaves_every_expense_read_on_the_read` and
`test_a_mixed_cue_sentence_resolves_to_the_read_and_never_proposes_the_write`.

The three hint rows the mount added (`lexicon.py:262-264`) are declarative rather than load-bearing: the
verb is the registry action and the noun is spelled by the id's own segments, so
`test_the_expense_write_hint_rows_are_declarative_not_load_bearing` drops all three, rebuilds every derived
cache, and asserts the 30-cell grid comes back identical — the deliberate inverse of the `cost.read`
mutants above, where the same removal changes everything.

One resolver defect came out of composing the family, and it was live before this slice: a *read* sentence
could win a route *onto a write*. With the three writes mounted as the preview composition mounts them, the
Persian cost question scored `expense.create` 29 against `cost.read` 25, because `tool_signature` let tokens
from a tool's own description lend verbs to every candidate — and an approval-gated write's description
talks about creating. The repair is the write-verb lean: description and domain tokens may lend verbs only
to tools that do not carry `requires_human_approval`; the hint row, the id's own segments, and the registry
action remain for every tool, because both are the contract and not the prose. A global lean-for-all was
measured and rejected first: it moved fourteen tools' verb sets, including deliberate read-tool lendings the
routing depends on (`cost.read` lending `analyze`, `schedule.job_*` lending `analyze`), so the rule is
scoped to the approval boundary rather than to taste. Across the whole 523-id module the lean moved no
published routing; the one shape it did move is recorded honestly where it lives — the difference family's
concept-gone mutant leg, where English now asks `evm.summary` for `currency`/`data_date` exactly as Persian
and Arabic already did, a question instead of a guess, never a run.

### The risk register's two writes

`risk.create` and `risk.update` are composed by the same `build_risk_tools` call as the two reads
([ai_action_tool_registry.py:710-716](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_tool_registry.py#L710)), over the same
`RiskApplicationService` the Risks window mounts, so an assistant answer and a window edit cannot
disagree about a rating. Both are prepared as `AIActionProposal`s and neither applies a row during
validation. The gateway's `write` class is derived from the tools' own `create`/`update` verbs through
`_SIDE_EFFECT_MAP`, not declared here, and the contract the connector registers for each —
`project.write`, `side_effect=write`, `approval_mode=human`, `revision_required=True`,
`service_binding=ai_action_runtime.propose:<id>` — is printed by the boot census gap 6 cites rather than
asserted from this table.

An accepted answer is the register's own row inside an eleven-key envelope
([ai_action_risk_tools.py:1787-1814](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_risk_tools.py#L1787)): `contract_version`, `kind`,
`register_contract`, `scope`, `risk`, `derived_by_register`, `read_back`, `writes_performed`,
`status_transitions`, `help_basis`, `provenance` (`service`, `service_contract`, `actor_id`,
`idempotency_key`). The `risk` object is the canonical API's serialization, seventeen fields plus its own
`contract_version` ([risk_api.py:173-192](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/risk_api.py#L173)), which is why `score` and `exposure_level`
appear there and are also named by `derived_by_register` as the register's arithmetic rather than the
assistant's; `read_back` reports the revision the row landed on. An update adds five keys to the envelope
(`fields_written`, `revision_before`, `revision_after`, `reason`, `unchanged_fields`, at
[:2078-2084](%s/ai_action_risk_tools.py#L2078)) and a create adds three (`fields_written`, `idempotency_key_source` and
`revision_after`, at [:1915-1919](%s/ai_action_risk_tools.py#L1915)); a delete adds six (`read_back` re-issued with `row_absent: True`, `deleted_risk_id`, `revision_before`, `audit_event`, `audit_revision`, `reason` and `history_events`, at
[:2244-2252](%s/ai_action_risk_tools.py#L2244)), and its `read_back.revision` is the *audit* event's revision rather than a row's, because the row the envelope describes no longer exists; on an update
`fields_written` is the patch the caller named, and `unchanged_fields` is its complement inside
`RISK_PATCH_FIELDS` — thirteen patchable fields, `RISK_CREATE_FIELDS` being those thirteen plus
`risk_id` — which is what `test_a_rating_patch_reaches_the_row_it_was_read_for` asserts against the row it
read back.

Refusals are the canonical service's, measured rather than transcribed. A duplicate `risk_id` raises a
plain `RiskPersistenceError`, which `error_dto` files as `validation` / `RISK_ALREADY_EXISTS`
(non-retryable) and which the window answers **400** through `_risk_reply`
([http/project_lifecycle_routes.py:6809-6820](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/http/project_lifecycle_routes.py#L6809)); the
assistant reports the same code, so the two doors agree, and the id belongs to the register rather than
to the proposal. A viewer asking for a write gets `RISK_PERMISSION_DENIED` under `authorization`
(403); a blank idempotency key is `INVALID_RISK_IDEMPOTENCY_KEY`; reusing a key on a different body is
`RISK_IDEMPOTENCY_KEY_REUSE`; a stale `expected_revision` is a `conflict` with `retryable=True`, the one
refusal that asks to be retried; and an illegal status move is refused by the register's own
`RISK_STATUS_TRANSITIONS`, with the allowed set named back to the caller. A refused write leaves nothing
behind because `SQLiteTransactionManager.transaction()` rolls back on the exception
([backend_p0/transactions.py:71-73](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/backend_p0/transactions.py#L71)) — proven by the family's three
read-back witnesses, each of which drives a drift inside a transaction and then reads the register empty.

The delete answer also carries a different `help_basis` from the other two, and that is the part a later reader will otherwise assume was copied: `_write_envelope` takes the audit table as a keyword (`field_audit=RISK_DELETE_FIELD_AUDIT` at [:2253](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_risk_tools.py#L2253)), so the create and update answers still publish `["title", "impact"]` while the delete answer publishes `["expected_revision", "reason"]`. `test_the_delete_verdicts_are_read_off_the_printed_procedure` in `tests/test_risk_help_basis_v26.py` derives both verdicts from the *Deleting a risk* block on printed p.53 of G57535-02, and `test_a_delete_removes_the_row_and_leaves_the_register_able_to_prove_it` reads the published split off the two envelopes. One envelope builder, three records, neither restating the other.

The defect this slice found sat in its own validator: `risk.update` called `.strip()` on every patched
field, so `{"impact": 4}` — a rating, which the register stores as an int — raised
`'int' object has no attribute 'strip'`. Ratings are assigned, text is stripped, and a non-string outside
the rating set is refused as `RISK_UPDATE_TEXT_FIELD_INVALID`.

What the engine does with the two ids is gap 13, and why no vocabulary row was added for them is gap 14. The third id added 2026-12-23 needs no vocabulary row for the same measured reason: `delete` enters the signature through `_VERB_OF_REGISTRY_ACTION` (`lexicon.py:998`) exactly as `create` and `update` do, which `test_the_writes_carry_their_verbs_from_the_registry_action` now asserts for all three, and planting a `TOOL_HINTS` row for the delete beside the other two still changes no winner across the twenty family sentences (53 hints against the published 50).

### The approval-decision pair

`decision.read` and `decision.record` open the assistant onto the plane the approvals window already
serves. That plane is not new: `EnterpriseWorkbenchHttpMiddleware` answers `GET`/`POST
/approvals/<id>/decisions` ([enterprise_workbench_http.py:906-918](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/enterprise_workbench_http.py#L906))
over `EnterpriseWorkbenchStore.record_decision` (:570) and `.decisions` (:659), and its four relations
arrive in a deployed database at `MigrationStep(15, "reference-enterprise")`, whose run calls
`initialize_reference_enterprise_schema`, which calls `PostgresEnterpriseWorkbenchStore(connection).initialize()`
([importing/reference_postgres.py:295](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/importing/reference_postgres.py#L295)); step 16 then revokes
the client roles off `ALL TABLES IN SCHEMA public` (`migrations.py:1366`), which covers them without a
per-table list. What the deployment never had was **composition**: no builder ever passed an enterprise
store to `build_ai_action_tools`, so the decisions were the page's and not the assistant's. This slice
mounts the pair on the registry keyword and on all three compositions (`ai_action_tool_registry.py`,
`deployment/production_runtime.py`, `preview/runtime.py`, `mcp_server_cli.py`) and adds no schema:
`len(PRODUCTION_STEPS)` stays 69 and its tail stays `admin-earned-value-defaults`, asserted against the
shipped list rather than a copy of it by
`test_the_migrations_that_deploy_the_plane_are_already_pinned_and_the_tail_did_not_move`.

The pair answers with the store's own shapes, which is the whole reason it is mounted on the store and
not on a service. The read is the store's tuple unchanged: `items` equals
`list(store.decisions(tenant_id, approval_id))`, newest first on `occurred_at DESC`, seven keys per row
(`decision_id`, `approval_id`, `expected_revision`, `decision`, `comment`, `actor_id`, `occurred_at`,
from `_decision` at :641), published under the route's own contract string
`cubi-enterprise-approval-decisions.v1` — scraped from the middleware by
`test_the_route_and_the_assistant_answer_with_the_same_contract` rather than restated here, so a page
that bumps its contract takes this document with it. The write is a proposal
(`requires_human_approval=True`), and what it reports is the register after the store moved it:
`decision` is the row `_decision` returns and `read_back` is a fresh read of the approval, not the
payload's claim.

Two authority axes are demanded, because the plane and the Gateway are different gates and each admits
accounts the other refuses. The Gateway's is the project-membership level
(`_LEVEL_PERMISSIONS`, application/authorization.py:189-205); the plane's is
`unified_roles(session.roles) & ENTERPRISE_WRITE_ROLES`, applied by the middleware at
`_require_write` (:997) — and `approvals` is absent from `_ADMIN_KINDS` (:82), so no admin shortcut
exists to copy. `test_a_role_the_plane_excludes_is_refused_although_the_project_grant_admits_write`
holds an `engineer` with a write-level grant: `PROJECT_WRITE` is True, the role gate is False, and the
answer is `DECISION_WRITE_DENIED`. `test_a_project_grant_that_stops_at_read_is_refused_although_the_plane_admits_write`
holds the mirror: a `planner` on a read-level membership, whose role the window would accept and whose
grant it never sees, answered `DECISION_WRITE_NOT_AUTHORIZED`. Neither leg survives a mount that
consults one axis, which is the difference between this pair and a tool that only asks the Gateway.

Refusals keep the plane's codes where the plane has one — `ENTERPRISE_RECORD_NOT_FOUND` (:350/:352,
returned for an absent row and a soft-deleted one alike), `EXPECTED_REVISION_REQUIRED` (:582),
`DECISION_INVALID` (:584), `DUPLICATE_DECISION` (:601), `STALE_REVISION` (:603) — and take this family's
own only where the silence belonged to the route, i.e. the middleware that the tools bypass:
`DECISION_NOT_AUTHORIZED`, `DECISION_READ_DENIED`, `DECISION_WRITE_DENIED`,
`DECISION_WRITE_NOT_AUTHORIZED`, `DECISION_APPROVAL_UNSCOPED`, `DECISION_APPROVAL_SCOPE_MISMATCH`,
`DECISION_PROJECT_SCOPE_REQUIRED`, `DECISION_PROJECT_REVISION_INVALID`, `DECISION_TOOL_SCOPE_MISMATCH`,
`DECISION_STATUS_READ_BACK_FAILED` and `AI_ACTION_DECISION_TOOL_TRANSACTION_CONNECTION_MISMATCH`. The
unscoped/mismatch split is one of those: `approvals.ts:54` writes `newProject.value || null`, so a row
can belong to no project, and naming that case separately is the difference between an absent owner and
a foreign one.

Two orderings inside the store are the substance of the write legs, and both are counter-intuitive.
`record_decision` tests the idempotency row (:598-601) *before* it compares revisions (:602), so a
replayed execution is refused as `DUPLICATE_DECISION` even after the approval has moved — while the same
replay arriving through `validate_scope` is refused earlier, as `STALE_REVISION`, because recording a
decision bumps the revision it was pinned to. The family's replay leg asserts both answers and that
exactly one decision row survives either way. And the key the tool sends is `cubi-ai-action:<execution
key>` ([ai_action_decision_tools.py:418](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_decision_tools.py#L418)), never a hash of the
payload: the store's key is one-shot per approval, so a payload-derived key would make a second,
separately approved decision on the same approval permanently unwritable.

The connector needed a second mount pass, and the census is what said so. Booting `mcp_server_cli.main()`
after the first pass still printed `cubi-mcp: 58 capabilities registered`, because this connector composes
its own dependency bag — the risk register at `mcp_server_cli.py:304-312` and the decision pair beside it
at `:240-246`, handed over at the `build_ai_action_tools` call on `:334` (309 with 14 keywords before
the decision slice, 334 with 16 now); it composes **63** with `decision.read` and `decision.record`
present once each, and its `side_effect` census reads 49 none / 12 write / 2 destructive. Preview boots
**71** ids, counted by `tests/test_ai_action_schedule_tools.py`, which names the decision pair so the
figure cannot move silently, while `tests/test_ai_action_expense_tools.py` names the expense trio;
production is **93** by gap 6's arithmetic across the one `build_ai_action_tools` call, still with no
`P6_TEST_POSTGRES_DSN` on this host. The three expense writes took 60 to 63 in one pass, because this
connector already composes a `CostAPI` for the risk tools and the mount needs only the write half of it:
`expenses=build_expense_dependencies(...)` at `:364` is handed `connector_cost_api`, the same object the
read mount on `:356` wraps, so there is no second cost service to drift from the served surface. Unlike
the deployed builder, the connector owns a real SQLite connection once it composes, so the
`EnterpriseWorkbenchStore(conn).initialize()` at `:240-241` follows what this file already does for its
own stores (`connector_budget_store.initialize()` at `:211`, `connector_cost_store.initialize()` at
`:213`) rather than the CB-15 shape the production builder warns about. None of the coordinates in the
two paragraphs above moved out of `_compose`, which is where all of them now live: the handshake-only
boot recorded as item 8 of §4 in
[QODER-CONNECTION.md](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/docs/integrations/qoder-plugin/QODER-CONNECTION.md)
wrapped that same body in the `_compose` factory, which moved everything below the module's four eager
imports down by eleven lines; every `mcp_server_cli.py` number in this file, including the `:340` call
above, was re-pinned against the tree it now names. The counts are unchanged because
the surface is unchanged — the census commands at the foot of this file resolve the factory the way
`MCPServer._resolve_connector` does, and each printed **63** again on this tree.

The verbs are Help's, and the third one is not. *Approving or rejecting timesheets* and *Approving or
rejecting status updates* are outline entries of `engineering-v26` at chunks 428 and 430, whose own
footers print `Page 5 of 31` and `Page 7 of 31` — derived from the archive by
`test_the_quoted_procedures_are_in_the_archive_under_the_topics_the_audit_names`, which anchors on the
nearest preceding chunk printing `Page 1 of 31` because that corpus restarts its pagination twice inside
one 816-chunk file. Those two procedures print `Approve` and `Reject`; `request_changes` is printed by
none of the six archived corpora, so `DECISION_RECORD_FIELD_AUDIT` carries it as the register's own
vocabulary, and `expected_revision` and `reason` as extensions over what the page asks the user for — the
same shape `RISK_DELETE_FIELD_AUDIT` established, and `test_the_third_verb_is_an_extension_over_every_archived_procedure`
is the leg that keeps the claim honest. The section that carries both procedures is titled *Approvals
(P6 EPPM Only)*, which is why the absent EPPM corpus gates nothing here (the owner's ruling, recorded on
the roadmap's risk-delete entry) and is logged instead as the freeze it is.

Nothing was added to `TOOL_HINTS`, and that is a measurement rather than an omission: six arms over
thirteen sentences in six languages — published, then the read hinted as `read`, the write as `create`,
`update` and `analyze`, then both ids together — printed byte-identical outcomes, because the `approval`
and `decision` concepts the table already ships put both ids in the candidate set on their own (the
Persian read narrows to exactly `decision.read` and `decision.record` with no row added) and because the
write's failure is not a candidate-set failure at all: it loses to `report.run` in every arm (gap 16),
which an annotation row cannot touch. `test_the_family_is_reachable_from_the_lexicon_it_already_ships` pins the
table at 50 rows with no `decision.*` entry and asserts the reachability instead, which is the property
that has to keep being true. The write verb is gap 16.

Six mutants ran over `tests/test_ai_action_decision_tools.py`, each restoring `ai_action_decision_tools.py`
byte-for-byte to `bf5a21f72ce05167` — the harness re-hashes the file after every restore, so a mutant
cannot survive by accident. Short-circuiting the read-back guard is **1 red** (`test_a_lost_update_under_the_store_is_caught_by_the_read_back`);
removing the role gate from `_checked_write_scope` is **1 red** (`test_a_role_the_plane_excludes_is_refused_although_the_project_grant_admits_write`,
which otherwise falls back to the grant's yes); declaring `reason` documented against a procedure that
records no note is **2 red** (the help-basis envelope leg and the extension-set leg). The scoping
mutant is the one that taught something: dropping `_scoped_to_project` from `decision.read`'s
`validate_scope` alone printed **0 red at 34 passed**, because the read narrows twice — `:292` and
`:303` — and no leg distinguishes them. Dropping both read sites is **2 red**, and dropping both write
sites (`:382`, `:404`) is the same two legs, so each pair is witnessed even though either guard alone
would hold. Baseline on the merged tree is 34 passed.

## Cross-cutting invariants (proven once, apply to all Tables A and A′ contracts)

| Invariant | Where enforced | Proof |
|---|---|---|
| No anonymous or shared principal | `MCPAuthenticator.resolve` before any Gateway call | `Stdio:test_an_unnamed_issuer_refuses_every_bearer`, `Stdio:test_the_deployment_project_pins_without_a_credential`, `Stdio:test_a_credential_only_server_still_refuses_anonymous_work`, `HTTP:test_revoking_the_bearer_ends_the_connection_immediately` |
| Scope is never taken from the payload | `validate_scope` rejects undeclared keys | `test_payload_cannot_smuggle_scope_claims`, `test_tools_never_read_project_scope_from_the_payload` |
| Engineering permission re-read on every invoke | `EngineeringGatewayAuthorizer` + `SqlProjectAccessStore` | `Stdio:test_a_denied_membership_leaves_the_write_unrun`, `HTTP` grant-lookup counter assertion |
| Writes need a pinned revision | `GATEWAY_REVISION_REQUIRED` before authorization | `Stdio:test_the_composed_server_answers_the_bearer` (exact refusal string) |
| Writes are replay-protected and journalled | `ai_gateway_invocation_idempotency` | `Journal:test_a_claim_is_not_visible_until_the_caller_commits`, `Journal:test_a_recorded_result_survives_the_connection`, `Journal:test_a_side_effect_capability_without_a_journal_is_refused`, `Journal:test_the_same_capability_runs_once_and_replays_with_a_journal` |
| Every call is audited | `ai_gateway_audit_event`, append-only | `Journal:test_read_is_scoped_to_one_principal_and_capability`, `HTTP:test_a_read_tool_answers_from_the_real_library` |
| Production composition cannot silently drop any of this | AST guards | [tests/architecture/test_production_runtime_route_wiring.py](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/tests/architecture/test_production_runtime_route_wiring.py) (19 cases) |

## Named gaps

1. **Output schema was undeclared on every Form Builder contract — closed 2026-12-27.** The row read
   "all 24 Form Builder contracts" with an empty output property list, so a caller could not validate a
   response shape before parsing. On this head all 26 `form_*` ids carry a typed contract, and so does
   every other id on either surface: 105 ids, 3 to 40 keys each, median 14 — the floor being
   `report.list_runs`, whose handler answers with `contract_version`, `report_id` and `runs` and nothing
   else, in both of the two shapes the witness saw. The shapes are not written by
   hand — `tests/ai_action_output_witness.py` records what each handler actually answered during
   `tests/test_ai_action_*.py` (three chunks covering 1052 tests, plus a fourth 33-test re-run of
   `tests/test_ai_action_form_tools.py` so the payload refusals that file's tools raise from
   `validate_payload` are in the record), `tools/assistant_output_contract_fixture.py::merge_records`
   unions them, and `tools/assistant_output_catalog.py` emits
   [ai_action_output_schemas.py](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_output_schemas.py),
   which `tests/architecture/test_ai_action_output_schemas.py` replays both ways: a recorded shape must
   pass `_validate_value`, and a value that denies a *declared* key must be refused. That file also pins
   the join itself — `TestTheChunksUnion` feeds `merge_records` two batches that overlap on one id and
   reads the committed corpus back for the properties a union has to leave behind (one row per id, ids
   sorted, no shape listed twice, refusal and error codes sorted and unique), because the union is the
   step where an id measured in two chunks can silently lose a shape. Keys are typed only
   where every observed shape agreed, no schema carries `enum` or `required`, and an object is described
   one level deep — the gateway validates the result *after* the canonical service committed, so an
   over-confident promise converts a real answer into `GATEWAY_OUTPUT_INVALID`. Nothing is left as a
   placeholder: `UNMEASURED` is empty, and the placeholder object `{"type": "object"}` is refused at
   registration by a test. §2.C also proved no handler states its own `output_schema` anywhere under
   `src/`, which matters because registration resolves `tool.output_schema or output_schema_for(id)` and
   a handler declaration would win over the measurement. The same module carries `REFUSAL_CODES` for the
   33 ids observed refusing during those runs, and that count moved from 30 to 33 only because the witness
   now watches `validate_payload` beside the executor: the runtime checks no payload against
   `input_schema`, so `form_list`, `form_list_assignees` and `form_submission_write` had been refusing a
   bad payload in a channel nothing recorded, which made them look like ids that never refuse.
2. **Nothing is `LIVE_VERIFIED`.** By the threshold in `CAPABILITY-STATUS.md`, that status needs
   browser evidence on a named deployed runtime and the exact commit. Today's evidence is a real
   process, real store, real authorization and real persistence — on the SQLite composition for
   Tables A–C, and since 2026-12-18 on a live PostgreSQL server too for the register
   `compliance.run_checks` cites: migration step 63 plus the three legs of
   `tests/integration/test_postgres_project_checker_live.py`, measured `269 passed` in the
   `PostgreSQL Integration` job at head `a12732437` (PR #2547). Still not a click inside Qoder
   Desktop on a named deployment with production data. CMP-01 remains the gate.
3. **Publish is wired, not exercised through the connector.** `form_publish` (FORM-08) is the only
   route that changes published state; the connector evidence deliberately stops at `draft`. The
   approval step that sits between them belongs to the existing AI Action proposal lifecycle, which
   is unchanged by this work.
4. **Suite G (PostgreSQL) answers the checker register, not Tables A–C.** The live job selects
   `tests/integration/test_postgres_*.py` with `CONSTRUCTION_PM_POSTGRES_DSN` set, and what it
   measured at `a12732437` is the Project Checker register converging, all 20 runnable rules
   planning, and a cited report reading back on a second connection. The `form_*` and `report.*` rows
   above remain SQLite-composition evidence: no live leg invokes one against Postgres. Each
   whole-suite run (`test (3.11)`, `test (3.12)`, `test (3.13)`) measured `10158 passed, 25 skipped`;
   the job passes no `-rs`, so those 25 reasons are not printed there and are not claimed as
   DSN-gated here.
5. **The hosted transport is the stdio connector's twin, not the plugin's own registration.** The
   repository `.mcp.json` ships `stdio` with an empty `env`, which cannot carry a bearer and is
   ineligible for Qoder Cloud sync. See [QODER-CONNECTION.md](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/docs/integrations/qoder-plugin/QODER-CONNECTION.md).
6. **The three compositions register different tool sets.** Re-measured on `main` at `feeb37d8f` from
   the dependencies each composition hands `build_ai_action_tools`, which is the only thing that decides
   the set: the stdio connector registered **47** — the 26 `form_*` tools, the 7 `report.*`, the 13
   Table E ids and `project.comparison`, and nothing of the schedule surface — confirmed by booting
   `mcp_server_cli.main()` in-process, whose own stderr line prints the same 47; the preview app
   composed **49** (the 28 schedule/calendar/change/resource/relationship ids, the 7 `report.*`, the 13
   Table E ids and `project.plan.create`, which preview alone adds outside the builder)
   and still no `form_*` tool;
   [production_runtime.py:1910](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/deployment/production_runtime.py#L1910)
   — that composition's one `build_ai_action_tools(` call, written as `:1719` when this row was made and
   re-pinned to `:1721` by the `schedule.compare` slice — composed **73** (those same 28 ids minus
   `scenario.simulate_impact`, plus the 26 `form_*`, the 7
   `report.*` and all 13 Table E ids) — by that arithmetic, not executed against a live server, because
   its repositories are Postgres-only and no `P6_TEST_POSTGRES_DSN` exists on this host.
   Re-measured on 2026-12-20 after the Work Products and Documents family and `audit.read`: the
   connector boots **51** (re-measured in-process; its stderr prints 51), the preview composes **53**
   (re-measured; the `document.*` and `audit.read` ids are in `runtime.ai_tool_names`), and
   production composes **77** by the same arithmetic (73 + the three `document.*` ids bound to the
   existing `document_api` + `audit.read` bound to the existing `central_audit_api`). Re-measured the
   same day after the knowledge corpus family: the connector boots **54** (in-process again, its
   stderr printing 54), the preview composes **56** (all three `knowledge.*` ids present in
   `runtime.ai_tool_names`), and production composes **80** by that arithmetic (77 + the three ids
   bound to the one `knowledge_services` composition that also serves `/api/knowledge*`, the row's
   anchor being the `build_ai_action_tools(` call at
   [production_runtime.py:1910](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/deployment/production_runtime.py#L1910)
   on this head — `:1767` on the knowledge slice's own head, `1727` on its merge-base, and the `1703` this row
   carried had already drifted by then). Re-measured on
   2026-12-21 after SC-43: the preview composes **57** — measured by booting `open_preview_runtime` and
   counting `runtime.ai_tool_names`, which holds `scenario.read_reflection`; the same tree counts **56**
   with that one id removed, so this unit adds exactly one capability and leaves the previous figure
   standing. The connector and production counts do not move, because `build_ai_action_tools` registers
   the read only when a `scenario_read` dependency is passed and no composition outside
   [preview/runtime.py](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/preview/runtime.py)
   passes one — the same shape gap 6 records for `scenario.simulate_impact`. Re-measured on 2026-12-21 after the progress pair, and again on the tree that carries SC-43 as well: the connector still boots **54** (in-process, its
   stderr printing 54 — `mcp_server_cli.py` hands `build_ai_action_tools` no `progress` keyword, so
   neither id is published there), the preview composes **58** on the pair's own tree and **59** on the
   merged tree (re-measured by booting `open_preview_runtime` on the merge: both progress ids and
   `scenario.read_reflection` are in `runtime.ai_tool_names`), and production composes **81** by the same arithmetic — 80 plus
   `tracking.read` alone, because the `ai_progress_service` that composition builds is
   `compose_update_progress_service` over Postgres repositories, which returns `None`, and
   `build_progress_tools` registers an id only over the object it was handed; SC-43 does not move it,
   since no composition outside the preview passes `scenario_read`. The row's anchor is the
   `build_ai_action_tools(` call at
   [production_runtime.py:1910](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/deployment/production_runtime.py#L1910)
   on this slice's head (1751 on the knowledge slice and 1801 on the progress slice; other lines' work
   landed above it since, and the `ai_tracking_api` compose the row leans on now sits at :1812 rather
   than :1768 for the same reason). This is the first family the *engine* splits rather than the surface,
   and it is pinned by `tests/architecture/test_production_runtime_progress_wiring.py`: the same tracking object
   is bound to `/tracking/read` and to the assistant on both runtimes, and the composition helpers
   return `None` for the shapes they cannot back. The deployed
   absences this row used to name are closed: `procurement.*` arrived with migration step 62 and
   `compliance.*` with step 63 (2026-12-18), because each gained a Postgres store that holds the
   connection without touching a statement while the request proxy is still unbuilt — the same CB-15
   rule that kept them out, and the reason `risk.identify` no longer takes its
   `RISK_CHECKER_SERVICE_NOT_COMPOSED` branch on that backend. What remains asymmetric is which
   families each surface carries, not whether the deployment can answer them: a Form Builder tool is
   reachable from Qoder but not from the CUBI chatroom preview, and a schedule tool is the other way
   round; `project.comparison` is connector-only, and `project.plan.create`,
   `scenario.simulate_impact` and `scenario.read_reflection` were preview-only until #2933 composed
   both over the mounted family, so the deployment registers them and only a connector session
   still gets no answer. The `document.*` family, `audit.read` and the
   `knowledge.*` family are the exception on both sides: they are composed by preview, connector and
   production alike. The progress pair is an exception of the opposite kind — absent from the
   connector, present on preview, and split by engine on the deployment (`tracking.read` yes,
   `progress.read` only where the run register is SQLite). Both ids ride `project.read`, which the
   `read` and `write` authorisation bundles already hold
   ([authorization.py:192](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/application/authorization.py#L192)
   and
   [line 199](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/application/authorization.py#L199)
   of the same table), so they add no new permission to any surface
   and none of them is discoverable through the connector at all: the 51-of-54 arithmetic above is
   unchanged by this slice, because the connector's registration count did not move. This is
   reported, not fixed: which surface each composition should carry is an owner decision, and wiring
   the two together changes what the assistant may do on a project. The per-account discovery split
   is not re-measured on this commit: a `write`-level member was measured discovering 44 of the
   connector's 47 registrations at `feat/qoder-oauth-pkce-identity`, withheld set `form_publish`,
   `form_update`, `form_workflow`, and what is measured here is only that none of the Table E ids
   adds a write contract (`side_effect = none` on every one), so that withheld set is unchanged in
   kind and the four added reads (three `document.*` plus `audit.read`) raise the connector's
   discoverable set to 48 of 51 by that arithmetic, not by a fresh authorizer run. The three
   `knowledge.*` ids ride `knowledge.read`, which that same `write` bundle already holds
   ([authorization.py:207](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/application/authorization.py#L207)),
   so the arithmetic carries to 51 of 54 with the withheld set unchanged; a `read`-level member also
   holds `knowledge.read` (line 194 of the same table), so the corpus is not the surface where the
   levels differ. Re-measured on 2026-12-21 after the Activity Table read, on the tree that merges
   `origin/main` into this slice: the connector still boots **54** (in-process, its stderr printing 54,
   and the activity ids absent from the set it registers), because
   [mcp_server_cli.py:452](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/mcp_server_cli.py#L452)
   hands `build_ai_action_tools` no `activity_api` keyword — its thirteen keywords are the ones the AST
   probe below lists — so neither the activity family nor the grant hydration this slice added is
   composed there (the connector does build a
   `project_access` object, but only hands it to `ReportToolDependencies`); the preview composes
   **60** (booted with `CUBI_AI_ACTIONS_ENABLED=1` and counted from `runtime.ai_tool_names`, which holds
   `activity.read` beside `activity.create/update/delete`, `activity.calendar.assign`, `wbs.tree` and
   `scenario.read_reflection` — 59 before this id, so this slice adds exactly one capability there);
   production composes **82** by the same arithmetic — 81 plus `activity.read`, whose `activity_api`
   dependency that composition already builds at :1517 for the mutation tools, and the `project_access`
   keyword this slice added is the same object its routes use. The AST dependency probe over the three
   call sites prints **35** keywords on production, **36** on preview and **13** on the connector, which
   is what the two figures above are made of. `activity.read` therefore behaves like `tracking.read`
   (present on preview and production, absent from the connector) rather than like `progress.read`.
   Re-measured on 2026-12-21 after the Workspace control room read: the connector still boots **54** and registers neither id, because `mcp_server_cli.py:452` hands `build_ai_action_tools` no workspace service and no `activity_api` at all — the composition is pinned absent by `test_the_connector_composes_no_workspace_read_and_says_nothing_about_it`, which reads that call site's keywords rather than trusting this sentence; the preview advertises **61**, counted out of `runtime.ai_tool_names` by a boot assertion that CI runs (`test_the_preview_advertises_the_workspace_read_and_none_with_the_flag_off`, 60 before this id and `()` with `CUBI_AI_ACTIONS_ENABLED` unset); production composes **83** by the same arithmetic — 82 plus `workspace.read`, whose `WorkspaceControlRoomReadService` that composition already builds at `deployment/production_runtime.py:1501` (re-read 2026-12-27; this paragraph said `:1495`, and the `workspace_read_service=workspace_read_service,` keyword it said `:1986` is at `:2006` — `:2003` is the comment above it) for the v2 control-room route and now hands to both surfaces, the builder call being the one at `:1924`, so the assistant and the window read one object. The same AST keyword probe prints **36** on production, **37** on preview and **13** on the connector (35 and 36 before this keyword). Preview is the composition that had to be chosen rather than inherited: it builds two control-room services over the same provider class — :2156 on `legacy_workspace_provider` (re-read 2026-12-27, :2135 when written), which is composed with no WBS or relationship repository, and :2170 on the canonical provider (:2149 then), which has both. `workspace_read_provider.py:235` picks the snapshot's `contract_version` by exactly that repository's presence, so the first answers `workspace-control-room-read.v1` with neither `wbs_nodes` nor `relationships` and the second answers `workspace-control-room-read.v2` with both, and the tool is wired to the :2170 object; `test_preview_gives_the_assistant_the_canonical_v2_service` reads the call site rather than trusting this sentence.
   Re-measured on 2026-12-21 after the Comparisons window read: the connector still boots **54** and registers
   nothing of this family, because `mcp_server_cli.py:452` hands `build_ai_action_tools` no `schedule_compare`
   — the keyword probe prints **13** as it did before this slice — while `mcp_server_cli.py:414` is the only
   place in the composition layer that hands the builder a `project_comparison`, so `project.comparison` is
   connector-only and `schedule.compare` is not. Both halves are read out of the AST by
   `test_the_connector_composes_no_comparison_read_and_says_nothing_about_it`. The preview advertises **62**,
   booted with `CUBI_AI_ACTIONS_ENABLED=1` and counted from `runtime.ai_tool_names` with no duplicate id
   (`test_the_difference_read_is_published_on_the_booted_catalog`, 61 before this id), and
   `test_the_flag_off_leaves_the_comparison_read_unadvertised` closes the same id back to `()` with the gate
   shut. Production stays **83**, because this family splits by store the way `progress.read` does:
   `deployment/production_runtime.py:1888` calls the window's own `compose_comparisons_service`, that helper
   answers `None` when the deployed Activity Master is the request-scoped Postgres proxy rather than a SQLite
   connection, and `:1855` then hands the builder `None`, so the routes and the id are absent together rather
   than one of them half-mounted on a store that cannot answer it
   (`test_the_compose_helper_says_no_to_a_surface_it_cannot_back`). The same keyword probe prints **37** on
   production and **38** on preview (36 and 37 before this keyword), and where the helper does answer —
   preview — one `ComparisonsService` object serves the window routes and the assistant id, which
   `test_the_deployed_runtime_hands_one_service_to_the_window_and_the_tool`,
   `test_preview_gives_the_assistant_the_window_service` and `test_the_window_mount_and_the_read_are_one_object`
   read out of those call sites and out of the booted runtime rather than restating this sentence.
   Both new claims are pinned by `tests/test_ai_action_activity_read_tools.py`
   (`test_the_read_is_registered_only_where_the_activity_api_reaches`, which also asserts the builder
   raises `AI_ACTION_TOOL_REGISTRY_EMPTY` when no dependency reaches it) and by the
   MCP composition suites the CI legs run.
   Re-measured on 2026-12-22 after the durable recalculation run write (`schedule.calculate`, the write
   half of that pair): the connector still boots **54** and still registers nothing of the schedule
   family, because `mcp_server_cli.py:452` hands `build_ai_action_tools` neither `schedule_compare` nor
   `schedule_calculate` — the keyword probe prints **13** as it did before this slice — and the id rides
   the `project.write` grant, which the per-account read bundle does not carry
   (`application/authorization.py:190-196`, the read bundle — three reads and no write — while
   `Permission.PROJECT_WRITE` joins that map one set later, at `:200` in the write bundle). The preview
   still advertises **62** with `schedule.compare` present and `schedule.calculate` absent, measured off
   `runtime.ai_tool_names` on a booted runtime: the preview passes neither a scheduling-job repository nor
   a runner to `build_project_lifecycle_wsgi_app`, so no `SchedulingJobAPI` exists for it to hand over.
   Production moves **83 → 84**, which makes this the first Table E id the *deployed* runtime composes
   alone — the mirror of the store split above, where the same runtime lost `schedule.compare` because its
   Activity Master is the Postgres proxy. It is composed through a holder, not a second object:
   `deployment/production_runtime.py:1907` builds an empty `SchedulingJobApiHolder`, `:1975` hands that
   holder to the builder, and `:2573` gives the lifecycle app
   `scheduling_job_api_sink=ai_scheduling_job_holder.adopt`, so the assistant submits through the very
   `SchedulingJobAPI` the `/api/v1/schedule/projects/<id>/jobs` routes answer from — one job register, one
   single-flight fingerprint, one calculation authority. The catalog is composed before the app, so the
   holder is empty when the id is advertised, and a surface that never fills it is answered by
   `AI_ACTION_SCHEDULE_CALCULATE_NOT_MOUNTED` rather than a run no worker will claim. All three claims are
   read out of the call sites by `tests/architecture/test_production_runtime_scheduling_job_wiring.py`
   (`test_the_deployed_runtime_fills_the_holder_the_catalog_reads`,
   `test_the_sink_hands_the_assistant_the_object_the_routes_answer_from`,
   `test_the_preview_and_connector_compose_no_durable_run_and_carry_no_write_id`) and the AST probe prints
   **39 / 39 / 14** on the cost tree — **38 / 38 / 13** before
   `cost.read`, which adds a keyword to all three legs, and 37 production beside 38 preview before
   `schedule.calculate`, whose keyword left the connector unchanged — while the Table E names tuple prints
   **25** ids, `ai_action_cost_tools.py` publishing a `COST_TOOL_NAMES` tuple for this read.
   Measured on 2026-12-22 over the cost roll-up slice, on the tree that merges `origin/main`. The
   connector boots **55** and advertises `cost.read`: `mcp_server_cli.py:362` hands the builder
   `cost=CostReadDependencies(...)`, and
   `test_the_connector_shares_its_risk_cost_api_with_the_assistant` shows that its `cost_api` is the very
   `CostAPI` the connector had already built for the risk tools' overrun figures — one object, one cost
   authority, no second store. The id therefore does not behave like `progress.read`, `tracking.read` or
   the two `schedule.*` ids, none of which the connector registers; it joins the document, audit and
   knowledge reads that do. The preview boots **63**, the id appearing once with no `None`-valued
   dependency behind it (`preview/runtime.py:2940`,
   `test_a_booted_preview_hands_one_cost_object_to_both_doors`), and production reaches **85** by the same
   arithmetic — 84 plus `cost.read`, from `ai_cost_dependencies` built at
   `deployment/production_runtime.py:1867` and handed to the builder at `:1979` — labelled keyword
   arithmetic rather than a boot, because this host has no Postgres DSN and the deployed runtime will not
   start without one. Registered on the connector is not the same as clicked through it: gap 2's
   `CAPABILITY-STATUS.md` threshold and gap 7 both still hold, which is why the row lands at WIRED_READ
   rather than LIVE_VERIFIED.
   Re-measured on 2026-12-22 after the risk register's two writes: the connector boots **57** — its
   stderr prints `cubi-mcp: 57 capabilities registered`, and the snapshot carries `risk.create` and
   `risk.update` once each beside the two reads, with `permission=project.write`, `side_effect=write`,
   `approval_mode=human`, `revision_required=True` and
   `service_binding=ai_action_runtime.propose:risk.create` / `…:risk.update`. The preview boots **65**
   (`runtime.ai_tool_names`, each risk id counted exactly once, `requires_human_approval` True on the two
   writes and False on the two reads). Production reaches **87** by the arithmetic above rather than by a
   boot, because this host has no Postgres DSN: the deployed runtime hands the same `risks` dependency bag
   to its one builder call (`production_runtime.py:1948`, dependencies built at `:1711`), and
   `build_risk_tools` returned four tools where it returned two
   (`ai_action_tool_registry.py:710-716` composes the family under a single `if risks is not None:` with no
   write filter), so 85 plus two. Both writes ride `project.write`, which the per-account read bundle does
   not carry (`application/authorization.py:190-196`), so the connector's per-account discovery arithmetic
   moves for one level only — gap 5 of `QODER-CONNECTION.md`.
   Re-measured again on 2026-12-23 after the family's destructive member: the connector boots **58** with all five risk ids present exactly once, and the delete contract reads `permission=project.write`, `side_effect=destructive`, `approval_mode=human`, `revision_required=True`, `service_binding=ai_action_runtime.propose:risk.delete`, `supported_hosts=('qoder', 'internal')` — the destructive class coming from `_SIDE_EFFECT_MAP` (`qoder_capability_registration.py:32-40`) rather than from anything this slice declared, which is why the boot's `side_effect` census is 48 none, 9 write, **1 destructive**: the connector gained a class, not a write. The preview boots **66**, measured by the census leg in `tests/test_ai_action_schedule_tools.py:784` rather than counted here. Production reaches **88** by the same arithmetic as the line above it — the deployed runtime calls the one builder that now answers five ids — and stays arithmetic, not a boot, for the same reason: no `P6_TEST_POSTGRES_DSN` on this host. The discovery pair, read out of `_LEVEL_PERMISSIONS` against the same 58 snapshot instead of off the prose, is **55 of 58** for a write-level member and **48 of 58** for a read-level one: the delete joins `risk.create` and `risk.update` in the read bundle's withheld set, so the denominator moved and the read numerator did not.

   Re-measured on 2026-12-28 for the contract-integrity unit, from one boot of both surfaces over a
   throwaway SQLite file (`PYTHONPATH=src py -3 tools/assistant_contract_integrity.py`, exit 0): the
   connector registers **70** — the same number its own stderr prints, `cubi-mcp: 70 capabilities
   registered over <tmp>/connector.db` — the preview answers **78** in `runtime.ai_action_tools`, and
   the two surfaces together ship **105** distinct ids, which is the universe every count, table and
   schema in this document is now measured against. The earlier figures in this item (47/49/73, then
   51/53/77 up through the 58/66/88 line above) were each true on their own tree and describe no
   current boot; they stay as history rather than being rewritten, and the sentence above them that
   counted 47/49/73 ids is superseded by this one. Of the 105, **37** declare a side effect (32
   `write`, 5 `destructive`); all 37 carry `approval_mode = human` and `revision_required = True` and
   none advertises `idempotent = True`, which `tests/test_ai_action_idempotency_contract.py` now
   asserts from the booted contracts instead of from this sentence, and the remaining 68 are reads
   that carry `idempotent = True` with `approval_mode = none`. The handler-tier split of those 37 is
   `store` 14, `threaded` 14, `none` 9 — see the `_tool_to_contract` comment for what each tier means
   and why the connector's fresh key per `tools/call` makes all three unreachable as a replay
   guarantee. The nine `none` ids are named — `change.draft_request`, `coaching.progress_record`,
   `coaching.session_start`, `compliance.run_checks`, `field.log_event`, `form_clone`, `form_workflow`,
   `global_change.execute`, `report.run` — and `tests/test_ai_action_idempotency_contract.py` now pins
   both that 14/14/9 split and that exact nine, so a write whose handler silently gains or loses its
   durable store call moves a tier it can no longer drift past unnoticed. Production's figure is **not** re-measured here and stays arithmetic: the deployed
   composition needs Postgres-only repositories and no `P6_TEST_POSTGRES_DSN` exists on this host, so
   the third number remains BLOCKED rather than restated.
   The arithmetic is no longer only prose. [tests/architecture/test_assistant_surface_census.py](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/tests/architecture/test_assistant_surface_census.py)
   pins **78 / 70 / 105**, pins *what the differences are made of* — all 27 connector-only ids are
   `form_*` or `project.comparison`, and no preview-only id is a form id — pins that every advertised
   contract's `service_binding` names `ai_action_runtime.<verb>:<its own id>`, which is §2's
   no-parallel-engine rule read off the registry rather than asserted about it, and pins the gated set to
   be exactly the 37 write-class ids. The schedule family's absence is proved to be composition rather
   than absence by passing `schedule_calculate=ScheduleCalculateDependencies(holder=...)` to the same
   builder and watching `schedule.calculate`, `schedule.job_status` and `schedule.job_result` arrive —
   the three ids the witness recorded and this document names in Table D, and which no bootable surface
   advertises. The deployed HTTP transport's own set is pinned where it can actually be booted, in
   `tests/test_mcp_http_production_composition.py`: a real `tools/list` over the WSGI app answers
   **27** names — 26 of them catalogued ids plus the transport's own `cubi_project_select`, which is not
   an AI action and has no measured answer shape — of which exactly six are writes
   (`form_create`, `form_update`, `form_clone`, `form_publish`, `form_submission_write`, `form_workflow`),
   each `approval_mode = human` and `idempotent = False`, and no read in that set carries a gate.
7. **Table D rows are Unit-and-registration evidence only.** The schedule tools execute through the
   runtime calling convention in their own test modules; none has been invoked through a connector or
   clicked inside Qoder Desktop, so none can be `LIVE_VERIFIED`. The seven `report.*` rows are the
   exception on the connector leg — they are proven over the transport a Qoder session uses, with
   persistence and read-back — and still carry no browser or deployed-runtime evidence, which is why
   they are `WIRED_READ`/`WIRED_WRITE` rather than `LIVE_VERIFIED`.
8. **Approval on the connector path was the host's consent, not CUBI's proposal workflow — closed
   2026-12-28.**
   `_make_executor` in
   [qoder_capability_registration.py:441](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/qoder_capability_registration.py#L441)
   (the `AIActionProposal` construction, which this unit's §2.B block in `_tool_to_contract` pushed from
   :392 and whose §10/§11 gate block pushed to :441; the `def` itself was :392 on that head, :312 on `26225e172` and :290 on the merge-base, where this
   citation read 223 and had already drifted. Re-read 2026-12-27 by printing each line: the `def` has moved
   322 → 330 → 343 → 356 → 364 across the risk, decision, expense, issue and job-read slices, and to :392
   in the contract-integrity slice, whose measured-output-contract block added twenty-five lines at :323 and
   twenty-eight net across the module — each one
   adding rows to a table above it in this module — and the proposal construction rides twenty-eight lines
   behind it at every step, so the `:367` this paragraph carried and the `:318` beside it were true on the
   tree that wrote them and on no tree since. Verified on that SHA by printing both lines: `:392` is
   `def _make_executor(tool: AIActionToolDefinition) -> CapabilityExecutor:`, `:420` is
   `proposal = AIActionProposal(`.)
   built an `AIActionProposal` from the principal and called `tool.execute` immediately. The anchors moved
   again with this slice's §2.B and §10/§11 blocks, re-read the same way on this head:
   `:402` is `def _make_executor(`, `:441` is `proposal = AIActionProposal(`, `:459` is
   `def _gated_executor(` and `:474` is `if approval_gate is None:`. The Gateway
   validates `approval_mode == "human"` at registration time only — `CapabilityContract.validate`
   ([ai_gateway.py:262](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_gateway.py#L262))
   rejects a `destructive` or `write` contract whose approval mode is not `human` (`:263`, `:265`) and
   demands the `ai_action_runtime.propose:` binding (`:269`); that part is unchanged, and what this slice
   added is the invoke path that re-reads it.
   Measured consequence, true until this slice: `report.run`, which declares `requires_human_approval=True`, stored its run
   through `tools/call` with no CUBI approval step, and the same bridge is what executes
   `global_change.execute` for a Qoder session.

**Closed on this head, and the second of the two ways out is what was built.** `register_tools_as_capabilities`
now takes an `approval_gate`, and a tool that declares `requires_human_approval=True` is bridged through
[`_gated_executor`](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/qoder_capability_registration.py#L459)
instead of `_make_executor`, so the write reaches
[`HostedWriteApprovalGate`](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/qoder_hosted_approval.py)
rather than the handler. What the gate does is the approval the §10/§11 brief asks for, and none of it is
a client-side flag:

* The call is turned into a proposal whose **intent digest** binds tenant, project, subject, tool name,
  action, project revision and the canonical JSON of the validated payload. The digest doubles as the
  proposal's `idempotency_key`, so an approval names one operation on one revision with one argument
  set — change any of them and the digest changes, which the connector reports as
  `AI_ACTION_APPROVAL_MISMATCHED`.
* The `params._meta["io.cubi/approval"]` a host may send is only a *reference* to a decision record the
  server holds. Nothing on the MCP surface can record a decision: there is no `decide` tool, and the
  human route (`POST /api/projects/<pid>/ai/actions/proposals/<id>/decision`) is the only writer. So a
  model cannot approve what it proposed, and an approval it fabricated resolves to
  `AI_ACTION_PROPOSAL_NOT_FOUND`.
* Redemption re-checks on the server: the record must be `approved`, unexpired (`AI_ACTION_APPROVAL_EXPIRED`),
  unconsumed (`AI_ACTION_APPROVAL_ALREADY_CONSUMED`) and decided by an actor **distinct** from the
  principal making the call — `AI_ACTION_SELF_APPROVAL_FORBIDDEN` when a composition sets
  `allow_self_approval=False` and the decider is the proposer, and the connector's own composition is
  that one ([mcp_server_cli.py:515](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/mcp_server_cli.py#L515));
  `AI_ACTION_APPROVAL_ACTOR_NOT_DISTINCT` covers a decider who stopped being a distinct member.
* A write before a decision answers with the pending envelope (`proposal_id`, `status`, `expires_at`,
  the digest) and **zero** durable effect, and the envelope's keys are part of the advertised contract
  so the gateway can validate it. Repeating the call while it is pending coalesces onto the same
  proposal instead of stacking duplicates; replaying a landed write returns the stored result.
* A composition that registers a write and forgets the gate does not fall back to the old bypass:
  invoking it raises `AI_ACTION_APPROVAL_SURFACE_UNAVAILABLE`
  ([qoder_capability_registration.py:474](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/qoder_capability_registration.py#L474)).
  Reads are untouched — no gate, no proposal, same answers as before this slice.

Proof, all three compositions and the reverse direction: `tests/test_hosted_write_approval.py` (24 legs
over the real `gateway.invoke` seam → composed executor → gate → `AIActionRuntime` → counting handler,
with the connector's own `_meta` binding and its fresh `mcp-<uuid>` transport key per call),
`tests/test_mcp_http_production_composition.py` (27+1 legs inside the real WSGI stack: a `form_create`
`tools/call` leaves `form_template_head` empty until a second account decides, then one row and five
`succeeded` journal claims), `tests/test_mcp_server_composition.py` — four of its 19 legs exercise the
same gate through the stdio transport Qoder launches, where `form_create` and `report.run` go
pending → decided by a second subject → redeemed, the spent approval is refused by name, and the
`form_template_head` / `project_report_run` counts are read at every step. Control: wiring
`approval_gate=None` ([mcp_server_cli.py:520](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/mcp_server_cli.py#L520))
into `_compose` turns all four of those legs red with
`AI_ACTION_APPROVAL_SURFACE_UNAVAILABLE` and leaves the fifteen read legs green, which is the pair of
results that makes the legs evidence rather than ceremony. The deployment composition, and the four
agent tools that declare
`requires_human_approval=True` and are gated by the same call. `tests/architecture/test_assistant_surface_census.py`
pins the shape of it: the set of contracts marked `approval_mode = human` is *exactly* the 37
write-class ids, with no read carrying a gate and no write escaping one.

Still open, and named rather than glossed: the gate reads the proposal store of the composition that
built it. A deployment that gives the connector a separate `CUBI_MCP_DB` from the app's own store has a
gate that cannot see a decision made in the window, and that is a configuration the owner has to
choose — either one shared store or an explicit statement that the connector's writes are
connector-local. The Postgres legs of the gate are BLOCKED on this host for the same reason as the
production count above: no `P6_TEST_POSTGRES_DSN`. The second open item is operational, not contractual:
with `allow_self_approval=False` and no `decide` tool on the MCP surface, a deployment that has one
CUBI account cannot land a connector write at all — the proposal stays pending forever unless a
*second* account (or the platform's own review surface) decides it. Solo operators therefore see a
behaviour change on exactly the 37 write-class ids, and reads are unaffected; that is the price of a
gate that a model cannot approve, and it is why the three composition legs that used to assert an
immediate write were rewritten to the propose/decide/redeem flow instead of the gate being loosened.
9. **A service `ValueError` inside the report API cannot be serialised.** `ReportApplicationService.error_dto`
   maps an unexpected `ValueError` to `persistence_error("REPORT_INTERNAL_ERROR", "")`, and `APIError.validate()`
   rejects the empty message with `INVALID_API_ERROR_MESSAGE`, so the refusal escapes `ReportAPI` as an
   exception instead of arriving as a contract error. Reached in unit work through a bad project level;
   not fixed here because the same envelope is shared with the web routes. Named, with the two options on
   the table: give `error_dto` a non-empty fallback message, or let `APIError` default its text.
10. **A verb-first sentence about the Update Progress dialog does not reach `progress.read`.** "update
    progress" is decided by its verb, so the engine answers `AMBIGUOUS` with `/activity.update` and
    `/relationship.update` — identically with and without the pair registered, measured over the 17-tool
    registry. Every noun-led phrasing works in all ten languages ("show the progress state",
    `نمایش وضعیت پیشرفت`, `Fortschrittsstatus anzeigen`), and a bare `progress` resolves. The remedy is an
    exact-phrase priority in the engine, which would move other families' answers too, so it is left as
    engine work with its own cost rather than dodged by renaming the concept away from the dialog's name.
    Pinned by `test_an_ambiguously_verbed_request_keeps_the_answer_it_had_before_the_pair`.
11. **Registering the grid gives the word "compare" a second owner, and three engine gaps came with
    it.** Measured over the booted 62-id preview catalog, eight of ten languages still route a bid
    question to `procurement.bid_compare` when the sentence names bids (`compare the bids`,
    `مقایسه پیشنهادهای خرید`, `बोली की तुलना करें`, …) — the assistant asks that command for its
    `rfq_id` and never invents a reflection. Chinese `比较报价` and Arabic `مقارنة العروض` — "compare the
    quotes", with no word for the *thing* compared — answer `AMBIGUOUS` with exactly
    `/procurement.bid_compare` and `/schedule.compare`. That is the honest cost of an id whose segment
    carries the verb: `SEGMENT_VERBS["compare"]` gives every such id the compare verb regardless of its
    hint row, and attribution was measured, not assumed — removing the `schedule_difference` concept
    leaves the clarification, removing the `TOOL_HINTS` row leaves it, and removing only one of the two
    Chinese or Arabic aliases leaves it, so no single published spelling causes it and no alias removal
    cures it. The engine-side remedy is the same exact-phrase priority gap 10 names. Pinned by
    `test_a_bare_compare_word_asks_which_comparison_read_it_means` and
    `test_the_bid_family_keeps_the_question_that_names_its_own_subject`.
    Three further gaps are the intent engine's, not this read's, and each is pinned by the test that
    states it: the grouping vocabulary is not bound from prose (`…grouped by WBS` still reads the
    ungrouped grid — `test_the_group_by_knob_is_not_bound_by_a_phrase`); the History label binds its mode
    in English only, so the Persian «تاریخچه…» reads the live look instead, and on the full catalog that
    word also pulls `/audit.read` and `/change.history.read` into a clarification
    (`test_the_history_word_binds_the_history_mode`); and `اعرض جدول الفرق لـ RPS-01` is Arabic script the
    detector labels Persian, so the answer arrives in Persian
    (`DIFFERENCE_ANSWER_LANGUAGE` in the language suite records it as measured behaviour).

12. **An agglutinative accusative on the head word is peeled since 2026-12-30; the prose category is still open.** `proje giderlerini göster` ("show the project's expenses") answers `cost.read`. It did not until this mission's U1 slice: `resolver.py:223` kept the exact concept hits whenever there were any, «proje» is exact, so the inexact expense noun was dropped from the understood request before any tool was scored — the read lost both its concept (+4) and its subject (+6) and sat below the tie line rather than on it. The remedy is the one the pinned gap named: `ConceptHit.peeled` marks a hit whose written word lands on an indexed head word once real inflectional suffixes are removed, and the resolver keeps that tier beside the exact one. A compound half (the German stopword «des» naming half a term) and a fuzzy edit are not peels, so they keep yielding exactly as before — measured, not assumed: every de/es/fa winner is byte-identical across the mutant legs of `test_all_three_annotations_carry_the_expense_routing`, which now also record the two ways the hypothetical annotation-removals moved: with `TOOL_SUBJECTS` or the concept gone, Turkish answers `schedule.health_summary` — the peeled «rapor» concept survives the removal and the description claims it — where it used to tie at `AMBIGUOUS`. `test_the_turkish_accusative_of_the_head_word_routes` pins the released behaviour: accusative alone, accusative beside «proje», and the compound with «raporunu» all reach the read. What remains open in this gap is the smaller half: a category named in prose ("travel expenses") is not bound into `category`, so the answer is the unfiltered page — `test_a_category_named_in_prose_is_not_bound_as_a_filter` records it as behaviour, and the tool's own `category_vocabulary` field is what lets a caller see that a typo'd category matched nothing rather than that the project holds no such cost.

13. **The risk writes reach the register in six languages and lose the tie in three.** Mounting
    `risk.create` changes what the engine can answer, and the family's tests pin the split as measured
    (`tests/test_intelligence_language_engine.py`, the `RISK_CREATE_OUTCOMES` table). Persian, German,
    Spanish, Russian, Chinese and English get the write far enough that the engine asks for its
    required fields in the user's own language — «I need more information to run risk.create…» —
    which is the correct outcome, because a proposal with no title and no rating cannot be prepared.
    Arabic asks between five commands and names `/risk.create` as one of them. English did not until
    2026-12-23: `risk` is itself an `analyze` cue in `ACTION_TERMS`, so `risk.identify` scored the same
    27 as `risk.create` on "add a new risk RK-LOFT to the register", and the tie was decided by which
    candidate can run. The read requires nothing and the write requires eight fields, so the read was
    the single runnable leader and the user was handed a risk analysis they had not asked for.

    That step is now preceded by a second one in `resolve_request` (`resolver.py:900-913`): a tie the
    intent scores cannot separate is decided by the required slots the sentence itself fills, and only
    by an exact, unique maximum. "add a new risk RK-LOFT" fills `risk_id`, which only the write wants,
    so the engine asks the write for its seven remaining fields rather than answering with the read
    (`test_the_id_the_sentence_names_is_the_command_it_is_asked_about`, and
    `test_it_is_the_slot_rule_that_moves_english_and_not_the_wording` runs the replaced rule over the
    same sentence to show the two disagree). The rule may re-point a question; it may not pick a
    command to run, so it applies only to a candidate that still has gaps (`resolver.py:909`). That
    limit is measured rather than stylistic: the same step without that limit — an earlier shape of this
    very unit, kept in the tree only long enough to print it — resolved
    "update risk RK-CRANE impact to 4 revision 2" as `/risk.update` with `expected_revision` 4 and
    `impact` 2 — the sentence's two numbers transposed, through a validator that can only see that a
    patch exists — where the shipped rule answers `AMBIGUOUS` with both ids
    (`test_a_tie_the_slots_cannot_settle_is_never_answered_with_a_mutation`). Blast radius, read on the
    unchanged suite before any table moved: **3 failed, 483 passed of 486**. Two of the three are this
    gap closing; the third is a schedule mutant arm where fa and ar stop answering
    `schedule.health_summary` and start asking `evm.summary` for `currency` and `data_date` — same
    mutant, same nine red ids, a question in place of a wrong command. Nothing in `cost.read`,
    `schedule.*` or the progress routing changed answer, which is the reason the tie-break could be
    attempted at all.

    What stays open is the rest of the family's own cause. Turkish, French and Hindi say *add a risk*
    with no id, so there is no supplied slot to count and the runnability rule (`resolver.py:915-925`)
    hands their tie back to `risk.identify`; the lever there is the `risk`-as-`analyze` cue in
    `ACTION_TERMS`, not a slot count. The update half moved on 2026-12-30, in two steps. English went
    first: the one update sentence that names a field ("update risk RK-CRANE impact to 4") no longer ties
    at 27, and it turned out the tie was the symptom: measured before the fix, the sentence's «4» landed on `expected_revision` (a slot with no concept of its own,
    walking before `impact` in schema order) while `impact` stayed unset, so the write looked runnable
    with a revision nobody stated. The named-field pass in `_payload_for` (`resolver.py:687-744`) gives a
    number written after a named numeric field to that field first; the write now keeps exactly the one
    gap the sentence never filled and English reaches `/risk.update`'s own `MISSING_PARAMETERS` question.
    The *close* half — nine of the ten update sentences say *close*, and until cycle 6 no row in
    `ACTION_TERMS` mapped *close* to `update` — closed on 2026-12-30: mounting the typed close cue on the
    `update` row (en `close`, fa `ببند`, tr `kapat`, fr `clôture`, de `schließen`, es `cierra`, ru `закрой`,
    zh `关闭`, hi `बंद`) sends nine of the ten update sentences to `/risk.update`'s own `MISSING_PARAMETERS`
    question too. The six that state the verb alone lead past the reads; French and Hindi tie it with
    `risk.identify` and the supplied-slot rule points the question at the write. Arabic is left out on
    purpose: mounting `أغلق` turns the clean `NO_MATCH` into a four-way ambiguity among the writes that
    never settles on `risk.update`, so it stays the one documented miss. The mount is load-bearing —
    deleting a single cue is the mutant `test_the_written_cue_is_what_moves_the_persian_leg` runs, and it
    drops Persian back to the read tie it pinned before this cycle. Only the create tie in Turkish, French
    and Hindi still stands open in this gap, and its lever is the `risk`-as-`analyze` cue, not a close word.
    Fully-filled ties are untouched and still refuse mutation: "…impact to 4 revision 2" lands 4 and 2
    where the sentence put them — no transposition — and still answers `AMBIGUOUS`. Pinned by
    `test_a_create_sentence_that_names_no_id_still_answers_the_analyze_read`,
    `test_the_word_close_now_opens_the_update_write`, `test_the_written_cue_is_what_moves_the_persian_leg`,
    `test_the_english_field_sentence_reaches_the_writes_own_question` and
    `test_a_tie_the_slots_cannot_settle_is_never_answered_with_a_mutation`, which now also asserts the
    extraction directly through `_payload_for`. One measured limit, recorded in the pass's own comment:
    when two named fields could claim the same number, schema order decides, not proximity.
    Cycle 7 (2026-12-30) carried the same cue-plus-unique-concept lever to a different id. `issue.comment`
    was the one write in the project-issue family no sentence could reach: no language said *comment* as an
    `update` cue, so the action filter dropped the write and "comment on issue ENG-12" tied among the three
    issue reads. Mounting the typed comment cue on the `update` row (en `comment`, fa `کامنت`, ar `تعليق`,
    tr `yorum`, fr `commentaire`, de `kommentar`, es `comentario`, ru `комментарий`, zh `评论`, hi `टिप्पणी`)
    beside a new `comment` concept carried only by the write's own id segment — the siblings `issue.update`,
    `issue.read` and `issue.history` fold to their own segment concepts and `lookup_term` is exact, so
    nothing borrows `comment` — sends all ten languages, Arabic included where the concept settles the tie that kept `أغلق`
    off the close row, to `/issue.comment`'s own `MISSING_PARAMETERS` question for `comment` and
    `expected_revision`, offering no options and beating the `create` cue that "add a comment" also lends.
    The mount is load-bearing: deleting the fa cue is the mutant `test_the_comment_cue_is_what_moves_the_persian_leg`
    runs, which drops the sentence onto `issue.delete` — the stray `delete` cue survives, the `comment` slot
    does not. Pinned by `test_the_comment_family_reaches_the_write_own_question` (ten legs),
    `test_the_word_comment_now_opens_the_issue_write` (the ten-answer count) and that mutant. The remaining
    issue reads (`issue.history`) still tie among themselves by design, as the knowledge-family reads do.
14. **A `TOOL_HINTS` row for the two writes was mounted, measured and removed.** The verbs are already
    in the signature: `tool_signature` appends `_VERB_OF_REGISTRY_ACTION.get(action, "read")` for every
    tool (`lexicon.py:1006`), the registry actions are `create` and `update`, the `risk` concept arrives
    through the `SEGMENT_CONCEPTS` fallback (`:1001`), and the +6 subject bonus is derived from the tool's
    own name in `_subject_concepts` (`resolver.py:259-265`) rather than from either annotation table.
    Measured: adding
    both rows changed no status, code, command or payload across the twenty family sentences, so
    `lexicon.py` carries no risk row and `test_a_hint_row_for_the_writes_would_change_nothing` keeps that
    finding alive as a mutant rather than as a sentence. This is the inverse of gap 12's cost rows, which
    are load-bearing and stay.
15. **A decision that loses its UPDATE is still reported as a success by the plane.** The store writes
    the approval with `UPDATE ... AND revision=?` (`enterprise_workbench_http.py:624-636`) and discards
    the cursor, so a concurrent bump between its read and its write leaves the decision row, the
    idempotency row and the audit entry committed while the approval keeps its old status and revision —
    and the route answers `201, {"decision": decision}` (:918) from the decision row alone.
    `decision.record` cannot inherit that claim: it re-reads the approval and refuses with
    `DECISION_STATUS_READ_BACK_FAILED` (`ai_action_decision_tools.py:432`), and
    `test_a_lost_update_under_the_store_is_caught_by_the_read_back` plants exactly the swallowing store,
    asserts the refusal, and asserts the orphan decision row is still on the register afterwards — which
    is what makes it a plane bug rather than a tool bug. The repair is a `rowcount == 0` raise inside
    `record_decision`; it stays out of this slice because the slice mounts a door to the plane, and a
    store whose semantics move takes its deployed contract with it.
16. **The archived *Approve*/*Reject* verbs route to `report.run`, not to `decision.record`.** Measured
    over all six arms — published, the read hinted as `read`, the write hinted as `create`, as `update`,
    as `analyze`, then both ids hinted together — every one of the seven write sentences printed the
    same outcome in every arm: "approve this timesheet", "reject the timesheet for week 50" and their
    Persian, Turkish, German and French twins all answer `MISSING_PARAMETERS` for **`report.run`**
    ("I need more information to run report.run. Please provide these parameters: report_id.") and the
    Arabic one answers `NO_MATCH`. So the sentence Help teaches the operator to say runs a report, and
    the decision write is reachable by name (`/decision.record`) and from the read-side phrasing —
    Persian "سوابق تصمیم این درخواست تأیید را نشان بده" narrows to exactly the two ids — not by the
    verb. The lever is the archived-verb table rather than the annotation table, the same finding gap 14
    records for the risk writes, and it belongs to a routing slice; the write therefore ships with 16
    open, and the leg that asserts `"decision.record" not in write.message` keeps the gap visible
    instead of smoothed over.
17. **`decisions()` is keyed by tenant and approval alone, and it asks once per row.** `.decisions`
    (`enterprise_workbench_http.py:659-665`) selects decision ids for `(tenant_id, approval_id)` and then
    calls `_decision` per row, so a trail of N decisions costs N+1 statements; the table has no project
    column at all — its primary key is `(tenant_id, approval_id, decision_id)` — which is why
    `decision.read` narrows through the approval's own `project_id` (`_scoped_to_project`,
    `ai_action_decision_tools.py:221`) instead of filtering in SQL. The envelope is unaffected, because
    the tool refuses before it lists. What stays open is the shape a busy tenant pays for, and the
    absence of any project-scoped index over the trail.
18. **The overallocated question reached the read that computes it — closed 2026-12-30.**
    "which resources are overallocated?" stated no spelling the vocabulary owned: *overallocated* and
    *overallocation* matched nothing, so the sentence scored on the bare `resource` noun alone and the
    trio `resource.capacity` / `resource.check_availability` / `resource.leveling` tied at 25 — pinned
    at the time as `AMBIGUOUS`, a clarification between three reads where only one holds the answer.
    The answer lives in exactly one envelope: `resource.check_availability` is the only registered tool
    whose output carries the `overallocated` field (`ai_action_read_tools.py:1400`). Two annotations
    close it. The two English spellings joined the `resource_availability` concept
    (`concepts.py:519-537`), and `TOOL_SUBJECTS` named `resource_availability` as
    `resource.check_availability`'s own subject (`lexicon.py:374-385`). Measured between those two
    states, and it is why both are needed: with the spellings alone the two availability reads tie at 29
    — `resource.capacity` reaches the concept through its own `TOOL_HINTS` row — and
    the runnable-unique rule (`resolver.py:915-925`) runs the gap-free capacity profile silently, a
    wrong command rather than an ask; with the subject row the availability read leads alone at 35 and
    asks its own `MISSING_PARAMETERS` question for `start_date` and `end_date`. Deleting either half
    returns the sentence to its predecessor's shape — without the spellings the 25-tie asks which of
    three, without the subject row the profile runs unasked. Re-pinned as the leg inside
    `test_the_expense_read_leaves_other_questions_with_their_own_tools`, whose neighbour grid moved
    nowhere else: the cost lane, the schedule reads and the trio sentences for *overloaded* and bare
    *resources* keep their status, code and option sets across the nineteen-sentence grid. One unpinned
    improvement came with it: "is R-9 free
    tomorrow?" left a four-way `AMBIGUOUS` and resolves to `resource.check_availability` outright.

## Re-deriving this file

```bash
cd "D:/CUBI/Documents/GitHub/consttruction-pm-platform"

# Any clone answers these numbers, but only a checkout that is on `main` and clean: a sibling
# clone parked on a feature branch reports that branch's tool set. The 2026-12-21 re-derivation ran
# in this line's clone (D:/CUBI/Documents/GitHub/cubi-assistant-documents) after merging `main`.

# Table D: the tools the assistant composition actually registers.
PYTHONPATH=src CUBI_AI_ACTIONS_ENABLED=1 py -3 -c "import tempfile; from pathlib import Path; from construction_pm.preview.runtime import open_preview_runtime; rt = open_preview_runtime(Path(tempfile.mkdtemp()) / 'p.db', reset=True); print(len(rt.ai_tool_names)); print(sorted(rt.ai_tool_names)); rt.close()"

# Tables A-C: the connector surface a Qoder plugin launches.
PYTHONPATH=src py -3 -m pytest tests/test_mcp_server_composition.py tests/test_mcp_http_production_composition.py -q

# The project-issue family: the seven ids, and the three surfaces that must carry them -- the stdio
# connector's real ``main()``, a booted preview with the assistant flag both ways, and the holder/adopt
# wiring of the preview and the deployed runtime, with its mutation controls.
PYTHONPATH=src py -3 -X utf8 -m pytest tests/test_ai_action_issue_tools.py tests/architecture/test_production_runtime_issue_wiring.py tests/test_mcp_server_lazy_composition.py -q
PYTHONPATH=src py -3 -c "from construction_pm.ai_action_issue_tools import ISSUE_TOOL_NAMES as n; print(len(n)); print(sorted(n))"

# Table A′: the form tool ids the connector composes (26 today), straight from the registry module.
PYTHONPATH=src py -3 -c "from construction_pm.ai_action_form_tools import FORM_TOOL_NAMES as n; print(len(n)); print(sorted(n))"

# The report ids, and the connector's registration count and per-account discovery count.
PYTHONPATH=src py -3 -c "from construction_pm.ai_action_report_intelligence_tools import REPORT_TOOL_NAMES as n; print(len(n)); print(sorted(n))"
PYTHONPATH=src py -3 -m pytest tests/test_mcp_server_composition.py -q

# Table E: the capability families, straight from the modules that build them
# (five delivered 2026-12-16/18, the Work Products and Documents family and audit.read added 2026-12-20,
# the knowledge corpus family the same day, the progress pair 2026-12-21, `schedule.compare` the same day
# and `schedule.calculate` on 2026-12-22, and the seven `issue.*` ids on 2026-12-26). Read off this union the
# list prints **34** ids; drop the issue import and it prints 27, which is the figure the record before this
# one could honestly quote. `workspace.read`, `activity.read`, `decision.read` and `decision.record` are the
# rows this one-liner cannot print, because those four tools live in modules that publish no *_TOOL_NAMES
# tuple for them — the Activity Table note below covers the same shape — while the three `expense.*` ids do
# have `EXPENSE_TOOL_NAMES` in their module and are simply not imported on this line).
# The Activity Table read is not in this one-liner: ai_action_activity_tools.py publishes no
# *_TOOL_NAMES tuple (its tools are built one by one, and __all__ lists the builders), so
# `activity.read` is pinned by the boot counts and the anchor sweep below, not by a names list.
PYTHONPATH=src py -3 -c "from construction_pm.ai_action_compliance_tools import COMPLIANCE_TOOL_NAMES as a; from construction_pm.ai_action_risk_tools import RISK_TOOL_NAMES as r; from construction_pm.ai_action_coaching_tools import COACHING_TOOL_NAMES as c; from construction_pm.ai_action_bid_tools import BID_TOOL_NAMES as b; from construction_pm.ai_action_team_tools import TEAM_TOOL_NAMES as t; from construction_pm.ai_action_document_tools import DOCUMENT_TOOL_NAMES as d; from construction_pm.ai_action_audit_tools import AUDIT_TOOL_NAMES as u; from construction_pm.ai_action_knowledge_tools import KNOWLEDGE_TOOL_NAMES as k; from construction_pm.ai_action_progress_tools import PROGRESS_TOOL_NAMES as p; from construction_pm.ai_action_schedule_tools import SCHEDULE_COMPARE_TOOL_NAMES as s, SCHEDULE_CALCULATE_TOOL_NAMES as x; from construction_pm.ai_action_issue_tools import ISSUE_TOOL_NAMES as j; ids=sorted([*a,*r,*c,*b,*t,*d,*u,*k,*p,*s,*x,*j]); print(len(ids)); print(ids)"

# The Comparisons window read's routing: 33 ids on the language file plus 17 on the shipped catalog
# (both selectors below), and the five mutants of the family section — hint row dropped (9 of the 10
# routing ids red), concept removed with all three tables and five caches rebuilt (the same 9 red, the
# joint mutant identical, `_TERM_INDEX` alone leaving the signature falsely intact), the dropped Persian
# alias re-published (1 red), and the preview `schedule_compare` keyword removed (27 red across the three
# schedule suites). Each restores its file byte-for-byte, hash-pinned before and after.
PYTHONPATH=src CUBI_AI_ACTIONS_ENABLED=1 py -3 -m pytest tests/test_intelligence_language_engine.py -k "schedule_difference or difference_answer or difference_request or history_word or unnumbered_run or group_by_knob or both_annotations or difference_concept or window_noun or comparison_alias or difference_read_leaves or difference_is_annotated" -q
PYTHONPATH=src CUBI_AI_ACTIONS_ENABLED=1 py -3 -m pytest tests/test_ai_action_schedule_tools.py -k "catalog or bid_family or bare_compare or baseline_comparison or generic_comparison" -q
PYTHONPATH=src py -3 -m pytest tests/architecture/test_production_runtime_schedule_wiring.py -q

# The durable recalculation run write: 88 ids on the language file when this section was written (the CALC
# section of the then-402-id module); re-read 2026-12-27 the same selector collects 94 of 489, the file having
# grown past the figure rather than the selector having widened. 20 on the tool module and 10 on the wiring
# module. The six mutants of the family section above — concept id
# renamed (24 of the 88 red), hint row dropped (23), the two together (25), the English alias published as
# "recalculation run" (5, including the grid's run-number leg), the payload refusal removed (1 of 20) and the
# lifecycle sink removed (1 of 9 then, 1 of 10 on 2026-12-27 with this family's tenth leg green — it adopts its
# own holder, so only the leg that reads the deployed call site can fail). Each restores its file byte-for-byte, hash-pinned before and after, and the
# tree is clean of mutant residue afterwards.
PYTHONPATH=src CUBI_AI_ACTIONS_ENABLED=1 py -3 -m pytest tests/test_intelligence_language_engine.py -k "recalculation_request or second_spelling or calculate_answer_survives or both_annotations or run_concept or english_routes or question_about_a_calculation or run_vocabulary or bare_calculation or read_only_session or run_leaves or recompute_imperatives or run_is_annotated" -q
PYTHONPATH=src py -3 -m pytest tests/test_ai_action_schedule_calculate_tools.py tests/architecture/test_production_runtime_scheduling_job_wiring.py -q
PYTHONPATH=src py -3 -m pytest tests/architecture/test_ai_action_tool_contracts.py tests/test_ai_action_tool_registry.py -q

# The two reads of that run: 28 legs on the family module and 10 on the wiring module, the 25 contracts
# above, and the two language legs — the one this family added, which records the routing gap instead of
# closing it, and the tie-line leg its new read moved. The catalog figures (connector 70 with no schedule
# id, preview 78 with neither read, deployed 102 by the keyword arithmetic) come from the AST probe and the
# two boot one-liners above, not from this sentence.
PYTHONPATH=src py -3 -X utf8 -m pytest tests/test_ai_action_schedule_job_read_tools.py tests/architecture/test_production_runtime_scheduling_job_wiring.py -q
PYTHONPATH=src CUBI_AI_ACTIONS_ENABLED=1 py -3 -X utf8 -m pytest tests/test_intelligence_language_engine.py -k "job_reads_are_offered or turkish_accusative" -q
PYTHONPATH=src py -3 -X utf8 tools/assistant_audit_matrix.py --ids --cites

# And the coordinates in this file itself, which the matrix instrument does not read: 133 link coordinates
# must each be a line this checkout has and not a blank one, each visible `:N` must equal its `#LN`, and the
# bare continuations are printed for inspection only. Exit 0 is the whole claim; the four mutants of the
# anchors cell above are what says the legs are not decorative.
PYTHONPATH=src py -3 -X utf8 tools/registry_citation_census.py

# The approval-decision pair: 34 legs on the family module, the two gateway contracts, the connector and
# preview boots that register them, and the vocabulary measurement that left TOOL_HINTS at 50 rows.
PYTHONPATH=src py -3 -X utf8 -m pytest tests/test_ai_action_decision_tools.py -q
PYTHONPATH=src py -3 -X utf8 -c "import os, sqlite3, tempfile, collections
from pathlib import Path
os.environ['CUBI_MCP_DB']=str(Path(tempfile.mkdtemp())/'c.db')
import construction_pm.mcp_server_cli as cli
seen={}
def loop(factory, cfg=None, **kw):
    # Since the handshake-only boot, ``main()`` hands the loop ``_compose`` rather than a built
    # gateway, so the census resolves the bundle the way ``MCPServer._resolve_connector`` does.
    bundle = factory() if callable(factory) else {'gateway': factory}
    seen.update(tools=tuple(bundle['gateway'].registry.snapshot()))
cli.run_mcp_server = loop
cli.main()
print('connector', len(seen['tools']), dict(collections.Counter(c.side_effect for c in seen['tools'])))
print(sorted(c.capability_id for c in seen['tools'] if c.capability_id.startswith('decision.')))"

# The six vocabulary arms that decided no TOOL_HINTS row: published, the read as `read`, the write as
# `create`/`update`/`analyze`, then both — thirteen sentences in six languages, each arm diffed against
# the published one. Nothing moves, so the table stays at 50 and gap 16 records what does not route
# (`report.run` wins the archived approve/reject verbs in every arm).
PYTHONPATH=src CUBI_AI_ACTIONS_ENABLED=1 py -3 -X utf8 -m pytest tests/test_ai_action_decision_tools.py -k "lexicon" -q

# The progress pair's routing, and the JSON shape its resolution publishes (30 ids on 2026-12-21;
# the same file's -k selector is what the three mutant counts in Table E's prose were taken from).
PYTHONPATH=src py -3 -m pytest tests/test_intelligence_language_engine.py -k "progress_state_request or tracking_view_request or bare_surface or both_surfaces or progress_pair or annotated_on_their_own or critical_path_request_with_the_schedule" -q
PYTHONPATH=src py -3 -m pytest tests/test_ai_action_progress_tools.py -k "validated_payload_is_the_plain_shape or layout_the_caller_asked_for" -q

# The Activity Table read's routing: 28 ids on 2026-12-21, and the five single-file mutants that bound
# them (concepts.py id renamed 8 red; lexicon.py TOOL_HINTS row dropped 9 red; hint dropped AND concept
# renamed 9 red; the deliberately dropped Persian alias re-added 1 red; resolver.py multi-word enum
# guard loosened to word matching 1 red). Each mutant restores its file byte-for-byte and the tree is
# clean afterwards, which is what makes the counts attributable to one file each.
PYTHONPATH=src py -3 -m pytest tests/test_intelligence_language_engine.py -k "activity_table or copula or persian_status or status_phrase or named_activity" -q
PYTHONPATH=src py -3 -m pytest tests/test_ai_action_activity_read_tools.py tests/test_ai_action_wbs_read_tools.py -q

# The connector's registration total from the gateway the connector itself builds: 47 at `feeb37d8f`,
# 50 measured 2026-12-20 after the document family, 51 after audit.read, 54 after the knowledge family
# (26 form_*, 7 report.*, the 13 Table E ids delivered then, project.comparison, the 3 document.* ids,
# audit.read and the 3 knowledge.* ids), which is also the number its own stderr boot note printed. Every
# "it boots N" figure in this block was taken on a tree that composed before it answered `initialize`;
# since the handshake-only boot, the same line prints on the first protected request and the same one-liner
# below resolves the factory, so the number it prints has not moved. It is
# still 54 after the progress pair: the connector passes no `progress` keyword to build_ai_action_tools,
# so neither id is registered there, and this one-liner is what shows that rather than a table. It boots
# **55** after `cost.read`, measured the same day: that read's `cost` keyword is passed on this leg too
# (the connector's `build_ai_action_tools` call — `mcp_server_cli.py:452` on this tree, `:424` on
# `origin/main` `5f254473c`, 17 keywords read off the AST here and 16 there, none of them `None`-valued),
# which is the whole reason the
# connector figure moved for the first time since the knowledge family. It boots **57** after the risk
# register's two writes, printed by the same one-liner with `risk.create` and `risk.update` each found once
# in `g.registry.snapshot()`; the same script's preview twin prints **65** ids with the same four risk ids
# present once each. It boots **70** on 2026-12-26 after the project-issue family, printed by the one-liner
# below with all seven `issue.*` ids found once each in the snapshot and echoed by the connector's own stderr
# line (`cubi-mcp: 70 capabilities registered over <db>`); the preview twin, booted through
# `open_preview_runtime` with `CUBI_AI_ACTIONS_ENABLED=1`, prints **78** with the same seven present once.
# per-account discovery split —
# 44 for a write-level member, 40 for a read-level one, form_publish / form_update / form_workflow withheld
# — is measured by tests/test_mcp_server_composition.py at the branch it ran on, not by this one-liner.
PYTHONPATH=src py -3 -c "import os, sqlite3, tempfile; from pathlib import Path; os.environ['CUBI_MCP_DB']=str(Path(tempfile.mkdtemp())/'c.db'); import construction_pm.mcp_server_cli as cli; seen={}; cli.run_mcp_server=lambda f,cfg=None,**kw: seen.update(tools=tuple((f()['gateway'] if callable(f) else f).registry.snapshot())); cli.main(); ids=sorted({c.capability_id for c in seen['tools']}); print(len(ids)); print(ids)"

# Gap 6: the registers each composition hands the builder. A family contributes its ids only when its
# dependency keyword is present, so this — not any list in a document — is what the counts are made of
# (production passes form_tools and not scenario_simulation, preview the reverse plus project_plan;
# preview, connector and production all pass documents, audit and the knowledge dependency bag; preview
# and production pass the progress bag and the connector does not, and on Postgres the progress bag's
# update_progress_service is None, which is how a single keyword still yields two different id sets).
PYTHONPATH=src py -3 -c "
import ast, pathlib
def deps(path):
    tree = ast.parse(pathlib.Path('src/construction_pm/' + path).read_text(encoding='utf-8'))
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == 'build_ai_action_tools']
    return sorted({k.arg for c in calls for k in c.keywords if k.arg})
for name, path in (('production','deployment/production_runtime.py'),('preview','preview/runtime.py'),('connector','mcp_server_cli.py')):
    d = deps(path); print(name, len(d), d)
"

# Anchor drift: every Table D/E row's line must still name its tool in the blob on origin/main. A row is
# evidence only while its line is, and this is what a sweep that forgets to re-anchor cannot pass: it
# exits 1 and names each stale id (21 of them did the first time it ran against the shipped head).
# A module that enters main with its own slice is absent from origin/main until that merge; those rows
# are then read from the working tree, which is the blob that lands, and the note above says which.
# A row whose tool enters main with its slice needs the whole module from the landing head, so the run
# before the merge sets REF=HEAD (this slice printed 'checked 60 drift 0' that way and 'drift 9' against
# origin/main, naming the eight anchors its two modules moved plus activity.read itself).
PYTHONPATH=src py -3 -X utf8 -c "
import re, os, subprocess, sys, pathlib
rows=[]; sec=''
for ln in open('docs/integrations/qoder-plugin/ASSISTANT_TOOL_REGISTRY.md', encoding='utf-8'):
    sec = ln if ln.startswith('#') else sec
    i=re.match(r'^\| \`([a-z0-9_.]+)\` \|', ln); a=re.search(r'([a-z_]+\.py)#L(\d+)', ln)
    if i and a and sec[:10] in ('## Table D','## Table E'): rows.append((i.group(1),)+a.groups())
cache={}; local=[]
def src(m):
    if m not in cache:
        out = subprocess.run(['git','show',os.environ.get('REF','origin/main')+':src/construction_pm/'+m],capture_output=True,text=True,encoding='utf-8').stdout
        if not out:
            out = pathlib.Path('src/construction_pm/'+m).read_text(encoding='utf-8'); local.append(m)
        cache[m]=out.replace('\r\n','\n').split('\n')
    return cache[m]
bad=[t for t,m,n in rows if not any('tool_name=\"%s\"'%t in l or '\"tool_name\": \"%s\"'%t in l for l in src(m)[int(n)-1:int(n)+1])]
print('checked',len(rows),'drift',len(bad),bad,'from working tree',sorted(set(local))); sys.exit(1 if bad or len(rows)<81 else 0)
"

# Coordination derivations and the three coordination tools, including the planted-drift control.
PYTHONPATH=src py -3 -m pytest tests/test_team_coordination.py tests/test_ai_action_team_tools.py -q

# Contract quality for both surfaces (permission, schema, description, executor shape, side effect).
PYTHONPATH=src py -3 -m pytest tests/architecture/test_ai_action_tool_contracts.py -q

PYTHONPATH=src py -3 -m pytest tests/test_ai_action_form_tools.py \
  tests/test_gateway_audit_sqlite.py \
  tests/architecture/test_production_runtime_route_wiring.py -q
```
