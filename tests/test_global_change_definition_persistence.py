"""Storage for saved Global Change specifications: one row per name, per tenant.

Authority is Oracle P6 Professional Help v26 (G57535-02) as committed in
``docs/reference/help/engineering-v26/pages.txt``; ``chunk`` is that file's page index,
the numbering ``src/construction_pm/global_change_definition_persistence.py`` cites. What
each group of tests proves about the register, in the order the tests appear:

* chunk 621-622 -- "Multiple instances of global change specifications are not stored":
  saving again replaces, so one row per ``(tenant, name)``, no history table, and
  ``revision`` as an optimistic-lock token: the uniqueness, compare-and-set and delete
  tests.
* chunk 439 + 602/621 -- the Open box lists a specification by name under the three
  "Available To" settings, so ``list_visible`` must agree with ``visible_to`` to the row,
  most recently touched first, and never hand out a stranger's private specification.
* chunk 442 -- the ordered statement list travels as one JSON column, so a write is all
  of it or none: the transaction-frame tests, including DEC-610 (a write inside a
  caller's transaction must not commit that transaction).
* the mounting rule -- the register adds a table to the database the v1 engine owns and
  must never rewrite or drop one of its tables, checked against ``sqlite_master``.

Each test uses a fresh in-memory database and one store, with no HTTP, so a failure names
the durability or scoping rule that broke.
"""

from __future__ import annotations

import re
import sqlite3

import pytest

from construction_pm.global_change_definition import (
    DEFAULT_LIST_LIMIT, DEFINITION_ID_BYTES, DEFINITION_ID_PREFIX, MAX_LIST_LIMIT,
    definition_document_from_request, definition_from_row, validate_name,
)
from construction_pm.global_change_definition_persistence import (
    TABLE_DEFINITION, SQLiteGlobalChangeDefinitionStore, _DEFINITION_COLUMNS, new_definition_id,
)
from construction_pm.global_change_persistence import SQLiteGlobalChangeStore, canonical_json

TENANT, OTHER_TENANT = "t-1", "t-2"
OWNER, ADDRESSEE, STRANGER = "u-1", "u-2", "u-3"
# The v1 engine's own tables, listed so the mount test fails if one of them vanishes.
ENGINE_TABLES = ("global_change_preview", "global_change_run", "global_change_run_entry",
                 "global_change_idempotency", "global_change_project_token")
# The mandated statement payload, validated once and reused as every row's JSON body.
STATEMENT = {
    "filter": {"match": "all", "conditions": [{"field": "status", "operator": "equals", "value": "Not Started"}]},
    "action": {"kind": "assign", "assignments": [{"field": "status", "operator": "set", "value": "In Progress"}]},
}
SAVED = definition_document_from_request({"name": "Delay sweep", "statements": [dict(STATEMENT)]})
STATEMENTS_JSON = canonical_json([item.as_dict() for item in SAVED["statements"]])


def row(**overrides) -> dict:
    """A store-shaped row: the document's fields plus the register's own columns."""

    base = {
        "tenant_id": TENANT, "definition_id": new_definition_id(), "name": "Delay sweep",
        "subject": "activities", "available_to": "current-user", "shared_with": "", "revision": 1,
        "created_by": OWNER, "updated_by": OWNER, "created_at": "2026-12-01T08:00:00",
        "updated_at": "2026-12-08T09:30:00", "statements_json": STATEMENTS_JSON,
    }
    base.update(overrides)
    return base


@pytest.fixture()
def connection() -> sqlite3.Connection:
    # isolation_level=None: the BEGIN/COMMIT below are the store's own, not the driver's.
    built = sqlite3.connect(":memory:", isolation_level=None)
    yield built
    built.close()


@pytest.fixture()
def store(connection: sqlite3.Connection) -> SQLiteGlobalChangeDefinitionStore:
    built = SQLiteGlobalChangeDefinitionStore(connection)
    built.initialize()
    return built


