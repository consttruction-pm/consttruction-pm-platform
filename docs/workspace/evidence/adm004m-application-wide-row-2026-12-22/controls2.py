"""ADM-004m controls, second pass: the two plants whose anchors were multi-line in a CRLF file.

Line-indexed plants, matched on the whole stripped line so the host's core.autocrlf checkout cannot
make an anchor look absent, and restored byte-for-byte against the digest taken before the plant.
"""

from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path

REPO = Path("D:/CUBI/Documents/GitHub/cubi-line1-pub001")
MODULE = "tests/test_admin_application_preferences_v26.py"

PLANTS = [
    (
        "P3 unknown keys dropped not refused",
        "src/construction_pm/administration_api.py",
        199,
        "    if unknown:",
        "    if unknown and False:",
        [
            "test_the_application_row_refuses_the_values_its_tabs_refuse",
            "test_a_patch_body_merges_over_the_stored_row_and_never_leaves_its_scope",
        ],
    ),
    (
        "P4 DTO loses its scope",
        "src/construction_pm/administration_api.py",
        130,
        "    if scope:",
        "    if scope and False:",
        [
            "test_a_project_without_a_row_follows_the_application_row_then_its_own",
            "test_a_patch_body_merges_over_the_stored_row_and_never_leaves_its_scope",
        ],
    ),
]


def run_legs() -> tuple[list[str], str]:
    proc = subprocess.run(
        [
            sys.executable, "-u", "-m", "pytest", MODULE, "-q", "--no-header",
            "-p", "no:cacheprovider", "--tb=no", "-rf",
        ],
        cwd=REPO,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=900,
    )
    failed = sorted(
        line.split("::", 1)[1].split(" ")[0]
        for line in proc.stdout.splitlines()
        if line.startswith("FAILED ")
    )
    summary = next(
        (
            line
            for line in reversed(proc.stdout.splitlines())
            if " passed" in line or " failed" in line or "error" in line
        ),
        "(no summary line)",
    )
    return failed, summary


def main() -> int:
    head = subprocess.run(("git", "rev-parse", "HEAD"), cwd=REPO, capture_output=True, text=True).stdout.strip()
    base = subprocess.run(("git", "rev-parse", "origin/main"), cwd=REPO, capture_output=True, text=True).stdout.strip()
    mb = subprocess.run(("git", "merge-base", "HEAD", "origin/main"), cwd=REPO, capture_output=True, text=True).stdout.strip()
    print(f"CONTROLS PASS 2 head={head[:9]} origin/main={base[:9]} merge_base={mb[:9]} ancestor={mb == base}")
    for rel in sorted({p[1] for p in PLANTS} | {MODULE}):
        sha = subprocess.run(("git", "rev-parse", f"HEAD:{rel}"), cwd=REPO, capture_output=True, text=True).stdout.strip()
        print(f"    blob {rel} head_sha={sha[:12]}")
    print(f"    python={sys.executable}")
    wrong = 0
    for name, rel, lineno, expect, new, legs in PLANTS:
        path = REPO / rel
        raw = path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()[:10]
        lines = raw.decode("utf-8").splitlines(keepends=True)
        current = lines[lineno - 1]
        if current.rstrip("\r\n") != expect:
            print(f"{name}: ANCHOR-MISMATCH {current.rstrip()!r} - skipped")
            wrong += 1
            continue
        ending = "\r\n" if current.endswith("\r\n") else "\n"
        lines[lineno - 1] = new + ending
        path.write_bytes("".join(lines).encode("utf-8"))
        failed, summary = run_legs()
        path.write_bytes(raw)
        restored = hashlib.sha256(path.read_bytes()).hexdigest()[:10] == digest
        hit = [leg for leg in legs if any(leg in f for f in failed)]
        ok = bool(hit) and restored
        wrong += 0 if ok else 1
        print(
            f"{name}: reddened={len(failed)} expected_hit={len(hit)}/{len(legs)} "
            f"restored={restored} :: {summary}"
        )
        for leg in failed:
            print(f"    - {leg}")
    print(f"controls pass 2: {len(PLANTS)}, wrong: {wrong}")
    return 1 if wrong else 0


if __name__ == "__main__":
    raise SystemExit(main())
