"""Negative control for the prebuild guards in stage-sc33-evidence.py: plant each build-lane failure and require that the staging tool names it.

The tool refuses before it copies anything, and every other artifact of the witness lane is genuinely absent right now
(the lane has not been armed), so a run always ends in `ABORT (nothing staged)`. That makes this a safe probe: the only
question is whether the refusal list contains exactly the prebuild sentences the planted log deserves. A guard that
never fires is worse than no guard, so the good state is checked too — it must NOT add a prebuild refusal.

Run: py -X utf8 probe-stage-prebuild-guard.py
"""
import pathlib
import re
import subprocess
import sys

G = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates")
LIVE = G / "sc33-witness-build" / "sc33-prebuild.log"
TOOL = pathlib.Path(r"C:\Users\SAAM FF\Documents\GitHub\cubi-line2-sc33\docs\workspace\evidence"
                    r"\sc33-merge-warning-surface-2026-12-16\scripts\stage-sc33-evidence.py")
HEAD = subprocess.run(["git", "-C", str(TOOL.parents[5]), "rev-parse", "--short", "HEAD"],
                      capture_output=True, text=True).stdout.strip()
PRE_RE = re.compile(r"(prebuild|BUILD_OK|HANDOFF|build lane|ARM head|no WINDOW line|WINDOW [0-9]|"
                    r"calibrated floor|armed on)", re.I)

GOOD = ("2026-12-16T07:00:00Z ARM head %s | floor 2.66 | ceiling 60 min\n" % HEAD
        + "2026-12-16T07:00:01Z READ free 2.91 GB >= floor (streak 2) census python=3 node=1 chrome=0 msedge=0\n"
        + "2026-12-16T07:00:02Z WINDOW 2.91 GB elapsed 62 s — building apps/web (no process touched)\n"
        + "2026-12-16T07:04:10Z TSC exit 0 | transcript +4021 B\n"
        + "2026-12-16T07:05:10Z ESBUILD exit 0 | transcript +910 B\n"
        + "2026-12-16T07:05:10Z BUILD_OK landing 412 B | bundle 981233 B mtime 07:05:09 | both artifacts postdate "
          "every non-test source\n"
        + "2026-12-16T07:05:40Z HANDOFF_CONFIRMED watcher logged its first line, window handed over\n")

CASES = [
    ("absent log", None, ["no prebuild log", "missing sources"]),
    ("environment stop mid-build", GOOD.replace("TSC exit 0", "TSC exit 134")
     + "2026-12-16T07:04:10Z VERDICT: SC33 PREBUILD INCOMPLETE (environment) — the host lost the window\n",
     ["recorded 'VERDICT: SC33 PREBUILD INCOMPLETE'"]),
    ("product red in tsc", GOOD.replace("TSC exit 0", "TSC exit 2")
     + "2026-12-16T07:04:10Z VERDICT: SC33 PREBUILD RED (product) — tsc failed while the host still had memory\n",
     ["recorded 'VERDICT: SC33 PREBUILD RED'"]),
    ("never got a window", "2026-12-16T06:00:00Z WAIT free 1.42 GB short 1.24 | waited 3600 s\n"
     "2026-12-16T06:00:00Z CEILING after 60 min — re-launch detached, keep waiting\n",
     ["recorded 'CEILING after'", "no BUILD_OK line", "no HANDOFF_CONFIRMED", "no WINDOW line",
      "no ARM head line"]),
    ("window under the floor", GOOD.replace("WINDOW 2.91 GB", "WINDOW 2.10 GB").replace("free 2.91", "free 2.10"),
     ["under the calibrated floor"]),
    ("armed on a different head", GOOD.replace("ARM head %s" % HEAD, "ARM head deadbeef"),
     ["armed on deadbeef"]),
    ("raised instead of logging", GOOD + "2026-12-16T07:05:41Z Traceback (most recent call last):\n",
     ["recorded 'Traceback'"]),
    ("reading failed at the window", GOOD.replace("WINDOW 2.91 GB", "WINDOW read failed"), []),
    ("healthy lane", GOOD, []),
]

bad = 0
was = LIVE.read_bytes() if LIVE.is_file() else None
for label, content, want in CASES:
    if content is None:
        if LIVE.is_file():
            LIVE.unlink()
    else:
        LIVE.parent.mkdir(parents=True, exist_ok=True)
        LIVE.write_text(content, encoding="utf-8")
    r = subprocess.run([sys.executable, "-X", "utf8", str(TOOL)], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=300)
    out = (r.stdout or "") + (r.stderr or "")
    refusals = [l[2:] for l in out.splitlines() if l.startswith("  ! ") and PRE_RE.search(l)]
    missing = [w for w in want if not any(w in x for x in refusals)]
    extra = [x for x in refusals if want and not any(w in x for w in want)] if want else []
    ok = (not missing) and (not extra) and ("ABORT (nothing staged)" in out or not refusals)
    if want == []:
        ok = ok and not refusals
    bad += 0 if ok else 1
    print("%-28s -> %d prebuild refusal(s) %s" % (label, len(refusals), "OK" if ok else "WRONG"))
    for x in refusals:
        print("      . %s" % x[:150])
    for m in missing:
        print("      ! expected a refusal naming %r and got none" % m)
    for x in extra:
        print("      + refused beyond the expectation: %s" % x[:150])
    if "ABORT (nothing staged)" not in out:
        print("      ! the tool did not stop at the refusal list, so the probe cannot be trusted to be read-only")
        bad += 1
if was is not None:
    LIVE.write_bytes(was)
elif LIVE.is_file():
    LIVE.unlink()
print("live prebuild log restored to its prior state: %s" % (LIVE.is_file() == (was is not None)))
print("STAGE-PREBUILD GUARD %s — %d states, %d wrong" % ("PASS" if bad == 0 else "FAIL", len(CASES), bad))
sys.exit(0 if bad == 0 else 1)
