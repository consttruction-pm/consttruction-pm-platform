"""ADM-004n: re-measure the documentary gates on the tree the row is booked on.

Same shape ADM-004m's instrument took, with this unit's four documentary files. Order matters: the builder's
``--check`` proves the generated coverage outputs still match the ledger, the four text legs prove the ADM-004n
row is a closed four-cell row in the right place, that its Help quotes are paired, that the harness the unit
added is listed in both the register and the census it belongs to, and that the witness boots the way the CI
lane requires, and the SC-30 census is taken twice - once with the unit's documentary files reverted to
``origin/main`` (before) and once with them booked at ``HEAD`` (after) - so the booking's own prose is shown to
move no citation bucket. The ledger census is printed for both heads too, because #2752 and #2755 rewrote ledger
notes under this unit while it was in review: the buckets have to be shown identical rather than asserted.
Serial, one subprocess at a time, transcripts in D:/Temp/adm004n.
"""

from __future__ import annotations

import hashlib
import subprocess
import sys
import time
from pathlib import Path

REPO = Path("D:/CUBI/Documents/GitHub/cubi-line1-pub001")
OUT = Path("D:/Temp/adm004n")
DOCFILES = [
    "docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv",
    "docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md",
    "docs/qa/tools/v26-help-parity-audit/help-coverage-matrix.tsv",
    "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md",
]
CHECKER = "docs/workspace/evidence/sc22-citation-pairing-2026-12-13/enumerate-cites3.py"
LOG = (OUT / "docs-final.log").open("w", encoding="utf-8")


def run(args: list[str], timeout: int = 900) -> tuple[int, str, float]:
    started = time.time()
    proc = subprocess.run(
        args, cwd=REPO, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout
    )
    return proc.returncode, proc.stdout + ("\n" + proc.stderr if proc.stderr else ""), time.time() - started


def emit(label: str, code: int, text: str, secs: float) -> None:
    tail = [l.strip() for l in text.splitlines() if l.strip()][-3:]
    LOG.write(f"[{label}] exit={code} secs={secs:.1f} sha={hashlib.sha256(text.encode('utf-8')).hexdigest()[:16]}\n")
    for line in tail:
        LOG.write("    " + line[:200] + "\n")
    LOG.flush()
    print(f"{label} exit={code} :: {tail[-1][:150] if tail else '(no output)'}", flush=True)


def main() -> int:
    code, text, secs = run(["node", "docs/qa/tools/v26-help-parity-audit/build-help-coverage-matrix.mjs", "--check"])
    emit("builder --check", code, text, secs)

    # The two documentary legs the row shape and the Help quotes are policed by, plus the two that read this
    # unit's own additions: the census compares the harness list against the register's rows (this unit added
    # one of each), and the boot contract is what the CI witness lane expects of a new harness.
    suites = (
        "tests/test_matrix_row_shape.py",
        "tests/test_help_quote_pairing.py",
        "tests/test_e2e_harness_register_census.py",
        "tests/test_witness_ci_boot_contract.py",
    )
    for suite in suites:
        code, text, secs = run(
            [sys.executable, "-u", "-m", "pytest", suite, "-q", "--no-header", "-p", "no:cacheprovider", "--tb=line", "-rf"]
        )
        summary = next(
            (l.strip() for l in reversed(text.splitlines()) if " passed" in l or " failed" in l or "error" in l),
            "(no summary)",
        )
        LOG.write(f"[{suite}] exit={code} :: {summary}\n")
        LOG.flush()
        print(f"{suite} exit={code} :: {summary}", flush=True)

    for label, target in (("census-before-booking.txt", "origin/main"), ("census-after-booking.txt", "HEAD")):
        if target != "HEAD":
            for f in DOCFILES:
                subprocess.run(["git", "checkout", target, "--", f], cwd=REPO, capture_output=True)
            print("reverted the four documentary files to origin/main", flush=True)
        code, text, secs = run([sys.executable, "-u", CHECKER, ".", "--compare"], 1200)
        (OUT / label).write_text(text, encoding="utf-8")
        head = text.splitlines()
        LOG.write(f"[{label}] exit={code} secs={secs:.1f} bytes={len(text.encode('utf-8'))} :: {' | '.join(head[1:2])}\n")
        LOG.flush()
        print(f"{label} exit={code} bytes={len(text.encode('utf-8'))} :: {head[1] if len(head) > 1 else '?'}", flush=True)
        if target != "HEAD":
            for f in DOCFILES:
                subprocess.run(["git", "checkout", "HEAD", "--", f], cwd=REPO, capture_output=True)
                subprocess.run(["git", "checkout", "--", f], cwd=REPO, capture_output=True)
            print("restored the booked tree", flush=True)

    a = (OUT / "census-before-booking.txt").read_bytes()
    b = (OUT / "census-after-booking.txt").read_bytes()
    same = a == b
    print(
        f"census before/after: bytes {len(a)} vs {len(b)} identical={same} "
        f"sha {hashlib.sha256(a).hexdigest()[:16]} / {hashlib.sha256(b).hexdigest()[:16]}",
        flush=True,
    )
    LOG.write(f"census before/after identical={same} bytes={len(a)}/{len(b)}\n")

    code, text, secs = run(
        [sys.executable, "-u", "docs/workspace/evidence/adm004n-app-wide-window-2026-12-23/ledgercensus.py",
         "HEAD", "origin/main"], 300
    )
    (OUT / "ledgercensus.log").write_text(text, encoding="utf-8")
    emit("ledger census HEAD vs origin/main", code, text, secs)

    dirty = subprocess.run(["git", "status", "--porcelain"], cwd=REPO, capture_output=True, text=True).stdout
    LOG.write(f"git status after the documentary gates:\n{dirty}\n")
    LOG.flush()
    print("worktree after gates:", dirty.strip() or "(clean)", flush=True)
    print("DOCS-FINAL-DONE", flush=True)
    LOG.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
