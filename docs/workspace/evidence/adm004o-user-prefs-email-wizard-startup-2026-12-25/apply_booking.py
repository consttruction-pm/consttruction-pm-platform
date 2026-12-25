"""Book ADM-004o's three Help-topic verdict rows from the CI witness.

Usage: py -3 -u apply_booking.py <run-id> <full-sha>
Rewrites rows 113, 114 and 116 of docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv
in place, keeping the file's CRLF dialect and its six-column shape, and refuses if an
anchor is not exactly the single line the booking expects.
"""
import sys

sys.stdout.reconfigure(encoding="utf-8")

REPO = r"D:\CUBI\Documents\GitHub\cubi-line1-pub001"
PATH = REPO + r"\docs\qa\tools\v26-help-parity-audit\help-topic-verdicts.tsv"

run, head = sys.argv[1], sys.argv[2]
short = head[:9]
HARNESS = "apps/web/e2e/adm004o-user-prefs-email-wizard-startup-v26.mjs"

OLD = {
    113: (
        "GAP",
        "No email preferences exist: the Administration preferences record holds currency, unit of measure, "
        "date display, decimal places and fiscal-year start month only "
        "(apps/web/src/workspace-administration.ts:182-205; src/construction_pm/administration_persistence.py), "
        "and no mail settings are stored or used.",
    ),
    114: (
        "GAP",
        "There is no wizard framework and therefore no wizard options: AdminPreferences has no wizard keys "
        "(apps/web/src/workspace-administration.ts:28-37) and no Use New Activity/Resource Wizard preference "
        "is rendered anywhere.",
    ),
    116: (
        "GAP",
        "No startup preference exists: the workspace boots into the project register / last route with no "
        "stored startup mode, and AdminPreferences contains no startup keys "
        "(apps/web/src/workspace-administration.ts:28-37).",
    ),
}

NEW = {
    113: (
        "PARTIAL",
        "The E-mail tab now paints all three of the page's groups and every field it names except the "
        "credential: E-mail Protocol, Mail Server Login and Mail Configuration at "
        "apps/web/src/workspace-dialogs.ts:1198-1220; the server fields stay disabled and cleared until the "
        "protocol names one (syncUserPreferencePanels at :1559 over MAIL_PROTOCOLS at "
        "workspace-user-preferences.ts:70) and Security moves the port it suggests (:82); the profile is "
        "stored per account under WORKSPACE_USER_PREFERENCES_STORAGE_KEY (:60, writeUserPreferences :440) and "
        "shown back in the user's own words (mailReadout :536). Served-browser witness: "
        + HARNESS + " scenarios 01-04, github-actions run " + run + " on " + short
        + ", booked as VERIFIED 6+0-6 on the e2e register. Missing part: Help's steps 4 and 8 press a "
        "Password button and CUBI accepts no credential here by design - a browser tab has no operating-system "
        "mail profile to hand one to, the register refuses a secret-shaped key before it stores "
        "(workspace-user-preferences.ts:174, :179), and the platform ships no mail transport at all, which is "
        "what the server's own consent-email recorder says while it claims no delivery "
        "(src/construction_pm/administration_persistence.py:3406-3415) - so the stored profile states the "
        "account's mail shape and sends nothing. The walk proves the absence three ways (control absent from "
        "the DOM, name absent from the submitted FormData, key absent from the stored record) and "
        "non-vacuously, by planting a userPrefs.mail.password input the product does not ship and showing the "
        "same instrument reads it while the write is refused and the stored bytes do not move.",
    ),
    114: (
        "MATCH",
        "Both boxes exist, persist, and decide which form a new row opens: Use New Resource Wizard and Use New "
        "Activity Wizard paint on the Assistance tab at apps/web/src/workspace-dialogs.ts:1250-1251, the "
        "parser carries them per account (workspace-user-preferences.ts:202-203, :294-296), and "
        "wizardEnabledFor (:498) is what the shell asks before it builds a create form (main.ts:7231 for "
        "activities, :8287 for resources). Served-browser witness: " + HARNESS + " scenario 05, "
        "github-actions run " + run + " on " + short + " - unmarked, Add Activity paints the flat form; "
        "marked, it paints the guide (three panels, 'Step 1 of 3: Identity', prev/next/finish/cancel), Finish "
        "lands exactly one row through exactly one write to the activities collection, and Cancel on the "
        "resource guide writes nothing. The page's four steps are the whole of the row's claim and each has "
        "its leg.",
    ),
    116: (
        "MATCH",
        "All three Application-tab controls exist, persist and act on the next boot: the Startup Window select "
        "is built from the shell's own window list (apps/web/src/workspace-dialogs.ts:1277-1285 over "
        "startupWindowOptions at workspace-user-preferences.ts:472) with 'Last window I used' as the default "
        "(:314), and the two dialog checkboxes follow at workspace-dialogs.ts:1289-1290; the next boot reads them through "
        "resolveStartupMenu (:489, called at main.ts:1383) and startupDialogsFor (:524, called at main.ts:752). "
        "Served-browser witness: " + HARNESS + " scenario 06, github-actions run " + run + " on " + short
        + " - three reloads: with both boxes marked the page boots into Resources with the Welcome and Issue "
        "Navigator dialogs up, clearing Welcome leaves the other dialog and the stored window, and clearing "
        "both leaves the stored window standing with no dialog.",
    ),
}

raw = open(PATH, "rb").read().decode("utf-8")
crlf = "\r\n" in raw
lines = raw.replace("\r\n", "\n").split("\n")
header = lines[0].split("\t")
assert header[:5] == ["help_chapter", "help_section", "help_title", "printed_page", "verdict"], header

for idx, (verdict, evidence) in NEW.items():
    old_verdict, old_evidence = OLD[idx]
    cells = lines[idx].split("\t")
    assert len(cells) == 6, "row %d has %d columns" % (idx, len(cells))
    assert cells[4] == old_verdict, "row %d is %s, not the GAP this booking re-scores" % (idx, cells[4])
    assert cells[5] == old_evidence, "row %d's evidence is not the sentence this booking replaces:\n%s" % (idx, cells[5])
    lines[idx] = "\t".join([cells[0], cells[1], cells[2], cells[3], verdict, evidence])

body = "\n".join(lines)
open(PATH, "wb").write((body.replace("\n", "\r\n") if crlf else body).encode("utf-8"))
print("BOOKED 3 verdict rows (run %s, head %s)" % (run, short))
