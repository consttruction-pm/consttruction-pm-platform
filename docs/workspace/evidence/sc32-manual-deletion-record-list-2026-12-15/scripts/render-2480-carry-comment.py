"""Render #2480's merge-gate comment from the *newest* carried-gates log, or refuse.

Why a new renderer instead of `fill-2480-gate.py`: that one pins `gates-2480-carried2.log`, and a ceiling relaunches the
chain under a new name (carried3 → carried4 → carried5 → carried6 → carried7). A comment that describes one head must be built from the log
that measured that head, so this discovers the newest log, requires the chain's own terminal rule before reading it, and
then refuses unless the head written inside the log contains current main and can stand for the head origin carries —
either it *is* that head, or it is an ancestor of it and every path above it sits under `docs/`. Evidence commits have
to land after the gate they document, so the second case is the normal one; a product path above the measured head is
not, and this refuses on it. A superseded lane stays on disk with a NOTE line and is skipped by name, because the NOTE
makes it the newest file without making it the lane that ran.

Leg tallies are recomputed from the per-leg blocks rather than copied from an aggregate line: leg A's inner harness
prints `legs 12 failed 0` about *its own* twelve static legs, and the renderer would otherwise report twelve tests.
Collaborators that need git or the network are injectable so `--selftest` can judge planted states.
"""
import importlib.util
import pathlib
import re
import subprocess
import sys
import time

LANE = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\merge-seq")
RUNNER = (r"C:\Users\SAAM FF\Documents\GitHub\cubi-line2-sc33\docs\workspace\evidence"
          r"\sc33-merge-warning-surface-2026-12-16\scripts\run-gates-sc33.py")
# The committed terminal-line rule, shared with the arm guard and with the heavy runner's own order check. Loaded by
# path because the file name has hyphens; argv is sanitized so importing it cannot read a flag meant for this script.
_keep = sys.argv
sys.argv = ["run-gates-sc33.py"]
_spec = importlib.util.spec_from_file_location("sc33_rules", RUNNER)
_rules = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_rules)
classify = _rules.classify
sys.argv = _keep

PR = "2480"
REPO = "consttruction-pm/consttruction-pm-platform"
WT = LANE / "wt-2480"
LEGS = "ABCDEFG"

PASSED = re.compile(r"^(\d+) passed\b", re.M)
FAILED = re.compile(r"^(\d+) failed\b", re.M)
EVID = "docs/workspace/evidence/sc32-manual-deletion-record-list-2026-12-15"


def sh(*args, cwd=None):
    r = subprocess.run(list(args), capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=cwd)
    return r.stdout.strip(), r.returncode


def live_facts():
    """What the merge would rest on: the PR head as the API sees it, whether main is inside it, and the PR state."""
    js, rc = sh("gh", "pr", "view", PR, "--repo", REPO, "--json", "state,mergeable,headRefOid,headRefName")
    m = re.search(r'"headRefOid":"([0-9a-f]{40})"', js)
    if rc or not m:
        return {"error": "cannot read PR %s's head: %s" % (PR, js[:120])}
    head = m.group(1)
    _, rc = sh("git", "-C", str(WT), "merge-base", "--is-ancestor", "origin/main", head)

    def field(k):
        v = re.findall(r'"%s":"([^"]*)"' % k, js)
        return v[0] if v else "?"

    return {"pr_head": head[:9], "full": head, "main_ancestor": rc == 0,
            "pr_state": field("state"), "pr_mergeable": field("mergeable"), "pr_ref": field("headRefName")}


def tip_facts(measured, pr_full):
    """What sits between the tree the legs measured and the head origin carries.

    The evidence commits that hold this lane's log and instruments are pushed *after* the gate, so insisting that the
    measured head equal the PR head would refuse the only head the comment is allowed to cite for those files. The
    honest statement is the relationship: the measured head is an ancestor, and everything above it is documentation.
    Anything else above it means the legs measured a different tree than the one that would merge.
    """
    _, rc = sh("git", "-C", str(WT), "merge-base", "--is-ancestor", measured, pr_full)
    n, _o = sh("git", "-C", str(WT), "rev-list", "--count", "%s..%s" % (measured, pr_full))
    paths, _r2 = sh("git", "-C", str(WT), "diff", "--name-only", "%s..%s" % (measured, pr_full))
    return {"measured_is_ancestor": rc == 0, "tip_commits": int(n) if n.strip().isdigit() else -1,
            "tip_paths": [p for p in paths.split("\n") if p]}


