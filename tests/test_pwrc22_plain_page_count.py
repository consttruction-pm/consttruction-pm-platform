r"""PWRC-22: a page-count assertion compares to what this run measured, never to a typed literal.

Three dispatches of line5-browser-witness.yml scored `project-website-v26.mjs` and all of them died at scenario 01,
so the page-count assertions in scenarios 02, 06 and 07 never ran in CI at all. When PWRC-21's legend fix let
scenario 01 pass - run 52435443388 on `19a0d31c39`, completed 2026-12-29T03:08:46Z - the suite reached scenario 06
and failed there with `ASSERTION_FAILED: the graphics-free republish served 21 pages`. The product did not change
under the harness. That assertion compared the republish against the number `8`, and no artifact in this tree has
ever recorded a plain set of 8: the pack ledger row 86 cites - run 51871587624 on `e1c1cac1e`, captured
2026-12-26T00:36:09Z, 6 scenarios, passed - records scenario 02's plain site at 21 pages, hours before `b68d3eb0d`
(04:48Z) introduced the literals, and its scenario 06 is still "Close dismisses the dialog", so the graphics
comparisons were written after the number they name had already been refuted and were never executed in CI. Where
the 8 came from is not recoverable from the evidence, and this file does not claim it is. What is measured is that
the same head prints 21 twice: scenario 02's plain set, and the graphics-free republish the literal refused.
`src/construction_pm/project_website.py` computes `page_count=len(files)` and the graphics pages are added into that
same `files` dict (`graphics/index.html`, `graphics/<index>.html`), so clearing the assignment returns exactly the
plain set. 21 is the product being right and the harness quoting a number nothing measured.

The repair keeps the strength of the claim and takes the number out of the text. Scenario 02 stores the plain count
it measures in `plainPages`. Scenario 06 asserts a graphics site publishes *more* than that and a graphics-free
republish serves *exactly* it; scenario 07 says the same for reports. Each one first asserts `plainPages > 0`, so a
measurement that never happened cannot satisfy an equality against an unset zero.

Six legs, in the shape the rest of this family uses:

  L1 the shipped harness compares a page count to no number whatsoever;
  L2 the guard convicts all four of the shapes this unit removed, and convicts a measurement floor planted outside
     the scenario that measures, so it is a gate and not a mirror. It earned that: the first version of the pattern
     left `Number(savedRow.cells[5]) === 8` alone, because the closing paren sits between the operand and the
     comparison, and only the planted controls said so.
  L3 the wiring: `plainPages` is declared in `main()`, written inside scenario 02 after its own floor, and read
     only in scenarios 06 and 07 - a variable that is declared and never written would pass L1 by accident;
  L4 the shipped predicates and the retired ones are executed by node against the numbers the committed report
     recorded, so "this repair turns that red green" is a run result rather than a reading;
  L5 the committed `witness.json` is the artifact this unit books from: identical `gitHead` and `testedCodeSha`,
     scenarios 01-06, 5 passed / 1 failed, scenario 01's legend reads plural on both settle reads, scenario 06's
     error naming the 21 the product served.

L6 states the limit rather than leaving it implicit: that report is a failure and it records six of the ten
scenarios the shipped file declares, so the ledger row keeps its own citation until a green witness runs on a
landed sha - the two-step sequence D-734 set for a repair of this kind.
"""

import json
import pathlib
import re
import shutil
import subprocess

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
HARNESS = REPO / "apps" / "web" / "e2e" / "project-website-v26.mjs"
PACK = REPO / "docs" / "workspace" / "evidence" / "line3-pwrc22-plain-page-count-2026-12-29"
REPORT = PACK / "witness.json"
LANDED = "19a0d31c3946b005910833ebffb514c7b836ae85"
# The artifact ledger row 86 cites, and the moment the retired literals entered the file. Both are quoted by the leg
# that reads them, so the intro's provenance sentence is a check rather than a story.
PRE_REPAIR_PACK = REPO / "docs" / "workspace" / "evidence" / "project-website-v26-ci-51871587624" / "witness.json"
PRE_REPAIR_HEAD = "e1c1cac1e499051ba122e458972b64fb0d4558a2"
LITERAL_INTRODUCED = "2026-12-26T04:48:08Z"  # b68d3eb0d, PUB-001b (#2848), 08:18 +0330

