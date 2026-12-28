"""§2.B - every advertised output contract is a measurement that the repository can re-read.

Three claims are pinned here, and each one fails if the code or the runtime drifts:

1. What is advertised is a schema the gateway can actually enforce - :func:`_validate_schema` is
   the same function ``CapabilityContract.validate`` runs at registration, so a malformed entry
   cannot reach a host.
2. What is advertised agrees with what the handlers answered. The witness
   (``tests/ai_action_output_witness.py``) recorded every distinct top-level shape each tool
   returned during ``tests/test_ai_action_*.py``; the reduced record is committed as
   ``tests/resources/ai_action_answer_shapes.jsonl`` and replayed here both ways - a value built
   from a recorded shape must pass ``_validate_value``, and a value that denies a *declared* key
   must be refused. A catalog that has drifted from the runtime fails on the first test; a catalog
   that grew too weak to reject anything fails on the second.
3. An id nothing measured advertises nothing. ``output_schema=None`` is the honest state, and the
   gap list in :data:`UNMEASURED` has to name exactly the ids that are ``None``, so a placeholder
   cannot come back disguised as a measurement.
4. §2.C - the catalog is the whole story. Registration resolves a contract's answer shape as
   ``tool.output_schema or output_schema_for(capability_id)``, so a handler that states a shape for
   itself wins and this module stops being what a host receives. ``TestNoHandlerOverridesTheCatalog``
   pins the precedence in both directions, censuses the booted definitions and the source for such a
   declaration, and proves the integrity instrument reports one that disagrees with the measurement.
5. The collection is a join rather than a truncation. One pytest process does not finish the whole
   witnessed set inside a run window on this host, so the witness is collected in chunks and
   ``tools/assistant_output_contract_fixture.py::merge_records`` unions the raw lines before the
   shipped-set filter runs. ``TestTheChunksUnion`` feeds that function batches that overlap on purpose
   and reads the committed corpus back, because a join that dropped an id's later shape would quietly
   narrow the catalog to whatever the first chunk happened to reach.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from types import SimpleNamespace
from typing import Mapping

import pytest

from construction_pm.ai_action_output_schemas import (
    OUTPUT_SCHEMAS,
    REFUSAL_CODES,
    UNMEASURED,
    output_schema_for,
)
from construction_pm.ai_action_runtime import AIActionToolDefinition
from construction_pm.ai_gateway import (
    AIGatewayError,
    CapabilityRegistry,
    _validate_schema,
    _validate_value,
)
from construction_pm.qoder_capability_registration import register_tools_as_capabilities

MEASUREMENTS = Path(__file__).resolve().parents[1] / "resources" / "ai_action_answer_shapes.jsonl"

#: One plausible value per recorded runtime type - enough to walk a whole shape.
_SAMPLE = {
    "string": "measured",
    "integer": 7,
    "number": 7.5,
    "boolean": True,
    "object": {},
    "array": [],
    "null": None,
}
#: A value that is wrong for each type the catalog is allowed to declare.
_WRONG = {
    "string": 7,
    "integer": "seven",
    "number": "seven",
    "boolean": "seven",
    "object": "seven",
    "array": "seven",
}


def _recorded() -> dict[str, dict]:
    """``{id: {"shapes": [{key: runtime type}], "refusals": [code]}}`` from the committed witness."""

    assert MEASUREMENTS.exists(), (
        "the witness record is the evidence behind every advertised schema; regenerate it with "
        "CUBI_OUTPUT_WITNESS=... -p ai_action_output_witness tests/test_ai_action_*.py and reduce "
        "it with tools/assistant_output_contract_fixture.py"
    )
    with MEASUREMENTS.open(encoding="utf-8") as handle:
        return {
            line["tool_name"]: line
            for line in (json.loads(raw) for raw in handle.read().splitlines() if raw.strip())
        }


@pytest.fixture(scope="module")
def recorded() -> dict[str, dict]:
    return _recorded()


def _load_instrument():
    """The census instrument lives in ``tools/`` and is a script, not a package module."""

    import importlib.util

    path = Path(__file__).resolve().parents[2] / "tools" / "assistant_contract_integrity.py"
    spec = importlib.util.spec_from_file_location("assistant_contract_integrity", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def surface() -> dict:
    """Both host surfaces booted once: contracts per surface, plus the tool definitions."""

    return _load_instrument().boot()


@pytest.fixture(scope="module")
def contracts(surface) -> dict[str, object]:
    """The contracts both surfaces really register, so the catalog is checked against a host's view."""

    return {**surface["preview"], **surface["connector"]}


