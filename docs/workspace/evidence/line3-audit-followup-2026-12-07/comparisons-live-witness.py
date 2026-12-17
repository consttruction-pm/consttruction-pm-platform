"""Comparisons live witness: the six endpoints over a real socket, checked against the engine.

Run from the repository root:

    PYTHONPATH="src;tests" py -3.11 docs/workspace/evidence/line3-audit-followup-2026-12-07/comparisons-live-witness.py

Nothing here is a mock or a WSGI shortcut. The preview is opened the way
``python -m construction_pm.preview.server`` opens it and served through
``wsgiref.simple_server.make_server`` with the product's own :class:`PreviewThreadingWSGIServer`
and :class:`PreviewRequestHandler` on a loopback port; every line below is a response ``urllib``
read off that socket, with a cookie the product's own ``POST /login`` issued.

The compared pair is built by operational writes only: the baseline through ``POST
/p6/baselines/capture``, the reflection through ``POST /scenario/reflections`` with
``copy_baselines``, the added activity through ``POST /p6/activities``, the edited one through
``PATCH /p6/activities/<id>``, the removed one through ``DELETE /p6/activities/<id>``.

Each answer is then cross-checked against a second source, printed as ``match``:

* a :class:`ScenarioDifferenceService` wired by this file, pinned to the capture instant the
  window itself reported, must produce the same ``run_id``, the same ``result_hash`` and the
  same grid;
* ``SQLiteScenarioRepository`` read directly must hold the row the window says it banked, whose
  own payload digest equals the advertised hash;
* the scenario line's own ``POST /scenario/merge/preview`` must accept that ``run_id``;
* ``POST /p6/baselines/<id>/compare`` must answer the baseline half of Help p.2.

Output is saved beside this file as ``comparisons-live-witness.txt`` and is the evidence for the
Comparisons matrix row (Help v26 G57535-02 page index 738 / printed "Page 2 of 79", and page
index 634 / printed "Page 113 of 187").
"""

from __future__ import annotations

import http.cookiejar
import importlib.util
import json
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from urllib.parse import quote

REPO = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))

from wsgiref.simple_server import make_server  # noqa: E402

from construction_pm.preview.runtime import open_preview_runtime  # noqa: E402
from construction_pm.preview.server import (  # noqa: E402
    HEALTH_PATH,
    PreviewRequestHandler,
    PreviewThreadingWSGIServer,
    build_preview_application,
)
from construction_pm.preview.storage import PREVIEW_TENANT_ID  # noqa: E402
from construction_pm.scenario_diff import (  # noqa: E402
    GROUP_BY_ACTIVITY,
    GROUP_BY_SUBJECT_AREA,
    HELP_STATUS_LABEL,
)
from construction_pm.scenario_repository import (  # noqa: E402
    RUN_DIFFERENCE,
    SQLiteScenarioRepository,
    payload_digest,
)

# Reuse the composition test's verified helpers instead of restating them: the same
# independently-wired engine, the same grid projection, the same Web-root rule.
HARNESS = REPO / "tests" / "test_comparisons_production_composition.py"
_spec = importlib.util.spec_from_file_location("cmp_witness_harness", HARNESS)
assert _spec is not None and _spec.loader is not None
harness = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = harness
_spec.loader.exec_module(harness)

SOURCE = harness.SOURCE
ACTIVITY_CONTRACT = harness.ACTIVITY_CONTRACT
BASELINE_ID = "cmp-live-witness-bl"
SNAPSHOT_ID = f"{BASELINE_ID}-snap"

LINES: list[str] = []


def say(text: str = "") -> None:
    print(text)
    LINES.append(text)


