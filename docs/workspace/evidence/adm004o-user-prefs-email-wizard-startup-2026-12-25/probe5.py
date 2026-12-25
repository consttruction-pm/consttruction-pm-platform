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
    return int(str(cap.get("status","0")).split(" ")[0]), b"".join(rt.app(env, sr))
try:
    admin = rt.sessions.create(DEMO_USERS_BY_ROLE["admin"]).session_id
    BASE = "/api/projects/preview-rps-01/administration"
    print(req("POST", f"{BASE}/consent/email", {"consent_type":"add_users"}, admin)[0])
    cols = [c[1] for c in rt.connection.execute("SELECT * FROM project_administration_audit LIMIT 1").description]
    print("cols", cols)
    for r in rt.connection.execute("SELECT * FROM project_administration_audit"):
        print("ROW", dict(zip(cols, map(str, r))))
    print("pref cols", [c[1] for c in rt.connection.execute("SELECT * FROM project_administration_preferences LIMIT 1").description])
finally:
    rt.close()
