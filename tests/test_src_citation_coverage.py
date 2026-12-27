"""PUB-001e: a Help line citation written in `src/` has to land where the comment says it lands.

HS-018 judged the register's citations and only the register's. The same numbers live in `src/`, in comments and
docstrings, and nothing judged them: measured on the landed tree by `src-citation-coverage.mjs`, 36 files hold 57
carriers and 127 citations. Two of the 127 were ever noticed, and only because PUB-001c re-read the reports carriers by
hand (`docs/workspace/evidence/line3-pub001c-reports-tab-2026-12-26/witness.md`). The cause is mechanical:
`pages.txt` carries 815 form feeds, Python's `str.splitlines()` counts each as a line break and `grep -n` does not, so
a number taken that way sits two lines early. Three were found the first time this gate ran, and repaired in the same
commit: `pages.txt:16700-16701` names two blank lines under Help's step (the step is :16699),
`ai_action_decision_tools.py`'s `(:584)` and `(:617)` are line numbers of `enterprise_workbench_http.py` wearing the
grammar of a Help cite, and `project_schedule_settings_repository.py` claimed printed p.13 of 79 for lines the book
foots 14 of 79.

Everything this file asserts about refusals is planted, because the tree it ships on is green. The fixture is two
synthetic books whose footers, blank lines and heading lines are known exactly, so each rule is exercised against text
that cannot pass for the wrong reason and cannot fail for a reason nobody tested. The un-verifiable remainder - a
citation with neither a quotation nor a printed page beside it - is ratcheted by identity like HS-018's phrase-only
class: growth, swap and unannounced shrink all refuse, and the legal exit is to anchor the citation and re-pin.

The gate's own coverage was measured, not assumed, and that measurement found two blind spots on the way: a fence
machine that lost phase on an assignment that opens a triple-quoted string (`SQL = <three quotes>`), hiding
`deployment/migrations.py:1687`, and five citations the product ships
as string constants in `p6_expense_cost.py:54-58`. With both closed the scan reports 38 files, 64 carriers, 140
citations, 83 anchored and 57 pinned, with zero broken cites; the counts are floored below so a grammar that quietly
stops matching cannot pass as a clean tree.

Nothing launches a browser and nothing reads a database. The witness is the tree.
"""

import json
import pathlib
import re
import shutil
import subprocess
from collections import Counter

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
TOOL = REPO / "docs/qa/tools/v26-help-parity-audit/src-citation-coverage.mjs"
BASELINE = REPO / "docs/qa/tools/v26-help-parity-audit/src-citation-anchors.json"
SRC = REPO / "src"
HELP_ROOT = REPO / "docs/reference/help"
PASSAGE = "The quick brown fox jumps over the lazy dog while the scheduler runs."
SECOND = "Determines whether the profile will enable users to delete projects within the EPS node."

pytestmark = pytest.mark.skipif(
    shutil.which("node") is None or shutil.which("git") is None,
    reason="node and git are needed to resolve src citations against the corpora",
)