def _sample_value(shape: Mapping[str, str]) -> dict[str, object]:
    return {key: _SAMPLE.get(kind, "measured") for key, kind in shape.items()}


#: Where the §2.C controls claim a handler declares its own answer shape. The census legs prove no
#: real handler does today, so the coordinate the report must quote is supplied to ``analyse`` rather
#: than planted into ``src/`` for the length of a test run.
PLANTED_DECLARATION_SITE = "src/construction_pm/ai_action_activity_tools.py:373"


def _declaration_problems(instrument, schema) -> list[str]:
    """The §2.C verdict lines for one handler-declared shape on ``activity.create``."""

    _rows, problems = instrument.analyse(
        {
            "preview": {},
            "connector": {},
            "tools": {"activity.create": SimpleNamespace(output_schema=schema)},
        },
        {
            "activity.create": {
                "calls": set(),
                "sql": set(),
                "origins": [PLANTED_DECLARATION_SITE.split(":", 1)[0]],
                "own_schema": [PLANTED_DECLARATION_SITE],
            }
        },
    )
    return [line for line in problems if "activity.create" in line and "output schema" in line]


class TestTheCatalogIsEnforceable:
    def test_every_advertised_schema_is_a_schema_the_gateway_accepts(self) -> None:
        broken = []
        for name, schema in sorted(OUTPUT_SCHEMAS.items()):
            try:
                _validate_schema(schema, code="TEST")
            except AIGatewayError as exc:
                broken.append(f"{name}: {exc}")
        assert not broken, "; ".join(broken)

    def test_no_advertised_schema_is_a_permissive_stand_in(self) -> None:
        empty = sorted(
            name for name, schema in OUTPUT_SCHEMAS.items() if not schema.get("properties")
        )
        assert empty == [], f"schemas that promise nothing: {empty}"
        # The old placeholder was exactly ``{"type": "object"}``: valid, permissive, and shipped
        # for all 105 ids. It must not be reachable from the definitions either.
        tool = AIActionToolDefinition(
            tool_name="activity.frobnicate",
            action="read",
            resource_domain="activities",
            requires_human_approval=False,
            validate_payload=lambda payload: dict(payload),
            execute=lambda payload, proposal, key, context: {},
            description="Placeholder carrier, to prove registration refuses it.",
            input_schema={"type": "object", "properties": {}},
            output_schema={"type": "object"},
        )
        with pytest.raises(Exception) as refused:
            register_tools_as_capabilities(CapabilityRegistry(), (tool,))
        assert "OUTPUT" in str(refused.value) or "SCHEMA" in str(refused.value)

    def test_an_array_always_says_what_it_holds(self) -> None:
        # ``_validate_value`` raises GATEWAY_OUTPUT_INVALID on an array with no ``items``, so a
        # declared array without one would fail the first real answer rather than the catalog.
        missing = []
        for name, schema in sorted(OUTPUT_SCHEMAS.items()):
            for key, node in (schema.get("properties") or {}).items():
                if node.get("type") == "array" and not isinstance(node.get("items"), Mapping):
                    missing.append(f"{name}.{key}")
        assert missing == [], missing

    def test_output_schema_for_is_the_same_object_the_catalog_holds(self) -> None:
        for name in sorted(OUTPUT_SCHEMAS):
            assert output_schema_for(name) is OUTPUT_SCHEMAS[name]
        assert output_schema_for("never.a.tool") is None


