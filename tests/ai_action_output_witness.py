"""Opt-in pytest plugin that records what the AI action handlers really answer with.

Static reading says which keys a handler *can* build. This says which keys a handler *did* build,
under the payloads the suite actually drives, and it is the evidence the advertised
``output_schema`` is checked against (``construction_pm.ai_action_output_schemas``). Both channels
are recorded: the returned mapping's shape, and the refusal code raised instead of an answer.

Enable it by name so no ordinary run is affected, and point it at a file::

    CUBI_OUTPUT_WITNESS=D:/Temp/witness.jsonl py -3 -X utf8 -m pytest \\
        -p tests.ai_action_output_witness tests/test_ai_action_*.py -q -p no:cacheprovider

The output is one JSON object per tool id: ``answers`` are the distinct top-level shapes seen,
each key carrying its runtime type (and, for a mapping or a sequence, the shape of what is inside
it, to a bounded depth), and ``refusals`` are the ``AIActionRuntimeError`` codes raised in place of
an answer -- by the executor or by that tool's own ``validate_payload``, since a payload refused
before the handler runs is still a refusal the host sees. A replay of an identical shape is
counted, not appended, so the artifact stays small enough to read.
"""

from __future__ import annotations

import functools
import json
import os
import re
from collections import defaultdict
from pathlib import Path
from typing import Mapping

MAX_DEPTH = 3
MAX_KEYS = 48
MAX_ITEMS = 6
_CODE = re.compile(r"^[A-Z][A-Z0-9_]{2,}$")
_records: dict[str, dict] = defaultdict(lambda: {"answers": {}, "refusals": {}, "errors": {}})
_installed = False


def _desc(value: object, depth: int = 0) -> object:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, str):
        return "string"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, Mapping):
        if depth >= MAX_DEPTH:
            return "object"
        return {
            "object": {
                str(k): _desc(v, depth + 1) for k, v in list(value.items())[:MAX_KEYS]
            }
        }
    if isinstance(value, (list, tuple, set, frozenset)):
        subs = [_desc(v, depth + 1) for v in list(value)[:MAX_ITEMS]]
        if depth >= MAX_DEPTH:
            return "array"
        return {"array": sorted({json.dumps(s, sort_keys=True) for s in subs})}
    return {"opaque": type(value).__name__}


def _signature(answer: Mapping[str, object]) -> str:
    return json.dumps({str(k): _desc(v) for k, v in answer.items()}, sort_keys=True)


def _code_of(exc: BaseException) -> str:
    text = str(exc).strip()
    head = text.split(":", 1)[0].strip()
    if _CODE.match(head):
        return head  # ``FORM_TOOL_PAYLOAD_UNDECLARED:a,b`` is one contract code
    return f"{type(exc).__name__}:{text[:80]}"


def _record(tool_name: str, answer: object) -> None:
    slot = _records[tool_name]
    if isinstance(answer, Mapping):
        sig = _signature(answer)
        entry = slot["answers"].setdefault(
            sig, {"count": 0, "keys": sorted(str(k) for k in answer)}
        )
        entry["count"] += 1
    else:
        slot["answers"].setdefault(
            json.dumps({"opaque": type(answer).__name__}, sort_keys=True),
            {"count": 0, "keys": []},
        )["count"] += 1


def _record_refusal(tool_name: str, exc: BaseException) -> None:
    from construction_pm.ai_action_runtime import AIActionRuntimeError

    bucket = "refusals" if isinstance(exc, AIActionRuntimeError) else "errors"
    code = _code_of(exc)
    slot = _records[tool_name][bucket]
    slot[code] = slot.get(code, 0) + 1


