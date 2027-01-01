from __future__ import annotations

"""Unit 22b — Invalid Progress Dates over the routes the browser actually calls.

``tests/scheduling/test_schedule_checks.py`` walks Help p.52's three cases over
hand-built ``ScheduleResult``s. This file answers the question that a unit test cannot:
whether the served path - settings record, published snapshot, materialized calculation -
carries a data date far enough forward that the rule's calculated-date clauses get a
comparison to make, and whether the rule then names the activity instead of printing the
clean zero it printed while it read an ``early_start`` attribute no object publishes.

The project is the preview's own RPS demo, seeded by ``open_preview_runtime``. The activity
that makes the case is created through the shipped activity and relationship routes as a not
started successor of recorded completed work, because that is the shape Help describes: the
forward pass anchors in-progress work to the data date and lets logic hang off the actuals,
so a not started successor of finished work keeps a start in the past. Nothing here stubs the
composer, the publisher or the evaluator; the numbers come out of one calculation over the
routes Tools > Check Schedule uses.
"""

import json
from datetime import date, timedelta
from io import BytesIO

from construction_pm.activity_master_repository import SQLiteActivityMasterRepository
from construction_pm.backend_p0.models import BackendScope
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import DEMO_USERS_BY_ROLE, PREVIEW_TENANT_ID
from construction_pm.scheduling.activity import ActivityStatus

PROJECT = "preview-rps-01"
SNAPSHOT_CONTRACT = "p6-schedule-snapshot-api.v1"
QUERY_CONTRACT = "schedule-query.v1"
RULE = "INVALID_PROGRESS_DATE"
PROBE_ACTIVITY = "ZCB14-PAST"
PROBE_RELATIONSHIP = "ZCB14-PAST-FS"


def _request(app, method: str, path: str, *, body: bytes = b"", cookie: str | None = None):
    environ: dict[str, object] = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "CONTENT_LENGTH": str(len(body)),
        "wsgi.input": BytesIO(body),
    }
    if body:
        environ["CONTENT_TYPE"] = "application/json"
    if cookie is not None:
        environ["HTTP_COOKIE"] = f"cp_session={cookie}"
    captured: dict[str, object] = {}

    def start_response(status, response_headers) -> None:
        captured["status"] = status
        captured["headers"] = response_headers

    chunks = b"".join(app(environ, start_response))
    status = int(str(captured["status"]).split(" ", 1)[0])
    assert status in (200, 201), (method, path, status, chunks[:900])
    return json.loads(chunks) if chunks else None


def _ask(runtime, cookie: str, user_id: str, revision: int, query_id: str) -> dict[str, object]:
    """Publish a snapshot and query it, exactly as Tools > Check Schedule does.

    The client calls the two routes in this order and pins the query to the snapshot the
    publish returned, so the answer is the calculation over the settings record as stored at
    that moment - which is the whole point of moving the data date through the record rather
    than over an engine object.
    """
    published = _request(
        runtime.app,
        "POST",
        f"/api/projects/{PROJECT}/p6/schedule/snapshots",
        body=json.dumps({"contract_version": SNAPSHOT_CONTRACT, "timezone": "UTC"}).encode("utf-8"),
        cookie=cookie,
    )
    answer = _request(
        runtime.app,
        "POST",
        "/api/v1/schedule/query",
        body=json.dumps(
            {
                "contract_version": QUERY_CONTRACT,
                "query_id": query_id,
                "scope": {
                    "tenant_id": PREVIEW_TENANT_ID,
                    "project_id": PROJECT,
                    "project_revision": revision,
                },
                "requested_by": user_id,
                "query_text": "Show calculated schedule facts for this saved project snapshot.",
                "kind": "fact",
                "language": "en",
                "constraints": {"snapshot_id": published["snapshot_id"]},
            }
        ).encode("utf-8"),
        cookie=cookie,
    )
    data = answer["data"] if isinstance(answer.get("data"), dict) else answer
    check = data["schedule_check"]
    rule = next((item for item in check["rules"] if item["rule_id"] == RULE), None)
    assert rule is not None, sorted(item["rule_id"] for item in check["rules"])
    findings = [
        item for item in check["findings"] if isinstance(item, dict) and item.get("rule_id") == RULE
    ]
    unrun = {item["rule_id"]: item["reason"] for item in check.get("not_run", [])}
    assert RULE not in unrun, f"the progress-date analysis was left unrun: {unrun[RULE]}"
    return {
        "activities": data["activities"],
        "population": int(check["population"]["activities"]),
        "count": int(rule["count"]),
        "analysed": int(rule["analysed"]),
        "findings": findings,
    }


