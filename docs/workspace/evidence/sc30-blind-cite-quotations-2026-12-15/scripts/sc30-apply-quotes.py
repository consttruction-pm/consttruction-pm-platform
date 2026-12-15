"""SC-30 step 8 (rev 2) — splice reviewed Help sentences into the citing comments, then measure.

Rev 1 used straight `"` marks and lost six of twenty-three splices to a mechanism the probe made visible: the
committed checker walks the comment-marker-stripped join of the whole file with `QUOTE = ["“]([^"“”]{25,220})["”]`
and takes **non-overlapping** matches, so a `"` inside adjacent code can consume the opening mark of a comment
quotation. `scenario_merge.py:139` reads `MERGE_FAILURE_LOG_NAME = "prmReflectionMerge.log"`, and the ~105 characters
between that literal's closing mark and my quotation's opening mark is inside the 25..220 window, so the two paired
off as a (non-existent) phrase and my quotation was invisible — the row stayed NOT-IN-CORPUS with the sentence sitting
right there. Same story for a docstring's third `"` reaching into the body (`test_...py:1241` → `scenario_merge.py:1243`).

Curly quotes fix it by construction: `“` is in the *opener* class but not the *closer* class, and it is excluded from
the content class, so a stray straight `"` scanning forward cannot stop on my `“` — its run of content ends there and
the attempt fails. The quotation then matches on its own terms. Straight quotes stay everywhere they already were.

Every splice is still verified against the corpus: the sentence must be printed, and printed on a page inside the
cited range. The row-level truth is `sc30-gate-diff.py`, which aborts on any regression.

Usage: py -3 sc30-apply-quotes.py <worktree-root>
"""
import os
import sys

sys.stdout.reconfigure(encoding="utf-8", newline="\n")

ROOT = os.path.abspath(sys.argv[1])
CK = os.path.join(ROOT, "docs", "workspace", "evidence", "sc22-citation-pairing-2026-12-13", "enumerate-cites3.py")
ENG = os.path.join(ROOT, "docs", "reference", "help", "engineering-v26", "pages.txt")
CURLY = "“”"


def load(name, path):
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod          # py3.13: @dataclass needs the module registered before exec
    spec.loader.exec_module(mod)
    return mod


ck = load("cks30a", CK)
corpus = ck.Corpus(ENG)

