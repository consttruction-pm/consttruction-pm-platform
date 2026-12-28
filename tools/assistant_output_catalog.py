"""§2.B - turn the runtime witness into ``src/construction_pm/ai_action_output_schemas.py``.

The catalog is a record of measurements, so this is the only place its contents are decided, and it is
committed so a reviewer can re-derive the module and diff it against the one in ``src/``. Two stages in
one file because neither is useful without the other: the witness records what handlers *answered*,
and the gate records what a write answers *before* anyone decides, and a host needs both in one
contract.

Run the witness first, one pytest process per chunk (a whole ``tests/test_ai_action_*.py`` run does not
fit a window on this host)::

    CUBI_OUTPUT_WITNESS=D:/Temp/witness-1.jsonl PYTHONPATH=src py -3 -X utf8 -m pytest \
        -p tests.ai_action_output_witness -p no:cacheprovider -q tests/test_ai_action_activity_tools.py

then reduce the chunks into the committed corpus, which is what
``tests/architecture/test_ai_action_output_schemas.py`` replays::

    PYTHONPATH=src py -3 tools/assistant_output_contract_fixture.py \
        --witness D:/Temp/witness-1.jsonl D:/Temp/witness-2.jsonl \
        D:/Temp/witness-3.jsonl D:/Temp/witness-4.jsonl \
        --out tests/resources/ai_action_answer_shapes.jsonl

and finally emit the module::

    PYTHONPATH=src py -3 tools/assistant_output_catalog.py \
        --chunk D:/Temp/witness-1.jsonl --chunk D:/Temp/witness-2.jsonl \
        --chunk D:/Temp/witness-3.jsonl --chunk D:/Temp/witness-4.jsonl

The chunks, not the reduced corpus, are the input here: the reduction flattens a nested mapping to
``"object"`` and an array to ``"array"``, which is right for a test fixture and not enough to type an
array's ``items`` -- and an array with no ``items`` is rejected by ``ai_gateway._validate_value`` at the
first real answer.

Three rules the emitter does not negotiate:

* A key is typed only when every observed shape agrees on one runtime type. A key seen as two types, or
  only ever as ``null``, is left undeclared; ``additionalProperties: true`` lets it through untyped.
* Never ``enum``, never ``required``. A count, an id or a timestamp is not a constant, and a rejected
  proposal, a not-found read and a replayed answer legitimately carry different keys.
* Nothing from the old static harvest is merged in. The four ids it resolved on its own described the
  tool-specification mapping rather than the handler's answer, which is the class of error §2.B exists
  to avoid.

The pending envelope ``HostedWriteApprovalGate`` answers with (:data:`PENDING_SCHEMA`) is folded into
every write-class id, because the gateway validates that answer too. A pending key whose measured type
disagreed was dropped from both sides rather than guessed at, and the count is printed so a silent
collision cannot pass unnoticed.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Mapping, Sequence

REPO = Path(__file__).resolve().parents[1]
TARGET = REPO / "src" / "construction_pm" / "ai_action_output_schemas.py"
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tools"))

SIMPLE = ("string", "integer", "number", "boolean")
WRITE_CLASSES = frozenset({"write", "destructive"})

TOKENS = {
    "string": "_STRING",
    "integer": "_INTEGER",
    "number": "_NUMBER",
    "boolean": "_BOOLEAN",
    "object": "_OBJECT",
}


# ---------------------------------------------------------------------------
# Stage 1: the measurement to typed properties
# ---------------------------------------------------------------------------


def load_records(paths: Sequence[Path]) -> dict[str, dict]:
    """Union every chunk through the same function the committed fixture uses."""

    from assistant_output_contract_fixture import merge_records

    batches = [
        [json.loads(raw) for raw in path.read_text(encoding="utf-8").splitlines() if raw.strip()]
        for path in paths
    ]
    return {record["tool_name"]: record for record in merge_records(batches)}


def widen(observed: set[str]) -> str | None:
    """One runtime type for every observation, else ``None``."""

    if "null" in observed and len(observed) > 1:
        return None  # a key that is sometimes None cannot be promised as a scalar
    if len(observed) != 1:
        return None
    return next(iter(observed))


def shape_of(record: dict) -> tuple[dict[str, dict], set[str]]:
    """(typed properties, keys the witness could not resolve) for one id's recorded answers."""

    seen: dict[str, set[str]] = {}
    arrays: dict[str, set[str]] = {}
    for signature in record.get("answers") or {}:
        for key, description in json.loads(signature).items():
            if isinstance(description, str):
                seen.setdefault(key, set()).add(description)
            elif isinstance(description, Mapping) and "object" in description:
                seen.setdefault(key, set()).add("object")
            elif isinstance(description, Mapping) and "array" in description:
                seen.setdefault(key, set()).add("array")
                for element in description["array"]:
                    payload = json.loads(element)
                    kind = (
                        payload
                        if isinstance(payload, str)
                        else ("object" if "object" in payload else "array")
                    )
                    arrays.setdefault(key, set()).add(kind)
    properties: dict[str, dict] = {}
    ambiguous: set[str] = set()
    for key, observed in seen.items():
        kind = widen(observed)
        if kind == "object":
            properties[key] = {"type": "object", "additionalProperties": True}
        elif kind == "array":
            elements = arrays.get(key, set())
            if len(elements) != 1 or elements == {"array"}:
                ambiguous.add(key)  # a nested array is deeper than this catalog promises
                continue
            element = next(iter(elements))
            if element == "object":
                properties[key] = {
                    "type": "array",
                    "items": {"type": "object", "additionalProperties": True},
                }
            else:
                properties[key] = {"type": "array", "items": {"type": element}}
        elif kind in SIMPLE:
            properties[key] = {"type": kind}
        else:
            ambiguous.add(key)  # unresolved, or observed only as null
    return properties, ambiguous