def names(connection: sqlite3.Connection, kind: str) -> set[str]:
    return {r[0] for r in connection.execute("SELECT name FROM sqlite_master WHERE type = ?", (kind,))}


def stored_ids(connection: sqlite3.Connection) -> list[str]:
    return [r[0] for r in connection.execute("SELECT definition_id FROM global_change_definition")]


def registered(store, actor: str, **kwargs) -> list[str]:
    return [item["definition_id"] for item in store.list_visible(tenant_id=TENANT, actor_id=actor, **kwargs)]


def test_initialize_adds_the_register_without_disturbing_the_engine(connection: sqlite3.Connection) -> None:
    """Composition runs ``initialize`` at every boot; it is additive and repeatable."""

    SQLiteGlobalChangeStore(connection).initialize()
    before = names(connection, "table")
    store = SQLiteGlobalChangeDefinitionStore(connection)
    store.initialize()
    store.initialize()
    present = names(connection, "table")
    assert set(ENGINE_TABLES) <= before <= present, sorted(present)
    assert TABLE_DEFINITION in present
    assert names(connection, "index") >= {TABLE_DEFINITION + "_name_uk", TABLE_DEFINITION + "_updated"}
    for table in ENGINE_TABLES:
        assert connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0, f"{table} was written"
    store.insert(row(definition_id="gcd-keepme00000001"))
    SQLiteGlobalChangeDefinitionStore(connection).initialize()  # a restart, not a reset
    assert store.get(tenant_id=TENANT, definition_id="gcd-keepme00000001") is not None


def test_a_written_row_reads_back_column_for_column(store, connection) -> None:
    saved = row(definition_id="gcd-round000000001", available_to="another-user", shared_with=ADDRESSEE)
    store.insert(saved)
    fetched = store.get(tenant_id=TENANT, definition_id="gcd-round000000001")
    assert sorted(fetched) == sorted(_DEFINITION_COLUMNS)
    assert {key: fetched[key] for key in _DEFINITION_COLUMNS} == {key: saved[key] for key in _DEFINITION_COLUMNS}
    assert definition_from_row(fetched).as_dict()["shared_with"] == ADDRESSEE
    assert connection.execute("SELECT COUNT(*) FROM global_change_definition").fetchone()[0] == 1


def test_a_row_is_only_ever_visible_to_its_own_tenant(store: SQLiteGlobalChangeDefinitionStore) -> None:
    store.insert(row(definition_id="gcd-mine000000000001"))
    assert store.get(tenant_id=OTHER_TENANT, definition_id="gcd-mine000000000001") is None
    assert store.find_by_name(tenant_id=OTHER_TENANT, name="Delay sweep") is None
    assert store.list_visible(tenant_id=OTHER_TENANT, actor_id=OWNER) == []
    assert store.list_visible(tenant_id=TENANT, actor_id=STRANGER) == [], "own tenant, own owner"
    assert store.get(tenant_id=TENANT, definition_id="gcd-absent0000000000") is None
    assert store.delete(tenant_id=OTHER_TENANT, definition_id="gcd-mine000000000001", expected_revision=1) is False


def test_one_name_answers_to_one_specification_inside_a_tenant(store) -> None:
    """chunk 621: "Multiple instances of global change specifications are not stored"."""

    store.insert(row(definition_id="gcd-first0000000001", name="Delay sweep"))
    again = validate_name("DELAY  SWEEP")
    assert again == "DELAY SWEEP", "normalisation leaves a pure case fold for the index to catch"
    with pytest.raises(sqlite3.IntegrityError):
        store.insert(row(definition_id="gcd-second000000002", name=again))
    assert store.get(tenant_id=TENANT, definition_id="gcd-second000000002") is None
    assert stored_ids(store.connection) == ["gcd-first0000000001"], "the refused row left nothing"
    assert store.find_by_name(tenant_id=TENANT, name="delay sweep")["name"] == "Delay sweep"
    store.insert(row(tenant_id=OTHER_TENANT, definition_id="gcd-theirs00000001", name=again))
    assert store.get(tenant_id=OTHER_TENANT, definition_id="gcd-theirs00000001")["name"] == again


