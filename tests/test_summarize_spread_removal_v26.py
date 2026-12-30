"""ADM-004g — the manual removal ch. 11 printed p. 10 makes the operator perform.

Authority, quoted from the Help v26 corpus archived in this repository. G57530-01 "Set global
summarization options (P6 Professional Only)" runs over printed "Page 5 of 7" (the procedure and its
four controls, ``docs/reference/help/administration-v26/pages.txt:2076-2092``) and printed "Page 6 of
7" (its Note, ``docs/reference/help/administration-v26/pages.txt:2118-2128``). G57535-02 carries the
same text twice: ch. 11 prints the procedure on p. 9 of 31
(``docs/reference/help/engineering-v26/pages.txt:23424-23433``) and its notes on p. 10 of 31
(``docs/reference/help/engineering-v26/pages.txt:23467-23474``); ch. 12 splits the same procedure
over pp. 7-8 of 49 (``docs/reference/help/engineering-v26/pages.txt:24930-24946``) and prints the
notes on its p. 8 (``docs/reference/help/engineering-v26/pages.txt:24973-24978``). The field list the
boxes come from is ch. 14 printed p. 108 of 187
(``docs/reference/help/engineering-v26/pages.txt:33596-33608``). The last test in this file reads
every one of those pages back from the chunk whose own footer names it:

* "If you summarize projects with the 'By calendar' option selected, then clear the checkbox and
  summarize projects again, the previously existing summary activity and resource spreads are not
  removed; you must remove them manually."
* "If no financial period calendars are defined, you can select the 'By financial period' option but
  data will not be summarized by financial period."

The second sentence was already satisfied: the run buckets nothing and reports
``financial-periods-not-defined``. The first was not. Before this file the register's only delete was
``write_period_rows``, scoped to the modes the stored section marks, so a cleared box left its rows
standing and there was no way — route, store, or dialog — to clear them. ``summarize.py`` stated the
rule correctly and the product offered no half of it.

These scenarios drive the removal through the layers that now carry it: the shared delete
(``remove_period_rows``), both stores, and ``DELETE /api/projects/<id>/p6/summarize/spreads`` on the
composed application. The privilege is the one G57530-01 p. 68 already pairs with this command
("Summarize Projects option … determines whether the profile will enable users to summarize data"),
so a profile without the box is refused by the same gate the run answers to, and the removal emits an
audit row naming its modes and its counts.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from construction_pm.administration_api import AdministrationAPI
from construction_pm.administration_application import AdministrationApplicationService
from construction_pm.administration_persistence import SQLiteAdministrationStore
from construction_pm.application.authorization import default_project_policy
from construction_pm.backend_p0.models import BackendScope
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.p6_summarize_periods import (
    SUMMARIZE_PERIOD_MODE_CALENDAR,
    SUMMARIZE_PERIOD_MODE_FINANCIAL,
    SummarizePeriods,
)
from construction_pm.privilege_gates import (
    PRIVILEGE_DENIED,
    GateDecision,
    route_privilege,
)
from construction_pm.summarize import (
    SUMMARIZE_NOTE_BOTH_MODES_CLEARED,
    SUMMARIZE_REMOVAL_RESULT_KIND,
    summarize_removal_from_payload,
)
from construction_pm.summarize_persistence import (
    ProjectSummaryError,
    SQLiteProjectSummaryStore,
    bind_removal_modes,
)
from construction_pm.summarize_postgres import PostgresProjectSummaryStore
from construction_pm.wbs_master_repository import SQLiteWBSMasterRepository, WBSParentKind, WBSMaster
from tests.test_summarize import (
    OTHER,
    PROJECT,
    REVISION,
    SUMMARIZE,
    TENANT,
    _add_financial_period,
    _add_period_row,
    _assign,
    _call,
    _create_activity,
    _fixture,
    _spreads,
    _store_section,
)
from tests.test_summarize_postgres import _Connection, _Result

SPREADS = f"{SUMMARIZE}/spreads"
NOW = datetime(2026, 12, 21, 9, 0, tzinfo=timezone.utc)

# One row per mode, in the shape ``bind_period_rows`` validates. A calendar row is keyed by its own
# first day (``SummarizePeriods.calendar_bucket_key``), a financial row by the dictionary's id, so the
# pair also shows that the delete is keyed on ``mode`` and on nothing else.
_CALENDAR_ROW = {
    "mode": SUMMARIZE_PERIOD_MODE_CALENDAR,
    "subject_kind": "wbs",
    "subject_id": "1",
    "period_key": "2026-01-05",
    "interval": "week",
    "period_start": "2026-01-05",
    "period_end": "2026-01-11",
    "metric": "units",
    "value": "8",
    "currency": "USD",
}
_FINANCIAL_ROW = {
    "mode": SUMMARIZE_PERIOD_MODE_FINANCIAL,
    "subject_kind": "wbs",
    "subject_id": "1",
    "period_key": "FP-1",
    "interval": None,
    "period_start": "2026-01-01",
    "period_end": "2026-01-31",
    "metric": "units",
    "value": "8",
    "currency": "USD",
}


def _store(connection: sqlite3.Connection) -> SQLiteProjectSummaryStore:
    store = SQLiteProjectSummaryStore(connection)
    store.initialize()
    return store


def _seed(connection: sqlite3.Connection, project_id: str = PROJECT) -> None:
    """Both modes' rows on one project, written the way a run writes them."""

    _store(connection).replace_periods(
        tenant_id=TENANT,
        project_id=project_id,
        modes=[SUMMARIZE_PERIOD_MODE_CALENDAR, SUMMARIZE_PERIOD_MODE_FINANCIAL],
        rows=[_CALENDAR_ROW, _FINANCIAL_ROW],
        summarized_at=NOW,
    )


