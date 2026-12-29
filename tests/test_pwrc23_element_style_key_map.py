r"""PWRC-23: a fixture a loop indexes by the panel's names has to carry those names, and say so when it does not.

D-745 (PWRC-22, #2903) took a pinned page count out of `project-website-v26.mjs` and let the suite walk to scenario 08,
which had never executed anywhere: run 52523817441 (`line5-browser-witness.yml`, `sha=0f35b08af1`, captured
2026-12-29T12:50:00.864Z) is the first record of it, and it failed with

    ASSERTION_FAILED: format_color answers "#abcdef", not undefined
        at .../project-website-v26.mjs:956:9

The panel was right and the witness was quoting a key it never wrote. The loop asks each field for its answer and
compares it to `ELEMENT_STYLE[field]`, where `field` comes from the DOM names `["color", "format_color", "x", "y",
"font", "size"]`; the fixture literal spelled the sixth key `formatColor`. So the expected side of the comparison was
`undefined` for that one name — the harness demanded that a field it had just typed `#abcdef` into answer nothing. The
same misspelling sat at four more places (the sample style, the two stored-scheme assertions), all reading the same
value by the same property, so nothing else in the run noticed.

This is D-745's class seen from the other side: there, a witness compared a measurement to a number it never
measured; here, it compares a measurement to a key it never wrote. The repair takes both shapes — the fixture is
keyed by the names the panel publishes, and a definedness guard sits in front of each comparison exactly where
D-745 put `plainPages > 0` in front of the page-count equalities, so the next mismatch prints its own cause instead of
an `undefined`.

Seven leg groups, in the shape this family uses:

  L1 the sweep: no name a loop can produce is missing from the fixture it indexes, and every such index is preceded
     inside its loop by an `assert(<name> in <fixture>)` guard;
  L2 the guards convict shapes, not lines — put the camelCase key back, delete the guard, or hand the loop a name no
     fixture carries, and each leg has to name it. Planted in a string, never written into the tree;
  L3 the wiring: `formatColor` is gone from the file, the fixture's keys are exactly the six read-back names, each of
     those names is a selector the harness types into, the guard is the loop's first statement, and Help's line order
     still agrees with the order the dialog paints;
  L4 the shipped and the retired predicates and the shipped message template are executed in node: on the old
     fixture the guard is false for exactly `format_color` and the template renders the byte string CI printed; on
     the shipped one all six pass — and if the panel ever answers a different value the equality still convicts it, so
     the repair is not a tautology;
  L5 the committed `witness.json` is that run: identical `gitHead` and `testedCodeSha`, 8 of 10 scenarios, 7 passed /
     1 failed, the failure at the comparison line, and a plain set of 21 pages measured by scenario 02;
  L6 the limit: scenario 08 has one record in this tree and 09 and 10 have none, so ledger row 86 keeps its own
     citation until a green witness runs on a landed sha — the second half of the two-step sequence D-734 set;
  L7 the regime: the provenance half of L5 needs history, and this repo's CI does not have any (.github/workflows/
     ci.yml:36 checks out with actions/checkout@v7 and no fetch-depth), so that clause steps aside on a shallow
     checkout with its reason printed. A leg that builds the one-commit checkout proves the detector bites rather
     than trusting the prose - PR #2907's run 52609705716 is what this clause was written for.
"""

import json
import pathlib
import re
import shutil
import subprocess

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
HARNESS = REPO / "apps" / "web" / "e2e" / "project-website-v26.mjs"
PACK = REPO / "docs" / "workspace" / "evidence" / "line3-pwrc23-element-style-key-map-2026-12-29"
REPORT = PACK / "witness.json"
LANDED = "0f35b08af150356fc0e9f8984b06ba84196b2eff"
RUN = "52523817441"
# The commit that wrote the loop, and the artifact ledger row 86 cites. Both are quoted by the leg that reads them.
LOOP_INTRODUCED = "e846835f1"  # line3 PUB-001d (#2872, D-735), 2026-12-29T00:16:29Z
PREVIOUS_PACK = REPO / "docs" / "workspace" / "evidence" / "line3-pwrc22-plain-page-count-2026-12-29" / "witness.json"

