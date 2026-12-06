"""Admin, Currencies as G57530-01 §6 (printed pp. 52-53) describes it.

The guide gives the dialog its fields (ID, name, symbol and global exchange rate
on the General tab; decimal separator, thousands separator, decimal places and
positive/negative format on the Appearance tab), the arithmetic ("the exchange
rate for the base currency is always 1.0"; base USD + view EUR at 0.75 shows a
stored $10 as 7.5 and stores an entered 7.5 as $10), the base-currency rules
("You cannot mark or clear this check box", change it by reconfiguring the row)
and the authority note ("Only a user with Admin Superuser privileges can change
the base currency and define additional view currency types").

The route-level tests drive the same HTTP surface the web client uses, so every
assertion is a behaviour an administrator can observe in the dialog.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from decimal import Decimal
from io import BytesIO
from pathlib import Path

from construction_pm.administration_persistence import (
    AdminCurrency,
    AdministrationPersistenceError,
    AdministrationPreferences,
    PostgresAdministrationStore,
    SQLiteAdministrationStore,
    base_currency_projection,
)
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import DEMO_USERS_BY_ROLE
from tests.test_administration_api import BASE


def _request(
    app,
    method: str,
    path: str,
    *,
    body: dict | None = None,
    cookie: str | None = None,
    headers: dict[str, str] | None = None,
):
    """The administration harness request, with the query string kept intact.

    §6 reads the conversion through ``?amount=`` and the delete guard through
    ``?expected_revision=``, so this suite cannot reuse the shared helper that
    pins ``QUERY_STRING`` to an empty value.
    """

    raw = b"" if body is None else json.dumps(body).encode()
    path_info, _, query = path.partition("?")
    environ: dict[str, object] = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path_info,
        "QUERY_STRING": query,
        "CONTENT_LENGTH": str(len(raw)),
        "wsgi.input": BytesIO(raw),
    }
    if raw:
        environ["CONTENT_TYPE"] = "application/json"
    if cookie is not None:
        environ["HTTP_COOKIE"] = f"cp_session={cookie}"
    for key, value in (headers or {}).items():
        environ[f"HTTP_{key.upper().replace('-', '_')}"] = value
    captured: dict[str, object] = {}

    def start_response(status, response_headers) -> None:
        captured["status"] = status

    chunks = b"".join(app(environ, start_response))
    return int(str(captured["status"]).split(" ", 1)[0]), chunks

# The guide's own example: base USD, view EUR, rate 0.75 = $1.
_VIEW_ENTRY = {
    "currency_id": "EUR",
    "name": "Euro",
    "symbol": "\u20ac",
    "exchange_rate": "0.75",
}


def _currency(**overrides) -> dict:
    payload = dict(_VIEW_ENTRY)
    payload.update(overrides)
    return payload


def _preferences_revision(runtime, session_id: str) -> int:
    status, body = _request(
        runtime.app, "GET", f"{BASE}/preferences", cookie=session_id
    )
    assert status == 200, body[:400]
    return int(json.loads(body)["revision"])


def _currency_revision(runtime, session_id: str, currency_id: str) -> int:
    status, body = _request(
        runtime.app, "GET", f"{BASE}/currencies", cookie=session_id
    )
    assert status == 200, body[:400]
    row = next(
        item
        for item in json.loads(body)["currencies"]
        if item["currency_id"] == currency_id
    )
    return int(row["revision"])


def _use_view_currency(runtime, session_id: str, currency_id: str) -> None:
    status, body = _request(
        runtime.app,
        "PUT",
        f"{BASE}/preferences/view-currency",
        body={
            "currency_id": currency_id,
            "expected_revision": _preferences_revision(runtime, session_id),
        },
        cookie=session_id,
    )
    assert status == 200, body[:400]


def test_dialog_opens_on_the_base_currency_of_the_preferences(
    tmp_path: Path,
) -> None:
    """§6 p.53: the base currency is always present, defaulting to U.S. dollars."""
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        status, body = _request(
            runtime.app, "GET", f"{BASE}/currencies", cookie=admin.session_id
        )
        assert status == 200, body[:400]
        payload = json.loads(body)
        assert payload["contract_version"] == "p6-administration-api.v1"
        assert [row["currency_id"] for row in payload["currencies"]] == ["USD"]
        base = payload["currencies"][0]
        assert base["is_base"] is True
        assert base["exchange_rate"] == "1"
        assert base["name"] == "U.S. Dollar"
        # Revision 0 marks the projected row: reading the dialog writes nothing.
        assert base["revision"] == 0
        assert json.loads(
            _request(runtime.app, "GET", f"{BASE}/preferences", cookie=admin.session_id)[1]
        )["currency"] == "USD"
    finally:
        runtime.close()


def test_add_view_currency_then_display_amounts_in_it(tmp_path: Path) -> None:
    """§6 p.52 steps 1-9 plus the conversion the same page works through."""
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        status, body = _request(
            runtime.app,
            "POST",
            f"{BASE}/currencies",
            body={**_currency(), "idempotency_key": "cur-eur-1"},
            cookie=admin.session_id,
        )
        assert status == 200, body[:400]
        created = json.loads(body)
        assert created["currency_id"] == "EUR"
        assert created["exchange_rate"] == "0.75"
        assert created["is_base"] is False
        assert created["revision"] == 1

        # The base row is materialised by the same save, so the dialog now shows
        # one stored base currency and one view currency.
        status, body = _request(
            runtime.app, "GET", f"{BASE}/currencies", cookie=admin.session_id
        )
        rows = {row["currency_id"]: row for row in json.loads(body)["currencies"]}
        assert sorted(rows) == ["EUR", "USD"]
        assert rows["USD"]["is_base"] is True
        assert rows["USD"]["revision"] >= 1

        status, body = _request(
            runtime.app,
            "GET",
            f"{BASE}/currencies/convert?amount=10",
            cookie=admin.session_id,
        )
        assert status == 200, body[:400]
        before = json.loads(body)
        assert before["currency_id"] == "USD" and before["is_base"] is True
        # The base row is rendered with the preferences' two decimal places.
        assert before["display_amount"] == "10.00"

        _use_view_currency(runtime, admin.session_id, "EUR")

        status, body = _request(
            runtime.app,
            "GET",
            f"{BASE}/currencies/convert?amount=10",
            cookie=admin.session_id,
        )
        assert status == 200, body[:400]
        converted = json.loads(body)
        assert converted["currency_id"] == "EUR"
        assert converted["view_currency"] == "EUR"
        assert converted["display_amount"] == "7.50"
        assert converted["display_text"] == "7.50"
        # "if you enter 7.5 in a cost field, it is stored in the database as $10"
        status, body = _request(
            runtime.app,
            "GET",
            f"{BASE}/currencies/convert?amount=7.5",
            cookie=admin.session_id,
        )
        assert json.loads(body)["stored_amount"] == "10.0000"
    finally:
        runtime.close()


def test_appearance_tab_controls_change_how_values_render(tmp_path: Path) -> None:
    """§6 p.52 steps 7-10: separators, decimal places, positive/negative format."""
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        _request(
            runtime.app,
            "POST",
            f"{BASE}/currencies",
            body={**_currency(), "idempotency_key": "cur-eur-2"},
            cookie=admin.session_id,
        )
        status, body = _request(
            runtime.app,
            "PATCH",
            f"{BASE}/currencies/EUR",
            body={
                **_currency(),
                "decimal_separator": ",",
                "thousands_separator": " ",
                "decimal_places": 1,
                "negative_format": "parentheses",
                "expected_revision": 1,
            },
            cookie=admin.session_id,
        )
        assert status == 200, body[:400]
        saved = json.loads(body)
        assert saved["decimal_separator"] == ","
        assert saved["thousands_separator"] == " "
        assert saved["decimal_places"] == 1
        assert saved["negative_format"] == "parentheses"
        assert saved["revision"] == 2

        _use_view_currency(runtime, admin.session_id, "EUR")

        # 0.75 x 1646 = 1234.5, shown with a comma and a spaced thousands group.
        status, body = _request(
            runtime.app,
            "GET",
            f"{BASE}/currencies/convert?amount=1646",
            cookie=admin.session_id,
        )
        payload = json.loads(body)
        assert payload["display_amount"] == "1234.5"
        assert payload["display_text"] == "1 234,5"

        status, body = _request(
            runtime.app,
            "GET",
            f"{BASE}/currencies/convert?amount=-1646",
            cookie=admin.session_id,
        )
        assert json.loads(body)["display_text"] == "(1 234,5)"
    finally:
        runtime.close()


def test_base_currency_cannot_be_marked_or_deleted(tmp_path: Path) -> None:
    """§6 p.53: the Base check box cannot be marked, and the base row is kept."""
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        status, body = _request(
            runtime.app,
            "POST",
            f"{BASE}/currencies",
            body={
                **_currency(currency_id="GBP", is_base=True),
                "idempotency_key": "cur-base-mark",
            },
            cookie=admin.session_id,
        )
        assert status == 400, body[:400]
        assert json.loads(body)["code"] in {
            "ADMIN_CURRENCY_BASE_LOCKED",
            "INVALID_ADMIN_EXCHANGE_RATE",
        }

        _request(
            runtime.app,
            "POST",
            f"{BASE}/currencies",
            body={**_currency(), "idempotency_key": "cur-eur-3"},
            cookie=admin.session_id,
        )
        status, body = _request(
            runtime.app,
            "DELETE",
            f"{BASE}/currencies/USD?expected_revision=1",
            cookie=admin.session_id,
        )
        assert status == 409, body[:400]
        assert json.loads(body)["code"] == "ADMIN_CURRENCY_IS_BASE"
    finally:
        runtime.close()


def test_reconfiguring_the_base_row_renames_it_and_keeps_the_rate(
    tmp_path: Path,
) -> None:
    """§6 p.53: "Type the new ID, name, and symbol over the existing values"."""
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        status, body = _request(
            runtime.app,
            "PATCH",
            f"{BASE}/currencies/USD",
            body={
                "currency_id": "IRR",
                "name": "Iranian Rial",
                "symbol": "IR",
                "exchange_rate": "1",
                "is_base": True,
                "expected_revision": _currency_revision(runtime, admin.session_id, "USD"),
            },
            cookie=admin.session_id,
        )
        assert status == 200, body[:400]
        saved = json.loads(body)
        assert saved["currency_id"] == "IRR"
        assert saved["is_base"] is True
        assert saved["exchange_rate"] == "1"

        status, body = _request(
            runtime.app, "GET", f"{BASE}/currencies", cookie=admin.session_id
        )
        rows = json.loads(body)["currencies"]
        assert [row["currency_id"] for row in rows] == ["IRR"]
        assert rows[0]["name"] == "Iranian Rial"

        # The preferences hold currency codes, so the re-key carries them over
        # instead of leaving the project pointed at a deleted USD.
        status, body = _request(
            runtime.app, "GET", f"{BASE}/preferences", cookie=admin.session_id
        )
        assert json.loads(body)["currency"] == "IRR"
    finally:
        runtime.close()


def test_view_currency_must_be_one_of_the_defined_currencies(
    tmp_path: Path,
) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        revision = _preferences_revision(runtime, admin.session_id)
        status, body = _request(
            runtime.app,
            "PUT",
            f"{BASE}/preferences/view-currency",
            body={"currency_id": "JPY", "expected_revision": revision},
            cookie=admin.session_id,
        )
        assert status == 404, body[:400]
        assert json.loads(body)["code"] == "ADMIN_CURRENCY_NOT_FOUND"

        # The same guard applies to a preferences save that carries the field.
        status, body = _request(
            runtime.app,
            "PUT",
            f"{BASE}/preferences",
            body={
                "currency": "USD",
                "unit_of_measure": "day",
                "date_display": "gregorian",
                "decimal_places": 2,
                "fiscal_year_start_month": 1,
                "wbs_category_name": "Project Phase",
                "view_currency": "JPY",
                "expected_revision": revision,
            },
            cookie=admin.session_id,
        )
        assert status == 404, body[:400]
        assert json.loads(body)["code"] == "ADMIN_CURRENCY_NOT_FOUND"
    finally:
        runtime.close()


def test_currency_writes_follow_the_admin_and_privilege_rules(
    tmp_path: Path,
) -> None:
    """§6 p.52 note: defining currencies is an administrator action."""
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        viewer = runtime.sessions.create(DEMO_USERS_BY_ROLE["viewer"])
        planner = runtime.sessions.create(DEMO_USERS_BY_ROLE["planner"])

        # Reading the dialog is not reserved; only the writes are.
        status, body = _request(
            runtime.app, "GET", f"{BASE}/currencies", cookie=viewer.session_id
        )
        assert status == 200, body[:400]
        for principal in (viewer, planner):
            status, body = _request(
                runtime.app,
                "POST",
                f"{BASE}/currencies",
                body={**_currency(), "idempotency_key": f"cur-{principal.user_id}"},
                cookie=principal.session_id,
            )
            assert status == 403, body[:400]
            assert json.loads(body)["code"] == "ADMIN_PERMISSION_DENIED"
    finally:
        runtime.close()


def test_currency_writes_are_revision_guarded_and_idempotent(
    tmp_path: Path,
) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        first = {**_currency(), "idempotency_key": "cur-eur-4"}
        status, body = _request(
            runtime.app,
            "POST",
            f"{BASE}/currencies",
            body=first,
            cookie=admin.session_id,
        )
        assert status == 200, body[:400]
        # Same key and same body: the create is replayed instead of duplicated.
        status, body = _request(
            runtime.app,
            "POST",
            f"{BASE}/currencies",
            body=first,
            cookie=admin.session_id,
        )
        assert status == 200, body[:400]
        assert json.loads(body)["revision"] == 1

        # Same key, different body: the key belongs to the first request.
        status, body = _request(
            runtime.app,
            "POST",
            f"{BASE}/currencies",
            body={**_currency(name="Different"), "idempotency_key": "cur-eur-4"},
            cookie=admin.session_id,
        )
        assert status == 409, body[:400]
        assert json.loads(body)["code"] == "ADMIN_IDEMPOTENCY_KEY_REUSE"

        # A duplicate ID is refused with the dialog's own message code.
        status, body = _request(
            runtime.app,
            "POST",
            f"{BASE}/currencies",
            body={
                **_currency(name="Second Euro"),
                "idempotency_key": "cur-eur-dup",
            },
            cookie=admin.session_id,
        )
        assert status == 409, body[:400]
        assert json.loads(body)["code"] == "ADMIN_CURRENCY_ID_ALREADY_EXISTS"

        # The first edit lands, the stale copy of it loses.
        status, body = _request(
            runtime.app,
            "PATCH",
            f"{BASE}/currencies/EUR",
            body={**_currency(), "expected_revision": 1},
            cookie=admin.session_id,
        )
        assert status == 200, body[:400]
        status, body = _request(
            runtime.app,
            "PATCH",
            f"{BASE}/currencies/EUR",
            body={**_currency(), "expected_revision": 1},
            cookie=admin.session_id,
        )
        assert status == 409, body[:400]
        assert json.loads(body)["code"] == "ADMIN_CURRENCY_REVISION_CONFLICT"
    finally:
        runtime.close()


def test_deleting_a_view_currency_clears_the_selection_and_is_audited(
    tmp_path: Path,
) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        _request(
            runtime.app,
            "POST",
            f"{BASE}/currencies",
            body={**_currency(), "idempotency_key": "cur-eur-5"},
            cookie=admin.session_id,
        )
        _use_view_currency(runtime, admin.session_id, "EUR")
        status, body = _request(
            runtime.app,
            "DELETE",
            f"{BASE}/currencies/EUR?expected_revision="
            f"{_currency_revision(runtime, admin.session_id, 'EUR')}",
            cookie=admin.session_id,
        )
        assert status == 200, body[:400]
        result = json.loads(body)
        assert result["deleted"] is True
        # The deleted currency was the selected view currency, so the selection
        # fell back to the base currency instead of showing a dangling code.
        assert result["cleared_view_currency"] is True
        assert (
            json.loads(
                _request(
                    runtime.app, "GET", f"{BASE}/preferences", cookie=admin.session_id
                )[1]
            )["view_currency"]
            == ""
        )

        status, body = _request(
            runtime.app, "GET", f"{BASE}/history", cookie=admin.session_id
        )
        events = [
            event
            for event in json.loads(body)["events"]
            if event["entity_kind"] == "currency"
        ]
        assert sorted(
            (event["entity_id"], event["action"]) for event in events
        ) == [("EUR", "created"), ("EUR", "deleted"), ("USD", "created")]
        assert all(event["actor_id"] == admin.user_id for event in events)
    finally:
        runtime.close()


def test_currency_model_validates_the_dialogs_fields() -> None:
    """The fail-closed parser: nothing the General/Appearance tabs reject is stored."""

    def build(**overrides):
        payload = {
            "tenant_id": "T",
            "project_id": "P",
            "currency_id": "EUR",
            "name": "Euro",
            "symbol": "\u20ac",
            "exchange_rate": Decimal("0.75"),
        }
        payload.update(overrides)
        return AdminCurrency(**payload)

    build().validate()
    for overrides in (
        {"currency_id": "EU"},
        {"currency_id": "EURI"},
        {"currency_id": "eur"},
        {"currency_id": "E1R"},
        {"name": " "},
        {"symbol": ""},
        {"symbol": "USD DOLLAR"},
        {"exchange_rate": Decimal("0")},
        {"exchange_rate": Decimal("-1")},
        {"exchange_rate": "0.75"},
        {"exchange_rate": Decimal("0.7500000000001")},
        {"is_base": True, "exchange_rate": Decimal("2")},
        {"decimal_separator": "'"},
        {"thousands_separator": "'"},
        {"decimal_separator": ",", "thousands_separator": ","},
        {"decimal_places": -1},
        {"decimal_places": 5},
        {"decimal_places": "2"},
        {"negative_format": "brackets"},
        {"revision": 0},
    ):
        try:
            build(**overrides).validate()
        except AdministrationPersistenceError:
            continue
        raise AssertionError(f"accepted {overrides}")


def test_preferences_view_currency_validates_the_code() -> None:
    preferences = AdministrationPreferences(tenant_id="T", project_id="P")
    assert preferences.view_currency == ""
    preferences.validate()
    for value in ("JP", "jpy", "JPY ", "JPY1", None, 7):
        try:
            AdministrationPreferences(
                tenant_id="T", project_id="P", view_currency=value
            ).validate()
        except AdministrationPersistenceError:
            continue
        raise AssertionError(f"accepted {value!r}")


def test_preferences_put_without_the_key_keeps_the_view_currency(
    tmp_path: Path,
) -> None:
    """An omitted ``view_currency`` means "no control", not "switch to base".

    The web client drops the key when the caller's dialog has no §6 display
    choice (``workspace-administration.ts``) and sends ``""`` when the
    administrator picks the base currency, so the route has to tell those two
    payloads apart. Treating the absent key as an empty selection silently wipes
    a display currency the administrator chose in Admin, Currencies.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        status, body = _request(
            runtime.app,
            "POST",
            f"{BASE}/currencies",
            body={**_currency(), "idempotency_key": "cur-omitted"},
            cookie=admin.session_id,
        )
        assert status == 200, body[:400]
        _use_view_currency(runtime, admin.session_id, "EUR")

        def read() -> dict:
            return json.loads(
                _request(
                    runtime.app,
                    "GET",
                    f"{BASE}/preferences",
                    cookie=admin.session_id,
                )[1]
            )

        def save(payload: dict) -> None:
            status, body = _request(
                runtime.app,
                "PUT",
                f"{BASE}/preferences",
                body={
                    **payload,
                    "expected_revision": _preferences_revision(
                        runtime, admin.session_id
                    ),
                },
                cookie=admin.session_id,
            )
            assert status == 200, body[:400]

        # A caller with no view-currency control: the key is never in the body.
        save(
            {
                "currency": "USD",
                "unit_of_measure": "hour",
                "date_display": "gregorian",
                "decimal_places": 2,
                "fiscal_year_start_month": 1,
                "wbs_category_name": "Project Phase",
            }
        )
        assert read()["unit_of_measure"] == "hour"
        assert read()["view_currency"] == "EUR"

        # The explicit empty choice still means "display in the base currency".
        save({**read(), "view_currency": ""})
        assert read()["view_currency"] == ""
    finally:
        runtime.close()


