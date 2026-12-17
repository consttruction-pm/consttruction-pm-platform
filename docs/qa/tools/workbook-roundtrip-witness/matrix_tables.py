#!/usr/bin/env python
"""Render fidelity-matrix tables from a witness ``roundtrip.json``.

Every figure in ``docs/engineering/ENGINEERING_IMPORT_FIDELITY_MATRIX.md`` must be
one this run observed, so the tables are generated from the evidence file instead of
typed in. Usage::

    py -3 matrix_tables.py <roundtrip.json>

The script only prints; it never writes a document, so the prose around the numbers
stays a human decision.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def _md_row(cells: list[str]) -> str:
    return "| " + " | ".join(cells) + " |"


def _table(headers: list[str], rows: list[list[str]]) -> str:
    lines = [_md_row(headers), _md_row(["---"] * len(headers))]
    lines.extend(_md_row(row) for row in rows)
    return "\n".join(lines)


def run_block(doc: dict) -> str:
    run = doc["run"]
    export = doc["export"]
    reexport = doc["reexport"]
    rows = [
        ["HEAD", f"`{run['head']}`"],
        ["branch", f"`{run['branch']}`"],
        ["generated at", f"`{doc['generated_at']}`"],
        ["python", run["python"]],
        ["runtime", run["runtime"]],
        ["dirty paths", f"{len(run['working_tree_paths'])}"],
        ["source export", f"`{export['sha256']}` ({export['bytes']} bytes)"],
        ["re-export", f"`{reexport['sha256']}` ({reexport['bytes']} bytes)"],
    ]
    return _table(["field", "value"], rows)


def fidelity_block(doc: dict) -> str:
    comparison = doc["comparison"]["per_dataset"]
    fixture = doc["fixture"]["source_rows_per_dataset"]
    rows: list[list[str]] = []
    for dataset in sorted(comparison):
        rep = comparison[dataset]
        cls = rep["classification"]
        rows.append(
            [
                f"`{dataset}`",
                f"`{rep['identity_field']}`",
                str(len(rep["fields"])),
                f"{rep['source_rows']} / {fixture.get(dataset, '?')}",
                str(rep["target_rows"]),
                str(rep["rows_compared"]),
                str(rep["fields_compared"]),
                str(cls["exact_match"]),
                str(cls["documented_semantic_transformation"]),
                str(cls["unsupported_with_explicit_warning"]),
                f"**{cls['unexplained_mismatch']}**",
            ]
        )
    return _table(
        [
            "dataset",
            "identity",
            "fields",
            "source rows",
            "target rows",
            "rows compared",
            "field values compared",
            "exact",
            "documented",
            "unsupported+warned",
            "unexplained",
        ],
        rows,
    )


def totals_block(doc: dict) -> str:
    totals = doc["comparison"]["totals"]
    fixture = doc["fixture"]
    rows = [
        ["source rows in the fixture", str(fixture["source_row_total"])],
        ["rows compared", str(totals["rows_compared"])],
        ["field values compared", str(totals["fields_compared"])],
        ["exact match", str(totals["exact_match"])],
        ["documented semantic transformation", str(totals["documented_semantic_transformation"])],
        ["unsupported with explicit warning", str(totals["unsupported_with_explicit_warning"])],
        ["unexplained mismatch", f"**{totals['unexplained_mismatch']}**"],
        ["unexpected source-only rows", str(len(doc["comparison"]["source_only_unexpected"]))],
        [
            "documented pairs that were not as declared",
            json.dumps(doc["comparison"]["documented_pairs_not_as_declared"]),
        ],
        [
            "source project untouched",
            str(doc["source_untouched"]["unchanged"]),
        ],
        [
            "fixture is not empty",
            f"{not fixture['zero_row_fixture']}",
        ],
        [
            "source and target are different projects",
            f"{fixture['source_project']!r} vs {fixture['target_project']!r}",
        ],
    ]
    return _table(["measurement", "value"], rows)


def coverage_block(doc: dict) -> str:
    coverage = doc["persistence"]["field_coverage_measured_against_canonical_tables"]
    rows: list[list[str]] = []
    for dataset in sorted(coverage):
        rep = coverage[dataset]
        missing = rep["entity_columns_not_carried"]
        derived = rep["workbook_fields_absent_from_table"]
        rows.append(
            [
                f"`{dataset}`",
                f"`{rep['canonical_table']}`",
                f"{len(rep['table_columns'])} - {len(rep['scope_columns'])} scope",
                str(len(rep["workbook_fields"])),
                str(len(missing)),
                ", ".join(f"`{name}`" for name in missing) or "none",
                str(len(derived)),
                ", ".join(f"`{name}`" for name in derived) or "none",
            ]
        )
    return _table(
        [
            "dataset",
            "canonical table",
            "table columns",
            "workbook fields",
            "entity columns not carried",
            "which ones",
            "fields not on the table",
            "which ones",
        ],
        rows,
    )


def manifest_block(doc: dict) -> str:
    manifest = doc["export"]["manifest"]
    rows = [
        [
            str(index + 1),
            f"`{sheet['name']}`",
            "yes" if sheet["importable"] else "no",
            str(sheet["field_count"]),
            str(sheet["row_count"]),
            f"`{sheet['note']}`" if sheet["note"] else "—",
        ]
        for index, sheet in enumerate(manifest["sheets"])
    ]
    table = _table(["#", "sheet", "importable", "fields", "rows", "note"], rows)
    unsupported = _table(
        ["entity not exported", "manifest code"],
        [
            [f"`{entry['entity']}`", f"`{entry['note']}`"]
            for entry in manifest["unsupported_entities"]
        ],
    )
    return f"{table}\n\n### Entities the manifest declares as not exported\n\n{unsupported}"


def staging_block(doc: dict) -> str:
    staging = doc["staging"]["apply"]
    scalars = staging["scalars"]
    rows = [
        ["stages reached", " → ".join(f"`{s}`" for s in staging["stages_reached"])],
        ["session status", f"`{staging['status']}`"],
        ["current stage", f"`{staging['current_stage']}`"],
        ["upload", json.dumps(scalars["upload"], sort_keys=True)],
        ["mapping", json.dumps(scalars["mapping"], sort_keys=True)],
        ["validation", json.dumps(scalars["validation"], sort_keys=True)],
        [
            "conflict detection",
            json.dumps(scalars["conflict_detection"], sort_keys=True),
        ],
        ["preview", json.dumps(scalars["preview"], sort_keys=True)],
        ["commit", json.dumps(scalars["commit"], sort_keys=True)],
        ["results", json.dumps(scalars["results"], sort_keys=True)],
        ["audit entries", str(len(staging["audit"]))],
    ]
    return _table(["stage", "counters as returned by the server"], rows)


def scenario_block(doc: dict) -> str:
    scenarios = doc["scenarios"]
    idem = doc["idempotency"]
    rollback = scenarios["rollback"]
    auth = scenarios["authorization"]
    invalid = scenarios["invalid_reference"]
    unknown = scenarios["unknown_sheet_and_bad_row"]
    rows = [
        [
            "idempotent replay",
            f"same key + same payload → HTTP `{idem['replay_status']}`, "
            f"`replayed: {idem['replay_replayed']}`, created `{idem['replay_created_count']}` "
            f"again in the response only (no second write)",
        ],
        [
            "idempotency key reuse",
            f"same key + other policy → HTTP `{idem['key_reuse_with_other_policy_status']}` "
            f"`{idem['key_reuse_with_other_policy_code']}`",
        ],
        [
            "commit failure",
            f"HTTP `{rollback['apply_status']}` `{', '.join(rollback['error_codes'])}`, "
            f"`rolled_back: {rollback['rolled_back']}`, nothing written: "
            f"`{rollback['nothing_written']}`; same-key retry after the fault: HTTP "
            f"`{rollback['same_key_retry_status']}`, rows `{rollback['retry_wrote_rows']}`",
        ],
        [
            "invalid reference",
            f"HTTP `{invalid['apply_status']}` `{', '.join(invalid['error_codes'])}`, "
            f"valid: `{invalid['valid']}`, table counts unchanged: "
            f"`{invalid['table_counts_unchanged']}`",
        ],
        [
            "unknown sheet / malformed row",
            f"HTTP `{unknown['preview_status']}`, valid: `{unknown['valid']}`, "
            f"`{', '.join(unknown['error_codes'])}`, table counts unchanged: "
            f"`{unknown['table_counts_unchanged']}`",
        ],
        [
            "cross-tenant access",
            f"foreign export → HTTP `{auth['foreign_tenant_export_status']}`, foreign "
            f"preview → HTTP `{auth['foreign_tenant_preview_status']}`",
        ],
        [
            "viewer apply",
            f"HTTP `{auth['viewer_apply_status']}` `{auth['viewer_apply_code']}`; rows "
            f"written by refused roles: `{auth['rows_written_by_refused_roles']}`",
        ],
        [
            "viewer export / preview",
            f"HTTP `{auth['viewer_export_status']}` / `{auth['viewer_preview_status']}` "
            f"(valid: `{auth['viewer_preview_valid']}`) — read paths stay open, the write "
            f"path does not",
        ],
    ]
    return _table(["scenario", "observed result"], rows)


def regression_block(doc: dict) -> str:
    logs = doc["regression_logs"]
    rows = [
        [
            f"`{entry['label']}`",
            str(entry.get("test_functions", "—")),
            str(entry.get("passed", 0)),
            str(entry.get("failed", 0)),
            str(entry.get("skipped", 0)),
            str(entry.get("error", 0)),
            str(entry.get("exit_code")),
            f"{entry.get('seconds', 0)}s",
        ]
        for entry in logs
    ]
    table = _table(
        ["module (own pytest invocation)", "test functions", "passed", "failed",
         "skipped", "errors", "exit code", "wall clock"],
        rows,
    )
    note = (
        f"\n\nAll modules exited zero: "
        f"`{doc.get('regression_exit_zero', 'not recorded by this witness run')}`. "
        f"{doc['counts_are_unique']}."
    )
    return table + note


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    # The evidence contains Persian names and arrows; this console is cp1252.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    doc = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    for title, body in (
        ("run", run_block),
        ("round-trip fidelity per dataset", fidelity_block),
        ("totals", totals_block),
        ("workbook field coverage per dataset", coverage_block),
        ("exported workbook manifest", manifest_block),
        ("staging session returned by apply", staging_block),
        ("failure, replay and authorization scenarios", scenario_block),
        ("regression gate, per module", regression_block),
    ):
        print(f"### {title}\n")
        print(body(doc))
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
