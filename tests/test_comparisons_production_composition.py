"""CUBI-003 end-to-end: the Comparisons window over the *deployed* preview application.

Nothing here is a stub of the window or of the engine. The WSGI target is
:func:`construction_pm.preview.server.build_preview_application` — the application the
preview server hands to ``WSGIRequestHandler``, which owns ``/login`` and delegates ``/api/…``
to the composed deployment app (:func:`build_project_lifecycle_wsgi_app`). The cookie every
call carries comes from the product's own login handler, the reflection comes from the
scenario line's own ``POST /api/projects/<source>/scenario/reflections``, the added activity
from ``POST /api/projects/<id>/p6/activities``, the deleted one from the audited
``POST /api/projects/<id>/p6/activity-operations`` delete journal, and the baseline from
``POST /api/projects/<id>/p6/baselines``. So a pass means the family is mounted in the
application the product actually runs, over operational data.

Three claims make the file worth running, and each is checked against a second source:

1. **the window shows what the engine computes** — a second
   :class:`ScenarioDifferenceService`, built independently over the same connection, is asked
   the same question at the capture instant the window itself reports and must agree byte for
   byte, run identity included;
2. **a recorded run is the scenario store's row** — ``SQLiteScenarioRepository`` is read
   directly and compared with what ``POST /p6/comparisons``, ``GET …/latest``,
   ``GET …/history`` and ``GET …/run/<id>`` answered, so the window cannot serve an answer
   that was never banked;
3. **the difference is the one the merge dialog plans** — the scenario line's own
   ``POST /api/projects/<reflection>/scenario/merge/preview`` accepts this window's
   ``run_id`` (its staleness guard compares revisions and the grid fingerprint) and plans
   exactly the activities the grid offered.

Help basis: G57535-02 page index 738 (printed "Page 2 of 79": compare projects against each
other or against their baselines in an additional activities column) and page index 634
(printed "Page 113 of 187": *Group Changes by*, the four statuses, *Field*, *Value before
merging*, *Value after merging*).
"""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from urllib.parse import parse_qs, quote

import pytest

from construction_pm.activity_master_repository import SQLiteActivityMasterRepository
from construction_pm.backend_p0.models import BackendScope
from construction_pm.comparisons_api import COMPARISONS_CONTRACT
from construction_pm.preview.runtime import (
    PreviewRepositories,
    open_preview_runtime,
)
from construction_pm.preview.server import build_preview_application
from construction_pm.preview.storage import PREVIEW_TENANT_ID, DemoUser
from construction_pm.scenario_diff import (
    DIFF_SERVICE_VERSION,
    GROUP_BY_ACTIVITY,
    GROUP_BY_SUBJECT_AREA,
    HELP_STATUS_LABEL,
    STATUS_ADDED,
    STATUS_NOT_IN_REFLECTION,
    STATUS_UPDATED,
    ScenarioDifferenceService,
)
from construction_pm.scenario_repository import (
    RUN_DIFFERENCE,
    SQLiteScenarioRepository,
    payload_digest,
)

SOURCE = "preview-rps-01"
REFLECTION_NAME = "Comparisons witness reflection"
ACTIVITY_CONTRACT = "p6-activity-master-api.v1"
OPERATION_CONTRACT = "p6-activity-operations.v1"
BASELINE_ID = "cmp-witness-bl"

# The preview has no global_admin persona (the platform owner is reachable only through the
# token-gated private login), so the owner account is composed here exactly as the scenario
# line's own HTTP test composes it: the merge step needs it, this window does not.
OWNER = DemoUser(
    "comparisons-witness-owner",
    "Owner",
    "مالک",
    "owner",
    frozenset({"global_admin", "project_admin"}),
)


# ------------------------------------------- the deployed application, over WSGI


def _request(
    app,
    method: str,
    path: str,
    *,
    body: object = None,
    cookie: str | None = None,
    form: str | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict, dict]:
    """One WSGI call against the deployed application: status, decoded JSON, headers."""

    route, marker, query = path.partition("?")
    environ: dict[str, object] = {
        "REQUEST_METHOD": method,
        "PATH_INFO": route,
        "QUERY_STRING": query if marker else "",
        "SERVER_NAME": "preview",
        "SERVER_PORT": "80",
        "HTTP_HOST": "preview",
        "wsgi.url_scheme": "http",
        "wsgi.input": BytesIO(b""),
        "CONTENT_LENGTH": "0",
    }
    raw = b""
    if form is not None:
        raw = form.encode("utf-8")
        environ["CONTENT_TYPE"] = "application/x-www-form-urlencoded"
    elif body is not None:
        raw = json.dumps(body).encode("utf-8")
        environ["CONTENT_TYPE"] = "application/json"
    if raw:
        environ["wsgi.input"] = BytesIO(raw)
        environ["CONTENT_LENGTH"] = str(len(raw))
    if cookie is not None:
        environ["HTTP_COOKIE"] = f"cp_session={cookie}"
    for key, value in (headers or {}).items():
        environ["HTTP_" + key.upper().replace("-", "_")] = value

    seen: dict[str, object] = {}

    def start_response(status, response_headers, exc_info=None) -> None:
        seen["status"] = status
        seen["headers"] = dict(response_headers)

    chunks = b"".join(app(environ, start_response))
    status = int(str(seen["status"]).split(" ", 1)[0])
    try:
        payload = json.loads(chunks or b"{}")
    except json.JSONDecodeError:
        payload = {"_raw": chunks[:400].decode("utf-8", "replace")}
    return status, payload, dict(seen["headers"])


