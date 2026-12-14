#!/usr/bin/env python
"""Persisted multi-entity workbook round-trip witness (gate ``CUBI_ROUNDTRIP_EVIDENCE``).

The fidelity matrix may only state what this run observes. Every step goes through
the authenticated application routes of a real preview runtime: a source project is
built with the ordinary write paths, its workbook is downloaded as a file, uploaded
to a second project, committed, and the rows are read back from the canonical
tables. The source and the target are never the same object, and the fixture is
never empty.

Usage::

    py -3 witness.py --out <evidence.json> [--pytest-log <module>=<log>] ...

Each ``<log>`` must end with the runner's ``EXIT=<code>`` line; the evidence
records that code, because a pytest summary line cannot prove the process
exited zero.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import re
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path


def _repo_root() -> Path:
    for parent in Path(__file__).resolve().parents:
        if (parent / "src" / "construction_pm").is_dir():
            return parent
    raise RuntimeError("repository root with src/construction_pm not found")


REPO = _repo_root()
for entry in (REPO / "src", REPO / "tests"):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

import test_exchange_workbook as harness  # noqa: E402
from construction_pm import exchange_application as ex  # noqa: E402
from construction_pm.activity_master_repository import (  # noqa: E402
    ActivityPersistenceError,
)
from construction_pm.importing.round_trip_verification import (  # noqa: E402
    MatchClassification,
    RoundTripVerifier,
)
from construction_pm.p6_activity_master_api import (  # noqa: E402
    P6ActivityMasterAPI,
)
from construction_pm.constraint_master_repository import (  # noqa: E402
    ConstraintPersistenceError,
)
from construction_pm.p6_constraint_api import P6ConstraintAPI  # noqa: E402
from construction_pm.preview.runtime import open_preview_runtime  # noqa: E402
from construction_pm.preview.storage import DEMO_USERS_BY_ROLE  # noqa: E402

GATE = "CUBI_ROUNDTRIP_EVIDENCE"
SCHEMA = "cubi-workbook-roundtrip-evidence.v1"
SRC = harness.SRC
DST = harness.DST
SINK = "witness-sink"
# The single field whose value is allowed to change, and the exact pair that
# change has to be. Anything else that differs is reported as unexplained.
DOCUMENTED = {
    "wbs": {
        "parent_wbs_id": (
            f"WBS-{SRC}",
            f"WBS-{DST}",
            "wbs_root_policy=map re-parents the file root's children onto the "
            "target project's own root; no existing WBS node is overwritten",
        )
    }
}
DOCUMENTED_DROP = {"wbs": [f"WBS-{SRC}"]}


def _git(*args: str) -> str:
    import subprocess

    try:
        return subprocess.run(
            ["git", *args], cwd=str(REPO), capture_output=True, text=True, timeout=20
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def _git_status_paths() -> list[str]:
    """Porcelain lines are positionally coded, so the output cannot be stripped.

    ``str.strip()`` on the whole blob eats the leading space of the first line,
    which shifts that path one character left when the status code is sliced off.
    """
    import subprocess

    try:
        raw = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=str(REPO),
            capture_output=True,
            text=True,
            timeout=20,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    return [line[3:] for line in raw.splitlines() if line]


def _file_sha(relative: str) -> str:
    """Pin the exact bytes of a source the run executed, not just the commit."""
    try:
        return hashlib.sha256((REPO / relative).read_bytes()).hexdigest()
    except OSError:
        return ""


# The working tree is dirty while an increment is under test, so ``head`` alone
# cannot say what was measured; these hashes can.
MEASURED_SOURCES = (
    "src/construction_pm/exchange_application.py",
    "src/construction_pm/exchange_api.py",
    "src/construction_pm/http/project_lifecycle_routes.py",
    "src/construction_pm/p6_resource_master_repository.py",
    "src/construction_pm/importing/staging_workflow.py",
    "src/construction_pm/importing/round_trip_verification.py",
    "src/construction_pm/p6_constraint_api.py",
    "src/construction_pm/constraint_master_repository.py",
    "src/construction_pm/p6_code_api.py",
    "src/construction_pm/p6_code_repository.py",
    "src/construction_pm/p6_code_assignment_repository.py",
    "src/construction_pm/p6_user_defined_fields_repository.py",
    "src/construction_pm/p6_user_defined_field_values_repository.py",
    "src/construction_pm/p6_udf_value_api.py",
    "src/construction_pm/preview/runtime.py",
    "src/construction_pm/deployment/production_runtime.py",
    "tests/test_exchange_workbook.py",
    "tests/test_p6_constraint_api.py",
    "docs/qa/tools/workbook-roundtrip-witness/witness.py",
)


def _identity(rows: list[dict[str, str]], dataset: str) -> dict[str, dict[str, str]]:
    # A code dictionary spreads over several rows but is one record keyed by
    # ``code_id``; an assignment's primary key is the four-tuple. The witness
    # therefore builds a composite key for those two sheets so the verifier can
    # still compare them field by field. UDF definitions are keyed by udf_id,
    # and UDF values by (udf_id, object_type, object_id).
    if dataset == "code_definitions":
        for row in rows:
            row["_witness_key"] = f"{row['code_id']}|{row['value_id']}"
        return {row["_witness_key"]: row for row in rows}
    if dataset == "code_assignments":
        for row in rows:
            row["_witness_key"] = "|".join(
                row[field] for field in ("code_id", "value_id", "owner_type", "owner_id")
            )
        return {row["_witness_key"]: row for row in rows}
    if dataset == "udf_definitions":
        for row in rows:
            row["_witness_key"] = row["udf_id"]
        return {row["_witness_key"]: row for row in rows}
    if dataset == "udf_values":
        for row in rows:
            row["_witness_key"] = "|".join(
                row[field] for field in ("udf_id", "object_type", "object_id")
            )
        return {row["_witness_key"]: row for row in rows}
    key = ex.EXCHANGE_DATASETS[dataset]["columns"][0]
    return {row[key]: row for row in rows}


def _compare_dataset(
    source_rows: list[dict[str, str]],
    target_rows: list[dict[str, str]],
    dataset: str,
) -> dict[str, object]:
    """Field-level classification of one dataset through the product's verifier."""
    if dataset in ("code_definitions", "code_assignments", "udf_definitions", "udf_values"):
        key = "_witness_key"
    else:
        key = ex.EXCHANGE_DATASETS[dataset]["columns"][0]
    verifier = RoundTripVerifier()
    for field_name, (_left, _right, description) in DOCUMENTED.get(dataset, {}).items():
        verifier.register_documented_transformation(
            dataset,
            field_name,
            source_type="text",
            target_type="text",
            description=description,
        )
    src = _identity(source_rows, dataset)
    dst = _identity(target_rows, dataset)
    shared = sorted(set(src) & set(dst))
    report = verifier.verify_round_trip(
        {dataset: [src[identity] for identity in shared]},
        {dataset: [dst[identity] for identity in shared]},
        identity_field=key,
        project_id=f"{SRC} -> {DST}",
        source_format="xlsx/canonical export",
        target_format="xlsx/canonical export",
    )
    # The composite-identity sheets carry a synthetic ``_witness_key`` that the
    # verifier counts as a field; subtract it so the reported total reflects
    # only the contract's real columns.
    if dataset in ("code_definitions", "code_assignments"):
        report.total_fields_compared -= len(shared)
        report.exact_matches -= len(shared)
    # A registered transformation is only true if the observed pair is exactly the
    # documented one; otherwise the registration would be hiding a mismatch.
    declared = {
        field_name: (left, right)
        for field_name, (left, right, _note) in DOCUMENTED.get(dataset, {}).items()
    }
    unverified = [
        comparison.to_dict()
        for comparison in report.comparisons
        if comparison.classification
        is MatchClassification.DOCUMENTED_SEMANTIC_TRANSFORMATION
        and (comparison.source_value, comparison.target_value)
        != declared.get(comparison.field_name)
    ]
    expected_missing = sorted(DOCUMENTED_DROP.get(dataset, []))
    source_only = sorted(set(src) - set(dst))
    return {
        "identity_field": key,
        "fields": list(ex.EXCHANGE_DATASETS[dataset]["columns"]),
        "source_rows": len(src),
        "target_rows": len(dst),
        "rows_compared": len(shared),
        "source_checksum": report.source_checksum,
        "target_checksum": report.export_checksum,
        "fields_compared": report.total_fields_compared,
        "classification": {
            MatchClassification.EXACT_MATCH.value: report.exact_matches,
            MatchClassification.DOCUMENTED_SEMANTIC_TRANSFORMATION.value: (
                report.documented_transformations
            ),
            MatchClassification.UNSUPPORTED_WITH_EXPLICIT_WARNING.value: (
                report.unsupported_warnings
            ),
            MatchClassification.UNEXPLAINED_MISMATCH.value: (
                report.unexplained_mismatches
            ),
        },
        "unexplained_examples": report.summary()["unexplained_details"][:10],
        "source_only_rows": source_only,
        "source_only_expected": expected_missing,
        "source_only_unexpected": sorted(set(source_only) - set(expected_missing)),
        "target_only_rows": sorted(set(dst) - set(src)),
        "documented_pairs_not_as_declared": unverified,
    }


