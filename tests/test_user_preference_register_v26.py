"""ADM-004o: the three User Preferences tabs this unit landed have no server-side home, by design.

Authority, quoted from the guides archived in this repository and read from the chunk whose own
footer prints the page - not from a chunk index:

* ``docs/reference/help/user-guide-v26/pages.txt``, ch. 3 "Setting User Preferences", lines
  2223-2249 ``Enter email settings``: "Click the email tab. Select the mail protocol for your email
  system. In the Profile Name field, type the profile name, login, or username … Click Password,
  then type the password … Type the SMTP Port number."
* the same chapter's lines 2254-2260 ``Set wizard options``: "To use the New Resource wizard, mark
  the Use New Resource Wizard checkbox. To use the New Activity wizard, mark the Use New Activity
  Wizard checkbox."
* and lines 2330-2343 ``Set startup options``: "In the Startup Window section, select the window to
  display each time you start the module. Mark the Show the Issue Navigator Dialog at Startup
  checkbox."
* ``docs/reference/help/engineering-v26/pages.txt`` line 30948, which makes the port a requirement
  ("SMTP Port … is mandatory"), and :30946-30947, which limits the Security list to "SSL, TLS, or no
  security protocol".

The client half of those three procedures is ``apps/web/src/workspace-user-preferences.ts``: a
per-account register held in the browser under the signed-in user's id. It is deliberately *not* a
server row. CUBI keys Admin Preferences on ``(tenant_id, project_id)`` - the table is created at
``src/construction_pm/administration_persistence.py:1916`` - with one reserved application-wide row
(ADM-004n), and the only ``(tenant, user)`` table in the product,
``enterprise_dashboard_display_preferences``, holds dashboard visibility and ordering with a
foreign key onto ``enterprise_dashboards``, so there is nowhere a mail profile could be put without
inventing a second register or dressing an enterprise setting up as a personal one.

What this file proves is the negative half of that design, asked of the served surface rather than
read off a document:

1. no route of this deployment accepts a per-user preference at all;
2. the two preference routes that do exist refuse ADM-004o's keys - the application row by name, the
   project row by storing nothing behind them - so a user's mail server, wizard box or startup
   window cannot land in a row that bounds accounts that never chose it;
3. nothing these tabs can make the product do leaves a credential-shaped key, or the value typed
   into one, in any of the preview's 164 tables - the audit trail included;
4. the Email button on the consent tab still records instead of delivering;
5. the client's register declares no password field and the E-mail panel omits the Password control
   rather than rendering it empty, which is the rule this unit is not allowed to break.

Every scenario runs over the served preview routes on a fresh sqlite file, the way
``tests/test_admin_application_preferences_v26.py`` does: no product module is imported by name to
short-circuit a route, and each refusal is asked of the HTTP surface that a dialog would ask it of.
"""

from __future__ import annotations

import io
import json
import re
import tempfile
from pathlib import Path

import pytest

from construction_pm.administration_api import APPLICATION_PREFERENCE_FIELDS
from construction_pm.administration_persistence import CONSENT_STATUS_UNRESPONDED
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import DEMO_USERS_BY_ROLE

ROOT = Path(__file__).resolve().parents[1]
CLIENT = ROOT / "apps" / "web" / "src"

PROJECT = "preview-rps-01"
BASE = f"/api/projects/{PROJECT}/administration"
PREFERENCES = f"{BASE}/preferences"
APPLICATION = f"{BASE}/application-preferences"
PREFERENCES_TABLE = "project_administration_preferences"

#: The columns the shipped table is built with (``administration_persistence.py:1916-1944``). A
#: twenty-fifth column would be the shape a mail profile arrives as, which is why the set is pinned
#: whole rather than searched for a likely name.
SHIPPED_COLUMNS = {
    "tenant_id", "project_id", "currency", "unit_of_measure", "date_display", "decimal_places",
    "fiscal_year_start_month", "wbs_category_name", "view_currency", "password_policy_enabled",
    "code_separator", "week_start_day", "default_activity_duration", "invalid_document_types",
    "exception_sites", "id_lengths", "data_limits", "time_periods", "online_help_url",
    "online_help_f1_enabled", "industry_type", "summarize_periods", "earned_value", "revision",
    "updated_at", "updated_by",
}

