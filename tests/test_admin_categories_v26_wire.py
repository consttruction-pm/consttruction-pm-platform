"""G57530-01 §5 Admin Categories: the wire contract the served dialog parses.

`tests/test_admin_categories_v26.py` (landed by #2276, extended by #2286) walks
what the ten tabs *do*: it creates values, reorders them, nests risks, detaches a
unit of measure and refuses an unprivileged writer. What neither that file nor any
other witness reads is the envelope row 95's Chromium harness depends on - the key
names `parseCategoryGrid` accepts, the `Idempotency-Key` header the panel's create
sends while the existing file only ever puts the key in the body, the refusal the
route raises before the service runs when a write names no revision at all, and the
four move/hierarchy refusals by the code the HTTP answer actually carries. Those are
the facts a browser walk can only see as a bare code in a notice, so this file pins
them at the route and leaves the behaviour to the other witness.

Every leg runs over `open_preview_runtime`, on its own throwaway database, through
WSGI environments exactly as the browser sends them: no direct store access, no
production write, no platform-owner session unless a leg says whose cookie it uses.

Where this file reports a code the route *replaced* rather than the code the handler
raised, that is the finding, not a typo: `error_dto` only keeps the name of an
`AdministrationError`, so a plain `ValueError("INVALID_ADMIN_REVISION")` leaves the
administration block as `ADMIN_REQUEST_INVALID`.
"""

from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path

from construction_pm.administration_persistence import MAX_CATEGORY_DEPTH
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import DEMO_USERS_BY_ROLE

PROJECT = "preview-rps-01"
BASE = f"/api/projects/{PROJECT}/administration"
GRID = f"{BASE}/categories"
DICT = f"{BASE}/dictionaries"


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
        captured["status"] = status

    chunks = b"".join(app(environ, start_response))
    return int(str(captured["status"]).split(" ", 1)[0]), chunks


def _body(status: int, payload: bytes) -> dict:
    return json.loads(payload)


def _ok(status: int, payload: bytes) -> dict:
    assert status == 200, (status, payload[:400])
    return json.loads(payload)


def _answer(status: int, payload: bytes) -> str:
    """The code the HTTP answer carries, which is not always the code raised."""
    return str(_body(status, payload).get("code"))


def _envelope(status: int, payload: bytes, message_key: str) -> dict:
    """The refusal as the browser receives it: code, message key, no retry offered.

    `error_dto`'s `category` chooses the status and then disappears; what arrives is
    `_error`'s envelope, so the key below is the only thing the dialog can localise.
    """
    body = _body(status, payload)
    assert body["message_key"] == message_key, body
    assert body["retryable"] is False, body
    assert body["available_actions"] == [], body
    return body


def _entry(code: str, entry_id: str, label: str, **overrides) -> dict:
    payload = {
        "dictionary_code": code,
        "entry_id": entry_id,
        "label": label,
        "sequence": overrides.pop("sequence", 0),
        "is_active": True,
    }
    payload.update(overrides)
    return payload


def _admin(runtime):
    return runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])


def _add(
    app,
    cookie: str,
    code: str,
    entry_id: str,
    label: str,
    *,
    key: str | None = None,
    **overrides,
):
    """POST one value. `key` sends the header the panel uses; otherwise the body."""
    body = _entry(code, entry_id, label, **overrides)
    headers = {}
    if key is not None:
        headers["Idempotency-Key"] = key
    else:
        body["idempotency_key"] = f"wire-{code}-{entry_id}"
    return _request(app, "POST", DICT, body=body, cookie=cookie, headers=headers or None)


def _rows(app, cookie: str, code: str, search: str | None = None) -> list[dict]:
    query = f"?search={search}" if search else ""
    grid = _ok(*_request(app, "GET", f"{GRID}/{code}{query}", cookie=cookie))
    return grid["rows"]


def _revision(app, cookie: str, code: str, entry_id: str) -> int:
    return int(_ok(*_request(app, "GET", f"{DICT}/{code}/{entry_id}", cookie=cookie))["revision"])


