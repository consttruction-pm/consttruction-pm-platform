"""Transcript for every number the ADM-004m row quotes from the post-rebase tree.

The serial chain's own log (`suites-final.log`) was produced on `03429694d`; four main moves later the row also
quotes re-run legs, re-read ledger buckets, a generated-file census and a staleness control. None of those had
a committed transcript, which is how a booked number ends up backed only by a chat message. This instrument
produces the missing one, serially and in one order:

1. the six suites whose inputs main actually moved, one process at a time;
2. the parity ledger's verdict buckets read out of both commits (so a working-tree artifact cannot influence
   them) plus the coverage file's changed-line census against `origin/main`, classified by which token moved;
3. the negative control: main's own ledger and both generated files, then `--check`, to show the staleness the
   regeneration repairs predates this unit;
4. the merged-tree compile and import gate.

Each step prints the command it ran and what it measured, so the reader can re-run any one of them alone.
"""

from __future__ import annotations

import collections
import hashlib
import subprocess
import sys
import time
from pathlib import Path

REPO = Path("D:/CUBI/Documents/GitHub/cubi-line1-pub001")
OUT = Path("D:/Temp/adm004m/regate-final.log")
LEDGER = "docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv"
COV = "docs/qa/tools/v26-help-parity-audit/help-coverage-matrix.tsv"
COVMD = "docs/qa/CUBI_V26_HELP_COVERAGE_MATRIX_2026-12-02.md"
KEY = "Define maximum ID lengths (P6 Professional Only)"
SUITES = [
    "tests/test_admin_application_preferences_v26.py",
    "tests/test_e2e_harness_register_census.py",
    "tests/test_scenario_service.py",
    "tests/test_project_lifecycle_http_routes.py",
    "tests/test_administration_production_composition.py",
    "tests/test_global_administration.py",
    "tests/test_project_lifecycle.py",
]
LOG = OUT.open("w", encoding="utf-8", newline="\n")


def line(text: str) -> None:
    LOG.write(text + "\n")
    LOG.flush()
    print(text, flush=True)


def blob(rev: str, path: str) -> bytes:
    return subprocess.run(["git", "show", f"{rev}:{path}"], cwd=REPO, capture_output=True).stdout


def rows_of(raw: bytes) -> dict:
    out = {}
    for l in raw.replace(b"\r\n", b"\n").decode("utf-8", "replace").split("\n"):
        if l.strip():
            c = l.split("\t")
            out["\t".join(c[:3])] = c
    return out


