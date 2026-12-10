"""PRO-001 Update Progress: the routes over a real socket, not an in-process WSGI call.

Run from the repository root, against a preview server started in this worktree:

    py -3 -m construction_pm.preview.server --database .preview/update-progress-socket.db --port 4185 &
    py -3 docs/workspace/evidence/line3-audit-followup-2026-12-07/update-progress-socket-witness.py

``update-progress-live-witness.py`` proves the family's semantics through the composed application
in-process, over the real SQLite repositories, and ``update-progress-web-parse.mts`` proves that the
shipped browser client reads those same bodies without drift. This script answers the question neither
of them can: are the six routes actually mounted in the server a browser talks to, does the session
cookie gate them, do refusals keep their contract codes once they cross HTTP, and does the receipt the
register banked agree with what the *activity* and *progress-history* routes answer a minute later?

It writes nothing to the repository and only ever talks to 127.0.0.1; its writes go to the preview's own
SQLite file, which ``.gitignore`` excludes.

Where the preview fixture cannot satisfy a request, the refusal *is* the result: the script records the
status and the code the router answered instead of asserting the happy path the in-process witness
already proved. The plan/run pair is asked both ways — with a compare-and-set revision and without one —
because those are the two envelopes the dialog actually posts (``update-progress-api.ts`` omits the field
when the project has no settings record). It is also asked with a data date that is not forward and with
the *selected* scope under the *always* recalculate switch, so both of Help's scope radios and both halves
of its recalculate checkbox appear on the wire and not only in the in-process witness.

SCOPE: Engineering module only; read-only apart from the preview's own demo login and the demo project's
own data date, which the witness moves forward exactly once and never back.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from http.cookies import SimpleCookie
from pathlib import Path

BASE = os.environ.get("UP_PREVIEW_BASE", "http://127.0.0.1:4185")
REPO = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO / "src"))

# The preview's own demo project (construction_pm/preview/fixtures.py builds it with
# project_id="preview-rps-01"); the name is written out rather than imported so this file cannot
# change what it measures.
DEMO_PROJECT_ID = "preview-rps-01"
P6 = f"/api/projects/{DEMO_PROJECT_ID}/p6"
UP = f"{P6}/update-progress"

jar: dict[str, str] = {}
lines: list[str] = []


class _StopRedirects(urllib.request.HTTPRedirectHandler):
    """The preview signs in with a 303 that carries the session cookie; following it silently
    would return the landing page and discard exactly the header this witness has to observe."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        return None


_OPENER = urllib.request.build_opener(_StopRedirects())


def call(method: str, path: str, *, body: object = None, form: dict[str, str] | None = None,
         auth: bool = True):
    data = None
    headers = {"Accept": "application/json"}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    elif form is not None:
        data = urllib.parse.urlencode(form).encode("utf-8")
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    if auth and jar:
        headers["Cookie"] = "; ".join(f"{k}={v}" for k, v in jar.items())
    request = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    try:
        with _OPENER.open(request) as response:
            raw, status, headers_out = response.read(), response.status, response.headers
    except urllib.error.HTTPError as exc:
        raw, status, headers_out = exc.read(), exc.code, exc.headers
    except OSError as exc:  # a refused socket is a result, not a crash
        return None, {"error": f"{type(exc).__name__}: {exc}"}, b""
    set_cookie = headers_out.get("Set-Cookie")
    if set_cookie:
        for key, morsel in SimpleCookie(set_cookie).items():
            if morsel.value:
                jar[key] = morsel.value
            else:
                jar.pop(key, None)
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        payload = None
    return status, payload, raw


def record(step: str, detail: str) -> None:
    lines.append(f"{step:<46} {detail}")
    print(f"{step:<46} {detail}")


def code_of(payload: object) -> str:
    return str(payload.get("code")) if isinstance(payload, dict) else "-"


def first_date(value: object, fallback: str) -> str:
    """A date strictly after the one the preview's demo project carries.

    Update Progress refuses a New Data Date that does not move forward (Help Ch.14, step 2), so the
    witness never asks for the date it was handed. Calendar arithmetic, not day + 1: a data date on
    the 31st has to roll into the next month.
    """

    if isinstance(value, str) and len(value) == 10:
        try:
            return (date.fromisoformat(value) + timedelta(days=1)).isoformat()
        except ValueError:
            pass
    return fallback


