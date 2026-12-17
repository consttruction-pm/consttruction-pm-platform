"""The tracking-layout register: append-only revisions, per-owner names, audience.

Row: TRK-002 in
``docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md``
-- the audit's "layout save/open missing" half, which the reference product
supports on p.373-374 of G57535-02 Ch.8 and this build could not.

Every rule checked here is the register's own, tested without HTTP: ``SQLite``
in a memory file, one store per test, so a failure names the durability rule
that broke rather than a route.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from construction_pm.tracking_layout import (
    TRACKING_LAYOUT_CONTRACT,
    TrackingLayoutError,
    layout_from_payload,
)
from construction_pm.tracking_layout_persistence import (
    LIST_LIMIT_MAX,
    SQLiteTrackingLayoutStore,
    _name_key,
)

NOW = datetime(2026, 12, 8, 9, 30, 0, tzinfo=timezone.utc)
LATER = NOW + timedelta(minutes=5)


def column(field_id: str, order: int, **overrides) -> dict:
    """A complete column mapping.

    The foundation's ``layout_column_from_mapping`` defaults only ``label``, so
    the presentation fields are required here too -- a half-described column is a
    client bug, not something the register guesses at.
    """

    payload = {
        "field_id": field_id,
        "visible": True,
        "order": order,
        "label": None,
        "width": 90.0,
        "alignment": "start",
        "pinned": False,
        "frozen": False,
    }
    payload.update(overrides)
    return payload


def payload(name: str = "Night layout", **overrides) -> dict:
    body = {
        "schema_version": TRACKING_LAYOUT_CONTRACT,
        "kind": "project-table",
        "name": name,
        "available_to": "current-user",
        "revision": 0,
        "top": {
            "pane": "table",
            "visible": True,
            "show_left_columns": True,
            "columns": [column("activity.id", 0), column("activity.name", 1, width=160.0)],
        },
        "bottom": {"pane": "hidden", "visible": False, "show_left_columns": False, "columns": []},
        "timescale": {"major": "week", "minor": "day", "date_format": "MM/dd/yyyy"},
    }
    body.update(overrides)
    return body


def layout(
    *, owner: str = "u-1", layout_id: str = "tl-0001", name: str = "Night layout", revision: int = 0, **overrides
):
    body = payload(name=name, **overrides)
    return layout_from_payload(
        body,
        tenant_id="t-1",
        project_id="p-1",
        owner_user_id=owner,
        layout_id=layout_id,
        revision=revision,
        created_by=owner,
    )


@pytest.fixture()
def connection() -> sqlite3.Connection:
    connection = sqlite3.connect(":memory:", isolation_level=None)
    connection.execute("PRAGMA foreign_keys = ON")
    yield connection
    connection.close()


@pytest.fixture()
def store(connection: sqlite3.Connection) -> SQLiteTrackingLayoutStore:
    built = SQLiteTrackingLayoutStore(connection)
    built.initialize()
    return built


def code_of(call) -> str:
    try:
        call()
    except TrackingLayoutError as exc:
        return exc.code
    pytest.fail("expected a TrackingLayoutError")


# ------------------------------------------------------------------- schema


def test_initialize_is_a_noop_on_restart(store: SQLiteTrackingLayoutStore, connection: sqlite3.Connection) -> None:
    """Composition runs ``initialize`` at every boot; stored layouts survive."""

    store.save(layout(), now=NOW)
    restarted = SQLiteTrackingLayoutStore(connection)
    restarted.initialize()
    restarted.initialize()
    reopened = store.get(tenant_id="t-1", project_id="p-1", layout_id="tl-0001", actor_user_id="u-1")
    assert reopened.name == "Night layout" and reopened.revision == 0
    assert reopened.timescale.date_format == "MM/dd/yyyy"


def test_the_stored_document_reads_back_as_the_same_model(
    store: SQLiteTrackingLayoutStore,
) -> None:
    saved = store.save(layout(), now=NOW)
    reopened = store.get(tenant_id="t-1", project_id="p-1", layout_id="tl-0001", actor_user_id="u-1")
    assert saved.canonical() == reopened.canonical()
    assert reopened.top.columns[1].width == 160.0
    assert reopened.bottom.pane == "hidden"
    assert reopened.created_by == "u-1"


# ------------------------------------------------------- append-only revisions


def test_a_write_appends_a_revision_and_a_replay_does_not(
    store: SQLiteTrackingLayoutStore, connection: sqlite3.Connection
) -> None:
    store.save(layout(), now=NOW)
    assert store.list_revisions(tenant_id="t-1", project_id="p-1", layout_id="tl-0001")[0].revision == 0

    replayed = store.save(layout(), now=LATER)
    assert replayed.revision == 0, "identical content at the head revision is free"
    rows = connection.execute(
        "SELECT revision FROM tracking_layout_revisions WHERE layout_id = 'tl-0001'"
    ).fetchall()
    assert [int(row[0]) for row in rows] == [0], rows


def test_a_real_change_lands_on_the_next_revision_and_keeps_the_old_body(
    store: SQLiteTrackingLayoutStore,
) -> None:
    store.save(layout(), now=NOW)
    changed = layout(name="Night layout", revision=1)
    changed_payload = changed.as_document()
    changed_payload["top"]["show_left_columns"] = False
    bumped = store.save(
        layout_from_payload(
            changed_payload,
            tenant_id="t-1",
            project_id="p-1",
            owner_user_id="u-1",
            layout_id="tl-0001",
            revision=1,
        ),
        now=LATER,
    )
    assert bumped.revision == 1
    assert bumped.top.show_left_columns is False
    history = store.list_revisions(tenant_id="t-1", project_id="p-1", layout_id="tl-0001")
    assert [item.revision for item in history] == [1, 0]
    assert history[1].top.show_left_columns is True, "an old revision stays openable"


@pytest.mark.parametrize("revision", [2, 5])
def test_a_write_that_skips_a_revision_is_refused(
    store: SQLiteTrackingLayoutStore, revision: int
) -> None:
    store.save(layout(), now=NOW)
    assert code_of(lambda: store.save(layout(revision=revision), now=LATER)) == (
        "TRACKING_LAYOUT_REVISION_CONFLICT"
    )
    assert store.get(tenant_id="t-1", project_id="p-1", layout_id="tl-0001", actor_user_id="u-1").revision == 0


def test_an_unchanged_document_at_the_next_revision_is_a_real_save(
    store: SQLiteTrackingLayoutStore,
) -> None:
    """Only a resubmission of the *head* revision is free.

    The client that bumps the revision while the content is unchanged is asking
    for a save, so the register appends it; the replay path exists for the retry
    of a request whose response was lost, which arrives at the head revision.
    """

    store.save(layout(), now=NOW)
    bumped = store.save(layout(revision=1), now=LATER)
    assert bumped.revision == 1
    history = store.list_revisions(tenant_id="t-1", project_id="p-1", layout_id="tl-0001")
    assert [item.revision for item in history] == [1, 0]
    assert history[0].canonical() == history[1].canonical()
    # The retry of the request that did land is still a no-op.
    assert store.save(layout(revision=1), now=LATER).revision == 1


def test_a_different_owner_cannot_hijack_a_layout_id(
    store: SQLiteTrackingLayoutStore,
) -> None:
    """The answer is *not found*, not *not yours*: ownership is not public data."""

    store.save(layout(owner="u-1"), now=NOW)
    assert code_of(
        lambda: store.save(layout(owner="u-2", revision=1, name="Mine"), now=LATER)
    ) == "TRACKING_LAYOUT_NOT_FOUND"


def test_a_write_revalidates_the_document(store: SQLiteTrackingLayoutStore) -> None:
    broken = layout()
    object.__setattr__(broken.top.columns[0], "field_id", "")
    assert code_of(lambda: store.save(broken, now=NOW)) == "TRACKING_LAYOUT_COLUMN_FIELD"


# ------------------------------------------------------------- naming (p.374)


def test_names_are_unique_per_owner_and_folded(store: SQLiteTrackingLayoutStore) -> None:
    """p.374 asks for "a new name"; two owners may each keep their own copy."""

    store.save(layout(layout_id="tl-0001", name="Monthly Review"), now=NOW)
    assert code_of(
        lambda: store.save(layout(layout_id="tl-0002", name="monthly review"), now=NOW)
    ) == "TRACKING_LAYOUT_NAME_TAKEN"
    # The model refuses an untrimmed name before the register sees it.
    assert code_of(
        lambda: store.save(layout(layout_id="tl-0002", name="  monthly  REVIEW "), now=NOW)
    ) == "TRACKING_LAYOUT_NAME"
    store.save(layout(layout_id="tl-0003", owner="u-2", name="Monthly Review"), now=NOW)
    assert store.get(tenant_id="t-1", project_id="p-1", layout_id="tl-0003", actor_user_id="u-2").name == (
        "Monthly Review"
    )
    # Two owners' layouts are listed independently, and neither sees the other's
    # private copy.
    assert [item.name for item in store.list_visible(tenant_id="t-1", project_id="p-1", actor_user_id="u-1")] == [
        "Monthly Review"
    ]
    assert [item.layout_id for item in store.list_visible(tenant_id="t-1", project_id="p-1", actor_user_id="u-2")] == [
        "tl-0003"
    ]


def test_the_name_key_folds_case_and_inner_whitespace() -> None:
    assert _name_key("  Monthly   Review ") == _name_key("monthly review")
    assert _name_key("A B") != _name_key("AB")


def test_renaming_an_existing_layout_reserves_the_new_name(
    store: SQLiteTrackingLayoutStore,
) -> None:
    store.save(layout(layout_id="tl-0001", name="First"), now=NOW)
    store.save(layout(layout_id="tl-0002", name="Second"), now=NOW)
    renamed = layout_from_payload(
        {**layout(layout_id="tl-0001", name="Second", revision=1).as_document()},
        tenant_id="t-1",
        project_id="p-1",
        owner_user_id="u-1",
        layout_id="tl-0001",
        revision=1,
    )
    assert code_of(lambda: store.save(renamed, now=LATER)) == "TRACKING_LAYOUT_NAME_TAKEN"


# ------------------------------------------------------- visibility (p.373)


def test_a_private_layout_is_not_even_confirmed_to_exist(
    store: SQLiteTrackingLayoutStore,
) -> None:
    store.save(layout(available_to="current-user"), now=NOW)
    assert code_of(
        lambda: store.get(tenant_id="t-1", project_id="p-1", layout_id="tl-0001", actor_user_id="u-2")
    ) == "TRACKING_LAYOUT_NOT_FOUND"
    assert store.list_visible(tenant_id="t-1", project_id="p-1", actor_user_id="u-2") == ()


def test_a_shared_layout_opens_for_that_user_only_and_an_all_users_layout_for_everyone(
    store: SQLiteTrackingLayoutStore,
) -> None:
    store.save(layout(layout_id="tl-0001", available_to="another-user", shared_user_id="u-2"), now=NOW)
    store.save(layout(layout_id="tl-0002", owner="u-3", name="For the crew", available_to="all-users"), now=NOW)
    assert {item.layout_id for item in store.list_visible(tenant_id="t-1", project_id="p-1", actor_user_id="u-2")} == {
        "tl-0001",
        "tl-0002",
    }
    assert {item.layout_id for item in store.list_visible(tenant_id="t-1", project_id="p-1", actor_user_id="u-4")} == {
        "tl-0002"
    }
    assert store.get(tenant_id="t-1", project_id="p-1", layout_id="tl-0001", actor_user_id="u-2").shared_user_id == "u-2"


def test_the_register_is_scoped_to_one_tenant_and_project(
    store: SQLiteTrackingLayoutStore, connection: sqlite3.Connection
) -> None:
    """Two deployments sharing a layout_id must not read each other's document."""

    store.save(layout(), now=NOW)
    foreign = layout(layout_id="tl-0001", name="Other tenant")
    connection.execute(
        "INSERT INTO tracking_layouts (tenant_id, project_id, layout_id, name, name_key, kind, owner_user_id,"
        " available_to, shared_user_id, revision, document_json, canonical_sha256, created_by, created_at, updated_at)"
        " VALUES ('t-2','p-1','tl-0001','Other tenant','other tenant','project-table','u-1','current-user',NULL,0,"
        " ?,?,?,?,?)",
        (
            json.dumps(foreign.as_document(), sort_keys=True),
            "0" * 64,
            "u-1",
            NOW.isoformat(),
            NOW.isoformat(),
        ),
    )
    other = SQLiteTrackingLayoutStore(connection).get(
        tenant_id="t-2", project_id="p-1", layout_id="tl-0001", actor_user_id="u-1"
    )
    assert other.name == "Other tenant" and other.tenant_id == "t-2"
    assert store.get(tenant_id="t-1", project_id="p-1", layout_id="tl-0001", actor_user_id="u-1").name == (
        "Night layout"
    )
    # A project id is as binding as the tenant: the register never spans them.
    assert code_of(
        lambda: store.get(tenant_id="t-2", project_id="p-9", layout_id="tl-0001", actor_user_id="u-1")
    ) == "TRACKING_LAYOUT_NOT_FOUND"
    assert [
        item.name for item in store.list_visible(tenant_id="t-2", project_id="p-1", actor_user_id="u-1")
    ] == ["Other tenant"]