class TestTheCatalogMatchesWhatTheHandlersAnswered:
    def test_a_value_built_from_every_recorded_shape_passes_the_gateway(self, recorded) -> None:
        refused = []
        for name, entry in sorted(recorded.items()):
            schema = OUTPUT_SCHEMAS.get(name)
            if schema is None:
                continue  # declared unmeasured below
            for index, shape in enumerate(entry["shapes"]):
                try:
                    _validate_value(_sample_value(shape), schema, code="GATEWAY_OUTPUT_INVALID")
                except AIGatewayError as exc:
                    refused.append(f"{name} shape {index}: {exc}")
        assert not refused, "; ".join(refused[:6])

    def test_a_value_denying_a_declared_key_is_refused(self, recorded) -> None:
        """The control half: a catalog that cannot fail is not a contract.

        For each id one declared key is inverted to a value of another runtime type and the same
        validator must reject it. ``additionalProperties: true`` means undeclared keys are allowed
        by design, so the test walks only what the catalog actually promises.
        """

        accepted = []
        for name, entry in sorted(recorded.items()):
            schema = OUTPUT_SCHEMAS.get(name)
            if schema is None:
                continue
            properties = schema["properties"]
            assert properties, name
            for key, node in sorted(properties.items()):
                wrong = _WRONG[node["type"]]
                for shape in entry["shapes"][:1]:
                    value = _sample_value(shape)
                    value[key] = wrong
                    try:
                        _validate_value(value, schema, code="GATEWAY_OUTPUT_INVALID")
                    except AIGatewayError:
                        continue
                    accepted.append(f"{name}.{key}={node['type']}")
        assert accepted == [], f"declared types the gateway would not enforce: {accepted[:8]}"

    def test_every_witnessed_id_is_typed_or_declared_unmeasured(self, recorded) -> None:
        unmeasured = set(UNMEASURED)
        typed = set(OUTPUT_SCHEMAS)
        assert not (typed & unmeasured), sorted(typed & unmeasured)
        silent = sorted(
            name
            for name, entry in recorded.items()
            if entry["shapes"] and name not in typed and name not in unmeasured
        )
        assert silent == [], f"measured ids the catalog neither types nor declares: {silent}"

    def test_the_recorded_refusal_codes_are_named_for_the_ids_the_catalog_types(self, recorded) -> None:
        # A refusal never reaches ``output_schema`` - the host sees ``isError`` on the
        # ``tools/call`` envelope - so the codes are catalogued beside it. An entry here that the
        # witness no longer recorded means the code was renamed or the branch stopped firing, which
        # the registry documentation would then be describing wrongly.
        stale = []
        for name, codes in sorted(REFUSAL_CODES.items()):
            seen = set(recorded.get(name, {}).get("refusals", ()))
            missing = sorted(set(codes) - seen)
            if missing:
                stale.append(f"{name}: {missing}")
        assert not stale, "; ".join(stale)


class TestTheGapIsReportedRatherThanFilled:
    def test_an_unmeasured_id_advertises_no_contract(self, contracts) -> None:
        for name in UNMEASURED:
            assert output_schema_for(name) is None, name
        advertised = sorted(
            name
            for name, contract in contracts.items()
            if name in UNMEASURED and contract.output_schema
        )
        assert advertised == [], f"unmeasured ids shipping a schema: {advertised}"

    def test_every_registered_id_gets_a_schema_or_a_named_gap(self, contracts) -> None:
        covered = set(OUTPUT_SCHEMAS) | set(UNMEASURED)
        missing = sorted(set(contracts) - covered)
        assert missing == [], f"ids neither measured nor declared missing: {missing}"
        extra = sorted(set(OUTPUT_SCHEMAS) - set(contracts))
        assert extra == [], f"catalog entries for ids nothing registers: {extra}"

    def test_a_contract_carries_the_catalog_entry_or_none(self, contracts) -> None:
        mismatched = []
        for name, contract in sorted(contracts.items()):
            expected = OUTPUT_SCHEMAS.get(name)
            if expected is None:
                if contract.output_schema is not None:
                    mismatched.append(f"{name}: advertises an unlisted schema")
                continue
            if contract.output_schema is None:
                mismatched.append(f"{name}: measured but advertised as unknown")
            elif contract.output_schema["properties"].keys() != expected["properties"].keys():
                mismatched.append(f"{name}: schema differs from the catalog")
        assert not mismatched, "; ".join(mismatched)


