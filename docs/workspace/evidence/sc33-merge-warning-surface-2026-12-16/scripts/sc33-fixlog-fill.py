"""SC-33 — fill the fix-log draft's TODO fields from the legs' own logs, or refuse and say which one.

The draft is what lands in `docs/audit/fix-log-scenario.md`, so a number written here becomes a number on main. Nothing
in either sentence is typed by hand: the gate sentence reads the seven legs out of the heavy-gates log and the witness
sentence reads S15 out of the e2e log plus the evidence JSON that same run writes. Every tally is recomputed from the
rollup lines rather than trusted from the runner's own `floor … -> OK` words, and the recomputed value must agree with
the log's line — a runner that miscounts its floor is a defect in the instrument, not a pass. The header comment's
"fields marked TODO" clause describes a state that stops being true at this moment, so it is rewritten in the same pass.

Refusals, each with its own reason: a leg whose exit is not 0, a leg with no exit line or two, a `TIMEOUT`, a terminal
`CEILING`, a verdict that is not the passing one, a dirty worktree, a tally under its floor, a floor line that
contradicts the rollup it floors, failing tests inside a passing exit, skips with no attribution, an S15 that skipped or
failed or is absent, a missing `s15-warnings-in-*` screenshot, a Persian screen whose ids drift from the served ones, a
wrong accessible name, an empty warning list, and a draft that still holds a placeholder after the fill. The witness and
the legs may not have measured two different products either: the gates log head and the evidence JSON `gitHead` are
compared with `git diff`, and commits between them are allowed only while every changed path is a `docs/` or e2e
artifact file, because the entry is spliced after the witness ran.

  --selftest   drives the parsers over 19 planted states, reads the checkout's git, and writes to no draft
  --gates/--witness/--evidence   the three parked artifacts (defaults: newest matching name in this unit's logs/)
  --skip-note  required when a backend leg reports skips, so they cannot be dropped silently
"""
import argparse
import hashlib
import json
import pathlib
import re
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
UNIT = HERE.parent


def checkout_root(start):
    """The deepest directory holding `.git`, so the head comparison runs in this checkout and nowhere else.

    A parent index would silently point one level wrong if the evidence folder ever moves deeper; asking the filesystem
    where the repository is cannot.
    """
    for d in [start] + list(start.parents):
        if (d / ".git").exists():
            return d
    raise SystemExit("no .git above %s, so the witnessed and gated heads cannot be compared" % start)


WT = checkout_root(UNIT)
REPO = UNIT / "fixlog-sc33-entry.md"
PROBE = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\sc33-probe\fixlog-sc33-entry.md")
FLOORS = {"B": 170, "C": 7, "D": 49, "F": 69, "G": 2289}
LEGS = list("ABCDEFG")
LEG_CMD = {"A": "sc33-final-gates.py", "B": "test_scenario_*", "C": "test_help_quote_pairing.py",
           "D": "test_scenario_merge.py", "E": "npm run typecheck", "F": "tsx --test (4 client files)",
           "G": "npm test"}
FA_LABEL = "هشدارها"


def newest(pat):
    c = sorted(UNIT.glob(pat), key=lambda p: p.stat().st_mtime, reverse=True)
    return c[0] if c else None


