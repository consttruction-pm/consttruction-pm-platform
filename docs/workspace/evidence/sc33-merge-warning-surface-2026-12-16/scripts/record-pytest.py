"""Run the repaired tests with pytest and publish what the process actually returned.

The record cannot be written by hand: a transcript retyped from memory is a claim. So this tool runs pytest itself and
takes the verdict from the process, not from a grep. The first draft of it got that wrong in the informative direction —
it looked for a summary line wrapped in `=` bars, which pytest only prints in verbose mode, so a `-q` run that printed
`56 passed in 20.73s` and exited 0 was recorded as "no summary line found" and refused. Refusing is the right failure
mode for a proof tool, but a tool that cannot see a green is useless, so the counting rules now live in one function and
`--selftest` drives planted transcripts through it: a passing `-q` run, a red run, a run that collected nothing, a run
whose exit code contradicts its prose in both directions, and a run with no summary at all. Only the first is allowed to
read green.

Usage:
  python record-pytest.py --root <checkout> --out <record> -- tests/test_a.py tests/test_b.py
  python record-pytest.py --selftest
"""
import argparse
import datetime
import os
import pathlib
import re
import subprocess
import sys

PY = sys.executable
COUNTS = ("passed", "failed", "errors", "skipped", "xfailed", "xpassed", "warnings", "warning")


def read_verdict(exit_code, stdout):
    """(counts, verdict_reasons) — green only when the process and its prose agree that nothing failed."""
    body = (stdout or "").strip()
    tail = [l.strip() for l in body.splitlines() if l.strip()]
    summary = tail[-1] if tail else ""
    if not re.search(r"\d+\s+\w+|\bno tests ran\b|\bcollecting\b", summary):
        # A last line that is not a summary (a traceback fragment, a plugin notice) says nothing about the run.
        candidates = [l for l in tail if re.search(r"\d+ (passed|failed|errors)", l)]
        summary = candidates[-1] if candidates else ""
    counts = {}
    for num, word in re.findall(r"(\d+) (%s)" % "|".join(COUNTS), summary):
        counts[word.rstrip("s")] = int(num)
    reasons = []
    if not summary:
        reasons.append("pytest printed no summary line, so the run proves nothing")
    if exit_code != 0:
        reasons.append("pytest exited %d" % exit_code)
    if counts.get("failed", 0) or counts.get("errors", 0):
        reasons.append("the summary reports failures or errors: %s" % summary)
    if counts.get("passed", 0) == 0:
        reasons.append("no test passed, so nothing was measured")
    if counts.get("xpassed"):
        reasons.append("an expected failure passed unexpectedly: the register and the checker disagree")
    return summary, counts, reasons


def selftest():
    cases = [
        ("quiet run, all green", 0, ".................... [100%]\n56 passed in 20.73s\n", True),
        ("verbose run, all green", 0, "========================= test session ends =========================\n56 passed in 20.73s\n", True),
        ("a real failure", 1, "FAILED tests/x.py::t\n1 failed, 55 passed in 30.10s\n", False),
        ("collected nothing", 5, "no tests ran in 0.01s\n", False),
        ("skips must be visible, not hidden", 0, "54 passed, 2 skipped in 21.00s\n", True),
        ("exit 0 lying about a red", 0, "1 failed, 55 passed in 30.10s\n", False),
        ("exit 1 after a green prose", 1, "56 passed in 20.73s\n", False),
        ("no summary at all", 1, "INTERNALERROR> something\n", False),
        ("unexpected pass must convict", 0, "55 passed, 1 xpassed in 20.00s\n", False),
    ]
    bad = 0
    out = ["record-pytest selftest: does the verdict come from the process AND its prose?"]
    for label, code, stdout, want in cases:
        summary, counts, reasons = read_verdict(code, stdout)
        green = not reasons
        ok = green == want
        bad += 0 if ok else 1
        out.append("  %-34s exit=%d summary=%-42r green=%-5s expected=%-5s %s"
                   % (label, code, summary[:42], green, want, "ok" if ok else "<-- WRONG"))
    out.append("selftest: %d states, %d misjudged" % (len(cases), bad))
    out.append("VERDICT: %s" % ("PYTEST RECORDER SELFTEST FAIL" if bad else "PYTEST RECORDER SELFTEST PASS"))
    return (1 if bad else 0), out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("pytest_args", nargs=argparse.REMAINDER)
    a = ap.parse_args()
    if a.selftest:
        rc, lines = selftest()
        print("\n".join(lines))
        return rc
    if not a.root or not a.out:
        raise SystemExit("ABORT --root and --out are required (or run --selftest)")
    root = os.path.abspath(a.root)
    args = [x for x in a.pytest_args if x != "--"]
    if not args:
        raise SystemExit("ABORT no pytest arguments — refusing to run the whole suite from here")
    env = dict(os.environ, PYTHONPATH=os.pathsep.join([os.path.join(root, "src"), os.path.join(root, "tests")]))
    run = subprocess.run([PY, "-X", "utf8", "-m", "pytest"] + args + ["-p", "no:cacheprovider", "-q"],
                         cwd=root, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = (run.stdout or "") + (("\n== stderr\n" + run.stderr) if (run.stderr or "").strip() else "")
    summary, counts, reasons = read_verdict(run.returncode, run.stdout)
    head = subprocess.run(["git", "-C", root, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    dirty = len([l for l in subprocess.run(["git", "-C", root, "status", "--porcelain=v1"], capture_output=True,
                                           text=True).stdout.splitlines() if l.strip()])
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    lines = [
        "SC-33 CI repair, local pytest transcript on head %s, %s." % (head[:9], now),
        "Interpreter %s | checkout %s | worktree dirty lines %d (0 means this transcript measures the committed tree)."
        % (sys.version.split()[0], root, dirty),
        "Command: %s -X utf8 -m pytest %s" % (PY, " ".join(args + ["-p", "no:cacheprovider", "-q"])),
        "The CI matrix on the pushed head is the authority for the unit; this transcript only shows the repair was",
        "measured before it was published. The verdict comes from record-pytest.py::read_verdict, whose planted-state",
        "selftest is parked beside this file, and which refuses a green unless the exit code and the summary agree.",
        "",
        "== verdict, read from the process and from its prose",
        "  pytest exit=%d | summary line: %s" % (run.returncode, summary or "(none)"),
        "  passed %d | failed %d | errors %d | skipped %d | xfailed %d | xpassed %d | warnings %d"
        % (counts.get("passed", 0), counts.get("failed", 0), counts.get("errors", 0), counts.get("skipped", 0),
           counts.get("xfailed", 0), counts.get("xpassed", 0), counts.get("warning", 0)),
        "  reasons this is not a green: %s" % ("; ".join(reasons) if reasons else "none"),
        "",
        "== full transcript",
        out.rstrip(),
        "",
        "VERDICT: %s" % ("LOCAL PYTEST GREEN ON THE REPAIRED TREE" if not reasons
                         else "LOCAL PYTEST NOT GREEN — do not publish this head as repaired"),
    ]
    text = "\n".join(lines) + "\n"
    pathlib.Path(a.out).write_text(text, encoding="utf-8", newline="\n")
    print(text, end="")
    print("WROTE %s (%d B, CR %d)" % (os.path.basename(a.out), len(text.encode("utf-8")), text.count("\r")))
    return 0 if not reasons else 1


if __name__ == "__main__":
    sys.exit(main())
