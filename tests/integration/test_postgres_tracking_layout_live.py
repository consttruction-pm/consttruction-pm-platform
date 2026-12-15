"""The Tracking layout register on a live PostgreSQL server: saved, shared, and durable.

The DSN-free tests (``tests/test_tracking_layout_postgres_composition.py``,
``tests/test_migrations_tracking_registers.py``) pin the decisions -- which repository may
mount the family, that composition issues no DDL, that the store joins the request
transaction. This file is the functional witness the charter asks for ("شاهد عملکردی
واقعی روی هد (UI/HTTP/DB، نه ادعا)") and judges what a fake connection cannot:

* migration step 49 really runs on a real server, and its DDL is accepted and idempotent;
* the lifecycle Help v26 documents for a tracking layout -- save, open, share, Save As,
  export, import, delete (G57535-02 ch.8, printed pp. 2-3) -- round-trips through the
  service the deployed routes call, on PostgreSQL, and is visible from a *second*
  connection, so the layout is server state rather than session state;
* the append-only revision rule holds in PostgreSQL dialect: a retried identical save adds
  nothing, a stale save is refused and leaves the head alone, and a deleted head still has
  the history that proves it existed;
* a refused write cannot half-land: the head row and its revision entry arrive together or
  not at all, inside the request's own transaction, and a rolled-back request leaves
  neither.

Requires ``CONSTRUCTION_PM_POSTGRES_DSN``; skipped otherwise, exactly like every other
``test_postgres_*_live.py``. Tenant and project ids are unique per run, so a sibling suite
on the same server cannot be the reason a count looks wrong, and nothing outside these
tenants is written.
"""

from __future__ import annotations

import os
from contextlib import contextmanager
from datetime import datetime, timezone
from uuid import uuid4

import pytest

from construction_pm.deployment.migrations import _initialize_tracking_layout_register
from construction_pm.tracking_layout import (
    TRACKING_LAYOUT_CONTRACT,
    TrackingLayoutError,
)
from construction_pm.tracking_layout_api import TrackingLayoutService
from construction_pm.tracking_layout_persistence import PostgresTrackingLayoutStore


pytestmark = pytest.mark.skipif(
    not os.getenv("CONSTRUCTION_PM_POSTGRES_DSN"),
    reason="CONSTRUCTION_PM_POSTGRES_DSN is not configured",
)

NOW = datetime(2026, 12, 9, 6, 0, 0, tzinfo=timezone.utc)


def connect():
    import psycopg

    return psycopg.connect(os.environ["CONSTRUCTION_PM_POSTGRES_DSN"])


@contextmanager
def _request(connection):
    """One request boundary, the way ``production_runtime`` runs it.

    The deployment opens a transaction per request and is the only committer; the store's
    ``transaction_scope`` therefore lands as a savepoint inside it. Emulating the boundary
    here is what makes the savepoint behavior real rather than asserted.
    """

    with connection.transaction():
        yield connection


def _scope() -> tuple[str, str]:
    return f"trk002-{uuid4().hex[:10]}", f"project-{uuid4().hex[:6]}"


def _column(field_id: str, order: int, **overrides) -> dict:
    body = {
        "field_id": field_id,
        "visible": True,
        "order": order,
        "label": None,
        "width": 90.0,
        "alignment": "start",
        "pinned": False,
        "frozen": False,
    }
    body.update(overrides)
    return body


def _document(name: str = "Night layout", **overrides) -> dict:
    """A layout document as the window sends it: TRK-002's clauses are all present.

    Top/bottom pane visibility, left columns, timescale and group/sort are the properties
    Help lists for a tracking layout (G57535-02 ch.8, printed pp. 3-8), so they are what a
    saved layout has to carry back.
    """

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
            "columns": [_column("activity.id", 0), _column("activity.name", 1, width=160.0)],
        },
        "bottom": {
            "pane": "profile",
            "visible": True,
            "show_left_columns": False,
            "columns": [],
            # p.382's profile settings, stored as the layout states rather than recomputed.
            "profile": {"basis": "cost", "actuals": "actual-to-date", "histogram": "regular"},
        },
        "visibility_expand": "highest",
        "group_sort": {"standard": "eps-wbs", "sort": "start", "direction": "asc"},
        "timescale": {"major": "month", "minor": "week", "date_format": "MM/dd/yyyy"},
        "filter": {"combinator": "all", "rows": []},
    }
    body.update(overrides)
    return body


