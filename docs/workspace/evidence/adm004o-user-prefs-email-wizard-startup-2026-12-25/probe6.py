import io, json, sqlite3, tempfile, pathlib
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import DEMO_USERS_BY_ROLE
d = pathlib.Path(tempfile.mkdtemp()); dbfile = d/"p.sqlite3"
rt = open_preview_runtime(dbfile, reset=True)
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
    return int(str(cap.get("status","NONE")).split(" ")[0]) if cap.get("status") else -1, chunks
try:
    admin = rt.sessions.create(DEMO_USERS_BY_ROLE["admin"]).session_id
    BASE = "/api/projects/preview-rps-01/administration"
    st, bd = req("POST", f"{BASE}/consent/email", {"consent_type":"add_users"}, admin)
    print("consent/email", st, bd[:260])
    print("conn type", type(rt.connection), "database", getattr(rt, "database", None))
    con = sqlite3.connect(str(dbfile))
    con.row_factory = sqlite3.Row
    print("audit count", con.execute("SELECT COUNT(*) FROM project_administration_audit").fetchone()[0])
    for r in con.execute("SELECT * FROM project_administration_audit"):
        print("ROW", dict(r))
    print("prefs rows")
    for r in con.execute("SELECT * FROM project_administration_preferences"):
        print("PREF", {k: str(v)[:60] for k, v in dict(r).items()})
finally:
    rt.close()
