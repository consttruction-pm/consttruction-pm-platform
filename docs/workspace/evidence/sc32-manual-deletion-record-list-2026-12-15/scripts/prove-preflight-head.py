"""Prove that preflight-stage-files.py refuses to certify names for a head that is not the worktree's.

Why: the tool used to default to a literal head sha. When the branch was carried to `74aebc8c8`, that default made the
current records read MISSING and would have certified a set of names staging never asks for — a green preflight about a
tree that does not exist. The repair reads the head from the same worktree `stage-2480-evidence.py` pins and refuses an
argument that disagrees. This drives the real CLI over three states and writes the transcript with newline="\n", because a
shell `>` on this host converts LF to CRLF and the staging guard refuses a CR-carrying source.

States: bare (derives the bound head, must pass), explicit bound head (must pass), stale head (must refuse with the named
reason and no verdict), and — only while the bundle's own evidence commit sits above origin — that commit as an explicit
argument, which must also refuse. Nothing here stages, commits, pushes, or reads memory.

Run: py -X utf8 prove-preflight-head.py
"""
import pathlib
import re
import subprocess
import sys
from datetime import datetime, timezone

LANE = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\merge-seq")
TOOL = LANE / "preflight-stage-files.py"
WT = LANE / "wt-2480"
RECORD = LANE / "preflight-head-guard.txt"
STALE = "43a556b5a"          # the head this branch carried before main arrived with product paths
EVIDENCE_SUBJECT = (re.search(r'^EVIDENCE_SUBJECT = "([^"]+)"',
                              (LANE / "stage-2480-evidence.py").read_text(encoding="utf-8"), re.M)
                    or [None, ""])[1]


def run(args):
    r = subprocess.run([sys.executable, "-X", "utf8", str(TOOL)] + args, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=600)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


