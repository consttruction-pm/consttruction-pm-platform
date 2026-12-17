"""Park an instrument's own stdout in the evidence bundle under a header that names the tree it ran on.

Why not paste: a transcript retyped or reworded by hand is a claim about what the tool printed. This wrapper runs the
command as given, copies its bytes verbatim, and adds only lines it derived itself — head, dirty count, interpreter,
UTC timestamp, and the argv it launched. The instrument's own VERDICT line stays the last verdict in the file, so a
reader can tell the record's conclusion came from the tool and not from the wrapper.

Usage:
  python park-instrument.py --root <checkout> --out <file> --title "<one line, what is being measured>" -- <argv...>

The instrument runs from the directory this wrapper was launched from, because that is where the paths in its argv were
written; --root only selects the tree the record names in its header. Conflating them made an early run "measure" a
script that did not exist at the measured root, and the refusal caught it.
"""
import argparse
import datetime
import os
import subprocess
import sys


def git(root, *args):
    return subprocess.run(["git", "-C", root] + list(args), capture_output=True, text=True).stdout.strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--title", required=True)
    ap.add_argument("argv", nargs=argparse.REMAINDER)
    a = ap.parse_args()
    cmd = [x for x in a.argv if x != "--"]
    if not cmd:
        raise SystemExit("ABORT nothing to run — pass the instrument after --")
    if not os.path.isfile(cmd[0]):
        raise SystemExit("ABORT refusing to park a record for a launcher I cannot find: %s" % cmd[0])
    # The launcher being real says nothing about the script it was handed: `python missing.py` exits 1 with a stderr
    # note and no transcript, which the no-verdict guard would also catch, but a named-file refusal says what actually
    # went wrong instead of making a reader open the log to find out.
    for arg in cmd[1:]:
        if arg.endswith((".py", ".ps1", ".mjs", ".js")) and not os.path.isfile(arg):
            raise SystemExit("ABORT refusing to park a record for an instrument I cannot find: %s" % arg)
    head = git(a.root, "rev-parse", "HEAD")
    if len(head) != 40:
        raise SystemExit("ABORT cannot resolve HEAD of %s, so this record could not name its tree" % a.root)
    short = head[:9]
    dirty = len([l for l in git(a.root, "status", "--porcelain=v1").splitlines() if l.strip()])
    run = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                         cwd=os.getcwd())
    body = (run.stdout or "") + (("\n== stderr\n" + run.stderr) if (run.stderr or "").strip() else "")
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    lines = [
        "%s" % a.title,
        "Head %s | worktree dirty lines %d | %s | Python %s | checkout %s."
        % (short, dirty, stamp, sys.version.split()[0], os.path.abspath(a.root)),
        "Ran: %s" % " ".join(os.path.basename(x) if x.endswith(".py") else x for x in cmd),
        "Everything below this line is the instrument's own stdout, copied byte for byte; exit code %d." % run.returncode,
        "",
        body.rstrip("\n"),
        "",
    ]
    text = "\n".join(lines) + "\n"
    if "VERDICT" not in body and "PASS" not in body and "OK" not in body:
        raise SystemExit("ABORT the instrument printed no verdict, so there is nothing to park:\n" + body[:400])
    with open(a.out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    print(text, end="")
    print("WROTE %s (%d B, CR %d, instrument exit %d)"
          % (os.path.basename(a.out), len(text.encode("utf-8")), text.count("\r"), run.returncode))
    return run.returncode


if __name__ == "__main__":
    sys.exit(main())