def _modes(connection: sqlite3.Connection, project_id: str = PROJECT) -> dict[str, int]:
    rows = _store(connection).list_periods(tenant_id=TENANT, project_id=project_id)
    counts: dict[str, int] = {}
    for row in rows:
        counts[row["mode"]] = counts.get(row["mode"], 0) + 1
    return counts


class _HeldMatrixAdministration:
    """The deployment's Admin, Preferences API with one answer held still: the matrix's.

    Every other method, ``preferences`` included, is the real object's, so the section a run reads is
    the stored row rather than a stub's guess, while the box that decides this command answers what the
    scenario needs. That matters here: the refusal has to come from the route's own gate call, and the
    rows it protects have to have been written by the real run.
    """

    def __init__(self, real: AdministrationAPI, *, mutation_allowed: bool) -> None:
        self._real = real
        self.mutation_allowed = mutation_allowed
        self.routes: list[object] = []

    def __getattr__(self, name: str):
        return getattr(self._real, name)

    def mutation_gate(self, auth, *, route):  # noqa: ANN001 - the caller's own shape
        self.routes.append(route)
        return GateDecision(
            self.mutation_allowed,
            "profile-granted" if self.mutation_allowed else "profile-denied",
            route,
        )


class _AuditRecorder:
    def __init__(self) -> None:
        self.records: list[dict] = []

    def record(self, **kwargs) -> None:  # noqa: ANN003 - the recorder's keyword contract
        self.records.append(kwargs)

    def actions(self) -> list[str]:
        return [str(record.get("action")) for record in self.records]

    def for_action(self, action: str) -> dict:
        return next(record for record in self.records if record.get("action") == action)


def _seed_wbs(connection: sqlite3.Connection) -> None:
    """The tree ``_fixture`` plants when it opens the connection itself.

    Holding the gate from outside the app means passing a connection in, and the fixture then expects
    the WBS to be there already; without these three nodes no activity can be created on it.
    """

    repo = SQLiteWBSMasterRepository(connection)
    for project_id in (PROJECT, OTHER):
        scope = BackendScope(TENANT, project_id, REVISION)
        repo.save(WBSMaster(scope, "1", WBSParentKind.PROJECT, None, "1", "Project Root", 0))
        repo.save(WBSMaster(scope, "1.1", WBSParentKind.WBS, "1", "1.1", "Design", 1))
        repo.save(WBSMaster(scope, "1.1.1", WBSParentKind.WBS, "1.1", "1.1.1", "Build", 2))
    connection.commit()


def _gated_fixture(*, mutation_allowed: bool) -> dict:
    """The composed app, its matrix answer and its audit sink both read by the test."""

    connection = sqlite3.connect(":memory:")
    _seed_wbs(connection)
    admin_store = SQLiteAdministrationStore(connection)
    admin_store.initialize()
    held = _HeldMatrixAdministration(
        AdministrationAPI(
            AdministrationApplicationService(
                admin_store, default_project_policy(), SQLiteTransactionManager(connection)
            )
        ),
        mutation_allowed=mutation_allowed,
    )
    audit = _AuditRecorder()
    fixture = _fixture(
        connection=connection,
        administration=True,
        administration_api=held,
        audit_recorder=audit,
    )
    fixture["audit"] = audit
    fixture["gate"] = held
    return fixture


