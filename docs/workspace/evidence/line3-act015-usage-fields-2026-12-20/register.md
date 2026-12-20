# ACT-015 Activity Usage Spreadsheet Fields + Spreadsheet Options unit register

- Date: 2026-12-20
- Branch: `feat/line3-act015-usage-fields-2026-12-20`, PR #2629. Unit head `a3ac4479d` was cut on
  `origin/main` `491476007` (measured empty with `git log --oneline HEAD..origin/main` at gate time); main
  then moved to `1f850eb93` (ADM-004d, #2627), so the branch merged it as `bf52477b8` and every gate below was
  re-run on that combined tree. The merge kept main's ADM-004 §2 row and its §2.1 row byte-identical (proved
  by line comparison against `git show origin/main:…`, merged file = main's 706 lines plus this unit's row).
- Matrix row: ACT-015 (line 56); status stays **WIRED_READ**; the "no column/field chooser" gap on the row
  is closed.

## Help authority

Corpus: `docs/reference/help/engineering-v26/pages.txt` (P6 Professional V26, G57535-02). Printed pages are
the footer that closes each cited range.

- Ch.7 "The Activity Usage Spreadsheet", p.37 of 48, `:19676-19688`: activity data in spreadsheet form;
  "Display the Activity Usage Spreadsheet in the top or bottom layout of the Activities window"; the right
  pane shows timescaled values and "you can specify the data fields you want to include".
- Ch.7 past-period-actual note, p.38 of 48, `:19699-19706`: the Financial Period Value section is available
  only when the range of financial periods is defined on the User Preferences, Application tab.
