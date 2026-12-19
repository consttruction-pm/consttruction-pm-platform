"""SC-30 — the quotations this unit placed are sheet sentences, paired with the cite they were placed for.

A printed-page cite is only worth anything if the sentence next to it is the sentence the sheet prints on that page.
SC-30 replaced blind cites (a page number with nothing quotable beside it) with Help sentences copied from
`docs/reference/help/engineering-v26/pages.txt`, so this file pins three things the census measures and a reader
cannot see from the diff:

* the verdict table — for every (file, cited range) this unit touched, the blind and green row counts the committed
  checker reports must stay exactly where SC-30 left them (`PAIRS`, `BLIND_AFTER`), except the one range SC-31
  extended when it repaired a cite that landed after this unit was measured (noted under `PAIRS`);
* the sentences — each quotation must resolve in the corpus, on a printed page inside the range it is cited as, and
  on the corpus line it resolved to when the unit landed (`SENTENCES`);
* the two mechanisms that made the work non-obvious — a quotation is only visible to the checker if its marks do not
  get consumed by an adjacent string literal (`test_a_straight_quotation_next_to_a_string_literal_is_invisible`), and
  one quotation can only testify for one cite (`test_group_demotions_are_unchanged`).

`enumerate-cites3.py` is the measuring instrument, so its bytes are pinned too: if it changes, these numbers stop
being comparable to the audit log.
"""

import hashlib
import importlib.util
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
CHECKER = REPO / "docs" / "workspace" / "evidence" / "sc22-citation-pairing-2026-12-13" / "enumerate-cites3.py"
PAGES = REPO / "docs" / "reference" / "help" / "engineering-v26" / "pages.txt"

# The checker's identity is its committed blob. This host checks text out with core.autocrlf=true, so the working copy
# of the checker carries CRLF (46142 bytes) while the blob carries LF (45381 bytes) and the two hash differently; a
# raw read_bytes() pin therefore passes locally and fails on a Linux runner. Newline-normalising first makes the pin
# the blob's own digest (git cat-file blob HEAD:docs/workspace/evidence/…/enumerate-cites3.py), which every checkout
# reproduces. Content changes still trip it — a one-character edit is not a line ending.
CHECKER_SHA256 = "7be5497b49ecc3a13aabb1207560eab12104a69cb8a2cd71e47e2357f72625cc"


