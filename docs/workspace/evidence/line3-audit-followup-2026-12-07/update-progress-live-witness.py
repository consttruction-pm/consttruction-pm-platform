"""PRO-001 Update Progress: live witness over the composed HTTP family and the real stores.

Run from the repository root:

    PYTHONPATH=src py -3 docs/workspace/evidence/line3-audit-followup-2026-12-07/update-progress-live-witness.py

    # and, to hand the real bodies to the web client witness:
    set UP_BODIES_OUT=<path>   (this script writes them; see update-progress-web-parse.mts)

Nothing here is a mock of the part being proved. The stores are the real SQLite repositories the
family reads and writes over one shared connection (project schedule settings, Activity Master rows,
resource assignments, the append-only receipt register), the service is
:class:`construction_pm.update_progress_api.UpdateProgressService`, the transport is
:class:`construction_pm.http.update_progress_routes.UpdateProgressHttpRoutes` reached through
:class:`construction_pm.http.wsgi.ProjectLifecycleWsgiApp` — so every block below is a WSGI round
trip with cookies, a query string and a JSON body, exactly as the dialog sends it. Both harnesses are
imported from the suites that guard the same behaviour (``tests/test_update_progress_production_composition.py``
and ``tests/test_update_progress_routes.py``) so this file cannot drift from them.

Every number printed after a write is read back out of the stores, not out of the response, and the
plan's promises are compared with the rows the run left behind: that comparison is what shows the
preview is not theatre.

Help basis (G57535-02, committed v26 text): the toolbar sentence of Ch.3; Ch.6 printed "Page 13 of 61"
(the window the spotlight rule names) and printed "Page 18 of 61" (the arithmetic promise, including
"update the remaining units according to the new data date"); Ch.14 printed "Page 181 of 187" (the
dialog's fields and its three Update Progress For rules) and printed "Page 182 of 187" (the four Apply
bullets and "changes Current Data date to the New Data Date you specify"); the Units tab's
"At Complete Units(or Cost) = Actual Units(or Cost) + Remaining Units(or Cost)" is what makes the third
bullet computable. The authorizing option is Admin > Project "Apply Actuals" (G57530-01, chunk 489),
because v26 gives Update Progress no option box of its own.

SCOPE: Engineering module only. This script writes no repository file and opens no network socket.
"""

from __future__ import annotations

import dataclasses
import importlib.util
import json
import os
import sys
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO))


def _load(name: str, relative: str):
    path = REPO / relative
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


# The service's own fixtures: real SQLite stores, and the HTTP stubs the route suite uses for the
# session, the Admin box and the authorization policy.
comp = _load("up_live_harness", "tests/test_update_progress_production_composition.py")
routes_mod = _load("up_live_http_harness", "tests/test_update_progress_routes.py")

SCOPE = comp.SCOPE
BLOCKS: dict[str, object] = {}
DUMP_PATH = Path(os.environ["UP_BODIES_OUT"]) if os.environ.get("UP_BODIES_OUT") else None
NAMESPACE = routes_mod.UPDATE_PROGRESS_NAMESPACE
PATH = f"/api/projects/{SCOPE.project_id}/p6/{NAMESPACE}"


def show(title: str, payload: object) -> None:
    print(f"\n--- {title}")
    print(json.dumps(payload, indent=2, sort_keys=True, default=str) if not isinstance(payload, str) else payload)
    BLOCKS[title] = payload


def brief(response: dict) -> dict:
    """The round trip the way the window sees it: status line plus the parsed JSON body."""
    return {"status": response["status"], "status_line": response["status_line"], "body": {
        key: value for key, value in response.items() if key not in {"status", "status_line"}
    }}


