r"""PWRC-24: a witness that waits for wording the panel only prints on the other branch is refused.

D-747 (PWRC-23, #2907) fixed the key the read-back loop indexed, and the dispatch on the sha it landed at - run
52626149387, `line5-browser-witness.yml`, `sha=2c27d98cf459047926c84d116c3e655164ab2a0d`, captured
2026-12-29T22:37:53.394Z and finished 22:38:54.278Z - is the first execution of scenario 09 anywhere. It passed 01
through 08 and died at 09 with

    TIMEOUT waiting for repaired size notice: state={"noticeState":"ok","notice":"Replaced scheme
    “Element Witness Scheme” (revision 2)."} after 20000ms
        at .../project-website-v26.mjs:1151:23

The panel had succeeded; the wait was for the wrong sentence. `apps/web/src/workspace-project-website.ts:875-884`
paints `Saved scheme “X”.` when `result.data.created` is true and `Replaced scheme “X” (revision N).` when it is false,
and `src/construction_pm/project_website.py:1571-1611` sets that flag by looking the scheme up by *name*: scenario 08
created `Element Witness Scheme` (harness :1018), so the save at :1150 replaced it. The leg asked for the create arm
and timed out on a write the product had already made. Ten of the file's thirteen notice waits were weaker than that
rather than merely wrong - they waited on a prefix the panel reuses ("Saved", "Deleted", "Published") or on a word
("scheme") that seven sentences contain - so none of them could tell two arms of one ternary apart.

The repair names the branch at every one of the thirteen sites: `startsWith("Replaced scheme")` at :1151,
`startsWith("Saved scheme")` at the two create legs, `includes("and re-rendered its files")` at the three re-render
legs, `includes("and only its files")` at the site delete, and `startsWith("Published") && includes(" pages)")` at the
four publish legs - four distinct publish directories are typed in the file, so the backend answers `replaced: False`
for each. It also replaces an assumed step with a measurement pair, D-745's and D-747's rule: the revision the notice
announces is read off the notice and compared to the revision the listing keeps (:1156-:1160), with the old
`elementSchemeRevision + 1` kept as a cross-check rather than as the source of the expected value.

Fourteen legs, in the shape this family uses:

  L1 the sweep - thirteen waits, each selecting exactly one sentence from the set the notice strip can hold, in the
     noticeState that sentence is printed with; no wait left on a reused prefix;
  L2 the retired prefixes - `startsWith("Saved")`, `startsWith("Deleted")`, `startsWith("Published")`,
     `includes("scheme")` each shown to select more than one sentence, so L1 bites;
  L3 the bound - labels the panel paints elsewhere are not in the universe, both arms of both ternaries are, and the
     size equals the figure the pack's census log prints;
  L4 an invented wording selects nothing, and loosening a conjunct changes the selection;
  L5 the sentence the run painted is accepted by exactly one leg - the one the trace names - and by none of the
     pre-repair legs;
  L6 the click-to-handler chain, read out of the panel's own dispatch: each wait has to name a sentence printed by the
     handler the button it clicked calls, or a refusal that handler can raise, and it has to name the arm the action
     takes, derived from the name or directory in force at that line;
  L7 the backend's discriminators and revision arithmetic, so "revision 2" is read rather than assumed;
  L8 the thirteen shipped predicates executed in node against every rendered sentence, plus each ternary's two arms;
  L9 falsifiability - remove the replace arm from the panel's repertoire and the leg is left with nothing rather than
     sliding to a sibling; remove `(revision N)` from the wording and the harness's own parse assert fires;
  L10 the measurement pair exists and the arithmetic is only a cross-check;
  L11 the committed `witness.json` is that run, and the verdict step refused it;
  L12 the pack's census log and this recomputation agree, on committed bytes;
  L13 the pre-repair half needs history, so on this repo's shallow CI checkout it steps aside with its reason
     printed (.github/workflows/ci.yml:36, `actions/checkout@v7`, no `fetch-depth`);
  L14 the arithmetic that keeps ledger row 86 un-booked: scenario 09 has one record in the tree and it is red.
"""

import json
import pathlib
import re
import shutil
import subprocess

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
HARNESS = REPO / "apps" / "web" / "e2e" / "project-website-v26.mjs"
PANEL = REPO / "apps" / "web" / "src" / "workspace-project-website.ts"
API = REPO / "apps" / "web" / "src" / "project-website-api.ts"
BACKEND = REPO / "src" / "construction_pm" / "project_website.py"
PACK = REPO / "docs" / "workspace" / "evidence" / "line3-pwrc24-notice-branch-wording-2026-12-30"
REPORT = PACK / "witness.json"
CENSUS = PACK / "logs" / "notice-census.log"
VERDICT = PACK / "logs" / "verdict.log"
RUN = "52626149387"
LANDED = "2c27d98cf459047926c84d116c3e655164ab2a0d"  # the sha the witness ran on, which is where D-747 landed
BASE = "4ba52e7c5"  # origin/main this branch was cut from; the pre-repair harness is read from here
FAILING_SITE = 1151
FAILING_SCENARIO = "09"
SITES_BEFORE = 13
AMBIGUOUS_BEFORE = 10

