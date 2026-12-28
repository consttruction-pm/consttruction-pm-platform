"""The instrument behind the §10/§11 contract-integrity claims.

Three claims a host can act on are published for every assistant capability: that it is
idempotent, that its output has a known shape, and that it does not change data. All three
were asserted from one place (:func:`_tool_to_contract`) without being derived from the tool,
so this file decides them from measurement instead:

* **idempotency** — the handler chain behind each id is read from the AST and placed in a tier:
  it reaches ``AIActionExecutionIdempotencyStore``, or it threads ``idempotency_key`` into a
  durable call, or it does neither. The tier is paired with what the transport can carry, which
  is measured too: the connector mints a fresh key per ``tools/call``, so no replay branch can
  fire for a repeated request however careful the handler is.
* **output shape** — an id whose advertised ``output_schema`` is the placeholder object is a
  failure, not a count. The Gateway validates every executor result against that schema
  (``ai_gateway.py``: ``GATEWAY_OUTPUT_INVALID``), so a permissive schema is an unenforced one.
* **read/write** — an id classified ``side_effect="none"`` is compared against the mutation
  vocabulary of the ids classified as writes: the same durable call appearing on both sides is
  the signal, rather than a verb matching in the tool's name.

Run from the repository root:

    PYTHONPATH=src py -3 tools/assistant_contract_integrity.py            # boot + all legs
    PYTHONPATH=src py -3 tools/assistant_contract_integrity.py --csv f.csv  # traceability artifact
    PYTHONPATH=src py -3 tools/assistant_contract_integrity.py --quiet     # only the verdict lines

Booting composes the connector and a preview runtime, so the run writes throwaway SQLite files
under a temp directory and needs ``CUBI_AI_ACTIONS_ENABLED=1`` for the preview leg (set here).
Nothing here touches a deployed project: every composition is over a fresh temporary database.
"""

from __future__ import annotations

import argparse
import ast
import collections
import csv
import os
import re
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SRC = REPO / "src" / "construction_pm"
MCP_SERVER = SRC / "mcp_server.py"
REGISTRATION = SRC / "qoder_capability_registration.py"

#: What ``_tool_to_contract`` used to advertise for every id in the catalog.
PLACEHOLDER_OUTPUT = {"type": "object", "additionalProperties": True}

SQL_WRITE = re.compile(r"\b(insert|update|delete|merge|upsert)\b", re.I)
#: Call verbs that only mean something to a durable register when the receiver is a service.
DURABLE_VERB = re.compile(
    r"^(create|record|append|save|persist|upsert|submit|publish|adopt|assign|capture|register|"
    r"log|write|insert|delete|update|set|add|replace|prune|reserve|allocate|claim|begin|complete)"
    r"_[a-z]",
)
GENERIC_RECEIVERS = ("self", "cls")
#: A call is durable when a store-shaped receiver meets a mutation verb. Both halves matter:
#: ``observed_facts.append(...)`` is a list, ``dependencies.session_store.append(record)`` is a
#: row, and the verb alone cannot tell them apart.
STORE_RECEIVER = re.compile(
    r"(store|repository|repo|register|journal|sink|connection|txn|transaction|api)", re.I
)
DURABLE_METHOD = re.compile(
    r"^(append|save|create|upsert|insert|record|persist|commit|write|delete|update|publish|adopt|"
    r"assign|capture|log|submit|begin|claim|reserve|initialize|ensure_schema|add|remove|set)"
)
READ_METHOD = re.compile(
    r"^(get|list|read|find|count|exists|snapshot|history|search|load|open|describe|peek|fetch|"
    r"resolve|validate|check|render|project|summar|compute|analyse|analyze|select|has|is|to_)"
)


# ---------------------------------------------------------------------------
# AST reading of the composed tools
# ---------------------------------------------------------------------------