def stored_state(stores) -> dict:
    """Everything a run is allowed to have changed, read from the repositories themselves."""

    settings = stores.settings.get(SCOPE)

    def day(value) -> str:
        """The stored row says None where the plan says null; both have to read as absent here,
        otherwise the harness invents a date called "None" and reports a drift that is its own."""

        return "" if value is None else str(value)

    return {
        "data_date": str(settings.schedule_options.data_date),
        "settings_revision": settings.record_revision,
        "activities": {
            activity_id: {
                "actual_start": day(row.actual_start),
                "actual_finish": day(row.actual_finish),
                "remaining_duration": row.remaining_duration,
                "percent_complete": float(row.percent_complete) if row.percent_complete is not None else None,
                "status_code": str(getattr(getattr(row.status_code, "value", row.status_code), "", "")),
            }
            for activity_id, row in ((aid, stores.activities.get(SCOPE, aid)) for aid in ("A100", "A200", "A300", "A400"))
        },
        "assignment_RA1": {
            "actual_units": str(stores.assignments.get(SCOPE, "RA1").actual_units),
            "remaining_units": str(stores.assignments.get(SCOPE, "RA1").remaining_units),
            "units": str(stores.assignments.get(SCOPE, "RA1").units),
        },
        "register_rows": len(stores.runs.list_rows(SCOPE, limit=50)),
    }


def request(app, method: str, path: str, *, query: str = "", body: dict | None = None) -> dict:
    try:
        return routes_mod._request(app, method, path, query=query, body=body)
    except Exception as exc:  # noqa: BLE001 - the witness records what the app raised instead of hiding it
        return {"status": 0, "status_line": f"raised {type(exc).__name__}", "error": str(exc)}


class _ScopedContext:
    """The opened project's context, pointed at the same scope the real stores hold.

    The route suite's stub answers an authorization context for a fixed project id, which is right
    for its own assertions and wrong here: the witness has to survive the cross-scope guard, so the
    context and the authorization context are made to agree the way the deployment's do.
    """

    def __init__(self, scope) -> None:
        self.tenant_id = scope.tenant_id
        self.project_id = scope.project_id
        self.revision = scope.project_revision
        self.cross_scope = False

    def authorization_context(self, roles):
        return routes_mod.AuthorizationContext(
            tenant_id=self.tenant_id,
            project_id=self.project_id,
            user_id="u1",
            roles=frozenset({"planner"}),
        )


def build_app(stores, *, write: bool = True, read: bool = True, box: bool = True, module: bool = True,
              service=None):
    """The family over the real service, mounted the way the deployment mounts it.

    ``service`` lets one witness run carry two injected clocks over the same stores: the register's
    run id is seeded from tenant|project|revision|now|actor, so a second apply only banks a second
    row once the instant moves.
    """

    audit = routes_mod._StubAudit()
    administration = routes_mod._StubAdministration(module_allowed=module, mutation_allowed=box)
    context = _ScopedContext(SCOPE)
    sessions = routes_mod._StubSessions(context=context)
    http_routes = routes_mod.UpdateProgressHttpRoutes(
        service=stores.service if service is None else service,
        sessions=sessions,
        administration_api=administration,
        authorization_policy=routes_mod._StubPolicy(write=write, read=read),
        audit_recorder=audit,
    )
    app = routes_mod._wsgi_app(http_routes)
    return app, audit, administration, http_routes