def _seeded_run(fixture) -> int:
    """One real run over the deployed route, so a removal has something to be about."""

    scope = _create_activity(fixture, PROJECT, "A-1", "1.1.1")
    _assign(fixture, scope, "AS-1", "A-1", units=Decimal("15"), currency="USD")
    _add_period_row(fixture, scope, "AS-1", "A-1", "R-1", "2026-01-05")
    _store_section(fixture, PROJECT, SummarizePeriods(resource_interval="month"))
    status, result = _call(fixture["app"], "POST", SUMMARIZE, body={})
    assert status == "200 OK", result
    _, catalogue = _call(fixture["app"], "GET", SUMMARIZE)
    stored = len(catalogue["spreads"])
    assert stored > 0
    return stored


# ------------------------------------------------------------------ the delete itself
def test_an_empty_selection_is_refused_rather_than_read_as_both() -> None:
    """Help names the cleared box's spreads, not "every spread"; an empty list is a caller bug."""

    with pytest.raises(ProjectSummaryError) as refused:
        bind_removal_modes([])
    assert refused.value.code == "PERIOD_MODES_REQUIRED"
    with pytest.raises(ProjectSummaryError) as blank:
        bind_removal_modes([SUMMARIZE_PERIOD_MODE_CALENDAR, "  "])
    # A blank name is a caller that lost a mode on the way, not an entry to ignore: silently dropping
    # it would delete the half the operator did not mean to name.
    assert blank.value.code == "INVALID_PERIOD_MODE"
    assert bind_removal_modes(["calendar", "calendar"]) == ["calendar"], "one click, one delete"


def test_an_unknown_mode_is_refused_before_anything_is_deleted() -> None:
    connection = sqlite3.connect(":memory:")
    _seed(connection)
    with pytest.raises(ProjectSummaryError) as refused:
        _store(connection).remove_periods(
            tenant_id=TENANT, project_id=PROJECT, modes=["weekly"]
        )
    assert refused.value.code == "INVALID_PERIOD_MODE"
    assert _modes(connection) == {"calendar": 1, "financial": 1}, "a refusal deletes nothing"


def test_the_sqlite_removal_deletes_only_the_mode_it_names() -> None:
    connection = sqlite3.connect(":memory:")
    _seed(connection)
    receipt = _store(connection).remove_periods(
        tenant_id=TENANT, project_id=PROJECT, modes=[SUMMARIZE_PERIOD_MODE_CALENDAR]
    )
    assert receipt["rows_removed"] == 1
    assert receipt["modes_removed"] == ["calendar"]
    assert receipt["rows_per_mode"] == {"calendar": 1}
    # The receipt states what stands, because ch. 11's sentence is about the rows that do.
    assert receipt["standing_per_mode"] == {"financial": 1}
    assert _modes(connection) == {"financial": 1}
    # "Last Summarized On" describes the roll, and a removal rolled nothing.
    assert receipt["record_revision"] == 0


def test_a_second_removal_reports_zero_rows_rather_than_failing() -> None:
    """The manual step is idempotent: a double click says "there was nothing left", not "error"."""

    connection = sqlite3.connect(":memory:")
    _seed(connection)
    store = _store(connection)
    store.remove_periods(
        tenant_id=TENANT, project_id=PROJECT, modes=[SUMMARIZE_PERIOD_MODE_CALENDAR]
    )
    again = store.remove_periods(
        tenant_id=TENANT, project_id=PROJECT, modes=[SUMMARIZE_PERIOD_MODE_CALENDAR]
    )
    assert again["rows_removed"] == 0
    assert again["rows_per_mode"] == {"calendar": 0}
    assert again["standing_per_mode"] == {"financial": 1}


def test_a_stale_revision_refuses_and_leaves_every_row_standing() -> None:
    connection = sqlite3.connect(":memory:")
    store = _store(connection)
    store.replace_rows(
        tenant_id=TENANT,
        project_id=PROJECT,
        rows=[{"wbs_id": "1", "level": 1}],
        summarized_at=NOW,
    )
    _seed(connection)
    with pytest.raises(ProjectSummaryError) as refused:
        store.remove_periods(
            tenant_id=TENANT,
            project_id=PROJECT,
            modes=[SUMMARIZE_PERIOD_MODE_CALENDAR],
            expected_revision=7,
        )
    assert refused.value.code == "SUMMARIZE_REVISION_CONFLICT"
    assert _modes(connection) == {"calendar": 1, "financial": 1}
    cleared = store.remove_periods(
        tenant_id=TENANT,
        project_id=PROJECT,
        modes=[SUMMARIZE_PERIOD_MODE_CALENDAR],
        expected_revision=1,
    )
    assert cleared["rows_removed"] == 1
    assert cleared["record_revision"] == 1, "the guard reads the revision; it does not move it"


