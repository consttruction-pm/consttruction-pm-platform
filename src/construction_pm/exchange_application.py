"""Authoritative CSV/XLSX export and validated register import.

The exchange service reads the same authoritative stores the registers use; it
never re-derives facts. Supported imports are the resource master, the WBS
hierarchy, activity master rows, resource assignments and cost/expense records:
every file is parsed and fully validated against stored state before apply, and
apply runs through the canonical APIs inside one transaction so a failing row
rolls the whole batch back.
"""

from __future__ import annotations

import base64
import zipfile
import binascii
import csv
import hashlib
import io
import json
import re
from dataclasses import dataclass
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping, Sequence

from .application.authorization import (
    AuthorizationContext,
    AuthorizationPolicy,
    Permission,
)
from .activity_master_repository import ActivityMaster, ActivityPersistenceError
from .backend_p0.models import BackendScope
from .calendar_exception_repository import (
    EXCEPTION_DETAILED_WORK_HOURS,
    EXCEPTION_NONWORK,
    EXCEPTION_RESET_STANDARD,
    EXCEPTION_TOTAL_WORK_HOURS,
    CalendarException,
)
from .calendar_master_repository import (
    CalendarMaster,
    CalendarPersistenceError,
)
from .calendar_work_hours_repository import (
    WORK_HOUR_KINDS,
    CalendarWorkHourRule,
)
from .exchange_persistence import (
    ExchangeIdempotencyRecord,
    ExchangeIdempotencyReuse,
    ExchangeImportRun,
    ExchangeStore,
)
from .observability import OperationalMetrics
from .production_readiness import StructuredEventLogger
from .p6_activity_master_api import P6ActivityMasterAPI
from .p6_calendar_api import P6CalendarAPI, P6CalendarAPIError
from .p6_data_limits import P6DataLimitError
from .p6_expense_repository import P6Expense, P6ExpenseApplicationService
from .p6_relationship_api import P6RelationshipAPI
from .p6_resource_assignment_repository import (
    P6ResourceAssignment,
    P6ResourceAssignmentApplicationService,
)
from .p6_resource_master_api import P6ResourceAPI
from .p6_resource_master_repository import RESOURCE_TYPES, P6Resource
from .p6_wbs_master_api import P6WBSMasterAPI
from .relationship_master_repository import (
    RelationshipMaster,
    RelationshipPersistenceError,
)
from .scheduling.activity import ActivityStatus, ActivityType
from .scheduling.calendar_system import CalendarSystem
from .scheduling.relationships import RelationshipType
from .scheduling.time_duration import DurationUnit
from .wbs_master_repository import WBSMaster, WBSParentKind, WBSPersistenceError

RESOURCE_COLUMNS = (
    "resource_id",
    "name",
    "resource_type",
    "parent_resource_id",
    "calendar_id",
    "default_units_per_time",
    "unit_of_measure",
    "email",
    "is_active",
)
ACTIVITY_COLUMNS = (
    "activity_id",
    "name",
    "activity_type",
    "status",
    "actual_start",
    "expected_finish",
    "duration_value",
    "duration_unit",
    "percent_complete",
    "wbs_id",
)
RISK_COLUMNS = (
    "risk_id",
    "title",
    "category",
    "status",
    "probability",
    "impact",
    "score",
    "exposure",
    "owner",
    "response_strategy",
    "date_identified",
)
WBS_COLUMNS = (
    "wbs_id",
    "code",
    "name",
    "parent_wbs_id",
    "sequence_number",
)
ASSIGNMENT_COLUMNS = (
    "assignment_id",
    "activity_id",
    "resource_id",
    "role_id",
    "units",
    "actual_units",
    "remaining_units",
    "planned_cost",
    "actual_cost",
    "remaining_cost",
    "unit",
    "currency",
    "calendar_id",
)
COST_COLUMNS = (
    "expense_id",
    "name",
    "category",
    "activity_id",
    "wbs_id",
    "expense_date",
    "planned_cost",
    "actual_cost",
    "remaining_cost",
    "currency",
    "note",
)
CALENDAR_COLUMNS = (
    "calendar_id",
    "calendar_version",
    "name",
    "kind",
    "calendar_type",
    "base_calendar_id",
    "base_calendar_version",
    "definition_present",
    "system",
    "working_weekdays",
    "holidays",
    "daily_intervals",
    "hours_per_day",
    "hours_per_week",
    "hours_per_month",
    "hours_per_year",
    "exceptions",
    "work_hours",
)
RELATIONSHIP_COLUMNS = (
    "relationship_id",
    "predecessor_id",
    "successor_id",
    "relationship_type",
    "lag_value",
    "lag_unit",
)
# How an import resolves the file's WBS root against the one project-parent
# node the target project is allowed to have.
WBS_ROOT_POLICIES = ("reject", "map")
EXCHANGE_DATASETS: dict[str, dict[str, Any]] = {
    "activities": {"columns": ACTIVITY_COLUMNS, "importable": True},
    "resources": {"columns": RESOURCE_COLUMNS, "importable": True},
    "risks": {"columns": RISK_COLUMNS, "importable": False},
    "wbs": {
        "columns": WBS_COLUMNS,
        "importable": True,
        "root_policies": WBS_ROOT_POLICIES,
    },
    "assignments": {"columns": ASSIGNMENT_COLUMNS, "importable": True},
    "costs": {"columns": COST_COLUMNS, "importable": True},
    "calendars": {"columns": CALENDAR_COLUMNS, "importable": True},
    "relationships": {"columns": RELATIONSHIP_COLUMNS, "importable": True},
}
MAX_IMPORT_CHARS = 1_000_000
MAX_XLSX_UNCOMPRESSED_BYTES = 50 * 1024 * 1024
_XLSX_READ_CHUNK = 64 * 1024
MAX_XLSX_ROWS = 50_000
PREVIEW_ROWS = 20
EXCHANGE_EXPORT_FORMATS = ("csv", "xlsx")
_XLSX_CONTENT_TYPE = (
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
)
_DECIMAL = re.compile(r"^-?\d+(\.\d+)?$")
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
_TYPED_XLSX_COLUMNS: dict[str, tuple[frozenset[str], frozenset[str]]] = {
    "activities": (
        frozenset({"duration_value", "percent_complete"}),
        frozenset({"actual_start", "expected_finish"}),
    ),
    "resources": (frozenset({"default_units_per_time"}), frozenset()),
    "risks": (
        frozenset({"probability", "impact", "score"}),
        frozenset({"date_identified"}),
    ),
    "wbs": (frozenset({"sequence_number"}), frozenset()),
    "assignments": (
        frozenset(
            {
                "units",
                "actual_units",
                "remaining_units",
                "planned_cost",
                "actual_cost",
                "remaining_cost",
            }
        ),
        frozenset(),
    ),
    "costs": (
        frozenset({"planned_cost", "actual_cost", "remaining_cost"}),
        frozenset({"expense_date"}),
    ),
    "calendars": (
        frozenset(
            {"hours_per_day", "hours_per_week", "hours_per_month", "hours_per_year"}
        ),
        frozenset(),
    ),
    "relationships": (frozenset({"lag_value"}), frozenset()),
}
CALENDAR_KINDS = frozenset({"working-day", "working-time"})
CALENDAR_TYPES = frozenset({"global", "resource", "project"})
CALENDAR_SYSTEMS = frozenset({"gregorian", "jalali"})
CALENDAR_EXCEPTION_MODES = frozenset(
    {
        EXCEPTION_NONWORK,
        EXCEPTION_TOTAL_WORK_HOURS,
        EXCEPTION_DETAILED_WORK_HOURS,
        EXCEPTION_RESET_STANDARD,
    }
)


class ExchangeError(ValueError):
    """Raised when a dataset, request or file violates the exchange contract."""


class ExchangeAuthorizationError(ValueError):
    """Raised when the caller cannot export or import in this scope."""


def _enum(value: object) -> str:
    return str(getattr(value, "value", value))


def _iso(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return str(value)


def _literal(text: str) -> str:
    if text.startswith(_FORMULA_PREFIXES):
        return "'" + text
    return text


def _csv_cell(value: object, *, numeric: bool = False) -> str:
    text = _cell_text(value)
    if numeric and _DECIMAL.match(text):
        # A signed number is data, not a formula: escaping it would make the
        # exported lead/lag unreadable on the way back in.
        return text
    return _literal(text)


def _csv(
    columns: Sequence[str],
    rows: Sequence[Mapping[str, object]],
    *,
    numeric: frozenset[str] = frozenset(),
) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(
        buffer, fieldnames=list(columns), extrasaction="ignore", lineterminator="\n"
    )
    writer.writeheader()
    for row in rows:
        writer.writerow(
            {
                column: _csv_cell(row.get(column), numeric=column in numeric)
                for column in columns
            }
        )
    return buffer.getvalue()


def _decimal_text(value: object) -> str | None:
    if value is None:
        return None
    return format(value, "f") if isinstance(value, Decimal) else str(value)


def _json_text(value: object) -> str:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )


def _json_field(
    raw: Mapping[str, Any], field: str, line: int, errors: list[dict[str, Any]]
) -> Any:
    text = _raw_text(raw, field)
    if not text:
        return None
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        errors.append(_row_error(line, field, f"INVALID_{field.upper()}_JSON"))
        return None


def _reaches(adjacency: Mapping[str, set[str]], start: str, target: str) -> bool:
    """Whether ``target`` is reachable from ``start`` over predecessor→successor edges."""
    if start == target:
        return True
    seen: set[str] = set()
    stack = [start]
    while stack:
        node = stack.pop()
        if node in seen:
            continue
        seen.add(node)
        for neighbour in adjacency.get(node, ()):
            if neighbour == target:
                return True
            stack.append(neighbour)
    return False


