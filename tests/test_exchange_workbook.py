"""Whole-project XLSX exchange: export, staging, persisted cross-project round trip.

Every assertion here goes through the authenticated HTTP routes of the preview
runtime, so the workbook is proved as an application capability rather than as a
library function: a file is downloaded, edited or replayed, uploaded again, and
the rows are read back from the canonical tables.
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
from pathlib import Path

import pytest

from construction_pm.activity_master_repository import ActivityPersistenceError
from construction_pm.exchange_application import (
    ACTIVITY_COLUMNS,
    ASSIGNMENT_COLUMNS,
    CODE_ASSIGNMENT_COLUMNS,
    CODE_DEFINITION_COLUMNS,
    CONSTRAINT_COLUMNS,
    COST_COLUMNS,
    EXCHANGE_DATASETS,
    MANIFEST_COLUMNS,
    MAX_IMPORT_CHARS,
    PROJECT_COLUMNS,
    RELATIONSHIP_COLUMNS,
    RESOURCE_COLUMNS,
    RISK_COLUMNS,
    UDF_DEFINITION_COLUMNS,
    UDF_VALUE_COLUMNS,
    WBS_COLUMNS,
    WORKBOOK_IMPORT_ORDER,
    WORKBOOK_MANIFEST_SHEET,
    WORKBOOK_READ_ONLY_SHEETS,
    WORKBOOK_SCHEMA_VERSION,
    WORKBOOK_SHEET_ORDER,
    WORKBOOK_UNEXPORTED_ENTITIES,
)
from construction_pm.p6_activity_master_api import P6ActivityMasterAPI
from construction_pm.p6_code_repository import (
    CODE_VALUE_COLOUR_DEFAULT,
    GLOBAL_CATALOGUE_PROJECT_ID,
    GLOBAL_CATALOGUE_REVISION,
)
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import DEMO_USERS_BY_ROLE
from test_exchange_calendar_relationship import (
    _apply,
    _create_project,
    _csv,
    _export,
    _json,
    _preview,
    _request,
    _rows,
    _seed_source_calendars,
)


SRC = "wb-rt-src"
DST = "wb-rt-dst"
XLSX_CONTENT_TYPE = (
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
)
SOURCE_TABLES = {
    "calendars": "calendar_master",
    "resources": "p6_resource_master",
    "wbs": "wbs_master",
    "activities": "activity_master",
    "assignments": "p6_resource_assignment",
    "costs": "p6_expense",
    "relationships": "relationship_master",
    "constraints": "constraint_master",
    "code_definitions": "p6_code_definition",
    "code_assignments": "p6_code_assignment",
    "udf_definitions": "p6_user_defined_fields",
    "udf_values": "p6_user_defined_field_values",
    "baselines": "p6_baseline",
    "baseline_activity_values": "p6_baseline_activity",
    "roles": "p6_role",
    "risks": "project_risk",
}
# A code dictionary is keyed by more than one column: the register stores the
# values of a code inside the code, and an assignment's primary key is the pair
# (code value, owner). Identity for those two sheets is therefore a tuple, while
# every other sheet keeps its single canonical id.
IDENTITY_FIELDS = {
    "code_definitions": ("code_id", "value_id"),
    "code_assignments": ("code_id", "value_id", "owner_type", "owner_id"),
    "udf_definitions": ("udf_id",),
    "udf_values": ("udf_id", "object_type", "object_id"),
    "baselines": ("baseline_id",),
    "baseline_activity_values": ("baseline_id", "activity_id"),
    "roles": ("role_id",),
}
# The register's primary key for a code dictionary is just ``code_id`` (values
# live inside that row as an ordered JSON list), so the table lookup uses a
# different identity from the sheet comparison. UDF definitions are keyed by
# udf_id, and UDF values by (udf_id, object_type, object_id).
REGISTER_KEYS = {
    "code_definitions": ("code_id",),
    "code_assignments": ("code_id", "value_id", "owner_type", "owner_id"),
    "udf_definitions": ("udf_id",),
    "udf_values": ("udf_id", "object_type", "object_id"),
    "baselines": ("baseline_id",),
    "baseline_activity_values": ("baseline_id", "activity_id"),
    "roles": ("role_id",),
}
# Values that a spreadsheet would evaluate if it read them as a formula. Export
# escapes them and import has to give them back untouched.
FORMULA_NAMES = ("-Site works", "=Crew lead", "+Setting out", "@Access road")


def _request(app, method: str, path: str, *, body: dict | None = None, cookie: str):
    raw = b"" if body is None else json.dumps(body).encode()
    captured: dict[str, object] = {}

    def start_response(status, headers) -> None:
        captured["status"] = status
        captured["headers"] = dict(headers)

    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path.partition("?")[0],
        "QUERY_STRING": path.partition("?")[2],
        "CONTENT_LENGTH": str(len(raw)),
        "wsgi.input": io.BytesIO(raw),
        "HTTP_COOKIE": f"cp_session={cookie}",
    }
    chunks = b"".join(app(environ, start_response))
    return int(str(captured["status"]).split(" ", 1)[0]), chunks, captured["headers"]


def _workbook(app, cookie: str, project_id: str):
    return _request(
        app, "GET", f"/api/projects/{project_id}/exchange/workbook", cookie=cookie
    )


def _workbook_bytes(app, cookie: str, project_id: str) -> bytes:
    status, body, headers = _workbook(app, cookie, project_id)
    assert status == 200, body[:400]
    assert headers["Content-Type"] == XLSX_CONTENT_TYPE
    assert headers["Content-Disposition"].endswith(f"{project_id}-exchange.xlsx")
    assert headers["X-Content-SHA256"] == hashlib.sha256(body).hexdigest()
    return body


def _table(content: bytes) -> dict[str, tuple[list[str], list[list[object]]]]:
    from openpyxl import load_workbook

    workbook = load_workbook(io.BytesIO(content), read_only=True)
    try:
        tables: dict[str, tuple[list[str], list[list[object]]]] = {}
        for name in workbook.sheetnames:
            rows = [
                [cell.value for cell in line] for line in workbook[name].iter_rows()
            ]
            headers = [str(value) for value in (rows[0] if rows else [])]
            tables[name] = (headers, rows[1:])
        return tables
    finally:
        workbook.close()


def _wb_preview(app, cookie: str, project_id: str, content: bytes, policy: str = "map"):
    status, body, _ = _request(
        app,
        "POST",
        f"/api/projects/{project_id}/exchange/workbook/preview",
        body={"content": base64.b64encode(content).decode("ascii"),
              "wbs_root_policy": policy},
        cookie=cookie,
    )
    return status, _json(body)


def _wb_apply(
    app, cookie: str, project_id: str, content: bytes, key: str, policy: str = "map"
):
    status, body, _ = _request(
        app,
        "POST",
        f"/api/projects/{project_id}/exchange/workbook",
        body={
            "content": base64.b64encode(content).decode("ascii"),
            "idempotency_key": key,
            "wbs_root_policy": policy,
        },
        cookie=cookie,
    )
    return status, _json(body)


def _apply_ok(app, cookie: str, project_id: str, dataset: str, content: str, key: str) -> dict:
    status, result = _apply(app, cookie, project_id, dataset, content, key)
    assert status == 200, (dataset, json.dumps(result.get("errors"), ensure_ascii=False)[:1200])
    return result


def _seed_code_registers(app, cookie: str, project_id: str) -> None:
    """Seed code dictionaries and assignments through the canonical code routes.

    The source side is deliberately written by ``/p6/codes`` and
    ``/p6/code-assignments``, not by the exchange importer, so the workbook is
    compared against a record the product already trusted rather than against a
    copy of its own output. The fixture is built to catch a lossy sheet:
    ``DISC`` and ``ZONE`` differ in case and in stored value order, ``ZONE`` is a
    GLOBAL dictionary beside a PROJECT one that must not merge into it, ``POOL``
    has no values at all, and one value and one code name begin with characters a
    spreadsheet would evaluate.
    """
    codes = (
        {
            "code_id": "DISC",
            "name": "Discipline",
            "subject_area": "Activity",
            "scope_kind": "PROJECT",
            "scope_key": project_id,
            "values": [
                {"value_id": "VAL-A", "value": "Structural",
                 "description": "Load-bearing scope"},
                # No description at all: the register stores NULL, which is not the
                # same state as the empty string the sheet carries.
                {"value_id": "VAL-B", "value": "Electrical"},
                {"value_id": "VAL-C", "value": "-Earth works",
                 "description": "Escapes the formula guard"},
            ],
        },
        {
            "code_id": "ZONE",
            "name": "Work zone",
            "subject_area": "activity",
            "scope_kind": "GLOBAL",
            "scope_key": "GLOBAL",
            # Stored in an order a re-sorting sheet would destroy.
            "values": [
                {"value_id": "Z-2", "value": "South"},
                {"value_id": "Z-1", "value": "North", "description": "Northern site"},
            ],
        },
        {
            "code_id": "POOL",
            "name": "=Resource pool tag",
            "subject_area": "resource",
            "scope_kind": "PROJECT",
            "scope_key": project_id,
            "values": [],
        },
    )
    for payload in codes:
        status, body, _headers = _request(
            app, "POST", f"/api/projects/{project_id}/p6/codes",
            body=payload, cookie=cookie,
        )
        assert status == 200, (payload["code_id"], body[:400])

    assignments = (
        {"code_id": "DISC", "value_id": "VAL-A", "owner_type": "ACTIVITY",
         "owner_id": "ACT-WB-1"},
        # Two values of one dictionary on one activity: the pair, not the code, is
        # the record, so both rows have to survive.
        {"code_id": "DISC", "value_id": "VAL-C", "owner_type": "ACTIVITY",
         "owner_id": "ACT-WB-1"},
        {"code_id": "ZONE", "value_id": "Z-1", "owner_type": "ACTIVITY",
         "owner_id": "ACT-WB-2", "metadata": {"source": "p6-import"}},
        {"code_id": "DISC", "value_id": "VAL-B", "owner_type": "ACTIVITY",
         "owner_id": "ACT-WB-3"},
    )
    for payload in assignments:
        status, body, _headers = _request(
            app, "POST", f"/api/projects/{project_id}/p6/code-assignments",
            body=payload, cookie=cookie,
        )
        assert status == 200, (payload, body[:400])


def _seed_udf_registers(app, cookie: str, project_id: str) -> None:
    """Seed UDF definitions and values through the canonical UDF routes.

    The fixture covers the key distinctions the workbook must preserve:
    - undefined (no row) vs null (explicit null value) vs empty string
    - Different data types: STRING, INTEGER, BOOLEAN, DATE, ENUM, DURATION
    - writable vs read-only definitions
    - nullable vs non-nullable definitions
    """
    definitions = (
        {
            "udf_id": "udf.activity.contract_status",
            "subject_area": "Activity",
            "display_name": "Contract Status",
            "data_type": "string",
            "writable": True,
            "nullable": False,
            "unit": None,
            "allowed_values": [],
        },
        {
            "udf_id": "udf.activity.priority",
            "subject_area": "Activity",
            "display_name": "Priority",
            "data_type": "integer",
            "writable": True,
            "nullable": True,
            "unit": None,
            "allowed_values": [],
        },
        {
            "udf_id": "udf.activity.verified",
            "subject_area": "Activity",
            "display_name": "Verified",
            "data_type": "boolean",
            "writable": True,
            "nullable": False,
            "unit": None,
            "allowed_values": [],
        },
        {
            "udf_id": "udf.activity.review_date",
            "subject_area": "Activity",
            "display_name": "Review Date",
            "data_type": "date",
            "writable": True,
            "nullable": True,
            "unit": None,
            "allowed_values": [],
        },
        {
            "udf_id": "udf.activity.stage",
            "subject_area": "Activity",
            "display_name": "Stage",
            "data_type": "enum",
            "writable": True,
            "nullable": True,
            "unit": None,
            "allowed_values": ["draft", "active", "completed"],
        },
        {
            "udf_id": "udf.activity.float",
            "subject_area": "Activity",
            "display_name": "Float",
            "data_type": "duration",
            "writable": True,
            "nullable": True,
            "unit": "day",
            "allowed_values": [],
        },
    )
    for payload in definitions:
        status, body, _headers = _request(
            app, "POST", f"/api/projects/{project_id}/p6/udfs/p6-field-registry.v1",
            body=payload, cookie=cookie,
        )
        assert status == 200, (payload["udf_id"], body[:400])

    # Values: cover undefined (no row), null, empty string, zero, false
    values = (
        # ACT-WB-1: string, integer, boolean, date
        {"object_type": "activity", "object_id": "ACT-WB-1", "udf_id": "udf.activity.contract_status", "value": "signed"},
        {"object_type": "activity", "object_id": "ACT-WB-1", "udf_id": "udf.activity.priority", "value": 1},
        {"object_type": "activity", "object_id": "ACT-WB-1", "udf_id": "udf.activity.verified", "value": True},
        {"object_type": "activity", "object_id": "ACT-WB-1", "udf_id": "udf.activity.review_date", "value": "2026-01-15"},
        # ACT-WB-2: enum, duration, and explicit null
        {"object_type": "activity", "object_id": "ACT-WB-2", "udf_id": "udf.activity.stage", "value": "active"},
        {"object_type": "activity", "object_id": "ACT-WB-2", "udf_id": "udf.activity.float", "value": {"value": "5.5", "unit": "day"}},
        {"object_type": "activity", "object_id": "ACT-WB-2", "udf_id": "udf.activity.priority", "value": None},
        # ACT-WB-3: empty string, zero, false
        {"object_type": "activity", "object_id": "ACT-WB-3", "udf_id": "udf.activity.contract_status", "value": ""},
        {"object_type": "activity", "object_id": "ACT-WB-3", "udf_id": "udf.activity.priority", "value": 0},
        {"object_type": "activity", "object_id": "ACT-WB-3", "udf_id": "udf.activity.verified", "value": False},
    )
    for payload in values:
        status, body, _headers = _request(
            app, "PUT",
            f"/api/projects/{project_id}/p6/udf-values/p6-field-registry.v1/{payload['object_type']}/{payload['object_id']}/{payload['udf_id']}",
            body={"value": payload["value"]}, cookie=cookie,
        )
        assert status == 200, (payload, body[:400])


def _seed_roles(app, cookie: str, project_id: str) -> None:
    """Seed roles through the canonical role routes.
    
    The fixture covers:
    - Multiple roles with hierarchy (parent_role_id)
    - Different cost calculation flags
    - Roles with and without descriptions
    """
    roles = (
        {
            "role_id": "ROLE-WB-SUPERINTENDENT",
            "name": "Site Superintendent",
            "description": "Overall site management",
            "parent_role_id": None,
            "calculate_costs_from_units": True,
        },
        {
            "role_id": "ROLE-WB-FOREMAN",
            "name": "General Foreman",
            "description": "Crew supervision",
            "parent_role_id": "ROLE-WB-SUPERINTENDENT",
            "calculate_costs_from_units": True,
        },
        {
            "role_id": "ROLE-WB-OPERATOR",
            "name": "Equipment Operator",
            "description": None,
            "parent_role_id": "ROLE-WB-FOREMAN",
            "calculate_costs_from_units": False,
        },
    )
    for payload in roles:
        status, body, _headers = _request(
            app, "POST", f"/api/projects/{project_id}/p6/roles",
            body=payload, cookie=cookie,
        )
        assert status in (200, 201), (payload["role_id"], body[:400])


def _seed_baselines(runtime, cookie: str, project_id: str) -> None:
    """Seed baselines and baseline activity values directly through repositories.
    
    The fixture covers:
    - Multiple baselines with different types
    - Baseline activity values linked to activities
    - Different earned value techniques
    
    We seed directly through the repository rather than through the capture API
    because the workbook exchange tests data transport, not the business logic
    of how baselines are created. The capture API requires a calculated schedule
    which adds unnecessary complexity to the exchange test.
    """
    from datetime import date
    from decimal import Decimal
    from construction_pm.backend_p0.models import BackendScope
    from construction_pm.p6_baseline_repository import P6Baseline, SQLiteP6BaselineRepository
    from construction_pm.p6_baseline_activity_repository import P6BaselineActivity, SQLiteP6BaselineActivityRepository
    
    # Create repositories directly from the runtime's connection
    baselines_repo = SQLiteP6BaselineRepository(runtime.connection)
    baseline_activities_repo = SQLiteP6BaselineActivityRepository(runtime.connection)
    
    # Get the current project revision and tenant_id
    project_row = runtime.connection.execute(
        "SELECT tenant_id, project_revision FROM preview_project WHERE project_id=?",
        (project_id,),
    ).fetchone()
    tenant_id = project_row[0] if project_row else "demo"
    project_revision = project_row[1] if project_row else 0
    
    scope = BackendScope(
        tenant_id=tenant_id,
        project_id=project_id,
        project_revision=project_revision,
    )
    
    # Create baselines directly
    baselines = (
        P6Baseline(
            scope=scope,
            baseline_id="BL-WB-PRIMARY",
            name="Primary Baseline",
            baseline_type="PRIMARY",
            source_revision=0,
            created_at="2026-01-01T00:00:00Z",
            notes="Initial project baseline",
        ),
        P6Baseline(
            scope=scope,
            baseline_id="BL-WB-SECONDARY",
            name="Secondary Baseline",
            baseline_type="SECONDARY",
            source_revision=0,
            created_at="2026-01-15T00:00:00Z",
            notes=None,
        ),
    )
    for baseline in baselines:
        baselines_repo.upsert(baseline)
    
    # Create baseline activity values directly
    # These reference activities that should already exist (ACT-WB-1, ACT-WB-2, ACT-WB-3)
    # save_many requires all activities to have the same baseline_id, so we group them
    primary_activities = (
        P6BaselineActivity(
            scope=scope,
            baseline_id="BL-WB-PRIMARY",
            activity_id="ACT-WB-1",
            planned_start=date(2026, 1, 10),
            planned_finish=date(2026, 1, 15),
            budgeted_cost=Decimal("10000.00"),
            currency="USD",
            wbs_id="WBS-WB-A",
            earned_value_technique="ACTIVITY_PERCENT_COMPLETE",
        ),
        P6BaselineActivity(
            scope=scope,
            baseline_id="BL-WB-PRIMARY",
            activity_id="ACT-WB-2",
            planned_start=date(2026, 1, 16),
            planned_finish=date(2026, 1, 25),
            budgeted_cost=Decimal("15000.00"),
            currency="USD",
            wbs_id="WBS-WB-A",
            earned_value_technique="ACTIVITY_PERCENT_COMPLETE",
        ),
    )
    secondary_activities = (
        P6BaselineActivity(
            scope=scope,
            baseline_id="BL-WB-SECONDARY",
            activity_id="ACT-WB-1",
            planned_start=date(2026, 1, 12),
            planned_finish=date(2026, 1, 18),
            budgeted_cost=Decimal("10500.00"),
            currency="USD",
            wbs_id="WBS-WB-A",
            earned_value_technique="ACTIVITY_PERCENT_COMPLETE",
        ),
    )
    baseline_activities_repo.save_many(primary_activities)
    baseline_activities_repo.save_many(secondary_activities)


def _seed_entities(runtime, app, cookie: str, project_id: str) -> None:
    """Build a source project through the ordinary application write paths."""
    _seed_source_calendars(app, cookie, project_id)
    root = f"WBS-{project_id}"
    resources = _csv(
        [
            {
                "resource_id": "RES-WB-1",
                "name": "Earthworks crew",
                "resource_type": "labor",
                "calendar_id": "CAL-SHIFT",
                "default_units_per_time": "8",
                "unit_of_measure": "hours",
                "email": "crew@cubi.example",
                "is_active": "true",
            },
            {
                "resource_id": "RES-WB-2",
                "name": "=Crew lead",
                "resource_type": "labor",
                "parent_resource_id": "RES-WB-1",
                "calendar_id": "CAL-CHILD",
                # A scale the numeric cell cannot carry: it must survive as text.
                "default_units_per_time": "0.50",
                "unit_of_measure": "hour",
                "is_active": "true",
            },
            {
                "resource_id": "RES-WB-3",
                "name": "Tower crane",
                "resource_type": "nonlabor",
                "default_units_per_time": "1",
                "unit_of_measure": "each",
                "is_active": "false",
            },
        ],
        RESOURCE_COLUMNS,
    )
    _apply_ok(app, cookie, project_id, "resources", resources, "wb-resources")

    wbs = _csv(
        [
            {"wbs_id": "WBS-WB-A", "code": "2", "name": "-Site works",
             "parent_wbs_id": root, "sequence_number": "10"},
            {"wbs_id": "WBS-WB-B", "code": "2.1", "name": "Foundation",
             "parent_wbs_id": "WBS-WB-A", "sequence_number": "11"},
            {"wbs_id": "WBS-WB-C", "code": "3", "name": "@Access road",
             "parent_wbs_id": root, "sequence_number": "12"},
        ],
        WBS_COLUMNS,
    )
    _apply_ok(app, cookie, project_id, "wbs", wbs, "wb-wbs")

    activities = _csv(
        [
            {"activity_id": "ACT-WB-1", "name": "Clearing",
             "activity_type": "Task Dependent", "status": "In Progress",
             "actual_start": "2026-01-05", "expected_finish": "2026-01-09",
             "duration_value": "5", "duration_unit": "working-day",
             "percent_complete": "40", "wbs_id": "WBS-WB-A"},
            {"activity_id": "ACT-WB-2", "name": "+Setting out",
             "activity_type": "Resource Dependent", "status": "Not Started",
             "duration_value": "3.5", "duration_unit": "working-day",
             "percent_complete": "0", "wbs_id": "WBS-WB-B"},
            {"activity_id": "ACT-WB-3", "name": "Excavation",
             "activity_type": "Task Dependent", "status": "Completed",
             "actual_start": "2026-01-10", "expected_finish": "2026-01-12",
             "duration_value": "2", "duration_unit": "working-hour",
             "percent_complete": "100", "wbs_id": "WBS-WB-C"},
            {"activity_id": "ACT-WB-4", "name": "Backfill",
             "activity_type": "Start Milestone", "status": "Not Started",
             "duration_value": "0", "duration_unit": "working-day",
             "percent_complete": "0", "wbs_id": "WBS-WB-B"},
        ],
        ACTIVITY_COLUMNS,
    )
    _apply_ok(app, cookie, project_id, "activities", activities, "wb-activities")

    constraints = _csv(
        [
            # Two different constraint kinds on one activity are legal; the same
            # kind twice is the duplicate the write boundary refuses.
            {"constraint_id": "CON-WB-1", "activity_id": "ACT-WB-1",
             "constraint_type": "START_NO_EARLIER_THAN", "constraint_date": "2026-01-06"},
            {"constraint_id": "CON-WB-2", "activity_id": "ACT-WB-1",
             "constraint_type": "START_NO_LATER_THAN", "constraint_date": "2026-01-12"},
            {"constraint_id": "CON-WB-3", "activity_id": "ACT-WB-2",
             "constraint_type": "MANDATORY_START", "constraint_date": "2026-01-13"},
            {"constraint_id": "CON-WB-4", "activity_id": "ACT-WB-3",
             "constraint_type": "FINISH_NO_LATER_THAN", "constraint_date": "2026-01-20"},
            {"constraint_id": "CON-WB-5", "activity_id": "ACT-WB-4",
             "constraint_type": "FINISH_NO_EARLIER_THAN", "constraint_date": "2026-01-15"},
            # Every value of ConstraintType is in the fixture, so the round trip
            # proves the whole enum and not a sample of it.
            {"constraint_id": "CON-WB-6", "activity_id": "ACT-WB-2",
             "constraint_type": "MANDATORY_FINISH", "constraint_date": "2026-01-26"},
        ],
        CONSTRAINT_COLUMNS,
    )
    _apply_ok(app, cookie, project_id, "constraints", constraints, "wb-constraints")

    relationships = _csv(
        [
            {"relationship_id": "REL-WB-1", "predecessor_id": "ACT-WB-1",
             "successor_id": "ACT-WB-2", "relationship_type": "FS",
             "lag_value": "2", "lag_unit": "working-day"},
            {"relationship_id": "REL-WB-2", "predecessor_id": "ACT-WB-1",
             "successor_id": "ACT-WB-3", "relationship_type": "SS",
             "lag_value": "-1", "lag_unit": "working-day"},
            {"relationship_id": "REL-WB-3", "predecessor_id": "ACT-WB-2",
             "successor_id": "ACT-WB-3", "relationship_type": "FF",
             "lag_value": "0", "lag_unit": "working-day"},
            {"relationship_id": "REL-WB-4", "predecessor_id": "ACT-WB-2",
             "successor_id": "ACT-WB-4", "relationship_type": "SF",
             "lag_value": "1.5", "lag_unit": "working-hour"},
        ],
        RELATIONSHIP_COLUMNS,
    )
    _apply_ok(app, cookie, project_id, "relationships", relationships, "wb-rels")

    assignments = _csv(
        [
            {"assignment_id": "RA-WB-1", "activity_id": "ACT-WB-1",
             "resource_id": "RES-WB-1", "units": "10.50", "actual_units": "2.25",
             "remaining_units": "8.25", "planned_cost": "100.10",
             "actual_cost": "20.05", "remaining_cost": "80.05",
             "unit": "hours", "currency": "USD", "calendar_id": "CAL-SHIFT"},
            {"assignment_id": "RA-WB-2", "activity_id": "ACT-WB-2",
             "resource_id": "RES-WB-3", "units": "1", "actual_units": "0",
             "remaining_units": "1", "planned_cost": "0", "actual_cost": "0",
             "remaining_cost": "0", "currency": "USD"},
        ],
        ASSIGNMENT_COLUMNS,
    )
    _apply_ok(app, cookie, project_id, "assignments", assignments, "wb-ras")

    costs = _csv(
        [
            {"expense_id": "EXP-WB-1", "name": "Haulage", "category": "Other",
             "activity_id": "ACT-WB-1", "expense_date": "2026-01-06",
             "planned_cost": "100.10", "actual_cost": "20.05",
             "remaining_cost": "80.05", "currency": "USD", "note": "imported"},
            {"expense_id": "EXP-WB-2", "name": "-Plant standby", "category": "Equipment",
             "wbs_id": "WBS-WB-A", "expense_date": "2026-01-07",
             "planned_cost": "12", "actual_cost": "0", "remaining_cost": "12",
             "currency": "USD", "note": ""},
        ],
        COST_COLUMNS,
    )
    _apply_ok(app, cookie, project_id, "costs", costs, "wb-costs")
    _seed_code_registers(app, cookie, project_id)
    _seed_udf_registers(app, cookie, project_id)
    _seed_roles(app, cookie, project_id)
    _seed_baselines(runtime, cookie, project_id)
    _seed_risks(app, cookie, project_id)


def _seed_risks(app, cookie: str, project_id: str) -> None:
    """Seed risks through the canonical risk routes, not through the importer.

    The workbook is then compared against records the product already trusted:
    one minimal risk and one carrying every optional field, including a closed
    status with the closure note the model requires.
    """
    rows = (
        {
            "risk_id": "RISK-WB-1",
            "title": "Late steel delivery",
            "description": "Supplier lead time slipped.",
            "category": "schedule",
            "status": "open",
            "probability": 2,
            "impact": 3,
            "response_strategy": "mitigate",
            "owner": "Hasan",
            "date_identified": "2026-01-02",
        },
        {
            "risk_id": "RISK-WB-2",
            "title": "Design freeze slips",
            "description": "انجماد طراحی عقب می‌افتد.",
            "category": "technical",
            "status": "closed",
            "probability": 5,
            "impact": 5,
            "response_strategy": "avoid",
            "owner": "Sara",
            "date_identified": "2026-02-01",
            "response_owner": "Ali",
            "response_due_date": "2026-03-01",
            "responsible_manager": "Reza",
            "closure_note": "Closed after the vendor confirmed capacity.",
        },
    )
    for row in rows:
        status, body, _ = _request(
            app,
            "POST",
            f"/api/projects/{project_id}/risks",
            body={**row, "idempotency_key": f"seed-{project_id}-{row['risk_id']}"},
            cookie=cookie,
        )
        assert status in (200, 201), body[:400]


def _projects(app, cookie: str) -> None:
    _create_project(app, cookie, SRC, "Workbook round trip source")
    _create_project(app, cookie, DST, "Workbook round trip target")


def _snapshot(app, cookie: str, project_id: str) -> dict[str, list[dict[str, str]]]:
    return {
        dataset: _rows(_export(app, cookie, project_id, dataset))
        for dataset in WORKBOOK_IMPORT_ORDER
    }


def _fingerprints(snapshot: dict[str, list[dict[str, str]]]) -> dict[str, str]:
    return {
        dataset: hashlib.sha256(
            json.dumps(rows, sort_keys=True).encode("utf-8")
        ).hexdigest()
        for dataset, rows in snapshot.items()
    }


def _identity_fields(dataset: str) -> tuple[str, ...]:
    return IDENTITY_FIELDS.get(dataset, (EXCHANGE_DATASETS[dataset]["columns"][0],))


def _identity_of(dataset: str, row: dict[str, str]) -> tuple[str, ...]:
    return tuple(str(row.get(field, "")) for field in _identity_fields(dataset))


def _by_id(rows: list[dict[str, str]], dataset: str) -> dict[tuple[str, ...], dict[str, str]]:
    return {_identity_of(dataset, row): row for row in rows}


def _diff(
    source: list[dict[str, str]],
    target: list[dict[str, str]],
    dataset: str,
    *,
    source_only_expected: list[str],
    field_transforms: dict[str, tuple[str, str]] | None = None,
) -> list[str]:
    """Field-level comparison of one dataset, keyed by its canonical identity.

    ``field_transforms`` registers a change the product documents rather than
    loses: a value may differ only in exactly the stated source-to-target pair.
    """
    src = _by_id(source, dataset)
    dst = _by_id(target, dataset)
    problems: list[str] = []
    source_only = sorted(" | ".join(identity) for identity in set(src) - set(dst))
    if source_only != sorted(source_only_expected):
        problems.append(f"{dataset}: unexpected source-only rows {source_only}")
    for identity in sorted(set(src) & set(dst)):
        for field in EXCHANGE_DATASETS[dataset]["columns"]:
            left = src[identity].get(field, "")
            right = dst[identity].get(field, "")
            if left == right:
                continue
            documented = (field_transforms or {}).get(field)
            if documented is not None and (left, right) == documented:
                continue
            problems.append(
                f"{dataset}:{' | '.join(identity)}.{field} = {left!r} -> {right!r}"
            )
    return problems


def _register(
    runtime, dataset: str, project_id: str, identity: str | tuple[str, ...]
) -> dict[str, object]:
    """Read one record straight from the canonical table it was written to.

    The register key is not always the sheet identity: a code dictionary spreads
    over several rows but is one record keyed by ``code_id``, whose values the table
    holds as an ordered list inside that row.
    """
    table = SOURCE_TABLES[dataset]
    fields = REGISTER_KEYS.get(dataset, (EXCHANGE_DATASETS[dataset]["columns"][0],))
    values = (identity,) if isinstance(identity, str) else tuple(identity)
    assert len(values) == len(fields), (dataset, identity)
    where = " AND ".join(f"{field} = ?" for field in fields)
    cursor = runtime.connection.execute(
        f"SELECT * FROM {table} WHERE project_id = ? AND {where}",
        (project_id, *values),
    )
    names = [column[0] for column in cursor.description]
    row = cursor.fetchone()
    assert row is not None, f"{dataset}:{identity} was never stored"
    return dict(zip(names, row))


def _table_counts(runtime, project_id: str) -> dict[str, int]:
    return {
        dataset: int(
            runtime.connection.execute(
                f"SELECT COUNT(*) FROM {table} WHERE project_id = ?", (project_id,)
            ).fetchone()[0]
        )
        for dataset, table in SOURCE_TABLES.items()
    }


def test_workbook_export_writes_every_sheet_and_a_manifest(tmp_path: Path) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        cookie = admin.session_id
        _projects(runtime.app, cookie)
        _create_project(runtime.app, cookie, "wb-only", "Seeded only")
        _seed_entities(runtime, runtime.app, cookie, SRC)
        body = _workbook_bytes(runtime.app, cookie, SRC)
        tables = _table(body)

        assert list(tables) == [*WORKBOOK_SHEET_ORDER, WORKBOOK_MANIFEST_SHEET]
        for dataset in WORKBOOK_IMPORT_ORDER:
            assert tables[dataset][0] == list(EXCHANGE_DATASETS[dataset]["columns"])
        assert tables["project"][0] == list(PROJECT_COLUMNS)
        # An empty register is still a sheet: a missing sheet cannot be told
        # apart from a sheet the writer dropped.
        assert tables["risks"][0] == list(EXCHANGE_DATASETS["risks"]["columns"])
        assert len(tables["risks"][1]) == 2
        # An empty register is still a sheet: a missing sheet cannot be told
        # apart from a sheet the writer dropped. The unseeded project proves it.
        empty_body = _workbook_bytes(runtime.app, cookie, "wb-only")
        empty_tables = _table(empty_body)
        assert empty_tables["risks"][1] == []
        assert sorted(empty_tables) == sorted(tables)
        assert {row[0] for row in tables["project"][1]} == {SRC}

        headers, rows = tables[WORKBOOK_MANIFEST_SHEET]
        assert headers == list(MANIFEST_COLUMNS)
        schema = [row for row in rows if row[0] == "schema"]
        assert len(schema) == 1
        assert schema[0][MANIFEST_COLUMNS.index("name")] == WORKBOOK_SCHEMA_VERSION
        assert "project_revision=" in str(
            schema[0][MANIFEST_COLUMNS.index("note")]
        )
        sheet_rows = {row[1]: row for row in rows if row[0] == "sheet"}
        # The manifest describes the sheets it ships beside, and itself is the
        # last sheet a reader reaches.
        assert sorted(sheet_rows) == sorted(set(tables) - {WORKBOOK_MANIFEST_SHEET})
        for name, entry in sheet_rows.items():
            declared = int(entry[MANIFEST_COLUMNS.index("row_count")])
            assert declared == len(tables[name][1]), name
        unsupported = {
            row[1] for row in rows if row[0] == "unsupported_entity"
        }
        assert unsupported == {gap["entity"] for gap in WORKBOOK_UNEXPORTED_ENTITIES}
        assert {
            row[1]
            for row in rows
            if row[0] == "sheet"
            and row[MANIFEST_COLUMNS.index("importable")] == "true"
        } == set(WORKBOOK_IMPORT_ORDER)
        # Only the project identity row travels without being written; risks is a
        # real dataset and its sheet must say so rather than carry a read-only note.
        for name in ("project",):
            assert (
                sheet_rows[name][MANIFEST_COLUMNS.index("note")]
                == WORKBOOK_READ_ONLY_SHEETS[name]
            ), name
        assert (
            sheet_rows["risks"][MANIFEST_COLUMNS.index("importable")] == "true"
        ), "risks must be published as importable"
        assert (
            sheet_rows["risks"][MANIFEST_COLUMNS.index("note")] in ("", None)
            or "READ_ONLY" not in str(sheet_rows["risks"][MANIFEST_COLUMNS.index("note")])
        ), sheet_rows["risks"]
    finally:
        runtime.close()


def test_workbook_round_trip_between_projects_preserves_every_field(
    tmp_path: Path,
) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        cookie = admin.session_id
        _projects(runtime.app, cookie)
        _seed_entities(runtime, runtime.app, cookie, SRC)
        before_source = _snapshot(runtime.app, cookie, SRC)
        before_target = _table_counts(runtime, DST)
        assert sum(len(rows) for rows in before_source.values()) > 0

        content = _workbook_bytes(runtime.app, cookie, SRC)
        status, preview = _wb_preview(runtime.app, cookie, DST, content)
        assert status == 200, preview
        assert preview["valid"] is True, preview["errors"]
        assert preview["schema_version"] == WORKBOOK_SCHEMA_VERSION
        assert preview["errors"] == []
        entries = {entry["sheet"]: entry for entry in preview["datasets"]}
        assert entries["project"]["importable"] is False
        assert entries["project"]["reason"] == WORKBOOK_READ_ONLY_SHEETS["project"]
        assert entries["manifest"]["reason"] == WORKBOOK_READ_ONLY_SHEETS["manifest"]
        assert any("project:" in warning for warning in preview["warnings"])
        staging = preview["staging"]
        # A preview has no COMMIT: the operator has not confirmed the batch yet.
        assert staging["current_stage"] == "preview"
        assert staging["commit"] is None
        assert staging["upload"]["sheet_count"] == len(preview["datasets"])
        assert staging["validation"]["total_checks"] == preview["row_count"]
        assert staging["validation"]["errors"] == 0
        assert staging["preview"]["total_records"] == preview["accepted"]

        status, applied = _wb_apply(runtime.app, cookie, DST, content, "wb-apply-1")
        assert status == 200, applied
        assert applied["valid"] is True and applied["replayed"] is False
        assert applied["atomic"] is True
        # Only datasets with rows in the fixture should be present in created.
        # Empty datasets (like baselines/roles if not seeded) are skipped.
        expected_datasets = {
            ds for ds in WORKBOOK_IMPORT_ORDER
            if before_source.get(ds)
        }
        assert set(applied["created"]) == expected_datasets
        assert f"WBS-{SRC}" not in applied["created"]["wbs"]
        assert applied["created_count"] == sum(
            len(ids) for ids in applied["created"].values()
        )
        commit = applied["staging"]["commit"]
        assert commit["records_persisted"] == applied["created_count"]
        assert applied["staging"]["results"]["final_status"] == "completed"

        after_target = _table_counts(runtime, DST)
        assert {
            dataset: after_target[dataset] - before_target[dataset]
            for dataset in after_target
        } == {dataset: len(ids) for dataset, ids in applied["created"].items()}

        after_source = _snapshot(runtime.app, cookie, DST)
        problems: list[str] = []
        for dataset in WORKBOOK_IMPORT_ORDER:
            if dataset == "wbs":
                # ``map`` is the documented root handling: the file's root row is
                # not written and its children attach to the target's own root.
                expected_missing = [f"WBS-{SRC}"]
                transforms = {
                    "parent_wbs_id": (f"WBS-{SRC}", f"WBS-{DST}")
                }
            else:
                expected_missing = []
                transforms = None
            problems.extend(
                _diff(
                    before_source[dataset],
                    after_source[dataset],
                    dataset,
                    source_only_expected=expected_missing,
                    field_transforms=transforms,
                )
            )
        assert problems == []

        # The spreadsheet guard is a property of the file, never of the record:
        # the register holds the value the source project held.
        assert _register(runtime, "wbs", DST, "WBS-WB-A")["name"] == "-Site works"
        assert _register(runtime, "resources", DST, "RES-WB-2")["name"] == "=Crew lead"
        assert _register(runtime, "activities", DST, "ACT-WB-2")["name"] == "+Setting out"
        assert _register(runtime, "costs", DST, "EXP-WB-2")["name"] == "-Plant standby"
        assert (
            _register(runtime, "resources", DST, "RES-WB-2")[
                "default_units_per_time"
            ]
            == "0.50"
        )
        assert str(
            _register(runtime, "relationships", DST, "REL-WB-4")["lag_value"]
        ) == "1.5"
        # The constraint register holds the type and the pinned date the source
        # project recorded, not a reformatted or recalculated pair.
        assert (
            _register(runtime, "constraints", DST, "CON-WB-3")["constraint_type"]
            == "MANDATORY_START"
        )
        assert (
            _register(runtime, "constraints", DST, "CON-WB-1")["constraint_date"]
            == "2026-01-06"
        )
        assert _register(runtime, "constraints", DST, "CON-WB-2")["activity_id"] == "ACT-WB-1"
        # All six ConstraintType values are in the fixture, so the sixth row closes
        # the enum instead of leaving one type proved only at the API level.
        assert (
            _register(runtime, "constraints", DST, "CON-WB-6")["constraint_type"]
            == "MANDATORY_FINISH"
        )
        assert (
            _register(runtime, "constraints", DST, "CON-WB-6")["constraint_date"]
            == "2026-01-26"
        )
        # Only the row that hung off the source root is re-parented; the rest of the
        # hierarchy keeps the parent the source project recorded.
        assert _register(runtime, "wbs", DST, "WBS-WB-A")["parent_wbs_id"] == f"WBS-{DST}"
        assert _register(runtime, "wbs", DST, "WBS-WB-B")["parent_wbs_id"] == "WBS-WB-A"

        # A code is one record holding an ordered value list, so the sheet cannot
        # prove itself: read the register and require the order, the case, the NULL
        # description and the GLOBAL/PROJECT split exactly as the source stored them.
        # ADM-004q added a fourth item to each stored value: _payload writes
        # (value_id, value, description, colour) at src/construction_pm/p6_code_repository.py:172,
        # and a value seeded without one carries the default the field declares (:69, applied by
        # normalise_value_colour :109-128). The sheet has to preserve that column, so the round trip
        # is read against the source register as well as against the literal - a fourth column the
        # import invented would agree with the literal and disagree with nothing else.
        disc = json.loads(_register(runtime, "code_definitions", DST, "DISC")["values_json"])
        assert disc == [
            ["VAL-A", "Structural", "Load-bearing scope", CODE_VALUE_COLOUR_DEFAULT],
            ["VAL-B", "Electrical", None, CODE_VALUE_COLOUR_DEFAULT],
            ["VAL-C", "-Earth works", "Escapes the formula guard", CODE_VALUE_COLOUR_DEFAULT],
        ]
        assert disc == json.loads(
            _register(runtime, "code_definitions", SRC, "DISC")["values_json"]
        ), "the workbook changed a stored value's colour on the way between projects"
        # ADM-004p moved a GLOBAL dictionary off the project key: it is one tenant-wide row,
        # stored at the catalogue's sentinel project id with the fixed catalogue revision, which
        # is what lets the destination project's own read find it at all. Before this unit the
        # row was filed under SRC or DST and its GLOBAL label proved nothing - D-731 records
        # that as the before-state. The values, their order, their case and the NULL
        # description are still required exactly as the source stored them.
        zone = _register(runtime, "code_definitions", GLOBAL_CATALOGUE_PROJECT_ID, "ZONE")
        assert json.loads(zone["values_json"]) == [
            ["Z-2", "South", None, CODE_VALUE_COLOUR_DEFAULT],
            ["Z-1", "North", "Northern site", CODE_VALUE_COLOUR_DEFAULT],
        ]
        assert (zone["scope_kind"], zone["scope_key"], zone["subject_area"]) == (
            "GLOBAL", "GLOBAL", "activity",
        )
        assert zone["project_revision"] == GLOBAL_CATALOGUE_REVISION
        # One row for the tenant, not one per project: the workbook applied ZONE to DST and
        # reused the catalogue record SRC created instead of writing a second copy.
        assert runtime.connection.execute(
            "SELECT COUNT(*) FROM p6_code_definition WHERE code_id = ?", ("ZONE",)
        ).fetchone()[0] == 1
        assert (
            _register(runtime, "code_definitions", DST, "DISC")["subject_area"]
            == "Activity"
        )
        assert (
            _register(runtime, "code_definitions", DST, "POOL")["name"]
            == "=Resource pool tag"
        )
        assert json.loads(_register(runtime, "code_definitions", DST, "POOL")[
            "values_json"
        ]) == []
        assert (
            _register(runtime, "code_assignments", DST,
                      ("DISC", "VAL-C", "ACTIVITY", "ACT-WB-1"))["metadata"]
            is None
        )
        assert json.loads(
            _register(runtime, "code_assignments", DST,
                      ("ZONE", "Z-1", "ACTIVITY", "ACT-WB-2"))["metadata"]
        ) == {"source": "p6-import"}

        # Baselines: verify identity, project association, and metadata
        # The source seeded 2 baselines: BL-WB-PRIMARY (PRIMARY) and BL-WB-SECONDARY (SECONDARY)
        assert len(before_source["baselines"]) == 2, "Source must have 2 baselines"
        assert len(after_source["baselines"]) == 2, "Target must have 2 baselines after import"
        
        primary_baseline = _register(runtime, "baselines", DST, "BL-WB-PRIMARY")
        assert primary_baseline["name"] == "Primary Baseline"
        assert primary_baseline["baseline_type"] == "PRIMARY"
        assert primary_baseline["notes"] == "Initial project baseline"
        assert primary_baseline["source_revision"] == 0
        
        secondary_baseline = _register(runtime, "baselines", DST, "BL-WB-SECONDARY")
        assert secondary_baseline["name"] == "Secondary Baseline"
        assert secondary_baseline["baseline_type"] == "SECONDARY"
        assert secondary_baseline["notes"] is None
        
        # Baseline activity values: verify all values and their references
        # The source seeded 3 baseline activity values across 2 baselines
        assert len(before_source["baseline_activity_values"]) == 3, "Source must have 3 baseline activity values"
        assert len(after_source["baseline_activity_values"]) == 3, "Target must have 3 baseline activity values after import"
        
        # Verify PRIMARY baseline has 2 activity values
        primary_activities = [
            row for row in after_source["baseline_activity_values"]
            if row["baseline_id"] == "BL-WB-PRIMARY"
        ]
        assert len(primary_activities) == 2, "PRIMARY baseline must have 2 activity values"
        
        # Verify SECONDARY baseline has 1 activity value
        secondary_activities = [
            row for row in after_source["baseline_activity_values"]
            if row["baseline_id"] == "BL-WB-SECONDARY"
        ]
        assert len(secondary_activities) == 1, "SECONDARY baseline must have 1 activity value"
        
        # Verify specific baseline activity value fields
        primary_act1 = next(
            row for row in primary_activities if row["activity_id"] == "ACT-WB-1"
        )
        assert primary_act1["planned_start"] == "2026-01-10"
        assert primary_act1["planned_finish"] == "2026-01-15"
        assert primary_act1["budgeted_cost"] == "10000.00"
        assert primary_act1["currency"] == "USD"
        assert primary_act1["wbs_id"] == "WBS-WB-A"
        assert primary_act1["earned_value_technique"] == "ACTIVITY_PERCENT_COMPLETE"
        
        # Roles: verify identity and hierarchy
        # The source seeded 3 roles with hierarchy: SUPERINTENDENT → FOREMAN → OPERATOR
        assert len(before_source["roles"]) == 3, "Source must have 3 roles"
        assert len(after_source["roles"]) == 3, "Target must have 3 roles after import"
        
        superintendent = _register(runtime, "roles", DST, "ROLE-WB-SUPERINTENDENT")
        assert superintendent["name"] == "Site Superintendent"
        assert superintendent["description"] == "Overall site management"
        assert superintendent["parent_role_id"] is None
        assert superintendent["calculate_costs_from_units"] == 1
        
        foreman = _register(runtime, "roles", DST, "ROLE-WB-FOREMAN")
        assert foreman["name"] == "General Foreman"
        assert foreman["description"] == "Crew supervision"
        assert foreman["parent_role_id"] == "ROLE-WB-SUPERINTENDENT"
        assert foreman["calculate_costs_from_units"] == 1
        
        operator = _register(runtime, "roles", DST, "ROLE-WB-OPERATOR")
        assert operator["name"] == "Equipment Operator"
        assert operator["description"] is None
        assert operator["parent_role_id"] == "ROLE-WB-FOREMAN"
        assert operator["calculate_costs_from_units"] == 0

        # The source project is untouched by having been exported and imported.
        assert _fingerprints(_snapshot(runtime.app, cookie, SRC)) == _fingerprints(
            before_source
        )

        replay_status, replay = _wb_apply(runtime.app, cookie, DST, content, "wb-apply-1")
        assert replay_status == 200, replay
        assert replay["replayed"] is True
        assert _table_counts(runtime, DST) == after_target

        reuse_status, reuse = _wb_apply(
            runtime.app, cookie, DST, content, "wb-apply-1", policy="reject"
        )
        assert reuse_status == 409, reuse
        assert reuse["code"] == "EXCHANGE_IDEMPOTENCY_KEY_REUSE"

        reexport = _table(_workbook_bytes(runtime.app, cookie, DST))
        extras: dict[str, list[str]] = {}
        for dataset in WORKBOOK_IMPORT_ORDER:
            original = _table(content)[dataset]
            positions = [original[0].index(field) for field in _identity_fields(dataset)]
            imported = {
                " | ".join(str(row[position]) for position in positions)
                for row in original[1]
            }
            written = {
                " | ".join(str(row[position]) for position in positions)
                for row in reexport[dataset][1]
            }
            # Every identity the file brought is still there after the round trip,
            # except the one row whose absence is the documented root mapping.
            expected_gone = {f"WBS-{SRC}"} if dataset == "wbs" else set()
            assert imported - written == expected_gone, (
                dataset,
                sorted(imported - written),
            )
            extras[dataset] = sorted(written - imported)
        # The only surplus rows are the ones the target project owned before the
        # import: its seeded default calendar and its own WBS root.
        assert sorted(name for name, extra in extras.items() if extra) == [
            "calendars",
            "wbs",
        ], extras
        assert extras["wbs"] == [f"WBS-{DST}"]
        assert extras["calendars"], extras
        assert all(
            name.startswith("CUBI-") and name.endswith("-CAL")
            for name in extras["calendars"]
        ), extras
        # Row order is part of a dictionary, and a sheet that re-sorted the values
        # would still compare equal field by field, so the order is asserted on the
        # file the target now exports. A value-less code keeps its one blank row.
        assert reexport["code_definitions"][0] == list(CODE_DEFINITION_COLUMNS)
        assert reexport["code_assignments"][0] == list(CODE_ASSIGNMENT_COLUMNS)
        definition_rows = reexport["code_definitions"][1]
        assert [row[:2] for row in definition_rows if row[0] == "DISC"] == [
            ["DISC", "VAL-A"], ["DISC", "VAL-B"], ["DISC", "VAL-C"],
        ]
        assert [row[:2] for row in definition_rows if row[0] == "ZONE"] == [
            ["ZONE", "Z-2"], ["ZONE", "Z-1"],
        ]
        assert [row[:2] for row in definition_rows if row[0] == "POOL"] == [
            ["POOL", None]
        ]
        assert len(reexport["code_assignments"][1]) == 4
    finally:
        runtime.close()


def _append_sheet_rows(content: bytes, additions: dict) -> bytes:
    """Add operator-edited rows to the named sheets of an exported workbook."""
    from openpyxl import load_workbook

    workbook = load_workbook(io.BytesIO(content))
    try:
        for name, rows in additions.items():
            sheet = workbook[name]
            headers = [str(cell.value) for cell in sheet[1]]
            for values in rows:
                sheet.append([values.get(header, "") for header in headers])
        output = io.BytesIO()
        workbook.save(output)
        return output.getvalue()
    finally:
        workbook.close()


def test_workbook_constraint_rows_refuse_bad_targets_and_trust_pending_ones(
    tmp_path: Path,
) -> None:
    """A constraint sheet is validated against the activities it can point at.

    The refused cases are the ones the write boundary also refuses, so an
    operator sees them as per-row errors in the preview instead of as a batch
    that fails on apply; a row that points at an activity the same file is
    about to create is a legitimate reference and has to survive.
    """
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        cookie = admin.session_id
        _projects(runtime.app, cookie)
        _seed_entities(runtime, runtime.app, cookie, SRC)
        content = _workbook_bytes(runtime.app, cookie, SRC)
        new_tasks = [
            {"activity_id": "ACT-WB-7", "name": "Effort bay",
             "activity_type": "Level of Effort", "status": "Not Started",
             "duration_value": "4", "duration_unit": "working-day",
             "percent_complete": "0", "wbs_id": "WBS-WB-A"},
            {"activity_id": "ACT-WB-8", "name": "Survey run",
             "activity_type": "Task Dependent", "status": "Not Started",
             "duration_value": "2", "duration_unit": "working-day",
             "percent_complete": "0", "wbs_id": "WBS-WB-A"},
        ]
        edited = _append_sheet_rows(
            content,
            {
                "activities": new_tasks,
                # Exported rows occupy 2..7, so each appended row has a known
                # line number to be reported against. The appended ids are a
                # separate family so only the deliberate collision is a collision.
                "constraints": [
                    {"constraint_id": "CON-TST-1", "activity_id": "ACT-WB-7",
                     "constraint_type": "MANDATORY_START", "constraint_date": "2026-02-02"},
                    {"constraint_id": "CON-TST-2", "activity_id": "ACT-WB-8",
                     "constraint_type": "START_NO_EARLIER_THAN", "constraint_date": "2026-02-03"},
                    {"constraint_id": "CON-TST-3", "activity_id": "ACT-NOWHERE",
                     "constraint_type": "MANDATORY_FINISH", "constraint_date": "2026-02-04"},
                    {"constraint_id": "CON-WB-1", "activity_id": "ACT-WB-1",
                     "constraint_type": "START_NO_EARLIER_THAN", "constraint_date": "2026-02-05"},
                    {"constraint_id": "CON-TST-4", "activity_id": "ACT-WB-2",
                     "constraint_type": "MANDATORY_START", "constraint_date": "2026-02-06"},
                    {"constraint_id": "CON-TST-5", "activity_id": "ACT-WB-3",
                     "constraint_type": "Start On", "constraint_date": ""},
                ],
            },
        )

        status, checked = _wb_preview(runtime.app, cookie, DST, edited)
        assert status == 200, checked
        assert checked["valid"] is False
        placed: dict[str, list[tuple[int, str]]] = {}
        for error in checked["errors"]:
            if error["sheet"] != "constraints":
                continue
            placed.setdefault(error["code"], []).append((error["row"], error["field"]))
        assert placed["CONSTRAINT_ACTIVITY_TYPE_UNSUPPORTED:Level of Effort"] == [
            (8, "activity_id")
        ], placed
        assert placed["CONSTRAINT_ACTIVITY_NOT_FOUND"] == [(10, "activity_id")], placed
        assert placed["CONSTRAINT_ID_DUPLICATE_IN_FILE"] == [(11, "constraint_id")], placed
        assert sorted(placed["DUPLICATE_CONSTRAINT_TYPE"]) == [
            (11, "constraint_type"),
            (12, "constraint_type"),
        ], placed
        assert placed["INVALID_CONSTRAINT_TYPE"] == [(13, "constraint_type")], placed
        assert placed["CONSTRAINT_DATE_REQUIRED"] == [(13, "constraint_date")], placed
        # The one well-formed new row is not reported, so the refusals above are
        # about the data and not about the sheet being unreadable.
        assert not [
            error
            for error in checked["errors"]
            if error["sheet"] == "constraints" and error["row"] == 9
        ], checked["errors"]

        before = _table_counts(runtime, DST)
        status, refused = _wb_apply(runtime.app, cookie, DST, edited, "wb-con-1")
        assert status == 400, refused
        assert refused["staging"]["status"] == "blocked"
        assert _table_counts(runtime, DST) == before

        clean = _append_sheet_rows(
            content,
            {"activities": new_tasks[1:], "constraints": [
                {"constraint_id": "CON-TST-2", "activity_id": "ACT-WB-8",
                 "constraint_type": "START_NO_EARLIER_THAN", "constraint_date": "2026-02-03"},
            ]},
        )
        status, applied = _wb_apply(runtime.app, cookie, DST, clean, "wb-con-2")
        assert status == 200, applied
        assert "CON-TST-2" in applied["created"]["constraints"], applied["created"]
        stored = _register(runtime, "constraints", DST, "CON-TST-2")
        assert stored["activity_id"] == "ACT-WB-8"
        assert stored["constraint_date"] == "2026-02-03"
        assert stored["constraint_type"] == "START_NO_EARLIER_THAN"

        problems = _diff(
            _snapshot(runtime.app, cookie, SRC)["constraints"],
            _snapshot(runtime.app, cookie, DST)["constraints"],
            "constraints",
            source_only_expected=[],
        )
        assert problems == [], problems
        # The source project still holds exactly the constraints it started with.
        assert _register(runtime, "constraints", SRC, "CON-WB-1")["constraint_date"] == "2026-01-06"
        assert _table_counts(runtime, SRC)["constraints"] == 6
    finally:
        runtime.close()


def test_workbook_root_policy_decides_the_second_project_root(tmp_path: Path) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        cookie = admin.session_id
        _projects(runtime.app, cookie)
        _seed_entities(runtime, runtime.app, cookie, SRC)
        content = _workbook_bytes(runtime.app, cookie, SRC)
        before = _table_counts(runtime, DST)

        status, rejected = _wb_preview(runtime.app, cookie, DST, content, policy="reject")
        assert status == 200, rejected
        assert rejected["valid"] is False
        root_errors = [
            error
            for error in rejected["errors"]
            if error["code"] == "WBS_ROOT_CONFLICT"
        ]
        assert [error["sheet"] for error in root_errors] == ["wbs"]
        assert root_errors[0]["row"] > 1

        status, refused = _wb_apply(
            runtime.app, cookie, DST, content, "wb-reject-1", policy="reject"
        )
        assert status == 400, refused
        assert refused["rolled_back"] is False
        assert refused["staging"]["status"] == "blocked"
        assert _table_counts(runtime, DST) == before

        edited = _append_activity_on_the_source_root(content, SRC)
        status, mapped = _wb_preview(runtime.app, cookie, DST, edited, policy="map")
        assert status == 200, mapped
        # Mapping the root row does not invent the source root id inside the
        # target, so a row that still points at it is refused rather than
        # silently re-parented or dropped.
        assert mapped["valid"] is False
        assert {"ACTIVITY_WBS_NOT_FOUND", "WBS_PARENT_NOT_FOUND"} & {
            error["code"] for error in mapped["errors"]
        }
        status, blocked = _wb_apply(runtime.app, cookie, DST, edited, "wb-map-1")
        assert status == 400, blocked
        assert _table_counts(runtime, DST) == before
    finally:
        runtime.close()


def _append_activity_on_the_source_root(content: bytes, project_id: str) -> bytes:
    """Simulate the operator adding a row that hangs off the file's WBS root."""
    from openpyxl import load_workbook

    workbook = load_workbook(io.BytesIO(content))
    try:
        sheet = workbook["activities"]
        headers = [cell.value for cell in sheet[1]]
        sheet.append(
            [
                {
                    "activity_id": "ACT-WB-9",
                    "name": "On the source root",
                    "activity_type": "Task Dependent",
                    "status": "Not Started",
                    "duration_value": "1",
                    "duration_unit": "working-day",
                    "percent_complete": "0",
                    "wbs_id": f"WBS-{project_id}",
                }.get(str(header), "")
                for header in headers
            ]
        )
        output = io.BytesIO()
        workbook.save(output)
        return output.getvalue()
    finally:
        workbook.close()


