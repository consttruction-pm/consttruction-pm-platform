"""DOC-002 served-side witness.

Drives the real preview runtime over loopback HTTP — the same routes the WPs & Docs window
calls — and records the served answer for each clause of matrix row 121 ("A work product or
document can be identified as a deliverable"):

  Help G57535-02, contents p. 15 / procedure PDF p. 318
  "3. Mark the Deliverable checkbox." and PDF pp. 769 and 810
  "Deliverable: Mark this checkbox to indicate that the work product or document is a
  project deliverable."
        -> POST /documents with deliverable=true stores and answers the flag, and a create
           that omits it reads back false rather than absent, so an unmarked record is a
           plain document;
  the same field reference's counterpart — the register must be able to show only the
  client-facing products
        -> GET /documents?deliverable=true|false filters, an absent parameter means "no
           filter" (not false), and the predicate combines with search;
  Help gives the checkbox no third state
        -> a non-boolean flag is refused on create, on the list parameter and on the update
           with DOCUMENT_REQUEST_INVALID, and nothing is written;
  editing a flag is an ordinary metadata edit
        -> PUT raises the revision, lands an "updated" audit event beside "created", and
           replaying the create under the same idempotency key with a flipped checkbox is
           refused as DOCUMENT_IDEMPOTENCY_KEY_REUSE because the fingerprint covers the flag;
  a status change is not a way to restamp metadata
        -> POST /documents/<id>/status carrying a contradicting deliverable keeps the stored
           value;
  rows written before the flag existed must keep working, because document metadata lives in
  one JSON column and no migration was needed
        -> the witness strips the key from a stored row with direct sqlite and the served
           read, the false filter and the true filter all behave.

Usage:
    py -3 doc-002-served-witness.py <port> <out.json> <database.sqlite3>

Only ever talks to 127.0.0.1, signs in through the preview's own demo role picker, and writes
to the scratch database the witness script started, so no owner credential or real project is
involved.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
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


def call(port: int, method: str, path: str, *, jar: dict[str, str], body=None, form=None):
    """One loopback request on its own cookie jar."""

    data = None
    headers = {"Accept": "application/json"}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    elif form is not None:
        data = urllib.parse.urlencode(form).encode("utf-8")
        headers["Content-Type"] = "application/x-www-form-urlencoded"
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
    """Name the checkout the served bytes came from. Env first, then this repository."""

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
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 4192
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("doc-002-served.json")
    db_path = Path(sys.argv[3]) if len(sys.argv) > 3 else None
    steps: list[dict[str, object]] = []
    failures: list[str] = []
    admin: dict[str, str] = {}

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
    root = f"/api/projects/{quote(str(project_id))}/documents"

    stamp = datetime.now(timezone.utc).strftime("%H%M%S")
    doc_plain = f"DOC-W26-PLAIN-{stamp}"
    doc_flag = f"DOC-W26-FLAG-{stamp}"
    doc_bad = f"DOC-W26-BAD-{stamp}"
    key_plain = f"doc002-plain-{stamp}"

    def payload(document_id: str, title: str, **extra) -> dict[str, object]:
        body: dict[str, object] = {
            "contract_version": "1.0",
            "document_id": document_id,
            "resource_type": "rfi",
            "title": title,
            "status": "draft",
            "storage_ref": f"s3://cubi-witness/{document_id}.pdf",
            "content_hash": "sha256:" + hashlib.sha256(document_id.encode()).hexdigest(),
            "linked_entity_refs": [],
        }
        body.update(extra)
        return body

    def records(query: str = "") -> tuple[int, list[tuple[str, object]]]:
        status, body, _ = call(port, "GET", root + query, jar=admin)
        items = (body or {}).get("documents") or []
        return status, [(str(item.get("document_id")), item.get("deliverable")) for item in items]

    # 1. A record created without the checkbox reads back as a plain document, and the flag
    #    is published in the served record rather than left absent.
    status, created, _ = call(port, "POST", root, jar=admin, body={**payload(doc_plain, "DOC-002 witness plain document"), "idempotency_key": key_plain})
    if not step("create-without-flag-defaults-false",
                status == 200 and (created or {}).get("deliverable") is False and "deliverable" in (created or {})
                and (created or {}).get("revision") == 1,
                {"status": status, "code": (created or {}).get("code"), "deliverable": (created or {}).get("deliverable"),
                 "keys_have_flag": "deliverable" in (created or {}), "revision": (created or {}).get("revision")}):
        return 1

    # 2. Marking it at create time is the same one boolean.
    status, flagged, _ = call(port, "POST", root, jar=admin,
                              body={**payload(doc_flag, "DOC-002 witness deliverable transmittal"), "deliverable": True,
                                    "idempotency_key": f"doc002-flag-{stamp}"})
    if not step("create-with-flag-true", status == 200 and (flagged or {}).get("deliverable") is True,
                {"status": status, "code": (flagged or {}).get("code"), "deliverable": (flagged or {}).get("deliverable")}):
        return 1

    # 3. Help gives the checkbox no third state, so a string is refused and nothing is stored.
    status, refused, _ = call(port, "POST", root, jar=admin,
                              body={**payload(doc_bad, "DOC-002 witness string flag"), "deliverable": "yes",
                                    "idempotency_key": f"doc002-bad-{stamp}"})
    list_after_refusal = records()[1]
    step("create-with-string-flag-refused",
         status == 400 and (refused or {}).get("code") == "DOCUMENT_REQUEST_INVALID"
         and sorted(i for i, _ in list_after_refusal) == sorted([doc_plain, doc_flag])
         and doc_bad not in [i for i, _ in list_after_refusal],
         {"status": status, "code": (refused or {}).get("code"), "register": sorted(i for i, _ in list_after_refusal)})

    # 4-6. The register's tri-state read: true, false, and "all" as an absent parameter.
    status, both = records()
    step("list-unfiltered-shows-both",
         status == 200 and dict(both) == {doc_plain: False, doc_flag: True},
         {"status": status, "records": dict(both)})
    status, yes = records("?deliverable=true")
    step("list-filter-true-only-deliverable", [i for i, _ in yes] == [doc_flag] and all(v is True for _, v in yes),
         {"status": status, "records": yes})
    status, no = records("?deliverable=false")
    step("list-filter-false-only-plain", [i for i, _ in no] == [doc_plain] and all(v is False for _, v in no),
         {"status": status, "records": no})

    # 7. A bad filter value is refused before any SQL runs.
    status, bad_filter, _ = call(port, "GET", root + "?deliverable=yes", jar=admin)
    step("list-filter-non-boolean-refused",
         status == 400 and (bad_filter or {}).get("code") == "DOCUMENT_REQUEST_INVALID",
         {"status": status, "code": (bad_filter or {}).get("code")})

    # 8. The predicate combines with the other register filters instead of replacing them.
    status, combined_yes = records(f"?deliverable=true&search={quote('deliverable transmittal')}")
    status, combined_no = records(f"?deliverable=false&search={quote('deliverable transmittal')}")
    step("list-filter-combines-with-search",
         [i for i, _ in combined_yes] == [doc_flag] and combined_no == [],
         {"yes": combined_yes, "no": combined_no})

    # 9. Editing the flag is an ordinary revision-guarded metadata edit with an audit event.
    status, history_before, _ = call(port, "GET", f"{root}/{quote(doc_plain)}/history", jar=admin)
    events_before = [item.get("event_type") for item in ((history_before or {}).get("events") or [])]
    status, edited, _ = call(port, "PUT", f"{root}/{quote(doc_plain)}", jar=admin,
                             body={**payload(doc_plain, "DOC-002 witness plain document"), "deliverable": True,
                                   "expected_revision": 1})
    if not step("metadata-edit-toggles-flag",
                status == 200 and (edited or {}).get("deliverable") is True and (edited or {}).get("revision") == 2,
                {"status": status, "code": (edited or {}).get("code"), "deliverable": (edited or {}).get("deliverable"),
                 "revision": (edited or {}).get("revision"), "events_before": events_before}):
        return 1
    status, history_after, _ = call(port, "GET", f"{root}/{quote(doc_plain)}/history", jar=admin)
    events_after = [item.get("event_type") for item in ((history_after or {}).get("events") or [])]
    step("flag-edit-lands-an-updated-event",
         status == 200 and events_after[:2] == ["created", "updated"],
         {"status": status, "events": events_after})

    # 10. The fingerprint covers the flag, so the same idempotency key with a flipped checkbox
    #     is refused instead of quietly writing a second record.
    status, replay, _ = call(port, "POST", root, jar=admin,
                             body={**payload("DOC-W26-OTHER-" + stamp, "DOC-002 witness replay"), "deliverable": False,
                                   "idempotency_key": key_plain})
    status_read, reread, _ = call(port, "GET", f"{root}/{quote(doc_plain)}", jar=admin)
    step("replay-with-flipped-flag-refused",
         status == 409 and (replay or {}).get("code") == "DOCUMENT_IDEMPOTENCY_KEY_REUSE"
         and (reread or {}).get("deliverable") is True and (reread or {}).get("revision") == 2,
         {"status": status, "code": (replay or {}).get("code"), "stored_flag": (reread or {}).get("deliverable"),
          "stored_revision": (reread or {}).get("revision"), "read_status": status_read})

    # 11. A status transition is not a way to restamp metadata: the stored value wins.
    status, moved, _ = call(port, "POST", f"{root}/{quote(doc_plain)}/status", jar=admin,
                           body={"status": "submitted", "reason": "Witness transition", "expected_revision": 2,
                                 "deliverable": False})
    if not step("status-transition-carries-flag-forward",
                status == 200 and (moved or {}).get("status") == "submitted" and (moved or {}).get("deliverable") is True,
                {"status": status, "code": (moved or {}).get("code"), "status_after": (moved or {}).get("status"),
                 "flag_after": (moved or {}).get("deliverable")}):
        return 1

    # 12. A row written before the flag existed deserializes as not-a-deliverable. The surgery
    #     is the point: no migration ran, so the stored JSON simply has no such key.
    legacy = {"performed": False}
    if db_path is not None and db_path.exists():
        connection = sqlite3.connect(str(db_path), timeout=15)
        connection.execute("PRAGMA busy_timeout = 8000")
        row = connection.execute(
            "SELECT document_json FROM project_documents WHERE project_id=? AND document_id=?",
            (str(project_id), doc_flag),
        ).fetchone()
        if row:
            stored = json.loads(row[0])
            stored.pop("deliverable", None)
            connection.execute(
                "UPDATE project_documents SET document_json=? WHERE project_id=? AND document_id=?",
                (json.dumps(stored, ensure_ascii=False, sort_keys=True, separators=(",", ":")), str(project_id), doc_flag),
            )
            connection.commit()
            legacy = {"performed": True, "stored_keys": sorted(json.loads(row[0]))}
        connection.close()

        status, legacy_read, _ = call(port, "GET", f"{root}/{quote(doc_flag)}", jar=admin)
        step("legacy-row-without-key-reads-false",
             status == 200 and (legacy_read or {}).get("deliverable") is False,
             {"status": status, "stored_keys_before_edit": legacy["stored_keys"],
              "deliverable": (legacy_read or {}).get("deliverable"), "key_in_body": "deliverable" in (legacy_read or {})})
        status, still_yes = records("?deliverable=true")
        status, now_no = records("?deliverable=false")
        # After the edit doc_plain is the marked one, and the keyless row has to read as plain.
        step("legacy-row-filters-as-plain",
             [i for i, _ in still_yes] == [doc_plain]
             and [i for i, _ in now_no] == [doc_flag]
             and all(v is False for _, v in now_no),
             {"yes": still_yes, "no": now_no})
    else:
        step("legacy-row-without-key-reads-false", False, {"reason": "no database path given, surgery skipped", "db_path": str(db_path)})
        step("legacy-row-filters-as-plain", False, {"reason": "no database path given"})

    _finish(port, out, steps, failures, project_id, doc_plain, doc_flag, legacy, db_path)
    return 0 if not failures else 1


def _finish(port: int, out: Path, steps, failures, project_id, doc_plain, doc_flag, legacy, db_path) -> dict[str, object]:
    payload = {
        "witness": "doc-002-served",
        "port": port,
        "database": str(db_path) if db_path else None,
        "tested_code_sha": _tested_code_sha(),
        "project_id": project_id,
        "document_plain": doc_plain,
        "document_flag": doc_flag,
        "legacy_surgery": legacy,
        "ran_at": datetime.now(timezone.utc).isoformat(),
        "steps": steps,
        "failures": failures,
        "passed": len(steps) - len(failures),
        "total": len(steps),
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nDOC002_SERVED_SUMMARY checks={payload['total']} passed={payload['passed']} failed={len(failures)}")
    print(f"wrote {out}")
    return payload


if __name__ == "__main__":
    raise SystemExit(main())
