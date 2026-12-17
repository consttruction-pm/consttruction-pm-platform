"""Run one instrument and park its output under the head-bound filename the bundle asks for.

Why this exists: `carry-patch-proof-<head9>.txt`, `selftest-carry-record-<head9>.txt` and the render selftest record are
all demanded by `stage-2480-evidence.py`'s FILES list with the head interpolated, but the instruments that produce them
only print to stdout. A hand-typed capture is how a record ends up naming a head it never measured — the same defect that
made the preflight certify `body-selftest-aea14153a.txt`, a file for a commit nobody had measured. Here the head comes
from the gate worktree, the bytes come from a subprocess this run started, and the park refuses an output that does not
carry its own verdict.

Run: py -X utf8 park-record.py <prefix> -- <script> [args...]        # parked in this folder
     py -X utf8 park-record.py <prefix> --into <dir> -- <script> ... # parked elsewhere
     py -X utf8 park-record.py --check <prefix> -- <script> ...      # run and judge, write nothing
"""
import datetime
import hashlib
import pathlib
import re
import subprocess
import sys

MS = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\merge-seq")
WT = MS / "wt-2480"
# Line-anchored on purpose. The word ABORT appears inside sentences a record is meant to quote (the renderer judges a
# planted state whose output is "ABORT main sits above this head"), so a substring scan would refuse a clean record.
REJECT = ("NEEDS REPAIR", "MISJUDGED", "VERDICT: FAIL", "WRONG:", "SELFTEST FAILED")
RE_BAD_COUNT = re.compile(r"^(failures|problems): [1-9]", re.M)

argv = sys.argv[1:]
CHECK_ONLY = "--check" in argv
argv = [a for a in argv if a != "--check"]
if not argv or "--" not in argv:
    raise SystemExit("ABORT usage: park-record.py [--check] <prefix> [--into <dir>] -- <command> [args...]")
prefix = argv[0]
rest = argv[1:]
into = MS
if "--into" in rest:
    k = rest.index("--into")
    into = pathlib.Path(rest[k + 1]).resolve()
    rest = rest[:k] + rest[k + 2:]
if not rest or rest[0] != "--":
    raise SystemExit("ABORT the command must follow a bare --, so a record cannot be parked without naming its tool")
cmd = rest[1:]
if not cmd:
    raise SystemExit("ABORT no command given")
if not into.is_dir():
    raise SystemExit("ABORT --into %s is not a directory" % into)

worktree = subprocess.run(["git", "-C", str(WT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
if len(worktree) != 40:
    raise SystemExit("ABORT %s does not resolve to a head, so no record can be bound to one" % WT.name)
head = worktree[:9]

r = subprocess.run([sys.executable, "-X", "utf8"] + cmd, capture_output=True, text=True, encoding="utf-8",
                   errors="replace")
out = ((r.stdout or "") + (r.stderr or "")).replace("\r\n", "\n").replace("\r", "\n")
verdicts = [l for l in out.split("\n") if l.startswith("VERDICT:")]
refused = ([w for w in REJECT if w in out] + [l.strip()[:60] for l in out.split("\n") if l.startswith("ABORT ")]
           + RE_BAD_COUNT.findall(out))
print("command: %s" % " ".join(cmd))
print("head: %s (from git -C %s rev-parse HEAD)" % (head, WT.name))
print("exit %d | verdict line: %s | reject reasons: %s"
      % (r.returncode, (verdicts[-1][:96] if verdicts else "none"), ", ".join(refused) if refused else "none"))
print(out[-500:] if len(out) > 500 else out)
if r.returncode or not verdicts or refused:
    raise SystemExit("ABORT the instrument did not produce a clean verdict, so nothing was parked for %s" % head)

src = pathlib.Path(cmd[0])
digest = ""
if src.is_file():
    digest = hashlib.sha256(src.read_bytes().replace(b"\r\n", b"\n").replace(b"\r", b"\n")).hexdigest()
stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
hdr = ["# parked %s by park-record.py, bound to head %s" % (stamp, head),
       "# head source: git -C %s rev-parse HEAD -> %s" % (WT.name, worktree[:9])]
if digest:
    hdr.append("# tool sha256 (newline-normalised) %s" % digest)
body = "\n".join(hdr) + "\n" + out.rstrip("\n")
if CHECK_ONLY:
    print("check only: %d B judged, nothing written" % len(body.encode("utf-8")))
    print("VERDICT: RECORD JUDGED CLEAN (not parked)")
    sys.exit(0)
out_path = into / ("%s-%s.txt" % (prefix, head))
out_path.write_text(body + "\n", encoding="utf-8", newline="\n")
raw = out_path.read_bytes()
print("WROTE %s (%d B, CR %d)" % (out_path, len(raw), raw.count(b"\r")))
print("VERDICT: RECORD PARKED AGAINST ITS MEASURED HEAD")