class TestNoHandlerOverridesTheCatalog:
    """§2.C - nothing may promise an answer shape the catalog does not know about.

    The vector is one line in ``qoder_capability_registration``::

        output_schema = tool.output_schema or output_schema_for(capability_id)

    so a handler-level declaration wins over the measurement, and this module would be describing a
    contract no host can receive. The legs below are deliberately redundant in opposite ways: the
    runtime census proves what the booted surfaces actually carry but cannot see an id only a
    deployment composes (``schedule.calculate`` and its two job reads), while the source census sees
    every module under ``src/`` but only recognises a tool where the id resolves in the same scope.
    """

    def test_no_booted_handler_states_its_own_answer_shape(self, surface) -> None:
        declaring = sorted(name for name, tool in surface["tools"].items() if tool.output_schema)
        assert declaring == [], (
            f"handlers whose declaration wins over the catalog: {declaring}; either retire the "
            f"declaration or fold the shape into the witness and re-derive the catalog"
        )

    def test_the_source_holds_no_tool_construction_with_an_output_schema(self) -> None:
        sites = _load_instrument().read_tool_sites()
        evidence = sorted(
            f"{name} <- {';'.join(site['own_schema'])}"
            for name, site in sites.items()
            if site.get("own_schema")
        )
        assert evidence == [], (
            "a tool built in src/ declares output_schema, which the registry documentation does "
            f"not describe: {evidence}"
        )

    def test_a_handler_declaration_wins_over_the_catalog_and_a_missing_one_does_not(self) -> None:
        # The direction the two census legs depend on. Measured against the real catalog entry for
        # ``activity.create``, so if the precedence is ever inverted the leg that fails is this one,
        # not eighteen tests that quietly assume the catalog.
        declared = {
            "type": "object",
            "additionalProperties": True,
            "properties": {"kind": {"type": "string"}},
        }
        mine = AIActionToolDefinition(
            tool_name="activity.create",
            action="read",
            resource_domain="activities",
            requires_human_approval=False,
            validate_payload=lambda payload: dict(payload),
            execute=lambda payload, proposal, key, context: {"kind": "mine"},
            description="Carrier for the §2.C precedence leg.",
            input_schema={"type": "object", "properties": {}},
            output_schema=declared,
        )
        inherited = AIActionToolDefinition(
            tool_name="issue.list",
            action="read",
            resource_domain="issues",
            requires_human_approval=False,
            validate_payload=lambda payload: dict(payload),
            execute=lambda payload, proposal, key, context: {},
            description="Carrier for the §2.C fall-through leg.",
            input_schema={"type": "object", "properties": {}},
        )
        registry = CapabilityRegistry()
        registered = {
            contract.capability_id: contract
            for contract in register_tools_as_capabilities(registry, (mine, inherited))
        }
        assert registered["activity.create"].output_schema == declared
        assert registered["activity.create"].output_schema != OUTPUT_SCHEMAS["activity.create"]
        assert registered["issue.list"].output_schema == output_schema_for("issue.list")
        assert output_schema_for("issue.list") is not None

    def test_the_instrument_names_a_declaration_that_disagrees_with_the_measurement(self) -> None:
        instrument = _load_instrument()
        conflicting = {
            "type": "object",
            "additionalProperties": True,
            "properties": {"kind": {"type": "string"}, "planted_control": {"type": "string"}},
        }
        (conflict,) = _declaration_problems(instrument, conflicting)
        assert "conflicts with the measured catalog" in conflict, conflict
        assert "only the handler promises ['planted_control']" in conflict, conflict
        assert "src/construction_pm/ai_action_activity_tools.py:373" in conflict, conflict
        # A declaration that merely repeats the measurement is not a conflict, and an id with no
        # declaration must not be mentioned at all.
        assert _declaration_problems(instrument, OUTPUT_SCHEMAS["activity.create"]) == []
        assert _declaration_problems(instrument, None) == []

    def test_a_declaration_that_retypes_a_measured_key_is_also_a_conflict(self) -> None:
        # The quiet half: same keys, different promise. ``kind`` is what a host branches on, and a
        # handler that types it as an integer would have the gateway reject a real answer *after* the
        # canonical service committed, which is a worse failure than no contract at all.
        instrument = _load_instrument()
        measured = dict(OUTPUT_SCHEMAS["activity.create"]["properties"])
        retyped = {
            "type": "object",
            "additionalProperties": True,
            "properties": {**measured, "kind": {"type": "integer"}},
        }
        assert measured["kind"] != retyped["properties"]["kind"]
        (conflict,) = _declaration_problems(instrument, retyped)
        assert "kind: {'type': 'integer'} vs measured" in conflict, conflict
        assert "only the handler promises" not in conflict, conflict