def test_conversion_round_trips_the_guide_example() -> None:
    euro = AdminCurrency(
        tenant_id="T",
        project_id="P",
        currency_id="EUR",
        name="Euro",
        symbol="\u20ac",
        exchange_rate=Decimal("0.75"),
    )
    assert euro.to_view(Decimal("10")) == Decimal("7.50")
    assert euro.to_base(Decimal("7.5")) == Decimal("10.0000")
    assert euro.format_amount(Decimal("10")) == "7.50"
    base = base_currency_projection(
        AdministrationPreferences(tenant_id="T", project_id="P")
    )
    assert (base.currency_id, base.exchange_rate, base.is_base, base.revision) == (
        "USD",
        Decimal("1"),
        True,
        0,
    )


def test_postgres_initialize_creates_the_currency_store() -> None:
    """The Postgres twin has to reach the same shape as the SQLite store."""

    statements: list[str] = []

    class _Connection:
        def execute(self, sql: str, params=()):
            statements.append(sql)
            return type("_R", (), {"fetchone": lambda self: None})()

    PostgresAdministrationStore(_Connection()).initialize()  # type: ignore[arg-type]
    sql = " ".join("\n".join(statements).split())
    assert "CREATE TABLE IF NOT EXISTS project_administration_currency" in sql
    assert "PRIMARY KEY (tenant_id, project_id, currency_id)" in sql
    assert (
        "ALTER TABLE project_administration_preferences ADD COLUMN IF NOT EXISTS"
        " view_currency TEXT NOT NULL DEFAULT ''" in sql
    )


