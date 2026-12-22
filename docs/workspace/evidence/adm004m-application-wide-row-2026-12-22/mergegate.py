"""Merged-tree compile gate for the rebased ADM-004m head.

A rebase can be conflict-free and still be broken: main's RES-007 change and this unit's change both edit
``http/project_lifecycle_routes.py``, and each side's own tests passed on its own tree. So before any leg
runs, every file the merge moved is compiled, and the modules the unit wires into both runtimes are imported
so a name that exists on one side only fails here rather than in a CI leg.
"""

from __future__ import annotations

import py_compile
import subprocess
import sys
from pathlib import Path

REPO = Path("D:/CUBI/Documents/GitHub/cubi-line1-pub001")

IMPORTS = [
    "construction_pm.administration_scope",
    "construction_pm.administration_application",
    "construction_pm.administration_api",
    "construction_pm.administration_persistence",
    "construction_pm.http.project_lifecycle_routes",
    "construction_pm.application.project_lifecycle",
    "construction_pm.preview.runtime",
    "construction_pm.deployment.production_runtime",
    "construction_pm.p6_id_lengths",
    "construction_pm.p6_general_settings",
    "construction_pm.p6_data_limits",
    "construction_pm.p6_time_periods",
    "construction_pm.p6_earned_value_defaults",
    "construction_pm.p6_summarize_periods",
    "construction_pm.scenario_api",
]


def sh(*args: str) -> str:
    proc = subprocess.run(args, cwd=REPO, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return proc.stdout


def main() -> int:
    head = sh("git", "rev-parse", "HEAD").strip()
    base = sh("git", "rev-parse", "origin/main").strip()
    mb = sh("git", "merge-base", "HEAD", "origin/main").strip()
    print(f"MERGE GATE head={head[:9]} origin/main={base[:9]} merge_base={mb[:9]} ancestor={mb == base} "
          f"main_span=c2667181f..origin/main", flush=True)
    files = [
        line.strip()
        for line in sh("git", "diff", "--name-only", "origin/main..HEAD").splitlines()
        if line.strip().endswith(".py")
    ]
    moved = [
        line.strip()
        for line in sh("git", "diff", "--name-only", "c2667181f..origin/main").splitlines()
        if line.strip().endswith(".py")
    ]
    broken = 0
    for path in sorted(set(files) | set(moved)):
        try:
            py_compile.compile(str(REPO / path), doraise=True)
        except Exception as exc:  # noqa: BLE001 - the gate reports, it does not raise
            broken += 1
            print(f"COMPILE-RED {path} :: {type(exc).__name__} {str(exc)[:200]}")
    print(f"compile gate: {len(set(files) | set(moved))} files "
          f"(unit {len(files)}, main {len(moved)}), red {broken}", flush=True)

    # The interpreter has a construction_pm on its default path that is not this checkout, so the gate
    # pins src first and refuses to certify an import that came from anywhere else.
    code = (
        "import importlib, sys\n"
        f"sys.path.insert(0, {str(REPO / 'src')!r})\n"
        "mods = []\n"
        + "\n".join(f"mods.append(importlib.import_module({name!r}))" for name in IMPORTS)
        + "\n"
        "foreign = [m.__name__ + '=' + getattr(m, '__file__', '?') for m in mods\n"
        f"           if not (getattr(m, '__file__', '') or '').replace(chr(92), '/').startswith({str(REPO / 'src').replace(chr(92), '/')!r})]\n"
        "print('import gate loaded from this checkout:', not foreign, 'modules', len(mods))\n"
        "print('foreign:', foreign)\n"
        "raise SystemExit(1 if foreign else 0)\n"
    )
    proc = subprocess.run(
        [sys.executable, "-u", "-c", code], cwd=REPO, capture_output=True, text=True,
        encoding="utf-8", errors="replace",
    )
    tail = [line for line in (proc.stdout + proc.stderr).splitlines() if line.strip()][-6:]
    print(f"import gate exit={proc.returncode}", flush=True)
    for line in tail:
        print("   ", line[:200], flush=True)
    return 0 if broken == 0 and proc.returncode == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
