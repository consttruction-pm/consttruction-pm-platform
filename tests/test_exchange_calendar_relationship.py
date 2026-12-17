from __future__ import annotations

import csv
import io
import json
from pathlib import Path

from construction_pm.exchange_application import (
    ACTIVITY_COLUMNS,
    CALENDAR_COLUMNS,
    RELATIONSHIP_COLUMNS,
    RESOURCE_COLUMNS,
)
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import DEMO_USERS_BY_ROLE


CAL_SOURCE = "xchg-cal-src"
CAL_TARGET = "xchg-cal-dst"
REL_SOURCE = "xchg-rel-src"
REL_TARGET = "xchg-rel-dst"

BASE_DEFINITION = {
    "system": "gregorian",
    "working_weekdays": [0, 1, 2, 3, 4],
    "holidays": ["2026-03-21", "2026-03-22"],
    "time_period_factors": {
        "hours_per_day": "7.5",
        "hours_per_week": "37.5",
        "hours_per_month": "160",
        "hours_per_year": "2080",
    },
}
SHIFT_DEFINITION = {
    "system": "gregorian",
    "working_weekdays": [0, 1, 2, 3, 4, 5],
    "holidays": ["2026-12-25"],
    "daily_intervals": {
        "0": [["07:00", "12:00"], ["13:00", "18:00"]],
        "1": [["07:00", "12:00"], ["13:00", "18:00"]],
        "2": [["07:00", "12:00"], ["13:00", "18:00"]],
        "3": [["07:00", "12:00"], ["13:00", "18:00"]],
        "4": [["07:00", "12:00"], ["13:00", "18:00"]],
        "5": [["08:00", "13:00"]],
    },
    "time_period_factors": {
        "hours_per_day": "9",
        "hours_per_week": "50",
        "hours_per_month": "200",
        "hours_per_year": "2400",
    },
}


def _request(app, method: str, path: str, *, body: dict | None = None, cookie: str):
    raw = b"" if body is None else json.dumps(body).encode()
    captured: dict[str, object] = {}

    def start_response(status, headers) -> None:
        captured["status"] = status

    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path.partition("?")[0],
        "QUERY_STRING": path.partition("?")[2],
        "CONTENT_LENGTH": str(len(raw)),
        "wsgi.input": io.BytesIO(raw),
        "HTTP_COOKIE": f"cp_session={cookie}",
    }
    chunks = b"".join(app(environ, start_response))
    return int(str(captured["status"]).split(" ", 1)[0]), chunks


def _json(body: bytes) -> dict:
    return json.loads(body)


def _csv(rows: list[dict[str, object]], columns: tuple[str, ...]) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(columns), lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({column: row.get(column, "") for column in columns})
    return buffer.getvalue()


def _create_project(app, cookie: str, project_id: str, name: str) -> None:
    status, body = _request(
        app,
        "POST",
        "/api/projects",
        body={"project_id": project_id, "name": name},
        cookie=cookie,
    )
    assert status == 201, body[:400]


def _export(app, cookie: str, project_id: str, dataset: str) -> dict:
    status, body = _request(
        app,
        "GET",
        f"/api/projects/{project_id}/exchange/export?dataset={dataset}",
        cookie=cookie,
    )
    assert status == 200, body[:400]
    return _json(body)


def _rows(payload: dict) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(payload["content"])))


def _by_identity(rows: list[dict[str, str]]) -> dict[tuple[str, str], dict[str, str]]:
    return {(row["calendar_id"], row["calendar_version"]): row for row in rows}


def _preview(app, cookie: str, project_id: str, dataset: str, content: str) -> dict:
    status, body = _request(
        app,
        "POST",
        f"/api/projects/{project_id}/exchange/import/preview",
        body={"dataset": dataset, "content": content, "format": "csv"},
        cookie=cookie,
    )
    assert status == 200, body[:800]
    return _json(body)


def _apply(
    app, cookie: str, project_id: str, dataset: str, content: str, key: str
) -> tuple[int, dict]:
    status, body = _request(
        app,
        "POST",
        f"/api/projects/{project_id}/exchange/import",
        body={
            "dataset": dataset,
            "content": content,
            "idempotency_key": key,
            "format": "csv",
        },
        cookie=cookie,
    )
    return status, _json(body)


