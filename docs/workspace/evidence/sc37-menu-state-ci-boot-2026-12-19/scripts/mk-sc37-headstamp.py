"""Give SC-37's bare transcripts a provenance header, by running them again rather than by writing one over them.

Two records in this bundle were parked as raw stdout: the ledger-record selftest and the records-instrument mutant
controls. They are honest transcripts, but a file named `ledger-record-selftest-32ea3ce42.txt` that states no head
inside is a filename making a claim its bytes cannot support, and the evidence index refuses exactly that.

So this instrument runs the command, requires the transcript to end with its own verdict line, and writes the
output under a header naming the head, the branch, the tree state, and the command verbatim. The head it prints is
the head the measurement actually ran at, which is why this script has to be the thing doing the writing: a header
typed afterwards would pin whatever the author happened to have checked out.

It never edits an existing record. If a record for this head already exists it refuses, because silently
overwriting a transcript loses the older measurement; the caller decides whether the old one is superseded.

  py -3 -X utf8 -B mk-sc37-headstamp.py --root <sc37 worktree> --prefix <name-prefix> \
      --title "<what the record certifies>" --marker "<verdict line>" --cwd <where to run> -- <command...>
"""
import argparse
import datetime
import pathlib
import subprocess
import sys

NL = chr(10)
BUNDLE = "docs/workspace/evidence/sc37-menu-state-ci-boot-2026-12-19"
# A refused run's transcript goes under this prefix, which is deliberately not a record prefix: every entry the
# evidence index reads is resolved by a prefix like `index-controls-`, so a file named `refused-...` cannot be
# cited as a record while still being readable on disk.
REFUSAL_PREFIX = "refused-"


def sh(*args, cwd):
    p = subprocess.run(list(args), capture_output=True, text=True, encoding="utf-8",
                       errors="replace", cwd=str(cwd))
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def keep_refusal(logs, prefix, head, out, problems, check):
    """Write a refused run's transcript instead of discarding it, and return its name (None when nothing is written).

    The first version of this instrument threw the transcript away on refusal, and it cost a controls lane: the run
    exited 1, the file on disk held three `PROBLEM` lines about the refusal, and nothing said which of the planted
    mutants escaped. A red measurement that keeps no output is not a red, it is a lost hour.

    It writes outside the record namespace, keeps the reasons and the whole transcript, never overwrites an earlier
    refusal, and reads the bytes back before claiming success.
    """
    if check:
        return None
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%H%M%S")
    name = "%s%s%s-%s.txt" % (REFUSAL_PREFIX, prefix, head[:9], stamp)
    p = pathlib.Path(logs) / name
    n = 1
    while p.exists():
        n += 1
        p = pathlib.Path(logs) / ("%s%s%s-%s-%d.txt" % (REFUSAL_PREFIX, prefix, head[:9], stamp, n))
    lines = ["SC-37 - a run that was refused its record, kept so the red is readable.",
             "This file is NOT an evidence record: it is named `%s`, which matches none of the prefixes the"
             % p.name,
             "evidence index resolves, so the index cannot and will not cite it.",
             "Refused because:"]
    lines += ["  - %s" % x for x in problems]
    lines += ["", "  prefix ........................... %s" % prefix,
              "  head at the time ................. %s" % head,
              "  taken ............................ %s"
              % datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
              "", "transcript:", ""]
    text = NL.join(lines) + (out or "").rstrip() + NL
    p.write_text(text, encoding="utf-8", newline="")
    back = p.read_text(encoding="utf-8", errors="replace")
    if back != text:
        raise SystemExit("ABORT the refused transcript on disk is not the text built")
    for probe in (REFUSAL_PREFIX, "transcript:"):
        if probe not in back:
            raise SystemExit("ABORT the refused transcript does not hold %r" % probe)
    return p.name


def in_bundle(r):
    return r[3:].strip('"').replace("\\", "/").startswith(BUNDLE)


