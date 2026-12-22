"""ADM-004m final serial pass on the rebased head: fifteen behaviour suites, then the eight mutation plants.

Strictly serial because the plants edit product files and run a whole module, so no other leg may be reading
those files at the same time - the mistake this script exists to prevent is starting the plants while a
suite is still importing them. Each leg writes its own transcript into D:/Temp/adm004m so the committed
bundle can pin the bytes a reviewer can re-hash.

Nothing in here edits the tree: after the last plant the script prints ``git status --porcelain src tests``,
which must be empty, because the unit's own changes are already committed on this head.
"""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

REPO = Path("D:/CUBI/Documents/GitHub/cubi-line1-pub001")
OUT = Path("D:/Temp/adm004m")
sys.path.insert(0, str(OUT))

from suites2 import SUITES  # noqa: E402  - the same fifteen-module list, one source of truth


def leg(cmd: list[str], log: str, timeout: int) -> tuple[int, str]:
    started = time.time()
    proc = subprocess.run(
        cmd, cwd=REPO, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout
    )
    text = proc.stdout + ("\n" + proc.stderr if proc.stderr else "")
    (OUT / log).write_text(text, encoding="utf-8")
    summary = next(
        (
            line.strip()
            for line in reversed(proc.stdout.splitlines())
            if " passed" in line or " failed" in line or "error" in line or "no tests ran" in line
        ),
        "(no summary line)",
    )
    return proc.returncode, f"{summary} :: {time.time() - started:.1f}s"


def main() -> int:
    print(f"head {subprocess.run(['git','rev-parse','--short','HEAD'], cwd=REPO, capture_output=True, text=True).stdout.strip()}", flush=True)
    reds = []
    with (OUT / "suites-final.log").open("w", encoding="utf-8") as sink:
        for suite in SUITES:
            code, summary = leg(
                [sys.executable, "-u", "-m", "pytest", suite, "-q", "--no-header", "-p", "no:cacheprovider", "--tb=line", "-rf"],
                "suite-current.log",
                1800,
            )
            mark = "OK " if code == 0 else "RED"
            if code:
                reds.append(suite)
            sink.write(f"{mark} {suite} :: {summary}\n")
            sink.flush()
            print(f"{mark} {suite} :: {summary}", flush=True)
            if code:
                for line in (OUT / "suite-current.log").read_text(encoding="utf-8").splitlines():
                    if line.startswith(("FAILED", "ERROR")):
                        print("      ", line[:200], flush=True)
        rollup = f"rollup: {len(SUITES)} suites, red {len(reds)}" + (f" -> {reds}" if reds else "")
        sink.write(rollup + "\n")
    print(rollup, flush=True)
    if reds:
        print("ABORT plants: a suite is red on this head", flush=True)
        return 1

    time.sleep(5)
    for script, log in (("controls.py", "controls-final-1.log"), ("controls2.py", "controls-final-2.log")):
        code, summary = leg([sys.executable, "-u", str(OUT / script)], log, 2400)
        kept = [
            line.strip()
            for line in (OUT / log).read_text(encoding="utf-8").splitlines()
            if line.startswith(("controls run:", "controls pass 2:", "P1 ", "P2 ", "P3 ", "P4 ", "P5 ", "P6 ", "P7 ", "P8 "))
        ]
        print(f"{script} exit={code} :: {summary}", flush=True)
        for line in kept:
            print("   ", line[:190], flush=True)

    dirty = subprocess.run(["git", "status", "--porcelain", "src", "tests"], cwd=REPO, capture_output=True, text=True).stdout
    print("planted files after the runs (empty expected):", flush=True)
    for line in dirty.splitlines():
        print("   ", line[:120].encode("ascii", "replace").decode(), flush=True)
    print("FINAL-CHAIN-DONE", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