def test_removal_never_reaches_another_projects_spreads() -> None:
    connection = sqlite3.connect(":memory:")
    _seed(connection)
    _seed(connection, OTHER)
    _store(connection).remove_periods(
        tenant_id=TENANT, project_id=PROJECT, modes=[SUMMARIZE_PERIOD_MODE_CALENDAR]
    )
    assert _modes(connection, OTHER) == {"calendar": 1, "financial": 1}


# ------------------------------------------------------------------ the PostgreSQL twin
def test_the_postgres_twin_deletes_per_mode_inside_one_transaction() -> None:
    connection = _Connection(
        _Result([(3,)]),  # the state row's record_revision
        _Result([(1,)]),  # COUNT of the calendar rows
        _Result(),  # DELETE calendar
        _Result([(4,)]),  # COUNT of the financial rows
        _Result(),  # DELETE financial
        _Result([("financial", 4)]),  # what stands afterwards
    )
    receipt = PostgresProjectSummaryStore(connection).remove_periods(  # type: ignore[arg-type]
        tenant_id=TENANT,
        project_id=PROJECT,
        modes=[SUMMARIZE_PERIOD_MODE_CALENDAR, SUMMARIZE_PERIOD_MODE_FINANCIAL],
    )
    assert receipt["rows_removed"] == 5
    assert receipt["rows_per_mode"] == {"calendar": 1, "financial": 4}
    assert receipt["standing_per_mode"] == {"financial": 4}
    assert receipt["record_revision"] == 3, "the register's own revision, reported and not moved"
    joined = connection.joined()
    assert "%s" in joined and "?" not in joined, "the twin binds the PostgreSQL way"
    assert joined.count("DELETE FROM project_summary_periods") == 2
    assert "GROUP BY mode" in joined
    # One count and one delete per named mode, then the read-back — never one statement for both
    # modes, which is what lets the receipt say which mode lost how many rows.
    assert [sql.split()[0] for sql in connection.statements()] == [
        "SELECT", "SELECT", "DELETE", "SELECT", "DELETE", "SELECT",
    ]
    assert [(sql.split()[0], params[-1]) for sql, params in connection.calls if "mode=%s" in sql] == [
        ("SELECT", "calendar"), ("DELETE", "calendar"),
        ("SELECT", "financial"), ("DELETE", "financial"),
    ], "each mode is counted, then deleted, then the next — never one blind delete for both"
    # The whole removal is one transaction, so a reader never sees one mode gone and the next standing,
    # and the state read that guards it happens outside the transaction the writes live in.
    assert connection.events == [
        "statement",
        "begin",
        "statement",
        "statement",
        "statement",
        "statement",
        "statement",
        "commit",
    ]


def test_the_postgres_twin_refuses_on_revision_before_it_deletes() -> None:
    connection = _Connection(_Result([(3,)]))  # the state row's record_revision
    with pytest.raises(ProjectSummaryError) as refused:
        PostgresProjectSummaryStore(connection).remove_periods(  # type: ignore[arg-type]
            tenant_id=TENANT,
            project_id=PROJECT,
            modes=[SUMMARIZE_PERIOD_MODE_CALENDAR],
            expected_revision=2,
        )
    assert refused.value.code == "SUMMARIZE_REVISION_CONFLICT"
    assert [sql for sql, _ in connection.calls] == [
        "SELECT record_revision FROM project_summarize_state WHERE tenant_id = %s AND project_id = %s"
    ]
    assert "begin" not in connection.events, "a refusal opens no transaction"


