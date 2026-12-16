# TOOLS-003 — Tools > Launch Application runs an administrator-defined external application

Matrix row 113 of `docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md`.
Line 3, unit branch `feat/line3-tools003-external-applications`, written 2026-12-15.

Every Help sentence below was read out of the committed v26 corpus
`docs/reference/help/engineering-v26/pages.txt` (blob `45e98cc3780cbdbad0fecc60bac248b62b20b128`)
by line number, and each line's corpus page and printed footer were re-derived with the same
splitting rule the privilege-gates test uses, so a citation here names three things at once:
corpus line, corpus page, and the "Page N of M" the operator sees on the page.

## 1. What Help actually says

Chapter 11, "Launching External Applications" — corpus lines 22970-23101, pages 424-426, footers
"Page 1 of 31", "Page 2 of 31", "Page 3 of 31".

The capability, at 22976 (p. 424):

> You can add menu items for other applications to the Tools menu in P6 Professional.

The procedure is a file edit, not a window (22978-22981): navigate to
`%APPDATA%\Oracle\Primavera P6\P6 Professional\<VERSION>`, back up `Primavera.Config.xml`, and add
an `<External_Applications>` node. Help's own example (22991) is

> `<Application>C:\windows\system32\calc.exe</Application>`

and the naming rule is at 22999: "Each node must have a unique name."

The tag table (23040-23096, pp. 425-426) is the whole field list, seven tags, with Help's own
requiredness and value domains:

| Help tag | corpus line | page | Help's words |
| --- | --- | --- | --- |
| `<Menu_Name>` | 23042 | 425 | "Required. The text to be shown in the Tools menu." |
| `<APIApplication>` | 23043-23044 | 425 | "Required. Specifies whether to invoke the P6 Integration API when opening the application. Possible values are Y" and "N." |
| `<Application>` | 23046-23047 | 425 | "Required. The path and name of the .exe file to be opened." |
| `<EnableIfNoProjects>` | 23048-23049 | 425 | "Required. Specifies whether the application should show in the tools menu even if there are no projects open." |
| `<Parameters>` | 23064-23065 | 426 | "Optional. Specifies any parameters to be passed to the application." Then 22 tokens (23067-23088), beginning `$USER`, `$ENC_PASSWORD`, `$PROJECT_IDS`, `$CURRENT_DBNAME`. |
| `<VisibleInMenu>` | 23092-23093 | 426 | "Required. Specifies whether the menu item should be visible in the Tools menu. Possible values are Y and N." |
| `<Working_Dir>` | 23094-23096 | 426 | "Required. The working directory of the application to be called." |

Two display rules decide the menu, and they are the row's acceptance criteria:

* 23089-23091 (p. 426): "If you specify the $PROJECT_CODES or $PROJECT_IDS parameters, the menu
  item will be disabled on the Tools menu when you do not have any projects open." `<EnableIfNoProjects>`
  (23048-23049) is the override for showing a row with nothing open, and 23089-23091 is the exception to it.
* 23092-23093 (p. 426): `<VisibleInMenu>` N keeps the entry defined but out of the menu.

Who may change the dictionary is Chapter 14's Admin > Security Profiles, two separate options
(pages 485 and 489 of the corpus; footers "Page 31 of 49" and "Page 35 of 49"):

* 26202-26204: "Administer Global External Applications option — Determines whether the profile will
  enable users to create, modify, and remove entries in the list of global external applications in
  P6 Professional."
* 26415-26417: "Administer Project External Applications option — Determines whether the profile will
  enable users to modify entries in the External Applications feature in P6 Professional."

## 2. Obligations this unit takes on

1. One stored record per application, carrying Help's seven tags in Help's own Y/N spelling, under a
   unique name, in two scopes, with a revision for every guarded write.
2. A Tools menu built from the served rows in the served order, hiding `<VisibleInMenu>` N and
   disabling — not hiding — a row the open-project rule applies to, with the reason.
3. A launch that resolves the tokens this deployment actually holds, withholds every credential,
   names what it could not resolve, and states in its own payload that no process ran.
4. Both Ch. 14 boxes enforced on the write verbs of their own path, twice: at the route gate before
   the handler runs, and again inside the service, with the reads left open to anyone who may read
   the project.
5. History for each write, and a delete that names the revision it destroys.

## 3. The gap that was measured

Row 113 was MISSING, found by source inspection on `327de401c` rather than inferred. The two
privilege *names* existed and nothing else did: `src/construction_pm/security_privileges.py:413`
(`global.administer_global_external_applications`) and `:662`
(`project.administer_project_external_applications`). There was no dictionary table, no route, no
service, no menu entry, and no window; the two names were unreachable strings. The same two lines are
what this unit's gates now hang on (`privilege_gates._V26_PAGES` cites corpus pages 485 and 489, and
`tests/test_privilege_gates_v26.py` re-reads both sentences out of the committed text).

## 4. Gates and witnesses, each from its own transcript

Every number here is quoted from a file in this directory, and every number names the head it was
measured on. This branch was gated across two moves of `main`, so a single "measured on" line would be
a fiction; the commit chain is:

