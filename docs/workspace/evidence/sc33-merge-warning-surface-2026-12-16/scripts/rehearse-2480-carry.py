"""SC-33 - one command that rehearses the #2480 carry and writes the log the PR cites.

Why this is a script and not something I did once: #2480's head still moves (it takes evidence commits while its queue
waits for a window), and a rehearsal that is not re-runnable quietly describes a merge that will no longer happen. The
wrapper resets the three conflicted files with `git checkout -m`, applies the superset resolutions, runs the checker
with its planted controls, and reports the hunk surface against *both* parents so the log names the heads it measured.

It never merges into a real branch: the scratch worktree holds the in-progress merge, and the SC-33 branch tip is
untouched. A CEILING or a red here is a rehearsal result, not a gate result.
"""
import pathlib
import re
import subprocess
import sys
from datetime import datetime, timezone

REH = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\sc33-merge-rehearsal")
PROBE = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\sc33-probe")
PY = pathlib.Path(r"C:\Users\SAAM FF\Documents\cubi-ci-tools\Python313\python.exe")
CONFLICTED = ["apps/web/src/scenario-api.ts", "apps/web/src/scenario-api.test.ts",
              "apps/web/src/scenario-merge-dialog.ts"]
OUT = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else PROBE / "rehearsal-carry-log.txt"
lines = []