def tip_check(o, facts):
    """(reasons, sentence): whether the measured head can stand for the PR head, and how to say it if it can."""
    head = (o.get("head") or "")[:9]
    if facts.get("pr_head") == head:
        return [], "The legs measured `%s`, which is the head origin carries." % head
    if not facts.get("measured_is_ancestor"):
        return ["the log measured `%s` and origin carries `%s`, which does not contain it — the two trees diverged, "
                "so neither describes the merge" % (head, facts.get("pr_head"))], None
    outside = [p for p in facts.get("tip_paths", []) if not p.startswith("docs/")]
    commits = int(facts.get("tip_commits") or 0)
    if outside:
        return ["`%d` commit(s) sit above the measured head and `%d` of their paths are outside `docs/` (%s), so the "
                "legs did not measure the head origin carries" % (commits, len(outside), ", ".join(outside[:3]))], None
    return [], ("The legs measured `%s`; origin carries `%s` above it — `%d` docs-only commit(s), `%d` paths, none "
                "outside `docs/` — which is what puts the instruments this comment cites on the branch."
                % (head, facts.get("pr_head"), commits, len(facts.get("tip_paths", []))))


def parse(text):
    """Every number the comment will state, plus the reasons this log may not support a merge."""
    out = {"reasons": []}
    m = re.search(r"^head ([0-9a-f]{40}) dirty=(\w+)$", text, re.M)
    if not m:
        out["reasons"].append("the log names no 40-char head")
        return out
    out["head"] = m.group(1)
    out["dirty"] = m.group(2)
    w = re.search(r"^(\S+) WINDOW_OPEN free=([\d.]+)GB$", text, re.M)
    out["window"] = "%s at %s GB free" % (w.group(1), w.group(2)) if w else "never opened"
    t = re.search(r"^start (\S+) tree=([0-9a-f]{40})$", text, re.M)
    out["tree"] = t.group(2)[:12] if t else "?"
    # The runner writes its own provenance line, so the comment can state what the log measured rather than what a later
    # API call says. When the log disagrees with GitHub, the log is the older measurement and the run has to be redone.
    prov = re.search(r"^origin/main ([0-9a-f]{9}) inside this head: (yes|no) \(main commits this head lacks: (\d+)\)$",
                     text, re.M)
    if not prov:
        out["reasons"].append("the log records no `origin/main inside this head` line, so it predates the provenance check")
    else:
        out["main_inside"] = prov.group(2)
        out["main_tip"] = prov.group(1)
        out["main_lacks"] = prov.group(3)
        if prov.group(2) != "yes":
            out["reasons"].append("the legs ran on a head that lacks %s commits of main, so they did not measure the "
                                  "landing tree" % prov.group(3))
    # A lane that queued for hours can have its worktree committed into after it read its own head line. The runner
    # now re-reads at fire time; a log without that line predates the check, which is stated rather than refused, and
    # a log whose two heads disagree cannot be cited at all.
    fire = re.search(r"^head-at-fire ([0-9a-f]{40}) tree=([0-9a-f]{40}) dirty=(\w+)$", text, re.M)
    out["fire"] = fire.groups() if fire else None
    if fire:
        if fire.group(1) != out["head"]:
            out["reasons"].append("the worktree moved between the chain's start (`%s`) and its window (`%s`), so the "
                                  "legs measured a tree this log does not name"
                                  % (out["head"][:9], fire.group(1)[:9]))
        if fire.group(3) != "no":
            out["reasons"].append("the worktree was dirty at fire time, so the legs measured an uncommitted tree")

    blocks = {}
    marks = list(re.finditer(r"^--- leg ([A-G]) .*start (\S+)$", text, re.M))
    for i, mm in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        blocks[mm.group(1)] = (mm.group(2), text[mm.start():end])
    out["blocks"] = blocks
    exits = dict(re.findall(r"^leg([A-G])_exit=(-?\d+)$", text, re.M))
    out["exits"] = exits
    out["legs_started"] = "".join(sorted(blocks))
    for k in LEGS:
        if k not in blocks:
            out["reasons"].append("leg %s never started" % k)
        elif k not in exits:
            out["reasons"].append("leg %s started but printed no exit code" % k)
        elif exits[k] != "0":
            out["reasons"].append("leg %s exited %s" % (k, exits[k]))
    if out["dirty"] != "no":
        out["reasons"].append("the worktree was dirty, so the legs measured an uncommitted tree")
    # pytest legs report their own summary line; the client legs report a rollup the runner printed
    tally = {}
    for k in ("B", "C", "D"):
        if k in blocks:
            p = [int(x) for x in PASSED.findall(blocks[k][1])]
            f = [int(x) for x in FAILED.findall(blocks[k][1])]
            if not p and not f:
                out["reasons"].append("leg %s printed no pytest summary, so its suite count is unknown" % k)
            else:
                tally[k] = (sum(p), sum(f))
    for k in ("F", "G"):
        r = re.search(r"^rollup %s: tests ([\d,]+) fail ([\d,]*)$" % k, text, re.M)
        if not r:
            out["reasons"].append("no rollup line for leg %s, so its suite count is unknown" % k)
        else:
            nums = [int(x) for x in r.group(1).split(",") if x]
            fails = sum(int(x) for x in r.group(2).split(",") if x)
            tally[k] = (sum(nums), fails)
    out["tally"] = tally
    for k, (passed, failed) in tally.items():
        if failed:
            out["reasons"].append("leg %s reports %d failed" % (k, failed))
    # leg A's static harness is a verdict, not a count
    if "A" in blocks:
        if "VERDICT: FINAL GATES PASS" not in blocks["A"][1]:
            out["reasons"].append("leg A did not print its own FINAL GATES PASS")
        c = re.search(r"working tree rows (\d+) files \d+ .* blind (\d+)", blocks["A"][1])
        out["census"] = c.groups() if c else None
        if not c:
            out["reasons"].append("leg A printed no census line to quote")
    ok, why, ver = classify(text)
    out["chain_verdict"] = ver
    if not ok:
        out["reasons"].append("the chain has not finished by the shared rule: %s" % why)
    return out