`eff697ea3` (Help citation repair) → `05efd2ae7` (step-53 registry-tail sweep) → `41b974a77` (merge of
main `d27fd5837`, CB-34) → `948f6b96b` (regenerated shortcut catalogue) → `5cef18e10` (Help's parameter
sentence quoted verbatim) → `e040804e9` (merge of main `c4c69644c`, CB-34b) → `c6b2ba486` (merge of main
`1ab097a32`: SC-30 #2469 and the AI-assistant tool wiring #2468) → `0da8ff9f8` (the Chromium walk and
this evidence bundle committed) → `5b197b73c` (merge of main `bb9cb6863`: CB-35 #2474 and the assistant
tools #2476 #2477 #2479) → `86089397b` (the witness gate reads available commit, not free RAM) →
`c0674cb8b` (the gate may escalate to a reachable commit floor) → `3c330c648` (the witness leg reports
its own exit) → `2e4fc563b` (wrapped Help cites widened to their whole sentence, nine files, comment-only)
→ the stamped landing head, whose only further commits are evidence and the matrix/QA stamps.

Only `docs/` paths changed from `5b197b73c` onward — `tools003-c0674cb8b-merge-attribution.txt` prints the
tree-wide diff (one file, the witness driver) next to the area blobs, which are identical on both heads:
`src=5a28cf796`, `tests=24ddbbdf4`, `apps=ae9be77f5`, `pyproject.toml=9137a06b3`, matrix
`2e9739e14`. Its negative control is the witness driver itself, `ae51510f5` versus `9e5f1482c`, so the
identical rows are a carry finding rather than a comparator that cannot see a change.

**Merge attribution, first main move** — `tools003-948f6b96b-merge-attribution.txt` (attributed against
the merge commit itself, not a later tip): merge_base `fee8081b5`, unit delta 34 files, incoming main
delta 10 files, shared files none, `merge-tree` exit 0 with an empty conflict list, predicted tree ==
merge commit tree, and `src_HEAD == src_unit`, `tests_HEAD == tests_unit`, `styles_HEAD == styles_unit`.

**Merge attribution, second main move** — `tools003-e040804e9-merge-attribution.txt`: merge_base
`d27fd5837`, unit delta 35 files, incoming main delta 19 files, shared files none, empty conflict list,
predicted `f0a54530de92bf368355038e9618709527979779` == merged tree. `src_HEAD == src_unit` and
`tests_HEAD == tests_unit` again: CB-34b moved no Python. This time `client_src_HEAD=5fc24da2d` differs
from *both* parents (`client_src_unit=b95b80760`, `client_src_main=178d5b949`) because it moved
`apps/web/src/workspace-toolbar-registry.ts` and that file's rails test.

**Merge attribution, third main move** — `tools003-c6b2ba486-merge-attribution.txt`: merge_base
`c4c69644c`, unit delta 35, incoming main delta 66, conflicts empty, predicted
`68dead050e2c13d3c303fdb0f5c50af068032a02` == merged tree. For the first time two files moved on **both**
sides — `src/construction_pm/http/project_lifecycle_routes.py` and `src/construction_pm/preview/runtime.py`
— so `src_HEAD=8109d6eaf`, `tests_HEAD=50a84a562` and `client_src_HEAD=fe935705d` each differ from both
parents, and no leg carries: every number below is measured on `c6b2ba486`. The two-sided files were
attributed per side from the pre-merge tips and both wirings survive the auto-merge — routes: their +3 /
mine +290 with 36 `external_application` references present; runtime: their +69/−43 / mine +31 with 8
`external_application` and 30 `scenario` references coexisting. `styles_HEAD == styles_unit`, so
`apps/web/styles.css` is still this unit's version.

**Merge attribution, fourth main move** — `tools003-5b197b73c-merge-attribution.txt`: merge_base
`1ab097a32`, unit delta 62 files (this branch now carries the evidence bundle and the Chromium walk),
incoming main delta 28, `merge-tree` exit 0 with an empty conflict list, predicted
`8c4bce338913fa181e6093dac0657ee02a7e6894` == the merge commit's tree. Main arrived as four commits —
CB-35 #2474 (the shortcuts search surviving a repaint and a dismissal) and the assistant tools #2476
#2477 #2479 — and four files moved on **both** sides: `apps/web/src/workspace-desktop-shell.ts`, its
test, `src/construction_pm/deployment/production_runtime.py` and `src/construction_pm/preview/runtime.py`.
So `src_HEAD=5a28cf796`, `tests_HEAD=24ddbbdf4` and `client_src_HEAD=7e849c5b3` each differ from both
parents and no leg carries. `styles_base == styles_main == f71c695e58` while `styles_unit ==
styles_HEAD == 889d47ed28`: main moved `apps/web/styles.css` not at all since the merge base, so the
difference there is this unit's own edit and the auto-merge kept it whole. The one mechanical risk CB-35 carried was the generated shortcut
catalogue, whose second column is each `DESKTOP_SHORTCUTS` row's physical line number and whose rows live
in the file CB-35 edited; `scan-shortcut-catalogue.mjs --check` on the merged tree still prints
`CHECK OK: 26 shortcut rows match DESKTOP_SHORTCUTS.` with `check_exit=0`
(`tools003-shortcut-catalogue-check.txt`), so CB-35 added no rows above the Tools block and no
regeneration was owed this time. `matrix_HEAD == matrix_main == 2e9739e14`: the matrix row is stamped
after this gate, on main's version. Both sides' wiring was read back out of the merged blobs rather than
assumed from a clean exit: `preview/runtime.py` carries 8 `external_application` and 30 `scenario`
references, `deployment/production_runtime.py` carries 3 `external_application` references, and
`workspace-desktop-shell.ts` carries 12 `externalApplication` references next to CB-35's 16
shortcut-search references.

SC-30 is the same defect class this unit repaired by hand: it makes "a cite of a printed page must be
given the sentence that page prints" a committed test. Two of its new instruments scan the tree, so the
unit's scope against them was checked rather than assumed: `tools/help_booklets.py:55-56` selects files
whose *name* contains `scenario`, `e2e` or `reflection` under
`src/construction_pm`, `tests`, `apps/web/src`, `apps/web/e2e`, `docs/audit` — none of this unit's files
match, including `apps/web/e2e/external-applications-v26.mjs`, so the evidence prose here cannot inflate
the census it is quoted in. The pairing test's `CHECKER_SHA256` pins `enumerate-cites3.py`, which this
unit does not touch.

**Root cause 1 — the migration step 53 tail sweep** (`05efd2ae7`). The first combined tree reported
`12 failed, 8716 passed`, every failure a sibling migration test that pins the registry tail at 52
because step 53 was appended without moving them. `tools003-step53-sweep.py` applies the same sweep
`c467eb919` used for step 52, mechanically and with per-anchor uniqueness assertions
(`STEP53_SWEEP files=10 rewritten=10 anchor_problems=0`): pending-version lists extended, prose recounts
re-derived ("twenty-one" → "twenty-two" admin categories, "seventeen" → "eighteen" consent notices),
`len(PRODUCTION_STEPS)` 52 → 53, and the previous tail's `PRODUCTION_STEPS[-1].version == step.version`
turned into `>` with the reason named. Ten files, +68/−44. Re-measured on the swept tree:
`44 passed, 2 skipped in 18.61s` (`tools003-step53-migrations-run.txt`). The two Postgres-live pins move
in the same pass even though they skip locally, because CI runs them and step 53's body is idempotent
(`CREATE TABLE IF NOT EXISTS` twice plus `CREATE INDEX IF NOT EXISTS`).

**Root cause 2 — the generated shortcut catalogue** (`948f6b96b`). One client-suite failure:
`scan-shortcut-catalogue.mjs --check` compares the committed TSV against the shell, and its second
column is each `DESKTOP_SHORTCUTS` row's physical line number, which the Tools rows shift. The failing
command line is recorded at `tools003-eff697ea3-npm-test.txt:2331`. The generator is the documented
remedy, so it ran in write mode from the repo root (the same `package.json`-in-`apps/web` trap as
elsewhere makes a root-relative path mandatory), and three transcripts back the claim:
`tools003-shortcut-catalogue-check.txt` re-runs `--check` on the final head and prints
`CHECK OK: 26 shortcut rows match DESKTOP_SHORTCUTS.` with `check_exit=0`;
`tools003-catalogue-line-deltas.txt` shows the shift is a single value — `distinct_delta_values=1`,
`distinct_delta_value=54 rows=26`, so every data row moved by exactly +54 and no row reordered; and
`tools003-catalogue-carry-proof.py` → `tools003-catalogue-carry-proof.txt` reports
`lines_differing_with_line_column=26` against `lines_differing_without_line_column=0` with the control
firing (`raw_diff == 0` would abort), i.e. the regeneration moved nothing but physical line numbers.

**Citation carry proof** — `tools003-citation-sweep-proof.txt` and
`tools003-948f6b96b-citation-ast-proof-2.txt`. Four committed files carried a wrong corpus line number or
an ellipsized quotation in a comment or docstring. `tools003-citation-fix-ast-proof.py` reports
`ast_equal=True code_equal=True` for the Python files and `comment_only_lines=True` for the TypeScript
module, with four planted controls passing in one run — `planted_literal_caught=True`,
`docstring_only_ignored=True`, `planted_statement_caught=True`, `comment_shift_ignored=True` — so the
repairs changed no behaviour and the measured passes carry across them. `CITATION_SWEEP files=4
behaviour_changes=0`. The second proof file exists because the first comparator was itself wrong: it
keyed bytecode on `co_firstlineno`, so a comment that added one physical line reported a behaviour
change on 883 shifted lines. Fixing that is the negative-control rule applied to the tool, not the code.


**Why the local gate reads commit and not free RAM** — `tools003-86089397b-legs.txt` and
`tools003-5b197b73c-legs.txt`. The first combined-head chain admitted a pure `compile()` sweep at
`FREE_GB=1.8 BUSY_NODE=0` and the interpreter died with `MemoryError` after 3,276 ms, and admitted
`npm test` on the same tree, which died with SIGABRT (`NPM_TEST_EXIT=134`) after 40,370 ms. Those are
this machine's verdicts, not the tree's, and the readout named the reason: `FREE_GB=2.13 COMMIT_GB=0.55`
with `BUSY_NODE=0 PYTHON=1 CHROME=0`. Windows reports free physical RAM from the standby list, while a
malloc fails against the commit limit (RAM plus `D:\pagefile.sys`), and four sibling lines' node and
Chrome hold most of that charge. `tools003-host-readout.ps1` therefore prints
`GlobalMemoryStatusEx().ullAvailPageFile` as `COMMIT_GB`, every leg requires both numbers, and a failed
attempt is classified before anything is concluded from it: `MemoryError`, "cannot allocate memory", "No
space left on device", "Insufficient system resources" and exit 137 are retried on a fresh window, a
syntax or assertion failure is not. `tools003-86089397b-legs.floorhistory.txt` keeps the rounds where even
the new floor was unreachable (`COMMIT_GB` 0.43/0.81/0.54) instead of quietly deleting them.

**Gates on the landing head** — `tools003-c0674cb8b-legs.txt`. Three of the four legs are green there, and
each number is quoted from the transcript that produced it:

- compile sweep over every `.py` under `src` and `tests`: `COMPILE_SWEEP files=1450 failures=0`,
  `compile_attempt=1 compile_exit=0 compile_ms=72952`, granted at round 8 in `mode=escalated` with
  `FREE_GB=2.07 COMMIT_GB=0.52`.
- served HTTP witness (`tools003-served-witness.py`, port 4202, no browser): `SERVED_EXIT=0
  served_ms=23372` and `TOOLS003_SERVED_SUMMARY checks=36 passed=36 failed=0`
  (`tools003-c0674cb8b-legs.txt.served.1`, per-check lines in `tools003-served.json`).
- `npm test` in `apps/web` — `tsc -p tsconfig.test.json`, then `tsx --test src/*.test.ts`, then two
  Node runners: `NPM_attempt=1 NPM_TEST_EXIT=0 npm_test_ms=68155`, with the three runners reporting
  2,292, 16 and 2 tests and `fail 0`, `cancelled 0`, `skipped 0` in each (`tools003-c0674cb8b-npm-test.txt`).
  The three are stated separately on purpose: they are three processes over disjoint files, and a single
  total would be arithmetic nobody measured.

The fourth leg, the Chromium walk of `apps/web/e2e/external-applications-v26.mjs`, is **not** green on
this head and the reason is the host: `WITNESS_EXIT=1` in `tools003-c0674cb8b-browser-witness-r8.txt`.
Everything up to the browser worked — `build_exit=0 build_ms=87839` and `server_ready_after_s=7
health_code=200` — then the profile-grant interpreter died inside `enum.py` with `MemoryError: Out of
memory interning an attribute name` while importing `construction_pm.p6_field_registry`, and Chromium
exited with `Failed to load Chrome DLL … Insufficient system resources exist to complete the requested
service. (0x5AA)`. The host at the end of that run read `FREE_GB=1.52 COMMIT_GB=0.16`. That attempt is
kept rather than erased because it also exposed an instrument defect: the chain's summary line printed
`legs_summary … browser=0` while the transcript said `WITNESS_EXIT=1`, because the driver ended on an
`echo`, so a wrapper's exit stood in for the leg's. `3c330c648` makes the driver exit with the witness's
code, label a memory failure `witness_starved=yes`, demand three consecutive quiet rounds at a 3.0 GB
commit floor instead of one spike at 2.4, and record `host_pre_grant` and `host_pre_witness` so the spend
between a grant and a launch is visible.

**The Tools menu closed under the walk, and what the instrument had to become to say so** —
`tools003-2e4fc563b-browser-witness-r9.txt`, then
`tools003-80e4e6955-browser-witness-r9.txt` and its
`tools003-80e4e6955-external-applications-v26-r9.json`. The first funded run got through scenarios 01-08
and failed 09 on `Error: WAIT_TIMEOUT: Tools popup open` with `exceptions=[]`, `consoleErrors=[]`,
`apiFailures=[]` — a page that had nothing to say about a popup it refused to show. The witness was
blind twice over: `openToolsMenu` returned false silently when the trigger was absent, and a failed
scenario captured no picture of the DOM. `80e4e6955` makes it assert the trigger, sample the menubar's
own attributes across a second press, and shoot `NN-failure.png`. The re-run reproduced the same 8/1 and
answered the question: `{"hosts":1,"trigger":"false","popups":1,"hidden":[true],"items":30}` before the
second press, `"trigger":"true"` after it, `reopened:true` — one host, the popup present with its thirty
rows, opened by the click and then rebuilt shut. The same run printed
`capture 09-failure failed: ReferenceError: page is not defined`, which is the harness's own fault
(`scenario()` sits at module scope and kept no handle on the page) and is fixed by a `currentPage`
binding, so the next run shows a picture rather than a name error.

The root cause is product code, not the walk. `renderDesktopShell` replaces `host.innerHTML`, and the
menubar is inside that write, so the fresh markup ships every trigger at `aria-expanded="false"` with its
popup `hidden`. Dialogs have carried across the write since `2464d5a02` through
`DIALOGS_CARRIED_ACROSS_RENDERS`; top-level menus had nothing, which means any authoritative refresh —
the dictionary refetch that follows a write, a schedule read, a layout repaint — closes a menu the person
is looking at. `2e7e84967` captures the expanded trigger before the write and reopens it after
`bindHost`, behind the same `userDrivenDispatches === 0` boundary the dialog carry uses, so a render
caused by pressing a row still closes the menu. `openMenu` is called with `focusFirst` left alone, so the
reopen is attribute-only and moves no focus. What is *not* carried is a submenu flyout one level down:
`openMenu` starts at `closeMenus`, so a background render keeps the menu and drops the flyout — a visible
shrink rather than the whole popup vanishing mid-reach, stated in the code comment and here.

`tools003-mutation-carry-disabled.txt` and `tools003-mutation-carry-restored.txt` are the negative
control for the two tests that claim this. With the `openMenu` call disabled the file still collects 79
tests and fails exactly one, "a render nobody caused keeps the open Tools menu open", on `'false' !==
'true'`, while the control test "a render with no menu open does not invent one" stays green; the source
was restored byte-identical (`RESTORE_OK byte-identical`) and the same file then measured 79/79.
`2e7e84967` also repairs two fake hosts in `workspace-desktop-hotkeys.test.ts`: they answered
`[data-desktop-menu][aria-expanded]` but not `[data-desktop-menu="view"]`, which the rendered button
carries (shell.ts:1911) and `triggerFor` needs, so the carry reached them, ran `closeMenus`, and returned
at its own trigger guard — hiding a popup the fixture claimed was open. Six client tests went red that
way, none of them about menus; the fixtures now model the attribute and all twelve pass with no
assertion changed. The whole client leg was then re-measured on the fixed head: `npm test` EXIT=0 in
5m43.9s, runners 2,294 / 16 / 2, each `fail 0 cancelled 0 skipped 0`
(`tools003-2e7e84967-npm-test.txt`) — 2,294 where `c0674cb8b` reported 2,292, the two new carry tests.

**Citation ranges made exact, second sweep** — `tools003-help-citations-verify.py` and
`tools003-cite-range-ast-proof.py`. The first sweep (`tools003-citation-fix-ast-proof.py`, three files)
corrected numbers that pointed at the wrong line; this one checked whether a cite naming a *single* line
actually named the whole sentence, which a grep for the first line cannot distinguish. The verifier
therefore matches each phrase against the joined text of the cited range, so a range that stops short of a
wrapped sentence fails: `CITATION_VERIFY quotes=20 problems=0 controls_fired=3/3 controls_ok=True`, with two
negative controls and one positive control — the positive one matters, because a checker that reports no
problems proves nothing until the same phrase is shown to still pass at its real range (`23089-23091`). The
short cites were the sentence "Possible values are Y and N", held at 23044 where it runs to 23045 and
at 23092 where the whole sentence sits on 23093 (23092-23093 where a cite names tag and sentence together);
`<EnableIfNoProjects>` 23048 → 23048-23049; and the project box 26415-26416 → 26415-26417, with the
quoted sentence 26416 → 26416-26417. §1's table separately widens `<Application>` 23046 → 23046-23047
and `<Parameters>` 23064 → 23064-23065. Nine committed files carry
the repair — `src/construction_pm/external_application_api.py`, `external_application_persistence.py`,
`http/wsgi.py`, `tests/test_external_application_api.py`, and under `apps/web` the two shell modules,
`main.ts`, their test, and the walk — and every one of them is comment-only: the four Python files report
`ast_equal=True code_equal=True` and the five TypeScript/JavaScript files report
`comment_only_lines=True`, against four controls that each fire (`planted_literal_caught=True
docstring_only_ignored=True planted_statement_caught=True comment_shift_ignored=True`), so
`CITATION_SWEEP files=9 behaviour_changes=0`. Under that proof the three green legs above carry across the
repair — no statement, literal, error code or bytecode object moved — and the legs still to be measured run
on the repaired tree.

**What the Chromium walk covers** — `apps/web/e2e/external-applications-v26.mjs`, eleven `scenario(...)`
calls whose names the source keeps in Persian. The list is this unit's own coverage claim, and it is a
description of the code, not a pass record; the pass record is the `Scenarios: N passed, M failed` line a
run appends to its transcript. The line column is the walk as committed on the stamped head, which
sits +46 from where the table was first written: the `currentPage` binding the failure-screenshot path
needed moved the module and `main()` bodies.

| id | source line | what it drives |
| --- | --- | --- |
| 01 | 345 | an empty dictionary: no Tools rows, and both read endpoints answer `[]` |
| 02 | 357 | four entries written with Help's seven tags plus an idempotency key — three global, one project |
| 03 | 384 | after a reload the menu shows the served order, a `VisibleInMenu=N` row is absent from the DOM, and no row is disabled while a project is open (`:396`) |
| 04 | 403 | a row click opens the window saying the command line is ready but not run, and no password is sent |
| 05 | 435 | the project-scoped row opens its own window carrying the "this project" label |
| 06 | 450 | Close removes the window from the DOM |
| 07 | 458 | an edit saves with the right revision and a stale one answers 409 without touching the record |
| 08 | 477 | a row's history shows every revision-guarded write with its edit number |
| 09 | 490 | a delete without the row's revision is refused; with it, the row leaves both the list and the menu |
| 10 | 512 | a role without the Chapter 14 box can read the menu but is refused every write |
| 11 | 539 | the window and the menu render at 1280×720 without overflow |

The pass record for that table is one funded attempt on the merged tree: `Scenarios: 11 passed, 0 failed`,
`WITNESS_EXIT=0 grant=0 build=0 starved=no`, port 4214, project `preview-rps-01`, ended 21:12:02Z
(`tools003-790e2a562-browser-witness-r9.txt` and `tools003-790e2a562-external-applications-v26-r9.json`).
The eleven `scenario(` call sites are still at the lines the table names — `grep -n 'scenario('` on the
merged tree returns 345, 357, 384, 403, 435, 450, 458, 477, 490, 512, 539 — because the merge did not touch
this file at all; it is one of the 92 paths byte-identical to the branch parent in
`tools003-790e2a562-merge-attribution.txt`.

### The fourth merge, and why every leg ran again

`origin/main` moved while this unit's gates were running: `45438e72a` (23:21:57 +0330) is TOOLS-001 #2370,
the Project Checker, and `62725e959` beneath it is SC-18 #2416. That delta is 36 files — 11 under
`src`/`tests`, 14 under `apps/web`, 11 under `docs` — so it lands inside the input set of every leg this
row quotes. A leg carries only when nothing inside its own inputs moved, so nothing carried: the merge is
`790e2a562` and the compile sweep, the served witness, the citation verifier, the client suite, the whole
backend suite and the Chromium walk all belong to that tree.

Two files conflicted, and the resolution is recorded rather than asserted:

* `src/construction_pm/http/wsgi.py` — each side added one clause to the list of paths that carry their
  query string through the router. The merge keeps both clauses with both reason comments, so the Tools
  reads (`/external-applications`) and the Checker reads (`/p6/project-checker`) both still see `?limit=`.
* `docs/workspace/evidence/v26-keyboard-parity-2026-12-01/cubi-shortcut-catalogue.tsv` — a generated file
  whose second column is each `DESKTOP_SHORTCUTS` row's physical line number, so both branches regenerated
  it against their own shell and the numbers disagree. The generator is the documented remedy: run in write
  mode against the merged shell, `scan-shortcut-catalogue.mjs --check` then reports
  `CHECK OK: 26 shortcut rows match DESKTOP_SHORTCUTS`, and with the line column dropped the result is
  byte-identical to *both* parents. Neither side added or removed a shortcut row; only line positions moved.

`tools003-790e2a562-merge-attribution.txt` carries the plumbing proof: the committed merge tree differs
from `git merge-tree`'s prediction in exactly those two paths (every auto-merged file is byte-identical to
the mechanical result, so no hand edit leaked), no conflict marker survives either file, 31 of main's 36
incoming files are byte-identical to main and 92 of this branch's 97 are byte-identical to the pre-merge
tip, and the five files both parents moved are named (`main.ts`, `workspace-desktop-shell.ts`,
`production_composition.py`, `wsgi.py`, the catalogue). main added no migration step, so the registry tail
stays 53 and the sibling pins swept above need no further pass.