def main() -> int:
    stores = comp._Stores()
    app, audit, administration, http_routes = build_app(stores)

    print("=" * 78)
    print("PRO-001 Update Progress - live witness over the composed family and the real stores")
    print("generated: " + datetime.now().strftime("%Y-%m-%d %H:%M")
          + " by  PYTHONPATH=src UP_BODIES_OUT=$UP_BODIES_OUT py -3 "
            "docs/workspace/evidence/line3-audit-followup-2026-12-07/update-progress-live-witness.py")
    print("repo head: " + os.popen("git -C " + chr(34) + str(REPO) + chr(34) + " rev-parse --short HEAD").read().strip())
    print(f"path: {PATH}   scope: {SCOPE}")
    print("=" * 78)

    # 1. the row the dialog opens on, asked for by name while the workspace still holds the id
    row = request(app, "GET", PATH, query="project_name=Tower%20A")
    show("1. GET /p6/update-progress (the row)", brief(row))
    print(f"   current data date: {row.get('current_data_date')}   activities: {row.get('activity_count')}"
          f"   settings revision: {row.get('settings_revision')}")
    print(f"   recalculate modes: {[(o['value'], o['label_en']) for o in row.get('recalculate_modes', [])]}")
    print(f"   scope options: {[(o['value'], o['label_en']) for o in row.get('scope_modes', [])]}")
    print(f"   no date is invented: new_data_date={row.get('new_data_date')!r}")

    # 2. the catalogue, which is the dialog's two switches and its limits
    catalogue = request(app, "GET", f"{PATH}/catalogue")
    show("2. GET /p6/update-progress/catalogue", brief(catalogue))
    print(f"   scope modes: {catalogue.get('scope_modes')}")
    print(f"   recalculate modes: {catalogue.get('recalculate_modes')}")
    print(f"   not implemented: {catalogue.get('not_implemented')}")
    print(f"   immutability: {catalogue.get('immutability')}")
    print(f"   help citations: {sorted((catalogue.get('help') or {}).keys())}")

    # 3. the counted window, which the dialog reads before either radio is chosen
    counts = request(app, "GET", f"{PATH}/counts", query="new_data_date=2026-01-31")
    show("3. GET /p6/update-progress/counts?new_data_date=2026-01-31", brief(counts))
    print(f"   highlighted: {counts.get('highlighted')}   refused: {counts.get('refused')}"
          f"   facts: {counts.get('facts')} ({counts.get('facts_source')})")
    print(f"   the counts read is bare: kind={counts.get('kind')!r} contract={counts.get('contract_version')!r}")

    # 4. a data date that does not move forward is refused on the counts read too
    back = request(app, "GET", f"{PATH}/counts", query="new_data_date=2026-01-14")
    show("4. GET /p6/update-progress/counts?new_data_date=2026-01-14", brief(back))
    print(f"   refusal code: {back.get('error')}   counters it still knows: {back.get('highlighted')}/{back.get('refused')}")

    # 5. a plan: the identical arithmetic, no write
    before = stored_state(stores)
    plan_body = {
        "new_data_date": "2026-01-31",
        "scope_mode": "all_highlighted",
        "recalculate_mode": "by_duration_type",
        "expected_settings_revision": row.get("settings_revision"),
        "project_name": "Tower A",
    }
    plan = request(app, "POST", f"{PATH}/plan", body=plan_body)
    show("5. POST /p6/update-progress/plan", {"request": plan_body, **brief(plan)})
    after_plan = stored_state(stores)
    print(f"   envelope: kind={plan.get('kind')} contract={plan.get('contract_version')}")
    print(f"   writes flag: {plan.get('writes')}   digest: {plan.get('content_sha256')}")
    print(f"   counts: {plan.get('counts')}   totals: {plan.get('totals')}")
    print(f"   scope basis: {plan.get('scope_basis')}")
    for promised in plan.get("rows", []):
        print(f"   {promised['activity_id']} in_scope={promised['in_scope']} changed={promised['changed']}"
              f" treated_as_units={promised['treated_as_units']}"
              f" before={promised['before']} after={promised['after']}")
        print(f"       formulas={promised['formulas']} limitations={promised['limitations']}"
              f" day_basis={promised['day_basis']} ratio={promised['ratio']} ({promised['ratio_basis']})")
        print(f"       assignments={promised['assignments']}")
    print(f"   stores before the plan: data date {before['data_date']} rev {before['settings_revision']}"
          f" register {before['register_rows']}")
    print(f"   stores after the plan:  data date {after_plan['data_date']} rev {after_plan['settings_revision']}"
          f" register {after_plan['register_rows']}")
    assert before == after_plan, "a plan must change nothing in the stores"
    assert plan.get("writes") is False, "the preview must say it wrote nothing"

    # 6. the apply: the identical body, and the stores prove the write
    run = request(app, "POST", f"{PATH}/run", body=plan_body)
    show("6. POST /p6/update-progress/run", brief(run))
    after_run = stored_state(stores)
    applied = run.get("applied") or {}
    print(f"   applied: {applied}")
    print(f"   receipt: {run.get('run_id')} digest {run.get('content_sha256')}")
    print(f"   data date: {before['data_date']} -> {after_run['data_date']}")
    print(f"   settings revision: {before['settings_revision']} -> {after_run['settings_revision']}")
    print(f"   register rows: {before['register_rows']} -> {after_run['register_rows']}")
    print(f"   assignment RA1 units: {before['assignment_RA1']} -> {after_run['assignment_RA1']}")
    promised_rows = {entry["activity_id"]: entry for entry in plan.get("rows", [])}
    disagreeing_total = 0
    for activity_id, promised in promised_rows.items():
        after = promised.get("after") or {}
        stored = after_run["activities"][activity_id]

        def norm(value) -> str:
            """One shape for both sides of the comparison: JSON says 40.0 where the row says
            Decimal('40.0'), and a date says 2026-01-05 where the row says date(2026, 1, 5)."""

            if value is None:
                return ""
            if isinstance(value, bool):
                return str(value)
            if isinstance(value, (int, float, Decimal)):
                return f"{float(value):.4f}"
            return str(value)

        checks = {
            "actual_start": (after.get("actual_start"), stored["actual_start"]),
            "actual_finish": (after.get("actual_finish"), stored["actual_finish"]),
            "remaining_duration": (after.get("remaining_duration"), stored["remaining_duration"]),
            "percent_complete": (after.get("percent_complete"), stored["percent_complete"]),
        }
        drift = [f"{key}: planned {a!r} stored {b!r}" for key, (a, b) in checks.items() if norm(a) != norm(b)]
        if promised["in_scope"] and promised["changed"]:
            disagreeing_total += len(drift)
        print(f"   {activity_id} (planned in_scope={promised['in_scope']} changed={promised['changed']}):"
              f" plan {after.get('actual_start')}..{after.get('actual_finish')}"
              f" rem={after.get('remaining_duration')} pct={after.get('percent_complete')}"
              f" | stored {stored['actual_start']}..{stored['actual_finish']}"
              f" rem={stored['remaining_duration']} pct={stored['percent_complete']}"
              + (f"  DRIFT: {'; '.join(drift)}" if drift and promised["changed"] else "  plan equals the stored row"))
    assert after_run["data_date"] == "2026-01-31", "Apply changes the Current Data date to the New Data Date"
    assert after_run["settings_revision"] == before["settings_revision"] + 1, "the register moved one revision"
    assert after_run["register_rows"] == before["register_rows"] + 1, "exactly one receipt was banked"
    assert disagreeing_total == 0, f"a changed row drifted from its promise {disagreeing_total} times"
    # Help's Units-tab identity, checked on the row the run rewrote rather than asserted from here.
    assignment = stores.assignments.get(SCOPE, "RA1")
    at_complete = assignment.actual_units + assignment.remaining_units
    units = assignment.units
    print(f"   At Complete = Actual + Remaining = {assignment.actual_units} + {assignment.remaining_units}"
          f" = {at_complete}; the assignment budget is {units};"
          f" Actual = pct({float(stores.activities.get(SCOPE, 'A100').percent_complete)}) x At Complete"
          f" = {Decimal(str(float(stores.activities.get(SCOPE, 'A100').percent_complete))) * at_complete / 100}")

    # 7. the register reads back what was banked, and the read-back is the receipt document
    runs = request(app, "GET", f"{PATH}/runs", query="limit=50")
    show("7. GET /p6/update-progress/runs?limit=50", brief(runs))
    listed = (runs.get("runs") or [{}])[0]
    print(f"   count: {runs.get('count')}   first row: {listed.get('run_id')}")
    print(f"   register columns: considered={listed.get('considered_count')} changed={listed.get('changed_count')}"
          f" refused={listed.get('refused_count')} revision={listed.get('settings_revision')}")
    opened = request(app, "GET", f"{PATH}/runs/{listed.get('run_id', '')}")
    show("8. GET /p6/update-progress/runs/<id> (the register read-back)", brief(opened))
    print(f"   same document as the apply answered: kind={opened.get('kind') == run.get('kind')}"
          f" contract={opened.get('contract_version') == run.get('contract_version')}"
          f" help={opened.get('help') == run.get('help')} digest={opened.get('content_sha256') == run.get('content_sha256')}")
    print(f"   verified by the store: {opened.get('verified')}   applied is unrecoverable: {'applied' not in opened}")
    stored_rows = stores.runs.list_rows(SCOPE, limit=50)
    stored_sha = stored_rows[0]["content_sha256"] if stored_rows else None
    from construction_pm.update_progress import content_sha256 as digest_of
    from construction_pm.update_progress_persistence import _digest_subset

    body = {key: value for key, value in opened.items() if key not in {"status", "status_line"}}
    try:
        recomputed = digest_of(_digest_subset(body))
    except Exception as exc:  # noqa: BLE001 - a register row that cannot be re-hashed is the finding
        recomputed = f"raised {type(exc).__name__}: {exc}"
    print(f"   stored digest: {stored_sha}")
    print(f"   recomputed here over the register's own columns: {recomputed}")
    print(f"   recompute equals the stored and the answered digest: "
          f"{recomputed == stored_sha == run.get('content_sha256')}")

    # 8. the spent revision is refused before any arithmetic runs, and nothing is written
    again = request(app, "POST", f"{PATH}/run", body=plan_body)
    show("9. POST /p6/update-progress/run (spent revision)", brief(again))
    print(f"   refusal: status {again.get('status')} code {again.get('code')} message_key {again.get('message_key')}")
    after_stale = stored_state(stores)
    print(f"   stores after the refusal: data date {after_stale['data_date']} rev {after_stale['settings_revision']}"
          f" register {after_stale['register_rows']}")
    assert after_stale["register_rows"] == after_run["register_rows"], "a refusal banks nothing"

    # 9. the row re-read: the window's own refresh after a run
    reread = request(app, "GET", PATH)
    show("10. GET /p6/update-progress (re-read after the run)", brief(reread))
    print(f"   current data date: {row.get('current_data_date')} -> {reread.get('current_data_date')}")
    print(f"   settings revision: {row.get('settings_revision')} -> {reread.get('settings_revision')}")
    print(f"   last_run on the row: {(reread.get('last_run') or {}).get('run_id')}")

    # 10. the selected scope sends the layout's ids and touches only them. Two bodies run here:
    #     the one the window first posted, whose mode was the catalogue's sentence key, and the
    #     corrected one. The refusal is kept in the record because it is the fact that made the
    #     client read its switch through updateProgressRecalculateMode.
    trap_body = {
        "new_data_date": "2026-02-28",
        "scope_mode": "selected",
        "recalculate_mode": "always_recalculate",
        "expected_settings_revision": reread.get("settings_revision"),
        "selected_activity_ids": ["A300"],
    }
    trapped = request(app, "POST", f"{PATH}/plan", body=trap_body)
    show("11a. POST /p6/update-progress/plan (sentence key sent as a mode)", {"request": trap_body, **brief(trapped)})
    print(f"   the refusal the client was fixed for: status {trapped.get('status')} code {trapped.get('code')}")
    assert trapped.get("status") == 400, "a mode the family never answered has to be refused"
    assert trapped.get("code") == "UPDATE_PROGRESS_RECALCULATE_MODE_INVALID"
    assert stored_state(stores)["register_rows"] == after_run["register_rows"], "a refused mode banks nothing"

    selected_body = {
        "new_data_date": "2026-02-28",
        "scope_mode": "selected",
        # Help Ch.6 (printed "Page 13 of 61") gives the switch two answers, and the row and the
        # catalogue both carry this one.
        "recalculate_mode": "always",
        "expected_settings_revision": reread.get("settings_revision"),
        "selected_activity_ids": ["A300"],
    }
    selected = request(app, "POST", f"{PATH}/plan", body=selected_body)
    show("11b. POST /p6/update-progress/plan (selected scope, mode always)", {"request": selected_body, **brief(selected)})
    in_scope = [entry["activity_id"] for entry in selected.get("rows", []) if entry.get("in_scope")]
    print(f"   rows: {[(entry['activity_id'], entry['in_scope'], entry['scope_reason']) for entry in selected.get('rows', [])]}")
    print(f"   counts: {selected.get('counts')}   treated as units: "
          f"{[(entry['activity_id'], entry['treated_as_units']) for entry in selected.get('rows', [])]}")
    print(f"   in scope: {in_scope}")
    assert selected.get("status") == 200, f"the corrected mode was refused: {selected.get('code')}"
    assert in_scope == ["A300"], f"the selected scope reached rows outside the layout: {in_scope}"
    selected_run = request(app, "POST", f"{PATH}/run", body=selected_body)
    show("12a. POST /p6/update-progress/run (same instant as the first apply)", brief(selected_run))
    frozen = stored_state(stores)
    print(f"   the idempotency seed is tenant|project|revision|now|actor, and the harness clock is frozen:")
    print(f"   status {selected_run.get('status')} code {selected_run.get('code')}"
          f" nested {(selected_run.get('details') or {}).get('detail', {}).get('code')}")
    print(f"   register rows: {after_run['register_rows']} -> {frozen['register_rows']}")
    assert selected_run.get("status") == 409, "an apply whose run id is already banked is refused, not doubled"
    assert ((selected_run.get("details") or {}).get("detail") or {}).get("code") == "UPDATE_PROGRESS_RUN_DUPLICATE"
    assert frozen["register_rows"] == after_run["register_rows"], "the refused apply banks nothing"

    # Moving the clock is the only change: the register's own seed has to see a different instant
    # before it will take a second row, which is what makes a double click harmless.
    later_service = dataclasses.replace(
        stores.service, clock=lambda: datetime(2026, 2, 1, 9, 5, tzinfo=timezone.utc)
    )
    later_app, _, _, _ = build_app(stores, service=later_service)
    selected_run = request(later_app, "POST", f"{PATH}/run", body=selected_body)
    show("12b. POST /p6/update-progress/run (selected scope, mode always)", brief(selected_run))
    after_selected = stored_state(stores)
    wrote = list(selected_run.get("updated_activity_ids", [])) if selected_run.get("status") == 200 else []
    print(f"   data date: {after_run['data_date']} -> {after_selected['data_date']}")
    print(f"   activities the run says it wrote: {wrote}")
    print(f"   A100 untouched by this run: {after_selected['activities']['A100'] == after_run['activities']['A100']}")
    print(f"   A300 moved: {after_selected['activities']['A300'] != after_run['activities']['A300']}"
          f" -> {after_selected['activities']['A300']}")
    print(f"   register rows: {frozen['register_rows']} -> {after_selected['register_rows']}")
    assert selected_run.get("status") == 200, f"the corrected selected run was refused: {selected_run.get('code')}"
    assert all(activity in {"A300"} for activity in wrote), f"a selected-scope run wrote outside its ids: {wrote}"
    assert after_selected["data_date"] == "2026-02-28", "the run moved the current data date to the new one"
    assert after_selected["register_rows"] == frozen["register_rows"] + 1, "each apply banks one row"

    # 11. the Admin box decides, and the profile is read before the coarse role
    no_box_app, no_box_audit, no_box_admin, _ = build_app(stores, box=False)
    refused = request(no_box_app, "POST", f"{PATH}/run", body={
        "new_data_date": "2026-03-31",
        "scope_mode": "all_highlighted",
        "recalculate_mode": "by_duration_type",
        "expected_settings_revision": after_selected["settings_revision"],
    })
    show("13. POST /p6/update-progress/run with the Admin box off", brief(refused))
    print(f"   refusal: status {refused.get('status')} code {refused.get('code')}")
    print(f"   the box the route bound to: {getattr(no_box_admin.routes[-1], 'key', None)}"
          f" help_page {getattr(no_box_admin.routes[-1], 'help_page', None)}"
          f" v26_page {getattr(no_box_admin.routes[-1], 'v26_page', None)}")
    planned_no_box = request(no_box_app, "POST", f"{PATH}/plan", body={
        "new_data_date": "2026-03-31", "scope_mode": "all_highlighted",
        "recalculate_mode": "by_duration_type",
        "expected_settings_revision": after_selected["settings_revision"],
    })
    print(f"   the box-off profile is refused the preview too: status {planned_no_box.get('status')}"
          f" code {planned_no_box.get('code')}")
    # The preview is a POST too, so the same box answers it: p.489 governs the whole family, and the
    # arithmetic is not run for a profile the matrix refused. This is the sentence in the routes
    # docstring that the client's own hint text repeats (workspace-update-progress.ts:190-199).
    assert planned_no_box.get("status") == 403, "the box decides the preview as well as the write"
    assert planned_no_box.get("code") == "PRIVILEGE_DENIED", planned_no_box.get("code")
    reader_app, reader_audit, _, _ = build_app(stores, write=False, read=False)
    denied_read = request(reader_app, "GET", PATH)
    denied_plan = request(reader_app, "POST", f"{PATH}/plan", body=plan_body)
    show("14. GET + POST /plan with neither read nor write",
         {"read": brief(denied_read), "plan": brief(denied_plan)})
    print(f"   read as a stranger: status {denied_read.get('status')} code {denied_read.get('code')}")
    print(f"   plan as a stranger: status {denied_plan.get('status')} code {denied_plan.get('code')}")
    # 14b. which gate actually answered that stranger. plan_body still names revision 1, so 409
    #      SETTINGS_STALE is the compare-and-set speaking, not an authorization refusal. Send the same
    #      profile a forward date with no revision named at all: the box is on for it, and the routes
    #      precedence (tests/test_update_progress_routes.py:403-421, shared with the merged Apply
    #      Actuals family) says the coarse role is not consulted once the matrix says yes. So this
    #      preview answers 200 while the read of the same row answers 403, and the record says so
    #      instead of leaving a 409 to be read as a denial.
    stranger_open = request(reader_app, "POST", f"{PATH}/plan", body={
        "new_data_date": "2026-03-15", "scope_mode": "all_highlighted",
        "recalculate_mode": "by_duration_type",
    })
    show("14b. POST /plan with neither read nor write and no revision named",
         {"status": stranger_open.get("status"), "kind": stranger_open.get("kind"),
          "counts": stranger_open.get("counts"), "writes": stranger_open.get("writes"),
          "body": stranger_open})
    assert denied_read.get("status") == 403, "a stranger cannot read the dialog row"
    assert denied_plan.get("code") == "UPDATE_PROGRESS_SETTINGS_STALE", denied_plan.get("code")
    assert stranger_open.get("status") == 200 and stranger_open.get("writes") is False, (
        f"the box, not the coarse role, owns this family's POSTs: {stranger_open.get('code')}")
    print(f"   no revision named: status {stranger_open.get('status')} writes {stranger_open.get('writes')}"
          f" -> the preview is the box's answer, and the write gate is the box, not the role")
    after_stranger = stored_state(stores)
    print(f"   stores after the stranger: data date {after_stranger['data_date']} rev {after_stranger['settings_revision']}"
          f" register {after_stranger['register_rows']}")
    assert after_stranger["register_rows"] == after_selected["register_rows"], "a preview banks nothing"
    assert after_stranger["data_date"] == after_selected["data_date"], "and moves no data date"
    assert after_stranger["settings_revision"] == after_selected["settings_revision"], "and bumps no revision"
    print(f"   audit actions the family wrote (409 and above only): {reader_audit.actions()}")
    print(f"   audit actions on the box-off route: {no_box_audit.actions()}")
    print(f"   module gate calls: {len(administration.modules)}   mutation gate calls: {len(administration.routes)}")

    # 15. the progress events the receipt names, over the API the deployment actually wires.
    #     production_composition.py:902 hands the service progress_api=activity_progress_api, and
    #     the catalogue's own immutability sentence promises "every activity it moved owns a
    #     progress event in activity_progress_events". The blocks above run the harness service,
    #     which has no progress API and therefore banks an empty progress_event_ids; this apply is
    #     mounted over a real P6ActivityProgressAPI on the same SQLite connection so the promise is
    #     either proven or reported here. Imported here rather than at the top so the witness keeps
    #     running from the path bootstrap above without an import-order exception.
    from construction_pm.activity_master_repository import SQLiteActivityMasterRepository
    from construction_pm.activity_progress_history import SQLiteActivityProgressHistoryRepository
    from construction_pm.application.authorization import (
        RoleBasedAuthorizationPolicy,
        default_role_permissions,
    )
    from construction_pm.backend_p0.transactions import SQLiteTransactionManager
    from construction_pm.p6_activity_master_api import P6ActivityMasterAPI
    from construction_pm.p6_activity_progress_api import P6ActivityProgressAPI
    from construction_pm.relationship_master_repository import (
        SQLiteRelationshipMasterRepository,
    )

    policy = RoleBasedAuthorizationPolicy(default_role_permissions())
    history = SQLiteActivityProgressHistoryRepository(stores.connection)
    if hasattr(history, "initialize"):
        history.initialize()
    activity_repo = SQLiteActivityMasterRepository(stores.connection)
    progress_api = P6ActivityProgressAPI(
        activity_api=P6ActivityMasterAPI(activity_repo, policy),
        history_repository=history,
        authorization_policy=policy,
        relationship_repository=SQLiteRelationshipMasterRepository(stores.connection),
        activity_repository=activity_repo,
        transaction_manager=SQLiteTransactionManager(stores.connection),
    )
    wired_service = dataclasses.replace(
        stores.service,
        progress_api=progress_api,
        clock=lambda: datetime(2026, 2, 1, 10, 0, tzinfo=timezone.utc),
    )
    wired_app, wired_audit, _, _ = build_app(stores, service=wired_service)
    wired_body = {
        "new_data_date": "2026-03-31",
        "scope_mode": "all_highlighted",
        "recalculate_mode": "by_duration_type",
        "expected_settings_revision": after_selected["settings_revision"],
    }
    wired_plan = request(wired_app, "POST", f"{PATH}/plan", body=wired_body)
    wired_run = request(wired_app, "POST", f"{PATH}/run", body=wired_body)
    show("15. POST /run over the service the deployment wires (progress API)", brief(wired_run))
    events = list(wired_run.get("progress_event_ids", []))
    moved_ids = list(wired_run.get("updated_activity_ids", []))
    print(f"   plan counts: {wired_plan.get('counts')}")
    print(f"   applied: {wired_run.get('applied')}")
    print(f"   activities written: {moved_ids}   progress_event_ids: {events}")
    for activity_id in moved_ids:
        rows = list(history.list(SCOPE, activity_id))
        first = dataclasses.asdict(rows[-1]) if rows and hasattr(rows[-1], "__dataclass_fields__") else rows[-1:]
        print(f"   activity_progress_events[{activity_id}]: {len(rows)} last={str(first)[:220]}")
    register_row = stores.runs.get(SCOPE, wired_run.get("run_id", "")) or {}
    print(f"   register row for this run carries the same ids: "
          f"{list(register_row.get('progress_event_ids', [])) == events}")
    after_wired = stored_state(stores)
    print(f"   register rows: {after_selected['register_rows']} -> {after_wired['register_rows']}"
          f"   data date {after_wired['data_date']}")
    print(f"   audit actions on the wired apply: {wired_audit.actions()}")
    assert wired_run.get("status") == 200, f"the wired apply was refused: {wired_run.get('code')}"
    assert moved_ids, "the wired apply moved rows"
    assert events and len(events) == len(moved_ids), (
        "the deployment path records one progress event per activity it moved"
    )
    assert all(list(history.list(SCOPE, activity_id)) for activity_id in moved_ids), (
        "an activity the receipt says it moved owns no event in activity_progress_events"
    )
    assert list(register_row.get("progress_event_ids", [])) == events, (
        "the banked register row names different events than the Apply answered"
    )

    print("\n" + "=" * 78)
    final = stored_state(stores)
    print(f"final store state: data date {final['data_date']} revision {final['settings_revision']}"
          f" register rows {final['register_rows']}")
    print(f"audit records written by the family: {len(audit.events)} actions {audit.actions()}")
    print("=" * 78)
    if DUMP_PATH is not None:
        DUMP_PATH.write_text(json.dumps(BLOCKS, indent=2, sort_keys=True, default=str), encoding="utf-8")
        print(f"bodies dumped for the web client witness: {DUMP_PATH} ({DUMP_PATH.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
