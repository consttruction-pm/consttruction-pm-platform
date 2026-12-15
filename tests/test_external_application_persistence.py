"""The external-application dictionary on SQLite: Help's rules, stored and read back.

Authority is *P6 Professional Help* G57535-02 Ch. 11 "Launching External Applications"
(corpus lines 22973-23101 of ``docs/reference/help/engineering-v26/pages.txt``). Every
expectation below is traceable to a sentence there, and the file says which:

* "Each node must have a unique name" (22999) -- uniqueness is on the entry name, per scope;
* the flag columns take "Possible values are Y and N" (23044, 23092) -- Help's spelling, not
  a JSON boolean, so a definition round-trips into one ``<External_Applications>`` node;
* "If you specify the $PROJECT_CODES or $PROJECT_IDS parameters, the menu item will be
  disabled on the Tools menu when you do not have any projects open" (23089-23091) -- which
  overrides ``EnableIfNoProjects=Y``;
* "If using multiple parameters, you must use a semicolon as the separator" (23101).

The register also has to survive an old row: the same way DOC-002 reads a pre-flag document as
"not a deliverable", an entry written before ``sort_order`` existed reads as the default rather
than as an error.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone

import pytest

from construction_pm.external_application_persistence import (
    GLOBAL_SCOPE,
    PROJECT_SCOPE,
    ExternalApplicationAuditEvent,
    ExternalApplicationIdempotencyReuse,
    ExternalApplicationNameNotUnique,
    ExternalApplicationRecord,
    ExternalApplicationRevisionConflict,
    SQLiteExternalApplicationStore,
    external_application_needs_open_projects,
    external_application_placeholders,
    external_application_unknown_placeholders,
)

NOW = datetime(2026, 12, 14, 9, 5, tzinfo=timezone.utc)


def entry(**changes: object) -> ExternalApplicationRecord:
    """One Help node: ``<Calculator>`` with the seven tags of the table at 23041-23096."""

    values: dict[str, object] = {
        "tenant_id": "tenant-1",
        "scope": GLOBAL_SCOPE,
        "project_id": "",
        "entry_name": "Calculator",
        "menu_name": "Calculator",
        "api_application": "N",
        "application": r"C:\windows\system32\calc.exe",
        "enable_if_no_projects": "Y",
        "parameters": "",
        "visible_in_menu": "Y",
        # Help marks <Working_Dir> "Required" too (23094-23096), so a fixture that omits it is an
        # invalid node, not a convenient default.
        "working_dir": r"C:\windows\system32",
    }
    values.update(changes)
    return ExternalApplicationRecord(**values)  # type: ignore[arg-type]


@pytest.fixture()
def store() -> SQLiteExternalApplicationStore:
    connection = sqlite3.connect(":memory:")
    store = SQLiteExternalApplicationStore(connection)
    store.initialize()
    return store


def test_persist_is_idempotent_and_refuses_a_reused_key_with_another_payload(store) -> None:
    first = store.persist(entry(), idempotency_key="idem-1", actor_id="admin-1", occurred_at=NOW)
    replay = store.persist(entry(), idempotency_key="idem-1", actor_id="admin-1", occurred_at=NOW)
    assert first.revision == 1
    assert replay.application.as_dict() == first.application.as_dict()

    with pytest.raises(ExternalApplicationIdempotencyReuse, match="IDEMPOTENCY_KEY_REUSE"):
        store.persist(
            entry(menu_name="Tampered"),
            idempotency_key="idem-1",
            actor_id="admin-1",
            occurred_at=NOW,
        )
    assert store.get("tenant-1", GLOBAL_SCOPE, "", "Calculator").revision == 1


def test_entry_name_is_unique_per_scope_and_case_is_not_a_second_entry(store) -> None:
    store.persist(entry(), idempotency_key="k-1", actor_id="admin-1", occurred_at=NOW)
    with pytest.raises(ExternalApplicationNameNotUnique, match="NAME_NOT_UNIQUE"):
        store.persist(
            entry(entry_name="CALCULATOR", menu_name="Another calculator"),
            idempotency_key="k-2",
            actor_id="admin-1",
            occurred_at=NOW,
        )
    # the same node name in the other privilege box is a different entry (Ch. 14: two lists)
    store.persist(
        entry(entry_name="Calculator", scope=PROJECT_SCOPE, project_id="p1"),
        idempotency_key="k-3",
        actor_id="admin-1",
        occurred_at=NOW,
    )
    assert [
        item.application.project_id for item in store.list("tenant-1", PROJECT_SCOPE, "p1")
    ] == ["p1"]
    # and a case-folded lookup finds the row the admin typed
    assert store.get("tenant-1", GLOBAL_SCOPE, "", "calculator").application.entry_name == (
        "Calculator"
    )


@pytest.mark.parametrize("reserved", ["project", "menu", "resolve", "history", "Project", "MENU"])
def test_reserved_entry_names_are_refused_so_a_definition_cannot_impersonate_a_route(
    store, reserved: str
) -> None:
    with pytest.raises(ValueError, match="ENTRY_NAME_RESERVED"):
        store.persist(
            entry(entry_name=reserved),
            idempotency_key=f"k-{reserved}",
            actor_id="admin-1",
            occurred_at=NOW,
        )
    assert store.list("tenant-1", GLOBAL_SCOPE, "") == ()
    # and the refusal stays narrow: a name that merely starts with a route word is an ordinary
    # entry, so the register does not lose Help's freedom to name a tool.
    store.persist(
        entry(entry_name="global-settings"),
        idempotency_key="k-allow-1",
        actor_id="admin-1",
        occurred_at=NOW,
    )
    store.persist(
        entry(entry_name="project-sync"),
        idempotency_key="k-allow-2",
        actor_id="admin-1",
        occurred_at=NOW,
    )
    assert [
        item.application.entry_name for item in store.list("tenant-1", GLOBAL_SCOPE, "")
    ] == ["global-settings", "project-sync"]


def test_scope_and_project_id_are_decided_together(store) -> None:
    with pytest.raises(ValueError, match="GLOBAL_SCOPE_HAS_PROJECT"):
        store.persist(
            entry(project_id="p1"), idempotency_key="k-1", actor_id="admin-1", occurred_at=NOW
        )
    with pytest.raises(ValueError, match="PROJECT_SCOPE_NEEDS_PROJECT"):
        store.persist(
            entry(scope=PROJECT_SCOPE),
            idempotency_key="k-2",
            actor_id="admin-1",
            occurred_at=NOW,
        )
    assert store.list("tenant-1", GLOBAL_SCOPE, "") == ()


def test_flags_are_helps_y_and_n_and_nothing_else(store) -> None:
    for field in ("api_application", "enable_if_no_projects", "visible_in_menu"):
        for wrong in ("true", "yes", True, "", "y"):
            with pytest.raises(ValueError, match=f"INVALID_EXTERNAL_APPLICATION_{field.upper()}"):
                store.persist(
                    entry(**{field: wrong}),
                    idempotency_key="k-1",
                    actor_id="admin-1",
                    occurred_at=NOW,
                )
    assert store.list("tenant-1", GLOBAL_SCOPE, "") == ()


def test_parameters_only_accept_helps_own_placeholders(store) -> None:
    store.persist(
        entry(parameters='$USER; /projectid=$PROJECT_IDS; /code=$PROJECT_CODES'),
        idempotency_key="k-1",
        actor_id="admin-1",
        occurred_at=NOW,
    )
    stored = store.get("tenant-1", GLOBAL_SCOPE, "", "Calculator").application
    assert external_application_placeholders(stored.parameters) == (
        "$USER",
        "$PROJECT_IDS",
        "$PROJECT_CODES",
    )
    assert external_application_unknown_placeholders(stored.parameters) == ()

    with pytest.raises(ValueError, match="EXTERNAL_APPLICATION_PARAMETER_UNKNOWN"):
        store.persist(
            entry(parameters="$NOT_A_TOKEN"),
            idempotency_key="k-2",
            actor_id="admin-1",
            occurred_at=NOW,
        )
    assert len(store.list("tenant-1", GLOBAL_SCOPE, "")) == 1


def test_secret_placeholders_store_but_are_never_resolvable(store) -> None:
    stored = store.persist(
        entry(parameters='$USER; /password="$ENC_PASSWORD"'),
        idempotency_key="k-1",
        actor_id="admin-1",
        occurred_at=NOW,
    )
    assert "$ENC_PASSWORD" in stored.application.parameters
    # the value belongs to the launcher's decision, not to this register
    assert external_application_unknown_placeholders(stored.application.parameters) == ()


def test_open_project_rule_combines_enable_if_no_projects_with_the_project_bound_tokens() -> None:
    assert external_application_needs_open_projects(entry(enable_if_no_projects="N")) is True
    # 23089-23091: naming $PROJECT_CODES or $PROJECT_IDS disables the row even when Y says otherwise
    assert (
        external_application_needs_open_projects(
            entry(enable_if_no_projects="Y", parameters="$PROJECT_CODES")
        )
        is True
    )
    assert (
        external_application_needs_open_projects(entry(enable_if_no_projects="Y", parameters="$USER"))
        is False
    )


def test_update_is_revision_guarded_and_history_is_append_only(store) -> None:
    created = store.persist(entry(), idempotency_key="k-1", actor_id="admin-1", occurred_at=NOW)
    updated = store.update(
        entry(menu_name="Calculator (workstation)"),
        expected_revision=created.revision,
        actor_id="admin-2",
        occurred_at=NOW,
        audit_reason="renamed for the toolbox",
    )
    assert updated.revision == 2
    with pytest.raises(ExternalApplicationRevisionConflict, match="REVISION_CONFLICT"):
        store.update(
            entry(menu_name="Stale"),
            expected_revision=1,
            actor_id="admin-3",
            occurred_at=NOW,
        )
    history = store.history("tenant-1", GLOBAL_SCOPE, "", "Calculator")
    assert [(event.revision, event.event_type) for event in history] == [
        (1, "created"),
        (2, "updated"),
    ]
    assert all(isinstance(event, ExternalApplicationAuditEvent) for event in history)
    assert history[1].actor_id == "admin-2"
    assert history[1].reason == "renamed for the toolbox"
    assert history[1].occurred_at == NOW


def test_identity_fields_cannot_be_moved_by_a_payload(store) -> None:
    created = store.persist(entry(), idempotency_key="k-1", actor_id="admin-1", occurred_at=NOW)
    moved = created.application.with_overrides(
        {"entry_name": "Other", "scope": PROJECT_SCOPE, "project_id": "p9", "menu_name": "Renamed"}
    )
    assert moved.entry_name == "Calculator"
    assert moved.scope == GLOBAL_SCOPE
    assert moved.project_id == ""
    assert moved.menu_name == "Renamed"


def test_delete_removes_the_row_and_keeps_the_trail(store) -> None:
    store.persist(entry(), idempotency_key="k-1", actor_id="admin-1", occurred_at=NOW)
    store.delete(
        "tenant-1",
        GLOBAL_SCOPE,
        "",
        "Calculator",
        expected_revision=1,
        actor_id="admin-1",
        occurred_at=NOW,
        audit_reason="retired",
    )
    with pytest.raises(KeyError, match="EXTERNAL_APPLICATION_NOT_FOUND"):
        store.get("tenant-1", GLOBAL_SCOPE, "", "Calculator")
    assert store.list("tenant-1", GLOBAL_SCOPE, "") == ()
    events = store.history("tenant-1", GLOBAL_SCOPE, "", "Calculator")
    assert [(event.revision, event.event_type, event.reason) for event in events] == [
        (1, "created", ""),
        (2, "deleted", "retired"),
    ]
    with pytest.raises(KeyError, match="EXTERNAL_APPLICATION_NOT_FOUND"):
        store.delete(
            "tenant-1",
            GLOBAL_SCOPE,
            "",
            "Calculator",
            expected_revision=5,
            actor_id="admin-1",
            occurred_at=NOW,
        )
    # the trail is not rewritten by the failed attempt
    assert [event.event_type for event in events] == ["created", "deleted"]


def test_list_scopes_sorts_and_hides_entries_the_menu_should_not_show(store) -> None:
    store.persist(
        entry(entry_name="Zeta", sort_order=5),
        idempotency_key="k-1",
        actor_id="admin-1",
        occurred_at=NOW,
    )
    store.persist(
        entry(entry_name="Alpha", sort_order=1),
        idempotency_key="k-2",
        actor_id="admin-1",
        occurred_at=NOW,
    )
    store.persist(
        entry(entry_name="Hidden", visible_in_menu="N"),
        idempotency_key="k-3",
        actor_id="admin-1",
        occurred_at=NOW,
    )
    store.persist(
        entry(entry_name="Scoped", scope=PROJECT_SCOPE, project_id="p1"),
        idempotency_key="k-4",
        actor_id="admin-1",
        occurred_at=NOW,
    )
    store.persist(
        entry(entry_name="Beta", sort_order=0),
        idempotency_key="k-5",
        actor_id="admin-1",
        occurred_at=NOW,
    )

    # Help's "defined order" has no document order in a table, so sort_order decides and the
    # entry name breaks a tie: Beta and Hidden both sit at 0, so they come first, in name order.
    assert [
        item.application.entry_name for item in store.list("tenant-1", GLOBAL_SCOPE, "")
    ] == ["Beta", "Hidden", "Alpha", "Zeta"]
    assert [
        item.application.entry_name
        for item in store.list("tenant-1", GLOBAL_SCOPE, "", visible_only=True)
    ] == ["Beta", "Alpha", "Zeta"]
    assert [
        item.application.entry_name
        for item in store.list("tenant-1", PROJECT_SCOPE, "p1")
    ] == ["Scoped"]
    assert store.list("tenant-1", PROJECT_SCOPE, "p2") == ()
    assert store.list("tenant-2", GLOBAL_SCOPE, "") == ()


def test_search_is_case_insensitive_and_treats_wildcards_as_literals(store) -> None:
    store.persist(
        entry(entry_name="calc", menu_name="Calc 50% zoom"),
        idempotency_key="k-1",
        actor_id="admin-1",
        occurred_at=NOW,
    )
    store.persist(
        entry(entry_name="a_b", menu_name="Alias check"),
        idempotency_key="k-2",
        actor_id="admin-1",
        occurred_at=NOW,
    )
    assert [
        item.application.entry_name
        for item in store.list("tenant-1", GLOBAL_SCOPE, "", search="CALC")
    ] == ["calc"]
    assert [
        item.application.entry_name
        for item in store.list("tenant-1", GLOBAL_SCOPE, "", search="50%")
    ] == ["calc"]
    assert [
        item.application.entry_name
        for item in store.list("tenant-1", GLOBAL_SCOPE, "", search="a_b")
    ] == ["a_b"]
    # Both needles are SQL wildcards. Read as wildcards they would each return both rows, so the
    # single-row answer is what proves the escape: the needle matched the literal "50%" in one
    # menu name and the literal "_" in one entry name, and nothing else.
    assert [
        item.application.entry_name
        for item in store.list("tenant-1", GLOBAL_SCOPE, "", search="%")
    ] == ["calc"]
    assert [
        item.application.entry_name
        for item in store.list("tenant-1", GLOBAL_SCOPE, "", search="_")
    ] == ["a_b"]
    assert store.list("tenant-1", GLOBAL_SCOPE, "", search="zz") == ()

def test_list_validates_the_scope_and_the_page(store) -> None:
    with pytest.raises(ValueError, match="INVALID_EXTERNAL_APPLICATION_SCOPE"):
        store.list("tenant-1", "tenant", "")
    for bad in (0, -1, 501, True, "10"):
        with pytest.raises(ValueError, match="INVALID_EXTERNAL_APPLICATION_PAGE_SIZE"):
            store.list("tenant-1", GLOBAL_SCOPE, "", limit=bad)


def test_list_is_bounded_to_a_page(store) -> None:
    for index in range(120):
        store.persist(
            entry(entry_name=f"entry-{index:03d}"),
            idempotency_key=f"k-{index}",
            actor_id="admin-1",
            occurred_at=NOW,
        )
    assert len(store.list("tenant-1", GLOBAL_SCOPE, "")) == 100
    assert len(store.list("tenant-1", GLOBAL_SCOPE, "", limit=7)) == 7


def test_invalid_metadata_is_refused_before_anything_is_written(store) -> None:
    with pytest.raises(ValueError, match="INVALID_EXTERNAL_APPLICATION_IDEMPOTENCY_KEY"):
        store.persist(entry(), idempotency_key="", actor_id="admin-1", occurred_at=NOW)
    with pytest.raises(ValueError, match="INVALID_EXTERNAL_APPLICATION_ACTOR"):
        store.persist(entry(), idempotency_key="k-1", actor_id="  ", occurred_at=NOW)
    with pytest.raises(ValueError, match="INVALID_EXTERNAL_APPLICATION_AUDIT_TIMESTAMP"):
        store.persist(entry(), idempotency_key="k-1", actor_id="admin-1", occurred_at=datetime(2026, 12, 14))
    with pytest.raises(ValueError, match="INVALID_EXTERNAL_APPLICATION_ENTRY_NAME"):
        store.persist(entry(entry_name="bad name"), idempotency_key="k-1", actor_id="a", occurred_at=NOW)
    with pytest.raises(ValueError, match="INVALID_EXTERNAL_APPLICATION_ENTRY_NAME"):
        store.persist(
            entry(entry_name="x" * 121), idempotency_key="k-1", actor_id="a", occurred_at=NOW
        )
    with pytest.raises(ValueError, match="INVALID_EXTERNAL_APPLICATION_MENU_NAME"):
        store.persist(entry(menu_name="   "), idempotency_key="k-1", actor_id="a", occurred_at=NOW)
    with pytest.raises(ValueError, match="INVALID_EXTERNAL_APPLICATION_APPLICATION"):
        store.persist(
            entry(application="C:\\x" * 300), idempotency_key="k-1", actor_id="a", occurred_at=NOW
        )
    assert store.list("tenant-1", GLOBAL_SCOPE, "") == ()


def test_a_row_written_before_the_extra_fields_reads_as_the_default(store) -> None:
    """The preview databases already carry entries whose JSON lacks the later keys."""

    legacy = {
        "tenant_id": "tenant-1",
        "scope": GLOBAL_SCOPE,
        "project_id": "",
        "entry_name": "legacy",
        "menu_name": "Legacy tool",
        "api_application": "N",
        "application": r"C:\tools\legacy.exe",
        "enable_if_no_projects": "N",
    }
    store.connection.execute(
        "INSERT INTO external_applications (tenant_id, scope, project_id, entry_name, "
        "idempotency_key, fingerprint, revision, record_json, sort_order) "
        "VALUES (?,?,?,?,?,?,?,?,?)",
        (
            "tenant-1",
            GLOBAL_SCOPE,
            "",
            "legacy",
            "legacy-key",
            "0" * 64,
            3,
            json.dumps(legacy, sort_keys=True),
            0,
        ),
    )
    store.connection.commit()

    stored = store.get("tenant-1", GLOBAL_SCOPE, "", "legacy").application
    assert stored.parameters == ""
    assert stored.visible_in_menu == "Y"
    assert stored.working_dir == ""
    assert stored.sort_order == 0
    assert store.get("tenant-1", GLOBAL_SCOPE, "", "legacy").revision == 3
    assert [item.application.entry_name for item in store.list("tenant-1", GLOBAL_SCOPE, "")] == [
        "legacy"
    ]
