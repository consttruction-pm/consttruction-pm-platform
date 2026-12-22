"""Re-measure the documentary gates on the tree the row is booked on, after the booking text was written.

Order matters: the builder's ``--check`` proves the generated coverage outputs still match the ledger, the two
text legs prove the ADM-004m row is a closed four-cell row in the right place and that its Help quotes are
paired, and the SC-30 census is taken twice - once with the unit's three documentary files reverted to
``origin/main`` (before) and once with them booked (after) - so the booking's own prose is shown to move no
citation bucket. Serial, one subprocess at a time, and every transcript lands in D:/Temp/adm004m.
"""

from __future__ import annotations

import hashlib
import subprocess
import sys
import time
from pathlib import Path

REPO = Path("D:/CUBI/Documents/GitHub/cubi-line1-pub001")
OUT = Path("D:/Temp/adm004m")
DOCFILES = [
    "docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md",
    "docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv",
    "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md",
]
CHECKER = "docs/workspace/evidence/sc22-citation-pairing-2026-12-13/enumerate-cites3.py"
LOG = (OUT / "docs-final.log").open("w", encoding="utf-8")


def run(args: list[str], timeout: int = 900) -> tuple[int, str]:
    started = time.time()
    proc = subprocess.run(
        args, cwd=REPO, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout
    )
    text = proc.stdout + ("\n" + proc.stderr if proc.stderr else "")
    return proc.returncode, text, time.time() - started  # type: ignore[return-value]


def emit(label: str, code: int, text: str, secs: float) -> str:
    tail = [l.strip() for l in text.splitlines() if l.strip()][-3:]
    LOG.write(f"[{label}] exit={code} secs={secs:.1f} sha={hashlib.sha256(text.encode('utf-8')).hexdigest()[:16]}\n")
    for line in tail:
        LOG.write("    " + line[:200] + "\n")
    LOG.flush()
    print(f"{label} exit={code} :: {tail[-1][:150] if tail else '(no output)'}", flush=True)
    return text


def main() -> int:
    code, text, secs = run(["node", "docs/qa/tools/v26-help-parity-audit/build-help-coverage-matrix.mjs", "--check"])
    emit("builder --check", code, text, secs)

    for suite in ("tests/test_matrix_row_shape.py", "tests/test_help_quote_pairing.py"):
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
            print("reverted the three documentary files to origin/main", flush=True)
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
    dirty = subprocess.run(["git", "status", "--porcelain"], cwd=REPO, capture_output=True, text=True).stdout
    LOG.write(f"git status after the documentary gates:\n{dirty}\n")
    LOG.flush()
    print("worktree after gates:", dirty.strip() or "(clean)", flush=True)
    print("DOCS-FINAL-DONE", flush=True)
    LOG.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
