"""SC-33 — re-run the four splice readings that make the carry's last edit deterministic, and write the log the PR cites.

Kept as a command rather than a memory because two of the four readings are the point: the instrument has to refuse the
ledger this branch has *today* and place into the ledger the #2480 carry produces. Only the dry-run flag is used; the
real splice runs after the heavy legs fill the draft's two remaining fields, and a wrapper that wrote would destroy the
evidence it is meant to demonstrate.
"""
import pathlib
import subprocess
import sys
from datetime import datetime, timezone

PY = pathlib.Path(r"C:\Users\SAAM FF\Documents\cubi-ci-tools\Python313\python.exe")
ROOT = pathlib.Path(r"C:\Users\SAAM FF\Documents\GitHub\cubi-line2-sc33")
REH = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\sc33-merge-rehearsal")
SP = ROOT / "docs/workspace/evidence/sc33-merge-warning-surface-2026-12-16/scripts/sc33-fixlog-splice.py"
OUT = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else \
    pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\sc33-probe\splice-preflight-log.txt")
lines = []


def emit(s=""):
    print(s, flush=True)
    lines.append(s)


def write():
    OUT.write_text("\n".join(lines).replace("\r\n", "\n") + "\n", encoding="utf-8", newline="\n")


def run(label, *args):
    emit("=== %s ===" % label)
    r = subprocess.run([str(PY), "-B", str(SP)] + list(args), capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    for l in ((r.stdout or "") + (r.stderr or "")).rstrip().split("\n"):
        emit(l.replace("\r", ""))
    emit("rc=%d" % r.returncode)
    write()
    return r.returncode


def main():
    emit("SC-33 splice preflight — which guard fires, and does placement survive the carry")
    emit("run at %s with %s" % (datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), SP))
    emit("")
    emit("The draft still holds the heavy-leg fields, so every run below is --dry. The first pair shows the TODO guard")
    emit("firing before placement; the second pair waives it so the placement rule itself is what is tested.")
    emit("")
    rc_a1 = run("A1. live branch ledger, draft as committed (expect the TODO guard)", str(ROOT), "--dry")
    emit("")
    rc_a2 = run("A2. live branch ledger, TODO waived (expect refusal for want of SC-32)", str(ROOT), "--dry", "--allow-todo")
    emit("")
    rc_b1 = run("B1. post-carry ledger in the rehearsal worktree, TODO waived (expect a placement)", str(REH), "--dry", "--allow-todo")
    emit("")
    rc_b2 = run("B2. the instrument's fabricated-ledger selftest", "--selftest")
    emit("")
    emit("verdict: A1 fires the placeholder guard (%s), A2 refuses today's ledger (%s), B1 places into the carried "
         "ledger (%s), B2 selftest passes (%s)."
         % ("yes" if rc_a1 == 2 else "no", "yes" if rc_a2 == 2 else "no", "yes" if rc_b1 == 0 else "no",
            "yes" if rc_b2 == 0 else "no"))
    emit("")
    emit("Read: A2 and B1 are the same instrument one commit apart. It refuses the ledger this branch has today and")
    emit("places into the ledger #2480's carry produces, so the splice is not a step that gets improvised at window time.")
    ok = (rc_a1, rc_a2, rc_b1, rc_b2) == (2, 2, 0, 0)
    emit("VERDICT: SPLICE LEDGER PREFLIGHT %s" % ("PASS" if ok else "UNEXPECTED rc %s" % ([rc_a1, rc_a2, rc_b1, rc_b2],)))
    write()
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