def _scopes(tree: ast.AST) -> dict[str, ast.AST]:
    """Named function/class/assignment scopes, module level and nested.

    Nested functions are registered under their qualified name as well as their bare one:
    every builder in this package declares an inner ``execute``, so a chain that resolved
    through the bare name would walk an unrelated tool's handler.
    """
    out: dict[str, ast.AST] = {}

    def walk(node: ast.AST, prefix: str) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                qualified = f"{prefix}{child.name}"
                out.setdefault(qualified, child)
                out.setdefault(child.name, child)
                walk(child, qualified + ".")
            elif isinstance(child, ast.Assign):
                for tgt in child.targets:
                    if isinstance(tgt, ast.Name):
                        out.setdefault(tgt.id, child)
                walk(child, prefix)
            else:
                walk(child, prefix)

    walk(tree, "")
    return out


def _dotted(node: ast.AST) -> tuple[set[str], set[str]]:
    """(call targets as written, SQL-bearing call arguments) reachable in one scope.

    A write statement only counts where it can run: handed to something named ``execute`` or
    ``executescript``. The first pass here collected every string literal, and a read tool's own
    docstring was enough to indict it -- ``build_issue_read_tool`` opens with "the revision an
    update or a comment must later quote", which reads as an ``UPDATE``.
    """
    calls: set[str] = set()
    sql: set[str] = set()
    for c in ast.walk(node):
        if isinstance(c, ast.Call):
            if isinstance(c.func, (ast.Attribute, ast.Name)):
                written = ast.unparse(c.func)
                calls.add(written)
                if written.rpartition(".")[2] in ("execute", "executescript"):
                    for arg in list(c.args) + [k.value for k in c.keywords]:
                        for literal in ast.walk(arg):
                            if isinstance(literal, ast.Constant) and isinstance(literal.value, str):
                                m = SQL_WRITE.search(literal.value)
                                if m:
                                    sql.add(f"SQL:{m.group(1).upper()}")
        elif isinstance(c, (ast.Assign, ast.AnnAssign)):
            for tgt in ast.walk(c):
                if isinstance(tgt, ast.Name):
                    calls.add(f"assign:{tgt.id}")
    return calls, sql


def _closure(
    scopes: dict[str, ast.AST], starts: list[str], depth: int = 4
) -> tuple[set[str], set[str]]:
    """Calls and SQL literals reachable from ``starts`` through scopes of the same module."""
    seen: set[str] = set()
    calls: set[str] = set()
    sql: set[str] = set()
    frontier = [s for s in starts if s in scopes]
    for _ in range(depth):
        nxt: list[str] = []
        for name in frontier:
            if name in seen or name not in scopes:
                continue
            seen.add(name)
            local_calls, local_sql = _dotted(scopes[name])
            calls |= local_calls
            sql |= local_sql
            # a bare-name call is the only hop that stays inside this module
            nxt += [
                c for c in local_calls
                if "." not in c and not c.startswith("assign:") and c in scopes and c not in seen
            ]
        frontier = nxt
        if not frontier:
            break
    return calls, sql


