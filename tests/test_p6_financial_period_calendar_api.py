from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path

import pytest

from construction_pm.application.authorization import (
    AuthorizationContext,
    AuthorizationError,
    default_project_policy,
)
from construction_pm.p6_financial_period_calendar_api import (
    FINANCIAL_PERIOD_CALENDAR_WRITE_PRIVILEGE,
    P6_FINANCIAL_PERIOD_CALENDAR_API_VERSION,
    P6FinancialPeriodCalendarAPI,
)
from construction_pm.p6_financial_period_calendar_repository import (
    P6FinancialPeriodCalendar,
    P6FinancialPeriodCalendarApplicationService,
    SQLiteP6FinancialPeriodCalendarRepository,
)

TENANT = "t1"


class TransactionManager:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection

    @contextmanager
    def transaction(self):
        try:
            yield
            self.connection.commit()
        except Exception:
            self.connection.rollback()
            raise


def auth(*, tenant_id: str = TENANT, role: str = "planner") -> AuthorizationContext:
    return AuthorizationContext(
        tenant_id=tenant_id,
        project_id="p1",
        user_id="u1",
        roles=frozenset({role}),
    )


def calendar(calendar_id="fy", name="Fiscal Year", *, is_default=False) -> P6FinancialPeriodCalendar:
    return P6FinancialPeriodCalendar(TENANT, calendar_id, name, is_default)


def api(*, privilege: bool | None = True) -> P6FinancialPeriodCalendarAPI:
    connection = sqlite3.connect(":memory:")
    repository = SQLiteP6FinancialPeriodCalendarRepository(connection)
    service = P6FinancialPeriodCalendarApplicationService(repository, TransactionManager(connection))
    check = None if privilege is None else (lambda _context, _key: privilege)
    return P6FinancialPeriodCalendarAPI(service, default_project_policy(), check)


def schema() -> dict:
    path = (
        Path(__file__).parents[1]
        / "shared/contracts/p6-financial-period-calendar-api.v1.schema.json"
    )
    return json.loads(path.read_text(encoding="utf-8"))


def branch(document: dict, kind: str) -> dict:
    return next(
        item for item in document["oneOf"] if item["properties"]["kind"]["const"] == kind
    )


def test_a_named_calendar_is_stored_and_answers_the_contract() -> None:
    document = schema()
    instance = api()
    created = instance.save(calendar(), auth_context=auth())

    assert created["contract_version"] == P6_FINANCIAL_PERIOD_CALENDAR_API_VERSION
    assert document["properties"]["contract_version"]["const"] == P6_FINANCIAL_PERIOD_CALENDAR_API_VERSION
    assert created["kind"] == "p6_financial_period_calendar"
    assert created["tenant_id"] == TENANT
    assert created["financial_period_calendar"] == {
        "calendar_id": "fy",
        "name": "Fiscal Year",
        "is_default": False,
    }
    assert sorted(created) == sorted([*document["required"], *branch(document, "p6_financial_period_calendar")["required"]])
    assert instance.get(TENANT, "fy", auth_context=auth()) == created


def test_the_register_lists_every_calendar_and_names_the_one_default() -> None:
    document = schema()
    instance = api()
    instance.save(calendar("fy", "Fiscal Year", is_default=True), auth_context=auth())
    instance.save(calendar("q", "Quarterly"), auth_context=auth())

    listed = instance.list(TENANT, auth_context=auth())
    assert listed["kind"] == "p6_financial_period_calendar_list"
    assert sorted(listed) == sorted(
        [*document["required"], *branch(document, "p6_financial_period_calendar_list")["required"]]
    )
    assert [
        item["financial_period_calendar"]["calendar_id"] for item in listed["financial_period_calendars"]
    ] == ["fy", "q"]
    assert listed["default_calendar_id"] == "fy"

    # p.21 step 4 speaks of "the default financial period calendar", singular.
    instance.save(calendar("q", "Quarterly", is_default=True), auth_context=auth())
    again = instance.list(TENANT, auth_context=auth())
    assert again["default_calendar_id"] == "q"
    assert [
        item["financial_period_calendar"]["is_default"]
        for item in again["financial_period_calendars"]
    ] == [False, True]


def test_an_empty_register_is_a_legal_answer() -> None:
    document = schema()
    instance = api()
    listed = instance.list(TENANT, auth_context=auth())
    assert listed["financial_period_calendars"] == []
    assert listed["default_calendar_id"] is None
    assert document["properties"]["financial_period_calendars"]["minItems"] == 0