# ------------------------------------------------------------------ the request contract
def test_the_removal_body_is_validated_by_the_run_validator_rules() -> None:
    assert summarize_removal_from_payload({"modes": ["calendar"], "expected_revision": 4}) == {
        "modes": ["calendar"],
        "expected_revision": 4,
    }
    for payload, code in (
        # A body with no ``modes`` key is a client that does not speak this contract; a body with an
        # empty list is the operator clicking Remove with nothing checked. Both refuse, and neither is
        # read as "both", which is why the two codes differ.
        ({}, "SUMMARIZE_REQUEST_INVALID"),
        ({"modes": []}, "SUMMARIZE_REMOVAL_MODES_REQUIRED"),
        ({"modes": ["weekly"]}, "SUMMARIZE_PERIOD_MODE_INVALID"),
        ({"modes": "calendar"}, "SUMMARIZE_REQUEST_INVALID"),
        ({"modes": ["calendar", "  "]}, "SUMMARIZE_REQUEST_INVALID"),
        ({"modes": ["calendar"], "expected_revision": "four"}, "SUMMARIZE_REQUEST_INVALID"),
        ({"modes": ["calendar"], "scope": "all_projects"}, "SUMMARIZE_REQUEST_UNKNOWN_FIELDS"),
        ({"modes": ["calendar"], "contract_version": "p6-summarize.v9"},
         "SUMMARIZE_CONTRACT_VERSION_UNSUPPORTED"),
    ):
        with pytest.raises(ValueError) as refused:
            summarize_removal_from_payload(payload)
        assert str(refused.value) == code, payload


# ------------------------------------------------------------------ the four-stage witness
def test_the_cleared_box_orphans_are_removed_only_by_the_manual_route() -> None:
    """Summarize → clear the box → summarize again → remove. Each stage is the deployed route.

    Stages one to three are the sentence's own sequence and pin that the run cannot do the removal;
    stage four is the capability this unit adds. The financial rows are carried alongside so the
    removal's scope is proved rather than assumed.
    """

    fixture = _fixture(administration=True, financial=True)
    app = fixture["app"]
    scope = _create_activity(fixture, PROJECT, "A-1", "1.1.1")
    _assign(fixture, scope, "AS-1", "A-1", units=Decimal("15"), currency="USD")
    _add_period_row(fixture, scope, "AS-1", "A-1", "R-1", "2026-01-05")
    _add_period_row(fixture, scope, "AS-1", "A-1", "R-1", "2026-02-02")
    _add_financial_period(fixture, scope, "FP-1", "2026-01-01", "2026-01-31")
    _add_financial_period(fixture, scope, "FP-2", "2026-02-01", "2026-02-28")

    # Stage 1 — both boxes marked, so one run writes both modes.
    _store_section(
        fixture,
        PROJECT,
        SummarizePeriods(
            wbs_interval="week",
            resource_interval="month",
            by_financial_period=True,
        ),
    )
    status, first = _call(app, "POST", SUMMARIZE, body={})
    assert status == "200 OK", first
    assert first["period_modes_selected"] == ["calendar", "financial"]
    assert first["spreads_written"] > 0
    _, after_first = _call(app, "GET", SUMMARIZE)
    written = after_first["spreads"]
    assert {row["mode"] for row in written} == {"calendar", "financial"}
    calendar_before = len(_spreads(after_first, mode="calendar"))
    financial_before = len(_spreads(after_first, mode="financial"))
    assert calendar_before and financial_before

    # Stage 2 and 3 — the administrator clears both boxes and summarizes again.
    _store_section(
        fixture,
        PROJECT,
        SummarizePeriods(by_calendar=False, by_financial_period=False),
    )
    status, again = _call(app, "POST", SUMMARIZE, body={})
    assert status == "200 OK", again
    assert again["spreads_written"] == 0
    assert again["period_notes"] == [SUMMARIZE_NOTE_BOTH_MODES_CLEARED]
    _, still_there = _call(app, "GET", SUMMARIZE)
    assert still_there["spreads"] == written, "the spreads are not removed"

    # Stage 4 — the manual removal, with the revision the read above carried.
    revision = still_there["project"]["record_revision"]
    status, receipt = _call(
        app,
        "DELETE",
        SPREADS,
        body={"modes": [SUMMARIZE_PERIOD_MODE_CALENDAR], "expected_revision": revision},
    )
    assert status == "200 OK", receipt
    assert receipt["kind"] == SUMMARIZE_REMOVAL_RESULT_KIND
    assert receipt["project_id"] == PROJECT
    assert receipt["modes_removed"] == ["calendar"]
    assert receipt["rows_removed"] == calendar_before
    assert receipt["rows_per_mode"] == {"calendar": calendar_before}
    assert receipt["standing_per_mode"] == {"financial": financial_before}
    assert receipt["record_revision"] == revision, "the roll's own revision is untouched"

    _, catalogue = _call(app, "GET", SUMMARIZE)
    assert len(_spreads(catalogue, mode="financial")) == financial_before
    assert _spreads(catalogue, mode="calendar") == []
    # The cleared box still stands: removal deletes rows, it does not edit the administrator's section.
    assert catalogue["summarize_periods"]["by_calendar"] is False
    assert [row["wbs_id"] for row in catalogue["rollup"]] == ["1", "1.1", "1.1.1"]
    assert catalogue["project"]["record_revision"] == revision