def _calendar(app, cookie: str, project_id: str, payload: dict) -> dict:
    status, body = _request(
        app,
        "POST",
        f"/api/projects/{project_id}/p6/calendars",
        body=payload,
        cookie=cookie,
    )
    assert status == 200, body[:400]
    return _json(body)


def _exception(
    app, cookie: str, project_id: str, calendar_id: str, version: str, payload: dict
) -> dict:
    status, body = _request(
        app,
        "POST",
        f"/api/projects/{project_id}/p6/calendars/{calendar_id}/{version}/exceptions",
        body=payload,
        cookie=cookie,
    )
    assert status == 200, body[:400]
    return _json(body)


def _work_hours(
    app, cookie: str, project_id: str, calendar_id: str, version: str, payload: dict
) -> dict:
    status, body = _request(
        app,
        "POST",
        f"/api/projects/{project_id}/p6/calendars/{calendar_id}/{version}/work-hours",
        body=payload,
        cookie=cookie,
    )
    assert status == 200, body[:400]
    return _json(body)


def _seed_source_calendars(app, cookie: str, project_id: str) -> None:
    _calendar(
        app,
        cookie,
        project_id,
        {
            "calendar_id": "CAL-BASE",
            "calendar_version": "v1",
            "calendar_type": "global",
            "kind": "working-day",
            "name": "Exchange global base",
            "definition": BASE_DEFINITION,
        },
    )
    # An inheriting calendar copies the base facts at creation time, so the
    # exported child carries both its own definition and its base reference.
    _calendar(
        app,
        cookie,
        project_id,
        {
            "calendar_id": "CAL-CHILD",
            "calendar_version": "v1",
            "calendar_type": "resource",
            "kind": "working-day",
            "name": "Exchange resource calendar",
            "base_calendar_id": "CAL-BASE",
            "base_calendar_version": "v1",
        },
    )
    _exception(
        app,
        cookie,
        project_id,
        "CAL-CHILD",
        "v1",
        {"date": "2026-07-01", "mode": "nonwork", "system": "gregorian"},
    )
    _calendar(
        app,
        cookie,
        project_id,
        {
            "calendar_id": "CAL-SHIFT",
            "calendar_version": "v1",
            "calendar_type": "project",
            "kind": "working-time",
            "name": "Exchange shift calendar",
            "definition": SHIFT_DEFINITION,
        },
    )
    _exception(
        app,
        cookie,
        project_id,
        "CAL-SHIFT",
        "v1",
        {
            "date": "2026-06-15",
            "mode": "detailed-work-hours",
            "intervals": [["09:00", "13:00"]],
            "system": "gregorian",
        },
    )
    _exception(
        app,
        cookie,
        project_id,
        "CAL-SHIFT",
        "v1",
        {"date": "2026-06-16", "mode": "total-work-hours", "total_work_hours": "4.5"},
    )
    _work_hours(
        app,
        cookie,
        project_id,
        "CAL-SHIFT",
        "v1",
        {"kind": "standard_work_week", "weekday": 0, "is_working_day": True},
    )
    _work_hours(
        app,
        cookie,
        project_id,
        "CAL-SHIFT",
        "v1",
        {
            "kind": "detailed_work_hours",
            "weekday": 1,
            "intervals": [["08:00", "12:00"], ["13:00", "17:00"]],
        },
    )
    _work_hours(
        app,
        cookie,
        project_id,
        "CAL-SHIFT",
        "v1",
        {"kind": "total_work_hours", "total_work_hours": "9"},
    )
    _calendar(
        app,
        cookie,
        project_id,
        {
            "calendar_id": "CAL-BARE",
            "calendar_version": "v1",
            "calendar_type": "project",
            "kind": "working-day",
            "name": "Exchange bare master",
        },
    )


def _activity_csv(project_id: str, activity_ids: list[str]) -> str:
    return _csv(
        [
            {
                "activity_id": activity_id,
                "name": f"Activity {activity_id}",
                "activity_type": "Task Dependent",
                "status": "Not Started",
                "duration_value": "5",
                "duration_unit": "working-day",
                "wbs_id": f"WBS-{project_id}",
            }
            for activity_id in activity_ids
        ],
        ACTIVITY_COLUMNS,
    )