#: A value that is unmistakably a credential and unmistakably this test's. If it turns up anywhere in
#: the database, the leak is not a judgement call about what counts as secret-shaped.
SENTINEL = "Adm004o-Sentinel-4242"

#: The names ADM-004o's register writes, in the flat spelling a future server field would use as
#: well as in the dotted spelling the dialog posts. The refusal is about the concept, not one syntax.
PER_USER_FIELDS = [
    "use_new_resource_wizard", "use_new_activity_wizard",
    "userPrefs.assistance.useNewResourceWizard", "userPrefs.assistance.useNewActivityWizard",
    "startup_window", "userPrefs.application.startupWindow",
    "show_welcome_at_startup", "show_issue_navigator_at_startup",
    "mail_protocol", "mail_profile_name", "mail_smtp_host", "mail_smtp_port", "mail_security",
    "mail_user_name", "mail_return_address",
    "password", "mail_password", "smtp_password", "userPrefs.mail.password",
]


# -------------------------------------------------------------------------------------------- requests


def _request(app, method: str, path: str, *, body: dict | None = None, cookie: str | None = None):
    raw = b"" if body is None else json.dumps(body).encode()
    route, marker, query = path.partition("?")
    environ: dict[str, object] = {
        "REQUEST_METHOD": method,
        "PATH_INFO": route,
        "QUERY_STRING": query,
        "CONTENT_LENGTH": str(len(raw)),
        "wsgi.input": io.BytesIO(raw),
        # The composed app reads these before it routes; a partial environ fails inside the session
        # middleware rather than at the route, which would read as a routing result.
        "SERVER_NAME": "localhost",
        "SERVER_PORT": "80",
        "SERVER_PROTOCOL": "HTTP/1.1",
        "SCRIPT_NAME": "",
        "wsgi.url_scheme": "http",
    }
    if raw:
        environ["CONTENT_TYPE"] = "application/json"
    if cookie is not None:
        environ["HTTP_COOKIE"] = f"cp_session={cookie}"
    captured: dict[str, object] = {}

    def start_response(status, response_headers) -> None:
        captured["status"] = status

    chunks = b"".join(app(environ, start_response))
    assert "status" in captured, f"{method} {path} returned without ever calling start_response"
    return int(str(captured["status"]).split(" ", 1)[0]), chunks


def _json(status: int, body: bytes):
    assert status == 200, (status, body[:400])
    return json.loads(body)


def _code(body: bytes) -> str:
    return str(json.loads(body).get("code", ""))


def _preview():
    """A fresh served preview, opened the way the product opens one."""

    return open_preview_runtime(Path(tempfile.mkdtemp()) / "preview.sqlite3", reset=True)


def _row(body: bytes) -> dict:
    """The fields a preferences PUT may echo, taken from the read rather than typed here.

    The project route merges over the stored row and refuses a section it cannot parse, so a body
    that names one new key has to name the rest as well. Reading them back is what keeps this file
    from re-deriving the row's shape a second time.
    """
    dto = json.loads(body)
    derived = {
        "contract_version", "revision", "scope", "updated_at", "updated_by",
        "industry_labels", "industry_startup_window", "industry_terminology",
        "summarize_periods_modes", "earned_value_labels", "online_help_enabled",
    }
    return {key: value for key, value in dto.items() if key not in derived}


def _columns(connection, table: str) -> list[str]:
    return [row[1] for row in connection.execute(f"PRAGMA table_info({table})")]


# --------------------------------------------------------------------- the client register, as shipped


def _source(name: str) -> str:
    path = CLIENT / name
    assert path.is_file(), path
    # Read one line regime, not the host's. The repo stores LF and this repo's own rule books the
    # worktree out with core.autocrlf, so a needle like "\n}\n" matches on a Linux runner and
    # cannot match here. Normalising at the read keeps the leg's claims about the file's text and
    # drops its claim about the checkout that happens to hold it.
    return path.read_bytes().decode("utf-8").replace("\r\n", "\n")