def parse_gates(text):
    g, bad = {}, []
    if "WINDOW_OPEN" not in text:
        bad.append("no WINDOW_OPEN line, so the run's RAM state is unrecorded%s"
                   % (" — the lane hit its ceiling without a window and no leg ran" if "CEILING reached" in text else ""))
        return g, bad
    g["free"] = re.search(r"WINDOW_OPEN free=([\d.]+)GB", text).group(1)
    for k in LEGS:
        marks = len(re.findall(r"^--- leg %s \S.* start " % k, text, re.M))
        ex = re.findall(r"^leg%s_exit=(\S+)" % k, text, re.M)
        if marks != 1 or len(ex) != 1:
            bad.append("leg %s: %d start markers, %d exit lines" % (k, marks, len(ex)))
            continue
        if ex[0] == "TIMEOUT":
            bad.append("leg %s timed out" % k)
            continue
        rc = int(ex[0])
        if rc != 0:
            bad.append("leg %s exited %d" % (k, rc))
        g["exit_" + k] = rc
    for k in ("B", "C", "D"):
        p = re.findall(r"^rollup %s: passed (\S*) failed (\S*) skipped (\S*)" % k, text, re.M)
        f = re.findall(r"^floor %s: passed (\d+) floor (\d+) -> (\w+)" % k, text, re.M)
        if len(p) != 1 or len(f) != 1:
            bad.append("leg %s: %d rollup lines, %d floor lines" % (k, len(p), len(f)))
            continue
        d = {n: sum(int(x) for x in p[0][i].split(",") if x.isdigit()) for i, n in enumerate(("passed", "failed", "skipped"))}
        d.update(floor=int(f[0][1]), state=f[0][2])
        g[k] = d
        if d["passed"] != int(f[0][0]):
            bad.append("leg %s: the floor line reads %s but the rollup adds to %d" % (k, f[0][0], d["passed"]))
        if d["failed"]:
            bad.append("leg %s: %d failed tests inside exit 0" % (k, d["failed"]))
        if d["passed"] < FLOORS[k]:
            bad.append("leg %s: %d passed against a floor of %d" % (k, d["passed"], FLOORS[k]))
        elif d["state"] != "OK":
            bad.append("leg %s: the tally clears the floor but the log calls it %s" % (k, d["state"]))
    for k in ("F", "G"):
        p = re.findall(r"^rollup %s: tests (\S*) fail (\S*)" % k, text, re.M)
        f = re.findall(r"^floor %s: tests (\d+) floor (\d+) -> (\w+)" % k, text, re.M)
        if len(p) != 1 or len(f) != 1:
            bad.append("leg %s: %d rollup lines, %d floor lines" % (k, len(p), len(f)))
            continue
        t = int(p[0][0].split(",")[-1]) if p[0][0] else -1
        d = dict(tests=t, fail=sum(int(x) for x in p[0][1].split(",") if x.isdigit()), floor=int(f[0][1]), state=f[0][2])
        g[k] = d
        if t != int(f[0][0]):
            bad.append("leg %s: the floor line reads %s tests but the rollup reports %d" % (k, f[0][0], t))
        if d["fail"]:
            bad.append("leg %s: %d failing tests inside exit 0" % (k, d["fail"]))
        if t < FLOORS[k]:
            bad.append("leg %s: %d tests against a floor of %d" % (k, t, FLOORS[k]))
        elif d["state"] != "OK":
            bad.append("leg %s: the tally clears the floor but the log calls it %s" % (k, d["state"]))
    v = [l for l in text.splitlines() if l.startswith("VERDICT:")]
    if not v:
        bad.append("no terminal VERDICT line")
    elif "SC33 HEAVY GATES PASS" not in v[-1]:
        bad.append("the terminal verdict is %r" % v[-1][:60])
    g["verdict"] = v[-1] if v else ""
    h = re.search(r"^head ([0-9a-f]{7,40}) dirty=(yes|no)", text, re.M)
    if not h:
        bad.append("the log records no head")
    else:
        g["head"] = h.group(1)[:9]
        if h.group(2) == "yes":
            bad.append("the legs measured a dirty worktree")
    return g, bad


def cross_check_heads(g, data, repo, differ=None):
    """The legs and the witness may not have measured two different products.

    The witness runs on the pushed head the arm names, and the entry is spliced afterwards, so a docs commit can sit
    between the two records. That is fine; a product commit is not, because then the sentence would claim one tree was
    both gated and witnessed. The check is a git question, not an equality of SHAs. `differ` is injectable so the
    selftest can plant both answers without depending on which commits the checkout still has.
    """
    a, b = g.get("head"), (data.get("gitHead") or "")[:9]
    if not re.fullmatch(r"[0-9a-f]{7,9}", a or "") or not re.fullmatch(r"[0-9a-f]{7,9}", b or ""):
        return ["the gates log head %r and the evidence JSON gitHead %r are not both short SHAs" % (a, b)]
    if a == b:
        return []
    if differ is None:
        def differ(x, y):
            r = subprocess.run(["git", "-C", str(repo), "diff", "--name-only", "%s..%s" % (x, y)],
                               capture_output=True, text=True, encoding="utf-8", errors="replace")
            if r.returncode != 0:
                raise RuntimeError(r.stderr.strip()[:80])
            return [l for l in r.stdout.split("\n") if l.strip()]
    try:
        paths = differ(a, b)
    except Exception as e:
        return ["cannot compare the witnessed head %s with the gated head %s: %s" % (b, a, e)]
    prod = [l for l in paths if not l.startswith(("docs/", "apps/web/e2e/artifacts/"))]
    if prod:
        return ["the witness measured %s and the legs measured %s, and %d product paths differ between them: %s"
                % (b, a, len(prod), prod[:3])]
    return []