def test_calendar_export_carries_identity_inheritance_definition_exceptions_and_work_hours(
    tmp_path: Path,
) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        cookie = admin.session_id
        _create_project(runtime.app, cookie, CAL_SOURCE, "Calendar source")
        _seed_source_calendars(runtime.app, cookie, CAL_SOURCE)

        payload = _export(runtime.app, cookie, CAL_SOURCE, "calendars")
        assert payload["columns"] == list(CALENDAR_COLUMNS)
        calendars = _by_identity(_rows(payload))

        base = calendars[("CAL-BASE", "v1")]
        assert base["calendar_type"] == "global"
        assert base["kind"] == "working-day"
        assert base["base_calendar_id"] == ""
        assert base["definition_present"] == "true"
        assert base["system"] == "gregorian"
        assert json.loads(base["working_weekdays"]) == [0, 1, 2, 3, 4]
        assert json.loads(base["holidays"]) == ["2026-03-21", "2026-03-22"]
        assert base["hours_per_day"] == "7.5"
        assert base["hours_per_week"] == "37.5"
        assert base["hours_per_month"] == "160"
        assert base["hours_per_year"] == "2080"

        child = calendars[("CAL-CHILD", "v1")]
        assert child["calendar_type"] == "resource"
        assert child["base_calendar_id"] == "CAL-BASE"
        assert child["base_calendar_version"] == "v1"
        assert child["definition_present"] == "true"
        assert [item["date"] for item in json.loads(child["exceptions"])] == ["2026-07-01"]

        shift = calendars[("CAL-SHIFT", "v1")]
        assert shift["kind"] == "working-time"
        assert json.loads(shift["daily_intervals"])["5"] == [["08:00:00", "13:00:00"]]
        exceptions = {item["date"]: item for item in json.loads(shift["exceptions"])}
        assert exceptions["2026-06-15"]["mode"] == "detailed-work-hours"
        assert exceptions["2026-06-15"]["intervals"] == [["09:00:00", "13:00:00"]]
        assert exceptions["2026-06-16"]["total_work_hours"] == "4.5"
        rules = {item["kind"]: item for item in json.loads(shift["work_hours"])}
        assert rules["standard_work_week"]["weekday"] == 0
        assert rules["standard_work_week"]["is_working_day"] is True
        assert rules["detailed_work_hours"]["intervals"] == [
            ["08:00", "12:00"],
            ["13:00", "17:00"],
        ]
        assert rules["total_work_hours"]["total_work_hours"] == "9"

        bare = calendars[("CAL-BARE", "v1")]
        assert bare["definition_present"] == "false"
        assert bare["working_weekdays"] == ""
        assert f"CALENDAR_DEFINITION_ABSENT:CAL-BARE:v1" in payload["warnings"]
    finally:
        runtime.close()


def test_calendar_import_round_trips_every_exported_field_into_an_isolated_project(
    tmp_path: Path,
) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        cookie = admin.session_id
        _create_project(runtime.app, cookie, CAL_SOURCE, "Calendar source")
        _seed_source_calendars(runtime.app, cookie, CAL_SOURCE)
        _create_project(runtime.app, cookie, CAL_TARGET, "Calendar target")

        source_payload = _export(runtime.app, cookie, CAL_SOURCE, "calendars")
        source_rows = _by_identity(_rows(source_payload))
        target_before = _by_identity(_rows(_export(runtime.app, cookie, CAL_TARGET, "calendars")))
        assert not set(source_rows) & set(target_before)

        # A resource cannot point at a calendar the target does not hold yet.
        resource = _csv(
            [
                {
                    "resource_id": "RES-CAL-1",
                    "name": "Calendar crew",
                    "resource_type": "labor",
                    "calendar_id": "CAL-SHIFT",
                    "is_active": "true",
                }
            ],
            RESOURCE_COLUMNS,
        )
        status, blocked = _apply(
            runtime.app, cookie, CAL_TARGET, "resources", resource, "res-before-cal"
        )
        assert status == 400, blocked
        assert {error["code"] for error in blocked["errors"]} == {
            "RESOURCE_CALENDAR_NOT_FOUND"
        }

        preview = _preview(
            runtime.app, cookie, CAL_TARGET, "calendars", source_payload["content"]
        )
        assert preview["valid"] is True, preview["errors"]

        status, applied = _apply(
            runtime.app, cookie, CAL_TARGET, "calendars", source_payload["content"], "cal-key-1"
        )
        assert status == 200, applied
        assert sorted(applied["created"]) == sorted(
            f"{calendar_id}:{version}" for calendar_id, version in source_rows
        )

        target_after = _by_identity(_rows(_export(runtime.app, cookie, CAL_TARGET, "calendars")))
        for identity, row in source_rows.items():
            assert target_after[identity] == row, identity
        # The target's own calendar was never replaced or merged.
        for identity, row in target_before.items():
            assert target_after[identity] == row, identity

        status, linked = _apply(
            runtime.app, cookie, CAL_TARGET, "resources", resource, "res-after-cal"
        )
        assert status == 200, linked
        assert linked["created"] == ["RES-CAL-1"]

        exported_resources = {
            row["resource_id"]: row
            for row in _rows(_export(runtime.app, cookie, CAL_TARGET, "resources"))
        }
        assert exported_resources["RES-CAL-1"]["calendar_id"] == "CAL-SHIFT"
    finally:
        runtime.close()


