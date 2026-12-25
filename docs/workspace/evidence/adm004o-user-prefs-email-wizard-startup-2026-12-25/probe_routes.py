import io, json, sys, tempfile, pathlib
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import DEMO_USERS_BY_ROLE

tmp = pathlib.Path(tempfile.mkdtemp())
rt = open_preview_runtime(tmp / "p.sqlite3", reset=True)
try:
    app = rt.app
    admin = rt.sessions.create(DEMO_USERS_BY_ROLE["admin"]).session_id

    def req(method, path, body=None, cookie=admin):
        raw = b"" if body is None else json.dumps(body).encode()
        route, _, query = path.partition("?")
        env = {"REQUEST_METHOD": method, "PATH_INFO": route, "QUERY_STRING": query,
               "CONTENT_LENGTH": str(len(raw)), "wsgi.input": io.BytesIO(raw)}
        if raw: env["CONTENT_TYPE"] = "application/json"
        if cookie: env["HTTP_COOKIE"] = f"cp_session={cookie}"
        cap = {}
        def sr(status, headers): cap["status"] = status
        out = b"".join(app(env, sr))
        return int(str(cap["status"]).split(" ")[0]), out

    names = [a for a in dir(app) if not a.startswith("_")]
    print("APP ATTRS:", names[:40])
    BASE = "/api/projects/preview-rps-01/administration"
    for p in [f"{BASE}/preferences", f"{BASE}/application-preferences",
              f"{BASE}/consent-notices", f"{BASE}/consent-acceptance",
              "/api/preferences", "/api/enterprise/preferences",
              "/api/users/me/preferences", f"{BASE}/user-preferences"]:
        print("GET", p, "->", req("GET", p)[0])
    print("--- unknown key on project preferences ---")
    cur = json.loads(req("GET", f"{BASE}/preferences")[1])
    print("keys", sorted(cur)[:40])
    for k in ["password", "smtp_password", "use_new_activity_wizard", "mail_host"]:
        st, bd = req("PUT", f"{BASE}/preferences", {"expected_revision": cur["revision"], k: "x"})
        print("PUT project", k, st, bd[:160])
    print("--- unknown key on application row ---")
    for k in ["password", "use_new_resource_wizard", "startup_window"]:
        st, bd = req("PUT", f"{BASE}/application-preferences", {"expected_revision": 0, k: "x"})
        print("PUT app", k, st, bd[:160])
finally:
    rt.close()
