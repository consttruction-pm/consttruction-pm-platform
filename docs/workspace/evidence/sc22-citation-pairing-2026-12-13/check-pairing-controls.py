"""SC-22 controls: prove the per-cite checker can still condemn, and that the classes mean what they say.

A pass rate of "0 DISAGREE over 471 cites" is worth nothing unless the same mechanism lights up on a citation that
*is* wrong. These cases are synthetic for that reason: each plants a sentence at a known line of a known booklet,
writes a cite that either matches or contradicts it, and asserts the single class the checker must answer with.
Every case runs under both shipped rules, `v3` and `v4`, and states its expectation for each; where the two differ
the case is exactly the shape v4 was added for. If the pairing, the anchor rule, the booklet hint, the shared-quote
demotion, or one of the five v4 window guards is weakened to make the real tree quiet, one of these rows goes red.

Run:  py check-pairing-controls.py [path-to-enumerate-cites3.py]

Exit 0 with every case listed means the checker's verdicts are earned, not swallowed.
"""
import importlib.util
import os
import sys

# Redirected stdout on Windows is the console codepage with CRLF translation; the committed artifact
# is UTF-8 with LF, so pin both here rather than normalising the file after every run.
sys.stdout.reconfigure(encoding="utf-8", errors="replace", newline="\n")

HERE = os.path.dirname(os.path.abspath(__file__))
CHECKER = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "enumerate-cites3.py")
FIXTURE = os.path.join(os.environ.get("LOCALAPPDATA", HERE), "cubi-gates", "sc22-build", "controls-tree")

SPEC = importlib.util.spec_from_file_location("cites3", CHECKER)
if not SPEC:
    raise SystemExit("ABORT cannot load the checker at %s" % CHECKER)
C3 = importlib.util.module_from_spec(SPEC)
sys.argv = [CHECKER]
SPEC.loader.exec_module(C3)

# Sentences planted in the fixture corpus. Booklet A is 61 pages, booklet B is 187; each block ends with the
# footer the printed sheet carries, because that footer is the only thing the checker is allowed to trust.
BLOCKS = [
    ("Page 19 of 61", [
        "A reflection is a copy of a project that you can edit without affecting the source project.",
        "In the Project Type column, choose Reflection.",
    ]),
    ("Page 20 of 61", [
        "Mark checkbox(s) in the Copy column of the Copy Baselines dialog box.",
        "In the Group Changes By, choose how you would like group the changes.",
    ]),
    ("Page 21 of 61", [
        "You will also need superuser access to the source project associated with the reflection.",
        "Changes you make to the following fields in a reflection project will result in new entries.",
    ]),
    ("Page 22 of 61", [
        "Create a copy of the source project as a baseline if you would like to create a baseline.",
        "By default, if there are any activities with changes, all activities are selected.",
    ]),
    ("Page 23 of 61", [
        "We suggest opening and scheduling the source project after merging changes into it.",
    ]),
    ("Page 25 of 61", [
        "You do not have super user privileges to both the source project and the reflection project.",
        "Q. What happens when there are duplicate records for resources? A. The resources will not be updated.",
    ]),
    ("Page 112 of 187", [
        "Preview Changes to Project dialog box. Use this dialog box to review the differences.",
    ]),
    ("Page 113 of 187", [
        "If any changes have been made to a project or WBS, these will also be displayed.",
        "You will have to manually delete them from the source project before you continue.",
        "Display: Reflection Differences: Displays a menu that permits you to copy rows.",
        "Since all check boxes are selected by default, you can clear the ones you do not need.",
        "The Duplicate Record status is shared by a phrase that also sits in the small booklet.",
    ]),
    ("Page 4 of 61", [
        "The Duplicate Record status is shared by a phrase that also sits in the small booklet.",
    ]),
]


def build_corpus(path):
    """Write pages.txt and return {sentence: (line, printed page, booklet size)} for the planted sentences.

    Each block is padded to the next hundred lines so the planted line numbers are four digits. The checker reads a
    corpus-line anchor only as 4-5 digits — deliberately, so a page number in prose cannot pose as a line — and a
    fixture with 2-digit lines would quietly test nothing.
    """
    lines, where, n = [], {}, 0
    for footer, sentences in BLOCKS:
        while (n + 1) % 1000:
            n += 1
            lines.append("    filler row %d of the fixture sheet" % n)
        pg, size = (int(x) for x in footer.split()[1:4:2])
        for s in sentences:
            n += 1
            lines.append("    " + s)
            where[s] = (n, pg, size)
        n += 1
        lines.append("    " + footer)
        n += 2
        lines += ["", ""]
    C3.os.makedirs(C3.os.path.dirname(path), exist_ok=True)
    open(path, "w", encoding="utf-8", newline="\n").write("\n".join(lines) + "\n")
    return where