def test_the_tabs_answer_carries_every_flag_the_dialog_switches_on(tmp_path: Path) -> None:
    """§5 p.43: the strip is one tab per category and the flags decide the commands."""
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = _admin(runtime)
        tabs = _ok(*_request(runtime.app, "GET", GRID, cookie=admin.session_id))
        assert tabs["contract_version"] == "p6-administration-api.v1", tabs
        by_code = {tab["code"]: tab for tab in tabs["tabs"]}
        assert [tab["code"] for tab in by_code.values()] == [tab["code"] for tab in tabs["tabs"]]
        # The dialog has no tab-owning logic of its own: every command it enables
        # is a flag on this answer, so a flag that stops arriving silently removes
        # a button the guide describes.
        for code in ("baseline_type", "risk_category", "unit_of_measure", "notebook_topic"):
            assert code in by_code, sorted(by_code)
            tab = by_code[code]
            assert tab["create"] and tab["rename"] and tab["delete"], tab
            assert tab["ordering"], tab
        assert by_code["risk_category"]["hierarchy"] is True, by_code["risk_category"]
        assert "hierarchy" not in by_code["baseline_type"], by_code["baseline_type"]
        assert by_code["wbs_category"]["renameable_category"] is True, by_code["wbs_category"]
        assert by_code["unit_of_measure"]["in_use_confirm"] is True, by_code["unit_of_measure"]
        assert tuple(by_code["notebook_topic"]["attributes"]) == ("eps", "project", "wbs", "activity")
        # p.50: the fourth column set belongs to Notebook Topics and to nothing else.
        assert not any("attributes" in tab for code, tab in by_code.items() if code != "notebook_topic")
    finally:
        runtime.close()


def test_the_grid_answer_names_the_keys_the_row_parser_reads(tmp_path: Path) -> None:
    """The grid is painted from these keys; one rename blanks a column, not a row."""
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = _admin(runtime)
        assert _add(runtime.app, admin.session_id, "risk_category", "W-WIRE", "Wire parent")[0] == 200
        assert (
            _add(
                runtime.app, admin.session_id, "risk_category", "W-CHILD", "Wire child",
                parent_entry_id="W-WIRE", sequence=1,
            )[0]
            == 200
        )
        grid = _ok(*_request(runtime.app, "GET", f"{GRID}/risk_category", cookie=admin.session_id))
        assert set(grid) >= {"contract_version", "tab", "dictionary_code", "rows", "movable", "nestable"}
        assert grid["dictionary_code"] == "risk_category", grid["dictionary_code"]
        assert grid["movable"] is True and grid["nestable"] is True, grid
        parent, child = grid["rows"]
        assert parent["entry_id"] == "W-WIRE" and child["entry_id"] == "W-CHILD", grid["rows"]
        assert set(parent) >= {
            "dictionary_code", "entry_id", "label", "sequence", "is_active",
            "parent_entry_id", "attributes", "revision", "updated_at", "updated_by",
            "depth", "child_count", "reference_count", "references_known",
        }, sorted(parent)
        assert parent["parent_entry_id"] is None and child["parent_entry_id"] == "W-WIRE"
        # Each row names the contract it answers, not only the envelope around it. The Categories
        # tab reads a grid row with the same parser it reads a single-entry reply and refuses one
        # that stays silent (workspace-administration.ts:1123-1125, 1618-1637), so an envelope-only
        # stamp paints "Admin Categories are not available" for every category that holds a value -
        # the collapse row 95 measured in Chromium, not reasoned about.
        assert parent["contract_version"] == "p6-administration-api.v1", sorted(parent)
        assert child["contract_version"] == "p6-administration-api.v1", sorted(child)
        assert parent["depth"] == 0 and child["depth"] == 1, (parent["depth"], child["depth"])
        assert parent["child_count"] == 1 and child["child_count"] == 0
        # A flat tab answers the same keys with the nesting switches off, which is
        # what keeps Shift Right/Left out of the Baseline Types commands.
        flat = _ok(*_request(runtime.app, "GET", f"{GRID}/baseline_type", cookie=admin.session_id))
        assert flat["movable"] is True and flat["nestable"] is False, flat
        assert set(flat["tab"]) == set(grid["tab"]) - {"hierarchy", "cascade_delete"}, flat["tab"]
    finally:
        runtime.close()