SCENARIO = re.compile(r'await scenario\("(\d+)",')
# An operand that is this suite's page count, compared to a digit. `cells[5]` is usually wrapped in `Number(...)`
# and the comparison happens after that closing paren, so the paren is part of the operand here - leaving it out is
# a guard that misses the exact shape this unit removed, which the planted controls below are there to catch.
# `plainPages` cannot match: its P is capital, and a comparison to an identifier has no digit to find.
TYPED = re.compile(r"(cells\[5\]\)?|\bpages)\s*(===?|!==|>=|<=|>|<)\s*(\d+)")

# The four lines this unit removed, quoted verbatim from the pre-repair blob
# (`git show 19a0d31c39:apps/web/e2e/project-website-v26.mjs`, lines 759, 791, 858, 892). They live here as controls
# for L2 and as the retired side of L4, and are never written back into the repository.
RETIRED_LINES = {
    "06_above": 'assert(Number.isFinite(pages) && pages > 8, `a graphics site published ${row.cells[5]} pages, the plain count`);',
    "06_equals": 'assert(savedRow && Number(savedRow.cells[5]) === 8, `the graphics-free republish served ${savedRow?.cells[5]} pages`);',
    "07_above": 'assert(pages > 8, `a reports site published ${row.cells[5]} pages, the plain count`);',
    "07_equals": 'assert(savedRow && Number(savedRow.cells[5]) === 8, `the reports-free republish served ${savedRow?.cells[5]} pages`);',
}
RETIRED = {
    "graphics_above_typed_plain": "Number.isFinite(pages) && pages > 8",
    "graphics_free_equals_eight": "savedRow && Number(savedRow.cells[5]) === 8",
    "reports_above_typed_plain": "pages > 8",
    "reports_free_equals_eight": "savedRow && Number(savedRow.cells[5]) === 8",
}


def _source():
    return HARNESS.read_text(encoding="utf-8").replace("\r\n", "\n")


def _markers(text):
    """(scenario id, line number of its declaration) in declaration order."""
    return [(m.group(1), text[: m.start()].count("\n") + 1) for m in SCENARIO.finditer(text)]


def _scenario_of(text, lineno):
    """Which scenario body a line sits in, by the declarations around it. '' above the first one."""
    owner = ""
    for sid, at in _markers(text):
        if at <= lineno:
            owner = sid
        else:
            break
    return owner


def _body_range(text, sid):
    """(first line, last line) of a scenario body, inclusive, by the declarations that bracket it."""
    lines = text.split("\n")
    marks = _markers(text)
    starts = [n for s, n in marks if s == sid]
    assert len(starts) == 1, f"scenario {sid} is declared {len(starts)} times"
    start = starts[0]
    after = [n for s, n in marks if n > start]
    return start, (after[0] - 1) if after else len(lines)


def _body(text, sid):
    lo, hi = _body_range(text, sid)
    return "\n".join(text.split("\n")[lo - 1 : hi])


def _assertion(text, sid, needle):
    """The one `assert` line in a scenario body that carries a message fragment."""
    lo, hi = _body_range(text, sid)
    lines = text.split("\n")
    hits = [(i + 1, lines[i]) for i in range(lo - 1, hi)
            if needle in lines[i] and lines[i].strip().startswith("assert(")]
    assert len(hits) == 1, f"scenario {sid} carries {len(hits)} assertion lines with {needle!r}"
    return hits[0]


COMPARISON_KEYS = {
    "02_floor": ("02", "page count cell is"),
    "06_guard": ("06", "never measured the plain page set"),
    "06_above": ("06", "a graphics site published"),
    "06_equals": ("06", "the graphics-free republish served"),
    "07_guard": ("07", "never measured the plain page set"),
    "07_above": ("07", "a reports site published"),
    "07_equals": ("07", "the reports-free republish served"),
}


def _comparison(key):
    """A shipped assertion, located in the file, with the predicate taken out of it for L4 to execute."""
    sid, needle = COMPARISON_KEYS[key]
    text = _source()
    n, raw = _assertion(text, sid, needle)
    return {"scenario": sid, "line": n, "text": raw.strip(), "predicate": _predicate(raw)}


