"""Admin, Consent Notices as G57535-02 describes the storage behind the dialog.

Every assertion in this file is pinned to a printed page of the help, because the
behaviour it checks is only observable through those pages:

* ch.12 printed p.2 (Configuring Consent Notices): "Select a consent type from the
  list", "Enter and format the text for the consent notice in the Consent Message
  area", "Select Enable Consent Notice to allow the notice to be shown to users of
  the selected consent type."
* ch.12 printed p.3 (Auditing Consent Notices): the Status of User Acceptance tab
  emails "users who have rejected or not responded", prints "a list of all users and
  their consent status", and "To reset all users status of this consent notice type,
  click Forget All User Acceptance."
* ch.14 printed p.38 (Consent Notice tab - Admin Preferences): the five consent
  types - Add resources, Add users, Download data, Login page, Visualizer login -
  plus "Once a user has accepted a consent notice type, they will no longer see that
  consent notice unless the text has been modified since the last time they accepted
  the consent notice."
* ch.14 printed p.168 (Status of User Acceptance tab): "Status: Shows whether the
  user has Accepted, Rejected, or Not Responded to this consent notice type" and
  "Forget All User Acceptance: Sets the acceptance status for all users to Not
  Responded for this consent notice type."
* ch.14 printed p.112 (Personal Information tab - User Preferences): "Forget User
  Acceptance: Click this button if you want to withdraw your previous agreements to
  consent notices."
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from datetime import datetime, timezone

import pytest

from construction_pm.administration_application import (
    AdministrationApplicationService,
    AdministrationAuthorizationError,
)
from construction_pm.administration_persistence import (
    CONSENT_DECISIONS,
    CONSENT_STATUS_UNRESPONDED,
    CONSENT_TYPE_LABELS,
    CONSENT_TYPES,
    AdministrationPersistenceError,
    AdministrationRevisionConflict,
    ConsentAcceptance,
    ConsentNotice,
    PostgresAdministrationStore,
    SQLiteAdministrationStore,
    consent_text_hash,
)
from construction_pm.application.authorization import (
    AuthorizationContext,
    default_project_policy,
)
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import DEMO_USERS_BY_ROLE
from tests.test_user_directory_http import OWNER
from tests.test_user_directory_http import PROJECT as HTTP_PROJECT
from tests.test_user_directory_http import _request
from tests.test_postgres_administration_store import FakeConnection, Result

TENANT = "T-1"
PROJECT = "P-1"
NOW = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)
STAMP = "2026-12-06T12:00:00+00:00"


def _store() -> SQLiteAdministrationStore:
    store = SQLiteAdministrationStore(sqlite3.connect(":memory:"))
    store.initialize()
    return store


def _service_store():
    """A real SQLite register plus the transaction manager the service expects."""

    connection = sqlite3.connect(":memory:")
    store = SQLiteAdministrationStore(connection)
    store.initialize()
    service = AdministrationApplicationService(
        store, default_project_policy(), SQLiteTransactionManager(connection)
    )
    return service, connection


def _admin(user_id: str = "admin-1") -> AuthorizationContext:
    return AuthorizationContext(
        tenant_id=TENANT,
        project_id=PROJECT,
        user_id=user_id,
        roles=frozenset({"project_admin"}),
    )


def _member(user_id: str = "u-1") -> AuthorizationContext:
    # A project member who can read the project but has no administration rights.
    return AuthorizationContext(
        tenant_id=TENANT,
        project_id=PROJECT,
        user_id=user_id,
        roles=frozenset({"planner"}),
    )


def _notice(**overrides) -> ConsentNotice:
    payload = {
        "tenant_id": TENANT,
        "project_id": PROJECT,
        "consent_type": "login_page",
        "message": "P6 stores your personal information.",
        "is_enabled": True,
    }
    payload.update(overrides)
    return ConsentNotice(**payload)


def _answer(user_id: str, decision: str, **overrides) -> ConsentAcceptance:
    payload = {
        "tenant_id": TENANT,
        "project_id": PROJECT,
        "consent_type": "login_page",
        "user_id": user_id,
        "decision": decision,
        "responded_at": STAMP,
        "responded_by": user_id,
    }
    payload.update(overrides)
    return ConsentAcceptance(**payload)


def _save(store: SQLiteAdministrationStore, notice: ConsentNotice, revision: int = 0):
    return store.save_consent_notice(
        notice, expected_revision=revision, actor_id="admin-1", occurred_at=NOW
    )


# ------------------------------------------------------- the printed consent types


def test_the_consent_type_list_is_the_one_the_dialog_prints() -> None:
    """ch.14 printed p.38 names five types and nothing else."""

    assert CONSENT_TYPES == (
        "add_resources",
        "add_users",
        "download_data",
        "login_page",
        "visualizer_login",
    )
    assert [CONSENT_TYPE_LABELS[key] for key in CONSENT_TYPES] == [
        "Add resources",
        "Add users",
        "Download data",
        "Login page",
        "Visualizer login",
    ]
    # ch.14 printed p.168 reports three states, two of which are answers.
    assert CONSENT_DECISIONS == ("accepted", "rejected")
    assert CONSENT_STATUS_UNRESPONDED not in CONSENT_DECISIONS


def test_only_the_printed_types_can_be_configured() -> None:
    """A category nobody prints in the Consent Type list cannot be stored."""

    store = _store()
    with pytest.raises(AdministrationPersistenceError) as caught:
        _save(store, _notice(consent_type="cookies", message="x"))
    assert "INVALID_ADMIN_CONSENT_TYPE" in str(caught.value)


# ------------------------------------------------------------ the Consent Notice tab


def test_the_consent_register_is_created_when_the_store_is_built() -> None:
    store = _store()
    names = {
        row[0]
        for row in store.connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        ).fetchall()
    }
    assert {
        "project_administration_consent_notice",
        "project_administration_consent_acceptance",
    } <= names
    store.initialize()  # rebuilding the register is quiet


def test_saving_a_notice_writes_the_message_and_the_enable_flag() -> None:
    """p.2 step 4a-4b: the Consent Message area and Enable Consent Notice."""

    store = _store()
    stored = _save(store, _notice())
    assert stored.revision == 1
    assert stored.is_enabled is True
    assert stored.updated_by == "admin-1"
    read = store.read_consent_notice(TENANT, PROJECT, "login_page")
    assert read is not None and read.message == stored.message
    assert store.list_consent_notices(TENANT, PROJECT) == (stored,)


def test_a_type_nobody_configured_has_no_row() -> None:
    """Enable consent notice is off until an administrator saves the tab."""

    store = _store()
    assert store.read_consent_notice(TENANT, PROJECT, "add_users") is None
    assert store.consent_user_status(TENANT, PROJECT, "add_users", "u-1") == (
        CONSENT_STATUS_UNRESPONDED
    )


def test_enabling_a_notice_without_message_is_refused() -> None:
    """A blank Consent Message would ask for consent to nothing (p.2 step 4b)."""

    store = _store()
    with pytest.raises(AdministrationPersistenceError) as caught:
        _save(store, _notice(message="   "))
    assert "ADMIN_CONSENT_MESSAGE_REQUIRED" in str(caught.value)
    # The same text is legal while the notice stays switched off.
    stored = _save(store, _notice(message="draft", is_enabled=False))
    assert stored.is_enabled is False


def test_a_stale_editor_loses_the_write_to_the_newer_one() -> None:
    store = _store()
    _save(store, _notice())
    with pytest.raises(AdministrationRevisionConflict) as caught:
        _save(store, _notice(message="Second editor"), revision=0)
    assert "ADMIN_CONSENT_REVISION_CONFLICT" in str(caught.value)
    read = store.read_consent_notice(TENANT, PROJECT, "login_page")
    assert read is not None and read.message == "P6 stores your personal information."


def test_each_write_audits_the_text_it_stored() -> None:
    """The audit hash is what makes the re-prompt rule reviewable after the fact."""

    store = _store()
    first = _save(store, _notice())
    second = _save(store, _notice(message="Edited wording"), revision=1)
    assert second.text_hash == consent_text_hash("Edited wording")
    events = store.audit_history(TENANT, PROJECT)
    writes = [event for event in events if event.entity_kind == "consent_notice"]
    assert {(event.action, event.details) for event in writes} == {
        ("created", f"{first.text_hash} enabled"),
        ("updated", f"{second.text_hash} enabled"),
    }


# ---------------------------------------------------- the answers users give (p.38)


def test_recording_an_answer_keeps_the_text_the_user_was_shown() -> None:
    store = _store()
    notice = _save(store, _notice())
    answer = store.record_consent_acceptance(_answer("u-1", "accepted"))
    assert answer.accepted_text_hash == notice.text_hash
    assert store.consent_user_status(TENANT, PROJECT, "login_page", "u-1") == "accepted"


def test_an_answer_for_an_unconfigured_type_is_refused() -> None:
    store = _store()
    with pytest.raises(AdministrationPersistenceError) as caught:
        store.record_consent_acceptance(_answer("u-1", "accepted"))
    assert "ADMIN_CONSENT_NOTICE_NOT_FOUND" in str(caught.value)


def test_editing_the_text_makes_every_previous_answer_lapse() -> None:
    """p.38: the notice returns "unless the text has been modified since the last
    time they accepted"."""

    store = _store()
    _save(store, _notice())
    store.record_consent_acceptance(_answer("u-1", "accepted"))
    assert store.consent_user_status(TENANT, PROJECT, "login_page", "u-1") == "accepted"
    _save(store, _notice(message="Materially different wording"), revision=1)
    assert (
        store.consent_user_status(TENANT, PROJECT, "login_page", "u-1")
        == CONSENT_STATUS_UNRESPONDED
    )
    # Re-accepting binds the user to the new text and restores the answer.
    store.record_consent_acceptance(_answer("u-1", "accepted"))
    assert store.consent_user_status(TENANT, PROJECT, "login_page", "u-1") == "accepted"