REGISTRY_DOC = (
    Path(__file__).resolve().parents[2]
    / "docs"
    / "integrations"
    / "qoder-plugin"
    / "ASSISTANT_TOOL_REGISTRY.md"
)
_IDENTITY_ROW = re.compile(r"^\|\s*((?:FORM|REPORT)-[0-9XW]+)\s*\|\s*`([a-z0-9_.]+)`\s*\|")
_BEHAVIOUR_ROW = re.compile(r"^\|\s*((?:FORM|REPORT)-[0-9XW]+)\s*\|")
_CELL_KEYS = re.compile(r"^(\d+) keys: (.*?)(?: —|$)", re.DOTALL)
#: Three pending-envelope keys no success answer carries, so a row that lists them is a
#: row whose contract says "either the answer or a refusal to run yet".
_PENDING_MARKERS = ("proposal_id", "intent_digest", "expires_at")


def _doc_section(name: str) -> list[str]:
    lines = REGISTRY_DOC.read_text(encoding="utf-8").splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith(f"## Table {name}"))
    end = next(i for i in range(start + 1, len(lines)) if lines[i].startswith("## "))
    return lines[start:end]


def _identity_map() -> dict[str, str]:
    """Tool ID -> capability id, read off Table A and Table A' rather than retyped here."""

    mapping: dict[str, str] = {}
    for heading in ("A ", "A′"):
        for line in _doc_section(heading):
            hit = _IDENTITY_ROW.match(line)
            if hit:
                mapping.setdefault(hit.group(1), hit.group(2))
    return mapping


def _behaviour_cells() -> dict[str, tuple[int, list[str]]]:
    """Table B's last column, parsed: ``(promised key count, the keys it names)``."""

    rows: dict[str, tuple[int, list[str]]] = {}
    for line in _doc_section("B"):
        hit = _BEHAVIOUR_ROW.match(line)
        if not hit or hit.group(1) in rows:
            continue
        cell = line.rstrip().split("|")[-2].strip()
        parsed = _CELL_KEYS.match(cell)
        if parsed is None:
            raise AssertionError(f"{hit.group(1)}: Table B does not state a key list: {cell[:60]!r}")
        keys = [part.strip().strip("`") for part in parsed.group(2).split(",")]
        rows[hit.group(1)] = (int(parsed.group(1)), keys)
    return rows