def _watch_mapping_spec(spec: object) -> object:
    """Four calendar / data-date tools are plain dicts, not ``AIActionToolDefinition``.

    ``ai_action_calendar_working_days_tools.py`` and ``ai_action_data_date_tools.py`` return a
    literal mapping whose ``execute`` is a closure, so the class patch above never sees them and
    their ids would be reported as unmeasured for a reason that has nothing to do with the tool.
    """

    if not isinstance(spec, Mapping) or not callable(spec.get("execute")):
        return spec
    name = spec.get("tool_name")
    if not isinstance(name, str):
        return spec
    inner = spec["execute"]
    if getattr(inner, "_cubi_output_witness", False):
        return spec  # a factory can be reached through an import as well as its own module

    def watched(*args, **kwargs):  # noqa: ANN002, ANN003, ANN202
        try:
            answer = inner(*args, **kwargs)
        except BaseException as exc:
            _record_refusal(name, exc)
            raise
        _record(name, answer)
        return answer

    # ``functools.wraps`` is not cosmetic here. ``ai_action_tool_registry`` decides how to bridge a
    # legacy dict spec by reading ``inspect.signature(execute).parameters``, and ``inspect`` follows
    # ``__wrapped__``; without it the watcher's ``*args`` erases the keyword-only ``scope``/
    # ``auth_context``/``payload`` parameters and the tool is misclassified onto the other calling
    # convention, which is a witness artefact rather than a property of the tool.
    functools.wraps(inner)(watched)
    watched._cubi_output_witness = True
    # The specs are module-level constants, and a test may compare a built tool to the constant by
    # identity (``registry.S is S``). Replacing the key in place keeps that true; only an immutable
    # mapping forces a copy, in which case no identity check across the copy can exist anyway.
    try:
        spec["execute"] = watched
    except TypeError:
        spec = dict(spec)
        spec["execute"] = watched
    return spec


def _watch_factories() -> None:
    from construction_pm import (
        ai_action_calendar_working_days_tools,
        ai_action_data_date_tools,
        ai_action_tool_registry,
    )

    for module in (
        ai_action_calendar_working_days_tools,
        ai_action_data_date_tools,
        ai_action_tool_registry,
    ):
        for attribute in dir(module):
            if not attribute.startswith("build_"):
                continue
            factory = getattr(module, attribute)
            if not callable(factory):
                continue

            def watched_factory(*args, inner=factory, **kwargs):  # noqa: ANN002, ANN202, ANN003
                made = inner(*args, **kwargs)
                if isinstance(made, Mapping) or callable(getattr(made, "get", None)):
                    return _watch_mapping_spec(made)
                if isinstance(made, (list, tuple)):
                    return type(made)(
                        _watch_mapping_spec(item) if isinstance(item, Mapping) else item
                        for item in made
                    )
                return made

            setattr(module, attribute, watched_factory)


def pytest_configure(config) -> None:  # noqa: D103
    global _installed
    destination = os.environ.get("CUBI_OUTPUT_WITNESS")
    if not destination or _installed:
        return
    from construction_pm.ai_action_runtime import AIActionToolDefinition

    _installed = True
    original_init = AIActionToolDefinition.__init__

    def watched_init(self, *args, **kwargs):  # noqa: ANN002, ANN003, ANN202
        original_init(self, *args, **kwargs)
        inner = self.execute
        validator = self.validate_payload

        def watched(payload, proposal, idempotency_key, context):  # noqa: ANN001, ANN202
            try:
                answer = inner(payload, proposal, idempotency_key, context)
            except BaseException as exc:
                _record_refusal(self.tool_name, exc)
                raise
            _record(self.tool_name, answer)
            return answer

        # ``validate_payload`` is a second refusal channel, and for the Form Builder family the only
        # one its tests reach: the runtime never checks a payload against ``input_schema``, so a
        # missing or undeclared argument is raised there and never arrives at ``execute``. Recording
        # only the executor would report such an id as answering with no refusal at all, which is a
        # witness gap rather than a property of the tool.
        def watched_validate(payload):  # noqa: ANN001, ANN202
            try:
                return validator(payload)
            except BaseException as exc:
                _record_refusal(self.tool_name, exc)
                raise

        object.__setattr__(self, "execute", watched)
        object.__setattr__(self, "validate_payload", watched_validate)

    AIActionToolDefinition.__init__ = watched_init
    _watch_factories()


def pytest_unconfigure(config) -> None:  # noqa: D103
    destination = os.environ.get("CUBI_OUTPUT_WITNESS")
    if not destination or not _records:
        return
    path = Path(destination)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for tool_name in sorted(_records):
            handle.write(
                json.dumps({"tool_name": tool_name, **_records[tool_name]}, sort_keys=True) + "\n"
            )
    print(f"\nwitness: {len(_records)} tool ids -> {path}")