def judge(src, help_root, baseline, json_out=None):
    args = ["node", str(TOOL), f"--src={src}", f"--help-root={help_root}", f"--baseline={baseline}"]
    if json_out is not None:
        args.append(f"--json={json_out}")
    return subprocess.run(args, cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", errors="replace")


def pin(src, help_root, baseline):
    return subprocess.run(
        ["node", str(TOOL), f"--src={src}", f"--help-root={help_root}", f"--pin-baseline={baseline}"],
        cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", errors="replace",
    )


def book(lines):
    return "\n".join(lines) + "\n"


# engineering-v26: filler up to :99, then the passages the fixture cites. Line numbers are three digits because the
# gate's grammar ignores 1- and 2-digit numbers - `dict[1:23198]` must not read as a Help anchor.
ENGINEERING = [f"filler {i}" for i in range(1, 100)] + [
    "Alpha heading",        # 100
    PASSAGE,                # 101 - the quoted passage, inside the block footed 5 of 9
    "",                     # 102
    "",                     # 103
    "Page 5 of 9",          # 104
    "Second procedure",     # 105
    SECOND,                 # 106 - inside the block footed 6 of 9
    "Page 6 of 9",          # 107
]
USER_GUIDE = [f"filler {i}" for i in range(1, 100)] + [
    "Alpha heading",
    "A user-guide sentence that the fixture never cites.",
    "",
    "",
    "Page 3 of 9",          # :101 sits in a block this book foots 3 of 9, not 5 of 9
    "Second procedure",
    SECOND,
    "Page 4 of 9",
]

CARRIER = f'''"""One docstring that cites Help twice, in the two orders a carrier writes it.

Help's first procedure reads "{PASSAGE}"
(pages.txt:101) on printed p.5 of 9, and the second one adds
"{SECOND}" (:106)
"""
'''

PLAIN = '''# The Defaults tab is where the field lives (pages.txt:105), which is why the default is read there.
'''

# The shape `src/construction_pm/p6_expense_cost.py:54-58` really uses: a citation handed to the product as data.
# The path inside the string must not read as a quotation (NOT_HELP rejects it) and must still read as a cite.
CONSTS = '''"""A module whose Help line numbers ship as constants."""

HELP_FIELD_LIST_CITATION = "docs/reference/help/engineering-v26/pages.txt:105"
HELP_HEADING_CITATION = "docs/reference/help/engineering-v26/pages.txt:100"
'''


def fixture(tmp_path, consts=False):
    root = tmp_path / "help"
    for name, lines in (("engineering-v26", ENGINEERING), ("user-guide-v26", USER_GUIDE)):
        d = root / name
        d.mkdir(parents=True)
        (d / "pages.txt").write_text(book(lines), encoding="utf-8")
    src = tmp_path / "src"
    (src / "pkg").mkdir(parents=True)
    (src / "pkg" / "mod.py").write_text(CARRIER, encoding="utf-8")
    (src / "pkg" / "plain.py").write_text(PLAIN, encoding="utf-8")
    if consts:
        (src / "pkg" / "const.py").write_text(CONSTS, encoding="utf-8")
    anchors = tmp_path / "anchors.json"
    pinned = pin(src, root, anchors)
    assert pinned.returncode == 0, pinned.stdout + pinned.stderr
    want = "pinned 3 unanchored cites" if consts else "pinned 1 unanchored cites"
    assert want in pinned.stdout, pinned.stdout
    return src, root, anchors


def mutate(src, rel, old, new):
    path = src / rel
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1, f"fixture anchor {old[:40]!r} found {text.count(old)} times"
    path.write_text(text.replace(old, new), encoding="utf-8")


def test_the_landed_src_tree_is_green_and_the_gate_actually_judged(tmp_path):
    """Zero findings means nothing unless the scan found the citations - so both halves are asserted."""
    report = judge_real(tmp_path / "real.json")
    assert report.returncode == 0, report.stdout + report.stderr
    assert "broken cites 0" in report.stdout, report.stdout
    assert "GREEN: every anchored src citation resolves" in report.stdout, report.stdout
    payload = json.loads((tmp_path / "real.json").read_text(encoding="utf-8"))
    assert payload["carriers"] >= 60, payload
    assert payload["cites"] >= 135, payload
    assert payload["anchored"] >= 80, "a grammar that stopped matching quotes would still report no findings"
    assert payload["unanchored"] >= 50, payload
    assert payload["findings"] == [], payload
    ratchet = payload["ratchet"]
    assert ratchet["pinned"] == ratchet["today"], ratchet
    assert ratchet["grown"] == [] and ratchet["shrunk"] == [], "the shipped baseline is today's class, not a stale one"


def test_every_citing_line_of_src_sits_inside_a_judged_carrier(tmp_path):
    """The scan's own coverage, asserted rather than assumed.

    The tool reads docstrings, `#` runs and citation constants, not code generally, so a citation written after
    code on the same line (`return x  # pages.txt:999`) would be invisible to it. This invariant has already bitten
    twice on the landed tree: `deployment/migrations.py:1687` hid behind an assignment that opened a triple-quoted
    string (`SQL = <three quotes>`) the fence machine read as code, and `p6_expense_cost.py:54-58` holds five
    citations the product ships as string constants. Both
    are covered now; the constant class is measured below rather than trusted, and the two fixture legs name what
    a drifted constant would refuse on. This test is what turns the measurement into a rule instead of a sentence.
    """
    report = judge_real(tmp_path / "blocks.json")
    assert report.returncode == 0, report.stdout + report.stderr
    payload = json.loads((tmp_path / "blocks.json").read_text(encoding="utf-8"))
    spans = [(b["file"], b["start"], b["end"]) for b in payload["judged_blocks"]]
    tracked = subprocess.run(
        ["git", "ls-files", "src"], cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", errors="replace"
    ).stdout.split()
    seen = 0
    for rel in tracked:
        if not rel.endswith((".py", ".ts", ".tsx", ".mjs", ".sql", ".md")):
            continue
        text = (REPO / rel).read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n").split("\n")
        inside = rel[len("src/") :]
        for number, line in enumerate(text, start=1):
            if "pages.txt:" not in line.lower():
                continue
            seen += 1
            assert any(f == inside and start <= number <= end for f, start, end in spans), (
                f"{rel}:{number} cites pages.txt from a line the gate never reads"
            )
    assert seen >= 80, (
        f"only {seen} citing lines found (85 measured 2026-12-27) - the tree is not what this test was written"
    )
    quoted = re.compile(r"""["'`][^"'`]*pages\.txt:[^"'`]*["'`]""")
    constants = []
    for block in payload["judged_blocks"]:
        if block["start"] != block["end"]:
            continue
        line = (
            (REPO / "src" / block["file"])
            .read_text(encoding="utf-8", errors="replace")
            .replace("\r\n", "\n")
            .split("\n")[block["start"] - 1]
        )
        if "=" in line and quoted.search(line):
            constants.append(f'{block["file"]}:{block["start"]}')
    assert len(constants) >= 5, f"the citation-constant class judged only {constants}"



def judge_real(out_path):
    return subprocess.run(
        ["node", str(TOOL), f"--src={SRC}", f"--help-root={HELP_ROOT}", f"--baseline={BASELINE}", f"--json={out_path}"],
        cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", errors="replace",
    )


def test_the_pinned_baseline_describes_citations_that_are_still_in_the_tree(tmp_path):
    """A baseline whose ids no longer exist is a ratchet against nothing.

    Each id is `file:book:cited-line` - the citation, not the carrier's address - so the check walks every judged
    carrier of that file and asks whether one of them still names the number. A bare `:N` substring search over the
    whole file would pass on a number that survives only in unrelated prose, and pinning the carrier's line number
    made the class churn on an unrelated edit above it, which is what this gate measured the day it landed.
    """
    payload = json.loads(BASELINE.read_text(encoding="utf-8"))
    assert payload.get("captured_at"), "the baseline must say when it was read"
    assert payload["source"] == "src/"
    ids = payload["unanchored"]
    assert len(ids) >= 40, f"a baseline of {len(ids)} ids ratchets nothing"
    assert ids == sorted(ids), "the baseline is stored in id order, so a diff shows only real moves"
    repeats = {key: seen for key, seen in Counter(ids).items() if seen > 1}
    assert repeats, (
        "ids name citations, not addresses, so a repeated citation legitimately pins more than once - "
        "measured on the landed tree: global_change_api.py names engineering :3030 three times"
    )
    report = judge_real(tmp_path / "integrity.json")
    assert report.returncode == 0, report.stdout + report.stderr
    blocks = {}
    for block in json.loads((tmp_path / "integrity.json").read_text(encoding="utf-8"))["judged_blocks"]:
        blocks.setdefault(block["file"], []).append(block)
    cache = {}
    for spec in ids:
        rel, book_key, start = spec.split(":")
        assert book_key in {"engineering", "user-guide", "administration", "reporting-guide", "visualizer", "licensing"}
        path = SRC / rel
        assert path.exists(), f"{spec} pins a file that is not in the tree"
        if rel not in cache:
            cache[rel] = (
                path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n").split("\n")
            )
        lines = cache[rel]
        holder = [
            b
            for b in blocks.get(rel, [])
            if re.search(rf"(?<![\d]){re.escape(start)}(?!\d)", "\n".join(lines[b["start"] - 1 : b["end"]]))
        ]
        assert holder, f"{spec} pins a line number no judged carrier in {rel} still names"


def test_a_citation_that_lands_only_on_blank_lines_refuses(tmp_path):
    src, root, anchors = fixture(tmp_path)
    mutate(src, "pkg/mod.py", "(pages.txt:101)", "(pages.txt:102-103)")
    proc = judge(src, root, anchors)
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert "cite-lands-on-a-blank-line" in proc.stdout, proc.stdout
    assert "the nearest text is :101" in proc.stdout, "the finding has to name where the text actually is"


def test_a_citation_past_the_end_of_the_book_refuses(tmp_path):
    src, root, anchors = fixture(tmp_path)
    mutate(src, "pkg/mod.py", "(pages.txt:101)", "(pages.txt:401)")
    proc = judge(src, root, anchors)
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert "cite-out-of-range" in proc.stdout, proc.stdout
    assert "which has 107 lines" in proc.stdout, proc.stdout


def test_a_citation_written_as_a_constant_is_judged(tmp_path):
    """The gate reads citations shipped as data, not only the ones written as prose.

    `src/construction_pm/p6_expense_cost.py:54-58` holds five of these, and the product prints them, so a range
    that drifted there would be repeated by every reader of the published evidence. A comment-only scan was blind
    to them until the carrier classes were measured against the tree, which is what
    `test_every_citing_line_of_src_sits_inside_a_judged_carrier` now pins.
    """
    src, root, anchors = fixture(tmp_path, consts=True)
    mutate(src, "pkg/const.py", "pages.txt:105", "pages.txt:102-103")
    proc = judge(src, root, anchors)
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert "cite-lands-on-a-blank-line pkg/const.py:3 [engineering-v26 102-103]" in proc.stdout, proc.stdout


def test_a_constant_past_the_end_of_the_book_refuses(tmp_path):
    src, root, anchors = fixture(tmp_path, consts=True)
    mutate(src, "pkg/const.py", "pages.txt:100", "pages.txt:401")
    proc = judge(src, root, anchors)
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert "cite-out-of-range pkg/const.py:4 [engineering-v26 401-401]" in proc.stdout, proc.stdout


def test_a_reversed_range_refuses(tmp_path):
    src, root, anchors = fixture(tmp_path)
    mutate(src, "pkg/mod.py", "(pages.txt:101)", "(pages.txt:103-101)")
    proc = judge(src, root, anchors)
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert "cite-reversed" in proc.stdout, proc.stdout


def test_a_printed_page_the_footer_disagrees_with_refuses(tmp_path):
    src, root, anchors = fixture(tmp_path)
    mutate(src, "pkg/mod.py", "printed p.5 of 9", "printed p.7 of 9")
    proc = judge(src, root, anchors)
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert "cite-page-claim-wrong" in proc.stdout, proc.stdout
    assert 'block footed "5 of 9"' in proc.stdout, proc.stdout


def test_a_page_claim_true_only_in_another_book_names_that_book(tmp_path):
    """The fix here is to qualify the citation, not to move the number - so the finding has to say which book."""
    src, root, anchors = fixture(tmp_path)
    mutate(src, "pkg/mod.py", "printed p.5 of 9", "printed p.3 of 9")
    proc = judge(src, root, anchors)
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert "cite-corpus-unqualified" in proc.stdout, proc.stdout
    assert "true only in user-guide-v26" in proc.stdout, proc.stdout


def test_a_quoted_sentence_that_is_not_in_the_cited_lines_refuses(tmp_path):
    src, root, anchors = fixture(tmp_path)
    mutate(src, "pkg/mod.py", "the lazy dog", "the lazy cat")
    proc = judge(src, root, anchors)
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert "cite-quote-absent" in proc.stdout, proc.stdout
    assert "cite-quote-absent pkg/mod.py:1" in proc.stdout, "the finding has to name the carrier it judged"
    assert "is not in engineering-v26 :101-101" in proc.stdout, "and the range it judged the quote against"


def test_the_unanchored_class_refuses_growth(tmp_path):
    src, root, anchors = fixture(tmp_path)
    (src / "pkg" / "extra.py").write_text(
        "# A new module that cites the field list (pages.txt:105) and says nothing verifiable about it.\n",
        encoding="utf-8",
    )
    proc = judge(src, root, anchors)
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert "unanchored-new pkg/extra.py:engineering:105" in proc.stdout, proc.stdout


def test_the_unanchored_class_refuses_a_shrink_that_nobody_pinned(tmp_path):
    """Anchoring a citation is the way down, and it still refuses until the baseline is re-pinned."""
    src, root, anchors = fixture(tmp_path)
    mutate(src, "pkg/plain.py", "(pages.txt:105)", "(pages.txt:105) on printed p.6 of 9")
    proc = judge(src, root, anchors)
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert "unanchored-gone pkg/plain.py:engineering:105" in proc.stdout, proc.stdout
    again = pin(src, root, anchors)
    assert again.returncode == 0, again.stdout + again.stderr
    assert "pinned 0 unanchored cites" in again.stdout, again.stdout
    assert judge(src, root, anchors).returncode == 0, "re-pinned, the tree the change made is legal"


def test_an_unrelated_edit_above_a_carrier_does_not_churn_the_class(tmp_path):
    """The pinned identity is the citation, so a line inserted above it is not a growth plus a shrink.

    Measured on the day this gate landed: another line's commit added a line to
    `src/construction_pm/deployment/production_runtime.py` above its carrier, and the class reported one new id and
    one gone id for a citation nobody changed. An address in the id would have forced a re-pin on every such edit,
    which is how a ratchet gets walked past.
    """
    src, root, anchors = fixture(tmp_path)
    path = src / "pkg" / "plain.py"
    path.write_text("# An unrelated comment that nothing about the citation depends on.\n" + path.read_text(encoding="utf-8"), encoding="utf-8")
    proc = judge(src, root, anchors)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_a_repeated_citation_is_counted_and_not_collapsed(tmp_path):
    """An id names a citation, so two carriers that repeat one citation pin twice and one less is a shrink.

    Three files in `src/` legitimately name the same Help line from two carriers
    (`global_change_api.py`, `http/project_lifecycle_routes.py`, `p6_earned_value_read_model.py`); a set-based
    ratchet would have counted them as one and stayed silent when the second disappeared.
    """
    src, root, anchors = fixture(tmp_path)
    two = (
        '"""Two constants that cite the same Help line."""\n\n'
        'FIELD_LIST_A = "docs/reference/help/engineering-v26/pages.txt:106"\n'
        'FIELD_LIST_B = "docs/reference/help/engineering-v26/pages.txt:106"\n'
    )
    (src / "pkg" / "dup.py").write_text(two, encoding="utf-8")
    proc = judge(src, root, anchors)
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert proc.stdout.count("unanchored-new pkg/dup.py:engineering:106") == 2, proc.stdout
    again = pin(src, root, anchors)
    assert again.returncode == 0, again.stdout + again.stderr
    assert "pinned 3 unanchored cites" in again.stdout, again.stdout
    assert judge(src, root, anchors).returncode == 0, "the repeated citation is pinned, both of them"
    (src / "pkg" / "dup.py").write_text(two.replace('FIELD_LIST_B = "docs/reference/help/engineering-v26/pages.txt:106"\n', ""), encoding="utf-8")
    third = judge(src, root, anchors)
    assert third.returncode == 1, third.stdout + third.stderr
    assert "unanchored-gone pkg/dup.py:engineering:106" in third.stdout, third.stdout


def test_a_missing_corpus_is_bad_input_not_a_finding(tmp_path):
    src, root, anchors = fixture(tmp_path)
    proc = judge(src, tmp_path / "no-such-help", anchors)
    assert proc.returncode == 2, proc.stdout + proc.stderr
    assert "no help root" in proc.stderr + proc.stdout, proc.stdout + proc.stderr


def test_the_fixture_carrier_the_mutations_break_is_itself_green(tmp_path):
    """Negative control: every refusal above depends on the clean carrier passing for the right reason."""
    src, root, anchors = fixture(tmp_path)
    proc = judge(src, root, anchors, json_out=tmp_path / "v.json")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    payload = json.loads((tmp_path / "v.json").read_text(encoding="utf-8"))
    assert payload["cites"] == 3, payload
    assert payload["anchored"] == 2, "the two citations with a quote or a page beside them"
    assert payload["unanchored"] == 1, payload
    assert payload["findings"] == [], payload