SCENARIO = re.compile(r'await scenario\("(\d+)",')
NOTICE_START = re.compile(r"state\.notice\s*=\s*\{")
KIND = re.compile(r'kind:\s*"(ok|error)"')
TRIPLE = re.compile(r'([A-Za-z_][\w.]*)\s*\?\s*`([^`]+)`\s*:\s*`([^`]+)`', re.S)
BYCODE = re.compile(r'\b([A-Z][A-Z_]{5,})\s*:\s*\[\s*"([^"]+)",\s*"([^"]+)"', re.S)
HANDLER = re.compile(r"^  const (\w+) = async")
ACTION_CALL = re.compile(r'action === "([\w-]+)"\)\s*void (\w+)\(')
DATASET_CALL = re.compile(
    r'const (\w+) = target\.closest<HTMLElement>\("\[data-pw-([\w-]+)\]"\)\?\.dataset\.\w+;[\s\S]{0,220}?void (\w+)\(\1', re.S)
CLICK = re.compile(r'clickAction\(page, [`\']\[data-pw-([\w-]+)(?:=(["`])([^"`]*)\2)?\][`\']')


def _text(path):
    return path.read_text(encoding="utf-8").replace("\r\n", "\n")


def _english(lit):
    return bool(lit) and re.match(r"^[A-Z\u201c\"]", lit) is not None and "http" not in lit and "\\" not in lit


def _balanced(lines, start_line, start_col):
    depth = 0
    for i in range(start_line, len(lines)):
        j = start_col if i == start_line else 0
        while j < len(lines[i]):
            if lines[i][j] == "{":
                depth += 1
            elif lines[i][j] == "}":
                depth -= 1
                if depth == 0:
                    return i + 1
            j += 1
    return start_line + 1


def _skeleton(lit):
    return re.sub(r"\$\{[^}]*\}", "\u0001", lit)


def _render(lit):
    return _skeleton(lit).replace("\u0001", "X")


# ------------------------------------------------------------------ the sentences the notice strip can hold
def _panel_sentences():
    """One entry per English sentence each `state.notice = {...}` region of the panel can paint, tagged with the handler
    that owns the region and, for a ternary, with the condition and the arm it sits on."""
    lines = _text(PANEL).split("\n")
    spans = [(h.group(1), i + 1) for i, l in enumerate(lines) if (h := HANDLER.match(l))]
    out = []
    for i, line in enumerate(lines):
        for m in NOTICE_START.finditer(line):
            end = _balanced(lines, i, m.end() - 1)
            frag = "\n".join(lines[i:end])
            km = KIND.search(frag)
            state = km.group(1) if km else "?"
            owner = next((n for n, at in reversed(spans) if at <= i + 1), "?")
            triples = [t for t in TRIPLE.finditer(frag) if _english(t.group(2)) and _english(t.group(3))]
            if triples:
                t = triples[0]
                for arm, lit in ((True, t.group(2)), (False, t.group(3))):
                    out.append({"line": i + 1, "end": end, "src": "panel", "handler": owner, "state": state,
                                "cond": t.group(1), "arm": arm, "en": lit})
            else:
                for lit in [x for x in re.findall(r"`([^`]{4,140})`", frag) if _english(_skeleton(x))]:
                    out.append({"line": i + 1, "end": end, "src": "panel", "handler": owner, "state": state,
                                "cond": None, "arm": None, "en": lit})
                for lit in [x for x in re.findall(r'say\(\s*locale,\s*"([^"]{4,140})"', frag) if _english(x)]:
                    out.append({"line": i + 1, "end": end, "src": "panel", "handler": owner, "state": state,
                                "cond": None, "arm": None, "en": lit})
    return out


def _api_sentences():
    """What `websiteDirectoryProblem` and `websiteRefusalText` return. Those two are the only routes into the strip from
    the API module: `errorNotice` calls the second (panel :230) and every failure branch assigns its result, or the
    first, to `state.notice`."""
    text = _text(API)
    lines = text.split("\n")
    out = []
    start = next(i for i, l in enumerate(lines) if "export function websiteDirectoryProblem" in l)
    end = _balanced(lines, start, lines[start].index("{"))
    for lit in re.findall(r'return "([^"]{10,200})";', "\n".join(lines[start:end])):
        if _english(lit):
            out.append({"line": start + 1, "src": "api websiteDirectoryProblem", "state": "error", "cond": None,
                        "arm": None, "en": lit, "code": None})
    start = next(i for i, l in enumerate(lines) if "export function websiteRefusalText" in l)
    end = _balanced(lines, start, lines[start].index("{"))
    frag = "\n".join(lines[start:end])
    for code, en, _fa in BYCODE.findall(frag):
        if _english(en):
            out.append({"line": start + 1, "src": "api websiteRefusalText", "state": "error", "cond": None,
                        "arm": None, "en": en, "code": code})
    for lit in [x for x in re.findall(r"`([^`]{10,140})`", frag) if _english(_skeleton(x))]:
        out.append({"line": start + 1, "src": "api websiteRefusalText", "state": "error", "cond": None,
                    "arm": None, "en": lit, "code": "fallback"})
    return out