# The fields Update Progress promises to write (Help v26 Ch.14, printed "Page 181 of 187"), read
# back through the activity route the browser fetches. These are exactly the keys the plan's own
# ``after`` snapshot carries — the plan documents no status change, so ``status``/``status_code`` are
# recorded separately below rather than asserted here. ``record_revision`` is carried for the "the
# store stamped a new revision" check and excluded from the promise comparison.
PROGRESS_FIELDS = (
    "actual_start",
    "actual_finish",
    "remaining_duration",
    "percent_complete",
    "expected_finish",
    "planned_finish",
    "original_duration",
    "status",
    "status_code",
    "record_revision",
)
PLAN_FIELDS = PROGRESS_FIELDS[:7]


def activities(payload: dict) -> dict[str, dict[str, str]]:
    """The stored activity rows, normalised: JSON says null where the plan says None, and a
    percent-complete the server sent as a number has to compare against the plan's text."""

    out: dict[str, dict[str, str]] = {}
    for item in payload.get("activities") or payload.get("rows") or []:
        row = item.get("activity") if isinstance(item, dict) and "activity" in item else item
        if isinstance(row, dict) and row.get("activity_id"):
            out[str(row["activity_id"])] = {
                field: "" if row.get(field) is None else str(row.get(field))
                for field in PROGRESS_FIELDS
            }
    return out