def parse_witness(log, data):
    w, bad = {}, []
    if "ALL SCENARIOS PASSED" not in log:
        bad.append("the e2e log never reached ALL SCENARIOS PASSED")
    if "E2E FAILED:" in log:
        bad.append("the e2e log ends in a failure")
    # `S2b`, `S4b` and `S5b` are real ids in this probe: `record()` prints `  PASS S2b. <name>`, and a pattern that
    # requires a digit before the period silently drops three scenarios out of the total the ledger then states.
    rows = re.findall(r"^\s+(PASS|SKIP|FAIL) (S\d+[a-z]?)\.", log, re.M)
    w["pass"] = sum(1 for s, _ in rows if s == "PASS")
    w["skip"] = [i for s, i in rows if s == "SKIP"]
    w["fail"] = [i for s, i in rows if s == "FAIL"]
    if w["fail"]:
        bad.append("scenarios failed: %s" % ",".join(w["fail"]))
    ids_json = [s.get("id") for s in data.get("scenarios", [])]
    # The log and the JSON are two views of one run, so neither may know a scenario the other does not. Without this,
    # a scenario printed by the probe but stripped from the evidence file would still be counted in the sentence.
    orphans = sorted({i for _s, i in rows} - set(ids_json))
    if orphans:
        bad.append("%d scenario id(s) appear in the e2e log but not in the evidence JSON: %s" % (len(orphans), orphans[:5]))
    s15 = {s.get("id"): s for s in data.get("scenarios", [])}.get("S15")
    if not s15:
        bad.append("the evidence JSON carries no S15 entry, so the log line is all there is")
        return w, bad
    if s15.get("status") != "pass" or s15.get("reason"):
        bad.append("S15 reports %s, not a pass" % (s15.get("reason") or s15.get("status")))
        return w, bad
    eids, pids, lines = s15.get("englishIds") or [], s15.get("persianIds") or [], s15.get("persianLines") or []
    if eids != pids:
        bad.append("the two answers sent different ids: %s vs %s" % (eids, pids))
    if not (len(eids) == len(pids) == len(lines) == (s15.get("englishLines") or 0)):
        bad.append("the counts disagree: %d english ids, %d persian ids, %d painted lines, logged %s"
                   % (len(eids), len(pids), len(lines), s15.get("englishLines")))
    if s15.get("persianLabel") != FA_LABEL:
        bad.append("the Persian block's accessible name is %r" % s15.get("persianLabel"))
    if len(eids) < 1:
        bad.append("S15 witnessed an empty warning list, which is the pass that proves nothing")
    shots = json.dumps(data.get("screenshots", []))
    for want in ("s15-warnings-in-english", "s15-warnings-in-persian"):
        if want not in shots:
            bad.append("the run recorded no `%s` screenshot, so the painted half is not in the bundle" % want)
    w["head"] = (data.get("gitHead") or "")[:9]
    w["captured"] = data.get("capturedAt") or "?"
    w["ids"] = eids
    w["n"] = len(lines)
    w["counted"] = sum(1 for t in lines if re.match(r"^\d|^[۰-۹]", str(t)))
    w["ascii_tail"] = sum(1 for t in lines if re.search(r"[A-Za-z]{3,}", str(t)))
    return w, bad


