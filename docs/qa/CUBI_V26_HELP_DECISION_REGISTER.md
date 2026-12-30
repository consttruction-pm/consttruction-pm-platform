# CUBI v26 — Help Decision Register

مالک: هر پرسش باز یا ابهام فقط از Helpهای پریماورا پاسخ داده می‌شود و به مالک برنمی‌گردد.
این فایل همان پاسخ‌ها را با نقل‌قول و شمارهٔ صفحهٔ چاپی ثبت می‌کند؛ پیاده‌سازی و تست با همین ارجاع‌هاست.

Authority corpus (all under `docs/reference/help/`):

| Corpus | Document id | Numbering used here |
| --- | --- | --- |
| `engineering-v26/pages.txt` | G57535-02, October 9 2026 | printed footer `Page N of M` of each chapter |
| `user-guide-v26`, `licensing-v26`, `reporting-guide-v26`, `visualizer-help-v26` | as shipped | printed footers |

Every page number below is the printed footer that closes the quoted block, so a
reviewer can find the sentence with one `grep` of the quoted phrase.

## Standing verdict rules

### V-1 — The owner-account exception is not a Help mismatch (owner ruling, 2026-12-06)

The evaluation account is the product owner's `GLOBAL_ADMIN` account, which carries
no data filter, no resource security and no project-access restriction. The owner
ruled that this exception is **not** counted as a mismatch with the Help in any final
evaluation: no row may be graded `PARTIAL` or `GAP`, and no verdict may be softened,
because the account used for the run sees more than a restricted user would. What a
row is graded on is whether the behaviour exists for an account that the Help says is
restricted, proven by the unit/HTTP tests that run as a project-admin or a viewer, not
by what the owner account happens to observe.

Scope of the ruling: every verdict line this unit has produced, including the
Preferences line (the Admin Preferences rows of Units 4-6 and the Chapter 12 rows of
`CUBI_V26_HELP_CAPABILITY_INVENTORY_2026-12-04.md`). Applying it changed no existing
row: grepping the `PARTIAL`/`GAP` reasons in the inventory, the parity matrix
`CUBI_V26_USER_PREFERENCES_PARITY_2026-12-03.md` and the cycle checklist
`CUBI_V26_PREVIEW_CURRENCY_CYCLE_CHECKLIST_2026-12-05.md` finds none that names the
owner account, `GLOBAL_ADMIN`, or an unfiltered run as its reason — those rows are
downgraded for missing behaviour, for a missing source document, or for missing live
data. The rule is recorded here so a later evaluation run cannot re-introduce the
downgrade, and so the Preview functional evidence rows are graded against a restricted
session (checklist item 4 already requires a management session, never
`GLOBAL_ADMIN`).

### V-2 (DR-5) — The 76/77 topic counts are void; the audit basis is 974 topic rows and 145 vote rows (owner ruling, 2026-12-08)

Any figure that said the v26 parity audit covers 76 or 77 topics is **void** and must
not be repeated in a report, a PR body, or a matrix row. The pair came from an early
draft of this line's status notes, before the corpus was expanded; no committed file
carries it, so nothing in the repository has to be rewritten to retire it — the number
is retired here instead.

The basis for every coverage percentage on this line is the two committed artifacts
themselves, and both counts are reproducible from them:

| Artifact | Count | How to re-check |
| --- | --- | --- |
| `tools/v26-help-parity-audit/help-coverage-matrix.tsv` | **974** topic rows (975 lines minus the header) | drop the header, count non-empty rows |
| `tools/v26-help-parity-audit/help-topic-verdicts.tsv` | **145** vote rows (146 lines minus the header) | same |

Splitting each file on its own line terminator and dropping the header gives the two
numbers.

The 974 rows decompose as 206 `AUDITED_ROW`, 704 `AREA_REVIEWED` and 64
`OUT_OF_SCOPE`, over 13 numbered `help_chapter` values and 109 distinct
`help_section` values, with 957 distinct `help_title` values.

**The third figure in the working brief — 30 chapters — is not reproducible from the
committed artifacts and is therefore not adopted here as a denominator.** What the
repository actually carries is 13 chapters and 109 sections in the matrix's own
columns, and 16 and 11 top-level outline entries for the two binding guides
(`tools/help_pdf_lookup.py chapters --doc engineering-v26` and `--doc
administration-v26`). Until a source for 30 is produced, coverage is stated per
chapter and per section as those columns name them, never as "x of 30 chapters".

Status: standing rule. Consequence for this line: a report that leads with a topic
count leads with 974 and 145, and a reviewer can recompute both with two `wc`-style
reads of the committed TSVs.

### V-3 (DR-6) — "Permission Matrix" is CUBI naming; no Help claim attaches to the name (owner ruling, 2026-12-08)

The Administration window's privilege grid is called **Permission Matrix** in CUBI
(`apps/web/src/workspace-administration.ts:4624` `["matrix", "Permission Matrix",
"ماتریس دسترسی"]`, `apps/web/src/workspace-toolbar-registry.ts:335`
`cmd("admin.permissions", …)`, `apps/web/src/workspace-navigation.ts:42`). That name is
ours, and the word does not exist in the v26 authority corpus: `matrix` has **zero**
matches in `docs/reference/help/administration-v26/pages.txt` and **zero** in
`docs/reference/help/engineering-v26/pages.txt`.

What the Help does say, and what the tab is really the implementation of, is privileges
and security profiles. G57530-01's own table of contents prints the sections **Global
Privilege Definitions (P6 Professional Only)** and **Project Privilege Definitions (P6
Professional Only)** (`administration-v26/pages.txt:251` and `:259`, whose TOC page
column reads 10 and 11), and the body defines the object at
`administration-v26/pages.txt:2877-2881` — the block closes on the chapter footer
`Page 1 of 21` at `:2906` — in words that name no matrix: "Security profiles are
collections of privileges that determine what a user assigned that security profile will
or will not be allowed to do in P6 Professional. Users you create will not have access to
any projects or features until you assign them a security profile." (The sentence is
wrapped across lines in the text layer, so grep one clause, not the whole quote.)

Status: standing rule. Consequence for every row this line writes: no matrix row, test
docstring, PR body, or UI string may cite a Help page as the source of the phrase
"Permission Matrix", and none may claim that the Help shows a matrix-shaped grid. A row
about this tab is graded on the privileges it exposes and enforces — the p. 66
catalogue, the Admin Superuser notes, and the profile rules — and says so in those
Help terms. The CUBI label stays, because renaming a shipped control is a product
change, not an audit finding.

### V-4 (DR-7) — A green test witnesses its own capability and scope, never a whole matrix row (owner ruling, 2026-12-08)

Stated by the owner as a standing rule, and applied to everything this line records:

> هر تست سبز یا شاهد مرورگر فقط همان قابلیت و همان دامنه را تأیید می‌کند، نه کل ردیف‌های
> ماتریس؛ هیچ ردیفی فراتر از شاهد ارتقا نده و دامنهٔ هر شاهد را کنارش بنویس.

Three consequences bind every row this line writes.

**One witness, one capability.** A passing test confirms the behaviour that test
executes - the named route, the named write, the named column - and nothing that
merely shares a tab, a window or a chapter with it. `test_directory_writes_reach_the_live_postgres_rows`
proves that an account created over HTTP lands in `identity_users` with the default
global profile; it says nothing about the Users toolbar button, the keyboard route, or
the Resource Access tab, and those stay exactly as they were graded.

**No row is upgraded past its witness.** On 2026-12-08 no value in the `coverage`
column of `docs/qa/tools/v26-help-parity-audit/help-coverage-matrix.tsv` changed: the
day's evidence went into `audit_evidence` with an explicit `SCOPE:` clause, and
`next_action` names what is still unwitnessed. Rows sitting on `AREA_REVIEWED` stay
there even where a row-level test now exists, because the Help procedure on those rows
also describes dialog behaviour that no witness in this repository executes. A label may
change only when a witness covers the procedure that row names, on every surface the
row's verdict depends on.

**Scope is written beside the evidence, not in a report elsewhere.** Each appended
clause states which surface it measured (HTTP route, SQL row, WSGI status line,
statement binding) and which it did not (browser control, print/export, another tab of
the same window).

The witnesses attached on 2026-12-08, all on the merged head of PR #2290
(squash `926a97ebe4487cb40a415d7059242a1757f93de3`), with the coordinates re-read from
that head rather than from the working notes:

| Witness | File:line | Exact claim proved | Surface it does not reach |
| --- | --- | --- | --- |
| W-A | `tests/integration/test_postgres_user_directory_membership_live.py:260` | Directory create, Module Access write, global profile assignment and delete move real PostgreSQL rows | Preview-only paths, the dialog UI, Resource Access |
| W-B | `tests/integration/test_postgres_user_directory_membership_live.py:377` | A password reset through the window replaces the stored hash and the old credential stops working | Admin Preferences policy editing, login UI |
| W-C | `tests/integration/test_postgres_user_directory_membership_live.py:422` | Project Access assign/remove writes and deletes the live membership row, and the project list follows it | OBS tree editing, project security profile contents |
| W-D | `tests/integration/test_postgres_user_directory_membership_live.py:541` | A viewer session reads the directory with `can_edit_users` false and is refused create/rename with 403 `ADMIN_PERMISSION_DENIED`, writing no row | Fine-grained privilege matrix, UI affordances |
| W-E | `tests/test_user_directory_v26.py:744`, `:765`, `:782` | The store binds the `active` column as a boolean on PostgreSQL and as 1/0 on the preview twin | Any behaviour above the statement layer |
| W-F | `tests/test_preview_runtime.py:762` | `/cubi/enterprise` documents answer route-level 303 to a non-Engineering session; the roles/grants data routes 404 | Any claim that Enterprise features work |
| W-G | `tests/test_user_directory_http.py:1001` | `global_admin` holds the whole privilege catalogue while owning zero `user_security_profiles` rows | Profile editing UX, project-scoped privilege effect |
| W-H | `tests/test_role_architecture_guards_v26.py:283` | No migration or schema path ever created a role/grant register | The Enterprise reporting surface itself |
| W-I | `tests/test_enterprise_workbench_http.py:827` | The workbench store holds no role or grant table | Invitation flows, admin UI |
| W-J | `tests/test_enterprise_workbench_http.py:862` | Invitation `accept` is a recorded gap, not a hidden route | Any accept behaviour |

W-F, W-H, W-I and W-J prove absence or a redirect. Absence is not parity: they
guarantee that CUBI does not smuggle in an Enterprise role/grant register, and they
cannot raise the coverage of any Help row, so they are recorded here and in the matrix
only where a Help row names the procedure they measure. W-H speaks to the p. 61-67 global
privilege definitions row (matrix line 920); W-F, W-I and W-J have no Help-row counterpart
at all - the redirect and the two absence guards describe CUBI's own surface, not a v26
procedure - so they are recorded in this register and in the PR, and not written into any row.

One coordinate correction, for the record: the PR #2290 body quoted W-A..W-D at
`:258/:371/:416/:535`. The constants comment added in `73d9ec43b` shifted them by two
lines; the table above carries the re-read numbers and is the authority.

Status: standing rule. Consequence for the next reviewer: read `SCOPE:` in the row, not
the row's label, to decide what a witness bought.

---

## Unit 6 — Options: the Admin Preferences General tab

### D-601 — Which fields are on the General tab, and what does an unset one mean?

ch.12 printed p.5 (of 49) gives the three procedures, and each one names its own
section: "Click the General tab, then type a new code separator character in the
Code Separator section", "In the Starting Day of Week section, select the day on
which you want the workweek to begin", "In the Activity Duration section, type a
default activity duration in minutes, hours, days, weeks, months, or years".

ch.14 printed p.72 (of 187) defines them: "Code Separator: The character that
separates cost account and activity codes to indicate hierarchy levels. You can
type a new character." ch.12 printed p.4 adds the fallback the field exists for:
"The global code separator is used to indicate work breakdown structure (WBS)
hierarchy levels if you do not specify a code separator for a project."

**Help prints no starting value for any of the three fields.** The inference
recorded here (not a quoted fact) is therefore: an unset field stores the empty
string, the product keeps its own behaviour until the administrator types a
value, and an empty string is a legal saved value that means "cleared". The
separator is one character, because p.5 types "a character"; a space and
non-printable characters are refused as they cannot separate anything.

Status: implemented — `AdministrationPreferences.code_separator` +
`INVALID_ADMIN_CODE_SEPARATOR`, carried by both stores, migration step 37, and
the Preferences form. Evidence:
`tests/test_admin_general_options_v26.py::test_a_single_printable_separator_is_accepted`,
`::test_a_separator_that_is_not_one_visible_character_is_refused`,
`apps/web/src/workspace-administration.test.ts::the General fields compose one duration and save with the row`.

### D-602 — What does the week start change? (Help explicit)

ch.12 printed p.5 note: "This setting applies to all global, project, and
resource calendars." ch.14 printed p.72: "Starting Day of Week: The first day of
the week for global, project, and resource calendars. You can select a new
weekday."

The stored value is one of the seven lowercase weekday keys, or the empty string
for "not set"; p.5 says "select the day", so a value outside the seven is refused
(`INVALID_ADMIN_WEEK_START_DAY`) rather than normalised.

Status: field, validation, storage and dialog are implemented, and the consumers
p.5 names now read it. The calendar page reads `week_start_day` through
`resolveWeekStartDay` on mount (`apps/web/src/workspace-calendars.ts`), and the
value rotates both the work-week rows and the month grid — `weekOrder` reorders
the seven headings and `buildCalendarMonth` recomputes the leading blank cells
from the same offset, so a label stays attached to its true weekday. An unset,
unrecognised or refused value leaves the Monday layout: the product already
presented Monday before this field existed, and p.5 only says the administrator
"can select a new weekday", so no starting day is invented.
Evidence: `apps/web/src/workspace-calendars.test.ts::a stored starting day rotates
the seven weekday columns`, `::the month grid starts its weeks on the stored day`,
`::a starting day the window cannot read leaves the week Monday-based`, and the
backend `tests/test_admin_general_options_v26.py::
test_the_seven_printed_weekdays_are_the_only_choices`.

Added 2026-12-21 (ADM-004e), because the Note names calendars and an administrator reading this tab needs to know what actually moves: a calendar's working days are a weekday set, so rotating the week label cannot add or remove a working day, and the unit proves that instead of assuming it - `tests/test_p6_week_start_day_v26.py::test_the_stored_day_moves_no_working_day_in_any_calendar` compares the served snapshot of both seeded calendars byte-for-byte across all seven starts. What the stored day does move is any grid CUBI groups by week: `GeneralSettings.week_bucket_start` (`src/construction_pm/p6_general_settings.py:407-417`) anchors the tracking bar chart and activity profile (`src/construction_pm/tracking_read_model.py:110-135`, applied at `:241-247`), the Resource Explorer's stored-period buckets in the resource and the role view alike (`src/construction_pm/resource_explorer.py:468-497`) and the client usage buckets (`apps/web/src/resource-usage.ts` `resourceUsageBucketBounds`, reached from `groupResourceUsageBuckets`, which `apps/web/src/workspace-resources.ts` calls with `weekStartOffset(state.weekStartDay)` from the same `resolveWeekStartDay` the calendar window uses). Where Help decides nothing, the conservative path is taken and stated: `src/construction_pm/report_schedules.py:263` waits on a weekday its own schedule row names, `src/construction_pm/p6_financial_period_batch.py:163` steps to a weekday the Financial Periods dialog picks, and `src/construction_pm/form_builder_api.py:1406-1408` still opens a weekly report window on Monday with no reader for the tab - Help ties the setting to calendars only, so the first two keep their own named weekday and the third is recorded as an open site of the Form Builder topic rather than folded into this row.

### D-603 — What does the default activity duration apply to? (Help explicit)

ch.12 printed p.5 note: "If you change the default activity duration setting, the
new default applies only to activities added after the change; existing activities
are not affected." ch.14 printed p.72: "Activity Duration: The default duration
for activities in all projects. You can type a new duration."

So the value is a whole count plus one of the six printed units, and the units are
stored in the product's own duration letters `m h d w mo y` — that spelling is the
inference (Help names the units in words, not as abbreviations); the word list
itself is quoted. Anything else, including a bare number, a bare unit, a
fractional duration and a unit outside the six, is refused
(`INVALID_ADMIN_ACTIVITY_DURATION`).

Status: implemented, with the unit set deliberately narrowed. The POST activity
route (`src/construction_pm/http/project_lifecycle_routes.py`,
`administration_default_duration`) applies the stored value only when a create
body carries neither `duration_value` nor `duration_unit`, and never for a PATCH,
which is what "existing activities are not affected" requires. The web add form
shows the same default through `activityDurationDefault`
(`apps/web/src/workspace-view.ts`), refreshed by `onPreferencesSaved` when the
General tab is saved. Narrowing: `src/construction_pm/scheduling/time_duration.py`
gives an activity only `working-day` and `working-hour`, so a `d` or `h` default is
applied and an `m`, `w`, `mo` or `y` default is left unapplied — converting those
would need the Hours per Time Period factors the Time Periods tab owns, and no
factor is invented here. An explicit `null` duration still refuses, and an unset
default still requires the caller to supply a duration.
Evidence: `tests/test_admin_general_options_v26.py::
test_the_stored_default_duration_becomes_a_new_activities_duration`,
`::test_a_stored_hour_default_is_applied_as_working_hours`,
`::test_an_unset_default_duration_still_requires_a_duration`,
`::test_a_default_the_activity_contract_cannot_hold_is_left_unapplied`,
`::test_the_default_never_rewrites_an_activity_that_already_exists`; web
`workspace-administration.test.ts::only the minutes/hours/days the activity
contract can hold become a default`, `workspace-view.test.ts::the General tab
default duration pre-fills the add-activity form`,
`workspace-administration.test.ts::the shell learns about a saved General tab and
nothing about a refused one`.

### D-604 — Who may view and who may edit the General tab? (Help explicit)

ch.12 printed p.3 (of 49): "While all users can view these settings, a user must
have special security privileges to edit them."

Status: implemented as the existing preferences gate — `PROJECT_READ` for the GET,
the administration write privilege for the PUT — so a viewer sees the three fields
disabled and gets no Save button. Evidence:
`::test_every_role_can_view_the_general_tab_and_only_admins_edit_it` and the web
test `a viewer reads the General tab but cannot edit it`.

### D-605 — The two remaining General-tab entries: row 2 shipped on step 40, row 1 held

ch.14 printed p.72 lists two more entries on the same tab beyond the three the
General-tab step shipped (the page runs from the "Page 71 of 187" footer to the
"Page 72 of 187" footer, so every quotation in D-601…D-605 is on p.72, not p.71).

1. "Finish date filters use start of Current Date, Week, and Month: Determines how
   to define the timeframe of Current Day, Week, or Month filters that use finish
   dates. Select this option to define the timeframe based on the beginning of the
   day, week, or month. Clear this option to define the timeframe based on the end
   of the day, week, or month." — the rule is unambiguous: marked anchors the
   window at the start of the period, cleared anchors it at the end.
2. "Password Policy: The Enable password policy checkbox is marked by default. In
   accordance with industry standards, the password policy is to authorize a
   password that is a minimum of 8 characters long, including one alpha and one
   numeric character. The password policy is recommended, not mandatory, and
   password limitations are not put into effect until this checkbox is marked. If
   this checkbox is not marked, passwords can be up to 20 characters in length,
   according to the original password policy."

Reading the whole paragraph narrows the conflict recorded in the first version of
this row to one point. Everything p.72 says about the *rules* is already what
`password_policy_error()` in `src/construction_pm/security_privileges.py` does:
`POLICY_ON_PASSWORD_MIN_LENGTH = 8`, one alpha and one digit
(`PASSWORD_POLICY_NEEDS_ALPHA`, `PASSWORD_POLICY_NEEDS_DIGIT`), and
`POLICY_OFF_PASSWORD_MAX_LENGTH = 20` for the unmarked case, which is the printed
"up to 20 characters … according to the original password policy". Witness:
`tests/test_security_profiles_v26.py::test_password_and_login_rules_follow_admin_preferences_policy`
(now also asserting the printed p.72 ceiling on the marked side, 27 PASS for that
file). Only the
*default of the checkbox* was in question: p.72 says it ships marked, while the
password tests of Units 1-5 started it cleared.

The first version of this row recorded that as a conflict with G57530-01 printed p.59,
which is a misreading corrected here. Re-read from the guide's own corpus
(`be65569c2:docs/reference/help/administration-v26/pages.txt`, chapter 8), p.59 prints
the rule conditionally and nothing else: "If the Enable Password Policy check box is
cleared in the Admin Preferences dialog box, passwords must be between 1 and 20
characters long. If the Enable password policy check box is selected in the Admin
Preferences dialog box, passwords must be at least 8 characters long and must contains
at least one alpha and one numeric character." It never states a starting state.
`PREFERENCE_DEFAULTS` shipped `False` as a product choice, not as a Help reading, so the
two guides do not disagree and ch.14 printed p.72 is the only page in either corpus that
prints a default for the control.

**Row 2 status (2026-12-06): implemented, with its own migration step.** The Help
default is now what a project that nobody has configured reports, at all three layers
that decide it: `PREFERENCE_DEFAULTS["password_policy_enabled"] is True` and both
`CREATE TABLE` DDLs plus the SQLite converge ALTER carry `DEFAULT 1`
(`src/construction_pm/administration_persistence.py`), the preferences route keeps the
printed default when a payload omits the field
(`bool(_kept("password_policy_enabled", True))` in
`src/construction_pm/http/project_lifecycle_routes.py`), and
`administration_api._password_policy_enabled()` falls back to `True` rather than `False`
when the store cannot answer (fail toward the documented state). Migration **step 40,
`project-administration-password-policy-default`**, moves only the column default:

    ALTER TABLE project_administration_preferences
      ALTER COLUMN password_policy_enabled SET DEFAULT 1

It deliberately issues no `UPDATE`. Step 33 created the column with `DEFAULT 0`, so a
row that stores `0` is exactly what an administrator who cleared the box leaves behind,
and p.72 prints no rule for overwriting that decision retroactively. Pinned by
`tests/test_migrations_admin_categories.py` (the step is registered once, its `SET
DEFAULT 1` runs, `"UPDATE project_administration_preferences" not in sql`) and by
`tests/test_admin_general_options_v26.py::test_a_stored_cleared_row_is_not_retro_fitted`.
Witnesses for the marked default itself:
`::test_the_password_policy_checkbox_starts_marked` (GET preferences on a fresh project
→ `password_policy_enabled: true`, while the four no-printed-default fields stay blank
per D-601), `::test_an_unrelated_write_keeps_a_cleared_checkbox_cleared` (a later
General-tab save that never mentions the box leaves it cleared), and
`tests/test_user_directory_http.py::test_admin_preferences_toggle_changes_what_add_accepts`
(GET users → `password_policy.enabled: true` from the first boot). Because the default
flipped, the two password tests that relied on it being off now clear the checkbox
explicitly before submitting a 7-character password
(`tests/test_user_directory_v26.py::test_password_policy_off_allows_a_short_password`),
which is the honest reading: p.72 lets a password be up to 20 characters *when the box
is not marked*, so the test has to unmark it. `UserDirectoryService.create_user(password_policy_enabled=False)`
was left alone — that is a caller-convenience default one layer below the dialog, not
the printed preference value.

Row 1 stays held, and for two reasons that have not changed: the same
`administration_persistence.py` representation conflict with the parallel line, and no
Current Day/Week/Month finish-date filter to anchor — grepping `src/construction_pm` and
`apps/web/src` for `timeframe`, `this_week`, `current_week`, `current_month`,
`month_start` and `period_bounds` still returns no filter surface at all — so unlike the
Exception Site List matcher (which has printed render sites in
`enterprise/pages/projects.ts` and `portfolio.ts`), shipping a timeframe helper now would
be code with nothing to consume it. It therefore stays a settled rule plus this row until
the filter exists.

### D-606 — What does the Options tab's Invalid document types field actually stop? (Help explicit)

ch.12 printed p.3 (of 49): "Prevent users from uploading potentially harmful files as
documents in P6 Professional by providing a list of invalid file types. Oracle
recommends that at least the default values of .exe, .com, .bat, .cmd, .vbs, .js, and
.msi should be entered in this field." The procedure on the same page is "Click the
Options tab, then type a comma-separated list of file types in the Invalid document
types field", and the note that bounds the claim is printed there too: "This is not
intended to replace robust virus checking software and procedures." ch.14 printed
p.108 (of 187) defines the field under Document Security: "Invalid document types:
Provide a comma-separated list of file types P6 Professional should not accept for
upload of documents."

Decisions read off those two pages:

1. Comma-separated, and every printed entry is spelled with a leading dot. A value
   that is not a dot plus one to eight word characters is refused on save
   (`INVALID_ADMIN_DOCUMENT_TYPES`) rather than stored and silently ignored at upload;
   the printed examples leave no other reading.
2. The seven recommended types are a recommendation, not a shipped value: no printed
   page gives a starting value for the field, so the stored default stays empty and an
   empty field blocks no upload — the same rule D-601 applies to the General tab. The
   recommendation is carried as the field's placeholder and its note, and as the
   constant `RECOMMENDED_INVALID_DOCUMENT_TYPES` on both sides.
3. "Should not accept for upload" is an upload-time refusal, and the type compared is
   the one the server derives from the declared content type, not the name the uploader
   typed: `.csv` bytes renamed `ledger.pdf` are still refused. `.jpeg` is read as
   `.jpg` because that is what the storage layer stores for `image/jpeg`.
4. The field narrows the shipped accept-list, it does not widen it: a type the product
   never accepts stays refused whether or not it is listed, and the scan gate
   (`document_scan`) stays separate, exactly as the p.3 note requires.

Status: implemented end to end. Stored column `invalid_document_types`
(`src/construction_pm/administration_persistence.py`, migration step 38
`project-administration-document-security`), read back through the preferences DTO,
and resolved on the upload route (`administration_invalid_document_types()` in
`src/construction_pm/http/project_lifecycle_routes.py`) into
`validate_document_content(..., invalid_extensions=...)`
(`src/construction_pm/document_storage.py`), which raises
`INVALID_DOCUMENT_TYPE`. The web preferences form carries the field, its note and a
button that types the printed seven into the field without writing them.
Evidence — python `tests/test_admin_general_options_v26.py::
test_the_printed_recommendation_is_seven_dotted_types`,
`::test_the_options_tab_stores_the_comma_separated_list`,
`::test_a_type_the_field_would_not_have_accepted_is_refused`,
`::test_a_body_without_the_key_keeps_the_stored_list`,
`::test_a_listed_type_is_refused_at_upload_whatever_the_file_is_called`,
`::test_an_unset_list_and_an_unmatchable_type_block_nothing`; web
`workspace-administration.test.ts::the Options field prints the recommendation without
pre-filling it`, `::a stored list comes back into the field and names itself in the
note`, `::the recommended button types the list and the save sends it`, `::typing a
type into the list does not write the row`, `::the field splits the list the way the
server stores it`.

### D-607 — Exception Site List: rule, storage and endpoint landed; the tab UI waits on a protected file (Help explicit)

ch.12 printed p.4 (of 49): "The Exception Site List tab enables you to specify a list
of websites that users can launch when displayed in user defined fields (UDFs),
projects websites, or Notebook topics, by double clicking on the website and selecting
Launch." The same page prints the two state rules and the matching rule:

- "Checkbox: Marked websites are launchable by users."
- "Site list: Displays a sortable list of websites... You can edit a website in this
  list by double clicking on it." with Add/Delete buttons.
- "A selected item with a wildcard in the site allow list overrides an unselected item
  if it matches the template specified with the wildcard."
- Paths cannot contain a space (`%20` is allowed), templates must begin with
  `https://`, `http://`, `ftps://`, `ftp://`, `mailto:` or `telnet://`, and the printed
  examples fix the semantics: `https://www.magnacorp.com/document` covers
  `.../document/RiceB/1MCSbdcXKQ` but not `http://...` and not
  `.../projectnano/document`; `https://*.magnacorp.com` covers
  `https://server.magnacorp.com/user/942374/my-drive` but not `https://magnacorp.com`,
  "because the template requires there to be something between https:// and
  magnacorp.com". ch.14 printed p.62 repeats the list under the same tab name.

Status: the rule is implemented as its own module
(`src/construction_pm/exception_sites.py`: `SITE_TEMPLATE_SCHEMES`,
`normalize_site_template`, `site_template_matches`, `ExceptionSite`,
`resolve_site_launchable`, plus the storage pair `parse_exception_sites` /
`sites_to_json` / `sites_from_json`) and `tests/test_exception_sites_v26.py` (42 PASS)
asserts each printed case above, including both negatives printed with
`https://www.magnacorp.com/document`, the "something between https:// and magnacorp.com"
reason, `https://*`/`http://*`, and the selected-wildcard-overrides-unselected example.
Two readings are recorded as implementation choices rather than Help claims, because
p. 4 prints no rule for them: a `*` stops at a path separator (otherwise the printed
`/projectnano/document` negative could not hold), and a URL containing a raw space
matches nothing, since the same page forbids a space in the list at all. A third choice
is recorded the same way: a submitted list holding one row that breaks a printed rule
refuses the whole write (`INVALID_ADMIN_SITE_TEMPLATE`) rather than dropping that row,
because p. 4 prints no partial-accept behaviour and a silently missing row would read as
"the administrator never added it".

Storage and the HTTP surface landed with migration step 39
(`project-administration-exception-sites`), one `exception_sites TEXT NOT NULL DEFAULT
'[]'` column on `project_administration_preferences`, the two keep-current sites in
`administration_application.py`, and the `_kept("exception_sites", …)` pass-through in
the preferences PUT. `tests/test_admin_general_options_v26.py` (66 PASS) covers the
tab-shaped round-trip, a bare template as an unmarked row, the four refusals printed on
p. 4, three payloads that are not a list, a write that omits the key keeping the stored
rows, an explicit empty list clearing them, and a view-currency write carrying them
along.

What remains is the administrator's own half of the tab and the user's half of the
sentence, both blocked by files this line must not touch rather than by Help: the
Add/Delete list UI lives in `apps/web/src/workspace-administration.ts`, which the active
Administration line holds, and "users can launch when displayed in user defined fields
(UDFs), projects websites, or Notebook topics, by double clicking on the website and
selecting Launch" needs those three render sites, so `resolve_site_launchable` still has
no product caller — only its unit tests. Recorded in the ledger entry of 2026-12-06 and
in checklist گام ۱۰-۵.

The hold that opened this entry is closed: the parallel line committed its preferences
work as `4b24e8f85`, which released `administration_persistence.py`,
`administration_application.py` and `src/construction_pm/http/project_lifecycle_routes.py`
for this slice. Its own General-tab representation (`general_settings` as one JSON cell,
no migration step) is a merge question, not a Help one, and is recorded in the ledger.

### D-608 — EPS activity code access follows project access (G57530-01 ch. 10 printed p. 84; settled, implemented on the parallel line)

Source: `docs/reference/help/administration-v26/pages.txt` as committed on
`origin/docs/g57530-01-administration-audit` (`be65569c2`), chapter 10 *Managing
EPS-level Activity Code Security (P6 Professional Only)*. That corpus is not an ancestor
of this line's `main`, so the passage was read with
`git show be65569c2:docs/reference/help/administration-v26/pages.txt` — read-only, no
file of the other line touched. Verbatim:

> "The EPS-level activity codes that a user has access to is based on their project
> access. Do the following to set up user security:
> 1. Set up the OBS security.
> 2. Set up the EPS structure and select the responsible manager (OBS name) for the EPS
>    level. The EPS levels the user can access is based on the OBS selected.
> 3. Assign a project profile to the user. The project profile determines the privileges
>    for all aspects of a project."

and the next section of the same page: "Only users with the appropriate combination of
secure code and global EPS-level activity code privileges can add, edit, delete, view,
and assign 'secure' EPS-level activity codes and values", with the printed privilege
pairs (`Add/Edit/Delete EPS Activity Code…` project privileges each paired with
`Add and Delete Secure Codes` / `Edit Secure Codes` / `Assign Secure Codes`, and code
*values* additionally needing `Add/Edit Activities Except Relationships` plus
OBS-based activity access).

The auditable consequence for CUBI is a read rule, not a write rule: the code dictionary
and a project's code assignments must be filtered by the assigned project profile, so a
session that passes the coarse role policy but has no profile for that project must not
see the whole dictionary.

**Implementation lives on the parallel line, at its commit `79353b4a2`** —
`SecurityProfileService.project_access_for` / `has_assigned_profiles`
(`src/construction_pm/security_profiles.py`), `project_access_route` and
`evaluate_project_access_gate` (`src/construction_pm/privilege_gates.py`),
`AdministrationApi.project_access_gate` (`src/construction_pm/administration_api.py`),
the code/assignment GET checks in `src/construction_pm/http/project_lifecycle_routes.py`,
and the witnesses `tests/test_privilege_gates_v26.py`,
`tests/test_privilege_gates_http.py`, `tests/test_project_access_tab_v26.py`. This line
wrote no code for the row on purpose: the four files above are that commit's own, and a
second copy here would be the parallel implementation the owner's rule forbids. What is
recorded instead is the reading of p. 84 and the boundary it leaves open — the guide's
"secure" EPS-level dictionary and its Secure checkbox have no CUBI surface on either
line, so the privilege-pairs half of the page stays a GAP until such a surface exists.

**Verdict rule V-1 applies to this row too.** `evaluate_project_access_gate` puts an
account with no assignment before the profile check, which is the owner-account
exception; under V-1 that bypass is never a Help mismatch, and the row's grading comes
from the restricted-session tests named above, not from what `GLOBAL_ADMIN` can read.

### D-609 — ID Lengths, Time Periods (with its abbreviations) and Data Limits: implemented on the parallel line, recorded here by reference

The owner's queue for this line named ID lengths, Online Help URL, Industry Type and
abbreviations. Before writing code, the parallel Administration line was listed again
through its commits (`git log` there; the `cubi-eng-admin` working copy is no longer on
this host, while the commits it produced are named below and live on the shared remote), and three of those rows
turn out to be taken there, so none of them is implemented a second time here:

- **`9dc5fed84` — ID Lengths tab.** Read against this line's copy of the corpus:
  ch. 12 printed p. 6 — "Click the ID Lengths tab, then specify the number of characters
  each code may have. Valid values are 1-40", plus the note "If you change the maximum
  number of characters in a code length, your change only applies when you add new codes
  or edit existing codes"; ch. 14 printed p. 87 names the six fields — Project ID, WBS
  Code, Resource ID, Activity ID, Cost Account ID, Role ID maximum characters. That commit
  stores the six on the preferences row, enforces them in the activity, cost-account,
  resource, role and WBS APIs, and witnesses the whole page in
  `tests/test_p6_id_lengths_v26.py` (605 lines). The printed "only applies when you add
  new codes or edit existing codes" scope is the part this line would most easily have got
  wrong, and their tests cover it, which is a second reason not to fork a parallel
  implementation.
- **`030a443d5` — Time Periods tab, which is also where the abbreviations live.** The
  abbreviations are not an Admin Preferences tab of their own: ch. 12 printed p. 7 puts
  them on the same tab as the conversion factors — step 2 "Click the Time Periods tab",
  step 3 "In the Hours per Time Period section, type the default number of work hours …",
  then "In the Time Period Abbreviations section, type the abbreviations you want to use
  when displaying each time period" — and ch. 14 printed p. 173 defines both sections.
  Their commit carries the four factors, the "Use assigned calendar to specify the number
  of work hours for each time period" checkbox and the five abbreviations, with
  `resolve_hours_per_day` as the single source both converters use. One accuracy note for
  the integrator: that commit's message cites G57535-02 p. 607 and p. 694 for the field
  ranges and the abbreviations, whereas the corpus on this line prints those definitions on
  chapter 14 page 173 (and the procedure on chapter 12 page 7) of 49/187 — the numbering
  differs, the quoted sentences do not.
- **`4a674bcb9` — Data Limits tab** (ch. 12 printed p. 6: maximum hierarchy levels, maximum
  project activity codes, maximum baselines, each beginning "Choose Admin, Admin
  Preferences. Click the Data Limits tab").

**Why recording beats re-implementing here.** All three rows land on
`src/construction_pm/administration_persistence.py` and
`http/project_lifecycle_routes.py`, the two files where the two lines already disagree in
representation (their `general_settings`/`p6_*` modules versus this line's real columns —
see the 2026-12-06 topology entry in `PROJECT_STATE_LEDGER.md`). A second copy of the same
printed tab on this side would turn one merge decision into three.

**Verdict rule V-1 applies to these rows as well:** their grading comes from the
restricted-session tests of the implementing line, never from what the unfiltered owner
account can read or write.

**What is left on this line** is the two rows no commit of either line has taken: the
Options tab's **P6 Professional Online Help URL** (procedure ch. 12 printed p. 8, field
definition ch. 14 printed p. 108, notes ch. 12 printed p. 9) and the **Industry Type**
(ch. 12 printed pp. 9-10, including the printed four-row industry table).

### D-610 — An accepted write answered 400: the shared-connection savepoint frame (not a Help question)

Recorded here because it changed how a row of D-605 first read, so that a later reader
does not repeat the diagnosis.

**Observed, not assumed.** With the Password Policy default flipped to the printed value,
`tests/test_user_directory_http.py::the_password_policy_toggle_takes_effect_on_the_account_
window` failed: the second write in the sequence returned
`{"code":"ADMIN_REQUEST_INVALID","message":"The administration request could not be
validated.","details":{}}` although the store had accepted it. Two temporary trace prints
(one in the route's broad `except`, one in `administration_application.py`'s error mapper)
showed the route handler never raised; the object reaching the mapper was
`sqlite3.OperationalError: no such savepoint: backend_p0_sp_1`, i.e. the transaction frame's
own exit was the failing statement. Both prints were reverted before commit.

**Cause.** `TransactionFrame` in `src/construction_pm/backend_p0/transactions.py` opens its
savepoint only when it starts the transaction. A store that answers a rejected write with
`connection.rollback()`, or that commits the shared connection, ends that transaction and
destroys every savepoint nested in it — so the nested frame's `ROLLBACK TO SAVEPOINT` raised
on the way out. The route group maps any `OperationalError` it does not recognise to the same
400 as a malformed request, and a failed frame could also have left partial work committed.

**Fix (behavioral, no file of the parallel line touched).** A frame that did not open the
savepoint treats a vanished savepoint as settled and returns: on a failing path it rolls the
transaction back once if the connection is still in one; on a succeeding path there is nothing
left to release. Any other `OperationalError` still propagates, and the owner frame still
commits on success and rolls back on failure.

**Evidence.** New `tests/backend_p0/test_sqlite_transactions.py` (6 tests): outer frame owns
and commits the transaction, a failed inner savepoint keeps the outer work, a committed-below
savepoint exits quietly, a released savepoint on a failing frame drops the transaction, a
rolled-back transaction below the owner does not raise again, and an unrelated
`OperationalError` still surfaces. With it, the route group is green again (70 + 143 + 122),
which is what distinguishes this from a swallowed error: the original test still expects the
account-window write to be accepted, and it now is.

No Help page governs SQLite savepoints, so V-1 does not apply and no Help citation is claimed.

### D-612 — The Industry tab's four choices and the two effects the pages print

ch.14 printed p.91 ("Industry tab - Admin Preferences dialog box (P6 Professional Only)")
defines the tab: "Use this tab to choose the type of industry in which you use this
application. The industry you choose causes the application to use terminology and default
settings for calculations that most closely align with the selected industry." It lists
four choices. ch.12 printed p.9 gives the procedure — "Click the Industry tab. Select the
option that most closely aligns with your industry" — and the table that spells the two
effects it names: the terminology examples (Budgeted Units / Budgeted Cost / Original
Duration against Planned Units / Planned Cost / Planned Duration) and the default startup
window (Activities window against Projects window). p.10 repeats the table and adds the
note that a later change "is immediately effective for new users" but not for users who
have logged in since it was last set.

**One corpus variant, recorded rather than smoothed over.** The p.9 table prints
"High-Technology, Manufacturing" while p.10 and p.91 print "High-Technology, Manufacturing,
and Others". They are the same choice; the field definition on p.91 is the dialog's own
wording, so the stored key is `high_technology_manufacturing_others`.

**No starting value.** p.9's "After installing P6 Professional, you must set the industry
type" is a first-run instruction, not a shipped value, and p.91 prints no default either.
An unset row therefore stores `""` and the DTO derives no terminology or startup window;
the dialog, when it attaches, is where a choice is required (the same reading as D-601).

Status: storage and endpoint implemented. `AdministrationPreferences.industry_type` holds
one of the four keys or `""`; `INVALID_ADMIN_INDUSTRY_TYPE` refuses anything else;
`as_dict()` derives `industry_terminology` (`budgeted` or `planned`) and
`industry_startup_window` (`activities` or `projects`) from the p.9 table and nothing more.
Migration **step 42, `project-administration-industry-type`**, adds the column to deployed
databases; the SQLite store's converge pass adds it to old local files; both stores read
and write it; the two whole-row rewrites (`rename_wbs_category`, `set_view_currency`) and
the preferences PUT (`_kept("industry_type", "")`) carry it. Witnesses:
`tests/test_admin_general_options_v26.py::test_the_four_printed_industry_rows_map_to_their_printed_effects`,
`::test_an_unset_industry_choice_derives_nothing`,
`::test_a_choice_outside_the_printed_four_is_refused`,
`::test_the_industry_choice_round_trips_and_survives_an_unrelated_write`, and the step-42
assertions in `tests/test_migrations_admin_categories.py`.

**Held, with its reason:** the Industry tab control (inside
`apps/web/src/workspace-administration.ts`, the parallel Administration line's file) and
the terminology sweep the choice would drive. CUBI currently renders one neutral
"Budgeted or Planned" label (`apps/web/src/workspace-activity-details.ts`) and both
"Budgeted Units" and "Planned cost" spellings, so picking a set per industry is a real
surface decision, not a decorative control; it is recorded here instead of half-applied.
V-1 still governs grading: the choice is not a permission and is evaluated from the stored
row, never from what `GLOBAL_ADMIN` happens to see.

**Closed 2026-12-23 by HS-009, on the served page rather than on this entry's word for it.** Both halves of what was held are delivered: the Industry tab exists in `apps/web/src/workspace-administration.ts` (ADM-006b), the activity surfaces read the derived pair through `industrySayArgs` (`workspace-activity-details.ts`:66, at the two sites this row once named as one neutral label (`:965`, `:1299`)), and `apps/web/e2e/adm006-industry-tab-v26.mjs` now witnesses it end to end in CI - 9 legs, 9 pass, the budgeted and planned paints read out of the painted cells, and the stored choice read back after a save (run 51225868919 on `36fdf5654`). The one clause that survives this closure is the honest one: the confirmation line the save paints is replaced inside the same frame the remount happens, which HS-009 measured and booked in matrix line 132 instead of quietly fixing by widening the mount signature.
### D-613 — The Earned Value tab: what an unset cell means, and which call each answer reaches

ch.12 printed p.7 (of 49) walks the administrator to the tab - "2. Click the
Earned Value tab." - and names its three sections in order: "In the Technique
for Computing Performance Percent Complete section, select the default
completion percentage method you want to use for computing earned-value percent
complete", "In the Technique for Computing ETC section, select the default
method for computing earned value estimate-to-complete", "In the Earned Value
Calculation section, choose how you want to calculate earned value." - closing
with the one sentence that makes the third section measurable: "The current
dates options use the Start/Finish dates for an activity or resource
assignment." G57530-01 ch.4 printed p.5 (of 7) carries that procedure word for
word. ch.14 printed p.57 (of 187) is the tab's own definition: "The Earned
Value tab enables you to specify default settings for calculating earned
value.", then five performance techniques, five ETC techniques - including "PF
=: ... If you choose this option, type a factor in the PF field." - and the
"When calculating earned value from a baseline use" choice. Printed p.56
(Duplicates) and p.58 (Edit Cell Borders) carry neither the tab nor the PF
field, and the Tip's other half - the per-project baseline - is printed on
p.58. `tests/test_p6_earned_value_defaults_v26.py::test_the_help_pages_this_unit_quotes_carry_its_sentences`
reads every quoted sentence back from the page whose own footer names it and
asserts the two neighbours stay empty.

**Defaults, so an answer a caller names still outranks the cell.** Both pages
call the tab "default settings", and every shipped caller already passes its
own choice. The stored technique therefore decides only the calls that name
none (`src/construction_pm/p6_baseline_capture.py:355-371`,
`src/construction_pm/p6_earned_value_read_model.py:530-536`), which
`::test_a_caller_that_names_a_method_keeps_its_own_answer` measures against the
same scenario with the tab moved.

**No page prints a starting value.** Unlike the summarization section on printed
p.108, which closes its `By calendar` entry with "This option is selected by
default.", p.57 prints no starting choice for any of the three sections. An
unset cell therefore stores the three values CUBI measured with the day before
this module existed - `ACTIVITY_PERCENT_COMPLETE`, `REMAINING_COST`,
`PLANNED_VALUES_PLANNED_DATES`
(`src/construction_pm/p6_earned_value_defaults.py:124-126`) - and
`::test_an_unset_tab_measures_exactly_what_cubi_measured_without_one` compares
a whole scenario's canonical payload against the same scenario run with no tab
at all, so "unset" is measured rather than declared.

**PF exists only in the branch that prints a PF field.** p.57 asks for a factor
under `PF =` and prints nothing about the other four techniques, so the write
refuses a factor under a technique that has no PF field
(`ADMIN_EV_PERFORMANCE_FACTOR_UNUSED`) and refuses `PF =` with no factor
(`ADMIN_EV_PERFORMANCE_FACTOR_REQUIRED`); a factor that is not a positive finite
number is `INVALID_ADMIN_EARNED_VALUE_FACTOR`, and a refused write changes
neither the stored row nor the next read.

**Writing is strict, reading is forgiving, and neither rewrites a measurement.**
The write refuses anything outside the printed lists
(`UNSUPPORTED_ADMIN_EARNED_VALUE_TECHNIQUE`, `UNSUPPORTED_ADMIN_EARNED_VALUE_MODE`)
and a field the tab has never had (`UNKNOWN_ADMIN_EARNED_VALUE_FIELD`), naming
the control with the page's own label, while the row and the read stay exactly
as they were
(`::test_the_served_dialog_changes_the_next_served_measurement`). Reading a
damaged cell is deliberately softer: `from_json`
(`src/construction_pm/p6_earned_value_defaults.py:324-371`) skips a field it
cannot take rather than raise, so one bad cell cannot make the whole
preferences record unreadable, and a technique the tab does not print reads
back as the unset tab. A value that reaches the engine without passing through
a cell is another matter: the core's sixth technique `RESOURCE_CURVE`, which
p.57 leaves out of the dialog while `src/construction_pm/scheduling/evm_source.py`
keeps it for a WBS setting or an explicit caller, is honoured for a row an
older vocabulary left behind, and a technique the core cannot measure at all
falls back to the shipped `ACTIVITY_PERCENT_COMPLETE`
(`::test_the_performance_section_stamps_a_captured_row_that_named_none`).

**The mode selects the series and the spread window, never a stored bucket.** A
period bucket's dates are part of the stored fact, so a current-dates answer
moves the linear spread
(`src/construction_pm/scheduling/evm_source.py:469-470`, built at `:1201`) and
changes which series is read
(`src/construction_pm/p6_earned_value_read_model.py:356-390`), while
`::test_a_stored_bucket_keeps_its_dates_under_every_answer` shows every stored
row keeping its dates under all three answers. An incomplete or reversed
current window falls back to the baseline window rather than inventing dates.

**Held, with its reason:** which baseline a project measures on. The Tip on
ch.12 printed p.7 defers it - "For each project, earned value is calculated
using the project baseline or each user's defined primary baseline, depending
on a preference setting on the Settings tab of Project Details." - and printed
p.58 states the same as a per-project preference. That is the project Settings
row's state, not this tab's, so the unit records the boundary instead of
half-owning it.

Status: implemented. `src/construction_pm/p6_earned_value_defaults.py` (new)
holds the vocabularies (`:94-123`), the label tables read from p.57
(`:130-163`), `EarnedValueDefaults` (`:263-432`), the policy and its store
binder (`:436-465`);
migration step 69, `admin-earned-value-defaults`
(`src/construction_pm/deployment/migrations.py:2216-2221`), adds the cell to the
revision-guarded row (`src/construction_pm/administration_persistence.py:537`,
validated at `:694`, in the DTO at `:730`, DDL at `:1728` and `:3233`, read by
both stores at `:1974` and `:3419`); the preferences PUT merges a named group
over the stored tab and refuses a field the tab does not have
(`src/construction_pm/http/project_lifecycle_routes.py:7814`, `:7916-7919`,
`:8472`); both runtimes hand the policy to both surfaces
(`src/construction_pm/preview/runtime.py:2237`, `:2291`;
`src/construction_pm/deployment/production_runtime.py:1373`, `:1538`); the
whole-row rewrites carry the tab
(`src/construction_pm/administration_application.py:348`, `:726`, `:926`); and
the dialog ships the section with its notice
(`apps/web/src/workspace-administration.ts:6073`, `:6123`) drawing its labels
from the same tables. Witnesses:
`tests/test_p6_earned_value_defaults_v26.py` (new, 14 legs) beside
`tests/test_admin_general_options_v26.py`,
`tests/test_migrations_summarize_store.py`,
`tests/test_summarize_periods_v26.py` and
`tests/test_postgres_administration_store.py`. V-1 still governs grading:
nothing here is a permission, and every effect is evaluated from the stored
row, not from what the dialog happens to show.

### D-614 — "you must remove them manually": the removal verb, its gate, and its register rule

**What the page asks for, and what it leaves open.** G57530-01 "Set global
summarization options (P6 Professional Only)" printed p.6 of 7 closes its Note
with the bullet that opened this row's gap: "If you summarize projects with the
'By calendar' option selected, then clear the checkbox and summarize projects
again, the previously existing summary activity and resource spreads are not
removed; you must remove them manually."
(`docs/reference/help/administration-v26/pages.txt:2123-2125`) The same Note is
G57535-02 ch.11 printed p.10 of 31
(`docs/reference/help/engineering-v26/pages.txt:23471-23472`) and ch.12 printed
p.8 of 49 (`:24977-24978`), and the four controls it qualifies are labelled from ch.14
printed p.108 of 187 (`:33596-33611`), where "By calendar: … This option is
selected by default." COV-05 re-measured all four coordinates on 2026-12-30 against the footer each page
prints; the numbers printed here before it had drifted by 40 to 700 lines while the sentences stayed where
this entry says they are. Help prints no dialog, no command, no privilege and no
revision rule for the removal, so every choice below is the narrowest one that
closes the sentence without inventing an interface the pages do not describe.
`tests/test_summarize_spread_removal_v26.py::test_the_pages_that_owe_this_unit_carry_their_sentences`
reads each quoted sentence back from the page whose own footer names it and
asserts the neighbouring pages stay empty of it.

**The run cannot do this, so removal is its own verb.** The roll's own delete is
scoped to the modes the stored section marks (`modes_replaced` at
`src/construction_pm/summarize_persistence.py:416` through `apply_period_rows` at
`:421`), which is precisely what "are not removed" predicts: clear a box, run
again, and the earlier mode's rows survive. Removal is therefore a command the
operator states —
`DELETE /api/projects/<project_id>/p6/summarize/spreads`
(`src/construction_pm/http/project_lifecycle_routes.py:1114` handler,
`:1138-1143` verb gate, `:1245-1305` branch) — and never a side effect of a run
or of clearing a checkbox. Turning the sentence into an automatic cleanup would
have the dialog delete rows the page says the product leaves standing.

**Modes are mandatory, and every refusal happens before anything is deleted.**
`summarize_removal_from_payload` (`src/construction_pm/summarize.py:1031-1066`)
knows exactly three keys: `contract_version`, `modes`, `expected_revision`. An
absent or empty selection is `SUMMARIZE_REMOVAL_MODES_REQUIRED` rather than a
silent "both", a mode outside the two the page prints is
`SUMMARIZE_PERIOD_MODE_INVALID`, a key the contract does not know is
`SUMMARIZE_REQUEST_UNKNOWN_FIELDS`, and each answers 400 with the register
untouched (`src/construction_pm/http/project_lifecycle_routes.py:1243-1254`) —
because this command deletes, it takes no default and infers no intent.

**The privilege is the box the page already needs.**
`src/construction_pm/privilege_gates.py:586-591` maps every write method under
`/p6/summarize`, DELETE included, to `project.summarize_projects` — the
"Summarize Projects option" whose G57535-02 page is 488 (`:307`, quoted at
`:581-585`) — so the removal rides the privilege the operator already needs to
run the summarization, asks for nothing Help does not print, and a profile
without the box is refused before the register is opened
(`::test_a_profile_without_the_box_is_refused_and_keeps_every_row`).

**A removal edits rows and leaves the register's account alone.** Ch.11 printed
p.9 of 31 attributes the writing to the roll — "When you roll up data, P6
Professional saves the new summary values to the project database, overwriting
any previously calculated summary values."
(`docs/reference/help/engineering-v26/pages.txt:23838-23841`) — and CUBI's
`project_summarize_state` row, "Last Summarized On" and `record_revision`,
describes that roll. So `remove_periods` reads the state row for a
compare-and-set and writes it back exactly as it was, the way `replace_periods`
already leaves it (`src/construction_pm/summarize_persistence.py:468`, SQLite
store method `:1006`, Postgres twin
`src/construction_pm/summarize_postgres.py:500`): a deletion that erased rows a
roll never wrote must not redate that roll, and it must not quietly succeed
against a screen the operator has since changed. `expected_revision` is
optional — the page prints no confirmation step, so naming no revision deletes —
while a stale one answers `SUMMARIZE_REVISION_CONFLICT` at 409 with every row
standing (`src/construction_pm/http/project_lifecycle_routes.py:1277-1278`).

**Removing a mode the register does not hold is an empty success.** Help prints
no error for it and no warning, and the command is idempotent by construction:
the receipt answers with the rows that went and the rows that stand
(`kind: summarize_spread_removal`, `src/construction_pm/summarize.py:64`), so a
second removal of the same mode reports zero removed and the same standing
count, and the surviving modes are never recomputed or rewritten.

**The row's two older claims are confirmed, not fixed, and are recorded as
non-divergences.** Page 6's third bullet says that with no financial period
calendars the option is selectable "but data will not be summarized by financial
period", which is what the code does: the mode drops out of what the run
overwrites, so an earlier dictionary's spreads survive untouched
(`src/construction_pm/summarize.py:586-592`), and the run reports
`financial-periods-not-defined` (`:102`, emitted `:592`) instead of inventing a
bucket. A day outside a dictionary that does exist is counted
(`uncovered_days` at `:702`) and named (`financial-periods-out-of-range` at
`:103`, emitted `:761`), and the nodes a WBS ceiling or a starting WBS narrows
away keep what they stored before (`:596-604`) — the same rule the per-mode
delete obeys. The audit record of one granted removal is the single row
`summarize.spreads.removed` naming modes, rows_removed, rows_per_mode,
standing_per_mode and record_revision
(`src/construction_pm/http/project_lifecycle_routes.py:1282-1296`).

**Held, with its reason:** no "remove all spreads" control, no
per-activity/per-resource split, and no undo. p.6 prints one sentence and no
interface, so the modes the operator names are the only scope the unit claims;
the dialog offers the removal only for modes the register actually holds
(`summarizeStoredModes` at `apps/web/src/workspace-summarize.ts:997`), because
offering an empty deletion is a dead button; a re-run through Tools > Summarize
is the only recovery the pages imply; and a transport that cannot send DELETE
reports `SUMMARIZE_TRANSPORT_DELETE_UNAVAILABLE`
(`apps/web/src/workspace-summarize.ts:1224`) rather than pretending the rows are
gone.

Status: implemented. The route branch
(`src/construction_pm/http/project_lifecycle_routes.py:1245-1305`), the payload
contract (`src/construction_pm/summarize.py:1031-1066`), the mode binding and
the two store twins (`src/construction_pm/summarize_persistence.py:446-465`,
`:468`, `:1006`; `src/construction_pm/summarize_postgres.py:500`), and the
dialog's removal table (`apps/web/src/workspace-summarize.ts:977`, `:997`,
`:1219`; `apps/web/src/workspace-dialogs.ts:2803-2839`, `:2999`;
`apps/web/src/main.ts:5771-5826`) are this unit's. Witnesses:
`tests/test_summarize_spread_removal_v26.py` (new, 18 legs, including the
four-stage walk that runs with both boxes marked, clears `By calendar`, runs
again, sees the calendar-era rows stand, removes them by name and reads the
register back) beside the six removal legs in
`apps/web/src/workspace-summarize.test.ts` and the reopened-visit fixture in
`apps/web/src/workspace-dialog-open-state.test.ts`. Help-topic ledger rows 30 and 35 - the ch. 12 and ch. 11 entries for the same page, which
carried the identical two reasons - stand with MATCH on this basis, and the ADM-004 §2.1 row
of 2026-12-21 records the same closure. The ch. 11 entry carried two corpus coordinates this
unit moved, and COV-05 re-read both from the page whose own footer names it:
`docs/reference/help/engineering-v26/pages.txt:23424-23446` is the section itself - heading at `:23424`, the
"Select summarization periods" step at `:23430-23431` on the page whose footer reads "Page 9 of 31", the removal
Note at `:23471-23472` on the page that reads "Page 10 of 31" - and the ch. 14 field list the four controls are
labelled from is `docs/reference/help/engineering-v26/pages.txt:33585-33634`, whose "Options tab - Admin
Preferences" block prints them at `:33596-33611` under the footer "Page 108 of 187". The coordinates this unit
substituted for them (`:23861`, `:23899-23906`, `:34227-34239`) land on the Global Change statement procedures
and on the Modify Template dialog instead, so that part of the 2026-12-21 repair was wrong: it moved two cites
that already opened onto the section onto pages that do not hold it. The sentences themselves are unaffected -
the leg above addresses them by the printed page, not by a line - and the ledger rows and the derived matrix
still carry the substituted numbers, which COV-06 re-measures under a containment gate rather than half-fixing
here. No live-browser witness was run.


---

### D-615 — What the Industry tab's choice changes on screen, and what it does not

**What the page prints.** G57535-02 ch. 12 printed p. 9
(`docs/reference/help/engineering-v26/pages.txt:25024-25035`) prints one table whose middle column is the
whole mandate, under the heading "Industry Types" (`:25024`) and the column titles "Industry Type", "Industry
Terminology Examples" and "Default startup window in P6 Professional" (`:25026-25027`). Each row wraps across two printed
lines: "Engineering and Construction" carries "Budgeted Units Budgeted Cost" and "Activities window"
(`:25028`) with "Original Duration" on the next (`:25029`); "Government, Aerospace, and" carries "Planned
Units Planned Cost Planned" and "Projects window" (`:25030`) with "Duration" on the next (`:25031`);
"High-Technology, Manufacturing" carries the same planned column and "Projects window" (`:25032-25033`);
"Utilities, Oil, and Gas" carries the budgeted column but "Projects window" (`:25034-25035`). The
Administration Guide prints the four steps and both copies of the table on printed p. 18, whose footer at
`:1518` reads "Page 18 of 25" (`docs/reference/help/administration-v26/pages.txt:1467-1471` for the
procedure, register page 463): the first table at `:1484-1493`, the second at `:1506-1515`. In the first the
third row is spelled "High-Technology, Manufacturing," / "and Others" (`:1490-1491`) where the second prints
the row without the tail (`:1512`), and the first is the spelling CUBI's stored enum
`high_technology_manufacturing_others` follows; printed p. 17 carries only the section's heading and its own
sentence (`:1455`, `:1457-1459`, footer at `:1462` reads "Page 17 of 25"). Ch. 14 printed p. 91
(`docs/reference/help/engineering-v26/pages.txt:32734-32746`) is the tab's own field definition.
COV-05 re-read every coordinate in this paragraph from the page whose own footer names it on 2026-12-30, and
two things moved: the engineering line numbers had drifted by 462 lines, and the Administration Guide's
procedure is on printed p. 18 with its tables, not on p. 17 with the table following it. What the pages print
is unchanged; only where they print it was wrong here.

**The decision.** The four stored industries and their two effects were settled in D-612; what was left
open was the consequence. The server now derives the printed spellings into the preferences read as
`industry_labels` (one dict per row, keyed units/cost/duration) and the client prints them, so the
captions the row ties to the choice follow it instead of sitting on one neutral wording. The read is the
authority for the English half: `INDUSTRY_TERMINOLOGY_LABELS` in
`src/construction_pm/administration_persistence.py` is mirrored, not re-derived, by
`apps/web/src/workspace-terminology.ts`, and a wording change there fails
`tests/test_industry_terminology_v26.py::test_the_client_module_spells_the_printed_captions`.

**Where the page is silent, and the conservative path it leaves.**

- The pages print no caption for a header that carries units in one view and cost in another. CUBI already
  spelled that header "Budgeted or Planned", so the sweep maps it to the industry's first word
  ("Budgeted" / "Planned") rather than guessing which of the two columns the reader means.
- The pages are English. Where a surface already prints the industry's own English spelling, its own
  Persian wording is kept, because two Persian registers for the same caption ship in this tree
  ("هزینه برنامه‌ای" at `apps/web/src/workspace-assignments.ts:210`, "هزینهٔ برنامه‌ریزی‌شده" at
  `apps/web/src/workspace-dialogs.ts:2688`) and nothing on p. 9 chooses between them. Where the industry
  changes the English, the Persian comes from the same row of this table, so a caption never arrives
  half-moved.
- The Columns dialog keeps an operator's retyped title exactly as written. No printed page says a name an
  administrator renamed should be renamed again by the industry, so `columnTitle()` resolves only the
  field's default name (`apps/web/src/p6-columns-dialog.ts:110-116`).
- The default startup window arrives on an asynchronous read, after the shell has already picked its
  window. It is applied once, and only for a session that has no module address and no remembered window
  of its own and has not since navigated (`industryStartupMenuWhenUnremembered`). That is the narrowest
  reading of the Note printed above that table on p. 18 — "the new industry setting is immediately
  effective for new users. However, the change will not take effect for users who have logged in since it
  was last set" (`docs/reference/help/administration-v26/pages.txt:1475-1477`): a reader who is already in a
  window keeps it. The administrator who made the change sees it in their own session at once, because the
  preferences write returns the row and the shell re-reads it.
- "The industry type determines the terminology and default calculation settings that display in P6
  Professional" (ch. 12 printed p. 9, `docs/reference/help/engineering-v26/pages.txt:25018-25020`, and the same sentence at
  `docs/reference/help/administration-v26/pages.txt:1497-1499`) and "terminology and default settings for calculations"
  (ch. 14 printed p. 91, `docs/reference/help/engineering-v26/pages.txt:32736-32738`) are the only calculation sentences the pages print, and ch. 14's four per-industry
  sentences (`:32739-32746`) differ from one another only in the industry they name. No table anywhere
  spells a calculation default per industry, so nothing is derived for it: D-612's two-value effect set
  stands, and this row records the clause as unspelled rather than inventing settings the corpus never
  names.
- Three surfaces spell a printed caption in a lowercase casing rather than the table's: "Budgeted units"
  in the assignment form (`apps/web/src/workspace-activity-details.ts:999`), "Planned cost" in the same
  sheet's assignment and expense forms (`:1003`, `:1252`) and "Budgeted cost" in the summarize-baseline
  dialog header (`apps/web/src/workspace-dialogs.ts:2882`). The pages print one spelling, not two, so the
  map resolves the casing this tree ships instead of skipping it, and
  `tests/test_industry_terminology_v26.py::test_a_lowercase_caption_variant_is_painted_through_the_module`
  refuses a bare literal coming back.
- The corpus is English and CUBI's Persian comes from this table, so no printed page says what an
  industry-spelled caption should read in the tree's other languages. Fifteen catalog entries key on one of
  these captions, and every one of them is the duration caption ("Original Duration" / "Original duration"):
  five in `apps/web/src/workspace-locale-catalogs.ts:1038,1069,1100,1131,1162`, three in
  `apps/web/src/workspace-ui-translations.ts:317,394,612`, one each in `workspace-turkish-catalog.ts:217` and
  in the six `workspace-arabic-ui.ts:157`, `workspace-french-ui.ts:153`, `workspace-russian-ui.ts:153`,
  `workspace-turkish-ui.ts:154`, `workspace-korean-ui.ts:157`, `workspace-japanese-ui.ts:157` catalogs.
  Inventing six translations per language for a vocabulary the pages never localize is the larger invention,
  so the sweep leaves them: a caption the industry moves resolves through the module, and where a catalog has
  no entry for the moved spelling the surface prints the industry's own English rather than a translation of
  the other industry's wording. The units and cost captions have no catalog entries at all, so they already
  printed the module's pair for every non-Persian locale.
- The sample route (`apps/web/src/workspace-visual-demo.ts`) prints illustrative tables whose literals its
  own suite pins at `apps/web/src/workspace-visual-demo.test.ts:205,220`. The printed procedure names the P6
  windows, not this demonstration surface, so it is deliberately outside the sweep.

## Unit 5 — Consent Notices

### D-501 — What are the consent types? (was: an inference)

Question that was open: ch.12 printed p.2 says "Select a consent type from the list"
without printing the list. Earlier work guessed five privacy categories.

Help answer — `engineering-v26/pages.txt`, ch.14 **Consent Notice tab - Admin
Preferences dialog box (P6 Professional Only)**, printed p.38 of 187:

> "Consent Type: Select the type of consent notice to configure.
> • Add resources: Enables you to create a consent notice a user must accept before
> they add, copy and paste, or import Resources in P6 Professional or check in a
> project.
> • Add users: … before they can create new users or add users from LDAP …
> • Download data: … before they export projects, publish project websites, run or
> schedule reports, or print from P6 Professional.
> • Login page: … a user must accept to log into P6 Professional.
> • Visualizer login: … before they log into P6 Visualizer."

Decision: the register holds exactly those five types, keyed
`add_resources, add_users, download_data, login_page, visualizer_login`, with the
printed labels in `CONSENT_TYPE_LABELS`. The privacy-category guess is deleted.

Evidence: `tests/test_admin_consent_notices_v26.py::test_the_consent_type_list_is_the_one_the_dialog_prints`
and `::test_only_the_printed_types_can_be_configured`.

### D-502 — Which acceptance states does the audit tab report?

Help answer — ch.14 **Status of User Acceptance tab - Admin Preferences dialog
box**, printed p.168 of 187:

> "Status: Shows whether the user has Accepted, Rejected, or Not Responded to this
> consent notice type."
> "Modified Date: Shows the date that the user Accepted or Rejected this consent
> notice type."
> Columns: "Consent Notice Type … Personal Name … Status … Modified Date … User Email
> Address … Office Phone".

and ch.12 **Auditing Consent Notices (P6 Professional Only)**, printed p.3 of 49:

> "print a list of the users who have accepted, rejected, or not yet responded to
> consent notices".

Decision: two stored answers (`CONSENT_DECISIONS = accepted, rejected`) plus the
derived `CONSENT_STATUS_UNRESPONDED`; the storage read returns
`(user_id, status, responded_at)` which is the Status + Modified Date pair, and the
web tab supplies the identity columns from the user directory.

Evidence: `::test_the_grid_reports_the_three_printed_states`.

### D-503 — When does an old answer stop counting?

Help answer — ch.14 printed p.38:

> "Once a user has accepted a consent notice type, they will no longer see that
> consent notice unless the text has been modified since the last time they accepted
> the consent notice."

Decision: an acceptance row stores `accepted_text_hash`, the SHA-256 prefix of the
Consent Message the user was shown (`consent_text_hash`). `ConsentAcceptance.status_for`
reports Not Responded when that hash no longer matches the configured message, so an
administrator edit re-prompts every user without deleting their history. Re-accepting
binds the new hash.

Evidence: `::test_editing_the_text_makes_every_previous_answer_lapse`,
`::test_recording_an_answer_keeps_the_text_the_user_was_shown`,
`::test_the_postgres_twin_binds_the_answer_to_the_stored_text`.

### D-504 — What does Forget All User Acceptance reset?

Help answer — ch.14 printed p.168:

> "Forget All User Acceptance: Sets the acceptance status for all users to Not
> Responded for this consent notice type."

and ch.12 printed p.3: "To reset all users status of this consent notice type, click
Forget All User Acceptance."

Decision: the operation is scoped to `(tenant, project, consent_type)`; other consent
types keep their answers. Rows are removed rather than flagged, because the printed
state is "Not Responded", which the register already expresses as the absence of a
current answer. Audited as `consent_notice / <type> / forget_all`.

Evidence: `::test_forget_all_resets_one_type_and_leaves_the_others`,
`::test_the_postgres_forget_all_is_scoped_to_one_consent_type`.

### D-505 — Who does the Email button address? (two pages, different wording)

ch.12 printed p.3: "To email users who have rejected **or not responded** to a consent
notice click Email."
ch.14 printed p.168: "Email: Enables you to send an email to the selected users who
have rejected this consent notice type."

Decision: the procedure page governs what the button is for, the field page describes
the default selection. The tab therefore offers Email for `rejected` **and**
`not_responded`, and never sends anything from the administration surface itself; the
audience is computed from the same status read the grid shows.

Evidence: covered by the D-502 status read; the web tab test pins which rows are
selectable for Email.

### D-506 — Is there a user-side withdrawal, and per what scope?

Help answer — ch.14 **Personal Information tab - User Preferences dialog box**,
printed p.112 of 187:

> "Forget User Acceptance: Click this button if you want to withdraw your previous
> agreements to consent notices."

and **Getting Started → About Consent Notices**, printed p.1 of 93:

> "If you refuse consent, you will be denied access to P6 Professional."

and the same corpus, printed p.80 of 93 (Setting User Preferences, step 12): "Click the
Personal Information tab, and enter your contact details. You can withdraw your
acceptance for your details to be kept in the system ny clicking Forget User
Acceptance."

Decision: two primitives. `forget_consent_acceptance` removes one user's answer for one
type (the storage-level fact); the service-level withdrawal for the User Preferences
button clears that user's answers across the five types, because the printed wording is
plural ("agreements to consent notices"). The login consequence is enforced by the
`login_page` status read, not by deleting the user.

Evidence: `::test_forget_user_acceptance_withdraws_one_users_answer`.

### D-507 — Modify / Print / Copy / Preview: what is server state?

Help answer — ch.14 printed p.38-39:

> "Modify: Opens the Consent Message Editor to enable you to enter and format a
> consent message. Print: Enables you to print the consent message. Copy: Copies the
> text in the Consent Notice Message field to the clipboard. Preview: Enables you to
> see a preview of the consent notice message as it will be shown to users."

Decision: only the message text is stored. Help nowhere prints a markup model, so the
register keeps the text as entered and the tab renders it as-is; Modify edits it, Copy
and Print are client actions with no endpoint, and Preview renders the stored text
through the same component the user-facing dialog uses, which is what "as it will be
shown to users" asks for.

### D-508 — May a notice be enabled with an empty Consent Message? (Help silent)

Help is not explicit: ch.12 printed p.2 step 4b says only "Select Enable Consent Notice
to allow the notice to be shown to users of the selected consent type", and the page
before it tells the administrator to "Enter and format the text for the consent notice".

Recorded as an inference from those two quoted sentences: enabling a blank notice would
show a dialog that consents to nothing, so `ADMIN_CONSENT_MESSAGE_REQUIRED` refuses it
while the type may still be saved as a disabled draft. Not blocking; if a future Help
page prints otherwise, the code changes with this entry.

Evidence: `::test_enabling_a_notice_without_message_is_refused`.

### D-509 — Which users appear on the Status of User Acceptance tab?

ch.14 printed p.168 gives the columns "Personal Name, Status, Modified Date, User Email
Address, Office Phone", and ch.12 printed p.3 says the Email button addresses "users who
have rejected or not responded" while Print gives "a list of all users and their consent
status". Those two sentences together decide the row set: the tab is built from the
registered users (Admin > Users, G57530-01 ch.8), because only that register carries a
name, an e-mail address and a phone, **and** a user who answered is never dropped even
when no register row matches the answer — hiding a rejection would contradict the
sentence about e-mailing users who rejected.

Implemented as that union in `AdministrationAPI.consent_acceptance_grid`: register rows
carry their identity columns and read `Not Responded` until they answer; an answer with
no register row is listed with the user id in the name column and empty e-mail/phone,
which is the recorded fallback rather than an invented identity. `directory_available`
tells the tab which of the two cases it is showing.

Evidence: `::test_the_acceptance_grid_joins_the_users_it_must_show`.

### D-510 — What does the Email button leave behind, and what does Print do offline?

Help answer — ch.12 printed p.3, whose own footer is "Page 3 of 3" (G57530-01;
G57535-02 repeats it on ch.12 printed p.3 of 49, and ch.14 printed p.168 of 187 labels
the same three commands):

> "To email users who have rejected or not responded to a consent notice click Email."
> "To print a list of all users and their consent status click Print."

and from the field page:

> "Email: Enables you to send an email to the selected users who have rejected this
consent notice type."

The two pages name the button and its audience but nowhere define what a send is in the
data, and this product has no mail transport at all - register row 113 "Enter email
settings" is a GAP - so D-505's "the administration surface sends nothing" had to
become a concrete record rather than a refusal.

Decision: **Email records, and says so.** The verb writes one `project_administration_
audit` row in the shape Forget All already uses (`record_consent_email_request`,
src/construction_pm/administration_persistence.py:1507 Protocol, SQLite :3198, Postgres
:4663 - entity_kind `consent_notice`, entity_id the type, action `email`, details the
audience size) and answers `emailed: false, delivered: false, transport: "none"`, which
is the convention status_update.py:1242 already keeps for Send Email (`"delivered":
False` at :1269). A receipt that claimed a send would be the product inventing an
action it does not have; a silent no-op would be the button Help prints not existing.
The client states the refusal in its own notice, so the administrator reads the same
truth the record holds.

Decision: **Print is the window, not a write.** D-507 ruled Print has no endpoint and
this unit kept it: the button hands the table the tab already painted to the host's own
print dialog (`options.print`, else `window.print` - the two places CUBI prints today,
apps/web/src/enterprise/pages/records.ts:240 and apps/web/src/main.ts:3635), and a
runtime with neither repaints with "This window cannot open a print dialog."
(apps/web/src/workspace-administration.ts:738, :7076, :7655-7685). A dead button is the
one answer the operator cannot act on.

Decision: **the audience is derived, not recomputed.** `AdministrationApi.
consent_email_request` (src/construction_pm/administration_api.py:847-900) composes the
grid the GET returns and emails exactly the rows it paints as Rejected or Not Responded,
never Accepted, and hands a failed read straight back as the answer - so the receipt and
the screen cannot disagree. Where the pages differ, ch.14 printed p.168's "the selected
users" is the field describing a default selection and ch.12 printed p.3 is the
procedure giving the button its purpose; D-505 already ranked them, and this tab offers
no row selection, so the audience is the whole not-Accepted list of the page.

Two clauses stay unsatisfied and are recorded rather than worked around: p.38 of ch.14
names a Consent Message Editor for text CUBI stores plain (D-507 keeps it as entered),
and no action outside the Administration read - login, add resource, add user, download
data, Visualizer - blocks on a stored answer yet. That is why both consent rows of the
ledger are PARTIAL and not MATCH.

Evidence: `tests/test_admin_consent_notices_v26.py::test_the_email_button_records_the_
audience_it_names`, `::test_the_email_button_over_http_addresses_the_rows_the_tab_shows`,
`::test_the_email_button_passes_the_grid_failure_through`, and in
`apps/web/src/workspace-administration.test.ts` "a member gets Print on the acceptance
tab but not the write commands" and "a window that cannot print says so instead of
looking idle". Twelve shipped guards broken one at a time on this tree, each file
restored byte-identically after its leg: eleven reddened on the first pass, and the
twelfth - deleting the grid-failure pass-through - stayed green, which is how the
pass-through leg came to exist and why a green mutant is treated as a hole in the tests
rather than as a spare line of code.

---

## Unit 4 — Financial Periods and its calendar (inferences re-checked against Help)

### D-401 — Period dates cannot overlap and cannot be edited (Help explicit)

ch.12 printed p.24 of 49: "The start and end dates of a financial period cannot overlap
existing financial period dates." / "You cannot modify the start and end dates of a
financial period after you create it." / "All periods start at midnight and end at
11:59 PM."
ch.14 **Financial Periods dialog box**, printed p.69 of 187: "Start Date: The period
start date. This field is not editable. End Date: The period end date. This field is not
editable."

Status: already implemented as `OVERLAPPING_FINANCIAL_PERIOD` and
`IMMUTABLE_FINANCIAL_PERIOD`. The checkpoint text that called the closed-interval model
an inference is upgraded to a quoted rule.

### D-402 — Delete is refused for periods holding past actuals, and batch delete is all-or-nothing (Help explicit)

ch.12 printed p.24: "You cannot delete a financial period that contains past period
actual data for at least one project. If you attempt to delete multiple financial periods
at the same time, none of the financial periods will be deleted if any period contains
past period actual data."

Status: implemented as `FINANCIAL_PERIOD_HAS_PERIOD_ACTUALS` plus `delete_many`, which
rolls the whole selection back.

### D-403 — Deleting a whole calendar (Help has no such procedure)

The ch.12 contents pages (printed pp.20-24 of 49) list "Create a financial period
calendar" (p.21), "Create a financial period" (p.22), "Create a batch of financial
periods" (p.23) and "Delete a financial period" (p.24). No page prints a delete-a-
financial-period-calendar procedure, and ch.14 has no *Financial Period Calendars
dialog box* reference section — only *Assign Financial Period Calendars dialog box*
(printed p.15 of 187).

Recorded as not-quoted. The product still needs a refusal rule, so the conservative one
stays: a calendar that still holds periods, or that is assigned to a project or to the
default slot, cannot be deleted. Both codes are accepted by the live test
(`FINANCIAL_PERIOD_CALENDAR_HAS_PERIODS` or `FINANCIAL_PERIOD_CALENDAR_IN_USE`) because
Help does not print the message.

### D-404 — The privilege that guards all of it (Help explicit)

ch.12 printed pp.22 and 24 of 49 repeat: "You must have the Add/Edit/Delete Financial
Period Calendars global privilege to add or edit data in the Financial Periods dialog
box." Implemented as `global.add_edit_delete_financial_period_calendars` behind
`AdministrationAPI.security_write_allowed`.

Corrected 2026-12-22, blame-scoped to the citation and to it alone: the gate is what this entry
always said it was. The four pages first named here do not all print the note. Measured on the
corpus with each page's own footer as its address, the sentence prints on printed p.22 of 49
(chunk 476, *Create a financial period*) and printed p.24 of 49 (chunk 478, *Delete a financial
period*); printed p.21 (*Create a financial period calendar*) and printed p.23 (*Create a batch of
financial periods*) print no privilege sentence at all, nor does printed p.20. Printed p.33 of 49
(chunk 487) names the same privilege in the *Project profiles* option list. The wording is not
identical on the two pages either, and the new legs quote each form where it prints: the
*Financial Period Calendars dialog box* form prints on printed p.22 of 49 and on the Administration
Guide's printed p.2 of 4 only, while both guides' delete pages add "…global privilege to delete a
financial period". G57530-01 ch.7 carries the same three pages as printed pp.2, 3 and 4 of 4.

### D-405 — The delete page's remedy has no HTTP surface, and a moved date is refused with the generic 400

G57530-01 ch.7 printed p.4 of 4 and G57535-02 ch.12 printed p.24 of 49 print the same remedy for a period
that holds past period actuals: "In this case, to delete a financial period, you must archive and delete the
project containing past period actuals, then delete the financial period."

Help is explicit, so nothing here waits for the owner; what the owner would choose is scope. Over the served
composition the flow is unreachable: DELETE `/api/projects/<id>`, DELETE `/p6/activity-period-actuals/<id>`
and DELETE `/p6/activity-period-actuals` each answer 404 `ROUTE_NOT_FOUND` and the blocked period stays in
the register, all four assertions taken in one run by tests/test_p6_financial_periods_v26.py:1100. The service
half exists behind the layer (src/construction_pm/application/project_lifecycle_api.py:145, whose only caller
today is src/construction_pm/scenario_merge.py:1617), so the missing half is an HTTP surface and not a
computation.

The create page carries the second residual. printed p.22 of 49 makes the name the field an operator clicks
to edit and printed p.1 of 4 derives past period actuals from the stored period performance of the calendar in
force. The stores do refuse a moved date or a moved status with `IMMUTABLE_FINANCIAL_PERIOD`
(src/construction_pm/p6_financial_period_repository.py:110 and the Postgres twin :359), but the route's except
arm (src/construction_pm/http/project_lifecycle_routes.py:2868-2877) names the overlap code alone, so the
immutability refusal reaches an operator as the generic 400 `P6_FINANCIAL_PERIOD_REQUEST_INVALID`
(pinned over HTTP by tests/test_p6_financial_periods_v26.py:1040), and a period actual is written directly
through POST `/p6/activity-period-actuals` rather than as the performance of a calendar.

Decision: pin both answers with legs and name them in the ledger, rather than edit
src/construction_pm/http/project_lifecycle_routes.py, which the concurrent feature line is mutating on the
same days. Rows 20 and 23 of the verdict ledger therefore stand at PARTIAL on these two clauses and not on
the calendar, which is shipped; the work this decision leaves open is an HTTP surface for project delete plus
actuals delete that reaches the existing service, and a typed mapping for `IMMUTABLE_FINANCIAL_PERIOD`.

Status: pinned, not implemented. Re-checked 2026-12-22 against main `29c2cdeb5`.

---

## هشت ردیف «نیازمند تصمیم مالک» — تصمیم‌گیری از Help v26 (2026-12-21)

دستور مالک: این هشت ردیف بر مبنای Help v26 حل می‌شوند، نه با انتظار برای تصمیم مالک؛ فقط
جایی که Help روشن پاسخ نمی‌دهد یا با واقعیت استقرار در تضاد است، سؤال باز می‌ماند. این بخش
همان حل‌ها را با نقل‌قول و شمارهٔ صفحهٔ چاپی ثبت می‌کند و از صف کار فنی جداست.

| ردیف (خط ماتریس) | پاسخ Help | تصمیم | کار بعدی | سؤال باز برای مالک |
| --- | --- | --- | --- | --- |
| RPT-001 (98) | دارد | print/preview و aggregateها الزام Help‌اند؛ زمان‌بندی درون‌برنامه‌ای الزام نیست | RPT-001b/c (خط گزارش‌دهی) | نه |
| REF-002 (109) | دارد | سطح دسترسی ماژول باید بر privilege پیشی بگیرد | مالکیت اجرا: خط ۲ | نه |
| REF-003 (110) | دارد | انتخاب OBS در زمان ساخت reflection لازم است | مالکیت اجرا: خط ۲ | نه |
| TRK-003 (126) | — | تصمیم مالک ندارد؛ سقفش شاهد مرورگر خط ۱ است | شاهد خط ۱ | نه |
| PUB-001 (129) | دارد/تعارض | Graphics ساخته شد (PUB-001b، D-727)؛ Reports tab هم ساخته شد (PUB-001c، D-728)؛ ویرایش تک‌تک عناصر هم ساخته شد (PUB-001d، D-735)؛ Publish Directory با مدل استقرار می‌جنگد | شاهد مرورگر ردیف ۸۶ (۶ → ۱۰ سناریو) + یک سؤال مالک | بله (فقط publish directory) |
| ADM-004 (130) | — | تصمیم Help لازم نیست؛ فقط شاهد مرورگر | کلیک مالک (نام‌گذاری‌شده) | نه |
| ADM-005 (131) | دارد | D1، D2، D3، D5، D6 با Help بسته شد؛ D4 سکوت Help است با مسیر محافظه‌کارانه | ADM-005b فرود آمد (#2753 → `4fd098b8d`) و ADM-005c هم (نیمهٔ حالت ویرایش)؛ ماند: دانه‌درشتی سطح دسترسی؛ شاهد CI تازه روی همان سرِ فرود بسته شد: run 51871587624 روی `e1c1cac1e` (D-724؛ شاهد اول 51757465925 روی `26cb0e4b4` در یادداشت ردیف ماند) | نه |
| ADM-006 (132) | دارد | جاروب اصطلاحات الزام Help است، نه تصمیم مالک | ADM-006c | نه |

### D-700 — ADM-005 D1: "launch" یعنی محصول نشانی را باز می‌کند؛ ربطی به اجرای برنامه بیرونی ندارد

ch.12 printed p.4 of 49 (`engineering-v26/pages.txt:24735-24737`): "You can create a list of
websites that users can launch from user defined fields (UDFs), projects websites, and Notebook
topics, by double clicking on the website and selecting Launch." ch.14 printed p.62 of 187
(`:31250`) adds "Checkbox: Marked websites are launchable by users." Help names the observable
result — the marked site becomes openable — and says nothing about a process being spawned. A
browser-served deployment satisfies that sentence with the shell's own navigation call
(`window.open(url, "_blank", "noopener,noreferrer")`, the same call `apps/web/src/main.ts:3616`
uses for Help itself). **D1 is closed by Help.** The coupling this row recorded to TOOLS-003's row
113 is dropped: that row launches an administrator-defined *executable* ("Tools > Launch
Application"), which a web application cannot start without a native handler; the two rows share
the word "launch", not the requirement, so they no longer move together.

### D-701 — ADM-005 D2: "sortable" describes the list's display, not the stored order

ch.14 printed p.62 of 187 (`:31251-31252`): "Site list: Displays a sortable list of sites you want
to allow users to be able to launch. You can edit a website in this list by double clicking on it."
Help asks for a sortable *display* and for in-place edit; it never says the sorted order is the
stored order, and the write path is a whole-list replace, so a header click cannot rewrite the
register. **D2 is closed by Help exactly as built** — no owner decision.

### D-702 — ADM-005 D3: Notebook topics are stored objects, and Help prints both halves

The dictionary is Help's own admin surface: ch.12 printed p.17 of 49 (`:25471-25472`) says "Use
notebooks to set up general categories for activity, project, EPS, and WBS notes. You can assign
notebooks in any project.", and p.18 of 49 (`:25486-25487`) "Mark the checkbox in the appropriate
column to make the new notebook available in EPS, Project, WBS, or Activity views." The note body
is stored too: ch.6 printed p.67 of 68 (`:14313-14315`) walks "Display Activity Details, then click the
Notebook tab." after "Select the activity to which you want to assign a note." So the third surface
of the clickable-website sentence is a persisted note under a persisted topic.

Product state measured on this tree: the **topic dictionary exists server-side** —
`src/construction_pm/administration_persistence.py:240` carries `notebook_topic` in the category
kinds, `:311-312` its code and label, `:361-365` the four per-view booleans (`eps`, `project`,
`wbs`, `activity`) — consumed by `apps/web/src/workspace-administration.ts` and witnessed by
`tests/test_admin_categories_v26.py`. The **note object does not**: no table stores an activity,
project, WBS or EPS note under a topic (the only `note` column in the expense DDL,
`src/construction_pm/p6_expense_repository.py:69`, belongs to a different object), and
`apps/web/src/workspace-activity-details.ts:1568` states the read model keeps notes browser-local.

**D3 is therefore closed by Help as a requirement, and reopened only as a scheduling question.**
The behaviour is not the owner's to invent; the work is a bounded unit — call it ADM-005b — that
stores a notebook note per subject with its topic, then lets the launch gesture bind on that
surface. What remains for the owner is priority, not semantics: whether ADM-005b is funded before
the rest of the line-3 queue. ADM-005's matrix status is unchanged by this entry: it stays
`WIRED_WRITE`, because the gesture still reaches two of Help's three surfaces.

Closed 2026-12-23 by HS-010, which funded the unit this entry named instead of waiting on a priority ruling:
PR #2753, squash `4fd098b8d`, base `14fc0095b`, branch `feat/line3-hs010-adm005b-notebook-store`. A note is now
a stored object under a stored topic - migration step 70 `_initialize_notebook_notes`, whose table is
`project_administration_notebook_note`, served as `p6-notebook-notes.v1` and rendered by
`apps/web/src/workspace-notebook.ts` into the Activity Details Notebook tab - and the read-mode row body carries
`data-website-text` (`workspace-activity-details.ts:1006`), which is the attribute
`workspace-website-launch.ts:470`/`:487` binds the double-click on. D3's semantics are closed on code; the
scheduling question this paragraph answers by the landing itself.

Three things the landing does not prove, named rather than rounded off. (1) No CI Chromium leg has double-clicked
a *stored* notebook row and watched the launch, so ADM-005 keeps `WIRED_WRITE` and the matrix row says so.
(2) Help's sentence covers edit mode too (`:24738-24739`, "For any text field in edit mode..."), and the
notebook's editable body is a plain `<input>` (`workspace-activity-details.ts:1005`) while the UDF text fields
and the comments textarea carry the `data-website-field` hook (`:600`, `workspace-comments.ts:155`; the
convention is enforced by `workspace-website-launch.test.ts:624`, `:631`) - booked as unit **ADM-005c**.
(3) The write gate is coarser than its own docstring: `_require_notebook_writer` cites the WBS/EPS record
privileges of ch. 14 printed pp. 165-166 but checks `Permission.PROJECT_WRITE`
(`administration_application.py:611-625`), so a coarse project write currently costs a notebook row. That is
booked as a privilege-granularity residual on ADM-005b, not quietly widened or narrowed in this unit.

Item (2) closed 2026-12-23 by **ADM-005c**: the editable notebook row body now carries `data-website-field`
(`apps/web/src/workspace-activity-details.ts:1007`), which is the only selector `websiteTargetAt` consults on the
edit half (`apps/web/src/workspace-website-launch.ts:387-395`) and the attribute the single app-root bind listens
for (`apps/web/src/main.ts:2644`, whose comment already named "notebook notes in the Details pane"). A URL typed
into a notebook row therefore answers a right-click with Launch and Copy before any save, exactly as a UDF text
field does; a double-click there stays inert by the same convention (`websiteTargetAt` returns the field only for
the right-click half, and the bind's double-click path skips edit fields on purpose). Two comparisons guard the
attribute - the rendered editable row in `workspace-activity-details.test.ts`, and the static convention test at
`workspace-website-launch.test.ts:612` that already enforces the other surfaces - and deleting the attribute fails
both. (1) and (3) stand, so this entry's status sentence is unchanged: ADM-005 remains `WIRED_WRITE`.

### D-703 — ADM-005 D4 and D6: server owns availability, and %20 is Help's own encoding

D4 (who decides a site is launchable) is Help-silent about mechanism, and the conservative reading
stands and is recorded as such: the browser decides only a token's shape, and every verdict comes
from the server, failing closed. D5 and D6 are Help-explicit. D5 — p.4 of 49 (`:24738-24739`) and
p.62 of 187 (`:31248-31249`) both print "For any text field in edit mode, users can right click on
the website, then choose to either launch or copy the site." with no condition on the copy verb, so
copy is offered independently of launchability exactly as built. D6 — p.62 of 187
(`:31256`) prints "Website paths cannot contain spaces. You can include %20 in a path to represent
a space.", so the stored value is kept raw in both directions, as the route comment says. **No
owner decision remains on D4-D6.**

### D-704 — ADM-006 D-612: the terminology sweep is a Help requirement, not a surface decision

ch.12 printed p.9 of 49 (`:25018-25020`): "The industry type determines the terminology and default
calculation settings that display in P6 Professional." The same page's table (`:25026-25035`)
prints the mapping it means — Engineering and Construction and Utilities, Oil, and Gas take "Budgeted
Units Budgeted Cost" plus "Original Duration"; Government, Aerospace, and Defense and
High-Technology, Manufacturing take "Planned Units Planned Cost Planned" plus "Duration" — and the
column "Default startup window in P6 Professional" splits Activities window from Projects window.
p.10 of 49 (`:25070-25079`) repeats the table, and the Note at `:25060-25063` fixes *when* a change
applies: "the new industry setting is immediately effective for new users. However, the change will
not take effect for users who have logged in since it was last set."

D-612 held this as "a real surface decision, not a decorative control". Help removes the decision:
the labels are the requirement. What remains is engineering, registered as unit **ADM-006c**:
consume the stored `industry_terminology` (`budgeted` or `planned`) in the activity surfaces that
today print one neutral "Budgeted or Planned" string
(`apps/web/src/workspace-activity-details.ts:964`, `:1297`), consume `industry_startup_window` in
the window the shell opens, and obey the Note's per-user effectiveness rather than a global switch.
ADM-006 stays `WIRED_WRITE`, and its acceptance clause keeps naming the un-consumed half; this
entry changes only who decides — Help, not the owner.

Closed 2026-12-23 by HS-009. The engineering ADM-006c was registered as is delivered and witnessed: `industrySayArgs` supplies the stored pair to the activity surfaces (`workspace-activity-details.ts`:66, at the two sites this row once named as one neutral label (`:965`, `:1299`)), the startup-window half is read from the stored row in a served browser, and the per-user effect the Note fixes is what the walk's re-read leg exercises rather than a global switch. Matrix line 132 therefore moves to `VERIFIED` on run 51225868919 (`36fdf5654`, 9 legs, 9 pass / 0 fail, no unattributed noise), and the sentence above - "ADM-006 stays `WIRED_WRITE`, and its acceptance clause keeps naming the un-consumed half" - is the part this entry retires; who decides (Help) and what the requirement was (the printed mapping) do not move.

### D-705 — ADM-004: no Help question, one named click step

Nothing in ADM-004's residual is a Help ambiguity: ch.12 printed pp.3-9 and ch.14's field
definitions supply every field, range and behaviour the row claims, and ADM-004b-g closed the
sub-items one tab at a time. The only unclosed half is the witness kind: no ADM-004 unit walked the
dialog in a browser. The exact step, for the owner's own session: **Administration rail → Admin
Preferences → open the Data Limits, ID Lengths, Time Periods, Online Help and Earned Value tabs in
a served preview, change one field in each, Save, reload, and confirm the value returns.** Until
that walk exists the row stays `WIRED_WRITE` and the audit records "Not VERIFIED".

Amended 2026-12-22 by ADM-004k, measured rather than inherited: the sentence above is too broad.
Two ADM-004 units did walk the served dialog in a browser - ADM-004b opened the Online Help pair
(apps/web/e2e/help-online-preference-v26.mjs) and ADM-004d painted and submitted the General and
Data Limits tabs (apps/web/e2e/code-separator-ceilings-v26.mjs, line 4's register row 84). What no
browser has painted and submitted is the ID Lengths, Time Periods and Earned Value tabs, which is
exactly the scope ADM-004l takes through the dispatchable browser-witness job on a pinned PR head.
The conclusion does not move: until that walk is booked the row stays WIRED_WRITE and the audit
records "Not VERIFIED"; what moves is that the residual is three tabs, not five.

### D-706 — PUB-001: Graphics and Reports tabs are Help requirements; the publish directory genuinely conflicts

The procedure closes with two tabs this build does not offer. ch.10 printed p.3 of 5
(`:22839-22841`): "Click the Graphics tab and specify which activity or tracking layouts to include
as graphical reports in the Web site." and "Click the Reports tab and specify which reports to
include in the Web site." ch.14 printed p.85 of 187 (`:32411-32415`) defines the first: "Include in
project web site: Mark to include the activity and tracking layouts on the project Web site. Activity
Layouts: Specify the activity layouts you want to include on the project Web site. Tracking
Layouts: Specify the tracking layouts you want to include on the project Web site." **Help answers
this part outright**, so the two residuals become bounded units — PUB-001b (Graphics tab: the
project's stored activity and tracking layouts published as graphical reports, per layout an include
flag) and PUB-001c (Reports tab: which stored reports the site carries) — and the row's own text
already states the window says so. The per-element scheme customizer is a PUB-001d item with the
same basis (ch.10 names Edit Scheme, p.2 of 5).

One item is a real conflict, and it is the only owner question this row keeps. ch.10 printed p.2 of
5 (`:22821-22822`) says "In the Publish Directory field, type the full path for the folder in which
you want to save the project's Web site files", and ch.14 printed p.62's neighbour defines it as
"The local or network location of the open's project's HTML directory." (`:31951`). A served
browser product has no operator-visible filesystem of the client's, so CUBI's choice — a
CUBI-managed site name retrieved from the product's own route — diverges from Help's *letter*
while keeping its purpose. Per the divergence rule this stays a proposal, not a decision: the row
keeps `WIRED_WRITE` with the divergence named, and the owner's answer is which of the two the
product ships (a client-visible folder path implies a desktop/agent capability the deployment does
not have).

### D-707 — RPT-001: print and aggregates are in Help, and in-app report scheduling is not

Three of the four items the cell lists as absent are Help requirements, and one is not.

Print and preview are explicit. Reporting Guide printed p.1 of 42 (`reporting-guide-v26/pages.txt:214`):
"You can preview and print reports and you can save reports as text or HTML files." p.4 of 42
(`:330`), inside "Run a report" steps: "Choose Print Preview, then click OK." p.5 of 42 (`:387`, `:389`): "To preview the report before printing it, choose Print Preview." and
"To print the report, choose Directly to Printer." The Notes field is part of the output: p.6 of 42
(`:414-415`) "In the Notes field, you can type report comments. The comments you enter are printed".
The guide's own contents page lists "Print a report" (p.8), "Print a report batch", "Print features"
(p.39), "Print a layout or window data" (p.40) and "Select a specific printer to print a layout"
(p.41) — five print topics, so the absence is a gap of substance, not of wording.

Aggregates are explicit too. p.27 of 42 (`:1538-1539`): "To divide the interval totals by automatic
increments, based on the date interval selected, in the Averaging section, mark the Calculate
Average checkbox."; p.33 of 42 (`:1865-1868`): "You can also specify how you want to see summary
data reported across the timescale; for example, you can select to display data for each timescale
interval, or period totals only."

Scheduled and recurring report runs are the exception, and Help settles them *against* the row's
framing. A case-insensitive census of `reporting-guide-v26/pages.txt` answers **0** hits for
"schedul", and ch.1 of the Engineering Guide printed p.3 of 3 (`:1305-1307`) explains why:
"Job Services – Jobs cannot be scheduled. However, the user can use the Windows scheduler to invoke
the command-line interface to import, export, and run batch reports." In v26 the scheduling lives
outside the product, driven by an operator's scheduler against a command-line interface; the
Reports window itself offers no recurrence control. **So "no scheduled/recurring runs" is not a
parity gap and must not be scored as one**; the parity items this row leaves are the three units
RPT-001b (run output to print preview / printer / file), RPT-001c (time-distribution summary and
averaging) and RPT-001d (the report's Notes field), all owned by the reporting line. RPT-001's
status stays `WIRED_WRITE` and its requirement cell keeps naming what the head lacks; what this
entry corrects is *which* of those the Help requires.

### D-708 — TRK-003: no owner decision exists on this row

The Resource Explorer row's only unclosed item is the witness kind, and it belongs to line 1: its
2026-12-13 unit landed the surface on PR #2427 with a nine-scenario browser witness, and line 3's
re-measurement on this tree counted coordinates and test inventory rather than re-running that
walk. Nothing on the row is ambiguous in Help, so nothing is referred. The row stays
`WIRED_WRITE`; `VERIFIED` requires line 1's walk on this head, which is not this line's to claim.

### D-709 — REF-002: Help is explicit, and the gap is an access *level*, so it moves on line 2

The note under the owner/designation steps, ch.6 printed p.24 of 61
(`engineering-v26/pages.txt:15626-15628`): "Regardless of security privilege settings, users with
Contributor module access (assigned using P6) can not add, delete, or edit WBS elements and they
can not add or delete activities or delete resource assignments." ch.14 printed p.153 of 187
(`:35910-35911`) treats the same plane as a precondition alongside privileges rather than as a
synonym for them: "An Activity Owner who has Contributor module access, the appropriate OBS project
access, and security privileges (assigned in P6) can use P6 to update the activity." Help's answer
is therefore unambiguous: a module access *level* must exist and must override the security profile.
The product has the plane (`MODULE_KEYS`, `user_module_access`, `set_module_access`,
`effective_module_access`, and the `MODULE_ACCESS_DENIED` refusal code) but the grant is a boolean
per module, and the word "contributor" appears nowhere in the security files. **No owner decision is
needed; the row stays MISSING and the implementation is line 2's.**

### D-710 — REF-003: "appropriate OBS" means the creator chooses it at creation

ch.6 printed p.24 of 61 (`:15621`) prints the step "Create the Reflection project, assigning it to
the appropriate OBS." The same page explains what the assignment is for (`:15613-15617`): if an
activity owner "is granted OBS access to the source project, their changes will be incorporated
into the active project without the review opportunity that a Reflection project provides." So the
reflection's OBS is the control that decides who may review, and Help's sentence requires the
creator to *assign* one. **Help answers the shape: creation must offer an OBS selection** — a
persisted, validated node chosen for the reflection, with an unknown or cyclic node refused — and
silent only about which node is appropriate for a given enterprise, which is operator judgment at
runtime and never was an owner decision. The row's `WIRED_WRITE` stands (creation copies the
source's node, so no choice is offered), and implementation is line 2's.

---

### D-711 — ADM-004k: a ceiling the tab cannot reach is bound at the nearest write that can

G57530-01 ch.4 printed p.4 of 7 (chunk 39 of `administration-v26/pages.txt`, whose own
footer is that page) asks the administrator to "Click the ID Lengths tab, then specify the
number of characters each code may have. Valid values are 1-40." and its Note fixes when the
change bites: "your change only applies when you add new codes or edit existing codes".
G57535-02 ch.14 printed p.87 of 187 (chunk 608) lists the six codes, first of them "Project
ID maximum characters: Specify the maximum number of characters for project IDs." The
question this unit had to settle is which CUBI write counts as "adding a project code",
because ch.4 printed p.1 of 7 introduces the dialog as "application-wide parameters and
values that apply to all projects" while CUBI keys the row on (tenant, project): a project
typed into the register has no preferences row of its own yet, so a guard there can only
ever read the default 40 and would be a test that cannot fail. **Help decides the shape, not
the scope:** the field must bound a real write, and the one documented project copy that has
both a stored row and a new project ID is the reflection create - the source's tab exists
before the ID is chosen. So `ScenarioService._check_project_id_ceiling`
(`src/construction_pm/scenario_api.py`) compares the settled ID - typed *or* generated - with
the source's stored maximum before any write, refuses with `PROJECT_ID_TOO_LONG` and the
tab's own `kind`/`limit`/`length` detail, and leaves the platform owner exempt through the
same `for_actor` policy the Administration screen is wired to. The register create stays
outside the field, and that half is recorded here as the open scoping choice rather than
pretending the sixth field is fully applied; topic row 8 keeps PARTIAL on that difference
alone, since its previous reason ("bounds nothing") is now false. **Amended 2026-12-22 by D-720:** the tab now has the application-wide row this
entry's own quoted sentence describes - one more row of the same table under a
reserved project id, with no migration and no second preferences engine - so the
register create is bounded by a ceiling somebody stored, and topic row 8 is MATCH on
that closure.

---

### D-712 — ADM-004k: a ledger reason quoting a deleted test is corrected to MATCH, not re-argued

Topic row 28 ("Define maximum baselines (P6 Professional Only)") stayed PARTIAL because it
said "'Maximum baselines copied with project' has nothing to bound because CUBI implements
no copy-project operation", citing
`tests/test_p6_data_limits_v26.py::test_the_code_tree_and_baseline_copy_fields_are_stored_without_a_write_path`.
That test no longer exists: `1f850eb93` (ADM-004d, PR #2627) renamed it to
`test_an_unset_tab_stores_the_code_tree_fields_without_binding_a_write`, and the same commit
rewrote its docstring to say the opposite of the ledger - that the ceiling "binds the
copy-baselines step of creating a reflection ... instead". So the row's PARTIAL rested on a
citation the tree could not answer. Re-measured on this head, Help's requirement is met: the
field is stored and range-checked against the printed 1-50 (`src/construction_pm/p6_data_limits.py`),
the Copy Baselines read answers the number the dialog is bounded by
(`ScenarioService.copy_baselines` -> `max_copy`), and the create refuses a selection past it
with `BASELINE_COPY_COUNT_LIMIT_REACHED` before anything is written, witnessed by
`tests/test_scenario_service.py` and `tests/test_p6_data_limits_v26.py`. **The answer is that
a stale citation is a defect in the ledger, not a gap in the product**: row 28 moves PARTIAL
-> MATCH, with the substitution - the reflection copy stands in for the project-copy operation
the field is worded for - printed in the tab notice rather than hidden behind a green check.
The page addressing was re-taken from the corpora rather than from the previous row's prose:
the numbers are on ch.14 printed p.45 of 187 (chunk 566), the rule they bound is on printed
p.40 of 187 (chunk 561), and neither page quotes the other, which is why one row must name two
pages and why the administration guide's procedure page (printed p.4 of 7, chunk 39) cannot
carry the claim on its own.

---

### D-713 — ADM-004k: a paraphrase quoted as Help text is corrected in the product, and left in the tests that only measure behaviour

While row 4's address was being re-measured, `src/construction_pm/exception_sites.py` was
found to quote four sentences that appear on no page of either archived guide - "The site
templates must begin with one of the following: https:// http:// ftps:// ftp:// mailto:
telnet://", "Site list paths cannot contain spaces. Use %20 in place of a space.", "Site
list: Displays a sortable list of websites... You can edit a website in this list by double
clicking on it." and "you can add https://* and http://* to this list, which means that all
websites using those protocols are launchable" - and to attribute the tab's two state rules
to the procedure page. Help's own words are "Website paths must begin with any of the
following: https:// http:// ftps:// ftp:// mailto: telnet://", "Website paths cannot contain
spaces. You can include %20 in a path to represent a space." and "Site list: Displays a
sortable list of sites you want to allow users to be able to launch."; the checkbox and
site-list definitions print only on G57535-02 ch. 14 printed p. 62 of 187 (chunk 583), while
the marking step and the rules block print on ch. 12 printed p. 4 of 49 (chunk 458), again on
that field page, and on G57530-01 ch. 4 printed p. 2 of 7 (chunk 37).

**The answer is that the shipped module's Help claims are corrected and its behaviour is
left exactly as it was**: nothing outside `exception_sites.py`'s docstring changed, because
every rule the module implements - the scheme list, %20 for a space, wildcards, a marked
wildcard overriding an unselected match - is what those pages actually print, and
`tests/test_admin_preferences_limit_pages_v26.py::test_the_quoted_site_rules_live_on_the_field_page_not_the_procedure_page`
now pins both the wording and the absence of the wording that was never printed, so an
invented quotation cannot return unnoticed. The same paraphrases are still in the prose of
`tests/test_exception_sites_v26.py`, `tests/test_adm005_exception_sites_v26.py` and
`tests/test_admin_general_options_v26.py`; those units' legs answer the engine rather than the
corpus, so their docstrings are recorded here as a follow-up sweep instead of being edited
inside this unit's diff.

---

### D-714 — ADM-004k: inside a file the pairing checker scans, the `p. N` number is the engineering footer and the administration guide is named by page order

`tests/test_help_quote_pairing.py` (SC-30) runs the committed checker
`docs/workspace/evidence/sc22-citation-pairing-2026-12-13/enumerate-cites3.py` over a fixed
list of 45 files, and the corpus it reads is `docs/reference/help/engineering-v26/pages.txt`
alone: `CITE` matches only `p. N` (or `p. N - p. M`), and the number it takes is looked up in
that one guide. This unit hit both halves of that design. Writing the corrected
administration address beside a quotation in `src/construction_pm/scenario_api.py` made the
checker read `p. 4 of 7` as engineering page 4, where the quoted sentence does not print, and
one parenthetical title serving two addresses made the census's 25th GROUP row, against the 24
that `test_group_demotions_are_unchanged` pins. `tests/test_scenario_service.py` gained a
third blind cite against `test_no_blind_creep_in_the_touched_files`' ceiling of 2 - and the
sentence that produced it carried the stale `p. 6 of 7` address copied out of the very code
comment this unit was re-measuring, so the gate caught a real defect rather than a formatting
one.

**The answer is that SC-30's pinned numbers were not edited.** In the two scanned files each
`p. N` is now the engineering footer the checker can resolve - G57535-02 ch. 12 printed p. 6
of 49 - each quotation sits beside exactly one cite, the quotations use typographic marks
because `QUOTE` accepts a straight double quote as both opener and closer, which is what
`test_a_straight_quotation_next_to_a_string_literal_is_invisible` exists to show, and the
administration address is written as a page order ("the fourth page of G57530-01 ch. 4") so a
number belonging to the other booklet is never handed to it. Re-measured with the pinned
checker over this tree: 24 GROUP rows, the blind rows in `tests/test_scenario_service.py`
back at their ceiling of 2, and the three rewritten addresses reading `AGREE`. Nothing in the
checker, in its 45-file list, or in its tables changed.

The addresses themselves are untouched by this: chunk 39 of the administration guide does
print "Page 4 of 7" and chunk 460 of the engineering guide does print "Page 6 of 49", exactly
as D-711, the ledger rows and `tests/test_admin_preferences_limit_pages_v26.py` record. What
changed is only which guide is quoted with a bare page number inside a scanned file. The rule
this leaves for future units: in those 45 files, put the engineering footer beside the
quotation and name the administration guide without a page number - or add the new rows to
SC-30's pins in the same diff with a measured note, the way SC-33 and SC-36 did.

---

### D-715 — ADM-004l: a tab Help prints in both guides is shipped as a fieldset, and the browser witness measures the container instead of renaming it

The Earned Value surface of the Admin Preferences dialog is a tab in the archived Help.
G57530-01 ch. 4 printed p. 5 of 7 (chunk 40 of `administration-v26/pages.txt`, whose own footer is
that page) carries the step "Click the Earned Value tab", and G57535-02 ch. 14 printed p. 57 of 187
(chunk 578) is the field page whose own heading is "Earned Value tab - Admin Preferences dialog box
(P6 Professional Only)" - the page that prints "The Earned Value tab enables you to specify default
settings for calculating earned value.", "If you choose this option, type a factor in the PF field."
and the baseline-mode sentence "When calculating earned value from a baseline use", each unique to
that chunk. The shipped client offers no `earned-value` button: `renderTabs()`
(`apps/web/src/workspace-administration.ts:5678-5699`) lists preferences, industry, data-limits,
id-lengths, time-periods and fifteen others, and paints the three sections as
`<fieldset data-admin-earned-value-section>` inside the Preferences tab (:6147). The unit walked
that container in a served browser: scenario 01 measured the fieldset's legend and its control count
on the tab that holds it, scenario 04 set both techniques, the PF factor and the calculation mode,
submitted, read the stored row and the repaint after a tab switch, and took the server's own label
for the stored choice - `earned_value_labels.etc_technique` answers "PF =".

**The answer is that the container stays and the divergence is recorded rather than repaired.**
Moving the fieldset behind a new tab button would change which element the administrator clicks and
nothing about the fields, their ranges, the stored row or the labels the route returns, and six
earlier ADM-004 units' evidence quotes this file's Preferences render by line. The divergence is
therefore named where a reader meets it - the harness header, this entry and the matrix row - and
`tests/test_admin_preferences_limit_pages_v26.py::test_the_earned_value_page_is_a_tab_in_help_and_a_fieldset_in_cubi`
pins both halves, so the day an `["earned-value", ...]` button appears the leg goes red instead of
the entry being contradicted unnoticed.

---

### D-716 — ADM-004l: three groups merge over the module defaults and two sections over the stored row, and the witness shows which half a sparse body can damage

`src/construction_pm/http/project_lifecycle_routes.py:8186-8194` builds `id_lengths`, `data_limits`
and `time_periods` as `Class.merged(Class.defaults(), _kept(key, {}))`, while :8202-8214 builds
`summarize_periods` and `earned_value` as `Class.merged(_stored_...(), _kept(key, {}))`. `_kept` itself (:8085-8088) answers `payload[key]` when the body names the key and the stored row's value when it does not, which is why a body that names no group is safe and a body that names one group partially is not. Measured in a browser
on one row rather than inferred from those lines: scenario 02 typed one ceiling (activityId 40 -> 7)
and the five siblings kept 40 because the *client* sends the whole group
(`workspace-administration.ts:1275-1285` sends each ceiling group whole, its own comment citing the merge rule below it), not because the route
preserved them; scenario 04 sent a body naming only `earned_value` and `summarize_periods` came back
byte-equal to the row read before the write, because that section merges over the stored row. A
sparse `id_lengths` body from any other writer would reset the five fields the body never named to
the module defaults.

**The answer is that the asymmetry is kept and recorded as a constraint on every future writer of
those three groups.** No printed page describes a partial save: the procedure is the tab as a whole -
"Click the ID Lengths tab, then specify the number of characters each code may have. Valid values are
1-40." (ch. 4 printed p. 4 of 7, chunk 39; the same step on ch. 12 printed p. 6 of 49, chunk 460) -
and the field page lists six independent maxima (ch. 14 printed p. 87 of 187, chunk 608), so a client
that always sends the group is Help-conformant and the merge base is CUBI's own choice. The rule this
leaves the queue: an API client, an import path or a bulk tool that writes ID Lengths, Data Limits or
Time Periods must read the row first or send the group complete, and the witness's
`storedActivityId`/`siblingsHeld` fields are the evidence a reviewer reads to see that the shipped
client does.

---

### D-717 — ADM-004l: the four time-period ranges print on the calendar dialog's page, not the tab's, and the harness cites the page that actually has them

The Time Periods tab's own page is ch. 14 printed p. 173 of 187 (chunk 694, footer "Page 173 of
187"). It prints the section lead ("Hours per Time Period ... P6 Professional calculates and stores
time unit values in hourly increments"), both states of the mode checkbox and "For each time period
increment, specify the abbreviation you want to use", and it prints no range: the string "Valid
range" does not occur anywhere on that chunk. The four numbers the tab's placeholders show are
printed one page earlier in the chapter's numbering, on ch. 14 printed p. 86 of 187 (chunk 607),
under the heading "Hours per Time Period dialog box" - "Valid range is 1-24.", "Valid range is
1-168.", "Valid range is 1-744.", "Valid range is 1-8784.", each unique to that chunk. p. 86 is not
an Admin Preferences page at all: its first heading is "Header tab - Page Setup dialog box" and the
phrase "Admin Preferences" never appears on it, and it is the calendar-level dialog that the p. 173
text itself sends the administrator to ("...then specify the hours per time period for all defined
calendars (choose Enterprise, Calendars)").

**The answer is that CUBI's binding of those four numbers to the tab is recorded as a divergence and
the two addresses are kept split in the evidence.** CUBI has no calendar-level hours dialog, so the
ranges live on the tab that stores them; the harness header now names p. 86 for the four placeholders
and p. 173 for the checkbox and the abbreviations, and scenario 01 reads the placeholders the browser
paints (1-24, 1-168, 1-744, 1-8784) instead of claiming the tab's own page prints them.
`tests/test_admin_preferences_limit_pages_v26.py::test_the_time_periods_tab_page_prints_the_abbreviations_and_no_range_at_all`
certifies both halves, including that p. 86's first heading belongs to another dialog, so the split
cannot be merged back into a single citation by a later edit.

---

### D-718 — ADM-004l: a bound no printed page gives is enforced in three places that behave differently, and the unit keeps all three

p. 173 of 187 asks for one abbreviation per increment and states no length. CUBI bounds the five
fields at twelve characters in three places: the input attribute `maxlength="12"`
(`apps/web/src/workspace-administration.ts:5988`), the draft's `target.value.slice(0,
ADMIN_TIME_PERIOD_ABBREVIATION_MAX)` on every keystroke (:8338), and `TIME_PERIOD_ABBREVIATION_MAX =
12` in `src/construction_pm/p6_time_periods.py:145`, whose `_abbreviation_value` (`:197`, refusing at `:203-209`) *refuses*
a longer value with `ADMIN_TIME_PERIOD_ABBREVIATION_TOO_LONG`, mapped to HTTP 400 by the
`P6TimePeriodError` clause at `http/project_lifecycle_routes.py:8753-8758`. The witness separates the
layers: thirteen characters typed in the browser stay thirteen in the box while the attribute reads
12, they store as the twelve-character slice, they survive a tab switch and a reload of the row, and
the same thirteen PUT straight to the route come back 400 naming `abbreviation_week` and limit 12,
with the row's revision and stored value unmoved.

**The answer is that the silent client slice stays and the server's refusal is made visible in
evidence instead of being changed into a trim.** Refusing a keystroke would be hostile for a field
Help never bounds, and trimming on the server would make the stored value differ silently from what
a writer sent. What this unit adds is the knowledge that the two layers disagree: an administrator
who types a thirteenth character loses it without a notice, while any non-browser writer is refused.
The asymmetry is recorded here for the units behind this one - ADM-004m's application-wide
preferences row and ADM-004n's Resource Explorer order - so neither mistakes the client's slice for
the guard itself.

---

### D-719 — ADM-004l: a witness that re-lists the refusals it already claimed certifies a green walk as red, so the judged field belongs to the attributor

The Admin Preferences walk asserts four refusals on purpose: scenario 03 sends a thirteen-character
abbreviation straight to the route and expects 400 `ADMIN_TIME_PERIOD_ABBREVIATION_TOO_LONG`, scenario 05
expects 400 for a 41-character ceiling and a 99-hour day, and scenario 06 expects 409
`ADMIN_PREFERENCES_REVISION_CONFLICT` from a stale write. Every one of them lands in the harness's
network capture, so the artifact would read as four unexplained API failures unless the harness explains
them, which is what `attributeWitnessNoise` is for (`apps/web/e2e/witness-boot.mjs:140-185`): it publishes
the untouched capture as `rawApiFailures`, the pairing as `claimedApiFailures`, and leaves the field the
gate judges holding only `unclaimedApiFailures`.

The first version of this harness did all of that and then overwrote the result with
`report.apiFailures = apiFailures;`, restoring the four entries to the judged field. CI run
`51041848887`, dispatched on `91e69027d`, is the measurement: the browser leg printed 6/6 scenarios with
`gitHead == testedCodeSha`, and the step "Gate the artifact on the tested commit" still answered
`FILE admin-preferences-three-tabs-v26/witness.json verdict=RED ... problems=[apiFailures=4]` and
`VERDICT refused red=1 of 1 reports (fixtures_skipped=0)`. A walk that proved the product was reported as
though the product had failed four times, and the instrument that refused it was right - an unexplained
4xx in the judged field is exactly what that gate exists to catch.

**The answer is that the harness fixes itself and the gate is left alone.** `ci-witness-verdict.mjs` is
not weakened: its rule is that the named field must be empty, and the honest way to satisfy it is to stop
contradicting the attribution the same artifact reports three fields later. The harness now never touches
the judged field after the call, refuses its own run when `unclaimed` or `unusedClaims` is non-zero, and
refuses it when the judged field did not actually shrink. The rule is pinned outside the browser by
`tests/test_admin_preferences_limit_pages_v26.py::test_the_harness_leaves_the_judged_noise_field_to_the_attributor`,
which carries its own negative control: the leg replants the historic assignment into a copy of the
harness and requires the check to call that damage, so a future edit that quietly re-lists claimed noise
turns the leg red instead of turning a green CI witness red three hours later.

For every other line this is the general shape to copy: a harness that *expects* an HTTP refusal may
claim it only through `attributeWitnessNoise`, the claim must name the scenario, the path and the status,
and the judged field must be left to the attributor - a claimed refusal that survives into the judged
array is indistinguishable, from CI's side, from a product that broke.

---

### D-720 — ADM-004m: the application-wide row is one more row of the same table, under a reserved key, so the printed tier costs no second engine

G57530-01 §4 printed p. 1 of 7 (chunk 36 of `docs/reference/help/administration-v26/pages.txt`, whose
own footer is that page) and G57535-02 ch. 12 printed p. 3 of 49 (chunk 457 of
`docs/reference/help/engineering-v26/pages.txt`) print the same sentences: "Your organization can
define a series of application-wide parameters and values that apply to all projects." … "While all
users can view these settings, a user must have special security privileges to edit them." …
"Application administrators use the Admin Preferences dialog box to establish default settings. You
can use this dialog box to check the defaults that have been defined." Measured for this unit, the
lead sentence is not by itself an address: it prints on the Admin Preferences page *and* on the Admin
Categories page of each guide, and only the sentence naming the dialog splits the two —
`tests/test_admin_preferences_limit_pages_v26.py::test_the_admin_preferences_lead_page_needs_its_second_sentence_to_be_an_address`
and
`::test_the_page_that_borrows_the_lead_differs_by_one_letter_and_one_privilege` measure that, with the
Help's own doubled "the have Add/Edit/Delete Categories" quoted as printed so the copy is visibly taken
from the corpus rather than retyped.

D-711 left one half of topic row 8 open on exactly this sentence: the tab is application-wide in the
Help and per-project in CUBI, so a project that does not exist yet had no tab to read and the register
create could only ever see the shipped 40. **Help decides the shape, and this unit gives the shape a
home.** Three ways to carry a tenant-wide row were available and two were refused on principle. A second
table would be a second preferences engine — its own twenty-four columns, its own `revision` lock, its
own audit action, a migration step, and five tab policies suddenly choosing between two stores, which is
the duplicate implementation this platform forbids. A tier column on the existing table would push the
tiering into every read and every guard, including the guards the tabs already own and have tests for.
The chosen form is smaller than both: `project_administration_preferences` is keyed on
`(tenant_id, project_id)` with no foreign key to the projects table, so a reserved project id is a legal
key in SQLite and Postgres alike. The application-wide row is therefore *one more row of the same table*,
under `APPLICATION_SCOPE_PROJECT_ID = "__application__"` (`src/construction_pm/administration_scope.py`)
— same columns, same optimistic lock, same audit action, no migration, and no call site that has to ask
which store to open. A session cannot reach the key *as* a project either: the
administration preamble opens the path's project before it dispatches
(`src/construction_pm/http/project_lifecycle_routes.py:7700-7707`), so a reserved
id typed there is answered by the register's own
`PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED` 403 rather than by a guard this unit adds, and
`test_the_reserved_key_is_not_a_project_the_register_can_open` in
`tests/test_admin_application_preferences_v26.py` measures that refusal on both verbs
for an owner and for a viewer while the untouched row stays readable through the
project the session really has. The row itself is reached through
`/api/projects/<project>/administration/application-preferences`: the path's project
authorizes the call, the reserved key owns the row, and the tenant is compared
explicitly on both verbs.

The second decision was what "no row" means, because D-711's blocker was a content question: a project
whose stored values *equal* the shipped defaults is not the same case as a project that never saved, and
the printed order — own row, else application row, else defaults — turns on the distinction. Presence is
carried on the record itself (`AdministrationPreferences.row_present`), set by both stores on the read
that found a row, and read through `getattr(own, "row_present", False)` so a hand-built record keeps
answering exactly as it did before this module existed. Content never decides: a row the administrator
saved at the shipped values wins over the application-wide row, which is what
`tests/test_admin_application_preferences_v26.py::test_a_row_saved_at_the_shipped_values_is_not_an_unset_tab`
pins. Two of this unit's eight mutation controls delete the presence test - P1 in the resolver, P8 in
the SQLite read - and between them redden that leg, the inheritance leg
`::test_a_project_without_a_row_follows_the_application_row_then_its_own`, and the one-rule leg
`::test_one_resolution_rule_answers_the_service_and_the_five_tabs`.

Two consequences were found by the tests rather than designed, and both are booked as findings. The
inherited row is not the lock: `write_preferences` compares `expected_revision` against the
*(tenant, project)* row, so a dialog that shows the application row's revision 3 and sends it back as the
project's is answered 409 on its first save. `preferences()` therefore returns the answering record and
the tier separately, and the DTO reports the project's own revision — 0 when the project has no row —
while the values come from the application row; P5 (use the inherited revision as the lock) reddens the
leg that pins it. And a refusal has to keep the code the tab gave it: wrapping a tab guard's
`P6IdLengthError` and siblings in a generic message produced `UNKNOWN_ADMIN_ID_LENGTH_FIELD:bogus`, a
code no page and no client knows, so `_section` lets the original error through and `_tab_refusal` renders
code plus detail; P6 (re-wrap it) reddens the two legs that compare the application row's refusals with the
tab's own.

What this unit does not claim: the Administration window still has no control for the
application-wide row, no served-browser witness of one, and no use of the tier the DTO
now reports - the client's `AdminPreferences` type in
`apps/web/src/workspace-administration.ts` has no `scope` field, so the dialog cannot
yet say which row answered. One half of what D-711 left in the air is closed on the
client's behalf by accident of design rather than by a client change: the DTO carries
the *project's* revision (0 on the inheritance path) and the dialog already submits
`state.preferences.revision` (`apps/web/src/workspace-administration.ts:9014-9019`),
so a first save on an inherited tab creates the project's row instead of meeting a
409; the leg that pins that is
`test_a_project_without_a_row_follows_the_application_row_then_its_own`, and P5 (send
the inherited revision as the lock) reddens it. The dialog's own application-wide
control, its use of `scope`, and the browser witness of both stay with ADM-004n, which has
since landed them - D-721 for the window half, D-722 for the three shapes the served walk
found behind a green fake-host suite; the register create, which is the half D-711 left open,
is closed here. Topic row 8 moves
PARTIAL -> MATCH on that closure, and the ledger census against this head reads
PARTIAL 91, MATCH 56, GAP 44, DOCUMENTED_DIVERGENCE 1, of 192 scored rows.


---

### D-721 — ADM-004n: the organization's row is a second row of one dialog, so the window gives it a
second marker and a second field prefix rather than a second form

G57535-02 ch. 12 printed p. 3 of 49 (chunk 457 of
`docs/reference/help/engineering-v26/pages.txt`, the same sentences reprinted as G57530-01 §4
printed p. 1 of 7, chunk 36 of `docs/reference/help/administration-v26/pages.txt`) names one
dialog and two tiers: "Your organization can define a series of application-wide parameters and
values that apply to all projects", "While all users can view these settings, a user must have
special security privileges to edit them", and "Application administrators use the Admin
Preferences dialog box to establish default settings. You can use this dialog box to check the
defaults that have been defined." Printed p. 5 of 49 carries three of the tab's settings by name — the
code separator, the starting day of week, and the default activity duration with its note that a change
reaches only activities added afterwards — and the organization's tab reaches the row with eight settings
painted as nine inputs, the duration painting a number and its unit. Neither guide describes a second dialog, so the client's task was to reach the second
row from inside the first window without ever letting the two rows be mistaken for one form.

The decision is one renderer wearing two identities.
`generalFieldsHtml(draft, disabled, prefix)` paints the eight settings — nine inputs — for both tabs, `""` on
the project's, `"app-"` on the organization's — and the organization's form carries
`data-admin-application-preferences-form`. The submit dispatch runs on `form.matches`, so a
shared marker would route the organization's Save through `savePreferences` and write the
project's row from the organization's tab, silently and with a 200.
`test_the_dialog_dispatches_its_two_preferences_forms_by_two_distinct_markers` pins that
dispatch in source rather than in painted HTML, because the fake host answers `matches` from the
selector the leg hands it instead of from the markup. Two plants measure the claim on the tree this row
is booked, once at the head the first walk served (`plants_run26.log`) and once at the head this
booking books (`plants_final.log`, both in the evidence bundle): the application form borrowing the project marker reddens two of the
five legs that compare the two forms — the paint leg and the viewer leg — and dropping the `app-` prefix
reddens the one of two that drafts by name.

The row is drafted separately (`applicationDraft`), read separately
(`loadApplicationPreferences`), written separately (`saveApplicationPreferences`,
apps/web/src/workspace-administration.ts:1399) and guarded separately: the organization's Save
sends the application row's own `expected_revision`, and after it re-reads the project row so
the resolver's answer — own row, else application row, else shipped defaults — stays the truth
on screen instead of the number the write just made stale. `each form drafts its own row, so a
keystroke cannot cross between them` and `saving the organization tab writes that row and never
the project row` are the legs that sentence rests on, and P3 and P6 redden them.

Which tier answered stays the server's statement, never the client's guess. `parsePreferences`
accepts `project`, `application` and `defaults`, reads an absent key as `project` so a runtime
predating the tier still opens the dialog, and throws on a fourth value; the painted banner
repeats the tier the route named. The served walk reads the same field off the screen: an
unwritten organization answers `defaults` at revision 0, the row after one dialog Save answers
`application` at revision 1 authored by `preview-admin`, and a project that never saved shows
`Revision 0` beside numbers that came from the organization.

---

### D-722 — ADM-004n: 207 fake-host legs certified three shapes the served browser refused, so the
walk is part of the unit rather than its afterword

The client contract was green before a browser opened, and the first served walk was red in six
places. Three of them were product defects no leg in
`apps/web/src/workspace-administration.test.ts` could express, and the reason each was invisible
is the part worth keeping.

1. *A payload a fake transport cannot reject.* `preferencesBody` is shared by both rows, and a
   parsed record always holds a string in `viewCurrency` — an absent §6 column reads as `""` —
   so the builder named `view_currency` on the organization's write, which
   `REFUSED_APPLICATION_FIELDS` (src/construction_pm/administration_api.py:168, applied at :191)
   refuses by name: the currency dictionary is keyed on (tenant, project), so an application-wide
   row has no list a selection could belong to. The stub transport echoes whatever body it is
   handed, so every payload leg passed. Measured with `view_currency_probe.py`, kept in the evidence
   bundle this row names: 400 `ADMIN_APPLICATION_VIEW_CURRENCY_UNSUPPORTED` with the key, 200 without it, and the
   project route accepting the identical body. `saveApplicationPreferences` now deletes the key (:1418)
   and `the organization's Save drops the one key its row cannot carry` reads the payload instead
   of the reply; P7 removes the delete and reddens exactly that leg.
2. *A rebuild that spends the tab twice.* A preferences write queues two independent background
   reads — `loadActiveActivityDurationDefault` (apps/web/src/main.ts:8702) and
   `loadActiveOnlineHelpPreference` (:8695) — because `onPreferencesSaved` nulls the caches they
   would otherwise answer from, and each repaints the workspace through
   `renderAppPreservingDrafts` (:2535), which rebuilds the window node (`workspace-view.ts:5763`)
   and main.ts consumes `pendingAdminTab` (:8268). The hand-off happened once, so the first repaint
   reopened the dialog on the administrator's tab and the second dropped them to Preferences with
   their own confirmation line gone with it. `0cfa6696b` records the bodies painted after one Save as
   `["application-preferences", "preferences"]`, which is the walk transcript behind that commit rather than a
   transcript this bundle carries. No fake-host leg renders the dialog twice, so no
   leg could see it. The answer this branch carries is main's rather than a second one of this
   unit's own: HS-009 found the same shape on the Industry tab and landed a carrier in #2748 while
   this unit was in review, and because `preserveAdminTabAcrossRender` (:2558) re-answers the
   question on every repaint instead of spending a one-shot hand-off, this unit's duplicate read
   was deleted in favour of it (`96241255d`). What is still ADM-004n's at that seam is what makes
   the carrier able to answer for this tab at all — `ADMIN_TAB_KEYS` (:875) learning
   `application-preferences`, without which the carrier refuses it — and the window node's mirror
   (`workspace-administration.ts:7471`), which stays because a served sampler can read a DOM fact
   and cannot read a module's memory. The census leg (`the repaint that rebuilds the window
   recaptures the tab it is about to lose`) therefore pins the seam instead of an implementation:
   every repaint must ask the carrier before it renders, the carrier must stay gated on the key
   set, and the mirror must stay ahead of the loading branch. `plants_final.log` measures that on
   the head this booking books: P1 deletes the key and reddens the tab census
   (`every tab the dialog paints is one the shell can carry across a rebuild`), P8 deletes the ask
   and P9 the mirror, and each of the two on its own reddens the seam census — and P8's reddening is
   the check that the seam is measured rather than assumed, because deleting the ask leaves this
   unit's own code untouched.
3. *A banner speaking as the wrong party.* The organization's tab reused `scopeNotice`, which
   answers the question a project asks — is this mine or the organization's — so the tab that had
   just been written introduced itself as "This project has no Admin Preferences row of its own".
   `applicationScopeNotice` (apps/web/src/workspace-administration.ts:6448) speaks as the
   organization instead: the `application` tier claims its own row, the `defaults` tier says saving
   the tab creates it, and a read from a runtime that names no tier is reported as untyped rather
   than unwritten, because an absent tier proves nothing about the row. `the organization's banner
   names the tier its own row answered` pins those three plus the Persian mirror; P4 points the
   call site back at `scopeNotice` and reddens it.

The instrument lesson is booked with the defects, and it has three parts. A sampler that polls the
painted tab cannot see a mount that begins and ends between two samples, which is what `witness_run17.log` —
kept in this bundle — recorded as `the save remounted the window without the observer seeing a single mount`;
the harness now observes added nodes with a
MutationObserver and marks `host:` and `body:` paints separately, which is also what showed the tab
is only knowable on the window node during the loading gap. That observer then lied by omission: its
mark list collapses consecutive identical values, so a save that remounted the window twice was
indistinguishable from one that never remounted it. The tally `paintedPaints` is what separates them
— this walk tallied 6 tab-carrying paints and collapsed them into 3 marks — and the leg asserts the tally against the length of the sequence it collapses. The
third lesson is the sampler's own timing: run 25 reddened scenario 02 at the read taken straight after
a save (`app=false project=false`, five samples after the settle loop had confirmed the form), because
the second of the two background reads above can resolve after that quiet, when the window is in its
loading branch (`workspace-administration.ts:7472`) and no `[data-admin-body]` exists.
Post-interaction reads now wait for *either* form before taking the same `paintedState`, and a read
that had to wait is counted in the report as `paintGapReads` rather than slept over: the transcripts
say which runs needed it — `run 26`, `run 27`, `run 29`, `run 31` each printed a gap read, the booked walk printed 0 — so
the tolerance is measured rather than assumed. Ordering is a
measurement too: arriving on the organization's tab
reads its row (workspace-administration.ts:7548, :5246), so a conflict scenario that writes out of
band *before* opening the tab produces a clean save instead of a 409 — run 20 found that by
asserting the wrong thing and passing for the wrong reason (`witness_run20.log`, kept in this unit's evidence bundle). Scenario 05 opens the tab, asserts the
painted guard equals the revision the out-of-band write is about to spend, and only then moves the
row under it.


### D-723 - ADM-004o: five red dispatches - two product defects the walk found, and three claims it made about state it had never produced

The unit's own tests were green before a browser opened, and the served walk went red five times.
Twice the product was wrong and the walk was right, and both fixes ship here: `syncUserPreferencePanels`
was reachable only at dialog open, so run 51686401799 timed out on server fields the dialog believed it
had opened, and an accepted OK left the dialog standing behind the render that reopened it, which run
51689913644 recorded on five scenarios at once. The other three reds are one shape: the harness asserted
a fact about the tree instead of reading it off the tree, and the tree disagreed.

1. *A payload count remembered rather than derived.* Scenario 03 compared the form's submitted
   names against a number typed into the file and then called `assert.deepEqual` on its own
   two-argument `assert`, so the leg threw a TypeError and run 51697010928 booked the crash
   against the product. The walk now derives the list from the product's own declaration
   (`USER_PREFERENCE_FIELD_NAMES`, workspace-user-preferences.ts:194-206) and calls its own
   predicate, and `apps/web/e2e/harness-selectors.test.mjs` forbids both shapes statically.
2. *A wire census stated as an emptiness nobody had measured.* The header promised that
   scenarios 01-04 issue no request. An accepted personal-preference OK does issue one: the
   route stores the register and does not return, falling through to the layout patch the same
   dialog owns (`onUserPreferences` at workspace-desktop-shell.ts:4573, `onLayoutOptions` at
   :4762), the dialog carries the Time Units tab, a submitted `formats.*` key marks the
   presentation changed (workspace-dialogs.ts:4840-4842), and the save appends a layout
   revision and posts `/p6/layouts/project/activity` (main.ts:5060-5083). That is the
   pre-existing presentation contract, and it predates this unit's route: the same
   fall-through is on the merge base 8338edb7d, where the only preference submit branch was
   the password one. It is not a preference write - the two routes in `PREF_PATHS` stay
   untouched and the register's vocabulary appears in no body, those publishes included. The
   walk therefore claims the shape that is both true and breakable: one publish per accepted
   press, none per refusal, counted in the artifact as `layoutPublishes` against
   `acceptedPresses`, with the whole write census named rather than promised empty. Run 51702908198
   falsified the classifier in the same breath: its filter tested the URL for `activit`, and the
   publish path contains it, so a walk that had created exactly one row failed with "the guide
   created 6 times" over five `/p6/layouts/project/activity` publishes and one real
   `/p6/activities` create. Writes are now classified by whole path, and
   `apps/web/e2e/harness-selectors.test.mjs` forbids the substring filter back.
3. *A tab reached for instead of a window opened.* Run 51710082632 cleared the create and then
   died on `click target not found: [data-window-tab="resources"]` - the first time that line
   had ever executed. A window strip paints one tab per window the persisted set already holds
   (workspace-desktop-shell.ts:2502) and paints nothing at all while the workspace is tiled
   (:2495), so `[data-window-tab="resources"]` is a claim about state rather than a control.
   `openResourcesWindow` performs the act instead: the rail tab when it is painted, the
   Organization > Resources menu row when it is not, then the shell's own active-window marker
   (.cp-workspace dataset.activeMenu) - the route `edit-find-v26.mjs:166` already uses. Opening
   a window is client-side (main.ts:3374 stores and repaints and stops), so the write census is
   unaffected.

What the witness does establish, on run 51713107562 (capturedAt 2026-12-25T02:58:14.913Z, gitHead == testedCodeSha == d192c9710,
6 scenarios / 6 pass / 0 fail, 0 exceptions / consoleErrors / apiFailures): the E-mail tab paints
Help's three groups with their protocol, port and security rules; a mail credential is absent
three ways and non-vacuously, by planting the input the product does not ship and showing the same
instrument sees it while the write is refused; the Assistance boxes decide which form a new row
opens and the guided Finish creates exactly one activity through exactly one write; and the
Application tab's three controls decide the next three boots. Register rows 113 (GAP to PARTIAL),
114 and 116 (GAP to MATCH) move on that artifact, and the harness's own row is booked from it.

Two things this unit deliberately does NOT decide. First, whether a personal preference press
should be able to move a shared project presentation at all: the fall-through is real,
pre-existing, and now measured rather than asserted away, but changing it touches the layout
contract other lines book against, so it is named as a residual and left standing. Second, row
113's ceiling: Help's steps 4 and 8 ask for a Password button, and the platform has no mail
transport to give it a job - the server's own consent recorder says so (
administration_persistence.py:3406-3415, "CUBI ships no mail transport (row 113 ... is the
blocker)") - so the row stays PARTIAL for want of a delivery, not for want of a field.
Landed 2026-12-25T08:09:04Z as PR #2817, squash `26cb0e4b449cca89cde1defd3ff8f9a2c8587ad2`, base
`6ab00fa31215c8bd46d3a6fbb1a9e368d415bcdc`, branch `enterprise/adm-004o-user-prefs-email-wizard-startup`. The
head the four tracked legs graded is `3f2b08212bf12730a9fc2e273f47b8d671cec4b5` - eleven merges of main measured on the first-parent chain, runs
51749412939 (Client Typecheck), 51749412876 (ConstructionPM CI, `test (3.11)`/`(3.12)`/`(3.13)`), 51749412816
(ConstructionPM Web CI, `web`) and 51749412825 (Line 5 keyboard matrix reproducibility, `repro`), 10 completed
checks SUCCESS and 0 failed, the eleventh rollup entry being the Vercel StatusContext external that has never
gated a landing on this repository.

Main's next move (`6ab00fa31`, CB-68f #2833) arrived after that head was pushed and is carried by the squash
rather than merged into the branch, and the choice is measured rather than assumed: from the merge-base
`a377b993a` main changed 2 paths (`apps/web/e2e/global-change-v26.mjs`, `apps/web/src/workspace-global-changes.test.ts`)
against this unit's 120, the two lists have an empty intersection, main's delta contains no `.py` path at all, and
`global-change-v26.mjs` carries 18 `await scenario(` before and after - so no scenario pin this unit booked
re-reads. The landing is then proved from the tree objects, not from the merge message
(`prove_landing.py`, selftested over two planted falsifications first): `git merge-tree --write-tree origin/main HEAD`
taken before the merge predicted `17afb244ec6fc6d8773884a50211f5d93fd2d576`, and main's tree after the squash is
that same hash, with all 120 branch blobs and both of main's blobs surviving byte-identical. That equality is what
licenses quoting the witnessed walk's figures (`gitHead == testedCodeSha == d192c9710`, run 51713107562, plus the
confirmations on `8d89b2b63` and `798dc517b`) as the figures of the shipped tree: `prove_walked_surface.py` reports
all 7 paths the browser drove byte-identical from `798dc517b` to `3f2b08212`, with its negative control on
`src/construction_pm/mcp_server.py` firing over the same range.

### D-724 — ADM-005: the ledger's CI-witness residual discharges on run 51871587624 (a leg taken on the merged head, then a third movement measured out of the read set)

The residual existed because ADM-005c (#2764) changed the product without a browser witness on a
served head: the notebook's editable row body gained `data-website-field`
(`apps/web/src/workspace-activity-details.ts:1007`) while the row's standing witness (run
51040820389 on `cc22f619d`, 2026-12-22) predates that landing. A fresh dispatch of line 5's
`project-website-v26.mjs` on the main tip `26cb0e4b4` - which contains ADM-005b, ADM-005c, CB-68f
and ADM-004o - reads GREEN: 6 scenarios, 6 pass / 0 fail, `gitHead == testedCodeSha ==
26cb0e4b4`, captured 2026-12-25T08:46:47Z, judged locally by `ci-witness-verdict.mjs` with
`--expect=26cb0e4b449cca89cde1defd3ff8f9a2c8587ad2`. The register's project-website row re-books
from that artifact through `scenario-register-row-sync.mjs` (`VERIFIED 6+0-6` unchanged, the
`cc22f619d` witness moving into the note's single `Previously:` level), and the artifact is
tracked first as `docs/workspace/evidence/project-website-v26-ci-51757465925`; when main moved twice during this unit's review the booking moved to a second leg on the merged head, so the pack this branch ships is `docs/workspace/evidence/project-website-v26-ci-51871587624` and the `26cb0e4b4` leg lives on in the row's note. What the re-walk proves
is that the current head still paints every surface the row was verified from - the publisher
dialog, publish, edit, scheme Save As/Delete while Default survives, delete of only that site -
so no product drift sits between the row's verification and the shipped tree. It does not reach
the edit-mode right click the ADM-005c attribute enables (the harness is line 5's corpus and is
untouched here); that surface's guard is the convention test
`workspace-website-launch.test.ts:612` plus the rendered-row assertion
`workspace-activity-details.test.ts`, both landed with #2764. The certificate was re-earned, not carried.
While this unit sat in review main moved twice: #2841 landed `src/construction_pm/mcp_server.py`, and
CB-69/#2843 landed 11 paths under `apps/web/src/` plus `apps/web/styles.css` and
`apps/web/public/styles.css`. The first was measurable out of the read set - the composition takes the
MCP transport only inside `if mcp_gateway is not None and identity_service is not None and oauth_service
is not None:` (`http/production_composition.py:2276-2278`), those parameters default to `None`
(`:1763-1768`), `preview/runtime.py` names none of them (`:3151`, over the boot command at
`preview-e2e.mjs:4977-4990`), and a `-X importtime` boot of that command logged 715 module imports -
`production_composition` and `project_website_routes` among them, zero mcp-named - so a carry across
#2841 was licensable and was booked as one. The second was not: line 5's witness job *compiles the
bundle the preview serves* (its step is named "Build the bundle the preview serves", and
`witness-boot.mjs:4` records that the workflow builds it before the harness runs), and this walk
navigates into that app (`project-website-v26.mjs:242` goes to
`/preview/login?next=%2Fapp%3Fview%3Dlive`), so #2843 sits inside the very surface the row's frames
show. Rather than argue a blanket zone down, the unit merged `82dd1d3c0` into its branch and dispatched
again: run **51871587624** on `e1c1cac1e499051ba122e458972b64fb0d4558a2` reports `status=passed`, 6
scenarios, 6 pass / 0 fail, `gitHead == testedCodeSha == e1c1cac1e`, captured 2026-12-26T00:36:09.963Z,
with `exceptions`, `consoleErrors` and `apiFailures` empty, and judges `VERDICT ok artifacts=1 red=0`.
The re-book (`scenario-register-row-sync.mjs --head=e1c1cac1e… --run=51871587624
--only=project-website-v26 --apply`) prints `APPLIED 1 rows` and then `(no byte change)`; the row keeps
`VERIFIED 6+0-6`, batch/isolated `6/6`, `root_cause verified-ci-witness`, with the `26cb0e4b4` leg in its
single `Previously:` level and the `cc22f619d` leg collapsed into `(older notes: the history of this
file)`. The fresh leg is not a re-stamp of the old one: four of its five frames are byte-identical to
the first leg's, but `04-scheme-lifecycle.png` is not (279,220 -> 279,233 bytes, first differing byte at
offset 212,569) - the drift a carry argument would have papered over - and scenario 04 still passes
because it asserts the scheme register (`created: witness-scheme`, `remaining: ["default"]`) rather than
pixels. Across `26cb0e4b4..e1c1cac1e` the harness and both modules it imports stay blob-identical
(`project-website-v26.mjs` `00724dec3`, `preview-e2e.mjs` `b4e17e2ee`, `witness-boot.mjs` `5de3d3f57`),
so what moved under this certificate is the product, and the leg was taken on the head that carries it.
Main moved a third time before this branch could land - HS-027 squashed to
`d40175af2339243c68d0bbfb4baf246ff0bbc40d` (#2844), merged in here as `09a45a352` - and that movement is
measurable *out* of the read set, which is the whole distinction the second leg was drawn to make:
across `82dd1d3c0..d40175af2` `apps/web/src/` moved zero paths and `src/construction_pm/` moved zero,
and #2844's only paths under `apps/web/` are another row's harness
(`apps/web/e2e/dialog-open-state-v26.mjs`) and its selector test. The bundle the witness job compiles,
the preview runtime that serves it, and the three modules this walk imports (`project-website-v26.mjs`
`00724dec3`, `preview-e2e.mjs` `b4e17e2ee`, `witness-boot.mjs` `5de3d3f57`) are blob-identical between
the tested head and the merge that lands, so the certificate carries to the landing parent on
measurement rather than on preference. Both pins regenerate on that tree: `14 claims, 0 rows refusing`
with `0 cited runs absent from the map` and HS-027's run 51866903388 entered beside this row's
51871587624, and the census stays GREEN at `register=140 rows, line-5 verified=32 partial=1
zero-scenario=0` (32 because row 36 left PARTIAL in #2844, not here) with
`CONTROL PASS: all 8 planted falsifications were refused`. ADM-005's remaining residual is the privilege-granularity
item booked as the matrix row's own item (3): the write gate checks
`Permission.PROJECT_WRITE` while its docstring names the WBS/EPS record privileges
(`src/construction_pm/administration_application.py:611-625`, `_require_notebook_writer`). Under
this register's rule 1 that is not an owner question; it stands as the next ADM-005 unit, decided
from Help. The row's status is unchanged - WIRED_WRITE stands.

---

### D-725 — HS-027: row 36's red was the walk's own premise, not a shell removal

The row booked `PARTIAL 0+1-1` on `1: ASSERTION_FAILED: dialog.resource-codes: no element bound to the
command`, and HS-025's acceptance called it "the binding's removal is a workspace-shell finding to
explain". Measured against the tree, nothing was removed. Seven of the harness's eight ids are bound by a
`command: "…"` row inside `apps/web/src/workspace-desktop-shell.ts`, which the menubar paints whether or
not a menu is open; `dialog.resource-codes` has no menu row at all — its only binding is the Dictionaries
toolbar's Resource Codes row (`workspace-toolbar-registry.ts:495`, whose `run("dialog.resource-codes")`
target `workspace-toolbar-view.ts:88` paints as the button's `data-desktop-command`) — and Help v26 prints
of that toolbar "By default, this toolbar is not displayed" (`engineering-v26/pages.txt:4300`, the section
opening at :4296), which CB-62b shipped as `defaultVisible: false` on the family
(`workspace-toolbar-registry.ts:68`). On a first-run workspace no element could answer that click; because
the harness seals on its first refusal, the row's one recorded scenario was all the evidence the register
ever received from ten scenarios, and the row's own summary instrument
(`dialog-open-state-v26-evidence-summary.mjs:40`) requires an artifact of exactly ten, so the row could not
even be summarised. Help names the operator step that binds the command — "choose View, then point to
Toolbars … Select the toolbar you want to show or hide" (`pages.txt:2341-2345`) — a surface the register
already holds VERIFIED 51+0-51 on row 72 (`toolbar-rails-v26`, run 51523460080). So the repair belongs to
the harness, per rule 1: the `WINDOWS` entry declares `toolbar: "dictionaries"`, `showToolbar` ticks that
family's flyout row and reads back the painted rail button before the window opens, and scenario 1 records
whether the toolbar started hidden. `harness-selectors.test.mjs` gains the class guard — a clicked id is
either menu-bound or declares a family that really is hidden by default, really paints a row running that
command, and really is displayed by the walk — with four controls, the first being the exact shape that
booked this row red. CI says the same thing twice: run 51864793049 on the pre-merge head `2d3229aab` and
run 51866903388 on the merged head `42d4fa062` each report 10 scenarios, 10 pass / 0 fail, and the booked
artifact's census entry for the family reads
`shown={"family":"dictionaries","tickedBefore":false,"railButtons":139,"button":"dict.resource-codes"}`
with `toolbarsShown=["resource-codes=dictionaries:was-hidden"]` — the rail started hidden, the tick
displayed it, and the element that answered the click is that row's own target, not a menu item. The
re-book from CI run 51866903388 on `42d4fa062` books the row `VERIFIED 10+0-10` with batch and isolated
`10/10`; the cause moves from `PRODUCT:` to `test-side:harness-premise` with the CB-37 prose kept intact,
the census pins the row at `"10"` so a future walk that loses a leg reddens the ledger instead of
re-booking smaller, and the superseded red stays named in the note's single `Previously:` level. What this
does not claim: the unit changes *when* the command is bound, not what the window answers, so the
code-dictionary assertions the row certifies are still the ones CB-37 wrote.

### D-727 — PUB-001b: the Graphics tab is a step of the printed procedure, so the publisher stops
disclosing it as a gap

(Renumbered from D-726 when D-728 was booked: ADM-005d claimed that id on `ed41d42c1`, which reached main
before PR #2848's squash `b68d3eb0d` did, and one decision id has to name one section. The matrix cell, its
§2.1 row and the PUB-001b evidence pack move with it; ADM-005d keeps D-726 because it landed first.)

Two printed pages carry this unit, and they are the two halves of one requirement. The chapter 10
procedure, printed p. 3 of 5 (`engineering-v26/pages.txt:22839-22840`), step 9: "Click the Graphics tab and
specify which activity or tracking layouts to include as graphical reports in the Web site." — the heading
that page opens with reads "Publish activity and tracking layouts on a Project Website", which is the
chapter's own name for the step. The dialog reference, printed p. 85 of 187 (`:32410-32414`), section
"Graphics tab - Publish Project Web Site dialog box": "Include in project web site: Mark to include the
activity and tracking layouts on the project Web site." then "Activity Layouts: Specify the activity layouts
you want to include on the project Web site." and "Tracking Layouts: Specify the tracking layouts you want to
include on the project Web site." Two lists under one checkbox is why the panel paints two groups behind a
single tick rather than one layout picker. The same printed page carries the operator's path to those lists
(`:22860-22867`, section "Publish activity and tracking layouts on a Project Website"): "Mark the Include in
Project Web Site checkbox to include activity and/or tracking layouts in the project Web site." then "In the
Activity Layouts section, click the Assign button, select the activity layouts you want to include in the Web
site, then click the Select button." and its tracking twin, closing with "The layouts are added to the project
Web site's HTML folder." — a second page saying the layouts become files in the published site, which is what
`graphics/index.html` plus one page per layout implements, and what a separate viewer would not be.

D-706 booked PUB-001's three residuals and left the window itself announcing the first one: the divergence
note read "Help's Graphics and Reports tabs (layout/report snapshots on the site) and per-element scheme editing
are not built" (`workspace-project-website.ts:285` at `0d76b4858`). The Graphics half is built now; the note reads
"The Graphics tab publishes the assigned activity and tracking layouts as report pages; Help's Reports tab and
per-element scheme editing are not built" (`:312`), and harness scenario 01
asserts both halves of that change — that the old claim is gone, and that the group the note stopped promising
is really there, legend "Graphics", switched off, its boxes present but disabled.

Rule 1, answered from Help rather than returned to the owner. Which layouts may be named is not an owner
question: the two families are enumerated from the stores the product already ships —
`TrackingLayoutStore.list_visible` for tracking, the injected P6 activity-layout repository for activity —
under the caller's own visibility, so there is no new SQL surface and no invented layout registry
(`project_website.py`, `assignable_layouts`/`graphics_options`). The dialog then offers exactly what that read
answered, which makes an id the read did not offer a real refusal (`WEBSITE_LAYOUT_NOT_FOUND`, HTTP 404): a
stale dialog, another project's layout, a layout deleted since. Publishing a report the operator never saw
would put a page on the site that no click could have asked for. Unticked is the default, and unticked is also
the whole old behaviour: Help's "Mark to include" makes the tick the carrier, so the group arrives switched
off and the emitted file set stays byte-identical to PUB-001's eight pages — `index.html` compared byte for
byte in the legs — because ledger row 86's witness certifies that page, and a new tab must not silently edit it.

Rule 3, where Help is genuinely silent; the inference is named and the work continued. Neither chapter prints
what a "graphical report" looks like, so the shape is CUBI's: one page per assigned layout (`graphics/1.html`,
`graphics/2.html`, …) plus a group index (`graphics/index.html`) reachable from the site index, each report
rendering that layout's own column sequence over the published snapshot, with the layout's name and family
stated on the page. It is the snapshot the publication already stores and the same escaping the rest of the
site uses — no chart engine, because nothing in Help asks for one and the stored snapshot cannot honestly
feed one. A column the snapshot does not carry prints an empty cell and the page says so ("2 of 3 column(s)
read from the published snapshot"), because printed p. 71 keeps cost and earned-value information behind
separate privileges and inventing a number would publish a figure nobody holds; `activity.total_float`
(`p6_field_registry.py:106`) is left unmapped for that reason rather than by oversight. The one place the two
pages can be made to contradict themselves is the tick against the ids: the tick says layouts are included,
the lists say which, and a payload can assert both, one, or neither. A create refuses the split
(`INVALID_WEBSITE_INCLUDE_GRAPHICS`) because a create names both at once and the caller is asserting them
together. An update that turns the tick off clears the assignment in the same write instead of refusing,
because p. 85 makes the tick the thing that carries the layouts and the dialog reaches that state with one
click; a refusal there would make a shipped control unable to do what it visibly does. That is an inference,
recorded as one.

Two defects, and the second one was mine. The first is real and silent: the typed client rebuilds its
objects field by field, so `graphics`, `include_graphics`, `activity_layouts` and `tracking_layouts` were
invisible on read — the panel painted an empty Graphics group while the server was answering layouts, and Edit
silently dropped the stored assignment. Strictness stayed the rule while fixing it: a malformed graphics read
fails as `WEBSITE_BODY_INVALID` rather than painting a partial tab, and a pre-step-71 row simply has no keys.
The second defect is the lesson this register exists to keep. Step 71 first read
`ALTER TABLE p6_project_website ADD COLUMN IF NOT EXISTS …`, which is the shape step 39 and a dozen later steps
use, and it is correct here: `apply_migrations` is reached only through `initialize_production_schema`, which
takes `pg_advisory_xact_lock` (`deployment/schema.py:40-51`, called from `production_runtime.py:2706`), so
migration steps belong to the Postgres path and the SQLite register builds `p6_project_website` from
`_SITE_DDL`, which already carries the three columns. Reading the file's own comment about SQLite — which is
true of the *statement* but irrelevant to a step that never runs there — I replaced it with a plain ALTER and a
`try/except` over both dialects' "already there" messages. Live Postgres rejected that: a deployed database
creates the table from the shipped DDL, so the ALTER raised `duplicate_column`, and a statement that raises
inside the caller's transaction aborts every statement after it. CI run 51891856899 reported
`InFailedSqlTransaction:25P02` across eight integration legs (`test_postgres_project_checker_live`,
`test_postgres_schema_catalog_live`, `test_postgres_top_down_estimation_register_live`,
`test_cubi_database_operationalization_postgres_live`) with `ledger_version=70` against `runtime_version=71` —
exactly the failure the module documents at `:702-710` and a step should have read before being written. The
step now does what the module already does elsewhere: read `information_schema.columns`, skip the columns that
exist, ALTER the ones that do not. The leg that pinned the wrong behaviour now enforces the right semantics — a
fake connection that aborts when an existing column is touched, three cases (fresh, legacy, half-migrated), and
an AST walk that fails if any `try` returns to that function.

Residual booked, not buried: the P6 activity-layout repository composed in
`src/construction_pm/deployment/production_runtime.py` is not threaded into `_build_project_website_routes` —
the single composition point is `src/construction_pm/http/production_composition.py:2355` — so a served
deployment answers the canonical Activity Table (default) for the activity family while tracking layouts
enumerate fully from their own store. Threading that repository is PUB-001b's booked residual and the next
unit's code task, not a Help question; the legs and scenario 06 are written so that more activity layouts only
add options, and the harness requires at least one assignable layout rather than tolerating an empty tab.

Evidence: `tests/test_project_website_graphics_v26.py` (16 legs), `project-website-api.test.ts` +
`workspace-project-website.test.ts` (13 new legs), `apps/web/e2e/project-website-v26.mjs` scenario 06 over PR
#2848, and `docs/workspace/evidence/line3-pub001b-graphics-tab-2026-12-26/witness.md`. What this does not
claim: it does not build the Reports tab (chapter 10 step 10, `docs/reference/help/engineering-v26/pages.txt:22841` — PUB-001c) or the per-element
scheme customizer (printed "Click Edit Scheme to modify the specified scheme or select another scheme" —
PUB-001d), and it leaves the publish-directory divergence of D-706 exactly where that decision left it.

---

### D-726 — ADM-005d: the notebook refusal names the profile option its subject costs, and the grant stays coarse

The question this unit had to answer is the residual D-724 left behind: the write gate checked
`Permission.PROJECT_WRITE` while its own docstring named the WBS and EPS record privileges, so the tab could tell
an operator "your profile cannot write notebook entries" and stop, with nothing to tick. `workspace-administration.ts`
already finishes that sentence for its own privilege (:3877, "Your profile does not include Add/Edit/Delete Security
Profiles (p. 63)."), which is the shipped shape this unit copies.

Help's answer, quoted (rule 2). `docs/reference/help/engineering-v26/pages.txt`, ch. 14 "Security Profile
Definitions", printed pp. 165-166 of 187:

- :26513-26516 - "Add/Edit/Delete WBS Except Costs/Financials option … create, modify, and remove WBS hierarchy
  nodes and other WBS level data **including notebook entries**, earned value settings, milestones, and dates."
- :26523-26525 - "Add/Edit/Delete EPS Except Costs/Financials option … create, modify, and remove EPS hierarchy
  nodes, **edit EPS notebook**, and edit all EPS-related data except financial information."
- :26549-26551 - "Add/Edit Activities Except Relationships option … create and modify all activity information in
  projects, except activity relationships."
- :26368-26370 - "Edit Project Details Except Costs/Financials option … edit fields in General, Dates, Defaults,
  Resources, and Settings tabs in Project Details." The notebook is not among the tabs it enumerates.

The decision is to attribute, not to gate. CUBI's grant vocabulary has one write grant per project, so promoting
Help's four option names into four `Permission` members would invent a permission model Help says nothing about and
would silently narrow who may file a note - a behaviour change wearing the clothes of a documentation fix. What
moved instead is the refusal: `AdministrationAuthorizationError` carries a `privilege`, the notebook gate fills it
from `NOTEBOOK_SUBJECT_PRIVILEGES` (`src/construction_pm/administration_application.py:72-83`, table beside the gate
at :661-696), and the copy prints it. The strings are catalogue keys already in the product
(`src/construction_pm/security_privileges.py:818-824` for the WBS sentence "…WBS data such as notebook entries…",
:836-841 for "…and the EPS notebook…", :860-866 for activities, :595-600 for the project-details tab list), which is
the dotted form the surfaces that are already this granular put in their own refusals (`status_update.py:161`,
`project_website.py:70`). An administrator therefore reads a string the profile dialog lists, not a paraphrase.

Rule 3, named inference: Help never says which option covers a notebook entry attached to the *project* itself. The
tab enumeration at :26368-26370 excludes the notebook, and :26515 is the only line in the whole list that attaches
notebook entries to a non-EPS record level, so a project-subject note follows the WBS sentence. The inference is
written next to its evidence in the table, and `test_every_named_option_is_a_key_the_profile_dialog_offers` pins
`NOTEBOOK_SUBJECT_PRIVILEGES["project"] == NOTEBOOK_SUBJECT_PRIVILEGES["wbs"]` so the reading cannot be changed by
silence. The same test refuses a subject kind that gains no sentence and an option the dialog does not offer.

Booked consequence - a precedence this unit changes deliberately: modify and delete take the subject kind off the
stored row, so the existence check now runs ahead of the grant check. A stale note id presented by a profile that may
not write answers `404 NOTEBOOK_NOTE_NOT_FOUND` where it answered `403 ADMIN_PERMISSION_DENIED`. That is not a secret
the gate was protecting: notebook reads need no write grant, so a note's existence is already public to that caller,
and `404` is the answer the same request gets from an administrator. Pinned by
`test_a_missing_note_now_refuses_as_missing_before_the_privilege`, which runs both identities.

The wire channel was measured, not assumed: `error_dto` publishes the attribution under `detail`
(`administration_application.py:1734-1747`), `_error` (`src/construction_pm/http/project_lifecycle_routes.py:13966-13988`)
forwards that key as the envelope's `details`, and `apps/web/src/client.ts:17,257` already carry the field into the
tab. A new top-level key would have been dropped on the floor - `_admin_reply`
(`src/construction_pm/http/project_lifecycle_routes.py:7722-7743`) rebuilds the refusal from `code`, `category` and
`detail` alone.

Scope discipline: the attribution exists on the notebook gate and nowhere else, so every other administration refusal
keeps the envelope it has always sent and no dialog that renders only `code` today paints anything different
(`test_only_the_notebook_gate_names_an_option` refuses a dictionary write and asserts that neither `details` nor the
word `privilege` appears in the payload; `test_the_row_decides_the_option_when_the_request_does_not_carry_it` asserts
that a write which succeeds carries no refusal at all).

Measured on this branch, whose head carries two merges of main - `2f8765b93` over `d40175af2` (HS-027 #2844)
and `6c78f3d2e` over `0d76b4858` (ADM-005 #2842, the row this unit's residual came out of): `py -3 -X utf8 -m pytest
tests/test_admin_notebook_subject_privilege_v26.py tests/test_admin_notebook_notes_v26.py -q` is `8 passed in 126.80s`;
the refusal envelope's own neighbours are `py -3 -X utf8 -m pytest tests/test_admin_categories_v26_wire.py
tests/test_admin_privilege_v26_wire.py tests/test_administration_api.py -q` = `23 passed in 365.91s`, which is the
slice that would redden if `error_dto` had gained a key the route does not forward; `npx tsc -p tsconfig.test.json
--noEmit` in `apps/web` exits 0 and `npx tsx --test src/workspace-activity-details.test.ts` reports `tests 42 /
pass 42 / fail 0`, including the two new legs "the notebook write refusal names the security-profile option it costs"
and "the option reaches the copy only from the gate that carries one". On the final tree `line5-closure-census.mjs`
is GREEN at `register=140 rows, line-5 verified=32 partial=1 zero-scenario=0` - its parent's counts, moved by #2844
and #2842 rather than here - with `CONTROL PASS: all 8 planted falsifications were refused`, the booking suite and
pin readers together read `49 passed in 126.52s`, and the bare citation census reads `14 claims, 0 rows refusing`
with `register 140 rows, 133 citations, 129 distinct runs, 40 rows cite no run, 0 cited runs absent from the map`.

What this does not claim: no browser witness was dispatched, and none was owed - no e2e harness asserts the printed
sentence (the notebook harnesses assert refusal *codes*, and `apps/web/e2e/harness-selectors.test.mjs:2000-2002` pins
the four subject columns this table matches key for key), so no witness row's booked scenario set moved and the census
counts are its parent's. The copy is pinned at the exported seam rather than in Chromium, the project-subject sentence
rests on the named inference above, and the grant did not become finer: a profile with `PROJECT_WRITE` can still write
every notebook subject, which is what D-724 measured and what ADM-005's row books. Making Help's four options four
grants is a permission-model change and gets its own unit, with the owner's word on whether Help's profile list is
measured as separate grants or as one.

---

### D-731 — ADM-004p: a code labelled Global was filed with one project, and the window that said "tenant" had never been opened in a served browser

Help states the tenancy as a fact about the product rather than a preference: "You can assign global activity codes and
values to activities in all projects" (docs/reference/help/engineering-v26/pages.txt:7945-7946, ch. 3, printed p. 144).
The shipped surface could not honour it. `POST /api/projects/<id>/p6/codes` copied the body's `scope_kind` onto the
record and left the `BackendScope` the opened project's, so a code named Global in project A was simply absent from
project B - the label was the whole of the tenancy. Nine parity rows describe that window (127-135, printed pp. 145-148)
and all nine sat at GAP behind a sentence that was true when written: "No global activity-code register exists". The
client half had been built for them - the three dialogs, subject areas, scope filter and scope kind at
`apps/web/src/workspace-code-dictionary.ts:43-70`, the command `dict.global-codes` at
`apps/web/src/workspace-toolbar-registry.ts:505` inside a family that is off on a first run (:68), the window markup at
`apps/web/src/workspace-dialogs.ts:3412-3487` - and no served browser had ever opened it.

What ships here is one route branch and one scope helper. `src/construction_pm/http/project_lifecycle_routes.py:11085-11090`
recognises `GLOBAL_SCOPE_KIND` in the body and rebuilds the definition on `global_catalogue_scope(context.tenant_id)`
(`src/construction_pm/p6_code_repository.py:33-40`, sentinel and fixed revision at :23-24), passing the opened project
separately so the ceiling that binds the write stays the project's own (`P6CodeAPI.create_global`,
`src/construction_pm/p6_code_api.py:227-264`). The repository refuses the two shapes that would lie quietly: a row filed
at the catalogue key that is not labelled Global, and a labelled row filed at a project key
(`GLOBAL_CATALOGUE_SCOPE_MISMATCH`, `GLOBAL_CATALOGUE_REVISION_IMMUTABLE`, :48-63). The client names the tenant in the
body (`workspace-code-dictionary.ts:66`, `:69`, applied at `apps/web/src/main.ts:5489-5557`), and the box the write costs
is chosen from the record's own fields (`src/construction_pm/privilege_gates.py:807-816`, verb map at :878-883).

The five reasons, numbered because 7 comments under `src/`, `apps/` and `tests/` cite them as `D-731 §N` and the test module promises its legs arrive
"in the order the decision register states it" (tests/test_adm004p_global_codes_wire.py:9-17):

1. **§1 - the label was the whole of the tenancy.** A body that said `scope_kind: "GLOBAL"` was filed at the opened
   project's key, so the word described a row instead of addressing one, and
   `src/construction_pm/http/project_lifecycle_routes.py:11088` is the branch that ends it.
2. **§2 - the route honours the tenancy for every family, and the box that answers is chosen per family.**
   `src/construction_pm/privilege_gates.py:807-816` diverts on what the record is rather than on the path it arrived
   through, so a Global *resource* code keeps its own page's box instead of being refused for an activity-code box its
   profile cannot hold, and a refusal that does name a box names one the operator can tick.
3. **§3 - one tenant-wide row on a catalogue key, with no schema change.** The row is an ordinary row at an address
   nothing else can use: `__global_catalogue__` cannot collide with a project id, `p6_code_definition` is exactly the
   table it was, and the DTO reports that address as the row's own scope rather than echoing the project that asked
   (`src/construction_pm/p6_code_api.py:79-105`).
4. **§4 - the two refusals that exist only because the tenancy does.** CROSS_SCOPE_ACCESS is proven by exempting the
   sentinel in its own check instead of trusting every caller of `_require_scope`, and
   `GLOBAL_CATALOGUE_REVISION_IMMUTABLE` is the other half (`src/construction_pm/p6_code_repository.py:49-64`).
5. **§5 - the per-project ceiling counts what the project actually carries.** A tenant-wide code appears in the opened
   project's picker, so it is charged against G57535-02 p. 566's "Maximum activity codes per project", the bound stays
   the opened project's own (`src/construction_pm/p6_code_api.py:260-263`), and D-44's platform-owner exemption still
   applies to that number unchanged.

The served walk is `apps/web/e2e/adm004p-global-activity-codes-v26.mjs`, and the ledger now rests on it: run 52060071694
(capturedAt 2026-12-27T05:03:17.000Z, `gitHead == testedCodeSha == 5e4693039`, 6 scenarios / 6 pass / 0 fail, 0
exceptions, 0 consoleErrors, 0 apiFailures, noise attribution claimed 4 / unclaimed 0 / unusedClaims 0, witness.json
19,906 bytes and seven screenshots). It is the tenth green walk of this contract rather than the first, and the nine it
superseded went stale for different reasons: run 51879998311 on `6e1a1ea2d` the harness fix that made a CI witness of this
contract possible at all; run 51889147029 on `6bc586e7e` followed the renumber that moved this entry from D-724 to D-727
and is the artifact both cells carried until this write; run 51903491645 on `a6a42c6d4` came out of a merge of main,
passed 6/6 and was never booked: the host lost power in the middle of that booking and the two ledger cells were reset to
the last booked head rather than left half-written; run 51933002275 on `c238ea443` was green on the D-727 to D-729
renumber of the merged tree and went stale before its booking ran, when main moved the harness read set again; run
51942788296 on `c1818b92d` was green 6/6 on the merge of main at `c1818b92d` and was never booked either: this instrument
asserted that the Actions run map records the sha the browser booted, which it does not, and the cells were reset to the
last booked head while that premise was being replaced; run 52031627243 on `0f2532f76` was green 6/6 on the merge of main
at `0f2532f76`, which took #2857's PWRC-19 witness fix and line-4 row 101c's landing, and went stale for this write
because main's #2861 then edited `apps/web/e2e/preview-e2e.mjs` - a path inside the read set; run 52036645291 on
`0ba5e3ad3` was green 6/6 on the merge of main at `0ba5e3ad3`, which took #2860's group switch and #2861's keyboard-matrix
fix, and went stale twice over: main's #2863 and #2864 then landed commits under `src/construction_pm/` - inside the read
set - and this unit's own decision id moved off the D-730 those two shared; run 52040488286 on `5a4ebf86c` was green 6/6
on the renumbered head `5a4ebf86c` and went stale on a reading of this unit's own comment rather than on one of main's:
PUB-001e's new gate continues a bare `:N` from the nearest `pages.txt` anchor in the same block, so the `:425-427` under
the `codes` namespace counted as a citation of engineering-v26 pages.txt - 58 unanchored against a pinned 57, and `test
(3.11)` red on that head for the first time in this contract. Naming the module in `5baab11fb` is the repair main landed
for the same shape in `ai_action_decision_tools.py`, and the gate now reads 144 cites with 57 unanchored, grown none - an
edit inside `src/construction_pm/`, which is the read set; run 52043757548 on `f93bcf893` was green 6/6 on the
citation-repair head `f93bcf893`, carried two further landings of main without moving (both measured to leave the read set
and the two held tables alone) and went stale on the third: `dfa60977d` (PWRC-21, #2871) fixed the labels the witness was
rewriting by editing one line of `apps/web/e2e/preview-e2e.mjs`, which is inside this harness's read set, so the
certificate describes a tree this branch no longer ships. The two dispatches this unit asked for and booked nowhere are
named here rather than left out of the count: run 51942582323 is completed/cancelled, run 52035731757 is
completed/failure. All of them were dispatched against `main`, so the `head_sha` Actions records for them is that ref's
tip and not a commit the browser ever booted - the field this instrument once mistook for the walked sha, which is why the
claim above rests on the artifact's own pair instead. Run `52035731757` refused before booting a browser, and its own log
says why: the harness name was passed without its `.mjs` extension, so the plan step's `git cat-file -e` found no such
file on the target and the job exited non-zero. Five merges of main sit under the head this walk boots, counted back to
`bdf969aa1` - the oldest of them, which is where main's `### D-730 ` entry filed by `HS-029` and `PUB-001e` reached this
branch - and each of them is measured rather than remembered: `bdf969aa1` took main's 2 commits - `a32c03d42 line3
PUB-001e: src's Help citations resolve aga`, `e3f4076b0 line4 row 101d: settle the two witness harnesses` - and 4 read-set
paths with it (3 under `src/construction_pm/` (ai_action_decision_tools.py, project_schedule_settings_repository.py,
project_website.py); 1 under `src/construction_pm/http/` (project_lifecycle_routes.py)); the superseded walk that booted
it is run 52040488286 on `5a4ebf86c`, superseded by the src citation repair that turned test (3.11) green. `362795e8b`
took main's 1 commit - `c709e45a1 docs(qa): book the D-730 landing of #2864 on e3f` - and no read-set path with it, being
a landing under docs/ alone; the superseded walk that booted it is run 52043757548 on `f93bcf893`, superseded by main's
#2871 landing inside preview-e2e.mjs. `4afb5b058` took main's 1 commit - `0ff667ab9 line3 PWRC-20: the legend witness
reports its ow` - and no read-set path with it, being a landing under docs/ alone. `82faad4df` took main's 1 commit -
`cd1cf7edc line5 KB-03: dump provenance in the keyboard reg` - and no read-set path with it, being a landing under docs/
alone. `5e4693039` (the newest merge under the head this walk booted) took main's 1 commit - `dfa60977d line3 PWRC-21: the
witness was rewriting the lab` - and 1 read-set path with it (1 under `apps/web/e2e/` (preview-e2e.mjs)). So the head the
browser booted, `5e4693039`, is the newest of them, `5e4693039`, while the branch head this booking is committed onto,
`7f9cf9614`, is past it by twelve commits: this unit's own five under `docs/` (`7f9cf9614`, `b3aa904e4`, `91c7a2be8`,
`e6fbcae1d`, `620930ed5`), three merges of main (`f213b1128`, `d6a06238a`, `bdef2ba7f`) carrying four of main's own
commits (`50d8bfb45`, `eba97bd73`, `d2f0fc233`, `19dfd040b`), and none of it reaches the read set or the two tables this
unit holds. That oldest merge is also the road main's colliding `### D-730 ` entries reached this branch by: `a32c03d42`
and `e3f4076b0` through `bdf969aa1`, filed by `HS-029` and `PUB-001e`. A duplicated id cannot be resolved by a reader
following a shipped section citation, so `renumber_after_hs029.py` moved this unit to D-731 in `d87b377fc` - blame-scoped,
46 changed lines across 13 files under `src/`, `apps/` and `tests/`, every line that also exists on main left
byte-for-byte, and the entry's own sentences about the earlier `D-724 to D-727`, `D-727 to D-729` and `D-729 to D-730`
moves left true - and a renumber rewrites the comments of the very files the harness reads, so the rule that sent the
dispatch on `6bc586e7e` sent this one too. A landing of main followed the walk, and it is measured rather than argued:
`git diff --name-only 5e4693039 7f9cf9614` names 16 paths between the head the browser booted and the head this booking is
committed onto, none of them inside the read set the harness boots or imports or inside the two tables this unit holds.
Main's tip has moved two commits past the head this entry was booked onto before it - `eba97bd73 test(identity): the register's over-cap
branch is scripted, not just registered (#2866)` and `50d8bfb45 test(mcp): leg 10's reader gets named budgets; a witness
must not read absence as failure (#2873)` - and of the six paths those two commits change between them, none are inside
the harness's read set or the two tables this unit holds: `git rev-list --count e6fbcae1d..50d8bfb45` is 2, measured sha
against sha rather than against the mutable `origin/main`, `git merge-base --is-ancestor 50d8bfb45 7f9cf9614` holds so
this branch already carries that tip, and `prove_walked_surface.py HEAD` on the merged tree prints `read-set paths that
moved: 0` over the 16 paths that do differ between the head the browser booted and `7f9cf9614`, so the artifact still
describes the product tree this row ships and neither a dispatch nor a re-derivation is owed. The `gitHead ==
testedCodeSha` pair above is what makes the booked claim checkable rather than asserted. It shows Customize putting the
Dictionaries family on the rail; one planted PROJECT-scope activity code listed on the wire and deliberately absent from
the window, so the empty state is the scope filter rather than an unread dictionary; one POST whose own answer names
`__global_catalogue__` at revision 0; the same row read back by the tenant's other project with zero writes sent from it;
Help's five controls counted 0 against a planted set of 5; PUT, PATCH and DELETE on the row path answering 404
ROUTE_NOT_FOUND with the row still listed afterwards; and a viewer session refused by the served gate - 403
AUTHORIZATION_PERMISSION_DENIED, `privilege_gates.py:807-816` - rendered in the window in the module's own sentence. Suite
register row 141 is booked VERIFIED 6+0-6 from that artifact, and parity rows 127-129 move GAP → PARTIAL. The six rows
that stay GAP were rewritten as well, because the clause this unit falsified lives in all of them: rows 130/133 have no
field to hold a colour (`P6CodeValue` is id, value and description - `p6_code_repository.py:74-78` - while Help p. 146
prints a Colour column, "Colors assigned to activity code values are used only in Visualizer drawings", pages.txt:8070)
and rows 131/132/134/135 have no verb, which is the limitation the shipped gate comment already names for ADM-004q
(`privilege_gates.py:872-883`: only POST has a handler standing on the box).

Three defects this unit's own instrument had to learn, each measured on a red dispatch rather than reasoned about:

1. *A press is a coordinate, not an act.* `realClick` sends raw x/y and does nothing else
   (`apps/web/e2e/preview-e2e.mjs:5900-5923`), the rail's Customize button sits at y ≈ 806 of a 1440x900 window, and the
   command row it reveals lands at y ≈ 2456 inside a scroller that is `overflow-y: auto`
   (`apps/web/public/styles.css:10527-10537`). Run 51876096951 timed out on `WAIT_TIMEOUT: rail customization menu` for
   exactly that reason. Every rail press in the walk now scrolls the target into view and asks `document.elementFromPoint`
   whether the button owns its own press point, and that census travels into the artifact (`customizePress`, `menu`), so
   a press that would miss reports its geometry instead of waiting out a timeout that describes nothing.
2. *An assertion inside `finally` destroyed the evidence that would have explained it.* The noise-accounting check ran
   after the legs were recorded but before the witness was serialised, and `apps/web/e2e/witness-boot.mjs:65-69` is
   explicit: "Call it before serialising on every exit path, green or not." Run 51876096951 therefore shipped a
   1,964-byte artifact holding two logs and no witness.json - `ASSERTION_FAILED: noise the walk cannot account for:
   {"claimed":0,"unclaimed":0,"unusedClaims":4}` thrown at harness :1343 - so the red could only be read from the job
   console. Unaccounted noise now turns the leg that claimed it red with a reason and the artifact always ships: run
   51877846260 went red and still delivered artifact 17884313388.
3. *A derived name has to be checked against the module that publishes it.* The harness read
   `SERVER_CONSTANTS.globalScopeKind` while its IIFE returned the key as `scopeKind`, so run 51877846260 failed an
   `undefined === "GLOBAL"` comparison and reported a typo in product words. The harness now refuses to boot when any
   derived key publishes nothing, and
   `docs/workspace/evidence/adm004p-global-activity-codes-2026-12-26/derived_key_audit.cjs` is the auditor that reads the
   names the walk uses against the literal it returns. The same class produced a prose trap in scenario 06: the walk first
   asserted that the rendered refusal contains the served code, but `apps/web/src/workspace-code-dictionary.ts:349-459`
   writes sentences for AUTHORIZATION_DENIED and PRIVILEGE_DENIED that deliberately do not repeat their code, so the
   assertion would have reddened correct behaviour. It compares the rendered sentence against the mapped sentence read out
   of the shipped module, with an OR-guard for the fallback - and the measurement is that the served code is unmapped, so
   the fallback is what renders.

Two findings this unit records and does not act on. First, the colour rows are not waiting for a window: no stored value
can hold a colour, so ADM-004q's edit/delete surface and a colour contract are two changes rather than one, and rows
130/133 will not close as a side effect of rows 131/132. Second, a hole in the line's own tooling, measured here instead
of assumed: `tests/test_cubi_command_register_check.py` skips every leg on every run (this branch reports `4 skipped`,
reason `node cannot import the TypeScript registry here`, ERR_MODULE_NOT_FOUND for
`apps/web/src/toolbar-icon-first-run.generated.js`), because its fixture copies exactly three files into the throwaway
tree (:60-66 - the tool, `cubi-command-register.tsv`, and `apps/web/src/workspace-toolbar-registry.ts`) while that
registry imports the generated module at :5, and because it invokes bare `node` (:54), which cannot import TypeScript at
all. Nothing under `.github/workflows` runs the extractor either. The register is therefore guarded by hand, and on
this head it is guarded by hand *and* held stale on purpose, because of what the guard found.

The other half of that hole is what this unit's own CI caught, and it is booked here because it changed how this row
was written. Gate run 51895007813 on head `1e14f35bd` failed three legs of `tests/test_toolbar_icon_first_run.py`, and no
product file of CB-62c's moved: this unit had to add `dict.global-codes` to the register, so the register was
regenerated, and the extractor answers `default_visible` from the live registry (`extract-cubi-commands.mjs:58`,
`command.default_visible === false ? "no" : "yes"`), which since CB-62c computes that field inside `cmd()` as
`!ICON_FIRST_RUN_HIDDEN_IDS.includes(id)` (`workspace-toolbar-registry.ts:257`). An honest regeneration therefore
flips eleven cells `yes` -> `no` - `admin.currencies`, `enterprise.security`, `enterprise.users`, `nav.issues`,
`nav.risks`, `nav.roles`, `nav.thresholds`, `print.page-setup`, `print.print-setup`, `project.set-default`,
`tools.refresh` - and `help-icon-first-run.mjs` takes its shipped default from exactly
those cells (:178 `const shipped = cat.default_visible`), so eleven rows of `icon-first-run.tsv` move from
`disagrees`/`hide` to `agrees`/`already-hidden`. That pair is self-consistent - `--check` on the icon tool stayed
GREEN through the whole episode - and it is the *tests* that read the table which went red: the plant loses its
`hide` anchor, `generated [...] vs derived []` reports eleven generated ids against an empty derived set, and the
`disagrees` booking disappears. The generator shows why main's stale cells are load-bearing rather than merely old:
its emit path writes `toolbar-icon-first-run.generated.ts` from `derived.filter(x => x.action === "hide")` (:248),
so re-emitting against the honest register ships an empty hidden list and un-hides the eleven rail icons the
derivation exists to hide. The loop is closed on itself, and nothing on the line can see it because the register's
own gate skips.

This unit therefore holds the eleven cells at main's bytes and restores `icon-first-run.tsv` to main's blob
(`revert_first_run_collateral.py`, with `first-run-hold.json` beside it pinning the eleven held ids and the four
runnability and derivation results), and keeps the two rows the extractor legitimately added
(`dict.global-codes`, `tools.progress-spotlight`). The cost is stated rather than hidden, measured on the held tree:
`extract-cubi-commands.mjs --check` under tsx now exits 1 reporting the held cells - it prints 10 of them, first
`line 10`, over 135 commands / 24 families - while under bare node the same invocation exits 1 with
`ERR_MODULE_NOT_FOUND`, which is the skip this entry opened with. The icon tool is green again with 11 `hide`
rows and dispositions {disagrees:11,unjoinable:23,agrees:17}, `tests/test_toolbar_icon_first_run.py` passes 9 legs
and `tests/test_cubi_command_register_check.py` reports 4 skipped. The hold's own verification is the gate on the walked head: 13 check runs on 5e4693039 came back completed/success, and the three that failed on `1e14f35bd` - test (3.11), test (3.12), test (3.13) - are among them, which is the first-run suite reading the held table rather than an honest one. Breaking the loop - an emit path that reads the
derivation instead of a register column, and a fixture whose runner can import TypeScript - is the follow-up unit this
entry has named twice now; a witness unit does not decide another unit's evidence contract to get its own gate green.

**Carried forward by ADM-004q.** Two of the grounds this row booked are no longer shipped facts,
and the correction belongs here rather than in a quiet rewrite of the cells above. `P6CodeValue`
is id, value, description and colour at `p6_code_repository.py:75-97` (field :94, default :69,
normalised :109-120), so the leg above at `:74-78` names a record that no longer exists;
`privilege_gates.py:872-877` now states that POST and PUT have handlers standing on the box and
that PATCH and DELETE remain gate-level facts proven in pytest, so the closing clause above is
false on this head; the sentinel pair this row cites at `:23-24` stands at `:24-25` and the
tenancy refusals at `:48-63` stand at `:49-64`; and the instrument this row booked as six
scenarios now walks nine, with its fifth screenshot named `05-absent-controls-and-two-404-verbs`
(run 52495153123 on fbb8b1cff, suite register row 142 at VERIFIED 9+0-9). What the row does not
need corrected is its own finding: a code labelled Global was filed with one project, and
ADM-004q's walk re-witnesses the tenancy half of it unchanged - scenario 04 still lists the same
row from the tenant's other project with 0 writes sent from there.

---

### D-728 — PUB-001c: the Reports section has its own seven steps, and its step 7 says where the pages land

Three printed passages carry the unit, and the sentence that decides the shape is on a page the tab's own
controls are not. Chapter 10's publication procedure, printed p. 3 of 5
(`docs/reference/help/engineering-v26/pages.txt:22841`), step 10: "Click the Reports tab and specify which
reports to include in the Web site." The chapter then gives the tab its own section, "Publish reports on a
Project Website" (`:22872`): step 4 is the tick — "Mark the Include in Project Web Site checkbox to include
reports in the project Web site." (`:22878`) — steps 5-6 are Assign and Select (`:22879-22880`), and step 7
sits past the page break with the only sentence in the chapter that says where the result goes: "The reports
are added to the project Web site's HTML folder." (`:22892-22894`; that page's footer, "Page 4 of 5", is at
`:22935`). Chapter 14 names the controls, printed p. 129 of 187 (`:34716-34718`): "Include in project web
site: Mark to include reports on the project Web site." and "Report Name: Specify the reports you want to
include on the project Web site."

That step-7 sentence is what turns a dialog field into a served-site requirement: an assignment that stores
two columns and publishes nothing is not a report added to the site's folder. So `include_reports` and
`report_ids` ride migration step 72 `project-website-report-columns`, the tab offers the definitions the
project actually stores, and a publication writes `reports/index.html` plus one `reports/N.html` into the
same page set the eight plain pages and the graphics group already live in — read back through the route PUB-001
established for `index.html`, which is the only way the witness can prove the folder rather than the form.

**Where the Help is silent, with the inference named (rule 3).**

1. Help never says what a report page shows. It says the reports are added to the folder, and a report here
   is a definition plus the runs the project stored, so the page prints the latest stored run — id, date,
   actor, the definition's own column headers — and not a freshly computed result. A chapter that publishes
   "the latest run the project stored" cannot be served a live re-query: the site is a snapshot of what the
   operator already ran.
2. A definition with no run is Help's unprinted case, and it is answered by the same rule rather than by a
   guess at numbers: the page states the assignment and says "never run", with no table. The tab stamps the
   same state it read, so "never run" is the deployment's fact and not an artefact of the read that feeds it.
3. The file names are not printed anywhere. `reports/index.html` and `reports/1.html…` mirror the graphics
   group D-727 shipped, because Help treats both tabs as one site's folder and the group index is the only
   way the home page reaches them.
4. A run larger than the page can carry discloses the cut ("showing the first 500 of N rows") instead of
   silently shortening the table — the same disclosure rule the graphics pages use for a column the snapshot
   does not carry.
5. The cost of the read is an engineering question, and the first cut got it wrong: stamping the tab paid a
   `read_run` per definition for cells the tab never paints. `list_runs` already answers each run's id, date,
   actor and row count, so the tab's read costs one listing per definition and no cell read, and only the ids
   a publish carries pay `read_run`. Pinned in `tests/test_project_website_reports_v26.py` by counting calls
   against a fake report API.
6. `WEBSITE_REPORT_NOT_FOUND` answers 404 beside `WEBSITE_LAYOUT_NOT_FOUND`; Help is silent on HTTP shapes and
   PUB-001b settled the family. The route half of this unit shipped it as 400 and the new suite caught that.

**The citations this section also corrects (rule 2).** The server half cited the folder sentence as
"ch.10 steps 11-14 (:22874-22880)". Both halves of that were wrong. `:22874-22880` is this section's own intro
sentence and its steps 1-6 — the tick at step 4, Assign at step 5, Select at step 6 — which say what to click
and never where the files land; the sentence is answerable only at `:22892-22894`, the section's step 7 printed
on the following page. And "steps 11-14" named no range in either document: the chapter's procedure runs steps
1-11, its step 11 being the Publish click that carries the folder warning (`:22843-22845`), while this section
numbers its own steps 1-7. The cause is mechanical and worth recording once: `pages.txt` contains 815
form-feed characters, and Python's `str.splitlines()` counts each as a line break while `grep -n` does not.
Two consequences were found and repaired in this unit. The reports legs sat two lines early, and the four
places that carried the loose citation now name the passages above; `pages.txt`'s numbering also put
PUB-001's own module docstring twelve hundred lines into chapters 11-12, where `:23151` answers with a
Gantt/TSLD sentence, `:23171` with a copyright footer, `:23263` with an Add Notes step, `:23327` with a blank
line and `:23383` with the words "Chapter 11". Those five now read `:22733`, `:22753-22755`, `:22843-22845`,
`:22906-22908` and `:22958-22962`; the printed pages they claim — p.1, p.1, p.3, p.4, p.5 of 5 — were right
already, which is why the numbers went unchecked since PUB-001 landed. All of it is now a test rather than a
comment: `test_every_help_line_the_reports_legs_cite_says_the_sentence_they_quote` and
`test_the_module_docstrings_help_numbers_point_at_the_sentences_they_quote` resolve every cited line against the
tree split on LF only, and
`test_the_folder_sentence_is_not_in_the_chapter_procedure_range_it_was_first_cited_as` keeps the wrong range
wrong. A renumbering that breaks a quote now reddens the unit instead of quietly re-aiming a comment. The other `pages.txt` citations numbered in the 23xxx range were resolved while this was being written, and they are
correct: `summarize.py:5`, `summarize_persistence.py:4` and `project_lifecycle_routes.py:1141,3746` cite
`:23396-23420` for the roll-up passage, printed at `:23402-23410` inside that range, and
`deployment/migrations.py:1717` cites `:23527-23532` for the Project Baseline sentence at `:23530-23532`. So the
defect is confined to the file this unit touched, and what stays open is coverage rather than correctness —
HS-018's gate resolves the register's citations against the tree, and nothing yet does that for the ones in
`src/`, which is why this drift survived PUB-001's landing. Booked as PUB-001e.

**What does not move.** Row 129's status stays `WIRED_WRITE`, and not for want of this tab: the per-element
scheme customizer (PUB-001d, from the printed "Click Edit Scheme to modify the specified scheme or select
another scheme"), the publish-directory divergence D-706, and the browser leg are what hold it there.
`apps/web/e2e/project-website-v26.mjs` gains scenario 07 and moves Close to 08, so the harness runs 8
scenarios where register row 86 books 6; the row re-books from a witness dispatched on the landed sha, which
is also the leg PUB-001b owed. What that leg was said to prove about the harness's settle rule is withdrawn
here: run 51898904977 (`b68d3eb0d`) and run 51929978959 (this unit's landed sha `e04129086`) scored the identical
`graphics legend is "Graphic"`, and `settledDialogState` answers only when two reads 200 ms apart agree, so the
value is not a frame caught mid-repaint and a paint race does not explain a red that reproduces across two
heads. What is established stays negative, and that is the useful part:
`apps/web/src/workspace-project-website.ts:388` paints `<legend>Graphics</legend>`,
`apps/web/src/workspace-project-website.test.ts:658` now pins that legend in the markup the panel makes, the
group carries the attribute exactly once, no tracked file and no commit in this repository's history carries a
singular "Graphic" literal, and the workflow builds the bundle from the pinned sha it tests
(`.github/workflows/line5-browser-witness.yml:305,326`), so the value comes from the served page rather than
from a string anyone wrote. The witness therefore reports the page instead of theorising about it: on a legend
mismatch `labelDiagnosis` answers with the group's `outerHTML`, the legend's child-node list, every legend in
the dialog, and the served `main.bundle.js` counted for `Graphics` against `Graphic(?!s)` — red path only, so a
green run pays nothing, and no assertion moved. The settle rule stays for what it does prove, and neither
section 2's line 129 nor ledger row 86 moves on an unexplained red. Booked as PWRC-19, pack
`docs/workspace/evidence/line3-pwrc19-legend-cause-2026-12-26/witness.md`.

Evidence: `tests/test_project_website_reports_v26.py` (28 legs), `project-website-api.test.ts` +
`workspace-project-website.test.ts` (45 legs), scenario 07 over PR #2853, and
`docs/workspace/evidence/line3-pub001c-reports-tab-2026-12-26/witness.md`.

---

### D-729 — HS-028: Help v26 is silent on the counts two witness rows pinned, so the pins move to where the product declares them

**The question.** `apps/web/e2e/exchange-v26.mjs` and `apps/web/e2e/administration-v26.mjs`
sat PARTIAL `0+2-2` on run 51858102549 with causes row 101b booked as open. Both failures were the
harnesses' own snapshots: six export datasets against a registry that declares sixteen, four
administration tabs against the nineteen the inherited window paints. Row 101b reported the
divergence instead of taking it, and the repair was booked as this unit.

**What Help says.** Nothing countable. Measured over
`docs/reference/help/engineering-v26/pages.txt`: `dataset` 0 mentions, `importable` 0,
`project.members.manage` 0, `project.settings.manage` 0. Chapter 12's Admin Preferences dialog is
reached by `Alt-A, P` (pages.txt:2202) and is cited by tab name as Data Limits (:6839), Time
Periods (:8967) and Rate Types (:9907) — a third vocabulary again, matching neither the harness's
four nor the window's nineteen. The register-rule that applies is the one this file states at the
top: where the Help is genuinely silent, say so, name the inference, and continue.

**The inference, and why it is not a verdict.** Help documents the dialog's *contents*, not the
cardinality of a registry the product owns. The product side is decidable and measured:
`EXCHANGE_DATASETS` declares sixteen datasets and marks all sixteen importable
(`src/construction_pm/exchange_application.py:322-343`), `tests/test_exchange_api.py:114-122`
asserts nine of those flags, and `permission_matrix()` builds its list from the `Permission` enum
(`src/construction_pm/administration_api.py:360-362` over
`src/construction_pm/application/authorization.py:25-54`), which holds twenty-one values because
`project.members.manage` and `project.settings.manage` shipped as owner-delegable grants
(`authorization.py:34-35`). The window's nineteen tabs are `ADMIN_TAB_KEYS`
(`apps/web/src/main.ts:916-943`), each of which is already justified there against ch. 12 printed
pp. 3 and 6-7. So the sets are not drift to be re-frozen; they are the contract, and the harnesses
were asserting a photograph of them.

**The decision.** Each assertion is replaced by the relation the scenario actually guards — the
served catalogue against the painted select, the walked subset against the window's own order, the
rendered matrix against the capability list the route builds — and the measured cardinality stays
as a floor so a truncated window cannot satisfy the check. The pinned read-only dataset in
exchange scenario 06 becomes the derived rule (whatever the catalogue reports as not importable
must be refused) beside the refusal the route really does answer today,
`EXCHANGE_DATASET_UNKNOWN` (`exchange_application.py:3331`, `tests/test_exchange_api.py:173`),
because no shipped dataset is read-only and the pinned premise was unreachable. The floor is not
free: `apps/web/e2e/harness-selectors.test.mjs`'s HS-028 section re-measures all three product
sets from the tree the test runs on and refuses a harness floor that no longer equals them, so the
day a tab, a dataset or a grant ships the alarm is a red test naming the number, not a red witness
three weeks later. Forty needles (thirty required, ten forbidden) and seventeen plants keep that
guard from reading on nothing.

**Parity-matrix consequence, reported rather than absorbed.** Help still does not name the
dataset count, the importability flag, the nineteen-tab window or the twenty-one permission
universe, so the gap row 101b booked stays open in the matrix; what closes here is the test-side
half. Measured cost of that half returning to VERIFIED: 112 of the coverage ledger's 974 Help
topics re-stamp their measuring-set line (98 through `exchange-v26`, 14 through
`administration-v26`), with the area/row/scope buckets unchanged at 655 / 255 / 64, and the
closure census moves from verified=48 partial=3 to verified=50 partial=1 with all nine of its
planted falsifications still refused.

**What the same legs measured, which is not a Help question.** Both inherited windows paint their
tab strips only after their own reads land: 13667 ms for the Administrator's nineteen tabs, about
eleven to twenty-nine seconds for the Viewer's, while `/preferences`, `/permission-matrix`,
`/dictionaries` and `/history` already answer 200 (`reloadAll` awaits thirteen reads together,
`workspace-administration.ts:5122-5153`), and saving the preferences row remounts the window
through `main.ts:8480-8514`, whose loading branch paints no `[data-admin-body]` at all
(`workspace-administration.ts:7501-7503`). No printed page describes either latency, so nothing
here is a parity call: the harnesses now wait on a stated budget and write the timings (`tabSettle`,
`windowSettle`) into their artifacts, and the question whether an operator should see a blank panel
for that long is booked for the panel's owner as row 101d rather than decided by a test file. The
same legs settled the sub-question of *how fast* a preview repaints: the CI witness measured 1-2 ms
for a strip that cost 13667 ms locally and a 126 ms window read against a local 4513-5115 ms, and
its one red (`WAIT_TIMEOUT: preference save notice` at `administration-v26.mjs:312` on run 51913281749, head `23094f210897`) is a second
measurement of what HS-009's ADM-006 witness already booked — the confirmation line lives under one
frame because the save remounts the window (`main.ts:8480-8514`,
`docs/workspace/evidence/line3-hs009-adm006-witness-2026-12-23/witness.md:25-26`), so a node poll is
a coin toss on machine speed. The harness adopts that witness's own observer shape and keeps the
disappearance as data; no Help page is involved either way.

**The one place this unit did consult Help.** The widened Persian window made scenario 09 run for
the first time, and it refused the preferences tab for printing a third-party mark. The mark is not
the window's wording: the note at `workspace-administration.ts:6226-6227` interpolates the stored
Online Help URL into its sentence, and the row ships with the address Help prints verbatim — ch. 14
printed p. 108: "By default, the P6 Professional Online Help URL field is populated with the version
hosted by Oracle, http://docs.oracle.com/cd/E63417_01_01/client_help/", which
`administration_persistence.py:50-54` keeps as one constant precisely so the Python default, both
DDLs and the SQLite converge pass cannot drift from that page. The register's branding rule is
about the product's own copy (`backup-v26.mjs:612`, `exchange-v26.mjs:543`,
`workspace-canonical-v26.mjs:692`), and Help asks for the opposite of hiding this string: a panel
that suppressed the operator's stored URL would contradict p. 108. So the scenario masks read-back
URLs and keeps the rule over prose, which is the narrowest change that lets the leg say something
true; HS-028 pins the mark list and the mask separately so a later edit cannot widen the concession
into silence.

**What this unit does not claim.** It does not claim the product got faster, only that the witness
no longer guesses: the two rows are re-booked from the artifacts CI retained for run 51929741402 on
`4cc492af4` — administration 9 scenarios, 9 pass / 0 fail (2026-12-26T09:43:52.793Z) and exchange 8
scenarios, 8 pass / 0 fail (2026-12-26T09:43:52.736Z), both with 0 exceptions, consoleErrors and
apiFailures — and the earlier red-conclusion batch is kept in each row's `Previously:` chain rather
than overwritten. The local legs (seven administration, three exchange on `ee135962690`, tallies
`0/2`, `0/1`, `6/8`, `1/3`, `8/10`, `8/10`, `9/9` and `5/7`, `6/8`, `8/8`) are quoted as the history
of the repair, not as its attestation. The parity gap on the four counts is reported as open: this
unit closed the harness's half of row 101b's finding and left the Help's half exactly where row
101b left it.

### D-730 — PUB-001e: the citations in shipped source get their own gate, and the tree's wrong numbers go with it

D-728 closed by naming what it left behind rather than by claiming it: «HS-018's gate resolves the register's
citations against the tree, and nothing yet does that for the ones in `src/`, which is why this drift survived
PUB-001's landing. Booked as PUB-001e.» This unit pays that debt with a gate, not with a cleaner comment.

`docs/qa/tools/v26-help-parity-audit/src-citation-coverage.mjs` walks `src/`, takes every carrier that holds a
`pages.txt:` line citation — a docstring, a `#` run, or a citation shipped as a string constant, the third shape
being `HELP_VENDOR_CITATION = "docs/reference/help/engineering-v26/pages.txt:40240-40241"` — and resolves each
citation the way the corpus is actually numbered. The numbering is the whole difficulty, and it is measured rather
than assumed: `docs/reference/help/engineering-v26/pages.txt` splits into 43090 lines on LF and 43904 on
`splitlines()`, a difference of 814 form-feed characters. Every shipped citation was written against one of those
two counts, so a gate that picks the other one is not strict, it is simply wrong. On the tree this lands the scan
measures 38 files, 64 carriers, 140 citations, 83 anchored to a printed-page claim or a Help quotation and 57 not,
and the gate is GREEN only when every anchored citation resolves and the unanchored 57 are exactly the pinned
multiset in `src-citation-anchors.json`.

Four carriers failed before that green, and each one is a defect in shipped text rather than in the corpus:

- `ai_action_decision_tools.py` cited `(:584)` and `(:617)` for two facts about the approval verbs and the status
  they write. Those are line numbers of `enterprise_workbench_http.py`; aimed at Help, `:584` is a line containing
  only a carriage return and `:617` is "Assign an issue to an activity", a step of the issue procedure. Both now
  name their file: `(enterprise_workbench_http.py:584)`, `(enterprise_workbench_http.py:617)`.
- `http/project_lifecycle_routes.py` cited lines 16700 to 16701 of the engineering Help corpus for the step it
  quotes as "Choose Tools, Issue Navigator". Measured on LF, those two lines are the empty lines *under* that step;
  the step is `docs/reference/help/engineering-v26/pages.txt:16699`.
  A citation that lands on empty lines is the exact failure class the LF/form-feed split manufactures, and it is
  what `cite-lands-on-a-blank-line` exists to refuse.
- `project_schedule_settings_repository.py` said the Calculations-tab passage is printed p.13 of 79 at lines 39727
  to 39736 of the engineering Help corpus. The block containing line 39727 runs from the footer "Page 13 of 79" at
  `:39693` to the footer "Page 14 of 79" at `:39748`, so the sentence — "Link Planned or Budget and At Completion
  for not started
  activities" — is on printed page 14, and the claim now says 14.
- `project_website.py` wrote "the Graphics step (`:22839`) and the Reports step (`:22841`) of printed p.3 of 5".
  A page claim resolves against its nearest citation, so `:22841` was verifiable and `:22839` carried a claim no
  rule could check. The carrier means both steps to hold the page, and the corpus foots the block that way —
  "Page 3 of 5" at `:22887` over `:22833-:22887` — so the text now says `(:22839, printed p.3 of 5)` and
  `(:22841, printed p.3 of 5)`. This is the repair D-728 describes as the difference between a note and a claim.

Two scanner blind spots and one design flaw came out of the same runs, and they are recorded because a gate that
silently under-reads is worse than no gate: a fenced code block inside a docstring ended the carrier search, so a
citation written after the sample was never judged, and citations written as constants were not carriers at all.
Both are fixed, and `tests/test_src_citation_coverage.py` judges a module whose Help numbers are constants,
demanding `cite-lands-on-a-blank-line` and `cite-out-of-range` when they are aimed wrong. The ratchet's first shape
pinned a carrier's *address*, which meant an unrelated commit one line above a carrier reported a growth and a
shrink for a citation nobody touched; ids are citation identities compared as multisets now, which also keeps a
citation legitimately named twice — three files do that today — from collapsing into one pin.

**Where the Help is silent, with the inference named (rule 3).** The Help has nothing to say about how our own
comments cite it, so the inference is the gate's: a citation is a claim about a line, and a claim that cannot be
resolved is a defect even when its prose is right. The 57 unanchored citations are therefore *pinned and reported*,
not judged — anchoring them is each future carrier's job, and the ratchet makes skipping that job visible.

**What does not move.** No matrix row changes: row 129 stays `WIRED_WRITE` for D-728's reasons — the per-element
scheme customizer (PUB-001d), the publish-directory divergence D-706, and the browser leg — and this unit touches
none of them. No witness is booked: every number above is a measurement CI re-runs against the tree, and the 17
legs are assertions with named findings, not an absence of failure.

---

### D-733 — HS-029: Help v26 is silent on how a witness waits for a paint, so every wait in these two harnesses carries an explicit budget and records its cost

**The question.** `layout-selector-v26` and `progress-history-v26` are booked VERIFIED
`15+0-15` and `8+0-8` against run **51867366648**, and both were green on the runner again on the
unmodified `5f254473c` (runs **52024837400** and **52024847097**). On this workstation the same two
harnesses, byte-identical to that commit, each failed twice in the same scenario: layout at 03 with
`WAIT_TIMEOUT: layout catalogue` 26 s after the wait began (elapsed 102.8 s and 167.3 s), progress at
07 with `ASSERTION_FAILED: activity row A140 is missing` (156.7 s and 159.1 s). The unit opened on a
premise of run-to-run non-determinism and the untouched instrument did not show it: identical bytes
agreed with themselves and disagreed with the runner. The variance was real, but it lived one edit later
- the first repaired state, run twice on one worktree, split across scenarios - so the premise was
narrowed to what the pairs actually proved: a harness that samples between paints cannot tell a slow
paint from an absent one, and it says nothing at all about which. That narrowed claim, not the original,
is what decided the repair.

**What Help says.** Nothing about waiting. Measured over
`docs/reference/help/engineering-v26/pages.txt` (43,090 lines): `layout menu` 0 mentions,
`stored layout` 0, `progress history` 0, against `Save As` 15 and `out-of-sequence` 9. Ch. 7 documents
the layout surface at printed pp. 324, 328 and 329 and Ch. 2 the Layout Toolbar at p. 92; no page says
how long a menu may take to fill, and none describes a progress-history panel's paint order at all. The
register rule stated at the top of this file therefore governs: say the Help is silent, name the
inference, continue.

**The inference, and why it is not a verdict.** A budget is the harness's own tolerance for a host, and
an assertion is the product's promise. Only the second one belongs to Help. So the repair moved the
first and left the second byte-for-byte alone: `readProgress` now takes the row count its caller is
about to assert, so the wait cannot pass on an empty tree; `selectActivity` waits for its row instead
of sampling after a fixed sleep; the layout menu gets one bounded re-press, because a reload rebuilds
the bar and a press can land before its delegated listener exists; and the scenario tails wait for the
product's own closed state instead of `sleep(300)`, because a close that lands after the next press is
what made a catalogue wait unfillable. Each of those costs is written into the artifact, on the rule row
101c established: a red that names a recorded number is bookable, a bare `WAIT_TIMEOUT` is not.

**The measurement, round by round.** Every number below came from a run, not from a reasoning step.

| instrument state | local identical-byte pair | witness on the runner |
| --- | --- | --- |
| `5f254473c` (both) | layout 2/2 red at 03, progress 2/2 red at 07 | green twice: 52024837400, 52024847097 |
| + budgets, records, count-aware read (`931be8615`) | progress 8/8 then 8/8; layout red at 03 (65 s) then red at 14 (61 s) | run 52027395602: layout `15/15`, progress `8/8` |
| + catalogue timeout diagnosis (`03982462e`) | layout 15/15 then red at 05 (`60045 ms`, 0 options, `menuHidden=true`) | run 52030448587: layout `15/15`, progress `8/8` |
| + settled menu close (`9df6dff65`) | layout `15/15` then `15/15` - the first clean identical-byte pair this host has produced for this harness | run 52031449466: layout `15/15`, progress `8/8` |

Where the non-determinism actually appeared was the next state. The round-1 worktree, run twice before
it was committed as `931be8615`, put progress red at 07 with `ASSERTION_FAILED: fa history 0` (elapsed
121.2 s) and red at 03 with `ASSERTION_FAILED: events ` (elapsed 94.6 s) - two different scenarios and
two different messages on one set of bytes - and the committed head then went `8/8` and `8/8`. Same
instrument, three outcomes: the repairs removed the sampling that hid which paint was missing, and what
was left was a host that paints at its own speed. Every later local pair in this entry is quoted with
its scenario number for that reason.

The third row is the one that decided the last repair. The failing record said `options=0,
menuHidden=true, menuInDom=true` and no options within a further 30000 ms: the menu was not slow, it
was shut, and the harness had shut it itself with an un-awaited closing click in the previous scenario.
The runner's own numbers put the same waits at 0-2 ms, and this workstation - 85-91 % memory load,
0.68-1.17 GB free - put the progress row paint at 8139 ms where the next rep took 108 ms.

**What this unit does not claim.** It does not claim this workstation can carry these two harnesses. The
final head did go `15/15` then `15/15` locally, but a pair that is clean on one loaded host is not a
witness for another, so the attestation stays on the runner, and the rows in
`docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv` keep their existing cite because their tallies are
unchanged (`15+0-15`, `8+0-8`), not because a newer run was overlooked - the newer runs are named here
and in the delivery doc instead of churning a row that already reads true. It does not claim the product
got faster, and it does not weaken one assertion: `apps/web/e2e/harness-selectors.test.mjs` now pins 39
needles over the two harnesses (31 required, 8 forbidden) with 11
plants that each have to bite, so a future edit that drops a budget, a record or a count cannot pass
this file quietly.

**Landing.** Squash-merged into `main` as **e3f4076b0393** (PR **#2864**, single parent
**45d2c2b05abd**, the tip main had reached when the rollup went green; this line cut its branch at
**5f254473cdda**, so main itself moved 23 paths underneath this unit). `D:/Temp/row101d/land-proof-2864.py`
reads the landing and returns **ALL PASS (0 fails)**, on: `parents = 1` and that parent equal to main's tip; the
squash touching exactly the five booked paths and no other line's file; the three instrument blobs
byte-identical between the certified head and the landing head (`layout-selector-v26.mjs`
`ebf5113dc6`, `progress-history-v26.mjs` `b49d898f52`, `harness-selectors.test.mjs` `977f576449`), as is
the delivery doc (`3b25147c6c`); the register as the only non-equal blob because main had appended its
own rows to it, which is proved innocent three ways - the whole `### D-730` block is byte-equal to the
certified one (66 lines), the count composes, `2710 = 2641 + 69` there and `12087 = 12010 + 77` in the
delivery doc, and all 16 lines main had added to the register are still present; the whole-tree diff
`certified..landing` equal to exactly main's own 23 moved paths; the marker scan finding no unfilled
booking token and the line regime CR-free in the blob as this repo stores markdown, the last two with
planted-marker and planted-CR controls that both bite.

**The certificate had to be retaken, and why.** `apps/web/e2e/preview-e2e.mjs` - imported by both
harnesses, so inside their boot read set - is one of main's 23 moves. Instrument-blob identity on this
unit's own three files therefore does not carry the `9df6dff65` witness across the merge; the two
harnesses were re-dispatched against the landing sha on the throwaway ref `line4/land-confirm-2864`, run
**52036694496**, which reads `verdict=GREEN status=passed scenarios=15 pass=15 fail=0` for layout-selector-v26 and `scenarios=8 pass=8 fail=0` for progress-history-v26 with `gitHead=testedCodeSha=e3f4076b0393`. Locally, the pin suite on
the merged tree (`node --test apps/web/e2e/harness-selectors.test.mjs`) reports
**66 tests, 66 pass, 0 fail**. The `docs/workspace/evidence/{layout-selector-v26,progress-history-v26}-2026-12-27`
screenshot trees this unit's local pairs produced and the `D:/Temp/row101d` scratch were then removed,
and the merged branch deleted from the remote; the durable pointers are the run ids booked above, not a
committed artifact.

**Renumbered, and why.** This row landed in **#2864** as `D-730`, and main later put line 3's own
row under the same number, so `c709e45a1b73` carried two `### D-730` headings at register lines
2634 and 2692. The pair is still there on `0ff667ab96ec`, on those same two lines, so a citation by
number does not resolve. The other row is line 3's `PUB-001e` booking, cited from its own
`docs/workspace/evidence/line3-pub001e-src-cites-2026-12-27/witness.md:4`; this line does not
rewrite another line's booking, so this row yields the number.

**Why D-733, not the number this row vacates.** `D-731` is not free: **#2850** registers `ADM-004p`
as `### D-731` and cites that number on 38 added lines across 18 files, 17 of them outside the
register and 13 under `src/`, `apps/` or `tests/` - `p6_code_api.py`, `privilege_gates.py`,
`workspace-code-dictionary.ts`, `test_adm004p_global_codes_wire.py` among them - with its reasons
numbered `D-731 1` to `D-731 5`. A second row on that number would break another line's shipped
citations, not just a heading. Line 3 saw the same race and wrote it down: its `D-732` row says it
yielded `D-731` to this PR *and* to **#2850** at once, which leaves the collision open between two
other lines instead of solving it. Census on this merge base: main carries 62 `### D-` headings, 61
distinct, spanning D-401 to D-732 with `D-730` the only duplicate; `git grep D-733` over
`origin/main` returns nothing; and of the five other recent open PRs (#2869, #2866, #2862, #2850,
#2783) only **#2850** touches this register and none of them mentions `D-733`. This row therefore
takes **D-733**, the next number above every claim in flight.

Only this heading and this line's own citation move. `git grep -n D-730` over `origin/main` returns
six lines - the two headings, the inline marker at register line 2767 inside this row's Landing
paragraph, `PRODUCTION_VERCEL.md:12017`, line 3's `D-732` note at register line 2833, and line 3's
own evidence file - so the delivery-doc citation is the only pointer that travels with the number,
and the `### D-730` phrase at 2767 stays as written because it names the heading the landing proof
byte-compared rather than the row this number now carries. `git grep` over `tests/`, `tools/` and
`.github/` for the `### D-` heading shape returns nothing: no gate enforces decision-number
uniqueness, which is how three lines reached one free number twice in a day. That hole is recorded
here as an open finding for the next unit, not plugged by a docs-only commit. The blank line
**#2864**'s booking had eaten in front of the `---` divider - a `---` under a text line renders as
a level-two heading, not a rule - is blank again on `0ff667ab96ec`, restored by line 3's own
append, so this commit carries no seam change and touches no other line's bytes.

### D-732 — PWRC-20: the legend witness now reports the read that produced its own value

PWRC-19 said the next artifact would have to describe the red instead of the red being argued about. Run
52028346353, dispatched on the landed `3a6c6ae13`, is that artifact, and it is the third identical failure —
51898904977 on `b68d3eb0d`, 51929978959 on `e04129086`, this one on `3a6c6ae13`, each `passed 0 / failed 1` at
`project-website-v26.mjs:407` through `assertLegend` `:271`. Its payload is measured: `groups: 1`,
`legendOuter: "<legend>Graphics</legend>"`, `legendNodes: ["3:\"Graphics\""]`,
`legends: ["General","Topics","Graphics","Reports"]`, and for the served `main.bundle.js` — 6721388 bytes, status
200 — `graphicsPlural: 10` against `graphicSingular: 0`. The `preview-server.log` figure of `200 1367816` for the
same URL is the compressed length the handler logs (`src/construction_pm/preview/server.py:494-512`), ratio 4.91,
so the probe and the page read the same bytes.

That settles one question and forces another. The panel's only producer is
`apps/web/src/workspace-project-website.ts:388`, `<legend>${esc(say(locale, "Graphics", "نمودارها"))}</legend>`,
pinned in `workspace-project-website.test.ts:658`; and `grep -P "Graphic(?!s)"` over the tree, excluding the Help
corpus, returns this harness's own regex and two copies of the brand SVG — `src/` returns nothing. So D-728's tail
claim that «the value comes from the served page rather than from a string anyone wrote» is withdrawn rather than
repeated: at diagnosis time the page holds the plural and the bundle holds no singular. What is left unmeasured is
the distance between the settled read and the value that read returned — and three dispatches failing at one
assertion in one first scenario is not the shape of a race, which misses on some runs.

PWRC-20 therefore instruments the read instead of the page, and softens nothing. `dialogState` now answers with
`legendHtml`, the legend's own `outerHTML` taken in the same `evaluate` as its text, for both groups;
`settledDialogState` keeps every read its rule made as `state.trace` (elapsed offset, legend, legend markup);
`assertLegend` prints the observed value, the same-read markup, the whole timeline, and the diagnosis, so the next
artifact chooses between three causes without a fourth dispatch — product paints it, the read shortens it, or
`settledDialogState` is not a settle rule and every booking that leaned on it is suspect. Scenario 01 books
`legendReads` in its pass details, so a green run keeps the proof rather than losing it. The comparison is still
`observed === expected`, the expectation is still `"Graphics"`, and the mismatch is still `assert(false, …)`.

**Where the Help is silent, with the inference named (rule 3).** Chapter 10 printed p. 3 of 5 says only
"Click the Graphics tab and specify which activity or tracking layouts to include as graphical reports in the
Web site." (`docs/reference/help/engineering-v26/pages.txt:22839-22840`, inside the block footed "Page 3 of 5" at
`:22887`) — the Help names the tab, never its caption's grammar, so how our witness should prove a caption is
entirely our inference: that the observable is the painted label and that the harness must be able to distinguish
its own read from the page it read.

**What does not move.** Ledger row 86 stays at six scenarios (HS-024: a red artifact books nothing), matrix line 129
keeps `WIRED_WRITE` for D-728's three reasons, and PUB-001b's owed browser leg stays owed. Evidence:
`tests/test_pwrc20_legend_trace.py` — 9 legs, `9 passed in 6.89s`, running the module's real rule against a
scripted page with an export seam, including two planted flaws (`no-record` → 1 read, `instant-settle` → 2 reads)
that the settle leg must and does refuse; `preflight-witness-hooks.mjs` on this harness reports 24/24 attr names,
19/20 attr=value — the pre-existing `value="admin"`, painted by `src/construction_pm/preview/server.py:988-990`
outside the scan root — 1/1 command ids, 3/3 api routes; `line5-closure-census.mjs` GREEN with its control suite
refusing all 9 planted falsifications. Pack
`docs/workspace/evidence/line3-pwrc20-legend-read-trace-2026-12-27/witness.md`.

**Number, and why it moved.** This row was written as `D-731` against `a32c03d42`, when main's highest was
`D-730`. Three open units then reached for the same free number at once: **#2868** renumbers line 4's
HS-029 row to `D-731`, **#2850** registers ADM-004p as `D-731`, and this row was the third. Rather than
re-letter another line's booking, this row yields to both and takes `D-732`, the next number above every
claim now in flight; `git grep -E "D-73[23]"` over `origin/main` and over the diffs of #2868, #2866, #2862
and #2850 returns nothing, so the number is free on both counts. The row's substance was measured under the
old label and no citation in it points at a decision number, so nothing but this heading and the pack's
pointer moved.

### D-734 — PWRC-21: the witness was rewriting the labels it read, in four harnesses, on purpose nobody chose

PWRC-20's instrument ran and answered the question it was built to answer. Run 52045090589, dispatched on the
landed `0ff667ab9`, is `status=failed`, `passed 0 / failed 1` in scenario 01 with
`gitHead=testedCodeSha=0ff667ab96eca914acf00c688c0f9527b44e9a3b`, `capturedAt=2026-12-27T02:35:55.670Z`, empty
`exceptions`/`consoleErrors`/`apiFailures`, and a payload holding both halves of the contradiction at once:
`observed="Graphic"` beside `legendHtml="<legend>Graphics</legend>"`, and the two settle reads — `ms` 0 and 200
— agreeing on `"Graphic"` and `"Report"` while each of them carried the plural markup in the same reply. That is
D-732's second branch firing on the first run able to fire it: *the read pipeline shortens the value, and the
harness is the defect*. It also retires the reading D-728's tail and D-732's first paragraph argued around,
because the product had never been wrong; the witness had been rewriting what it painted.

The mechanism is in `dialogState`, whose page script is built inside a template literal. A template literal
resolves escapes before the page sees a character. `\s` is not an escape JavaScript defines, so the page receives
the bare letter `s` and runs `/s+/g` — which deletes the letter, not the whitespace. Measured against the shipped
text, that turns `Graphics` into `Graphic`, `Reports` into `Report`, and `Risk Register 3 row(s)` into
`Ri k Regi ter` + newline + `3 row( )`; the newline surviving is the tell, because a collapse that collapses
nothing is exactly what the pre-repair read was. Five reads in that one template carried the single backslash
(`apps/web/e2e/project-website-v26.mjs:169`, and the same shape at `:179`, `:187`, `:195`, `:198`), and the two
reads that `settledDialogState` compares used the same broken script, which is why a settle rule could not catch
it and why three dispatches looked like a page defect rather than one.

The same shape sat in three other witnesses, and the scans say so rather than the memory of it: `dictionary-codes-v26.mjs:235`
reached the page as `/maxs*length/i` and `:236` as a pattern delimited by four backspace characters, so scenario
09's absent-control counts could only ever come out 0 — an absence recorded without looking; `top-down-estimation-v26.mjs:1443`
lost the class from its gate and could never match `: —`, so the wait returned on its first poll;
`preview-e2e.mjs:708` rewrote every `s` in the risk row it reads back. All four files are repaired (12 escapes
across them), and the repaired forms now match the eight the same harness already wrote correctly at
`project-website-v26.mjs:144`, `:156` and `:161`.

**What ships so this cannot come back quietly.** Nothing about the answers looked broken — they were trimmed
strings that still read like labels — and no check could have seen it because nothing parsed these files. The new
block in `apps/web/e2e/harness-selectors.test.mjs` walks a template the way the engine does (escapes, `${}`
nesting, nested backticks), judges only the segments the page receives verbatim, and convicts a
regular-expression escape that resolution removes (`s S d D w W p P` lose the backslash outright, `b` survives as
U+0008 rather than a word boundary, all measured letter by letter). Over the corpus it walks 3,880 evaluated
templates in 175 harness sources: 12 convictions on `origin/main`, 0 on this tree. Inside `${}` nothing is eaten —
those characters are Node's own code, where `/\\s+/g` is a regex literal written the ordinary way — so the scan
does not convict the idiom it exists to protect. The legs under it are behavioural: they resolve the shipped
template's raw text the way Node does, run it against a fake host on the CDP contract `nav-flyout.test.mjs`
already uses, and require the pre-repair read to reproduce run 52045090589's mangled values from the bytes in the
file. A red is reproduced there rather than quoted, and an unmapped selector throws, so a future read cannot pass
by being ignored.

**Where the Help is silent, with the inference named (rule 3).** Chapter 10 printed p. 3 of 5 says only
"Click the Graphics tab and specify which activity or tracking layouts to include as graphical reports in the
Web site." (`docs/reference/help/engineering-v26/pages.txt:22839-22840`, the same block D-732 cites), so the Help
names the tab and its caption and never a word about how a witness reads one. That leaves the standard entirely as
our inference: a witness proves a caption by reading the painted label, and a harness that rewrites the label it
is reading is a defect in the instrument, not a finding about the product. The inference is what makes this unit
a harness repair rather than a product change — no byte under `apps/web/src` moves here, and
`workspace-project-website.ts:388` still paints `<legend>Graphics</legend>`.

**What does not move.** Ledger row 86 still books six scenarios: HS-024's rule holds and this artifact is red, so
the row re-books only off the green witness this fix earns, which is dispatched on the landed sha. Matrix line 129
keeps `WIRED_WRITE`, section 2.1 gains no row (no requirement row changes status — the same call PWRC-20 made at
D-732), PUB-001b's owed browser leg stays owed, and `project-website-v26.mjs` still ends with a bare
`await main();` so the export seam `tests/test_pwrc20_legend_trace.py` rewrites keeps working. The three
collateral harnesses change their reads and no assertion in them is softened: dictionary-codes still expects
absent controls to be absent, top-down still waits for a painted value, and preview-e2e still reads the risk row
back.

**Gates on this tree.** `node --test apps/web/e2e/harness-selectors.test.mjs` 71 tests / 71 pass / 0 fail — five
legs more than the 66 the landed tree printed; `tests/test_pwrc20_legend_trace.py` 9 passed, unchanged; `node
--check` clean on all four repaired harnesses; `preflight-witness-hooks.mjs` per file gives the identical stale
profile on the `origin/main` copy and on the repaired one (project-website 1, preview-e2e 122, dictionary-codes
1, top-down 4), so no read this unit repaired added a selector and none lost one; `line5-closure-census.mjs`
GREEN with `LINE5_CENSUS_CONTROL=1` refusing all 9 planted falsifications; `register-run-claims.mjs --check`
reports `14 claims, 0 rows refusing` with `0 unresolvable` on this tree, and the five e2e node suites besides
`harness-selectors` give 61 tests / 61 pass. The doc gates this row rides on — evidence citations, run claims,
Help quote pairing, matrix row shape, src citation coverage — are 54 passed, and the census/boot/coverage trio 46.
Evidence:
`docs/workspace/evidence/line3-pwrc21-evaluate-escapes-2026-12-27/witness.md`, which carries the payload quoted
above, the corpus census, and the fake-host outputs.

**Number, and why it moved.** This row was written as `D-733`. **#2868** — whose head `37ac6010e` moves line 4's
HS-029 row from its colliding `D-730` to `D-733`, above every number in flight — claimed it while this unit was
in tests, and `D-731` is already #2850's booking for ADM-004p. Rather than re-letter another line's booking, this
row yields and takes `D-734`: `git grep -E "D-73[45]"` over `origin/main` (`cd1cf7edc`) and over the diffs of
#2868, #2850, #2866 and #2862 returns nothing, so the number is free on both counts, and `D-735` is held for
PUB-001d, the next unit on this line. The substance was measured under the old label and no citation here points
at a decision number but D-732's, which is cited by its real id.

### D-735 — PUB-001d: the Display Properties dialog edits one scheme element at a time, and Save As keeps that element's lines

Chapter 10's *Customize a Project Website* is a per-element procedure, not a per-scheme one
(`docs/reference/help/engineering-v26/pages.txt:22897-22909`, printed pp.4-5 of 5). Step 2 is
"Click the General tab, then click Edit Scheme." (`:22899`); step 4 is "Click a splash screen element to select
it, or choose an element from the item selector (see image below), then customize it in the fields at the top of
the dialog box." (`:22901-22902`); step 6 says the same for the Main tab (`:22904-22905`); step 7 is
"Click Save As to save the modified scheme. Use the existing scheme name to replace the old scheme with the
modified one, or give the scheme a new name to save it as a separate project Web site scheme."
(`:22906-22908`). The two tab sections print the lines themselves — "Item: Select the item you want to
customize, or click the item in the sample area." then Color, Location, Font, Size, Color, B, I — at printed
p.167 of 187 (`:36581-36589`, Splash) and printed p.97 of 187 (`:33040-33049`, Main Form), and the dialog's own
entry, "Use the Web Site Display Properties dialog box to customize the appearance of a project Web site." /
"Scheme: Lists the project Web site schemes you defined.", is printed p.186 of 187 (`:37550-37553`), which also
prints the pair of tabs this inventory is filed under (`:37557-37559`). D-728's tail left this as the one open
Help requirement on PUB-001 (matrix line 129 said «تنها الزام باز Help: ویرایش تک‌تک عناصر»); this unit closes
it, so the publisher dialog now has all three panels the chapter walks through — Graphics (D-727), Reports
(D-728) and Display Properties.

**What ships, element by element.** `src/construction_pm/project_website.py:104-112` is the inventory — seven
items over two tabs (`WEBSITE_SCHEME_TABS` `:96`, three on the splash, four in the page body) — and
`ELEMENT_SELECTORS` `:120-128` names the node each one's customization is written onto. `ELEMENT_FIELDS`
`:136-145` is Help's eight lines in Help's printed order, `:147-151` the ranges (Size 6–96, X within
-200..1200, Y within -200..800), and `normalize_scheme_elements` `:319-360` turns a request into that map or
refuses it by name: `INVALID_WEBSITE_SCHEME_ELEMENTS` for a value that is not a mapping (`:333`, and `:342` for
one element's value), `INVALID_WEBSITE_SCHEME_ELEMENT` for a name the inventory does not know (`:338`),
`INVALID_WEBSITE_ELEMENT_FIELD`, `INVALID_WEBSITE_ELEMENT_FLAG`, and the per-line `INVALID_WEBSITE_SIZE` /
`INVALID_WEBSITE_LOCATION` / `INVALID_WEBSITE_FONT`, each carrying the element it came from — measured answers,
`INVALID_WEBSITE_SIZE {'element': 'site-name', 'field': 'size', 'min': 6, 'max': 96}` for a Size of 120, because
the dialog edits one element at a time and an operator with eight lines on screen has to be told which one is
wrong. `SchemeElementStyle.css()` `:506-523` is the declaration list and `_scheme_element_rules` `:929-946`
emits `/* scheme-element <id> */ <selectors>{<declarations>}` after the base stylesheet, so the page's own rules
stay readable and an element never painted is never styled: what the published `index.html` actually carries for
`site-name` is `header.splash h1{background:#1b3a5c;font-size:28px;font-weight:700}`, with no `color:`
declaration in it because only the first of Help's two Color lines was typed. `elements` joined `SCHEME_FIELDS`
`:218-220`, and `catalogue()` `:1518-1556` publishes the inventory, the tabs and the limits so the dialog draws
its Item field from the server rather than from a list someone typed; `project_website_routes.py:234-236`
carries the same three keys on the listing, because the Edit Scheme section is a panel of a window the operator
already opened. Storage is one additive TEXT column — `elements_json` in `project_website_persistence.py:67`,
`:111`, written by `_scheme_values` `:206-226` and read by `_scheme_elements_from_row` `:228-251`, which answers
`{}` for the row migration step 74 leaves behind, for a row whose JSON has gone unreadable, for a value that is
not an object and for an element name outside the inventory (`migrations.py:2036-2061`, `:2412-2417`), because a
corrupt element map is a reason to render the scheme's own columns, not a licence to invent styles. The client
keeps the same eight lines as a draft (`project-website-api.ts:418-447`, `:449-460`, `:501-512`), parses the
vocabulary or hands the panel no inventory (`:945-972`), and refuses the listing rather than dropping one element
from it. The dialog paints Help's panel — Item select grouped by tab, the eight lines, the limits sentence, the
rule the page will carry, and a sample area whose rows are clickable because "or click the item in the sample
area" is Help's second way to choose (`workspace-project-website.ts:308-461`, the click at `:990`, the disabled
state at `:310-314`).

**Where the Help is silent, with the inference named (rule 3).** Four places, and each is stated rather than
assumed. (1) The chapter never lists the elements, so an item is offered only when this module's own renderer
paints a node for it: `navigation` styles `nav.panes` *and* `nav.panes a` because the pane links carry their own
colour in the base stylesheet, and an element that styled only the pane would be a control that paints nothing
an operator could see change. (2) "Font: Specify a font for the selected item" (`:36585`) says nothing about how
*no* font chosen is expressed, and a `<select>` with no empty option cannot hold it: the first paint answered
`sans` for an item whose scheme stores nothing, which is a value the operator never chose being reported back as
one they did. The panel now prefixes a blank option — "(the scheme's font)" — `elementFontOptions` at
`workspace-project-website.ts:338-345`, pinned in `workspace-project-website.test.ts`. This is the only product
change the witness forced. (3) Help's two `Color:` lines carry the same label (`:36583` "Specify a color for the
selected item", `:36587` "Format the selected item"), so the pair's identity is their printed order and the
dialog's first line is `background` and its second `color`;
`tests/test_pub001d_scheme_elements.py:220` holds that reading. (4) "Location: Specify the location of a
graphical element to add to the splash page" (`:36584`) describes a canvas, and this renderer has no canvas to
drop a graphic onto: an offset moves the element's own box, in `position:relative;left/top`. The divergence
sentence in the note (`workspace-project-website.ts:580`) says exactly that, and the scenario states it as a
divergence rather than passing it off as Help's shape. Size is the one line whose unit Help never prints —
"Size: Select a size for the selected item" (`:36586`) — so the panel states the accepted range and the emitted
declaration says `px`; neither claims a typography Help did not specify.

**Two instrument legs this unit had to repair before it could see its own result, and a third its own batch
caught.** `waitForNotice` returned the
first read whose *notice* matched, and the product sets the notice before it re-reads the register
(`workspace-project-website.ts:798-816` writes `state.notice`, then awaits `load()`) while a refresh keeps the old
rows on screen (the loading paragraph only paints when nothing has ever loaded, `:219-226`) — so on a fresh
database a poll could report "Published …" over zero site rows, which is what local run 3 did at scenario 02. The
helper now returns only a state two reads 250 ms apart agree on — D-732's settle rule for labels, applied to
notices (`project-website-v26.mjs:375-400`) — and a state that never settles is a TIMEOUT rather than a quiet
pass. The same class of thing sat in `openPublisher`: `Tools ▸ Publish ▸ Project Web Site` is painted by a flyout
that opens on the frame after the submenu trigger expands and disappears again on the next repaint, so one fixed
300 ms sleep was the only thing between the read and an empty one; 4 of this unit's 7 local runs failed there.
Waiting for the row in a *separate* read turned out not to be enough either — the wait passed and the click
immediately after it still found nothing (run 6) — so the check and the click now live inside one read, under
HS-029's rule (`:157-172`): an explicit 15 s budget, and the time spent recorded in scenario 01's details as
`menuWaitMs`. Neither leg softens an expectation; both refuse louder than before.

**The static pre-flight was blind on the same harness, and it went GREEN for a stated reason.**
`preflight-witness-hooks.mjs` refused this unit's harness before any browser ran: `attr=value pairs: 26/27
resolved | STALE: value="admin"`, pointing at the login leg
`form.persona button[value="admin"]` (`project-website-v26.mjs:519-525`). The reference is live — the persona card
is served markup, not TypeScript: `preview/server.py:988-993` emits `<button type="submit" name="role"
value="{role}">` from an f-string, and the role vocabulary including `"admin"` is declared in that file
(`:668`, `:982`), so nothing in `apps/web/src` can ever contain the literal pair the checker searched for. The
rule now mirrors the interpolated-attribute one over the Python corpus — the attribute has to be emitted
interpolated *there* and the value has to exist as a quoted literal *there* — so a renamed role still reads stale
rather than matching a sentence of prose, and `HOOK_CONTROL=1` proves both halves: `value="admin"` resolves, a
fabricated `value="admin-not-a-role"` is still refused. One pair of 27 on this harness, counted rather than
swept, so the README records the measurement and not a claim about every witness. The other three pre-flight
profiles this line pins were then measured on the *same tree* with the pre-repair checker and the repaired one, so
the only variable was the rule: `preview-e2e` 122 → 113 stale, `dictionary-codes-v26` 1 → 0,
`top-down-estimation-v26` 4 → 3, and this harness 1 → 0. The twelve references it newly resolves are all served
markup: on `preview-e2e` the five persona cards `value="admin|planner|viewer|enterprise|newcomer"` plus
`name="next"`, `action="/api/session"`, `action="/preview/login"` and `href="/workbench/"` (its pairs line moves
71/186 → 80/186 while `data-action="ai-question"` stays stale), `value="admin"` on `dictionary-codes-v26` and on
this harness, and `value="labor"` on `top-down-estimation-v26`. Twelve moved and nothing else did, so that diff is
the bound on the rule — it is not a claim that the remaining 113 `preview-e2e` references are correct.

**A third instrument waited on a duration, and the rebase caught it.** Re-running this unit's gate batch on the
rebased head gave the five e2e guard suites 60/61: `a profile another process is holding open is not reported as
removed` (`apps/web/e2e/witness-teardown.test.mjs:110-162`) failed with `AssertionError: a held profile must not be counted as
reclaimed on Windows` while the same file, run alone, gave 14/14. The leg spawns a second node process to hold a
file inside an aged profile, sleeps a fixed 1 200 ms, then expects the claim rename to answer `EPERM`; polled
until the veto first appeared, that child took **4 362 ms** to boot and open the file on this host, so the probe
ran while the profile was still unheld and the rename succeeded. The same fixed-sleep class D-734 landed its guard
against, in a file this unit otherwise does not touch, and the same cure: the child now announces its `openSync`
over an IPC channel, the parent waits for that message under `HANDLE_BUDGET_MS = 15_000`, an early exit answers
`HOLDER_EXITED_BEFORE_OPEN`, running out answers `HOLDER_HANDLE_TIMEOUT`, and the elapsed wait prints as
`handleWaitMs` (571 and 723 on the two rounds that followed the repair, and 1 102 on the sixth rebase head). The leg was
re-measured on the fifth head at 1 031, on the sixth at 1 102, on the seventh at 594 and on the eighth at 862,
which is the figure block A2 prints beside the 61/61 as `handleWaitMs=862 budgetMs=15000` — all of them inside
the named 15 s
budget. `apps/web/package.json` invokes each e2e
file as its own `node --test` process, which is why CI's `web` leg never met the leg red: the failing shape was
this batch's five files in one command, and the passing shape before the repair was that same race won by chance.

That repair did not land. **#2884** took the same race on the same leg as **D-739** while block PM ran, and its
cure is a marker file rather than an IPC message: the holder writes `cubi-witness-holder-<name>.ready` after its
`openSync` returns (`apps/web/e2e/witness-teardown.test.mjs:113`), the parent polls that marker under a named
`READY_BUDGET_MS = 20_000` (:132) and refuses with `the holder never reported its open within 20000 ms, so nothing
was holding the profile` (:138) rather than grading a profile that was never held. One leg gets one readiness
condition and main landed its version first, so the twelfth replay took main's blob whole: `git diff --quiet
origin/main HEAD -- apps/web/e2e/witness-teardown.test.mjs` answers rc=0, `git log origin/main..HEAD --
apps/web/e2e/witness-teardown.test.mjs` prints nothing on this head where it printed `20afa6cfb` on the eleventh,
and that commit replays as `4ce1581de` with 6 paths and 140 insertions instead of 7 and 177 — the same commit with
the product file taken out of it. The `:110-162` above is therefore an address on the blob that leg was measured
against, which neither tree still has, and the `handleWaitMs` figures with it. They stay in this pack's log as the
diagnosis that found the race, beside D-739's independent measurement of it — 1,232-1,820 ms for the open to become
visible cold, 590-1,154 ms warm, and 6 of 10 shipped-shape trials losing the hold — rather than as the shipped
shape, and what this row books for that leg is block F1's reading of main's file on the twelfth head.

**Gates on this tree.** The batch in `logs/gates-rebase8.log` ran on the eighth rebase head `009d44e12`
(base `origin/main` `7634bb083`); block S6 measures the ninth rebase that followed it and block S7 the tenth.
Main took **#2783** while that batch was running, so the branch went a ninth time onto `af6b05089` as
`9d2648d22`, and **#2881** — `D-738`'s Landing paragraph, 30 lines of this register plus two docstring cites
corrected inside `tests/test_line_regime_needles_v26.py` — took it a tenth onto `f8b044d77` as `5f859017d`; the
ninth rebase replayed 15 commits and the tenth 16, neither with a conflict. S7 shows the ninth and tenth heads
move the same
67 paths with an empty symmetric difference and four of them carrying a different blob between them — this
register, the acceptance matrix, `witness.md` and `logs/gates-rebase8.log` — three of the four being this unit's
own restatement commit, and the register being the one path #2881 rewrote. A figure below that reads this
register, that matrix or that fence test comes from block G11, D11, S8, S8b or R9b, re-run on this text as it
lands; a figure that reads none of them is carried from the leg named, because S7 shows the blobs those legs
imported are identical across the three heads. Block G10 ran this same batch on this head a quarter of an hour
earlier and is kept in the log as a green reading rather than a booking, because this row's prose was still moving
under it while it read. Block G12 ran that batch once more after this text was committed, at `head b11aa0048` with
nothing dirty in the worktree, and read the tallies booked above: `docgate_exit=0` on 45 passed in 368.46 s, the
coverage check 5 passed in 14.10 s, the decision-number pytest 8 passed in 10.71 s, and the census, run claims,
citation coverage and heading census line-for-line as block G11 had them. What moves after G12 is this sentence, the
diffstat `zfix.py` settles and the line numbers `posfix.py` re-pins, and only the last of those three is something a
gate reads: `grep` over the five doc-gate files and the two `mjs` tools for `files changed`, `insertions(+)`,
`PR diff`, `diffstat`, `+4,` and `+5,` matches nothing in any of those seven files, because those instruments read
row shape,
quoted register text, `:NNNN` cites and claim lines rather than a diffstat sentence. A digit-only settle therefore
carries block G12's exit forward, and a re-pinned cite is carried by the same check `posfix.py` runs it against.
Main then took **#2883** (`1b8ba9c89`, the identity resources tab: 9 paths, one of them a new e2e pool file) while
block G13 ran, so the branch went an eleventh time onto it as `6e5a282b8`. Block S9 measures that replay rather than
describing it: 19 commits, no conflict, the same 67 paths on either side with an empty symmetric difference, 0 of the
67 carrying a different blob, 0 of main's 9 paths inside this branch's set, and a `git merge-tree --write-tree
origin/main` tree equal to the replayed head's own tree. Block S9v then names the one path that separates the tree
block PM scored from the tree that lands: this pack's own log, which no leg above reads a figure out of apart from
the census's line-regime check over the 67 paths, and the log has read 0 bare LF in every block since Z0. #2883
moved neither this register (3,527 lines on both bases) nor the matrix nor `tests/test_line_regime_needles_v26.py`,
so the positions every cite above was pinned against did not shift, and block G13 re-read the doc-reading legs on
the committed text at head `2af7e0678` with nothing dirty in the worktree: `docgate_exit=0` on 45 passed in 320.55 s,
the coverage check 5 passed in 27.72 s, the decision-number pytest 8 passed in 30.12 s, and the census, run claims,
citation coverage and heading census again line-for-line as blocks G11 and G12 had them.
Main then took **#2884** (`998a6efe1`) while block PM ran, and unlike #2883 the two histories collide: the 6 paths
between the bases are `apps/web/e2e/ram-instrument.test.mjs`, `apps/web/e2e/witness-control.test.mjs`,
`apps/web/e2e/witness-scan.mjs`, `apps/web/e2e/witness-teardown.test.mjs`, this register and
`docs/qa/tools/v26-help-parity-audit/register-decision-numbers.mjs`, and 1 of those 6 is a path this branch also
moves — this register, which grew 3,527 → 3,652 lines and which the replay therefore had to merge rather than copy.
Block S10 measures the twelfth replay onto it as `e674afa9c` rather than describing it: 20 commits, one conflict
(the teardown file above), this branch's set going 67 → 66 paths with `apps/web/e2e/witness-teardown.test.mjs`
dropped from it, and 1 of the 66 paths left carrying a different blob against the eleventh head — this register,
which took main's D-739 row with this unit's row still at line 3,156 and the landed heading census at 69 with a
maximum of D-739. Of what else moved, #2884 left the matrix (822 → 822 lines on the base) and
`tests/test_line_regime_needles_v26.py` (248 → 248) untouched, so the positions cited above against those two did
not shift, and grew `register-decision-numbers.mjs` 206 → 238, which is a file the repo-wide fence audit scans.
That is the boundary block F1 works to: every leg whose input moved is re-measured on this head — the five
doc-gate files, the coverage check, the decision-number tool and its pytest, the closure census, the run claims,
the citation coverage, the fence audit under all three contracts, the harness, the five e2e suites in both shapes,
the four `node --check` files and the provenance tool against a control at main's own tip — while the legs that
read only this unit's own product sources carry from the blocks named above, which S10 makes checkable by printing
main's moved set next to the branch's. Block F2 then re-read the doc-reading legs on the committed text at head
`e5220639c` with nothing dirty in the worktree - `docgate_exit=0` on 45 passed in 157.88 s, the coverage check 5
passed in 10.11 s, the decision-number pytest 8 passed in 6.63 s, and the census, run claims and citation coverage word
for word what block F1 read - the heading census likewise, at 69 headings, 69 distinct, a maximum of D-739, nothing
duplicated and nothing malformed, apart from the single figure in it that is this row's own length, the line the last
divider sits on, which is lower here purely because the register has grown since F1 read it - with the landed diff, the bare-LF census that Z1 books and
`apps/web/e2e/witness-teardown.test.mjs` equal to main's blob all unchanged - so what moves after F2 is this
sentence, the diffstat `zfix.py` settles and the cites `posfix.py` re-pins, none of which those five files read. That
is the same digit-only settle blocks G12 and G13 carried. The same block printed one figure wrong: its commit-count
leg answered 1 where `git rev-list --count` answers 0, because the leg counted the tokens of its own command rather
than reading the value, and block F2c re-runs the three commands, prints the correction beside their output and
holds it against what block S10 booked. Main then moved a
thirteenth time before this row could land: **#2885** (`371ce8b8d`) booked D-739's landing and separated that row's
heading from D-738's, 45 lines in this register and no other file. Block S11 measures the replay instead of
describing it - 24 commits, no conflict stop and no `rebase (continue)` subject in the reflog, this branch's set
steady at 66 paths with none dropped and none added, and exactly 1 of those 66 carrying a different blob against the
pre-replay head because both sides move this register. Of the inputs the booked legs read, only that register
changed, which S11 reads off the one path `git diff --name-only` prints between the two bases and prints beside the
line counts of the matrix, the fence test and `register-decision-numbers.mjs` on each of them, and `apps/web/e2e/witness-teardown.test.mjs`
still answers rc=0 against main's blob with 0 commits between the bases and this head touching it. The one positional
cite that shifts is `D-739`, which #2885 pushes a single line down and which the settle re-pins; the heading census
itself holds at 69 row headings, 69 distinct, max D-739, 0 duplicated and 0 malformed, with the lead-in paragraph
tally the only other thing that moves - 106 to 107, which is #2885's own prose arriving in D-739's row rather than
anything this row did. Main moved a fourteenth time, and this time the replay stopped: **#2886** (KB-04b) rewrote
`key-matrix-drift-provenance.mjs`, its carry TSV and `tests/test_key_matrix_check.py`, and **#2889** opened `D-740`,
grew `register-decision-numbers.mjs` 237 → 324 lines, added that tool's exceptions file, edited the run-claim and
evidence-kind JSON, extended `tests/test_register_decision_numbers.py` and filed a section 2.1 row at the head of the
acceptance matrix - the one place this branch writes that table. Block S12 measures that replay onto `ef4d11c9b` as
`2831b430d` rather than describing it: 25 commits, 16 of them arriving under a `rebase (continue)` and 9 under a plain
pick, 26 paths main moved between the bases with 0 of them under `apps/` or `src/`, 3 of those 26 inside this branch's
set, that set steady at 66 paths with none dropped and none added, and 3 of the 66 carrying a different blob against
the thirteenth head. All sixteen stops were that table row and all sixteen had the same shape - HEAD carrying
**#2889**'s new row above an earlier copy of this branch's own row while the incoming side carried that earlier copy -
and one rule stated before the replay settled each of them: keep main's row, take the incoming copy of ours whole, no
blob taken whole and no line reworded by hand. The same block corrects how the last two stop counts were got: blocks
S10 and S11 read them through `git reflog show --format=%gS`, and this git expands that specifier as the literal four
characters `%gS`, so the 0 S11 booked was not a reading of anything - S12 prints the count under the broken selector
(0 reflog lines beginning `rebase`, for any replay) beside the working lower-case spelling, and re-walking the same log
with it gives this replay 16 stops, the thirteenth 0 and the twelfth 1. Block F5 re-runs every leg whose input those
two PRs moved rather than carrying it: the five doc-gate files 45 passed in 287.33 s, the coverage-matrix check 5
passed in 13.47 s, the decision-number pytest 11 passed in 9.21 s (that file grew, which is #2889's edit and not this
row's), `register-decision-numbers.mjs --check` green at 70 row headings, 70 distinct, a maximum of D-740, nothing
duplicated and nothing malformed, with `--control` making all four plants bite on that head too, the census, the run
claims and the citation coverage line-for-line what block F1 booked apart from the row count this register grew, the
fence audit's report contract identical again at 1046 files, 1 finding, 3 claims and 0 refusing, and
`tests/test_key_matrix_check.py` at 25 passed in 265.35 s with no red assertion in it - the last being #2886's own fix
to the leg whose readings fill the provenance paragraph below, re-read there rather than inherited here. S12 prints the
reason the browser, harness, `node --check` and product-pytest legs carry rather than asserting it: those two PRs moved
no file under `apps/` or `src/`, and `apps/web/e2e/witness-teardown.test.mjs` still answers rc=0 against main's blob
with 0 commits touching it between the base and this head. Main then took **#2890** (`843c636be`, D-740's landing
paragraph: one path, this register, 38 lines filed below `D-740`'s own heading) and the branch went a fifteenth time
onto it as `9c8567ef5`, which block S13 measures rather than describes: 26 commits replayed with 0 `rebase (continue)`
entries in the window, the branch's set steady at 66 paths with none dropped or added, and exactly 1 of those 66
carrying a different blob against the pre-replay head - this register, taking #2890's prose in under this row. That
replay exists for the diffstat rather than for the prose: while the head sat on `ef4d11c9b`, `git diff origin/main HEAD`
counted #2890's 38 register lines as this branch's deletions, so the settle was about to book -126 where the replayed
head reads -88, which is the same shape of error the base-SHA clause above was written to catch, arrived nine hours
later through the other side of the same gap. Block F5c runs the legs that read this register on the head that lands:
the doc gates at 45 passed in 570.06 s, the coverage-matrix check at 5 passed in 22.18 s, the decision-number test at 11
passed in 18.90 s, `register-decision-numbers.mjs --check` and `--control` both rc=0 at 70 row headings, 70 distinct,
max D-740, 0 duplicated and 0 malformed with the same four plants biting, the run-claim check green at 141 rows, 158
citations, 136 distinct runs and 0 cited runs absent, src-citation coverage GREEN at 38 carriers and 153 cites with the
unanchored class at the pinned 57, the fence audit's report contract once more at 1046 files with the one finding its
exceptions file suppresses, and `key-matrix-drift-provenance.mjs --verify` rc=0 reading the same 64 drifted cells across
15 rows carried and 0 refreshed. What carries is decided on the same two prints rather than on assumption: S13 measures
one path moved between `ef4d11c9b` and `843c636be` - this register - and one blob moved between the fourteenth and
fifteenth heads - the same file - so every leg that reads neither runs on byte-identical inputs, which is the reason the harness, the e2e suites, the
`node --check` files and the product pytest keep F5's bookings on the fifteenth head. Block S14's 14-path list is what decides
whether they survive it, and it says they do: none of the paths main moved between `843c636be` and `fe23e4fff` is one those
legs read, so they carry to the sixteenth head on that print. The key-matrix half of the carry is the one that died,
because **#2891** (`2a4ebced6`, line5 KB-05 - 11 paths, rewriting `key-matrix-overrides.tsv` 17/17, `build-key-matrix.mjs`
235/25, `line5-closure-census.mjs` 58/2, both shapes of the keyboard matrix, and `tests/test_key_matrix_check.py`
itself by 283/1) and **#2892** (`fe23e4fff`, HS-035's `D-741` row - 4 paths, 117 lines filed in this register below
`D-740`) landed while block F5c was running, so the branch went a sixteenth time onto `fe23e4fff` as `fd9055433`. Block
S14 measures that replay: 27 `rebase (pick)` entries with 0 `rebase (continue)` and 0 conflict-bearing subjects in the
window, the set steady at 66 paths with none dropped or added, and 2 of the 66 carrying a different blob against the
pre-replay head because both sides write them - this register and the tool README (`37a10f2e1` → `4314a5c81`). Its blob
table is what says which F5 figures cannot be carried rather than which ones the author preferred to re-run: the
acceptance matrix (`4bd75530c`), the fence test (`c92c4aa5d`), the decision-number tool (`a19156c17`) and its exceptions
file (`97239abac`), the provenance tool (`826c37c87`), the run-claim JSON (`13ff0b698`) and the evidence-kind JSON
(`2cb107cca`) are one object on both bases, while the carry TSV (`f96dfb29c` → `b0e1430d0`), the matrix builder
(`fe8be1267` → `01a8c534d`), the keyboard matrix (`6d8a576f2` → `a532b46e4` as `.md`, `8b99fe74d` → `91e61206c` as
`.tsv`) and the key-matrix test (`27a3bca1b` → `3b0912c2a`, 904 lines on main) are not. Block F5d is therefore the whole
document-reading battery on the sixteenth head instead of F5c's register half: the five doc gates at 45 passed in 236.64 s,
`test_help_coverage_matrix_check.py` at 5 passed in 16.49 s, `tests/test_register_decision_numbers.py` at 11 passed in
11.44 s, the fence pytest at 12 passed in 143.59 s, `register-decision-numbers.mjs --check` and `--control` both rc=0 with
every plant biting, the closure census rc=0 at keyboard 136 / context 193 / search 52 / toolbar 139 with the register at
141 rows and line-5 verified 51 / partial 1 / zero-scenario 0, run claims rc=0 at 141 rows / 158 citations / 136 distinct
runs / 0 cited runs absent and 14 claims refusing 0 rows, citation coverage rc=0 at 38 files / 70 carriers / 153 cites /
96 anchored / 57 unanchored against a pinned 57 with nothing grown or shrunk, and the audit at rc=0 both ways over 1047
files, the extra one being #2892's new `tests/test_pr_merge_ref_drift.py`, which block F5e counts the only test-tree
addition between the two bases. Block F5e then re-reads the whole set on the committed settled text, head
`108fe8b5f` with nothing dirty in the worktree - doc gates 45 passed in 443.43 s, coverage check 5 passed in 9.11 s,
decision-number pytest 11 passed in 10.30 s, fence pytest 12 passed in 101.61 s, the census, run claims and citation
coverage unchanged at keyboard 136 / context 193 / search 52 / toolbar 139, register 141 rows, 158 citations and 153 cites
over 38 carriers, both audit contracts at the same 1047 files with the one finding suppressed, `--verify` still rc=1 over
the same 64 drifted cells across 15 rows - and reads the diffstat off the commit rather than the index as 66 paths at
+5,654/−88, which is the tree the figures in this row describe. One leg changes sign there, and this row says so instead of quoting F5: the key-matrix file
reads 2 failed and 29 passed at rc=1 in 266.53 s, 31 tests where block F5 read 25, both red legs in the provenance class
- `test_the_provenance_tool_verifies_the_committed_carry_file`, which this cell has called the base's red since block
I2, and `test_the_provenance_tool_refuses_a_carry_named_to_a_commit_this_head_cannot_reach`, which block F5e's
`git grep -c` prints already on `843c636be` as well as on `fe23e4fff`, so neither red is an assertion #2891 added; the
second is an older one that only meets a carry file of its own after #2891 regenerated it - while
`key-matrix-drift-provenance.mjs --verify` exits 1 on `PROVENANCE_UNREACHABLE_COMMIT` for `8f8e0f22b`, which the carry
file names in 15 cells. Block S15 decides whose that is on the tree that lands, in a checkout pinned to the base and by
blob identity here: none of the six files those legs read is among this branch's 66 paths, and each carries main's blob on
this head (`3b0912c2a` test, `b0e1430d0` carry, `826c37c87` provenance tool, `01a8c534d` builder, `906d7ec88` census,
`91e61206c` keyboard TSV), so the red is not this row's by construction. A detached worktree pinned to `fe23e4fff` - a tree
this row contributes nothing to, 44 of its 66 paths existing there and the other 22 being files this branch adds - prints
the same verdict: `--verify` rc=1 on `PROVENANCE_UNREACHABLE_COMMIT` for `8f8e0f22b` over the same 64 drifted cells across
15 rows with carried 64 and refreshed 0, and the file 2 failed and 29 passed in 340.85 s with those same two leg names,
the pair alone at 2 failed and 29 deselected in 61.34 s. `8f8e0f22b` is in this object store as a commit and unreachable
from HEAD, from `origin/main` and from the fifteenth head alike, and #2891's squash is the only commit between the two
bases that touches the carry file: block S14's per-PR path lists leave `fe23e4fff` with four paths - this register, the tool
README, `pr-merge-ref-drift.mjs` and its test - so the elimination that pins the authorship is printed, not assumed, and
the tool's own message calls the unreachability the signature of a squash-merge. This row inherits the state unchanged and
does not repair it: regenerating a carry file whose provenance this unit has no claim on is #2891's call, not one this
settle can make from the side, and S15 was run to attribute the two legs rather than to diagnose which assertion each one
fires. What the row does owe is the fact that **#2892**'s squash landed on main over this same red, so a green rollup on
this PR neither certifies nor condemns it - and block F5g prints why the rollup cannot see it either: `.github/workflows/ci.yml` runs `python -m pytest -q` (line 50) from an `actions/checkout@v7` step with no `fetch-depth` (line 36), so both provenance legs take the shallow early return written at `tests/test_key_matrix_check.py:490` and `:518` and are skipped rather than asserted, while the one workflow that runs the parity tools - `.github/workflows/line5-key-matrix-repro.yml` - is path-filtered to keyboard-parity inputs that none of this PR's 66 paths is (block F5g's `git diff --name-only fe23e4fff HEAD` grep returns no match) and calls `build-key-matrix.mjs --check` and the census without ever invoking `key-matrix-drift-provenance.mjs --verify` - and the blindness is not an unwritten gate: **#2891**'s KB-04b tracked the two missing steps and the `fetch-depth: 0` they need as `docs/qa/tools/v26-help-parity-audit/line5-key-matrix-repro.pending-2026-12-28.patch`, a 3,525-byte blob (`316043bc79ee`, sha256 `8270458f5859…`, materialising as 3,584 bytes in a CRLF working copy because its 59 lines gain a CR each) which block F5h prints `git apply --check` clean against the committed workflow, and left unapplied because this host's credential carries no `workflow` scope - the limit its own README section names. The cause of the two reds is therefore **#2891**'s squash naming `8f8e0f22b`, and the blindness to them is CI's shape rather than this row's; the decision is block M's, unchanged and now two steps: re-emit the carry on landed main under KEY-CARRY-01, where `--emit` has a history to derive attribution from and not inside a settle whose only claim on that file is that it read it, and take the CI half by applying that tracked patch rather than by writing a third instrument nobody asked for.
`logs/gates-rebase7.log` holds the seventh head's batch and `logs/gates-rebase5.log` the
sixth's, and either is quoted only where a figure is traced across heads rather than re-measured.
`node --test apps/web/e2e/harness-selectors.test.mjs` 71 tests / 71 pass / 0 fail
— the count D-734 booked, because this unit widened two of those legs rather than adding a third: the
collapse-read census inside them moves 8 → 13 and the fake host grows the Display Properties panel.
`node --check` clean on the harness, the guard, the teardown leg as it ships and the pre-flight, all four again at
rc=0 in block F1 on the twelfth head; `npx tsx --test
src/workspace-project-website.test.ts src/project-website-api.test.ts`, run from `apps/web/` where those two files
live, 64 tests / 64 pass; the five e2e
node suites besides `harness-selectors` 61 tests / 61 pass on the twelfth head, twice: once in one command, which
is the shape that caught the fault (block A2 on the eighth head, block F1 on this one at 61 tests / 61 pass / 0 fail),
and once one process per file as `apps/web/package.json` chains them, where block F1 reads 18, 12, 3, 14 and 14 with
every file at rc=0. The same 61/61 was read on the eighth head from this unit's variant of the teardown leg and is
read here from main's, which is the shape that ships, so the figure carries and the instrument under it changed. The
60/61 block A2 caught before the wait was named, and the pre-rebase 61/61 before that, are both read as that race
lost or won rather than as evidence. The batch still runs sequentially because that file sweeps the two profile
families in `%TEMP%`, and a second copy of itself in flight makes it report a name it cannot classify, which is an
instrument collision and not a product red; `teardown-unit.log` and `teardown-main.log` in this pack are that
observation and its control, taken on this host. The eight project-website pytest suites give 146 passed in 27.73 s on the eighth
head, block F, so the blobs they import are the blobs that land; 43 of them
new in `tests/test_pub001d_scheme_elements.py`. `preflight-witness-hooks.mjs` on this harness:
GREEN at 33/33 names, 27/27 pairs, 1/1 commands, 3/3 routes, `HOOK_CONTROL=1` ok, and the same tool on
`dictionary-codes-v26` reads 17/17 names, 8/8 pairs, 0/0 commands, 3/3 routes in the same block C.
`line5-closure-census.mjs` GREEN at `register=141 rows, line-5 verified=51 partial=1 zero-scenario=0` with
`LINE5_CENSUS_CONTROL=1` printing `CONTROL PASS: all 9 planted falsifications were refused`; the full
census line and that control line are in `logs/gates-rebase8.log` blocks D and G11, and the keyboard ledger
the census reads is 136 rows at 91 VERIFIED / 21 BLOCKED / 24 DOCUMENTED DIVERGENCE on this head against
98/10/28 on the sixth, which block D11 shows is the base's own re-stage rather than this unit's doing: the
control checkout pinned to `f8b044d77` prints the same four ledger tallies with none of this branch in it.
`register-run-claims.mjs --check` reads 141 rows / 155 citations / 135 distinct runs / 14 claims /
0 rows refusing / 0 unresolvable, and 24 non-CI evidence rows with phrase-only 21 against the baseline of 21
(block G11; block E on the eighth head read 154 / 134 / 14 / 0 / 0 with 25 non-CI rows and phrase-only 22 against
a baseline of 22, and that one each way is #2783's own re-pin of the suite register and of
`register-run-claims.json`, not anything this row wrote); `src-citation-coverage.mjs` GREEN at
153 cites / 96 anchored / 57 unanchored, pinned set unmoved, 0 broken, identical in blocks E, G10 and G11;
`tests/test_pwrc20_legend_trace.py` 9 passed in 20.32 s, block H — it greps for neither document, so S7's
identical-blob argument carries it; `tests/test_register_decision_numbers.py`, which arrives with #2876 and is
this row's own uniqueness gate, 8 passed in 11.80 s on block L and re-timed at 8 passed in 8.23 s in block
S8, because its `test_the_gate_passes_the_register_as_landed` leg reads this file at `:27`; the doc gates this
row rides on — evidence citations, src citation coverage, Help quote pairing, matrix row shape, register run
claims — 45 passed in 488.66 s at `docgate_exit=0` on the eighth head (block G, whose ram line the log prints
beside it), re-passed in block G8 on the ninth head, and re-passed at `docgate_exit=0` again on this head in
block G11 at 45 passed in 186.85 s, a timing booked from that block rather than carried from the seventh head's
block G4, which measured 45 passed in 102.52 s on that draft, or from block G10, which measured the same 45 in
215.61 s here while this paragraph was still being restated under it and is therefore kept as a green reading
rather than as the booked one
(block G11 reads this paragraph as it lands, with only three kinds of digit still to settle after it:
the diffstat `zfix.py` iterates to its own fixed point, the positional cites `posfix.py` re-pins against
`grep -n`, and the timings booked from this block — none of which any of these gates reads. Block G2 of
`logs/gates-rebase7.log` ran the same batch on an earlier draft of that paragraph and its own numbers stay in
that log rather than being quoted here); the same
five files on the sixth head measured 45 passed in 427.14 s, 45
again in 577.62 s behind a busy host and 45 in 240.92 s on their settled text, every one at exit 0, so the
tally is the measurement and the spread is the host; the census/boot/report-contract/key-matrix quartet
splits: the census, boot and report-contract files are 45 passed in 6.75 s on block I, and because #2783 adds
nine lines to the boot-contract file this row rides, block G11 runs that trio again on this text at 45 passed
in 13.27 s;
`tests/test_key_matrix_check.py` run alone is 1 failed, 23 passed in 97.71 s on block I2, the red assertion
named in the log as `test_the_provenance_tool_verifies_the_committed_carry_file` at
`tests/test_key_matrix_check.py:475`, and block G11 runs that file again on this head at 1 failed, 23 passed in
68.08 s, so the split is the measurement and the timing is the host.
The fence this base adds scores this unit's own instruments: `tests/test_line_regime_needles_v26.py` alone
gives 12 passed in 159.44 s on block S8, and `lf-needle-audit.py` reads 1046 files for one finding —
`tests/test_project_website_reports_v26.py:880`, which main's exceptions file already carries for #2855's line
and which this branch touches only to move that file's applied-step tail from 73 to 74. Block S8b runs that audit
under all three contracts on this head so no reader has to guess which one booked the number: the report run that
block S measured gives `audited 1046 files, 1 findings` at rc=0, `--check` against main's exceptions file gives 0
findings at rc=0 beside its `before exceptions: 1 findings, 1 suppressed` line, and `--check` with no exceptions
file gives rc=1 on that one finding, which is the flag this leg first passed and why block S8's audit line reads
rc=1 on the identical tally. The timing and the scope are booked from blocks S8 and S8b rather than from block S,
because #2881 rewrote three lines of that test file to correct its own two docstring cites. Block F1 runs those
same three contracts again on the twelfth head and reads the identical tally in each: `audited 1046 files, 1 findings`
at rc=0 on the report run, 0 findings at rc=0 against main's exceptions file beside its `before exceptions: 1
findings, 1 suppressed` line, and rc=1 bare on that one finding with `refusing: 1 instrument(s)`. Block F5b runs those
three again on the fourteenth head at the same three tallies, and names the one line of block F5 it replaces:
`--check --except` there answers rc=2 with nothing after it, because that flag wants the exceptions path as its argument
and the call passed the bare flag, so no file was audited; the audit tool's blob (`1f937eecb`) is one object at
`371ce8b8d`, at `ef4d11c9b` and on this head, which is what proves the interface did not move between the bases and the
script did. The provenance leg
moves further than a tally: block R9b pinned its control to `f8b044d77`, block F1 checks the tool out again at
`998a6efe1` — the base the twelfth replay landed onto, printed clean at that sha — and reads `control_verify_exit=1` and
`head_verify_exit=1` over 64 drifted cells across 15 rows on both sides, `drift identical on control and head: True`,
so the base's red is re-pinned to the new base rather than inherited from the old one. **#2886** then rewrote that tool
and its carry file, and block F5 runs it on both trees again: a checkout pinned to `ef4d11c9b` with none of this branch
in it, and this head, each exit 0 with `PROVENANCE VERIFIED` over the same `drifted cells: 64 across 15 rows; carried
64, refreshed 0` and the same four named commits, `drift identical on control and head: True` on that output too. So
the red this row spent five blocks proving was base-side has been taken out of the base by another line, and what
follows stands as the record of what the older bases showed - and of the four ways this pack first got that measurement
wrong - rather than as a live claim about `ef4d11c9b`:
The red those blocks go on to describe was not this unit's and the log proved it on the base rather than arguing it:
`key-matrix-drift-provenance.mjs --verify` exits 1 with the identical `PROVENANCE_DRIFT ...
key-matrix-overrides.tsv line 2 ... (tracked 66 lines vs derived 66)` for ENG-KEY-K013 in a checkout pinned
to `f8b044d77` with none of this branch in it -- block R9b re-runs that control on the base this branch lands
onto, with the ancestry checked in the direction that matters (`merge-base --is-ancestor 5f859017d HEAD` is
false and the merge-base is `f8b044d77`), with `normalize_scheme_elements`,
`project-website-scheme-elements` and `ELEMENT_FIELDS` absent from that tree, each `git grep -c` answering rc=1,
and with the exit taken from `node` itself; the four control lines before it each got one part of that wrong,
and the log says so -- `main_control_exit=0` in block I2 is
the exit of the `tail` that ends its subshell, not the tool's, block R7 asked the ancestry the wrong way
round and read `git grep`'s exit off `head`, and block R8 pinned `7634bb083`, which was main at the eighth
rebase rather than the tree this unit lands onto, and block R9 pointed its control at a worktree this host does
not have, so its three greps answered rc=128 and its `node` leg died on a missing module instead of measuring main.
Block R9b refuses to run unless the control checkout is sitting on `f8b044d77` with no dirty paths in it, prints
the checkout's own `git status`, and then shows both sides of the claim rather than one:
`control_verify_exit=1`, `head_verify_exit=1`, and `drift identical on control and head: True` over the whole
output the tool wrote on each side. What the tool names has changed shape as well: on the sixth head
it implicated one commit, and on this base it prints `carried prose comes from 4 commits` -- `b45b2a3a5`,
`e053b6c70`, `322631bf6` (#2850) and `a405608dd` (#2878) -- over 64 drifted cells across 15 rows, all 64
carried and none refreshed. That row sits at line 2 here where it read line 64 there, and the carry file did
not reorder to cause it: it is 65 content lines on both bases, ENG-KEY-K013 at 2-7 and ENG-KEY-K134 at 64-65 on
each, and the `(tracked 66 lines vs derived 66)` the tool prints counts the empty entry after the file's final
CRLF, so the two figures are the same measurement read two ways. What moved is what history now implies for
those rows. #2850, the commit booked on the sixth head, moved 44
lines of `docs/qa/CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.md` and the same 44 of the `.tsv` and re-emitted
neither the carry file beside them nor a note that it needed re-emitting; #2878 re-emitted 54 of that carry
file's 65 lines and 95 of the keyboard matrix and left the class standing one row over; CI cannot
see the class at all, because `.github/workflows/ci.yml:36` checks out without a `fetch-depth`, the clone
is shallow, and `tests/test_key_matrix_check.py:508-511` skips on that. This row therefore books 45 plus
23 of the quartet rather than a clean 69, and re-emitting another line's carry file is not this unit's to
do. Line endings held: 0 bare LF across every changed `.md`, `.py`, `.ts`, `.mjs`. **CI on the head this unit pushed before the rebases**, `fa286ceb9`, — run 52067609577 — came back with the
web, PostgreSQL-integration and typecheck legs green and all three python lanes red on the same three assertions,
`3 failed, 13050 passed, 32 skipped` in each: the pinned ordered applied-step tails in
`tests/test_migrations_summary_register.py`, `tests/test_migrations_summary_baseline_register.py` and
`tests/test_migrations_identity_account_columns.py` carried version `74` without this step's name, so a fresh
deployment reached one step further than the names could say. Naming `project-website-scheme-elements` in each tail
(`356f3139f`) gives 21 passed, 3 skipped in 9.50 s for the trio on the eighth head, block B3, and the raw excerpt ships as
`logs/ci-52067609577-python-legs.txt`. Main took **#2873** (its own row `D-736`) while this unit
sat open, so the branch was rebased a second time onto `50d8bfb45`; the one conflict was the two new headings
meeting at `D-734`'s tail, and both entries are kept, in numeric order. Main then took **#2874** (an identity cap
note with two new legs) and **#2875** (`D-736`'s Landing paragraph), so the branch was rebased a third time onto
`b2b8b11b6`; that rebase met no conflict, because **#2875** edits the body of `D-736` and not the heading boundary
this entry sits at. Main then took **#2850** (ADM-004p, 52 paths, its `D-731` row filed at `:2437`, 719
lines above this heading), **#2876** (HS-031: `D-737`, `register-decision-numbers.mjs`,
`tests/test_register_decision_numbers.py` and a fourth shared rule that a decision number is booked once)
and **#2877** (31 lines, one file, `D-737`'s own Landing paragraph), so the branch went a fourth time onto
`322631bf6`, a fifth onto `396046e31`, a sixth onto `81a830f90` and a seventh onto `a405608dd`; none of those
four met a conflict. The five PRs main took between the sixth base and this one are measured rather than
assumed: **#2878** (`a405608dd`, line5 KB-04, 24 paths, 54 of the 65 lines of `key-matrix-overrides.tsv`),
**#2879** (`7604a362d`, the identity KPI denominator, 6 paths), **#2880** (`7634bb083`, HS-032's line-regime
fence: 5 paths, +790/−0, of which 88 are this register, whose `D-738` heading sits at `:3398` there),
**#2783** (`af6b05089`, line 2 ACT-015, 67 paths, +20,627/−18) and **#2881** (`f8b044d77`, `D-738`'s Landing
paragraph: 2 paths, +33/−2, 30 of them this register below that same `:3398` heading and the other three two
docstring cites inside `tests/test_line_regime_needles_v26.py`). **#2878** and **#2879** touch neither this
register nor the acceptance matrix, which is why the seventh rebase was clean. **#2880** appends its row below
this one and ships the fence and its exceptions file; **#2783** does not touch this register at all but moves
the matrix by one line net — a rewrite of requirement line 56 in place plus a section 2.1 row filed below this
unit's, leaving this row at matrix line 141; and **#2881** writes below `D-738`'s heading, which sits under this
row, so this row has stayed at register `:3156` across both rebases. That is why block S6 finds exactly one of
this branch's 67 paths carrying a different blob after the ninth rebase, why block S7 finds four after the tenth
— this register, the matrix, `witness.md` and `logs/gates-rebase8.log`, three of the four moved by this unit's
own restatement commit — why block S9 finds none after the eleventh, and why block S10 finds exactly one after
the twelfth on a set that has gone to 66 paths — and why the row counts, tallies and citations that read those
files, that fence test or this register are booked from blocks G11, D11, S8, S8b and R9b rather than from block P2,
block E, block G8 or block G10, and re-read rather than carried on the twelfth head in block F1. **#2875** edits the body of `D-736`
rather than a boundary, **#2850** files its row far above this one and **#2876** and **#2877** work below
`D-736`, so what moved was the numbers a reader cites rather than the merge. The heading census on this head is
71 `### D-` entries with 0 duplicates — `D-734` at `:3073`, this row at `:3156`, `D-736` at `:3767`, `D-737` at
`:3892`, `D-738` at `:4009`, `D-739` at `:4128` and **#2889**'s `D-740` and **#2892**'s `D-741` filed below it — and that census is the
instrument reading the file rather than a hand count: block F1 runs `register-decision-numbers.mjs --check` on the
twelfth head at 69 row headings, 69 distinct, max D-739, 0 duplicated, 0 malformed, and `--control` makes all four
plants bite; block S11 reads the same check on the thirteenth head and the four tallies come back the same, the lead-in
paragraph count being the one figure in the line that moves; block F5 reads it on the fourteenth head at 70 row
headings, 70 distinct, max D-740, 0 duplicated, 0 malformed, 114 lead-in paragraphs, 0 glued, 69 of 70 headings
separated with the one flush sheltered and no stale one, the dividers where the settle puts them, and the same four
plants biting under `--control` - which is what a heading filed below this row does to a census that held at 69 for two
bases, and the reason this row's own position did not move with it; block F5c reads the same check once more on the
fifteenth head at 70 row headings, 70 distinct, max D-740, 0 duplicated and 0 malformed, with `--control` making those
same four plants bite again - which is what a paragraph filed inside a row below this one does to a census, namely
nothing to the tallies and 38 lines to the divider positions - and the positions it prints beside that are the ones the
settle re-pins below, unchanged from block F5's reading, because #2890 wrote under a heading that sits below every row
this cell cites; block F5d reads the same check a fourth time on the sixteenth head at 71 row headings, 71 distinct, max
D-741, 0 duplicated and 0 malformed, 124 lead-in paragraphs, 0 glued, 70 of 71 headings separated with the one flush
sheltered and none stale, the dividers at 4477, and `--control` making the same four plants bite - the tallies moved
because #2892 filed a row below this one and not because anything this unit wrote collided with it. Block F5e re-reads the
same two contracts on the settled text with every tally unchanged and the divider sitting at 4537 instead, the 60-line
difference being this row's own prose grown above it rather than a register edit. Block F5f re-reads the same set on the committed head `15d753520` at doc gates 45 passed in 378.62 s, coverage check 5 passed in 30.96 s and decision-number pytest 11 passed in 32.78 s, with `--check` still at 71 headings, 124 lead-in paragraphs, one sheltered flush and the divider at 4549 - seconds being all that separates F5e's readings from F5f's on the same tallies - and its audit leg printed `rc=1` for a reason that belonged to this pack's script rather than to the contract: `g23.py` launched `lf-needle-audit.py` through `node`, so the Python tool never ran and there was no report line left to quote. Block F5g re-invokes that leg through the interpreter the tool is written for and gets F5e's reading back unchanged (rc=0, 1047 files audited, 0 findings after the exception, 1 finding suppressed before it), and prints the tree equality the landing rests on beside it - `--check` at 71 headings, 124 lead-in paragraphs and the same one sheltered flush on `c923a875c` with the divider at 4550, and `--control` biting on all four plants. That equality did not survive the hour, three times: **#2893** (`cdd1f4806`) joined main while block F5h ran, which is why that block's own print reads `equal=False` with `--is-ancestor` rc=1, **#2887** (`a6bc9a525`, 58 paths of assistant contracts) joined it while block F5i ran, and **#2895** (`f42ec8ede`, 11 identity paths) joined it while block F5j ran, so that block's equality line prints `equal=False` as well. Block F5j's head line is the one print in this log that has to be read against its own timestamp: it says `merge-base a6bc9a525 == origin/main a6bc9a525`, which was true at 22:34 when the block resolved those refs, while the `merge-tree` call on the same line ran near 23:23 against an `origin/main` that had since moved to `f42ec8ede`. So the branch went a seventeenth, an eighteenth and a nineteenth time: block S16 prints the seventeenth as 33 `rebase (pick)` entries with 0 `rebase (continue)` onto `cdd1f4806`, block F5j prints the eighteenth onto `a6bc9a525` as 34 picks with 0 continues, and the nineteenth replay onto `f42ec8ede` prints 35 picks, 0 continues and 0 conflict-bearing subjects in its reflog window, which is what restores the equality this row books in landing tense. Two of block F5j's path-set prints are kept and named rather than quietly re-taken somewhere else in the pack: its `branch path set: 123 paths against the new base` line diffs the *seventeenth head* against main instead of main against the head, so the 123 counts #2893's and #2887's work as well as this branch's, and the `symmetric difference 57` beside it compares that mixed set against the set of a different pair; its `58 of them are inside this branch's set` line is the same mistake seen from the other side, because a set built from head-to-main necessarily contains main's own moved paths. Block F5k re-takes that leg on the settled head and prints it four ways - this branch's own set against `f42ec8ede`, the symmetric difference against the eighteenth head's set, #2895's moved paths intersected with it, and the commit count between the two - and prints the blob identities the carry needs: the nineteenth replay moved neither of this pack's two documents, the register staying on `6f593f5d3` and the matrix on `4c1bc9562` across it, with `tests/test_ai_action_decision_tools.py` still on `f42058478` and still three lines above main's `f646998a6`, and none of #2895's 11 paths a gate input, which is what lets blocks F5h-to-F5j's harness, e2e, tsx, migration and product readings stand on their printed identities while the five doc gates are re-run here on the text this booking settles. Two of block S16's own prints are kept as broken readings for the same reason: its register heading line came back `[]` because the script split `git show` output on CRLF after Python had translated them to LF, and its `main moved 62 paths for #2893` line counts `fe23e4fff..origin/main`, which is two landings and not the one its label names. The read-back this row promises also changed shape off **#2893**'s own rule: `refs/pull/2872/merge` is fetched and its tree printed before the squash button is pressed, because that ref prints nothing once the squash is in, and after it main's `pr-merge-ref-drift.mjs --check` is run against the landed commit with the cut point rather than the declared PR base, so the verdict on whether the tree CI scored is the tree that landed comes from the instrument this line wrote rather than from a `mergeStateStatus` line. Block M measured that on the
eighth head, whose register blob block S6 proves byte-identical to the ninth's; block G11 reads this file again
once this prose settles, and prints the register's own line count beside the heading tally. The same tool prints `NOT RE-MEASURED: decision-row-lost-from-base` under `--check`
on this head, because the worktree has no readable `--base` ref for a row a merge ate, and the pack
records that as an environment fact rather than a passed claim. Two positional citations did drift and
both are named rather than laundered.
`D-736` cites "register line 2953" for `D-734`'s sentence holding `D-735` open for this unit; #2850
moved that sentence to `:3152-3153`, so 2953 now reads inside `D-733` and the cite misses — recorded here
rather than repaired there, because that row is line 4's and nothing polices a bare register-line
cite: `tests/test_register_evidence_citations.py` passes on this tree with the miss in it. This row's
own cite of the same sentence is re-pinned above rather than copied here, because that prose is this unit's.
Every leg above ran on a head of this branch rather than being carried from an earlier one, and blocks S6 and
S7 say which head: blocks A through M measure `009d44e12` on base `7634bb083`, and the legs among them that read
no document carry to `5f859017d` because every blob they import is byte-identical across those three trees; the
fifth head's `git diff --name-only 56587f7a4 d5d20c6af` returning one file is the same argument on the older
pair. The legs that read this file, the matrix or the fence test — the census and its control, the run claims,
the citation coverage, the decision-number tool and its pytest leg, the coverage-matrix check, the key-matrix red
leg, the quartet, the fence audit and the doc gates — are re-measured in blocks G11, S8 and S8b on this settled
text, with the census run again in a checkout pinned to the landing base in block D11 and the provenance control
re-pinned in block R9b (block N measured the coverage-matrix check alone on the eighth head at 5 passed in
17.28 s, and block G11 runs it on this tree at 5 passed in 10.59 s). **#2884** then moved two of those inputs —
this register, and a tool that file's repo-wide audit scans — so block F1 reads them again on `e674afa9c` rather
than carrying them: `docgate_exit=0` on 45 passed in 251.39 s, the coverage-matrix check 5 passed in 10.45 s, the
decision-number pytest 8 passed in 10.58 s, the harness 71 tests / 71 pass / 0 fail, and the census, run claims and
citation coverage line-for-line what blocks G11, G12 and G13 booked (141 rows / 155 citations / 135 distinct runs /
14 claims / 0 refusing, 38 files / 70 carriers / 153 cites / 96 anchored / 57 unanchored with the pinned set unmoved
at 57, keyboard 136 rows at 91 VERIFIED / 21 BLOCKED / 24 DOCUMENTED DIVERGENCE). One figure does move, and it is
the one #2884 was bound to move: the heading census, which the next paragraph booked at 69 entries and a maximum of
`D-739` on the strength of block F1's run rather than block M's, and which block F5 moves to 70 entries and a maximum of
D-740 on the strength of #2889 filing that row below this one, and which block F5d moves a third time to 71 entries and a
maximum of `D-741` on the strength of #2892 filing its row below `D-740`. Block F4 then re-runs the legs that read a document on
the thirteenth head, at `docgate_exit=0` on 45 passed in 149.06 s, the coverage-matrix check 5 passed in 20.31 s and
the decision-number pytest 8 passed in 7.15 s, with the census, run claims and citation coverage line-for-line what
blocks G11 through F2 booked, the fence audit's report contract identical again at 1046 files, 1 finding, 3 claims and
0 refusing, and the heading census at 69 row headings and 69 distinct; the legs that read no document carry from block
F1, because #2885 moved no product source, test file, tool or e2e suite, and S11 prints that reason beside the path
list rather than leaving it to be inferred. Block F5 is that same leg on the fourteenth head, where two PRs did move
tools and tests: 45 passed in 287.33 s, the coverage-matrix check 5 passed in 13.47 s, the decision-number pytest 11
passed in 9.21 s, and `tests/test_key_matrix_check.py` green at 25 passed in 265.35 s with no red assertion, which is
one figure fewer the row has to explain than it carried on the thirteenth head. Block F5c is that batch's register half
again on the fifteenth head, after #2890 put 38 lines into `D-740`'s row: 45 passed in 570.06 s, the coverage-matrix
check 5 passed in 22.18 s, the decision-number pytest 11 passed in 18.90 s, `--check` and `--control` both rc=0, and the
provenance tool's `--verify` reading the same 64 drifted cells across 15 rows carried and 0 refreshed. The fifteenth head's carry held for exactly one head. Block F5d re-measures the
whole battery on the sixteenth, and three things come out of it that this row has to own rather than inherit. The
closure census is rc=0 at the same keyboard 136 / context 193 / search 52 / toolbar 139 and register 141 rows that block
F5c printed - the same figures from a different instrument, because #2891 rewrote `line5-closure-census.mjs` by 58/2
between those two trees, which is the case the tally surviving is worth printing. The audit's report contract reads 1047
files where F5c read 1046, the extra one being #2892's new `tests/test_pr_merge_ref_drift.py` walking into the scan,
with the same single finding suppressed. And the fence pytest is booked from F5d at 12 passed in 143.59 s rather than
carried from block S8, which measured that file on the tenth head. Two figures move there and are booked where they
moved: the key-matrix pytest, which F5d reads at 2 failed and 29 passed in 266.53 s against F5's 25 passed in 265.35 s on a
tree whose carry file named only commits that tree could still reach, and the provenance tool's `--verify`, which F5d reads
at rc=1 rather than the rc=0 that blocks F5 and F5c printed.
A tail-pin sweep on this head finds no assertion left behind by step 74: block K reads `len(PRODUCTION_STEPS)
== 74` pinned at `tests/test_ai_action_decision_tools.py:823` and
`tests/test_migrations_report_organizations.py:62`, the chain tail itself as `74 project-website-scheme-elements
steps 74`, and of the 31 test files this branch touches — one new, 30 modified — 21 are
`tests/test_migrations_*.py`, whose applied-step lists step 74 moves. The one file a name-based grep flags pins
step 73 by position rather than the tail — the sweep is re-run with `--exclude-dir=__pycache__` because the
first grep returned that file's own `.pyc` beside it — since `_STEP_VERSION = 73` at
`tests/integration/test_postgres_mcp_project_selection_live.py:45` is used as
`[_STEP_VERSION - 1] == _STEP_NAME` at `:166`, which is why its Postgres leg stayed green on the pushed
head. Measured with this pack staged, the PR diff is 66 files, +5,949/−88 against
`origin/main` `f42ec8ede`, and the bare-LF census over those 66 working-copy files reads 66 ok,
0 bare. The SHA that clause carried
until this sentence was written was stale in a way no measurement had surfaced: it read `f8b044d77`, the base the
tenth replay landed onto, while the counts beside it had been settled against the twelfth. Nothing in the row said so
because the settle rewrote the numbers and left the base to be re-typed, and two prints in this pack that do name it
disagreed with the clause rather than with each other - block S10's head line reads `twelfth head e674afa9c on base
998a6efe1` and block F1's reads `origin/main 998a6efe1 | merge-base 998a6efe1`. The clause now carries the base the
diff was measured against and the settle owns it next to the counts, so the fourteenth replay moved it instead of
leaving it behind, and the fifteenth proved the clause: block S13's own head line prints `origin/main 843c636be |
merge-base 843c636be`, which is the case the clause was rewritten for - base and tip one object, so the SHA it names and
the tree the counts were measured on cannot disagree - and the clause above carries that sha because the settle wrote it
there with the counts, not because anyone re-typed it. The sixteenth replay changed the settle rather than the SHA
in it: zfix now measures `git diff --cached --numstat` against `git merge-base origin/main HEAD` instead of
`origin/main`, because the tip reading is what turned #2890's 38 register lines into this branch's deletions and turned
#2891 plus #2892 into 78 files and 2,098 deletions. Block S14 prints the three readings side by side - against the
merge-base `fe23e4fff`, against `origin/main` `fe23e4fff`, and against the base this branch left, `843c636be` - as 66
files/+5,527/−88, 66/+5,527/−88 and 78/+7,537/−187, so the booked sentence names the base GitHub itself diffs against
and a later merge cannot move the number under it; the Z block prints the tip the measurement was taken at beside it. `logs/gates-rebase5.log` holds the same batch on the sixth head, `logs/gates-rebase3.log` the one on
`b2b8b11b6` and `logs/gates-rebase2.log`
the one on `50d8bfb45` — whose first pass printed nothing for the python legs because it invoked
`python` where this host's Git Bash PATH carries `py`, and whose re-pass produced them, recorded
rather than quietly corrected. None of that books a browser leg: the last witness on the line is D-734's
run 52058346108, red at scenario 06, and this unit's seven local browser runs are recorded as blocked on this host
in `docs/workspace/evidence/line3-pub001d-scheme-elements-2026-12-27/witness.md`, per HS-024.

**What does not move.** Ledger row 86 still books six scenarios: the harness now carries ten (01-07 unchanged in
intent, the new 08 and 09, and Close renumbered to 10), and HS-024 holds — a red or unrun artifact books
nothing, so the row re-books off the CI witness dispatched on this unit's landed sha, and
`scenario-register-row-sync.mjs` scores it from that artifact rather than from this paragraph. Matrix line 129
keeps its `WIRED_WRITE` status and its open owner question (publish directory); two cells of it move, because the
requirement line 1339 named as this row's only unprinted Help obligation is now built, and the row's scenario
figure reads (6 → 10). Unlike D-732 and D-734, this unit does add a section 2.1 row — it is a capability unit
whose evidence is product code, in the shape PUB-001b and PUB-001c took, and the status word in that row stays
WIRED_WRITE on purpose: the browser leg this pack cannot close on a busy host is what holds it there, along with
the publish-directory divergence D-706 kept. PUB-001b's owed browser leg stays owed.
`.github/workflows/line5-browser-witness.yml` is line 5's file and is only ever dispatched.

**Number.** `D-735`, the slot D-734's tail held open for this unit ("`D-735` is held for PUB-001d, the next unit
on this line", `:3152-3153`), with `D-733` already #2868's and `D-734` already #2871's: `git grep -o -E
"D-73[0-9]"` over `origin/main` (`d2f0fc233`) returns `D-735` exactly once, in that sentence, and no entry under
it. Main is at `fe23e4fff` by the time this row lands, and blocks S12b, S13 and S14 re-read the same grep on each base
main moved past rather than carrying it: `D-735` six times on `ef4d11c9b`, at lines 3152, 3224, 3225, 3258, 3355 and 3358,
owned one by `D-734`'s held-slot sentence, three by `D-736`'s row and two by `D-737`'s, and the same six on
`843c636be` at 3152, 3224, 3225, 3258, 3355 and 3358 again - #2890 wrote below every one of them, inside `D-740` - which
is the same census this paragraph booked against `998a6efe1`, on a base that grew 98 lines, then 38 more, then 117
more under it; block S14 re-reads the grep on `fe23e4fff` and prints the same six mention lines at 3152, 3224, 3225,
3258, 3355 and 3358 with `^### D-735` still rc=1, because #2892's row went in below `D-740` and not beside this one.
`git grep -c -E '^### D-735'` answers rc=1 with no line on main and rc=0 with a count of 1 on this head, where the
mention total is 14. So the number is still unbooked where this row lands, the six mentions are still prose about the
slot, and the eight extra ones are this row's own heading and body. That is now the condition a gate holds rather than a
hand count: block F5d reads `register-decision-numbers.mjs --check` green on the sixteenth head at 71 row headings,
71 distinct, max D-741, 0 duplicated and 0 malformed, 124 lead-in paragraphs with 0 glued and 70 of 71 headings
separated, the one flush sheltered and none stale, with `tests/test_register_decision_numbers.py` at 11 passed in 11.44 s
and the four plants biting under `--control` in the same block, and block F5e re-reads both on the committed settled
text at the same 71 headings, the same maximum and the same one sheltered flush with `tests/test_register_decision_numbers.py`
at 11 passed in 10.30 s, and block F5f re-reads the same file on the sixteenth head - two readings of one
contract on two committed trees, which is what this landing-tense condition rests on. Evidence: `docs/workspace/evidence/line3-pub001d-scheme-elements-2026-12-27/witness.md`, which carries the
seven local witness runs, the element rule as the served page prints it, the catalogue and refusal payloads read
off the running server, and the storage round-trip.

### D-736 — HS-030: a witness that stops sampling before the first write proves nothing, so leg 10's waits are named and its earliness is no longer a refusal

**The trigger, from this line's own landing.** `d2f0fc233` (#2868, two markdown files, no python
blob moved) went red on main in one job: run **52061156881**, `test (3.13)`, `1 failed, 13007
passed, 32 skipped, 17 subtests passed in 1435.78 s`, the failure at
`tests/test_mcp_project_selection_persistence.py:899` reading `AssertionError: the reader never saw
a row at all` with `assert []`. Its parent `19dfd040b` was green on the same workflow, and
`PostgreSQL Sync State Integration` plus `Client Typecheck` were green on the landing commit
itself. So the red named no product defect: it named when the runner happened to schedule nine
threads.

**What the leg actually measured.** Leg 10 races 8 writers x 30 upserts on one `(tenant, user,
grant)` and demands one whole row; the anti-tearing evidence is a reader sampling *during* that
race. The reader was a bare `for _ in range(120): store.load(...)` released by the same barrier as
the writers, with no dependence on them and no time bound. Measured with the repair in place - it
now prints its own cost - on this host: the first durable row existed at **0.389 s, 0.579 s, 0.580
s** in three runs while the reader sustained 622 loads in 2.67 s, 1028 in 1.69 s and 1547 in 3.44
s, i.e. **233-608 loads/s**. A 120-load burst therefore retires in **0.20-0.52 s**, straddling the
0.39-0.58 s at which the row first exists: the old loop could only see a row by being slower than
the write, and the margin on a quiet host is as thin as 70 ms. On a runner executing 13,008 legs it
went negative. Absence was being read as failure.

**What Help says.** Silent, measured over `docs/reference/help/engineering-v26/pages.txt` (43,090
lines): `project selection` 0 mentions; `concurren` 4, all of them multi-user project access (lines
1235, 1270) or Job Service parallelism (23566, 23656); `timeout` 4, all the product's own `Read
Timeout` query setting (30611, 30632, 30642, 30682). No page says how a witness waits for a write
it did not issue, so the rule stated at the top of this file governs: say the Help is silent, name
the inference, continue.

**The inference, and what it does not touch.** A budget belongs to the harness; the product's
promise is the single whole row. The repair bounds the reader and leaves every assertion alone.
Four names - `LEG10_WRITERS = 8`, `LEG10_SAVES = 30`, `LEG10_READER_SAMPLES = 2000`,
`LEG10_READER_WINDOW_S = 10.0` - replace the bare literals, the reader now loops while any writer
is still running *or* it has seen nothing, capped by both the sample count and the wall clock, and
it records `window_s`, `samples` and `first_hit_s` and prints them - the rule row 101d set, that a
red naming a recorded number is bookable and a bare `WAIT_TIMEOUT` is not. Assertions after the
race are unchanged and still byte-comparable to the shipped ones: `len(rows) == 1`, `rows[0][3] in
(PROJECT_A, PROJECT_B)`, `rows[0][4] in ("a-0", "b-1")`, `set(observed) <= set(pairs)`, `assert
observed`, the server reading what settled from a connection that never wrote, and the
connector-door race settling on one row.

**Controls that bite, both run.** (a) The leg plants a pair no writer ever held - a second
consent's row `(project-alpha, torn-revision)`, saved and read back through the same store - and
asserts that the very set difference the leg relies on reports exactly that one. Mutating the plant
to a colliding legal pair makes the leg fail at `assert planted not in set(pairs)` with
`AssertionError: ('project-alpha', 'a-0')` (measured at line 1003 of the mutant `tests/test_zz_mutcheck_101e.py`); the
mutant file was run once and deleted, and is not in this commit. (b) `assert clock["window_s"] <=
LEG10_READER_WINDOW_S + 1.0` fails if the leg's own wait ever outgrows the budget it declares, so
the recorded cost cannot drift silently.

**The second host-dependent leg, in the same file's neighbourhood.** The full local suite on this
worktree (`1 failed, 12533 passed, 445 skipped in 3:12:14`) produced one deterministic red that CI
never sees:
`tests/test_user_preference_register_v26.py::test_the_email_panel_omits_the_password_control_rather_than_rendering_it_empty`
died at line 498 with `ValueError: substring not found`. Cause measured: that leg reads
`apps/web/src/workspace-dialogs.ts` through `path.read_bytes().decode("utf-8")` and searches for
the LF needle `"\n}\n"`, while this worktree's copy of that file is 5,061 CRLF and 0 bare LF - the
needle exists as `"\r\n}\r\n"`. The Linux runner checks the same blob out with LF, which is why the
leg is green there. `_source` now normalises `\r\n` to `\n` at the read, so the leg claims
something about the file's text instead of about whichever checkout happens to hold it: the same 8
legs read `1 failed / 7 passed` before and `8 passed` after, on this host. Seven other test files
share that unnormalised read pattern (`test_admin_consent_notices_v26.py`,
`test_admin_preferences_limit_pages_v26.py`, `test_ai_action_decision_tools.py`,
`test_cubi_command_register_check.py`, `test_e2e_harness_register_census.py`,
`test_expense_help_basis_v26.py`, `test_help_booklet_register.py`); all of them passed in the same
full local run, so this unit changes none of them and books the census for the next.

**Number, and why D-736.** Census on `eba97bd73`, this unit's base: 63 `### D-` headings, 63
distinct, D-401..D-734, max `D-734`. `D-735` is not free in the social sense even though it is free
in the file - line 3's own `D-734` row states at register line 2953 that `D-735` is held for its
next unit, PUB-001d - and this line does not take a number another line has written down. Of the
ten most recently updated open PRs, only **#2850** adds `### D-` headings, at `D-728` and `D-731`;
none mentions `D-736`, and `git grep D-736` over `origin/main` returns nothing. The uniqueness hole
that caused this week's three collisions is still open: `git grep` over `tests/`, `tools/` and
`.github/` for the `### D-` heading shape returns nothing, and row 101e's booked gate would have
caught all three.

**What this unit does not claim.** Nothing in the product moved: `git diff --stat` against the base
is two test files. The flake is bounded, not removed - a writer that fails to commit inside the
declared 10 s window still refuses the leg, which is the intended reading now that the window is
named. The Postgres dialect is judged elsewhere
(`tests/integration/test_postgres_mcp_project_selection_live.py`, its own job, green on run
52061156881 while `test (3.13)` was red). The `Landing.` paragraph booked below this row was not in
that squash: it records the merge after the fact, and the single-parent, file-set,
blob-identity and byte-equality proofs it names are measured against `50d8bfb450de`.

**Landing.** Squash-merged into `main` as **50d8bfb450de** (PR **#2873**, head `b9878af28d0a`),
single parent **eba97bd734f4** - the tip main held when this branch was cut and the tip it still
held when the merge ran, so `git merge-base origin/main b9878af28d0a` equals the parent and the
proof's section 1e reads `main moved 0 paths since the merged base`.
`D:/Temp/row101d/land-proof-2873.py` returns **ALL PASS (0 fails)** over **68** checks. Shape:
`diff --shortstat eba97bd73..50d8bfb450` is `3 files changed, 166 insertions(+), 5 deletions(-)`,
the landed file set equals `diff(CUT..HEAD)` equals the booked set
(`docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md`, `tests/test_mcp_project_selection_persistence.py`,
`tests/test_user_preference_register_v26.py`), and all three blobs are byte-identical
certified..landing (`a93400997c`, `39a662ac19`, `9d3626851e`). Register: headings **63 to 64**, all
distinct, max `D-736`, the `### D-736` block byte-identical head..landing at **86 lines**, sitting
above a divider that keeps its blank line, no double blank inside the row. The five deleted lines
across the two test files are exactly the ones this branch rewrote - the barrier and loop headers
of leg 10 and the one-line `_source` read - and the check that says so has a planted extra loss as
its control. Scope: line 3's `### D-733 `, `### D-730 `, `### D-732 `, `### D-734 ` rows are
byte-identical pre-merge-main..landing at **10,904 / 5,129 / 4,952 / 7,611 bytes**, with truncation
and token-swap controls that both bite, and `D-735` survives as prose only - 3 mentions, 0 headings
- so the number stays line 3's. Gates on `b9878af28d0a`: all seven tracked legs green, `test
(3.11)` 23m8s, `test (3.12)` 23m53s, `test (3.13)` 26m0s under run 52071093132, `typecheck
(apps/web)` 1m18s, `(apps/client-sync)` 28s, `(apps/desktop)` 30s, `(apps/mobile)` 26s under run
52071093136. `test (3.13)` is the leg that was red on run 52061156881 and is green here on the blob
this row names, which is the whole point of the unit.

**The red this line reports instead of hiding.** All three Vercel status contexts are red on the
head: `Vercel – cubi-web-preview` carries the description `Deployment rate limited — retry in 24
hours`, and `Vercel – consttruction-pm-platform-public` and `Vercel –
consttruction-pm-platform-web` carry `Deployment failed.` with no console URL. Two facts make the
quota the cause rather than this diff. That first description is the service naming its own reason,
and `gh pr checks 2870` shows the same two contexts red on a docs-and-tests PR that merged at
05:00:58Z with `cubi-web-preview` still green - the account's budget, not a build input, decides
which of the three gets to run. And this diff moves only markdown under `docs/qa/` and two python
test files, which is the inference rather than a measurement: no TypeScript, no build config,
nothing a Next.js deployment reads. `gh api
repos/.../branches/main/protection/required_status_checks` returns **404 Branch not protected**, so
no required gate was skipped and the merge rests on the seven Actions legs. Clearing a Vercel build
limit is a billing action on the platform owner's account; this line holds no such session and
writes nothing there, so the condition is reported here and stays open, and the next line-4 landing
on this account inherits it until the window passes.

### D-737 — HS-031: three decision numbers were booked twice because nothing in the tree read the register, so the numbers get a gate and the product's own duplicates rule becomes the standard

**The trigger, read off main's own commits.** `git grep` over `tests/`, `tools/` and `.github/` for
the `^### D-` heading shape returned nothing before this unit: 63 rows, four lines, and no
instrument in the repository ever opened the file it books into. Each line censused by hand at
booking time, and a hand census only says what was true the last time someone ran it. Measured with
the new tool against main's stored blobs: `0ff667ab96ec` and `cd1cf7edc` each carry **62 headings,
61 distinct**, the duplicate being `D-730`; `eba97bd73` and `50d8bfb45` carry 63 and 64 distinct.
That is this week's collision class, still sitting in history unrefused, and `D-733` exists only
because line 3 and this line both saw `D-731` was claimed twice - #2850 registers it and cites it
on 38 lines across 18 files, 13 of them under `src/`, `apps/` or `tests/`. A collision does not
bend a heading; it breaks other lines' shipped citations.

**What Help says, and it does say something.**
`docs/reference/help/engineering-v26/pages.txt:11488-11505` (G57535-02, 9 October 2026), Chapter 5,
printed page 16 of 68, under *Renumber activity IDs in the Activity Table*: `The Duplicates dialog
box may appear after clicking OK. If it appears, type new activity IDs, as applicable, and click
OK.` and the note beneath it, `If you click Cancel in the Duplicates dialog box, no activity IDs
are renumbered, including activity IDs that are not duplicates.` So the product's own answer to an
identifier colliding with an identifier is: stop, show the collision, and refuse the whole
operation rather than silently renumber the rows that did not collide. The gate below copies that
stance - it names the duplicated number and exits 1; it never picks a free number for the author.

**Where Help is silent, with the inference named (rule 3).** Over `pages.txt` (43,089 lines):
`decision register` 0 mentions, `decision log` 0, `audit trail` 0, `uniqueness` 0, `booking` 0. The
Duplicates dialog governs activity IDs inside a project, not this repository's register. Carrying
its stance onto decision numbers is an inference about how a shared identifier surface should be
protected, stated here rather than presented as a Help mandate. Nothing in the product changed, so
no parity matrix row moves.

**The gate.** `docs/qa/tools/v26-help-parity-audit/register-decision-numbers.mjs`, four modes
(`--check`, `--base=<ref|path>`, `--register=<path>`, `--control`, plus `--json=<out>`) and four
claims: `decision-number-duplicate` (no two rows book one number), `decision-heading-malformed` (a
`### D` row heading must read `### D-<digits> ` plus a title), `decision-row-lost-from-base` (every
row the base ref carries is still present here - a squash that eats a booking is worse than a
collision), `rules-divider-shape` (one `---` above the rules heading, blank line kept above it). No
row count is pinned, deliberately: `register-evidence-kinds.json` shows what a pinned census costs,
a staleness claim and a re-pin on every future landing. The register grows on every unit, so the
gate judges shape and uniqueness and reports the census instead of flooring it.

**Controls, and the real defect.** `--control` plants one falsification per claim: 4 plants, **0
not biting**, on the shipped register (measured this session). The duplicate plant inserts a second
row above the first rather than rewriting it, because rewriting is a renumber and a renumber is
legal - which is exactly the negative control the python legs run: moving `D-730` to a free number
passes the gate, duplicating it refuses. Stronger than any plant, the gate run against main's own
stored blob `0ff667ab96ec` returns `register 62 row headings, 61 distinct, max D-732, 1 duplicated`
+ `DUPLICATE D-730` with exit code **1**. The instrument is proved against the historical defect,
not only against a fixture.

**The python legs and how they reach CI.** `tests/test_register_decision_numbers.py`, eight legs:
the landed register passes; `--control` exits 0; a planted twin refuses naming the number; a
renumber is not a collision; a row deleted against a readable base file refuses; an unreadable base
prints `NOT RE-MEASURED: decision-row-lost-from-base` and `environment fact, not a verified claim`
instead of scoring the claim clean; an eaten divider seam refuses; and the gate's heading count
must equal the python-side count on this CRLF worktree, which is HS-030's host-regime lesson aimed
back at this gate - a reader that demanded one line regime would pass here and read zero rows on
the Linux runner. Runtime: **8 passed in 10.22 s**. No workflow edit was needed: `ci.yml:50` runs
`python -m pytest -q`, which collects `tests/`, so the gate lands on every PR and on main the
moment this row does. Adjacent censuses re-run clean on the new files -
`test_e2e_harness_register_census.py`, `test_ai_action_decision_tools.py`,
`test_register_evidence_citations.py`, `test_cubi_command_register_check.py`: 77 passed, 4 skipped
in 266.36 s.

**A rule was added to the shared list, and that is disclosed.** The rules section carried three
entries. This unit appends a fourth, binding every future unit including this one: a decision
number is booked once, the tool above is the census, and a duplicate refuses the landing. Editing
the shared rules list is not this line's habit - rows are appended, rules belong to whoever wrote
them - but the collision class is exactly the kind that costs another line its citations, and the
rule is machine-enforced rather than a request, so it asks nothing of anyone that CI will not
already check.

**Number, and why D-737.** Census on this line's base `b2b8b11b6c` (#2875's squash): 64 `### D-`
headings, 64 distinct, max `D-736`. `git grep D-737` over `origin/main` returns nothing. Over the
diffs of the six most recently updated open PRs - #2875 (this line's booking), #2874, #2872, #2862,
#2850, #2783 - `D-737` appears **0** times. #2872 adds one heading, `### D-735`, the number line 3
wrote down for PUB-001d in its `D-734` row and which this line has never claimed; #2850 adds one
heading, `### D-731`, which `b2b8b11b6c` does not carry - the recent headings on `b2b8b11b6c` are
D-726, D-728, D-729, D-730, D-733, D-732, D-734, D-736, so D-731, D-735 and D-737 are each free and
each claimed by exactly one line. `D-737` is therefore free in the file and free in the queue, and
the gate this row ships is the first instrument that can say so without asking four lines to agree.

**What this unit does not claim.** CI judges one checkout, so two open PRs that both book `D-737`
are still invisible to each other until one lands - the booking-time census stays each line's duty,
and `--base` is the closest approximation the tree can offer. On a shallow checkout that base is
often unreadable, and the leg records which claim it could not re-measure rather than passing it;
giving the register-reading legs full history stays booked (row 101f's queue item, `fetch-depth:
0`). The seven other test files that read sources without normalising line endings, the `### D-`
prose-citation sweep outside the register, and the two directory-only e2e reds are all still open.
Nothing outside `docs/qa/` and `tests/` moved.

**Landing.** Squash-merged into `main` as **396046e314a8** (PR **#2876**, head `f72300311305`,
single parent **322631bf67**), proved by `land-proof-2876.py` at **77 PASS / 0 FAIL**: `3 files
changed, 456 insertions(+)` - this row 93 lines, the gate 205, the legs 158 - blob identity
`d006f54787` for `register-decision-numbers.mjs` and `58cd1326f4` for
`test_register_decision_numbers.py`, and six rows that are not this line's byte-identical
pre-merge-main..landing (`D-733` 10,904 bytes, `D-730` 12,840, `D-732` 4,952, `D-734` 7,611,
`D-736` 10,249, `D-731` 21,306). The register's own identity is not a raw blob compare here, and
saying so is the point: #2850 booked `### D-731` on main while this PR sat in CI, so the landed
blob `b1c45ec260` is checked against git's own merge of the two heads (merge tree `f52c25e885`,
path for path) while this row's 89 lines stay byte-identical branch-head..landing.

**The collision the gate met on its first live hour, and the externals.** #2850 landed at
22:57:09Z, six minutes before this row's squash at 23:03:29Z, and the booking above was written
while it was still an open PR - the class this row exists for came back inside the hour. The gate
answered it rather than being told: re-run against the landed register with a readable base it
prints `register 66 row headings, 66 distinct, max D-737, 0 duplicated, 0 malformed` plus `base
322631bf6768: 65 headings, 0 lost here`, exit 0 - the fourth claim measured instead of declared,
which is what `fetch-depth: 0` would hand every runner - and the eight legs pass on the landed tree
in **7.75 s**. Tracked legs on the pinned head: `test (3.11)`, `test (3.12)`, `test (3.13)` and
four `typecheck (apps/...)` all SUCCESS, `mergeable MERGEABLE` with `mergeStateStatus UNSTABLE`.
Externals apart, as they must be: `Vercel - cubi-web-preview` is green on this landing (`Deployment
has completed`) where D-736's had it rate-limited, while `Vercel - consttruction-pm-platform-web`
and `Vercel - consttruction-pm-platform-public` still read `Deployment failed.` with no console
URL. `required_status_checks` still answers 404 `Branch not protected`, so no required gate was
skipped, and clearing that pair is a billing action on the platform owner's account, which this
line does not hold.

### D-738 — HS-032: an instrument that reads a file through the host's line regime is refused, and
the fence reads the AST because a grep could not see HS-030's own defect

**Why this row exists.** `core.autocrlf` is set to `true` at *system* scope on this host
(`file:C:/Program Files/Git/etc/gitconfig`, with `--local` and `--worktree` unset), the repository
carries no `.gitattributes`, and `git check-attr text autocrlf` answers `unspecified` for the
register itself - so the line regime of a working file is decided by the machine, not by the tree:
CRLF in this checkout, LF on the GitHub runners, LF in the stored blobs. An instrument that reads a
file without normalising and then looks for a line boundary therefore answers a different question
depending on where it runs, and HS-030 had already paid for one:
`tests/test_user_preference_register_v26.py` before `50d8bfb45` read
`path.read_bytes().decode("utf-8")` in `_source()` and four lines later searched it with
`dialogs.index("\n}\n", start)`.

**Why a reader and not a census.** The read and the needle in that defect sit in different scopes,
two lines apart at the shortest, so the line-shaped scan behind D-736's "Seven other test files
share that unnormalised read pattern" cannot see the hazard - and cannot score it away either.
`docs/qa/tools/v26-help-parity-audit/lf-needle-audit.py` resolves the hop by AST: it collects the
regime-preserving reads structurally over `tests/` - 36 `X.read_bytes().decode(...)` call sites in
17 files, and 30 open-family reads that pass an explicit `newline=` (28 `newline=""`, 2
`newline="\n"`, both of which disable universal-newline translation) - 66 sources across 31 files,
against 401 `read_text()` calls that translate on their own. It then follows every name they bind
through helper calls, slices, joins and format to a fixpoint (28 bindings in 16 files: 18 names and
10 functions returning raw text; 58 tainted names carried), and reports three claims -
`lf-needle-on-raw-read`, `bare-lf-split-on-raw-read`, `crlf-needle-on-read`. `--check` refuses,
`--json` records, `--except` reads a named list, and `--control` plants one falsification per claim
and exits non-zero if any plant cannot bite (this run: `3 plants, 0 not biting`).
`.github/workflows/ci.yml:50` runs `python -m pytest -q`, so
`tests/test_line_regime_needles_v26.py` reaches all three python legs without a workflow edit.

**What the first run scored, and what it taught.** 1045 files under `tests/`, 6 findings - and five
of the six were not hazards, which is the part worth booking. Four are the *probe* shape,
`raw.split("\r\n" if "\r\n" in raw else "\n")`, at `tests/test_matrix_row_shape.py:97`,
`tests/test_register_decision_numbers.py:59` and `tests/test_key_matrix_chord_guard.py:197` and
`:358`: that read asks the host which separator to use, so its verdict stops depending on the host,
and refusing it would make the fence over-claim. One is a membership needle whose newline *starts*
the needle (`tests/test_key_matrix_print_family.py:153`, `f"\n{rid}\t" not in carried`): CRLF is a
CR *before* the LF, so the needle matches on either host and nothing moves. `is_regime_probe()` and
`demands_a_line_end()` encode both rules, and the legs plant each side so a rule cannot rot into an
excuse - dropping the probe (`split("\r\n")`) still refuses, and a needle that pins what precedes a
newline (`"keeps\n\n1."`) still refuses.

**The one real finding, and why this line did not rewrite it.**
`tests/test_project_website_reports_v26.py:880` - `_help_line()` =
`HELP_PATH.read_bytes().decode("utf-8", errors="replace").split("\n")[number - 1]`, which is
HS-030's shape exactly: this checkout holds `pages.txt` with CRLF endings (43,089 lines, 0 bare LF,
and the blob is 43,089 bytes smaller - one CR per line), so every piece keeps a trailing CR here
and none does on Linux. Why the verdict does not move today is measured, not assumed: its 31 call
sites take the piece whole - `.strip()`, `.lstrip()`, a membership test, or one of four
`"".join(...)` ranges at :896, :899, :919, :943 - and each needle matched against a joined range
was matched twice, against the CRLF-joined and the normalised text: True/True at :896 and :899, and
False/False at :919, whose phrase genuinely sits at lines 22869 and 22894 rather than inside the
cited 22874..22881, so a CR is not what makes that assertion hold. The file splits on LF on purpose
so the numbering matches `grep -n`. The file is not this line's - `git log -3` on `81a830f906`
names #2855 (`feat/assistant-mcp-full-capability-plugin`) and #2853 (line 3's PUB-001c) - so the
standing rule decides: recorded in `lf-needle-audit.exceptions` with the one-line repair
(`.rstrip("\r")` on the returned piece) named for its owner, never rewritten here. The fence keeps
scoring it, and a leg refuses any exception entry that no longer suppresses a real finding, so the
list cannot quietly become a permanent exemption.

**Dual-regime evidence, measured rather than assumed.** The 17 suites the earlier grep flagged were
run twice on `4e5b93964718`: once in an LF twin (`git worktree add --detach`, then `config
--worktree core.autocrlf false`, delete tracked files and `git checkout -- .`; verified `CR=0` in
the twin's register, 0 dirty paths) and once in this CRLF worktree. Both answered **308 passed, 4
skipped** - 700.15 s in the twin, 777.61 s here - and the diff of the two FAILED/ERROR sets is
empty, so no verdict moved between the two line regimes. That is the score *today*: the class is
dormant in this tree, not absent from it, which is why the fence ships instead of a one-off fix.

**What Help says.** Silent, measured over `docs/reference/help/engineering-v26/pages.txt` (43,089
lines): `line ending` 0, `end-of-line` 0, `CRLF` 0, `normali` 0, `checkout` 0, `worktree` 0,
`autocrlf` 0, and the 10 hits for `CI` are all inside the word `ASCII`. No page says which line
regime an instrument may assume, so the rule at the top of this file governs: say the Help is
silent, name the inference, continue.

**The inference, and what it does not touch.** A witness may not read a file through the host's
line regime when its verdict turns on a line boundary; it normalises at the read, or asks the host
with a probe, and one of those two is now machine-checked. This row deliberately does not change
the platform's `core.autocrlf`, does not add a `.gitattributes` - that would decide the checkout of
every other line's files from this one, which is a shared-instrument change this line will not make
unilaterally - and does not rewrite another line's instrument. Three phrasings were wrong in this
row's first draft and are corrected above: a "47 reads" figure that counted `grep` lines instead of
nodes (`grep` answers 44 lines for `read_bytes().decode` and 67 for `newline=` in `tests/`, the AST
answers 36 and 32), D-736's seven-file list paraphrased as a booking of unnormalised hazards when
that row records all seven as passing and books only the census for the next unit, and a quoted
sentence about "seven files read sources without normalising" that exists in no row. The counts
here are the structural ones, which is the same kind of correction HS-031's landing paragraph had
to make.

**Landing.** Squash-merged into `main` as **7634bb083f32** (PR **#2880**, head `d7aaabe9e4f2`),
single parent `a405608dd500` = main's tip at merge time, `5 files changed, 790 insertions(+)` and
no deletions. The rollup that authorised it was 9 green (`test (3.11)`, `(3.12)`, `(3.13)`, four
`typecheck`, `Vercel Preview Comments`, `cubi-web-preview`) and two red `Vercel - *` deployment
legs, which are the platform owner's quota/billing condition recorded as out of this line's scope:
non-required, and #2879 (`00:57:35Z`) and #2876 (`23:03:29Z`) landed with the identical pair red.
Main took two other-line PRs while this one waited - #2879 (identity, 6 paths) and #2878 (line 5's
KB-04, 24 paths) - and this PR's legs had started at `00:52:25Z`, before either landed, so CI never
scored the combination. It was built and scored here first: main `a405608dd` plus the five paths
gave the fence `1045 files, 0 findings, before exceptions: 1 findings, 1 suppressed` in 1 m 34 s,
`20 passed in 95.62 s` for the two leg files, and the gate exit 0. The same three then ran on main
at the landing: fence `3 claims, 0 refusing` in 170.77 s, `20 passed in 133.63 s`, gate `67 row
headings, 67 distinct, max D-738, 0 duplicated, 0 malformed, dividers at 3486 / base a405608dd: 66
headings, 0 lost here / 4 claims, 0 refusing` in 1.91 s. The landing proof is 40 named checks, all
pass: file set exactly the five, head..landing blob identity for each, all 30 paths main moved
byte-identical through the squash, D-737/D-736/D-733/D-730/D-732/D-734/D-731 byte-identical, 0
pre-existing register lines lost, the rules section 526 bytes untouched, 3 claims / 12 legs / 1
exception shipped, `CR=0` in every stored blob - with 10 planted mutations, each of which breaks
its own check. One booked citation has already drifted and is named rather than quietly repainted:
#2878 grew `tests/test_key_matrix_print_family.py` from 11,779 to 15,807 bytes and moved the
membership needle of P3 from `:153` to `:171`. The fence's verdict on that file did not move (still
held by `demands_a_line_end()`, still 0 findings), `tests/test_line_regime_needles_v26.py:18` and
`:181` are corrected to name both numbers in this same commit, and P3 keeps the number it was
written with. At 7634bb083 the stored register blob is 279,671 bytes with `CR=0` and checks out
here to 283,167 bytes, 3,496 CRLF, 0 bare LF - HS-032's own regime claim, holding on the file it
describes. Branch `line4/row102-lf-needle-fence-2026-12-28` deleted remote and local, worktree
detached at the landing, and this booking leaves the register at 3527 CRLF lines with 0
bare LF, row D-738 spanning 3398..3515 (the `Landing.` paragraph at
3485..3514), the divider at 3516 with its blank line kept above, widest
body line 99, 67 headings / 67 distinct / max D-738.

### D-739 — HS-033: a flat wait is not a condition and a missing dependency is not a verdict, so
the two recorded e2e conditions name what they measured

**Why this row exists.** D-737's row ended by listing what it left open, and one entry on that list
is this line's own instrument: the two directory-only e2e reds
(`docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md:3998`), alongside a RAM wrapper this line's queue
carried as red. None of the three is what its red said. `node --test e2e/witness-teardown.test.mjs`
at `f8b044d77` gave 14 tests / 13 pass / 1 fail in 1,307 ms, the leg failing with `actual:
'removed'`; `node --test e2e/witness-control.test.mjs` gave no verdict at all, because an
`ERR_MODULE_NOT_FOUND` at import time kills every leg in a file before one of them runs. The third
was never red: the RAM wrapper is 3/3 green in 472.7 s here, and the earlier failure was my own 120
s wrapper budget cutting a leg that was still measuring - a fact about the harness that ran it, not
about the instrument. Both files are real CI legs: `apps/web/package.json:17` runs `node --test`
over `e2e/witness-control.test.mjs` and `e2e/witness-teardown.test.mjs`, and
`.github/workflows/web.yml` sets `working-directory: apps/web` (:24) and runs `npm install` (:37)
before `npm test` (:43).

**The teardown leg was a readiness race, measured in both directions.** It spawns a child that
opens one file inside an aged profile, waits a flat 1,200 ms, then calls `removeTempProfile` and
requires the reason to start with `held_` on win32 - a duration standing in for a condition.
`D:/Temp/row103/measure-holder-readiness.mjs` keeps the same fixture, the same holder body and the
same product module read from the real checkout, and times the child's own sentinel written after
`openSync` returns. Cold: the open became visible 1,232-1,820 ms after spawn across 5 trials, so
the wait expired before the handle existed and 5 of 5 same-shape trials answered `removed` - the
leg asserting the Windows rename-veto branch against nothing. Warm, re-measured here
(`readiness-warm.log`): 590-1,154 ms, and 1 of 5 same-shape trials still answered `removed`, while
all 5 marker-awaited trials answered `held_EPERM` and `removed` again once the holder died. 6 of
the 10 shipped-shape trials lost the hold, which is the intermittency itself: red on a contended
runner, green here for the wrong reason.

**The repair, and the control that shows it still bites.**
`apps/web/e2e/witness-teardown.test.mjs:113` now spawns a holder that writes
`cubi-witness-holder-<name>.ready` *after* its open returns, polls for that marker up to a named
`READY_BUDGET_MS = 20_000` (:132), and refuses with `the holder never reported its open within
20000 ms, so nothing was holding the profile` (:138) - so a host where the hold never forms goes
red out loud instead of passing silently. `t.after` kills the child and removes the marker before
the profile is disposed. Measured after the change: 14 tests / 14 pass / 0 fail in 7,311.9 ms, the
repaired leg itself 561.7 ms, and the same file re-run over the final tree scored 14 tests / 14
pass / 0 fail in 11,983.1 ms - this host's spread, not the leg's. Non-vacuity:
`control-teardown-mutation.py` copies the shipped file to scratch and plants a holder that writes
the marker but opens a file *beside* the profile, so the wait is satisfied and nothing holds the
tree - mutant exit 1 (14 tests, 10 pass, 4 fail) with that leg red on its own words (`a held
profile must not be counted as reclaimed on Windows`, `actual: 'already_absent'`) and the clean
copy green on the same leg. Disclosed rather than hidden: two static legs are red in *both* scratch
copies because they resolve `vercel-preview-workspace.mjs` and the report contract relative to the
test file, so only the holder leg's verdict is comparable between a scratch copy and the checkout.

**The second condition: a declared dependency this checkout does not resolve.**
`apps/web/e2e/witness-scan.mjs` imported `typescript` at module scope while neither the repository
root nor `apps/web` resolves a `node_modules` here, so the import threw at load and thirteen legs
that need no parser were reported inside one red file. The module now resolves the parser lazily
(`createRequire(import.meta.url)` at :26 behind `parser()` at :47) and exports
`TYPESCRIPT_UNAVAILABLE` (:36), its reason and `typescriptAvailable()`;
`witness-control.test.mjs:42` binds that reason to `{ skip: ... }` on exactly the five legs that
walk the driver's AST (:128, :160, :174, :184, :192). Measured: 18 tests / 13 pass / 0 fail / 5
skipped in 1,567.7 ms, and over the final tree the same split (13 pass / 0 fail / 5 skipped) in
947.9 ms, the runner printing the reason 5 times (`# typescript-unavailable: apps/web declares
"typescript": "^5.0.0" and this checkout resolves no node_modules, so e2e/witness-scan.mjs has no
parser to walk the driver with...`), and a direct call to `scanScenarioBodies` or
`resolveIdentifierKeys` throwing `code=typescript-unavailable` while `typescriptAvailable()` is
`false`. A skip is a named condition with a subject; the 13 legs that need no parser still have to
run, and all 18 run on CI, because that runner installs the dependency.

**What repairing the booking turned up, and the gate's fifth claim.** Checking the separator style
found D-738's `**Landing.**` paragraph glued to the last wrapped line of the paragraph above it: a
script inserted it at the divider boundary, and a check that no *double* blank appeared cannot see
a *missing* one, so markdown renders the lead-in as a continuation. `scan-leadins.py` scored the
whole file rather than the one case - 91 lines open with a bold lead-in and exactly 1 of them glued
- and `measure-leadins.py` then showed the gate's first bound was too narrow to police most of the
file: 77 of the 91 fit inside 60 characters and the widest label is 91 characters (line 1385), so
`LEAD_IN` allows 100. One blank line was inserted (+1/-0) and `paragraph-lead-in-blank` became the
fifth claim of `register-decision-numbers.mjs` (+33/-1), its plant deleting the blank above the
first real lead-in. Against main as it stands the claim bites on the shipped file: `91 lead-in
paragraphs, 1 glued`, `GLUED line 3485: **Landing.** Squash-merged into`, `5 claims, 1 refusing`,
exit 1. On the branch, after the repair and this row: `--check --base=f8b044d77` -> `68
row headings, 68 distinct, max D-739, 0 duplicated, 0 malformed, 99 lead-in
paragraphs, 0 glued, dividers at 3641 / base f8b044d77: 67 headings, 0 lost here / 5
claims, 0 refusing`, exit 0, and `--control` -> 5 plants, 0 not biting, the unmutated copy refusing
0 ways, exit 0. The repair alone moved the file from 3,527 to 3,528 CRLF lines and the divider from
3,516 to 3,517.

**The RAM item, and what running it costs.** No logic changed in
`apps/web/e2e/ram-instrument.test.mjs` (+12/-0): a header paragraph now names the measured budget
so a slow host is not mistaken for a hung leg - 472,736.4 ms total, its three legs printing
198,932.9 ms for the comparison-block proof, 271,874.2 ms for the shell-side controls and both
single-guard mutants and 69.2 ms for the disclosure scan - with `assertions=17 pass=15 fail=0
skip=2` (the two skips are the Windows-only host-read pair, because this wrapper asks the
instrument for no host read), `RAM_CONTROLS verdict=PASS` and `DISCLOSURE_QUOTES quoted=18
missing=0 control=planted_mismatch_detected(1) logs=27`. Writing that header caught a false
sentence: the first draft claimed the run plants three control scripts under the bundle's `logs/`
and leaves them untracked in the checkout. Measured, the wrapper's scratch is
`mkdtempSync(os.tmpdir(), "cubi-ram-ci-")` (:43, never removed) and the instrument's replays go
under its own `ram-instr-*` (`tools/ram-instrument.test.mjs:37`, which a completed run removes at
:342); the leftover `ram-instr-D2T2X1` from the run this line cut short holds eleven of them, the
twelfth name in the source (`free-fn.sh`) being behind the host-read branch that skipped, so
nothing lands in the repository and `git status` stays clean while the 473 s runs.

**What Help says.** Measured over `docs/reference/help/engineering-v26/pages.txt` (43,089 lines),
on word boundaries: `race` 0, `races` 0, `readiness` 0, `precondition` 0, `teardown` 0, `flaky` 0,
`node_modules` 0, `typescript` 0, `vacuous` 0, `vacuity` 0. The 4 `timeout` hits are a "Read
Timeout" field in an integration dialog (:30611, :30632, :30642, :30682); the 3 `skip` hits and 1
`skipped` hit are timesheet, period-store and paste prose (:15268, :24171, :35825, :1910); the 3
`environment` hits are identity-domain prose (:24608, :24648, :38470). `budget` occurs 157 times
and every one is financial or planning - 0 lines put `budget` within 20 characters of `test`,
`leg`, `suite` or `probe`. Nothing in Help says what an instrument may assume about the host it
runs on, or how it must report a dependency it does not have, so rule 3 at the top of this file
governs: say the Help is silent, name the inference, continue.

**The inference, and what this row does not touch.** A witness may not substitute a duration for
the condition it is waiting on: it waits for the effect to become observable, under a budget it
names, and refuses out loud if the effect never appears. A leg whose dependency is absent names the
missing dependency as a condition rather than reporting a red file that contains no measurement,
and the legs that do not need it keep running. This row edits no workflow, installs no dependency,
adds no `.npmrc`, does not touch `core.autocrlf` or `.gitattributes`, and rewrites no other line's
instrument - the five `.mjs` files it edits are this line's own harness and gate, and the register
edit is one blank line plus this row. Gates over the branch: the line-regime fence `1045 files, 0
findings ... 3 claims, 0 refusing`, exit 0 with 1 finding suppressed by the named exception (3 m
39.8 s at the base, exit 0 again on the final tree), `py -I -m pytest
tests/test_register_decision_numbers.py tests/test_line_regime_needles_v26.py -q` -> `20 passed in
139.04 s` at `f8b044d77` and `20 passed in 172.25 s` over this head, exit 0, and the register gate
above - and the gate runs again once this row exists, because its own output is the row's subject:
the file then stands at 3,652 CRLF lines with 0 bare LF, row D-739 spanning 3516..3640,
the divider at 3641 with its blank kept above, widest body line 99, 68
headings / 68 distinct / max D-739, 99 lead-in paragraphs and 0 glued.

**Landing.** Squash-merged into `main` as **998a6efe1cca** (PR **#2884**, head `1336c3b1ca64`),
single parent `1b8ba9c89222` = main's tip at merge time, `6 files changed, 253 insertions(+), 11
deletions(-)`, and the booked numstat per path: +125/-0 register, +25/-2 teardown, +40/-2 scan,
+18/-6 control, +12/-0 RAM, +33/-1 gate. None of the recorded quota exception was needed for this
row - every leg was green: `test (3.11)` completed `04:46:19Z`, `test (3.13)` `04:54:19Z`, `test
(3.12)` `04:55:36Z`, four `typecheck` legs by `04:32:01Z`, `web` `04:36:08Z`, `Vercel Preview
Comments`, and the `Vercel - cubi-web-preview` deployment status `success` at `04:31:58Z`. Main
moved under the branch once, by another line: #2883 (identity resources, 9 paths) merged at
`04:34:40Z`, after all nine of this head's check runs had started at `04:30:49Z-04:31:01Z`, so CI
scored the head over `f8b044d77` while the squash landed on `1b8ba9c89`. That gap was measured
rather than argued: the branch's merge-base with the landing parent is exactly `f8b044d77`; main's
nine moved paths share none of the six this PR owns; all six of this row's blobs are byte-identical
between the cut and the landing parent, so for every path this line wrote, what CI tested is what
landed; and main's nine foreign blobs are byte-identical across the squash, so the landing carried
nothing of theirs backwards. The landing proof is 110 named checks, all pass, 18 of them planted
mutations that each break their own claim: single parent, the six-path file set, head..landing blob
identity per path, the numstat above, D-738's body intact but for its one blank line,
D-737/D-736/D-733/D-730/D-732/D-734/D-731 byte-identical, 0 pre-existing register lines lost, the
rules section 526 bytes untouched, every booked phrase of the row above present with the retracted
scratch claim absent, the teardown leg's kill -> marker-removal -> dispose order, five skips out of
eighteen legs, the RAM file comment-only with its self-citation on the line it names, the gate's
five claims at the widened 100-character bound, and `CR=0` in all six stored blobs. The three gates
ran again against main at the landing: fence `audited 1045 files, 0 findings, 3 claims, 0 refusing,
fence exit 0`, `20 passed in 185.51s, pytest exit 0`, register gate `register 68 row headings, 68
distinct, max D-739, 0 duplicated, 0 malformed, 99 lead-in paragraphs, 0 glued, dividers at 3641 /
base f8b044d7728157aeb89d9af0d6cc8b205c8a0a58: 67 headings, 0 lost here / 5 claims, 0 refusing,
gate exit 0`. Booking the row above had left its own defect, repaired in this commit: `### D-739`
went in where the blank above the divider had been, so the heading sat glued under D-738's last
body line. Measured at the landing there were 2 glued row headings - line 3516 (this row's own,
mine) and line 675, which was left exactly as it stands - and one blank line was inserted above the
first (+1/-0). The foreign one was not booked glued and is not this line's to repair: 0 glued
headings at `c303e6b3b` (#2641, the PR that created row D-613 on 2026-12-21) and at its parent, 2
at `f578b6325` (#2748, line 3, merged `03:25:58Z` 2026-12-23), which put `D-613` under a
909-character paragraph line and `D-705` under an 825-character one, and `02d48e2e1` (#2760, line
3, merged `07:15:33Z` the same day) separated `D-705` and left `D-613` glued. The gate's fifth
claim polices bold lead-in paragraphs, not `### D-` headings, so neither case moved its verdict:
that coverage gap is named here and carried as a follow-up rather than quietly closed. Branch
`line4/row103-e2e-host-conditions-2026-12-28` deleted remote and local, and this booking leaves the
register at 3,697 CRLF lines with 0 bare LF, row D-739 spanning 3517..3685
(this paragraph at 3642..3684), the divider at 3686 with its blank kept
above, widest body line 99, 68 headings / 68 distinct / max D-739,
100 lead-in paragraphs and 0 glued, and the only row heading still glued is at
675 (1 of 68).

### D-740 — HS-034: a row heading a booking glues is a shape the register gate could not see, and
now refuses

two claims, an exceptions list keyed by row number, and the shipped tool catching this line's own
defect

**Why this row exists.** #2884 booked row D-739 and its landing commit repaired one separator at a
time, because the register gate had five claims and not one of them could see the defect: the fifth
polices bold lead-in paragraphs, and a `### D-<n>` row heading is not a lead-in paragraph. Measured
on main at `998a6efe1cca` the file carried 2 glued row headings, one of them this line's own (`###
D-739`, line 3516, under D-738's last body line) and one of them line 3's (`### D-613`, line 675).
Both #2884's landing proof and #2885's booking proof printed `0 glued` in their lead-in census and
meant it: the census they ran was the lead-in census. A gate that scores what a row looks like and
misses whether the row is separated from its neighbour leaves the separation to whoever remembers
to look: #2748 shipped two glued headings on 2026-12-23 and #2760 repaired one of them, both before
this gate was in the tree (#2876 landed `2026-12-27T23:03:29Z`), while #2884 shipped one on
2026-12-28 with the gate running and printing a clean verdict, because the shape sat outside
everything it measured.

**What Help says (rule 3: named silence, then the inference).** Silent, measured over
`docs/reference/help/engineering-v26/pages.txt` at `998a6efe1cca` - 43,089 lines, 0 CR in the blob
and 43,089 CR in the checkout - which returns `decision log` 0, `decision register` 0, `blank line`
0, `Markdown` 0, `pull request` 0, `line ending` 0. The word `register` appears on 4 lines, all of
them Oracle trademark boilerplate, and `heading` on 9, all of them product column or dialog
headings. Help governs what the admin screens do; it says nothing about how a repository file is
laid out. The inference is therefore made from the register's own conventions rather than from
Help: a row is a heading plus body paragraphs wrapped at 99 columns, separated by blank lines, with
a blank line kept above the rules divider, and a heading glued under the same defect this register
already refuses for a lead-in paragraph. Measured at `371ce8b8d2` that is the shape 67 of the 68
row headings already have, the one exception being the sheltered foreign row, and it is the shape
#2885's repair restored for this row.

**What was added.** `register-decision-numbers.mjs` (+94/-7) gains two claims. `row-heading-blank`
refuses every `### D-<n>` heading whose preceding line is not blank, and
`row-heading-blank-exemption-live` refuses an exception entry that no longer shelters a real
finding, so the carve-out cannot outlive its cause and quietly shelter the next one. The new list,
`register-decision-numbers.exceptions` (+31/-0), is read relative to the tool's own directory and
is keyed by row number rather than line number, because the register grows at the bottom and a line
number would rot on the next landing; an unreadable list puts `row-heading-blank-exemption-live`
into `not_re_measured` rather than letting a missing file read as all-clear, which is HS-032's safe
direction. The verdict line now prints the census `N/M headings separated, K flush (S sheltered, T
stale)` and one `sheltered:` line per live entry, so the exception is visible in every CI run
instead of only in the list file. Three legs (+87/-1) take
`tests/test_register_decision_numbers.py` from eight to eleven: the claim refuses a glued heading,
the exception list shelters exactly the headings that are glued and no wider - comparing the
printed census against a Python-side recount of the same file - and repairing a sheltered row turns
the entry itself into a failure. The gate row in `docs/qa/tools/v26-help-parity-audit/README.md`
(+2/-1) names both claims and the exceptions file, and the tool's table gains a row for the file
itself. Two `--control` plants were added with them, one per claim, so the census cannot pass on a
mutation that no longer bites.

**The claim bites on the very defect this line shipped.** Run against main at `998a6efe1cca` -
before #2885's repair - the tool added here prints `68 row headings, 68 distinct, max D-739, 0
duplicated, 0 malformed, 99 lead-in paragraphs, 0 glued, 66/68 headings separated, 2 flush (1
sheltered, 0 stale), dividers at 3641` and `FLUSH HEADING line 3516: ### D-739 — HS-033: a flat
wait is not a con`, 7 claims, 1 refusing, exit 1. That is the same file #2884 landed and the same
heading this line booked, refused by the instrument written here, while the foreign heading is
named and sheltered rather than rewritten. Against the branch that follows #2885 the same census
reads `67/68 headings separated, 1 flush (1 sheltered, 0 stale)`, `7 claims, 0 refusing`.

**Cross-line discipline.** The one glued heading still on main belongs to line 3 and stays exactly
as it stands. The exceptions file carries the attribution that makes the exception honest rather
than convenient: 0 glued headings at `c303e6b3b` (#2641, which created row D-613 on 2026-12-21) and
at its parent; 2 at `f578b6325` (#2748, merged `03:25:58Z` 2026-12-23), which put `D-613` under a
909-character paragraph line and `D-705` under an 825-character one; `02d48e2e1` (#2760, merged
`07:15:33Z` the same day) separated `D-705` and left `D-613` glued. Clearing the entry is one blank
line (+1/-0) in line 3's own commit. This row changes no byte of D-613.

**Proved on this branch.** register gate `register 68 row headings, 68 distinct, max D-739, 0
duplicated, 0 malformed, 100 lead-in paragraphs, 0 glued, 67/68 headings separated, 1 flush (1
sheltered, 0 stale), dividers at 3686 / base 371ce8b8d2: 68 headings, 0 lost here / 7 claims, 0
refusing, gate exit 0`; `--control` `7 plants, 0 not biting; the unmutated copy refuses 0 ways,
control exit 0`; fence `audited 1045 files, 0 findings, 3 claims, 0 refusing, fence exit 0`; `11
passed in 14.01s, pytest exit 0` over `tests/test_register_decision_numbers.py`. The branch is cut
from the commit that follows #2885 on purpose. Run against `998a6efe1cca` in this checkout the same
file gives `7 failed, 4 passed in 18.37s`, and the seven failures are all scored on one refusal -
the glued `### D-739` this claim exists for - while the four that pass are exactly the legs that
plant their own defect and assert a non-zero exit, which is why they move with nothing in the file.

**Left open.** The 909-character paragraph line inside D-613's body still breaks the 99-column
convention, and nothing in this tree polices paragraph width in another line's row - recorded, not
repaired here. An exception entry is only as live as this run's file: a heading that is glued on
one branch and clean on another moves the stale/refusing verdict between them, which is the same
base-vs-head skew HS-033 booked for a CI rollup. The reverse seam is unpoliced on purpose:
`under-heading seam on main at 371ce8b8d: 5 of 68 row headings are followed by a continuation line
with no blank between, at D-721, D-722, D-727, D-738, D-739` - three of those rows belong to other
lines and two are this line's own, with the title spilling onto the next line - so a claim that
refused the shape would rewrite rows it does not own for a convention this line ships on every row
whose title runs past one line, this row's own heading included. The claim is written narrow, above
a heading only, and the wider question is recorded here rather than settled by force.

Booking this row leaves the register at 3,795 CRLF lines with 0 bare LF, row D-740 spanning
3686..3783, the divider at 3784 with its blank kept above, widest body line
99, 69 headings / 69 distinct / max D-740, 107 lead-in
paragraphs and 0 glued, this row's own heading separated by the blank above it, and the
only row heading still glued at 675 (1 of 69), which is
the sheltered one.

**Landing.** Squash-merged into `main` as **ac69e21497** (PR **#2888**, head `dee6b879a2`), single
parent `38e7549242` = main's tip at merge time, `5 files changed, 312 insertions(+), 9
deletions(-)`, booked numstat per path +98/-0 CUBI_V26_HELP_DECISION_REGISTER.md, +2/-1 README.md,
+31/-0 register-decision-numbers.exceptions, +94/-7 register-decision-numbers.mjs, +87/-1
test_register_decision_numbers.py. No recorded quota exception was needed for this row: the legs
green on the head were `test (3.11)` 06:56:05, `test (3.12)` 06:46:51, `test (3.13)` 06:46:11,
`typecheck (apps/client-sync)` 06:32:52, `typecheck (apps/desktop)` 06:32:55, `typecheck
(apps/mobile)` 06:33:09, `typecheck (apps/web)` 06:33:52, and the deployment status `Vercel –
cubi-web-preview` success at `06:33:18`. Main moved under the branch once, by another line: #2886
landed as `38e7549242` with 7 paths at `06:38:52`, after all eight of this head's check runs had
started (`06:32:24`-`06:33:19`) and after 5 of them had completed, while GitHub left the PR merge
ref at `7eb15cb10e`, whose first parent is `371ce8b8d2` - the commit this branch was cut from - so
the green rollup scored a tree that is not the tree that landed. That gap was measured rather than
argued: this branch's merge-base with the landing parent is exactly `371ce8b8d2`; four of the five
paths this PR owns are byte-identical between the head and the landing - register, gate, exceptions
list, tests - so for the file this row polices what CI tested is what landed; and the fifth, the
tool README, is the one path both lines edited, landing as +2/-1 against the landing parent, its 2
added lines present and its 1 dropped line absent. The landing proof is 64 named checks, all pass,
8 of them planted mutations that each break their own claim: single parent, the five-path file set,
the numstat above, blob identity per unmoved path, the register grown by 98 lines with 0
pre-existing lines lost, rows D-613/D-738/D-739/D-731 byte-identical, the rules section untouched,
every booked phrase of the row re-measurable, the exceptions file naming exactly one row, eleven
legs in the test file, and `CR=0` in all five stored blobs. The three gates ran again against main
at the landing: fence `audited 1045 files, 0 findings, 3 claims, 0 refusing, fence exit 0`, `11
passed in 19.27s, pytest exit 0`, register gate `register 69 row headings, 69 distinct, max D-740,
0 duplicated, 0 malformed, 107 lead-in paragraphs, 0 glued, 68/69 headings separated, 1 flush (1
sheltered, 0 stale), dividers at 3784 / base 38e7549242: 68 headings, 0 lost here / 7 claims, 0
refusing, gate exit 0`. Unlike #2885's follow-up, this landing needed no separator repair: D-740
went in with its blank line above, which is the shape the new claim refuses without, and the gate
re-run against the landing prints no `FLUSH HEADING` at all - the one sheltered entry (`D-613, line
675`) is not counted as a finding. Branch `line4/row104-register-heading-separation-2026-12-28`
deleted remote and local, and this booking leaves the register at 3,833 CRLF lines with 0
bare LF, row D-740 spanning 3686..3821 (this paragraph at
3784..3820), the divider at 3822 with its blank kept above, widest body
line 99, 69 headings / 69 distinct / max D-740, 108 lead-in
paragraphs and 0 glued, and the only row heading still glued at 675
(1 of 69).

### D-741 — HS-035: a green rollup can certify a tree that never landed, and the ref that proves it
is deleted by the merge

A `pull_request` job scores GitHub's merge ref - the head merged onto the base the PR names - while
a squash-merge lands the head onto whatever `main` is when the button is pressed. Those two bases
agree only while nobody else lands in between, and this line's three landings today fall on both
sides of it: two scored a base `main` had already left behind, one scored the base that landed.

**Why this row exists.** Two of this line's three landings today were cut from a main that had
moved by the time the button was pressed: #2884's cut is `f8b044d772` and its landing parent
`1b8ba9c892`, #2888's `371ce8b8d2` and `38e7549242`. For #2888 the clock, not the
argument, is the evidence: all 8 of its legs started between `06:32:24` and
`06:33:19` while #2886 joined main at `06:38:52`, after 5 of
them had completed and three had not, and GitHub left the merge ref at `7eb15cb10e`,
whose first parent is `371ce8b8d2` - the commit this branch was cut from - so the green rollup
scored a tree that is not the tree that landed. #2890 is the opposite case: its head was committed
at `07:25:28` and its legs started at `07:30:09`, after #2889 landed at
`07:03:19`, so the ref CI scored had `ef4d11c9b7` as its first parent and the rollup did
describe the landing. Nothing in this repository closes the gap on its own: measured at
`843c636bec`, 0 of the 10 workflow files name `refs/pull`, `merge-ref` or `CUBI_DECISION_BASE`,
and the only `CUBI_DECISION_BASE` read in the tree is the gate's own
`register-decision-numbers.mjs:291`.
A read no workflow ever sets: run in this full clone without `--base`, the gate prints
NOT RE-MEASURED: decision-row-lost-from-base
and still exits 0 - a printed gap rather than a refusal, which is the shape this row
refuses to inherit. The ref cannot be inspected afterwards either: `refs/pull/2884/merge`,
`refs/pull/2888/merge` and
`refs/pull/2890/merge` all read `gone` from the remote once their squashes landed, while
`refs/pull/<n>/head` still resolves for each.

**What Help says (rule 3: named silence, then the inference).** Silent, measured over
`docs/reference/help/engineering-v26/pages.txt` at `843c636bec` - 43,090 records, 2,904,274
bytes in the blob with 0 CR: 0 hits for `pull request`, `Pull Request`, `CI `, `continuous
integration`, `branch protection`, `status check`, `required check`, `squash`, `merge ref` and
`refs/pull`. The only near-miss is `rollup`: 7 hits, at lines
1247, 1274, 6993, 9376, 22608, 22643, 23408.
Every one of them is the product's own cross-project cost and duration roll-up, not a verdict about
a hosted check. Help governs what the application does; which tree a green
rollup vouches for is governed by rule 4 and by the owner's standing instruction of 2026-12-22 to
decide such matters without returning them, so the inference is stated here and the work continues.

**The decision.** Land nothing before its merge ref has been read, and refuse rather than downgrade
an unavailable ref to a warning. `docs/qa/tools/v26-help-parity-audit/pr-merge-ref-drift.mjs`
answers one question from local git objects - `--landed --head --base --merge-ref --check` - and
carries five claims, each one a thing that can be wrong with a landing:
`landing-is-squash`, `merge-ref-parent`, `owned-path-blob-identity`,
`shared-path-line-survival` and `base-is-ancestor`.
`--base` is the commit the branch was cut from, which the tool verifies with
`merge-base --is-ancestor`; `pull_request.base.sha` is not it and the difference is not cosmetic -
asking #2890 against its declared base `ef4d11c9b7` turns 1 owned path into
16 and turns `SAFE` into `REFUSED`. Three verdicts: `SAFE` when the scored
base is the landing parent, `EXPLAINED` when the base moved and every owned path is still
accounted for - by blob identity, or for a shared path by every added line surviving and every
dropped line being gone, after a local `merge-tree` rebuild of what CI should have scored - and
`REFUSED` otherwise. An unreadable or absent merge ref refuses, because `NOT RE-MEASURED` with exit
0 is the shape that lets an unchecked landing through, and this row exists because that shape was
already standing in the register's own gate.

**Measured with the instrument on the three landings.** #2884: `EXPLAINED` - its merge ref is
gone from the remote, so the comparison runs against a rebuild:
`commit-tree 3ce4771109 over parents (f8b044d772, 1336c3b1ca)`.
Against it the scored base `f8b044d772` is not the landing parent `1b8ba9c892`,
9 paths moved underneath, 0 owned paths differ between the scored tree and the
landing, and all 6 of 6 are blob-identical head..landing. #2888: `EXPLAINED` -
1 of 5 owned paths scored differently from what landed, and it is the
shared one, `docs/qa/tools/v26-help-parity-audit/README.md`:
`added 2/2 present, dropped 1/1 absent`: every added line survived
and every dropped line is gone, which is why this is `EXPLAINED` rather than a refusal, with the
rebuild `d1a3406a03` matching every owned path against the landing.
#2890: `SAFE` - its ref was read while the PR was open, as `1cddfab835`, and its parents are
`ef4d11c9b7` and `1124a83091`, and the landing `843c636bec` is
`1 file changed, 38 insertions(+)`.

**The instrument's own shape.** `pr-merge-ref-drift.mjs` is 14,682 bytes and 300
records in the checkout, `tests/test_pr_merge_ref_drift.py` 10,328 bytes and 209
records; both are all-CRLF, 0 bare LF in the tool and 0 in the test file, and
the audit README takes +6/-2 for the row and paragraph that document them. The nine
legs build real git objects in a `git init` under `tmp_path` - a `commit-tree` landing, a
hand-resolved combination, a merge commit passed off as a squash - a mocked repository would only
assert the mock, and they skip when `node` is absent.

**Controls that bite.** Of the nine legs, six drive a refusal and five
of those name the claim they expect to bite, which the tool prints in its `refused:` line - so a
claim that stops being able to fail fails the leg. The plant that keeps this honest is the fifth
leg, a combination git cannot build: `git merge-tree --write-tree` exits 1 there while still
printing the tree oid, so a version of this tool that read stdout and ignored status would have
certified a resolution nobody scored.
The fence is unmoved by all of it - 1,046 files audited, 0 findings,
before exceptions: 1 findings, 1 suppressed by lf-needle-audit.exceptions.

**Gates on this tree.** The register gate ran against the booked file and re-ran identically:
register 70 row headings, 70 distinct, max D-741, 0 duplicated, 0 malformed,
117 lead-in paragraphs, 0 glued, 69/70 headings separated, 1 flush (1 sheltered, 0 stale),
dividers at 3939
base `843c636bec`: 69 headings, 0 lost here / 7 claims, 0 refusing / `gate exit 0`.
The control suite: `control 7 plants, 0 not biting; the unmutated copy refuses 0 ways`,
`control exit 0`; the two pytest files together: `20 passed in 117.20s`, `pytest exit 0`.
The register stands at 3,950 CRLF records with 3,949 terminators and 0 bare LF,
70 row headings / 70 distinct / max D-741, 117 lead-in paragraphs
with 0 glued, the divider at 3939 with its blank
above, row D-741 spanning 3822..3938, widest line inside the row 99, 880 lines over
99 columns - the same count as at main, so this row adds none - and the only glued row heading
still the sheltered foreign one at 675 (1 of 70).

**What does not move.** No workflow file, no product code, no app source: this row's PR is two new
files under the audit directory and `tests/`, one README table row, and these 117
register lines. The gate and the fence keep their own census and neither exceptions list is
touched - the new legs add no finding that needs sheltering. Nothing here re-scores a parity row:
HS-035 is about how this repository lands commits, and no matrix cell reads it.

**What this row does not claim.** That CI now polices landings. It cannot: the merge ref is deleted
by the platform the moment the PR lands, so a post-merge job has no subject, and the legs CI does
run prove the claims bite rather than that any landing was checked. Nor does `EXPLAINED` mean CI
tested the landed tree - on #2888 it did not - only that the content is accounted for line by
line. Re-running the legs against the landed tree stays the caller's evidence, and the recorded
`Vercel – *` deployment quota condition is untouched by any of this.

**Landing.** Squash-merged into `main` as **fe23e4fff4** (PR **#2892**, head `aa9580e3e3`) at
`2026-12-28T10:12:54Z`, single parent `2a4ebced63` = main's tip at merge time, `4 files changed,
632 insertions(+), 2 deletions(-)`, booked numstat per path +117/-0 register, +6/-2 README.md,
+300/-0 pr-merge-ref-drift.mjs, +209/-0 test_pr_merge_ref_drift.py. All but the audit README are
blob-identical head..landing; that fourth path is the one `#2891` also edited, with +39/-0 across
the `11` paths it moved. Green on the head: `test (3.11)` done 09:59:42, `test (3.12)` 09:59:51,
`test (3.13)` 09:59:32, four typechecks done between 09:46:09 and 09:47:17, status `Vercel –
cubi-web-preview` success; the only red statuses were the two recorded non-required deployment legs
`Vercel – consttruction-pm-platform-public` and `Vercel – consttruction-pm-platform-web`, both
`Deployment failed.` - the condition the standing auto-land grant names, with no required leg red.

**The row's premise fired on its own landing.** `#2891` became main as `2a4ebced63` at 09:58:41Z,
while this PR's rollup was still running: all three Python legs completed after it, 09:59:32,
09:59:42 and 09:59:51. `refs/pull/2892/merge`, read while the PR was open and fetched again once
main had moved, is `eec05fa9c5` both times, with parents `843c636bec` and `aa9580e3e3` and tree
`3ec60fbf29` - the head's tree, not a combination of it with the new main. The platform did not
rebuild the ref, so the rollup that authorised this merge scored a tree that had nothing to do with
what landed, which is D-741's claim measured on the PR that states it. The landed tree `f0c3c55dce`
is exactly what `git merge-tree --write-tree 2a4ebced63 aa9580e3e3` writes with exit 0, so the
content is accounted for even though the scored tree was never the landed one.

**The instrument refused, and the refusal was its own.** Run against that landing, the first
version printed `refused: shared-path-line-survival, owned-path-blob-identity` and `5 claims, 2
refusing, REFUSED`, exit 1, over a per-path line that read `added 6/6 present, dropped 1/2 absent`
for the audit README. One edited line caused both refusals: `rather than quietly narrowing
coverage.` is absent as a line of the landed README and opens landed line 43 as its first 39
characters of 116, because this branch re-wrapped its own paragraph - and a test built on
`String.includes()` reads that as a line the branch failed to delete, which then makes the shared
blob look unexplained, so the second claim falls with the first. Whole-line accounting on the
landed blob says otherwise: `6 of 6` added lines present, `0 of 2` dropped lines present, `34 of
34` of `#2891`'s lines present. The proof run carries both readings, at `76 named checks and 14
planted mutations, 0 fails`.

**Repaired in this booking.** The shared-path test now builds a set of whole landed lines and asks
each added and dropped line against that set, and prints how many survive only inside a longer
line. Three legs cover it: the rewrap, which must pass; a dropped line that really does come back,
which must refuse; and an added line that lives only inside somebody else's sentence, which must
refuse. The test file now carries `12` legs. `pr-merge-ref-drift.mjs` stands at 16,037 bytes and
320 records in the checkout, 15,717 in the blob and `test_pr_merge_ref_drift.py` at 15,177 bytes
and 288 records in the checkout, 14,889 in the blob; against `fe23e4fff4` those two move +27/-7 and
+80/-1, plus +5/-2 in the audit README for the leg count and this paragraph. With the twelve legs
run against the tool as it landed, `2` of the three new ones fail (`2 failed, 10 passed`, the
rewrap and the inside-only plants) while the third passed before the repair because it always
should. Dogfooded: the repaired instrument, run unchanged against `fe23e4fff4`, prints `combined
docs/qa/tools/v26-help-parity-audit/README.md: added 6/6 present, dropped 2/2 absent (1 dropped, 0
added present only inside a longer landed line)` and `5 claims, 0 refusing, EXPLAINED`, exit 0.

**Gates, and the pair that needed naming.** The row above books `20 passed in 117.20s` for the two
pytest files. Named, that pair is `tests/test_pr_merge_ref_drift.py` with `9` legs at the landing
and `tests/test_register_decision_numbers.py` with `11`, and a fresh worktree at `fe23e4fff4` gives
`20 passed in 220.41s (0:03:40)` with exit 0 - so the booked count is the pair's own and not a leg
out, and only the wall time moves with the machine. With this repair the same pair gives `23 passed
in 184.33s (0:03:04)`. The fence: `before exceptions: 1 findings, 1 suppressed by
lf-needle-audit.exceptions`, `3 claims, 0 refusing`, `fence exit 0` - this booking shelters no new
needle and excepts no new finding. The register gate ran against the booked file and re-ran
identically: `register 70 row headings, 70 distinct, max D-741, 0 duplicated, 0 malformed, 123
lead-in paragraphs, 0 glued, 69/70 headings separated, 1 flush (1 sheltered, 0 stale), dividers at
4012 / base 843c636bec: 69 headings, 0 lost here / 7 claims, 0 refusing, gate exit 0`, and the
control suite still `control 7 plants, 0 not biting; the unmutated copy refuses 0 ways`, control
exit 0.

**What this booking leaves.** The register at 4,023 CRLF records with 4,022 terminators and 0 bare
LF, row D-741 spanning 3822..4011 with these paragraphs at 3939..4010, the divider at 4012 with its
blank above, 70 headings / 70 distinct / max D-741, 123 lead-in paragraphs with 0 glued, the only
glued row heading still the sheltered foreign one at 675 (1 of 70), and 880 lines over 99 columns -
880 at the landing, so this booking adds none - with the widest line inside the row 99.
`line4/row105-merge-ref-drift-2026-12-28` is gone remote and local, and the squash deleted the
platform's `refs/pull/2892/merge`: only `.../head` survives there, so the local copy of the merge
ref is kept on purpose as the one object that shows what CI scored. For the next row that ordering
is the lesson - the merge ref has to be fetched before the button, not after. Rule 4 applies to
this booking: its own landing is not booked separately, and the fence's no-flag exit-0 seam stays
on the record-only list.

### D-742 — HS-036: the fence that refuses host-dependent needles answered 0 when nobody told it to
refuse

**The seam.** `lf-needle-audit.py` gated its refusal behind `--check`: `main()` wrote the findings
it had just collected, then exited 1 only `if a.check and findings`. So the bare run its own usage
line invites could name a hazard it had just measured and answer green. The tree-scale pair is
taken where the seam still exists - the tree this row was cut from, `cdd1f4806d`, 1046 files under
the default targets, one hazard in it (`audited 1046 files, 1 findings: lf-needle-on-raw-read=0,
bare-lf-split-on-raw-read=1, crlf-needle-on-read=0`): the two blobs print the same
`tests/test_project_website_reports_v26.py:880 bare-lf-split-on-raw-read 
HELP_PATH.read_bytes(...).decode(...).split("\n")`, `3 claims, 0 refusing`, exit 0 where the
repaired run exits 1 on identical bytes and an identical walk differing only in which object they
were asked to run, and the repaired walk adds `refusing: 1 instrument(s) can answer differently on
a different host` where the pre-repair one prints nothing of the kind. Main moved seven times
before this row could land. `#2901` (PUB-001f, D-744) took that hazard out at its source - its
reader now normalises at `:887` with `.replace("\r\n", "\n")` before its `.split("\n")` - so the
tree this row books into can no longer show the seam on the default targets at all: `audited 1064
files, 0 findings: lf-needle-on-raw-read=0, bare-lf-split-on-raw-read=0, crlf-needle-on-read=0`, `3
claims, 0 refusing`, exit `0`/`0`, 2 lines and the same stdout from both blobs. `#2902` (KB-07)
moved 9 files of that tree afterwards and changed the answer no further: one of them ends `.py`, it
was already inside the walked set, and both blobs read it as `audited 1 files, 0 findings:
lf-needle-on-raw-read=0, bare-lf-split-on-raw-read=0, crlf-needle-on-read=0`. `#2900` (the ai
provider router) moved 31 files after that, 21 of them ending `.py` and 8 new under `tests/` - a
bigger walk, and both blobs read those new files as `audited 8 files, 0 findings:
lf-needle-on-raw-read=0, bare-lf-split-on-raw-read=0, crlf-needle-on-read=0`, so the count moved
and the answer did not. A walk that does find something still shows the seam, and that pair is
taken on the tree this row lands: `--all` prints `audited 2259 files, 88 findings:
lf-needle-on-raw-read=11, bare-lf-split-on-raw-read=12, crlf-needle-on-read=65`, and where the
pre-repair blob prints the same 88 findings with `3 claims, 0 refusing` and exits 0, the repaired
one prints `refusing: 88 instrument(s) can answer differently on a different host`, `3 claims, 88
refusing` and exits 1. A fence whose whole subject was an instrument whose verdict moves with the
host (HS-030) had shipped a verdict that moves with an argument.

**Repaired in this booking.** A walk now refuses on what it found, without being told to. The
planted single-file walk says the same thing at one file's scale, where the pre-repair tool printed
3 claims, 0 refusing, exit 0 and the repaired one prints 3 claims, 1 refusing, exit 1.
`--report-only` is the explicit opt-out for an audit walk that is not a gate, and it marks its own
last line so a log cannot be read as a verdict it did not give (`3 claims, 0 refusing
(report-only)`, exit 0). `--check` is still accepted and now means nothing, so the legs that spell
the gate that way keep working and any caller that already passes it keeps its answer: on the
planted walk and on this tree's walk the whole stdout of the `--check` run equals the flagless
run's, with the same exit each time (planted `1`/`1`, tree `0`/`0`). The listed walk keeps its exit
too: on the cut tree, where a list existed, the repaired tool prints `before exceptions: 1
findings, 1 suppressed by lf-needle-audit.exceptions` and `listed exceptions sheltering nothing:
none` and the pre-repair tool prints the same `before exceptions: 1 findings, 1 suppressed by
lf-needle-audit.exceptions` with no sheltering line at all (exit 0 over 3 lines against the
repaired run's exit 0 over 4) - what moved is who has to ask for silence, not the answer on a tree
that has something to say. Nothing in the tree drives this tool, so no in-repo caller had an answer
to lose: `git grep -l lf-needle-audit` names 12 files here - the register row, the README row, the
tool, its test file, and `v26-window-traceability-and-acceptance-matrix.md`,
`logs/gates-key-carry.log`, `line3-key-carry-01-carry-reemit-2026-12-29/witness.md`,
`logs/gates-rebase8.log`, `line3-pub001d-scheme-elements-2026-12-27/witness.md`,
`logs/gates-lf-regime.log`, `line3-pubs-001f-lf-regime-2026-12-29/witness.md`,
`test_project_website_reports_v26.py` - and of those 12 only 3 are code (`lf-needle-audit`,
`test_line_regime_needles_v26`, `test_project_website_reports_v26`), so every other name is a row
of prose or a committed log line quoting what the fence printed; no workflow spells it either (0
files under `.github/`), and `ci.yml:50` runs `python -m pytest -q`, which is how the legs get to
CI. Of the 3, one is the fence and one is this row's own legs; the third is `#2901`'s reader test,
which spells the tool only in the docstring that names the `bare-lf-split-on-raw-read` claim
`lf-needle-audit.py` was written for - a citation, not a caller. Two committed gate logs from other
lines measure the seam independently of the runs above: `gates-rebase8.log`'s `S audit rc=0` on
`audited 1046 files, 1 findings` for the run its own author labelled a report, `audit[--check bare]
rc=1` on the same tree for the run that passed the flag, `audit[--check --except] rc=0` where the
hazard is listed; and `gates-key-carry.log`, which the fourth merge brought, spells the fence only
the checked way over a clean tree - 6 identical records of `audited 1056 files, 0 findings:
lf-needle-on-raw-read=0, bare-lf-split-on-raw-read=0, crlf-needle-on-read=0`, exit 0 - which is the
shape this row leaves at the same exit. Those carried records walked their authors' trees, not this
one: 1056 files for the two newest of them, 1046 for the oldest, where this head walks 1064 - the 8
between 1056 and here are `#2900`'s new files under `tests/`. A third record arrived with the
fifth: `gates-lf-regime.log` is another line's 558-line HS-036 witness, 55 `===` records of its own
gates, and its `fence single-file probe (pre-repair) | rc=0` prints `audited 1 files, 1 findings:
lf-needle-on-raw-read=0, bare-lf-split-on-raw-read=1, crlf-needle-on-read=0`,
`tests/test_project_website_reports_v26.py:880 bare-lf-split-on-raw-read 
HELP_PATH.read_bytes(...).decode(...).split("\n")` and `3 claims, 0 refusing` at rc=0 - the
flagless walk with a finding that answers green, measured by the line that neither wrote this fence
nor read this row.

**The second seam, one layer out.** `--except=LIST` suppressed whatever it named and never asked
whether the name still sheltered anything. A carve-out that outlived the defect it was written for
- which is what an exception becomes the day someone repairs the file it names - moved the score
and not the exit, and the only thing that noticed was a leg in this fence's own test file quoting
the walk as a literal (`before exceptions: 1 findings, 1 suppressed by
lf-needle-audit.exceptions`): true the day HS-032 shipped, red the day anyone changes a finding for
reasons that have nothing to do with the claim that leg scores. `#2901` was exactly that day, and
this row leaves the tool stating the carve-out and refusing on it. On the cut tree the sentence
reads `listed exceptions sheltering nothing: none`; on a plant whose only listed file is clean it
was exit 0 and no such line at all (`3 claims, 0 refusing`) before and exit 1: `listed exceptions
sheltering nothing: planted_clean.py`, `refusing: 1 listed exception(s) the walk covered and
sheltered nothing` after. A name outside the walked set is not stale (`listed exceptions sheltering
nothing: none` and exit 0), so narrowing a walk cannot manufacture a refusal, and the two reasons
add rather than mask: `3 claims, 2 refusing`, exit 1. The leg that used to quote the literal
derives both numbers instead - the suppressed count has to equal the listed files that produce a
finding when audited directly, and the raw count has to equal the suppressed one, which is the same
sentence as nothing surviving. The list itself is gone: `9bc27b2ee3` was 25 lines with 1 entry,
`#2901` deleted the whole object, and the ratchet stays because a future entry still has to
suppress a real finding before it can shelter anything.

**Gates, and the contrast that proves the seam.** 12 legs became 18:
`test_a_flagless_walk_refuses_on_a_finding`,
`test_report_only_is_the_explicit_opt_out_and_says_so`,
`test_check_is_still_accepted_and_changes_nothing`,
`test_a_listed_exception_that_shelters_nothing_refuses_the_walk`,
`test_an_exception_outside_the_walked_set_is_not_read_as_stale`,
`test_the_two_refusal_reasons_are_counted_separately` went in and the tree-scoring leg was
rewritten (`test_the_tree_carries_none_of_the_three_claims_outside_named_exceptions` retitled to
`test_the_tree_carries_none_of_the_three_claims`). The file passes whole against the repaired fence
(`18 passed in 546.35s (0:09:06)` on this head, with a foreign whole-suite `pytest -q` in flight
across the whole of its window, against `18 passed in 156.66s (0:02:36)` for the same file on the
tree before main's seventh move with the machine given to the run); the same file laid over a tree
checked out at `cdd1f4806d`, where `run_tool` therefore reaches the pre-repair blob, reads `7
failed, 11 deselected in 472.71s (0:07:52)`, and the legs that fail are
`test_a_flagless_walk_refuses_on_a_finding`,
`test_a_listed_exception_that_shelters_nothing_refuses_the_walk`,
`test_an_exception_outside_the_walked_set_is_not_read_as_stale`,
`test_check_is_still_accepted_and_changes_nothing`,
`test_report_only_is_the_explicit_opt_out_and_says_so`,
`test_the_tree_carries_none_of_the_three_claims_outside_named_exceptions`,
`test_the_two_refusal_reasons_are_counted_separately` - every one of them a leg this row added or
rewrote, which is the measurement behind the claim that a seam was closed here rather than prose
tidied. That contrast is a logged local run, not a CI leg: the test jobs check out with the default
depth of 1 (`ci.yml:36` spells no `fetch-depth:`), so a leg that `git show`ed the pre-repair blob
would go red on a runner and pass only here, and that is booked to the row that gives those jobs
history (101f). `4 files changed, 342 insertions(+), 11 deletions(-)` overall: fence +45/-10, test
file +79/-0, README +1/-1, register +217/-0. On the booked tree: register 74 row headings, 74
distinct, max D-744, 0 duplicated, 0 malformed, 160 lead-in paragraphs, 0 glued, 73/74 headings
separated, 1 flush (1 sheltered, 0 stale); the fence in CI's own spelling reads `audited 1064
files, 0 findings: lf-needle-on-raw-read=0, bare-lf-split-on-raw-read=0, crlf-needle-on-read=0`; `3
claims, 0 refusing`; its control plants still bite (`control 3 plants, 0 not biting`), which is
also what the same command answers on this head (`control 3 plants, 0 not biting`). Main moved
seven times while this row was being written: `#2872` landed D-735 and moved the register this row
books into (+612/-105), `#2896` added +104/-0 to this tool's own README and 4 new instruments - two
`.mjs`, two `.tsv` - `#2898` rewrote 35 rows of `key-matrix-overrides.tsv` (+35/-35) and 4 lines of
that README (+4/-1), whose first changed line is 326 of that file against the 37 this row edits -
289 lines apart, so the two hunks cannot have touched each other - `#2899` added only lines
(+159/-0) across 3 files: another line's row `### D-743` in this register, which this row books
above and leaves byte for byte as main wrote it (158 lines), plus `logs/gates-key-carry.log`,
`line3-key-carry-01-carry-reemit-2026-12-29/witness.md`; `#2901`, the move that bit this row, took
+150/-0 in the register (149 lines of its own D-744) and `logs/gates-lf-regime.log`,
`line3-pubs-001f-lf-regime-2026-12-29/witness.md` as its evidence, +9/-2 in its own reader test,
deleted the exception list and rewrote +23/-24 of the legs in this fence's own test file, two of
them while this row was rewriting the same file; and `#2902`, which took +96/-4 of that same walked
test file, +59/-2 of this tool's README in hunks past the 37 this row edits, and 2 new files, none
of them ending `.py` (the 9 it moved run one `.md`, four `.mjs`, one `.py`, three `.tsv`); and
`#2900`, which took +6264/-32 across 31 files - 21 of them ending `.py`, 19 new, 8 of them landing
inside `tests/` - and no line of this register, this tool, its README or this row's test file
(`apps/`, `docs/`, `src/`, `tests/`). Five of the seven could have moved something this row books
and two could not: `#2872` grew the walked set by 10 files under `tests/` and `#2900` by 8 more,
which is why this head walks 1064 where the cut `cdd1f4806d` walked 1046; `#2896` (+472/-0) and
`#2902` (+96/-4) each appended to `tests/test_key_matrix_check.py`, new text under a name already
inside the walked set; and `#2901` rewrote two files already inside it
(`tests/test_line_regime_needles_v26.py` and `tests/test_project_website_reports_v26.py`) without
adding or removing a name, which is why the walked count stayed 1064 across the three merges that
changed content under it. `#2898` and `#2899` brought no `.py` at all, because the collector keeps
only names ending `.py` (`lf-needle-audit.py:358`), so none of the 2 files `#2898` moved (one
`.md`, one `.tsv`) and none of the 3 `#2899` moved (one `.log`, two `.md`) ends `.py`, and what the
collector ignores cannot change how many files the fence opens. The branch takes all seven, so the
walk was repeated over the tree they leave instead of assumed: main at `94b776b569` reads `audited
1064 files, 0 findings: lf-needle-on-raw-read=0, bare-lf-split-on-raw-read=0,
crlf-needle-on-read=0` (1064 files) under the repaired fence, `3 claims, 0 refusing`, exit 0 under
the repaired blob and 0 under the pre-repair one, and `--all` over this head still reads `audited
2259 files, 88 findings: lf-needle-on-raw-read=11, bare-lf-split-on-raw-read=12,
crlf-needle-on-read=65` - the 2259 `.py` files the repository holds. Their own gates on the tree
they shipped agree with the numbers above rather than with the ones this row first booked:
`register 73 row headings, 73 distinct, max D-744, 0 duplicated, 0 malformed, 155 lead-in
paragraphs, 0 glued, 72/73 headings separated, 1 flush (1 sheltered, 0 stale), dividers at 4905`,
23 tracked legs passing, and `audited 1056 files, 0 findings: lf-needle-on-raw-read=0,
bare-lf-split-on-raw-read=0, crlf-needle-on-read=0` on the 1056 files their own walk opened - 8
fewer than the 1064 this head walks, the difference being `#2900`'s new files under `tests/`.

**What this row leaves.** Four things, all measured rather than assumed. First, `--except` naming a
path that cannot be read still degrades to no carve-outs at all: on a clean plant the unreadable
list and a readable empty one print `before exceptions: 0 findings, 0 suppressed by
no-such-list.list`, exit 0; `before exceptions: 0 findings, 0 suppressed by empty-list.list`, exit
0, line for line apart from the basename, so a log cannot tell a list that was read and empty from
a list that was never opened. It is not a false green on a hazard - an unreadable list leaves the
finding unsuppressed and the flagless walk refuses it (`before exceptions: 1 findings, 0 suppressed
by no-such-list.list`, exit 1) - it is a silent answer about the list itself, and the staleness
refusal above can only run on a list the tool could read. `#2901` moved that from a plant to the
tree: with the list deleted, the same spelling now prints `before exceptions: 0 findings, 0
suppressed by lf-needle-audit.exceptions` (the repaired blob adds `listed exceptions sheltering
nothing: none` and the pre-repair one prints no such line), exit 0 and 0 under the two blobs - an
audit report about a file that is not there. Making that loud means a third exit reason on an
argument CI never passes, so this row records it and the next one takes it. Second, the new default
moves the whole-repo walk: `--all` over this worktree prints `audited 2259 files, 88 findings:
lf-needle-on-raw-read=11, bare-lf-split-on-raw-read=12, crlf-needle-on-read=65`; 86 of those 88 sit
under `docs/workspace/evidence/` - one-off scripts belonging to other lines, across 9 directories
and 39 files, which this line appends to and never rewrites - with `tools/help_booklets.py`
carrying the remaining 2, and none of them is a file this row changes (none of
`docs/qa/tools/v26-help-parity-audit/lf-needle-audit.py`, `tests/test_line_regime_needles_v26.py`,
`docs/qa/tools/v26-help-parity-audit/README.md` or the register). That is the cost side of the
repair and the reason `--report-only` exists. Third, the repair moves the fence's blob from
`1f937eecb3` - the object `gates-rebase8.log` pins as `1f937eecb` across three bases - to
`0eb784530f`, so whoever re-runs a harness that pinned it reads a different object, and
`gates-lf-regime.log`'s report-shaped records (`fence single-file probe (pre-repair) | rc=0` at
rc=0, 5 walks of a clean tree) move with it; the object `gates-lf-regime.log` pins for this fence's
test file, `c92c4aa5d7`, is the copy the tree this row was cut from carried (`cdd1f4806d`), and
`#2901` is the unit that moved it - its own record shows `+23/-24` on this path - so that pinned
object is neither main's now (`229769f0a9`) nor the one this row lands (`31e75ac54c`). This line
names that consequence and leaves the instrument where it lives. Fourth, three drifts the last two
merges produced are booked rather than smoothed, because all three are text this line does not get
to rewrite. `gates-lf-regime.log` probes this row's own branch against its tree and scores `rc=1 (1
= one conflicted hunk) | <<<<<<< markers: 1` on +115/-0 of the register - the conflict this row
then resolved by hand, on the record of the line that found it. `#2882` (enterprise ADM-004q) books
the same number: `### D-742 — ADM-004q: one stored code takes an edit ve`, +247/-14 over its base,
which their probe read `would auto-merge; rows in the result: 74, distinct 74, max D-744 | divider
still at 5165` only because it ran against a main that did not yet carry this row; once this row
lands the duplicate-number claim of the register gate refuses theirs and their row renumbers, which
is the gate doing the job D-737 booked it for. And `#2901` left 7 files naming
`lf-needle-audit.exceptions` after the object was deleted (51 lines, 13 of them in this register).
8 of those register lines belong to rows this line does not edit (D-738 (1 line), D-741 (2 lines),
D-744 (5 lines)), and the ones that still speak of the list as live are D-738 (1 line), D-741 (2
lines) - D-738 says at register line 4064 that the hazard is `recorded in` it, while D-744 records
the deletion itself at line 5078 and this tool's README row at line 38 says the list `is no longer
in the tree`. Those older rows are measurements of the day they were taken, so they stay, and this
row books the gap instead of editing history: the parity matrix's claim that a named exception
shelters a real finding now has no list behind it, which is what the ratchet leg asserts instead.

**Landing.** Squash-merged into `main` as **e7ba5f9400** (PR **#2897**, head `0cf15bca23`) at
`2026-12-29T12:14:40Z`, single parent `94b776b569` = main's tip at the button, `4 files changed,
342 insertions(+), 11 deletions(-)`, booked numstat per path +45/-10 lf-needle-audit.py, +79/-0
test_line_regime_needles_v26.py, +1/-1 README.md, +217/-0 CUBI_V26_HELP_DECISION_REGISTER.md. The
branch carried 16 commits under the one squash and all four paths landed blob-identical to the head
the rollup scored, on tree `605d6d29be`. Green on that head, all of them completed: Vercel Preview
Comments, test (3.11), test (3.12), test (3.13), typecheck (apps/client-sync), typecheck
(apps/desktop), typecheck (apps/mobile), typecheck (apps/web) - the three `test` legs done
12:06:19, 12:07:28, 12:09:40 and the four `typecheck` legs between 11:43:01 and 11:43:51 Z - and
the external statuses are `Vercel – cubi-web-preview`=success, so no non-required leg was red at
the button. The merge-ref instrument read the ref while it still existed (refs/tmp/pr2897-merge5 =
`73d0543808`, parents 94b776b569 0cf15bca23, scored base == landing parent? yes) and printed `5
claims, 0 refusing, SAFE` at exit 0: 183 owned paths, 182 paths main moved underneath, 182 shared,
0 owned paths scored differently from what landed, 0 changed head..landing. Re-run on the landed
tree, the fence answers exactly the booked way: flagless audited 1064 files, 0 findings:
lf-needle-on-raw-read=0, bare-lf-split-on-raw-read=0, crlf-needle-on-read=0, 3 claims, 0 refusing,
exit 0; `--all` prints audited 2259 files, 88 findings: lf-needle-on-raw-read=11,
bare-lf-split-on-raw-read=12, crlf-needle-on-read=65 with refusing: 88 instrument(s) can answer
differently on a different host, 3 claims, 88 refusing, exit 1; `--report-only --all` declines and
marks its own last line 3 claims, 0 refusing (report-only) at exit 0; and `--control` still prints
control 3 plants, 0 not biting. The register gate over the same tree reads register 74 row
headings, 74 distinct, max D-744, 0 duplicated, 0 malformed, 160 lead-in paragraphs, 0 glued, 73/74
headings separated, 1 flush (1 sheltered, 0 stale), dividers at 5149 with 7 claims, 0 refusing, and
its control mode control 7 plants, 0 not biting. The landing proof over the landed commit scores
PROOFS ALL PASS (0 fails, 91 checks, 20 controls). 2 commit landed on main after this one -
04e2cc63f (#2904); 0f35b08af (#2903), 30 paths, of which exactly 1 is one of this row's four: the
shared register every row of this line is written into. The other 3 are byte-identical to what
landed and that commit did not edit this row's own 217 lines, so the register on today's tip reads
75 row headings, 75 distinct, max D-745, 0 duplicated, and D-742 is still the only row carrying the
number. `#2882` booked this same number while #2897 was open; after this landing it re-derived and
took D-746 instead (head `df6dc7bdfe`, which carries this row and adds exactly one heading of its
own), and the gate over its register reads register 76 row headings, 76 distinct, max D-746, 0
duplicated, 75 headings, 0 lost here - the numbering rule closing that collision on their side,
with nothing in this row edited by anyone but its author.

**Amended by D-748, which takes the exit D-742 declined to add.** The sentences above describe the
blob that landed under #2897 and stay true of it. D-748 replaces the behaviour they measure: the
list name now resolves against `--repo` and reads as one of `missing`, `unreadable`, `empty`,
`read`, anything but `read` prints `exception list: <status> (<path>)` in place of the two lines
that reported the request as granted, and it counts a refusal of its own, exiting 1 on the tree
this row is cut from, for the spelling `--check --except=lf-needle-audit.exceptions` whose list
#2901 deleted.

### D-743 — KEY-CARRY-01: a carry emitted on a branch head is orphaned by its own squash, so the
re-emit belongs on main and the CI leg stays an owner action

**Why this row exists.** PUB-001d handed this unit over with two inherited reds and one cause it
had measured but not repaired: the carry file
`docs/qa/tools/v26-help-parity-audit/key-matrix-overrides.tsv` on landed main named `8f8e0f22b` -
the branch commit #2878's squash had rewritten - in 15 of its 64 rows, and every CI leg stayed
green doing it. Re-emitting on main cleared that shape: the first pass of this unit, on
`e846835f1`, moved those 15 rows to reachable commits, took `--verify` from rc=1 to rc=0, and
printed `PROVENANCE VERIFIED ... 64 carried cells across 5 commits` (pack block K1). While that
battery was still running, **#2896** landed on top of `e846835f1` as `057f49c20` and re-created the
class three times larger: its own commit body books `key-matrix-overrides.tsv` at `41 62` in the
squash's numstat, and the file it shipped names `6512b6bbe` in 35 of its 43 rows. That object
exists (`git cat-file -t` answers `commit`, committed `2026-12-29T00:27:45+03:30`) but
`git merge-base --is-ancestor 6512b6bbe origin/main` is rc=1, and the only ref that carries it is
`remotes/origin/line5/kb06-enterprise-absence-2026-12-28`. So a reader of landed main can resolve
35 carried cells only by opening a branch that main's history no longer contains.

**The cause is a location, not a mistake.** An emit always names the commit that is HEAD when it
runs, so an emit run on a branch head is guaranteed to be re-orphaned by the squash that lands it:
`6512b6bbe..origin/main` is exactly 1 commit, and that commit is the squash `057f49c20` which
replaced it. Nothing about KB-06's adjudication is wrong - it shrank the carry from 64 rows to 43,
and its own 12 row ids and 3-commit basis are intact - and the instrument that refuses the shape
(`key-matrix-drift-provenance.mjs --verify`) said so out loud on main within minutes of the
landing: `PROVENANCE_UNREACHABLE_COMMIT ... names 6512b6bbe in 35 cells`
`and HEAD cannot reach it - the signature of a squash-merge`. The repair therefore belongs after
the landing, not before it.

**What Help says (rule 3: named silence, then the inference).** Silent, measured over
`docs/reference/help/engineering-v26/pages.txt` on this head: 0 hits for any of `squash`,
`merge ref`, `refs/pull`, `pull request`, `Pull Request`, `status check`, `provenance`,
`reachable`, `continuous integration`, `CI `, `overrides.tsv` or `drift-provenance` across its
43,089 records (blob 2,904,274 bytes, LF), and the only 5 lines that contain `carry` are Help's own
prose - "you can carry on working" four times and "laws can carry heavy penalties" once, at 6592,
6957, 14615, 15412 and 24630. The only engineering-governance text that touches this class is the
register's own rule 4 and the standing instruction of 2026-12-22 to decide such matters without
returning them, so the inference is booked here and the work continues: a derived provenance column
names the commit that is readable at the time the artefact is cut, which means the artefact is cut
after the merge.

**The decision.** Re-emit on landed main, and keep the repair to that one derived file. On
`057f49c20` the pass moves 35 rows - `git diff --numstat` is
`35 35 docs/qa/tools/v26-help-parity-audit/key-matrix-overrides.tsv`, nothing else in the tree
changes - and the columns that move are `source_commit` (35) and `source_note` (35) only: `row_id`,
`field`, `text` and `prior_hash` are byte-identical to main's blob on every one of the 35 rows,
which is why this unit can say it moved no verdict and no carried sentence. After the emit
`--verify` is rc=0 with
`PROVENANCE VERIFIED docs/qa/tools/v26-help-parity-audit/key-matrix-overrides.tsv`
` - 43 carried cells across 3 commits`, each named to a commit that touched the keyboard register
on the date its own note states, and the three names are `057f49c20` x35, `2a4ebced6` x6,
`322631bf6` x2, each with `merge-base --is-ancestor origin/main` rc=0. A second `--emit` writes the
same 43,949 bytes (sha256 `95a709f394`), which is the idempotence property
`docs/qa/tools/v26-help-parity-audit/README.md:208-213` asks for: a reconciled tree emits nothing, so
the residual diff is now only this unit's own repair. The emit also writes the file back LF -
43,949 bytes on disk with 0 CRLF and 44 bare LF, which is the shape main's blob has - so the 44
bytes the working copy lost against the 43,993 bytes `git checkout` had restored are autocrlf's
carriage returns, not content. Line 5 reached the same repair independently: it appeared on block
K4's `git fetch origin --prune` as `origin/line5/kb06f-carry-provenance-main-2026-12-29` at
`eda986232` (committed `2026-12-29T01:52:03+03:30`, seven minutes after block K3 finished,
merge-base with main still `057f49c20`) and ships `key-matrix-overrides.tsv` byte-identical to this
unit's emit - both 43,949 bytes, both sha256 `95a709f394`, `git diff` between the two trees over
that path empty - and its README books the same attribution-only shape. The carry is therefore
repaired twice and the two repairs agree; what this row adds is the booking, the pack, and the CI
half measured from this host, and whichever of the two lands first leaves the other's carry diff
empty rather than conflicting.

**The number this row books under is D-743, and that is a collision read from the remote.**
`### D-742` was free on `057f49c20`, and two branches open against it claim it anyway:
`origin/line4/row106-fence-refuses-by-default-2026-12-28` at `c018a61c3` (PR #2897) opens
`### D-742 — HS-036: the fence that refuses host-dependent needles` answered 0 when nobody told it
to refuse, and `origin/enterprise/adm-004q-code-edit-and-colour` at `1b1c412aa` (PR #2882) opens
`### D-742 — ADM-004q: one stored code takes an edit verb and its values take a colour`. The
register gate exists precisely for this shape - `decision-number-duplicate` is one of the seven
plants `register-decision-numbers.mjs --control` refuses - so a third claim of 742 would red the
register on whichever pair landed second. This unit therefore takes the next free number and names
the two claims it read rather than adding a third to them; the collision between #2897 and #2882 is
theirs to settle and nothing here resolves it. Read off `gh pr view` at the push, #2897 is
MERGEABLE with checks still running and #2882 is CONFLICTING against main, so the live claim on 742
is the fence branch. Blocks K7 and K8 of this pack's log are the register readings of this text, K8
on the bytes that ship.

**What this unit does not do.** It does not rewrite line 5's instrument.
`key-matrix-drift-provenance.mjs`, `build-key-matrix.mjs` and `line5-closure-census.mjs` are line
5's files and the standing rule is that another line's instrument may be called or appended to,
never rewritten - and they already refuse this shape correctly, in both directions:
`KEY_PROV_CONTROL=1 node key-matrix-drift-provenance.mjs --verify` on the repaired file exits 0
with `CONTROL unreachable_commit caught=true PROVENANCE_UNREACHABLE_COMMIT`,
`CONTROL absent_commit caught=true PROVENANCE_ABSENT_COMMIT`,
`CONTROL reachable_commit_not_accused caught=true` and
`PROVENANCE CONTROL PASS: all 3 planted carries were classified correctly`, so the refusals bite on
the fixed file rather than only on the broken one.

**The CI half is an owner action, and it is measured here, not quoted.**
`docs/qa/tools/v26-help-parity-audit/README.md:218-222` books
`line5-key-matrix-repro.pending-2026-12-28.patch` as unapplied because GitHub refuses a push whose
commits touch `.github/workflows/` from this host's credential, and says applying it is one owner
action. Read on this host: `gh auth status` prints `Token scopes: 'gist', 'read:org', 'repo'` - no
`workflow` scope - while `gh api -i /user` returned no scope header at all, so the client-side
print is the one booked. The patch still applies cleanly to the base this unit cut from:
`git apply --check` rc=0, workflow blob `9c6800575` (unchanged from the previous base), patch blob
`316043bc7`. Until it is applied the class is gated only by `tests/test_key_matrix_check.py:508-511` and
`:553-556` - the two shallow checks in `test_the_provenance_tool_verifies_the_committed_carry_file` and
`test_the_provenance_tool_refuses_a_carry_named_to_a_commit_this_head_cannot_reach`, named here as well as by line
because the file grows and line numbers rot - which skip when `git rev-parse --is-shallow-repository` is true - and
`actions/checkout` defaults to `fetch-depth: 1`, which is precisely how #2878's carry sat green on
main.

**Gates on the tree this repair leaves.** `node build-key-matrix.mjs --check` exits 0 with
`CHECK RESULT GREEN written=0` over the re-attributed carry, and its three notes say the
differences it saw were end-of-line normalisation rather than drift (`committed as LF, checked out
with 137 CRLF endings`, `... 170 ...`, `... 73 ...`) - so the committed keyboard register still
equals a clean regeneration from tracked inputs plus this carry file. `line5-closure-census.mjs`
exits 0 and every pin holds at its booked value: keyboard=136 as
`{"VERIFIED":91,"BLOCKED":21,"DOCUMENTED DIVERGENCE":24}`, context=193, search=52, toolbar=139,
register=141 rows, line-5 verified=51 partial=1, with `LINE5_CENSUS_CONTROL=1` still refusing its
planted falsifications. The suite this unit was opened for:
`py -3 -I -u -m pytest -q -p no:randomly tests/test_key_matrix_check.py` = rc=0,
`36 passed in 451.16s`, no `FAILED` line - 36 legs rather than the 31 booked against `e846835f1`,
because KB-06 added 472 lines to that file. The two legs that were red when PUB-001d landed are in
that count rather than missing from it: `tests/test_key_matrix_check.py:508-511` and `:553-556` skip when
`git rev-parse --is-shallow-repository` is true (`:511`, `:556`), and a summary carrying no
`skipped` figure is the print that says they ran.

**Legs named as broken, kept in the log instead of deleted.** The first full run of
`tests/test_key_matrix_check.py` reported `1 failed, 30 passed in 589.93s` with
`test_every_collision_refusal_is_proven_to_bite` at `tests/test_key_matrix_check.py:929` showing
`returncode 143` and no output at all: that was this host's 600-second launcher cap killing node,
not the tree refusing - the leg's own subprocess timeout is 1800s
(`tests/test_key_matrix_check.py:909`), and run alone on the same working copy it is
`1 passed in 119.00s`. Blocks K1 and K1b of `logs/gates-key-carry.log` died on their own tally
comprehensions (`AttributeError` on `.strip()` over lists, then an `IndexError` reading column 3 of
a short line) and the script that first compared the carry columns looked for a header named
`commit`, did not find one, fell back to index 4 and handed `source_note` prose to
`git merge-base`, printing five `ancestor-of-HEAD rc=128` lines. None of those figures is carried:
K3 re-took the battery behind guards, and the `rc=0` ancestry lines in this row are K3's. One host
trap is worth its own sentence: `subprocess.run` enables text mode whenever `errors=` is passed, so
a `text=False` byte read that also passes `errors='replace'` returns `str` and every
`.count(b"...")` on it raises - the regime legs now call git with `text=False` and nothing else.
And the pass that re-seated this row to add the KB-06f paragraph put a second blank line above the
rules divider, which is the one shape `rules-divider-shape` exists to police: two legs of
`tests/test_register_decision_numbers.py` said so - `test_an_eaten_divider_seam_refuses` deleted
the blank above the divider, the gate still exited 0, and
`test_the_gate_can_refuse_every_claim_it_makes` printed
`rules-divider-shape: does not bite (refused: none)` with `control 7 plants, 1 not biting`. The
seam is restored to a single blank line; blocks K6 and K7 re-took the register gates on the
register as it stood, and block K8 took them once more on the text this row ships as.

**What does not move.** No product code, no `src/` file, no workflow, no exceptions entry, no §2.1
cell: this is an instrument unit and it is booked the way D-741 was, in the register alone. The
keyboard register's two artefacts are untouched in the working tree and in the index -
`git status --porcelain` before this row was written is one modified path, the carry file, plus
this evidence folder.

**What this row does not claim.** That the class is closed. It is closed for `057f49c20`: the next
unit that emits a carry on a branch head and lands by squash reproduces it, and nothing in the tree
can stop that until the pending patch is applied. Nor does `--verify` returning rc=0 prove the
carried prose is *correct* - it proves each named commit is reachable, touched the register on the
date its note states, and was not invented; the text of every cell stays as line 5 wrote it.

**Rule 4.** Booked once, here. Its own landing is not booked separately.

### D-744 — PUB-001f: the reports witness's Help reader normalises its own read, and the
line-regime fence is left with no exception to name

**Why this row exists.** HS-032 (#2880, D-738) shipped `lf-needle-audit.py`, an AST fence that
refuses an instrument whose verdict moves with the checkout's line endings, and the first pass
found exactly one genuine hazard in a file it did not own:
`tests/test_project_website_reports_v26.py:880`, where `_help_line()` returned
`HELP_PATH.read_bytes().decode("utf-8", errors="replace").split("\n")[number - 1]`. `core.autocrlf`
is true at system scope on this host and the repo carries no `.gitattributes`, so the Help file
that helper reads is 2,904,274 LF bytes in git and 2,947,363 bytes / 43,089 CRLF records / 0 bare
LF in this working copy: every piece the reader handed back kept a trailing CR here and none on the
runners. HS-032 recorded the finding in `lf-needle-audit.exceptions` instead of rewriting another
unit's file, measured that its verdict did not move that day, and named a one-line repair. This row
is the repair, taken by the line that owns the file, and it takes a different one.

**The repair, and why this shape.** `tests/test_project_website_reports_v26.py:887` now normalises
before it splits: the same read, then `.replace("\r\n", "\n")`, then `.split("\n")`, with the
docstring saying why. Two shapes clear the fence - the regime probe
`raw.split("\r\n" if "\r\n" in raw else "\n")` that `tests/test_matrix_row_shape.py:97` and
`tests/test_register_decision_numbers.py:59` both use, and the `replace("\r\n", "\n")`
normalisation its own `is_norm_call` recognises. The probe asks the host which separator to use;
the normalisation removes the question. The second was chosen because this helper's promise is grep
fidelity - its docstring says "the file split on LF only" - and under the probe the split key
differs per host while the sentence still claims LF. Measured on the file:
`--all --file=tests/test_project_website_reports_v26.py` printed `audited 1 files, 1 findings`
naming `bare-lf-split-on-raw-read` at `:880` on the cut and `audited 1 files, 0 findings` on the
repaired tree.

**The repair the exception list named would not have cleared the fence.**
`lf-needle-audit.exceptions` offered `.rstrip("\r")` on the returned piece. Put through
`audit_file()` as a temp module, that shape still returns `[('bare-lf-split-on-raw-read', 6)]` and
the command line agrees with it - `rc=1`, `1 findings` - because the claim is about the split, not
about what happens to one caller's return value. Of the four shapes scored (pack block L2b) the
cut's bare split and the `rstrip` variant are refused; the normalised split and the regime probe
both score `[]` with `rc=0`, and `--control` on the repaired tree still prints
`control 3 plants, 0 not biting` naming all three claims as biting. So the fence kept its teeth by
losing its only exception, and the repair had to be the shape the fence recognises.

**Between hosts, measured on the pieces.** The blob text and the checkout text were split three
ways (pack block L4b): 43,090 pieces on every path. The cut's reader, run on this host, differs
from an LF read on 43,089 of them and every difference is exactly one trailing CR; the repaired
reader differs on 0. Sampled byte for byte at the lines the reports legs cite - 22872, 22841, 34716
- the repaired piece and the runner piece are identical, where the cut's piece carried `\r`.
Numbering, which is the whole point of the helper, does not move: the first line naming
`Project Website` is 942 and 12 lines name it, on the cut read, the repaired read and the runner
read alike.

**What Help says (rule 3: named silence, then the inference).** Silent, and it is the right file to
ask: the reader reads `docs/reference/help/engineering-v26/pages.txt`, and over its 43,089 CRLF
records (2,947,363 bytes, sha256 5cd68317b6 in this checkout; blob 2,904,274 bytes, LF)
`carriage return`, `line ending`, `end-of-line`, `CRLF`, `autocrlf`, `.gitattributes`, `newline=`,
`read_bytes`, `grep -n`, `line regime`, `working copy` and `checkout` all score 0 hits. `Windows`
appears on 5 lines - 1306, 1633, 1673, 16865, 39060 - and four of them mean the product's own
windows and dialog boxes. The blob is clean UTF-8: 9,679 non-ascii bytes, 0 replacement characters,
so the helper's `errors="replace"` is inert here and the CR was the only thing this reader answered
differently by host. Help governs what a screen says; the tree governs how a test reads it, and a
leg that cites Help has to be citing the same text on every host.

**The fence's own test, re-pinned rather than left to rot.**
`tests/test_line_regime_needles_v26.py` hard-coded the exception in three places: the intro
sentence at:28, the leg `test_the_tree_carries_none_of_the_three_claims_outside_named_exceptions`
asserting the literal `before exceptions: 1 findings, 1 suppressed by lf-needle-audit.exceptions`,
and the ratchet leg `test_an_exception_that_stops_biting_is_itself_a_refusal`, whose own failure
message reads `exception list is empty; drop the file and the leg that reads it`. A zero-exception
tree makes all three wrong at once, so this unit edited another line's instrument - booked here
because the standing rule is that an instrument may be called or appended to, not rewritten. The
edit is 7 hunks, +23 -10 lines: the intro now names the repair, the score leg is
`test_the_tree_carries_none_of_the_three_claims` and runs the tool with no `--except` in front of
it, and the ratchet keeps its guard for any list that returns while asserting the empty state
today. Counted on `def test_` boundaries the file has 13 legs before and after, 11 of them
byte-identical, one renamed and one changed; 21 top-level defs before and after. The reports file
is 2 hunks, +9 -2 lines, both inside `_help_line` at:878 and:880: its 28 legs carry the same names
and 27 byte-identical bodies, the 28th differing only because the helper it is scored against sits
between it and the next def.

**What moved.** Five paths, and this row in the register.
`tests/test_project_website_reports_v26.py` +9 -2 over 2 hunks, both inside `_help_line`;
`tests/test_line_regime_needles_v26.py` +23 -10 over 7 hunks;
`docs/qa/tools/v26-help-parity-audit/README.md` 1 line for 1;
`docs/qa/tools/v26-help-parity-audit/lf-needle-audit.exceptions` deleted - blob `9bc27b2ee3`, 2,041
bytes, 25 lines, sha256 `4afa26c970`, one entry naming the reports file; and this pack under
`docs/workspace/evidence/line3-pubs-001f-lf-regime-2026-12-29/`. `lf-needle-audit.py` is not in the
diff, and no `src/` file, workflow or §2.1 cell is.

**Verdicts that did not move, measured four ways.** The two suites that could notice -
`tests/test_project_website_reports_v26.py` and `tests/test_line_regime_needles_v26.py` - were run
four times, on the cut and on the repaired tree, each with `pages.txt` as this host checks it out
and as the blob holds it (pack block L5, invoked the way CI invokes it: `py -3 -u -m pytest -q`
from the root). Cut on the CRLF read: `40 passed in 170.99s`, rc=0. Cut on the LF read:
`40 passed in 216.68s`, rc=0. Repaired on the CRLF read: `40 passed in 320.38s`, rc=0. Repaired on
the LF read: `40 passed in 378.81s`, rc=0. The two materialised states are the ones the claims are
about: 2,947,363 bytes / 43,089 CRLF / 0 bare LF / sha256 5cd68317b6 for the checkout, 2,904,274
bytes / 0 CRLF / 43,089 bare LF / sha256 6977137f4b for the blob, and `pages.txt` was restored
byte-identical to the host copy after each excursion. Same 40 legs, same verdict, before and after:
the repair buys an invariant, not a fix to a red.

**Gates on the tree this repair leaves.** `lf-needle-audit.py --check` with no `--except` in front
of it prints `audited 1056 files, 0 findings` and `3 claims, 0 refusing`, and `--control` prints
`control 3 plants, 0 not biting` with all three claims named as biting.
`register-decision-numbers.mjs --check --base=317b54142` prints
`73 row headings, 73 distinct, max D-744`,
`0 duplicated, 0 malformed, 155 lead-in paragraphs, 0 glued`, and
`72/73 headings separated, 1 flush (1 sheltered, 0 stale)` - the sheltered one is D-613 at 675,
named in that tool's own exceptions file and untouched here - closing with `7 claims, 0 refusing`
and `base 317b54142…: 72 headings, 0 lost here`, and its `--control` prints
`control 7 plants, 0 not biting; the unmutated copy refuses 0 ways`. The two tracked legs that
could notice, `tests/test_register_decision_numbers.py` and
`tests/test_line_regime_needles_v26.py`, run together as `23 passed in 278.18s`, rc=0.
`build-key-matrix.mjs --check` prints `CHECK RESULT GREEN written=0 compared=3 eol_only=3`, and
`line5-closure-census.mjs` still prints `keyboard=136` over 91/21/24, `context=193`, `search=52`,
`toolbar=139`, `register=141 rows, line-5 verified=51 partial=1`. The repaired helper reads
`bare-LF split without a preceding normalisation in this file: 0`. The row number is free on every
open register line - #2897 tops out at D-742, #2882 carries main's D-743 beside its own D-742,
#2894 does not touch the file - and a three-way merge of this row against #2897 conflicts once, at
the seam where both insert above the same divider, which is whichever-lands-second's to re-seat
(pack block L6).

**Legs named as broken, kept in the log instead of deleted.** Two attempts at the pytest matrix
died at collection with `ModuleNotFoundError: No module named 'tests'` - `py -3 -I` implies `-E`,
which ignores `PYTHONPATH`, so the `tests` package was unreachable; the fix was to invoke the legs
the way CI does: `python -m pytest -q` from the repository root, which resolves `src` through the
`pythonpath = ["src"]` entry in `pyproject.toml`. The first attempt at the hazard probe imported
the test module outside pytest and pulled `construction_pm` from this host's editable install at
`D:\CUBI\Documents\GitHub\cubi-served-main` rather than from this worktree, failing with
`ImportError: cannot import name '_ComposedWebsiteReports' from …production_composition`; the CR
claim needs no application code, so it is measured on the bytes. Block L4 also printed a line whose
label overstated its own expression -
`pieces where the repaired reader differs from a Linux LF read: 43089` scores the cut pieces
against the repaired ones - so L4b re-measures the claim between hosts and the figure booked above
is L4b's. No figure from a mislabelled reading is carried.

**What does not move.** No product code, no `src/` file, no workflow, no §2.1 matrix cell, and
nothing the reports legs assert: the repair is inside the reader they all call, and their names and
bodies are untouched. The fence's three claims, its plant set, its detector legs and its
dual-regime leg are byte-identical; `lf-needle-audit.py` itself is not in this unit's diff at all.
D-738 and D-741 still print `before exceptions: 1 findings, 1 suppressed` for the trees they
measured, and this row leaves those rows as written - the numbers were true of their own base,
which is the point of naming the base. Outside this register, four paths still name
`lf-needle-audit.exceptions`: the README row this unit rewrote, the fence test's rewritten intro,
and the logs of two earlier packs (`gates-key-carry.log`, `gates-rebase8.log`). They are history
and they stay.

**What this row does not claim.** That the CR ever changed a verdict: HS-032 measured 31 call sites
taking the piece whole and matched every joined-range needle on both regimes, and this unit's
four-way run agrees. What changed is that the verdict no longer *can* move, which is the only claim
the fence makes. It also does not claim the exception file was wrong to exist: it was the honest
way for a fence to hold a hazard it did not own, and the unit that owned it took it out.

**Rule 4.** Booked once, here. Its own landing is not booked separately.

### D-745 — PWRC-22: a witness that compares a page count to a number it never measured is refused, and the
comparison becomes the run's own

**Why this row exists.** PWRC-19 (#2894, D-734) left the legend question open in CI on one condition: the fix
would have to earn its green witness, and the dispatch would then run the scenarios behind it. Run 52435443388 -
`line5-browser-witness.yml`, dispatched with `harness=project-website-v26.mjs` and `sha=19a0d31c39` on the default
ref, created 2026-12-29T02:44:43Z and finished 03:08:46Z - did both. The plan job succeeded, scenario 01 passed,
and the suite reached scenario 06 and stopped there with
`ASSERTION_FAILED: the graphics-free republish served 21 pages` at
`apps/web/e2e/project-website-v26.mjs:791`. The job failed at 'Run project-website-v26.mjs against the served
preview' and at 'Gate the artifact on the tested commit'. The report holds `gitHead == testedCodeSha ==
19a0d31c39…`, `status: failed`, `passed: 5`, `failed: 1`, ids 01 through 06, and zero exceptions, console errors
or API failures.

**What closed on the way.** Scenario 01's own `legendReads` are
`{"ms":0,"graphics":"Graphics","graphicsHtml":"<legend>Graphics</legend>"}` and the same at `ms:200`. Three
dispatches had reported the label as "Graphic" while the markup beside it read "Graphics" (D-732); PWRC-21's
template-literal escape is now proven in CI, and the question PWRC-19 booked as open is answered by the artifact
rather than by this row's reading of it.

**The diagnosis, and what ruled the product out.** Line 791 compared the graphics-free republish to the literal
`8`. The same run measured the plain site at 21 pages in its own scenario 02 (`pages: 21`,
`directory: row79-witness-site`), and `src/construction_pm/project_website.py` computes `page_count=len(files)`
(:1727, :1753, :1893) with the graphics pages added into that same `files` dict (`graphics/index.html`,
`graphics/<index>.html`) - so clearing the assignment returns exactly the plain set, and 21 is the product being
right. `git log -S` puts the literals in `b68d3eb0d` (PUB-001b, #2848, authored 2026-12-26T08:18:08+03:30) and
their copy into the reports scenarios in `e04129086` (PUB-001c, #2853). They were never a measurement either: the
pack ledger row 86 cites - `docs/workspace/evidence/project-website-v26-ci-51871587624/witness.json`, run
51871587624 on `e1c1cac1e`, `status: passed`, 6 scenarios - recorded scenario 02 at **21 pages** at
2026-12-26T00:36:09.963Z, four hours before `b68d3eb0d` wrote the `8`, and its scenario 06 is still 'Close
dismisses the dialog', so no CI run has ever executed the graphics or reports comparisons. Where the 8 came from
is not recoverable from the evidence in the tree, and this row does not pretend otherwise.

**The repair.** Scenario 02 stores what it measured (`plainPages = pages;`, after its own floor), and scenarios 06
and 07 compare against it: a graphics site publishes `pages > plainPages`, a graphics-free republish serves
`Number(savedRow.cells[5]) === plainPages`, and the reports pair repeats both. Each comparison is preceded by
`assert(plainPages > 0, "scenario 02 never measured the plain page set")`, because an unset zero would otherwise
satisfy an equality vacuously. The message text now names the number it compared to. 13 added, 4 removed across
six hunks; `apps/web/e2e/project-website-v26.mjs` went 74,616 B / 1,194 CRLF / sha256 `744312666e` to 75,518 B /
1,203 CRLF / 0 bare LF / `b5a2fc6ee7`, with `git diff --check` clean and the file's CRLF regime preserved.

**The guard, and the mistake it caught in its own first draft.**
`tests/test_pwrc22_plain_page_count.py` books eleven legs: no page-count comparison anywhere in the harness
against a numeric literal; four planted controls that put each retired line back and require a conviction; a
`> 0` floor planted outside the measuring scenario, which is a pin and refuses; the wiring of `plainPages` from
declaration to store to both readers; the shipped and retired predicates executed by node against the numbers the
committed report carries; the report's own identity and tallies; and the arithmetic that keeps row 86 un-booked.
The first version of the pattern was `(cells\[5\]|\bpages)\s*(op)\s*(\d+)`, which walks straight past
`Number(savedRow.cells[5]) === 8` because the closing paren sits between the operand and the comparison - and it
was the planted controls, not the author, that said so. The shipped pattern carries the paren.

**Alternatives refused.** Deleting the two comparisons: they are what PUB-001b and PUB-001c claim, and a witness
that stops asserting the publish directory is weaker, not honest. Recomputing the expected count from the
builder's page kinds inside the harness: that re-implements the product in the instrument that is supposed to be
fooled by it. Pinning `21`: the same defect with a fresher number, and the reason this unit exists.

**Verification, all of it printed into this unit's pack.** `node --check` rc=0. The shared selector suite
`apps/web/e2e/harness-selectors.test.mjs` 71 tests, 71 pass, 0 fail - including the leg that no witness ships an
escape its own evaluate template eats. `preflight-witness-hooks.mjs` on the landed head's copy and on the repaired
file: `attr names 33/33`, `attr=value pairs 27/27`, `command ids 1/1`, `api routes 3/3`, `PREFLIGHT GREEN`, and the
two profiles identical on all seven lines once the line that names the audited file is excluded (sha256
`29151f0f60`). `tests/test_pwrc20_legend_trace.py`, `tests/test_e2e_harness_register_census.py` and the new file
together: 57 passed in 89.62s. One reading in the log is superseded rather than deleted: the first artifact fetch
asked `repos/…/actions/runs/<run>/artifacts/<id>/zip` and got 404; the endpoint that works is
`repos/{owner}/{repo}/actions/artifacts/{id}/zip`, and `logs/witness-run.log` keeps both attempts.

**What this row does not claim.** That ledger row 86 is re-booked. It is not: a VERIFIED row may only cite a run
on a main-reachable head, and this artifact is a failure that reached six of the ten scenarios the shipped file
declares. Row 86 keeps its own citation until the green ten-scenario witness runs on the sha this repair lands at,
which is PWRC-23 and is the two-step sequence D-734 set. Nor does it claim the growth comparisons
(`pages > plainPages`) have run in CI: the equality is what the red proved, and the strict inequality is what the
product's `len(files)` construction says must hold. It leaves the §2 PUB-001 row of the traceability matrix
untouched, and PUB-001b's owed browser leg (task #26) owed. Nor does this unit re-emit `key-head-claims.tsv`: that table derives from the keyboard parity matrix, which is not a path this row moves, and its derivation reads the ref inventory of whatever clone runs it, so re-emitting here would publish this laptop's fetch state rather than a fact about main (`logs/kb07-readings.log`). No product code, no `src/`, no workflow, no §2.1 cell
moved.

**Rule 4.** Booked once, here. D-745 was taken above every number in flight: landed main carries 73 headings and
a max of D-744, and the survey in `logs/seam-survey.log` prints #2897 (max 743), #2894 (no register change among
its 51 paths) and #2882 (max 744) before this row was written. The survey was then re-run live after main moved to `e0a8bde6b4` (KB-07, #2902), across every ref this clone can see - 2,099 remote branches and 2,576 pull heads, 4 of which book a heading main does not carry and all 4 of those are D-742 - and none of them books D-745, so the number stands (`logs/number-recheck.log`). A duplicated heading is what `register-decision-numbers.mjs --check` refuses, and the #2897/#2882 pair is that refusal waiting to happen; this row neither renumbers them nor joins them.

### D-746 — ADM-004q: one stored code takes an edit verb and its values take a colour, so four
parity rows move GAP to PARTIAL, and the walk was dispatched ten times because the read set the
browser boots moved under it nine times

**Why this row exists.** D-731 booked six of the nine activity-code rows as gaps on two shipped
grounds: there was no field to hold a colour (`P6CodeValue` is id, value and description -
`p6_code_repository.py:74-78`) and no verb behind the Modify step (`privilege_gates.py:872-883`:
only POST has a handler standing on the box). Both are false on this head, which is what this
unit was booked to make true. Help's chapter 3 gives three procedures to one stored row - Edit
global activity codes, Edit global activity code values, and Edit color of global activity code
value (docs/reference/help/engineering-v26/pages.txt:8102-8113, :8117-8128, :8132-8159, printed
p. 147) - and to the create it gives a default and a rule: "The color for each new activity code
value defaults to blue" (:8092) and the column-disable sentence at :8093-8094. The number this
row books is D-746 because main took every number this row reached while the booking was still
uncommitted: `ac69e2149` (#2888, HS-034) published `### D-740` for its own row at line 3686 of
its copy of this register; `fe23e4fff` (#2892, HS-035) published `### D-741` for its own row at
line 3822 of its copy of this register; `e7ba5f940` (#2897, HS-036) published `### D-742` for
its own row at line 4623 of its copy of this register; and `0f35b08af` (#2903, PWRC-22)
published `### D-745` for its own row at line 5149 of its copy of this register. D-740 had
itself arrived from D-739 in a0084fff8, when 998a6efe1 (#2884, HS-033) took D-739, and
`register-decision-numbers.mjs --check --base=4e74a0cc4` is what turned each collision into a
refusal before the row was filed rather than after it landed. Each escape cost the browser a
run, because moving a number out of the way is a text edit inside paths the harness imports:
`8ff510ead` moved 18 references over 11 tracked files to leave D-740, `17a20f064` moved 26
references over 14 tracked files to leave D-741, `ff01f05aa` moved 34 references over 16 tracked
files of the 20 its commit touched to leave D-742 and `7ad59808e` moved 34 references over 16
tracked files to leave D-745 - the identical read-set shape every time, 15 references inside 8
of the paths the walk boots (4 under `src/construction_pm`, 3 under `apps/web/src`, 1 the
harness itself), because it is the same text moving one place further. A comment line is still a
byte the browser imports, so run 52230245371 died with the first renumber, run 52250994738 with
the second, run 52495153123 with the third and run 52523564562 with the fourth. Run 52276185402
was the third dispatch, booted on `17a20f064`, and it died too - not from this unit's numbering
but from main's `a6bc9a525` (#2887), whose 58 paths put 21 of them under `src/construction_pm`,
carried in by `f5662d170`. Run 52359691177 was the fourth, booted on `f5662d170`, and main's
`f42ec8ede` (#2895) took that certificate the same way with a single path -
`apps/web/e2e/preview-e2e.mjs`, which the preview page imports - carried in by `33f6c1806`. Run
52372959365 was the fifth, booted on `33f6c1806`. Main's landing `e846835f1` (#2872) then took
that certificate the same way the others did: 66 paths of its own by +5,949/-88 lines, of which
25 are documents and 8 fall inside the six scopes this walk boots - 4 under
`src/construction_pm` and 4 under `apps/web/src`, the project-website persistence and routes on
one side and its client pair on the other - carried in by `1b1c412aa`. Run 52386537841 was the
sixth, booted on `1b1c412aa`. Main's landing `94b776b56` (#2900) then took that certificate the
same way the others did: 31 paths of its own by +6,264/-32 lines, of which 5 are documents and
14 fall inside the six scopes this walk boots - 13 under `src/construction_pm` (11 of them the
new `ai_providers` package, plus `http/production_composition.py` and
`http/project_lifecycle_routes.py`) and the walk's own boot module
`apps/web/e2e/preview-e2e.mjs` - carried in by `fbb8b1cff`. Run 52495153123, the seventh
dispatch booted on `fbb8b1cff`, died under this unit's own numbering: `ff01f05aa` moved this
row's 34 references from D-742 to D-745 over 16 files, 8 of them inside the six scopes the walk
boots (15 comment lines, the same shape as every earlier renumber), and run 52523564562 replaced
it as the eighth; Run 52523564562, the eighth dispatch booted on `985eed7fd`, died under this
unit's own numbering: `7ad59808e` moved this row's 34 references from D-745 to D-746 over 16
files, 8 of them inside the six scopes the walk boots (15 comment lines, the same shape as every
earlier renumber), and run 52589342182 replaced it as the ninth; Run 52589342182, the ninth
dispatch booted on `76041e1a4`, died under main rather than under this unit's numbering: its
`04e2cc63f` (#2904) came in through the merge `df6dc7bdf`, which moved 10 paths with 1 inside
the six scopes (the boot module `apps/web/e2e/preview-e2e.mjs`), and run 52606381358 replaced it
as the tenth. Run 52606381358 below is the tenth dispatch, booted on `df6dc7bdf`. 6 references
to this unit's number in its 2 evidence scripts moved with each renumber. 26 main commits have
landed since the walk was first booked on `8a541ad60` - `371ce8b8d` (#2885), which grew D-739's
row and separated its heading; `38e754924` (#2886), which guards a key-matrix carry naming an
unreadable commit; `ac69e2149` (#2888), which took D-740 for HS-034; `ef4d11c9b` (#2889), which
re-booked three suite-register rows on a witness at main's own tip; `843c636be` (#2890), which
books #2888's landing as a follow-up paragraph on D-740's own row; `2a4ebced6` (#2891), which
adjudicates twelve keyboard letter collisions from the dumps and repairs K026's basis in the
instrument; `fe23e4fff` (#2892), which took D-741 for HS-035 and so moved this unit a second
time; `cdd1f4806` (#2893), which counts the drift tool's landed lines whole and books D-741's
own landing; `a6bc9a525` (#2887), which ships the assistant's output contracts; `f42ec8ede`
(#2895), which makes the activities tab read the schedule it is served; `e846835f1` (#2872),
which lets line3's Display Properties dialog edit one scheme element at a time; `057f49c20`
(#2896), which adjudicates the keyboard matrix's 17 Enterprise absences and holds all 136
keyboard rows to their basis; `0e048ea02` (#2898), which re-derives the carry provenance on main
after #2896's squash, attribution only; `317b54142` (#2899), which re-emits the key-matrix carry
on landed main so its provenance names reachable commits; `19a0d31c3` (#2901), which normalises
the reports Help read so the LF fence keeps no exception, and deletes the needle audit's
exception list with it; `e0a8bde6b` (#2902), which derives the keyboard register's head claims
from git so every commit it names is one a reader can open, and repairs the cell that rested its
authority on a head no ref holds; `94b776b56` (#2900), which ships the unified provider router
channel and its activation validation; `e7ba5f940` (#2897), which refuses host-dependent needles
from the fence without being told to, and filed its row as `### D-742`; `0f35b08af` (#2903),
which compares the reports witness's page counts to what the run measured, and filed its row as
`### D-745`; `04e2cc63f` (#2904), which binds the Engineering wbs tab to served P6 reads and
files no decision row of its own; `2c27d98cf` (#2907), which keys the element fixture by the
names the panel publishes and filed its row as `### D-747`; `4ba52e7c5` (#2905), which gives the
Reports rollup fixture a name no other string can answer with and files no decision row of its
own; `54baf1537` (#2908), which restates the landing its own row booked as measured after the
squash and files no decision row of its own; `4974122b9` (#2906), which makes every file a
ledger names one a reader can open, and files no decision row of its own; `11244cb0e` (#2910),
which re-derives the carry provenance so main can read it after the squash that moved it, and
files no decision row of its own; and `4e74a0cc4` (#2909), which refuses a fence `--except` list
it cannot read instead of walking over it, and filed its row as `### D-748` - and the branch
carries them through 23 merges of main: `321a08000`, `8f1cd1fbd`, `bd80a0905`, `a0bd39c05`,
`466672a68`, `61c741b87`, `f5662d170`, `33f6c1806`, `1b1c412aa`, `52f89fa3f`, `ad1c63b79`,
`4b681178f`, `9d1635c5b`, `fbb8b1cff`, `985eed7fd`, `76041e1a4`, `df6dc7bdf`, `5648d7d88`,
`eb1c9fdf1`, `1eb35758f`, `2501c75db`, `a654e8e04`, `0bc723276`. Eighteen of those merges cost
no run and five did, and the claim is per merge rather than in aggregate: against its own first
parent, `321a08000` carried `38e754924` (#2886) and moved 8 paths by +339/-58 lines, 0 of them
in the read set; `8f1cd1fbd` carried `ef4d11c9b` (#2889) and moved 20 paths by +2,068/-19 lines,
0 of them in the read set; `bd80a0905` carried `843c636be` (#2890) and moved 1 path by +38/-0
lines, 0 of them in the read set; `a0bd39c05` carried `2a4ebced6` (#2891) and moved 11 paths by
+1,378/-97 lines, 0 of them in the read set; `466672a68` carried `fe23e4fff` (#2892) and moved 4
paths by +632/-2 lines, 0 of them in the read set; `61c741b87` carried `cdd1f4806` (#2893) and
moved 4 paths by +185/-10 lines, 0 of them in the read set; `f5662d170` carried `a6bc9a525`
(#2887) and moved 58 paths by +15,978/-393 lines, 21 of them in the read set and every one of
those 21 under `src/construction_pm`; `33f6c1806` carried `f42ec8ede` (#2895) and moved 11 paths
by +2,814/-99 lines, 1 of them in the read set - the e2e module the preview page boots,
`apps/web/e2e/preview-e2e.mjs`; `1b1c412aa` carried `e846835f1` (#2872) and moved 66 paths by
+5,949/-88 lines, 8 of them in the read set - 4 under `src/construction_pm`
(deployment/migrations.py, http/project_website_routes.py, project_website.py,
project_website_persistence.py) and 4 under `apps/web/src` (project-website-api.test.ts,
project-website-api.ts, workspace-project-website.test.ts, workspace-project-website.ts);
`52f89fa3f` carried `057f49c20` (#2896) and moved 12 paths by +2,572/-328 lines, 0 of them in
the read set; `ad1c63b79` carried `317b54142` (#2899) and moved 5 paths by +578/-36 lines, 0 of
them in the read set; `4b681178f` carried `19a0d31c3` (#2901) and moved 7 paths by +881/-38
lines, 0 of them in the read set; `9d1635c5b` carried `e0a8bde6b` (#2902) and moved 9 paths by
+897/-68 lines, 0 of them in the read set; `fbb8b1cff` carried `94b776b56` (#2900) and moved 31
paths by +6,264/-32 lines, 14 of them in the read set - 13 under `src/construction_pm`
(ai_providers/__init__.py, ai_providers/base.py, ai_providers/contracts.py,
ai_providers/live_reads.py, ai_providers/mimo.py, ai_providers/minimax.py,
ai_providers/registry.py, ai_providers/router.py, ai_providers/status_ladder.py,
ai_providers/transport.py, ai_providers/turn.py, http/production_composition.py,
http/project_lifecycle_routes.py) and the boot module `apps/web/e2e/preview-e2e.mjs`;
`985eed7fd` carried `e7ba5f940` (#2897) and moved 4 paths by +714/-383 lines, 0 of them in the
read set; `76041e1a4` carried `0f35b08af` (#2903) and moved 20 paths by +2,215/-4 lines, 0 of
them in the read set; `df6dc7bdf` carried `04e2cc63f` (#2904) and moved 10 paths by +3,116/-224
lines, 1 of them in the read set - the e2e module the preview page boots,
`apps/web/e2e/preview-e2e.mjs`; `5648d7d88` carried `2c27d98cf` (#2907) and moved 15 paths by
+1,468/-5 lines, 0 of them in the read set; `eb1c9fdf1` carried `4ba52e7c5` (#2905) and moved 2
paths by +61/-2 lines, 0 of them in the read set; `1eb35758f` carried `54baf1537` (#2908) and
moved 1 path by +35/-0 lines, 0 of them in the read set; `2501c75db` carried `4974122b9` (#2906)
and moved 11 paths by +1,044/-43 lines, 0 of them in the read set; `a654e8e04` carried
`11244cb0e` (#2910) and moved 4 paths by +23/-5 lines, 0 of them in the read set; and
`0bc723276` carried `4e74a0cc4` (#2909) and moved 4 paths by +299/-13 lines, 0 of them in the
read set. So the read set moved nine times on this branch: four times by this unit's own
numbering, which is text this unit wrote and can point at line by line, and five times by main's
own work, which is text this unit never touched. The newest voider is main's own work rather
than this unit's text: `04e2cc63f` (#2904) came in through the merge `df6dc7bdf`, which moved 10
paths by +3,116/-224 lines with 1 of them inside the six scopes -
`apps/web/e2e/preview-e2e.mjs`, the module the preview page boots - and that merge is the head
this certificate booted, so the commit that killed the last run and the head the new one stands
on are one commit. The renumbers before it were priced differently, and the last two say so:
`ff01f05aa` voided run 52495153123 to move this row out of the way of `e7ba5f940` (#2897), which
came in through `985eed7fd` over 4 paths with 0 inside the six scopes and `7ad59808e` voided run
52523564562 to move this row out of the way of `0f35b08af` (#2903), which came in through
`76041e1a4` over 20 paths with 0 inside the six scopes. That is why this row stands on a tenth
dispatch instead of the third it booked and the fourth, fifth, sixth, seventh, eighth and ninth
it paid for. What did not move across any of the five merges that cost a run is the part a
reader might expect to matter most: the harness itself, the shared `witness-boot.mjs` and the
workflow that runs them are byte-identical between each of those merges and its own first
parent, so the five re-dispatches are priced only by what the served page actually boots -
`f5662d170` (#2887): 21 under `src/construction_pm`; `33f6c1806` (#2895): the boot module
`apps/web/e2e/preview-e2e.mjs`; `1b1c412aa` (#2872): 4 under `src/construction_pm` and 4 under
`apps/web/src`; `fbb8b1cff` (#2900): 13 under `src/construction_pm` and the boot module
`apps/web/e2e/preview-e2e.mjs`; and `df6dc7bdf` (#2904): the boot module
`apps/web/e2e/preview-e2e.mjs` - not by a guess about whether assistant contracts or a provider
router could affect a code dictionary. The instrument that owns that question,
`prove_walked_surface_q.py` run against the head this booking is measured on, exits PROVEN with
0 paths inside the read set differing; its whole-tree count is not quoted here because the
booking commit itself changes it, while the read-set count is exactly what the certificate
depends on. The claim that nothing this row cites shifted rests on the citation instrument named
below, which re-reads every leg on the merged tree rather than on the head the walk booted.

**What the server ships.** `src/construction_pm/p6_code_repository.py`:
`CODE_VALUE_COLOUR_DEFAULT` at :69 and `CODE_VALUE_COLOUR_REMOVED` at :70; `P6CodeValue` at
:75-97 with the field at :94 normalised in `__post_init__` (:96-97) through
`normalise_value_colour` at :109-120 - a named colour refused, a blank answered as Help's blue,
white kept as a colour because a removal is an operator's answer; the stored payload widened to
four items at :172-173 and a three-item entry read back as that default at :176-189 instead of
as an invented absence. The edit guard is one function for both engines (:395-419) because this
file's history already showed what a rule written twice does - `list()` answered `None` on one
engine and a tuple on the other - and it refuses by name: subject area, scope kind and scope key
answer `IMMUTABLE_CODE_IDENTITY` (:416-417) and a stale revision answers `REVISION_CONFLICT`
(:414-415). `src/construction_pm/p6_code_api.py`: the DTO returns the colour (:100 in
`p6_code_api.py:79-105`), `update` (:302-341) and `update_global` (:343-373) share the edit
path, and `_bound_value_depth` (:376-398) measures the tree ceiling on the values an edit writes
through the same `DataLimits` call a create uses, so D-44's owner exemption covers both.
`project_lifecycle_routes.py`: one PUT branch at :11100-11162 - its reason in the comment at
:11101-11108, the Chapter 12 box reached through the same matrix bridge the create uses
(:11124-11126), the whole-row body read at :11131-11148, and the refusals keeping their own
names at :11149-11159 (404 `P6_CODE_NOT_FOUND`, 409 `REVISION_CONFLICT` /
`IMMUTABLE_CODE_IDENTITY` with messageKey `error.p6.code.edit_conflict`, 400 for anything else).
PATCH stays unimplemented rather than half-implemented and DELETE belongs to the delete unit,
which is what the shipped gate comment now says (`privilege_gates.py:872-877`, verb-to-box map
:878-883, permission numbers :295-296).

**What the client ships.** `apps/web/src/workspace-dialogs.ts`: a Color column header (:3433)
whose cell paints one chip per stored value and names the value it colours (:5075-5081); a
Modify control naming the row it opens (:5085); the edit block Help's Modify step implies
(:5117-5126) with one colour input per row, an Add row with its own (:5139-5144), the note that
states which rule the window is standing on (:5146-5154), the refusal line (:5155) and the
`update` action (:5157). `apps/web/src/workspace-code-dictionary.ts`: `CodeDictionaryAction`
:470, `CodeEditValue` :473, `readCodeEditForm` :520-545, `validateCodeEdit` :584-644, and the
refusal sentences at :349-452. `apps/web/src/main.ts`: `applyCodeDictionary` :5489-5557
unchanged, `applyCodeDictionaryEdit` :5574-5637 - where `edit` writes nothing and seeds the
block from the row the read returned, `update` validates, sends one PUT and re-reads before it
calls anything stored, and a refusal keeps the typed draft so the operator sees what was
rejected.

**What the served browser measured.** github-actions run 52606381358, dispatched on this
branch's merged head with `harness=adm004p-global-activity-codes-v26.mjs` and
`sha=df6dc7bdfe3978807d77b31707955ae73c4ffd9f`: status passed, 9 scenarios / 9 pass / 0 fail,
capturedAt 2026-12-29T20:25:42.855Z, finishedAt 2026-12-29T20:26:25.081Z, `gitHead ==
testedCodeSha == df6dc7bdfe3978807d77b31707955ae73c4ffd9f`, artifact 13 files / 2,499,222 bytes
over the run's evidence tree (the witness dir holds 11 of them: 10 screenshots and a
witness.json of 33,813 bytes). The census the harness signs for its own writes: `editCensus`
total 4 (byScenario 01:0,02:0,03:0,04:0,05:0,06:0,07:1,08:2,09:1) = 2 accepted + 1 conflict + 1
denied, 0 unresponded, 0 on another project; `codesWrites` 3 POSTs (scenarios 02,03,06);
`verbProbes` 2 - PATCH 404 ROUTE_NOT_FOUND; DELETE 404 ROUTE_NOT_FOUND with the row still listed
(ADM004PGLOB); `sessionWrites` 8; `otherWrites` 0; noise attribution claimed 5 / unclaimed 0 /
unusedClaims 0 over the 5 raw API failures (404 at 05; 404 at 05; 403 at 06; 409 at 08; 403 at
09) out of 999 responses; 0 exceptions, 0 console errors, 0 apiFailures. Scenario 05 counts the
shipped half and the absent half with one instrument: colourChips 1 against rows 1,
colourControls 1, colorInputs 1, editBlocks 0 before any press, and maxLengthControls 0,
editControls 0, deleteControls 0, shiftControls 0, scopePicker 0, epsOptions 0 all 0 - the same
counters each reporting 1 while the plant is up (7 of 7 at 1 over 5 planted nodes,
`mutant.planted` true in the artifact). Scenario 07 seeds from the read (`#0000ff`, chip
`#0000FF`), paints `#FF8800`, sends 1 PUT whose body carries the whole row
(code_id,name,scope_key,scope_kind,values), and four readings agree - the answer, the reload,
the wire and the tenant's other project, which sent 0 writes to see it; the walk landed on
`preview-nse-02` from session project `preview-rps-01` and had to reopen (`hadToReopen true`).
Scenario 08 renames to Adm004q Witness Renamed for 200 and survives a reload, and the
moving-identity probe (`subject_area` ACTIVITY) is refused 409 `IMMUTABLE_CODE_IDENTITY` while
the stored colour stays `#FF8800`. Scenario 09 refuses twice before the wire with 0 PUTs sent
(half-filled Add row (Adm004qHalfRow put=0); duplicate value id (draft kept put=0)) and then
takes the served 403. The head this run booted is the merge that carried main's `04e2cc63f` in,
and it is also the merge that cost the walk its ninth certificate: 10 paths by +3,116/-224
lines, 1 of them inside the six scopes, and that one is the preview page's own boot module
`apps/web/e2e/preview-e2e.mjs` - so this dispatch was priced by a file main landed, while the
renumber `7ad59808e` priced the eighth dispatch by moving 34 references with 15 of them inside
those same scopes. The write census is unchanged across all ten certificates this unit booked -
4 edits (`editCensus` total, 2 accepted + 1 conflict + 1 denied) over 999, 1,000, 997, 996, 999,
996, 999, 997, 997 and 999 responses for runs 52230245371, 52250994738, 52276185402,
52359691177, 52372959365, 52386537841, 52495153123, 52523564562, 52589342182 and 52606381358,
with the same `byScenario` string `01:0,02:0,03:0,04:0,05:0,06:0,07:1,08:2,09:1` and the same
three `codesWrites` POSTs (02,03,06). The new artifact differs from the one it replaced in 32 of
698 signed leaves, and every one of them is the run's own port, timestamp, stamped head or
response count; the other 666 leaves, which hold the planted census, the verb probes, the
per-scenario counters and the write ledgers, are byte-identical - so nothing in what this row
claims rests on a difference the five merges made, and nothing rests on ignoring them either.

**What the walk had to learn about itself.** Five premises were false on this host and each
became an assertion rather than a retry. A press is a coordinate: the rehearsal died at scenario
06 on `the reload control does not own its press point:
{"ownsPoint":false,"disabled":false,"rect":{"x":410,"y":437,"w":70,"h":32}}`, so a probe now
records what covers the point and the viewport beside the rect, and the booked walk reports
`reloadButton` ownsPoint true at x879 y386 w69 h32. The write count was a read count:
`scenarioWrites(id)` (:903) filters the four write verbs out of the request bucket instead of
trusting its length. The walk did not know which project it stood on: `activeProject(page)`
(:900) reads `.cp-workspace`'s dataset, and `reloginAs` returns `chooserLandedOn` and
`hadToReopen` (:981) - scenario 07 books session project `preview-rps-01`, `chooserLandedOn
preview-nse-02`, `hadToReopen true` rather than assuming it stayed put. An open window is a
condition, not a hope: the rail open now refuses while any dialog is still up (:708-709). And
the planted census aborted the first dispatch, run 52215418973 (verdict RED, 4 pass / 5 fail,
06-09 unmeasured), because `mutantCount` was inside the every-delta-is-1 set: five controls
carry five markers against a clean window, so a delta is the wrong unit and the assertion is
`sighted.mutantCount === planted.nodes`, with the reason named in the harness comment at
:1500-1506.

**What this row does not claim.** Rows 134 and 135 stay GAP: no verb deletes a code, and a value
has no address of its own - dropping one is expressible only as a whole-list re-statement,
proven in pytest (`tests/test_adm004q_code_edit.py:281-297`) and never sent as an accepted write
on a row the tenant shares. Max Length, the placement arrows and Shift Up/Down are still not
drawn; no Visualizer exists, so the colour has a stored side and no consumer; and the printed
rule that the Color column is disabled without the Edit Global Activity Codes box is unreachable
on this preview, because the client keys it on `PRIVILEGE_DENIED` (`apps/web/src/main.ts:5619`)
while the served refusal answers `AUTHORIZATION_PERMISSION_DENIED`. That is measured, not
assumed: scenario 09 reports `colourColumnDisabled: [false]` and `blockedNoteNamesMatrix:
false`, so the harness asserts the rule as a rule (:1892-1894) and books the gap instead of
claiming the column went dark. ADM-002 stays WIRED_WRITE; the Dictionaries family is still off
on a first run.

**Ledger consequence.** 46 rows of `docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv`
were rewritten on the walked head: 130, 131, 132 and 133 move GAP to PARTIAL; 134 and 135 keep
GAP on rewritten grounds (no verb deletes, and an edit is not a delete); 127, 128 and 129 keep
PARTIAL with the clauses this unit falsified removed and their stale legs re-pinned (`:23-24` to
`:24-25`, `:48-63` to `:49-64`, `:74-78` to the four-field record). The scored table reads
PARTIAL 98 / GAP 34 / MATCH 58 / DOCUMENTED_DIVERGENCE 2 of 192 rows,
`build-help-coverage-matrix.mjs` regenerated 46 rows of `help-coverage-matrix.tsv`, and the
suite register's 141st data row (file line 142) moves from main's VERIFIED 6+0-6 (cited
`github-actions run 52060071694 (line5-browser-witness)`, the six-scenario walk ADM-004p booked)
to VERIFIED 9+0-9 on run 52606381358 through `scenario-register-row-sync.mjs --apply` over the
downloaded artifact - 1 row ready, 0 refusals, and the tool's own condition that every rewritten
row traces to an artifact whose gitHead equals the witnessed head. The ledger that keeps that
booking honest is `docs/qa/tools/v26-help-parity-audit/line5-closure-census.mjs`, which pins
each witnessed harness at the scenario count its green artifact stamped: the pin moves 9 -> 9
with this re-book, so a re-run that loses one of the nine turns that file red instead of leaving
the row's VERIFIED unguarded, and the census reads GREEN over the same 141 rows. D-731's row
carries a carried-forward paragraph naming what this unit falsified, and the copy of that clause
inside its old evidence script
(`docs/workspace/evidence/adm004p-global-activity-codes-2026-12-26/insert_decision_entry.py:55`)
is left as it ran, because an evidence script records a write rather than claiming a fact about
the product.

**Gates over the branch, and this row's own measurement.** py -3 -I -m pytest over
tests/test_adm004q_code_edit.py plus the seven ledger files reads 95 passed, 0 skipped, 0 failed
in 954.62 s, exit 0, and the branch's new tests/test_p6_code_postgres.py - the only file of this
unit carrying live legs - reads 7 passed, 3 skipped, 0 failed in 5.55 s, exit 0, with all three
@pytest.mark.postgres legs skipping on the reason the file prints at
tests/test_p6_code_postgres.py:125 (`P6_TEST_POSTGRES_DSN is not configured`) rather than being
booked as passes. 3 unknown-marker warnings ride along because the postgres mark is not
registered in pyproject.toml, which this branch inherits rather than introduces: of the 7 test
files outside docs that carry the mark, 6 are main's and this branch adds
tests/test_p6_code_postgres.py. The six apps/web/e2e suites read 6 suites, 132 top-level legs, 0
failures (harness-selectors 71/71; nav-flyout 14/14; ram-instrument 3/3; witness-boot 12/12;
witness-control 18/18; witness-teardown 14/14); tsc -p tsconfig.test.json exits 0 and the src
tests read 3255 legs over 232 files with 0 failures. build-key-matrix.mjs --check GREEN
written=0 compared=3 eol_only=0; scan-shortcut-catalogue.mjs --check OK at 27 shortcut rows
matching DESKTOP_SHORTCUTS; line5-closure-census.mjs reads GREEN over 141 register rows (toolbar
139: MATCH 84, ENTERPRISE_SCOPE 6, PARTIAL 28, GAP 15, DOCUMENTED_DIVERGENCE 5; line-5 verified
51, partial 1, zero-scenario 0) and with LINE5_CENSUS_CONTROL=1 refuses 14 planted
falsifications - the pin this unit moved 6 -> 9 is what makes the re-book guarded rather than
merely recorded, and the row-shape test reads 7 passed, 0 skipped, 0 failed, whose seconds this
row does not book because they measure the host. The keyboard ledger's 17 adjudication rows are
re-derived in `b2df20226` rather than re-typed, because this unit's own edit to
apps/web/src/workspace-desktop-shell.ts is what moved the blocks they pin: `b2df20226^` and
`b2df20226` differ in 40 cells of key-enterprise-adjudication.tsv (shell block line 17, shell
menus line 17, successor line 6) and in nothing else, each shift being +2 lines in 40, and the
same 40 are what `line5-closure-census.mjs` refused - run 52421949841 on `14a174888` printed
`LINE5 CLOSURE FAIL red=40` and run 52424755734 on `b2df20226` passes the leg, which is the CI
reading of the same instrument this paragraph books from the tree. Two legs of the same battery
read committed blobs and ledgers this pass never writes, so their figures come from the log
rather than from a re-run here: `register-path-claims.mjs --check` prints PATHCHECK GREEN over
396 ledger cites resolving to full-path:305,cell-qualified:43,basename-unique:48 states across
web:235,help:82,server:46,doc:30,test:3 kinds and 790 prose cites resolving to
full-path:433,basename-unique:327,suffix-unique:22,cell-qualified:8 states across
web:412,server:234,test:46,help:66,doc:16,other:11,evidence:5 kinds - the second scope being the
markdown gate main brought in with #2911, which reads this branch's own prose cites for openable
files at openable lines, and `build-toolbar-parity.mjs --check` matches the toolbar register at
139 Help rows against 139 verdicts. `key-matrix-drift-provenance.mjs --verify` reaches 11 named
commits and proves 43 carried cells across 11 of them in
`docs/qa/tools/v26-help-parity-audit/key-matrix-overrides.tsv`, and with KEY_PROV_CONTROL=1 the
same run catches all 4 planted cells and prints PROVENANCE CONTROL PASS - the GREEN is bounded
by a RED this tree produces on purpose. Whether taking main's rows back cost the keyboard ledger
a decision is a different question, and no other leg answers it: `q_kmrecheck.py` reads the two
ledgers and the generated matrix cell by cell against main's `31044a5c1`. 10 coordinates sit at
different numbers here (+1 in 2, +2 in 8), each accepted only where main's own source text lands
exactly once at the booked number and both ends of a range separately; 101 held and 10 belong to
this branch alone. Over the matrix the same reading finds 136 rows against main's 136, 86 cells
differing and 0 of them shorter than main's. Against the superseded tree the instrument convicts
the failure it was written for: `b1981749f` holds `ENG-KEY-K134.actual` at 239 characters where
main has 794; `a654e8e04` is the commit that took it back, and on the tree that lands that cell
runs 794 characters and is byte-identical to main's. The row's only remaining difference from
main's copy is the citation `workspace-desktop-shell.ts:2636 -> :2638` in
`apps/web/src/workspace-desktop-shell.ts`, whose anchor this pass re-reads from main's source
and finds alone at the booked line. register-run-claims.mjs --check reads 141 rows, 158
citations, 136 distinct runs, 21 rows citing no run, 0 cited runs absent from the map and 0 rows
refusing over 14 disclosed claims; --control exits 0 with "ok": true, 14 claims and 21 planted
scenarios, every one flipped. register-decision-numbers.mjs --check --base=31044a5c1 reads 78
row headings, 78 distinct, max D-748, 0 duplicated, 0 malformed, 196 lead-in paragraphs, 0
glued, 77/78 headings separated, 1 flush (1 sheltered, 0 stale), dividers at 5825, against base
31044a5c1 77 headings, 0 lost here, 7 claims, 0 refusing - the instrument that owns the
numbering this row had to move four times, when main published `### D-740` for HS-034 in
`ac69e2149 #2888`, main published `### D-741` for HS-035 in `fe23e4fff #2892`, main published
`### D-742` for HS-036 in `e7ba5f940 #2897` and main published `### D-745` for PWRC-22 in
`0f35b08af #2903`, and the same one that refuses a rules divider with no blank line above it.
audit_cite_drift.py in this directory, over the verdict rows, both matrix rows and both register
entries, resolves 224 legs with 0 drifted, 0 unplaceable names and 0 files missing, 25 carried
and 106 new, 49 re-pinned by this unit, 5 rewritten in place by this branch and 0 moved, and
writes nothing; its --plant control prints `CONTROL PASS: both halves of the instrument can
fail` on 2 convictions, the second naming 34 legs of the base copies of ADM-004p's cell and
D-731's entry that no longer land where they were written. prove_walked_surface_q.py here asks
the same question over the whole read set rather than the paths the matrix names: run against
HEAD it reports 0 of the 45 paths differing from the witnessed head falling inside the six
scopes the walk boots, because `df6dc7bdf` - stamped in both gitHead and testedCodeSha of run
52606381358 - is that head. What has landed on this branch since is `5648d7d88` took main's
`2c27d98cf` in and moved 0 of the six scopes behind it, `eb1c9fdf1` took main's `4ba52e7c5` in
and moved 0 of the six scopes behind it, `1eb35758f` took main's `54baf1537` in and moved 0 of
the six scopes behind it, `2501c75db` took main's `4974122b9` in and moved 0 of the six scopes
behind it, `a654e8e04` took main's `11244cb0e` in and moved 0 of the six scopes behind it,
`0bc723276` took main's `4e74a0cc4` in and moved 0 of the six scopes behind it and `a70300c95`
took main's `31044a5c1` in and moved 0 of the six scopes behind it, so the certificate survives
all of them and none of them owes a further dispatch, plus this booking's own ledger text. The
same scopes price the nine moves that certificate has had: `8ff510ead` rewrote 15 comment lines
across 8 of them and voided run 52230245371 on `8a541ad60`, `17a20f064` rewrote the same 15
across the same 8 and voided run 52250994738, `ff01f05aa` moved the same 15 lines across the
same 8 paths and voided run 52495153123 and `7ad59808e` moved the same 15 lines across the same
8 paths and voided run 52523564562 - the identical shape all four times, because it is the same
text moving one place further. Main's own landings cost the other five: the merge `f5662d170`
carrying `a6bc9a525 #2887` moved 21 paths of the six scopes behind it (21 under
`src/construction_pm`) to void run 52276185402, the merge `33f6c1806` carrying `f42ec8ede #2895`
moved 1 path of the six scopes behind it (1 under `apps/web/e2e`) -
`apps/web/e2e/preview-e2e.mjs`, a module the preview page boots - to void run 52359691177, the
merge `1b1c412aa` carrying `e846835f1 #2872` moved 8 paths of the six scopes behind it (4 under
`src/construction_pm`, 4 under `apps/web/src`) to void run 52372959365, the merge `fbb8b1cff`
carrying `94b776b56 #2900` moved 14 paths of the six scopes behind it (13 under
`src/construction_pm`, 1 under `apps/web/e2e`) to void run 52386537841 and the merge `df6dc7bdf`
carrying `04e2cc63f #2904` moved 1 path of the six scopes behind it (1 under `apps/web/e2e`) -
`apps/web/e2e/preview-e2e.mjs`, a module the preview page boots - to void run 52589342182. Nine
voids on one harness is why there is a tenth dispatch: each was a measurement of a moved byte
inside the read set rather than a judgement about whether the move mattered. After the squash
the instrument runs again with main's tip as the compared rev, which is the reading that says
the landed tree still carries what the browser booted. This entry's own shape, measured after
the write it describes rather than before it: 5836 split-lines and 516884 bytes, the heading at
5306, the body ending at 5706, the rules divider now at 5825, 196 lead-in paragraphs, 519 lines
between the heading and the divider, and a widest body line of 96 characters against the 99 the
wrap regime holds - headings are exempt and this one runs to 94. The matrix row for this unit
sits at line 141 of docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md
as one line of 18057 characters and 4 cells, in a section 2.1 that reads 275 date-led rows on
HEAD and 275 with this booking. Neither ledger's numbers came out of an earlier run: the pair
was rewritten until two consecutive passes wrote byte-identical files, because the sentence you
are reading changes the counts it reports.

Carrying main's `31044a5c1` (#2911) moved coordinates this register itself cites, because that landing turned line 5's prose cites into a gate: `register-path-claims.mjs --check` now compares a second scope - the markdown documents' own prose - and on the merged tree it refused five cites, every one of them drifted by this branch's edits rather than by main's. The measured deltas are the cause: `apps/web/src/main.ts` carries +95/-14 over 11 hunks (largest at 5557, net +81 below it), `apps/web/src/workspace-desktop-shell.ts` +11/-9, and `tests/test_key_matrix_check.py` +11/-5 (net +2 above main's 488). So D-735's two cites into `tests/test_key_matrix_check.py` are re-read at :490 and :518 where main's copy held 488 and 516, D-743's moved to `tests/test_key_matrix_check.py:929` where main reads 927 and `def test_every_collision_refusal_is_proven_to_bite` sits, `CUBI_V26_USER_PREFERENCES_PARITY_2026-12-03.md` names `apps/web/src/workspace-desktop-shell.ts:2462` for main's 2460, and that document's `apps/web/src/main.ts:8402` is where main's 8321 reads - `updateWorkspaceResourcesPage(resourcesPage, {` unchanged as the needle, and the pin in `tests/test_key_matrix_check.py` carrying that row moved with it for the same reason. Old numbers are deliberately written without a colon here: #2911's gate resolves every prose cite against the tree that lands, so a coordinate main held and this tree does not is a refusal, not a citation - which is the same reason the five moved in the first place. Each move was booked only where the line at the new number is not blank and its bytes equal main's bytes at the old one, and the re-pin instrument refuses a move that fails either reading; neither derived table was edited by hand - `--emit` re-derived them and `--check` prints PATHCHECK GREEN across both scopes, after which the two legs the merge had turned red pass. The drift class is the one this row already books for its own shell edit; what #2911 changed is that prose is now gated, so a coordinate that moves is a refusal at the gate rather than a sentence that quietly stops opening.

### D-747 — PWRC-23: a witness that indexes its fixture by a key it never wrote is refused, and the read-back names the missing side

**Why this row exists.** D-745 (#2903) did what D-734 asked of a repair of that kind: it earned its green rollup, landed as `0f35b08af1`, and the witness dispatch that followed walked further than any run of `project-website-v26.mjs` had ever gone. Run 52523817441 - `line5-browser-witness.yml`, dispatched with `harness=project-website-v26.mjs` and `sha=0f35b08af1`, captured 2026-12-29T12:50:00.864Z and finished 12:50:31.500Z - passed scenarios 01 through 07 and stopped at 08 with `ASSERTION_FAILED: format_color answers "#abcdef", not undefined` at `apps/web/e2e/project-website-v26.mjs:956:9`. The judging step refused the artifact (`VERDICT refused red=1 of 1 reports (fixtures_skipped=0)`), so this is a red witness and nothing was re-booked from it.

**What the red asked, and which side of it was wrong.** The panel answered `#abcdef` - the value the same scenario had typed into `[data-pw-element-field="format_color"]` eleven lines earlier (`:941`). The `undefined` was the harness's own expected side. The fixture at `:76` spelled that key `formatColor`, so `ELEMENT_STYLE["format_color"]` has never existed and the loop at `:955` was asking the DOM by one spelling and the fixture by another: the witness demanded that a field it had just filled answer nothing. This is D-745's class seen from the other side - there a comparison against a number the run never measured, here a comparison against a key the run never wrote - and as there, the defect is in the instrument and not in the product.

**The diagnosis, and what ruled the product out.** `logs/x1-sweep-before.log` reads the whole file rather than the reported line: it finds one fixture-indexing loop in the harness, prints the contract four ways - the six `ELEMENT_STYLE` keys, the seven `data-pw-element-field="…"` names the harness types into, the eight names `ELEMENT_LINE_ORDER` takes from Help, and the six names the read-back loop produces - and convicts exactly one index, the one CI died on. The wrong spelling sat at five sites (`:76` the key, `:83` the sample style, `:941` the typing, `:1030` and `:1055` the stored-scheme assertions), all reading the same property, so nothing else in the run noticed. The product is ruled out by the same report: scenario 08's six assertions before the loop all passed inside this run (`logs/x12-assert-census.log` prints the six sites) - `:926` the element panel is ready on a new scheme, `:927` it opens blank, `:934` and `:935` the Item selector files `site-name` under the splash tab, `:936` an untouched item paints no rule, and `:952` the eight lines come back in the order Help prints them, `["color","x","y","font","size","format_color","bold","italic"]` - so the panel publishes `format_color`, in that order, and answers it. Nothing about the dialog changed under the harness either: scenario 08's 167 lines are byte-identical between `e846835f1` (PUB-001d, #2872, which wrote them) and `0f35b08af1`, and every harness hunk in between sits at lines 514-901, which is D-745's page-count repair. Two alternatives were read out rather than assumed: the only earlier CI dispatch in that window, run 52435443388 on `19a0d31c39`, stops at scenario 06 on the literal D-745 removed, and the pre-landing dispatch on `94b776b569` (run 52505720270) belongs to another line's batch - its 5,073-line log never names this harness. `logs/x3-record-census.log` counts the tree's own memory: two committed witness records for this harness, ids 01-06 in both, so 07 and 08 had no execution history at all when this unit was cut.

**The repair.** The fixture is keyed by the names the panel publishes: `formatColor` becomes `format_color` at the definition and at all four property reads, so one spelling covers the typing, the sample style and both stored-scheme assertions. In front of the loop's equality sits `assert(field in ELEMENT_STYLE, …could only fail by luck)`, in the position D-745 gave `plainPages > 0` - a measurement that cannot be satisfied by an unset value has to say which side is missing before the comparison can fail silently. The harness moves six insertions against five deletions across those five sites: the landed blob's 74,315 B and 1,203 newlines become 74,470 B and 1,204, and the string `formatColor` occurs nowhere in the repaired file.

**The guard.** `tests/test_pwrc23_element_style_key_map.py` books fifteen legs: the sweep over every fixture index in the harness for a name the fixture lacks; the same sweep for an index without a guard in front of it; two planted controls that put the camelCase key back and hand the loop a seventh name, each required to convict inside scenario 08 at the same line; a removal control that deletes the guard; and a control for the guard pattern itself - point the guard at a fixture that does not exist and the index counts as naked, because a pattern that only matches a correct file is decoration. Then the wiring: `formatColor` gone, the fixture's keys exactly the six the loop reads, those six a subset of the selectors the harness types into, the guard the loop's first statement with the predicate it claims, and Help's printed line order still reconcilable with the order the dialog paints. Then execution: the shipped predicate, the shipped guard and the shipped message template run in node against both fixture shapes, and on the retired one the template renders the byte string CI printed; a falsifiability control answers two fields wrongly and requires the repaired equality to convict them. Then the artifact: identity, tallies, the trace's line, scenario 02's 21 pages, seven screenshots and no eighth. Then the arithmetic that keeps ledger row 86 un-booked. And one leg for the ground this unit learned the hard way: the provenance clause reads a commit date, so the file asks `git rev-parse --is-shallow-repository` first and steps aside with its reason printed when the checkout holds one commit - which is what `.github/workflows/ci.yml` ships, `actions/checkout@v7` with no `fetch-depth` anywhere in the file, the same regime `tests/test_key_matrix_check.py:493` already skips on and `tests/test_key_matrix_chord_guard.py:132` already records as `no-history:`. A control leg builds that checkout instead of describing it: two commits, cloned `--depth 1` over `file://` (the local-clone shortcut ignores `--depth`, so the URL is what makes it shallow), where the same `git show` answers non-zero, and in the full clone of the same two commits it answers the date. `logs/gates.log` runs it alone (15 passed, the print under its X15 header) and then with the six neighbour gates whose subjects this repair touches - the page-count gate, the legend-trace gate, the harness register census, the decision-number gate, the line-regime needles, the matrix row shape: 108 passed and 0 failed in 399.93 s on the seated tree, one leg more than the 107 in 494.53 s the sealed pack printed before this leg existed - and the two register-reading files re-run on the final text: 48 passed and 0 failed, the same count before the two markers were filled (32.22 s) and after, both prints in that log.

**Alternatives refused.** Renaming the DOM hook to camelCase: the panel publishes snake_case, four other assertions in the same scenario cite it, and Help's own line order does. Dropping `format_color` from the read-back loop: that deletes the claim rather than fixing the witness, and the loop is the only place the second Color line is checked against what was typed. Making the fixture a `Map`, or defaulting a missing key to the typed value: either would let the comparison pass on an absent key, which is the vacuity D-745 named. Pinning `#abcdef` into the loop: the same defect with a fresher literal. And fixing the harness while describing this as a product repair - the product answered correctly, and saying otherwise would move a witness finding into the parity matrix, where row 86 is the thing that has to earn the citation.

**Verification, all of it printed into this unit's pack.** `logs/gates.log` runs the battery D-745's pack ran, leg by leg with its own rc: `node --check` on the repaired harness, silent; `harness-selectors.test.mjs` 71 tests, 71 pass, 0 fail in 40.3 s; `preflight-witness-hooks.mjs` against `apps/web/src` reads 216 dataset-painted attributes and resolves 33/33 attribute names, 27/27 attr=value pairs, 1/1 command ids and 3/3 api routes, and prints the identical counts for the landed blob, so the repair moved no hook claim; `lf-needle-audit.py --check` 1,066 files and 0 findings, `--control` 3 plants and 0 not biting; `register-decision-numbers.mjs --check` on the seated register 76 headings, 76 distinct, max D-747, 0 duplicated, 0 malformed, 178 lead-in paragraphs with 0 glued, one divider at line 5248 with a blank kept above it, and the pre-landing base losing 0 rows; `--control` 7 plants and 0 not biting; `line5-closure-census.mjs` GREEN with 141 register rows, 51 line-5 VERIFIED, 1 PARTIAL and 0 zero-scenario rows; `build-key-matrix.mjs --check` CHECK RESULT GREEN, written=0, compared=3, eol_only=3; and `git diff --check` clean across the four paths this unit moves. The log keeps the two things that went wrong on the way, because a clean-looking log is not the same as a clean run: the first battery's shell was reaped at the fence leg, so the legs after it were resumed one group per shell on the same tree and no figure is carried across the cut; and the census was first passed a `--base=` path whose backslashes the shell ate, which the tool reported as `unreadable in this checkout` and marked NOT RE-MEASURED rather than guessing, then re-took with the path quoted. A third thing went wrong after the pack was sealed, and it went wrong on the runner: the rollup this head first earned was red. Run 52609705716 answered `1 failed, 13523 passed, 40 skipped` on each of `test (3.11)`, `test (3.12)` and `test (3.13)`, the one failure being this gate's own provenance leg calling `git show -s --format=%cI e846835f1` where the checkout holds a single commit - `assert 128 == 0`, the runner's words in `logs/ci-313-red.log`. Trunk on `04e2cc63f0` runs those same three legs green, so the red was this unit's and not the base's, and nothing in the product was implicated: the repair is the regime clause above, taken in a second commit, with the harness blob unchanged at 74,470 B and the sweep, wiring, node and artifact legs untouched. The battery figure quoted here is the one that run produced on the final text, and the merge below is the one that green rollup earned.

**What this row does not claim.** That ledger row 86 is re-booked. It is not, and cannot be from this unit: the only artifact that reaches scenario 08 is a failure at its sixth read-back, and a VERIFIED row may only cite a green run on a main-reachable head. The dispatch on the sha this lands at is the second half of the sequence, and it is the first time scenarios 08's assertions after the loop - the sample paint, the per-item isolation, Save As, the stored scheme bytes, Load - and scenarios 09 and 10 will have executed anywhere. It does not claim a local run of this harness reached 07 or 08 either: the last local record in the tree stops at 06 on the old literal, and the environment divergence between this host and the runner is owed by PUB-001b (task #26). It leaves the §2 PUB-001 row of the traceability matrix untouched, and it does not re-emit `key-head-claims.tsv`.

**Rule 4.** Booked once, here, and not at the number this row was drafted under. `logs/number-survey.log` carries both derivations against live main, whose tip read `0f35b08af 2026-12-29T16:11Z test(v26-e2e): compare page counts to what the run measured (PWRC-22) (#2903)`. The first offered D-746 and refused: *D-746 is claimed by a ref outside main - #2882 enterprise/adm-004q-code-edit-and-colour, origin/enterprise/adm-004q-code-edit-and-colour - so it is not a heading to land on top of*. The seat moved to the next number and the same instrument re-ran: offered heading D-747 | on live main: False | claimed by a branch or open PR not in main: no; the first free number from 747 upward, counting main and every claim read above: D-747; live main carries 75 headings, all distinct, max D-745. That verdict travels with its bounds - the survey reads 2,100 origin refs, of which 295 moved within 21 days (1,804 older are counted, not guessed at); of the 138 open pulls against main it resolves 8 heads and leaves 130 unread; the branch claims at or above D-740 outside main are 1 - the D-746 this row stepped off. The seat itself adds exactly one heading over main: 76 distinct, the new one being D-747. The number is re-derived once more immediately before the squash, because any line can land in between.

### D-748 — HS-037: the fence reported an unreadable `--except` list as a carve-out it had
honoured, and the walk that named a deleted file printed a clean census about nothing

**The seam, one layer past D-742's.** D-742 closed the exit-0 seam and stopped at the next one out,
in its own words: "Making that loud means a third exit reason on an argument CI never passes, so
this row records it and the next one takes it." This is that row. The pre-repair reader asked
`os.path.exists` for the name, and on a no kept an empty set and walked on, printing the same
`before exceptions:` sentence it prints for a list it opened. The condition is committed in another
line's own log:
docs/workspace/evidence/line3-pubs-001f-lf-regime-2026-12-29/logs/gates-lf-regime.log:14 records
the fence run with `--check --except=lf-needle-audit.exceptions` at rc=0, `audited 1056 files, 0
findings`, `before exceptions: 1 findings, 1 suppressed by lf-needle-audit.exceptions` and `3
claims, 0 refusing` - a walk that day had a real list behind the name. #2901 (PUB-001f, D-744,
squash 19a0d31c3) repaired the hazard that list sheltered and deleted the file, so on the tree this
row is cut from the identical spelling names an object that is not there, and before this row the
tool's answer was a clean census of a carve-out that could not be read.

**Repaired in this booking.** `read_exception_list(path, repo)` returns the condition it found
alongside the entries - `missing`, `unreadable`, `empty`, `read` - and any condition but `read`
counts a refusal of its own: the walk prints `exception list: <status> (<path>)` INSTEAD of the two
lines that would have reported the request as granted, and the refusal is named as being about the
list. The name resolves against `--repo` the way `--file`, `--dir` and `--all` already did, so the
same spelling answers the same way from any working directory. `--report-only` still declines the
exit and prints the condition, `--check` still means nothing, and `--json` carries the whole
reading as `exception_list: {status, path, entries}`. On this tree, CI's old spelling - `--check
--file=<the fence itself> --except=lf-needle-audit.exceptions` - now exits 1 and prints: exception
list: missing (lf-needle-audit.exceptions) / refusing: the named exception list reads missing, so
nothing it was asked to shelter was read / 3 claims, 1 refusing.

**The line is a judgement, not a caption.** A list that does read prints nothing about itself: the
same tree, same target file, a list naming one file outside the walked set, exits 0 and prints
before exceptions: 0 findings, 0 suppressed by real.list / listed exceptions sheltering nothing:
none / 3 claims, 0 refusing. That pair is what keeps the new clause from being a pass-on-nothing in
the other direction, and it is scored by a leg rather than asserted in prose.

**Gates, and the contrast that proves the seam.** 18 legs became 24:
`test_a_missing_exception_list_refuses_rather_than_passing_quietly`,
`test_a_directory_and_an_empty_list_are_named_as_what_they_are`,
`test_a_list_that_actually_reads_says_nothing_about_itself`,
`test_the_list_name_resolves_against_the_repo_and_not_the_cwd`,
`test_report_only_declines_the_exit_and_not_the_information`,
`test_no_workflow_leg_names_the_flag_this_row_polices`. `py -I -X utf8 -m pytest -q
tests/test_line_regime_needles_v26.py` prints `24 passed in 494.17s (0:08:14)` with no failure
named, and `--collect-only` collects the same 24. The census is top-level defs read off the AST
because the file also carries a `def test_dialog_renders` inside its `HS030_PREFIX` string literal,
which is not a leg: a plain `^def test_` count reads 25 here and 19 on main, and this row names
which instrument it used. The tree walks move with the row and the answers do not: the flagless
walk reads `audited 1066 files, 0 findings` and ends `3 claims, 0 refusing` at exit 0, and its
`--check` stdout is byte-equal to it; `--all` reads `audited 2261 files, 88 findings:
lf-needle-on-raw-read=11,` and exits 1, naming every instrument (88); `--report-only --all` ends `3
claims, 0 refusing (report-only)` at exit 0; and the fence's own control census moved 7 plants with
this row's list cases added, all biting: `lf-needle-on-raw-read`, `bare-lf-split-on-raw-read`,
`crlf-needle-on-read`, `exception-list-missing`, `exception-list-unreadable`,
`exception-list-empty`, `exception-list-read`.

**Why the third exit reason cannot redden a deployment.** No workflow names the fence at all - a
census of `HEAD:.github/workflows` for `lf-needle-audit` returns none, and CI's leg is `run: python
-m pytest -q`, which reaches the tool through its test file. 8 committed files name `--except`:
`README.md`, `lf-needle-audit.py`, `test_line_regime_needles_v26.py`, the register itself,
`evidence/line3-pub001d-scheme-elements-2026-12-27/logs/gates-rebase8.log`,
`evidence/line3-pub001d-scheme-elements-2026-12-27/witness.md`,
`evidence/line3-pubs-001f-lf-regime-2026-12-29/logs/gates-lf-regime.log`,
`evidence/line3-pubs-001f-lf-regime-2026-12-29/witness.md`. 3 of them are this line's own sources,
1 is the register - which is where D-742 booked this hazard and where this row is written - and 4
are another line's committed evidence, the logs and witness notes of 2 of its packs
(`line3-pub001d-scheme-elements-2026-12-27`, `line3-pubs-001f-lf-regime-2026-12-29`), which this
line appends to and never rewrites. Not one of them is an executed leg that passes a list the tool
cannot read, so the refusal lands on a walk nobody in CI runs - and on the one spelling CI did run
before #2901 deleted the list, it is now the truth rather than a clean census.

**Numbering, re-derived live from the register this row lands onto.** main is 4974122b9b at the
read this row books from and its register carries 76 `### D-` headings, 76 distinct, max D-747,
5294 lines. 144 PRs are open; the ones that carry the register top out at D-612, D-729, D-747 and
no open PR books a number above main's max, so the first free is D-748. The rule this line follows
is to re-derive the number again immediately before the squash, from live main plus every open PR
that carries the register, and to take the first free number after that rather than the one booked
here; the re-derivation and any shift are reported in the PR rather than quietly absorbed.

**What this row leaves, and what it amends.** Four things, all measured. First, D-742's "What this
row leaves" paragraph states in the present tense that `--except` naming a path that cannot be read
"still degrades to no carve-outs at all"; after this row that sentence describes the pre-repair
blob, so an amendment line is appended at the end of D-742's 252-line block naming D-748 and the
measured replacement, rather than rewriting a row that a landing proof already quotes byte for
byte. Second, the fence is now loud about three of the four conditions a list can be in and silent
about the fourth, which is the whole contract; an entry whose file the walk covered and cleared
stays a separate refusal (HS-036's ratchet), so a list that reads badly and a list that reads stale
are counted apart and add rather than mask. Third, recorded and not bypassed: `repo_root()` returns
the script's own directory when no ancestor holds `tests/`, so a scratch copy of the fence run
without `--repo` audits the folder it was copied into and exits 0 - the mechanism that made this
line's own landing-proof clause 6j vacuous until it was re-cut, and a seam in the tool rather than
in this row's subject. Fourth, measured and left where it was: `--file` naming a file the parser
cannot read dies in `ast.parse` with a traceback and an empty stdout - exit 1 against this row's
blob at run line 240 and against main's at run line 227 alike - so the tool is loud there by
accident rather than by contract, and no walk reaches it because the directory walk keeps only
`.py` (line 358 of the fence). The register at this cut is 463134 bytes, and this row moves
`lf-needle-audit.py` 79/10, `test_line_regime_needles_v26.py` 114/2, `README.md` 1/1.

---

## Rules this register keeps for every future unit

1. No question is returned to the owner; the answer is looked up in the supplied Help.
2. A decision cites file + printed page and quotes the sentence it rests on.
3. Where the Help is genuinely silent, the entry says so, names the inference, and work
   continues.
4. A decision number is booked once.
   `docs/qa/tools/v26-help-parity-audit/register-decision-numbers.mjs --check` is the census, and a
   duplicate heading refuses the landing: it is the citations a collision breaks, not the heading.