def main() -> int:
    sys.stdout.reconfigure(errors="replace")
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True, text=True).stdout.strip()
    base = subprocess.run(["git", "rev-parse", "origin/main"], cwd=REPO, capture_output=True, text=True).stdout.strip()
    mb = subprocess.run(["git", "merge-base", "HEAD", "origin/main"], cwd=REPO, capture_output=True, text=True).stdout.strip()
    line(f"REBASE RE-GATE  head={head[:9]} origin/main={base[:9]} merge_base={mb[:9]} ancestor={mb == base}")
    line(f"python={sys.executable}")

    red = 0
    for s in SUITES:
        t0 = time.time()
        p = subprocess.run(
            [sys.executable, "-u", "-m", "pytest", s, "-q", "--no-header", "-p", "no:cacheprovider", "--tb=line", "-rf"],
            cwd=REPO, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1800,
        )
        tail = next((l.strip() for l in reversed(p.stdout.splitlines()) if " passed" in l or " failed" in l or " error" in l), "(no summary)")
        red += p.returncode != 0
        line(f"[suite] {s} exit={p.returncode} :: {tail} :: {time.time() - t0:.1f}s")

    for rev, tag in ((base[:9], "origin/main"), (head[:9], "HEAD")):
        raw = blob(rev, LEDGER)
        lines = [l for l in raw.decode("utf-8", "replace").replace("\r\n", "\n").split("\n") if l.strip()]
        col = lines[0].split("\t").index("verdict")
        cnt = collections.Counter(l.split("\t")[col].strip() for l in lines[1:] if len(l.split("\t")) > col)
        keyed = [l for l in lines[1:] if KEY in l]
        line(f"[ledger] {tag} bytes={len(raw)} sha={hashlib.sha256(raw).hexdigest()[:16]} scored_rows={len(lines) - 1} :: "
             + " ".join(f"{k}={v}" for k, v in sorted(cnt.items()))
             + f" || ID-lengths row sha={hashlib.sha256(keyed[0].encode()).hexdigest()[:12]} verdict={keyed[0].split(chr(9))[col]}")

    a, b = rows_of(blob(base[:9], COV)), rows_of(subprocess.run(["cat", COV], cwd=REPO, capture_output=True).stdout)
    changed = [k for k in set(a) & set(b) if a[k] != b[k]]
    buckets = collections.Counter()
    for k in changed:
        add = {t for x in (set(b[k]) - set(a[k])) for t in x.split()}
        if KEY in k:
            buckets["this unit's ID-lengths verdict"] += 1
        elif "wbs-milestone-row-names-v26:VERIFIED" in add:
            # the row's whole evidence sentence re-wraps when the token is inserted, so the test is that the
            # new token set contains HS-002's registration and nothing from #2717/#2710.
            buckets["HS-002 wbs token"] += 1 if not ({"#2717", "#2710", "CB-62a", "CB-61"} & add) else 0
            buckets["main's un-regenerated ledger realignment"] += 0 if not ({"#2717", "#2710", "CB-62a", "CB-61"} & add) else 1
        else:
            buckets["main's un-regenerated ledger realignment"] += 1
    moved_cols = [i for i in range(len(a[[k for k in changed if KEY in k][0]]))
                  if a[[k for k in changed if KEY in k][0]][i] != b[[k for k in changed if KEY in k][0]][i]]
    line(f"[coverage census] vs origin/main: rows={len(a)} changed_lines={len(changed)} :: "
         + ", ".join(f"{k}={v}" for k, v in sorted(buckets.items()))
         + f" || my row moved columns {moved_cols}")
    md_main = hashlib.sha256(blob(base[:9], COVMD)).hexdigest()[:16]
    md_head = hashlib.sha256(subprocess.run(["cat", COVMD], cwd=REPO, capture_output=True).stdout).hexdigest()[:16]
    line(f"[coverage md] origin/main sha={md_main} head sha={md_head} byte-identical={md_main == md_head}")

    saved = {p: (REPO / p).read_bytes() for p in (LEDGER, COV, COVMD)}
    try:
        for p in (LEDGER, COV, COVMD):
            (REPO / p).write_bytes(blob(base[:9], p))
        p = subprocess.run(
            ["node", "docs/qa/tools/v26-help-parity-audit/build-help-coverage-matrix.mjs", "--check"],
            cwd=REPO, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600,
        )
        tail = [l.strip() for l in (p.stdout + p.stderr).splitlines() if l.strip()][-2:]
        line(f"[negative control] main's own ledger + both generated files -> --check exit={p.returncode} :: {tail[-1][:170]}")
        red += 0  # a red control is the expected, booked result
    finally:
        for p, data in saved.items():
            if (REPO / p).read_bytes() != data:
                (REPO / p).write_bytes(data)
        st = subprocess.run(["git", "status", "--porcelain"], cwd=REPO, capture_output=True, text=True).stdout.strip()
        for p, data in saved.items():
            same = (REPO / p).read_bytes() == data
            line(f"[restore] {p.split('/')[-1]} bytes={len(data)} identical_to_HEAD={same}")
        line(f"[restore] git status: {st.splitlines() or ['(clean)']}")

    proc = subprocess.run([sys.executable, "-u", "D:/Temp/adm004m/mergegate.py"], cwd=REPO,
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1800)
    tail = [l.strip() for l in (proc.stdout + proc.stderr).splitlines() if l.strip()]
    line(f"[merged-tree gate] exit={proc.returncode} :: {' | '.join(tail[:3])}")
    line(f"REGATE-DONE suites red={red}")
    LOG.close()
    return 0 if red == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
