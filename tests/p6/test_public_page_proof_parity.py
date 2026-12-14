"""Parity guard for the public-page browser proof.

A matrix row may only say `VERIFIED` when an observed browser proof exists. For public pages that
proof is the run of ``apps/web/e2e/public-site-responsive.mjs`` whose console log is committed under
``docs/qa/tools/v26-help-parity-audit/logs/``. These tests fail if any of the four sources drifts
apart: the audited page list in the harness, the promoted row set in the matrix generator, the
generated matrix itself, and the committed run log / acceptance report.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARNESS = ROOT / "apps" / "web" / "e2e" / "public-site-responsive.mjs"
GENERATOR = ROOT / "scripts" / "generate_master_page_matrices.py"
TRACE = ROOT / "docs" / "traceability" / "engineering-v26.json"
MATRIX_MD = ROOT / "docs" / "engineering" / "ENGINEERING_PAGE_FIELD_HELP_MATRIX.md"
MATRIX_JSON = ROOT / "docs" / "engineering" / "ENGINEERING_PAGE_FIELD_HELP_MATRIX.json"
LOGS = ROOT / "docs" / "qa" / "tools" / "v26-help-parity-audit" / "logs"
REPORT = ROOT / "docs" / "product" / "CUBI_PAGE_ACCEPTANCE_REPORT.md"
PUBLIC_ROOT = ROOT / "apps" / "web" / "public"
# The assembled site serves the home page from apps/web/index.html (assemble-pages-site.mjs line 60
# copies it to the artifact root); every other English public page is a committed directory page.
NON_DIRECTORY_PAGES = {"/": ROOT / "apps" / "web" / "index.html"}

PAGE_ENTRY = re.compile(
    r'\{\s*path:\s*"([^"]+)",\s*static:\s*(true|false),\s*rows:\s*\[([^\]]*)\]\s*\}'
)
SET_ENTRY = re.compile(r"\"(ENG-PUB-[A-Z0-9-]+)\"")


def audited_pages() -> list[tuple[str, bool, list[str]]]:
    text = HARNESS.read_text(encoding="utf-8")
    block = text.split("export const AUDITED_PAGES = [", 1)[1].split("];", 1)[0]
    return [
        (path, static == "true", [r.strip().strip('"') for r in rows.split(",") if r.strip()])
        for path, static, rows in PAGE_ENTRY.findall(block)
    ]


def generator_set(name: str) -> set[str]:
    text = GENERATOR.read_text(encoding="utf-8")
    block = text.split(f"{name} = ", 1)[1]
    block = block.split("}", 1)[0]
    return set(SET_ENTRY.findall(block))


def matrix_rows() -> dict[str, str]:
    out = {}
    for line in MATRIX_MD.read_text(encoding="utf-8").splitlines():
        if not line.startswith("| ENG-"):
            continue
        fields = [f.strip() for f in line.strip("|").split("|")]
        out[fields[0]] = fields[5]
    return out


def trace_rows() -> dict[str, dict]:
    data = json.loads(TRACE.read_text(encoding="utf-8"))
    return {row["id"]: row for row in data["rows"]}


def responsive_logs() -> list[Path]:
    return sorted(LOGS.glob("public-site-responsive-*.log"))


def test_harness_audits_public_pages_and_lists_rows():
    pages = audited_pages()
    assert len(pages) >= 28, f"responsive harness shrank to {len(pages)} pages"
    assert len({p for p, _, _ in pages}) == len(pages), "duplicate path in the audited set"


def committed_page(path: str) -> Path:
    if path in NON_DIRECTORY_PAGES:
        return NON_DIRECTORY_PAGES[path]
    return PUBLIC_ROOT.joinpath(*path.strip("/").split("/")) / "index.html"


def test_every_audited_page_exists_in_the_checkout():
    missing = []
    for path, _, _ in audited_pages():
        if path.startswith("/de/") or path.startswith("/fa/") or path.startswith("/ar/"):
            continue  # locale trees are produced by the assembler, not committed sources
        if not committed_page(path).is_file():
            missing.append(f"{path} -> {committed_page(path).relative_to(ROOT).as_posix()}")
    assert not missing, f"audited paths without a committed page: {missing}"


def test_audited_paths_stay_inside_the_checkout():
    for path, _, _ in audited_pages():
        resolved = committed_page(path).resolve()
        assert resolved == PUBLIC_ROOT or resolved.is_relative_to(ROOT), path


def test_row_ids_are_public_page_rows_in_the_traceability():
    rows = trace_rows()
    unknown = [
        (path, row_id)
        for path, _, row_ids in audited_pages()
        for row_id in row_ids
        if row_id not in rows or rows[row_id]["kind"] != "public_page"
    ]
    assert not unknown, f"audited entries naming non public_page rows: {unknown}"


def test_generator_promotes_exactly_the_audited_rows():
    promoted = generator_set("PUBLIC_RESPONSIVE")
    audited = {row_id for _, _, row_ids in audited_pages() for row_id in row_ids}
    assert promoted == audited, (
        f"generator-only rows: {sorted(promoted - audited)}; audited-only rows: {sorted(audited - promoted)}"
    )


def test_no_workspace_row_is_promoted_by_the_public_audit():
    promoted = generator_set("PUBLIC_RESPONSIVE")
    assert not [r for r in promoted if not r.startswith("ENG-PUB-")], sorted(promoted)


def test_promoted_rows_read_verified_in_the_generated_matrix():
    statuses = matrix_rows()
    stale = [r for r in generator_set("PUBLIC_RESPONSIVE") if statuses.get(r) != "VERIFIED"]
    assert not stale, f"rows claimed as browser-proved but not VERIFIED in the matrix: {stale}"


def test_verified_public_rows_are_all_in_the_promoted_set():
    statuses = matrix_rows()
    rows = trace_rows()
    proven = generator_set("PUBLIC_RESPONSIVE")
    unproven = [
        rid for rid, st in statuses.items()
        if rid.startswith("ENG-PUB-") and st == "VERIFIED" and rid not in proven
        and rows.get(rid, {}).get("status") == "PARTIAL"
    ]
    assert not unproven, f"PARTIAL public rows marked VERIFIED without a responsive proof: {unproven}"


def test_matrix_json_twin_agrees_with_the_markdown():
    twin = json.loads(MATRIX_JSON.read_text(encoding="utf-8"))
    rows = twin["pages"] if isinstance(twin, dict) and "pages" in twin else twin
    by_id = {r.get("page_id") or r.get("id"): r.get("status") for r in rows}
    statuses = matrix_rows()
    diff = [k for k in statuses if k in by_id and by_id[k] != statuses[k]]
    assert not diff, f"twin disagrees with the markdown for {diff[:5]}"


def test_a_committed_run_log_exists_for_every_promoted_run():
    logs = responsive_logs()
    assert logs, "no public-site-responsive run log is committed"
    body = logs[-1].read_text(encoding="utf-8", errors="replace")
    verdict = re.search(r"RESPONSIVE_AUDIT_(PASSED|FAILED) (\d+)/(\d+)", body)
    assert verdict, "the newest run log carries no RESPONSIVE_AUDIT verdict"
    verdict_kind, done, total = verdict.groups()
    assert verdict_kind == "PASSED", f"the committed responsive run failed ({done}/{total})"
    assert done == total, "the committed responsive run is incomplete"
    assert int(total) == len(audited_pages()) * 3, (
        f"the log reports {total} checks but the harness would run {len(audited_pages()) * 3}"
    )


def test_run_log_records_its_provenance():
    body = responsive_logs()[-1].read_text(encoding="utf-8", errors="replace")
    for key in ("site_sha", "audited_sha", "browser"):
        assert re.search(rf"^\s*{key}\b", body, re.M), f"the run log omits {key}"


def test_acceptance_report_names_the_promoted_rows_and_their_proof():
    body = REPORT.read_text(encoding="utf-8", errors="replace")
    for log in responsive_logs():
        stamp = log.name.replace("public-site-responsive-", "").replace(".log", "")
        assert stamp in body, f"the acceptance report never records the {stamp} responsive run"
    missing = [r for r in sorted(generator_set("PUBLIC_RESPONSIVE")) if r not in body]
    assert not missing, f"rows proved by the harness but absent from the acceptance report: {missing[:6]}"
