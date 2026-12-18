from __future__ import annotations

"""Durable storage for the two things Top-Down Estimation keeps between sessions.

Help, Ch.11 "Performing top-down estimations using prior experience (P6 Professional Only)":

    "To perform top-down estimations, you must first assign estimation weights to WBS
    elements and activities."  (printed "Page 27 of 31")

    "Click Save As to save the estimate without applying it. Type a name and any assumptions
    and notes about the estimate, then click Save."  (printed "Page 28 of 31")

    "History: Click to view detailed information about and/or apply a previously saved
    top-down estimate."  (printed "Page 177 of 187")

So the register holds exactly those two relations:

* ``top_down_estimation_weight`` — one estimated weight per (WBS element | activity), the
  input the distribution arithmetic reads ("using assigned weights", printed "Page 27 of 31",
  and "using the estimated weights assigned to the project's WBS elements", printed "Page 29
  of 31").
* ``top_down_estimation_record`` — one saved estimate, carrying the fields of all three
  History tabs: General ("Estimate Name, Method, WBS, Resource, Total Activities, Date",
  printed "Page 73 of 187"), Detail ("Units, Adjustment, Adjusted Units" plus the
  function-point Details section, printed "Page 54 of 187"), and Assumptions & Notes (printed
  "Page 23 of 187").

Why a register instead of two more columns on the master records: Ch.14 "More information
about removed fields" says v26 removed Estimated Weight from the Columns dialog box (printed
"Page 103 of 187"), so the weight has no documented activity-column surface in this release,
while Ch.11 still requires it as the input to the estimate. ``activity_master`` and
``wbs_master`` are also rebuilt by every scheduling path, and an estimation concern that no
other module reads belongs in its own relation: the dialog is its only writer and the
estimation engine its only reader. Numbers are stored as canonical ``Decimal`` text so a
weight or an estimate reads back exactly as it was entered, and the row is decoded from its
own columns rather than from a JSON blob.
"""

import json
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Iterable, Protocol, Sequence

from .top_down_estimation import (
    METHOD_FUNCTION_POINT,
    P6_TOP_DOWN_ESTIMATION_CONTRACT,
    EstimateRecord,
    FunctionPointEstimation,
    TopDownEstimate,
    quantize_units,
)

WEIGHT_SCOPE_WBS = "wbs"
WEIGHT_SCOPE_ACTIVITY = "activity"
WEIGHT_SCOPES: tuple[str, ...] = (WEIGHT_SCOPE_WBS, WEIGHT_SCOPE_ACTIVITY)

WEIGHT_SCOPE_LABELS: dict[str, tuple[str, str]] = {
    WEIGHT_SCOPE_WBS: ("WBS", "عنصر WBS"),
    WEIGHT_SCOPE_ACTIVITY: ("Activity", "فعالیت"),
}

TOP_DOWN_ESTIMATION_TABLES = ("top_down_estimation_weight", "top_down_estimation_record")


