"""No store may run DDL while the runtime is being composed.

Production answered 503 ``CONFIGURATION_REQUIRED`` on ``/api/health/ready``, ``/api/session``
and ``/api/projects`` from build ``327de401c`` (promoted 23:02:39Z on 2026-12-09) onward. The
last healthy build, ``18f32bd14``, differs by one boot statement: ``_build()`` had grown
``global_change_store.initialize()``. ``_build()`` runs inside ``get_runtime()``, before any
request exists, so the repositories still hold the unbound ``RequestConnection`` proxy; the
store's ``_transaction()`` probes ``hasattr(self.connection, "info")``, and because the proxy
raises ``RuntimeError`` rather than ``AttributeError``, ``hasattr`` does not swallow it. The
exception propagated out of composition, which the entrypoint reports as a configuration
failure rather than a database failure.

The registers belong to migration step 48 (``global-change-registers``), which runs the same
idempotent DDL against a real connection, so deleting the boot call removes no capability.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from construction_pm.deployment import migrations
from construction_pm.deployment import production_runtime as pr
from construction_pm.deployment.production_runtime import RequestConnection


def _tables(statement_block: str) -> set[str]:
    return set(re.findall(r"CREATE TABLE IF NOT EXISTS ([a-z_]+)", statement_block))


def test_the_request_connection_probe_raises_runtime_error_not_attribute_error() -> None:
    # Why the idiom is boot-unsafe: hasattr() only suppresses AttributeError, so a proxy that
    # reports a missing binding with RuntimeError makes hasattr itself raise.
    assert RequestConnection._current.get(None) is None
    connection = RequestConnection()

    with pytest.raises(RuntimeError) as raised:
        hasattr(connection, "info")

    assert str(raised.value) == "REQUEST_CONNECTION_MISSING"


def test_the_boot_time_store_schema_is_owned_by_a_migration_step() -> None:
    # The fix deletes a DDL call, so the schema must demonstrably still arrive: every relation
    # the runtime store would create is created by the registry step the boot call duplicated.
    from construction_pm import global_change_postgres as boot_store_module
    from construction_pm import global_change_persistence as registry_store_module

    boot_tables = _tables(Path(boot_store_module.__file__).read_text(encoding="utf-8"))
    registry_tables = _tables(Path(registry_store_module.__file__).read_text(encoding="utf-8"))

    assert boot_tables, "the runtime store must declare its relations somewhere"
    assert boot_tables <= registry_tables, (
        f"relations with no migration owner: {sorted(boot_tables - registry_tables)}"
    )


def test_migration_step_owns_the_global_change_registers() -> None:
    step = next(
        (s for s in migrations.PRODUCTION_STEPS if s.name == "global-change-registers"), None
    )

    assert step is not None, "the registry must own the Global Change relations"
    assert step.version == 48 and step.revision == 1
    assert step.run is migrations._initialize_global_change_registers


def test_build_creates_no_store_schema_at_composition_time() -> None:
    # Structural pin: the construction gate above catches the symptom by composing the runtime,
    # this one names the forbidden shape so a re-added boot-time DDL call is identified in the
    # failure message instead of appearing as an unrelated RuntimeError.
    import ast

    tree = ast.parse(Path(pr.__file__).read_text(encoding="utf-8"))
    build = next(
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and node.name == "_build"
    )
    offenders = [
        f"{ast.unparse(call.func)} at line {call.lineno}"
        for call in (node for node in ast.walk(build) if isinstance(node, ast.Call))
        if isinstance(call.func, ast.Attribute)
        and call.func.attr == "initialize"
        and not call.args
        and not call.keywords
    ]

    assert offenders == [], f"_build() must not run DDL outside a request: {offenders}"