def test_an_untracked_tab_leaves_its_references_unknown(tmp_path: Path) -> None:
    """Only a dictionary with an assignment table can answer "in use", and it says so."""
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = _admin(runtime)
        assert _add(runtime.app, admin.session_id, "cost_category", "CC-WIRE", "Wire cost")[0] == 200
        assert _add(runtime.app, admin.session_id, "unit_of_measure", "WKG", "Wire kilogram")[0] == 200
        untracked_grid = _ok(*_request(runtime.app, "GET", f"{GRID}/cost_category", cookie=admin.session_id))
        tracked_grid = _ok(*_request(runtime.app, "GET", f"{GRID}/unit_of_measure", cookie=admin.session_id))
        untracked = untracked_grid["rows"][0]
        tracked = tracked_grid["rows"][0]
        # The dialog prints an em dash for the first and a count for the second, and
        # the difference is these two answers rather than a client-side rule.
        assert untracked["references_known"] is False, untracked
        assert untracked["reference_count"] is None, untracked
        assert tracked["references_known"] is True, tracked
        assert tracked["reference_count"] == 0, tracked
        # And the column is switched on the tab, not on the row: the panel reads the tab off
        # this reply in preference to the strip's entry (workspace-administration.ts:6252) and
        # paints the header and the cell only when tab.has_references is true (:6261, :6289).
        # category_tabs (administration_application.py:945) has always published the flag and
        # dictionary_grid (:1616) answered the static catalogue without it, so a tracked tab
        # counted its assignments into a column that was not on the page - row 95 measured
        # headers ["Unit Abbreviation", "Unit Name", "Revision", ""] on the served Units tab.
        assert untracked_grid["tab"]["has_references"] is False, untracked_grid["tab"]
        assert tracked_grid["tab"]["has_references"] is True, tracked_grid["tab"]
        assert "references_known" not in _ok(
            *_request(runtime.app, "GET", f"{DICT}/cost_category/CC-WIRE", cookie=admin.session_id)
        ), "the single-entry read invents a reference flag the grid owns"
    finally:
        runtime.close()


def test_a_create_without_any_idempotency_key_is_refused(tmp_path: Path) -> None:
    """The create route needs a key; the panel always has one because it mints it."""
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = _admin(runtime)
        status, payload = _request(
            runtime.app, "POST", DICT,
            body=_entry("baseline_type", "BT-NOKEY", "No key"), cookie=admin.session_id,
        )
        assert status == 400, (status, payload[:300])
        assert _answer(status, payload) == "ADMIN_IDEMPOTENCY_KEY_REQUIRED", payload[:300]
        _envelope(status, payload, "error.request.invalid")
        assert _rows(runtime.app, admin.session_id, "baseline_type") == [], "a refused create still stored a row"
    finally:
        runtime.close()


def test_the_idempotency_header_replays_the_first_write(tmp_path: Path) -> None:
    """The header is the panel's own channel, and a replay returns the stored entry."""
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = _admin(runtime)
        body = _entry("baseline_type", "BT-HEAD", "Header unit", sequence=1)
        first = _ok(*_request(
            runtime.app, "POST", DICT, body=body, cookie=admin.session_id,
            headers={"Idempotency-Key": "wire-header-once"},
        ))
        again = _ok(*_request(
            runtime.app, "POST", DICT, body=body, cookie=admin.session_id,
            headers={"Idempotency-Key": "wire-header-once"},
        ))
        assert first["entry_id"] == "BT-HEAD", first
        # A replay is not a second write: same revision, one row, and the timestamp
        # the first call was given rather than a fresh one.
        assert again["revision"] == first["revision"], (first, again)
        assert again["updated_at"] == first["updated_at"], (first, again)
        assert again["label"] == first["label"], (first, again)
        rows = _rows(runtime.app, admin.session_id, "baseline_type")
        assert [row["entry_id"] for row in rows] == ["BT-HEAD"], rows
    finally:
        runtime.close()


def test_one_idempotency_key_cannot_carry_two_different_values(tmp_path: Path) -> None:
    """A reused key over different content is a conflict, not a silent overwrite."""
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = _admin(runtime)
        _ok(*_request(
            runtime.app, "POST", DICT,
            body=_entry("baseline_type", "BT-R1", "First"), cookie=admin.session_id,
            headers={"Idempotency-Key": "wire-reuse"},
        ))
        status, payload = _request(
            runtime.app, "POST", DICT,
            body=_entry("baseline_type", "BT-R2", "Second"), cookie=admin.session_id,
            headers={"Idempotency-Key": "wire-reuse"},
        )
        assert status == 409, (status, payload[:300])
        assert _answer(status, payload) == "ADMIN_IDEMPOTENCY_KEY_REUSE", payload[:300]
        _envelope(status, payload, "error.admin.conflict")
        assert [row["entry_id"] for row in _rows(runtime.app, admin.session_id, "baseline_type")] == ["BT-R1"]
    finally:
        runtime.close()