def _login(app, role: str) -> str:
    """The product's own login step: POST /login, read the ``cp_session`` cookie back."""

    status, _payload, headers = _request(app, "POST", "/login", form=f"role={role}&next=/")
    assert status == 303, (role, status, headers)
    raw = str(headers.get("Set-Cookie", ""))
    cookie_value = parse_qs(raw.split(";", 1)[0]).get("cp_session", [""])[0]
    assert cookie_value, (role, raw)
    return cookie_value


@pytest.fixture(scope="module")
def deployment(tmp_path_factory):
    root = tmp_path_factory.mktemp("comparisons-preview")
    runtime = open_preview_runtime(
        root / "preview.sqlite3",
        web_root=_web_root(root),
        reset=True,
    )
    try:
        yield runtime
    finally:
        runtime.close()


def _web_root(base: Path) -> Path:
    """The real built Web root when the checkout has it, a minimal build otherwise.

    ``PreviewApplication`` refuses to exist without one, and it is the wrapper that owns
    ``/login``, so the login cookie this file needs cannot come from anywhere else.
    """

    repository = Path(__file__).resolve().parents[1] / "apps" / "web"
    if (repository / "dist" / "web" / "src" / "landing-entry.js").exists():
        return repository
    scratch = base / "web"
    source = scratch / "dist" / "web" / "src"
    source.mkdir(parents=True, exist_ok=True)
    (source / "landing-entry.js").write_text("export {};\n", encoding="utf-8")
    for name, marker in (
        ("app.html", "app"),
        ("enterprise.html", "cubi-app"),
        ("ai-workbench.html", "aiw-root"),
    ):
        (scratch / name).write_text(
            f'<!doctype html><html><body><div id="{marker}"></div></body></html>\n',
            encoding="utf-8",
        )
    (scratch / "styles.css").write_text("body { margin: 0; }\n", encoding="utf-8")
    (scratch / "ai-workbench.css").write_text(".aiw-shell { min-height: 100vh; }\n", encoding="utf-8")
    (scratch / "cubi-platform-logo-primary.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1"></svg>\n', encoding="utf-8"
    )
    return scratch


@pytest.fixture(scope="module")
def app(deployment):
    """The application the preview server serves, not the inner deployment app."""

    return build_preview_application(deployment)


@pytest.fixture(scope="module")
def cookies(app, deployment):
    out = {role: _login(app, role) for role in ("admin", "planner", "viewer", "newcomer")}
    out["owner"] = deployment.sessions.create(OWNER).session_id
    return out


# ------------------------------------------------------------- operational helpers


def _scope(runtime, session_id: str, project_id: str) -> BackendScope:
    summary = runtime.lifecycle_api.get_project(
        session_id, project_id, now=datetime.now(timezone.utc)
    )
    return BackendScope(PREVIEW_TENANT_ID, project_id, summary.revision)


def _activities(runtime, session_id: str, project_id: str) -> list:
    return list(
        SQLiteActivityMasterRepository(runtime.connection).list(
            _scope(runtime, session_id, project_id)
        )
    )


def _edit_activity(runtime, session_id: str, project_id: str, activity_id: str, **changes) -> None:
    """One real schedule edit through the canonical repository, as the dialog's page writes it."""

    rows = SQLiteActivityMasterRepository(runtime.connection)
    record = next(
        item
        for item in rows.list(_scope(runtime, session_id, project_id))
        if item.activity_id == activity_id
    )
    rows.save(replace(record, **changes), expected_revision=record.record_revision)


def _add_activity(runtime, app, session_id: str, project_id: str, activity_id: str) -> str:
    """Add through the product's activity route, so the row is written the product way."""

    wbs_id = _activities(runtime, session_id, project_id)[0].wbs_id
    status, payload, _ = _request(
        app,
        "POST",
        f"/api/projects/{project_id}/p6/activities",
        body={
            "contract_version": ACTIVITY_CONTRACT,
            "activity_id": activity_id,
            "name": "Comparisons witness activity",
            "wbs_id": wbs_id,
            "duration_value": "5",
            "duration_unit": "working-day",
        },
        cookie=session_id,
    )
    assert status == 201, (status, payload)
    return str(payload["activity"]["activity_id"])


def _delete_activity(runtime, app, session_id: str, project_id: str, activity_id: str) -> None:
    """Delete through the audited activity-operation journal (P6 Edit > Delete)."""

    record = next(
        item for item in _activities(runtime, session_id, project_id) if item.activity_id == activity_id
    )
    status, payload, _ = _request(
        app,
        "POST",
        f"/api/projects/{project_id}/p6/activity-operations",
        body={
            "contract_version": OPERATION_CONTRACT,
            "operation": "delete",
            "activity_ids": [activity_id],
            "confirm_dependencies": True,
            "expected_revisions": {activity_id: record.record_revision},
        },
        cookie=session_id,
        headers={"Idempotency-Key": f"cmp-delete-{activity_id}"},
    )
    assert status == 200, (status, payload)
    assert payload["deleted"] == [activity_id], payload