def _manifest_report(tables: dict) -> dict[str, object]:
    headers, rows = tables[ex.WORKBOOK_MANIFEST_SHEET]
    position = {name: index for index, name in enumerate(ex.MANIFEST_COLUMNS)}
    sheets = []
    unsupported = []
    schema = []
    for row in rows:
        kind = row[position["kind"]]
        if kind == "sheet":
            sheets.append(
                {
                    "name": row[position["name"]],
                    "field_count": int(row[position["field_count"]]),
                    "row_count": int(row[position["row_count"]]),
                    "importable": row[position["importable"]] == "true",
                    "note": row[position["note"]],
                }
            )
        elif kind == "unsupported_entity":
            unsupported.append(
                {
                    "entity": row[position["name"]],
                    "fields": int(row[position["field_count"]]),
                    "note": row[position["note"]],
                }
            )
        elif kind == "schema":
            schema.append(
                {
                    "name": row[position["name"]],
                    "fields": int(row[position["field_count"]]),
                    "row_count": int(row[position["row_count"]]),
                    "note": row[position["note"]],
                }
            )
    return {
        "headers": headers,
        "sheets": sheets,
        "unsupported_entities": unsupported,
        "schema_rows": schema,
    }


STAGE_KEYS = (
    "upload",
    "mapping",
    "validation",
    "conflict_detection",
    "preview",
    "commit",
    "results",
)