def checker_digest():
    return hashlib.sha256(CHECKER.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


# (file, cited page, cited page to, blind rows before SC-30, blind rows after, green rows before, green rows after).
# "blind" is NO-QUOTE or NOT-IN-CORPUS, "green" is AGREE or ANCHOR-AGREE, as the census counted them on the parent
# commit a58908a58 and on this unit's tree.
PAIRS = [
    ("apps/web/e2e/projects-scenario-e2e.mjs", 22, 22, 6, 5, 0, 2),  # SC-31: see the note below the table
    ("apps/web/e2e/projects-scenario-e2e.mjs", 24, 24, 1, 0, 0, 1),
    ("apps/web/e2e/projects-scenario-e2e.mjs", 113, 113, 5, 3, 1, 3),
    ("apps/web/e2e/projects-scenario-menu-state-e2e.mjs", 24, 24, 1, 0, 0, 1),
    ("apps/web/e2e/projects-scenario-menu-state-e2e.mjs", 25, 25, 5, 4, 0, 1),
    ("apps/web/src/scenario-api.test.ts", 24, 24, 1, 0, 0, 1),
    ("apps/web/src/scenario-api.ts", 19, 20, 3, 2, 0, 1),
    ("apps/web/src/scenario-api.ts", 21, 22, 1, 0, 0, 1),
    ("apps/web/src/scenario-api.ts", 24, 24, 5, 3, 0, 2),
    ("apps/web/src/scenario-api.ts", 112, 113, 1, 0, 0, 1),
    ("apps/web/src/scenario-api.ts", 112, 114, 1, 0, 0, 1),
    ("apps/web/src/scenario-difference-report.test.ts", 113, 113, 3, 2, 0, 2),
    ("apps/web/src/scenario-merge-dialog.ts", 21, 22, 1, 0, 0, 1),
    ("apps/web/src/scenario-merge-dialog.ts", 112, 114, 1, 0, 0, 1),
    ("src/construction_pm/http/scenario_routes.py", 19, 20, 4, 2, 0, 2),
    ("src/construction_pm/http/scenario_routes.py", 21, 22, 1, 0, 0, 1),
    ("src/construction_pm/http/scenario_routes.py", 24, 24, 4, 3, 0, 1),
    ("src/construction_pm/http/scenario_routes.py", 112, 114, 1, 0, 0, 1),
    ("src/construction_pm/scenario_diff.py", 20, 21, 1, 0, 0, 1),
    ("src/construction_pm/scenario_diff.py", 25, 25, 6, 5, 1, 2),
    ("src/construction_pm/scenario_diff.py", 113, 113, 3, 1, 2, 4),
    ("src/construction_pm/scenario_merge.py", 21, 21, 7, 6, 4, 5),
    ("src/construction_pm/scenario_merge.py", 22, 22, 11, 10, 2, 3),
    ("src/construction_pm/scenario_merge.py", 25, 25, 17, 15, 11, 13),
    ("src/construction_pm/scenario_merge.py", 113, 113, 7, 6, 2, 3),
    ("src/construction_pm/scenario_merge.py", 113, 114, 2, 1, 0, 1),
    ("tests/test_scenario_diff.py", 20, 20, 1, 0, 0, 1),
    ("tests/test_scenario_diff.py", 20, 21, 1, 0, 0, 1),
    ("tests/test_scenario_diff.py", 25, 25, 4, 3, 0, 1),
    ("tests/test_scenario_diff.py", 113, 113, 7, 6, 2, 3),
    ("tests/test_scenario_http_routes.py", 19, 20, 3, 2, 0, 1),
    ("tests/test_scenario_http_routes.py", 21, 22, 1, 0, 0, 1),
    ("tests/test_scenario_http_routes.py", 24, 24, 2, 1, 1, 2),
    ("tests/test_scenario_http_routes.py", 112, 114, 1, 0, 0, 1),
    ("tests/test_scenario_merge.py", 21, 22, 3, 2, 0, 1),
    ("tests/test_scenario_merge.py", 25, 25, 7, 5, 4, 7),  # SC-33: see the second note below the table
    ("tests/test_scenario_merge.py", 112, 114, 1, 0, 0, 1),
    ("tests/test_scenario_merge.py", 113, 113, 8, 7, 0, 2),  # SC-33: see the second note below the table
    ("tests/test_scenario_service.py", 20, 20, 1, 0, 0, 2),  # SC-36: see the third note below the table
]

# One entry is not SC-30's own. SC-18w landed 459 lines in the probe while SC-31 was open, and ten of them cited a
# printed page with no sentence beside it, which put that file at 24 blind rows against the ceiling of 14 below.
# SC-31 repaired those ten rather than raising the ceiling, and one of them cites printed page 22 beside the same
# sentence this range already paired, so the page-22 range of that file gained a second green row on the merged tree
# while its blind count stayed at its pinned 5. That one number is amended to what the committed checker reads; the
# ceiling, the monotonic asserts, and every other row of this table are untouched. This note deliberately spells
# "printed page 22" rather than in the cite form: this file is inside the checker's scope, so a short form here would
# add two blind rows of its own to the census it is describing.
#
# Two more numbers are amended, and both by a rise in green rows only. SC-33's warning-surface test in the merge suite
# opens with a docstring that writes each Help address beside the corpus band that proves it — lines 977 and 982 of
# that file carry the printed-page-113 band 33852-33854 and the printed-page-25 band 15698-15699 on their own lines —
# and the committed checker reads those two addresses as ANCHOR-AGREE rows on ranges SC-30 measured before that
# docstring existed. The pairing is what this ledger exists to encourage, so the rows are recorded rather than removed:
# the blind counts on both ranges stayed at their pinned 5 and 7, the green counts rose by exactly one row each, and
# the before-columns and the monotonic asserts still hold them. Both amended numbers came from re-running the pinned
# checker over the merged tree (census-rows.py, in this unit's evidence folder, which prints every row and its source
# line; its per-file totals were cross-checked against ck.scan over the whole repo, which reads the same 6+1 green and
# 5 blind on printed page 25 and 1+1 green and 7 blind on printed page 113). The same file gained a third green row on
# the printed-page-22 range, which no row of this table pins, so nothing was amended for it. Nothing else in this file
# moved: the ceiling of apps/web/src/scenario-api.test.ts stayed at 2 because SC-33's extra blind row there was
# repaired rather than recorded — the file's payload has to reproduce the service's own sentence byte for byte, and the
# band that proves it now sits at the end of that same line instead of in the string.
#
# A third number is amended, and it is again a green rise with the blind count unmoved. SC-36's no-baseline test in
# the service suite opens its docstring with the printed-page-20 address beside the corpus band that proves it, on one
# line (that file, line 783), and the committed checker reads the pair as an ANCHOR-AGREE row on the same range whose
# AGREE row SC-30 repaired at line 578 of that file. Two rows now testify for that range where SC-30 measured one, so
# green_after reads 2; blind_after stays at its pinned 0, blind_before and green_before are untouched, and both
# monotonic asserts still hold. The row is recorded rather than removed for the same reason as SC-33's two: a cite
# carrying its own band is the outcome this gate exists to encourage. Measured with dump-cites.py in SC-36's evidence
# folder, the same committed checker this file pins, over this tree.
#
# Remaining blind cites per touched file after SC-30. Citing a page without a sentence is still allowed, so this is a
# ceiling rather than a target: new blind cites in these files must be repaired or recorded, not shipped silently.
BLIND_AFTER = {
    "apps/web/e2e/projects-scenario-e2e.mjs": 14,
    "apps/web/e2e/projects-scenario-menu-state-e2e.mjs": 4,
    "apps/web/src/scenario-api.test.ts": 2,
    "apps/web/src/scenario-api.ts": 9,
    "apps/web/src/scenario-difference-report.test.ts": 6,
    "apps/web/src/scenario-merge-dialog.ts": 17,
    "src/construction_pm/http/scenario_routes.py": 9,
    "src/construction_pm/scenario_diff.py": 11,
    "src/construction_pm/scenario_merge.py": 44,
    "tests/test_scenario_diff.py": 13,
    "tests/test_scenario_http_routes.py": 18,
    "tests/test_scenario_merge.py": 26,
    "tests/test_scenario_service.py": 2,
}

# (file, cited page, cited page to, the sentence the checker agreed, corpus line, printed page, booklet size).
# A phrase may be printed on more than one page of the booklet; the pinned occurrence is the one the row resolved to.
SENTENCES = [
    ("apps/web/e2e/projects-scenario-e2e.mjs", 22, 22, 'By        default, if there are any activities with changes, all activity check boxes will be        marked.', 15508, 22, 61),
    ("apps/web/e2e/projects-scenario-e2e.mjs", 24, 24, 'select    Source Project and click to move the Source Project field into the Selected Options    column', 15638, 24, 61),
    ("apps/web/e2e/projects-scenario-e2e.mjs", 113, 113, 'Display: Reflection Differences: Displays a menu        that permits you to perform the following operations: copy, select all, find, find        next, print preview.', 33859, 113, 187),
    ("apps/web/e2e/projects-scenario-e2e.mjs", 113, 113, 'Added: Indicates the field and        its corresponding value is present in the reflection, but not in the source project', 33862, 113, 187),
    ("apps/web/e2e/projects-scenario-e2e.mjs", 113, 113, 'copy,        select all, find, find next, print preview, expand all, and collapse all', 33860, 113, 187),
    ("apps/web/e2e/projects-scenario-menu-state-e2e.mjs", 24, 24, 'select    Source Project and click to move the Source Project field into the Selected Options    column', 15638, 24, 61),
    ("apps/web/e2e/projects-scenario-menu-state-e2e.mjs", 25, 25, "Why don't I see the Merge Reflection into Source Project menu   option when I right click on a reflection project?", 15671, 25, 61),
    ("apps/web/src/scenario-api.test.ts", 24, 24, 'Can I have multiple reflections pointing to the same source project?', 15645, 24, 61),
    ("apps/web/src/scenario-api.ts", 19, 20, 'In the context menu, click Create Reflection.', 15420, 20, 61),
    ("apps/web/src/scenario-api.ts", 21, 22, 'If there are any changes to merge, the system responds   by displaying the Preview Changes to Project dialog box.', 15435, 20, 61),
    ("apps/web/src/scenario-api.ts", 24, 24, 'The system responds by   displaying the name of the Project ID in the Source Project field of reflection projects.   Note that this field is read-only.', 15642, 24, 61),
    ("apps/web/src/scenario-api.ts", 24, 24, 'In the General section of the Available Options column, select     Source Project and click to move the Source Project field into the Selected Options     column.', 15638, 24, 61),
    ("apps/web/src/scenario-api.ts", 112, 113, 'Field:    Identifies the fields that have changed in the reflection. Value before merging:    Identifies data that populates this field in the source project.', 33877, 113, 187),
    ("apps/web/src/scenario-api.ts", 112, 114, 'Use the   Preview Changes to Project dialog box to choose which changes made to a reflection should   be merged into the source project.', 33837, 112, 187),
    ("apps/web/src/scenario-difference-report.test.ts", 113, 113, 'Activity: Shows all changes made to an activity  under an activity band.', 33851, 113, 187),
    ("apps/web/src/scenario-difference-report.test.ts", 113, 113, 'Subject Area: Shows all changes made to the project by  table (activity, codes, documents, issues, etc).', 33849, 113, 187),
    ("apps/web/src/scenario-merge-dialog.ts", 21, 22, 'There   are two ways the changes can be viewed, or grouped, in the Preview Changes to Project   dialog box: by subject area or by activity.', 15490, 21, 61),
    ("apps/web/src/scenario-merge-dialog.ts", 112, 114, 'Use the Preview   Changes to Project dialog box to choose which changes made to a reflection should be   merged into the source project.', 33837, 112, 187),
    ("src/construction_pm/http/scenario_routes.py", 19, 20, 'Otherwise, the system responds by displaying the Copy Baselines dialog box.', 15421, 20, 61),
    ("src/construction_pm/http/scenario_routes.py", 19, 20, 'If the project does not contain any baselines, the system responds              by creating a reflection.', 15420, 20, 61),
    ("src/construction_pm/http/scenario_routes.py", 21, 22, 'If there are any changes to merge, the system responds by displaying the Preview Changes to Project dialog box.', 15435, 20, 61),
    ("src/construction_pm/http/scenario_routes.py", 24, 24, 'The system responds by displaying the name of the Project ID in the Source Project field of reflection projects. Note that this field is read-only.', 15642, 24, 61),
    ("src/construction_pm/http/scenario_routes.py", 112, 114, 'Use the Preview Changes to Project dialog box to choose which changes made to a reflection should be merged into the source project.', 33837, 112, 187),
    ("src/construction_pm/scenario_diff.py", 20, 21, 'The Preview Changes to   Project dialog box provides a print function that allows you to print a report that lists   the differences between the reflection and the source project.', 15432, 20, 61),
    ("src/construction_pm/scenario_diff.py", 25, 25, 'Scheduling related date fields are not shown   in the preview but may be updated upon merging changes', 15698, 25, 61),
    ("src/construction_pm/scenario_diff.py", 25, 25, 'Scheduling related date fields are not shown in the preview but may be  updated upon merging changes.', 15698, 25, 61),
    ("src/construction_pm/scenario_diff.py", 113, 113, 'Subject Area: Shows all changes   made to the project by table (activity, codes, documents, issues, etc).', 33849, 113, 187),
    ("src/construction_pm/scenario_diff.py", 113, 113, 'The field has either          been deleted from the reflection or the field has been added to the source project          after the reflection was created.', 33867, 113, 187),
    ("src/construction_pm/scenario_diff.py", 113, 113, 'will also be displayed in their     respective banding', 33853, 113, 187),
    ("src/construction_pm/scenario_merge.py", 21, 21, 'ready to either preview and/or merge selected changes', 15461, 21, 61),
    ("src/construction_pm/scenario_merge.py", 21, 21, 'Changes you make to the following fields in a reflection   project will result in new entries being added to the source project when you merge a   reflection into the source project', 15471, 21, 61),
    ("src/construction_pm/scenario_merge.py", 21, 21, 'preview and/or merge selected changes', 15461, 21, 61),
    ("src/construction_pm/scenario_merge.py", 21, 21, 'You will also need superuser access to the source project', 15467, 21, 61),
    ("src/construction_pm/scenario_merge.py", 22, 22, 'Mark the Create a copy of the source project as a baseline if         you would like to create a baseline in the source project with the name of the project         with - Bx appended to it', 15534, 22, 61),
    ("src/construction_pm/scenario_merge.py", 25, 25, "Q. What happens if the merge fails? A. The system responds with a message that the  merge process failed, creating the prmReflectionMerge.log file in the temporary  directory, and notifying of log file's location", 15693, 25, 61),
    ("src/construction_pm/scenario_merge.py", 25, 25, "Why don't I see the Merge Reflection into Source Project menu  option when I right click on a reflection project?", 15671, 25, 61),
    ("src/construction_pm/scenario_merge.py", 25, 25, 'You do not have super user privileges to both the          source project and the reflection', 15687, 25, 61),
    ("src/construction_pm/scenario_merge.py", 25, 25, "Why don't I see the Merge Reflection into Source Project menu option when I right         click on a reflection project?", 15671, 25, 61),
    ("src/construction_pm/scenario_merge.py", 25, 25, 'Scheduling related date fields are not shown in the preview but', 15698, 25, 61),
    ("src/construction_pm/scenario_merge.py", 113, 113, 'you will have to manually delete them from the source project', 33870, 113, 187),
    ("src/construction_pm/scenario_merge.py", 113, 113, 'Added: Indicates the field and its corresponding value is present in         the reflection, but not in the source project', 33862, 113, 187),
    ("src/construction_pm/scenario_merge.py", 113, 114, 'Keep reflection (x): Mark this   radio button to keep the reflection in the database after merging it with the source project.', 33888, 113, 187),
    ("tests/test_scenario_diff.py", 20, 20, 'The Preview Changes to Project dialog box provides a print     function that allows you to print a report that lists the differences between the     reflection and the source project.', 15432, 20, 61),
    ("tests/test_scenario_diff.py", 20, 21, 'The Preview Changes to Project dialog box provides a print function that allows you to print a report that lists the differences between the reflection and the source project.', 15432, 20, 61),
    ("tests/test_scenario_diff.py", 25, 25, 'Why is the Merge Reflection into Source Project disabled?', 15682, 25, 61),
    ("tests/test_scenario_diff.py", 113, 113, 'Subject Area: Shows all changes made to the project by table (activity, codes, documents, issues, etc).', 33849, 113, 187),
    ("tests/test_scenario_diff.py", 113, 113, 'Since all check boxes are selected by default', 33857, 113, 187),
    ("tests/test_scenario_http_routes.py", 19, 20, 'In the context menu, click     Create Reflection.', 15420, 20, 61),
    ("tests/test_scenario_http_routes.py", 21, 22, 'If there are any changes to merge, the system responds by displaying the Preview Changes to Project dialog box.', 15435, 20, 61),
    ("tests/test_scenario_http_routes.py", 24, 24, 'Can I have multiple reflections     pointing to the same source project?', 15645, 24, 61),
    ("tests/test_scenario_http_routes.py", 24, 24, 'The system responds by displaying the name of the Project ID in  the Source Project field of reflection projects. Note that this field is read-only.', 15642, 24, 61),
    ("tests/test_scenario_http_routes.py", 112, 114, 'Use the Preview Changes to Project dialog box to choose which changes made to a reflection should be merged into the source project.', 33837, 112, 187),
    ("tests/test_scenario_merge.py", 21, 22, 'If there are any changes to merge, the system responds by displaying the Preview Changes to Project dialog box.', 15435, 20, 61),
    ("tests/test_scenario_merge.py", 25, 25, 'Why is the Merge Reflection into Source Project disabled?', 15682, 25, 61),
    ("tests/test_scenario_merge.py", 25, 25, 'The source project has been checked out', 15684, 25, 61),
    ("tests/test_scenario_merge.py", 25, 25, 'Scheduling related date fields are not shown in the preview but may be     updated upon merging changes', 15698, 25, 61),
    ("tests/test_scenario_merge.py", 25, 25, "Why don't I see the Merge     Reflection into Source Project menu option when I right click on a reflection project?", 15671, 25, 61),
    ("tests/test_scenario_merge.py", 25, 25, 'You do not have super user privileges to both the source project and the      reflection', 15687, 25, 61),
    ("tests/test_scenario_merge.py", 112, 114, 'Use the Preview Changes to Project dialog box to choose which changes made to a reflection should be merged into the source project.', 33837, 112, 187),
    ("tests/test_scenario_merge.py", 113, 113, 'Added: Indicates the field and its     corresponding value is present in the reflection, but not in the source project.', 33862, 113, 187),
    ("tests/test_scenario_service.py", 20, 20, 'For any baselines you want to copy, mark checkbox(s) in the Copy     column of the Copy Baselines dialog box and click OK.', 15422, 20, 61),
]

# A sentence the sheet does not print, in the shape of one it does. Used as the negative control: without it the
# corpus lookup above could pass on a matcher that finds everything.
FABRICATED = "The Preview Changes to Project dialog box prints only fields that were deleted from the reflection."


def load_checker():
    spec = importlib.util.spec_from_file_location("cubi_enumerate_cites3", CHECKER)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["cubi_enumerate_cites3"] = mod          # py3.13: @dataclass needs the module registered first
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def ck():
    return load_checker()


@pytest.fixture(scope="module")
def corpus(ck):
    return ck.Corpus(str(PAGES))


@pytest.fixture(scope="module")
def census(ck, corpus):
    """(file, range) -> {kind: rows}, from the checker this repo already carries, run over the working tree."""
    files, rows, _skipped = ck.scan(corpus, str(REPO), "v3")
    table = {}
    for r in rows:
        key = (r["rel"], min(r["cited"], r["cited_to"]), max(r["cited"], r["cited_to"]))
        table.setdefault(key, {}).setdefault(r["kind"], 0)
        table[key][r["kind"]] += 1
    return files, rows, table


def _sum(table, key, kinds):
    return sum(table.get(key, {}).get(kind, 0) for kind in kinds)


BLIND_KINDS = ("NO-QUOTE", "NOT-IN-CORPUS")
GREEN_KINDS = ("AGREE", "ANCHOR-AGREE")


def test_the_measuring_checker_is_unchanged():
    assert checker_digest() == CHECKER_SHA256, (
        "the citation checker changed; the counts pinned below are census numbers and must be re-measured, not edited")


def test_repaired_ranges_keep_their_verdicts(census):
    """Each cite range SC-30 repaired is still green by the same number of rows and blind by the same number."""
    _files, _rows, table = census
    broken = []
    for rel, lo, hi, blind_before, blind_after, green_before, green_after in PAIRS:
        key = (rel, lo, hi)
        got_blind = _sum(table, key, BLIND_KINDS)
        got_green = _sum(table, key, GREEN_KINDS)
        if got_blind != blind_after or got_green != green_after:
            broken.append((key, blind_before, blind_after, got_blind, green_before, green_after, got_green))
        assert got_blind <= blind_before, (key, blind_before, got_blind)
        assert got_green >= green_before, (key, green_before, got_green)
    assert not broken, "verdict counts moved after SC-30: %s" % broken[:6]


def test_quotations_are_printed_on_the_page_they_are_cited_as(ck, corpus):
    """No quotation may testify for a page it is not printed on, and none may have been reworded since it landed."""
    wrong_page, absent = [], []
    for rel, lo, hi, phrase, line, page, size in SENTENCES:
        hits = corpus.occurrences(phrase)
        if (line, page, size) not in hits:
            absent.append((rel, lo, hi, phrase[:60], hits[:3]))
            continue
        pages = {h[1] for h in hits if h[2] == size}
        if not any(min(lo, hi) <= p <= max(lo, hi) for p in pages if p):
            wrong_page.append((rel, lo, hi, phrase[:60], sorted(p for p in pages if p)))
    assert not absent, "quotation no longer resolves in the sheet corpus: %s" % absent[:6]
    assert not wrong_page, "quotation is printed outside its cited range: %s" % wrong_page[:6]


def test_no_blind_creep_in_the_touched_files(census):
    """Blind cites per file may fall, never rise, in the files this unit quoted."""
    _files, _rows, table = census
    creep = []
    for rel, ceiling in BLIND_AFTER.items():
        got = sum(n for (r, _lo, _hi), kinds in table.items() for kind, n in kinds.items()
                  if r == rel and kind in BLIND_KINDS)
        if got > ceiling:
            creep.append((rel, ceiling, got))
    assert not creep, "blind cites added to quoted files: %s" % creep


def test_a_fabricated_sentence_does_not_agree(ck, corpus):
    """Negative control: the corpus lookup and the range judge must both refuse a sentence the sheet never prints."""
    hits = corpus.occurrences(FABRICATED)
    assert hits == [], "the corpus matcher found a sentence it should not find: %s" % hits[:3]
    assert ck.judge3(corpus, 21, 22, 61, hits)[0] != "AGREE"
    assert ck.judge3(corpus, 21, 22, 61, [(15490, 21, 61)])[0] == "AGREE"   # known-positive for the same call


def test_a_straight_quotation_next_to_a_string_literal_is_invisible(ck):
    """Why SC-30 quotes with typographic marks: a stray `"` pairs with the Help sentence's opening mark.

    `quote_records` takes non-overlapping matches over the whole file, and QUOTE accepts 25 to 220 characters between
    marks. A code string literal whose closing mark sits that far before a straight-quoted sentence therefore pairs
    with that sentence's opening mark and hides real Help text; the mark consumed this way leaves the cite blind. The
    curly marks cannot be a closer for such a pair, so the sentence stays visible. This is the mechanism, pinned
    directly — and it is why every quotation SC-30 placed uses typographic marks.
    """
    sentence = "Scheduling related date fields are not shown in the preview but may be updated upon merging changes."
    straight = [
        "MERGE_FAILURE_LOG_NAME = \"prmReflectionMerge.log\"",
        "#  the sheet answers why the merge is refused, and p.25 reads \"%s\"" % sentence,
        "HINT = \"the next string literal gives that stray closer somewhere to land\"",
    ]
    curly = [
        "MERGE_FAILURE_LOG_NAME = \"prmReflectionMerge.log\"",
        "#  the sheet answers why the merge is refused, and p.25 reads “%s”" % sentence,
        "HINT = \"the next string literal gives that stray closer somewhere to land\"",
    ]
    straight_texts = {ck.norm(r["text"]) for r in ck.quote_records(straight)}
    curly_texts = {ck.norm(r["text"]) for r in ck.quote_records(curly)}
    assert ck.norm(sentence) in curly_texts, "the curly quotation must be visible to the checker"
    assert ck.norm(sentence) not in straight_texts, (
        "the straight quotation was visible; the parity trap this test pins has changed, so re-measure the census")


def test_group_demotions_are_unchanged(census):
    """One quotation testifies for one cite: SC-30 placed sentences so that no passing row lost its own phrase."""
    _files, rows, _table = census
    groups = [r for r in rows if r["kind"] == "GROUP"]
    assert len(groups) == 24, "GROUP rows moved to %d; the 24 pinned here are the count on the SC-30 tree" % len(groups)