def test_re_answering_replaces_the_earlier_decision() -> None:
    store = _store()
    _save(store, _notice())
    store.record_consent_acceptance(_answer("u-1", "rejected"))
    assert store.consent_user_status(TENANT, PROJECT, "login_page", "u-1") == "rejected"
    store.record_consent_acceptance(_answer("u-1", "accepted"))
    assert store.consent_user_status(TENANT, PROJECT, "login_page", "u-1") == "accepted"
    assert len(store.list_consent_acceptances(TENANT, PROJECT, "login_page")) == 1


# ------------------------------------------- Status of User Acceptance tab (p.168)


def test_the_grid_reports_the_three_printed_states() -> None:
    store = _store()
    _save(store, _notice())
    store.record_consent_acceptance(_answer("u-1", "accepted"))
    store.record_consent_acceptance(_answer("u-2", "rejected"))
    # A row whose answer was given to other wording, which is what an edit to the
    # Consent Message leaves behind (p.38).
    store.connection.execute(
        """INSERT INTO project_administration_consent_acceptance
               (tenant_id, project_id, consent_type, user_id, decision,
                responded_at, responded_by, accepted_text_hash)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (TENANT, PROJECT, "login_page", "u-3", "accepted", STAMP, "u-3", "0" * 32),
    )
    grid = dict(
        (user, status)
        for user, status, _ in store.list_user_consent_status(
            TENANT, PROJECT, "login_page"
        )
    )
    assert grid == {
        "u-1": "accepted",
        "u-2": "rejected",
        # Answered against other text, so Not Responded, per p.38.
        "u-3": CONSENT_STATUS_UNRESPONDED,
    }
    # Modified Date is the date the user answered, not the date of the notice.
    dates = {
        user: when
        for user, _, when in store.list_user_consent_status(
            TENANT, PROJECT, "login_page"
        )
    }
    assert dates["u-1"] == STAMP


def test_forget_all_resets_one_type_and_leaves_the_others() -> None:
    """p.168: "for all users to Not Responded for this consent notice type"."""

    store = _store()
    _save(store, _notice())
    _save(store, _notice(consent_type="download_data", message="Exporting leaves P6."))
    store.record_consent_acceptance(_answer("u-1", "accepted"))
    store.record_consent_acceptance(_answer("u-2", "rejected"))
    store.record_consent_acceptance(
        _answer("u-1", "accepted", consent_type="download_data")
    )
    removed = store.forget_all_consent_acceptance(
        tenant_id=TENANT,
        project_id=PROJECT,
        consent_type="login_page",
        actor_id="admin-1",
        occurred_at=NOW,
    )
    assert removed == 2
    assert store.list_user_consent_status(TENANT, PROJECT, "login_page") == ()
    assert (
        store.consent_user_status(TENANT, PROJECT, "login_page", "u-1")
        == CONSENT_STATUS_UNRESPONDED
    )
    # The other consent type keeps its answer.
    assert (
        store.consent_user_status(TENANT, PROJECT, "download_data", "u-1")
        == "accepted"
    )
    events = [
        event
        for event in store.audit_history(TENANT, PROJECT)
        if event.action == "forget_all"
    ]
    assert [
        (event.entity_kind, event.entity_id, event.details) for event in events
    ] == [("consent_notice", "login_page", "2")]


def test_forget_user_acceptance_withdraws_one_users_answer() -> None:
    """p.112: the user withdraws their own agreements from User Preferences."""

    store = _store()
    _save(store, _notice())
    _save(store, _notice(consent_type="add_users", message="Adding users."))
    store.record_consent_acceptance(_answer("u-1", "accepted"))
    store.record_consent_acceptance(
        _answer("u-1", "accepted", consent_type="add_users")
    )
    assert (
        store.forget_consent_acceptance(
            tenant_id=TENANT,
            project_id=PROJECT,
            consent_type="login_page",
            user_id="u-1",
            actor_id="u-1",
            occurred_at=NOW,
        )
        is True
    )
    assert (
        store.consent_user_status(TENANT, PROJECT, "login_page", "u-1")
        == CONSENT_STATUS_UNRESPONDED
    )
    assert (
        store.consent_user_status(TENANT, PROJECT, "add_users", "u-1") == "accepted"
    )
    # Withdrawing twice reports that there was nothing left to withdraw.
    assert store.forget_consent_acceptance(
        tenant_id=TENANT,
        project_id=PROJECT,
        consent_type="login_page",
        user_id="u-1",
        actor_id="u-1",
        occurred_at=NOW,
    ) is False


# ------------------------------------------------------------- postgres twin (p.168)


def test_the_postgres_register_creates_the_same_two_relations() -> None:
    connection = FakeConnection()
    PostgresAdministrationStore(connection).initialize()
    created = {
        sql.split("IF NOT EXISTS")[1].split("(")[0].strip()
        for sql, _ in connection.calls
        if sql.strip().upper().startswith("CREATE TABLE")
    }
    assert {
        "project_administration_consent_notice",
        "project_administration_consent_acceptance",
    } <= created
    consent_sql = [
        sql
        for sql, _ in connection.calls
        if "consent" in sql and sql.strip().upper().startswith("CREATE TABLE")
    ]
    assert any("accepted_text_hash" in sql for sql in consent_sql)
    assert not any("?" in sql for sql in consent_sql)


def test_the_postgres_twin_writes_placeholders_and_no_implicit_commit() -> None:
    connection = FakeConnection(
        Result(),  # no notice stored yet
        Result(),  # INSERT of the notice
        Result(),  # audit row
    )
    store = PostgresAdministrationStore(connection)
    stored = store.save_consent_notice(
        _notice(), expected_revision=0, actor_id="admin-1", occurred_at=NOW
    )
    assert stored.revision == 1
    sql, params = connection.calls[1]
    assert "?" not in sql and sql.count("%s") == 8
    assert params[:3] == (TENANT, PROJECT, "login_page")
    assert params[3] == "P6 stores your personal information."
    assert params[4] == 1  # Enable Consent Notice as an integer column
    # The application transaction owns the commit; the store never asks for one.
    assert "commit" not in "".join(sql for sql, _ in connection.calls).lower()


def test_the_postgres_twin_binds_the_answer_to_the_stored_text() -> None:
    notice = _notice()
    connection = FakeConnection(
        Result([(notice.consent_type, notice.message, 1, 1, STAMP, "admin-1")]),
        Result(),  # INSERT ... ON CONFLICT
        Result(),  # audit row
    )
    store = PostgresAdministrationStore(connection)
    answer = store.record_consent_acceptance(_answer("u-1", "accepted"))
    assert answer.accepted_text_hash == notice.text_hash
    sql, params = connection.calls[1]
    assert "ON CONFLICT (tenant_id, project_id, consent_type, user_id)" in sql
    assert params == (
        TENANT,
        PROJECT,
        "login_page",
        "u-1",
        "accepted",
        STAMP,
        "u-1",
        notice.text_hash,
    )


def test_the_postgres_forget_all_is_scoped_to_one_consent_type() -> None:
    connection = FakeConnection(Result(rowcount=3), Result())
    removed = PostgresAdministrationStore(
        connection
    ).forget_all_consent_acceptance(
        tenant_id=TENANT,
        project_id=PROJECT,
        consent_type="visualizer_login",
        actor_id="admin-1",
        occurred_at=NOW,
    )
    assert removed == 3
    sql, params = connection.calls[0]
    assert "DELETE FROM project_administration_consent_acceptance" in sql
    assert params == (TENANT, PROJECT, "visualizer_login")


# ------------------------------------------------------------------ the service


def test_the_service_lists_every_printed_type() -> None:
    """The Consent Type list shows all five, configured or not (ch.14 printed p.38)."""

    service, _ = _service_store()
    rows = service.consent_notices(
        tenant_id=TENANT, project_id=PROJECT, context=_member()
    )
    assert tuple(row.consent_type for row in rows) == CONSENT_TYPES
    assert all(row.revision == 0 and row.is_enabled is False for row in rows)
    assert rows[3].label == "Login page"


def test_saving_a_notice_needs_the_admin_permission_and_the_matching_actor() -> None:
    service, _ = _service_store()
    with pytest.raises(AdministrationAuthorizationError) as caught:
        service.save_consent_notice(
            _notice(),
            expected_revision=0,
            context=_member(),
            actor_id="u-1",
            occurred_at=NOW,
        )
    assert "ADMIN_PERMISSION_DENIED" in str(caught.value)
    with pytest.raises(AdministrationAuthorizationError) as mismatch:
        service.save_consent_notice(
            _notice(),
            expected_revision=0,
            context=_admin("admin-1"),
            actor_id="someone-else",
            occurred_at=NOW,
        )
    assert "ADMIN_ACTOR_MISMATCH" in str(mismatch.value)
    # Nothing was written by either refusal.
    assert service.consent_notices(
        tenant_id=TENANT, project_id=PROJECT, context=_admin()
    )[0].revision == 0


def test_the_service_writes_the_message_and_the_enable_flag_together() -> None:
    """ch.12 printed p.2 step 4a-4b are saved as one tab write."""

    service, _ = _service_store()
    stored = service.save_consent_notice(
        _notice(),
        expected_revision=0,
        context=_admin(),
        actor_id="admin-1",
        occurred_at=NOW,
    )
    assert (stored.revision, stored.is_enabled) == (1, True)
    read = service.consent_notice(
        tenant_id=TENANT,
        project_id=PROJECT,
        consent_type="login_page",
        context=_admin(),
    )
    assert read.message == "P6 stores your personal information."


def test_an_answer_requires_an_enabled_notice() -> None:
    """p.38: an unchecked Enable consent notice is never shown, so it is never answered."""

    service, _ = _service_store()
    with pytest.raises(AdministrationPersistenceError) as caught:
        service.record_consent_answer(
            tenant_id=TENANT,
            project_id=PROJECT,
            consent_type="login_page",
            decision="accepted",
            context=_member("u-1"),
            occurred_at=NOW,
        )
    assert "ADMIN_CONSENT_NOTICE_DISABLED" in str(caught.value)
    service.save_consent_notice(
        _notice(is_enabled=False),
        expected_revision=0,
        context=_admin(),
        actor_id="admin-1",
        occurred_at=NOW,
    )
    with pytest.raises(AdministrationPersistenceError) as still:
        service.record_consent_answer(
            tenant_id=TENANT,
            project_id=PROJECT,
            consent_type="login_page",
            decision="accepted",
            context=_member("u-1"),
            occurred_at=NOW,
        )
    assert "ADMIN_CONSENT_NOTICE_DISABLED" in str(still.value)


def test_the_status_read_answers_what_a_gated_action_asks() -> None:
    """consent_status is what Login page and Download data check before proceeding."""

    service, _ = _service_store()
    service.save_consent_notice(
        _notice(),
        expected_revision=0,
        context=_admin(),
        actor_id="admin-1",
        occurred_at=NOW,
    )
    gate = service.consent_status(
        tenant_id=TENANT,
        project_id=PROJECT,
        consent_type="login_page",
        context=_member("u-1"),
    )
    assert gate["required"] is True and gate["accepted"] is False
    assert gate["status"] == CONSENT_STATUS_UNRESPONDED
    assert gate["label"] == "Login page"
    assert gate["message"] == "P6 stores your personal information."

    service.record_consent_answer(
        tenant_id=TENANT,
        project_id=PROJECT,
        consent_type="login_page",
        decision="accepted",
        context=_member("u-1"),
        occurred_at=NOW,
    )
    accepted = service.consent_status(
        tenant_id=TENANT,
        project_id=PROJECT,
        consent_type="login_page",
        context=_member("u-1"),
    )
    assert accepted["accepted"] is True and accepted["status"] == "accepted"

    # The wording changes, so the same user has to be asked again (p.38).
    service.save_consent_notice(
        _notice(message="We also share your details with auditors."),
        expected_revision=1,
        context=_admin(),
        actor_id="admin-1",
        occurred_at=NOW,
    )
    lapsed = service.consent_status(
        tenant_id=TENANT,
        project_id=PROJECT,
        consent_type="login_page",
        context=_member("u-1"),
    )
    assert lapsed["status"] == CONSENT_STATUS_UNRESPONDED
    assert lapsed["text_hash"] == consent_text_hash(
        "We also share your details with auditors."
    )
    # Another user is unaffected by the first users answer.
    other = service.consent_status(
        tenant_id=TENANT,
        project_id=PROJECT,
        consent_type="login_page",
        context=_member("u-2"),
    )
    assert other["status"] == CONSENT_STATUS_UNRESPONDED

    # Switching the notice off removes the requirement entirely.
    service.save_consent_notice(
        _notice(message="We also share your details with auditors.", is_enabled=False),
        expected_revision=2,
        context=_admin(),
        actor_id="admin-1",
        occurred_at=NOW,
    )
    off = service.consent_status(
        tenant_id=TENANT,
        project_id=PROJECT,
        consent_type="login_page",
        context=_member("u-1"),
    )
    assert off["required"] is False


def test_forget_all_is_an_admin_action_scoped_to_one_type() -> None:
    service, _ = _service_store()
    service.save_consent_notice(
        _notice(),
        expected_revision=0,
        context=_admin(),
        actor_id="admin-1",
        occurred_at=NOW,
    )
    service.save_consent_notice(
        _notice(consent_type="download_data", message="Exporting leaves P6."),
        expected_revision=0,
        context=_admin(),
        actor_id="admin-1",
        occurred_at=NOW,
    )
    for consent_type in ("login_page", "download_data"):
        service.record_consent_answer(
            tenant_id=TENANT,
            project_id=PROJECT,
            consent_type=consent_type,
            decision="accepted",
            context=_member("u-1"),
            occurred_at=NOW,
        )
    with pytest.raises(AdministrationAuthorizationError):
        service.forget_all_consent_acceptance(
            tenant_id=TENANT,
            project_id=PROJECT,
            consent_type="login_page",
            context=_member("u-1"),
            actor_id="u-1",
            occurred_at=NOW,
        )
    result = service.forget_all_consent_acceptance(
        tenant_id=TENANT,
        project_id=PROJECT,
        consent_type="login_page",
        context=_admin(),
        actor_id="admin-1",
        occurred_at=NOW,
    )
    assert result == {"forgotten": True, "consent_type": "login_page", "reset_users": 1}
    assert (
        service.consent_status(
            tenant_id=TENANT,
            project_id=PROJECT,
            consent_type="login_page",
            context=_member("u-1"),
        )["status"]
        == CONSENT_STATUS_UNRESPONDED
    )
    # The other type keeps its answer (p.168: "for this consent notice type").
    assert (
        service.consent_status(
            tenant_id=TENANT,
            project_id=PROJECT,
            consent_type="download_data",
            context=_member("u-1"),
        )["status"]
        == "accepted"
    )


def test_a_user_withdraws_their_own_agreements_across_the_types() -> None:
    """ch.14 printed p.112: the button withdraws agreements, plural, of that user."""

    service, _ = _service_store()
    for consent_type in ("login_page", "add_resources"):
        service.save_consent_notice(
            _notice(consent_type=consent_type, message=f"Consent for {consent_type}."),
            expected_revision=0,
            context=_admin(),
            actor_id="admin-1",
            occurred_at=NOW,
        )
        service.record_consent_answer(
            tenant_id=TENANT,
            project_id=PROJECT,
            consent_type=consent_type,
            decision="accepted",
            context=_member("u-1"),
            occurred_at=NOW,
        )
    service.record_consent_answer(
        tenant_id=TENANT,
        project_id=PROJECT,
        consent_type="login_page",
        decision="rejected",
        context=_member("u-2"),
        occurred_at=NOW,
    )
    withdrawn = service.forget_consent_answer(
        tenant_id=TENANT,
        project_id=PROJECT,
        context=_member("u-1"),
        occurred_at=NOW,
    )
    assert withdrawn["withdrawn"] is True
    assert withdrawn["scope"] == "all"
    assert set(withdrawn["consent_types"]) == {"login_page", "add_resources"}
    for consent_type in ("login_page", "add_resources"):
        assert (
            service.consent_status(
                tenant_id=TENANT,
                project_id=PROJECT,
                consent_type=consent_type,
                context=_member("u-1"),
            )["status"]
            == CONSENT_STATUS_UNRESPONDED
        )
    # Another users answer survives, and a second withdrawal reports nothing to do.
    assert (
        service.consent_status(
            tenant_id=TENANT,
            project_id=PROJECT,
            consent_type="login_page",
            context=_member("u-2"),
        )["status"]
        == "rejected"
    )
    again = service.forget_consent_answer(
        tenant_id=TENANT,
        project_id=PROJECT,
        context=_member("u-1"),
        occurred_at=NOW,
    )
    assert again["withdrawn"] is False


# ------------------------------------------------------------------ the HTTP surface

_ADMIN_BASE = f"/api/projects/{HTTP_PROJECT}/administration"


def _http(runtime, method: str, path: str, *, body=None, cookie: str):
    """Drive the real routes, filters included.

    ``tests.test_administration_api._request`` pins QUERY_STRING to the empty
    string, and the app builds the routed path from ``PATH_INFO`` alone
    (http/wsgi.py:51), so a ``?consent_type=`` filter written into the path would
    be dropped before the consent routes read it. This helper is the one that
    splits it correctly.
    """

    return _request(runtime.app, method, path, body=body, cookie=cookie)


def test_the_http_tab_lists_the_five_printed_types(tmp_path) -> None:
    """GET /administration/consent/notices is the Consent Type list of p.38."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        status, body = _http(
            runtime,
            "GET",
            f"{_ADMIN_BASE}/consent/notices",
            cookie=admin.session_id,
        )
        assert status == 200, body[:400]
        payload = json.loads(body)
        assert [row["consent_type"] for row in payload["notices"]] == list(CONSENT_TYPES)
        assert [row["label"] for row in payload["notices"]] == [
            "Add resources",
            "Add users",
            "Download data",
            "Login page",
            "Visualizer login",
        ]
        # Nothing configured yet: the tab shows disabled drafts, not empty rows.
        assert all(row["revision"] == 0 and row["is_enabled"] is False
                   for row in payload["notices"])
    finally:
        runtime.close()


