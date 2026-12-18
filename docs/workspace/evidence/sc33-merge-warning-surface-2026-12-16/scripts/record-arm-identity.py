"""Compose the arm-script identity record by running check-arm-identity.py four times and asserting what each run said.

Why a recorder instead of pasting output: the bundle ships one file that has to show both the claim (the copy this branch
carries is the text the live lane runs) and the three controls that make the claim non-vacuous (a pre-fix copy refused, a
one-character mutation convicted, an unreadable path aborted before hashing). If those sections were typed, nothing would
stop a section from quoting a run that never happened. Here every section is a captured subprocess, and the recorder exits
non-zero if any section is missing the marker its heading promises.

It only reads the lane folder; the one file it writes outside --out is an empty temp file used by control 3.

Usage:
  python record-arm-identity.py --tool <check-arm-identity.py> --bundle <shipped arm-sc33.ps1>
      --prefix <the same script's pre-fix copy, as committed> --lane <live lane arm-sc33.ps1>
      --wt <worktree for the head/dirty header> --out <record path>
"""
import argparse
import datetime
import os
import re
import subprocess
import sys
import tempfile

PY = sys.executable


def run(tool, *args):
    p = subprocess.run([PY, "-X", "utf8", tool] + list(args), capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def expect(lines, tool, args, title, rc_want, markers):
    """Append one captured section, and refuse the whole record if it does not say what its heading claims."""
    rc, out = run(tool, *args)
    missing = [m for m in markers if m not in out]
    problems = [] if rc == rc_want else ["exit %d, expected %d" % (rc, rc_want)]
    if missing:
        problems.append("no section output contains " + ", ".join(repr(m) for m in missing))
    lines.append("== " + title)
    lines.append("$ python check-arm-identity.py " + " ".join(args))
    lines.append(out.rstrip("\n"))
    lines.append("rc=%d" % rc)
    lines.append("")
    if problems:
        raise SystemExit("ABORT %s — %s, so the composite record would be lying" % (title, "; ".join(problems)))
    return rc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tool", required=True)
    ap.add_argument("--bundle", required=True)
    ap.add_argument("--prefix", required=True)
    ap.add_argument("--lane", required=True)
    ap.add_argument("--wt", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--subject", default="arm script", help="passed through to the tool, so the same recorder can bind "
                                                            "another shipped file; the default keeps the arm record's bytes")
    ap.add_argument("--control-token", default=None,
                    help="passed through to the tool; when given, two token controls are appended")
    ap.add_argument("--headline", default=None, help="first line of the record; defaults to the arm-script wording")
    ap.add_argument("--section1", default="the shipped copy against the file the armed queue is running right now "
                                         "(this must read identical)")
    ap.add_argument("--lane1-label", default="live lane copy",
                    help="the tool prints its lane claim only under this exact label, so another subject must rename it")
    ap.add_argument("--prefix-label", default="pre-fix committed copy")
    ap.add_argument("--c1title", default="control 1: the same tool against the copy this bundle carried before the parse "
                                         "fix, exported from its commit (must refuse, so the run above is not a tool "
                                         "that calls anything identical)")
    a = ap.parse_args()
    for p, w in ((a.tool, "tool"), (a.bundle, "bundle"), (a.prefix, "prefix"), (a.lane, "lane")):
        if not os.path.isfile(p):
            raise SystemExit("ABORT the %s path names no file: %s" % (w, p))
    head = subprocess.run(["git", "-C", a.wt, "rev-parse", "--short", "HEAD"],
                          capture_output=True, text=True).stdout.strip()
    dirty = len([x for x in subprocess.run(["git", "-C", a.wt, "status", "--porcelain"],
                                           capture_output=True, text=True).stdout.splitlines() if x.strip()])
    empty = os.path.join(tempfile.gettempdir(), "arm-identity-empty-control.ps1")
    open(empty, "wb").close()

    subj_up = a.subject.upper()
    tokargs = () if not a.control_token else ("--control-token", a.control_token)
    # Labels are appended last in each section's argv, because argparse takes the final occurrence: putting them in the
    # shared block used to overwrite a section's own `--lane-label`, so control 1 printed "file that ran" for a copy
    # exported from an older commit.
    subjargs = () if a.subject == "arm script" else ("--subject", a.subject,)
    lines = [
        a.headline or
        "SC-33: proof that the arm script this branch carries is the text the live lane ran, plus the controls that show",
        "the comparison can see a difference and refuses to measure a file that is not there. Every indented block below is",
        "check-arm-identity.py's own stdout from a real run, in the order the recorder drove them.",
        "Head %s | worktree dirty lines %d | %s | Python %s | checkout %s"
        % (head, dirty, datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           sys.version.split()[0], a.wt),
        "Digests are over CRLF-normalised bytes; the tool reads the lane folder and never writes to it.",
        "",
    ]
    # The default label is what the tool prints anyway, so it is only added to the argv when the caller changes it —
    # otherwise the echoed command line in section 1 would differ from the one the parked record shows for no reason.
    lane1args = () if a.lane1_label == "live lane copy" else ("--lane-label", a.lane1_label)
    expect(lines, a.tool,
           ("--bundle", a.bundle, "--lane", a.lane, "--drift-control") + subjargs
           + lane1args + tokargs,
           a.section1, 0, ["%s IDENTITY HOLDS" % subj_up, "convicted (differs from both sides above)"])
    expect(lines, a.tool,
           ("--bundle", a.bundle, "--lane", a.prefix) + subjargs + ("--lane-label", a.prefix_label,),
           a.c1title, 1, ["%s IDENTITY DOES NOT HOLD" % subj_up, "DRIFT"])
    expect(lines, a.tool, ("--bundle", a.bundle, "--lane", "./definitely-not-here.ps1") + subjargs,
           "control 2: a path that names no file (must refuse before hashing anything)",
           1, ["ABORT the lane path names no file"])
    expect(lines, a.tool, ("--bundle", a.bundle, "--lane", empty) + subjargs,
           "control 3: an empty file, which would otherwise be a vacuous comparison",
           1, ["ABORT the lane path is empty"])
    if a.control_token:
        # The two ways this recorder's own control can go vacuous were both hit for real: a token that is not in the
        # file replaces nothing, and an all-lowercase token "lower-cases" itself. Both must abort, not print "convicted".
        expect(lines, a.tool,
               ("--bundle", a.bundle, "--lane", a.lane, "--drift-control", "--control-token", "zzz-not-in-any-file")
               + subjargs + lane1args,
               "control 4: a drift-control token that occurs nowhere in the compared text (must abort rather than "
               "report a mutation it did not make)",
               1, ["ABORT the drift control token"])
        lowtok = next((m.group(0) for m in re.finditer(r"[a-z_]{5,}",
                                                       open(a.bundle, "rb").read().decode("utf-8", "replace"))), None)
        if not lowtok:
            raise SystemExit("ABORT no all-lowercase token of five letters was found in %s, so control 5 would be "
                             "quoting a state the file cannot produce" % a.bundle)
        expect(lines, a.tool,
               ("--bundle", a.bundle, "--lane", a.lane, "--drift-control", "--control-token", lowtok)
               + subjargs + lane1args,
               "control 5: the all-lowercase token %r, whose case flip would be a no-op (must abort for the same reason "
               "as control 4 — this is the state the first watcher run landed in)" % lowtok,
               1, ["no upper-case character to flip"])
    text = "\n".join(lines).rstrip("\n") + "\n"
    with open(a.out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    raw = open(a.out, "rb").read()
    print(text, end="")
    print("WROTE %s (%d B, CR %d)" % (os.path.basename(a.out), len(raw), raw.count(b"\r")))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", newline=chr(10))
    sys.exit(main())