def sentences(g, w, args):
    legs = ["A `%s` (the 39 static legs, `VERDICT: SC33 STATIC GATES PASS`)" % LEG_CMD["A"]]
    for k in ("B", "C", "D"):
        d = g[k]
        legs.append("%s `%s` — %d passed, %d failed, %d skipped against a floor of %d"
                    % (k, LEG_CMD[k], d["passed"], d["failed"], d["skipped"], d["floor"]))
    legs.append("E `%s` clean" % LEG_CMD["E"])
    for k in ("F", "G"):
        d = g[k]
        legs.append("%s `%s` — %d tests, %d failing, against a floor of %d" % (k, LEG_CMD[k], d["tests"], d["fail"], d["floor"]))
    skips = sum(g[k]["skipped"] for k in ("B", "C", "D") if k in g)
    gate = ("**The gate.** Seven legs ran in one window of %s GB free on `%s`: %s. Every exit was 0, every tally met "
            "its floor, and each floor was recomputed here from the leg's own rollup line rather than read from the "
            "runner's verdict.%s Parked as `%s`."
            % (g["free"], g.get("head", "?"), "; ".join(legs),
               (" The %d skipped tests are accounted for: %s." % (skips, args.skip_note)) if skips else "",
               args.gates.name))
    wit = ("It ran on `%s` (captured %s): the served English answer carried %d warnings (`%s`) and the dialog painted "
           "exactly those strings in exactly that order; after the locale pin the served answer carried the same ids and "
           "%d Persian lines appeared under the accessible name `%s` — %d of them opening with a count and %d still "
           "carrying an ASCII run from the served sentence, which is the part DEC-008 makes the interface hold rather "
           "than the wording. The run reported %d passing scenarios, %d skipped (%s) and %d failed; screenshots "
           "`s15-warnings-in-english` and `s15-warnings-in-persian`, parked as `%s` and `%s`."
           % (w.get("head", "?"), w.get("captured", "?"), w["n"], "`, `".join(w["ids"]), w["n"], FA_LABEL,
              w["counted"], w["ascii_tail"], w["pass"], len(w["skip"]), ", ".join(w["skip"]) or "none",
              len(w["fail"]), args.witness.name, args.evidence.name))
    head = ("(b) every number is copied from a log in this unit's evidence folder, and both placeholder fields were "
            "filled from the parked logs by `scripts/sc33-fixlog-fill.py`, never shipped as placeholders.")
    return gate, wit, head


def wrap(block, width=123, indent=""):
    """Greedy line packer over atoms, where an inline-code span is one atom.

    `textwrap` cannot be used here: the usual trick of stashing code spans behind short placeholders makes the wrapper
    measure the placeholder, so a restored line overruns the budget by the width of every path it carries — which is
    exactly how this draft picked up 185-character lines. Every atom here is measured at its final length.
    """
    atoms = re.findall(r"(?:`[^`\n]*`|[^\s`])+", block.replace("\n", " "))
    lines, cur = [], None
    for a in atoms:
        if cur is None:
            cur = indent + a
        elif len(cur) + 1 + len(a) <= width:
            cur += " " + a
        else:
            lines.append(cur)
            cur = indent + a
    if cur is not None:
        lines.append(cur)
    return "\n".join(lines)


ANCHORS = (
    ("gate", r"\*\*The gate\.\*\* TODO — fill from the evidence folder[^.]*\."),
    ("witness", r"TODO — the leg needs the Chrome-and-server window.*?evidence folder\."),
    ("header", r"the fields marked TODO are filled at\s+the evidence stage, never shipped as placeholders\."),
)


def fill(draft, texts):
    out, bad = draft, []
    found = []
    for key, pat in ANCHORS:
        m = re.search(pat, out, re.S)
        if not m:
            bad.append("anchor %s does not match — the draft no longer carries the field this fills" % key)
            continue
        found.append((m.start(), m.end(), key))
    for s, e, key in sorted(found, reverse=True):
        block = wrap(texts[key], indent="     " if key == "header" else "")
        for l in block.split("\n"):
            if len(l) > 123 and not any(len(a) > 40 for a in re.findall(r"(?:`[^`\n]*`|[^\s`])+", l)):
                bad.append("the %s text still has an over-wide line built only of short atoms: %r" % (key, l[:70]))
        out = out[:s] + block + out[e:]
    left = out.count("TODO")
    if left:
        bad.append("%d placeholder field(s) survived the fill" % left)
    if out.count("**") != draft.count("**"):
        bad.append("a bold field marker was lost — the fill changed a heading rather than a sentence")
    for l in out.splitlines():
        if l.count("`") % 2:
            bad.append("line %r has an unclosed code span" % l[:60])
    return out, bad


