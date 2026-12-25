"""Append D-723 to the decision register and the ADM-004o row to the acceptance matrix.

Usage: py -3 -u apply_docs.py <run-id> <full-sha> <capturedAt> <pass>/<total>
Inserts D-723 after the last '### D-' entry, before the register's closing rules block,
and prepends the ADM-004o change-log row under the matrix's '### 2.1 Status updates' header.
"""
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")

# Overridable so the mutation can be rehearsed against a scratch copy of the two documents before it
# is trusted to touch the checkout (a patch script that produces a booking is itself under proof).
REPO = os.environ.get("CUBI_REPO", r"D:\CUBI\Documents\GitHub\cubi-line1-pub001")
RUN = sys.argv[1]
HEAD = sys.argv[2]
SHORT = HEAD[:9]
CAPTURED = sys.argv[3]
HARNESS = "adm004o-user-prefs-email-wizard-startup-v26"

REGISTER = REPO + r"\docs\qa\CUBI_V26_HELP_DECISION_REGISTER.md"
MATRIX = REPO + r"\docs\workspace\architecture\v26-window-traceability-and-acceptance-matrix.md"

ENTRY = """### D-723 - ADM-004o: five red dispatches - two product defects the walk found, and three claims it made about state it had never produced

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
   dialog owns (`onUserPreferences` at workspace-desktop-shell.ts:4571, `onLayoutOptions` at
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
   (workspace-desktop-shell.ts:2500) and paints nothing at all while the workspace is tiled
   (:2495), so `[data-window-tab="resources"]` is a claim about state rather than a control.
   `openResourcesWindow` performs the act instead: the rail tab when it is painted, the
   Organization > Resources menu row when it is not, then the shell's own active-window marker
   (.cp-workspace dataset.activeMenu) - the route `edit-find-v26.mjs:166` already uses. Opening
   a window is client-side (main.ts:3374 stores and repaints and stops), so the write census is
   unaffected.

What the witness does establish, on run RUN (capturedAt CAPTURED, gitHead == testedCodeSha == HEAD,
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

"""


def patch(path, mutate, label):
    raw = open(path, "rb").read().decode("utf-8")
    crlf = "\r\n" in raw
    text = raw.replace("\r\n", "\n")
    out = mutate(text)
    if out is None:
        raise SystemExit("MUTATION DECLINED for " + label)
    open(path, "wb").write((out.replace("\n", "\r\n") if crlf else out).encode("utf-8"))
    print("patched", label, "crlf=%s" % crlf)


def mutate_register(text):
    if "### D-723" in text:
        raise SystemExit("D-723 is already in the register")
    marker = "\n---\n\n## Rules this register keeps for every future unit"
    if text.count(marker) != 1:
        raise SystemExit("the register's closing rules block is not the anchor this script reads")
    body = ENTRY.replace("RUN", RUN).replace("CAPTURED", CAPTURED).replace("HEAD", SHORT)
    return text.replace(marker, "\n" + body + marker.lstrip("\n"))


def mutate_matrix(text):
    if "ADM-004o" in text:
        raise SystemExit("the matrix already carries an ADM-004o row")
    header = "| Date | ID | New status | Evidence |"
    if text.count(header) != 1:
        raise SystemExit("the status-update table header is not unique")
    at = text.index(header)
    sep = text.index("\n", at) + 1                     # start of the separator line
    if not text.startswith("|---", sep):
        raise SystemExit("the status-update table has no separator row where this script expects one")
    first = text.index("\n", sep) + 1                  # start of the first data row
    row = MATRIX_ROW + "\n"
    return text[:first] + row + text[first:]


MATRIX_ROW = (
    "| 2026-12-25 | ADM-004o (the user tier of the same dialog: Help p.111's E-mail settings and wizard "
    "options and p.113's startup options, with the guided New Activity and New Resource forms over the flat "
    "ones; three dispatches of the served walk before it held) | section 2 line ADM-004 stays WIRED_WRITE and "
    "its residual narrows to what this walk did not enter; help-topic rows 113 GAP -> PARTIAL, 114 GAP -> MATCH, "
    "116 GAP -> MATCH, so the register moves GAP 44 -> 41, PARTIAL 90 -> 91 and MATCH 56 -> 58 of 192 scored rows, and the ledger's "
    "adm004o-user-prefs-email-wizard-startup-v26 row is booked VERIFIED 6+0-6 on github-actions run " + RUN
    + " (gitHead == testedCodeSha == " + SHORT + ", capturedAt " + CAPTURED + ", 0 exceptions / consoleErrors / "
    "apiFailures), the row written by scenario-register-row-sync.mjs --apply from the downloaded artifact and the "
    "coverage ledger regenerated over it | "
    "Help basis, read from the pages that carry the steps: user-guide G57529-01 printed p.17 of 22 (docs/reference/"
    "help/user-guide-v26/pages.txt:2223-2252) for \"Select the mail protocol for your email system\", the Profile "
    "Name field with its \"Click Password, then type the password\", the Outgoing Mail Server (SMPT) field, the "
    "Security list, the SMTP Port number, the optional User Name and User Email Address fields; printed p.18 of 22 "
    "(:2254-2260) for \"To use the New Resource wizard, mark the Use New Resource Wizard checkbox\" and its activity "
    "twin; printed p.19 of 22 (:2330-2344) for the Startup Window selection and the two \"Mark the Show the ... "
    "Dialog at Startup checkbox\" sentences; and the administration reference pages the same groups describe "
    "(docs/reference/help/engineering-v26/pages.txt:30933-30955 for the three E-mail groups, :29201-29214 for the Assistance tab). "
    "Where the platform cannot keep a sentence, the row says so rather than rounding: no mail transport exists, "
    "so the profile states an address and sends nothing, and no credential control ships, which the walk proves by "
    "planting one. Gates on the booked head: harness-selectors 59/59, witness-teardown 14/14, "
    "workspace-preference-live-wiring 6/6, workspace-user-preferences 17/17, workspace-create-wizard 13/13, "
    "typecheck clean, pin_cites ok, line5-closure-census GREEN with the new scenario pin, register-run-claims "
    "--check and --control exit 0, and the booking guards (test_e2e_harness_register_census, "
    "test_help_coverage_matrix_check, test_register_evidence_citations, test_register_run_claim_gate, "
    "test_witness_ci_boot_contract) green. Register D-723 opened. |"
)

patch(REGISTER, mutate_register, "decision register D-723")
patch(MATRIX, mutate_matrix, "acceptance matrix change-log row")
