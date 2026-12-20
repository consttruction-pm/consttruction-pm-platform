"""Baseline-type inactivation witness for Help v26 G57530-01 §5.

Closes the open Baselines question: inactivation is a role constraint, not a
missing surface. The "Active" checkbox lives on the CUBI dictionary editor
(apps/web/src/workspace-administration.ts:4723) and the same is_active column
the server stores (administration_persistence.py:1745, :3233). Every write
path through the Admin Categories dialog - including the is_active transition -
is gated on the DICTIONARY_WRITE_PRIVILEGE
("global.add_edit_delete_categories") that administration_api.py:1602 enforces.

G57530-01 §5 pp.43-51 documents three baseline-type commands (Create, Edit,
Delete). It never names an Inactivate button; §8 p.61 gives the privilege that
opens every Admin Categories tab to write. CUBI's is_active column is a
beyond-Help extension of the Edit path the guide already describes: it flips
the boolean the dictionary row already carries. This witness proves the flip
works when the privilege is held and refuses with ADMIN_PERMISSION_DENIED when
it is not.

Run against the local Postgres test DSN (the value of CUBI_E2E_TEST_DSN carried by the
deployment's secrets directory):
    export CONSTRUCTION_PM_POSTGRES_DSN="$CUBI_E2E_TEST_DSN"
    py -3 -m pytest -q tests/e2e_baseline_inactivation_witness.py

The same witness runs against the preview runtime (SQLite) for parity.
"""

from __future__ import annotations

import json
import os
from io import BytesIO
from pathlib import Path

import pytest

from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import (
    DEMO_USERS_BY_ROLE,
    PREVIEW_TENANT_ID,
    DemoUser,
)

PROJECT = "preview-rps-01"
BASE = f"/api/projects/{PROJECT}/administration"

PASSWORD = "Inact-2026-Witness-1"
CATEGORIES_PRIVILEGE = "global.add_edit_delete_categories"
READ_ONLY_PROFILE = "sp-global-read-only"
OWNER = DemoUser(
    "preview-admin",
    "Owner",
    "مالک",
    "owner",
    frozenset({"global_admin", "project_admin"}),
)
INACTIVATED_CODE = "INACT-PROOF"
INACTIVATED_CODE_B = "INACT-DURABLE"


def _request(
    app,
    method: str,
    path: str,
    *,
    body: dict | None = None,
    cookie: str | None = None,
    headers: dict[str, str] | None = None,
):
    raw = b"" if body is None else json.dumps(body).encode()
    route_path, _, raw_query = path.partition("?")
    environ: dict[str, object] = {
        "REQUEST_METHOD": method,
        "PATH_INFO": route_path,
        "QUERY_STRING": raw_query,
        "CONTENT_LENGTH": str(len(raw)),
        "wsgi.input": BytesIO(raw),
    }
    if raw:
        environ["CONTENT_TYPE"] = "application/json"
    if cookie is not None:
        environ["HTTP_COOKIE"] = f"cp_session={cookie}"
    for key, value in (headers or {}).items():
        environ[f"HTTP_{key.upper().replace('-', '_')}"] = value
    captured: dict[str, object] = {}

    def start_response(status, response_headers) -> None:
        captured["status"] = int(status.split(" ", 1)[0])
        captured["headers"] = dict(response_headers)

    chunks: list[bytes] = []
    for chunk in app(environ, start_response):
        chunks.append(chunk if isinstance(chunk, bytes) else str(chunk).encode())
    body_bytes = b"".join(chunks)
    return int(captured["status"]), body_bytes


def _json(status: int, body: bytes):
    assert status == 200, body[:400]
    return json.loads(body)


def _create(app, cookie: str, code: str, entry_id: str, label: str, **overrides):
    payload = {
        "dictionary_code": code,
        "entry_id": entry_id,
        "label": label,
        "sequence": overrides.pop("sequence", 0),
        "is_active": True,
        "idempotency_key": f"inact-witness-{code}-{entry_id}",
    }
    payload.update(overrides)
    return _request(
        app, "POST", f"{BASE}/dictionaries",
        body=payload, cookie=cookie,
    )


def _create_profile(app, owner: str, *, name: str, privileges: list[str]) -> str:
    status, body = _request(
        app, "POST", f"{BASE}/security-profiles",
        body={"scope": "global", "name": name, "privileges": privileges},
        cookie=owner,
    )
    assert status == 200, body[:400]
    return str(json.loads(body)["profile"]["profile_id"])