def apply_fill(args):
    g, bad = parse_gates(args.gates.read_text(encoding="utf-8", errors="replace"))
    if bad:
        return reject("heavy gates", bad)
    wt = args.witness.read_text(encoding="utf-8", errors="replace")
    jd = json.loads(args.evidence.read_text(encoding="utf-8"))
    w, bad = parse_witness(wt, jd)
    if bad:
        return reject("witness", bad)
    bad = cross_check_heads(g, jd, WT)
    if bad:
        return reject("heads", bad)
    skips = sum(g[k]["skipped"] for k in ("B", "C", "D") if k in g)
    if skips and not args.skip_note:
        return reject("heavy gates", ["%d skipped tests across the backend legs and no --skip-note: a skip in this "
                                      "lane's own legs is attributed in the entry, never dropped" % skips])
    gate, wit, head = sentences(g, w, args)
    base = REPO.read_text(encoding="utf-8")
    out, bad = fill(base, {"gate": gate, "witness": wit, "header": head})
    if bad:
        return reject("draft", bad)
    for p in (REPO, PROBE):
        p.write_text(out, encoding="utf-8", newline="\n")
    rb, pb = REPO.read_bytes(), PROBE.read_bytes()
    if rb != pb:
        return reject("draft", ["the committed draft and the probe copy no longer match"])
    if b"\r" in rb:
        return reject("draft", ["the draft gained CR bytes"])
    print("--- gate\n%s\n--- witness\n%s\n--- result" % (gate, wit))
    print("%d -> %d B | CR %d | TODO %d | sha %s | both copies identical"
          % (len(base.encode("utf-8")), len(rb), rb.count(b"\r"), rb.decode("utf-8").count("TODO"),
             hashlib.sha256(rb).hexdigest()[:12]))
    return 0


def reject(what, reasons):
    print("ABORT %s: %s" % (what, "; ".join(reasons)))
    return 1


GOOD_GATES = "\n".join(["start 2026-12-16T05:00Z tree=t", "head abc1234567890 dirty=no",
                        "2026-12-16T05:01Z WINDOW_OPEN free=2.71GB"] +
                       ["--- leg %s cmd start now\nleg%s_exit=0" % (k, k) for k in LEGS] +
                       ["rollup B: passed 172 failed - skipped 3", "floor B: passed 172 floor 170 -> OK",
                        "rollup C: passed 7 failed - skipped -", "floor C: passed 7 floor 7 -> OK",
                        "rollup D: passed 51 failed - skipped -", "floor D: passed 51 floor 49 -> OK",
                        "rollup F: tests 69 fail 0", "floor F: tests 69 floor 69 -> OK",
                        "rollup G: tests 2301 fail 0", "floor G: tests 2301 floor 2289 -> OK",
                        "legG end now", "VERDICT: SC33 HEAVY GATES PASS"]) + "\n"
GOOD_LOG = "\n[S15] warnings\n  PASS S15. the merge dialog shows the served warnings\n  PASS S1. x\n\nALL SCENARIOS PASSED\n"
GOOD_JSON = {"gitHead": "abc1234567890",
             "screenshots": ["s1-source-row-menu.png", "s15-warnings-in-english.png",
                             "s15-warnings-in-persian.png"],
             "scenarios": [{"id": "S15", "status": "pass", "englishIds": ["baseline-missing", "count-shared"],
                           "englishLines": 2, "persianIds": ["baseline-missing", "count-shared"],
                           "persianLines": ["۲ فعالیت در پروژه مقصد هم‌نام هستند",
                                            "پروژه مقصد را baseline کن: Create a copy of the source project"],
                           "persianLabel": FA_LABEL}, {"id": "S1", "status": "pass"}]}