class _Environment:
    """One tenant+project with the register created the way the deployment creates it."""

    def __init__(self, connection, tenant_id: str, project_id: str) -> None:
        self.connection = connection
        self.tenant_id = tenant_id
        self.project_id = project_id
        self.store = PostgresTrackingLayoutStore(connection)
        self.service = TrackingLayoutService(store=self.store, clock=None, audit_recorder=None)

    def save(self, *, actor: str = "u-1", name: str = "Night layout", **overrides) -> dict:
        with _request(self.connection):
            return self.service.save_layout(
                tenant_id=self.tenant_id,
                project_id=self.project_id,
                actor_id=actor,
                payload=_document(name=name, **overrides),
            )

    def commit(self) -> None:
        self.connection.commit()


def _environment(connection=None):
    owned = connection is None
    connection = connection or connect()
    tenant_id, project_id = _scope()
    _initialize_tracking_layout_register(connection)
    connection.commit()
    return _Environment(connection, tenant_id, project_id), owned


def _rows(connection, sql: str, params=()):
    return connection.execute(sql, params).fetchall()


def _count(connection, table: str, *, tenant_id: str, layout_id: str) -> int:
    """Rows ``table`` holds for one layout in one tenant.

    Both halves matter: the register outlives the run and sibling suites write the same
    fixed ``layout_id`` values here, so a count taken on ``layout_id`` alone would blame a
    leftover row on the behavior under test. That is the isolation the charter asks a
    witness to prove, not just to assume.
    """

    assert table in ("tracking_layouts", "tracking_layout_revisions"), table
    row = connection.execute(
        "SELECT count(*) FROM " + table + " WHERE tenant_id = %s AND layout_id = %s",
        (tenant_id, layout_id),
    ).fetchone()
    return int(str(row[0]))


# ------------------------------------------------------------------ the register


def test_step_49_lands_the_relations_on_a_real_server_and_is_idempotent() -> None:
    connection = connect()
    try:
        _initialize_tracking_layout_register(connection)
        connection.commit()
        _initialize_tracking_layout_register(connection)  # a restart, not a rebuild
        connection.commit()

        tables = {
            str(row[0])
            for row in _rows(
                connection,
                "SELECT table_name FROM information_schema.tables"
                " WHERE table_schema = current_schema()"
                " AND table_name IN ('tracking_layouts','tracking_layout_revisions')",
            )
        }
        assert tables == {"tracking_layouts", "tracking_layout_revisions"}
        indexes = {
            str(row[0])
            for row in _rows(
                connection,
                "SELECT indexname FROM pg_indexes WHERE schemaname = current_schema()"
                " AND tablename IN ('tracking_layouts','tracking_layout_revisions')",
            )
        }
        assert {
            "ix_tracking_layouts_name",
            "ix_tracking_layouts_visible",
            "tracking_layouts_pkey",
            "tracking_layout_revisions_pkey",
        } <= indexes
    finally:
        connection.close()


def test_a_saved_layout_is_server_state_visible_from_a_second_connection() -> None:
    connection = connect()
    environment, _owned = _environment(connection)
    try:
        saved = environment.save()
        environment.commit()
        layout_id = str(saved["layout"]["layout_id"])

        reader = connect()
        try:
            other = PostgresTrackingLayoutStore(reader)
            opened = other.get(
                tenant_id=environment.tenant_id,
                project_id=environment.project_id,
                layout_id=layout_id,
                actor_user_id="u-1",
            )
            assert opened.name == "Night layout"
            assert opened.revision == 0
            # The document carries the TRK-002 clauses back, not just the name.
            assert opened.bottom.pane == "profile" and opened.bottom.visible is True
            assert opened.bottom.profile is not None
            assert opened.bottom.profile.basis == "cost"
            assert opened.top.show_left_columns is True
            assert opened.timescale.major == "month" and opened.timescale.minor == "week"
            assert opened.group_sort.standard == "eps-wbs"
            head = _rows(
                reader,
                "SELECT count(*) FROM tracking_layouts WHERE tenant_id=%s AND project_id=%s",
                (environment.tenant_id, environment.project_id),
            )
            history = _rows(
                reader,
                "SELECT count(*) FROM tracking_layout_revisions WHERE tenant_id=%s AND project_id=%s",
                (environment.tenant_id, environment.project_id),
            )
            assert int(str(head[0][0])) == 1
            assert int(str(history[0][0])) == 1
        finally:
            reader.close()
    finally:
        connection.close()