def _universe():
    return _panel_sentences() + _api_sentences()


# ------------------------------------------------------------------ the harness's waits
def _conjuncts(line):
    return re.findall(r'state\.notice\.(startsWith|includes)\("([^"]+)"\)', line)


def _predicate_src(line):
    """The predicate as shipped, cut by paren balance. String literals are skipped: `includes(" pages)")` carries a
    closing paren of its own, and counting it ends the cut one conjunct early."""
    at = line.index("(state) =>")
    i = at + len("(state) =>")
    depth = 0
    quote = ""
    while i < len(line):
        c = line[i]
        if quote:
            if c == "\\":
                i += 2
                continue
            if c == quote:
                quote = ""
        elif c in "\"'`":
            quote = c
        elif c == "(":
            depth += 1
        elif c == ")":
            if depth == 0:
                return line[at:i].rstrip()
            depth -= 1
        elif c == "," and depth == 0:
            return line[at:i].rstrip()
        i += 1
    raise AssertionError(f"unbalanced predicate: {line[:160]}")


def _click_before(lines, lineno):
    for j in range(lineno - 2, max(0, lineno - 26), -1):
        m = CLICK.search(lines[j])
        if m:
            return {"attr": m.group(1), "value": m.group(3) or "", "line": j + 1}
    return {"attr": "", "value": "", "line": 0}


def _dispatch():
    """The panel's own click routing: `data-pw-action="publish"` calls `publish`, `[data-pw-delete-site]` calls
    `deleteSite`. Read, not assumed, because the arm a wait may name follows from it."""
    panel = _text(PANEL)
    table = {}
    for action, handler in ACTION_CALL.findall(panel):
        table["action:" + action] = handler
    for _var, attr, handler in DATASET_CALL.findall(panel):
        table["attr:" + attr] = handler
    return table


def _handler_spans():
    """`const publish = async …` and friends, in order, so a notice region can be attributed to the handler that owns it."""
    lines = _text(PANEL).split("\n")
    found = [(h.group(1), i + 1) for i, l in enumerate(lines) if (h := HANDLER.match(l))]
    out = {}
    for n, (name, at) in enumerate(found):
        out[name] = (at, found[n + 1][1] - 1 if n + 1 < len(found) else len(lines))
    return out


def _sites(text, universe=None):
    uni = universe or _universe()
    lines = text.split("\n")
    marks = [(m.group(1), text[: m.start()].count("\n") + 1) for m in SCENARIO.finditer(text)]
    table = _dispatch()
    out = []
    for i, line in enumerate(lines, 1):
        if "waitForNotice(page," not in line or "async function" in line:
            continue
        owner = ""
        for sid, at in marks:
            if at <= i:
                owner = sid
        label = re.search(r',\s*"([^"]+)"\s*\)\s*;\s*$', line.strip())
        state = re.search(r'state\.noticeState === "(\w+)"', line)
        cs = _conjuncts(line)
        click = _click_before(lines, i)
        handler = table.get("action:" + click["value"] if click["attr"] == "action" else "attr:" + click["attr"], "")
        out.append({"line": i, "scenario": owner, "conjuncts": cs, "label": label.group(1) if label else "?",
                    "state": state.group(1) if state else "?", "src": _predicate_src(line), "click": click,
                    "handler": handler, "selected": [e for e in uni if _holds(e, cs)]})
    return out


def _holds(entry, conjuncts):
    t = _render(entry["en"])
    return all((t.startswith(lit) if how == "startsWith" else lit in t) for how, lit in conjuncts)


def _selects(conjuncts, universe=None):
    return [e for e in (universe or _universe()) if _holds(e, conjuncts)]


# ------------------------------------------------------------------------------------------- L1 the sweep
def test_every_notice_wait_selects_exactly_one_paintable_sentence():
    sites = _sites(_text(HARNESS))
    assert len(sites) == SITES_BEFORE, f"this unit reasoned over {SITES_BEFORE} waits; the file now has {len(sites)}"
    bad = [{"line": s["line"], "scenario": s["scenario"], "label": s["label"],
            "waits_for": [l for _h, l in s["conjuncts"]],
            "selects": [_render(e["en"])[:58] for e in s["selected"]]}
           for s in sites if len(s["selected"]) != 1]
    assert not bad, f"{len(bad)} of {len(sites)} waits do not name exactly one sentence the strip can hold: {bad}"
    wrong_state = [{"line": s["line"], "label": s["label"], "asks": s["state"],
                    "printed_with": s["selected"][0]["state"]} for s in sites
                   if s["selected"][0]["state"] != s["state"]]
    assert not wrong_state, f"a wait asks for the wrong noticeState for the sentence it names: {wrong_state}"