def emit(s=""):
    print(s, flush=True)
    lines.append(s)
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def git(*a):
    """stdout only. Under core.autocrlf git writes "LF will be replaced by CRLF" warnings to stderr, and folding that
    into the returned text once put three warning sentences inside the list of paths the carry changes."""
    r = subprocess.run(["git", "-C", str(REH)] + list(a), capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode != 0 and r.stderr.strip():
        emit("  [git %s stderr] %s" % (" ".join(a)[:40], r.stderr.strip()[:160]))
    return r.returncode, r.stdout or ""


def run(cmd, label):
    rc = subprocess.run(cmd, cwd=str(REH), capture_output=True, text=True, encoding="utf-8", errors="replace")
    emit("=== %s (rc=%d) ===" % (label, rc.returncode))
    for l in ((rc.stdout or "") + (rc.stderr or "")).rstrip().split("\n"):
        emit("  " + l)
    return rc.returncode, (rc.stdout or "") + (rc.stderr or "")


def main():
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    emit("SC-33 rehearsal of the #2480 carry - %s" % now)
    _rc, head = git("rev-parse", "HEAD")
    _rc2, mh = git("rev-parse", "MERGE_HEAD")
    emit("rehearsal worktree %s" % REH)
    emit("HEAD (SC-33 side)  %s" % head.strip()[:9])
    emit("MERGE_HEAD (carried side) %s" % mh.strip()[:9])
    if _rc2 != 0:
        emit("ABORT no merge in progress to resolve; nothing was rehearsed")
        return 2
    mb = git("merge-base", head.strip(), mh.strip())[1].strip()
    emit("merge-base %s" % mb[:9])

    # What git itself had to say before any hand-editing: the auto-merged surface vs the conflicted surface.
    _r, staged = git("diff", "--cached", "--name-only")
    _r2, um = git("diff", "--name-only", "--diff-filter=U")
    unmerged = [f for f in um.strip().split("\n") if f]
    auto = [f for f in staged.strip().split("\n") if f and f not in unmerged]
    emit("auto-merged by git (%d): %s" % (len(auto), ", ".join(auto) or "none"))
    # The index is the authority on which paths are unmerged; `git show :path` returns nothing for them (they exist at
    # stages 1/2/3, not stage 0), which once read as "no conflicts" two lines after naming three.
    _r3, lsu = git("ls-files", "-u")
    emit("unmerged index entries (%d stages over %d path(s)): %s"
         % (len([l for l in lsu.strip().split("\n") if l]), len(unmerged), ", ".join(unmerged) or "none"))

    # Reset to the conflicted state so the rehearsal measures the same thing every run, then resolve and check.
    for f in CONFLICTED:
        git("checkout", "-m", "--", f)
    for f in CONFLICTED:
        n = (REH / f).read_text(encoding="utf-8", errors="replace").count("<<<<<<<")
        emit("  conflict hunks in working copy of %s: %d" % (f, n))
    rc_resolve, _o = run([str(PY), "-B", str(PROBE / "resolve-rehearsal-merge.py")], "resolve-rehearsal-merge.py")
    rc_check, chk = run([str(PY), "-B", str(PROBE / "check-rehearsal-merge.py")], "check-rehearsal-merge.py")

    # The resolution must be additive: neither parent loses a path, and the union is at least as large as either side.
    _r, files = git("diff", "--name-only", "HEAD", "--", "apps/web")
    kept_here = [f for f in files.strip().split("\n") if f]
    emit("paths the carry changes over the SC-33 head (%d): %s" % (len(kept_here), ", ".join(kept_here) or "none"))
    for f in CONFLICTED:
        ours = git("show", "HEAD:%s" % f)[1]
        theirs = git("show", "MERGE_HEAD:%s" % f)[1]
        merged = (REH / f).read_text(encoding="utf-8")
        emit("  %-34s ours %d B theirs %d B merged %d B | merged>=both: %s"
             % (f, len(ours.encode()), len(theirs.encode()), len(merged.encode()),
                len(merged) >= max(len(ours), len(theirs))))

    # The ledger is the shared file a merge can quietly shorten, so it is measured as a set of entry titles rather
    # than by size. Titles come from both blobs (stored with LF) and the working copy (checked out with CRLF), and
    # re.M makes the dot eat the carriage return, so comparing without stripping convicts every entry against its
    # own text. That is what a vacuous lost-zero looks like from the inside.
    rel = "docs/audit/fix-log-scenario.md"
    lo = [x.strip() for x in re.findall(r"^### (.+)$", git("show", "HEAD:%s" % rel)[1], re.M)]
    lt = [x.strip() for x in re.findall(r"^### (.+)$", git("show", "MERGE_HEAD:%s" % rel)[1], re.M)]
    lm = [x.strip() for x in re.findall(r"^### (.+)$", (REH / rel).read_text(encoding="utf-8", newline=""), re.M)]
    lost = [x for x in set(lo) | set(lt) if x not in lm]
    inv = [x for x in lm if x not in lo and x not in lt]
    dup = [x for x in set(lm) if lm.count(x) > 1]
    emit("ledger entries ours %d theirs %d merged %d | lost %d invented %d duplicated %d %s"
         % (len(lo), len(lt), len(lm), len(lost), len(inv), len(dup),
            "OK" if not (lost or inv or dup) else "PROBLEM: " + "; ".join((lost + inv + dup)[:2])[:80]))
    emit("  newest merged entry: %s" % (lm[-1][:88] if lm else "none"))
    # Recorded so nobody reads the merge as already containing this unit's entry: the SC-33 entry is spliced after the
    # carry by sc33-fixlog-splice.py, which refuses the ledger that does not yet hold SC-32's.
    emit("  SC-33 entry already in the ledger: %s (it is spliced after the carry, not merged by it)"
         % ("yes" if any(x.startswith("SC-33") for x in lm) else "no"))

    verdict = "REHEARSAL CARRY PASS" if rc_resolve == 0 and rc_check == 0 else \
              "REHEARSAL CARRY FAIL resolve=%d check=%d" % (rc_resolve, rc_check)
    emit("VERDICT: %s" % verdict)
    emit("")
    emit("Note: this is a rehearsal outside any RAM window, on the scratch worktree. It resolves #2480's tip into the")
    emit("SC-33 branch by rule (superset at every additive hunk) and proves the result parses, with the controls the")
    emit("checker plants. The real carry runs after #2480's own gates finish, and its verdict will name a pushed head.")
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return 0 if rc_resolve == 0 and rc_check == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