def test_sqlite_initialize_converges_an_older_preferences_table(
    tmp_path: Path,
) -> None:
    """A database from before §6 gains the column and the table in place."""

    stamp = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)
    connection = sqlite3.connect(tmp_path / "older.sqlite3")
    connection.execute(
        """CREATE TABLE project_administration_preferences (
            tenant_id TEXT NOT NULL,
            project_id TEXT NOT NULL,
            currency TEXT NOT NULL,
            unit_of_measure TEXT NOT NULL,
            date_display TEXT NOT NULL,
            decimal_places INTEGER NOT NULL,
            fiscal_year_start_month INTEGER NOT NULL,
            revision INTEGER NOT NULL,
            updated_at TEXT NOT NULL,
            updated_by TEXT NOT NULL,
            PRIMARY KEY (tenant_id, project_id)
        )"""
    )
    connection.execute(
        """INSERT INTO project_administration_preferences VALUES
           ('T', 'P', 'USD', 'day', 'gregorian', 2, 1, 4,
            '2026-01-01T00:00:00+00:00', 'u')"""
    )
    connection.commit()
    store = SQLiteAdministrationStore(connection)
    store.initialize()

    assert store.read_preferences("T", "P").view_currency == ""
    # Migration step 33 only reaches Postgres, so a stored SQLite database from
    # before the Admin Users window has no flag column either. Reading it must
    # converge to the printed default of the checkbox - ch.14 printed p.72: "The
    # Enable password policy checkbox is marked by default" - instead of failing. A
    # database that predates the column never had the choice to make.
    assert store.read_preferences("T", "P").password_policy_enabled is True
    try:
        store.create_currency(
            AdminCurrency(
                tenant_id="T",
                project_id="P",
                currency_id="EUR",
                name="Euro",
                symbol="\u20ac",
                exchange_rate=Decimal("0.75"),
            ),
            idempotency_key="sqlite-eur",
            actor_id="u",
            occurred_at=stamp,
        )
    except AdministrationPersistenceError as exc:
        assert str(exc) == "ADMIN_CURRENCY_BASE_MISSING"
    else:  # pragma: no cover - the guard is the point
        raise AssertionError("an add was accepted without a base currency")

    base = store.ensure_base_currency("T", "P", actor_id="u", occurred_at=stamp)
    assert (base.currency_id, base.exchange_rate) == ("USD", Decimal("1"))
    assert [row.currency_id for row in store.list_currencies("T", "P")] == ["USD"]
    connection.close()