def booted_surface() -> dict[str, dict]:
    """Every id either host surface advertises, with the class each really registers."""

    from construction_pm import mcp_server_cli
    from construction_pm.ai_gateway import CapabilityRegistry
    from construction_pm.preview.runtime import open_preview_runtime
    from construction_pm.qoder_capability_registration import register_tools_as_capabilities

    tmp = Path(tempfile.mkdtemp(prefix="cubi-catalog-"))
    os.environ["CUBI_MCP_DB"] = str(tmp / "connector.db")
    os.environ["CUBI_AI_ACTIONS_ENABLED"] = "1"
    bundle = mcp_server_cli._compose(mcp_server_cli._compose_identity())
    connector = {c.capability_id: c for c in bundle["gateway"].registry.snapshot()}
    runtime = open_preview_runtime(str(tmp / "preview.sqlite3"), reset=True)
    try:
        tools = tuple(runtime.ai_action_tools)
    finally:
        runtime.close()
    preview = {c.capability_id: c for c in register_tools_as_capabilities(CapabilityRegistry(), tools)}
    every = {**preview, **connector}
    return {
        name: {"side_effect": str(getattr(c, "side_effect", "read")), "surfaces": name in preview and name in connector}
        for name, c in every.items()
    }


def build_catalog(records: dict[str, dict], surface: dict[str, dict]) -> dict:
    """``{"catalog": ..., "refusals": ..., "unmeasured": ...}`` for the ids the hosts advertise."""

    from construction_pm.ai_gateway import _validate_schema
    from construction_pm.qoder_hosted_approval import PENDING_SCHEMA

    catalog: dict[str, dict] = {}
    refusals: dict[str, list[str]] = {}
    unmeasured: list[str] = []
    collisions: list[str] = []
    for name in sorted(surface):
        record = records.get(name) or {}
        properties, ambiguous = shape_of(record) if record else ({}, set())
        codes = sorted(set(record.get("refusals") or {}))
        if codes:
            refusals[name] = codes
        if not properties:
            unmeasured.append(name)
            continue
        entry = {"type": "object", "additionalProperties": True, "properties": properties}
        if surface[name]["side_effect"] in WRITE_CLASSES:
            for key, node in dict(PENDING_SCHEMA).items():
                existing = properties.get(key)
                if existing is None:
                    properties[key] = node
                elif json.dumps(existing, sort_keys=True) != json.dumps(node, sort_keys=True):
                    collisions.append(f"{name}.{key}: measured={existing} pending={node}")
                    properties.pop(key)
        _validate_schema(entry, code="GATEWAY_OUTPUT_INVALID")
        catalog[name] = {"properties": properties, "shapes": len(record.get("answers") or {})}
    return {
        "catalog": catalog,
        "refusals": refusals,
        "unmeasured": unmeasured,
        "collisions": collisions,
        "dropped": {
            name: sorted(shape_of(records[name])[1]) for name in catalog if name in records
        },
    }