def _new_reflection(app, session_id: str, name: str) -> str:
    status, created, _ = _request(
        app,
        "POST",
        f"/api/projects/{SOURCE}/scenario/reflections",
        body={"name": name},
        cookie=session_id,
    )
    assert status == 201, (status, created)
    return str(created["scenario"]["project_id"])


def _direct_engine(runtime) -> ScenarioDifferenceService:
    """A second engine over the same connection, wired by this test, not by the mount."""

    repositories = PreviewRepositories.create(runtime.connection)
    return ScenarioDifferenceService(
        scenarios=SQLiteScenarioRepository(runtime.connection),
        lifecycle=runtime.lifecycle_api,
        wbs=repositories.wbs,
        activities=repositories.activities,
        relationships=repositories.relationships,
        audit=None,
    )


def _jsonish(value):
    """The normalisation the transport itself applies: tuples become lists, Decimals text."""

    return json.loads(json.dumps(value, default=str))


def _grid(document) -> dict:
    result = document["result"] if "result" in document else document
    out = {}
    for band in result["groups"]:
        for row in band["rows"]:
            for detail in row["fields"]:
                out[(str(row["activity_id"]), str(detail["field"]))] = (
                    str(detail["value_before_merging"]),
                    str(detail["value_after_merging"]),
                )
    return out


def _strip_capture(result):
    """Copy with the capture instant replaced.

    Every read stamps ``provenance.captured_at`` with the clock it ran on, and the run digest
    covers it, so two reads at two instants can differ *only* there. Hiding that one field lets
    a banding switch be checked against the same grid; the exact-instant claims are made
    separately, by pinning the second engine to the served timestamp instead of stripping it.
    """

    clone = _jsonish(result)
    clone.get("provenance", {})["captured_at"] = "<capture instant>"
    return clone


def _stored_runs(runtime):
    return SQLiteScenarioRepository(runtime.connection)


def _baseline_ids(runtime, project_id: str) -> list[str]:
    return [
        str(row[0])
        for row in runtime.connection.execute(
            "SELECT baseline_id FROM p6_baseline WHERE tenant_id=? AND project_id=?",
            (PREVIEW_TENANT_ID, project_id),
        ).fetchall()
    ]


def _audit_actions(runtime) -> list[str]:
    return [
        str(row[0])
        for row in runtime.connection.execute(
            "SELECT action FROM cubi_audit_event ORDER BY rowid"
        ).fetchall()
    ]


@pytest.fixture(scope="module")
def compared(deployment, app, cookies):
    """The source project with a baseline, and a reflection edited three ways over HTTP."""

    admin = cookies["admin"]
    status, baseline, _ = _request(
        app,
        "POST",
        f"/api/projects/{SOURCE}/p6/baselines",
        body={
            "baseline_id": BASELINE_ID,
            "name": "Comparisons witness baseline",
            "baseline_type": "PRIMARY",
            "source_revision": 0,
            "created_at": "2026-10-01T00:00:00+00:00",
        },
        cookie=admin,
    )
    assert status in (200, 201), (status, baseline)

    status, created, _ = _request(
        app,
        "POST",
        f"/api/projects/{SOURCE}/scenario/reflections",
        body={"name": REFLECTION_NAME, "options": {"copy_baselines": True}},
        cookie=admin,
    )
    assert status == 201, (status, created)
    reflection_id = str(created["scenario"]["project_id"])
    assert created["copy"]["activities"] >= 1, created["copy"]

    rows = sorted(_activities(deployment, admin, reflection_id), key=lambda item: item.activity_id)
    edited, removed = rows[0], rows[-1]
    added_id = _add_activity(deployment, app, admin, reflection_id, "CMP-NEW-1")
    _delete_activity(deployment, app, admin, reflection_id, removed.activity_id)
    _edit_activity(
        deployment,
        admin,
        reflection_id,
        edited.activity_id,
        duration_value=Decimal("27"),
        name="Witness edit",
    )

    return {
        "reflection_id": reflection_id,
        "namespace": f"/api/projects/{reflection_id}/p6/comparisons",
        "edited_activity_id": edited.activity_id,
        "edited_before": edited,
        "removed_activity_id": removed.activity_id,
        "added_activity_id": added_id,
        "created": created,
    }


def _ns(compared: dict) -> str:
    return str(compared["namespace"])


# ------------------------------------------- the family exists in the deployed app