def write(rel, text):
    p = os.path.join(FIXTURE, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "w", encoding="utf-8", newline="\n").write(text)
    return rel


def cases(W):
    """(name, rel, source text, expected class, why[, expected class under v4]) — `why` prints on failure.

    The fifth element is the verdict under `v3`, the shipped rule; a sixth overrides it for `v4`. A case without a
    sixth element demands the *same* class from both rules, which is what makes each refusal shape below a guard
    against v4 widening further: an adoption that was only ever tested on the real tree is a rule waiting to leak.
    """
    def ln(s):
        return W[s][0]

    S19A, S20A, S20B = BLOCKS[0][1][0], BLOCKS[1][1][0], BLOCKS[1][1][1]
    S23A = BLOCKS[4][1][0]
    S25A, S21A = BLOCKS[5][1][0], BLOCKS[2][0]
    S112, S113 = BLOCKS[6][1][0], BLOCKS[7][1]
    SHARED = BLOCKS[8][1][0]
    return [
        ("quote-on-line-agrees", "src/construction_pm/scenario_ctl_a.py",
         '# Help says "%s" (p.19).\ndef f():\n    return 1\n' % S19A, "AGREE",
         "the cite and its own sentence agree; a per-cite rule must still see the obvious case"),
        ("quote-on-line-disagrees", "src/construction_pm/scenario_ctl_b.py",
         '# Help says "%s" (p.20).\ndef f():\n    return 1\n' % S19A, "DISAGREE",
         "NEGATIVE CONTROL: the sentence is printed on p.19; the checker must condemn this, not hush it"),
        ("anchor-right-line", "src/construction_pm/scenario_ctl_c.py",
         '# The entry opens before this text (p.113 of 187, corpus %d).\ndef f():\n    return 1\n' % ln(S113[0]),
         "ANCHOR-AGREE", "a line-number claim is decided by the sheet's own footer, not by prose"),
        ("anchor-wrong-line", "src/construction_pm/scenario_ctl_d.py",
         '# The entry opens here (p.112 of 187, corpus %d).\ndef f():\n    return 1\n' % ln(S113[0]),
         "ANCHOR-DISAGREE",
         "NEGATIVE CONTROL: 33-line anchors that name a line under another footer must light up"),
        ("anchor-out-of-range", "src/construction_pm/scenario_ctl_e.py",
         '# Named line beyond the sheet (p.113 of 187, corpus 999999).\ndef f():\n    return 1\n', "ANCHOR-OUTSIDE",
         "an anchor the corpus does not have is reported, never passed"),
        ("quote-wrapped-across-lines", "tests/scenario_ctl_f.py",
         'def t():\n    # "You do not have super user privileges to both the source project and the\n'
         '    # reflection" (p.25)\n    assert True\n', "AGREE",
         "the test_scenario_merge.py:1279 shape: one sentence, two comment lines"),
        ("group-shares-one-quote", "src/construction_pm/scenario_ctl_g.py",
         '# * **Bullet** (p.22, p.23). The advice is "%s" and the copy is a baseline.\ndef f():\n    return 1\n' % S23A,
         "GROUP", "SC-21's four hand-cleared sites: the supported cite stays AGREE, the rest are named, not judged"),
        ("group-without-a-witness", "src/construction_pm/scenario_ctl_h.py",
         '# * **Bullet** (p.30, p.31). Nothing here is quoted, so no cite on this line has a witness.\n'
         'def f():\n    return 1\n', "NO-QUOTE",
         "a group with no supporting sentence yields no verdict rather than a free pass"),
        ("all-members-wrong", "src/construction_pm/scenario_ctl_i.py",
         '# Help says "%s" (p.30, p.31).\ndef f():\n    return 1\n' % S23A, "DISAGREE",
         "NEGATIVE CONTROL: the shared-quote demotion must never launder a cite that nothing supports"),
        ("no-quote-nearby", "src/construction_pm/scenario_ctl_j.py",
         '# The dialog refuses when the project is busy (p.21).\ndef f():\n    return 1\n', "NO-QUOTE",
         "a page mention with no Help sentence is not a disagreement"),
        ("quote-not-in-corpus", "src/construction_pm/scenario_ctl_k.py",
         '# The product string is "%s" (p.21).\ndef f():\n    return 1\n' % ("this sentence is invented for the fixture"),
         "NOT-IN-CORPUS", "a quotation the sheet never printed is reported as unquotable, never as agreement"),
        ("phrase-in-two-booklets", "apps/web/src/scenario_ctl_l.ts",
         '// "%s" (p.7).\nexport const x = 1;\n' % SHARED, "AMBIGUOUS",
         "NEGATIVE CONTROL: the phrase is printed in two booklets and the cite matches neither, so the row is "
         "undecided rather than passed"),
        ("hint-scopes-to-other-doc", "apps/web/src/scenario_ctl_m.ts",
         '// "%s" (p.113 of 61).\nexport const x = 1;\n' % S113[2], "OTHER-DOC",
         "the cite claims booklet 61 while quoting 187 text; the hint must be honoured, not ignored"),
        ("hint-is-local-not-neighbour", "src/construction_pm/scenario_ctl_n.py",
         '# the merged advice is quoted below, and the sheet also prints Page 23 of 187 elsewhere.\n#\n'
         '# * **Bullet** (p.23). "%s" is the line.\ndef f():\n    return 1\n' % S23A, "AGREE",
         "NEGATIVE CONTROL for the v2 window hint: the sentence is booklet-61 text, so a neighbour's 187 footer, "
         "if inherited, turns this into OTHER-DOC"),
        ("md-code-span-is-a-mention", "docs/audit/fix-log-scenario.md",
         "# log\n\n| gate | counts in `scenario_ctl_n.py`: `p.23` - 2, `p.22` - 2 |\n", "SKIPPED",
         "a backticked string is a mention of a cite, not a citation; 22 such mentions exist in the real log"),
        ("md-parenthetical-anchor", "docs/audit/fix-log-scenario.md",
         "# log\n\nThe step sits on p.20 (%d-%d).\n" % (ln(S20A), ln(S20A)), "ANCHOR-AGREE",
         "the audit log's own notation: a bare parenthesised corpus line, verified against its footer"),
        ("wrapped-quote-deep-in-file", "tests/scenario_ctl_r.py",
         "\n".join("# filler comment line %d of a file the size of the real ones" % i for i in range(1, 301))
         + '\n# "You do not have super user privileges to both the source project and the\n'
         '    # reflection" (p.25).\nassert True\n',
         "AGREE",
         "the position map is indexed by joined characters, so an extra column per line is invisible in a five-line "
         "fixture and fatal three hundred lines down — which is how it hid the p.25 sentence in the real tree"),
        ("line-set-anchor-in-code", "src/construction_pm/scenario_ctl_o.py",
         '# the check boxes themselves are p.20 (%d, %d).\ndef f():\n    return 1\n' % (ln(S20A), ln(S20B)),
         "ANCHOR-AGREE", "the same notation written in a comment: a comma-separated set claims every line in it"),
        ("bare-pair-outside-the-sheet", "src/construction_pm/scenario_ctl_p.py",
         '# the note says p.22 (99999, 99998) for "%s".\ndef f():\n    return 1\n' % S23A,
         "DISAGREE",
         "NEGATIVE CONTROL for the resolution guard: outside the log a parenthesised number counts as an anchor only "
         "when the corpus has that line, so this falls through to its quote and is condemned, not reported as a line "
         "the sheet lacks"),
        ("anchor-precedes-cite", "src/construction_pm/scenario_ctl_q.py",
         '# the footer block is at %d and the cite that follows it says p.20 for "%s".\ndef f():\n    return 1\n'
         % (ln(S23A), S23A), "DISAGREE",
         "NEGATIVE CONTROL: an anchor testifies for the cite written before it, never for one written after it; "
         "inheriting a neighbour's line number turned this sentence's own p.23 into a false ANCHOR-DISAGREE"),
        ("distant-owner-must-not-launder", "src/construction_pm/scenario_ctl_s.py",
         '# the advice is "%s" and it is printed p.23.\n' % S23A
         + "\n".join("# filler note %d" % i for i in range(1, 9)) + "\n"
         + '# the old note quoted "%s" and called it p.30.\ndef f():\n    return 1\n' % S23A,
         "DISAGREE",
         "NEGATIVE CONTROL: a sentence excuses only the cites that reached for *that quotation*. Grouping by the "
         "text instead lets one correct paragraph excuse a wrong page three hundred lines away, which is how a "
         "1,300-line log launders itself"),
        # ---- the v4 window: one line below the cite, forward only, five guards --------------------------------
        # Each adoption case names the real row it stands for; each refusal case names the verified row that goes
        # red if the guard is dropped. Both are measured in probe-anchor-gap.py and traced in probe-row-trace.py.
        ("adjacent-line-adopts", "src/construction_pm/scenario_ctl_t.py",
         '# the copy rule is cited p.23 and the note continues\n# below at %d.\n' % ln(S23A)
         + 'def f():\n    return 1\n',
         "NO-QUOTE", "the fix-log:856 shape: the sentence runs past the wrap and its `at line N` sits on the next "
         "line; v3 sees no anchor, v4 must read the window and testify with the line number", "ANCHOR-AGREE"),
        ("anchor-never-read-backwards", "src/construction_pm/scenario_ctl_u.py",
         '# the footer block is at %d\n# and the copy rule is cited p.23 in the note.\n' % ln(S23A)
         + 'def f():\n    return 1\n',
         "NO-QUOTE",
         "NEGATIVE CONTROL for the leading-anchor experiment: an anchor belongs to the cite written before it. "
         "Reading the previous line made fix-log:968 and scenario-merge-dialog.ts:384 red on true rows"),
        ("sentence-break-refuses", "src/construction_pm/scenario_ctl_v.py",
         '# the copy rule is cited p.23. A new sentence then opens\n# at %d for its own claim.\n' % ln(S23A)
         + 'def f():\n    return 1\n',
         "NO-QUOTE",
         "NEGATIVE CONTROL: the full stop ends the cite's sentence, so the next line's line number testifies for "
         "what follows it, not for p.23. Dropping this guard gave fix-log:452-453's p.24 a false ANCHOR-AGREE"),
        ("copula-predicate-refuses", "src/construction_pm/scenario_ctl_w.py",
         '# the copy rule is cited p.23 and the note continues\n# at %d is genuinely p.30 here.\n' % ln(S23A)
         + 'def f():\n    return 1\n',
         "NO-QUOTE",
         "NEGATIVE CONTROL: `at 15468 is genuinely p.21` makes the line number the predicate of the *later* cite. "
         "Without the copula guard fix-log:453 turned GROUP into a green ANCHOR-AGREE"),
        ("comma-list-adopts", "src/construction_pm/scenario_ctl_x.py",
         '# the copy rule is cited p.23 and the note continues\n# at %d, p.22, p.19 in the same breath.\n' % ln(S23A)
         + 'def f():\n    return 1\n',
         "NO-QUOTE", "the fix-log:1307 shape: a comma list with no verb is one claim, so the anchor testifies for "
         "the cite before it. The copula guard must not be widened into a ban on every following cite", "ANCHOR-AGREE"),
        ("footer-gap-refuses", "src/construction_pm/scenario_ctl_y.py",
         '# the copy rule is cited p.23 and the note continues\n# Page 19 of 61 at %d.\n' % ln(S23A)
         + 'def f():\n    return 1\n',
         "NO-QUOTE",
         "NEGATIVE CONTROL: a sheet footer between the cite and the anchor names another page, so the line number "
         "cannot be read as this cite's witness. fix-log:1008's p.25 is the row this guard protects"),
        ("adjacent-pair-unresolved", "src/construction_pm/scenario_ctl_z.py",
         '# the copy rule is cited p.23 and the note continues\n# labelled (%d) below.\n' % 99999
         + 'def f():\n    return 1\n',
         "NO-QUOTE",
         "NEGATIVE CONTROL: outside the audit log a bare parenthesised number is a line claim only when the corpus "
         "has that line, so the resolution guard has to survive the move into the wider window"),
        ("keyword-cut-adopts", "docs/audit/fix-log-scenario.md",
         "Log cites p.23 and the corpus\nline %d holds the sentence.\n" % ln(S23A),
         "NO-QUOTE", "the scenario_diff.py:1323 shape (`corpus\\n33852-33854`): a keyword anchor split across the "
         "break is still one anchor, which is why the join is not simply refused", "ANCHOR-AGREE"),
        ("split-paren-refuses", "docs/audit/fix-log-scenario.md",
         "Log cites p.23 as a bare parenthesised pair opens (%d\n, %d) at the wrap.\n" % (ln(S23A), ln(S20A)),
         "NO-QUOTE",
         "NEGATIVE CONTROL: only the keyword forms are trusted across a break. A number and a closing paren that "
         "meet on opposite sides of a line boundary is a formatting accident, not a witness. The pair is split at "
         "its comma because a neighbour that opens with digits and a close paren is refused one guard earlier, as "
         "a numbered list item, and that row would leave this guard untested"),
        ("bullet-boundary-refuses", "docs/audit/fix-log-scenario.md",
         "The prose cites p.23 and the paragraph ends\n* at %d\n" % ln(S23A),
         "NO-QUOTE",
         "NEGATIVE CONTROL: the next line is a list item, i.e. a new claim, not a continuation of the sentence — "
         "fix-log:1082 and :459 lose a true red if the window crosses a bullet"),
    ]


