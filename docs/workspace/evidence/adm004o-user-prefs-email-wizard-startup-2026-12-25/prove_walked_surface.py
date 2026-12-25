"""Widen the walked-surface claim from `124286a6a` (what prove_merge5.py judges) to `798dc517b` - the head run
51738676493 actually served and stamped `gitHead == testedCodeSha` on.

prove_merge5.py issued its verdict against the immediately preceding branch head and stays frozen as that proof.
This is the extra step the confirmation section needs: the walk's booked figures transfer across *all nine* merges
of main, not just the last one, because the seven paths the browser drove never moved at all. Same paths, same
command shape, one more ref.

Exit: 0 = every walked path byte-identical between the witnessed head and HEAD; 1 = at least one moved.
"""
import subprocess
import sys

REPO = r"D:/CUBI/Documents/GitHub/cubi-line1-pub001"
WITNESSED = "798dc517b"
WALKED = [
    "apps/web/src",
    "apps/web/e2e/adm004o-user-prefs-email-wizard-startup-v26.mjs",
    "apps/web/identity-source.test.mjs",
    "src/construction_pm/preview",
    "src/construction_pm/http/project_lifecycle_routes.py",
    "src/construction_pm/security_privileges.py",
    "src/construction_pm/privilege_gates.py",
]


def git(*a):
    return subprocess.run(["git", *a], cwd=REPO, capture_output=True,
                          encoding="utf-8", errors="replace").stdout


def main():
    head = git("rev-parse", "HEAD").strip()
    blob_moved = 0
    print("walked surface, %s (served by run 51738676493) vs HEAD %s:" % (WITNESSED, head[:9]))
    for p in WALKED:
        d = [x for x in git("diff", "--name-only", WITNESSED, "HEAD", "--", p).split() if x]
        n = len(d)
        blob_moved += n
        print("  %-62s %s" % (p, "UNCHANGED" if not d else "MOVED: " + ", ".join(x[-40:] for x in d)))
    # Negative control: the same loop must see movement where main really did change the server.
    ctl = [x for x in git("diff", "--name-only", WITNESSED, "HEAD", "--", "src/construction_pm/mcp_server.py").split() if x]
    print("negative control, src/construction_pm/mcp_server.py over the same range: %s"
          % ("MOVED (instrument sees real change)" if ctl else "UNCHANGED -> the loop is blind, refuse"))
    if not ctl:
        return 1
    if blob_moved:
        print("A THIRD WALK IS OWED: %d walked path(s) moved since the witnessed head." % blob_moved)
        return 1
    print("PROVEN: all 7 walked paths are byte-identical from the witnessed head to the merge that lands, "
          "so the confirmation run's figures are the figures of the shipped tree.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
