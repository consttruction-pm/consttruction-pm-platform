"""TOOLS-003 served HTTP witness — Tools > Launching External Applications (Help v26 Ch. 11).

Boots the real preview runtime over loopback HTTP on a scratch SQLite database and drives the
dictionary exactly as the WP shell's client modules do, recording the served answer for each
clause of matrix row 113. Help citations are the v26 corpus line numbers of the chapter.

  Chapter 11's "Launching External Applications" (22973) is the Tools menu path this row names, and
  its tag table gives seven tags in Help's own spelling -- <Menu_Name> 23042, <APIApplication>
  23043-23044, <Application> 23046, <EnableIfNoProjects> 23048-23049, <Parameters> 23064,
  <VisibleInMenu> 23092-23093, <Working_Dir> 23094-23096
  (whole table 22973-22996, printed pp. 1-3 of 31)
        -> the routes are composed in the served runtime, and a stored row answers those tags
           back with Help's own Y/N spelling, so nothing between the window and the dictionary
           renames a tag or invents an eighth field;
  "Each node must have a unique name" (22999)
        -> a second row with the same name is refused NAME_NOT_UNIQUE and the register keeps one
           row; a name that would address a route segment is refused before any write;
  "Possible values are Y" / "and N." (23044-23045, one table sentence wrapped across two lines)
        -> every flag is served as Y/N and a third value is refused;
  "Required. Specifies whether the application should show in the tools menu even if there are no
  projects open." (23048-23049) with "If you specify the $PROJECT_CODES or $PROJECT_IDS parameters,
  the menu item will be disabled on the Tools menu when you do not have any projects open"
  (23089-23091)
        -> /menu answers enabled/disabled_reason for the same row under two open_projects
           selections, and EnableIfNoProjects=Y cannot rescue a project-bound entry;
  "<VisibleInMenu>" (23092), "Required. Specifies whether the menu item should be visible in the
  Tools menu. Possible values are Y and N." (23092-23093); Help's own examples carry the tag at Y
  (22994, 23017, 23025)
        -> the row leaves /menu, stays in the register, and its launch is refused NOT_VISIBLE;
  the resolved command line, under owner decision D1
        -> /resolve substitutes only the tokens this deployment holds, keeps $AESPASSWORD as the
           token, names $CURRENT_DBNAME as unresolved, and states execution = "not_performed"
           with reason EXTERNAL_APPLICATION_SPAWN_IS_OWNER_DECISION_D1;
  Admin > Security Profiles' two boxes: "Administer Global External Applications option" with
  "Determines whether the profile will enable users to create, modify, and remove entries in the
  list of global external applications in P6 Professional." (26202-26204, printed page 31 of 49)
  and "Administer Project External Applications option" with "Determines whether the profile will
  enable users to modify entries in the External Applications feature in P6 Professional."
  (26415-26416, printed page 35 of 49)
        -> with no profile holding either box every write verb is refused
           EXTERNAL_APPLICATION_PRIVILEGE_DENIED while the reads stay open, and the same write is
           refused again once the box is taken away.

Usage:
    py -3 tools003-served-witness.py [--port 4198] [--database <sqlite>] [--out <json>] [--keep]

The script starts and stops its own preview server, only ever talks to 127.0.0.1, signs in
through the preview's own demo role picker, and writes to a scratch database.

Entitlement note, stated rather than hidden: the preview login offers demo personas and no
directory-account password login, and Admin > Users mints its own ``usr-…`` ids, so the served
window cannot attach a profile to the persona this witness signs in as. The box is therefore
opened for that persona with :meth:`SecurityProfileStore.assign_profile` — the same store call
the served ``PATCH /administration/users/<id>/profiles`` route makes, and that route's own
behaviour is proved below for a directory account — writing one ``user_security_profiles`` row.
Every consequence of that row, including the Ch. 14 refusal and its reversal, is read over HTTP.
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from http.cookies import SimpleCookie
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
BASE = "http://127.0.0.1"
PYTHON = sys.executable
GLOBAL_BOX = "global.administer_global_external_applications"
PROJECT_BOX = "project.administer_project_external_applications"
SUPERUSER_PROFILE = "sp-global-admin-superuser"
PORTFOLIO_PROFILE = "sp-portfolio-manager"
READ_ONLY_PROFILE = "sp-global-read-only"
NO_OPEN_REASON = "EXTERNAL_APPLICATION_NO_OPEN_PROJECT"
NOT_VISIBLE_REASON = "EXTERNAL_APPLICATION_NOT_VISIBLE"
D1_REASON = "EXTERNAL_APPLICATION_SPAWN_IS_OWNER_DECISION_D1"
DENIED_CODE = "EXTERNAL_APPLICATION_PRIVILEGE_DENIED"


class _StopRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, newurl=None, *args, **kwargs):  # type: ignore[no-untyped-def]
        return None


OPENER = urllib.request.build_opener(_StopRedirects())


def call(port: int, method: str, path: str, *, jar: dict[str, str], body=None, headers=None, form=None):
    """One loopback request on its own cookie jar."""

    data = None
    send = {"Accept": "application/json"}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        send["Content-Type"] = "application/json"
    elif form is not None:
        data = urllib.parse.urlencode(form).encode("utf-8")
        send["Content-Type"] = "application/x-www-form-urlencoded"
    send.update(headers or {})
    if jar:
        send["Cookie"] = "; ".join(f"{k}={v}" for k, v in jar.items())
    request = urllib.request.Request(f"{BASE}:{port}{path}", data=data, headers=send, method=method)
    try:
        with OPENER.open(request) as response:
            raw, status, out_headers = response.read(), response.status, response.headers
    except urllib.error.HTTPError as exc:
        raw, status, out_headers = exc.read(), exc.code, exc.headers
    set_cookie = out_headers.get("Set-Cookie")
    if set_cookie:
        for key, morsel in SimpleCookie(set_cookie).items():
            if morsel.value:
                jar[key] = morsel.value
            else:
                jar.pop(key, None)
    text = raw.decode("utf-8", "replace")
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        parsed = None
    return status, parsed, text


def _tested_code_sha() -> str | None:
    try:
        return subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True, text=True, check=True
        ).stdout.strip() or None
    except Exception:
        return None


def _boot(port: int, database: Path, log_path: Path) -> tuple[subprocess.Popen, float]:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO / "src") + os.pathsep + env.get("PYTHONPATH", "")
    log = log_path.open("wb")
    process = subprocess.Popen(
        [PYTHON, "-m", "construction_pm.preview", "--database", str(database), "--port", str(port)],
        cwd=str(REPO),
        env=env,
        stdout=log,
        stderr=subprocess.STDOUT,
    )
    started = time.monotonic()
    while time.monotonic() - started < 90:
        try:
            with urllib.request.urlopen(f"{BASE}:{port}/preview/health", timeout=2) as response:
                if response.status == 200:
                    return process, round(time.monotonic() - started, 1)
        except Exception:
            time.sleep(0.4)
    raise RuntimeError("preview server never became ready")


def _set_persona_profile(database: Path, user_id: str, profile_id: str | None) -> None:
    """One ``user_security_profiles`` row for the signed-in persona, through the product's store."""

    from construction_pm.preview.storage import PREVIEW_TENANT_ID
    from construction_pm.security_profiles import SecurityProfileStore

    connection = sqlite3.connect(database, timeout=20, isolation_level=None)
    try:
        store = SecurityProfileStore(connection, dialect="sqlite")
        when = datetime.now(timezone.utc).isoformat(timespec="seconds")
        if profile_id is None:
            store.unassign_profile(
                tenant_id=PREVIEW_TENANT_ID, user_id=user_id, scope="global",
                project_id="", obs_id="",
            )
            return
        store.assign_profile(
            tenant_id=PREVIEW_TENANT_ID, user_id=user_id, scope="global", project_id="",
            profile_id=profile_id, actor_id="tools003-witness", when=when, obs_id="",
        )
    finally:
        connection.close()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=4198)
    parser.add_argument("--database", type=Path, default=None)
    parser.add_argument("--out", type=Path, default=Path(__file__).with_name("tools003-served.json"))
    parser.add_argument("--keep", action="store_true")
    args = parser.parse_args()

    scratch = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "cubi-gates"
    scratch.mkdir(parents=True, exist_ok=True)
    database = args.database or scratch / "tools003-witness.sqlite3"
    for suffix in ("", "-wal", "-shm"):
        candidate = Path(str(database) + suffix)
        if candidate.exists():
            candidate.unlink()

    steps: list[dict[str, object]] = []
    findings: list[dict[str, object]] = []
    failures: list[str] = []
    started_at = datetime.now(timezone.utc)

    def step(name: str, passed: bool, detail: dict[str, object]) -> bool:
        ok = bool(passed)
        steps.append({"step": name, "pass": ok, **detail})
        print(("PASS " if ok else "FAIL ") + name + " :: " + json.dumps(detail, ensure_ascii=False)[:420])
        if not ok:
            failures.append(name)
        return ok

    def finding(name: str, detail: dict[str, object]) -> None:
        findings.append({"finding": name, **detail})
        print("FINDING " + name + " :: " + json.dumps(detail, ensure_ascii=False)[:420])

    process, ready_seconds = _boot(args.port, database, scratch / "tools003-preview-boot.txt")
    print(f"started_utc={started_at.isoformat()} server_ready_after_s={ready_seconds} port={args.port} database={database}")
    try:
        code = _run(args.port, database, step, finding, ready_seconds)
    finally:
        if not args.keep:
            process.terminate()
            try:
                process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                process.kill()
    _finish(args, database, steps, findings, failures, started_at, ready_seconds)
    return code


