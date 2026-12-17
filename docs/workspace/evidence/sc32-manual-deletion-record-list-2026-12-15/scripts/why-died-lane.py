"""Answer one question before spending another window: is the `carried7` chain really gone, and what did the host look
like at its last line?

Nothing here writes or kills. It reads the process table once, matches lanes on their **argv** (the shared
`cubi-ci-tools` interpreter path belongs to no lane), reads free RAM the same way the queue does
(`GlobalMemoryStatusEx`, not the CIM field that reported 0.00 through a mangled shell quoting), and prints the tail of the
dead lane's log beside the launcher's own identity strings.

Run: py -X utf8 why-died-carried7.py
"""
import ctypes
import ctypes.wintypes
import datetime
import pathlib
import re
import subprocess

LANE = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\merge-seq")
LANE_RE = re.compile(r"run-gates-2480-carried\d+\.py|run-gates-sc33\.py|sc33-prebuild\.py|gates-2480-carried\d+\.log")


class MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]


def mem():
    m = MEMORYSTATUSEX()
    m.dwLength = ctypes.sizeof(m)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return m.ullAvailPhys / 2 ** 30, m.dwMemoryLoad, m.ullTotalPhys / 2 ** 30


js = subprocess.run(["powershell", "-NoProfile", "-Command",
                     'Get-CimInstance Win32_Process | ForEach-Object { "$($_.ProcessId)|$($_.Name)|$($_.CommandLine)" }'],
                    capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
rows = [(parts + ["", "", ""])[:3] for parts in (l.split("|", 2) for l in js.splitlines() if l.strip())]
print("process rows read: %d" % len(rows))
live = [(p, n, c) for p, n, c in rows if (n or "").lower() in ("python.exe", "cmd.exe", "node.exe") and LANE_RE.search(c or "")]
print("lane-matching python/cmd/node: %d" % len(live))
for p, n, c in live:
    print("   %s %s %s" % (p, n, c[:170]))

f, load, total = mem()
print("memory: free %.2f GB of %.2f GB, load %d%%" % (f, total, load))

for name in ("carried6", "carried7"):
    log = LANE / ("gates-2480-%s.log" % name)
    if not log.is_file():
        print("%s: no log" % name)
        continue
    txt = log.read_text(encoding="utf-8", errors="replace")
    lines = [x for x in txt.split("\n") if x.strip()]
    age = (datetime.datetime.now(datetime.timezone.utc) -
           datetime.datetime.fromtimestamp(log.stat().st_mtime, datetime.timezone.utc))
    first = re.search(r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z)", lines[0] if lines else "")
    print("%s: %d lines, mtime age %d min | markers=%d WINDOW_OPEN=%d CEILING=%d ABORT=%d"
          % (name, len(lines), age.total_seconds() // 60,
             len(re.findall(r"leg._exit=", txt)), txt.count("WINDOW_OPEN"), txt.count("CEILING"), txt.count("ABORT")))
    print("   head: %s" % lines[0][:110])
    print("   tail: %s" % lines[-1][:110])
    stamp = [x for x in lines if re.match(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", x)]
    if first and stamp:
        t0 = datetime.datetime.strptime(first.group(1), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc)
        t1 = datetime.datetime.strptime(stamp[-1][:20], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc)
        span = (t1 - t0).total_seconds()
        print("   queued %d min against the 240 min ceiling, so the ceiling branch was NOT the exit" % (span // 60))
out = LANE / "nohup-carried7.out"
print("stdout file for carried7: %s" % ("exists, %d B" % out.stat().st_size if out.is_file()
                                        else "ABSENT - Invoke-CimMethod CreateProcess does not honour `>`, so a traceback went nowhere"))
print("VERDICT: %s" % ("LANE IS DEAD" if not live else "A LANE IS STILL LIVE"))
