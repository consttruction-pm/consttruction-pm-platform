"""RES-007 served-side witness.

Drives the real preview runtime over loopback HTTP -- the same routes the Web client's
Spreadsheet tab calls -- and records the served bytes for each clause of the row:

  Ch. 5 PDF p. 248 ("The values you enter in the Budgeted or Planned Units and Remaining
  (Early) Units fields are converted to the Unit/Time specified in the User Preferences,
  Time Units tab", and the interval that makes a finer bucket non-editable)
        -> POST /plan converts off the assignment's own Unit/Time, and a bucket finer than
           the interval answers 409 BUCKET_INTERVAL_NOT_EDITABLE with nothing stored,
  Ch. 5 PDF p. 245 ("the module automatically enters a value of Manual in the assignment's
  associated Curve column")
        -> the typed bucket's answer carries curve=Manual and origin=MANUAL,
  Ch. 5 PDF p. 247 (the Planned/Remaining link option for not started activities)
        -> a mirrored write stores remaining_units, and the reload reports both series,
  Ch. 5 PDF p. 247 (the even spread of an entered total)
        -> POST /spread writes each bucket and adds up to the entered total,
  the 'Edit Future Periods' box, PDF p. 492 ("enter, modify, and delete future period
  assignment values in the Planned Units and Remaining (Early) Units fields")
        -> PUT re-types the cell, DELETE removes it and answers deleted=true, and the same
           DELETE refuses to erase a bucket the reference-file POST wrote (origin IMPORTED),
  Ch. 8 of the Administration Guide (PDF pp. 61-73) via privilege_gates.GATE_RULES
        -> a viewer session cannot write a bucket at all: the served route answers 403 and
           nothing is stored, while the read route keeps answering 200. The preview runtime
           carries no user directory whose ids match its demo session ids, so the served
           refusal carries the coarse role code RESOURCE_WRITE_NOT_AUTHORIZED rather than
           the matrix label PRIVILEGE_DENIED; that matrix refusal is proven one layer down,
           at the route handler, in tests/test_p6_future_bucket_planning.py. The witness
           records which code it actually saw.

Usage:
    py -3 res-007-served-witness.py <port> <out.json>

Only ever talks to 127.0.0.1 and signs in through the preview's own demo role picker, so
no owner credential is involved.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from http.cookies import SimpleCookie
from pathlib import Path

BASE = "http://127.0.0.1"


class _StopRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, newurl=None, *args, **kwargs):  # type: ignore[no-untyped-def]
        return None


OPENER = urllib.request.build_opener(_StopRedirects())


def call(port: int, method: str, path: str, *, jar: dict[str, str], body=None, form=None,
         headers_extra=None):
    """One loopback request on its own cookie jar, so two sessions stay separate."""

    data = None
    headers = {"Accept": "application/json"}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    elif form is not None:
        data = urllib.parse.urlencode(form).encode("utf-8")
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    if headers_extra:
        headers.update(headers_extra)
    if jar:
        headers["Cookie"] = "; ".join(f"{k}={v}" for k, v in jar.items())
    request = urllib.request.Request(f"{BASE}:{port}{path}", data=data, headers=headers, method=method)
    try:
        with OPENER.open(request) as response:
            raw, status, out_headers = response.read(), response.status, response.headers
    except urllib.error.HTTPError as exc:
        raw, status, out_headers = exc.read(), exc.code, exc.headers
    set_cookie = out_headers.get("Set-Cookie")
    if set_cookie:
        for key, morsel in SimpleCookie(set_cookie).items():
            if morsel.value:
                jar[key] = morsel.value
            else:
                jar.pop(key, None)
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        parsed = None
    return status, parsed, raw


def _tested_code_sha() -> str | None:
    """Name the checkout the served bytes came from, so the record cannot be read as a run
    against some later tree. Env first, then the repository this file sits in."""

    from_env = os.environ.get("CUBI_TESTED_CODE_SHA")
    if from_env:
        return from_env
    repo = Path(__file__).resolve().parents[4]
    try:
        return subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True, check=True
        ).stdout.strip() or None
    except Exception:
        return None


def main() -> int:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 4193
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("res-007-served.json")
    steps: list[dict[str, object]] = []
    failures: list[str] = []
    admin: dict[str, str] = {}
    reader: dict[str, str] = {}

    def step(name: str, expect, detail: dict[str, object]) -> bool:
        ok = bool(expect)
        steps.append({"step": name, "pass": ok, **detail})
        print(("PASS " if ok else "FAIL ") + name + " :: " + json.dumps(detail, ensure_ascii=False)[:400])
        if not ok:
            failures.append(name)
        return ok

    status, _, _ = call(port, "POST", "/login", form={"role": "admin"}, jar=admin)
    if not step("login-as-admin", status == 303 and "cp_session" in admin, {"status": status}):
        return 1

    projects = [item["project_id"] for item in ((call(port, "GET", "/api/projects", jar=admin)[1] or {}).get("projects") or [])]
    project_id = "preview-rps-01" if "preview-rps-01" in projects else (projects[0] if projects else None)
    if not step("project-under-test", project_id is not None, {"project_id": project_id, "visible": len(projects)}):
        return 1
    quote = urllib.parse.quote
    p6 = f"/api/projects/{quote(str(project_id))}/p6"
    periods_root = f"{p6}/resource-assignment-periods"

    # The witness writes a bucket onto an assignment it created through the same route family,
    # because Help's rule is about the assignment's own Unit/Time preference and the preview
    # project seeds activities and resources but no assignment.
    def first_id(payload, list_key, nested_key, field):
        for item in ((payload or {}).get(list_key) or (payload or {}).get("items") or []):
            record = item.get(nested_key) if isinstance(item, dict) else None
            record = record if isinstance(record, dict) else item
            value = record.get(field) if isinstance(record, dict) else None
            if value:
                return str(value)
        return None

    activities = call(port, "GET", f"{p6}/activities", jar=admin)[1]
    resources = call(port, "GET", f"{p6}/resources", jar=admin)[1]
    activity_id = first_id(activities, "activities", "activity", "activity_id")
    resource_id = first_id(resources, "resources", "resource", "resource_id")
    if not step("project-has-activity-and-resource", bool(activity_id and resource_id),
                {"activity_id": activity_id, "resource_id": resource_id}):
        return 1

    fixture_stamp = datetime.now(timezone.utc).strftime("%H%M%S")
    assignment_id = f"RES-007-{fixture_stamp}"
    status, created_assignment, _ = call(
        port, "POST", f"{p6}/resource-assignments", jar=admin,
        body={
            "contract_version": "p6-resource-write-api.v1",
            "assignment_id": assignment_id,
            "activity_id": activity_id,
            "resource_id": resource_id,
            "units": "8",
            # Help p. 248's conversion is off the assignment's own Unit/Time, so the fixture
            # states it: one unit per day, and a day carries 8 hours.
            "units_per_time": "1",
            "units_per_time_period": "day",
            "hours_per_units_time_period": "8",
        },
    )
    status, listing, _ = call(port, "GET", f"{p6}/resource-assignments", jar=admin)
    assignment = next(
        (
            item.get("assignment") or item
            for item in ((listing or {}).get("assignments") or [])
            if str((item.get("assignment") or item).get("assignment_id")) == assignment_id
        ),
        None,
    )
    if not step("assignment-created-through-the-route", assignment is not None,
                {"create": status, "code": (created_assignment or {}).get("code"),
                 "assignment_id": assignment_id}):
        return 1
    unit_time = assignment.get("units_per_time_period") or assignment.get("unit_time")
    assignment = {"assignment_id": assignment_id, "activity_id": activity_id, "resource_id": resource_id}

    def stored_cells():
        return [
            (item.get("period") or item)
            for item in ((call(port, "GET", periods_root, jar=admin)[1] or {}).get("periods") or [])
            if str((item.get("period") or item).get("assignment_id")) == assignment_id
        ]

    before = stored_cells()
    # A date far past every seeded bucket, so this unit's row cannot collide with seeded data.
    day = "2031-03-05"
    step("chosen-day-was-empty", all(str(item.get("period_start")) != day for item in before),
         {"assignment_id": assignment_id, "stored_before": len(before), "unit_time": unit_time})

    # 1. Enter: the typed cell is converted server-side and stamped Manual (PDF pp. 245, 248).
    status, entered, raw = call(
        port, "POST", f"{periods_root}/plan", jar=admin,
        body={"assignment_id": assignment_id, "period_start": day, "planned_units": "1d",
              "timescale": "day", "interval": "day"},
    )
    period = (entered or {}).get("period") or {}
    step(
        "plan-answers-200-and-converts-the-cell",
        status == 200 and period.get("units") not in (None, "") and period.get("origin") == "MANUAL",
        {"status": status, "typed": "1d", "stored_units": period.get("units"),
         "origin": period.get("origin"), "curve": period.get("curve"),
         "unit_time": period.get("unit_time"), "error": (entered or {}).get("code")},
    )

    # 2. The link option mirrors Planned into Remaining (Early) Units for not started work
    #    (PDF p. 247); the reload reporting both series is the row's own clause, not a Help
    #    sentence.
    mirror = "2031-03-06"
    status, linked, _ = call(
        port, "POST", f"{periods_root}/plan", jar=admin,
        body={"assignment_id": assignment_id, "period_start": mirror, "planned_units": "2d",
              "timescale": "day", "interval": "day",
              "link_planned_and_at_completion": True, "not_started": True},
    )
    lp = (linked or {}).get("period") or {}
    reread = {str(item.get("period_start")): item for item in stored_cells()}
    step(
        "link-option-mirrors-into-remaining-and-survives-reload",
        status == 200 and lp.get("remaining_units") not in (None, "")
        and str(reread.get(mirror, {}).get("remaining_units")) == str(lp.get("remaining_units"))
        and reread.get(mirror, {}).get("origin") == "MANUAL",
        {"status": status, "planned": lp.get("units"), "remaining": lp.get("remaining_units"),
         "reloaded": reread.get(mirror)},
    )

    # 3. Modify: PUT on the cell's own path re-types it (PDF p. 492's "modify").
    status, edited, _ = call(
        port, "PUT", f"{periods_root}/{quote(assignment_id)}/{day}", jar=admin,
        body={"planned_units": "3d", "timescale": "day", "interval": "day"},
    )
    edited_period = (edited or {}).get("period") or {}
    after_edit = {str(item.get("period_start")): item for item in stored_cells()}
    step(
        "put-retypes-the-same-bucket",
        status == 200 and str(after_edit.get(day, {}).get("units")) == str(edited_period.get("units"))
        and str(after_edit.get(day, {}).get("units")) != str(period.get("units")),
        {"status": status, "before": period.get("units"), "after": edited_period.get("units"),
         "reloaded": after_edit.get(day, {}).get("units")},
    )

    # 4. The interval refuses a finer bucket before anything is written (PDF p. 248).
    refused_day = "2031-03-07"
    status, refused, _ = call(
        port, "POST", f"{periods_root}/plan", jar=admin,
        body={"assignment_id": assignment_id, "period_start": refused_day, "planned_units": "4",
              "timescale": "hour", "interval": "day"},
    )
    reread_after_refusal = {str(item.get("period_start")) for item in stored_cells()}
    step(
        "finer-than-interval-answers-409-with-nothing-stored",
        status == 409 and (refused or {}).get("code") == "BUCKET_INTERVAL_NOT_EDITABLE"
        and refused_day not in reread_after_refusal,
        {"status": status, "code": (refused or {}).get("code"), "stored": refused_day in reread_after_refusal},
    )

    # 5. An unreadable cell reports the parser's own refusal (PDF pp. 161, 225).
    status, unknown_unit, _ = call(
        port, "POST", f"{periods_root}/plan", jar=admin,
        body={"assignment_id": assignment_id, "period_start": "2031-03-08", "planned_units": "1x",
              "timescale": "day", "interval": "day"},
    )
    status2, junk, _ = call(
        port, "POST", f"{periods_root}/plan", jar=admin,
        body={"assignment_id": assignment_id, "period_start": "2031-03-08", "planned_units": "junk",
              "timescale": "day", "interval": "day"},
    )
    step(
        "unreadable-cells-report-their-own-refusal",
        status == 400 and (unknown_unit or {}).get("code") == "UNKNOWN_BUCKET_UNIT"
        and status2 == 400 and (junk or {}).get("code") == "INVALID_BUCKET_ENTRY",
        {"suffix": {"status": status, "code": (unknown_unit or {}).get("code")},
         "junk": {"status": status2, "code": (junk or {}).get("code")}},
    )

    # 6. The even spread of an entered total (PDF p. 247) adds up to that total.
    spread_days = ["2031-04-01", "2031-04-02", "2031-04-03"]
    status, spread, _ = call(
        port, "POST", f"{periods_root}/spread", jar=admin,
        body={"assignment_id": assignment_id, "total_units": "3d", "period_starts": spread_days,
              "timescale": "day", "interval": "day"},
    )
    rows = (spread or {}).get("periods") or []
    total = (spread or {}).get("total_units")
    try:
        from decimal import Decimal
        summed = sum((Decimal(str(row.get("units", "0"))) for row in rows), Decimal("0"))
        # Numeric, not textual: the served cells arrive at the assignment's own Unit/Time
        # ("1.000000" each), so a str() match against the entered total would fail on the
        # exponent while the arithmetic is exact (decision D7).
        adds_up = summed == Decimal(str(total))
        each_bucket = all(
            Decimal(str(row.get("units", "0"))) == Decimal(str(total)) / len(spread_days)
            for row in rows
        )
    except Exception:
        adds_up = False
        each_bucket = False
    step(
        "spread-writes-each-bucket-and-adds-to-the-total",
        status == 200 and len(rows) == len(spread_days) and adds_up and each_bucket
        and {str(row.get("origin")) for row in rows} == {"MANUAL"},
        {"status": status, "total": total, "buckets": [row.get("units") for row in rows],
         "origins": sorted({str(row.get("origin")) for row in rows})},
    )

    # 7. The reference-file POST keeps its provenance, and typing over it adopts MANUAL.
    legacy_day = "2031-05-06"
    status, legacy, _ = call(
        port, "POST", periods_root, jar=admin,
        body={"assignment_id": assignment_id,
              "activity_id": assignment.get("activity_id"), "resource_id": assignment.get("resource_id"),
              "period_start": legacy_day, "units": "7", "cost": "0"},
    )
    legacy_row = {str(item.get("period_start")): item for item in stored_cells()}.get(legacy_day, {})
    step(
        "reference-post-still-stores-an-imported-bucket",
        status == 200 and legacy_row.get("origin") == "IMPORTED",
        {"status": status, "origin": legacy_row.get("origin")},
    )
    status, overtyped, _ = call(
        port, "PUT", f"{periods_root}/{quote(assignment_id)}/{legacy_day}", jar=admin,
        body={"planned_units": "9", "timescale": "day", "interval": "day"},
    )
    step(
        "typing-over-an-imported-bucket-adopts-it",
        status == 200 and ((overtyped or {}).get("period") or {}).get("origin") == "MANUAL",
        {"status": status, "origin": ((overtyped or {}).get("period") or {}).get("origin"),
         "code": (overtyped or {}).get("code")},
    )

    # 8. The same DELETE refuses to erase a bucket a reference file wrote (PDF p. 492 gives
    #    the box the values the user entered, not the ones the import did).
    protected_day = "2031-05-07"
    status, seeded, _ = call(
        port, "POST", periods_root, jar=admin,
        body={"assignment_id": assignment_id,
              "activity_id": assignment.get("activity_id"), "resource_id": assignment.get("resource_id"),
              "period_start": protected_day, "units": "5", "cost": "0"},
    )
    status, kept, _ = call(
        port, "DELETE", f"{periods_root}/{quote(assignment_id)}/{protected_day}", jar=admin, body={},
    )
    still_there = {str(item.get("period_start")) for item in stored_cells()}
    step(
        "delete_refuses_an_imported_bucket_and_leaves_it_stored",
        status == 409 and (kept or {}).get("code") == "IMMUTABLE_RESOURCE_ASSIGNMENT_PERIOD_VALUE"
        and protected_day in still_there and (seeded or {}).get("period") is not None,
        {"seed": status, "status": status, "code": (kept or {}).get("code"),
         "still_stored": protected_day in still_there},
    )
    # Adopting it through the spreadsheet makes it the user's, and then the box may delete it.
    status, adopted, _ = call(
        port, "PUT", f"{periods_root}/{quote(assignment_id)}/{protected_day}", jar=admin,
        body={"planned_units": "5", "timescale": "day", "interval": "day"},
    )
    status, removed_imported, _ = call(
        port, "DELETE", f"{periods_root}/{quote(assignment_id)}/{protected_day}", jar=admin, body={},
    )
    step(
        "an_adopted_bucket_becomes_deletable",
        status == 200 and (removed_imported or {}).get("deleted") is True
        and ((adopted or {}).get("period") or {}).get("origin") == "MANUAL",
        {"adopt": ((adopted or {}).get("period") or {}).get("origin"),
         "status": status, "deleted": (removed_imported or {}).get("deleted")},
    )

    # 9. Delete (PDF p. 492's "delete") answers with the store's own verdict.
    status, gone, _ = call(port, "DELETE", f"{periods_root}/{quote(assignment_id)}/{day}", jar=admin, body={},)
    remaining_starts = {str(item.get("period_start")) for item in stored_cells()}
    step(
        "delete-reports-deleted-and-the-row-is-gone",
        status == 200 and (gone or {}).get("deleted") is True and day not in remaining_starts,
        {"status": status, "kind": (gone or {}).get("kind"), "deleted": (gone or {}).get("deleted"),
         "still_stored": day in remaining_starts},
    )
    status, absent, _ = call(port, "DELETE", f"{periods_root}/{quote(assignment_id)}/{day}", jar=admin, body={})
    step(
        "deleting-an-absent-bucket-says-so",
        status == 200 and (absent or {}).get("deleted") is False,
        {"status": status, "deleted": (absent or {}).get("deleted")},
    )

    # 10. The privilege. The matrix cell cannot be reached over served HTTP on this preview,
    #    because the security directory holds no user whose id is a demo session id (measured
    #    below and recorded as audit decision D8). What the served layer does prove is the row's
    #    clause: a viewer session is refused and the cell is not written.
    stamp = datetime.now(timezone.utc).strftime("%H%M%S")
    profile_name = f"RES-007 no future buckets {stamp}"
    status, created, _ = call(
        port, "POST", f"/api/projects/{quote(str(project_id))}/administration/security-profiles",
        jar=admin,
        body={"scope": "project", "name": profile_name,
              "privileges": ["project.edit_activity_id"]},
    )
    profile_id = str(((created or {}).get("profile") or {}).get("profile_id") or "")
    if not step("profile-without-the-box-created", status == 200 and bool(profile_id),
                {"status": status, "profile_id": profile_id, "code": (created or {}).get("code")}):
        _finish(port, out, steps, failures, project_id, assignment_id)
        return 1
    # The preview runtime signs its demo roles in from a role picker, not from the security
    # directory, and on this deployment that directory is empty: no user carries the id of a
    # demo session, so the profile cannot be attached to the viewer session at all. The
    # witness measures that instead of pretending the box was unassigned.
    directory_status, directory, _ = call(
        port, "GET", f"/api/projects/{quote(str(project_id))}/administration/users", jar=admin)
    listed = [str((item or {}).get("user_id") or "") for item in ((directory or {}).get("users") or [])]
    status, assigned, _ = call(
        port, "PUT",
        f"/api/projects/{quote(str(project_id))}/administration/users/preview-viewer/profiles",
        jar=admin,
        body={"scope": "project", "profile_id": profile_id, "project_id": str(project_id)},
    )
    step("the-preview-directory-carries-no-demo-identity",
         directory_status == 200 and "preview-viewer" not in listed
         and status == 404 and (assigned or {}).get("code") == "USER_NOT_FOUND",
         {"directory_status": directory_status, "listed": listed, "assign": status,
          "code": (assigned or {}).get("code")})

    status, _, _ = call(port, "POST", "/login", form={"role": "viewer"}, jar=reader)
    if step("login-as-viewer", status == 303 and "cp_session" in reader, {"status": status}):
        gated_day = "2031-06-02"
        status, denied, _ = call(
            port, "POST", f"{periods_root}/plan", jar=reader,
            body={"assignment_id": assignment_id, "period_start": gated_day,
                  "planned_units": "1d", "timescale": "day", "interval": "day"},
        )
        details = (denied or {}).get("details") or {}
        after = {str(item.get("period_start")) for item in stored_cells()}
        # Whichever gate answers first, the served outcome is the row's clause: the write is
        # refused with 403 and the cell is not stored. Over loopback HTTP on this preview the
        # coarse role policy answers (RESOURCE_WRITE_NOT_AUTHORIZED) because the matrix leg
        # needs a directory user the preview has none of; the matrix refusal itself
        # (PRIVILEGE_DENIED, with the privilege and its Help page in details) is proven one
        # layer down in tests/test_p6_future_bucket_planning.py.
        step(
            "the-viewer-cannot-write-the-cell-and-nothing-is-stored",
            status == 403
            and (denied or {}).get("code") in {"PRIVILEGE_DENIED", "RESOURCE_WRITE_NOT_AUTHORIZED"}
            and gated_day not in after,
            {"status": status, "code": (denied or {}).get("code"), "privilege": details.get("privilege"),
             "help_page": details.get("help_page"), "stored": gated_day in after},
        )
        status, read_ok, _ = call(port, "GET", periods_root, jar=reader)
        step("the-same-profile-still-reads-the-spreadsheet", status == 200 and isinstance(read_ok, dict),
             {"status": status})

    # Tear the fixture down through the same routes so the served project is left clean. There
    # is nothing to unassign: the directory never took the profile (measured above).
    removed_status, removed, _ = call(
        port, "DELETE",
        f"/api/projects/{quote(str(project_id))}/administration/security-profiles/{quote(profile_id)}",
        jar=admin, body={},
    )
    step("fixture-profile-removed", removed_status in {200, 204},
         {"delete": removed_status, "code": (removed or {}).get("code")})

    # Leave the written buckets deleted so a re-run starts from the same state.
    for leftover in (mirror, legacy_day, *spread_days):
        call(port, "DELETE", f"{periods_root}/{quote(assignment_id)}/{leftover}", jar=admin, body={})
    step("spread-rows-cleaned", all(str(item.get("period_start")) not in {mirror, legacy_day, *spread_days}
                                    for item in stored_cells()),
         {"remaining": sorted(str(item.get("period_start")) for item in stored_cells())})

    _finish(port, out, steps, failures, project_id, assignment_id)
    return 0 if not failures else 1


def _finish(port: int, out: Path, steps, failures, project_id, assignment_id) -> dict[str, object]:
    payload = {
        "witness": "res-007-served",
        "port": port,
        "tested_code_sha": _tested_code_sha(),
        "project_id": project_id,
        "assignment_id": assignment_id,
        "ran_at": datetime.now(timezone.utc).isoformat(),
        "steps": steps,
        "failures": failures,
        "passed": len(steps) - len(failures),
        "total": len(steps),
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nRES007_SERVED_SUMMARY checks={payload['total']} passed={payload['passed']} failed={len(failures)}")
    print(f"wrote {out}")
    return payload


if __name__ == "__main__":
    raise SystemExit(main())