def pick(row: dict[str, str], fields: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(row.get(field, "") for field in fields)


def main() -> int:
    print("=" * 78)
    print("PRO-001 Update Progress - the routes over a socket (preview server, 127.0.0.1)")
    print(f"generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}   base: {BASE}")
    print(f"branch head: {os.popen('git -C ' + chr(34) + str(REPO) + chr(34) + ' rev-parse --short HEAD').read().strip()}")
    print(f"namespace: {UP}   project: {DEMO_PROJECT_ID}")
    print("=" * 78)

    # 1. no session, no answer
    status, payload, _ = call("GET", UP, auth=False)
    record("1 unauthenticated GET row", f"{status} code={code_of(payload)}")

    # 2. the preview's own role picker signs the session in
    signed_in_role = None
    for role in ("admin", "planner", "viewer"):
        jar.clear()
        status, _, raw = call("POST", "/login", form={"role": role}, auth=False)
        record(f"2 POST /login role={role}", f"{status} cookie={'cp_session' in jar}")
        if status == 303 and "cp_session" in jar:
            signed_in_role = role
            break
    if signed_in_role is None:
        print("!! no preview role signed in; nothing below this line can be measured")
        return 2

    # 3. the row the dialog opens on
    status, payload, _ = call("GET", UP)
    row = payload or {}
    record("3 GET row", f"{status} kind={row.get('kind')} contract={row.get('contract_version')}")
    record("  current / planned dates", f"{row.get('current_data_date')} / {row.get('planned_start')}")
    record("  settings present / revision", f"{row.get('settings_present')} / {row.get('settings_revision')}")
    record("  activity count / last run", f"{row.get('activity_count')} / {(row.get('last_run') or {}).get('run_id')}")
    record("  scope / recalculate modes", f"{[m.get('value') for m in (row.get('scope_modes') or [])]} "
                                          f"/ {[m.get('value') for m in (row.get('recalculate_modes') or [])]}")
    record("  help citations the row carries", f"{sorted((row.get('help') or {}).keys())}")

    # 4. the catalogue
    status, payload, _ = call("GET", f"{UP}/catalogue")
    cat = payload or {}
    record("4 GET catalogue", f"{status} kind={cat.get('kind')} scope={cat.get('scope_modes')} "
                              f"recalc={cat.get('recalculate_modes')}")
    record("  catalogue help keys", f"{sorted((cat.get('help') or {}).keys())}")

    # 5. counts: the bare answer, and the two refusals around it. A date the window is still typing
    #    is NOT an HTTP error — counts answers 200 with the code in its body and the facts it could
    #    still count, because the dialog refreshes these numbers as the New Data Date is edited
    #    (pinned by tests/test_update_progress_routes.py and the client's own parse of the shape).
    asked = first_date(row.get("current_data_date"), "2099-01-01")
    status, payload, _ = call("GET", f"{UP}/counts")
    record("5 GET counts (no new_data_date)", f"{status} code={code_of(payload)}")
    status, payload, _ = call("GET", f"{UP}/counts?new_data_date=30%2F11%2F2026")
    record("5b GET counts (date as dd/mm/yyyy)", f"{status} error={(payload or {}).get('error')} "
                                                 f"facts={(payload or {}).get('facts')} (advisory, not a 400)")
    status, payload, _ = call("GET", f"{UP}/counts?new_data_date={asked}")
    record(f"5c GET counts?new_data_date={asked}", f"{status} body={json.dumps(payload, sort_keys=True)[:120]}")

    # 6. a body the contract cannot accept stays refused across HTTP. The plan is strict where the
    #    counts line is advisory: the same dd/mm/yyyy date that counts tolerates is a 400 here,
    #    because a preview is the document the Apply is later compared against.
    bad = {"new_data_date": "30/11/2026", "scope_mode": "all_highlighted", "recalculate_mode": "by_duration_type"}
    status, payload, _ = call("POST", f"{UP}/plan", body=bad)
    record("6 POST plan (date as dd/mm/yyyy)", f"{status} code={code_of(payload)}")
    status, payload, _ = call("POST", f"{UP}/plan",
                              body={"new_data_date": asked, "recalculate_mode": "always_recalculate"})
    record("6b POST plan (mode named after the checkbox)", f"{status} code={code_of(payload)}")
    status, payload, _ = call("POST", f"{UP}/plan",
                              body={"new_data_date": asked, "selected_activity_ids": "A100"})
    record("6c POST plan (selected ids as text)", f"{status} code={code_of(payload)}")

    # 7. the compare-and-set revision, both ways round
    body = {"new_data_date": asked, "scope_mode": "all_highlighted",
            "recalculate_mode": "by_duration_type", "expected_settings_revision": row.get("settings_revision")}
    status, payload, _ = call("POST", f"{UP}/plan",
                              body=dict(body, expected_settings_revision=(row.get("settings_revision") or 0) + 5_000))
    record("7 POST plan (revision far ahead)", f"{status} code={code_of(payload)}")
    status, payload, _ = call("POST", f"{UP}/plan", body=dict(body, expected_settings_revision="not-a-number"))
    record("7b POST plan (revision as text)", f"{status} code={code_of(payload)}")
    status, payload, _ = call("POST", f"{UP}/plan", body=body)
    planned = payload or {}
    record("7c POST plan (the revision the row reports)",
           f"{status} kind={planned.get('kind') or code_of(planned)} writes={planned.get('writes')} "
           f"hash={str(planned.get('content_sha256'))[:16]}")

    # 8. the same preview with no revision named at all: the arithmetic still answers, and still
    #    writes nothing. This is the envelope the client posts when settings_present is false.
    open_body = {"new_data_date": asked, "scope_mode": "all_highlighted", "recalculate_mode": "by_duration_type"}
    status, payload, _ = call("POST", f"{UP}/plan", body=open_body)
    open_plan = payload or {}
    record("8 POST plan (no revision named)", f"{status} kind={open_plan.get('kind') or code_of(open_plan)} "
                                              f"writes={open_plan.get('writes')} counts={open_plan.get('counts')}")

    # 8b. Help's precondition that the window moves the data date *forward*: a date at or before the
    #     current one is refused on both writes. These two calls run before step 9, so the register
    #     count that step reports is the proof that a refusal wrote no row.
    flat = {"new_data_date": row.get("current_data_date"), "scope_mode": "all_highlighted",
            "recalculate_mode": "by_duration_type",
            "expected_settings_revision": row.get("settings_revision")}
    status, payload, _ = call("POST", f"{UP}/plan", body=flat)
    record("8b POST plan (new date = current date)", f"{status} code={code_of(payload)} "
                                                    f"detail={json.dumps((payload or {}).get('details') or {}, sort_keys=True)[:110]}")
    status, payload, _ = call("POST", f"{UP}/run", body=flat)
    record("8c POST run (new date = current date)", f"{status} code={code_of(payload)} data date="
                                                    f"{(call('GET', UP)[1] or {}).get('current_data_date')}")

    # 8d. the other half of Help's two scopes and the other half of its recalculate switch, on the
    #     wire: the operator-selected ids, treated always as Fixed Units / Fixed Units/Time.
    seed = activities(call("GET", f"{P6}/activities")[1] or {})
    picked = sorted(seed)[:2]
    sel = {"new_data_date": asked, "scope_mode": "selected", "recalculate_mode": "always",
           "selected_activity_ids": picked, "expected_settings_revision": row.get("settings_revision")}
    status, payload, _ = call("POST", f"{UP}/plan", body=sel)
    sel_plan = payload or {}
    record("8d POST plan (scope=selected, recalculate=always)",
           f"{status} kind={sel_plan.get('kind') or code_of(sel_plan)} ids={picked} "
           f"counts={sel_plan.get('counts')} writes={sel_plan.get('writes')}")
    record("   the selected scope answers for its ids only",
           f"rows={[r.get('activity_id') for r in (sel_plan.get('rows') or [])][:6]} "
           f"outside the selection={sorted({str(r.get('activity_id')) for r in (sel_plan.get('rows') or []) if isinstance(r, dict)} - set(picked))}")

    # 9. the register's read surface before anything was applied
    status, payload, _ = call("GET", f"{UP}/runs?limit=50")
    listing = payload or {}
    record("9 GET runs?limit=50", f"{status} kind={listing.get('kind')} count={listing.get('count')} "
                                  f"code={code_of(listing)}")
    status, payload, _ = call("GET", f"{UP}/runs?limit=5000")
    record("10 GET runs?limit=5000", f"{status} code={code_of(payload)} "
                                     f"rows={len((payload or {}).get('runs') or [])}")
    status, payload, _ = call("GET", f"{UP}/runs/up-does-not-exist")
    record("11 GET runs/<unknown id>", f"{status} code={code_of(payload)}")
    status, payload, _ = call("POST", f"{UP}/runs")
    record("12 POST runs (wrong method for the tail)", f"{status} code={code_of(payload)}")
    status, payload, _ = call("PATCH", UP, body={})
    record("12b PATCH row (the family has no patch verb)", f"{status} code={code_of(payload)}")

    # 13. the write, end to end, and the read-backs the browser would do afterwards
    before = activities(call("GET", f"{P6}/activities")[1] or {})
    status, payload, _ = call("POST", f"{UP}/run", body=body)
    receipt = payload or {}
    run_id = receipt.get("run_id") if isinstance(receipt, dict) else None
    record("13 POST run", f"{status} kind={receipt.get('kind') or code_of(receipt)} run_id={run_id}")
    if not run_id:
        record("   the run was refused", f"{status} code={code_of(receipt)} detail={json.dumps(receipt)[:160]}")
        print("\n" + "=" * 78)
        print(f"recorded lines: {len(lines)}")
        print("the write never landed on the preview; the refusal above is the result")
        print("=" * 78)
        return 0
    record("   the receipt names its writes", f"hash={str(receipt.get('content_sha256'))[:16]} "
                                              f"updated={receipt.get('updated_activity_ids')} "
                                              f"events={receipt.get('progress_event_ids')}")
    record("   the receipt moves the date", f"{receipt.get('previous_data_date')} -> "
                                           f"{receipt.get('new_data_date')} applied={receipt.get('applied')}")

    status, payload, _ = call("GET", UP)
    reread = payload or {}
    record("14 GET row (after the run)", f"{status} data date={reread.get('current_data_date')} "
                                         f"revision={reread.get('settings_revision')} "
                                         f"last_run={(reread.get('last_run') or {}).get('run_id')}")
    status, payload, _ = call("GET", f"{UP}/runs?limit=50")
    listing2 = payload or {}
    served_ids = [entry.get("run_id") for entry in (listing2.get("runs") or [])]
    record("15 GET runs?limit=50", f"{status} count={listing2.get('count')} contains the run={run_id in served_ids}")
    listed = (listing2.get("runs") or [{}])[0]
    status, payload, _ = call("GET", f"{UP}/runs/{run_id}")
    one = payload or {}
    record("16 GET runs/<id>", f"{status} kind={one.get('kind')} verified={one.get('verified')} "
                               f"hash listed={str(listed.get('content_sha256'))[:16]} "
                               f"hash receipt={str(one.get('content_sha256'))[:16]} "
                               f"agree={one.get('content_sha256') == listed.get('content_sha256')}")
    record("   the listing keeps the plan out", f"plan_payload in listing={list(listed.keys())}")

    # 17. promise against stored: the plan the socket served versus the rows the socket reads back.
    after = activities(call("GET", f"{P6}/activities")[1] or {})
    moved = [k for k, v in after.items() if before.get(k) != v]
    record("17 GET p6/activities (after the run)", f"{len(moved)} activities read differently: {sorted(moved)[:6]}")
    # A refused row carries ``after: {}`` and promises nothing, so it is excluded rather than
    # counted as drift; the counts line says how many rows were promised in the first place.
    promised = {
        str(entry.get("activity_id")): (entry.get("after") or {})
        for entry in (planned.get("rows") or [])
        if isinstance(entry, dict) and entry.get("activity_id")
        and entry.get("in_scope") and (entry.get("after") or {})
    }
    record("   rows the plan promised", f"{len(promised)} of {len(planned.get('rows') or [])} rows "
                                       f"(counts={planned.get('counts')})")
    agree = drift = 0
    for activity_id, want in list(promised.items())[:8]:
        stored = after.get(activity_id)
        if stored is None:
            continue
        wanted = {field: "" if want.get(field) is None else str(want.get(field)) for field in PLAN_FIELDS}
        if pick(wanted, PLAN_FIELDS) == pick(stored, PLAN_FIELDS):
            agree += 1
        else:
            drift += 1
            record(f"   drift on {activity_id}", f"planned {pick(wanted, PLAN_FIELDS)} stored {pick(stored, PLAN_FIELDS)}")
    record("   plan equals the rows over HTTP", f"{agree} agree, {drift} drift on "
                                                f"{', '.join(PLAN_FIELDS)}")
    for activity_id in sorted(moved)[:4]:
        record(f"   stored after {activity_id}", f"status={after[activity_id].get('status')}/"
                                                 f"{after[activity_id].get('status_code')} "
                                                 f"revision={after[activity_id].get('record_revision')} "
                                                 f"(was {before.get(activity_id, {}).get('record_revision')})")

    # 18. the progress events the receipt claims, read through the route that shows them
    for event_id in list(receipt.get("progress_event_ids") or [])[:3]:
        activity_id = str(event_id).split("@", 1)[0]
        status, payload, _ = call("GET", f"{P6}/activities/{activity_id}/progress-history")
        history = payload or {}
        events = history.get("events") or history.get("progress_events") or []
        ids = [str(event.get("event_id")) for event in events if isinstance(event, dict)]
        record(f"18 GET progress-history {activity_id}", f"{status} events={len(events)} "
                                                        f"names the receipt event={event_id in ids}")

    # 19. replay: the same window again is refused, and the data date does not move twice
    status, payload, _ = call("POST", f"{UP}/run", body=body)
    record("19 POST run (same window again)", f"{status} code={code_of(payload)} data date still "
                                              f"{(call('GET', UP)[1] or {}).get('current_data_date')}")

    # 20. a reader of the same project: the box and the role, over HTTP
    jar.clear()
    reader_role = "viewer" if signed_in_role != "viewer" else "planner"
    status, _, raw = call("POST", "/login", form={"role": reader_role}, auth=False)
    record(f"20 POST /login role={reader_role}", f"{status} cookie={'cp_session' in jar}")
    status, payload, _ = call("GET", UP)
    record(f"   GET row as {reader_role}", f"{status} kind={(payload or {}).get('kind') or code_of(payload)}")
    status, payload, _ = call("GET", f"{UP}/runs?limit=50")
    record(f"   GET runs as {reader_role}", f"{status} kind={(payload or {}).get('kind') or code_of(payload)}")
    status, payload, _ = call("POST", f"{UP}/plan", body=open_body)
    record(f"   POST plan as {reader_role}", f"{status} code={code_of(payload)}")
    status, payload, _ = call("POST", f"{UP}/run", body=body)
    record(f"   POST run as {reader_role}", f"{status} code={code_of(payload)}")
    after_reader = (call("GET", UP)[1] or {}).get("current_data_date")
    record("   the reader moved nothing", f"data date after the reader's attempts={after_reader} "
                                         f"(the writer left it at {reread.get('current_data_date')})")

    print("\n" + "=" * 78)
    print(f"recorded lines: {len(lines)}")
    print("=" * 78)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