def _typed_claims(text):
    """Every page-count comparison made against a number, with the scenario that makes it.

    One exemption, stated rather than hidden: `pages > 0` inside scenario 02 is not an expected value, it is the
    floor that says the cell holds a number at all. Anywhere else, even that is a pinned expectation.
    """
    found = []
    for n, line in enumerate(text.split("\n"), 1):
        for m in TYPED.finditer(line):
            operand, op, literal = m.group(1), m.group(2), m.group(3)
            if literal == "0" and op == ">" and _scenario_of(text, n) == "02":
                continue
            found.append({"line": n, "scenario": _scenario_of(text, n), "operand": operand, "op": op,
                          "literal": literal, "text": line.strip()})
    return found


def _predicate(assert_line):
    """The predicate of an `assert(...)` call, taken from the file by a bracket-balanced scan.

    L4 executes what it returns, so it has to be the shipped expression rather than a paraphrase of it. The scan
    stops at the first comma or the closing paren at depth zero, which is where the message begins.
    """
    i = assert_line.index("assert(") + len("assert(")
    depth = 0
    out = []
    while i < len(assert_line):
        c = assert_line[i]
        if c in "([{":
            depth += 1
            out.append(c)
        elif c in ")]}":
            if depth == 0:
                break
            depth -= 1
            out.append(c)
        elif c == "," and depth == 0:
            break
        else:
            out.append(c)
        i += 1
    got = "".join(out).strip()
    assert got and "`" not in got and '"' not in got, f"the predicate scan left the expression: {got!r}"
    return got


def _exec(tmp_path, cases, plain_pages, pages, saved_cell):
    """Run predicate sources in node against one set of operands."""
    if shutil.which("node") is None:
        pytest.skip("the predicates are harness code, and only node can run them")
    driver = tmp_path / "pwrc22-driver.mjs"
    driver.write_text(
        """
const plainPages = Number(process.argv[2]);
const pages = Number(process.argv[3]);
const savedRow = { cells: [] };
savedRow.cells[5] = process.argv[4];
const cases = JSON.parse(process.argv[5]);
const out = {};
for (const key of Object.keys(cases)) {
  let value = null;
  let error = null;
  try {
    value = new Function("plainPages", "pages", "savedRow", "return (" + cases[key] + ");")(plainPages, pages, savedRow);
  } catch (e) {
    error = String((e && e.message) || e);
  }
  out[key] = { value, error };
}
process.stdout.write(JSON.stringify(out) + "\\n");
""",
        encoding="utf-8",
    )
    done = subprocess.run(
        ["node", str(driver), str(plain_pages), str(pages), str(saved_cell), json.dumps(cases)],
        cwd=str(tmp_path), capture_output=True, text=True, encoding="utf-8", timeout=120,
    )
    assert done.returncode == 0, f"the driver died: {done.stderr[-1500:]}"
    return json.loads(done.stdout.strip().splitlines()[-1])


def _report():
    return json.loads(REPORT.read_text(encoding="utf-8"))


def _scenario(report, sid):
    hits = [s for s in report["scenarios"] if s.get("id") == sid]
    assert len(hits) == 1, f"the report records scenario {sid} {len(hits)} times"
    return hits[0]


def test_no_page_count_is_compared_to_a_number():
    claims = _typed_claims(_source())
    assert claims == [], "page counts pinned to literals: " + "; ".join(
        f"line {c['line']} in scenario {c['scenario']}: {c['operand']} {c['op']} {c['literal']}" for c in claims
    )


@pytest.mark.parametrize("key", ["06_above", "06_equals", "07_above", "07_equals"])
def test_the_guard_convicts_the_shape_it_replaced(key):
    """Planted in a string, never in the tree: put a typed count back where this unit took it out, and the guard has
    to name it. A control that cannot fail is decoration."""
    text = _source()
    assert _typed_claims(text) == [], "the guard is clean only because the file already fails it"
    retired = RETIRED_LINES[key]
    planted = text.replace(_comparison(key)["text"], retired, 1)
    assert planted != text, f"{key}: the retired shape never landed on the copy"
    claims = _typed_claims(planted)
    assert claims and all(c["literal"] == "8" for c in claims), f"the guard mis-read {retired[:60]!r}: {claims}"
    assert _scenario_of(text, _comparison(key)["line"]) == key[:2]
    assert [c for c in claims if c["scenario"] == key[:2]], (
        f"the guard convicted nowhere near scenario {key[:2]}: {claims}"
    )