def render(o, facts, tip_line):
    t = o["tally"]
    fire_line = ("The runner re-read the worktree when its window opened and recorded the same head and tree "
                 "(`head-at-fire %s`), so the legs ran on the tree this comment names." % o["fire"][0][:9]
                 if o.get("fire") else
                 "This lane started before the runner re-read the worktree at fire time, so the head above is the "
                 "chain's start-time reading and the tree was confirmed by the merge-base check instead.")
    rows = [
        "| leg | what ran | result |",
        "| --- | --- | --- |",
        "| A | `scripts/sc32-final-gates.py` on the carried checkout — 12 static legs, no test run | exit 0, "
        "`VERDICT: FINAL GATES PASS`; census rows %s blind %s |" % (o["census"][0], o["census"][1]),
        "| B | scenario suites, one process (`pytest -q tests/test_scenario_*.py`, 10 files) | exit 0, %d passed, %d failed |"
        % t["B"],
        "| C | `tests/test_help_quote_pairing.py` | exit 0, %d passed, %d failed |" % t["C"],
        "| D | the two manual-deletion suites alone | exit 0, %d passed, %d failed |" % t["D"],
        "| E | `npm run typecheck` in `apps/web` | exit 0 (a compile gate, it prints no count) |",
        "| F | `npx tsx --test` over the four scenario client files | exit 0, %d tests, %d fail |" % t["F"],
        "| G | `npm test` in `apps/web` — the whole client suite | exit 0, %d tests, %d fail |" % t["G"],
    ]
    # The heading used to promise the measured head "carries current main". That is a claim about a moving ref, and after
    # the evidence push main had already arrived with a docs commit the gated tree does not contain. The honest statement
    # names the main the log itself recorded, and lets the measured-head/tip paragraph say what sits above it.
    carried = ("which carried main `%s` when the window opened" % o["main_tip"] if o.get("main_tip")
               else "whose main-inclusion the log does not state")
    return "\n".join([
        "## Merge gate on the carried tree: seven legs executed on `%s`, %s" % (o["head"][:9], carried), "",
        "Main kept moving while this PR waited, so the heavy legs were re-run rather than re-quoted. The chain queued for "
        "free RAM against the calibrated floor of 2.66 GB, needed a streak of two consecutive reads, and opened its window "
        "at %s; no leg was started before that line and no sibling lane's process was touched. Working tree `%s`, "
        "tree `%s`, dirty: %s. %s" % (o["window"], o["head"][:9], o["tree"], o["dirty"], fire_line), "",
        "| leg | result |", "| --- | --- |",
        *["| %s | exit %s |" % (k, o["exits"][k]) for k in LEGS if k in o["exits"]], "",
        "Counts are read from each leg's own output, not from an aggregate line: leg A's harness prints `legs 12 failed 0` "
        "about its own twelve static checks, which is not a test count. The pytest legs state their summary line, the "
        "client legs the rollup the runner printed.", "",
        "\n".join(rows), "",
        "**Chain verdict.** `%s` — the line the runner prints only when all seven legs returned zero." % o["chain_verdict"], "",
        "**Landing state read at render time.** GitHub reports this PR's head as `%s` (state %s, mergeable %s, head ref "
        "`%s`), and `origin/main` is an ancestor of that commit: %s. The chain recorded main's tip as `%s`; the measured "
        "head lacks `%s` commit(s) of it, so main was inside the tree the legs ran on: %s."
        % (facts["pr_head"], facts.get("pr_state", "?"), facts.get("pr_mergeable", "?"), facts.get("pr_ref", "?"),
           facts["main_ancestor"], o["main_tip"], o["main_lacks"], o["main_inside"]), "",
        "**Measured head and carried head.** %s" % tip_line, "",
        "The instruments, the log, and this comment's generator are in `%s/` on this branch, so every number above is "
        "re-measurable from the branch rather than from this chat." % EVID,
    ])