def test_workbook_apply_rolls_back_baselines_and_roles_on_later_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Prove baselines, baseline activity values, and roles roll back on failure.
    
    The workbook import order is: calendars, resources, roles, wbs, udf_definitions,
    activities, udf_values, constraints, code_definitions, code_assignments,
    assignments, costs, relationships, baselines, baseline_activity_values.
    
    This test injects a fault in activities (after roles would be written but before
    baselines) and verifies that all earlier datasets including roles are rolled back.
    """
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        cookie = admin.session_id
        _projects(runtime.app, cookie)
        _seed_entities(runtime, runtime.app, cookie, SRC)
        content = _workbook_bytes(runtime.app, cookie, SRC)
        before = _table_counts(runtime, DST)
        
        # Verify source has roles and baselines
        source_counts = _table_counts(runtime, SRC)
        assert source_counts["roles"] > 0, "Source must have roles to test rollback"
        assert source_counts["baselines"] > 0, "Source must have baselines to test rollback"
        assert source_counts["baseline_activity_values"] > 0, "Source must have baseline activity values"
        
        original = P6ActivityMasterAPI.create
        state = {"fail": True}

        def inject_fault(self, activity, *, auth_context):
            if state["fail"]:
                raise ActivityPersistenceError("ACTIVITY_PERSISTENCE_FAULT")
            return original(self, activity, auth_context=auth_context)

        monkeypatch.setattr(P6ActivityMasterAPI, "create", inject_fault)
        status, failed = _wb_apply(runtime.app, cookie, DST, content, "wb-atomic-baselines-1")
        assert status == 400, failed
        assert failed["rolled_back"] is True
        
        # Verify all datasets rolled back, including roles and baselines
        after_rollback = _table_counts(runtime, DST)
        assert after_rollback == before, (
            f"Rollback failed. Before: {before}, After: {after_rollback}"
        )
        assert after_rollback["roles"] == before["roles"], "Roles not rolled back"
        assert after_rollback["baselines"] == before["baselines"], "Baselines not rolled back"
        assert after_rollback["baseline_activity_values"] == before["baseline_activity_values"], (
            "Baseline activity values not rolled back"
        )
        
        # Retry should succeed
        state["fail"] = False
        status, retry = _wb_apply(runtime.app, cookie, DST, content, "wb-atomic-baselines-1")
        assert status == 200, retry
        assert retry["replayed"] is False
        
        # Verify retry created all datasets including roles and baselines
        after_retry = _table_counts(runtime, DST)
        assert after_retry["roles"] == before["roles"] + len(retry["created"]["roles"]), (
            "Roles not created on retry"
        )
        assert after_retry["baselines"] == before["baselines"] + len(retry["created"]["baselines"]), (
            "Baselines not created on retry"
        )
        assert after_retry["baseline_activity_values"] == before["baseline_activity_values"] + len(
            retry["created"]["baseline_activity_values"]
        ), "Baseline activity values not created on retry"
    finally:
        runtime.close()


def test_workbook_apply_is_atomic_when_a_later_dataset_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        cookie = admin.session_id
        _projects(runtime.app, cookie)
        _seed_entities(runtime, runtime.app, cookie, SRC)
        content = _workbook_bytes(runtime.app, cookie, SRC)
        before = _table_counts(runtime, DST)
        original = P6ActivityMasterAPI.create
        state = {"fail": True}

        def inject_fault(self, activity, *, auth_context):
            if state["fail"]:
                raise ActivityPersistenceError("ACTIVITY_PERSISTENCE_FAULT")
            return original(self, activity, auth_context=auth_context)

        monkeypatch.setattr(P6ActivityMasterAPI, "create", inject_fault)
        status, failed = _wb_apply(runtime.app, cookie, DST, content, "wb-atomic-1")
        assert status == 400, failed
        assert failed["rolled_back"] is True
        assert [error["code"] for error in failed["errors"]] == [
            "ACTIVITY_PERSISTENCE_FAULT"
        ]
        assert _table_counts(runtime, DST) == before
        staging = failed["staging"]
        assert staging["status"] == "rolled_back"
        assert staging["commit"] is None
        assert "ROLLBACK:ACTIVITY_PERSISTENCE_FAULT" in {
            entry["message"] for entry in staging["audit_entries"]
        }
        # Earlier datasets are not left behind as orphans, and the refused
        # attempt does not burn the key the operator will retry with.
        state["fail"] = False
        status, retry = _wb_apply(runtime.app, cookie, DST, content, "wb-atomic-1")
        assert status == 200, retry
        assert retry["replayed"] is False
        assert _table_counts(runtime, DST) != before
        assert _table_counts(runtime, DST)["activities"] == (
            before["activities"] + len(retry["created"]["activities"])
        )
    finally:
        runtime.close()


def test_workbook_upload_refuses_a_read_only_role_and_another_tenant_project(
    tmp_path: Path,
) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        viewer = runtime.sessions.create(DEMO_USERS_BY_ROLE["viewer"])
        newcomer = runtime.sessions.create(DEMO_USERS_BY_ROLE["newcomer"])
        _projects(runtime.app, admin.session_id)
        _seed_entities(runtime, runtime.app, admin.session_id, SRC)
        content = _workbook_bytes(runtime.app, admin.session_id, SRC)

        status, _body, _headers = _workbook(runtime.app, viewer.session_id, SRC)
        assert status == 200
        preview_status, preview = _wb_preview(runtime.app, viewer.session_id, DST, content)
        assert preview_status == 200, preview
        assert preview["valid"] is True

        before = _table_counts(runtime, DST)
        status, refused = _wb_apply(runtime.app, viewer.session_id, DST, content, "wb-viewer")
        assert status == 403, refused
        assert refused["code"] == "EXCHANGE_PERMISSION_DENIED"
        assert _table_counts(runtime, DST) == before

        outsider_status, outsider_body, _ = _workbook(
            runtime.app, newcomer.session_id, SRC
        )
        assert outsider_status == 403, outsider_body[:300]
        foreign_status, foreign = _wb_preview(
            runtime.app, newcomer.session_id, SRC, content
        )
        assert foreign_status == 403, foreign
    finally:
        runtime.close()


def test_workbook_reports_unknown_sheet_and_bad_rows_without_writing(
    tmp_path: Path,
) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        cookie = admin.session_id
        _projects(runtime.app, cookie)
        from openpyxl import Workbook

        workbook = Workbook()
        notes = workbook.active
        notes.title = "notes"
        notes.append(["operator", "2026-01-02"])
        activities = workbook.create_sheet("activities")
        # One value sits past the last header, so the row is not the shape the
        # sheet claims.
        activities.append([*ACTIVITY_COLUMNS, "spare_column"])
        activities.append(
            ["ACT-BAD-1", "Orphan", "Task Dependent", "Not Started", "", "",
             "3", "working-day", "0", "WBS-NOWHERE", "x", "y"]
        )
        output = io.BytesIO()
        workbook.save(output)
        content = output.getvalue()

        status, checked = _wb_preview(runtime.app, cookie, DST, content)
        assert status == 200, checked
        assert checked["valid"] is False
        codes = {error["code"] for error in checked["errors"]}
        assert {
            "WORKBOOK_SHEET_UNKNOWN",
            "EXCHANGE_COLUMN_UNKNOWN",
            "EXCHANGE_ROW_ARITY",
            "ACTIVITY_WBS_NOT_FOUND",
        } <= codes
        # An unknown sheet is not imported, so it is reported as an error rather
        # than presented as a sheet the operator could accept.
        unknown = [
            error for error in checked["errors"] if error["code"] == "WORKBOOK_SHEET_UNKNOWN"
        ]
        assert [error["sheet"] for error in unknown] == ["notes"], unknown
        arity = [
            error for error in checked["errors"] if error["code"] == "EXCHANGE_ROW_ARITY"
        ]
        assert [(error["sheet"], error["row"]) for error in arity] == [("activities", 2)]
        before = _table_counts(runtime, DST)
        status, refused = _wb_apply(runtime.app, cookie, DST, content, "wb-bad-1")
        assert status == 400, refused
        assert refused["staging"]["status"] == "blocked"
        assert refused["staging"]["current_stage"] == "validation"
        assert _table_counts(runtime, DST) == before
        # Nothing was written, so the failed attempt left a run the operator can
        # read back but not an idempotency reservation.
        runs = _request(
            runtime.app,
            "GET",
            f"/api/projects/{DST}/exchange/imports",
            cookie=cookie,
        )[1]
        assert json.loads(runs)["runs"], runs[:400]
    finally:
        runtime.close()


def test_workbook_import_of_an_edited_file_uses_the_dataset_importer(
    tmp_path: Path,
) -> None:
    """The workbook and the standalone dataset upload share one importer."""
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        cookie = admin.session_id
        _projects(runtime.app, cookie)
        _seed_entities(runtime, runtime.app, cookie, SRC)
        from openpyxl import load_workbook

        workbook = load_workbook(io.BytesIO(_workbook_bytes(runtime.app, cookie, SRC)))
        sheet = workbook["resources"]
        sheet.append(
            ["RES-WB-9", "Survey team", "labor", "", "CAL-BASE", "4", "hours",
             "survey@cubi.example", "true"]
        )
        output = io.BytesIO()
        workbook.save(output)
        status, result = _wb_apply(
            runtime.app, cookie, DST, output.getvalue(), "wb-edited-1"
        )
        assert status == 200, result
        assert "RES-WB-9" in result["created"]["resources"]
        target = _by_id(
            _rows(_export(runtime.app, cookie, DST, "resources")), "resources"
        )
        assert set(target) == {("RES-WB-1",), ("RES-WB-2",), ("RES-WB-3",), ("RES-WB-9",)}
        assert target[("RES-WB-9",)]["calendar_id"] == "CAL-BASE"
        assert target[("RES-WB-9",)]["default_units_per_time"] == "4"
        assert "CAL-BASE" in {
            row["calendar_id"]
            for row in _rows(_export(runtime.app, cookie, DST, "calendars"))
        }
    finally:
        runtime.close()


def test_workbook_payloads_over_the_published_bound_are_refused(tmp_path: Path) -> None:
    """One published payload bound covers the workbook routes too.

    The catalogue advertises ``max_import_chars`` and the standalone importer
    enforces it, so the workbook has to refuse an oversized file before any of its
    sheets are decoded rather than after paying for a parse it will not use.
    """
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        cookie = admin.session_id
        _projects(runtime.app, cookie)
        status, body, _ = _request(runtime.app, "GET", f"/api/projects/{SRC}/exchange/datasets", cookie=cookie)
        assert status == 200, body[:300]
        assert _json(body)["max_import_chars"] == MAX_IMPORT_CHARS

        oversized = "U" * (MAX_IMPORT_CHARS + 1)
        before = _table_counts(runtime, DST)
        for path, payload in (
            (
                f"/api/projects/{DST}/exchange/workbook/preview",
                {"content": oversized, "wbs_root_policy": "reject"},
            ),
            (
                f"/api/projects/{DST}/exchange/workbook",
                {
                    "content": oversized,
                    "idempotency_key": "wb-bound",
                    "wbs_root_policy": "reject",
                },
            ),
        ):
            status, body, _ = _request(
                runtime.app, "POST", path, body=payload, cookie=cookie
            )
            assert status == 400, (path, _json(body))
            assert _json(body)["code"] == "EXCHANGE_CONTENT_TOO_LARGE", _json(body)
        assert _table_counts(runtime, DST) == before
    finally:
        runtime.close()


def test_workbook_code_rows_refuse_conflicts_and_dangling_references(
    tmp_path: Path,
) -> None:
    """The code sheets refuse what the register refuses on apply.

    A code dictionary is immutable, so a file that gives one ``code_id`` two
    different names, repeats a value, or points an assignment at a code that
    does not exist cannot be applied without discarding something. The preview
    reports each case as a per-row error and writes nothing.
    """
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        cookie = admin.session_id
        _projects(runtime.app, cookie)
        _seed_entities(runtime, runtime.app, cookie, SRC)
        content = _workbook_bytes(runtime.app, cookie, SRC)
        # Apply the clean file first so the target owns the same dictionaries; a
        # refusal for "already exists" only fires when the register already has
        # the code the file is trying to create.
        status, applied = _wb_apply(runtime.app, cookie, DST, content, "wb-code-seed")
        assert status == 200, applied
        assert applied["valid"] is True
        before = _table_counts(runtime, DST)

        bad = _append_sheet_rows(
            content,
            {
                "code_definitions": [
                    # Same code_id, different name: the register stores one name
                    # per dictionary, so the file cannot be applied as written.
                    {"code_id": "DISC", "value_id": "", "name": "Renamed",
                     "subject_area": "Activity", "scope_kind": "PROJECT",
                     "scope_key": SRC, "value": "", "description": ""},
                    # Same value_id inside one dictionary: the register refuses
                    # the duplicate on apply, so the preview refuses it too.
                    {"code_id": "DISC", "value_id": "VAL-A", "name": "Discipline",
                     "subject_area": "Activity", "scope_kind": "PROJECT",
                     "scope_key": SRC, "value": "Different", "description": ""},
                    # A code_id the tenant already publishes, offered here without the values
                    # it stores: the create-only contract refuses it. ADM-004p filed ZONE on the
                    # catalogue key, so the destination project never owned the row and still
                    # cannot restate it.
                    {"code_id": "ZONE", "value_id": "", "name": "Work zone",
                     "subject_area": "activity", "scope_kind": "GLOBAL",
                     "scope_key": "GLOBAL", "value": "", "description": ""},
                    # A value with no value_id: the register cannot store it, so
                    # the sheet refuses it instead of guessing.
                    {"code_id": "DISC", "value_id": "", "name": "Discipline",
                     "subject_area": "Activity", "scope_kind": "PROJECT",
                     "scope_key": SRC, "value": "Ghost", "description": ""},
                    # A value-less row beside value rows: the register cannot
                    # tell which is authoritative, so the file is refused.
                    {"code_id": "ZONE", "value_id": "", "name": "Work zone",
                     "subject_area": "activity", "scope_kind": "GLOBAL",
                     "scope_key": "GLOBAL", "value": "", "description": ""},
                ],
                "code_assignments": [
                    # An assignment pointing at a code the project does not own.
                    {"code_id": "MISSING", "value_id": "V1",
                     "owner_type": "ACTIVITY", "owner_id": "ACT-WB-1",
                     "metadata": ""},
                    # A value that does not belong to the code the row names.
                    {"code_id": "DISC", "value_id": "NOPE",
                     "owner_type": "ACTIVITY", "owner_id": "ACT-WB-1",
                     "metadata": ""},
                    # An owner the project does not have.
                    {"code_id": "DISC", "value_id": "VAL-A",
                     "owner_type": "ACTIVITY", "owner_id": "ACT-NOPE",
                     "metadata": ""},
                    # A duplicate of a row already in the file.
                    {"code_id": "DISC", "value_id": "VAL-A",
                     "owner_type": "ACTIVITY", "owner_id": "ACT-WB-1",
                     "metadata": ""},
                ],
            },
        )

        status, preview = _wb_preview(runtime.app, cookie, DST, bad)
        assert status == 200, preview
        assert preview["valid"] is False
        codes = {
            entry["sheet"]: entry
            for entry in preview["datasets"]
            if entry["sheet"] in ("code_definitions", "code_assignments")
        }
        definition_errors = [
            err["code"] for err in codes["code_definitions"]["errors"]
        ]
        assignment_errors = [
            err["code"] for err in codes["code_assignments"]["errors"]
        ]
        assert "CODE_DEFINITION_CONFLICT_IN_FILE" in definition_errors
        assert "DUPLICATE_CODE_VALUE" in definition_errors
        assert "CODE_ALREADY_EXISTS" in definition_errors
        assert "CODE_VALUE_ID_REQUIRED" in definition_errors
        assert "CODE_DEFINITION_MIXED_ROWS" in definition_errors
        assert "CODE_ASSIGNMENT_CODE_NOT_FOUND" in assignment_errors
        assert "CODE_ASSIGNMENT_VALUE_NOT_FOUND" in assignment_errors
        assert "CODE_ASSIGNMENT_OWNER_NOT_FOUND" in assignment_errors
        assert "CODE_ASSIGNMENT_DUPLICATE_IN_FILE" in assignment_errors

        status, applied = _wb_apply(runtime.app, cookie, DST, bad, "wb-code-refuse")
        assert status == 400, applied
        assert applied["valid"] is False
        assert applied["staging"]["status"] == "blocked"
        # The apply never reached commit, so the failed batch wrote nothing; the
        # tables stay exactly where the earlier clean apply left them.
        assert _table_counts(runtime, DST) == before
    finally:
        runtime.close()


def test_workbook_risks_round_trip_field_by_field(tmp_path: Path) -> None:
    """The risks sheet must restore every field, not only the ones a list shows.

    The source risks are written through the canonical risk routes, so the
    comparison is against records the product already trusted rather than
    against a copy of its own output. The fixture carries one minimal risk and
    one with every optional field, a derived score/exposure pair and a closed
    status with its required closure note.
    """
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        cookie = admin.session_id
        _projects(runtime.app, cookie)
        _seed_risks(runtime.app, cookie, SRC)
        source_rows = _rows(_export(runtime.app, cookie, SRC, "risks"))
        assert [row["risk_id"] for row in source_rows] == ["RISK-WB-1", "RISK-WB-2"]
        assert source_rows[1]["description"] == "انجماد طراحی عقب می‌افتد."
        assert source_rows[1]["closure_note"]

        content = _workbook_bytes(runtime.app, cookie, SRC)
        tables = _table(content)
        assert tables["risks"][0] == list(RISK_COLUMNS)
        assert len(tables["risks"][1]) == 2

        status, preview = _wb_preview(runtime.app, cookie, DST, content)
        assert status == 200, preview
        assert preview["valid"] is True, preview["errors"]
        entries = {entry["sheet"]: entry for entry in preview["datasets"]}
        assert entries["risks"]["importable"] is True
        assert entries["risks"]["accepted"] == 2

        status, applied = _wb_apply(runtime.app, cookie, DST, content, "wb-risk-apply")
        assert status == 200, applied
        assert applied["created"].get("risks") == ["RISK-WB-1", "RISK-WB-2"]

        target_rows = _rows(_export(runtime.app, cookie, DST, "risks"))
        assert target_rows == source_rows
    finally:
        runtime.close()


def test_workbook_risk_import_refuses_inconsistent_rows(tmp_path: Path) -> None:
    """Every rule the risk model enforces is reported against the row before apply."""
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        cookie = admin.session_id
        _projects(runtime.app, cookie)
        bad = _csv(
            [
                {"risk_id": "R-BAD-RATING", "title": "Rating", "description": "",
                 "category": "technical", "status": "open",
                 "probability": "9", "impact": "3", "score": "27", "exposure": "",
                 "owner": "A", "response_strategy": "mitigate",
                 "date_identified": "2026-01-02"},
                {"risk_id": "R-BAD-CATEGORY", "title": "Category", "description": "",
                 "category": "bogus", "status": "open",
                 "probability": "2", "impact": "3", "score": "6", "exposure": "",
                 "owner": "A", "response_strategy": "mitigate",
                 "date_identified": "2026-01-02"},
                {"risk_id": "R-BAD-CLOSURE", "title": "Closure", "description": "",
                 "category": "cost", "status": "closed",
                 "probability": "1", "impact": "1", "score": "1", "exposure": "",
                 "owner": "A", "response_strategy": "accept",
                 "date_identified": "2026-01-02"},
                {"risk_id": "R-BAD-SCORE", "title": "Score", "description": "",
                 "category": "quality", "status": "open",
                 "probability": "2", "impact": "3", "score": "7", "exposure": "",
                 "owner": "A", "response_strategy": "transfer",
                 "date_identified": "2026-01-02"},
                {"risk_id": "R-BAD-DATE-ORDER", "title": "Dates", "description": "",
                 "category": "safety", "status": "monitoring",
                 "probability": "2", "impact": "2", "score": "4", "exposure": "",
                 "owner": "A", "response_strategy": "escalate",
                 "date_identified": "2026-02-01", "response_due_date": "2026-01-01"},
            ],
            RISK_COLUMNS,
        )
        report = _preview(runtime.app, cookie, SRC, "risks", bad)
        assert report["valid"] is False
        codes = {(error["row"], error["code"]) for error in report["errors"]}
        rows = {error["row"] for error in report["errors"]}
        expected = {
            "INVALID_RISK_PROBABILITY",
            "INVALID_RISK_CATEGORY",
            "RISK_CLOSURE_NOTE_REQUIRED",
            "INVALID_RISK_SCORE",
            "RISK_DATE_ORDER_INVALID",
        }
        assert expected <= {code for _, code in codes}, codes
        assert report["accepted"] == 0
        assert report["rejected"] == 5
        assert rows == {2, 3, 4, 5, 6}

        status, applied = _apply(runtime.app, cookie, SRC, "risks", bad, "wb-risk-refuse")
        assert status == 400, applied
        assert applied["valid"] is False
        assert _table_counts(runtime, SRC)["risks"] == 0
    finally:
        runtime.close()


def test_workbook_risk_replay_is_idempotent_and_self_import_is_refused(
    tmp_path: Path,
) -> None:
    """Replaying the same workbook writes nothing; re-importing as a new batch is refused."""
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        cookie = admin.session_id
        _projects(runtime.app, cookie)
        _seed_risks(runtime.app, cookie, SRC)
        content = _workbook_bytes(runtime.app, cookie, SRC)

        status, first = _wb_apply(runtime.app, cookie, DST, content, "wb-risk-replay")
        assert status == 200, first
        assert first["replayed"] is False
        after_first = _rows(_export(runtime.app, cookie, DST, "risks"))

        status, replay = _wb_apply(runtime.app, cookie, DST, content, "wb-risk-replay")
        assert status == 200, replay
        assert replay["replayed"] is True
        # A replay echoes the original batch; it writes nothing new.
        assert replay["created_count"] == first["created_count"]
        assert _rows(_export(runtime.app, cookie, DST, "risks")) == after_first

        status, refused = _wb_apply(runtime.app, cookie, DST, content, "wb-risk-replay-2")
        assert status == 400, refused
        assert refused["valid"] is False
        risk_refusals = [
            error for error in refused["errors"]
            if error.get("sheet") == "risks" and error["code"] == "RISK_ALREADY_EXISTS"
        ]
        assert sorted(error["field"] for error in risk_refusals) == ["risk_id", "risk_id"]
        assert sorted(error["row"] for error in risk_refusals) == [2, 3]
        assert _rows(_export(runtime.app, cookie, DST, "risks")) == after_first
    finally:
        runtime.close()
