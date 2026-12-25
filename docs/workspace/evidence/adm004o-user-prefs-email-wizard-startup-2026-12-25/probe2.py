import io, json, tempfile, pathlib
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
               "CONTENT_LENGTH": str(len(raw)), "wsgi.input": io.BytesIO(raw), "SERVER_NAME": "localhost", "SERVER_PORT": "80", "wsgi.url_scheme": "http", "SCRIPT_NAME": ""}
        if raw: env["CONTENT_TYPE"] = "application/json"
        if cookie: env["HTTP_COOKIE"] = f"cp_session={cookie}"
        cap = {}
        def sr(s, h): cap["status"] = s
        chunks = b"".join(app(env, sr))
        return int(str(cap.get("status", "0")).split(" ")[0]), chunks
    BASE = "/api/projects/preview-rps-01/administration"
    cur = json.loads(req("GET", f"{BASE}/preferences")[1])
    row = {k: v for k, v in cur.items() if k not in ("scope","updated_at","updated_by","industry_labels","industry_startup_window","industry_terminology","summarize_periods_modes","earned_value_labels","contract_version","revision")}
    for extra in [{"password": "x"}, {"use_new_activity_wizard": True}, {"mail_smtp_host": "smtp.example"}]:
        st, bd = req("PUT", f"{BASE}/preferences", {**row, "expected_revision": cur["revision"], **extra})
        print("full-row PUT +", list(extra), st, bd[:200])
    print("after", req("GET", f"{BASE}/preferences")[1][:120])
    print("--- unknown admin subpaths ---")
    for p in [f"{BASE}/user-preferences", f"{BASE}/mail-profile", f"{BASE}/wizards", f"{BASE}/startup"]:
        print("GET", p, req("GET", p)[0], req("GET", p)[1][:120])
    print("--- consent email ---")
    print("grid", req("GET", f"{BASE}/consent-acceptance?consent_type=terms")[1][:200])
    st, bd = req("POST", f"{BASE}/consent/email", {"consent_type": "terms"})
    print("POST consent/email", st, bd[:400])
    print("--- audit ---")
    con = rt.administration.connection if hasattr(rt, "administration") else None
    print("admin store", type(rt.administration).__name__ if hasattr(rt, "administration") else "?")
    if con is not None:
        rows = list(con.execute("SELECT action, target, detail FROM administration_audit ORDER BY id DESC LIMIT 8"))
        for r in rows: print("AUDIT", r)
finally:
    rt.close()