def test_calendar_import_never_replaces_an_existing_calendar(tmp_path: Path) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        cookie = admin.session_id
        _create_project(runtime.app, cookie, CAL_SOURCE, "Calendar source")
        _seed_source_calendars(runtime.app, cookie, CAL_SOURCE)
        _create_project(runtime.app, cookie, CAL_TARGET, "Calendar target")

        content = _export(runtime.app, cookie, CAL_SOURCE, "calendars")["content"]
        status, first = _apply(
            runtime.app, cookie, CAL_TARGET, "calendars", content, "cal-key-1"
        )
        assert status == 200, first
        stored = _rows(_export(runtime.app, cookie, CAL_TARGET, "calendars"))

        status, second = _apply(
            runtime.app, cookie, CAL_TARGET, "calendars", content, "cal-key-2"
        )
        assert status == 400, second
        codes = {error["code"] for error in second["errors"]}
        assert codes == {"CALENDAR_ALREADY_EXISTS"}
        assert _rows(_export(runtime.app, cookie, CAL_TARGET, "calendars")) == stored
    finally:
        runtime.close()


def test_calendar_import_reports_unknown_base_self_inheritance_and_cycles(
    tmp_path: Path,
) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        cookie = admin.session_id
        _create_project(runtime.app, cookie, CAL_TARGET, "Calendar target")

        def row(**overrides: object) -> dict[str, object]:
            base = {
                "calendar_id": "CAL-X",
                "calendar_version": "v1",
                "name": "Imported",
                "kind": "working-day",
                "calendar_type": "project",
                "definition_present": "false",
            }
            base.update(overrides)
            return base

        missing_base = _preview(
            runtime.app,
            cookie,
            CAL_TARGET,
            "calendars",
            _csv(
                [
                    row(
                        calendar_id="CAL-ORPHAN",
                        base_calendar_id="CAL-NOWHERE",
                        base_calendar_version="v1",
                    )
                ],
                CALENDAR_COLUMNS,
            ),
        )
        assert missing_base["valid"] is False
        assert {error["code"] for error in missing_base["errors"]} == {
            "CALENDAR_BASE_NOT_FOUND"
        }

        self_base = _preview(
            runtime.app,
            cookie,
            CAL_TARGET,
            "calendars",
            _csv(
                [
                    row(
                        calendar_id="CAL-SELF",
                        base_calendar_id="CAL-SELF",
                        base_calendar_version="v1",
                    )
                ],
                CALENDAR_COLUMNS,
            ),
        )
        assert self_base["valid"] is False
        assert {error["code"] for error in self_base["errors"]} == {
            "CALENDAR_CANNOT_INHERIT_ITSELF"
        }

        cycle = _preview(
            runtime.app,
            cookie,
            CAL_TARGET,
            "calendars",
            _csv(
                [
                    row(
                        calendar_id="CAL-A",
                        base_calendar_id="CAL-B",
                        base_calendar_version="v1",
                    ),
                    row(
                        calendar_id="CAL-B",
                        base_calendar_id="CAL-A",
                        base_calendar_version="v1",
                    ),
                ],
                CALENDAR_COLUMNS,
            ),
        )
        assert cycle["valid"] is False
        assert "CALENDAR_BASE_CYCLE" in {error["code"] for error in cycle["errors"]}
    finally:
        runtime.close()