def test_configuring_a_notice_over_http_then_what_the_user_sees(tmp_path) -> None:
    """Enable consent notice decides whether the notice is shown at all (p.38)."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        viewer = runtime.sessions.create(DEMO_USERS_BY_ROLE["viewer"])

        # A member cannot configure the dialog.
        status, body = _http(
            runtime,
            "PUT",
            f"{_ADMIN_BASE}/consent/login_page",
            body={"message": "x", "is_enabled": True, "expected_revision": 0},
            cookie=viewer.session_id,
        )
        assert status == 403, body[:300]

        # Answering before the notice exists has no dialog to come from.
        status, body = _http(
            runtime,
            "POST",
            f"{_ADMIN_BASE}/consent/answer",
            body={"consent_type": "login_page", "decision": "accepted"},
            cookie=viewer.session_id,
        )
        assert status == 400, body[:300]
        assert b"ADMIN_CONSENT_NOTICE_DISABLED" in body

        status, body = _http(
            runtime,
            "PUT",
            f"{_ADMIN_BASE}/consent/login_page",
            body={
                "message": "P6 records your personal information.",
                "is_enabled": True,
                "expected_revision": 0,
            },
            cookie=admin.session_id,
        )
        assert status == 200, body[:400]
        saved = json.loads(body)
        assert saved["revision"] == 1 and saved["is_enabled"] is True

        status, body = _http(
            runtime,
            "GET",
            f"{_ADMIN_BASE}/consent/status?consent_type=login_page",
            cookie=viewer.session_id,
        )
        gate = json.loads(body)
        assert status == 200 and gate["required"] is True
        assert gate["status"] == CONSENT_STATUS_UNRESPONDED
        assert gate["message"] == "P6 records your personal information."

        status, body = _http(
            runtime,
            "POST",
            f"{_ADMIN_BASE}/consent/answer",
            body={"consent_type": "login_page", "decision": "accepted"},
            cookie=viewer.session_id,
        )
        assert status == 200, body[:300]
        answer = json.loads(body)
        assert answer["decision"] == "accepted"
        assert answer["accepted_text_hash"] == saved["text_hash"]

        status, body = _http(
            runtime,
            "GET",
            f"{_ADMIN_BASE}/consent/status?consent_type=login_page",
            cookie=viewer.session_id,
        )
        assert json.loads(body)["accepted"] is True

        # Editing the wording sends every user back to the dialog (p.38).
        _http(
            runtime,
            "PUT",
            f"{_ADMIN_BASE}/consent/login_page",
            body={
                "message": "P6 records and shares your personal information.",
                "is_enabled": True,
                "expected_revision": 1,
            },
            cookie=admin.session_id,
        )
        status, body = _http(
            runtime,
            "GET",
            f"{_ADMIN_BASE}/consent/status?consent_type=login_page",
            cookie=viewer.session_id,
        )
        lapsed = json.loads(body)
        assert lapsed["status"] == CONSENT_STATUS_UNRESPONDED
        assert lapsed["text_hash"] == consent_text_hash(
            "P6 records and shares your personal information."
        )
    finally:
        runtime.close()


def test_the_acceptance_grid_joins_the_users_it_must_show(tmp_path) -> None:
    """ch.14 printed p.168 lists Personal Name, Status, Modified Date, Email, Phone."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        viewer = runtime.sessions.create(DEMO_USERS_BY_ROLE["viewer"])
        _http(
            runtime,
            "PUT",
            f"{_ADMIN_BASE}/consent/download_data",
            body={
                "message": "Exporting leaves P6 with your data.",
                "is_enabled": True,
                "expected_revision": 0,
            },
            cookie=admin.session_id,
        )
        _http(
            runtime,
            "POST",
            f"{_ADMIN_BASE}/consent/answer",
            body={"consent_type": "download_data", "decision": "rejected"},
            cookie=viewer.session_id,
        )
        status, body = _http(
            runtime,
            "GET",
            f"{_ADMIN_BASE}/consent/acceptance?consent_type=download_data",
            cookie=admin.session_id,
        )
        assert status == 200, body[:400]
        grid = json.loads(body)
        assert grid["consent_type"] == "download_data"
        assert grid["directory_available"] is True
        columns = {key for row in grid["rows"] for key in row}
        assert {
            "user_id",
            "personal_name",
            "status",
            "responded_at",
            "email",
            "office_phone",
        } <= columns
        by_user = {row["user_id"]: row for row in grid["rows"]}
        viewer_row = by_user[DEMO_USERS_BY_ROLE["viewer"].user_id]
        assert viewer_row["status"] == "rejected"
        assert viewer_row["responded_at"]
        # The preview personas are Admin > Users accounts: the identity seed projects
        # ``storage.DEMO_USERS`` into ``identity_users`` (preview/identity_accounts.py), so the
        # Personal Name column carries the persona's own English label rather than an invented
        # string, and it is not the bare id the window falls back to for nobody.
        assert viewer_row["personal_name"] == DEMO_USERS_BY_ROLE["viewer"].label_en
        assert viewer_row["personal_name"] != viewer_row["user_id"]
        assert grid["counts"]["rejected"] == 1
        assert grid["counts"][CONSENT_STATUS_UNRESPONDED] == len(grid["rows"]) - 1
        seeded_unresponded = grid["counts"][CONSENT_STATUS_UNRESPONDED]

        # A real account of the register (Admin > Users, G57530-01 ch.8) is listed
        # with its identity columns and the third state, never left out.
        owner = runtime.sessions.create(OWNER).session_id
        status, body = _http(
            runtime,
            "POST",
            f"{_ADMIN_BASE}/users",
            body={
                "login_name": "consent.witness",
                "personal_name": "Consent Witness",
                "password": "Consent-2026",
                "email": "consent.witness@cubi.example",
                "office_phone": "+98 21 8800 4321",
            },
            cookie=owner,
        )
        assert status == 200, body[:400]
        account = json.loads(body)["user"]
        status, body = _http(
            runtime,
            "GET",
            f"{_ADMIN_BASE}/consent/acceptance?consent_type=download_data",
            cookie=admin.session_id,
        )
        grid = json.loads(body)
        witness = {row["user_id"]: row for row in grid["rows"]}[account["user_id"]]
        assert witness == {
            "user_id": account["user_id"],
            "personal_name": "Consent Witness",
            "email": "consent.witness@cubi.example",
            "office_phone": "+98 21 8800 4321",
            "status": CONSENT_STATUS_UNRESPONDED,
            "responded_at": "",
        }
        # One account added through the window is exactly one more Not Responded row beside the
        # seeded directory's. The count is read rather than written because the seeded half is the
        # identity projection, and this row's claim is about the third state, not about how many
        # personas the preview ships.
        assert grid["counts"][CONSENT_STATUS_UNRESPONDED] == seeded_unresponded + 1
        assert grid["counts"]["rejected"] == 1
        # The test account is removed again, so the register is left as it was.
        status, body = _http(
            runtime,
            "DELETE",
            f"{_ADMIN_BASE}/users/{account['user_id']}",
            cookie=owner,
        )
        assert status == 200, body[:300]
        status, body = _http(
            runtime,
            "GET",
            f"{_ADMIN_BASE}/consent/acceptance?consent_type=download_data",
            cookie=admin.session_id,
        )
        after = json.loads(body)
        assert account["user_id"] not in {
            row["user_id"] for row in after["rows"]
        }
        # The register is left exactly as the seeded directory had it, which is the half a
        # count-only check would miss: the row is gone from the grid and from its tallies.
        assert after["counts"][CONSENT_STATUS_UNRESPONDED] == seeded_unresponded
    finally:
        runtime.close()