head = subprocess.run(["git", "-C", str(WT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
if len(head) != 40:
    print("ABORT cannot read the worktree head")
    sys.exit(1)
cur = head[:9]
par = subprocess.run(["git", "-C", str(WT), "rev-parse", "HEAD^"], capture_output=True, text=True).stdout.strip()[:9]
subj = subprocess.run(["git", "-C", str(WT), "show", "-s", "--format=%s", "HEAD"], capture_output=True,
                      text=True).stdout.strip()
_branch_m = re.search(r'^BRANCH = "([^"]+)"',
                      (LANE / "stage-2480-evidence.py").read_text(encoding="utf-8"), re.M)
_branch = _branch_m.group(1) if _branch_m else ""
origin = (subprocess.run(["git", "-C", str(WT), "rev-parse", "origin/%s" % _branch], capture_output=True,
                         text=True).stdout.strip()[:9] if _branch else "")
if not _branch or not origin:
    # Without origin the bound-head rule silently degrades to "the worktree head", which is the very failure this probe
    # exists to catch, so it refuses rather than runs half-blind.
    print("ABORT cannot read origin/%s from the gate worktree; the bound-head rule would be unverifiable" % (_branch or "?"))
    sys.exit(1)
# The same rule, re-derived here instead of imported, so the probe can convict the preflight when the two drift: the
# records bind to the worktree head, except above the bundle's own unpushed evidence commit.
want = par if (subj.startswith(EVIDENCE_SUBJECT) and origin == par) else cur
if want == STALE:
    print("ABORT the stale control is not stale: the records are bound to %s" % STALE)
    sys.exit(1)
# A record that ships inside the evidence commit cannot name that commit's own sha: the sha moves every time the bundle
# is amended, so the transcript would describe a tip that no longer exists. Above the unpublished commit the probe names
# it by role and keeps the bound head as the identity.
shown = cur if want == cur else "the unpublished evidence commit"

results, problems = [], []
rc, out = run([])
n_sources = re.search(r"pre-flight of (\d+) staged sources, head ([0-9a-f]{9})", out)
derived = n_sources.group(2) if n_sources else "?"
counts = len(re.findall(r"^\s+ok\s+", out, re.M))
missing = re.findall(r"^\s+MISSING\s+(\S+)", out, re.M)
ok1 = rc == 0 and derived == want and "VERDICT: SOURCES READY FOR STAGING" in out and not missing
results.append(("bare run derives the bound head", ok1,
                "rc=%d derived=%s want=%s (worktree %s, origin %s) ok-lines=%d missing=%d"
                % (rc, derived, want, shown, origin, counts, len(missing))))
if not ok1:
    problems.append("bare")

rc2, out2 = run([want])
ok2 = rc2 == 0 and "VERDICT: SOURCES READY FOR STAGING" in out2 and "ABORT" not in out2
results.append(("explicit bound head accepted", ok2, "rc=%d" % rc2))
if not ok2:
    problems.append("explicit")

rc3, out3 = run([STALE])
ok3 = (rc3 != 0 and out3.startswith("ABORT") and STALE in out3 and want in out3
       and "VERDICT" not in out3 and "pre-flight of" not in out3)
results.append(("stale head refused before any check", ok3, "rc=%d | %s" % (rc3, out3.strip()[:110])))
if not ok3:
    problems.append("stale control")

if want != cur:
    # Only reachable while the evidence commit sits above origin: a preflight that followed HEAD blindly would certify a
    # set of `*-aea14153a.txt` names that no instrument ever wrote, exactly the failure the bound-head rule exists to stop.
    rc4, out4 = run([cur])
    ok4 = (rc4 != 0 and out4.startswith("ABORT") and cur in out4 and want in out4
           and "VERDICT" not in out4 and "pre-flight of" not in out4)
    results.append(("the unpushed evidence commit itself refused", ok4,
                "rc=%d | %s" % (rc4, out4.strip()[:120].replace(cur, "HEAD"))))
    if not ok4:
        problems.append("evidence-commit control")

lines = [
    "Preflight head-guard transcript, %s, worktree %s, bound head %s. %d states driven against `%s`."
    % (datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), shown, want, len(results), TOOL.name),
    "The tool previously defaulted to a literal head, so after the carry it reported the current head-bound records as "
    "MISSING while certifying names for a tree that no longer exists. It now reads the head from the worktree that "
    "`stage-2480-evidence.py` pins, and an explicit argument must agree with it.",
    "Where the worktree sits on the bundle's own unpublished evidence commit its sha is written as HEAD, because that "
    "sha moves each time the bundle is amended and this record ships inside it.",
    "The bound head is the worktree head, with one exception: while the worktree sits on the bundle's own evidence "
    "commit (subject `%s…`, parent == origin), the head-bound records describe the parent, and %s is what the tool must "
    "certify. Origin carries %s." % (EVIDENCE_SUBJECT, want, origin),
    "The stale control is the head this branch carried before main's product commit arrived: %s." % STALE,
    "",
]
for label, ok, detail in results:
    lines.append("  %-42s %-4s %s" % (label, "OK" if ok else "FAIL", detail))
lines += ["", "problems: %d" % len(problems),
          "VERDICT: %s" % ("PREFLIGHT HEAD GUARD PROVEN" if not problems else "PREFLIGHT HEAD GUARD NEEDS REPAIR")]
RECORD.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
raw = RECORD.read_bytes()
for label, ok, detail in results:
    print("  %-42s %-4s %s" % (label, "OK" if ok else "FAIL", detail))
print("WROTE %s (%d B, CR %d)" % (RECORD, len(raw), raw.count(b"\r")))
print("VERDICT: %s" % ("PREFLIGHT HEAD GUARD PROVEN" if not problems and raw.count(b"\r") == 0
                       else "PREFLIGHT HEAD GUARD NEEDS REPAIR"))
sys.exit(0 if not problems and raw.count(b"\r") == 0 else 1)
