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

import sqlite3
from datetime import datetime, timezone

import pytest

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
from tests.test_postgres_administration_store import FakeConnection, Result

TENANT = "T-1"
PROJECT = "P-1"
NOW = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)
STAMP = "2026-12-06T12:00:00+00:00"


def _store() -> SQLiteAdministrationStore:
    store = SQLiteAdministrationStore(sqlite3.connect(":memory:"))
    store.initialize()
    return store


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