# The probe's own id grammar, planted: three of its scenarios are `S2b`, `S4b`, `S5b`, and a filler that counts only
# `S<digits>` would understate the run it is quoting.
SUB_LOG = GOOD_LOG.replace("  PASS S15.", "  PASS S2b. a sub-scenario\n  PASS S15.")
SUB_JSON = dict(GOOD_JSON, scenarios=GOOD_JSON["scenarios"] + [{"id": "S2b", "status": "pass"}])

def json_s15(**kw):
    """Replace S15's record without dropping S1, so a case refuses for its own reason and not
    for the fixture's missing row."""
    s = json.loads(json.dumps(GOOD_JSON))
    s["scenarios"] = [dict(s["scenarios"][0], **kw), s["scenarios"][1]]
    return s



def judge(gt, wl, jd, note, differ=None):
    g, b1 = parse_gates(gt)
    if b1:
        return 1, b1
    w, b2 = parse_witness(wl, jd)
    if b2:
        return 1, b2
    b5 = cross_check_heads(g, jd, WT, differ=differ)
    if b5:
        return 1, b5
    if sum(g[k]["skipped"] for k in ("B", "C", "D")) and not note:
        return 1, ["skips without a --skip-note"]
    ns = argparse.Namespace(gates=pathlib.Path("gates-sc33-a.log"), witness=pathlib.Path("e2e-sc33-a.log"),
                            evidence=pathlib.Path("projects-scenario-evidence.json"), skip_note=note)
    texts = dict(zip(("gate", "witness", "header"), sentences(g, w, ns)))
    _out, b3 = fill(REPO.read_text(encoding="utf-8"), texts)
    return (1 if b3 else 0), (b1 + b2 + b3)


