"""The preview's Tools > Summarize rolls real rows for its "current project" choice.

Ch. 11, "Select a baseline for summarization" (printed page 11 of 31, register page 434,
``docs/reference/help/engineering-v26/pages.txt:23527-23532``): "In the Project Baseline field, select
the baseline you want to use to summarize baseline project data. If you want to use the current project
to summarize baseline project data, select the current project." Help offers the live choice as an
answer that produces baseline numbers, so a run that names it has to store rows.

``tests/test_summarize.py`` and ``tests/test_summarize_baseline_source.py`` already pin that roll at the
service boundary, but they hand ``summarize_project`` a current source of their own making. The
scenario S4 witness at ``apps/web/e2e/tools005b-baseline-source-v26.mjs`` drives the composed preview
instead and found it storing nothing: the run answered "Baseline rows stored: 0 ... holds no activity
rows" for ``preview-rps-01``, a project whose current state the Add button turns into baseline rows on
the same click. The reason is the composition, not the roll: ``p6_baseline_current_source`` pointed at
the ``p6_current_activity_value`` register, and no preview route, fixture or seed ever writes that
table, so the live half could only ever read an empty register. Production reads the captured state
instead (``production_runtime.py:1363`` wires ``CapturedStateBaselineCurrentSource`` and the same object
serves conversion, update and summarize), so the deployed app and the preview disagreed about what "the
current project" contains.

This file therefore runs the preview's own HTTP routes: name a currency through the Add button, assign
the live slot, click Summarize, and require the register to hold rows whose source is the live choice
with no baseline id. Two honest limits travel with it and are pinned too: with nothing priced and no
stored baseline there is no currency to roll a budget in, so the live run stores nothing and says so, and
with nothing assigned the field writes no baseline at all. Reverting only the wiring line, with these
three cases unchanged, turns the first red with ``assigned-baseline-has-no-activity-rows`` and leaves the
other two green (``gates/t005b-preview-live-source-mutant.log``, printed by
``gates/t005b-live-source-control.py``, which restores the file byte-identically); the green set is
``gates/t005b-preview-live-source-green.log``.
"""

from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path

from construction_pm.p6_baseline_assignment_api import (
    P6_BASELINE_ASSIGNMENT_API_VERSION,
)
from construction_pm.p6_baseline_capture_api import P6_BASELINE_CAPTURE_API_VERSION
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import DEMO_USERS_BY_ROLE
from construction_pm.summarize import (
    SUMMARIZE_CONTRACT,
    SUMMARIZE_NOTE_BASELINE_HAS_NO_ACTIVITY_ROWS,
)

PROJECT = "preview-rps-01"
ROLES = f"/api/projects/{PROJECT}/p6/baselines/roles"
CAPTURE = f"/api/projects/{PROJECT}/p6/baselines/capture"
SUMMARIZE = f"/api/projects/{PROJECT}/p6/summarize"


def wsgi_call(app, method: str, path: str, *, body: bytes = b"", cookie: str | None = None):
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

    chunks = b"".join(app(environ, start_response))
    return int(str(captured["status"]).split(" ", 1)[0]), chunks


def _revision(runtime) -> int:
    return next(
        int(item["revision"])
        for item in runtime.store.project_rows()
        if item["project_id"] == PROJECT
    )


def _preview_app(tmp_path: Path):
    """The preview as a reviewer opens it, with the account the witness signs in as."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    session = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
    return runtime, session.session_id


def _assign_live(runtime, cookie: str, revision: int):
    body = json.dumps(
        {
            "contract_version": P6_BASELINE_ASSIGNMENT_API_VERSION,
            "source_kind": "CURRENT_PROJECT",
            "expected_revision": revision,
            "replace": False,
        }
    ).encode("utf-8")
    return wsgi_call(runtime.app, "POST", f"{ROLES}/PROJECT/assign", body=body, cookie=cookie)


def _slot(runtime, cookie: str):
    """The register's own answer for the PROJECT role, read the way the Cost window reads it."""

    status, raw = wsgi_call(
        runtime.app, "GET", f"/api/projects/{PROJECT}/p6/baselines/summary", cookie=cookie
    )
    assert status == 200, status
    return json.loads(raw)["roles"]["PROJECT"]


def _run_summarize(runtime, cookie: str):
    status, raw = wsgi_call(
        runtime.app,
        "POST",
        SUMMARIZE,
        body=json.dumps({"contract_version": SUMMARIZE_CONTRACT}).encode("utf-8"),
        cookie=cookie,
    )
    assert status == 200, (status, raw)
    return next(row for row in json.loads(raw)["projects"] if row["project_id"] == PROJECT)


