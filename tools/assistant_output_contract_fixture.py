"""Reduce a runtime witness to the answer shapes the output contract catalog is built from.

``tests/ai_action_output_witness.py`` records, per tool id, every distinct top-level shape a handler
answered with during ``tests/test_ai_action_*.py``, nested to a bounded depth.
:mod:`construction_pm.ai_action_output_schemas` only types the *top* level, so this keeps the part of
the record that the catalog can be checked against and drops the rest. The set is collected in parts,
in alphabetical order, because one process does not finish inside a run window on this host;
the part files are passed together so an id reached in two parts keeps both shapes. Three parts cover
``tests/test_ai_action_*.py``; a fourth re-runs the Form Builder family after the plugin started
watching ``validate_payload``, which is the only channel through which those tools refuse a payload::

    files=(tests/test_ai_action_*.py)
    for part in 1 2 3; do  # ${files[*]:0:18}, ${files[*]:18:15}, ${files[*]:33}
      CUBI_OUTPUT_WITNESS=D:/Temp/witness-$part.jsonl py -3 -X utf8 -m pytest \\
          -p ai_action_output_witness $chunk -q
    done
    CUBI_OUTPUT_WITNESS=D:/Temp/witness-4.jsonl py -3 -X utf8 -m pytest \\
        -p ai_action_output_witness tests/test_ai_action_form_tools.py -q
    py -3 -X utf8 tools/assistant_output_contract_fixture.py \\
        --witness D:/Temp/witness-1.jsonl D:/Temp/witness-2.jsonl \\
                  D:/Temp/witness-3.jsonl D:/Temp/witness-4.jsonl

The result is committed to ``tests/resources/ai_action_answer_shapes.jsonl`` and replayed by
``tests/architecture/test_ai_action_output_schemas.py``. Two decisions are deliberate:

* only ids the two surfaces really register are written, because a shape for an id nothing composes
  would make the replay test depend on tools a deployment never builds;
* a key's type is kept exactly as observed, including ``null`` and any key that appeared with two
  types across shapes - the catalog has to be *narrower* than the record, and the test is what
  proves the narrowing dropped only the ambiguous keys.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Mapping

REPO = Path(__file__).resolve().parents[1]
DEFAULT_WITNESS = Path(r"D:/Temp/witness.jsonl")
TARGET = REPO / "tests/resources/ai_action_answer_shapes.jsonl"


def _head_type(description: object) -> str:
    """The runtime type of one recorded key, ignoring whatever sits inside a container."""

    if isinstance(description, str):
        return description
    if isinstance(description, Mapping):
        if "object" in description:
            return "object"
        if "array" in description:
            return "array"
    return "unknown"


def _shape(signature: str) -> dict[str, str]:
    return {
        str(key): _head_type(description)
        for key, description in json.loads(signature).items()
    }


def reduce_witness(records: list[dict], shipped: set[str]) -> tuple[list[dict], list[str]]:
    rows: list[dict] = []
    skipped: list[str] = []
    for record in records:
        tool_name = record["tool_name"]
        if tool_name not in shipped:
            skipped.append(tool_name)
            continue
        shapes: list[dict[str, str]] = []
        seen: set[str] = set()
        for signature in sorted(record.get("answers") or {}):
            shape = _shape(signature)
            encoded = json.dumps(shape, sort_keys=True)
            if encoded in seen:  # two deep shapes can share one top-level shape
                continue
            seen.add(encoded)
            shapes.append(shape)
        rows.append(
            {
                "tool_name": tool_name,
                "shapes": shapes,
                "refusals": sorted(record.get("refusals") or {}),
                "errors": sorted(record.get("errors") or {}),
            }
        )
    return sorted(rows, key=lambda row: row["tool_name"]), sorted(skipped)


def merge_records(batches: list[list[dict]]) -> list[dict]:
    """Union witness lines that came from separate pytest processes.

    The whole ``tests/test_ai_action_*.py`` set does not fit inside one run on this host, so the
    witness is collected in chunks. A chunk sees only the shapes its own tests reached, so the
    records are joined per tool id: one id keeps every distinct answer signature and every refusal
    code any chunk observed, with the counts added. Joining happens before the shipped-set filter so
    an id measured in two chunks is still one row.
    """

    merged: dict[str, dict] = {}
    for records in batches:
        for record in records:
            tool_name = record["tool_name"]
            slot = merged.setdefault(
                tool_name, {"tool_name": tool_name, "answers": {}, "refusals": {}, "errors": {}}
            )
            for bucket in ("answers", "refusals", "errors"):
                for key, value in (record.get(bucket) or {}).items():
                    if bucket == "answers":
                        observed = slot[bucket].setdefault(
                            key, {"count": 0, "keys": list(value.get("keys") or [])}
                        )
                        observed["count"] += int(value.get("count") or 0)
                    else:
                        slot[bucket][key] = slot[bucket].get(key, 0) + int(value or 0)
    return sorted(merged.values(), key=lambda row: row["tool_name"])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--witness",
        type=Path,
        nargs="+",
        default=[DEFAULT_WITNESS],
        help="one or more witness files; pass every chunk of a split run so their ids union",
    )
    parser.add_argument("--out", type=Path, default=TARGET)
    parser.add_argument(
        "--offline",
        action="store_true",
        help="keep every witnessed id instead of booting the surfaces for the shipped set",
    )
    args = parser.parse_args(argv)

    batches = [
        [
            json.loads(line)
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        for path in args.witness
    ]
    records = merge_records(batches)
    if args.offline:
        shipped = {record["tool_name"] for record in records}
    else:
        sys.path.insert(0, str(REPO / "src"))
        sys.path.insert(0, str(REPO / "tools"))
        import assistant_contract_integrity  # noqa: PLC0415

        surface = assistant_contract_integrity.boot()
        shipped = set(surface["preview"]) | set(surface["connector"])

    rows, skipped = reduce_witness(records, shipped)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        "".join(json.dumps(row, sort_keys=True) + "\n" for row in rows),
        encoding="utf-8",
        newline="\n",
    )
    typed = sum(len(row["shapes"]) for row in rows)
    print(f"witness ids: {len(records)}  written: {len(rows)}  shapes: {typed}")
    print(f"not registered, skipped: {skipped}")
    missing = sorted(shipped - {row["tool_name"] for row in rows})
    print(f"registered but never answered: {missing}")
    print(f"-> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