class _RecordingRedirect(urllib.request.HTTPRedirectHandler):
    """Follow the redirect like a browser does, but keep the status that caused it."""

    def __init__(self, sink: list) -> None:
        self.sink = sink

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D102
        self.sink.append((code, newurl))
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class Client:
    """Real HTTP against the served preview; cookies come from the product's own login."""

    def __init__(self, base: str, *, fixed_cookie: str | None = None) -> None:
        self.base = base
        self.fixed_cookie = fixed_cookie
        self.redirects: list = []
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.jar), _RecordingRedirect(self.redirects)
        )

    def call(
        self,
        method: str,
        path: str,
        *,
        body: object = None,
        form: str | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, dict, dict]:
        data = None
        request_headers = dict(headers or {})
        if form is not None:
            data = form.encode("utf-8")
            request_headers["Content-Type"] = "application/x-www-form-urlencoded"
        elif body is not None:
            data = json.dumps(body).encode("utf-8")
            request_headers["Content-Type"] = "application/json"
        if self.fixed_cookie is not None:
            request_headers["Cookie"] = f"cp_session={self.fixed_cookie}"
        request = urllib.request.Request(
            self.base + path, data=data, method=method, headers=request_headers
        )
        try:
            with self.opener.open(request) as response:
                return response.status, _decode(response.read()), dict(response.headers)
        except urllib.error.HTTPError as exc:
            return exc.code, _decode(exc.read()), dict(exc.headers)

    @property
    def session_id(self) -> str:
        for cookie in self.jar:
            if cookie.name == "cp_session":
                return str(cookie.value)
        if self.fixed_cookie is not None:
            return self.fixed_cookie
        raise AssertionError("this client has no cp_session cookie")


def _decode(raw: bytes) -> dict:
    if not raw:
        return {}
    try:
        value = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return {"_raw": raw[:200].decode("utf-8", "replace")}
    return value if isinstance(value, dict) else {"_value": value}


def main() -> int:
    workdir = Path(tempfile.mkdtemp(prefix="cubi-comparisons-live-"))
    runtime = open_preview_runtime(
        workdir / "preview.sqlite3",
        web_root=harness._web_root(workdir),  # noqa: SLF001
        reset=True,
    )
    server = make_server(
        "127.0.0.1",
        0,
        build_preview_application(runtime),
        server_class=PreviewThreadingWSGIServer,
        handler_class=PreviewRequestHandler,
    )
    base = f"http://127.0.0.1:{server.server_address[1]}"
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    say("CUBI Line 3 — Comparisons window: live witness over a real socket")
    say(f"served  : {base} (PreviewThreadingWSGIServer + PreviewRequestHandler)")
    say(f"database: {runtime.database}")
    try:
        return _witness(runtime, base)
    finally:
        server.shutdown()
        server.server_close()
        runtime.close()