Measured on the merged tree: `COMPILE_SWEEP files=1459 failures=0` in 78,197 ms (1,459, not 1,450 — main
brings nine Python files); `TOOLS003_SERVED_SUMMARY checks=36 passed=36 failed=0` in 36,090 ms on port
4205 (`tools003-790e2a562-served.json`, per-check detail `tools003-790e2a562-served-detail.json`; the
un-prefixed `tools003-served.json` is the `c0674cb8b` run on port 4202 and was restored, not overwritten);
`npm test` `NPM_EXIT=0` in 422,313 ms with runners `ℹ tests 2314`, `16`, `2`, each `fail 0 cancelled 0
skipped 0` — 2,314 is the 2,294 of `2e7e84967` plus the 20 tests TOOLS-001 contributes; and
`CITATION_VERIFY quotes=20 problems=0 controls_fired=3/3 controls_ok=True`. That last leg's first
invocation exited 1 inside its own instrument, launched from this folder without `--repo` so the corpus
path resolved against the evidence directory; the traceback is kept in
`tools003-790e2a562-citation-verify.txt` because a green number that hides a broken harness is worth less
than the failure.

One interaction was checked rather than hoped for: TOOLS-001 added a static `tools.project-checker` row to
the same Tools submenu the walk reads (`workspace-toolbar-registry.ts:447`). Every count assertion in the
walk is over `applicationItems` — the rows filtered to `item.application` — and none is over the popup's
total items, so the extra static row cannot move a scenario's number. It sits inside the `items:30` the
instrument records for its own diagnosis.

