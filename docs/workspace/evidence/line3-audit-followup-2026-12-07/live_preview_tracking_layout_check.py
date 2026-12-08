"""Drive the tracking-layout register over real HTTP, inside the live Preview.

``tests/test_tracking_layout_http_routes.py`` proves the same contract through the
in-process WSGI app. This script proves it through a socket: a live
``python -m construction_pm.preview.server`` process, cookies, JSON bodies, status
lines -- and the register and the activity master re-read between the calls, so a
claim about a write is an observation rather than an echo of the response.

    py -3 -m construction_pm.preview.server --database .preview/trk002-evidence.sqlite3 --port 4188
    py -3 docs/workspace/evidence/line3-audit-followup-2026-12-07/live_preview_tracking_layout_check.py

It only ever talks to 127.0.0.1, and it uses the preview's own demo role picker for
sign-in -- no credentials and no account of the owner are involved.

Help basis: G57535-02 Ch.8 p.373 (open, four kinds, sharing), p.374 (Save/Save As,
Export, Import, Delete), p.375 (hide left columns).
"""

from __future__ import annotations

import json
import sqlite3
import urllib.error
import urllib.parse
import urllib.request
from http.cookies import SimpleCookie
from pathlib import Path

BASE = "http://127.0.0.1:4188"
PROJECT = "preview-rps-01"
P6 = f"/api/projects/{PROJECT}/p6"
TL = f"{P6}/tracking-layouts"
DATABASE = Path(__file__).resolve().parents[4] / ".preview" / "trk002-evidence.sqlite3"

results: list[tuple[str, str]] = []


class _StopRedirects(urllib.request.HTTPRedirectHandler):
    """The preview signs in with a 303 that carries the session cookie."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        return None


class Principal:
    """One cookie jar: the claims below are about who may do what."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.jar: dict[str, str] = {}

    def call(self, method, path, *, body=None, form=None, auth=True):
        data = None
        headers = {"Accept": "application/json"}
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        elif form is not None:
            data = urllib.parse.urlencode(form).encode("utf-8")
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        if auth and self.jar:
            headers["Cookie"] = "; ".join(f"{k}={v}" for k, v in self.jar.items())
        opener = urllib.request.build_opener(_StopRedirects())
        request = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
        try:
            with opener.open(request) as response:
                raw, status, headers_out = response.read(), response.status, response.headers
        except urllib.error.HTTPError as exc:
            raw, status, headers_out = exc.read(), exc.code, exc.headers
        set_cookie = headers_out.get("Set-Cookie")
        if set_cookie:
            for key, morsel in SimpleCookie(set_cookie).items():
                if morsel.value:
                    self.jar[key] = morsel.value
                else:
                    self.jar.pop(key, None)
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            payload = None
        return status, payload, raw


def record(step: str, detail: str) -> None:
    results.append((step, detail))
    print(f"{step:<44} {detail}")


def column(field_id: str, order: int) -> dict:
    return {
        "field_id": field_id,
        "visible": True,
        "order": order,
        "label": None,
        "width": 120.0,
        "alignment": "start",
        "pinned": False,
        "frozen": False,
    }


def layout(name: str, **overrides) -> dict:
    body = {
        "schema_version": "p6-tracking-layout.v1",
        "kind": "project-table",
        "name": name,
        "available_to": "current-user",
        "revision": 0,
        "top": {
            "pane": "table",
            "visible": True,
            "show_left_columns": True,
            "columns": [column("activity.id", 0), column("activity.name", 1)],
        },
        "bottom": {"pane": "hidden", "visible": False, "show_left_columns": False, "columns": []},
        "filter": {"combinator": "all", "rows": []},
        "timescale": {"major": "month", "minor": "week", "date_format": "yyyy-MM-dd"},
    }
    body.update(overrides)
    return body


def register(admin: Principal) -> dict[str, dict]:
    status, payload, _ = admin.call("GET", f"{P6}/activities")
    assert status == 200, status
    return {item["activity"]["activity_id"]: item for item in payload["activities"]}


def durations(rows: dict[str, dict]) -> dict[str, str]:
    return {key: str(item["activity"]["duration_value"]) for key, item in rows.items()}


def listed(admin: Principal) -> list[dict]:
    status, payload, raw = admin.call("GET", TL)
    assert status == 200, raw[:300]
    return payload["layouts"]