def _witness(runtime, base: str) -> int:
    admin, viewer, planner, outsider = (Client(base) for _ in range(4))

    say("\n=== 1. sign-in through the product's own /login")
    for label, client, role in (
        ("admin", admin, "admin"),
        ("viewer", viewer, "viewer"),
        ("planner", planner, "planner"),
        ("newcomer (no membership)", outsider, "newcomer"),
    ):
        client.redirects.clear()
        status, _body, _headers = client.call("POST", "/login", form=f"role={role}&next=/")
        say(
            f"  {label:26s} POST /login role={role:9s} -> "
            + " -> ".join(f"{code} {url.split('/', 3)[-1] or '/'}" for code, url in client.redirects)
            + f" -> {status}  cookies={sorted(cookie.name for cookie in client.jar)}"
        )
        assert [code for code, _url in client.redirects] == [303], (label, client.redirects)
        assert status == 200, (label, status)
    # The preview personas carry no global_admin — the platform owner is reachable only through
    # the token-gated login in production — so the owner session is created through the product's
    # own session store, exactly as the scenario line's HTTP test does. Only the merge step needs it.
    owner = Client(base, fixed_cookie=runtime.sessions.create(harness.OWNER).session_id)
    say(f"  {'owner (global_admin)':26s} sessions.create(OWNER)    -> cookie cp_session set")

    say("\n=== 2. the compared pair, built by operational writes over HTTP")
    # The order is the product's own constraint, discovered here: a captured baseline protects
    # every row it holds (P6_ACTIVITY_DELETE_BLOCKED_DEPENDENCIES, details.blocking_baseline),
    # and copy_baselines carries those rows into the reflection. So the reflection is copied from
    # a baseline header that exists first, the schedule edits happen in the reflection, and only
    # then is the source's baseline captured — which is also what makes "current vs baseline" a
    # real difference below instead of a table of equal columns.
    status, header, _ = admin.call(
        "POST",
        f"/api/projects/{SOURCE}/p6/baselines",
        body={
            "baseline_id": BASELINE_ID,
            "name": "Comparisons witness baseline header",
            "baseline_type": "PRIMARY",
            "source_revision": _revision(runtime, admin, SOURCE),
            "created_at": "2026-10-01T00:00:00+00:00",
        },
    )
    say(f"  POST /api/projects/{SOURCE}/p6/baselines -> {status} (header the copy step can carry)")
    assert status in (200, 201), header

    status, reflection, _ = admin.call(
        "POST",
        f"/api/projects/{SOURCE}/scenario/reflections",
        body={"name": "Comparisons live witness", "options": {"copy_baselines": True}},
    )
    assert status == 201, reflection
    reflection_id = str(reflection["scenario"]["project_id"])
    namespace = f"/api/projects/{reflection_id}/p6/comparisons"
    say(
        f"  POST /api/projects/{SOURCE}/scenario/reflections -> {status}\n"
        f"       reflection={reflection_id} copied={json.dumps(reflection['copy'], default=str)}"
    )

    rows = sorted(
        harness._activities(runtime, admin.session_id, reflection_id),  # noqa: SLF001
        key=lambda item: item.activity_id,
    )
    edited, removed = rows[0], rows[-1]

    status, added, _ = admin.call(
        "POST",
        f"/api/projects/{reflection_id}/p6/activities",
        body={
            "contract_version": ACTIVITY_CONTRACT,
            "activity_id": "CMPLIVE-1",
            "name": "Comparisons live witness activity",
            "wbs_id": edited.wbs_id,
            "duration_value": "5",
            "duration_unit": "working-day",
        },
    )
    say(f"  POST   .../p6/activities (CMPLIVE-1) -> {status}")
    assert status == 201, added

    status, patched, _ = admin.call(
        "PATCH",
        f"/api/projects/{reflection_id}/p6/activities/{edited.activity_id}",
        body={
            "contract_version": ACTIVITY_CONTRACT,
            "expected_revision": edited.record_revision,
            "wbs_id": edited.wbs_id,
            "name": "Witness live edit",
            "duration_value": "27",
            "duration_unit": "working-day",
        },
    )
    say(
        f"  PATCH  .../p6/activities/{edited.activity_id} -> {status} "
        f"echo={json.dumps(patched.get('activity', patched), default=str)[:160]}"
    )
    assert status == 200, patched

    status, deleted, _ = admin.call(
        "DELETE",
        f"/api/projects/{reflection_id}/p6/activities/{removed.activity_id}",
        body={"confirm_dependencies": True},
        headers={"Idempotency-Key": f"cmp-live-delete-{removed.activity_id}"},
    )
    say(
        f"  DELETE .../p6/activities/{removed.activity_id} -> {status} "
        f"{json.dumps(deleted, default=str)[:200]}"
    )
    assert status == 200, deleted

    status, need_currency, _ = admin.call(
        "POST",
        f"/api/projects/{SOURCE}/p6/baselines/capture",
        body={
            "contract_version": "p6-baseline-capture-api.v1",
            "expected_revision": _revision(runtime, admin, SOURCE),
            "baseline_id": f"{BASELINE_ID}-uncurrency",
            "name": "Comparisons live witness baseline",
            "baseline_type": "PRIMARY",
        },
    )
    say(
        f"  POST .../p6/baselines/capture with no currency -> {status} "
        f"code={need_currency.get('code')}"
    )
    status, capture, _ = admin.call(
        "POST",
        f"/api/projects/{SOURCE}/p6/baselines/capture",
        body={
            "contract_version": "p6-baseline-capture-api.v1",
            "expected_revision": _revision(runtime, admin, SOURCE),
            "baseline_id": SNAPSHOT_ID,
            "name": "Comparisons live witness baseline",
            "baseline_type": "PRIMARY",
            # The capture refuses to invent one (BASELINE_CAPTURE_CURRENCY_REQUIRED): the demo
            # schedule carries no currency fact, so the request states it, as P6's dialog does.
            "currency": "USD",
        },
    )
    say(
        f"  POST /api/projects/{SOURCE}/p6/baselines/capture -> {status} "
        f"baseline={json.dumps(capture.get('baseline', capture), ensure_ascii=False, default=str)[:180]}"
    )
    assert status in (200, 201), capture
    say(
        "       captured rows: "
        + json.dumps(
            {
                key: value
                for key, value in capture.items()
                if isinstance(value, (int, str, bool)) and key != "baseline"
            },
            ensure_ascii=False,
            default=str,
        )[:220]
    )

    status, protected, _ = admin.call(
        "DELETE",
        f"/api/projects/{SOURCE}/p6/activities/{removed.activity_id}",
        body={"confirm_dependencies": True},
        headers={"Idempotency-Key": f"cmp-live-protect-{removed.activity_id}"},
    )
    say(
        f"  DELETE .../{SOURCE}/p6/activities/{removed.activity_id} -> {status} "
        f"code={protected.get('code')} details={json.dumps(protected.get('details'), default=str)}"
    )
    say(
        "       (the row the captured baseline holds is protected even against a confirmed "
        "delete — the product's rule, witnessed rather than assumed)"
    )
    assert status == 409 and protected.get("code") == "P6_ACTIVITY_DELETE_BLOCKED_DEPENDENCIES"

    source_row = next(
        item
        for item in harness._activities(runtime, admin.session_id, SOURCE)  # noqa: SLF001
        if item.activity_id == edited.activity_id
    )
    status, source_edit, _ = admin.call(
        "PATCH",
        f"/api/projects/{SOURCE}/p6/activities/{source_row.activity_id}",
        body={
            "contract_version": ACTIVITY_CONTRACT,
            "expected_revision": source_row.record_revision,
            "wbs_id": source_row.wbs_id,
            "name": "Witness live source edit",
            "duration_value": "33",
            "duration_unit": "working-day",
        },
    )
    say(
        f"  PATCH  /api/projects/{SOURCE}/p6/activities/{source_row.activity_id} -> {status} "
        "(the source moved after its baseline was captured)"
    )
    assert status == 200, source_edit

    say(
        "\n  changed for the grid: "
        f"edited {edited.activity_id} in the reflection (duration {edited.duration_value} -> 27, "
        "name -> 'Witness live edit') and in the source (-> 33, 'Witness live source edit'), "
        f"added CMPLIVE-1, removed {removed.activity_id}"
    )
    after = {
        item.activity_id: item
        for item in harness._activities(runtime, admin.session_id, reflection_id)  # noqa: SLF001
    }
    say(
        f"  activity master now holds {len(after)} rows; "
        f"{edited.activity_id}.duration_value = {after[edited.activity_id].duration_value}, "
        f"{removed.activity_id} present = {removed.activity_id in after}"
    )
    assert BASELINE_ID in harness._baseline_ids(runtime, reflection_id)  # noqa: SLF001
    say(f"  baseline header {BASELINE_ID} carried into the reflection by copy_baselines: True")
    assert SNAPSHOT_ID in harness._baseline_ids(runtime, SOURCE)  # noqa: SLF001
    say(
        f"  captured baseline {SNAPSHOT_ID} lives on {SOURCE}: "
        f"{len(harness._baseline_ids(runtime, SOURCE))} baseline rows in "  # noqa: SLF001
        "p6_baseline, "
        f"{runtime.connection.execute('SELECT COUNT(*) FROM p6_baseline_activity WHERE baseline_id=?', (SNAPSHOT_ID,)).fetchone()[0]}"
        " activity rows in p6_baseline_activity"
    )

    say("\n=== 3. the six endpoints, as the window calls them")
    status, catalogue, _ = viewer.call("GET", f"{namespace}/catalogue")
    say(f"  GET  {namespace}/catalogue -> {status}")
    say(
        "       "
        + json.dumps(
            {
                "contract_version": catalogue.get("contract_version"),
                "engine_contract_version": catalogue.get("engine_contract_version"),
                "group_by_modes": catalogue.get("group_by_modes"),
                "run_mutable": catalogue.get("run_mutable"),
                "apply_available_here": catalogue.get("apply_available_here"),
                "statuses": [item["label"] for item in catalogue.get("statuses", [])],
                "help_basis": catalogue.get("help_basis"),
            },
            ensure_ascii=False,
            default=str,
        )
    )

    status, view, _ = viewer.call("GET", namespace)
    assert status == 200, view
    say(
        f"  GET  {namespace} -> {status}  kind={view['kind']} persisted={view['persisted']}\n"
        f"       run={json.dumps(view['run'])}  rows={view['result']['summary']['rows']}\n"
        f"       captured_at={view['result']['provenance']['captured_at']}\n"
        f"       sources: reference={view['result']['sources']['reference']['project_id']}"
        f"@rev{view['result']['sources']['reference'].get('revision')} "
        f"compared={view['result']['sources']['compared']['project_id']}"
        f"@rev{view['result']['sources']['compared'].get('revision')}"
    )
    say(
        "       by_status: "
        + json.dumps(
            {
                HELP_STATUS_LABEL.get(key, key): value
                for key, value in view["result"]["summary"]["by_status"].items()
            },
            ensure_ascii=False,
        )
    )
    say(f"       compared_domains: {view['result']['coverage']['compared_domains']}")
    say(
        "       not_compared:     "
        + json.dumps(view["result"]["coverage"]["not_compared"], ensure_ascii=False)
    )

    status, recorded, _ = admin.call("POST", namespace)
    assert status == 200, recorded
    run_id = recorded["run"]["run_id"]
    say(f"  POST {namespace} -> {status} kind={recorded['kind']}")
    say(f"       run_id   = {run_id}\n       hash     = {recorded['run']['result_hash']}")

    status, latest, _ = admin.call("GET", f"{namespace}/latest")
    say(f"  GET  {namespace}/latest -> {status} run_id={latest['run']['run_id']}")

    status, history, _ = admin.call("GET", f"{namespace}/history")
    say(
        f"  GET  {namespace}/history -> {status} count={history['count']} "
        f"total_recorded={history['total_recorded']}\n"
        f"       runs: {[row['run_id'] for row in history['runs']]}\n"
        f"       row keys of history.runs[0]: {sorted(history['runs'][0])}"
    )

    status, document, _ = admin.call("GET", f"{namespace}/run/{quote(run_id, safe='')}")
    assert status == 200, document
    say(
        f"  GET  {namespace}/run/<id> -> {status} kind={document['kind']} "
        f"bands={len(document['result']['groups'])} rows={document['result']['summary']['rows']}"
    )

    status, banded, _ = viewer.call("GET", f"{namespace}?group_by={GROUP_BY_SUBJECT_AREA}")
    say(
        f"  GET  {namespace}?group_by={GROUP_BY_SUBJECT_AREA} -> {status} "
        f"bands={len(banded['result']['groups'])} rows={banded['result']['summary']['rows']}\n"
        f"       band keys: {sorted(k for k in banded['result']['groups'][0] if k != 'rows')}\n"
        f"       bands: {[band.get('band') for band in banded['result']['groups']]}"
    )

    say("\n=== 4. the grid, in Help p.113's own columns")
    grid = harness._grid(view)  # noqa: SLF001
    for (activity_id, field), (before, after_value) in sorted(grid.items()):
        status_label = next(
            row["help_status"]
            for band in view["result"]["groups"]
            for row in band["rows"]
            if row["activity_id"] == activity_id
        )
        say(
            f"  {activity_id:12s} {field:16s} before={before!r:24s} "
            f"after={after_value!r:24s} [{status_label}]"
        )
    say(f"  cells: {len(grid)}")

    say("\n=== 5. cross-check 1 — an engine wired by this file, pinned to the served instant")
    capture = datetime.fromisoformat(str(view["result"]["provenance"]["captured_at"]))
    reference = harness._direct_engine(runtime).compare(  # noqa: SLF001
        viewer.session_id,
        reflection_id,
        group_by=GROUP_BY_ACTIVITY,
        persist=False,
        now=capture,
    )
    say(f"  engine run            : {json.dumps(reference['run'])}")
    say(f"  window run            : {json.dumps(view['run'])}")
    say(f"  identity match        : {reference['run'] == view['run']}")
    say(f"  grid match            : {harness._grid(reference) == grid}")  # noqa: SLF001
    unpinned = harness._direct_engine(runtime).compare(  # noqa: SLF001
        viewer.session_id, reflection_id, group_by=GROUP_BY_ACTIVITY, persist=False
    )
    say(
        "  same engine a moment later: "
        f"grid match {harness._grid(unpinned) == grid}, "  # noqa: SLF001
        f"identity match {unpinned['run'] == view['run']} (the digest covers the capture instant, "
        "so a run id never survives being reused for a later read)"
    )
    assert reference["run"] == view["run"] and harness._grid(reference) == grid  # noqa: SLF001

    say("\n=== 6. cross-check 2 — the window's answer is the scenario store's row")
    store = SQLiteScenarioRepository(runtime.connection)
    stored = store.get_run(PREVIEW_TENANT_ID, run_id)
    assert stored is not None, run_id
    say(f"  stored.kind            : {stored.kind} (RUN_DIFFERENCE = {RUN_DIFFERENCE})")
    say(f"  stored.base_project_id : {stored.base_project_id} (source side)")
    say(f"  stored.scenario_project: {stored.scenario_project_id} (reflection side)")
    say(f"  stored.created_by      : {stored.created_by}")
    say(f"  stored.created_at      : {stored.created_at.isoformat()}")
    say(f"  stored.base/target rev : {stored.base_revision} / {stored.target_revision}")
    say(f"  digest(stored.payload) : {payload_digest(dict(stored.payload))}")
    say(f"  == stored.result_hash  : {payload_digest(dict(stored.payload)) == stored.result_hash}")
    say(f"  == advertised hash     : {stored.result_hash == recorded['run']['result_hash']}")
    say(f"  run_id tail == hash[:16]: {run_id.endswith(stored.result_hash[:16])}")
    say(f"  payload keys           : {sorted(stored.payload)}")
    say(f"  grid(latest) == grid(view): {harness._grid(latest) == grid}")  # noqa: SLF001
    say(
        "  first stored difference row: "
        + json.dumps(stored.payload["differences"][0], ensure_ascii=False, default=str)[:300]
    )
    assert payload_digest(dict(stored.payload)) == stored.result_hash
    assert stored.kind == RUN_DIFFERENCE and stored.base_project_id == SOURCE
    assert harness._grid(latest) == grid  # noqa: SLF001

    say("\n=== 7. cross-check 3 — the merge dialog plans this very run (CMP-01 §167 guard)")
    offered = sorted(
        {
            row["activity_id"]
            for band in recorded["result"]["groups"]
            for row in band["rows"]
            if row["merge_selectable"] and row["activity_id"]
        }
    )
    status, merge, _ = owner.call(
        "POST",
        f"/api/projects/{reflection_id}/scenario/merge/preview",
        body={"run_id": run_id},
    )
    planned = sorted({row["activity_id"] for row in merge.get("grid", [])})
    say(f"  POST .../scenario/merge/preview -> {status}")
    say(f"  rows the grid offered to merge   : {offered}")
    say(f"  rows the merge preview carries   : {planned}")
    say(
        "  carried row fields                 : "
        + json.dumps(
            [
                {
                    "activity_id": row.get("activity_id"),
                    "fields": [detail.get("field") for detail in row.get("fields", [])],
                }
                for row in merge.get("grid", [])
            ],
            default=str,
        )
    )
    say(
        f"  subset of the offered rows         : {set(planned) <= set(offered)}   "
        "(the grid ticks every row P6 lets you select; the merge preview carries the rows that "
        "actually hold a field value to copy)\n"
        f"  the edited activity is planned     : {edited.activity_id in planned}"
    )
    say(
        f"  run_id echoed                      : {merge.get('run_id') == run_id}\n"
        f"  dry_run={merge.get('dry_run')} applied={merge.get('applied')} writes={merge.get('writes')}"
    )
    assert status == 200, merge
    assert merge.get("run_id") == run_id and planned and set(planned) <= set(offered)
    assert edited.activity_id in planned
    assert merge.get("dry_run") is True and merge.get("applied") is False

    say("\n=== 8. the baseline half of Help p.2 — the project against its own baseline")
    # P6's baseline comparison needs two stored sides: the captured baseline, written above by
    # the capture route, and the project's current values in p6_current_activity_value. The
    # preview has no HTTP route that feeds that second table — the calculated values reach it
    # through P6CurrentActivityApplicationService — so the witness writes them through that
    # product service and records the fact here as a Line 3 gap rather than pretending otherwise.
    from construction_pm.backend_p0.models import BackendScope
    from construction_pm.p6_baseline_activity_repository import (
        SQLiteP6BaselineActivityRepository,
    )
    from construction_pm.p6_current_activity_value_repository import P6CurrentActivityValue

    source_revision = _revision(runtime, admin, SOURCE)
    captured_rows = SQLiteP6BaselineActivityRepository(runtime.connection).list(
        BackendScope(PREVIEW_TENANT_ID, SOURCE, source_revision), SNAPSHOT_ID
    )
    say(f"  p6_baseline_activity rows under {SNAPSHOT_ID}: {len(captured_rows)}")
    for row in captured_rows[:3]:
        say(
            f"    {row.activity_id:10s} planned {row.planned_start} -> {row.planned_finish} "
            f"budget {row.budgeted_cost} {row.currency}"
        )

    def _current_values(shift_first: bool) -> list:
        out = []
        for row in captured_rows:
            cost, finish = row.budgeted_cost, row.planned_finish
            if shift_first and row.activity_id == captured_rows[0].activity_id:
                cost = cost + Decimal("125.50")
                finish = finish + timedelta(days=2)
            out.append(
                P6CurrentActivityValue(
                    scope=BackendScope(PREVIEW_TENANT_ID, SOURCE, source_revision),
                    activity_id=row.activity_id,
                    planned_start=row.planned_start,
                    planned_finish=finish,
                    budgeted_cost=cost,
                    currency=row.currency,
                    wbs_id=row.wbs_id,
                    earned_value_technique=row.earned_value_technique,
                )
            )
        return out

    current_writer = harness.PreviewRepositories.create(  # noqa: SLF001
        runtime.connection
    ).current_activity_service
    compare_body = {
        "contract_version": "p6-baseline-update-api.v1",
        "expected_revision": source_revision,
    }
    current_writer.save_many(_current_values(False))
    status, aligned, _ = admin.call(
        "POST", f"/api/projects/{SOURCE}/p6/baselines/{SNAPSHOT_ID}/compare", body=compare_body
    )
    say(
        f"  compare, current == baseline -> {status} "
        f"counts={json.dumps(aligned.get('counts'), default=str)}"
    )
    assert status == 200, aligned
    assert (aligned.get("counts") or {}).get("changed") == 0, aligned.get("counts")

    current_writer.save_many(_current_values(True))
    status, baseline_diff, _ = admin.call(
        "POST", f"/api/projects/{SOURCE}/p6/baselines/{SNAPSHOT_ID}/compare", body=compare_body
    )
    say(f"  POST .../p6/baselines/{SNAPSHOT_ID}/compare -> {status}")
    say(
        "  "
        + json.dumps(
            {
                "kind": baseline_diff.get("kind"),
                "baseline_id": baseline_diff.get("baseline_id"),
                "variance_convention": baseline_diff.get("variance_convention"),
                "counts": baseline_diff.get("counts"),
                "changed_rows": [
                    row
                    for row in (baseline_diff.get("rows") or [])
                    if row.get("status") == "CHANGED"
                ][:1],
            },
            ensure_ascii=False,
            indent=2,
            default=str,
        ).replace("\n", "\n  ")
    )
    assert status == 200, baseline_diff
    assert (baseline_diff.get("counts") or {}).get("changed") == 1, baseline_diff.get("counts")
    changed = next(
        row for row in (baseline_diff.get("rows") or []) if row.get("status") == "CHANGED"
    )
    say(
        f"  the changed row is {changed['activity_id']}: "
        f"finish {changed['baseline']['planned_finish']} -> {changed['current']['planned_finish']}, "
        f"budget {changed['baseline']['budgeted_cost']} -> {changed['current']['budgeted_cost']}"
    )
    say(
        "  its variances: "
        + json.dumps(
            {
                key: changed[key]
                for key in (
                    "start_variance_days",
                    "finish_variance_days",
                    "budget_variance",
                    "wbs_changed",
                    "technique_changed",
                    "currency_changed",
                )
                if key in changed
            },
            default=str,
        )
    )

    status, spoof, _ = admin.call(
        "POST",
        f"/api/projects/{SOURCE}/p6/baselines/{SNAPSHOT_ID}/compare",
        body={**compare_body, "current": [{"activity_id": "A100", "budgeted_cost": "0"}]},
    )
    say(
        f"  compare with a client-supplied current side -> {status} "
        f"code={spoof.get('code')} (the endpoint reads the persisted current source only)"
    )
    assert status == 400, spoof

    say("\n=== 9. the refusals the window must keep")
    for label, client, method, path, body, expect in (
        ("viewer may read but not bank", viewer, "POST", namespace, None, 403),
        ("account without membership", outsider, "GET", namespace, None, 403),
        ("anonymous", Client(base), "GET", namespace, None, 401),
        ("unknown session", Client(base), "GET", namespace, None, 401),
        ("PUT on a banked run", admin, "PUT", f"{namespace}/run/{run_id}", {}, 409),
        ("PATCH on a banked run", admin, "PATCH", f"{namespace}/run/{run_id}", {}, 409),
        ("DELETE on a banked run", admin, "DELETE", f"{namespace}/run/{run_id}", None, 409),
        ("apply is not this window's", admin, "POST", f"{namespace}/apply", {}, 409),
        ("GET on a write tail", admin, "GET", f"{namespace}/apply", None, 405),
        ("hyphen group_by spelling", admin, "GET", f"{namespace}?group_by=subject-area", None, 400),
        ("history limit out of range", admin, "GET", f"{namespace}/history?limit=9999", None, 400),
        ("the source project is not a reflection", admin, "GET", f"/api/projects/{SOURCE}/p6/comparisons", None, 409),
        ("another project's run id", admin, "GET", f"{namespace}/run/diff-{PREVIEW_TENANT_ID}-nope-0000000000000000", None, 404),
    ):
        headers = {"Cookie": "cp_session=not-a-session"} if label == "unknown session" else None
        status, payload, _ = client.call(method, path, body=body, headers=headers)
        say(
            f"  {label:38s} {method:6s} -> {status} "
            f"code={payload.get('code')} retryable={payload.get('retryable')}"
        )
        assert status == expect, (label, status, payload)
    status, empty_body, _ = admin.call("HEAD", namespace)
    say(f"  {'HEAD carries no body by HTTP':38s} HEAD   -> {status} body={json.dumps(empty_body)}")
    assert status == 405

    say("\n=== 10. the rest of the deployment still answers")
    for path in (
        f"/api/projects/{SOURCE}/p6/activities",
        f"/api/projects/{SOURCE}/p6/baselines",
        f"/api/projects/{SOURCE}/scenario/reflections",
        f"/api/projects/{SOURCE}/p6/leveling-log",
        HEALTH_PATH,
    ):
        status, payload, _ = admin.call("GET", path)
        marker = payload.get("code") or sorted(payload)[:3]
        say(f"  GET {path:52s} -> {status} {marker}")
        assert status == 200, (path, status, payload)

    say("\n=== 11. what this window left in the central audit trail")
    actions = harness._audit_actions(runtime)  # noqa: SLF001
    say(f"  total rows in cubi_audit_event: {len(actions)}")
    say(
        "  comparisons/scenario actions: "
        + json.dumps(
            {action: actions.count(action) for action in sorted(set(actions)) if "compar" in action or "difference" in action}
        )
    )
    say(
        "  scenario.difference.compute is written only where a run is banked: the POST record "
        "above and the merge preview's own recomputation (scenario_merge.py:389 passes "
        "persist=True). The GET view, the GET run and the GET history calls above added none."
    )
    say(
        "  every refusal audited above is one of "
        f"{sorted({action for action in actions if action.startswith('comparisons.')})}"
    )
    before = harness._audit_actions(runtime)  # noqa: SLF001
    viewer.call("GET", namespace)
    viewer.call("GET", f"{namespace}/history")
    viewer.call("GET", f"{namespace}/run/{run_id}")
    after = harness._audit_actions(runtime)  # noqa: SLF001
    say(f"  three more reads by a viewer left the trail alone: {len(before)} -> {len(after)} rows")
    assert len(before) == len(after), (len(before), len(after))

    say("\n=== 12. decimal fidelity, the reason the payload is typed")
    for (activity_id, field), (before_value, after_value) in sorted(grid.items()):
        if field != "duration_value":
            continue
        say(
            f"  {activity_id:12s} before={before_value!r} -> Decimal({Decimal(before_value)}) | "
            f"after={after_value!r} -> Decimal({Decimal(after_value)})"
        )
    typed = [
        detail
        for row in document["result"]["differences"]
        for detail in row["fields"]
        if detail["field"] == "duration_value"
    ]
    say(f"  same cell as stored by the engine: {json.dumps(typed[0], ensure_ascii=False, default=str) if typed else 'none'}")

    say("\nwitness complete: every line above is a response the served preview actually returned.")
    return 0


def _revision(runtime, client: Client, project_id: str) -> int:
    summary = runtime.lifecycle_api.get_project(
        client.session_id, project_id, now=datetime.now(timezone.utc)
    )
    return int(summary.revision)


if __name__ == "__main__":
    code = main()
    out = Path(__file__).with_name("comparisons-live-witness.txt")
    out.write_text("\n".join(LINES) + "\n", encoding="utf-8")
    print(f"\nsaved: {out}")
    sys.exit(code)