def test_a_not_started_activity_the_calculation_leaves_in_the_past_is_caught(
    tmp_path,
) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        revision = next(
            int(row["revision"])
            for row in runtime.store.project_rows()
            if row["project_id"] == PROJECT
        )
        session = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        cookie = str(session.session_id)
        user_id = str(getattr(session, "user_id", "preview-admin"))
        scope = BackendScope(PREVIEW_TENANT_ID, PROJECT, revision)
        master = SQLiteActivityMasterRepository(runtime.connection)

        settings = _request(
            runtime.app, "GET", f"/api/projects/{PROJECT}/p6/schedule/settings", cookie=cookie
        )
        stored_date = date.fromisoformat(settings["schedule_options"]["data_date"])

        # At rest the demo project is a clean schedule: every activity the rule can judge is
        # judged and nothing contradicts the stored data date. The old read agreed with that
        # for the wrong reason - it compared nothing - so the scenario has to create the case.
        at_rest = _ask(runtime, cookie, user_id, revision, "u22b-at-rest")
        assert at_rest["count"] == 0, at_rest["findings"]
        assert at_rest["analysed"] == at_rest["population"] == len(master.list(scope))

        completed = [
            item
            for item in master.list(scope)
            if item.status is ActivityStatus.COMPLETED and item.actual_finish is not None
        ]
        assert completed, "the preview project is expected to carry completed work"
        anchor = max(completed, key=lambda item: item.actual_finish)
        wbs_id = str(
            runtime.connection.execute(
                "SELECT wbs_id FROM wbs_master WHERE tenant_id=? AND project_id=? LIMIT 1",
                (PREVIEW_TENANT_ID, PROJECT),
            ).fetchone()[0]
        )
        _request(
            runtime.app,
            "POST",
            f"/api/projects/{PROJECT}/p6/activities",
            body=json.dumps(
                {
                    "contract_version": "p6-activity-master-api.v1",
                    "activity_id": PROBE_ACTIVITY,
                    "name": "Not started successor of completed work",
                    "short_name": PROBE_ACTIVITY,
                    "duration_unit": "working-day",
                    "duration_value": "2",
                    "percent_complete_type": "DURATION",
                    "activity_type": "Task Dependent",
                    "status": "Not Started",
                    "status_code": "Planned",
                    "wbs_id": wbs_id,
                }
            ).encode("utf-8"),
            cookie=cookie,
        )
        _request(
            runtime.app,
            "POST",
            f"/api/projects/{PROJECT}/p6/relationships",
            body=json.dumps(
                {
                    "relationship_id": PROBE_RELATIONSHIP,
                    "predecessor_id": anchor.activity_id,
                    "successor_id": PROBE_ACTIVITY,
                    "relationship_type": "FS",
                    "lag_value": "0",
                    "lag_unit": "working-day",
                }
            ).encode("utf-8"),
            cookie=cookie,
        )

        # Move the data date through the same record the Schedule Options tab saves. The
        # calculation that follows is bound to it: the in-progress anchor's remaining work and
        # every successor of it are re-placed after the new date, while the not started
        # successor of recorded actuals keeps its past start - Help's first invalid case.
        moved = stored_date + timedelta(days=120)
        body = {
            "contract_version": "p6-project-schedule-settings-api.v1",
            "expected_record_revision": settings["record_revision"],
            "mode": settings["mode"],
            "project_calendar_id": settings["project_calendar"]["calendar_id"],
            "project_calendar_version": settings["project_calendar"]["calendar_version"],
            "project_calendar_system": settings["project_calendar"].get("system"),
            "project_start": settings["project_start"],
            "project_finish": settings.get("project_finish"),
            "schedule_options": {**settings["schedule_options"], "data_date": moved.isoformat()},
            "project_leveling_priority": settings.get("project_leveling_priority", 10),
            "link_planned_and_at_completion": settings.get("link_planned_and_at_completion", False),
        }
        saved = _request(
            runtime.app,
            "POST",
            f"/api/projects/{PROJECT}/p6/schedule/settings",
            body=json.dumps(body).encode("utf-8"),
            cookie=cookie,
        )
        assert saved["schedule_options"]["data_date"] == moved.isoformat(), saved

        after = _ask(runtime, cookie, user_id, revision, "u22b-after-move")
        assert after["population"] == at_rest["population"] + 1, after["population"]
        # The new activity is inside the analysis rather than outside it: a row the rule could
        # not judge would leave the base, and the base is what the published percentage divides.
        assert after["analysed"] == after["population"], after
        assert after["count"] == 1, after["findings"]
        finding = after["findings"][0]
        assert finding["activity_id"] == PROBE_ACTIVITY, finding
        assert finding["details"]["case"] == "SCHEDULED_START_BEFORE_DATA_DATE", finding
        assert finding["details"]["data_date"] == moved.isoformat(), finding
        served = after["activities"][PROBE_ACTIVITY]
        assert date.fromisoformat(served["start"]) < moved, served
        # Only the calculated clause fired. Help's actual-date clauses still judge the recorded
        # progress against the moved date, and pulling the date forward leaves them clean.
        assert {item["activity_id"] for item in at_rest["findings"]} == set()
    finally:
        runtime.close()