def test_the_deployed_app_mounts_the_family(app, cookies, compared) -> None:
    status, catalogue, _ = _request(app, "GET", f"{_ns(compared)}/catalogue", cookie=cookies["viewer"])
    assert status == 200, catalogue
    assert catalogue["contract_version"] == COMPARISONS_CONTRACT
    assert catalogue["engine_contract_version"] == DIFF_SERVICE_VERSION
    assert catalogue["apply_available_here"] is False
    assert catalogue["run_mutable"] is False
    assert catalogue["group_by_modes"] == [GROUP_BY_ACTIVITY, GROUP_BY_SUBJECT_AREA]
    assert {item["label"] for item in catalogue["statuses"]} == set(HELP_STATUS_LABEL.values())
    assert catalogue["help_basis"]["difference_grid"]["page_index"] == 634

    # A source project answers with the engine's refusal, not a 404: the mount really found a
    # SQLite connection, and the window's scope rule really runs.
    status, payload, _ = _request(
        app, "GET", f"/api/projects/{SOURCE}/p6/comparisons", cookie=cookies["admin"]
    )
    assert status == 409, payload
    assert payload["code"] == "COMPARISONS_NOT_A_REFLECTION"
    assert payload["contract_version"] == COMPARISONS_CONTRACT


# ------------------------------- 1. the window is the engine's own answer, verbatim


def test_the_window_answers_exactly_as_an_independently_built_engine(
    deployment, app, cookies, compared
) -> None:
    status, view, _ = _request(app, "GET", _ns(compared), cookie=cookies["viewer"])
    assert status == 200, view
    assert view["kind"] == "comparisons_view" and view["persisted"] is False
    assert set(view["run"]) == {"run_id", "result_hash"}

    # The engine digests a payload that carries ``provenance.captured_at``, so an identity
    # belongs to one instant rather than to one schedule. Asking the second engine at the
    # instant the window itself reported — instead of at "whenever this line runs" — is what
    # lets the two answers be compared byte for byte instead of approximately.
    capture = datetime.fromisoformat(str(view["result"]["provenance"]["captured_at"]))
    reference = _direct_engine(deployment).compare(
        cookies["viewer"],
        compared["reflection_id"],
        group_by=GROUP_BY_ACTIVITY,
        persist=False,
        now=capture,
    )
    assert _jsonish(reference["result"]) == view["result"]
    assert _jsonish(reference["run"]) == view["run"]

    # And the flip side of the same rule: one microsecond later the grid is identical and the
    # name is not. A window cannot hold a run id over from an earlier read and call it current.
    later = _direct_engine(deployment).compare(
        cookies["viewer"],
        compared["reflection_id"],
        group_by=GROUP_BY_ACTIVITY,
        persist=False,
        now=capture + timedelta(microseconds=1),
    )
    assert _strip_capture(later["result"]) == _strip_capture(view["result"])
    assert later["run"]["result_hash"] != view["run"]["result_hash"]

    # Reading a window is not an event worth a record.
    assert list(_stored_runs(deployment).list_runs(
        PREVIEW_TENANT_ID, compared["reflection_id"], kind=RUN_DIFFERENCE
    )) == []


def test_the_grid_holds_every_help_column_for_three_real_schedule_operations(
    app, cookies, compared
) -> None:
    """Duration, Name, an addition and a removal, written by the product's own routes."""

    status, view, _ = _request(app, "GET", _ns(compared), cookie=cookies["viewer"])
    assert status == 200, view
    result = view["result"]

    assert result["sources"]["reference"]["project_id"] == SOURCE
    assert result["sources"]["compared"]["project_id"] == compared["reflection_id"]
    assert result["sources"]["compared"]["tenant_id"] == PREVIEW_TENANT_ID
    assert result["selection"]["mode"] == GROUP_BY_ACTIVITY
    assert compared["edited_activity_id"] in result["selection"]["marked_activity_ids"]

    rows = {row["activity_id"]: row for band in result["groups"] for row in band["rows"]}
    edited = rows[compared["edited_activity_id"]]
    assert edited["help_status"] == HELP_STATUS_LABEL[STATUS_UPDATED]
    duration = next(item for item in edited["fields"] if item["field"] == "duration_value")
    assert duration["label"] == "Duration"
    assert Decimal(str(duration["value_before_merging"])) == compared["edited_before"].duration_value
    assert Decimal(str(duration["value_after_merging"])) == Decimal("27")
    name = next(item for item in edited["fields"] if item["field"] == "name")
    assert name["label"] == "Name" and name["value_after_merging"] == "Witness edit"

    assert rows[compared["removed_activity_id"]]["help_status"] == HELP_STATUS_LABEL[
        STATUS_NOT_IN_REFLECTION
    ]
    assert rows[compared["added_activity_id"]]["help_status"] == HELP_STATUS_LABEL[STATUS_ADDED]
    assert rows[compared["added_activity_id"]]["merge_selectable"] is True

    by_status = result["summary"]["by_status"]
    assert set(by_status) <= set(HELP_STATUS_LABEL)
    assert by_status[STATUS_UPDATED] >= 1 and by_status[STATUS_ADDED] >= 1
    assert result["summary"]["rows"] == sum(by_status.values())
    assert "resources" in result["coverage"]["not_compared"]


