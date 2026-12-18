"""Drive gate-followup.py through planted states: the clean tree must release, every mutation must be refused by name.

A gate that has only ever printed "clean" is unproven — it might be printing that for any input, which is the failure mode
this unit's other instruments were rewritten for. So each state below is a fresh copy of the real bundle with exactly one
defect planted, and the mutant must fail both the exit code and a named reason. The clean control runs first, so a refusal
that fires on everything (a broken temp copy, say) cannot be mistaken for fourteen working guards.

Usage: python gate-followup-selftest.py --gate <gate-followup.py> --wt <real worktree> --bundle <repo-relative bundle>

The byte state plants a lone CR rather than CRLF because the gate measures the bytes a commit will carry: on this host
`core.autocrlf=true` folds CRLF out of a text file on staging, so CRLF planted in a text record would be a state the
commit cannot contain. A lone CR survives, and it is the shape a stray carriage return from a Windows tool actually has.
Its target is the sentinel `@staged`, resolved from `git status` for each run, because the gate only walks the paths the
commit carries — planting on a record that is already committed would test nothing, which is how this state went stale
once its original target landed. Run this selftest with the new records staged, and it aborts with that reason if you
don't.
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile

PY = sys.executable

STATES = [
    ("clean", [], "VERDICT: STAGED FILES CLEAN", 0),
    ("one product path joins the commit", [("++path", "src/construction_pm/scenario_merge.py")], "OUTSIDE ", 1),
    ("a record carries a stray CR that git will commit", [("++crlf", "@staged", "\r")], "CR ", 1),
    ("a shipped .py does not compile", [("++py", "def broken(:")], "SYNTAX ERROR", 1),
    ("the write-up quotes a number its record no longer holds", [("~green", "9885", "9884")], "NOT IN RECORD", 1),
    ("the shipped arm text is not the digest the doc claims", [("~arm", "Write-Output", "write-output")], "DRIFT from the claimed", 1),
    ("a record is named after a sha it never mentions", [("++rename", "census-tree-256722220-vs-d35871649.txt",
                                                         "census-tree-256722220-vs-aaaaaaaaa.txt")], "UNPINNED", 1),
    ("the write-up cites a record that was never parked", [("~doc", "arm-parse-census.txt", "arm-parse-never-parked.txt")],
     "a .txt the bundle does not carry", 1),
    ("the lane path the doc cites does not exist", [("++lane", "sc33-witness-build/sc33-prebuild.log", "swap")],
     "a lane path that exists beside neither", 1),
    ("a path outside the unit is deleted", [("++gone", "apps/web/src/gone.py")], "DELETED OUTSIDE THE UNIT", 1),
    ("the shipped watcher is not the digest the write-up names", [("++mutate", "scripts/watch-ci.py",
                                                                  "def emit(", "def emit_mutant(")],
     "DRIFT from the claimed", 1),
    ("the write-up names a job id its matrix record no longer holds", [("++mutate", "ci-green-ca5b6120f.txt",
                                                                       "154644325408", "154600000000")],
     "NOT IN RECORD", 1),
    ("the landing record no longer holds the path count the write-up quotes",
     [("++mutate", "logs/landing-proof-dd6cb8b50.txt", "landed 123", "landed 124")], "NOT IN RECORD", 1),
    ("the state count the write-up gives disagrees with the shipped selftest",
     [("~doc", "through fifteen planted states", "through eleven planted states")], "COUNT DRIFT", 1),
    ("the write-up stops saying how many states the gate is driven through",
     [("~doc", "through fifteen planted states", "through a handful of planted states")], "NO STATE COUNT", 1),
]


def fresh(root, wt, bundle):
    dst = os.path.join(wt, bundle)
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(os.path.join(root, bundle), dst)
    os.makedirs(os.path.join(wt, ".github", "workflows"), exist_ok=True)
    open(os.path.join(wt, ".github", "workflows", "ci.yml"), "w", encoding="utf-8", newline="\n").write("name: ci\n")
    os.makedirs(os.path.join(os.path.dirname(wt), "sc33-witness-build"), exist_ok=True)
    open(os.path.join(os.path.dirname(wt), "sc33-witness-build", "sc33-prebuild.log"), "w",
         encoding="utf-8", newline="\n").write("2026-12-17T19:55:18Z WAIT free 2.01 GB short 0.65\n")


def copy_cited(root, wt, bundle):
    """Bring the repo files the write-up cites into the temp checkout.

    The doc names `tests/test_help_quote_pairing.py` and friends to explain the causes. The gate resolves those names
    against the checkout, so a copy that holds only the bundle would refuse the clean state for a missing repo file —
    a true complaint about a tree that is not the one under test.
    """
    doc = os.path.join(wt, bundle, "ci-repair-2026-12-17.md")
    for n in sorted(set(__import__("re").findall(r"`([A-Za-z0-9_./-]+\.(?:txt|md|py|ps1|yml|log))`",
                                                 open(doc, encoding="utf-8").read()))):
        rel = n.replace("\\", "/")
        src = os.path.join(root, rel)
        dst = os.path.join(wt, rel)
        if os.path.isfile(src) and not os.path.isfile(dst):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(src, dst)


def paths_of(wt, bundle):
    """The paths a commit would carry, taken from the real checkout's status.

    Listing the whole bundle instead would be wrong twice over: it would put files that are not part of this commit into
    the clean control (and older records there legitimately carry CR from a Windows redirect), and it would let the clean
    state fail for a reason the follow-up commit cannot fix.
    """
    out = subprocess.run([PY, "-X", "utf8", "-c",
                          "import subprocess,os,sys;"
                          "w=sys.argv[1];b=sys.argv[2];"
                          "ps=[x[3:].strip('\"') for x in subprocess.run(['git','-C',w,'status','--porcelain'],"
                          "capture_output=True,text=True).stdout.splitlines() if x.strip()];"
                          "print('\\n'.join(p for p in ps if p.startswith(b) and os.path.isfile(os.path.join(w,p))))",
                          wt, bundle],
                         capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
    return [x for x in out.splitlines() if x.strip()]


def apply_mutations(wt, bundle, cmds):
    added = []
    for c in cmds:
        kind = c[0]
        if kind == "++path":
            p = os.path.join(wt, c[1])
            os.makedirs(os.path.dirname(p), exist_ok=True)
            open(p, "w", encoding="utf-8", newline="\n").write("x = 1\n")
            added.append(c[1])
        elif kind == "++py":
            p = os.path.join(wt, bundle, "scripts", "mutant.py")
            open(p, "w", encoding="utf-8", newline="\n").write(c[1])
            added.append(os.path.join(bundle, "scripts", "mutant.py").replace("\\", "/"))
        elif kind == "++gone":
            added.append(c[1])  # listed but never created: the gate must see a deletion outside the unit
        elif kind == "~green":
            p = os.path.join(wt, bundle, "ci-green-d35871649.txt")
            t = open(p, encoding="utf-8", errors="replace").read().replace(c[1], c[2])
            open(p, "w", encoding="utf-8", newline="\n").write(t)
        elif kind == "~arm":
            p = os.path.join(wt, bundle, "scripts", "arm-sc33-prefix-d35871649.ps1")
            t = open(p, encoding="utf-8", errors="replace").read().replace(c[1], c[2])
            open(p, "w", encoding="utf-8", newline="\n").write(t)
        elif kind == "~doc":
            p = os.path.join(wt, bundle, "ci-repair-2026-12-17.md")
            t = open(p, encoding="utf-8").read().replace(c[1], c[2])
            open(p, "w", encoding="utf-8", newline="\n").write(t)
        elif kind == "++crlf":
            # Planted on a file this commit actually carries: the gate walks the staged paths, so appending a CR to an
            # already-committed record tests nothing except the gate's right to ignore a file nobody is committing.
            p = os.path.join(wt, bundle, c[1].replace("\\", "/"))
            if not os.path.isfile(p):
                raise SystemExit("ABORT the CR state resolved to %r, which is not a file in the copied bundle — the "
                                 "plant would create a record the commit does not carry, so the state would prove "
                                 "nothing" % c[1])
            open(p, "ab").write(c[2].encode("utf-8"))
        elif kind == "++mutate":
            # A general in-bundle text mutation, so a state can target any record or shipped tool rather than
            # reusing a hardcoded path for each new claim the write-up gains.
            p = os.path.join(wt, bundle, c[1].replace("\\", "/"))
            raw = open(p, "rb").read()
            if raw.count(c[2].encode("utf-8")) == 0:
                raise SystemExit("ABORT the mutant token %r is not in %s, so this state would plant nothing"
                                 % (c[2], c[1]))
            open(p, "wb").write(raw.replace(c[2].encode("utf-8"), c[3].encode("utf-8")))
        elif kind == "++rename":
            src = os.path.join(wt, bundle, c[1])
            open(os.path.join(wt, bundle, c[2]), "wb").write(open(src, "rb").read())
            added.append(os.path.join(bundle, c[2]).replace("\\", "/"))
        elif kind == "++lane":
            os.remove(os.path.join(os.path.dirname(wt), c[1]))
    return added


def resolve_targets(ps, cmds, bundle):
    """Turn a sentinel path into a file this commit really carries, or refuse.

    The CR state names no file of its own because the set of paths a commit carries moves: when this state was written,
    `logs/cherry-pick-e0a0cb5e6.txt` was a fresh record in the pending commit, and after that commit landed the same
    hardcoded target was a clean file the gate never walks — the state then planted a CR where nobody would look for one
    and the selftest reported it as a misjudged gate rather than a dead control. A guard that silently stops guarding is
    worse than one that never existed, so the target is chosen from `git status` at run time and an empty choice aborts
    the whole selftest with the reason.

    `git status` speaks repo-relative and `apply_mutations` speaks bundle-relative, so the candidate is re-based here.
    The first version of this resolver passed the status path through untouched, and the plant then opened
    `<bundle>/<bundle>/ci-head-…txt`: a FileNotFoundError, which is at least a loud death, but one that made the state
    prove nothing about the gate. The existence check below is what keeps that class of silent mismatch out.
    """
    out = []
    for c in cmds:
        if c[0] == "++crlf" and c[1] == "@staged":
            cand = [p for p in ps if p.endswith(".txt") and p.startswith(bundle + "/")]
            if not cand:
                raise SystemExit("ABORT the CR state must plant on a record this commit carries, and `git status` lists "
                                 "no bundle .txt — stage the records before running the selftest, or the state proves "
                                 "nothing (target %r)" % c[1])
            rel = cand[0][len(bundle) + 1:]
            c = (c[0], rel, c[2])
        out.append(c)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gate", required=True)
    ap.add_argument("--wt", required=True)
    ap.add_argument("--bundle", required=True)
    a = ap.parse_args()
    root = a.wt
    tmp = tempfile.mkdtemp(prefix="sc33-gate-selftest-")
    wt = os.path.join(tmp, "wt")
    os.makedirs(wt)
    wrong = 0
    for name, cmds, marker, want_rc in STATES:
        fresh(root, wt, a.bundle)
        copy_cited(root, wt, a.bundle)
        ps = paths_of(root, a.bundle)
        ps += apply_mutations(wt, a.bundle, resolve_targets(ps, cmds, a.bundle))
        pf = os.path.join(tmp, "paths.txt")
        open(pf, "w", encoding="utf-8", newline="\n").write("\n".join(ps) + "\n")
        r = subprocess.run([PY, "-X", "utf8", a.gate, "--wt", wt, "--bundle", a.bundle, "--paths", pf],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        out = (r.stdout or "") + (r.stderr or "")
        tail = [x for x in out.splitlines() if marker in x]
        ok = (r.returncode == want_rc) and bool(tail)
        wrong += 0 if ok else 1
        print("%-62s rc=%d expected %d | %s | %s"
              % (name, r.returncode, want_rc, "first matching line: " + tail[0].strip()[:78] if tail else "NO LINE SAID " + repr(marker),
                 "judged correctly" if ok else "WRONG"))
    print("states %d | misjudged %d" % (len(STATES), wrong))
    print("VERDICT: %s" % ("GATE JUDGES EVERY PLANTED STATE" if wrong == 0 else "GATE IS NOT PROVEN — do not trust its PASS"))
    shutil.rmtree(tmp, ignore_errors=True)
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", newline=chr(10))
    sys.exit(main())