# Cases whose judged cite is not the first cite written in their own text. `distant-owner-must-not-launder` opens
# with the correct paragraph on purpose, and the row under test is the wrong page several lines below it.
TARGET_CITE = {"distant-owner-must-not-launder": 30}


def check_rule(corpus, rule, plan, spans):
    """Run every case against one rule and return the failures.

    A case is judged on *its own row*: the cite it planted, found by file and line, not on whether the expected
    class appears somewhere in the file. The distinction is what the mutation half of this suite depends on. When
    the assertion was file-wide, three mutants of the v4 window — structural, cut-keyword, copula — passed clean,
    because each fixture already held another cite whose verdict happened to be the same NO-QUOTE.
    """
    files, rows, skipped = C3.scan(corpus, FIXTURE, rule)
    per_file = {}
    for r in rows:
        per_file.setdefault(r["rel"], []).append(r)
    print("=== rule %s | fixture files %d | cite rows %d | code-span mentions skipped %d ===" % (
        rule, len(files), len(rows), skipped))
    fails = []
    for entry in plan:
        name, rel, text, want, why = entry[:5]
        want = entry[5] if len(entry) > 5 and rule == "v4" else want
        if want == "SKIPPED":
            got = "SKIPPED" if skipped >= 2 else "NOT-SKIPPED:%d" % skipped
        else:
            lo, hi = spans[rel][name]
            mine = [r for r in per_file.get(rel, []) if lo <= r["line"] <= hi]
            target = next((r for r in mine if r["cited"] == TARGET_CITE.get(name)), None) or (mine[0] if mine else None)
            got = target["kind"] if target else ("NO-ROWS" if not mine else "NO-TARGET-ROW")
            if target and got != want:
                got = "%s@%s:%d" % (got, rel.split("/")[-1], target["line"])
        mark = "PASS" if got == want else "FAIL"
        print("%-4s %-30s want %-15s got %s" % (mark, name, want, got))
        if mark == "FAIL":
            fails.append((name, want, got, why, rel))
    return fails