def rows_in(table: str) -> int:
    connection = sqlite3.connect(DATABASE)
    try:
        return int(connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
    finally:
        connection.close()


def main() -> int:
    anonymous = Principal("anonymous")
    admin = Principal("admin")
    viewer = Principal("viewer")

    # 1. Nothing in the namespace is reachable without a session.
    status, payload, _ = anonymous.call("GET", TL, auth=False)
    record("unauthenticated GET register", f"{status} {payload and payload.get('code')}")
    assert status == 401 and payload["code"] == "SESSION_REQUIRED", status

    # 2. Sign in through the preview's own demo role picker.
    for who, role in ((admin, "admin"), (viewer, "viewer")):
        status, _, raw = who.call("POST", "/login", form={"role": role}, auth=False)
        record(f"POST /login role={role}", f"{status} cookie={'cp_session' in who.jar}")
        assert status == 303 and "cp_session" in who.jar, (status, raw[:120])

    layouts_before = rows_in("tracking_layouts")
    activities = register(admin)
    durations_before = durations(activities)
    revision_before = int(next(iter(activities.values()))["scope"]["project_revision"])
    record("activity register read", f"{len(activities)} activities, project revision {revision_before}")

    # 3. The New dialog offers exactly the four kinds of p.373.
    status, catalogue, raw = admin.call("GET", f"{TL}/catalogue")
    kinds = [item["kind"] for item in catalogue["kinds"]]
    record(
        "GET .../catalogue",
        f"{status} kinds={kinds} availability={catalogue['availability']}",
    )
    assert status == 200 and len(kinds) == 4, raw[:300]

    # 4. Save, then open the register back over the same socket.
    status, created, raw = admin.call("POST", TL, body=layout("Live cycle"))
    record("POST .../tracking-layouts", f"{status} layout_id={created and created['layout']['layout_id']}")
    assert status == 201, raw[:400]
    layout_id = created["layout"]["layout_id"]
    entry = next((item for item in listed(admin) if item["layout_id"] == layout_id), None)
    record("register lists it back", f"{entry and (entry['name'], entry['revision'], entry['owner'])}")
    assert entry and entry["owner"] == "preview-admin", entry

    # 5. Save the next revision: hide the left columns (p.375).
    status, document, raw = admin.call("GET", f"{TL}/{layout_id}")
    assert status == 200, raw[:300]
    next_revision = {**document["layout"], "revision": 1}
    next_revision["top"]["show_left_columns"] = False
    status, saved, raw = admin.call("PUT", f"{TL}/{layout_id}", body=next_revision)
    record(
        "PUT revision 1 (hide left)",
        f"{status} head={saved and saved['layout']['revision']} "
        f"visibility={saved and saved['visibility']['left_columns']}",
    )
    assert status == 200 and saved["visibility"]["left_columns"] is False, raw[:400]
    assert saved["layout"]["top"]["columns"], "hiding the columns keeps them"

    # A double-clicked Save is a replay of the head; a stale tab is refused.
    status, replay, _ = admin.call("PUT", f"{TL}/{layout_id}", body=next_revision)
    record("PUT same document again", f"{status} head={replay and replay['layout']['revision']} (replay)")
    assert status == 200 and replay["layout"]["revision"] == 1
    stale = {**next_revision, "revision": 0, "notes": "a tab that never saw revision 1"}
    status, conflict, raw = admin.call("PUT", f"{TL}/{layout_id}", body=stale)
    record(
        "PUT different content, stale",
        f"{status} {conflict and conflict.get('code')} {conflict and conflict['details']['detail']}",
    )
    assert status == 409 and conflict["code"] == "TRACKING_LAYOUT_REVISION_CONFLICT", raw[:400]

    status, history, _ = admin.call("GET", f"{TL}/{layout_id}/revisions")
    record("GET .../revisions", f"{status} revisions={[item['revision'] for item in history['revisions']]}")
    assert [item["revision"] for item in history["revisions"]] == [1, 0]

    # 6. Save As under a new audience, so the layout reaches other users (p.374).
    status, copy, raw = admin.call(
        "POST", f"{TL}/{layout_id}/copy", body={"name": "Live shared", "available_to": "all-users"}
    )
    copy_id = copy and copy["layout"]["layout_id"]
    record("POST .../copy (Save As)", f"{status} new_id={copy_id != layout_id} revision={copy and copy['layout']['revision']}")
    assert status == 201 and copy["layout"]["revision"] == 0, raw[:400]

    # The viewer sees the shared layout and nothing else, and may not save.
    viewer_entries = listed(viewer)
    names = sorted(item["name"] for item in viewer_entries)
    record(
        "viewer GET register",
        f"200 sees={names} owners={sorted({item['owner'] for item in viewer_entries})}",
    )
    assert "Live shared" in names and "Live cycle" not in names, names
    status, refused, raw = viewer.call("POST", TL, body=layout("Viewer layout"))
    record(
        "viewer POST register",
        f"{status} {refused and refused.get('code')} ({refused and refused.get('details', {}).get('reason')})",
    )
    assert status == 403 and refused["code"] in (
        "PRIVILEGE_DENIED",
        "TRACKING_LAYOUT_WRITE_NOT_AUTHORIZED",
    ), raw[:400]
    assert "Viewer layout" not in [item["name"] for item in listed(admin)]

    # 7. Share the copy with one named user (p.374).
    status, shared, raw = admin.call(
        "POST",
        f"{TL}/{copy_id}/share",
        body={"available_to": "another-user", "shared_user_id": "preview-viewer", "revision": 0},
    )
    record(
        "POST .../share (another user)",
        f"{status} head={shared and shared['layout']['revision']} "
        f"shared_user_id={shared and shared['layout']['shared_user_id']}",
    )
    assert status == 200 and shared["layout"]["revision"] == 1, raw[:400]
    record(
        "viewer sees the share",
        f"names={sorted(item['name'] for item in listed(viewer))}",
    )
    assert "Live shared" in [item["name"] for item in listed(viewer)]

    # 8. Export (p.374): a layout document, carrying no project data or ownership.
    status, document, raw = admin.call("GET", f"{TL}/{layout_id}/export")
    text = json.dumps(document, sort_keys=True)
    leaked = [needle for needle in ("tenant_id", "project_id", "owner", PROJECT) if needle in text]
    record("GET .../export", f"{status} format={document and document.get('format')} leaks={leaked}")
    assert status == 200 and not leaked, raw[:400]

    # 9. Import: the file is presentation only, so the importer owns the result and
    #    the taken name is refused (p.374).
    status, clash, raw = admin.call("POST", f"{TL}/import", body=document)
    record("POST .../import (same name)", f"{status} {clash and clash.get('code')}")
    assert status == 409 and clash["code"] == "TRACKING_LAYOUT_NAME_TAKEN", raw[:400]
    status, imported, raw = admin.call("POST", f"{TL}/import", body=dict(document, name="Live imported"))
    record(
        "POST .../import (renamed)",
        f"{status} new_id={imported and imported['layout']['layout_id'] != layout_id} "
        f"revision={imported and imported['layout']['revision']}",
    )
    assert status == 201 and imported["layout"]["revision"] == 0, raw[:400]

    # 10. Delete needs the revision the window is looking at, then honors it.
    status, payload, _ = admin.call("DELETE", f"{TL}/{layout_id}")
    record("DELETE without revision", f"{status} {payload and payload.get('code')}")
    assert status == 400, status
    status, payload, _ = admin.call("DELETE", f"{TL}/{layout_id}", body={"revision": 9})
    record("DELETE at a wrong revision", f"{status} {payload and payload.get('code')}")
    assert status == 409, status
    status, payload, raw = admin.call("DELETE", f"{TL}/{layout_id}?revision=1")
    record("DELETE revision=1", f"{status} kind={payload and payload.get('kind')}")
    assert status == 200, raw[:300]
    status, payload, _ = admin.call("GET", f"{TL}/{layout_id}")
    record("GET the deleted layout", f"{status} {payload and payload.get('code')}")
    assert status == 404, status
    record(
        "history survives the delete",
        f"entries {layouts_before} -> {rows_in('tracking_layouts')}, revisions rows {rows_in('tracking_layout_revisions')}",
    )
    assert rows_in("tracking_layout_revisions") >= 2

    # 11. The audit trail records each lifecycle step of this script.
    status, audit, _ = admin.call("GET", f"/api/projects/{PROJECT}/audit")
    actions = sorted({event["action"] for event in audit["events"] if event["action"].startswith("tracking_layout.")})
    record("central audit actions", f"{status} {actions}")
    assert set(actions) == {
        "tracking_layout.saved",
        "tracking_layout.copied",
        "tracking_layout.imported",
        "tracking_layout.shared",
        "tracking_layout.deleted",
        "tracking_layout.denied",
    }, actions

    # 12. None of this moved the schedule.
    activities_after = register(admin)
    record(
        "schedule untouched",
        f"durations identical = {durations(activities_after) == durations_before}, "
        f"revision {revision_before} -> {int(next(iter(activities_after.values()))['scope']['project_revision'])}",
    )
    assert durations(activities_after) == durations_before
    assert int(next(iter(activities_after.values()))["scope"]["project_revision"]) == revision_before

    print("\nPASS: save/open/share/copy/export/import/delete observed over HTTP on 127.0.0.1:4188")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