def _stage_report(staging: dict | None) -> dict[str, object]:
    """Describe which staging steps the product actually recorded."""
    if not staging:
        return {}
    reached = {
        key: staging[key] for key in STAGE_KEYS if isinstance(staging.get(key), dict)
    }
    return {
        "session_id": staging.get("session_id"),
        "current_stage": staging.get("current_stage"),
        "status": staging.get("status"),
        "stages_reached": [key for key in STAGE_KEYS if staging.get(key) is not None],
        "scalars": {
            key: {
                name: value
                for name, value in entry.items()
                if not isinstance(value, (list, dict))
            }
            for key, entry in reached.items()
        },
        "collection_lengths": {
            key: {
                name: len(value)
                for name, value in entry.items()
                if isinstance(value, list)
            }
            for key, entry in reached.items()
        },
        "error_count": staging.get("error_count"),
        "warning_count": staging.get("warning_count"),
        "audit": [entry.get("message") for entry in staging.get("audit_entries") or []],
    }


def _parse_pytest_log(label: str, path: Path) -> dict[str, object]:
    text = path.read_text(encoding="utf-8", errors="replace")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    # The summary line alone cannot separate "8 passed" from "8 passed, then a
    # teardown that exited red, so the runner appends the process exit code.
    exit_code: int | None = None
    for line in reversed(lines):
        marker = re.match(r"^EXIT=(\d+)$", line)
        if marker:
            exit_code = int(marker.group(1))
            break
    tail = next((line for line in reversed(lines) if not line.startswith("EXIT=")), "")
    summary = {
        "label": label,
        "log": str(path),
        "summary_line": tail,
        "exit_code": exit_code,
        "exit_zero": None if exit_code is None else exit_code == 0,
    }
    for state in ("passed", "failed", "skipped", "error", "deselected"):
        match = re.search(rf"(\d+) {state}", tail)
        if match:
            summary[state] = int(match.group(1))
    duration = re.search(r"in ([\d.]+)s", tail)
    if duration:
        summary["seconds"] = float(duration.group(1))
    # Test-function counts come from the file, not from the summary line, so the
    # matrix can report each module separately instead of adding them together.
    try:
        module = (REPO / "tests" / f"{label}.py").read_text(
            encoding="utf-8", errors="replace"
        )
    except OSError:
        module = ""
    if module:
        summary["test_functions"] = len(
            re.findall(r"^\s*def test_", module, flags=re.M)
        )
    return summary


SCOPE_COLUMNS = ("tenant_id", "project_id", "project_revision", "record_revision")


def _coverage(runtime) -> dict[str, object]:
    """Measure, per dataset, which canonical table columns the workbook carries."""
    report: dict[str, object] = {}
    for dataset in ex.WORKBOOK_IMPORT_ORDER:
        table = harness.SOURCE_TABLES[dataset]
        columns = [
            row[1]
            for row in runtime.connection.execute(f"PRAGMA table_info({table})").fetchall()
        ]
        carried = list(ex.EXCHANGE_DATASETS[dataset]["columns"])
        entity_columns = [name for name in columns if name not in SCOPE_COLUMNS]
        report[dataset] = {
            "canonical_table": table,
            "table_columns": columns,
            "scope_columns": [name for name in columns if name in SCOPE_COLUMNS],
            "workbook_fields": carried,
            "workbook_fields_absent_from_table": [
                name for name in carried if name not in columns
            ],
            "entity_columns_not_carried": [
                name for name in entity_columns if name not in carried
            ],
        }
    return report