def test_forget_all_and_the_user_withdrawal_over_http(tmp_path) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        viewer = runtime.sessions.create(DEMO_USERS_BY_ROLE["viewer"])
        for consent_type in ("login_page", "visualizer_login"):
            _http(
                runtime,
                "PUT",
                f"{_ADMIN_BASE}/consent/{consent_type}",
                body={
                    "message": f"Consent for {consent_type}.",
                    "is_enabled": True,
                    "expected_revision": 0,
                },
                cookie=admin.session_id,
            )
            _http(
                runtime,
                "POST",
                f"{_ADMIN_BASE}/consent/answer",
                body={"consent_type": consent_type, "decision": "accepted"},
                cookie=viewer.session_id,
            )

        # A member may not reset the whole register.
        status, body = _http(
            runtime,
            "POST",
            f"{_ADMIN_BASE}/consent/forget-all",
            body={"consent_type": "login_page"},
            cookie=viewer.session_id,
        )
        assert status == 403, body[:300]

        status, body = _http(
            runtime,
            "POST",
            f"{_ADMIN_BASE}/consent/forget-all",
            body={"consent_type": "login_page"},
            cookie=admin.session_id,
        )
        assert status == 200, body[:300]
        assert json.loads(body)["reset_users"] == 1

        # Only the named type was reset (p.168: "for this consent notice type").
        status, body = _http(
            runtime,
            "GET",
            f"{_ADMIN_BASE}/consent/status?consent_type=visualizer_login",
            cookie=viewer.session_id,
        )
        assert json.loads(body)["status"] == "accepted"
        status, body = _http(
            runtime,
            "GET",
            f"{_ADMIN_BASE}/consent/status?consent_type=login_page",
            cookie=viewer.session_id,
        )
        assert json.loads(body)["status"] == CONSENT_STATUS_UNRESPONDED

        # The user-side button withdraws the remaining agreement (p.112).
        status, body = _http(
            runtime,
            "POST",
            f"{_ADMIN_BASE}/consent/forget",
            body={},
            cookie=viewer.session_id,
        )
        assert status == 200, body[:300]
        withdrawn = json.loads(body)
        assert withdrawn["scope"] == "all"
        assert withdrawn["consent_types"] == ["visualizer_login"]
        status, body = _http(
            runtime,
            "GET",
            f"{_ADMIN_BASE}/consent/status?consent_type=visualizer_login",
            cookie=viewer.session_id,
        )
        assert json.loads(body)["status"] == CONSENT_STATUS_UNRESPONDED
    finally:
        runtime.close()