def _ts_string_array(source: str, marker: str) -> list[str]:
    """The string literals of one ``export const X … = [...]`` table, in source order.

    The bracket is found after the ``=``, not after the name: half of these tables are annotated
    ``readonly string[]``, and the type's own brackets would otherwise be read as the value.
    """
    start = source.index(marker)
    assign = source.index("=", start)
    open_at = source.index("[", assign)
    close_at = source.index("]", open_at)
    return re.findall(r'"([^"]*)"', source[open_at + 1 : close_at])


def _wizard_step_fields(engine: str) -> list[str]:
    """Every control name ``CREATE_WIZARD_STEPS`` pages, pulled out of the ``fields: [...]`` lists."""

    block = engine[engine.index("CREATE_WIZARD_STEPS"): engine.index("const CREATE_WIZARD_REQUIRED")]
    return [
        name
        for inner in re.findall(r"fields:\s*\[([^\]]*)\]", block)
        for name in re.findall(r'"([^"]*)"', inner)
    ]


def _wizard_required(engine: str) -> list[str]:
    block = engine[engine.index("const CREATE_WIZARD_REQUIRED"):]
    block = block[: block.index("\n};")]
    return re.findall(r'"([^"]*)"', block)


def _wizard_hosts() -> dict[str, str]:
    return {name: _source(name) for name in ("workspace-view.ts", "workspace-resources.ts")}


@pytest.fixture(scope="module")
def secret_pattern() -> re.Pattern[str]:
    """The client's own secret-name guard, read out of the module that enforces it.

    Typed into this file it would be a second rule free to drift from the first. The alternation in
    ``workspace-user-preferences.ts`` is plain enough to mirror by hand, and the fixture refuses a
    source whose shape moved rather than quietly matching nothing.
    """
    literal = re.search(
        r"const SECRET_SHAPED_KEY\s*=\s*\n?\s*/\((.+?)\)/i", _source("workspace-user-preferences.ts")
    )
    assert literal, "the register's secret guard no longer reads as the one shape this file mirrors"
    return re.compile("(" + literal.group(1) + ")", re.IGNORECASE)


def _secret_shaped(pattern: re.Pattern[str], name: str) -> bool:
    """``secretShapedName``: any dotted segment reading as a credential condemns the whole name."""

    return any(part and pattern.search(part) for part in re.split(r"[.\[\]]+", name))


def _register_field_names() -> list[str]:
    return _ts_string_array(_source("workspace-user-preferences.ts"), "USER_PREFERENCE_FIELD_NAMES")


# ----------------------------------------------------------------------------------------------- tests


def test_no_route_of_this_deployment_holds_a_users_preferences() -> None:
    """Three per-user tabs, and no server surface any of them could save to.

    The plausible names are asked of the served app, and each is refused - while the two preference
    rows that do exist answer 200 in the same breath, because without that pair the refusals would
    only show that nothing is listening.
    """

    runtime = _preview()
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"]).session_id
        app = runtime.app
        assert _request(app, "GET", PREFERENCES, cookie=admin)[0] == 200
        assert _request(app, "GET", APPLICATION, cookie=admin)[0] == 200

        outside = [
            "/api/preferences", "/api/user-preferences", "/api/users/me/preferences",
            "/api/enterprise/user-preferences", f"/api/projects/{PROJECT}/preferences",
        ]
        for path in outside:
            assert _request(app, "GET", path, cookie=admin)[0] == 404, path
            assert _request(app, "PUT", path, body={"mail_smtp_host": "smtp.example.com"}, cookie=admin)[0] == 404, path

        # A path under the administration family is dispatched and then refused, which is a
        # different answer from "no such route" and has to stay that way: it is the shape a future
        # per-user route would arrive as, so the refusal names the request rather than the field.
        inside = [
            f"{BASE}/user-preferences", f"{BASE}/mail-profile", f"{BASE}/wizards",
            f"{BASE}/assistance", f"{BASE}/startup",
        ]
        for path in inside:
            for method, body in (("GET", None), ("PUT", {"mail_smtp_host": "smtp.example.com"})):
                status, payload = _request(app, method, path, body=body, cookie=admin)
                assert status == 400, (path, method, status, payload[:200])
                assert _code(payload) == "ADMIN_REQUEST_INVALID", (path, method, payload[:200])
    finally:
        runtime.close()


