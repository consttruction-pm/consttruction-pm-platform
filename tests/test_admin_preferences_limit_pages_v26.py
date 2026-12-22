"""ADM-004k - the three Admin Preferences limit topics, addressed by their own footers.

Authority, quoted from the corpora archived in this repository
(``docs/reference/help/administration-v26/pages.txt`` and
``docs/reference/help/engineering-v26/pages.txt``, split on the form feed and whitespace-
normalised by ``tests.test_admin_consent_notices_v26._pages``):

* G57530-01 ch. 4, "Define maximum ID lengths (P6 Professional Only)", printed p. 4 of 7:
  "Click the ID Lengths tab, then specify the number of characters each code may have.
  Valid values are 1-40." with the Note "If you change the maximum number of characters in
  a code length, your change only applies when you add new codes or edit existing codes."
  Repeated as G57535-02 ch. 12 printed p. 6 of 49, and the field page G57535-02 ch. 14
  printed p. 87 of 187 lists six fields: "Project ID maximum characters: Specify the
  maximum number of characters for project IDs." then WBS Code, Resource ID, Activity ID,
  Cost Account ID and Role ID.
* G57530-01 ch. 4 "Define maximum baselines (P6 Professional Only)", printed p. 4 of 7
  (and G57535-02 ch. 12 printed p. 6 of 49): "In the bottom section of the tab, specify the
  maximum number of baselines per project." The numbers themselves are ch. 14 printed p. 45
  of 187: "Maximum baselines per project ... There is no limit to the number of baselines
  per project" and "Maximum baselines copied with project ... You can enter a number
  between 1 and 50 in this field." What the number bounds is printed one page earlier, on
  the Copy Baselines dialog page (ch. 14 printed p. 40 of 187): "Mark this checkbox to
  select a baseline to be copied. ... you can select multiple baselines up to the maximum
  number of baselines permitted at the Admin Preferences dialog box."
* G57530-01 ch. 4 "Define Clickable Websites", printed pp. 1-2 of 7 (G57535-02 ch. 12
  printed pp. 4-5 of 49): "Click the Exception Site List tab." / "Mark the checkbox next to
  a website to make it clickable by users." / "Website paths cannot contain spaces." /
  "A selected item with a wildcard in the site allow list overrides an unselected item if
  it matches the template specified with the wildcard." Field page: ch. 14 printed p. 62 of
  187 - "Checkbox: Marked websites are launchable by users."

Why this file exists: the ledger rows cited those three topics by *title*, and a title is
not an address. Each of the five topic titles prints twice in each guide - once on the
chapter's contents page, which carries no footer at all, and once on the procedure page -
and the ch. 14 dialog labels print twice as well because the "Admin Preferences dialog
box" contents page lists them. So a row that quotes a title cannot be re-checked, and a row
that quotes a sentence has to know which of the two guides it means: the administration
guide splits the limit topics over printed pp. 3-4 of 7 while the engineering guide prints
all four of them on one page, p. 6 of 49. Every leg below therefore resolves a sentence to
exactly one chunk and then reads that chunk's own printed footer, so the number a ledger row
carries is the number the page shows the administrator. The same resolution found that
``src/construction_pm/exception_sites.py`` quoted four sentences no page prints and put the
tab's two state rules on the procedure page; that module now carries the measured wording, and
``test_the_quoted_site_rules_live_on_the_field_page_not_the_procedure_page`` is what keeps it
there - the rule itself, and the served route, stay with the two files named below.

What is *not* re-measured here, to keep one claim per file: the tab's read/write and the
five other code maxima are ``tests/test_p6_id_lengths_v26.py``; the Data Limits ceilings and
the copy-baselines enforcement are ``tests/test_p6_data_limits_v26.py``; the served site list
and its decision route are ``tests/test_adm005_exception_sites_v26.py``; the matching rules
themselves are ``tests/test_exception_sites_v26.py``. This file adds the page addresses for
rows 4, 8 and 28 and the one served consequence of row 8 - the sixth field of the ID Lengths
tab now bounds the project ID that the reflection create writes - which had no test at all
before it, because the ledger's reason for row 8 was "stored and range-checked but bounds
nothing". ADM-004m extended the same address work to the sentence row 9 turns on: the
application-wide lead prints on two pages of each guide, and the two legs named
``test_the_admin_preferences_lead_page_needs_its_second_sentence_to_be_an_address`` and
``test_the_page_that_borrows_the_lead_differs_by_one_letter_and_one_privilege`` are what make it
one page and therefore a cite. Scenarios that boot a runtime use their own fresh preview database
(``open_preview_runtime(..., reset=True)``), so a reflection created here dies with the
temporary path; passwords are throwaway test values, never the owner's.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from construction_pm.exception_sites import ExceptionSite, site_decision
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import DEMO_USERS_BY_ROLE
from tests.test_admin_consent_notices_v26 import (
    ADMINISTRATION_CORPUS,
    CLIENT_SOURCE,
    ENGINEERING_CORPUS,
    _pages,
    _the_only_page,
)
from tests.test_p6_id_lengths_v26 import (
    PLATFORM_OWNER,
    _code,
    _json,
    _read,
    _request,
    _set_tab,
)

PROJECT = "preview-rps-01"
REFLECTIONS = f"/api/projects/{PROJECT}/scenario/reflections"

# ---- the sentences, copied from the corpora rather than from the previous ledger row ----
ID_LENGTHS_STEP = (
    "2. Click the ID Lengths tab, then specify the number of characters each code may have."
)
ID_RANGE = "Valid values are 1-40."
ID_NOTE = (
    "If you change the maximum number of characters in a code length, your change only "
    "applies when you add new codes or edit existing codes."
)
ID_FIELD_LEAD = (
    "The ID Lengths tab enables you to specify the maximum number of characters for codes, "
    "from 1 to 40."
)
ID_FIELDS = (
    "Project ID maximum characters: Specify the maximum number of characters for project IDs.",
    "WBS Code maximum characters: Specify the maximum number of characters for work breakdown "
    "structure (WBS) codes.",
    "Resource ID maximum characters: Specify the maximum number of characters for resource IDs.",
    "Activity ID maximum characters: Specify the maximum number of characters for activity IDs.",
    "Cost Account ID maximum characters: Specify the maximum number of characters for cost "
    "account codes.",
    "Role ID maximum characters: Specify the maximum number of characters for role IDs.",
)
HIERARCHY_STEP = "3. Specify the number of hierarchy levels each hierarchy may have."
ACTIVITY_STEP = (
    "3. In the bottom section, specify the maximum number of activity codes per project."
)
BASELINE_STEP = (
    "3. In the bottom section of the tab, specify the maximum number of baselines per project."
)
DATA_LIMITS_CLICK = "Click the Data Limits tab"
NO_LIMIT = "There is no limit to the number of baselines per project"
COPIED_FIELD = "Maximum baselines copied with project"
BASELINE_FIELD = "Maximum baselines per project"
RANGE_50 = "You can enter a number between 1 and 50 in this field."
DIALOG_BOUNDED = (
    "you can select multiple baselines up to the maximum number of baselines permitted at "
    "the Admin Preferences dialog box"
)
COPY_DIALOG_LEAD = (
    "Use the Copy Baselines dialog box to specify which baselines to copy when copying a "
    "project."
)
COPY_CHECKBOX = "Mark this checkbox to select a baseline to be copied."
DATA_LIMITS_LEAD = (
    "The Data Limits tab enables you to specify the maximum number of levels for hierarchical "
    "structures."
)
SITE_STEP = "3. Click the Exception Site List tab."
SITE_SPACE = "Website paths cannot contain spaces."
SITE_OVERRIDE = (
    "A selected item with a wildcard in the site allow list overrides an unselected item if "
    "it matches the template specified with the wildcard."
)
SITE_EXAMPLE = "the website https://apps. magnacorp.com will be clickable"
SITE_MARKED = "Marked websites are launchable by users"
SITE_LIST_FIELD = "Site list: Displays a sortable list of sites"
PRIVILEGES = "a user must have special security privileges to edit them"

# ---- the sentences that address the Admin Preferences lead page, measured for ADM-004m ----
APP_LEAD = (
    "Your organization can define a series of application-wide parameters and values that "
    "apply to all projects."
)
APP_CHECK_DEFAULTS = (
    "Application administrators use the Admin Preferences dialog box to establish default "
    "settings. You can use this dialog box to check the defaults that have been defined."
)
APP_SINGLE = "customize your project to meet specific"
APP_PLURAL = "customize your projects to meet specific"
CATS_PRIVILEGE = (
    "While all users can view these settings, a user must have the have Add/Edit/Delete "
    "Categories global privilege to edit them."
)

# The wording ``src/construction_pm/exception_sites.py`` quotes, measured rather than
# retyped, together with the four sentences that module used to present as quotations and
# that no page of either guide prints.
SITE_TAB_LEAD = (
    "The Exception Site List tab enables you to specify a list of websites that users can "
    "launch"
)
SITE_CHECKBOX_RULE = "Checkbox: Marked websites are launchable by users."
SITE_LIST_RULE = (
    "Site list: Displays a sortable list of sites you want to allow users to be able to "
    "launch."
)
SITE_MARK_RULE = "Mark the checkbox next to a website to make it clickable by users."
SITE_SCHEMES = (
    "Website paths must begin with any of the following: https:// http:// ftps:// ftp:// "
    "mailto: telnet://"
)
SITE_SPACE_RULE = (
    "Website paths cannot contain spaces. You can include %20 in a path to represent a "
    "space."
)
SITE_WILDCARD_RULE = (
    "Wildcards are allowed. For example, you can add https://* and http://* to allow all "
    "sites that begin with these roots to be launchable."
)
SITE_UNPRINTED = (
    "The site templates must begin with one of the following",
    "Site list paths cannot contain spaces. Use %20 in place of a space.",
    "Displays a sortable list of websites",
    "to this list, which means that all websites using those protocols are launchable",
)

TOPIC_TITLES = (
    "Define maximum ID lengths",
    "Define maximum baselines",
    "Define maximum hierarchy levels",
    "Define maximum project activity codes",
    "Define Clickable Websites",
)
DIALOG_LABELS = (
    "ID Lengths tab - Admin Preferences dialog box",
    "Data Limits tab - Admin Preferences dialog box",
    "Exception Site List tab - Admin Preferences dialog box",
)

_FOOTER = re.compile(r"Page\s+(\d+)\s+of\s+(\d+)")


def _footer(page: str) -> tuple[str, str] | None:
    """The page number the chunk prints in its own footer, or None for a contents page."""

    found = _FOOTER.findall(page)
    return found[-1] if found else None


def _count(pages: list[str], sentence: str) -> list[int]:
    return [index for index, page in enumerate(pages, 1) if sentence in page]


def _corpora() -> tuple[list[str], list[str]]:
    assert ADMINISTRATION_CORPUS.exists(), ADMINISTRATION_CORPUS
    assert ENGINEERING_CORPUS.exists(), ENGINEERING_CORPUS
    return _pages(ADMINISTRATION_CORPUS), _pages(ENGINEERING_CORPUS)


# ------------------------------------------------------- row 8: the ID Lengths tab
def test_the_id_lengths_step_addresses_exactly_one_page_per_guide() -> None:
    """G57530-01 printed p. 4 of 7 and G57535-02 printed p. 6 of 49 are the whole address.

    The step is unique inside each guide, so a row can cite it; the two guides disagree about
    how much else shares that page, which is why the same row names the guide as well as the
    sentence.
    """

    admin, engineering = _corpora()

    admin_page = _the_only_page(admin, ID_LENGTHS_STEP)
    assert admin_page == 39, admin_page
    assert _footer(admin[admin_page - 1]) == ("4", "7"), _footer(admin[admin_page - 1])
    eng_page = _the_only_page(engineering, ID_LENGTHS_STEP)
    assert eng_page == 460, eng_page
    assert _footer(engineering[eng_page - 1]) == ("6", "49"), _footer(
        engineering[eng_page - 1]
    )

    # The range and the Note that the ledger quotes live on the page the step is on, and
    # nowhere else in either guide.
    for pages_, index in ((admin, admin_page), (engineering, eng_page)):
        body = pages_[index - 1]
        assert ID_RANGE in body and ID_NOTE in body, body[-120:]
    assert _count(admin, ID_RANGE) == [admin_page], _count(admin, ID_RANGE)
    assert _count(engineering, ID_RANGE) == [eng_page], _count(engineering, ID_RANGE)

    # Only the engineering guide has a field page for the tab, and it is a different chapter
    # with a different footer: p. 87 of 187 lists the six codes the tab stores.
    assert not _count(admin, ID_FIELD_LEAD), _count(admin, ID_FIELD_LEAD)
    field_page = _the_only_page(engineering, ID_FIELD_LEAD)
    assert field_page == 608, field_page
    assert _footer(engineering[field_page - 1]) == ("87", "187")
    body = engineering[field_page - 1]
    assert all(label in body for label in ID_FIELDS), [
        label for label in ID_FIELDS if label not in body
    ]
    # The order the page lists them is the order CUBI's tab stores them.
    positions = [body.index(label) for label in ID_FIELDS]
    assert positions == sorted(positions), positions


def test_the_admin_preferences_lead_page_needs_its_second_sentence_to_be_an_address() -> None:
    """The application-wide sentence prints on two pages per guide; only the next one splits them.

    ADM-004m's resolution rule inherits the tenant's application-wide row into a project that
    has none, and the whole design rests on the lead sentence. So the sentence has to be an
    address, not a slogan: measured here, it prints on *two* pages of each guide, because the
    Admin Categories chapter opens with the same lead. What narrows it to one page is the
    sentence that names the dialog, which is also the sentence the two tiers come from.
    """

    admin, engineering = _corpora()

    assert _count(admin, APP_LEAD) == [36, 43], _count(admin, APP_LEAD)
    assert _count(engineering, APP_LEAD) == [457, 465], _count(engineering, APP_LEAD)

    # The dialog-naming sentence is unique in each guide, and the page it lands on is the page
    # the ledger row cites: G57530-01 printed p. 1 of 7, G57535-02 ch. 12 printed p. 3 of 49.
    admin_page = _the_only_page(admin, APP_CHECK_DEFAULTS)
    assert admin_page == 36, admin_page
    assert _footer(admin[36 - 1]) == ("1", "7"), _footer(admin[36 - 1])
    eng_page = _the_only_page(engineering, APP_CHECK_DEFAULTS)
    assert eng_page == 457, eng_page
    assert _footer(engineering[457 - 1]) == ("3", "49"), _footer(engineering[457 - 1])

    # Both halves of the printed model are on that one page and nowhere else: the one row per
    # organization, and the check-the-defaults view of it from a project.
    for pages_, index in ((admin, admin_page), (engineering, eng_page)):
        body = pages_[index - 1]
        assert APP_LEAD in body and PRIVILEGES in body, body[:120]
    assert _count(admin, PRIVILEGES) == [36], _count(admin, PRIVILEGES)
    assert _count(engineering, PRIVILEGES) == [457], _count(engineering, PRIVILEGES)


def test_the_page_that_borrows_the_lead_differs_by_one_letter_and_one_privilege() -> None:
    """Nothing in the lead is a per-project setting; the Categories page is the decoy, not the basis.

    A row that cited the lead sentence alone would be citing a page it had not identified. The
    two pages differ by one letter - "your project" on the Admin Preferences page, "your
    projects" on the Admin Categories page - and by who may edit: special security privileges
    there, the Add/Edit/Delete Categories global privilege here, printed with the Help's own
    doubled "the have". The Categories wording is quoted as the corpus spells it, which is what
    makes it evidence the copy was measured rather than retyped.
    """

    admin, engineering = _corpora()

    assert _count(admin, APP_SINGLE) == [36], _count(admin, APP_SINGLE)
    assert _count(engineering, APP_SINGLE) == [457], _count(engineering, APP_SINGLE)
    assert _count(admin, APP_PLURAL) == [43], _count(admin, APP_PLURAL)
    assert _count(engineering, APP_PLURAL) == [465], _count(engineering, APP_PLURAL)

    # The privilege sentence of the decoy page is on the decoy page only, so the view-and-edit
    # split ADM-004m enforces cannot be read off the Categories chapter by accident.
    assert _count(admin, CATS_PRIVILEGE) == [43], _count(admin, CATS_PRIVILEGE)
    assert _count(engineering, CATS_PRIVILEGE) == [465], _count(engineering, CATS_PRIVILEGE)
    assert "the have Add/Edit/Delete Categories" in admin[43 - 1], admin[43 - 1][:200]

    # And the Admin Preferences page never mentions that privilege, which is why CUBI gates the
    # application-wide write on its own privilege rather than on the Categories one.
    assert "Add/Edit/Delete Categories" not in admin[36 - 1]
    assert "Add/Edit/Delete Categories" not in engineering[457 - 1]


def test_the_data_limits_steps_need_their_own_clause_to_be_an_address() -> None:
    """Four limit topics, three of them on one administration page - so a bare step is not it.

    In the administration guide the hierarchy procedure is printed p. 3 of 7 and the activity
    code, baseline and ID length procedures are all printed p. 4 of 7; in the engineering
    guide all four are on printed p. 6 of 49. "Click the Data Limits tab" is therefore shared
    and cannot address a topic, while the numbered clause each procedure ends with can.
    """

    admin, engineering = _corpora()

    assert _count(admin, DATA_LIMITS_CLICK) == [38, 39], _count(admin, DATA_LIMITS_CLICK)
    assert _count(engineering, DATA_LIMITS_CLICK) == [460], _count(
        engineering, DATA_LIMITS_CLICK
    )

    hierarchy = _the_only_page(admin, HIERARCHY_STEP)
    assert hierarchy == 38 and _footer(admin[hierarchy - 1]) == ("3", "7")
    assert ID_LENGTHS_STEP not in admin[hierarchy - 1], admin[hierarchy - 1][-160:]
    assert BASELINE_STEP not in admin[hierarchy - 1]
    # The reverse: the limits page carries the baseline and ID procedures but never the
    # hierarchy one, so the two rows cannot quote each other's page.
    limits = _the_only_page(admin, BASELINE_STEP)
    assert limits == 39 and limits == _the_only_page(admin, ID_LENGTHS_STEP)
    assert HIERARCHY_STEP not in admin[limits - 1]
    assert ACTIVITY_STEP in admin[limits - 1]

    # The engineering guide is the one that answers all four from a single printed page, so
    # a citation of it is only honest if it says so.
    all_four = engineering[_the_only_page(engineering, BASELINE_STEP) - 1]
    assert _the_only_page(engineering, ID_LENGTHS_STEP) == _the_only_page(
        engineering, BASELINE_STEP
    )
    for step in (HIERARCHY_STEP, ACTIVITY_STEP, ID_LENGTHS_STEP):
        assert step in all_four, step


# ------------------------------------------------------ row 28: the baselines family
def test_the_baselines_number_and_the_copy_rule_are_printed_on_different_pages() -> None:
    """The ceiling is on p. 45 of 187, the page it bounds is on p. 40 of 187.

    This is the pair the ledger's row 28 needs: the Data Limits field page states the number
    ("You can enter a number between 1 and 50 in this field") and the Copy Baselines dialog
    page states what the number is for. Neither page quotes the other, so a row that claims
    the field bounds anything has to name both - and the administration guide, which has the
    procedure but none of the numbers, cannot carry the claim on its own.
    """

    admin, engineering = _corpora()

    # The administration guide gives the procedure only.
    procedure_page = _the_only_page(admin, BASELINE_STEP)
    assert procedure_page == 39 and _footer(admin[procedure_page - 1]) == ("4", "7")
    for sentence in (NO_LIMIT, COPIED_FIELD, RANGE_50, DIALOG_BOUNDED):
        assert not _count(admin, sentence), sentence

    field_page = _the_only_page(engineering, NO_LIMIT)
    assert field_page == 566 and _footer(engineering[field_page - 1]) == ("45", "187")
    body = engineering[field_page - 1]
    assert BASELINE_FIELD in body and COPIED_FIELD in body and RANGE_50 in body, body[-200:]
    # The field page is a field page: no procedure step from the tab is printed on it.
    assert DATA_LIMITS_CLICK not in body and ID_LENGTHS_STEP not in body

    dialog_page = _the_only_page(engineering, DIALOG_BOUNDED)
    assert dialog_page == 561 and _footer(engineering[dialog_page - 1]) == ("40", "187")
    dialog = engineering[dialog_page - 1]
    assert COPY_DIALOG_LEAD in dialog and COPY_CHECKBOX in dialog, dialog[:200]
    assert RANGE_50 not in dialog and NO_LIMIT not in dialog

    # And the tab's own field lead, printed p. 44 of 187, is one chunk before the numbers.
    lead_page = _the_only_page(engineering, DATA_LIMITS_LEAD)
    assert lead_page == 565 and _footer(engineering[lead_page - 1]) == ("44", "187")
    assert _count(engineering, COPIED_FIELD) == [field_page], _count(
        engineering, COPIED_FIELD
    )


# ----------------------------------------------------- row 4: the clickable websites
def test_the_site_rules_are_unique_in_the_administration_guide_only() -> None:
    """The precedence rule the shipped engine obeys is printed twice in the engineering guide.

    "A selected item with a wildcard ... overrides an unselected item" is on the procedure
    pages of both guides, but in G57535-02 it prints on ch. 12 p. 5 of 49 *and* inside the
    ch. 14 dialog pages (p. 63 of 187) - two different footers, so the sentence alone
    addresses nothing there. G57530-01 prints it once, on p. 2 of 7, which is the page the
    row cites.
    """

    admin, engineering = _corpora()

    tab_page = _the_only_page(admin, SITE_STEP)
    assert tab_page == 36 and _footer(admin[tab_page - 1]) == ("1", "7")
    assert PRIVILEGES in admin[tab_page - 1], admin[tab_page - 1][:160]
    # The rules follow the step onto the next printed page, and the step never returns.
    rules_page = _the_only_page(admin, SITE_OVERRIDE)
    assert rules_page == 37 and _footer(admin[rules_page - 1]) == ("2", "7")
    assert SITE_SPACE in admin[rules_page - 1] and SITE_EXAMPLE in admin[rules_page - 1]
    assert SITE_STEP not in admin[rules_page - 1]
    assert SITE_OVERRIDE not in admin[tab_page - 1]
    assert ID_LENGTHS_STEP not in admin[rules_page - 1]

    eng_tab = _the_only_page(engineering, SITE_STEP)
    assert eng_tab == 458 and _footer(engineering[eng_tab - 1]) == ("4", "49")
    assert _count(engineering, SITE_STEP) == [eng_tab], _count(engineering, SITE_STEP)
    ambiguous = _count(engineering, SITE_OVERRIDE)
    assert len(ambiguous) == 2, ambiguous
    assert [_footer(engineering[index - 1]) for index in ambiguous] == [
        ("5", "49"),
        ("63", "187"),
    ], ambiguous

    # The checkbox's own words are the engineering guide's contribution, printed p. 62 of 187.
    marked_page = _the_only_page(engineering, SITE_MARKED)
    assert marked_page == 583 and _footer(engineering[marked_page - 1]) == ("62", "187")
    assert SITE_LIST_FIELD in engineering[marked_page - 1]
    assert not _count(admin, SITE_MARKED), _count(admin, SITE_MARKED)


def test_the_quoted_site_rules_live_on_the_field_page_not_the_procedure_page() -> None:
    """The tab's own definitions print on p. 62 of 187; the procedure never repeats them.

    The module behind ``site_decision`` cited four sentences that exist on no page of either
    guide, and put the checkbox and site-list definitions on the procedure page. Both halves
    are pinned here so the wording has to be re-measured to change: the verbatim sentence with
    the chunk and footer that prints it, and the absence of the wording that was never printed.
    """

    admin, engineering = _corpora()

    # The field page: one chunk, printed p. 62 of 187, holding the tab lead and both state
    # rules - and no procedure step of its own.
    field = _the_only_page(engineering, SITE_TAB_LEAD)
    assert field == 583 and _footer(engineering[field - 1]) == ("62", "187")
    for sentence in (SITE_CHECKBOX_RULE, SITE_LIST_RULE):
        assert _the_only_page(engineering, sentence) == field, sentence
        assert not _count(admin, sentence), sentence
    assert SITE_MARKED in engineering[field - 1]
    assert SITE_LIST_FIELD in engineering[field - 1]
    assert SITE_STEP not in engineering[field - 1]

    # The procedure page prints the marking step and the rules block, but not the definitions.
    proc = _the_only_page(engineering, SITE_STEP)
    assert proc == 458 and _footer(engineering[proc - 1]) == ("4", "49")
    assert _the_only_page(engineering, SITE_MARK_RULE) == proc
    for sentence in (SITE_SCHEMES, SITE_SPACE_RULE, SITE_WILDCARD_RULE):
        assert _count(engineering, sentence) == [proc, field], sentence
    assert SITE_TAB_LEAD not in engineering[proc - 1]
    assert SITE_CHECKBOX_RULE not in engineering[proc - 1]

    # The administration guide has no field page for this tab: it prints the rules once, on
    # p. 2 of 7, which is the page row 4 cites.
    rules = _the_only_page(admin, SITE_SPACE_RULE)
    assert rules == 37 and _footer(admin[rules - 1]) == ("2", "7")
    for sentence in (SITE_SCHEMES, SITE_WILDCARD_RULE, SITE_MARK_RULE, SITE_OVERRIDE):
        assert sentence in admin[rules - 1], sentence
    assert not _count(admin, SITE_TAB_LEAD)

    # The override paragraph belongs to the page after the procedure, not to the procedure.
    assert SITE_OVERRIDE not in engineering[proc - 1]
    ambiguous = _count(engineering, SITE_OVERRIDE)
    assert ambiguous == [459, 584], ambiguous
    assert [_footer(engineering[index - 1]) for index in ambiguous] == [
        ("5", "49"),
        ("63", "187"),
    ], ambiguous

    # And the wording the module used to quote is not Help: it prints nowhere.
    for invented in SITE_UNPRINTED:
        assert not _count(admin, invented), invented
        assert not _count(engineering, invented), invented


def test_a_title_or_a_dialog_label_never_addresses_a_page() -> None:
    """Every topic title prints twice per guide and one of the two places has no footer.

    The first hit is the chapter's contents list - the chunk carries no "Page N of M" at all
    - and the second is the page that holds the procedure. The ch. 14 dialog labels behave the
    same way in the engineering guide: each appears on the Admin Preferences contents page
    (p. 10 of 187) beside the page that defines its fields. So the parity ledger may not
    address a topic by its heading; this leg is the reason the three rows cite steps.
    """

    admin, engineering = _corpora()

    for title in TOPIC_TITLES:
        for name, pages_ in (("admin", admin), ("eng", engineering)):
            hits = _count(pages_, title)
            assert len(hits) == 2, (name, title, hits)
            contents, page = hits
            # The first of the two is the chapter's contents list, which prints no footer at
            # all, so only the second chunk can be addressed by number.
            assert _footer(pages_[contents - 1]) is None, (name, title, contents)
            assert _footer(pages_[page - 1]) is not None, (name, title, page)

    # The ch. 14 labels are listed by the Admin Preferences contents page (p. 10 of 187) as
    # well as printed by the page that defines their fields, so a label is no address either.
    FIELD_PAGE_OF_LABEL = {
        DIALOG_LABELS[0]: ("87", "187"),
        DIALOG_LABELS[1]: ("44", "187"),
        DIALOG_LABELS[2]: ("62", "187"),
    }
    for label, field_footer in FIELD_PAGE_OF_LABEL.items():
        hits = _count(engineering, label)
        assert len(hits) == 2, (label, hits)
        assert _count(admin, label) == [], (label, _count(admin, label))
        footers = [_footer(engineering[index - 1]) for index in hits]
        assert footers[0] == ("10", "187"), (label, footers)
        assert footers[1] == field_footer, (label, footers)


# --------------------------------------------- the printed precedence rule, in the engine
def test_the_engine_answers_the_printed_pair_the_administration_page_works() -> None:
    """p. 2 of 7's worked example is the behaviour CUBI's launcher has to match.

    The page sets "Selected: https://*.magnacorp.com" against an unselected
    "https://apps.magnacorp.com" and says the marked wildcard wins, so the engine reports the
    marked row as the one that decided and names the row it overrode. The served route is
    covered in ``tests/test_adm005_exception_sites_v26.py``; this leg pins the rule to the
    page this unit's row 4 cites.
    """

    sites = (
        ExceptionSite("https://*.magnacorp.com", True),
        ExceptionSite("https://apps.magnacorp.com", False),
    )
    decision = site_decision(sites, "https://apps.magnacorp.com/development/projectnano")
    assert decision.launchable is True, decision
    assert decision.decided_by == "https://*.magnacorp.com", decision
    assert decision.override_of == "https://apps.magnacorp.com", decision

    # Flip only the checkboxes: the unmarked wildcard no longer overrides anything.
    reversed_ = (
        ExceptionSite("https://*.magnacorp.com", False),
        ExceptionSite("https://apps.magnacorp.com", False),
    )
    greyed = site_decision(reversed_, "https://apps.magnacorp.com/development")
    assert greyed.launchable is False, greyed
    assert greyed.override_of is None, greyed


# --------------------------------------- the sixth field of the tab, applied to a real write
def test_the_served_project_id_maximum_bounds_the_id_a_reflection_writes(tmp_path: Path) -> None:
    """The Note says "when you add new codes", so the copy's new project ID is the target.

    Nothing over HTTP proved the sixth field of the ID Lengths tab reached a write before
    this leg: the tab stored it, the Administration screen range-checked it, and no operation
    compared a real identifier with it. The reflection create is the one documented project
    copy in CUBI, so it is where the field is bound - for a typed ID and a generated one
    alike, refused before anything is written, and not applied to the platform owner's own
    account, which is exempt from every ceiling on this tab.
    """

    too_long = "CUBI-SRC-REFLECTION-LONG"  # 24 characters, past the 10 typed below
    fits = "CUBI-R10"  # 8 characters, inside the same stored maximum

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"]).session_id
        assert _read(runtime.app, admin)["id_lengths"]["project_id"] == 40
        assert _set_tab(runtime.app, admin, project_id=10)[0] == 200

        status, body = _request(
            runtime.app,
            "POST",
            REFLECTIONS,
            body={"reflection_project_id": too_long},
            cookie=admin,
        )
        assert status == 400, body[:300]
        assert _code(body) == "PROJECT_ID_TOO_LONG", body[:300]
        payload = _json(body)
        assert payload["detail"] == {
            "kind": "project_id",
            "limit": 10,
            "length": len(too_long),
        }, payload
        assert payload["details"] == payload["detail"], payload

        # Nothing half-created: the source lists no reflection, and the refused ID is not a
        # project the register can open.
        status, listed = _request(runtime.app, "GET", REFLECTIONS, cookie=admin)
        assert status == 200, listed[:200]
        assert _json(listed)["reflections"] == [], _json(listed)
        status, _missing = _request(
            runtime.app, "GET", f"/api/projects/{too_long}", cookie=admin
        )
        assert status == 403, (status, _missing[:200])
        # The register answers an unknown project and an unauthorised one alike, so the code
        # is the evidence: nothing was created under the refused ID.
        assert _code(_missing) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED", _missing[:200]

        # An ID that fits the same stored maximum is written by the same route.
        status, created = _request(
            runtime.app,
            "POST",
            REFLECTIONS,
            body={"reflection_project_id": fits},
            cookie=admin,
        )
        assert status == 201, created[:300]
        assert _json(created)["reflection"]["project_id"] == fits, _json(created)
        status, listed = _request(runtime.app, "GET", REFLECTIONS, cookie=admin)
        assert status == 200, listed[:200]
        assert [
            row["project_id"] for row in _json(listed)["reflections"]
        ] == [fits], _json(listed)

        # Widening the tab is enough, with no restart, because the ceiling is read per request.
        assert _set_tab(runtime.app, admin, project_id=40)[0] == 200
        status, again = _request(
            runtime.app,
            "POST",
            REFLECTIONS,
            body={"reflection_project_id": too_long},
            cookie=admin,
        )
        assert status == 201, again[:300]

        # The exemption is the account, not a field of the dialog: the same stored 10 refuses
        # the project administrator and does not bind the platform owner.
        assert _set_tab(runtime.app, admin, project_id=10)[0] == 200
        owner = runtime.sessions.create(PLATFORM_OWNER).session_id
        status, owned = _request(
            runtime.app,
            "POST",
            REFLECTIONS,
            body={"reflection_project_id": "CUBI-SRC-OWNER-TOO-LONG"},
            cookie=owner,
        )
        assert status == 201, owned[:300]
        assert _read(runtime.app, admin)["id_lengths"]["project_id"] == 10
    finally:
        runtime.close()


# ------------------------------------- ADM-004l: the three tabs a browser now paints and submits

GATE = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "qa"
    / "tools"
    / "v26-help-parity-audit"
    / "literal-syntax-gate.mjs"
)

HARNESS = (
    Path(__file__).resolve().parents[1]
    / "apps"
    / "web"
    / "e2e"
    / "admin-preferences-three-tabs-v26.mjs"
)
TIME_PERIODS_TAB_PAGE = "Time Periods tab - Admin Preferences dialog box (P6 Professional Only)"
TIME_PERIODS_MODE = (
    "Use assigned calendar to specify the number of work hours for each time period:"
)
TIME_PERIODS_ABBREVIATION = (
    "For each time period increment, specify the abbreviation you want to use"
)
TIME_PERIOD_RANGES = (
    "Valid range is 1-24.",
    "Valid range is 1-168.",
    "Valid range is 1-744.",
    "Valid range is 1-8784.",
)
CALENDAR_DIALOG_TITLE = "Hours per Time Period dialog box"
EARNED_VALUE_TAB_PAGE = "Earned Value tab - Admin Preferences dialog box (P6 Professional Only)"
EARNED_VALUE_LEAD = (
    "The Earned Value tab enables you to specify default settings for calculating earned value."
)
EARNED_VALUE_PF = "If you choose this option, type a factor in the PF field."
EARNED_VALUE_BASELINE = "When calculating earned value from a baseline use"
EARNED_VALUE_STEP = "Click the Earned Value tab"


def test_the_time_periods_tab_page_prints_the_abbreviations_and_no_range_at_all() -> None:
    """ch. 14 printed p. 173 of 187 is the tab's page and prints no range; the ranges are p. 86's.

    The page names the dialog, leads the "Hours per Time Period" section, prints both checkbox
    modes and the abbreviation sentence - and says nothing about 1-24, 1-168, 1-744 or 1-8784.
    Those four print on ch. 14 printed p. 86 of 187, the field page for the calendar-level
    "Hours per Time Period dialog box" that the p. 173 text itself sends the administrator to
    ("then specify the hours per time period for all defined calendars (choose Enterprise,
    Calendars)"). p. 86 is a shared page: its first heading is "Header tab - Page Setup dialog
    box", and it never says "Admin Preferences", so a range quoted beside the tab's page would be
    an address the corpus does not support. ``apps/web/e2e/admin-preferences-three-tabs-v26.mjs``
    paints the four placeholders from p. 86 and cites p. 173 for the rest; this leg is what keeps
    that split honest, because SC-30's checker never reads that file.
    """

    _, engineering = _corpora()

    tab_page = _the_only_page(engineering, TIME_PERIODS_TAB_PAGE)
    assert tab_page == 694, tab_page
    assert _footer(engineering[tab_page - 1]) == ("173", "187")
    for sentence in (TIME_PERIODS_MODE, TIME_PERIODS_ABBREVIATION):
        assert _count(engineering, sentence) == [tab_page], _count(engineering, sentence)
    assert "Valid range" not in engineering[tab_page - 1], engineering[tab_page - 1][-200:]

    range_page = _the_only_page(engineering, TIME_PERIOD_RANGES[0])
    assert range_page == 607, range_page
    assert _footer(engineering[range_page - 1]) == ("86", "187")
    for sentence in TIME_PERIOD_RANGES:
        assert _count(engineering, sentence) == [range_page], _count(engineering, sentence)
    body = engineering[range_page - 1]
    assert body.startswith("Chapter 14 Header tab - Page Setup dialog box"), body[:60]
    assert "Admin Preferences" not in body, body[-200:]

    # The dialog title is not an address either: the contents page lists it one chapter-earlier.
    assert _count(engineering, CALENDAR_DIALOG_TITLE) == [550, range_page], (
        _count(engineering, CALENDAR_DIALOG_TITLE)
    )


def test_the_earned_value_page_is_a_tab_in_help_and_a_fieldset_in_cubi() -> None:
    """Both guides give Earned Value its own tab; CUBI renders the printed tab as a fieldset.

    G57530-01 ch. 4 printed p. 5 of 7 (chunk 40) carries the procedure step "Click the Earned
    Value tab", and G57535-02 ch. 14 printed p. 57 of 187 (chunk 578) is the field page titled
    "Earned Value tab - Admin Preferences dialog box (P6 Professional Only)" - the page that
    prints "If you choose this option, type a factor in the PF field." and the baseline-mode
    sentence. So the Help's Earned Value is a tab of the same dialog as ID Lengths and Time
    Periods. The shipped client puts the three sections and the PF field in a
    ``<fieldset data-admin-earned-value-section>`` inside the Preferences tab and offers no
    "earned-value" tab button, which is the divergence this unit records rather than repairs: the
    fields, their ranges and the stored row are the printed ones, only the container differs.
    """

    admin, engineering = _corpora()
    assert CLIENT_SOURCE.exists(), CLIENT_SOURCE

    ev_page = _the_only_page(engineering, EARNED_VALUE_TAB_PAGE)
    assert ev_page == 578, ev_page
    assert _footer(engineering[ev_page - 1]) == ("57", "187")
    for sentence in (EARNED_VALUE_LEAD, EARNED_VALUE_PF, EARNED_VALUE_BASELINE):
        assert _count(engineering, sentence) == [ev_page], _count(engineering, sentence)
    assert _count(admin, EARNED_VALUE_STEP) == [40], _count(admin, EARNED_VALUE_STEP)
    assert _footer(admin[40 - 1]) == ("5", "7"), _footer(admin[40 - 1])
    # The field page shares its tab status with the other two units of this family.
    assert _count(engineering, ID_FIELD_LEAD) == [608], _count(engineering, ID_FIELD_LEAD)
    assert _count(engineering, TIME_PERIODS_TAB_PAGE) == [694]

    source = CLIENT_SOURCE.read_bytes().decode("utf-8", errors="replace")
    assert '["earned-value",' not in source, "the tab list grew an Earned Value button"
    assert "data-admin-earned-value-section" in source, "the fieldset the witness reads is gone"


def test_the_witness_file_cites_the_pages_this_file_resolves() -> None:
    """ADM-004l's harness is outside SC-30's 45-file list, so its four cites are pinned here.

    ``enumerate-cites3.py`` keeps only files whose *name* carries scenario/e2e/reflection, so a
    harness called ``admin-preferences-three-tabs-v26.mjs`` is invisible to it: nothing in CI
    would notice the header's page numbers drifting. Each of the four numbers the harness quotes
    is checked against the chunk whose own footer prints it, and the sentence the harness says it
    reads is checked to be on that chunk and nowhere else in the guide.
    """

    admin, engineering = _corpora()
    assert HARNESS.exists(), HARNESS
    harness = HARNESS.read_bytes().decode("utf-8", errors="replace")

    cited = (
        ("87", "187", ID_FIELD_LEAD, engineering),
        ("173", "187", TIME_PERIODS_ABBREVIATION, engineering),
        ("57", "187", EARNED_VALUE_PF, engineering),
        ("86", "187", TIME_PERIOD_RANGES[0], engineering),
        ("4", "7", ID_LENGTHS_STEP, admin),
        ("6", "49", ID_LENGTHS_STEP, engineering),
    )
    for page, size, sentence, pages_ in cited:
        quoted = f'"Page {page} of {size}"'
        assert f"p. {page}" in harness or quoted in harness, (
            f"the harness no longer cites printed p. {page} of {size}"
        )
        hits = _count(pages_, sentence)
        assert len(hits) == 1, f"{sentence[:52]!r} is on {len(hits)} pages: {hits}"
        assert _footer(pages_[hits[0] - 1]) == (page, size), _footer(pages_[hits[0] - 1])
    assert _the_only_page(engineering, ID_FIELD_LEAD) == 608
    assert _the_only_page(engineering, TIME_PERIODS_TAB_PAGE) == 694
    assert _the_only_page(engineering, EARNED_VALUE_TAB_PAGE) == 578
    assert _the_only_page(engineering, TIME_PERIOD_RANGES[0]) == 607
    assert _the_only_page(admin, ID_LENGTHS_STEP) == 39
    # The hint the harness asserts on the painted tab restates the range the page prints.
    assert ID_RANGE in admin[39 - 1] and ID_RANGE in engineering[460 - 1]
    assert "from 1 to 40" in engineering[608 - 1]


def _gate(*args: str) -> dict[str, object]:
    """Run the committed literal-syntax gate and hand back its JSON line."""

    node = shutil.which("node")
    if node is None:
        pytest.skip("node is unavailable on this runner, so the in-page expressions cannot be parsed")
    assert GATE.is_file(), f"the gate instrument is missing from {GATE}"
    done = subprocess.run(
        [node, str(GATE), *args],
        cwd=str(Path(__file__).resolve().parents[1]),
        capture_output=True,
        text=True,
    )
    body = json.loads(done.stdout.strip() or "{}")
    return {"_exit": done.returncode, "_stderr": done.stderr, **body}


def test_the_committed_gate_compiles_every_in_page_expression_of_the_harness() -> None:
    """Every reader string the ADM-004l harness sends to Page.evaluate must parse on its own.

    ``node --check`` passes a harness whose in-page expression is broken, because the broken text sits
    inside a template literal: run 2 of this unit died on exactly that (`Unexpected token '('` from a
    closer written `}()` where `})()` belonged), and the served preview reported it only as a page
    evaluation failure after a browser had been booted. This gate is the cheap layer in front of that.
    """

    report = _gate("--file", "apps/web/e2e/admin-preferences-three-tabs-v26.mjs")
    assert report["_exit"] == 0, report
    assert report["red"] == 0, f"an in-page expression does not compile: {report['reds']}"
    assert report["total"] >= 8, (
        f"the gate saw {report['total']} in-page expressions; the harness ships eleven readers, so "
        "either a reader stopped looking like an IIFE or the scanner is broken"
    )


def test_the_gate_reports_a_broken_closer_as_a_red_it_cannot_miss() -> None:
    """Negative control: the gate must fail on damage, and on exactly the damage it was given.

    Two classes, both measured rather than asserted: dropping the `)` that closes the arrow wrapper,
    which is the bug the unit actually shipped once, and opening a stray paren where the body's brace
    belongs. Each damaged copy has to report one red on the planted line, and the undamaged file has to
    report none afterwards.
    """

    report = _gate("--file", "apps/web/e2e/admin-preferences-three-tabs-v26.mjs", "--selftest")
    assert report["_exit"] == 0, f"selftest red: {report}"
    variants = {v["name"]: v for v in report["variants"]}
    assert set(variants) == {"missing-iife-close", "stray-paren"}, sorted(variants)
    for name, variant in variants.items():
        assert variant["applied"], f"{name} no longer matches anything in the harness"
        assert variant["red"] == 1, f"{name} reported {variant['red']} red, expected exactly 1: {variant}"
        assert variant["expectedLine"] in variant["redLines"], (
            f"{name} was planted on line {variant['expectedLine']} but the gate blamed "
            f"{variant['redLines']}"
        )
    assert report["restored"]["red"] == 0, "the undamaged copy is not green, so the plant proved nothing"


ATTRIBUTION = 'attributeWitnessNoise(report, "apiFailures"'
CLOBBER = "report.apiFailures ="
CLAIMED_BLOCK = "report.noiseAttribution = attribution;"


def _judged_field_clobbered(text: str) -> bool:
    """True when a harness re-assigns `apiFailures` after handing it to the attributor.

    ``attributeWitnessNoise`` (apps/web/e2e/witness-boot.mjs:140-185) publishes the untouched capture as
    `rawApiFailures`, the pairing as `claimedApiFailures`, and then shrinks the judged field to what no
    assertion explained. Re-assigning it afterwards restores the full capture, and the CI verdict
    (docs/qa/tools/v26-help-parity-audit/ci-witness-verdict.mjs:106-109) reads the judged field alone.
    """

    at = text.find(ATTRIBUTION)
    if at < 0:
        return False
    return CLOBBER in text[at:]


def test_the_harness_leaves_the_judged_noise_field_to_the_attributor() -> None:
    """The refusals this walk asserts must be attributed, not re-listed after the attribution.

    CI run 51041848887 is how the unit learned this: the browser leg finished 6/6 with
    `gitHead == testedCodeSha`, and the gate step refused the artifact with `apiFailures=4` - the three
    400s and the 409 the harness had just claimed, restored by a line that re-assigned the judged field
    after `attributeWitnessNoise` had shrunk it. The walk was green and the evidence said red, which is
    the worst shape a witness can have. This leg pins the order and carries its own negative control, so
    the historic shape still reads as damage.
    """

    harness = HARNESS.read_text(encoding="utf-8")
    assert harness.count(ATTRIBUTION) == 1, harness.count(ATTRIBUTION)
    assert harness.count(CLAIMED_BLOCK) == 1, harness.count(CLAIMED_BLOCK)
    assert not _judged_field_clobbered(harness), (
        "the harness re-assigns the judged apiFailures field after attributing it, so every refusal it "
        "claimed will be read as unexplained noise by the CI verdict"
    )
    assert "attribution.unclaimed === 0" in harness, (
        "the harness no longer refuses its own run over an unattributed refusal"
    )
    assert "report.apiFailures.length === 0" in harness, (
        "the harness no longer checks that the judged field shrank, which is the field CI judges"
    )
    plant = harness.replace(
        CLAIMED_BLOCK, CLAIMED_BLOCK + "\n      report.apiFailures = apiFailures;", 1
    )
    assert plant != harness, "the planted shape no longer fits the harness, so the control proves nothing"
    assert _judged_field_clobbered(plant), "the control cannot see the damage the unit actually shipped"