def test_a_write_that_names_no_revision_is_refused_by_the_route(tmp_path: Path) -> None:
    """§5 pp.45-51 assume an edit carries its revision; the route demands it first."""
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = _admin(runtime)
        assert _add(runtime.app, admin.session_id, "expense_category", "EC-A", "Wire expense")[0] == 200
        for method in ("PUT", "PATCH", "DELETE"):
            status, payload = _request(
                runtime.app, method, f"{DICT}/expense_category/EC-A",
                body={"label": "Renamed blind", "sequence": 0, "is_active": True},
                cookie=admin.session_id,
            )
            assert status == 400, (method, status, payload[:300])
            # The handler raises INVALID_ADMIN_REVISION and error_dto renames it, so
            # the name the panel would have to branch on never reaches the browser.
            assert _answer(status, payload) == "ADMIN_REQUEST_INVALID", (method, payload[:300])
            _envelope(status, payload, "error.request.invalid")
        assert _revision(runtime.app, admin.session_id, "expense_category", "EC-A") == 1
        assert _ok(
            *_request(runtime.app, "GET", f"{DICT}/expense_category/EC-A", cookie=admin.session_id)
        )["label"] == "Wire expense"
    finally:
        runtime.close()


def test_a_non_numeric_revision_is_refused_the_same_way(tmp_path: Path) -> None:
    """A revision that is not digits is refused before it can reach the store."""
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = _admin(runtime)
        assert _add(runtime.app, admin.session_id, "expense_category", "EC-B", "Wire expense")[0] == 200
        for value in ("two", "1x", ""):
            status, payload = _request(
                runtime.app, "PUT", f"{DICT}/expense_category/EC-B?expected_revision={value}",
                body={"label": "Renamed blind", "sequence": 0, "is_active": True},
                cookie=admin.session_id,
            )
            assert status == 400, (value, status, payload[:200])
            assert _answer(status, payload) == "ADMIN_REQUEST_INVALID", (value, payload[:200])
        assert _revision(runtime.app, admin.session_id, "expense_category", "EC-B") == 1
    finally:
        runtime.close()


def test_a_boolean_revision_is_not_mistaken_for_a_number(tmp_path: Path) -> None:
    """JSON `true` is an int in Python; the route says so and refuses the write."""
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = _admin(runtime)
        assert _add(runtime.app, admin.session_id, "expense_category", "EC-C", "Wire expense")[0] == 200
        status, payload = _request(
            runtime.app, "PUT", f"{DICT}/expense_category/EC-C",
            body={"label": "Renamed on a bool", "sequence": 0, "is_active": True,
                  "expected_revision": True},
            cookie=admin.session_id,
        )
        assert status == 400, (status, payload[:300])
        assert _answer(status, payload) == "ADMIN_REQUEST_INVALID", payload[:300]
        assert _revision(runtime.app, admin.session_id, "expense_category", "EC-C") == 1
    finally:
        runtime.close()


def test_a_stale_revision_answers_the_conflict_the_panel_names(tmp_path: Path) -> None:
    """The panel branches on this one code, so it has to survive the reply intact."""
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = _admin(runtime)
        assert _add(runtime.app, admin.session_id, "document_type", "DT-A", "Wire document")[0] == 200
        live = _revision(runtime.app, admin.session_id, "document_type", "DT-A")
        status, payload = _request(
            runtime.app, "PUT", f"{DICT}/document_type/DT-A",
            body={"label": "Written by someone else", "sequence": 0, "is_active": True,
                  "expected_revision": live + 4},
            cookie=admin.session_id,
        )
        assert status == 409, (status, payload[:300])
        assert _answer(status, payload) == "ADMIN_DICTIONARY_REVISION_CONFLICT", payload[:300]
        _envelope(status, payload, "error.admin.conflict")
        # Nothing moved: the refused edit leaves the label and the revision alone.
        again = _ok(*_request(runtime.app, "GET", f"{DICT}/document_type/DT-A", cookie=admin.session_id))
        assert again["label"] == "Wire document" and again["revision"] == live, again
        # The same value written with the live revision succeeds, so the refusal above
        # came from the revision and not from the payload.
        assert _request(
            runtime.app, "PUT", f"{DICT}/document_type/DT-A",
            body={"label": "Renamed in place", "sequence": 0, "is_active": True,
                  "expected_revision": live},
            cookie=admin.session_id,
        )[0] == 200
    finally:
        runtime.close()