def test_a_floor_outside_the_measuring_scenario_is_still_a_pin():
    """`> 0` means "this cell holds a number", and only the scenario that measures the plain set may say it. Anywhere
    else it is an expected count nothing measured - the defect this unit is about, in the shape the exemption could
    otherwise hide."""
    text = _source()
    floor = _comparison("02_floor")["text"]
    planted = text.replace(_comparison("06_equals")["text"], floor, 1)
    assert planted != text, "the floor had nowhere to be planted"
    claims = [c for c in _typed_claims(planted) if c["scenario"] == "06"]
    assert claims, "a typed floor planted in scenario 06 went unnoticed"
    assert claims[0]["literal"] == "0", f"the guard convicted a different comparison: {claims[0]}"


def test_the_measurement_is_wired_end_to_end():
    """L3: a variable that is declared and never written would pass L1 by accident, so the wiring is pinned too."""
    text = _source()
    assert text.count("let plainPages = 0;") == 1, "the plain-set state is not declared exactly once"
    declared_at = text[: text.index("let plainPages = 0;")].count("\n") + 1
    assert declared_at < _markers(text)[0][1], "plainPages is declared after the scenarios that read it"
    assert "async function main()" in text[: text.index("let plainPages = 0;")], (
        "plainPages is declared outside main(), where the scenarios cannot see it"
    )
    body02 = _body(text, "02")
    assert body02.count("plainPages = pages;") == 1, "scenario 02 does not store what it measured"
    assert body02.index("const pages = Number(site.cells[5]);") < body02.index("plainPages = pages;"), (
        "the plain set is stored before it is measured"
    )
    assert "page count cell is" in body02.split("plainPages = pages;")[0], "the store happens before the floor"
    for key in ("06_guard", "07_guard"):
        assert _comparison(key)["predicate"] == "plainPages > 0", f"{key} no longer guards an unset measurement"
    for key in ("06_above", "07_above"):
        assert _comparison(key)["predicate"].endswith("> plainPages"), f"{key} does not compare growth to the run"
    for key in ("06_equals", "07_equals"):
        assert _comparison(key)["predicate"].endswith("=== plainPages"), f"{key} does not return to the run's number"
    for n, line in enumerate(text.split("\n"), 1):
        if "plainPages" not in line or line.strip().startswith("//"):
            continue
        owner = _scenario_of(text, n)
        assert owner in ("", "02", "06", "07"), f"plainPages is touched in scenario {owner!r} at line {n}"
        if owner == "":
            assert n == declared_at, f"plainPages appears outside main()'s state at line {n}: {line.strip()[:90]}"