class TestTheRegistryDocStatesTheCatalog:
    """Table B is the human-readable half of the contract, so it is pinned to the enforced one.

    The column used to read ``undeclared`` for all 24 rows it had, which was true only while no
    Form Builder id carried a schema. A doc claim that nothing checks ages exactly like the
    placeholder it replaced, so these legs read the shipped module and the shipped table and
    require them to agree, row by row.
    """

    def test_no_row_defers_to_a_gap_anymore(self) -> None:
        text = REGISTRY_DOC.read_text(encoding="utf-8")
        section = "\n".join(_doc_section("B"))
        assert "undeclared" not in section, [
            line.split("|")[1].strip()
            for line in section.splitlines()
            if "undeclared" in line
        ]
        # The gap heading itself stays, because the table is not the only place the doc speaks.
        assert "Named gaps" in text

    def test_the_table_covers_every_form_contract_the_identity_tables_name(self) -> None:
        mapping = _identity_map()
        assert len(mapping) == 26, sorted(mapping)
        assert set(_behaviour_cells()) == set(mapping), (
            "Table B and Table A/A' must list the same contracts"
        )
        assert sorted(set(mapping.values())) == sorted(
            tid for tid in OUTPUT_SCHEMAS if tid.startswith("form_")
        )

    def test_each_row_promises_exactly_the_keys_the_catalog_enforces(self) -> None:
        mapping = _identity_map()
        mismatched: list[str] = []
        for tool_id, (promised, keys) in sorted(_behaviour_cells().items()):
            name = mapping[tool_id]
            measured = list(OUTPUT_SCHEMAS[name]["properties"])  # type: ignore[index]
            if promised != len(measured) or keys != measured:
                mismatched.append(
                    f"{tool_id}/{name}: doc {promised} keys, catalog {len(measured)}; "
                    f"doc-only {sorted(set(keys) - set(measured))}, "
                    f"catalog-only {sorted(set(measured) - set(keys))}"
                )
        assert mismatched == []

    def test_only_the_six_writes_promise_a_pending_answer(self) -> None:
        mapping = _identity_map()
        gated = sorted(
            tool_id
            for tool_id, (promised, keys) in _behaviour_cells().items()
            if all(marker in keys for marker in _PENDING_MARKERS)
        )
        assert len(gated) == 6, gated
        assert sorted(mapping[tool_id] for tool_id in gated) == [
            "form_clone",
            "form_create",
            "form_publish",
            "form_submission_write",
            "form_update",
            "form_workflow",
        ]
        for tool_id in gated:
            cell = next(
                line
                for line in _doc_section("B")
                if line.startswith(f"| {tool_id} ")
            )
            assert "pending envelope" in cell, cell
        for tool_id, (_promised, keys) in sorted(_behaviour_cells().items()):
            if tool_id not in gated:
                assert not any(marker in keys for marker in _PENDING_MARKERS), tool_id