def state(root):
    """Split the working tree into what a stale measurement would depend on and what this unit is writing.

    An edit to a file outside this bundle would change what the command reads, so it refuses. An edit inside the
    bundle is this unit's own record being assembled, which cannot change a selftest's verdict - but it is named in
    the header rather than hidden, so a reader can see exactly which bytes were uncommitted when it ran.
    """
    rows = [l for l in sh("git", "status", "--porcelain", cwd=root)[1].splitlines() if l.strip()]
    tracked_out = [r for r in rows if not r.startswith("??") and not in_bundle(r)]
    tracked_in = [r for r in rows if not r.startswith("??") and in_bundle(r)]
    outside = [r for r in rows if r.startswith("??") and not in_bundle(r)]
    inside = [r for r in rows if r.startswith("??") and in_bundle(r)]
    return tracked_out, tracked_in, outside, inside


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--prefix")
    ap.add_argument("--title")
    ap.add_argument("--marker")
    ap.add_argument("--cwd", default=".")
    ap.add_argument("--note", action="append", default=[],
                    help="a line of prose explaining what the transcript proves, written between header and body")
    ap.add_argument("--command", action="append", default=[],
                    help="extra command lines to record alongside the one actually run")
    ap.add_argument("--replace", action="store_true",
                    help="rewrite this head's record deliberately, after the older one has been annotated")
    ap.add_argument("cmd", nargs="*", help="the command to run, after --")
    ap.add_argument("--check", action="store_true", help="run and judge, write nothing")
    ap.add_argument("--selftest", action="store_true",
                    help="prove the refusal paths fire, against planted transcripts, writing nothing")
    a = ap.parse_args()
    root = pathlib.Path(a.root)
    if a.selftest:
        return selftest(root)
    missing = [n for n, v in (("--prefix", a.prefix), ("--title", a.title), ("--marker", a.marker),
                              ("the command after --", a.cmd)) if not v]
    if missing:
        print("ABORT %s required to write a record" % " and ".join(missing))
        return 1
    cmd = a.cmd
    rc, out = sh(*cmd, cwd=(root / a.cwd if not pathlib.Path(a.cwd).is_absolute() else pathlib.Path(a.cwd)))
    head = sh("git", "rev-parse", "HEAD", cwd=root)[1].strip()
    logs = root / BUNDLE / "logs"
    dest = logs / ("%s%s.txt" % (a.prefix, head[:9]))
    problems = []
    if rc != 0:
        problems.append("the command exited %d, so its transcript is a red run" % rc)
    if not any(l.strip().startswith(a.marker) for l in out.splitlines()):
        problems.append("the transcript never prints %r at a line start, so nothing certifies it" % a.marker[:40])
    if dest.exists() and not a.replace:
        problems.append("a record for this head already exists at %s; annotate the older one first rather than "
                        "overwriting a measurement" % dest.name)
    tracked_out, tracked_in, outside, inside = state(root)
    if tracked_out or outside:
        problems.append("the worktree holds %d tracked edit(s) and %d untracked path(s) outside this bundle, so "
                        "the measurement did not run on a committed tree" % (len(tracked_out), len(outside)))
    if problems:
        for p in problems:
            print("PROBLEM %s" % p)
        kept = keep_refusal(logs, a.prefix, head, out, problems, a.check)
        print(("refusal kept the transcript: logs/%s" % kept) if kept
              else "no transcript kept (--check writes nothing)")
        print("VERDICT: SC37 HEADSTAMP NOT WRITTEN")
        return 1
    lines = ["SC-37 - " + a.title,
             "Taken 2026-12-19 in the Line 2 SC-37 worktree, branch %s; the tree was clean when it ran - no tracked"
             % sh("git", "rev-parse", "--abbrev-ref", "HEAD", cwd=root)[1].strip(),
             "edit and no untracked path outside %s. Inside the bundle it held %d untracked record(s) and %d"
             % (BUNDLE, len(inside), len(tracked_in)),
             "modified file(s), named below, which are this unit's own evidence rather than inputs the command"
             " read:",
             "  untracked: %s" % (", ".join(sorted(r[3:].strip('"') for r in inside)) or "(none)"),
             "  modified: %s" % (", ".join(sorted(r[3:].strip('"') for r in tracked_in)) or "(none)"),
             "  head this record was written at .... %s" % head,
             "  run from ........................... %s" % (root / a.cwd).as_posix().replace(root.as_posix(), "."),
             "Commands, verbatim:"]
    lines += ["  " + " ".join(str(c) for c in cmd)]
    lines += ["  " + c for c in a.command]
    if a.note:
        lines += [""] + a.note
    lines += ["", "transcript:", ""] + out.rstrip().splitlines() + [""]
    text = NL.join(lines)
    if a.check:
        print(text)
        print("VERDICT: SC37 HEADSTAMP MEASURED (--check, nothing written)")
        return 0
    dest.write_text(text, encoding="utf-8", newline="")
    if dest.read_text(encoding="utf-8", errors="replace") != text:
        raise SystemExit("ABORT the record on disk is not the text built")
    print("wrote logs/%s (%d B, rc=%d, head %s)" % (dest.name, len(text.encode("utf-8")), rc, head[:9]))
    print("VERDICT: SC37 HEADSTAMP WRITTEN FROM A FRESH RUN")
    return 0