### The fifth merge, and the rule that ends the treadmill

`origin/main` moved again while the fourth merged tree was being measured: `fa6d97304` carries four commits
— SC-31 #2478, CB-36 #2482, the schedule-check register row #2472, and `check_compliance` over the Project
Checker rule set #2483 — which is 68 files: 8 under `src`, 3 under `tests`, 17 under `apps/web`, 40 under
`docs`. Five of them are files this unit also touches (`main.ts`, `workspace-desktop-shell.ts`,
`deployment/production_runtime.py`, `preview/runtime.py`, the generated catalogue), so the merge is owed
again, and `1f8ff7b6a` is that tree. Every leg's own inputs moved with it, so nothing carried: the cheap
legs, the client suite and the Chromium walk were measured on `1f8ff7b6a`, and the `790e2a562` transcripts
stay in this folder as the record of the boundary they were taken at.

`tools003-1f8ff7b6a-merge-attribution.txt` is the plumbing proof, and it reads differently from the fourth
merge's because this one was mostly automatic:

* main's changes to the four code files are purely additive — 227 insertions, 0 deletions — so every code
  path auto-merged, and this branch's menu-carry fix still reads three occurrences of
  `openMenuBeforeRender` in the merged shell.
* one path conflicted, and it is the generated catalogue again. Resolved by running the generator, not by
  hand: `CHECK OK: 26 shortcut rows match DESKTOP_SHORTCUTS`, zero markers left in any merged file, and with
  the volatile physical line column dropped the result is identical to *both* parents. Still 26 rows;
  neither side added or removed a shortcut, only line positions moved.