def test_the_banding_switch_is_the_engines_switch(deployment, app, cookies, compared) -> None:
    namespace = _ns(compared)
    status, by_activity, _ = _request(app, "GET", namespace, cookie=cookies["viewer"])
    assert status == 200, by_activity
    status, by_subject, _ = _request(
        app, "GET", f"{namespace}?group_by={GROUP_BY_SUBJECT_AREA}", cookie=cookies["viewer"]
    )
    assert status == 200, by_subject

    reference = _direct_engine(deployment).compare(
        cookies["viewer"],
        compared["reflection_id"],
        group_by=GROUP_BY_SUBJECT_AREA,
        persist=False,
    )
    assert _strip_capture(by_subject["result"]) == _strip_capture(reference["result"])
    # Same rows either way: the banding is a presentation switch, not a second comparison.
    assert _grid(by_activity) == _grid(by_subject)

    activity_band = by_activity["result"]["groups"][0]
    subject_band = by_subject["result"]["groups"][0]
    assert activity_band["merge_selectable"] is True and "band_label" in activity_band
    assert subject_band["group_by"] == GROUP_BY_SUBJECT_AREA
    assert subject_band["merge_selectable"] is False and "band_label" not in subject_band
    assert all(
        row["merge_selectable"] is True for row in subject_band["rows"] if row["activity_id"]
    ), "rows lost their checkbox when the band lost it"

    # A hyphen is not the wire spelling; the engine's refusal surfaces as the window's own code.
    status, payload, _ = _request(app, "GET", f"{namespace}?group_by=subject-area", cookie=cookies["viewer"])
    assert status == 400, payload
    assert payload["code"] == "COMPARISONS_GROUP_BY"


# --------------------------- 2. what the window banks is the scenario store's row


def test_recording_banks_the_row_the_store_and_the_window_both_see(
    deployment, app, cookies, compared
) -> None:
    namespace = _ns(compared)
    status, view, _ = _request(app, "GET", namespace, cookie=cookies["admin"])
    assert status == 200, view
    status, recorded, _ = _request(app, "POST", namespace, cookie=cookies["admin"])
    assert status == 200, recorded
    assert recorded["kind"] == "comparisons_recorded" and recorded["persisted"] is True
    run_id = recorded["run"]["run_id"]
    assert run_id.startswith(f"diff-{PREVIEW_TENANT_ID}-{compared['reflection_id']}-")

    stored = _stored_runs(deployment).get_run(PREVIEW_TENANT_ID, run_id)
    assert stored is not None, run_id
    assert stored.kind == RUN_DIFFERENCE
    assert stored.scenario_project_id == compared["reflection_id"]
    assert stored.base_project_id == SOURCE
    assert stored.created_by == "preview-admin"
    assert _jsonish(stored.as_dict()) == recorded["run"]
    # The advertised identity is the stored bytes' own digest, not a label the route invented.
    assert payload_digest(dict(stored.payload)) == stored.result_hash
    assert run_id.endswith(stored.result_hash[:16])

    status, document, _ = _request(
        app, "GET", f"{namespace}/run/{quote(run_id, safe='')}", cookie=cookies["admin"]
    )
    assert status == 200, document
    assert document["kind"] == "comparisons_run"
    # The stored payload is the engine's typed form; the answer to POST is its grid form
    # (``payload()`` vs ``as_dict()``). The rows the user reads are identical in both.
    assert _jsonish(dict(stored.payload)) == document["result"]
    assert _grid(document) == _grid(recorded)
    # The typed form is what the store holds: a Decimal keeps its type instead of degrading
    # to a string, which is why a cost cell survives a round trip through the run.
    typed = [
        detail
        for row in document["result"]["differences"]
        for detail in row["fields"]
        if detail["field"] == "duration_value"
    ][0]
    assert typed["after"] == {"type": "decimal", "value": typed["value_after_merging"]}

    status, latest, _ = _request(app, "GET", f"{namespace}/latest", cookie=cookies["admin"])
    assert status == 200, latest
    assert latest["kind"] == "comparisons_latest"
    assert latest["run"]["run_id"] == run_id
    assert _jsonish(dict(stored.payload)) == latest["result"]

    status, history, _ = _request(app, "GET", f"{namespace}/history", cookie=cookies["admin"])
    assert status == 200, history
    assert history["kind"] == "comparisons_history"
    assert [row["run_id"] for row in history["runs"]] == [run_id]
    assert history["count"] == 1 == history["total_recorded"]
    assert "payload" not in history["runs"][0] and "result_hash" in history["runs"][0]