# (rel, old block, new block) — `old` must occur exactly once in the file.
EDITS = [
# ------------------------------------------------------------ src/construction_pm/http/scenario_routes.py
("src/construction_pm/http/scenario_routes.py",
 """in the Projects view context menu (printed p.19-20 of 61, with the Copy Baselines
dialog when the source holds baselines) and *Merge Reflection into Source Project*,
which opens the *Preview Changes to Project* dialog (printed p.21-22 of 61 and
p.112-114 of 187). This module serves both under ``/api/projects/{id}/scenario*``:""",
 """in the Projects view context menu (printed p.19-20 of 61, where “Otherwise, the system
responds by displaying the Copy Baselines dialog box.” is the sheet's answer for a source
that holds baselines) and *Merge Reflection into Source Project*, which opens the *Preview
Changes to Project* dialog (printed p.21-22 of 61, “If there are any changes to merge, the
system responds by displaying the Preview Changes to Project dialog box.”, and p.112-114 of
187, “Use the Preview Changes to Project dialog box to choose which changes made to a
reflection should be merged into the source project.”). This module serves both under
``/api/projects/{id}/scenario*``:"""),

("src/construction_pm/http/scenario_routes.py",
 """(printed p.24 of 61) — sits under ``/api/scenario`` because a page of rows has no""",
 """(printed p.24 of 61, “The system responds by displaying the name of the Project ID in the
Source Project field of reflection projects. Note that this field is read-only.”) — sits under
``/api/scenario`` because a page of rows has no"""),

("src/construction_pm/http/scenario_routes.py",
 """            # p.19-20: the source-scoped half of the journey. The list feeds the
            # Projects view's Source Project column and the dialog's "reflection (x)"
            # label (the FAQ allows several reflections per source); the create is
            # the Create Reflection context menu, including its Copy Baselines answer.""",
 """            # p.19-20: “If the project does not contain any baselines, the system responds
            # by creating a reflection.” The list feeds the Projects view's Source Project
            # column and the dialog's "reflection (x)" label (the FAQ allows several
            # reflections per source, “Can I have multiple reflections pointing to the same
            # source project?”); the create is the Create Reflection context menu, including
            # its Copy Baselines answer."""),

# ------------------------------------------------------------ src/construction_pm/scenario_merge.py
("src/construction_pm/scenario_merge.py",
 """* **After merging** (pp.22-23, corpus 15540-15577; p.113-114). ``Keep reflection`` is the supported outcome.""",
 """* **After merging** (pp.22-23, corpus 15540-15577; p.113-114, “Keep reflection (x): Mark this
  radio button to keep the reflection in the database after merging it with the source project.”).
  ``Keep reflection`` is the supported outcome."""),

("src/construction_pm/scenario_merge.py",
 """* **Identity changes** (p.21 note). A changed Activity ID yields a *new* record in the
  source rather than an update. That falls out of the difference contract for free:""",
 """* **Identity changes** (p.21 note: “Changes you make to the following fields in a reflection
  project will result in new entries being added to the source project when you merge a
  reflection into the source project”). A changed Activity ID yields a *new* record in the
  source rather than an update. That falls out of the difference contract for free:"""),

("src/construction_pm/scenario_merge.py",
 """# p.25's hide rules for the *Merge Reflection into Source Project* entry. They are menu
# reasons, not HTTP refusals, so they never enter ``_STATUS_BY_CODE``.""",
 """# p.25's hide rules, from “Why don't I see the Merge Reflection into Source Project menu
# option when I right click on a reflection project?”. They are menu reasons, not HTTP
# refusals, so they never enter ``_STATUS_BY_CODE``."""),

("src/construction_pm/scenario_merge.py",
 """        p.25 lists five reasons the *Merge Reflection into Source Project* entry is
        hidden and three it is disabled. The hidden half is state the row already""",
 """        p.25 lists five reasons the *Merge Reflection into Source Project* entry is hidden
        (“Why don't I see the Merge Reflection into Source Project menu option when I right
        click on a reflection project?”) and three it is disabled (“Why is the Merge
        Reflection into Source Project disabled?”). The hidden half is state the row already"""),

("src/construction_pm/scenario_merge.py",
 """        Returns ``(requested, name_override, currency_override)``. Help p.22 gives the box
        and the derived name but no currency field, while the platform's capture boundary""",
 """        Returns ``(requested, name_override, currency_override)``. Help p.22 gives the box
        and the derived name — “Mark the Create a copy of the source project as a baseline if
        you would like to create a baseline in the source project with the name of the project
        with - Bx appended to it” — but no currency field, while the platform's capture boundary"""),

("src/construction_pm/scenario_merge.py",
 """        Three of the four statuses p.113 of 187 names describe a whole record rather than a
        field -- *Added*, *Not in Reflection*, *Duplicate Record* -- and ``scenario_diff``""",
 """        Three of the four statuses p.113 of 187 names describe a whole record rather than a
        field -- *Added* (“Added: Indicates the field and its corresponding value is present in
        the reflection, but not in the source project”), *Not in Reflection*, *Duplicate
        Record* -- and ``scenario_diff``"""),

# ------------------------------------------------------------ src/construction_pm/scenario_diff.py
("src/construction_pm/scenario_diff.py",
 """* The product procedure. Help G57535-02 *Printing a reflection difference
  report* / *Preview changes to be merged* (printed p.20-21 of 61) and the
  *Preview Changes to Project dialog box* reference (printed p.113 of 187)""",
 """* The product procedure. Help G57535-02 *Printing a reflection difference
  report* / *Preview changes to be merged* (printed p.20-21 of 61, “The Preview Changes to
  Project dialog box provides a print function that allows you to print a report that lists
  the differences between the reflection and the source project.”) and the *Preview Changes
  to Project dialog box* reference (printed p.113 of 187, “Subject Area: Shows all changes
  made to the project by table (activity, codes, documents, issues, etc).”)"""),

("src/construction_pm/scenario_diff.py",
 """# Help p.25: scheduling-related date fields are recorded but not displayed.""",
 """# Help p.25: “Scheduling related date fields are not shown in the preview but may be
# updated upon merging changes.” — recorded, but not displayed."""),

("src/construction_pm/scenario_diff.py",
 """        # Help p.113 gives two causes for a *Not in Reflection* row: deleted from
        # the reflection, or added to the source after it was created. This build""",
 """        # Help p.113 gives two causes for a *Not in Reflection* row: “The field has either
        # been deleted from the reflection or the field has been added to the source project
        # after the reflection was created.” This build"""),

# ------------------------------------------------------------ apps/web/src
("apps/web/src/scenario-api.ts",
 """ * The routes mirror the Help G57535-02 journey: Create Reflection (printed
 * p.19-20 of 61) and the *Preview Changes to Project* dialog (p.21-22 of 61 and
 * p.112-114 of 187). Every response is shape-checked before it reaches a caller,""",
 """ * The routes mirror the Help G57535-02 journey: Create Reflection (printed
 * p.19-20 of 61, “In the context menu, click Create Reflection.”) and the *Preview Changes
 * to Project* dialog (p.21-22 of 61, “If there are any changes to merge, the system responds
 * by displaying the Preview Changes to Project dialog box.”, and p.112-114 of 187, “Use the
 * Preview Changes to Project dialog box to choose which changes made to a reflection should
 * be merged into the source project.”). Every response is shape-checked before it reaches a
 * caller,"""),

("apps/web/src/scenario-api.ts",
 """/** One grid line of the *Preview Changes to Project* dialog (p.112-113). */""",
 """/** One grid line of the *Preview Changes to Project* dialog (p.112-113, “Field:
 *  Identifies the fields that have changed in the reflection. Value before merging:
 *  Identifies data that populates this field in the source project.”). */"""),

("apps/web/src/scenario-api.ts",
 """ * One register row's Source Project answer (Help G57535-02 p.24).""",
 """ * One register row's Source Project answer (Help G57535-02 p.24, “The system responds by
 * displaying the name of the Project ID in the Source Project field of reflection projects.
 * Note that this field is read-only.”)."""),

("apps/web/src/scenario-api.ts",
 """   * p.24: the Source Project field for a page of register rows, in one read.""",
 """   * p.24: the Source Project field for a page of register rows, in one read — the sheet
   * adds the column with “In the General section of the Available Options column, select
   * Source Project and click to move the Source Project field into the Selected Options
   * column.”, and the field it then prints is read-only."""),

("apps/web/src/scenario-merge-dialog.ts",
 """ * The *Preview Changes to Project* dialog (Help G57535-02, printed p.21-22 of 61
 * and p.112-114 of 187) — Line 2 scenario wiring.""",
 """ * The *Preview Changes to Project* dialog (Help G57535-02, printed p.21-22 of 61, “There
 * are two ways the changes can be viewed, or grouped, in the Preview Changes to Project
 * dialog box: by subject area or by activity.”, and p.112-114 of 187, “Use the Preview
 * Changes to Project dialog box to choose which changes made to a reflection should be
 * merged into the source project.”) — Line 2 scenario wiring."""),

("apps/web/src/scenario-api.test.ts",
 """ * One page of register rows as the service answers them (Help v26 p.24, SC-13): the
 * Source Project field is a read-only label of the source's Project ID, so the batch has
 * to arrive whole or not at all.""",
 """ * One page of register rows as the service answers them (Help v26 p.24, SC-13): the
 * sheet answers “Can I have multiple reflections pointing to the same source project?”
 * with yes, so several rows can name one source, and the Source Project field is a
 * read-only label of the source's Project ID, so the batch has to arrive whole or not at
 * all."""),

("apps/web/src/scenario-difference-report.test.ts",
 """test("p.113 Activity banding vs Subject Area banding both reach the report", () => {""",
 """// The two bandings p.113 of 187 offers: “Activity: Shows all changes made to an activity
// under an activity band.” and “Subject Area: Shows all changes made to the project by
// table (activity, codes, documents, issues, etc).” Both must reach the report.
test("p.113 Activity banding vs Subject Area banding both reach the report", () => {"""),

# ------------------------------------------------------------ apps/web/e2e
("apps/web/e2e/projects-scenario-e2e.mjs",
 """  // that order has already moved once: SC-13's Source Project column (p.24 of 61) went
  // in at index 2 and pushed Status from 6 to 7, so a hard cell index silently read the""",
 """  // that order has already moved once: SC-13's Source Project column (p.24 of 61, “select
  // Source Project and click to move the Source Project field into the Selected Options
  // column”) went in at index 2 and pushed Status from 6 to 7, so a hard cell index read the"""),

("apps/web/e2e/projects-scenario-e2e.mjs",
 """      // Help p.113 renders the pair as "Display: Reflection Differences": the span
      // carries the sentence's colon, the select's accessible name is the bare label.""",
 """      // Help p.113 renders the pair as “Display: Reflection Differences: Displays a menu
      // that permits you to perform the following operations: copy, select all, find, find
      // next, print preview.” — the span carries the sentence's colon, the select's
      // accessible name is the bare label."""),

("apps/web/e2e/projects-scenario-e2e.mjs",
 """      // Help G57535-02 printed p.113 of 187 lists *Added* among the four statuses the Preview
      // Changes dialog can show, and p.22 says every changed activity's check box is marked by
      // default. Before this unit the status could not appear at all: scenario_diff builds an""",
 """      // Help G57535-02 printed p.113 of 187 lists *Added* — “Added: Indicates the field and
      // its corresponding value is present in the reflection, but not in the source project” —
      // among the four statuses the Preview Changes dialog can show, and p.22 says every
      // changed activity's check box is marked by default. Before this unit the status could
      // not appear at all: scenario_diff builds an"""),

("apps/web/e2e/projects-scenario-menu-state-e2e.mjs",
 """ * G57535-02 printed p.25 of 61 lists five reasons the *Merge Reflection into Source
 * Project* entry is hidden and three it is disabled. SC-12 makes the register *ask the""",
 """ * G57535-02 printed p.25 of 61 lists five reasons the *Merge Reflection into Source
 * Project* entry is hidden — “Why don't I see the Merge Reflection into Source Project menu
 * option when I right click on a reflection project?” — and three it is disabled. SC-12
 * makes the register *ask the"""),

("apps/web/e2e/projects-scenario-menu-state-e2e.mjs",
 """  // that order has already moved once: SC-13's Source Project column (p.24 of 61) went
  // in at index 2 and pushed Status from 6 to 7, so a hard cell index silently read the""",
 """  // that order has already moved once: SC-13's Source Project column (p.24 of 61, “select
  // Source Project and click to move the Source Project field into the Selected Options
  // column”) went in at index 2 and pushed Status from 6 to 7, so a hard cell index read the"""),

# ------------------------------------------------------------ tests
("tests/test_scenario_merge.py",
 """anchored in Help G57535-02: printed p.21-22 of 61 (the procedure and its notes),
printed p.112-114 of 187 (the Preview Changes to Project dialog reference) and printed
p.25 of 61 (the reflection FAQ). Where the Help cannot be honoured at all the test
asserts the *refusal*, never a substitute behaviour.""",
 """anchored in Help G57535-02: printed p.21-22 of 61, “If there are any changes to merge,
the system responds by displaying the Preview Changes to Project dialog box.”, printed
p.112-114 of 187, “Use the Preview Changes to Project dialog box to choose which changes
made to a reflection should be merged into the source project.”, and printed p.25 of 61,
“Why is the Merge Reflection into Source Project disabled?”. Where the Help cannot be
honoured at all the test asserts the *refusal*, never a substitute behaviour."""),

("tests/test_scenario_merge.py",
 """    \"\"\"p.113: the Status column can say *Added*. An added activity carries no field
    differences, so the record itself has to be the line -- and it has to offer the box the
    plan will honour, because ``mergeRequest`` sends exactly the ids the grid offered.\"\"\"""",
 """    \"\"\"p.113: the Status column can say *Added* — “Added: Indicates the field and its
    corresponding value is present in the reflection, but not in the source project.” An
    added activity carries no field differences, so the record itself has to be the line --
    and it has to offer the box the plan will honour, because ``mergeRequest`` sends exactly
    the ids the grid offered.\"\"\""""),

("tests/test_scenario_merge.py",
 """    \"\"\"p.25 hides *Merge Reflection into Source Project* for a project with no source
    value, for a source value without a what-if status, and for a what-if status without
    a source value. Each row shape is answered with its own reason, because a menu that
    simply shortens itself leaves the operator guessing.\"\"\"""",
 """    \"\"\"p.25 hides *Merge Reflection into Source Project* — “Why don't I see the Merge
    Reflection into Source Project menu option when I right click on a reflection project?” —
    for a project with no source value, for a source value without a what-if status, and for
    a what-if status without a source value. Each row shape is answered with its own reason,
    because a menu that simply shortens itself leaves the operator guessing.\"\"\""""),

("tests/test_scenario_diff.py",
 """changes to be merged* (printed p.20-21 of 61), the *Preview Changes to Project
dialog box* reference (printed p.113 of 187) and its FAQ (printed p.25).""",
 """changes to be merged* (printed p.20-21 of 61, “The Preview Changes to Project dialog box
provides a print function that allows you to print a report that lists the differences
between the reflection and the source project.”), the *Preview Changes to Project dialog
box* reference (printed p.113 of 187, “Subject Area: Shows all changes made to the project
by table (activity, codes, documents, issues, etc).”) and its FAQ (printed p.25, “Why is
the Merge Reflection into Source Project disabled?”)."""),

("tests/test_scenario_diff.py",
 """    Help p.20 puts the *Preview Changes to Project* dialog in the same workflow as
    creating a reflection (the printing procedure at corpus 15431-15436 opens it
    through Merge Reflection into Source Project), but a viewer who can see both
    projects must still be able to see what would change.""",
 """    Help p.20 puts the *Preview Changes to Project* dialog in the same workflow as
    creating a reflection — “The Preview Changes to Project dialog box provides a print
    function that allows you to print a report that lists the differences between the
    reflection and the source project.” — the printing procedure at corpus 15431-15436
    opens it through Merge Reflection into Source Project, but a viewer who can see both
    projects must still be able to see what would change."""),

("tests/test_scenario_http_routes.py",
 """Reflection into Source Project*, which opens the dialog (printed p.21-22 of 61 and
p.112-114 of 187). Those are the routes under test here, served by""",
 """Reflection into Source Project*, which opens the dialog (printed p.21-22 of 61, “If there
are any changes to merge, the system responds by displaying the Preview Changes to Project
dialog box.”, and p.112-114 of 187, “Use the Preview Changes to Project dialog box to choose
which changes made to a reflection should be merged into the source project.”). Those are the
routes under test here, served by"""),

("tests/test_scenario_http_routes.py",
 """    \"\"\"p.19-20: Create Reflection copies the schedule; the source lists its reflections.

    The FAQ allows several reflections per source (p.24), so the list names every
    reflection the source still has, and the create answer reports what the copy moved.
    \"\"\"""",
 """    \"\"\"p.19-20: Create Reflection copies the schedule — “In the context menu, click
    Create Reflection.” is step 2 of it — and the source lists its reflections.

    The FAQ allows several reflections per source (p.24, “Can I have multiple reflections
    pointing to the same source project?”), so the list names every reflection the source
    still has, and the create answer reports what the copy moved.
    \"\"\""""),

("tests/test_scenario_service.py",
 """    \"\"\"Help p.20 of 61: the Copy column of the Copy Baselines dialog decides.""",
 """    \"\"\"Help p.20 of 61: “For any baselines you want to copy, mark checkbox(s) in the Copy
    column of the Copy Baselines dialog box and click OK.” — the column decides."""),
]