* the committed tree differs from `git merge-tree`'s prediction in exactly that one path, so no hand edit
  leaked anywhere else. 63 of main's 68 incoming files are byte-identical to main and 110 of this branch's
  115 are byte-identical to the pre-merge tip; the five exceptions are the five shared files.
* the migration registry tail was re-parsed out of `PRODUCTION_STEPS` rather than quoted from prose: main is
  at 52 (`ai-action-idempotency-column`), the merge is at 53 (`external-application-dictionary`), so main
  still adds no step and the sibling pins swept earlier need no further pass.

Measured on `1f8ff7b6a` — the three cheap legs in `tools003-1f8ff7b6a-merged-cheap-legs.txt`, the client leg
in `tools003-1f8ff7b6a-npm-test.txt`: `COMPILE_SWEEP files=1462
failures=0` in 19,074 ms (three more files than the 1,459 of `790e2a562`, which is CB-36 and SC-31
arriving); `TOOLS003_SERVED_SUMMARY checks=36 passed=36 failed=0` in 20,017 ms on port 4206, the run's own
JSON at `tools003-1f8ff7b6a-served.json` with its raw stdout beside it — the same 36 clauses, and it
re-finds the out-of-scope Admin > Users row-leak recorded at the close of §5; `npm test` `NPM_EXIT=0` in 158,966 ms with
runners `ℹ tests 2342`, `16`, `2`, each `fail 0 cancelled 0 skipped 0` — 2,342 is the 2,314 of `790e2a562`
plus the 28 client tests the four incoming PRs bring, and `tsc -p tsconfig.test.json` is inside the same run;
and `CITATION_VERIFY quotes=20 problems=0 controls_fired=3/3 controls_ok=True`, launched from the repository
root with `--repo`, which is the correction to the harness fault recorded two paragraphs above.