def _capture(runtime, cookie: str, revision: int, name: str):
    """The Add button of ch. 6, which is what makes the project's currency a fact it stores."""

    status, raw = wsgi_call(
        runtime.app,
        "POST",
        CAPTURE,
        body=json.dumps(
            {
                "contract_version": P6_BASELINE_CAPTURE_API_VERSION,
                "baseline_id": "T5B-PV-1",
                "name": name,
                "baseline_type": "PRIMARY",
                "currency": "USD",
                "expected_revision": revision,
            }
        ).encode("utf-8"),
        cookie=cookie,
    )
    return status, raw


def test_a_live_choice_run_stores_baseline_rows_in_the_preview(tmp_path: Path) -> None:
    runtime, cookie = _preview_app(tmp_path)
    revision = _revision(runtime)

    # The preview project is dated but unpriced: naming no currency, the capture route itself answers
    # BASELINE_CAPTURE_CURRENCY_REQUIRED, which is the same fact that makes a live read of it empty —
    # P6BaselineCaptureService.current_baseline_rows passes requested_currency=None and falls back to the
    # currency the project's stored baselines carry. Storing one through the Add button therefore both
    # names a currency and makes the current window rollable, and ch. 11's live choice rolls it. The
    # capture is the product's own path, not a fixture insert, and the unpriced half is pinned separately
    # below so the fix cannot be read as "a live run always stores rows".
    capture_status, capture_body = _capture(runtime, cookie, revision, "TOOLS-005b currency carrier")
    assert capture_status in (200, 201), (capture_status, capture_body)

    assert _assign_live(runtime, cookie, _revision(runtime))[0] == 200
    slot = _slot(runtime, cookie)
    assert slot["source_kind"] == "CURRENT_PROJECT", slot
    assert slot["baseline_id"] is None, slot
    assert slot["assigned_at"], f"the live slot stored no assignment time: {slot}"

    item = _run_summarize(runtime, cookie)
    assert item["error"] is None, item
    # The defect was exactly here: the live source read a register no preview surface ever wrote, so
    # the run stored nothing and reported the empty-baseline note for a project that has a schedule.
    assert item["baseline_read"] is True, item
    assert item["baseline_notes"] == [], item
    assert item["baseline_source_kind"] == "CURRENT_PROJECT", item
    assert item["baseline_source_id"] is None, item
    assert item["baseline_rows_written"] > 0, item

    catalogue_status, catalogue_raw = wsgi_call(runtime.app, "GET", SUMMARIZE, cookie=cookie)
    assert catalogue_status == 200, catalogue_status
    catalogue = json.loads(catalogue_raw)
    rollup = catalogue["baseline_rollup"]
    assert len(rollup) == item["baseline_rows_written"], (len(rollup), item["baseline_rows_written"])
    assert all(row["source_kind"] == "CURRENT_PROJECT" for row in rollup), rollup[:3]
    # The register's columns are source_kind/source_id; a baseline_id key would read undefined and pass.
    assert all("baseline_id" not in row for row in rollup), rollup[:3]
    assert all(not row["source_id"] for row in rollup), rollup[:3]
    # The live half is rolled over the same tree as the current half, so every baseline row answers a
    # WBS node the current run also reported (ch. 11 printed p. 11 makes the field an input to this click).
    assert {row["wbs_id"] for row in rollup} <= {row["wbs_id"] for row in catalogue["rollup"]}, rollup[:3]


def test_an_unassigned_slot_run_stores_nothing_and_says_so(tmp_path: Path) -> None:
    """The fix must not turn an unread register into invented rows: an empty slot writes no baseline."""

    runtime, cookie = _preview_app(tmp_path)
    assert _slot(runtime, cookie) is None
    item = _run_summarize(runtime, cookie)
    assert item["baseline_rows_written"] == 0, item
    assert item["baseline_source_kind"] is None, item
    catalogue = json.loads(wsgi_call(runtime.app, "GET", SUMMARIZE, cookie=cookie)[1])
    assert catalogue["baseline_rollup"] == [], catalogue["baseline_rollup"][:3]
    assert catalogue["project_baseline"]["kind"] is None, catalogue["project_baseline"]
    assert catalogue["project_baseline"]["assigned_at"] is None, catalogue["project_baseline"]


def test_an_unpriced_project_still_reports_an_empty_live_source(tmp_path: Path) -> None:
    """The live choice rolls the current cost rollup, so an unpriced project honestly stores nothing.

    ``P6BaselineCaptureService.current_baseline_rows`` says a project with no measurable activity or no
    determinable currency yields no rows, and the Summarize run then reports
    ``assigned-baseline-has-no-activity-rows`` rather than inventing a budget. This is the case the first
    run of this file found, before it was understood as the fixture rather than the roll.
    """

    runtime, cookie = _preview_app(tmp_path)
    revision = _revision(runtime)
    assert _assign_live(runtime, cookie, revision)[0] == 200
    item = _run_summarize(runtime, cookie)
    assert item["baseline_source_kind"] == "CURRENT_PROJECT", item
    assert item["baseline_rows_written"] == 0, item
    assert item["baseline_notes"] == [SUMMARIZE_NOTE_BASELINE_HAS_NO_ACTIVITY_ROWS], item
