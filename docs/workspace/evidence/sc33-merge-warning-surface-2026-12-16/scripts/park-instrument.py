"""Park an instrument's own stdout in the evidence bundle under a header that names the tree it ran on.

Why not paste: a transcript retyped or reworded by hand is a claim about what the tool printed. This wrapper runs the
command as given, copies its bytes verbatim, and adds only lines it derived itself — head, dirty count, interpreter,
UTC timestamp, and the argv it launched. The instrument's own VERDICT line stays the last verdict in the file, so a
reader can tell the record's conclusion came from the tool and not from the wrapper.

Two modes. The default launches the instrument and captures it. `--transcript` files a transcript the instrument
already wrote itself to disk, which is the only honest way to park a long-running watcher: re-running it to satisfy a
wrapper would burn another half hour of GitHub polling and could answer a different question than the one that was
waiting. In that mode nothing is executed, the bytes are copied verbatim, and the file must already carry its own
`Ran:` provenance line and a verdict — a pasted claim has neither, so it is refused.

Usage:
  python park-instrument.py --root <checkout> --out <file> --title "<one line, what is being measured>" -- <argv...>
  python park-instrument.py --root <checkout> --out <file> --title "<one line>" --transcript <file the tool wrote>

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


def header(title, root, ran, body, exit_note):
    head = git(root, "rev-parse", HEAD_ARG)
    if len(head) != 40:
        raise SystemExit("ABORT cannot resolve HEAD of %s, so this record could not name its tree" % root)
    dirty = len([l for l in git(root, "status", "--porcelain=v1").splitlines() if l.strip()])
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if "VERDICT" not in body and "PASS" not in body and "OK" not in body:
        raise SystemExit("ABORT the instrument printed no verdict, so there is nothing to park:\n" + body[:400])
    lines = [
        "%s" % title,
        "Head %s | worktree dirty lines %d | %s | Python %s | checkout %s."
        % (head[:9], dirty, stamp, sys.version.split()[0], os.path.abspath(root)),
        "Ran: %s" % ran,
        exit_note,
        "",
        body.rstrip("\n"),
        "",
    ]
    return "\n".join(lines) + "\n"


HEAD_ARG = "HEAD"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--title", required=True)
    ap.add_argument("--transcript", help="file this existing instrument-written transcript instead of launching anything")
    ap.add_argument("argv", nargs=argparse.REMAINDER)
    a = ap.parse_args()
    if a.transcript:
        # Nothing is executed in this branch, so the only claim it makes is about bytes that already exist on disk.
        if not os.path.isfile(a.transcript):
            raise SystemExit("ABORT refusing to park a transcript that does not exist: %s" % a.transcript)
        raw = open(a.transcript, "rb").read()
        if not raw:
            raise SystemExit("ABORT refusing to park an empty transcript: %s" % a.transcript)
        if b"\r" in raw:
            raise SystemExit("ABORT the transcript carries %d CR byte(s); park the LF form so the bundle stays "
                             "newline-clean" % raw.count(b"\r"))
        body = raw.decode("utf-8", "replace")
        if "Ran:" not in body:
            raise SystemExit("ABORT the transcript names no command, so the record could not say what produced it: "
                             "%s" % os.path.basename(a.transcript))
        text = header(a.title, a.root, "existing transcript %s (the instrument mirrored its own lines there; "
                                      "nothing was re-run)" % os.path.basename(a.transcript),
                      body, "Everything below this line is the transcript's own bytes, copied verbatim; no process "
                            "was launched by this wrapper.")
        with open(a.out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        print(text, end="")
        print("WROTE %s (%d B, CR %d, from %d B of transcript)"
              % (os.path.basename(a.out), len(text.encode("utf-8")), text.count("\r"), len(raw)))
        return 0
    cmd = [x for x in a.argv if x != "--"]
    if not cmd:
        raise SystemExit("ABORT nothing to run — pass the instrument after --, or use --transcript")
    if not os.path.isfile(cmd[0]):
        raise SystemExit("ABORT refusing to park a record for a launcher I cannot find: %s" % cmd[0])
    # The launcher being real says nothing about the script it was handed: `python missing.py` exits 1 with a stderr
    # note and no transcript, which the no-verdict guard would also catch, but a named-file refusal says what actually
    # went wrong instead of making a reader open the log to find out.
    #
    # Only positional script arguments are checked. An earlier version tested every argument ending in `.py`, which
    # refused a perfectly good run because an option's *value* ended that way — `--bundle-label "scripts/watch-ci.py"`
    # is a label, not a file to open. An argument that follows a long flag is therefore a value and gets skipped.
    for i, arg in enumerate(cmd[1:], start=1):
        if not arg.endswith((".py", ".ps1", ".mjs", ".js")):
            continue
        prev = cmd[i - 1] if i else ""
        if prev.startswith("--") and "=" not in prev and prev != "--":
            continue
        if not os.path.isfile(arg):
            raise SystemExit("ABORT refusing to park a record for an instrument I cannot find: %s" % arg)
    if len(git(a.root, "rev-parse", HEAD_ARG)) != 40:
        # Checked before anything runs, as it was before the transcript mode existed: launching a suite whose record
        # cannot name its tree spends the run and yields nothing.
        raise SystemExit("ABORT cannot resolve HEAD of %s, so this record could not name its tree" % a.root)
    run = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                         cwd=os.getcwd())
    body = (run.stdout or "") + (("\n== stderr\n" + run.stderr) if (run.stderr or "").strip() else "")
    text = header(a.title, a.root, " ".join(os.path.basename(x) if x.endswith(".py") else x for x in cmd),
                  body, "Everything below this line is the instrument's own stdout, copied byte for byte; exit code %d."
                        % run.returncode)
    with open(a.out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    print(text, end="")
    print("WROTE %s (%d B, CR %d, instrument exit %d)"
          % (os.path.basename(a.out), len(text.encode("utf-8")), text.count("\r"), run.returncode))
    return run.returncode


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", newline=chr(10))
    sys.exit(main())