def test_an_unknown_tab_code_is_refused_on_every_verb(tmp_path: Path) -> None:
    """A code outside the catalogue is refused on the reads and the writes alike."""
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = _admin(runtime)
        grid = _request(runtime.app, "GET", f"{GRID}/made_up_tab", cookie=admin.session_id)
        assert grid[0] == 400, grid[1][:200]
        assert _answer(*grid) == "INVALID_ADMIN_DICTIONARY_CODE", grid[1][:200]
        create = _request(
            runtime.app, "POST", DICT,
            body=_entry("made_up_tab", "X-1", "Anywhere"), cookie=admin.session_id,
        )
        assert _answer(*create) == "INVALID_ADMIN_DICTIONARY_CODE", create[1][:200]
        # The single-entry read is the one verb that answers not-found, because the
        # dialog treats a gone value and a never-existent one identically.
        read = _request(runtime.app, "GET", f"{DICT}/made_up_tab/X-1", cookie=admin.session_id)
        assert read[0] == 404, read[1][:200]
        assert _answer(*read) == "ADMIN_DICTIONARY_NOT_FOUND", read[1][:200]
        move = _request(
            runtime.app, "POST", f"{DICT}/made_up_tab/X-1/move",
            body={"direction": "up"}, cookie=admin.session_id,
        )
        assert _answer(*move) == "INVALID_ADMIN_DICTIONARY_CODE", move[1][:200]
    finally:
        runtime.close()


def test_a_direction_outside_the_four_the_guide_names_is_refused(tmp_path: Path) -> None:
    """§5 p.49 names four Shift commands; a fifth never reaches the reorder."""
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = _admin(runtime)
        assert _add(runtime.app, admin.session_id, "risk_category", "RC-D1", "First risk")[0] == 200
        assert _add(runtime.app, admin.session_id, "risk_category", "RC-D2", "Second risk", sequence=1)[0] == 200
        before = [row["entry_id"] for row in _rows(runtime.app, admin.session_id, "risk_category")]
        for direction in ("sideways", "up-up", "UP", ""):
            status, payload = _request(
                runtime.app, "POST", f"{DICT}/risk_category/RC-D2/move",
                body={"direction": direction}, cookie=admin.session_id,
            )
            assert status == 400, (direction, status, payload[:200])
            assert _answer(status, payload) == "INVALID_ADMIN_MOVE_DIRECTION", (direction, payload[:200])
        assert [row["entry_id"] for row in _rows(runtime.app, admin.session_id, "risk_category")] == before
        # The same entry moves with a name the guide does use, so the refusals above
        # came from the direction and not from the tab or the row.
        moved = _ok(*_request(
            runtime.app, "POST", f"{DICT}/risk_category/RC-D2/move",
            body={"direction": "up"}, cookie=admin.session_id,
        ))
        assert moved["direction"] == "up" and moved["contract_version"] == "p6-administration-api.v1"
        assert [row["entry_id"] for row in moved["entries"]] == ["RC-D2", "RC-D1"], moved["entries"]
    finally:
        runtime.close()


