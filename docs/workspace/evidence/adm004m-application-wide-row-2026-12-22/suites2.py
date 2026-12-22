"""ADM-004m: run the at-risk suites one at a time on the final tree (the two text legs run after the booking is restamped) and print a rollup.

Serial by design - this host has one writable line and 4 GB of usable RAM, so no two legs overlap.
"""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

REPO = Path("D:/CUBI/Documents/GitHub/cubi-line1-pub001")

SUITES = [
    "tests/test_admin_application_preferences_v26.py",
    "tests/test_admin_preferences_limit_pages_v26.py",
    "tests/test_administration_api.py",
    "tests/test_admin_preferences_v26.py",
    "tests/test_p6_id_lengths_v26.py",
    "tests/test_p6_data_limits_v26.py",
    "tests/test_p6_time_periods_v26.py",
    "tests/test_p6_earned_value_defaults_v26.py",
    "tests/test_admin_general_options_v26.py",
    "tests/test_project_lifecycle.py",
    "tests/test_project_lifecycle_http_routes.py",
    "tests/test_scenario_service.py",
    "tests/test_administration_production_composition.py",
    "tests/test_global_administration.py",
    "tests/test_e2e_harness_register_census.py",
]


def main() -> int:
    bad = []
    for suite in SUITES:
        started = time.time()
        proc = subprocess.run(
            [
                sys.executable, "-u", "-m", "pytest", suite, "-q", "--no-header",
                "-p", "no:cacheprovider", "--tb=line", "-rf",
            ],
            cwd=REPO,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=1800,
        )
        secs = time.time() - started
        summary = next(
            (
                line.strip()
                for line in reversed(proc.stdout.splitlines())
                if " passed" in line or " failed" in line or "error" in line or "no tests ran" in line
            ),
            "(no summary line)",
        )
        reds = [line for line in proc.stdout.splitlines() if line.startswith(("FAILED", "ERROR"))]
        mark = "OK " if proc.returncode == 0 else "RED"
        if proc.returncode != 0:
            bad.append(suite)
        print(f"{mark} {suite} :: {summary} :: {secs:.1f}s", flush=True)
        for line in reds[:12]:
            print(f"      {line}", flush=True)
    print(f"rollup: {len(SUITES)} suites, red {len(bad)}" + (f" -> {bad}" if bad else ""), flush=True)
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
