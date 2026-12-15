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
| `<Application>` | 23046 | 425 | "Required. The path and name of the .exe file to be opened." |
| `<EnableIfNoProjects>` | 23048-23049 | 425 | "Required. Specifies whether the application should show in the tools menu even if there are no projects open." |
| `<Parameters>` | 23064 | 426 | "Optional. Specifies any parameters to be passed to the application." Then 22 tokens (23067-23088), beginning `$USER`, `$ENC_PASSWORD`, `$PROJECT_IDS`, `$CURRENT_DBNAME`. |
| `<VisibleInMenu>` | 23092-23093 | 426 | "Required. Specifies whether the menu item should be visible in the Tools menu. Possible values are Y and N." |
| `<Working_Dir>` | 23094-23096 | 426 | "Required. The working directory of the application to be called." |

Two display rules decide the menu, and they are the row's acceptance criteria:

* 23089-23091 (p. 426): "If you specify the $PROJECT_CODES or $PROJECT_IDS parameters, the menu
  item will be disabled on the Tools menu when you do not have any projects open." `<EnableIfNoProjects>`
  (23048) is the override for showing a row with nothing open, and 23089-23091 is the exception to it.
* 23092 (p. 426): `<VisibleInMenu>` N keeps the entry defined but out of the menu.

Who may change the dictionary is Chapter 14's Admin > Security Profiles, two separate options
(pages 485 and 489 of the corpus; footers "Page 31 of 49" and "Page 35 of 49"):

* 26202-26204: "Administer Global External Applications option — Determines whether the profile will
  enable users to create, modify, and remove entries in the list of global external applications in
  P6 Professional."
* 26415-26416: "Administer Project External Applications option — Determines whether the profile will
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
`1ab097a32`: SC-30 #2469 and the AI-assistant tool wiring #2468) = final head.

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
External Applications feature" (26416). This unit reads that as: the project box guards project-scope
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
not rolled back, so a refused privileged write leaves an account behind. It reproduced in both witness
runs (`usr-d4ab1d843bd81a5b`, then `usr-ff1a2a3d365f3e59` from the green run recorded below). Root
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
`tools003-served.json`, the merge-attribution file per combined head, and the gate log per head.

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
* The render evidence is the walk's own 1280×720 pass (scenario 11), not a pass on the operator's 4188
  preview; that click is still the owner's.
* It does not prove the entitlement path through the administrator's own window for the signed-in
  identity. The preview login offers demo personas, and Admin > Users mints its own `usr-…` ids, so no
  served window can attach a profile to the persona the witness signs in as. Phase D proves the served
  route's behaviour for a directory account; the persona's own box is opened with the product's
  `SecurityProfileStore.assign_profile` — the same call `PATCH /administration/users/<id>/profiles`
  makes — and every consequence of it is read back over HTTP.
* It does not decide D2-D5.
