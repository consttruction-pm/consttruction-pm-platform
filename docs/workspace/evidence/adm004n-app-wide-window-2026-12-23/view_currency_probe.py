"""What does the reserved route answer to the body the dialog actually sends?

The client builds both preferences writes from one builder (`preferencesBody`), and that builder names
`view_currency` whenever the draft holds a string - which it always does, because `parsePreferences`
reads an absent column as `""` and `inputFrom` passes that through. `REFUSED_APPLICATION_FIELDS`
(administration_api.py:167) refuses the key *by name* on the application-wide route, so the question this
probe answers is whether the served Application-Wide Defaults Save lands or comes back refused. A fake
transport cannot see it: the client legs return a synthetic success that echoes the body it was handed.

Three asks, one session, one fresh preview:
  A - the dialog's shape: one General field, the guard, and `view_currency: ""`.
  B - the same body without that key, which is what the fix would send.
  C - the project route with the same key, to show the asymmetry is the reserved route's rule and not
      a validator that rejects empty strings everywhere.
"""

from __future__ import annotations

import io
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, "D:/CUBI/Documents/GitHub/cubi-line1-pub001/src")
sys.stdout.reconfigure(errors="replace")

from construction_pm.preview.runtime import open_preview_runtime  # noqa: E402

PROJECT = "preview-rps-01"
BASE = f"/api/projects/{PROJECT}/administration"


def request(app, method, path, body=None, cookie=None):
    payload = json.dumps(body).encode("utf-8") if body is not None else b""
    route, marker, query = path.partition("?")
    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": route,
        "QUERY_STRING": query,
        "wsgi.input": io.BytesIO(payload),
        "CONTENT_LENGTH": str(len(payload)),
    }
    if payload:
        environ["CONTENT_TYPE"] = "application/json"
    if cookie:
        environ["HTTP_COOKIE"] = f"cp_session={cookie}"
    status = {}

    def start_response(code, headers, exc_info=None):
        status["code"] = code

    data = b"".join(app(environ, start_response))
    return int(status["code"].split()[0]), data.decode("utf-8", "replace")


def show(label, result):
    code, text = result
    try:
        body = json.loads(text)
    except Exception:
        body = {}
    keys = ("code", "message_key", "revision", "scope", "decimal_places", "details")
    picked = {k: body.get(k) for k in keys if k in body}
    print(f"{label:34s} {code} {json.dumps(picked, ensure_ascii=False)[:220]}")
    return body


def main() -> int:
    root = Path(tempfile.mkdtemp(prefix="adm004n-vc-"))
    runtime = open_preview_runtime(root / "preview.sqlite3", reset=True)
    app = runtime.app
    from construction_pm.preview.storage import DEMO_USERS

    admin = next(u for u in DEMO_USERS if u.role == "admin")
    cookie = runtime.sessions.create(admin).session_id

    read = show("GET application-preferences", request(app, "GET", f"{BASE}/application-preferences", cookie=cookie))
    stamp = read.get("revision", 0)
    dialog_body = {
        "currency": read.get("currency") or "USD",
        "unit_of_measure": read.get("unit_of_measure") or "m",
        "date_display": read.get("date_display") or "gregorian",
        "decimal_places": 3,
        "fiscal_year_start_month": read.get("fiscal_year_start_month") or 1,
        "wbs_category_name": read.get("wbs_category_name") or "WBS",
        "view_currency": "",
        "password_policy_enabled": bool(read.get("password_policy_enabled")),
        "expected_revision": stamp,
    }
    show("A app PUT with view_currency ''", request(app, "PUT", f"{BASE}/application-preferences", body=dialog_body, cookie=cookie))
    without = {k: v for k, v in dialog_body.items() if k != "view_currency"}
    show("B app PUT without the key", request(app, "PUT", f"{BASE}/application-preferences", body=without, cookie=cookie))
    show("C project PUT with view_currency ''", request(app, "PUT", f"{BASE}/preferences", body=dialog_body, cookie=cookie))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