def test_reads_and_writes_are_authorized_and_confined_to_one_organization() -> None:
    instance = api()
    with pytest.raises(AuthorizationError, match="CROSS_SCOPE_ACCESS"):
        instance.save(calendar(), auth_context=auth(tenant_id="other"))
    # The register is readable with the window's ordinary read grant; writing it
    # needs the write grant, so a viewer sees the calendars but cannot add one.
    assert instance.list(TENANT, auth_context=auth(role="viewer"))["kind"] == (
        "p6_financial_period_calendar_list"
    )
    with pytest.raises(AuthorizationError, match="authorization denied"):
        instance.save(calendar(), auth_context=auth(role="viewer"))
    with pytest.raises(AuthorizationError, match="authorization denied"):
        instance.list(TENANT, auth_context=auth(role="nobody"))
    with pytest.raises(AuthorizationError, match="INVALID_TENANT_ID"):
        instance.list(" ", auth_context=auth())

    instance.save(calendar("fy", "Fiscal Year", is_default=True), auth_context=auth())
    # One register per organization: every identity of the tenant reads the same rows,
    # and another tenant's session sees none of them.
    assert [
        item["financial_period_calendar"]["name"]
        for item in instance.list(TENANT, auth_context=auth(role="project_admin"))[
            "financial_period_calendars"
        ]
    ] == ["Fiscal Year"]
    assert instance.list("t2", auth_context=auth(tenant_id="t2"))["financial_period_calendars"] == []
    with pytest.raises(AuthorizationError, match="CROSS_SCOPE_ACCESS"):
        instance.list("t2", auth_context=auth())


def test_a_write_needs_the_privilege_the_help_page_names() -> None:
    # p.24: "You must have the Add/Edit/Delete Financial Period Calendars global
    # privilege to add or edit data in the Financial Periods dialog box."
    instance = api(privilege=False)
    with pytest.raises(AuthorizationError, match=FINANCIAL_PERIOD_CALENDAR_WRITE_PRIVILEGE):
        instance.save(calendar(), auth_context=auth())
    with pytest.raises(AuthorizationError, match=FINANCIAL_PERIOD_CALENDAR_WRITE_PRIVILEGE):
        instance.assign(TENANT, "p1", "fy", auth_context=auth())
    with pytest.raises(AuthorizationError, match=FINANCIAL_PERIOD_CALENDAR_WRITE_PRIVILEGE):
        instance.unassign(TENANT, "p1", auth_context=auth())
    assert FINANCIAL_PERIOD_CALENDAR_WRITE_PRIVILEGE.startswith("global.")

    # Reads stay open: the note gates adding or editing, not reading the register.
    reading = api(privilege=False)
    assert reading.list(TENANT, auth_context=auth())["kind"] == "p6_financial_period_calendar_list"
    assert reading.get(TENANT, "anything", auth_context=auth()) is None

    # A runtime that cannot answer the privilege question keeps the project grant as
    # its only gate, which is how the other Administration registers behave today.
    unguarded = api(privilege=None)
    assert unguarded.save(calendar(), auth_context=auth())["kind"] == "p6_financial_period_calendar"


def test_assigning_a_project_answers_with_the_calendar_now_in_force() -> None:
    document = schema()
    instance = api()
    instance.save(calendar("fy", "Fiscal Year", is_default=True), auth_context=auth())
    instance.save(calendar("q", "Quarterly"), auth_context=auth())

    assigned = instance.assign(TENANT, "p1", "q", auth_context=auth())
    assert assigned["kind"] == "p6_financial_period_calendar_assignment"
    assert assigned["assigned"] is True
    assert assigned["calendar_id"] == "q"
    assert assigned["financial_period_calendar"]["name"] == "Quarterly"
    assert sorted(assigned) == sorted(
        [
            *document["required"],
            *branch(document, "p6_financial_period_calendar_assignment")["required"],
            "financial_period_calendar",
        ]
    )

    effective = instance.effective(TENANT, "p1", auth_context=auth())
    assert effective["calendar_id"] == "q"
    assert effective["assigned"] is True

    # Ch.14: the default is what a project "which does not have a financial period
    # calendar assigned" gets.
    other = instance.effective(TENANT, "p2", auth_context=auth())
    assert other["calendar_id"] == "fy"
    assert other["assigned"] is False
    assert "financial_period_calendar" not in other or other["financial_period_calendar"]["calendar_id"] == "fy"

    unassigned = instance.unassign(TENANT, "p1", auth_context=auth())
    assert unassigned["assigned"] is False  # nothing of its own is in force anymore
    assert unassigned["calendar_id"] is None
    assert instance.effective(TENANT, "p1", auth_context=auth())["calendar_id"] == "fy"


