# SCH-005 - Resource leveling and the leveling log (matrix line 82)

Measured 2026-12-19 on branch `feat/line3-sch005-leveling`, base `origin/main` `9b0298a7f`
(the WS-010 landing). Row moved `NOT_AUDITED -> WIRED_WRITE`.

## What is already there, read out of the shipped code

The server half is a real contract. `src/construction_pm/level_resources.py` builds
`p6-level-resources.v1`: the eight stored controls Help draws in the Level Resources dialog
(`LEVELING_OPTION_KEYS` :53-62), the thirteen Help priority rows each annotated with
`engine_applied` (:67-93), the resources the project knows, and the defaults read from the
engine's own `ScheduleOptions` dataclass (:96-99). `build_level_resources_catalogue` (:131)
delegates its authorization to the settings read and never writes (:141-143).
`src/construction_pm/http/leveling_log_routes.py` documents its whole surface in its own
docstring (:1-14): list, catalogue, `by-run/<identity>`, `<id>`, `<id>/export` "the log-file
form, with its content hash", and every write answered by `LEVELING_LOG_IMMUTABLE`.

The client half is wired end to end. `workspace-desktop-shell.ts:1649` carries the Project-menu
row, `:1698` the Tools row labelled "Level Resources…" with the `Shift+F9` caption, and `:2223` the
chord record `{ key: "F9", shift: true }` that CB-18 bound to the same command; both rows are
disabled only for a project with no loaded activities. `workspace-dialogs.ts:2465-2496` renders the six Help controls,
the priority table (non-applied rows `disabled` with the localized reason at :2409 and the note at
:2485), the Select Resources box and the Run/Reload buttons. `main.ts:5142-5185` is the run chain:
read stored settings -> validate the draft -> write the leveling slice onto the settings CAS with
`expected_record_revision` (`buildSettingsBody`, `workspace-level-resources.ts:408-428`) ->
`runAuthoritativeSchedule` -> read `/p6/leveling-log/by-run/<identity>` -> parse -> render conflicts.

Help's "Automatically Level Resources When Scheduling" (engineering `pages.txt:16491-16494`) has no
checkbox of that name, but the behaviour it describes is present: the options the dialog saves are
schedule options, and `schedule_evaluator.py:193` with `_resource_leveling_requested` (:540-551)
performs the leveled calculation inside every schedule run that carries a leveling field.

## Executed on this head

| leg | result |
|---|---|
| 1 `tests/test_leveling_log_model.py` | 28 passed (`sch005-leg1-model.txt`) |
| 2 `tests/scheduling/test_resource_leveling.py` + `test_leveling_scheduler.py` | 115 passed (`sch005-leg2-scheduler.txt`) |
| 3 `tests/test_leveling_log_routes.py` + `test_leveling_log_persistence.py` + `test_level_resources.py` | 70 passed (`sch005-leg3-routes.txt`) |
| 4 `workspace-level-resources.test.ts` + `workspace-dialog-open-state.test.ts` | 25 tests, 25 pass, 0 fail (`sch005-leg4-client.txt`) |
| 5 `--collect-only` over the six server files | 213 collected = 28+115+70, so no leg was short (`sch005-leg5-collection-census.txt`) |
| 6 every `data-lr-*` selector the browser witness queries, against today's renderer | 13/13 present, planted-absent control reported (`sch005-leg6-witness-selectors.txt`) |
| 7 `tsc --noEmit` | exit 0 (`sch005-leg7-tsc.txt`) |

Named tests carry the sharp edges: `test_unsupported_leveling_priority_fails_closed`,
`test_missing_authoritative_late_date_priority_fails_closed`,
`test_priority_tie_falls_back_to_activity_id`,
`test_a_role_only_writer_is_told_the_privilege_is_missing_not_the_log_frozen`,
`test_a_read_needs_the_ordinary_project_read_and_no_privilege_box`,
`test_open_export_and_by_run_each_answer_their_own_document`,
`test_catalogue_reads_stored_leveling_settings_and_annotates_the_priority_rows`,
`test_catalogue_route_is_read_only`.

## Divergences, costed rather than hidden

D1 - five of the thirteen Help leveling priorities are not engine-applied:
`original_or_planned_duration`, `planned_finish`, `project_planned_start`, `project_priority`,
`remaining_duration`. They are listed in the catalogue as `engine_applied: false`, greyed out in
the dialog, and refused by `leveling_boundary.py:133-143` with `UNSUPPORTED_LEVELING_PRIORITY`.
For three of them the input data does not exist in the leveling model at all
(`test_backward_leveling_rejects_priority_fields_without_distinct_schedule_data[planned_finish]`,
and the two project-level fields are enterprise state the single-project input never carries), so
parity is a server model change, not a comparator edit. Option A: extend `_priority_value`
(`resource_leveling.py:447`), `SCHEDULER_LEVELING_PRIORITY_FIELDS` (`leveling_boundary.py:119`)
and the forward/backward sort paths (:841, :1110, :1226) for the two duration fields only, which
leaves the row honestly at five-minus-two. Option B: leave as is, since the refusal is visible and
localized. Owner's call.

D2 - Help's "Log to File" is answered by the immutable leveling-log register plus
`<id>/export` "the log-file form, with its content hash", not by a filesystem write. The dialog
states this to the user at `workspace-dialogs.ts:2456`.

D3 - there is no standalone Leveling Log window. The catalogue publishes `leveling_log_base_path`
and the client parses it (`workspace-level-resources.ts:238-240`), but no renderer or action uses
it, and the only read the client performs is `/by-run/<identity>`; list, single-row and export
reads exist server-side with no caller.

D4 - Help's "Automatically Level Resources When Scheduling" is reached through the Schedule
Options field set (`schedule-cycle.ts:892-898` labels the same keys) instead of a named checkbox in
the Level Resources dialog, so the user sees persistence rather than a switch.

D5 - Help sorts numbers, then letters, then blanks (`engineering pages.txt:16352-16353`) while the
engine fails closed when an activity has no authoritative value for the chosen priority. CUBI's
behaviour is louder than Help's but different; changing it would mean inventing a sort position for
missing data.

D6 - the "Level Resources option" privilege is real and catalogued (`privilege_gates.py:288` reads
it out of the committed administration text at p.489, `security_privileges.py:676-681`, gate rule
:551-556), but the rule is attached to writes on `/p6/leveling-log`, which the client never makes.
The leveling action itself goes through the settings write and the schedule run, which answer to the
scheduling permission. Enforcing Help's sentence means gating a settings write whose leveling keys
actually changed - an authorization change on a route shared by the other scheduling rows.
Recorded as a decision, not built here.

## Blocked, stated rather than papered over

No current-head run of `apps/web/e2e/level-resources-v26.mjs`. Free RAM measures 1.81 GB against the
full-stack preview boot's ~2.6 GB floor and no listener answers on 4216 or 3000. The last live
browser pass is the CB-16 record in `docs/qa/tools/v26-help-parity-audit/toolbar-verdicts.tsv`
line 120: 4 pass / 0 fail with 0 API failures and 0 console errors from tree `2b69e9c0b`, landed by
`dd9034f51` (PR #2305, 2026-12-08); that head is not an ancestor of main because the PR was
squashed. Leg 6 shows the witness's DOM contract is still intact on this head, so the re-run is a
boot problem, not a rewrite. The row is `WIRED_WRITE`, not `VERIFIED`, and the re-capture is owed
with the next unit that gets a browser window.