SCENARIO = re.compile(r'await scenario\("(\d+)",')
FIXTURE = re.compile(r'const\s+([A-Za-z_$][\w$]*)\s*=\s*\{')
LOOP = re.compile(r'for\s*\(\s*const\s+([A-Za-z_$][\w$]*)\s+of\s+\[([^\]]*)\]')
INDEX = re.compile(r'\b([A-Za-z_$][\w$]*)\[([A-Za-z_$][\w$]*)\]')


def _source():
    return HARNESS.read_text(encoding="utf-8").replace("\r\n", "\n")


def _markers(text):
    return [(m.group(1), text[: m.start()].count("\n") + 1) for m in SCENARIO.finditer(text)]


def _scenario_of(text, lineno):
    owner = ""
    for sid, at in _markers(text):
        if at <= lineno:
            owner = sid
        else:
            break
    return owner


def _body_range(text, sid):
    lines = text.split("\n")
    marks = _markers(text)
    starts = [n for s, n in marks if s == sid]
    assert len(starts) == 1, f"scenario {sid} is declared {len(starts)} times"
    after = [n for s, n in marks if n > starts[0]]
    return starts[0], (after[0] - 1) if after else len(lines)


# --------------------------------------------------------------------------------------------- the sweep
def _object_literals(text):
    """Every `const NAME = { ... }` in the file, with its top-level keys, by a brace- and quote-aware scan."""
    out = {}
    for m in FIXTURE.finditer(text):
        i = m.end() - 1
        depth = 0
        while i < len(text):
            c = text[i]
            if c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    break
            elif c in "\"'`":
                q = c
                i += 1
                while i < len(text) and text[i] != q:
                    i += 2 if text[i] == "\\" else 1
            i += 1
        out[m.group(1)] = {"line": text[: m.start()].count("\n") + 1, "keys": _keys(text[m.end():i])}
    return out


def _keys(body):
    """Top-level `key:` names of an object literal body: split on commas at depth zero."""
    parts, d, buf = [], 0, ""
    for c in body:
        if c in "{[(":
            d += 1
        elif c in "}])":
            d -= 1
        if c == "," and d == 0:
            parts.append(buf)
            buf = ""
        else:
            buf += c
    parts.append(buf)
    got = []
    for p in parts:
        m = re.match(r'\s*([A-Za-z_$][\w$]*)\s*:', p)
        if m:
            got.append(m.group(1))
    return got


def _name_loops(text):
    """Every `for (const v of [ "a", "b" ])`, with the names it can produce and the line its body starts on."""
    out = {}
    for m in LOOP.finditer(text):
        names = re.findall(r'"([^"\\\n]*)"', m.group(2))
        body = text[m.end():]
        depth = 0
        end = len(text)
        i = m.end() - 1
        while i < len(body):
            if body[i] == "{":
                depth += 1
            elif body[i] == "}":
                depth -= 1
                if depth == 0:
                    end = m.end() - 1 + i
                    break
            i += 1
        out[m.group(1)] = {"line": text[: m.start()].count("\n") + 1, "names": names,
                           "until": text[:end].count("\n") + 1}
    return out


def _indexes(text):
    """Every `FIXTURE[loopVar]`, resolved to the loop that binds that name, with what it is missing and its guard."""
    objs, loops, found, seen = _object_literals(text), _name_loops(text), [], set()
    for m in INDEX.finditer(text):
        obj, var = m.group(1), m.group(2)
        if obj not in objs or var not in loops:
            continue
        line = text[: m.start()].count("\n") + 1
        if (line, obj, var) in seen:
            continue
        seen.add((line, obj, var))
        loop = loops[var]
        if not (loop["line"] <= line <= loop["until"]):
            continue
        guard = None
        for n, src_line in enumerate(text.split("\n")[loop["line"]:line - 1], loop["line"] + 1):
            if re.search(rf'assert\(\s*{re.escape(var)}\s+in\s+{re.escape(obj)}\s*,', src_line):
                guard = n
        found.append({"line": line, "scenario": _scenario_of(text, line), "obj": obj, "var": var,
                      "keys": objs[obj]["keys"], "names": loop["names"],
                      "missing": [x for x in loop["names"] if x not in objs[obj]["keys"]],
                      "unguarded_names": [x for x in loop["names"] if guard is None],
                      "guard": guard})
    return found


