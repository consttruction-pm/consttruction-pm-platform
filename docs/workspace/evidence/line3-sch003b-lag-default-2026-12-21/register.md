# Unit 10 (SCH-003b) - an unselected lag calendar means Successor

Date: 2026-12-21. Line 3 (Help v26 audit and coverage matrix). Branch `feat/line3-sch003b-lag-default-successor`.
`fd9e6892e4fc` is the `origin/main` commit this branch started from (`f5ed58458^`): the Tests and Non-vacuity legs
below ran on that base with this unit's diff applied, and the Help-basis code is the tree of the unit's code commit
`f5ed58458` plus its docs-only follow-up `fa7b49956`, which are the commits CI verifies. This unit closes the
deviation unit 9 recorded as "carried as its own unit".

## Help v26 basis

"Calendar for scheduling Relationship Lag: Select a calendar to calculate the lag between predecessors and successors for all activities. If you do not select a calendar, Successor Activity Calendar is used to calculate lag."

- Corpus: `docs/reference/help/engineering-v26/pages.txt:32043-32048`, Chapter 14 ("Chapter 14" heading at `pages.txt:32033`), printed p. 78 of 187
  (footer at `pages.txt:32085`). The same Note repeats immediately below at `pages.txt:32049-32050`.
- Reaching procedure *Choose a calendar for relationship lag*: `docs/reference/help/engineering-v26/pages.txt:16179-16188` - "1. Choose Tools,
  Schedule. 2. Click Options. 3. On the General tab, select a calendar in the Calendar for
  Scheduling Relationship Lag field" plus its Note - Chapter 6 (heading at `pages.txt:16154`),
  printed p. 34 of 61 (footer at `pages.txt:16207`).
- Help names four choices and gives the unselected field exactly one meaning: the successor's
  own activity calendar. No page says an unset field means the project calendar.

## Help citation re-pin

Unit 9 pinned those two passages to `pages.txt:32641-32646` and `pages.txt:16474-16483`, which on
this corpus are the *Import Domain Users* dialog and the resource-leveling steps; the prose it
quoted was verbatim, and the printed-page attributions (78 of 187, 34 of 61) were already right, so
only the line numbers moved. A case-insensitive search of `engineering-v26/pages.txt` for
"Relationship Lag" answers `pages.txt:598` (the table of contents, whose page column also reads 34),
`pages.txt:16179-16188` and `pages.txt:32043-32050`; `user-guide-v26/pages.txt` answers nothing.
Every replacement is digit-for-digit the same length, so no line, column or table width moved.

- Re-pinned sites: 33 across 22 files (2 docs, 7 src, 9 tests, 4 web).
- SWEEP_COMPILE files=16 bad=0 []; the legs that quote Help went green again after the sweep: 123 passed in 49.19s.

## Prior state

Four sites disagreed with that sentence and a fifth already obeyed it.

| Site | Was | Now |
|---|---|---|
| `ScheduleOptions.relationship_lag_calendar` default | `PROJECT_DEFAULT` | `SUCCESSOR` |
| Snapshot parser missing-key fallback | `PROJECT_DEFAULT_CALENDAR` | `SUCCESSOR_ACTIVITY_CALENDAR` |
| Import of `calendar_for_relationship_lag` | `predecessor*` wins, every other label and every absent field became `PROJECT_DEFAULT` | Help's four labels map to their four options; absent or unrecognised becomes Successor |
| `project.data_date.update` option rebuild | lowercase names no shipped enum carries (`"earliest"`, `"start_float"`, `"critical_float"`, `"retained_logic"`, `"early_start"`, `"project_default"`, `"date_based"`) | values taken from the enums the same code reads |