# ------------------------------------ the Email button of that tab (ch.12 printed p.3)


def test_the_email_button_records_the_audience_it_names() -> None:
    """ch.12 printed p.3: "To email users who have rejected or not responded to
    a consent notice click Email."

    The page names the button and its audience and says nothing about what the
    platform then does, so the platform's answer is the record of the request: which
    notice type, which administrator, how many users the tab was naming. Delivery
    would need the mail settings the register has no row for (row 113).
    """

    store = _store()
    _save(store, _notice())
    recorded = store.record_consent_email_request(
        tenant_id=TENANT,
        project_id=PROJECT,
        consent_type="login_page",
        actor_id="admin-1",
        occurred_at=NOW,
        recipients=("u-1", "u-2", "u-3"),
    )
    assert recorded == 3
    emails = [
        event
        for event in store.audit_history(TENANT, PROJECT)
        if event.action == "email"
    ]
    assert [
        (event.entity_kind, event.entity_id, event.actor_id, event.revision, event.details)
        for event in emails
    ] == [("consent_notice", "login_page", "admin-1", 1, "3")]
    # Recording a request moves nobody's status: the tab still reads the same rows.
    assert dict(
        (user, status)
        for user, status, _ in store.list_user_consent_status(
            TENANT, PROJECT, "login_page"
        )
    ) == {}