def test_the_deployed_lifecycle_round_trips_on_postgres() -> None:
    """save -> list -> open -> export -> import -> Save As -> share -> delete."""

    connection = connect()
    environment, _owned = _environment(connection)
    service = environment.service
    tenant_id, project_id = environment.tenant_id, environment.project_id
    try:
        with _request(connection):
            saved = service.save_layout(
                tenant_id=tenant_id,
                project_id=project_id,
                actor_id="u-1",
                payload=_document(),
            )
            layout_id = str(saved["layout"]["layout_id"])
            listed = service.list_layouts(
                tenant_id=tenant_id, project_id=project_id, actor_id="u-1", limit=50
            )
            assert [str(e["layout_id"]) for e in listed["layouts"]] == [layout_id]

            opened = service.open_layout(
                tenant_id=tenant_id, project_id=project_id, actor_id="u-1", layout_id=layout_id
            )
            assert opened["layout"]["available_to"] == "current-user"
            assert opened["visibility"]["bottom"] is True
            assert opened["visibility"]["left_columns"] is True

            exported = service.export_layout(
                tenant_id=tenant_id, project_id=project_id, actor_id="u-1", layout_id=layout_id
            )
            imported = service.import_layout(
                tenant_id=tenant_id,
                project_id=project_id,
                actor_id="u-2",
                document=exported,
            )
            imported_id = str(imported["layout"]["layout_id"])
            assert imported_id != layout_id
            assert imported["layout"]["name"] == "Night layout"
            assert imported["layout"]["revision"] == 0

            copied = service.save_as(
                tenant_id=tenant_id,
                project_id=project_id,
                actor_id="u-1",
                layout_id=layout_id,
                name="Night copy",
                available_to="current-user",
            )
            copy_id = str(copied["layout"]["layout_id"])

            shared = service.share_layout(
                tenant_id=tenant_id,
                project_id=project_id,
                actor_id="u-1",
                layout_id=layout_id,
                available_to="all-users",
                expected_revision=0,
            )
            assert shared["layout"]["available_to"] == "all-users"
            assert shared["layout"]["revision"] == 1

            # u-2 may open a layout shared to All Users, and sees the shared one in its list.
            for_other = service.open_layout(
                tenant_id=tenant_id, project_id=project_id, actor_id="u-2", layout_id=layout_id
            )
            assert for_other["layout"]["layout_id"] == layout_id
            visible = service.list_layouts(
                tenant_id=tenant_id, project_id=project_id, actor_id="u-2", limit=50
            )
            assert layout_id in [str(e["layout_id"]) for e in visible["layouts"]]
            assert copy_id not in [str(e["layout_id"]) for e in visible["layouts"]]

            deleted = service.delete_layout(
                tenant_id=tenant_id,
                project_id=project_id,
                actor_id="u-1",
                layout_id=copy_id,
                expected_revision=0,
            )
            assert deleted["kind"] == "tracking_layout_deleted"
        connection.commit()

        # The copy is gone from the head register; its revision entry remains.
        assert _count(
            connection, "tracking_layouts", tenant_id=tenant_id, layout_id=copy_id
        ) == 0
        assert _count(
            connection, "tracking_layout_revisions", tenant_id=tenant_id, layout_id=copy_id
        ) == 1
    finally:
        connection.close()


# ------------------------------------------------------- the durability rules


def test_a_retried_identical_save_is_a_replay_and_not_a_second_revision() -> None:
    connection = connect()
    environment, _owned = _environment(connection)
    store = environment.store
    try:
        first = store.save(
            _layout_from(environment, "tl-replay", "Replay"), now=NOW
        )
        connection.commit()
        again = store.save(
            _layout_from(environment, "tl-replay", "Replay"), now=NOW
        )
        connection.commit()

        assert again.revision == first.revision == 0
        assert _count(
            connection,
            "tracking_layout_revisions",
            tenant_id=environment.tenant_id,
            layout_id="tl-replay",
        ) == 1
    finally:
        connection.close()


def test_a_stale_save_is_refused_and_leaves_the_head_and_history_alone() -> None:
    connection = connect()
    environment, _owned = _environment(connection)
    store = environment.store
    try:
        with _request(connection):
            store.save(_layout_from(environment, "tl-stale", "First"), now=NOW)
        connection.commit()

        with _request(connection):
            # The client submits revision 1 while the head is already at 3: two tabs, one
            # register. p.374's Save has no "last writer wins", so the stale one is refused.
            with pytest.raises(TrackingLayoutError) as refused:
                store.save(
                    _layout_from(environment, "tl-stale", "Second", revision=3), now=NOW
                )
            assert refused.value.code == "TRACKING_LAYOUT_REVISION_CONFLICT"
            assert refused.value.status == 409
            # The request is still usable after the savepoint rolled back: this is the
            # behavior ``transaction_scope`` exists to give PostgreSQL.
            still = store.get(
                tenant_id=environment.tenant_id,
                project_id=environment.project_id,
                layout_id="tl-stale",
                actor_user_id="u-1",
            )
        connection.commit()

        assert still.name == "First"
        assert still.revision == 0
        assert _count(
            connection,
            "tracking_layout_revisions",
            tenant_id=environment.tenant_id,
            layout_id="tl-stale",
        ) == 1
    finally:
        connection.close()