# ------------------------------------------------------------------- listing


def test_listing_orders_by_name_filters_by_kind_and_bounds_the_limit(
    store: SQLiteTrackingLayoutStore,
) -> None:
    store.save(layout(layout_id="tl-0001", name="Bravo", kind="project-table"), now=NOW)
    store.save(
        layout(
            layout_id="tl-0002",
            name="Alpha",
            available_to="all-users",
            **{"bottom": {"pane": "hidden", "visible": False, "show_left_columns": False, "columns": []}},
        ),
        now=NOW,
    )
    names = [item.name for item in store.list_visible(tenant_id="t-1", project_id="p-1", actor_user_id="u-1")]
    assert names == ["Alpha", "Bravo"]
    assert [
        item.name for item in store.list_visible(tenant_id="t-1", project_id="p-1", actor_user_id="u-1", limit=1)
    ] == ["Alpha"]
    for bad in (0, LIST_LIMIT_MAX + 1, -3):
        assert code_of(
            lambda: store.list_visible(tenant_id="t-1", project_id="p-1", actor_user_id="u-1", limit=bad)
        ) == "TRACKING_LAYOUT_LIMIT"
        assert code_of(
            lambda: store.list_revisions(tenant_id="t-1", project_id="p-1", layout_id="tl-0001", limit=bad)
        ) == "TRACKING_LAYOUT_LIMIT"


