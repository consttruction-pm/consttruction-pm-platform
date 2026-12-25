import io, json, sqlite3, tempfile, pathlib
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
    return int(str(cap.get("status", "0")).split(" ")[0]), chunks
try:
    admin = rt.sessions.create(DEMO_USERS_BY_ROLE["admin"]).session_id
    BASE = "/api/projects/preview-rps-01/administration"
    cur = json.loads(req("GET", f"{BASE}/preferences", cookie=admin)[1])
    keep = ("currency","unit_of_measure","date_display","decimal_places","fiscal_year_start_month",
            "wbs_category_name","password_policy_enabled","code_separator","week_start_day",
            "default_activity_duration","invalid_document_types","exception_sites","id_lengths",
            "data_limits","time_periods","summarize_periods","earned_value","online_help_url",
            "online_help_f1_enabled","industry_type","view_currency")
    row = {k: cur[k] for k in keep if k in cur}
    plain = req("PUT", f"{BASE}/preferences", {**row, "expected_revision": cur["revision"], "currency": "EUR"}, cookie=admin)
    print("plain", plain[0], plain[1][:80])
    after = json.loads(req("GET", f"{BASE}/preferences", cookie=admin)[1])
    st2, bd2 = req("PUT", f"{BASE}/preferences", {**{k: after[k] for k in keep if k in after},
                    "expected_revision": after["revision"], "currency": "EUR",
                    "use_new_activity_wizard": True, "mail_smtp_host": "smtp.example.com",
                    "password": "Adm004o-Secret-4242", "smtp_password": "Adm004o-Secret-4242"}, cookie=admin)
    print("keyed", st2, bd2[:80])
    rb = json.loads(req("GET", f"{BASE}/preferences", cookie=admin)[1])
    print("same readback?", {k: rb.get(k) for k in sorted(set(row) | {'revision'})} == {k: rb.get(k) for k in sorted(set(row) | {'revision'})},
          "revision", rb["revision"])
    print("keys in readback:", [k for k in rb if k not in after] )
    # consent email
    st3, bd3 = req("POST", f"{BASE}/consent/email", {"consent_type": "add_users"}, cookie=admin)
    print("consent/email", st3, bd3[:400])
    con = rt.connection
    tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
    print("tables", len(tables), [t for t in tables if "admin" in t or "audit" in t or "pref" in t])
    hits = []
    for t in tables:
        cols = [c[1] for c in con.execute(f"PRAGMA table_info({t})")]
        for r in con.execute(f"SELECT * FROM {t}"):
            blob = json.dumps([str(x) for x in r])
            if "Adm004o-Secret" in blob or "smtp_password" in blob or "use_new_activity_wizard" in blob:
                hits.append(t)
    print("secret hits", hits)
    # audit rows
    for t in tables:
        if "audit" in t:
            rows = list(con.execute(f"SELECT * FROM {t} LIMIT 4"))
            print(t, len(rows), [d[0] for d in con.execute(f"SELECT * FROM {t} LIMIT 1").description])
finally:
    rt.close()