def test_no_loop_name_is_missing_from_the_fixture_it_indexes():
    claims = [c for c in _indexes(_source()) if c["missing"]]
    assert claims == [], "a loop indexes a fixture with a name it does not carry: " + "; ".join(
        f"line {c['line']} in scenario {c['scenario']}: {c['obj']}[{c['var']}] can be "
        f"{', '.join(c['missing'])} but the keys are {', '.join(c['keys'])}" for c in claims
    )


def test_every_fixture_index_is_guarded_before_it_is_read():
    rows = _indexes(_source())
    assert rows, "the sweep found no fixture index at all, so this leg is measuring nothing"
    naked = [r for r in rows if not r["guard"] or r["guard"] >= r["line"]]
    assert naked == [], "fixture reads with no definedness guard in front of them: " + "; ".join(
        f"line {r['line']} in scenario {r['scenario']}: {r['obj']}[{r['var']}]" for r in naked
    )


# -------------------------------------------------------------------------------------------- the controls
PLANTED = {
    "camel_key": ('const ELEMENT_STYLE = { color: "#123456", format_color: "#abcdef"',
                  'const ELEMENT_STYLE = { color: "#123456", formatColor: "#abcdef"'),
    "extra_name": ('for (const field of ["color", "format_color", "x", "y", "font", "size"])',
                   'for (const field of ["color", "format_color", "x", "y", "font", "size", "italic"])'),
    "renamed_only": ('"font", "size"]) {\n        assert(field in ELEMENT_STYLE',
                     '"font", "size"]) {\n        assert(field in ELEMENT_STYLE_WRONG'),
}


@pytest.mark.parametrize("key", ["camel_key", "extra_name"])
def test_the_sweep_convicts_the_shape_it_replaced(key):
    """Planted in a string, never in the tree: a guard that cannot fail is decoration."""
    text = _source()
    old, new = PLANTED[key]
    assert text.count(old) == 1, f"{key}: the anchor moved, so this control tests nothing"
    planted = text.replace(old, new, 1)
    assert planted != text
    claims = [c for c in _indexes(planted) if c["missing"]]
    assert claims, f"the sweep let {key} through"
    assert claims[0]["scenario"] == "08", f"{key} convicted scenario {claims[0]['scenario']}, not the read-back loop"
    assert claims[0]["line"] == _indexes(text)[0]["line"], f"{key} blamed the wrong line"


def test_the_guard_leg_convicts_a_missing_guard():
    text = _source()
    rows = _indexes(text)
    assert len(rows) == 1, f"the sweep sees {len(rows)} fixture indexes, so this control is not about one guard"
    guard_line = rows[0]["guard"]
    lines = text.split("\n")
    assert "assert(field in ELEMENT_STYLE" in lines[guard_line - 1]
    planted = "\n".join(lines[:guard_line - 1] + lines[guard_line:])
    assert "assert(field in ELEMENT_STYLE" not in planted, "the guard survived its own removal"
    naked = [r for r in _indexes(planted) if not r["guard"]]
    assert naked and naked[0]["line"] == rows[0]["line"] - 1, (
        f"removing the guard left {len(naked)} naked fixture reads: {naked}"
    )


def test_a_guard_that_cannot_be_satisfied_is_still_a_guard():
    """PLANTED['renamed_only'] is the negative control for the sweep's own regex: point the guard at a fixture name
    that does not exist and the index counts as unguarded. A pattern that only matches when the file is already
    correct would let a renamed fixture through L1b."""
    text = _source()
    old, new = PLANTED["renamed_only"]
    assert text.count(old) == 1, "the guard anchor moved"
    naked = [r for r in _indexes(text.replace(old, new, 1)) if not r["guard"]]
    assert len(naked) == 1, f"an unsatisfiable guard still read as guarded: {naked}"