One runner is deliberately absent from those figures: the backend attempt started on `ddf481d7f` waited 45
gate rounds without a funded window, then this merge landed under it, so it was stopped before it could be
granted rather than allowed to spend an hour and forty-eight minutes of a 2C/4T host on a tree the PR no
longer merges. `tools003-ddf481d7f-full-suite.txt` keeps those rounds and says
`full_suite_final_exit=not_measured`, so the log cannot be read as a red. The suite runs again on this head.

Where does the chasing stop? A trunk that lands four PRs an hour cannot be followed indefinitely on this
host, so the rule this unit applies is named rather than improvised: **merge main again when its delta
intersects the file set this unit's delta touches, because then a leg's own input really moved; otherwise
record the landing as tree equality.** That is what happened at the fourth merge (two conflicts) and at this
one (five shared paths, one conflict). For whatever main adds after this point, the landing proof binds the
squashed commit to the witnessed tree instead: blob-for-blob over this unit's file set,
`git diff --name-only <main-before> <squash>` checked to be exactly that set, the squash's tree checked
against the `merge-tree` prediction recorded before the merge, plus a planted-mismatch control so an
all-identical line cannot come from a blind comparator.

### Closing the unit: the two legs this host never funded

The final head reached `eff242356` (documentation above the pushed `c3c7fee00`, zero non-docs paths between
them, printed by `tools003-<stamped head>-head-attribution.txt`). Two legs were still owed there, and neither
was funded. Both are recorded as environment verdicts rather than folded into a number.