The time-aware engine was already Help-shaped: `src/construction_pm/scheduling/calendar_context.py:402`, witnessed by
`tests/scheduling/test_time_schedule.py:644`. The flip changes behaviour rather than a label
because the day-based resolver treats the two options differently: `src/construction_pm/scheduling/calendar_context.py:163` returns
`src/construction_pm/scheduling/calendar_context.py:164`, while `SUCCESSOR` returns the successor's effective activity calendar
(`src/construction_pm/scheduling/calendar_context.py:161`).

## Changes (measured path:line)

- `src/construction_pm/scheduling/schedule_options.py:98` - Help's unselected meaning, corpus citation above it.
- `src/construction_pm/schedule_snapshot_materializer.py:352` inside `parse_schedule_options_payload` (`src/construction_pm/schedule_snapshot_materializer.py:240`).
- `src/construction_pm/importing/reference_persistence.py:1220` (new), called from `src/construction_pm/importing/reference_persistence.py:1264`; its unset branch is `src/construction_pm/importing/reference_persistence.py:1237`.
- `src/construction_pm/ai_action_data_date_tools.py:229` and `src/construction_pm/ai_action_data_date_tools.py:250` in the AI data-date rebuild. Those fallbacks are unreachable
  through `get_settings` today - `_settings_dto` emits every field
  (`src/construction_pm/p6_schedule_snapshot_publication_api.py:83-106`) - so this is contract
  hygiene on a dead branch; it is proved on a partial payload (`tests/test_ai_action_data_date_tools.py:436`).
- Read path untouched: `src/construction_pm/scheduling/calendar_resolution.py:111` still lets a per-relationship assignment override the
  project-wide option.

## Tests with the unit's diff over `fd9e6892e4fc`

| Leg | Result |
|---|---|
| `tests/scheduling/test_schedule_options.py` | 37 passed in 4.65s |
| `tests/scheduling/test_calendar_resolution.py` | 31 passed in 11.15s |
| `tests/test_schedule_snapshot_materializer.py` | 70 passed in 10.36s |
| `tests/test_reference_persistence.py` | 8 passed in 44.24s |
| `tests/test_ai_action_data_date_tools.py` | 10 passed in 9.57s |
| `tests/test_scheduling_code_reference_api.py` | 5 passed in 7.14s |
| `tests/test_p6_relationship_lag_api.py` (unit 9) | 21 passed in 6.55s |
| `tests/test_p6_relationship_lag_http_routes.py` (unit 9) | 16 passed in 22.78s |
| `tests/test_project_schedule_settings_repository.py` | 7 passed, 1 skipped in 6.12s |
| `tests/test_schedule_evaluator.py` | 16 passed in 5.56s |

Gate legs are whole scopes, not samples:

| Leg | Scope | Result |
|---|---|---|
| A | `tests/scheduling` | 1698 passed, 32 skipped, 1 warning in 245.52s (0:04:05) |
| B | every test file that constructs `ScheduleOptions` (24 files) | 360 passed, 32 skipped in 124.32s (0:02:04) |
| C | unit-9 lag legs, calendar repository, activity operations, production route wiring | 87 passed in 29.07s |

COMPILE_GATE files=13 bad=0 []

The same six files answer `161 passed in 82.14s (0:01:22)` on the branch head after the then-latest
`origin/main` was folded in (a merge commit, no code change). `origin/main` moved once more before landing -
one commit, 17 files, of which three paths meet this unit's diff - and the head the second merge commit
produces is what CI verifies: those ten files (the six, unit 9's two lag legs, and the two test files the
incoming commit added) answer `265 passed in 62.56s (0:01:02)`, the merged-tree sweep is
`COMPILE_GATE files=22 bad=0 []`, `tsc --noEmit` is clean, and `npm test` in `apps/web` exits 0 with
`2979 pass, 0 fail, 0 skipped` in its tsx suite plus five further node suites also at 0 fail. Both merges
carry every line each side added, checked line by line against each author's own diff rather than by
length, so the tree CI checks is the tested tree.

### The numeric witness