def test_emailing_the_audience_is_an_admin_action_claiming_no_delivery() -> None:
    service, _ = _service_store()
    service.save_consent_notice(
        _notice(),
        expected_revision=0,
        context=_admin(),
        actor_id="admin-1",
        occurred_at=NOW,
    )
    service.record_consent_answer(
        tenant_id=TENANT,
        project_id=PROJECT,
        consent_type="login_page",
        decision="rejected",
        context=_member("u-1"),
        occurred_at=NOW,
    )
    with pytest.raises(AdministrationAuthorizationError):
        service.email_consent_notice(
            tenant_id=TENANT,
            project_id=PROJECT,
            consent_type="login_page",
            recipients=("u-1",),
            context=_member("u-1"),
            actor_id="u-1",
            occurred_at=NOW,
        )
    with pytest.raises(AdministrationAuthorizationError):
        service.email_consent_notice(
            tenant_id=TENANT,
            project_id=PROJECT,
            consent_type="login_page",
            recipients=("u-1",),
            context=_admin("admin-2"),
            actor_id="admin-1",
            occurred_at=NOW,
        )
    with pytest.raises(AdministrationPersistenceError):
        service.email_consent_notice(
            tenant_id=TENANT,
            project_id=PROJECT,
            consent_type="not_a_printed_type",
            recipients=("u-1",),
            context=_admin(),
            actor_id="admin-1",
            occurred_at=NOW,
        )
    receipt = service.email_consent_notice(
        tenant_id=TENANT,
        project_id=PROJECT,
        consent_type="login_page",
        # The same user named twice, and a blank, are one recipient.
        recipients=("u-1", "u-1", ""),
        context=_admin(),
        actor_id="admin-1",
        occurred_at=NOW,
    )
    assert receipt == {
        "emailed": False,
        "delivered": False,
        "transport": "none",
        "consent_type": "login_page",
        "label": CONSENT_TYPE_LABELS["login_page"],
        "recipients": 1,
        "recipient_ids": ["u-1"],
    }