*Chromium walk.* The retry wrapper ran 22:25:44Z → 23:35:37Z and logged **95 gate rounds** with
`FREE_GB` between **0.61 and 1.91** against the leg's own floor of 2.6. `COMMIT_GB` never bound anything
(12.92-14.52 against 3.0, and 2.2 after the escalation), and `BUSY_NODE` was 0 on every round, so the missing
resource was physical RAM: the operator's Chrome held 2.15 GB across 18-41 processes on the default profile
(no orphaned Chromium from this unit's earlier runs), and 4-7 `python.exe` processes of the parallel TOOLS-005
line held the rest. Neither was touched — no process killed, no priority, pagefile or Windows setting changed.
Both attempts ended `GATE_NOT_MET rounds=45` (`tools003-c3c7fee00-browser-witness-r9.txt` and
`tools003-eff242356-browser-witness-r10.txt`), so `npm run build` never ran, no scenario produced a verdict,
and no `NN-failure.png` exists. The run's own JSON from the previous head is intact and unread as new
evidence: `tools003-external-applications-v26.json` still says `gitHead 17d4d66dd…`,
`testedCodeSha 790e2a562`, `passed: 11, failed: 0`.

That transcript also carries a harness defect worth naming, because it ended the loop two attempts early: the
wrapper labels an attempt with the head it launched on (`c3c7fee00`), while the leg re-resolved `HEAD` at its
own start, and a documentation-only commit (`eff242356`, 22:35:53Z) landed between the two. The wrapper looked
for `…-c3c7fee00-browser-witness-r10.txt`, found nothing, and its starved-vs-functional classifier — which
greps that file for `GATE_NOT_MET` — reported *"functional failure — not retried, this is the product's
verdict"*. It was not: the leg's own transcript says `GATE_NOT_MET`, an environment verdict, and attempts 3-4
were owed. The label coupling is repaired (the leg now takes `SHA_OVERRIDE` for *file naming only* while
`CUBI_TESTED_CODE_SHA` stays the live HEAD, and the wrapper falls back to scanning any
`tools003-*-browser-witness-$TAG.txt`), and the repair was executed against the real files: with the wrapper's
`SHA=c3c7fee00` and `TAG=r10` it prints `label_mismatch: wrapper=c3c7fee00
leg_wrote=tools003-eff242356-browser-witness-r10.txt` followed by `classified: starved (environment)`. Fixing
the classifier changes no assertion and no measured number; it is recorded so nobody reads the wrapper's
"functional failure" line as the product's.

*Backend suite.* The whole-tree figure remains unmeasured on any head of this unit after `402cefa11`
(`12 failed, 8716 passed, 395 skipped in 6490.72s` — cited only there, and its 12 failures are the red this
branch fixed at the root): hosted CI cannot run a step at all (`tools003-c3c7fee00-ci.txt`, 100 of the last
100 repo-wide runs red with zero steps, other lines' branches included), and the local attempts were either
superseded by main moving (`ddf481d7f`, 45 gate rounds, `full_suite_final_exit=not_measured`) or never started
once the walk's window had been refused — the chunked runner was armed behind the walk on purpose and stopped
with it, because a chunk sharing a window with a Chromium launch manufactures failures that look like the
product's. The box's own ceiling says why: in those 95 rounds free RAM peaked at 1.91 GB, under the suite's
2.0 GB floor.

What *is* proven on `eff242356` is this unit's own backend surface, in
`tools003-eff242356-targeted-backend.txt`: **`225 passed, 28 skipped in 41.58s`, `targeted_exit=0`**, launched
with `PYTHONPATH` pinned to this clone's `src`, `code_dirty=0`, over the three
`test_external_application_{api,http_routes,persistence}.py` files, every test file that references
`external_application` (`test_privilege_gates_v26.py`, `test_project_lifecycle_wsgi.py`) and all 13 files that
pin `PRODUCTION_STEPS` — the registry-tail sweep step 53 required. The 28 skips are the Postgres-live cases,
which the hosted runner would have executed had it started.

CI was re-measured on the head that carries these stamps rather than carried from `c3c7fee00`, and it is the
same shape: 9 check-runs completed/failure, `steps=0` summed across every job, and the last 100 repo runs
0 success / 98 failure / 2 in progress — with main's own two most recent runs (`fa6d97304`, the commit this PR
merges into) also `steps_total=0` (`tools003-5d619e91f-ci.txt`). A zero-step job never invoked pytest, so the
whole-tree cell stays BLOCKED and the targeted number above is what the backend leg actually proves.

*Heads, restated for the reader.* The merged tree every measured leg ran on is `1f8ff7b6a`. The stamps are in
`c12f43853`, and `tools003-c12f43853-head-attribution.txt` shows the delta from that tree to the stamped head
as path classes. The PR head is a documentation descendant of every head named here — `python=0 apps_web=0
other=0` from `1f8ff7b6a`, `c3c7fee00`, `eff242356` and `c12f43853` to it, with the head itself named in the PR
body and in the landing proof rather than in this file, because a document cannot name the commit that carries
it. The same comparator reports 33/27 from `45438e72a` and 11/17 from `790e2a562`, which is the non-carry that
keeps `11 passed, 0 failed` quoted on the head that measured it.

*What landed.* The PR squash-merged into main as `8029bf5d5` at 2026-12-16T00:10:17Z, and because a squash
rewrites history the landing is proved by tree equality instead of ancestry
(`tools003-0333c2e85-landing-proof.txt`): the landed tree equals the `git merge-tree` prediction captured
before the merge, all 36 code blobs match the witnessed tree `1f8ff7b6a` and all 28 documentation blobs match
the merged head, the `src` and `apps` subtrees are identical whole rather than file-by-file, the discrimination
control finds 36 of 36 files differing from pre-unit main `bb9cb6863`, the untouched control `pyproject.toml`
is byte-identical, and landed main still carries both this unit's and its neighbour's WSGI clause. Nothing was
force-pushed and no commit went to main except through the PR.

## 5. Decisions left to the owner



Five decisions are recorded in the code rather than resolved by invention, and they are the reason
this row is WIRED_WRITE and not VERIFIED.

**D1 — no application is started.** Help's `<Application>` is a workstation executable (22991) and a
browser deployment has no workstation to run it on. `/resolve` therefore returns the resolved command
line plus `execution: "not_performed"` and reason `EXTERNAL_APPLICATION_SPAWN_IS_OWNER_DECISION_D1`,
and the client refuses to paint a payload that claims anything else
(`EXTERNAL_APPLICATION_UNEXPECTED_EXECUTION`). Whether CUBI should ever spawn — through an agent on
the operator's machine, or by handing the line to a download — is the owner's call, not this unit's.

**D2 — the dictionary lives in the register, not in `Primavera.Config.xml`.** Help's file has no
equivalent here: there is no `%APPDATA%` the server could edit on the operator's behalf. Entries are
rows, which is what makes a scope, a sort order and a revision guard necessary; `sort_order` is CUBI's
addition because the XML file's document order has no equivalent in a table.

**D3 — the project box is worded narrower than the global one.** Ch. 14 gives the global option
"create, modify, and remove entries" (26203-26204) and the project option only "modify entries in the
External Applications feature" (26416-26417). This unit reads that as: the project box guards project-scope
writes, and it does not invent a third box for project-scope create and delete. If the owner wants
project create/remove gated separately, that is a wording decision, not a code gap.

**D4 — the shell declares which projects are open.** Help speaks of "projects open" on a workstation
(23048, 23089-23091); the server cannot see a browser's tabs, so the Tools read and the launch both
carry `open_projects`, `selected_project`, `selected_baseline` and `project_codes` from the shell. An
explicit empty `open_projects=` is honoured as "nothing is open" — that is the case 23089-23091 is
about — and an absent parameter means the window in the URL is open, which the request itself proves.

**D5 — ten of Help's 22 tokens are resolvable here.** `$USER`, `$PROJECT_IDS`, `$PROJECT_CODES`,
`$LANGUAGE`, `$COUNTRY`, `$APPNAME`, `$CALLING_APP`, `$TSLDSELECTEDPROJECTS`, `$SELECTED_PROJECT_ID`
and `$SELECTED_BASELINE_ID` are substituted from the request and the session. `$ENC_PASSWORD` and
`$AESPASSWORD` (23068, 23078) are storable and never resolvable: a credential is not this register's
to mint. The remaining ten — `$CURRENT_DBNAME`, `$ALIASNAME`, `$RUNDIR`, `$TEMPDIR`,
`$COOKIELOCATION`, `$BRE_CONNECTION_PARAMS`, `$BREBOOTSTRAPFILEPATH`, `$SCHEDCOMPAREBRAND`,
`$PRODUCT_CODE`, `$UPDATE_BASELINE_OPTION_FILE` — are AES- or workstation-filesystem values this
deployment does not have, so they stay in the line and are named in `unresolved` rather than guessed.

One defect outside this unit's scope was found while proving the Ch. 14 gate and is recorded as a
finding, not fixed here: `POST /administration/users` with `global_profile_id=sp-global-admin-superuser`
answers 403 `SUPERUSER_PROFILE_REQUIRES_OWNER` *after* the directory row is inserted, and the insert is
not rolled back, so a refused privileged write leaves an account behind. It reproduced in every served
witness run in this bundle: `usr-5f11c6b3cbc7bd37` in `tools003-790e2a562-served.json`,
`usr-cb295de3ba46c79c` in `tools003-1f8ff7b6a-served-stdout.txt`, and `usr-d4ab1d843bd81a5b`,
`usr-ff1a2a3d365f3e59`, `usr-34ca339e47ee3e3d` across `tools003-948f6b96b-stage1.txt`, its `.served` copy and
`tools003-served-witness-raw.txt`. Root
pointer: the guard at `src/construction_pm/security_profiles.py:1535` firing inside the `create_user`
call chain. That is Admin > Users' transaction boundary, not the external-application dictionary's.

## 6. Reproduction

```
# served HTTP witness: starts and stops its own preview server on 127.0.0.1, fresh scratch database
py -3 docs/workspace/evidence/line3-tools003-external-applications-2026-12-15/tools003-served-witness.py --port 4202

# backend gates
PYTHONPATH=<repo>/src py -3 -m pytest -q -p no:cacheprovider \
    tests/test_external_application_persistence.py tests/test_external_application_api.py \
    tests/test_external_application_http_routes.py tests/test_privilege_gates_v26.py \
    tests/test_project_lifecycle_wsgi.py

# client gates
cd apps/web && npm test
```

Artifacts in this directory: `tools003-served-witness.py`, `tools003-served-witness-raw.txt`,
`tools003-served.json`, the merge-attribution file per combined head, the four-leg gate log per head
(`tools003-<head>-legs.txt`, with the served body in `…legs.txt.served` and the client totals in
`…npm-test.txt`), the Chromium driver `tools003-browser-witness.sh` and its per-run transcript
(`tools003-<head>-browser-witness-r8.txt`), and the floor history that records the rounds where even the
commit floor was unreachable (`tools003-86089397b-legs.floorhistory.txt`). The citation tools and their
transcripts are here too — `tools003-help-citations-verify.py` (run:
`tools003-3c330c648-help-citations-verify.txt`), `tools003-cite-range-ast-proof.py` (run:
`tools003-3c330c648-cite-range-ast-proof.txt`), the first sweep's `tools003-citation-fix-ast-proof.py`
(run: `tools003-citation-sweep-proof.txt`), and the raw corpus greps the cites came from
(`tools003-help-citations-grep.txt`).

## 7. What this unit does not prove

* It does not prove an application launched. D1 is the owner's decision and the payload says so.
* It does not prove the browser walk with nothing open. `apps/web/e2e/external-applications-v26.mjs`
  drives a real Chromium against the built bundle — eleven scenarios, listed in §4 — and scenario 03
  asserts that no Tools row is disabled while a project is open. The other half of Help's rule
  (23089-23091: a row that uses `$PROJECT_CODES` or `$PROJECT_IDS` is *disabled* when nothing is open)
  is proved over HTTP by the served witness and in
  `apps/web/src/workspace-external-applications.test.ts:182` and `:319`, but the preview shell always
  has the project named in the URL open, so no served window in this deployment can reach a
  zero-open-project menu. The row's stamp therefore names the walk's coverage and this limit together.
* The render case is the walk's scenario 11 at 1280×720, and it passed: `Scenarios: 11 passed, 0 failed`
  on `790e2a562` in `tools003-790e2a562-browser-witness-r9.txt`, with the picture in
  `790e2a562-11-window-1280x720.png` — parked under that head, because a walk re-run writes the
  un-prefixed picture again — and `exceptions=0, consoleErrors=0, apiFailures=0` in the run's own JSON. What
  earlier could not be claimed — the only transcript then was the starved `tools003-c0674cb8b-browser-witness-r8.txt`
  (§4) — is claimed now. The remaining limit is the viewport: the render evidence is the walk's own
  1280×720, not a pass on the operator's 4188 preview, and that click is still the owner's.
* It does not prove the entitlement path through the administrator's own window for the signed-in
  identity. The preview login offers demo personas, and Admin > Users mints its own `usr-…` ids, so no
  served window can attach a profile to the persona the witness signs in as. Phase D proves the served
  route's behaviour for a directory account; the persona's own box is opened with the product's
  `SecurityProfileStore.assign_profile` — the same call `PATCH /administration/users/<id>/profiles`
  makes — and every consequence of it is read back over HTTP.
* It does not decide D2-D5.