def _validate_calendar_exception(
    line: int, item: object
) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    errors: list[dict[str, Any]] = []
    if not isinstance(item, Mapping):
        return None, [_row_error(line, "exceptions", "INVALID_CALENDAR_EXCEPTION")]
    raw_date = item.get("date")
    try:
        parsed_date = date.fromisoformat(str(raw_date))
    except (TypeError, ValueError):
        parsed_date = None
        errors.append(_row_error(line, "exceptions", "INVALID_EXCEPTION_DATE"))
    mode = str(item.get("mode") or "")
    if mode not in CALENDAR_EXCEPTION_MODES:
        errors.append(_row_error(line, "exceptions", "INVALID_EXCEPTION_MODE"))
    system = str(item.get("system") or "gregorian")
    if system not in CALENDAR_SYSTEMS:
        errors.append(_row_error(line, "exceptions", "INVALID_CALENDAR_SYSTEM"))
    hours = item.get("total_work_hours")
    if hours is not None:
        try:
            hours = format(Decimal(str(hours)), "f")
        except (InvalidOperation, ValueError):
            hours = None
            errors.append(
                _row_error(line, "exceptions", "INVALID_EXCEPTION_TOTAL_WORK_HOURS")
            )
    raw_intervals = item.get("intervals") or []
    intervals: list[list[str]] = []
    if not isinstance(raw_intervals, (list, tuple)):
        errors.append(_row_error(line, "exceptions", "INVALID_EXCEPTION_INTERVALS"))
    else:
        for pair in raw_intervals:
            if not isinstance(pair, (list, tuple)) or len(pair) != 2:
                errors.append(
                    _row_error(line, "exceptions", "INVALID_EXCEPTION_INTERVALS")
                )
                continue
            try:
                time.fromisoformat(str(pair[0]))
                time.fromisoformat(str(pair[1]))
            except ValueError:
                errors.append(
                    _row_error(line, "exceptions", "INVALID_EXCEPTION_INTERVALS")
                )
                continue
            intervals.append([str(pair[0]), str(pair[1])])
    # The stored model rejects a payload that does not match its mode; the file
    # must say so before persistence instead of failing halfway through a batch.
    if mode == EXCEPTION_TOTAL_WORK_HOURS:
        if hours is None:
            errors.append(_row_error(line, "exceptions", "TOTAL_WORK_HOURS_REQUIRED"))
        if intervals:
            errors.append(
                _row_error(line, "exceptions", "TOTAL_WORK_HOURS_CANNOT_HAVE_INTERVALS")
            )
    elif mode == EXCEPTION_DETAILED_WORK_HOURS:
        if not intervals:
            errors.append(
                _row_error(line, "exceptions", "DETAILED_WORK_HOURS_REQUIRED")
            )
        if hours is not None:
            errors.append(
                _row_error(line, "exceptions", "DETAILED_WORK_HOURS_CANNOT_HAVE_TOTAL")
            )
    elif hours is not None or intervals:
        errors.append(_row_error(line, "exceptions", "EXCEPTION_PAYLOAD_NOT_ALLOWED"))
    if errors:
        return None, errors
    return (
        {
            "date": parsed_date.isoformat(),
            "mode": mode,
            "system": system,
            "total_work_hours": hours,
            "intervals": intervals,
        },
        errors,
    )


def _validate_work_hour_rule(
    line: int, item: object
) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    errors: list[dict[str, Any]] = []
    if not isinstance(item, Mapping):
        return None, [_row_error(line, "work_hours", "INVALID_WORK_HOUR_RULE")]
    kind = str(item.get("kind") or "")
    if kind not in WORK_HOUR_KINDS:
        errors.append(_row_error(line, "work_hours", "INVALID_WORK_HOUR_KIND"))
    weekday = item.get("weekday")
    if weekday is not None and (
        isinstance(weekday, bool)
        or not isinstance(weekday, int)
        or not 0 <= weekday <= 6
    ):
        errors.append(_row_error(line, "work_hours", "INVALID_WEEKDAY"))
        weekday = None
    is_working_day = item.get("is_working_day")
    if is_working_day is not None and not isinstance(is_working_day, bool):
        errors.append(_row_error(line, "work_hours", "INVALID_WORKING_DAY"))
        is_working_day = None
    hours = item.get("total_work_hours")
    if hours is not None:
        try:
            hours = format(Decimal(str(hours)), "f")
        except (InvalidOperation, ValueError):
            hours = None
            errors.append(_row_error(line, "work_hours", "INVALID_TOTAL_WORK_HOURS"))
    raw_intervals = item.get("intervals") or []
    intervals: list[list[str]] = []
    if not isinstance(raw_intervals, (list, tuple)):
        errors.append(_row_error(line, "work_hours", "INVALID_WORK_HOUR_INTERVAL"))
    else:
        for pair in raw_intervals:
            if not isinstance(pair, (list, tuple)) or len(pair) != 2:
                errors.append(
                    _row_error(line, "work_hours", "INVALID_WORK_HOUR_INTERVAL")
                )
                continue
            intervals.append([str(pair[0]), str(pair[1])])
    if hours is not None and Decimal(hours) < 0:
        errors.append(_row_error(line, "work_hours", "INVALID_TOTAL_WORK_HOURS"))
    for pair in intervals:
        if pair[0] >= pair[1]:
            errors.append(_row_error(line, "work_hours", "INVALID_WORK_HOUR_INTERVAL"))
            break
    for previous, following in zip(intervals, intervals[1:]):
        if following[0] < previous[1]:
            errors.append(_row_error(line, "work_hours", "OVERLAP_WORK_HOUR_INTERVAL"))
            break
    if kind in {"standard_work_week", "standard_detailed_work_hours", "detailed_work_hours"} and weekday is None:
        errors.append(_row_error(line, "work_hours", "WEEKDAY_REQUIRED"))
    if kind == "total_work_hours":
        if weekday is not None:
            errors.append(
                _row_error(line, "work_hours", "TOTAL_WORK_HOURS_IS_CALENDAR_LEVEL")
            )
        if hours is None:
            errors.append(_row_error(line, "work_hours", "TOTAL_WORK_HOURS_REQUIRED"))
    if kind in {"standard_detailed_work_hours", "detailed_work_hours"} and not intervals:
        errors.append(_row_error(line, "work_hours", "DETAILED_WORK_HOURS_REQUIRED"))
    if errors:
        return None, errors
    return (
        {
            "kind": kind,
            "weekday": weekday,
            "is_working_day": is_working_day,
            "total_work_hours": hours,
            "intervals": intervals,
        },
        errors,
    )


def _raw_text(raw: Mapping[str, Any], field: str) -> str:
    value = raw.get(field)
    if value is None:
        return ""
    return str(value).strip()


def _decimal_field_value(
    raw: Mapping[str, Any], field: str, line: int, errors: list[dict[str, Any]]
) -> str | None:
    text = _raw_text(raw, field)
    if not text:
        return None
    try:
        value = Decimal(text)
    except (InvalidOperation, ValueError):
        value = None
    if value is None or not value.is_finite():
        errors.append(_row_error(line, field, f"INVALID_{field.upper()}"))
        return None
    return format(value, "f")


def _parse_date(value: str | None) -> date | None:
    return None if value in (None, "") else date.fromisoformat(value)


def _parse_decimal(value: str | None) -> Decimal | None:
    return None if value in (None, "") else Decimal(value)


def _date_text(
    raw: Mapping[str, Any], field: str, line: int, errors: list[dict[str, Any]]
) -> str | None:
    text = _raw_text(raw, field)
    if not text:
        return None
    try:
        return date.fromisoformat(text[:10]).isoformat()
    except ValueError:
        errors.append(_row_error(line, field, f"INVALID_{field.upper()}"))
        return None


def _cell_text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _xlsx_cell(
    value: object, *, numeric: bool, date_value: bool
) -> object:
    if value is None or value == "":
        return None
    if isinstance(value, (bool, int, float, datetime, date)):
        return value
    text = str(value)
    if numeric:
        try:
            number = Decimal(text)
        except (InvalidOperation, ValueError):
            return _literal(text)
        return int(number) if number == number.to_integral_value() else float(number)
    if date_value:
        try:
            return date.fromisoformat(text[:10])
        except ValueError:
            return _literal(text)
    return _literal(text)