def test_a_nest_request_on_a_flat_tab_is_refused(tmp_path: Path) -> None:
    """§5 p.49 gives hierarchy to Risk Categories alone; the route holds the line."""
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = _admin(runtime)
        assert _add(runtime.app, admin.session_id, "baseline_type", "BT-N1", "First baseline")[0] == 200
        assert _add(runtime.app, admin.session_id, "baseline_type", "BT-N2", "Second baseline", sequence=1)[0] == 200
        for direction in ("right", "left"):
            status, payload = _request(
                runtime.app, "POST", f"{DICT}/baseline_type/BT-N2/move",
                body={"direction": direction}, cookie=admin.session_id,
            )
            assert status == 400, (direction, status, payload[:200])
            assert _answer(status, payload) == "ADMIN_DICTIONARY_NOT_HIERARCHICAL", payload[:200]
            _envelope(status, payload, "error.request.invalid")
        # Up and down still work here: the refusal is about nesting, not ordering.
        assert _request(
            runtime.app, "POST", f"{DICT}/baseline_type/BT-N2/move",
            body={"direction": "up"}, cookie=admin.session_id,
        )[0] == 200
        # A value the tab does not have at all is a not-found rather than a refusal.
        missing = _request(
            runtime.app, "POST", f"{DICT}/baseline_type/BT-GONE/move",
            body={"direction": "up"}, cookie=admin.session_id,
        )
        assert missing[0] == 404, missing[1][:200]
        assert _answer(*missing) == "ADMIN_DICTIONARY_NOT_FOUND", missing[1][:200]
    finally:
        runtime.close()


def test_a_parent_chain_deeper_than_the_store_allows_is_refused(tmp_path: Path) -> None:
    """Help is silent on a depth limit; the store has one and the route reports it."""
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = _admin(runtime)
        accepted: list[str] = []
        refusal: tuple[int, str, str] | None = None
        for level in range(MAX_CATEGORY_DEPTH + 3):
            entry_id = f"RC-L{level + 1}"
            body = _entry(
                "risk_category", entry_id, f"Level {level + 1}", sequence=level,
                parent_entry_id=accepted[-1] if accepted else None,
            )
            status, payload = _request(
                runtime.app, "POST", DICT, body=body, cookie=admin.session_id,
                headers={"Idempotency-Key": f"wire-depth-{level}"},
            )
            if status != 200:
                refusal = (status, _answer(status, payload), str(payload[:200]))
                break
            accepted.append(entry_id)
        assert refusal is not None, f"nothing stopped the chain at {len(accepted)} levels"
        # The guard counts the value being written, so the deepest accepted chain is
        # MAX_CATEGORY_DEPTH long and the next level is the one refused.
        assert len(accepted) == MAX_CATEGORY_DEPTH, accepted
        assert refusal[0] == 400, refusal
        assert refusal[1] == "ADMIN_DICTIONARY_TOO_DEEP", refusal
        rows = _rows(runtime.app, admin.session_id, "risk_category")
        assert max(row["depth"] for row in rows) == MAX_CATEGORY_DEPTH - 1, rows
        assert rows[-1]["child_count"] == 0, rows[-1]
    finally:
        runtime.close()


def test_the_search_answer_narrows_the_rows_and_keeps_the_tab(tmp_path: Path) -> None:
    """The dialog's one text field is this query; the count under it is its reply."""
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = _admin(runtime)
        for entry_id, label in (("BT-S1", "Alpha baseline"), ("BT-S2", "Beta baseline"), ("BT-S3", "Gamma")):
            assert _add(runtime.app, admin.session_id, "baseline_type", entry_id, label)[0] == 200
        all_rows = _ok(*_request(runtime.app, "GET", f"{GRID}/baseline_type", cookie=admin.session_id))
        assert [row["entry_id"] for row in all_rows["rows"]] == ["BT-S1", "BT-S2", "BT-S3"], all_rows["rows"]
        # A search is a filter on the same route, not a second contract: the tab, the
        # switches and the contract version all still arrive.
        narrow = _ok(*_request(
            runtime.app, "GET", f"{GRID}/baseline_type?search=baseline", cookie=admin.session_id
        ))
        assert [row["entry_id"] for row in narrow["rows"]] == ["BT-S1", "BT-S2"], narrow["rows"]
        assert narrow["tab"] == all_rows["tab"], narrow["tab"]
        assert narrow["movable"] is True and narrow["nestable"] is False, narrow
        by_id = _ok(*_request(
            runtime.app, "GET", f"{GRID}/baseline_type?search=S3", cookie=admin.session_id
        ))
        assert [row["entry_id"] for row in by_id["rows"]] == ["BT-S3"], by_id["rows"]
        nothing = _ok(*_request(
            runtime.app, "GET", f"{GRID}/baseline_type?search=nothing-here", cookie=admin.session_id
        ))
        # The empty answer is an empty list on a 200, which is why the dialog can tell
        # "no values match" apart from a category that has none published.
        assert nothing["rows"] == [] and nothing["dictionary_code"] == "baseline_type", nothing
        parented = _ok(*_request(
            runtime.app, "GET", f"{GRID}/baseline_type?search=Alpha", cookie=admin.session_id
        ))
        assert parented["rows"][0]["parent_entry_id"] is None, parented["rows"]
    finally:
        runtime.close()