# ------------------------------------------------------------------------------------------------ wiring
def test_the_fixture_is_keyed_by_the_names_the_panel_publishes():
    text = _source()
    assert "formatColor" not in text, f"the old spelling is back at lines {_spell_lines(text)}"
    fixture = _object_literals(text)["ELEMENT_STYLE"]
    rows = _indexes(text)
    assert len(rows) == 1, f"expected one fixture index, found {len(rows)}"
    names = rows[0]["names"]
    assert sorted(fixture["keys"]) == sorted(names), (
        f"the fixture keys {fixture['keys']} are not the names the loop reads {names}"
    )
    assert len(set(names)) == len(names) == 6, f"the read-back loop names {names}"
    typed = set(re.findall(r'data-pw-element-field="([^"]+)"', text))
    assert set(names) <= typed, f"the loop reads names the harness never types into: {set(names) - typed}"
    assert text.count("ELEMENT_STYLE.format_color") == 4, "the four property reads are no longer one spelling"
    for prop in ("format_color", "size", "font"):
        assert f"ELEMENT_STYLE.{prop}" in text, f"{prop} is read without a property access anywhere"


def _spell_lines(text):
    return [n for n, line in enumerate(text.split("\n"), 1) if "formatColor" in line]


def test_the_guard_is_the_loops_first_statement():
    text = _source()
    rows = _indexes(text)
    loop = _name_loops(text)[rows[0]["var"]]
    assert rows[0]["guard"] == loop["line"] + 1, (
        f"the guard sits at line {rows[0]['guard']}, not directly under the loop at {loop['line']}"
    )
    assert _scenario_of(text, rows[0]["guard"]) == "08"
    body = text.split("\n")[rows[0]["guard"] - 1]
    assert _predicate(body) == "field in ELEMENT_STYLE", f"the guard is not a definedness test: {_predicate(body)}"
    assert "could only fail by luck" in body, "the guard does not name its own cause"


def test_helps_line_order_still_agrees_with_the_order_the_dialog_paints():
    """Help prints eight lines per tab (Splash pages.txt:36582-36589, Main Form :33041-33049) and the witness asserts
    the panel's own order. Item is a selector and Location is two fields, so the two lists differ by exactly those;
    if that ever changes, the read-back loop is comparing a fixture against a panel Help does not describe."""
    text = _source()
    order = re.search(r'const ELEMENT_LINE_ORDER = "([^"]+)"', text).group(1).split(",")
    painted = re.search(r'JSON\.stringify\(\[("color"[^\n]*?"italic")\]\)', text).group(1)
    panel = re.findall(r'"([^"]+)"', painted)
    assert [x for x in order if x not in ("item", "location")] == [x for x in panel if x not in ("x", "y")], (
        f"Help prints {order}, the dialog answers {panel}"
    )
    assert panel.count("format_color") == 1 and order.count("format_color") == 1, "the second Color line is doubled"


def _predicate(assert_line):
    """The predicate of an `assert(...)` call, by a bracket-balanced scan, exactly as D-745's file takes it."""
    i = assert_line.index("assert(") + len("assert(")
    depth, out = 0, []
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


def _message(assert_line):
    """The message template of an `assert(...)` call, taken from the file so L4 can render CI's own string."""
    i = assert_line.index("assert(") + len("assert(")
    depth = 0
    while i < len(assert_line):
        c = assert_line[i]
        if c in "([{":
            depth += 1
        elif c in ")]}":
            if depth == 0:
                break
            depth -= 1
        elif c == "," and depth == 0:
            return assert_line[i + 1:].strip().rstrip(");").strip()
        i += 1
    raise AssertionError("the assertion line has no message: " + assert_line[:120])


# -------------------------------------------------------------------------------------------- execution
@pytest.fixture(scope="module")
def comparison():
    text = _source()
    row = _indexes(text)[0]
    lines = text.split("\n")
    body = lines[row["line"] - 1]
    assert "answerOf(field) === ELEMENT_STYLE[field]" in body, f"the index is no longer the comparison: {body[:120]}"
    return {"line": row["line"], "names": row["names"], "predicate": _predicate(body), "message": _message(body),
            "guard": _predicate(lines[row["guard"] - 1])}