def test_no_wait_is_left_on_a_prefix_the_panel_reuses():
    sites = _sites(_text(HARNESS))
    reused = [s["line"] for s in sites if len(s["conjuncts"]) == 1 and s["conjuncts"][0][1] in ("Saved", "Deleted",
              "Published", "scheme")]
    assert reused == [], f"these waits still name only a prefix the panel prints from two branches: {reused}"
    publish_arms = [s["line"] for s in sites if "Published" in " ".join(l for _h, l in s["conjuncts"])]
    assert len(publish_arms) == 4 and all(len([c for c in s["conjuncts"]]) == 2 for s in sites if s["line"] in publish_arms), (
        f"the four publish waits are expected to carry an arm-naming conjunct each: {publish_arms}")


# --------------------------------------------------------------------------------- L2 the retired prefixes
@pytest.mark.parametrize("how,lit", [("startsWith", "Saved"), ("startsWith", "Deleted"),
                                     ("startsWith", "Published"), ("includes", "scheme")])
def test_the_prefixes_this_unit_retired_select_more_than_one_sentence(how, lit):
    got = _selects([(how, lit)])
    assert len(got) > 1, (
        f"{how}({lit!r}) selects {len(got)} sentence(s); the premise of this unit is that the panel reuses that prefix: "
        f"{[_render(e['en'])[:56] for e in got]}")
    assert len({e.get("handler") for e in got}) > 1 or len({(e.get("cond"), e.get("arm")) for e in got}) > 1 or len({e["src"] for e in got}) > 1, (
        f"{how}({lit!r}) matches several sentences but all from one place, so a prefix this short was never the defect")


def _census_figure(probe):
    """A number off the pack's census log, so the gate and the instrument share one figure without either copying it."""
    log = CENSUS.read_text(encoding="utf-8")
    m = re.search(re.escape(probe) + r"(\d+)", log)
    assert m, f"the pack's census log no longer prints a figure after {probe!r}"
    return int(m.group(1))


# --------------------------------------------------------------------------------- L3 the universe is bounded
def test_the_universe_holds_only_sentences_the_notice_strip_can_paint():
    uni = _universe()
    painted = [_render(e["en"]) for e in uni]
    panel = _text(PANEL)
    for label in ("Display Properties", "No project web site has been published yet.", "Save changes and republish"):
        assert label in panel, f"the control {label!r} is no longer in the panel, so it proves nothing here"
        assert not any(label in p for p in painted), (
            f"{label!r} is painted somewhere the notice strip never shows it, yet it is in the universe - the bound is "
            f"no longer structural")
    arms = {(e["cond"], e["arm"]) for e in uni if e["cond"]}
    assert arms == {("result.data.replaced", True), ("result.data.replaced", False),
                    ("result.data.created", True), ("result.data.created", False)}, (
        f"what makes a prefix ambiguous is that both arms of each ternary are reachable: {sorted(arms, key=str)}")
    assert len(uni) == _census_figure("sentences in the universe: "), (
        f"the pack's census printed one size, the tree now yields {len(uni)}: {[_render(e['en'])[:40] for e in uni]}")


# --------------------------------------------------------------------------------- L4 not an oracle
def test_a_wording_the_panel_never_prints_selects_nothing():
    assert _selects([("startsWith", "Saved scheme successfully")]) == []
    assert _selects([("includes", "was replaced")]) == []
    whole = _selects([("startsWith", "Published"), ("includes", " pages)")])
    halves = [_selects([c]) for c in [("startsWith", "Published"), ("includes", " pages)")]]
    assert len(whole) == 1 and max(len(h) for h in halves) > 1, (
        "the arm-naming conjunct does no work: one conjunct alone already isolates the sentence, so the pair is "
        f"decoration: {[[_render(e['en'])[:44] for e in h] for h in halves]}")
    assert len(_selects([("startsWith", "Replaced scheme “")])) == 1, (
        "the shipped arm is not the only sentence beginning this way, so :1151 would slide")
    assert len(_selects([("startsWith", "Saved scheme")])) == 1, (
        "the retired pin at :1151 named exactly one sentence too - uniqueness alone is not the defect this unit fixes")


# --------------------------------------------------------------------------------- L5 the painted sentence
def _report():
    return json.loads(REPORT.read_text(encoding="utf-8"))


def _failure():
    bad = [s for s in _report()["scenarios"] if s.get("status") != "pass"]
    assert len(bad) == 1, [s.get("status") for s in _report()["scenarios"]]
    return bad[0]["error"]


def _painted():
    m = re.search(r'notice="([^"]+)"', _failure())
    assert m, f"the artifact's timeout text carries no painted notice: {_failure()[:300]}"
    return m.group(1)


def test_the_sentence_the_run_painted_is_selected_by_exactly_one_leg():
    painted = _painted()
    hit = [s["line"] for s in _sites(_text(HARNESS)) if _holds({"en": painted}, s["conjuncts"])]
    assert hit == [FAILING_SITE], (
        f"the run painted {painted!r}; {len(hit)} legs in the repaired file accept it ({hit}), and the repair is only "
        f"worth anything if exactly the leg that performs that write does")
    arm = _selects([("startsWith", "Replaced scheme")])
    assert [e["cond"] for e in arm] == ["result.data.created"] and arm[0]["arm"] is False, arm
    shape = re.escape(_skeleton(arm[0]["en"])).replace("\x01", ".*")
    assert re.fullmatch(shape, painted), (
        f"the panel painted {painted!r}, which is not the shipped arm {_render(arm[0]['en'])!r} with its holes filled")