A works Mon 2026-09-21 for one day on the predecessor calendar, B works on the successor
calendar that loses Wed 2026-09-23, the relationship is FS with a 3-working-day lag
(`tests/scheduling/test_calendar_resolution.py:928`):

| Project-wide lag calendar | Published successor start |
|---|---|
| unselected (this unit's default) | 2026-09-28 |
| Successor Activity Calendar | 2026-09-28 |
| Project Default Calendar | 2026-09-25 |
| Predecessor Activity Calendar | 2026-09-25 |
| 24 Hour Calendar | 2026-09-25 |

The resolved resolver is also pinned by identity, so a passing date cannot come from the wrong
calendar (`tests/scheduling/test_calendar_resolution.py:921`).

## Non-vacuity (six planted mutants, each restored byte-identically)

| Mutant | Tally under the mutant | Restore digest |
|---|---|---|
| `M1-shared-core-default` | 3 failed, 65 passed in 5.47s | sha256 `20e0046e5045` |
| `M2-materializer-fallback` | 1 failed, 69 passed in 6.71s | sha256 `4f149d842ad4` |
| `M3-import-unset-branch` | 1 failed, 7 passed in 22.98s | sha256 `3922d48a0201` |
| `M4-import-explicit-project-default` | 1 failed, 7 passed in 22.57s | sha256 `3922d48a0201` |
| `M5-ai-tool-lowercase-fallback` | 1 failed, 9 passed in 6.80s | sha256 `e763e6d6d011` |
| `M6-resolution-of-project-default` | 2 failed, 29 passed in 3.02s | sha256 `31857772bfb4` |

`M1` reverts the unit itself and reddens both the default leg and the numeric witness. `M6`
mutates the resolver branch rather than the default, which is what proves the two-branch
distinction the table above depends on. `M4` keeps the mapping honest in the other direction:
an explicit Project Default is a selection and must not be rewritten to Successor.

## Ledger effect

- `matrix line 79` (SCH-002) is untouched: its register-row and successor-start witness does not
  depend on the project-wide default, and its leg stayed green inside gate leg B.
- `matrix line 80` (SCH-003): the clause "the project-wide relationship lag calendar is stored and
  consumed" now names Help's unset meaning and points at this register.
- `node docs/qa/tools/v26-help-parity-audit/build-help-coverage-matrix.mjs --check` passes on the
  tree with this unit's section 2.1 row inserted: coverage ledger matches its inputs: 974 Help topics. (measured with the unit-10 section 2.1 row already inserted).
- One new section 2.1 row carries the same citations. Status stays **WIRED_WRITE**, and the
  generated ledger row keeps its `AREA_REVIEWED` verdict because
  `docs/qa/tools/v26-help-parity-audit/build-help-coverage-matrix.mjs:301` derives it and `:482` writes the file; no TSV row
  was hand-edited.

## CI carry from unit 9

Actions run `50773633636` (check-run 156682169553 name=postgres status=completed conclusion=success head=5e1a6f445b6a url=https://github.com/consttruction-pm/consttruction-pm-platform/actions/runs/50773633636/job/156682169553) - the Postgres twin delete leg (`delete_relationship_lag`, `src/construction_pm/calendar_master_repository.py:629`) really ran in
CI on PR #2650, so the local skip unit 9 had to record now has a CI witness.

## Limits

- No served-browser leg was affordable on this host, so the editor's preselected option is
  proved at the contract surface (`tests/test_scheduling_code_reference_api.py:70`), not in a browser.
- Existing stored rows are unaffected by design: `src/construction_pm/project_schedule_settings_repository.py:141` refuses a payload that omits
  any option field, and all three shipped reference projects store `Predecessor Calendar`
  (`tests/test_reference_persistence.py:251`). A stored Project Default is a selection, not an unset field, so this unit does
  not rewrite stored rows.
- `tests/test_ai_action_data_date_tools.py:462` records that an explicit stored choice survives the tool rebuild.