def test_find_by_name_folds_case_and_can_ignore_the_row_being_saved(store) -> None:
    """Save-as keeps its own name: the uniqueness probe must exclude the row itself."""

    store.insert(row(definition_id="gcd-rename000000001", name="Delay sweep"))
    assert store.find_by_name(tenant_id=TENANT, name="DeLaY sWeEp")["definition_id"] == "gcd-rename000000001"
    keeps = store.find_by_name(tenant_id=TENANT, name="Delay sweep", except_definition_id="gcd-rename000000001")
    assert keeps is None, "a save that keeps its own name is not a collision"
    store.insert(row(definition_id="gcd-second000000003", name="Float sweep"))
    other = store.find_by_name(tenant_id=TENANT, name="delay sweep", except_definition_id="gcd-rename000000001")
    assert other is None, "and it does not silently answer with a different specification"
    assert store.find_by_name(tenant_id=TENANT, name="no such specification") is None


def test_the_register_lists_exactly_what_the_read_rule_allows(store) -> None:
    """The SQL mirrors ``visible_to``; nobody sees a stranger's private document."""

    inserted = [
        row(definition_id="gcd-own", name="Own current", updated_at="2026-12-06T00:00:00"),
        row(definition_id="gcd-public", name="For everyone", available_to="all-users", created_by=STRANGER,
            updated_by=STRANGER, updated_at="2026-12-04T00:00:00"),
        row(definition_id="gcd-addressed", name="Addressed to me", available_to="another-user",
            shared_with=ADDRESSEE, created_by=STRANGER, updated_by=STRANGER, updated_at="2026-12-05T00:00:00"),
        row(definition_id="gcd-private", name="Someone else's", created_by=STRANGER, updated_by=STRANGER,
            updated_at="2026-12-07T00:00:00"),
        row(definition_id="gcd-elsewhere", name="Addressed to another", available_to="another-user",
            shared_with="u-9", created_by=STRANGER, updated_by=STRANGER, updated_at="2026-12-08T00:00:00"),
    ]
    for item in inserted:
        store.insert(item)
    for actor in (OWNER, ADDRESSEE, STRANGER, "u-nobody"):
        mirrored = [item["definition_id"] for item in sorted(inserted, key=lambda r: r["updated_at"], reverse=True)
                    if definition_from_row(item).visible_to(actor)]
        assert registered(store, actor) == mirrored, f"{actor}: the SQL and visible_to disagree"
    assert registered(store, OWNER) == ["gcd-own", "gcd-public"]
    assert registered(store, ADDRESSEE) == ["gcd-addressed", "gcd-public"]
    assert registered(store, STRANGER) == ["gcd-elsewhere", "gcd-private", "gcd-addressed", "gcd-public"]
    assert registered(store, "u-nobody") == ["gcd-public"], "only the all-users row, never a private one"


def test_the_register_is_ordered_by_last_touch_and_capped(store: SQLiteGlobalChangeDefinitionStore) -> None:
    """Saved first, touched last: the order comes from the column, not the insert order."""

    store.insert(row(definition_id="gcd-b", name="B middle", updated_at="2026-12-07T00:00:00"))
    store.insert(row(definition_id="gcd-c", name="C newest", updated_at="2026-12-09T00:00:00"))
    store.insert(row(definition_id="gcd-a", name="A oldest", updated_at="2026-12-05T00:00:00"))
    assert registered(store, OWNER) == ["gcd-c", "gcd-b", "gcd-a"]
    assert registered(store, OWNER, limit=2) == ["gcd-c", "gcd-b"]
    for index in range(MAX_LIST_LIMIT + 5):
        store.insert(row(definition_id=f"gcd-pad{index:04d}", name=f"spec {index:04d}", updated_at="2026-11-30T00:00:00"))
    capped = store.list_visible(tenant_id=TENANT, actor_id=OWNER, limit=MAX_LIST_LIMIT + 50)
    assert len(capped) == MAX_LIST_LIMIT, "a caller asking for more is capped, never errored"
    assert len(store.list_visible(tenant_id=TENANT, actor_id=OWNER)) == DEFAULT_LIST_LIMIT
    assert [item["definition_id"] for item in capped[:3]] == ["gcd-c", "gcd-b", "gcd-a"]
    assert capped[0]["updated_at"] >= capped[-1]["updated_at"]


