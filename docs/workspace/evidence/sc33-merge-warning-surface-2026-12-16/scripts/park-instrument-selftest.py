"""Drive park-instrument.py through planted states: both modes must file a real record and refuse a claim.

The wrapper exists so a record cannot be written by hand, which makes it exactly the kind of instrument that must be
proved against inputs it should reject: an empty file, a transcript with CR bytes, a transcript that names no command,
a transcript with no verdict, a path that is not there, and a positional script that does not exist. The green controls
matter too — a wrapper that refuses everything is as useless as one that accepts anything — so one state files the real
watch transcript and asserts that the body below the header is still byte-for-byte what the instrument wrote, two states
launch a stub and file it, and one of those proves that an option whose *value* ends in `.py` is treated as a label
rather than a script to open.

Usage: python park-instrument-selftest.py --wrapper <park-instrument.py> --root <checkout> --transcript <real file>
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile

PY = sys.executable
HEADER_LINES = 5  # title, Head/Ran/exit notes, blank


def run(wrapper, root, out, title, extra):
    return subprocess.run([PY, "-X", "utf8", wrapper, "--root", root, "--out", out, "--title", title] + extra,
                          capture_output=True, text=True, encoding="utf-8", errors="replace")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wrapper", required=True)
    ap.add_argument("--root", required=True)
    ap.add_argument("--transcript", required=True)
    a = ap.parse_args()
    tmp = tempfile.mkdtemp(prefix="sc33-park-selftest-")
    wrong = 0
    results = []

    def judge(name, r, marker, want_rc, out=None):
        nonlocal wrong
        out_txt = ((r.stdout or "") + (r.stderr or ""))
        wrote = os.path.isfile(out) if out else None
        hit = [l for l in out_txt.splitlines() if marker in l]
        ok = (r.returncode == want_rc) and bool(hit) and (wrote is not True if want_rc else wrote is True)
        wrong += 0 if ok else 1
        results.append("%-52s rc=%d expected %d | wrote=%s | %s | %s"
                       % (name, r.returncode, want_rc, wrote,
                          (hit[0].strip()[:70] if hit else "NO LINE SAID " + repr(marker)),
                          "judged correctly" if ok else "WRONG"))

    good = os.path.join(tmp, "good.txt")
    shutil.copyfile(a.transcript, good)
    # 1. the real watch transcript files, and its body survives unchanged.
    o1 = os.path.join(tmp, "rec-good.txt")
    r = run(a.wrapper, a.root, o1, "SC-33: control — a live transcript files unchanged.",
            ["--transcript", good])
    judge("real green transcript files", r, "WROTE", 0, o1)
    if os.path.isfile(o1):
        parked = open(o1, encoding="utf-8").read()
        body = parked.split("\n", HEADER_LINES)[HEADER_LINES].rstrip("\n")
        src = open(good, encoding="utf-8").read().rstrip("\n")
        same = body == src
        wrong += 0 if same else 1
        results.append("body below the header is byte-identical to the instrument's bytes: %s | %s"
                       % (same, "judged correctly" if same else "WRONG"))
    # 2..5 refusals, each with nothing written.
    for name, content, marker in (
            ("empty transcript", "", "refusing to park an empty transcript"),
            ("transcript with a CR byte", "Ran: x.py\nVERDICT: OK\r\n", "CR byte"),
            ("transcript naming no command", "2026-12-17T20:45:20Z +14 all good\nVERDICT: CI WATCH COMPLETE\n",
             "names no command"),
            ("transcript with no verdict", "Ran: x.py\n2026-12-17T20:45:20Z it printed a number\n",
             "printed no verdict"),
    ):
        p = os.path.join(tmp, "m.txt")
        open(p, "wb").write(content.encode("utf-8"))
        o = os.path.join(tmp, "refuse-%d.txt" % len(results))
        judge(name, run(a.wrapper, a.root, o, "SC-33: control — must refuse.", ["--transcript", p]),
              marker, 1, o)
    # 6. a path that is not there.
    o = os.path.join(tmp, "refuse-missing.txt")
    judge("transcript path does not exist",
          run(a.wrapper, a.root, o, "SC-33: control — must refuse.", ["--transcript", os.path.join(tmp, "nope.txt")]),
          "does not exist", 1, o)
    # 7. neither mode given.
    o = os.path.join(tmp, "refuse-noargs.txt")
    judge("nothing to run and no transcript",
          run(a.wrapper, a.root, o, "SC-33: control — must refuse.", []), "nothing to run", 1, o)
    # 8. the launch branch still refuses an instrument that prints no verdict.
    stub = os.path.join(tmp, "silent.py")
    open(stub, "w", encoding="utf-8", newline="\n").write("print('just a number: 42')\n")
    o = os.path.join(tmp, "refuse-silent.txt")
    judge("launched instrument prints no verdict",
          run(a.wrapper, a.root, o, "SC-33: control — must refuse.", ["--", PY, "-X", "utf8", stub]),
          "printed no verdict", 1, o)
    # 9. the launch branch still files a genuine run.
    loud = os.path.join(tmp, "loud.py")
    open(loud, "w", encoding="utf-8", newline="\n").write("print('measured 3 files')\nprint('VERDICT: LAUNCH MODE OK')\n")
    o = os.path.join(tmp, "rec-loud.txt")
    judge("launched instrument with a verdict files",
          run(a.wrapper, a.root, o, "SC-33: control — launch mode files.", ["--", PY, "-X", "utf8", loud]),
          "WROTE", 0, o)
    # 10. the regression: an option whose *value* ends in .py is a label, not a script to open.
    o = os.path.join(tmp, "rec-label.txt")
    judge("an option value ending .py is not treated as an instrument",
          run(a.wrapper, a.root, o, "SC-33: control — labels are values.",
              ["--", PY, "-X", "utf8", loud, "--bundle-label", "not-a-real-file.py"]),
          "WROTE", 0, o)
    # 11. while a positional script that is not there is still refused before anything runs.
    o = os.path.join(tmp, "refuse-noscript.txt")
    judge("a positional script that does not exist",
          run(a.wrapper, a.root, o, "SC-33: control — must refuse.",
              ["--", PY, "-X", "utf8", os.path.join(tmp, "absent-instrument.py")]),
          "an instrument I cannot find", 1, o)
    print("\n".join(results))
    print("states 11 | misjudged %d" % wrong)
    print("VERDICT: %s" % ("PARK JUDGES EVERY PLANTED STATE" if wrong == 0 else "PARK IS NOT PROVEN — do not trust its WROTE"))
    shutil.rmtree(tmp, ignore_errors=True)
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", newline=chr(10))
    sys.exit(main())