def test_a_record_banks_the_identity_a_second_engine_recomputes(
    deployment, app, cookies
) -> None:
    """The ``run_id`` a record answers with is derivable from the bytes it banked.

    A preview and a record are two reads, and each read carries its own capture instant, so the
    honest claim is not that they share an id — it is that the id the record advertises is the
    digest of the payload that row holds, and that an engine wired by this test, pinned to that
    same instant and asked not to write, arrives at the identical pair and the identical grid.
    A route that invented or carried over an id could not survive that.
    """

    reflection_id = _new_reflection(app, cookies["admin"], "Comparisons witness identity")
    rows = sorted(_activities(deployment, cookies["admin"], reflection_id), key=lambda i: i.activity_id)
    _edit_activity(deployment, cookies["admin"], reflection_id, rows[0].activity_id, duration_value=Decimal("12"))

    status, recorded, _ = _request(
        app,
        "POST",
        f"/api/projects/{reflection_id}/p6/comparisons?group_by={GROUP_BY_SUBJECT_AREA}",
        cookie=cookies["planner"],
    )
    assert status == 200, recorded
    run_id = recorded["run"]["run_id"]

    stored = _stored_runs(deployment).get_run(PREVIEW_TENANT_ID, run_id)
    assert stored is not None, run_id
    assert stored.created_by == "preview-planner"
    assert stored.result_hash == recorded["run"]["result_hash"]
    assert payload_digest(dict(stored.payload)) == stored.result_hash
    assert run_id == f"diff-{PREVIEW_TENANT_ID}-{reflection_id}-{stored.result_hash[:16]}"
    assert stored.payload["provenance"]["captured_at"] == stored.created_at.isoformat()

    capture = datetime.fromisoformat(str(stored.payload["provenance"]["captured_at"]))
    recompute = _direct_engine(deployment).compare(
        cookies["planner"],
        reflection_id,
        group_by=GROUP_BY_SUBJECT_AREA,
        persist=False,
        now=capture,
    )
    assert recompute["run"] == {"run_id": run_id, "result_hash": stored.result_hash}
    assert _grid(recompute) == _grid(recorded)
    assert rows[0].activity_id in {key[0] for key in _grid(recorded)}

    # Asking a second engine for the same answer banks nothing: the reflection still holds the
    # one run this record wrote, not one per computation.
    assert len(
        _stored_runs(deployment).list_runs(
            PREVIEW_TENANT_ID, reflection_id, kind=RUN_DIFFERENCE
        )
    ) == 1


def test_a_later_record_adds_a_row_and_leaves_the_earlier_one_alone(
    deployment, app, cookies, compared
) -> None:
    namespace = _ns(compared)
    store = _stored_runs(deployment)

    status, first, _ = _request(app, "POST", namespace, cookie=cookies["admin"])
    assert status == 200, first
    first_run_id = first["run"]["run_id"]
    first_payload = dict(store.get_run(PREVIEW_TENANT_ID, first_run_id).payload)

    _edit_activity(
        deployment,
        cookies["admin"],
        compared["reflection_id"],
        compared["edited_activity_id"],
        duration_value=Decimal("33"),
    )
    status, second, _ = _request(app, "POST", namespace, cookie=cookies["admin"])
    assert status == 200, second
    assert second["run"]["run_id"] != first_run_id
    assert _grid(second) != _grid(first)

    # Append-only: the earlier observation still reads exactly as it was banked.
    assert dict(store.get_run(PREVIEW_TENANT_ID, first_run_id).payload) == first_payload
    status, reopened, _ = _request(app, "GET", f"{namespace}/run/{first_run_id}", cookie=cookies["admin"])
    assert status == 200, reopened
    assert _grid(reopened) == _grid(first)
    assert reopened["run"]["result_hash"] == first["run"]["result_hash"]

    status, history, _ = _request(app, "GET", f"{namespace}/history", cookie=cookies["admin"])
    assert status == 200, history
    assert [row["run_id"] for row in history["runs"]][:2] == [second["run"]["run_id"], first_run_id]
    assert history["count"] == history["total_recorded"] == len(history["runs"])

    status, limited, _ = _request(app, "GET", f"{namespace}/history?limit=1", cookie=cookies["admin"])
    assert status == 200, limited
    assert limited["count"] == 1 and limited["total_recorded"] == history["total_recorded"]
    for raw in ("0", "-1", "9999"):
        status, payload, _ = _request(app, "GET", f"{namespace}/history?limit={raw}", cookie=cookies["admin"])
        assert status == 400, (raw, payload)
        assert payload["code"] == "COMPARISONS_LIMIT"


def test_an_unrecorded_reflection_has_an_empty_grid_and_nothing_banked(
    app, cookies, compared
) -> None:
    """The window opens clean: no differences on a copy nobody has edited, no stored run."""

    reflection_id = _new_reflection(app, cookies["admin"], "Comparisons witness empty")
    namespace = f"/api/projects/{reflection_id}/p6/comparisons"

    status, view, _ = _request(app, "GET", namespace, cookie=cookies["admin"])
    assert status == 200, view
    assert view["result"]["summary"]["rows"] == 0
    assert view["result"]["groups"] == []

    status, payload, _ = _request(app, "GET", f"{namespace}/latest", cookie=cookies["admin"])
    assert status == 404, payload
    assert payload["code"] == "COMPARISONS_RUN_NOT_FOUND"

    status, payload, _ = _request(app, "GET", f"{namespace}/history", cookie=cookies["admin"])
    assert status == 200 and payload["runs"] == [] and payload["total_recorded"] == 0, payload

    # A run id belonging to another reflection is indistinguishable from one that never
    # existed, so the window cannot be used to enumerate other projects' runs.
    other = compared["reflection_id"]
    status, payload, _ = _request(
        app,
        "GET",
        f"{namespace}/run/diff-{PREVIEW_TENANT_ID}-{other}-0000000000000000",
        cookie=cookies["admin"],
    )
    assert status == 404, payload
    assert payload["code"] == "COMPARISONS_RUN_NOT_FOUND"


