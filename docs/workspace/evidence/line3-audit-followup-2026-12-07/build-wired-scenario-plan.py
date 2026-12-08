"""Derive executable test scenarios from the WIRED_WRITE / WIRED_READ rows.

Directive B says these rows are not to be re-audited: what is missing is a
scenario that can actually be run and the shape of evidence that would move the
row forward. Both are mechanical projections of the matrix itself, so they are
generated here rather than hand-copied -- a hand-copied plan drifts away from the
matrix and then the matrix is the only authority nobody checks.

Run from the repository root:

    py docs/workspace/evidence/line3-audit-followup-2026-12-07/build-wired-scenario-plan.py

Nothing in the repository other than the two output files beside this script is
written; the matrix is read only.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

MATRIX = Path("docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md")
OUT_DIR = Path(__file__).resolve().parent
ROW = re.compile(r"^\|\s*([A-Z]{2,6}-\d{2,3})\s*\|")
STOP = {
    "the", "and", "for", "with", "from", "into", "onto", "that", "this", "are",
    "not", "no", "its", "per", "own", "all", "one", "two", "via", "when", "under",
    "tests", "test", "evidence", "proof", "required", "behavior", "matrix",
}


def cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def status_token(status: str) -> str:
    for token in ("WIRED_WRITE", "WIRED_READ", "NOT_AUDITED", "VERIFIED", "MISSING"):
        if status.startswith(token):
            return token
    return status.split(" ")[0].split("(")[0]


def indexed_tests() -> list[Path]:
    tracked = subprocess.run(
        ["git", "ls-files"], check=True, capture_output=True, text=True
    ).stdout.splitlines()
    return [
        Path(path)
        for path in tracked
        if path.endswith(".test.ts")
        or (path.startswith("tests/") and path.endswith(".py") and "conftest" not in path)
    ]


def score(query: str, path: Path) -> int:
    words = {word for word in re.findall(r"[a-z]{4,}", query.lower()) if word not in STOP}
    name = re.sub(r"[_./-]", " ", path.name.lower())
    return sum(1 for word in words if word in name)


def candidates(query: str, tests: list[Path], limit: int = 4) -> list[tuple[Path, int]]:
    ranked = sorted(((path, score(query, path)) for path in tests), key=lambda p: -p[1])
    return [(path, value) for path, value in ranked[:limit] if value > 0]


def steps(required_proof: str) -> list[str]:
    parts = re.split(r",|;\s|\band\b|\+\s", required_proof.replace(" `", "`").replace("` ", "`"))
    cleaned: list[str] = []
    for part in parts:
        part = part.strip(" .")
        if len(part) > 2 and part.lower() not in {"etc", "and"}:
            cleaned.append(part)
    return cleaned


def harness_for(row_id: str, requirement: str, surface: str) -> list[str]:
    text = f"{requirement} {surface}".lower()
    out: list[str] = []
    if re.search(r"window|view|panel|dialog|grid|chart|gantt|menu|toolbar|tab", text):
        out.append("Preview browser (dev server + Playwright/manual capture)")
    if re.search(
        r"persist|revision|api|contract|audit|guard|calcul|schedul|export|import|store"
        r"|permission|privilege|denied|idempot|token",
        text,
    ):
        out.append("pytest against the WSGI app / service layer")
    if re.search(r"\bts\b|client|localization|theme|layout|label", text):
        out.append("node --test via apps/web tsx (src/*.test.ts)")
    return out or ["pytest against the WSGI app / service layer"]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    if not MATRIX.is_file():
        print(f"matrix not found: {MATRIX}", file=sys.stderr)
        return 2
    lines = MATRIX.read_text(encoding="utf-8").splitlines()
    rows = [cells(line) for line in lines if ROW.match(line) and len(cells(line)) == 6]
    tests = indexed_tests()
    head = subprocess.run(["git", "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
    branch = subprocess.run(
        ["git", "rev-parse", "--abbrev-ref", "HEAD"], check=True, capture_output=True, text=True
    ).stdout.strip()

    wanted = [row for row in rows if status_token(row[5]) in {"WIRED_WRITE", "WIRED_READ"}]
    markdown: list[str] = [
        "# WIRED rows -- executable scenarios and required evidence",
        "",
        f"- Matrix: `{MATRIX.as_posix()}`",
        f"- Generated from HEAD `{head}` on `{branch}` by `build-wired-scenario-plan.py`",
        f"- Rows: {len(wanted)} of {len(rows)} requirement rows "
        f"({sum(status_token(r[5]) == 'WIRED_WRITE' for r in wanted)} WIRED_WRITE, "
        f"{sum(status_token(r[5]) == 'WIRED_READ' for r in wanted)} WIRED_READ)",
        "",
        "These rows are not re-audited. Each block below is the scenario to run and the",
        "evidence a future run has to attach. Candidate test paths are name-overlap guesses",
        "against the git index; they are leads to confirm, never proof of coverage.",
        "",
        "Evidence rules that apply to every row:",
        "",
        "1. Record `git rev-parse HEAD` before and after the run; a status change is only",
        "   valid for the SHA that produced the observation.",
        "2. Paste the exact command and its real output (test counts, response codes).",
        "3. A row may not become VERIFIED without an observed result: a passing test, or a",
        "   Preview capture at the stated viewport/locale. File existence is not evidence.",
        "4. A defect found while running a scenario is fixed in code on this branch, tested,",
        "   and reported -- the matrix itself is edited only by its single author.",
        "",
    ]
    tsv: list[str] = ["id\tstatus\trequirement\tsurface\trequired_proof\tharness\tcandidate_tests"]

    for row in rows:
        if status_token(row[5]) not in {"WIRED_WRITE", "WIRED_READ"}:
            continue
        row_id, requirement, source, surface, required_proof, status = row
        cands = candidates(f"{requirement} {surface} {required_proof}", tests)
        harness = harness_for(row_id, requirement, surface)
        markdown += [
            f"## {row_id} -- {requirement}",
            "",
            f"- Matrix status: `{status_token(status)}`",
            f"- Source / surface: {source} -- {surface}",
            f"- Required proof (matrix): {required_proof}",
            "",
            "**Scenario**",
            "",
        ]
        for index, step in enumerate(steps(required_proof), start=1):
            markdown.append(f"{index}. {step}")
        markdown += [
            "",
            "**Harness**",
            "",
        ]
        markdown += [f"- {item}" for item in harness]
        markdown += [
            "",
            "**Evidence to attach**",
            "",
            f"- SHA before/after: `{head}`",
            "- Command line + full result counts (no paraphrase).",
            "- For browser claims: viewport, locale, and the saved capture under "
            "`docs/workspace/evidence/<row-id>-<date>/`.",
            "- For server claims: response code, persisted record re-read, and the audit event id.",
            "",
            "**Candidate test targets (leads, unconfirmed)**",
            "",
        ]
        markdown += [f"- `{path.as_posix()}`" for path, _ in cands] or ["- none matched -- a new test is needed"]
        markdown.append("")
        tsv.append(
            "\t".join(
                [
                    row_id,
                    status_token(status),
                    requirement,
                    surface,
                    required_proof,
                    " + ".join(harness),
                    " ".join(str(path) for path, _ in cands) or "NONE",
                ]
            )
        )

    (OUT_DIR / "wired-rows-scenario-plan.md").write_text("\n".join(markdown) + "\n", encoding="utf-8")
    (OUT_DIR / "wired-rows-scenario-plan.tsv").write_text("\n".join(tsv) + "\n", encoding="utf-8")
    print(f"rows: {len(wanted)} / {len(rows)} requirement rows")
    print(f"wrote {(OUT_DIR / 'wired-rows-scenario-plan.md').name}")
    print(f"wrote {(OUT_DIR / 'wired-rows-scenario-plan.tsv').name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