def test_renaming_a_view_currency_follows_the_selection(tmp_path: Path) -> None:
    """§6 p.52: the display choice names a currency, so a rename keeps it valid."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        _request(
            runtime.app,
            "POST",
            f"{BASE}/currencies",
            body={**_currency(), "idempotency_key": "cur-eur-6"},
            cookie=admin.session_id,
        )
        _use_view_currency(runtime, admin.session_id, "EUR")
        status, body = _request(
            runtime.app,
            "PATCH",
            f"{BASE}/currencies/EUR",
            body={
                **_currency(currency_id="GBP", name="British Pound", symbol="\u00a3"),
                "expected_revision": 1,
            },
            cookie=admin.session_id,
        )
        assert status == 200, body[:400]
        status, body = _request(
            runtime.app, "GET", f"{BASE}/preferences", cookie=admin.session_id
        )
        assert json.loads(body)["view_currency"] == "GBP"
        # The conversion now reads through the renamed row without a stale code.
        status, body = _request(
            runtime.app,
            "GET",
            f"{BASE}/currencies/convert?amount=10",
            cookie=admin.session_id,
        )
        payload = json.loads(body)
        assert payload["currency_id"] == "GBP"
        assert payload["view_currency"] == "GBP"
    finally:
        runtime.close()


def test_a_currency_write_leaves_the_password_policy_flag_alone(
    tmp_path: Path,
) -> None:
    """Steps 33 and 34 share the preferences row; writing one keeps the other.

    ``set_view_currency`` rewrites the whole row, so a display-currency choice
    made after "Enable Password Policy" (G57530-01 p. 59) must not switch the
    policy off, and the delete that falls back to the base currency must not
    either.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        status, body = _request(
            runtime.app,
            "POST",
            f"{BASE}/currencies",
            body={**_currency(), "idempotency_key": "cur-policy"},
            cookie=admin.session_id,
        )
        assert status == 200, body[:400]
        status, body = _request(
            runtime.app,
            "PUT",
            f"{BASE}/preferences",
            body={
                "currency": "USD",
                "unit_of_measure": "day",
                "date_display": "gregorian",
                "decimal_places": 2,
                "fiscal_year_start_month": 1,
                "wbs_category_name": "Project Phase",
                "password_policy_enabled": True,
                "expected_revision": _preferences_revision(runtime, admin.session_id),
            },
            cookie=admin.session_id,
        )
        assert status == 200, body[:400]

        _use_view_currency(runtime, admin.session_id, "EUR")
        payload = json.loads(
            _request(
                runtime.app, "GET", f"{BASE}/preferences", cookie=admin.session_id
            )[1]
        )
        assert payload["view_currency"] == "EUR"
        assert payload["password_policy_enabled"] is True

        status, body = _request(
            runtime.app,
            "DELETE",
            f"{BASE}/currencies/EUR?expected_revision="
            f"{_currency_revision(runtime, admin.session_id, 'EUR')}",
            cookie=admin.session_id,
        )
        assert status == 200, body[:400]
        payload = json.loads(
            _request(
                runtime.app, "GET", f"{BASE}/preferences", cookie=admin.session_id
            )[1]
        )
        assert payload["view_currency"] == ""
        assert payload["password_policy_enabled"] is True
    finally:
        runtime.close()
