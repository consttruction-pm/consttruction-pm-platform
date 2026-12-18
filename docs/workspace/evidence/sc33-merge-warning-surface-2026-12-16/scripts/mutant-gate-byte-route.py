"""Run the shipped gate with its one byte-route branch reverted, so the index cross-check is shown to convict a real defect.

Why this exists: `gate-followup.py` claims that reading `check-attr text` wrong makes it call a CRLF-smudged write-up
"raw", and that the cross-check against the index is what turns that into a refusal instead of a quiet miscount. A claim
about a bug the tool no longer has is exactly the kind of unverifiable history this unit keeps being burned by, so the bug
is put back for one run. The mutant is a copy outside the bundle with exactly one expression swapped; the shipped file is
never touched, and its digest is printed before and after to prove that.

Usage: python mutant-gate-byte-route.py --wt <worktree> --bundle <repo-relative bundle> [--gate <shipped gate>]
Exit 0 only when the mutant is refused by name AND the shipped gate still reads clean AND the shipped bytes are unchanged.
"""
import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile

BUGGY = """    if text in ("set", "auto"):
        treated_as_text = True
    elif text == "unset":
        treated_as_text = False
    elif eol in ("lf", "crlf", "native"):
        treated_as_text = True
    else:
        treated_as_text = autocrlf in ("true", "input")
"""

# The first version asked only for "set"/"auto" or an explicit "unset"+input, and gave "unknown" a second chance. git
# answers "unspecified" for a path no attribute mentions, so every ordinary text file fell through to the raw route.
CLEAN = """    treated_as_text = text in ("set", "auto") or (text == "unset" and autocrlf == "input")
    if text == "unknown" and autocrlf in ("true", "input"):
        treated_as_text = True
"""


def run(cmd, cwd=None):
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=cwd)
    return (p.stdout or "") + (("\n== stderr\n" + p.stderr.strip()) if (p.stderr or "").strip() else ""), p.returncode


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wt", required=True)
    ap.add_argument("--bundle", required=True)
    ap.add_argument("--gate", default="gate-followup.py")
    a = ap.parse_args()
    shipped = os.path.join(a.wt, a.bundle, "scripts", a.gate)
    raw = open(shipped, "rb").read()
    before = hashlib.sha256(raw).hexdigest()[:12]
    if BUGGY.encode() not in raw:
        print("ABORT the shipped gate no longer carries the branch this control reverts, so the control measures nothing")
        return 2
    text = raw.decode("utf-8").replace(BUGGY, CLEAN, 1)
    if text.count(CLEAN) != 1:
        print("ABORT the swap produced an unexpected shape")
        return 2
    tmp = tempfile.mkdtemp(prefix="gate-byte-mutant-")
    problems = []
    try:
        mut = os.path.join(tmp, a.gate)
        open(mut, "w", encoding="utf-8", newline="\n").write(text)
        print("== shipped gate, as it will be committed")
        out, rc = run([sys.executable, "-X", "utf8", shipped, "--wt", a.wt, "--bundle", a.bundle, "--staged"])
        out = "\n".join(l for l in out.splitlines() if not l.startswith("warning:"))
        print(out.rstrip())
        print("shipped gate exit %d" % rc)
        if rc != 0:
            problems.append("the shipped gate refuses the tree, so there is no clean verdict for the mutant to disagree with")
        print("")
        print("== the same gate with the one branch reverted (must be refused)")
        mout, mrc = run([sys.executable, "-X", "utf8", mut, "--wt", a.wt, "--bundle", a.bundle, "--staged"])
        mout = "\n".join(l for l in mout.splitlines() if not l.startswith("warning:"))
        print(mout.rstrip())
        named = [l.strip() for l in mout.splitlines() if "CONVERSION MISMATCH" in l or "| CR " in l]
        print("mutant exit %d | lines naming the defect %d" % (mrc, len(named)))
        for l in named[:6]:
            print("  convicted: %s" % l)
        if mrc == 0:
            problems.append("the mutant was not refused, so the index cross-check does not convict a wrong byte route")
        if not named:
            problems.append("the mutant refused for some other reason and never named the conversion, so the control is vacuous")
        after = hashlib.sha256(open(shipped, "rb").read()).hexdigest()[:12]
        print("shipped gate digest before %s | after %s | unchanged %s" % (before, after, before == after))
        if before != after:
            problems.append("the control rewrote the file it was supposed to leave alone")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("")
    print("VERDICT: %s" % ("CROSS-CHECK CONVICTS THE MUTANT" if not problems else "CONTROL DOES NOT PROVE THE CLAIM"))
    for p in problems:
        print("  because %s" % p)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", newline=chr(10))
    sys.exit(main())
