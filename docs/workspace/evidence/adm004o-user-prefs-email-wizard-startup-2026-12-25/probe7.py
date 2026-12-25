import io, json, tempfile, pathlib
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import DEMO_USERS_BY_ROLE
rt = open_preview_runtime(pathlib.Path(tempfile.mkdtemp())/"p.sqlite3", reset=True)
def req(method, path, body=None, cookie=None):
    raw = b"" if body is None else json.dumps(body).encode()
    route, _, query = path.partition("?")
    env = {"REQUEST_METHOD": method, "PATH_INFO": route, "QUERY_STRING": query,
           "CONTENT_LENGTH": str(len(raw)), "wsgi.input": io.BytesIO(raw),
           "SERVER_NAME": "localhost", "SERVER_PORT": "80", "wsgi.url_scheme": "http", "SCRIPT_NAME": ""}
    if raw: env["CONTENT_TYPE"] = "application/json"
    if cookie: env["HTTP_COOKIE"] = f"cp_session={cookie}"
    cap = {}
    def sr(s, h): cap["status"] = s
    chunks = b"".join(rt.app(env, sr))
    return (int(str(cap["status"]).split(" ")[0]) if cap.get("status") else -1), chunks
try:
    admin = rt.sessions.create(DEMO_USERS_BY_ROLE["admin"]).session_id
    for p in ["/api/preferences","/api/user-preferences","/api/users/me/preferences","/api/enterprise/user-preferences","/api/projects/preview-rps-01/preferences"]:
        print("PUT", p, req("PUT", p, {"mail_smtp_host":"x"}, admin)[0], "GET", req("GET", p, None, admin)[0])
    tables = [r[0] for r in rt.connection.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    secret = set()
    for t in tables:
        for (c,) in [(r[1],) for r in rt.connection.execute(f"PRAGMA table_info({t})")]:
            import re
            if re.search(r"(pass|pwd|passwd|secret|token|credential|apikey|api[-_]?key|private[-_]?key|session[-_]?id|cookie|otp|salt|nonce)", c, re.I):
                secret.add(f"{t}.{c}")
    print("secret-shaped columns:", sorted(secret))
    print("admin tables", [t for t in tables if t.startswith("project_administration")])
finally:
    rt.close()