def test_the_pre_repair_leg_could_not_have_been_satisfied_by_that_run():
    assert _holds({"en": _painted()}, [("startsWith", "Saved scheme")]) is False
    retired = _selects([("startsWith", "Saved scheme")])
    assert [e["arm"] for e in retired] == [True], f"the retired wording is not the create arm: {retired}"
    assert retired[0]["handler"] == "saveScheme", retired
    assert re.search(r"project-website-v26\.mjs:%d:\d+" % FAILING_SITE, _failure())


# --------------------------------------------------------------------------------- L6 click to handler to arm
def test_each_wait_names_a_sentence_the_handler_its_click_calls_can_paint():
    sites = _sites(_text(HARNESS))
    for s in sites:
        assert s["handler"], f"the wait at :{s['line']} ({s['label']}) follows no click the panel routes: {s['click']}"
        if s["state"] == "ok":
            owners = {e["handler"] for e in s["selected"]}
            assert owners == {s["handler"]}, (
                f"the wait at :{s['line']} clicks {s['click']['attr']}={s['click']['value']!r}, which the panel routes "
                f"to {s['handler']}(), but it names a sentence printed by {sorted(owners)}")
        else:
            spans = _handler_spans()
            lo, hi = spans[s["handler"]]
            body = "\n".join(_text(PANEL).split("\n")[lo - 1:hi])
            assert "errorNotice(" in body or "websiteRefusalText(" in body or "websiteDirectoryProblem(" in body, (
                f"the wait at :{s['line']} expects a refusal, but {s['handler']}() never assigns one")


def test_a_repeated_write_of_one_name_has_to_pin_the_arm_the_backend_answers():
    """The rule scenario 09 broke, derived rather than asserted: which scheme name or publish directory is in force at
    each write, whether an earlier write in this run already used it, and which arm of the panel's ternary that makes."""
    text = _text(HARNESS)
    schemes = dict(re.findall(r'const\s+(SCHEME_NAME|ELEMENT_SCHEME_NAME)\s*=\s*"([^"]+)"', text))
    dirs = dict(re.findall(r'const\s+(\w*SITE_DIRECTORY)\s*=\s*"([^"]+)"', text))
    assert len(schemes) == 2 and len(dirs) == 4, (schemes, dirs)

    def where(match):
        return text[: match.start()].count("\n") + 1

    typed = ([(where(m), "scheme", schemes.get(m.group(1), m.group(1)))
              for m in re.finditer(r'\[data-pw-scheme-field="name"\]\',\s*([A-Za-z_$][\w$]*)\)', text)]
             + [(where(m), "dir", dirs.get(m.group(1), m.group(1)))
                for m in re.finditer(r'\[data-pw-field="directory"\]\',\s*([A-Za-z_$][\w$]*)\)', text)])
    assert len(typed) == 6, f"expected two scheme names and four directories typed by constant: {sorted(typed)}"
    sites = _sites(text)

    def in_force(kind, before):
        got = [v for a, k, v in typed if k == kind and a < before]
        assert got, f"nothing is typed into the {kind} field before line {before}"
        return got[-1]

    checked = 0
    for s in sites:
        if s["handler"] not in ("saveScheme", "publish") or s["state"] != "ok":
            continue
        checked += 1
        scheme = s["handler"] == "saveScheme"
        cond = "result.data.created" if scheme else "result.data.replaced"
        name = in_force("scheme" if scheme else "dir", s["click"]["line"])
        earlier = [o for o in sites if o["handler"] == s["handler"] and o["state"] == "ok" and o["line"] < s["line"]
                   and in_force("scheme" if scheme else "dir", o["click"]["line"]) == name]
        first_time = not earlier
        arm = s["selected"][0]
        assert arm["cond"] == cond, f"the wait at :{s['line']} names a sentence that does not turn on {cond}: {arm}"
        expect = first_time if scheme else not first_time
        assert arm["arm"] is expect, (
            f"the wait at :{s['line']} writes {name!r}, which "
            + (f"the leg at :{earlier[0]['line']} already wrote" if earlier else "no earlier leg has written")
            + f"; project_website.py answers {cond}={str(expect).lower()} for it, but the leg waits on "
              f"{_render(arm['en'])!r}")
    assert checked == 7, (
        f"the waits that sit on a ternary arm are the four publish legs and the three that save a scheme by name; "
        f"this file has {checked}: {[s['line'] for s in sites if s['handler'] in ('saveScheme', 'publish') and s['state'] == 'ok']}")