class TopDownEstimationPersistenceError(ValueError):
    """Raised when a weight or a saved estimate cannot be stored or read back."""

    def __init__(self, code: str, detail: dict[str, Any] | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.detail: dict[str, Any] = dict(detail or {})

    def as_dict(self) -> dict[str, Any]:
        return {"code": self.code, **self.detail}


def _text(field: str, value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise TopDownEstimationPersistenceError(f"INVALID_{field}")
    return value.strip()


def _decimal(field: str, value: Any, *, minimum: Decimal | None = None) -> Decimal:
    if isinstance(value, bool) or value is None:
        raise TopDownEstimationPersistenceError(f"INVALID_{field}")
    try:
        result = value if isinstance(value, Decimal) else Decimal(str(value).strip())
    except Exception as exc:  # noqa: BLE001 - a non-numeric weight is a bad request
        raise TopDownEstimationPersistenceError(f"INVALID_{field}") from exc
    if not result.is_finite():
        raise TopDownEstimationPersistenceError(f"INVALID_{field}")
    if minimum is not None and result < minimum:
        raise TopDownEstimationPersistenceError(f"INVALID_{field}")
    return result


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class _Scope:
    """The tenant/project pair a stored estimate belongs to.

    ``BackendScope`` also carries a project revision, which is a live scheduling concern; a
    saved estimate has to outlive the revision it was made on, so the register records only
    the identity it needs to be found again.
    """

    tenant_id: str
    project_id: str


@dataclass(frozen=True)
class EstimationWeight:
    """The estimated weight assigned to one WBS element or one activity."""

    tenant_id: str
    project_id: str
    scope_kind: str
    scope_id: str
    weight: Decimal
    updated_at: str = ""
    contract_version: str = P6_TOP_DOWN_ESTIMATION_CONTRACT

    def validate(self) -> None:
        _text("TENANT_ID", self.tenant_id)
        _text("PROJECT_ID", self.project_id)
        if self.scope_kind not in WEIGHT_SCOPES:
            raise TopDownEstimationPersistenceError("INVALID_WEIGHT_SCOPE_KIND")
        _text("SCOPE_ID", self.scope_id)
        # Help gives weights as relative quantities ("in relation to other WBS elements"), so
        # a negative share is meaningless. Zero is a legitimate answer — it takes no share —
        # and a scope whose only members are all zero is refused by the engine as
        # WEIGHT_TOTAL_ZERO rather than silently inventing a distribution.
        _decimal("WEIGHT", self.weight, minimum=Decimal("0"))

    def as_row(self) -> dict[str, Any]:
        self.validate()
        return {
            "scope_kind": self.scope_kind,
            "scope_kind_label_en": WEIGHT_SCOPE_LABELS[self.scope_kind][0],
            "scope_kind_label_fa": WEIGHT_SCOPE_LABELS[self.scope_kind][1],
            "scope_id": self.scope_id,
            "weight": str(self.weight),
            "updated_at": self.updated_at,
        }


# -- the relations, described once -------------------------------------------

WEIGHT_COLUMNS: tuple[str, ...] = (
    "tenant_id",
    "project_id",
    "scope_kind",
    "scope_id",
    "weight",
    "updated_at",
    "contract_version",
)

# One order for the DDL, the INSERT, the SELECT and the decoder. ``_record_from_row`` reads
# these positions, so a column added here has to be added there too — the parity test walks
# this tuple against the live table to prove they cannot drift.
RECORD_COLUMNS: tuple[str, ...] = (
    "tenant_id",
    "project_id",
    "estimation_id",
    "name",
    "method",
    "resource_class",
    "resource_id",
    "wbs_id",
    "units",
    "adjustment_percent",
    "adjusted_units",
    "total_activities",
    "ufp",
    "tdi",
    "average_productivity",
    "value_adjustment_factor",
    "final_adjusted_function_points",
    "created_at",
    "assumptions",
    "notes",
    "applied_at",
    "apply_count",
    "plan_json",
    "contract_version",
)

_WEIGHT_DDL = """CREATE TABLE IF NOT EXISTS top_down_estimation_weight (
    tenant_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    scope_kind TEXT NOT NULL,
    scope_id TEXT NOT NULL,
    weight TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    contract_version TEXT NOT NULL,
    PRIMARY KEY (tenant_id, project_id, scope_kind, scope_id)
)"""

_RECORD_DDL = """CREATE TABLE IF NOT EXISTS top_down_estimation_record (
    tenant_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    estimation_id TEXT NOT NULL,
    name TEXT NOT NULL,
    method TEXT NOT NULL,
    resource_class TEXT NOT NULL,
    resource_id TEXT,
    wbs_id TEXT NOT NULL,
    units TEXT NOT NULL,
    adjustment_percent TEXT,
    adjusted_units TEXT NOT NULL,
    total_activities BIGINT NOT NULL,
    ufp TEXT,
    tdi BIGINT,
    average_productivity TEXT,
    value_adjustment_factor TEXT,
    final_adjusted_function_points TEXT,
    created_at TEXT NOT NULL,
    assumptions TEXT NOT NULL,
    notes TEXT NOT NULL,
    applied_at TEXT,
    apply_count BIGINT NOT NULL,
    plan_json TEXT NOT NULL,
    contract_version TEXT NOT NULL,
    PRIMARY KEY (tenant_id, project_id, estimation_id)
)"""

# The function-point numbers are columns rather than blob keys so a deployed database can
# answer "which saved estimates used function points" without JSON, and so the Detail tab's
# "This section is blank for estimates that use the Prior Experience method" (printed
# "Page 54 of 187") is visible as NULL in the register itself.
_WEIGHT_SELECT = (
    "SELECT tenant_id, project_id, scope_kind, scope_id, weight, updated_at, contract_version "
    "FROM top_down_estimation_weight WHERE "
)

_RECORD_SELECT = "SELECT " + ", ".join(RECORD_COLUMNS) + " FROM top_down_estimation_record WHERE "


def _weight_from_row(row: Sequence[Any]) -> EstimationWeight:
    return EstimationWeight(
        tenant_id=str(row[0]),
        project_id=str(row[1]),
        scope_kind=str(row[2]),
        scope_id=str(row[3]),
        weight=Decimal(str(row[4])),
        updated_at=str(row[5]),
        contract_version=str(row[6]),
    )


def _optional_decimal(row: Sequence[Any], index: int) -> str | None:
    value = row[index]
    return None if value is None or str(value) == "" else str(value)


def _record_from_row(row: Sequence[Any]) -> EstimateRecord:
    """Rebuild one saved estimate from its own columns, in :data:`RECORD_COLUMNS` order."""

    raw_adjustment = _optional_decimal(row, 9)
    function_points = None
    if (
        str(row[4]) == METHOD_FUNCTION_POINT
        and row[12] is not None
        and row[13] is not None
        and row[14] is not None
    ):
        function_points = FunctionPointEstimation(
            ufp=Decimal(str(row[12])),
            tdi=int(row[13]),
            average_productivity=Decimal(str(row[14])),
        )
    estimate = TopDownEstimate(
        resource_class=str(row[5]),
        method=str(row[4]),
        wbs_id=str(row[7]),
        units=Decimal(str(row[8])),
        resource_id=None if row[6] is None else str(row[6]),
        adjustment_percent=None if raw_adjustment is None else Decimal(raw_adjustment),
        function_points=function_points,
    )
    plan = json.loads(str(row[22])) if row[22] else {}
    return EstimateRecord(
        estimation_id=str(row[2]),
        scope=_Scope(tenant_id=str(row[0]), project_id=str(row[1])),
        name=str(row[3]),
        estimate=estimate,
        adjusted_units=Decimal(str(row[10])),
        total_activities=int(row[11]),
        created_at=str(row[17]),
        assumptions=str(row[18] or ""),
        notes=str(row[19] or ""),
        applied_at=None if row[20] is None else str(row[20]),
        apply_count=int(row[21] or 0),
        plan=plan,
    )


def _record_values(record: EstimateRecord) -> tuple[Any, ...]:
    """One tuple in :data:`RECORD_COLUMNS` order, shared by both backends."""

    record.validate()
    points = record.estimate.function_points
    fp_used = record.estimate.method == METHOD_FUNCTION_POINT and points is not None
    return (
        record.scope.tenant_id,
        record.scope.project_id,
        record.estimation_id,
        record.name.strip(),
        record.estimate.method,
        record.estimate.resource_class,
        record.estimate.resource_id,
        record.estimate.wbs_id,
        str(record.estimate.declared_units),
        None
        if record.estimate.adjustment_percent is None
        else str(record.estimate.adjustment_percent),
        str(record.adjusted_units),
        int(record.total_activities),
        None if not fp_used else str(points.ufp),
        None if not fp_used else int(points.tdi),
        None if not fp_used else str(points.average_productivity),
        None if not fp_used else str(quantize_units(points.value_adjustment_factor)),
        None if not fp_used else str(points.final_adjusted_function_points()),
        record.created_at,
        record.assumptions,
        record.notes,
        record.applied_at,
        int(record.apply_count),
        json.dumps(dict(record.plan or {}), sort_keys=True, separators=(",", ":")),
        P6_TOP_DOWN_ESTIMATION_CONTRACT,
    )


def _insert_sql(table: str, columns: Sequence[str], placeholder: str, updates: Sequence[str]) -> str:
    key = "tenant_id, project_id, estimation_id" if table.endswith("record") else (
        "tenant_id, project_id, scope_kind, scope_id"
    )
    set_clause = ", ".join(f"{column}=excluded.{column}" for column in updates)
    return (
        f"INSERT INTO {table} ({', '.join(columns)}) VALUES "
        f"({', '.join([placeholder] * len(columns))}) "
        f"ON CONFLICT({key}) DO UPDATE SET {set_clause}"
    )


def _filter_records(
    rows: list[EstimateRecord],
    *,
    wbs_id: str | None,
    method: str | None,
    limit: int,
) -> list[EstimateRecord]:
    if wbs_id:
        rows = [row for row in rows if row.wbs_id == wbs_id]
    if method:
        rows = [row for row in rows if row.method == method]
    # Help's History list is newest-first by the Date column (printed "Page 73 of 187").
    rows.sort(key=lambda row: (row.created_at, row.estimation_id), reverse=True)
    return rows[: max(int(limit), 1)]


class TopDownEstimationRegister(Protocol):
    """What :mod:`construction_pm.top_down_estimation_application` needs to persist."""

    def weights(self, tenant_id: str, project_id: str) -> list[EstimationWeight]: ...

    def get_weight(
        self, tenant_id: str, project_id: str, scope_kind: str, scope_id: str
    ) -> EstimationWeight | None: ...

    def put_weight(self, weight: EstimationWeight) -> EstimationWeight: ...

    def put_weights(self, weights: Iterable[EstimationWeight]) -> list[EstimationWeight]: ...

    def delete_weight(
        self, tenant_id: str, project_id: str, scope_kind: str, scope_id: str
    ) -> bool: ...

    def records(
        self,
        tenant_id: str,
        project_id: str,
        *,
        wbs_id: str | None = None,
        method: str | None = None,
        limit: int = 50,
    ) -> list[EstimateRecord]: ...

    def record(
        self, tenant_id: str, project_id: str, estimation_id: str
    ) -> EstimateRecord | None: ...

    def save_record(self, record: EstimateRecord) -> EstimateRecord: ...

    def mark_applied(
        self,
        tenant_id: str,
        project_id: str,
        estimation_id: str,
        *,
        applied_at: str | None = None,
    ) -> EstimateRecord | None: ...


class InMemoryTopDownEstimationRegister:
    """The contract without a database, for services and tests."""

    def __init__(self) -> None:
        self._weights: dict[tuple[str, str, str, str], EstimationWeight] = {}
        self._records: dict[tuple[str, str, str], EstimateRecord] = {}

    def weights(self, tenant_id: str, project_id: str) -> list[EstimationWeight]:
        return sorted(
            (
                weight
                for key, weight in self._weights.items()
                if key[0] == tenant_id and key[1] == project_id
            ),
            key=lambda weight: (weight.scope_kind, weight.scope_id),
        )

    def get_weight(
        self, tenant_id: str, project_id: str, scope_kind: str, scope_id: str
    ) -> EstimationWeight | None:
        return self._weights.get((tenant_id, project_id, scope_kind, scope_id))

    def put_weight(self, weight: EstimationWeight) -> EstimationWeight:
        weight.validate()
        stored = EstimationWeight(
            tenant_id=weight.tenant_id,
            project_id=weight.project_id,
            scope_kind=weight.scope_kind,
            scope_id=weight.scope_id,
            weight=weight.weight,
            updated_at=weight.updated_at or _now(),
        )
        self._weights[(stored.tenant_id, stored.project_id, stored.scope_kind, stored.scope_id)] = stored
        return stored

    def put_weights(self, weights: Iterable[EstimationWeight]) -> list[EstimationWeight]:
        return [self.put_weight(weight) for weight in weights]

    def delete_weight(
        self, tenant_id: str, project_id: str, scope_kind: str, scope_id: str
    ) -> bool:
        return self._weights.pop((tenant_id, project_id, scope_kind, scope_id), None) is not None

    def records(
        self,
        tenant_id: str,
        project_id: str,
        *,
        wbs_id: str | None = None,
        method: str | None = None,
        limit: int = 50,
    ) -> list[EstimateRecord]:
        rows = [
            record
            for (tenant, project, _), record in self._records.items()
            if tenant == tenant_id and project == project_id
        ]
        return _filter_records(rows, wbs_id=wbs_id, method=method, limit=limit)

    def record(
        self, tenant_id: str, project_id: str, estimation_id: str
    ) -> EstimateRecord | None:
        return self._records.get((tenant_id, project_id, estimation_id))

    def save_record(self, record: EstimateRecord) -> EstimateRecord:
        record.validate()
        self._records[(record.scope.tenant_id, record.scope.project_id, record.estimation_id)] = record
        return record

    def mark_applied(
        self,
        tenant_id: str,
        project_id: str,
        estimation_id: str,
        *,
        applied_at: str | None = None,
    ) -> EstimateRecord | None:
        record = self.record(tenant_id, project_id, estimation_id)
        if record is None:
            return None
        updated = replace(record, applied_at=applied_at or _now(), apply_count=record.apply_count + 1)
        self._records[(tenant_id, project_id, estimation_id)] = updated
        return updated


class SQLiteTopDownEstimationRegister:
    """The register over one SQLite connection (preview runtime, tests, stdio connector)."""

    def __init__(self, connection: Any) -> None:
        self.connection = connection
        self.connection.execute(_WEIGHT_DDL)
        self.connection.execute(_RECORD_DDL)

    # -- weights ----------------------------------------------------------

    def weights(self, tenant_id: str, project_id: str) -> list[EstimationWeight]:
        rows = self.connection.execute(
            _WEIGHT_SELECT + "tenant_id=? AND project_id=? ORDER BY scope_kind, scope_id",
            (tenant_id, project_id),
        ).fetchall()
        return [_weight_from_row(row) for row in rows]

    def get_weight(
        self, tenant_id: str, project_id: str, scope_kind: str, scope_id: str
    ) -> EstimationWeight | None:
        row = self.connection.execute(
            _WEIGHT_SELECT + "tenant_id=? AND project_id=? AND scope_kind=? AND scope_id=?",
            (tenant_id, project_id, scope_kind, scope_id),
        ).fetchone()
        return None if row is None else _weight_from_row(row)

    def put_weight(self, weight: EstimationWeight) -> EstimationWeight:
        weight.validate()
        stamp = weight.updated_at or _now()
        stored = EstimationWeight(
            tenant_id=weight.tenant_id,
            project_id=weight.project_id,
            scope_kind=weight.scope_kind,
            scope_id=weight.scope_id,
            weight=weight.weight,
            updated_at=stamp,
        )
        self.connection.execute(
            _insert_sql(
                "top_down_estimation_weight", WEIGHT_COLUMNS, "?", WEIGHT_COLUMNS[4:]
            ),
            (
                stored.tenant_id,
                stored.project_id,
                stored.scope_kind,
                stored.scope_id,
                str(stored.weight),
                stored.updated_at,
                stored.contract_version,
            ),
        )
        return stored

    def put_weights(self, weights: Iterable[EstimationWeight]) -> list[EstimationWeight]:
        return [self.put_weight(weight) for weight in weights]

    def delete_weight(
        self, tenant_id: str, project_id: str, scope_kind: str, scope_id: str
    ) -> bool:
        cursor = self.connection.execute(
            "DELETE FROM top_down_estimation_weight "
            "WHERE tenant_id=? AND project_id=? AND scope_kind=? AND scope_id=?",
            (tenant_id, project_id, scope_kind, scope_id),
        )
        return int(getattr(cursor, "rowcount", 0) or 0) > 0

    # -- saved estimates --------------------------------------------------

    def records(
        self,
        tenant_id: str,
        project_id: str,
        *,
        wbs_id: str | None = None,
        method: str | None = None,
        limit: int = 50,
    ) -> list[EstimateRecord]:
        rows = self.connection.execute(
            _RECORD_SELECT + "tenant_id=? AND project_id=?",
            (tenant_id, project_id),
        ).fetchall()
        return _filter_records(
            [_record_from_row(row) for row in rows], wbs_id=wbs_id, method=method, limit=limit
        )

    def record(
        self, tenant_id: str, project_id: str, estimation_id: str
    ) -> EstimateRecord | None:
        row = self.connection.execute(
            _RECORD_SELECT + "tenant_id=? AND project_id=? AND estimation_id=?",
            (tenant_id, project_id, estimation_id),
        ).fetchone()
        return None if row is None else _record_from_row(row)

    def save_record(self, record: EstimateRecord) -> EstimateRecord:
        self.connection.execute(
            _insert_sql("top_down_estimation_record", RECORD_COLUMNS, "?", RECORD_COLUMNS[3:]),
            _record_values(record),
        )
        return record

    def mark_applied(
        self,
        tenant_id: str,
        project_id: str,
        estimation_id: str,
        *,
        applied_at: str | None = None,
    ) -> EstimateRecord | None:
        record = self.record(tenant_id, project_id, estimation_id)
        if record is None:
            return None
        self.connection.execute(
            "UPDATE top_down_estimation_record SET applied_at=?, apply_count=? "
            "WHERE tenant_id=? AND project_id=? AND estimation_id=?",
            (applied_at or _now(), record.apply_count + 1, tenant_id, project_id, estimation_id),
        )
        return self.record(tenant_id, project_id, estimation_id)


class PostgresTopDownEstimationRegister:
    """The same two relations on a deployed Postgres database.

    ``__init__`` deliberately holds only the connection: on the production runtime that
    object is the request-scoped proxy, so a statement issued while ``get_runtime()`` is
    still composing the WSGI app raises ``REQUEST_CONNECTION_MISSING`` and takes every route
    down. Migration step 64 calls :meth:`initialize`, the way steps 54, 60 and 61 call their
    registers'. The DDL text is shared with SQLite, which both engines accept (TEXT and
    BIGINT are valid in both), so the deployed table and the preview table have the same
    columns rather than two dialects that drift.
    """

    _SCHEMA_LOCK = "cubi-top-down-estimation-schema-v1"

    def __init__(self, connection: Any) -> None:
        self.connection = connection

    def initialize(self) -> None:
        # Two instances booting against an empty schema can both reach
        # ``CREATE TABLE IF NOT EXISTS`` and one receives a duplicate-object error, so the
        # cold-start is serialized the way the change-claim register serializes its own.
        self.connection.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
            (self._SCHEMA_LOCK,),
        )
        self.connection.execute(_WEIGHT_DDL)
        self.connection.execute(_RECORD_DDL)

    def weights(self, tenant_id: str, project_id: str) -> list[EstimationWeight]:
        rows = self.connection.execute(
            _WEIGHT_SELECT + "tenant_id=%s AND project_id=%s ORDER BY scope_kind, scope_id",
            (tenant_id, project_id),
        ).fetchall()
        return [_weight_from_row(row) for row in rows]

    def get_weight(
        self, tenant_id: str, project_id: str, scope_kind: str, scope_id: str
    ) -> EstimationWeight | None:
        row = self.connection.execute(
            _WEIGHT_SELECT + "tenant_id=%s AND project_id=%s AND scope_kind=%s AND scope_id=%s",
            (tenant_id, project_id, scope_kind, scope_id),
        ).fetchone()
        return None if row is None else _weight_from_row(row)

    def put_weight(self, weight: EstimationWeight) -> EstimationWeight:
        weight.validate()
        stamp = weight.updated_at or _now()
        stored = EstimationWeight(
            tenant_id=weight.tenant_id,
            project_id=weight.project_id,
            scope_kind=weight.scope_kind,
            scope_id=weight.scope_id,
            weight=weight.weight,
            updated_at=stamp,
        )
        self.connection.execute(
            _insert_sql(
                "top_down_estimation_weight", WEIGHT_COLUMNS, "%s", WEIGHT_COLUMNS[4:]
            ),
            (
                stored.tenant_id,
                stored.project_id,
                stored.scope_kind,
                stored.scope_id,
                str(stored.weight),
                stored.updated_at,
                stored.contract_version,
            ),
        )
        return stored

    def put_weights(self, weights: Iterable[EstimationWeight]) -> list[EstimationWeight]:
        return [self.put_weight(weight) for weight in weights]

    def delete_weight(
        self, tenant_id: str, project_id: str, scope_kind: str, scope_id: str
    ) -> bool:
        cursor = self.connection.execute(
            "DELETE FROM top_down_estimation_weight "
            "WHERE tenant_id=%s AND project_id=%s AND scope_kind=%s AND scope_id=%s",
            (tenant_id, project_id, scope_kind, scope_id),
        )
        return int(getattr(cursor, "rowcount", 0) or 0) > 0

    def records(
        self,
        tenant_id: str,
        project_id: str,
        *,
        wbs_id: str | None = None,
        method: str | None = None,
        limit: int = 50,
    ) -> list[EstimateRecord]:
        rows = self.connection.execute(
            _RECORD_SELECT + "tenant_id=%s AND project_id=%s",
            (tenant_id, project_id),
        ).fetchall()
        return _filter_records(
            [_record_from_row(row) for row in rows], wbs_id=wbs_id, method=method, limit=limit
        )

    def record(
        self, tenant_id: str, project_id: str, estimation_id: str
    ) -> EstimateRecord | None:
        row = self.connection.execute(
            _RECORD_SELECT + "tenant_id=%s AND project_id=%s AND estimation_id=%s",
            (tenant_id, project_id, estimation_id),
        ).fetchone()
        return None if row is None else _record_from_row(row)

    def save_record(self, record: EstimateRecord) -> EstimateRecord:
        self.connection.execute(
            _insert_sql("top_down_estimation_record", RECORD_COLUMNS, "%s", RECORD_COLUMNS[3:]),
            _record_values(record),
        )
        return record

    def mark_applied(
        self,
        tenant_id: str,
        project_id: str,
        estimation_id: str,
        *,
        applied_at: str | None = None,
    ) -> EstimateRecord | None:
        record = self.record(tenant_id, project_id, estimation_id)
        if record is None:
            return None
        self.connection.execute(
            "UPDATE top_down_estimation_record SET applied_at=%s, apply_count=%s "
            "WHERE tenant_id=%s AND project_id=%s AND estimation_id=%s",
            (applied_at or _now(), record.apply_count + 1, tenant_id, project_id, estimation_id),
        )
        return self.record(tenant_id, project_id, estimation_id)
