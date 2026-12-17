"""Park the control run's transcript as LF, the same way the two instrument transcripts are parked.

Kept separate from `record-legbin-instruments-sc33.py` on purpose: that recorder's job is to prove the leg-binary
instruments, and its own controls are a different claim. A reader who wants to know whether the recorder can refuse reads
this file; a reader who wants the guard's verdict reads the other two.
"""
import pathlib
import subprocess
import sys

HERE = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\sc33-probe")
r = subprocess.run([sys.executable, "-X", "utf8", str(HERE / "test-record-controls-sc33.py")],
                   capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=str(HERE))
body = (r.stdout or "") + (("\n[stderr]\n" + r.stderr.strip()) if (r.stderr or "").strip() else "")
out = HERE / "instrument-record-controls.txt"
out.write_text("\n".join(l.rstrip("\r") for l in body.split("\n")).rstrip("\n") + "\n", encoding="utf-8", newline="\n")
back = out.read_text(encoding="utf-8")
tail = [l for l in back.strip().split("\n") if l.startswith("VERDICT:")]
cr = out.read_bytes().count(b"\r")
ok = bool(tail) and "RECORDER CONVICTS" in tail[-1] and r.returncode == 0 and cr == 0
print("wrote %s (%d B, CR %d) rc=%d verdict %r" % (out.name, len(out.read_bytes()), cr, r.returncode,
                                                   tail[-1][:60] if tail else "(none)"))
print("VERDICT: %s" % ("CONTROL TRANSCRIPT PARKED AND AGREES" if ok else "CONTROL TRANSCRIPT DOES NOT AGREE"))
sys.exit(0 if ok else 1)