def selftest():
    body = [
        "start 2026-12-16T04:48:41Z tree=%s" % ("a" * 40),
        "head %s dirty=no" % ("f" * 40),
        "origin/main 586d860c7 inside this head: yes (main commits this head lacks: 0)",
        "2026-12-16T04:51:41Z WINDOW_OPEN free=2.78GB",
        "--- leg A x start 2026-12-16T04:51:41Z",
        "VERDICT: FINAL GATES PASS",
        "   census line: working tree rows 527 files 40 {'AGREE': 112} blind 307",
        "legs 12 failed 0",
        "legA_exit=0",
        "--- leg B x start 2026-12-16T04:51:51Z", "180 passed in 69.06s (0:01:09)", "legB_exit=0",
        "--- leg C x start 2026-12-16T04:53:02Z", "7 passed in 5.87s", "legC_exit=0",
        "--- leg D x start 2026-12-16T04:53:14Z", "15 passed in 17.47s", "legD_exit=0",
        "--- leg E npm run typecheck start 2026-12-16T04:53:34Z", "legE_exit=0",
        "--- leg F npx tsx start 2026-12-16T04:56:00Z", "tests 25 fail 0", "pass 25", "fail 0",
        "   tests 69", "fail 0", "rollup F: tests 25,69 fail 0,0", "legF_exit=0",
        "--- leg G npm test start 2026-12-16T04:57:00Z", "tests 2289 fail 0", "rollup G: tests 2289 fail 0",
        "legG_exit=0", "VERDICT: CARRIED GATES PASS",
    ]
    good_log = "\n".join(body) + "\n"
    # The same log with the fire-time re-read the hardened runner writes, agreeing and then disagreeing with the start.
    fire_log = good_log.replace("2026-12-16T04:51:41Z WINDOW_OPEN free=2.78GB",
                                "2026-12-16T04:51:41Z WINDOW_OPEN free=2.78GB\nhead-at-fire %s tree=%s dirty=no"
                                % ("f" * 40, "a" * 40))
    moved_log = fire_log.replace("head-at-fire %s" % ("f" * 40), "head-at-fire %s" % ("b" * 40))
    facts = {"pr_head": "f" * 9, "full": "f" * 40, "main_ancestor": True,
           "pr_state": "OPEN", "pr_mergeable": "MERGEABLE", "pr_ref": "line2/sc32-x"}
    cases = [
        ("clean pass log", good_log, facts, False),
        ("head disagrees with origin", good_log, dict(facts, pr_head="0" * 9), True),
        ("main not carried in", good_log, dict(facts, main_ancestor=False), True),
        ("a leg exits non-zero", good_log.replace("legF_exit=0", "legF_exit=1"), facts, True),
        ("six legs, G silent", good_log.replace("legG_exit=0\n", "")
         .replace("--- leg G npm test start 2026-12-16T04:57:00Z\n", "").replace("rollup G: tests 2289 fail 0\n", "")
         .replace("tests 2289 fail 0\n", ""), facts, True),
        ("inner pass, chain unfinished", good_log.replace("VERDICT: CARRIED GATES PASS\n", ""), facts, True),
        ("a rollup line deleted", good_log.replace("rollup G: tests 2289 fail 0\n", ""), facts, True),
        ("dirty tree", good_log.replace("dirty=no", "dirty=yes"), facts, True),
        ("legs ran behind main", good_log.replace("inside this head: yes (main commits this head lacks: 0)",
                                                 "inside this head: no (main commits this head lacks: 4)"), facts, True),
        ("no provenance line", "\n".join(l for l in good_log.splitlines() if "inside this head" not in l) + "\n",
         facts, True),
        ("a leg reports failures", good_log.replace("7 passed in 5.87s", "6 passed in 5.87s\n1 failed in 5.87s"), facts, True),
        ("newest log is a ceiling", "head %s dirty=no\nCEILING reached without a window of 2.66 GB free\n" % ("f" * 40),
         facts, True),
        # The evidence commits land after the gate, so a carried head above the measured one is normal — but only if what
        # sits above it is documentation. These three states are what keeps that allowance from becoming a free pass.
        ("docs-only commits above the head", good_log,
         dict(facts, pr_head="9" * 9, measured_is_ancestor=True, tip_commits=2,
              tip_paths=["docs/workspace/evidence/x/gates.log", "docs/audit/fix-log-scenario.md"]), False),
        ("a product path above the head", good_log,
         dict(facts, pr_head="9" * 9, measured_is_ancestor=True, tip_commits=1,
              tip_paths=["docs/workspace/evidence/x/gates.log", "apps/web/src/scenario-api.ts"]), True),
        ("the carried head diverged", good_log,
         dict(facts, pr_head="9" * 9, measured_is_ancestor=False, tip_commits=0, tip_paths=[]), True),
        ("fire-time head agrees", fire_log, facts, False),
        ("worktree moved at fire", moved_log, facts, True),
        ("worktree dirty at fire", fire_log.replace("tree=%s dirty=no" % ("a" * 40), "tree=%s dirty=yes" % ("a" * 40)),
         facts, True),
    ]
    bad = 0
    for label, log, f, want_refuse in cases:
        o = parse(log)
        reasons = list(o["reasons"])
        tip_reasons, _tip_line = tip_check(o, f)
        reasons += tip_reasons
        if not f.get("main_ancestor"):
            reasons.append("origin/main is not an ancestor of the measured head")
        refused = bool(reasons)
        ok = refused == want_refuse
        bad += 0 if ok else 1
        print("%-34s refused=%s (want %s)%s" % (label, refused, want_refuse, "" if ok else " -> %s" % reasons[:2]))
    # arithmetic control: the renderer must sum, not copy
    o = parse(good_log)
    sums = tuple(o["tally"][k][0] for k in ("B", "F", "G"))
    print("tally sums: B=%d F=%d G=%d (want 180/94/2289, so the client rollups are added, not copied)" % sums)
    bad += 0 if sums == (180, 94, 2289) else 1
    # render() is exercised, not assumed: a placeholder count that disagrees with the arguments only fails at write time
    same_facts = dict(facts, measured_is_ancestor=True, tip_commits=0, tip_paths=[])
    _r, same_line = tip_check(parse(good_log), same_facts)
    md = render(parse(good_log), same_facts, same_line)
    for want in (("f" * 9), "| B |", "| G |", "which carried main `586d860c7` when the window opened", "586d860c7",
                 "VERDICT: CARRIED GATES PASS", "Measured head and carried head.", "which is the head origin carries"):
        if want not in md:
            bad += 1
            print("render() omitted %r" % want)
    if "carries current main" in md:
        bad += 1
        print("render() still promises the gated tree carries whatever main is today, which no measurement in the log says")
    # the docs-only allowance has to reach the prose with its numbers, not just pass the gate
    tip_facts_in = dict(facts, pr_head="9" * 9, measured_is_ancestor=True, tip_commits=2,
                        tip_paths=["docs/workspace/evidence/x/gates.log", "docs/audit/fix-log-scenario.md"])
    _r2, tip_line = tip_check(parse(good_log), tip_facts_in)
    md2 = render(parse(good_log), tip_facts_in, tip_line)
    for want in ("9" * 9, "`2` docs-only commit(s)", "`2` paths", "none outside `docs/`"):
        if want not in md2:
            bad += 1
            print("the docs-only tip sentence does not state %r" % want)
    if _r2:
        bad += 1
        print("tip_check refused a docs-only tip: %s" % _r2)
    # the fire-time line has to be distinguishable in prose from its absence
    md3 = render(parse(fire_log), same_facts, same_line)
    if "head-at-fire" not in md3 or "before the runner re-read" in md3:
        bad += 1
        print("render() does not report the fire-time re-read for a log that has one")
    if "before the runner re-read" not in md:
        bad += 1
        print("render() claims a fire-time check this log never wrote")
    if "%s" in md or "%d" in md:
        bad += 1
        print("render() left an unformatted placeholder in the text")
    for k in LEGS:
        if md.count("| %s | exit " % k) != 1 or md.count("\n| %s | " % k) != 2:
            bad += 1
            print("render() does not state leg %s once in the exit table and once in the result table" % k)
    print("render output: %d B, %d lines, headings %d" % (len(md.encode("utf-8")), len(md.split("\n")),
                                                          md.count("\n## ")))
    print("VERDICT: %s" % ("RENDER SELFTEST PASS" if not bad else "RENDER SELFTEST FAIL (%d)" % bad))
    return 1 if bad else 0