def test_calendar_import_rolls_the_whole_batch_back_when_a_later_row_fails(
    tmp_path: Path,
) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        cookie = admin.session_id
        _create_project(runtime.app, cookie, CAL_TARGET, "Calendar target")

        # Both exceptions are individually valid, so only persistence can see
        # that they claim the same date with different facts.
        content = _csv(
            [
                {
                    "calendar_id": "CAL-CONFLICT",
                    "calendar_version": "v1",
                    "name": "Conflicting exceptions",
                    "kind": "working-day",
                    "calendar_type": "project",
                    "definition_present": "true",
                    "system": "gregorian",
                    "working_weekdays": "[0,1,2,3,4]",
                    "holidays": "[]",
                    "daily_intervals": "",
                    "hours_per_day": "8",
                    "hours_per_week": "40",
                    "hours_per_month": "160",
                    "hours_per_year": "2080",
                    "exceptions": json.dumps(
                        [
                            {
                                "date": "2026-08-03",
                                "mode": "nonwork",
                                "system": "gregorian",
                                "total_work_hours": None,
                                "intervals": [],
                            },
                            {
                                "date": "2026-08-03",
                                "mode": "total-work-hours",
                                "system": "gregorian",
                                "total_work_hours": "6",
                                "intervals": [],
                            },
                        ]
                    ),
                    "work_hours": "[]",
                }
            ],
            CALENDAR_COLUMNS,
        )
        preview = _preview(runtime.app, cookie, CAL_TARGET, "calendars", content)
        assert preview["valid"] is True, preview["errors"]

        status, failed = _apply(
            runtime.app, cookie, CAL_TARGET, "calendars", content, "cal-rollback"
        )
        assert status == 400, failed
        assert failed["errors"] == [
            {"row": 0, "field": "apply", "code": "EXCEPTION_IMMUTABLE_CONFLICT"}
        ]
        stored = _by_identity(_rows(_export(runtime.app, cookie, CAL_TARGET, "calendars")))
        assert ("CAL-CONFLICT", "v1") not in stored
    finally:
        runtime.close()


def test_relationship_import_round_trips_all_four_types_with_lag_and_lead(
    tmp_path: Path,
) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        cookie = admin.session_id
        _create_project(runtime.app, cookie, REL_SOURCE, "Relationship source")
        _create_project(runtime.app, cookie, REL_TARGET, "Relationship target")

        activity_ids = ["A100", "A101", "A102", "A103", "A104"]
        status, result = _apply(
            runtime.app,
            cookie,
            REL_SOURCE,
            "activities",
            _activity_csv(REL_SOURCE, activity_ids),
            "rel-src-activities",
        )
        assert status == 200, result

        relationships = _csv(
            [
                {
                    "relationship_id": "REL-1",
                    "predecessor_id": "A100",
                    "successor_id": "A101",
                    "relationship_type": "FS",
                    "lag_value": "2",
                    "lag_unit": "working-day",
                },
                {
                    "relationship_id": "REL-2",
                    "predecessor_id": "A101",
                    "successor_id": "A102",
                    "relationship_type": "SS",
                    "lag_value": "0",
                    "lag_unit": "working-hour",
                },
                {
                    "relationship_id": "REL-3",
                    "predecessor_id": "A102",
                    "successor_id": "A103",
                    "relationship_type": "FF",
                    "lag_value": "-3",
                    "lag_unit": "working-day",
                },
                {
                    "relationship_id": "REL-4",
                    "predecessor_id": "A103",
                    "successor_id": "A104",
                    "relationship_type": "SF",
                    "lag_value": "1.5",
                    "lag_unit": "working-hour",
                },
            ],
            RELATIONSHIP_COLUMNS,
        )
        status, result = _apply(
            runtime.app, cookie, REL_SOURCE, "relationships", relationships, "rel-src-1"
        )
        assert status == 200, result
        assert result["created"] == ["REL-1", "REL-2", "REL-3", "REL-4"]

        source_payload = _export(runtime.app, cookie, REL_SOURCE, "relationships")
        source_rows = {row["relationship_id"]: row for row in _rows(source_payload)}
        assert source_payload["row_count"] == 4
        assert source_rows["REL-3"]["lag_value"] == "-3"
        assert source_rows["REL-3"]["relationship_type"] == "FF"

        status, result = _apply(
            runtime.app,
            cookie,
            REL_TARGET,
            "activities",
            _activity_csv(REL_TARGET, activity_ids),
            "rel-dst-activities",
        )
        assert status == 200, result

        status, applied = _apply(
            runtime.app,
            cookie,
            REL_TARGET,
            "relationships",
            source_payload["content"],
            "rel-dst-1",
        )
        assert status == 200, applied
        assert applied["created"] == ["REL-1", "REL-2", "REL-3", "REL-4"]

        target_payload = _export(runtime.app, cookie, REL_TARGET, "relationships")
        assert target_payload["row_count"] == 4
        assert {row["relationship_id"]: row for row in _rows(target_payload)} == source_rows
    finally:
        runtime.close()