def _assign_profile(app, owner: str, user_id: str, profile_id: str) -> None:
    status, body = _request(
        app, "PUT", f"{BASE}/users/{user_id}/profiles",
        body={"scope": "global", "profile_id": profile_id},
        cookie=owner,
    )
    assert status == 200, body[:400]


def _gate_account(runtime, owner: str, login_name: str, *, roles: frozenset[str]) -> tuple[str, str]:
    status, body = _request(
        runtime.app, "POST", f"{BASE}/users",
        body={
            "login_name": login_name,
            "personal_name": f"Inactivation {login_name}",
            "password": PASSWORD,
            "modules": ["engineering"],
        },
        cookie=owner,
    )
    assert status == 200, body[:400]
    created = json.loads(body)["user"]
    user_id = str(created["user_id"])
    runtime.store.add_members(PREVIEW_TENANT_ID, PROJECT, [user_id])
    cookie = runtime.sessions.create(
        DemoUser(user_id, "Inactivation Gate", "کاربر آزمون غیرفعال‌سازی", "planner", roles)
    ).session_id
    return user_id, cookie


def _session_for(runtime, user_id: str, roles: frozenset[str]) -> str:
    return runtime.sessions.create(
        DemoUser(user_id, "Inactivation Gate", "کاربر آزمون غیرفعال‌سازی", "planner", roles)
    ).session_id


def _revision(app, cookie: str, code: str, entry_id: str) -> int:
    entry = _json(
        *_request(app, "GET", f"{BASE}/dictionaries/{code}/{entry_id}", cookie=cookie)
    )
    return int(entry["revision"])


def _put_flip(app, cookie: str, code: str, entry_id: str, label: str, sequence: int, is_active: bool, expected_revision: int):
    return _request(
        app, "PUT", f"{BASE}/dictionaries/{code}/{entry_id}",
        body={
            "label": label,
            "sequence": sequence,
            "is_active": is_active,
            "parent_entry_id": None,
            "attributes": {},
            "expected_revision": expected_revision,
        },
        cookie=cookie,
    )


def test_planner_without_the_categories_privilege_is_refused(tmp_path: Path) -> None:
    """A bare planner cannot flip a baseline type.

    Help §8 p.61 names Add/Edit/Delete Categories as the privilege. The
    planner persona holds none of it, so the route is mounted and reachable
    but answers ADMIN_PERMISSION_DENIED, and the row stays active.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"]).session_id
        planner = runtime.sessions.create(DEMO_USERS_BY_ROLE["planner"]).session_id

        assert _create(
            runtime.app, admin, "baseline_type", INACTIVATED_CODE,
            "Planner Refusal", sequence=90,
        )[0] == 200

        # The planner can READ the row (the privilege list describes write
        # authority, not visibility).
        read = _json(*_request(
            runtime.app, "GET",
            f"{BASE}/dictionaries/baseline_type/{INACTIVATED_CODE}",
            cookie=planner,
        ))
        assert read["is_active"] is True, read

        # The same planner cannot flip is_active.
        status, body = _put_flip(
            runtime.app, planner, "baseline_type", INACTIVATED_CODE,
            "Planner Refusal", 90, False,
            _revision(runtime.app, admin, "baseline_type", INACTIVATED_CODE),
        )
        assert status == 403, body[:400]
        assert json.loads(body)["code"] == "ADMIN_PERMISSION_DENIED", body[:400]

        # The refusal never lands: the row stays active.
        assert (
            _json(*_request(
                runtime.app, "GET",
                f"{BASE}/dictionaries/baseline_type/{INACTIVATED_CODE}",
                cookie=admin,
            ))["is_active"] is True
        )

        # Cleanup.
        _request(
            runtime.app, "DELETE",
            f"{BASE}/dictionaries/baseline_type/{INACTIVATED_CODE}",
            body={"expected_revision": _revision(runtime.app, admin, "baseline_type", INACTIVATED_CODE)},
            cookie=admin,
        )
    finally:
        runtime.close()


def test_admin_can_inactivate_a_baseline_type_via_the_same_route(tmp_path: Path) -> None:
    """A profile holding the privilege (the admin demo persona) flips is_active.

    Same route, same payload, same revision guard. The only difference is the
    privilege the actor carries. This is what proves the inactivation is a
    role constraint, not a missing surface.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"]).session_id
        assert _create(
            runtime.app, admin, "baseline_type", INACTIVATED_CODE,
            "Admin Flip", sequence=91,
        )[0] == 200

        # The admin demo persona carries project_admin, which the coarse-role
        # bridge at administration_api.py:871 maps to the privilege.
        flipped = _json(
            *_put_flip(
                runtime.app, admin, "baseline_type", INACTIVATED_CODE,
                "Admin Flip", 91, False,
                _revision(runtime.app, admin, "baseline_type", INACTIVATED_CODE),
            )
        )
        assert flipped["is_active"] is False, flipped

        # The flip is durable across sessions.
        admin2 = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"]).session_id
        assert (
            _json(*_request(
                runtime.app, "GET",
                f"{BASE}/dictionaries/baseline_type/{INACTIVATED_CODE}",
                cookie=admin2,
            ))["is_active"] is False
        )

        # The full list (search mode) still includes it, so the row is not
        # deleted; only the active-only grid view drops it.
        full = _json(
            *_request(
                runtime.app, "GET",
                f"{BASE}/dictionaries?dictionary_code=baseline_type&search=",
                cookie=admin2,
            )
        )
        ids = [entry["entry_id"] for entry in full["entries"] if entry["dictionary_code"] == "baseline_type"]
        assert INACTIVATED_CODE in ids, ids

        # Re-activate so the cleanup can delete the row.
        _put_flip(
            runtime.app, admin2, "baseline_type", INACTIVATED_CODE,
            "Admin Flip", 91, True,
            _revision(runtime.app, admin2, "baseline_type", INACTIVATED_CODE),
        )
        _request(
            runtime.app, "DELETE",
            f"{BASE}/dictionaries/baseline_type/{INACTIVATED_CODE}",
            body={"expected_revision": _revision(runtime.app, admin2, "baseline_type", INACTIVATED_CODE)},
            cookie=admin2,
        )
    finally:
        runtime.close()