def test_the_old_shape_renders_the_string_ci_printed(tmp_path, comparison):
    """Not a paraphrase: the shipped predicate and message template, run in node against both fixture shapes, with the
    panel answering the value the run recorded (`format_color answers "#abcdef"`)."""
    if shutil.which("node") is None:
        pytest.skip("the harness code is JavaScript, and only node can run it")
    report = _report()
    served = json.loads(REPORT.read_text(encoding="utf-8"))
    err = _scenario(served, "08")["error"]
    typed = re.search(r'answers "([^"]+)", not ', err).group(1)
    driver = tmp_path / "pwrc23-driver.mjs"
    driver.write_text(
        """
const names = JSON.parse(process.argv[2]);
const shipped = JSON.parse(process.argv[3]);
const retired = JSON.parse(process.argv[4]);
const answers = JSON.parse(process.argv[5]);
const predicate = process.argv[6];
const guard = process.argv[7];
const message = process.argv[8];
const out = {};
for (const [shape, ELEMENT_STYLE] of [["shipped", shipped], ["retired", retired]]) {
  const answerOf = (f) => answers[f];
  for (const field of names) {
    out[shape + ":" + field + ":guard"] = new Function("ELEMENT_STYLE", "field", "answerOf",
      "return (" + guard + ");")(ELEMENT_STYLE, field, answerOf);
    out[shape + ":" + field + ":eq"] = new Function("ELEMENT_STYLE", "field", "answerOf",
      "return (" + predicate + ");")(ELEMENT_STYLE, field, answerOf);
    out[shape + ":" + field + ":msg"] = new Function("ELEMENT_STYLE", "field", "answerOf",
      "return " + message + ";")(ELEMENT_STYLE, field, answerOf);
  }
}
process.stdout.write(JSON.stringify(out) + "\\n");
""",
        encoding="utf-8",
    )
    shipped = {"color": "#123456", "format_color": typed, "x": "3", "y": "5", "font": "serif", "size": "22"}
    retired = {"color": "#123456", "formatColor": typed, "x": "3", "y": "5", "font": "serif", "size": "22"}
    answers = dict(shipped)
    done = subprocess.run(
        ["node", str(driver), json.dumps(comparison["names"]), json.dumps(shipped), json.dumps(retired),
         json.dumps(answers), comparison["predicate"], comparison["guard"], comparison["message"]],
        cwd=str(tmp_path), capture_output=True, text=True, encoding="utf-8", timeout=180,
    )
    assert done.returncode == 0, f"the driver died: {done.stderr[-1500:]}"
    got = json.loads(done.stdout.strip().splitlines()[-1])
    assert all(got[f"shipped:{n}:guard"] is True for n in comparison["names"]), (
        f"the shipped fixture fails its own guard: {got}"
    )
    assert all(got[f"shipped:{n}:eq"] is True for n in comparison["names"]), (
        f"the shipped comparison refuses a panel that answers what it was typed: {got}"
    )
    bad = [n for n in comparison["names"] if got[f"retired:{n}:guard"] is not True]
    assert bad == ["format_color"], f"the old fixture misbehaves on {bad}, not only on the key this unit renamed"
    assert got["retired:format_color:eq"] is False
    assert got["retired:format_color:msg"] in err, (
        f"the template renders {got['retired:format_color:msg']!r}; CI printed {err.splitlines()[0]!r}"
    )
    assert err.splitlines()[0].endswith(got["retired:format_color:msg"]), "the rendered message is not the CI line"


def test_the_repair_still_convicts_a_panel_that_answers_differently(tmp_path, comparison):
    """The point of a witness. If keying the fixture correctly made the equality unfalsifiable, this unit would have
    turned a red into a blank."""
    if shutil.which("node") is None:
        pytest.skip("the harness code is JavaScript, and only node can run it")
    driver = tmp_path / "pwrc23-lies.mjs"
    driver.write_text(
        """
const fixture = JSON.parse(process.argv[2]);
const answers = JSON.parse(process.argv[3]);
const predicate = process.argv[4];
const out = {};
for (const field of Object.keys(fixture)) {
  out[field] = new Function("ELEMENT_STYLE", "field", "answerOf", "return (" + predicate + ");")(
    fixture, field, (f) => answers[f]);
}
process.stdout.write(JSON.stringify(out) + "\\n");
""",
        encoding="utf-8",
    )
    fixture = {n: "v-" + n for n in comparison["names"]}
    answers = dict(fixture)
    answers["size"] = "24"
    answers["format_color"] = "#000000"
    done = subprocess.run(["node", str(driver), json.dumps(fixture), json.dumps(answers), comparison["predicate"]],
                          cwd=str(tmp_path), capture_output=True, text=True, encoding="utf-8", timeout=180)
    assert done.returncode == 0, f"the driver died: {done.stderr[-1500:]}"
    got = json.loads(done.stdout.strip().splitlines()[-1])
    assert got["size"] is False and got["format_color"] is False, f"a wrong answer now passes: {got}"
    assert all(got[n] is True for n in comparison["names"] if n not in ("size", "format_color")), got