def test_removing_both_modes_empties_the_register_and_says_so() -> None:
    fixture = _fixture(administration=True, financial=True)
    app = fixture["app"]
    scope = _create_activity(fixture, PROJECT, "A-1", "1.1.1")
    _assign(fixture, scope, "AS-1", "A-1", units=Decimal("15"), currency="USD")
    _add_period_row(fixture, scope, "AS-1", "A-1", "R-1", "2026-01-05")
    _add_financial_period(fixture, scope, "FP-1", "2026-01-01", "2026-01-31")
    _store_section(
        fixture, PROJECT, SummarizePeriods(resource_interval="month", by_financial_period=True)
    )
    _call(app, "POST", SUMMARIZE, body={})
    _, before = _call(app, "GET", SUMMARIZE)
    stored = len(before["spreads"])
    assert stored > 0

    status, receipt = _call(
        app,
        "DELETE",
        SPREADS,
        body={"modes": [SUMMARIZE_PERIOD_MODE_CALENDAR, SUMMARIZE_PERIOD_MODE_FINANCIAL]},
    )
    assert status == "200 OK", receipt
    assert receipt["rows_removed"] == stored
    assert receipt["standing_per_mode"] == {}
    _, after = _call(app, "GET", SUMMARIZE)
    assert after["spreads"] == []
    assert after["spreads_truncated"] is False


def test_a_project_with_nothing_stored_answers_zero_rows_and_writes_no_invention() -> None:
    fixture = _fixture(administration=True)
    status, receipt = _call(
        fixture["app"], "DELETE", SPREADS, body={"modes": [SUMMARIZE_PERIOD_MODE_CALENDAR]}
    )
    assert status == "200 OK", receipt
    assert receipt["rows_removed"] == 0
    assert receipt["modes_removed"] == ["calendar"]
    assert receipt["standing_per_mode"] == {}
    assert receipt["record_revision"] == 0, "no register row, so no revision to claim"


# ------------------------------------------------------------------ privilege and audit
def test_the_removal_answers_to_the_box_that_owns_the_command() -> None:
    """G57530-01 p. 68: the Summarize Projects box decides this command, including its delete."""

    route = route_privilege("DELETE", SPREADS)
    assert route is not None
    assert route.key == "project.summarize_projects"
    assert route.v26_page == 488
    assert route_privilege("GET", SPREADS) is None, "the dialog's reads stay on the ordinary read"


def test_a_profile_without_the_box_is_refused_and_keeps_every_row() -> None:
    """The same box that owns the run owns the delete, and a refusal writes no audit fiction.

    The run happens while the profile holds the box, then the box is taken away: what is under test is
    the removal meeting the matrix, not a route that was never able to store anything.
    """

    fixture = _gated_fixture(mutation_allowed=True)
    stored = _seeded_run(fixture)
    app = fixture["app"]
    held = fixture["gate"]
    audit = fixture["audit"]
    held.routes.clear()
    audit.records.clear()
    held.mutation_allowed = False

    status, refused = _call(app, "DELETE", SPREADS, body={"modes": ["calendar"]})
    assert status == "403 Forbidden", refused
    assert refused["code"] == PRIVILEGE_DENIED
    assert refused["details"]["privilege"] == "project.summarize_projects"
    assert refused["details"]["reason"] == "profile-denied"
    assert held.routes, "the refusal came from the matrix call, not from a hand-written branch"
    assert {route.key for route in held.routes} == {"project.summarize_projects"}
    _, after = _call(app, "GET", SUMMARIZE)
    assert len(after["spreads"]) == stored, "a refusal deletes nothing"
    assert audit.actions() == ["privilege.denied"], refused


def test_a_granted_removal_is_audited_with_its_modes_and_counts() -> None:
    fixture = _gated_fixture(mutation_allowed=True)
    _seeded_run(fixture)
    app = fixture["app"]
    audit = fixture["audit"]
    audit.records.clear()

    status, receipt = _call(app, "DELETE", SPREADS, body={"modes": ["calendar"]})
    assert status == "200 OK", receipt
    record = audit.for_action("summarize.spreads.removed")
    assert record["tenant_id"] == TENANT
    assert record["project_id"] == PROJECT
    assert record["actor_user_id"] == "u1"
    assert record["entity_kind"] == "summary_spreads"
    assert record["detail"]["modes"] == ["calendar"]
    assert record["detail"]["rows_removed"] > 0
    assert record["detail"]["standing_per_mode"] == {}
    assert audit.actions() == ["summarize.spreads.removed"], "one click, one audit row"