def _literal(node: ast.AST, constants: dict[str, str]) -> str:
    """The string a ``tool_name`` argument denotes, following a module-level constant."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Name):
        return constants.get(node.id, "")
    return ""


#: The constructors that build a host-reachable tool, so :func:`read_tool_sites` can tell a handler
#: declaring its own answer shape from the registration layer applying the measured catalog to it.
TOOL_BUILDERS = frozenset({"AIActionToolDefinition", "_ToolSpec", "_tool", "_spec"})


def _call_name(node: ast.Call) -> str:
    """The bare function name of a call, ignoring the module prefix."""

    return getattr(node.func, "attr", None) or getattr(node.func, "id", "") or ""


def read_tool_sites() -> dict[str, dict[str, object]]:
    """id -> the scopes that build it, plus the chain its executor reaches.

    Three shapes name a tool in this repository, and all three are a host-reachable call path:
    a literal keyword on ``AIActionToolDefinition`` inside a builder function; a module-level
    spec object (``form_create = _ToolSpec(tool_name="form_create", run=_run_form_create)``,
    which the shared ``_build`` later turns into a definition); and the legacy bridge, which
    returns a plain ``{"tool_name": ..., "execute": ...}`` mapping. Every site for an id is
    kept, because a mutation living at any of them is one the host can trigger.
    """
    sites: dict[str, dict[str, object]] = {}
    for path in sorted(SRC.rglob("*.py")):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except SyntaxError:
            continue
        scopes = _scopes(tree)
        constants: dict[str, str] = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant):
                for tgt in node.targets:
                    if isinstance(tgt, ast.Name) and isinstance(node.value.value, str):
                        constants[tgt.id] = node.value.value
        by_owner: dict[str, tuple[str, list[str]]] = {}
        own_schema: dict[str, list[str]] = {}
        for owner, node in scopes.items():
            declared: list[str] = []
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Assign)):
                continue
            if "." in owner:
                continue  # the qualified twin of a builder; the outer walk already covers it
            tid = ""
            starts = [owner]

            def resolve(target: ast.AST) -> None:
                if isinstance(target, ast.Name):
                    qualified = f"{owner}.{target.id}"
                    starts.append(qualified if qualified in scopes else target.id)

            for child in ast.walk(node):
                if isinstance(child, ast.keyword) and child.arg == "tool_name":
                    tid = tid or _literal(child.value, constants)
                if isinstance(child, ast.Call) and _call_name(child) in TOOL_BUILDERS:
                    # §2.C: a handler that states its own answer shape wins over the measured catalog
                    # at ``qoder_capability_registration.py`` (``tool.output_schema or
                    # output_schema_for(...)``), so every such site is a candidate conflict. Only a
                    # construction of a tool counts: the ``output_schema`` keyword in
                    # ``qoder_capability_registration`` is the catalog being applied, not a handler
                    # arguing with it.
                    for keyword in child.keywords:
                        if keyword.arg == "output_schema":
                            declared.append(f"{path.relative_to(REPO).as_posix()}:{keyword.lineno}")
                if isinstance(child, ast.keyword) and child.arg in ("execute", "run", "handler"):
                    resolve(child.value)
                if isinstance(child, ast.Dict):
                    for k, v in zip(child.keys, child.values):
                        if (
                            isinstance(k, ast.Constant)
                            and k.value == "output_schema"
                            and v is not None
                        ):
                            declared.append(f"{path.relative_to(REPO).as_posix()}:{k.lineno}")
                        if (
                            isinstance(k, ast.Constant)
                            and k.value in ("tool_name", "name")
                            and v is not None
                        ):
                            tid = tid or _literal(v, constants)
                        if (
                            isinstance(k, ast.Constant)
                            and k.value in ("execute", "run", "handler")
                            and v is not None
                        ):
                            resolve(v)
            if tid:
                by_owner[tid] = (tid, by_owner.get(tid, ("", []))[1] + starts)
                if declared:
                    own_schema.setdefault(tid, []).extend(declared)
        for tid, (_, starts) in by_owner.items():
            calls, sql = _closure(scopes, starts)
            entry = sites.setdefault(tid, {"calls": set(), "sql": set(), "origins": []})
            entry["calls"] |= calls
            entry["sql"] |= sql
            entry["own_schema"] = sorted(
                set(entry.get("own_schema", ())) | set(own_schema.get(tid, ()))  # type: ignore[arg-type]
            )
            entry["origins"].append(path.relative_to(REPO).as_posix())
    return sites


def store_guarded(site: dict[str, object]) -> bool:
    """True when the chain hands work to the AI-action execution register."""
    calls = site["calls"]
    text = " ".join(sorted(calls))
    if "_idempotent_write" in calls:
        return True
    return "IdempotencyStore.execute" in text or "idempotency_store.execute" in text


def key_threaded(site: dict[str, object]) -> bool:
    """True when the proposal key is passed onward into a call, not merely accepted."""
    for call in site["calls"]:
        if "." not in call:
            continue
        receiver, _, verb = call.rpartition(".")
        if receiver in GENERIC_RECEIVERS:
            continue
        if DURABLE_VERB.match(verb or ""):
            return True
    return False


def durable_calls(site: dict[str, object]) -> set[str]:
    """The durable-service signals in a chain, used as the read/write fingerprint."""
    out: set[str] = set()
    for call in site["calls"]:
        if "." not in call or call.startswith("assign:"):
            continue
        verb = call.rpartition(".")[2]
        if DURABLE_VERB.match(verb):
            out.add(verb)
    out |= set(site["sql"])  # type: ignore[arg-type]
    return out


def mutating_calls(site: dict[str, object]) -> list[str]:
    """Calls in a chain that can only be a durable write: store-shaped receiver, mutation verb.

    This is the read/write leg. The alternative -- intersecting a read's calls with the calls the
    write tools make -- reports nothing when a read appends to a journal no write tool touches,
    which is exactly the shape the coaching session store turned out to have.
    """
    hits: set[str] = set()
    for call in site["calls"]:
        if "." not in call or call.startswith("assign:"):
            continue
        receiver, _, verb = call.rpartition(".")
        if verb.startswith("assign:"):
            continue
        if READ_METHOD.match(verb) or not DURABLE_METHOD.match(verb):
            continue
        if not STORE_RECEIVER.search(receiver):
            continue
        hits.add(f"{receiver.rpartition('.')[-1]}.{verb}")
    return sorted(hits)


# ---------------------------------------------------------------------------
# Cross-module write hops
# ---------------------------------------------------------------------------

#: A tool handler that names no store still writes when the service it calls does.
#: ``compliance.run_checks`` is that shape: its handler says ``checker.run(...)`` and the durable
#: insert lives in :mod:`construction_pm.project_checker_api`. The map is keyed on the call as
#: written in the tool module and carries the coordinate of the write, which is re-read on every
#: run -- so an entry that stops being true fails the instrument instead of quietly ageing.
CROSS_MODULE_WRITES = {
    "checker.run": {
        "file": "project_checker_api.py",
        "method": "run",
        "write": "self.store.insert",
    },
}


def cross_module_write_calls(site: dict[str, object]) -> list[str]:
    """Read-side calls that land on a durable write one service layer down."""
    hits: list[str] = []
    for call in site["calls"]:
        spec = CROSS_MODULE_WRITES.get(call)
        if spec is None or not _hop_still_writes(call, spec):
            continue
        hits.append(f"{call} -> {spec['file']}::{spec['write']}")
    return sorted(hits)


def _hop_still_writes(call: str, spec: dict[str, str]) -> bool:
    """Does the cited service method still contain the write the map claims?"""
    for path in SRC.rglob(spec["file"]):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except (OSError, SyntaxError):
            continue
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            if node.name != spec["method"]:
                continue
            body = ast.unparse(node)
            if spec["write"] in body:
                return True
    return False


# ---------------------------------------------------------------------------
# Transport facts the idempotency claim depends on
# ---------------------------------------------------------------------------


def transport_mints_a_fresh_key() -> tuple[bool, str]:
    """Does the connector reuse a host key across repeated tools/call? Measured, not assumed.

    The whole write-side idempotency argument rests on this: :meth:`Gateway.invoke` replays only
    when ``invocation_journal.begin_invocation`` recognises a key it has seen. A per-call uuid
    guarantees it never does.
    """
    tree = ast.parse(MCP_SERVER.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if not isinstance(node, ast.JoinedStr):
            continue
        rendered = ast.unparse(node)
        if "mcp-" in rendered and "uuid" in rendered:
            return True, f"{MCP_SERVER.relative_to(REPO).as_posix()}:{node.lineno} {rendered}"
    return False, "no per-call key minting found in mcp_server.py"


def registration_claims_idempotency_unconditionally() -> tuple[bool, str]:
    """Is the flag still a literal at the one place every contract is built?"""
    tree = ast.parse(REGISTRATION.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        for kw in node.keywords:
            if kw.arg == "idempotent" and isinstance(kw.value, ast.Constant):
                return True, (
                    f"{REGISTRATION.relative_to(REPO).as_posix()}:{node.lineno} "
                    f"idempotent={kw.value.value!r} (literal)"
                )
    return False, ""


# ---------------------------------------------------------------------------
# Booting the real surfaces
# ---------------------------------------------------------------------------


def boot() -> dict:
    """Contracts by id from each surface, plus the tool definitions behind them."""
    from construction_pm import mcp_server_cli

    tmp = Path(tempfile.mkdtemp(prefix="cubi-contract-"))
    os.environ["CUBI_MCP_DB"] = str(tmp / "connector.db")
    bundle = mcp_server_cli._compose(mcp_server_cli._compose_identity())
    connector = {c.capability_id: c for c in bundle["gateway"].registry.snapshot()}

    from construction_pm.ai_gateway import CapabilityRegistry
    from construction_pm.preview.runtime import open_preview_runtime
    from construction_pm.qoder_capability_registration import register_tools_as_capabilities

    os.environ["CUBI_AI_ACTIONS_ENABLED"] = "1"
    runtime = open_preview_runtime(str(tmp / "preview.sqlite3"), reset=True)
    try:
        tools = tuple(runtime.ai_action_tools)
    finally:
        runtime.close()
    preview = {
        c.capability_id: c
        for c in register_tools_as_capabilities(CapabilityRegistry(), tools)
    }
    return {"preview": preview, "connector": connector, "tools": {t.tool_name: t for t in tools}}


# ---------------------------------------------------------------------------
# Legs
# ---------------------------------------------------------------------------


def analyse(booted: dict, sites: dict[str, dict[str, object]] | None = None) -> tuple[list[dict], list[str]]:
    """Per-id rows for the artifact, plus the violations the exit code reports.

    ``sites`` is the AST census; a caller that wants to reason about a handler declaration that is
    not in the tree yet (the shape a review is about to merge, or a test's planted control) passes its
    own so the file/line evidence in the report stays the report's, not the scan's.
    """
    sites = read_tool_sites() if sites is None else sites
    preview, connector, tools = booted["preview"], booted["connector"], booted["tools"]
    every = {**preview, **connector}
    fresh_key, fresh_key_at = transport_mints_a_fresh_key()
    unconditional, unconditional_at = registration_claims_idempotency_unconditionally()

    write_fingerprint: set[str] = set()
    for tid, contract in every.items():
        if contract.side_effect != "none":
            write_fingerprint |= durable_calls(sites.get(tid, {"calls": set(), "sql": set()}))

    rows: list[dict] = []
    problems: list[str] = []
    cited: dict[str, list[str]] = {}
    for tid in sorted(every):
        contract = every[tid]
        site = sites.get(tid, {"calls": set(), "sql": set(), "origins": []})
        guard = "store" if store_guarded(site) else ("threaded" if key_threaded(site) else "none")
        is_write = contract.side_effect != "none"
        fingerprint = durable_calls(site)
        shared = sorted(fingerprint & write_fingerprint) if not is_write else []
        appends = mutating_calls(site) if not is_write else []
        hops = cross_module_write_calls(site)
        durable = appends + (hops if not is_write else [])
        for verb in CROSS_MODULE_WRITES:
            if verb in site["calls"]:
                cited.setdefault(verb, []).append(f"{tid}:{'write' if is_write else 'read'}")
        # What the flag means for a host is what the transport can carry, not what the handler
        # hopes for. A write is only replay-safe if a durable guard exists AND a repeated call
        # can arrive with the key that guard recognises; the connector gives it a new one, so
        # nothing a host may retry on is idempotent there. A read is only idempotent if it is
        # genuinely a read, which the durable-call scan is what decides.
        if is_write:
            supported = guard == "store" and not fresh_key
        else:
            supported = not durable
        placeholder = contract.output_schema == PLACEHOLDER_OUTPUT or contract.output_schema == {
            "type": "object"
        }
        advertised = contract.output_schema is not None
        if advertised and not (dict(contract.output_schema).get("properties") or {}):
            problems.append(f"{tid}: advertises an output contract with no keys")
        empty_input = not contract.input_schema or not contract.input_schema.get("properties")
        rows.append(
            {
                "id": tid,
                "side_effect": contract.side_effect,
                "approval": contract.approval_mode,
                "permission": contract.permission,
                "advertised_idempotent": contract.idempotent,
                "supported_idempotent": supported,
                "handler_guard": guard,
                "transport_evidence": fresh_key_at if is_write else "",
                "origins": ";".join(str(o) for o in site["origins"][:3]),
                "placeholder_output_schema": placeholder,
                "output_contract": "advertised" if advertised else "gap",
                "output_keys": (
                    len(dict(contract.output_schema).get("properties") or {}) if advertised else 0
                ),
                # §2.C: where in the source a handler states an answer shape for itself. Non-empty
                # means the measured catalog is not what the host sees for this id, because
                # ``qoder_capability_registration`` prefers ``tool.output_schema`` when set.
                "handler_output_schema": ";".join(site.get("own_schema") or ()),  # type: ignore[arg-type]
                "empty_input_schema": empty_input,
                "surfaces": "+".join(
                    n for n, bag in (("preview", preview), ("connector", connector)) if tid in bag
                ),
                "shared_durable_calls": ",".join(shared),
                "durable_calls_in_read": ",".join(appends),
                "curated_hops": ",".join(hops),
            }
        )
        if unconditional and contract.idempotent:
            problems.append(
                f"{tid}: idempotent advertised from a literal ({unconditional_at})"
            )
        if placeholder:
            problems.append(f"{tid}: output_schema is the placeholder object")
        if durable:
            problems.append(f"{tid}: classified as a read yet writes through {durable[:3]}")
    # A curated hop is a claim about the code, and two things can rot it. The service may stop
    # writing at the cited coordinate, which makes the map entry a lie. Or the call may be renamed
    # out of every handler, which makes the map blind: it reads as "nothing reaches a service-layer
    # write" for a reason that has nothing to do with the tools. Both are failures here. That no
    # *read* cites a hop is the desired state, not one -- §2.D reclassified ``compliance.run_checks``
    # to ``create`` precisely because this leg proved a read reached ``checker.run``.
    for verb, spec in sorted(CROSS_MODULE_WRITES.items()):
        reachers = cited.get(verb, [])
        if not reachers:
            problems.append(
                f"CROSS_MODULE_WRITES: {verb} is cited by no handler at all, so this map entry "
                f"guards nothing ({spec['file']}::{spec['write']})"
            )
            continue
        if not _hop_still_writes(verb, spec):
            problems.append(
                f"CROSS_MODULE_WRITES: {verb} cites {spec['file']}::{spec['method']}, which no "
                f"longer contains {spec['write']}"
            )
        still_reading = sorted(name.split(":")[0] for name in reachers if name.endswith(":read"))
        if still_reading:
            problems.append(
                f"CROSS_MODULE_WRITES: {verb} is reached from reads {still_reading}, which write "
                f"through {spec['file']}::{spec['write']}"
            )
    # §2.B: an id either has a measured contract or is named as a gap. Silence is the failure mode
    # this leg exists to catch, so the two lists must partition the booted ids exactly.
    from construction_pm.ai_action_output_schemas import OUTPUT_SCHEMAS, UNMEASURED

    unaccounted = sorted(set(every) - set(OUTPUT_SCHEMAS) - set(UNMEASURED))
    if unaccounted:
        problems.append(
            f"output contracts: {len(unaccounted)} ids neither measured nor declared "
            f"missing, e.g. {unaccounted[:6]}"
        )
    phantom = sorted((set(OUTPUT_SCHEMAS) | set(UNMEASURED)) - set(every))
    if phantom:
        problems.append(
            f"output contracts: the catalog names {len(phantom)} ids nothing registers, "
            f"e.g. {phantom[:6]}"
        )
    # §2.C: a handler may state its own answer shape, and registration honours it --
    # ``qoder_capability_registration.py`` resolves ``tool.output_schema or output_schema_for(id)``,
    # so the handler wins and the measured catalog becomes a document no host can receive. Silence
    # here means the catalog and the runtime agree because nothing overrides it; a disagreement means
    # the catalog entry is wrong about the surface, which is the failure this leg exists to catch.
    for tid in sorted(name for name, tool in tools.items() if tool.output_schema is not None):
        where = ";".join(sites.get(tid, {}).get("own_schema") or ["<no source site found>"])
        own = dict(tools[tid].output_schema or {})
        catalog = OUTPUT_SCHEMAS.get(tid)
        if catalog is None:
            problems.append(
                f"{tid}: handler declares an output schema ({where}) that the measured catalog "
                f"does not cover, so no measurement backs what the host is promised"
            )
            continue
        mine = dict(catalog.get("properties") or {})
        theirs = dict(own.get("properties") or {})
        if catalog.get("type") != own.get("type", "object") or mine != theirs:
            # Key names alone would miss a handler that keeps the catalog's keys and re-types them,
            # which is the quieter half of the same problem: the host is promised a shape the
            # gateway would then reject with GATEWAY_OUTPUT_INVALID after the service committed.
            only_handler = sorted(set(theirs) - set(mine))
            only_catalog = sorted(set(mine) - set(theirs))
            retyped = sorted(key for key in set(mine) & set(theirs) if mine[key] != theirs[key])
            bits = []
            if only_handler:
                bits.append(f"only the handler promises {only_handler[:6]}")
            if only_catalog:
                bits.append(f"only the catalog measures {only_catalog[:6]}")
            if retyped:
                bits.append(
                    "; ".join(f"{key}: {theirs[key]} vs measured {mine[key]}" for key in retyped[:4])
                )
            problems.append(
                f"{tid}: handler-declared output schema ({where}) conflicts with the measured "
                f"catalog: {'; '.join(bits) or 'a different root type'}"
            )
    # One message per shape, so the leg is readable as a verdict rather than a stack of ids.
    collapsed: list[str] = []
    seen_kinds: set[str] = set()
    for line in problems:
        kind = line.split(": ", 1)[1].split(" ")[0]
        if kind in seen_kinds:
            continue
        seen_kinds.add(kind)
        collapsed.append(line)
    return rows, collapsed


def rollup(rows: list[dict]) -> str:
    by_class = collections.Counter((r["side_effect"], r["advertised_idempotent"]) for r in rows)
    guards = collections.Counter(r["handler_guard"] for r in rows if r["side_effect"] != "none")
    contracts = collections.Counter(r["output_contract"] for r in rows)
    keys = sorted(r["output_keys"] for r in rows if r["output_contract"] == "advertised")
    return "\n".join(
        [
            f"ids: {len(rows)} "
            f"(preview {sum(1 for r in rows if 'preview' in r['surfaces'])}, "
            f"connector {sum(1 for r in rows if 'connector' in r['surfaces'])})",
            f"advertised idempotent by class: {dict(by_class)}",
            f"write handler guards: {dict(guards)}",
            f"output contracts: {dict(contracts)}",
            f"output keys per advertised id: min {keys[0] if keys else 0}, "
            f"median {keys[len(keys) // 2] if keys else 0}, max {keys[-1] if keys else 0}",
            f"placeholder output schemas: {sum(1 for r in rows if r['placeholder_output_schema'])}",
            "handlers declaring their own answer shape: "
            + (
                "; ".join(r["id"] for r in rows if r["handler_output_schema"])
                or "none (every advertised shape comes from the measured catalog)"
            ),
            f"empty input schemas: {sum(1 for r in rows if r['empty_input_schema'])}",
            f"reads with a durable call in their chain: {sum(1 for r in rows if r['durable_calls_in_read'])}",
            "curated service-layer hops: "
            + (
                "; ".join(
                    f"{r['id']} ({r['side_effect']}) {r['curated_hops']}"
                    for r in rows
                    if r["curated_hops"]
                )
                or "none"
            ),
        ]
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--csv", metavar="PATH", help="write the per-id traceability table")
    ap.add_argument("--quiet", action="store_true", help="suppress the full table")
    args = ap.parse_args(argv)

    booted = boot()
    rows, problems = analyse(booted)
    print(rollup(rows))
    fresh_key, at = transport_mints_a_fresh_key()
    print(f"transport mints a fresh key per tools/call: {fresh_key} — {at}")
    if args.csv:
        with open(args.csv, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        print(f"artifact: {args.csv} ({len(rows)} rows)")
    if not args.quiet:
        for r in rows:
            if (
                r["side_effect"] != "none"
                or r["placeholder_output_schema"]
                or r["durable_calls_in_read"]
                or r["advertised_idempotent"] is not r["supported_idempotent"]
            ):
                print(
                    f"  {r['id']:<32} {r['side_effect']:<11} guard={r['handler_guard']:<8} "
                    f"idem={r['advertised_idempotent']} supported={r['supported_idempotent']} "
                    f"{r['durable_calls_in_read'][:44]}"
                )
    for line in problems:
        print("FAIL", line)
    counts = collections.Counter(line.split(": ", 1)[1].split(" ")[0] for line in problems)
    print("violation kinds:", dict(counts) if counts else "none")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