def test_the_baseline_is_real_operational_data_on_both_sides(
    deployment, app, cookies, compared
) -> None:
    """The compared pair carries an actual baseline, written and copied by the product.

    Help p.2 puts "against their baselines" in the same sentence as comparing projects, so
    the witness does not fake it: the source holds a baseline row the baseline route wrote,
    and ``copy_baselines`` carried it into the reflection this window compares.
    """

    status, listed, _ = _request(app, "GET", f"/api/projects/{SOURCE}/p6/baselines", cookie=cookies["viewer"])
    assert status == 200, listed
    assert BASELINE_ID in json.dumps(listed, default=str)
    assert BASELINE_ID in _baseline_ids(deployment, SOURCE)
    assert BASELINE_ID in _baseline_ids(deployment, compared["reflection_id"]), (
        "copy_baselines did not carry the baseline into the reflection"
    )

    # The window states its own reach instead of going silent: the grid compares the five
    # schedule domains, and the domains this release does not read are named with a reason.
    status, view, _ = _request(app, "GET", _ns(compared), cookie=cookies["viewer"])
    assert status == 200, view
    assert set(view["result"]["coverage"]["compared_domains"]) == {
        "project",
        "wbs",
        "wbs_milestones",
        "activities",
        "relationships",
    }
    assert all(reason for reason in view["result"]["coverage"]["not_compared"].values())


# ---------------------------------------- 3. the merge dialog plans this very run


def test_the_merge_dialog_accepts_the_run_this_window_recorded(
    deployment, app, cookies
) -> None:
    """The two dialogs stay one story: p.112's preview is fed by this grid.

    The merge service re-reads both projects and refuses a ``run_id`` whose revisions or grid
    fingerprint no longer match (CMP-01 §167), so accepting this window's id proves the window
    banked the difference the merge step sees. A separate reflection keeps the merge
    preview's own persisted run out of the history assertions above.
    """

    reflection_id = _new_reflection(app, cookies["admin"], "Comparisons witness merge pair")
    namespace = f"/api/projects/{reflection_id}/p6/comparisons"
    rows = sorted(_activities(deployment, cookies["admin"], reflection_id), key=lambda i: i.activity_id)
    _edit_activity(
        deployment, cookies["admin"], reflection_id, rows[0].activity_id, duration_value=Decimal("9")
    )

    status, recorded, _ = _request(app, "POST", namespace, cookie=cookies["admin"])
    assert status == 200, recorded
    run_id = recorded["run"]["run_id"]
    offered = sorted(
        {
            row["activity_id"]
            for band in recorded["result"]["groups"]
            for row in band["rows"]
            if row["merge_selectable"] and row["activity_id"]
        }
    )
    assert rows[0].activity_id in offered

    status, preview, _ = _request(
        app,
        "POST",
        f"/api/projects/{reflection_id}/scenario/merge/preview",
        body={"run_id": run_id},
        cookie=cookies["owner"],
    )
    assert status == 200, preview
    assert preview["dry_run"] is True and preview["applied"] is False and preview["writes"] == 0
    assert preview["run_id"] == run_id, "the merge step silently substituted its own run"
    assert sorted({row["activity_id"] for row in preview["grid"]}) == offered

    # And the window is not the apply path: the refusal is the documented one.
    status, refused, _ = _request(app, "POST", f"{namespace}/merge", body={}, cookie=cookies["owner"])
    assert status == 409, refused
    assert refused["code"] == "COMPARISONS_IMMUTABLE"


# ------------------------------------------------------- what the window cannot do


def test_a_viewer_reads_the_grid_and_cannot_bank_it(app, cookies, compared) -> None:
    namespace = _ns(compared)
    status, view, _ = _request(app, "GET", namespace, cookie=cookies["viewer"])
    assert status == 200, view

    status, refused, _ = _request(app, "POST", namespace, cookie=cookies["viewer"])
    assert status == 403, refused
    assert refused["code"] == "COMPARISONS_WRITE_NOT_AUTHORIZED"
    assert refused["message_key"] == "error.comparisons.write_not_authorized"
    # A refusal banks nothing: no stored run names the viewer.
    status, history, _ = _request(app, "GET", f"{namespace}/history", cookie=cookies["viewer"])
    assert status == 200, history
    assert all(row["created_by"] != "preview-viewer" for row in history["runs"]), history["runs"]


def test_an_account_without_membership_sees_nothing(app, cookies, compared) -> None:
    namespace = _ns(compared)
    status, refused, _ = _request(app, "GET", namespace, cookie=cookies["newcomer"])
    assert status == 403, refused
    assert refused["code"] == "AUTHORIZATION_DENIED"
    assert REFLECTION_NAME not in json.dumps(refused, default=str)

    status, refused, _ = _request(app, "POST", namespace, cookie=cookies["newcomer"])
    assert status == 403, refused


@pytest.mark.parametrize("cookie_name", [None, "not-a-session"])
def test_no_session_and_an_unknown_session_are_both_asked_to_sign_in(
    app, compared, cookie_name
) -> None:
    status, payload, _ = _request(app, "GET", _ns(compared), cookie=cookie_name)
    assert status == 401, payload
    assert payload["code"] == "SESSION_REQUIRED"