def _xlsx(
    columns: Sequence[str],
    rows: Sequence[Mapping[str, object]],
    *,
    numeric: frozenset[str] = frozenset(),
    dates: frozenset[str] = frozenset(),
) -> bytes:
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font
        from openpyxl.utils import get_column_letter
    except ImportError as exc:  # pragma: no cover - declared dependency
        raise ExchangeError("EXCHANGE_XLSX_UNAVAILABLE") from exc
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "exchange"
    sheet.append(list(columns))
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    for row in rows:
        sheet.append(
            [
                _xlsx_cell(
                    row.get(column),
                    numeric=column in numeric,
                    date_value=column in dates,
                )
                for column in columns
            ]
        )
    for index, column in enumerate(columns, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = min(
            48, max(12, len(column) + 2)
        )
    sheet.freeze_panes = "A2"
    if rows:
        sheet.auto_filter.ref = sheet.dimensions
    output = io.BytesIO()
    workbook.save(output)
    return output.getvalue()


def _assert_xlsx_inflates_within_bound(archive: zipfile.ZipFile) -> None:
    """Count real inflated bytes; declared central-directory sizes are untrusted.

    A small workbook can declare tiny member sizes while its deflate streams
    inflate far beyond ``MAX_XLSX_UNCOMPRESSED_BYTES``. Members are therefore
    read through the decompressor in bounded chunks and the total is checked
    as it grows. A member whose stream disagrees with its declared size or CRC
    is refused as invalid rather than trusted.
    """
    total = 0
    for info in archive.infolist():
        if info.is_dir():
            continue
        try:
            with archive.open(info) as stream:
                while True:
                    chunk = stream.read(_XLSX_READ_CHUNK)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > MAX_XLSX_UNCOMPRESSED_BYTES:
                        raise ExchangeError("EXCHANGE_XLSX_TOO_LARGE")
        except ExchangeError:
            raise
        except (zipfile.BadZipFile, OSError, RuntimeError, NotImplementedError) as exc:
            raise ExchangeError("EXCHANGE_XLSX_INVALID") from exc


def _decode_xlsx(content: str) -> tuple[list[str], list[dict[str, Any]]]:
    """Decode a base64 XLSX payload into headers and DictReader-shaped rows.

    The archive is inspected before openpyxl loads it: a workbook whose
    declared or actual uncompressed payload exceeds the bound is refused,
    macro projects are refused, and row iteration stops at a fixed limit. This
    keeps a small compressed payload from expanding without bound in memory.
    """
    try:
        payload = base64.b64decode(content, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ExchangeError("EXCHANGE_XLSX_INVALID") from exc
    try:
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            infos = archive.infolist()
            if any(
                info.filename.lower().endswith("vbaproject.bin")
                for info in infos
            ):
                raise ExchangeError("EXCHANGE_XLSX_MACROS_REJECTED")
            if sum(info.file_size for info in infos) > MAX_XLSX_UNCOMPRESSED_BYTES:
                raise ExchangeError("EXCHANGE_XLSX_TOO_LARGE")
            _assert_xlsx_inflates_within_bound(archive)
    except ExchangeError:
        raise
    except (zipfile.BadZipFile, OSError) as exc:
        raise ExchangeError("EXCHANGE_XLSX_INVALID") from exc
    try:
        from openpyxl import load_workbook

        workbook = load_workbook(
            io.BytesIO(payload),
            data_only=True,
            read_only=True,
            keep_links=False,
        )
    except Exception as exc:  # noqa: BLE001 - bounded file boundary
        raise ExchangeError("EXCHANGE_XLSX_INVALID") from exc
    sheet = workbook.active
    values: list[tuple[Any, ...]] = []
    for row in sheet.iter_rows(values_only=True):
        if len(values) >= MAX_XLSX_ROWS:
            raise ExchangeError("EXCHANGE_XLSX_TOO_MANY_ROWS")
        values.append(row)
    if not values:
        return [], []
    headers = [_cell_text(value).strip() for value in values[0]]
    if any(not header for header in headers):
        raise ExchangeError("EXCHANGE_XLSX_INVALID_HEADERS")
    if len(set(headers)) != len(headers):
        raise ExchangeError("EXCHANGE_XLSX_DUPLICATE_HEADERS")
    rows: list[dict[str, Any]] = []
    for values_row in values[1:]:
        if all(value is None or _cell_text(value) == "" for value in values_row):
            continue
        raw = {
            header: _cell_text(value)
            for header, value in zip(headers, values_row)
        }
        if any(
            value is not None and _cell_text(value) != ""
            for value in values_row[len(headers):]
        ):
            raw[None] = "extra"
        rows.append(raw)
    return headers, rows


def _format(value: object) -> str:
    if value in (None, ""):
        return "csv"
    if not isinstance(value, str) or value not in EXCHANGE_EXPORT_FORMATS:
        raise ExchangeError("EXCHANGE_FORMAT_UNSUPPORTED")
    return value


def _row_error(row: int, field: str, code: str) -> dict[str, Any]:
    return {"row": row, "field": field, "code": code}


@dataclass(frozen=True)
class ExchangeService:
    store: ExchangeStore
    activity_repository: object
    resource_repository: object
    resource_api: P6ResourceAPI
    risk_store: object
    authorization_policy: AuthorizationPolicy
    # Import/export dependencies for the canonical registers. They are optional
    # so a deployment that only exposes activities/resources/risks keeps the
    # original contract; importing a dataset without its dependency fails closed.
    wbs_repository: object | None = None
    activity_api: P6ActivityMasterAPI | None = None
    wbs_api: P6WBSMasterAPI | None = None
    assignment_service: P6ResourceAssignmentApplicationService | None = None
    expense_service: P6ExpenseApplicationService | None = None
    transaction_manager: object | None = None
    calendar_api: P6CalendarAPI | None = None
    relationship_api: P6RelationshipAPI | None = None
    metrics: OperationalMetrics | None = None
    logger: StructuredEventLogger | None = None

    def _record_exchange(
        self,
        operation: str,
        dataset: str,
        *,
        status: str,
        result: Mapping[str, Any] | None = None,
        run_id: str | None = None,
        content_sha256: str | None = None,
    ) -> None:
        """Emit bounded exchange telemetry; never includes file content."""
        if self.metrics is not None:
            try:
                self.metrics.increment(
                    "exchange_runs_total",
                    labels={
                        "operation": operation,
                        "dataset": dataset,
                        "status": status,
                    },
                )
            except ValueError:
                pass
        if self.logger is not None:
            fields: dict[str, Any] = {
                "operation": operation,
                "dataset": dataset,
                "status": status,
                "run_id": run_id or "none",
            }
            if result is not None:
                fields.update(
                    {
                        "format": result.get("format", "csv"),
                        "valid": bool(result.get("valid", False)),
                        "row_count": int(result.get("row_count", 0)),
                        "accepted": int(result.get("accepted", 0)),
                        "rejected": int(result.get("rejected", 0)),
                    }
                )
            if content_sha256 is not None:
                fields["content_sha256"] = content_sha256
            self.logger.emit("exchange.run", fields=fields)

    # -- catalogue and export -------------------------------------------------

    def catalogue(self) -> tuple[dict[str, Any], ...]:
        return tuple(
            {
                "dataset": code,
                "columns": list(spec["columns"]),
                "importable": bool(spec["importable"]),
                # A caller has to be able to discover that the WBS import can
                # resolve a root, otherwise the option is unusable.
                **(
                    {"root_policies": list(spec["root_policies"])}
                    if "root_policies" in spec
                    else {}
                ),
            }
            for code, spec in EXCHANGE_DATASETS.items()
        )

    def export(
        self,
        *,
        scope: BackendScope,
        dataset: str,
        context: AuthorizationContext,
        generated_at: datetime,
        export_format: str = "csv",
    ) -> dict[str, Any]:
        self._check(scope, context, Permission.PROJECT_READ)
        resolved = _format(export_format)
        columns, rows, warnings = self._export_rows(scope, dataset, context)
        result: dict[str, Any] = {
            "dataset": dataset,
            "format": resolved,
            "columns": list(columns),
            "rows": [dict(row) for row in rows[:PREVIEW_ROWS]],
            "row_count": len(rows),
            "generated_at": generated_at.isoformat(),
            "project_revision": scope.project_revision,
            "warnings": warnings,
        }
        numeric, dates = _TYPED_XLSX_COLUMNS.get(dataset, (frozenset(), frozenset()))
        if resolved == "csv":
            content = _csv(columns, rows, numeric=numeric)
            result["content"] = content
            result["content_type"] = "text/csv; charset=utf-8"
            result["content_sha256"] = hashlib.sha256(content.encode("utf-8")).hexdigest()
        else:
            document = _xlsx(
                columns, rows, numeric=numeric, dates=dates
            )
            result["content_base64"] = base64.b64encode(document).decode("ascii")
            result["content_type"] = _XLSX_CONTENT_TYPE
            result["content_sha256"] = hashlib.sha256(document).hexdigest()
        self._record_exchange(
            "export",
            dataset,
            status="succeeded",
            result=result,
            content_sha256=result.get("content_sha256"),
        )
        return result

    def _export_rows(
        self, scope: BackendScope, dataset: str, context: AuthorizationContext
    ) -> tuple[tuple[str, ...], list[dict[str, object]], list[str]]:
        spec = EXCHANGE_DATASETS.get(dataset)
        if spec is None:
            raise ExchangeError("EXCHANGE_DATASET_UNKNOWN")
        warnings: list[str] = []
        if dataset == "activities":
            rows = [
                {
                    "activity_id": item.activity_id,
                    "name": item.name,
                    "activity_type": _enum(item.activity_type),
                    "status": _enum(item.status),
                    "actual_start": _iso(item.actual_start),
                    "expected_finish": _iso(item.expected_finish),
                    "duration_value": str(item.duration_value),
                    "duration_unit": _enum(item.duration_unit),
                    "percent_complete": (
                        "" if item.percent_complete is None else item.percent_complete
                    ),
                    "wbs_id": item.wbs_id,
                }
                for item in sorted(
                    self.activity_repository.list(scope),
                    key=lambda item: item.activity_id,
                )
            ]
            return ACTIVITY_COLUMNS, rows, warnings
        if dataset == "resources":
            rows = [
                {
                    "resource_id": item.resource_id,
                    "name": item.name,
                    "resource_type": item.resource_type,
                    "parent_resource_id": item.parent_resource_id,
                    "calendar_id": item.calendar_id,
                    "default_units_per_time": item.default_units_per_time,
                    "unit_of_measure": item.unit_of_measure,
                    "email": item.email,
                    "is_active": "true" if item.is_active else "false",
                }
                for item in sorted(
                    self.resource_repository.list(
                        scope.tenant_id, scope.project_id, scope.project_revision
                    ),
                    key=lambda item: item.resource_id,
                )
            ]
            return RESOURCE_COLUMNS, rows, warnings
        if dataset == "wbs":
            if self.wbs_repository is None:
                raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
            rows = [
                {
                    "wbs_id": item.wbs_id,
                    "code": item.code,
                    "name": item.name,
                    "parent_wbs_id": item.parent_wbs_id,
                    "sequence_number": item.sequence_number,
                }
                for item in sorted(
                    self.wbs_repository.list(scope),
                    key=lambda item: item.wbs_id,
                )
            ]
            return WBS_COLUMNS, rows, warnings
        if dataset == "assignments":
            if self.assignment_service is None:
                raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
            rows = [
                {
                    "assignment_id": item.assignment_id,
                    "activity_id": item.activity_id,
                    "resource_id": item.resource_id,
                    "role_id": item.role_id,
                    "units": _decimal_text(item.units),
                    "actual_units": _decimal_text(item.actual_units),
                    "remaining_units": _decimal_text(item.remaining_units),
                    "planned_cost": _decimal_text(item.planned_cost),
                    "actual_cost": _decimal_text(item.actual_cost),
                    "remaining_cost": _decimal_text(item.remaining_cost),
                    "unit": item.unit,
                    "currency": item.currency,
                    "calendar_id": item.calendar_id,
                }
                for item in sorted(
                    self.assignment_service.list(scope),
                    key=lambda item: item.assignment_id,
                )
            ]
            return ASSIGNMENT_COLUMNS, rows, warnings
        if dataset == "costs":
            if self.expense_service is None:
                raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
            rows = [
                {
                    "expense_id": item.expense_id,
                    "name": item.name,
                    "category": item.category,
                    "activity_id": item.activity_id,
                    "wbs_id": item.wbs_id,
                    "expense_date": item.expense_date,
                    "planned_cost": _decimal_text(item.planned_cost),
                    "actual_cost": _decimal_text(item.actual_cost),
                    "remaining_cost": _decimal_text(item.remaining_cost),
                    "currency": item.currency,
                    "note": item.note,
                }
                for item in sorted(
                    self.expense_service.list(scope),
                    key=lambda item: item.expense_id,
                )
            ]
            return COST_COLUMNS, rows, warnings
        if dataset == "calendars":
            if self.calendar_api is None:
                raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
            rows = []
            for item in self.calendar_api.list(scope, auth_context=context)[
                "calendars"
            ]:
                rows.append(self._calendar_row(scope, item, context, warnings))
            rows.sort(key=lambda row: (row["calendar_id"], row["calendar_version"]))
            return CALENDAR_COLUMNS, rows, warnings
        if dataset == "relationships":
            if self.relationship_api is None:
                raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
            rows = [
                {
                    "relationship_id": item["relationship_id"],
                    "predecessor_id": item["predecessor_id"],
                    "successor_id": item["successor_id"],
                    "relationship_type": item["relationship_type"],
                    "lag_value": item["lag_value"],
                    "lag_unit": item["lag_unit"],
                }
                for item in sorted(
                    (
                        dto["relationship"]
                        for dto in self.relationship_api.list(
                            scope, auth_context=context
                        )
                    ),
                    key=lambda item: item["relationship_id"],
                )
            ]
            return RELATIONSHIP_COLUMNS, rows, warnings
        stored = sorted(
            self.risk_store.list_risks(scope.tenant_id, scope.project_id),
            key=lambda item: item.risk.risk_id,
        )
        rows = [
            {
                "risk_id": item.risk.risk_id,
                "title": item.risk.title,
                "category": item.risk.category,
                "status": item.risk.status,
                "probability": item.risk.probability,
                "impact": item.risk.impact,
                "score": item.risk.score,
                "exposure": item.risk.exposure_level,
                "owner": item.risk.owner,
                "response_strategy": item.risk.response_strategy,
                "date_identified": item.risk.date_identified,
            }
            for item in stored
        ]
        return RISK_COLUMNS, rows, warnings

    def _calendar_row(
        self,
        scope: BackendScope,
        item: Mapping[str, Any],
        context: AuthorizationContext,
        warnings: list[str],
    ) -> dict[str, object]:
        """Flatten one stored calendar, keeping every fact the target must restore."""
        assert self.calendar_api is not None
        calendar_id = str(item["calendar_id"])
        calendar_version = str(item["calendar_version"])
        definition = self.calendar_api.get_definition(
            scope, calendar_id, calendar_version, auth_context=context
        )
        snapshot = None if definition is None else definition["definition"]
        if snapshot is None:
            warnings.append(f"CALENDAR_DEFINITION_ABSENT:{calendar_id}:{calendar_version}")
        exceptions = [
            {
                "date": exception["date"],
                "mode": exception["mode"],
                "system": exception["system"],
                "total_work_hours": exception["total_work_hours"],
                "intervals": exception["intervals"],
            }
            for exception in self.calendar_api.list_exceptions(
                scope, calendar_id, calendar_version, auth_context=context
            )
        ]
        work_hours: list[dict[str, object]] = []
        try:
            for kind in sorted(WORK_HOUR_KINDS):
                work_hours.extend(
                    {
                        "kind": rule["kind"],
                        "weekday": rule["weekday"],
                        "is_working_day": rule["is_working_day"],
                        "total_work_hours": rule["total_work_hours"],
                        "intervals": rule["intervals"],
                    }
                    for rule in self.calendar_api.list_work_hours(
                        scope, calendar_id, calendar_version, kind, auth_context=context
                    )
                )
        except P6CalendarAPIError as exc:
            # A deployment without the work-hour contract cannot carry those
            # rules; the export says so instead of silently omitting them.
            warnings.append(
                f"CALENDAR_WORK_HOURS_UNAVAILABLE:{calendar_id}:{calendar_version}:{exc}"
            )
        factors = {} if snapshot is None else dict(snapshot.get("time_period_factors", {}))
        return {
            "calendar_id": calendar_id,
            "calendar_version": calendar_version,
            "name": item["name"],
            "kind": item["kind"],
            "calendar_type": item["calendar_type"],
            "base_calendar_id": item["base_calendar_id"],
            "base_calendar_version": item["base_calendar_version"],
            "definition_present": "true" if snapshot is not None else "false",
            "system": "" if snapshot is None else snapshot.get("system", ""),
            "working_weekdays": "" if snapshot is None else _json_text(snapshot["working_weekdays"]),
            "holidays": "" if snapshot is None else _json_text(snapshot["holidays"]),
            "daily_intervals": (
                "" if snapshot is None else _json_text(snapshot.get("daily_intervals", {}))
            ),
            "hours_per_day": factors.get("hours_per_day", ""),
            "hours_per_week": factors.get("hours_per_week", ""),
            "hours_per_month": factors.get("hours_per_month", ""),
            "hours_per_year": factors.get("hours_per_year", ""),
            "exceptions": _json_text(exceptions),
            "work_hours": _json_text(work_hours),
        }

    # -- import ---------------------------------------------------------------

    def preview_import(
        self,
        *,
        scope: BackendScope,
        dataset: str,
        content: str,
        context: AuthorizationContext,
        occurred_at: datetime,
        import_format: str = "csv",
        root_policy: str = "reject",
    ) -> dict[str, Any]:
        self._check(scope, context, Permission.PROJECT_READ)
        result = self._validate_import(
            scope, dataset, content, import_format, root_policy=root_policy
        )
        # ``wbs_root`` is the caller-facing statement of the root decision;
        # ``root_plan`` is the same fact in apply-internal form.
        result.pop("root_plan", None)
        self._record_run(
            scope=scope,
            dataset=dataset,
            mode="preview",
            content=content,
            import_format=import_format,
            actor_id=context.user_id,
            occurred_at=occurred_at,
            result=result,
            idempotency_key=None,
        )
        self._record_exchange(
            "preview", dataset, status="succeeded" if result["valid"] else "failed", result=result
        )
        return result

    def apply_import(
        self,
        *,
        scope: BackendScope,
        dataset: str,
        content: str,
        idempotency_key: str,
        context: AuthorizationContext,
        occurred_at: datetime,
        import_format: str = "csv",
        root_policy: str = "reject",
    ) -> dict[str, Any]:
        self._check(scope, context, Permission.PROJECT_WRITE)
        if not isinstance(idempotency_key, str) or not idempotency_key.strip():
            raise ExchangeError("EXCHANGE_IDEMPOTENCY_KEY_REQUIRED")
        key = idempotency_key.strip()
        request_sha = self._request_sha(
            dataset, content, import_format, root_policy
        )
        existing = self.store.read_idempotency(
            scope.tenant_id, scope.project_id, key
        )
        if existing is not None:
            if existing.request_sha256 != request_sha:
                raise ExchangeIdempotencyReuse("EXCHANGE_IDEMPOTENCY_KEY_REUSE")
            run = self.store.read_run(scope.tenant_id, scope.project_id, existing.run_id)
            if run is None:
                raise ExchangeError("EXCHANGE_RUN_NOT_FOUND")
            self._record_exchange(
                "apply", dataset, status="replayed", run_id=run.run_id
            )
            return {**run.result, "run_id": run.run_id, "replayed": True}

        result = self._validate_import(
            scope, dataset, content, import_format, root_policy=root_policy
        )
        if not result["valid"]:
            result["atomic"] = True
            self._record_run(
                scope=scope,
                dataset=dataset,
                mode="apply",
                content=content,
                import_format=import_format,
                actor_id=context.user_id,
                occurred_at=occurred_at,
                result=result,
                idempotency_key=key,
            )
            self._record_exchange("apply", dataset, status="failed", result=result)
            return result
        if self.transaction_manager is None:
            raise ExchangeError("EXCHANGE_TRANSACTION_UNAVAILABLE")

        try:
            with self.transaction_manager.transaction():
                created = self._apply_rows(
                    scope,
                    dataset,
                    result["parsed_rows"],
                    context,
                    root_plan=result.get("root_plan"),
                )
                applied = {
                    field: value
                    for field, value in result.items()
                    if field not in {"parsed_rows", "root_plan"}
                }
                applied["created"] = created
                applied["valid"] = True
                applied["atomic"] = True
                applied["replayed"] = False
                run = self._record_run(
                    scope=scope,
                    dataset=dataset,
                    mode="apply",
                    content=content,
                    import_format=import_format,
                    actor_id=context.user_id,
                    occurred_at=occurred_at,
                    result=applied,
                    idempotency_key=key,
                    commit=False,
                )
        except Exception as exc:  # noqa: BLE001 - the batch is rolled back as a unit
            # A known domain error carries a stable code the caller can act on;
            # anything else is reported as a generic apply failure.
            known_code = (
                str(exc)
                if isinstance(
                    exc,
                    (
                        WBSPersistenceError,
                        ActivityPersistenceError,
                        RelationshipPersistenceError,
                        CalendarPersistenceError,
                        P6CalendarAPIError,
                        P6DataLimitError,
                    ),
                )
                else "EXCHANGE_APPLY_FAILED"
            )
            failed = self._invalid(
                dataset,
                EXCHANGE_DATASETS[dataset]["columns"],
                int(result.get("row_count", 0)),
                list(result.get("rows", [])),
                [
                    {
                        "row": 0,
                        "field": "apply",
                        "code": known_code,
                    }
                ],
            )
            failed["format"] = result.get("format", "csv")
            failed["atomic"] = True
            if result.get("wbs_root") is not None:
                # The rolled-back batch still says which root decision it acted
                # on, so the failure is interpretable.
                failed["wbs_root"] = result["wbs_root"]
            # A rolled-back batch does not reserve the idempotency key: the
            # caller can correct the file and retry with the same key.
            self._record_run(
                scope=scope,
                dataset=dataset,
                mode="apply",
                content=content,
                import_format=import_format,
                actor_id=context.user_id,
                occurred_at=occurred_at,
                result=failed,
                idempotency_key=None,
            )
            self._record_exchange("apply", dataset, status="failed", result=failed)
            return failed
        applied["run_id"] = run.run_id
        self._record_exchange(
            "apply", dataset, status="succeeded", result=applied, run_id=run.run_id
        )
        return applied

    def _apply_rows(
        self,
        scope: BackendScope,
        dataset: str,
        rows: Sequence[Mapping[str, Any]],
        context: AuthorizationContext,
        root_plan: Mapping[str, Any] | None = None,
    ) -> list[str]:
        if dataset == "resources":
            created: list[str] = []
            for row in self._apply_order(rows):
                resource = P6Resource(
                    tenant_id=scope.tenant_id,
                    project_id=scope.project_id,
                    project_revision=scope.project_revision,
                    resource_id=row["resource_id"],
                    name=row["name"],
                    resource_type=row["resource_type"],
                    parent_resource_id=row["parent_resource_id"],
                    calendar_id=row["calendar_id"],
                    default_units_per_time=row["default_units_per_time"],
                    unit_of_measure=row["unit_of_measure"],
                    email=row["email"],
                    is_active=row["is_active"],
                )
                self.resource_api.create(resource, auth_context=context)
                created.append(row["resource_id"])
            return created

        if dataset == "wbs":
            if self.wbs_api is None:
                raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
            created = []
            for row in self._wbs_apply_order(rows):
                parent = self._wbs_effective_parent(row, root_plan)
                if (
                    root_plan is not None
                    and root_plan["action"] != "create"
                    and row["wbs_id"] == root_plan["source_root_id"]
                    and row["parent_wbs_id"] is None
                ):
                    # The project already has its one allowed root; the file's
                    # root identity resolves onto it instead of being written.
                    continue
                item = WBSMaster(
                    scope,
                    row["wbs_id"],
                    WBSParentKind.WBS if parent is not None else WBSParentKind.PROJECT,
                    parent,
                    row["code"],
                    row["name"],
                    int(row["sequence_number"]),
                )
                self.wbs_api.create(item, auth_context=context)
                created.append(row["wbs_id"])
            return created

        if dataset == "activities":
            if self.activity_api is None:
                raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
            created = []
            for row in sorted(rows, key=lambda item: item["activity_id"]):
                activity = ActivityMaster(
                    scope=scope,
                    activity_id=row["activity_id"],
                    duration_value=Decimal(row["duration_value"] or "0"),
                    duration_unit=DurationUnit(row["duration_unit"]),
                    actual_start=_parse_date(row["actual_start"]),
                    expected_finish=_parse_date(row["expected_finish"]),
                    percent_complete=(
                        None
                        if row["percent_complete"] is None
                        else float(Decimal(row["percent_complete"]))
                    ),
                    name=row["name"],
                    activity_type=ActivityType(row["activity_type"]),
                    status=ActivityStatus(row["status"]),
                    wbs_id=row["wbs_id"],
                )
                self.activity_api.create(activity, auth_context=context)
                created.append(row["activity_id"])
            return created

        if dataset == "assignments":
            if self.assignment_service is None:
                raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
            created = []
            for row in sorted(rows, key=lambda item: item["assignment_id"]):
                assignment = P6ResourceAssignment(
                    scope=scope,
                    assignment_id=row["assignment_id"],
                    activity_id=row["activity_id"],
                    resource_id=row["resource_id"],
                    role_id=row["role_id"],
                    units=_parse_decimal(row["units"]),
                    actual_units=_parse_decimal(row["actual_units"]),
                    remaining_units=_parse_decimal(row["remaining_units"]),
                    planned_cost=_parse_decimal(row["planned_cost"]),
                    actual_cost=_parse_decimal(row["actual_cost"]),
                    remaining_cost=_parse_decimal(row["remaining_cost"]),
                    unit=row["unit"],
                    currency=row["currency"],
                    calendar_id=row["calendar_id"],
                )
                self.assignment_service.save(assignment)
                created.append(row["assignment_id"])
            return created

        if dataset == "calendars":
            if self.calendar_api is None:
                raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
            created: list[str] = []
            for row in self._calendar_apply_order(rows):
                calendar_id = row["calendar_id"]
                calendar_version = row["calendar_version"]
                calendar = CalendarMaster(
                    scope=scope,
                    calendar_id=calendar_id,
                    calendar_version=calendar_version,
                    kind=row["kind"],
                    name=row["name"],
                    base_calendar_id=row["base_calendar_id"],
                    base_calendar_version=row["base_calendar_version"],
                    calendar_type=row["calendar_type"],
                )
                exceptions = tuple(
                    CalendarException(
                        scope,
                        calendar_id,
                        calendar_version,
                        date.fromisoformat(item["date"]),
                        item["mode"],
                        item["total_work_hours"],
                        tuple(
                            (time.fromisoformat(start), time.fromisoformat(end))
                            for start, end in item["intervals"]
                        ),
                        CalendarSystem(item["system"]),
                    )
                    for item in row["exceptions"]
                )
                rules = tuple(
                    CalendarWorkHourRule(
                        scope,
                        calendar_id,
                        calendar_version,
                        item["kind"],
                        item["weekday"],
                        item["is_working_day"],
                        None
                        if item["total_work_hours"] is None
                        else Decimal(item["total_work_hours"]),
                        tuple((str(start), str(end)) for start, end in item["intervals"]),
                    )
                    for item in row["work_hours"]
                )
                self.calendar_api.import_calendar(
                    scope,
                    calendar=calendar,
                    definition=row["definition"],
                    exceptions=exceptions,
                    work_hours=rules,
                    auth_context=context,
                )
                created.append(f"{calendar_id}:{calendar_version}")
            return created

        if dataset == "relationships":
            if self.relationship_api is None:
                raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
            created = []
            for row in sorted(rows, key=lambda item: item["relationship_id"]):
                relationship = RelationshipMaster(
                    scope=scope,
                    relationship_id=row["relationship_id"],
                    predecessor_id=row["predecessor_id"],
                    successor_id=row["successor_id"],
                    relationship_type=RelationshipType(row["relationship_type"]),
                    lag_value=Decimal(row["lag_value"]),
                    lag_unit=DurationUnit(row["lag_unit"]),
                )
                self.relationship_api.create(relationship, auth_context=context)
                created.append(row["relationship_id"])
            self._verify_relationships(scope, rows, context)
            return created

        if self.expense_service is None:
            raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
        created = []
        for row in sorted(rows, key=lambda item: item["expense_id"]):
            expense = P6Expense(
                scope=scope,
                expense_id=row["expense_id"],
                name=row["name"],
                category=row["category"],
                activity_id=row["activity_id"],
                wbs_id=row["wbs_id"],
                expense_date=row["expense_date"],
                planned_cost=_parse_decimal(row["planned_cost"]),
                actual_cost=_parse_decimal(row["actual_cost"]),
                remaining_cost=_parse_decimal(row["remaining_cost"]),
                currency=row["currency"],
                note=row["note"],
            )
            self.expense_service.save(expense)
            created.append(row["expense_id"])
        return created

    @staticmethod
    def _wbs_apply_order(rows: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
        by_id = {row["wbs_id"]: row for row in rows}

        def depth(row: Mapping[str, Any]) -> int:
            value = 0
            parent = row["parent_wbs_id"]
            seen: set[str] = set()
            while parent in by_id and parent not in seen:
                seen.add(parent)
                value += 1
                parent = by_id[parent]["parent_wbs_id"]
            return value

        return sorted(rows, key=lambda row: (depth(row), row["wbs_id"]))

    @staticmethod
    def _calendar_apply_order(
        rows: Sequence[Mapping[str, Any]]
    ) -> list[Mapping[str, Any]]:
        """Order calendars bases-first so an inheritance reference resolves."""
        by_identity = {
            (row["calendar_id"], row["calendar_version"]): row for row in rows
        }

        def depth(row: Mapping[str, Any]) -> int:
            value = 0
            cursor = (row["base_calendar_id"], row["base_calendar_version"])
            seen: set[tuple[str, str]] = set()
            while cursor in by_identity and cursor not in seen:
                seen.add(cursor)
                value += 1
                parent = by_identity[cursor]
                cursor = (parent["base_calendar_id"], parent["base_calendar_version"])
            return value

        return sorted(
            rows,
            key=lambda row: (
                depth(row),
                row["calendar_id"],
                row["calendar_version"],
            ),
        )

    def _verify_relationships(
        self,
        scope: BackendScope,
        rows: Sequence[Mapping[str, Any]],
        context: AuthorizationContext,
    ) -> None:
        """Re-read the stored network so a silent write defect cannot pass."""
        assert self.relationship_api is not None
        stored = {
            dto["relationship"]["relationship_id"]: dto["relationship"]
            for dto in self.relationship_api.list(scope, auth_context=context)
        }
        for row in rows:
            item = stored.get(row["relationship_id"])
            if item is None:
                raise ExchangeError("EXCHANGE_RELATIONSHIP_NOT_PERSISTED")
            if (
                item["predecessor_id"],
                item["successor_id"],
                item["relationship_type"],
                item["lag_value"],
                item["lag_unit"],
            ) != (
                row["predecessor_id"],
                row["successor_id"],
                row["relationship_type"],
                row["lag_value"],
                row["lag_unit"],
            ):
                raise ExchangeError("EXCHANGE_RELATIONSHIP_VERIFICATION_FAILED")

    def imports(
        self,
        *,
        scope: BackendScope,
        context: AuthorizationContext,
        limit: int = 50,
    ) -> tuple[dict[str, Any], ...]:
        self._check(scope, context, Permission.PROJECT_READ)
        return tuple(
            run.as_dict()
            for run in self.store.list_runs(
                scope.tenant_id, scope.project_id, limit=limit
            )
        )

    def _validate_import(
        self,
        scope: BackendScope,
        dataset: str,
        content: str,
        import_format: str = "csv",
        root_policy: str = "reject",
    ) -> dict[str, Any]:
        spec = EXCHANGE_DATASETS.get(dataset)
        if spec is None:
            raise ExchangeError("EXCHANGE_DATASET_UNKNOWN")
        if not spec["importable"]:
            raise ExchangeError("EXCHANGE_DATASET_READ_ONLY")
        if root_policy not in WBS_ROOT_POLICIES:
            raise ExchangeError("EXCHANGE_WBS_ROOT_POLICY_UNKNOWN")
        if root_policy != "reject" and dataset != "wbs":
            raise ExchangeError("EXCHANGE_WBS_ROOT_POLICY_NOT_APPLICABLE")
        resolved = _format(import_format)
        if not isinstance(content, str) or not content.strip():
            empty = self._invalid(dataset, spec["columns"], 0, [], [
                {"row": 1, "field": "content", "code": "EXCHANGE_CONTENT_EMPTY"}
            ])
            empty["format"] = resolved
            return empty
        if len(content) > MAX_IMPORT_CHARS:
            raise ExchangeError("EXCHANGE_CONTENT_TOO_LARGE")

        columns = spec["columns"]
        if resolved == "csv":
            reader = csv.DictReader(io.StringIO(content))
            fieldnames = list(reader.fieldnames or [])
            source_rows: list[tuple[int, Mapping[str, Any]]] = list(
                enumerate(reader, start=2)
            )
        else:
            fieldnames, decoded = _decode_xlsx(content)
            source_rows = list(enumerate(decoded, start=2))

        errors: list[dict[str, Any]] = []
        for column in columns:
            if column not in fieldnames:
                errors.append(_row_error(1, column, "EXCHANGE_COLUMN_MISSING"))
        for column in fieldnames:
            if column not in columns:
                errors.append(_row_error(1, column, "EXCHANGE_COLUMN_UNKNOWN"))

        clean_rows: list[tuple[int, Mapping[str, Any]]] = []
        for offset, raw in source_rows:
            if None in raw:
                errors.append(_row_error(offset, "row", "EXCHANGE_ROW_ARITY"))
                continue
            if not any((value or "").strip() for value in raw.values()):
                continue
            clean_rows.append((offset, raw))

        if dataset == "resources":
            parsed, row_errors, root_plan = self._validate_resource_dataset(
                scope, clean_rows
            )
        else:
            parsed, row_errors, root_plan = self._validate_register_dataset(
                scope, dataset, clean_rows, root_policy=root_policy
            )
        errors.extend(row_errors)

        row_count = len(clean_rows)
        result = {
            "dataset": dataset,
            "format": resolved,
            "columns": list(columns),
            "row_count": row_count,
            "accepted": max(0, row_count - len({e["row"] for e in errors if e["row"] > 1})),
            "rejected": len({e["row"] for e in errors if e["row"] > 1}),
            "valid": not errors,
            "errors": errors,
            "rows": [
                {key: value for key, value in row.items() if key != "_row"}
                for row in parsed[:PREVIEW_ROWS]
            ],
            "parsed_rows": parsed,
        }
        if root_plan is not None:
            result["root_plan"] = root_plan
            result["wbs_root"] = {"policy": root_policy, **root_plan}
        return result

    def _validate_resource_dataset(
        self, scope: BackendScope, rows: Sequence[tuple[int, Mapping[str, Any]]]
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]], None]:
        errors: list[dict[str, Any]] = []
        parsed: list[dict[str, Any]] = []
        for offset, raw in rows:
            row, row_errors = self._validate_resource_row(scope, offset, raw)
            errors.extend(row_errors)
            if not row_errors:
                parsed.append(row)

        existing = {
            item.resource_id: item
            for item in self.resource_repository.list(
                scope.tenant_id, scope.project_id, scope.project_revision
            )
        }
        incoming = {row["resource_id"]: row for row in parsed}
        for row in parsed:
            resource_id = row["resource_id"]
            if resource_id in existing:
                errors.append(
                    _row_error(row["_row"], "resource_id", "RESOURCE_ALREADY_EXISTS")
                )
            parent = row["parent_resource_id"]
            if parent is not None and parent not in existing and parent not in incoming:
                errors.append(
                    _row_error(row["_row"], "parent_resource_id", "RESOURCE_PARENT_NOT_FOUND")
                )
        duplicate_seen: set[str] = set()
        for row in parsed:
            if row["resource_id"] in duplicate_seen:
                errors.append(
                    _row_error(row["_row"], "resource_id", "RESOURCE_ID_DUPLICATE_IN_FILE")
                )
            duplicate_seen.add(row["resource_id"])
        cycles = self._cycles(existing, incoming)
        for resource_id in cycles:
            row = incoming.get(resource_id)
            if row is not None:
                errors.append(
                    _row_error(row["_row"], "parent_resource_id", "RESOURCE_HIERARCHY_CYCLE")
                )
        return parsed, errors, None

    def _validate_register_dataset(
        self,
        scope: BackendScope,
        dataset: str,
        rows: Sequence[tuple[int, Mapping[str, Any]]],
        *,
        root_policy: str = "reject",
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any] | None]:
        errors: list[dict[str, Any]] = []
        parsed: list[dict[str, Any]] = []
        validator = {
            "activities": self._validate_activity_row,
            "wbs": self._validate_wbs_row,
            "assignments": self._validate_assignment_row,
            "costs": self._validate_cost_row,
            "calendars": self._validate_calendar_row,
            "relationships": self._validate_relationship_row,
        }[dataset]
        for offset, raw in rows:
            row, row_errors = validator(offset, raw)
            errors.extend(row_errors)
            if not row_errors:
                parsed.append(row)

        root_plan: dict[str, Any] | None = None
        if dataset == "activities":
            self._check_activities(scope, parsed, errors)
        elif dataset == "wbs":
            root_plan = self._check_wbs(
                scope, parsed, errors, root_policy=root_policy
            )
        elif dataset == "assignments":
            self._check_assignments(scope, parsed, errors)
        elif dataset == "calendars":
            self._check_calendars(scope, parsed, errors)
        elif dataset == "relationships":
            self._check_relationships(scope, parsed, errors)
        else:
            self._check_costs(scope, parsed, errors)
        return parsed, errors, root_plan

    def _check_activities(
        self, scope: BackendScope, rows: Sequence[Mapping[str, Any]],
        errors: list[dict[str, Any]],
    ) -> None:
        existing = {item.activity_id for item in self.activity_repository.list(scope)}
        wbs_ids = {
            item.wbs_id
            for item in (
                self.wbs_repository.list(scope)
                if self.wbs_repository is not None
                else ()
            )
        }
        seen: set[str] = set()
        for row in rows:
            activity_id = row["activity_id"]
            if activity_id in existing:
                errors.append(
                    _row_error(row["_row"], "activity_id", "ACTIVITY_ALREADY_EXISTS")
                )
            if activity_id in seen:
                errors.append(
                    _row_error(row["_row"], "activity_id", "ACTIVITY_ID_DUPLICATE_IN_FILE")
                )
            seen.add(activity_id)
            wbs_id = row["wbs_id"]
            if wbs_id is not None and wbs_id not in wbs_ids:
                errors.append(
                    _row_error(row["_row"], "wbs_id", "ACTIVITY_WBS_NOT_FOUND")
                )

    @staticmethod
    def _wbs_effective_parent(
        row: Mapping[str, Any], plan: Mapping[str, Any] | None
    ) -> str | None:
        """Where this row really hangs once the file root has been resolved."""

        if plan is None:
            return row["parent_wbs_id"]
        if row["wbs_id"] == plan["source_root_id"] and row["parent_wbs_id"] is None:
            # A project-parent node has no sibling-code rule, whatever the action.
            return None
        parent = row["parent_wbs_id"]
        if plan["action"] == "map" and parent == plan["source_root_id"]:
            return str(plan["target_root_id"])
        return parent

    def _check_wbs(
        self,
        scope: BackendScope,
        rows: Sequence[Mapping[str, Any]],
        errors: list[dict[str, Any]],
        *,
        root_policy: str,
    ) -> dict[str, Any] | None:
        existing = {
            item.wbs_id: item
            for item in (
                self.wbs_repository.list(scope)
                if self.wbs_repository is not None
                else ()
            )
        }
        incoming = {row["wbs_id"]: row for row in rows}
        roots = [row for row in rows if row["parent_wbs_id"] is None]
        # ``uq_wbs_master_project_root`` allows exactly one project-parent node
        # per project, so the file's root has to be resolved against the target
        # root before any row is written: a conflict belongs in the preview,
        # not in a rolled-back apply.
        target_root = next(
            (
                item.wbs_id
                for item in existing.values()
                if item.parent_kind is WBSParentKind.PROJECT
            ),
            None,
        )
        plan: dict[str, Any] | None = None
        if roots:
            for extra in roots[1:]:
                errors.append(
                    _row_error(extra["_row"], "parent_wbs_id", "WBS_MULTIPLE_SOURCE_ROOTS")
                )
            root_row = roots[0]
            root_id = str(root_row["wbs_id"])
            if len(roots) == 1:
                if target_root is None:
                    plan = {
                        "action": "create",
                        "source_root_id": root_id,
                        "target_root_id": root_id,
                        "notes": [
                            "the target project has no WBS root, so the file root "
                            "becomes the project-parent node"
                        ],
                    }
                elif root_id == target_root:
                    plan = {
                        "action": "reuse",
                        "source_root_id": root_id,
                        "target_root_id": root_id,
                        "notes": [
                            "the file root and the target project root are the same "
                            "node; only its children are written"
                        ],
                    }
                elif root_policy == "map":
                    plan = {
                        "action": "map",
                        "source_root_id": root_id,
                        "target_root_id": target_root,
                        "notes": [
                            "the file root row is not written; its children attach to "
                            "the target project root " + str(target_root),
                            "the target root keeps its own code, name and sequence: no "
                            "existing WBS node is overwritten",
                        ],
                    }
                else:
                    errors.append(
                        _row_error(root_row["_row"], "parent_wbs_id", "WBS_ROOT_CONFLICT")
                    )
        seen: set[str] = set()
        for row in rows:
            wbs_id = str(row["wbs_id"])
            claims_root = (
                plan is not None
                and wbs_id == plan["source_root_id"]
                and row["parent_wbs_id"] is None
            )
            if wbs_id in seen:
                errors.append(
                    _row_error(row["_row"], "wbs_id", "WBS_ID_DUPLICATE_IN_FILE")
                )
            seen.add(wbs_id)
            if claims_root and wbs_id in existing and plan is not None:
                if plan["action"] != "reuse":
                    # The identity the file calls its root already belongs to an
                    # ordinary node: absorbing it would re-parent live data.
                    errors.append(
                        _row_error(row["_row"], "wbs_id", "WBS_ROOT_IDENTITY_COLLISION")
                    )
            elif not claims_root and wbs_id == target_root:
                errors.append(
                    _row_error(row["_row"], "wbs_id", "WBS_ROOT_IDENTITY_COLLISION")
                )
            elif wbs_id in existing:
                errors.append(_row_error(row["_row"], "wbs_id", "WBS_ALREADY_EXISTS"))
            parent = row["parent_wbs_id"]
            if parent is not None and parent not in existing and parent not in incoming:
                errors.append(
                    _row_error(row["_row"], "parent_wbs_id", "WBS_PARENT_NOT_FOUND")
                )
        parents: dict[str, str | None] = {wbs_id: None for wbs_id in existing}
        for row in rows:
            parents[str(row["wbs_id"])] = self._wbs_effective_parent(row, plan)
        for wbs_id in incoming:
            seen_path: set[str] = set()
            cursor: str | None = wbs_id
            while cursor is not None:
                if cursor in seen_path:
                    errors.append(
                        _row_error(
                            incoming[wbs_id]["_row"], "parent_wbs_id",
                            "WBS_HIERARCHY_CYCLE",
                        )
                    )
                    break
                seen_path.add(cursor)
                cursor = parents.get(cursor)
        sibling_codes: dict[str, set[str]] = {}
        for item in existing.values():
            if item.parent_kind is WBSParentKind.WBS and item.parent_wbs_id is not None:
                sibling_codes.setdefault(item.parent_wbs_id, set()).add(item.code)
        for row in rows:
            parent = self._wbs_effective_parent(row, plan)
            if parent is None:
                continue
            code = str(row["code"])
            taken = sibling_codes.setdefault(parent, set())
            if code in taken:
                errors.append(
                    _row_error(row["_row"], "code", "WBS_SIBLING_CODE_CONFLICT")
                )
            else:
                taken.add(code)
        return plan

    def _check_assignments(
        self, scope: BackendScope, rows: Sequence[Mapping[str, Any]],
        errors: list[dict[str, Any]],
    ) -> None:
        if self.assignment_service is None:
            raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
        existing = {
            item.assignment_id for item in self.assignment_service.list(scope)
        }
        activity_ids = {item.activity_id for item in self.activity_repository.list(scope)}
        resource_ids = {
            item.resource_id
            for item in self.resource_repository.list(
                scope.tenant_id, scope.project_id, scope.project_revision
            )
        }
        seen: set[str] = set()
        for row in rows:
            assignment_id = row["assignment_id"]
            if assignment_id in existing:
                errors.append(
                    _row_error(row["_row"], "assignment_id", "ASSIGNMENT_ALREADY_EXISTS")
                )
            if assignment_id in seen:
                errors.append(
                    _row_error(
                        row["_row"], "assignment_id", "ASSIGNMENT_ID_DUPLICATE_IN_FILE"
                    )
                )
            seen.add(assignment_id)
            if row["activity_id"] not in activity_ids:
                errors.append(
                    _row_error(row["_row"], "activity_id", "ASSIGNMENT_ACTIVITY_NOT_FOUND")
                )
            if row["resource_id"] not in resource_ids:
                errors.append(
                    _row_error(row["_row"], "resource_id", "ASSIGNMENT_RESOURCE_NOT_FOUND")
                )

    def _check_costs(
        self, scope: BackendScope, rows: Sequence[Mapping[str, Any]],
        errors: list[dict[str, Any]],
    ) -> None:
        if self.expense_service is None:
            raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
        existing = {item.expense_id for item in self.expense_service.list(scope)}
        activity_ids = {item.activity_id for item in self.activity_repository.list(scope)}
        wbs_ids = {
            item.wbs_id
            for item in (
                self.wbs_repository.list(scope)
                if self.wbs_repository is not None
                else ()
            )
        }
        seen: set[str] = set()
        for row in rows:
            expense_id = row["expense_id"]
            if expense_id in existing:
                errors.append(
                    _row_error(row["_row"], "expense_id", "EXPENSE_ALREADY_EXISTS")
                )
            if expense_id in seen:
                errors.append(
                    _row_error(row["_row"], "expense_id", "EXPENSE_ID_DUPLICATE_IN_FILE")
                )
            seen.add(expense_id)
            activity_id = row["activity_id"]
            if activity_id is not None and activity_id not in activity_ids:
                errors.append(
                    _row_error(row["_row"], "activity_id", "EXPENSE_ACTIVITY_NOT_FOUND")
                )
            wbs_id = row["wbs_id"]
            if wbs_id is not None and wbs_id not in wbs_ids:
                errors.append(
                    _row_error(row["_row"], "wbs_id", "EXPENSE_WBS_NOT_FOUND")
                )

    def _check_calendars(
        self, scope: BackendScope, rows: Sequence[Mapping[str, Any]],
        errors: list[dict[str, Any]],
    ) -> None:
        if self.calendar_api is None:
            raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
        existing = {
            (item.calendar_id, item.calendar_version)
            for item in self.calendar_api.calendar_repository.list(scope)
        }
        incoming: dict[tuple[str, str], Mapping[str, Any]] = {}
        for row in rows:
            identity = (row["calendar_id"], row["calendar_version"])
            if identity in existing:
                errors.append(
                    _row_error(row["_row"], "calendar_id", "CALENDAR_ALREADY_EXISTS")
                )
            if identity in incoming:
                errors.append(
                    _row_error(
                        row["_row"], "calendar_id", "CALENDAR_ID_DUPLICATE_IN_FILE"
                    )
                )
            incoming[identity] = row
            base_id = row["base_calendar_id"]
            base_version = row["base_calendar_version"]
            if base_id is not None and (base_id, base_version) == identity:
                errors.append(
                    _row_error(
                        row["_row"], "base_calendar_id", "CALENDAR_CANNOT_INHERIT_ITSELF"
                    )
                )
            elif base_id is not None and (base_id, base_version) not in existing:
                if (base_id, base_version) not in incoming:
                    errors.append(
                        _row_error(
                            row["_row"], "base_calendar_id", "CALENDAR_BASE_NOT_FOUND"
                        )
                    )
        bases = {
            identity: (row["base_calendar_id"], row["base_calendar_version"])
            for identity, row in incoming.items()
        }
        for identity, row in incoming.items():
            if bases.get(identity) == identity:
                # Already reported as self-inheritance; one defect, one error.
                continue
            seen = {identity}
            cursor = bases.get(identity)
            while cursor is not None and cursor in bases:
                if cursor in seen:
                    errors.append(
                        _row_error(row["_row"], "base_calendar_id", "CALENDAR_BASE_CYCLE")
                    )
                    break
                seen.add(cursor)
                cursor = bases.get(cursor)

    def _check_relationships(
        self, scope: BackendScope, rows: Sequence[Mapping[str, Any]],
        errors: list[dict[str, Any]],
    ) -> None:
        if self.relationship_api is None:
            raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
        existing = list(self.relationship_api.repository.list(scope))
        existing_ids = {item.relationship_id for item in existing}
        activity_ids = {item.activity_id for item in self.activity_repository.list(scope)}
        links = {
            (item.predecessor_id, item.successor_id, item.relationship_type.value)
            for item in existing
        }
        adjacency: dict[str, set[str]] = {}
        for item in existing:
            adjacency.setdefault(item.predecessor_id, set()).add(item.successor_id)
        seen: set[str] = set()
        for row in rows:
            relationship_id = row["relationship_id"]
            if relationship_id in existing_ids:
                errors.append(
                    _row_error(
                        row["_row"], "relationship_id", "RELATIONSHIP_ALREADY_EXISTS"
                    )
                )
            if relationship_id in seen:
                errors.append(
                    _row_error(
                        row["_row"],
                        "relationship_id",
                        "RELATIONSHIP_ID_DUPLICATE_IN_FILE",
                    )
                )
            seen.add(relationship_id)
            for field in ("predecessor_id", "successor_id"):
                if row[field] not in activity_ids:
                    errors.append(
                        _row_error(row["_row"], field, "RELATIONSHIP_ACTIVITY_NOT_FOUND")
                    )
            link = (
                row["predecessor_id"],
                row["successor_id"],
                row["relationship_type"],
            )
            if link in links:
                errors.append(
                    _row_error(row["_row"], "relationship_type", "DUPLICATE_RELATIONSHIP")
                )
            links.add(link)
            adjacency.setdefault(row["predecessor_id"], set()).add(row["successor_id"])
        for row in rows:
            if _reaches(adjacency, row["successor_id"], row["predecessor_id"]):
                errors.append(
                    _row_error(row["_row"], "predecessor_id", "RELATIONSHIP_CYCLE")
                )

    def _validate_calendar_row(
        self, line: int, raw: Mapping[str, Any]
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        errors: list[dict[str, Any]] = []
        calendar_id = _raw_text(raw, "calendar_id")
        calendar_version = _raw_text(raw, "calendar_version")
        if not calendar_id or len(calendar_id) > 64:
            errors.append(_row_error(line, "calendar_id", "INVALID_CALENDAR_ID"))
        if not calendar_version or len(calendar_version) > 64:
            errors.append(
                _row_error(line, "calendar_version", "INVALID_CALENDAR_VERSION")
            )
        kind = _raw_text(raw, "kind")
        if kind not in CALENDAR_KINDS:
            errors.append(_row_error(line, "kind", "INVALID_CALENDAR_KIND"))
        calendar_type = _raw_text(raw, "calendar_type") or "project"
        if calendar_type not in CALENDAR_TYPES:
            errors.append(_row_error(line, "calendar_type", "INVALID_CALENDAR_TYPE"))
        base_id = _raw_text(raw, "base_calendar_id") or None
        base_version = _raw_text(raw, "base_calendar_version") or None
        if (base_id is None) != (base_version is None):
            errors.append(
                _row_error(
                    line, "base_calendar_id", "INCOMPLETE_BASE_CALENDAR_REFERENCE"
                )
            )
        present_text = _raw_text(raw, "definition_present").lower()
        if present_text and present_text not in {"true", "1", "yes", "false", "0", "no"}:
            errors.append(
                _row_error(
                    line, "definition_present", "INVALID_DEFINITION_PRESENT_FLAG"
                )
            )
        definition_present = present_text in {"true", "1", "yes"}

        definition: dict[str, Any] | None = None
        if definition_present:
            system = _raw_text(raw, "system") or "gregorian"
            if system not in CALENDAR_SYSTEMS:
                errors.append(_row_error(line, "system", "INVALID_CALENDAR_SYSTEM"))
            weekdays = _json_field(raw, "working_weekdays", line, errors)
            if (
                not isinstance(weekdays, list)
                or not weekdays
                or any(
                    isinstance(value, bool)
                    or not isinstance(value, int)
                    or not 0 <= value <= 6
                    for value in weekdays
                )
            ):
                errors.append(
                    _row_error(line, "working_weekdays", "INVALID_WORKING_WEEKDAYS")
                )
                weekdays = []
            holidays = _json_field(raw, "holidays", line, errors) or []
            if not isinstance(holidays, list) or any(
                not isinstance(value, str) for value in holidays
            ):
                errors.append(_row_error(line, "holidays", "INVALID_HOLIDAYS"))
                holidays = []
            intervals = _json_field(raw, "daily_intervals", line, errors) or {}
            if not isinstance(intervals, dict):
                errors.append(
                    _row_error(line, "daily_intervals", "INVALID_DAILY_INTERVALS")
                )
                intervals = {}
            if kind == "working-day" and intervals:
                errors.append(
                    _row_error(
                        line,
                        "daily_intervals",
                        "CALENDAR_DAILY_INTERVALS_UNSUPPORTED_FOR_KIND",
                    )
                )
            if kind == "working-time" and not intervals:
                errors.append(
                    _row_error(
                        line, "daily_intervals", "CALENDAR_DEFINITION_INTERVALS_REQUIRED"
                    )
                )
            factors: dict[str, str] = {}
            for field in (
                "hours_per_day",
                "hours_per_week",
                "hours_per_month",
                "hours_per_year",
            ):
                value = _decimal_field_value(raw, field, line, errors)
                if value is None:
                    errors.append(
                        _row_error(line, field, "CALENDAR_PERIOD_FACTOR_REQUIRED")
                    )
                    value = "0"
                factors[field] = value
            definition = {
                "system": system,
                "working_weekdays": sorted(set(weekdays)),
                "holidays": holidays,
                "time_period_factors": factors,
            }
            if kind == "working-time" and intervals:
                definition["daily_intervals"] = intervals

        raw_exceptions = _json_field(raw, "exceptions", line, errors) or []
        exceptions: list[dict[str, Any]] = []
        if not isinstance(raw_exceptions, list):
            errors.append(_row_error(line, "exceptions", "INVALID_EXCEPTIONS"))
            raw_exceptions = []
        for item in raw_exceptions:
            parsed_item, item_errors = _validate_calendar_exception(line, item)
            errors.extend(item_errors)
            if parsed_item is not None:
                exceptions.append(parsed_item)

        raw_rules = _json_field(raw, "work_hours", line, errors) or []
        work_hours: list[dict[str, Any]] = []
        if not isinstance(raw_rules, list):
            errors.append(_row_error(line, "work_hours", "INVALID_WORK_HOURS"))
            raw_rules = []
        for item in raw_rules:
            parsed_item, item_errors = _validate_work_hour_rule(line, item)
            errors.extend(item_errors)
            if parsed_item is not None:
                work_hours.append(parsed_item)

        return (
            {
                "_row": line,
                "calendar_id": calendar_id,
                "calendar_version": calendar_version,
                "name": _raw_text(raw, "name"),
                "kind": kind,
                "calendar_type": calendar_type,
                "base_calendar_id": base_id,
                "base_calendar_version": base_version,
                "definition": definition,
                "exceptions": exceptions,
                "work_hours": work_hours,
            },
            errors,
        )

    def _validate_relationship_row(
        self, line: int, raw: Mapping[str, Any]
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        errors: list[dict[str, Any]] = []
        relationship_id = _raw_text(raw, "relationship_id")
        if not relationship_id or len(relationship_id) > 64:
            errors.append(_row_error(line, "relationship_id", "INVALID_RELATIONSHIP_ID"))
        predecessor_id = _raw_text(raw, "predecessor_id")
        successor_id = _raw_text(raw, "successor_id")
        if not predecessor_id or not successor_id:
            errors.append(
                _row_error(line, "predecessor_id", "INVALID_RELATIONSHIP_ENDPOINT")
            )
        elif predecessor_id == successor_id:
            errors.append(_row_error(line, "successor_id", "SELF_RELATIONSHIP"))
        relationship_type = (
            _raw_text(raw, "relationship_type") or RelationshipType.FS.value
        )
        if relationship_type not in {item.value for item in RelationshipType}:
            errors.append(
                _row_error(line, "relationship_type", "INVALID_RELATIONSHIP_TYPE")
            )
        lag_unit = _raw_text(raw, "lag_unit") or DurationUnit.WORKING_DAY.value
        try:
            DurationUnit(lag_unit)
        except ValueError:
            errors.append(_row_error(line, "lag_unit", "INVALID_LAG_UNIT"))
        lag_value = _decimal_field_value(raw, "lag_value", line, errors)
        return (
            {
                "_row": line,
                "relationship_id": relationship_id,
                "predecessor_id": predecessor_id,
                "successor_id": successor_id,
                "relationship_type": relationship_type,
                "lag_value": lag_value if lag_value is not None else "0",
                "lag_unit": lag_unit,
            },
            errors,
        )

    def _validate_activity_row(
        self, line: int, raw: Mapping[str, Any]
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        errors: list[dict[str, Any]] = []
        activity_id = _raw_text(raw, "activity_id")
        if not activity_id or len(activity_id) > 64:
            errors.append(_row_error(line, "activity_id", "INVALID_ACTIVITY_ID"))
        activity_type = _raw_text(raw, "activity_type") or ActivityType.TASK_DEPENDENT.value
        try:
            ActivityType(activity_type)
        except ValueError:
            errors.append(_row_error(line, "activity_type", "INVALID_ACTIVITY_TYPE"))
        status = _raw_text(raw, "status") or ActivityStatus.NOT_STARTED.value
        try:
            ActivityStatus(status)
        except ValueError:
            errors.append(_row_error(line, "status", "INVALID_ACTIVITY_STATUS"))
        duration_unit = _raw_text(raw, "duration_unit") or DurationUnit.WORKING_DAY.value
        try:
            DurationUnit(duration_unit)
        except ValueError:
            errors.append(_row_error(line, "duration_unit", "INVALID_DURATION_UNIT"))
        duration = _decimal_field_value(raw, "duration_value", line, errors)
        if duration is not None and Decimal(duration) < 0:
            errors.append(_row_error(line, "duration_value", "INVALID_DURATION_VALUE"))
        percent = _decimal_field_value(raw, "percent_complete", line, errors)
        if percent is not None and not (Decimal("0") <= Decimal(percent) <= Decimal("100")):
            errors.append(_row_error(line, "percent_complete", "INVALID_PERCENT_COMPLETE"))
        wbs_id = _raw_text(raw, "wbs_id") or None
        if wbs_id is None:
            errors.append(_row_error(line, "wbs_id", "ACTIVITY_WBS_REQUIRED"))
        actual_start = _date_text(raw, "actual_start", line, errors)
        expected_finish = _date_text(raw, "expected_finish", line, errors)
        row = {
            "_row": line,
            "activity_id": activity_id,
            "name": _raw_text(raw, "name"),
            "activity_type": activity_type,
            "status": status,
            "actual_start": actual_start,
            "expected_finish": expected_finish,
            "duration_value": duration if duration is not None else "",
            "duration_unit": duration_unit,
            "percent_complete": percent,
            "wbs_id": wbs_id,
        }
        if duration is None:
            row["duration_value"] = ""
        return row, errors

    def _validate_wbs_row(
        self, line: int, raw: Mapping[str, Any]
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        errors: list[dict[str, Any]] = []
        wbs_id = _raw_text(raw, "wbs_id")
        if not wbs_id or len(wbs_id) > 64:
            errors.append(_row_error(line, "wbs_id", "INVALID_WBS_ID"))
        code = _raw_text(raw, "code")
        if not code or len(code) > 40:
            errors.append(_row_error(line, "code", "INVALID_WBS_CODE"))
        name = _raw_text(raw, "name")
        if not name:
            errors.append(_row_error(line, "name", "INVALID_WBS_NAME"))
        sequence_text = _raw_text(raw, "sequence_number") or "0"
        try:
            sequence = int(sequence_text)
            if sequence < 0 or str(sequence) != sequence_text.lstrip("+"):
                raise ValueError
            sequence_text = str(sequence)
        except ValueError:
            errors.append(
                _row_error(line, "sequence_number", "INVALID_WBS_SEQUENCE_NUMBER")
            )
            sequence_text = "0"
        return (
            {
                "_row": line,
                "wbs_id": wbs_id,
                "code": code,
                "name": name,
                "parent_wbs_id": _raw_text(raw, "parent_wbs_id") or None,
                "sequence_number": sequence_text,
            },
            errors,
        )

    def _validate_assignment_row(
        self, line: int, raw: Mapping[str, Any]
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        errors: list[dict[str, Any]] = []
        assignment_id = _raw_text(raw, "assignment_id")
        activity_id = _raw_text(raw, "activity_id")
        resource_id = _raw_text(raw, "resource_id")
        if not assignment_id or len(assignment_id) > 64:
            errors.append(_row_error(line, "assignment_id", "INVALID_ASSIGNMENT_ID"))
        if not activity_id:
            errors.append(_row_error(line, "activity_id", "INVALID_ACTIVITY_ID"))
        if not resource_id:
            errors.append(_row_error(line, "resource_id", "INVALID_RESOURCE_ID"))
        values = {
            field: _decimal_field_value(raw, field, line, errors)
            for field in (
                "units",
                "actual_units",
                "remaining_units",
                "planned_cost",
                "actual_cost",
                "remaining_cost",
            )
        }
        return (
            {
                "_row": line,
                "assignment_id": assignment_id,
                "activity_id": activity_id,
                "resource_id": resource_id,
                "role_id": _raw_text(raw, "role_id") or None,
                **values,
                "unit": _raw_text(raw, "unit") or None,
                "currency": _raw_text(raw, "currency") or None,
                "calendar_id": _raw_text(raw, "calendar_id") or None,
            },
            errors,
        )

    def _validate_cost_row(
        self, line: int, raw: Mapping[str, Any]
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        errors: list[dict[str, Any]] = []
        expense_id = _raw_text(raw, "expense_id")
        name = _raw_text(raw, "name")
        category = _raw_text(raw, "category")
        if not expense_id or len(expense_id) > 64:
            errors.append(_row_error(line, "expense_id", "INVALID_EXPENSE_ID"))
        if not name:
            errors.append(_row_error(line, "name", "INVALID_EXPENSE_NAME"))
        if not category:
            errors.append(_row_error(line, "category", "INVALID_EXPENSE_CATEGORY"))
        expense_date = _date_text(raw, "expense_date", line, errors)
        values = {
            field: _decimal_field_value(raw, field, line, errors)
            for field in ("planned_cost", "actual_cost", "remaining_cost")
        }
        return (
            {
                "_row": line,
                "expense_id": expense_id,
                "name": name,
                "category": category,
                "activity_id": _raw_text(raw, "activity_id") or None,
                "wbs_id": _raw_text(raw, "wbs_id") or None,
                "expense_date": expense_date,
                **values,
                "currency": _raw_text(raw, "currency") or None,
                "note": _raw_text(raw, "note") or None,
            },
            errors,
        )

    def _validate_resource_row(
        self, scope: BackendScope, line: int, raw: Mapping[str, Any]
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        errors: list[dict[str, Any]] = []

        def text(field: str) -> str | None:
            value = (raw.get(field) or "").strip()
            return value or None

        resource_id = text("resource_id")
        if resource_id is None or len(resource_id) > 64:
            errors.append(_row_error(line, "resource_id", "INVALID_RESOURCE_ID"))
        name = text("name")
        if name is None or len(name) > 120:
            errors.append(_row_error(line, "name", "INVALID_RESOURCE_NAME"))
        resource_type = text("resource_type") or "labor"
        if resource_type not in RESOURCE_TYPES:
            errors.append(_row_error(line, "resource_type", "INVALID_RESOURCE_TYPE"))
        parent = text("parent_resource_id")
        calendar_id = text("calendar_id")
        if calendar_id is not None:
            known = {
                item.calendar_id
                for item in self.resource_api.calendar_repository.list(scope)
            }
            if calendar_id not in known:
                errors.append(
                    _row_error(line, "calendar_id", "RESOURCE_CALENDAR_NOT_FOUND")
                )
        units = text("default_units_per_time")
        if units is not None and (not _DECIMAL.match(units) or float(units) < 0):
            errors.append(
                _row_error(line, "default_units_per_time", "INVALID_RESOURCE_DEFAULT_UNITS")
            )
        email = text("email")
        if email is not None and ("@" not in email or len(email) > 160):
            errors.append(_row_error(line, "email", "INVALID_RESOURCE_EMAIL"))
        active_text = text("is_active")
        if active_text is None or active_text.lower() in {"true", "1", "yes"}:
            is_active = True
        elif active_text.lower() in {"false", "0", "no"}:
            is_active = False
        else:
            is_active = True
            errors.append(_row_error(line, "is_active", "INVALID_RESOURCE_ACTIVE_FLAG"))
        row = {
            "_row": line,
            "resource_id": resource_id or "",
            "name": name or "",
            "resource_type": resource_type,
            "parent_resource_id": parent,
            "calendar_id": calendar_id,
            "default_units_per_time": units,
            "unit_of_measure": text("unit_of_measure"),
            "email": email,
            "is_active": is_active,
        }
        return row, errors

    @staticmethod
    def _apply_order(rows: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
        """Order accepted rows parents-first so a parent exists before its child."""
        by_id = {row["resource_id"]: row for row in rows}

        def depth(row: Mapping[str, Any]) -> int:
            value = 0
            parent = row["parent_resource_id"]
            seen: set[str] = set()
            while parent in by_id and parent not in seen:
                seen.add(parent)
                value += 1
                parent = by_id[parent]["parent_resource_id"]
            return value

        return sorted(rows, key=lambda row: (depth(row), row["resource_id"]))

    @staticmethod
    def _cycles(
        existing: Mapping[str, P6Resource], incoming: Mapping[str, Mapping[str, Any]]
    ) -> set[str]:
        parents: dict[str, str | None] = {
            resource_id: item.parent_resource_id
            for resource_id, item in existing.items()
        }
        for resource_id, row in incoming.items():
            parents[resource_id] = row["parent_resource_id"]
        cyclic: set[str] = set()
        for resource_id in incoming:
            seen: set[str] = set()
            cursor: str | None = resource_id
            while cursor is not None:
                if cursor in seen:
                    cyclic.add(resource_id)
                    break
                seen.add(cursor)
                cursor = parents.get(cursor)
        return cyclic

    def _invalid(
        self,
        dataset: str,
        columns: Sequence[str],
        row_count: int,
        rows: list[dict[str, Any]],
        errors: list[dict[str, Any]],
    ) -> dict[str, Any]:
        return {
            "dataset": dataset,
            "columns": list(columns),
            "row_count": row_count,
            "accepted": 0,
            "rejected": 0,
            "valid": False,
            "errors": errors,
            "rows": rows,
            "parsed_rows": [],
        }

    def _record_run(
        self,
        *,
        scope: BackendScope,
        dataset: str,
        mode: str,
        content: str,
        import_format: str,
        actor_id: str,
        occurred_at: datetime,
        result: Mapping[str, Any],
        idempotency_key: str | None,
        commit: bool = True,
    ) -> ExchangeImportRun:
        content_sha = hashlib.sha256(content.encode("utf-8")).hexdigest()
        stored_result = {
            key: value
            for key, value in result.items()
            if key not in {"parsed_rows", "root_plan"}
        }
        stored_result["format"] = import_format
        run = ExchangeImportRun(
            tenant_id=scope.tenant_id,
            project_id=scope.project_id,
            run_id=self.store.next_run_id(scope.tenant_id, scope.project_id, dataset),
            dataset=dataset,
            mode=mode,
            row_count=int(result.get("row_count", 0)),
            accepted=int(result.get("accepted", 0)),
            rejected=int(result.get("rejected", 0)),
            content_sha256=content_sha,
            actor_id=actor_id,
            occurred_at=occurred_at.isoformat(),
            idempotency_key=idempotency_key,
            result=dict(stored_result),
        )
        self.store.save_run(run)
        if idempotency_key is not None and result.get("valid"):
            self.store.save_idempotency(
                ExchangeIdempotencyRecord(
                    tenant_id=scope.tenant_id,
                    project_id=scope.project_id,
                    idempotency_key=idempotency_key,
                    request_sha256=self._request_sha(dataset, content, import_format),
                    run_id=run.run_id,
                    occurred_at=occurred_at.isoformat(),
                )
            )
        if commit:
            commit_store = getattr(self.store, "commit", None)
            if callable(commit_store):
                commit_store()
        return run

    @staticmethod
    def _request_sha(
        dataset: str,
        content: str,
        import_format: str = "csv",
        root_policy: str = "reject",
    ) -> str:
        # The root policy changes what the same bytes would write, so it belongs
        # in the request fingerprint: a replay must not answer for a different
        # decision about the project root.
        return hashlib.sha256(
            f"{dataset}\n{import_format}\n{root_policy}\n{content}".encode("utf-8")
        ).hexdigest()

    def _check(
        self,
        scope: BackendScope,
        context: AuthorizationContext,
        permission: Permission,
    ) -> None:
        scope.validate()
        context.validate()
        if (
            context.tenant_id != scope.tenant_id
            or context.project_id != scope.project_id
        ):
            raise ExchangeAuthorizationError("CROSS_SCOPE_ACCESS")
        if not self.authorization_policy.is_allowed(context, permission):
            raise ExchangeAuthorizationError("EXCHANGE_PERMISSION_DENIED")


__all__ = [
    "ACTIVITY_COLUMNS",
    "ASSIGNMENT_COLUMNS",
    "CALENDAR_COLUMNS",
    "COST_COLUMNS",
    "EXCHANGE_DATASETS",
    "ExchangeAuthorizationError",
    "ExchangeError",
    "ExchangeService",
    "RELATIONSHIP_COLUMNS",
    "RESOURCE_COLUMNS",
    "RISK_COLUMNS",
    "WBS_COLUMNS",
    "WBS_ROOT_POLICIES",
]