def _run(port: int, database: Path, step, finding, ready_seconds: float) -> int:
    quote = urllib.parse.quote
    admin: dict[str, str] = {}

    status, _, _ = call(port, "POST", "/login", jar=admin, form={"role": "admin"})
    if not step("login-as-admin", status == 303 and "cp_session" in admin, {"status": status, "server_ready_after_s": ready_seconds}):
        return 1

    projects = [item["project_id"] for item in ((call(port, "GET", "/api/projects", jar=admin)[1] or {}).get("projects") or [])]
    project_id = "preview-rps-01" if "preview-rps-01" in projects else (projects[0] if projects else None)
    user_id = str((call(port, "GET", "/api/session", jar=admin)[1] or {}).get("user_id") or "preview-admin")
    if not step("project-under-test", project_id is not None, {"project_id": project_id, "signed_in_as": user_id, "visible_projects": len(projects)}):
        return 1
    root = f"/api/projects/{quote(str(project_id))}/external-applications"
    admin_root = f"/api/projects/{quote(str(project_id))}/administration"

    def entry(name: str, **extra) -> dict[str, object]:
        body: dict[str, object] = {
            "entry_name": name,
            "menu_name": f"TOOLS003 {name} label",
            "api_application": "N",
            "application": "C:\\Program Files\\p6\\p6report.exe",
            "working_dir": "C:\\p6",
            "parameters": '/user="$USER"',
            "enable_if_no_projects": "Y",
            "visible_in_menu": "Y",
            "sort_order": 10,
        }
        body.update(extra)
        return body

    def register(scope_path: str = "") -> list[dict[str, object]]:
        return ((call(port, "GET", root + scope_path, jar=admin)[1] or {}).get("applications") or [])

    def menu_items(query: str = "") -> list[dict[str, object]]:
        return ((call(port, "GET", f"{root}/menu{query}", jar=admin)[1] or {}).get("items") or [])

    # ------------------------------------------------ A. the routes and the closed Ch. 14 box
    status_list, listed, _ = call(port, "GET", root, jar=admin)
    status_menu, menu, _ = call(port, "GET", root + "/menu", jar=admin)
    if not step(
        "routes-composed-in-the-served-runtime",
        status_list == 200 and isinstance(listed, dict) and listed.get("contract_version") == "1.0"
        and isinstance(listed.get("applications"), list) and status_menu == 200
        and isinstance(menu, dict) and isinstance(menu.get("items"), list),
        {"list": status_list, "menu": status_menu, "codes": [(listed or {}).get("code"), (menu or {}).get("code")]},
    ):
        return 1

    for label, path in (("global", root), ("project", root + "/project")):
        status, body, _ = call(port, "POST", path, jar=admin, body=entry(f"witness-{label}-denied"))
        if not step(f"write-refused-without-the-{label}-box",
                    status == 403 and (body or {}).get("code") == DENIED_CODE,
                    {"status": status, "code": (body or {}).get("code")}):
            return 1
    step("refusals-wrote-nothing-and-the-reads-stayed-open",
         register() == [] and register("/project") == [] and menu_items() == [],
         {"global_rows": len(register()), "project_rows": len(register("/project")), "menu_rows": len(menu_items())})

    bundle_status, _, bundle_text = call(port, "GET", "/dist/web/src/main.js", jar=admin)
    window_status, _, window_text = call(
        port, "GET", "/dist/web/src/workspace-external-application-launch.js", jar=admin)
    css_status, _, css_text = call(port, "GET", "/styles.css", jar=admin)
    step("served-bundle-and-stylesheet-carry-the-window",
         bundle_status == 200 and "workspace-external-application-launch.js" in bundle_text
         and "loadExternalApplicationMenu" in bundle_text
         and window_status == 200 and "cp-external-application-facts" in window_text
         and css_status == 200 and "cp-external-application-facts" in css_text
         and "cp-external-application-notice" in css_text and "cp-external-application-cmd" in css_text,
         {"bundle": bundle_status, "bundle_bytes": len(bundle_text), "window_module": window_status,
          "styles": css_status,
          "bundle_markers": [m for m in ("workspace-external-application-launch.js", "loadExternalApplicationMenu",
                                         "mountWorkspaceExternalApplicationLaunchDialog") if m in bundle_text],
          "css_markers": [m for m in ("cp-external-application-facts", "cp-external-application-notice",
                                      "cp-external-application-cmd", "cp-modal-register") if m in css_text]})

    # ------------------------------------------------ B. the box open, the dictionary's whole life
    _set_persona_profile(database, user_id, SUPERUSER_PROFILE)
    status_eff, effective, _ = call(port, "GET", f"{admin_root}/security/effective", jar=admin)
    granted = ((effective or {}).get("effective_privileges") or {})
    if not step("the-global-box-opened-for-the-session",
                status_eff == 200 and GLOBAL_BOX in (granted.get("global") or []),
                {"status": status_eff, "global_privileges": len(granted.get("global") or []),
                 "global_box": GLOBAL_BOX in (granted.get("global") or []),
                 "project_box": PROJECT_BOX in (granted.get("project") or [])}):
        _set_persona_profile(database, user_id, None)
        return 1

    stamp = datetime.now(timezone.utc).strftime("%H%M%S")
    name_main = f"witness-main-{stamp}"
    name_hidden = f"witness-hidden-{stamp}"
    name_tokens = f"witness-tokens-{stamp}"
    name_project = f"witness-project-{stamp}"
    key_main = f"tools003-main-{stamp}"

    status, created, _ = call(port, "POST", root, jar=admin, body=entry(name_main, sort_order=10),
                              headers={"Idempotency-Key": key_main})
    if not step("create-answers-helps-tags-in-helps-spelling",
                status == 200 and (created or {}).get("revision") == 1 and (created or {}).get("scope") == "global"
                and (created or {}).get("project_id") in ("", None)
                and (created or {}).get("api_application") == "N"
                and (created or {}).get("enable_if_no_projects") == "Y"
                and (created or {}).get("visible_in_menu") == "Y"
                and (created or {}).get("application") == "C:\\Program Files\\p6\\p6report.exe"
                and (created or {}).get("working_dir") == "C:\\p6"
                and (created or {}).get("parameters") == '/user="$USER"',
                {"status": status, "code": (created or {}).get("code"), "revision": (created or {}).get("revision"),
                 "keys": sorted((created or {}).keys()) if isinstance(created, dict) else None}):
        return 1

    status, proj, _ = call(port, "POST", root + "/project", jar=admin,
                           body=entry(name_project, sort_order=5, menu_name="TOOLS003 project row"),
                           headers={"Idempotency-Key": f"tools003-project-{stamp}"})
    step("project-scope-row-lives-on-its-own-path",
         status == 200 and (proj or {}).get("scope") == "project" and (proj or {}).get("project_id") == project_id
         and len(register()) == 1,
         {"status": status, "code": (proj or {}).get("code"), "scope": (proj or {}).get("scope"),
          "project_rows": len(register("/project")), "global_rows": len(register())})

    status, dupe, _ = call(port, "POST", root, jar=admin, body=entry(name_main, menu_name="other"),
                           headers={"Idempotency-Key": f"tools003-dupe-{stamp}"})
    step("unique-name-is-enforced-and-adds-no-row",
         status == 409 and (dupe or {}).get("code") == "EXTERNAL_APPLICATION_NAME_NOT_UNIQUE" and len(register()) == 1,
         {"status": status, "code": (dupe or {}).get("code"), "rows": len(register())})

    status, reserved, _ = call(port, "POST", root, jar=admin, body=entry("menu"),
                               headers={"Idempotency-Key": f"tools003-reserved-{stamp}"})
    step("reserved-entry-name-is-refused-before-the-write",
         status in {400, 409} and "RESERVED" in str((reserved or {}).get("code")) and len(register()) == 1,
         {"status": status, "code": (reserved or {}).get("code"), "rows": len(register())})

    status, replay, _ = call(port, "POST", root, jar=admin, body=entry(name_main, sort_order=10),
                             headers={"Idempotency-Key": key_main})
    step("replayed-key-adds-no-row", status in {200, 409} and len(register()) == 1,
         {"status": status, "code": (replay or {}).get("code"), "revision": (replay or {}).get("revision"), "rows": len(register())})
    status, reuse, _ = call(port, "POST", root, jar=admin, body=entry(name_main, menu_name="changed"),
                            headers={"Idempotency-Key": key_main})
    step("same-key-changed-body-is-a-reuse",
         status == 409 and (reuse or {}).get("code") == "EXTERNAL_APPLICATION_IDEMPOTENCY_KEY_REUSE",
         {"status": status, "code": (reuse or {}).get("code")})

    call(port, "POST", root, jar=admin, body=entry(name_hidden, sort_order=20, visible_in_menu="N"),
         headers={"Idempotency-Key": f"tools003-hidden-{stamp}"})
    call(port, "POST", root, jar=admin,
         body=entry(name_tokens, sort_order=30,
                    parameters='/user=$USER /ids="$PROJECT_IDS" /codes=$PROJECT_CODES /lang=$LANGUAGE /country=$COUNTRY /pw=$AESPASSWORD /db=$CURRENT_DBNAME'),
         headers={"Idempotency-Key": f"tools003-tokens-{stamp}"})
    step("register-lists-every-row-including-the-hidden-one",
         sorted(row.get("entry_name") for row in register()) == sorted([name_main, name_hidden, name_tokens]),
         {"rows": sorted(row.get("entry_name") for row in register())})
    visible = [row.get("entry_name") for row in
               ((call(port, "GET", f"{root}?visible=true", jar=admin)[1] or {}).get("applications") or [])]
    paged = [row.get("entry_name") for row in
             ((call(port, "GET", f"{root}?limit=2", jar=admin)[1] or {}).get("applications") or [])]
    step("registers-visible-and-limit-filters-reach-the-route",
         set(visible) == {name_main, name_tokens} and len(paged) == 2
         and set(paged).issubset({name_main, name_hidden, name_tokens}),
         {"visible": visible, "limit_2": paged, "unfiltered": len(register())})

    items = menu_items(f"?open_projects={quote(str(project_id))}")
    order = [item.get("entry_name") for item in items]
    by_name = {item.get("entry_name"): item for item in items}
    step("menu-concatenates-global-then-project-in-sort-order",
         order == [name_main, name_tokens, name_project],
         {"order": order, "scopes": [item.get("scope") for item in items]})
    stored_labels = {row.get("entry_name"): row.get("menu_name")
                     for row in register() + register("/project")}
    step("menu-row-carries-the-stored-label-in-both-languages",
         all(item.get("label_en") == item.get("label_fa") == stored_labels.get(item.get("entry_name")) for item in items)
         and isinstance(by_name.get(name_main, {}).get("api_application"), bool)
         and by_name.get(name_main, {}).get("label_en") == f"TOOLS003 {name_main} label"
         and by_name.get(name_hidden) is None,
         {"labels": {k: (v.get("label_en"), v.get("label_fa")) for k, v in by_name.items()},
          "stored": {k: stored_labels.get(k) for k in by_name},
          "api_application": {k: v.get("api_application") for k, v in by_name.items()},
          "hidden_present": name_hidden in by_name})
    step("visible-in-menu-n-leaves-the-menu-and-stays-in-the-register",
         name_hidden not in order and name_hidden in [row.get("entry_name") for row in register()],
         {"menu": order, "register": [row.get("entry_name") for row in register()]})

    items_none = {item.get("entry_name"): item for item in menu_items("?open_projects=")}
    step("helps-disable-rules-are-the-servers-answer",
         (items_none.get(name_tokens) or {}).get("enabled") is False
         and (items_none.get(name_tokens) or {}).get("disabled_reason") == NO_OPEN_REASON
         and (items_none.get(name_main) or {}).get("enabled") is True
         and (items_none.get(name_main) or {}).get("disabled_reason") == "",
         {"tokens": {k: (items_none.get(name_tokens) or {}).get(k) for k in ("enabled", "disabled_reason")},
          "main": {k: (items_none.get(name_main) or {}).get(k) for k in ("enabled", "disabled_reason")},
          "project": {k: (items_none.get(name_project) or {}).get(k) for k in ("enabled", "disabled_reason")}})

    status, resolve_none, _ = call(port, "GET", f"{root}/{quote(name_tokens)}/resolve?open_projects=", jar=admin)
    step("project-bound-entry-cannot-launch-with-nothing-open",
         status == 400 and (resolve_none or {}).get("code") == NO_OPEN_REASON,
         {"status": status, "code": (resolve_none or {}).get("code")})
    status, resolve_hidden, _ = call(port, "GET", f"{root}/{quote(name_hidden)}/resolve?open_projects={quote(str(project_id))}", jar=admin)
    step("hidden-entry-cannot-be-launched-by-name",
         status == 400 and (resolve_hidden or {}).get("code") == NOT_VISIBLE_REASON,
         {"status": status, "code": (resolve_hidden or {}).get("code")})

    status, resolved, raw = call(
        port, "GET",
        f"{root}/{quote(name_tokens)}/resolve?open_projects={quote(str(project_id))}"
        f"&selected_project={quote(str(project_id))}&project_codes=TOOLS003-CODE&language=fa&country=IR",
        jar=admin,
    )
    body = resolved or {}
    step("resolve-substitutes-holds-and-withholds-what-help-says",
         status == 200 and body.get("execution") == "not_performed" and body.get("execution_reason") == D1_REASON
         and (body.get("substituted") or {}).get("$USER") == user_id
         and (body.get("substituted") or {}).get("$PROJECT_IDS") == project_id
         and (body.get("substituted") or {}).get("$PROJECT_CODES") == "TOOLS003-CODE"
         and (body.get("substituted") or {}).get("$LANGUAGE") == "fa"
         and (body.get("substituted") or {}).get("$COUNTRY") == "IR"
         and (body.get("withheld") or []) == ["$AESPASSWORD"]
         and (body.get("unresolved") or []) == ["$CURRENT_DBNAME"]
         and "/pw=$AESPASSWORD" in str(body.get("resolved_parameters"))
         and "$CURRENT_DBNAME" in str(body.get("resolved_parameters"))
         and "/user=" + user_id in str(body.get("resolved_parameters")),
         {"status": status, "code": body.get("code"), "execution": body.get("execution"),
          "execution_reason": body.get("execution_reason"), "substituted": body.get("substituted"),
          "withheld": body.get("withheld"), "unresolved": body.get("unresolved"),
          "resolved_parameters": body.get("resolved_parameters")})
    step("the-served-payload-claims-no-process-ran",
         body.get("execution") == "not_performed"
         and not any(word in str(body).lower() for word in ("spawned", '"started"', "is running")),
         {"keys": sorted(body.keys()), "execution": body.get("execution")})

    status, edited, _ = call(port, "PATCH", f"{root}/{quote(name_main)}", jar=admin,
                             body={"menu_name": "TOOLS003 renamed", "expected_revision": 1})
    step("guarded-update-bumps-the-revision",
         status == 200 and (edited or {}).get("revision") == 2 and (edited or {}).get("menu_name") == "TOOLS003 renamed",
         {"status": status, "code": (edited or {}).get("code"), "revision": (edited or {}).get("revision")})
    status, stale, _ = call(port, "PATCH", f"{root}/{quote(name_main)}", jar=admin,
                            body={"menu_name": "TOOLS003 stale", "expected_revision": 1})
    status_read, read_back, _ = call(port, "GET", f"{root}/{quote(name_main)}", jar=admin)
    step("stale-revision-conflicts-and-writes-nothing",
         status == 409 and (stale or {}).get("code") == "EXTERNAL_APPLICATION_REVISION_CONFLICT"
         and (read_back or {}).get("menu_name") == "TOOLS003 renamed" and (read_back or {}).get("revision") == 2,
         {"status": status, "code": (stale or {}).get("code"), "stored_menu_name": (read_back or {}).get("menu_name"),
          "stored_revision": (read_back or {}).get("revision")})

    status, history, _ = call(port, "GET", f"{root}/{quote(name_main)}/history", jar=admin)
    events = (history or {}).get("events") or []
    step("history-tracks-each-write-with-an-actor",
         status == 200 and [event.get("event_type") for event in events] == ["created", "updated"]
         and all(event.get("actor_id") == user_id for event in events)
         and [event.get("revision") for event in events] == [1, 2],
         {"status": status, "events": [(e.get("event_type"), e.get("revision"), e.get("actor_id")) for e in events]})

    status, bad_delete, _ = call(port, "DELETE", f"{root}/{quote(name_hidden)}?expected_revision=99", jar=admin)
    step("delete-without-the-row-s-revision-conflicts-and-keeps-it",
         status == 409 and (bad_delete or {}).get("code") == "EXTERNAL_APPLICATION_REVISION_CONFLICT"
         and name_hidden in [row.get("entry_name") for row in register()],
         {"status": status, "code": (bad_delete or {}).get("code"),
          "register": [row.get("entry_name") for row in register()]})
    status, deleted, _ = call(port, "DELETE", f"{root}/{quote(name_hidden)}?expected_revision=1", jar=admin)
    menu_after = [item.get("entry_name") for item in menu_items(f"?open_projects={quote(str(project_id))}")]
    register_after = [row.get("entry_name") for row in register()]
    status_hist, hist_after, _ = call(port, "GET", f"{root}/{quote(name_hidden)}/history", jar=admin)
    step("guarded-delete-removes-the-row-from-both-reads",
         status == 200 and (deleted or {}).get("deleted") is True
         and name_hidden not in register_after and name_hidden not in menu_after,
         {"deleted_status": status, "deleted_body": deleted, "register": register_after, "menu": menu_after})
    step("the-history-read-of-a-deleted-row-is-gone",
         status_hist == 404 and (hist_after or {}).get("code") == "EXTERNAL_APPLICATION_NOT_FOUND",
         {"history_status": status_hist, "history_code": (hist_after or {}).get("code")})

    status, flagged, _ = call(port, "POST", root, jar=admin, body=entry(f"witness-badflag-{stamp}", visible_in_menu="maybe"),
                              headers={"Idempotency-Key": f"tools003-badflag-{stamp}"})
    step("a-third-flag-value-is-refused", status == 400 and "VISIBLE_IN_MENU" in str((flagged or {}).get("code")),
         {"status": status, "code": (flagged or {}).get("code")})

    # ------------------------------------------------ C. the box taken away again
    _set_persona_profile(database, user_id, READ_ONLY_PROFILE)
    # Two honest layers refuse the same write: the service's own check when the session carries no
    # profile at all (the legacy bridge is still live), and the route gate's PRIVILEGE_DENIED once a
    # global profile is assigned. Neither may be reported as the other.
    status, closed_again, _ = call(port, "POST", root, jar=admin, body=entry(f"witness-after-{stamp}"),
                                   headers={"Idempotency-Key": f"tools003-after-{stamp}"})
    step("taking-the-box-away-refuses-the-write-again",
         status == 403 and (closed_again or {}).get("code") in {DENIED_CODE, "PRIVILEGE_DENIED"},
         {"status": status, "code": (closed_again or {}).get("code"),
          "denial_layer": ("route gate" if (closed_again or {}).get("code") == "PRIVILEGE_DENIED"
                           else "external-application service")})
    step("a-profile-that-may-not-administer-still-reads-the-dictionary",
         call(port, "GET", root, jar=admin)[0] == 200 and len(register()) == 2 and menu_items() != [],
         {"global_rows": len(register()), "menu_rows": len(menu_items())})
    finding("read-only-returns-the-session-to-no-grants", {"global_privileges_after_read_only": len((((call(port, "GET", f"{admin_root}/security/effective", jar=admin)[1] or {}).get("effective_privileges") or {}).get("global") or []))})
    _set_persona_profile(database, user_id, None)

    # ------------------------------------------------ D. the administrator's own window
    status, made_user, _ = call(port, "POST", f"{admin_root}/users", jar=admin,
                                body={"login_name": f"tools003w{stamp}", "personal_name": "TOOLS-003 witness",
                                      "password": "Cubi!Witness2026", "password_confirm": "Cubi!Witness2026",
                                      "email": "witness@example.invalid", "modules": ["engineering"]})
    directory = [row for row in (((call(port, "GET", f"{admin_root}/users", jar=admin)[1] or {}).get("users") or []))]
    made_rows = [row for row in directory if row.get("login_name") == f"tools003w{stamp}"]
    new_user_id = str((made_rows[0] if made_rows else {}).get("user_id")
                      or (made_user or {}).get("user_id") or "")
    step("directory-account-created-through-the-served-window",
         status in {200, 201} and new_user_id.startswith("usr-"),
         {"status": status, "code": (made_user or {}).get("code"), "user_id": new_user_id,
          "create_response_keys": sorted((made_user or {}).keys()) if isinstance(made_user, dict) else None,
          "directory_rows_for_login": len(made_rows)})

    status_assign, assigned_row, _ = call(port, "PATCH", f"{admin_root}/users/{quote(new_user_id)}/profiles", jar=admin,
                                          body={"scope": "global", "profile_id": PORTFOLIO_PROFILE})
    rows = [row for row in (((call(port, "GET", f"{admin_root}/users", jar=admin)[1] or {}).get("users") or []))
            if row.get("login_name") == f"tools003w{stamp}"]
    step("the-ch-14-box-is-an-administrators-served-write",
         status_assign == 200 and len(rows) == 1 and rows[0].get("global_profile_id") == PORTFOLIO_PROFILE,
         {"assign": status_assign, "code": (assigned_row or {}).get("code"),
          "directory_rows": len(rows), "row_profile": rows[0].get("global_profile_id") if rows else None,
          "profile_holds_box": PORTFOLIO_PROFILE})

    status_su, superuser_refused, _ = call(port, "POST", f"{admin_root}/users", jar=admin,
                                           body={"login_name": f"tools003s{stamp}", "personal_name": "TOOLS-003 witness su",
                                                 "password": "Cubi!Witness2026", "password_confirm": "Cubi!Witness2026",
                                                 "email": "su@example.invalid", "global_profile_id": SUPERUSER_PROFILE,
                                                 "modules": ["engineering"]})
    leaked = [row for row in (((call(port, "GET", f"{admin_root}/users", jar=admin)[1] or {}).get("users") or []))
              if row.get("login_name") == f"tools003s{stamp}"]
    step("only-the-platform-owner-may-be-handed-the-superuser-profile",
         status_su == 403 and (superuser_refused or {}).get("code") == "SUPERUSER_PROFILE_REQUIRES_OWNER",
         {"status": status_su, "code": (superuser_refused or {}).get("code"), "profile": SUPERUSER_PROFILE})
    if leaked:
        finding("refused-superuser-create-left-a-directory-row",
                {"login_name": f"tools003s{stamp}", "leftover_user_ids": [row.get("user_id") for row in leaked],
                 "leftover_profile": [row.get("global_profile_id") for row in leaked],
                 "reading": "Admin > Users refuses the assignment with SUPERUSER_PROFILE_REQUIRES_OWNER after the "
                            "row is inserted, and the insert is not rolled back, so a refused privileged write "
                            "leaves an account behind. Out of TOOLS-003's scope: recorded for the owner.",
                 "file": "src/construction_pm/security_profiles.py:1535 and the create_user call chain"})
    return 0


def _finish(args, database: Path, steps, findings, failures, started_at, ready_seconds) -> None:
    payload = {
        "witness": "tools-003-served",
        "unit": "TOOLS-003",
        "matrix_row": 113,
        "help_chapter": "v26 Ch. 11 (22973-23101) + Ch. 14 boxes (26202, 26415)",
        "port": args.port,
        "database": str(database),
        "tested_code_sha": _tested_code_sha(),
        "started_utc": started_at.isoformat(),
        "server_ready_after_s": ready_seconds,
        "ran_at": datetime.now(timezone.utc).isoformat(),
        "steps": steps,
        "findings": findings,
        "failures": failures,
        "passed": len(steps) - len(failures),
        "total": len(steps),
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nTOOLS003_SERVED_SUMMARY checks={payload['total']} passed={payload['passed']} failed={len(failures)}")
    print(f"wrote {out}")


if __name__ == "__main__":
    raise SystemExit(main())
