import io, json, traceback, tempfile, pathlib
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
               "CONTENT_LENGTH": str(len(raw)), "wsgi.input": io.BytesIO(raw),
               "SERVER_NAME": "localhost", "SERVER_PORT": "80", "wsgi.url_scheme": "http",
               "SCRIPT_NAME": ""}
        if raw: env["CONTENT_TYPE"] = "application/json"
        if cookie: env["HTTP_COOKIE"] = f"cp_session={cookie}"
        cap = {}
        def sr(s, h): cap["status"] = s
        try:
            chunks = b"".join(app(env, sr))
        except Exception:
            traceback.print_exc()
            return -1, traceback.format_exc().encode()
        return int(str(cap.get("status", "0 ")).split(" ")[0]), chunks
    st, bd = req("GET", "/api/projects/preview-rps-01/administration/preferences")
    print("GET pref", st, bd[:200])
finally:
    rt.close()
