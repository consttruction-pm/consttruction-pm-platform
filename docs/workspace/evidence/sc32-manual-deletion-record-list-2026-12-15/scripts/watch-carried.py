"""Watch the carried10 chain and report only the lines that change its state.

Passive by design: it reads the log and never signals a process, so it cannot arm a second RAM gate or disturb a sibling
lane. It ends on the three fates a lane can have — a verdict line, a DIED line, or a ceiling — so the supervising
session is woken once with the outcome instead of polling.
"""
import pathlib
import re
import sys
import time

LOG = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\merge-seq\gates-2480-carried%s.log" % sys.argv[1])
MAX_S = int(sys.argv[2]) if len(sys.argv) > 2 else 6900
INTEREST = re.compile(r"WINDOW_OPEN|leg[A-G]_exit=|leg[A-G]_NOBIN|rollup |VERDICT:|DIED|CEILING|ABORT|head-at-fire|EXIT rc=")
SILENT = re.compile(r"WAIT free=|waiting ")
t0 = time.time()
seen = 0
last_report = time.time()
while time.time() - t0 < MAX_S:
    if LOG.is_file():
        text = LOG.read_text(encoding="utf-8", errors="replace")
        lines = text.splitlines()
        for line in lines[seen:]:
            if INTEREST.search(line):
                print(line[:240], flush=True)
        seen = len(lines)
        markers = len(re.findall(r"^leg[A-G]_exit=", text, re.M))
        if re.search(r"^VERDICT: ", text, re.M) or "DIED" in text or "CEILING" in text or "EXIT rc=" in text:
            print("DONE markers=%d lines=%d waited=%ds" % (markers, len(lines), time.time() - t0), flush=True)
            sys.exit(0)
        if time.time() - last_report >= 600:
            last_report = time.time()
            tail = lines[-1] if lines else "(empty)"
            print("… still queueing: %d lines, %d leg markers, last %r (%dm elapsed)"
                  % (len(lines), markers, tail[:90], int((time.time() - t0) // 60)), flush=True)
    time.sleep(30)
print("WATCH_LIMIT reached after %ds with %d markers; the chain may still be queueing"
      % (time.time() - t0, len(re.findall(r"^leg[A-G]_exit=",
                                          LOG.read_text(encoding="utf-8", errors="replace") if LOG.is_file() else "",
                                          re.M))), flush=True)
sys.exit(0)