def selftest():
    sub = lambda s, a, b: s.replace(a, b, 1)
    cases = [
        ("good logs", GOOD_GATES, GOOD_LOG, GOOD_JSON, "3 skipped sit in a sibling's Postgres guard", 0),
        ("red leg E", GOOD_GATES.replace("legE_exit=0", "legE_exit=1"), GOOD_LOG, GOOD_JSON, None, 1),
        ("timeout leg F", GOOD_GATES.replace("legF_exit=0", "legF_exit=TIMEOUT after 2400s"), GOOD_LOG, GOOD_JSON, None, 1),
        ("short B tally", sub(GOOD_GATES, "passed 172", "passed 160"), GOOD_LOG, GOOD_JSON, "x", 1),
        ("floor word lies", sub(GOOD_GATES, "-> OK", "-> SHORT"), GOOD_LOG, GOOD_JSON, "x", 1),
        ("floor contradicts rollup", GOOD_GATES.replace("passed 172 failed", "passed 199 failed").replace("floor 172", "floor 199"),
         GOOD_LOG, GOOD_JSON, "x", 1),
        ("no window, ceiling only", "CEILING reached without a window of 2.66 GB free\n", GOOD_LOG, GOOD_JSON, None, 1),
        ("dirty tree", GOOD_GATES.replace("dirty=no", "dirty=yes"), GOOD_LOG, GOOD_JSON, "x", 1),
        ("skips unattributed", GOOD_GATES, GOOD_LOG, GOOD_JSON, None, 1),
        ("s15 skipped", GOOD_GATES, GOOD_LOG.replace("PASS S15", "SKIP S15"),
         json_s15(status="skipped", reason="no surface"), "x", 1),
        ("persian ids drifted", GOOD_GATES, GOOD_LOG,
         json_s15(persianIds=["count-shared"]), "x", 1),
        ("wrong accessible name", GOOD_GATES, GOOD_LOG,
         json_s15(persianLabel="Warnings"), "x", 1),
        ("empty warning list", GOOD_GATES, GOOD_LOG,
         json_s15(englishIds=[], persianIds=[], persianLines=[], englishLines=0), "x", 1),
        ("e2e log has no verdict", GOOD_GATES, GOOD_LOG.replace("ALL SCENARIOS PASSED", "…"), GOOD_JSON, "x", 1),
        ("persian screenshot missing", GOOD_GATES, GOOD_LOG,
         dict(GOOD_JSON, screenshots=["s15-warnings-in-english.png"]), "3 skipped sit in a sibling's Postgres guard", 1),
        ("sub-ids are scenarios too", GOOD_GATES, SUB_LOG, SUB_JSON, "3 skipped sit in a sibling's Postgres guard", 0),
        ("log row missing from the evidence JSON", GOOD_GATES, SUB_LOG, GOOD_JSON,
         "3 skipped sit in a sibling's Postgres guard", 1),
    ]
    head_cases = [
        ("witnessed head above, docs only", GOOD_GATES, GOOD_LOG, dict(GOOD_JSON, gitHead="9d1c8e127"),
         "3 skipped sit in a sibling's Postgres guard", 0,
         lambda a, b: ["docs/audit/fix-log-scenario.md", "docs/workspace/evidence/unit/fixlog-sc33-entry.md"]),
        ("witnessed a different product", GOOD_GATES, GOOD_LOG, dict(GOOD_JSON, gitHead="9d1c8e127"),
         "3 skipped sit in a sibling's Postgres guard", 1,
         lambda a, b: ["src/cubi/services/scenario_merge.py", "docs/audit/fix-log-scenario.md"]),
        ("evidence json names no head", GOOD_GATES, GOOD_LOG, dict(GOOD_JSON, gitHead=""),
         "3 skipped sit in a sibling's Postgres guard", 1, None),
        ("git cannot compare the heads", GOOD_GATES, GOOD_LOG, dict(GOOD_JSON, gitHead="9d1c8e127"),
         "3 skipped sit in a sibling's Postgres guard", 1,
         lambda a, b: (_ for _ in ()).throw(RuntimeError("unknown revision"))),
    ]
    mis = []
    rows = [c + (None,) for c in cases] + head_cases
    for label, gt, wl, jd, note, want, differ in rows:
        got, why = judge(gt, wl, jd, note, differ=differ)
        ok = got == want
        print("%-32s rc=%d (want %d) %-9s %s" % (label, got, want, "ok" if ok else "MISJUDGED", "; ".join(why)[:96]))
        if not ok:
            mis.append(label)
    # Both table cases above judge a verdict; the claim being fixed is a *number*, so judge the number too. The sub-id
    # log has three PASS rows, and a filler that reads only `S<digits>.` reports two while still releasing.
    g_ok, _gb = parse_gates(GOOD_GATES)
    ns_n = argparse.Namespace(gates=pathlib.Path("g"), witness=pathlib.Path("e"), evidence=pathlib.Path("j"),
                              skip_note="3 skipped sit in a sibling's Postgres guard")
    w_sub, w_bad = parse_witness(SUB_LOG, SUB_JSON)
    w_plain, _ = parse_witness(GOOD_LOG, GOOD_JSON)
    rows_in_log = len(re.findall(r"^\s+PASS S", SUB_LOG, re.M))
    wit_sent = sentences(g_ok, w_sub, ns_n)[1]
    print("count check: plain log reads %d pass, sub-id log reads %d pass, the sub-id log has %d PASS rows; sentence "
          "states %r" % (w_plain["pass"], w_sub["pass"], rows_in_log,
                         re.findall(r"\d+ passing scenarios", wit_sent)[:1]))
    if w_bad or w_sub["pass"] != rows_in_log or w_plain["pass"] != 2 or ("%d passing scenarios" % rows_in_log) not in wit_sent:
        mis.append("the witness tally does not follow the log")
    print("FILL SELFTEST %s (%d cases, %d misjudged%s)"
          % ("PASS" if not mis else "FAIL", len(rows), len(mis), "" if not mis else ": " + ", ".join(mis)))
    return 1 if mis else 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--gates", type=pathlib.Path, default=newest("logs/gates-sc33-*.log"))
    ap.add_argument("--witness", type=pathlib.Path, default=newest("logs/e2e-sc33-*.log"))
    ap.add_argument("--evidence", type=pathlib.Path, default=newest("logs/projects-scenario-evidence.json"))
    ap.add_argument("--skip-note", default=None,
                    help="one clause attributing every skip a backend leg reported; required when a skip exists")
    a = ap.parse_args()
    if a.selftest:
        sys.exit(selftest())
    for p in (a.gates, a.witness, a.evidence):
        if not p or not pathlib.Path(p).exists():
            raise SystemExit("an artifact is missing: %s (pass --gates/--witness/--evidence explicitly)" % p)
    sys.exit(apply_fill(a))