def test_the_application_row_refuses_a_per_user_preference_by_name() -> None:
    """"apply to all projects" is the opposite of a personal setting, and the route says so.

    ADM-004n gave the organization one row of the same table. Every key ADM-004o's register writes is
    refused against it by name, so a user's mail server, wizard box or startup window cannot be
    written where it would bind accounts that never chose it. A refusal that stored half a row would
    be worse than the key it rejected, so the read-back has to be untouched.
    """

    runtime = _preview()
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"]).session_id
        app = runtime.app
        before = _json(*_request(app, "GET", APPLICATION, cookie=admin))
        for field in PER_USER_FIELDS:
            status, body = _request(
                app, "PUT", APPLICATION,
                body={"expected_revision": before["revision"], "decimal_places": 5, field: SENTINEL},
                cookie=admin,
            )
            assert status == 400, (field, status, body[:200])
            assert _code(body) == "INVALID_ADMIN_APPLICATION_FIELD", (field, body[:200])
        after = _json(*_request(app, "GET", APPLICATION, cookie=admin))
        assert after["revision"] == before["revision"], "a refused write still moved the row's lock"
        assert after["decimal_places"] == before["decimal_places"], after["decimal_places"]

        # The refusal is the declared contract, not an accident of validation order: none of these
        # keys is in the whitelist the route publishes, and the whitelist has not grown a personal
        # field to let them through.
        assert not set(PER_USER_FIELDS) & set(APPLICATION_PREFERENCE_FIELDS)
        assert not [key for key in after if _secret_shaped(
            re.compile(r"(pass|pwd|secret|token|credential|apikey|api[-_]?key)", re.I), key
        ) and key != "password_policy_enabled"], sorted(after)
    finally:
        runtime.close()


def test_the_stored_row_has_no_column_a_mail_profile_could_land_in() -> None:
    """The project route drops what it does not know, and the table gives it nowhere to keep it.

    ``PUT /administration/preferences`` merges over the stored row, so an unknown key is ignored
    rather than refused by name the way the application row refuses it. That is the route's existing
    behaviour and this unit does not change it; what the unit's design depends on is that an ignored
    key leaves no trace. So the same row is written twice, once with the register's keys in the body
    and once without, and the two reads are compared - then the table itself is read, because a
    twenty-sixth column is exactly how a mail profile would arrive.
    """

    runtime = _preview()
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"]).session_id
        app = runtime.app
        base = _row(_request(app, "GET", PREFERENCES, cookie=admin)[1])

        clean = _json(*_request(
            app, "PUT", PREFERENCES, body={**base, "expected_revision": 0, "currency": "EUR"}, cookie=admin
        ))
        keyed = _json(*_request(
            app, "PUT", PREFERENCES,
            body={**base, "expected_revision": clean["revision"], "currency": "EUR",
                  "mail_smtp_host": "smtp.example.com", "mail_smtp_port": 587,
                  "use_new_activity_wizard": True, "startup_window": "schedule",
                  "password": SENTINEL, "smtp_password": SENTINEL},
            cookie=admin,
        ))
        assert keyed["revision"] == clean["revision"] + 1, (clean["revision"], keyed["revision"])
        # ``updated_at`` moves with every write and ``revision`` with it; everything else the row
        # reads back has to be the same, which is what "ignored" is allowed to mean here.
        volatile = {"revision", "updated_at"}
        assert {k: v for k, v in keyed.items() if k not in volatile} == {
            k: v for k, v in clean.items() if k not in volatile
        }, "a body that named a personal key changed what the row reads back"
        assert not set(PER_USER_FIELDS) & set(keyed), sorted(keyed)

        columns = _columns(runtime.connection, PREFERENCES_TABLE)
        assert set(columns) == SHIPPED_COLUMNS, sorted(set(columns) ^ SHIPPED_COLUMNS)
        rows = list(runtime.connection.execute(f"SELECT * FROM {PREFERENCES_TABLE}"))
        assert len(rows) == 1, rows
        stored = dict(zip(columns, [str(value) for value in rows[0]]))
        assert stored["currency"] == "EUR", stored["currency"]
        # The row's columns are the shipped twenty-six, so a personal field could only arrive as a
        # value riding inside one of them. Checked as values, because ``password_policy_enabled`` is
        # a shipped column name that contains the word ``password`` and is not a credential.
        assert set(stored) == SHIPPED_COLUMNS, sorted(set(stored) ^ SHIPPED_COLUMNS)
        for value in stored.values():
            assert SENTINEL not in value, value
            assert "smtp.example" not in value, value
            assert value != "schedule", value
        assert not set(PER_USER_FIELDS) & set(stored), sorted(set(PER_USER_FIELDS) & set(stored))
    finally:
        runtime.close()


