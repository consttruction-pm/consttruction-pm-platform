"""Time the preview's workspace read model at the SCH-006 population.

Same login path the browser uses, then the v2 control-room read with the three
context headers the route requires. Prints how long the page's own data call takes
with 2,100 stored activities, which is what the browser cell will sit on top of.
"""

from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.request
from http.cookies import SimpleCookie

BASE = "http://127.0.0.1:4188"
JAR: dict[str, str] = {}


class NoRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, newurl=None, *args, **kwargs):  # type: ignore[no-untyped-def]
        return None


OPENER = urllib.request.build_opener(NoRedirects())


def get(path: str, headers: dict[str, str] | None = None) -> tuple[int, bytes]:
    login = path == "/login"
    request = urllib.request.Request(
        BASE + path,
        data=b"role=admin" if login else None,
        headers={
            **(
                {"Content-Type": "application/x-www-form-urlencoded"} if login else {}
            ),
            "Cookie": "; ".join(f"{k}={v}" for k, v in JAR.items()),
            **(headers or {}),
        },
        method="POST" if login else "GET",
    )
    try:
        with OPENER.open(request, timeout=180) as response:
            status, body, out = response.status, response.read(), response.headers
    except urllib.error.HTTPError as exc:  # type: ignore[attr-defined]
        status, body, out = exc.code, exc.read(), exc.headers
    set_cookie = out.get("Set-Cookie")
    if set_cookie:
        for key, morsel in SimpleCookie(set_cookie).items():
            if morsel.value:
                JAR[key] = morsel.value
    return status, body


status, _ = get("/login")
print("POST /login ->", status, "cookie=", "cp_session" in JAR)
tenant, project, revision = "cubi-preview-tenant", "preview-rps-01", "7"
began = time.monotonic()
status, body = get(
    "/api/v2/workspace/control-room/read",
    {"X-Tenant-Id": tenant, "X-Project-Id": project, "X-Project-Revision": revision},
)
elapsed = time.monotonic() - began
print(f"GET control-room/read -> {status} in {elapsed:.1f}s, {len(body)} bytes")
if status != 200:
    print(body[:400].decode("utf-8", "replace"))
    raise SystemExit(1)
payload = json.loads(body)
workspace = payload.get("workspace") or {}
activities = workspace.get("activities") or payload.get("activities") or []
print("top keys:", ",".join(sorted(payload))[:200])
print("workspace keys:", ",".join(sorted(workspace))[:200])
print("activity rows:", len(activities))
if activities:
    ids = [str(a.get("activity_id") or a.get("id")) for a in activities]
    print("first/last:", ids[0], ids[-1], "distinct:", len(set(ids)))