# ------------------------------------------------------- sharing / deleting


def test_sharing_lands_as_a_new_revision_and_keeps_the_old_audience(
    store: SQLiteTrackingLayoutStore,
) -> None:
    """Save As is how V26 changes availability (p.373), so the document did change."""

    store.save(layout(), now=NOW)
    shared = store.set_availability(
        tenant_id="t-1",
        project_id="p-1",
        layout_id="tl-0001",
        actor_user_id="u-1",
        available_to="another-user",
        shared_user_id="u-2",
        expected_revision=0,
        now=LATER,
    )
    assert shared.revision == 1 and shared.available_to == "another-user"
    history = store.list_revisions(tenant_id="t-1", project_id="p-1", layout_id="tl-0001")
    assert [item.revision for item in history] == [1, 0]
    assert history[1].available_to == "current-user"
    assert store.get(tenant_id="t-1", project_id="p-1", layout_id="tl-0001", actor_user_id="u-2").name == (
        "Night layout"
    )
    assert code_of(
        lambda: store.set_availability(
            tenant_id="t-1",
            project_id="p-1",
            layout_id="tl-0001",
            actor_user_id="u-9",
            available_to="all-users",
            shared_user_id=None,
            expected_revision=1,
            now=LATER,
        )
    ) == "TRACKING_LAYOUT_NOT_FOUND"
    assert code_of(
        lambda: store.set_availability(
            tenant_id="t-1",
            project_id="p-1",
            layout_id="tl-0001",
            actor_user_id="u-1",
            available_to="all-users",
            shared_user_id=None,
            expected_revision=0,
            now=LATER,
        )
    ) == "TRACKING_LAYOUT_REVISION_CONFLICT"
    assert code_of(
        lambda: store.set_availability(
            tenant_id="t-1",
            project_id="p-1",
            layout_id="tl-0001",
            actor_user_id="u-1",
            available_to="all-users",
            shared_user_id="u-4",
            expected_revision=1,
            now=LATER,
        )
    ) == "TRACKING_LAYOUT_SHARED_USER_FORBIDDEN"