- Ch.7 "Select Activity Usage Spreadsheet fields", pp.39-40 of 48, `:19781-19806` and `:19815-19816`:
  right-click in the spreadsheet → Spreadsheet Fields; add one, add all, remove one, remove all ("You must
  select at least one field to display in the spreadsheet."), change field order left/right, then OK / Apply
  / Default.
- Ch.7 field inventory, p.42 of 48, `:19922-19923`: "Budgeted or Planned Units" and "Remaining (Early)
  Units" are the named editable-with-privilege fields.
- Ch.5 "Create a future period bucket planning layout", p.51 of 68, `:13415-13420`: Spreadsheet Fields →
  Customize, move "Budgeted or Planned Units" and "Remaining Early Units" to the Selected Options list,
  remove the others, "Click Apply, OK."
- Ch.8 "Select spreadsheet data fields", p.21 of 31, `:21365-21377`: a choice of default spreadsheet fields
  or Customize, reached from the Display Options bar via Top/Bottom Layout Options.
- Ch.14 "Fields dialog box", p.65 of 187, `:31390-31410`: Available Options (grouped by category) / Selected
  Options, add, add all, remove, remove all, two position buttons, Apply, "Default: Click to apply the
  default spreadsheet fields", Edit Title.
- Ch.14 "Spreadsheet Options dialog box", p.167 of 187, `:36592-36605`: "Use the Spreadsheet Options dialog
  box in the Activity Usage Spreadsheet and Resource Usage Spreadsheet to display the timescale based on an
  average value you specify"; Calculate Average, Divide Interval Totals By, Base on Hours Per Timeperiod
  (1h Hour, 2h Shift, 8h Day, 40h week, "and so on"), Unit of Measure.
- Ch.5 future-bucket limit list, p.34 of 68, `:12476-12477`: "You choose to calculate average values for the
  spreadsheet in the Spreadsheet Options dialog box" is itself a reason buckets cannot be edited.

## What ships

- `apps/web/src/workspace-usage-spreadsheet-options.ts` (new, 907 lines): the field catalogue and the two
  dialogs.
  - `ActivityUsageFieldId` (`:43`) and `ACTIVITY_USAGE_FIELD_CATALOGUE` (`:65-116`) — seven fields, four
    stored
    time-interval fields (Budgeted or Planned Units / Cost, Remaining (Early) Units / Cost, read from
    `AssignmentPeriod.units/cost/remainingUnits/remainingCost`) and three Financial Period Value fields
    carried as definitions only. `ACTIVITY_USAGE_STORED_FIELD_IDS` (`:117`) is the addable set;
    `ACTIVITY_USAGE_FINANCIAL_PERIOD_FIELD_REASON` (`:169`) is Help's own precondition text in English and
    Persian.
  - `ACTIVITY_USAGE_DEFAULT_FIELDS` (`:129`) and `ACTIVITY_USAGE_FIELD_PRESETS` (`:145`) — Help names the
    default-pair fields (`:13416-13420`) but never lists CUBI's stored defaults; see Conservative decisions.
  - `normalizeActivityUsageFields` (`:207`), `activityUsageMetricField` (`:223`), scoped storage keys and
    `readActivityUsageFields` / `storeActivityUsageFields` (`:227-271`), so a field list is per
    tenant/project/window like the other bottom-view preferences.
  - `ActivityUsageSpreadsheetOptions` + `normalizeActivityUsageSpreadsheetOptions` + read/store
    (`:272-454`) — Help's four Spreadsheet Options settings, defaults `calculateAverage: false`,
    `divideIntervalTotalsBy: null`, `baseOnHoursPerTimeperiod: false`, `unitOfMeasure: "days"`;
    `positiveDecimalText` (`:306`) accepts a positive decimal and rejects the rest.
  - `workingDaysInInterval` (`:328`) and `hoursPerTimeperiod` (`:347`) — Help's Base on Hours Per Timeperiod
    increments from the calendar pattern it prints (8h Day, 40h week) by counting Monday-Friday days inside
    each interval; `activityUsageAverageDivisor` (`:377`) resolves the divisor and, when the increment cannot
    be derived, returns one of three stated stall reasons instead of dividing by a guessed number.
  - Draft API (`:455-538`) — `createActivityUsageFieldsDraft`, select, add, add-all, remove, remove-all,
    move by id, move the active field; removing the last field keeps the draft empty so the dialog can show
    Help's refusal (`:19794`) rather than silently re-adding a field.
  - `renderActivityUsageFieldsBody` / `renderActivityUsageFieldsDialog` / `openActivityUsageFieldsDialog`
    (`:539-717`) — the two-column Available/Selected chooser with section headings, disabled Financial Period
    Value rows carrying Help's title text, error row, Default/Cancel/Apply/OK footer, selection required, and
    a re-mount on every step.
  - `renderActivityUsageOptionsBody` / `renderActivityUsageOptionsDialog` /
    `openActivityUsageOptionsDialog` (`:718-878`) — Calculate Average checkbox, Divide Interval Totals By
    (readonly and auto-filled while Base on Hours Per Timeperiod is marked), Base on Hours Per Timeperiod,
    Unit of Measure select, a live state line ("Each interval total is divided by 5."), and the note that
    averaging changes display only, not the stored period facts.
  - `activityUsageSpreadsheetMenuItems` (`:879-907`) — the spreadsheet context menu rows: Spreadsheet Fields
    with the preset flyout plus Customize…, and Spreadsheet Options….
- `apps/web/src/workspace-activity-usage.ts`: `buildActivityUsageSpreadsheet` (`:253`) now builds one series
  per selected field (`ActivityUsageFieldSeries`, `:69`) with exact BigInt decimal sums
  (`addDecimalText`) and the averaged copy of each interval total; `renderSpreadsheet` (`:453`) paints the
  Activity/Field row header, one `<tr>` per activity × field, per-field column totals and grand totals in the
  `tfoot`, the `data-usage-fields` / `data-usage-avg-divisor` surface attributes, the empty-field note, and
  the summary sentence that states the divisor actually applied; `renderControls` (`:362`) carries the
  Spreadsheet Fields… and Spreadsheet Options… buttons; the units/cost metric `select` stays on the profile
  only (Help "Activity Usage Profile Options", Data tab, `:19126-19129`, p.27 of 48); `model.rows/periodTotals/grandTotal` keep aliasing the primary series
  so the pre-existing 14 usage tests read the same values as before.
- `apps/web/src/workspace-view.ts`: imports (`:142-151`); click router for the two buttons (`:2185`,
  `:2189`) and the shared `closest("[data-…]…")` selector (`:1720`); the new `usage-spreadsheet` context kind
  (`:2687`) and its classifier (`:2785`); menu builder (`:3170`) and menu label (`:3188`); preset/customize
  command routing (`:3289-3291`, `:3410`, `:3413`); preference helpers `usageFields`,
  `usageSpreadsheetOptions`, `usagePeriodStarts`, `applyUsageFields`, `applyUsageSpreadsheetOptions`,
  `openUsageFieldsDialog`, `openUsageOptionsDialog`, `applyUsageFieldPreset` (`:3600-3686`); the render
  passes `fields` and `spreadsheetOptions` (`:3717-3718`); Bottom Layout Options gains a
  usage-spreadsheet section with the Spreadsheet Fields… / Spreadsheet Options… rows (`:7997-8004`) next to
  the existing `usage-spreadsheet` option (`:7984`).
- `apps/web/styles.css:8051-8084` and `apps/web/public/styles.css`: the two dialog stylesheets stay
  byte-identical (`identical: true 571710 571710`).

## Conservative decisions

- The three Financial Period Value fields are listed but disabled with Help's own precondition sentence
  (`:19703-19705`). CUBI stores no financial-period range on User Preferences, Application, and the earned
  value period facts are project-level (`EarnedValuePeriodFact`), so per-activity financial-period actuals
  would be invented data; a disabled row with a reason is the honest state.
- The default field list is Help's worked example — Budgeted or Planned Units plus Remaining (Early) Units
  (`:13416-13420`) — because the corpus says a spreadsheet shows "one of three default spreadsheet fields"
  (`:21365-21367`) without ever naming them. The preset flyout is therefore CUBI's own list, not a Help
  catalogue; `all-stored` covers the four fields CUBI actually stores.
- Averaging is display-only. The stored `AssignmentPeriod` units/cost are never rewritten, and both the
  dialog note and the summary sentence say which divisor was applied.
- Where the hours-per-timeperiod increment cannot be derived (no period starts, a non-calendar unit, or an
  interval longer than the inference cap) the divisor is refused and the spreadsheet shows undivided totals
  with the reason, rather than dividing by a guessed number and printing zeros.
- The chooser is reachable where Help puts it for this view (right-click in the spreadsheet, `:19782`) and
  additionally on the controls bar and inside Bottom Layout Options; the top-layout path (`:19680`,
  `:21370-21371`) stays open because the top-layout select is still a hardcoded-English disabled list
  (`workspace-view.ts:7978`).

## Tests and checks (this branch, 2026-12-20)

New suite `apps/web/src/workspace-usage-spreadsheet-fields.test.ts` (819 lines, 23 legs) covers: the
catalogue/storage/menu model; normalization and presets; storage round-trips; junk, throwing-storage and
null-input refusal; `positiveDecimalText`; `hoursPerTimeperiod` 40h/week, 16h over a 4-day interval, 8h for a
single day, and the null stall paths; divisor resolution including the "typed increment is used instead" and
"shown undivided" wordings; per-field series tallies `[budgeted_units units 4, budgeted_cost cost 4,
remaining_units units 2]` with a `null` second-period total and grand total `3.5`; the legacy single-field
path; averaging by a manual divisor (1.5/1.5, 3/2, 4.5/3.5, grand 8), by the auto weekly 40h divisor, and the
stalled case that keeps 9/7; four renderer shapes; the Persian paint (`فیلدها: …`, `جمع · …`,
`در دسترس نیست: دامنهٔ دوره‌های مالی`, `جمع هر دوره بر 40 تقسیم می‌شود (ساعت هر دوره).`); the chooser body
(disabled financial rows with Help's title, `aria-selected`, hidden error, footer buttons); the emptied-draft
error; the dialog frame; the options body (manual, auto readonly `value="40"`, off); a step-by-step draft run
over Help p.39 steps 2-7; the context-menu command list; and a view-level `renderMainWorkspace` leg that
seeds the stored bottom layout, fields and options and asserts `data-usage-fields="budgeted_cost
remaining_units"`, `data-usage-avg-divisor="2"`, `data-value="187.75"`,
`<option value="usage-spreadsheet" selected>` and both buttons.

Sequential full-file leg (`node --import tsx --test src/<file>.test.ts`, one process at a time), all exit 0,
0 skipped, 0 failed — re-run on the combined tree `bf52477b8` as 24 files / 650 tests (the 19-file / 375-test
pass below is the pre-merge leg on `a3ac4479d`, kept for the record):

| Suite | Result |
|---|---|
| `workspace-usage-spreadsheet-fields.test.ts` (new) | 23 passed |
| `workspace-activity-usage.test.ts` | 14 passed |
| `resource-usage.test.ts` | 9 passed |
| `workspace-view.test.ts` | 144 passed |
| `workspace-desktop-shell.test.ts` | 86 passed |
| `workspace-tab-groups-view.test.ts` | 13 passed |
| `workspace-network-layout.test.ts` | 12 passed |
| `workspace-localization.test.ts` | 11 passed |
| `workspace-auto-reorg.test.ts` | 9 passed |
| `workspace-profile-options.test.ts` | 8 passed |
| `workspace-network-box-template.test.ts` / `workspace-network-positions.test.ts` / `workspace-network.test.ts` | 7 each |
| `workspace-network-copy-from.test.ts` | 4 passed |
| `workspace-command-help.test.ts` | 4 passed |
| `workspace-activity-scale.test.ts` / `workspace-resize.test.ts` / `workspace-scheduling-reference.test.ts` | 5 each |
| `workspace-view-submenu-navigation.test.ts` | 2 passed |
| merged tree only — `workspace-administration.test.ts` | 175 passed |
| merged tree only — `workspace-dialogs.test.ts` | 59 passed |
| merged tree only — `workspace-code-dictionary.test.ts` (main's new suite) | 22 passed |
| merged tree only — `workspace-codes.test.ts` | 14 passed |
| merged tree only — `workspace-permissions.test.ts` | 5 passed |
| `tsc -p tsconfig.build.json --noEmit` | exit 0 on both `a3ac4479d` and `bf52477b8` |
| `scan-shortcut-catalogue.mjs --check` | exit 0 on both heads (27 shortcut rows) |
| `build-toolbar-parity.mjs --check` | exit 0 on both heads (139 Help rows, 139 verdicts) |
| `build-help-coverage-matrix.mjs --check` | exit 0 on both heads (974 Help topics) |
| `apps/web/styles.css` vs `apps/web/public/styles.css` | `identical: true 571710 571710` on both heads |

The server half of main's #2627 (`tests/test_p6_code_separator_v26.py` and the other Python suites) is not run
on this host (no Python on PATH, ~0.5 GB free); GitHub Actions runs it on the combined head and its verdict is
in the PR checks.

## Line-3 housekeeping carried by this PR

The charter's stale-`C:`-path sweep ran over line 3's own evidence files. Three registers carry reproduction
commands that no longer resolve, and each now states it:
`line3-sch007-non-driving-types-2026-12-10/sch-007-audit-and-plan.md` (pytest `cd`/`PYTHONPATH` block),
`line3-res007-future-buckets-2026-12-13/res-007-future-bucket-planning-audit.md` (§6 `cd`), and
`line3-audit-followup-2026-12-07/util-001-global-change-status.md` (Preview-server `PYTHONPATH`).
Two other hits are deliberately left verbatim because they are recorded output rather than instructions:
`line3-pro004-suspend-resume-2026-12-12/pro004-suspend-resume-audit.md:114` (a logged `MODULE_ORIGIN=`) and
`line3-audit-followup-2026-12-07/trk-002-tracking-layout-register.md:56` (a path a log reported), plus
matrix line 185 (the TOOLS-005 row's witness sqlite path). No historical transcript was rewritten.

## Remaining / limits

- Not VERIFIED: no served-browser witness ran on this head, so the chooser's interactive DOM path (real
  `<dialog>`, `showModal`, click routing) is proven only through the pure draft functions and the HTML string
  shape that this repo's fake DOM allows.
- Still open on ACT-015: future-period bucket editing (Help's bucket vocabulary is `:12410-12412`, p.33 of 68,
  and its averaging block on editing is `:12476-12477`, p.34 of 68), left-pane "Customize Activity Usage
  Spreadsheet columns" (`:19740-19742`, p.38 of 48), Edit Title and Group and Sort By → List from the Fields
  dialog (`:31393-31394` and `:31410`, p.65 of 187), the Financial Period Value fields until a period range
  exists (`:19703-19705`, p.38 of 48), and the top-layout display (`:19680`, p.37 of 48).
- The Resource Usage Spreadsheet sibling topics (`:20040` p.44 and `:20131-20133` p.46 of 48; `:21902` p.30
  of 31) are untouched; this unit is the activity view only.
- Ledger state: `help-topic-verdicts.tsv` has no hand verdict row for "Select Activity Usage Spreadsheet
  fields" or "Spreadsheet Options dialog box" (its Ch.7 rows stop at the Activity Network topics), and the
  generated `help-coverage-matrix.tsv:641` keeps that topic at `AREA_REVIEWED` from the area evidence
  (`activity-usage-v26:VERIFIED` among others). This unit deliberately does not add a verdict row for it; the
  unit evidence is this register plus the matrix §2.1 row, and a later enumeration pass can promote the topic
  with a browser witness.