def test_the_repair_and_the_defect_are_both_executed_on_the_measured_numbers(tmp_path):
    """21 is what run 52435443388 printed twice: scenario 02's plain set, and the graphics-free republish that the
    retired `=== 8` refused. Both predicates see the same operands."""
    report = _report()
    plain = _scenario(report, "02")["pages"]
    err = _scenario(report, "06")["error"]
    served = int(re.search(r"served (\d+) pages", err).group(1))
    assert plain == served == 21, f"the report no longer carries the pair this unit was cut for: {plain}, {served}"
    cases = {
        "shipped_06_equals": _comparison("06_equals")["predicate"],
        "shipped_06_above": _comparison("06_above")["predicate"],
        "shipped_06_guard": _comparison("06_guard")["predicate"],
        "shipped_07_equals": _comparison("07_equals")["predicate"],
        "retired_equals_eight": RETIRED["graphics_free_equals_eight"],
        "retired_above_eight": RETIRED["graphics_above_typed_plain"],
    }
    measured = _exec(tmp_path, cases, plain, plain + 1, str(served))
    assert measured["retired_equals_eight"]["value"] is False, "the retired literal passes on 21; this unit has no red to fix"
    assert measured["shipped_06_equals"]["value"] is True, f"the shipped equality refuses the numbers it was cut for: {measured['shipped_06_equals']}"
    assert measured["shipped_06_guard"]["value"] is True
    assert measured["retired_above_eight"]["value"] is True, "sanity: 22 pages is above 8, so the literal only failed on the equality"

    still_growing = _exec(tmp_path, cases, plain, plain, str(served))
    assert still_growing["shipped_06_above"]["value"] is False, "a graphics site that adds no page would now pass"

    on_the_old_number = _exec(tmp_path, cases, 8, 9, "8")
    assert on_the_old_number["retired_equals_eight"]["value"] is True, "the literal was a claim about a plain set of 8"
    assert on_the_old_number["shipped_06_equals"]["value"] is True

    unmeasured = _exec(tmp_path, cases, 0, 0, "0")
    assert unmeasured["shipped_06_guard"]["value"] is False, "the unmeasured guard lets an unset plain set through"
    assert unmeasured["shipped_06_equals"]["value"] is True, (
        "the equality is vacuous at 0, which is exactly why the guard sits in front of it"
    )


def test_the_committed_report_is_the_run_this_unit_booked():
    report = _report()
    assert report["gitHead"] == LANDED == report["testedCodeSha"], "the report is not a run on the landed sha"
    assert report["status"] == "failed"
    assert [s.get("id") for s in report["scenarios"]] == ["01", "02", "03", "04", "05", "06"]
    assert report["passed"] == 5 and report["failed"] == 1
    assert report["exceptions"] == [] and report["consoleErrors"] == [] and report["apiFailures"] == []
    reads = _scenario(report, "01")["legendReads"]
    assert [r["graphics"] for r in reads] == ["Graphics", "Graphics"], (
        f"scenario 01 stopped reading the plural legend: {reads}"
    )
    assert all(r["graphicsHtml"] == "<legend>Graphics</legend>" for r in reads), (
        "the read and its own markup disagree, which is PWRC-21's question rather than PWRC-22's"
    )
    err = _scenario(report, "06")["error"]
    assert "ASSERTION_FAILED: the graphics-free republish served 21 pages" in err
    assert "project-website-v26.mjs:791" in err, "the red is no longer the comparison this unit repaired"


def test_the_older_green_pack_already_measured_twenty_one():
    """The provenance claim, made executable. Ledger row 86 cites run 51871587624 on `e1c1cac1e`; that pack is in
    the tree, and it is the record the retired literal had to disagree with before it was ever written. If this leg
    ever changes, the sentence in this file's intro about where the 8 came from has to be re-read, not re-asserted.
    """
    old = json.loads(PRE_REPAIR_PACK.read_text(encoding="utf-8"))
    assert old["gitHead"] == old["testedCodeSha"] == PRE_REPAIR_HEAD, "row 86's artifact is not the one named here"
    assert old["status"] == "passed" and old["passed"] == 6 and old["failed"] == 0
    assert _scenario(old, "02")["pages"] == 21, "the plain set row 86's own run measured is no longer 21"
    assert _scenario(old, "06")["name"].startswith("Close dismisses the dialog"), (
        "the graphics scenarios are in the pre-PUB-001b pack now, so the literals may have run after all"
    )
    assert old["capturedAt"] < LITERAL_INTRODUCED, (
        f"the 21 was printed at {old['capturedAt']}, not before the literals were written at {LITERAL_INTRODUCED}"
    )


def test_a_failed_six_scenario_run_cannot_book_the_ledger_row():
    """The arithmetic leg, so the deferral in D-745 is a measured fact rather than a choice of wording."""
    report = _report()
    declared = len(_markers(_source()))
    recorded = len(report["scenarios"])
    assert report["passed"] + report["failed"] == recorded, f"5+1 does not equal the {recorded} scenarios recorded"
    assert recorded == 6 and declared == 10, f"the run reached {recorded} of {declared} declared scenarios"
    assert report["status"] != "passed", "a green run would end the two-step sequence this row is the first half of"