def main():
    # Newest by mtime is the rule, with one carve-out: a superseded lane stays on disk as a record and gets a NOTE
    # appended, which makes it the *newest* file without making it the lane that ran. Reading it would report six
    # legs that never started, so logs carrying that marker are skipped and named.
    candidates = sorted(LANE.glob("gates-2480-carried*.log"), key=lambda q: q.stat().st_mtime, reverse=True)
    log = text = None
    skipped = []
    for p in candidates:
        body = p.read_text(encoding="utf-8", errors="replace")
        if re.search(r"^NOTE .*superseded", body, re.M):
            skipped.append("%s (annotated superseded)" % p.name)
            continue
        # Two further properties decide whether a log can carry the gate at all, and both are read from the file rather
        # than from its mtime: it must name the tree it measured, and its last word must be the chain's own verdict.
        # `gates-2480-carried2.log` has 7/7 leg markers and an old `FINAL GATES PASS` but declares no head, so a
        # selector that stopped at "not superseded" reported on a tree no one pinned.
        verd = re.findall(r"^VERDICT: (.+)$", body, re.M)
        if not [v for v in verd if "CARRIED GATES" in v or "SC33 HEAVY GATES" in v]:
            skipped.append("%s (no chain verdict; last was %r)" % (p.name, verd[-1] if verd else "none"))
            continue
        if not re.search(r"^head ([0-9a-f]{40}) ", body, re.M):
            skipped.append("%s (declares no 40-char head, so no tree can be pinned)" % p.name)
            continue
        log, text = p, body
        break
    if log is None:
        print("ABORT no usable carried log in %s (skipped superseded: %s)" % (LANE, skipped or "none"))
        return 2
    print("reading the newest live carried log: %s (%d B, mtime %s)%s"
          % (log.name, log.stat().st_size, time.strftime("%H:%M:%SZ", time.gmtime(log.stat().st_mtime)),
             "" if not skipped else " | skipped superseded: %s" % ", ".join(skipped)))
    o = parse(text)
    facts = live_facts()
    if facts.get("error"):
        print("ABORT %s" % facts["error"])
        return 2
    if o.get("head"):
        facts.update(tip_facts(o["head"], facts["full"]))
        tip_reasons, tip_line = tip_check(o, facts)
        o["reasons"] += tip_reasons
    else:
        tip_line = None
    if not facts["main_ancestor"]:
        o["reasons"].append("origin/main is not an ancestor of the measured head, so the gate is not on the landing tree")
    if o["reasons"]:
        print("REFUSE the comment cannot be written from this log:")
        for r in o["reasons"]:
            print("  - %s" % r)
        return 1
    md = render(o, facts, tip_line)
    dst = LANE / ("comment-%s.md" % log.stem.replace("gates-2480-", ""))
    dst.write_text(md + "\n", encoding="utf-8", newline="\n")
    print("WROTE %s (%d B, CR %d)" % (dst.name, len(md.encode("utf-8")), md.count("\r")))
    print("head %s legs %s exits %s | tip %s" % (o["head"][:9], o["legs_started"],
                                                 "".join(o["exits"].get(k, "-") for k in LEGS), facts.get("pr_head")))
    return 0


if __name__ == "__main__":
    sys.exit(selftest() if "--selftest" in sys.argv else main())
