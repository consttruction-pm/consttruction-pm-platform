"""PRO-002 Apply Actuals: the routes over a real socket, not an in-process WSGI call.

Run from the repository root, against a preview server started in this worktree:

    py -3 -m construction_pm.preview.server --database .preview/apply-actuals.db --port 4179 &
    py -3 docs/workspace/evidence/line3-audit-followup-2026-12-07/apply-actuals-socket-witness.py

`apply-actuals-live-witness.py` proves the family's semantics through the composed application
in-process, over the real SQLite repositories. This script answers a different question: are the six
routes actually mounted in the server the browser talks to, does the session cookie gate them, and do
their refusals keep their contract codes once they cross HTTP? It writes nothing to the repository and
only ever talks to 127.0.0.1; its writes go to the preview's own SQLite file, which `.gitignore` excludes.

Steps 1–13 are the gate and the refusal surface. Steps 14–23 are the write, end to end: the preview's
demo project has no financial period after its data date, so the witness creates one through the app's
own `POST /p6/financial-periods` route, then plans, runs, re-reads the row, lists the register, opens the
receipt, and compares the plan's promised values against the activity rows the browser fetches.

Where the preview fixture cannot satisfy a request, the refusal *is* the result: the script records the
status and the code the router answered instead of asserting the happy path the in-process witness already
proved. That is how the third defect in this family surfaced — the plan endpoint accepted
`expected_settings_revision` and ignored it, which step 7 shows answered 200 before the guard landed.

SCOPE: Engineering module only; read-only apart from the preview's own demo login and demo period.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from http.cookies import SimpleCookie
from pathlib import Path

BASE = os.environ.get("AA_PREVIEW_BASE", "http://127.0.0.1:4179")
REPO = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO / "src"))

# The preview's own demo project (construction_pm/preview/fixtures.py builds it with
# project_id="preview-rps-01"); the name is written out rather than imported so this file cannot
# change what it measures.
DEMO_PROJECT_ID = "preview-rps-01"
P6 = f"/api/projects/{DEMO_PROJECT_ID}/p6"
AA = f"{P6}/apply-actuals"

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
    lines.append(f"{step:<44} {detail}")
    print(f"{step:<44} {detail}")


def code_of(payload: object) -> str:
    return str(payload.get("code")) if isinstance(payload, dict) else "-"


# The register read model answers these per activity, and they are the fields the plan promises,
# so a claim about "the browser reads the row differently" is made against them. `duration_value`
# is deliberately not one of them: Apply Actuals moves dates, remaining duration and status, not
# the planned duration the activity was given.
PROGRESS_FIELDS = (
    "remaining_duration",
    "remaining_start",
    "actual_start",
    "actual_finish",
    "status",
    "status_code",
    "record_revision",
)

# The same six fields, minus the store's own revision counter: the plan promises values, not the
# number the repository happens to stamp, so that is what the promise check compares.
PLAN_FIELDS = PROGRESS_FIELDS[:-1]


def progress(payload: dict) -> dict[str, dict[str, str]]:
    """The register read model's per-activity progress fields, normalised for comparison.

    JSON says ``null`` where the store says ``None``, so both sides become ``""``; a real
    difference still shows up and an absent date does not.
    """

    out: dict[str, dict[str, str]] = {}
    for item in payload.get("activities") or []:
        activity = item.get("activity") or item
        if isinstance(activity, dict) and "activity_id" in activity:
            out[str(activity["activity_id"])] = {
                field: "" if activity.get(field) is None else str(activity.get(field))
                for field in PROGRESS_FIELDS
            }
    return out


def pick(row: dict[str, str], fields: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(row.get(field, "") for field in fields)


def main() -> int:
    print("=" * 78)
    print("PRO-002 Apply Actuals - the routes over a socket (preview server, 127.0.0.1)")
    print(f"generated: {__import__('datetime').datetime.now().strftime('%Y-%m-%d %H:%M')}   base: {BASE}")
    print(f"branch head: {os.popen('git -C ' + chr(34) + str(REPO) + chr(34) + ' rev-parse --short HEAD').read().strip()}")
    print(f"namespace: {AA}   project: {DEMO_PROJECT_ID}")
    print("=" * 78)

    # 1. no session, no answer
    status, payload, _ = call("GET", AA, auth=False)
    record("1 unauthenticated GET row", f"{status} code={code_of(payload)}")
    if status != 401:
        print("!! the router answered something other than the session refusal this witness expects")

    # 2. the preview's own role picker signs the session in
    for role in ("admin", "planner", "viewer"):
        jar.clear()
        status, _, raw = call("POST", "/login", form={"role": role}, auth=False)
        record(f"2 POST /login role={role}", f"{status} cookie={'cp_session' in jar}")
        if status == 303 and "cp_session" in jar:
            signed_in_role = role
            break
    else:
        print("!! no preview role signed in; nothing below this line can be measured")
        return 2

    # 3. the row the dialog opens on
    status, payload, _ = call("GET", AA)
    row = payload or {}
    record("3 GET row", f"{status} kind={row.get('kind')} contract={row.get('contract_version')}")
    record("  data date / planned start", f"{row.get('current_data_date')} / {row.get('planned_start')}")
    record("  settings present / revision", f"{row.get('settings_present')} / {row.get('settings_revision')}")
    record("  period candidates offered", f"{row.get('period_count')} periods: {row.get('period_candidates')}")
    record("  help citations the row carries", f"{sorted((row.get('help') or {}).keys())}")

    # 4. the catalogue
    status, payload, _ = call("GET", f"{AA}/catalogue")
    cat = payload or {}
    record("4 GET catalogue", f"{status} kinds={cat.get('recalculate_modes')} dates={cat.get('data_date_modes')}")
    record("  branches / limitations", f"{cat.get('duration_type_branches')} / {len(cat.get('limitations') or [])}")

    # 5. the plan over the wire: whatever the fixture supports, the answer is the contract's
    candidates = list(row.get("period_candidates") or [])
    asked = candidates[0] if candidates else "2099-01-01"
    body = {
        "new_data_date": asked,
        "recalculate_mode": "by_duration_type",
        "data_date_mode": "per_project",
        "expected_settings_revision": row.get("settings_revision"),
    }
    status, payload, _ = call("POST", f"{AA}/plan", body=body)
    plan = payload or {}
    record("5 POST plan", f"{status} kind={plan.get('kind') or plan.get('code')} for {asked}")
    if isinstance(plan, dict) and plan.get("activities") is not None:
        record("  promised rows", f"{len(plan['activities'])} activities, totals={plan.get('totals')}")

    # 6. a body the contract cannot accept stays refused across HTTP
    status, payload, _ = call("POST", f"{AA}/plan", body=dict(body, new_data_date="30/11/2026"))
    record("6 POST plan (date as dd/mm/yyyy)", f"{status} code={code_of(payload)}")

    # 7. a revision the window no longer holds: refused on the preview as well as on the write,
    #    and the same body with the revision the row actually reports still plans. The first
    #    run of this witness answered 200 here — the plan accepted the field and ignored it.
    if isinstance(row.get("settings_revision"), int):
        status, payload, _ = call("POST", f"{AA}/plan", body=dict(body, expected_settings_revision=row["settings_revision"] + 5_000))
        record("7 POST plan (revision far ahead)", f"{status} code={code_of(payload)}")
        status, payload, _ = call("POST", f"{AA}/plan", body=body)
        again = payload or {}
        record("7b POST plan (the revision the row reports)", f"{status} kind={again.get('kind') or code_of(again)}")
        status, payload, _ = call("POST", f"{AA}/plan", body=dict(body, expected_settings_revision="not-a-number"))
        record("7c POST plan (revision as text)", f"{status} code={code_of(payload)}")

    # 8. the run, and the register the browser would read afterwards
    before = call("GET", f"{P6}/activities")[1] or {}
    status, payload, _ = call("POST", f"{AA}/run", body=body)
    receipt = payload or {}
    record("8 POST run", f"{status} kind={receipt.get('kind') or receipt.get('code')}")
    run_id = receipt.get("run_id") if isinstance(receipt, dict) else None
    if run_id:
        record("  receipt", f"run_id={run_id} hash={str(receipt.get('content_sha256'))[:12]} "
                            f"moved {receipt.get('previous_data_date')} -> {receipt.get('new_data_date')}")
    after = call("GET", f"{P6}/activities")[1] or {}
    moved = [k for k, v in progress(after).items() if progress(before).get(k) != v]
    record("  activities the browser reads differently", f"{moved or 'none (the run was refused or nothing moved)'}")

    status, payload, _ = call("GET", f"{AA}/runs?limit=50")
    listing = payload or {}
    record("9 GET runs?limit=50", f"{status} kind={listing.get('kind')} count={listing.get('count')} "
                                 f"code={code_of(listing)}")
    status, payload, _ = call("GET", f"{AA}/runs?limit=5000")
    record("10 GET runs?limit=5000", f"{status} code={code_of(payload)}")
    status, payload, _ = call("GET", f"{AA}/runs/aa-does-not-exist")
    record("11 GET runs/<unknown id>", f"{status} code={code_of(payload)}")
    status, payload, _ = call("POST", f"{AA}/runs")
    record("12 POST runs (wrong method for the tail)", f"{status} code={code_of(payload)}")

    # 13. a reader of the same project: the box and the role, over HTTP
    jar.clear()
    reader_role = "viewer" if signed_in_role != "viewer" else "planner"
    status, _, raw = call("POST", "/login", form={"role": reader_role}, auth=False)
    record(f"13 POST /login role={reader_role}", f"{status} cookie={'cp_session' in jar}")
    status, payload, _ = call("GET", AA)
    record(f"   GET row as {reader_role}", f"{status} kind={(payload or {}).get('kind') or code_of(payload)}")
    status, payload, _ = call("POST", f"{AA}/plan", body=body)
    record(f"   POST plan as {reader_role}", f"{status} code={code_of(payload)}")
    status, payload, _ = call("POST", f"{AA}/run", body=body)
    record(f"   POST run as {reader_role}", f"{status} code={code_of(payload)}")

    # 14+. the happy path over HTTP. The preview's demo project has no financial period after its
    #      data date, so steps 5-8 above can only prove refusals. Here the witness creates the
    #      precondition through the app's own route — POST /p6/financial-periods, the same one the
    #      Admin dialog uses — and then plans, runs, and reads back through the socket: the data
    #      date, the activity register the browser re-fetches, and the banked receipt.
    jar.clear()
    status, _, raw = call("POST", "/login", form={"role": "admin"}, auth=False)
    record("14 POST /login role=admin (write session)", f"{status} cookie={'cp_session' in jar}")

    status, payload, _ = call("GET", f"{P6}/financial-periods")
    periods = (payload or {}).get("periods") or (payload or {}).get("items") or []
    record("15 GET financial-periods", f"{status} stored={len(periods)}")
    new_period = {
        "period_id": "aa-socket-2026-10",
        "name": "Apply Actuals socket witness period",
        "start_date": "2026-10-01",
        "end_date": "2026-10-31",
        "status": "OPEN",
    }
    status, payload, _ = call("POST", f"{P6}/financial-periods", body=new_period)
    record("16 POST financial-periods", f"{status} code={payload.get('code') if isinstance(payload, dict) else '-'} "
                                       f"for {new_period['start_date']}..{new_period['end_date']}")

    status, payload, _ = call("GET", AA)
    row2 = payload or {}
    candidates = list(row2.get("period_candidates") or [])
    record("17 GET row (after the period exists)", f"{status} data date={row2.get('current_data_date')} "
                                                  f"revision={row2.get('settings_revision')} candidates={candidates}")
    if not candidates:
        record("   the preview offers no window even with the period",
               "the refusal stands: the arithmetic needs a period whose end follows the data date")
    else:
        ask = candidates[0]
        body2 = {
            "new_data_date": ask,
            "recalculate_mode": "by_duration_type",
            "data_date_mode": "per_project",
            "expected_settings_revision": row2.get("settings_revision"),
        }
        before_rows = call("GET", f"{P6}/activities")[1] or {}

        status, payload, _ = call("POST", f"{AA}/plan", body=body2)
        plan2 = payload or {}
        totals = plan2.get("totals") or {}
        record("18 POST plan (a real window)", f"{status} kind={plan2.get('kind') or code_of(plan2)} "
                                              f"in_window={totals.get('activities_in_window')} "
                                              f"changed={totals.get('activities_changed')} writes={plan2.get('writes')}")
        status, payload, _ = call("POST", f"{AA}/run", body=body2)
        receipt = payload or {}
        run_id = receipt.get("run_id") if isinstance(receipt, dict) else None
        record("19 POST run", f"{status} kind={receipt.get('kind') or code_of(receipt)} run_id={run_id}")
        if run_id:
            record("   the receipt moves the date", f"{receipt.get('previous_data_date')} -> "
                                                   f"{receipt.get('new_data_date')} hash={str(receipt.get('content_sha256'))[:16]}")
            status, payload, _ = call("GET", AA)
            reread = payload or {}
            record("20 GET row (after the run)", f"{status} data date={reread.get('current_data_date')} "
                                                 f"revision={reread.get('settings_revision')} "
                                                 f"candidates={reread.get('period_candidates')} "
                                                 f"last_run={(reread.get('last_run') or {}).get('run_id')}")
            status, payload, _ = call("GET", f"{AA}/runs?limit=50")
            listing2 = payload or {}
            served_ids = [entry.get("run_id") for entry in (listing2.get("runs") or [])]
            record("21 GET runs?limit=50", f"{status} count={listing2.get('count')} contains the run={run_id in served_ids}")
            status, payload, _ = call("GET", f"{AA}/runs/{run_id}")
            one = payload or {}
            first_served = (listing2.get("runs") or [{}])[0].get("content_sha256")
            record("22 GET runs/<id>", f"{status} hash listed={str(first_served)[:16]} "
                                       f"hash on the receipt={str(one.get('content_sha256'))[:16]} "
                                       f"agree={one.get('content_sha256') == first_served}")
            after_rows = call("GET", f"{P6}/activities")[1] or {}
            moved = [k for k, v in progress(after_rows).items() if progress(before_rows).get(k) != v]
            record("   activities the browser now reads differently", f"{len(moved)} moved: {sorted(moved)[:6]}")
            # The plan the socket served against the rows the socket reads back: the same
            # promise-vs-stored comparison the in-process witness makes, one layer out.
            promised = {
                str(entry.get("activity_id")): (entry.get("after") or {})
                for entry in (plan2.get("activities") or [])
                if isinstance(entry, dict) and entry.get("activity_id")
            }
            agree = drift = 0
            for activity_id, after in list(promised.items())[:8]:
                stored = progress(after_rows).get(activity_id)
                if stored is None:
                    continue
                wanted = {field: "" if after.get(field) is None else str(after.get(field))
                          for field in PLAN_FIELDS}
                if pick(wanted, PLAN_FIELDS) == pick(stored, PLAN_FIELDS):
                    agree += 1
                else:
                    drift += 1
                    record(f"   drift on {activity_id}", f"planned {pick(wanted, PLAN_FIELDS)} "
                                                        f"stored {pick(stored, PLAN_FIELDS)}")
            record("   plan equals the rows over HTTP", f"{agree} agree, {drift} drift "
                                                       f"(the repository's own revision counter is not compared)")
            status, payload, _ = call("POST", f"{AA}/run", body=body2)
            record("23 POST run (same window again)", f"{status} code={code_of(payload)} "
                                                      f"data date still {(call('GET', AA)[1] or {}).get('current_data_date')}")
        else:
            record("   the run was refused", f"{status} code={code_of(receipt)}")

    print("\n" + "=" * 78)
    print(f"recorded lines: {len(lines)}")
    print("=" * 78)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
