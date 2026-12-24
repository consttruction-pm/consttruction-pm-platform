"""Which served persona can open the Admin menu and which one can actually save the app row?

ADM-004n's sixth witness leg has to *show* the read-only half rather than assert it, and the two halves
of "read-only" are different gates: the client hides the Admin menu on `canAdministerProject(roles)`
(`apps/web/src/workspace-permissions.ts:63`), while the route refuses a write on
`global.edit_admin_preferences` (`src/construction_pm/administration_api.py:96`, spent through
`security_write_allowed` at :1279-1299). A persona that passes the first and fails the second is the only
one that paints the dialog's Save and is still refused - so the probe names the personas rather than
guessing which one the seed put in that seat.
"""

from __future__ import annotations

import io
import json
import sys
from pathlib import Path
import tempfile

sys.path.insert(0, "D:/CUBI/Documents/GitHub/cubi-line1-pub001/src")
sys.stdout.reconfigure(errors="replace")

from construction_pm.preview.runtime import open_preview_runtime  # noqa: E402
from construction_pm.preview.storage import DEMO_USERS  # noqa: E402

PROJECT = "preview-rps-01"
BASE = f"/api/projects/{PROJECT}/administration"
PRIV = "global.edit_admin_preferences"


def main() -> int:
    root = Path(tempfile.mkdtemp(prefix="adm004n-probe-"))
    runtime = open_preview_runtime(root / "preview.sqlite3", reset=True)
    app = runtime.app
    try:
        for user in DEMO_USERS:
            cookie = runtime.sessions.create(user).session_id
            read = request(app, "GET", f"{BASE}/application-preferences", cookie=cookie)
            body = parse(read)
            write = request(
                app, "PUT", f"{BASE}/application-preferences",
                body={"decimal_places": 3, "expected_revision": (body or {}).get("revision", 0)},
                cookie=cookie,
            )
            prof = request(app, "GET", f"{BASE}/privileges?scope=global", cookie=cookie)
            pbody = parse(prof) or {}
            keys = [
                p.get("key")
                for p in (pbody.get("privileges") or [])
                if p.get("selected") or p.get("granted") or p.get("has")
            ]
            print(
                f"{user.role:11s} roles={sorted(user.roles)!s:45s} "
                f"menu={sorted(user.roles) and 'project_admin' in user.roles!s:5s} "
                f"read={read[0]} scope={(body or {}).get('scope')} "
                f"write={write[0]} code={(parse(write) or {}).get('code')} "
                f"selected={keys[:6]}"
            )
            print(f"            priv keys of that payload: {sorted(k for k in pbody)[:8]}")
        return 0
    finally:
        runtime.close() if hasattr(runtime, "close") else None


def request(app, method, path, body=None, cookie=None):

    route, marker, query = path.partition("?")
    payload = json.dumps(body).encode("utf-8") if body is not None else b""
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
        status["headers"] = headers

    chunks = app(environ, start_response)
    data = b"".join(chunks)
    return int(status["code"].split()[0]), data.decode("utf-8", "replace")


def parse(result):
    try:
        return json.loads(result[1])
    except Exception:
        return None


if __name__ == "__main__":
    raise SystemExit(main())