def test_relationship_import_rejects_orphans_duplicates_cycles_and_bad_types(
    tmp_path: Path,
) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        cookie = admin.session_id
        _create_project(runtime.app, cookie, REL_TARGET, "Relationship target")
        status, result = _apply(
            runtime.app,
            cookie,
            REL_TARGET,
            "activities",
            _activity_csv(REL_TARGET, ["A100", "A101"]),
            "rel-dst-activities",
        )
        assert status == 200, result

        def row(**overrides: object) -> dict[str, object]:
            base = {
                "relationship_id": "REL-X",
                "predecessor_id": "A100",
                "successor_id": "A101",
                "relationship_type": "FS",
                "lag_value": "0",
                "lag_unit": "working-day",
            }
            base.update(overrides)
            return base

        orphan = _preview(
            runtime.app,
            cookie,
            REL_TARGET,
            "relationships",
            _csv([row(successor_id="A999")], RELATIONSHIP_COLUMNS),
        )
        assert orphan["valid"] is False
        assert {error["code"] for error in orphan["errors"]} == {
            "RELATIONSHIP_ACTIVITY_NOT_FOUND"
        }

        duplicate = _preview(
            runtime.app,
            cookie,
            REL_TARGET,
            "relationships",
            _csv(
                [row(relationship_id="REL-A"), row(relationship_id="REL-B")],
                RELATIONSHIP_COLUMNS,
            ),
        )
        assert duplicate["valid"] is False
        assert {error["code"] for error in duplicate["errors"]} == {
            "DUPLICATE_RELATIONSHIP"
        }

        cycle = _preview(
            runtime.app,
            cookie,
            REL_TARGET,
            "relationships",
            _csv(
                [
                    row(relationship_id="REL-A"),
                    row(relationship_id="REL-B", predecessor_id="A101", successor_id="A100"),
                ],
                RELATIONSHIP_COLUMNS,
            ),
        )
        assert cycle["valid"] is False
        assert "RELATIONSHIP_CYCLE" in {error["code"] for error in cycle["errors"]}

        self_link = _preview(
            runtime.app,
            cookie,
            REL_TARGET,
            "relationships",
            _csv([row(successor_id="A100")], RELATIONSHIP_COLUMNS),
        )
        assert self_link["valid"] is False
        assert {error["code"] for error in self_link["errors"]} == {"SELF_RELATIONSHIP"}

        bad_type = _preview(
            runtime.app,
            cookie,
            REL_TARGET,
            "relationships",
            _csv([row(relationship_type="XX")], RELATIONSHIP_COLUMNS),
        )
        assert bad_type["valid"] is False
        assert {error["code"] for error in bad_type["errors"]} == {
            "INVALID_RELATIONSHIP_TYPE"
        }

        status, stored = _apply(
            runtime.app,
            cookie,
            REL_TARGET,
            "relationships",
            _csv([row(relationship_id="REL-OK")], RELATIONSHIP_COLUMNS),
            "rel-dst-ok",
        )
        assert status == 200, stored
        assert _export(runtime.app, cookie, REL_TARGET, "relationships")["row_count"] == 1
    finally:
        runtime.close()


def test_relationship_import_requires_activities_to_exist_first(tmp_path: Path) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        cookie = admin.session_id
        _create_project(runtime.app, cookie, REL_TARGET, "Relationship target")

        content = _csv(
            [
                {
                    "relationship_id": "REL-1",
                    "predecessor_id": "A100",
                    "successor_id": "A101",
                    "relationship_type": "FS",
                    "lag_value": "0",
                    "lag_unit": "working-day",
                }
            ],
            RELATIONSHIP_COLUMNS,
        )
        status, failed = _apply(
            runtime.app, cookie, REL_TARGET, "relationships", content, "rel-early"
        )
        assert status == 400, failed
        assert {error["code"] for error in failed["errors"]} == {
            "RELATIONSHIP_ACTIVITY_NOT_FOUND"
        }
        assert _export(runtime.app, cookie, REL_TARGET, "relationships")["row_count"] == 0
    finally:
        runtime.close()