def test_a_refused_request_boundary_leaves_no_layout_and_no_revision() -> None:
    connection = connect()
    environment, _owned = _environment(connection)
    try:
        with _request(connection):
            environment.store.save(
                _layout_from(environment, "tl-rollback", "Rollback"), now=NOW
            )
            raise RuntimeError("the window gave up before the boundary committed")
    except RuntimeError:
        connection.rollback()

    assert _count(
        connection, "tracking_layouts", tenant_id=environment.tenant_id, layout_id="tl-rollback"
    ) == 0
    assert _count(
        connection,
        "tracking_layout_revisions",
        tenant_id=environment.tenant_id,
        layout_id="tl-rollback",
    ) == 0
    connection.close()


def test_a_layout_head_and_its_revision_entry_arrive_together_or_not_at_all() -> None:
    """The append is part of the write, not a follow-up that can be lost.

    ``tracking_layout_revisions`` is what makes "open an older layout" and a deleted
    register's audit trail possible, so a head row without its entry would be a register
    that quietly stops being a history.
    """

    connection = connect()
    environment, _owned = _environment(connection)
    store = environment.store
    original = store._append

    def exploding_append(*args, **kwargs):
        original(*args, **kwargs)
        raise RuntimeError("the revision append failed after the head was written")

    try:
        with _request(connection):
            store._append = exploding_append  # type: ignore[method-assign]
            with pytest.raises(RuntimeError):
                store.save(_layout_from(environment, "tl-atomic", "Atomic"), now=NOW)
            store._append = original  # type: ignore[method-assign]
        connection.commit()

        assert _count(
            connection, "tracking_layouts", tenant_id=environment.tenant_id, layout_id="tl-atomic"
        ) == 0
        assert _count(
            connection,
            "tracking_layout_revisions",
            tenant_id=environment.tenant_id,
            layout_id="tl-atomic",
        ) == 0
    finally:
        store._append = original  # type: ignore[method-assign]
        connection.close()


def test_two_owners_may_keep_their_own_night_and_one_owner_may_not_name_a_layout_twice() -> None:
    connection = connect()
    environment, _owned = _environment(connection)
    store = environment.store
    try:
        with _request(connection):
            store.save(_layout_from(environment, "tl-a", "Night Two", owner="u-1"), now=NOW)
            # Another owner may keep the same folded name: the rule is per user, not global.
            store.save(_layout_from(environment, "tl-b", "Night  Two", owner="u-2"), now=NOW)
            with pytest.raises(TrackingLayoutError) as casing:
                store.save(_layout_from(environment, "tl-c", "night two", owner="u-1"), now=NOW)
            with pytest.raises(TrackingLayoutError) as spacing:
                store.save(_layout_from(environment, "tl-d", "Night Two", owner="u-1"), now=NOW)
        connection.commit()

        for refused in (casing, spacing):
            assert refused.value.code == "TRACKING_LAYOUT_NAME_TAKEN", refused.value.code
            assert refused.value.status == 409
        # ``_name_key`` folds case and runs of spaces, and the unique index is built on that
        # folded key, so a differently typed re-use of a stored name cannot slip past it.
        for refused_id in ("tl-c", "tl-d"):
            assert _count(
                connection,
                "tracking_layouts",
                tenant_id=environment.tenant_id,
                layout_id=refused_id,
            ) == 0, "a refused name claim must not half-land"
        keys = {
            (str(row[0]), str(row[1]))
            for row in _rows(
                connection,
                "SELECT layout_id, name_key FROM tracking_layouts WHERE tenant_id=%s",
                (environment.tenant_id,),
            )
        }
        assert keys == {("tl-a", "night two"), ("tl-b", "night two")}, keys
    finally:
        connection.close()