def test_the_four_publish_legs_type_four_directories_so_the_replaced_arm_is_unreachable():
    text = _text(HARNESS)
    consts = dict(re.findall(r'const\s+(\w*SITE_DIRECTORY)\s*=\s*"([^"]+)"', text))
    assert len(consts) == 4 and len(set(consts.values())) == 4, f"the publish legs need distinct directories: {consts}"
    typed = [(text[: m.start()].count("\n") + 1, m.group(1))
             for m in re.finditer(r'\[data-pw-field="directory"\]\',\s*([A-Za-z_$][\w$]*)\)', text)]
    pubs = [s for s in _sites(text) if s["handler"] == "publish"]
    assert len(pubs) == 4, f"the publish waits moved: {[s['line'] for s in pubs]}"
    used = {}
    for s in pubs:
        near = [v for at, v in typed if 0 <= s["click"]["line"] - at <= 30]
        assert near, f"nothing is typed into the directory field before the wait at :{s['line']}"
        used.setdefault(near[-1], []).append(s["line"])
    assert len(used) == 4, f"two publish legs share a directory, so one of them must expect the replaced arm: {used}"
    assert all(len(v) == 1 for v in used.values()), used


# --------------------------------------------------------------------------------- L7 the backend's word
def test_the_backend_names_the_flags_and_the_revision_step_the_legs_rely_on():
    src = _text(BACKEND)
    assert re.search(r"existing = self\._register\.find_scheme_by_name\(tenant_id, name\)", src), (
        "save_scheme no longer decides `created` by name, so the arm rule this gate enforces is ungrounded")
    assert re.search(r"existing = self\._register\.find_by_directory\(context\.tenant_id, context\.project_id, directory\)", src), (
        "publish no longer decides `replaced` by directory, so the four-directory argument is ungrounded")
    assert '"created": False' in src and '"created": True' in src
    assert '"replaced": True' in src and '"replaced": False' in src
    assert re.search(r"revision=existing\.revision \+ 1", src), (
        "the step this unit reads off the notice is no longer the step the store takes")
    assert src.count("revision=1") >= 2, "neither create path still starts a scheme at revision 1"
    assert _render(_painted()).endswith("(revision 2)."), (
        f"the notice this run painted no longer carries the revision the arithmetic predicts: {_painted()!r}")


# --------------------------------------------------------------------------------- L8 execution in node
def _node(tmp_path, script_name, body, args):
    """Run a driver in node against the committed sources. Skips rather than substitutes: the predicates in the harness
    are JavaScript, and a Python re-implementation of `startsWith` would only prove that Python has `startswith`."""
    if shutil.which("node") is None:
        pytest.skip("the shipped predicates are JavaScript, and only node can run them")
    driver = pathlib.Path(tmp_path) / script_name
    driver.write_text(body, encoding="utf-8")
    done = subprocess.run(["node", str(driver)] + args, cwd=str(tmp_path), capture_output=True, text=True,
                          encoding="utf-8", timeout=180)
    assert done.returncode == 0, f"the driver died: {done.stderr[-1200:]}"
    return json.loads(done.stdout.strip().splitlines()[-1])


DRIVER = """
const sentences = JSON.parse(process.argv[2]);
const preds = JSON.parse(process.argv[3]);
const out = [];
for (const [i, src] of preds.entries()) {
  const f = new Function("state", "return (" + src + ")(state);");
  const hits = [];
  for (const [j, s] of sentences.entries()) {
    let v = false;
    try { v = Boolean(f({noticeState: s.state, notice: s.text})); } catch (e) { v = "THREW:" + e.message; }
    if (typeof v === "string") out.push({i, err: v, sentence: s.text});
    else if (v) hits.push(j);
  }
  out.push({i, hits});
}
process.stdout.write(JSON.stringify(out) + "\\n");
"""


def test_the_shipped_predicates_are_executed_against_every_rendered_sentence(tmp_path):
    uni = _universe()
    sites = _sites(_text(HARNESS))
    painted = _painted()
    sentences = [{"state": e["state"], "text": _render(e["en"])} for e in uni]
    sentences.append({"state": "ok", "text": painted, "real": True})
    real = len(sentences) - 1
    rows = _node(tmp_path, "pwrc24-driver.mjs", DRIVER,
                 [json.dumps(sentences, ensure_ascii=False),
                  json.dumps([s["src"] for s in sites], ensure_ascii=False)])
    threw = [r for r in rows if "err" in r]
    assert not threw, f"a shipped predicate throws on a paintable sentence: {threw[:3]}"
    for r in rows:
        site = sites[r["i"]]
        hits = [h for h in r["hits"] if h != real]
        accepts_real = real in r["hits"]
        assert len(hits) == 1, (
            f"the predicate at :{site['line']} ({site['label']}) accepts {len(hits)} of the {len(uni)} sentences the "
            f"panel can paint: {[sentences[h]['text'][:56] for h in r['hits']]}")
        if site["line"] == FAILING_SITE:
            assert accepts_real, (
                f"the repaired leg does not accept the sentence the run painted: {painted!r} vs {sentences[hits[0]]['text']!r}")
        else:
            assert not accepts_real, (
                f":{site['line']} accepts the run's own notice, which belongs to the leg at :{FAILING_SITE}")
        assert sentences[hits[0]]["state"] == site["state"]
        assert _selects(site["conjuncts"])[0]["en"] == uni[hits[0]]["en"], (
            f"node and this file disagree about what :{site['line']} selects: {sentences[hits[0]]['text']!r}")


