#!/usr/bin/env python3
"""Witness support for the workbook browser round-trip.

Three subcommands, all read-mostly and all printing JSON on stdout:

  modules   -- the real on-disk origin of the Python modules the flow imports, so
               an editable install of a different clone can never pass unnoticed.
  structure -- the structural fingerprint of an .xlsx workbook: sheet names, header
               columns, data-row counts and a per-row hash set, so source workbook,
               target workbook and the rendered read model can be compared exactly.
  preview   -- the server's own workbook validation for a file, with accept/reject
               counts and the reason code for every rejected row.

Usage:
  py -3 e2e/witness-support.py modules
  py -3 e2e/witness-support.py structure --workbook <file.xlsx>
  py -3 e2e/witness-support.py preview --workbook <file.xlsx> --base http://127.0.0.1:4481 \
      --project CUBI-REF-003 --tenant cubi-preview-tenant --role admin
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import sys
import urllib.parse
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path


def _repo_root() -> Path:
    for candidate in Path(__file__).resolve().parents:
        if (candidate / "src" / "construction_pm").is_dir():
            return candidate
    raise SystemExit("repo root with src/construction_pm not found")


ROOT = _repo_root()
sys.path.insert(0, str(ROOT / "src"))

MODULES = [
    "construction_pm.preview.storage",
    "construction_pm.preview.runtime",
    "construction_pm.exchange_api",
    "construction_pm.exchange_application",
    "construction_pm.p6_xlsx_codec",
    "construction_pm.importing.reference_journal",
    "construction_pm.scheduling.calendar_exception_overlay",
]


def modules() -> dict:
    import importlib

    resolved = {}
    for name in MODULES:
        try:
            module = importlib.import_module(name)
            resolved[name] = module.__file__
        except Exception as exc:  # noqa: BLE001 - report, never hide
            resolved[name] = f"IMPORT_FAILED: {type(exc).__name__}: {exc}"
    return {
        "repo_root": str(ROOT),
        "sys_path_head": [str(entry) for entry in sys.path[:3]],
        "modules": resolved,
    }


def structure(workbook: Path) -> dict:
    from openpyxl import load_workbook

    book = load_workbook(workbook, read_only=True, data_only=True)
    sheets = []
    try:
        for sheet in book.worksheets:
            rows = sheet.iter_rows(values_only=True)
            header = next(rows, None)
            columns = [str(cell) if cell is not None else "" for cell in (header or ())]
            hashes = []
            first_column = []
            for row in rows:
                if row is None or all(cell is None for cell in row):
                    continue
                cells = ["" if cell is None else str(cell) for cell in row]
                hashes.append(hashlib.sha1("\x1f".join(cells).encode("utf-8")).hexdigest()[:16])
                if cells:
                    first_column.append(cells[0])
            sheets.append({
                "sheet": sheet.title,
                "columns": columns,
                "data_rows": len(hashes),
                "row_hash_set": sorted(set(hashes)),
                "distinct_row_hashes": len(set(hashes)),
                "first_column": columns[0] if columns else "",
                "first_column_ids": sorted(set(first_column)),
                "distinct_first_column_ids": len(set(first_column)),
            })
    finally:
        book.close()
    return {
        "workbook": str(workbook),
        "bytes": workbook.stat().st_size,
        "sha256": hashlib.sha256(workbook.read_bytes()).hexdigest(),
        "sheet_count": len(sheets),
        "sheets": sheets,
    }


def preview(args: argparse.Namespace) -> dict:
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
    opener.open(urllib.request.Request(
        f"{args.base}/preview/login",
        data=urllib.parse.urlencode({"role": args.role, "next": "/app"}).encode(),
    ), timeout=180)
    content = base64.b64encode(Path(args.workbook).read_bytes()).decode("ascii")
    body = json.dumps({"content": content, "wbs_root_policy": args.wbs_root_policy}).encode("utf-8")
    request = urllib.request.Request(
        f"{args.base}/api/projects/{urllib.parse.quote(args.project)}/exchange/workbook/preview",
        data=body,
        headers={
            "X-Tenant-Id": args.tenant,
            "X-Project-Id": args.project,
            "X-Project-Revision": args.revision,
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with opener.open(request, timeout=900) as response:
            raw = response.read()
            status = response.status
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        status = exc.code
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        payload = {"valid": False, "errors": [{"code": "UNPARSEABLE_PREVIEW_RESPONSE"}],
                   "raw_preview": raw[:200].decode("utf-8", "replace")}
    errors = payload.get("errors") or []
    by_code: dict[str, int] = {}
    by_dataset: dict[str, int] = {}
    for error in errors:
        code = str(error.get("code") or error.get("message") or "UNKNOWN")
        dataset = str(error.get("dataset") or error.get("sheet") or "?")
        by_code[code] = by_code.get(code, 0) + 1
        by_dataset[dataset] = by_dataset.get(dataset, 0) + 1
    return {
        "http_status": status,
        "error_code": payload.get("code"),
        "message_key": payload.get("message_key"),
        "valid": payload.get("valid"),
        "row_count": payload.get("row_count"),
        "accepted": payload.get("accepted"),
        "rejected": payload.get("rejected"),
        "sheets": payload.get("sheets"),
        "errors_total": len(errors),
        "errors_by_code": dict(sorted(by_code.items(), key=lambda item: (-item[1], item[0]))),
        "errors_by_dataset": dict(sorted(by_dataset.items(), key=lambda item: (-item[1], item[0]))),
        "sample_errors": errors[:12],
        "warnings": (payload.get("warnings") or [])[:6],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Workbook witness support helpers.")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("modules")
    structure_parser = sub.add_parser("structure")
    structure_parser.add_argument("--workbook", required=True)
    preview_parser = sub.add_parser("preview")
    preview_parser.add_argument("--workbook", required=True)
    preview_parser.add_argument("--base", required=True)
    preview_parser.add_argument("--project", required=True)
    preview_parser.add_argument("--tenant", default="cubi-preview-tenant")
    preview_parser.add_argument("--role", default="admin")
    preview_parser.add_argument("--revision", default="1")
    preview_parser.add_argument("--wbs-root-policy", default="reject")
    args = parser.parse_args()
    if args.command == "modules":
        result = modules()
    elif args.command == "structure":
        result = structure(Path(args.workbook))
    else:
        result = preview(args)
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