def run(work: Path, pytest_logs: list[tuple[str, Path]]) -> dict[str, object]:
    """Drive the real routes; the SQLite files stay in ``work``, never in the repo."""
    runtime = open_preview_runtime(work / "witness.sqlite3", reset=True)
    evidence: dict[str, object] = {}
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        cookie = admin.session_id
        app = runtime.app

        harness._projects(app, cookie)
        harness._create_project(app, cookie, SINK, "Witness refusal sink")
        harness._seed_entities(runtime, app, cookie, SRC)

        source_before = harness._snapshot(app, cookie, SRC)
        fingerprints_before = harness._fingerprints(source_before)
        target_before = harness._table_counts(runtime, DST)

        workbook = harness._workbook_bytes(app, cookie, SRC)
        tables = harness._table(workbook)
        sheet_rows = {
            name: len(rows) for name, (headers, rows) in tables.items()
        }

        viewer = runtime.sessions.create(DEMO_USERS_BY_ROLE["viewer"])
        newcomer = runtime.sessions.create(DEMO_USERS_BY_ROLE["newcomer"])
        counts_before_deny = harness._table_counts(runtime, DST)
        viewer_export = harness._workbook(app, viewer.session_id, SRC)[0]
        viewer_preview_status, viewer_preview = harness._wb_preview(
            app, viewer.session_id, DST, workbook
        )
        viewer_apply_status, viewer_apply = harness._wb_apply(
            app, viewer.session_id, DST, workbook, "witness-viewer"
        )
        outsider_export = harness._workbook(app, newcomer.session_id, SRC)[0]
        outsider_preview_status, _outsider = harness._wb_preview(
            app, newcomer.session_id, SRC, workbook
        )
        authorization = {
            "viewer_export_status": viewer_export,
            "viewer_preview_status": viewer_preview_status,
            "viewer_preview_valid": viewer_preview.get("valid"),
            "viewer_apply_status": viewer_apply_status,
            "viewer_apply_code": viewer_apply.get("code"),
            "foreign_tenant_export_status": outsider_export,
            "foreign_tenant_preview_status": outsider_preview_status,
            "rows_written_by_refused_roles": harness._table_counts(runtime, DST)
            != counts_before_deny,
        }

        preview_status, preview = harness._wb_preview(app, cookie, DST, workbook)
        apply_status, applied = harness._wb_apply(
            app, cookie, DST, workbook, "witness-apply-1"
        )
        replay_status, replay = harness._wb_apply(
            app, cookie, DST, workbook, "witness-apply-1"
        )
        reuse_status, reuse = harness._wb_apply(
            app, cookie, DST, workbook, "witness-apply-1", policy="reject"
        )

        target_after = harness._table_counts(runtime, DST)
        reexported = harness._workbook_bytes(app, cookie, DST)
        reexport_tables = harness._table(reexported)
        source_after = harness._snapshot(app, cookie, SRC)
        target_snapshot = harness._snapshot(app, cookie, DST)

        comparison = {
            dataset: _compare_dataset(source_before[dataset], target_snapshot[dataset], dataset)
            for dataset in ex.WORKBOOK_IMPORT_ORDER
        }
        totals = {
            bucket: sum(
                int(dataset["classification"][bucket]) for dataset in comparison.values()
            )
            for bucket in (
                MatchClassification.EXACT_MATCH.value,
                MatchClassification.DOCUMENTED_SEMANTIC_TRANSFORMATION.value,
                MatchClassification.UNSUPPORTED_WITH_EXPLICIT_WARNING.value,
                MatchClassification.UNEXPLAINED_MISMATCH.value,
            )
        }

        # Register-level proof: the value the file carried is what the target stored.
        stored = {
            "wbs.WBS-WB-A.name": harness._register(runtime, "wbs", DST, "WBS-WB-A")["name"],
            "wbs.WBS-WB-A.parent_wbs_id": harness._register(
                runtime, "wbs", DST, "WBS-WB-A"
            )["parent_wbs_id"],
            "wbs.WBS-WB-B.parent_wbs_id": harness._register(
                runtime, "wbs", DST, "WBS-WB-B"
            )["parent_wbs_id"],
            "resources.RES-WB-2.name": harness._register(
                runtime, "resources", DST, "RES-WB-2"
            )["name"],
            "resources.RES-WB-2.default_units_per_time": harness._register(
                runtime, "resources", DST, "RES-WB-2"
            )["default_units_per_time"],
            "activities.ACT-WB-2.name": harness._register(
                runtime, "activities", DST, "ACT-WB-2"
            )["name"],
            "costs.EXP-WB-2.name": harness._register(
                runtime, "costs", DST, "EXP-WB-2"
            )["name"],
            "relationships.REL-WB-4.lag_value": str(
                harness._register(runtime, "relationships", DST, "REL-WB-4")["lag_value"]
            ),
            "constraints.CON-WB-1.constraint_date": harness._register(
                runtime, "constraints", DST, "CON-WB-1"
            )["constraint_date"],
            "constraints.CON-WB-3.constraint_type": harness._register(
                runtime, "constraints", DST, "CON-WB-3"
            )["constraint_type"],
            "constraints.CON-WB-3.activity_id": harness._register(
                runtime, "constraints", DST, "CON-WB-3"
            )["activity_id"],
        }

        # --- refused writes: invalid reference in an edited file ---------------
        from openpyxl import load_workbook
        import io as _io

        edited = load_workbook(_io.BytesIO(workbook))
        sheet = edited["activities"]
        header = [cell.value for cell in sheet[1]]
        row = [cell.value for cell in sheet[2]]
        row[header.index("wbs_id")] = "WBS-NOWHERE"
        sheet.delete_rows(2)
        sheet.insert_rows(2)
        for index, value in enumerate(row, start=1):
            sheet.cell(row=2, column=index, value=value)
        buffer = _io.BytesIO()
        edited.save(buffer)
        invalid_before = harness._table_counts(runtime, SINK)
        invalid_status, invalid = harness._wb_apply(
            app, cookie, SINK, buffer.getvalue(), "witness-invalid-1"
        )
        invalid_counts = harness._table_counts(runtime, SINK)

        # --- refused writes: a sheet the product does not import ---------------
        from openpyxl import Workbook

        junk = Workbook()
        notes = junk.active
        notes.title = "notes"
        notes.append(["operator", "2026-01-02"])
        activities = junk.create_sheet("activities")
        activities.append([*ex.ACTIVITY_COLUMNS, "spare_column"])
        activities.append(
            ["ACT-BAD-1", "Orphan", "Task Dependent", "Not Started", "", "",
             "3", "working-day", "0", "WBS-NOWHERE", "x", "y"]
        )
        junk_buffer = _io.BytesIO()
        junk.save(junk_buffer)
        unknown_before = harness._table_counts(runtime, SINK)
        unknown_status, unknown = harness._wb_preview(
            app, cookie, SINK, junk_buffer.getvalue()
        )
        unknown_counts = harness._table_counts(runtime, SINK)

        # --- refused writes: constraint rows the write boundary also refuses ----
        # The row that points at an activity the same file creates is the control:
        # if the sheet were simply unreadable, that row would be reported too.
        bad_constraints = harness._append_sheet_rows(
            workbook,
            {
                "activities": [
                    {"activity_id": "ACT-WB-LOE", "name": "Effort bay",
                     "activity_type": "Level of Effort", "status": "Not Started",
                     "duration_value": "4", "duration_unit": "working-day",
                     "percent_complete": "0", "wbs_id": "WBS-WB-A"},
                    {"activity_id": "ACT-WB-PEND", "name": "Survey run",
                     "activity_type": "Task Dependent", "status": "Not Started",
                     "duration_value": "2", "duration_unit": "working-day",
                     "percent_complete": "0", "wbs_id": "WBS-WB-A"},
                ],
                "constraints": [
                    {"constraint_id": "CON-WIT-1", "activity_id": "ACT-NOWHERE",
                     "constraint_type": "MANDATORY_FINISH",
                     "constraint_date": "2026-03-04"},
                    {"constraint_id": "CON-WIT-2", "activity_id": "ACT-WB-4",
                     "constraint_type": "FINISH_NO_EARLIER_THAN",
                     "constraint_date": "2026-03-05"},
                    {"constraint_id": "CON-WB-1", "activity_id": "ACT-WB-1",
                     "constraint_type": "START_NO_EARLIER_THAN",
                     "constraint_date": "2026-03-06"},
                    {"constraint_id": "CON-WIT-3", "activity_id": "ACT-WB-LOE",
                     "constraint_type": "MANDATORY_START",
                     "constraint_date": "2026-03-07"},
                    {"constraint_id": "CON-WIT-4", "activity_id": "ACT-WB-2",
                     "constraint_type": "Start On", "constraint_date": ""},
                    {"constraint_id": "CON-WIT-5", "activity_id": "ACT-WB-PEND",
                     "constraint_type": "FINISH_NO_LATER_THAN",
                     "constraint_date": "2026-03-08"},
                ],
            },
        )
        bad_table = harness._table(bad_constraints)
        bad_headers = bad_table["constraints"][0]
        rows_by_line = {
            line: str(row[bad_headers.index("constraint_id")])
            for line, row in enumerate(bad_table["constraints"][1], start=2)
        }
        constraint_preview_status, constraint_preview = harness._wb_preview(
            app, cookie, SINK, bad_constraints
        )
        codes: dict[str, list[dict[str, object]]] = {}
        for error in constraint_preview.get("errors", []):
            if error["sheet"] != "constraints":
                continue
            codes.setdefault(error["code"], []).append(
                {
                    "row": error["row"],
                    "field": error["field"],
                    "constraint_id": rows_by_line.get(error["row"]),
                }
            )
        constraint_counts_before = harness._table_counts(runtime, SINK)
        constraint_apply_status, constraint_apply = harness._wb_apply(
            app, cookie, SINK, bad_constraints, "witness-constraint-refuse-1"
        )
        constraint_counts_after = harness._table_counts(runtime, SINK)
        constraint_refusal_evidence = {
            "preview_status": constraint_preview_status,
            "preview_valid": constraint_preview.get("valid"),
            "error_codes": {code: sorted(entries, key=str) for code, entries in sorted(codes.items())},
            "well_formed_pending_row_errors": sorted(
                (
                    {"code": error["code"], "field": error["field"]}
                    for error in constraint_preview.get("errors", [])
                    if error["sheet"] == "constraints"
                    and rows_by_line.get(error["row"]) == "CON-WIT-5"
                ),
                key=str,
            ),
            "apply_status": constraint_apply_status,
            "apply_valid": constraint_apply.get("valid"),
            "staging_status": (constraint_apply.get("staging") or {}).get("status"),
            "table_counts_before": constraint_counts_before,
            "table_counts_after_refusal": constraint_counts_after,
            "nothing_written": constraint_counts_after == constraint_counts_before,
        }

        # --- rolled back writes: mid-batch persistence fault -------------------
        rollback_runtime = open_preview_runtime(
            work / "witness-rollback.sqlite3", reset=True
        )
        try:
            rollback_admin = rollback_runtime.sessions.create(
                DEMO_USERS_BY_ROLE["admin"]
            )
            rollback_cookie = rollback_admin.session_id
            rollback_app = rollback_runtime.app
            harness._projects(rollback_app, rollback_cookie)
            harness._seed_entities(rollback_runtime, rollback_app, rollback_cookie, SRC)
            rollback_workbook = harness._workbook_bytes(
                rollback_app, rollback_cookie, SRC
            )
            before = harness._table_counts(rollback_runtime, DST)
            original_create = P6ActivityMasterAPI.create
            state = {"fail": True}

            def inject_fault(self, activity, *, auth_context):
                if state["fail"]:
                    raise ActivityPersistenceError("ACTIVITY_PERSISTENCE_FAULT")
                return original_create(self, activity, auth_context=auth_context)

            P6ActivityMasterAPI.create = inject_fault
            try:
                failed_status, failed = harness._wb_apply(
                    rollback_app, rollback_cookie, DST, rollback_workbook,
                    "witness-rollback-1",
                )
            finally:
                P6ActivityMasterAPI.create = original_create
            after_failure = harness._table_counts(rollback_runtime, DST)
            state["fail"] = False
            retry_status, retry = harness._wb_apply(
                rollback_app, rollback_cookie, DST, rollback_workbook,
                "witness-rollback-1",
            )
            after_retry = harness._table_counts(rollback_runtime, DST)
            rollback_evidence = {
                "apply_status": failed_status,
                "rolled_back": failed.get("rolled_back"),
                "error_codes": [error["code"] for error in failed.get("errors", [])],
                "table_counts_before": before,
                "table_counts_after_failure": after_failure,
                "nothing_written": after_failure == before,
                "staging": _stage_report(failed.get("staging")),
                "same_key_retry_status": retry_status,
                "same_key_retry_replayed": retry.get("replayed"),
                "table_counts_after_retry": after_retry,
                "retry_wrote_rows": sum(
                    after_retry[name] - before[name] for name in after_retry
                ),
            }

            # --- rolled back writes: a fault after constraint rows were written --
            # The register is the dataset that used to commit itself, so this is the
            # proof that the two rows written before the fault were not durable.
            harness._create_project(
                rollback_app, rollback_cookie, SINK, "Witness constraint rollback sink"
            )
            sink_before = harness._table_counts(rollback_runtime, SINK)
            original_constraint_create = P6ConstraintAPI.create
            calls = {"count": 0}

            def inject_constraint_fault(self, constraint, *, auth_context):
                calls["count"] += 1
                if calls["count"] == 3:
                    raise ConstraintPersistenceError("CONSTRAINT_PERSISTENCE_FAULT")
                return original_constraint_create(
                    self, constraint, auth_context=auth_context
                )

            P6ConstraintAPI.create = inject_constraint_fault
            try:
                cr_status, cr_failed = harness._wb_apply(
                    rollback_app, rollback_cookie, SINK, rollback_workbook,
                    "witness-constraint-rollback-1",
                )
            finally:
                P6ConstraintAPI.create = original_constraint_create
            reached_before_fault = calls["count"]
            calls["count"] = 0
            cr_counts = harness._table_counts(rollback_runtime, SINK)
            retry_c_status, retry_c = harness._wb_apply(
                rollback_app, rollback_cookie, SINK, rollback_workbook,
                "witness-constraint-rollback-1",
            )
            retry_c_counts = harness._table_counts(rollback_runtime, SINK)
            sink_rows = harness._rows(
                harness._export(rollback_app, rollback_cookie, SINK, "constraints")
            )
            constraint_rollback_evidence = {
                "why": "a constraint INSERT that committed on its own would leave two "
                "rows durable while every other dataset rolled back",
                "create_calls_reached_before_fault": reached_before_fault,
                "apply_status": cr_status,
                "rolled_back": cr_failed.get("rolled_back"),
                "error_codes": [error["code"] for error in cr_failed.get("errors", [])],
                "table_counts_before": sink_before,
                "table_counts_after_failure": cr_counts,
                "nothing_survives_the_rollback": cr_counts == sink_before,
                "same_key_retry_status": retry_c_status,
                "same_key_retry_replayed": retry_c.get("replayed"),
                "retry_created_constraints": (retry_c.get("created") or {}).get(
                    "constraints"
                ),
                "table_counts_after_retry": retry_c_counts,
                "sink_exported_constraints": {
                    row["constraint_id"]: {
                        "activity_id": row["activity_id"],
                        "constraint_type": row["constraint_type"],
                        "constraint_date": row["constraint_date"],
                    }
                    for row in sorted(sink_rows, key=lambda item: item["constraint_id"])
                },
            }
        finally:
            rollback_runtime.close()

        evidence = {
            "gate": GATE,
            "schema": SCHEMA,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "run": {
                "repository": REPO.name,
                "head": _git("rev-parse", "HEAD"),
                "branch": _git("rev-parse", "--abbrev-ref", "HEAD"),
                "working_tree_paths": _git_status_paths(),
                "measured_sources": {
                    relative: _file_sha(relative) for relative in MEASURED_SOURCES
                },
                "python": platform.python_version(),
                "platform": platform.platform(),
                "runtime": "construction_pm preview runtime (SQLite), authenticated "
                "demo users through the real HTTP routes",
                "source_object_and_target_object_are_distinct": SRC != DST,
            },
            "fixture": {
                "source_project": SRC,
                "target_project": DST,
                "source_rows_per_dataset": {
                    dataset: len(source_before[dataset])
                    for dataset in ex.WORKBOOK_IMPORT_ORDER
                },
                "source_row_total": sum(
                    len(rows) for rows in source_before.values()
                ),
                "zero_row_fixture": sum(len(rows) for rows in source_before.values()) == 0,
                "identities": "application test identities; no production account "
                "credential was requested, used or logged",
            },
            "export": {
                "route": f"GET /api/projects/{SRC}/exchange/workbook",
                "bytes": len(workbook),
                "sha256": hashlib.sha256(workbook).hexdigest(),
                "sheets": list(tables),
                "sheet_row_counts": sheet_rows,
                "manifest": _manifest_report(tables),
            },
            "staging": {
                "preview": _stage_report(preview.get("staging")),
                "apply": _stage_report(applied.get("staging")),
            },
            "preview": {
                "http_status": preview_status,
                "valid": preview.get("valid"),
                "errors": preview.get("errors"),
                "warnings": preview.get("warnings"),
                "row_count": preview.get("row_count"),
                "accepted": preview.get("accepted"),
                "rejected": preview.get("rejected"),
                "datasets": [
                    {
                        "dataset": entry["dataset"],
                        "importable": entry["importable"],
                        "row_count": entry["row_count"],
                        "mapped_columns": entry.get("mapped_columns"),
                        "unknown_columns": entry.get("unknown_columns"),
                        "missing_columns": entry.get("missing_columns"),
                        "reason": entry.get("reason"),
                        "wbs_root": entry.get("wbs_root"),
                    }
                    for entry in preview.get("datasets", [])
                ],
            },
            "apply": {
                "http_status": apply_status,
                "valid": applied.get("valid"),
                "atomic": applied.get("atomic"),
                "created": applied.get("created"),
                "created_count": applied.get("created_count"),
                "replayed": applied.get("replayed"),
                "idempotency_key": applied.get("idempotency_key"),
                "wbs_root": applied.get("datasets", [{}])[0].get("wbs_root")
                if applied.get("datasets")
                else None,
            },
            "idempotency": {
                "replay_status": replay_status,
                "replay_replayed": replay.get("replayed"),
                "replay_created_count": replay.get("created_count"),
                "key_reuse_with_other_policy_status": reuse_status,
                "key_reuse_with_other_policy_code": reuse.get("code"),
            },
            "reexport": {
                "route": f"GET /api/projects/{DST}/exchange/workbook",
                "bytes": len(reexported),
                "sha256": hashlib.sha256(reexported).hexdigest(),
                "sheet_row_counts": {
                    name: len(rows) for name, (headers, rows) in reexport_tables.items()
                },
            },
            "comparison": {
                "per_dataset": comparison,
                "totals": {
                    "fields_compared": sum(
                        int(dataset["fields_compared"]) for dataset in comparison.values()
                    ),
                    "rows_compared": sum(
                        int(dataset["rows_compared"]) for dataset in comparison.values()
                    ),
                    **totals,
                },
                "source_only_unexpected": sorted(
                    identity
                    for dataset in comparison.values()
                    for identity in dataset["source_only_unexpected"]
                ),
                "documented_pairs_not_as_declared": {
                    name: dataset["documented_pairs_not_as_declared"]
                    for name, dataset in comparison.items()
                    if dataset["documented_pairs_not_as_declared"]
                },
            },
            "persistence": {
                "table_counts_before_target": target_before,
                "table_counts_after_target": target_after,
                "delta_equals_created": {
                    name: target_after[name] - target_before[name]
                    for name in target_after
                },
                "stored_values_read_from_canonical_tables": stored,
                "field_coverage_measured_against_canonical_tables": _coverage(runtime),
            },
            "scenarios": {
                "invalid_reference": {
                    "apply_status": invalid_status,
                    "valid": invalid.get("valid"),
                    "error_codes": sorted(
                        {error["code"] for error in invalid.get("errors", [])}
                    ),
                    "table_counts_unchanged": invalid_counts == invalid_before,
                },
                "unknown_sheet_and_bad_row": {
                    "preview_status": unknown_status,
                    "valid": unknown.get("valid"),
                    "error_codes": sorted(
                        {error["code"] for error in unknown.get("errors", [])}
                    ),
                    "table_counts_unchanged": unknown_counts == unknown_before,
                },
                "rollback": rollback_evidence,
                "constraint_refusals": constraint_refusal_evidence,
                "constraint_rollback": constraint_rollback_evidence,
                "authorization": authorization,
            },
            "source_untouched": {
                "fingerprints_before": fingerprints_before,
                "fingerprints_after": harness._fingerprints(source_after),
                "unchanged": fingerprints_before
                == harness._fingerprints(source_after),
            },
            "regression_logs": [
                _parse_pytest_log(label, path) for label, path in pytest_logs
            ],
        }
        evidence["counts_are_unique"] = (
            "each module ran as its own pytest invocation; the matrix must report "
            "them per module and must not add them together"
        )
        evidence["regression_exit_zero"] = bool(pytest_logs) and all(
            entry["exit_zero"] is True for entry in evidence["regression_logs"]
        )
        return evidence
    finally:
        runtime.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument(
        "--pytest-log",
        action="append",
        default=[],
        metavar="LABEL=PATH",
        help="attach one per-module pytest log to the evidence",
    )
    args = parser.parse_args()
    logs: list[tuple[str, Path]] = []
    for item in args.pytest_log:
        label, _, path = item.partition("=")
        if path and Path(path).is_file():
            logs.append((label, Path(path)))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix="cubi-witness-", ignore_cleanup_errors=True
    ) as scratch:
        evidence = run(Path(scratch), logs)
    args.out.write_text(
        json.dumps(evidence, indent=2, sort_keys=True, ensure_ascii=False),
        encoding="utf-8",
    )
    totals = evidence["comparison"]["totals"]
    print(f"written {args.out}")
    print(
        "fields_compared={fields_compared} exact={exact} documented={doc} "
        "unsupported={uns} unexplained={unex}".format(
            fields_compared=totals["fields_compared"],
            exact=totals[MatchClassification.EXACT_MATCH.value],
            doc=totals[MatchClassification.DOCUMENTED_SEMANTIC_TRANSFORMATION.value],
            uns=totals[MatchClassification.UNSUPPORTED_WITH_EXPLICIT_WARNING.value],
            unex=totals[MatchClassification.UNEXPLAINED_MISMATCH.value],
        )
    )
    print("source_only_unexpected=", evidence["comparison"]["source_only_unexpected"])
    print("source_untouched=", evidence["source_untouched"]["unchanged"])
    refusals = evidence["scenarios"]["constraint_refusals"]
    cr_rollback = evidence["scenarios"]["constraint_rollback"]
    print("constraint_refusal_codes=", sorted(refusals["error_codes"]))
    print("constraint_rollback_clean=", cr_rollback["nothing_survives_the_rollback"])
    return 0 if (
        totals[MatchClassification.UNEXPLAINED_MISMATCH.value] == 0
        and not evidence["comparison"]["source_only_unexpected"]
        and evidence["source_untouched"]["unchanged"]
        and refusals["nothing_written"]
        and not refusals["well_formed_pending_row_errors"]
        and cr_rollback["nothing_survives_the_rollback"]
    ) else 1


if __name__ == "__main__":
    raise SystemExit(main())