@pytest.mark.parametrize("method", ["PUT", "PATCH", "DELETE"])
def test_a_banked_run_survives_every_write_verb_and_leaves_one_audit_row(
    deployment, app, cookies, compared, method
) -> None:
    namespace = _ns(compared)
    status, recorded, _ = _request(app, "POST", namespace, cookie=cookies["admin"])
    assert status == 200, recorded
    run_id = recorded["run"]["run_id"]

    before = _audit_actions(deployment)
    status, refused, _ = _request(app, method, f"{namespace}/run/{run_id}", cookie=cookies["admin"])
    assert status == 409, refused
    assert refused["code"] == "COMPARISONS_IMMUTABLE" and refused["retryable"] is False
    assert _audit_actions(deployment)[len(before) :] == ["comparisons.immutable"]

    status, document, _ = _request(app, "GET", f"{namespace}/run/{run_id}", cookie=cookies["admin"])
    assert status == 200, document
    assert document["run"]["result_hash"] == recorded["run"]["result_hash"]


@pytest.mark.parametrize(
    ("method", "tail", "expected", "code"),
    [
        ("POST", "/apply", 409, "COMPARISONS_IMMUTABLE"),
        ("POST", "/merge", 409, "COMPARISONS_IMMUTABLE"),
        ("GET", "/apply", 405, "METHOD_NOT_ALLOWED"),
        ("GET", "/preview-changes", 405, "METHOD_NOT_ALLOWED"),
    ],
)
def test_the_window_never_applies_and_never_serves_an_undefined_verb(
    app, cookies, compared, method, tail, expected, code
) -> None:
    status, payload, _ = _request(
        app,
        method,
        f"{_ns(compared)}{tail}",
        body={} if method == "POST" else None,
        cookie=cookies["admin"],
    )
    assert status == expected, (method, tail, payload)
    assert payload["code"] == code


def test_a_head_request_is_refused_by_the_family_not_answered_as_a_page(
    app, cookies, compared
) -> None:
    """``HEAD`` reaches the same method refusal as ``GET /apply``, minus the body.

    The preview application delegates the call and then blanks the body for ``HEAD``
    (``preview/server.py``: ``if method == "HEAD": body = b""``), so the status is the whole
    observable answer here — and the honest one: an undefined verb must not be served, whether
    or not the transport is allowed to describe why.
    """

    status, payload, headers = _request(app, "HEAD", _ns(compared), cookie=cookies["admin"])
    assert status == 405, (status, payload, headers)
    assert payload == {}


def test_the_source_side_is_not_a_query_parameter(app, cookies, compared) -> None:
    """The engine resolves the pair from the stored link, so a client cannot point it."""

    status, honest, _ = _request(app, "GET", _ns(compared), cookie=cookies["admin"])
    assert status == 200, honest
    status, spoofed, _ = _request(
        app,
        "GET",
        f"{_ns(compared)}?source_project_id={quote(SOURCE + '-nope')}&project_id=elsewhere",
        cookie=cookies["admin"],
    )
    assert status == 200, spoofed
    assert _grid(spoofed) == _grid(honest)
    assert spoofed["result"]["sources"]["reference"]["project_id"] == SOURCE
    assert spoofed["result"]["sources"]["compared"]["project_id"] == compared["reflection_id"]


def test_the_engine_writes_one_audit_row_per_record_and_the_window_adds_no_twin(
    deployment, app, cookies, compared
) -> None:
    before = _audit_actions(deployment)
    status, recorded, _ = _request(app, "POST", _ns(compared), cookie=cookies["admin"])
    assert status == 200, recorded
    added = _audit_actions(deployment)[len(before) :]
    assert added.count("scenario.difference.compute") == 1
    assert [action for action in added if action.startswith("comparisons.")] == []

    status, view, _ = _request(app, "GET", _ns(compared), cookie=cookies["viewer"])
    assert status == 200, view
    after_read = _audit_actions(deployment)
    assert after_read == before + added, f"a read added {after_read[len(before) + len(added):]!r}"


def test_the_family_did_not_cost_the_deployment_any_other_route(
    deployment, app, cookies, compared
) -> None:
    """Two families now answer under ``/api/projects/<id>/p6/…``; neither swallowed the other."""

    status, listed, _ = _request(
        app, "GET", f"/api/projects/{SOURCE}/scenario/reflections", cookie=cookies["admin"]
    )
    assert status == 200, listed
    assert listed["kind"] == "scenario_reflection_list"
    assert compared["reflection_id"] in [row["project_id"] for row in listed["reflections"]]

    status, payload, _ = _request(app, "GET", f"/api/projects/{SOURCE}/p6/baselines", cookie=cookies["admin"])
    assert status == 200, payload
    status, payload, _ = _request(app, "GET", f"/api/projects/{SOURCE}/p6/activities", cookie=cookies["viewer"])
    assert status == 200, payload
    status, payload, _ = _request(app, "GET", f"/api/projects/{SOURCE}/p6/leveling-log", cookie=cookies["admin"])
    assert status in (200, 403, 404), payload

    health = deployment.health()
    assert health["status"] == "ok" and health["activity_count"] >= 1