# -------------------------------------------------------------------------------------------- the artifact
def _report():
    return json.loads(REPORT.read_text(encoding="utf-8"))


def _scenario(report, sid):
    hits = [s for s in report["scenarios"] if isinstance(s, dict) and s.get("id") == sid]
    assert len(hits) == 1, f"the report records scenario {sid} {len(hits)} times"
    return hits[0]


def test_the_committed_report_is_the_run_this_unit_is_cut_for():
    report = _report()
    assert report["gitHead"] == LANDED == report["testedCodeSha"], "the report is not a run on the landed sha"
    assert report["status"] == "failed"
    assert [s.get("id") for s in report["scenarios"]] == ["01", "02", "03", "04", "05", "06", "07", "08"]
    assert report["passed"] == 7 and report["failed"] == 1
    assert report["exceptions"] == [] and report["consoleErrors"] == [] and report["apiFailures"] == []
    err = _scenario(report, "08")["error"]
    assert 'ASSERTION_FAILED: format_color answers "#abcdef", not undefined' in err
    assert "project-website-v26.mjs:956:9" in err, (
        f"the red is no longer the comparison this unit guarded: {err.splitlines()[:3]}"
    )
    assert _indexes(_source())[0]["line"] == 957, (
        "the comparison is not one line below the line the red cites, so the guard was not inserted where this unit says"
    )
    assert int(_scenario(report, "02")["pages"]) == 21, "D-745's measurement moved, so 06/07 are no longer the same run"
    assert len(report["screenshots"]) == 7, "scenario 08 produced a screenshot, so it went further than the loop"


def test_scenario_08_existed_for_twelve_hours_before_anything_ran_it():
    """The provenance, made executable. The loop's own block has not changed since the commit that wrote it, and no
    witness record in this tree reached it before the run booked here. The committed half of that runs everywhere; the
    half that reads a commit date steps aside on a shallow checkout, which is how this line's other provenance legs
    (tests/test_key_matrix_check.py:493) already behave."""
    report = _report()
    old = json.loads(PREVIOUS_PACK.read_text(encoding="utf-8"))
    assert old["gitHead"] == old["testedCodeSha"] == "19a0d31c3946b005910833ebffb514c7b836ae85"
    assert [s.get("id") for s in old["scenarios"]] == ["01", "02", "03", "04", "05", "06"], (
        "the D-745 artifact now reaches scenario 08, so this unit's red is not the first sight of it"
    )
    assert _scenario(old, "06")["error"].startswith("Error: ASSERTION_FAILED: the graphics-free republish served 21")
    assert report["capturedAt"] > old["capturedAt"]
    # What this leg may read depends on the checkout, and that is a fact CI measured rather than one assumed here:
    # run 52609705716 on this branch's own head answered 1 failed, 13523 passed, 40 skipped, the single failure this
    # `git show` of e846835f1 - actions/checkout@v7 defaults to fetch-depth 1, so the runner holds one commit and the
    # object that dates the loop is not in its history (logs/ci-313-red.log carries the lines). Everything above and
    # below this clause is committed bytes and still runs on CI; only the twelve-hour arithmetic needs history, so
    # that is what steps aside, with the reason printed instead of a silent pass.
    shallow = subprocess.run(["git", "rev-parse", "--is-shallow-repository"], capture_output=True, text=True,
                             cwd=str(REPO)).stdout.strip()
    assert shallow in ("true", "false"), f"`git rev-parse --is-shallow-repository` answered {shallow!r}"
    if shallow == "true":
        pytest.skip("this checkout holds one commit (actions/checkout defaults to fetch-depth 1), so the date the "
                    "loop landed is not readable here; the pack's logs/ci-313-red.log carries it")
    started = subprocess.run(["git", "show", "-s", "--format=%cI", LOOP_INTRODUCED],
                             capture_output=True, cwd=str(REPO), text=True, encoding="utf-8")
    assert started.returncode == 0, "the commit that wrote the loop is not in this checkout"
    assert started.stdout.strip().startswith("2026-12-29"), f"the loop landed on {started.stdout.strip()}"