if True:
    per_file = {}
    for rel, old, new in EDITS:
        per_file.setdefault(rel, []).append((old, new))
    for rel, items in per_file.items():
        path = os.path.join(ROOT, rel)
        text = ck.read_text(path)
        for old, new in items:
            n = text.count(old)
            if n != 1:
                raise SystemExit("ABORT anchor occurs %d times in %s: %r" % (n, rel, old[:70]))
            text = text.replace(old, new)
        open(path, "wb").write(text.replace("\r\n", "\n").encode("utf-8"))
        print("patched", rel, len(items), "edits")

# every curly-quoted span has to be a sentence the sheet actually prints
bad = 0
for rel, old, new in EDITS:
    for q in ck.QUOTE.findall(new):
        occ = corpus.occurrences(q)
        pages = sorted({o[1] for o in occ if o[1]})
        sizes = sorted({o[2] for o in occ if o[2]})
        if not occ:
            bad += 1
            print("NOT-IN-CORPUS:", rel, "|", q[:80])
        elif len(occ) > 1:
            print("MULTI:", rel, "pages", pages, "sizes", sizes, "|", q[:60])
print("inserted spans:", sum(len(ck.QUOTE.findall(n)) for _, _, n in EDITS), "| not in corpus:", bad)

files, rows, skipped = ck.scan(corpus, ROOT, "v3")
import collections
print("after scan: files", len(files), "rows", len(rows), dict(collections.Counter(r["kind"] for r in rows)))