def main():
    if not os.path.isfile(CHECKER):
        raise SystemExit("ABORT no checker at %s — the controls would test nothing" % CHECKER)
    os.makedirs(FIXTURE, exist_ok=True)
    W = build_corpus(os.path.join(FIXTURE, "docs", "reference", "help", "engineering-v26", "pages.txt"))
    plan = cases(W)
    # One file per case, except the markdown cases, which must share the one file the scanner reads (scan() takes
    # only `fix-log-scenario.md` out of docs/audit). The block map records where each case's text lands, so a row
    # can be attributed to the case that planted it.
    blocks = {}
    for e in plan:
        blocks.setdefault(e[1], []).append((e[0], e[2]))
    spans = {}
    for rel, items in blocks.items():
        spans[rel] = {}
        written = 0
        for name, text in items:
            spans[rel][name] = (written + 1, written + text.count("\n"))
            written += text.count("\n") + 1
        write(rel, "".join(t + "\n" for _, t in items))
    for i in range(20):
        write("tests/scenario_filler_%02d.py" % i, "# inert filler so the scan does not measure a vacuous surface\n")
    corpus = C3.Corpus(os.path.join(FIXTURE, "docs", "reference", "help", "engineering-v26", "pages.txt"))
    print("corpus lines %d | planted sentences %d | cases %d" % (len(corpus.lines), len(W), len(plan)))
    failing = {}
    for rule in ("v3", "v4"):
        fails = check_rule(corpus, rule, plan, spans)
        print()
        for name, want, got, why, rel in fails:
            print("FAILED [%s] %s: wanted %s, got %s — %s (%s)" % (rule, name, want, got, why, rel))
        failing[rule] = fails
        print()
        print("rule %s: cases %d | passed %d | failed %d\n" % (rule, len(plan), len(plan) - len(fails), len(fails)))
    return 1 if any(failing.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