# ------------------------------------------------------------------ refusals on the seam
def test_the_subroute_answers_the_run_its_own_verb_never_had() -> None:
    fixture = _fixture(administration=True)
    for method in ("GET", "POST", "PUT"):
        status, _ = _call(fixture["app"], method, SPREADS, body={} if method == "POST" else None)
        assert status == "405 Method Not Allowed", method
    status, _ = _call(fixture["app"], "GET", f"{SUMMARIZE}/rollup")
    assert status == "405 Method Not Allowed"


def test_a_body_the_contract_does_not_know_is_refused_without_touching_the_register() -> None:
    fixture = _fixture(administration=True)
    app = fixture["app"]
    scope = _create_activity(fixture, PROJECT, "A-1", "1.1.1")
    _assign(fixture, scope, "AS-1", "A-1", units=Decimal("15"), currency="USD")
    _add_period_row(fixture, scope, "AS-1", "A-1", "R-1", "2026-01-05")
    _store_section(fixture, PROJECT, SummarizePeriods(resource_interval="month"))
    _call(app, "POST", SUMMARIZE, body={})
    _, before = _call(app, "GET", SUMMARIZE)
    stored = len(before["spreads"])
    assert stored > 0

    for body, code in (
        ({"modes": []}, "SUMMARIZE_REMOVAL_MODES_REQUIRED"),
        ({"modes": ["weekly"]}, "SUMMARIZE_PERIOD_MODE_INVALID"),
        ({"modes": ["calendar"], "extra": 1}, "SUMMARIZE_REQUEST_UNKNOWN_FIELDS"),
        ({"modes": ["calendar"], "expected_revision": 99}, "SUMMARIZE_REVISION_CONFLICT"),
    ):
        status, result = _call(app, "DELETE", SPREADS, body=body)
        expected = "409 Conflict" if code == "SUMMARIZE_REVISION_CONFLICT" else "400 Bad Request"
        assert status == expected, (body, status, result)
        assert result["code"] == code, (body, result)
    _, after = _call(app, "GET", SUMMARIZE)
    assert len(after["spreads"]) == stored


# ------------------------------------------------------------------ the authority, read back
REPO_ROOT = Path(__file__).resolve().parents[1]
ENGINEERING_CORPUS = REPO_ROOT / "docs" / "reference" / "help" / "engineering-v26" / "pages.txt"
ADMINISTRATION_CORPUS = (
    REPO_ROOT / "docs" / "reference" / "help" / "administration-v26" / "pages.txt"
)

REMOVAL_SENTENCE = (
    "If you summarize projects with the 'By calendar' option selected, then clear the checkbox and "
    "summarize projects again, the previously existing summary activity and resource spreads are not "
    "removed; you must remove them manually."
)
RUNTIME_SENTENCE = (
    "If you choose to summarize by both calendar and financial period intervals, the runtime of "
    "summarizer jobs will increase."
)
EMPTY_DICTIONARY_SENTENCE = (
    "If no financial period calendars are defined, you can select the 'By financial period' option "
    "but data will not be summarized by financial period."
)
SECTION_STEP = (
    "In the 'Select summarization periods' section, choose how you want to summarize and store "
    "resource data: By calendar, By financial period, or both."
)
BY_CALENDAR_FIELD = (
    "By calendar: Choose this option if you want to summarize and store activity and resource "
    "spreads according to the calendar intervals you specify in the WBS Level and Resource/Role "
    "Assignment Level fields. This option is selected by default."
)
WBS_LEVEL_FIELD = (
    "WBS Level: Choose the time interval, such as week or month, for storing summarized activity data."
)
ROLE_LEVEL_FIELD = (
    "Resource/Role Assignment Level: Choose the time interval, such as week or month, for storing "
    "summarized resource data."
)


def _corpus_chunks(path: Path) -> list[str]:
    """The document's pages, whitespace-normalised so a sentence wrapped over lines compares whole."""

    return [
        " ".join(chunk.split())
        for chunk in path.read_text(encoding="utf-8", errors="replace").split("\f")
    ]