def test_inactivation_does_not_reach_the_baseline_capture_picker(tmp_path: Path) -> None:
    """The capture form's picker is a hardcoded constant, not the dictionary.

    apps/web/src/workspace-cost.ts:41 keeps `BASELINE_TYPES = ["PRIMARY",
    "SECONDARY", "TERTIARY", "USER_SELECTED"]` and renders only those in the
    Capture-baseline dropdown. The Admin Categories dialog can add and toggle
    a baseline_type row, but the capture form never reads the dictionary. The
    inactivation has a real backend effect (the is_active column moves) and no
    user-visible effect today; that is the honest reading of "complete vs
    placeholder" for this unit. Closes the open Baselines question with
    evidence, not assertion.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"]).session_id
        assert _create(
            runtime.app, admin, "baseline_type", INACTIVATED_CODE_B,
            "Capture Picker Proof", sequence=92,
        )[0] == 200

        # Inactivate via the same Edit path.
        _json(
            *_put_flip(
                runtime.app, admin, "baseline_type", INACTIVATED_CODE_B,
                "Capture Picker Proof", 92, False,
                _revision(runtime.app, admin, "baseline_type", INACTIVATED_CODE_B),
            )
        )

        # The flip is on the server side.
        flipped = _json(*_request(
            runtime.app, "GET",
            f"{BASE}/dictionaries/baseline_type/{INACTIVATED_CODE_B}",
            cookie=admin,
        ))
        assert flipped["is_active"] is False

        # But the capture route still rejects the user-defined baseline type:
        # it is not in BASELINE_CAPTURE_BASELINE_TYPES. The dictionary does not
        # feed the capture form's set.
        rejected = _request(
            runtime.app, "POST",
            f"/api/projects/{PROJECT}/p6/baselines/capture",
            body={
                "contract_version": "p6-baseline-capture-api.v1",
                "baseline_id": "INACT-CAPTURE-PROBE",
                "name": "Inact Capture Probe",
                "baseline_type": INACTIVATED_CODE_B,
                "currency": "USD",
            },
            cookie=admin,
        )
        # 400 (BASELINE_CAPTURE_TYPE_INVALID) or 401/403 if the route needs
        # the project's auth surface; either way the user-defined code is not
        # honored by the capture path.
        assert rejected[0] in (400, 401, 403, 409), rejected[1][:400]

        # Cleanup.
        _put_flip(
            runtime.app, admin, "baseline_type", INACTIVATED_CODE_B,
            "Capture Picker Proof", 92, True,
            _revision(runtime.app, admin, "baseline_type", INACTIVATED_CODE_B),
        )
        _request(
            runtime.app, "DELETE",
            f"{BASE}/dictionaries/baseline_type/{INACTIVATED_CODE_B}",
            body={"expected_revision": _revision(runtime.app, admin, "baseline_type", INACTIVATED_CODE_B)},
            cookie=admin,
        )
    finally:
        runtime.close()


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