SIBLING_DRIVER = """
const arms = JSON.parse(process.argv[2]);
const preds = JSON.parse(process.argv[3]);
const out = [];
for (const src of preds) {
  const f = new Function("state", "return (" + src + ")(state);");
  out.push(arms.map((a) => Boolean(f({noticeState: a.state, notice: a.text}))));
}
process.stdout.write(JSON.stringify(out) + "\\n");
"""


def test_each_ternary_leg_accepts_its_own_arm_and_refuses_the_sibling(tmp_path):
    sites = _sites(_text(HARNESS))
    ternary = [s for s in sites if s["selected"] and s["selected"][0]["cond"]]
    assert len(ternary) == 7, (
        f"seven of the thirteen waits sit on a ternary arm (four publish, three save-scheme): {[s['line'] for s in ternary]}")
    for cond in ("result.data.created", "result.data.replaced"):
        arms = [e for e in _universe() if e["cond"] == cond]
        assert len(arms) == 2, arms
        sentences = [{"state": "ok", "text": _render(a["en"])} for a in arms]
        rows = _node(tmp_path, "pwrc24-siblings.mjs", SIBLING_DRIVER,
                     [json.dumps(sentences, ensure_ascii=False),
                      json.dumps([s["src"] for s in ternary if s["selected"][0]["cond"] == cond], ensure_ascii=False)])
        for row, site in zip(rows, [s for s in ternary if s["selected"][0]["cond"] == cond]):
            picks_true = site["selected"][0]["arm"] is True
            assert row.count(True) == 1, (
                f"the wait at :{site['line']} answers {row} to the two `{cond}` arms: {sentences}")
            assert row[0 if picks_true else 1] is True, (
                f"the wait at :{site['line']} accepts the wrong `{cond}` arm: {row} over {sentences}")


# --------------------------------------------------------------------------------- L9 falsifiability
def test_a_panel_that_rewords_the_notice_leaves_the_leg_with_nothing_to_wait_for():
    uni = _universe()
    replace_arm = [e for e in uni if e["cond"] == "result.data.created" and e["arm"] is False]
    assert len(replace_arm) == 1, replace_arm
    kept = [e for e in uni if e is not replace_arm[0]]
    assert len(kept) == len(uni) - 1
    site = [s for s in _sites(_text(HARNESS), kept) if s["line"] == FAILING_SITE][0]
    assert site["selected"] == [], (
        "with the replace sentence gone from the panel the leg still selects a sentence, which is the silent slide "
        "this unit exists to prevent")
    ok_legs = [s for s in _sites(_text(HARNESS)) if s["state"] == "ok"]
    other = [s for s in _sites(_text(HARNESS), kept) if s["state"] == "ok" and s["selected"]]
    assert len(other) == len(ok_legs) - 1, (
        f"removing one sentence stranded {len(ok_legs) - len(other)} of the {len(ok_legs)} success legs, not just the "
        f"one that waits for it: {[s['line'] for s in ok_legs if not s['selected']]}")


def test_a_notice_without_a_revision_number_fails_the_harness_parse():
    text = _text(HARNESS)
    m = re.search(r"\.notice\.match\(/([^/]+)/", text)
    assert m, "the harness no longer reads the revision off the notice with a regex literal"
    src = m.group(1)
    assert src.startswith("\\(") and "(\\d+)" in src and src.endswith("\\)"), (
        f"the shipped expression no longer anchors on the escaped parenthetical: {src!r}")
    rx = re.compile(src.replace("\\(", "(").replace("\\)", ")"))
    assert rx.search(_painted()), f"the shipped regex misses the notice the run recorded: {_painted()!r}"
    assert rx.search("Replaced scheme “Element Witness Scheme”.") is None, (
        "the shipped regex matches a notice that carries no revision, so the parse assert could never fire")


# --------------------------------------------------------------------------------- L10 the measurement pair
def test_the_revision_is_measured_twice_and_the_arithmetic_is_only_a_cross_check():
    text = _text(HARNESS)
    assert "const announced = Number(" in text, "the notice's own revision is no longer read"
    assert "announced === finalScheme?.revision" in text, "the two measurements are no longer compared to each other"
    assert "the replace notice carries no revision to compare against" in text, "the parse has no guard of its own"
    stepped = [l.strip() for l in text.split("\n") if "elementSchemeRevision + 1" in l]
    assert len(stepped) == 1 and "finalScheme?.revision" in stepped[0], (
        f"the assumed step is back in the driver's seat: {stepped}")
    for probe in ("announced", "finalScheme"):
        assert len(re.findall(r"\b%s\b" % probe, text)) >= 3, f"{probe} is declared and barely used"