def _corpus_page(
    chunks: list[str], printed: int, chapter_pages: int, chapter: int | None = None
) -> str:
    """The one chunk whose own footer reads ``Page <printed> of <chapter_pages>``.

    G57535-02 numbers every chapter from one, so "Page 10 of 31" is on the shelf twice - the
    Project Bar Chart chapter and the Summary Service chapter. Where that happens the chapter's
    own running head is what makes the page addressable, and an unaddressable page is a failure
    rather than a first hit.
    """

    marker = f"Page {printed} of {chapter_pages}"
    hits = [
        index
        for index, chunk in enumerate(chunks)
        if marker in chunk and (chapter is None or f"Chapter {chapter}" in chunk)
    ]
    where = f" in ch. {chapter}" if chapter is not None else ""
    assert len(hits) == 1, f"{marker}{where}: {len(hits)} chunks of {chapter_pages}"
    return chunks[hits[0]]


def test_the_pages_that_owe_this_unit_carry_their_sentences() -> None:
    """Every sentence this unit ships is on the page this file cites, and not on its neighbours.

    Both guides are read: G57530-01's "Set global summarization options (P6 Professional Only)"
    runs over printed pp. 5-6 of 7, and G57535-02 carries the same procedure and the same three
    notes twice - ch. 11 printed pp. 9-10 of 31 and ch. 12 printed p. 8 of 49. The removal sentence
    this unit exists for is on the note page in all three places and nowhere else in either corpus.
    The Options-tab field list the four controls are labelled from is ch. 14 printed p. 108 of 187;
    printed pp. 107 and 109 are its neighbours and carry neither the section nor its fields.
    """

    assert ADMINISTRATION_CORPUS.exists(), ADMINISTRATION_CORPUS
    assert ENGINEERING_CORPUS.exists(), ENGINEERING_CORPUS

    admin = _corpus_chunks(ADMINISTRATION_CORPUS)
    engineering = _corpus_chunks(ENGINEERING_CORPUS)

    procedure = _corpus_page(admin, 5, 7)
    assert "Set global summarization options (P6 Professional Only)" in procedure, procedure[:200]
    assert "1. Choose Admin, Preferences." in procedure
    assert "2. Select the Options tab." in procedure
    assert SECTION_STEP in procedure
    notes = _corpus_page(admin, 6, 7)
    for sentence in (REMOVAL_SENTENCE, RUNTIME_SENTENCE, EMPTY_DICTIONARY_SENTENCE):
        assert sentence in notes, sentence[:60]
    # The step page prints the controls and no Note, so the sentence cannot be cited from p. 5.
    assert REMOVAL_SENTENCE not in procedure
    assert REMOVAL_SENTENCE not in _corpus_page(admin, 7, 7)

    # G57535-02's Tools chapter, where the section's own page break falls inside the step: p. 9
    # carries the section, p. 10 carries the three notes.
    eng_ch11_p9 = _corpus_page(engineering, 9, 31, chapter=11)
    assert SECTION_STEP in eng_ch11_p9, eng_ch11_p9[:200]
    assert REMOVAL_SENTENCE not in eng_ch11_p9
    eng_ch11_p10 = _corpus_page(engineering, 10, 31, chapter=11)
    for sentence in (REMOVAL_SENTENCE, RUNTIME_SENTENCE, EMPTY_DICTIONARY_SENTENCE):
        assert sentence in eng_ch11_p10, sentence[:60]
    eng_ch12_p8 = _corpus_page(engineering, 8, 49, chapter=12)
    assert REMOVAL_SENTENCE in eng_ch12_p8, eng_ch12_p8[:200]

    fields = _corpus_page(engineering, 108, 187)
    assert "Options tab" in fields, fields[:200]
    for label in (BY_CALENDAR_FIELD, WBS_LEVEL_FIELD, ROLE_LEVEL_FIELD):
        assert label in fields, label[:60]
    assert "By financial period: Select this option" in fields
    assert REMOVAL_SENTENCE not in fields
    for neighbour in (107, 109):
        chunk = _corpus_page(engineering, neighbour, 187)
        assert BY_CALENDAR_FIELD not in chunk, neighbour
        assert "Select summarization periods" not in chunk, neighbour

    # Not floating elsewhere in either corpus: one page of G57530-01 and two pages of G57535-02 -
    # the Tools chapter's note page and the Administration chapter's copy - carry the sentence.
    admin_hits = [index for index, chunk in enumerate(admin) if REMOVAL_SENTENCE in chunk]
    engineering_hits = [index for index, chunk in enumerate(engineering) if REMOVAL_SENTENCE in chunk]
    assert len(admin_hits) == 1, admin_hits
    assert admin[admin_hits[0]] == notes
    assert sorted(engineering_hits) == sorted(
        [engineering.index(eng_ch11_p10), engineering.index(eng_ch12_p8)]
    ), engineering_hits