def test_no_credential_shaped_key_or_value_survives_any_write_the_tabs_can_make(
    secret_pattern: re.Pattern[str],
) -> None:
    """The unit's one non-negotiable: a secret is absent from what is stored, not merely blank.

    A dialog that renders an empty Password field and posts ``password=""`` would satisfy a check for
    emptiness and still put the key in the payload, the audit trail, and every log line around them.
    So this walks the whole database after the fullest set of writes these three tabs can trigger,
    looking both for the sentinel value and for any key the client's own guard would condemn.
    """

    runtime = _preview()
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"]).session_id
        app = runtime.app
        base = _row(_request(app, "GET", PREFERENCES, cookie=admin)[1])
        assert _request(app, "PUT", PREFERENCES,
                        body={**base, "expected_revision": 0, "password": SENTINEL,
                              "smtp_password": SENTINEL, "mail_password": SENTINEL,
                              "mail_smtp_host": "smtp.example.com"}, cookie=admin)[0] == 200
        for field in PER_USER_FIELDS:
            assert _request(app, "PUT", APPLICATION,
                           body={"expected_revision": 0, field: SENTINEL}, cookie=admin)[0] == 400
        assert _request(app, "POST", f"{BASE}/consent/email",
                        body={"consent_type": "add_users"}, cookie=admin)[0] == 200

        tables = [row[0] for row in runtime.connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name"
        )]
        assert len(tables) > 100, "the preview database is not the surface this file means to read"
        offenders: list[str] = []
        for table in tables:
            columns = _columns(runtime.connection, table)
            # Only the administration family is in scope for the *name* half of the check. Other
            # tables legitimately hold columns whose name reads as a credential - ``identity_users``
            # has a password hash, ``global_change_preview`` a claim token - and those are the
            # product's own secrets in the product's own home, not this unit's mail profile. The
            # value half below is over everything, and a sentinel is not open to interpretation.
            scoped = table.startswith("project_administration_")
            for row in runtime.connection.execute(f"SELECT * FROM {table}"):
                cells = dict(zip(columns, [str(value) for value in row]))
                if any(SENTINEL in value for value in cells.values()):
                    offenders.append(f"{table}: {SENTINEL}")
                    continue
                if not scoped:
                    continue
                for column, value in cells.items():
                    if not _secret_shaped(secret_pattern, column):
                        continue
                    # ``password_policy_enabled`` is the one shipped administration column whose name
                    # reads as a credential. It is Admin Preferences' checkbox, an INTEGER 0 or 1, and
                    # the assertion below stops it widening into a value.
                    assert column == "password_policy_enabled", (table, column, value[:40])
                    assert value in ("0", "1"), (table, column, value)
        assert not offenders, offenders[:8]
        assert "password_policy_enabled" in _columns(runtime.connection, PREFERENCES_TABLE)

        # The guard this file leans on is not vacuous: it condemns the names the unit refuses and
        # passes every name the register actually writes.
        condemned = ["password", "smtp_password", "mail.password", "userPrefs.mail.password",
                     "apiKey", "auth_token", "otp", "session_id"]
        assert [_secret_shaped(secret_pattern, name) for name in condemned] == [True] * len(condemned), condemned
        assert [name for name in _register_field_names() if _secret_shaped(secret_pattern, name)] == []
        assert _secret_shaped(secret_pattern, "userPrefs.mail.profileName") is False, (
            "a profile name is a login, which is what Help's step 3 asks for; condemning it would "
            "make the guard's own list the reason the tab cannot be filled"
        )
    finally:
        runtime.close()