# ---------------------------------------------------------------------------
# Stage 2: the catalog to a module
# ---------------------------------------------------------------------------


def render_node(node: Mapping[str, object]) -> str:
    kind = node["type"]
    if kind in TOKENS:
        return TOKENS[cast_str(kind)]
    if kind == "array":
        items = node["items"]
        assert isinstance(items, Mapping), node
        element = items["type"]
        if element in ("string", "integer", "number", "boolean"):
            return f"_ARRAY_OF_{cast_str(element).upper()}"
        if element == "object":
            return "_ARRAY_OF_OBJECTS"
    raise AssertionError(f"unrenderable node: {node!r}")


def cast_str(value: object) -> str:
    return value if isinstance(value, str) else str(value)


def module_lines(built: dict, records: dict[str, dict]) -> list[str]:
    catalog = built["catalog"]
    lines: list[str] = []
    emit = lines.append
    emit('"""§2.B - the answer shape each AI action tool was measured producing.')
    emit("")
    emit("This module is a record of measurements, not a design document. Every key below was")
    emit("present in a mapping a real handler returned to the real runtime during")
    emit("``tests/test_ai_action_*.py``, run with the witness plugin enabled in four chunks::")
    emit("")
    emit("    CUBI_OUTPUT_WITNESS=D:/Temp/witness-1.jsonl PYTHONPATH=src py -3 -X utf8 -m pytest \\\\")
    emit("        -p tests.ai_action_output_witness -p no:cacheprovider -q @D:/Temp/wchunk_00")
    emit("")
    emit("(one chunk per pytest process; the four files are unioned by ``tools/")
    emit("assistant_output_contract_fixture.py::merge_records`` before anything is typed). The fourth")
    emit("chunk re-runs the Form Builder family after ``tests/ai_action_output_witness.py`` started")
    emit("watching ``validate_payload`` as well as the executor, which is where those tools refuse a")
    emit("payload the runtime never checks against ``input_schema``.")
    emit("")
    emit("``tests/ai_action_output_witness.py`` records one JSON object per tool id: the")
    emit("distinct top-level shapes it answered with (each key carrying its runtime type, and for a")
    emit("mapping or sequence the shape inside it), the refusal codes it raised instead of an answer,")
    emit("and the unexpected exception types. ``tests/architecture/test_ai_action_output_schemas.py``")
    emit("replays those recorded shapes against this catalog, so an entry here that stops matching the")
    emit("runtime fails a test rather than ageing quietly.")
    emit("")
    emit("Three deliberate limits, all of them consequences of where the schema is enforced:")
    emit("")
    emit("* ``UniversalCapabilityGateway.invoke`` validates the result *after* the canonical service")
    emit("  has committed, so a promise that is merely wrong turns a successful write into")
    emit("  ``GATEWAY_OUTPUT_INVALID`` with the write already durable. Keys are therefore typed only")
    emit("  where every observed shape agreed, and never with ``enum`` - a value computed by the")
    emit("  service (a count, an id, a timestamp) is not a constant.")
    emit("* No ``required`` list: a rejected proposal, a not-found read and a replayed answer")
    emit("  legitimately carry different keys, and ``additionalProperties: true`` is what lets an")
    emit("  unlisted key through. The discriminating key is ``kind`` for every measured id, which is")
    emit("  what a host branches on; the per-id refusal codes are in ``REFUSAL_CODES`` because a")
    emit("  refusal never reaches ``output_schema`` at all - it surfaces as ``isError`` on the")
    emit("  ``tools/call`` envelope.")
    emit("* An object is described one level deep. Descending into ``provenance`` or a row would")
    emit("  promise the shape of a child no test drove.")
    emit("")
    emit("A write-class id also carries the keys of the pending envelope that")
    emit("``HostedWriteApprovalGate`` answers with before a human has decided (§10/§11), taken from")
    emit(":data:`construction_pm.qoder_hosted_approval.PENDING_SCHEMA`. The gateway validates that")
    emit("answer too, so it belongs in the advertised contract; where a pending key and a measured")
    emit("key disagreed on type the key was left undeclared instead of guessed at.")
    emit("")
    emit("An id absent from this catalog has ``output_schema=None`` on its contract: registration")
    emit("refuses a placeholder, the gateway does not enforce what it has not measured, and the")
    emit("registry documentation lists the id under the gap heading with the reason in ``UNMEASURED``.")
    emit('"""')
    emit("")
    emit("from __future__ import annotations")
    emit("")
    emit("from types import MappingProxyType")
    emit("from typing import Mapping")
    emit("")
    emit("#: The vocabulary a measured answer can be typed with. ``ai_gateway._validate_value``")
    emit("#: accepts exactly one ``type`` per node and requires ``items`` on an array, so a")
    emit("#: container that is honest about being a container is as deep as this catalog goes.")
    emit('_STRING: Mapping[str, object] = {"type": "string"}')
    emit('_INTEGER: Mapping[str, object] = {"type": "integer"}')
    emit("_NUMBER: Mapping[str, object] = {\"type\": \"number\"}")
    emit('_BOOLEAN: Mapping[str, object] = {"type": "boolean"}')
    emit('_OBJECT: Mapping[str, object] = {"type": "object", "additionalProperties": True}')
    emit('_ARRAY_OF_STRING: Mapping[str, object] = {"type": "array", "items": {"type": "string"}}')
    emit('_ARRAY_OF_INTEGER: Mapping[str, object] = {"type": "array", "items": {"type": "integer"}}')
    emit('_ARRAY_OF_NUMBER: Mapping[str, object] = {"type": "array", "items": {"type": "number"}}')
    emit('_ARRAY_OF_BOOLEAN: Mapping[str, object] = {"type": "array", "items": {"type": "boolean"}}')
    emit(
        '_ARRAY_OF_OBJECTS: Mapping[str, object] = {\n'
        '    "type": "array",\n'
        '    "items": {"type": "object", "additionalProperties": True},\n'
        "}"
    )
    emit("")
    emit("")
    emit("#: One entry per measured tool id. The comment carries how many distinct answer shapes the")
    emit("#: witness recorded and how many keys it declined to type, which is the difference between")
    emit("#: a narrow contract and a blind one.")
    emit("_MEASURED: dict[str, dict[str, Mapping[str, object]]] = {")
    for name in sorted(catalog):
        entry = catalog[name]
        record = records.get(name) or {}
        shapes = len(record.get("answers") or {})
        dropped = len(shape_of(record)[1]) if record else 0
        emit(f'    "{name}": {{  # {shapes} answer shape(s), {dropped} key(s) left undeclared')
        for key in sorted(entry["properties"]):
            emit(f'        "{key}": {render_node(entry["properties"][key])},')
        emit("    },")
    emit("}")
    emit("")
    emit("")
    emit("OUTPUT_SCHEMAS: Mapping[str, Mapping[str, object]] = MappingProxyType(")
    emit("    {")
    emit("        tool_name: {")
    emit('            "type": "object",')
    emit('            "additionalProperties": True,')
    emit('            "properties": dict(properties),')
    emit("        }")
    emit("        for tool_name, properties in _MEASURED.items()")
    emit("    }")
    emit(")")
    emit("")
    emit("#: Codes the runtime raised in place of an answer, per id, as recorded by the witness.")
    emit("#: ``AIActionRuntimeError`` subclasses are refusals the tool decided on; anything else")
    emit("#: reached the caller as ``AI_ACTION_EXECUTION_OUTCOME_UNCERTAIN`` from the runtime, or as")
    emit("#: an ``isError`` content block over MCP. ``output_schema`` cannot describe these, so they")
    emit("#: are documented here and asserted by the tests named in the registry table.")
    emit("REFUSAL_CODES: Mapping[str, tuple[str, ...]] = MappingProxyType(")
    emit("    {")
    for name in sorted(built["refusals"]):
        codes = built["refusals"][name]
        rendered = ", ".join(json.dumps(code) for code in codes)
        if len(f'        "{name}": ({rendered},)') > 88:
            emit(f'        "{name}": (')
            for code in codes:
                emit(f"            {json.dumps(code)},")
            emit("        ),")
        else:
            emit(f'        "{name}": ({rendered},),')
    emit("    }")
    emit(")")
    emit("")
    emit("#: Ids with no advertised output contract, and why. ``output_schema_for`` answers")
    emit("#: ``None`` for each of them, which registration passes through as ``None`` rather than a")
    emit("#: permissive stand-in; the registry documentation reports them as a gap (§2.B).")
    emit("UNMEASURED: tuple[str, ...] = (")
    for name in built["unmeasured"]:
        record = records.get(name) or {}
        refusals = sorted(record.get("refusals") or {})
        errors = sorted(record.get("errors") or {})
        if not record:
            why = "no witness record: no test in tests/test_ai_action_*.py reached this handler"
        elif refusals or errors:
            why = (
                f"answered only with refusals on every call the suite drove "
                f"({', '.join((refusals + errors)[:3])})"
            )
        else:
            why = "answered, but every observed key was ambiguous or always null"
        emit(f'    "{name}",  # {why}')
    emit(")")
    emit("")
    emit("")
    emit("def output_schema_for(tool_name: str) -> Mapping[str, object] | None:")
    emit('    """The measured answer shape for one id, or ``None`` where nothing measured it."""')
    emit("")
    emit("    return OUTPUT_SCHEMAS.get(tool_name)")
    emit("")
    emit("")
    emit('__all__ = ["OUTPUT_SCHEMAS", "REFUSAL_CODES", "UNMEASURED", "output_schema_for"]')
    emit("")
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--chunk", action="append", required=True, type=Path,
                        help="a CUBI_OUTPUT_WITNESS jsonl file; repeat once per chunk")
    parser.add_argument("--out", type=Path, default=TARGET, help="module to write")
    parser.add_argument("--check", action="store_true",
                        help="report a difference against the module on disk instead of writing it")
    args = parser.parse_args(argv)

    records = load_records(args.chunk)
    surface = booted_surface()
    print(
        f"surface: {len(surface)} ids "
        f"({sum(1 for v in surface.values() if v['side_effect'] in WRITE_CLASSES)} write-class)"
    )
    print(f"witness: {len(records)} ids from {len(args.chunk)} chunk(s)")
    print("witnessed but not advertised:", sorted(set(records) - set(surface)))
    built = build_catalog(records, surface)
    print(
        f"catalog: {len(built['catalog'])} typed, {len(built['unmeasured'])} unmeasured, "
        f"{len(built['refusals'])} with refusal codes"
    )
    for line in built["collisions"]:
        print("  pending collision:", line)
    lines = module_lines(built, records)
    text = "\n".join(lines)
    if args.check:
        current = args.out.read_text(encoding="utf-8") if args.out.exists() else ""
        if current == text:
            print(f"check: {args.out} is what this tool emits ({len(lines)} lines)")
            return 0
        import difflib

        diff = list(difflib.unified_diff(current.splitlines(), text.splitlines(), "disk", "emitted", lineterm="", n=0))
        print(f"check: {args.out} differs from this tool's output in {len(diff)} lines")
        for line in diff[:40]:
            print("  ", line)
        return 1
    args.out.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {args.out} ({len(lines)} lines)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