def _load_reducer():
    """The witness reducer lives in ``tools/`` beside the census instrument, for the same reason."""

    import importlib.util

    path = Path(__file__).resolve().parents[2] / "tools" / "assistant_output_contract_fixture.py"
    spec = importlib.util.spec_from_file_location("assistant_output_contract_fixture", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _raw(signature: str, count: int, *keys: str) -> tuple[str, dict]:
    """One witness line's answer entry: the plugin keys ``answers`` by a JSON signature string."""

    return json.dumps({key: "string" for key in keys} or {"_": signature}), {
        "count": count,
        "keys": list(keys),
    }


class TestTheChunksUnion:
    """The split collection must not cost an id a shape, a refusal code, or a count.

    ``tools/assistant_output_contract_fixture.py`` joins the chunk files before it filters to the
    shipped set, so this is the one place where an id measured twice can be lost. The synthetic
    batches below overlap deliberately - same id, one shared signature, one each - and the last leg
    reads the committed corpus back to prove the shipped record still carries the shape of the join.
    """

    def test_an_id_seen_in_two_chunks_stays_one_row_holding_every_signature(self) -> None:
        reducer = _load_reducer()
        first = [
            {
                "tool_name": "shared.tool",
                "answers": dict([_raw("a", 2, "alpha"), _raw("overlap", 3, "both")]),
                "refusals": {"CODE_ONE": 1},
                "errors": {},
            },
            {"tool_name": "only.in.first", "answers": dict([_raw("f", 1, "first")])},
        ]
        second = [
            {
                "tool_name": "shared.tool",
                "answers": dict([_raw("overlap", 4, "both"), _raw("b", 1, "beta")]),
                "refusals": {"CODE_ONE": 2, "CODE_TWO": 5},
                "errors": {"TypeError": 1},
            },
            {"tool_name": "only.in.second", "answers": dict([_raw("s", 1, "second")])},
        ]

        merged = reducer.merge_records([first, second])

        assert [row["tool_name"] for row in merged] == [
            "only.in.first",
            "only.in.second",
            "shared.tool",
        ], "the join is neither sorted nor one row per id"
        shared = next(row for row in merged if row["tool_name"] == "shared.tool")
        assert len(shared["answers"]) == 3, sorted(shared["answers"])
        assert shared["answers"][json.dumps({"both": "string"})] == {
            "count": 7,
            "keys": ["both"],
        }, "a signature reached in two chunks must sum its observations, not replace them"
        assert shared["refusals"] == {"CODE_ONE": 3, "CODE_TWO": 5}, shared["refusals"]
        assert shared["errors"] == {"TypeError": 1}, shared["errors"]
        for name in ("only.in.first", "only.in.second"):
            row = next(row for row in merged if row["tool_name"] == name)
            assert len(row["answers"]) == 1, row
            assert row["refusals"] == {} and row["errors"] == {}, row

    def test_the_reducer_types_the_union_the_join_produced(self) -> None:
        """Join then reduce: an id keeps the shapes of both chunks at the top level.

        ``reduce_witness`` maps two deep signatures onto one top-level shape, so the leg feeds a
        second signature whose nested description differs but whose head types match. That is the
        documented collapse, and the point is that nothing from the other chunk disappears with it.
        """

        reducer = _load_reducer()
        deep_first = json.dumps({"items": {"array": ['{"object": {"a": "string"}}']}, "status": "string"})
        deep_second = json.dumps({"items": {"array": ['{"object": {"b": "integer"}}']}, "total": "integer"})
        merged = reducer.merge_records(
            [
                [{"tool_name": "form_x", "answers": {deep_first: {"count": 1, "keys": ["items", "status"]}}}],
                [{"tool_name": "form_x", "answers": {deep_second: {"count": 2, "keys": ["items", "total"]}}}],
            ]
        )
        rows, skipped = reducer.reduce_witness(merged, {"form_x"})

        assert skipped == []
        assert len(rows) == 1, rows
        assert rows[0]["shapes"] == [
            {"items": "array", "status": "string"},
            {"items": "array", "total": "integer"},
        ], rows[0]["shapes"]

    def test_the_committed_corpus_is_the_shape_a_join_leaves_behind(self) -> None:
        """Read the shipped evidence: no id twice, no id unordered, no duplicate top-level shape.

        These are the properties the four-chunk collection had to preserve. A corpus that carried an
        id twice would make :func:`_recorded` silently drop a row, and a row holding the same shape
        twice would make the replay legs below count one contract twice - neither is detectable from
        the catalog alone.
        """

        with MEASUREMENTS.open(encoding="utf-8") as handle:
            rows = [json.loads(raw) for raw in handle.read().splitlines() if raw.strip()]

        names = [row["tool_name"] for row in rows]
        assert len(names) == len(set(names)), [n for n in names if names.count(n) > 1]
        assert names == sorted(names), "the reducer sorts the join; a hand-edited corpus does not"
        for row in rows:
            encoded = [json.dumps(shape, sort_keys=True) for shape in row["shapes"]]
            assert len(encoded) == len(set(encoded)), row["tool_name"]
            for bucket in ("refusals", "errors"):
                codes = row[bucket]
                assert codes == sorted(codes) and len(codes) == len(set(codes)), (
                    row["tool_name"],
                    bucket,
                    codes,
                )
