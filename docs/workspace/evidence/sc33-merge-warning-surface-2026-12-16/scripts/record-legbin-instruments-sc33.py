"""Park LF transcripts of the two instruments that prove the SC-33 leg-binary guard.

Why a recorder instead of a shell redirect: `> file` through cmd.exe honours the child's own text-mode newlines, so the
transcript lands as CRLF and this lane's staging guard refuses a CR-carrying source. The runner therefore captures the
subprocess output itself and writes the file with newline="\n", which is the same reason #2480's died-path proof ships an
LF transcript rather than a raw redirect.

Each record is checked back off disk: the verdict line the tool printed must be the line the file ends with, and the
process exit code must agree with it. A recorder that trusts the child's own word about its exit is the instrument this
host has been burned by before.

Run: py -X utf8 record-legbin-instruments-sc33.py
"""
import pathlib
import re
import subprocess
import sys

HERE = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\sc33-probe")
PY = sys.executable
JOBS = [
    # The success phrase is spelled out per tool rather than guessed from a generic word: the first version of this
    # recorder looked for "PASS" in whatever the last verdict line said, so a tool that prints LEG BINARIES RESOLVE was
    # reported as disagreeing with its own exit code 0. Agreement has to name the sentence the tool prints on success.
    ("prove-leg-binaries-sc33.py", "instrument-legbin-probe.txt",
     "LEG BINARIES RESOLVE AND A NOBIN LEG READS UNFINISHED"),
    ("smoke-sc33-runner-2.py", "instrument-legbin-smoke.txt", "SMOKE2 PASS"),
]
bad = 0
for script, record, want in JOBS:
    args = [PY, "-X", "utf8", str(HERE / script)]
    if script == "smoke-sc33-runner-2.py":
        args.append(str(HERE / "run-gates-sc33.py"))   # drive the working copy, which is what changed
    r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=str(HERE))
    body = (r.stdout or "") + (("\n[stderr]\n" + r.stderr.strip()) if (r.stderr or "").strip() else "")
    lines = [l.rstrip("\r") for l in body.split("\n")]
    out = HERE / record
    out.write_text("\n".join(lines).rstrip("\n") + "\n", encoding="utf-8", newline="\n")
    back = out.read_text(encoding="utf-8")
    tail = [l for l in back.strip().split("\n") if l.startswith("VERDICT:") or l.startswith("SMOKE2 ")]
    reasons = []
    cr = out.read_bytes().count(b"\r")
    if not tail:
        reasons.append("the tool printed no verdict line at all")
    elif want not in tail[-1]:
        reasons.append("its verdict does not say %r" % want)
    if r.returncode != 0:
        reasons.append("the tool exited %d" % r.returncode)
    if cr:
        reasons.append("the transcript carries %d CRs" % cr)
    ok = not reasons
    if not ok:
        bad += 1
    print("%-26s rc=%d -> %-32s %6d B CR %d  verdict %r  %s"
          % (script, r.returncode, record, len(out.read_bytes()), cr,
             (tail[-1][:52] if tail else "(none)"), "ok" if ok else "PROBLEM: " + "; ".join(reasons)))
print("records: %d, problems: %d" % (len(JOBS), bad))
print("VERDICT: %s" % ("INSTRUMENT TRANSCRIPTS PARKED AS LF AND AGREE WITH THEIR EXIT CODES" if not bad
                       else "TRANSCRIPTS DISAGREE WITH THEIR TOOLS"))
sys.exit(1 if bad else 0)