def test_the_email_button_records_the_request_and_still_sends_nothing() -> None:
    """Help's E-mail tab names a server; the Email button on the consent tab names people.

    The printed procedure is ch. 12: "To email users who have rejected or not responded to a consent
    notice click Email." CUBI ships no mail transport - ``record_consent_email_request`` in
    ``administration_persistence.py`` says row 113 is the blocker - and adding an E-mail tab to the
    user's browser changes that no further than a preference changes a send. The receipt has to keep
    saying so, and it must not start carrying a profile's host or port because a profile now exists
    somewhere.
    """

    runtime = _preview()
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"]).session_id
        # The audience is the grid the administrator was looking at, so it is read from the same
        # route rather than assumed here: ch.12's Email names the rows whose Status is Rejected or
        # Not Responded, and the preview's directory now carries the projected personas
        # (src/construction_pm/preview/identity_accounts.py), so the tab has people to name.
        grid_status, grid_body = _request(
            runtime.app, "GET", f"{BASE}/consent/acceptance?consent_type=add_users", cookie=admin)
        assert grid_status == 200, grid_body[:300]
        audience = [
            str(row["user_id"]) for row in json.loads(grid_body)["rows"]
            if row["status"] in ("rejected", CONSENT_STATUS_UNRESPONDED)
        ]
        assert audience, "the acceptance grid named nobody, so this leg would prove nothing"

        status, body = _request(runtime.app, "POST", f"{BASE}/consent/email",
                                body={"consent_type": "add_users"}, cookie=admin)
        assert status == 200, body[:300]
        receipt = json.loads(body)
        assert receipt["emailed"] is False and receipt["delivered"] is False, receipt
        assert receipt["transport"] == "none", receipt
        assert receipt["recipients"] == len(receipt["recipient_ids"]) == len(audience), receipt
        assert receipt["recipient_ids"] == audience, receipt
        # The receipt's key set is pinned rather than searched, because the claim is that a mail
        # profile's fields are absent: ``transport`` is the key that says nothing was carried, and a
        # substring rule would have to be written around it to be true.
        assert set(receipt) == {
            "contract_version", "emailed", "delivered", "transport", "consent_type", "label",
            "recipients", "recipient_ids", "rejected", "not_responded", "directory_available",
        }, sorted(receipt)

        columns = _columns(runtime.connection, "project_administration_audit")
        rows = [dict(zip(columns, map(str, row))) for row in
                runtime.connection.execute("SELECT * FROM project_administration_audit")]
        assert any(row["action"] == "email" and row["entity_kind"] == "consent_notice"
                   and row["entity_id"] == "add_users" for row in rows), rows
        for row in rows:
            assert SENTINEL not in str(row), row
            assert "smtp.example" not in str(row), row
            assert row["actor_id"] == "preview-admin", row
    finally:
        runtime.close()


def test_the_email_panel_omits_the_password_control_rather_than_rendering_it_empty(
    secret_pattern: re.Pattern[str],
) -> None:
    """The boundary the unit is not permitted to cross, in the language the python leg reads.

    Help's steps 4 and 8 both say "click the Password button then type the password"
    (engineering:30941, :30951-30952). A desktop module can hand that to the machine's mail profile;
    a browser tab has nothing to hand it to, and this deployment ships no transport to receive it, so
    CUBI leaves the control out and says why. The rule is about what the payload *contains*, so it is
    checked against the markup and the declared field list, not only against a submitted value.
    """

    dialogs = _source("workspace-dialogs.ts")
    start = dialogs.index("function userPreferencesMailBlock")
    panel = dialogs[start : dialogs.index("\n}\n", start) + 3]
    assert panel, "the E-mail panel is no longer the function this file reads"
    assert 'type="password"' not in panel, "the E-mail panel renders a credential input again"
    assert 'name="userPrefs.mail.protocol"' in panel
    posted = re.findall(r'name="([^"]+)"', panel)
    assert posted, panel[:200]
    assert [name for name in posted if _secret_shaped(secret_pattern, name)] == []
    # The panel answers the reference's own step rather than skipping it silently.
    assert 'data-user-pref-note="no-password"' in panel

    register = _source("workspace-user-preferences.ts")
    assert [name for name in _register_field_names() if _secret_shaped(secret_pattern, name)] == []
    for gate in ("secretShapedName", "findSecretShapedKeys"):
        assert gate in register, gate
    # Both the read path and the write path run the guard, or a record arriving from another tab of
    # the same browser would be the way in.
    assert register.count("findSecretShapedKeys(") >= 3, register.count("findSecretShapedKeys(")

    # Falsification: the two shapes this test refuses have to be visible to it. A guard that cannot
    # fail certifies nothing.
    planted = panel.replace('data-user-pref-note="no-password"',
                            'type="password" name="userPrefs.mail.password"', 1)
    assert 'type="password"' in planted
    assert [name for name in re.findall(r'name="([^"]+)"', planted) if _secret_shaped(secret_pattern, name)] == [
        "userPrefs.mail.password"
    ]