def test_the_write_answer_names_the_actor_the_route_used(tmp_path: Path) -> None:
    """§8 p.61 gates the write on the signed-in account, so the row must record it.

    The same route answers are the only place the reorder's own cost is visible:
    what a Shift Up spends a revision on is decided by the numbers, not by which
    row the operator selected, so both shapes are measured here rather than
    assumed by the browser walk.
    """
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = _admin(runtime)
        created = _ok(*_request(
            runtime.app, "POST", DICT,
            body=_entry("issue_type", "IT-A", "Wire issue"), cookie=admin.session_id,
            headers={"Idempotency-Key": "wire-actor-create"},
        ))
        assert created["updated_by"] == admin.user_id, created
        assert created["revision"] == 1, created
        assert _add(runtime.app, admin.session_id, "issue_type", "IT-B", "Second issue", sequence=1)[0] == 200
        assert _request(
            runtime.app, "POST", f"{DICT}/issue_type/IT-B/move",
            body={"direction": "up"}, cookie=admin.session_id,
        )[0] == 200
        grid = {row["entry_id"]: row for row in _rows(runtime.app, admin.session_id, "issue_type")}
        assert [row["entry_id"] for row in _rows(runtime.app, admin.session_id, "issue_type")] == ["IT-B", "IT-A"]
        assert grid["IT-A"]["updated_by"] == admin.user_id, grid["IT-A"]
        assert grid["IT-B"]["updated_by"] == admin.user_id, grid["IT-B"]
        # The route passes the session's own user as the actor, so the service guard
        # on a mismatched actor cannot be reached through HTTP at all; the recorded
        # identity above is the observable half of that rule.
        history = _ok(*_request(runtime.app, "GET", f"{BASE}/history", cookie=admin.session_id))
        events = [
            event for event in history["events"]
            if event["entity_kind"] == "dictionary" and event["entity_id"].startswith("issue_type/IT-")
        ]
        assert events, history["events"][:2]
        assert {event["actor_id"] for event in events} == {admin.user_id}, events[:3]
        # What the reorder was audited against. The row the operator moved keeps its
        # revision here for one reason and one reason only: _add numbered IT-B the same 1
        # the create had left on IT-A, so the resequence had nothing to change on the moved
        # row and spent the sibling whose sequence absorbed it. The general rule is the
        # number, not the row - the leg below shows the shape the served panel actually
        # produces, where two distinct numbers swap and both rows are spent.
        assert [(event["entity_id"], event["action"]) for event in events] == [
            ("issue_type/IT-A", "updated"),
            ("issue_type/IT-B", "created"),
            ("issue_type/IT-A", "created"),
        ], events
        assert grid["IT-B"]["revision"] == 1 and grid["IT-A"]["revision"] == 2, grid
        # §5 pp.44-51 promise a Shift Up and stay silent on its cost, so the cost is stated
        # here: renumbering both values writes both, and each write spends one revision.
        assert _add(runtime.app, admin.session_id, "issue_type", "IT-C", "Third issue",
                    sequence=3)[0] == 200
        assert _request(
            runtime.app, "POST", f"{DICT}/issue_type/IT-C/move",
            body={"direction": "up"}, cookie=admin.session_id,
        )[0] == 200
        moved = {row["entry_id"]: row for row in _rows(runtime.app, admin.session_id, "issue_type")}
        assert [row["entry_id"] for row in _rows(runtime.app, admin.session_id, "issue_type")] == [
            "IT-B", "IT-C", "IT-A",
        ], [row["entry_id"] for row in _rows(runtime.app, admin.session_id, "issue_type")]
        assert [(row["entry_id"], row["sequence"], row["revision"]) for row in
                sorted(moved.values(), key=lambda r: r["sequence"])] == [
            ("IT-B", 1, 1), ("IT-C", 2, 2), ("IT-A", 3, 3),
        ], moved
    finally:
        runtime.close()