def test_a_modify_that_names_only_a_new_title_leaves_the_default_alone() -> None:
    # p.22 step 2 selects the calendar and clicks Modify; the Default box is not part
    # of that sentence, so an answer that quietly reported it cleared would be a lie.
    instance = api()
    instance.save(calendar("fy", "Fiscal Year", is_default=True), auth_context=auth())

    renamed = instance.save(calendar("fy", "Fiscal Year 2026"), auth_context=auth())
    assert renamed["financial_period_calendar"] == {
        "calendar_id": "fy",
        "name": "Fiscal Year 2026",
        "is_default": True,
    }
    assert instance.list(TENANT, auth_context=auth())["default_calendar_id"] == "fy"

    # Marking another one default moves it, which is the only way the register changes.
    instance.save(calendar("q", "Quarterly", is_default=True), auth_context=auth())
    assert instance.list(TENANT, auth_context=auth())["default_calendar_id"] == "q"
    assert instance.get(TENANT, "fy", auth_context=auth())["financial_period_calendar"][
        "is_default"
    ] is False


def test_every_answer_key_the_api_emits_is_declared_by_the_contract() -> None:
    # The contract closes extra properties, so a key the API starts sending without
    # declaring it would make the window's own answer invalid.
    document = schema()
    declared = set(document["properties"])
    kinds = set(document["properties"]["kind"]["enum"])
    instance = api()
    answers = (
        instance.save(calendar("fy", "Fiscal Year", is_default=True), auth_context=auth()),
        instance.list(TENANT, auth_context=auth()),
        instance.assign(TENANT, "p1", "fy", auth_context=auth()),
        instance.effective(TENANT, "p1", auth_context=auth()),
        instance.unassign(TENANT, "p1", auth_context=auth()),
        instance.effective(TENANT, "p1", auth_context=auth()),
        instance.delete(TENANT, "fy", auth_context=auth(), has_periods=lambda *_args: False),
    )
    for answer in answers:
        assert set(answer) <= declared, answer
        assert answer["kind"] in kinds, answer
        branch(document, answer["kind"])  # every emitted kind has its own branch


def test_a_project_cannot_be_assigned_a_calendar_that_is_not_in_the_register() -> None:
    instance = api()
    instance.save(calendar("fy"), auth_context=auth())
    with pytest.raises(ValueError, match="P6_FINANCIAL_PERIOD_CALENDAR_NOT_FOUND"):
        instance.assign(TENANT, "p1", "nope", auth_context=auth())
    assert instance.effective(TENANT, "p1", auth_context=auth())["assigned"] is False
    with pytest.raises(AuthorizationError, match="authorization denied"):
        instance.assign(TENANT, "p1", "fy", auth_context=auth(role="viewer"))


def test_a_calendar_without_periods_deletes_and_the_acknowledgement_says_so() -> None:
    document = schema()
    instance = api()
    instance.save(calendar("fy"), auth_context=auth())

    result = instance.delete(TENANT, "fy", auth_context=auth(), has_periods=lambda *_args: False)
    assert result["kind"] == "p6_financial_period_calendar_delete"
    assert result["deleted"] is True
    assert result["calendar_id"] == "fy"
    assert sorted(result) == sorted(
        [*document["required"], *branch(document, "p6_financial_period_calendar_delete")["required"]]
    )
    assert instance.list(TENANT, auth_context=auth())["financial_period_calendars"] == []
    with pytest.raises(AuthorizationError, match=FINANCIAL_PERIOD_CALENDAR_WRITE_PRIVILEGE):
        api(privilege=False).delete(
            TENANT, "fy", auth_context=auth(), has_periods=lambda *_args: False
        )


def test_a_calendar_whose_register_still_holds_periods_survives_the_delete() -> None:
    instance = api()
    instance.save(calendar("fy", is_default=True), auth_context=auth())

    with pytest.raises(ValueError, match="FINANCIAL_PERIOD_CALENDAR_HAS_PERIODS"):
        instance.delete(TENANT, "fy", auth_context=auth(), has_periods=lambda *_args: True)

    assert instance.get(TENANT, "fy", auth_context=auth()) is not None
    assert instance.list(TENANT, auth_context=auth())["default_calendar_id"] == "fy"