def test_the_register_has_a_consumer_for_every_box_it_offers() -> None:
    """A preference nobody reads is decoration, and three of these boxes have to change the product.

    ``resolveStartupMenu`` runs at boot, ``wizardEnabledFor`` decides whether a new row opens the
    plain form or the guided one, and the mail fields are read back by the surfaces that name an
    address. Each consumer is checked in the file that owns it, because the register's own docblock
    is the claim this test exists to keep honest.
    """

    register = _source("workspace-user-preferences.ts")
    for consumer in ("resolveStartupMenu", "wizardEnabledFor", "startupDialogsFor", "mailReadout"):
        assert f"export function {consumer}" in register, consumer

    main = _source("main.ts")
    assert 'wizardEnabledFor(currentUserPreferences(), "activity")' in main
    assert 'wizardEnabledFor(currentUserPreferences(), "resource")' in main
    assert "resolveStartupMenu(" in main

    view = _source("workspace-view.ts")
    resources = _source("workspace-resources.ts")
    engine = _source("workspace-create-wizard.ts")
    for host in (view, resources):
        assert 'from "./workspace-create-wizard.js"' in host
        assert "CREATE_WIZARD_CONTRACT" in host, "the host no longer names the contract it implements"
        assert "cubi-create-wizard.v1" not in host, (
            "a host typed the contract string instead of importing it, which is how a v2 of the "
            "engine ends up half-applied to one of the two forms"
        )
        assert "wizardAction" in host, "the host no longer dispatches the guide's verbs"
        assert "createWizardFooterMarkup" in host and "createWizardProgressMarkup" in host
    assert '"cubi-create-wizard.v1"' in engine
    assert engine.count("escapeWizardText(") >= 8, "a builder stopped escaping the words it is given"
    assert "options.useNewActivityWizard === true" in view
    assert "pageUseWizard = options.useNewResourceWizard === true" in resources


def test_the_wizard_engine_pages_only_controls_the_flat_forms_render() -> None:
    """The guide is a presentation over the forms that exist, never a second form.

    ``workspace-create-wizard.test.ts`` proves this against rendered markup in the browser's own
    terms. The claim restated here is the one the register's docblock makes and a reader cannot
    check from a diff: every field name the step table holds is a control name one of the two forms
    renders, so a rename lands as a red test rather than as a page that shows nothing.
    """

    engine = _source("workspace-create-wizard.ts")
    declared = _wizard_step_fields(engine)
    # Twelve controls on the activity form's four pages, nine on the resource form's three, and no
    # name on two pages: the same arithmetic the engine's own first test makes against the markup.
    assert len(declared) == len(set(declared)) == 21, (len(declared), sorted(set(declared)))
    assert len([n for n in declared if "-" in n]) == 9, declared
    hosts = _wizard_hosts()
    missing = [
        name for name in sorted(set(declared))
        if f'"{name}"' not in hosts["workspace-view.ts"] + hosts["workspace-resources.ts"]
    ]
    assert not missing, sorted(missing)

    required = _wizard_required(engine)
    assert set(required) <= set(declared), sorted(set(required) - set(declared))
    assert {"activity_id", "name", "duration_value", "wbs_id"} <= set(required), required
    assert {"resource-id", "resource-name"} <= set(required), required
    assert [name for name in required if _secret_shaped(
        re.compile(r"(pass|pwd|secret|token|credential)", re.I), name)] == []