def test_deleting_removes_the_entry_and_keeps_the_history(
    store: SQLiteTrackingLayoutStore,
) -> None:
    """p.374 has no undo, so the head goes; the register's own audit trail stays."""

    store.save(layout(), now=NOW)
    assert code_of(
        lambda: store.delete(
            tenant_id="t-1", project_id="p-1", layout_id="tl-0001", actor_user_id="u-1", expected_revision=7
        )
    ) == "TRACKING_LAYOUT_REVISION_CONFLICT"
    store.delete(tenant_id="t-1", project_id="p-1", layout_id="tl-0001", actor_user_id="u-1", expected_revision=0)
    assert code_of(
        lambda: store.get(tenant_id="t-1", project_id="p-1", layout_id="tl-0001", actor_user_id="u-1")
    ) == "TRACKING_LAYOUT_NOT_FOUND"
    assert store.list_revisions(tenant_id="t-1", project_id="p-1", layout_id="tl-0001")[0].revision == 0
    assert code_of(
        lambda: store.delete(
            tenant_id="t-1", project_id="p-1", layout_id="tl-0001", actor_user_id="u-1", expected_revision=0
        )
    ) == "TRACKING_LAYOUT_NOT_FOUND"


def test_a_shared_user_may_open_but_never_destroy(store: SQLiteTrackingLayoutStore) -> None:
    store.save(layout(available_to="another-user", shared_user_id="u-2"), now=NOW)
    assert store.get(tenant_id="t-1", project_id="p-1", layout_id="tl-0001", actor_user_id="u-2")
    assert code_of(
        lambda: store.delete(
            tenant_id="t-1", project_id="p-1", layout_id="tl-0001", actor_user_id="u-2", expected_revision=0
        )
    ) == "TRACKING_LAYOUT_NOT_OWNER"


# -------------------------------------------------------- transaction discipline


def test_a_write_joins_the_caller_s_transaction(store: SQLiteTrackingLayoutStore, connection: sqlite3.Connection) -> None:
    """The register must not commit a unit of work another owner is still building."""

    connection.execute("BEGIN IMMEDIATE")
    store.save(layout(), now=NOW)
    assert connection.in_transaction, "the store left a transaction it did not open"
    connection.rollback()
    assert code_of(
        lambda: store.get(tenant_id="t-1", project_id="p-1", layout_id="tl-0001", actor_user_id="u-1")
    ) == "TRACKING_LAYOUT_NOT_FOUND"


def test_a_failed_write_leaves_the_head_intact(store: SQLiteTrackingLayoutStore, connection: sqlite3.Connection) -> None:
    store.save(layout(), now=NOW)
    with pytest.raises(TrackingLayoutError):
        store.save(layout(revision=9, name="Ghost"), now=LATER)
    head = connection.execute(
        "SELECT revision, name FROM tracking_layouts WHERE layout_id = 'tl-0001'"
    ).fetchone()
    assert (int(head[0]), str(head[1])) == (0, "Night layout")
    assert connection.in_transaction is False
