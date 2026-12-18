"""Repair the TOOLS-005b sweep's own damage: a CRLF file was re-escaped, so every line ends \r\r\n.

gates/t005b-sweep-register434.py decoded bytes (which keeps the checkout's CRLF), then re-applied
\n -> \r\n, doubling the carriage returns. The corruption is deterministic, so it is undone here by
collapsing each "\r\r\n" back to "\r\n" - no committed content is discarded, and the citation
substitutions the sweep intended stay in place. Each repaired file is then checked against the blob
HEAD holds for that path: after normalizing newlines, the two must differ only on lines that carry a
pages.txt/register citation, which is printed as a per-file count.
"""

import pathlib
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[1]
FILES = [
    "apps/web/e2e/tools005b-baseline-source-v26.mjs",
    "apps/web/src/workspace-dialogs.ts",
    "docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv",
    "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md",
    "src/construction_pm/deployment/migrations.py",
    "src/construction_pm/http/project_lifecycle_routes.py",
    "src/construction_pm/p6_baseline_assignment.py",
    "src/construction_pm/summarize.py",
    "src/construction_pm/summarize_persistence.py",
    "tests/test_migrations_summary_baseline_register.py",
    "tests/test_p6_baseline_current_project_source.py",
    "tests/test_summarize.py",
    "tests/test_summarize_baseline_source.py",
    "tests/test_summarize_preview_live_source.py",
]

bad = 0
for rel in FILES:
    path = ROOT / rel
    raw = path.read_bytes()
    doubled = raw.count(b"\r\r\n")
    fixed = raw.replace(b"\r\r\n", b"\r\n")
    if fixed != raw:
        path.write_bytes(fixed)
    # Every remaining difference against HEAD must be a citation line.
    head = subprocess.run(
        ["git", "show", f"HEAD:{rel}"], cwd=ROOT, capture_output=True
    ).stdout.decode("utf-8").splitlines()
    now = fixed.decode("utf-8").splitlines()
    if len(head) != len(now):
        print("LINE_COUNT_CHANGED", rel, len(head), "->", len(now))
        bad += 1
        continue
    diff = [(i, h, n) for i, (h, n) in enumerate(zip(head, now), 1) if h != n]
    citation = [d for d in diff if "pages.txt:2352" in d[2] or "register p" in d[2] or "register page" in d[2]]
    stray = [d for d in diff if d not in citation]
    print(f"{rel} doubled_cr={doubled} changed_lines={len(diff)} citation_lines={len(citation)} stray={len(stray)}")
    for i, h, n in stray[:3]:
        print("   STRAY", i, repr(h[:90]), "->", repr(n[:90]))
    bad += len(stray)

print("REPAIR_VERDICT=" + ("clean" if bad == 0 else f"problems={bad}"))
raise SystemExit(0 if bad == 0 else 2)
