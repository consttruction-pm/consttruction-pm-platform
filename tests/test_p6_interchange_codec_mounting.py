"""The codec map File > Import/Export is handed, on both runtimes.

What this unit measures. Help G57535-02 documents XER/XML/MPX as the interchange formats, and
this package holds six codecs -- those three plus MS Project XML, XLS and XLSX -- each with its own
conformance packs (``test_p6_xer_codec.py``, ``test_p6_xls_codec.py``, ``test_p6_xlsx_codec.py``,
``test_p6_mpx_codec.py``). None of that reached the product: both ``production_runtime`` and
``preview.runtime`` built ``P6InterchangeAPI`` with a map of one entry, so the API answered
``UNSUPPORTED_INTERCHANGE_FORMAT`` -- a ``400 REQUEST_INVALID`` on the route -- to every request for
the other five while their codecs sat tested beside it.

The fix is one builder, :func:`~construction_pm.p6_interchange_adapter.interchange_codecs`, that
both runtimes now hand the API. What the legs below hold:

* every codec the package writes is mounted -- discovered from the codec modules themselves, so a
  codec cannot be added to the tree and left out of the map;
* each is mounted under the format it declares, since the adapter refuses a row whose format is not
  the codec's own;
* an XER document really imports and exports through the map the runtimes mount, and
* a format with no codec still answers the old refusal, so mounting did not make the API claim
  formats it cannot read.
"""

from __future__ import annotations

import importlib
import inspect
import sqlite3
from contextlib import contextmanager
from pathlib import Path

import construction_pm
from construction_pm.application.authorization import AuthorizationContext, default_project_policy
from construction_pm.backend_p0.models import BackendScope
from construction_pm.p6_interchange_adapter import interchange_codecs
from construction_pm.p6_interchange_api import P6InterchangeAPI
from construction_pm.p6_mapping_registry import (
    P6MappingDefinition,
    P6MappingFormat,
    P6MappingRegistryApplicationService,
    P6MappingStatus,
    PersistedP6Mapping,
    SQLiteP6MappingRegistryRepository,
)

_SCOPE = BackendScope(tenant_id="t1", project_id="p1", project_revision=4)
_AUTH = AuthorizationContext(
    tenant_id="t1", project_id="p1", user_id="u1", roles=frozenset({"project_admin"})
)
_XER_DOCUMENT = "%T\tTASK\n%F\ttask_code\ttask_name\n%R\tA-10\tFoundation\n%E\n"


class _Transactions:
    """The service's boundary in a test: nothing to join, nothing to end."""

    @contextmanager
    def transaction(self):
        yield


def _written_codecs() -> dict[P6MappingFormat, type]:
    """Every codec class in the tree, keyed by the format it declares.

    Read from the modules themselves rather than from a list, so the leg below keeps working
    when the next codec is written.
    """

    found: dict[P6MappingFormat, type] = {}
    for entry in construction_pm.__path__:
        for path in sorted(Path(entry).glob("p6_*_codec.py")):
            module = importlib.import_module(f"construction_pm.{path.stem}")
            for _name, candidate in inspect.getmembers(module, inspect.isclass):
                declared = getattr(candidate, "format", None)
                if isinstance(declared, P6MappingFormat):
                    found[declared] = candidate
    return found


def _mapping(mapping_id: str, source_field: str, canonical_field: str) -> PersistedP6Mapping:
    return PersistedP6Mapping(
        scope=_SCOPE,
        definition=P6MappingDefinition(
            mapping_id=mapping_id,
            registry_version="p6-field-registry.v1",
            format=P6MappingFormat.XER_PROJECT,
            subject_area="Activity",
            source_field=source_field,
            canonical_field=canonical_field,
            status=P6MappingStatus.SUPPORTED,
        ),
    )


def _api(connection: sqlite3.Connection) -> P6InterchangeAPI:
    service = P6MappingRegistryApplicationService(
        SQLiteP6MappingRegistryRepository(connection), _Transactions()
    )
    return P6InterchangeAPI(service, default_project_policy(), interchange_codecs())


def test_every_codec_the_package_writes_is_mounted() -> None:
    written = _written_codecs()
    assert written, "the discovery found no codec at all; it is broken, not the map"
    assert set(interchange_codecs()) == set(written), (
        "a codec the tree writes is missing from the map both runtimes mount, or the map mounts "
        "one nobody writes"
    )


def test_each_codec_is_mounted_under_the_format_it_declares() -> None:
    mounted = interchange_codecs()
    assert set(mounted) == {
        P6MappingFormat.PRIMAVERA_XML,
        P6MappingFormat.XER_PROJECT,
        P6MappingFormat.MSPROJECT_XML,
        P6MappingFormat.MPX,
        P6MappingFormat.XLS,
        P6MappingFormat.XLSX,
    }
    for format, codec in mounted.items():
        # The adapter refuses a row whose format is not the codec's own, so a codec mounted
        # under another key would answer ROW_FORMAT_MISMATCH to its own documents.
        assert codec.format is format, (format, codec.format)


def test_xer_imports_and_exports_through_the_map_the_runtimes_mount() -> None:
    connection = sqlite3.connect(":memory:")
    try:
        api = _api(connection)
        for record in (
            _mapping("M1", "task_code", "activity.id"),
            _mapping("M2", "task_name", "activity.name"),
        ):
            api.mapping_service.save_mapping(record)

        imported = api.import_document(
            scope=_SCOPE,
            format=P6MappingFormat.XER_PROJECT,
            payload=_XER_DOCUMENT,
            auth_context=_AUTH,
        )
        assert imported["format"] == "XER_PROJECT"
        assert imported["rows"][0]["values"] == {
            "activity.id": "A-10",
            "activity.name": "Foundation",
        }

        exported = api.export_document(
            scope=_SCOPE,
            format=P6MappingFormat.XER_PROJECT,
            values=[{"activity.id": "A-10", "activity.name": "Foundation"}],
            extensions=[{"p6.xer.table": "TASK"}],
            auth_context=_AUTH,
        )
        assert exported["format"] == "XER_PROJECT"
        assert exported["document"]["encoding"] == "utf-8"
        assert "%R\tA-10\tFoundation" in exported["document"]["data"]
    finally:
        connection.close()


def test_a_format_without_a_codec_is_still_refused() -> None:
    """Mounting must not make the API claim formats it cannot read.

    ``XER_RESOURCE_ONLY`` is a registry format with no codec in the tree. It answers the same
    refusal it did before this unit, so a request for it is still a clean ``400`` on the route
    rather than a half-mounted parse.
    """

    connection = sqlite3.connect(":memory:")
    try:
        api = _api(connection)
        try:
            api.import_document(
                scope=_SCOPE,
                format=P6MappingFormat.XER_RESOURCE_ONLY,
                payload=b"anything",
                auth_context=_AUTH,
            )
        except ValueError as exc:
            assert str(exc) == "UNSUPPORTED_INTERCHANGE_FORMAT"
        else:
            raise AssertionError("XER_RESOURCE_ONLY has no codec and must not import")
    finally:
        connection.close()
