"""Park the two CI instruments' selftests into one head-bound record, with the bytes each verdict was drawn from.

Why a tool instead of a typed note: `ci-selftests-<head>.txt` is cited by the PR body as the proof that the census and
the red attributor judge planted states, and the first version of that record was written by hand — so it could name a
head, a time, and a "9 and 6 states" count that no file could be re-derived from. Here every number comes out of a
subprocess that this run actually started, and each tool is pinned by the newline-normalised sha256 of the source it
just executed, which is the rule the rest of the bundle follows (see `record-body-selftest.py`).

Run: py -X utf8 park-ci-selftests.py            # head = the gate worktree's HEAD, printed with its source
     py -X utf8 park-ci-selftests.py <head9>    # explicit, refused unless it is that worktree's head
"""
import datetime
import hashlib
import pathlib
import subprocess
import sys

MS = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\merge-seq")
SP = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\sc33-probe")
WT = MS / "wt-2480"
TOOLS = (("ci-census-sc33.py", SP / "ci-census-sc33.py", [str(SP / "ci-census-sc33.py"), "--selftest"]),
         ("blame-ci-red-carried15.py", SP / "blame-ci-red-carried15.py",
          [str(SP / "blame-ci-red-carried15.py"), "--selftest"]))
ARGS = [a for a in sys.argv[1:] if not a.startswith("--")]

worktree = subprocess.run(["git", "-C", str(WT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
if not worktree:
    raise SystemExit("ABORT %s does not resolve to a head, so the record cannot bind to one" % WT.name)
if ARGS and not worktree.lower().startswith(ARGS[0].lower()):
    raise SystemExit("ABORT the gate worktree sits at %s, not %s - a record named for a head this worktree does not "
                     "hold is the remembered-value defect this tool exists to remove" % (worktree[:9], ARGS[0][:9]))
head = worktree[:9]
head_source = "git -C %s rev-parse HEAD -> %s" % (WT.name, worktree[:9])
stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")


def digest(path):
    """Normalised sha256: this host checks files out with CRs, so a raw byte hash fails on a Linux runner."""
    raw = path.read_bytes().replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    return hashlib.sha256(raw).hexdigest()


lines = ["Selftests of the two CI instruments, run %s on head %s." % (stamp, head),
         "head source: %s" % head_source,
         "Each block below is the verbatim stdout of a subprocess this run started; each tool is pinned by the sha256 of",
         "the newline-normalised source it executed, so the record cannot be quoted for a version that no longer exists.",
         ""]
problems = 0
for label, src, cmd in TOOLS:
    r = subprocess.run([sys.executable, "-X", "utf8"] + cmd, capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    out = ((r.stdout or "") + (r.stderr or "")).replace("\r\n", "\n").replace("\r", "\n")
    states = [l for l in out.split("\n") if "states:" in l]
    verdict = [l for l in out.split("\n") if l.startswith("VERDICT:")]
    lines += ["== %s --selftest" % pathlib.Path(cmd[0]).name,
              "exit %d | %s | %s" % (r.returncode, (states[-1].strip() if states else "no states line"),
                                     (verdict[-1].strip() if verdict else "no verdict line")),
              "tool sha256 (normalised) %s" % digest(src), ""]
    lines += ["  " + l for l in out.rstrip("\n").split("\n")]
    lines.append("")
    if r.returncode or not verdict or "PROBLEM" in out or "NEEDS REPAIR" in out:
        problems += 1
        lines.append("  ! %s did not pass its own selftest" % label)

if problems:
    raise SystemExit("ABORT %d instrument(s) went red under their own selftest - the record was not parked" % problems)

out_path = SP / ("ci-selftests-%s.txt" % head)
out_path.write_text("\n".join(lines).rstrip("\n") + "\n", encoding="utf-8", newline="\n")
raw = out_path.read_bytes()
print("parked %d selftest blocks for head %s (source: %s)" % (len(TOOLS), head, head_source))
print("WROTE %s (%d B, CR %d)" % (out_path, len(raw), raw.count(b"\r")))
print("VERDICT: CI SELFTESTS PARKED WITH THEIR BYTES")