def test_an_update_bumps_the_revision_and_touches_only_its_own_columns(store) -> None:
    saved = row(definition_id="gcd-update00000001", available_to="all-users")
    store.insert(saved)
    renamed = definition_document_from_request({"name": "Delay sweep v2", "statements": [dict(STATEMENT)]})
    replacement = canonical_json([item.as_dict() for item in renamed["statements"]])
    applied = store.update(tenant_id=TENANT, definition_id="gcd-update00000001", expected_revision=1,
                           values={"name": "Delay sweep v2", "statements_json": replacement,
                                   "updated_at": "2026-12-10T00:00:00", "updated_by": ADDRESSEE})
    assert applied is True
    after = store.get(tenant_id=TENANT, definition_id="gcd-update00000001")
    assert after["revision"] == 2, "exactly one, and only because the revision matched"
    assert (after["name"], after["statements_json"], after["updated_at"], after["updated_by"]) == (
        "Delay sweep v2", replacement, "2026-12-10T00:00:00", ADDRESSEE)
    for column in ("tenant_id", "definition_id", "subject", "available_to", "shared_with", "created_by",
                   "created_at"):
        assert after[column] == saved[column], f"{column} was never asked for"
    assert definition_from_row(after).name == "Delay sweep v2"


def test_a_stale_revision_changes_nothing_at_all(store: SQLiteGlobalChangeDefinitionStore) -> None:
    store.insert(row(definition_id="gcd-cas000000000001"))
    store.update(tenant_id=TENANT, definition_id="gcd-cas000000000001", expected_revision=1, values={"name": "First"})
    head = store.get(tenant_id=TENANT, definition_id="gcd-cas000000000001")
    stale = store.update(tenant_id=TENANT, definition_id="gcd-cas000000000001", expected_revision=1,
                         values={"name": "Lost edit"})
    assert stale is False
    reread = store.get(tenant_id=TENANT, definition_id="gcd-cas000000000001")
    assert reread == head, "the second writer is refused, not merged into the first"
    assert reread["name"] == "First" and reread["revision"] == 2
    elsewhere = store.update(tenant_id=OTHER_TENANT, definition_id="gcd-cas000000000001", expected_revision=2,
                             values={"name": "Other tenant"})
    assert elsewhere is False, "and a stale or foreign writer leaves the row byte-identical"
    assert store.update(tenant_id=TENANT, definition_id="gcd-absent000000000", expected_revision=1,
                        values={"name": "Nothing"}) is False


def test_an_update_cannot_move_the_identity_of_a_row(store: SQLiteGlobalChangeDefinitionStore) -> None:
    """Rewriting tenant, id or revision would be a different row, not a revision of this one."""

    store.insert(row(definition_id="gcd-guard0000000001", name="Delay sweep"))
    moved = store.update(tenant_id=TENANT, definition_id="gcd-guard0000000001", expected_revision=1,
                         values={"name": "Kept", "tenant_id": OTHER_TENANT, "definition_id": "gcd-hijacked00001",
                                 "revision": 99, "subject": "activities"})
    assert moved is True
    after = store.get(tenant_id=TENANT, definition_id="gcd-guard0000000001")
    assert after["name"] == "Kept", "the writable columns still move alongside the guarded ones"
    assert after["tenant_id"] == TENANT and after["definition_id"] == "gcd-guard0000000001"
    assert after["revision"] == 2, "the guard column moves by the store's rule only"
    assert store.get(tenant_id=OTHER_TENANT, definition_id="gcd-guard0000000001") is None
    assert store.get(tenant_id=TENANT, definition_id="gcd-hijacked00001") is None
    for guarded in ({"tenant_id": OTHER_TENANT}, {"revision": 5}, {"definition_id": "gcd-zz"},
                    {"not_a_column": 1}, {}):
        assert store.update(tenant_id=TENANT, definition_id="gcd-guard0000000001",
                            expected_revision=2, values=guarded) is False, guarded
        assert store.get(tenant_id=TENANT, definition_id="gcd-guard0000000001") == after