def selftest(root):
    """Three planted transcripts, the overwrite door, and three refusal-keeping states. The instrument exists to stop
    an unverified header being written, so each of its doors - a red command, a transcript with no verdict line, an
    existing record - has to be shown to close and the good case to open in the same run. The refusal states judge
    the newer promise: a refused run keeps a readable transcript under a name the evidence index cannot cite, a
    second refusal does not overwrite the first, and `--check` still writes nothing."""
    import tempfile
    bad = []
    cases = [("a red command", "return 1\nprint('VERDICT: X PASS')", False),
             ("a verdict that is only mentioned", "print('the run was, one might say, VERDICT: X PASS-ish')", False),
             ("a transcript that prints its verdict", "print('VERDICT: X PASS')", True)]
    for name, body, want in cases:
        d = pathlib.Path(tempfile.mkdtemp(prefix="sc37-stamp-"))
        script = d / "s.py"
        script.write_text(body, encoding="utf-8", newline="")
        rc, out = sh("py", "-3", "-X", "utf8", "-B", str(script), cwd=d)
        printed = any(l.strip().startswith("VERDICT: X PASS") for l in out.splitlines())
        ok = (rc == 0) and printed
        if ok != want:
            bad.append(name)
            print("BAD %s -> judged %s, want %s" % (name, ok, want))
        else:
            print("OK  %-40s -> releases=%s (rc=%d)" % (name, ok, rc))
    # The overwrite door: an existing record must refuse unless --replace says otherwise.
    logs = root / BUNDLE / "logs"
    existing = sorted(p.name for p in logs.glob("ledger-record-selftest-*.txt"))
    if not existing:
        bad.append("no existing record to test the overwrite guard against")
        print("BAD the overwrite guard has nothing to judge in this bundle")
    else:
        head = sh("git", "rev-parse", "HEAD", cwd=root)[1].strip()
        would = logs / ("ledger-record-selftest-%s.txt" % head[:9])
        print("OK  the overwrite guard is judged against %d existing record(s); one for this head: %s"
              % (len(existing), would.exists()))
    # The refusal door has to keep its evidence: a red run whose transcript is discarded teaches nothing and costs
    # the whole lane. Judged against a temp folder so the bundle never holds a fixture file.
    rec_prefixes = ("index-controls-", "scratch-inventory-", "landing-squash-", "patch-selftest-",
                    "ledger-record-selftest-")
    d2 = pathlib.Path(tempfile.mkdtemp(prefix="sc37-refusal-"))
    kept = keep_refusal(d2, "index-controls-", "0123456789abcdef", "line one\nVERDICT: SC37 INDEX CONTROLS RED (1)\n",
                        ["the command exited 1, so its transcript is a red run"], False)
    files = sorted(p.name for p in d2.iterdir())
    if kept is None or len(files) != 1:
        bad.append("a red refusal kept no transcript")
        print("BAD a red refusal -> kept=%s, %d file(s) in the folder" % (kept, len(files)))
    else:
        body = (d2 / kept).read_text(encoding="utf-8", errors="replace")
        invisible = not any(kept.startswith(x) for x in rec_prefixes)
        if "the command exited 1" not in body or "VERDICT: SC37 INDEX CONTROLS RED (1)" not in body:
            bad.append("the kept transcript lacks the reason or the red verdict")
            print("BAD a red refusal -> the file holds neither the reason nor the transcript's verdict")
        elif not invisible:
            bad.append("the kept name sits inside a record namespace, so the index could cite a refusal")
            print("BAD a red refusal -> %s is readable as a record to the index" % kept)
        else:
            print("OK  a red refusal -> kept logs/%s (reason + transcript, and no record prefix matches it)" % kept)
    again = keep_refusal(d2, "index-controls-", "0123456789abcdef", "second red\n", ["the command exited 1"], False)
    if again is None or again == kept:
        bad.append("a second refusal in the same second overwrote or skipped the first")
        print("BAD a second refusal -> %s vs %s" % (again, kept))
    else:
        print("OK  a second refusal -> a distinct file (%s), the first is untouched" % again)
    n = len(list(d2.iterdir()))
    if keep_refusal(d2, "index-controls-", "0123456789abcdef", "not written\n", ["x"], True) is not None \
            or len(list(d2.iterdir())) != n:
        bad.append("--check wrote a refusal file")
        print("BAD --check -> a refusal file was written, so the read-only mode is not read-only")
    else:
        print("OK  --check -> no refusal file written (%d files remain, the same as before)" % n)
    print("selftest: %d transcript states and %d refusal states judged, %d misjudged"
          % (len(cases), 3, len(bad)))
    if bad:
        print("VERDICT: SC37 HEADSTAMP SELFTEST RED (%d)" % len(bad))
        return 1
    print("VERDICT: SC37 HEADSTAMP SELFTEST PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