def test_the_postgres_email_twin_writes_one_audit_row_and_no_commit() -> None:
    connection = FakeConnection(Result())
    named = PostgresAdministrationStore(connection).record_consent_email_request(
        tenant_id=TENANT,
        project_id=PROJECT,
        consent_type="download_data",
        actor_id="admin-1",
        occurred_at=NOW,
        recipients=("u-1", "u-2"),
    )
    assert named == 2
    assert len(connection.calls) == 1
    sql, params = connection.calls[0]
    assert "INSERT INTO project_administration_audit" in sql
    assert "?" not in sql and sql.count("%s") == 9
    assert params[:5] == (TENANT, PROJECT, "consent_notice", "download_data", "email")
    assert params[-1] == "2"
    assert "commit" not in "".join(sql for sql, _ in connection.calls).lower()


def test_the_email_button_over_http_addresses_the_rows_the_tab_shows(tmp_path) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        viewer = runtime.sessions.create(DEMO_USERS_BY_ROLE["viewer"])
        _http(
            runtime,
            "PUT",
            f"{_ADMIN_BASE}/consent/download_data",
            body={
                "message": "Exporting leaves P6 with your data.",
                "is_enabled": True,
                "expected_revision": 0,
            },
            cookie=admin.session_id,
        )
        _http(
            runtime,
            "POST",
            f"{_ADMIN_BASE}/consent/answer",
            body={"consent_type": "download_data", "decision": "rejected"},
            cookie=viewer.session_id,
        )
        _http(
            runtime,
            "POST",
            f"{_ADMIN_BASE}/consent/answer",
            body={"consent_type": "download_data", "decision": "accepted"},
            cookie=admin.session_id,
        )
        # A member may not even record the request.
        status, body = _http(
            runtime,
            "POST",
            f"{_ADMIN_BASE}/consent/email",
            body={"consent_type": "download_data"},
            cookie=viewer.session_id,
        )
        assert status == 403, body[:300]
        status, body = _http(
            runtime,
            "POST",
            f"{_ADMIN_BASE}/consent/email",
            body={"consent_type": "download_data"},
            cookie=admin.session_id,
        )
        assert status == 200, body[:300]
        receipt = json.loads(body)
        assert receipt["delivered"] is False
        assert receipt["emailed"] is False
        assert receipt["transport"] == "none"
        status, body = _http(
            runtime,
            "GET",
            f"{_ADMIN_BASE}/consent/acceptance?consent_type=download_data",
            cookie=admin.session_id,
        )
        grid = json.loads(body)
        # The audience is the tab's own rows, so the receipt and the screen agree.
        assert receipt["rejected"] == grid["counts"]["rejected"] == 1
        assert receipt["recipients"] == (
            grid["counts"]["rejected"]
            + grid["counts"][CONSENT_STATUS_UNRESPONDED]
        )
        assert DEMO_USERS_BY_ROLE["viewer"].user_id in receipt["recipient_ids"]
        # The user who Accepted is not in the audience the page names.
        assert DEMO_USERS_BY_ROLE["admin"].user_id not in receipt["recipient_ids"]
    finally:
        runtime.close()

# ------------------------- the pages this file quotes, addressed by their own footers


ADMINISTRATION_CORPUS = (
    Path(__file__).resolve().parents[1] / "docs" / "reference" / "help"
    / "administration-v26" / "pages.txt"
)
ENGINEERING_CORPUS = (
    Path(__file__).resolve().parents[1] / "docs" / "reference" / "help"
    / "engineering-v26" / "pages.txt"
)
CLIENT_SOURCE = (
    Path(__file__).resolve().parents[1] / "apps" / "web" / "src"
    / "workspace-administration.ts"
)

# The two procedure steps that open each tab, and the three bullets of the audit page.
CONFIGURING_STEP = "3. Click the Consent Notice tab."
AUDITING_STEP = "3. Click the Status of User Acceptance tab."
EMAIL_BULLET = (
    "To email users who have rejected or not responded to a consent notice click Email."
)
PRINT_BULLET = (
    "To print a list of all users and their consent status click Print."
)
FORGET_BULLET = (
    "To reset all users status of this consent notice type, click Forget All User Acceptance."
)

# The field-help sentences the shipped controls are labelled from.
CONSENT_FIELD_PAGE = "Consent Type: Select the type of consent notice to configure."
CONSENT_FIELD_SENTENCES = (
    "Enable consent notice: Click to enable the consent notice.",
    "Consent Message Editor",
    "Add resources: Enables you",
    "Add users: Enables you",
    "Download data: Enables you",
    "Login page: Enables you",
    "Visualizer login: Enables you",
)
ACCEPTANCE_FIELD_PAGE = "Print: Prints the user acceptance grid."
ACCEPTANCE_FIELD_SENTENCES = (
    "Personal Name: The name of the user.",
    "Status: Shows whether the user has Accepted, Rejected, or Not Responded to this consent notice type.",
    "Modified Date: Shows the date that the user Accepted or Rejected this consent notice type.",
    "User Email Address: The email address for the user.",
    "Office Phone: The phone number for the user.",
    "Email: Enables you to send an email to the selected users who have rejected this consent notice type.",
    "Forget All User Acceptance: Sets the acceptance status for all users to Not Responded for this consent notice type.",
)