# --------------------------------------------------------------------------------- L11 the artifact
def test_the_committed_report_is_the_run_this_unit_is_cut_for():
    d = _report()
    assert d["gitHead"] == LANDED and d["testedCodeSha"] == LANDED, (d["gitHead"], d["testedCodeSha"])
    assert d["status"] == "failed" and d["passed"] == 8 and d["failed"] == 1
    assert [s["id"] for s in d["scenarios"]] == [f"{n:02d}" for n in range(1, 10)]
    assert [s["status"] for s in d["scenarios"]] == ["pass"] * 8 + ["fail"]
    assert d["exceptions"] == [] and d["consoleErrors"] == [] and d["apiFailures"] == []
    assert len(d["screenshots"]) == 8, d["screenshots"]
    err = _failure()
    assert "TIMEOUT waiting for repaired size notice" in err, err[:200]
    assert re.search(r"project-website-v26\.mjs:%d:\d+" % FAILING_SITE, err)
    assert _render(_painted()) == "Replaced scheme “Element Witness Scheme” (revision 2)."
    v = VERDICT.read_text(encoding="utf-8")
    assert "VERDICT refused red=1 of 1 reports" in v, v[-400:]
    assert RUN in v or RUN in CENSUS.read_text(encoding="utf-8"), "the pack must name the run it records"


# --------------------------------------------------------------------------------- L12 the pack's figures
def test_the_census_in_the_pack_matches_this_recomputation():
    log = CENSUS.read_text(encoding="utf-8")
    for probe in ("sites before: 13 | after: 13", "conjunct sets after that name more than one: []",
                  "conjunct sets after that name none: []", "conjunct sets before that named more than one: "):
        assert probe in log, f"the committed census no longer prints {probe!r}"
    assert _census_figure("conjunct sets before that named more than one: ") == AMBIGUOUS_BEFORE, (
        f"the pack's census counted {AMBIGUOUS_BEFORE} ambiguous waits before the repair")
    assert _census_figure("sentences in the universe: ") == len(_universe()), (
        "the instrument and this recomputation build different sentence sets out of the same committed blobs")
    assert len(_sites(_text(HARNESS))) == SITES_BEFORE


# --------------------------------------------------------------------------------- L13 the history regime
def test_the_pre_repair_half_is_measured_where_history_exists():
    # PWRC-23's L7 measured this regime on the runner: `.github/workflows/ci.yml:36` checks out with
    # `actions/checkout@v7` and no `fetch-depth`, so a runner holds one commit and cannot show the blob this leg reads.
    # The committed census (L12) carries the same figures for CI; only the recomputation needs history, so that is what
    # steps aside, with the reason printed instead of a silent pass.
    shallow = subprocess.run(["git", "rev-parse", "--is-shallow-repository"], cwd=str(REPO),
                             capture_output=True, text=True).stdout.strip()
    assert shallow in ("true", "false"), f"`git rev-parse --is-shallow-repository` answered {shallow!r}"
    if shallow == "true":
        pytest.skip("no-history: this checkout holds one commit, so the pre-repair blob is not readable here; "
                    "logs/notice-census.log in this unit's pack carries the figures this leg would print")
    started = subprocess.run(["git", "show", f"{BASE}:apps/web/e2e/project-website-v26.mjs"], cwd=str(REPO),
                             capture_output=True, text=True, encoding="utf-8")
    assert started.returncode == 0, started.stderr[:200]
    before = started.stdout.replace("\r\n", "\n")
    sites = _sites(before)
    assert len(sites) == SITES_BEFORE, f"the base blob has {len(sites)} waits, not the {SITES_BEFORE} this unit read"
    ambiguous = [s["line"] for s in sites if len(s["selected"]) != 1]
    assert len(ambiguous) == AMBIGUOUS_BEFORE, (
        f"the pre-repair file named one sentence at {SITES_BEFORE - len(ambiguous)} sites, not "
        f"{SITES_BEFORE - AMBIGUOUS_BEFORE}: {ambiguous}")
    assert [s for s in sites if not s["selected"]] == [], "a pre-repair wait matched nothing at all"
    died = [s for s in sites if s["line"] == FAILING_SITE][0]
    assert died["conjuncts"] == [("startsWith", "Saved scheme")], died["conjuncts"]
    assert died["selected"][0]["arm"] is True
    assert _holds({"en": _painted()}, died["conjuncts"]) is False


# --------------------------------------------------------------------------------- L14 the ledger arithmetic
def test_scenario_nine_has_one_record_in_the_tree_and_it_is_red():
    declared = [m.group(1) for m in SCENARIO.finditer(_text(HARNESS))]
    assert declared == [f"{n:02d}" for n in range(1, 11)], declared
    records = {}
    for pack in REPO.glob("docs/workspace/evidence/*/witness.json"):
        if pack.parent.name == PACK.name:
            continue
        data = json.loads(pack.read_text(encoding="utf-8"))
        for s in data.get("scenarios", []):
            records.setdefault(str(s.get("id")), []).append(
                (pack.parent.name, s.get("status"), str(data.get("gitHead"))[:10]))
    assert FAILING_SCENARIO not in records, (
        f"an earlier artifact already ran scenario 09 ({records.get(FAILING_SCENARIO)}), so the deferral this gate "
        f"protects needs re-reading")
    assert records.get("08"), "scenario 08 has no record anywhere, which contradicts the run this unit is built on"
    assert _report()["status"] != "passed", "a green artifact here would end the two-step sequence D-734 set"