def test_delete_is_compare_and_set_too(store: SQLiteGlobalChangeDefinitionStore) -> None:
    """chunk 443 "Delete a specification" -- only the document the caller is holding."""

    saved = row(definition_id="gcd-delete00000001")
    store.insert(saved)
    assert store.delete(tenant_id=TENANT, definition_id="gcd-delete00000001", expected_revision=7) is False
    assert store.get(tenant_id=TENANT, definition_id="gcd-delete00000001") == saved
    assert store.delete(tenant_id=TENANT, definition_id="gcd-delete00000001", expected_revision=1) is True
    assert store.get(tenant_id=TENANT, definition_id="gcd-delete00000001") is None
    assert store.delete(tenant_id=TENANT, definition_id="gcd-delete00000001", expected_revision=1) is False
    assert stored_ids(store.connection) == []


def test_a_write_issued_alone_is_durable_by_itself(store, connection) -> None:
    """No outer request, no caller: the frame still lands the row before it returns."""

    store.insert(row(definition_id="gcd-alone000000001"))
    assert connection.in_transaction is False, "the frame it opened, it also committed"
    assert connection.execute("SELECT COUNT(*) FROM global_change_definition").fetchone()[0] == 1
    connection.execute("BEGIN IMMEDIATE")
    connection.rollback()
    assert stored_ids(connection) == ["gcd-alone000000001"], "committed, not staged"


def test_a_write_inside_a_callers_transaction_does_not_commit_it(store, connection) -> None:
    """DEC-610: a composed request must not answer 200 for rows it never committed."""

    connection.execute("BEGIN IMMEDIATE")
    store.insert(row(definition_id="gcd-nest0000000001"))
    store.update(tenant_id=TENANT, definition_id="gcd-nest0000000001", expected_revision=1,
                 values={"name": "Renamed inside the frame"})
    store.insert(row(definition_id="gcd-nest0000000002", name="Second inside the frame"))
    assert connection.in_transaction is True, "the store must not end a frame it did not open"
    inside = store.get(tenant_id=TENANT, definition_id="gcd-nest0000000001")["name"]
    assert inside == "Renamed inside the frame", "its own writes are visible to the caller's frame"
    connection.rollback()
    assert connection.in_transaction is False
    assert stored_ids(connection) == []


def test_a_failure_inside_the_frame_leaves_no_row(store, connection) -> None:
    """Half a specification is never a specification."""

    store.insert(row(definition_id="gcd-kept0000000001", name="Already saved"))
    with pytest.raises(RuntimeError):
        with store._transaction():
            store.insert(row(definition_id="gcd-abort00000001", name="Aborted save"))
            raise RuntimeError("the composed request failed")
    assert connection.in_transaction is False
    assert stored_ids(connection) == ["gcd-kept0000000001"]


def test_definition_ids_are_prefixed_short_and_do_not_repeat() -> None:
    sample = new_definition_id()
    assert DEFINITION_ID_PREFIX == "gcd-" and DEFINITION_ID_BYTES == 8
    assert sample.startswith(DEFINITION_ID_PREFIX)
    suffix = sample[len(DEFINITION_ID_PREFIX):]
    assert len(suffix) == 2 * DEFINITION_ID_BYTES == 16
    assert re.fullmatch(r"[0-9a-f]{16}", suffix), suffix
    assert len({new_definition_id() for _ in range(200)}) == 200