def _pages(path: Path) -> list[str]:
    """The document's pages, whitespace-normalised so a wrapped sentence compares whole."""

    return [
        " ".join(chunk.split())
        for chunk in path.read_bytes().decode("utf-8", errors="replace").split("\f")
    ]


def _the_only_page(pages: list[str], sentence: str) -> int:
    """The one page of this guide that prints the sentence, or a failure naming the others."""

    hits = [index for index, page in enumerate(pages, 1) if sentence in page]
    assert len(hits) == 1, f"{sentence[:52]!r} is on {len(hits)} pages: {hits}"
    return hits[0]


def test_the_two_procedure_pages_carry_their_own_sentences() -> None:
    """ch.12 printed p.2 configures and printed p.3 audits; neither borrows the other.

    G57530-01 numbers this chapter from one, so the two consent topics are printed pp. 2-3 of
    3, and G57535-02 repeats them on ch. 12 printed pp. 2-3 of 49. The page address is the
    footer the page itself prints. Email, Print and Forget All are on the audit page alone -
    the configuring page never names them - which is why the Email button belongs to the
    Status of User Acceptance tab rather than to the notice being written.
    """

    assert ADMINISTRATION_CORPUS.exists(), ADMINISTRATION_CORPUS
    assert ENGINEERING_CORPUS.exists(), ENGINEERING_CORPUS
    admin = _pages(ADMINISTRATION_CORPUS)
    engineering = _pages(ENGINEERING_CORPUS)

    configure = _the_only_page(admin, CONFIGURING_STEP)
    auditing = _the_only_page(admin, AUDITING_STEP)
    assert auditing == configure + 1, (configure, auditing)
    assert "Page 2 of 3" in admin[configure - 1], admin[configure - 1][-90:]
    assert "Page 3 of 3" in admin[auditing - 1], admin[auditing - 1][-90:]
    for step in (
        "4. Select a consent type from the list.",
        "Select Enable Consent Notice to allow the notice to be shown to users of the selected consent type.",
        "5. Continue to configure consent notices for other consent types.",
    ):
        assert step in admin[configure - 1], step
    for sentence in (
        EMAIL_BULLET,
        PRINT_BULLET,
        FORGET_BULLET,
        "4. Select a consent notice type from the list.",
    ):
        assert sentence in admin[auditing - 1], sentence
        assert sentence not in admin[configure - 1], sentence

    eng_configure = _the_only_page(engineering, CONFIGURING_STEP)
    eng_auditing = _the_only_page(engineering, AUDITING_STEP)
    assert eng_auditing == eng_configure + 1, (eng_configure, eng_auditing)
    assert "Chapter 12" in engineering[eng_configure - 1]
    assert "Chapter 12" in engineering[eng_auditing - 1]
    assert "Page 2 of 49" in engineering[eng_configure - 1]
    assert "Page 3 of 49" in engineering[eng_auditing - 1]
    for sentence in (EMAIL_BULLET, PRINT_BULLET, FORGET_BULLET):
        assert sentence in engineering[eng_auditing - 1], sentence
        assert sentence not in engineering[eng_configure - 1], sentence


def test_the_field_help_pages_name_the_controls_cubi_ships() -> None:
    """ch.14 printed p.38 is the Consent Notice tab, printed p.168 the acceptance tab.

    The two field-help pages are where the five consent types, the five grid columns and the
    three commands are labelled, so they are the wording the client has to match. Two of the
    sentences are the reason both ledger rows stay PARTIAL rather than MATCH: p. 38 names a
    Consent Message Editor for text CUBI stores plain, and p. 168 says Email acts on 'the
    selected users' where this tab offers no row selection.
    """

    engineering = _pages(ENGINEERING_CORPUS)
    fields = _the_only_page(engineering, CONSENT_FIELD_PAGE)
    assert "Chapter 14" in engineering[fields - 1]
    assert "Page 38 of 187" in engineering[fields - 1], engineering[fields - 1][-90:]
    for sentence in (CONSENT_FIELD_PAGE,) + CONSENT_FIELD_SENTENCES:
        assert sentence in engineering[fields - 1], sentence
    assert [CONSENT_TYPE_LABELS[t] for t in CONSENT_TYPES] == [
        "Add resources",
        "Add users",
        "Download data",
        "Login page",
        "Visualizer login",
    ], CONSENT_TYPE_LABELS

    grid = _the_only_page(engineering, ACCEPTANCE_FIELD_PAGE)
    assert grid != fields, (grid, fields)
    assert "Chapter 14" in engineering[grid - 1]
    assert "Page 168 of 187" in engineering[grid - 1], engineering[grid - 1][-90:]
    for sentence in (ACCEPTANCE_FIELD_PAGE,) + ACCEPTANCE_FIELD_SENTENCES:
        assert sentence in engineering[grid - 1], sentence

    client = CLIENT_SOURCE.read_bytes().decode("utf-8")
    for printed in (
        "Personal Name",
        "Status",
        "Modified Date",
        "User Email Address",
        "Office Phone",
        "Consent Message",
        "Enable Consent Notice",
        "Forget All User Acceptance",
    ):
        assert f'say("{printed}"' in client, printed


def test_the_email_button_passes_the_grid_failure_through(tmp_path) -> None:
    """An unreadable acceptance tab is the answer Email gives, not an empty audience.

    ch.12 printed p.3 makes the button act on the rows of that tab, so when the tab
    cannot be read the verb has no audience to name. It composes the very grid the GET
    returns and hands its failure back untouched: same status, same code, and no receipt
    keys. The guard is what this test breaks - without it the read failure is indexed
    for rows outside the verb's own try and the operator gets a crash instead of the
    refusal the tab itself shows.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        read_status, read_body = _http(
            runtime,
            "GET",
            f"{_ADMIN_BASE}/consent/acceptance?consent_type=cookies",
            cookie=admin.session_id,
        )
        assert read_status == 400, read_body[:400]
        status, body = _http(
            runtime,
            "POST",
            f"{_ADMIN_BASE}/consent/email",
            body={"consent_type": "cookies"},
            cookie=admin.session_id,
        )
        assert status == read_status, (status, body[:400])
        refused = json.loads(body)
        assert refused["code"] == json.loads(read_body)["code"] == (
            "INVALID_ADMIN_CONSENT_TYPE"
        ), (refused, read_body[:300])
        for key in ("recipients", "delivered", "transport", "recipient_ids"):
            assert key not in refused, key
    finally:
        runtime.close()