def test_a_one_commit_checkout_genuinely_cannot_date_the_loop(tmp_path):
    """The clause above is worth nothing if a shallow checkout still answers the git call, so this builds the shape the
    runner has instead of quoting it: two commits, then a clone with --depth 1 over file:// - the local-clone shortcut
    ignores --depth, so the URL is what makes the checkout shallow at all - exactly what actions/checkout@v7 leaves
    behind when a workflow asks for no fetch-depth (.github/workflows/ci.yml:36). The full clone of the same two
    commits must date the first one, so the detector is shown to distinguish the shapes and not to always say true.
    """

    def run(cwd, *a):
        p = subprocess.run(["git"] + list(a), cwd=str(cwd), capture_output=True, text=True, encoding="utf-8")
        return p.returncode, (p.stdout or "").strip(), (p.stderr or "").strip()

    def commit(repo, name, message):
        (repo / name).write_text("%s\n" % name, encoding="utf-8")
        assert run(repo, "add", name)[0] == 0, "git add failed in the fixture repo"
        rc, out, err = run(repo, "-c", "user.email=gate@example.invalid", "-c", "user.name=gate",
                           "commit", "-q", "-m", message)
        assert rc == 0, err
        return run(repo, "rev-parse", "HEAD")[1]

    origin = tmp_path / "origin"
    origin.mkdir()
    assert run(origin, "init", "-q", "--initial-branch=main")[0] == 0
    first = commit(origin, "one.txt", "the loop was written here")
    second = commit(origin, "two.txt", "and the repair lands here")
    assert first != second

    deep = tmp_path / "deep"
    assert run(tmp_path, "clone", "-q", origin.as_uri(), str(deep))[0] == 0
    assert run(deep, "rev-parse", "--is-shallow-repository")[1] == "false"
    assert run(deep, "show", "-s", "--format=%cI", first)[0] == 0, "a full clone cannot date the first commit"

    shallow_dir = tmp_path / "shallow"
    assert run(tmp_path, "clone", "-q", "--depth", "1", origin.as_uri(), str(shallow_dir))[0] == 0
    assert run(shallow_dir, "rev-parse", "--is-shallow-repository")[1] == "true", (
        "--depth 1 did not produce a shallow checkout, so this control proves nothing about CI"
    )
    assert run(shallow_dir, "rev-parse", "HEAD")[1] == second
    rc, out, err = run(shallow_dir, "show", "-s", "--format=%cI", first)
    assert rc != 0, "the one-commit checkout could still read the older commit, so the skip clause protects nothing"
    assert "unknown revision" in err or "bad object" in err, err[:200]


def test_scenarios_nine_and_ten_are_still_unexecuted():
    """The arithmetic leg, so the deferral in the register row is measured rather than worded."""
    text = _source()
    declared = [sid for sid, _ in _markers(text)]
    recorded = [s.get("id") for s in _report()["scenarios"]]
    assert declared == [f"{n:02d}" for n in range(1, 11)], f"the file no longer declares ten scenarios: {declared}"
    assert recorded == declared[:8]
    assert _report()["status"] != "passed", "a green run would end the two-step sequence D-734 set"
    for pack in (PREVIOUS_PACK.parent, PACK):
        assert pack.name.startswith("line3-pwrc")
    others = [p for p in REPO.glob("docs/workspace/evidence/*/witness.json") if p.parent.name.startswith("project-website")]
    ids = set()
    for p in others:
        ids.update(str(s.get("id")) for s in json.loads(p.read_text(encoding="utf-8")).get("scenarios", []))
    assert ("09" in ids) is False and ("10" in ids) is False, (
        f"an older committed artifact already ran 09/10 ({sorted(ids)}), so the ledger row's deferral needs re-reading"
    )
