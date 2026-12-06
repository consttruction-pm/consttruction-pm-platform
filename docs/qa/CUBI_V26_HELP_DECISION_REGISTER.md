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

---

## Unit 6 — Options: the Admin Preferences General tab

### D-601 — Which fields are on the General tab, and what does an unset one mean?

ch.12 printed p.5 (of 49) gives the three procedures, and each one names its own
section: "Click the General tab, then type a new code separator character in the
Code Separator section", "In the Starting Day of Week section, select the day on
which you want the workweek to begin", "In the Activity Duration section, type a
default activity duration in minutes, hours, days, weeks, months, or years".

ch.14 printed p.71 (of 187) defines them: "Code Separator: The character that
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
resource calendars." ch.14 printed p.71: "Starting Day of Week: The first day of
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

### D-603 — What does the default activity duration apply to? (Help explicit)

ch.12 printed p.5 note: "If you change the default activity duration setting, the
new default applies only to activities added after the change; existing activities
are not affected." ch.14 printed p.71: "Activity Duration: The default duration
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

### D-605 — Two General-tab items this step deliberately did not change (Help quoted, gap recorded)

ch.14 printed p.71 lists two more entries on the same tab:

1. "Finish date filters use start of Current Date, Week, and Month: Determines how
   to define the timeframe of Current Day, Week, or Month filters that use finish
   dates." — a fourth General field, outside the three the owner's step named, so
   it is recorded here as an open Unit 6 row rather than folded into this step.
2. "Password Policy: The Enable password policy checkbox is marked by default." —
   the same page says the checkbox ships marked, while G57530-01 printed p.59 and
   the shipped product treat the policy as off until an administrator marks it,
   and every existing password-rule test is written against that. Flipping the
   default changes the Admin > Users behaviour of Units 1-5 at once, so it is not
   silently changed inside the General-tab step; it is recorded as a conflict
   between two printed pages for its own step.

---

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

ch.12 printed pp.21, 22, 23, 24 repeat: "You must have the Add/Edit/Delete Financial
Period Calendars global privilege to add or edit data in the Financial Periods dialog
box." Implemented as `global.add_edit_delete_financial_period_calendars` behind
`AdministrationAPI.security_write_allowed`.

---

## Rules this register keeps for every future unit

1. No question is returned to the owner; the answer is looked up in the supplied Help.
2. A decision cites file + printed page and quotes the sentence it rests on.
3. Where the Help is genuinely silent, the entry says so, names the inference, and work
   continues.