def test_a_layout_is_invisible_outside_its_audience_and_another_tenant_hears_nothing() -> None:
    connection = connect()
    environment, _owned = _environment(connection)
    store = environment.store
    try:
        with _request(connection):
            store.save(
                _layout_from(environment, "tl-private", "Private", available_to="current-user"),
                now=NOW,
            )
            store.save(
                _layout_from(
                    environment, "tl-shared", "Shared", available_to="another-user", shared="u-9"
                ),
                now=NOW,
            )
        connection.commit()

        # The owner sees both; the named friend sees only the shared one; a stranger hears
        # "not found" rather than "not allowed", so the register never confirms a layout
        # the caller may not open.
        assert [
            layout.layout_id
            for layout in store.list_visible(
                tenant_id=environment.tenant_id,
                project_id=environment.project_id,
                actor_user_id="u-1",
                limit=50,
            )
        ] == ["tl-private", "tl-shared"]
        assert [
            layout.layout_id
            for layout in store.list_visible(
                tenant_id=environment.tenant_id,
                project_id=environment.project_id,
                actor_user_id="u-9",
                limit=50,
            )
        ] == ["tl-shared"]

        for actor, layout_id in (
            ("u-2", "tl-private"),  # neither the owner nor the audience
            ("u-2", "tl-shared"),  # the audience is one named user, not every user
            ("u-9", "tl-private"),  # being named on one layout does not open the others
        ):
            with pytest.raises(TrackingLayoutError) as refused:
                store.get(
                    tenant_id=environment.tenant_id,
                    project_id=environment.project_id,
                    layout_id=layout_id,
                    actor_user_id=actor,
                )
            assert refused.value.code == "TRACKING_LAYOUT_NOT_FOUND", (actor, layout_id)
            assert refused.value.status == 404, (actor, layout_id)

        # "Share with another user" narrows the audience *beyond* the owner; it never locks
        # the owner out of their own layout.
        assert (
            store.get(
                tenant_id=environment.tenant_id,
                project_id=environment.project_id,
                layout_id="tl-shared",
                actor_user_id="u-1",
            ).available_to
            == "another-user"
        )
        assert (
            store.get(
                tenant_id=environment.tenant_id,
                project_id=environment.project_id,
                layout_id="tl-private",
                actor_user_id="u-1",
            ).shared_user_id
            is None
        )

        # A different tenant, same ids: the layout does not exist there.
        other_tenant, _other_project = _scope()
        with pytest.raises(TrackingLayoutError) as foreign:
            store.get(
                tenant_id=other_tenant,
                project_id=environment.project_id,
                layout_id="tl-shared",
                actor_user_id="u-9",
            )
        assert foreign.value.code == "TRACKING_LAYOUT_NOT_FOUND"
    finally:
        connection.close()


def test_only_the_owner_may_delete_a_layout_and_the_history_survives_the_deletion() -> None:
    connection = connect()
    environment, _owned = _environment(connection)
    store = environment.store
    try:
        with _request(connection):
            store.save(_layout_from(environment, "tl-del", "Delete me"), now=NOW)
            with pytest.raises(TrackingLayoutError) as refused:
                store.delete(
                    tenant_id=environment.tenant_id,
                    project_id=environment.project_id,
                    layout_id="tl-del",
                    actor_user_id="u-2",
                    expected_revision=0,
                )
        connection.commit()

        assert refused.value.code == "TRACKING_LAYOUT_NOT_OWNER"
        assert refused.value.status == 403
        assert _count(
            connection, "tracking_layouts", tenant_id=environment.tenant_id, layout_id="tl-del"
        ) == 1

        with _request(connection):
            store.delete(
                tenant_id=environment.tenant_id,
                project_id=environment.project_id,
                layout_id="tl-del",
                actor_user_id="u-1",
                expected_revision=0,
            )
        connection.commit()

        assert _count(
            connection, "tracking_layouts", tenant_id=environment.tenant_id, layout_id="tl-del"
        ) == 0
        # p.374's Delete has no undo, but the register keeps the only record that the
        # shared layout existed.
        history = store.list_revisions(
            tenant_id=environment.tenant_id,
            project_id=environment.project_id,
            layout_id="tl-del",
            limit=50,
        )
        assert [layout.revision for layout in history] == [0]
    finally:
        connection.close()


def _layout_from(
    environment,
    layout_id: str,
    name: str,
    *,
    owner: str = "u-1",
    revision: int = 0,
    available_to: str = "current-user",
    shared: str | None = None,
):
    from construction_pm.tracking_layout import layout_from_payload

    return layout_from_payload(
        _document(name=name, available_to=available_to, shared_user_id=shared, revision=revision),
        tenant_id=environment.tenant_id,
        project_id=environment.project_id,
        owner_user_id=owner,
        layout_id=layout_id,
        revision=revision,
        created_by=owner,
    )
